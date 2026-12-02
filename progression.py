"""1.7 phase 3: the XP curve and skill trials (master prompt E09, D03).

E09 XP curve  Going from level L to L+1 takes 50 + 25L XP (75 to reach level 2, 450 for level 5,
              about 126,000 for 99). Levels stop at 99. Migration 2 moves every account to this
              curve without taking a level away: anyone the new curve would put lower is lifted to
              the start of their old level, and every trial below that level counts as passed.
D03 Prove It  At levels 10, 20, ... 90 you prove your swing before you go higher: five strikes on
              a tighter bar, three of them GREAT or better. Until then XP still counts. It waits in
              a bank and lands all at once when you pass. A failed trial costs nothing; try again
              after a minute.

    profile_view(u)['trial'] = {gate, gated, bank, ready_in, passed}
    POST /trial/start            -> {id, challenge, round, of}
    POST /trial/strike {id, tap_ms} -> next round, or {passed} / {failed}
"""
import functools
import random
import secrets

S = None
MAX_LEVEL = 99
GATES = list(range(10, MAX_LEVEL, 10))
ROUNDS = 5
NEED = 3
RETRY = 60.0


def xp_total(level):
    """XP needed to reach `level` from nothing (level 1 = 0)."""
    n = max(0, int(level) - 1)
    return 50 * n + 25 * n * (n + 1) // 2


def level_for(xp):
    lo, hi = 1, MAX_LEVEL
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if xp_total(mid) <= xp:
            lo = mid
        else:
            hi = mid - 1
    return lo


def old_level(xp):
    lvl = 1
    while 25 * lvl * lvl <= xp:
        lvl += 1
    return lvl


def T(u):
    t = u.get('trials')
    if not isinstance(t, dict):
        t = {'passed': [], 'bank': 0, 'retry_t': 0, 'run': None}
        u['trials'] = t
    return t


def next_gate(u):
    passed = T(u)['passed']
    for g in GATES:
        if g not in passed:
            return g
    return None


def gate(u):
    """Hold XP past an unpassed gate in the bank. Returns True if anything was banked."""
    t = T(u)
    g = next_gate(u)
    if g is None:
        return False
    cap = xp_total(g + 1) - 1
    if u['xp'] > cap:
        t['bank'] += u['xp'] - cap
        u['xp'] = cap
        return True
    return False


def trial_view(u):
    t = T(u)
    g = next_gate(u)
    gated = g is not None and level_for(u['xp']) >= g and u['xp'] >= xp_total(g + 1) - 1
    return {'gate': g, 'gated': gated, 'bank': int(t['bank']), 'ready_in': max(0, int(t['retry_t'] - S.now())),
            'passed': list(t['passed'])}


def migrate_account(u):
    """Migration 2 for one account: no level lost, gates below your level passed."""
    xp = int(u.get('xp', 0))
    before = min(MAX_LEVEL, old_level(xp))
    lifted = False
    if 'xp' in u and level_for(xp) < before:
        u['xp'] = xp_total(before)
        lifted = True
    t = T(u)
    t['passed'] = sorted(set(t['passed']) | {g for g in GATES if g < max(before, level_for(int(u.get('xp', 0))))})
    return lifted


# ------------------------------------------------------------------ the trial
def _challenge(u, g):
    rng = random.Random(secrets.randbits(48))
    zone = max(0.1, 0.17 - 0.006 * (g // 10)) + S.gear_effect(u, 'gauntlets') * 0.5
    return {'speed': round(0.9 + 0.02 * (g // 10), 4), 'offset': round(rng.random(), 4),
            'zone_center': round(rng.uniform(zone / 2 + 0.05, 1 - zone / 2 - 0.05), 4), 'zone_width': round(zone, 4)}


def _issue(u, run):
    for k in [k for k, v in S.CHALLENGES.items() if v['uid'] == u['uid'] and v['mode'] == 'trial']:
        del S.CHALLENGES[k]
    cid = 'c' + secrets.token_hex(6)
    ch = _challenge(u, run['gate'])
    S.CHALLENGES[cid] = {'uid': u['uid'], 'mode': 'trial', 'game': 'trial', 'challenge': ch, 'issued': S.now(), 'extra': {}}
    return {'ok': True, 'id': cid, 'challenge': ch, 'round': run['round'] + 1, 'of': ROUNDS, 'good': run['good'],
            'need': NEED, 'gate': run['gate']}


def h_start(u, b):
    v = trial_view(u)
    if not v['gated']:
        raise S.ApiError('no_trial', 'No trial to take right now. Keep levelling.')
    if v['ready_in'] > 0:
        raise S.ApiError('trial_wait', 'Catch your breath: try again in %d seconds.' % v['ready_in'], 429)
    t = T(u)
    t['run'] = {'gate': v['gate'], 'round': 0, 'good': 0}
    return _issue(u, t['run'])


def h_strike(u, b):
    rec, elapsed = S.take_challenge(u, b.get('id'), 'trial')
    t = T(u)
    run = t.get('run')
    if not run:
        raise S.ApiError('no_trial', 'Start the trial first.')
    ch = rec['challenge']
    tap = S.to_int(b.get('tap_ms'), -1)
    if tap < 150 or tap > elapsed + 150:
        raise S.ApiError('bad_timing', 'Strike timing did not match the server clock.')
    d = abs(S.marker_pos(ch, tap) - ch['zone_center'])
    half = ch['zone_width'] / 2
    q = 'perfect' if d <= half * 0.3 else 'great' if d <= half * 0.65 else 'good' if d <= half else 'miss'
    run['round'] += 1
    if q in ('perfect', 'great'):
        run['good'] += 1
    left = ROUNDS - run['round']
    if run['good'] >= NEED or run['good'] + left < NEED or left == 0:
        g = run['gate']
        t['run'] = None
        if run['good'] >= NEED:
            if g not in t['passed']:                  # a pass lands once
                t['passed'] = sorted(t['passed'] + [g])
                bank, t['bank'] = t['bank'], 0
                u['xp'] += bank
                gate(u)                               # the next gate may hold some of it again
            S.save()
            lvl = level_for(u['xp'])
            return {'ok': True, 'quality': q, 'passed': True, 'gate': g, 'level': lvl, 'xp': u['xp'],
                    'title': S.title_for(lvl), 'trial': trial_view(u)}
        t['retry_t'] = S.now() + RETRY
        S.save()
        return {'ok': True, 'quality': q, 'failed': True, 'gate': g, 'good': run['good'], 'need': NEED,
                'trial': trial_view(u)}
    out = _issue(u, run)
    out['quality'] = q
    return out


# ------------------------------------------------------------------ hooks
def _gated(fn):
    @functools.wraps(fn)
    def wrapper(u, b):
        out = fn(u, b)
        if isinstance(out, dict) and gate(u):
            lvl = level_for(u['xp'])
            if 'xp' in out:
                out['xp'] = u['xp']
            if 'level' in out:
                out['level'] = lvl
            if 'title' in out:
                out['title'] = S.title_for(lvl)
            out['trial'] = trial_view(u)
        return out
    return wrapper


def install(g):
    global S
    import sys
    S = sys.modules[g['__name__']]
    g['level_for'] = level_for
    g['xp_total'] = xp_total
    PA = g['POST_AUTH']
    PA.update({'/trial/start': h_start, '/trial/strike': h_strike})
    for path in list(PA):
        if not path.startswith('/trial/'):
            PA[path] = _gated(PA[path])
    prev_pv = g['profile_view']

    def profile_view(u, full=True):
        gate(u)
        out = prev_pv(u, full)
        if isinstance(out, dict):
            lvl = level_for(u['xp'])
            out['level'], out['title'] = lvl, S.title_for(lvl)
            out['xp'] = u['xp']
            out['xp_level_start'], out['xp_next'] = xp_total(lvl), xp_total(lvl + 1)
            out['trial'] = trial_view(u)
        return out
    g['profile_view'] = profile_view
