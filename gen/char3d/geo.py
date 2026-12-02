"""Geometry helpers for the skinned character kit (gen/char3d).

Everything is built in bind-pose world space (metres, y up, the character faces -z, its right hand at +x),
from horizontal cross-section rings lofted into quad strips. A Part keeps positions, per-vertex UVs inside
its own texture region (0..1, packed into an atlas later), a tint slot and a material id; normals are
computed smooth across the part (welded by position) so the surfaces read as sculpted, not faceted.
"""
import math
import numpy as np

TAU = 2.0 * math.pi

# tint slots (shader uniforms) and material ids (shading response)
SLOT = {'none': 0, 'skin': 1, 'hair': 2, 'shirt': 3, 'pants': 4, 'accent': 5, 'metal': 6}
MAT = {'cloth': 0, 'leather': 1, 'metal': 2, 'skin': 3, 'hair': 4, 'eye': 5}


def theta_of_u(u, dense=0.0):
    """Ring parameter u (0..1, 0 = back centre, 0.5 = front centre, increasing toward the right side
    first... see ring()) to angle. dense > 0 packs vertices toward the front."""
    s = u - 0.5
    return TAU * s - dense * math.sin(TAU * s)


def smooth(e0, e1, x):
    t = np.clip((np.asarray(x, dtype=float) - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def gauss(x, c, w):
    return np.exp(-((np.asarray(x, dtype=float) - c) / w) ** 2)


def angdiff(a, b):
    d = (np.asarray(a) - b + math.pi) % TAU - math.pi
    return d


class Part:
    """One piece of geometry with a single texture region, tint slot and material."""

    def __init__(self, name, region, slot='none', mat='cloth', bones=None):
        self.name = name
        self.region = region          # texture region key (painted by paint.py)
        self.slot = SLOT[slot]
        self.mat = MAT[mat]
        self.P = []                   # list of (n,3) arrays
        self.UV = []
        self.F = []                   # list of (m,3) int arrays
        self.n = 0
        self.bones = bones            # weight rule name (skin.py)
        self.hard = False             # flat normals
        self.slot_v = None            # optional per-vertex slot override
        self.extra = {}
        self.islands = []             # vertex index where each UV island starts

    def add(self, P, UV, F):
        P = np.asarray(P, dtype=np.float64).reshape(-1, 3)
        UV = np.asarray(UV, dtype=np.float64).reshape(-1, 2)
        F = np.asarray(F, dtype=np.int64).reshape(-1, 3) + self.n
        self.P.append(P)
        self.UV.append(UV)
        self.F.append(F)
        self.n += len(P)
        return self

    def merge(self, other):
        self.add(other.positions(), other.uvs(), other.faces())
        return self

    def positions(self):
        return np.concatenate(self.P) if self.P else np.zeros((0, 3))

    def uvs(self):
        return np.concatenate(self.UV) if self.UV else np.zeros((0, 2))

    def faces(self):
        return np.concatenate(self.F) if self.F else np.zeros((0, 3), dtype=np.int64)

    def ntris(self):
        return sum(len(f) for f in self.F)

    def transformed(self, fn):
        q = Part(self.name, self.region, 'none', 'cloth', self.bones)
        q.slot, q.mat, q.hard = self.slot, self.mat, self.hard
        q.add(fn(self.positions()), self.uvs(), self.faces())
        q.islands = list(self.islands)
        return q

    def mirrored(self, name=None):
        """Mirror across x = 0 (same UVs, so both sides share one texture region)."""
        q = Part(name or self.name, self.region, 'none', 'cloth', self.bones)
        q.slot, q.mat, q.hard = self.slot, self.mat, self.hard
        P = self.positions().copy()
        P[:, 0] *= -1
        q.add(P, self.uvs(), self.faces()[:, ::-1])
        q.islands = list(self.islands)
        return q


def ring(cx, y, cz, rx, rz, K, front=None, back=None, dense=0.0, power=2.0, mods=None, tilt=0.0, u0=0.0, u1=1.0):
    """Horizontal ring of K+1 points (last = first, for the UV seam). u runs 0..1 from the back
    centre, round the character's LEFT side (-x) to the front (u = 0.5) and back via the right (+x).
    rx: half width; rz: half depth (front/back override the -z/+z halves). power: superellipse
    exponent (2 = ellipse, larger = boxier). mods: list of f(theta, y) -> radial offset (metres).
    tilt: y offset per unit of -z (positive = front higher). Returns (K+1, 3) points and the u values."""
    us = np.linspace(u0, u1, K + 1)
    th = np.array([theta_of_u(u, dense) for u in us])
    s, c = np.sin(th), np.cos(th)
    e = 2.0 / power
    sx = np.sign(s) * np.abs(s) ** e
    cz_ = np.sign(c) * np.abs(c) ** e
    f = rz if front is None else front
    b = rz if back is None else back
    depth = np.where(c > 0, f, b)
    x = -rx * sx            # u < 0.5 goes round the left (-x) side
    z = -depth * cz_        # front is -z
    if mods:
        r = np.zeros_like(th)
        for m in mods:
            r = r + m(th, y)
        # push along the horizontal outward direction of the ellipse
        nx, nz = x / max(rx, 1e-6) ** 2, z / np.maximum(depth, 1e-6) ** 2
        ln = np.sqrt(nx * nx + nz * nz) + 1e-9
        x = x + r * nx / ln
        z = z + r * nz / ln
    yy = np.full_like(th, y) + tilt * (-z)
    P = np.stack([cx + x, yy, cz + z], axis=1)
    return P, us


def loft(part, rings, vs=None, cap0=False, cap1=False, u_scale=1.0, v_range=(0.0, 1.0), closed=True):
    """Join rings (each (K+1,3), seam duplicated if closed) into quads. vs: v per ring (else arc length).
    Rings go bottom -> top or any order; faces are wound so they face away from the ring centres."""
    part.islands.append(part.n)
    R = np.stack(rings)                       # (n, K+1, 3)
    n, K1, _ = R.shape
    if vs is None:
        cen = R.mean(axis=1)
        d = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(cen, axis=0), axis=1))]
        vs = d / max(d[-1], 1e-9)
    vs = np.asarray(vs, dtype=float)
    vs = v_range[0] + (v_range[1] - v_range[0]) * (vs - vs.min()) / max(vs.max() - vs.min(), 1e-9)
    us = np.linspace(0.0, 1.0, K1) * u_scale
    P = R.reshape(-1, 3)
    UV = np.stack(np.meshgrid(us, vs), axis=-1).reshape(-1, 2)
    F = []
    for i in range(n - 1):
        for j in range(K1 - 1):
            a, b, c, d = i * K1 + j, (i + 1) * K1 + j, (i + 1) * K1 + j + 1, i * K1 + j + 1
            F.append((a, b, c))
            F.append((a, c, d))
    F = np.array(F)
    # orient outward: compare with the direction from the local ring centre
    cen = np.repeat(R.mean(axis=1), K1, axis=0)
    F = _orient(P, F, cen)
    base = part.n
    part.add(P, UV, F)
    if cap0:
        _cap(part, base, 0, K1, R, vs[0], toward=-1)
    if cap1:
        _cap(part, base, n - 1, K1, R, vs[-1], toward=1)
    return part


def _cap(part, base, ri, K1, R, v, toward):
    ring_ = R[ri]
    c = ring_[:-1].mean(axis=0)
    nxt = R[ri - toward] if 0 <= ri - toward < len(R) else ring_
    out = c - nxt[:-1].mean(axis=0)
    ci = part.n
    part.add(c[None], [[0.5, v]], np.zeros((0, 3)))
    F = []
    for j in range(K1 - 1):
        F.append((ci, base + ri * K1 + j, base + ri * K1 + j + 1))
    F = np.array(F)
    P = part.positions()
    tri = P[F]
    nrm = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    flip = (nrm @ out) < 0
    F[flip] = F[flip][:, ::-1]
    part.F.append(F)


def _orient(P, F, centres):
    tri = P[F]
    nrm = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    mid = tri.mean(axis=1)
    out = mid - centres[F].mean(axis=1)
    flip = np.einsum('ij,ij->i', nrm, out) < 0
    F = F.copy()
    F[flip] = F[flip][:, ::-1]
    return F


def tube(part, path, radii, K=8, vs=None, cap0=True, cap1=True, up=(0.0, 0.0, -1.0), squash=1.0, twist=0.0, rfn=None):
    """A tube along an arbitrary 3D path (fingers, straps, braids, hair locks, weapon parts).
    radii per path point (or (rx, ry) tuples). rfn(i, theta) -> radius multiplier."""
    part.islands.append(part.n)
    path = np.asarray(path, dtype=float)
    n = len(path)
    rings = []
    T = np.gradient(path, axis=0)
    T /= np.linalg.norm(T, axis=1)[:, None] + 1e-12
    upv = np.asarray(up, dtype=float)
    for i in range(n):
        t = T[i]
        a = upv - t * (upv @ t)
        if np.linalg.norm(a) < 1e-6:
            a = np.array([1.0, 0, 0]) - t * t[0]
        a /= np.linalg.norm(a)
        b = np.cross(t, a)
        r = radii[i]
        rx, ry = (r, r * squash) if np.isscalar(r) else r
        th = np.linspace(0, TAU, K + 1) + twist * i
        mult = np.array([rfn(i, q) for q in th]) if rfn else 1.0
        pts = path[i] + (np.cos(th) * rx * mult)[:, None] * a + (np.sin(th) * ry * mult)[:, None] * b
        rings.append(pts)
    base = part.n
    R = np.stack(rings)
    K1 = K + 1
    if vs is None:
        d = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]
        vs = d / max(d[-1], 1e-9)
    us = np.linspace(0, 1, K1)
    P = R.reshape(-1, 3)
    UV = np.stack(np.meshgrid(us, vs), axis=-1).reshape(-1, 2)
    F = []
    for i in range(n - 1):
        for j in range(K):
            a, b, c, d = i * K1 + j, (i + 1) * K1 + j, (i + 1) * K1 + j + 1, i * K1 + j + 1
            F += [(a, b, c), (a, c, d)]
    cen = np.repeat(path, K1, axis=0)
    F = _orient(P, np.array(F), cen)
    part.add(P, UV, F)
    if cap0:
        _cap_path(part, base, 0, K1, R, path, vs[0], -1)
    if cap1:
        _cap_path(part, base, n - 1, K1, R, path, vs[-1], 1)
    return part


def _cap_path(part, base, ri, K1, R, path, v, toward):
    c = R[ri][:-1].mean(axis=0)
    other = path[ri - toward] if 0 <= ri - toward < len(path) else path[ri]
    out = path[ri] - other
    ci = part.n
    part.add(c[None], [[0.5, v]], np.zeros((0, 3)))
    F = np.array([(ci, base + ri * K1 + j, base + ri * K1 + j + 1) for j in range(K1 - 1)])
    P = part.positions()
    tri = P[F]
    nrm = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    flip = (nrm @ out) < 0
    F[flip] = F[flip][:, ::-1]
    part.F.append(F)


def box(part, c, half, bevel=0.0, rot=None):
    """A box (optionally bevel-chamfered via an 8-sided-ish ring loft) centred at c."""
    c = np.asarray(c, dtype=float)
    hx, hy, hz = half
    rings = []
    vs = []
    b = min(bevel, hx * 0.9, hz * 0.9, hy * 0.9)
    levels = [(-hy, 1 - (b / max(hx, 1e-6)) if b else 1.0), (-hy + b, 1.0), (hy - b, 1.0), (hy, 1 - (b / max(hx, 1e-6)) if b else 1.0)] if b else [(-hy, 1.0), (hy, 1.0)]
    for (y, s) in levels:
        sx = hx * s if b else hx
        sz = hz - (hx - sx) if b else hz
        pts = np.array([[-sx, y, hz if not b else sz], [sx, y, sz if b else hz], [sx, y, -(sz if b else hz)], [-sx, y, -(sz if b else hz)]])
        if b:
            pts = np.array([[-sx + b, y, sz + (hz - sz)], [sx - b, y, hz], [sx, y, hz - b], [sx, y, -hz + b], [sx - b, y, -hz], [-sx + b, y, -hz], [-sx, y, -hz + b], [-sx, y, hz - b]])
            if s < 1:
                pts = pts * np.array([s, 1, s]) + np.array([0, 0, 0])
                pts[:, 1] = y
        pts = np.vstack([pts, pts[:1]])
        if rot is not None:
            pts = pts @ np.asarray(rot).T
        rings.append(pts + c)
        vs.append(y)
    return loft(part, rings, vs=vs, cap0=True, cap1=True)


def rot_x(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


def rot_y(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def rot_z(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def apply(part, M=None, t=(0, 0, 0), pivot=(0, 0, 0)):
    """Rotate (3x3 M about pivot) then translate a part in place."""
    piv = np.asarray(pivot, dtype=float)
    out = []
    for P in part.P:
        Q = P - piv
        if M is not None:
            Q = Q @ np.asarray(M).T
        out.append(Q + piv + np.asarray(t, dtype=float))
    part.P = out
    return part


def smooth_normals(P, F, hard=False, weld=1e-5):
    """Area-weighted vertex normals, shared between vertices at the same position (UV seams)."""
    tri = P[F]
    fn = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    if hard:
        N = np.zeros_like(P)
        for k in range(3):
            np.add.at(N, F[:, k], fn)
        ln = np.linalg.norm(N, axis=1, keepdims=True) + 1e-12
        return N / ln
    key = np.round(P / weld).astype(np.int64)
    _, inv = np.unique(key, axis=0, return_inverse=True)
    inv = inv.reshape(-1)
    acc = np.zeros((inv.max() + 1, 3))
    for k in range(3):
        np.add.at(acc, inv[F[:, k]], fn)
    N = acc[inv]
    ln = np.linalg.norm(N, axis=1, keepdims=True) + 1e-12
    return N / ln
