"""fiftyfiveXtwo 1.4 worlds + live players. Runs the real server code.
Part 1 uses a fake clock and calls the live functions directly.
Part 2 starts the real server on a local port and connects 40 WebSocket phones across both worlds.
Run:  python test_live.py
"""
import os, sys, tempfile, importlib, time, json, socket, base64, struct, threading, random

for k in list(os.environ):
    if k.startswith('FIFTYFIVEXTWO_'):
        del os.environ[k]
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ['FIFTYFIVEXTWO_DATA_FILE'] = tempfile.mktemp(suffix='.json')
os.environ['FIFTYFIVEXTWO_WORLDS_OPEN'] = '1,2'   # World 2 is closed in the live game but its code is still tested
os.environ['FIFTYFIVEXTWO_RATE_BURST'] = '400'
os.environ['FIFTYFIVEXTWO_MAX_CONNECTIONS'] = '16'   # fewer request workers than phones: live sockets must not hold them
os.environ.pop('DATABASE_URL', None)
sys.path.insert(0, HERE)
S = importlib.import_module('server')
E = S.ApiError
REAL_NOW = S.now
CLOCK = [time.time()]
S.now = lambda: CLOCK[0]
RESULTS = []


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
def reg():
    N[0] += 1
    ip = '10.%d.%d.9' % (N[0] // 200, N[0] % 200)
    S.REQ.ip = ip
    name = 'lv%03d' % N[0]
    r = S.h_register({'username': name, 'password': 'secret123', 'dob': '1990-01-01', 'terms_accepted': True, 'terms_version': '2026-11-21'}, ip)
    u = S.DB['users'][S.DB['names'][name]]
    return u, r['token']


def reset():
    with S.LIVE_LOCK:
        for c in list(S.LIVE.values()):
            S.live_drop(c)
        S.LIVE.clear()


def payloads():
    """Run one tick; return {username: [payloads]} for socket phones and drain polling phones."""
    out = {}
    for c, p in S.live_tick():
        out.setdefault(c.name, []).append(p)
    return out


def t_join_and_see():
    reset()
    a, _ = reg()
    b, _ = reg()
    ca = S.live_join(a, {'w': 1, 'a': 'town', 'x': 1, 'z': 2}, 'ws')
    cb = S.live_join(b, {'w': 1, 'a': 'town', 'x': -3, 'z': 0}, 'ws')
    p = payloads()
    ja = p[a['username']][0]['j']
    assert [r['i'] for r in ja] == [b['username']], ja
    assert ja[0]['x'] == -3 and 'k' in ja[0] and 'lv' in ja[0]
    assert p[b['username']][0]['j'][0]['i'] == a['username']
    assert p[a['username']][0]['w'] == 1
    # nothing changed: no payload
    assert payloads() == {}
    return 'both see each other, quiet tick sends nothing'


def t_worlds_are_separate():
    reset()
    a, _ = reg()
    b, _ = reg()
    S.live_join(a, {'w': 1, 'a': 'town'}, 'ws')
    S.live_join(b, {'w': 2, 'a': 'town'}, 'ws')
    p = payloads()
    for nm in (a['username'], b['username']):
        assert 'j' not in p.get(nm, [{}])[0], p
    v = {w['id']: w['players'] for w in S.h_worlds({})['worlds']}
    assert v == {1: 1, 2: 1}, v
    assert a['world'] == 1 and b['world'] == 2
    return 'world 1 and world 2 do not see each other; counts %s' % v


def t_areas_are_separate():
    reset()
    a, _ = reg()
    b, _ = reg()
    ca = S.live_join(a, {'w': 1, 'a': 'town'}, 'ws')
    S.live_join(b, {'w': 1, 'a': 'mine'}, 'ws')
    p = payloads()
    assert 'j' not in p[a['username']][0]
    S.live_handle(ca, {'t': 'at', 'a': 'mine', 'x': 0, 'z': 3})
    p = payloads()
    assert p[a['username']][0]['j'][0]['i'] == b['username']
    assert p[b['username']][0]['j'][0]['i'] == a['username']
    S.live_handle(ca, {'t': 'at', 'a': 'cabin'})     # private: away
    p = payloads()
    assert p[b['username']][0]['l'] == [a['username']], p
    return 'town / mine are separate rooms; the cabin is private'


def t_walk_and_speed_cap():
    reset()
    a, _ = reg()
    b, _ = reg()
    ca = S.live_join(a, {'w': 1, 'a': 'town', 'x': 0, 'z': 0}, 'ws')
    S.live_join(b, {'w': 1, 'a': 'town', 'x': 5, 'z': 5}, 'ws')
    payloads()
    S.live_handle(ca, {'t': 'go', 'x': 0, 'z': 0, 'p': [[10, 0]], 's': 99})
    assert ca.speed == S.LIVE_SPEED
    p = payloads()
    m = p[b['username']][0]['m'][0]
    assert m['i'] == a['username'] and m['p'] == [[10, 0]] and m['s'] == S.LIVE_SPEED
    tick(1.0)
    x, z, rest = ca.pos()
    assert abs(x - 5.0) < 1e-6 and rest == [(10, 0)], (x, rest)
    # a phone claiming to be far ahead is not believed: the path starts from the server's estimate
    S.live_handle(ca, {'t': 'go', 'x': 30, 'z': 30, 'p': [[30, 31]], 's': 2})
    assert abs(ca.x - 5.0) < 1e-6 and ca.z == 0, (ca.x, ca.z)
    # a same-area teleport is not believed either
    S.live_handle(ca, {'t': 'at', 'a': 'town', 'x': -35, 'z': -35})
    assert abs(ca.x - 5.0) < 0.5, ca.x
    # small lag is fine
    tick(0.5)
    ex, ez, _ = ca.pos()
    S.live_handle(ca, {'t': 'go', 'x': ex + 1.0, 'z': ez, 'p': [[0, 0]], 's': 2})
    assert abs(ca.x - (ex + 1.0)) < 1e-6
    tick(30)
    x, z, rest = ca.pos()
    assert (x, z) == (0, 0) and rest == []
    return 'paths replay at <= %.0f m/s, far jumps snap back' % S.LIVE_SPEED


def t_busy_say_emote_look():
    reset()
    a, _ = reg()
    b, _ = reg()
    ca = S.live_join(a, {'w': 1, 'a': 'town'}, 'ws')
    S.live_join(b, {'w': 1, 'a': 'town'}, 'ws')
    payloads()
    S.live_handle(ca, {'t': 'busy', 'b': 'forge'})
    tick(3)
    S.REQ.ip = '10.0.0.1'
    S.POST_AUTH['/chat/send'](a, {'channel': 'lobby', 'text': 'hello town'})
    S.live_handle(ca, {'t': 'emo', 'e': 'wave'})
    S.live_handle(ca, {'t': 'busy', 'b': 'Robert"); drop'})
    p = payloads()[b['username']][0]
    assert p['b'] == [{'i': a['username'], 'b': ''}], p   # junk busy -> cleared
    assert p['c'] == [{'i': a['username'], 'm': 'hello town'}], p
    assert p['e'] == [{'i': a['username'], 'e': 'wave'}], p
    S.live_refresh_look(a)
    a['xp'] += 100000
    S.live_refresh_look(a)
    p = payloads()[b['username']][0]
    assert p['k'][0]['lv'] > 1, p
    return 'busy icon, chat bubble, wave and look/level updates reach others'


def t_chat_per_world():
    reset()
    a, _ = reg()
    b, _ = reg()
    S.live_join(a, {'w': 1, 'a': 'town'}, 'ws')
    S.live_join(b, {'w': 2, 'a': 'town'}, 'ws')
    tick(3)
    S.POST_AUTH['/chat/send'](a, {'channel': 'lobby', 'text': 'from w1'})
    S.POST_AUTH['/chat/send'](b, {'channel': 'lobby', 'text': 'from w2'})
    ha = [m['text'] for m in S.h_history(a, {'channel': ['lobby']})['messages']]
    hb = [m['text'] for m in S.h_history(b, {'channel': ['lobby']})['messages']]
    assert 'from w1' in ha and 'from w2' not in ha, ha
    assert 'from w2' in hb and 'from w1' not in hb, hb
    return 'lobby chat is per world'


def t_one_conn_per_account_and_cap():
    reset()
    a, _ = reg()
    c1 = S.live_join(a, {'w': 1, 'a': 'town'}, 'ws')
    c2 = S.live_join(a, {'w': 2, 'a': 'town'}, 'ws')
    assert not c1.alive and c2.alive and S.live_of(a['uid']) is c2
    old = S.WORLD_CAP
    S.WORLD_CAP = 1
    try:
        b, _ = reg()
        raises('world_full', lambda: S.live_join(b, {'w': 2, 'a': 'town'}, 'ws'))
        S.live_join(b, {'w': 1, 'a': 'town'}, 'ws')
        # rejoining your own full world is fine
        S.live_join(a, {'w': 2, 'a': 'mine'}, 'ws')
    finally:
        S.WORLD_CAP = old
    return 'a second phone replaces the first; full worlds refuse new players'


def t_poll_fallback():
    reset()
    a, _ = reg()
    b, _ = reg()
    S.live_join(a, {'w': 1, 'a': 'town', 'x': 2, 'z': 2}, 'ws')
    r = S.h_live_poll(b, {'w': 1, 'a': 'town', 'x': 0, 'z': 0})
    assert r['ticks'] == [] and r['w'] == 1
    p = payloads()
    assert p[a['username']][0]['j'][0]['i'] == b['username']
    r = S.h_live_poll(b, {'w': 1, 'msgs': [{'t': 'go', 'x': 0, 'z': 0, 'p': [[1, 1]], 's': 2}]})
    assert r['ticks'][0]['j'][0]['i'] == a['username'], r
    tick(S.LIVE_POLL_TTL + 1)
    p = payloads()
    assert p[a['username']][0]['l'] == [b['username']], p
    return 'polling phones see and are seen, and time out'


def t_player_card_and_friends():
    reset()
    a, _ = reg()
    b, _ = reg()
    S.live_join(b, {'w': 2, 'a': 'town'}, 'ws')
    r = S.h_player(a, {'name': [b['username'].upper()]})['player']
    assert r['username'] == b['username'] and r['world'] == 2 and not r['friend'] and not r['me']
    raises('no_player', lambda: S.h_player(a, {'name': ['nobody_here']}))
    me = S.GET_AUTH['/me'](a, {})
    assert [w['id'] for w in me['worlds']] == [1, 2] and me['world'] == 1
    return 'player card shows level, rank and world'


def t_many_in_one_room():
    reset()
    us = [reg()[0] for _ in range(80)]
    for i, u in enumerate(us):
        S.live_join(u, {'w': 1, 'a': 'town', 'x': i * 0.3, 'z': 0}, 'ws')
    p = payloads()
    n = len(p[us[0]['username']][0]['j'])
    assert n == S.LIVE_SEND, n
    return '80 players in one town: each phone gets the nearest %d' % n


# ---------------------------------------------------------------- part 2: real sockets
class Phone:
    def __init__(self, port, token, world, area='town'):
        self.s = socket.create_connection(('127.0.0.1', port), timeout=10)
        key = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall(('GET /live HTTP/1.1\r\nHost: x\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n'
                        'Sec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n\r\n' % key).encode())
        head = b''
        while b'\r\n\r\n' not in head:
            head += self.s.recv(1)
        assert b' 101 ' in head, head
        self.f = self.s.makefile('rb')
        self.msgs = []
        self.lock = threading.Lock()
        self.send({'t': 'hi', 'tok': token, 'w': world, 'a': area, 'x': random.uniform(-5, 5), 'z': random.uniform(-5, 5)})
        threading.Thread(target=self._read, daemon=True).start()

    def send(self, obj):
        data = json.dumps(obj).encode()
        mask = os.urandom(4)
        n = len(data)
        head = struct.pack('!BB', 0x81, 0x80 | n) if n < 126 else struct.pack('!BBH', 0x81, 0x80 | 126, n)
        self.s.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def _read(self):
        try:
            while True:
                h = self.f.read(2)
                if len(h) < 2:
                    return
                n = h[1] & 0x7F
                if n == 126:
                    n = struct.unpack('!H', self.f.read(2))[0]
                elif n == 127:
                    n = struct.unpack('!Q', self.f.read(8))[0]
                data = self.f.read(n)
                if h[0] & 0x0F == 1:
                    with self.lock:
                        self.msgs.append(json.loads(data))
        except Exception:
            return

    def seen(self):
        names = set()
        with self.lock:
            for m in self.msgs:
                for r in m.get('j', []):
                    names.add(r['i'])
                for nm in m.get('l', []):
                    names.discard(nm)
        return names


def t_real_sockets():
    reset()
    S.now = REAL_NOW
    srv = S.GameServer(('127.0.0.1', 0), S.Handler)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    threading.Thread(target=S.live_loop, daemon=True).start()
    users = [reg() for _ in range(40)]
    phones = []
    for i, (u, tok) in enumerate(users):
        phones.append(Phone(port, tok, 1 if i < 25 else 2))
    time.sleep(2.0)
    w1 = {u['username'] for u, _ in users[:25]}
    w2 = {u['username'] for u, _ in users[25:]}
    for i, ph in enumerate(phones):
        me = users[i][0]['username']
        want = (w1 if i < 25 else w2) - {me}
        got = ph.seen()
        assert got == want, (me, len(got), len(want))
    # the request workers are free again: a normal request still answers
    s = socket.create_connection(('127.0.0.1', port), timeout=5)
    s.sendall(b'GET /worlds HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n')
    body = b''
    while True:
        d = s.recv(4096)
        if not d:
            break
        body += d
    js = json.loads(body.split(b'\r\n\r\n', 1)[1])
    counts = {w['id']: w['players'] for w in js['worlds']}
    assert counts == {1: 25, 2: 15}, counts
    # everyone in world 1 walks; the others in world 1 hear about it within a tick or two
    t0 = time.time()
    for ph in phones[:25]:
        ph.send({'t': 'go', 'p': [[3, 3]], 's': 2})
    time.sleep(1.5)
    moved = 0
    for ph in phones[:25]:
        with ph.lock:
            moved += sum(len(m.get('m', [])) for m in ph.msgs)
    assert moved >= 25 * 24, moved
    # one phone hangs up: the others see it leave
    phones[0].s.shutdown(socket.SHUT_RDWR)
    time.sleep(1.5)
    gone = users[0][0]['username']
    assert gone not in phones[1].seen()
    for ph in phones[1:]:
        try:
            ph.s.close()
        except Exception:
            pass
    srv.shutdown()
    return '40 phones over real WebSockets (25 on W1, 15 on W2): everyone saw exactly their own world, %d move updates, /worlds %s' % (moved, counts)


for name, fn in [('join and see', t_join_and_see), ('worlds separate', t_worlds_are_separate),
                 ('areas separate', t_areas_are_separate), ('walk + speed cap', t_walk_and_speed_cap),
                 ('busy/say/emote/look', t_busy_say_emote_look), ('chat per world', t_chat_per_world),
                 ('one conn + cap', t_one_conn_per_account_and_cap), ('poll fallback', t_poll_fallback),
                 ('player card', t_player_card_and_friends), ('crowd', t_many_in_one_room),
                 ('real sockets', t_real_sockets)]:
    check(name, fn)

for r in RESULTS:
    print('%s  %-22s %s' % r)
fails = [r for r in RESULTS if r[0] == 'FAIL']
print('\n%d passed, %d failed' % (len(RESULTS) - len(fails), len(fails)))
sys.exit(1 if fails else 0)
