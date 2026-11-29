"""fiftyfiveXtwo 1.7 THE WORLD GROWS.

Installed by server.py after town_collect, with `town_world.install(globals(), town_life, town_collect)`.

- Town projects every player builds together with ore: the Old Bakery, the Watchtower and the
  Ferry. Donors' names are carved on each one. A finished project changes the town for everyone.
- The Ferry crosses the lake to the Saltmarsh, a second fishing ground with its own six fish.
- The Sundered Map: a five-chapter story run by Foreman Gutch and Maren. Chapters need levels,
  map pieces and curios, and they open the Saltmarsh and the Hollow.
- The Hollow: the sealed lowest level of the mine, a harder expedition with richer finds.
- Street houses on Lantern Row: buy a deed with Emblems (they are burned); your cabin gets an
  address and anyone can walk the street and visit.
- Seasons: eight weeks each, a free 20-tier track fed by every skill's XP, and a cape you can
  only earn that season.

Nothing here mints Emblems.
"""
import random

S = TL = TC = None

PROJECT_SCALE = 1.0
PROJECTS = {
    'bakery': {'name': 'The Old Bakery', 'needs': {'coal': 600, 'iron': 150},
               'gives': 'Tilda the baker moves in: a warm loaf every day (+10% XP for 30 minutes).'},
    'watchtower': {'name': 'The Watchtower', 'needs': {'iron': 300, 'crystal': 60},
                   'gives': 'A lookout on the hill: +15% loot from every town monster.'},
    'ferry': {'name': 'The Ferry', 'needs': {'coal': 1200, 'iron': 500, 'crystal': 100, 'void': 5},
              'gives': 'A boat across the lake to the Saltmarsh, a whole new fishing ground.'},
}
PROJECT_ORDER = ['bakery', 'watchtower', 'ferry']
DONOR_SATCHEL_SHARE = 0.02          # give at least 2% of a project to get a satchel when it is done
BREAD_SECS, BREAD_MULT = 30 * 60, 1.10
WATCH_LOOT = 0.15

MARSH_FISH = ['Reed Darter', 'Bog Perch', 'Mudskipper King', 'Silver Eel', 'Marsh Lantern', 'The Grey Lady']

CHAPTERS = [
    {'id': 1, 'title': "The Foreman's Worry",
     'story': "Gutch has found old survey stakes in the deep veins, marked with a sign nobody in town knows. "
              "He wants a steady hand to look into it.",
     'needs': [('skill', 'mining', 5, 'Mining level 5'), ('scraps_or_pieces', 3, 'Find 3 map scraps')],
     'reward': {'ore': {'iron': 20}, 'satchel': True}},
    {'id': 2, 'title': 'Lines on Old Paper',
     'story': "Maren matches the stakes to a map of the valley from before the cave-in. The lake was never the edge "
              "of the world. There was a ferry.",
     'needs': [('pieces', 1, 'Have 1 map piece'), ('total', 20, 'Total level 20')],
     'reward': {'ore': {'crystal': 8}, 'satchel': False}},
    {'id': 3, 'title': 'Across the Water',
     'story': "With the ferry mended, the far shore is close enough to smell. Reeds, salt and something singing in the mist.",
     'needs': [('project', 'ferry', 'The town finishes the Ferry'), ('pieces', 2, 'Have 2 map pieces')],
     'reward': {'ore': {'crystal': 12}, 'satchel': True, 'title': 'Wayfarer'}},
    {'id': 4, 'title': 'Under the Seal',
     'story': "The map shows a level below the deepest vein, sealed after the cave-in. The seal answers to a rift pearl.",
     'needs': [('skill', 'mining', 15, 'Mining level 15'), ('pieces', 3, 'Have 3 map pieces'),
               ('curio', 'Rift Pearl', 'Find the Rift Pearl curio')],
     'reward': {'ore': {'void': 2}, 'satchel': True, 'unlock': 'hollow'}},
    {'id': 5, 'title': 'The Hollow Below',
     'story': "In the Hollow the walls hum like the crystal in the square. Whatever cut this valley off is down here.",
     'needs': [('hollow', 10, 'Reach floor 10 of the Hollow'), ('pieces', 4, 'Have 4 map pieces')],
     'reward': {'ore': {'void': 5}, 'satchel': True, 'title': 'Valley Walker', 'cape': True}},
]

HOUSE_PRICE = 400
STREET = 'Lantern Row'
STREET_MAX = 60

SEASON_DAYS = 56
SEASON_TIERS = 20
SEASON_XP_PER_TIER = 400
SEASON_THEMES = [('Ember', '#a8381e', '#ffb04a'), ('Tide', '#1e5a7a', '#7fe3d3'), ('Frost', '#3a5a8a', '#e8f4ff'),
                 ('Bloom', '#5a7a2a', '#ffd0e8')]


def install(g, tl, tc):
    global S, TL, TC
    TL, TC = tl, tc
    S = tl._NS(g)
    for i, f in enumerate(S.FISH[:len(MARSH_FISH)]):
        TL.FISH_ALIASES[MARSH_FISH[i]] = f[0]
    t = TL.T()
    for k, v in (('projects', {}), ('street', [])):
        t.setdefault(k, v)
    for pid in PROJECTS:
        t['projects'].setdefault(pid, {'have': {}, 'donors': {}, 'done': 0})
    TL.NPCS.update({'tilda': {'name': 'Tilda', 'role': 'Baker', 'kind': 'baker'},
                    'ferryman': {'name': 'Bosun Pell', 'role': 'Ferryman', 'kind': 'ferry'}})
    S.GET_AUTH.update({'/world': h_world, '/world/street': h_street})
    S.POST_AUTH.update({'/world/donate': h_donate, '/world/chapter': h_chapter, '/world/bread': h_bread,
                        '/world/house/buy': h_house_buy, '/world/season/claim': h_season_claim, '/world/spot': h_spot})
    P = S.POST_AUTH
    P['/fish/cast'] = _cast_wrap(P['/fish/cast'])
    P['/fish/reel'] = _reel_wrap(P['/fish/reel'])
    P['/expedition/start'] = _exp_start_wrap(P['/expedition/start'])
    P['/expedition/descend'] = _exp_descend_wrap(P['/expedition/descend'])
    TL.add_skill_xp = _season_wrap(TL.add_skill_xp)
    TL.xp_mult = _mult_wrap(TL.xp_mult)
    S._boss_reward = _watch_wrap(S._boss_reward)
    S.earned_titles = _titles_wrap(S.earned_titles)
    _talk = P['/town/talk']
    def h_talk(u, b):
        out = _talk(u, b)
        k = TL.NPCS.get(str(b.get('npc', '')), {}).get('kind')
        if isinstance(out, dict) and k in ('baker', 'ferry'):
            lines = out.setdefault('lines', [])
            if k == 'baker':
                lines.append("Fresh loaves every morning! One for you each day: you'll work 10% better for half an hour."
                             if done('bakery') else "The old bakery's still boarded up. Help the town rebuild it and I'll fire up the ovens.")
            else:
                lines.append("All aboard for the Saltmarsh!" if marsh_open(u) else
                             ("The ferry's ready, but Maren says you should read the old map first (chapter 3)." if done('ferry')
                              else "Ferry's a wreck. Planks, iron and crystal, that's what she needs. Everyone can chip in."))
        return out
    P['/town/talk'] = h_talk
    _town = S.GET_AUTH['/town']
    def h_town(u, q):
        out = _town(u, q)
        if isinstance(out, dict):
            out['world'] = world_view(u)
        return out
    S.GET_AUTH['/town'] = h_town


def now():
    return S.now()


def Wd(u):
    t = TL.L(u).setdefault('wd', {})
    for k, v in (('chapter', 0), ('titles', []), ('unlocks', []), ('bread_day', ''), ('spot', 'lake'), ('house', None),
                 ('season', {}), ('hollow_best', 0), ('cape', False)):
        t.setdefault(k, v)
    return t


def done(pid):
    return bool(TL.T()['projects'][pid]['done'])


def need_of(pid):
    return {o: max(1, int(round(n * PROJECT_SCALE))) for o, n in PROJECTS[pid]['needs'].items()}


# ---------------------------------------------------------------- town projects
def project_view(pid, u=None):
    p = TL.T()['projects'][pid]
    needs = need_of(pid)
    total_need = sum(needs.values())
    total_have = sum(min(p['have'].get(o, 0), n) for o, n in needs.items())
    donors = sorted(p['donors'].items(), key=lambda kv: -kv[1])
    names = [S.DB['users'][uid]['username'] for uid, n in donors if uid in S.DB['users']]
    v = {'id': pid, 'name': PROJECTS[pid]['name'], 'gives': PROJECTS[pid]['gives'], 'needs': needs, 'have': dict(p['have']),
         'frac': round(total_have / float(total_need), 4), 'done': bool(p['done']), 'donors': names[:20], 'n_donors': len(names)}
    if u is not None:
        v['mine'] = p['donors'].get(u['uid'], 0)
    return v


def h_donate(u, b):
    pid = str(b.get('project', ''))
    ore = str(b.get('ore', ''))
    amt = S.to_int(b.get('amount'), 0)
    if pid not in PROJECTS:
        raise S.ApiError('no_project')
    p = TL.T()['projects'][pid]
    if p['done']:
        raise S.ApiError('done', 'That project is finished. Thank you!')
    needs = need_of(pid)
    if ore not in needs:
        raise S.ApiError('not_needed', 'This project doesn\'t need that.')
    left = needs[ore] - p['have'].get(ore, 0)
    if left <= 0:
        raise S.ApiError('enough', 'They have all the %s they need.' % ore)
    if amt < 1:
        raise S.ApiError('bad_amount')
    amt = min(amt, left)
    if u['ore'][ore] < amt:
        raise S.ApiError('not_enough_ore', 'You don\'t have that much %s.' % ore)
    u['ore'][ore] -= amt
    p['have'][ore] = p['have'].get(ore, 0) + amt
    weight = {'coal': 1, 'iron': 2, 'crystal': 6, 'void': 30}[ore]
    p['donors'][u['uid']] = p['donors'].get(u['uid'], 0) + amt * weight
    TC.count(u, 'deeds')
    out = {'ok': True, 'given': amt}
    up = TL.add_skill_xp(u, 'mining', amt * weight)
    if up:
        out['skill_up'] = up
    if all(p['have'].get(o, 0) >= n for o, n in needs.items()):
        _finish(pid, u)
        out['finished'] = pid
    out['project'] = project_view(pid, u)
    S.save()
    return out


def _finish(pid, u):
    p = TL.T()['projects'][pid]
    p['done'] = int(now())
    total = float(sum(p['donors'].values())) or 1.0
    for uid, n in p['donors'].items():
        x = S.DB['users'].get(uid)
        if not x:
            continue
        if n / total >= DONOR_SATCHEL_SHARE:
            S.W(x)
            if x['satchels'] < S.SATCHEL_MAX:
                x['satchels'] += 1
        S.push_inbox(x, {'kind': 'news', 'text': '%s is finished! Your name is carved on it.' % PROJECTS[pid]['name']})
    TL.feed('%s is finished! %s' % (PROJECTS[pid]['name'], PROJECTS[pid]['gives']), 'project')
    S.sys_msg('%s is finished, thanks to %d players! %s' % (PROJECTS[pid]['name'], len(p['donors']), PROJECTS[pid]['gives']))
    TC.first(u, 'project_' + pid, 'one who placed the last stone of %s' % PROJECTS[pid]['name'])


def h_bread(u, b):
    if not done('bakery'):
        raise S.ApiError('not_open', 'The bakery isn\'t open yet. The town is still rebuilding it.')
    w = Wd(u)
    day = S.day_key()
    if w['bread_day'] == day:
        raise S.ApiError('had_bread', 'Tilda already gave you today\'s loaf.')
    w['bread_day'] = day
    TL.give_buff(u, 'bread', BREAD_SECS)
    S.save()
    return {'ok': True, 'secs': BREAD_SECS, 'brief': TL.brief(u)}


def _mult_wrap(fn):
    def w(u):
        m = fn(u)
        if TL.buff_left(u, 'bread'):
            m *= BREAD_MULT
        return m
    return w


def _watch_wrap(fn):
    def w(u, ev, share, mvp, final, escaped):
        out = fn(u, ev, share, mvp, final, escaped)
        if done('watchtower') and not escaped:
            rw = S.X(u).get('boss_reward') or {}
            for ore, q in list(rw.get('ore', {}).items()):
                add = int(round(q * WATCH_LOOT))
                if add:
                    u['ore'][ore] += add
                    rw['ore'][ore] = q + add
        return out
    return w


# ---------------------------------------------------------------- the Saltmarsh (fishing across the lake)
def marsh_open(u):
    return done('ferry') and Wd(u)['chapter'] >= 3


def h_spot(u, b):
    spot = str(b.get('spot', 'lake'))
    if spot not in ('lake', 'marsh'):
        raise S.ApiError('bad_spot')
    if spot == 'marsh' and not marsh_open(u):
        raise S.ApiError('no_ferry', 'The Saltmarsh opens when the Ferry is built and you finish chapter 3 of the Sundered Map.')
    Wd(u)['spot'] = spot
    S.save()
    return {'ok': True, 'spot': spot}


def _cast_wrap(fn):
    def w(u, b):
        if 'spot' in b:
            h_spot(u, {'spot': b.get('spot')})
        out = fn(u, b)
        if isinstance(out, dict):
            out['spot'] = Wd(u)['spot']
        return out
    return w


def _reel_wrap(fn):
    def w(u, b):
        out = fn(u, b)
        if not isinstance(out, dict) or not out.get('caught') or Wd(u)['spot'] != 'marsh' or out.get('legend'):
            return out
        names = [f[0] for f in S.FISH]
        old = out.get('fish') or out.get('name')
        if old in names:
            new = MARSH_FISH[names.index(old)]
            if u['fish'].get(old, 0) > 0:
                u['fish'][old] -= 1
            u['fish'][new] = u['fish'].get(new, 0) + 1
            for k in ('fish', 'name'):
                if out.get(k) == old:
                    out[k] = new
            out['marsh'] = True
            if new == MARSH_FISH[-1]:
                TL.feed('%s caught The Grey Lady in the Saltmarsh!' % u['username'], 'legend')
            S.save()
        return out
    return w


# ---------------------------------------------------------------- the Sundered Map
def _check(u, need):
    kind = need[0]
    c = TC.C(u)
    sk = TL.L(u)['skills']
    if kind == 'skill':
        have, goal = TL.skill_level(sk[need[1]]), need[2]
    elif kind == 'scraps_or_pieces':
        have, goal = c['scraps'] + c['pieces'] * TC.SCRAPS_PER_PIECE, need[1]
    elif kind == 'pieces':
        have, goal = c['pieces'], need[1]
    elif kind == 'total':
        have, goal = TL.total_level(u), need[1]
    elif kind == 'project':
        have, goal = (1 if done(need[1]) else 0), 1
    elif kind == 'curio':
        have, goal = (1 if c['curios'].get(need[1]) else 0), 1
    elif kind == 'hollow':
        have, goal = Wd(u)['hollow_best'], need[1]
    else:
        have, goal = 0, 1
    return {'text': need[-1], 'have': min(have, goal), 'need': goal, 'ok': have >= goal}


def chapter_view(u):
    w = Wd(u)
    nxt = w['chapter'] + 1
    out = {'done': w['chapter'], 'total': len(CHAPTERS), 'chapters': []}
    for ch in CHAPTERS:
        v = {'id': ch['id'], 'title': ch['title'], 'done': ch['id'] <= w['chapter']}
        if ch['id'] <= nxt:
            v['story'] = ch['story']
        if ch['id'] == nxt:
            v['needs'] = [_check(u, n) for n in ch['needs']]
            v['ready'] = all(x['ok'] for x in v['needs'])
            v['reward'] = ch['reward']
        out['chapters'].append(v)
    return out


def h_chapter(u, b):
    w = Wd(u)
    if w['chapter'] >= len(CHAPTERS):
        raise S.ApiError('finished', 'You\'ve finished the Sundered Map.')
    ch = CHAPTERS[w['chapter']]
    checks = [_check(u, n) for n in ch['needs']]
    if not all(x['ok'] for x in checks):
        raise S.ApiError('not_yet', 'Not yet: ' + ', '.join(x['text'] for x in checks if not x['ok']) + '.')
    w['chapter'] += 1
    rw = ch['reward']
    out = {'ok': True, 'chapter': w['chapter'], 'title': ch['title']}
    for o, n in rw.get('ore', {}).items():
        u['ore'][o] += n
    if rw.get('satchel'):
        S.W(u)
        if u['satchels'] < S.SATCHEL_MAX:
            u['satchels'] += 1
            out['satchel'] = u['satchels']
    if rw.get('title') and rw['title'] not in w['titles']:
        w['titles'].append(rw['title'])
    if rw.get('unlock') and rw['unlock'] not in w['unlocks']:
        w['unlocks'].append(rw['unlock'])
    if rw.get('cape') and not w['cape']:
        w['cape'] = True
        rec = S.IG.roll(S._seed('valley', u['uid']), family='cape', rarity='Mythic')
        rec['x'].update({'length': 0.88, 'hem': 'ragged', 'edge_trim': True, 'emblem': 'diamond', 'mantle': True, 'fur_collar': False})
        rec.update({'palette': 'Valley', 'pattern': 'fade', 'finish': 0.0, 'material': 'fine cloth', 'attrs': ['Glowing'],
                    'name': "Valley Walker's Cloak", 'colours': dict(main='#24324a', second='#3fd0bd', trim='#c8a030', glow='#7fe3d3')})
        item = S._new_item(u, rec, 'story', 'Earned by %s for finishing the Sundered Map' % u['username'], bound=True)
        out['item'] = S.item_view(item)
    TL.feed('%s finished chapter %d of the Sundered Map: %s.' % (u['username'], w['chapter'], ch['title']), 'story')
    if w['chapter'] == len(CHAPTERS):
        TC.first(u, 'story', 'first to finish the Sundered Map')
    S.save()
    return out


# ---------------------------------------------------------------- the Hollow (sealed lowest mine level)
def _exp_start_wrap(fn):
    def w(u, b):
        hollow = bool(b.get('hollow'))
        if hollow and 'hollow' not in Wd(u)['unlocks']:
            raise S.ApiError('sealed', 'The Hollow is sealed. Chapter 4 of the Sundered Map opens it.')
        out = fn(u, b)
        if isinstance(out, dict) and u.get('expedition'):
            u['expedition']['hollow'] = hollow
            out['hollow'] = hollow
        return out
    return w


def _exp_descend_wrap(fn):
    def w(u, b):
        e = u.get('expedition')
        hollow = bool(e and e.get('hollow'))
        out = fn(u, b)
        if hollow and isinstance(out, dict) and out.get('ok') is not False:
            fl = (out.get('expedition') or {}).get('floor') or (u.get('expedition') or {}).get('floor', 0)
            wd = Wd(u)
            wd['hollow_best'] = max(wd['hollow_best'], int(fl or 0))
            u['ore']['void'] += 1
            out['hollow_void'] = 1
            TC.roll_page(u, 'deep', TC.DROP['deep'], out)        # a second roll: the Hollow is richer
            if random.random() < 0.15:
                TC.C(u)['scraps'] += 1
                out['scrap'] = TC.C(u)['scraps']
            if wd['hollow_best'] >= 10:
                TC.first(u, 'hollow10', 'first to reach floor 10 of the Hollow')
            out['hollow'] = True
        return out
    return w


# ---------------------------------------------------------------- Lantern Row
def h_house_buy(u, b):
    w = Wd(u)
    if w['house']:
        raise S.ApiError('have_house', 'You already live on %s.' % STREET)
    street = TL.T()['street']
    if len(street) >= STREET_MAX:
        raise S.ApiError('street_full', 'Every house on the street is taken.')
    S.move(S.U(u['uid']), 'burn', HOUSE_PRICE, 'house_deed')
    no = len(street) + 1
    street.append({'uid': u['uid'], 'no': no, 't': int(now())})
    w['house'] = {'no': no, 'street': STREET}
    TL.feed('%s moved into No. %d %s.' % (u['username'], no, STREET), 'house')
    S.save()
    return {'ok': True, 'house': w['house'], 'balance': u['balance']}


def h_street(u, q):
    out = []
    for h in TL.T()['street']:
        x = S.DB['users'].get(h['uid'])
        if x:
            out.append({'no': h['no'], 'owner': x['username'], 'likes': int(S.X(x).get('likes') or 0)})
    return {'ok': True, 'street': STREET, 'houses': out, 'price': HOUSE_PRICE, 'mine': Wd(u)['house']}


# ---------------------------------------------------------------- seasons
def season_now(t=None):
    t = now() if t is None else t
    n = int(t // (SEASON_DAYS * 86400))
    theme = SEASON_THEMES[n % len(SEASON_THEMES)]
    ends = (n + 1) * SEASON_DAYS * 86400
    return {'n': n, 'name': '%s Season' % theme[0], 'theme': theme[0], 'colours': [theme[1], theme[2]], 'ends_in': int(ends - t)}


def season_rec(u):
    sn = season_now()
    s = Wd(u)['season']
    if s.get('n') != sn['n']:
        s.clear()
        s.update({'n': sn['n'], 'xp': 0, 'claimed': []})
    return s


def tier_reward(tier, theme):
    if tier == SEASON_TIERS:
        return {'kind': 'cape', 'text': '%s Season Cape' % theme}
    if tier % 5 == 0:
        return {'kind': 'satchel', 'text': 'A satchel'}
    ore = ['coal', 'iron', 'crystal'][tier % 3]
    return {'kind': 'ore', 'ore': ore, 'qty': {'coal': 40, 'iron': 15, 'crystal': 4}[ore] + tier,
            'text': '%d %s' % ({'coal': 40, 'iron': 15, 'crystal': 4}[ore] + tier, ore)}


def season_view(u):
    sn = season_now()
    s = season_rec(u)
    tier = min(SEASON_TIERS, s['xp'] // SEASON_XP_PER_TIER)
    return dict(sn, xp=s['xp'], tier=tier, tiers=SEASON_TIERS, per_tier=SEASON_XP_PER_TIER, claimed=list(s['claimed']),
                rewards=[dict(tier_reward(i, sn['theme']), tier=i) for i in range(1, SEASON_TIERS + 1)])


def _season_wrap(fn):
    def w(u, skill, n):
        up = fn(u, skill, n)
        if n > 0:
            season_rec(u)['xp'] += int(n)
        return up
    return w


def h_season_claim(u, b):
    s = season_rec(u)
    sn = season_now()
    tier = min(SEASON_TIERS, s['xp'] // SEASON_XP_PER_TIER)
    got = []
    out = {'ok': True}
    for i in range(1, tier + 1):
        if i in s['claimed']:
            continue
        rw = tier_reward(i, sn['theme'])
        if rw['kind'] == 'satchel':
            S.W(u)
            if u['satchels'] >= S.SATCHEL_MAX:
                break
            u['satchels'] += 1
            out['satchel'] = u['satchels']
        elif rw['kind'] == 'ore':
            u['ore'][rw['ore']] += rw['qty']
        elif rw['kind'] == 'cape':
            rec = S.IG.roll(S._seed('season', sn['n'], u['uid']), family='cape', rarity='Epic')
            rec['x'].update({'length': 0.74, 'hem': 'straight', 'edge_trim': True, 'emblem': 'circle', 'mantle': False, 'fur_collar': False})
            rec.update({'palette': sn['theme'], 'pattern': 'trimmed', 'finish': 0.0, 'material': 'fine cloth', 'attrs': [],
                        'name': '%s Season Cape' % sn['theme'],
                        'colours': dict(main=sn['colours'][0], second='#2a2420', trim=sn['colours'][1], glow=sn['colours'][1])})
            item = S._new_item(u, rec, 'season', 'Earned by %s in the %s' % (u['username'], sn['name']), bound=True)
            out['item'] = S.item_view(item)
        s['claimed'].append(i)
        got.append(dict(rw, tier=i))
    if not got:
        raise S.ApiError('nothing', 'Nothing new to claim. Earn XP in any skill to climb the season.')
    out['got'] = got
    S.save()
    return out


# ---------------------------------------------------------------- titles and the view
def _titles_wrap(fn):
    def w(u):
        base = list(fn(u))
        return base + [t for t in Wd(u)['titles'] if t not in base]
    return w


def world_view(u):
    w = Wd(u)
    return {'projects': [project_view(p, u) for p in PROJECT_ORDER], 'story': chapter_view(u), 'marsh_open': marsh_open(u),
            'spot': w['spot'], 'hollow': 'hollow' in w['unlocks'], 'hollow_best': w['hollow_best'], 'house': w['house'],
            'house_price': HOUSE_PRICE, 'street': STREET, 'street_count': len(TL.T()['street']),
            'bread_ready': done('bakery') and w['bread_day'] != S.day_key(), 'season': season_view(u)}


def h_world(u, q):
    S.save()
    return dict(world_view(u), ok=True)
