"""1.7 phase 3: crawlers in the Deep Veins and their loot (master prompt E01-E04).

E01 Spawns   Crawlers live at fixed anchors in the mine, each tagged with a biome. An anchor holds
             at most its cap (one) and waits its cooldown after a kill. Whether one is there is
             worked out from the clock, so reloading or asking again never makes extra.
E02 Drops    Each crawler kind has a versioned drop table: guaranteed items, then weighted rolls,
             then one rare roll. Rolls are seeded by (chest, player, table version), so a draw can
             be replayed and checked.
E03 Pity     Every account counts its misses on each rare roll. From the 51st attempt the rare
             chance climbs until it is certain at the cap; a hit resets the count.
E04 Group    A kill makes a claim chest for everyone who did at least a tenth of the crawler's
             health (or 3 damage). Each member rolls their own loot and claims it once.

    GET  /spawns?area=mine              the crawlers there now, and your unopened chests
    POST /crawler/start {anchor}        a strike bar against it (it fights back: combat.py)
    POST /crawler/strike {id, tap_ms}
    POST /loot/claim {chest}            open your share of a chest (once)
"""
import random
import secrets

S = None
CB = None

TABLE_V = 1
KINDS = {
    'crawler': {'name': 'Cave Crawler', 'hp': 60, 'atk': 6, 'xp': 15},
    'glowcrawler': {'name': 'Glow Crawler', 'hp': 120, 'atk': 9, 'xp': 30},
}
ANCHORS = {
    'v1': {'area': 'mine', 'biome': 'veins', 'p': [-2.6, 0, 1.8], 'kinds': ['crawler'], 'cap': 1, 'cooldown': 90},
    'v2': {'area': 'mine', 'biome': 'veins', 'p': [2.8, 0, 0.6], 'kinds': ['crawler'], 'cap': 1, 'cooldown': 90},
    'd1': {'area': 'mine', 'biome': 'deep', 'p': [0.2, 0, -3.6], 'kinds': ['glowcrawler', 'crawler'], 'cap': 1, 'cooldown': 240},
}
# kind -> table. guaranteed: (kind, item, lo, hi). weighted: (weight, kind, item, lo, hi). rare: one roll with pity.
TABLES = {
    'crawler': {'v': TABLE_V, 'guaranteed': [('ore', 'coal', 2, 4)],
                'weighted': [(55, 'ore', 'iron', 1, 3), (35, 'ore', 'coal', 2, 5), (10, 'gem', 'amber', 1, 1)], 'rolls': 1,
                'rare': ('gem', 'sapphire', 1), 'p': 0.01},
    'glowcrawler': {'v': TABLE_V, 'guaranteed': [('ore', 'iron', 2, 4), ('ore', 'crystal', 1, 2)],
                    'weighted': [(50, 'ore', 'crystal', 1, 3), (35, 'ore', 'iron', 2, 4), (15, 'gem', 'garnet', 1, 1)], 'rolls': 2,
                    'rare': ('gem', 'voidstone', 1), 'p': 0.02},
}
PITY_START = 50
PITY_CAP = 100
SHARE = 0.10
SHARE_MIN = 3
CHEST_KEEP = 24 * 3600


# ------------------------------------------------------------------ spawns (E01)
def _state(aid):
    return S.DB.setdefault('spawns', {}).setdefault(aid, {'n': 0, 'alive': False, 'next_t': 0})


def spawn(aid, t=None):
    """The crawler at this anchor now, or None. Only the clock can bring a new one."""
    t = S.now() if t is None else t
    a = ANCHORS[aid]
    s = _state(aid)
    if not s['alive'] and t >= s['next_t']:
        s['n'] += 1
        kind = a['kinds'][S._seed('spawn', aid, s['n']) % len(a['kinds'])]
        s.update({'alive': True, 'kind': kind, 'hp': KINDS[kind]['hp'], 'max_hp': KINDS[kind]['hp'], 'born': t, 'dmg': {}})
    return s if s['alive'] else None


def h_spawns(u, q):
    area = (q.get('area') or ['mine'])[0]
    t = S.now()
    out = []
    for aid, a in ANCHORS.items():
        if a['area'] != area:
            continue
        s = spawn(aid, t)
        row = {'anchor': aid, 'biome': a['biome'], 'p': a['p']}
        if s:
            row.update({'kind': s['kind'], 'name': KINDS[s['kind']]['name'], 'hp': s['hp'], 'max_hp': s['max_hp'], 'n': s['n']})
        else:
            row['back_in'] = int(_state(aid)['next_t'] - t)
        out.append(row)
    return {'ok': True, 'area': area, 'spawns': out, 'chests': my_chests(u)}


# ------------------------------------------------------------------ drops (E02) and pity (E03)
def pity_chance(p, attempt):
    """Rare chance on this attempt (1 = the first since the last hit)."""
    if attempt <= PITY_START:
        return p
    if attempt >= PITY_CAP:
        return 1.0
    return p + (1.0 - p) * (attempt - PITY_START) / float(PITY_CAP - PITY_START)


def roll(table_kind, cid, uid, misses):
    """Deterministic draw for one member. Returns (items, hit_rare)."""
    tb = TABLES[table_kind]
    rng = random.Random(S._seed('loot', cid, uid, tb['v']))
    items = []
    for kind, item, lo, hi in tb['guaranteed']:
        items.append([kind, item, rng.randint(lo, hi)])
    total = sum(w for w, *_ in tb['weighted'])
    for _ in range(tb['rolls']):
        x = rng.random() * total
        for w, kind, item, lo, hi in tb['weighted']:
            x -= w
            if x < 0:
                items.append([kind, item, rng.randint(lo, hi)])
                break
    rk, ritem, rn = tb['rare']
    hit = rng.random() < pity_chance(tb['p'], misses + 1)
    if hit:
        items.append([rk, ritem, rn])
    return items, hit


def _grant(u, items):
    for kind, item, n in items:
        if kind == 'ore':
            u['ore'][item] = u['ore'].get(item, 0) + n
        elif kind == 'gem':
            u['gems'][item] = u['gems'].get(item, 0) + n


# ------------------------------------------------------------------ group chests (E04)
def make_chest(aid, s, t):
    need = max(SHARE_MIN, int(s['max_hp'] * SHARE))
    members = {uid: False for uid, d in s['dmg'].items() if d >= need}
    cid = 'ch-%s-%d' % (aid, s['n'])
    S.DB.setdefault('loot_chests', {})[cid] = {'kind': s['kind'], 'v': TABLE_V, 't': t, 'members': members,
                                               'need': need, 'anchor': aid}
    _purge(t)
    return cid


def _purge(t):
    ch = S.DB.get('loot_chests', {})
    for k in [k for k, c in ch.items() if t - c['t'] > CHEST_KEEP]:
        del ch[k]


def my_chests(u):
    out = []
    for cid, c in S.DB.get('loot_chests', {}).items():
        if c['members'].get(u['uid']) is False:
            out.append({'chest': cid, 'name': KINDS[c['kind']]['name']})
    return out


def h_claim(u, b):
    cid = str(b.get('chest', ''))
    c = S.DB.get('loot_chests', {}).get(cid)
    if not c or u['uid'] not in c['members']:
        raise S.ApiError('no_chest', 'That chest is not yours to open.')
    if c['members'][u['uid']]:
        raise S.ApiError('already_claimed', 'You already opened your share.')
    c['members'][u['uid']] = True             # claimed before anything is granted: a second call stops above
    pity = S.X(u).setdefault('pity', {})
    misses = int(pity.get(c['kind'], 0))
    items, hit = roll(c['kind'], cid, u['uid'], misses)
    pity[c['kind']] = 0 if hit else misses + 1
    _grant(u, items)
    S.save()
    return {'ok': True, 'chest': cid, 'items': items, 'rare': hit, 'pity': pity[c['kind']], 'ore': u['ore'], 'gems': u['gems']}


# ------------------------------------------------------------------ the fight
def h_start(u, b):
    aid = str(b.get('anchor', ''))
    if aid not in ANCHORS:
        raise S.ApiError('no_anchor', 'Nothing there.')
    t = S.now()
    s = spawn(aid, t)
    if not s:
        raise S.ApiError('gone', 'The crawler is gone. Another will crawl out soon.')
    c = CB.tick(u, t)
    if c['ko'] is not None:
        raise S.ApiError('knocked_out', 'You are down.')
    rng = random.Random(secrets.randbits(48))
    zone = 0.22 + S.gear_effect(u, 'gauntlets')
    ch = {'speed': round(0.8 * (1 - S.gear_effect(u, 'visor')), 4), 'offset': round(rng.random(), 4),
          'zone_center': round(rng.uniform(zone / 2 + 0.05, 1 - zone / 2 - 0.05), 4), 'zone_width': round(zone, 4),
          'anchor': aid, 'n': s['n']}
    for k in [k for k, v in S.CHALLENGES.items() if v['uid'] == u['uid'] and v['mode'] == 'crawler']:
        del S.CHALLENGES[k]
    cid = 'c' + secrets.token_hex(6)
    S.CHALLENGES[cid] = {'uid': u['uid'], 'mode': 'crawler', 'game': 'crawler', 'challenge': ch, 'issued': t, 'extra': {}}
    CB.engage(u, 'crawler:%s:%d' % (aid, s['n']), s['kind'], where='mine')
    S.save()
    return dict(CB.view(u, t), ok=True, id=cid, challenge=ch, crawler=_cview(aid, s))


def _cview(aid, s):
    return {'anchor': aid, 'kind': s.get('kind'), 'name': KINDS.get(s.get('kind'), {}).get('name', ''),
            'hp': s.get('hp', 0), 'max_hp': s.get('max_hp', 1), 'alive': s.get('alive', False)}


def h_strike(u, b):
    rec, elapsed = S.take_challenge(u, b.get('id'), 'crawler')
    ch = rec['challenge']
    tap = S.to_int(b.get('tap_ms'), -1)
    if tap < 150 or tap > elapsed + 150:
        raise S.ApiError('bad_timing', 'Strike timing did not match the server clock.')
    t = S.now()
    aid = ch['anchor']
    s = _state(aid)
    if not s['alive'] or s['n'] != ch['n']:
        return dict(CB.view(u, t), ok=True, quality='late', damage=0, gone=True, crawler=_cview(aid, s),
                    note='Someone else finished it.')
    c = CB.engage(u, 'crawler:%s:%d' % (aid, s['n']), s['kind'], where='mine')
    CB.need(c, 'strike', spend=False)
    d = abs(S.marker_pos(ch, tap) - ch['zone_center'])
    half = ch['zone_width'] / 2
    q = 'perfect' if d <= half * 0.3 else 'great' if d <= half * 0.65 else 'good' if d <= half else 'miss'
    c['st'] = max(0.0, c['st'] - CB.COST['perfect' if q == 'perfect' else 'strike'])
    dmg = 0
    if q != 'miss' and not u.get('flagged'):
        dmg = {'perfect': 9, 'great': 6, 'good': 3}[q] + S.gear_effect(u, 'pickaxe')
        dmg = min(dmg, s['hp'])
        s['hp'] -= dmg
        s['dmg'][u['uid']] = s['dmg'].get(u['uid'], 0) + dmg
    out = dict(ok=True, quality=q, damage=dmg, marker=round(S.marker_pos(ch, tap), 4))
    if s['hp'] <= 0:
        s['alive'] = False
        s['next_t'] = t + ANCHORS[aid]['cooldown']
        out['killed'] = True
        out['chest'] = make_chest(aid, s, t)
        xp = KINDS[s['kind']]['xp']
        u['xp'] += xp
        out['xp_gain'] = xp
        if c.get('enc'):
            c['enc']['over'] = True
    out['crawler'] = _cview(aid, s)
    S.save()
    return dict(CB.view(u, t), **out)


def install(g):
    global S, CB
    import sys
    S = sys.modules[g['__name__']]
    CB = sys.modules['combat']
    for k, v in KINDS.items():
        CB.ATK[k] = v['atk']
    g['GET_AUTH']['/spawns'] = h_spawns
    g['POST_AUTH'].update({'/crawler/start': h_start, '/crawler/strike': h_strike, '/loot/claim': h_claim})
