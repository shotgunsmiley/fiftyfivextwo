"""1.8 phase 4: Promises Kept and Table Rules (master prompt D06, D08).

D06 Promises Kept  Deeds are recorded only when the server can see them happen:
                   ESCORT  a newcomer says who guided them, and the server checks that both are in the
                           same place right now (same world and area);
                   TEACH   a free duel finished between a newcomer and an older hand.
                   Reputation is the number of different people helped in the last 30 days, per kind
                   of deed. Helping yourself, a linked account, or the same person again adds nothing,
                   so repeats cannot dominate. NPCs read it to recommend a guide or a helper.
D08 Table Rules    Free (stake 0) duels can carry rule tiles. The challenger picks one, the other
                   player picks one when accepting; tiles that conflict are refused. Accepted tiles
                   are locked on the duel and decide the result at settlement:
                     CLOSE CALLS  within 5% is a draw          (conflicts with NO DRAWS)
                     NO DRAWS     a dead heat goes to whoever finished first
                     UNDERDOG     the lower-ranked player's score counts 10% more (conflicts with EVEN)
                     EVEN         no handicaps of any kind
                   Every pair has a worked example, and favourite pairs can be saved by name.

    POST /deeds/escort {name}   GET /deeds   GET /npc/recommend?need=guide|helper
    GET  /rules   GET /rules/example?tiles=a,b   POST /rules/save {name, tiles}   POST /rules/delete {name}
    POST /pvp/challenge {..., tile}   POST /pvp/respond {..., tile}
"""
S = None

WINDOW = 30 * 86400
NEWCOMER_LEVEL = 5
NEWCOMER_DAYS = 7
KINDS = {'escort': 'guided', 'teach': 'taught'}
NEEDS = {'guide': ['escort', 'teach'], 'helper': ['teach', 'escort']}
NPC = {'guide': ('Hollis', 'town crier'), 'helper': ('Foreman Gutch', 'foreman')}

TILES = {
    'close': {'name': 'CLOSE CALLS', 'text': 'Scores within 5% of each other are a draw.'},
    'nodraw': {'name': 'NO DRAWS', 'text': 'A dead heat goes to whoever finished first.'},
    'underdog': {'name': 'UNDERDOG', 'text': "The lower-ranked player's score counts 10% more."},
    'even': {'name': 'EVEN', 'text': 'No handicaps of any kind.'},
}
CONFLICTS = [('close', 'nodraw'), ('underdog', 'even')]
COMBOS_PER_USER = 5


# ---------------------------------------------------------------- D06
def newcomer(u):
    return S.level_for(u['xp']) < NEWCOMER_LEVEL or S.now() - u.get('created', 0) < NEWCOMER_DAYS * 86400


def _linked(a, b):
    try:
        S.block_linked(a, b, 'help')
        return False
    except S.ApiError:
        return True


def _deeds():
    return S.DB.setdefault('deeds', [])


def record(kind, helper, ben, ref=''):
    """Keep a verified deed. Returns False for self-help or linked accounts."""
    if helper['uid'] == ben['uid'] or _linked(helper, ben):
        return False
    d = _deeds()
    d.append({'kind': kind, 'helper': helper['uid'], 'ben': ben['uid'], 't': int(S.now()), 'ref': ref})
    cut = S.now() - WINDOW
    d[:] = [x for x in d if x['t'] > cut][-5000:]
    return True


def reputation(uid, t=None):
    t = S.now() if t is None else t
    out = {}
    for k in KINDS:
        out[k] = len({x['ben'] for x in _deeds() if x['helper'] == uid and x['kind'] == k and x['t'] > t - WINDOW})
    return out


def _same_place(a, b):
    ca, cb = S.live_of(a['uid']), S.live_of(b['uid'])
    return bool(ca and cb and ca.world == cb.world and ca.area and ca.area == cb.area)


def h_escort(u, b):
    helper = S.DB['users'].get(S.DB['names'].get(str(b.get('name', '')).strip().lower(), ''))
    if not helper or helper['uid'] == u['uid']:
        raise S.ApiError('player_not_found', 'No player with that name.')
    if not newcomer(u):
        raise S.ApiError('not_newcomer', 'Thank-you notes for guides come from newer players.')
    if not _same_place(u, helper):
        raise S.ApiError('not_together', 'You need to be in the same place as %s right now.' % helper['username'])
    if not record('escort', helper, u):
        raise S.ApiError('not_counted', 'That one cannot count.')
    S.save()
    return {'ok': True, 'thanked': helper['username'], 'reputation': reputation(helper['uid'])}


def h_deeds(u, q):
    return {'ok': True, 'reputation': reputation(u['uid']), 'newcomer': newcomer(u)}


def recommend(need, exclude=None, t=None):
    t = S.now() if t is None else t
    kinds = NEEDS.get(need, NEEDS['guide'])
    rows = []
    helpers = {x['helper'] for x in _deeds() if x['t'] > t - WINDOW}
    for uid in helpers:
        if uid == exclude or uid not in S.DB['users']:
            continue
        rep = reputation(uid, t)
        score = rep[kinds[0]] * 3 + rep[kinds[1]]
        if score <= 0:
            continue
        x = S.DB['users'][uid]
        online = t - x.get('last_seen', 0) < 300
        rows.append({'username': x['username'], 'score': score, 'online': online, kinds[0]: rep[kinds[0]], kinds[1]: rep[kinds[1]]})
    rows.sort(key=lambda r: (-r['score'], not r['online'], r['username'].lower()))
    return rows[:3]


def h_recommend(u, q):
    need = (q.get('need') or ['guide'])[0]
    need = need if need in NEEDS else 'guide'
    top = recommend(need, exclude=u['uid'])
    who, role = NPC[need]
    if top:
        r = top[0]
        k = NEEDS[need][0]
        line = '%s says: Ask %s. They have %s %d newcomer%s this month%s.' % (
            who, r['username'], KINDS[k], r[k], '' if r[k] == 1 else 's', ' and they are around now' if r['online'] else '')
    else:
        line = '%s says: Nobody has earned a name for it yet. Be the first!' % who
    return {'ok': True, 'need': need, 'npc': who, 'line': line, 'top': top}


def teach_on_settle(m):
    if m.get('stake') or m.get('state') != 'settled' or m.get('taught'):
        return
    a, b = (S.DB['users'].get(p) for p in m['players'])
    if not a or not b or not (m['subs'].get(a['uid']) and m['subs'].get(b['uid'])):
        return
    m['taught'] = True
    if newcomer(a) != newcomer(b):
        helper, ben = (b, a) if newcomer(a) else (a, b)
        record('teach', helper, ben, m['id'])


# ---------------------------------------------------------------- D08
def conflict(tiles):
    s = set(tiles)
    for x, y in CONFLICTS:
        if x in s and y in s:
            return '%s and %s cannot be used together.' % (TILES[x]['name'], TILES[y]['name'])
    return None


def check_tiles(tiles):
    tiles = [str(t) for t in tiles if t]
    for t in tiles:
        if t not in TILES:
            raise S.ApiError('bad_tile', 'Unknown rule tile.')
    if len(set(tiles)) != len(tiles) and len(tiles) > 1:
        tiles = sorted(set(tiles))
    c = conflict(tiles)
    if c:
        raise S.ApiError('tile_conflict', c)
    return tiles


def apply_tiles(tiles, sa, sb, ea=1200, eb=1200, ta=0.0, tb=0.0):
    """Scores after the tiles (the order is fixed so every phone shows the same example)."""
    sa, sb = float(sa), float(sb)
    if 'underdog' in tiles and ea != eb:
        if ea < eb:
            sa *= 1.1
        else:
            sb *= 1.1
    if 'close' in tiles and abs(sa - sb) <= 0.05 * max(sa, sb, 1.0):
        sa = sb = max(sa, sb)
    if 'nodraw' in tiles and sa == sb:
        if ta <= tb:
            sa += 1
        else:
            sb += 1
    return round(sa, 2), round(sb, 2)


def example(tiles):
    tiles = check_tiles(tiles)
    lines = []
    for sa, sb, ea, eb in ((50, 48, 1200, 1300), (40, 40, 1200, 1200)):
        ra, rb = apply_tiles(tiles, sa, sb, ea, eb, 1.0, 2.0)
        res = 'a draw' if ra == rb else ('Ana wins' if ra > rb else 'Bo wins')
        lines.append('Ana %d (rank %d) vs Bo %d (rank %d) -> %s vs %s: %s' % (sa, ea, sb, eb, ra, rb, res))
    return {'tiles': tiles, 'names': [TILES[t]['name'] for t in tiles], 'lines': lines}


def h_rules(u, q):
    return {'ok': True, 'tiles': [dict(TILES[k], id=k) for k in TILES], 'conflicts': [list(c) for c in CONFLICTS],
            'saved': u.get('rule_combos', []), 'free_only': True}


def h_rules_example(u, q):
    tiles = [t for t in (q.get('tiles') or [''])[0].split(',') if t]
    return dict(example(tiles), ok=True)


def h_rules_save(u, b):
    tiles = check_tiles(b.get('tiles') or [])
    if not tiles:
        raise S.ApiError('no_tiles', 'Pick at least one tile.')
    name = S.arena.clean(' '.join(str(b.get('name', '')).split())[:24]) or 'My rules'
    combos = [c for c in u.setdefault('rule_combos', []) if c['name'] != name]
    if len(combos) >= COMBOS_PER_USER:
        raise S.ApiError('too_many', 'You can keep %d named rule sets.' % COMBOS_PER_USER)
    combos.append({'name': name, 'tiles': tiles})
    u['rule_combos'] = combos
    S.save()
    return {'ok': True, 'saved': combos}


def h_rules_delete(u, b):
    u['rule_combos'] = [c for c in u.get('rule_combos', []) if c['name'] != b.get('name')]
    S.save()
    return {'ok': True, 'saved': u['rule_combos']}


def _wrap_challenge(inner):
    def h(u, b):
        tile = str(b.get('tile') or '')
        if tile:
            check_tiles([tile])
            if S.to_int(b.get('stake'), 0) != 0:
                raise S.ApiError('rules_free_play', 'Rule tiles are for free duels (stake 0) only.')
        out = inner(u, b)
        if tile and isinstance(out, dict):
            inv = next((i for i in S.DB['invites'] if i['id'] == out.get('invite_id')), None)
            if inv is not None:
                inv['rules'] = [tile]
                out.update(S.duels.invite_view(inv))
        return out
    h.__name__ = 'handler'
    return h


def _wrap_respond(inner):
    def h(u, b):
        inv = next((i for i in S.DB['invites'] if i['id'] == b.get('invite_id') and i['to'] == u['uid']), None)
        tile = str(b.get('tile') or '')
        tiles = list(inv.get('rules', [])) if inv else []
        if inv and b.get('accept') and tile:
            if inv['stake'] != 0:
                raise S.ApiError('rules_free_play', 'Rule tiles are for free duels (stake 0) only.')
            tiles = check_tiles(tiles + [tile])
        out = inner(u, b)
        if inv and isinstance(out, dict) and out.get('status') == 'matched':
            m = S.DB['matches'].get(out['match']['id'])
            if m is not None:
                m['rules'] = tiles
                m['rules_locked'] = True
                out['rules'] = tiles
        return out
    h.__name__ = 'handler'
    return h


def tiles_before_settle(m):
    tiles = m.get('rules') or []
    if not tiles or m.get('state') != 'active' or m.get('stake') or m.get('tiled'):
        return
    a, b = m['players']
    sa, sb = m['subs'].get(a), m['subs'].get(b)
    if not sa or not sb:
        return
    ua, ub = S.DB['users'][a], S.DB['users'][b]
    ea, eb = ua.get('elo', {}).get(m['game'], 1200), ub.get('elo', {}).get(m['game'], 1200)
    ra, rb = apply_tiles(tiles, sa['score'], sb['score'], ea, eb, sa.get('at', 0), sb.get('at', 0))
    sa['raw'], sb['raw'] = sa['score'], sb['score']
    sa['score'], sb['score'] = ra, rb
    m['tiled'] = True


def _wrap_status(inner):
    def h(u, q):
        out = inner(u, q)
        for v in out.get('matches', []) if isinstance(out, dict) else []:
            m = S.DB['matches'].get(v.get('id'))
            if m is not None and m.get('rules'):
                v['rules'] = list(m['rules'])
        return out
    h.__name__ = 'handler'
    return h


# ---------------------------------------------------------------- hooks
def install(g):
    global S
    import sys
    S = sys.modules[g['__name__']]
    P, G = g['POST_AUTH'], g['GET_AUTH']
    P['/pvp/challenge'] = _wrap_challenge(P['/pvp/challenge'])
    P['/pvp/respond'] = _wrap_respond(P['/pvp/respond'])
    P.update({'/deeds/escort': h_escort, '/rules/save': h_rules_save, '/rules/delete': h_rules_delete})
    G['/pvp/status'] = _wrap_status(G['/pvp/status'])
    G.update({'/deeds': h_deeds, '/npc/recommend': h_recommend, '/rules': h_rules, '/rules/example': h_rules_example})
    base_settle = g['settle_match']

    def settle_match(m):
        tiles_before_settle(m)
        base_settle(m)
        teach_on_settle(m)
    g['settle_match'] = settle_match
