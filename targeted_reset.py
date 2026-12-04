"""One-time targeted progress reset. No public reset endpoint."""
import hashlib
import json
import os

RESET_ID = 'owner-bots-reset-20261204-v1'
ENV = 'FIFTYFIVEXTWO_TARGETED_RESET'
HOST = 'fiftyfivextwo.onrender.com'
REPO = 'shotgunsmiley/fiftyfivextwo'
IDENTITY = ('uid', 'username', 'pw_salt', 'pw_hash', 'created', 'dob',
            'terms_version', 'terms_accepted_at', 'age_verified', 'cashout_blocked',
            'muted', 'banned', 'flagged', 'strikes', 'last_strike', 'crew',
            'city', 'city_t', 'city_how', 'city_devs', 'world', 'device', 'devices', 'ip', 'ips')
LOOK = {'skin': 0, 'body': 0, 'face': 0, 'hair_style': 0, 'hair_color': 4,
        'shirt': 0, 'pants': 0, 'accent': 0}


def production():
    return (os.environ.get('RENDER_EXTERNAL_HOSTNAME') == HOST
            and os.environ.get('RENDER_GIT_REPO_SLUG') == REPO
            and os.environ.get('RENDER_GIT_BRANCH') == 'main'
            and os.environ.get('FIFTYFIVEXTWO_TEST_SERVER', '').lower() not in ('1', 'true', 'yes')
            and bool(os.environ.get('DATABASE_URL')))


def scope(db, username):
    users = db['users']
    uid = db['names'].get(username)
    records = db.get('bots', {}).get('list', [])
    bots = {r['uid'] for r in records}
    if (len(records) != 20 or len(bots) != 20 or not bots.issubset(users)
            or len(set(users) - bots) != 3 or uid not in users or uid in bots
            or users[uid]['username'].lower() != username or not users[uid].get('pw_hash')):
        raise RuntimeError('Target reset refused: profile or server scope does not match')
    return uid, bots


def _mentions(obj, ids):
    if isinstance(obj, str):
        return obj in ids
    if isinstance(obj, list):
        return any(_mentions(x, ids) for x in obj)
    if isinstance(obj, dict):
        return bool(ids.intersection(obj)) or any(_mentions(x, ids) for x in obj.values())
    return False


def cancel_scoped(g, ids):
    db = g['DB']
    # Cancel only obligations wholly inside the reset scope. Existing mixed
    # commitments must finish normally; neither outsider can lose a stake.
    def payout(to, amount, reason, ref):
        g['move']('escrow', g['U'](to), amount, reason, ref)
    for q in list(db['queue']):
        if q['uid'] in ids:
            payout(q['uid'], q['stake'], 'queue_cancel', '')
            db['queue'].remove(q)
    for inv in list(db['invites']):
        parties = {inv['from'], inv['to']}
        if parties & ids:
            if not parties <= ids:
                raise RuntimeError('Target reset paused: outstanding invitation with another player')
            payout(inv['from'], inv['stake'], 'invite_expired', inv['id'])
            db['invites'].remove(inv)
    for match in db['matches'].values():
        players = set(match['players'])
        if match['state'] == 'active' and not match.get('series') and players <= ids:
            for player in match['players']:
                payout(player, match['stake'], 'duel_refund', match['id'])
            match['state'] = 'void'
            match['result'] = {'winner': None, 'reason': 'progress reset'}
    for row in db.get('market', []):
        if row.get('seller') in ids and row['state'] == 'open':
            row['state'] = 'cancelled'
    for row in db.get('rentals', []):
        if row.get('owner') in ids and row['state'] == 'offered':
            row['state'] = 'closed'
    for row in db.get('bounties', []):
        if row.get('by') in ids and row['state'] == 'open':
            payout(row['by'], row['amount'], 'bounty_refund', row['id'])
            row['state'] = 'expired'


def validate_pending(db, ids):
    # Do not touch another player's escrow, rental, shipment, or active competition.
    for key, terminals in {
        'matches': {'void', 'settled', 'done', 'cancelled', 'expired'},
        'series': {'void', 'settled', 'done', 'cancelled', 'expired', 'declined'},
        'rentals': {'settled', 'returned', 'done', 'cancelled', 'expired', 'closed'},
        'trades': {'settled', 'done', 'cancelled', 'expired', 'closed', 'paid', 'delivered', 'equipped', 'signed'},
        'tournaments': {'settled', 'done', 'cancelled', 'expired', 'closed', 'finished'},
        'teams': {'settled', 'done', 'cancelled', 'expired', 'closed', 'finished'},
        'cups': {'settled', 'done', 'cancelled', 'expired', 'closed', 'finished'},
    }.items():
        rows = db.get(key, {})
        for row in rows.values() if isinstance(rows, dict) else rows:
            if (_mentions(row, ids) and row.get('state') not in terminals
                    and row.get('status') not in terminals):
                raise RuntimeError('Target reset paused: unresolved ' + key)
    if _mentions(db.get('queue', []), ids):
        raise RuntimeError('Target reset paused: ongoing matchmaking')
    if any(u.get('wallet', {}).get('lots') or u.get('wallet', {}).get('reserved')
           for uid, u in db['users'].items() if uid in ids):
        raise RuntimeError('Target reset paused: wallet reservations')


def transform(g, username):
    db = g['DB']
    if db.get('targeted_resets', {}).get(RESET_ID):
        return False
    if any(g['cashout_flag'](flag) for flag in g['CASHOUT_FLAGS']):
        raise RuntimeError('Target reset refused: cash-out settings not all off')
    uid, bots = scope(db, username)
    ids = bots | {uid}
    cancel_scoped(g, ids)
    validate_pending(db, ids)
    for key in sorted(ids):
        old = db['users'][key]
        amount = old.get('balance', 0)
        if type(amount) is not int or amount < 0:
            raise RuntimeError('Target reset refused: invalid balance')
        g['move'](g['U'](key), 'burn', amount, 'targeted progress reset', RESET_ID)
        fresh = g['new_user'](old['username'])
        fresh.update({k: old[k] for k in IDENTITY if k in old})
        fresh['appearance'] = dict(LOOK if key == uid else old['appearance'])
        recipe = g['RECIPES']['iron_pickaxe']
        fresh['gear']['pickaxe'] = {'recipe': 'iron_pickaxe', 'name': recipe['name'],
                                   'slot': 'pickaxe', 'tier': 'iron', 'stars': 0,
                                   'dur': recipe['durability'], 'max_dur': recipe['durability']}
        db['users'][key] = g['user_fix'](fresh)
    db['sessions'] = {k: v for k, v in db['sessions'].items() if v['uid'] not in ids}
    db['node_sessions'] = {k: v for k, v in db.get('node_sessions', {}).items()
                           if not _mentions(v, ids)}
    # Keep historical records and item IDs used by shared references; unlist only
    # target-owned cosmetics. Inventory ownership is represented by the new wardrobe.
    # Fail closed for any removed wardrobe item exposed in a player listing.
    if _mentions(db.get('market', {}), ids):
        market = db['market']
        for row in market.values() if isinstance(market, dict) else market:
            if isinstance(row, dict) and _mentions(row, ids) and row.get('state') not in {
                'sold', 'cancelled', 'expired', 'settled', 'closed'
            }:
                raise RuntimeError('Target reset paused: open market listing')
    owner = db['users'][uid]
    g['admin_grant'].max_out(owner)
    for key, recipe in g['RECIPES'].items():
        if 'slot' in recipe and recipe['slot'] in ('pickaxe', 'gauntlets', 'visor'):
            owner.setdefault('stash', {})['owner_' + key] = {
                'recipe': key, 'name': recipe['name'], 'slot': recipe['slot'],
                'tier': recipe.get('tier', key.split('_')[0]), 'stars': g['MAX_STARS'],
                'dur': recipe['durability'], 'max_dur': recipe['durability']}
    collect = g['town_collect']
    collect.C(owner)['curios'] = dict.fromkeys(collect.PAGE_OF, int(g['now']()))
    owner['cosmetics'] = sorted(g['SHOP_BY_ID'])
    g['W'](owner)
    for key in sorted(g['KIT_ITEMS']):
        g['_new_item'](owner, g['_kit_rec'](key), 'owner_grant', 'Owner collection.', bound=True)
    mc = g['medieval_cosmetics']
    for rarity, unused in mc.ODDS:
        for pid, variant in mc._candidates(rarity):
            seed = int(hashlib.sha256(f'{pid}:{variant}'.encode()).hexdigest()[:7], 16)
            rec = mc._recipe(g['IG'], pid, variant, seed)
            g['_new_item'](owner, rec, 'owner_grant', 'Owner collection.', bound=True)
    for skill in g['COMMIT_SKILLS']:
        g['_grant_cape'](owner, skill, 7)
    owner['worn'] = {}
    owner['appearance'] = dict(LOOK)
    mods = db.setdefault('mod', {}).setdefault('mods', [])
    if username not in mods:
        mods.append(username)
    db['owner_tools_uid'] = uid
    db.setdefault('targeted_resets', {})[RESET_ID] = {'bots': len(bots), 'owner': uid}
    g['audit']('targeted_progress_reset', actor='owner', uid=uid,
               after={'bot_count': len(bots), 'player_count': 1, 'max_owner': True},
               reason=RESET_ID)
    if sum(u['balance'] for u in db['users'].values()) + sum(db['accounts'].values()) != 0:
        raise RuntimeError('Target reset refused: ledger does not balance')
    return True


def persist(g, original):
    """Backup and publish together; never overwrite a racing writer."""
    import psycopg2
    db = g['DB']
    text = json.dumps(db, separators=(',', ':'))
    digest = hashlib.sha256(original.encode()).hexdigest()
    with psycopg2.connect(os.environ['DATABASE_URL'], connect_timeout=8) as conn:
        with conn.cursor() as cur:
            cur.execute('SELECT doc FROM fiftyfivextwo_state WHERE id = 1 FOR UPDATE')
            row = cur.fetchone()
            if not row or row[0] != original:
                raise RuntimeError('Target reset refused: state changed during startup')
            cur.execute('CREATE TABLE IF NOT EXISTS fiftyfivextwo_private_reset_backups '
                        '(id TEXT PRIMARY KEY, digest TEXT NOT NULL, doc TEXT NOT NULL)')
            cur.execute('INSERT INTO fiftyfivextwo_private_reset_backups (id,digest,doc) '
                        'VALUES (%s,%s,%s)', (RESET_ID, digest, original))
            cur.execute('SELECT digest,doc FROM fiftyfivextwo_private_reset_backups WHERE id=%s', (RESET_ID,))
            if cur.fetchone() != (digest, original):
                raise RuntimeError('Target reset refused: backup verification failed')
            cur.execute('UPDATE fiftyfivextwo_state SET doc=%s WHERE id=1', (text,))
    conn.close()


def boot(g):
    username = os.environ.get(ENV, '').strip().lower()
    if not username:
        return
    if not production() or g['STORE'].name != 'postgres':
        raise RuntimeError('Target reset refused: not using the production database')
    if g['DB'].get('targeted_resets', {}).get(RESET_ID):
        return
    if not isinstance(g['STARTUP_PG_RAW'], str):
        raise RuntimeError('Target reset refused: production snapshot not loaded')
    if transform(g, username):
        persist(g, g['STARTUP_PG_RAW'])
        print('Targeted reset committed: 1 owner, 20 bots, 2 other profiles unchanged.', flush=True)


def maintenance(g):
    """Run the exact plan in memory before allowing the maintenance cutover."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    username = os.environ.get(ENV, '').strip().lower()
    if not username or not production() or g['STORE'].name != 'postgres':
        raise RuntimeError('Target reset preflight: production configuration missing')
    if not transform(g, username):
        raise RuntimeError('Target reset preflight: already applied')
    class Maintenance(BaseHTTPRequestHandler):
        def do_GET(self):
            health = self.path in ('/health', '/')
            self.reply(200 if health else 503)
        def do_POST(self):
            self.reply(503)
        def reply(self, status):
            body = b'{"ok":false,"maintenance":true,"message":"Brief progress reset maintenance. Try again shortly."}'
            self.send_response(status)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(body)
    print('Targeted reset preflight passed (read-only): maintenance listening.', flush=True)
    ThreadingHTTPServer(('0.0.0.0', int(os.environ.get('PORT', '10000'))), Maintenance).serve_forever()
