"""fiftyfiveXtwo graphics polish: town dressing, made offline so it costs the phone nothing extra.

  * town_trim   one merged mesh of grass tufts and pebbles along every place where the ground
                changes (grass to path, plaza, sand) plus flat stepping stones down each path, so
                zones blend instead of meeting in a hard line.
  * props       small lived-in clusters (barrels, crates, sacks, log piles, flower pots) beside the
                buildings, placed with the same footprint rules as everything else so nobody walks
                through them and no walk-up spot or road is blocked.

Called from models.py after districts.build(), before TOWN_SOLIDS is worked out.
"""
import math, random


def build(g):
    Mesh, M, P, TOWN = g.Mesh, g.M, g.P, g.TOWN
    hexrgb = g.hexrgb
    ground_h = g.town_height
    ground_c = g.ground_colour

    # ------------------------------------------------------------------ new small props
    sk = Mesh(smooth=True)       # grain sack: a soft lumpy bag tied at the top
    sk.ellipsoid(0, 0.3, 0, 0.3, 0.32, 0.26, 'parch', seg=7, rings=5, noise=0.08, seed=3, col2='cloth_w')
    sk.ellipsoid(0, 0.66, 0, 0.1, 0.08, 0.1, 'parch', seg=5, rings=3)
    sk.tube((0, 0.6, 0), (0, 0.64, 0), 0.11, 0.11, 'belt', sides=6)
    M['sack'] = sk
    fp = Mesh()                  # clay flower pot with a small bush of flowers
    fp.loft([(0, 0.18, 0.18, 'rust'), (0.3, 0.24, 0.24, 'rust'), (0.36, 0.27, 0.27, 'roof_d'), (0.4, 0.25, 0.25, 'dirt')], sides=8)
    fp.ellipsoid(0, 0.55, 0, 0.26, 0.22, 0.26, 'leaf', seg=6, rings=4, noise=0.2, seed=8, col2='leaf_d')
    rr = random.Random(5)
    for i in range(5):
        a = i * 1.26 + rr.uniform(-0.2, 0.2)
        fp.box(math.cos(a) * 0.17, 0.66 + rr.uniform(0, 0.08), math.sin(a) * 0.17, 0.08, 0.06, 0.08, ('banner', 'gold', 'parch')[i % 3])
    M['flowerpot'] = fp
    lp = Mesh()                  # split firewood stacked against a wall
    for row in range(3):
        n = 4 - row
        for i in range(n):
            x = (i - (n - 1) / 2.0) * 0.26
            lp.tube((x, 0.13 + row * 0.22, -0.4), (x, 0.13 + row * 0.22, 0.4), 0.12, 0.12, 'wood' if (i + row) % 2 else 'wood_l', sides=6)
            lp.cylinder(x, 0.13 + row * 0.22 - 0.12, 0.41, 0.1, 0.0, 'wood_l', 6)
    lp.box(-0.62, 0.4, 0, 0.06, 0.8, 0.06, 'wood_d'); lp.box(0.62, 0.4, 0, 0.06, 0.8, 0.06, 'wood_d')
    M['logpile'] = lp
    cs = Mesh()                  # a stack of crates, one lid ajar
    cs.box(0, 0.28, 0, 0.56, 0.56, 0.56, 'wood', top='wood_l')
    cs.box(0.62, 0.24, 0.05, 0.48, 0.48, 0.48, 'wood_d', top='wood')
    cs.box(0.05, 0.76, 0.02, 0.44, 0.4, 0.44, 'wood_l', top='wood', rot=0.3)
    for (x, y, s) in ((0, 0.28, 0.56), (0.62, 0.24, 0.48)):
        cs.box(x, y, s / 2 + 0.01, s + 0.02, 0.06, 0.02, 'wood_d')   # plank bands
    M['crate_stack'] = cs
    bk = Mesh()                  # wooden bucket
    bk.loft([(0, 0.16, 0.16, 'wood'), (0.06, 0.17, 0.17, 'iron_d'), (0.1, 0.17, 0.17, 'wood'), (0.3, 0.2, 0.2, 'iron_d'),
             (0.34, 0.2, 0.2, 'wood_d')], sides=8)
    bk.cylinder(0, 0.3, 0, 0.17, 0.0, 'water', 8)
    M['bucket'] = bk
    g.FOOTPRINTS.update({'sack': [('c', 0, 0, 0.32)], 'flowerpot': [('c', 0, 0, 0.3)], 'logpile': [('b', 0, 0, 0.7, 0.45)],
                         'crate_stack': [('b', 0.3, 0, 0.62, 0.34)], 'bucket': [('c', 0, 0, 0.22)]})

    # ------------------------------------------------------------------ where things may go
    shapes = g.solids(TOWN)
    spots = [s['p'] for k, s in g.SPOTS.items() if k.startswith('town')] + list(g.WANDER)

    def blocked(x, z, pad):
        for s in shapes:
            if len(s) == 3:
                if math.hypot(x - s[0], z - s[1]) < s[2] + pad:
                    return True
            else:
                c, sn = math.cos(s[4]), math.sin(s[4])
                dx, dz = x - s[0], z - s[1]
                lx, lz = dx * c - dz * sn, dx * sn + dz * c
                if abs(lx) < s[2] + pad and abs(lz) < s[3] + pad:
                    return True
        return False

    def on_path(x, z, pad):
        if math.hypot(x, z) < 8.3 + pad:                          # the plaza
            return True
        if abs(z) < 3.4 + pad and 8 < abs(x) < 34:                 # east and west roads
            return True
        for ang in g.PATH_ANGLES:                                  # dirt paths out to each building
            th = math.radians(ang)
            dx, dz = math.sin(th), -math.cos(th)
            along = x * dx + z * dz
            if 0 < along < 13.5 and abs(x * dz - z * dx) < 1.9 + pad:
                return True
        return False

    def near_spot(x, z, d):
        return any(math.hypot(x - p[0], z - p[2]) < d for p in spots)

    # ------------------------------------------------------------------ props beside buildings
    PROP_SETS = {
        'tavern': ['barrel', 'crate_stack', 'barrel', 'bucket'],
        'forge': ['logpile', 'crate_stack', 'bucket'],
        'gambit_hall': ['flowerpot', 'flowerpot', 'barrel'],
        'cottage': ['flowerpot', 'logpile', 'sack', 'bucket'],
        'mine_entrance': ['crate_stack', 'sack', 'sack'],
        'tailor_shop': ['flowerpot', 'crate_stack'],
        'heal_hall': ['flowerpot', 'bucket', 'flowerpot'],
        'notice_board': ['barrel'],
    }
    rnd = random.Random(55)
    added = []
    for it in list(TOWN):
        props = PROP_SETS.get(it['m'])
        if not props:
            continue
        foot = g.FOOTPRINTS.get(it['m'], [])
        box = next((f for f in foot if f[0] == 'b'), None)
        if box is None:
            continue
        hx, hz = box[3], box[4]
        ox, oz = box[1], box[2]
        rot = math.radians(it.get('r', 0))
        c, sn = math.cos(rot), math.sin(rot)
        # candidate spots hugging the walls: the corners first, then along the sides and back
        cands = []
        for sx in (-1, 1):
            for sz in (1, -1):
                cands.append((ox + sx * (hx + 0.45), oz + sz * (hz - 0.5)))
                cands.append((ox + sx * (hx - 0.6), oz + sz * (hz + 0.45)))
        for f in (-0.3, 0.3):
            cands.append((ox + f * hx * 2, oz - (hz + 0.45)))
            cands.append((ox + hx + 0.45, oz + f * hz * 2))
            cands.append((ox - hx - 0.45, oz + f * hz * 2))
        rnd.shuffle(cands)
        placed = 0
        for (lx, lz) in cands:
            if placed >= len(props):
                break
            wx = it['p'][0] + lx * c + lz * sn
            wz = it['p'][2] - lx * sn + lz * c
            name = props[placed]
            r = 0.45
            if blocked(wx, wz, r) or on_path(wx, wz, 0.3) or near_spot(wx, wz, 2.0):
                continue
            if any(math.hypot(wx - a[0], wz - a[1]) < 1.0 for a in added):
                continue
            face = -it.get('r', 0) + (90 if abs(lx) > hx else 0) + rnd.uniform(-20, 20)
            entry = {'m': name, 'p': [round(wx, 2), round(max(0.0, ground_h(wx, wz)) - 0.02, 2), round(wz, 2)],
                     'r': round(-face, 1)}
            TOWN.append(entry)
            shapes.extend(g.solids([entry]))
            added.append((wx, wz))
            placed += 1

    # ------------------------------------------------------------------ ground trim
    def kind(x, z):
        r, gg, b = ground_c(x, z)
        if gg > r + 3 and gg > b:
            return 'grass'
        if r > 180 and gg > 150:
            return 'sand'
        if abs(r - b) < 26:
            return 'stone'
        return 'dirt'

    tr = Mesh(smooth=False, wobble=True)
    trnd = random.Random(77)
    GRASS_T = [hexrgb('#5f8a2c'), hexrgb('#4a7424'), hexrgb('#6f9a34'), hexrgb('#7a8c38')]
    PEB = [hexrgb('#8f887a'), hexrgb('#726b5f'), hexrgb('#9a9386'), hexrgb('#6a6359')]

    def tuft(x, z, s):
        y = ground_h(x, z) - 0.02
        a0 = trnd.uniform(0, math.pi)
        col = trnd.choice(GRASS_T)
        col_tip = [min(255, v * 1.18) for v in col]
        for i in range(3):
            a = a0 + i * math.pi / 3
            dx, dz = math.cos(a) * 0.09 * s, math.sin(a) * 0.09 * s
            lean = trnd.uniform(-0.05, 0.05)
            tip = (x + lean, y + trnd.uniform(0.16, 0.26) * s, z + lean)
            tr.tri((x - dx, y, z - dz), (x + dx, y, z + dz), tip, 'grass', vc=[col, col, col_tip])

    def pebble(x, z, s, col=None):
        y = ground_h(x, z) - 0.01
        n = 5
        r = trnd.uniform(0.06, 0.11) * s
        top = (x, y + r * 0.7, z)
        col = col or trnd.choice(PEB)
        dark = [v * 0.8 for v in col]
        pts = []
        for i in range(n):
            a = i * math.tau / n + trnd.uniform(-0.3, 0.3)
            rr = r * trnd.uniform(0.8, 1.2)
            pts.append((x + math.cos(a) * rr, y, z + math.sin(a) * rr))
        for i in range(n):
            tr.tri(pts[(i + 1) % n], pts[i], top, 'cobble', vc=[dark, dark, col])

    def stepping_stone(x, z, s, rot):
        y = ground_h(x, z) + 0.025
        col = trnd.choice(PEB)
        rim = [v * 0.78 for v in col]
        n = 7
        pts = []
        for i in range(n):
            a = i * math.tau / n + rot
            rr = s * trnd.uniform(0.82, 1.1)
            pts.append((x + math.cos(a) * rr * 1.25, y, z + math.sin(a) * rr))
        lo = [(p[0], p[1] - 0.06, p[2]) for p in pts]
        cen = (x, y + 0.01, z)
        for i in range(n):
            j = (i + 1) % n
            tr.tri(pts[j], pts[i], cen, 'cobble', vc=[col, col, [min(255, v * 1.06) for v in col]])
            tr.tri(lo[i], pts[i], pts[j], 'cobble', vc=[rim, col, col])
            tr.tri(lo[i], pts[j], lo[j], 'cobble', vc=[rim, col, rim])

    step = 0.55
    nt = np_ = 0
    x = -62.0
    while x < 62.0:
        z = -30.0
        while z < 30.0:
            jx, jz = x + trnd.uniform(-0.25, 0.25), z + trnd.uniform(-0.25, 0.25)
            if g.walk_dist(jx, jz) > 4.0 or blocked(jx, jz, 0.15):
                z += step
                continue
            k = kind(jx, jz)
            ks = {kind(jx + 0.8, jz), kind(jx - 0.8, jz), kind(jx, jz + 0.8), kind(jx, jz - 0.8)}
            if len(ks | {k}) > 1:
                if k == 'grass' and trnd.random() < 0.75:
                    tuft(jx, jz, trnd.uniform(0.8, 1.3)); nt += 1
                    if trnd.random() < 0.4:
                        tuft(jx + trnd.uniform(-0.2, 0.2), jz + trnd.uniform(-0.2, 0.2), trnd.uniform(0.6, 1.0)); nt += 1
                elif k != 'grass' and trnd.random() < 0.45:
                    pebble(jx, jz, 1.0 if k != 'sand' else 0.8, hexrgb('#b49a70') if k == 'sand' else None); np_ += 1
            elif k == 'grass' and trnd.random() < 0.025 and not on_path(jx, jz, 0.0):
                tuft(jx, jz, trnd.uniform(0.7, 1.1)); nt += 1        # odd tufts out in the open field
            z += step
        x += step
    # flat stepping stones down the middle of each dirt path
    for ang in g.PATH_ANGLES:
        th = math.radians(ang)
        dx, dz = math.sin(th), -math.cos(th)
        d = 8.9
        while d < 12.6:
            px, pz = dx * d + trnd.uniform(-0.15, 0.15), dz * d + trnd.uniform(-0.15, 0.15)
            if not blocked(px, pz, 0.1):
                stepping_stone(px, pz, trnd.uniform(0.2, 0.26), trnd.uniform(0, 3))
            d += trnd.uniform(0.85, 1.05)
    # trim around the sharp-edged sand pits and garden beds
    for it in TOWN:
        if it['m'] not in ('duel_pit', 'flower_green'):
            continue
        hx, hz = (4.3, 3.8) if it['m'] == 'duel_pit' else (3.0, 2.0)
        rot = math.radians(it.get('r', 0))
        c, sn = math.cos(rot), math.sin(rot)
        per = 2 * (hx + hz)
        n = int(per / 0.35)
        for i in range(n):
            t = i / n * per
            if t < 2 * hx:
                lx, lz = -hx + t, -hz
            elif t < 2 * hx + 2 * hz:
                lx, lz = hx, -hz + (t - 2 * hx)
            elif t < 4 * hx + 2 * hz:
                lx, lz = hx - (t - 2 * hx - 2 * hz), hz
            else:
                lx, lz = -hx, hz - (t - 4 * hx - 2 * hz)
            out = 0.12 + trnd.uniform(0, 0.25)
            lx += math.copysign(out, lx) if abs(abs(lx) - hx) < 0.01 else 0
            lz += math.copysign(out, lz) if abs(abs(lz) - hz) < 0.01 else 0
            wx, wz = it['p'][0] + lx * c + lz * sn, it['p'][2] - lx * sn + lz * c
            if kind(wx, wz) == 'grass':
                if trnd.random() < 0.7:
                    tuft(wx, wz, trnd.uniform(0.8, 1.2)); nt += 1
            elif trnd.random() < 0.35:
                pebble(wx, wz, 0.9); np_ += 1
    M['town_trim'] = tr
    TOWN.insert(1, {'m': 'town_trim', 'p': [0, 0, 0], 'r': 0})
    print('dressing: %d props, %d tufts, %d pebbles, %d trim triangles' % (len(added), nt, np_, len(tr.tris)))
