"""1.7 phase 3: branching mine expeditions (master prompt B11).

B11 Branches  Below every cleared floor the cave forks. The Seam is the steady way: the same kind
              of vein, and the draught there feeds your lamp (+15 oil). The Rift is the hard way:
              a tougher vein of the next ore up, with the gem chance of that tier, and no oil.
              Each floor is a node in a graph keyed by the trip seed and the path taken, so the
              same choices always lead to the same veins and the server never trusts the client
              about where you are.

    exp_view(e)['routes'] = [{id, name, line}, ...] once the floor is cleared; ['route'], ['path']
    POST /expedition/descend {route: 'seam' | 'rift'}   (no route = seam, as before)
"""
S = None

MASK = (1 << 40) - 1
RIFT_BIT = 1 << 40
SEAM_OIL = 15
ROUTES = {
    'seam': {'name': 'THE SEAM', 'line': 'Steady going. The draught feeds your lamp: +%d oil.' % SEAM_OIL},
    'rift': {'name': 'THE RIFT', 'line': 'A tougher vein of the next ore up, with better gems. No oil.'},
}


def node_seed(base, path):
    """The seed of the floor reached by `path` (a list of route ids) from a trip seed."""
    if not path:
        return base
    s = S._seed('exp-node', base, '/'.join(path)) & MASK
    return s | RIFT_BIT if path[-1] == 'rift' else s


def install(g):
    global S
    import sys
    S = sys.modules[g['__name__']]
    base_floor = g['exp_floor']
    base_view = g['exp_view']

    def exp_floor(seed, floor):
        f = base_floor(seed & MASK, floor)
        if seed & RIFT_BIT:
            tier = min(4, f['tier'] + 1)
            f.update({'tier': tier, 'ore': S.TIERS[tier - 1]['ore'], 'hp': int(round(f['hp'] * 1.3)),
                      'speed': round(f['speed'] + 0.08, 4), 'zone_width': round(f['zone_width'] * 0.85, 4)})
        f['route'] = 'rift' if seed & RIFT_BIT else 'seam'
        return f

    def exp_view(e):
        out = base_view(e)
        if out is not None:
            out['path'] = list(e.get('path', []))
            out['route'] = out['path'][-1] if out['path'] else ''
            if e.get('cleared'):
                out['routes'] = [dict(ROUTES[k], id=k) for k in ('seam', 'rift')]
        return out

    g['exp_floor'] = exp_floor
    g['exp_view'] = exp_view
    P = g['POST_AUTH']
    inner = P['/expedition/descend']

    def h_descend(u, b):
        route = str(b.get('route') or 'seam')
        if route not in ROUTES:
            raise S.ApiError('bad_route', 'There are only two ways down: the Seam or the Rift.')
        e = u.get('expedition')
        undo = None
        if e and e.get('cleared'):
            e.setdefault('base', e['seed'] & MASK)
            undo = (e['seed'], list(e.get('path', [])))
            # the seed changes before the floor is built, so the new vein is the chosen one
            e['path'] = undo[1] + [route]
            e['seed'] = node_seed(e['base'], e['path'])
        try:
            out = inner(u, b)
        except Exception:
            if undo:
                e['seed'], e['path'] = undo
            raise
        e = u.get('expedition')
        if isinstance(out, dict) and out.get('ok') and e:
            e['hp'] = exp_floor(e['seed'], e['floor'])['hp']
            if route == 'seam':
                e['oil'] = min(S.EXP_OIL, e['oil'] + SEAM_OIL)
            S.save()
            out['expedition'] = exp_view(e)
            out['route'] = route
        elif undo and e:
            e['seed'], e['path'] = undo
        return out
    h_descend.__name__ = 'handler'
    P['/expedition/descend'] = h_descend
