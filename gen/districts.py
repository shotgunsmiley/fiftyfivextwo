"""fiftyfiveXtwo v1.1: the bigger town.
  - SAND DUEL (west): a desert duel ground with three walled sand pits, a healing hall,
    an altar, a scoreboard, banners and palms. Replaces the old round arena.
  - ULTIMATE EXCHANGE (east): an open stone pavilion with trading booths around a crystal,
    and a planting green in front of it where people play Hot/Cold and Flower Poker.
  - the old town ring stays in the middle; roads run west and east to the two districts.
Everything here is original geometry built from boxes, prisms and lofts, in the same
chunky low-poly style as the rest of the game.
Called from models.py:  districts.build(sys.modules['__main__'] or models module)
"""
import math, random

DUEL_C = (-42.0, 0.0)          # world centre of Sand Duel
EXCH_C = (42.0, 0.0)           # world centre of the Ultimate Exchange
TAILOR_DX, TAILOR_DZ = 11.0, -12.6   # 1.3 the Tailor, from the Exchange centre (faces +z)

# Walkable town ground: circles ('c', x, z, r) and boxes ('b', x0, z0, x1, z1). world.gd uses
# the same list for its walk grid, so the hero can only path where the ground is flat.
TOWN_WALK = [
    ['c', 0.0, 0.0, 15.5],
    ['b', -30.0, -3.2, -12.0, 3.2],      # west road
    ['b', 12.0, -3.2, 30.0, 3.2],        # east road
    ['b', -58.0, -15.0, -26.0, 15.0],    # Sand Duel grounds
    ['b', 26.0, -15.0, 58.0, 17.0],      # Ultimate Exchange grounds
]


def walk_dist(x, z):
    """0 inside the walkable area, else metres to its edge."""
    best = 1e9
    for s in TOWN_WALK:
        if s[0] == 'c':
            d = math.hypot(x - s[1], z - s[2]) - s[3]
        else:
            dx = max(s[1] - x, 0.0, x - s[3])
            dz = max(s[2] - z, 0.0, z - s[4])
            d = math.hypot(dx, dz)
        best = min(best, d)
    return max(0.0, best)


def build(g):
    Mesh, M, P = g.Mesh, g.M, g.P
    smoothstep, mix, hexrgb, shade_noise = g.smoothstep, g.mix, g.hexrgb, g.shade_noise

    # ------------------------------------------------------------------ palette additions
    def add_col(name, hexc, glow=False, mat=0):
        if name in P:
            return
        g.PALETTE.append((hexc, glow))
        P[name] = len(g.PALETTE) - 1
        g.MAT_OF[name] = mat
    # material ids: 3 stone, 4 cobble, 1 cloth, 2 wood, 5 foliage, 6 dirt, 14 sand, 15 brick
    add_col('sand', '#d6bf8e', mat=14)
    add_col('sand_d', '#bca37a', mat=14)
    add_col('sstone', '#cdb084', mat=15)       # sandstone blocks
    add_col('sstone_d', '#a08562', mat=15)
    add_col('sstone_l', '#e2cfa6', mat=3)
    add_col('cloth_w', '#e6dcc4', mat=1)
    add_col('cloth_r', '#a8302a', mat=1)
    add_col('cloth_b', '#2d4f8e', mat=1)
    add_col('marble', '#cfcabf', mat=4)
    add_col('marble_d', '#9d978b', mat=4)
    add_col('palm', '#5b8a2a', mat=5)
    add_col('palm_d', '#3f6a1e', mat=5)
    add_col('cactus', '#4f7a3a', mat=5)
    add_col('soil', '#5a3f26', mat=6)
    add_col('stem', '#3f7a2a', mat=5)
    add_col('fl_red', '#d23a2e')
    add_col('fl_orange', '#ee8a24')
    add_col('fl_yellow', '#f0d23a')
    add_col('fl_blue', '#3a6ee0')
    add_col('fl_purple', '#8a46c8')
    add_col('fl_pastel', '#f0a6c8')
    add_col('fl_white', '#f6f4ee')
    add_col('fl_black', '#1c1a1c')
    add_col('fl_rainbow', '#e0507a')
    add_col('board_d', '#2a2622', mat=2)
    add_col('teal_cloth', '#2a8a80', mat=1)
    add_col('gold_cloth', '#c9a03a', mat=1)

    # ------------------------------------------------------------------ helpers
    def wall_run(m, x0, z0, x1, z1, h, t, col, top, cren=True):
        """A straight sandstone wall from (x0,z0) to (x1,z1) with a cap and crenellations."""
        L = math.hypot(x1 - x0, z1 - z0)
        rot = -math.atan2(z1 - z0, x1 - x0)
        cx, cz = (x0 + x1) / 2, (z0 + z1) / 2
        m.box(cx, h / 2, cz, L, h, t, col, top=top, rot=rot)
        m.box(cx, h + 0.06, cz, L + 0.1, 0.12, t + 0.14, top, rot=rot)
        if cren:
            n = max(1, int(L / 0.9))
            for i in range(n):
                f = (i + 0.5) / n
                if i % 2 == 0:
                    m.box(x0 + (x1 - x0) * f, h + 0.3, z0 + (z1 - z0) * f, L / n * 0.9, 0.36, t, col, top=top, rot=rot)

    def pillar(m, x, z, w, h, col, top, dome='sstone_l'):
        m.box(x, h / 2, z, w, h, w, col, top=top)
        m.box(x, h + 0.08, z, w + 0.18, 0.16, w + 0.18, top)
        m.box(x, 0.12, z, w + 0.16, 0.24, w + 0.16, 'sstone_d')
        m.ellipsoid(x, h + 0.16, z, w * 0.5, w * 0.55, w * 0.5, dome, seg=8, rings=6, top_frac=0.5)

    def banner(m, x, z, h, col, face_rot=0.0):
        m.tube((x, 0, z), (x, h, z), 0.06, 0.05, 'wood_d', sides=5)
        m.cone(x, h, z, 0.1, 0.22, 'gold', 5)
        c, s = math.cos(face_rot), math.sin(face_rot)
        def p(dx, y):
            return (x + dx * c, y, z - dx * s)
        m.quad(p(0.05, h - 0.15), p(0.95, h - 0.15), p(0.95, h - 1.5), p(0.05, h - 1.5), col)
        m.tri(p(0.05, h - 1.5), p(0.95, h - 1.5), p(0.5, h - 1.85), col)
        m.quad(p(0.05, h - 0.15), p(0.05, h - 1.5), p(0.95, h - 1.5), p(0.95, h - 0.15), col)   # back side
        m.box(x + 0.5 * c, h - 0.14, z - 0.5 * s, 1.05, 0.08, 0.08, 'wood_d', rot=face_rot)

    # ================================================================== SAND DUEL
    pit = Mesh()                 # one walled duel pit, inner 7 x 6, opening none (spectators look over)
    iw, idp, t, h = 7.0, 6.0, 0.5, 1.25
    x0, x1, z0, z1 = -iw / 2 - t / 2, iw / 2 + t / 2, -idp / 2 - t / 2, idp / 2 + t / 2
    wall_run(pit, x0, z0, x1, z0, h, t, 'sstone', 'sstone_l')
    wall_run(pit, x0, z1, x1, z1, h, t, 'sstone', 'sstone_l')
    wall_run(pit, x0, z0, x0, z1, h, t, 'sstone', 'sstone_l')
    wall_run(pit, x1, z0, x1, z1, h, t, 'sstone', 'sstone_l')
    for (px, pz) in ((x0, z0), (x1, z0), (x0, z1), (x1, z1)):
        pillar(pit, px, pz, 0.85, 2.3, 'sstone_d', 'sstone_l')
    pit.flat(-iw / 2, -idp / 2, iw / 2, idp / 2, 0.02, 'sand')
    rr = random.Random(5)
    for i in range(14):          # scuffs and sword scratches in the sand
        x, z = rr.uniform(-3, 3), rr.uniform(-2.5, 2.5)
        pit.box(x, 0.03, z, rr.uniform(0.3, 0.9), 0.01, 0.08, 'sand_d', rot=rr.uniform(0, 3.14))
    for x in (-2.0, 2.0):        # little weapon racks against the north wall, inside
        pit.box(x, 0.45, z0 + 0.45, 0.9, 0.9, 0.12, 'wood_d')
        pit.box(x - 0.25, 0.75, z0 + 0.55, 0.05, 0.8, 0.05, 'steel')
        pit.box(x + 0.25, 0.75, z0 + 0.55, 0.05, 0.8, 0.05, 'steel')
    M['duel_pit'] = pit

    hall = Mesh()                # HEALING HALL: sandstone, flat roof with parapet and a dome, awning
    W, D, H = 10.0, 5.6, 3.4
    hall.box(0, H / 2, 0, W, H, D, 'sstone', top='sstone_l')
    hall.box(0, 0.15, 0, W + 0.3, 0.3, D + 0.3, 'sstone_d')
    for x in (-W / 2, W / 2):
        for z in (-D / 2, D / 2):
            hall.box(x, H / 2 + 0.2, z, 0.55, H + 0.4, 0.55, 'sstone_d', top='sstone_l')
    wall_run(hall, -W / 2, -D / 2, W / 2, -D / 2, 0.01, 0.3, 'sstone', 'sstone_l')
    hall.box(0, H + 0.25, D / 2, W, 0.5, 0.3, 'sstone', top='sstone_l')
    hall.box(0, H + 0.25, -D / 2, W, 0.5, 0.3, 'sstone', top='sstone_l')
    hall.box(W / 2, H + 0.25, 0, 0.3, 0.5, D, 'sstone', top='sstone_l')
    hall.box(-W / 2, H + 0.25, 0, 0.3, 0.5, D, 'sstone', top='sstone_l')
    hall.cylinder(0, H, 0, 1.7, 0.5, 'sstone_d', 10, 'sstone')
    hall.ellipsoid(0, H + 0.5, 0, 1.6, 1.5, 1.6, 'cloth_w', seg=10, rings=8, top_frac=0.5)
    hall.cone(0, H + 1.95, 0, 0.12, 0.6, 'gold', 6)
    # arched doorway on the south (+z) face
    hall.box(0, 1.15, D / 2 + 0.02, 1.6, 2.3, 0.08, 'door')
    hall.ellipsoid(0, 2.3, D / 2 + 0.03, 0.8, 0.5, 0.05, 'door', seg=8, rings=6, top_frac=0.5)
    hall.box(0, 2.95, D / 2 + 0.1, 2.4, 0.3, 0.25, 'sstone_l')
    for x in (-3.4, -1.8, 1.8, 3.4):           # arched windows
        hall.box(x, 1.8, D / 2 + 0.02, 0.6, 1.0, 0.06, 'door')
        hall.ellipsoid(x, 2.3, D / 2 + 0.03, 0.3, 0.25, 0.04, 'door', seg=6, rings=4, top_frac=0.5)
        hall.box(x, 1.25, D / 2 + 0.1, 0.8, 0.1, 0.2, 'sstone_l')
    # striped awning over the door
    for i in range(8):
        xa = -2.0 + i * 0.5
        hall.quad((xa, 2.75, D / 2 + 0.15), (xa + 0.5, 2.75, D / 2 + 0.15), (xa + 0.5, 2.25, D / 2 + 1.55), (xa, 2.25, D / 2 + 1.55),
                  'cloth_r' if i % 2 == 0 else 'cloth_w')
    for x in (-2.0, 2.0):
        hall.box(x, 1.12, D / 2 + 1.5, 0.08, 2.25, 0.08, 'wood_d')
    # healer's sign: a green leaf on a white board
    hall.box(0, 3.35, D / 2 + 0.2, 1.1, 0.7, 0.08, 'cloth_w')
    hall.ellipsoid(0, 3.35, D / 2 + 0.26, 0.28, 0.16, 0.03, 'palm', seg=6, rings=4)
    hall.box(0.15, 3.25, D / 2 + 0.27, 0.22, 0.03, 0.02, 'wood_d', rot=0.6)
    M['heal_hall'] = hall

    alt = Mesh()                 # ALTAR: stepped sandstone, a slab and two flames
    alt.box(0, 0.12, 0, 2.6, 0.24, 1.8, 'sstone_d', top='sstone')
    alt.box(0, 0.36, 0, 2.1, 0.24, 1.3, 'sstone', top='sstone_l')
    alt.box(0, 0.75, 0, 1.6, 0.55, 0.7, 'sstone_l', top='marble')
    alt.box(0, 1.06, 0, 1.75, 0.08, 0.82, 'cloth_b')
    for x in (-0.6, 0.6):
        alt.cylinder(x, 1.1, 0, 0.07, 0.3, 'parch', 6)
        alt.cone(x, 1.4, 0, 0.06, 0.16, 'fire', 5)
    alt.crystal(0, 1.1, 0, 0.12, 0.45, 'teal', 'teal_l')
    M['altar'] = alt

    sb = Mesh()                  # SCOREBOARD: big dark board on two posts, gold trim, ruled lines
    for x in (-1.9, 1.9):
        sb.box(x, 1.6, 0, 0.22, 3.2, 0.22, 'wood_d')
        sb.cone(x, 3.2, 0, 0.18, 0.3, 'gold', 4)
    sb.box(0, 2.0, 0, 3.6, 2.0, 0.14, 'board_d')
    sb.box(0, 3.04, 0, 3.8, 0.12, 0.2, 'gold')
    sb.box(0, 0.96, 0, 3.8, 0.12, 0.2, 'gold')
    for i in range(6):
        sb.box(0, 2.7 - i * 0.28, 0.08, 3.1, 0.03, 0.02, 'parch')
    sb.box(0, 0.25, 0, 3.0, 0.5, 0.4, 'sstone_d')
    M['scoreboard'] = sb

    palm = Mesh(smooth=True)     # PALM: curved ringed trunk, drooping fronds
    pts = [(0.0, 0.0, 0.0)]
    for i in range(1, 8):
        f = i / 7.0
        pts.append((0.5 * f * f, 4.2 * f, 0.0))
    for i in range(7):
        a, b = pts[i], pts[i + 1]
        palm.tube(a, b, 0.24 - i * 0.018, 0.22 - i * 0.018, 'wood' if i % 2 else 'wood_l', sides=6)
    top = pts[-1]
    for k in range(7):
        ang = 2 * math.pi * k / 7
        dx, dz = math.cos(ang), math.sin(ang)
        mid = (top[0] + dx * 1.1, top[1] + 0.35, top[2] + dz * 1.1)
        tip = (top[0] + dx * 2.2, top[1] - 0.6, top[2] + dz * 2.2)
        sx, sz = -dz * 0.38, dx * 0.38
        col = 'palm' if k % 2 else 'palm_d'
        palm.tri(top, (mid[0] + sx, mid[1], mid[2] + sz), mid, col)
        palm.tri(top, mid, (mid[0] - sx, mid[1], mid[2] - sz), col)
        palm.tri((mid[0] + sx, mid[1], mid[2] + sz), tip, mid, col)
        palm.tri(mid, tip, (mid[0] - sx, mid[1], mid[2] - sz), col)
    palm.ellipsoid(top[0], top[1] - 0.1, top[2], 0.3, 0.25, 0.3, 'wood_d', seg=6, rings=4)
    M['palm'] = palm

    cac = Mesh(smooth=True)      # CACTUS
    cac.loft([(0, 0.26, 0.26, 'cactus'), (1.6, 0.24, 0.24, 'cactus'), (1.9, 0.12, 0.12, 'cactus')], sides=7)
    cac.loft([(0.7, 0.14, 0.14, 'cactus'), (1.3, 0.13, 0.13, 'cactus'), (1.5, 0.06, 0.06, 'cactus')], sides=6, cx=0.5)
    cac.tube((0.2, 0.75, 0), (0.5, 0.75, 0), 0.12, 0.12, 'cactus', sides=6)
    cac.loft([(0.9, 0.12, 0.12, 'cactus'), (1.35, 0.11, 0.11, 'cactus'), (1.5, 0.05, 0.05, 'cactus')], sides=6, cx=-0.45)
    cac.tube((-0.2, 0.95, 0), (-0.45, 0.95, 0), 0.1, 0.1, 'cactus', sides=6)
    M['cactus'] = cac

    for i, col in enumerate(('cloth_r', 'cloth_b')):
        bm = Mesh()
        banner(bm, 0, 0, 3.6, col)
        M['duel_banner%d' % i] = bm

    gate = Mesh()                # DUEL GATE: two towers and a lintel with banners, facing east
    for z in (-2.6, 2.6):
        gate.box(0, 2.0, z, 1.3, 4.0, 1.3, 'sstone', top='sstone_l')
        gate.box(0, 4.1, z, 1.55, 0.2, 1.55, 'sstone_l')
        for dx in (-0.5, 0.5):
            for dz in (-0.5, 0.5):
                gate.box(dx, 4.4, z + dz, 0.35, 0.4, 0.35, 'sstone')
        gate.box(0.68, 2.4, z, 0.04, 1.8, 0.9, 'cloth_r' if z < 0 else 'cloth_b')
        gate.box(0, 0.15, z, 1.6, 0.3, 1.6, 'sstone_d')
    gate.box(0, 3.55, 0, 1.0, 0.7, 4.0, 'sstone', top='sstone_l')
    gate.box(0.52, 3.55, 0, 0.06, 0.45, 2.6, 'board_d')
    gate.box(0.56, 3.55, 0, 0.04, 0.12, 2.0, 'gold')
    M['duel_gate'] = gate

    tent = Mesh()                # spectator shade: four posts and a cloth roof
    for x in (-1.4, 1.4):
        for z in (-1.0, 1.0):
            tent.box(x, 1.2, z, 0.1, 2.4, 0.1, 'wood_d')
    for i in range(6):
        xa = -1.6 + i * (3.2 / 6)
        tent.quad((xa, 2.4, -1.2), (xa + 3.2 / 6, 2.4, -1.2), (xa + 3.2 / 6, 2.7, 0), (xa, 2.7, 0), 'cloth_w' if i % 2 else 'cloth_r')
        tent.quad((xa, 2.7, 0), (xa + 3.2 / 6, 2.7, 0), (xa + 3.2 / 6, 2.4, 1.2), (xa, 2.4, 1.2), 'cloth_w' if i % 2 else 'cloth_r')
    tent.box(0, 0.25, 0, 2.4, 0.08, 0.5, 'wood_l')
    for x in (-1.0, 1.0):
        tent.box(x, 0.12, 0, 0.08, 0.24, 0.4, 'wood_d')
    M['shade_tent'] = tent

    for i in range(2):
        dr = Mesh()
        dr.rock(0, -0.1, 0, 0.6 + 0.3 * i, 'sstone', 'sstone_d', 200 + i, squash=0.7)
        M['desert_rock%d' % i] = dr

    # ================================================================== ULTIMATE EXCHANGE
    pav = Mesh()                 # the pavilion: octagonal stone floor, 16 columns, a ring roof, booths
    R_OUT, R_COL = 9.0, 8.1
    pav.cylinder(0, 0, 0, R_OUT, 0.18, 'marble_d', 16, 'marble')
    pav.cylinder(0, 0.18, 0, R_OUT - 1.2, 0.03, 'marble', 16, 'marble_d')
    for i in range(16):          # inlaid spokes
        a = 2 * math.pi * (i + 0.5) / 16
        pav.box(4.3 * math.cos(a), 0.215, 4.3 * math.sin(a), 6.0, 0.02, 0.18, 'marble_d', rot=-a)
    for i in range(16):
        a = 2 * math.pi * i / 16
        x, z = R_COL * math.cos(a), R_COL * math.sin(a)
        pav.cylinder(x, 0.18, z, 0.32, 3.6, 'marble', 8, 'marble')
        pav.box(x, 0.32, z, 0.8, 0.28, 0.8, 'marble_d')
        pav.box(x, 3.85, z, 0.8, 0.3, 0.8, 'marble_d')
    # ring roof: sloped slate between two octagons, with a gold edge
    sides = 16
    for i in range(sides):
        a0, a1 = 2 * math.pi * i / sides, 2 * math.pi * (i + 1) / sides
        def pr(r, y, a):
            return (r * math.cos(a), y, r * math.sin(a))
        ro, ri = R_COL + 1.2, R_COL - 2.2
        pav.quad(pr(ro, 4.0, a0), pr(ro, 4.0, a1), pr(ri, 5.4, a1), pr(ri, 5.4, a0), 'slate' if i % 2 else 'slate_d')
        pav.quad(pr(ri, 5.4, a0), pr(ri, 5.4, a1), pr(ro, 4.0, a1), pr(ro, 4.0, a0), 'marble_d')   # underside
        pav.quad(pr(ro, 3.75, a0), pr(ro, 3.75, a1), pr(ro, 4.05, a1), pr(ro, 4.05, a0), 'gold')
        pav.quad(pr(ri, 5.2, a0), pr(ri, 5.2, a1), pr(ri, 5.45, a1), pr(ri, 5.45, a0), 'marble')
    # booth ring: eight counters with a clerk window each, around the centre
    for i in range(8):
        a = 2 * math.pi * (i + 0.5) / 8
        cx, cz = 3.4 * math.cos(a), 3.4 * math.sin(a)
        rot = -a + math.pi / 2
        pav.box(cx, 0.75, cz, 2.3, 1.1, 0.7, 'wood', top='wood_l', rot=rot)
        pav.box(cx, 1.36, cz, 2.5, 0.1, 0.9, 'marble', rot=rot)
        pav.box(cx * 0.88, 2.0, cz * 0.88, 2.3, 1.4, 0.12, 'wood_d', rot=rot)
        pav.box(cx * 0.86, 2.95, cz * 0.86, 2.5, 0.35, 0.2, 'teal_cloth' if i % 2 else 'gold_cloth', rot=rot)
    pav.cylinder(0, 0.2, 0, 2.6, 0.4, 'marble_d', 12, 'marble')
    pav.cylinder(0, 0.6, 0, 1.2, 0.8, 'marble', 8, 'marble_d')
    pav.crystal(0, 1.4, 0, 0.42, 2.6, 'teal', 'teal_l')
    pav.crystal(0.45, 1.4, 0.2, 0.2, 1.2, 'teal', 'teal_l', 0.1, -0.4)
    pav.crystal(-0.4, 1.4, -0.15, 0.2, 1.1, 'teal', 'teal_l', -0.15, 0.45)
    M['exchange_hall'] = pav

    for i, col in enumerate(('teal_cloth', 'gold_cloth')):
        bm = Mesh()
        banner(bm, 0, 0, 4.0, col)
        M['ex_banner%d' % i] = bm

    pl = Mesh()                  # round planter with a small tree
    pl.cylinder(0, 0, 0, 0.9, 0.55, 'marble_d', 10, 'soil')
    pl.loft([(0.5, 0.16, 0.16, 'wood_d'), (1.6, 0.12, 0.12, 'wood')], sides=6, cap_top=False)
    for (x, y, z, r, sd) in ((0, 2.2, 0, 0.85, 31), (0.4, 1.9, 0.2, 0.55, 32), (-0.35, 2.0, -0.2, 0.55, 33)):
        pl.ellipsoid(x, y, z, r, r * 0.85, r, 'leaf', seg=7, rings=5, noise=0.16, seed=sd, col2='leaf_d')
    M['planter'] = pl

    bed = Mesh()                 # planting green: a soil square with a stone kerb
    bed.box(0, 0.06, 0, 6.0, 0.12, 4.0, 'stone_d', top='stone')
    bed.flat(-2.8, -1.8, 2.8, 1.8, 0.13, 'soil')
    for i in range(5):
        bed.box(-2.0 + i, 0.135, 0, 0.06, 0.01, 3.4, 'cave_floor')
    M['flower_green'] = bed

    # one flower per colour (the games plant these at runtime)
    for name in ('red', 'orange', 'yellow', 'blue', 'purple', 'pastel', 'rainbow', 'white', 'black'):
        f = Mesh()
        f.tube((0, 0, 0), (0, 0.5, 0), 0.025, 0.02, 'stem', sides=5)
        f.tri((0, 0.15, 0), (0.18, 0.28, 0.02), (0.02, 0.24, 0), 'stem')
        f.tri((0, 0.25, 0), (-0.16, 0.36, -0.02), (-0.02, 0.33, 0), 'stem')
        cols = (['fl_red', 'fl_orange', 'fl_yellow', 'fl_blue', 'fl_purple'] if name == 'rainbow' else ['fl_' + name] * 5)
        for k in range(5):
            a = 2 * math.pi * k / 5
            f.ellipsoid(0.1 * math.cos(a), 0.55, 0.1 * math.sin(a), 0.09, 0.04, 0.09, cols[k], seg=6, rings=4)
        f.ellipsoid(0, 0.57, 0, 0.05, 0.04, 0.05, 'fl_yellow' if name not in ('yellow', 'rainbow') else 'fl_orange', seg=6, rings=4)
        M['flower_' + name] = f

    sign = Mesh()                # big standing name board (the text is a Label3D in the app)
    for x in (-2.2, 2.2):
        sign.box(x, 1.5, 0, 0.25, 3.0, 0.25, 'marble_d')
        sign.cone(x, 3.0, 0, 0.2, 0.35, 'gold', 4)
    sign.box(0, 2.3, 0, 4.4, 1.0, 0.16, 'board_d')
    sign.box(0, 2.85, 0, 4.6, 0.1, 0.22, 'gold')
    sign.box(0, 1.75, 0, 4.6, 0.1, 0.22, 'gold')
    M['name_board'] = sign

    gs = Mesh()                  # FLOWER GARDEN sign: a smaller wooden board by the garden gate (text is a Label3D)
    for x in (-1.3, 1.3):
        gs.box(x, 1.0, 0, 0.18, 2.0, 0.18, 'wood_d')
    gs.box(0, 1.55, 0, 2.9, 0.75, 0.12, 'wood')
    gs.box(0, 1.96, 0, 3.0, 0.08, 0.18, 'wood_l')
    gs.box(0, 1.14, 0, 3.0, 0.08, 0.18, 'wood_l')
    for x in (-1.0, 0.0, 1.0):   # a little flower box along the foot of the sign
        gs.ellipsoid(x, 0.22, 0.0, 0.32, 0.2, 0.22, 'leaf', seg=6, rings=4, noise=0.12, seed=60 + int(x * 3), col2='leaf_d')
    M['garden_sign'] = gs

    # ================================================================== OLD TOWN BUILDINGS, DRESSED UP (v1.1)
    # Extra detail added onto the v1.0 models: steps, timber frames, flower boxes, barrels,
    # lanterns, a water trough and coal heap at the forge, banners and steps at the Hall.
    def flower_box(m, x, y, z, w=0.8, face=2):
        if face == 2:          # wall facing +z in model space
            m.box(x, y, z, w, 0.18, 0.22, 'wood_d')
            for i in range(4):
                m.ellipsoid(x - w / 2 + 0.12 + i * (w - 0.24) / 3, y + 0.14, z, 0.08, 0.06, 0.08,
                            ('fl_red', 'fl_yellow', 'fl_pastel', 'fl_white')[i % 4], seg=5, rings=3)
    def steps(m, x, z, w, n=2, face=1):
        for i in range(n):
            m.box(x, 0.08 + i * 0.15, z + (n - i) * 0.3 * face, w, 0.16 + i * 0.15 * 0, 0.32, 'stone_l' if i % 2 else 'stone')
    def barrel(m, x, z):
        m.loft([(0, 0.3, 0.3, 'wood'), (0.12, 0.32, 0.32, 'iron_d'), (0.2, 0.34, 0.34, 'wood'), (0.6, 0.34, 0.34, 'wood'),
                (0.68, 0.32, 0.32, 'iron_d'), (0.8, 0.3, 0.3, 'wood_d')], sides=8, cx=x, cz=z)
    def lantern(m, x, y, z):
        m.box(x, y + 0.35, z, 0.05, 0.3, 0.05, 'iron_d')
        m.box(x, y, z, 0.24, 0.32, 0.24, 'lamp')
        m.cone(x, y + 0.16, z, 0.2, 0.18, 'iron_d', 4)

    tv = Mesh()                  # tavern: timber X-frames, a jettied upper floor front, flower boxes, barrels
    for x in (-2.0, 0.0, 2.0):
        tv.box(x - 0.5, 2.25, 2.14, 0.1, 1.4, 0.06, 'wood_d', rot=0.0)
    for (x0, x1) in ((-2.6, -1.4), (1.4, 2.6)):
        tv.quad((x0, 2.0, 2.16), (x0 + 0.12, 2.0, 2.16), (x1, 2.9, 2.16), (x1 - 0.12, 2.9, 2.16), 'wood_d')
        tv.quad((x1, 2.0, 2.16), (x1 - 0.12, 2.0, 2.16), (x0, 2.9, 2.16), (x0 + 0.12, 2.9, 2.16), 'wood_d')
    flower_box(tv, -1.8, 1.2, 2.25)
    flower_box(tv, 1.8, 1.2, 2.25)
    barrel(tv, -2.4, 2.8); barrel(tv, -1.8, 3.0)
    lantern(tv, -0.85, 2.1, 2.35); lantern(tv, 0.85, 2.1, 2.35)
    steps(tv, 0, 2.1, 1.6)
    tv.box(1.2, 0.45, 2.9, 1.2, 0.08, 0.4, 'wood_l'); tv.box(0.75, 0.22, 2.9, 0.08, 0.44, 0.35, 'wood_d'); tv.box(1.65, 0.22, 2.9, 0.08, 0.44, 0.35, 'wood_d')
    M['tavern'].add(tv)

    fg = Mesh()                  # forge: water trough, coal heap, weapon rack, a hanging sign
    fg.box(-2.9, 0.35, 0.8, 0.6, 0.7, 1.6, 'wood_d')
    fg.box(-2.9, 0.62, 0.8, 0.45, 0.06, 1.45, 'water')
    for i in range(6):
        fg.rock(2.2 + (i % 3) * 0.35, 0.0, -1.9 + (i // 3) * 0.35, 0.28, 'coal', 'stone_d', 400 + i, squash=0.7)
    fg.box(-1.0, 1.0, 2.25, 1.6, 0.1, 0.12, 'wood_d')
    for i in range(4):
        fg.box(-1.55 + i * 0.36, 0.75, 2.3, 0.05, 0.8, 0.04, 'steel')
    fg.box(2.6, 2.3, 2.4, 0.08, 0.08, 0.8, 'iron_d')
    fg.box(2.6, 1.95, 2.8, 0.7, 0.55, 0.06, 'wood')
    fg.box(2.6, 1.95, 2.84, 0.4, 0.25, 0.02, 'iron')
    steps(fg, 0, 2.1, 1.5)
    M['forge'].add(fg)

    gh2 = Mesh()                 # Hall of Chance: wide steps, two banners and braziers
    for i in range(3):
        gh2.box(0, 0.1 + i * 0.18, 3.6 - i * 0.32, 4.0 - i * 0.3, 0.2, 0.4, 'stone_l' if i % 2 else 'stone')
    for x in (-2.6, 2.6):
        gh2.box(x, 1.9, 2.75, 1.0, 2.6, 0.05, 'void' if x < 0 else 'teal_d')
        gh2.box(x, 3.25, 2.75, 1.1, 0.12, 0.1, 'gold')
        gh2.cylinder(x, 0, 3.6, 0.3, 0.9, 'iron_d', 6, 'iron')
        gh2.cone(x, 0.9, 3.6, 0.22, 0.45, 'fire', 5)
    M['gambit_hall'].add(gh2)

    me2 = Mesh()                 # mine entrance: a loaded cart on the rails and two lanterns
    me2.box(0, 0.55, 3.0, 1.1, 0.55, 0.75, 'iron_d')
    for x in (-0.38, 0.38):
        for z in (2.72, 3.28):
            me2.cylinder(x, 0.08, z, 0.12, 0.1, 'iron', 6)
    me2.rock(-0.15, 0.7, 3.0, 0.25, 'coal', 'stone_d', 501)
    me2.rock(0.2, 0.72, 3.05, 0.22, 'rust', 'stone_d', 502)
    lantern(me2, -1.25, 2.4, 0.3)
    me2.box(-1.6, 0.4, 1.0, 0.7, 0.8, 0.7, 'wood', top='wood_l')
    M['mine_entrance'].add(me2)

    nb = Mesh()                  # notice board: a little roofed stand of pinned notices
    nb.box(0, 0.12, 0.35, 2.2, 0.06, 0.4, 'wood_l')
    for i, col in enumerate(('banner', 'gold', 'teal_d')):
        nb.box(-0.8 + i * 0.8, 1.95, 0.085, 0.05, 0.05, 0.02, col)
    M['notice_board'].add(nb)

    mon2 = Mesh()                # the crystal monument gets a stepped ring and four short posts
    mon2.cylinder(0, 0, 0, 2.3, 0.12, 'stone_d', 12, 'stone_l')
    for i in range(4):
        a = math.pi / 4 + i * math.pi / 2
        mon2.box(2.0 * math.cos(a), 0.45, 2.0 * math.sin(a), 0.3, 0.9, 0.3, 'stone', top='stone_l')
        mon2.ellipsoid(2.0 * math.cos(a), 0.95, 2.0 * math.sin(a), 0.16, 0.14, 0.16, 'teal', seg=6, rings=4)
    M['monument'].add(mon2)

    # ================================================================== GROUND
    def ground_height(x, z):
        d = walk_dist(x, z)
        if d <= 0.0:
            return 0.0
        t = smoothstep(0.5, 11.0, d)
        n = 0.6 + 0.4 * math.sin(x * 0.31 + 1.7) * math.cos(z * 0.27 - 0.4) + 0.25 * math.sin(x * 0.9 + z * 0.7)
        dune = 1.0 if x < -24 else 0.0
        return t * t * ((3.0 - 1.4 * dune) * n + 0.6)

    def ground_colour(x, z):
        r = math.hypot(x, z)
        n1 = 0.5 + 0.5 * math.sin(x * 0.53 + 0.3) * math.sin(z * 0.47 + 1.1)
        n2 = shade_noise((x, 0.0, z))
        # brighter, more saturated grass than v1.0: the classic sunny-field look
        grass = mix(hexrgb('#5f8a2c'), hexrgb('#4a7424'), n1)
        grass = mix(grass, hexrgb('#7a8c38'), 0.3 * max(0.0, math.sin(x * 0.21 - z * 0.17)))
        col = grass
        # dirt paths from the plaza out to each building
        pd = 99.0
        for ang in g.PATH_ANGLES:
            th = math.radians(ang)
            dx, dz = math.sin(th), -math.cos(th)
            along = x * dx + z * dz
            if 0 < along < 12.5:
                pd = min(pd, abs(x * dz - z * dx))
        dirt = mix(hexrgb('#7a5c36'), hexrgb('#664a2c'), n1)
        col = mix(col, dirt, 1 - smoothstep(0.9, 1.9, pd + 0.6 * (n2 - 1)))
        # the roads: dirt going west (turning to sand), pale cobbles going east
        if abs(z) < 3.6 and 12 < abs(x) < 31:
            w = 1 - smoothstep(2.0, 3.2, abs(z) + 0.5 * (n2 - 1))
            road = dirt if x < 0 else mix(hexrgb('#a09a8c'), hexrgb('#8a8478'), 0.5 + 0.5 * math.sin(x * 2.3) * math.sin(z * 2.1))
            col = mix(col, road, w)
        # cobbled plaza
        stone = mix(hexrgb('#8f887a'), hexrgb('#726b5f'), 0.5 + 0.5 * math.sin(x * 2.3) * math.sin(z * 2.1))
        col = mix(col, stone, 1 - smoothstep(7.2, 8.2, r + 0.5 * (n2 - 1)))
        # desert to the west
        desert = mix(hexrgb('#d9c191'), hexrgb('#c8ad7c'), n1)
        desert = mix(desert, hexrgb('#e4d2a8'), 0.35 * max(0.0, math.sin(x * 0.4 + z * 0.3)))
        col = mix(col, desert, smoothstep(-20.0, -27.0, x + 2.0 * (n2 - 1)))
        # the exchange square: pale flagstones
        if x > 25:
            sq = 1 - max(smoothstep(0.0, 1.0, abs(x - EXCH_C[0]) - 15.0), smoothstep(0.0, 1.0, max(z - 16.0, -14.0 - z)))
            flag = mix(hexrgb('#b4ad9e'), hexrgb('#9a9386'), 0.5 + 0.5 * math.sin(x * 1.6) * math.sin(z * 1.6))
            col = mix(col, flag, sq)
        # darker, mossier grass (or deeper sand) on the hills
        d = walk_dist(x, z)
        col = mix(col, hexrgb('#3c5c20') if x > -24 else hexrgb('#b49a70'), 0.5 * smoothstep(3, 12, d))
        return [c * n2 for c in col]

    # Ground in square tiles: every 1.5 m tile gets its own small tint (the classic patchwork
    # field look), while heights stay shared so the surface has no cracks.
    def tiled_field(x0, x1, z0, z1, cell):
        m = Mesh(smooth=True, wobble=False)
        nx, nz = int(round((x1 - x0) / cell)), int(round((z1 - z0) / cell))
        for i in range(nx):
            for k in range(nz):
                xa, xb, za, zb = x0 + i * cell, x0 + (i + 1) * cell, z0 + k * cell, z0 + (k + 1) * cell
                p = [(xa, ground_height(xa, za), za), (xb, ground_height(xb, za), za), (xb, ground_height(xb, zb), zb), (xa, ground_height(xa, zb), zb)]
                h = math.sin(i * 12.9898 + k * 78.233) * 43758.5453
                tint = 0.955 + 0.07 * (h - math.floor(h))   # gentler patchwork: the shader adds broad variation
                c = [[v * tint for v in ground_colour(q[0], q[2])] for q in p]
                m.tri(p[0], p[3], p[2], 'grass', vc=[c[0], c[3], c[2]])
                m.tri(p[0], p[2], p[1], 'grass', vc=[c[0], c[2], c[1]])
        return m
    M['town_ground'] = tiled_field(-66, 66, -32, 32, 1.5)
    g.town_height = ground_height
    g.ground_colour = ground_colour
    g.walk_dist = walk_dist

    # ================================================================== TOWN DRESSING (v1.1 overhaul)
    fence = Mesh()               # 3 m of split-rail fence
    for x in (-1.5, 0.0, 1.5):
        fence.box(x, 0.55, 0, 0.14, 1.1, 0.14, 'wood_d')
        fence.cone(x, 1.1, 0, 0.1, 0.12, 'wood_d', 4)
    for y in (0.45, 0.85):
        fence.box(0, y, 0, 3.1, 0.09, 0.07, 'wood')
    M['fence'] = fence

    bush = Mesh(smooth=True)
    for (x, y, z, r, sd) in ((0, 0.45, 0, 0.6, 61), (0.45, 0.35, 0.2, 0.45, 62), (-0.4, 0.35, -0.1, 0.48, 63)):
        bush.ellipsoid(x, y, z, r, r * 0.8, r, 'leaf', seg=7, rings=5, noise=0.18, seed=sd, col2='leaf_d')
    for i, col in enumerate(('fl_red', 'fl_yellow', 'fl_white')):
        a = i * 2.1
        bush.ellipsoid(0.45 * math.cos(a), 0.75, 0.45 * math.sin(a), 0.07, 0.05, 0.07, col, seg=5, rings=3)
    M['bush'] = bush

    patch = Mesh()               # a patch of wild flowers in the grass
    rr2 = random.Random(9)
    for i in range(14):
        x, z = rr2.uniform(-0.9, 0.9), rr2.uniform(-0.9, 0.9)
        col = ('fl_red', 'fl_yellow', 'fl_white', 'fl_blue', 'fl_purple')[i % 5]
        patch.tube((x, 0, z), (x, 0.22, z), 0.012, 0.01, 'stem', sides=4)
        patch.ellipsoid(x, 0.24, z, 0.05, 0.035, 0.05, col, seg=5, rings=3)
    M['flower_patch'] = patch

    hay = Mesh(smooth=True)
    hay.loft([(0, 0.42, 0.42, 'thatch_d'), (0.05, 0.45, 0.45, 'thatch'), (0.75, 0.45, 0.45, 'thatch'), (0.8, 0.42, 0.42, 'thatch_d')], sides=10)
    M['hay'] = hay

    cot = Mesh()                 # a timber-framed cottage with a thatched roof and a chimney
    g.house_base(cot, 4.4, 3.6, 2.6, 'plaster', 'thatch', 'thatch_d')
    for x in (-1.45, 1.45):                       # timber frame on the front
        cot.box(x, 1.3, 1.84, 0.16, 2.6, 0.08, 'wood_d')
    cot.box(0, 1.35, 1.84, 4.4, 0.14, 0.08, 'wood_d')
    cot.box(0, 2.55, 1.84, 4.4, 0.14, 0.08, 'wood_d')
    for sx in (-1, 1):
        cot.box(sx * 1.85, 1.95, 1.85, 0.12, 1.25, 0.06, 'wood_d', rot=0.0)
        g.window(cot, sx * 1.45 - sx * 0.62, 1.75, 1.8, 1, w=0.6, h=0.55)
    cot.box(-1.3, 3.4, -0.6, 0.6, 1.6, 0.6, 'stone_d', top='stone')
    cot.box(-1.3, 4.25, -0.6, 0.7, 0.12, 0.7, 'stone')
    cot.box(1.1, 0.25, 2.3, 0.8, 0.5, 0.5, 'wood', top='wood_l')       # a crate by the door
    M['cottage'] = cot


    # 1.3 THE TAILOR: an open-fronted timber shop with a striped awning. Five mannequins stand
    # under the awning wearing the day's themed sets (built in the app); bolts of cloth inside.
    add_col('cloth_p', '#6e3f8a', mat=1)
    add_col('cloth_g', '#3f7a46', mat=1)
    tl = Mesh()
    W_, D_, H_ = 6.4, 3.6, 3.0
    tl.box(0, 0.12, 0, W_ + 0.3, 0.24, D_ + 0.3, 'stone_d', top='wood_l')        # floor
    tl.box(0, H_ / 2, -D_ / 2 + 0.1, W_, H_, 0.2, 'plaster')                       # back wall
    for sx in (-1, 1):
        tl.box(sx * (W_ / 2 - 0.1), H_ / 2, 0, 0.2, H_, D_, 'plaster')               # side walls
        tl.box(sx * (W_ / 2), H_ / 2, D_ / 2, 0.26, H_, 0.26, 'wood_d')              # front posts
        tl.box(sx * (W_ / 2), H_ / 2, -D_ / 2, 0.26, H_, 0.26, 'wood_d')
        g.window(tl, 0.2, 1.7, sx * (W_ / 2 + 0.02), 2, w=0.9, h=0.7) if sx > 0 else None
    tl.box(0, H_ - 0.08, D_ / 2, W_ + 0.2, 0.18, 0.22, 'wood_d')                   # lintel
    tl.prism_roof(0, H_, 0, W_ + 0.6, 1.5, D_ + 0.6, 'slate', 'slate_d')
    tl.box(0, H_ + 0.02, 0, W_ + 0.62, 0.14, D_ + 0.62, 'slate_d')
    tl.box(0, H_ + 1.52, 0, W_ + 0.7, 0.14, 0.24, 'slate_d')
    n = 10                                                                         # striped awning over the mannequins
    for i in range(n):
        xa = -W_ / 2 - 0.2 + i * (W_ + 0.4) / n
        xb = xa + (W_ + 0.4) / n
        col = 'cloth_r' if i % 2 else 'cloth_w'
        tl.quad((xa, H_ - 0.15, D_ / 2 + 0.1), (xb, H_ - 0.15, D_ / 2 + 0.1), (xb, H_ - 0.5, D_ / 2 + 1.9), (xa, H_ - 0.5, D_ / 2 + 1.9), col)
        tl.tri((xa, H_ - 0.5, D_ / 2 + 1.9), (xb, H_ - 0.5, D_ / 2 + 1.9), ((xa + xb) / 2, H_ - 0.72, D_ / 2 + 1.92), col)
    for sx in (-1, 1):
        tl.tube((sx * (W_ / 2 + 0.1), 0.0, D_ / 2 + 1.85), (sx * (W_ / 2 + 0.1), H_ - 0.47, D_ / 2 + 1.85), 0.06, 0.05, 'wood_d', sides=5)
    tl.box(0, 0.16, D_ / 2 + 1.0, W_ + 0.2, 0.08, 2.0, 'wood')                       # porch boards
    tl.box(-1.6, 0.55, -0.4, 2.4, 0.7, 0.7, 'wood', top='wood_l')                   # cutting counter
    tl.box(-1.6, 0.93, -0.4, 1.4, 0.04, 0.5, 'cloth_b')
    tl.box(1.9, 1.4, -D_ / 2 + 0.45, 2.2, 0.08, 0.5, 'wood_d')                      # shelves of cloth bolts
    tl.box(1.9, 2.1, -D_ / 2 + 0.45, 2.2, 0.08, 0.5, 'wood_d')
    bolts = ['cloth_r', 'cloth_b', 'gold_cloth', 'teal_cloth', 'cloth_p', 'cloth_g', 'cloth_w']
    for row, y in enumerate((1.6, 2.3)):
        for k in range(5):
            tl.cylinder(1.05 + k * 0.42, y - 0.12, -D_ / 2 + 0.45, 0.15, 0.01, bolts[(k + row * 3) % len(bolts)], sides=7)
            tl.box(1.05 + k * 0.42, y + 0.05, -D_ / 2 + 0.45, 0.3, 0.3, 0.42, bolts[(k + row * 3) % len(bolts)])
    tl.box(0, 2.35, -D_ / 2 + 0.22, 1.6, 0.06, 0.04, 'gold')                         # a gold rail with hanging cloth
    for k, col in enumerate(('cloth_p', 'teal_cloth', 'cloth_r')):
        tl.box(-0.55 + k * 0.55, 1.8, -D_ / 2 + 0.24, 0.42, 1.1, 0.03, col)
    for k in range(5):                                                             # the mannequins' stands
        x = (k - 2) * 1.15
        tl.cylinder(x, 0.2, D_ / 2 + 0.95, 0.34, 0.1, 'wood_d', sides=8, top='wood_l')
    sgn = 'TAILOR'
    tl.box(0, H_ + 0.55, D_ / 2 + 0.42, 2.6, 0.62, 0.1, 'board_d')                  # sign board (the text is a Label3D)
    tl.box(0, H_ + 0.9, D_ / 2 + 0.42, 2.7, 0.08, 0.14, 'gold')
    tl.box(0, H_ + 0.2, D_ / 2 + 0.42, 2.7, 0.08, 0.14, 'gold')
    M['tailor_shop'] = tl

    # ================================================================== LAYOUT
    T = []
    dx, dz = DUEL_C
    def put(m, x, z, r=0.0, s=1.0):
        it = {'m': m, 'p': [round(x, 2), 0, round(z, 2)], 'r': round(r, 1)}
        if s != 1.0:
            it['s'] = s
        T.append(it)
    # Sand Duel: gate on the east side (facing the town), three pits in the south, hall in the north
    put('duel_gate', dx + 15.0, dz, 0)
    for i, px in enumerate((-9.6, 0.0, 9.6)):
        put('duel_pit', dx + px, dz + 6.0)
    put('heal_hall', dx, dz - 9.0)
    put('altar', dx - 9.0, dz - 6.2)
    put('scoreboard', dx + 8.5, dz - 4.6)
    for x in (-12.0, -4.0, 4.0, 12.0):
        put('duel_banner%d' % (int(x) // 4 % 2), dx + x, dz - 1.0)
    put('shade_tent', dx - 4.8, dz + 1.2)
    put('shade_tent', dx + 4.8, dz + 1.2)
    rnd = random.Random(42)
    for (x, z) in ((-14, -12), (-6, -13.5), (6, -13.5), (14, -12), (-15, 12.5), (15, 12.8), (13, -6), (-14, -3)):
        put('palm', dx + x, dz + z, rnd.uniform(0, 360), round(0.9 + rnd.random() * 0.3, 2))
    for (x, z) in ((-16.5, 4), (16.5, 8), (-3, 13.5), (5, 14)):
        put('cactus', dx + x, dz + z, rnd.uniform(0, 360))
    for (x, z) in ((-17, -8), (11, 14), (-10, 14)):
        put('desert_rock%d' % rnd.randint(0, 1), dx + x, dz + z, rnd.uniform(0, 360))
    # Ultimate Exchange: pavilion north of centre, name board and planting greens to the south
    ex, ez = EXCH_C
    put('exchange_hall', ex, ez - 3.0)
    put('name_board', ex - 15.0, ez + 5.5, -90)      # greets you as you come in off the east road
    put('flower_green', ex - 5.0, ez + 12.0)
    put('flower_green', ex + 5.0, ez + 12.0)
    # 1.3: the planting green is its own place, the FLOWER GARDEN, fenced in with a gate that
    # faces the Exchange (the two lamp posts are the gateposts) and its own sign
    for x in (-7.5, -4.5, 4.5, 7.5):
        put('fence', ex + x, ez + 8.4)
    for x in (-7.5, -4.5, -1.5, 1.5, 4.5, 7.5):
        put('fence', ex + x, ez + 15.6)
    for side in (-1, 1):
        for z in (9.9, 12.0, 14.1):
            put('fence', ex + side * 9.0, ez + z, 90)
    put('garden_sign', ex - 5.0, ez + 7.5, 180)
    for x in (-13.0, 13.0):
        for z in (-8.0, 4.0):
            if not (x > 0 and z < 0):          # 1.3: the Tailor stands in the north-east corner
                put('planter', ex + x, ez + z)
    put('tailor_shop', ex + TAILOR_DX, ez + TAILOR_DZ)
    for x in (-10.0, -6.0, 6.0, 10.0):
        put('ex_banner%d' % (int(abs(x)) // 4 % 2), ex + x, ez + 7.5)
    for x in (-12.0, 12.0):
        put('bench', ex + x, ez + 12.0, 90)
    put('lamp_post', ex - 2.6, ez + 8.6)
    put('lamp_post', ex + 2.6, ez + 8.6)
    put('lamp_post', dx + 12.5, dz + 3.4)
    put('lamp_post', dx + 12.5, dz - 3.4)
    # town dressing: fences along both roads, cottages behind them, bushes, hay and flowers
    for side in (-1, 1):
        for x in range(17, 30, 3):
            for zz in (-3.7, 3.7):
                if abs(x - 23) < 2 and zz > 0:
                    continue             # gaps in the south fences
                put('fence', side * (x + 0.5), zz)
    for (x, z, r) in ((-20.5, -8.5, 0), (-26.5, 8.5, 180), (20.5, -8.5, 0), (26.0, 8.8, 180), (-12.0, 18.0, 160), (12.5, -18.5, 20)):
        T.append({'m': 'cottage', 'p': [x, round(ground_height(x, z) - 0.1, 2), z], 'r': r})
    rb = random.Random(77)
    for i in range(40):
        ang = rb.uniform(0, 2 * math.pi)
        rad = rb.uniform(16.0, 19.5)
        x, z = rad * math.cos(ang), rad * math.sin(ang)
        if abs(z) < 5.0:
            continue
        T.append({'m': 'bush' if i % 3 else 'flower_patch', 'p': [round(x, 2), round(ground_height(x, z) - 0.05, 2), round(z, 2)],
                  'r': round(rb.uniform(0, 360), 1)})
    for x in range(-28, 30, 4):
        if abs(x) < 15:
            continue
        for zz in (-5.2, 5.4):
            z = zz + rb.uniform(-0.6, 0.6)
            T.append({'m': 'flower_patch' if (x // 4) % 2 else 'bush', 'p': [x + rb.uniform(-1, 1), round(ground_height(x, z) - 0.05, 2), round(z, 2)],
                      'r': round(rb.uniform(0, 360), 1)})
    for (x, z) in ((-23.0, -6.2), (-22.0, -6.8), (21.5, 6.4)):
        T.append({'m': 'hay', 'p': [x, round(ground_height(x, z) - 0.05, 2), z], 'r': round(rb.uniform(0, 360), 1)})
    lights = [{'p': [dx, 2.6, dz - 5.4], 'c': '#ffd9a0', 'r': 7, 'e': 1.0},
              {'p': [ex, 3.0, ez - 3.0], 'c': '#5fe0cf', 'r': 8, 'e': 1.2},
              {'p': [ex - 2.6, 2.6, ez + 8.6], 'c': '#ffb35c', 'r': 6, 'e': 1.0},
              {'p': [ex + 2.6, 2.6, ez + 8.6], 'c': '#ffb35c', 'r': 6, 'e': 1.0}]
    spots = {
        'town_arena': {'p': [dx, 0, dz + 1.2], 'look': [dx, 0, dz + 6.0]},
        'town_exchange': {'p': [ex, 0, ez + 9.6], 'look': [ex, 0, ez + 12.0]},
        'duel_heal': {'p': [dx, 0, dz - 3.6], 'look': [dx, 0, dz - 9.0]},
        'town_tailor': {'p': [ex + TAILOR_DX, 0, ez + TAILOR_DZ + 5.6], 'look': [ex + TAILOR_DX, 0, ez + TAILOR_DZ]},
        'exchange_trade': {'p': [ex - 1.17, 0, ez + 2.9], 'look': [ex, 0, ez - 3.0]},   # between two columns, so the camera behind you sees in
    }
    wander = [[dx + 6, 0, dz - 2], [dx - 6, 0, dz - 2], [dx + 12, 0, dz - 8], [ex - 6, 0, ez + 8], [ex + 6, 0, ez + 8],
              [ex + 10, 0, ez - 2], [ex - 10, 0, ez - 2], [-22, 0, 0.5], [22, 0, -0.5]]
    footprints = {
        'duel_gate': [('b', 0, -2.6, 0.8, 0.8), ('b', 0, 2.6, 0.8, 0.8)],
        'duel_pit': [('b', 0, -3.25, 3.85, 0.4), ('b', 0, 3.25, 3.85, 0.4), ('b', -3.75, 0, 0.4, 3.6), ('b', 3.75, 0, 0.4, 3.6),
                     ('b', 0, 0, 3.4, 2.9)],
        'heal_hall': [('b', 0, 0, 5.2, 3.0), ('c', -2.0, 4.3, 0.15), ('c', 2.0, 4.3, 0.15)],
        'altar': [('b', 0, 0, 1.35, 0.95)],
        'scoreboard': [('b', 0, 0, 2.0, 0.3)],
        'palm': [('c', 0, 0, 0.35)], 'cactus': [('c', 0, 0, 0.45)],
        'desert_rock0': [('c', 0, 0, 0.6)], 'desert_rock1': [('c', 0, 0, 0.85)],
        'duel_banner0': [('c', 0, 0, 0.15)], 'duel_banner1': [('c', 0, 0, 0.15)],
        'ex_banner0': [('c', 0, 0, 0.15)], 'ex_banner1': [('c', 0, 0, 0.15)],
        'shade_tent': [('b', 0, 0, 1.3, 0.35)],
        'exchange_hall': [('c', 8.1 * math.cos(2 * math.pi * i / 16), 8.1 * math.sin(2 * math.pi * i / 16), 0.45) for i in range(16)]
                         + [('c', 3.4 * math.cos(2 * math.pi * (i + 0.5) / 8), 3.4 * math.sin(2 * math.pi * (i + 0.5) / 8), 1.15) for i in range(8)]
                         + [('c', 0, 0, 2.7)],
        'planter': [('c', 0, 0, 1.0)],
        'name_board': [('b', 0, 0, 2.4, 0.3)],
        'garden_sign': [('b', 0, 0, 1.5, 0.25)],
        'tailor_shop': [('b', 0, -0.1, 3.35, 1.95), ('c', -3.3, 3.65, 0.12), ('c', 3.3, 3.65, 0.12)]
                       + [('c', (k - 2) * 1.15, 2.75, 0.36) for k in range(5)],
        'flower_green': [],
        'monument': [('c', 0, 0, 2.45)],
        'tavern': [('b', 0, 0, 2.9, 2.25), ('c', -2.1, 2.9, 0.6), ('b', 1.2, 2.9, 0.7, 0.3)],
        'forge': [('b', 0, 0, 2.65, 2.15), ('c', 2.9, 1.2, 0.75), ('b', -2.9, 0.8, 0.35, 0.85), ('c', 2.55, -1.7, 0.6)],
        'gambit_hall': [('b', 0, 0, 3.15, 2.65), ('c', -2.6, 3.6, 0.35), ('c', 2.6, 3.6, 0.35)],
        'mine_entrance': [('b', 0, -1.6, 4.2, 1.9), ('c', -1.25, 0.05, 0.25), ('c', 1.25, 0.05, 0.25), ('b', 0, 3.0, 0.6, 0.45), ('c', -1.6, 1.0, 0.5)],
        'fence': [('b', 0, 0, 1.55, 0.12)], 'cottage': [('b', 0, 0, 2.35, 1.95)], 'bush': [('c', 0, 0, 0.7)], 'hay': [('c', 0, 0, 0.45)],
    }
    return T, lights, spots, wander, footprints
