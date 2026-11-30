"""fiftyfiveXtwo character kit (v2, 1.5 overhaul): sculpted low-poly adventurers in the 2004-2007 MMO style.
Original geometry. Body segments are hand-shaped lofts of irregular sections, Gouraud shaded with flat
colours; faces, hands, hair locks and trims are faceted pieces (flat normals) laid on top, so the planes
of a nose, a brow or a lock of hair catch the light. Rigid: one bone per segment, segments overlap at the
joints so no seams show.

Bodies: m / f. Tops: tee, long, vest, bodice. Legs: trousers, skirt. Hair: 8 styles. Face: 6 kinds (none, goatee, full beard, moustache, scar, freckles).
Models: kit{b}_pelvis_{legs} kit{b}_skirt_{f|b} kit{b}_torso_{top} kit{b}_uparm_{top}_{s} kit{b}_forearm_{top}_{s}
        kit{b}_thigh_{s} kit{b}_shin_{s} kit{b}_foot_{s} kit{b}_head kit_hair{n} kit_beard{n}, plus hero_pickaxe and hero_sword
Colour slots: skin hair shirt pants accent (player); skin_d and lip follow the skin tone at runtime;
parch (undershirt) leather (boots, belts) iron (bracers, buckles) eye_w iris mouth fixed.
The head is built from a table of hand-placed cross-sections (front of the face toward -z, neck at y=0);
features, hair and beards are placed on it by casting rays at the finished surface.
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
              waist=0.168, chest=0.235, shoulder=0.245, top=0.21, hipw=0.20, limb=1.0, bust=1.0, neck=0.052),
    'f': dict(HIP=0.93, THIGH=0.40, SHIN=0.39, UPARM=0.28, FOREARM=0.235, SH_X=0.19, SH_Y=0.385, NECK=0.5, HIPJ=0.092,
              waist=0.14, chest=0.19, shoulder=0.198, top=0.175, hipw=0.205, limb=0.86, bust=1.32, neck=0.043),
}


# ---------------------------------------------------------------------------------------- geometry helpers
def v_add(a, b): return (a[0] + b[0], a[1] + b[1], a[2] + b[2])
def v_sub(a, b): return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def v_mul(a, s): return (a[0] * s, a[1] * s, a[2] * s)
def v_lerp(a, b, t): return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)
def v_len(a): return math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2])
def v_norm(a):
    l = v_len(a) or 1.0
    return (a[0] / l, a[1] / l, a[2] / l)
def v_cross(a, b): return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
def v_dot(a, b): return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def ray(mesh, o, d):
    """Distance along d from o to the nearest triangle of mesh (Moller-Trumbore), or None."""
    best = None
    for (a, b, c, _col) in mesh.tris:
        e1, e2 = v_sub(b, a), v_sub(c, a)
        p = v_cross(d, e2)
        det = v_dot(e1, p)
        if abs(det) < 1e-12:
            continue
        inv = 1.0 / det
        s = v_sub(o, a)
        u = v_dot(s, p) * inv
        if u < -1e-6 or u > 1 + 1e-6:
            continue
        q = v_cross(s, e1)
        v = v_dot(d, q) * inv
        if v < -1e-6 or u + v > 1 + 1e-6:
            continue
        t = v_dot(e2, q) * inv
        if t > 0 and (best is None or t < best):
            best = t
    return best


class Surface:
    """Places things on a finished shell: front(x, y) is the z of the surface seen from the front (-z);
    at(x, y, lift) is that point brought lift toward the viewer."""
    def __init__(self, mesh):
        self.m, self.cache = mesh, {}

    def front(self, x, y):
        k = (round(x, 5), round(y, 5))
        if k not in self.cache:
            t = ray(self.m, (x, y, -1.0), (0, 0, 1))
            self.cache[k] = -1.0 + t if t is not None else 0.0
        return self.cache[k]

    def at(self, x, y, lift=0.0):
        return (x, y, self.front(x, y) - lift)


def facet(m, pts, col):
    """Fan a convex outline into triangles (one flat facet group)."""
    for i in range(1, len(pts) - 1):
        m.tri(pts[0], pts[i], pts[i + 1], col)


def decal_tri(m, F, a, b, c, col, n=3):
    """A triangle given as (x, y, lift) corners, subdivided and laid onto the surface F(x, y) -> z so it
    follows the curve of a chest or a back instead of cutting through it."""
    def q(i, j):
        x = a[0] + (b[0] - a[0]) * i / n + (c[0] - a[0]) * j / n
        y = a[1] + (b[1] - a[1]) * i / n + (c[1] - a[1]) * j / n
        l = a[2] + (b[2] - a[2]) * i / n + (c[2] - a[2]) * j / n
        return (x, y, F(x, y) - l)
    for i in range(n):
        for j in range(n - i):
            m.tri(q(i, j), q(i + 1, j), q(i, j + 1), col)
            if i + j < n - 1:
                m.tri(q(i + 1, j), q(i + 1, j + 1), q(i, j + 1), col)


def decal(m, F, poly, col, lift, n=2):
    """A convex outline [(x, y)] laid onto the surface F with a constant lift."""
    cx = sum(p[0] for p in poly) / len(poly)
    cy = sum(p[1] for p in poly) / len(poly)
    for i in range(len(poly)):
        p0, p1 = poly[i], poly[(i + 1) % len(poly)]
        decal_tri(m, F, (cx, cy, lift), (p0[0], p0[1], lift), (p1[0], p1[1], lift), col, n)


def strip(m, a_pts, b_pts, col):
    for i in range(len(a_pts) - 1):
        m.quad(a_pts[i], a_pts[i + 1], b_pts[i + 1], b_pts[i], col)


def prism(m, path, radii, col, sides=4, ph=0.0, cap_end=True, squash=(1.0, 1.0), up=(0.0, 1.0, 0.0)):
    """A faceted tube along a polyline (fingers, braids, locks, handles). radii per path point."""
    rings = []
    for i, p in enumerate(path):
        a = v_norm(v_sub(path[min(i + 1, len(path) - 1)], path[max(i - 1, 0)]))
        ref = up if abs(v_dot(a, up)) < 0.9 else (1.0, 0.0, 0.0)
        u = v_norm(v_cross(a, ref))
        v = v_cross(a, u)
        r = radii[i]
        rings.append([v_add(p, v_add(v_mul(u, r * squash[0] * math.cos(2 * math.pi * k / sides + ph)),
                                     v_mul(v, r * squash[1] * math.sin(2 * math.pi * k / sides + ph)))) for k in range(sides)])
    for i in range(len(rings) - 1):
        for k in range(sides):
            j = (k + 1) % sides
            m.quad(rings[i][k], rings[i][j], rings[i + 1][j], rings[i + 1][k], col)
    if cap_end:
        e = rings[-1]
        for k in range(1, sides - 1):
            m.tri(e[0], e[k], e[k + 1], col)
    return rings


def smooth01(e0, e1, x):
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return t * t * (3 - 2 * t)


# ---------------------------------------------------------------------------------------- the head
# Hand-placed cross-sections. Each row: (y, z of the front centre, right-half points front to back
# [(x, z) x5], z of the back centre). Mirrored to the left: 12 points a ring.
HEAD_UPPER = [
    (0.158, -0.104, [(0.042, -0.096), (0.084, -0.078), (0.099, -0.022), (0.1, 0.056), (0.07, 0.106)], 0.117),   # eye line: sockets set back
    (0.181, -0.112, [(0.046, -0.11), (0.084, -0.086), (0.098, -0.026), (0.1, 0.058), (0.07, 0.108)], 0.118),    # brow ridge
    (0.222, -0.104, [(0.045, -0.1), (0.08, -0.074), (0.093, -0.022), (0.093, 0.054), (0.066, 0.102)], 0.112),   # forehead
    (0.256, -0.077, [(0.041, -0.072), (0.066, -0.048), (0.075, -0.002), (0.073, 0.044), (0.052, 0.079)], 0.087),
    (0.278, -0.036, [(0.022, -0.034), (0.034, -0.02), (0.039, 0.006), (0.038, 0.03), (0.027, 0.046)], 0.052),
]
HEAD_LOWER = {
    # square jaw and chin, cheekbones that stand out under the eyes
    'm': [(-0.04, -0.036, [(0.024, -0.031), (0.041, -0.016), (0.048, 0.012), (0.043, 0.039), (0.025, 0.054)], 0.059),   # neck
          (0.034, -0.092, [(0.03, -0.09), (0.052, -0.064), (0.058, -0.022), (0.054, 0.024), (0.037, 0.05)], 0.056),    # under the jaw
          (0.062, -0.109, [(0.031, -0.106), (0.071, -0.068), (0.089, -0.012), (0.082, 0.044), (0.051, 0.074)], 0.08),  # chin and jaw corners
          (0.1, -0.114, [(0.034, -0.109), (0.077, -0.074), (0.094, -0.016), (0.093, 0.05), (0.061, 0.095)], 0.105),    # mouth
          (0.134, -0.112, [(0.04, -0.107), (0.089, -0.08), (0.1, -0.02), (0.099, 0.055), (0.069, 0.103)], 0.115)],     # cheekbones
    # narrower, softer jaw and a small rounded chin; the same cranium so every hat and hairstyle fits
    'f': [(-0.04, -0.032, [(0.021, -0.028), (0.036, -0.014), (0.042, 0.011), (0.038, 0.035), (0.022, 0.049)], 0.053),
          (0.04, -0.084, [(0.022, -0.082), (0.044, -0.06), (0.051, -0.02), (0.049, 0.024), (0.034, 0.048)], 0.054),
          (0.07, -0.101, [(0.025, -0.098), (0.06, -0.068), (0.077, -0.014), (0.076, 0.044), (0.049, 0.074)], 0.08),
          (0.102, -0.108, [(0.032, -0.104), (0.072, -0.074), (0.09, -0.017), (0.091, 0.05), (0.061, 0.095)], 0.105),
          (0.134, -0.109, [(0.038, -0.105), (0.086, -0.079), (0.099, -0.02), (0.099, 0.055), (0.069, 0.103)], 0.115)],
}
HEAD_TOP = (0.0, 0.287, 0.008)
HEAD_C = (0.0, 0.15, 0.005)     # centre the hair and beards are pushed out from


def head_rings(b):
    rings = []
    for (y, zf, half, zb) in HEAD_LOWER[b] + HEAD_UPPER:
        # front centre, right side front to back, back centre, left side back to front
        rings.append([(0.0, y, zf)] + [(x, y, z) for x, z in half] + [(0.0, y, zb)] + [(-x, y, z) for x, z in reversed(half)])
    return rings


def build_head_shell(Mesh, b):
    h = Mesh(smooth=True, wobble=False)
    R = head_rings(b)
    loft(h, [(r, 'skin') for r in R], cap_bot=False, cap_top=False)
    top = R[-1]
    for i in range(len(top)):
        j = (i + 1) % len(top)
        h.tri(top[j], top[i], HEAD_TOP, 'skin')
    return h


def face_features(Mesh, S, b):
    """Nose, eyes, lids, brows, mouth, lips and ears: faceted pieces on the head surface S."""
    f = Mesh(smooth=False, wobble=False)
    fem = b == 'f'
    # ---- nose: a wedge with a bridge, a rounded tip, wings and nostrils
    nl = 0.022 if fem else 0.032
    nw = 0.016 if fem else 0.02
    R = S.at(0.0, 0.17, -0.002)
    Bm = S.at(0.0, 0.142, 0.011 if fem else 0.015)
    T = S.at(0.0, 0.117 if fem else 0.114, nl)
    C = S.at(0.0, 0.1, 0.006)
    for sx in (-1, 1):
        Sd = S.at(sx * 0.014, 0.153, -0.001)
        Ts = S.at(sx * nw * 0.45, 0.112, nl - 0.006)
        W = S.at(sx * nw, 0.106, 0.006)
        Wb = S.at(sx * nw * 0.9, 0.122, 0.004)
        f.tri(R, Bm, Sd, 'skin')
        f.tri(Sd, Bm, Ts, 'skin')
        f.tri(Bm, T, Ts, 'skin')
        f.tri(Sd, Ts, Wb, 'skin')
        f.tri(Wb, Ts, W, 'skin')
        f.tri(T, C, Ts, 'skin')
        f.tri(Ts, C, W, 'skin_d')             # nostril
    # ---- eyes: almond whites, an iris, a dark upper lid and lash line, a soft lower lid
    ey = 0.157
    es = 1.12 if fem else 1.0
    for sx in (-1, 1):
        cx = sx * 0.04
        o = [(-0.0155, 0.0), (-0.0075, 0.0058), (0.0075, 0.006), (0.0168, 0.0014), (0.0085, -0.0042), (-0.0075, -0.004)]
        P = [S.at(cx + sx * dx * es, ey + dy * es, 0.0012) for dx, dy in o]
        facet(f, [S.at(cx, ey, 0.0012)] + P + [P[0]], 'eye_w')
        ir = [(0.0, 0.0062), (0.0066, 0.0028), (0.0066, -0.0032), (0.0, -0.0046), (-0.0066, -0.0032), (-0.0066, 0.0028)]
        facet(f, [S.at(cx - sx * 0.001 + sx * dx * es, ey + dy * es, 0.0022) for dx, dy in ir], 'iris')
        # upper lid + lashes: thicker toward the outer corner, a little flick on the women
        up = [P[0], P[1], P[2], P[3]]
        thick = [0.0012, 0.0024, 0.003, 0.0036 if not fem else 0.005]
        top = [(p[0] + (sx * 0.002 if i == 3 and fem else 0.0), p[1] + thick[i], p[2] - 0.0012) for i, p in enumerate(up)]
        strip(f, [(p[0], p[1], p[2] - 0.0012) for p in up], top, 'eye')
        # lid crease: a thin shaded fold above the eye
        crease = [S.at(cx + sx * dx * es, ey + 0.0115 * es + dy, 0.0006) for dx, dy in ((-0.014, -0.001), (-0.004, 0.0015), (0.008, 0.0015), (0.017, -0.002))]
        strip(f, crease, [(p[0], p[1] + 0.003, p[2] - 0.0004) for p in crease], 'skin_d')
        # lower lid line
        lo = [P[0], P[5], P[4], P[3]]
        strip(f, [(p[0], p[1] - 0.0016, p[2] - 0.0008) for p in lo], [(p[0], p[1], p[2] - 0.0008) for p in lo], 'skin_d')
    # ---- eyebrows (hair colour): stern and heavy on the men, finer and arched on the women
    for sx in (-1, 1):
        if fem:
            path = [(0.013, 0.177), (0.03, 0.184), (0.05, 0.1855), (0.068, 0.179)]
            th = [0.0045, 0.005, 0.004, 0.0018]
        else:
            path = [(0.012, 0.176), (0.03, 0.181), (0.05, 0.1835), (0.071, 0.178)]
            th = [0.0085, 0.0085, 0.0065, 0.003]
        lo = [S.at(sx * x, y - th[i] * 0.5, 0.0035) for i, (x, y) in enumerate(path)]
        hi = [S.at(sx * x, y + th[i] * 0.5, 0.0035) for i, (x, y) in enumerate(path)]
        strip(f, lo, hi, 'hair')
    # ---- mouth: a dark parting line, a defined upper lip and a fuller lower lip
    my = 0.083 if not fem else 0.086
    mw = 0.024 if not fem else 0.021
    line = [(-mw, my - 0.002), (-mw * 0.45, my + 0.0005), (0.0, my), (mw * 0.45, my + 0.0005), (mw, my - 0.002)]
    strip(f, [S.at(x, y - 0.0016, 0.003) for x, y in line], [S.at(x, y + 0.0016, 0.003) for x, y in line], 'mouth')
    # upper lip: cupid's bow
    ub = [(-mw, my - 0.0015), (-mw * 0.4, my + 0.0016), (0.0, my + 0.0016), (mw * 0.4, my + 0.0016), (mw, my - 0.0015)]
    ut = [(-mw * 0.9, my), (-mw * 0.38, my + (0.0075 if fem else 0.0055)), (0.0, my + (0.0058 if fem else 0.0045)),
          (mw * 0.38, my + (0.0075 if fem else 0.0055)), (mw * 0.9, my)]
    strip(f, [S.at(x, y, 0.0045 if abs(x) < mw * 0.5 else 0.003) for x, y in ub], [S.at(x, y, 0.0015) for x, y in ut], 'lip' if fem else 'skin_d')
    # lower lip
    lb = [(-mw * 0.85, my - 0.0018), (-mw * 0.35, my - 0.0016), (mw * 0.35, my - 0.0016), (mw * 0.85, my - 0.0018)]
    lt = [(-mw * 0.7, my - 0.006), (-mw * 0.3, my - (0.0105 if fem else 0.0085)), (mw * 0.3, my - (0.0105 if fem else 0.0085)), (mw * 0.7, my - 0.006)]
    strip(f, [S.at(x, y, 0.0062 if fem else 0.0055) for x, y in lb], [S.at(x, y, 0.002) for x, y in lt], 'lip' if fem else 'skin')
    # a shadow fold under the lower lip, and a chin cleft on the men
    sh = [(-mw * 0.55, my - 0.012), (0.0, my - 0.0135), (mw * 0.55, my - 0.012)]
    strip(f, [S.at(x, y, 0.001) for x, y in sh], [S.at(x, y + 0.0035, 0.0018) for x, y in sh], 'skin_d')
    if not fem:
        cy = 0.052
        f.tri(S.at(0.0, cy + 0.012, 0.001), S.at(-0.004, cy, 0.001), S.at(0.004, cy, 0.001), 'skin_d')
    # ---- ears: an outer rim, a shaded bowl, and a back so the ear stands off the head
    for sx in (-1, 1):
        def ep(x, y, z):
            return (sx * x, y, z)
        rim = [ep(0.0995, 0.165, 0.004), ep(0.108, 0.173, 0.021), ep(0.117, 0.16, 0.04), ep(0.116, 0.133, 0.041),
               ep(0.107, 0.112, 0.025), ep(0.099, 0.117, 0.006)]
        mid = ep(0.106, 0.141, 0.022)
        for i in range(len(rim)):
            f.tri(mid, rim[i], rim[(i + 1) % len(rim)], 'skin')
        facet(f, [ep(0.1085, 0.155, 0.02), ep(0.1125, 0.142, 0.033), ep(0.109, 0.127, 0.026), ep(0.1055, 0.134, 0.014)], 'skin_d')
        hb = [ep(0.094, 0.164, 0.032), ep(0.093, 0.13, 0.036)]
        f.tri(rim[1], rim[2], hb[0], 'skin')
        f.tri(rim[2], rim[3], hb[1], 'skin')
        f.tri(rim[2], hb[1], hb[0], 'skin')
        f.tri(rim[3], rim[4], hb[1], 'skin')
    return f


# ---------------------------------------------------------------------------------------- hair
class Scalp:
    """Samples the male head rings by column u (0..12, 0 = front centre, 3 = right side, 6 = back)
    and height y, so hair and beards grow as shells that follow the skull exactly."""
    def __init__(self, b='m'):
        self.R = head_rings(b)
        self.Y = [r[0][1] for r in self.R]

    def col(self, u, k):
        r = self.R[k]
        n = len(r)
        i = int(math.floor(u)) % n
        j = (i + 1) % n
        t = u - math.floor(u)
        a, b = r[i], r[j]
        p = v_lerp(a, b, t)
        # keep the ring round between its points: push out to the interpolated radius
        ca = (0.0, p[1], HEAD_C[2])
        ra, rb = v_len(v_sub(a, ca)), v_len(v_sub(b, ca))
        d = v_sub(p, ca)
        l = v_len(d) or 1.0
        return v_add(ca, v_mul(d, (ra + (rb - ra) * t) / l))

    def at(self, u, y):
        Y = self.Y
        if y >= Y[-1]:
            t = min(1.0, (y - Y[-1]) / (HEAD_TOP[1] - Y[-1]))
            return v_lerp(self.col(u, len(Y) - 1), HEAD_TOP, t)
        if y <= Y[0]:
            p = self.col(u, 0)
            return (p[0], y, p[2])
        for k in range(len(Y) - 1):
            if Y[k] <= y <= Y[k + 1]:
                t = (y - Y[k]) / (Y[k + 1] - Y[k])
                return v_lerp(self.col(u, k), self.col(u, k + 1), t)

    def out(self, p, d):
        """Push a surface point outward by d (away from the head's centre, flattened vertically)."""
        v = v_sub(p, HEAD_C)
        v = (v[0], v[1] * 0.55, v[2])
        return v_add(p, v_mul(v_norm(v), d))


def phi(u):
    """Column u -> angle in degrees, 0 front, 90 right, 180 back, -90 left."""
    a = (u % 12) * 30.0
    return a - 360.0 if a > 180.0 else a


def hair_shell(Mesh, SC, bottom, thick, ridge=0.006, lock=0.02, cols=24, rows=(0.0, 0.18, 0.4, 0.62, 0.82, 1.0),
               hold=0.13, flare=0.12, sweep=0.0, part=False, col='hair', top=0.283):
    """A faceted hair shell. bottom(phi) -> y of the hairline in that column; below `hold` the hair
    falls straight with a little flare instead of following the face in. Odd columns stand proud
    (ridge) and end in a pointed lock (lock), so the edge reads as cut clumps; sweep shifts the lock
    tips sideways (a swept fringe); part dents the centre front column (a parting)."""
    m = Mesh(smooth=False, wobble=False)
    us = [i * 12.0 / cols for i in range(cols + 1)]
    grid = []
    for ci, u in enumerate(us):
        a = phi(u)
        odd = ci % 2 == 1
        tip = bottom(a) - (lock if odd else 0.0)
        th0 = (thick(a) if callable(thick) else thick) + (ridge if odd else 0.0)
        colpts = []
        for t in rows:
            y = tip + (top - tip) * t
            uu = u + (sweep * (1.0 - t) ** 2 if odd else 0.0)
            yy = max(y, hold)
            th = th0 * (0.55 if part and abs(a) < 8 and t > 0.3 else 1.0) * (0.85 if t == 0.0 else 1.0)
            p = SC.out(SC.at(uu, yy), th)
            if y < yy:                      # hangs below the hold line: straight down, flaring out
                drop = yy - y
                p = SC.out((p[0], y, p[2]), drop * flare)
                p = (p[0], y, p[2] + drop * 0.05)
            colpts.append(p)
        if tip >= hold:                     # fold the edge back to the scalp so it never floats
            colpts = [SC.out(SC.at(u, tip + 0.006), 0.0015)] + colpts
        else:
            f = colpts[0]
            colpts = [(f[0] * 0.94, f[1] + 0.006, f[2] * 0.94 + 0.003)] + colpts
        grid.append(colpts)
    for ci in range(len(grid) - 1):
        a, b = grid[ci], grid[ci + 1]
        for r in range(len(a) - 1):
            m.quad(a[r], b[r], b[r + 1], a[r + 1], col)
    return m


def hairline(front, temple, side, back):
    """Hairline height: front centre, temple corner, in front of the ear, back of the neck."""
    def f(a):
        x = abs(a)
        if x < 45:
            return front + (temple - front) * smooth01(0, 45, x)
        if x < 95:
            return temple + (side - temple) * smooth01(45, 95, x)
        return side + (back - side) * smooth01(95, 150, x)
    return f


def build_hair(Mesh, M):
    SC = Scalp('m')
    H = {}
    # 0 swept fringe: a heavy fringe swept to one side, cut sideburns, a choppy nape
    H[0] = hair_shell(Mesh, SC, hairline(0.198, 0.19, 0.15, 0.075), 0.014, ridge=0.007, lock=0.026, sweep=-0.55, hold=0.07)
    H[1] = Mesh()                                                                      # bald
    # 2 short crop: tight to the skull, a straight hairline
    H[2] = hair_shell(Mesh, SC, hairline(0.226, 0.214, 0.165, 0.09), 0.008, ridge=0.004, lock=0.008, hold=0.07)
    # 3 long hair: centre parting, frames the face and falls past the shoulders
    def hl_long(a):
        x = abs(a)
        if x < 50:
            return 0.222 - 0.035 * smooth01(0, 50, x)
        if x < 80:
            return 0.187 + (-0.13 - 0.187) * smooth01(50, 80, x)
        return -0.13 - 0.07 * smooth01(80, 160, x)
    H[3] = hair_shell(Mesh, SC, hl_long, 0.016, ridge=0.008, lock=0.035, part=True, hold=0.125, flare=0.16,
                      rows=(0.0, 0.12, 0.25, 0.4, 0.55, 0.7, 0.85, 1.0))
    # 4 ponytail: swept back and tied at the crown, a long faceted tail
    m = hair_shell(Mesh, SC, hairline(0.224, 0.205, 0.16, 0.1), 0.011, ridge=0.005, lock=0.01, hold=0.07)
    prism(m, [(0.0, 0.232, 0.1), (0.0, 0.212, 0.128)], [0.03, 0.03], 'accent', sides=6, cap_end=False)
    tail = [(0.0, 0.215, 0.118), (0.0, 0.17, 0.158), (0.0, 0.08, 0.172), (0.0, -0.03, 0.165), (0.0, -0.13, 0.15), (0.0, -0.21, 0.14)]
    prism(m, tail, [0.032, 0.042, 0.04, 0.032, 0.02, 0.003], 'hair', sides=6, ph=0.3, cap_end=False)
    for k, (dx, dz) in enumerate(((0.025, 0.01), (-0.022, 0.012), (0.004, 0.03))):     # locks peel off the tail
        prism(m, [(0.0, 0.0 - k * 0.05, 0.168), (dx, -0.12 - k * 0.04, 0.16 + dz), (dx * 1.4, -0.19 - k * 0.03, 0.15 + dz)], [0.016, 0.011, 0.002], 'hair', sides=4, cap_end=False)
    H[4] = m
    # 5 bun on top of the head
    m = hair_shell(Mesh, SC, hairline(0.224, 0.205, 0.16, 0.1), 0.011, ridge=0.005, lock=0.01, hold=0.07)
    m.ellipsoid(0, 0.3, 0.055, 0.058, 0.046, 0.056, 'hair', seg=8, rings=5, noise=0.12, seed=5)
    prism(m, [(0.0, 0.268, 0.046), (0.0, 0.282, 0.05)], [0.045, 0.047], 'accent', sides=8, cap_end=False)
    H[5] = m
    # 6 mohawk: a crest of tall spiked clumps, the sides shaved to stubble
    m = hair_shell(Mesh, SC, hairline(0.235, 0.215, 0.17, 0.11), 0.0025, ridge=0.0, lock=0.0, hold=0.07)
    mid = [SC.at(0.0, 0.222), SC.at(0.0, 0.256), SC.at(0.0, 0.278), HEAD_TOP, SC.at(6.0, 0.278), SC.at(6.0, 0.256),
           SC.at(6.0, 0.222), SC.at(6.0, 0.181), SC.at(6.0, 0.158), SC.at(6.0, 0.134)]
    for k in range(len(mid) - 1):
        a, c = mid[k], mid[k + 1]
        n = v_norm(v_sub(v_lerp(a, c, 0.5), HEAD_C))
        h = 0.085 - 0.006 * abs(k - 3)
        tip = v_add(v_lerp(a, c, 0.75), v_add(v_mul(n, h), (0.0, 0.0, 0.03)))
        for sx in (-1, 1):
            m.tri((sx * 0.016, a[1], a[2]), (sx * 0.016, c[1], c[2]), tip, 'hair')
        m.tri((-0.016, a[1], a[2]), (0.016, a[1], a[2]), tip, 'hair')
    H[6] = m
    # 7 long braid down the back
    m = hair_shell(Mesh, SC, hairline(0.222, 0.205, 0.16, 0.085), 0.012, ridge=0.006, lock=0.012, hold=0.07)
    y, z = 0.1, 0.14
    for i in range(7):
        w = 0.034 - i * 0.002
        c0, c1 = (0.0, y, z), (0.0, y - 0.07, z + 0.005)
        for sx in (-1, 1):            # two interlocking lozenges per link
            ctr = v_lerp(c0, c1, 0.5)
            ctr = (sx * 0.008 * (1 if i % 2 else -1), ctr[1], ctr[2])
            prism(m, [v_add(c0, (sx * 0.006, 0, 0)), ctr, v_add(c1, (-sx * 0.006, 0, 0))], [0.006, w * 0.62, 0.006], 'hair', sides=4, ph=0.785, cap_end=False)
        y, z = y - 0.065, z + 0.005
    prism(m, [(0.0, y + 0.01, z), (0.0, y - 0.01, z)], [0.022, 0.022], 'accent', sides=6, cap_end=True)
    prism(m, [(0.0, y - 0.01, z), (0.0, y - 0.06, z + 0.006)], [0.02, 0.004], 'hair', sides=5, cap_end=False)
    H[7] = m
    for n, m in H.items():
        M['kit_hair%d' % n] = m
    return SC


def build_beards(Mesh, M, SC, S):
    """0 none, 1 goatee, 2 full beard, 3 moustache, 4 scar, 5 freckles. S = the male head surface."""
    B0 = {0: Mesh()}
    def moustache(m):
        # two drooping wedges from under the nose, combed out to the mouth corners, cut ends below
        for sx in (-1, 1):
            path = [(0.0, 0.098), (sx * 0.014, 0.096), (sx * 0.03, 0.09), (sx * 0.042, 0.078), (sx * 0.048, 0.064)]
            top = [S.at(x, y, 0.004) for x, y in path]
            bot = [S.at(x * 1.02, y - 0.012 + (0.004 if i == len(path) - 1 else 0.0), 0.011 - 0.002 * i) for i, (x, y) in enumerate(path)]
            strip(m, top, bot, 'hair')
            for i in range(1, len(path) - 1):
                a, b = bot[i], bot[i + 1]
                c = v_lerp(a, b, 0.5)
                m.tri(a, b, (c[0], c[1] - 0.005, c[2] - 0.001), 'hair')
    def chin_block(m, half, top_y, bottom_y, lift):
        """A beard block over the chin: half width, from top_y down past the chin."""
        xs = [-half, -half * 0.5, 0.0, half * 0.5, half]
        tops = [S.at(x, top_y - 0.004 * abs(x) / half, 0.004) for x in xs]
        mids = [S.at(x * 0.92, 0.05, lift) for x in xs]
        bots = [(x * 0.6, bottom_y + 0.02 * (abs(x) / half), S.front(x * 0.5, 0.04) - lift * 1.1) for x in xs]
        strip(m, tops, mids, 'hair')
        strip(m, mids, bots, 'hair')
        for i in range(len(xs) - 1):           # pointed clumps under the chin
            a, b = bots[i], bots[i + 1]
            c = v_lerp(a, b, 0.5)
            m.tri(a, b, (c[0], c[1] - 0.014, c[2] + 0.004), 'hair')
        strip(m, bots, [(x * 0.62, 0.03, -0.01) for x in xs], 'hair')     # underside back to the jaw
    # 1 goatee: chin tuft and moustache
    m = Mesh(smooth=False, wobble=False)
    chin_block(m, 0.022, 0.072, 0.0, 0.009)
    moustache(m)
    B0[1] = m
    # 2 full beard: a faceted shell over jaw and cheeks, joined to the sideburns, mouth left clear
    def beard_top(a):
        x = abs(a)
        if x < 22:
            return 0.07
        if x < 70:
            return 0.07 + (0.112 - 0.07) * smooth01(22, 70, x)
        return 0.112 + (0.158 - 0.112) * smooth01(70, 100, x)
    m = Mesh(smooth=False, wobble=False)
    cols = 16
    grid = []
    for ci in range(cols + 1):
        u = (-3.3 + 6.6 * ci / cols) % 12
        a = phi(u)
        odd = ci % 2 == 1
        yt = beard_top(a)
        front = max(0.0, 1.0 - abs(a) / 90.0)
        yb = 0.034 - 0.07 * front ** 1.5 - (0.014 if odd else 0.0)
        th = 0.011 + (0.005 if odd else 0.0)
        pts = []
        for t in (1.0, 0.7, 0.4, 0.15, 0.0):
            y = yb + (yt - yb) * t
            p = SC.out(SC.at(u, max(y, 0.04)), th * (0.55 if t == 1.0 else 1.0))
            if y < 0.04:
                p = (p[0] * (1 - (0.04 - y) * 2.5), y, p[2] - (0.04 - y) * 0.35 * front)
            pts.append(p)
        grid.append(pts)
    for ci in range(len(grid) - 1):
        a, b = grid[ci], grid[ci + 1]
        for r in range(len(a) - 1):
            m.quad(a[r], b[r], b[r + 1], a[r + 1], 'hair')
        m.quad(a[-1], b[-1], (b[-1][0] * 0.55, 0.03, 0.012), (a[-1][0] * 0.55, 0.03, 0.012), 'hair')   # underside to the neck
    moustache(m)
    B0[2] = m
    # 3 moustache alone
    m = Mesh(smooth=False, wobble=False)
    moustache(m)
    B0[3] = m
    # 4 scar across the left eye: a raised, darker seam with stitch marks
    m = Mesh(smooth=False, wobble=False)
    path = [(0.026, 0.2), (0.038, 0.176), (0.05, 0.145), (0.06, 0.118)]
    strip(m, [S.at(x - 0.0035, y, 0.0045) for x, y in path], [S.at(x + 0.0035, y, 0.0045) for x, y in path], 'skin_d')
    for (x, y) in ((0.032, 0.188), (0.044, 0.161), (0.055, 0.132)):
        m.quad(S.at(x - 0.008, y + 0.003, 0.005), S.at(x + 0.008, y - 0.003, 0.005), S.at(x + 0.008, y - 0.0005, 0.005), S.at(x - 0.008, y + 0.0055, 0.005), 'banner')
    B0[4] = m
    # 5 freckles over the nose and cheeks
    m = Mesh(smooth=False, wobble=False)
    for (x, y) in ((-0.052, 0.126), (-0.037, 0.118), (-0.064, 0.114), (-0.046, 0.108), (0.052, 0.126), (0.037, 0.118),
                   (0.064, 0.114), (0.046, 0.108), (-0.016, 0.135), (0.016, 0.135)):
        r = 0.0032
        facet(m, [S.at(x + r * math.cos(a), y + r * math.sin(a), 0.0045) for a in (0.3, 1.9, 3.5, 5.1)], 'skin_d')
    B0[5] = m
    for n, m in B0.items():
        M['kit_beard%d' % n] = m


# ---------------------------------------------------------------------------------------- hands and feet
def hand(m, sx, y0, L):
    """A closed fist round a grip that runs along the forearm (the tool's handle), at (0, y0-0.06, -0.012).
    Back of the hand faces out (+sx), fingers wrap round the front, the thumb locks over them."""
    k = L ** 0.5
    loft(m, [(sec(y0 + 0.012, 0.027 * k, 0.03 * k, n=6, dx=sx * 0.004), 'skin'),
             (sec(y0 - 0.025, 0.031 * k, 0.042 * k, n=6, dx=sx * 0.006, dz=-0.004), 'skin'),
             (sec(y0 - 0.06, 0.03 * k, 0.045 * k, n=6, dx=sx * 0.007, dz=-0.006), 'skin'),
             (sec(y0 - 0.092, 0.02 * k, 0.032 * k, n=6, dx=sx * 0.004, dz=-0.004), 'skin')], cap_top=False)
    gz = -0.012
    for i in range(4):                 # four curled fingers, index at the top
        y = y0 - 0.034 - i * 0.0165 * k
        rf = 0.026 * k
        span = 175 if i < 3 else 150
        pts = []
        for d in (0, 70, 125, span):
            a = math.radians(d)
            pts.append((sx * (0.006 + rf * math.cos(a)), y - 0.002 * (d / 175.0), gz - rf * math.sin(a) * 1.05))
        prism(m, pts, [0.0092 * k, 0.0088 * k, 0.0082 * k, 0.0068 * k], 'skin', sides=4, ph=0.785, up=(0, 0, 1))
    # thumb: from the base of the palm, over the index and middle fingers
    tb = [(-sx * 0.012, y0 - 0.012, -0.026 * k), (-sx * 0.02, y0 - 0.03, -0.048 * k), (-sx * 0.006, y0 - 0.046, -0.06 * k), (sx * 0.01, y0 - 0.05, -0.054 * k)]
    prism(m, tb, [0.012 * k, 0.01 * k, 0.0085 * k, 0.007 * k], 'skin', sides=5, ph=0.3)


def boot(m, b):
    """A rounded leather boot with a welted sole, a heel block, a toe cap and laces. Sole at y -0.09 (the
    animation's ground contact), heel back at z 0.07, ball of the foot at z -0.08."""
    fk = 1.0 if b == 'm' else 0.88
    sole = -0.09
    S = [(0.072, 0.044, -0.005), (0.04, 0.05, 0.0), (-0.02, 0.054, -0.028), (-0.075, 0.058, -0.048), (-0.125, 0.052, -0.058),
         (-0.158, 0.038, -0.064), (-0.172, 0.018, -0.07)]          # (z, half width, top height)
    rings = []
    for z, w, top in S:
        w *= fk
        z *= fk
        bot = sole + 0.018
        rings.append([(-w, bot, z), (w, bot, z), (w * 1.02, (bot + top) * 0.5, z), (w * 0.72, top, z), (-w * 0.72, top, z), (-w * 1.02, (bot + top) * 0.5, z)])
    for k in range(len(rings) - 1):
        lo, hi = rings[k], rings[k + 1]
        for i in range(6):
            j = (i + 1) % 6
            m.quad(lo[i], lo[j], hi[j], hi[i], 'leather')
    facet(m, list(reversed(rings[-1])), 'leather')
    facet(m, rings[0], 'leather')
    # sole and welt: a darker slab a little wider than the boot, and a heel block under the back
    out = [(r[1][0] * 1.12, sole + 0.019, r[1][2]) for r in rings]
    out_r = [(-x, y, z) for (x, y, z) in out]
    lo_l = [(x, sole + 0.004, z) for (x, y, z) in out]
    lo_r = [(-x, y, z) for (x, y, z) in lo_l]
    strip(m, out, lo_l, 'boots')
    strip(m, lo_r, out_r, 'boots')
    strip(m, lo_l, lo_r, 'boots')
    strip(m, out_r, out, 'boots')
    m.quad(out[0], out_r[0], lo_r[0], lo_l[0], 'boots')
    m.quad(out[-1], lo_l[-1], lo_r[-1], out_r[-1], 'boots')
    m.box(0.0, sole + 0.004, 0.052 * fk, 0.088 * fk, 0.02, 0.05 * fk, 'boots')
    # toe cap seam and laces over the instep
    c0 = rings[3][3]
    m.quad(c0, (-c0[0], c0[1], c0[2]), (-c0[0], c0[1] + 0.004, c0[2] + 0.008), (c0[0], c0[1] + 0.004, c0[2] + 0.008), 'boots')
    for i in range(3):
        z = (0.01 - i * 0.028) * fk
        y = -0.004 - i * 0.012
        m.quad((-0.03 * fk, y + 0.004, z - 0.004), (0.03 * fk, y + 0.004, z + 0.004), (0.03 * fk, y + 0.008, z + 0.0), (-0.03 * fk, y + 0.008, z - 0.008), 'parch')


# ---------------------------------------------------------------------------------------- build
def build(Mesh, M):
    rigs = {}
    S_m = None
    for b, B in BODY.items():
        L = B['limb']
        # ------------------------------------------------ pelvis: trousers seat with a real belt, or a long skirt
        dip = lambda x, z: -0.03 * max(0.0, -z / 0.12) * (1 - abs(x) / 0.2)
        hw = B['hipw']
        PN = dict(n=10, ph=math.pi / 10)
        def pelvis_rings():
            return [(sec(-0.13, 0.07, 0.08, **PN), 'pants'), (sec(-0.07, hw, 0.125, **PN), 'pants'),
                    (sec(0.0, hw - 0.004, 0.121, **PN), 'pants'), (sec(0.06, hw - 0.016, 0.116, yf=dip, **PN), 'pants'),
                    (sec(0.066, hw - 0.004, 0.125, yf=dip, **PN), 'accent'), (sec(0.114, hw - 0.012, 0.121, yf=dip, **PN), 'accent'),
                    (sec(0.122, hw - 0.026, 0.112, yf=dip, **PN), 'accent')]
        def belt_bits(m, F):
            # buckle: a metal frame, a dark centre and the tongue through it
            by = 0.065
            z = F(0.0, by) - 0.003
            m.quad((-0.026, by - 0.022, z), (0.026, by - 0.022, z), (0.026, by + 0.022, z), (-0.026, by + 0.022, z), 'iron')
            m.quad((-0.016, by - 0.013, z - 0.002), (0.016, by - 0.013, z - 0.002), (0.016, by + 0.013, z - 0.002), (-0.016, by + 0.013, z - 0.002), 'leather')
            m.quad((-0.003, by - 0.016, z - 0.003), (0.003, by - 0.016, z - 0.003), (0.003, by + 0.016, z - 0.003), (-0.003, by + 0.016, z - 0.003), 'iron')
            # a pouch on the right hip: body, flap and a stud
            px, pz = hw * 0.82, -0.045
            m.box(px + 0.016, 0.03, pz, 0.03, 0.075, 0.07, 'leather')
            m.box(px + 0.018, 0.062, pz, 0.035, 0.026, 0.074, 'boots')
            m.box(px + 0.036, 0.05, pz, 0.004, 0.01, 0.01, 'iron')
        p = Mesh(smooth=True, wobble=False)
        loft(p, pelvis_rings())
        ref = Mesh(smooth=True, wobble=False)
        loft(ref, pelvis_rings())
        bb = Mesh(smooth=False, wobble=False)
        belt_bits(bb, Surface(ref).front)
        p.add(bb)
        M['kit%s_pelvis_trousers' % b] = p
        # long skirt: the waist band rides on the pelvis; below the hips it splits into a front and a
        # back panel that swing with the legs (pivot at the hip joints, 0.06 below the pelvis origin)
        def skirt_top():
            return [(sec(-0.1, hw + 0.02, 0.14, n=10), 'pants'), (sec(0.06, hw - 0.012, 0.122, n=10, yf=dip), 'pants'),
                    (sec(0.066, hw - 0.004, 0.128, n=10, yf=dip), 'accent'), (sec(0.114, hw - 0.012, 0.122, n=10, yf=dip), 'accent'),
                    (sec(0.122, hw - 0.025, 0.115, n=10, yf=dip), 'accent')]
        sk = Mesh(smooth=True, wobble=False)
        loft(sk, skirt_top(), cap_bot=False)
        ref = Mesh(smooth=True, wobble=False)
        loft(ref, skirt_top(), cap_bot=False)
        bb = Mesh(smooth=False, wobble=False)
        belt_bits(bb, Surface(ref).front)
        sk.add(bb)
        def pleat(y, w, d, amt):
            # fold ridges: alternate points pushed out so the cloth hangs in pleats
            return [(x * (1 + (amt if i % 2 else -amt * 0.3)), yy, z * (1 + (amt if i % 2 else -amt * 0.3))) for i, (x, yy, z) in enumerate(sec(y, w, d, n=20))]
        low = Mesh(smooth=True, wobble=False)
        loft(low, [(pleat(-0.86, 0.30, 0.25, 0.07), 'pants'), (pleat(-0.5, 0.26, 0.2, 0.05), 'pants'), (sec(-0.06, hw + 0.025, 0.142, n=20), 'pants')],
             cap_bot=False, cap_top=False)
        loft(low, [(pleat(-0.862, 0.302, 0.252, 0.07), 'accent'), (pleat(-0.81, 0.29, 0.24, 0.07), 'accent')], cap_bot=False, cap_top=False)
        for half, keep in (('f', lambda z: z < 0.0), ('b', lambda z: z >= 0.0)):
            pm = Mesh(smooth=True, wobble=False)
            for (ta, tb, tc, col) in low.tris:
                if keep((ta[2] + tb[2] + tc[2]) / 3.0):
                    pm.tris.append(tuple((x, y + 0.06, z) for (x, y, z) in (ta, tb, tc)) + (col,))
            M['kit%s_skirt_%s' % (b, half)] = pm
        M['kit%s_pelvis_skirt' % b] = sk

        # ------------------------------------------------ torso variants
        TN = dict(n=10, ph=math.pi / 10)
        bust = B['bust']
        slope = lambda x, z: -0.115 * (abs(x) / B['top']) ** 1.35
        nslope = lambda x, z: -0.03 * (abs(x) / (B['neck'] + 0.03)) ** 1.4
        def torso(base='shirt'):
            t = Mesh(smooth=True, wobble=False)
            loft(t, [(sec(0.0, B['waist'], 0.11, **TN), base),
                     (sec(0.03, B['waist'] + 0.012, 0.12, **TN), base),                         # shirt bloused over the belt
                     (sec(0.065, B['waist'] + 0.002, 0.113, **TN), base),
                     (sec(0.14, B['waist'] + 0.012, 0.116, **TN), base),
                     (sec(0.215, B['chest'] * 0.93, 0.124, front=1.02 * bust, **TN), base),
                     (sec(0.285, B['chest'] * 0.97, 0.132, front=1.1 * bust, **TN), base),           # chest / bust
                     (sec(0.36, B['shoulder'] * 0.97, 0.128, front=1.05 * (1 + (bust - 1) * 0.4), **TN), base),
                     (sec(0.405, B['shoulder'] * 0.95, 0.12, **TN), base),
                     (sec(0.44, B['top'] * 1.02, 0.108, yf=lambda x, z: slope(x, z) * 0.55, **TN), base),
                     (sec(0.468, B['top'] * 0.9, 0.096, yf=slope, **TN), base),
                     (sec(0.49, B['neck'] + 0.03, 0.068, yf=nslope, dz=0.004, **TN), 'skin'),
                     (sec(0.535, B['neck'], B['neck'] * 0.98, dz=0.008, **TN), 'skin'),
                     (sec(0.6, B['neck'] * 0.96, B['neck'] * 0.94, dz=0.012, **TN), 'skin')], cap_bot=False)
            return t
        F = Surface(torso()).front
        def collar_band(t, col, h=0.026, grow=0.012):
            """A crew collar standing off the neck."""
            n0, n1 = B['neck'] + 0.03 + grow, B['neck'] + 0.022 + grow
            c = Mesh(smooth=False, wobble=False)
            loft(c, [(sec(0.466, n0 + 0.006, 0.076 + grow, yf=nslope, dz=0.004, **TN), col), (sec(0.466 + h, n1, 0.066 + grow * 0.8, yf=nslope, dz=0.004, **TN), col)],
                 cap_bot=False, cap_top=False)
            t.add(c)
        def seam(t, col, x0, y0, x1, y1, w=0.003, lift=0.002):
            d = Mesh(smooth=False, wobble=False)
            a, c = (x0, y0, F(x0, y0) - lift), (x1, y1, F(x1, y1) - lift)
            n = v_norm(v_cross(v_sub(c, a), (0, 0, 1)))
            d.quad(v_add(a, v_mul(n, w)), v_add(c, v_mul(n, w)), v_add(c, v_mul(n, -w)), v_add(a, v_mul(n, -w)), col)
            t.add(d)
        def folds(t, col):
            """Cloth creases: shallow faceted wedges at the waist and under the arms."""
            d = Mesh(smooth=False, wobble=False)
            for sx in (-1, 1):
                for (x0, y0, x1, y1) in ((0.09, 0.05, 0.12, 0.12), (0.06, 0.045, 0.07, 0.1), (0.15, 0.3, 0.17, 0.36)):
                    if x1 > B['chest'] * 0.85:
                        x0, x1 = x0 * 0.85, x1 * 0.85
                    a = (sx * x0, y0, F(sx * x0, y0) - 0.001)
                    c = (sx * x1, y1, F(sx * x1, y1) - 0.001)
                    mid = v_lerp(a, c, 0.5)
                    mid = (mid[0] + sx * 0.004, mid[1], mid[2] - 0.006)
                    e = (a[0] + sx * 0.01, a[1] + 0.004, a[2])
                    d.tri(a, mid, e, col)
                    d.tri(mid, c, e, col)
            t.add(d)
        # tee: plain short-sleeved shirt, crew collar, creases
        t = torso()
        collar_band(t, 'shirt')
        folds(t, 'shirt')
        M['kit%s_torso_tee' % b] = t
        # long: long-sleeved shirt with an open V neck over a linen undershirt, two folded collar points, a placket
        t = torso()
        d = Mesh(smooth=False, wobble=False)
        decal_tri(d, F, (-0.07, 0.47, 0.004), (0.07, 0.47, 0.004), (0.0, 0.31, 0.005), 'parch', n=4)
        for sx in (-1, 1):
            a, c, o = (sx * 0.075, 0.475, 0.012), (sx * 0.014, 0.33, 0.014), (sx * 0.13, 0.405, 0.013)
            decal_tri(d, F, a, o, c, 'accent')
            decal_tri(d, F, (o[0], o[1], 0.002), (c[0], c[1], 0.002), o, 'accent', n=1)      # collar thickness
            decal_tri(d, F, (c[0], c[1], 0.002), c, o, 'accent', n=1)
        for y in (0.07, 0.15, 0.23):
            z = F(0.0, y) - 0.004
            facet(d, [(0.0, y + 0.007, z), (0.006, y, z), (0.0, y - 0.007, z), (-0.006, y, z)], 'parch')
        t.add(d)
        folds(t, 'shirt')
        seam(t, 'accent', -0.004, 0.02, -0.004, 0.31, w=0.0025)
        M['kit%s_torso_long' % b] = t
        # vest: linen undershirt, an open-fronted jerkin with thick edges and buckled straps
        t = torso('shirt')
        d = Mesh(smooth=False, wobble=False)
        decal(d, F, [(-0.045, 0.47), (0.045, 0.47), (0.03, 0.0), (-0.03, 0.0)], 'parch', 0.004, n=3)
        for sx in (-1, 1):
            edge = [(sx * 0.045, 0.47), (sx * 0.04, 0.3), (sx * 0.032, 0.12), (sx * 0.03, 0.0)]
            strip(d, [(x, y, F(x, y) - 0.009) for x, y in edge], [(x + sx * 0.018, y, F(x + sx * 0.018, y) - 0.007) for x, y in edge], 'accent')
            for y in (0.12, 0.24, 0.36):
                z = F(sx * 0.04, y) - 0.011
                d.quad((sx * 0.06, y + 0.011, z), (sx * 0.006, y + 0.011, z - 0.002), (sx * 0.006, y - 0.005, z - 0.002), (sx * 0.06, y - 0.005, z), 'leather')
        for y in (0.12, 0.24, 0.36):
            z = F(0.0, y) - 0.015
            facet(d, [(-0.009, y + 0.012, z), (0.009, y + 0.012, z), (0.009, y - 0.006, z), (-0.009, y - 0.006, z)], 'iron')
        t.add(d)
        folds(t, 'shirt')
        M['kit%s_torso_vest' % b] = t
        # bodice: fitted, laced up the front with eyelets, a square neckline with a trim
        t = torso()
        d = Mesh(smooth=False, wobble=False)
        decal(d, F, [(-0.07, 0.468), (0.07, 0.468), (0.062, 0.4), (-0.062, 0.4)], 'skin', 0.007, n=4)
        for poly in ([(-0.082, 0.472), (-0.068, 0.472), (-0.06, 0.4), (-0.074, 0.39)], [(0.068, 0.472), (0.082, 0.472), (0.074, 0.39), (0.06, 0.4)],
                     [(-0.074, 0.39), (0.074, 0.39), (0.06, 0.4), (-0.06, 0.4)]):     # a trim round the square neckline
            decal(d, F, poly, 'accent', 0.008, n=2)
        for i in range(5):
            y = 0.06 + i * 0.066
            z = F(0.0, y) - 0.009
            d.tri((-0.028, y + 0.028, z), (0.028, y, z), (0.028, y + 0.008, z), 'accent')
            d.tri((0.028, y + 0.028, z), (-0.028, y, z), (-0.028, y + 0.008, z), 'accent')
            for sx in (-1, 1):   # eyelets
                facet(d, [(sx * 0.03 - 0.004, y + 0.004, z - 0.001), (sx * 0.03 + 0.004, y + 0.004, z - 0.001), (sx * 0.03 + 0.004, y - 0.004, z - 0.001), (sx * 0.03 - 0.004, y - 0.004, z - 0.001)], 'iron')
        t.add(d)
        M['kit%s_torso_bodice' % b] = t

        # ------------------------------------------------ arms per top
        UP, FA = B['UPARM'], B['FOREARM']
        for s in ('l', 'r'):
            sx = -1 if s == 'l' else 1
            def bare_upper(m):
                # elbow pointed back, a full bicep, the deltoid tucked under the sleeve
                loft(m, [(sec(-UP + 0.005, 0.044 * L, 0.046 * L, n=7, back=1.18), 'skin'), (sec(-UP + 0.045, 0.047 * L, 0.05 * L, n=7), 'skin'),
                         (sec(-0.17, 0.057 * L, 0.06 * L, n=7, front=1.1), 'skin'), (sec(-0.09, 0.058 * L, 0.058 * L, n=7), 'skin'),
                         (sec(-0.03, 0.054 * L, 0.058 * L, n=7), 'skin')])
            def short_sleeve(m, col):
                bend = lambda x, z: 0.05 * (x * sx) / 0.1
                loft(m, [(sec(-0.172, 0.088 * L, 0.082 * L, n=7, dx=sx * 0.012, yf=bend), col),
                         (sec(-0.152, 0.094 * L, 0.088 * L, n=7, dx=sx * 0.012, yf=bend), col),     # hem
                         (sec(-0.14, 0.086 * L, 0.084 * L, n=7, dx=sx * 0.01, yf=bend), col),
                         (sec(-0.06, 0.082 * L, 0.086 * L, n=7), col), (sec(-0.006, 0.066 * L, 0.074 * L, n=7, dx=-sx * 0.008), col),
                         (sec(0.016, 0.034 * L, 0.042 * L, n=7, dx=-sx * 0.014), col)])
            def fist(m):
                hm = Mesh(smooth=False, wobble=False)
                hand(hm, sx, -FA, L)
                m.add(hm)
            def bare_fore(m, band=True):
                loft(m, [(sec(-FA + 0.012, 0.031 * L, 0.03 * L, n=7), 'skin'),            # wrist
                         (sec(-FA + 0.05, 0.035 * L, 0.033 * L, n=7), 'skin'),
                         (sec(-0.13, 0.05 * L, 0.045 * L, n=7, dz=-0.003), 'skin'),       # forearm muscle
                         (sec(-0.05, 0.054 * L, 0.05 * L, n=7, dz=-0.004), 'skin'),
                         (sec(0.01, 0.045 * L, 0.046 * L, n=7, back=1.2), 'skin'),         # elbow
                         (sec(0.055, 0.042 * L, 0.044 * L, n=7), 'skin')], cap_bot=False, cap_top=False)
                if band:   # an iron bracer with rolled rims
                    loft(m, [(sec(-FA + 0.005, 0.038 * L, 0.037 * L, n=7), 'iron'), (sec(-FA + 0.012, 0.041 * L, 0.04 * L, n=7), 'iron'),
                             (sec(-FA + 0.02, 0.039 * L, 0.038 * L, n=7), 'iron'), (sec(-FA + 0.075, 0.046 * L, 0.042 * L, n=7), 'iron'),
                             (sec(-FA + 0.082, 0.048 * L, 0.044 * L, n=7), 'iron'), (sec(-FA + 0.09, 0.045 * L, 0.041 * L, n=7), 'iron')], cap_bot=False, cap_top=False)
                fist(m)
            for top in ('tee', 'long', 'vest', 'bodice'):
                ua, fa = Mesh(smooth=True, wobble=False), Mesh(smooth=True, wobble=False)
                if top == 'long':        # full, slightly puffed sleeve; wide turned-back cuff at the wrist
                    loft(ua, [(sec(-UP - 0.025, 0.064 * L, 0.066 * L, n=7), 'shirt'), (sec(-UP + 0.03, 0.068 * L, 0.07 * L, n=7, back=1.1), 'shirt'),
                              (sec(-0.15, 0.076 * L, 0.078 * L, n=7), 'shirt'), (sec(-0.04, 0.074 * L, 0.077 * L, n=7), 'shirt'),
                              (sec(-0.008, 0.062 * L, 0.068 * L, n=7, dx=-sx * 0.006), 'shirt'), (sec(0.016, 0.036 * L, 0.044 * L, n=7, dx=-sx * 0.012), 'shirt')])
                    loft(fa, [(sec(-FA - 0.004, 0.07 * L, 0.068 * L, n=7), 'accent'), (sec(-FA + 0.004, 0.086 * L, 0.082 * L, n=7, yf=lambda x, z: 0.02 * (x * sx) / 0.09), 'accent'),
                              (sec(-FA + 0.07, 0.084 * L, 0.08 * L, n=7), 'accent'), (sec(-FA + 0.078, 0.07 * L, 0.068 * L, n=7), 'shirt'),
                              (sec(-0.1, 0.062 * L, 0.06 * L, n=7), 'shirt'), (sec(-0.02, 0.068 * L, 0.068 * L, n=7, back=1.12), 'shirt'),
                              (sec(0.05, 0.064 * L, 0.066 * L, n=7), 'shirt')], cap_bot=False, cap_top=False)
                    loft(fa, [(sec(-FA + 0.01, 0.031 * L, 0.03 * L, n=7), 'skin'), (sec(-FA + 0.03, 0.034 * L, 0.032 * L, n=7), 'skin')], cap_bot=False, cap_top=False)
                    fist(fa)
                elif top == 'vest':      # undershirt sleeves rolled to the elbow
                    bare_upper(ua)
                    short_sleeve(ua, 'parch')
                    loft(ua, [(sec(-0.2, 0.072 * L, 0.07 * L, n=7), 'parch'), (sec(-0.175, 0.08 * L, 0.078 * L, n=7), 'parch'), (sec(-0.155, 0.074 * L, 0.072 * L, n=7), 'parch')], cap_bot=False, cap_top=False)
                    bare_fore(fa, band=False)
                elif top == 'bodice':    # puffed cap sleeve with a trimmed edge
                    bare_upper(ua)
                    loft(ua, [(sec(-0.11, 0.074 * L, 0.074 * L, n=7, dx=sx * 0.01), 'accent'), (sec(-0.1, 0.09 * L, 0.088 * L, n=7, dx=sx * 0.01), 'accent'),
                              (sec(-0.088, 0.096 * L, 0.093 * L, n=7, dx=sx * 0.01), 'shirt'),
                              (sec(-0.025, 0.09 * L, 0.092 * L, n=7), 'shirt'), (sec(0.012, 0.058 * L, 0.066 * L, n=7, dx=-sx * 0.01), 'shirt')])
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
            LP = dict(n=8, ph=-math.pi / 2)
            th = Mesh(smooth=True, wobble=False)
            loft(th, [(sec(-TH - 0.03, 0.084 * k, 0.086 * k, **LP), 'pants'),
                      (sec(-TH + 0.015, 0.088 * k, 0.096 * k, front=1.14, **LP), 'pants'),                 # knee
                      (sec(-TH + 0.06, 0.092 * k, 0.094 * k, **LP), 'pants'),
                      (sec(-0.2, 0.112 * k, 0.106 * k, dx=sx * 0.006, front=1.06, **LP), 'pants'),
                      (sec(-0.06, 0.124 * k, 0.114 * k, dx=sx * 0.014, **LP), 'pants'),
                      (sec(0.06, 0.128 * k, 0.115 * k, dx=sx * 0.018, **LP), 'pants')])
            tf = Mesh(smooth=False, wobble=False)
            for (yy, ang) in ((-TH + 0.04, 0.4), (-TH + 0.09, -0.3)):   # creases behind and beside the knee
                for side_s in (-1, 1):
                    a = math.pi / 2 + side_s * 0.55
                    x0, z0 = 0.086 * k * math.cos(a), 0.094 * k * math.sin(a)
                    tf.tri((x0 * 1.04, yy, z0 * 1.04), (x0 * 1.04, yy - 0.03, z0 * 1.02), (x0 * 1.1, yy - 0.012 + ang * 0.01, z0 * 1.1), 'pants')
            th.add(tf)
            M['kit%s_thigh_%s' % (b, s)] = th
            sn = Mesh(smooth=True, wobble=False)
            # boot shaft with a turned-down cuff, trousers bunched over it, a calf and a kneecap
            loft(sn, [(sec(-SN - 0.004, 0.052 * k, 0.058 * k, **LP), 'leather'), (sec(-SN + 0.04, 0.056 * k, 0.06 * k, **LP), 'leather'),
                      (sec(-SN + 0.1, 0.062 * k, 0.064 * k, **LP), 'leather'), (sec(-SN + 0.106, 0.074 * k, 0.076 * k, **LP), 'leather'),
                      (sec(-SN + 0.135, 0.075 * k, 0.077 * k, **LP), 'leather'), (sec(-SN + 0.14, 0.066 * k, 0.068 * k, **LP), 'pants'),
                      (sec(-SN + 0.165, 0.078 * k, 0.08 * k, **LP), 'pants'),
                      (sec(-SN + 0.2, 0.072 * k, 0.076 * k, **LP), 'pants'),
                      (sec(-0.13, 0.09 * k, 0.096 * k, back=1.28, **LP), 'pants'),
                      (sec(-0.03, 0.084 * k, 0.09 * k, front=1.1, **LP), 'pants'),
                      (sec(0.03, 0.086 * k, 0.092 * k, front=1.12, **LP), 'pants')])
            M['kit%s_shin_%s' % (b, s)] = sn
            ft = Mesh(smooth=True, wobble=False)
            bm = Mesh(smooth=False, wobble=False)
            boot(bm, b)
            ft.add(bm)
            M['kit%s_foot_%s' % (b, s)] = ft

        # ------------------------------------------------ head: sculpted shell + faceted features
        S = Surface(build_head_shell(Mesh, b))
        h = build_head_shell(Mesh, b)
        h.add(face_features(Mesh, S, b))
        M['kit%s_head' % b] = h
        if b == 'm':
            S_m = S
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

    # ------------------------------------------------------------ hair (shared cranium), facial hair, tools
    SC = build_hair(Mesh, M)
    build_beards(Mesh, M, SC, S_m)
    build_tools(Mesh, M)
    return rigs


# ---------------------------------------------------------------------------------------- tools
def build_tools(Mesh, M):
    """Replaces the old rig's pickaxe and sword (origin at the grip, handle along +y)."""
    p = Mesh(smooth=False, wobble=False)
    # ash handle, slightly swelled toward the head, a leather grip wrap and an iron end cap
    prism(p, [(0, -0.1, 0), (0, 0.2, 0), (0, 0.62, 0), (0, 0.72, 0)], [0.021, 0.022, 0.025, 0.025], 'wood', sides=6, ph=0.26)
    for i in range(5):
        y = -0.07 + i * 0.03
        prism(p, [(0, y, 0), (0, y + 0.022, 0)], [0.0245, 0.0245], 'leather', sides=6, ph=0.26 + i * 0.3, cap_end=False)
    prism(p, [(0, -0.115, 0), (0, -0.095, 0)], [0.026, 0.026], 'iron_d', sides=6, ph=0.26)
    # socket collar, eye block and a wedge
    prism(p, [(0, 0.64, 0), (0, 0.665, 0)], [0.031, 0.031], 'iron_d', sides=6, ph=0.26)
    p.box(0, 0.7, 0, 0.066, 0.085, 0.084, 'iron_d')
    p.box(0, 0.746, 0, 0.022, 0.012, 0.03, 'wood')
    # the head: a faceted chisel blade one way, a tapered spike the other
    for d in (-1, 1):
        prism(p, [(0, 0.7, d * 0.03), (0, 0.718, d * 0.12), (0, 0.69, d * 0.24), (0, 0.635, d * 0.33)],
              [0.04, 0.032, 0.02, 0.003], 'pick', sides=4, ph=0.785, squash=(1.0, 0.75) if d < 0 else (0.7, 1.0))
    M['hero_pickaxe'] = p
    sw = Mesh(smooth=False, wobble=False)
    # grip: leather wound in ridges
    for i in range(6):
        y = -0.085 + i * 0.028
        prism(sw, [(0, y, 0), (0, y + 0.014, 0), (0, y + 0.028, 0)], [0.019, 0.0215, 0.019], 'belt', sides=6, ph=i * 0.25, cap_end=False)
    # pommel: a faceted disc with a peen
    prism(sw, [(0, -0.12, 0), (0, -0.107, 0), (0, -0.09, 0)], [0.016, 0.03, 0.022], 'gold', sides=6, ph=0.26)
    prism(sw, [(0, -0.135, 0), (0, -0.12, 0)], [0.007, 0.013], 'gold', sides=6, cap_end=False)
    # crossguard: swept quillons with knobbed ends, and a langet over the blade
    prism(sw, [(-0.1, 0.1, 0), (-0.05, 0.088, 0), (0, 0.085, 0), (0.05, 0.088, 0), (0.1, 0.1, 0)], [0.012, 0.016, 0.022, 0.016, 0.012], 'gold', sides=4, ph=0.785,
          up=(0, 0, 1))
    for sx in (-1, 1):
        sw.ellipsoid(sx * 0.104, 0.102, 0, 0.016, 0.016, 0.016, 'gold', seg=5, rings=3)
    sw.box(0, 0.11, 0, 0.032, 0.035, 0.03, 'gold')
    # blade: diamond section with a ricasso, a fuller and a long taper to the point
    sw.loft([(0.1, 0.03, 0.02, 'steel'), (0.15, 0.044, 0.022, 'steel'), (0.55, 0.04, 0.02, 'steel'), (0.68, 0.028, 0.015, 'steel'), (0.79, 0.002, 0.002, 'steel')],
            sides=4, phase=0.0)
    sw.box(0, 0.38, 0, 0.012, 0.42, 0.042, 'iron')
    M['hero_sword'] = sw
