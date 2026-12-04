"""1.8 phase 4: the daily session loop (master prompt A31-A40).

A31 Five-minute loop   5-MIN RUN from town: mine until the clock runs out (5:00) or you clear 3 veins,
                       then claim a reward once. Entry to reward is timed on the server.
A32 Duration hints     Each activity shows about how long it takes: the median of recent runs or
                       visits once there are 3, otherwise a flagged estimate.
A33 Mining visit recap One visit = strikes with no more than 10 minutes between them. Counted on the
                       server as each strike lands (a replayed strike is not counted again), so a
                       resume never splits or doubles it. Leaving the mine shows the recap once.
A34 Check-in itemizing Rewards since a moment, one entry each: network check-ins apart from mining
                       awards, even when both land together.
A35 Vein progress      The bar and the next milestone come from the server's vein state, so every
                       phone on the account sees the same clearance.
A36 Check-in countdown The next check-in and payout times are server epoch seconds with the server's
                       own clock; the phone's clock is never trusted (heartbeats far off are refused).
A37 Pinned goal        Pin one of today's goals; its progress shows on the HUD; finishing it offers
                       a new choice.
A38 Optional next goal After 3 visits in a row to the same activity, one unlocked alternative is
                       suggested; NO THANKS hides it for the day and changes nothing else.
A39 Resume shortcut    The last place you were is remembered on the server; an expired or invalid
                       one sends you to town.
A40 Phone timing       The phone reports how long earning 100 and qualifying 100 took (with queue
                       time apart); the server keeps medians and ranges per device.

    POST /loop/run/start   GET /loop/run   POST /loop/run/claim
    GET  /loop/hints       GET /loop/awards?since=   GET /mine/vein?tier=
    GET  /mine/visit       POST /mine/visit/end
    GET  /goal             POST /goal/pin {id}       POST /goal/suggest/dismiss
    POST /loop/where {place}   GET /loop/resume
    POST /loop/timing {kind, ms, queue_ms, device}   GET /loop/timing
"""
S = None

RUN_SECS = 300
RUN_TARGET = 3
RUN_XP = 15                  # per vein cleared in the run, plus a finishing bonus
RUN_XP_FINISH = 20
VISIT_GAP = 600.0
DUR_KEEP = 30
MIN_SAMPLES = 3
RESUME_FOR = 12 * 3600
REPEAT_N = 3
MILESTONES = [1, 5, 10, 25, 50, 100, 250, 500, 1000, 2500]
PLACES = {'mine': 'THE MINE', 'fishing': 'THE LAKE', 'arena': 'SAND DUEL', 'forge': 'THE FORGE', 'garden': 'FLOWER GARDEN',
          'expedition': 'EXPEDITION', 'market': 'TRADE', 'exchange': 'EXCHANGE', 'cabin': 'YOUR CABIN', 'fault': 'THE FAULT VEIN'}
ALTERNATIVES = {'mine': ['fault', 'fishing', 'arena'], 'fishing': ['mine', 'arena'], 'arena': ['mine', 'fishing'],
                'fault': ['mine', 'expedition'], 'expedition': ['fault', 'arena']}
DEFAULTS = {'run': 300, 'visit': 480, 'duel': 180, 'fishing': 240, 'fault': 360}
AWARD_KINDS = {'node reward': ('checkin', 'Network check-in'), 'vein_cleared': ('mining', 'Vein cleared'),
               'quest': ('goal', 'Goal reward'), 'duel_win': ('duel', 'Duel won'), 'series_win': ('duel', 'Best of 3 won'),
               'duel_refund': ('refund', 'Duel refund'), 'duel_draw': ('refund', 'Duel draw'), 'season_award': ('season', 'Season award')}


def L(u):
    x = u.setdefault('loop', {})
    for k, v in (('visit', None), ('visits', []), ('run', None), ('pinned', ''), ('where', None), ('trail', []),
                 ('dismissed', {}), ('timing', {})):
        x.setdefault(k, v)
    return x


def _dur(s):
    s = int(round(s))
    if s < 60:
        return '%d seconds' % max(1, s)
    m = int(round(s / 60.0))
    return '%d minute%s' % (m, '' if m == 1 else 's')


# ---------------------------------------------------------------- A32 durations
def record_duration(kind, secs):
    d = S.DB.setdefault('loop_durations', {})
    d[kind] = (d.get(kind, []) + [round(float(secs), 1)])[-DUR_KEEP:]


def hint(kind):
    w = sorted(S.DB.get('loop_durations', {}).get(kind, []))
    if len(w) < MIN_SAMPLES:
        base = DEFAULTS.get(kind, 300)
        return {'kind': kind, 'estimate': True, 'secs': base, 'samples': len(w), 'text': 'About %s (estimate)' % _dur(base)}
    mid = w[len(w) // 2] if len(w) % 2 else (w[len(w) // 2 - 1] + w[len(w) // 2]) / 2.0
    return {'kind': kind, 'estimate': False, 'secs': int(round(mid)), 'samples': len(w), 'low': int(w[0]), 'high': int(w[-1]),
            'text': 'About %s (from %d recent)' % (_dur(mid), len(w))}


def h_hints(u, q):
    return {'ok': True, 'hints': {k: hint(k) for k in DEFAULTS}}


# ---------------------------------------------------------------- A33 visits, A31 runs (both fed by strikes)
def _new_visit(t):
    return {'id': S.next_id('mv'), 'start': t, 'last': t, 'strikes': 0, 'hits': 0, 'veins': 0, 'ore': {}, 'xp': 0, 'emblems': 0}


def recap_of(v):
    return {'id': v['id'], 'secs': int(round(v['last'] - v['start'])), 'time': _dur(max(1, v['last'] - v['start'])),
            'strikes': v['strikes'], 'hits': v['hits'], 'veins': v['veins'], 'ore': dict(v['ore']), 'xp': v['xp'], 'emblems': v['emblems']}


def _close_visit(x):
    v = x['visit']
    if not v:
        return None
    r = recap_of(v)
    x['visit'] = None
    x['visits'] = (x['visits'] + [r])[-5:]
    if v['strikes'] >= 3:
        record_duration('visit', max(1, v['last'] - v['start']))
    return r


def on_strike(u, out, xp_before, t):
    x = L(u)
    v = x['visit']
    if v and t - v['last'] > VISIT_GAP:
        _close_visit(x)
        v = None
    if not v:
        v = x['visit'] = _new_visit(t)
    v['last'] = t
    v['strikes'] += 1
    hit = out.get('quality') != 'miss'
    v['hits'] += 1 if hit else 0
    v['veins'] += 1 if out.get('cleared') else 0
    ore = str(out.get('ore', ''))
    got = int(out.get('ore_gained', 0)) + int(out.get('bonus_ore', 0))
    if ore and got:
        v['ore'][ore] = v['ore'].get(ore, 0) + got
    v['xp'] += max(0, int(out.get('xp', xp_before)) - xp_before)
    v['emblems'] += int(out.get('emblems', 0) or 0)
    r = x['run']
    if r and not r.get('claimed') and t < r['ends'] and r['veins'] < RUN_TARGET:
        r['strikes'] += 1
        r['veins'] += 1 if out.get('cleared') else 0
        if ore and got:
            r['ore'][ore] = r['ore'].get(ore, 0) + got
        if r['veins'] >= RUN_TARGET:
            r['finished_at'] = t
    out['visit'] = {'strikes': v['strikes'], 'veins': v['veins'], 'secs': int(t - v['start'])}
    if r and not r.get('claimed'):
        out['run'] = run_view(r, t)


def h_visit(u, q):
    x = L(u)
    t = S.now()
    if x['visit'] and t - x['visit']['last'] > VISIT_GAP:
        _close_visit(x)
    return {'ok': True, 'visit': recap_of(x['visit']) if x['visit'] else None, 'last': x['visits'][-1] if x['visits'] else None}


def h_visit_end(u, b):
    x = L(u)
    vid = b.get('visit_id')
    done = next((r for r in x['visits'] if r['id'] == vid), None) if vid else None
    if done:
        return {'ok': True, 'recap': done, 'replayed': True}              # a retried end shows the same recap
    if not x['visit'] or (vid and x['visit']['id'] != vid):
        return {'ok': True, 'recap': None}
    r = _close_visit(x)
    S.save()
    return {'ok': True, 'recap': r}


def run_view(r, t=None):
    t = S.now() if t is None else t
    fin = r.get('finished_at') or (r['ends'] if t >= r['ends'] else None)
    return {'id': r['id'], 'left': max(0, int(r['ends'] - t)), 'veins': r['veins'], 'target': RUN_TARGET, 'strikes': r['strikes'],
            'finished': fin is not None, 'claimed': bool(r.get('claimed')), 'secs': RUN_SECS, 'reward': _run_reward(r)}


def _run_reward(r):
    return {'xp': RUN_XP * r['veins'] + (RUN_XP_FINISH if r['strikes'] >= 5 else 0)}


def h_run(u, q):
    r = L(u)['run']
    return {'ok': True, 'run': run_view(r) if r and not r.get('claimed') else None, 'hint': hint('run')}


def h_run_start(u, b):
    x = L(u)
    t = S.now()
    r = x['run']
    if r and not r.get('claimed') and t < r['ends'] and not r.get('finished_at'):
        return {'ok': True, 'run': run_view(r, t), 'already': True}
    if r and not r.get('claimed') and (t >= r['ends'] or r.get('finished_at')):
        raise S.ApiError('claim_first', 'Claim your last run first.')
    x['run'] = {'id': S.next_id('run'), 'start': t, 'ends': t + RUN_SECS, 'veins': 0, 'strikes': 0, 'ore': {}}
    S.save()
    return {'ok': True, 'run': run_view(x['run'], t), 'hint': hint('run')}


def h_run_claim(u, b):
    x = L(u)
    r = x['run']
    t = S.now()
    if not r:
        raise S.ApiError('no_run', 'Start a 5-minute run first.')
    if r.get('claimed'):
        if b.get('run_id') == r['id']:
            return {'ok': True, 'replayed': True, 'run': run_view(r, t), 'got': r['got']}
        raise S.ApiError('no_run', 'Start a 5-minute run first.')
    if not (r.get('finished_at') or t >= r['ends']):
        raise S.ApiError('not_finished', 'The run is still going: %d seconds left.' % int(r['ends'] - t))
    got = _run_reward(r)
    r['claimed'], r['got'] = True, got
    u['xp'] += got['xp']
    record_duration('run', t - r['start'])                # entry through reward
    S.save()
    return {'ok': True, 'run': run_view(r, t), 'got': got, 'xp': u['xp'], 'took': _dur(t - r['start'])}


# ---------------------------------------------------------------- A34 itemized awards
def h_awards(u, q):
    since = float((q.get('since') or ['0'])[0] or 0)
    acct = S.U(u['uid'])
    out = []
    for e in reversed(S.DB['ledger']):
        if e['t'] <= since:
            break
        if e['to'] != acct or (e['from'] == 'escrow' and e['why'] not in AWARD_KINDS):
            continue
        kind, label = AWARD_KINDS.get(e['why'], ('other', e['why'].replace('_', ' ').capitalize()))
        out.append({'t': e['t'], 'amount': e['amt'], 'kind': kind, 'label': label, 'ref': e['ref']})
        if len(out) >= 50:
            break
    out.reverse()
    return {'ok': True, 'awards': out, 'now': S.now()}


# ---------------------------------------------------------------- A35 vein progress
def next_milestone(n):
    return next((m for m in MILESTONES if m > n), None)


def vein_state(u, tier):
    t = next((x for x in S.TIERS if x['id'] == tier), None)
    if not t:
        raise S.ApiError('bad_tier')
    key = str(tier)
    trait = S.X(u)['traits'].get(key, '')
    mx = int(t['hp'] * 1.5) if trait == 'stubborn' else t['hp']
    left = u['vein_hp'].get(key, t['hp'])
    clears = S.X(u)['clears'].get(key, 0)
    nm = next_milestone(clears)
    return {'tier': tier, 'name': t['name'], 'hp_left': left, 'hp_max': mx, 'pct': round(100.0 * (mx - left) / max(1, mx), 1),
            'clears': clears, 'next_milestone': nm, 'to_milestone': (nm - clears) if nm else 0}


def h_vein(u, q):
    return dict(vein_state(u, S.to_int((q.get('tier') or ['1'])[0], 1)), ok=True)


# ---------------------------------------------------------------- A36 countdown
def checkin_times(u):
    t = S.now()
    mine = [n for n in S.DB['nodes'].values() if n['uid'] == u['uid'] and n.get('status') != 'removed']
    last = max([n.get('last_counted', 0) for n in mine] or [0])
    return {'server_now': round(t, 3), 'next_checkin_at': int(max(t, last + S.HB_MIN_GAP)),
            'next_payout_at': int(t - t % S.EPOCH_SECONDS + S.EPOCH_SECONDS)}


# ---------------------------------------------------------------- A37 / A38 goals
def _quests(u):
    return S.quests_for(u)['quests']


def _goal_view(qq):
    return {'id': qq['id'], 'title': qq['title'], 'desc': qq.get('desc', ''), 'progress': qq['progress'], 'target': qq['target'],
            'done': qq['progress'] >= qq['target'], 'claimed': qq['claimed']}


def suggestion(u):
    x = L(u)
    trail = [p for p, _ in x['trail'][-REPEAT_N:]]
    if len(trail) < REPEAT_N or len(set(trail)) != 1 or trail[0] not in ALTERNATIVES:
        return None
    here = trail[0]
    if x['dismissed'].get(here) == S.day_key():
        return None
    for alt in ALTERNATIVES[here]:
        if alt == 'expedition' and S.level_for(u['xp']) < 5:
            continue
        return {'from': here, 'place': alt, 'label': PLACES.get(alt, alt.upper()), 'hint': hint(alt)['text'] if alt in DEFAULTS else ''}
    return None


def h_goal(u, q):
    x = L(u)
    qs = _quests(u)
    p = next((qq for qq in qs if qq['id'] == x['pinned']), None)
    out = {'ok': True, 'pinned': _goal_view(p) if p else None, 'suggest': suggestion(u)}
    if not p or p['progress'] >= p['target']:
        out['choices'] = [_goal_view(qq) for qq in qs if qq['progress'] < qq['target'] and (not p or qq['id'] != p['id'])]
    return out


def h_goal_pin(u, b):
    gid = str(b.get('id', ''))
    if gid and not any(qq['id'] == gid for qq in _quests(u)):
        raise S.ApiError('no_goal', 'That goal is not on today\'s list.')
    L(u)['pinned'] = gid
    S.save()
    return h_goal(u, {})


def h_suggest_dismiss(u, b):
    sg = suggestion(u)
    if sg:
        L(u)['dismissed'][sg['from']] = S.day_key()
        S.save()
    return {'ok': True}


# ---------------------------------------------------------------- A39 resume
def h_where(u, b):
    place = str(b.get('place', ''))
    if place not in PLACES:
        return {'ok': True, 'kept': False}
    x = L(u)
    t = S.now()
    if not x['trail'] or x['trail'][-1][0] != place or t - x['trail'][-1][1] > 1800:
        x['trail'] = (x['trail'] + [[place, t]])[-10:]
    x['where'] = {'place': place, 't': t}
    return {'ok': True, 'kept': True}


def resume_of(u):
    w = L(u)['where']
    if not w or S.now() - w['t'] > RESUME_FOR or w['place'] not in PLACES:
        return {'place': 'town', 'label': 'TOWN', 'why': 'nothing recent'}
    place = w['place']
    if place == 'expedition' and not (u.get('expedition') or {}).get('floor'):
        return {'place': 'town', 'label': 'TOWN', 'why': 'that expedition is over'}
    if place == 'fault':
        v = S.DB.get('fault') or {}
        if v.get('down_until', 0) > S.now():
            return {'place': 'mine', 'label': PLACES['mine'], 'why': 'the Fault Vein is settling'}
    return {'place': place, 'label': PLACES[place], 'why': ''}


def h_resume(u, q):
    return dict(resume_of(u), ok=True)


# ---------------------------------------------------------------- A40 timing
TIMING_KINDS = ('earn100', 'qualify100')


def h_timing(u, b):
    kind = str(b.get('kind', ''))
    if kind not in TIMING_KINDS:
        raise S.ApiError('bad_kind')
    ms = S.to_int(b.get('ms'), -1)
    if not (1000 <= ms <= 7 * 86400 * 1000):
        raise S.ApiError('bad_ms')
    dev = ''.join(c for c in str(b.get('device', ''))[:40] if c.isalnum() or c in ' -_.') or 'unknown'
    tm = S.DB.setdefault('loop_timing', {}).setdefault(kind, [])
    tm.append({'ms': ms, 'queue_ms': max(0, S.to_int(b.get('queue_ms'), 0)), 'device': dev, 'uid': u['uid'], 't': int(S.now())})
    del tm[:-500]
    S.save()
    return {'ok': True}


def timing_summary():
    out = {}
    for kind in TIMING_KINDS:
        by = {}
        for r in S.DB.get('loop_timing', {}).get(kind, []):
            by.setdefault(r['device'], []).append(r['ms'])
        out[kind] = {}
        for dev, xs in by.items():
            xs.sort()
            out[kind][dev] = {'n': len(xs), 'median_s': round(xs[len(xs) // 2] / 1000.0, 1), 'low_s': round(xs[0] / 1000.0, 1),
                              'high_s': round(xs[-1] / 1000.0, 1)}
    return out


def h_timing_get(u, q):
    return {'ok': True, 'timing': timing_summary()}


# ---------------------------------------------------------------- hooks
def install(g):
    global S
    import sys
    S = sys.modules[g['__name__']]
    P, G = g['POST_AUTH'], g['GET_AUTH']
    inner = P['/mine/strike']

    def h_strike(u, b):
        xp0 = u['xp']
        c = S.CHALLENGES.get(b.get('id') or '')
        tier = c['challenge']['tier'] if c and c.get('uid') == u['uid'] and c.get('mode') == 'mine' else 0
        out = inner(u, b)
        if isinstance(out, dict) and out.get('ok'):
            on_strike(u, out, xp0, S.now())
            tier = tier or next((x['id'] for x in S.TIERS if x['ore'] == out.get('ore')), 1)
            out['vein_state'] = vein_state(u, tier)
        return out
    h_strike.__name__ = 'handler'
    P['/mine/strike'] = h_strike
    P.update({'/loop/run/start': h_run_start, '/loop/run/claim': h_run_claim, '/mine/visit/end': h_visit_end,
              '/goal/pin': h_goal_pin, '/goal/suggest/dismiss': h_suggest_dismiss, '/loop/where': h_where, '/loop/timing': h_timing})
    G.update({'/loop/run': h_run, '/loop/hints': h_hints, '/loop/awards': h_awards, '/mine/vein': h_vein, '/mine/visit': h_visit,
              '/goal': h_goal, '/loop/resume': h_resume, '/loop/timing': h_timing_get})

    prev_status = G['/node/status']

    def h_node_status(u, q):
        out = prev_status(u, q)
        if isinstance(out, dict):
            out.update(checkin_times(u))
            carry = S.DB.get('node_carry', {})
            out['carry_by_phone'] = {
                row['node_id']: carry.get(row['node_id'], 0)
                for row in (out.get('nodes') or [])
                if row.get('status') == 'active' and carry.get(row['node_id'], 0) > 0
            }
        return out
    G['/node/status'] = h_node_status
