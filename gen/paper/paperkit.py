"""Paper-cutout character renderer (fiftyfiveXtwo paper style prototype).

Each body piece is described as one or more "slice solids": a stack of horizontal ellipses
(y, centre right/forward offset, radius right/forward) in the piece's own space, metres, with
the joint (pivot) at the origin, y up. For a view angle a (0 = facing the camera, 90 = facing
screen right so we see the character's right side, 180 = back) every pixel is ray-cast onto the
nearest solid, which gives a surface angle phi and height y. A material function turns those
into paint, a soft three-step light gives painted form, and the piece is finished like paper:
warm ink outline, thin inner lines where paint or parts meet, a cream cut border and grain.

One description therefore draws all five views consistently. Output: one RGBA image per piece
plus its pivot pixel. pack() puts them in an atlas.
"""
import math
import numpy as np
from PIL import Image, ImageFilter
from scipy import ndimage

HOLE = -1
INK = np.array([46, 30, 20]) / 255.0
BORDER = np.array([247, 240, 222]) / 255.0
CUT = np.array([196, 184, 158]) / 255.0
LIGHT = np.array([-0.45, 0.55, 0.70])
LIGHT = LIGHT / np.linalg.norm(LIGHT)


def hexc(h):
    h = h.lstrip('#')
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)]) / 255.0


def _domes(s):
    """round the two end slices into domes: the given end slice only sets where the cap stops"""
    out = []
    for end, base, inner in ((s[0], s[1], True), (s[-1], s[-2], False)):
        pts = []
        for t in np.linspace(1.0, 0.0, 7)[:-1]:
            k = math.sqrt(max(0.0, 1.0 - t * t))
            y = base[0] + (end[0] - base[0]) * t
            pts.append((y, base[1] + (end[1] - base[1]) * t, base[2] + (end[2] - base[2]) * t,
                        max(base[3] * k, 0.002), max(base[4] * k, 0.002)))
        out.append(pts)
    return out[0] + list(s[1:-1]) + out[1]


def _resample(s):
    from scipy.interpolate import PchipInterpolator
    s = sorted(s, key=lambda t: t[0])
    ys = np.array([t[0] for t in s])
    keep = np.concatenate([[True], np.diff(ys) > 1e-6])
    arr = np.array(s)[keep]
    if len(arr) < 3:
        return [tuple(r) for r in arr]
    yy = np.linspace(arr[0, 0], arr[-1, 0], 160)
    cols = [PchipInterpolator(arr[:, 0], arr[:, i])(yy) for i in range(1, 5)]
    return list(zip(yy, *cols))


class Solid:
    """slices: list of (y, cr, cf, rx, rz). mat(phi, y) -> int array of palette indices.
    phi: 0 = front centre, +pi/2 = the character's right side, +-pi = back."""

    def __init__(self, slices, mat, name="", inner_ink=True, shade=1.0, caps=True):
        s = sorted(slices, key=lambda t: t[0])
        if caps and len(s) >= 3:
            s = _domes(s)
        s = _resample(s)
        self.y = np.array([t[0] for t in s], dtype=float)
        self.cr = np.array([t[1] for t in s], dtype=float)
        self.cf = np.array([t[2] for t in s], dtype=float)
        self.rx = np.array([max(t[3], 1e-4) for t in s], dtype=float)
        self.rz = np.array([max(t[4], 1e-4) for t in s], dtype=float)
        self.mat = mat
        self.name = name
        self.inner_ink = inner_ink
        self.shade = shade

    def bounds(self, a):
        ca, sa = math.cos(a), math.sin(a)
        cx = -self.cr * ca + self.cf * sa
        m = np.hypot(self.rx * ca, self.rz * sa)
        return (cx - m).min(), (cx + m).max(), self.y.min(), self.y.max()

    def cast(self, X, Y, a):
        """returns hit mask, depth, phi, screen normal (3 arrays)"""
        ca, sa = math.cos(a), math.sin(a)
        inside = (Y >= self.y[0]) & (Y <= self.y[-1])
        cr = np.interp(Y, self.y, self.cr)
        cf = np.interp(Y, self.y, self.cf)
        rx = np.interp(Y, self.y, self.rx)
        rz = np.interp(Y, self.y, self.rz)
        A = -rx * ca
        B = rz * sa
        M = np.hypot(A, B)
        cx = -cr * ca + cf * sa
        s = (X - cx) / np.maximum(M, 1e-6)
        hit = inside & (np.abs(s) <= 1.0)
        s = np.clip(s, -1, 1)
        d = np.arctan2(B, A)
        p1 = np.arcsin(s) - d
        p2 = math.pi - np.arcsin(s) - d

        def depth(p):
            return (cr + rx * np.sin(p)) * sa + (cf + rz * np.cos(p)) * ca
        z1, z2 = depth(p1), depth(p2)
        phi = np.where(z1 >= z2, p1, p2)
        z = np.maximum(z1, z2)
        phi = (phi + math.pi) % (2 * math.pi) - math.pi
        # normal: ellipse gradient plus the slope of the stack
        rm = (self.rx + self.rz) * 0.5
        dr = np.gradient(rm, self.y) if len(self.y) > 1 else np.zeros_like(rm)
        ny = -np.interp(Y, self.y, dr)
        nr = np.sin(phi) / rx
        nf = np.cos(phi) / rz
        ln = np.sqrt(nr * nr + nf * nf) + 1e-9
        nr, nf = nr / ln, nf / ln
        nx_s = -nr * ca + nf * sa
        nz_s = nr * sa + nf * ca
        n = np.stack([nx_s, ny, nz_s], -1)
        n /= np.linalg.norm(n, axis=-1, keepdims=True) + 1e-9
        return hit, z, phi, n


def render_piece(solids, a, palette, ppm=320, ss=3, border_px=3.6, ink_px=1.9, line_px=1.05, seed=1,
                 occluders=(), slots=None):
    """solids: list of Solid drawn as one paper piece. Returns (RGBA PIL image, pivot (px, py)).

    occluders: solids that hide what is behind them but are not drawn (hair over a head: the head is
    its own piece, the hair piece only keeps what shows in front of it).
    A material may return HOLE (-1) where a solid is open (a hood's face opening).
    slots: one recolour slot per palette index (0 = keep the paint). Then a third value is returned:
    an L image of slot * 32 per pixel, for the game to tint skin, hair and clothes per person."""
    a = math.radians(a)
    x0 = min(s.bounds(a)[0] for s in solids)
    x1 = max(s.bounds(a)[1] for s in solids)
    y0 = min(s.bounds(a)[2] for s in solids)
    y1 = max(s.bounds(a)[3] for s in solids)
    pad = (border_px + ink_px + 3) / ppm
    x0, x1, y0, y1 = x0 - pad, x1 + pad, y0 - pad, y1 + pad
    W = int(math.ceil((x1 - x0) * ppm)) + 1
    H = int(math.ceil((y1 - y0) * ppm)) + 1
    Ws, Hs = W * ss, H * ss
    xs = x0 + (np.arange(Ws) + 0.5) / (ppm * ss)
    ys = y1 - (np.arange(Hs) + 0.5) / (ppm * ss)
    X, Y = np.meshgrid(xs, ys)
    best_z = np.full(X.shape, -1e9)
    sid = np.full(X.shape, -1, dtype=int)
    mid = np.zeros(X.shape, dtype=int)
    nrm = np.zeros(X.shape + (3,))
    shade_k = np.ones(X.shape)
    for o in occluders:
        hit, z, phi, n = o.cast(X, Y, a)
        take = hit & (z > best_z)
        best_z = np.where(take, z, best_z)
        sid = np.where(take, -2, sid)
    for i, s in enumerate(solids):
        hit, z, phi, n = s.cast(X, Y, a)
        take = hit & (z > best_z)
        if not take.any():
            continue
        m = s.mat(phi, Y)
        if np.isscalar(m) or np.ndim(m) == 0:
            m = np.full(X.shape, int(m))
        take &= m != HOLE
        best_z = np.where(take, z, best_z)
        sid = np.where(take, i, sid)
        mid = np.where(take, m, mid)
        nrm = np.where(take[..., None], n, nrm)
        shade_k = np.where(take, s.shade, shade_k)
    alpha = sid >= 0
    pal = np.array([hexc(c) for c in palette])
    col = pal[np.clip(mid, 0, len(pal) - 1)]
    # painted light: three soft steps, warm in the shade (never grey)
    ndl = (nrm * LIGHT).sum(-1)
    k = 0.74 + 0.20 * smooth(-0.2, 0.25, ndl) + 0.08 * smooth(0.55, 0.85, ndl)
    k = 1.0 + (k - 1.0) * shade_k
    warm = np.stack([np.ones_like(k), 0.97 * np.ones_like(k), 0.92 * np.ones_like(k)], -1)
    shade_col = col * k[..., None]
    shade_col = np.where((k < 0.9)[..., None], shade_col * warm, shade_col)
    # soft darkening toward the rim (the paper's own edge tone)
    rim = np.clip(-nrm[..., 2] * 0 + (1.0 - nrm[..., 2]), 0, 1)
    shade_col *= (1.0 - 0.14 * smooth(0.5, 1.0, rim))[..., None]
    # inner lines: where paint or parts change
    key = np.where(alpha, sid * 100 + mid, -1)
    edge = np.zeros(X.shape, bool)
    for dy, dx in ((0, 1), (1, 0)):
        a1 = key
        a2 = np.roll(np.roll(key, -dy, 0), -dx, 1)
        e = (a1 != a2) & (a1 >= 0) & (a2 >= 0)
        # skip lines between paints the solid marks as soft (same solid, inner_ink False)
        s1 = np.roll(np.roll(sid, -dy, 0), -dx, 1)
        soft = np.zeros(X.shape, bool)
        for i, s in enumerate(solids):
            if not s.inner_ink:
                soft |= (sid == i) & (s1 == i)
        e &= ~soft
        edge |= e
    lw = max(1, int(round(line_px * ss * 0.5)))
    edge = ndimage.binary_dilation(edge, iterations=lw) & alpha
    shade_col = np.where(edge[..., None], shade_col * 0.25 + INK * 0.75, shade_col)
    # paper finish: ink outline, cream border, a faint cut line at the very edge
    ink_r = int(round(ink_px * ss))
    bor_r = int(round((ink_px + border_px) * ss))
    st = ndimage.generate_binary_structure(2, 1)
    dist = ndimage.distance_transform_edt(~alpha)
    ink = (dist > 0) & (dist <= ink_r)
    bor = (dist > ink_r) & (dist <= bor_r)
    cut = (dist > bor_r - ss * 0.9) & (dist <= bor_r)
    out = np.zeros(X.shape + (4,))
    out[..., :3] = shade_col
    out[..., 3] = alpha
    out[ink, :3] = INK
    out[ink, 3] = 1
    out[bor, :3] = BORDER
    out[bor, 3] = 1
    out[cut, :3] = CUT
    img = Image.fromarray((np.clip(out, 0, 1) * 255).astype(np.uint8), "RGBA")
    img = img.resize((W, H), Image.LANCZOS)
    arr = np.asarray(img).astype(float) / 255.0
    # grain: fine noise and a few long fibres, multiplied in
    rng = np.random.default_rng(seed)
    g = ndimage.gaussian_filter(rng.normal(0, 1, (H, W)), 0.7)
    f = ndimage.gaussian_filter(rng.normal(0, 1, (H, W)), (0.6, 5.0))
    grain = 1.0 + 0.035 * g / (g.std() + 1e-6) + 0.02 * f / (f.std() + 1e-6)
    arr[..., :3] *= grain[..., None]
    arr[..., 3] = np.where(arr[..., 3] > 0.5, 1.0, arr[..., 3] * 2 * arr[..., 3])
    img = Image.fromarray((np.clip(arr, 0, 1) * 255).astype(np.uint8), "RGBA")
    piv = (-x0 * ppm, y1 * ppm)
    if slots is None:
        return img, piv
    sl = np.array(slots)[np.clip(mid, 0, len(slots) - 1)]
    sl = np.where(alpha, sl, 0)
    mimg = Image.fromarray((sl * 32).astype(np.uint8), "L").resize((W, H), Image.NEAREST)
    return img, piv, mimg


def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def bleed(img):
    """copy edge colours into the transparent pixels so mipmaps never fringe dark"""
    arr = np.asarray(img).astype(float)
    a = arr[..., 3] > 8
    if not a.any():
        return img
    idx = ndimage.distance_transform_edt(~a, return_distances=False, return_indices=True)
    rgb = arr[..., :3][idx[0], idx[1]]
    arr[..., :3] = np.where(a[..., None], arr[..., :3], rgb)
    return Image.fromarray(arr.astype(np.uint8), "RGBA")


def pack(images, width=2048, gap=4):
    """shelf packer: images = {name: PIL image}. Returns atlas, {name: (x, y, w, h)}"""
    order = sorted(images, key=lambda n: -images[n].height)
    x = y = shelf = 0
    rects = {}
    for n in order:
        im = images[n]
        if x + im.width + gap > width:
            x = 0
            y += shelf + gap
            shelf = 0
        rects[n] = (x, y, im.width, im.height)
        x += im.width + gap
        shelf = max(shelf, im.height)
    height = 1
    while height < y + shelf + gap:
        height *= 2
    atlas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    for n, (rx, ry, w, h) in rects.items():
        atlas.paste(images[n], (rx, ry))
    return bleed(atlas), rects


def pack_masks(masks, rects, size):
    """the recolour masks, placed exactly where pack() put their pieces"""
    out = Image.new("L", size, 0)
    for n, (rx, ry, w, h) in rects.items():
        if n in masks:
            out.paste(masks[n], (rx, ry))
    return out
