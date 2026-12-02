"""fiftyfiveXtwo save migrations (master prompt phase 1).

The whole game state is one JSON snapshot (server.DB), saved to Postgres or a file. Before this
module, new fields were added with setdefault() calls scattered through the server. From here on,
every change to the saved shape is a numbered migration:

  * DB['schema'] is the version the snapshot is at (0 = before this module existed).
  * DB['migrations'] is an append-only log: version, name, time, and a short report.
  * Each migration is idempotent (running it twice changes nothing the second time), keeps every
    existing balance, item and faction, and fills new fields with explicit, documented defaults.
  * user_fix() is wrapped so an account that is created or loaded later gets the same defaults.

Rehearse on a copy of a snapshot without touching it:
    python3 tools/migrate_rehearsal.py path/to/snapshot.json
"""
import time

S = None

# ---------------------------------------------------------------------------- migration 1
# Wallet buckets (master prompt A01, section 2). A balance is split into
#   fresh    = balance - eligible - (nothing else: reservations leave the balance while staked)
#   eligible = proceeds of a settled, nonzero, decisive wager (a proposed game rule; no cash value)
# POLICY for history: nobody's past Emblems have a known wager provenance, so every existing
# balance starts 100% FRESH. Nothing becomes eligible without a new settled wager.
WALLET_DEFAULT = {'eligible': 0, 'rules_ack': 0, 'provenance': 'legacy_fresh', 'reserved': {}}


def user_wallet_defaults(u, legacy=True):
    w = u.get('wallet')
    if not isinstance(w, dict):
        w = {}
        u['wallet'] = w
    for k, v in WALLET_DEFAULT.items():
        if k not in w:
            w[k] = dict(v) if isinstance(v, dict) else v
    if not legacy and w.get('provenance') == 'legacy_fresh' and not w.get('eligible'):
        w['provenance'] = 'new_account'
    # never more eligible than the balance holds
    w['eligible'] = max(0, min(int(w.get('eligible', 0)), int(u.get('balance', 0))))
    return w


def m001_wallet_buckets(DB):
    n = 0
    total = 0
    for u in DB['users'].values():
        had = isinstance(u.get('wallet'), dict)
        user_wallet_defaults(u, legacy=True)
        if not had:
            n += 1
            total += int(u.get('balance', 0))
    DB.setdefault('receipts', {})       # receipt id -> settlement receipt (A12)
    DB.setdefault('actions', {})        # action id -> stored reply, for retry-safe calls (E10)
    return {'accounts_given_wallets': n, 'emblems_marked_fresh': total}


def m002_xp_curve(DB):
    """E09: every account onto the 50 + 25L curve, no level lost, trials below your level passed."""
    import progression
    lifted = 0
    for u in DB['users'].values():
        if progression.migrate_account(u):
            lifted += 1
    return {'accounts': len(DB['users']), 'lifted_to_keep_level': lifted}


MIGRATIONS = [
    (1, 'wallet_buckets', m001_wallet_buckets),
    (2, 'xp_curve', m002_xp_curve),
]
LATEST = MIGRATIONS[-1][0]


def balances_snapshot(DB):
    users = sum(int(u.get('balance', 0)) for u in DB['users'].values())
    system = sum(int(v) for v in DB.get('accounts', {}).values())
    return {'users': len(DB['users']), 'user_emblems': users, 'system_sum': system, 'zero_sum': users + system == 0}


def run(DB, clock=time.time):
    """Bring DB up to LATEST. Returns the list of reports for the migrations that ran."""
    DB.setdefault('migrations', [])
    cur = int(DB.get('schema', 0))
    ran = []
    for ver, name, fn in MIGRATIONS:
        if ver <= cur:
            continue
        before = balances_snapshot(DB)
        report = fn(DB) or {}
        after = balances_snapshot(DB)
        if before['user_emblems'] != after['user_emblems'] or before['system_sum'] != after['system_sum']:
            raise RuntimeError('migration %d (%s) changed balances: %r -> %r' % (ver, name, before, after))
        DB['schema'] = ver
        entry = {'v': ver, 'name': name, 't': round(clock(), 3), 'report': report, 'balances': after}
        DB['migrations'].append(entry)
        ran.append(entry)
    return ran


def install(g):
    global S
    import sys
    S = sys.modules[g['__name__']]
    with S.DB_LOCK:
        ran = run(S.DB, S.now)
    if ran:
        S.save()
        for e in ran:
            print('migration %d %s: %r' % (e['v'], e['name'], e['report']), flush=True)

    _prev_fix = g['user_fix']

    def user_fix(u):
        _prev_fix(u)
        user_wallet_defaults(u, legacy=False)     # loaded accounts were migrated above; anything new is new
        return u
    g['user_fix'] = user_fix

    _prev_new = g['new_user']

    def new_user(*a, **k):
        u = _prev_new(*a, **k)
        user_wallet_defaults(u, legacy=False)
        return u
    g['new_user'] = new_user
