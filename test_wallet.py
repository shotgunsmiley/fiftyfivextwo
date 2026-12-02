"""fiftyfiveXtwo 1.7 wallet, migrations and test-server mode (master prompt phases 1-2).
Run:  python3 test_wallet.py
"""
import os, sys, tempfile, importlib, time, json, copy

for k in list(os.environ):
    if k.startswith('FIFTYFIVEXTWO_'):
        del os.environ[k]
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ['FIFTYFIVEXTWO_DATA_FILE'] = tempfile.mktemp(suffix='.json')
os.environ['FIFTYFIVEXTWO_TEST_SERVER'] = '1'
os.environ['FIFTYFIVEXTWO_BOTS'] = '0'
os.environ.pop('DATABASE_URL', None)
sys.path.insert(0, HERE)
S = importlib.import_module('server')
MG = importlib.import_module('migrations')
WL = importlib.import_module('wallet')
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


def fresh_user(fresh=100):
    N[0] += 1
    S.REQ.ip = '10.9.%d.%d' % (N[0] // 200, N[0] % 200 + 1)
    u = S.new_user('wl%03d' % N[0], 'secret123')
    S.DB['users'][u['uid']] = u
    S.DB['names'][u['username']] = u['uid']
    S.user_fix(u)
    if fresh:
        S.move('mint', S.U(u['uid']), fresh, 'test')
    return u


def q(**kw):
    return {k: [str(v)] for k, v in kw.items()}


def books():
    users = sum(u['balance'] for u in S.DB['users'].values())
    return users + sum(S.DB['accounts'].values()) == 0


def force(u, *rolls):
    """Make the next provably-fair floats come out as given (deterministic draws)."""
    seq = list(rolls)
    orig = S.fair_floats

    def ff(uu, n=1):
        if uu is u and seq:
            vals = seq[:n]
            del seq[:n]
            return vals, 0
        return orig(uu, n)
    S.fair_floats = ff
    return lambda: setattr(S, 'fair_floats', orig)


def bets_hc(u, pick, roll, **extra):
    undo = force(u, roll)
    try:
        b = {'bet': 10, 'pick': pick}
        b.update(extra)
        return P['/luck/hotcold'](u, b)
    finally:
        undo()


# ---------------------------------------------------------------- migrations (phase 1)
def t_migration_rehearsal():
    old = {'users': {'a': {'uid': 'a', 'username': 'a', 'balance': 70}, 'b': {'uid': 'b', 'username': 'b', 'balance': 30}},
           'accounts': {'mint': -100, 'burn': 0}}
    db = copy.deepcopy(old)
    ran = MG.run(db)
    eq(len(ran), len(MG.MIGRATIONS), 'each migration ran once')
    eq(db['schema'], MG.LATEST)
    eq(db['users']['a']['wallet']['eligible'], 0, 'legacy balance is fresh')
    eq(db['users']['a']['balance'], 70, 'balance kept')
    eq(ran[0]['report']['emblems_marked_fresh'], 100)
    again = MG.run(db)
    eq(again, [], 'second run does nothing')
    eq(len(db['migrations']), len(MG.MIGRATIONS))


def t_live_db_migrated():
    eq(S.DB['schema'], MG.LATEST)
    u = fresh_user()
    eq(u['wallet']['eligible'], 0)
    eq(u['wallet']['provenance'], 'new_account')


# ---------------------------------------------------------------- A01 two balances
def t_a01_mining_only_fresh():
    u = fresh_user(0)
    S.move('mint', S.U(u['uid']), 7, 'node reward')
    S.move('mint', S.U(u['uid']), 3, 'vein_cleared')
    w = G['/stakes'](u, q())['wallet']
    eq((w['fresh'], w['eligible']), (10, 0))
    eq(w['earned'], {'checkin': 7, 'mining': 3}, 'A19 categories')


# ---------------------------------------------------------------- A43 ten-Emblem lesson on a real round
def t_a43_win_loss():
    u = fresh_user()
    r = bets_hc(u, 'hot', 0.01)          # red: hot wins
    eq(r['win'], True)
    w = r['wallet']
    eq(w['fresh'], 90, 'fresh after win')
    eq(w['eligible'], r['payout'], 'gross becomes eligible')
    eq(r['receipt']['net'], r['payout'] - 10, 'A11 net')
    eq(r['receipt']['fresh_consumed'], 10)
    v = fresh_user()
    r = bets_hc(v, 'hot', 0.5)           # blue: cold, hot loses
    eq((r['wallet']['fresh'], r['wallet']['eligible']), (90, 0), 'loss')
    v2 = fresh_user()
    r = bets_hc(v2, 'cold', 0.99)        # black: house
    eq(r['receipt']['result'], 'loss')
    assert books()


def t_a14_push_returns_buckets():
    u = fresh_user()
    # matching hands: 5 flowers each, same colours -> same rank -> push
    undo = force(u, *([0.0, 0.2, 0.4, 0.6, 0.8] * 2))
    try:
        r = P['/luck/fpoker'](u, {'bet': 10})
    finally:
        undo()
    eq(r['result'], 'push')
    eq((r['wallet']['fresh'], r['wallet']['eligible']), (100, 0), 'draw makes no eligible')
    eq(r['receipt']['eligible_gained'], 0)


def t_a05_a06_funding():
    u = fresh_user()
    r = bets_hc(u, 'hot', 0.01)           # win: 90 fresh, ~20 eligible
    e = r['wallet']['eligible']
    S.move(S.U(u['uid']), 'burn', 85, 'test spend')   # fresh-first spend: 5 fresh left, eligible intact
    w = G['/stakes'](u, q())['wallet']
    eq((w['fresh'], w['eligible']), (5, e), 'spends use fresh first')
    raises('choose_funds', lambda: bets_hc(u, 'hot', 0.01))
    raises('confirm_eligible', lambda: bets_hc(u, 'hot', 0.01, fund='mixed'))
    raises('confirm_eligible', lambda: bets_hc(u, 'hot', 0.01, fund='mixed', confirm_eligible=4))
    w = G['/stakes'](u, q())['wallet']
    eq((w['fresh'], w['eligible']), (5, e), 'refused stake leaves both buckets')
    r = bets_hc(u, 'hot', 0.5, fund='mixed', confirm_eligible=5)      # loses: 5 fresh + 5 eligible consumed
    eq(r['receipt']['from_fresh'], 5)
    eq(r['receipt']['from_eligible'], 5)
    eq((r['wallet']['fresh'], r['wallet']['eligible']), (0, e - 5), 'A13 mixed loss reconciles')


def t_a13_mixed_win():
    u = fresh_user()
    bets_hc(u, 'hot', 0.01)
    S.move(S.U(u['uid']), 'burn', 85, 'test spend')
    e = G['/stakes'](u, q())['wallet']['eligible']
    r = bets_hc(u, 'hot', 0.01, fund='mixed', confirm_eligible=5)
    eq(r['receipt']['eligible_after'], e - 5 + r['payout'])
    eq(r['receipt']['fresh_after'], 0)
    assert books()


def t_a03_quote_matches_settlement():
    u = fresh_user()
    qt = G['/stakes/quote'](u, q(game='hotcold', stake=10))
    r = bets_hc(u, 'hot', 0.01)
    eq((r['wallet']['fresh'], r['wallet']['eligible']), (qt['branches']['win']['fresh'], qt['branches']['win']['eligible']), 'win branch')
    v = fresh_user()
    qt = G['/stakes/quote'](v, q(game='hotcold', stake=10))
    r = bets_hc(v, 'hot', 0.5)
    eq((r['wallet']['fresh'], r['wallet']['eligible']), (qt['branches']['loss']['fresh'], qt['branches']['loss']['eligible']), 'loss branch')
    eq(qt['max_loss'], 10, 'A04')


def t_a08_duel_quote():
    u = fresh_user()
    qt = G['/stakes/quote'](u, q(game='duel', stake=10))
    eq((qt['pot'], qt['burn'], qt['winner_gross']), (20, 1, 19), 'two tens preview nineteen gross')
    eq(qt['branches']['win']['net'], 9, '+9 net')
    eq((qt['branches']['draw']['fresh'], qt['branches']['draw']['eligible']), (100, 0))


def t_a17_estimate():
    eq(WL.rounds_estimate(100, 10)['rounds'], 10)
    e = WL.rounds_estimate(25, 10)
    eq((e['rounds'], e['full'], e['remainder']), (3, 2, 5))
    eq(WL.rounds_estimate(0, 10)['rounds'], 0)
    eq(WL.rounds_estimate(50, 0)['rounds'], None, 'zero stake handled')


def t_e10_retry_same_result():
    u = fresh_user()
    r1 = bets_hc(u, 'hot', 0.01, action_id='abc-1')
    r2 = bets_hc(u, 'hot', 0.5, action_id='abc-1')        # a retry: different roll would lose, but it is the same action
    eq(r2['replayed'], True)
    eq(r2['receipt']['id'], r1['receipt']['id'], 'same receipt')
    eq(r2['wallet']['eligible'], r1['wallet']['eligible'], 'no second settlement')
    eq(len(u['receipt_ids']), 1)


def t_expect_ver():
    u = fresh_user()
    ver = G['/stakes'](u, q())['wallet']['ver']
    bets_hc(u, 'hot', 0.01, expect_ver=ver)
    raises('stale_wallet', lambda: bets_hc(u, 'hot', 0.01, expect_ver=ver))


def t_a12_a18_receipts():
    u = fresh_user()
    bets_hc(u, 'hot', 0.01)
    bets_hc(u, 'hot', 0.5)
    undo = force(u, *([0.0] * 5 + [0.1, 0.3, 0.5, 0.7, 0.9]))
    try:
        P['/luck/fpoker'](u, {'bet': 10})
    finally:
        undo()
    allr = G['/stakes/receipts'](u, q())
    eq(allr['total'], 3)
    eq(G['/stakes/receipts'](u, q(result='loss'))['total'], 1)
    eq(G['/stakes/receipts'](u, q(game='fpoker'))['total'], 1)
    rid = allr['receipts'][0]['id']
    eq(G['/stakes/receipt'](u, q(id=rid))['receipt']['id'], rid)
    other = fresh_user()
    raises('no_receipt', lambda: G['/stakes/receipt'](other, q(id=rid)))
    # survives a save + reload of the snapshot
    snap = json.loads(json.dumps(S.DB))
    eq(snap['receipts'][rid]['stake'], 10)


def t_a20_session():
    u = fresh_user()
    P['/stakes/start'](u, {})
    bets_hc(u, 'hot', 0.01)
    bets_hc(u, 'hot', 0.5)
    out = P['/stakes/finish'](u, {})
    s = out['session']
    eq(s['rounds'], 2)
    eq(s['staked'], 20)
    eq(s['fresh_now'], 80, 'A16 fresh remaining')


def t_ore_and_other_games_untouched():
    u = fresh_user()
    u['ore']['coal'] = 50
    r = P['/luck/hotcold'](u, {'bet': 5, 'pick': 'hot', 'currency': 'ore', 'ore': 'coal'})
    assert 'receipt' not in r, 'ore bets make no Emblem receipt'
    P['/luck/flip'](u, {'bet': 5, 'pick': 'teal'})
    w = G['/stakes'](u, q())['wallet']
    eq(w['eligible'], 0, 'non-qualifying game never makes eligible')
    assert books()


def t_ack():
    u = fresh_user()
    eq(G['/stakes'](u, q())['wallet']['needs_rules'], True)
    P['/stakes/ack'](u, {'version': WL.RULES_VERSION})
    eq(G['/stakes'](u, q())['wallet']['needs_rules'], False)
    raises('bad_version', lambda: P['/stakes/ack'](u, {'version': 99}))


# ---------------------------------------------------------------- test-server mode
def t_testmode():
    eq(S.GET_PUBLIC['/health']({})['test_server'], True)
    out = S.POST_PUBLIC['/test/seed']({}, '10.0.0.1')
    eq(out['accounts'], ['tester1', 'tester2', 'tester3', 'tester4'])
    t1 = S.DB['users'][S.DB['names']['tester1']]
    bets_hc(t1, 'hot', 0.01)
    P['/test/reset_me'](t1, {})
    w = G['/stakes'](t1, q())['wallet']
    eq((w['fresh'], w['eligible'], len(t1['receipt_ids'])), (100, 0, len(t1['receipt_ids'])))
    eq(G['/stakes/receipts'](t1, q())['total'], 0, 'receipts cleared')
    assert books()


# ---------------------------------------------------------------- duels (A08 A13 A14 A15 E10)
def duelist(fresh=100):
    u = fresh_user(fresh)
    u['created'] = S.now() - 30 * 86400
    u['practice_n'] = 99
    u['ip_hist'] = {'ip-%s' % u['uid']: S.now()}
    return u


def play(m, a_score, b_score):
    a, b = m['players']
    if a_score is not None:
        m['subs'][a] = {'score': a_score}
    if b_score is not None:
        m['subs'][b] = {'score': b_score}
    S.pvp_housekeeping()


def matched(a, b, stake=10, **fa):
    ba = {'game': 'quickdraw', 'stake': stake}
    ba.update(fa)
    r1 = P['/pvp/queue'](a, ba)
    eq(r1['status'], 'waiting')
    r2 = P['/pvp/queue'](b, {'game': 'quickdraw', 'stake': stake})
    eq(r2['status'], 'matched')
    return S.DB['matches'][r2['match']['id']]


def wv(u):
    return G['/stakes'](u, q())['wallet']


def t_duel_win_loss():
    a, b = duelist(), duelist()
    m = matched(a, b)
    eq(wv(a)['reserved'], 10)
    play(m, 50, 20)
    eq((wv(a)['fresh'], wv(a)['eligible']), (90, 19), 'winner: 90 fresh / 19 eligible')
    eq((wv(b)['fresh'], wv(b)['eligible']), (90, 0), 'loser: 90 / 0')
    ra = G['/stakes/receipts'](a, q(game='duel'))['receipts'][0]
    eq((ra['result'], ra['gross'], ra['net'], ra['burn']), ('win', 19, 9, 1), 'A08/A11: 19 gross, +9 net, 1 burned')
    rb = G['/stakes/receipts'](b, q(game='duel'))['receipts'][0]
    eq((rb['result'], rb['net']), ('loss', -10))
    assert books()


def t_duel_draw():
    a, b = duelist(), duelist()
    m = matched(a, b)
    play(m, 30, 30)
    eq((wv(a)['fresh'], wv(a)['eligible']), (100, 0), 'draw: 100 / 0')
    r = G['/stakes/receipts'](a, q())['receipts'][0]
    eq((r['result'], r['eligible_gained']), ('draw', 0))


def t_duel_eligible_stake_refunds_to_eligible():
    a, b, c = duelist(), duelist(), duelist()
    m = matched(a, b)
    play(m, 50, 20)                                  # a: 90 fresh / 19 eligible
    S.move(S.U(a['uid']), 'burn', 85, 'test spend')  # a: 5 fresh / 19 eligible
    raises('choose_funds', lambda: P['/pvp/queue'](a, {'game': 'quickdraw', 'stake': 10, 'fund': 'fresh'}))
    eq(wv(a)['reserved'], 0, 'refused: nothing in escrow')
    P['/pvp/queue'](a, {'game': 'quickdraw', 'stake': 10, 'fund': 'mixed', 'confirm_eligible': 5})
    eq((wv(a)['fresh'], wv(a)['eligible']), (0, 14))
    P['/pvp/cancel'](a, {})
    eq((wv(a)['fresh'], wv(a)['eligible']), (5, 19), 'A15: cancel returns each Emblem to its pile')
    r = G['/stakes/receipts'](a, q(result='refund'))['receipts'][0]
    eq((r['from_fresh'], r['from_eligible'], r['eligible_returned']), (5, 5, 5))
    assert books()


def t_cancel_vs_match_one_terminal_state():
    a, b = duelist(), duelist()
    P['/pvp/queue'](a, {'game': 'quickdraw', 'stake': 10})
    P['/pvp/queue'](b, {'game': 'quickdraw', 'stake': 10})      # matched first
    raises('not_queued', lambda: P['/pvp/cancel'](a, {}))
    eq(wv(a)['reserved'], 10, 'stake stays in the match')
    eq(len(G['/stakes/receipts'](a, q(result='refund'))['receipts']), 0)


def t_queue_timeout_refund():
    a = duelist()
    P['/pvp/queue'](a, {'game': 'sniper', 'stake': 25})
    CLOCK[0] += S.QUEUE_TTL + 5
    S.pvp_housekeeping()
    eq((wv(a)['fresh'], wv(a)['reserved']), (100, 0))


def t_challenge_decline_and_accept():
    a, b = duelist(), duelist()
    r = P['/pvp/challenge'](a, {'username': b['username'], 'game': 'sequence', 'stake': 25})
    P['/pvp/respond'](b, {'invite_id': r['invite_id'], 'accept': False})
    eq(wv(a)['fresh'], 100, 'declined: refunded')
    r = P['/pvp/challenge'](a, {'username': b['username'], 'game': 'sequence', 'stake': 25, 'action_id': 'ch-1'})
    r2 = P['/pvp/challenge'](a, {'username': b['username'], 'game': 'sequence', 'stake': 25, 'action_id': 'ch-1'})
    eq(r2.get('replayed'), True, 'E10: retried challenge is not a second stake')
    eq(wv(a)['reserved'], 25)
    acc = P['/pvp/respond'](b, {'invite_id': r['invite_id'], 'accept': True})
    m = S.DB['matches'][acc['match']['id']]
    play(m, 10, 40)
    eq((wv(b)['fresh'], wv(b)['eligible']), (75, 48), 'challenged winner: 50 pot, 2 burned, 48 eligible')


def t_series_win():
    a, b = duelist(), duelist()
    sid = P['/series/challenge'](a, {'username': b['username'], 'game': 'quickdraw', 'stake': 50})['series']
    P['/series/respond'](b, {'id': sid, 'accept': True})
    for _ in range(2):
        x = S.DB['series'][sid]
        play(S.DB['matches'][x['matches'][-1]], 90, 10)
        S.tick_series()
    eq(S.DB['series'][sid]['state'], 'settled')
    eq((wv(a)['fresh'], wv(a)['eligible']), (50, 95), 'series winner: 100 pot, 5 burned')
    eq((wv(b)['fresh'], wv(b)['eligible']), (50, 0))
    eq(G['/stakes/receipts'](b, q(game='series'))['receipts'][0]['result'], 'loss')
    assert books()


def t_a41_first_choice_and_route():
    u = fresh_user()
    eq(S.profile_view(u)['onboard']['choice'], '', 'new player has not picked')
    raises_bad = P['/me/onboard'](u, {'choice': 'swim'})
    eq(raises_bad['ok'], False)
    before = dict(S.DB.get('onboard_counts', {}))
    r = P['/me/onboard'](u, {'choice': 'duel'})
    eq((r['onboard']['choice'], r['onboard']['guide'], r['tutorial']), ('duel', 'arena', True))
    eq(S.DB['onboard_counts']['duel'], before.get('duel', 0) + 1, 'first pick counted')
    P['/me/onboard'](u, {'choice': 'mine'})
    eq(S.DB['onboard_counts']['duel'], before.get('duel', 0) + 1, 'a second pick is not counted again')
    eq(S.profile_view(u)['onboard']['guide'], 'mine', 'route survives (relaunch reads profile)')
    P['/me/onboard'](u, {'arrived': 'arena'})
    eq(S.profile_view(u)['onboard']['guide'], 'mine', 'arriving somewhere else keeps the route')
    P['/me/onboard'](u, {'arrived': 'mine'})
    eq(S.profile_view(u)['onboard']['guide'], '', 'arrival clears the route')
    P['/me/onboard'](u, {'reset': True})
    eq(S.profile_view(u)['onboard']['choice'], '', 'replay asks again')
    t = fresh_user()
    r = P['/me/onboard'](t, {'choice': 'tour'})
    eq((r['onboard']['guide'], r['tutorial']), ('', False), 'tour keeps Garrick on')


def t_a09_odds_fixture():
    u = fresh_user()
    qt = G['/stakes/quote'](u, q(game='hotcold', stake=10))
    o = qt['odds']
    eq(round(o['win'] + o['loss_wrong_side'] + o['loss_white_black'], 4), 1.0, 'hot/cold odds add up')
    eq(round(o['win'] * o['multiplier'], 2), round(1 - S.HOUSE_EDGE, 2), 'hot/cold pays back 1 - edge')
    qp = G['/stakes/quote'](u, q(game='fpoker', stake=10))
    p = qp['odds']
    eq(round(p['win'] * 2 + p['push'], 4), 1.0, 'poker odds add up')
    eq(round(p['win'] * p['multiplier'] + p['push'], 2), round(1 - S.HOUSE_EDGE, 2), 'poker pays back 1 - edge')


def t_e10_strike_and_claim_once():
    import wallet as WLM
    calls = []
    fn = WLM._wrap_once('/x/claim', lambda u, b: (calls.append(1), {'ok': True, 'n': len(calls)})[1])
    u = fresh_user()
    a = fn(u, {'action_id': 'tap1'})
    b = fn(u, {'action_id': 'tap1'})
    eq((len(calls), b.get('replayed'), b['n']), (1, True, 1), 'same tap pays once')
    fn(u, {'action_id': 'tap2'})
    fn(u, {})
    eq(len(calls), 3, 'new taps and id-less calls run')
    for r in WLM.ONCE_ROUTES:
        if r in S.POST_AUTH:
            eq(S.POST_AUTH[r].__name__, 'handler', r + ' wrapped')


for name, fn in list(globals().items()):
    if name.startswith('t_') and callable(fn):
        check(name[2:], fn)

for r in RESULTS:
    print(r[0], r[1], r[2] if r[0] == 'FAIL' else '')
fails = sum(1 for r in RESULTS if r[0] == 'FAIL')
print('%d passed, %d failed' % (len(RESULTS) - fails, fails))
sys.exit(1 if fails else 0)
