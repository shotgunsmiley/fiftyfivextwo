"""fiftyfiveXtwo 1.8 master prompt phase 4 (arena queue, stakes, session loop, social, competition).
Run:  python3 test_phase4.py
"""
import os, sys, tempfile, importlib, time
for k in list(os.environ):
    if k.startswith('FIFTYFIVEXTWO_'):
        del os.environ[k]
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ['FIFTYFIVEXTWO_DATA_FILE'] = tempfile.mktemp(suffix='.json')
os.environ['FIFTYFIVEXTWO_BOTS'] = '0'
os.environ.pop('DATABASE_URL', None)
sys.path.insert(0, HERE)
S = importlib.import_module('server')
AR = importlib.import_module('arena')
CLOCK = [time.time()]
S.now = lambda: CLOCK[0]
S.save = lambda *a, **k: None
P, G = S.POST_AUTH, S.GET_AUTH
RESULTS = []
N = [0]


def check(name, fn):
    try:
        RESULTS.append(('PASS', name, fn() or ''))
    except Exception as e:
        import traceback
        traceback.print_exc()
        RESULTS.append(('FAIL', name, repr(e)))


def eq(a, b, what=''):
    if a != b:
        raise AssertionError('%s: %r != %r' % (what, a, b))


def raises(code, fn):
    try:
        fn()
    except S.ApiError as e:
        if e.code != code:
            raise AssertionError('expected %s, got %s' % (code, e.code))
        return
    raise AssertionError('expected %s, nothing raised' % code)


def adv(s):
    CLOCK[0] += s


def q(**kw):
    return {k: [str(v)] for k, v in kw.items()}


def duelist(fresh=200):
    N[0] += 1
    S.REQ.ip = '10.8.%d.%d' % (N[0] // 200, N[0] % 200 + 1)
    u = S.new_user('p4%03d' % N[0], 'secret123')
    S.DB['users'][u['uid']] = u
    S.DB['names'][u['username']] = u['uid']
    S.user_fix(u)
    S.move('mint', S.U(u['uid']), fresh, 'test')
    u['created'] = S.now() - 30 * 86400
    u['practice_n'] = 99
    u['ip_hist'] = {'ip-%s' % u['uid']: S.now()}
    return u


def clear_queues():
    for x in list(S.DB['queue']):
        P['/pvp/cancel'](S.DB['users'][x['uid']], {})
    S.DB['invites'][:] = []


# ------------------------------------------------------------------ A21-A26
def t_a21_occupancy_excludes_self_and_expires():
    clear_queues()
    a, b, c = duelist(), duelist(), duelist()
    P['/pvp/queue'](a, {'game': 'quickdraw', 'stake': 25})
    P['/pvp/queue'](b, {'game': 'sniper', 'stake': 10})
    occ = G['/arena/queues'](a, q())['queues']
    eq(occ, {'sniper': {'10': 1}}, 'a never counts itself')
    eq(G['/arena/queues'](c, q())['queues'], {'quickdraw': {'25': 1}, 'sniper': {'10': 1}})
    bal = a['balance']
    adv(S.QUEUE_TTL + 1)
    eq(G['/arena/queues'](c, q())['queues'], {}, 'stale tickets expire')
    eq(a['balance'], bal + 25, 'expired ticket refunded')


def t_a22_ticket_follows_and_settles_once():
    clear_queues()
    a, b = duelist(), duelist()
    P['/pvp/queue'](a, {'game': 'quickdraw', 'stake': 10})
    eq(S.profile_view(a)['ticket']['stake'], 10, 'ticket on the profile for the HUD')
    # mine meanwhile: a retried strike replays its first answer (no double reward)
    st = S.h_mine_start(a, {'tier': 1})
    adv(0.6)
    body = {'id': st['id'], 'tap_ms': 400, 'action_id': 'mine-1'}
    r1 = P['/mine/strike'](a, dict(body))
    r2 = P['/mine/strike'](a, dict(body))
    r2.pop('replayed', None)
    eq(r1, r2, 'strike settles once')
    out = P['/pvp/queue'](b, {'game': 'quickdraw', 'stake': 10})
    eq(out['status'], 'matched')
    eq(S.profile_view(a)['ticket'], None, 'ticket gone once matched')
    eq(sum(1 for m in S.DB['matches'].values() if a['uid'] in m['players'] and m['state'] == 'active'), 1, 'one match')


def t_a23_alerts_and_stale_invites():
    clear_queues()
    a, b = duelist(), duelist()
    P['/pvp/challenge'](a, {'game': 'quickdraw', 'stake': 10, 'username': b['username']})
    al = G['/arena/alerts'](b, q())
    eq((len(al['invites']), al['invites'][0]['from']), (1, a['username']))
    assert 0 < al['invites'][0]['expires_in'] <= S.QUEUE_TTL
    bal = a['balance']
    adv(S.QUEUE_TTL + 5)                        # the phone slept through it
    eq(G['/arena/alerts'](b, q())['invites'], [], 'stale invitation resolved on resume')
    eq(a['balance'], bal + 10, 'and refunded')
    raises('invite_gone', lambda: P['/pvp/respond'](b, {'invite_id': al['invites'][0]['id'], 'accept': True}))
    P['/pvp/queue'](a, {'game': 'sniper', 'stake': 10})
    P['/pvp/queue'](b, {'game': 'sniper', 'stake': 10})
    r = G['/arena/alerts'](a, q())['match_ready']
    eq((r['vs'], r['game']), (b['username'], 'sniper'), 'match ready alert')


def t_a24_nearby_stake_and_switch():
    clear_queues()
    a, b = duelist(), duelist()
    P['/pvp/queue'](b, {'game': 'quickdraw', 'stake': 50})
    P['/pvp/queue'](a, {'game': 'quickdraw', 'stake': 25})
    s = G['/arena/queues'](a, q())['suggest']
    eq((s['stake'], s['waiting']), (50, 1), 'occupied neighbour suggested')
    bal = a['balance']
    out = P['/arena/switch'](a, {'stake': 50})
    eq((out['status'], out['replaced']), ('matched', 25), 'switch replaces the ticket')
    eq(a['balance'], bal + 25 - 50, 'old stake back, new stake held')
    eq([x for x in S.DB['queue'] if x['uid'] == a['uid']], [], 'only one ticket ever')


def t_a25_meetup_server_time():
    a = duelist()
    when = int(S.now()) + 3 * 3600
    m = P['/arena/meetup'](a, {'title': 'Friday quickdraw', 'game': 'quickdraw', 't': when})['meetup']
    eq(m['t'], when, 'stored as server epoch')
    raises('bad_time', lambda: P['/arena/meetup'](a, {'title': 'x', 'game': 'quickdraw', 't': int(S.now()) - 10}))
    lst = G['/arena/meetups'](a, q())
    assert any(x['id'] == m['id'] for x in lst['meetups']) and lst['now'] == int(S.now())


def t_a26_wait_estimates():
    clear_queues()
    S.DB['queue_waits'] = {}
    eq(AR.estimate('sniper', 25)['enough'], False, 'sparse queue says not enough data')
    for wait in (30, 60, 90):
        a, b = duelist(), duelist()
        P['/pvp/queue'](a, {'game': 'sniper', 'stake': 25})
        adv(wait)
        P['/pvp/queue'](b, {'game': 'sniper', 'stake': 25})
    e = AR.estimate('sniper', 25)
    eq((e['enough'], e['samples'], e['median_s']), (True, 3, 60))
    adv(AR.WAIT_KEEP + 1)
    eq(AR.estimate('sniper', 25)['enough'], False, 'old waits expire')


for name, fn in list(globals().items()):
    if name.startswith('t_') and callable(fn):
        check(name[2:], fn)

for r in RESULTS:
    print(r[0], r[1], r[2] if r[0] == 'FAIL' else '')
fails = sum(1 for r in RESULTS if r[0] == 'FAIL')
print('%d passed, %d failed' % (len(RESULTS) - fails, fails))
sys.exit(1 if fails else 0)
