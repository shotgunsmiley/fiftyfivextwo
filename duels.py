"""1.8 phase 4: friend stakes, rematches, the dueling square and rival records (A27-A29, B21, B27).

A27 Friend stake agreement  Every challenge carries versioned terms (game, stake, rules, who, kind)
                    and a short hash of them. Accepting a stake needs the hash you were shown; the
                    challenger editing any term makes a new version, refunds the old stake and the
                    old acceptance no longer matches.
A28 Equal rematch   REMATCH offers the previous stake first. An ordinary rematch never raises
                    anyone's exposure: same stake or lower, by either player, once per duel.
A29 Raised rematch  A higher stake is a separate offer that needs fresh acceptance: the other player
                    must accept those exact terms and confirm the raise. It lapses after 2 minutes
                    (refunded); a decline refunds at once; a retried accept never stakes twice.
B21 Dueling square  Open challenges posted to the square, shown on stands in the arena and over the
                    poster in town. Tap to inspect the exact terms (hash) before you accept.
B27 Rival records   Head-to-head by ruleset (game + rules) and season. A match is counted once, by
                    its id, however often a settle or a rematch is retried.

    POST /pvp/invite/edit {invite_id, game?, stake?}    POST /pvp/invite/cancel {invite_id}
    POST /pvp/respond {invite_id, accept, terms_hash, confirm_raise}
    POST /pvp/rematch {match_id, stake?}
    GET  /arena/square    POST /arena/open {game, stake}    POST /arena/open/accept {id, terms_hash}
    POST /arena/open/cancel {id}
    GET  /arena/rival?name=
"""
import hashlib
import json

S = None

RAISE_TTL = 120.0
OPEN_TTL = 1800.0
OPEN_PER_USER = 1
RIVAL_IDS = 80
_PENDING = [None]          # extra fields for the invite a nested /pvp/challenge is about to make


def _name(uid):
    return S.DB['users'].get(uid, {}).get('username', '?') if uid else '*'


def terms_of(x):
    """The exact terms a stake is agreed on; any change makes a new version and a new hash."""
    return {'game': x['game'], 'stake': int(x['stake']), 'from': _name(x['from']), 'to': _name(x.get('to')),
            'rules': sorted(x.get('rules', [])), 'kind': x.get('kind', 'challenge'), 'v': int(x.get('v', 1))}


def terms_hash(x):
    return hashlib.sha256(json.dumps(terms_of(x), sort_keys=True).encode()).hexdigest()[:12]


def ttl_of(inv):
    return RAISE_TTL if inv.get('kind') == 'raised' else S.QUEUE_TTL


def invite_view(inv, t=None):
    t = S.now() if t is None else t
    out = {'terms': terms_of(inv), 'terms_hash': terms_hash(inv), 'v': int(inv.get('v', 1)),
           'kind': inv.get('kind', 'challenge'), 'expires_in': max(0, int(ttl_of(inv) - (t - inv['ts'])))}
    if inv.get('match'):
        m = S.DB['matches'].get(inv['match'])
        out['previous'] = int(m['stake']) if m else None
    return out


def _find(iid):
    return next((i for i in S.DB['invites'] if i['id'] == iid), None)


def expire():
    t = S.now()
    for inv in list(S.DB['invites']):
        if inv.get('kind') == 'raised' and t - inv['ts'] > RAISE_TTL:
            S.DB['invites'].remove(inv)
            S.move('escrow', S.U(inv['from']), inv['stake'], 'invite_expired', inv['id'])
    for o in list(_square()):
        if t - o['ts'] > OPEN_TTL:
            _square().remove(o)
            S.move('escrow', S.U(o['from']), o['stake'], 'invite_expired', o['id'])
            live_mark(o['from'])


def _square():
    return S.DB.setdefault('open_duels', [])


# ---------------------------------------------------------------- A27 terms
def _wrap_challenge(inner):
    def h_challenge(u, b):
        extra = _PENDING[0] or {}
        out = inner(u, b)
        inv = _find(out.get('invite_id')) if isinstance(out, dict) else None
        if inv and 'kind' not in inv:
            inv.update({'v': int(extra.get('v', 1)), 'kind': extra.get('kind', 'challenge'),
                        'rules': list(extra.get('rules', []))})
            if extra.get('match'):
                inv['match'] = extra['match']
        if inv:
            out.update(invite_view(inv))
        return out
    h_challenge.__name__ = 'handler'
    return h_challenge


def _funds(b):
    return {k: b[k] for k in ('fund', 'confirm_eligible') if k in b}


def _rechallenge(u, to_name, game, stake, extra, b):
    _PENDING[0] = extra
    try:
        return S.POST_AUTH['/pvp/challenge'](u, dict(_funds(b), username=to_name, game=game, stake=stake))
    finally:
        _PENDING[0] = None


def h_invite_edit(u, b):
    S.pvp_housekeeping()
    inv = _find(b.get('invite_id'))
    if not inv or inv['from'] != u['uid']:
        raise S.ApiError('invite_gone', 'That challenge is no longer open.')
    game = str(b.get('game') or inv['game'])
    stake = S.to_int(b.get('stake'), inv['stake'])
    if game == inv['game'] and stake == inv['stake']:
        return dict({'ok': True, 'invite_id': inv['id'], 'unchanged': True}, **invite_view(inv))
    kind = inv.get('kind', 'challenge')
    if inv.get('match'):
        m = S.DB['matches'].get(inv['match'])
        kind = 'raised' if m and stake > m['stake'] else 'rematch'
    old = {'v': inv.get('v', 1), 'kind': inv.get('kind', 'challenge'), 'rules': inv.get('rules', []), 'match': inv.get('match')}
    to_name = _name(inv['to'])
    S.DB['invites'].remove(inv)
    S.move('escrow', S.U(inv['from']), inv['stake'], 'invite_edited', inv['id'])
    try:
        out = _rechallenge(u, to_name, game, stake, dict(old, v=old['v'] + 1, kind=kind), b)
    except S.ApiError:
        _rechallenge(u, to_name, inv['game'], inv['stake'], old, {})        # keep the old terms
        raise
    out['replaced'] = inv['id']
    rep = S.DB.setdefault('invite_replaced', {})
    rep[inv['id']] = out.get('invite_id')
    while len(rep) > 500:
        rep.pop(next(iter(rep)))
    S.save()
    return out


def h_invite_cancel(u, b):
    inv = _find(b.get('invite_id'))
    if not inv or inv['from'] != u['uid']:
        raise S.ApiError('invite_gone', 'That challenge is no longer open.')
    S.DB['invites'].remove(inv)
    S.move('escrow', S.U(inv['from']), inv['stake'], 'invite_declined', inv['id'])
    S.save()
    return {'ok': True}


def _wrap_respond(inner):
    def h_respond(u, b):
        S.pvp_housekeeping()
        inv = next((i for i in S.DB['invites'] if i['id'] == b.get('invite_id') and i['to'] == u['uid']), None)
        h = terms_hash(inv) if inv else ''
        if not inv and b.get('accept') and b.get('invite_id') in S.DB.get('invite_replaced', {}):
            raise S.ApiError('terms_changed', 'The terms changed. Check the new terms and accept again.')
        if inv and b.get('accept'):
            given = str(b.get('terms_hash') or '')
            # an untouched first-version challenge may still be accepted by a client that sends no hash
            if given != h and (given or int(inv.get('v', 1)) > 1 or inv.get('kind') == 'raised'):
                raise S.ApiError('terms_changed', 'The terms changed. Check the new terms and accept again.')
            if inv.get('kind') == 'raised' and not b.get('confirm_raise'):
                raise S.ApiError('confirm_raise', 'This rematch raises the stake to %d. Confirm the raise to accept.' % inv['stake'])
        out = inner(u, b)
        if inv and isinstance(out, dict) and out.get('status') == 'matched':
            m = S.DB['matches'].get(out['match']['id'])
            if m:
                m.update({'terms_hash': h, 'rules': list(inv.get('rules', [])), 'kind': inv.get('kind', 'challenge')})
                if inv.get('match'):
                    m['rematch_of'] = inv['match']
                    prev = S.DB['matches'].get(inv['match'])
                    if prev:
                        prev['rematch_id'] = m['id']
        return out
    h_respond.__name__ = 'handler'
    return h_respond


# ---------------------------------------------------------------- A28 / A29 rematches
def h_rematch(u, b):
    S.pvp_housekeeping()
    m = S.DB['matches'].get(b.get('match_id'))
    if not m or u['uid'] not in m['players'] or m['state'] != 'settled' or m.get('series'):
        raise S.ApiError('no_rematch', 'Only a finished duel can be rematched.')
    if m.get('rematch_id') or any(i.get('match') == m['id'] for i in S.DB['invites']):
        raise S.ApiError('already', 'A rematch for this duel is already on.')
    stake = S.to_int(b.get('stake'), m['stake']) if b.get('stake') is not None else int(m['stake'])
    kind = 'raised' if stake > m['stake'] else 'rematch'
    opp = [p for p in m['players'] if p != u['uid']][0]
    out = _rechallenge(u, _name(opp), m['game'], stake, {'v': 1, 'kind': kind, 'match': m['id'], 'rules': m.get('rules', [])}, b)
    out.update({'stake': stake, 'kind': kind, 'previous': int(m['stake'])})
    S.save()
    return out


def rematch_stake(b):
    """The stake a rematch call is about to escrow (for the wallet's fund check)."""
    m = S.DB['matches'].get(b.get('match_id')) or {}
    if b.get('stake') is not None:
        return S.to_int(b.get('stake'), 0)
    return int(m.get('stake', 0))


# ---------------------------------------------------------------- B21 dueling square
def open_view(o, uid, t=None):
    t = S.now() if t is None else t
    pot = 2 * o['stake']
    burn = int(pot * 0.05)
    return {'id': o['id'], 'by': _name(o['from']), 'game': o['game'], 'stake': o['stake'], 'mine': o['from'] == uid,
            'terms': terms_of(o), 'terms_hash': terms_hash(o), 'pot': pot, 'burn': burn, 'gross': pot - burn,
            'max_loss': o['stake'], 'expires_in': max(0, int(OPEN_TTL - (t - o['ts'])))}


def h_square(u, q):
    S.pvp_housekeeping()
    t = S.now()
    return {'ok': True, 'open': [open_view(o, u['uid'], t) for o in sorted(_square(), key=lambda o: o['ts'])]}


def h_open(u, b):
    S.pvp_housekeeping()
    game = b.get('game')
    stake = S.check_stake(u, game, b.get('stake'))
    if sum(1 for o in _square() if o['from'] == u['uid']) >= OPEN_PER_USER:
        raise S.ApiError('already_posted', 'You already have a challenge on the square.')
    busy = S.user_busy(u['uid'])
    if busy:
        raise S.ApiError(busy, 'Finish or cancel your current duel first.')
    S.move(S.U(u['uid']), 'escrow', stake, 'duel_stake', game)
    o = {'id': S.next_id('od'), 'from': u['uid'], 'to': None, 'game': game, 'stake': stake, 'ts': S.now(),
         'v': 1, 'kind': 'square', 'rules': []}
    _square().append(o)
    live_mark(u['uid'])
    S.save()
    return {'ok': True, 'open': open_view(o, u['uid'])}


def h_open_accept(u, b):
    S.pvp_housekeeping()
    o = next((x for x in _square() if x['id'] == b.get('id')), None)
    if not o:
        raise S.ApiError('invite_gone', 'Someone took that challenge, or it was withdrawn.')
    if o['from'] == u['uid']:
        raise S.ApiError('own_challenge', 'That is your own challenge.')
    if str(b.get('terms_hash') or '') != terms_hash(o):
        raise S.ApiError('terms_changed', 'Inspect the terms before you accept.')
    poster = S.DB['users'][o['from']]
    if o['stake'] > 0:
        S.require_seasoned(u, 'stake Emblems')
        S.require_practiced(u)
        S.ac_block(u, o['stake'])
        S.block_linked(u, poster, 'stake Emblems against')
    if u['balance'] < o['stake']:
        raise S.ApiError('insufficient_emblems', 'Not enough Emblems for that stake.')
    busy = S.user_busy(u['uid'])
    if busy:
        raise S.ApiError(busy, 'Finish or cancel your current duel first.')
    _square().remove(o)
    S.move(S.U(u['uid']), 'escrow', o['stake'], 'duel_stake', o['game'])
    m = S.create_match(o['from'], u['uid'], o['game'], o['stake'])
    m.update({'terms_hash': terms_hash(o), 'rules': list(o['rules']), 'kind': 'square'})
    live_mark(o['from'])
    S.save()
    return {'ok': True, 'status': 'matched', 'match': S.match_view(m, u['uid'])}


def h_open_cancel(u, b):
    o = next((x for x in _square() if x['id'] == b.get('id') and x['from'] == u['uid']), None)
    if not o:
        raise S.ApiError('invite_gone', 'That challenge is no longer on the square.')
    _square().remove(o)
    S.move('escrow', S.U(o['from']), o['stake'], 'invite_declined', o['id'])
    live_mark(u['uid'])
    S.save()
    return {'ok': True}


def live_mark(uid):
    """Show (or clear) the square banner over this player in town."""
    c = S.live_of(uid)
    if c is None:
        return
    with S.LIVE_LOCK:
        nb = 'square' if square_of(uid) else ('' if c.busy == 'square' else c.busy)
        if nb != c.busy:
            c.busy = nb
            c.ver['b'] += 1


def square_of(uid):
    """The open challenge a player has on the square (for the tag over them in town)."""
    o = next((x for x in _square() if x['from'] == uid), None)
    return {'game': o['game'], 'stake': o['stake']} if o else None


# ---------------------------------------------------------------- B27 rival records
def ruleset(m):
    r = sorted(m.get('rules', []))
    return m['game'] + ('|' + '+'.join(r) if r else '')


def _pair(a, b):
    return ':'.join(sorted((a, b)))


def record_match(m):
    if m.get('state') != 'settled' or len(m.get('players', [])) != 2:
        return False
    a, b = m['players']
    seasons = S.DB.setdefault('rivals', {}).setdefault(_pair(a, b), {})
    rec = seasons.setdefault(S.season_key(), {}).setdefault(ruleset(m), {'w': {}, 'd': 0, 'ids': []})
    if m['id'] in rec['ids']:
        return False                                      # a retried settle never counts twice
    res = m.get('result') or {}
    w = res.get('winner')
    if w:
        wid = next((p for p in m['players'] if _name(p) == w), None)
        if wid:
            rec['w'][wid] = rec['w'].get(wid, 0) + 1
    elif res.get('reason') == 'draw':
        rec['d'] += 1
    else:
        return False                                      # nobody played: no result to keep
    rec['ids'] = (rec['ids'] + [m['id']])[-RIVAL_IDS:]
    return True


def rival_record(uid, opp, season=None, rs=None):
    seasons = S.DB.get('rivals', {}).get(_pair(uid, opp), {})
    out = []
    for sk in sorted(seasons, reverse=True):
        if season and sk != season:
            continue
        for k, r in sorted(seasons[sk].items()):
            if rs and k != rs:
                continue
            g, _, rules = k.partition('|')
            out.append({'season': sk, 'ruleset': k, 'game': g, 'rules': rules.split('+') if rules else [],
                        'wins': r['w'].get(uid, 0), 'losses': r['w'].get(opp, 0), 'draws': r['d']})
    return out


def h_rival(u, q):
    name = (q.get('name') or [''])[0].strip().lower()
    opp = S.DB['names'].get(name)
    if not opp or opp == u['uid']:
        raise S.ApiError('player_not_found', 'No player with that name.')
    rows = rival_record(u['uid'], opp)
    tot = {k: sum(r[k] for r in rows) for k in ('wins', 'losses', 'draws')}
    return {'ok': True, 'vs': _name(opp), 'season': S.season_key(), 'records': rows, 'total': tot}


# ---------------------------------------------------------------- views
def _decorate_status(out, u):
    t = S.now()
    for lst in (out.get('invites', []), out.get('sent', [])):
        for x in lst:
            inv = _find(x.get('id'))
            if inv:
                x.update(invite_view(inv, t))
    for x in out.get('matches', []):
        m = S.DB['matches'].get(x.get('id'))
        if not m:
            continue
        opp = [p for p in m['players'] if p != u['uid']][0]
        r = rival_record(u['uid'], opp, S.season_key(), ruleset(m))
        x['record'] = r[0] if r else {'wins': 0, 'losses': 0, 'draws': 0}
        x['ruleset'] = ruleset(m)
        x['rematch_open'] = any(i.get('match') == m['id'] for i in S.DB['invites'])
        x['rematch_done'] = bool(m.get('rematch_id'))
        x['kind'] = m.get('kind', '')
    mine = next((o for o in _square() if o['from'] == u['uid']), None)
    out['square'] = open_view(mine, u['uid'], t) if mine else None
    out['square_n'] = len(_square())
    return out


def install(g):
    global S
    import sys
    S = sys.modules[g['__name__']]
    P, G = g['POST_AUTH'], g['GET_AUTH']
    P['/pvp/challenge'] = _wrap_challenge(P['/pvp/challenge'])
    P['/pvp/respond'] = _wrap_respond(P['/pvp/respond'])
    P.update({'/pvp/rematch': h_rematch, '/pvp/invite/edit': h_invite_edit, '/pvp/invite/cancel': h_invite_cancel,
              '/arena/open': h_open, '/arena/open/accept': h_open_accept, '/arena/open/cancel': h_open_cancel})
    G.update({'/arena/square': h_square, '/arena/rival': h_rival})

    for path in ('/pvp/status', '/arena/alerts'):
        prev = G[path]

        def view(u, q, prev=prev):
            return _decorate_status(prev(u, q), u)
        G[path] = view

    g['live_default_busy'] = lambda uid: 'square' if square_of(uid) else ''
    base_hk = g['pvp_housekeeping']

    def pvp_housekeeping():
        expire()
        base_hk()
    g['pvp_housekeeping'] = pvp_housekeeping

    base_settle = g['settle_match']

    def settle_match(m):
        base_settle(m)
        record_match(m)
    g['settle_match'] = settle_match
