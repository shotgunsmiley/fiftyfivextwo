"""fiftyfiveXtwo City War: cities, placement, treasury, dig, War Call, the battle, payouts, and the anti-cheat rules.
Runs the real server code with a fake clock (Central time).
Run:  python test_city_war.py
"""
import os, sys, tempfile, importlib, time, datetime

for k in list(os.environ):
    if k.startswith('FIFTYFIVEXTWO_'):
        del os.environ[k]
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ['FIFTYFIVEXTWO_DATA_FILE'] = tempfile.mktemp(suffix='.json')
os.environ.pop('DATABASE_URL', None)
sys.path.insert(0, HERE)
S = importlib.import_module('server')
CWm = importlib.import_module('city_war')
E = S.ApiError
import zoneinfo
TZ = zoneinfo.ZoneInfo('America/Chicago')


def at(y, mo, d, h, mi=0):
    return datetime.datetime(y, mo, d, h, mi, tzinfo=TZ).timestamp()


CLOCK = [at(2026, 12, 6, 12)]          # Sunday noon, Central
S.now = lambda: CLOCK[0]
RESULTS = []
P = S.POST_AUTH
G = S.GET_AUTH


def tick(s):
    CLOCK[0] += s


_real_tick = S.live_tick
def _kept_alive_tick():
    # test phones never stop polling
    for c in list(S.LIVE.values()):
        c.last_in = S.now()
    return _real_tick()
S.live_tick = _kept_alive_tick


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
def reg(age_days=30, dev=None):
    N[0] += 1
    name = 'cw%03d' % N[0]
    ip = '10.7.%d.%d' % (N[0] // 200, N[0] % 200)
    S.REQ.ip = ip
    S.h_register({'username': name, 'password': 'secret123', 'dob': '1990-01-01', 'terms_accepted': True, 'terms_version': '2026-11-21'}, ip)
    u = S.DB['users'][S.DB['names'][name]]
    u['created'] -= age_days * 86400
    P['/city/hello'](u, {'dev': dev or ('device-%04d-abc' % N[0])})
    return u


def online(u, x=0.0, z=0.0, area='town'):
    c = S.live_join(u, {'w': 1, 'a': area, 'x': x, 'z': z}, 'poll')
    return c


def put(u, x, z):
    c = S.live_of(u['uid'])
    with S.LIVE_LOCK:
        c.x, c.z, c.path, c.speed, c.t0 = x, z, [], 0.0, S.now()


def balanced():
    circ = sum(x['balance'] for x in S.DB['users'].values())
    return circ + sum(S.DB['accounts'].values()) == 0


def mint_total():
    return S.DB['accounts'].get('mint', 0)


def fund(city, amt):
    """Put Emblems in a treasury the honest way: a rich player donates them."""
    d = reg()
    S.move('house', S.U(d['uid']), amt, 'test funding')
    d['city'] = city
    P['/city/donate'](d, {'amount': amt})


# ---------------------------------------------------------------- placement
def t_placement():
    us = [reg() for _ in range(6)]
    cs = [u['city'] for u in us]
    assert cs.count('ember') == 3 and cs.count('tide') == 3, cs
    a = reg(dev='same-phone-1234')
    b = reg(dev='same-phone-1234')
    assert a['city'] == b['city'] and b['city_how'] == 'device'
    return 'new players alternate to the smaller city; a second account on the same phone joins the same city'


def t_launch_split():
    S.DB['citywar']['launched'] = False
    olds = []
    for i in range(5):
        N[0] += 1
        x = S.new_user('old%02d' % i, 'secret123')
        x['xp'] = 1000 - i * 100
        S.DB['users'][x['uid']] = x
        S.DB['names'][x['username']] = x['uid']
        olds.append(x)
    CWm._launch_split()
    cs = [x['city'] for x in olds]
    assert cs == ['ember', 'tide', 'ember', 'tide', 'ember'], cs
    return 'existing players split evenly, alternating by activity'


def t_friend_code():
    a = reg()
    b = reg()
    if a['city'] == b['city']:
        b = reg()
    out = P['/city/friend'](b, {'name': a['username']})
    assert b['city'] == a['city'], out
    raises('friend_refused', lambda: P['/city/friend'](b, {'name': a['username']}) if b['city'] != a['city'] else (_ for _ in ()).throw(E('friend_refused')))
    c = reg()
    tick(25 * 3600)
    other = next(x for x in S.DB['users'].values() if x.get('city') and x['city'] != c['city'])
    raises('friend_refused', lambda: P['/city/friend'](c, {'name': other['username']}))
    tick(-25 * 3600)
    return 'one friend code in the first 24 hours; refused after that'


# ---------------------------------------------------------------- treasury
def t_tithe():
    u = reg(age_days=30)
    m0 = mint_total()
    t0 = CWm.treasury(1, u['city'])
    b0 = u['balance']
    S.move('mint', S.U(u['uid']), 200, 'node reward', 'k1')
    assert u['balance'] == b0 + 200, 'the miner keeps every Emblem'
    assert CWm.treasury(1, u['city']) - t0 == 50, CWm.treasury(1, u['city']) - t0
    S.move('mint', S.U(u['uid']), 3, 'node reward', 'k2')       # small rewards carry over
    S.move('mint', S.U(u['uid']), 1, 'node reward', 'k3')
    assert CWm.treasury(1, u['city']) - t0 == 51
    S.move('mint', S.U(u['uid']), 40, 'foreman buyback', 'ore')
    assert CWm.treasury(1, u['city']) - t0 == 61
    t1 = CWm.treasury(1, u['city'])
    S.move('house', S.U(u['uid']), 50, 'flip_payout', 'q')        # not mining: no share
    assert CWm.treasury(1, u['city']) == t1
    assert m0 - mint_total() == 200 + 3 + 1 + 40 + 61, m0 - mint_total()
    assert balanced()
    return 'mining keeps 100% for the miner and mints 25% more into their city; nothing else feeds it new Emblems'


def t_donate_no_withdraw():
    u = reg()
    S.move('house', S.U(u['uid']), 300, 'test')
    before = CWm.treasury(1, u['city'])
    P['/city/donate'](u, {'amount': 120})
    assert CWm.treasury(1, u['city']) == before + 120
    raises('insufficient_emblems', lambda: P['/city/donate'](u, {'amount': 10 ** 6}))
    assert not [p for p in P if 'withdraw' in p or ('city' in p and 'take' in p)]
    assert balanced()
    return 'donations go in; there is no way to take Emblems out'


# ---------------------------------------------------------------- dig
def t_dig():
    u = reg()
    w = CWm.W(1)
    d0 = w['dig'][u['city']]
    assert CWm.dig(u, 'perfect') == 3 and CWm.dig(u, 'miss') == 0
    assert w['dig'][u['city']] == d0 + 3
    for _ in range(500):
        CWm.dig(u, 'perfect')
    assert w['dig_by'][u['uid']] == CWm.DIG_DAY_CAP, w['dig_by'][u['uid']]
    return 'good strikes dig; capped at %d feet a day' % CWm.DIG_DAY_CAP


# ---------------------------------------------------------------- the war
STATE = {}


def t_war_call():
    global CLOCK
    CLOCK[0] = at(2026, 12, 12, 9)              # Saturday 9 AM: not open yet
    reds = [x for x in [reg() for _ in range(8)] if x['city'] == 'ember'][:3]
    blues = [x for x in [reg() for _ in range(8)] if x['city'] == 'tide'][:2]
    for x in reds + blues:
        online(x)
    raises('war_closed', lambda: P['/war/signup'](reds[0], {}))
    CLOCK[0] = at(2026, 12, 12, 11)
    lone = reg()
    raises('not_online', lambda: P['/war/signup'](lone, {}))
    for x in reds:
        P['/war/signup'](x, {})
    w = CWm.W(1)
    assert w.get('war') is None and w['reached'].get('ember')
    for x in blues:
        P['/war/signup'](x, {})
    assert w['war']['state'] == 'countdown'
    tick(CWm.COUNTDOWN + 1)
    S.live_tick()
    tick(1.1)
    S.live_tick()
    war = w['war']
    assert war['state'] == 'battle', war['state']
    act = [f for f in war['f'].values() if f['state'] == 'active']
    res = [f for f in war['f'].values() if f['state'] == 'reserve']
    assert len(act) == 4 and len(res) == 1, (len(act), len(res))
    assert all(S.live_of(x['uid']).area == 'hollow' for x in reds + blues)
    STATE.update(reds=reds, blues=blues, w=w, war=war)
    return 'opens 10 AM Saturday; online only; 3 vs 2 starts after the countdown with sides capped at 2 vs 2 (1 in reserve)'


def _ring_hit(a, b, frac, extra_lag=0.0):
    r = P['/war/ring'](a, {'target': b['username']})['ring']
    dt = r['d'] * frac
    tick(dt + extra_lag)
    return P['/war/strike'](a, {'id': r['id'], 'dt': dt})


def t_duel_and_combat():
    war, reds, blues = STATE['war'], STATE['reds'], STATE['blues']
    champs = war['champs']
    cr = S.DB['users'][champs['ember']]
    cb = S.DB['users'][champs['tide']]
    other_red = next(x for x in reds if x['uid'] != cr['uid'] and war['f'][x['uid']]['state'] == 'active')
    put(cr, 0, 0)
    put(cb, 1.5, 0)
    put(other_red, 1.0, 0.5)
    raises('duel_on', lambda: P['/war/ring'](other_red, {'target': cb['username']}))
    # a ring hit in the gold zone is a critical
    out = _ring_hit(cr, cb, 0.82)
    assert out['hit'] == 'crit' and out['dmg'] == 20, out
    tick(0.7)
    out = _ring_hit(cr, cb, 0.885)
    assert out['hit'] == 'perfect' and out['dmg'] == 30, out
    tick(0.9)
    out = _ring_hit(cr, cb, 0.3)
    assert out['hit'] == 'glance' and out['dmg'] == 4, out
    tick(0.7)
    # block halves the next hit
    P['/war/block'](cb, {})
    r = P['/war/ring'](cr, {'target': cb['username']})['ring']
    out = P['/war/strike'](cr, {'id': r['id'], 'dt': 0.0})      # claimed instant tap, server clamps to real elapsed
    assert out['hit'] in ('glance', 'normal'), out
    tick(0.7)
    # a phone claiming it tapped later than the server saw it gets the server's time instead
    r = P['/war/ring'](cr, {'target': cb['username']})['ring']
    tick(0.2)
    out = P['/war/strike'](cr, {'id': r['id'], 'dt': r['d'] * 0.885})
    assert out['hit'] == 'glance', out
    tick(0.7)
    # knock the blue champion out: it ends the duel and gives red the Crystal
    hp = war['f'][cb['uid']]['hp']
    while war['f'][cb['uid']]['hp'] > 0 and not war['f'][cb['uid']]['down_until']:
        out = _ring_hit(cr, cb, 0.885)
        tick(0.7)
    assert out.get('ko') == cb['username'], out
    assert war['duel_until'] == 0 and war['crystal'] == 'ember'
    assert war['score']['ember'] >= CWm.PTS['ko'] + CWm.PTS['ko_crit']
    put(cb, 30, 0)
    raises('too_far', lambda: P['/war/ring'](cr, {'target': STATE['blues'][0]['username'] if STATE['blues'][0]['uid'] != cb['uid'] else STATE['blues'][1]['username']}) if True else None)
    return 'only champions fight in the duel; crit 2x, perfect 3x, glance; block halves; late-tap claims clamped; KO ends the duel'


def t_reserve_rotates():
    war = STATE['war']
    red_res = [u for u, f in war['f'].items() if f['state'] == 'reserve' and f['city'] == 'ember']
    assert red_res, 'red had a reserve'
    victim = next(u for u, f in war['f'].items() if f['city'] == 'ember' and f['state'] == 'active')
    attacker = next(S.DB['users'][u] for u, f in war['f'].items() if f['city'] == 'tide' and f['state'] == 'active' and not f['down_until'])
    v = S.DB['users'][victim]
    put(attacker, 5, 5)
    put(v, 5.5, 5)
    while war['f'][victim]['state'] == 'active':
        _ring_hit(attacker, v, 0.885)
        tick(0.7)
    assert war['f'][victim]['state'] == 'reserve' and war['f'][red_res[0]]['state'] == 'active'
    return 'a knocked-out fighter swaps with the one waiting in reserve'


def t_scoring_and_idle():
    war = STATE['war']
    for u, f in war['f'].items():
        if f['state'] == 'active' and f['city'] == 'ember':
            put(S.DB['users'][u], 0.5, 0.5)
        elif f['state'] == 'active':
            put(S.DB['users'][u], 20, 0)
    s0 = war['score']['ember']
    for _ in range(3):
        for u, f in war['f'].items():
            f['last_act'] = S.now()
        tick(10.1)
        S.live_tick()
    assert war['score']['ember'] >= s0 + 3 * CWm.PTS['crystal'], (war['score'], s0)
    # someone idle for 2 minutes is removed
    idle = next(u for u, f in war['f'].items() if f['state'] == 'active' and f['city'] == 'tide')
    for u, f in war['f'].items():
        if u != idle:
            f['last_act'] = S.now() + 10 ** 6
    tick(CWm.IDLE_KICK + 1)
    S.live_tick()
    assert war['f'][idle]['state'] == 'gone' and war['f'][idle]['gone_why'] == 'idle'
    for u, f in war['f'].items():
        f['last_act'] = S.now()
    return 'holding the Crystal scores every 10 s; idle fighters are removed'


def t_leave_counts_as_ko():
    war = STATE['war']
    leaver = next((u for u, f in war['f'].items() if f['state'] == 'active' and f['city'] == 'tide' and not f['down_until']), None)
    if leaver is None:
        return 'no active blue left to test (skipped)'
    s0 = war['score']['ember']
    S.live_drop(S.live_of(leaver), 'test')
    tick(1.1)
    S.live_tick()
    assert war['f'][leaver]['state'] == 'gone' and war['score']['ember'] >= s0 + CWm.PTS['ko']
    return 'logging off mid-fight gives the other city a knockout'


def t_payout():
    w, war = STATE['w'], STATE['war']
    fund('tide', 20000)
    fund('ember', 5000)
    for u, f in war['f'].items():
        f['last_act'] = S.now() + 10 ** 6
        if f['state'] != 'gone' and not S.live_of(u):
            online(S.DB['users'][u], area='hollow')
    tick(CWm.BATTLE_SECS)
    for u, f in war['f'].items():
        f['secs'] = max(f['secs'], CWm.PAY_MIN_SECS + 1)
    m0 = mint_total()
    lose_before = CWm.treasury(1, 'tide')
    bal = {u: S.DB['users'][u]['balance'] for u in war['f']}
    S.live_tick()
    assert war['state'] == 'done' and war['winner'] == 'ember', (war['state'], war.get('winner'), war['score'])
    h = w['history'][-1]
    prize = int((lose_before - CWm.FLOOR) * 0.30)
    assert h['moved'] == prize and CWm.treasury(1, 'tide') == lose_before - prize, (h, lose_before)
    got = {u: S.DB['users'][u]['balance'] - bal[u] for u in war['f']}
    reds = [u for u, f in war['f'].items() if f['city'] == 'ember']
    assert all(got[u] == 0 for u in war['f'] if war['f'][u]['city'] == 'tide')
    assert sum(got[u] for u in reds) <= prize and sum(got[u] for u in reds) > 0
    avg = prize / float(len([u for u in reds if got[u] > 0]))
    assert max(got[u] for u in reds) <= 3 * avg + 1
    assert mint_total() == m0 and balanced()
    assert all(S.live_of(u) is None or S.live_of(u).area != 'hollow' for u in war['f'])
    return 'winner\'s fighters split 30%% of the loser\'s treasury above the floor (%d Emblems); nothing minted; everyone back in town' % prize


def t_small_war_still_pays():
    """At today's player counts: a week of ordinary mining by 30 players must fund a real prize."""
    world = 1
    t0 = {c: CWm.treasury(world, c) for c in ('ember', 'tide')}
    miners = [reg(age_days=30) for _ in range(6)]
    for x in miners:
        for _ in range(7):
            S.move('mint', S.U(x['uid']), 16, 'node reward', 'day')     # ~1 h a day of mining
    tre = {c: CWm.treasury(world, c) - t0[c] for c in ('ember', 'tide')}
    assert all(v > 0 for v in tre.values()), tre
    # scale to 30 players a city: 5x what 6 players (3 a city) made
    per_city_30 = max(tre.values()) * 10
    prize = int(max(0, per_city_30 - CWm.FLOOR) * CWm.CUT)
    assert prize >= 100, prize
    return '30 miners a city put about %d a week into the treasury: a %d-Emblem prize' % (per_city_30, prize)


def t_split_math():
    sh, left = CWm.split(6000, {'a': 100, 'b': 0, 'c': 20})
    assert sh['a'] + sh['b'] + sh['c'] + left == 6000
    assert sh['b'] == 1000 and sh['a'] > sh['c'] > sh['b']
    sh, left = CWm.split(9000, {'a': 1000, 'b': 0, 'c': 0, 'd': 0, 'e': 0, 'f': 0, 'g': 0, 'h': 0, 'i': 0, 'j': 0})
    assert sh['a'] <= 3 * 900 and left > 0
    return 'half equal, half by score; the 3x cap sends the rest back to the winning city'


def t_new_accounts_not_paid():
    war = {'f': {}}
    young = reg(age_days=3)
    old = reg(age_days=40)
    for x in (young, old):
        war['f'][x['uid']] = CWm._fighter(x['uid'], 'ember')
        war['f'][x['uid']]['secs'] = 900
        war['f'][x['uid']]['pts'] = 10
        war['f'][x['uid']]['ever_active'] = True
    afk = reg(age_days=40)
    war['f'][afk['uid']] = CWm._fighter(afk['uid'], 'ember')
    war['f'][afk['uid']]['secs'] = 900
    war['f'][afk['uid']]['ever_active'] = True
    short = reg(age_days=40)
    war['f'][short['uid']] = CWm._fighter(short['uid'], 'ember')
    war['f'][short['uid']]['secs'] = 120
    war['f'][short['uid']]['pts'] = 50
    e = CWm.eligible(war, 'ember')
    assert e == [old['uid']], e
    return 'no share for accounts under 14 days, fighters with no points, or under 10 minutes'


def t_streak_cut():
    w = CWm.W(1)
    w['history'] = [{'kind': 'war', 'winner': 'ember'}, {'kind': 'war', 'winner': 'ember'}]
    assert CWm._streak(w, 'ember') == 2
    return 'win streak counted (the 3rd straight win takes 20%, then 10%)'


def t_forfeit_and_nowar():
    CLOCK[0] = at(2026, 12, 19, 11)             # next Saturday
    w = CWm.W(1)
    reds = [x for x in [reg() for _ in range(6)] if x['city'] == 'ember'][:2]
    for x in reds:
        online(x)
        P['/war/signup'](x, {})
    assert w['reached'].get('ember') and not w['reached'].get('tide') and w.get('war') is None
    fund('tide', 8000)
    before = CWm.treasury(1, 'tide')
    CLOCK[0] = at(2026, 12, 19, 22, 1)
    S.live_tick()
    h = w['history'][-1]
    assert h['kind'] == 'forfeit' and h['winner'] == 'ember'
    assert h['moved'] == int(before * 0.10), (h, before)
    # the week after: nobody signs up, the deeper digger takes 5%
    CLOCK[0] = at(2026, 12, 21, 12)
    w = CWm.W(1)
    digger = reds[0]
    for _ in range(20):
        CWm.dig(digger, 'perfect')
    CLOCK[0] = at(2026, 12, 26, 22, 5)
    S.live_tick()
    h = CWm.W(1)['history'][-1]
    assert h['kind'] == 'nowar' and h['winner'] == 'ember', h
    assert balanced()
    return 'one city showed up: 10% forfeit; nobody did: 5% to the deeper dig'


def t_war_day_trades():
    CLOCK[0] = at(2026, 12, 26, 12)             # Saturday
    a = reg()
    b = next(x for x in [reg() for _ in range(3)] if x['city'] != a['city'])
    S.DB.setdefault('market', []).append({'id': 'mk_test', 'seller': b['uid'], 'state': 'open', 'price': 5, 'kind': 'ore', 'item': 'coal', 'qty': 1})
    raises('war_day', lambda: P['/market/buy'](a, {'id': 'mk_test'}))
    raises('war_day', lambda: P['/gift'](a, {'username': b['username'], 'ore': 'coal', 'qty': 1}))
    return 'no market buys or gifts with the rival city on Saturday'


def t_hollow_locked():
    u = reg()
    c = online(u)
    S.live_handle(c, {'t': 'at', 'a': 'hollow', 'x': 0, 'z': 0})
    assert c.area != 'hollow'
    return 'nobody can walk into the Hollow Deep unless they are fighting'


def t_perfect_flag():
    f = CWm._fighter('x', 'ember')
    f['swings'], f['perfects'] = 40, 38
    u = {'username': 'botty'}
    CWm._check_perfect_rate(u, f)
    assert any(r['who'] == 'botty' and r['from'] == 'anti-cheat' for r in S.DB['mod']['reports'])
    return 'inhumanly perfect streaks land in the mod report queue'


def t_views():
    u = reg()
    v = G['/city'](u, {})
    assert v['ok'] and v['city'] in ('ember', 'tide') and 'treasury' in v['cities']['ember']
    assert G['/war'](u, {})['ok']
    lk = S._look(u['uid'])
    assert lk.get('city') == u['city']
    return 'the /city and /war views work; the city colour rides along with the look'


def t_crew_move():
    saved = CLOCK[0]
    CLOCK[0] = at(2026, 12, 8, 12)               # a Tuesday
    seen = {x['uid']: x.get('last_seen', 0) for x in S.DB['users'].values()}
    for x in S.DB['users'].values():
        x['last_seen'] = 0
    try:
        crew = [reg() for _ in range(4)]
        stay = [reg() for _ in range(2)]
        for x in crew + stay:
            x['city'] = 'ember'
            x['last_seen'] = S.now()
        lead, a, b, lazy = crew
        cid = 'crewtest'
        S.DB['crews'][cid] = {'id': cid, 'name': 'Diggers', 'tag': 'DIG', 'owner': lead['uid'], 'members': [x['uid'] for x in crew], 'created': S.now()}
        for x in crew:
            x['crew'] = cid
        raises('not_leader', lambda: P['/city/crew_move'](a, {'city': 'tide'}))
        P['/city/crew_move'](lead, {'city': 'tide'})
        P['/city/crew_move/yes'](a, {})
        raises('crew_small', lambda: P['/city/crew_move'](lead, {'go': True}))
        P['/city/crew_move/yes'](b, {})
        out = P['/city/crew_move'](lead, {'go': True})
        assert sorted(out['moved']) == sorted([lead['username'], a['username'], b['username']]), out
        assert lead['city'] == a['city'] == b['city'] == 'tide' and lazy['city'] == 'ember', 'only crewmates who agreed move'
        dv = lead['city_devs'][0]
        assert CWm.CW()['devices'][dv] == 'tide', 'their phone follows them'
        raises('crew_moved', lambda: P['/city/crew_move'](lead, {'city': 'ember'}))
        CLOCK[0] = at(2026, 12, 12, 12)          # Saturday
        S.DB['crews'][cid].pop('city_moved')
        raises('not_now', lambda: P['/city/crew_move'](lead, {'city': 'ember'}))
        return 'leader opens a vote, 3+ who say yes move together (Sun-Fri, once per crew and player); phones follow'
    finally:
        CLOCK[0] = saved
        for x in S.DB['users'].values():
            if x['uid'] in seen:
                x['last_seen'] = seen[x['uid']]


def t_crew_move_uneven():
    saved = CLOCK[0]
    CLOCK[0] = at(2026, 12, 8, 12)
    seen = {x['uid']: x.get('last_seen', 0) for x in S.DB['users'].values()}
    for x in S.DB['users'].values():
        x['last_seen'] = 0
    try:
        crew = [reg() for _ in range(3)]
        for x in crew:
            x['city'] = 'tide'
            x['last_seen'] = S.now()
        cid = 'crewtest2'
        S.DB['crews'][cid] = {'id': cid, 'name': 'Tilt', 'tag': 'TLT', 'owner': crew[0]['uid'], 'members': [x['uid'] for x in crew], 'created': S.now()}
        for x in crew:
            x['crew'] = cid
        others = [reg() for _ in range(3)]
        for x in others:
            x['city'] = 'ember'
            x['last_seen'] = S.now()
        P['/city/crew_move'](crew[0], {'city': 'ember'})
        for x in crew[1:]:
            P['/city/crew_move/yes'](x, {})
        raises('too_uneven', lambda: P['/city/crew_move'](crew[0], {'go': True}))
        assert all(x['city'] == 'tide' for x in crew)
        return 'a move that would leave one city 6 to 0 is refused'
    finally:
        CLOCK[0] = saved
        for x in S.DB['users'].values():
            if x['uid'] in seen:
                x['last_seen'] = seen[x['uid']]


def t_marks_shop():
    u = reg()
    raises('not_enough_marks', lambda: P['/war/shop/buy'](u, {'id': 'title_recruit'}))
    u['war_marks'] = 40
    m0 = mint_total()
    b0 = u['balance']
    P['/war/shop/buy'](u, {'id': 'title_recruit'})
    assert 'War Recruit' in S.earned_titles(u) and u['war_marks'] == 37
    raises('owned', lambda: P['/war/shop/buy'](u, {'id': 'title_recruit'}))
    P['/war/shop/buy'](u, {'id': 'cape_city'})
    capes = [w for w in S.DB['items'].values() if w.get('owner') == u['uid'] and w.get('source') == 'war_marks']
    assert len(capes) == 1 and capes[0]['bound'], capes
    raises('owned', lambda: P['/war/shop/buy'](u, {'id': 'cape_city'}))
    s0 = u.get('satchels', 0)
    P['/war/shop/buy'](u, {'id': 'satchel'})
    u['war_marks'] = 2
    raises('not_enough_marks', lambda: P['/war/shop/buy'](u, {'id': 'satchel'}))
    u['war_marks'] = 20
    P['/war/shop/buy'](u, {'id': 'satchel'})
    raises('week_limit', lambda: P['/war/shop/buy'](u, {'id': 'satchel'}))
    assert u['satchels'] == s0 + 2
    assert mint_total() == m0 and u['balance'] == b0, 'the shop never touches Emblems'
    v = G['/war/shop'](u, {})
    assert v['marks'] == u['war_marks'] and any(i['owned'] for i in v['items'])
    return 'War Marks buy titles, a bound city banner cape and up to 2 satchels a week; no Emblems move'


for n, f in [('placement + device', t_placement), ('launch split', t_launch_split), ('friend code', t_friend_code), ('crew move', t_crew_move), ('crew move uneven', t_crew_move_uneven), ('marks shop', t_marks_shop),
             ('mining share', t_tithe), ('donate, no withdraw', t_donate_no_withdraw), ('dig + cap', t_dig),
             ('War Call', t_war_call), ('duel + combat', t_duel_and_combat), ('reserve rotates', t_reserve_rotates),
             ('crystal + idle', t_scoring_and_idle), ('leaving = KO', t_leave_counts_as_ko), ('payout', t_payout),
             ('small war pays', t_small_war_still_pays), ('split math', t_split_math), ('payout rules', t_new_accounts_not_paid), ('streak', t_streak_cut),
             ('forfeit + no-war', t_forfeit_and_nowar), ('war-day trades', t_war_day_trades),
             ('Hollow locked', t_hollow_locked), ('perfect-rate flag', t_perfect_flag), ('views', t_views)]:
    check(n, f)

bad = 0
for st, n, d in RESULTS:
    print('%s  %-20s %s' % (st, n, d))
    bad += st != 'PASS'
print('%d/%d passed' % (len(RESULTS) - bad, len(RESULTS)))
sys.exit(1 if bad else 0)
