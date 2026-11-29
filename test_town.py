"""fiftyfiveXtwo 1.5 Living Town: named NPCs, rumours, shared town goals, buffs, sparring, rivals, contracts, skill levels.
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
    S.h_register({'username': 'tl%03d' % N[0], 'password': 'secret123', 'dob': '1990-01-01', 'terms_accepted': True, 'terms_version': '2026-11-21'}, ip)
    u = S.DB['users'][S.DB['names']['tl%03d' % N[0]]]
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


def t_town_view():
    u = reg()
    v = G['/town'](u, {})
    assert v['ok'] and len(v['npcs']) == len(TL.NPCS) and len(v['skills']) == 6 and len(v['contracts']) == 3
    assert v['total_level'] >= 6 and v['spar']['dorran']['target'] > 0 and v['drill']['game'] in S.GAMES
    me = G['/me'](u, {})
    assert 'town' in me and me['town']['total_level'] == v['total_level']
    return '%d named NPCs, 6 skills, 3 contracts, today\'s spar targets and drill' % len(v['npcs'])


def t_skill_levels():
    u = reg()
    before = u['tl']['skills']['mining']
    for i in range(6):
        strike(u, 1, random.gauss(0, 15))
    assert u['tl']['skills']['mining'] > before
    r = practice_quickdraw(u, 300)
    assert u['tl']['skills']['duels'] > 0 and u['tl']['last_practice']['score'] == r['score']
    lv = TL.skill_level(10 ** 9)
    assert lv == TL.SKILL_CAP
    return 'mining strikes and duels practice both raise their own skill; levels cap at %d' % TL.SKILL_CAP


def t_rumours_and_search():
    u = reg()
    day = S.day_key()
    treasure = [n for n in TL.WANDERERS if TL.rumour(n)['kind'] == 'treasure']
    assert len(treasure) == 2
    place = TL.rumour(treasure[0])['place']
    assert not P['/town/search'](u, {'place': place})['found']          # not heard yet
    r = P['/town/talk'](u, {'npc': treasure[0]})
    assert r['rumour']['place'] == place and r['lines']
    coal = u['ore']['coal']
    f = P['/town/search'](u, {'place': place})
    assert f['found'] and u['ore']['coal'] > coal
    assert not P['/town/search'](u, {'place': place})['found']          # once a day
    for n in TL.NPCS:
        assert P['/town/talk'](u, {'npc': n})['lines']
    raises('no_npc', lambda: P['/town/talk'](u, {'npc': 'nobody'}))
    return 'two of five townsfolk hint at a find; search there after hearing it, once a day; every NPC talks'


def t_wishing_well():
    a, b = reg(), reg()
    for x in (a, b):
        x['balance'] += 50
        S.DB['accounts']['mint'] = S.DB['accounts'].get('mint', 0) - 50
    balance_ok()
    raises('well_full', lambda: P['/town/well'](a, {'amount': 6}))
    TL.T()['well'] = TL.T()['well_goal'] - 3
    P['/town/well'](a, {'amount': 2})
    raises('well_full', lambda: P['/town/well'](a, {'amount': 4}))
    assert not TL.wish_on()
    r = P['/town/well'](b, {'amount': 1})
    assert r.get('wish') and TL.wish_on() and TL.T()['well'] == 0
    balance_ok()
    s = strike(b, 1, 0)
    if s.get('quality') != 'miss' and s.get('ore_gained', 0) > 0:
        assert s.get('wish_ore') == s['ore_gained']
    tick(TL.WISH_SECS + 1)
    assert not TL.wish_on()
    return 'Emblems tossed are burned (ledger still sums to zero), 5 a day, overflow starts a Wish Hour of double ore'


def t_crystal_surge():
    u = reg()
    TL.T()['charge'] = TL.T()['surge_goal'] - 1
    TL.charge(1)
    assert TL.surge_on() and TL.xp_mult(u) == TL.SURGE_MULT
    xp0 = u['xp']
    s = strike(u, 1, 0)
    if s.get('quality') != 'miss':
        assert s.get('xp_bonus', 0) > 0 and u['xp'] > xp0
    tick(TL.SURGE_SECS + 1)
    assert not TL.surge_on()
    return 'a full crystal starts a Crystal Surge (double XP) for an hour'


def t_rest_meal_tonic_heal():
    u = reg()
    P['/town/rest'](u, {'phase': 'sit'})
    tick(5)
    assert not P['/town/rest'](u, {'phase': 'up'})['rested']
    P['/town/rest'](u, {'phase': 'sit'})
    tick(TL.REST_SIT + 1)
    assert P['/town/rest'](u, {'phase': 'up'})['rested'] and TL.buff_left(u, 'rested') > 0
    raises('no_fish', lambda: P['/town/cook'](u, {'fish': 'Glowgill'}))
    u['fish']['Glowgill'] = 1
    P['/town/cook'](u, {'fish': 'Glowgill'})
    assert u['fish']['Glowgill'] == 0 and TL.buff_left(u, 'meal') > 0
    assert abs(TL.xp_mult(u) - TL.REST_MULT * TL.MEAL_MULT) < 1e-9
    raises('not_enough_ore', lambda: P['/town/tonic'](u, {}))
    u['ore']['iron'] += 20
    u['ore']['crystal'] += 5
    P['/town/tonic'](u, {})
    assert u['tl']['tonics'] == 1
    P['/town/heal'](u, {})
    raises('healed_today', lambda: P['/town/heal'](u, {}))
    assert TL.buff_left(u, 'second_wind') > 0
    return 'bench rest needs a real sit, meals use up a fish, tonics cost ore, the healer once a day'


def t_tonic_saves_streak():
    u = reg()
    u['tl']['tonics'] = 1
    for i in range(30):
        r = strike(u, 1, 0)
        if u['streak'] >= 2:
            break
    st = u['streak']
    assert st >= 2
    r = strike(u, 1, 700)
    if r['quality'] == 'miss':
        assert r.get('tonic_saved') == st and u['streak'] == st and u['tl']['tonics'] == 0
    return 'a miss with a tonic in your bag keeps your streak'


def t_second_wind():
    a, b = reg(), reg()
    P['/town/heal'](b, {})
    elo_b = dict(b['elo'])
    m = S.create_match(a['uid'], b['uid'], 'quickdraw', 0)
    m['subs'] = {a['uid']: {'score': 900, 'detail': '', 'at': S.now()}, b['uid']: {'score': 100, 'detail': '', 'at': S.now()}}
    S.settle_match(m)
    assert b['losses'] == 1 and b['elo'] == elo_b and TL.buff_left(b, 'second_wind') == 0
    return 'a loss with Second Wind up costs no rating, and uses it up'


def t_spar_drill_ribbons():
    u = reg()
    for npc in TL.SPAR:
        TL.spar_target(npc)
    raises('no_practice', lambda: P['/town/spar'](u, {'npc': 'dorran'}))
    # force today's targets to quickdraw so the test can play them
    orig = TL.spar_target
    TL.spar_target = lambda npc, day=None: {'game': 'quickdraw', 'target': 900 if npc == 'dorran' else 1100}
    try:
        practice_quickdraw(u, 400)                       # 500 points
        raises('not_enough', lambda: P['/town/spar'](u, {'npc': 'dorran'}))
        practice_quickdraw(u, 260)                       # 1200 points
        P['/town/spar'](u, {'npc': 'dorran'})
        raises('already_beaten', lambda: P['/town/spar'](u, {'npc': 'dorran'}))
        r = P['/town/spar'](u, {'npc': 'kestrel'})
        assert r.get('ribbon') == 1
    finally:
        TL.spar_target = orig
    u['tl']['ribbons'][S.week_key()]['n'] = TL.RIBBONS_FOR_SATCHEL
    sat = S.W(u)['satchels']
    P['/town/ribbons'](u, {})
    assert u['satchels'] == sat + 1
    raises('claimed', lambda: P['/town/ribbons'](u, {}))
    return 'beat both sparring partners in practice for a ribbon; 7 ribbons a week = a satchel, once'


def t_rival():
    a = reg()
    b = reg()
    for x in S.DB['users'].values():
        if x['uid'] not in (a['uid'], b['uid']):
            x['last_seen'] = 0
    a['tl']['rival'] = {}
    rv = TL.pick_rival(a)
    assert rv['uid'] == b['uid']
    raises('not_yet', lambda: P['/town/rival'](a, {}))
    tick(1)
    m = S.create_match(a['uid'], b['uid'], 'quickdraw', 0)
    m['subs'] = {a['uid']: {'score': 900, 'detail': '', 'at': S.now()}, b['uid']: {'score': 100, 'detail': '', 'at': S.now()}}
    S.settle_match(m)
    assert G['/town'](a, {})['rival']['beaten'] == 'unclaimed'
    P['/town/rival'](a, {})
    raises('claimed', lambda: P['/town/rival'](a, {}))
    return 'the scouts pick the closest-rated active player; beat them once for a satchel and news'


def t_contracts_and_lamps():
    u = reg()
    c = TL.contracts()[0]
    raises('not_enough_ore', lambda: P['/town/contract'](u, {'id': c['id']}))
    u['ore'][c['ore']] += c['qty']
    have = u['ore'][c['reward']['ore']]
    r = P['/town/contract'](u, {'id': c['id']})
    assert u['ore'][c['reward']['ore']] == have + c['reward']['qty'] and r['rep'] == 1
    raises('done', lambda: P['/town/contract'](u, {'id': c['id']}))
    u['ore']['crystal'] += 200
    TL.T()['lamp'] = TL.T()['lamp_goal'] - 5
    r = P['/town/lamp'](u, {'amount': 5})
    assert r.get('lantern') and TL.lantern_on()
    raises('lamps_lit', lambda: P['/town/lamp'](u, {'amount': 1}))
    S.SATCHEL_CHANCE = 0.0
    strike(u, 1, 0)
    assert S.SATCHEL_CHANCE == 0.0
    S.SATCHEL_CHANCE = 0.04
    feed = G['/town'](u, {})['feed']
    assert any('LANTERN' in f['text'] for f in feed) and any('contract' in f['text'] for f in feed)
    return 'contracts trade ore up a tier once a week; crystal lights the lamps; the crier reports both'


def t_no_mint():
    mint0 = S.DB['accounts'].get('mint', 0)
    u = reg()
    mint1 = S.DB['accounts'].get('mint', 0)
    for i in range(10):
        strike(u, 1, random.gauss(0, 20))
    P['/town/talk'](u, {'npc': 'gutch'})
    G['/town'](u, {})
    assert S.DB['accounts'].get('mint', 0) == mint1
    balance_ok()
    return 'nothing in the living town mints Emblems'


for name, fn in [('town view', t_town_view), ('skill levels', t_skill_levels), ('rumours + search', t_rumours_and_search),
                 ('wishing well', t_wishing_well), ('crystal surge', t_crystal_surge), ('rest, meal, tonic, heal', t_rest_meal_tonic_heal),
                 ('tonic saves streak', t_tonic_saves_streak), ('second wind', t_second_wind), ('spar, drill, ribbons', t_spar_drill_ribbons),
                 ('rival', t_rival), ('contracts + lamps', t_contracts_and_lamps), ('no mint', t_no_mint)]:
    check(name, fn)
for s, n, d in RESULTS:
    print('%s: %s - %s' % (s, n, d))
print('\nTOTAL %d PASS / %d FAIL' % (sum(1 for r in RESULTS if r[0] == 'PASS'), sum(1 for r in RESULTS if r[0] == 'FAIL')))
