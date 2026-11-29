"""fiftyfiveXtwo v1.0 cash-out guard tests. Cash-out is a safety layer only: default OFF, no money can move.
Run:  python3 test_v1_cashout_guards.py     (works with or without relaxed.env loaded)
"""
import os, sys, json, time, tempfile, importlib, subprocess, socket, urllib.request, urllib.error, datetime, copy

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = []

def check(name, fn):
    try:
        RESULTS.append(('PASS', name, fn() or ''))
    except Exception as e:
        import traceback
        traceback.print_exc()
        RESULTS.append(('FAIL', name, repr(e)))

for k in ('CASHOUT_ENABLED', 'CASHOUT_REQUESTS_ENABLED', 'CASHOUT_PAYOUTS_ENABLED'):
    os.environ.pop(k, None); os.environ.pop('FIFTYFIVEXTWO_' + k, None)
os.environ['FIFTYFIVEXTWO_DATA_FILE'] = tempfile.mktemp(suffix='.json')
os.environ['FIFTYFIVEXTWO_AUTH_LIMIT'] = '100000'
os.environ['FIFTYFIVEXTWO_REG_PER_IP_DAY'] = '100000'
os.environ['FIFTYFIVEXTWO_REQUIRE_AGE_TERMS'] = '1'          # these tests sign up the v1.0 way
os.environ.pop('DATABASE_URL', None)
sys.path.insert(0, HERE)
S = importlib.import_module('server')
E = S.ApiError
FLAGS = S.CASHOUT_FLAGS
IP = '10.5.0.1'
FUTURE = (datetime.datetime.utcnow().date() + datetime.timedelta(days=365)).isoformat()
PAST = (datetime.datetime.utcnow().date() - datetime.timedelta(days=1)).isoformat()

def raises(code, fn):
    try:
        fn()
    except E as e:
        assert e.code == code, (e.code, code)
        return e
    raise AssertionError('expected ' + code)

def player(name):
    out = S.h_register({'username': name, 'password': 'secret123', 'dob': '1990-01-01', 'terms_accepted': True,
                        'terms_version': '2026-11-21'}, IP)
    return S.session_user(out['token'])

def setflag(f, v, reason='test'):
    return S.h_admin_cashout_flags({'flag': f, 'value': v, 'reason': reason}, IP)

# ---------------------------------------------------------------------------
def t_defaults_off():
    st = S.h_admin_cashout_status({})
    assert st['flags'] == {f: False for f in FLAGS} and st['payouts_effective'] is False
    assert st['license']['active'] is False and st['emblems_cash_value'] is False and st['payout_rail'] is None
    assert S.jurisdiction_status('US-NJ') == 'blocked' and S.jurisdiction_status('') == 'blocked'
    u = player('guardone')
    r = S.h_cashout_status(u, {})
    assert r['available'] is False and r['reason'] == 'cashout_off', r
    # read at request time: env fallback is seen without a restart, a DB setting beats env
    os.environ['CASHOUT_ENABLED'] = '1'
    try:
        assert S.cashout_flag('CASHOUT_ENABLED') is True
        S.DB.setdefault('settings', {})['CASHOUT_ENABLED'] = False
        assert S.cashout_flag('CASHOUT_ENABLED') is False
    finally:
        os.environ.pop('CASHOUT_ENABLED')
        S.DB['settings'].pop('CASHOUT_ENABLED')
    # env cannot make payouts real without a licence record
    os.environ.update(CASHOUT_ENABLED='1', CASHOUT_REQUESTS_ENABLED='1', CASHOUT_PAYOUTS_ENABLED='1')
    try:
        assert S.payouts_effective() is False
        assert S.h_cashout_status(u, {})['available'] is False
    finally:
        for f in FLAGS:
            os.environ.pop(f)
    return 'all three flags false, every region blocked, player sees available:false; env alone cannot enable payouts'

def t_payouts_need_license():
    n = len(S.DB.get('audit_log', []))
    e = raises('license_required', lambda: setflag('CASHOUT_PAYOUTS_ENABLED', True))
    assert e.status == 403 and S.cashout_flag('CASHOUT_PAYOUTS_ENABLED') is False
    assert S.DB['audit_log'][-1]['action'] == 'flag_change_refused' and len(S.DB['audit_log']) == n + 1
    raises('reason_required', lambda: setflag('CASHOUT_ENABLED', True, reason=''))
    raises('bad_flag', lambda: setflag('MINT_ALL', True))
    for bad in ('[PLACEHOLDER]', 'placeholder-123', '', 'TBD'):
        raises('bad_license', lambda: S.h_admin_cashout_license({'license_id': bad, 'expiry': FUTURE, 'reason': 'x'}, IP))
    raises('license_expired', lambda: S.h_admin_cashout_license({'license_id': 'TEST-LIC-1', 'expiry': PAST, 'reason': 'x'}, IP))
    # an expired stored record also blocks
    S.DB['cashout_license'] = {'license_id': 'OLD-1', 'expiry': PAST}
    raises('license_required', lambda: setflag('CASHOUT_PAYOUTS_ENABLED', True))
    S.DB.pop('cashout_license')
    # with a valid record (staging-only fake id) enabling works and is logged
    S.h_admin_cashout_license({'license_id': 'STAGING-ONLY-001', 'expiry': FUTURE, 'approved_states': ['US-XX'], 'reason': 'staging drill'}, IP)
    setflag('CASHOUT_PAYOUTS_ENABLED', True, 'staging drill')
    assert S.cashout_flag('CASHOUT_PAYOUTS_ENABLED') is True
    assert S.payouts_effective() is False, 'payouts also need CASHOUT_ENABLED and CASHOUT_REQUESTS_ENABLED'
    return 'payouts refused (403 license_required) with no / placeholder / expired licence; refusals are audited'

def t_kill_switch():
    for f in FLAGS:
        setflag(f, True, 'drill')
    assert S.payouts_effective() is True
    u = player('guardtwo')
    r = S.h_cashout_status(u, {})
    assert r['available'] is False and r['reason'] == 'not_eligible', r      # self-declared age only, cashout_blocked
    u['cashout_blocked'] = False; u['age_verified'] = True
    assert S.h_cashout_status(u, {})['reason'] == 'not_available_in_region'
    S.h_admin_cashout_jurisdiction({'code': 'US-XX', 'status': 'allowed', 'reason': 'drill'}, IP)
    u['residence_state'] = 'US-XX'
    r = S.h_cashout_status(u, {})
    assert r['available'] is False and r['reason'] == 'not_offered', r         # no payout rail in this build
    before = len(S.DB['audit_log'])
    out = S.h_admin_cashout_kill({'reason': 'drill: pull the plug'}, IP)
    assert out['flags']['CASHOUT_REQUESTS_ENABLED'] is False and out['flags']['CASHOUT_PAYOUTS_ENABLED'] is False
    assert S.payouts_effective() is False
    e = S.DB['audit_log'][-1]
    assert e['action'] == 'kill_switch' and len(S.DB['audit_log']) == before + 1 and e['before']['CASHOUT_PAYOUTS_ENABLED'] is True
    assert S.h_cashout_status(u, {})['available'] is False
    # the free game still works
    S.h_me(u, {})
    S.h_admin_cashout_jurisdiction({'code': 'US-XX', 'status': 'blocked', 'reason': 'drill over'}, IP)
    setflag('CASHOUT_ENABLED', False, 'drill over')
    u['cashout_blocked'] = True; u['age_verified'] = False
    actions = [x['action'] for x in S.DB['audit_log']]
    for a in ('flag_change', 'kill_switch', 'allowlist_change', 'license_record_set', 'terms_accepted'):
        assert a in actions, a
    return 'one call sets requests + payouts false; still never available; allowlist/licence/flag/kill/terms all audited'

def t_audit_chain():
    ok, bad = S.audit_verify()
    assert ok and bad is None and len(S.DB['audit_log']) >= 10
    log = S.DB['audit_log']
    for mutate in (lambda L: L[3]['after'].__setitem__('x', 1) if isinstance(L[3]['after'], dict) else L[3].__setitem__('after', {'x': 1}),
                   lambda L: L[2].__setitem__('reason', 'edited'),
                   lambda L: L.pop(4),
                   lambda L: L.insert(1, dict(L[1])),
                   lambda L: L.__setitem__(slice(0, 2), [L[1], L[0]])):
        L = copy.deepcopy(log)
        mutate(L)
        ok, bad = S.audit_verify(L)
        assert not ok and bad is not None, 'tampering detected'
    L = copy.deepcopy(log)
    L[-1]['reason'] = 'rewritten'
    assert S.audit_verify(L) == (False, L[-1]['id'])
    assert S.audit_verify(log)[0]
    st = S.h_admin_cashout_audit({'n': ['5']})
    assert st['chain_ok'] and len(st['entries']) == 5
    return 'chain of %d entries verifies; edits, deletions, inserts and reorders are all detected' % len(log)

def t_http_admin():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); port = s.getsockname()[1]; s.close()
    admin = 'adm-' + os.urandom(8).hex()
    env = {k: v for k, v in os.environ.items() if not k.startswith('FIFTYFIVEXTWO_') and not k.startswith('CASHOUT_')}
    env.update(PORT=str(port), FIFTYFIVEXTWO_DATA_FILE=tempfile.mktemp(suffix='.json'), FIFTYFIVEXTWO_ADMIN_TOKEN=admin)
    p = subprocess.Popen([sys.executable, os.path.join(HERE, 'server.py')], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    base = 'http://127.0.0.1:%d' % port
    def call(path, b=None, tok=None):
        h = {'Content-Type': 'application/json'}
        if tok:
            h['Authorization'] = 'Bearer ' + tok
        req = urllib.request.Request(base + path, data=json.dumps(b).encode() if b is not None else None, headers=h)
        try:
            r = urllib.request.urlopen(req, timeout=10)
            return r.status, json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read().decode())
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen(base + '/health', timeout=1); break
            except Exception:
                time.sleep(0.2)
        st, r = call('/admin/cashout/kill', {'reason': 'x'})
        assert st == 404 and r['error'] == 'not_found'
        st, r = call('/admin/cashout/flags', {'flag': 'CASHOUT_ENABLED', 'value': True, 'reason': 'x'}, 'wrong')
        assert st == 404
        st, r = call('/admin/cashout/status')
        assert st == 404
        st, r = call('/admin/cashout/status', tok=admin)
        assert st == 200 and r['flags']['CASHOUT_PAYOUTS_ENABLED'] is False
        st, r = call('/admin/cashout/flags', {'flag': 'CASHOUT_PAYOUTS_ENABLED', 'value': True, 'reason': 'x'}, admin)
        assert st == 403 and r['error'] == 'license_required'
        st, r = call('/admin/cashout/kill', {'reason': 'drill'}, admin)
        assert st == 200 and r['flags']['CASHOUT_REQUESTS_ENABLED'] is False
        # sign-up over real HTTP: refused without terms, refused under 18, accepted the v1.0 way
        st, r = call('/auth/register', {'username': 'httpguard', 'password': 'secret123'})
        assert st == 400 and r['error'] == 'terms_required', (st, r)
        kid = (datetime.datetime.utcnow().date().replace(year=datetime.datetime.utcnow().year - 10)).isoformat()
        st, r = call('/auth/register', {'username': 'httpguard', 'password': 'secret123', 'dob': kid,
                                        'terms_accepted': True, 'terms_version': '2026-11-21'})
        assert st == 403 and r['error'] == 'underage', (st, r)
        st, r = call('/auth/register', {'username': 'httpguard', 'password': 'secret123', 'dob': '1990-01-01',
                                        'terms_accepted': True, 'terms_version': '2026-11-21'})
        assert st == 200 and r['token'], (st, r)
        st, r = call('/cashout/status', tok=r['token'])
        assert st == 200 and r['available'] is False and r['reason'] == 'cashout_off', r
        st, h = call('/health')
        assert set(h) == {'ok', 'service', 'version', 'uptime', 'storage'} and h['version'] == '1.3.0', h
    finally:
        p.terminate()
        try:
            p.wait(timeout=10)
        except Exception:
            p.kill()
    return 'admin routes hidden (404) without the token; payouts 403 without a licence; kill switch, sign-up gate and /health over HTTP'

for name, fn in [('defaults off', t_defaults_off), ('payouts need a licence', t_payouts_need_license),
                 ('kill switch', t_kill_switch), ('audit hash chain', t_audit_chain), ('HTTP admin routes', t_http_admin)]:
    check(name, fn)
for st, name, msg in RESULTS:
    print('%s: %s - %s' % (st, name, msg))
fails = sum(1 for r in RESULTS if r[0] == 'FAIL')
print('TOTAL %d PASS / %d FAIL' % (len(RESULTS) - fails, fails))
sys.exit(1 if fails else 0)
