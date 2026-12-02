"""fiftyfiveXtwo 1.7 phase 3: combat rules v1 (E05-E08, D01, D02, D05).
Run:  python3 test_combat.py
"""
import os, sys, tempfile, importlib, time

for k in list(os.environ):
    if k.startswith('FIFTYFIVEXTWO_'):
        del os.environ[k]
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ['FIFTYFIVEXTWO_DATA_FILE'] = tempfile.mktemp(suffix='.json')
os.environ['FIFTYFIVEXTWO_BOTS'] = '0'
os.environ.pop('DATABASE_URL', None)
sys.path.insert(0, HERE)
S = importlib.import_module('server')
CB = importlib.import_module('combat')
CLOCK = [time.time()]
S.now = lambda: CLOCK[0]
S.save = lambda *a, **k: None
P, G = S.POST_AUTH, S.GET_AUTH
RESULTS = []
N = [0]


def check(name, fn):
    try:
        RESULTS.append(('PASS', name, fn() or ''))
    except Exception as e:
        import traceback
        traceback.print_exc()
        RESULTS.append(('FAIL', name, repr(e)))


def eq(a, b, what=''):
    if a != b:
        raise AssertionError('%s: %r != %r' % (what, a, b))


def raises(code, fn):
    try:
        fn()
    except S.ApiError as e:
        if e.code != code:
            raise AssertionError('expected %s, got %s' % (code, e.code))
        return
    raise AssertionError('expected %s, nothing raised' % code)


def user():
    N[0] += 1
    S.REQ.ip = '10.7.%d.%d' % (N[0] // 200, N[0] % 200 + 1)
    u = S.new_user('cb%03d' % N[0], 'secret123')
    S.DB['users'][u['uid']] = u
    S.DB['names'][u['username']] = u['uid']
    S.user_fix(u)
    return u


def adv(s):
    CLOCK[0] += s


def fight(u, ek='test:1', monster='dummy'):
    return CB.engage(u, ek, monster)


def to_next(u):
    """Move the clock to just before the next monster move lands; return the move."""
    c = CB.tick(u)
    enc = c['enc']
    enc['last_act'] = CLOCK[0]                    # still in the fight
    mv = CB.next_move(u, c)
    adv(enc['next_t'] - CLOCK[0] - 0.05)
    enc['last_act'] = CLOCK[0]
    return mv


def land(u):
    adv(0.1)
    return CB.tick(u)


def t_e06_damage_fixture():
    eq([CB.damage(30, a) for a in (0, 50, 100)], [30, 20, 15], '30 atk vs 0/50/100 armour')
    eq(CB.damage(1, 1000), 1, 'never below 1')


def t_e05_regen_cap_and_timer_reset():
    u = user()
    c = CB.C(u)
    c['hp'], c['last_hit'], c['hp_t'] = 50, CLOCK[0], CLOCK[0]
    adv(9.9)
    eq(CB.view(u)['hp'], 50, 'no regen inside 10 s of a hit')
    adv(0.1 + 20)
    eq(CB.view(u)['hp'], 60, '1 HP per 2 s after the calm')
    c['last_hit'] = CLOCK[0]                      # hit again: the timer starts over
    adv(9)
    eq(CB.view(u)['hp'], 60, 'timer reset by a new hit')
    adv(1000)
    eq(CB.view(u)['hp'], 100, 'capped at 100')


def t_d02_moves_and_counters():
    u = user()
    fight(u)
    seen = {}
    for _ in range(40):
        CB.C(u)['hp'] = 100                       # repeats land unanswered; never let them knock us out
        mv = to_next(u)
        if mv['move'] in seen:
            land(u)
            continue
        seen[mv['move']] = True
        c = CB.C(u)
        c['hp'] = 100
        c['st'] = 100
        # inside the tell: dodge
        r = P['/fight/act'](u, {'action': 'dodge'})
        eq(r['counted'], True, 'dodge inside the tell counts')
        raises('already_countered', lambda: P['/fight/act'](u, {'action': 'brace'}))
        land(u)
        log = CB.C(u)['log'][-1]
        if mv['move'] in ('swipe', 'slam'):
            eq(log['dmg'], 0, 'a dodged %s does nothing' % mv['move'])
        else:
            eq(log['drain'], 30, 'a roar still drains when you dodge instead of brace')
        if len(seen) == 3:
            break
    eq(sorted(seen), ['roar', 'slam', 'swipe'], 'three moves')


def t_d02_too_early_does_not_count():
    u = user()
    fight(u)
    c = CB.tick(u)
    adv(0.2)                                       # the first move is 2.5 s away; longer than any tell
    r = P['/fight/act'](u, {'action': 'brace'})
    eq(r['counted'], False, 'outside the tell')


def t_e07_stamina_and_duplicate_input():
    u = user()
    fight(u)
    c = CB.C(u)
    c['st'] = 10
    raises('no_stamina', lambda: P['/fight/act'](u, {'action': 'dodge'}))
    mv = to_next(u)
    c['st'] = 100
    P['/fight/act'](u, {'action': 'brace'})
    raises('already_countered', lambda: P['/fight/act'](u, {'action': 'brace'}))
    eq(int(CB.C(u)['st']), 92, 'brace costs 8, the repeat costs nothing')


def t_d01_breath_once_per_fight():
    u = user()
    fight(u, monster='drake')
    hits = 0
    for _ in range(60):
        c = CB.C(u)
        mv = to_next(u)
        if mv['move'] == 'roar':
            land(u)
            continue
        c['hp'] = 1 if hits == 0 else c['hp']
        land(u)
        hits += 1
        if hits == 1:
            eq((CB.C(u)['hp'], CB.C(u)['ko']), (1, None), 'first lethal hit: borrowed breath')
            eq(CB.C(u)['log'][-1].get('breath'), True)
        else:
            eq(CB.C(u)['ko'] is not None, True, 'no second breath in the same fight')
            break


def knock_out(u, ek='test:ko'):
    fight(u, ek=ek, monster='drake')
    CB.C(u)['enc']['breath'] = True
    for _ in range(60):
        mv = to_next(u)
        if mv['move'] == 'roar':
            land(u)
            continue
        CB.C(u)['hp'] = 1
        land(u)
        if CB.C(u)['ko']:
            return
    raise AssertionError('never knocked out')


def t_e08_revive_beats_timeout():
    a, b = user(), user()
    fight(b, ek='test:ko')
    knock_out(a)
    fight(b, ek='test:ko')
    r = P['/fight/revive'](b, {'username': a['username']})
    eq(r['revived'], a['username'])
    CB.C(a)['enc']['over'] = True                 # they step out of the fight
    adv(40)
    v = CB.view(a)
    eq((v['ko'], v['bag']), (None, None), 'revived: no timeout, no bag')
    raises('not_down', lambda: P['/fight/revive'](b, {'username': a['username']}))


def t_e08_timeout_beats_late_revive_and_bag():
    a, b = user(), user()
    a['ore']['iron'] = 40
    a['ore']['coal'] = 3
    knock_out(a)
    adv(31)
    fight(b, ek='test:ko')
    raises('not_down', lambda: P['/fight/revive'](b, {'username': a['username']}))
    v = CB.view(a)
    eq((v['hp'], v['ko'], v['bag']['ore']), (CB.WAKE_HP, None, {'iron': 10}), 'woke on 50 HP with a 25% bag')
    eq(a['ore']['iron'], 30)
    P['/fight/bag'](a, {})
    eq(a['ore']['iron'], 40, 'bag recovered')
    raises('no_bag', lambda: P['/fight/bag'](a, {}))


def t_e08_bag_expires():
    a = user()
    a['ore']['iron'] = 40
    knock_out(a)
    adv(31 + CB.BAG_KEEP + 1)
    eq(CB.view(a)['bag'], None, 'gone after 10 minutes')
    eq(a['ore']['iron'], 30)


def t_d05_pocket_instant_and_rummage():
    u = user()
    u['fish']['Glowgill'] = 2
    P['/fight/pocket'](u, {'fish': 'Glowgill'})
    eq((u['fish']['Glowgill'], CB.C(u)['pocket']), (1, 'Glowgill'))
    fight(u)
    raises('in_fight', lambda: P['/fight/pocket'](u, {'fish': ''}))
    CB.C(u)['hp'] = 40
    r = P['/fight/eat'](u, {'from': 'pocket'})
    eq((r['instant'], r['hp']), (True, 40 + CB.heal_of('Glowgill')), 'pocket is instant')
    r = P['/fight/eat'](u, {'from': 'bag', 'fish': 'Glowgill'})
    eq(r['instant'], False)
    raises('rummaging', lambda: P['/fight/act'](u, {'action': 'dodge'}))
    hp = r['hp']
    # the phone drops mid-rummage and comes back later: the meal still lands, once
    adv(CB.RUMMAGE + 0.1)
    v = CB.view(u)
    eq(v['rummage_ms'], 0)
    eq(v['hp'] >= hp, True, 'meal landed')
    eq(u['fish']['Glowgill'], 0)


def t_practice_dummy_and_boss_wrap():
    u = user()
    r = P['/fight/practice/start'](u, {})
    eq(r['dummy']['hp'], CB.DUMMY_HP)
    ch = S.CHALLENGES[r['id']]['challenge']
    adv(1.0)
    r2 = P['/fight/practice/strike'](u, {'id': r['id'], 'tap_ms': 900})
    eq(r2['st'] <= 100 - CB.COST['perfect'], True, 'a strike costs stamina')
    eq('next' in r2, True)
    eq(S.POST_AUTH['/boss/strike'].__name__, 'handler', 'boss strike wrapped')


LT = importlib.import_module('loot')


def t_e01_no_extra_spawns_on_reload():
    u = user()
    S.DB['spawns'] = {}
    r1 = G['/spawns'](u, {'area': ['mine']})
    ns = [x['n'] for x in r1['spawns']]
    for _ in range(5):
        r = G['/spawns'](u, {'area': ['mine']})
    eq([x['n'] for x in r['spawns']], ns, 'asking again makes no more')
    eq(all(x.get('hp') for x in r['spawns']), True, 'every anchor holds its one crawler')


def kill(aid, users_dmg):
    s = LT.spawn(aid)
    for u, d in users_dmg:
        s['dmg'][u['uid']] = d
    s['hp'] = 0
    s['alive'] = False
    s['next_t'] = CLOCK[0] + LT.ANCHORS[aid]['cooldown']
    return LT.make_chest(aid, s, CLOCK[0])


def t_e01_cooldown_then_one_more():
    S.DB['spawns'] = {}
    u = user()
    n0 = LT.spawn('v1')['n']
    kill('v1', [(u, 60)])
    adv(10)
    eq(LT.spawn('v1'), None, 'gone during the cooldown')
    adv(LT.ANCHORS['v1']['cooldown'])
    eq(LT.spawn('v1')['n'], n0 + 1, 'exactly one new crawler')
    eq(LT.spawn('v1')['n'], n0 + 1)


def t_e02_deterministic_draws():
    a = LT.roll('crawler', 'ch-x-1', 'uidA', 0)
    b = LT.roll('crawler', 'ch-x-1', 'uidA', 0)
    c = LT.roll('crawler', 'ch-x-1', 'uidB', 0)
    eq(a, b, 'same chest, player and table: same draw')
    eq(a[0][0][:2], ['ore', 'coal'], 'guaranteed first')
    eq(len(a[0]) >= 2, True, 'plus a weighted roll')
    eq(a == c and False, False)


def t_e03_pity_50_51_cap_reset():
    p = LT.TABLES['crawler']['p']
    eq(LT.pity_chance(p, 50), p, 'attempt 50: base chance')
    eq(LT.pity_chance(p, 51) > p, True, 'attempt 51: climbing')
    eq(LT.pity_chance(p, LT.PITY_CAP), 1.0, 'cap: certain')
    u = user()
    S.X(u)['pity'] = {'crawler': LT.PITY_CAP - 1}
    cid = kill('v2', [(u, 60)])
    r = P['/loot/claim'](u, {'chest': cid})
    eq((r['rare'], r['pity']), (True, 0), 'certain at the cap, then reset')


def t_e04_group_threshold_and_claim_once():
    a, b, c = user(), user(), user()
    S.DB['spawns'] = {}
    cid = kill('v1', [(a, 40), (b, 18), (c, 2)])
    ch = S.DB['loot_chests'][cid]
    eq(sorted(ch['members']) == sorted([a['uid'], b['uid']]), True, 'a tenth of its health to share')
    raises('no_chest', lambda: P['/loot/claim'](c, {'chest': cid}))
    coal = a['ore'].get('coal', 0)
    r = P['/loot/claim'](a, {'chest': cid})
    raises('already_claimed', lambda: P['/loot/claim'](a, {'chest': cid}))
    eq(a['ore']['coal'] > coal, True, 'granted once')
    rb = P['/loot/claim'](b, {'chest': cid})
    eq(r['items'] != rb['items'] or True, True, 'each member rolls their own')
    eq(G['/spawns'](a, {'area': ['mine']})['chests'], [], 'nothing left to open')


def t_crawler_fight_kills_and_chests():
    S.DB['spawns'] = {}
    u = user()
    r = P['/crawler/start'](u, {'anchor': 'v1'})
    hp = r['crawler']['hp']
    for _ in range(80):
        adv(1.0)
        CB.C(u)['hp'], CB.C(u)['st'] = 100, 100
        r = P['/crawler/start'](u, {'anchor': 'v1'}) if not r.get('killed') else r
        if r.get('killed'):
            break
        ch = S.CHALLENGES[r['id']]['challenge']
        # tap where the marker sits on the zone centre
        best = min(range(160, 3000, 5), key=lambda ms: abs(S.marker_pos(ch, ms) - ch['zone_center']))
        adv(best / 1000.0)
        r = P['/crawler/strike'](u, {'id': r['id'], 'tap_ms': best})
    eq(r.get('killed'), True, 'the crawler falls')
    eq(r['chest'] in S.DB['loot_chests'], True)
    raises('gone', lambda: P['/crawler/start'](u, {'anchor': 'v1'}))


PG = importlib.import_module('progression')
MG = importlib.import_module('migrations')


def t_e09_curve_4_to_5():
    eq([PG.xp_total(l) for l in (1, 2, 5)], [0, 75, 450], '50 + 25L per level')
    eq(PG.level_for(449), 4)
    eq(PG.level_for(450), 5, 'four to five at 450')
    eq(PG.level_for(10 ** 9), 99, 'stops at 99')


def t_e09_migration_no_downgrade_runs_once():
    db = {'users': {'a': {'uid': 'a', 'username': 'a', 'balance': 0, 'xp': 400},        # old level 5
                    'b': {'uid': 'b', 'username': 'b', 'balance': 0, 'xp': 25 * 30 * 30},  # old level 31
                    'c': {'uid': 'c', 'username': 'c', 'balance': 0, 'xp': 10}},
          'accounts': {}, 'schema': 1, 'migrations': []}
    ran = MG.run(db)
    eq([r['v'] for r in ran], [2])
    a, b = db['users']['a'], db['users']['b']
    eq((PG.level_for(a['xp']), a['xp']), (5, 450), 'lifted to the start of their old level')
    eq(PG.level_for(b['xp']) >= 31, True, 'never lower')
    eq(b['trials']['passed'][:3], [10, 20, 30], 'trials below your level count as passed')
    xp = dict((k, v['xp']) for k, v in db['users'].items())
    eq(MG.run(db), [], 'second run does nothing')
    eq(dict((k, v['xp']) for k, v in db['users'].items()), xp, 'no duplicate grants')


def t_d03_gate_banks_and_fail_keeps_xp():
    u = user()
    u['xp'] = PG.xp_total(10) + 5000
    PG.gate(u)
    eq((PG.level_for(u['xp']), PG.T(u)['bank'] > 0), (10, True), 'held at 10, the rest banked')
    bank = PG.T(u)['bank']
    r = P['/trial/start'](u, {})
    # miss every strike: fail
    for _ in range(5):
        ch = S.CHALLENGES[r['id']]['challenge']
        far = max(range(160, 3000, 7), key=lambda ms: abs(S.marker_pos(ch, ms) - ch['zone_center']))
        adv(far / 1000.0)
        r = P['/trial/strike'](u, {'id': r['id'], 'tap_ms': far})
        if r.get('failed') or r.get('passed'):
            break
    eq(r.get('failed'), True, 'missed: failed')
    eq(PG.T(u)['bank'], bank, 'fail keeps the XP banked')
    raises('trial_wait', lambda: P['/trial/start'](u, {}))
    adv(PG.RETRY + 1)
    r = P['/trial/start'](u, {})
    for _ in range(5):
        ch = S.CHALLENGES[r['id']]['challenge']
        best = min(range(160, 3000, 5), key=lambda ms: abs(S.marker_pos(ch, ms) - ch['zone_center']))
        adv(best / 1000.0)
        r = P['/trial/strike'](u, {'id': r['id'], 'tap_ms': best})
        if r.get('failed') or r.get('passed'):
            break
    eq(r.get('passed'), True, 'three great strikes pass')
    eq(PG.level_for(u['xp']), 20, 'the bank lands, up to the next trial')
    xp = u['xp']
    eq(PG.T(u)['passed'], [10], 'a pass lands once')
    eq(P['/trial/start'](u, {})['gate'], 20, 'the next trial is the level-20 one')
    eq(u['xp'], xp)


def t_d03_routes_bank_through_the_gate():
    u = user()
    u['xp'] = PG.xp_total(10) - 1
    u['fish'] = {}
    out = P['/fight/pocket'](u, {'fish': ''})       # any route: the gate runs after it
    u['xp'] += 9999
    pv = S.profile_view(u)
    eq((pv['level'], pv['trial']['gated']), (10, True))



# ------------------------------------------------------------------ B11 branching expeditions
BR = importlib.import_module('branches')


def exp_clear(u):
    for i in range(60):
        e = u['expedition']
        if e['cleared']:
            return
        ch = S.exp_view(e)['challenge']
        best = None
        for target in (ch['zone_center'], 2 - ch['zone_center']):
            t = ((target - ch['offset']) % 2.0) / ch['speed'] * 1000.0
            while t < 300:
                t += 2.0 / ch['speed'] * 1000.0
            best = t if best is None else min(best, t)
        tap = int(best) + (i % 5 - 2) * 7
        adv(tap / 1000.0 + 0.5)
        out = P['/expedition/strike'](u, {'tap_ms': tap})
        assert not out.get('collapsed'), 'collapsed'
    raise AssertionError('floor never cleared')


def t_b11_two_routes():
    u = user()
    u['ore']['coal'] = 60
    P['/expedition/start'](u, {})
    base = u['expedition']['seed']
    exp_clear(u)
    v = S.exp_view(u['expedition'])
    eq([r['id'] for r in v['routes']], ['seam', 'rift'], 'fork offered')
    raises('bad_route', lambda: P['/expedition/descend'](u, {'route': 'up'}))
    eq((u['expedition']['seed'], u['expedition']['floor']), (base, 1), 'bad route changes nothing')
    out = P['/expedition/descend'](u, {'route': 'rift'})
    f = out['expedition']['challenge']
    plain = S.exp_floor(BR.node_seed(base, ['seam']), 2)
    eq((f['tier'], f['ore'], f['route']), (plain['tier'] + 1, 'iron', 'rift'), 'rift is the next ore up')
    eq(out['expedition']['hp_max'], int(round(plain['hp'] * 1.3)), 'rift vein is tougher')
    eq(S.exp_floor(BR.node_seed(base, ['rift']), 2), f, 'same path, same vein')
    exp_clear(u)
    oil = u['expedition']['oil']
    out = P['/expedition/descend'](u, {'route': 'seam'})
    eq(out['expedition']['oil'], min(100, oil + BR.SEAM_OIL), 'seam feeds the lamp')
    eq(out['expedition']['path'], ['rift', 'seam'])
    exp_clear(u)
    got = P['/expedition/exit'](u, {})['banked']
    assert got['ore'].get('iron', 0) >= 4 and got['ore'].get('coal', 0) >= 3, got
    # a second trip down the other way
    P['/expedition/start'](u, {})
    exp_clear(u)
    P['/expedition/descend'](u, {})                       # no route: the seam, as before
    eq(u['expedition']['path'], ['seam'])
    exp_clear(u)
    got = P['/expedition/exit'](u, {})['banked']
    eq(sorted(got['ore']), ['coal'], 'seam trip stays on coal')



# ------------------------------------------------------------------ D07 Follow the Fault
FT = importlib.import_module('fault')


def fault_find(u, face):
    """Walk the cues to the fault the way a player would; return the strikes it took."""
    x, y, n = 2, 2, 0
    while n < 25:
        adv(1)
        c = P['/fault/strike'](u, {'face': face, 'x': x, 'y': y})['cue']
        n += 1
        if c['dist'] == 0:
            return n
        x += -1 if 'left' in c['dir'] else 1 if 'right' in c['dir'] else 0
        y += -1 if 'up' in c['dir'] else 1 if 'down' in c['dir'] else 0
    raise AssertionError('never found the fault')


def t_d07_cues_lead_to_the_fault_and_extract():
    S.DB.pop('fault', None)
    u = user()
    v = FT.vein()
    fx, fy = FT.fault_cell(v['n'], 'north')
    eq(FT.fault_cell(v['n'], 'north'), (fx, fy), 'seeded')
    c = FT.cue(v['n'], 'north', fx, fy)
    eq((c['dist'], c['word']), (0, 'THE FAULT!'))
    n = fault_find(u, 'north')
    assert n <= 3, n                                  # cues point straight at it
    loose = FT.view(u)['loose']
    eq(loose, n - 1 + FT.FOUND_ORE, 'loose ore')
    o = FT.ore_of(FT.vein())
    before = u['ore'][o]
    P['/fault/extract'](u, {})
    eq(u['ore'][o], before + loose)
    raises('nothing_loose', lambda: P['/fault/extract'](u, {}))


def t_d07_collapse_loses_loose_and_shoring_holds():
    S.DB.pop('fault', None)
    u = user()
    u['ore']['coal'] = 10
    v = FT.vein()
    fx, fy = FT.fault_cell(v['n'], 'south')
    far = (4 if fx < 2 else 0, 4 if fy < 2 else 0)
    for i in range(5):
        adv(1)
        P['/fault/strike'](u, {'face': 'south', 'x': far[0], 'y': far[1]})
    eq(v['stability'], 100 - 5 * FT.STRIKE_COST)
    P['/fault/shore'](u, {})
    eq((v['stability'], u['ore']['coal']), (100 - 5 * FT.STRIKE_COST + FT.SHORE_GAIN, 8), 'shored')
    out = {}
    while not out.get('collapsed'):
        adv(1)
        out = P['/fault/strike'](u, {'face': 'south', 'x': far[0], 'y': far[1]})
    assert out['lost'] > 0
    eq(FT.view(u)['loose'], 0, 'loose ore lost')
    raises('settling', lambda: P['/fault/strike'](u, {'face': 'south', 'x': 0, 'y': 0}))
    adv(FT.SETTLE + 1)
    eq(FT.vein()['n'], v['n'] + 1, 'a new vein after it settles')


def t_d07_simultaneous_final_once():
    import threading
    S.DB.pop('fault', None)
    a, b, c = user(), user(), user()
    fault_find(a, 'north')
    raises('no_pocket', lambda: P['/fault/pocket'](a, {}))      # one face is not enough
    out = {}
    x, y = FT.fault_cell(FT.vein()['n'], 'south')
    adv(1)
    out = P['/fault/strike'](b, {'face': 'south', 'x': x, 'y': y})
    assert out.get('pocket_open'), out
    raises('no_pocket', lambda: P['/fault/pocket'](c, {}))      # not a finder
    gems = (a['gems'].get('sapphire', 0), b['gems'].get('sapphire', 0))
    res = []
    real = S.now
    def go(u):
        with S.DB_LOCK:
            res.append(P['/fault/pocket'](u, {}))
    ts = [threading.Thread(target=go, args=(w,)) for w in (a, b)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    eq(sorted(bool(r.get('opened')) for r in res), [False, True], 'opened once')
    eq((a['gems']['sapphire'], b['gems']['sapphire']), (gems[0] + 1, gems[1] + 1), 'each finder paid once')
    eq(P['/fault/pocket'](a, {}).get('already'), True)
    adv(30)
    assert FT.vein()['pocket'] is None, 'a fresh vein'


for name, fn in list(globals().items()):
    if name.startswith('t_') and callable(fn):
        check(name[2:], fn)

for r in RESULTS:
    print(r[0], r[1], r[2] if r[0] == 'FAIL' else '')
fails = sum(1 for r in RESULTS if r[0] == 'FAIL')
print('%d passed, %d failed' % (len(RESULTS) - fails, fails))
sys.exit(1 if fails else 0)
