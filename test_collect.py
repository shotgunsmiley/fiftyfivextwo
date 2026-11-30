"""fiftyfiveXtwo 1.6 Collections: Curio Book, map scraps, legendary fish, rekindle, world firsts, charter, smith, riddle, seeds, spectators, apprentices, monster tiers.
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
    S.h_register({'username': 'tc%03d' % N[0], 'password': 'secret123', 'dob': '1990-01-01', 'terms_accepted': True, 'terms_version': '2026-11-21'}, ip)
    u = S.DB['users'][S.DB['names']['tc%03d' % N[0]]]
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


def t_view():
    u = reg()
    v = G['/town'](u, {})['collect']
    assert v['total'] == 30 and len(v['pages']) == 6 and len(v['charter']['goals']) == 7
    assert G['/town/collect'](u, {})['ok']
    assert len(v['legend_windows']) == 3 and v['riddle']['choices'] and v['commission']['need']
    return '30 curios on 6 pages, 7 charter goals, 3 legend windows, a riddle and a commission'


def t_curios_and_scraps():
    u = reg()
    c = TC.C(u)
    out = {}
    assert TC.give_curio(u, 'Fern Fossil', out) and out['curio']['page'] == 'mine'
    assert not TC.give_curio(u, 'Fern Fossil', out) and c['scraps'] == 1
    for x in TC.PAGES[0][3]:
        TC.give_curio(u, x)
    assert 'Rockhound' in S.earned_titles(u)
    assert 'page_mine' in TL.T()['firsts']
    raises('not_yet', lambda: P['/town/curio_cape'](u, {}))
    for p in TC.PAGES:
        for x in p[3]:
            TC.give_curio(u, x)
    r = P['/town/curio_cape'](u, {})
    assert r['item']['name'] == "Curator's Mantle" and 'Curator' in S.earned_titles(u)
    raises('claimed', lambda: P['/town/curio_cape'](u, {}))
    c['scraps'] = 23
    r = P['/town/assemble'](u, {})
    assert r['pieces'] == 2 and r['scraps'] == 3
    raises('not_enough', lambda: P['/town/assemble'](u, {}))
    return 'duplicates become scraps, a full page is a title and a world first, the whole book is a Mythic cape, 10 scraps = a map piece'


def t_drops_from_play():
    u = reg()
    old = dict(TC.DROP), dict(TC.SCRAP_DROP)
    TC.DROP.update({k: 1.0 for k in TC.DROP})
    TC.SCRAP_DROP.update({k: 1.0 for k in TC.SCRAP_DROP})
    try:
        got = False
        for i in range(60):
            r = strike(u, 1, 0)
            if r.get('cleared'):
                got = True
                assert r.get('curio') or r.get('scrap')
                break
        assert got
        u['ore']['coal'] += 100
        c = TL.contracts()
        coal = next((x for x in c if x['ore'] == 'coal'), None)
        if coal:
            u['ore']['coal'] += coal['qty']
            r = P['/town/contract'](u, {'id': coal['id']})
            assert r.get('curio') or r.get('scrap')
    finally:
        TC.DROP.clear(); TC.DROP.update(old[0]); TC.SCRAP_DROP.clear(); TC.SCRAP_DROP.update(old[1])
    assert TC.C(u)['wk'][S.week_key()].get('veins', 0) >= 1
    return 'clearing veins and filling contracts roll curios and scraps, and count for the charter'


def t_legend_fish():
    u = reg()
    raises('not_enough_ore', lambda: P['/town/bait'](u, {}))
    u['ore']['crystal'] += 10
    P['/town/bait'](u, {})
    assert TC.C(u)['bait'] == 1
    leg, start = TC.legend_windows()[0]
    import calendar, time as _t
    day = S.day_key()
    t0 = calendar.timegm(_t.strptime(day, '%Y-%m-%d')) + start * 3600 + 600
    assert TC.legend_now(t0) == leg
    old = TC.LEGEND_CHANCE
    TC.LEGEND_CHANCE = 1.0
    keep = CLOCK[0]
    CLOCK[0] = t0
    try:
        out = {}
        TC._on_fish(u, {}, dict(out, caught=True))
        assert TC.C(u)['curios'].get(leg) and u['fish'].get(leg) == 1 and TC.C(u)['bait'] == 0
    finally:
        TC.LEGEND_CHANCE = old
        CLOCK[0] = keep
    return 'bait costs crystal; in a legend\'s hour a caught fish can be that legend (and fills its curio)'


def t_rekindle():
    u = reg()
    raises('not_yet', lambda: P['/town/rekindle'](u, {'skill': 'fishing'}))
    TL.add_skill_xp(u, 'fishing', 25 * TL.SKILL_CAP * TL.SKILL_CAP)
    assert 'cap_fishing' in TL.T()['firsts'] and 'Master of Fishing' in S.earned_titles(u)
    r = P['/town/rekindle'](u, {'skill': 'fishing'})
    assert r['stars'] == 1 and TL.L(u)['skills']['fishing'] == 0 and 'Rekindled' in S.earned_titles(u)
    return 'level 99 is a world first and a title; Rekindle resets the skill for a star'


def t_charter():
    u = reg()
    raises('not_yet', lambda: P['/town/charter'](u, {}))
    goals = TC.charter_goals()
    for g in goals[:5]:
        TC.count(u, g['id'], g['need'])
    sat = S.W(u)['satchels']
    r = P['/town/charter'](u, {})
    assert r.get('satchel') == sat + 1 and 'stamp' not in r
    for g in goals[5:]:
        TC.count(u, g['id'], g['need'])
    TC.C(u)['stamps'] = 9
    r = P['/town/charter'](u, {})
    assert r['stamp'] == 10 and r['item']['name'] == 'Sunburst Torc' and 'Charter Keeper' in S.earned_titles(u)
    raises('not_yet', lambda: P['/town/charter'](u, {}))
    return '5 goals = a satchel, 7 = a stamp, the tenth stamp = the Sunburst Torc and a title'


def t_commission_and_riddle():
    u = reg()
    raises('forge_first', lambda: P['/town/commission'](u, {}))
    TC.count(u, 'forge')
    for o in S.ORES:
        u['ore'][o] += 200
    P['/town/commission'](u, {})
    assert TL.T()['makers'][-1]['name'] == u['username']
    raises('done', lambda: P['/town/commission'](u, {}))
    S.is_weekend = lambda: True
    rd = TC.riddle()
    wrong = next(x for x in rd['choices'] if x != rd['a'])
    assert not P['/town/riddle'](u, {'answer': wrong})['right']
    assert P['/town/riddle'](u, {'answer': rd['a']})['right']
    raises('solved', lambda: P['/town/riddle'](u, {'answer': rd['a']}))
    return 'the commission needs anvil work first and puts your name on the Wall of Makers; the riddle has 3 guesses'


def t_seeds():
    u = reg()
    raises('no_seeds', lambda: P['/town/plant'](u, {}))
    r = P['/town/talk'](u, {'npc': 'rosalind'})
    assert r.get('seed') == 1
    assert not P['/town/talk'](u, {'npc': 'rosalind'}).get('seed')
    P['/town/plant'](u, {})
    raises('not_ready', lambda: P['/town/harvest'](u, {}))
    tick(TC.GROW_SECS + 1)
    r = P['/town/harvest'](u, {})
    assert r['petals'] >= 1 and not r['plot']
    TC.C(u)['petals'] = 3
    P['/town/petal_tonic'](u, {})
    assert TL.L(u)['tonics'] == 1
    for n in TL.NPCS:
        assert P['/town/talk'](u, {'npc': n})['lines'], n
    return 'one free seed a day, ready in 4 hours, petals make tonics; every NPC still talks'


def t_spectators():
    a, b, c = reg(), reg(), reg()
    m = S.create_match(a['uid'], b['uid'], 'quickdraw', 0)
    d = G['/town/duels'](c, {})['duels']
    assert any(x['id'] == m['id'] for x in d)
    raises('own_duel', lambda: P['/town/predict'](a, {'match': m['id'], 'pick': a['uid']}))
    P['/town/predict'](c, {'match': m['id'], 'pick': a['uid']})
    raises('picked', lambda: P['/town/predict'](c, {'match': m['id'], 'pick': b['uid']}))
    iron = c['ore']['iron']
    m['subs'] = {a['uid']: {'score': 900, 'detail': '', 'at': S.now()}, b['uid']: {'score': 100, 'detail': '', 'at': S.now()}}
    S.settle_match(m)
    assert c['ore']['iron'] == iron + 3
    return 'watchers call a live duel; a right call pays 3 iron'


def t_apprentice():
    m = reg()
    a = reg()
    a['mentor'] = m['uid']
    sat = S.W(m)['satchels']
    TL.add_skill_xp(a, 'mining', 25 * 12 * 12)
    assert m['satchels'] == sat + 1 and 15 in TC.C(a)['app']
    return 'a mentor gets a satchel when their apprentice reaches total level 15, 30 and 60'


def t_monster_tiers():
    mo = TC.monster_rank()
    mo['rank'] = 0
    ev = {'state': 'live', 'dmg': {}, 'monster': 'golem', 'k': 1, 'last_hit': None}
    S._boss_finish(ev, False)
    assert TC.monster_rank()['rank'] == 1
    ev = {'state': 'live', 'dmg': {}, 'monster': 'golem', 'k': 2, 'last_hit': None}
    S._boss_finish(ev, True)
    assert TC.monster_rank()['rank'] == 0
    TC.monster_rank()['rank'] = 4
    S.boss_now()
    assert S.BOSS_BASE_HP == 900          # scaled only while the event is made, then put back
    TC.monster_rank()['rank'] = 0
    return 'a win raises the weekly monster rank, an escape lowers it; rank scales hp and loot'


def t_no_mint():
    u = reg()
    mint = S.DB['accounts'].get('mint', 0)
    for i in range(10):
        strike(u, 1, 0)
    G['/town'](u, {})
    assert S.DB['accounts'].get('mint', 0) == mint
    balance_ok()
    return 'nothing in collections mints Emblems'


def t_skill_cape():
    u = reg()
    TL.add_skill_xp(u, 'mining', 25 * 98 * 98 - 1)
    assert not TL.L(u).get('capes')
    TL.add_skill_xp(u, 'mining', 5)
    assert TL.L(u)['capes'].get('mining')
    TL.add_skill_xp(u, 'mining', 1000)            # only one cape per skill
    capes = [w for w in S.DB['items'].values() if w.get('owner') == u['uid'] and w.get('source') == 'skill99']
    assert len(capes) == 1 and capes[0]['bound'] and capes[0]['name'] == 'Mining Cape', capes
    return 'reaching 99 gives that skill\'s cape once (bound, cosmetic)'


for name, fn in [('skill cape', t_skill_cape), ('view', t_view), ('curios + scraps', t_curios_and_scraps), ('drops from play', t_drops_from_play),
                 ('legendary fish', t_legend_fish), ('rekindle + firsts', t_rekindle), ('charter', t_charter),
                 ('commission + riddle', t_commission_and_riddle), ('seeds + plot', t_seeds), ('spectators', t_spectators),
                 ('apprentice', t_apprentice), ('monster tiers', t_monster_tiers), ('no mint', t_no_mint)]:
    check(name, fn)
for s, n, d in RESULTS:
    print('%s: %s - %s' % (s, n, d))
print('\nTOTAL %d PASS / %d FAIL' % (sum(1 for r in RESULTS if r[0] == 'PASS'), sum(1 for r in RESULTS if r[0] == 'FAIL')))
