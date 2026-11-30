"""fiftyfiveXtwo City War: two rival cities, a weekly tunnel race, and a live Saturday war.

Plan doc: "City War: weekly rivalry plan" (decisions as of 2026-11-29).

  CITIES    Emberhold (red) and Tidemark (blue): placeholder names. The game places every
            player; nobody picks. New players go to the city with fewer active players this
            week (ties: the poorer city). It is permanent, with one friend code in the first 24 h.
            A phone (device id) always lands in the city its first account got.
  TREASURY  Each city, in each world, has a treasury of Emblems held in the ledger as
            'city:<world>:<city>'. It fills from a 5% tithe on what players earn (node
            rewards and cup prizes), donations at the vault, and war results. Nobody can
            withdraw. No Emblems are ever created here: every Emblem moves from a player or
            from the other city.
  DIG       Sunday to Friday (Central time). Good mining strikes dig the tunnel. Last week's
            loser digs 15% faster. Daily cap per player.
  WAR CALL  Saturday 10 AM to 10 PM Central. Players sign up at their gate. When both cities
            have at least WAR_MIN fighters online, a 3 minute countdown starts.
  BATTLE    20 minutes in the Hollow Deep. Everyone has the same sword and the same stats.
            Tap an enemy: a ring closes in; tap in the gold zone for a 2x critical, the
            centre for a 3x perfect. A timed block halves a hit. Score: hold the Crystal,
            hold banner posts, knockouts, break the enemy gate. Opens with a Champion's Duel.
            Sides are capped to the smaller side; extras wait in reserve and rotate in.
  SPOILS    30% of the loser's treasury (20% / 10% on a 3+ win streak, never below the floor)
            goes straight to the winning fighters' accounts: half equally, half by score,
            capped at 3x the average share. If only one city shows up: 10% forfeit. If nobody
            does: 5% to the city that dug further.
  WORLDS    Each world has its own treasuries, dig and war. A player's city is the same in
            every world.
"""
import math, random, hashlib, datetime

S = None

# The Hollow Deep is the cavern under the mine (the phone draws the mine's rock with the war's
# markers on it), so everything sits inside its 8.5 m radius, clear of the vein rocks.
CITIES = {'ember': {'name': 'Emberhold', 'color': 'red', 'gate': (-7.0, 1.5)},
          'tide': {'name': 'Tidemark', 'color': 'blue', 'gate': (7.0, 1.5)}}
OTHER = {'ember': 'tide', 'tide': 'ember'}

TITHE = 0.05                            # taken from cup prizes paid out of 'pots' (game wins)
MINING_SHARE = 0.25                     # every Emblem mined also mints this much more into the miner's city treasury
MINING_REASONS = ('node reward', 'foreman buyback')   # the only ways new Emblems enter the game: mining
SHIELD_DAYS = 7                         # new players pay no tithe for their first week
FLOOR = 100                             # a war never takes a treasury below this

CUT = 0.30
STREAK_CUTS = {3: 0.20, 4: 0.10}        # 3rd straight win onward: 20%, then 10%
FORFEIT_CUT = 0.10
NOWAR_CUT = 0.05
FRIEND_HOURS = 24
FRIEND_GAP = 0.10

DIG_FEET = {'perfect': 3, 'great': 2, 'good': 1, 'miss': 0}
DIG_DAY_CAP = 400
UNDERDOG = 1.15

WAR_MIN = 2                             # fighters per city to start (rises later)
WAR_OPEN_H, WAR_CLOSE_H = 10, 22        # Saturday, Central time
COUNTDOWN = 180
BATTLE_SECS = 20 * 60
LATE_JOIN = 5 * 60
DUEL_SECS = 90
SPAWN_IN = 1.5                          # metres inside your own gate where you stand
EARLY_LEAD = 250
RESPAWN = 15.0
IDLE_KICK = 120.0
PAY_MIN_SECS = 10 * 60
PAY_MIN_AGE_DAYS = 14

HP = 100
DMG = {'glance': 4, 'normal': 10, 'crit': 20, 'perfect': 30}
RING_BASE = 1.0                         # seconds for the ring to close
RING_JITTER = 0.15
LAG_ALLOW = 0.45                        # seconds a phone's tap may arrive after the ring
SWING_CD = 0.6
REACH = 2.6
BLOCK_SECS = 0.35
BLOCK_CD = 1.2
CRYSTAL = (0.0, 1.5)
CRYSTAL_R = 2.2
POSTS = [(-4.5, 5.5), (4.5, 5.5), (0.0, -3.5)]
POST_R = 1.5
GATE_HP = 600
GATE_DIG_BONUS = 200
PTS = {'crystal': 3, 'post': 1, 'ko': 5, 'ko_crit': 3, 'gate': 40, 'gate_hit': 0}
SCORE_EVERY = 10.0
PERFECT_FLAG = 0.85                     # perfect-hit rate that gets an account looked at
PERFECT_FLAG_MIN = 30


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


# ---------------------------------------------------------------- time (Central)
def central(t=None):
    t = S.now() if t is None else t
    try:
        import zoneinfo
        return datetime.datetime.fromtimestamp(t, zoneinfo.ZoneInfo('America/Chicago'))
    except Exception:
        return datetime.datetime.utcfromtimestamp(t - 6 * 3600)


def week_of(t=None):
    """The war week: Sunday 00:00 to Saturday 23:59 Central. Keyed by its Sunday."""
    d = central(t).date()
    sunday = d - datetime.timedelta(days=(d.weekday() + 1) % 7)
    return sunday.isoformat()


def phase(t=None):
    c = central(t)
    if c.weekday() == 5:                # Saturday
        if c.hour < WAR_OPEN_H:
            return 'dig_closed'
        if c.hour < WAR_CLOSE_H:
            return 'war_call'
        return 'spoils'
    return 'dig'


def war_close_ts(t=None):
    c = central(t)
    close = c.replace(hour=WAR_CLOSE_H, minute=0, second=0, microsecond=0)
    return close.timestamp()


# ---------------------------------------------------------------- state
def CW():
    d = S.DB.setdefault('citywar', {})
    d.setdefault('worlds', {})
    d.setdefault('devices', {})         # device hash -> city
    d.setdefault('active', {})          # week -> {city: n} snapshot used for placement
    d.setdefault('launched', False)
    return d


def W(world):
    w = CW()['worlds'].setdefault(str(world), {})
    wk = week_of()
    if w.get('week') != wk:
        _new_week(world, w, wk)
    return w


def _new_week(world, w, wk):
    old = w.get('week')
    if old:
        _settle_week(world, w)
    hist = w.get('history', [])
    w.clear()
    w.update({'week': wk, 'dig': {'ember': 0, 'tide': 0}, 'dig_by': {}, 'dig_day': {}, 'signups': {}, 'reached': {},
              'war': None, 'settled': False, 'history': hist[-20:]})


def acct(world, city):
    return 'city:%s:%s' % (world, city)


def treasury(world, city):
    return S._bal_get(acct(world, city))


def worlds():
    return list(getattr(S, 'WORLDS_OPEN', (1,))) or [1]


def _streak(w, city):
    n = 0
    for h in reversed(w.get('history', [])):
        if h.get('winner') == city and h.get('kind') == 'war':
            n += 1
        else:
            break
    return n


def last_loser(w):
    for h in reversed(w.get('history', [])):
        if h.get('winner'):
            return OTHER[h['winner']]
    return None


# ---------------------------------------------------------------- placement
def _active_counts():
    cut = S.now() - 7 * 86400
    n = {'ember': 0, 'tide': 0}
    for x in S.DB['users'].values():
        c = x.get('city')
        if c in n and x.get('last_seen', 0) >= cut:
            n[c] += 1
    return n


def placement_counts():
    snap = CW()['active']
    wk = week_of()
    if wk not in snap:
        snap.clear()
        snap[wk] = _active_counts()
    return snap[wk]


def _launch_split():
    """One time, when City War arrives: split existing players evenly, alternating by how active they are."""
    cw = CW()
    if cw['launched']:
        return
    cw['launched'] = True
    xs = [x for x in S.DB['users'].values() if not x.get('city')]
    xs.sort(key=lambda x: (-(x.get('last_seen', 0) // 86400), -x.get('xp', 0), x['uid']))
    for i, x in enumerate(xs):
        x['city'] = 'ember' if i % 2 == 0 else 'tide'
        x['city_t'] = S.now()
        x['city_how'] = 'launch'


def _dev(b):
    raw = str((b or {}).get('dev', '')).strip()[:200]
    return hashlib.sha256(('fxt-dev:' + raw).encode()).hexdigest()[:24] if len(raw) >= 8 else ''


def place(u, b=None):
    """Give u a city if they have none. Returns the city key."""
    if u.get('city') in CITIES:
        dv = _dev(b)
        if dv:
            u.setdefault('city_devs', [])
            if dv not in u['city_devs']:
                u['city_devs'] = (u['city_devs'] + [dv])[-4:]
            if dv not in CW()['devices']:
                CW()['devices'][dv] = u['city']
        return u['city']
    dv = _dev(b)
    if dv:
        u['city_devs'] = [dv]
    devs = CW()['devices']
    if dv and dv in devs:
        city, how = devs[dv], 'device'
    else:
        n = placement_counts()
        if n['ember'] != n['tide']:
            city = 'ember' if n['ember'] < n['tide'] else 'tide'
        else:
            w = worlds()[0]
            te, tt = treasury(w, 'ember'), treasury(w, 'tide')
            city = 'ember' if te < tt else ('tide' if tt < te else random.choice(['ember', 'tide']))
        how = 'balance'
        n[city] += 1
    u['city'] = city
    u['city_t'] = S.now()
    u['city_how'] = how
    if dv:
        devs.setdefault(dv, city)
    S.save()
    return city


def city_of(u):
    c = u.get('city')
    return c if c in CITIES else None


# ---------------------------------------------------------------- treasury hooks
def _shielded(uid):
    x = S.DB['users'].get(uid) or {}
    return S.now() - x.get('created', S.now()) < SHIELD_DAYS * 86400


def _move_wrap(fn):
    def move(src, dst, amount, reason, ref=''):
        fn(src, dst, amount, reason, ref)
        try:
            if not (isinstance(dst, str) and dst.startswith('u:')):
                return
            mined = src == 'mint' and reason in MINING_REASONS
            if not mined and src != 'pots':
                return
            uid = dst[2:]
            x = S.DB['users'].get(uid)
            if not x or not city_of(x):
                return
            if mined:
                # the miner keeps every Emblem; the city gets a share on top, minted by the same mining
                x['city_carry'] = x.get('city_carry', 0.0) + int(amount) * MINING_SHARE
                d = int(x['city_carry'])
                if d > 0:
                    x['city_carry'] -= d
                    fn('mint', acct(live_world(x), x['city']), d, 'city mining share', reason)
                    x['city_mined'] = x.get('city_mined', 0) + d
                return
            if _shielded(uid):
                return
            t = int(int(amount) * TITHE)
            if t <= 0:
                return
            c = live_world(x)
            fn(dst, acct(c, x['city']), t, 'city tithe', reason)
            x['tithe_paid'] = x.get('tithe_paid', 0) + t
        except Exception:
            S.traceback.print_exc()
    return move


def _bal_wrap(get_fn, add_fn):
    def _bal_get(a):
        if isinstance(a, str) and a.startswith('city:'):
            return S.DB['accounts'].get(a, 0)
        return get_fn(a)

    def _bal_add(a, delta):
        if isinstance(a, str) and a.startswith('city:'):
            S.DB['accounts'][a] = S.DB['accounts'].get(a, 0) + delta
            return
        add_fn(a, delta)
    return _bal_get, _bal_add


def live_world(x):
    try:
        c = S.live_of(x['uid'])
        if c is not None:
            return c.world
        return S._wid(x.get('world', 1))
    except Exception:
        return 1


def _pay_city(world, src_city, dst, amount, why):
    """Move up to amount from a city treasury, never below the floor. Returns what moved."""
    have = treasury(world, src_city)
    amount = int(min(amount, max(0, have - FLOOR)))
    if amount > 0:
        S.move(acct(world, src_city), dst, amount, why)
    return amount


# ---------------------------------------------------------------- dig
def _dig_wrap(fn):
    def h_mine_strike(u, b):
        out = fn(u, b)
        try:
            if out.get('ok') and city_of(u):
                ft = dig(u, out.get('quality', 'miss'))
                if ft:
                    out['dig_feet'] = ft
        except Exception:
            S.traceback.print_exc()
        return out
    return h_mine_strike


def dig(u, quality, extra=0):
    if phase() not in ('dig', 'dig_closed'):
        return 0
    feet = DIG_FEET.get(quality, 0) + extra
    if feet <= 0:
        return 0
    world = live_world(u)
    w = W(world)
    city = u['city']
    day = central().date().isoformat()
    key = '%s:%s' % (u['uid'], day)
    used = w['dig_day'].get(key, 0)
    if used >= DIG_DAY_CAP:
        return 0
    if last_loser(w) == city:
        feet = feet * UNDERDOG
    feet = min(feet, DIG_DAY_CAP - used)
    w['dig_day'][key] = used + feet
    w['dig'][city] = round(w['dig'][city] + feet, 2)
    w['dig_by'][u['uid']] = round(w['dig_by'].get(u['uid'], 0) + feet, 2)
    if len(w['dig_day']) > 20000:
        for k in [k for k in w['dig_day'] if not k.endswith(day)]:
            del w['dig_day'][k]
    return round(feet, 2)


# ---------------------------------------------------------------- the weekly settle
def _settle_week(world, w):
    """Called when a new week starts (or at 10 PM Saturday): forfeits and no-war weeks."""
    if w.get('settled'):
        return
    w['settled'] = True
    war = w.get('war')
    if war and war.get('state') == 'done':
        return
    if war and war.get('state') in ('countdown', 'battle'):
        _end_battle(world, w, war, 'time')
        return
    reached = w.get('reached', {})
    e, t = reached.get('ember'), reached.get('tide')
    if e and not t:
        _forfeit(world, w, 'ember')
    elif t and not e:
        _forfeit(world, w, 'tide')
    else:
        de, dt = w['dig']['ember'], w['dig']['tide']
        if de != dt and max(de, dt) > 0:
            win = 'ember' if de > dt else 'tide'
            got = _pay_city(world, OTHER[win], acct(world, win), treasury(world, OTHER[win]) * NOWAR_CUT, 'no-war week: deeper dig')
            w['history'].append({'week': w['week'], 'kind': 'nowar', 'winner': win, 'moved': got, 'dig': dict(w['dig'])})
        else:
            w['history'].append({'week': w['week'], 'kind': 'nowar', 'winner': None, 'moved': 0, 'dig': dict(w['dig'])})


def _forfeit(world, w, win):
    got = _pay_city(world, OTHER[win], acct(world, win), treasury(world, OTHER[win]) * FORFEIT_CUT, 'war forfeit')
    w['history'].append({'week': w['week'], 'kind': 'forfeit', 'winner': win, 'moved': got, 'dig': dict(w['dig'])})


def housekeeping():
    for world in worlds():
        w = W(world)
        war = w.get('war')
        if war and war['state'] in ('countdown', 'battle'):
            war_tick(world, w, war)
        elif phase() == 'spoils' and not w.get('settled'):
            _settle_week(world, w)
        elif phase() == 'war_call' and not war:
            _check_start(world, w)


# ---------------------------------------------------------------- War Call
def _online(uid):
    return S.live_of(uid) is not None


def signed(w, city, online_only=True):
    return [uid for uid, s in w['signups'].items() if s['city'] == city and (not online_only or _online(uid))]


def _check_start(world, w):
    if phase() != 'war_call' or w.get('war'):
        return
    n = {c: len(signed(w, c)) for c in CITIES}
    for c in CITIES:
        if n[c] >= WAR_MIN:
            w['reached'][c] = True
    if all(n[c] >= WAR_MIN for c in CITIES):
        w['war'] = {'state': 'countdown', 'go': S.now() + COUNTDOWN, 'world': world}


def h_signup(u, b):
    city = place(u, b)
    world = live_world(u)
    w = W(world)
    if phase() != 'war_call':
        raise S.ApiError('war_closed', 'The War Call opens Saturday from 10 AM to 10 PM Central.')
    war = w.get('war')
    if war and war['state'] == 'done':
        raise S.ApiError('war_over', 'This week\'s war is over. The next dig starts Sunday.')
    if war and war['state'] == 'battle' and S.now() - war['start'] > LATE_JOIN:
        raise S.ApiError('war_late', 'The battle is past its first %d minutes. Watch the score from the board.' % (LATE_JOIN // 60))
    if not _online(u['uid']):
        raise S.ApiError('not_online', 'Be in town to sign up, so the war can pull you in.')
    w['signups'][u['uid']] = {'city': city, 't': S.now()}
    _check_start(world, w)
    if war and war['state'] == 'battle':
        _join_battle(w, war, u['uid'], city)
    S.save()
    return {'ok': True, 'war': war_view(u)}


def h_unsign(u, b):
    w = W(live_world(u))
    w['signups'].pop(u['uid'], None)
    return {'ok': True}


# ---------------------------------------------------------------- the battle
def _fighter(uid, city):
    return {'uid': uid, 'city': city, 'hp': HP, 'down_until': 0, 'pts': 0, 'kos': 0, 'crits': 0, 'perfects': 0,
            'swings': 0, 'blocks': 0, 'joined': S.now(), 'secs': 0.0, 'last_act': S.now(), 'block_t': -99,
            'block_cd': 0, 'swing_cd': 0, 'ring': None, 'state': 'active', 'last_hit_by': None, 'seen': S.now()}


def _start_battle(world, w, war):
    war['state'] = 'battle'
    war['start'] = S.now()
    war['end'] = S.now() + BATTLE_SECS
    war['score'] = {'ember': 0, 'tide': 0}
    war['gate'] = {}
    lead = w['dig']['ember'] - w['dig']['tide']
    tot = max(1.0, w['dig']['ember'] + w['dig']['tide'])
    for c in CITIES:
        bonus = GATE_DIG_BONUS * max(0.0, (lead if c == 'ember' else -lead) / tot)
        war['gate'][c] = int(GATE_HP + bonus)
    war['f'] = {}
    war['reserve'] = {'ember': [], 'tide': []}
    war['last_score'] = S.now()
    war['crystal'] = None
    war['posts'] = [None for _ in POSTS]
    war['events'] = []
    on = {c: signed(w, c) for c in CITIES}
    cap = min(len(on['ember']), len(on['tide']))
    war['cap'] = cap
    for c in CITIES:
        order = sorted(on[c], key=lambda uid: w['signups'][uid]['t'])
        for i, uid in enumerate(order):
            war['f'][uid] = _fighter(uid, c)
            war['f'][uid]['ever_active'] = i < cap
            if i >= cap:
                war['f'][uid]['state'] = 'reserve'
                war['reserve'][c].append(uid)
    # the Champion's Duel: each city's deepest digger who is fighting
    champs = {}
    for c in CITIES:
        act = [uid for uid, f in war['f'].items() if f['city'] == c and f['state'] == 'active']
        if act:
            champs[c] = max(act, key=lambda uid: (w['dig_by'].get(uid, 0), -w['signups'][uid]['t']))
    war['champs'] = champs
    war['duel_until'] = S.now() + DUEL_SECS if len(champs) == 2 else 0
    _event(war, 'start', '')
    for uid in war['f']:
        _pull_in(uid, war['f'][uid]['city'])


def spawn(city):
    """Where a fighter stands at the start and after a knockout: just inside their own gate."""
    gx, gz = CITIES[city]['gate']
    return (gx - SPAWN_IN if gx > 0 else gx + SPAWN_IN, gz)


def _pull_in(uid, city):
    c = S.live_of(uid)
    if c is None:
        return
    gx, gz = spawn(city)
    with S.LIVE_LOCK:
        c.area = 'hollow'
        c.x, c.z, c.path, c.speed, c.t0 = gx, gz, [], 0.0, S.now()
        c.ver['m'] += 1


def _join_battle(w, war, uid, city):
    if uid in war['f']:
        return
    f = _fighter(uid, city)
    act = sum(1 for x in war['f'].values() if x['city'] == city and x['state'] == 'active')
    other = sum(1 for x in war['f'].values() if x['city'] == OTHER[city] and x['state'] == 'active')
    if act >= max(other, war['cap']):
        f['state'] = 'reserve'
        war['reserve'][city].append(uid)
    war['f'][uid] = f
    _pull_in(uid, city)


def _event(war, kind, text):
    war['events'].append({'t': round(S.now(), 2), 'k': kind, 'x': text})
    if len(war['events']) > 60:
        del war['events'][:len(war['events']) - 60]


def _pos(uid):
    c = S.live_of(uid)
    if c is None or c.area != 'hollow':
        return None
    x, z, _ = c.pos()
    return x, z


def _dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _bring_in(war, city):
    """The first fighter waiting in reserve steps in. Returns their uid or None."""
    q = war['reserve'][city]
    while q:
        nxt = q.pop(0)
        nf = war['f'].get(nxt)
        if nf and nf['state'] == 'reserve':
            nf['state'] = 'active'
            nf['ever_active'] = True
            nf['hp'], nf['down_until'], nf['last_act'] = HP, 0, S.now()
            return nxt
    return None


def _rotate(war, uid):
    """A knocked-out fighter makes room for the first one in reserve, and waits in reserve themselves."""
    f = war['f'][uid]
    if war['reserve'][f['city']] and f['state'] == 'active':
        _bring_in(war, f['city'])
        f['state'] = 'reserve'
        war['reserve'][f['city']].append(uid)


def war_tick(world, w, war):
    t = S.now()
    if war['state'] == 'countdown':
        if t >= war['go']:
            _start_battle(world, w, war)
        return
    # presence, idle kick, leaving
    for uid, f in list(war['f'].items()):
        if f['state'] == 'gone':
            continue
        if not _online(uid) or (S.live_of(uid).area != 'hollow'):
            _leave(war, uid, 'left')
            continue
        f['secs'] += max(0.0, t - f['seen'])
        f['seen'] = t
        if f['state'] == 'active' and t - f['last_act'] > IDLE_KICK:
            _leave(war, uid, 'idle')
        if f['down_until'] and t >= f['down_until']:
            f['down_until'] = 0
            f['hp'] = HP
            f['last_act'] = t
    # the Champion's Duel holds everyone else back
    if war.get('duel_until') and t >= war['duel_until']:
        war['duel_until'] = 0
        _event(war, 'duel', 'draw')
    # objectives every 10 seconds
    if t - war['last_score'] >= SCORE_EVERY and not war.get('duel_until'):
        war['last_score'] = t
        near = {'ember': 0, 'tide': 0}
        for uid, f in war['f'].items():
            p = _pos(uid)
            if f['state'] != 'active' or f['down_until'] or p is None:
                continue
            if _dist(p, CRYSTAL) <= CRYSTAL_R:
                near[f['city']] += 1
            for i, post in enumerate(POSTS):
                if _dist(p, post) <= POST_R:
                    war['posts'][i] = war['posts'][i] if _contested(war, post) else f['city']
        if near['ember'] != near['tide']:
            war['crystal'] = 'ember' if near['ember'] > near['tide'] else 'tide'
        if war['crystal']:
            war['score'][war['crystal']] += PTS['crystal']
        for owner in war['posts']:
            if owner:
                war['score'][owner] += PTS['post']
    lead = abs(war['score']['ember'] - war['score']['tide'])
    if t >= war['end'] or (lead >= EARLY_LEAD and t - war['start'] > 5 * 60):
        _end_battle(world, w, war, 'time' if t >= war['end'] else 'lead')


def _contested(war, post):
    cs = set()
    for uid, f in war['f'].items():
        p = _pos(uid)
        if f['state'] == 'active' and not f['down_until'] and p is not None and _dist(p, post) <= POST_R:
            cs.add(f['city'])
    return len(cs) > 1


def _leave(war, uid, why):
    f = war['f'].get(uid)
    if not f or f['state'] == 'gone':
        return
    if f['state'] == 'active':
        if not f['down_until']:
            war['score'][OTHER[f['city']]] += PTS['ko']        # leaving mid-fight counts as a knockout
            _event(war, 'left', S.DB['users'].get(uid, {}).get('username', ''))
        _bring_in(war, f['city'])
    elif uid in war['reserve'][f['city']]:
        war['reserve'][f['city']].remove(uid)
    f['was'] = f['state']
    f['state'] = 'gone'
    f['gone_why'] = why


def _fighter_of(u):
    for world in worlds():
        w = W(world)
        war = w.get('war')
        if war and war.get('state') == 'battle' and u['uid'] in war['f']:
            return world, w, war, war['f'][u['uid']]
    raise S.ApiError('no_battle', 'You are not in a battle right now.')


def h_ring(u, b):
    """Tap an enemy (or the enemy gate): the server starts a ring and says how long it takes to close."""
    world, w, war, f = _fighter_of(u)
    t = S.now()
    if f['state'] != 'active' or f['down_until']:
        raise S.ApiError('cannot_swing', 'You are down or in reserve.')
    if t < f['swing_cd']:
        raise S.ApiError('too_fast', 'Ready your sword.', 429)
    target = str(b.get('target', ''))[:40]
    if war.get('duel_until') and u['uid'] not in war['champs'].values():
        raise S.ApiError('duel_on', 'The Champion\'s Duel is on. Wait at your gate.')
    me = _pos(u['uid'])
    if me is None:
        raise S.ApiError('not_here', 'You are not in the Hollow Deep.')
    if target == 'gate':
        g = CITIES[OTHER[f['city']]]['gate']
        if _dist(me, g) > REACH + 2.0:
            raise S.ApiError('too_far', 'Get closer to their gate.')
        tid = 'gate'
    else:
        x = S.DB['users'].get(S.DB['names'].get(target.lower(), ''))
        if not x or x['uid'] not in war['f']:
            raise S.ApiError('no_target', 'They are not in this battle.')
        tf = war['f'][x['uid']]
        if tf['city'] == f['city'] or tf['state'] != 'active' or tf['down_until']:
            raise S.ApiError('no_target', 'You cannot hit them now.')
        if war.get('duel_until') and x['uid'] not in war['champs'].values():
            raise S.ApiError('duel_on', 'Only the champions fight during the duel.')
        tp = _pos(x['uid'])
        if tp is None or _dist(me, tp) > REACH + S.LIVE_SLACK:
            raise S.ApiError('too_far', 'Get closer.')
        tid = x['uid']
    d = round(RING_BASE * (1.0 + random.uniform(-RING_JITTER, RING_JITTER)), 3)
    f['ring'] = {'id': S.next_id('g'), 'target': tid, 't0': t, 'd': d}
    f['last_act'] = t
    return {'ok': True, 'ring': {'id': f['ring']['id'], 'd': d, 'gold': [0.80, 0.97], 'perfect': [0.86, 0.91]}}


def grade(frac):
    """Where in the ring the tap landed: 0 = start, 1 = closed."""
    if frac < 0.5:
        return 'glance'
    if 0.86 <= frac <= 0.91:
        return 'perfect'
    if 0.80 <= frac <= 0.97:
        return 'crit'
    if frac <= 1.10:
        return 'normal'
    return 'miss'


def h_strike(u, b):
    """Tap again: the phone says how far into the ring it tapped; the server checks it against its own clock."""
    world, w, war, f = _fighter_of(u)
    t = S.now()
    rg = f.get('ring')
    if not rg or rg['id'] != str(b.get('id', '')):
        raise S.ApiError('no_ring', 'Tap an enemy first.')
    f['ring'] = None
    elapsed = t - rg['t0']
    try:
        dt = float(b.get('dt', elapsed))
    except Exception:
        dt = elapsed
    # the phone cannot claim a tap later than the server saw it, or much earlier (lag allowance)
    if dt != dt or dt > elapsed + 0.05 or dt < elapsed - LAG_ALLOW or dt < 0:
        dt = elapsed
    g = grade(dt / rg['d'])
    f['swings'] += 1
    f['swing_cd'] = t + SWING_CD
    f['last_act'] = t
    if g == 'miss':
        return {'ok': True, 'hit': 'miss', 'dmg': 0}
    dmg = DMG[g]
    if g in ('crit', 'perfect'):
        f['crits'] += 1
    if g == 'perfect':
        f['perfects'] += 1
    _check_perfect_rate(u, f)
    out = {'ok': True, 'hit': g, 'dmg': dmg}
    if rg['target'] == 'gate':
        enemy = OTHER[f['city']]
        war['gate'][enemy] = max(0, war['gate'][enemy] - dmg)
        f['pts'] += 1 if g != 'glance' else 0
        if war['gate'][enemy] == 0 and not war.get('gate_broken_' + enemy):
            war['gate_broken_' + enemy] = True
            war['score'][f['city']] += PTS['gate']
            f['pts'] += PTS['gate']
            _event(war, 'gate', CITIES[enemy]['name'])
        out['gate'] = war['gate'][enemy]
        return out
    tf = war['f'].get(rg['target'])
    if not tf or tf['state'] != 'active' or tf['down_until']:
        return {'ok': True, 'hit': 'gone', 'dmg': 0}
    tp, me = _pos(rg['target']), _pos(u['uid'])
    if tp is None or me is None or _dist(me, tp) > REACH + S.LIVE_SLACK + 1.0:
        return {'ok': True, 'hit': 'too_far', 'dmg': 0}
    if t - tf['block_t'] <= BLOCK_SECS:
        dmg = int(math.ceil(dmg / 2.0))
        tf['blocks'] += 1
        out['blocked'] = True
    tf['hp'] -= dmg
    tf['last_hit_by'] = u['uid']
    out['dmg'] = dmg
    if g == 'perfect':
        tf['swing_cd'] = max(tf['swing_cd'], t + 0.8)           # stagger
    if tf['hp'] <= 0:
        tf['hp'] = 0
        tf['down_until'] = t + RESPAWN
        f['kos'] += 1
        pts = PTS['ko'] + (PTS['ko_crit'] if g in ('crit', 'perfect') else 0)
        f['pts'] += pts
        war['score'][f['city']] += pts
        nm = S.DB['users'].get(rg['target'], {}).get('username', '')
        _event(war, 'ko', '%s > %s' % (u['username'], nm))
        out['ko'] = nm
        gx, gz = spawn(tf['city'])
        c = S.live_of(rg['target'])
        if c is not None:
            with S.LIVE_LOCK:
                c.x, c.z, c.path, c.speed, c.t0 = gx, gz, [], 0.0, t
                c.ver['m'] += 1
        if war.get('duel_until') and rg['target'] in war['champs'].values():
            war['duel_until'] = 0
            war['crystal'] = f['city']
            _event(war, 'duel', CITIES[f['city']]['name'])
        _rotate(war, rg['target'])
    out['their_hp'] = tf['hp']
    return out


def _check_perfect_rate(u, f):
    if f['swings'] >= PERFECT_FLAG_MIN and f['perfects'] / float(f['swings']) >= PERFECT_FLAG and not f.get('flagged'):
        f['flagged'] = True
        try:
            reps = S.DB.setdefault('mod', {}).setdefault('reports', [])
            reps.append({'id': S.next_id('r'), 't': S.now(), 'from': 'anti-cheat', 'who': u['username'], 'reason': 'cheating',
                         'note': 'City War: %d perfect hits out of %d swings' % (f['perfects'], f['swings'])})
        except Exception:
            S.traceback.print_exc()


def h_block(u, b):
    world, w, war, f = _fighter_of(u)
    t = S.now()
    if t < f['block_cd']:
        raise S.ApiError('too_fast', 'Shield not ready.', 429)
    f['block_t'] = t
    f['block_cd'] = t + BLOCK_CD
    f['last_act'] = t
    return {'ok': True, 'until': BLOCK_SECS}


def _end_battle(world, w, war, why):
    war['state'] = 'done'
    war['ended'] = S.now()
    war['why'] = why
    sc = war.get('score', {'ember': 0, 'tide': 0})
    for uid, f in war.get('f', {}).items():
        c = S.live_of(uid)
        if c is not None and c.area == 'hollow':
            with S.LIVE_LOCK:
                c.area = 'town'
                c.ver['m'] += 1
    if sc['ember'] == sc['tide']:
        war['winner'] = None
        w['history'].append({'week': w['week'], 'kind': 'war', 'winner': None, 'score': dict(sc), 'moved': 0, 'dig': dict(w['dig'])})
        _marks(war, None)
        S.save()
        return
    win = 'ember' if sc['ember'] > sc['tide'] else 'tide'
    war['winner'] = win
    streak = _streak(w, win) + 1
    cut = CUT
    for n in sorted(STREAK_CUTS):
        if streak >= n:
            cut = STREAK_CUTS[n]
    lose = OTHER[win]
    prize = int(max(0, treasury(world, lose) - FLOOR) * cut)
    paid = payout(world, war, win, lose, prize)
    w['history'].append({'week': w['week'], 'kind': 'war', 'winner': win, 'score': dict(sc), 'moved': prize, 'cut': cut,
                         'paid': paid, 'dig': dict(w['dig']), 'why': why})
    _marks(war, win)
    S.save()


def eligible(war, win):
    out = []
    for uid, f in war['f'].items():
        if f['city'] != win:
            continue
        x = S.DB['users'].get(uid)
        if not x:
            continue
        if S.now() - x.get('created', S.now()) < PAY_MIN_AGE_DAYS * 86400:
            continue
        if f['secs'] < PAY_MIN_SECS:
            continue
        was_active = f.get('was', f['state']) == 'active' or f['swings'] > 0 or f.get('ever_active')
        if was_active and f['pts'] <= 0:
            continue
        out.append(uid)
    return out


def split(prize, scores):
    """Half equal, half by score, nobody above 3x the average share. Returns ({uid: amount}, leftover)."""
    uids = list(scores)
    if not uids or prize <= 0:
        return {}, prize
    n = len(uids)
    eq = prize // 2 // n
    pool = prize - eq * n
    tot = float(sum(max(0, scores[x]) for x in uids))
    shares = {}
    for x in uids:
        by = int(pool * (max(0, scores[x]) / tot)) if tot > 0 else pool // n
        shares[x] = eq + by
    cap = int(3 * prize / float(n))
    left = prize
    for x in uids:
        shares[x] = min(shares[x], cap)
        left -= shares[x]
    return shares, left


def payout(world, war, win, lose, prize):
    """Pays the winning fighters out of the losing city's treasury (no new Emblems)."""
    if prize <= 0:
        return {}
    uids = eligible(war, win)
    src = acct(world, lose)
    if not uids:
        S.move(src, acct(world, win), prize, 'war spoils (no eligible fighters)')
        return {}
    shares, left = split(prize, {x: war['f'][x]['pts'] for x in uids})
    paid = {}
    for uid, amt in shares.items():
        if amt > 0:
            S.move(src, S.U(uid), amt, 'war spoils', war.get('start', ''))
            paid[S.DB['users'][uid]['username']] = amt
    if left > 0:
        S.move(src, acct(world, win), left, 'war spoils over the cap')
    return paid


def _marks(war, win):
    for uid, f in war.get('f', {}).items():
        x = S.DB['users'].get(uid)
        if x and f['secs'] >= PAY_MIN_SECS:
            x['war_marks'] = x.get('war_marks', 0) + (3 if f['city'] == win else 1)


# ---------------------------------------------------------------- views
def field():
    return {'gates': {c: list(v['gate']) for c, v in CITIES.items()}, 'spawns': {c: list(spawn(c)) for c in CITIES}, 'crystal': list(CRYSTAL), 'crystal_r': CRYSTAL_R,
            'posts': [list(p) for p in POSTS], 'post_r': POST_R, 'reach': REACH}


def war_view(u):
    world = live_world(u)
    w = W(world)
    war = w.get('war')
    me = city_of(u)
    out = {'phase': phase(), 'week': w['week'], 'min': WAR_MIN,
           'signed': {c: len(signed(w, c)) for c in CITIES}, 'i_signed': u['uid'] in w['signups']}
    if war:
        v = {'state': war['state']}
        if war['state'] == 'countdown':
            v['go_in'] = max(0, int(war['go'] - S.now()))
        if war['state'] in ('battle', 'done'):
            v['score'] = war.get('score')
            v['gate'] = war.get('gate')
            v['crystal'] = war.get('crystal')
            v['posts'] = war.get('posts')
            v['left'] = max(0, int(war.get('end', S.now()) - S.now()))
            v['duel'] = max(0, int(war.get('duel_until', 0) - S.now())) if war.get('duel_until') else 0
            v['champs'] = {c: S.DB['users'].get(x, {}).get('username', '') for c, x in war.get('champs', {}).items()}
            v['events'] = war.get('events', [])[-8:]
            v['field'] = field()
            v['my_city'] = me
            f = war.get('f', {}).get(u['uid'])
            if f:
                v['me'] = {'hp': f['hp'], 'state': f['state'], 'down': max(0, round(f['down_until'] - S.now(), 1)) if f['down_until'] else 0,
                           'pts': f['pts'], 'kos': f['kos'], 'crits': f['crits']}
            v['fighters'] = {S.DB['users'].get(x, {}).get('username', ''): {'c': ff['city'], 'hp': ff['hp'], 's': ff['state'],
                                                                         'down': bool(ff['down_until'])}
                             for x, ff in war.get('f', {}).items() if ff['state'] != 'gone'}
        if war['state'] == 'done':
            v['winner'] = war.get('winner')
        out['war'] = v
    return out


def city_view(u):
    me = city_of(u)
    world = live_world(u)
    w = W(world)
    n = placement_counts()
    hist = w.get('history', [])[-8:]
    out = {'ok': True, 'city': me, 'world': world, 'cities': {}, 'dig': dict(w['dig']), 'my_dig': w['dig_by'].get(u['uid'], 0),
           'day_cap': DIG_DAY_CAP, 'phase': phase(), 'history': list(reversed(hist)),
           'underdog': last_loser(w), 'tithe_paid': u.get('tithe_paid', 0), 'war_marks': u.get('war_marks', 0),
           'shield': _shielded(u['uid']), 'friend_code_ok': _friend_ok(u)[0]}
    for c, info in CITIES.items():
        out['cities'][c] = {'name': info['name'], 'color': info['color'], 'treasury': treasury(world, c), 'active': n.get(c, 0),
                            'streak': _streak(w, c)}
    top = sorted(((v, x) for x, v in w['dig_by'].items() if (S.DB['users'].get(x) or {}).get('city') == me), reverse=True)[:5]
    out['top_diggers'] = [{'name': S.DB['users'][x]['username'], 'feet': v} for v, x in top if x in S.DB['users']]
    out['war'] = war_view(u)
    out['lore_seen'] = bool(u.get('city_lore'))
    out['how'] = u.get('city_how', '')
    out['crew_move'] = crew_move_view(u)
    return out


# ---------------------------------------------------------------- War Marks shop (1.5): cosmetic only, never Emblems
# Marks come only from fighting in a war (3 for a win, 1 for a loss) and can't be traded or turned into Emblems.
MARKS_SHOP = [
    {'id': 'title_recruit', 'kind': 'title', 'name': 'War Recruit', 'cost': 3},
    {'id': 'title_veteran', 'kind': 'title', 'name': 'War Veteran', 'cost': 12},
    {'id': 'title_banner', 'kind': 'title', 'name': 'Banner Bearer', 'cost': 25},
    {'id': 'title_warlord', 'kind': 'title', 'name': 'Warlord', 'cost': 60},
    {'id': 'cape_city', 'kind': 'cape', 'name': 'City Banner Cape', 'cost': 20},
    {'id': 'satchel', 'kind': 'satchel', 'name': 'Satchel', 'cost': 6, 'week_max': 2},
]
CITY_CAPE = {'ember': ('#7a2416', '#E2603B'), 'tide': ('#163e7a', '#3B8FE2')}


def _shop_item(i):
    return next((x for x in MARKS_SHOP if x['id'] == i), None)


def marks_shop_view(u):
    owned = u.get('war_titles', [])
    wk = week_of()
    bought = (u.get('marks_week') or {}).get(wk, 0)
    capes = u.get('war_capes', [])
    out = []
    for it in MARKS_SHOP:
        v = dict(it)
        if it['kind'] == 'title':
            v['owned'] = it['name'] in owned
        elif it['kind'] == 'cape':
            v['owned'] = city_of(u) in capes
            v['name'] = '%s Banner Cape' % CITIES.get(city_of(u) or '', {}).get('name', 'City')
        else:
            v['owned'] = False
            v['left_this_week'] = max(0, it['week_max'] - bought)
        out.append(v)
    return {'ok': True, 'marks': u.get('war_marks', 0), 'items': out}


def h_marks_shop(u, q):
    place(u, {})
    return marks_shop_view(u)


def h_marks_buy(u, b):
    place(u, b)
    it = _shop_item(str(b.get('id', '')))
    if not it:
        raise S.ApiError('bad_item', 'That is not in the War Marks shop.')
    marks = u.get('war_marks', 0)
    city = city_of(u)
    if (it['kind'] == 'title' and it['name'] in u.get('war_titles', [])) or (it['kind'] == 'cape' and city in u.get('war_capes', [])):
        raise S.ApiError('owned', 'You already have that.')
    if marks < it['cost']:
        raise S.ApiError('not_enough_marks', 'You need %d War Marks (you have %d). Fight in a Saturday war to earn them.' % (it['cost'], marks))
    if it['kind'] == 'title':
        u['war_titles'] = u.get('war_titles', []) + [it['name']]
    elif it['kind'] == 'cape':
        if not hasattr(S, 'IG'):
            raise S.ApiError('not_ready', 'The wardrobe is not ready yet.')
        main, trim = CITY_CAPE[city]
        rec = S.IG.roll(S._seed('citycape', city, u['uid']), family='cape', rarity='Epic')
        rec['x'].update({'length': 0.85, 'hem': 'straight', 'edge_trim': True, 'emblem': 'star', 'mantle': False})
        rec.update({'palette': 'Banner', 'pattern': 'trimmed', 'finish': 0.0, 'material': 'fine cloth', 'attrs': [],
                    'name': '%s Banner Cape' % CITIES[city]['name'], 'colours': dict(main=main, second=trim, trim=trim, glow=trim)})
        S._new_item(u, rec, 'war_marks', 'Bought with War Marks by %s, who fights for %s' % (u['username'], CITIES[city]['name']), bound=True)
        u['war_capes'] = u.get('war_capes', []) + [city]
    else:
        wk = week_of()
        mw = u.get('marks_week') or {}
        if mw.get(wk, 0) >= it['week_max']:
            raise S.ApiError('week_limit', 'You can buy %d satchels with War Marks each week.' % it['week_max'])
        if u.get('satchels', 0) >= getattr(S, 'SATCHEL_MAX', 30):
            raise S.ApiError('satchels_full', 'Your satchel bag is full. Open some first.')
        u['marks_week'] = {wk: mw.get(wk, 0) + 1}
        u['satchels'] = u.get('satchels', 0) + 1
        u['satchels_bound'] = u.get('satchels_bound', 0) + 1      # Marks satchels can't be sold for Emblems
    u['war_marks'] = marks - it['cost']
    S.save()
    out = marks_shop_view(u)
    out['bought'] = it['id']
    return out


def _titles_wrap(fn):
    def w(u):
        t = fn(u)
        return t + [x for x in u.get('war_titles', []) if x not in t]
    return w


# ---------------------------------------------------------------- crews move together (1.5)
CREW_MOVE_MIN = 3                # at least this many crewmates (leader included) must agree to move
CREW_MOVE_HOURS = 48             # a move vote stays open this long


def _crew(u):
    return S.DB['crews'].get(u.get('crew') or '')


def _uneven_after(movers, to):
    n = dict(_active_counts())
    for x in movers:
        if x.get('city') in n and x['city'] != to:
            n[x['city']] = max(0, n[x['city']] - 1)
            n[to] += 1
    tot = max(1, n['ember'] + n['tide'])
    return abs(n['ember'] - n['tide']) > max(2, FRIEND_GAP * tot)


def crew_move_view(u):
    c = _crew(u)
    if not c:
        return None
    mv = c.get('city_move') or {}
    open_ = bool(mv) and S.now() - mv.get('t', 0) < CREW_MOVE_HOURS * 3600
    names = [S.DB['users'][x]['username'] for x in mv.get('yes', []) if x in S.DB['users']] if open_ else []
    return {'leader': c['owner'] == u['uid'], 'used': bool(c.get('city_moved')), 'me_used': bool(u.get('crew_moved')),
            'min': CREW_MOVE_MIN, 'open': open_, 'to': mv.get('to') if open_ else None, 'yes': names,
            'i_said_yes': open_ and u['uid'] in mv.get('yes', []), 'allowed_now': phase() == 'dig',
            'size': len(c['members'])}


def h_crew_move(u, b):
    """The crew leader opens a move vote: {city}. Crewmates opt in with /city/crew_move/yes, then the leader sends {go: true}."""
    place(u, b)
    c = _crew(u)
    if not c:
        raise S.ApiError('no_crew', 'You are not in a crew.')
    if c['owner'] != u['uid']:
        raise S.ApiError('not_leader', 'Only the crew leader can move the crew.')
    if c.get('city_moved'):
        raise S.ApiError('crew_moved', 'Your crew already moved cities once.')
    if phase() != 'dig':
        raise S.ApiError('not_now', 'Crews can only move from Sunday to Friday.')
    if b.get('cancel'):
        c.pop('city_move', None)
        S.save()
        return {'ok': True, 'move': crew_move_view(u)}
    mv = c.get('city_move') or {}
    if not b.get('go'):
        to = str(b.get('city', '')).strip().lower()
        if to not in CITIES:
            raise S.ApiError('bad_city', 'Pick a city.')
        if len(c['members']) < CREW_MOVE_MIN:
            raise S.ApiError('crew_small', 'A crew needs at least %d members to move together.' % CREW_MOVE_MIN)
        c['city_move'] = {'to': to, 't': S.now(), 'yes': [u['uid']]}
        S.save()
        return {'ok': True, 'move': crew_move_view(u)}
    if not mv or S.now() - mv.get('t', 0) >= CREW_MOVE_HOURS * 3600:
        raise S.ApiError('no_vote', 'Start a move vote first.')
    to = mv['to']
    movers = [S.DB['users'][x] for x in mv['yes'] if x in S.DB['users'] and x in c['members']]
    movers = [x for x in movers if not x.get('crew_moved') or x['uid'] == u['uid']]
    if u.get('crew_moved'):
        raise S.ApiError('you_moved', 'You already moved cities once.')
    if len(movers) < CREW_MOVE_MIN:
        raise S.ApiError('crew_small', 'At least %d crewmates must agree first (%d have).' % (CREW_MOVE_MIN, len(movers)))
    if all(x.get('city') == to for x in movers):
        raise S.ApiError('same_city', 'Your crew already lives there.')
    if _uneven_after(movers, to):
        raise S.ApiError('too_uneven', 'That would make the cities too uneven right now. Try again next week.')
    devs = CW()['devices']
    moved = []
    for x in movers:
        if x.get('city') == to:
            continue
        x['city'] = to
        x['city_t'] = S.now()
        x['city_how'] = 'crew'
        x['crew_moved'] = int(S.now())
        for dv in x.get('city_devs', []):
            devs[dv] = to
        moved.append(x['username'])
    c['city_moved'] = {'t': int(S.now()), 'to': to, 'who': moved}
    c.pop('city_move', None)
    try:
        S.town_life.feed('The %s crew moved to %s together.' % (c['name'], CITIES[to]['name']), 'news')
    except Exception:
        pass
    S.save()
    return {'ok': True, 'moved': moved, 'city': CITIES[to]['name']}


def h_crew_move_yes(u, b):
    place(u, b)
    c = _crew(u)
    mv = (c or {}).get('city_move')
    if not c or not mv or S.now() - mv.get('t', 0) >= CREW_MOVE_HOURS * 3600:
        raise S.ApiError('no_vote', 'Your crew has no move vote open.')
    if u.get('crew_moved'):
        raise S.ApiError('you_moved', 'You already moved cities once.')
    if b.get('no'):
        mv['yes'] = [x for x in mv['yes'] if x != u['uid'] or x == c['owner']]
    elif u['uid'] not in mv['yes']:
        mv['yes'].append(u['uid'])
    S.save()
    return {'ok': True, 'move': crew_move_view(u)}


# ---------------------------------------------------------------- endpoints
def h_city(u, q):
    place(u, {})
    housekeeping()
    return city_view(u)


def h_hello(u, b):
    place(u, b)
    housekeeping()
    return city_view(u)


def h_lore(u, b):
    u['city_lore'] = True
    return {'ok': True}


def h_war(u, q):
    place(u, {})
    housekeeping()
    return {'ok': True, 'war': war_view(u)}


def h_donate(u, b):
    city = place(u, b)
    amt = S.to_int(b.get('amount'), 0)
    if amt <= 0 or amt > 1000000:
        raise S.ApiError('bad_amount', 'Pick how many Emblems to give.')
    world = live_world(u)
    S.move(S.U(u['uid']), acct(world, city), amt, 'city donation')
    w = W(world)
    pat = w.setdefault('patrons', {})
    pat[u['username']] = pat.get(u['username'], 0) + amt
    S.save()
    return {'ok': True, 'treasury': treasury(world, city), 'balance': u['balance']}


def _friend_ok(u, other_city=None):
    if u.get('city_how') == 'friend':
        return False, 'You already used your friend code.'
    if S.now() - u.get('city_t', 0) > FRIEND_HOURS * 3600:
        return False, 'Friend codes only work in your first 24 hours.'
    if u.get('city_how') == 'device':
        return False, 'This phone already belongs to a city.'
    if other_city:
        n = dict(_active_counts())
        n[u['city']] = max(0, n[u['city']] - 1)
        n[other_city] += 1
        tot = max(1, n['ember'] + n['tide'])
        if abs(n['ember'] - n['tide']) > max(2, FRIEND_GAP * tot):
            return False, 'That would make the cities too uneven right now.'
    return True, ''


def h_join_friend(u, b):
    place(u, b)
    x = S.DB['users'].get(S.DB['names'].get(str(b.get('name', '')).strip().lower(), ''))
    if not x or not city_of(x):
        raise S.ApiError('no_player', 'No player by that name.', 404)
    if x['uid'] == u['uid']:
        raise S.ApiError('not_yourself', 'That is you.')
    if x['city'] == u['city']:
        u['city_how'] = 'friend'
        return {'ok': True, 'city': u['city'], 'same': True}
    ok, why = _friend_ok(u, x['city'])
    if not ok:
        raise S.ApiError('friend_refused', why)
    u['city'] = x['city']
    u['city_how'] = 'friend'
    dv = _dev(b)
    if dv:
        CW()['devices'][dv] = x['city']
    S.save()
    return {'ok': True, 'city': u['city']}


def _look_wrap(fn):
    def _look(uid):
        out = fn(uid)
        x = S.DB['users'].get(uid) or {}
        if x.get('city') in CITIES:
            out['city'] = x['city']
        return out
    return _look


def _trade_guard(fn, path):
    """No trades between rival cities on Saturday (no feeding the enemy before the war)."""
    def w(u, b):
        if central().weekday() == 5 and city_of(u):
            other = None
            if path == '/market/buy':
                x = next((x for x in S.DB.get('market', []) if x.get('id') == b.get('id') and x.get('state') == 'open'), None)
                other = S.DB['users'].get(x['seller']) if x else None
            elif b.get('username'):
                other = S.DB['users'].get(S.DB['names'].get(str(b['username']).strip().lower(), ''))
            if other and city_of(other) and other['city'] != u['city']:
                raise S.ApiError('war_day', 'No trades with the rival city on war day.')
        return fn(u, b)
    return w


def _place_wrap(fn):
    """Fighters stay in the Hollow Deep during a battle; nobody else can walk in."""
    def _live_place(c, b, fresh=False):
        fighting = False
        for world in worlds():
            war = W(world).get('war')
            if war and war.get('state') == 'battle' and c.uid in war.get('f', {}) and war['f'][c.uid]['state'] != 'gone':
                fighting = True
        area = str((b or {}).get('a', ''))
        if fighting and area != 'hollow':
            return
        if not fighting and area == 'hollow':
            b = dict(b)
            b['a'] = 'town'
        return fn(c, b, fresh)
    return _live_place


def _tick_wrap(fn):
    last = [0.0]

    def live_tick():
        out = fn()
        t = S.now()
        if t - last[0] >= 1.0:
            last[0] = t
            try:
                with S.DB_LOCK:
                    housekeeping()
            except Exception:
                S.traceback.print_exc()
        return out
    return live_tick


def install(g):
    global S
    S = _NS(g)
    CW()
    _launch_split()
    S._bal_get, S._bal_add = _bal_wrap(S._bal_get, S._bal_add)
    S.move = _move_wrap(S.move)
    S._look = _look_wrap(S._look)
    if 'hollow' not in S.LIVE_AREAS:
        S.LIVE_AREAS = tuple(S.LIVE_AREAS) + ('hollow',)
    S.POST_AUTH['/mine/strike'] = _dig_wrap(S.POST_AUTH['/mine/strike'])
    S._live_place = _place_wrap(S._live_place)
    S.live_tick = _tick_wrap(S.live_tick)
    for p in ('/market/buy', '/gift'):
        if p in S.POST_AUTH:
            S.POST_AUTH[p] = _trade_guard(S.POST_AUTH[p], p)
    S.GET_AUTH.update({'/city': h_city, '/war': h_war, '/war/shop': h_marks_shop})
    S.POST_AUTH['/war/shop/buy'] = h_marks_buy
    S.earned_titles = _titles_wrap(S.earned_titles)
    S.POST_AUTH.update({'/city/hello': h_hello, '/city/lore': h_lore, '/city/donate': h_donate, '/city/friend': h_join_friend,
                        '/city/crew_move': h_crew_move, '/city/crew_move/yes': h_crew_move_yes,
                        '/war/signup': h_signup, '/war/unsign': h_unsign, '/war/ring': h_ring, '/war/strike': h_strike,
                        '/war/block': h_block})
