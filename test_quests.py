"""fiftyfiveXtwo 1.5 story quest: The Rift Below gates the Void Rift. Runs the real server code.
Run:  python test_quests.py
"""
import os, sys, tempfile, importlib

for k in list(os.environ):
    if k.startswith('FIFTYFIVEXTWO_'):
        del os.environ[k]
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ['FIFTYFIVEXTWO_DATA_FILE'] = tempfile.mktemp(suffix='.json')
os.environ.pop('DATABASE_URL', None)
sys.path.insert(0, HERE)
S = importlib.import_module('server')
Qm = importlib.import_module('quests')
E = S.ApiError
P, G = S.POST_AUTH, S.GET_AUTH
RESULTS = []


def check(name, fn):
    try:
        RESULTS.append(('PASS', name, fn() or ''))
    except Exception as e:
        import traceback
        traceback.print_exc()
        RESULTS.append(('FAIL', name, repr(e)))


def raises(code, fn):
    try:
        fn()
    except E as e:
        assert e.code == code, (e.code, code)
        return
    raise AssertionError('expected ' + code)


N = [0]
def reg():
    N[0] += 1
    S.REQ.ip = '10.8.%d.%d' % (N[0] // 200, N[0] % 200 + 1)
    S.h_register({'username': 'qq%03d' % N[0], 'password': 'secret123', 'dob': '1990-01-01', 'terms_accepted': True, 'terms_version': '2026-11-21'}, S.REQ.ip)
    return S.DB['users'][S.DB['names']['qq%03d' % N[0]]]


def ready(u):
    u['xp'] = 25 * 16 * 16 + 10           # level 17 or more
    u.setdefault('trials', {'passed': [], 'bank': 0, 'retry_t': 0, 'run': None})['passed'] = [10, 20]   # 1.7: past the level-10 trial
    u['gear']['pickaxe'].update({'recipe': 'crystal_pickaxe', 'tier': 'crystal', 'dur': 1200, 'max_dur': 1200})


def rift_ok(u):
    return S.tier_status(u, S.TIERS[3])


def clear_crystal(u):
    """Fake a cleared crystal vein through the strike wrapper."""
    inner = lambda uu, bb: {'ok': True, 'cleared': True, 'ore': 'crystal'}
    return Qm._strike_wrap(inner)(u, {})


def t_gate():
    u = reg()
    ready(u)
    ok, why = rift_ok(u)
    assert not ok and 'Rift Below' in why, why
    assert S.tier_status(u, S.TIERS[2])[0], 'the crystal grotto is not gated'
    return 'a level-17 miner with a crystal pickaxe still needs the quest for the Void Rift'


def t_steps():
    u = reg()
    raises('too_low', lambda: P['/story/rift'](u, {'action': 'start'}))
    ready(u)
    P['/story/rift'](u, {'action': 'start'})
    raises('started', lambda: P['/story/rift'](u, {'action': 'start'}))
    raises('not_yet', lambda: P['/story/rift'](u, {'action': 'hand_in'}))
    for i in range(Qm.RIFT_VEINS):
        out = clear_crystal(u)
    assert out['quest']['step'] == 'bring', out
    u['ore']['crystal'] = 100
    raises('not_enough_ore', lambda: P['/story/rift'](u, {'action': 'hand_in'}))
    u['ore']['crystal'] = 170
    b0 = u['balance']
    P['/story/rift'](u, {'action': 'hand_in'})
    assert u['ore']['crystal'] == 20 and u['balance'] == b0
    assert rift_ok(u)[0]
    v = G['/story'](u, {})['story'][0]
    assert v['step'] == 'done'
    return 'start at 12, clear 5 crystal veins, hand in 150 crystal, the rift opens; no Emblems move'


def t_grandfather():
    since = S.DB['rift_quest_since']
    S.DB['rift_quest_since'] = S.now() + 10
    try:
        old = reg()
        ready(old)
        assert rift_ok(old)[0], 'older level-15+ players keep the rift'
        low = reg()
        low['gear']['pickaxe'].update({'tier': 'crystal'})
        low['ore']['void'] = 0
        assert Qm.rift(low) is None
    finally:
        S.DB['rift_quest_since'] = since
    new = reg()
    ready(new)
    new['ore']['void'] = 5
    assert not rift_ok(new)[0], 'new players cannot skip it by buying void ore'
    return 'players from before the quest who could reach the rift keep it; new players must do it'


def t_daily_quests_untouched():
    u = reg()
    out = G['/quests'](u, {})
    assert out['ok'] and isinstance(out['quests'], list)
    return 'the daily quests endpoint still works'


def t_popup_prefs():
    a, b = reg(), reg()
    raises('bad_style', lambda: P['/prefs/popup'](a, {'style': 'nope'}))
    P['/prefs/popup'](a, {'style': 'inbox'})
    P['/prefs/popup'](b, {'style': 'inbox'})
    P['/prefs/popup'](b, {'style': 'talk'})
    c = G['/prefs/popup'](a, {})['counts']
    assert c['inbox'] == 1 and c['talk'] == 1 and len(c) == 11, c
    return 'players save their pop-up style; everyone can see how many use each'


for name, fn in [('popup prefs', t_popup_prefs), ('gate', t_gate), ('steps', t_steps), ('grandfather', t_grandfather), ('daily quests', t_daily_quests_untouched)]:
    check(name, fn)
for s, n, d in RESULTS:
    print('%s: %s - %s' % (s, n, d))
print('\nTOTAL %d PASS / %d FAIL' % (sum(1 for r in RESULTS if r[0] == 'PASS'), sum(1 for r in RESULTS if r[0] == 'FAIL')))
sys.exit(0 if all(r[0] == 'PASS' for r in RESULTS) else 1)
