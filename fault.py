"""1.7 phase 3: Follow the Fault (master prompt D07).

D07 Follow the Fault  The Fault Vein in the mine has a seeded fracture map: each of its two faces
              (north and south) hides a fault line on a 5 x 5 grid. Every strike on a cell tells
              you which way the fault runs from there and how close you are (a dull thud, a
              crack, a loud crack), with a buzz to match. Strikes loosen ore you hold until you
              EXTRACT it, and shake the vein; SHORE it up with coal before it gives way, or the
              loose ore is lost. When two different miners find the fault on opposite faces a
              special pocket opens between them. It is awarded once: the first final strike
              opens it for both finders, and a second strike that arrives with it gets nothing new.

    GET  /fault                          the vein, your cues, the pocket
    POST /fault/strike {face, x, y}      -> cue {dir, dist, word}
    POST /fault/extract                  bank the ore you loosened
    POST /fault/shore                    2 coal: +25 stability
    POST /fault/pocket                   the final strike (finders only, once)
"""
S = None

GRID = 5
FACES = ('north', 'south')
STRIKE_COST = 6
SHORE_COAL = 2
SHORE_GAIN = 25
FOUND_ORE = 6
SETTLE = 60.0
VEIN_LIFE = 1800.0
GAP = 0.4
POCKET = {'ore': {'crystal': 4}, 'gems': {'sapphire': 1}}
WORDS = {0: 'THE FAULT!', 1: 'a loud crack', 2: 'a crack'}


def vein(t=None):
    """The current Fault Vein, renewed after a collapse settles, after the pocket, or with age."""
    t = S.now() if t is None else t
    v = S.DB.get('fault')
    if v and v.get('down_until', 0) > t:
        return v
    old = v and (t - v.get('born', 0) > VEIN_LIFE or v.get('down_until') or (v.get('done') and t - v['done'] > 20))
    if not v or old:
        n = (v or {}).get('n', 0) + 1
        v = {'n': n, 'born': t, 'stability': 100, 'faces': {f: None for f in FACES}, 'players': {},
             'pocket': None, 'done': 0, 'down_until': 0}
        S.DB['fault'] = v
    return v


def fault_cell(n, face):
    s = S._seed('fault', n, face)
    return s % GRID, (s // GRID) % GRID


def cue(n, face, x, y):
    fx, fy = fault_cell(n, face)
    dx, dy = fx - x, fy - y
    dist = max(abs(dx), abs(dy))
    d = ('up' if dy < 0 else 'down' if dy > 0 else '') + ('-' if dx and dy else '') + ('left' if dx < 0 else 'right' if dx > 0 else '')
    return {'x': x, 'y': y, 'dir': d, 'dist': dist, 'word': WORDS.get(dist, 'a dull thud'),
            'buzz': {0: 400, 1: 160, 2: 60}.get(dist, 0)}


def _me(v, u):
    return v['players'].setdefault(u['uid'], {'face': None, 'cues': [], 'loose': 0, 'last': 0})


def view(u, t=None):
    v = vein(t)
    t = S.now() if t is None else t
    p = v['players'].get(u['uid']) or {'face': None, 'cues': [], 'loose': 0}
    faces = {}
    for f in FACES:
        who = v['faces'][f]
        faces[f] = {'found': who is not None, 'by': S.DB['users'][who]['username'] if who in S.DB['users'] else ''}
    pk = v['pocket']
    return {'n': v['n'], 'stability': v['stability'], 'faces': faces, 'face': p['face'], 'cues': p['cues'][-25:],
            'loose': p['loose'], 'ore': ore_of(v), 'settling': max(0, int(v.get('down_until', 0) - t)),
            'pocket': None if not pk else {'open': True, 'finders': [S.DB['users'][x]['username'] for x in pk['finders'] if x in S.DB['users']],
                                           'claimed': pk['claimed'], 'mine': u['uid'] in pk['finders']}}


def ore_of(v):
    return ('iron', 'crystal')[v['n'] % 2]


def h_fault(u, q):
    return dict(view(u), ok=True)


def h_strike(u, b):
    t = S.now()
    v = vein(t)
    if v.get('down_until', 0) > t:
        raise S.ApiError('settling', 'The vein is settling after the collapse. Try again in %d seconds.' % int(v['down_until'] - t))
    face = str(b.get('face', ''))
    if face not in FACES:
        raise S.ApiError('bad_face', 'Pick a face: north or south.')
    x, y = S.to_int(b.get('x'), -1), S.to_int(b.get('y'), -1)
    if not (0 <= x < GRID and 0 <= y < GRID):
        raise S.ApiError('bad_cell', 'Strike inside the vein.')
    p = _me(v, u)
    if t - p['last'] < GAP:
        raise S.ApiError('too_fast', 'Catch your breath between strikes.', 429)
    if p['face'] and p['face'] != face and p['loose']:
        raise S.ApiError('extract_first', 'Extract what you loosened before you change faces.')
    p['face'], p['last'] = face, t
    c = cue(v['n'], face, x, y)
    p['cues'] = [k for k in p['cues'] if (k['x'], k['y']) != (x, y)][-24:] + [c]
    out = {'ok': True, 'cue': c}
    v['stability'] -= STRIKE_COST
    if c['dist'] == 0:
        if v['faces'][face] is None:
            v['faces'][face] = u['uid']
            p['loose'] += FOUND_ORE
            out['found'] = True
            others = [w for f, w in v['faces'].items() if f != face and w]
            if others and others[0] != u['uid'] and not v['pocket']:
                v['pocket'] = {'finders': [others[0], u['uid']], 'claimed': None}
                out['pocket_open'] = True
    else:
        p['loose'] += 1
    S.act(u, 'mine')
    if v['stability'] <= 0:
        out['collapsed'] = True
        out['lost'] = p['loose']
        for q in v['players'].values():
            q['loose'] = 0
        v['stability'] = 0
        v['down_until'] = t + SETTLE
    S.save()
    return dict(out, fault=view(u, t))


def h_extract(u, b):
    v = vein()
    p = _me(v, u)
    n = p['loose']
    if n <= 0:
        raise S.ApiError('nothing_loose', 'Strike the vein first.')
    p['loose'] = 0
    o = ore_of(v)
    u['ore'][o] = u['ore'].get(o, 0) + n
    u['xp'] += 2 * n
    S.save()
    return {'ok': True, 'ore': {o: n}, 'ore_inv': u['ore'], 'xp_gain': 2 * n, 'xp': u['xp'], 'fault': view(u)}


def h_shore(u, b):
    v = vein()
    if v.get('down_until', 0) > S.now():
        raise S.ApiError('settling', 'Too late to shore it: wait for the dust to settle.')
    if v['stability'] >= 100:
        raise S.ApiError('steady', 'The vein is steady.')
    S.pay_ore(u, {'coal': SHORE_COAL})
    v['stability'] = min(100, v['stability'] + SHORE_GAIN)
    S.save()
    return {'ok': True, 'fault': view(u)}


def h_pocket(u, b):
    v = vein()
    pk = v.get('pocket')
    if not pk or u['uid'] not in pk['finders']:
        raise S.ApiError('no_pocket', 'Only the two miners who found the fault can open the pocket.')
    if pk['claimed']:                               # the other finder's strike got there first
        return {'ok': True, 'already': True, 'by': S.DB['users'][pk['claimed']]['username'], 'fault': view(u)}
    pk['claimed'] = u['uid']                        # claimed before anything is granted
    for uid in pk['finders']:
        w = S.DB['users'][uid]
        for o, n in POCKET['ore'].items():
            w['ore'][o] = w['ore'].get(o, 0) + n
        for g, n in POCKET['gems'].items():
            w['gems'][g] = w['gems'].get(g, 0) + n
    v['done'] = S.now()                             # a fresh vein forms a little later
    S.save()
    return {'ok': True, 'opened': True, 'got': POCKET, 'ore': u['ore'], 'gems': u['gems'], 'fault': view(u)}


def install(g):
    global S
    import sys
    S = sys.modules[g['__name__']]
    g['GET_AUTH']['/fault'] = h_fault
    g['POST_AUTH'].update({'/fault/strike': h_strike, '/fault/extract': h_extract, '/fault/shore': h_shore,
                           '/fault/pocket': h_pocket})
