"""fiftyfiveXtwo 1.5 steady swing: hands-free mining at about 40% of active ore and XP.

- POST /mine/steady {action: 'start', tier} starts it on one phone (a new start moves it to the new phone).
- The phone sends {action: 'tick', sid} every few seconds while the mine screen is open. Swings only count
  while the phone keeps ticking (nothing builds up while the app is closed).
- Every ~2 minutes the server asks "Still mining?" with a button at a random spot. Answer {action: 'check', sid, id}
  within CHECK_WINDOW seconds or steady swing stops.
- Phone-node Emblems still flow at half rate (every other heartbeat), at most STEADY_NODE_CAP units a day.
- Steady swings never clear veins, so no satchels, quest steps or tunnel feet come from them.
"""
import random
import secrets

S = None

STEADY_SWING = 3.0                     # seconds per hands-free swing
STEADY_ORE = 0.55                      # ore per swing (about 40% of active mining)
STEADY_XP = 0.12                       # XP per swing on coal, plus STEADY_XP_TIER per tier above
STEADY_XP_TIER = 0.05
TICK_MAX_GAP = 30.0                    # a gap longer than this between ticks pays nothing for the gap
CHECK_EVERY = (100, 140)               # seconds between "Still mining?" checks
CHECK_WINDOW = 30.0
STEADY_NODE_CAP = 60                   # node units a day that steady swing can earn


class _NS:
    def __init__(self, g):
        object.__setattr__(self, '_g', g)

    def __getattr__(self, k):
        return self._g[k]

    def __setattr__(self, k, v):
        self._g[k] = v


def st(u):
    return u.get('steady') or None


def _next_check():
    return S.now() + random.uniform(*CHECK_EVERY)


def awake(u):
    s = st(u)
    if not s or s.get('state') != 'on':
        return False
    t = S.now()
    return t - s['last'] <= TICK_MAX_GAP and t <= s['check_at'] + CHECK_WINDOW


def view(u):
    s = st(u)
    if not s:
        return {'on': False}
    out = {'on': s['state'] == 'on', 'state': s['state'], 'tier': s['tier'], 'swings': s['swings'],
           'ore_total': s.get('ore_total', 0), 'node_units_today': _node_today(u), 'node_cap': STEADY_NODE_CAP}
    if s['state'] == 'on' and S.now() >= s['check_at']:
        out['check'] = {'id': s['check_id'], 'x': s['check_x'], 'y': s['check_y'],
                        'left': max(0, round(s['check_at'] + CHECK_WINDOW - S.now(), 1))}
    return out


def _node_today(u):
    d = (u.get('steady_node') or {})
    return d.get('n', 0) if d.get('day') == S.day_key() else 0


def _stop(u, why):
    s = st(u)
    if s:
        s['state'] = why
    return s


def _arm_check(s):
    s['check_at'] = _next_check()
    s['check_id'] = secrets.token_hex(4)
    s['check_x'] = round(random.uniform(0.12, 0.88), 3)
    s['check_y'] = round(random.uniform(0.2, 0.8), 3)


def _pay(u, s, upto):
    """Swing from s['last'] to upto (already capped)."""
    t = S.TIERS[s['tier'] - 1]
    secs = max(0.0, upto - s['last']) + s.get('carry_t', 0.0)
    n = int(secs // STEADY_SWING)
    s['carry_t'] = secs - n * STEADY_SWING
    s['last'] = upto
    if n <= 0:
        return 0, 0
    ok, _ = S.tier_status(u, t)
    if not ok:
        _stop(u, 'locked')
        return 0, 0
    g = u['gear'].get('pickaxe')
    n = min(n, max(0, int(g.get('dur', 0)))) if g else 0
    for _ in range(n):
        S.wear(u, 'pickaxe')
    s['ore_c'] = s.get('ore_c', 0.0) + n * STEADY_ORE
    ore = int(s['ore_c'])
    s['ore_c'] -= ore
    u['ore'][t['ore']] = u['ore'].get(t['ore'], 0) + ore
    s['xp_c'] = s.get('xp_c', 0.0) + n * (STEADY_XP + STEADY_XP_TIER * (t['id'] - 1))
    xp = int(s['xp_c'])
    s['xp_c'] -= xp
    if xp:
        u['xp'] += xp
        try:
            S.town_life.add_skill_xp(u, 'mining', xp)
        except Exception:
            pass
    s['swings'] += n
    s['ore_total'] = s.get('ore_total', 0) + ore
    if not g or g.get('dur', 0) <= 0:
        _stop(u, 'broken')
    return ore, xp


def h_steady(u, b):
    act = str(b.get('action', ''))
    s = st(u)
    t = S.now()
    if act == 'start':
        tier = S.to_int(b.get('tier'), 1)
        if tier < 1 or tier > len(S.TIERS):
            raise S.ApiError('bad_tier', 'Pick a vein.')
        ok, why = S.tier_status(u, S.TIERS[tier - 1])
        if not ok:
            raise S.ApiError('locked', why)
        if S.pick_tier(u) <= 0:
            raise S.ApiError('no_pickaxe', 'Your pickaxe is broken. Repair it at the Forge.')
        s = u['steady'] = {'state': 'on', 'tier': tier, 'sid': secrets.token_hex(8), 'start': t, 'last': t, 'swings': 0,
                           'ore_total': 0}
        _arm_check(s)
        S.save()
        out = view(u)
        out.update({'ok': True, 'sid': s['sid']})
        return out
    if not s:
        raise S.ApiError('not_on', 'Steady swing is not running.')
    if act == 'stop':
        if s['state'] == 'on':
            _pay(u, s, min(t, s['last'] + TICK_MAX_GAP, s['check_at'] + CHECK_WINDOW))
        _stop(u, 'stopped')
        S.save()
        return dict(view(u), ok=True)
    if str(b.get('sid', '')) != s.get('sid'):
        raise S.ApiError('steady_elsewhere', 'Steady swing is running on another phone.')
    if s['state'] != 'on':
        raise S.ApiError('not_on', {'asleep': 'Steady swing stopped: you missed the "Still mining?" check.',
                                    'broken': 'Steady swing stopped: your pickaxe broke.',
                                    'locked': 'Steady swing stopped: that vein is locked.'}.get(s['state'], 'Steady swing is not running.'))
    if act == 'tick':
        if t - s['last'] > TICK_MAX_GAP:
            s['carry_t'] = 0.0
            s['last'] = t - TICK_MAX_GAP          # pay for at most one gap's worth
        deadline = s['check_at'] + CHECK_WINDOW
        ore, xp = _pay(u, s, min(t, deadline))
        if t > deadline and s['state'] == 'on':
            _stop(u, 'asleep')
        S.save()
        out = view(u)
        out.update({'ok': True, 'ore_gained': ore, 'xp_gained': xp, 'ore_inv': u['ore'], 'xp': u['xp'],
                    'level': S.level_for(u['xp'])})
        if s['state'] == 'asleep':
            out['stopped'] = 'You missed the "Still mining?" check, so steady swing stopped.'
        return out
    if act == 'check':
        if t < s['check_at']:
            raise S.ApiError('no_check', 'No check right now.')
        if str(b.get('id', '')) != s['check_id']:
            raise S.ApiError('bad_check', 'That was not the right button.')
        if t > s['check_at'] + CHECK_WINDOW:
            _stop(u, 'asleep')
            S.save()
            raise S.ApiError('too_late', 'Too late. Steady swing stopped.')
        _pay(u, s, t)
        _arm_check(s)
        S.save()
        return dict(view(u), ok=True)
    raise S.ApiError('bad_action', 'Start, tick, check or stop.')


# ---------------------------------------------------------------- hooks
def _strike_wrap(fn):
    def w(u, b):
        s = st(u)
        if s and s.get('state') == 'on':
            s['state'] = 'stopped'          # swinging by hand ends steady swing
        return fn(u, b)
    return w


_STEADY_REASONS = ('no recent mining strikes', 'no good strikes lately', 'not mining')


def _elig_wrap(fn):
    def w(u, node, mining_flag):
        ok, why = fn(u, node, mining_flag)
        if ok or why not in _STEADY_REASONS or not awake(u):
            return ok, why
        if _node_today(u) >= STEADY_NODE_CAP:
            return False, 'steady swing node limit reached'
        s = st(u)
        s['hb'] = s.get('hb', 0) + 1
        if s['hb'] % 2:
            return False, 'steady swing pays every other heartbeat'
        # run the normal checks (flags, hit rate, shared networks) as if a good strike just landed
        keep = (u.get('last_strike'), u.get('last_good_strike'))
        u['last_strike'] = u['last_good_strike'] = S.now()
        try:
            ok, why = fn(u, node, True)
        finally:
            u['last_strike'], u['last_good_strike'] = keep
            for k, v in (('last_strike', keep[0]), ('last_good_strike', keep[1])):
                if v is None:
                    u.pop(k, None)
        if ok:
            s['pending'] = True
            return True, 'counted (steady swing)'
        return ok, why
    return w


def _hb_wrap(fn):
    def w(u, b):
        out = fn(u, b)
        s = st(u)
        if s and s.pop('pending', False) and isinstance(out, dict) and out.get('counted'):
            d = u.get('steady_node') or {}
            if d.get('day') != S.day_key():
                d = {'day': S.day_key(), 'n': 0}
            d['n'] += 1
            u['steady_node'] = d
        return out
    return w


def install(g):
    global S
    S = _NS(g)
    S.node_eligibility = _elig_wrap(S.node_eligibility)
    if '/node/heartbeat' in S.POST_AUTH:
        S.POST_AUTH['/node/heartbeat'] = _hb_wrap(S.POST_AUTH['/node/heartbeat'])
    S.h_node_heartbeat = _hb_wrap(S.h_node_heartbeat)      # 'pending' is popped once, so no double count
    S.POST_AUTH['/mine/strike'] = _strike_wrap(S.POST_AUTH['/mine/strike'])
    S.POST_AUTH['/mine/steady'] = h_steady
