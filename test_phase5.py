"""fiftyfiveXtwo 1.8 master prompt phase 5: one trade loop (B13, B18, B46).
Run:  python3 test_phase5.py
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
W = importlib.import_module('wallet')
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
            raise AssertionError('expected %s, got %s (%s)' % (code, e.code, e.message))
        return
    raise AssertionError('expected %s, nothing raised' % code)


def adv(s):
    CLOCK[0] += s


def q(**kw):
    return {k: [str(v)] for k, v in kw.items()}


def books():
    held = sum(int(u['balance']) for u in S.DB['users'].values())
    return held + sum(int(v) for v in S.DB['accounts'].values())


def who(fresh=200, eligible=0):
    N[0] += 1
    S.REQ.ip = '10.9.%d.%d' % (N[0] // 200, N[0] % 200 + 1)
    u = S.new_user('p5%03d' % N[0], 'secret123')
    S.DB['users'][u['uid']] = u
    S.DB['names'][u['username']] = u['uid']
    S.user_fix(u)
    if fresh:
        S.move('mint', S.U(u['uid']), fresh, 'test')
    if eligible:
        W.W(u)['eligible'] = eligible
    u['created'] = S.now() - 30 * 86400
    u['practice_n'] = 99
    u['ip_hist'] = {'ip-%s' % u['uid']: S.now()}
    return u


def ore(u, **kw):
    for k, n in kw.items():
        u['ore'][k] = int(u['ore'].get(k, 0)) + int(n)


def post(u, reward=40, recipe='iron_pickaxe', **extra):
    body = {'recipe': recipe, 'reward': reward}
    body.update(extra)
    return P['/trade/post'](u, body)


# ------------------------------------------------------------------ B13
def t_post_locks_and_cancel_refunds():
    a = who(100, 10)                       # fresh 90, eligible 10
    eq(books(), 0, 'books open at zero')
    raises('bad_reward', lambda: post(a, 0))
    raises('bad_recipe', lambda: post(a, 40, recipe='nope'))
    raises('insufficient_emblems', lambda: post(a, 500))
    eq(a['balance'], 100, 'a refused post locks nothing')
    out = post(a, 40, action_id='lock-1')
    again = post(a, 40, action_id='lock-1')
    eq(out['id'], again['id'], 'the same tap does not post twice')
    eq(a['balance'], 60, 'reward left the buyer')
    eq(W.fresh(a), 50, 'fresh paid first')
    eq(int(W.W(a)['eligible']), 10, 'eligible untouched when fresh covers it')
    eq(S.DB['accounts']['escrow'] >= 40, True, 'reward sits in escrow')
    rows = G['/trade/list'](a, q())['orders']
    eq(rows[0]['state'], 'open')
    eq(rows[0]['can_cancel'], True)
    P['/trade/cancel'](a, {'id': out['id']})
    eq(a['balance'], 100, 'cancel returns the reward')
    eq(int(W.W(a)['eligible']), 10, 'eligible pile unchanged')
    raises('cannot_cancel', lambda: P['/trade/cancel'](a, {'id': out['id']}))
    b = who(100, 80)                       # fresh 20
    j = post(b, 50)
    eq((W.fresh(b), int(W.W(b)['eligible'])), (0, 50), 'the shortfall comes out of eligible')
    P['/trade/cancel'](b, {'id': j['id']})
    eq((b['balance'], int(W.W(b)['eligible'])), (100, 80), 'cancel puts each Emblem back')
    eq(books(), 0, 'books still balance')
    return 'escrow, replay, both piles'


def t_fulfill_ore_once():
    buyer, miner, pal = who(), who(50), who()
    ore(miner, iron=12, coal=8)
    j = post(buyer)['id']
    raises('own_order', lambda: P['/trade/fulfill'](buyer, {'id': j}))
    pal['ip_hist'] = dict(buyer['ip_hist'])
    raises('linked_accounts', lambda: P['/trade/fulfill'](pal, {'id': j}))
    got = P['/trade/fulfill'](miner, {'id': j})
    eq(got['order']['state'], 'fulfilled')
    eq((miner['ore']['iron'], miner['ore']['coal']), (0, 0), 'ore left the miner')
    raises('not_open', lambda: P['/trade/fulfill'](who(), {'id': j}))
    P['/trade/cancel'](miner, {'id': j})
    eq((miner['ore']['iron'], miner['ore']['coal']), (12, 8), 'the miner can take the ore back')
    eq(S.DB['trades'][j]['state'], 'open')
    P['/trade/fulfill'](miner, {'id': j})
    P['/trade/cancel'](buyer, {'id': j})
    eq(buyer['balance'], 200, 'buyer refunded after the ore was in')
    eq((miner['ore']['iron'], miner['ore']['coal']), (12, 8), 'cancel returns the ore too')
    eq(books(), 0, 'books still balance')
    return 'ore once, withdraw, cancel'


def t_sign_pays_once_and_names_the_maker():
    buyer, miner, smith, fourth = who(), who(20), who(20), who(20)
    ore(miner, iron=12, coal=8)
    j = post(buyer, 40)['id']
    P['/trade/fulfill'](miner, {'id': j})
    raises('not_third', lambda: P['/trade/sign'](buyer, {'id': j}))
    raises('not_third', lambda: P['/trade/sign'](miner, {'id': j}))
    fourth['ip_hist'] = dict(miner['ip_hist'])
    raises('linked_accounts', lambda: P['/trade/sign'](fourth, {'id': j}))
    before = smith['balance']
    signed = P['/trade/sign'](smith, {'id': j, 'action_id': 'sign-1'})
    replay = P['/trade/sign'](smith, {'id': j, 'action_id': 'sign-1'})
    eq(signed['origin'], replay['origin'])
    eq(smith['balance'], before + 40, 'the signer is paid once')
    eq(S.DB['accounts']['escrow'], 0, 'escrow cleared')
    job = S.DB['trades'][j]
    eq(job['state'], 'signed')
    eq(job['item']['maker'], smith['username'])
    eq('Ore from %s' % miner['username'] in job['origin'], True)
    eq(job['slot'] in buyer['gear'], False, 'signing does not equip it')
    raises('not_ready', lambda: P['/trade/sign'](who(20), {'id': j}))
    raises('cannot_cancel', lambda: P['/trade/cancel'](buyer, {'id': j}))
    eq(books(), 0, 'books still balance')
    return 'third person, paid once, maker set'


def t_equip_records_museum_once():
    buyer, miner, smith = who(), who(20), who(20)
    ore(miner, iron=12, coal=8)
    buyer['gear']['pickaxe'] = {'recipe': 'iron_pickaxe', 'name': 'Iron Pickaxe', 'slot': 'pickaxe', 'tier': 'iron',
                                'stars': 0, 'dur': 10, 'max_dur': 150, 'nick': 'Old Betsy'}
    j = post(buyer)['id']
    P['/trade/fulfill'](miner, {'id': j})
    P['/trade/sign'](smith, {'id': j})
    raises('not_signed', lambda: P['/trade/equip'](smith, {'id': j}))
    out = P['/trade/equip'](buyer, {'id': j, 'action_id': 'eq-1'})
    P['/trade/equip'](buyer, {'id': j, 'action_id': 'eq-1'})
    g = buyer['gear']['pickaxe']
    eq(g['maker'], smith['username'], 'equipped piece carries the maker')
    eq(g['origin'], out['exhibit']['origin'])
    eq(buyer['stash']['pickaxe_returned']['nick'], 'Old Betsy', 'the old piece waits in the stash')
    view = S.gear_view(buyer)['pickaxe']
    eq(view['maker'], smith['username'], 'inspect shows the maker')
    museum = G['/museum'](miner, q())['exhibits']
    eq(len(museum), 1)
    eq(museum[0]['trade'], j)
    eq(museum[0]['origin'], g['origin'], 'the museum links the origin')
    raises('not_signed', lambda: P['/trade/equip'](buyer, {'id': j, 'action_id': 'eq-2'}))
    eq(len(G['/museum'](buyer, q())['exhibits']), 1, 'equipping twice does not add a second exhibit')
    # a rental in the slot cannot be overwritten
    buyer2, miner2, smith2 = who(), who(20), who(20)
    ore(miner2, crystal=12, iron=10)
    buyer2['gear']['pickaxe'] = {'recipe': 'iron_pickaxe', 'name': 'Iron Pickaxe', 'slot': 'pickaxe', 'tier': 'iron',
                                 'stars': 0, 'dur': 10, 'max_dur': 150, 'rental': 'r1'}
    j2 = post(buyer2, 80, 'crystal_pickaxe')['id']
    P['/trade/fulfill'](miner2, {'id': j2})
    P['/trade/sign'](smith2, {'id': j2})
    raises('renting', lambda: P['/trade/equip'](buyer2, {'id': j2}))
    eq(buyer2['gear']['pickaxe'].get('rental'), 'r1', 'the rental is still there')
    eq(books(), 0, 'books still balance')
    return 'equip once, stash, museum, rental held'


def t_expiry_returns_what_was_held():
    buyer, miner = who(), who(20)
    ore(miner, iron=20, coal=20)
    j = post(buyer, 25)['id']
    P['/trade/fulfill'](miner, {'id': j})
    adv(S.livelihoods.TTL + 5)
    S.pvp_housekeeping()
    eq(S.DB['trades'][j]['state'], 'expired')
    eq(buyer['balance'], 200, 'an unfinished order refunds')
    eq((miner['ore']['iron'], miner['ore']['coal']), (20, 20), 'and returns the ore')
    # a signed piece does not expire out from under the buyer
    buyer2, miner2, smith = who(), who(20), who(20)
    ore(miner2, iron=12, coal=8)
    j2 = post(buyer2)['id']
    P['/trade/fulfill'](miner2, {'id': j2})
    P['/trade/sign'](smith, {'id': j2})
    paid = smith['balance']
    adv(S.livelihoods.TTL + 5)
    S.pvp_housekeeping()
    eq(S.DB['trades'][j2]['state'], 'signed', 'a signed piece stays until the buyer equips it')
    eq(smith['balance'], paid, 'the signer is not paid again and not un-paid')
    eq(books(), 0, 'books still balance')
    return 'three-day refund, signed piece stays'


def t_caps_stale_wallet_and_books():
    a = who(400)
    ids = []
    for i in range(3):
        ids.append(post(a, 10, action_id='cap-%d' % i)['id'])
    raises('too_many', lambda: post(a, 10))
    eq(len([j for j in S.DB['trades'].values() if j['buyer'] == a['uid'] and j['state'] == 'open']), 3)
    ver = int(W.W(a).get('ver', 0))
    raises('stale_wallet', lambda: P['/trade/cancel'](a, {'id': ids[0], 'expect_ver': ver - 1}))
    P['/trade/cancel'](a, {'id': ids[0], 'expect_ver': ver})
    eq(a['balance'], 400 - 20, 'two orders still locked')
    # a new account cannot move Emblems this way
    kid = who(80)
    kid['created'] = S.now() - 60
    raises('new_account', lambda: post(kid, 10))
    eq(kid['balance'], 80)
    eq(books(), 0, 'books still balance')
    return 'cap 3, stale screen, new account'


if __name__ == '__main__':
    for name, fn in (
        ('post_locks_and_cancel_refunds', t_post_locks_and_cancel_refunds),
        ('fulfill_ore_once', t_fulfill_ore_once),
        ('sign_pays_once_and_names_the_maker', t_sign_pays_once_and_names_the_maker),
        ('equip_records_museum_once', t_equip_records_museum_once),
        ('expiry_returns_what_was_held', t_expiry_returns_what_was_held),
        ('caps_stale_wallet_and_books', t_caps_stale_wallet_and_books),
    ):
        check(name, fn)
    failed = 0
    for status, name, detail in RESULTS:
        print('%s  %s  %s' % (status, name, detail))
        if status != 'PASS':
            failed += 1
    print('%d pass, %d fail' % (len(RESULTS) - failed, failed))
    sys.exit(1 if failed else 0)
