"""fiftyfiveXtwo 1.5 economy: the Foreman's ore buy-back.

Ore piles up far faster than recipes use it, so the Foreman buys spare ore for a few Emblems a day.
The rate is fixed and low, and each player can sell for at most FOREMAN_DAY_CAP Emblems a day
(Central time), so ore matters again without flooding the game with Emblems.
These are new Emblems (minted), logged in the ledger as 'foreman buyback'.
"""
import time as _time

S = None
FOREMAN_RATE = {'coal': 200, 'iron': 100, 'crystal': 25, 'void': 10}   # ore per 1 Emblem
FOREMAN_DAY_CAP = 10                                                      # Emblems per player per day
FOREMAN_MIN_AGE_H = 24                                                    # brand-new accounts cannot sell yet
LUCK_DAY_WAGER = 150                                                      # most Emblems a player can bet on luck games in a day


def _state(u):
    d = S.day_key()
    f = u.setdefault('foreman', {'day': d, 'paid': 0, 'total': 0})
    if f.get('day') != d:
        f['day'], f['paid'] = d, 0
    return f


def foreman_view(u):
    f = _state(u)
    return {'ok': True, 'rates': dict(FOREMAN_RATE), 'day_cap': FOREMAN_DAY_CAP, 'paid_today': f['paid'],
            'left_today': max(0, FOREMAN_DAY_CAP - f['paid']), 'ore': dict(u['ore']), 'balance': u['balance'],
            'total': f.get('total', 0)}


def h_foreman(u, q):
    return foreman_view(u)


def h_foreman_sell(u, b):
    ore = str(b.get('ore', ''))
    if ore not in FOREMAN_RATE:
        raise S.ApiError('bad_ore', 'The Foreman buys coal, iron, crystal and void.')
    if S.now() - u.get('created', S.now()) < FOREMAN_MIN_AGE_H * 3600:
        raise S.ApiError('too_new', 'The Foreman buys from miners after their first day.')
    f = _state(u)
    left = FOREMAN_DAY_CAP - f['paid']
    if left <= 0:
        raise S.ApiError('foreman_full', 'The Foreman has bought all he can from you today. Come back tomorrow.')
    rate = FOREMAN_RATE[ore]
    want = S.to_int(b.get('emblems'), 0)          # how many Emblems' worth to sell; 0 = as much as allowed
    can = min(left, u['ore'].get(ore, 0) // rate)
    n = can if want <= 0 else min(want, can)
    if n <= 0:
        raise S.ApiError('not_enough_ore', 'Bring at least %d %s for 1 Emblem.' % (rate, ore))
    u['ore'][ore] -= n * rate
    f['paid'] += n
    f['total'] = f.get('total', 0) + n
    S.move('mint', S.U(u['uid']), n, 'foreman buyback', '%d %s' % (n * rate, ore))
    S.save()
    out = foreman_view(u)
    out.update({'sold': n * rate, 'got': n, 'ore_kind': ore})
    return out


class _NS:
    """server.py's globals seen as attributes (works whether server runs as a module or as __main__)."""
    def __init__(self, g):
        object.__setattr__(self, '_g', g)

    def __getattr__(self, k):
        return self._g[k]

    def __setattr__(self, k, v):
        self._g[k] = v


# ---------------------------------------------------------------- luck games: a daily betting limit
# Emblems only come from mining and take days to earn, so a bad run at the Exchange must not wipe out
# a week of mining. Bets (not ore bets) count toward LUCK_DAY_WAGER per Central day.
def _luck(u):
    d = S.day_key()
    x = u.setdefault('luck_day', {'day': d, 'bet': 0})
    if x.get('day') != d:
        x['day'], x['bet'] = d, 0
    return x


def wager_left(u):
    return max(0, LUCK_DAY_WAGER - _luck(u)['bet'])


def _check_bet_wrap(fn):
    def check_bet(u, bet):
        bet = fn(u, bet)
        left = wager_left(u)
        if bet > left:
            if left <= 0:
                raise S.ApiError('luck_limit', 'That is all the betting for today (%d Emblems a day). Back tomorrow!' % LUCK_DAY_WAGER)
            raise S.ApiError('luck_limit', 'You can bet %d more Emblems today (limit %d a day).' % (left, LUCK_DAY_WAGER))
        return bet
    return check_bet


def _move_wrap(fn):
    def move(src, dst, amount, reason, ref=''):
        fn(src, dst, amount, reason, ref)
        if dst == 'house' and isinstance(src, str) and src.startswith('u:') and str(reason).endswith('_bet'):
            x = S.DB['users'].get(src[2:])
            if x is not None:
                _luck(x)['bet'] += int(amount)
    return move


def _luck_info_wrap(fn):
    def h_luck_info(u, q):
        out = fn(u, q)
        out['day_limit'] = LUCK_DAY_WAGER
        out['wager_left'] = wager_left(u)
        return out
    return h_luck_info


# ---------------------------------------------------------------- tradeable satchels (1.5)
# Unopened Lost Satchels can go on the trade post like ore. Satchels bought with War Marks stay bound to you,
# so War Marks never turn into Emblems. The usual 5% market fee is burned.
SATCHEL_LIST_MAX = 10


def _tradeable_satchels(u):
    return max(0, u.get('satchels', 0) - u.get('satchels_bound', 0))


def _take_wrap(fn):
    def w(u, kind, item, qty):
        if kind != 'satchel':
            return fn(u, kind, item, qty)
        if item != 'satchel' or qty < 1 or qty > SATCHEL_LIST_MAX:
            raise S.ApiError('bad_listing', 'You can list 1 to %d satchels at a time.' % SATCHEL_LIST_MAX)
        if _tradeable_satchels(u) < qty:
            raise S.ApiError('not_enough', 'You do not have that many tradeable satchels (ones bought with War Marks stay yours).')
        u['satchels'] -= qty
    return w


def _give_wrap(fn):
    def w(u, kind, item, qty):
        if kind != 'satchel':
            return fn(u, kind, item, qty)
        u['satchels'] = u.get('satchels', 0) + qty
    return w


def _buy_wrap(fn):
    def w(u, b):
        x = next((x for x in S.DB['market'] if x['id'] == b.get('id') and x['state'] == 'open'), None)
        if x and x['kind'] == 'satchel' and u.get('satchels', 0) + x['qty'] > S.SATCHEL_MAX:
            raise S.ApiError('satchels_full', 'Your satchel bag would be too full. Open some first.')
        return fn(u, b)
    return w


def _open_wrap(fn):
    def w(u, b):
        out = fn(u, b)
        if isinstance(out, dict) and out.get('ok', True) and u.get('satchels_bound', 0) > 0:
            u['satchels_bound'] = min(u['satchels_bound'] - 1, u.get('satchels', 0))
        return out
    return w


def _wardrobe_wrap(fn):
    def w(u, q):
        out = fn(u, q)
        if isinstance(out, dict):
            out['satchels_tradeable'] = _tradeable_satchels(u)
        return out
    return w


def install(g):
    global S
    S = _NS(g)
    S.check_bet = _check_bet_wrap(S.check_bet)
    S.move = _move_wrap(S.move)
    S.GET_AUTH['/luck/info'] = _luck_info_wrap(S.GET_AUTH['/luck/info'])
    g['GET_AUTH']['/foreman'] = h_foreman
    g['POST_AUTH']['/foreman/sell'] = h_foreman_sell
    S._take_item = _take_wrap(S._take_item)
    S._give_item = _give_wrap(S._give_item)
    g['POST_AUTH']['/market/buy'] = _buy_wrap(g['POST_AUTH']['/market/buy'])
    g['POST_AUTH']['/wardrobe/satchel'] = _open_wrap(g['POST_AUTH']['/wardrobe/satchel'])
    g['GET_AUTH']['/wardrobe'] = _wardrobe_wrap(g['GET_AUTH']['/wardrobe'])
