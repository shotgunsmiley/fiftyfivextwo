"""One-time level-one reset; keeps the sole human login and Postgres restore point."""
import copy
import hashlib
import json
import os
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

RESET_ID = 'level-one-2026-12-04'
PROD = 'fiftyfivextwo.onrender.com'
STARTING_LOOK = {'skin': 0, 'body': 0, 'face': 0, 'hair_style': 0, 'hair_color': 4,
                 'shirt': 0, 'pants': 0, 'accent': 0}

def production():
    return (os.getenv('RENDER_EXTERNAL_HOSTNAME') == PROD
            and os.getenv('RENDER_GIT_REPO_SLUG') == 'shotgunsmiley/fiftyfivextwo'
            and os.getenv('RENDER_GIT_BRANCH') == 'main'
            and os.getenv('IS_PULL_REQUEST') != 'true'
            and os.getenv('FIFTYFIVEXTWO_TEST_SERVER') not in ('1', 'true'))


def maintenance(port):
    """Quiesce writes during a two-deploy cutover. No game modules start."""
    import psycopg2
    url = os.environ.get('DATABASE_URL', '').strip()
    if not url:
        raise RuntimeError('No production Postgres configured')
    conn = psycopg2.connect(url, connect_timeout=10)
    try:
        with conn, conn.cursor() as cur:
            cur.execute('SET TRANSACTION READ ONLY')
            cur.execute('SELECT doc FROM fiftyfivextwo_state WHERE id = 1')
            row = cur.fetchone()
            old = json.loads(row[0]) if row else {}
            bot_ids = {x.get('uid') for x in old.get('bots', {}).get('list', [])}
            accounts = [u for uid, u in old.get('users', {}).items()
                        if u.get('city_how') != 'bot' and uid not in bot_ids]
            if len(accounts) != 1 or not accounts[0].get('pw_hash') or not accounts[0].get('pw_salt'):
                raise ValueError('Maintenance refused: expected exactly one existing human login')
    finally:
        conn.close()
    print('Postgres preflight passed: one human login; now draining the old service', flush=True)
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path.rstrip('/') in ('', '/health'):
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Cache-Control', 'no-store')
                self.end_headers()
                self.wfile.write(b'{"ok":true,"maintenance":true}')
            else:
                self.unavailable()

        def unavailable(self):
            self.send_response(503)
            self.send_header('Retry-After', '60')
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()

        do_POST = unavailable
    ThreadingHTTPServer(('0.0.0.0', port), Handler).serve_forever()


