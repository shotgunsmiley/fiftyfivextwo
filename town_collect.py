"""fiftyfiveXtwo 1.6 COLLECTIONS: things to chase for weeks.

Installed by server.py right after town_life, with `town_collect.install(globals())`.

- The Curio Book: 30 rare finds on 6 pages (mine, lake, deep, duels, hunts, town). A full page
  is a title; the whole book is the Curator's Mantle. Duplicates turn into map scraps.
- Map scraps (Maren the Cartographer): 10 make a map piece. Pieces open the Sundered Map (1.7).
- Legendary fish: buy bait from Nettle, fish in the hour a legend is about, and three named
  fish can bite. All three is a title and a satchel.
- Rekindle: a level 30 skill can go back to 1 for a star (up to 5 per skill).
- World firsts: the first player to do something big gets their name on the plaque.
- The Town Charter: 7 weekly goals. 5 = a satchel, 7 = a stamp, 10 stamps = a title and a torc.
- Haldor the Smith's weekly commission: your name on the Wall of Makers.
- The Wandering Merchant's weekend riddle.
- Rosalind's seeds and your garden plot (4 pots, ready in 4 hours).
- The spectator stand: call the winner of a live duel for a little ore.
- Apprentices: a mentor gets a satchel each time their apprentice reaches a new total level.
- Monster tiers: every monster the town beats makes the next one tougher and richer, weekly.

Nothing here mints Emblems.
"""
import random

S = None
TL = None

PAGES = [
    ('mine', 'The Mine', 'Rockhound', ['Fern Fossil', 'Bent Silver Coin', "Miner's Lucky Bolt", 'Petrified Bootprint', 'Singing Geode']),
    ('lake', 'The Lake', 'Legend Angler', ['Glass Pike', 'Ember Koi', 'Old Whiskers', 'Spiral Shell', 'Drowned Bell']),
    ('deep', 'The Deep', 'Deepfinder', ['Newt Skull', 'Lantern Moss', 'Rift Pearl', 'Ancient Tally Stick', 'Echo Stone']),
    ('duel', 'Sand Duel', 'Sandblooded', ['Cracked Training Sword', "Varga's Old Ribbon", 'Jar of Arena Sand', "Rival's Glove", 'Golden Hourglass']),
    ('hunt', 'The Hunts', 'Beastkeeper', ['Golem Pebble', 'Wyrm Scale', 'Spool of Spider Silk', 'Jar of Wraith Wisp', 'Drake Ember']),
    ('town', 'The Town', 'Pillar of the Town', ['Wishing Coin', 'Rusty Lamp Key', "Crier's Hand Bell", 'Stew Ladle', 'Pressed Moonbloom']),
]
PAGE_OF = {c: p[0] for p in PAGES for c in p[3]}
LEGENDS = ['Glass Pike', 'Ember Koi', 'Old Whiskers']
HUNT_CURIO = {'golem': 'Golem Pebble', 'wyrm': 'Wyrm Scale', 'spider': 'Spool of Spider Silk', 'wraith': 'Jar of Wraith Wisp',
              'drake': 'Drake Ember'}
DROP = {'mine': 0.015, 'deep': 0.06, 'lake': 0.03, 'duel': 0.10, 'town': 0.05}
SCRAP_DROP = {'mine': 0.03, 'deep': 0.08, 'lake': 0.03}
SCRAPS_PER_PIECE = 10
BAIT_COST = {'crystal': 2}
LEGEND_CHANCE = 0.30
REKINDLE_MAX = 5
PLOT_SIZE = 4
GROW_SECS = 4 * 3600
SEED_COLOURS = ['red', 'blue', 'yellow', 'purple', 'orange', 'pastel', 'rainbow']
PREDICT_DAILY = 10
MONSTER_RANK_MAX = 10
CHARTER_POOL = [
    ('veins', 'Clear 15 veins', 15), ('fish', 'Catch 10 fish', 10), ('forge', 'Forge, repair or upgrade 2 times', 2),
    ('games', 'Play 5 skill games', 5), ('deeds', 'Do 3 good deeds in town (well, lamps, contracts, sparring)', 3),
    ('boss', 'Hit the town monster 10 times', 10), ('stash', 'Find a hidden stash from a rumour', 1),
    ('floors', 'Go down 5 expedition floors', 5), ('cook', 'Eat a meal at the Tavern', 1),
]
CHARTER_STAMPS_GOAL = 10
COMMISSION_POOL = [
    ({'iron': 30, 'crystal': 5}, 'A new set of tongs and a crystal-tipped chisel.'),
    ({'coal': 80, 'iron': 20}, 'Fuel and stock for a big order of miners\' picks.'),
    ({'iron': 40, 'void': 1}, 'A void-tempered hammer head. Mind your fingers.'),
    ({'crystal': 12, 'coal': 40}, 'Crystal lamps for the mine shaft.'),
]
RIDDLES = [
    ('I have a bucket but no hands, and I keep every wish you throw at me.', 'well'),
    ('I glow when phones wake, and I surge when the town fills me.', 'network'),
    ('Fire and hammer live here. Ore goes in, a pick comes out.', 'forge'),
    ('Stew, songs and gossip. Bram is never far away.', 'tavern'),
    ('Notices, bounties and the weekly cup are pinned to me.', 'board'),
    ('Hot sand, three pits and a healer next door.', 'arena'),
    ('Plant a seed, read the colours, hope for the best.', 'garden'),
    ('Five figures stand still all day, dressed better than you.', 'tailor'),
    ('Warm air drifts up me, and the deep veins wait below.', 'mine'),
]
RIDDLE_CHOICES = ['well', 'network', 'forge', 'tavern', 'board', 'arena', 'garden', 'tailor', 'mine', 'market', 'exchange', 'hall']
RIDDLE_TRIES = 3
NEW_NPCS = {
    'maren': {'name': 'Maren', 'role': 'Cartographer', 'kind': 'maps'},
    'odile': {'name': 'Odile', 'role': 'Curio keeper', 'kind': 'curios'},
    'haldor': {'name': 'Haldor', 'role': 'Smith', 'kind': 'smith'},
    'merchant': {'name': 'Wandering Merchant', 'role': 'Weekend riddles', 'kind': 'riddle'},
}
TITLE_FIRSTS = 'First of Many'


def install(g, tl):
    global S, TL
    TL = tl
    S = tl._NS(g)
    TL.NPCS.update(NEW_NPCS)
    t = TL.T()
    for k, v in (('firsts', {}), ('makers', []), ('preds', {}), ('monster', {})):
        t.setdefault(k, v)
    S.GET_AUTH.update({'/town/collect': h_collect, '/town/duels': h_duels})
    S.POST_AUTH.update({'/town/assemble': h_assemble, '/town/bait': h_bait, '/town/rekindle': h_rekindle,
                        '/town/charter': h_charter, '/town/commission': h_commission, '/town/riddle': h_riddle,
                        '/town/seed': h_seed, '/town/plant': h_plant, '/town/harvest': h_harvest, '/town/predict': h_predict,
                        '/town/curio_cape': h_curio_cape, '/town/petal_tonic': h_petal_tonic})
    P = S.POST_AUTH
    P['/mine/strike'] = _after(P['/mine/strike'], _on_strike)
    P['/fish/reel'] = _after(P['/fish/reel'], _on_fish)
    P['/expedition/descend'] = _after(P['/expedition/descend'], _on_descend)
    for path, key in (('/forge', 'forge'), ('/repair', 'forge'), ('/upgrade', 'forge'), ('/practice/submit', 'games'),
                      ('/pvp/submit', 'games'), ('/ghost/submit', 'games'), ('/koth/submit', 'games'), ('/tournament/submit', 'games'),
                      ('/boss/strike', 'boss')):
        if path in P:
            P[path] = _after(P[path], _counter(key))
    for path in ('/town/well', '/town/lamp', '/town/contract', '/town/spar', '/town/drill', '/town/cook', '/town/search',
                 '/town/rival', '/town/talk'):
        P[path] = _after(P[path], _on_town(path))
    S.settle_match = _settle_wrap(S.settle_match)
    S._boss_finish = _boss_finish_wrap(S._boss_finish)
    S._boss_reward = _boss_reward_wrap(S._boss_reward)
    S.boss_now = _boss_now_wrap(S.boss_now)
    S.earned_titles = _titles_wrap(S.earned_titles)
    TL.add_skill_xp = _skill_wrap(TL.add_skill_xp)
    _town = S.GET_AUTH['/town']
    def h_town(u, q):
        out = _town(u, q)
        if isinstance(out, dict):
            out['collect'] = collect_brief(u)
        return out
    S.GET_AUTH['/town'] = h_town


# ---------------------------------------------------------------- player fields
def C(u):
    t = TL.L(u).setdefault('col', {})
    for k, v in (('curios', {}), ('scraps', 0), ('pieces', 0), ('bait', 0), ('stars', {}), ('wk', {}), ('stamps', 0),
                 ('charter', {}), ('riddle', {}), ('riddles', 0), ('seeds', 0), ('seed_day', ''), ('plot', []), ('petals', 0),
                 ('preds', {}), ('app', []), ('legend_done', False), ('cape', False)):
        t.setdefault(k, v)
    return t


def now():
    return S.now()


def _after(fn, hook):
    def w(u, b):
        out = fn(u, b)
        if isinstance(out, dict) and out.get('ok') is not False:
            hook(u, b, out)
        return out
    return w


def count(u, key, n=1):
    c = C(u)
    week = S.week_key()
    wk = c['wk'].setdefault(week, {})
    c['wk'] = {week: wk}
    wk[key] = wk.get(key, 0) + n


def _counter(key):
    def h(u, b, out):
        if key == 'games' and not (out.get('score') is not None or out.get('match')):
            return
        count(u, key)
    return h


# ---------------------------------------------------------------- the Curio Book and scraps
def give_curio(u, name, out=None):
    c = C(u)
    if c['curios'].get(name):
        c['scraps'] += 1
        if out is not None:
            out['scrap'] = c['scraps']
        return False
    c['curios'][name] = int(now())
    page = PAGE_OF[name]
    if out is not None:
        out['curio'] = {'name': name, 'page': page}
    TL.feed('%s found a curio: %s.' % (u['username'], name), 'curio')
    pg = next(p for p in PAGES if p[0] == page)
    if all(c['curios'].get(x) for x in pg[3]):
        first(u, 'page_' + page, 'first to fill the %s page of the Curio Book' % pg[1])
        TL.feed('%s filled the %s page of the Curio Book!' % (u['username'], pg[1]), 'curio')
    return True


def roll_page(u, page, chance, out, r=random):
    if r.random() >= chance:
        return
    pg = next(p for p in PAGES if p[0] == page)
    pool = [x for x in pg[3] if x not in LEGENDS and x not in HUNT_CURIO.values()]
    give_curio(u, r.choice(pool), out)


def roll_scrap(u, src, out, r=random):
    if r.random() < SCRAP_DROP.get(src, 0):
        C(u)['scraps'] += 1
        out['scrap'] = C(u)['scraps']


def _on_strike(u, b, out):
    if out.get('cleared') and not u.get('flagged'):
        count(u, 'veins')
        roll_page(u, 'mine', DROP['mine'] * 4, out)      # per cleared vein
        roll_scrap(u, 'mine', out)


def _on_fish(u, b, out):
    if not out.get('caught'):
        return
    count(u, 'fish')
    c = C(u)
    if c['bait'] > 0:
        c['bait'] -= 1
        out['bait'] = c['bait']
        leg = legend_now()
        if leg and random.random() < LEGEND_CHANCE:
            u['fish'][leg] = u['fish'].get(leg, 0) + 1
            out['legend'] = leg
            new = give_curio(u, leg, out)
            if new:
                TL.feed('%s landed the legendary %s!' % (u['username'], leg), 'legend')
                first(u, 'legend', 'first to land a legendary fish')
            if all(c['curios'].get(x) for x in LEGENDS) and not c['legend_done']:
                c['legend_done'] = True
                S.W(u)
                if u['satchels'] < S.SATCHEL_MAX:
                    u['satchels'] += 1
                    out['satchel'] = u['satchels']
            S.save()
            return
    roll_page(u, 'lake', DROP['lake'], out)
    roll_scrap(u, 'lake', out)


def _on_descend(u, b, out):
    count(u, 'floors')
    roll_page(u, 'deep', DROP['deep'], out)
    roll_scrap(u, 'deep', out)


def _on_town(path):
    def h(u, b, out):
        if path == '/town/talk':
            _talk_lines(u, str(b.get('npc')), out)
            if str(b.get('npc')) == 'rosalind':
                c = C(u)
                day = S.day_key()
                if c['seed_day'] != day:
                    c['seed_day'] = day
                    c['seeds'] += 1
                    out['seed'] = c['seeds']
                    out.setdefault('lines', []).append('Here, take a seed for your pots. Come back tomorrow for another.')
            return
        if path == '/town/search':
            if out.get('found'):
                count(u, 'stash')
                C(u)['scraps'] += 1
                out['scrap'] = C(u)['scraps']
                if random.random() < 0.2:
                    C(u)['seeds'] += 1
                    out['seed'] = C(u)['seeds']
            return
        if path == '/town/cook':
            count(u, 'cook')
        else:
            count(u, 'deeds')
        if path in ('/town/spar', '/town/drill', '/town/rival'):
            roll_page(u, 'duel', DROP['duel'], out)
        else:
            roll_page(u, 'town', DROP['town'], out)
    return h


def _talk_lines(u, npc, out):
    c = C(u)
    k = TL.NPCS.get(npc, {}).get('kind')
    lines = out.setdefault('lines', [])
    if k == 'maps':
        lines.append("Bring me map scraps. They turn up in the mine, the deep and the lake. Ten scraps and I can draw you a piece "
                     "of the old valley map. You have %d scraps and %d pieces." % (c['scraps'], c['pieces']))
    elif k == 'curios':
        lines.append("Every odd thing you find has a place on my shelves. %d of %d so far. Fill a page and the town will know you for it."
                     % (len(c['curios']), sum(len(p[3]) for p in PAGES)))
    elif k == 'smith':
        cm = commission()
        lines.append("This week I need: %s. %s Work the anvil first, then bring it, and your name goes on my wall." % (
            ', '.join('%d %s' % (n, o) for o, n in cm['need'].items()), cm['why']))
    elif k == 'riddle':
        lines.append("A riddle for a traveller! Guess right and there's a satchel in it for you." if S.is_weekend()
                     else "I'm only in town at weekends. Come back Saturday for a riddle.")
    elif npc == 'nettle':
        lines.append("I also make legend bait: 2 crystal a pot. Fish with it in the right hour and something old might bite. "
                     "And bring me petals from your pots: 3 petals make a tonic too.")


def h_petal_tonic(u, b):
    c = C(u)
    lt = TL.L(u)
    if lt['tonics'] >= TL.TONIC_MAX:
        raise S.ApiError('tonics_full', 'You can only carry %d tonics.' % TL.TONIC_MAX)
    if c['petals'] < 3:
        raise S.ApiError('not_enough', 'A petal tonic takes 3 petals.')
    c['petals'] -= 3
    lt['tonics'] += 1
    S.save()
    return {'ok': True, 'tonics': lt['tonics'], 'petals': c['petals']}


def h_assemble(u, b):
    c = C(u)
    if c['scraps'] < SCRAPS_PER_PIECE:
        raise S.ApiError('not_enough', 'Maren needs %d scraps for a map piece. You have %d.' % (SCRAPS_PER_PIECE, c['scraps']))
    n = c['scraps'] // SCRAPS_PER_PIECE
    c['scraps'] -= n * SCRAPS_PER_PIECE
    c['pieces'] += n
    TL.feed('Maren pieced together %d more of %s\'s map.' % (n, u['username']), 'map')
    S.save()
    return {'ok': True, 'pieces': c['pieces'], 'scraps': c['scraps'], 'made': n}


def h_curio_cape(u, b):
    c = C(u)
    if c['cape']:
        raise S.ApiError('claimed', 'You already have the Curator\'s Mantle.')
    if not all(c['curios'].get(x) for p in PAGES for x in p[3]):
        raise S.ApiError('not_yet', 'Fill every page of the Curio Book first.')
    c['cape'] = True
    S.W(u)
    rec = S.IG.roll(S._seed('curator', u['uid']), family='cape', rarity='Mythic')
    rec['x'].update({'length': 0.86, 'hem': 'pointed', 'edge_trim': True, 'emblem': 'star', 'mantle': True, 'fur_collar': True})
    rec.update({'palette': 'Curator', 'pattern': 'trimmed', 'finish': 0.0, 'material': 'fine cloth', 'attrs': ['Glowing'],
                'name': "Curator's Mantle", 'colours': dict(main='#3a2a52', second='#c8a030', trim='#ffd36b', glow='#ffd36b')})
    item = S._new_item(u, rec, 'curio', 'Given by Odile to %s for a full Curio Book' % u['username'], bound=True)
    first(u, 'curator', 'first to fill the whole Curio Book')
    TL.feed('%s filled the whole Curio Book and wears the Curator\'s Mantle!' % u['username'], 'curio')
    S.save()
    return {'ok': True, 'item': S.item_view(item)}


# ---------------------------------------------------------------- legendary fish
def legend_now(t=None):
    """Which legend is about right now: each has one 2-hour window a day (UTC), different every day."""
    t = now() if t is None else t
    import time as _t
    hour = _t.gmtime(t).tm_hour
    for i, (name, start) in enumerate(legend_windows()):
        if start <= hour < start + 2:
            return name
    return None


def legend_windows(day=None):
    day = day or S.day_key()
    r = random.Random(S._seed('legends', day))
    starts = r.sample(range(0, 22, 2), 3)
    return list(zip(LEGENDS, starts))


def h_bait(u, b):
    c = C(u)
    if c['bait'] >= 10:
        raise S.ApiError('bait_full', 'You can carry 10 bait at most.')
    for o, n in BAIT_COST.items():
        if u['ore'][o] < n:
            raise S.ApiError('not_enough_ore', 'Legend bait costs 2 crystal ore.')
    for o, n in BAIT_COST.items():
        u['ore'][o] -= n
    c['bait'] += 1
    S.save()
    return {'ok': True, 'bait': c['bait']}


# ---------------------------------------------------------------- rekindle and world firsts
def first(u, key, label):
    f = TL.T()['firsts']
    if key in f:
        return False
    f[key] = {'name': u['username'], 'uid': u['uid'], 't': int(now()), 'label': label}
    TL.feed('WORLD FIRST: %s is the %s!' % (u['username'], label), 'first')
    S.sys_msg('WORLD FIRST! %s is the %s.' % (u['username'], label))
    return True


def _skill_wrap(fn):
    def w(u, skill, n):
        up = fn(u, skill, n)
        if up:
            lvl = up['level']
            if lvl >= TL.SKILL_CAP:
                first(u, 'cap_' + skill, 'first to reach %s level %d' % (TL.SKILL_NAMES[skill], TL.SKILL_CAP))
            tot = TL.total_level(u)
            for need in (60, 120, 180):
                if tot >= need:
                    first(u, 'total_%d' % need, 'first to reach total level %d' % need)
            _apprentice(u, tot)
        return up
    return w


def h_rekindle(u, b):
    skill = str(b.get('skill', ''))
    if skill not in TL.SKILLS:
        raise S.ApiError('bad_skill')
    sk = TL.L(u)['skills']
    if TL.skill_level(sk[skill]) < TL.SKILL_CAP:
        raise S.ApiError('not_yet', 'Reach level %d first.' % TL.SKILL_CAP)
    c = C(u)
    stars = c['stars'].get(skill, 0)
    if stars >= REKINDLE_MAX:
        raise S.ApiError('max_stars', 'That skill already has every star.')
    sk[skill] = 0
    c['stars'][skill] = stars + 1
    first(u, 'rekindle', 'first to Rekindle a skill')
    TL.feed('%s rekindled %s for star %d!' % (u['username'], TL.SKILL_NAMES[skill], stars + 1), 'star')
    S.save()
    return {'ok': True, 'skill': skill, 'stars': stars + 1}


# ---------------------------------------------------------------- the town charter
def charter_goals(week=None):
    week = week or S.week_key()
    r = random.Random(S._seed('charter', week))
    return [{'id': k, 'text': t, 'need': n} for k, t, n in r.sample(CHARTER_POOL, 7)]


def charter_view(u):
    c = C(u)
    week = S.week_key()
    wk = c['wk'].get(week, {})
    goals = []
    for g in charter_goals(week):
        g['have'] = min(g['need'], wk.get(g['id'], 0))
        goals.append(g)
    done = sum(1 for g in goals if g['have'] >= g['need'])
    cl = c['charter'].get(week, {})
    return {'goals': goals, 'done': done, 'satchel_claimed': bool(cl.get('satchel')), 'stamp_claimed': bool(cl.get('stamp')),
            'stamps': c['stamps'], 'stamps_goal': CHARTER_STAMPS_GOAL}


def h_charter(u, b):
    v = charter_view(u)
    c = C(u)
    week = S.week_key()
    cl = c['charter'].setdefault(week, {})
    c['charter'] = {week: cl}
    out = {'ok': True}
    if v['done'] >= 5 and not cl.get('satchel'):
        S.W(u)
        if u['satchels'] >= S.SATCHEL_MAX:
            raise S.ApiError('satchels_full', 'Open some satchels first.')
        cl['satchel'] = True
        u['satchels'] += 1
        out['satchel'] = u['satchels']
    if v['done'] >= 7 and not cl.get('stamp'):
        cl['stamp'] = True
        c['stamps'] += 1
        out['stamp'] = c['stamps']
        if c['stamps'] == CHARTER_STAMPS_GOAL:
            S.W(u)
            item = S._new_item(u, S._kit_rec('sunburst'), 'charter', 'Sealed by the Town Charter for %s: ten full weeks' % u['username'],
                               bound=True)
            out['item'] = S.item_view(item)
            TL.feed('%s earned their tenth Charter stamp!' % u['username'], 'charter')
    if len(out) == 1:
        raise S.ApiError('not_yet', 'Finish 5 goals for a satchel, all 7 for a stamp.')
    S.save()
    return out


# ---------------------------------------------------------------- the smith's commission
def commission(week=None):
    week = week or S.week_key()
    r = random.Random(S._seed('commission', week))
    need, why = r.choice(COMMISSION_POOL)
    return {'need': need, 'why': why}


def h_commission(u, b):
    c = C(u)
    week = S.week_key()
    if c['wk'].get(week, {}).get('commission'):
        raise S.ApiError('done', 'You already filled this week\'s commission.')
    if c['wk'].get(week, {}).get('forge', 0) < 1:
        raise S.ApiError('forge_first', 'Haldor wants to see you at the anvil first: forge, repair or upgrade something this week.')
    cm = commission(week)
    for o, n in cm['need'].items():
        if u['ore'][o] < n:
            raise S.ApiError('not_enough_ore', 'You need %d %s ore.' % (n, o))
    for o, n in cm['need'].items():
        u['ore'][o] -= n
    count(u, 'commission')
    mk = TL.T()['makers']
    mk.append({'name': u['username'], 'week': week})
    del mk[:-10]
    out = {'ok': True}
    u['gems']['sapphire'] = u['gems'].get('sapphire', 0) + 1
    up = TL.add_skill_xp(u, 'forging', 200)
    if up:
        out['skill_up'] = up
    TL.feed('%s filled Haldor\'s commission. Their name goes on the Wall of Makers.' % u['username'], 'smith')
    S.save()
    return out


# ---------------------------------------------------------------- the merchant's riddle
def riddle(weekend=None):
    weekend = weekend or S.week_key()
    r = random.Random(S._seed('riddle', weekend))
    q, a = r.choice(RIDDLES)
    choices = [a] + r.sample([x for x in RIDDLE_CHOICES if x != a], 5)
    r.shuffle(choices)
    return {'q': q, 'a': a, 'choices': choices}


def h_riddle(u, b):
    if not S.is_weekend():
        raise S.ApiError('not_weekend', 'The merchant only visits at weekends.')
    c = C(u)
    week = S.week_key()
    st = c['riddle'] if c['riddle'].get('week') == week else {'week': week, 'tries': 0, 'solved': False}
    c['riddle'] = st
    if st['solved']:
        raise S.ApiError('solved', 'You already solved this weekend\'s riddle.')
    if st['tries'] >= RIDDLE_TRIES:
        raise S.ApiError('no_tries', 'No more guesses this weekend.')
    st['tries'] += 1
    rd = riddle(week)
    if str(b.get('answer', '')) != rd['a']:
        S.save()
        return {'ok': True, 'right': False, 'tries_left': RIDDLE_TRIES - st['tries']}
    st['solved'] = True
    c['riddles'] += 1
    out = {'ok': True, 'right': True, 'riddles': c['riddles']}
    S.W(u)
    if u['satchels'] < S.SATCHEL_MAX:
        u['satchels'] += 1
        out['satchel'] = u['satchels']
    TL.feed('%s solved the Wandering Merchant\'s riddle.' % u['username'], 'riddle')
    S.save()
    return out


# ---------------------------------------------------------------- seeds and the garden plot
def h_seed(u, b):
    return {'ok': True, 'seeds': C(u)['seeds']}


def h_plant(u, b):
    c = C(u)
    if c['seeds'] < 1:
        raise S.ApiError('no_seeds', 'You have no seeds. Rosalind gives one a day.')
    if len(c['plot']) >= PLOT_SIZE:
        raise S.ApiError('plot_full', 'Every pot is full. Harvest first.')
    c['seeds'] -= 1
    colour = random.choice(SEED_COLOURS)
    c['plot'].append({'c': colour, 't': int(now())})
    S.save()
    return {'ok': True, 'plot': plot_view(u), 'seeds': c['seeds']}


def plot_view(u):
    return [{'c': p['c'], 'left': max(0, int(p['t'] + GROW_SECS - now()))} for p in C(u)['plot']]


def h_harvest(u, b):
    c = C(u)
    ready = [p for p in c['plot'] if now() >= p['t'] + GROW_SECS]
    if not ready:
        raise S.ApiError('not_ready', 'Nothing is ready yet.')
    c['plot'] = [p for p in c['plot'] if now() < p['t'] + GROW_SECS]
    got = {'petals': 0, 'ore': {}}
    out = {'ok': True}
    for p in ready:
        n = 3 if p['c'] == 'rainbow' else 1
        c['petals'] += n
        got['petals'] += n
        o = random.choice(['coal', 'iron', 'crystal'])
        q = {'coal': 10, 'iron': 5, 'crystal': 2}[o]
        u['ore'][o] += q
        got['ore'][o] = got['ore'].get(o, 0) + q
        if random.random() < 0.05:
            give_curio(u, 'Pressed Moonbloom', out)
    out.update({'got': got, 'petals': c['petals'], 'plot': plot_view(u)})
    S.save()
    return out


# ---------------------------------------------------------------- spectators
def h_duels(u, q):
    out = []
    for m in S.DB['matches'].values():
        if m.get('state') != 'active' or u['uid'] in m['players'] or len(m['subs']) >= 2:
            continue
        names = [S.DB['users'][x]['username'] for x in m['players'] if x in S.DB['users']]
        mine = TL.T()['preds'].get(m['id'], {}).get(u['uid'])
        out.append({'id': m['id'], 'game': m['game'], 'players': names, 'uids': m['players'], 'stake': m['stake'], 'my_pick': mine})
    c = C(u)
    day = S.day_key()
    return {'ok': True, 'duels': out[:12], 'left_today': PREDICT_DAILY - c['preds'].get(day, 0)}


def h_predict(u, b):
    m = S.DB['matches'].get(str(b.get('match', '')))
    pick = str(b.get('pick', ''))
    if not m or m.get('state') != 'active' or len(m['subs']) >= 2:
        raise S.ApiError('no_match', 'That duel is over.')
    if u['uid'] in m['players']:
        raise S.ApiError('own_duel', 'You can\'t call your own duel.')
    if pick not in m['players']:
        raise S.ApiError('bad_pick')
    if any(S.linked(u, S.DB['users'][x]) for x in m['players'] if x in S.DB['users']):
        raise S.ApiError('own_duel', 'You can\'t call a duel you\'re tied to.')
    c = C(u)
    day = S.day_key()
    c['preds'] = {day: c['preds'].get(day, 0)}
    if c['preds'][day] >= PREDICT_DAILY:
        raise S.ApiError('enough', 'You\'ve called enough duels for today.')
    p = TL.T()['preds'].setdefault(m['id'], {})
    if u['uid'] in p:
        raise S.ApiError('picked', 'You already called this one.')
    p[u['uid']] = pick
    c['preds'][day] += 1
    S.save()
    return {'ok': True}


def _settle_wrap(fn):
    def w(m):
        was = m.get('state')
        out = fn(m)
        preds = TL.T()['preds'].pop(m.get('id'), None) if was == 'active' and m.get('state') != 'active' else None
        if preds:
            winner = (m.get('result') or {}).get('winner')
            for uid, pick in preds.items():
                x = S.DB['users'].get(uid)
                if not x or not winner or pick not in S.DB['users']:
                    continue
                if S.DB['users'][pick]['username'] == winner:
                    x['ore']['iron'] += 3
                    TL.add_skill_xp(x, 'duels', 10)
                    S.push_inbox(x, {'kind': 'news', 'text': 'You called it: %s won. +3 iron.' % winner})
        # old predictions on duels that ended some other way
        tp = TL.T()['preds']
        for k in [k for k in tp if S.DB['matches'].get(k, {}).get('state') != 'active']:
            del tp[k]
        return out
    return w


# ---------------------------------------------------------------- apprentices
APP_MILESTONES = [15, 30, 60]


def _apprentice(u, tot):
    mid = u.get('mentor')
    if not mid or mid not in S.DB['users']:
        return
    c = C(u)
    for need in APP_MILESTONES:
        if tot >= need and need not in c['app']:
            c['app'].append(need)
            mentor = S.DB['users'][mid]
            S.W(mentor)
            # a mentor and an apprentice on the same phone or network are one person: no satchel
            if mentor['satchels'] < S.SATCHEL_MAX and not S.linked(u, mentor):
                mentor['satchels'] += 1
            u['ore']['iron'] += need
            S.push_inbox(mentor, {'kind': 'news', 'text': 'Your apprentice %s reached total level %d. A satchel for you.' % (u['username'], need)})
            S.push_inbox(u, {'kind': 'news', 'text': 'Total level %d! Your mentor gets a satchel and you get %d iron.' % (need, need)})
            TL.feed('%s\'s apprentice %s reached total level %d.' % (mentor['username'], u['username'], need), 'mentor')


# ---------------------------------------------------------------- monster tiers
def monster_rank():
    mo = TL.T()['monster']
    week = S.week_key()
    if mo.get('week') != week:
        mo.clear()
        mo.update({'week': week, 'rank': 0, 'wins': 0})
    return mo


def _boss_now_wrap(fn):
    base = S.BOSS_BASE_HP

    def w():
        S.BOSS_BASE_HP = int(base * (1 + 0.15 * monster_rank()['rank']))
        try:
            return fn()
        finally:
            S.BOSS_BASE_HP = base
    return w


def _boss_finish_wrap(fn):
    def w(ev, escaped):
        live = ev.get('state') in ('live', 'countdown')
        out = fn(ev, escaped)
        if live:
            mo = monster_rank()
            if escaped:
                mo['rank'] = max(0, mo['rank'] - 1)
            else:
                mo['wins'] += 1
                mo['rank'] = min(MONSTER_RANK_MAX, mo['rank'] + 1)
                TL.feed('The town beat the monster! Monster rank %d: the next one is tougher, and richer.' % mo['rank'], 'boss')
        return out
    return w


def _boss_reward_wrap(fn):
    def w(u, ev, share, mvp, final, escaped):
        out = fn(u, ev, share, mvp, final, escaped)
        rank = monster_rank()['rank']
        rw = S.X(u).get('boss_reward') or {}
        if rank and not escaped:
            for ore, q in list(rw.get('ore', {}).items()):
                add = int(round(q * 0.1 * rank))
                if add:
                    u['ore'][ore] += add
                    rw['ore'][ore] = q + add
        if not escaped:
            name = HUNT_CURIO.get(ev.get('monster'))
            if name and (mvp or random.random() < 0.35):
                if give_curio(u, name):
                    rw['curio'] = name
        TL.add_skill_xp(u, 'hunting', 30 if not escaped else 10)
        return out
    return w


# ---------------------------------------------------------------- titles
def my_titles(u):
    c = C(u)
    out = []
    for key, label, title, items in PAGES:
        if all(c['curios'].get(x) for x in items):
            out.append(title)
    if c['cape']:
        out.append('Curator')
    if c['riddles'] >= 4:
        out.append('Riddler')
    if c['stamps'] >= CHARTER_STAMPS_GOAL:
        out.append('Charter Keeper')
    if sum(c['stars'].values()) >= 1:
        out.append('Rekindled')
    for s in TL.SKILLS:
        if TL.skill_level(TL.L(u)['skills'][s]) >= TL.SKILL_CAP or c['stars'].get(s):
            out.append('Master of ' + TL.SKILL_NAMES[s])
    if any(f.get('uid') == u['uid'] for f in TL.T()['firsts'].values()):
        out.append(TITLE_FIRSTS)
    return out


def _titles_wrap(fn):
    def w(u):
        return list(fn(u)) + [t for t in my_titles(u) if t not in fn(u)]
    return w


# ---------------------------------------------------------------- the view
def collect_brief(u):
    c = C(u)
    pages = []
    for key, label, title, items in PAGES:
        pages.append({'id': key, 'name': label, 'title': title, 'items': [{'name': x, 'have': bool(c['curios'].get(x))} for x in items]})
    cm = commission()
    week = S.week_key()
    rd = riddle()
    rst = c['riddle'] if c['riddle'].get('week') == week else {'tries': 0, 'solved': False}
    return {'pages': pages, 'found': len(c['curios']), 'total': sum(len(p[3]) for p in PAGES), 'cape': c['cape'],
            'scraps': c['scraps'], 'pieces': c['pieces'], 'scraps_per_piece': SCRAPS_PER_PIECE,
            'bait': c['bait'], 'legend_now': legend_now(), 'legend_windows': [{'name': n, 'hour': h} for n, h in legend_windows()],
            'stars': c['stars'], 'charter': charter_view(u),
            'commission': {'need': cm['need'], 'why': cm['why'], 'done': bool(c['wk'].get(week, {}).get('commission')),
                           'forged': c['wk'].get(week, {}).get('forge', 0)},
            'makers': list(reversed(TL.T()['makers'])),
            'riddle': {'q': rd['q'], 'choices': rd['choices'], 'weekend': S.is_weekend(), 'tries_left': RIDDLE_TRIES - rst['tries'],
                       'solved': rst['solved'], 'solved_total': c['riddles']},
            'seeds': c['seeds'], 'petals': c['petals'], 'plot': plot_view(u), 'plot_size': PLOT_SIZE,
            'firsts': [dict(v, key=k) for k, v in sorted(TL.T()['firsts'].items(), key=lambda kv: kv[1]['t'])],
            'monster': {'rank': monster_rank()['rank'], 'wins': monster_rank()['wins']},
            'mentor': S.DB['users'][u['mentor']]['username'] if u.get('mentor') in S.DB['users'] else ''}


def h_collect(u, q):
    S.save()
    return dict(collect_brief(u), ok=True)
