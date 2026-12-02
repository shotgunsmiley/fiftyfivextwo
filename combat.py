"""1.7 phase 3: combat rules v1 (master prompt E05-E08, D01, D02, D05).

Monsters hit back. Everything is decided on the server from the clock, so a phone that lags or
reconnects gets the same result.

E05 Health   100 HP. Out of a fight (no hit for 10 s) it comes back 1 HP every 2 s. Fish are food.
E06 Damage   max(1, round(atk * 100 / (100 + armor))). Armour comes from gauntlets and visor
             (tier x 15 + stars x 5 each), so a full void set takes about half damage.
E07 Stamina  100. A strike costs 10 (a perfect 6), a dodge 15, a brace 8. It comes back 20 a second.
             With too little stamina the action is refused, so spamming runs dry.
D02 Tell and Counter   Each monster takes a swing every 3.5 to 6 seconds, with a wind-up you can
             see first:  SWIPE (1.0 s tell)  dodge it or brace for half
                         SLAM  (1.6 s tell)  dodge it; brace only takes a quarter off
                         ROAR  (1.2 s tell)  no damage, but drains 30 stamina unless you brace
             A dodge or brace counts if it lands inside the tell. One counter per tell.
D01 Borrowed Breath   Once per fight, a hit that would knock you out leaves you on 1 HP instead.
E08 Knockout  At 0 HP you are down for 30 s. Anyone in the same fight can revive you (back on
             30 HP). If nobody does, you wake in town on 50 HP and drop a recovery bag with a
             quarter of your ore where you fell; pick it up within 10 minutes or it is gone.
             Revive and timeout race for one end state: whichever is settled first wins.
D05 One Good Pocket   Put one fish in your pocket out of a fight. Eating from the pocket is instant.
             Eating from your bag means rummaging for 2.5 s, and you cannot strike or counter
             while you rummage. The meal lands when the rummage ends, even if you reconnect.

Fights: the world boss (/boss/strike) and a practice dummy (/fight/practice/*) that is always there.

    GET  /fight                          your HP, stamina, the monster's next move, knockout, bag
    POST /fight/act {action, action_id}  dodge or brace
    POST /fight/eat {fish, from}         from 'pocket' (instant) or 'bag' (2.5 s rummage)
    POST /fight/pocket {fish}            fill the pocket (out of a fight); {"fish": ""} empties it
    POST /fight/revive {username}        revive someone who is down in your fight
    POST /fight/bag                      pick up your recovery bag
    POST /fight/practice/start, /fight/practice/strike {id, tap_ms}
"""
import math
import random
import secrets

S = None

HP_MAX = 100
HP_REGEN_EVERY = 2.0          # seconds per HP out of a fight
CALM_AFTER = 10.0             # seconds since the last hit before HP comes back
ST_MAX = 100
ST_REGEN = 20.0               # per second
COST = {'strike': 10, 'perfect': 6, 'dodge': 15, 'brace': 8}
ENGAGED_FOR = 15.0            # seconds after your last action the monster keeps swinging at you
KO_WINDOW = 30.0
REVIVE_HP = 30
WAKE_HP = 50
BAG_SHARE = 0.25
BAG_KEEP = 600.0
RUMMAGE = 2.5
COUNTER_GAP = 0.8             # seconds between two counters

MOVES = {
    'swipe': {'name': 'SWIPE', 'tell': 1.0, 'atk': 1.0, 'dodge': 0.0, 'brace': 0.5, 'drain': 0},
    'slam': {'name': 'SLAM', 'tell': 1.6, 'atk': 1.8, 'dodge': 0.0, 'brace': 0.75, 'drain': 0},
    'roar': {'name': 'ROAR', 'tell': 1.2, 'atk': 0.0, 'dodge': 1.0, 'brace': 1.0, 'drain': 30},
}
MOVE_BAG = ['swipe', 'swipe', 'swipe', 'swipe', 'swipe', 'slam', 'slam', 'slam', 'roar', 'roar']
# attack strength per monster (the swipe; a slam is 1.8x)
ATK = {'golem': 16, 'wyrm': 14, 'spider': 10, 'wraith': 12, 'drake': 18, 'dummy': 8}
DUMMY_HP = 400
FISH_HEAL_BASE = 12
FISH_HEAL_STEP = 8            # more per fish rank (Cave Minnow 12 ... Void Leviathan 52)


def damage(atk, armor):
    """E06: max(1, round(atk * 100 / (100 + armor)))."""
    return max(1, int(round(atk * 100.0 / (100.0 + max(0, armor)))))


def armor_of(u):
    a = 0
    for slot in ('gauntlets', 'visor'):
        g = (u.get('gear') or {}).get(slot)
        if g and g.get('dur', 0) > 0:
            a += 15 * S.TIER_NUM.get(g.get('tier'), 0) + 5 * int(g.get('stars', 0))
    return a


def C(u):
    c = u.get('combat')
    if not isinstance(c, dict):
        t = S.now()
        c = {'hp': HP_MAX, 'hp_t': t, 'st': ST_MAX, 'st_t': t, 'last_hit': 0, 'enc': None, 'ko': None, 'bag': None,
             'pocket': '', 'rummage': None}
        u['combat'] = c
    return c


def heal_of(fish):
    names = [f[0] for f in S.FISH]
    return FISH_HEAL_BASE + FISH_HEAL_STEP * (names.index(fish) if fish in names else 0)


# ------------------------------------------------------------------ the clock
def _gap(ek, uid, i):
    return 3.5 + (S._seed('gap', ek, uid, i) % 2500) / 1000.0


def _move(ek, uid, i):
    return MOVE_BAG[S._seed('move', ek, uid, i) % len(MOVE_BAG)]


def _regen(c, t):
    if c['ko'] is None:
        if t - c['last_hit'] >= CALM_AFTER and c['hp'] < HP_MAX:
            start = max(c['hp_t'], c['last_hit'] + CALM_AFTER)
            n = int((t - start) / HP_REGEN_EVERY)
            if n > 0:
                c['hp'] = min(HP_MAX, c['hp'] + n)
                c['hp_t'] = start + n * HP_REGEN_EVERY
        else:
            c['hp_t'] = t
    if t > c['st_t']:
        c['st'] = min(ST_MAX, c['st'] + (t - c['st_t']) * ST_REGEN)
        c['st_t'] = t


def _finish_rummage(u, c, t):
    r = c.get('rummage')
    if r and t >= r['until']:
        c['hp'] = min(HP_MAX, c['hp'] + r['heal'])
        c['rummage'] = None
        c.setdefault('log', []).append({'t': round(r['until'], 2), 'ate': r['fish'], 'heal': r['heal']})


def _settle_ko(u, c, t):
    """The one end state of a knockout: revived (set by /fight/revive) or timed out (here)."""
    ko = c['ko']
    if ko is None or ko['state'] != 'down' or t < ko['until']:
        return
    ko['state'] = 'timeout'
    _undown(ko['enc'], u['uid'])
    bag = {}
    for ore, n in list(u['ore'].items()):
        k = int(int(n) * BAG_SHARE)
        if k > 0:
            u['ore'][ore] -= k
            bag[ore] = k
    if bag:
        c['bag'] = {'ore': bag, 'until': ko['until'] + BAG_KEEP, 'enc': ko['enc'], 'where': ko.get('where', 'town')}
    c['hp'], c['hp_t'] = WAKE_HP, t
    c['st'] = ST_MAX
    c['ko'] = None
    c['enc'] = None
    c.setdefault('log', []).append({'t': round(t, 2), 'woke': True, 'bag': bag})


def _undown(ek, uid):
    d = S.DB.get('downed', {})
    if ek in d:
        d[ek].pop(uid, None)
        if not d[ek]:
            del d[ek]


def down_here(u, ek, t):
    """Fighters knocked out in your fight right now (you can revive them)."""
    out = []
    for uid, until in list(S.DB.get('downed', {}).get(ek, {}).items()):
        if until <= t or uid not in S.DB['users']:
            _undown(ek, uid)
            continue
        if uid == u['uid']:
            continue
        out.append({'username': S.DB['users'][uid]['username'], 'left_ms': int((until - t) * 1000)})
    return out


def _land(u, c, enc, i, hit_t, mv):
    """One monster move reaches you at hit_t: counters, armour, breath, knockout."""
    m = MOVES[mv]
    counter = None
    for a in enc['acts']:
        if a['i'] == i:
            counter = a['action']
    out = {'i': i, 'move': mv, 't': round(hit_t, 2), 'counter': counter, 'dmg': 0, 'drain': 0}
    if m['drain']:
        if counter != 'brace':
            out['drain'] = m['drain']
            c['st'] = max(0.0, c['st'] - m['drain'])
    if m['atk'] > 0:
        mult = 1.0 if counter is None else m[counter]
        raw = ATK.get(enc['monster'], 10) * m['atk'] * mult
        if raw > 0:
            out['dmg'] = damage(raw, armor_of(u))
            c['hp'] -= out['dmg']
            c['last_hit'] = hit_t
            c['hp_t'] = hit_t
    if c['hp'] <= 0:
        if not enc['breath']:
            enc['breath'] = True
            c['hp'] = 1
            out['breath'] = True            # D01: once per fight
        else:
            c['hp'] = 0
            c['ko'] = {'state': 'down', 't': hit_t, 'until': hit_t + KO_WINDOW, 'enc': enc['ek'], 'by': enc['monster'],
                       'where': enc.get('where', 'town')}
            out['ko'] = True
            S.DB.setdefault('downed', {}).setdefault(enc['ek'], {})[u['uid']] = hit_t + KO_WINDOW
    c.setdefault('log', []).append(out)
    c['log'] = c['log'][-12:]


def tick(u, t=None):
    """Bring this player's fight up to now: rummage, monster moves, regen, knockout timeout."""
    t = S.now() if t is None else t
    c = C(u)
    enc = c.get('enc')
    if enc and c['ko'] is None:
        if enc.get('over') and t > enc['last_act'] + ENGAGED_FOR:
            c['enc'] = enc = None
    if enc and c['ko'] is None:
        while enc['next_t'] <= t and c['ko'] is None:
            if enc['next_t'] > enc['last_act'] + ENGAGED_FOR or enc.get('over'):
                break                        # you stepped away: it stops swinging at you
            hit_t = enc['next_t']
            _regen(c, hit_t)
            if c.get('rummage') and c['rummage']['until'] <= hit_t:
                _finish_rummage(u, c, hit_t)
            _land(u, c, enc, enc['i'], hit_t, _move(enc['ek'], u['uid'], enc['i']))
            enc['i'] += 1
            enc['next_t'] = hit_t + _gap(enc['ek'], u['uid'], enc['i'])
            enc['acts'] = [a for a in enc['acts'] if a['i'] >= enc['i']]
    _finish_rummage(u, c, t)
    _regen(c, t)
    _settle_ko(u, c, t)
    if c.get('bag') and t > c['bag']['until']:
        c['bag'] = None
    return c


def engage(u, ek, monster, where='town'):
    """You act in a fight: start or keep the monster's attention."""
    t = S.now()
    c = tick(u, t)
    enc = c.get('enc')
    if not enc or enc['ek'] != ek:
        enc = c['enc'] = {'ek': ek, 'monster': monster, 'i': 0, 'next_t': t + 2.5, 'last_act': t, 'acts': [],
                          'breath': False, 'where': where}
    elif enc['next_t'] < t:
        enc['next_t'] = t + _gap(ek, u['uid'], enc['i'])     # back after a break
    enc['last_act'] = t
    return c


def need(c, what, spend=True):
    if c['ko'] is not None:
        raise S.ApiError('knocked_out', 'You are down! Wait for a revive or wake up in town.')
    if c.get('rummage'):
        raise S.ApiError('rummaging', 'You are rummaging in your bag for food.')
    cost = COST[what]
    if c['st'] < cost:
        raise S.ApiError('no_stamina', 'Out of breath! Wait a moment for your stamina.', 429)
    if spend:
        c['st'] -= cost


def next_move(u, c, t=None):
    t = S.now() if t is None else t
    enc = c.get('enc')
    if not enc or c['ko'] is not None or enc.get('over'):
        return None
    if enc['next_t'] > enc['last_act'] + ENGAGED_FOR:
        return None
    mv = _move(enc['ek'], u['uid'], enc['i'])
    m = MOVES[mv]
    return {'i': enc['i'], 'move': mv, 'name': m['name'], 'tell_ms': int(m['tell'] * 1000),
            'hit_in_ms': max(0, int((enc['next_t'] - t) * 1000)), 'monster': enc['monster'],
            'countered': any(a['i'] == enc['i'] for a in enc['acts'])}


def view(u, t=None):
    t = S.now() if t is None else t
    c = tick(u, t)
    ko = c['ko']
    bag = c.get('bag')
    return {'hp': int(c['hp']), 'hp_max': HP_MAX, 'st': int(c['st']), 'st_max': ST_MAX, 'armor': armor_of(u),
            'pocket': c.get('pocket', ''), 'pocket_heal': heal_of(c['pocket']) if c.get('pocket') else 0,
            'rummage_ms': int((c['rummage']['until'] - t) * 1000) if c.get('rummage') else 0,
            'next': next_move(u, c, t), 'enc': (c['enc'] or {}).get('ek'),
            'breath_used': bool((c.get('enc') or {}).get('breath')),
            'ko': {'left_ms': int((ko['until'] - t) * 1000), 'by': ko.get('by', '')} if ko else None,
            'bag': {'ore': bag['ore'], 'left_s': int(bag['until'] - t), 'where': bag.get('where', 'town')} if bag else None,
            'down_here': down_here(u, c['enc']['ek'], t) if c.get('enc') else [],
            'practice': {'hp': c['practice']['hp'], 'max_hp': c['practice']['max_hp']} if c.get('practice') else None,
            'log': list(c.get('log', []))[-5:]}


# ------------------------------------------------------------------ routes
def h_fight(u, q):
    return dict(view(u), ok=True)


def h_act(u, b):
    action = str(b.get('action', ''))
    if action not in ('dodge', 'brace'):
        raise S.ApiError('bad_action', 'Dodge or brace.')
    t = S.now()
    c = tick(u, t)
    enc = c.get('enc')
    if not enc or c['ko'] is not None:
        raise S.ApiError('not_fighting', 'There is nothing swinging at you.')
    mv = next_move(u, c, t)
    if any(a['i'] == enc['i'] for a in enc['acts']):
        raise S.ApiError('already_countered', 'You already reacted to this move.')
    if t - enc.get('last_counter', 0) < COUNTER_GAP:
        raise S.ApiError('too_fast', 'Too fast.', 429)
    need(c, action)
    enc['last_counter'] = t
    enc['last_act'] = t
    in_tell = mv is not None and mv['hit_in_ms'] <= mv['tell_ms']
    if in_tell:
        enc['acts'].append({'i': enc['i'], 'action': action, 't': round(t, 3)})
    S.save()
    return dict(view(u, t), ok=True, counted=in_tell,
                note=('%s ready for the %s.' % (action.upper(), mv['name'])) if in_tell else 'Too early - nothing was coming yet.')


def h_eat(u, b):
    t = S.now()
    c = tick(u, t)
    if c['ko'] is not None:
        raise S.ApiError('knocked_out', 'You are down.')
    if c.get('rummage'):
        raise S.ApiError('rummaging', 'Already rummaging.')
    src = str(b.get('from', 'pocket'))
    if src == 'pocket':
        fish = c.get('pocket', '')
        if not fish:
            raise S.ApiError('empty_pocket', 'Your pocket is empty. Put a fish in it out of a fight.')
        c['pocket'] = ''
        heal = heal_of(fish)
        c['hp'] = min(HP_MAX, c['hp'] + heal)
        c.setdefault('log', []).append({'t': round(t, 2), 'ate': fish, 'heal': heal, 'pocket': True})
        out = {'ate': fish, 'heal': heal, 'instant': True}
    else:
        fish = str(b.get('fish', ''))
        if u['fish'].get(fish, 0) < 1:
            raise S.ApiError('no_fish', "You don't have that fish.")
        u['fish'][fish] -= 1
        c['rummage'] = {'fish': fish, 'heal': heal_of(fish), 'until': t + RUMMAGE}
        out = {'ate': fish, 'heal': heal_of(fish), 'instant': False, 'rummage_ms': int(RUMMAGE * 1000)}
    S.save()
    return dict(view(u, t), ok=True, **out)


def h_pocket(u, b):
    t = S.now()
    c = tick(u, t)
    fish = str(b.get('fish', ''))
    if c.get('enc') and c['enc']['last_act'] > t - ENGAGED_FOR:
        raise S.ApiError('in_fight', 'Fill your pocket before the fight, not during it.')
    if c.get('pocket'):
        u['fish'][c['pocket']] = u['fish'].get(c['pocket'], 0) + 1
        c['pocket'] = ''
    if fish:
        if u['fish'].get(fish, 0) < 1:
            raise S.ApiError('no_fish', "You don't have that fish.")
        u['fish'][fish] -= 1
        c['pocket'] = fish
    S.save()
    return dict(view(u, t), ok=True)


def h_revive(u, b):
    t = S.now()
    me = tick(u, t)
    name = str(b.get('username', '')).lower()
    uid = S.DB['names'].get(name)
    v = S.DB['users'].get(uid) if uid else None
    if v is None or v is u:
        raise S.ApiError('no_player', 'No one by that name.')
    vc = tick(v, t)
    ko = vc['ko']
    if ko is None or ko['state'] != 'down':
        raise S.ApiError('not_down', '%s is not down.' % v['username'])
    if me['ko'] is not None or not me.get('enc') or me['enc']['ek'] != ko['enc']:
        raise S.ApiError('not_here', 'You have to be in the same fight to help.')
    ko['state'] = 'revived'
    _undown(ko['enc'], v['uid'])
    vc['ko'] = None
    vc['hp'], vc['hp_t'], vc['last_hit'] = REVIVE_HP, t, t
    if vc.get('enc'):
        vc['enc']['last_act'] = t
        vc['enc']['next_t'] = max(vc['enc']['next_t'], t + 3.0)
    vc.setdefault('log', []).append({'t': round(t, 2), 'revived_by': u['username']})
    X(u)['revives'] = X(u).get('revives', 0) + 1
    S.save()
    return {'ok': True, 'revived': v['username']}


def X(u):
    return S.X(u)


def h_bag(u, b):
    t = S.now()
    c = tick(u, t)
    bag = c.get('bag')
    if not bag:
        raise S.ApiError('no_bag', 'You have no bag to pick up.')
    for ore, n in bag['ore'].items():
        u['ore'][ore] = u['ore'].get(ore, 0) + n
    c['bag'] = None
    S.save()
    return dict(view(u, t), ok=True, recovered=bag['ore'])


# ------------------------------------------------------------------ practice dummy (D02 practice opponent)
def h_practice_start(u, b):
    t = S.now()
    c = tick(u, t)
    if c['ko'] is not None:
        raise S.ApiError('knocked_out', 'You are down.')
    p = c.get('practice')
    if not p or p['hp'] <= 0:
        p = c['practice'] = {'n': (p or {}).get('n', 0) + 1, 'hp': DUMMY_HP, 'max_hp': DUMMY_HP}
    rng = random.Random(secrets.randbits(48))
    zone = 0.2 + S.gear_effect(u, 'gauntlets')
    ch = {'speed': round(0.85 * (1 - S.gear_effect(u, 'visor')), 4), 'offset': round(rng.random(), 4),
          'zone_center': round(rng.uniform(zone / 2 + 0.05, 1 - zone / 2 - 0.05), 4), 'zone_width': round(zone, 4)}
    for k in [k for k, v in S.CHALLENGES.items() if v['uid'] == u['uid'] and v['mode'] == 'practice']:
        del S.CHALLENGES[k]
    cid = 'c' + secrets.token_hex(6)
    S.CHALLENGES[cid] = {'uid': u['uid'], 'mode': 'practice', 'game': 'practice', 'challenge': ch, 'issued': t, 'extra': {}}
    engage(u, 'practice:%s:%d' % (u['uid'], p['n']), 'dummy', where='boss')
    S.save()
    return dict(view(u, t), ok=True, id=cid, challenge=ch, dummy={'hp': p['hp'], 'max_hp': p['max_hp']})


def h_practice_strike(u, b):
    ch_rec, elapsed = S.take_challenge(u, b.get('id'), 'practice')
    ch = ch_rec['challenge']
    tap = S.to_int(b.get('tap_ms'), -1)
    if tap < 150 or tap > elapsed + 150:
        raise S.ApiError('bad_timing', 'Strike timing did not match the server clock.')
    t = S.now()
    c = C(u)
    p = c.get('practice') or {}
    ek = 'practice:%s:%d' % (u['uid'], p.get('n', 0))
    d = abs(S.marker_pos(ch, tap) - ch['zone_center'])
    half = ch['zone_width'] / 2
    q = 'perfect' if d <= half * 0.3 else 'great' if d <= half * 0.65 else 'good' if d <= half else 'miss'
    engage(u, ek, 'dummy', where='boss')
    need(c, 'perfect' if q == 'perfect' else 'strike')
    dmg = 0
    if q != 'miss':
        dmg = {'perfect': 6, 'great': 4, 'good': 2}[q] + S.gear_effect(u, 'pickaxe')
        p['hp'] = max(0, p['hp'] - dmg)
    done = p.get('hp', 1) <= 0
    xp = 0
    if done:
        xp = 30
        u['xp'] += xp
        if c.get('enc'):
            c['enc']['over'] = True
    S.save()
    return dict(view(u, t), ok=True, quality=q, damage=dmg, marker=round(S.marker_pos(ch, tap), 4),
                dummy={'hp': p.get('hp', 0), 'max_hp': p.get('max_hp', DUMMY_HP)}, beaten=done, xp_gain=xp)


# ------------------------------------------------------------------ the world boss hits back
def _wrap_boss_strike(fn):
    def handler(u, b):
        ev = S.boss_now()
        live = bool(ev and ev['state'] == 'live')
        if live:
            c = engage(u, 'boss:%s' % ev['k'], ev['monster'], where='boss')
            need(c, 'strike', spend=False)
        out = fn(u, b)
        if isinstance(out, dict):
            if live:
                C(u)['st'] = max(0.0, C(u)['st'] - COST['perfect' if out.get('quality') == 'perfect' else 'strike'])
            if out.get('killed') and C(u).get('enc'):
                C(u)['enc']['over'] = True
            out['fight'] = view(u)
        return out
    return handler


def _wrap_boss_start(fn):
    def handler(u, b):
        c = tick(u)
        if c['ko'] is not None:
            raise S.ApiError('knocked_out', 'You are down! Wait for a revive or wake up in town.')
        out = fn(u, b)
        if isinstance(out, dict):
            out['fight'] = view(u)
        return out
    return handler


def install(g):
    global S
    import sys
    S = sys.modules[g['__name__']]
    PA = g['POST_AUTH']
    PA['/boss/strike'] = _wrap_boss_strike(PA['/boss/strike'])
    PA['/boss/start'] = _wrap_boss_start(PA['/boss/start'])
    PA.update({'/fight/act': h_act, '/fight/eat': h_eat, '/fight/pocket': h_pocket, '/fight/revive': h_revive,
               '/fight/bag': h_bag, '/fight/practice/start': h_practice_start, '/fight/practice/strike': h_practice_strike})
    g['GET_AUTH']['/fight'] = h_fight
    prev_pv = g['profile_view']

    def profile_view(u, full=True):
        out = prev_pv(u, full)
        if isinstance(out, dict) and full:
            out['fight'] = view(u)
        return out
    g['profile_view'] = profile_view
