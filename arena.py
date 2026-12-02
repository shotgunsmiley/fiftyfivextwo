"""1.8 phase 4: the arena queue (master prompt A21-A26).

A21 Queue occupancy  Who is waiting, by game and exact stake. You are never counted, and stale
                     tickets expire (refunded) before anything is counted.
A22 Mine while queued Your one queue ticket lives on the server, so it follows you from scene to
                     scene; profile_view carries it for the HUD chip. Mining and the match each
                     settle once (retry-safe routes).
A23 Match alerts     GET /arena/alerts: open invitations with their expiry, a match that is ready
                     for you, and your ticket. The phone polls it from any screen; an invitation
                     that expired while the app slept is simply gone (and refunded).
A24 Nearby stakes    When nobody waits at your stake, the next occupied stake up or down is
                     suggested. POST /arena/switch replaces the ticket in one step.
A25 Meetups          Arena meetups are stored in server time (epoch seconds); the phone shows its
                     own weekday and time.
A26 Wait estimates   Completed waits per game and stake (last 7 days, newest 25). The estimate is
                     the median with its sample count; under 3 samples it says so.

    GET  /arena/queues        {queues: {game: {stake: n}}, mine, suggest, estimates}
    GET  /arena/alerts        {invites, match_ready, ticket}
    POST /arena/switch {stake}
    GET  /arena/meetups       POST /arena/meetup {title, game, t}   POST /arena/meetup/cancel {id}
"""
S = None

WAIT_KEEP = 7 * 86400
WAIT_N = 25
MIN_SAMPLES = 3
READY_FOR = 120.0
MEETUP_MAX_AHEAD = 30 * 86400
MEETUPS_PER_USER = 3


def _waits():
    return S.DB.setdefault('queue_waits', {})


def record_wait(game, stake, secs, t=None):
    t = S.now() if t is None else t
    k = '%s:%d' % (game, stake)
    w = [x for x in _waits().get(k, []) if t - x[0] < WAIT_KEEP]
    w.append([t, round(float(secs), 1)])
    _waits()[k] = w[-WAIT_N:]


def estimate(game, stake, t=None):
    t = S.now() if t is None else t
    w = [x[1] for x in _waits().get('%s:%d' % (game, stake), []) if t - x[0] < WAIT_KEEP]
    if len(w) < MIN_SAMPLES:
        return {'samples': len(w), 'enough': False, 'text': 'Not enough recent matches to estimate'}
    w.sort()
    mid = w[len(w) // 2] if len(w) % 2 else (w[len(w) // 2 - 1] + w[len(w) // 2]) / 2.0
    return {'samples': len(w), 'enough': True, 'median_s': int(round(mid)),
            'text': 'About %s (from %d recent matches)' % (_dur(mid), len(w))}


def _dur(s):
    s = int(round(s))
    if s < 60:
        return '%d seconds' % max(1, s)
    return '%d minute%s' % (round(s / 60.0), '' if round(s / 60.0) == 1 else 's')


def occupancy(uid):
    S.pvp_housekeeping()                     # stale tickets expire first
    out = {}
    for q in S.DB['queue']:
        if q['uid'] == uid:
            continue
        g = out.setdefault(q['game'], {})
        g[str(q['stake'])] = g.get(str(q['stake']), 0) + 1
    return out


def ticket(uid):
    q = next((x for x in S.DB['queue'] if x['uid'] == uid), None)
    if not q:
        return None
    return {'game': q['game'], 'stake': q['stake'], 'waiting': int(S.now() - q['ts']),
            'expires_in': max(0, int(S.QUEUE_TTL - (S.now() - q['ts']))), 'estimate': estimate(q['game'], q['stake'])}


def suggest(uid, occ):
    t = ticket(uid)
    if not t:
        return None
    here = occ.get(t['game'], {})
    if here.get(str(t['stake'])):
        return None
    stakes = sorted(S.STAKES)
    i = stakes.index(t['stake']) if t['stake'] in stakes else -1
    for step in (1, -1, 2, -2):
        j = i + step
        if 0 <= j < len(stakes) and here.get(str(stakes[j])):
            return {'game': t['game'], 'stake': stakes[j], 'waiting': here[str(stakes[j])]}
    return None


def h_queues(u, q):
    occ = occupancy(u['uid'])
    est = {g: {str(s): estimate(g, s) for s in S.STAKES if s > 0} for g in S.GAMES}
    return {'ok': True, 'queues': occ, 'mine': ticket(u['uid']), 'suggest': suggest(u['uid'], occ), 'estimates': est,
            'stakes': S.STAKES}


def h_alerts(u, q):
    S.pvp_housekeeping()                     # an invitation that expired while the phone slept is gone now
    t = S.now()
    inv = [{'id': i['id'], 'from': S.DB['users'][i['from']]['username'], 'game': i['game'], 'stake': i['stake'],
            'expires_in': max(0, int(S.QUEUE_TTL - (t - i['ts'])))}
           for i in S.DB['invites'] if i['to'] == u['uid']]
    ready = None
    for m in sorted(S.DB['matches'].values(), key=lambda m: -m['created']):
        if t - m['created'] > READY_FOR:
            break
        if u['uid'] in m['players'] and m['state'] == 'active' and u['uid'] not in m['subs']:
            other = [p for p in m['players'] if p != u['uid']][0]
            ready = {'id': m['id'], 'game': m['game'], 'stake': m['stake'], 'vs': S.DB['users'][other]['username'],
                     'left': max(0, int(m['deadline'] - t))}
            break
    return {'ok': True, 'invites': inv, 'match_ready': ready, 'ticket': ticket(u['uid'])}


def h_switch(u, b):
    t = ticket(u['uid'])
    if not t:
        raise S.ApiError('not_queued', 'You are not in a queue.')
    stake = S.to_int(b.get('stake'), -1)
    if stake == t['stake']:
        return {'ok': True, 'status': 'waiting', 'ticket': t}
    S.POST_AUTH['/pvp/cancel'](u, {})
    try:
        out = S.POST_AUTH['/pvp/queue'](u, {'game': t['game'], 'stake': stake})
    except S.ApiError:
        S.POST_AUTH['/pvp/queue'](u, {'game': t['game'], 'stake': t['stake']})     # keep the old ticket
        raise
    out['replaced'] = t['stake']
    out['ticket'] = ticket(u['uid'])
    return out


# ---------------------------------------------------------------- meetups (A25)
def clean(text):
    import re
    for bad in S.BAD_WORDS:
        text = re.sub(r'(?i)\b' + re.escape(bad) + r'\b', '***', text)
    return text


def _meetups(t=None):
    t = S.now() if t is None else t
    m = S.DB.setdefault('meetups', [])
    m[:] = [x for x in m if x['t'] > t - 3600]
    return m


def meetup_view(x):
    return {'id': x['id'], 'title': x['title'], 'game': x['game'], 't': int(x['t']), 'by': x['by_name'],
            'going': len(x['going'])}


def h_meetups(u, q):
    return {'ok': True, 'meetups': [dict(meetup_view(x), me=u['uid'] in x['going']) for x in sorted(_meetups(), key=lambda x: x['t'])],
            'now': int(S.now())}


def h_meetup(u, b):
    t = S.now()
    when = S.to_int(b.get('t'), 0)
    if not (t + 300 <= when <= t + MEETUP_MAX_AHEAD):
        raise S.ApiError('bad_time', 'Pick a time between 5 minutes and 30 days from now.')
    game = str(b.get('game', ''))
    if game not in S.GAMES:
        raise S.ApiError('bad_game')
    title = ' '.join(str(b.get('title', '')).split())[:40] or 'Arena meetup'
    title = clean(title) or 'Arena meetup'
    mine = [x for x in _meetups(t) if x['by'] == u['uid']]
    if len(mine) >= MEETUPS_PER_USER:
        raise S.ApiError('too_many', 'You already have %d meetups planned.' % MEETUPS_PER_USER)
    x = {'id': S.next_id('mu'), 'title': title, 'game': game, 't': int(when), 'by': u['uid'], 'by_name': u['username'],
         'going': [u['uid']]}
    _meetups(t).append(x)
    S.save()
    return {'ok': True, 'meetup': meetup_view(x)}


def h_meetup_join(u, b):
    x = next((x for x in _meetups() if x['id'] == b.get('id')), None)
    if not x:
        raise S.ApiError('no_meetup', 'That meetup is over.')
    if b.get('leave'):
        if u['uid'] in x['going'] and u['uid'] != x['by']:
            x['going'].remove(u['uid'])
    elif u['uid'] not in x['going']:
        x['going'].append(u['uid'])
    S.save()
    return {'ok': True, 'meetup': meetup_view(x)}


def h_meetup_cancel(u, b):
    m = _meetups()
    x = next((x for x in m if x['id'] == b.get('id') and x['by'] == u['uid']), None)
    if not x:
        raise S.ApiError('no_meetup', 'Only the host can cancel a meetup.')
    m.remove(x)
    S.save()
    return {'ok': True}


# ---------------------------------------------------------------- hooks
def install(g):
    global S
    import sys
    S = sys.modules[g['__name__']]
    P = g['POST_AUTH']
    inner = P['/pvp/queue']

    def h_queue(u, b):
        before = {q['uid']: q for q in S.DB['queue']}
        out = inner(u, b)
        if isinstance(out, dict) and out.get('status') == 'matched':
            gone = [q for uid, q in before.items() if uid != u['uid'] and q not in S.DB['queue']]
            for q in gone:
                record_wait(q['game'], q['stake'], S.now() - q['ts'])
        if isinstance(out, dict) and out.get('status') == 'waiting':
            out['ticket'] = ticket(u['uid'])
        return out
    h_queue.__name__ = 'handler'
    P['/pvp/queue'] = h_queue
    g['GET_AUTH'].update({'/arena/queues': h_queues, '/arena/alerts': h_alerts, '/arena/meetups': h_meetups})
    P.update({'/arena/switch': h_switch, '/arena/meetup': h_meetup, '/arena/meetup/join': h_meetup_join,
              '/arena/meetup/cancel': h_meetup_cancel})
    prev_pv = g['profile_view']

    def profile_view(u, full=True):
        out = prev_pv(u, full)
        if isinstance(out, dict) and full:
            out['ticket'] = ticket(u['uid'])          # A22: the HUD chip follows you everywhere
        return out
    g['profile_view'] = profile_view
