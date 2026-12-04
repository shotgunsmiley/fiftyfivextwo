"""fiftyfiveXtwo wallet (master prompt phase 2: A01-A20, A43, E10 foundation).

Two balances in one wallet snapshot. Emblems are a for-fun test currency with NO cash value;
"eligible" is a proposed game rule only and is never connected to live funds.

  fresh     Emblems you earned (mining, node check-ins, anything minted) and have not won in a wager.
  eligible  the gross proceeds of a settled, nonzero, decisive wager in a qualifying game.

Rules (RULES_VERSION 1, documented and tested in test_wallet.py):
  * Mining and check-ins add to fresh only.                                        (A01)
  * A stake comes from fresh by default. If fresh is short the server refuses with
    'choose_funds' and the player must pick explicitly; any eligible Emblems used
    must be confirmed by exact amount ('confirm_eligible').                       (A05, A06)
  * Win: the whole payout (the gross proceeds) becomes eligible. The fresh part of
    the stake is consumed into it. Loss: the stake is consumed.                    (A11, A13)
  * Push / draw / refund: each Emblem goes back to the bucket it came from.
    A draw makes zero new eligible Emblems.                                         (A14)
  * Any other spend (forge, shop, fees, other luck games) uses fresh first, so
    eligible Emblems are protected until fresh runs out.
  * Integer Emblems only. Fractional luck-game payouts keep the existing per-player
    carry (payout_of): whole Emblems now, the fraction carries to the next win.
  * Qualifying games: Hot/Cold and Flower Poker (house-banked flowers). Duels join
    in the next increment. Practice / zero-stake play never qualifies.             (A30)

Every settled qualifying round writes one immutable receipt (A12) that the history
page lists and filters (A18). Wager calls accept an action_id: a retry with the same id
returns the original reply instead of playing again (E10), and expect_ver refuses a
call made against an out-of-date wallet.
"""
import math, threading, datetime

S = None
MG = None
RULES_VERSION = 1
QUALIFYING = {'hotcold': 'Hot or Cold', 'fpoker': 'Flower Poker', 'duel': 'Duel', 'series': 'Best of 3'}
WAGER_ROUTES = {'/luck/hotcold': 'hotcold', '/luck/fpoker': 'fpoker'}
RECEIPTS_PER_USER = 500
ACTION_TTL = 24 * 3600
ACTIONS_CAP = 20000
ONCE_TTL = 600            # seconds a strike/claim retry is recognised
ONCE_CAP = 2000
EARN_CATS = {'node reward': 'checkin', 'vein_cleared': 'mining', 'foreman buyback': 'mining', 'quest': 'quests',
             'welcome_bonus': 'grants', 'starter grant (one time)': 'grants', 'admin grant': 'grants', 'test_grant': 'grants',
             'test_reset': 'grants'}
LABEL = 'Test Emblems: a for-fun game currency with no cash value. Eligible is a preview game rule only.'

CTX = threading.local()


def W(u):
    return MG.user_wallet_defaults(u)


def fresh(u):
    return int(u['balance']) - int(W(u)['eligible'])


def wallet_view(u):
    w = W(u)
    f = fresh(u)
    ses = u.get('wallet_session') or {}
    return {'balance': int(u['balance']), 'fresh': f, 'eligible': int(w['eligible']), 'ver': int(w.get('ver', 0)),
            'rules_version': RULES_VERSION, 'rules_ack': int(w.get('rules_ack', 0)),
            'needs_rules': int(w.get('rules_ack', 0)) < RULES_VERSION, 'label': LABEL,
            'reserved': sum(int(l['amt']) for l in w.get('lots', [])), 'min_bet': S.MIN_BET, 'max_bet': S.MAX_BET, 'earned': dict(u.get('earn', {})),
            'session': _session_view(u) if ses else None}


def rounds_estimate(f, stake):
    """A17: how many rounds of this stake your fresh Emblems cover (the last may be short)."""
    if stake <= 0:
        return {'rounds': None, 'note': 'practice: no stake'}
    full = f // stake
    rem = f - full * stake
    return {'rounds': int(math.ceil(f / float(stake))) if f > 0 else 0, 'full': int(full),
            'remainder': int(rem), 'remainder_below_min': 0 < rem < S.MIN_BET}


# ------------------------------------------------------------------ money movement hooks
# Duels and best-of-3 series hold stakes in escrow until they settle. Each stake leaves a "lot"
# recording which piles paid it, so a refund, draw or cancel puts every Emblem back where it came
# from, a win makes the whole return eligible, and a loss consumes the lot. (A08, A13-A15)
STAKE_IN = {'duel_stake': 'duel', 'series_stake': 'series'}
REFUNDS = {'duel_refund', 'queue_timeout', 'queue_cancel', 'invite_expired', 'invite_declined', 'invite_failed', 'invite_edited',
           'series_declined', 'series_expired', 'test_reset_refund'}
DRAWS = {'duel_draw', 'series_draw'}
WINS = {'duel_win', 'series_win'}
DUEL_NAMES = {'duel': 'Duel', 'series': 'Best of 3'}


def _user(acct):
    return S.DB['users'].get(acct[2:]) if acct.startswith('u:') else None


def _lots(u):
    return W(u).setdefault('lots', [])


def _take_lot(u, kind, amt):
    lots = _lots(u)
    for i, l in enumerate(lots):
        if l['kind'] == kind and l['amt'] == amt:
            return lots.pop(i)
    for i, l in enumerate(lots):
        if l['kind'] == kind:
            return lots.pop(i)
    return {'kind': kind, 'amt': amt, 'fresh': amt, 'eligible': 0}      # staked before 1.7: all fresh


def _duel_split(u, amt):
    fund = getattr(CTX, 'duel_fund', None)
    if fund:
        try:
            return _split(u, amt, {'fund': fund, 'confirm_eligible': getattr(CTX, 'duel_confirm', -1)})
        except S.ApiError:
            pass      # checked before the call; never strand an escrow move halfway
    f = max(0, fresh(u))
    ff = min(f, amt)
    return {'fresh': ff, 'eligible': amt - ff}


def _duel_receipt(u, lot, result, gross, burn, ref):
    st = {'game': lot['kind'], 'stake': lot['amt'], 'src': {'fresh': lot['fresh'], 'eligible': lot['eligible']},
          'result': result, 'gross': int(gross), 'net': int(gross) - lot['amt'], 'burn': burn,
          'eligible_gained': int(gross) if result == 'win' else 0,
          'eligible_returned': lot['eligible'] if result in ('draw', 'refund') else 0}
    return make_receipt(u, st, ref=ref)


def _escrow_out(u, amt, reason, ref):
    kind = 'series' if reason.startswith('series') else 'duel'
    w = W(u)
    if reason in REFUNDS or reason in DRAWS:
        lot = _take_lot(u, kind, amt)
        w['eligible'] = int(w['eligible']) + lot['eligible']
        _duel_receipt(u, lot, 'draw' if reason in DRAWS else 'refund', amt, 0, ref)
    elif reason in WINS:
        obj = (S.DB.get('series', {}) if kind == 'series' else S.DB.get('matches', {})).get(ref) or {}
        stake = int(obj.get('stake', 0)) or amt
        lot = _take_lot(u, kind, stake)
        w['eligible'] = int(w['eligible']) + amt
        burn = int(stake * 2 * S.RAKE)
        _duel_receipt(u, lot, 'win', amt, burn, ref)
        for p in obj.get('players', []):
            if p != u['uid'] and p in S.DB['users']:
                lu = S.DB['users'][p]
                _duel_receipt(lu, _take_lot(lu, kind, stake), 'loss', 0, burn, ref)


def _install_move(g):
    prev = g['move']

    def move(src, dst, amount, reason, ref=''):
        amount = int(amount)
        su = _user(src)
        if su is not None and dst == 'escrow' and reason in STAKE_IN and amount > 0:
            split = _duel_split(su, amount)
            w = W(su)
            e0 = int(w['eligible'])
            CTX.manual = True
            try:
                prev(src, dst, amount, reason, ref)
            finally:
                CTX.manual = False
            w['eligible'] = e0 - split['eligible']
            _lots(su).append({'kind': STAKE_IN[reason], 'amt': amount, 'fresh': split['fresh'], 'eligible': split['eligible'],
                              't': round(S.now(), 3)})
            return
        prev(src, dst, amount, reason, ref)
        if amount <= 0:
            return
        if su is not None and not getattr(CTX, 'manual', False):
            w = W(su)
            w['eligible'] = min(int(w['eligible']), int(su['balance']))    # fresh is spent first
        du = _user(dst)
        if du is not None and src == 'escrow' and (reason in REFUNDS or reason in DRAWS or reason in WINS):
            _escrow_out(du, amount, reason, ref)
        if du is not None and src == 'mint':
            e = du.setdefault('earn', {})
            cat = EARN_CATS.get(reason, 'other')
            e[cat] = e.get(cat, 0) + amount
            ses = du.get('wallet_session')
            if ses is not None:
                ses['earned'] = ses.get('earned', 0) + amount
    g['move'] = move


# The stake a duel route is about to put in escrow, so the fund choice is checked before any move.
def _duel_stake_of(route, u, b):
    if route in ('/pvp/queue', '/pvp/challenge', '/series/challenge'):
        return S.to_int(b.get('stake'), 0)
    if route == '/pvp/respond' and b.get('accept'):
        inv = next((i for i in S.DB['invites'] if i['id'] == b.get('invite_id') and i['to'] == u['uid']), None)
        return int(inv['stake']) if inv else 0
    if route == '/series/respond' and b.get('accept'):
        x = S.DB.get('series', {}).get(b.get('id'))
        return int(x['stake']) if x else 0
    if route == '/pvp/rematch':
        return S.duels.rematch_stake(b)
    if route == '/arena/open':
        return S.to_int(b.get('stake'), 0)
    if route == '/arena/open/accept':
        o = next((x for x in S.DB.get('open_duels', []) if x['id'] == b.get('id')), None)
        return int(o['stake']) if o else 0
    return 0


# E10 (mining and loot): a retried strike, claim or sale with the same action_id gets the first reply
# back instead of paying twice. The client sends one id per tap and retries once on a dropped line.
ONCE_ROUTES = ['/mine/strike', '/expedition/strike', '/boss/strike', '/war/strike', '/cart/claim', '/chest/claim',
               '/stash/claim', '/quests/claim', '/world/season/claim', '/foreman/sell', '/market/sell', '/fish/reel', '/crawler/strike', '/fight/practice/strike',
               '/fault/strike', '/fault/extract', '/fault/shore', '/fault/pocket']


def _wrap_once(route, fn):
    def handler(u, b):
        aid = str(b.get('action_id', ''))[:64]
        if not aid:
            return fn(u, b)
        key = u['uid'] + ':' + route + ':' + aid
        acts = S.DB.setdefault('once', {})       # kept small: a retry comes within seconds
        if key in acts and acts[key]['t'] > S.now() - ONCE_TTL:
            out = dict(acts[key]['reply'])
            out['replayed'] = True
            return out
        out = fn(u, b)
        if isinstance(out, dict):
            acts[key] = {'t': round(S.now(), 3), 'reply': out}
            if len(acts) > ONCE_CAP:
                for k, _ in sorted(acts.items(), key=lambda kv: kv[1]['t'])[:len(acts) - ONCE_CAP // 2]:
                    del acts[k]
        return out
    return handler


DUEL_ROUTES = ['/pvp/queue', '/pvp/challenge', '/pvp/respond', '/pvp/cancel', '/series/challenge', '/series/respond', '/pvp/rematch',
               '/arena/open', '/arena/open/accept']


def _wrap_duel(route, fn):
    def handler(u, b):
        aid = str(b.get('action_id', ''))[:64]
        key = u['uid'] + ':' + aid
        acts = S.DB.setdefault('actions', {})
        if aid and key in acts:
            out = dict(acts[key]['reply'])
            out['replayed'] = True
            out['wallet'] = wallet_view(u)
            return out
        fund = b.get('fund')
        stake = _duel_stake_of(route, u, b)
        if fund and stake > 0:
            _split(u, stake, b)              # choose_funds / confirm_eligible before anything moves
        CTX.duel_fund, CTX.duel_confirm = (str(fund) if fund else None), S.to_int(b.get('confirm_eligible'), -1)
        try:
            out = fn(u, b)
        finally:
            CTX.duel_fund = None
        out['wallet'] = wallet_view(u)
        if aid:
            acts[key] = {'t': round(S.now(), 3), 'reply': {k: v for k, v in out.items() if k != 'wallet'}}
            _purge_actions()
        return out
    return handler


def _split(u, bet, b):
    """Which bucket pays a stake. Default fresh; eligible only with an exact confirmation."""
    f, e = fresh(u), int(W(u)['eligible'])
    fund = str(b.get('fund', 'fresh'))
    confirm = S.to_int(b.get('confirm_eligible'), -1)
    if fund == 'fresh':
        if f < bet:
            raise S.ApiError('choose_funds', 'You have %d fresh Emblems. Use %d eligible for the rest, lower the stake, or cancel.'
                             % (max(0, f), bet - max(0, f)))
        return {'fresh': bet, 'eligible': 0}
    if fund == 'mixed':
        ff = max(0, min(f, bet))
        need = bet - ff
    elif fund == 'eligible':
        ff, need = 0, bet
    else:
        raise S.ApiError('bad_fund', 'Pick fresh, mixed or eligible.')
    if need > e:
        raise S.ApiError('not_enough', 'Not enough Emblems for that stake.')
    if need > 0 and confirm != need:
        raise S.ApiError('confirm_eligible', 'Confirm the exact %d eligible Emblems first.' % need)
    return {'fresh': ff, 'eligible': need}


def _install_stakes(g):
    prev_of, prev_take, prev_pay = g['stake_of'], g['stake_take'], g['stake_pay']

    def stake_of(u, b):
        s = prev_of(u, b)
        game = getattr(CTX, 'game', None)
        if game and s['cur'] == 'emblems' and s['bet'] > 0:
            s['src'] = _split(u, s['bet'], b)
            s['game'] = game
        return s

    def stake_take(u, s, tag):
        if 'src' not in s:
            return prev_take(u, s, tag)
        w = W(u)
        e0 = int(w['eligible'])
        CTX.manual = True
        try:
            prev_take(u, s, tag)
        finally:
            CTX.manual = False
        w['eligible'] = e0 - s['src']['eligible']

    def stake_pay(u, s, exact, tag, game):
        payout = prev_pay(u, s, exact, tag, game)
        if 'src' not in s:
            return payout
        w = W(u)
        bet = s['bet']
        if exact == bet:                    # push: each Emblem back to its own bucket
            result, gained = 'push', 0
            w['eligible'] = int(w['eligible']) + s['src']['eligible']
        elif payout > 0:
            result, gained = 'win', payout
            w['eligible'] = int(w['eligible']) + payout
        else:
            result, gained = 'loss', 0
        CTX.settle = {'game': s['game'], 'stake': bet, 'src': dict(s['src']), 'result': result, 'gross': int(payout),
                      'net': int(payout) - bet, 'burn': 0, 'eligible_gained': gained,
                      'eligible_returned': s['src']['eligible'] if result == 'push' else 0}
        return payout

    g['stake_of'], g['stake_take'], g['stake_pay'] = stake_of, stake_take, stake_pay


# ------------------------------------------------------------------ receipts
def make_receipt(u, st, ref='', action_id=''):
    w = W(u)
    rid = S.next_id('rc')
    rec = {'id': rid, 'uid': u['uid'], 't': round(S.now(), 3), 'game': st['game'], 'game_name': QUALIFYING.get(st['game'], st['game']),
           'stake': st['stake'], 'from_fresh': st['src']['fresh'], 'from_eligible': st['src']['eligible'],
           'result': st['result'], 'gross': st['gross'], 'net': st['net'], 'burn': st.get('burn', 0),
           'eligible_gained': st['eligible_gained'], 'eligible_returned': st.get('eligible_returned', 0),
           'fresh_consumed': st['src']['fresh'] if st['result'] not in ('push', 'draw', 'refund') else 0,
           'fresh_after': fresh(u), 'eligible_after': int(w['eligible']), 'balance_after': int(u['balance']),
           'rules_version': RULES_VERSION, 'ref': ref, 'action_id': action_id}
    S.DB.setdefault('receipts', {})[rid] = rec
    ids = u.setdefault('receipt_ids', [])
    ids.append(rid)
    if len(ids) > RECEIPTS_PER_USER:
        for old in ids[:-RECEIPTS_PER_USER]:
            S.DB['receipts'].pop(old, None)
        del ids[:-RECEIPTS_PER_USER]
    w['ver'] = int(w.get('ver', 0)) + 1
    if st['result'] == 'refund':
        return rec
    ses = u.get('wallet_session')
    if ses is None:
        ses = _session_start(u, before=st)
    ses['rounds'] += 1
    ses['staked'] += st['stake']
    ses['gross'] += st['gross']
    ses['net'] += st['net']
    ses['eligible_gained'] += st['eligible_gained']
    return rec


# ------------------------------------------------------------------ retry-safe wager routes (E10)
def _purge_actions():
    acts = S.DB.setdefault('actions', {})
    if len(acts) <= ACTIONS_CAP:
        return
    cut = S.now() - ACTION_TTL
    for k in [k for k, v in acts.items() if v.get('t', 0) < cut]:
        del acts[k]
    if len(acts) > ACTIONS_CAP:
        for k, _ in sorted(acts.items(), key=lambda kv: kv[1].get('t', 0))[:len(acts) - ACTIONS_CAP]:
            del acts[k]


def _wrap_wager(route, game, fn):
    def handler(u, b):
        aid = str(b.get('action_id', ''))[:64]
        key = u['uid'] + ':' + aid
        acts = S.DB.setdefault('actions', {})
        if aid and key in acts:
            out = dict(acts[key]['reply'])
            out['replayed'] = True
            out['wallet'] = wallet_view(u)
            return out
        ev = S.to_int(b.get('expect_ver'), None)
        if ev is not None and ev != int(W(u).get('ver', 0)):
            raise S.ApiError('stale_wallet', 'Your wallet changed since this screen loaded. It has been refreshed - check and try again.')
        CTX.game, CTX.settle = game, None
        try:
            out = fn(u, b)
            st = CTX.settle
        finally:
            CTX.game, CTX.settle = None, None
        if st is not None:
            rec = make_receipt(u, st, ref=route, action_id=aid)
            out['receipt'] = rec
        out['wallet'] = wallet_view(u)
        if aid:
            acts[key] = {'t': round(S.now(), 3), 'reply': {k: v for k, v in out.items() if k != 'wallet'}}
            _purge_actions()
        S.save()
        return out
    return handler


# ------------------------------------------------------------------ sessions (A16, A20)
def _session_start(u, before=None):
    f, e = fresh(u), int(W(u)['eligible'])
    if before is not None and before['result'] not in ('push', 'draw', 'refund'):     # started by a settlement: rewind to just before it
        f += before['src']['fresh']
        e += before['src']['eligible'] - before['eligible_gained']
    ses = {'t0': round(S.now(), 3), 'fresh0': f, 'eligible0': e, 'rounds': 0, 'staked': 0, 'gross': 0, 'net': 0,
           'eligible_gained': 0, 'earned': 0}
    u['wallet_session'] = ses
    return ses


def _session_view(u):
    ses = u.get('wallet_session') or {}
    if not ses:
        return None
    return {'minutes': int((S.now() - ses['t0']) // 60), 'rounds': ses['rounds'], 'staked': ses['staked'], 'gross': ses['gross'],
            'net': ses['net'], 'eligible_gained': ses['eligible_gained'], 'earned': ses.get('earned', 0),
            'fresh_start': ses['fresh0'], 'eligible_start': ses['eligible0'], 'fresh_now': fresh(u), 'eligible_now': int(W(u)['eligible'])}


def h_session_finish(u, b):
    view = _session_view(u)
    pending = [q for q in S.DB.get('queue', []) if q.get('uid') == u['uid']]
    u['wallet_session'] = None
    S.save()
    return {'ok': True, 'session': view, 'pending': len(pending), 'wallet': wallet_view(u),
            'message': 'Session finished.' + (' You still have %d queued stake(s); they stay safe and settle or refund on their own.' % len(pending) if pending else '')}


def h_session_start(u, b):
    _session_start(u)
    S.save()
    return {'ok': True, 'wallet': wallet_view(u)}


# ------------------------------------------------------------------ read routes
def h_wallet(u, q):
    stake = S.to_int((q.get('stake') or ['10'])[0], 10)
    return {'ok': True, 'wallet': wallet_view(u), 'estimate': rounds_estimate(fresh(u), stake)}


def _branch(f, e, stake, src, gross, kind):
    if kind == 'push':
        return {'fresh': f, 'eligible': e, 'gross': stake, 'net': 0}
    f2, e2 = f - src['fresh'], e - src['eligible']
    return {'fresh': f2, 'eligible': e2 + gross, 'gross': gross, 'net': gross - stake}


def h_quote(u, q):
    """A03/A04/A08/A09: what each outcome would leave you with, before you stake."""
    game = (q.get('game') or ['hotcold'])[0]
    stake = S.to_int((q.get('stake') or ['10'])[0], 10)
    fund = (q.get('fund') or ['fresh'])[0]
    f, e = fresh(u), int(W(u)['eligible'])
    out = {'ok': True, 'game': game, 'stake': stake, 'max_loss': stake, 'fresh': f, 'eligible': e, 'label': LABEL}
    try:
        src = _split(u, stake, {'fund': fund, 'confirm_eligible': stake - min(max(f, 0), stake) if fund == 'mixed' else stake})
        out['src'] = src
    except S.ApiError as ex:
        out['src'] = None
        out['problem'] = {'code': ex.code, 'message': ex.message}
        src = {'fresh': min(max(f, 0), stake), 'eligible': stake - min(max(f, 0), stake)}
    dust = float(u.get('luck', {}).get('dust', 0.0))
    if game == 'hotcold':
        gross = int(stake * S.HC_MULT + dust)
        out['branches'] = {'win': _branch(f, e, stake, src, gross, 'win'), 'loss': _branch(f, e, stake, src, 0, 'loss')}
        special = sum(w for c, w in S.HC_WEIGHTS if c not in S.HC_HOT and c not in S.HC_COLD) / float(S.HC_TOTAL)
        out['odds'] = {'win': round(S.HC_WIN_P, 4), 'loss_wrong_side': round(1 - S.HC_WIN_P - special, 4),
                       'loss_white_black': round(special, 4), 'multiplier': S.HC_MULT}
    elif game == 'fpoker':
        gross = int(stake * S.FP_MULT + dust)
        out['branches'] = {'win': _branch(f, e, stake, src, gross, 'win'), 'push': _branch(f, e, stake, src, stake, 'push'),
                           'loss': _branch(f, e, stake, src, 0, 'loss')}
        out['odds'] = {'win': round(S.FP_WIN_P, 4), 'push': round(S.FP_TIE_P, 4), 'loss': round(S.FP_WIN_P, 4), 'multiplier': S.FP_MULT}
    elif game == 'duel':
        pot = stake * 2
        burn = int(pot * S.RAKE)
        out['pot'], out['burn'], out['winner_gross'] = pot, burn, pot - burn
        out['branches'] = {'win': _branch(f, e, stake, src, pot - burn, 'win'), 'draw': _branch(f, e, stake, src, stake, 'push'),
                           'loss': _branch(f, e, stake, src, 0, 'loss')}
    else:
        raise S.ApiError('bad_game')
    out['estimate'] = rounds_estimate(f, stake)
    return out


def h_receipts(u, q):
    """A18: your receipts, newest first, filtered by game, result, day (YYYY-MM-DD) or id."""
    game = (q.get('game') or [''])[0]
    result = (q.get('result') or [''])[0]
    day = (q.get('day') or [''])[0]
    rid = (q.get('id') or [''])[0].strip()
    page = max(0, S.to_int((q.get('page') or ['0'])[0], 0))
    per = 20
    rows = []
    for i in reversed(u.get('receipt_ids', [])):
        r = S.DB.get('receipts', {}).get(i)
        if r is None:
            continue
        if game and r['game'] != game:
            continue
        if result and r['result'] != result:
            continue
        if day and datetime.datetime.utcfromtimestamp(r['t']).strftime('%Y-%m-%d') != day:
            continue
        if rid and rid.lower() not in r['id'].lower():
            continue
        rows.append(r)
    return {'ok': True, 'receipts': rows[page * per:(page + 1) * per], 'total': len(rows), 'page': page, 'pages': max(1, -(-len(rows) // per))}


def h_receipt(u, q):
    rid = (q.get('id') or [''])[0]
    r = S.DB.get('receipts', {}).get(rid)
    if r is None or r['uid'] != u['uid']:
        raise S.ApiError('no_receipt', 'No receipt with that ID.', 404)
    return {'ok': True, 'receipt': r}


def h_ack(u, b):
    v = S.to_int(b.get('version'), 0)
    if v != RULES_VERSION:
        raise S.ApiError('bad_version', 'Those rules are out of date. Reopen the rules card.')
    W(u)['rules_ack'] = v
    S.save()
    return {'ok': True, 'wallet': wallet_view(u)}


def install(g):
    global S, MG
    import sys
    S = sys.modules[g['__name__']]
    MG = sys.modules['migrations']
    _install_move(g)
    _install_stakes(g)
    for route, game in WAGER_ROUTES.items():
        g['POST_AUTH'][route] = _wrap_wager(route, game, g['POST_AUTH'][route])
    for route in ONCE_ROUTES:
        if route in g['POST_AUTH']:
            g['POST_AUTH'][route] = _wrap_once(route, g['POST_AUTH'][route])
    for route in DUEL_ROUTES:
        if route in g['POST_AUTH']:
            g['POST_AUTH'][route] = _wrap_duel(route, g['POST_AUTH'][route])
    g['GET_AUTH'].update({'/stakes': h_wallet, '/stakes/quote': h_quote, '/stakes/receipts': h_receipts, '/stakes/receipt': h_receipt})
    g['POST_AUTH'].update({'/stakes/ack': h_ack, '/stakes/finish': h_session_finish, '/stakes/start': h_session_start})
    prev_pv = g['profile_view']

    def profile_view(u, full=True):
        out = prev_pv(u, full)
        if isinstance(out, dict):
            out['wallet'] = wallet_view(u)
        return out
    g['profile_view'] = profile_view
