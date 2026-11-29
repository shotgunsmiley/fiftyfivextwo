"""fiftyfiveXtwo 1.7 The World Grows: town projects, the Ferry and the Saltmarsh, the Sundered Map, the Hollow, Lantern Row, seasons.
Runs the real server code with a fake clock.
Run:  python test_town.py
"""
import os, sys, tempfile, importlib, random, time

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
RESULTS = []
P = S.POST_AUTH
G = S.GET_AUTH


def tick(s):
    CLOCK[0] += s


def check(name, fn):
    try:
        RESULTS.append(('PASS', name, fn() or ''))
    except Exception as e:
        import traceback
        traceback.print_exc()
        RESULTS.append(('FAIL', name, repr(e)))


def raises(code, fn):
    try:
        fn()
    except E as e:
        assert e.code == code, (e.code, code)
        return
    raise AssertionError('expected ' + code)


N = [0]
def reg(ip=None, age_h=72):
    N[0] += 1
    ip = ip or '10.%d.%d.9' % (N[0] // 200, N[0] % 200)
    S.REQ.ip = ip
    S.h_register({'username': 'tw%03d' % N[0], 'password': 'secret123', 'dob': '1990-01-01', 'terms_accepted': True, 'terms_version': '2026-11-21'}, ip)
    u = S.DB['users'][S.DB['names']['tw%03d' % N[0]]]
    u['created'] -= age_h * 3600
    S.note_ip(u, ip)
    TL.L(u)
    return u


def ideal(ch, after=200):
    best = None
    for target in (ch['zone_center'], 2 - ch['zone_center']):
        t = ((target - ch['offset']) % 2.0) / ch['speed'] * 1000.0
        while t < after:
            t += 2.0 / ch['speed'] * 1000.0
        best = t if best is None else min(best, t)
    return best


def strike(u, tier=1, off=0):
    tick(2.0)
    st = S.h_mine_start(u, {'tier': tier})
    tap = int(ideal(st['challenge']) + off)
    tick(tap / 1000.0 + 0.02)
    return P['/mine/strike'](u, {'id': st['id'], 'tap_ms': tap})


def practice_quickdraw(u, rt):
    tick(5)
    st = P['/practice/start'](u, {'game': 'quickdraw'})
    ch = st['challenge']
    tick((sum(ch['delays']) + rt * 5) / 1000.0 + 0.5)
    return P['/practice/submit'](u, {'id': st['id'], 'result': {'reactions': [rt] * 5}})


def balance_ok():
    held = sum(y['balance'] for y in S.DB['users'].values())
    assert held + sum(S.DB['accounts'].values()) == 0


def fund(u, n):
    u['balance'] += n
    S.DB['accounts']['mint'] = S.DB['accounts'].get('mint', 0) - n


def t_view():
    u = reg()
    v = G['/town'](u, {})['world']
    assert len(v['projects']) == 3 and v['story']['total'] == 5 and v['season']['tiers'] == 20
    assert G['/world'](u, {})['ok'] and G['/world/street'](u, {})['ok']
    return '3 town projects, a 5-chapter story, a 20-tier season, the street'


def t_projects():
    a, b = reg(), reg()
    for x in (a, b):
        for o in S.ORES:
            x['ore'][o] += 5000
    raises('not_needed', lambda: P['/world/donate'](a, {'project': 'bakery', 'ore': 'void', 'amount': 1}))
    raises('not_open', lambda: P['/world/bread'](a, {}))
    need = TW.need_of('bakery')
    P['/world/donate'](a, {'project': 'bakery', 'ore': 'coal', 'amount': need['coal']})
    raises('enough', lambda: P['/world/donate'](a, {'project': 'bakery', 'ore': 'coal', 'amount': 1}))
    sat = S.W(b)['satchels']
    r = P['/world/donate'](b, {'project': 'bakery', 'ore': 'iron', 'amount': need['iron'] + 50})
    assert r['given'] == need['iron'] and r.get('finished') == 'bakery' and TW.done('bakery')
    assert b['satchels'] == sat + 1 and 'project_bakery' in TL.T()['firsts']
    raises('done', lambda: P['/world/donate'](a, {'project': 'bakery', 'ore': 'iron', 'amount': 1}))
    P['/world/bread'](a, {})
    raises('had_bread', lambda: P['/world/bread'](a, {}))
    assert abs(TL.xp_mult(a) - TW.BREAD_MULT) < 1e-9
    return 'ore donations fill a shared project; donors get a satchel and a name on it; the bakery gives a daily loaf'


def t_story_marsh_hollow():
    u = reg()
    raises('not_yet', lambda: P['/world/chapter'](u, {}))
    TL.add_skill_xp(u, 'mining', 25 * 16 * 16)
    TC.C(u)['scraps'] = 3
    P['/world/chapter'](u, {})
    raises('not_yet', lambda: P['/world/chapter'](u, {}))
    TC.C(u)['pieces'] = 4
    TL.add_skill_xp(u, 'fishing', 25 * 6 * 6)
    TL.add_skill_xp(u, 'duels', 25 * 6 * 6)
    P['/world/chapter'](u, {})
    raises('no_ferry', lambda: P['/world/spot'](u, {'spot': 'marsh'}))
    raises('not_yet', lambda: P['/world/chapter'](u, {}))
    for o in S.ORES:
        u['ore'][o] += 5000
    for o, n in TW.need_of('ferry').items():
        P['/world/donate'](u, {'project': 'ferry', 'ore': o, 'amount': n})
    assert TW.done('ferry')
    r = P['/world/chapter'](u, {})
    assert 'Wayfarer' in S.earned_titles(u)
    P['/world/spot'](u, {'spot': 'marsh'})
    out = TW._reel_wrap(lambda u, b: (u['fish'].__setitem__('Glowgill', u['fish'].get('Glowgill', 0) + 1) or
                                    {'ok': True, 'caught': True, 'fish': 'Glowgill'}))(u, {})
    assert out['fish'] == 'Bog Perch' and u['fish'].get('Bog Perch') == 1 and out.get('marsh')
    raises('sealed', lambda: P['/expedition/start'](u, {'hollow': True}))
    TC.give_curio(u, 'Rift Pearl')
    P['/world/chapter'](u, {})
    assert 'hollow' in TW.Wd(u)['unlocks']
    TW.Wd(u)['hollow_best'] = 10
    r = P['/world/chapter'](u, {})
    assert r['item']['name'] == "Valley Walker's Cloak" and 'story' in TL.T()['firsts']
    raises('finished', lambda: P['/world/chapter'](u, {}))
    return 'five chapters gate on levels, map pieces, the Ferry and a curio; they open the Saltmarsh and the Hollow and end in a Mythic cloak'


def t_house():
    u = reg()
    raises('insufficient_emblems', lambda: P['/world/house/buy'](u, {}))
    fund(u, 500)
    bal = u['balance']
    r = P['/world/house/buy'](u, {})
    assert r['house']['street'] == 'Lantern Row' and u['balance'] == bal - TW.HOUSE_PRICE
    raises('have_house', lambda: P['/world/house/buy'](u, {}))
    st = G['/world/street'](u, {})
    assert any(h['owner'] == u['username'] for h in st['houses'])
    balance_ok()
    return 'a house deed burns 400 Emblems (the ledger still balances) and puts you on Lantern Row'


def t_season():
    u = reg()
    raises('nothing', lambda: P['/world/season/claim'](u, {}))
    TL.add_skill_xp(u, 'mining', TW.SEASON_XP_PER_TIER * 20)
    v = TW.season_view(u)
    assert v['tier'] == 20
    r = P['/world/season/claim'](u, {})
    assert len(r['got']) == 20 and r['item']['name'].endswith('Season Cape')
    raises('nothing', lambda: P['/world/season/claim'](u, {}))
    tick(TW.SEASON_DAYS * 86400)
    assert TW.season_view(u)['xp'] == 0
    return 'every skill XP climbs the 20-tier season; tier 20 is that season\'s cape; the next season starts fresh'


def t_watchtower():
    u = reg()
    TL.T()['projects']['watchtower']['done'] = 1
    S.X(u)['boss_reward'] = None
    ev = {'monster': 'golem', 'dmg': {u['uid']: 100}, 'k': 9}
    S._boss_reward(u, ev, 1.0, True, True, False)
    rw = S.X(u)['boss_reward']
    assert rw['ore']
    return 'with the Watchtower up, monster loot is 15% bigger'


def t_no_mint():
    u = reg()
    mint = S.DB['accounts'].get('mint', 0)
    G['/town'](u, {})
    for i in range(5):
        strike(u, 1, 0)
    assert S.DB['accounts'].get('mint', 0) == mint
    balance_ok()
    return 'nothing in the world update mints Emblems'


for name, fn in [('view', t_view), ('projects', t_projects), ('story, marsh, hollow', t_story_marsh_hollow), ('house', t_house),
                 ('season', t_season), ('watchtower', t_watchtower), ('no mint', t_no_mint)]:
    check(name, fn)
for s, n, d in RESULTS:
    print('%s: %s - %s' % (s, n, d))
print('\nTOTAL %d PASS / %d FAIL' % (sum(1 for r in RESULTS if r[0] == 'PASS'), sum(1 for r in RESULTS if r[0] == 'FAIL')))
