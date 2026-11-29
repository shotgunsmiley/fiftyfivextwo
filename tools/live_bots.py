"""Dev tool (1.4): fills a LOCAL test server with walking, chatting players for previews and load tests.
Never point it at the live server: the live game only ever shows real players.

  python tools/live_bots.py setup DATA_FILE OUT_TOKENS.json      # make a viewer + bot accounts in a fresh data file
  python tools/live_bots.py run PORT TOKENS.json PATHS.json      # connect the bots and walk them around town
PATHS.json comes from tools/live_paths.gd (walkable paths from the game's own path finder).
"""
import os, sys, json, random, socket, base64, struct, threading, time, urllib.request

BOTS = [('Brannoc', 1), ('Mira Vale', 1), ('Tobbin', 1), ('Ashka', 1), ('Old Pell', 1), ('Ysolde', 1),
        ('Kettle', 1), ('Rook77', 1), ('Fenna', 1), ('Durgan', 1), ('Lark', 2), ('Sable', 2), ('Quill', 2)]
LINES = ['anyone up for a duel?', 'selling iron at the trade post', 'gz on 20!', 'crystal vein is glittering',
         'who wants to plant flowers', 'nice cape', 'forge is busy today', 'heading down the mine', 'hello W1!',
         'wave back pls', 'boss soon?', 'lf crew']
BUSY = {'forge': 'forge', 'market': 'market', 'tavern': 'tavern', 'board': 'board', 'gambit_hall': 'hall'}


def setup(data_file, out):
    os.environ['FIFTYFIVEXTWO_DATA_FILE'] = data_file
    for line in open(os.path.join(os.path.dirname(__file__), '..', 'relaxed.env')):
        if '=' in line:
            k, v = line.strip().split('=', 1)
            os.environ[k] = v
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
    import server as S
    rng = random.Random(55)
    toks = {}
    for i, (name, w) in enumerate([('Adventurer', 1)] + BOTS):
        ip = '10.9.%d.1' % i
        S.REQ.ip = ip
        r = S.h_register({'username': name.replace(' ', '_'), 'password': 'secret123', 'dob': '1990-01-01',
                          'terms_accepted': True, 'terms_version': '2026-11-21'}, ip)
        u = S.DB['users'][S.DB['names'][name.replace(' ', '_').lower()]]
        u['created'] -= 86400 * rng.randint(3, 90)
        if name != 'Adventurer':
            u['appearance'] = {k: rng.randrange(n) for k, n in S.APPEARANCE_RANGES.items()}
            u['xp'] = 25 * rng.randint(2, 28) ** 2
            S.W(u)
            for _ in range(rng.choice([0, 1, 2, 3, 5])):
                item = S._give_piece(u, 'preview')[0]
                u['worn'][item['slot']] = item['id']
        else:
            u['xp'] = 25 * 9 ** 2
        toks[name.replace(' ', '_')] = {'token': r['token'], 'world': w}
    S.flush()
    json.dump(toks, open(out, 'w'))
    print('accounts', len(toks))


class Bot:
    def __init__(self, port, name, token, world, paths):
        self.name, self.token, self.world, self.paths, self.port = name, token, world, paths, port
        self.stops = paths['stops']
        self.at = random.randrange(len(self.stops))
        self.s = socket.create_connection(('127.0.0.1', port), timeout=30)
        key = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall(('GET /live HTTP/1.1\r\nHost: x\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n'
                        'Sec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n\r\n' % key).encode())
        head = b''
        while b'\r\n\r\n' not in head:
            head += self.s.recv(1)
        st = self.stops[self.at]
        self.send({'t': 'hi', 'tok': token, 'w': world, 'a': 'town', 'x': st['x'], 'z': st['z']})
        threading.Thread(target=self._drain, daemon=True).start()

    def send(self, obj):
        data = json.dumps(obj).encode()
        mask = os.urandom(4)
        n = len(data)
        head = struct.pack('!BB', 0x81, 0x80 | n) if n < 126 else struct.pack('!BBH', 0x81, 0x80 | 126, n)
        self.s.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def _drain(self):
        try:
            while self.s.recv(65536):
                pass
        except Exception:
            pass

    def http(self, path, body):
        req = urllib.request.Request('http://127.0.0.1:%d%s' % (self.port, path), json.dumps(body).encode(),
                                     {'Content-Type': 'application/json', 'Authorization': 'Bearer ' + self.token})
        try:
            urllib.request.urlopen(req, timeout=5).read()
        except Exception:
            pass

    def life(self):
        time.sleep(random.uniform(0, 3))
        while True:
            to = random.randrange(len(self.stops))
            if to == self.at:
                continue
            path = self.paths['paths'].get('%d_%d' % (self.at, to), [])
            if not path:
                continue
            st = self.stops[self.at]
            dist = 0.0
            x, z = st['x'], st['z']
            for px, pz in path:
                dist += ((px - x) ** 2 + (pz - z) ** 2) ** 0.5
                x, z = px, pz
            speed = 2.0 if dist < 5 else 5.0
            self.send({'t': 'busy', 'b': ''})
            self.send({'t': 'go', 'x': st['x'], 'z': st['z'], 'p': path, 's': speed})
            time.sleep(dist / speed + 0.3)
            self.at = to
            here = self.stops[to]['name']
            r = random.random()
            if here in BUSY and r < 0.6:
                self.send({'t': 'busy', 'b': BUSY[here]})
                time.sleep(random.uniform(6, 14))
            elif r < 0.25:
                self.http('/chat/send', {'channel': 'lobby', 'text': random.choice(LINES)})
                time.sleep(random.uniform(3, 6))
            elif r < 0.35:
                self.http('/emote', {'emote': random.choice(['wave', 'cheer', 'dance'])})
                time.sleep(3)
            else:
                time.sleep(random.uniform(0.5, 4))


def run(port, tok_file, paths_file):
    toks = json.load(open(tok_file))
    paths = json.load(open(paths_file))
    bots = []
    for name, t in toks.items():
        if name == 'Adventurer':
            continue
        b = Bot(int(port), name, t['token'], t['world'], paths)
        bots.append(b)
        threading.Thread(target=b.life, daemon=True).start()
    print('bots online', len(bots), flush=True)
    while True:
        time.sleep(1)


if __name__ == '__main__':
    if sys.argv[1] == 'setup':
        setup(sys.argv[2], sys.argv[3])
    else:
        run(sys.argv[2], sys.argv[3], sys.argv[4])
