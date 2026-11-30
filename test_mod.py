"""fiftyfiveXtwo moderator tools + World 2 closed.
Run:  python test_mod.py
"""
import os, sys, tempfile, importlib, time

for k in list(os.environ):
    if k.startswith('FIFTYFIVEXTWO_'):
        del os.environ[k]
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ['FIFTYFIVEXTWO_DATA_FILE'] = tempfile.mktemp(suffix='.json')
os.environ['FIFTYFIVEXTWO_MODS'] = 'boss_mod'
os.environ.pop('DATABASE_URL', None)
sys.path.insert(0, HERE)
S = importlib.import_module('server')
MT = importlib.import_module('mod_tools')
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
def reg(name=None):
    N[0] += 1
    name = name or 'pl%03d' % N[0]
    ip = '10.9.%d.%d' % (N[0] // 200, N[0] % 200)
    S.REQ.ip = ip
    out = S.h_register({'username': name, 'password': 'secret123', 'dob': '1990-01-01', 'terms_accepted': True, 'terms_version': '2026-11-21'}, ip)
    u = S.DB['users'][S.DB['names'][name.lower()]]
    u['created'] -= 72 * 3600
    return u, out['token']


def login(name):
    return S.POST_PUBLIC['/auth/login']({'username': name, 'password': 'secret123'}, '10.9.250.1')


mod, mod_tok = reg('boss_mod')
bob, bob_tok = reg('bob_player')
amy, _ = reg('amy_player')


def t_worlds_closed():
    v = S.worlds_view()
    assert [w['id'] for w in v] == [1], v
    assert S._wid(2) == 1 and S._wid(1) == 1 and S._wid('x') == 1
    assert 2 in S.WORLDS           # the code for World 2 is still there
    return 'only World 1 is listed; asking for World 2 lands on World 1'


def t_only_mods():
    raises('not_found', lambda: P['/mod/mute'](bob, {'name': 'amy_player', 'length': '1h'}))
    raises('not_found', lambda: G['/mod/lookup'](bob, {'name': ['amy_player']}))
    assert G['/me'](mod, {}).get('mod') is True
    assert 'mod' not in G['/me'](bob, {})
    return 'non-mods get 404 on every /mod address'


def t_mute():
    P['/mod/mute'](mod, {'name': 'bob_player', 'length': '10m', 'reason': 'spam'})
    raises('muted', lambda: P['/chat/send'](bob, {'text': 'hi'}))
    tick(601)
    S.REQ.ip = '10.9.0.2'
    assert P['/chat/send'](bob, {'text': 'hello again'})['ok']
    P['/mod/mute'](mod, {'name': 'bob_player', 'length': 'perm'})
    tick(10 ** 6)
    raises('muted', lambda: P['/chat/send'](bob, {'text': 'hi'}))
    P['/mod/unmute'](mod, {'name': 'bob_player'})
    tick(3)
    assert P['/chat/send'](bob, {'text': 'free'})['ok']
    raises('bad_length', lambda: P['/mod/mute'](mod, {'name': 'bob_player', 'length': '9y'}))
    return 'mute blocks chat, expires, permanent works, unmute works'


def t_ban():
    raises('reason_needed', lambda: P['/mod/ban'](mod, {'name': 'bob_player', 'length': '1d'}))
    assert S.session_user(bob_tok) is not None
    P['/mod/ban'](mod, {'name': 'bob_player', 'length': '1d', 'reason': 'botting'})
    assert S.session_user(bob_tok) is None
    raises('banned', lambda: login('bob_player'))
    assert not any(v['uid'] == bob['uid'] for v in S.DB['sessions'].values())
    tick(86401)
    assert login('bob_player')['ok']
    P['/mod/ban'](mod, {'name': 'bob_player', 'length': 'perm', 'reason': 'again'})
    raises('banned', lambda: login('bob_player'))
    P['/mod/unban'](mod, {'name': 'bob_player'})
    assert login('bob_player')['ok']
    return 'ban ends sessions, blocks login with the reason, expires, unban works'


def t_kick():
    t = login('amy_player')['token']
    assert S.session_user(t) is not None
    P['/mod/kick'](mod, {'name': 'amy_player'})
    assert S.session_user(t) is None
    assert login('amy_player')['ok']
    return 'kick logs the player out but they can come back'


def t_no_mod_on_mod_or_self():
    mod2, _ = reg('second_mod')
    S.DB['mod']['mods'].append('second_mod')
    raises('is_mod', lambda: P['/mod/ban'](mod, {'name': 'second_mod', 'length': '1d', 'reason': 'x'}))
    raises('not_yourself', lambda: P['/mod/mute'](mod, {'name': 'boss_mod', 'length': '1h'}))
    return 'mods cannot act on themselves or other mods'


def t_no_emblems():
    before = dict(S.DB['accounts'])
    bals = {u: S._bal_get(S.U(u)) for u in S.DB['users']}
    paths = [p for p in list(P) + list(G) if p.startswith('/mod/')]
    assert all('emblem' not in p and 'give' not in p and 'grant' not in p for p in paths), paths
    P['/mod/announce'](mod, {'text': 'Server restart at 9 PM'})
    G['/mod/lookup'](mod, {'name': ['amy_player']})
    assert dict(S.DB['accounts']) == before
    assert {u: S._bal_get(S.U(u)) for u in S.DB['users']} == bals
    return 'no mod address moves Emblems'


def t_announce_and_chat_delete():
    P['/mod/announce'](mod, {'text': 'War Call opens Saturday', 'minutes': 30})
    assert G['/me'](bob, {})['announce']['text'] == 'War Call opens Saturday'
    tick(31 * 60)
    assert 'announce' not in G['/me'](bob, {})
    tick(3)
    S.REQ.ip = '10.9.0.2'
    m = P['/chat/send'](bob, {'text': 'rude words'})['message']
    P['/mod/chat/delete'](mod, {'id': m['id']})
    assert not any(x.get('id') == m['id'] for x in S.DB['messages'])
    return 'announcement shows on /me then expires; chat line deleted'


def t_reports_and_log():
    P['/report'](amy, {'name': 'bob_player', 'reason': 'cheating', 'note': 'perfect every swing'})
    assert P['/report'](amy, {'name': 'bob_player', 'reason': 'cheating'}).get('already')
    raises('not_yourself', lambda: P['/report'](amy, {'name': 'amy_player'}))
    r = G['/mod/reports'](mod, {})['reports']
    assert r and r[0]['who'] == 'bob_player'
    P['/mod/report/close'](mod, {'id': r[0]['id'], 'note': 'watching'})
    assert not G['/mod/reports'](mod, {})['reports']
    lk = G['/mod/lookup'](mod, {'name': ['bob_player']})['player']
    assert lk['reports'] and lk['username'] == 'bob_player'
    log = G['/mod/log'](mod, {})['log']
    acts = {e['action'] for e in log}
    assert {'mute', 'ban', 'unban', 'kick', 'announce', 'delete_chat', 'report_close'} <= acts, acts
    assert any(e['action'].startswith('mod_') for e in S.DB['audit_log'])
    return 'reports queue, close, lookup shows them, every action in the mod log and audit log'


def t_admin_adds_mod():
    out = S.POST_ADMIN['/admin/mods']({'name': 'amy_player'}, '1.2.3.4')
    assert 'amy_player' in out['mods'] and MT.is_mod(amy)
    S.POST_ADMIN['/admin/mods']({'name': 'amy_player', 'remove': True}, '1.2.3.4')
    assert not MT.is_mod(amy)
    return 'admin token can add and remove a mod'


for n, f in [('World 2 closed', t_worlds_closed), ('only mods', t_only_mods), ('mute', t_mute), ('ban', t_ban),
             ('kick', t_kick), ('no mod on mod', t_no_mod_on_mod_or_self), ('no Emblems', t_no_emblems),
             ('announce + delete chat', t_announce_and_chat_delete), ('reports + log', t_reports_and_log),
             ('admin adds a mod', t_admin_adds_mod)]:
    check(n, f)

bad = 0
for st, n, d in RESULTS:
    print('%s  %-26s %s' % (st, n, d))
    bad += st != 'PASS'
print('%d/%d passed' % (len(RESULTS) - bad, len(RESULTS)))
sys.exit(1 if bad else 0)
