"""fiftyfiveXtwo town life fuzz + playthrough: throws odd input at every town/world route, plays a
long simulated week, and checks the economy rules hold the whole time:
  - no route crashes (only clean ApiErrors)
  - the Emblem ledger always balances and nothing new is minted by town features
  - ore, fish, satchels, tonics and balances never go negative or past their caps
Run:  python test_town_fuzz.py
"""
import os, sys, tempfile, importlib, random, time, copy, json

for k in list(os.environ):
    if k.startswith('FIFTYFIVEXTWO_'):
        del os.environ[k]
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ['FIFTYFIVEXTWO_DATA_FILE'] = tempfile.mktemp(suffix='.json')
os.environ.pop('DATABASE_URL', None)
sys.path.insert(0, HERE)
S = importlib.import_module('server')
TL = importlib.import_module('town_life')
TC = importlib.import_module('town_collect')
TW = importlib.import_module('town_world')
E = S.ApiError
CLOCK = [time.time()]
S.now = lambda: CLOCK[0]
S.save = lambda *a, **k: None
RESULTS = []
P = S.POST_AUTH
G = S.GET_AUTH
TOWN_ROUTES = sorted(p for p in P if p.startswith('/town/') or p.startswith('/world/'))
TOWN_GETS = sorted(p for p in G if p.startswith('/town') or p.startswith('/world'))


def tick(s):
    CLOCK[0] += s


def check(name, fn):
    try:
        RESULTS.append(('PASS', name, fn() or ''))
    except Exception as e:
        import traceback
        traceback.print_exc()
        RESULTS.append(('FAIL', name, repr(e)))


N = [0]
def reg():
    N[0] += 1
    ip = '10.%d.%d.7' % (N[0] // 200, N[0] % 200)
    S.REQ.ip = ip
    S.h_register({'username': 'fz%03d' % N[0], 'password': 'secret123', 'dob': '1990-01-01', 'terms_accepted': True, 'terms_version': '2026-11-21'}, ip)
    u = S.DB['users'][S.DB['names']['fz%03d' % N[0]]]
    u['created'] -= 72 * 3600
    S.note_ip(u, ip)
    TL.L(u)
    return u


def minted():
    return -S.DB['accounts'].get('mint', 0)


def balanced():
    held = sum(x['balance'] for x in S.DB['users'].values())
    return sum(S.DB['accounts'].values()) + held == 0


def sane(u):
    bad = []
    for o, n in u['ore'].items():
        if n < 0:
            bad.append('ore %s %d' % (o, n))
    for f, n in (u.get('fish') or {}).items():
        if n < 0:
            bad.append('fish %s %d' % (f, n))
    if u['balance'] < 0:
        bad.append('balance %d' % u['balance'])
    if u.get('satchels', 0) > S.SATCHEL_MAX or u.get('satchels', 0) < 0:
        bad.append('satchels %d' % u.get('satchels', 0))
    lt = TL.L(u)
    if lt['tonics'] > TL.TONIC_MAX or lt['tonics'] < 0:
        bad.append('tonics %d' % lt['tonics'])
    return bad


WEIRD = [None, -1, 0, 1, 2, 10, 50, 999999999, -999999999, 1.5, '1', '-5', 'abc', '', [], {}, True, False,
         'coal', 'iron', 'crystal', 'void', 'bakery', 'ferry', 'watchtower', 'marsh', 'lake', 'sit', 'up',
         'wren', 'healer', 'dorran', 'kestrel', 'mining', 'fishing', '__proto__', '../x', 'x' * 5000]
KEYS = ['amount', 'ore', 'project', 'npc', 'spot', 'phase', 'fish', 'id', 'skill', 'answer', 'match', 'pick',
        'pot', 'seed', 'kind', 'place', 'hollow', 'tier', 'mentor', 'name', 'level']


def t_fuzz():
    rng = random.Random(55)
    users = [reg() for _ in range(4)]
    for u in users:
        S.move('mint', S.U(u['uid']), 500, 'test')
        for o in u['ore']:
            u['ore'][o] = 300
        u['fish'] = {f[0]: 5 for f in S.FISH}
    base = minted()
    crashes = {}
    calls = 0
    for rnd in range(40):
        for path in TOWN_ROUTES:
            for _ in range(6):
                u = rng.choice(users)
                body = {k: rng.choice(WEIRD) for k in rng.sample(KEYS, rng.randint(0, 4))}
                calls += 1
                try:
                    with S.DB_LOCK:
                        P[path](u, body)
                except E:
                    pass
                except Exception as e:
                    crashes.setdefault(path, '%r body=%s' % (e, json.dumps(body, default=str)[:200]))
        for path in TOWN_GETS:
            for u in users:
                try:
                    G[path](u, {})
                except E:
                    pass
                except Exception as e:
                    crashes.setdefault('GET ' + path, repr(e))
        tick(rng.randint(30, 9000))
        for u in users:
            b = sane(u)
            assert not b, (u['username'], b)
        assert balanced(), 'ledger out of balance after round %d' % rnd
    assert not crashes, crashes
    assert minted() == base, 'town routes minted %d Emblems' % (minted() - base)
    return '%d odd calls over %d routes: no crash, ledger balanced, nothing minted, nothing negative' % (calls, len(TOWN_ROUTES))


def t_rest_needs_sitting_still():
    u = reg()
    P['/town/rest'](u, {'phase': 'sit'})
    tick(TL.REST_SIT + 1)
    r = P['/town/rest'](u, {'phase': 'up'})
    assert r['rested'], r
    # sit, then go off and mine, then claim: no rest
    TL.L(u)['buffs'].pop('rested', None)
    P['/town/rest'](u, {'phase': 'sit'})
    tick(3)
    u['ore']['coal'] += 0
    try:
        S.POST_AUTH['/mine/strike'](u, {'vein': 0})
    except E:
        pass
    tick(TL.REST_SIT + 1)
    r = P['/town/rest'](u, {'phase': 'up'})
    assert not r['rested'], 'got Well Rested while mining: %r' % r
    return 'Well Rested only after really sitting; getting up to mine resets the bench'


def t_cook_marsh_fish():
    u = reg()
    u['fish'] = {TW.MARSH_FISH[-1]: 1, S.FISH[-1][0]: 1}
    a = P['/town/cook'](u, {'fish': S.FISH[-1][0]})
    TL.L(u)['buffs'].pop('meal', None)
    b = P['/town/cook'](u, {'fish': TW.MARSH_FISH[-1]})
    assert b['secs'] == a['secs'], (a['secs'], b['secs'])
    return 'a Saltmarsh fish cooks as well as its lake cousin (%ds)' % b['secs']


def t_week_playthrough():
    rng = random.Random(7)
    us = [reg() for _ in range(12)]
    for u in us:
        S.move('mint', S.U(u['uid']), 300, 'test')
        for o in u['ore']:
            u['ore'][o] = 2000
        u['ore']['void'] = 20
        u['fish'] = {f[0]: 3 for f in S.FISH}
    base = minted()
    errs = {}
    plan = [('/town/well', lambda: {'amount': rng.randint(1, 5)}),
            ('/town/lamp', lambda: {'amount': rng.randint(1, 20)}),
            ('/town/tonic', lambda: {}),
            ('/town/heal', lambda: {}),
            ('/town/cook', lambda: {'fish': rng.choice(S.FISH)[0]}),
            ('/town/rest', lambda: {'phase': rng.choice(['sit', 'up'])}),
            ('/world/donate', lambda: {'project': rng.choice(list(TW.PROJECTS)), 'ore': rng.choice(['coal', 'iron', 'crystal', 'void']), 'amount': rng.randint(1, 300)}),
            ('/world/bread', lambda: {}),
            ('/world/chapter', lambda: {}),
            ('/town/talk', lambda: {'npc': rng.choice(list(TL.NPCS))}),
            ('/town/plant', lambda: {'pot': rng.randint(0, 3)}),
            ('/town/harvest', lambda: {'pot': rng.randint(0, 3)}),
            ('/town/charter', lambda: {}),
            ('/town/ribbons', lambda: {}),
            ('/town/contract', lambda: {'id': rng.choice(['a', 'b', 'c', '0', '1', '2'])}),
            ('/world/season/claim', lambda: {}),
            ('/world/house/buy', lambda: {})]
    plan = [(p, f) for p, f in plan if p in P]
    for hour in range(24 * 8):
        for u in rng.sample(us, 6):
            p, f = rng.choice(plan)
            try:
                with S.DB_LOCK:
                    P[p](u, f())
            except E as e:
                errs[e.code] = errs.get(e.code, 0) + 1
        tick(3600)
        for u in us:
            assert not sane(u), (u['username'], sane(u))
        assert balanced()
    assert minted() == base, 'minted %d' % (minted() - base)
    done = [p for p in TW.PROJECTS if TW.done(p)]
    return 'a simulated week, 12 players, %d actions: ledger balanced, nothing minted; projects finished: %s' % (24 * 8 * 6, ', '.join(done) or 'none')


def t_alts_cant_farm():
    a, b = reg(), reg()
    S.note_ip(b, '10.99.99.1')
    S.note_ip(a, '10.99.99.1')         # same network: one person
    assert S.linked(a, b)
    a['mentor'] = b['uid']
    S.W(b)
    s0 = b['satchels']
    TC._apprentice(a, 20)
    assert b['satchels'] == s0, 'mentor got a satchel from their own alt'
    c, d = reg(), reg()
    c['mentor'] = d['uid']
    S.W(d)
    s1 = d['satchels']
    TC._apprentice(c, 20)
    assert d['satchels'] == s1 + 1, 'a real mentor still gets their satchel'
    # spectators can't call a duel their own alt is playing
    e, f = reg(), reg()
    S.note_ip(e, '10.88.88.1')
    S.note_ip(a, '10.88.88.1')
    S.DB['matches']['fz1'] = {'id': 'fz1', 'state': 'active', 'subs': {}, 'players': [a['uid'], f['uid']], 'game': 'sniper', 'stake': 0}
    try:
        P['/town/predict'](e, {'match': 'fz1', 'pick': a['uid']})
        raise AssertionError('alt called its own duel')
    except E as x:
        assert x.code == 'own_duel', x.code
    del S.DB['matches']['fz1']
    return 'no satchels for mentoring your own alt; no calling a duel your own account is in'


check('Fuzz every town and world route', t_fuzz)
check('Alt accounts cannot farm mentors or predictions', t_alts_cant_farm)
check('Bench rest needs you to sit still', t_rest_needs_sitting_still)
check('Saltmarsh fish cook properly', t_cook_marsh_fish)
check('A simulated week of town life', t_week_playthrough)

for st, name, msg in RESULTS:
    print('%s  %s - %s' % (st, name, msg))
print('TOTAL %d PASS / %d FAIL' % (sum(1 for r in RESULTS if r[0] == 'PASS'), sum(1 for r in RESULTS if r[0] == 'FAIL')))
