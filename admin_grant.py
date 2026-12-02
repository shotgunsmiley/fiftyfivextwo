"""Owner grants for test accounts, applied once at start-up.

The owner sets FIFTYFIVEXTWO_GRANTS on the server (Render), for example
    g1:smileyplz:50:max
Entries are separated by commas: grant id, username, Emblems to mint, and "max" to max the account
(every skill at 99, player level 99, void pickaxe, gauntlets and visor at full stars, 500 of each ore).
Each grant id is applied only once (kept in DB['admin_grants']), so restarts and redeploys never
repeat it. Emblems are minted through the ledger with the reason "admin grant", and every grant is
written to the audit log. There is no route: only someone who can change the server's settings can
grant anything.
"""
import os

MAX_XP = 25 * 98 * 98          # exactly level 99 (player level and every skill)
MAX_ORE = 500


class _NS:
    def __init__(self, g):
        self.__dict__['g'] = g

    def __getattr__(self, k):
        return self.g[k]


S = None


def parse(spec):
    out = []
    for part in (spec or '').split(','):
        bits = [b.strip() for b in part.strip().split(':')]
        if len(bits) < 3 or not bits[0] or not bits[1]:
            continue
        try:
            n = max(0, min(10000, int(bits[2])))
        except ValueError:
            continue
        out.append({'id': bits[0], 'user': bits[1].lower(), 'emblems': n, 'max': len(bits) > 3 and bits[3] == 'max'})
    return out


def max_out(u):
    u['xp'] = max(int(u.get('xp', 0)), MAX_XP)
    try:
        import town_life
        sk = town_life.L(u)['skills']
        for s in town_life.SKILLS:
            sk[s] = max(int(sk.get(s, 0)), MAX_XP)
    except Exception as e:      # the skills module is optional on older builds
        print('admin grant: skills not set (%s)' % e, flush=True)
    for slot, label in (('pickaxe', 'Pickaxe'), ('gauntlets', 'Gauntlets'), ('visor', 'Visor')):
        rid = 'void_' + slot
        r = S.RECIPES.get(rid, {'durability': 600})
        u['gear'][slot] = {'recipe': rid, 'name': 'Void ' + label, 'slot': slot, 'tier': 'void', 'stars': S.MAX_STARS,
                           'dur': r['durability'], 'max_dur': r['durability']}
    try:
        import progression
        progression.T(u)['passed'] = list(progression.GATES)     # maxed accounts have proved every trial
    except Exception:
        pass
    for k in S.ORES:
        u['ore'][k] = max(int(u['ore'].get(k, 0)), MAX_ORE)


def apply(spec):
    DB = S.DB
    done = DB.setdefault('admin_grants', [])
    changed = False
    for gr in parse(spec):
        if gr['id'] in done:
            continue
        uid = DB['names'].get(gr['user'])
        if not uid or uid not in DB['users']:
            print('admin grant %s: no player %s yet' % (gr['id'], gr['user']), flush=True)
            continue
        u = S.user_fix(DB['users'][uid])
        before = {'balance': u.get('balance', 0), 'xp': u.get('xp', 0)}
        if gr['max']:
            max_out(u)
        if gr['emblems'] > 0:
            S.move('mint', S.U(uid), gr['emblems'], 'admin grant', gr['id'])
        done.append(gr['id'])
        S.audit('admin_grant', actor='owner', uid=uid, before=before,
                after={'balance': u.get('balance', 0), 'xp': u.get('xp', 0), 'max': gr['max']}, reason='grant ' + gr['id'])
        print('admin grant %s applied to %s: +%d Emblems%s' % (gr['id'], gr['user'], gr['emblems'], ', maxed' if gr['max'] else ''), flush=True)
        changed = True
    if changed:
        S.save()


def install(g):
    global S
    S = _NS(g)
    spec = os.environ.get('FIFTYFIVEXTWO_GRANTS', '').strip()
    if spec:
        with S.DB_LOCK:
            apply(spec)
