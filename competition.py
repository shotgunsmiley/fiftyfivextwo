"""1.8 phase 4: ranked seasons, divisions, team duels, crew cups, championships, flower tables and
free leagues (master prompt B22-B26, B28-B30).

B22 Ranked seasons    Queue duels are ranked. Each season (calendar month) keeps its own rating per
                      game, starting at 1000. Ranked play uses the server's standard kit profile: gear
                      never changes a score, and what you wear (cosmetics) is left exactly as it was.
B23 Divisions         Bronze, Silver, Gold and Diamond by season rating. The queue matches inside your
                      division first; after 45 s a waiting ticket also takes the next division, after
                      90 s anyone (low-population fallback). The ticket says when the search widened.
B24 Doubles           2 v 2. The lead plays Quickdraw and the anchor plays Rune Sequence: two different
                      jobs. All four press READY, then both legs open at the same moment. A player who
                      does not play scores 0 for their leg ("did not play"); a team with nobody playing
                      loses; nobody at all is a no contest. Legs won decide; 1-1 goes to the bigger margin.
B25 Relay duels       2 v 2 in one game, leg 1 then leg 2. Scores add up across the legs, so a team can
                      lose a leg and still win the relay.
B26 Crew tournaments  A crew officer publishes a cup: game, rules preset, entry terms (free; crew only or
                      open) and size 4 or 8. The bracket fills empty places with byes; a player who does
                      not play loses; if neither plays the higher seed goes through; the final crowns it.
B28 Live championships Every duel keeps an ordered list of snapshots (started, finished, result) without
                      the scores until it settles. Cup finals and team duels are listed as championships;
                      a viewer who joins late gets every snapshot so far and can never act.
B29 Flower tables     Named tables with 4 seats in the Flower Garden. Your seat and presence are kept on
                      the server; flower rounds played while seated carry the table; leaving frees the
                      seat and every settled receipt stays as it was.
B30 Unstaked leagues  Free (stake 0) duels earn league points each season: 3 for a win, 1 for a draw. At
                      the turn of the season the top three get a cosmetic title. Nothing is ever staked.

    GET /season   GET /league
    POST /team/create {mode, game?}  POST /team/join {id, side}  POST /team/ready {id}  POST /team/leave {id}
    GET  /team?id=   GET /teams
    POST /cup/create {name, game, preset, size, open}  POST /cup/join {id}  POST /cup/start {id}  GET /cups  GET /cup?id=
    GET  /champ/live   GET /champ/feed?id=&after=
    GET  /flowers/tables   POST /flowers/table/sit {table, seat}   POST /flowers/table/leave
"""
S = None

START_RATING = 1000
K = 24
DIVISIONS = [(0, 'Bronze'), (1100, 'Silver'), (1250, 'Gold'), (1400, 'Diamond')]
WIDEN_1 = 45.0
WIDEN_ALL = 90.0
DOUBLES_GAMES = ('quickdraw', 'sequence')        # lead, anchor
TEAM_READY_TTL = 900.0
CUP_PRESETS = {'standard': 'Standard rules', 'sudden': 'One run, no warm-up', 'marathon': 'Best total of the night'}
FEED_MAX = 60
TABLES = [('t1', 'The Rose Table'), ('t2', 'The Thistle Table'), ('t3', 'The Lily Table')]
SEATS = 4
SEAT_FRESH = 300.0
LEAGUE_TITLES = ['League Champion', 'League Runner-up', 'League Podium']


def _name(uid):
    return S.DB['users'].get(uid, {}).get('username', '?') if uid else ''


# ---------------------------------------------------------------- B22 / B23 ratings and divisions
def _ratings(season=None):
    return S.DB.setdefault('season_ratings', {}).setdefault(season or S.season_key(), {})


def rating(uid, game, season=None):
    return _ratings(season).get(uid, {}).get(game, START_RATING)


def division(r):
    name = DIVISIONS[0][1]
    for lo, nm in DIVISIONS:
        if r >= lo:
            name = nm
    return name


def div_index(r):
    return [nm for _, nm in DIVISIONS].index(division(r))


def widen_level(waited):
    return 0 if waited < WIDEN_1 else (1 if waited < WIDEN_ALL else 9)


def rate_match(m):
    if not m.get('ranked') or m.get('rated') or m.get('state') != 'settled':
        return
    res = m.get('result') or {}
    a, b = m['players']
    w = res.get('winner')
    if w is None and res.get('reason') != 'draw':
        return
    sa = 0.5 if w is None else (1.0 if w == _name(a) else 0.0)
    ra, rb = rating(a, m['game']), rating(b, m['game'])
    ea = 1.0 / (1 + 10 ** ((rb - ra) / 400.0))
    d = int(round(K * (sa - ea)))
    rt = _ratings()
    rt.setdefault(a, {})[m['game']] = ra + d
    rt.setdefault(b, {})[m['game']] = rb - d
    m['rated'] = True
    m['rating_change'] = {a: d, b: -d}


def h_season(u, q):
    g = {}
    for game in S.GAMES:
        r = rating(u['uid'], game)
        g[game] = {'rating': r, 'division': division(r)}
    return {'ok': True, 'season': S.season_key(), 'games': g, 'kit': 'standard',
            'kit_text': 'Ranked duels use the standard kit: gear never changes a score. Your look stays as it is.',
            'divisions': [{'name': nm, 'from': lo} for lo, nm in DIVISIONS], 'widen_after': [WIDEN_1, WIDEN_ALL]}


def _wrap_queue(inner):
    def h_queue(u, b):
        game = str(b.get('game', ''))
        mine = div_index(rating(u['uid'], game)) if game in S.GAMES else 0
        t = S.now()
        hide = [q for q in S.DB['queue'] if q['uid'] != u['uid'] and q['game'] == game and
                abs(div_index(rating(q['uid'], game)) - mine) > widen_level(t - q['ts'])]
        for q in hide:
            S.DB['queue'].remove(q)
        try:
            out = inner(u, b)
        finally:
            S.DB['queue'].extend(hide)
        if isinstance(out, dict) and out.get('status') == 'matched':
            mid = (out.get('match') or {}).get('id')
            m = S.DB['matches'].get(mid)
            if m:
                m.update({'ranked': True, 'kit': 'standard'})
                feed(m, 'Ranked %s duel: %s vs %s' % (m['game'], _name(m['players'][0]), _name(m['players'][1])))
        if isinstance(out, dict) and isinstance(out.get('ticket'), dict):
            out['ticket'].update(ticket_band(u['uid']))
        return out
    h_queue.__name__ = 'handler'
    return h_queue


def ticket_band(uid):
    q = next((x for x in S.DB['queue'] if x['uid'] == uid), None)
    if not q:
        return {}
    waited = S.now() - q['ts']
    lv = widen_level(waited)
    d = division(rating(uid, q['game']))
    text = 'Searching %s' % d if lv == 0 else ('Search widened to the next division' if lv == 1 else 'Search widened to everyone')
    nxt = WIDEN_1 if lv == 0 else (WIDEN_ALL if lv == 1 else None)
    return {'division': d, 'widened': lv, 'band_text': text, 'widen_in': int(nxt - waited) if nxt else None}


# ---------------------------------------------------------------- B28 feeds
def feed(m, text, kind='note'):
    f = S.DB.setdefault('feeds', {}).setdefault(m['id'], [])
    f.append({'seq': len(f) + 1, 't': round(S.now(), 2), 'kind': kind, 'text': text})
    del f[:-FEED_MAX]


def _feed_settle(m):
    if m.get('fed_result') or m['state'] == 'active':
        return
    m['fed_result'] = True
    res = m.get('result') or {}
    sc = ', '.join('%s %s' % (_name(p), (m['subs'].get(p) or {}).get('score', '-')) for p in m['players'])
    feed(m, ('%s wins (%s)' % (res['winner'], sc)) if res.get('winner') else ('%s (%s)' % (res.get('reason', 'over'), sc)), 'result')


def _wrap_play(inner, verb):
    def h(u, b):
        out = inner(u, b)
        m = S.DB['matches'].get(b.get('match_id') or '')
        if m is None and isinstance(out, dict):
            m = S.DB['matches'].get((out.get('match') or {}).get('id', '') if isinstance(out.get('match'), dict) else '')
        if m:
            feed(m, '%s %s' % (u['username'], verb), verb.split()[0])
        return out
    h.__name__ = 'handler'
    return h


def champs(t=None):
    out = []
    for c in S.DB.get('cups', {}).values():
        fin = c.get('final')
        if fin and fin in S.DB['matches']:
            m = S.DB['matches'][fin]
            out.append({'id': m['id'], 'title': '%s final' % c['name'], 'state': m['state'], 'kind': 'cup'})
    for tm in S.DB.get('teams', {}).values():
        for mid in tm.get('legs', []):
            m = S.DB['matches'].get(mid)
            if m:
                out.append({'id': mid, 'title': '%s leg %d: %s vs %s' % (tm['mode'].capitalize(), tm['legs'].index(mid) + 1,
                                                                    _name(m['players'][0]), _name(m['players'][1])),
                            'state': m['state'], 'kind': tm['mode']})
    return [x for x in out if x['state'] == 'active'] + [x for x in out if x['state'] != 'active'][:5]


def h_champ_live(u, q):
    S.pvp_housekeeping()
    return {'ok': True, 'live': champs()}


def h_champ_feed(u, q):
    mid = (q.get('id') or [''])[0]
    m = S.DB['matches'].get(mid)
    if not m:
        raise S.ApiError('no_match')
    after = S.to_int((q.get('after') or ['0'])[0], 0)
    snaps = [x for x in S.DB.get('feeds', {}).get(mid, []) if x['seq'] > after]
    return {'ok': True, 'id': mid, 'state': m['state'], 'snapshots': snaps,
            'players': [_name(p) for p in m['players']], 'game': m['game']}


# ---------------------------------------------------------------- B24 / B25 team duels
def _teams():
    return S.DB.setdefault('teams', {})


def team_view(tm, uid=None):
    legs = []
    for i, mid in enumerate(tm.get('legs', [])):
        m = S.DB['matches'].get(mid) or {}
        legs.append({'match': mid, 'game': m.get('game'), 'state': m.get('state'),
                     'players': [_name(p) for p in m.get('players', [])],
                     'scores': [(m.get('subs', {}).get(p) or {}).get('score') if m.get('state') != 'active' else None for p in m.get('players', [])]})
    return {'id': tm['id'], 'mode': tm['mode'], 'game': tm.get('game'), 'state': tm['state'],
            'a': [_name(p) for p in tm['a']], 'b': [_name(p) for p in tm['b']],
            'ready': [_name(p) for p in tm['ready']], 'legs': legs, 'result': tm.get('result'),
            'roles': ['lead (Quickdraw)', 'anchor (Rune Sequence)'] if tm['mode'] == 'doubles' else ['leg 1', 'leg 2'],
            'mine': bool(uid and uid in tm['a'] + tm['b'])}


def _in_team(uid):
    return next((t for t in _teams().values() if t['state'] in ('forming', 'live') and uid in t['a'] + t['b']), None)


def h_team_create(u, b):
    mode = str(b.get('mode', ''))
    if mode not in ('doubles', 'relay'):
        raise S.ApiError('bad_mode', 'Pick doubles or relay.')
    if _in_team(u['uid']):
        raise S.ApiError('in_team', 'You are already in a team duel.')
    game = str(b.get('game') or 'quickdraw')
    if game not in S.GAMES:
        raise S.ApiError('bad_game')
    tm = {'id': S.next_id('tm'), 'mode': mode, 'game': game if mode == 'relay' else None, 'a': [u['uid']], 'b': [],
          'ready': [], 'state': 'forming', 'legs': [], 'ts': S.now()}
    _teams()[tm['id']] = tm
    S.save()
    return {'ok': True, 'team': team_view(tm, u['uid'])}


def h_team_join(u, b):
    tm = _teams().get(b.get('id'))
    if not tm or tm['state'] != 'forming':
        raise S.ApiError('no_team', 'That team duel is not open.')
    if _in_team(u['uid']):
        raise S.ApiError('in_team', 'You are already in a team duel.')
    side = 'b' if b.get('side') == 'b' else 'a'
    if len(tm[side]) >= 2:
        side = 'b' if side == 'a' else 'a'
        if len(tm[side]) >= 2:
            raise S.ApiError('full', 'Both teams are full.')
    tm[side].append(u['uid'])
    S.save()
    return {'ok': True, 'team': team_view(tm, u['uid'])}


def h_team_leave(u, b):
    tm = _teams().get(b.get('id'))
    if not tm or tm['state'] != 'forming' or u['uid'] not in tm['a'] + tm['b']:
        raise S.ApiError('no_team', 'You are not in that team duel.')
    for k in ('a', 'b', 'ready'):
        if u['uid'] in tm[k]:
            tm[k].remove(u['uid'])
    if not tm['a'] and not tm['b']:
        tm['state'] = 'closed'
    S.save()
    return {'ok': True}


def _open_leg(tm, i):
    if tm['mode'] == 'doubles':
        game = DOUBLES_GAMES[i]
    else:
        game = tm['game']
    m = S.create_match(tm['a'][i], tm['b'][i], game, 0)
    m.update({'team': tm['id'], 'leg': i})
    tm['legs'].append(m['id'])
    feed(m, '%s leg %d: %s vs %s (%s)' % (tm['mode'].capitalize(), i + 1, _name(tm['a'][i]), _name(tm['b'][i]), game))
    return m


def h_team_ready(u, b):
    tm = _teams().get(b.get('id'))
    if not tm or tm['state'] != 'forming' or u['uid'] not in tm['a'] + tm['b']:
        raise S.ApiError('no_team', 'You are not in that team duel.')
    if u['uid'] not in tm['ready']:
        tm['ready'].append(u['uid'])
    if len(tm['a']) == 2 and len(tm['b']) == 2 and len(tm['ready']) == 4:
        busy = [p for p in tm['a'] + tm['b'] if S.user_busy(p)]
        if busy:
            tm['ready'] = [p for p in tm['ready'] if p not in busy]
            raise S.ApiError('someone_busy', '%s must finish another duel first.' % _name(busy[0]))
        tm['state'] = 'live'
        tm['start'] = S.now()                  # synchronized: every leg of doubles opens now
        _open_leg(tm, 0)
        if tm['mode'] == 'doubles':
            _open_leg(tm, 1)
    S.save()
    return {'ok': True, 'team': team_view(tm, u['uid'])}


def _score(m, uid):
    s = (m.get('subs', {}).get(uid) or {}).get('score')
    return float(s) if s is not None else None


def tick_teams():
    for tm in _teams().values():
        if tm['state'] == 'forming' and S.now() - tm['ts'] > TEAM_READY_TTL:
            tm['state'] = 'expired'
            continue
        if tm['state'] != 'live':
            continue
        legs = [S.DB['matches'].get(mid) for mid in tm['legs']]
        if any(m is None or m['state'] == 'active' for m in legs):
            continue
        if tm['mode'] == 'relay' and len(legs) < 2:
            _open_leg(tm, 1)
            continue
        _settle_team(tm, legs)


def _settle_team(tm, legs):
    played = {'a': 0, 'b': 0}
    notes = []
    tot = {'a': 0.0, 'b': 0.0}
    won = {'a': 0, 'b': 0}
    margin = {'a': 0.0, 'b': 0.0}
    for i, m in enumerate(legs):
        sa, sb = _score(m, tm['a'][i]), _score(m, tm['b'][i])
        for side, s, uid in (('a', sa, tm['a'][i]), ('b', sb, tm['b'][i])):
            if s is None:
                notes.append('%s did not play: 0 for leg %d' % (_name(uid), i + 1))
            else:
                played[side] += 1
        sa, sb = sa or 0.0, sb or 0.0
        tot['a'] += sa
        tot['b'] += sb
        if sa != sb:
            won['a' if sa > sb else 'b'] += 1
        top = max(1.0, sa, sb)
        margin['a'] += (sa - sb) / top
        margin['b'] += (sb - sa) / top
    if not played['a'] and not played['b']:
        w, why = None, 'no contest: nobody played'
    elif not played['a'] or not played['b']:
        w = 'a' if played['a'] else 'b'
        why = 'the other team did not play'
    elif tm['mode'] == 'relay':
        w = None if tot['a'] == tot['b'] else ('a' if tot['a'] > tot['b'] else 'b')
        why = 'total %d to %d' % (max(tot.values()), min(tot.values()))
    else:
        if won['a'] != won['b']:
            w = 'a' if won['a'] > won['b'] else 'b'
            why = 'legs %d-%d' % (max(won.values()), min(won.values()))
        else:
            w = None if margin['a'] == margin['b'] else ('a' if margin['a'] > margin['b'] else 'b')
            why = 'legs level, decided on margin'
    tm['state'] = 'done'
    tm['result'] = {'winner': w, 'winners': [_name(p) for p in tm[w]] if w else [], 'why': why, 'notes': notes,
                    'totals': {'a': tot['a'], 'b': tot['b']}}
    for m in legs:
        feed(m, 'Team result: %s (%s)' % (' & '.join(tm['result']['winners']) + ' win' if w else 'draw', why), 'team')


def h_team(u, q):
    S.pvp_housekeeping()
    tm = _teams().get((q.get('id') or [''])[0])
    if not tm:
        raise S.ApiError('no_team')
    return {'ok': True, 'team': team_view(tm, u['uid'])}


def h_teams(u, q):
    S.pvp_housekeeping()
    ts = sorted(_teams().values(), key=lambda t: -t['ts'])
    return {'ok': True, 'teams': [team_view(t, u['uid']) for t in ts if t['state'] in ('forming', 'live') or u['uid'] in t['a'] + t['b']][:12]}


# ---------------------------------------------------------------- B26 crew cups
def _cups():
    return S.DB.setdefault('cups', {})


def cup_view(c, uid=None):
    rounds = []
    for rnd in c.get('rounds', []):
        row = []
        for p in rnd:
            m = S.DB['matches'].get(p.get('match') or '')
            row.append({'a': _name(p['a']), 'b': _name(p['b']) if p['b'] else 'BYE', 'winner': _name(p.get('winner')),
                        'match': p.get('match'), 'note': p.get('note', ''), 'state': m['state'] if m else ('bye' if not p['b'] else 'waiting')})
        rounds.append(row)
    return {'id': c['id'], 'name': c['name'], 'game': c['game'], 'preset': c['preset'], 'preset_text': CUP_PRESETS[c['preset']],
            'size': c['size'], 'crew': c['crew'], 'open': c['open'], 'entry': 'free',
            'terms': 'Free entry. %s. %d places, byes fill empty places; no-show loses, if neither plays the higher seed goes through.'
                     % ('Open to everyone' if c['open'] else 'Crew members only', c['size']),
            'players': [_name(p) for p in c['players']], 'state': c['state'], 'rounds': rounds,
            'champion': _name(c.get('champion')), 'final': c.get('final'), 'mine': bool(uid and uid in c['players'])}


def _crew_of(u):
    return S.DB.get('crews', {}).get(u.get('crew') or '')


def h_cup_create(u, b):
    cr = _crew_of(u)
    if not cr or u['uid'] not in (cr.get('officers', []) + [cr.get('owner')]):
        raise S.ApiError('not_officer', 'Only a crew leader or officer can publish a crew cup.')
    game = str(b.get('game', ''))
    if game not in S.GAMES:
        raise S.ApiError('bad_game')
    preset = str(b.get('preset') or 'standard')
    if preset not in CUP_PRESETS:
        raise S.ApiError('bad_preset')
    size = S.to_int(b.get('size'), 4)
    if size not in (4, 8):
        raise S.ApiError('bad_size', 'A cup has 4 or 8 places.')
    name = ' '.join(str(b.get('name', '')).split())[:30] or '%s Cup' % cr.get('tag', 'Crew')
    c = {'id': S.next_id('cup'), 'name': S.arena.clean(name), 'game': game, 'preset': preset, 'size': size,
         'crew': cr.get('tag', ''), 'crew_id': cr.get('id'), 'open': bool(b.get('open', True)), 'players': [u['uid']],
         'by': u['uid'], 'state': 'open', 'rounds': [], 'ts': S.now()}
    _cups()[c['id']] = c
    S.save()
    return {'ok': True, 'cup': cup_view(c, u['uid'])}


def h_cup_join(u, b):
    c = _cups().get(b.get('id'))
    if not c or c['state'] != 'open':
        raise S.ApiError('no_cup', 'That cup is not taking entries.')
    if not c['open']:
        cr = _crew_of(u)
        if not cr or cr.get('id') != c['crew_id']:
            raise S.ApiError('crew_only', 'This cup is for crew members only.')
    if u['uid'] in c['players']:
        return {'ok': True, 'cup': cup_view(c, u['uid'])}
    if len(c['players']) >= c['size']:
        raise S.ApiError('full', 'The cup is full.')
    c['players'].append(u['uid'])
    S.save()
    return {'ok': True, 'cup': cup_view(c, u['uid'])}


def _pair(c, entrants):
    rnd = []
    for i in range(0, len(entrants), 2):
        a, b = entrants[i], entrants[i + 1]
        p = {'a': a, 'b': b}
        if a and b:
            m = S.create_match(a, b, c['game'], 0)
            m.update({'cup': c['id'], 'preset': c['preset']})
            p['match'] = m['id']
            if len(entrants) == 2:
                c['final'] = m['id']
                feed(m, '%s final: %s vs %s' % (c['name'], _name(a), _name(b)))
        else:
            p['winner'] = a or b
            p['note'] = 'bye'
        rnd.append(p)
    c['rounds'].append(rnd)


def h_cup_start(u, b):
    c = _cups().get(b.get('id'))
    if not c or c['state'] != 'open' or c['by'] != u['uid']:
        raise S.ApiError('no_cup', 'Only the cup\'s host can start it.')
    if len(c['players']) < 2:
        raise S.ApiError('too_few', 'At least 2 players are needed.')
    seeds = list(c['players']) + [None] * (c['size'] - len(c['players']))
    # standard seeding: 1 v last, 2 v second-last ... so byes go to the top seeds
    order = []
    n = c['size']
    for i in range(n // 2):
        order += [seeds[i], seeds[n - 1 - i]]
    c['state'] = 'live'
    _pair(c, order)
    S.save()
    return {'ok': True, 'cup': cup_view(c, u['uid'])}


def tick_cups():
    for c in _cups().values():
        if c['state'] != 'live':
            continue
        rnd = c['rounds'][-1]
        for p in rnd:
            if p.get('winner') is not None or not p.get('match'):
                continue
            m = S.DB['matches'].get(p['match'])
            if not m or m['state'] == 'active':
                continue
            res = m.get('result') or {}
            if res.get('winner'):
                p['winner'] = next((x for x in m['players'] if _name(x) == res['winner']), p['a'])
                if not m['subs'].get(p['a']) or not m['subs'].get(p['b']):
                    p['note'] = 'no-show'
            else:
                p['winner'] = p['a']                       # draw or nobody played: the higher seed goes through
                p['note'] = 'nobody played: higher seed through' if m['state'] == 'void' else 'draw: higher seed through'
        if all(p.get('winner') is not None for p in rnd):
            ws = [p['winner'] for p in rnd]
            if len(ws) == 1:
                c['state'] = 'done'
                c['champion'] = ws[0]
            else:
                _pair(c, ws)


def h_cups(u, q):
    S.pvp_housekeeping()
    cr = _crew_of(u)
    vis = [c for c in _cups().values() if c['open'] or (cr and cr.get('id') == c['crew_id']) or u['uid'] in c['players']]
    vis.sort(key=lambda c: -c['ts'])
    return {'ok': True, 'cups': [cup_view(c, u['uid']) for c in vis[:10]], 'presets': CUP_PRESETS}


def h_cup(u, q):
    S.pvp_housekeeping()
    c = _cups().get((q.get('id') or [''])[0])
    if not c:
        raise S.ApiError('no_cup')
    return {'ok': True, 'cup': cup_view(c, u['uid'])}


# ---------------------------------------------------------------- B29 flower tables
def _tables():
    t = S.DB.setdefault('flower_tables', {})
    for tid, name in TABLES:
        t.setdefault(tid, {'id': tid, 'name': name, 'seats': [None] * SEATS, 'seen': {}})
    return t


def _clean_seats(tb):
    t = S.now()
    for i, uid in enumerate(tb['seats']):
        if uid and t - tb['seen'].get(uid, 0) > SEAT_FRESH:
            tb['seats'][i] = None
            tb['seen'].pop(uid, None)


def seat_of(uid):
    for tb in _tables().values():
        if uid in tb['seats']:
            return tb
    return None


def tables_view():
    out = []
    for tb in _tables().values():
        _clean_seats(tb)
        out.append({'id': tb['id'], 'name': tb['name'], 'seats': [_name(x) if x else '' for x in tb['seats']]})
    return out


def h_tables(u, q):
    tb = seat_of(u['uid'])
    return {'ok': True, 'tables': tables_view(), 'mine': {'table': tb['id'], 'seat': tb['seats'].index(u['uid'])} if tb else None}


def h_sit(u, b):
    tb = _tables().get(b.get('table'))
    if not tb:
        raise S.ApiError('no_table')
    _clean_seats(tb)
    seat = S.to_int(b.get('seat'), -1)
    if not 0 <= seat < SEATS:
        seat = next((i for i, x in enumerate(tb['seats']) if x is None), -1)
    if seat < 0 or tb['seats'][seat] not in (None, u['uid']):
        raise S.ApiError('seat_taken', 'That seat is taken.')
    old = seat_of(u['uid'])
    if old:
        old['seats'][old['seats'].index(u['uid'])] = None
    tb['seats'][seat] = u['uid']
    tb['seen'][u['uid']] = S.now()
    S.save()
    return dict(h_tables(u, {}), ok=True)


def h_leave(u, b):
    tb = seat_of(u['uid'])
    if tb:
        tb['seats'][tb['seats'].index(u['uid'])] = None
        tb['seen'].pop(u['uid'], None)
        S.save()
    return dict(h_tables(u, {}), ok=True)


def _wrap_flower(inner):
    def h(u, b):
        out = inner(u, b)
        tb = seat_of(u['uid'])
        if tb and isinstance(out, dict):
            tb['seen'][u['uid']] = S.now()
            out['table'] = tb['name']
            rec = out.get('receipt')
            if isinstance(rec, dict):
                stored = S.DB.get('receipts', {}).get(rec.get('id'))
                for r in (rec, stored):
                    if isinstance(r, dict):
                        r.setdefault('table', tb['name'])
        return out
    h.__name__ = 'handler'
    return h


# ---------------------------------------------------------------- B30 leagues
def _league(season=None):
    return S.DB.setdefault('leagues', {}).setdefault(season or S.season_key(), {})


def league_match(m):
    if m.get('stake') or m.get('leagued') or m.get('state') != 'settled' or m.get('team') or m.get('cup'):
        return
    res = m.get('result') or {}
    w = res.get('winner')
    if not w and res.get('reason') != 'draw':
        return
    lg = _league()
    m['leagued'] = True
    for p in m['players']:
        row = lg.setdefault(p, {'pts': 0, 'w': 0, 'd': 0, 'l': 0})
        if not w:
            row['pts'] += 1
            row['d'] += 1
        elif w == _name(p):
            row['pts'] += 3
            row['w'] += 1
        else:
            row['l'] += 1


def standings(season=None):
    lg = _league(season)
    rows = sorted(lg.items(), key=lambda kv: (-kv[1]['pts'], -kv[1]['w'], _name(kv[0]).lower()))
    return [dict(r, username=_name(uid), rank=i + 1, uid=uid) for i, (uid, r) in enumerate(rows)]


def award_titles():
    cur = S.season_key()
    done = S.DB.setdefault('league_awarded', {})
    for season in list(S.DB.get('leagues', {}).keys()):
        if season >= cur or season in done:
            continue
        top = standings(season)[:3]
        for row, title in zip(top, LEAGUE_TITLES):
            u = S.DB['users'].get(row['uid'])
            if u is not None:
                t = '%s %s' % (title, season)
                if t not in u.setdefault('league_titles', []):
                    u['league_titles'].append(t)
        done[season] = [r['username'] for r in top]


def h_league(u, q):
    award_titles()
    st = standings()
    me = next((r for r in st if r['uid'] == u['uid']), None)
    strip = lambda r: {k: v for k, v in r.items() if k != 'uid'}
    return {'ok': True, 'season': S.season_key(), 'top': [strip(r) for r in st[:10]], 'me': strip(me) if me else None,
            'titles': LEAGUE_TITLES, 'rules': 'Free duels only (stake 0): 3 points a win, 1 a draw. Top three get a title.'}


# ---------------------------------------------------------------- hooks
def install(g):
    global S
    import sys
    S = sys.modules[g['__name__']]
    P, G = g['POST_AUTH'], g['GET_AUTH']
    P['/pvp/queue'] = _wrap_queue(P['/pvp/queue'])
    for r, verb in (('/pvp/play', 'started'), ('/pvp/submit', 'finished'), ('/pvp/forfeit', 'forfeited')):
        if r in P:
            P[r] = _wrap_play(P[r], verb)
    P.update({'/team/create': h_team_create, '/team/join': h_team_join, '/team/ready': h_team_ready, '/team/leave': h_team_leave,
              '/cup/create': h_cup_create, '/cup/join': h_cup_join, '/cup/start': h_cup_start,
              '/flowers/table/sit': h_sit, '/flowers/table/leave': h_leave})
    G.update({'/season': h_season, '/league': h_league, '/team': h_team, '/teams': h_teams, '/cups': h_cups, '/cup': h_cup,
              '/champ/live': h_champ_live, '/champ/feed': h_champ_feed, '/flowers/tables': h_tables})

    base_settle = g['settle_match']

    def settle_match(m):
        base_settle(m)
        if m.get('state') != 'active':
            rate_match(m)
            league_match(m)
            _feed_settle(m)
    g['settle_match'] = settle_match

    base_hk = g['pvp_housekeeping']

    def pvp_housekeeping():
        base_hk()
        tick_teams()
        tick_cups()
    g['pvp_housekeeping'] = pvp_housekeeping

    base_titles = g['earned_titles']

    def earned_titles(u):
        return base_titles(u) + list(u.get('league_titles', []))
    g['earned_titles'] = earned_titles

    prev_q = G['/arena/queues']

    def h_queues(u, q):
        out = prev_q(u, q)
        if isinstance(out, dict) and isinstance(out.get('mine'), dict):
            out['mine'].update(ticket_band(u['uid']))
        return out
    G['/arena/queues'] = h_queues

    prev_alerts = G['/arena/alerts']

    def h_alerts(u, q):
        out = prev_alerts(u, q)
        if isinstance(out, dict) and isinstance(out.get('ticket'), dict):
            out['ticket'].update(ticket_band(u['uid']))
        return out
    G['/arena/alerts'] = h_alerts


def after_wallet(g):
    """Flower rounds are wrapped outside the wallet, so the receipt it makes carries the table."""
    P = g['POST_AUTH']
    for r in ('/luck/hotcold', '/luck/fpoker'):
        if r in P:
            P[r] = _wrap_flower(P[r])
