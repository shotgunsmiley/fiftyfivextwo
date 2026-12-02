"""fiftyfiveXtwo 1.5 LIVING TOWN.

Every townsperson has a name and a job, and the town itself has shared goals that every
player online pushes together. Installed by server.py with `town_life.install(module)`.

What is here:
- Named NPCs (NPCS) with daily lines and rumours (/town/talk). Rumours point at a place;
  go there today and /town/search finds what they hinted at.
- Skill levels for Mining, Fishing, Forging, Delving, Duelling and Boss Hunting, plus a Total.
- Shared goals: the Wishing Well (Emblems in, a Wish Hour out), the Emblem Crystal charge
  (every node heartbeat, a Crystal Surge out) and the Lamplighter's fuel (crystal ore in,
  a Lantern Night out).
- Personal buffs: Well Rested (benches), a Tavern meal (cooked fish), the Herbalist's tonic
  (saves a mining streak), the Healer's Second Wind (one duel loss costs no rating).
- Sparring partners and the Retired Champion's daily drill (ribbons; 7 in a week = a satchel),
  a weekly Rival, and the Exchange clerks' weekly Contracts.
- The Town Crier's news feed.

No new Emblems come from anything here: rewards are XP, ore, gems and satchels. Emblems only
leave players (the well burns them).
"""
import random

S = None          # the server module, set by install()

SKILLS = ['mining', 'fishing', 'forging', 'delving', 'duels', 'hunting']
SKILL_NAMES = {'mining': 'Mining', 'fishing': 'Fishing', 'forging': 'Forging', 'delving': 'Delving',
               'duels': 'Duelling', 'hunting': 'Boss Hunting'}
SKILL_CAP = 99                  # 1.5: the road to 99 (the skill cape waits at the top)
# route -> (skill, skill xp when the route gave no player xp, needs a success check)
ROUTE_SKILL = {
    '/mine/strike': ('mining', 0), '/fish/reel': ('fishing', 12), '/forge': ('forging', 18), '/repair': ('forging', 8),
    '/upgrade': ('forging', 25), '/expedition/strike': ('delving', 5), '/expedition/descend': ('delving', 12),
    '/practice/submit': ('duels', 6), '/pvp/submit': ('duels', 14), '/ghost/submit': ('duels', 8),
    '/koth/submit': ('duels', 10), '/tournament/submit': ('duels', 10), '/boss/strike': ('hunting', 4),
}

# Buffs: name -> (seconds, xp multiplier)
REST_SECS, REST_MULT, REST_SIT = 10 * 60, 1.10, 25
MEAL_SECS, MEAL_MULT = 20 * 60, 1.15
SURGE_SECS, SURGE_MULT = 60 * 60, 2.0
WISH_SECS = 60 * 60
LANTERN_SECS = 2 * 60 * 60
WELL_DAILY = 5
WELL_GOAL = 60
SURGE_GOAL = 400
LAMP_GOAL = 120
TONIC_MAX = 3
TONIC_COST = {'iron': 4, 'crystal': 1}
RIBBONS_FOR_SATCHEL = 7
FEED_MAX = 40

# Named townsfolk. 'where' tells the client where they stand (see app/scripts/town_life.gd).
NPCS = {
    'wren': {'name': 'Wren Ashby', 'role': 'Townsfolk', 'kind': 'wander'},
    'tobin': {'name': 'Old Tobin', 'role': 'Townsfolk', 'kind': 'wander'},
    'mara': {'name': 'Mara Flint', 'role': 'Townsfolk', 'kind': 'wander'},
    'pip': {'name': 'Pip Callow', 'role': 'Townsfolk', 'kind': 'wander'},
    'hesk': {'name': 'Hesk the Carter', 'role': 'Townsfolk', 'kind': 'wander'},
    'healer': {'name': 'Sister Ilse', 'role': 'Healer', 'kind': 'healer'},
    'dorran': {'name': 'Dorran', 'role': 'Sparring partner', 'kind': 'spar'},
    'kestrel': {'name': 'Kestrel', 'role': 'Sparring partner', 'kind': 'spar'},
    'vell': {'name': 'Scout Vell', 'role': 'Rival Scout', 'kind': 'scout'},
    'brannoc': {'name': 'Scout Brannoc', 'role': 'Rival Scout', 'kind': 'scout'},
    'odo': {'name': 'Clerk Odo', 'role': 'Contracts', 'kind': 'clerk'},
    'fenna': {'name': 'Clerk Fenna', 'role': 'Contracts', 'kind': 'clerk'},
    'rosalind': {'name': 'Rosalind', 'role': 'Flower host', 'kind': 'host'},
    'gutch': {'name': 'Foreman Gutch', 'role': 'Mine foreman', 'kind': 'foreman'},
    'bram': {'name': 'Bram', 'role': 'Tavern cook', 'kind': 'cook'},
    'hollis': {'name': 'Hollis', 'role': 'Town crier', 'kind': 'crier'},
    'ansel': {'name': 'Ansel', 'role': 'Lamplighter', 'kind': 'lamp'},
    'nettle': {'name': 'Nettle', 'role': 'Herbalist', 'kind': 'herbs'},
    'varga': {'name': 'Varga', 'role': 'Retired champion', 'kind': 'champion'},
}
WANDERERS = ['wren', 'tobin', 'mara', 'pip', 'hesk']
SPAR = {'dorran': 'easy', 'kestrel': 'hard'}

# Places a rumour can send you to (client place ids).
SEARCH_PLACES = {'well': 'the old well', 'forge': 'behind the Forge', 'tavern': 'the Tavern cellar door',
                 'board': 'under the Notice Board', 'market': 'the market stalls', 'arena': 'the Sand Duel gate',
                 'garden': 'the Flower Garden fence', 'tailor': "the Tailor's back step", 'exchange': 'the Exchange steps',
                 'hall': 'the Hall of Chance porch'}
TREASURE_LINES = [
    "My gran swore someone buried a strongbox by {p}. Never had the nerve to dig.",
    "Saw a glint near {p} this morning. Could be nothing. Could be ore.",
    "A miner dropped his whole pouch near {p} last night, then ran off before the monster came.",
    "If you go poking around {p} today, I never told you.",
]
TIP_LINES = [
    "Foreman Gutch says {ore} runs rich today. He's never wrong about the deep stuff.",
    "Folk say if the Wishing Well ever overflows, ore falls out of the sky for an hour.",
    "The crystal hums louder every time a phone checks in. Fill it and it surges.",
    "Ansel needs crystal ore for the lamps. A fully lit street brings a Lantern Night, and satchels turn up twice as often.",
    "Sit on a bench for half a minute. You'll work better after, trust me.",
    "Bram cooks a mean fish stew. Eat before you mine and you'll learn faster.",
    "Nettle's tonics keep your rhythm when your hand slips. Worth every bit of iron.",
    "Sister Ilse patches up duellists. One loss a day won't cost you rating if you see her first.",
    "The clerks at the Exchange pay well for ore deliveries. New contracts every Monday.",
    "The scouts at Sand Duel pick you a rival every week. Beat them and the whole town hears of it.",
    "Old Varga sets a drill every day. Beat it and she gives you a ribbon. Seven ribbons is something special.",
]
LORE_LINES = [
    "This town was a single mine shaft once. Then the crystal started glowing.",
    "They say there's land past the lake. Nobody's crossed it since the ferry broke.",
    "The old cave-in sealed off half the valley. My grandad remembered the roads before.",
    "Best stew in town, worst beds. That's the Tavern for you.",
]

CONTRACT_POOL = [
    ('coal', 60, 'The Forge needs coal for the furnaces.'),
    ('coal', 120, 'Winter stores: the town wants a big coal pile.'),
    ('iron', 40, 'Iron for new market stall frames.'),
    ('iron', 80, 'The Sand Duel gate needs new hinges and bands.'),
    ('crystal', 15, 'The lamps need crystal for the glass.'),
    ('crystal', 30, 'The Hall of Chance wants crystal for new dice.'),
    ('void', 4, 'A scholar wants void stone to study. Handle with care.'),
]


class _NS(object):
    """The server's globals as attributes, read live (tests swap S.now, the mine swaps SATCHEL_CHANCE)."""
    def __init__(self, g):
        object.__setattr__(self, '_g', g)

    def __getattr__(self, k):
        try:
            return self._g[k]
        except KeyError:
            raise AttributeError(k)

    def __setattr__(self, k, v):
        self._g[k] = v


def install(g):
    global S
    S = _NS(g)
    S.DB.setdefault('town', {})
    T()
    for u in S.DB['users'].values():
        L(u)
    S.GET_AUTH.update({'/town': h_town})
    S.POST_AUTH.update({'/town/talk': h_talk, '/town/search': h_search, '/town/well': h_well, '/town/rest': h_rest,
                        '/town/cook': h_cook, '/town/tonic': h_tonic, '/town/lamp': h_lamp, '/town/heal': h_heal,
                        '/town/spar': h_spar, '/town/drill': h_drill, '/town/ribbons': h_ribbons,
                        '/town/rival': h_rival, '/town/contract': h_contract})
    for path in list(S.POST_AUTH):
        if path in ROUTE_SKILL:
            S.POST_AUTH[path] = _skilled(S.POST_AUTH[path], path)
    S.POST_AUTH['/mine/strike'] = _mine_wrap(S.POST_AUTH['/mine/strike'])
    S.POST_AUTH['/practice/submit'] = _practice_wrap(S.POST_AUTH['/practice/submit'])
    S.settle_match = _settle_wrap(S.settle_match)
    if '/node/heartbeat' in S.POST_AUTH:
        S.POST_AUTH['/node/heartbeat'] = _beat_wrap(S.POST_AUTH['/node/heartbeat'])
    _me = S.GET_AUTH['/me']
    def h_me(u, q):
        out = _me(u, q)
        if isinstance(out, dict):
            out['town'] = brief(u)
        return out
    S.GET_AUTH['/me'] = h_me


# ---------------------------------------------------------------- state
def T():
    t = S.DB['town']
    for k, v in (('well', 0), ('well_goal', WELL_GOAL), ('charge', 0), ('surge_goal', SURGE_GOAL), ('lamp', 0),
                 ('lamp_goal', LAMP_GOAL), ('surge_until', 0), ('wish_until', 0), ('lantern_until', 0),
                 ('feed', []), ('wishes', 0), ('surges', 0), ('lanterns', 0)):
        t.setdefault(k, v)
    return t


def L(u):
    """The player's town fields."""
    t = u.setdefault('tl', {})
    t.setdefault('skills', {s: 0 for s in SKILLS})
    for s in SKILLS:
        t['skills'].setdefault(s, 0)
    if not t.get('backfill'):
        t['backfill'] = 1
        t['skills']['mining'] = max(t['skills']['mining'], int(u.get('xp', 0)))
    for k, v in (('buffs', {}), ('tonics', 0), ('heard', {}), ('found', {}), ('well', {}), ('sit', 0), ('rest_t', 0),
                 ('last_practice', None), ('spar', {}), ('drill', {}), ('ribbons', {}), ('rival', {}),
                 ('contracts', {}), ('rep', 0), ('meals', 0)):
        t.setdefault(k, v)
    return t


def now():
    return S.now()


def _rng(*parts):
    return random.Random(S._seed(*parts))


def feed(text, kind='news'):
    f = T()['feed']
    f.append({'t': int(now()), 'text': text, 'kind': kind})
    del f[:-FEED_MAX]


def buff_left(u, name):
    return max(0, int(L(u)['buffs'].get(name, 0) - now()))


def give_buff(u, name, secs):
    L(u)['buffs'][name] = now() + secs


def surge_on():
    return now() < T()['surge_until']


def wish_on():
    return now() < T()['wish_until']


def lantern_on():
    return now() < T()['lantern_until']


def xp_mult(u):
    m = 1.0
    if buff_left(u, 'rested'):
        m *= REST_MULT
    if buff_left(u, 'meal'):
        m *= MEAL_MULT
    if surge_on():
        m *= SURGE_MULT
    return m


def skill_level(xp):
    lvl = 1                         # skills keep the original curve (25 x level squared); E09 is the player level
    while 25 * lvl * lvl <= xp and lvl < SKILL_CAP:
        lvl += 1
    return lvl


def skills_view(u):
    sk = L(u)['skills']
    out = []
    for s in SKILLS:
        xp = int(sk[s])
        lvl = skill_level(xp)
        out.append({'id': s, 'name': SKILL_NAMES[s], 'xp': xp, 'level': lvl,
                    'next': 0 if lvl >= SKILL_CAP else 25 * lvl * lvl, 'floor': 25 * (lvl - 1) * (lvl - 1) if lvl > 1 else 0})
    return out


def total_level(u):
    return sum(skill_level(L(u)['skills'][s]) for s in SKILLS)


def add_skill_xp(u, skill, n):
    if n <= 0:
        return None
    sk = L(u)['skills']
    before = skill_level(sk[skill])
    sk[skill] = int(sk[skill] + n)
    after = skill_level(sk[skill])
    if after > before:
        if after >= SKILL_CAP and before < SKILL_CAP:
            skill_cape(u, skill)
        if after % 5 == 0 or after == SKILL_CAP:
            feed('%s reached %s level %d!' % (u['username'], SKILL_NAMES[skill], after), 'level')
        return {'skill': skill, 'name': SKILL_NAMES[skill], 'level': after}
    return None


CAPE_COLOURS = {'mining': ('#4a3a2a', '#c8a030'), 'fishing': ('#1f4a6b', '#7fd0e0'), 'forging': ('#6b2a1f', '#ff9a3c'),
                'delving': ('#2a2240', '#a070ff'), 'duels': ('#5a1f2a', '#e0e0e0'), 'hunting': ('#2f4a24', '#d8c070')}


def skill_cape(u, skill):
    """1.5: the first time a skill reaches 99 the player gets that skill's cape (bound, cosmetic only)."""
    got = L(u).setdefault('capes', {})
    if got.get(skill) or not hasattr(S, 'IG'):
        return None
    got[skill] = int(now())
    main, trim = CAPE_COLOURS.get(skill, ('#333333', '#ffd36b'))
    rec = S.IG.roll(S._seed('skillcape', skill, u['uid']), family='cape', rarity='Mythic')
    rec['x'].update({'length': 0.9, 'hem': 'straight', 'edge_trim': True, 'emblem': 'star', 'mantle': False})
    rec.update({'palette': 'Mastery', 'pattern': 'trimmed', 'finish': 0.0, 'material': 'fine cloth', 'attrs': ['Glowing'],
                'name': '%s Cape' % SKILL_NAMES[skill], 'colours': dict(main=main, second=trim, trim=trim, glow=trim)})
    item = S._new_item(u, rec, 'skill99', 'Earned by %s for reaching %s level 99' % (u['username'], SKILL_NAMES[skill]), bound=True)
    feed('%s reached 99 %s and earned the %s Cape!' % (u['username'], SKILL_NAMES[skill], SKILL_NAMES[skill]), 'level')
    return item


# ---------------------------------------------------------------- route wrappers
def _skilled(fn, path):
    skill, flat = ROUTE_SKILL[path]

    def w(u, b):
        xp0 = u.get('xp', 0)
        L(u)['sit'] = 0          # working gets you up off the bench
        out = fn(u, b)
        if not isinstance(out, dict) or out.get('ok') is False:
            return out
        gained = u.get('xp', 0) - xp0
        bonus = 0
        if gained > 0:
            mult = xp_mult(u)
            if mult > 1.0:
                bonus = int(round(gained * (mult - 1.0)))
                if bonus:
                    u['xp'] += bonus
                    out['xp_bonus'] = bonus
        elif _did_something(path, out):
            gained = int(round(flat * xp_mult(u)))
        up = add_skill_xp(u, skill, gained + bonus)
        if up:
            out['skill_up'] = up
        S.save()
        return out
    return w


def _did_something(path, out):
    if path == '/fish/reel':
        return bool(out.get('caught'))
    if path == '/mine/strike':
        return False
    return True


def _mine_wrap(fn):
    def w(u, b):
        t = L(u)
        streak0 = u.get('streak', 0)
        c = S.CHALLENGES.get(b.get('id') or '')
        tier = c['challenge'].get('tier', 0) if c and c.get('uid') == u['uid'] else 0
        chance0 = S.SATCHEL_CHANCE
        if lantern_on():
            S.SATCHEL_CHANCE = chance0 * 2
        try:
            out = fn(u, b)
        finally:
            S.SATCHEL_CHANCE = chance0
        if not isinstance(out, dict):
            return out
        if out.get('quality') == 'miss' and streak0 > 0 and u.get('streak', 0) == 0 and t['tonics'] > 0:
            u['streak'] = streak0
            t['tonics'] -= 1
            out['tonic_saved'] = streak0
            out['tonics'] = t['tonics']
        if wish_on() and out.get('quality') not in (None, 'miss') and int(out.get('ore_gained', 0)) > 0:
            ore = S.ORES[tier - 1] if 1 <= tier <= 4 else None
            if ore:
                add = int(out['ore_gained'])
                u['ore'][ore] += add
                out['wish_ore'] = add
        S.save()
        return out
    return w


def _practice_wrap(fn):
    def w(u, b):
        out = fn(u, b)
        if isinstance(out, dict) and out.get('game'):
            L(u)['last_practice'] = {'game': out['game'], 'score': int(out.get('score', 0)), 't': now()}
            S.save()
        return out
    return w


def _settle_wrap(fn):
    """Second Wind: a duel loss while it is up costs no rating (it settles in whoever's request comes first)."""
    def w(m):
        players = [S.DB['users'].get(x) for x in m.get('players', [])]
        before = {x['uid']: (dict(x['elo']), x['losses']) for x in players if x}
        out = fn(m)
        for x in players:
            if x and x['losses'] > before[x['uid']][1] and buff_left(x, 'second_wind'):
                x['elo'] = before[x['uid']][0]
                L(x)['buffs'].pop('second_wind', None)
                m.setdefault('second_wind', []).append(x['uid'])
                S.push_inbox(x, {'kind': 'news', 'text': "Sister Ilse's Second Wind kept your rating safe after that loss."})
        return out
    return w


def _beat_wrap(fn):
    def w(u, b):
        out = fn(u, b)
        if isinstance(out, dict) and out.get('ok') is not False and out.get('counted'):
            charge(1)
        return out
    return w


def charge(n):
    t = T()
    t['charge'] += n
    if t['charge'] >= t['surge_goal']:
        t['charge'] = 0
        t['surge_until'] = max(t['surge_until'], now()) + SURGE_SECS
        t['surges'] += 1
        feed('The Emblem Crystal is fully charged! CRYSTAL SURGE: double XP for an hour.', 'surge')
        S.sys_msg('CRYSTAL SURGE! The Emblem Crystal is full. Double XP for everyone for an hour.')


# ---------------------------------------------------------------- the daily and weekly picks
def spar_target(npc, day=None):
    day = day or S.day_key()
    r = _rng('spar', npc, day)
    game = r.choice(['quickdraw', 'sequence', 'sniper'])
    hard = SPAR[npc] == 'hard'
    return {'game': game, 'target': _target(game, r, hard)}


def _target(game, r, hard, drill=False):
    # scores: quickdraw sums (500 - ms) over its rounds, sequence is 100 per rune, sniper sums hit points
    if game == 'quickdraw':        # 5 rounds of (500 - reaction ms): 900 = about 320 ms a round
        return (900 if not hard else 1080) + (60 if drill else 0) + r.randint(0, 4) * 10
    if game == 'sequence':         # 100 per rune remembered
        return (500 if not hard else 700) + (200 if drill else 0) + r.randint(0, 2) * 100
    return (760 if not hard else 940) + (60 if drill else 0) + r.randint(0, 5) * 10   # sniper: 12 veins, up to 100 each


def drill_target(day=None):
    day = day or S.day_key()
    r = _rng('drill', day)
    game = r.choice(['quickdraw', 'sequence', 'sniper'])
    return {'game': game, 'target': _target(game, r, True, drill=True)}


def contracts(week=None):
    week = week or S.week_key()
    r = _rng('contracts', week)
    ores = r.sample(sorted({c[0] for c in CONTRACT_POOL}), 3)          # three different ores each week
    picks = [r.choice([c for c in CONTRACT_POOL if c[0] == o]) for o in ores]
    out = []
    for i, (ore, qty, why) in enumerate(picks):
        rew_ore = {'coal': 'iron', 'iron': 'crystal', 'crystal': 'void', 'void': 'crystal'}[ore]
        rew_qty = max(1, {'coal': qty // 6, 'iron': qty // 6, 'crystal': qty // 6, 'void': qty * 2}[ore])
        out.append({'id': '%s-%d' % (week, i), 'ore': ore, 'qty': qty, 'why': why, 'clerk': 'odo' if i % 2 == 0 else 'fenna',
                    'reward': {'ore': rew_ore, 'qty': rew_qty, 'skill': 'mining', 'xp': qty * {'coal': 2, 'iron': 4, 'crystal': 12, 'void': 60}[ore],
                               'satchel': i == 2}})
    return out


def rumour(npc, day=None):
    """Today's line from one wandering townsperson. Two of the five hint at a real find."""
    day = day or S.day_key()
    order = list(WANDERERS)
    r = _rng('rumour', day)
    r.shuffle(order)
    places = list(SEARCH_PLACES)
    r.shuffle(places)
    idx = order.index(npc)
    if idx < 2:
        p = places[idx]
        return {'kind': 'treasure', 'place': p, 'text': _rng('rline', day, npc).choice(TREASURE_LINES).format(p=SEARCH_PLACES[p])}
    rr = _rng('tline', day, npc)
    if idx < 4:
        return {'kind': 'tip', 'text': rr.choice(TIP_LINES).format(ore=S.forecast()['ore'])}
    return {'kind': 'lore', 'text': rr.choice(LORE_LINES)}


def pick_rival(u):
    week = S.week_key()
    rv = L(u)['rival']
    if rv.get('week') == week:
        return rv
    mine = sum(u['elo'].values()) / max(1, len(u['elo']))
    best, best_d = None, None
    for x in S.DB['users'].values():
        if x['uid'] == u['uid'] or now() - x.get('last_seen', 0) > 7 * 86400 or x.get('flagged'):
            continue
        d = abs(sum(x['elo'].values()) / max(1, len(x['elo'])) - mine)
        if best is None or d < best_d or (d == best_d and x['uid'] < best['uid']):
            best, best_d = x, d
    rv.clear()
    rv.update({'week': week, 'uid': best['uid'] if best else '', 'name': best['username'] if best else '', 'beaten': False,
               'since': now()})
    return rv


def rival_beaten(u, rv):
    if not rv.get('uid'):
        return False
    for m in S.DB['matches'].values():
        if m.get('state') != 'settled' or m.get('created', 0) < rv.get('since', 0):
            continue
        if set(m['players']) == {u['uid'], rv['uid']} and (m.get('result') or {}).get('winner') == u['username']:
            return True
    return False


# ---------------------------------------------------------------- views
def brief(u):
    t = T()
    lt = L(u)
    return {'surge': max(0, int(t['surge_until'] - now())), 'wish': max(0, int(t['wish_until'] - now())),
            'lantern': max(0, int(t['lantern_until'] - now())), 'total_level': total_level(u),
            'buffs': {k: buff_left(u, k) for k in ('rested', 'meal', 'second_wind', 'bread') if buff_left(u, k)},
            'tonics': lt['tonics'], 'xp_mult': round(xp_mult(u), 2)}


def h_town(u, q):
    t = T()
    lt = L(u)
    day, week = S.day_key(), S.week_key()
    rv = pick_rival(u)
    if not rv.get('beaten') and rival_beaten(u, rv):
        rv['beaten'] = 'unclaimed'
    cons = []
    for c in contracts():
        d = dict(c)
        d['have'] = int(u['ore'].get(c['ore'], 0))
        d['done'] = lt['contracts'].get(c['id'], False)
        cons.append(d)
    spar = {}
    for npc in SPAR:
        s = spar_target(npc)
        s['beaten'] = npc in lt['spar'].get(day, [])
        spar[npc] = s
    drill = drill_target()
    drill['beaten'] = lt['drill'].get(day, False)
    ribbons = lt['ribbons'].get(week, {'n': 0, 'claimed': False})
    fc = S.forecast()
    S.save()
    return {'ok': True, 'npcs': {k: {'name': v['name'], 'role': v['role'], 'kind': v['kind']} for k, v in NPCS.items()},
            'brief': brief(u), 'skills': skills_view(u), 'total_level': total_level(u),
            'well': {'pool': t['well'], 'goal': t['well_goal'], 'mine_today': lt['well'].get(day, 0), 'daily': WELL_DAILY},
            'crystal': {'charge': t['charge'], 'goal': t['surge_goal']},
            'lamp': {'fuel': t['lamp'], 'goal': t['lamp_goal']},
            'forecast': {'ore': fc['ore'], 'say': fc['say']},
            'contracts': cons, 'rep': lt['rep'], 'spar': spar, 'drill': drill,
            'ribbons': {'n': ribbons['n'], 'need': RIBBONS_FOR_SATCHEL, 'claimed': ribbons['claimed']},
            'rival': {'name': rv.get('name', ''), 'beaten': rv.get('beaten', False)},
            'heal_ready': lt['buffs'].get('healed_day') != day and not buff_left(u, 'second_wind'),
            'tonic_cost': TONIC_COST, 'tonics': lt['tonics'], 'tonic_max': TONIC_MAX,
            'fish': {k: v for k, v in (u.get('fish') or {}).items() if v > 0},
            'heard': [k for k, v in lt['heard'].items() if v == day],
            'feed': list(reversed(t['feed'][-15:]))}


# ---------------------------------------------------------------- talking and rumours
def h_talk(u, b):
    npc = str(b.get('npc', ''))
    if npc not in NPCS:
        raise S.ApiError('no_npc', 'Nobody by that name here.')
    lt = L(u)
    info = NPCS[npc]
    day = S.day_key()
    lines = []
    out = {'ok': True, 'npc': npc, 'name': info['name'], 'role': info['role'], 'kind': info['kind']}
    k = info['kind']
    if k == 'wander':
        rm = rumour(npc)
        lt['heard'][npc] = day
        lines.append(rm['text'])
        out['rumour'] = {'kind': rm['kind'], 'place': rm.get('place', '')}
        if rm['kind'] == 'treasure' and lt['found'].get(day + ':' + rm['place']):
            lines.append("(You already searched there today.)")
    elif k == 'foreman':
        fc = S.forecast()
        lines.append(fc['say'])
        lines.append("Every vein you crack teaches you something. Mining level %d, and climbing." % skill_level(lt['skills']['mining']))
    elif k == 'crier':
        f = T()['feed']
        lines.append(f[-1]['text'] if f else 'Hear ye! Nothing much to report. Go make some news!')
    elif k == 'healer':
        lines.append("Duelling is rough on the body. Come see me before a duel and your next loss won't cost you any rating.")
    elif k == 'spar':
        s = spar_target(npc)
        lines.append("Fancy a round? Today I'm practising %s. Score %d or more in practice and come tell me." % (
            _game_name(s['game']), s['target']))
    elif k == 'scout':
        rv = pick_rival(u)
        lines.append(("Your rival this week is %s. Beat them in a duel and the whole town will hear of it." % rv['name'])
                     if rv.get('name') else "No rival for you yet. Not many duellists about this week.")
    elif k == 'clerk':
        lines.append("The town needs ore. Fill a contract and you'll be paid in better ore and a good name.")
    elif k == 'cook':
        lines.append("Bring me any fish and I'll cook it up. A good meal and you'll learn 15% faster for twenty minutes.")
    elif k == 'lamp':
        t = T()
        lines.append("The street needs %d crystal ore to light every lamp. %d so far. A full street means a Lantern Night." % (
            t['lamp_goal'], t['lamp']))
    elif k == 'herbs':
        lines.append("My tonics keep your rhythm. Miss a strike and the tonic keeps your streak alive. 4 iron and 1 crystal a bottle.")
    elif k == 'champion':
        d = drill_target()
        lines.append("Today's drill: %s, %d points or more. Show me in practice." % (_game_name(d['game']), d['target']))
    elif k == 'host':
        lines.append("Plant a seed and read the flowers. Hot/Cold or Flower Poker, love?")
    out['lines'] = lines
    S.save()
    return out


def _game_name(g):
    return {'quickdraw': 'Quickdraw', 'sequence': 'Rune Sequence', 'sniper': 'Vein Sniper', 'strikeoff': 'Strike-Off'}.get(g, g)


def h_search(u, b):
    place = str(b.get('place', ''))
    lt = L(u)
    day = S.day_key()
    hit = None
    for npc in WANDERERS:
        rm = rumour(npc)
        if rm['kind'] == 'treasure' and rm['place'] == place and lt['heard'].get(npc) == day:
            hit = npc
    if not hit:
        return {'ok': True, 'found': False}
    key = day + ':' + place
    if lt['found'].get(key):
        return {'ok': True, 'found': False, 'already': True}
    lt['found'] = {k: v for k, v in lt['found'].items() if k.startswith(day)}
    lt['found'][key] = True
    r = random.Random()
    lvl = skill_level(lt['skills']['mining'])
    reward = {'coal': r.randint(8, 16), 'iron': r.randint(3, 8)}
    if lvl >= 8 or r.random() < 0.3:
        reward['crystal'] = r.randint(1, 3)
    if r.random() < 0.04:
        reward['void'] = 1
    for o, n in reward.items():
        u['ore'][o] += n
    out = {'ok': True, 'found': True, 'place': place, 'reward': reward, 'from': NPCS[hit]['name']}
    S.W(u)
    if r.random() < 0.12 and u['satchels'] < S.SATCHEL_MAX:
        u['satchels'] += 1
        out['satchel'] = u['satchels']
    S.save()
    return out


# ---------------------------------------------------------------- shared goals
def h_well(u, b):
    amt = S.to_int(b.get('amount'), 0)
    lt = L(u)
    day = S.day_key()
    lt['well'] = {d: v for d, v in lt['well'].items() if d == day}
    left = WELL_DAILY - lt['well'].get(day, 0)
    if amt < 1 or amt > left:
        raise S.ApiError('well_full', 'The well takes up to %d Emblems a day from you. %d left today.' % (WELL_DAILY, max(0, left)))
    S.move(S.U(u['uid']), 'burn', amt, 'wishing_well')
    lt['well'][day] = lt['well'].get(day, 0) + amt
    t = T()
    t['well'] += amt
    out = {'ok': True, 'tossed': amt, 'pool': t['well'], 'goal': t['well_goal'], 'balance': u['balance']}
    if t['well'] >= t['well_goal']:
        t['well'] = 0
        t['wish_until'] = max(t['wish_until'], now()) + WISH_SECS
        t['wishes'] += 1
        feed('%s made the Wishing Well overflow! WISH HOUR: double ore from every strike for an hour.' % u['username'], 'wish')
        S.sys_msg('WISH HOUR! %s filled the Wishing Well. Double ore for everyone for an hour.' % u['username'])
        out['wish'] = True
    S.save()
    return out


def h_lamp(u, b):
    amt = S.to_int(b.get('amount'), 0)
    if amt < 1 or amt > 50:
        raise S.ApiError('bad_amount', 'Give between 1 and 50 crystal ore.')
    if u['ore']['crystal'] < amt:
        raise S.ApiError('not_enough_ore', 'Not enough crystal ore.')
    t = T()
    if lantern_on():
        raise S.ApiError('lamps_lit', 'The lamps are already lit tonight.')
    u['ore']['crystal'] -= amt
    t['lamp'] += amt
    xp = amt * 6
    up = add_skill_xp(u, 'mining', xp)
    out = {'ok': True, 'fuel': t['lamp'], 'goal': t['lamp_goal'], 'xp': xp}
    if up:
        out['skill_up'] = up
    if t['lamp'] >= t['lamp_goal']:
        t['lamp'] = 0
        t['lantern_until'] = now() + LANTERN_SECS
        t['lanterns'] += 1
        feed('%s lit the last lamp! LANTERN NIGHT: satchels turn up twice as often for two hours.' % u['username'], 'lantern')
        S.sys_msg('LANTERN NIGHT! %s lit the last lamp. Satchels drop twice as often for two hours.' % u['username'])
        out['lantern'] = True
    S.save()
    return out


# ---------------------------------------------------------------- personal buffs
def h_rest(u, b):
    lt = L(u)
    phase = str(b.get('phase', 'sit'))
    if phase == 'sit':
        lt['sit'] = now()
        S.save()
        return {'ok': True, 'sitting': True, 'need': REST_SIT}
    if not lt['sit'] or now() - lt['sit'] < REST_SIT:
        lt['sit'] = 0
        return {'ok': True, 'rested': False, 'message': 'Sit a little longer to feel rested.'}
    lt['sit'] = 0
    give_buff(u, 'rested', REST_SECS)
    S.save()
    return {'ok': True, 'rested': True, 'secs': REST_SECS, 'brief': brief(u)}


FISH_ALIASES = {}            # other fishing grounds' fish -> the lake fish of the same rank (town_world fills it)


def fish_rank(name):
    names = [f[0] for f in S.FISH]
    name = FISH_ALIASES.get(name, name)
    return names.index(name) if name in names else 0


def h_cook(u, b):
    fish = str(b.get('fish', ''))
    have = (u.get('fish') or {}).get(fish, 0)
    if have < 1:
        raise S.ApiError('no_fish', "You don't have that fish.")
    u['fish'][fish] -= 1
    rank = fish_rank(fish)
    secs = MEAL_SECS + rank * 5 * 60
    give_buff(u, 'meal', secs)
    L(u)['meals'] += 1
    up = add_skill_xp(u, 'fishing', 5 + rank * 5)
    S.save()
    out = {'ok': True, 'meal': fish, 'secs': secs, 'brief': brief(u)}
    if up:
        out['skill_up'] = up
    return out


def h_tonic(u, b):
    lt = L(u)
    if lt['tonics'] >= TONIC_MAX:
        raise S.ApiError('tonics_full', 'You can only carry %d tonics.' % TONIC_MAX)
    for o, n in TONIC_COST.items():
        if u['ore'][o] < n:
            raise S.ApiError('not_enough_ore', 'A tonic costs 4 iron and 1 crystal.')
    for o, n in TONIC_COST.items():
        u['ore'][o] -= n
    lt['tonics'] += 1
    S.save()
    return {'ok': True, 'tonics': lt['tonics']}


def h_heal(u, b):
    lt = L(u)
    day = S.day_key()
    if lt['buffs'].get('healed_day') == day:
        raise S.ApiError('healed_today', 'Sister Ilse already patched you up today. Come back tomorrow.')
    lt['buffs']['healed_day'] = day
    give_buff(u, 'second_wind', 24 * 3600)
    S.save()
    return {'ok': True, 'second_wind': True, 'brief': brief(u)}


# ---------------------------------------------------------------- sparring, drills, ribbons, rivals
def _fresh_practice(u, game, target):
    lp = L(u)['last_practice']
    if not lp or now() - lp['t'] > 15 * 60:
        raise S.ApiError('no_practice', 'Play a practice round at Sand Duel first, then come back.')
    if lp['game'] != game:
        raise S.ApiError('wrong_game', 'That was the wrong game. Today it is %s.' % _game_name(game))
    if lp['score'] < target:
        raise S.ApiError('not_enough', 'You scored %d. You need %d.' % (lp['score'], target))


def _ribbon(u):
    lt = L(u)
    week = S.week_key()
    r = lt['ribbons'].setdefault(week, {'n': 0, 'claimed': False})
    lt['ribbons'] = {week: r}
    r['n'] += 1
    return r['n']


def h_spar(u, b):
    npc = str(b.get('npc', ''))
    if npc not in SPAR:
        raise S.ApiError('no_npc')
    lt = L(u)
    day = S.day_key()
    beaten = lt['spar'].setdefault(day, [])
    lt['spar'] = {day: beaten}
    if npc in beaten:
        raise S.ApiError('already_beaten', 'You already beat %s today.' % NPCS[npc]['name'])
    s = spar_target(npc)
    _fresh_practice(u, s['game'], s['target'])
    beaten.append(npc)
    hard = SPAR[npc] == 'hard'
    reward = {'crystal': 2} if hard else {'iron': 5}
    for o, n in reward.items():
        u['ore'][o] += n
    out = {'ok': True, 'beaten': npc, 'reward': reward}
    up = add_skill_xp(u, 'duels', 80 if hard else 40)
    if up:
        out['skill_up'] = up
    if len(beaten) == len(SPAR):
        out['ribbon'] = _ribbon(u)
    S.save()
    return out


def h_drill(u, b):
    lt = L(u)
    day = S.day_key()
    if lt['drill'].get(day):
        raise S.ApiError('already_beaten', "You already passed today's drill.")
    d = drill_target()
    _fresh_practice(u, d['game'], d['target'])
    lt['drill'] = {day: True}
    out = {'ok': True, 'ribbon': _ribbon(u)}
    up = add_skill_xp(u, 'duels', 120)
    if up:
        out['skill_up'] = up
    S.save()
    return out


def h_ribbons(u, b):
    lt = L(u)
    week = S.week_key()
    r = lt['ribbons'].get(week, {'n': 0, 'claimed': False})
    if r['claimed']:
        raise S.ApiError('claimed', 'You already traded in your ribbons this week.')
    if r['n'] < RIBBONS_FOR_SATCHEL:
        raise S.ApiError('not_enough', 'You need %d ribbons this week. You have %d.' % (RIBBONS_FOR_SATCHEL, r['n']))
    S.W(u)
    if u['satchels'] >= S.SATCHEL_MAX:
        raise S.ApiError('satchels_full', 'Open some satchels first.')
    r['claimed'] = True
    lt['ribbons'] = {week: r}
    u['satchels'] += 1
    feed("%s earned Varga's ribbon satchel this week." % u['username'], 'ribbon')
    S.save()
    return {'ok': True, 'satchel': u['satchels']}


def h_rival(u, b):
    rv = pick_rival(u)
    if rv.get('beaten') is True:
        raise S.ApiError('claimed', 'You already claimed this week.')
    if not rival_beaten(u, rv):
        raise S.ApiError('not_yet', 'Beat %s in a duel first.' % (rv.get('name') or 'your rival'))
    rv['beaten'] = True
    S.W(u)
    out = {'ok': True}
    if u['satchels'] < S.SATCHEL_MAX:
        u['satchels'] += 1
        out['satchel'] = u['satchels']
    up = add_skill_xp(u, 'duels', 150)
    if up:
        out['skill_up'] = up
    feed('%s beat their rival %s at Sand Duel!' % (u['username'], rv['name']), 'rival')
    S.save()
    return out


def h_contract(u, b):
    cid = str(b.get('id', ''))
    c = next((c for c in contracts() if c['id'] == cid), None)
    if not c:
        raise S.ApiError('no_contract', 'That contract has ended.')
    lt = L(u)
    if lt['contracts'].get(cid):
        raise S.ApiError('done', 'You already filled that contract.')
    if u['ore'][c['ore']] < c['qty']:
        raise S.ApiError('not_enough_ore', 'You need %d %s ore.' % (c['qty'], c['ore']))
    week = S.week_key()
    lt['contracts'] = {k: v for k, v in lt['contracts'].items() if k.startswith(week)}
    lt['contracts'][cid] = True
    u['ore'][c['ore']] -= c['qty']
    rw = c['reward']
    u['ore'][rw['ore']] += rw['qty']
    lt['rep'] += 1
    out = {'ok': True, 'reward': rw, 'rep': lt['rep']}
    up = add_skill_xp(u, rw['skill'], rw['xp'])
    if up:
        out['skill_up'] = up
    if rw.get('satchel'):
        S.W(u)
        if u['satchels'] < S.SATCHEL_MAX:
            u['satchels'] += 1
            out['satchel'] = u['satchels']
    feed('%s filled a contract: %d %s for the town.' % (u['username'], c['qty'], c['ore']), 'contract')
    S.save()
    return out
