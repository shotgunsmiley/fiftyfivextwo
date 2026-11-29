"""fiftyfiveXtwo 1.3 wardrobe: cosmetics, satchels, sets, capes, Tailor, TRADE. Runs the real server code with a fake clock.
Run:  python test_wardrobe.py
"""
import os, sys, tempfile, importlib, random, time

for k in list(os.environ):
    if k.startswith('FIFTYFIVEXTWO_'):
        del os.environ[k]
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ['FIFTYFIVEXTWO_DATA_FILE'] = tempfile.mktemp(suffix='.json')
os.environ.pop('DATABASE_URL', None)
sys.path.insert(0, HERE)
S = importlib.import_module('server')
E = S.ApiError
CLOCK = [time.time()]
S.now = lambda: CLOCK[0]
RESULTS = []
P = S.POST_AUTH
G = S.GET_AUTH


def tick(s):
    CLOCK[0] += s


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
def reg(ip=None, age_h=72):
    N[0] += 1
    ip = ip or '10.%d.%d.9' % (N[0] // 200, N[0] % 200)
    S.REQ.ip = ip
    S.h_register({'username': 'wd%03d' % N[0], 'password': 'secret123', 'dob': '1990-01-01', 'terms_accepted': True, 'terms_version': '2026-11-21'}, ip)
    u = S.DB['users'][S.DB['names']['wd%03d' % N[0]]]
    u['created'] -= age_h * 3600
    S.note_ip(u, ip)
    return u


def ideal(ch, after=200):
    best = None
    for target in (ch['zone_center'], 2 - ch['zone_center']):
        t = ((target - ch['offset']) % 2.0) / ch['speed'] * 1000.0
        while t < after:
            t += 2.0 / ch['speed'] * 1000.0
        best = t if best is None else min(best, t)
    return best


def strike(u, tier=1, off=0):
    tick(2.0)
    st = S.h_mine_start(u, {'tier': tier})
    tap = int(ideal(st['challenge']) + off)
    tick(tap / 1000.0 + 0.02)
    return P['/mine/strike'](u, {'id': st['id'], 'tap_ms': tap})


def t_mining_extras():
    u = reg()


def t_satchels_and_items():
    u = reg()
    S.W(u)
    S.SATCHEL_CHANCE = 1.0
    got = 0
    for i in range(80):
        r = strike(u, 1, random.gauss(0, 20))
        got += 1 if r.get('satchel') else 0
        if got >= 3:
            break
    assert got >= 1 and u['satchels'] == got
    S.SATCHEL_CHANCE = 0.04
    u['satchels'] = 60
    kinds = {}
    for i in range(60):
        r = P['/wardrobe/satchel'](u, {})
        kinds[r['found_kind']] = kinds.get(r['found_kind'], 0) + 1
        for v in r['found']:
            assert v['name'] and v['slot'] in S.WEAR_SLOTS and v['story'].startswith('Found by ' + u['username'])
    raises('no_satchel', lambda: P['/wardrobe/satchel'](u, {}))
    w = G['/wardrobe'](u, {})
    assert len(w['items']) >= 60 and len({v['id'] for v in w['items']}) == len(w['items'])
    serials = [v['serial'] for v in w['items'] if not v.get('set')]
    assert len(set(serials)) == len(serials)
    return 'satchels drop on cleared veins; 60 opened: %s; every item has its own id, serial and story' % kinds


def t_wear_and_mesh():
    u = reg()
    S.W(u)
    it = S._new_item(u, S._roll_random(4242), 'test')
    kit = S._new_item(u, S._kit_rec('scaleweave'), 'test')
    r = P['/wardrobe/wear'](u, {'id': it['id']})
    assert r['worn'][it['slot']] == it['id']
    P['/wardrobe/wear'](u, {'id': kit['id']})
    look = S._look(u['uid'])
    assert {w['id'] for w in look['wear']} >= {kit['id']}
    m = G['/cosmetic/mesh'](u, {'ids': ['%s,%s' % (it['id'], kit['id'])], 'body': ['f']})['meshes']
    assert m[it['id']]['parts'][0][1] and m[kit['id']]['kit'] == [['torso', 'cos_body_scaleweave_f']]
    other = reg()
    raises('not_owned', lambda: P['/wardrobe/wear'](other, {'id': it['id']}))
    P['/wardrobe/wear'](u, {'slot': 'body'})
    assert 'body' not in S.W(u)['worn']
    pv = S.profile_view(u)
    assert 'wear' in pv['appearance'] and pv['appearance']['skin'] == u['appearance']['skin']
    S.h_appearance(u, {'appearance': pv['appearance']})      # the app may send the look back: extra keys are ignored
    return 'wear and take off; others see your outfit in your look; meshes come as compact recipes-built geometry'


def t_full_set_glow():
    u = reg()
    S.W(u)
    recs = S._give_whole_set(u, 'test')
    for r in recs:
        P['/wardrobe/wear'](u, {'id': r['id']})
    fs = G['/wardrobe'](u, {})['full_set']
    assert fs and fs['title'] == recs[0]['set_title']
    look = S._look(u['uid'])
    assert look['set_title'] == fs['title'] and look['set_glow'] == fs['glow']
    loose = S._new_item(u, S._roll_random(77), 'test')
    if loose['slot'] in S.WEAR_SLOTS:
        P['/wardrobe/wear'](u, {'id': loose['id']})
        assert G['/wardrobe'](u, {})['full_set'] is None
    # pieces from satchels fill open sets one slot at a time, never twice
    v = reg()
    S.W(v)
    S.DB['open_sets'] = []
    for _ in range(30):
        S._give_piece(v, 'x')
    seen = {}
    for i in v['wardrobe']:
        r = S.DB['items'][i]
        key = (r['set_seed'], r['slot'])
        assert key not in seen
        seen[key] = 1
    return 'all 8 pieces of one set worn = glow + title "%s"; a different piece turns it off; set pieces never repeat a slot' % fs['title']


def t_commitment_capes():
    u = reg()
    S.W(u)
    up = None
    # 24 active hours of fishing, one cast a minute; a long break in the middle counts nothing
    tick(3 * 3600)
    for i in range(24 * 60 + 2):
        tick(60)
        S._credit(u, 'fishing') if i % 2 else None
        r = S._credit(u, 'fishing')
        up = r or up
    assert up and up['tier'] == 1 and up['skill'] == 'fishing'
    cape = S.DB['items'][up['id']]
    assert cape['bound'] and cape['slot'] == 'back' and 'Fishing Commitment Cape I' == cape['name']
    raises('bound', lambda: S._take_item(u, 'cosmetic', cape['id'], 1))
    c = u['commit']['fishing']
    c['s'] = 24 * 3600 * 7 - 30
    tick(30)
    up7 = S._credit(u, 'fishing')
    assert up7['tier'] == 7 and up7['id'] == cape['id'] and cape['rev'] == 7 and 'Glowing' in cape['attrs']
    c['s'] = 24 * 3600 * 9
    tick(30)
    assert S._credit(u, 'fishing') is None
    tick(5 * 3600)
    before = c['s']
    S._credit(u, 'fishing')
    assert c['s'] == before
    w = G['/wardrobe'](u, {})
    fish = next(x for x in w['commit'] if x['skill'] == 'fishing')
    assert fish['tier'] == 7 and len(w['commit']) == len(S.COMMIT_SKILLS)
    assert S.POST_AUTH['/fish/cast'].__name__ == 'w'
    return 'one cape per skill (%s), tier 1 at 24 active hours, upgrades in place to tier 7, bound, breaks do not count' % ', '.join(S.COMMIT_SKILLS)


def t_tailor():
    u = reg()
    S.W(u)
    S.move('mint', S.U(u['uid']), 1000, 'test')
    t = G['/tailor'](u, {})
    assert len(t['stock']) == S.TAILOR_STOCK and len(t['mannequins']) == S.MANNEQUINS
    assert all(len(m['pieces']) == 8 for m in t['mannequins'])
    assert len({m['theme'] for m in t['mannequins']}) == S.MANNEQUINS
    assert all(s['rarity'] == 'Common' for s in t['stock'])
    ids = ','.join(p['id'] for p in t['mannequins'][0]['pieces'])
    m = G['/cosmetic/mesh'](u, {'ids': [ids], 'body': ['m']})['meshes']
    assert len(m) == 8
    bal = u['balance']
    r = P['/tailor/buy'](u, {'k': 2})
    assert u['balance'] == bal - t['stock'][2]['price'] and r['bought']['rarity'] == 'Common'
    v = reg()
    S.move('mint', S.U(v['uid']), 1000, 'test')
    raises('sold', lambda: P['/tailor/buy'](v, {'k': 2}))
    assert G['/tailor'](v, {})['stock'][2]['sold']
    tick(86400)
    t2 = G['/tailor'](v, {})
    assert t2['day'] == t['day'] + 1 and not t2['stock'][2]['sold']
    held = sum(y['balance'] for y in S.DB['users'].values())
    assert held + sum(S.DB['accounts'].values()) == 0
    return 'daily stock of %d Common pieces (one of each, first come), 5 display mannequins in different themes, old styles listed' % S.TAILOR_STOCK


def t_trade():
    a, b = reg(), reg()
    S.W(a); S.W(b)
    S.move('mint', S.U(b['uid']), 1000, 'test')
    it = S._new_item(a, S._roll_random(999), 'test')
    P['/wardrobe/wear'](a, {'id': it['id']})
    raises('bad_listing', lambda: P['/market/sell'](a, {'kind': 'cosmetic', 'item': it['id'], 'qty': 2, 'price': 50}))
    P['/market/sell'](a, {'kind': 'cosmetic', 'item': it['id'], 'qty': 1, 'price': 50})
    assert it['id'] not in a['wardrobe'] and it['slot'] not in a['worn']
    rows = G['/market'](b, {})['listings']
    row = next(x for x in rows if x['kind'] == 'cosmetic')
    assert row['cos']['name'] == it['name']
    P['/market/buy'](b, {'id': row['id']})
    assert it['id'] in b['wardrobe'] and S.DB['items'][it['id']]['owner'] == b['uid']
    P['/wardrobe/wear'](b, {'id': it['id']})
    raises('not_owned', lambda: P['/wardrobe/wear'](a, {'id': it['id']}))
    held = sum(y['balance'] for y in S.DB['users'].values())
    assert held + sum(S.DB['accounts'].values()) == 0
    return 'list a cosmetic one at a time, it leaves your wardrobe, the buyer gets it and can wear it'


def t_void_cloak():
    u = reg()
    u['cosmetics'].append('shirt_5')
    u.pop('wardrobe_v', None); u.pop('wardrobe', None)
    S.W(u)
    names = [S.DB['items'][i]['name'] for i in u['wardrobe']]
    assert names == ['Void Cloak'] and S.DB['items'][u['wardrobe'][0]]['slot'] == 'back'
    S.W(u)
    assert len(u['wardrobe']) == 1
    return 'old Void Cloak buyers get a real Void Cloak cape, once'


for name, fn in [('satchels + items', t_satchels_and_items), ('wear + meshes', t_wear_and_mesh), ('full set glow', t_full_set_glow),
                 ('commitment capes', t_commitment_capes), ('tailor', t_tailor), ('trade', t_trade), ('void cloak', t_void_cloak)]:
    check(name, fn)
for s, n, d in RESULTS:
    print('%s: %s - %s' % (s, n, d))
print('\nTOTAL %d PASS / %d FAIL' % (sum(1 for r in RESULTS if r[0] == 'PASS'), sum(1 for r in RESULTS if r[0] == 'FAIL')))
