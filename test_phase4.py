"""fiftyfiveXtwo 1.8 master prompt phase 4 (arena queue, stakes, session loop, social, competition).
Run:  python3 test_phase4.py
"""
import os, sys, tempfile, importlib, time, json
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



# ------------------------------------------------------------------ A27-A29, B21, B27
DU = importlib.import_module('duels')


def inv_for(u):
    return G['/pvp/status'](u, q())['invites']


def play(m, sa, sb):
    a, b = m['players']
    m['subs'][a] = {'score': sa}
    m['subs'][b] = {'score': sb}
    S.settle_match(m)


def challenge_matched(a, b, stake=10, game='quickdraw'):
    r = P['/pvp/challenge'](a, {'username': b['username'], 'game': game, 'stake': stake})
    i = inv_for(b)[0]
    out = P['/pvp/respond'](b, {'invite_id': r['invite_id'], 'accept': True, 'terms_hash': i['terms_hash']})
    return S.DB['matches'][out['match']['id']]


def t_a27_terms_versioned_edit_invalidates():
    clear_queues()
    a, b = duelist(), duelist()
    r = P['/pvp/challenge'](a, {'username': b['username'], 'game': 'quickdraw', 'stake': 10})
    i1 = inv_for(b)[0]
    eq((i1['v'], i1['terms']['stake'], i1['terms']['from']), (1, 10, a['username']))
    e = P['/pvp/invite/edit'](a, {'invite_id': r['invite_id'], 'stake': 25})
    eq(a['balance'], 175, 'old stake refunded, new one held')
    i2 = inv_for(b)[0]
    eq((i2['v'], i2['terms']['stake'], len(inv_for(b))), (2, 25, 1))
    assert i2['terms_hash'] != i1['terms_hash']
    raises('terms_changed', lambda: P['/pvp/respond'](b, {'invite_id': r['invite_id'], 'accept': True, 'terms_hash': i1['terms_hash']}))
    raises('terms_changed', lambda: P['/pvp/respond'](b, {'invite_id': i2['id'], 'accept': True, 'terms_hash': i1['terms_hash']}))
    raises('terms_changed', lambda: P['/pvp/respond'](b, {'invite_id': i2['id'], 'accept': True}))
    out = P['/pvp/respond'](b, {'invite_id': i2['id'], 'accept': True, 'terms_hash': i2['terms_hash']})
    m = S.DB['matches'][out['match']['id']]
    eq((m['stake'], m['terms_hash'], b['balance']), (25, i2['terms_hash'], 175))


def t_a27_first_version_without_hash_still_accepts():
    clear_queues()
    a, b = duelist(), duelist()
    r = P['/pvp/challenge'](a, {'username': b['username'], 'game': 'sniper', 'stake': 10})
    eq(P['/pvp/respond'](b, {'invite_id': r['invite_id'], 'accept': True})['status'], 'matched')


def t_a28_equal_rematch_never_raises_exposure():
    clear_queues()
    a, b = duelist(), duelist()
    m = challenge_matched(a, b, 25)
    play(m, 20, 50)                                   # b wins
    bal_a, bal_b = a['balance'], b['balance']
    r = P['/pvp/rematch'](a, {'match_id': m['id']})
    eq((r['stake'], r['kind'], r['previous']), (25, 'rematch', 25), 'previous stake first')
    eq(a['balance'], bal_a - 25)
    raises('already', lambda: P['/pvp/rematch'](b, {'match_id': m['id']}))
    i = inv_for(b)[0]
    eq((i['kind'], i['terms']['stake'], i['previous']), ('rematch', 25, 25))
    out = P['/pvp/respond'](b, {'invite_id': i['id'], 'accept': True, 'terms_hash': i['terms_hash']})
    m2 = S.DB['matches'][out['match']['id']]
    eq((m2['stake'], m2['rematch_of'], b['balance']), (25, m['id'], bal_b - 25), 'exposure unchanged')
    play(m2, 30, 30)
    r3 = P['/pvp/rematch'](b, {'match_id': m2['id'], 'stake': 10})
    eq(r3['kind'], 'rematch', 'a lower rematch is ordinary')
    raises('already', lambda: P['/pvp/rematch'](a, {'match_id': m['id']}))


def t_a29_raised_rematch_needs_fresh_acceptance():
    clear_queues()
    a, b = duelist(), duelist()
    m = challenge_matched(a, b, 10)
    play(m, 20, 50)
    bal_a = a['balance']
    r = P['/pvp/rematch'](a, {'match_id': m['id'], 'stake': 50})
    eq((r['kind'], r['stake']), ('raised', 50))
    i = inv_for(b)[0]
    raises('terms_changed', lambda: P['/pvp/respond'](b, {'invite_id': i['id'], 'accept': True}))
    raises('confirm_raise', lambda: P['/pvp/respond'](b, {'invite_id': i['id'], 'accept': True, 'terms_hash': i['terms_hash']}))
    # denial: refunded at once, and the duel can be rematched again
    P['/pvp/respond'](b, {'invite_id': i['id'], 'accept': False})
    eq(a['balance'], bal_a, 'declined raise refunded')
    # timeout: an unanswered raise lapses after 2 minutes and is refunded
    P['/pvp/rematch'](a, {'match_id': m['id'], 'stake': 50})
    adv(DU.RAISE_TTL + 1)
    eq(inv_for(b), [], 'raise lapsed')
    eq(a['balance'], bal_a, 'lapsed raise refunded')
    # disconnect: the accept is retried with the same action id after a dropped line; one stake only
    P['/pvp/rematch'](a, {'match_id': m['id'], 'stake': 50})
    i = inv_for(b)[0]
    bal_b = b['balance']
    body = {'invite_id': i['id'], 'accept': True, 'terms_hash': i['terms_hash'], 'confirm_raise': True, 'action_id': 'retry-1'}
    o1 = P['/pvp/respond'](b, dict(body))
    o2 = P['/pvp/respond'](b, dict(body))
    eq(o1['match']['id'], o2['match']['id'])
    eq(b['balance'], bal_b - 50, 'retried accept staked once')


def t_b21_square_inspect_then_accept():
    clear_queues()
    a, b, c = duelist(), duelist(), duelist()
    o = P['/arena/open'](a, {'game': 'sniper', 'stake': 25})['open']
    eq(a['balance'], 175)
    raises('already_posted', lambda: P['/arena/open'](a, {'game': 'sniper', 'stake': 10}))
    sq = G['/arena/square'](b, q())['open']
    eq((len(sq), sq[0]['by'], sq[0]['pot'], sq[0]['burn'], sq[0]['max_loss']), (1, a['username'], 50, 2, 25))
    eq(S.live_default_busy(a['uid']), 'square', 'a banner over the poster in town')
    raises('terms_changed', lambda: P['/arena/open/accept'](b, {'id': o['id']}))
    raises('own_challenge', lambda: P['/arena/open/accept'](a, {'id': o['id'], 'terms_hash': o['terms_hash']}))
    out = P['/arena/open/accept'](b, {'id': o['id'], 'terms_hash': sq[0]['terms_hash']})
    eq((out['status'], b['balance']), ('matched', 175))
    raises('invite_gone', lambda: P['/arena/open/accept'](c, {'id': o['id'], 'terms_hash': o['terms_hash']}))
    o2 = P['/arena/open'](c, {'game': 'quickdraw', 'stake': 10})['open']
    P['/arena/open/cancel'](c, {'id': o2['id']})
    eq(c['balance'], 200, 'withdrawn challenge refunded')
    P['/arena/open'](c, {'game': 'quickdraw', 'stake': 10})
    adv(DU.OPEN_TTL + 1)
    eq(G['/arena/square'](b, q())['open'], [])
    eq(c['balance'], 200, 'expired challenge refunded')


def t_b27_rival_records_by_ruleset_and_season():
    clear_queues()
    a, b = duelist(), duelist()
    m = challenge_matched(a, b, 10, 'quickdraw')
    play(m, 50, 20)
    S.settle_match(m)                                  # a retried settle
    DU.record_match(m)
    m2 = challenge_matched(a, b, 0, 'sniper')
    play(m2, 30, 30)
    m3 = challenge_matched(b, a, 0, 'quickdraw')
    play(m3, 50, 20)                                   # b wins
    r = G['/arena/rival'](a, q(name=b['username']))
    rows = {x['ruleset']: (x['wins'], x['losses'], x['draws']) for x in r['records']}
    eq(rows, {'quickdraw': (1, 1, 0), 'sniper': (0, 0, 1)}, 'counted once each, by ruleset')
    eq(r['total'], {'wins': 1, 'losses': 1, 'draws': 1})
    os.environ['FIFTYFIVEXTWO_FAKE_SEASON'] = '2099-01'
    try:
        m4 = challenge_matched(a, b, 0, 'quickdraw')
        play(m4, 50, 20)
        seasons = sorted({x['season'] for x in G['/arena/rival'](a, q(name=b['username']))['records']})
        eq(len(seasons), 2, 'a new season starts its own record')
    finally:
        del os.environ['FIFTYFIVEXTWO_FAKE_SEASON']
    st = G['/pvp/status'](a, q())
    eq(st['matches'][0]['record']['wins'] >= 1, True)



# ------------------------------------------------------------------ A31-A40 session loop
LP = importlib.import_module('loop')


def ideal(ch, after=200):
    best = None
    for target in (ch['zone_center'], 2 - ch['zone_center']):
        t = ((target - ch['offset']) % 2.0) / ch['speed'] * 1000.0
        while t < after:
            t += 2.0 / ch['speed'] * 1000.0
        best = t if best is None else min(best, t)
    return best


def strike(u, tier=1, aid=None):
    adv(2.0)
    st = S.h_mine_start(u, {'tier': tier})
    tap = int(ideal(st['challenge']))
    adv(tap / 1000.0 + 0.02)
    b = {'id': st['id'], 'tap_ms': tap}
    if aid:
        b['action_id'] = aid
    return P['/mine/strike'](u, b)


def clear_vein(u, tier=1):
    for _ in range(80):
        if strike(u, tier)['cleared']:
            return
    raise AssertionError('vein never cleared')


def t_a31_five_minute_run_has_a_finish():
    u = duelist()
    r = P['/loop/run/start'](u, {})['run']
    eq((r['left'], r['target'], r['finished']), (LP.RUN_SECS, LP.RUN_TARGET, False))
    raises('not_finished', lambda: P['/loop/run/claim'](u, {}))
    strike(u)
    adv(LP.RUN_SECS)
    st = G['/loop/run'](u, q())['run']
    eq((st['finished'], st['left']), (True, 0), 'the clock is the finish')
    xp0 = u['xp']
    c = P['/loop/run/claim'](u, {'run_id': r['id']})
    eq(u['xp'] - xp0, c['got']['xp'])
    c2 = P['/loop/run/claim'](u, {'run_id': r['id']})
    eq((c2['replayed'], u['xp'] - xp0), (True, c['got']['xp']), 'claimed once')
    # three veins also finish it, before the clock
    r = P['/loop/run/start'](u, {})['run']
    for _ in range(LP.RUN_TARGET):
        clear_vein(u)
    st = G['/loop/run'](u, q())['run']
    eq((st['finished'], st['veins']), (True, LP.RUN_TARGET))
    assert st['left'] > 0
    assert P['/loop/run/claim'](u, {})['got']['xp'] >= LP.RUN_XP * LP.RUN_TARGET


def t_a32_duration_hints_flag_estimates():
    S.DB.pop('loop_durations', None)
    h = G['/loop/hints'](duelist(), q())['hints']['run']
    eq((h['estimate'], h['samples']), (True, 0))
    assert 'estimate' in h['text']
    for s in (240, 300, 200):
        LP.record_duration('run', s)
    h = LP.hint('run')
    eq((h['estimate'], h['secs'], h['samples']), (False, 240, 3))
    assert 'from 3 recent' in h['text']


def t_a33_visit_recap_counts_each_strike_once():
    u = duelist()
    strike(u, aid='v-1')
    st = S.h_mine_start(u, {'tier': 1})
    adv(0.6)
    body = {'id': st['id'], 'tap_ms': 400, 'action_id': 'v-2'}
    P['/mine/strike'](u, dict(body))
    P['/mine/strike'](u, dict(body))                     # retried after a dropped line
    clear_vein(u)
    v = G['/mine/visit'](u, q())['visit']
    n = v['strikes']
    eq(v['veins'], 1)
    adv(120)                                           # the phone slept, then resumed: same visit
    strike(u)
    v2 = G['/mine/visit'](u, q())['visit']
    eq((v2['id'], v2['strikes']), (v['id'], n + 1), 'resume continues the visit')
    r = P['/mine/visit/end'](u, {'visit_id': v['id']})['recap']
    eq((r['strikes'], r['veins']), (n + 1, 1))
    assert r['ore'].get('coal', 0) > 0 and r['secs'] > 0
    r2 = P['/mine/visit/end'](u, {'visit_id': v['id']})
    eq((r2['recap'], r2['replayed']), (r, True), 'ending twice shows the same recap')
    eq(G['/mine/visit'](u, q())['visit'], None)


def t_a34_awards_itemized():
    u = duelist()
    adv(1)
    t0 = S.now()
    adv(1)
    S.move('mint', S.U(u['uid']), 7, 'node reward', 'ep1')
    S.move('mint', S.U(u['uid']), 5, 'vein_cleared', 'Coal Seam')
    a = G['/loop/awards'](u, q(since=t0))['awards']
    eq([(x['kind'], x['amount']) for x in a], [('checkin', 7), ('mining', 5)], 'two entries, received together')


def t_a35_vein_progress_from_server():
    u = duelist()
    r = strike(u)
    vs = r['vein_state']
    eq(vs['hp_left'], r['vein_hp'])
    other_phone = G['/mine/vein'](u, q(tier=1))
    eq((other_phone['hp_left'], other_phone['pct']), (vs['hp_left'], vs['pct']), 'every phone sees the same clearance')
    eq(other_phone['next_milestone'], LP.next_milestone(other_phone['clears']))


def t_a36_countdown_from_server_time():
    u = duelist()
    t = LP.checkin_times(u)
    eq(t['next_payout_at'] % S.EPOCH_SECONDS, 0)
    assert t['next_payout_at'] > t['server_now']
    eq(t['server_now'], round(S.now(), 3), 'server clock, not the phone')


def t_a37_pinned_goal_and_new_choice():
    u = duelist()
    g = G['/goal'](u, q())
    eq(g['pinned'], None)
    assert len(g['choices']) >= 3
    raises('no_goal', lambda: P['/goal/pin'](u, {'id': 'nope'}))
    g = P['/goal/pin'](u, {'id': 'smith'})
    eq((g['pinned']['id'], g['pinned']['done']), ('smith', False))
    assert 'choices' not in g
    S.bump(u, 'smith')
    g = G['/goal'](u, q())
    eq(g['pinned']['done'], True)
    assert g['choices'] and all(c['id'] != 'smith' for c in g['choices']), 'finishing offers a new choice'


def t_a38_next_goal_suggested_and_dismissed():
    u = duelist()
    for _ in range(LP.REPEAT_N):
        P['/loop/where'](u, {'place': 'mine'})
        adv(1900)
    sg = G['/goal'](u, q())['suggest']
    eq((sg['from'], sg['place']), ('mine', 'fault'))
    P['/goal/suggest/dismiss'](u, {})
    eq(G['/goal'](u, q())['suggest'], None)
    eq(LP.resume_of(u)['place'], 'mine', 'dismissing leaves the current activity')


def t_a39_resume_shortcut():
    u = duelist()
    eq(G['/loop/resume'](u, q())['place'], 'town')
    P['/loop/where'](u, {'place': 'fishing'})
    eq(G['/loop/resume'](u, q())['place'], 'fishing')
    P['/loop/where'](u, {'place': 'expedition'})
    eq(G['/loop/resume'](u, q())['place'], 'town', 'an ended expedition goes to town')
    P['/loop/where'](u, {'place': 'arena'})
    adv(LP.RESUME_FOR + 1)
    eq(G['/loop/resume'](u, q())['place'], 'town', 'expired goes to town')
    P['/loop/where'](u, {'place': 'nowhere'})
    eq(G['/loop/resume'](u, q())['place'], 'town')


def t_a40_timing_kept_per_device():
    u = duelist()
    S.DB.pop('loop_timing', None)
    for ms in (600000, 420000, 900000):
        P['/loop/timing'](u, {'kind': 'earn100', 'ms': ms, 'queue_ms': 30000, 'device': 'SM-S711B'})
    P['/loop/timing'](u, {'kind': 'qualify100', 'ms': 1800000, 'device': 'SM-S711B'})
    raises('bad_kind', lambda: P['/loop/timing'](u, {'kind': 'x', 'ms': 5000}))
    t = G['/loop/timing'](u, q())['timing']
    eq(t['earn100']['SM-S711B'], {'n': 3, 'median_s': 600.0, 'low_s': 420.0, 'high_s': 900.0})
    eq(t['qualify100']['SM-S711B']['n'], 1, 'earn and qualify kept apart')



# ------------------------------------------------------------------ A46-A50
SO = importlib.import_module('social')


def befriend(a, b):
    S.DB['friends'].append({'a': a['uid'], 'b': b['uid']})


def t_a46_friends_in_arena_respect_visibility_and_staleness():
    clear_queues()
    a, b, c = duelist(), duelist(), duelist()
    befriend(a, b)
    b['last_seen'] = S.now()
    P['/pvp/queue'](b, {'game': 'sniper', 'stake': 10})
    f = G['/arena/friends'](a, q())['friends']
    eq([(x['username'], x['state'], x['stake']) for x in f], [(b['username'], 'queued', 10)])
    fl = {x['username']: x for x in G['/friends'](a, q())['friends']}
    assert 'queued' in fl[b['username']]['arena']
    eq(G['/arena/friends'](c, q())['friends'], [], 'only friends see it')
    P['/arena/presence'](b, {'hidden': True})
    eq(G['/arena/friends'](a, q())['friends'], [], 'hidden means hidden')
    P['/arena/presence'](b, {'hidden': False})
    adv(SO.FRESH + 1)
    b['activity'] = {'what': 'town', 't': S.now() - SO.FRESH - 1}
    eq(G['/arena/friends'](a, q())['friends'], [], 'a stale session shows nothing')
    clear_queues()


def t_a47_rivalry_published_to_town():
    clear_queues()
    a, b = duelist(), duelist()
    when = int(S.now()) + 3600
    raises('not_rivals', lambda: P['/arena/rivalry'](a, {'name': b['username'], 'game': 'quickdraw', 't': when}))
    for i in range(SO.RIVAL_MIN):
        m = challenge_matched(a, b, 0)
        play(m, 50, 20)
    r = P['/arena/rivalry'](a, {'name': b['username'], 'game': 'quickdraw', 't': when})['rivalry']
    eq((r['t'], r['game']), (when, 'quickdraw'))
    c = duelist()
    n = [x for x in G['/town/notices'](c, q())['notices'] if x['kind'] == 'rivalry']
    eq((len(n), n[0]['title'], n[0]['t']), (1, '%s vs %s' % (a['username'], b['username']), when), 'everyone in town sees it, in server time')
    assert '%s 3 - 0' % a['username'] in n[0]['record']
    raises('bad_time', lambda: P['/arena/rivalry'](a, {'name': b['username'], 'game': 'quickdraw', 't': int(S.now()) + 60}))


def t_a48_spectators_cannot_act_or_get_paid():
    clear_queues()
    a, b, v = duelist(), duelist(), duelist()
    m = challenge_matched(a, b, 25)
    live = G['/arena/watch'](v, q())['live']
    assert any(x['id'] == m['id'] for x in live)
    out = P['/arena/watch/join'](v, {'id': m['id']})
    eq(out['viewers'], 1)
    raises('playing', lambda: P['/arena/watch/join'](a, {'id': m['id']}))
    bal = v['balance']
    raises('spectator', lambda: P['/pvp/play'](v, {'match_id': m['id']}))
    raises('spectator', lambda: P['/pvp/submit'](v, {'match_id': m['id'], 'score': 99}))
    raises('spectator', lambda: P['/pvp/forfeit'](v, {'match_id': m['id']}))
    play(m, 50, 20)
    eq(v['balance'], bal, 'a viewer is never paid')
    eq(sorted(m['players']), sorted([a['uid'], b['uid']]))


def t_a49_diary_private_and_kept():
    a, b = duelist(), duelist()
    e = P['/diary'](a, {'text': '  Cleared my first iron vein   today ', 'mood': 'great'})['entry']
    eq(e['text'], 'Cleared my first iron vein today')
    raises('empty', lambda: P['/diary'](a, {'text': '   '}))
    eq(G['/diary'](b, q())['entries'], [], 'another account sees nothing')
    raises('bad_selection', lambda: P['/diary/feedback/preview'](b, {'ids': [e['id']]}))
    got = G['/diary'](a, q())['entries']
    eq([x['id'] for x in got], [e['id']], 'kept')
    assert 'diary' not in S.profile_view(a) and 'diary' not in str(G['/player'](b, q(name=a['username'])))


def t_a50_selected_feedback_only():
    a = duelist()
    e1 = P['/diary'](a, {'text': 'The lake is relaxing'})['entry']
    e2 = P['/diary'](a, {'text': 'Private: I lost three duels in a row'})['entry']
    pv = P['/diary/feedback/preview'](a, {'ids': [e1['id']]})
    eq([c['text'] for c in pv['copy']], ['The lake is relaxing'])
    raises('copy_changed', lambda: P['/diary/feedback'](a, {'ids': [e1['id'], e2['id']], 'copy_hash': pv['copy_hash']}))
    out = P['/diary/feedback'](a, {'ids': [e1['id']], 'copy_hash': pv['copy_hash']})
    eq(out['shared'], 1)
    again = P['/diary/feedback'](a, {'ids': [e1['id']], 'copy_hash': pv['copy_hash']})
    eq(again.get('already'), True, 'confirmed once')
    sent = [f for f in S.DB['feedback'] if f['uid'] == a['uid']]
    eq((len(sent), sent[0]['copy'][0]['text']), (1, 'The lake is relaxing'))
    assert 'three duels' not in json.dumps(S.DB['feedback']), 'the other entry stays private'



# ------------------------------------------------------------------ B22-B26, B28-B30
CP = importlib.import_module('competition')


def queue_match(a, b, game='strikeoff', stake=10):
    P['/pvp/queue'](a, {'game': game, 'stake': stake})
    out = P['/pvp/queue'](b, {'game': game, 'stake': stake})
    eq(out['status'], 'matched')
    return S.DB['matches'][out['match']['id']]


def t_b22_ranked_season_rating_and_kit():
    clear_queues()
    a, b = duelist(), duelist()
    look = json.dumps({k: a.get(k) for k in ('appearance', 'wardrobe', 'equipped', 'cosmetics')}, sort_keys=True, default=str)
    m = queue_match(a, b)
    eq((m['ranked'], m['kit']), (True, 'standard'))
    play(m, 60, 20)
    S.settle_match(m)                                   # retried: rated once
    ra, rb = CP.rating(a['uid'], 'strikeoff'), CP.rating(b['uid'], 'strikeoff')
    eq((ra, rb), (1012, 988))
    eq(json.dumps({k: a.get(k) for k in ('appearance', 'wardrobe', 'equipped', 'cosmetics')}, sort_keys=True, default=str), look, 'cosmetics survive')
    os.environ['FIFTYFIVEXTWO_FAKE_SEASON'] = '2099-02'
    try:
        eq(G['/season'](a, q())['games']['strikeoff'], {'rating': 1000, 'division': 'Bronze'}, 'a new season starts fresh')
    finally:
        del os.environ['FIFTYFIVEXTWO_FAKE_SEASON']
    m2 = challenge_matched(a, b, 10, 'strikeoff')
    play(m2, 60, 20)
    eq(CP.rating(a['uid'], 'strikeoff'), 1012, 'friend challenges are not ranked')


def t_b23_divisions_widen_when_quiet():
    clear_queues()
    a, b = duelist(), duelist()
    CP._ratings().setdefault(a['uid'], {})['sniper'] = 1500          # Diamond
    P['/pvp/queue'](a, {'game': 'sniper', 'stake': 10})
    eq(AR.ticket(a['uid']) is not None, True)
    eq(CP.ticket_band(a['uid'])['band_text'], 'Searching Diamond')
    out = P['/pvp/queue'](b, {'game': 'sniper', 'stake': 10})      # Bronze: too far apart
    eq(out['status'], 'waiting')
    P['/pvp/cancel'](b, {})
    adv(CP.WIDEN_1 + 1)
    eq(CP.ticket_band(a['uid'])['widened'], 1)
    eq(P['/pvp/queue'](b, {'game': 'sniper', 'stake': 10})['status'], 'waiting', 'one division wider is still not Bronze')
    P['/pvp/cancel'](b, {})
    adv(CP.WIDEN_ALL)
    al = G['/arena/alerts'](a, q())['ticket']
    eq(al['band_text'], 'Search widened to everyone', 'the ticket says when the search widened')
    eq(P['/pvp/queue'](b, {'game': 'sniper', 'stake': 10})['status'], 'matched', 'low-population fallback')


def four():
    return [duelist() for _ in range(4)]


def team_up(mode, ps, game='sniper'):
    t = P['/team/create'](ps[0], {'mode': mode, 'game': game})['team']
    P['/team/join'](ps[1], {'id': t['id'], 'side': 'a'})
    P['/team/join'](ps[2], {'id': t['id'], 'side': 'b'})
    P['/team/join'](ps[3], {'id': t['id'], 'side': 'b'})
    for p in ps[:3]:
        P['/team/ready'](p, {'id': t['id']})
    eq(G['/team'](ps[0], q(id=t['id']))['team']['legs'], [], 'nothing opens until all four are ready')
    P['/team/ready'](ps[3], {'id': t['id']})
    return CP._teams()[t['id']]


def t_b24_doubles_synchronized_and_disconnects():
    clear_queues()
    ps = four()
    tm = team_up('doubles', ps)
    legs = [S.DB['matches'][x] for x in tm['legs']]
    eq([m['game'] for m in legs], list(CP.DOUBLES_GAMES), 'lead and anchor play different games')
    eq(legs[0]['created'], legs[1]['created'], 'synchronized start')
    play(legs[0], 50, 40)                               # a wins leg 1 narrowly
    play(legs[1], 10, 90)                               # b wins leg 2 big
    S.pvp_housekeeping()
    r = tm['result']
    eq((r['winner'], r['why']), ('b', 'legs level, decided on margin'))
    # a disconnect: one player never plays; their leg scores 0 and says so
    ps2 = four()
    tm2 = team_up('doubles', ps2)
    l2 = [S.DB['matches'][x] for x in tm2['legs']]
    l2[0]['subs'][ps2[0]['uid']] = {'score': 70}
    l2[1]['subs'][ps2[1]['uid']] = {'score': 70}
    l2[1]['subs'][ps2[3]['uid']] = {'score': 20}
    adv(S.MATCH_TTL + 1)
    S.pvp_housekeeping()
    eq(tm2['result']['winner'], 'a')
    assert any('did not play' in n for n in tm2['result']['notes'])
    # nobody from one team: the other wins
    ps3 = four()
    tm3 = team_up('doubles', ps3)
    for mid in tm3['legs']:
        m = S.DB['matches'][mid]
        m['subs'][m['players'][1]] = {'score': 5}
    adv(S.MATCH_TTL + 1)
    S.pvp_housekeeping()
    eq((tm3['result']['winner'], tm3['result']['why']), ('b', 'the other team did not play'))


def t_b25_relay_losing_leg_still_counts():
    clear_queues()
    ps = four()
    tm = team_up('relay', ps, 'sniper')
    eq(len(tm['legs']), 1, 'leg 2 waits for leg 1')
    play(S.DB['matches'][tm['legs'][0]], 40, 45)        # team a loses leg 1
    S.pvp_housekeeping()
    eq(len(tm['legs']), 2)
    play(S.DB['matches'][tm['legs'][1]], 90, 30)        # and wins leg 2 big
    S.pvp_housekeeping()
    eq((tm['result']['winner'], tm['result']['totals']), ('a', {'a': 130.0, 'b': 75.0}))


def crew_with(owner, members):
    cid = S.next_id('cr')
    S.DB['crews'][cid] = {'id': cid, 'name': 'Test Crew', 'tag': 'TST', 'owner': owner['uid'],
                          'members': [owner['uid']] + [m['uid'] for m in members], 'created': S.now()}
    for x in [owner] + members:
        x['crew'] = cid
    return cid


def t_b26_crew_cup_byes_no_shows_final():
    clear_queues()
    o, p2, p3, out = duelist(), duelist(), duelist(), duelist()
    crew_with(o, [p2, p3])
    raises('not_officer', lambda: P['/cup/create'](p2, {'game': 'sniper'}))
    c = P['/cup/create'](o, {'name': 'Spring Cup', 'game': 'sniper', 'preset': 'sudden', 'size': 4, 'open': False})['cup']
    assert 'Crew members only' in c['terms'] and c['entry'] == 'free'
    raises('crew_only', lambda: P['/cup/join'](out, {'id': c['id']}))
    P['/cup/join'](p2, {'id': c['id']})
    P['/cup/join'](p3, {'id': c['id']})
    c = P['/cup/start'](o, {'id': c['id']})['cup']
    r1 = c['rounds'][0]
    eq([(x['a'], x['b'], x['state']) for x in r1], [(o['username'], 'BYE', 'bye'), (p2['username'], p3['username'], 'active')])
    cup = CP._cups()[c['id']]
    m = S.DB['matches'][cup['rounds'][0][1]['match']]
    m['subs'][p3['uid']] = {'score': 30}                # p2 never plays
    adv(S.MATCH_TTL + 1)
    S.pvp_housekeeping()
    eq((cup['rounds'][0][1]['winner'], cup['rounds'][0][1]['note']), (p3['uid'], 'no-show'))
    fin = S.DB['matches'][cup['final']]
    eq(sorted(fin['players']), sorted([o['uid'], p3['uid']]))
    adv(S.MATCH_TTL + 1)                               # neither plays the final
    S.pvp_housekeeping()
    eq((cup['state'], cup['champion']), ('done', o['uid']), 'higher seed goes through')
    texts = [x['text'] for x in G['/champ/feed'](out, q(id=fin['id']))['snapshots']]
    assert texts[0].startswith('Spring Cup final'), texts


def t_b28_feed_ordered_and_catch_up():
    clear_queues()
    a, b, v = duelist(), duelist(), duelist()
    m = queue_match(a, b, 'sniper', 10)
    CP.feed(m, '%s started' % a['username'], 'started')
    CP.feed(m, '%s finished' % a['username'], 'finished')
    late = G['/champ/feed'](v, q(id=m['id']))['snapshots']
    eq([x['seq'] for x in late], [1, 2, 3], 'a late viewer gets every snapshot so far')
    assert all('score' not in x and '60' not in x['text'] for x in late), 'no score before the end'
    play(m, 60, 20)
    more = G['/champ/feed'](v, q(id=m['id'], after=3))['snapshots']
    eq(len(more), 1)
    assert '60' in more[0]['text'] and more[0]['kind'] == 'result'
    eq(m['subs'][a['uid']]['score'], 60, 'watching changed nothing')


def t_b29_flower_tables_seats_and_receipts():
    a, b = duelist(), duelist()
    t = P['/flowers/table/sit'](a, {'table': 't1', 'seat': 2})
    eq(t['mine'], {'table': 't1', 'seat': 2})
    raises('seat_taken', lambda: P['/flowers/table/sit'](b, {'table': 't1', 'seat': 2}))
    seats = next(x for x in G['/flowers/tables'](b, q())['tables'] if x['id'] == 't1')['seats']
    eq(seats[2], a['username'])
    S.DB.setdefault('wallet_rules_ack', {})
    a.setdefault('wallet', {})['rules_ack'] = 99
    try:
        r = bets_hc(a, 'hot', 0.9)
    except NameError:
        r = P['/luck/hotcold'](a, {'bet': 10, 'pick': 'hot'})
    rec = r.get('receipt') or {}
    eq((r.get('table'), rec.get('table')), ('The Rose Table', 'The Rose Table'))
    P['/flowers/table/leave'](a, {})
    seats = next(x for x in G['/flowers/tables'](b, q())['tables'] if x['id'] == 't1')['seats']
    eq(seats[2], '', 'leaving frees the seat')
    eq(S.DB['receipts'][rec['id']]['table'], 'The Rose Table', 'the settled receipt is kept')
    P['/flowers/table/sit'](b, {'table': 't1', 'seat': 2})


def t_b30_free_league_no_debit_and_titles():
    clear_queues()
    S.DB.pop('leagues', None)
    a, b = duelist(), duelist()
    bal = (a['balance'], b['balance'])
    m = challenge_matched(a, b, 0, 'quickdraw')
    play(m, 50, 20)
    m = challenge_matched(a, b, 0, 'quickdraw')
    play(m, 30, 30)
    eq((a['balance'], b['balance']), bal, 'no stake debit')
    m = challenge_matched(a, b, 10, 'quickdraw')
    play(m, 10, 90)                                    # staked: not in the league
    st = G['/league'](a, q())
    eq((st['me']['pts'], st['me']['w'], st['me']['d']), (4, 1, 1))
    eq(st['top'][0]['username'], a['username'])
    os.environ['FIFTYFIVEXTWO_FAKE_SEASON'] = '2099-03'
    try:
        G['/league'](a, q())
        assert any(t.startswith('League Champion') for t in S.earned_titles(a)), 'a cosmetic title'
        assert any(t.startswith('League Runner-up') for t in S.earned_titles(b))
    finally:
        del os.environ['FIFTYFIVEXTWO_FAKE_SEASON']



# ------------------------------------------------------------------ D06, D08
DE = importlib.import_module('deeds')


class FakeLive:
    def __init__(self, world, area):
        self.world, self.area, self.busy, self.alive = world, area, '', True


def put(u, world=1, area='square'):
    S.LIVE[u['uid']] = FakeLive(world, area)


def veteran():
    u = duelist()
    u['xp'] = 10 ** 6
    return u


def newbie():
    u = duelist()
    u['xp'] = 0
    return u


def t_d06_escort_raises_visibility():
    S.DB['deeds'] = []
    g, n1, n2 = veteran(), newbie(), newbie()
    assert DE.newcomer(n1) and not DE.newcomer(g)
    raises('not_together', lambda: P['/deeds/escort'](n1, {'name': g['username']}))
    put(g); put(n1, 1, 'mine')
    raises('not_together', lambda: P['/deeds/escort'](n1, {'name': g['username']}))
    put(n1); put(n2)
    eq(P['/deeds/escort'](n1, {'name': g['username']})['reputation']['escort'], 1)
    eq(P['/deeds/escort'](n2, {'name': g['username']})['reputation']['escort'], 2)
    raises('not_newcomer', lambda: P['/deeds/escort'](g, {'name': n1['username']}))
    r = G['/npc/recommend'](n1, q(need='guide'))
    eq(r['top'][0]['username'], g['username'])
    assert g['username'] in r['line'] and 'guided 2' in r['line'], r['line']
    adv(DE.WINDOW + 10)
    eq(G['/npc/recommend'](n1, q(need='guide'))['top'], [], 'old deeds fade after 30 days')
    for x in (g, n1, n2):
        S.LIVE.pop(x['uid'], None)


def t_d06_repeats_and_self_serving_do_not_dominate():
    S.DB['deeds'] = []
    farmer, honest, n = veteran(), veteran(), newbie()
    others = [newbie() for _ in range(3)]
    put(farmer); put(honest); put(n)
    for _ in range(6):
        P['/deeds/escort'](n, {'name': farmer['username']})          # same newcomer again and again
    for o in others:
        put(o)
        P['/deeds/escort'](o, {'name': honest['username']})
    eq(DE.reputation(farmer['uid'])['escort'], 1, 'repeats count once')
    eq(G['/npc/recommend'](n, q(need='guide'))['top'][0]['username'], honest['username'])
    alt = newbie()
    alt['ip_hist'] = dict(farmer['ip_hist'])                          # a linked account
    put(alt)
    raises('not_counted', lambda: P['/deeds/escort'](alt, {'name': farmer['username']}))
    raises('player_not_found', lambda: P['/deeds/escort'](n, {'name': n['username']}))
    clear_queues()
    m = challenge_matched(honest, alt, 0)                             # teaching: a free duel with a newcomer
    play(m, 30, 20)
    eq(DE.reputation(honest['uid'])['teach'], 1)
    m = challenge_matched(honest, alt, 0)
    play(m, 30, 20)
    eq(DE.reputation(honest['uid'])['teach'], 1, 'same pupil counts once')
    for x in [farmer, honest, n, alt] + others:
        S.LIVE.pop(x['uid'], None)


def t_d08_conflicts_refused_and_stake_zero_only():
    clear_queues()
    a, b = duelist(), duelist()
    raises('tile_conflict', lambda: DE.check_tiles(['close', 'nodraw']))
    raises('tile_conflict', lambda: DE.check_tiles(['underdog', 'even']))
    raises('bad_tile', lambda: DE.check_tiles(['lucky']))
    raises('rules_free_play', lambda: P['/pvp/challenge'](a, {'username': b['username'], 'game': 'quickdraw', 'stake': 10, 'tile': 'close'}))
    r = P['/pvp/challenge'](a, {'username': b['username'], 'game': 'quickdraw', 'stake': 0, 'tile': 'close'})
    i = inv_for(b)[0]
    raises('tile_conflict', lambda: P['/pvp/respond'](b, {'invite_id': r['invite_id'], 'accept': True, 'terms_hash': i['terms_hash'], 'tile': 'nodraw'}))
    assert inv_for(b), 'a refused tile leaves the invite open'
    clear_queues()


def t_d08_tiles_locked_and_applied():
    clear_queues()
    a, b = duelist(), duelist()
    r = P['/pvp/challenge'](a, {'username': b['username'], 'game': 'quickdraw', 'stake': 0, 'tile': 'close'})
    i = inv_for(b)[0]
    out = P['/pvp/respond'](b, {'invite_id': r['invite_id'], 'accept': True, 'terms_hash': i['terms_hash'], 'tile': 'underdog'})
    eq(sorted(out['rules']), ['close', 'underdog'])
    m = S.DB['matches'][out['match']['id']]
    assert m['rules_locked']
    a.setdefault('elo', {})['quickdraw'] = 1400
    b.setdefault('elo', {})['quickdraw'] = 1200
    m['subs'][a['uid']] = {'score': 50, 'at': 1}
    m['subs'][b['uid']] = {'score': 46, 'at': 2}          # 46 * 1.1 = 50.6, within 5% of 50: a draw
    S.settle_match(m)
    eq(m['subs'][a['uid']]['raw'], 50)
    eq(m['subs'][a['uid']]['score'], m['subs'][b['uid']]['score'], 'close call after underdog boost')
    eq((m['result']['winner'], m['result']['reason']), (None, 'draw'), 'a draw')
    clear_queues()


def t_d08_worked_example_and_saved_combos():
    u = duelist()
    ex = G['/rules/example'](u, q(tiles='nodraw,underdog'))
    eq(len(ex['lines']), 2)
    assert 'Ana wins' in ex['lines'][1], ex['lines']                 # dead heat: Ana finished first
    for k in DE.TILES:
        assert G['/rules/example'](u, q(tiles=k))['lines']
    raises('tile_conflict', lambda: P['/rules/save'](u, {'name': 'bad', 'tiles': ['close', 'nodraw']}))
    for i in range(5):
        P['/rules/save'](u, {'name': 'set %d' % i, 'tiles': ['even']})
    raises('too_many', lambda: P['/rules/save'](u, {'name': 'six', 'tiles': ['even']}))
    eq(len(P['/rules/save'](u, {'name': 'set 1', 'tiles': ['close', 'underdog']})['saved']), 5, 'same name replaces')
    eq(len(P['/rules/delete'](u, {'name': 'set 0'})['saved']), 4)
    eq(len(G['/rules'](u, q())['saved']), 4)


for name, fn in list(globals().items()):
    if name.startswith('t_') and callable(fn):
        check(name[2:], fn)

for r in RESULTS:
    print(r[0], r[1], r[2] if r[0] == 'FAIL' else '')
fails = sum(1 for r in RESULTS if r[0] == 'FAIL')
print('%d passed, %d failed' % (len(RESULTS) - fails, fails))
sys.exit(1 if fails else 0)
