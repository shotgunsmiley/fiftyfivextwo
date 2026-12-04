"""Audited Emblem minting and gifting for the single enrolled owner."""
import re
from pathlib import Path
from urllib.parse import urlsplit

ACTION_ID = re.compile(r'[0-9a-f-]{36}\Z')
MAX_AMOUNT, DAILY_MINT = 1000, 5000


def install(g):
    db = g['DB']
    def grant(u, body):
        if not db.get('owner_tools_uid') or db['owner_tools_uid'] != u['uid']:
            raise g['ApiError']('not_found', 'Unknown address.', 404)
        if any(g['cashout_flag'](x) for x in g['CASHOUT_FLAGS']):
            raise g['ApiError']('cashout_guard', 'Owner tools are disabled when cash-out is on.', 403)
        mode, amount, action = (body.get(k) for k in ('mode', 'amount', 'action_id'))
        username = str(body.get('username') or '').strip().lower()
        if mode not in ('create', 'give') or type(amount) is not int or not 1 <= amount <= MAX_AMOUNT:
            raise g['ApiError']('bad_grant', 'Use a whole number from 1 to 1,000.')
        if not isinstance(action, str) or not ACTION_ID.fullmatch(action):
            raise g['ApiError']('bad_action', 'Invalid action ID.')
        if mode == 'give' and not g['NAME_RE'].fullmatch(username):
            raise g['ApiError']('bad_username', 'Enter the recipient’s username.')
        uid = db['names'].get(username) if mode == 'give' else u['uid']
        if uid not in db['users'] or (mode == 'give' and uid == u['uid']):
            raise g['ApiError']('bad_recipient', 'Choose another existing profile.')
        reason = str(body.get('reason') or '').strip()
        if not 4 <= len(reason) <= 120:
            raise g['ApiError']('note_required', 'Add a reason of 4 to 120 characters.')
        records = db.setdefault('owner_emblem_actions', {})
        args = [mode, amount, uid, reason]
        row = records.get(action)
        if row:
            if row['args'] != args:
                raise g['ApiError']('action_conflict', 'This action ID was already used.', 409)
        else:
            day = g['day_key']()
            today = [r for r in records.values() if r['day'] == day]
            if len(today) >= 50:
                raise g['ApiError']('daily_limit', '50 owner actions per day.', 429)
            if mode == 'create' and amount + sum(r['args'][1] for r in today if r['args'][0] == 'create') > DAILY_MINT:
                raise g['ApiError']('daily_limit', '5,000 owner-minted Emblems per day.', 429)
            src = 'mint' if mode == 'create' else g['U'](u['uid'])
            # Never move wager proceeds through an owner gift.
            if mode == 'give' and g['wallet'].fresh(u) < amount:
                raise g['ApiError']('insufficient_emblems', 'Not enough fresh Emblems. Create some first.')
            g['move'](src, g['U'](uid), amount, 'owner ' + mode, action)
            g['audit']('owner_emblems_' + mode, actor='owner:' + u['uid'], uid=uid,
                       after={'amount': amount}, reason=reason)
            row = records[action] = {'args': args, 'day': day, 'result':
                   {'ok': True, 'amount': amount, 'username': db['users'][uid]['username'],
                    'owner_balance': u['balance']}}
        try:
            g['flush']()
        except Exception:
            g['save']()
            raise g['ApiError']('save_pending', 'Save not confirmed. Retry the same action.', 503)
        return row['result']

    g['POST_AUTH']['/owner/emblems'] = grant
    get_me = g['GET_AUTH']['/me']
    def me(u, q):
        out = get_me(u, q)
        if u['uid'] == db.get('owner_tools_uid'):
            out['owner_tools'] = True
        return out
    g['GET_AUTH']['/me'] = me
    previous = g['Handler'].do_GET

    def get(handler):
        if urlsplit(handler.path).path != '/owner-tools':
            return previous(handler)
        if not db.get('owner_tools_uid'):
            return previous(handler)
        page = Path(__file__).with_name('owner_tools.html').read_bytes()
        handler.send_response(200)
        for k, v in {'Content-Type':'text/html; charset=utf-8', 'Content-Length':str(len(page)),
                     'Cache-Control':'no-store', 'X-Content-Type-Options':'nosniff',
                     'Referrer-Policy':'no-referrer',
                     'Content-Security-Policy':"default-src 'none'; connect-src 'self'; script-src 'self'; style-src 'unsafe-inline'; form-action 'none'; frame-ancestors 'none'"}.items():
            handler.send_header(k,v)
        handler.end_headers()
        handler.wfile.write(page)

    def get_page(handler):
        if urlsplit(handler.path).path != '/owner-tools.js':
            return get(handler)
        if not db.get('owner_tools_uid'):
            return previous(handler)
        js = Path(__file__).with_name('owner_tools.js').read_bytes()
        handler.send_response(200)
        handler.send_header('Content-Type', 'text/javascript; charset=utf-8')
        handler.send_header('X-Content-Type-Options', 'nosniff')
        handler.send_header('Cache-Control', 'no-store')
        handler.send_header('Content-Length', str(len(js)))
        handler.end_headers()
        handler.wfile.write(js)

    g['Handler'].do_GET = get_page
