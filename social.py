"""1.8 phase 4: friends, rivals, spectators and the private diary (master prompt A46-A50).

A46 Friends in arena   The friends list says when a friend is in the arena: queued (game and stake),
                       in a duel, or with a challenge on the square. Only while their session is
                       fresh (seen in the last 5 minutes), and never when they set ARENA PRESENCE to
                       HIDDEN (then they look like any friend in town).
A47 Rivalry notices    Rivals (3 or more duels between them) can schedule a rivalry match. It is
                       published to the town notices in server time; tapping one shows the details
                       and the record in the phone's own time.
A48 Spectator access   WATCH from town lists live duels. A viewer joins only the viewers, never the
                       stake pool: they cannot play, submit or forfeit, and settlement pays players only.
A49 Personal diary     Optional writing after a session, with a private timeline of your own visits,
                       runs and duels. Nobody else can read it.
A50 Selected feedback  Pick diary entries, preview the exact copy, then confirm it by its hash; only
                       that copy is shared. Every other entry stays private.

    GET /arena/friends   POST /arena/presence {hidden}
    POST /arena/rivalry {name, game, t}   POST /arena/rivalry/cancel {id}   GET /town/notices
    GET /arena/watch     POST /arena/watch/join {id}   POST /arena/watch/leave {id}
    GET /diary           POST /diary {text, mood}      POST /diary/delete {id}
    POST /diary/feedback/preview {ids}   POST /diary/feedback {ids, copy_hash}   GET /diary/feedback
"""
import hashlib
import json

S = None

FRESH = 300.0
RIVAL_MIN = 3
RIVALRY_AHEAD = 14 * 86400
RIVALRIES_PER_USER = 2
VIEW_TTL = 120.0
DIARY_MAX = 200
DIARY_LEN = 600
MOODS = ('', 'great', 'good', 'meh', 'rough')
FEEDBACK_MAX_ENTRIES = 5


def _user(name):
    uid = S.DB['names'].get(str(name or '').strip().lower())
    return S.DB['users'].get(uid) if uid else None


# ---------------------------------------------------------------- A46
def arena_presence(f, t=None):
    """What a friend is doing in the arena, or None (hidden, stale or not there)."""
    t = S.now() if t is None else t
    if f.get('arena_hidden'):
        return None
    if t - max(f.get('last_seen', 0), f.get('activity', {}).get('t', 0)) > FRESH:
        return None
    q = next((x for x in S.DB['queue'] if x['uid'] == f['uid']), None)
    if q:
        return {'state': 'queued', 'game': q['game'], 'stake': q['stake'], 'text': 'queued for %s at %d' % (q['game'], q['stake'])}
    for m in S.DB['matches'].values():
        if m['state'] == 'active' and f['uid'] in m['players']:
            return {'state': 'dueling', 'game': m['game'], 'stake': m['stake'], 'match': m['id'],
                    'text': 'in a %s duel' % m['game']}
    o = S.duels.square_of(f['uid'])
    if o:
        return {'state': 'square', 'game': o['game'], 'stake': o['stake'], 'text': 'challenge on the square: %s for %d' % (o['game'], o['stake'])}
    a = f.get('activity', {})
    if a.get('what') == 'arena' and t - a.get('t', 0) < 120:
        return {'state': 'arena', 'text': 'in the arena'}
    return None


def h_arena_friends(u, q):
    t = S.now()
    out = []
    for fid in S.friends_of(u['uid']):
        f = S.DB['users'].get(fid)
        p = arena_presence(f, t) if f else None
        if p:
            out.append(dict(p, username=f['username']))
    return {'ok': True, 'friends': out, 'hidden': bool(u.get('arena_hidden'))}


def h_presence(u, b):
    u['arena_hidden'] = bool(b.get('hidden'))
    S.save()
    return {'ok': True, 'hidden': u['arena_hidden']}


# ---------------------------------------------------------------- A47
def _rivalries(t=None):
    t = S.now() if t is None else t
    r = S.DB.setdefault('rivalries', [])
    r[:] = [x for x in r if x['t'] > t - 3600]
    return r


def rivalry_view(x, uid=None):
    a, b = (S.DB['users'].get(p, {}).get('username', '?') for p in x['players'])
    rec = S.duels.rival_record(x['players'][0], x['players'][1])
    tot = {k: sum(r[k] for r in rec) for k in ('wins', 'losses', 'draws')}
    return {'id': x['id'], 'kind': 'rivalry', 'a': a, 'b': b, 'game': x['game'], 't': int(x['t']),
            'title': '%s vs %s' % (a, b), 'record': '%s %d - %d %s (%d drawn)' % (a, tot['wins'], tot['losses'], b, tot['draws']),
            'mine': uid in x['players'] if uid else False}


def h_rivalry(u, b):
    t = S.now()
    opp = _user(b.get('name'))
    if not opp or opp['uid'] == u['uid']:
        raise S.ApiError('player_not_found', 'No player with that name.')
    rec = S.duels.rival_record(u['uid'], opp['uid'])
    if sum(r['wins'] + r['losses'] + r['draws'] for r in rec) < RIVAL_MIN:
        raise S.ApiError('not_rivals', 'Play %d duels against each other first.' % RIVAL_MIN)
    game = str(b.get('game', ''))
    if game not in S.GAMES:
        raise S.ApiError('bad_game')
    when = S.to_int(b.get('t'), 0)
    if not (t + 300 <= when <= t + RIVALRY_AHEAD):
        raise S.ApiError('bad_time', 'Pick a time between 5 minutes and 14 days from now.')
    if sum(1 for x in _rivalries(t) if x['by'] == u['uid']) >= RIVALRIES_PER_USER:
        raise S.ApiError('too_many', 'You already have %d rivalry matches planned.' % RIVALRIES_PER_USER)
    x = {'id': S.next_id('rv'), 'players': [u['uid'], opp['uid']], 'by': u['uid'], 'game': game, 't': int(when)}
    _rivalries(t).append(x)
    S.save()
    return {'ok': True, 'rivalry': rivalry_view(x, u['uid'])}


def h_rivalry_cancel(u, b):
    r = _rivalries()
    x = next((x for x in r if x['id'] == b.get('id') and u['uid'] in x['players']), None)
    if not x:
        raise S.ApiError('no_rivalry', 'That rivalry match is not planned.')
    r.remove(x)
    S.save()
    return {'ok': True}


def h_notices(u, q):
    t = S.now()
    out = [rivalry_view(x, u['uid']) for x in _rivalries(t)]
    for m in S.arena._meetups(t):
        out.append(dict(S.arena.meetup_view(m), kind='meetup'))
    out.sort(key=lambda x: x['t'])
    return {'ok': True, 'notices': out[:20], 'now': int(t)}


# ---------------------------------------------------------------- A48
def _viewers(mid):
    v = S.DB.setdefault('viewers', {}).setdefault(mid, {})
    t = S.now()
    for k in [k for k, ts in v.items() if t - ts > VIEW_TTL]:
        del v[k]
    return v


def h_watch(u, q):
    S.pvp_housekeeping()
    live = [m for m in sorted(S.DB['matches'].values(), key=lambda m: -m['created']) if m['state'] == 'active'][:20]
    out = []
    for m in live:
        a, b = (S.DB['users'].get(p, {}).get('username', '?') for p in m['players'])
        out.append({'id': m['id'], 'game': m['game'], 'stake': m['stake'], 'a': a, 'b': b, 'played': len(m['subs']),
                    'viewers': len(_viewers(m['id'])), 'playing': u['uid'] in m['players']})
    return {'ok': True, 'live': out}


def h_watch_join(u, b):
    m = S.DB['matches'].get(b.get('id'))
    if not m:
        raise S.ApiError('no_match', 'That duel is over.')
    if u['uid'] in m['players']:
        raise S.ApiError('playing', 'You are in this duel: play it instead of watching.')
    _viewers(m['id'])[u['uid']] = S.now()
    S.act(u, 'arena')
    return {'ok': True, 'viewing': m['id'], 'viewers': len(_viewers(m['id'])), 'state': m['state']}


def h_watch_leave(u, b):
    _viewers(str(b.get('id', ''))).pop(u['uid'], None)
    return {'ok': True}


def _spectator_guard(inner):
    """Viewers are never contestants: any play route on a duel you are not in is refused."""
    def h(u, b):
        m = S.DB['matches'].get(b.get('match_id'))
        if m and u['uid'] not in m['players']:
            raise S.ApiError('spectator', 'You are watching this duel, not playing it.')
        return inner(u, b)
    h.__name__ = 'handler'
    return h


# ---------------------------------------------------------------- A49 / A50
def D(u):
    return u.setdefault('diary', {'entries': [], 'shared': []})


def h_diary(u, q):
    d = D(u)
    tl = []
    lp = u.get('loop', {})
    for r in lp.get('visits', []):
        tl.append({'kind': 'visit', 't': 0, 'text': 'Mining visit: %s, %d strikes, %d veins' % (r['time'], r['strikes'], r['veins'])})
    for m in sorted([m for m in S.DB['matches'].values() if u['uid'] in m['players'] and m['state'] == 'settled'],
                    key=lambda m: -m['created'])[:10]:
        w = (m.get('result') or {}).get('winner')
        opp = [S.DB['users'].get(p, {}).get('username', '?') for p in m['players'] if p != u['uid']][0]
        res = 'won' if w == u['username'] else ('drew' if not w else 'lost')
        tl.append({'kind': 'duel', 't': int(m['created']), 'text': 'Duel vs %s (%s, %d): %s' % (opp, m['game'], m['stake'], res)})
    return {'ok': True, 'entries': list(reversed(d['entries'])), 'timeline': tl, 'shared': d['shared'][-10:]}


def h_diary_write(u, b):
    text = ' '.join(str(b.get('text', '')).split())[:DIARY_LEN]
    if not text:
        raise S.ApiError('empty', 'Write something first.')
    mood = str(b.get('mood', ''))
    if mood not in MOODS:
        mood = ''
    d = D(u)
    e = {'id': S.next_id('dy'), 't': int(S.now()), 'text': text, 'mood': mood}
    d['entries'] = (d['entries'] + [e])[-DIARY_MAX:]
    S.save()
    return {'ok': True, 'entry': e}


def h_diary_delete(u, b):
    d = D(u)
    n = len(d['entries'])
    d['entries'] = [e for e in d['entries'] if e['id'] != b.get('id')]
    if len(d['entries']) == n:
        raise S.ApiError('no_entry')
    S.save()
    return {'ok': True}


def _copy(u, ids):
    ids = [str(i) for i in (ids or [])][:FEEDBACK_MAX_ENTRIES]
    mine = {e['id']: e for e in D(u)['entries']}
    pick = [mine[i] for i in ids if i in mine]
    if not pick or len(pick) != len(ids):
        raise S.ApiError('bad_selection', 'Pick between 1 and %d of your own entries.' % FEEDBACK_MAX_ENTRIES)
    copy = [{'t': e['t'], 'text': e['text'], 'mood': e['mood']} for e in pick]
    h = hashlib.sha256(json.dumps(copy, sort_keys=True).encode()).hexdigest()[:12]
    return copy, h


def h_feedback_preview(u, b):
    copy, h = _copy(u, b.get('ids'))
    return {'ok': True, 'copy': copy, 'copy_hash': h, 'from': u['username']}


def h_feedback(u, b):
    copy, h = _copy(u, b.get('ids'))
    if str(b.get('copy_hash', '')) != h:
        raise S.ApiError('copy_changed', 'Preview again: the selection or the entries changed.')
    fb = S.DB.setdefault('feedback', [])
    if any(f['uid'] == u['uid'] and f['hash'] == h for f in fb):
        return {'ok': True, 'already': True, 'copy_hash': h}
    fb.append({'id': S.next_id('fb'), 'uid': u['uid'], 'from': u['username'], 't': int(S.now()), 'copy': copy, 'hash': h})
    del fb[:-1000]
    D(u)['shared'].append({'t': int(S.now()), 'hash': h, 'n': len(copy)})
    S.save()
    return {'ok': True, 'copy_hash': h, 'shared': len(copy)}


def h_feedback_mine(u, q):
    return {'ok': True, 'sent': [f for f in S.DB.get('feedback', []) if f['uid'] == u['uid']][-10:]}


# ---------------------------------------------------------------- hooks
def install(g):
    global S
    import sys
    S = sys.modules[g['__name__']]
    P, G = g['POST_AUTH'], g['GET_AUTH']
    for r in ('/pvp/play', '/pvp/submit', '/pvp/forfeit'):
        if r in P:
            P[r] = _spectator_guard(P[r])
    P.update({'/arena/presence': h_presence, '/arena/rivalry': h_rivalry, '/arena/rivalry/cancel': h_rivalry_cancel,
              '/arena/watch/join': h_watch_join, '/arena/watch/leave': h_watch_leave, '/diary': h_diary_write,
              '/diary/delete': h_diary_delete, '/diary/feedback/preview': h_feedback_preview, '/diary/feedback': h_feedback})
    G.update({'/arena/friends': h_arena_friends, '/town/notices': h_notices, '/arena/watch': h_watch, '/diary': h_diary,
              '/diary/feedback': h_feedback_mine})
    prev = G['/friends']

    def h_friends(u, q):
        out = prev(u, q)
        t = S.now()
        for f in out.get('friends', []):
            x = _user(f.get('username'))
            p = arena_presence(x, t) if x else None
            f['arena'] = p['text'] if p else None
        return out
    G['/friends'] = h_friends
