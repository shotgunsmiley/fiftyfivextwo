"""fiftyfiveXtwo player bots: accounts, routine, mining with a signed node, luck games, duels, trades, chat replies,
and a full Saturday City War, all through the real server code on a fake clock (Central time).
Run:  python test_bots.py
"""
import os, sys, tempfile, importlib, time, datetime, random

for k in list(os.environ):
    if k.startswith('FIFTYFIVEXTWO_') or k == 'GROQ_API_KEY':
        del os.environ[k]
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ['FIFTYFIVEXTWO_DATA_FILE'] = tempfile.mktemp(suffix='.json')
os.environ.pop('DATABASE_URL', None)
sys.path.insert(0, HERE)
S = importlib.import_module('server')
B = importlib.import_module('player_bots')
CW = importlib.import_module('city_war')
E = S.ApiError
import zoneinfo
TZ = zoneinfo.ZoneInfo('America/Chicago')


def at(y, mo, d, h, mi=0):
    return datetime.datetime(y, mo, d, h, mi, tzinfo=TZ).timestamp()


CLOCK = [at(2026, 12, 7, 18)]           # Monday 6 PM Central
S.now = lambda: CLOCK[0]
P, G = S.POST_AUTH, S.GET_AUTH
RESULTS = []
KEYS = {}
random.seed(7)


def check(name, fn):
    try:
        RESULTS.append(('PASS', name, fn() or ''))
    except Exception as e:
        import traceback
        traceback.print_exc()
        RESULTS.append(('FAIL', name, repr(e)))


def balanced():
    circ = sum(x['balance'] for x in S.DB['users'].values())
    return circ + sum(S.DB['accounts'].values()) == 0


HUMAN = {}
def human(name='Gage55'):
    if name in HUMAN:
        return HUMAN[name]
    ip = '10.1.0.%d' % (len(HUMAN) + 1)
    S.REQ.ip = ip
    S.h_register({'username': name, 'password': 'secret123', 'dob': '1990-01-01', 'terms_accepted': True,
                  'terms_version': S.TERMS_VERSION}, ip)
    u = S.DB['users'][S.DB['names'][name.lower()]]
    u['created'] -= 30 * 86400
    P['/city/hello'](u, {'dev': 'human-phone-%s' % name})
    HUMAN[name] = u
    return u


def run(secs, step=0.1, human_live=()):
    """Advance the fake clock, driving the bots, the live tick (and with it the war) and node settlement."""
    end = CLOCK[0] + secs
    last_m, last_settle, last_live = 0.0, 0.0, 0.0
    while CLOCK[0] < end:
        CLOCK[0] += step
        t = CLOCK[0]
        for c in list(S.LIVE.values()):
            c.last_in = t
        if t - last_m >= 5.0:
            last_m = t
            B.manage(t)
        for bot in list(B.BOTS.values()):
            bot.tick(t)
        if t - last_live >= 0.6:
            last_live = t
            S.live_tick()
        if t - last_settle >= 30:
            last_settle = t
            S.settle_node_rewards()


def setup():
    with S.DB_LOCK:
        B.ensure_accounts()
        for r in B.state()['list']:
            B.BOTS[r['uid']] = B.Bot(r)
    t0 = time.time()
    for r in B.state()['list']:
        if r['world'] == 1:
            r['rsa'] = B.new_key()
    return 'made %d bot accounts; 10 node keys in %.1f s' % (len(B.BOTS), time.time() - t0)


# ---------------------------------------------------------------- tests
def t_accounts():
    recs = B.state()['list']
    assert len(recs) == 20
    for w in (1, 2):
        for c in ('ember', 'tide'):
            assert sum(1 for r in recs if r['world'] == w and r['city'] == c) == 5
    for r in recs:
        u = S.DB['users'][r['uid']]
        assert u['city'] == r['city'] and u['balance'] == 0
    again = B.ensure_accounts()
    assert len(again) == 20 and len(B.state()['list']) == 20
    assert balanced()
    return '20 accounts, 5 per city per world, no free Emblems, made only once'


def t_sign():
    k = B.state()['list'][0]['rsa']
    pm = B.pem(k)
    n, e, der = S.rsa_parse_pem(pm)
    msg = 'hello'
    assert S.rsa_verify_digest(n, e, S.sha256b(msg.encode()), S.b64d(B.sign(k, msg)))
    return 'bot node keys sign the way a phone does'


def t_routine():
    rec = B.state()['list'][0]
    bot = B.BOTS[rec['uid']]
    days = [datetime.date(2026, 12, 7) + datetime.timedelta(days=i) for i in range(7)]
    total = sum(b - a for d in days for a, b in B.schedule(rec, d, bot.chrono)) / 3600.0
    assert B.schedule(rec, days[0], bot.chrono) == B.schedule(rec, days[0], bot.chrono)
    assert 3 < total < 60, total
    sat = B.schedule(rec, datetime.date(2026, 12, 12), bot.chrono)
    return 'about %.0f h of play a week, the rest offline; %d sessions on Saturday' % (total, len(sat))


def t_world2_closed():
    run(30)
    assert not any(b.online() for b in B.BOTS.values() if b.rec['world'] == 2)
    return 'World 2 is closed, so its bots stay offline'


def t_play_evening():
    """Four hours of a weekday evening with a real player in town."""
    g = human()
    S.live_join(g, {'w': 1, 'a': 'town', 'x': 0, 'z': 6.5}, 'poll')
    run(4 * 3600)
    w1 = [b for b in B.BOTS.values() if b.rec['world'] == 1]
    us = [b.u for b in w1]
    strikes = sum(u['strikes'] for u in us)
    node = sum(e['amt'] for e in S.DB['ledger'] if e['why'] == 'node reward' and e['to'][2:] in B.BOTS)
    flagged = [u['username'] for u in us if u.get('flagged')]
    luck = sum(u['luck']['bets'] for u in us)
    dig = CW.W(1)['dig']
    assert strikes > 300, strikes
    assert node > 0, 'no node pay'
    assert not flagged, flagged
    assert dig['ember'] > 0 and dig['tide'] > 0, dig
    assert balanced()
    on = sum(1 for b in w1 if b.online())
    ids = set(B.BOTS)
    foreman = sum(e['amt'] for e in S.DB['ledger'] if e['why'] == 'foreman buyback' and e['to'][2:] in ids)
    listed = sum(1 for x in S.DB['market'] if x['seller'] in ids)
    lines = sum(1 for m in S.DB['messages'] if m['from'] in {b.name for b in w1} and not m.get('emote'))
    return '%d swings, %d Emblems node pay + %d Foreman, %d luck bets, %d trade listings, %d chat lines, dig %s, %d online now, none flagged' % (
        strikes, node, foreman, luck, listed, lines, dig, on)


def t_kept_company():
    on = [b for b in B.BOTS.values() if b.rec['world'] == 1 and b.online()]
    assert len(on) >= B.KEEP_WITH_PLAYER, len(on)
    return '%d bots online in World 1 while a real player is there' % len(on)


def t_chat_reply():
    calls = []

    def fake(system, chat, name, why='room', to='', heard=''):
        calls.append((system, chat, name, why, to, heard))
        return '%s: lol yeah the crystal vein is rough today' % name
    B._groq = fake
    os.environ['GROQ_API_KEY'] = 'test'
    g = human()
    S.live_join(g, {'w': 1, 'a': 'town', 'x': 0, 'z': 6.5}, 'poll')
    name = next(b for b in B.BOTS.values() if b.rec['world'] == 1 and b.online()).name
    del B.BRAIN_Q[:]
    before = len(S.DB['messages'])
    S.DB['users'][g['uid']]['last_chat'] = 0
    P['/chat/send'](g, {'channel': 'lobby', 'text': 'hey %s how is mining going?' % name})
    job = [j for j in B.BRAIN_Q if j['why'] == 'named'][0]
    assert job['uid'] == S.DB['names'][name.lower()] and job['to'] == g['username'] and 'mining' in job['heard'], job
    # run the brain once by hand
    import threading
    th = threading.Thread(target=B.brain_loop, daemon=True)
    th.start()
    deadline = time.time() + 10
    while B.BRAIN_Q and time.time() < deadline:
        time.sleep(0.05)
    time.sleep(0.3)
    run(20)
    said = [m for m in S.DB['messages'][before:] if m['from'] == name]
    assert calls and said, (calls, said)
    said = [m for m in said if m['text'] == 'lol yeah the crystal vein is rough today']
    assert said, 'model line not posted'
    named = [c for c in calls if c[3] == 'named']
    assert named and 'Never say you are an AI' in named[0][0] and any('Gage55' in x for x in named[0][1])
    # with the model off, a player still gets an answer that uses their name
    os.environ['GROQ_API_KEY'] = ''
    bot = B.BOTS[S.DB['names'][name.lower()]]
    r = B.fallback_reply(bot, 'room', 'Gage55', 'hiii')
    assert 'Gage55' in r, r
    return '%s answered with the model: "%s"; %d model calls (replies, banter, greetings); fallback: "%s"' % (
        name, said[-1]['text'], len(calls), r)


def t_duel_human():
    g = human()
    g['practice_n'] = 10
    S.move('mint', S.U(g['uid']), 100, 'node reward', 'test')
    bot = next(b for b in B.BOTS.values() if b.rec['world'] == 1 and b.online() and b.u['balance'] >= 10)
    bal0 = bot.u['balance']
    r = P['/pvp/challenge'](g, {'username': bot.name, 'game': 'quickdraw', 'stake': 10})
    run(40)
    m = next((m for m in S.DB['matches'].values() if bot.uid in m['players'] and g['uid'] in m['players']), None)
    assert m is not None, 'bot did not accept'
    run(30)
    assert bot.uid in m['subs'], m['subs']
    hp = P['/pvp/play'](g, {'match_id': m['id']})
    CLOCK[0] += sum(hp['challenge']['delays']) / 1000.0 + 3
    P['/pvp/submit'](g, {'id': hp['id'], 'result': {'reactions': [300, 320, 280, 310, 330]}})
    assert m['state'] != 'active', m['state']
    assert balanced()
    return 'bot accepted a 10-Emblem quickdraw, played it (%s) and the duel settled' % m['subs'][bot.uid]['detail']


def t_saturday_war():
    """Saturday: the War Call. Bots wait for a real player to sign up, then sign up and fight."""
    CLOCK[0] = at(2026, 12, 12, 17, 50)
    g = human()
    S.live_join(g, {'w': 1, 'a': 'town', 'x': 0, 'z': 6.5}, 'poll')
    run(15 * 60)
    w = CW.W(1)
    assert not w['signups'], 'bots signed up before any real player'
    P['/war/signup'](g, {'dev': 'human-phone-Gage55'})
    run(4 * 60)
    war = w.get('war')
    assert war and war['state'] in ('countdown', 'battle'), (len(w['signups']), [(b.name, b.online(), b.try_call('/war/signup', {})) for b in B.BOTS.values() if b.rec['world'] == 1])
    n = sum(1 for uid in w['signups'] if uid in B.BOTS)
    run(25 * 60)
    war = w['war']
    assert war['state'] == 'done', war['state']
    fights = [f for uid, f in war['f'].items() if uid in B.BOTS]
    swings = sum(f['swings'] for f in fights)
    kos = sum(f['kos'] for f in fights)
    paid = {}
    for e in S.DB['ledger']:
        if e['why'] == 'war spoils' and e['to'].startswith('u:'):
            paid[S.DB['users'][e['to'][2:]]['username']] = paid.get(S.DB['users'][e['to'][2:]]['username'], 0) + e['amt']
    assert swings > 50, swings
    assert not any(f.get('flagged') for f in fights)
    assert balanced()
    return '%d bots signed up, %d swings, %d knockouts, score %s, winner %s, paid %s' % (
        n, swings, kos, war['score'], war.get('winner'), paid)


def t_switch_off():
    os.environ['FIFTYFIVEXTWO_BOTS'] = '0'
    run(10)
    assert not any(b.online() for b in B.BOTS.values())
    os.environ.pop('FIFTYFIVEXTWO_BOTS')
    return 'FIFTYFIVEXTWO_BOTS=0 logs every bot out'


if __name__ == '__main__':
    check('setup', setup)
    check('accounts', t_accounts)
    check('node signatures', t_sign)
    check('routine', t_routine)
    check('world 2 closed', t_world2_closed)
    check('weekday evening', t_play_evening)
    check('company for a real player', t_kept_company)
    check('chat reply from the model', t_chat_reply)
    check('staked duel with a real player', t_duel_human)
    check('saturday city war', t_saturday_war)
    check('off switch', t_switch_off)
    for r in RESULTS:
        print('%s  %-34s %s' % r)
    fails = [r for r in RESULTS if r[0] != 'PASS']
    print('\n%d passed, %d failed' % (len(RESULTS) - len(fails), len(fails)))
    sys.exit(1 if fails else 0)
