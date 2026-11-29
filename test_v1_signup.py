"""fiftyfiveXtwo v1.0 sign-up tests: date of birth (18+) and Terms acceptance.
Run:  python3 test_v1_signup.py     (works with or without relaxed.env loaded)
"""
import os, sys, json, tempfile, importlib, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = []

def check(name, fn):
    try:
        RESULTS.append(('PASS', name, fn() or ''))
    except Exception as e:
        import traceback
        traceback.print_exc()
        RESULTS.append(('FAIL', name, repr(e)))

os.environ['FIFTYFIVEXTWO_DATA_FILE'] = tempfile.mktemp(suffix='.json')
os.environ['FIFTYFIVEXTWO_AUTH_LIMIT'] = '100000'
os.environ['FIFTYFIVEXTWO_REG_PER_IP_DAY'] = '100000'
os.environ['FIFTYFIVEXTWO_REQUIRE_AGE_TERMS'] = '1'
os.environ.pop('DATABASE_URL', None)
sys.path.insert(0, HERE)
S = importlib.import_module('server')
E = S.ApiError
TV = '2026-11-21'
N = [0]
TODAY = datetime.datetime.utcnow().date()

def years_ago(n, days=0):
    try:
        d = TODAY.replace(year=TODAY.year - n)
    except ValueError:              # 29 Feb today, non-leap target year
        d = TODAY.replace(year=TODAY.year - n, day=28)
    return (d + datetime.timedelta(days=days)).isoformat()

def body(**kw):
    N[0] += 1
    b = {'username': 'su%03d' % N[0], 'password': 'secret123', 'dob': '1990-01-01',
         'terms_accepted': True, 'terms_version': TV}
    b.update(kw)
    return {k: v for k, v in b.items() if v is not Ellipsis}

def raises(code, b, status=None):
    try:
        S.h_register(b, '10.9.0.%d' % (N[0] % 250))
    except E as e:
        assert e.code == code, (e.code, code)
        if status:
            assert e.status == status, (e.status, status)
        assert b['username'].lower() not in S.DB['names'], 'refused sign-up must not create an account'
        return
    raise AssertionError('expected ' + code)

def t_terms():
    raises('terms_required', body(terms_accepted=...))
    raises('terms_required', body(terms_accepted=False))
    raises('terms_required', body(terms_accepted='true'))      # must be a real true, not a string
    raises('terms_required', body(terms_accepted=1))
    raises('terms_required', body(terms_version=...))
    raises('terms_required', body(terms_version='2025-01-01'))
    assert S.TERMS_VERSION == TV
    html = open(os.path.join(HERE, 'docs', 'terms.html'), encoding='utf-8').read()
    assert '<meta name="terms-version" content="%s">' % TV in html, 'terms.html version must match the server'
    gd = open(os.path.join(HERE, 'app', 'scripts', 'screens', 'login.gd'), encoding='utf-8').read()
    assert 'TERMS_VERSION := "%s"' % TV in gd, 'app version must match the server'
    return 'no box / false / "true" / 1 / missing or old version all refused; app, server and terms.html agree on %s' % TV

def t_dob():
    raises('dob_required', body(dob=...))
    raises('dob_required', body(dob='  '))
    for bad in ('1990/01/01', '01-01-1990', '1990-1-1', '19900101', 'abc', 19900101, ['1990-01-01']):
        raises('bad_dob', body(dob=bad))
    raises('bad_dob', body(dob='1990-02-30'))
    raises('bad_dob', body(dob='2001-02-29'))                  # not a leap year
    raises('bad_dob', body(dob='1899-12-31'))
    raises('bad_dob', body(dob=(TODAY + datetime.timedelta(days=1)).isoformat()))
    S.h_register(body(dob='2000-02-29'), '10.9.1.1')            # real leap day is fine
    return 'missing, badly written, impossible, pre-1900 and future dates refused; 29 Feb 2000 accepted'

def t_age():
    raises('underage', body(dob=years_ago(10)), 403)
    raises('underage', body(dob=years_ago(18, days=1)), 403)   # turns 18 tomorrow
    raises('underage', body(dob=TODAY.isoformat()), 403)
    S.h_register(body(dob=years_ago(18)), '10.9.1.2')          # 18th birthday today
    assert S.age_on(datetime.date(2008, 11, 23), datetime.date(2026, 11, 22)) == 17
    assert S.age_on(datetime.date(2008, 11, 22), datetime.date(2026, 11, 22)) == 18
    return 'under 18 refused with 403 (including "18 tomorrow"); 18th birthday today is allowed'

def t_saved():
    n = len(S.DB.get('audit_log', []))
    b = body(dob='1995-06-15')
    out = S.h_register(b, '10.9.1.3')
    u = S.DB['users'][S.DB['names'][b['username'].lower()]]
    assert u['dob'] == '1995-06-15' and u['terms_version'] == TV and isinstance(u['terms_accepted_at'], int)
    assert u['age_verified'] is False and u['cashout_blocked'] is True
    e = S.DB['audit_log'][-1]
    assert len(S.DB['audit_log']) == n + 1 and e['action'] == 'terms_accepted' and e['uid'] == u['uid']
    assert 'dob' not in json.dumps(e), 'the audit log must not copy the date of birth'
    assert S.audit_verify()[0]
    # the date of birth is never sent back to the app or shown to anyone
    me = S.session_user(out['token'])
    for blob in (out, S.h_me(me, {})):
        assert '1995-06-15' not in json.dumps(blob, default=str), 'date of birth leaked in a response'
    return 'dob, terms version and time saved; age_verified false, cash-out blocked; audited; dob never sent back'

def t_switch_and_old_accounts():
    os.environ['FIFTYFIVEXTWO_REQUIRE_AGE_TERMS'] = '0'
    try:
        b = body(dob=..., terms_accepted=..., terms_version=...)
        S.h_register(b, '10.9.1.4')
        u = S.DB['users'][S.DB['names'][b['username'].lower()]]
        assert u['dob'] is None and u['terms_version'] is None and u['cashout_blocked'] is True
    finally:
        os.environ['FIFTYFIVEXTWO_REQUIRE_AGE_TERMS'] = '1'
    old = {'uid': 'legacy1'}
    S.user_fix(old)
    assert old['dob'] is None and old['cashout_blocked'] is True and old['age_verified'] is False
    return 'FIFTYFIVEXTWO_REQUIRE_AGE_TERMS=0 turns the gate off (tests/dev only); old 5.5.1 accounts get safe defaults'

def t_health():
    h = S.h_health({})
    assert set(h) == {'ok', 'service', 'version', 'uptime', 'storage'} and h['version'] == '1.4.0', h
    return '/health shows only ok, service, version, uptime, storage'

for name, fn in [('terms acceptance', t_terms), ('date of birth format', t_dob), ('18+ only', t_age),
                 ('what is saved', t_saved), ('switch and old accounts', t_switch_and_old_accounts), ('/health', t_health)]:
    check(name, fn)
for st, name, msg in RESULTS:
    print('%s: %s - %s' % (st, name, msg))
fails = sum(1 for r in RESULTS if r[0] == 'FAIL')
print('TOTAL %d PASS / %d FAIL' % (len(RESULTS) - fails, fails))
sys.exit(1 if fails else 0)
