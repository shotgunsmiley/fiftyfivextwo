"""fiftyfiveXtwo test-server mode (testmode.py) (master prompt phase 1: repeatable test accounts).

Only active when the server starts with FIFTYFIVEXTWO_TEST_SERVER=1. On the live server none of
these routes exist (they answer 404 like any unknown path) and /health is unchanged.

  GET  /health                 adds test_server: true and the rules/schema versions
  POST /test/reset_me          (signed in) resets YOUR account to a known start: 100 fresh Emblems,
                               0 eligible, no receipts, rules card not yet seen, no queue tickets
  POST /test/finish_duel       (signed in) settle your newest active duel as a win, loss or draw
  POST /test/seed              (public) makes or resets tester1..tester4 (password test1234) the same way;
                               testers skip the new-account wait and may duel each other from one phone

Every Emblem move still goes through the double-entry ledger (mint/burn), so the books balance.
Test Emblems have no cash value.
"""
import os

S = None
START_FRESH = 100
TESTERS = ['tester1', 'tester2', 'tester3', 'tester4']
TEST_PASSWORD = 'test1234'


def enabled():
    return os.environ.get('FIFTYFIVEXTWO_TEST_SERVER', '') in ('1', 'true', 'yes')


def reset_account(u):
    uid = u['uid']
    # leave every queue and pending invite (their stakes come back first)
    for q in list(S.DB.get('queue', [])):
        if q.get('uid') == uid:
            S.DB['queue'].remove(q)
            S.move('escrow', S.U(uid), q['stake'], 'test_reset_refund', '')
    for inv in list(S.DB.get('invites', [])):
        if inv.get('from') == uid:
            S.DB['invites'].remove(inv)
            S.move('escrow', S.U(uid), inv['stake'], 'test_reset_refund', inv.get('id', ''))
    bal = int(u['balance'])
    if bal > START_FRESH:
        S.move(S.U(uid), 'burn', bal - START_FRESH, 'test_reset')
    elif bal < START_FRESH:
        S.move('mint', S.U(uid), START_FRESH - bal, 'test_reset')
    w = u.setdefault('wallet', {})
    w.update({'eligible': 0, 'rules_ack': 0, 'provenance': 'test_reset', 'reserved': {}})
    for rid in [r for r, x in S.DB.get('receipts', {}).items() if x.get('uid') == uid]:
        del S.DB['receipts'][rid]
    u.pop('wallet_session', None)
    S.save()
    return u


def h_reset_me(u, b):
    reset_account(u)
    return {'ok': True, 'message': 'Test account reset: 100 fresh, 0 eligible.', 'profile': S.profile_view(u)}


def h_finish_duel(u, b):
    """Test shortcut: score your newest active duel (you: 'win', 'loss' or 'draw') and settle it now."""
    want = str(b.get('result', 'win'))
    ms = sorted([m for m in S.DB['matches'].values() if m['state'] == 'active' and u['uid'] in m['players']], key=lambda m: -m['created'])
    if not ms:
        raise S.ApiError('no_duel', 'You have no active duel.')
    m = ms[0]
    other = [p for p in m['players'] if p != u['uid']][0]
    mine, theirs = {'win': (60, 30), 'loss': (30, 60), 'draw': (40, 40)}.get(want, (60, 30))
    m['subs'][u['uid']] = {'score': mine}
    m['subs'][other] = {'score': theirs}
    S.settle_match(m)
    S.save()
    return {'ok': True, 'match': m['id'], 'result': m['result']}


def h_seed(b, ip):
    made = []
    for name in TESTERS:
        uid = S.DB['names'].get(name)
        if uid is None:
            u = S.new_user(name, TEST_PASSWORD)
            u['dob'] = '1990-01-01'
            u['age_verified'] = True
            u['terms_version'] = 'test'
            S.DB['users'][u['uid']] = u
            S.DB['names'][name] = u['uid']
        u = S.DB['users'][S.DB['names'][name]]
        S.user_fix(u)
        u['created'] = min(u.get('created', S.now()), S.now() - 30 * 86400)   # past the new-account wait
        u['practice_n'] = max(int(u.get('practice_n', 0)), 99)                 # past the practice-first rule
        reset_account(u)
        made.append(name)
    return {'ok': True, 'accounts': made, 'password': TEST_PASSWORD, 'fresh_each': START_FRESH}


def h_xp(u, b):
    """Test server only: add XP (the level gates still hold it back) and ore, {"ore": {"coal": 12}}, to yourself."""
    u['xp'] = int(u.get('xp', 0)) + max(0, min(10 ** 6, S.to_int(b.get('xp'), 0)))
    ore = b.get('ore') if isinstance(b.get('ore'), dict) else {}
    for k, n in ore.items():
        if k in u['ore']:
            u['ore'][k] += max(0, min(10 ** 4, S.to_int(n, 0)))
    S.save()
    return {'ok': True, 'xp': u['xp'], 'level': 0, 'title': ''}


def seed_on_boot():
    """Test server only: make the tester accounts if they are missing (a free host forgets its files on restart)."""
    if enabled() and any(n not in S.DB['names'] for n in TESTERS):
        with S.DB_LOCK:
            h_seed({}, '')
            S.save()


def install(g):
    global S
    import sys
    S = sys.modules[g['__name__']]
    prev_health = g['GET_PUBLIC']['/health']

    def h_health(q):
        out = prev_health(q)
        if enabled():          # the live /health keeps its exact shape
            out['test_server'] = True
            out['schema'] = S.DB.get('schema', 0)
        return out
    g['GET_PUBLIC']['/health'] = h_health
    if enabled():
        # one phone, two test accounts: testers may duel each other from the same network
        prev_linked = g['linked']

        def linked(a, b):
            if a and b and a.get('username') in TESTERS and b.get('username') in TESTERS:
                return False
            return prev_linked(a, b)
        g['linked'] = linked
        g['POST_AUTH']['/test/reset_me'] = h_reset_me
        g['POST_AUTH']['/test/finish_duel'] = h_finish_duel
        g['POST_AUTH']['/test/xp'] = h_xp
        g['POST_PUBLIC']['/test/seed'] = h_seed
