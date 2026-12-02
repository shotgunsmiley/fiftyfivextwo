"""Bodies and clothing for the skinned character kit. Original designs in the 2004-2007 fantasy MMO style:
layered linen and leather, belts, bracers, folded boot cuffs. Built in bind-pose world space on the same
joints as the game's rig (app/scripts/model_data.gd KIT_RIG), so the existing animations drive them.
"""
import math
import numpy as np
from geo import Part, TAU, gauss, smooth, theta_of_u, loft, tube, apply, rot_x, rot_y, rot_z
import head as HD

# joint positions (bind pose) per body, matching KIT_RIG
J = {
    'm': dict(pelvis=0.95, waist=1.06, neck=1.58, sh_x=0.225, sh_y=1.45, elbow=1.15, wrist=0.905, grip=0.84,
              hip_x=0.095, hip_y=0.89, knee=0.48, ankle=0.08),
    'f': dict(pelvis=0.93, waist=1.04, neck=1.54, sh_x=0.19, sh_y=1.425, elbow=1.145, wrist=0.915, grip=0.85,
              hip_x=0.092, hip_y=0.87, knee=0.47, ankle=0.08),
}

# torso: y, half width, front depth, back depth, centre z, power (boxiness)
TORSO = {
    'm': [(0.60, .200, .128, .130, .000, 2.2), (0.72, .198, .124, .128, .000, 2.2), (0.82, .192, .118, .126, .000, 2.3),
          (0.90, .188, .113, .124, .000, 2.4), (0.97, .174, .106, .114, .000, 2.4), (1.03, .158, .100, .102, .000, 2.4),
          (1.10, .154, .104, .098, -.002, 2.5), (1.18, .166, .112, .100, -.004, 2.6), (1.26, .182, .120, .104, -.006, 2.7),
          (1.33, .193, .122, .108, -.006, 2.7), (1.39, .206, .112, .110, -.004, 2.8), (1.43, .214, .098, .104, .000, 2.8),
          (1.465, .190, .084, .094, .004, 2.6), (1.50, .130, .068, .076, .008, 2.3), (1.535, .072, .058, .064, .012, 2.2)],
    'f': [(0.60, .215, .130, .138, .005, 2.2), (0.72, .210, .126, .134, .005, 2.2), (0.82, .202, .118, .132, .005, 2.3),
          (0.90, .196, .110, .128, .004, 2.4), (0.96, .178, .100, .112, .002, 2.4), (1.01, .148, .092, .094, .000, 2.4),
          (1.08, .140, .094, .088, -.002, 2.5), (1.16, .150, .100, .090, -.004, 2.6), (1.24, .160, .108, .094, -.006, 2.6),
          (1.31, .164, .108, .096, -.006, 2.6), (1.37, .174, .098, .098, -.004, 2.7), (1.405, .180, .088, .094, .000, 2.7),
          (1.44, .158, .076, .086, .004, 2.5), (1.475, .110, .060, .068, .008, 2.3), (1.505, .064, .050, .056, .012, 2.2)],
}


def _prof(tab, y, col):
    ys = np.array([r[0] for r in tab])
    vs = np.array([r[col] for r in tab])
    return np.interp(y, ys, vs)


# Where the torso turns into the neck: from the top of the trapezius (lo) the cross-section blends into
# the head mesh's own neck, and from hi up it IS the neck (plus a hair of clearance). Necklines,
# collars and armour edges built on the torso therefore hug the real neck instead of floating round
# an oval that was wider than it at the sides and front and narrower at the back (the neck poked out).
NECK_BLEND = {'m': (1.445, 1.545), 'f': (1.415, 1.505)}
NECK_CLEAR = 0.002


def _neck_section(b, y):
    chin, H = HD.HEAD_POS[b]
    k = HD.HEAD_SCALE[b]
    t = np.clip((np.asarray(y, dtype=float) - chin) / (H * k), -0.69, -0.05)
    tab = HD.HEAD_TABLE[b]
    vals = [HD._cr_interp(tab, t.ravel(), c).reshape(t.shape) for c in (1, 2, 3, 4, 5)]
    W, F, B, cz, pw = vals
    return W * k + NECK_CLEAR, F * k + NECK_CLEAR, B * k + NECK_CLEAR, cz * k, pw


def torso_point(b, th, y, ease=0.0, flat_front=0.0):
    """Points on the torso surface for per-vertex theta and y (arrays), pushed out by ease."""
    tab = TORSO[b]
    y = np.asarray(y, dtype=float) + np.zeros_like(np.asarray(th, dtype=float))
    W, F, B, cz, pw = (_prof(tab, y, k) for k in (1, 2, 3, 4, 5))
    lo, hi = NECK_BLEND[b]
    sb = smooth(lo, hi, y)
    if np.any(sb > 0):
        nW, nF, nB, ncz, npw = _neck_section(b, y)
        W, F, B = W + (nW - W) * sb, F + (nF - F) * sb, B + (nB - B) * sb
        cz, pw = cz + (ncz - cz) * sb, pw + (npw - pw) * sb
    s, c = np.sin(th), np.cos(th)
    e = 2.0 / pw
    sx = np.sign(s) * np.abs(s) ** e
    cz_ = np.sign(c) * np.abs(c) ** e
    depth = np.where(c > 0, F, B)
    x = -W * sx
    z = -depth * cz_
    a = np.abs(th)
    r = np.zeros_like(th) + ease
    if b == 'm':
        r += 0.010 * gauss(a, 0.42, 0.30) * gauss(y, 1.28, 0.06)          # pectorals
        r += -0.004 * gauss(th, 0.0, 0.10) * gauss(y, 1.25, 0.12)         # sternum line
        r += 0.006 * gauss(a, 0.30, 0.30) * gauss(y, 1.08, 0.04)          # abdomen
    else:
        r += 0.030 * gauss(a, 0.42, 0.28) * gauss(y, 1.27, 0.055)         # bust
        r += 0.008 * gauss(a, 2.3, 0.6) * gauss(y, 0.88, 0.07)            # hips at the back
    r += 0.008 * gauss(a, 2.55, 0.35) * gauss(y, 1.36, 0.07)              # shoulder blades
    r += -0.004 * gauss(a, math.pi, 0.12) * gauss(y, 1.2, 0.2)            # spine groove
    r += 0.006 * gauss(a, 2.9, 0.4) * gauss(y, 0.86, 0.06) * (b == 'm')   # seat
    nx, nz = x / np.maximum(W, 1e-6) ** 2, z / np.maximum(depth, 1e-6) ** 2
    ln = np.sqrt(nx * nx + nz * nz) + 1e-9
    x = x + r * nx / ln
    z = z + r * nz / ln
    return np.stack([x, y, cz + z], axis=-1)


HD.NECK_TORSO = (lambda b, th, y: torso_point(b, th, y, -0.005), NECK_BLEND)


def _us(K, dense=0.0):
    us = np.linspace(0, 1, K + 1)
    return us, np.array([theta_of_u(u, dense) for u in us])


def torso_garment(b, name, region, slot, mat, hem, neck_y, neck_v, ease, K=32, rows=16, hem_fn=None, neck_w=0.45,
                  fold=0.0, flare=None, bones='torso'):
    """A shirt / tunic / jerkin body: rings from the hem to the neckline. hem: y of the hem (or hem_fn(theta));
    neck_y: neckline height at the back; neck_v: how far the neckline dips at the front (V or scoop).
    ease(y) -> extra looseness; flare(y) -> extra width below the waist; fold: hem wave depth."""
    p = Part(name, region, slot, mat, bones)
    us, th = _us(K)
    yH = hem_fn(th) if hem_fn else np.full_like(th, hem)
    yN = neck_y - neck_v * gauss(th, 0.0, neck_w)
    mid = 1.36 if b == 'm' else 1.33
    rings, vs = [], []
    n_lo = rows - 4
    for i in range(rows + 1):
        if i <= n_lo:
            s = i / n_lo
            s = s ** 0.9
            y = yH + (mid - yH) * s
        else:
            s = (i - n_lo) / (rows - n_lo)
            y = mid + (yN - mid) * s
        e = ease(y) if callable(ease) else np.full_like(y, ease)
        # a neckline sits on the neck: the looseness fades to a snug layer over the last few cm
        # (outer layers keep a little more, so vest over shirt over skin never fight)
        snug = smooth(neck_y - 0.07, neck_y, y) * smooth(NECK_BLEND[b][0] - 0.05, NECK_BLEND[b][0], neck_y)   # (by height, so a deep V front stays loose; not for a low bodice top)
        e = e * (1 - snug) + (0.003 + 0.3 * e) * snug
        if flare is not None:
            e = e + flare(y)
        if fold and i == 0:
            e = e + fold * (0.5 + 0.5 * np.sin(th * 9.0))
        rings.append(torso_point(b, th, y, e))
        vs.append(i / rows)
    loft(p, rings, vs=vs)
    return p


# ------------------------------------------------------------------ arms
def arm_radii(b, y):
    """Bare arm half-widths (x, z) and centre offsets along y (bind pose, arm hanging)."""
    j = J[b]
    k = 1.0 if b == 'm' else 0.82
    t = (y - j['wrist']) / (j['sh_y'] - j['wrist'])      # 0 wrist .. 1 shoulder
    rx = np.interp(t, [-0.05, 0.0, 0.25, 0.42, 0.52, 0.62, 0.78, 0.92, 1.0, 1.05], [0.024, 0.026, 0.037, 0.042, 0.037, 0.040, 0.046, 0.054, 0.052, 0.040]) * k
    rz = np.interp(t, [-0.05, 0.0, 0.25, 0.42, 0.52, 0.62, 0.78, 0.92, 1.0, 1.05], [0.019, 0.021, 0.033, 0.040, 0.038, 0.044, 0.050, 0.054, 0.054, 0.042]) * k
    return rx, rz


def arm_point(b, side, th, y, ease=0.0):
    j = J[b]
    rx, rz = arm_radii(b, y)
    rx, rz = rx + ease, rz + ease
    t = (y - j['wrist']) / (j['sh_y'] - j['wrist'])
    a = np.abs(th)
    r = np.zeros_like(th)
    r += 0.008 * (1 if b == 'm' else 0.6) * gauss(th, 0.0, 0.6) * gauss(t, 0.78, 0.10)    # biceps (front)
    r += 0.006 * gauss(a, math.pi, 0.7) * gauss(t, 0.75, 0.12)                             # triceps
    r += 0.005 * gauss(th, -1.2 * side, 0.6) * gauss(t, 0.42, 0.1)                          # forearm swell (outer)
    s, c = np.sin(th), np.cos(th)
    x = -rx * s + r * -s
    z = -rz * c + r * -c
    cx = side * j['sh_x']
    # the forearm sits slightly forward and the hand turns in
    cz = np.interp(t, [0, 0.5, 1.0], [-0.008, -0.004, 0.004])
    return np.stack([cx + x, y, cz + z], axis=-1)


def arm_tube(b, side, name, region, slot, mat, y0, y1, ease=0.0, K=14, rows=10, cap_top=False, dome=False, flare_end=0.0, bones='arm'):
    """A sleeve or bare arm from y0 (bottom) to y1 (top). side +1 = right (+x)."""
    p = Part(name, region, slot, mat, bones + ('_r' if side > 0 else '_l'))
    us, th = _us(K)
    th = th * side   # mirror the parameter so both arms share a texture
    ys = np.linspace(y0, y1, rows + 1)
    rings = []
    for i, y in enumerate(ys):
        e = ease(y) if callable(ease) else ease
        if flare_end and i == 0:
            e += flare_end
        rings.append(arm_point(b, side, th, np.full_like(th, y), e))
    vs = list(np.linspace(0, 1, rows + 1))
    if dome:
        j = J[b]
        top = rings[-1]
        c = top[:-1].mean(axis=0)
        for k, (dy, sc) in enumerate([(0.012, 0.84), (0.022, 0.56), (0.027, 0.2)]):
            q = c + (top - c) * np.array([sc, 0, sc])
            q[:, 1] = y1 + dy
            rings.append(q)
            vs.append(1.0 + 0.05 * (k + 1))
        vs = list(np.array(vs) / vs[-1])
    loft(p, rings, vs=vs, cap1=dome or cap_top)
    return p


# ------------------------------------------------------------------ hands
def fist(b, side, K=8, lod=0):
    """A closed hand gripping a handle that runs along y through the grip point (the tools hang there).
    Palm block, four curled fingers in a stack, a thumb across the front. side +1 = right hand."""
    j = J[b]
    k = 1.0 if b == 'm' else 0.86
    p = Part('hand', 'hand_' + b, 'skin', 'skin', 'hand_' + ('r' if side > 0 else 'l'))
    gx, gy, gz = side * j['sh_x'], j['grip'], -0.012
    # palm: from the wrist down past the grip, on the outer side of the handle
    path = np.array([[gx + side * 0.012 * k, j['wrist'] + 0.02, gz + 0.004], [gx + side * 0.016 * k, j['wrist'] - 0.015, gz + 0.002],
                     [gx + side * 0.019 * k, gy, gz], [gx + side * 0.018 * k, gy - 0.032 * k, gz + 0.002]])
    tube(p, path, [(0.022 * k, 0.036 * k), (0.024 * k, 0.042 * k), (0.022 * k, 0.044 * k), (0.018 * k, 0.038 * k)], K=K, cap0=False,
         up=(side, 0, 0))
    if lod:
        # a mitten: the finger stack as one rounded block
        path = np.array([[gx, gy + 0.024 * k, gz - 0.02 * k], [gx - side * 0.004, gy - 0.006, gz - 0.026 * k], [gx - side * 0.004, gy - 0.03 * k, gz - 0.02 * k]])
        tube(p, path, [0.02 * k, 0.022 * k, 0.017 * k], K=K, up=(0, 0, -1))
        return p
    # fingers: each a curled tube around the handle, index at the top, little finger at the bottom
    for i, (dy, ln, rr) in enumerate([(0.022, 1.0, 0.0105), (0.006, 1.04, 0.0108), (-0.010, 0.98, 0.0102), (-0.025, 0.86, 0.0092)]):
        y = gy + dy * k
        R = 0.024 * k
        angs = np.radians(np.linspace(-40, 215 * ln, 6)) * 1.0
        pts = []
        for a in angs:
            # start at the knuckle on the outer-front, wrap round the front to the palm side
            x = gx + side * (R * math.cos(a) * 0.9 + 0.004)
            z = gz - R * math.sin(a) * 1.05
            pts.append([x, y - 0.002 * math.sin(a), z])
        pts = np.array(pts)
        tube(p, pts, [rr * k] * len(pts), K=5, up=(0, 1, 0))
    # thumb: from the base of the palm across the front of the fingers
    th = np.array([[gx + side * 0.004, gy + 0.03 * k, gz + 0.014], [gx - side * 0.010 * k, gy + 0.03 * k, gz - 0.008],
                   [gx - side * 0.014 * k, gy + 0.024 * k, gz - 0.026 * k], [gx - side * 0.002, gy + 0.02 * k, gz - 0.04 * k]])
    tube(p, th, [0.013 * k, 0.012 * k, 0.0105 * k, 0.009 * k], K=7, up=(0, 1, 0))
    return p


# ------------------------------------------------------------------ legs
def leg_radii(b, y):
    j = J[b]
    k = 1.0 if b == 'm' else 0.92
    t = (y - j['ankle']) / (j['hip_y'] - j['ankle'])      # 0 ankle .. 1 hip
    rx = np.interp(t, [0, 0.12, 0.30, 0.45, 0.50, 0.56, 0.75, 0.95, 1.1], [0.034, 0.038, 0.052, 0.046, 0.046, 0.054, 0.068, 0.082, 0.09]) * k
    rz = np.interp(t, [0, 0.12, 0.30, 0.45, 0.50, 0.56, 0.75, 0.95, 1.1], [0.036, 0.042, 0.058, 0.050, 0.052, 0.060, 0.072, 0.084, 0.09]) * k
    return rx, rz


def leg_point(b, side, th, y, ease=0.0):
    j = J[b]
    rx, rz = leg_radii(b, y)
    rx, rz = rx + ease, rz + ease
    t = (y - j['ankle']) / (j['hip_y'] - j['ankle'])
    r = np.zeros_like(th)
    r += 0.010 * gauss(np.abs(th), math.pi, 0.9) * gauss(t, 0.33, 0.1)       # calf
    r += 0.006 * gauss(th, 0.0, 0.5) * gauss(t, 0.5, 0.04)                     # knee cap
    r += 0.008 * gauss(th, 0.0, 0.8) * gauss(t, 0.75, 0.12)                    # quads
    s, c = np.sin(th), np.cos(th)
    x = -rx * s + r * -s
    z = -rz * c + r * -c
    cx = side * j['hip_x'] * np.interp(t, [0, 1], [1.02, 1.0])
    cz = np.interp(t, [0, 0.3, 0.5, 1.0], [0.004, 0.012, 0.0, 0.004])
    return np.stack([cx + x, y, cz + z], axis=-1)


def leg_tube(b, side, name, region, slot, mat, y0, y1, ease=0.0, K=16, rows=14, bones='leg'):
    p = Part(name, region, slot, mat, bones + ('_r' if side > 0 else '_l'))
    us, th = _us(K)
    th = th * side
    ys = np.linspace(y0, y1, rows + 1)
    rings = [leg_point(b, side, th, np.full_like(th, y), ease(y) if callable(ease) else ease) for y in ys]
    loft(p, rings, vs=np.linspace(0, 1, rows + 1))
    return p


def seat(b, name, region, slot, y0, y1, ease, K=28, rows=6):
    """The trousers' seat and fly: from the waist down to the crotch, closed underneath."""
    p = Part(name, region, slot, 'cloth', 'seat')
    us, th = _us(K)
    rings = []
    for i in range(rows + 1):
        y = y1 + (y0 - y1) * (i / rows)
        pt = torso_point(b, th, np.full_like(th, y), ease)
        # pinch toward the crotch at the bottom
        s = smooth(0.4, 1.0, i / rows)
        pt[:, 0] *= 1.0 - 0.35 * s * np.abs(np.cos(th)) ** 2
        rings.append(pt)
    rings = rings[::-1]
    loft(p, rings, vs=np.linspace(0, 1, rows + 1), cap0=True)
    return p


# ------------------------------------------------------------------ boots
def boot(b, side, lod=0):
    """A leather boot: shaft with a folded cuff, the foot with a rounded toe, a stacked sole and heel."""
    j = J[b]
    k = 1.0 if b == 'm' else 0.9
    cx = side * j['hip_x'] * 1.02
    parts = []
    K = 14 if not lod else 8
    sh = Part('boot_shaft', 'boot_shaft', 'none', 'leather', 'boot' + ('_r' if side > 0 else '_l'))
    us, th = _us(K)
    th = th * side
    top = 0.40 if b == 'm' else 0.39
    ys = np.array([0.075, 0.10, 0.13, 0.18, 0.24, 0.30, 0.35, top])
    rings = []
    for y in ys:
        q = leg_point(b, side, th, np.full_like(th, y), 0.010 + 0.006 * smooth(0.2, 0.4, y))
        rings.append(q)
    loft(sh, rings, vs=np.linspace(0, 1, len(ys)))
    parts.append(sh)
    # folded cuff (turned-down leather), a little flared
    cf = Part('boot_cuff', 'boot_cuff', 'none', 'leather', 'boot' + ('_r' if side > 0 else '_l'))
    rings = []
    for y, e in [(top - 0.07, 0.014), (top - 0.035, 0.017), (top + 0.005, 0.021), (top + 0.012, 0.012)]:
        rings.append(leg_point(b, side, th, np.full_like(th, y) + 0.008 * np.cos(th), e + 0.006 * smooth(0.2, 0.4, y)))
    loft(cf, rings, vs=[0, 0.4, 0.85, 1.0])
    parts.append(cf)
    # foot: vertical sections from heel to toe
    ft = Part('boot_foot', 'boot_foot', 'none', 'leather', 'foot' + ('_r' if side > 0 else '_l'))
    zs = np.array([0.075, 0.06, 0.03, -0.01, -0.05, -0.09, -0.12, -0.145, -0.162, -0.172]) * k
    hw = np.array([0.030, 0.038, 0.043, 0.045, 0.047, 0.048, 0.046, 0.040, 0.030, 0.016]) * k
    ht = np.array([0.085, 0.10, 0.11, 0.105, 0.085, 0.068, 0.058, 0.050, 0.042, 0.030]) * k
    Kf = 12 if not lod else 8
    a = np.linspace(0, TAU, Kf + 1)
    rings = []
    for z, w, h in zip(zs, hw, ht):
        yb = 0.024
        # flat bottom, rounded top: map the angle to a "D" section
        cyc = yb + h * 0.5
        ss, cc = np.sin(a), np.cos(a)
        x = cx + w * cc * side
        y = cyc + (h * 0.5) * np.where(ss > 0, np.abs(ss) ** 0.8, -np.abs(ss) ** 3.0)
        rings.append(np.stack([x, y, np.full_like(a, z)], axis=1))
    loft(ft, rings, vs=np.linspace(0, 1, len(zs)), cap0=True, cap1=True)
    parts.append(ft)
    # sole and heel: a slab a touch wider than the foot
    so = Part('boot_sole', 'boot_sole', 'none', 'leather', 'foot' + ('_r' if side > 0 else '_l'))
    zs2 = np.array([0.082, 0.07, 0.03, 0.0, -0.05, -0.10, -0.14, -0.165, -0.178]) * k
    hw2 = np.array([0.034, 0.040, 0.043, 0.044, 0.050, 0.051, 0.046, 0.034, 0.018]) * k
    th2 = np.array([0.034, 0.034, 0.034, 0.016, 0.016, 0.016, 0.016, 0.016, 0.014])
    rings = []
    for z, w, t in zip(zs2, hw2, th2):
        q = np.array([[cx - w * side, 0.0, z], [cx + w * side, 0.0, z], [cx + w * side, t + 0.012, z], [cx - w * side, t + 0.012, z], [cx - w * side, 0.0, z]])
        rings.append(q)
    loft(so, rings, vs=np.linspace(0, 1, len(zs2)), cap0=True, cap1=True)
    so.hard = True
    parts.append(so)
    # a strap with a buckle round the ankle
    if not lod:
        st = Part('boot_strap', 'strap', 'none', 'leather', 'boot' + ('_r' if side > 0 else '_l'))
        us2, th3 = _us(K)
        th3 = th3 * side
        rings = []
        for y, e in [(0.205, 0.016), (0.215, 0.019), (0.235, 0.019), (0.245, 0.016)]:
            rings.append(leg_point(b, side, th3, np.full_like(th3, y) - 0.03 * np.cos(th3), e + 0.002))
        loft(st, rings, vs=[0, 0.3, 0.7, 1.0])
        parts.append(st)
        bk = Part('boot_buckle', 'buckle', 'none', 'metal', 'boot' + ('_r' if side > 0 else '_l'))
        c = leg_point(b, side, np.array([side * -1.35]), np.array([0.21]), 0.024)[0]
        rbox(bk, c, (0.004, 0.011, 0.012), R=rot_y(side * -1.35))
        parts.append(bk)
    return parts


def rbox(p, c, half, R=None, uv=(0, 0, 1, 1)):
    """A small box (flat shaded) for buckles, rivets, pommels."""
    hx, hy, hz = half
    V = np.array([[x, y, z] for x in (-hx, hx) for y in (-hy, hy) for z in (-hz, hz)])
    if R is not None:
        V = V @ np.asarray(R).T
    V = V + np.asarray(c)
    quads = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    p.islands.append(p.n)
    P, UV, F = [], [], []
    u0, v0, u1, v1 = uv
    for q in quads:
        base = len(P)
        for i, idx in enumerate(q):
            P.append(V[idx])
            UV.append([(u0, v0), (u1, v0), (u1, v1), (u0, v1)][i])
        F += [(base, base + 1, base + 2), (base, base + 2, base + 3)]
    P = np.array(P)
    F = np.array(F)
    tri = P[F]
    nrm = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    out = tri.mean(axis=1) - np.asarray(c)
    flip = np.einsum('ij,ij->i', nrm, out) < 0
    F[flip] = F[flip][:, ::-1]
    p.add(P, UV, F)
    p.hard = True
    return p


def band(b, name, region, slot, mat, y0, y1, ease, thick=0.006, K=30, bones='torso', tilt=0.0):
    """A belt-like band round the torso: outer face, top and bottom edges (inner face hidden)."""
    p = Part(name, region, slot, mat, bones)
    us, th = _us(K)
    tl = tilt * np.cos(th)
    r_in_lo = torso_point(b, th, np.full_like(th, y0) + tl, ease)
    r_in_hi = torso_point(b, th, np.full_like(th, y1) + tl, ease)
    r_lo = torso_point(b, th, np.full_like(th, y0) + tl, ease + thick)
    r_hi = torso_point(b, th, np.full_like(th, y1) + tl, ease + thick)
    loft(p, [r_in_lo, r_lo, r_hi, r_in_hi], vs=[0, 0.12, 0.88, 1.0])
    # fix winding with the band centre line (top/bottom faces point up/down)
    P, F = p.positions(), p.faces()
    tri = P[F]
    nrm = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    mid = tri.mean(axis=1)
    yc = (y0 + y1) * 0.5
    cen = np.stack([np.zeros(len(mid)), np.full(len(mid), yc), np.zeros(len(mid))], axis=1)
    out = mid - cen
    out[:, 1] *= 6.0
    flip = np.einsum('ij,ij->i', nrm, out) < 0
    F[flip] = F[flip][:, ::-1]
    p.F = [F]
    return p
