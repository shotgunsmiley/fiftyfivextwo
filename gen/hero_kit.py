"""fiftyfiveXtwo character kit (v1.2): sculpted, faceted low-poly adventurers in the 2007-era MMO style.
Original geometry. Each body segment is one hand-shaped loft of irregular 5-8 point sections, Gouraud
shaded with flat colours; segments overlap at the joints so no seams show. Rigid: one bone per segment.

Bodies: m / f. Tops: tee, long, vest, bodice. Legs: trousers, skirt. Hair: 8 styles. Face: 6 kinds (none, goatee, full beard, moustache, scar, freckles).
Models: kit{b}_pelvis_{legs} kit{b}_skirt_{f|b} kit{b}_torso_{top} kit{b}_uparm_{top}_{s} kit{b}_forearm_{top}_{s}
        kit{b}_thigh_{s} kit{b}_shin_{s} kit{b}_foot_{s} kit{b}_head kit_hair{n} kit_beard{n}
Colour slots: skin hair shirt pants accent (player); parch (undershirt) wood (boots) iron (wrist bands) fixed.
Called from models.py; returns {body: rig}. Rig entries: part -> [kind, parent, offset].
"""
import math

def sec(y, w, d, n=8, dx=0.0, dz=0.0, front=1.0, back=1.0, ph=0.0, yf=None, wf=None):
    """A cross-section ring. front/back scale depth on the -z / +z half. yf(x, z) bends the ring
    up/down per point, wf(x, z) -> extra x scaling (shoulders, hips)."""
    pts = []
    for i in range(n):
        a = 2 * math.pi * i / n + ph
        x, z = w * math.cos(a), d * math.sin(a)
        z *= front if z < 0 else back
        if wf:
            x *= wf(x, z)
        yy = y + (yf(x, z) if yf else 0.0)
        pts.append((dx + x, yy, dz + z))
    return pts


def loft(m, rings, cap_bot=True, cap_top=True):
    """rings: [(points, colour_of_band_above)]; all rings have the same point count."""
    for k in range(len(rings) - 1):
        lo, col = rings[k]
        hi = rings[k + 1][0]
        n = len(lo)
        for i in range(n):
            j = (i + 1) % n
            m.quad(lo[j], lo[i], hi[i], hi[j], col)
    def cap(r, col, flip):
        c = tuple(sum(p[q] for p in r) / len(r) for q in range(3))
        for i in range(len(r)):
            j = (i + 1) % len(r)
            if flip:
                m.tri(c, r[j], r[i], col)
            else:
                m.tri(c, r[i], r[j], col)
    if cap_bot:
        cap(rings[0][0], rings[0][1], True)
    if cap_top:
        cap(rings[-1][0], rings[-2][1], False)



BODY = {
    'm': dict(HIP=0.95, THIGH=0.41, SHIN=0.40, UPARM=0.30, FOREARM=0.25, SH_X=0.225, SH_Y=0.39, NECK=0.52, HIPJ=0.095,
              waist=0.168, chest=0.235, shoulder=0.245, top=0.21, hipw=0.20, limb=1.0, bust=1.0, neck=0.066),
    'f': dict(HIP=0.93, THIGH=0.40, SHIN=0.39, UPARM=0.28, FOREARM=0.235, SH_X=0.19, SH_Y=0.385, NECK=0.5, HIPJ=0.092,
              waist=0.14, chest=0.19, shoulder=0.198, top=0.175, hipw=0.205, limb=0.86, bust=1.32, neck=0.055),
}


def build(Mesh, M):
    rigs = {}
    for b, B in BODY.items():
        L = B['limb']
        # ------------------------------------------------ pelvis: trousers seat, or a long skirt
        dip = lambda x, z: -0.03 * max(0.0, -z / 0.12) * (1 - abs(x) / 0.2)
        hw = B['hipw']
        p = Mesh(smooth=True, wobble=False)
        loft(p, [(sec(-0.13, 0.07, 0.08), 'pants'), (sec(-0.06, hw, 0.125), 'pants'), (sec(0.03, hw - 0.005, 0.12), 'pants'),
                 (sec(0.075, hw - 0.02, 0.118, yf=dip), 'accent'), (sec(0.12, hw - 0.028, 0.114, yf=dip), 'accent')])
        M['kit%s_pelvis_trousers' % b] = p
        # long skirt: the waist band rides on the pelvis; below the hips it splits into a front and a
        # back panel that swing with the legs (pivot at the hip joints, 0.06 below the pelvis origin)
        sk = Mesh(smooth=True, wobble=False)
        loft(sk, [(sec(-0.1, hw + 0.02, 0.14, n=10), 'pants'), (sec(0.075, hw - 0.015, 0.12, n=10, yf=dip), 'accent'),
                  (sec(0.12, hw - 0.025, 0.115, n=10, yf=dip), 'accent')], cap_bot=False)
        low = Mesh(smooth=True, wobble=False)
        loft(low, [(sec(-0.86, 0.30, 0.25, n=10), 'pants'), (sec(-0.5, 0.26, 0.2, n=10), 'pants'), (sec(-0.06, hw + 0.025, 0.142, n=10), 'pants')],
             cap_bot=False, cap_top=False)
        loft(low, [(sec(-0.86, 0.302, 0.252, n=10), 'accent'), (sec(-0.81, 0.29, 0.24, n=10), 'accent')], cap_bot=False, cap_top=False)
        for half, keep in (('f', lambda z: z < 0.0), ('b', lambda z: z >= 0.0)):
            pm = Mesh(smooth=True, wobble=False)
            for (ta, tb, tc, col) in low.tris:
                if keep((ta[2] + tb[2] + tc[2]) / 3.0):
                    pm.tris.append(tuple((x, y + 0.06, z) for (x, y, z) in (ta, tb, tc)) + (col,))
            M['kit%s_skirt_%s' % (b, half)] = pm
        M['kit%s_pelvis_skirt' % b] = sk

        # ------------------------------------------------ torso variants
        def torso(base='shirt', bust=B['bust']):
            t = Mesh(smooth=True, wobble=False)
            slope = lambda x, z: -0.09 * (abs(x) / B['top']) ** 1.4
            loft(t, [(sec(0.0, B['waist'], 0.11), base), (sec(0.12, B['waist'] + 0.02, 0.118), base),
                     (sec(0.27, B['chest'], 0.132, front=1.08 * bust), base),
                     (sec(0.37, B['shoulder'], 0.128, front=1.05 * (1 + (bust - 1) * 0.4)), base),
                     (sec(0.465, B['top'], 0.102, yf=slope), base),
                     (sec(0.5, B['neck'] + 0.03, 0.072, yf=slope), 'skin'), (sec(0.58, B['neck'], B['neck']), 'skin')], cap_bot=False)
            return t
        def fz_t(y, bust=B['bust']):     # front of the torso at height y (approximate)
            pts = [(0.0, 0.11), (0.12, 0.118), (0.27, 0.132 * 1.08 * bust), (0.37, 0.128 * 1.05), (0.465, 0.102)]
            for (y0, z0), (y1, z1) in zip(pts, pts[1:]):
                if y0 <= y <= y1:
                    return -(z0 + (z1 - z0) * (y - y0) / (y1 - y0)) * math.cos(math.pi / 8)
            return -0.1
        # tee: plain short-sleeved shirt
        M['kit%s_torso_tee' % b] = torso()
        # long: long-sleeved shirt with an open V neck and two folded collar points
        t = torso()
        t.tri((-0.07, 0.48, fz_t(0.46) + 0.004), (0.07, 0.48, fz_t(0.46) + 0.004), (0.0, 0.31, fz_t(0.31) - 0.006), 'parch')
        for sx in (-1, 1):
            a, c = (sx * 0.075, 0.48, fz_t(0.46) - 0.002), (sx * 0.015, 0.33, fz_t(0.33) - 0.012)
            t.tri(a, (sx * 0.13, 0.41, fz_t(0.41) - 0.006), c, 'accent')
        M['kit%s_torso_long' % b] = t
        # vest: linen undershirt, an open-fronted jerkin over it
        t = torso('shirt')
        t.quad((-0.045, 0.47, fz_t(0.47) - 0.006), (0.045, 0.47, fz_t(0.47) - 0.006), (0.03, 0.0, fz_t(0.0) - 0.006), (-0.03, 0.0, fz_t(0.0) - 0.006), 'parch')
        for sx in (-1, 1):   # buckles across the opening
            for y in (0.12, 0.24):
                t.quad((sx * 0.055, y + 0.012, fz_t(y) - 0.008), (sx * 0.02, y + 0.012, fz_t(y) - 0.009), (sx * 0.02, y - 0.004, fz_t(y) - 0.009), (sx * 0.055, y - 0.004, fz_t(y) - 0.008), 'belt')
        M['kit%s_torso_vest' % b] = t
        # bodice: fitted, laced up the front, square neckline
        t = torso()
        t.quad((-0.07, 0.47, fz_t(0.47) - 0.004), (0.07, 0.47, fz_t(0.47) - 0.004), (0.06, 0.405, fz_t(0.4) - 0.01), (-0.06, 0.405, fz_t(0.4) - 0.01), 'skin')
        for i in range(4):
            y = 0.08 + i * 0.075
            z = fz_t(y) - 0.01
            t.tri((-0.03, y + 0.03, z), (0.03, y, z), (0.03, y + 0.008, z), 'accent')
            t.tri((0.03, y + 0.03, z), (-0.03, y, z), (-0.03, y + 0.008, z), 'accent')
        M['kit%s_torso_bodice' % b] = t

        # ------------------------------------------------ arms per top
        UP, FA = B['UPARM'], B['FOREARM']
        for s in ('l', 'r'):
            sx = -1 if s == 'l' else 1
            def bare_upper(m):
                loft(m, [(sec(-UP + 0.01, 0.05 * L, 0.052 * L, n=6), 'skin'), (sec(-0.16, 0.056 * L, 0.058 * L, n=6), 'skin'),
                         (sec(-0.04, 0.054 * L, 0.058 * L, n=6), 'skin')])
            def short_sleeve(m, col):
                loft(m, [(sec(-0.165, 0.098 * L, 0.088 * L, n=5, dx=sx * 0.012, ph=0.3, yf=lambda x, z: 0.05 * (x * sx) / 0.1), col),
                         (sec(-0.06, 0.084 * L, 0.088 * L, n=5, ph=0.3), col), (sec(0.03, 0.07 * L, 0.078 * L, n=5, dx=-sx * 0.008, ph=0.3), col)])
            def fist(m):
                loft(m, [(sec(-FA - 0.1, 0.03 * L, 0.035 * L, n=6, dz=-0.012), 'skin'), (sec(-FA - 0.065, 0.05 * L, 0.05 * L, n=6, dz=-0.01), 'skin'),
                         (sec(-FA - 0.01, 0.042 * L, 0.038 * L, n=6), 'skin')])
                m.tri((-sx * 0.038 * L, -FA - 0.03, -0.03), (-sx * 0.03 * L, -FA - 0.075, -0.05), (-sx * 0.05 * L, -FA - 0.06, -0.01), 'skin')
            def bare_fore(m, band=True):
                rings = [(sec(-FA - 0.005, 0.042 * L, 0.04 * L, n=6), 'iron' if band else 'skin'), (sec(-0.19, 0.05 * L, 0.046 * L, n=6), 'iron' if band else 'skin'),
                         (sec(-0.185, 0.044 * L, 0.04 * L, n=6), 'skin'), (sec(-0.09, 0.058 * L, 0.052 * L, n=6, dz=-0.004), 'skin'),
                         (sec(0.06, 0.046 * L, 0.048 * L, n=6), 'skin')]
                loft(m, rings, cap_bot=False, cap_top=False)
                fist(m)
            for top in ('tee', 'long', 'vest', 'bodice'):
                ua, fa = Mesh(smooth=True, wobble=False), Mesh(smooth=True, wobble=False)
                if top == 'long':        # full, slightly puffed sleeve; wide turned-back cuff at the wrist
                    loft(ua, [(sec(-UP - 0.03, 0.078 * L, 0.08 * L, n=6), 'shirt'), (sec(-0.15, 0.09 * L, 0.09 * L, n=6), 'shirt'),
                              (sec(0.04, 0.074 * L, 0.08 * L, n=6, dx=-sx * 0.006), 'shirt')])
                    loft(fa, [(sec(-FA + 0.0, 0.088 * L, 0.084 * L, n=6, yf=lambda x, z: 0.02 * (x * sx) / 0.09), 'accent'), (sec(-FA + 0.075, 0.082 * L, 0.078 * L, n=6), 'accent'),
                              (sec(-FA + 0.08, 0.07 * L, 0.068 * L, n=6), 'shirt'), (sec(0.05, 0.078 * L, 0.078 * L, n=6), 'shirt')], cap_top=False)
                    fist(fa)
                elif top == 'vest':      # undershirt sleeves rolled to the elbow
                    bare_upper(ua)
                    short_sleeve(ua, 'parch')
                    bare_fore(fa, band=False)
                elif top == 'bodice':    # puffed cap sleeve
                    bare_upper(ua)
                    loft(ua, [(sec(-0.11, 0.08 * L, 0.08 * L, n=6, dx=sx * 0.01), 'accent'), (sec(-0.095, 0.095 * L, 0.092 * L, n=6, dx=sx * 0.01), 'shirt'),
                              (sec(-0.02, 0.09 * L, 0.092 * L, n=6), 'shirt'), (sec(0.035, 0.06 * L, 0.07 * L, n=6), 'shirt')])
                    bare_fore(fa, band=False)
                else:
                    bare_upper(ua)
                    short_sleeve(ua, 'shirt')
                    bare_fore(fa)
                M['kit%s_uparm_%s_%s' % (b, top, s)] = ua
                M['kit%s_forearm_%s_%s' % (b, top, s)] = fa
            # ------------------------------------------------ legs
            TH, SN = B['THIGH'], B['SHIN']
            k = 1.0 if b == 'm' else 0.88
            th = Mesh(smooth=True, wobble=False)
            loft(th, [(sec(-TH - 0.03, 0.09 * k, 0.09 * k, n=7, ph=-math.pi / 2), 'pants'),
                      (sec(-TH + 0.04, 0.088 * k, 0.095 * k, n=7, ph=-math.pi / 2, front=1.12), 'pants'),
                      (sec(-0.15, 0.115 * k, 0.108 * k, n=7, ph=-math.pi / 2, dx=sx * 0.008), 'pants'),
                      (sec(0.06, 0.128 * k, 0.115 * k, n=7, ph=-math.pi / 2, dx=sx * 0.018), 'pants')])
            M['kit%s_thigh_%s' % (b, s)] = th
            sn = Mesh(smooth=True, wobble=False)
            loft(sn, [(sec(-SN - 0.005, 0.06 * k, 0.064 * k, n=7, ph=-math.pi / 2), 'wood'), (sec(-SN + 0.075, 0.072 * k, 0.074 * k, n=7, ph=-math.pi / 2), 'wood'),
                      (sec(-SN + 0.08, 0.064 * k, 0.068 * k, n=7, ph=-math.pi / 2), 'pants'),
                      (sec(-0.12, 0.096 * k, 0.1 * k, n=7, ph=-math.pi / 2, back=1.25), 'pants'),
                      (sec(0.03, 0.088 * k, 0.094 * k, n=7, ph=-math.pi / 2, front=1.1), 'pants')])
            M['kit%s_shin_%s' % (b, s)] = sn
            ft = Mesh(smooth=True, wobble=False)
            fk = 1.0 if b == 'm' else 0.88
            sole = -0.09
            heel = [(-0.05 * fk, sole, 0.07 * fk), (0.05 * fk, sole, 0.07 * fk), (0.05 * fk, 0.0, 0.05 * fk), (-0.05 * fk, 0.0, 0.05 * fk)]
            ball = [(-0.062 * fk, sole, -0.08 * fk), (0.062 * fk, sole, -0.08 * fk), (0.055 * fk, -0.03, -0.07 * fk), (-0.055 * fk, -0.03, -0.07 * fk)]
            toe = (0.0, sole + 0.012, -0.23 * fk)
            loft(ft, [(heel, 'wood'), (ball, 'wood')], cap_top=False)
            for i in range(4):
                ft.tri(ball[i], ball[(i + 1) % 4], toe, 'wood')
            M['kit%s_foot_%s' % (b, s)] = ft

        # ------------------------------------------------ head
        h = Mesh(smooth=True, wobble=False)
        face = lambda w, d, y, dz, front=1.0: sec(y, w, d, n=8, dz=dz, front=front, ph=math.pi / 2)
        if b == 'm':
            H = [face(0.052, 0.052, 0.0, 0.0), face(0.05, 0.05, 0.035, -0.045, 1.15), face(0.083, 0.088, 0.075, -0.018, 1.1),
                 face(0.1, 0.104, 0.13, -0.004, 1.05), face(0.101, 0.112, 0.185, 0.006), face(0.088, 0.106, 0.235, 0.012),
                 face(0.052, 0.07, 0.27, 0.014)]
        else:   # smaller, rounder jaw and chin, same cranium so every hairstyle fits
            H = [face(0.046, 0.048, 0.0, 0.0), face(0.04, 0.042, 0.04, -0.035, 1.05), face(0.074, 0.08, 0.08, -0.016, 1.05),
                 face(0.095, 0.1, 0.13, -0.004, 1.03), face(0.1, 0.11, 0.185, 0.006), face(0.088, 0.106, 0.235, 0.012),
                 face(0.052, 0.07, 0.27, 0.014)]
        loft(h, [(r, 'skin') for r in H])
        def mk_fz(H):
            def fz(y):
                ys = [r[0][1] for r in H]
                zs = [min(p[2] for p in r) for r in H]
                for kk in range(len(ys) - 1):
                    if ys[kk] <= y <= ys[kk + 1]:
                        f = (y - ys[kk]) / (ys[kk + 1] - ys[kk])
                        return zs[kk] + (zs[kk + 1] - zs[kk]) * f
                return zs[-1]
            return fz
        fz = mk_fz(H)
        fzx = lambda y, x: fz(y) + abs(x) * 0.42
        f = Mesh(smooth=False, wobble=False)
        for sx in (-1, 1):
            cx, cy = sx * 0.042, 0.152
            ew = 1.0 if b == 'm' else 1.12
            pts = [(cx - sx * 0.022 * ew, cy + 0.002), (cx, cy + 0.009 * ew), (cx + sx * 0.02 * ew, cy - 0.003), (cx, cy - 0.007)]
            q = [(x, y, fzx(y, x) - 0.004) for x, y in pts]
            f.quad(q[0], q[1], q[2], q[3], 'eye')
            f.tri((sx * 0.1, 0.16, 0.0), (sx * 0.118, 0.13, 0.02), (sx * 0.1, 0.105, 0.01), 'skin')
        nl = 0.04 if b == 'm' else 0.03
        tip = (0.0, 0.105, fz(0.105) - nl)
        l, r, top = (-0.02, 0.098, fzx(0.098, 0.02)), (0.02, 0.098, fzx(0.098, 0.02)), (0.0, 0.17, fz(0.17))
        f.tri(tip, l, top, 'skin'); f.tri(tip, top, r, 'skin'); f.tri(tip, r, l, 'skin')
        if b == 'f':   # lips: one small dark-pink facet
            f.quad((-0.022, 0.068, fz(0.068) - 0.004), (0.022, 0.068, fz(0.068) - 0.004), (0.016, 0.058, fz(0.058) - 0.004), (-0.016, 0.058, fz(0.058) - 0.004), 'banner')
        h.add(f)
        M['kit%s_head' % b] = h
        if b == 'm':
            FZ, FZX = fz, fzx
        rigs[b] = {
            'pelvis': ['pelvis', '', [0, B['HIP'], 0]],
            'torso': ['torso', 'pelvis', [0, 0.11, 0]],
            'head': ['head', 'torso', [0, B['NECK'], 0]],
            'hair': ['hair', 'head', [0, 0, 0]],
            'beard': ['beard', 'head', [0, 0, 0]],
            'skirt_f': ['skirt', 'pelvis', [0, -0.06, 0]],
            'skirt_b': ['skirt', 'pelvis', [0, -0.06, 0]],
            'uparm_l': ['uparm', 'torso', [-B['SH_X'], B['SH_Y'], 0]],
            'forearm_l': ['forearm', 'uparm_l', [0, -UP, 0]],
            'uparm_r': ['uparm', 'torso', [B['SH_X'], B['SH_Y'], 0]],
            'forearm_r': ['forearm', 'uparm_r', [0, -UP, 0]],
            'thigh_l': ['thigh', 'pelvis', [-B['HIPJ'], -0.06, 0]],
            'shin_l': ['shin', 'thigh_l', [0, -B['THIGH'], 0]],
            'foot_l': ['foot', 'shin_l', [0, -B['SHIN'], 0]],
            'thigh_r': ['thigh', 'pelvis', [B['HIPJ'], -0.06, 0]],
            'shin_r': ['shin', 'thigh_r', [0, -B['THIGH'], 0]],
            'foot_r': ['foot', 'shin_r', [0, -B['SHIN'], 0]],
        }

    # ------------------------------------------------------------ hair (shared cranium) and facial hair
    fz, fzx = FZ, FZX
    def capm(m, low=0.165, grow=1.0, col='hair'):
        loft(m, [(sec(low, 0.106 * grow, 0.118 * grow, n=8, dz=0.01, ph=math.pi / 2, front=0.98), col),
                 (sec(0.235, 0.097 * grow, 0.115 * grow, n=8, dz=0.014, ph=math.pi / 2), col),
                 (sec(0.285, 0.05 * grow, 0.07 * grow, n=8, dz=0.016, ph=math.pi / 2), col)], cap_bot=False)
    def back(m, low=0.06, grow=1.0):
        loft(m, [(sec(low, 0.09 * grow, 0.07, n=6, dz=0.05), 'hair'), (sec(0.2, 0.108 * grow, 0.085, n=6, dz=0.05), 'hair')], cap_top=False)
    def fan(m, c, pts):
        for i in range(len(pts)):
            m.tri(c, pts[i], pts[(i + 1) % len(pts)], 'hair')
    H = {}
    # 0 swept fringe
    m = Mesh(smooth=True, wobble=False); capm(m); back(m)
    fan(m, (0.0, 0.23, fz(0.22) - 0.03), [(0.06, 0.285, fz(0.25) + 0.02), (-0.03, 0.245, fz(0.22) - 0.02), (-0.105, 0.175, fzx(0.175, 0.1) - 0.012),
                                         (-0.075, 0.158, fzx(0.158, 0.07) - 0.014), (0.0, 0.185, fz(0.185) - 0.02), (0.08, 0.2, fzx(0.2, 0.08) - 0.012)])
    H[0] = m
    H[1] = Mesh()                                                   # bald
    m = Mesh(smooth=True, wobble=False); capm(m, 0.175); back(m); H[2] = m   # short crop
    # 3 long hair: centre parting, falls past the shoulders at the back and sides
    m = Mesh(smooth=True, wobble=False); capm(m, 0.17, 1.03)
    loft(m, [(sec(-0.2, 0.13, 0.06, n=8, dz=0.075), 'hair'), (sec(0.05, 0.125, 0.075, n=8, dz=0.06), 'hair'), (sec(0.22, 0.112, 0.09, n=8, dz=0.04), 'hair')], cap_top=False)
    for sx in (-1, 1):
        loft(m, [(sec(-0.17, 0.03, 0.035, n=5, dx=sx * 0.125, dz=0.0), 'hair'), (sec(0.08, 0.035, 0.05, n=5, dx=sx * 0.115, dz=-0.01), 'hair'),
                 (sec(0.21, 0.03, 0.06, n=5, dx=sx * 0.098, dz=-0.01), 'hair')])
    H[3] = m
    # 4 ponytail: tied at the crown, a long tapered tail
    m = Mesh(smooth=True, wobble=False); capm(m, 0.17); back(m, 0.1)
    loft(m, [(sec(-0.25, 0.012, 0.012, n=5, dz=0.17), 'hair'), (sec(0.0, 0.035, 0.035, n=5, dz=0.17), 'hair'), (sec(0.16, 0.04, 0.04, n=5, dz=0.14), 'hair'),
             (sec(0.22, 0.032, 0.032, n=5, dz=0.12), 'accent')])
    H[4] = m
    # 5 bun on top of the head
    m = Mesh(smooth=True, wobble=False); capm(m, 0.17); back(m, 0.1)
    m.ellipsoid(0, 0.3, 0.07, 0.06, 0.05, 0.06, 'hair', seg=7, rings=5)
    H[5] = m
    # 6 mohawk: a single tall fin
    m = Mesh(smooth=True, wobble=False)
    fin = [(0.0, 0.25, fz(0.25) + 0.012), (0.0, 0.34, -0.02), (0.0, 0.33, 0.07), (0.0, 0.25, 0.13), (0.0, 0.14, 0.12), (0.0, 0.26, 0.03)]
    for sx in (-0.018, 0.018):
        pts = [(x + sx, y, z) for x, y, z in fin]
        fan(m, (sx, 0.27, 0.04), pts)
    H[6] = m
    # 7 long braid down the back
    m = Mesh(smooth=True, wobble=False); capm(m, 0.17); back(m, 0.08)
    for i in range(6):
        m.ellipsoid(0, 0.08 - i * 0.075, 0.14 + i * 0.006, 0.036 - i * 0.002, 0.045, 0.034, 'hair', seg=6, rings=4)
    m.ellipsoid(0, 0.08 - 6 * 0.075 + 0.02, 0.18, 0.022, 0.02, 0.022, 'accent', seg=6, rings=4)
    H[7] = m
    for n, m in H.items():
        M['kit_hair%d' % n] = m
    # face extras: 0 none, 1 goatee, 2 full beard, 3 moustache, 4 scar, 5 freckles
    B0 = {0: Mesh()}
    m = Mesh(smooth=True, wobble=False)
    a = (0.0, -0.005, fz(0.03) - 0.05)
    bl, br = (-0.04, 0.072, fzx(0.072, 0.04) - 0.004), (0.04, 0.072, fzx(0.072, 0.04) - 0.004)
    mid, bk = (0.0, 0.066, fz(0.066) - 0.012), (0.0, 0.035, -0.02)
    m.tri(a, bl, mid, 'hair'); m.tri(a, mid, br, 'hair'); m.tri(a, br, bk, 'hair'); m.tri(a, bk, bl, 'hair')
    B0[1] = m
    m = Mesh(smooth=True, wobble=False)     # full beard: a thick wedge that wraps the jaw
    top, bot, chin = [], [], []
    for i in range(7):
        ang = math.pi * i / 6
        x = -math.cos(ang)
        sa = math.sin(ang)
        yt = 0.13 - 0.06 * sa
        zt = x * 0 + (0.0 * (1 - sa) + (fz(yt) - 0.008) * sa) + 0.012 * (1 - sa)
        top.append((x * 0.103, yt, zt))
        bot.append((x * 0.075, 0.035 - 0.06 * sa, (0.02 * (1 - sa) + (fz(0.03) - 0.04) * sa)))
    for i in range(6):
        m.quad(top[i], top[i + 1], bot[i + 1], bot[i], 'hair')
        m.tri(bot[i], bot[i + 1], (0.0, 0.03, 0.02), 'hair')
    B0[2] = m
    m = Mesh(smooth=True, wobble=False)     # moustache: two drooping wedges
    for sx in (-1, 1):
        m.tri((0.0, 0.088, fz(0.088) - 0.016), (sx * 0.055, 0.05, fzx(0.05, 0.055) - 0.012), (sx * 0.035, 0.08, fzx(0.08, 0.035) - 0.012), 'hair')
        m.tri((0.0, 0.088, fz(0.088) - 0.016), (sx * 0.035, 0.08, fzx(0.08, 0.035) - 0.012), (0.0, 0.075, fz(0.075) - 0.012), 'hair')
    B0[3] = m
    m = Mesh(smooth=False, wobble=False)     # 4: scar across the left eye
    for i in range(3):
        x, y = 0.028 + i * 0.016, 0.19 - i * 0.03
        m.quad((x - 0.006, y + 0.016, fzx(y + 0.016, x) - 0.006), (x + 0.006, y + 0.016, fzx(y + 0.016, x) - 0.006),
               (x + 0.006, y - 0.016, fzx(y - 0.016, x) - 0.006), (x - 0.006, y - 0.016, fzx(y - 0.016, x) - 0.006), 'banner')
    B0[4] = m
    m = Mesh(smooth=False, wobble=False)     # 5: freckles over the nose and cheeks
    for (x, y) in ((-0.05, 0.125), (-0.035, 0.115), (-0.062, 0.112), (0.05, 0.125), (0.035, 0.115), (0.062, 0.112)):
        m.quad((x - 0.005, y + 0.004, fzx(y, x) - 0.005), (x + 0.005, y + 0.004, fzx(y, x) - 0.005),
               (x + 0.005, y - 0.004, fzx(y, x) - 0.005), (x - 0.005, y - 0.004, fzx(y, x) - 0.005), 'boots')
    B0[5] = m
    for n, m in B0.items():
        M['kit_beard%d' % n] = m
    return rigs
