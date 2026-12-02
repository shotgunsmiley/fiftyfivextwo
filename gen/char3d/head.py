"""Heads: an analytic surface S(theta, t) per body (theta 0 = facing -z, positive toward the character's
left; t = -0.7 at the neck root, 0 at the chin, 1 at the crown). The head mesh, ears, hair, beards and
helmets are all laid on this one surface, so they always fit.
"""
import math
import numpy as np
from geo import Part, TAU, gauss, smooth, angdiff, theta_of_u, loft

# t, half width, front depth, back depth, centre z, power, tilt (y per unit of -z: negative = front lower)
HEAD_TABLE = {
    'm': [(-0.70, .060, .058, .062, .016, 2.2, 0.00),
          (-0.42, .053, .050, .057, .018, 2.2, -0.04),
          (-0.18, .051, .043, .056, .024, 2.2, -0.15),
          (-0.04, .052, .047, .060, .020, 2.2, -0.40),
          (0.04, .050, .085, .064, .004, 2.3, -0.36),
          (0.12, .061, .091, .072, .000, 2.4, -0.26),
          (0.20, .071, .090, .080, -.002, 2.45, -0.18),
          (0.30, .079, .089, .088, -.003, 2.45, -0.10),
          (0.42, .084, .094, .096, -.003, 2.4, -0.03),
          (0.55, .087, .098, .103, -.002, 2.4, 0.0),
          (0.66, .089, .101, .106, 0.000, 2.35, 0.0),
          (0.76, .089, .100, .106, 0.001, 2.3, 0.0),
          (0.86, .083, .092, .100, 0.003, 2.2, 0.0),
          (0.93, .068, .075, .083, 0.005, 2.1, 0.0),
          (0.98, .040, .044, .050, 0.006, 2.0, 0.0),
          (1.00, .012, .012, .014, 0.006, 2.0, 0.0)],
}
# the female head: narrower jaw, softer chin, rounder cranium
HEAD_TABLE['f'] = [(-0.70, .044, .044, .050, .016, 2.2, 0.00),
                   (-0.42, .041, .040, .047, .018, 2.2, -0.04),
                   (-0.18, .040, .037, .047, .022, 2.2, -0.15),
                   (-0.04, .043, .042, .052, .018, 2.2, -0.38),
                   (0.04, .049, .068, .058, .004, 2.2, -0.48),
                   (0.12, .058, .076, .066, .000, 2.3, -0.34),
                   (0.20, .065, .082, .074, -.002, 2.3, -0.2),
                   (0.30, .070, .087, .082, -.003, 2.35, -0.09),
                   (0.42, .077, .091, .091, -.003, 2.35, -0.03),
                   (0.55, .082, .093, .099, -.002, 2.3, 0.0),
                   (0.66, .084, .095, .103, 0.000, 2.3, 0.0),
                   (0.76, .085, .095, .104, 0.001, 2.25, 0.0),
                   (0.86, .080, .090, .099, 0.003, 2.15, 0.0),
                   (0.93, .066, .074, .083, 0.005, 2.1, 0.0),
                   (0.98, .039, .044, .050, 0.006, 2.0, 0.0),
                   (1.00, .012, .012, .014, 0.006, 2.0, 0.0)]

# where the head sits (bind pose, metres): chin height, chin-to-crown height
HEAD_POS = {'m': (1.598, 0.236), 'f': (1.535, 0.222)}
HEAD_SCALE = {'m': 1.07, 'f': 1.08}     # a touch larger than life, so faces read from the game camera
# rings of the head mesh (t values) and the around-count per LOD
HEAD_T = [-0.70, -0.45, -0.24, -0.10, -0.03, 0.03, 0.08, 0.13, 0.18, 0.23, 0.27, 0.30, 0.325, 0.35, 0.38, 0.415, 0.45,
          0.49, 0.53, 0.57, 0.61, 0.645, 0.68, 0.72, 0.77, 0.83, 0.88, 0.925, 0.96, 0.985, 1.0]
HEAD_K = 28
DENSE = 0.55       # vertex packing toward the face
V_T, V_V = [-1.05, 0.0, 1.0], [0.0, 0.2, 1.0]   # t -> texture v (the face gets most of the height)


def _interp(tab, t, col):
    ts = np.array([r[0] for r in tab])
    vs = np.array([r[col] for r in tab])
    # monotone cubic-ish: use numpy interp on a finely resampled Catmull-Rom
    return np.interp(t, ts, vs)


def _cr_interp(tab, t, col):
    """Catmull-Rom through the table rows (smooth profile, no kinks between rows)."""
    ts = np.array([r[0] for r in tab])
    vs = np.array([r[col] for r in tab])
    t = np.atleast_1d(np.asarray(t, dtype=float))
    i = np.clip(np.searchsorted(ts, t) - 1, 0, len(ts) - 2)
    t0, t1 = ts[i], ts[i + 1]
    s = np.clip((t - t0) / (t1 - t0), 0, 1)
    p0 = vs[np.clip(i - 1, 0, len(vs) - 1)]
    p1 = vs[i]
    p2 = vs[i + 1]
    p3 = vs[np.clip(i + 2, 0, len(vs) - 1)]
    s2, s3 = s * s, s * s * s
    return 0.5 * ((2 * p1) + (-p0 + p2) * s + (2 * p0 - 5 * p1 + 4 * p2 - p3) * s2 + (-p0 + 3 * p1 - 3 * p2 + p3) * s3)


def bumps(b, th, t):
    """Facial landmarks as radial offsets (metres)."""
    th = np.asarray(th, dtype=float)
    t = np.asarray(t, dtype=float)
    a = np.abs(th)
    m = b == 'm'
    k = 1.0 if m else 0.72      # nose and brow strength
    r = np.zeros(np.broadcast(th, t).shape)
    # nose: bridge -> tip -> underside, narrow in theta
    nose_t = np.interp(t, [0.40, 0.43, 0.47, 0.52, 0.60, 0.68, 0.72], [0.0, 0.010, 0.029, 0.027, 0.018, 0.009, 0.0])
    nose_w = np.interp(t, [0.40, 0.47, 0.6, 0.72], [0.15, 0.15, 0.10, 0.12])
    r += k * nose_t * gauss(th, 0.0, nose_w)
    r += k * 0.008 * gauss(a, 0.19, 0.07) * gauss(t, 0.445, 0.035)            # nostril wings
    # eyes: a socket with the lid/eyeball swell inside it
    r += -0.017 * gauss(a, 0.42, 0.22) * gauss(t, 0.625, 0.05)
    r += 0.0065 * gauss(a, 0.43, 0.13) * gauss(t, 0.62, 0.028)
    # brow ridge and glabella
    r += (0.013 if m else 0.006) * gauss(a, 0.40, 0.30) * gauss(t, 0.705, 0.03)
    r += (0.004 if m else 0.002) * gauss(th, 0.0, 0.14) * gauss(t, 0.70, 0.04)
    # cheekbones, cheek hollow, temples
    r += (0.009 if m else 0.009) * gauss(a, 0.80, 0.30) * gauss(t, 0.54, 0.07)
    r += -0.004 * gauss(a, 0.78, 0.25) * gauss(t, 0.36, 0.06)
    r += -0.003 * gauss(a, 1.15, 0.25) * gauss(t, 0.73, 0.06)
    # mouth: upper lip, lower lip, the line between, the dent under the lip
    lip = 0.7 if m else 1.0
    r += lip * 0.0065 * gauss(th, 0.0, 0.33) * gauss(t, 0.352, 0.022)
    r += lip * 0.0065 * gauss(th, 0.0, 0.27) * gauss(t, 0.292, 0.02)
    r += -0.003 * gauss(th, 0.0, 0.42) * gauss(t, 0.322, 0.01)
    r += -0.002 * gauss(th, 0.0, 0.3) * gauss(t, 0.245, 0.025)
    r += -0.003 * gauss(a, 0.34, 0.06) * gauss(t, 0.32, 0.03)                  # mouth corners
    # chin: square on the men, a softer point on the women
    if m:
        r += 0.014 * gauss(a, 0.13, 0.2) * gauss(t, 0.11, 0.055)
    else:
        r += 0.0045 * gauss(th, 0.0, 0.32) * gauss(t, 0.12, 0.05)
    # jaw angle and the neck muscles
    r += (0.005 if m else 0.002) * gauss(a, 1.25, 0.25) * gauss(t, 0.16, 0.06)
    r += 0.004 * gauss(a, 0.55, 0.25) * gauss(t, -0.35, 0.18)                  # sternomastoid
    r += (0.006 if m else 0.002) * gauss(th, 0.0, 0.18) * gauss(t, -0.12, 0.05)  # adam's apple / throat
    return r


# Features (bumps, paint, hairlines, ears, beards) are placed in "feature t"; the skull profile and the
# height use "shape t". This map sets the facial proportions: eyes near the middle of the head, a
# lower face about a third of it, and a full forehead.
FEAT_T, SHAPE_T = [-2.0, 0.0, 0.13, 0.32, 0.44, 0.62, 0.72, 1.0], [-2.0, 0.0, 0.075, 0.18, 0.285, 0.48, 0.575, 1.0]


def shape_t(t):
    return np.interp(t, FEAT_T, SHAPE_T)


def surface(b, th, t, lift=0.0):
    """Points on the head (bind-pose world space) for arrays of theta and t; lift pushes outward
    along the surface normal direction in the ring plane (for hair, beards, helmets)."""
    th = np.asarray(th, dtype=float)
    t = np.asarray(t, dtype=float)
    tf = t
    t = shape_t(tf)
    tab = HEAD_TABLE[b]
    chin, H = HEAD_POS[b]
    W = _cr_interp(tab, t.ravel(), 1).reshape(t.shape)
    F = _cr_interp(tab, t.ravel(), 2).reshape(t.shape)
    Bk = _cr_interp(tab, t.ravel(), 3).reshape(t.shape)
    cz = _cr_interp(tab, t.ravel(), 4).reshape(t.shape)
    pw = _cr_interp(tab, t.ravel(), 5).reshape(t.shape)
    tilt = _cr_interp(tab, t.ravel(), 6).reshape(t.shape)
    s, c = np.sin(th), np.cos(th)
    e = 2.0 / pw
    sx = np.sign(s) * np.abs(s) ** e
    cz_ = np.sign(c) * np.abs(c) ** e
    depth = np.where(c > 0, F, Bk)
    # a narrower jaw toward the chin (front half only)
    jaw = np.interp(t, [-0.1, 0.0, 0.12, 0.25, 0.4], [0.0, 0.42, 0.30, 0.12, 0.0]) * (1.0 if b == 'm' else 1.15)
    xm = 1.0 - jaw * np.clip(c, 0, 1) ** 2
    x = -W * sx * xm
    z = -depth * cz_
    r = bumps(b, th, tf) + lift
    nx, nz = x / np.maximum(W, 1e-6) ** 2, z / np.maximum(depth, 1e-6) ** 2
    ln = np.sqrt(nx * nx + nz * nz) + 1e-9
    # near the crown the outward direction turns upward
    up = smooth(0.9, 1.0, t)
    x = x + r * nx / ln * (1 - up)
    z = z + r * nz / ln * (1 - up)
    k = HEAD_SCALE[b]
    y = chin + (t * H + tilt * (-z) + r * up) * k
    pts = np.stack([x * k, y, (cz + z) * k], axis=-1)
    if NECK_TORSO is not None and np.isscalar(lift) and lift == 0:
        # below the neck the skin becomes the chest and the tops of the shoulders (just under the
        # clothes), so open necklines show a neck growing out of a chest, not a tube in a hole
        lo, hi = NECK_TORSO[1][b]
        w = smooth(hi, lo, y)
        if np.any(w > 0):
            tp = NECK_TORSO[0](b, th + np.zeros_like(y), y)
            pts = pts + (tp - pts) * w[..., None]
    return pts


NECK_TORSO = None      # (fn(b, theta, y) -> torso skin points, blend heights); set by body.py


def theta_grid(K, dense=DENSE):
    us = np.linspace(0, 1, K + 1)
    return us, np.array([theta_of_u(u, dense) for u in us])


def build_head(b, K=HEAD_K, T=None):
    part = Part('head_' + b, 'face_' + b, 'skin', 'skin', 'head')
    T = HEAD_T if T is None else T
    us, th = theta_grid(K)
    rings = [surface(b, th, np.full_like(th, t)) for t in T]
    # v runs bottom (neck) to top; the face region gets most of the texture height
    vs = np.interp(T, V_T, V_V)
    loft(part, rings, vs=vs, cap1=True)
    return part


def build_ears(b, K=10):
    """Ears: a flattened shell on each side (C-shaped rim, a little cupped)."""
    parts = []
    chin, H = HEAD_POS[b]
    sc = 1.0 if b == 'm' else 0.9
    for side in (-1, 1):     # -1 = right (+x)? side multiplies theta; theta>0 = left
        p = Part('ear', 'ear_' + b, 'skin', 'skin', 'head')
        th0 = side * 1.57
        t0 = 0.54
        base = surface(b, np.array([th0]), np.array([t0]))[0]
        out = np.array([-math.sin(th0), 0.0, 0.0])
        out[0] = -1.0 if side > 0 else 1.0
        rings = []
        h, w = 0.027 * sc, 0.016 * sc
        prof = [(-0.006, 1.0, 0.0), (0.004, 1.0, 0.003), (0.009, 0.86, 0.005), (0.011, 0.5, 0.006)]
        for (d, s_, back) in prof:
            ang = np.linspace(0, TAU, K + 1)
            yy = np.sin(ang) * h * s_
            zz = np.cos(ang) * w * s_ * (1.0 - 0.25 * (np.sin(ang) < 0))
            # ears sit a little behind the jaw and lean back at the top
            zz = zz + 0.004 + back + 0.12 * yy
            pts = np.stack([np.full_like(ang, base[0] + out[0] * d), base[1] + yy, base[2] + zz], axis=1)
            rings.append(pts)
        loft(p, rings, cap1=True)
        parts.append(p)
    return parts
