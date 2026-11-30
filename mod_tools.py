"""fiftyfiveXtwo moderator tools.

Who is a moderator: usernames listed in FIFTYFIVEXTWO_MODS on the server (comma separated),
plus any added later with the admin token (POST /admin/mods). Nobody can become a moderator
from inside the app.

What a moderator can do: mute, kick, ban (and undo them), delete a chat line, post an
announcement, look a player up, read player reports and the mod log.
What a moderator can NOT do: create, move or take Emblems or items. No tool here touches a balance.
Every action is written to the mod log and to the tamper-evident audit log.
"""
import time

S = None

MUTE_CHOICES = {'10m': 600, '1h': 3600, '24h': 86400, '7d': 7 * 86400, 'perm': 0}
BAN_CHOICES = {'1d': 86400, '7d': 7 * 86400, '30d': 30 * 86400, 'perm': 0}
REPORT_REASONS = ('cheating', 'abuse', 'spam', 'name', 'other')
LOG_CAP = 2000
REPORT_CAP = 1000


class _NS(object):
    def __init__(self, g):
        object.__setattr__(self, '_g', g)

    def __getattr__(self, k):
        try:
            return self._g[k]
        except KeyError:
            raise AttributeError(k)

    def __setattr__(self, k, v):
        self._g[k] = v


def M():
    d = S.DB.setdefault('mod', {})
    d.setdefault('mods', [])          # added with the admin token (lower-case usernames)
    d.setdefault('log', [])
    d.setdefault('reports', [])
    d.setdefault('announce', None)
    return d


def env_mods():
    raw = S.os.environ.get('FIFTYFIVEXTWO_MODS', '')
    return {x.strip().lower() for x in raw.split(',') if x.strip()}


def is_mod(u):
    if not u:
        return False
    n = str(u.get('username', '')).lower()
    return n in env_mods() or n in M()['mods']


def _need_mod(u):
    if not is_mod(u):
        raise S.ApiError('not_found', 'Unknown address.', 404)


def _target(b):
    name = str(b.get('name', '')).strip().lower()[:40]
    uid = S.DB['names'].get(name)
    x = S.DB['users'].get(uid) if uid else None
    if not x:
        raise S.ApiError('no_player', 'No player by that name.', 404)
    return x


def _guard(u, x):
    if x['uid'] == u['uid']:
        raise S.ApiError('not_yourself', 'You cannot do that to yourself.')
    if is_mod(x):
        raise S.ApiError('is_mod', 'You cannot do that to another moderator.', 403)


def _until(choice, table):
    if choice not in table:
        raise S.ApiError('bad_length', 'Pick one of: ' + ', '.join(table))
    secs = table[choice]
    return 0 if secs == 0 else S.now() + secs


def _log(u, action, x=None, detail=''):
    e = {'t': round(S.now(), 1), 'mod': u['username'], 'action': action,
         'who': x['username'] if x else '', 'detail': str(detail or '')[:200]}
    lg = M()['log']
    lg.append(e)
    if len(lg) > LOG_CAP:
        del lg[:len(lg) - LOG_CAP]
    try:
        S.audit('mod_' + action, actor='mod:' + u['username'], uid=x['uid'] if x else '',
                after={'detail': e['detail']}, reason=e['detail'])
    except Exception:
        S.traceback.print_exc()
    S.save()
    return e


def mute_left(x):
    m = (x or {}).get('muted')
    if not m:
        return 0
    if m.get('until', 0) == 0:
        return -1                      # permanent
    left = m['until'] - S.now()
    if left <= 0:
        x.pop('muted', None)
        return 0
    return left


def ban_of(x):
    bn = (x or {}).get('banned')
    if not bn:
        return None
    if bn.get('until', 0) and bn['until'] <= S.now():
        x.pop('banned', None)
        return None
    return bn


def _left_text(secs):
    if secs < 0:
        return 'for good'
    if secs >= 86400:
        return 'for %d more day%s' % (round(secs / 86400.0), '' if round(secs / 86400.0) == 1 else 's')
    if secs >= 3600:
        return 'for %d more hour%s' % (round(secs / 3600.0), '' if round(secs / 3600.0) == 1 else 's')
    return 'for %d more minute%s' % (max(1, round(secs / 60.0)), '' if round(secs / 60.0) == 1 else 's')


def ban_message(bn):
    left = -1 if not bn.get('until') else bn['until'] - S.now()
    why = (' Reason: %s.' % bn['reason']) if bn.get('reason') else ''
    return 'This account is banned %s.%s' % (_left_text(left), why)


def _end_sessions(uid):
    S.DB['sessions'] = {k: v for k, v in S.DB['sessions'].items() if v.get('uid') != uid}


def _drop_live(uid, why):
    c = S.live_of(uid)
    if c is not None:
        S.live_drop(c, why)


# ---------------------------------------------------------------- actions
def h_mute(u, b):
    _need_mod(u)
    x = _target(b)
    _guard(u, x)
    length = str(b.get('length', '1h'))
    x['muted'] = {'until': _until(length, MUTE_CHOICES), 'by': u['username'], 'reason': str(b.get('reason', ''))[:120]}
    _log(u, 'mute', x, '%s %s' % (length, x['muted']['reason']))
    return {'ok': True, 'muted': x['username'], 'length': length}


def h_unmute(u, b):
    _need_mod(u)
    x = _target(b)
    x.pop('muted', None)
    _log(u, 'unmute', x)
    return {'ok': True}


def h_kick(u, b):
    _need_mod(u)
    x = _target(b)
    _guard(u, x)
    _drop_live(x['uid'], 'kicked')
    _end_sessions(x['uid'])
    _log(u, 'kick', x, str(b.get('reason', ''))[:120])
    return {'ok': True}


def h_ban(u, b):
    _need_mod(u)
    x = _target(b)
    _guard(u, x)
    length = str(b.get('length', '1d'))
    reason = str(b.get('reason', '')).strip()[:120]
    if not reason:
        raise S.ApiError('reason_needed', 'Say why, so the player knows.')
    x['banned'] = {'until': _until(length, BAN_CHOICES), 'by': u['username'], 'reason': reason, 't': S.now()}
    _drop_live(x['uid'], 'banned')
    _end_sessions(x['uid'])
    _log(u, 'ban', x, '%s %s' % (length, reason))
    return {'ok': True, 'banned': x['username'], 'length': length}


def h_unban(u, b):
    _need_mod(u)
    x = _target(b)
    x.pop('banned', None)
    _log(u, 'unban', x, str(b.get('reason', ''))[:120])
    return {'ok': True}


def h_delete_chat(u, b):
    _need_mod(u)
    mid = str(b.get('id', ''))
    for i, m in enumerate(S.DB['messages']):
        if m.get('id') == mid:
            gone = S.DB['messages'].pop(i)
            x = S.DB['users'].get(S.DB['names'].get(str(gone.get('from', '')).lower(), ''))
            _log(u, 'delete_chat', x, gone.get('text', '')[:120])
            return {'ok': True}
    raise S.ApiError('no_message', 'That message is already gone.', 404)


def h_announce(u, b):
    _need_mod(u)
    text = str(b.get('text', '')).strip()[:200]
    if not text:
        raise S.ApiError('empty', 'Write the announcement first.')
    mins = max(5, min(24 * 60, S.to_int(b.get('minutes'), 60)))
    M()['announce'] = {'text': text, 'by': u['username'], 't': S.now(), 'until': S.now() + mins * 60}
    for w in S.WORLDS:
        S.DB['messages'].append({'id': S.next_id('x'), 'channel': 'lobby_w%d' % w, 'from': 'fiftyfiveXtwo', 'level': 0,
                                 'crew': '', 'text': 'ANNOUNCEMENT: ' + text, 't': S.now(), 'announce': True})
    S.DB['messages'] = S.DB['messages'][-3000:]
    _log(u, 'announce', None, text)
    return {'ok': True, 'announce': M()['announce']}


def h_announce_clear(u, b):
    _need_mod(u)
    M()['announce'] = None
    _log(u, 'announce_clear')
    return {'ok': True}


def announce_now():
    a = M().get('announce')
    if a and a.get('until', 0) > S.now():
        return {'text': a['text'], 'until': a['until']}
    return None


# ---------------------------------------------------------------- reads
def h_lookup(u, q):
    _need_mod(u)
    x = _target({'name': q.get('name', [''])[0]})
    lc = S.live_of(x['uid'])
    m = mute_left(x)
    bn = ban_of(x)
    chats = [{'id': c['id'], 'text': c.get('text', ''), 't': c.get('t', 0)} for c in S.DB['messages']
             if c.get('from') == x['username']][-10:]
    reps = [r for r in M()['reports'] if r['who'] == x['username']][-10:]
    return {'ok': True, 'player': {
        'username': x['username'], 'level': S.level_for(x['xp']), 'created': x.get('created', 0),
        'last_seen': x.get('last_seen', 0), 'online': lc is not None, 'world': lc.world if lc else None,
        'emblems': S._bal_get(S.U(x['uid'])), 'flagged': bool(x.get('flagged')),
        'muted': (m != 0), 'mute_left': m, 'banned': bn is not None, 'ban': bn, 'is_mod': is_mod(x),
        'recent_chat': chats, 'reports': reps}}


def h_log(u, q):
    _need_mod(u)
    return {'ok': True, 'log': list(reversed(M()['log'][-100:]))}


def h_reports(u, q):
    _need_mod(u)
    show = str(q.get('show', ['open'])[0])
    rows = [r for r in M()['reports'] if show == 'all' or not r.get('closed')]
    return {'ok': True, 'reports': list(reversed(rows[-100:]))}


def h_report_close(u, b):
    _need_mod(u)
    rid = str(b.get('id', ''))
    for r in M()['reports']:
        if r['id'] == rid:
            r['closed'] = {'by': u['username'], 't': S.now(), 'note': str(b.get('note', ''))[:120]}
            x = S.DB['users'].get(S.DB['names'].get(r['who'].lower(), ''))
            _log(u, 'report_close', x, r['closed']['note'])
            return {'ok': True}
    raise S.ApiError('no_report', 'No report with that id.', 404)


def h_mod_me(u, q):
    _need_mod(u)
    open_n = sum(1 for r in M()['reports'] if not r.get('closed'))
    return {'ok': True, 'mod': True, 'open_reports': open_n, 'announce': announce_now(),
            'mute_choices': list(MUTE_CHOICES), 'ban_choices': list(BAN_CHOICES)}


# ---------------------------------------------------------------- any player: report someone
def h_report(u, b):
    x = _target(b)
    if x['uid'] == u['uid']:
        raise S.ApiError('not_yourself', 'You cannot report yourself.')
    reason = str(b.get('reason', 'other'))
    if reason not in REPORT_REASONS:
        reason = 'other'
    recent = [r for r in M()['reports'] if r['from'] == u['username'] and S.now() - r['t'] < 3600]
    if len(recent) >= 5:
        raise S.ApiError('slow_mode', 'You have sent a lot of reports. A moderator will look at them soon.', 429)
    if any(r['who'] == x['username'] and not r.get('closed') for r in recent):
        return {'ok': True, 'already': True}
    r = {'id': S.next_id('r'), 't': S.now(), 'from': u['username'], 'who': x['username'], 'reason': reason,
         'note': str(b.get('note', '')).strip()[:200]}
    reps = M()['reports']
    reps.append(r)
    if len(reps) > REPORT_CAP:
        del reps[:len(reps) - REPORT_CAP]
    S.save()
    return {'ok': True}


# ---------------------------------------------------------------- admin (token): add or remove a mod
def h_admin_mods(b, ip):
    name = str(b.get('name', '')).strip().lower()
    if not name or name not in S.DB['names']:
        raise S.ApiError('no_player', 'No player by that name.', 404)
    mods = M()['mods']
    if b.get('remove'):
        if name in mods:
            mods.remove(name)
        S.audit('mod_removed', actor='admin', uid=S.DB['names'][name], reason=name, ip=ip)
    elif name not in mods:
        mods.append(name)
        S.audit('mod_added', actor='admin', uid=S.DB['names'][name], reason=name, ip=ip)
    S.save()
    return {'ok': True, 'mods': sorted(env_mods() | set(mods))}


# ---------------------------------------------------------------- hooks into the game
def _session_wrap(fn):
    def session_user(token):
        u = fn(token)
        if u is not None and ban_of(u):
            return None
        return u
    return session_user


def _login_wrap(fn):
    def h_login(b, ip):
        uid = S.DB['names'].get(str(b.get('username', '')).strip().lower())
        x = S.DB['users'].get(uid) if uid else None
        out = fn(b, ip)
        bn = ban_of(x) if x else None
        if bn:
            _end_sessions(x['uid'])
            raise S.ApiError('banned', ban_message(bn), 403)
        return out
    return h_login


def _chat_wrap(fn):
    def h_send(u, b):
        left = mute_left(u)
        if left:
            raise S.ApiError('muted', 'A moderator muted you %s.' % _left_text(left), 403)
        return fn(u, b)
    return h_send


def _me_wrap(fn):
    def h_me(u, q):
        out = fn(u, q)
        if is_mod(u):
            out['mod'] = True
        a = announce_now()
        if a:
            out['announce'] = a
        left = mute_left(u)
        if left:
            out['muted'] = _left_text(left)
        return out
    return h_me


def _player_wrap(fn):
    def h_player(u, q):
        out = fn(u, q)
        if is_mod(u) and out.get('player'):
            x = S.DB['users'].get(S.DB['names'].get(out['player']['username'].lower(), ''))
            out['player']['mod_view'] = {'muted': bool(mute_left(x)), 'banned': ban_of(x) is not None, 'is_mod': is_mod(x)}
        if out.get('player'):
            x = S.DB['users'].get(S.DB['names'].get(out['player']['username'].lower(), ''))
            out['player']['staff'] = is_mod(x)
        return out
    return h_player


def install(g):
    global S
    S = _NS(g)
    M()
    S.is_mod = is_mod
    S.session_user = _session_wrap(S.session_user)
    S.POST_PUBLIC['/auth/login'] = _login_wrap(S.POST_PUBLIC['/auth/login'])
    S.POST_AUTH['/chat/send'] = _chat_wrap(S.POST_AUTH['/chat/send'])
    S.GET_AUTH['/me'] = _me_wrap(S.GET_AUTH['/me'])
    if '/player' in S.GET_AUTH:
        S.GET_AUTH['/player'] = _player_wrap(S.GET_AUTH['/player'])
    S.GET_AUTH.update({'/mod/me': h_mod_me, '/mod/lookup': h_lookup, '/mod/log': h_log, '/mod/reports': h_reports})
    S.POST_AUTH.update({'/mod/mute': h_mute, '/mod/unmute': h_unmute, '/mod/kick': h_kick, '/mod/ban': h_ban,
                        '/mod/unban': h_unban, '/mod/chat/delete': h_delete_chat, '/mod/announce': h_announce,
                        '/mod/announce/clear': h_announce_clear, '/mod/report/close': h_report_close,
                        '/report': h_report})
    S.POST_ADMIN['/admin/mods'] = h_admin_mods
