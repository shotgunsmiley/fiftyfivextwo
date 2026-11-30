"""fiftyfiveXtwo 1.5 economy: the Foreman's ore buy-back and the skill bonus on node units.
Run:  python test_economy.py
"""
import os, sys, tempfile, importlib, time

for k in list(os.environ):
    if k.startswith('FIFTYFIVEXTWO_'):
        del os.environ[k]
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ['FIFTYFIVEXTWO_DATA_FILE'] = tempfile.mktemp(suffix='.json')
os.environ.pop('DATABASE_URL', None)
sys.path.insert(0, HERE)
S = importlib.import_module('server')
EC = importlib.import_module('economy')
CLOCK = [time.time()]
S.now = lambda: CLOCK[0]
S.save = lambda *a, **k: None
P, G = S.POST_AUTH, S.GET_AUTH
RESULTS = []
N = [0]


def tick(s):
    CLOCK[0] += s


def check(name, fn):
    try:
        RESULTS.append(('PASS', name, fn() or ''))
    except Exception as e:
        import traceback
        traceback.print_exc()
        RESULTS.append(('FAIL', name, repr(e)))


def reg(age_h=48):
    N[0] += 1
    ip = '10.7.%d.%d' % (N[0] // 200, N[0] % 200 + 1)
    S.REQ.ip = ip
    S.h_register({'username': 'ec%03d' % N[0], 'password': 'secret123', 'dob': '1990-01-01',
                  'terms_accepted': True, 'terms_version': '2026-11-21'}, ip)
    u = S.DB['users'][S.DB['names']['ec%03d' % N[0]]]
    u['created'] -= age_h * 3600
    u['_ip'] = ip
    return u


def balanced():
    return sum(S.DB['accounts'].values()) + sum(x['balance'] for x in S.DB['users'].values()) == 0


def err(fn, code):
    try:
        fn()
    except S.ApiError as e:
        assert e.args[0] == code, (e.args, code)
        return
    raise AssertionError('expected ' + code)


def t_foreman_rates():
    u = reg()
    u['ore']['iron'] = 350
    b0 = u['balance']
    r = P['/foreman/sell'](u, {'ore': 'iron'})
    assert r['got'] == 3 and r['sold'] == 300 and u['ore']['iron'] == 50 and u['balance'] == b0 + 3, r
    err(lambda: P['/foreman/sell'](u, {'ore': 'iron'}), 'not_enough_ore')
    err(lambda: P['/foreman/sell'](u, {'ore': 'gold'}), 'bad_ore')
    assert balanced()
    return '100 iron = 1 Emblem; leftover ore stays; the ledger balances'


def t_foreman_cap():
    u = reg()
    u['ore']['coal'] = 10 ** 6
    r = P['/foreman/sell'](u, {'ore': 'coal', 'emblems': 4})
    assert r['got'] == 4 and r['left_today'] == EC.FOREMAN_DAY_CAP - 4
    r = P['/foreman/sell'](u, {'ore': 'coal'})
    assert r['got'] == EC.FOREMAN_DAY_CAP - 4 and r['left_today'] == 0
    err(lambda: P['/foreman/sell'](u, {'ore': 'coal'}), 'foreman_full')
    os.environ['FIFTYFIVEXTWO_FAKE_DAY'] = '2099-01-02'
    try:
        r = P['/foreman/sell'](u, {'ore': 'coal', 'emblems': 1})
        assert r['got'] == 1
    finally:
        del os.environ['FIFTYFIVEXTWO_FAKE_DAY']
    return 'at most %d Emblems a day; the cap resets the next day' % EC.FOREMAN_DAY_CAP


def t_foreman_new_accounts():
    u = reg(age_h=2)
    u['ore']['iron'] = 1000
    err(lambda: P['/foreman/sell'](u, {'ore': 'iron'}), 'too_new')
    v = G['/foreman'](u, {})
    assert v['rates']['iron'] == 100 and v['left_today'] == EC.FOREMAN_DAY_CAP
    return 'accounts under a day old cannot sell (stops fresh alts farming it)'


def _node(u):
    N[0] += 1
    nid = 'node%d' % N[0]
    S.DB['nodes'][nid] = {'id': nid, 'uid': u['uid'], 'pem': '', 'label': 'Phone', 'created': S.now(), 'status': 'active',
                          'last_seq': 0, 'last_hb': 0, 'last_counted': 0, 'units_total': 0, 'units_epoch': {}, 'day': '',
                          'day_units': 0, 'handshakes': 0, 'rejected': 0}
    tok = 'tok-' + nid
    S.DB['node_sessions'][tok] = {'node': nid, 'uid': u['uid'], 'exp': S.now() + 10 ** 6}
    return nid, tok


def _beats(u, tok, n, q):
    seq = [0]
    for _ in range(n):
        tick(30)
        u['last_strike'] = u['last_good_strike'] = S.now()
        S.REQ.ip = u['_ip']
        u['recent_q'] = list(q)
        seq[0] += 1
        S.h_node_heartbeat(u, {'node_token': tok, 'seq': seq[0] + u.get('_seq', 0), 'ts': int(S.now()), 'mining': True, 'sig': 'x'})
    u['_seq'] = u.get('_seq', 0) + n


def t_skill_bonus():
    real = S._sig_ok
    S._sig_ok = lambda *a: True
    try:
        a, b = reg(), reg()
        na, ta = _node(a)
        nb, tb = _node(b)
        _beats(a, ta, 40, ['perfect'] * 40)
        _beats(b, tb, 40, ['good'] * 40)
        ua, ub = S.DB['nodes'][na]['day_units'], S.DB['nodes'][nb]['day_units']
        assert ub == 40 and ua == 60, (ua, ub)
        # the daily cap still holds
        _beats(a, ta, 400, ['perfect'] * 40)
        assert S.DB['nodes'][na]['day_units'] <= S.DAILY_UNIT_CAP, S.DB['nodes'][na]['day_units']
        # too few recent swings: no bonus
        c = reg()
        nc, tc = _node(c)
        _beats(c, tc, 20, ['perfect'] * 5)
        assert S.DB['nodes'][nc]['day_units'] == 20
    finally:
        S._sig_ok = real
    return 'all-perfect swinging earns 50%% more units (60 vs 40 in 20 min), never past the daily cap of %d' % S.DAILY_UNIT_CAP


def t_luck_limit():
    u = reg()
    S.move('house', S.U(u['uid']), 1000, 'test')
    S.REQ.ip = u['_ip']
    tot = 0
    for _ in range(3):
        P['/luck/flip'](u, {'bet': 50, 'pick': 'teal'})
        tot += 50
    err(lambda: P['/luck/flip'](u, {'bet': 1, 'pick': 'teal'}), 'luck_limit')
    v = G['/luck/info'](u, {})
    assert v['wager_left'] == 0 and v['day_limit'] == EC.LUCK_DAY_WAGER
    os.environ['FIFTYFIVEXTWO_FAKE_DAY'] = '2099-01-03'
    try:
        P['/luck/flip'](u, {'bet': 10, 'pick': 'amber'})
    finally:
        del os.environ['FIFTYFIVEXTWO_FAKE_DAY']
    assert balanced()
    return 'at most %d Emblems bet a day; resets the next day' % EC.LUCK_DAY_WAGER


def t_satchel_trade():
    a, b = reg(age_h=24 * 30), reg(age_h=24 * 30)
    a['satchels'], a['satchels_bound'] = 3, 1
    P = S.POST_AUTH
    err(lambda: P['/market/sell'](a, {'kind': 'satchel', 'item': 'satchel', 'qty': 3, 'price': 40}), 'not_enough')
    r = P['/market/sell'](a, {'kind': 'satchel', 'item': 'satchel', 'qty': 2, 'price': 40})
    assert a['satchels'] == 1
    S.move('house', S.U(b['uid']), 100, 'test grant')
    burn0 = S.DB['accounts'].get('burn', 0)
    s0 = b.get('satchels', 0)
    P['/market/buy'](b, {'id': r['listing']})
    assert b['satchels'] == s0 + 2 and b['balance'] == 60
    assert S.DB['accounts'].get('burn', 0) - burn0 == 2, 'the 5% fee is burned'
    view = S.GET_AUTH['/wardrobe'](a, {})
    assert view['satchels_tradeable'] == 0, view.get('satchels_tradeable')
    P['/wardrobe/satchel'](a, {})
    assert a['satchels'] == 0 and a['satchels_bound'] == 0
    c = reg(age_h=24 * 30)
    c['satchels'] = S.SATCHEL_MAX - 1
    b['satchels'] = 5
    r2 = P['/market/sell'](b, {'kind': 'satchel', 'item': 'satchel', 'qty': 2, 'price': 10})
    S.move('house', S.U(c['uid']), 100, 'test grant')
    err(lambda: P['/market/buy'](c, {'id': r2['listing']}), 'satchels_full')
    new = reg(age_h=2)
    new['satchels'] = 2
    err(lambda: P['/market/sell'](new, {'kind': 'satchel', 'item': 'satchel', 'qty': 1, 'price': 10}), 'new_account')
    assert balanced()
    return 'unopened satchels sell on the trade post (5% burned); War Marks satchels and new accounts cannot sell'


def t_only_mining_mints():
    """Every new Emblem must come from mining: node rewards, the Foreman, and the city's share of those."""
    allowed = ('node reward', 'foreman buyback', 'city mining share')
    bad = []
    for e in S.DB.get('ledger', [])[-5000:]:
        if e.get('from') == 'mint' or e.get('src') == 'mint':
            why = e.get('reason') or e.get('why') or ''
            if why not in allowed and not why.startswith('test'):
                bad.append(why)
    assert not bad, set(bad)
    return 'the ledger shows new Emblems only from mining'


for name, fn in (('luck limit', t_luck_limit), ('foreman rates', t_foreman_rates), ('foreman daily cap', t_foreman_cap),
                 ('foreman new accounts', t_foreman_new_accounts), ('skill bonus', t_skill_bonus), ('satchel trade', t_satchel_trade), ('only mining mints', t_only_mining_mints)):
    check(name, fn)
for r in RESULTS:
    print('%-5s %-20s %s' % r)
print('%d/%d passed' % (sum(1 for r in RESULTS if r[0] == 'PASS'), len(RESULTS)))
sys.exit(0 if all(r[0] == 'PASS' for r in RESULTS) else 1)
