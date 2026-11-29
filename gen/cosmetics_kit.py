"""fiftyfiveXtwo wardrobe cosmetics (preview set). Original items in the kit's faceted low-poly style.
Each item is one rigid model hung on an existing kit bone:
  head  -> 'head'      (cranium: top ~0.285, half width ~0.10, depth ~0.115, face toward -z)
  back  -> 'torso'     (shoulders y 0.37-0.47, back of the chest z ~ +0.13)
  neck  -> 'torso'
  body  -> 'torso'     (worn over the top)
  waist -> 'pelvis'
  hands -> 'forearm_l' / 'forearm_r'
  feet  -> 'shin_l' / 'shin_r'
  tool  -> replaces 'hero_pickaxe' (origin at the grip, handle +y, head across z)
'accent' is the dyeable colour. Returns {model: {slot, bone(s), hides_hair}}.
"""
import math, random
from hero_kit import sec, loft, BODY

ITEMS = {}


def build(Mesh, M):
    def add(name, mesh, slot, bones, hides_hair=False):
        M[name] = mesh
        ITEMS[name] = {'slot': slot, 'bones': bones, 'hides_hair': hides_hair}

    def ring(y, rx, rz, n=10, dz=0.0, ph=math.pi / 2, dx=0.0, yf=None):
        return sec(y, rx, rz, n=n, dz=dz, ph=ph, dx=dx, yf=yf)

    # ================================================================ HEAD
    # Quarry Hardhat: dented brass dome, a front brim, a ridge and a miner's lamp
    m = Mesh(smooth=True, wobble=False)
    loft(m, [(ring(0.165, 0.126, 0.136, dz=0.01), 'gold'), (ring(0.24, 0.122, 0.132, dz=0.01), 'gold'),
             (ring(0.30, 0.092, 0.1, dz=0.012), 'gold'), (ring(0.335, 0.035, 0.04, dz=0.012), 'gold')], cap_bot=False)
    inner, outer = ring(0.165, 0.126, 0.136, dz=0.01), ring(0.158, 0.16, 0.17, dz=0.0)
    outer = [(x, y, z - 0.035 if z < -0.05 else z) for (x, y, z) in outer]   # longer peak at the front
    for i in range(10):
        j = (i + 1) % 10
        m.quad(inner[i], inner[j], outer[j], outer[i], 'gold')
    m.tube((0, 0.3, -0.105), (0, 0.345, 0.0), 0.016, 0.016, 'iron_d', sides=4)
    m.tube((0, 0.345, 0.0), (0, 0.3, 0.12), 0.016, 0.016, 'iron_d', sides=4)
    m.box(0, 0.24, -0.138, 0.06, 0.055, 0.04, 'iron_d')
    m.ellipsoid(0, 0.24, -0.16, 0.024, 0.022, 0.01, 'lamp', seg=6, rings=3)
    add('cos_head_hardhat', m, 'head', ['head'], True)

    # Hornback Helm: riveted iron cap, nose guard, two curled bone horns
    m = Mesh(smooth=True, wobble=False)
    loft(m, [(ring(0.13, 0.122, 0.132, dz=0.01), 'iron_d'), (ring(0.17, 0.124, 0.134, dz=0.01), 'iron'),
             (ring(0.25, 0.116, 0.126, dz=0.012), 'iron'), (ring(0.31, 0.07, 0.08, dz=0.014), 'iron'),
             (ring(0.33, 0.02, 0.02, dz=0.014), 'iron')], cap_bot=False)
    for i in range(10):
        a = 2 * math.pi * i / 10 + math.pi / 2
        m.ellipsoid(0.127 * math.cos(a), 0.15, 0.01 + 0.137 * math.sin(a), 0.008, 0.008, 0.008, 'gold', seg=4, rings=2)
    m.quad((-0.018, 0.17, -0.128), (0.018, 0.17, -0.128), (0.01, 0.08, -0.15), (-0.01, 0.08, -0.15), 'iron_d')
    for sx in (-1, 1):
        pts = [(sx * 0.1, 0.23, 0.0), (sx * 0.16, 0.245, 0.0), (sx * 0.2, 0.28, -0.015), (sx * 0.21, 0.33, -0.04),
               (sx * 0.19, 0.365, -0.07), (sx * 0.16, 0.37, -0.09)]
        rads = [0.032, 0.027, 0.021, 0.015, 0.009, 0.003, 0.001]
        for k in range(len(pts) - 1):
            m.tube(pts[k], pts[k + 1], rads[k], rads[k + 1], 'parch' if k < 4 else 'thatch_d', sides=6)
    add('cos_head_hornback', m, 'head', ['head'], True)

    # Starcaller's Peak: wide drooping brim, tall bent cone, gold band and a star
    m = Mesh(smooth=True, wobble=False)
    n = 14
    rin = ring(0.19, 0.118, 0.128, n=n, dz=0.01)
    rout = [(x * 2.1, 0.19 - 0.035 * (0.5 + 0.5 * math.cos(math.atan2(z, x) * 2)), z * 2.0) for (x, y, z) in rin]
    for i in range(n):
        j = (i + 1) % n
        m.quad(rin[i], rin[j], rout[j], rout[i], 'accent')
    loft(m, [(ring(0.19, 0.118, 0.128, n=n, dz=0.01), 'gold'), (ring(0.23, 0.11, 0.12, n=n, dz=0.012), 'accent'),
             (ring(0.34, 0.08, 0.088, n=n, dz=0.03), 'accent'), (ring(0.45, 0.045, 0.05, n=n, dz=0.07), 'accent'),
             (ring(0.52, 0.02, 0.022, n=n, dz=0.13), 'accent'), (ring(0.53, 0.004, 0.004, n=n, dz=0.19), 'accent')], cap_bot=False)
    c = (0.0, 0.3, -0.104)
    for k in range(5):
        a0 = math.pi / 2 + 2 * math.pi * k / 5
        a1 = a0 + math.pi / 5
        tip = (0.035 * math.cos(a0), 0.3 + 0.035 * math.sin(a0), -0.106)
        inn = (0.014 * math.cos(a1), 0.3 + 0.014 * math.sin(a1), -0.106)
        inn2 = (0.014 * math.cos(a0 - math.pi / 5), 0.3 + 0.014 * math.sin(a0 - math.pi / 5), -0.106)
        m.tri(c, tip, inn, 'gold'); m.tri(c, inn2, tip, 'gold')
    add('cos_head_starcaller', m, 'head', ['head'], True)

    # Cavecap: a big red mushroom cap with glowing spots, pale gills underneath
    m = Mesh(smooth=True, wobble=False)
    m.ellipsoid(0, 0.2, 0.01, 0.215, 0.16, 0.215, 'banner', seg=12, rings=8, top_frac=0.5)
    gi, go = ring(0.2, 0.11, 0.12, n=12, dz=0.01), ring(0.2, 0.215, 0.215, n=12, dz=0.01, ph=0)
    for i in range(12):
        m.quad(gi[i], gi[(i + 1) % 12], go[(i + 1) % 12], go[i], 'parch')
    rnd = random.Random(7)
    for k in range(14):
        th = rnd.uniform(0, 2 * math.pi); ph = rnd.uniform(0.1, 1.1)
        x, y, z = 0.215 * math.sin(ph) * math.cos(th), 0.2 + 0.16 * math.cos(ph), 0.01 + 0.215 * math.sin(ph) * math.sin(th)
        r = rnd.uniform(0.022, 0.034)
        m.ellipsoid(x * 1.01, y * 1.0 + 0.004, z * 1.01, r, r * 0.5, r, 'mush', seg=6, rings=3)
    add('cos_head_cavecap', m, 'head', ['head'], True)

    # Duneleaf Circlet: a gold band with a fan of sand-reed leaves and an amber stone
    m = Mesh(smooth=True, wobble=False)
    loft(m, [(ring(0.19, 0.109, 0.12, n=12, dz=0.01), 'gold'), (ring(0.215, 0.11, 0.121, n=12, dz=0.01), 'gold')], cap_bot=False, cap_top=False)
    for k in range(14):
        a = 2 * math.pi * k / 14 + math.pi / 2
        if math.sin(a) > 0.7:
            continue   # leave the back of the head open
        cx, cz = 0.112 * math.cos(a), 0.01 + 0.123 * math.sin(a)
        ox, oz = math.cos(a), math.sin(a)
        tx, tz = -math.sin(a), math.cos(a)
        h = 0.11 if abs(math.cos(a)) > 0.5 else 0.08
        col = 'thatch' if k % 2 else 'leaf'
        base_l = (cx - tx * 0.018, 0.2, cz - tz * 0.018)
        base_r = (cx + tx * 0.018, 0.2, cz + tz * 0.018)
        mid = (cx + ox * 0.025 - tx * 0.004, 0.2 + h * 0.55, cz + oz * 0.025 - tz * 0.004)
        tip = (cx + ox * 0.06 + tx * 0.01, 0.2 + h, cz + oz * 0.06 + tz * 0.01)
        m.tri(base_l, base_r, mid, col); m.tri(mid, base_r, tip, col)
    m.ellipsoid(0, 0.205, -0.118, 0.018, 0.022, 0.01, 'amber', seg=6, rings=3)
    add('cos_head_duneleaf', m, 'head', ['head'], False)

    # Shardcrown: a flared gold band with seven glowing crystal spikes
    m = Mesh(smooth=True, wobble=False)
    loft(m, [(ring(0.18, 0.11, 0.121, n=14, dz=0.01), 'gold'), (ring(0.235, 0.122, 0.133, n=14, dz=0.01), 'gold')], cap_bot=False, cap_top=False)
    for k, (a_deg, hgt) in enumerate([(-90, 0.17), (-60, 0.12), (-120, 0.12), (-30, 0.09), (-150, 0.09), (0, 0.075), (180, 0.075),
                                      (30, 0.065), (150, 0.065), (90, 0.06), (60, 0.06), (120, 0.06)]):
        a = math.radians(a_deg)
        base = (0.12 * math.cos(a), 0.225, 0.01 + 0.13 * math.sin(a))
        tip = (0.15 * math.cos(a), 0.225 + hgt, 0.01 + 0.16 * math.sin(a))
        m.tube(base, tip, 0.022 if k == 0 else 0.016, 0.002, 'teal_l' if k % 2 == 0 else 'teal', sides=4)
    m.ellipsoid(0, 0.205, -0.128, 0.02, 0.024, 0.01, 'garnet', seg=6, rings=3)
    add('cos_head_shardcrown', m, 'head', ['head'], False)

    # Tinker's Feathercap: a slouched soft cap with a long swept feather
    m = Mesh(smooth=True, wobble=False)
    loft(m, [(ring(0.17, 0.118, 0.128, n=10, dz=0.01), 'accent'), (ring(0.235, 0.135, 0.14, n=10, dx=0.02, dz=0.01), 'accent'),
             (ring(0.29, 0.11, 0.12, n=10, dx=0.04, dz=0.0), 'accent'), (ring(0.31, 0.03, 0.04, n=10, dx=0.05), 'accent')], cap_bot=False)
    loft(m, [(ring(0.165, 0.121, 0.131, n=10, dz=0.01), 'belt'), (ring(0.19, 0.122, 0.132, n=10, dz=0.01), 'belt')], cap_bot=False, cap_top=False)
    spine = [(-0.12, 0.2, 0.02), (-0.16, 0.27, 0.07), (-0.19, 0.36, 0.13), (-0.2, 0.44, 0.2), (-0.19, 0.5, 0.27)]
    for k in range(len(spine) - 1):
        a, b = spine[k], spine[k + 1]
        w0, w1 = 0.01 + 0.012 * k, 0.01 + 0.012 * (k + 1) if k < 3 else 0.002
        col = 'snow' if k < 3 else 'banner'
        m.quad((a[0] - w0, a[1], a[2]), (a[0] + w0 * 0.3, a[1], a[2]), (b[0] + w1 * 0.3, b[1], b[2]), (b[0] - w1, b[1], b[2]), col)
    add('cos_head_feathercap', m, 'head', ['head'], True)

    # ================================================================ BACK (capes hang from the torso)
    def cape(name, length, flare, main='accent', lining='pants', trim=None, trim2=None, emblem=None, ragged=0.0,
             mantle=None, hem_glow=None, cols=8, rows=8, seed=3):
        m = Mesh(smooth=True, wobble=False)
        rnd = random.Random(seed)
        top_y, bot_y = 0.47, -length
        grid = []
        for r in range(rows + 1):
            t = r / rows
            y = top_y + (bot_y - top_y) * t
            half = 0.17 + (flare - 0.17) * t ** 0.8
            row = []
            for c in range(cols + 1):
                u = c / cols * 2 - 1
                x = u * half
                z = 0.14 + 0.16 * t ** 1.3 + 0.05 * (1 - u * u) * (0.3 + t) - 0.04 * (1 - t) ** 6
                if t == 0:
                    z = 0.06 + 0.06 * (1 - u * u)
                yy = y
                if r == rows and ragged:
                    yy += rnd.uniform(0, ragged) * (1 if c % 2 else 0.3)
                row.append((x, yy, z))
            grid.append(row)
        for r in range(rows):
            for c in range(cols):
                a, b, cc, d = grid[r][c], grid[r][c + 1], grid[r + 1][c + 1], grid[r + 1][c]
                col = main
                if trim and (c == 0 or c == cols - 1 or r == rows - 1):
                    col = trim
                if trim2 and r == rows - 2 and not (c == 0 or c == cols - 1):
                    col = trim2
                m.quad(a, b, cc, d, col)
        if hem_glow:
            for c in range(cols):
                a, b = grid[rows][c], grid[rows][c + 1]
                m.quad((a[0], a[1] + 0.03, a[2] + 0.004), (b[0], b[1] + 0.03, b[2] + 0.004), (b[0], b[1] + 0.012, b[2] + 0.004), (a[0], a[1] + 0.012, a[2] + 0.004), hem_glow)
        if emblem:
            ey = top_y + (bot_y - top_y) * 0.32
            t = 0.32
            ez = 0.14 + 0.16 * t ** 1.3 + 0.05 * (0.3 + t) + 0.012
            col, glow = emblem
            m.quad((0, ey + 0.1, ez), (0.07, ey, ez), (0, ey - 0.1, ez), (-0.07, ey, ez), col)
            m.quad((0, ey + 0.055, ez + 0.003), (0.038, ey, ez + 0.003), (0, ey - 0.055, ez + 0.003), (-0.038, ey, ez + 0.003), glow)
        if mantle:
            loft(m, [(ring(0.36, 0.25, 0.17, n=12, dz=0.0), mantle), (ring(0.43, 0.235, 0.16, n=12), mantle),
                     (ring(0.49, 0.15, 0.115, n=12), mantle), (ring(0.53, 0.09, 0.085, n=12), mantle)], cap_bot=False, cap_top=False)
        # clasp at the collar
        for sx in (-1, 1):
            m.ellipsoid(sx * 0.1, 0.45, -0.07, 0.02, 0.02, 0.012, 'gold', seg=6, rings=3)
        return m

    add('cos_back_shroud', cape('shroud', 0.82, 0.36, main='thatch_d', ragged=0.14, cols=10, rows=7, trim2='dirt'), 'back', ['torso'])
    add('cos_back_commit1', cape('c1', 0.42, 0.25), 'back', ['torso'])
    add('cos_back_commit4', cape('c4', 0.66, 0.3, trim='gold', emblem=('gold', 'accent')), 'back', ['torso'])
    add('cos_back_commit7', cape('c7', 0.86, 0.38, trim='gold', trim2='gold', emblem=('gold', 'teal_l'), mantle='accent',
                                 hem_glow='teal_l', cols=10, rows=9), 'back', ['torso'])

    # ================================================================ NECK
    def chain(m, bottom_y, bottom_z, col='gold'):
        for sx in (-1, 1):
            pts = [(sx * 0.06, 0.5, -0.04), (sx * 0.075, 0.45, -0.1), (sx * 0.045, 0.39, -0.135), (0, bottom_y, bottom_z)]
            for k in range(3):
                m.tube(pts[k], pts[k + 1], 0.006, 0.006, col, sides=4)
    m = Mesh(smooth=True, wobble=False)
    chain(m, 0.34, -0.15)
    m.ellipsoid(0, 0.31, -0.152, 0.03, 0.04, 0.012, 'gold', seg=8, rings=4)
    m.ellipsoid(0, 0.31, -0.162, 0.022, 0.032, 0.01, 'fire', seg=6, rings=3)
    add('cos_neck_emberstone', m, 'neck', ['torso'])
    m = Mesh(smooth=True, wobble=False)
    chain(m, 0.35, -0.15)
    c = (0, 0.3, -0.162)
    for k in range(12):
        a0, a1 = 2 * math.pi * k / 12, 2 * math.pi * (k + 1) / 12
        m.tri(c, (0.038 * math.cos(a0), 0.3 + 0.038 * math.sin(a0), -0.158), (0.038 * math.cos(a1), 0.3 + 0.038 * math.sin(a1), -0.158), 'gold')
        am = (a0 + a1) / 2
        r0, r1 = 0.036, 0.062 if k % 2 == 0 else 0.05
        m.tri((r0 * math.cos(a0 + 0.12), 0.3 + r0 * math.sin(a0 + 0.12), -0.156), (r1 * math.cos(am), 0.3 + r1 * math.sin(am), -0.154),
              (r0 * math.cos(a1 - 0.12), 0.3 + r0 * math.sin(a1 - 0.12), -0.156), 'gold')
    m.ellipsoid(0, 0.3, -0.168, 0.018, 0.018, 0.008, 'amber', seg=6, rings=3)
    add('cos_neck_sunburst', m, 'neck', ['torso'])

    # ================================================================ BODY (worn over the top, one per body shape)
    for b, B in BODY.items():
        g = 1.075
        def tor(y, w, d, front=1.0, n=12):
            return sec(y, w * g, d * g, n=n, front=front)
        bust = B['bust']
        R = [(-0.02, B['hipw'] * 0.98, 0.125), (0.0, B['waist'], 0.11), (0.12, B['waist'] + 0.02, 0.118), (0.27, B['chest'], 0.132, 1.08 * bust),
             (0.37, B['shoulder'], 0.128, 1.05 * (1 + (bust - 1) * 0.4)), (0.44, B['top'] * 1.02, 0.11)]
        # Scaleweave Vest: overlapping iron scales in staggered rows, leather edging
        m = Mesh(smooth=False, wobble=False)
        rings = [tor(r[0], r[1], r[2], r[3] if len(r) > 3 else 1.0, n=16) for r in R]
        for k in range(len(rings) - 1):
            lo, hi = rings[k], rings[k + 1]
            for i in range(16):
                j = (i + 1) % 16
                m.quad(lo[j], lo[i], hi[i], hi[j], 'boots' if k == len(rings) - 2 else 'iron_d')
            if k == len(rings) - 2:
                continue
            off = 0.5 if k % 2 else 0.0
            for i in range(16):   # one rounded scale per column, hanging from the row above
                f0, f1 = (i + off) / 16, (i + 1 + off) / 16
                def at(ring, f, out=1.0):
                    a = 2 * math.pi * f
                    t = (f * 16) % 1.0
                    i0 = int(f * 16) % 16
                    p0, p1 = ring[i0], ring[(i0 + 1) % 16]
                    return tuple((p0[q] + (p1[q] - p0[q]) * t) * (out if q != 1 else 1.0) for q in range(3))
                tl, tr = at(hi, f0, 1.02), at(hi, f1, 1.02)
                ml, mr = at(lo, f0 + 0.01, 1.05), at(lo, f1 - 0.01, 1.05)
                bot = at(lo, (f0 + f1) / 2, 1.06)
                bot = (bot[0], bot[1] - 0.03, bot[2])
                col = 'iron' if (i + k) % 3 else 'stone_l'
                m.quad(tl, tr, mr, ml, col)
                m.tri(ml, mr, bot, col)
        for sx in (-1, 1):   # shoulder straps
            m.quad((sx * 0.07, 0.44, -0.11), (sx * 0.12, 0.44, -0.1), (sx * 0.12, 0.47, 0.1), (sx * 0.07, 0.47, 0.1), 'boots')
        add('cos_body_scaleweave_%s' % b, m, 'body', ['torso'])

        # Ironbound Brigandine: dyed cloth coat studded with rivets, an iron chest plate and a flared hem
        m = Mesh(smooth=True, wobble=False)
        R2 = [(-0.2, B['hipw'] * 1.18, 0.15)] + R
        rings = [tor(r[0], r[1], r[2], r[3] if len(r) > 3 else 1.0, n=12) for r in R2]
        loft(m, [(rr, 'accent') for rr in rings], cap_bot=False, cap_top=False)
        for k in (1, 3, 4):
            for i in range(12):
                p = rings[k][i]
                if p[2] < 0.05:
                    m.ellipsoid(p[0] * 1.02, p[1] + 0.03, p[2] * 1.02 - 0.004, 0.008, 0.008, 0.006, 'gold', seg=4, rings=2)
        fz = -0.132 * 1.08 * bust * g * math.cos(math.pi / 8) - 0.012
        m.quad((-0.09, 0.36, fz + 0.012), (0.09, 0.36, fz + 0.012), (0.075, 0.2, fz), (-0.075, 0.2, fz), 'iron')
        m.quad((-0.075, 0.2, fz), (0.075, 0.2, fz), (0.0, 0.14, fz + 0.01), (0.0, 0.14, fz + 0.01), 'iron_d')
        add('cos_body_brigandine_%s' % b, m, 'body', ['torso'])

    # ================================================================ WAIST: Prospector's Belt
    m = Mesh(smooth=True, wobble=False)
    hw = 0.215
    loft(m, [(sec(0.06, hw, 0.135, n=12), 'belt'), (sec(0.11, hw - 0.01, 0.13, n=12), 'belt')], cap_bot=False, cap_top=False)
    m.box(0, 0.085, -0.135, 0.06, 0.055, 0.02, 'gold')
    m.box(0, 0.085, -0.142, 0.03, 0.03, 0.01, 'belt')
    for sx, zz in ((-1, -0.05), (1, -0.04)):
        m.box(sx * 0.2, 0.03, zz, 0.05, 0.08, 0.07, 'boots')
        m.box(sx * 0.2, 0.07, zz, 0.056, 0.02, 0.076, 'belt')
    # a small lantern on the left hip and a hammer through a loop on the right
    m.tube((-0.21, 0.07, 0.06), (-0.22, -0.02, 0.06), 0.004, 0.004, 'iron_d', sides=4)
    m.box(-0.22, -0.07, 0.06, 0.05, 0.08, 0.05, 'iron_d')
    m.box(-0.22, -0.07, 0.06, 0.035, 0.06, 0.055, 'lamp')
    m.tube((0.2, 0.12, 0.08), (0.21, -0.2, 0.08), 0.012, 0.012, 'wood', sides=5)
    m.box(0.205, 0.13, 0.08, 0.03, 0.035, 0.1, 'iron')
    add('cos_waist_prospector', m, 'waist', ['pelvis'])

    # ================================================================ HANDS: Ember Bracers (forearm, length ~0.25 down)
    for s in ('l', 'r'):
        m = Mesh(smooth=True, wobble=False)
        loft(m, [(sec(-0.22, 0.058, 0.058, n=8), 'iron_d'), (sec(-0.17, 0.066, 0.066, n=8), 'iron_d'), (sec(-0.165, 0.067, 0.067, n=8), 'fire'),
                 (sec(-0.155, 0.067, 0.067, n=8), 'iron_d'), (sec(-0.07, 0.07, 0.07, n=8), 'iron'), (sec(-0.06, 0.074, 0.074, n=8), 'gold')],
             cap_bot=False, cap_top=False)
        m.box(0, -0.12, -0.072, 0.03, 0.06, 0.012, 'fire')
        add('cos_hands_ember_%s' % s, m, 'hands', ['forearm_' + s])

    # ================================================================ FEET: fur cuffs on the boots (shin, length ~0.4 down)
    for s in ('l', 'r'):
        m = Mesh(smooth=True, wobble=False)
        m.ellipsoid(0, -0.27, 0, 0.082, 0.045, 0.085, 'snow', seg=9, rings=5, noise=0.18, seed=5)
        m.ellipsoid(0, -0.3, 0, 0.078, 0.03, 0.082, 'parch', seg=9, rings=4, noise=0.15, seed=9)
        add('cos_feet_fur_%s' % s, m, 'feet', ['shin_' + s])

    # ================================================================ TOOL LOOKS (replace the pickaxe model)
    def pick(head, edge, band, handle, gem=None, crystal=False):
        p = Mesh(smooth=False, wobble=False)
        p.tube((0, -0.12, 0), (0, 0.8, 0), 0.028, 0.032, handle, sides=6)
        for y in (0.0, 0.25, 0.5):
            p.tube((0, y, 0), (0, y + 0.03, 0), 0.036, 0.036, band, sides=6)
        if crystal:
            for sz in (-1, 1):
                p.tube((0, 0.77, 0), (0, 0.8, sz * 0.16), 0.055, 0.04, head, sides=4)
                p.tube((0, 0.8, sz * 0.16), (0, 0.68, sz * 0.4), 0.04, 0.004, edge, sides=4)
                p.tube((0, 0.82, sz * 0.08), (0.02, 0.95, sz * 0.14), 0.02, 0.002, edge, sides=4)
        else:
            for sz in (-1, 1):
                p.tube((0, 0.76, 0), (0, 0.79, sz * 0.18), 0.05, 0.038, head, sides=5)
                p.tube((0, 0.79, sz * 0.18), (0, 0.7, sz * 0.36), 0.038, 0.008, edge, sides=5)
        p.box(0, 0.77, 0, 0.1, 0.12, 0.11, band)
        if gem:
            p.ellipsoid(0.052, 0.77, 0, 0.012, 0.025, 0.025, gem, seg=6, rings=3)
            p.ellipsoid(-0.052, 0.77, 0, 0.012, 0.025, 0.025, gem, seg=6, rings=3)
        return p
    add('cos_tool_gilded', pick('gold', 'gold', 'iron_d', 'wood_d', gem='garnet'), 'tool', ['pickaxe'])
    add('cos_tool_crystal', pick('teal', 'teal_l', 'iron', 'iron_d', gem='teal_l', crystal=True), 'tool', ['pickaxe'])
    return ITEMS
