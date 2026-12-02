"""Hand-painted textures for the character atlases, generated procedurally (original work).

Each region is painted from maps of the 3D position and normal under every texel (rasterised from the
region's representative part), so folds, seams, stitching, wear and a soft top light land where they
belong on the model. RGBA out: rgb = colour, alpha = tint code (1 = the part's tint slot: shirt, pants,
accent, skin, hair or tool metal; 0.5 = hair colour, used for brows; 0 = the painted colour as is).
Tinted areas are painted around mid grey (0.5) and the shader multiplies by tint * 2.
"""
import math
import numpy as np
from scipy import ndimage
from geo import theta_of_u, gauss, smooth
import head as HD

RNG = np.random.default_rng(5502)


def noise(h, w, sigma, seed, aniso=(1.0, 1.0)):
    r = np.random.default_rng(seed).standard_normal((h, w))
    n = ndimage.gaussian_filter(r, (sigma * aniso[0], sigma * aniso[1]), mode='wrap')
    n -= n.mean()
    return n / (n.std() + 1e-9)


def fbm(h, w, seed, base=8.0, octaves=4, aniso=(1.0, 1.0)):
    out = np.zeros((h, w))
    amp = 1.0
    tot = 0
    for o in range(octaves):
        out += amp * noise(h, w, max(base / 2 ** o, 0.6), seed + o * 17, aniso)
        tot += amp
        amp *= 0.5
    return out / tot


def lerp(a, b, t):
    t = np.asarray(t)[..., None] if np.ndim(t) == 2 else t
    return a + (np.asarray(b) - a) * t


def rgb(c, h, w):
    return np.ones((h, w, 3)) * np.asarray(c, dtype=float)


def dashes(coord, period, duty=0.55):
    return (np.mod(coord, period) / period < duty).astype(float)


def line(dist, width, soft=0.6):
    return np.clip(1.0 - (np.abs(dist) - width) / max(soft, 1e-6), 0, 1)


class Ctx:
    """Texel maps for one region: u, v (0..1), position P (h,w,3), normal N (h,w,3), px per metre."""

    def __init__(self, name, w, h, P, N, mask, ppm):
        self.name, self.w, self.h = name, w, h
        self.P, self.N, self.mask, self.ppm = P, N, mask, ppm
        self.u = (np.arange(w) + 0.5)[None, :].repeat(h, 0) / w
        self.v = (np.arange(h) + 0.5)[:, None].repeat(w, 1) / h
        self.x, self.y, self.z = P[..., 0], P[..., 1], P[..., 2]
        self.ny = N[..., 1]
        self.seed = abs(hash(name)) % 10000

    def px(self, metres):
        return metres * self.ppm


def baked_light(c, k=0.18):
    """The soft top light and dark undersides of a hand-painted texture."""
    return 1.0 + k * np.clip(c.ny, -1, 1) - 0.05


# ------------------------------------------------------------------ materials
def cloth(c, base=0.5, fold=0.09, weave=0.03, seed=0):
    h, w = c.h, c.w
    s = c.seed + seed
    val = base + 0.022 * fbm(h, w, s, base=c.px(0.04))
    # folds run mostly along the length of the garment (v), with soft light/dark pairs
    f = noise(h, w, c.px(0.012), s + 3, aniso=(3.5, 0.8))
    val += fold * 0.6 * np.tanh(f * 0.9)
    wv = np.sin(c.u * c.w * 1.6) * np.sin(c.v * c.h * 1.6)
    val += weave * wv
    val *= baked_light(c, 0.16)
    return val


def stitch_v(c, v0, every=0.012, width=0.0015):
    """A row of stitches along a line of constant v."""
    d = (c.v - v0) * c.h
    on = line(d, c.px(width) * 0.6, 0.8) * dashes(c.u * c.w, c.px(every))
    return on


def stitch_u(c, u0, every=0.012, width=0.0015):
    d = (c.u - u0) * c.w
    d = (d + c.w / 2) % c.w - c.w / 2
    return line(d, c.px(width) * 0.6, 0.8) * dashes(c.v * c.h, c.px(every))


def edge_band(c, v0, v1, soft=1.5):
    return np.clip((c.v * c.h - v0 * c.h) / soft, 0, 1) * np.clip((v1 * c.h - c.v * c.h) / soft, 0, 1)


def leather(c, col, grain=0.06, wear=0.12, seed=0):
    h, w = c.h, c.w
    s = c.seed + seed
    out = rgb(col, h, w)
    g = fbm(h, w, s, base=c.px(0.03))
    fine = noise(h, w, 0.8, s + 9)
    out *= (1 + grain * g + 0.03 * fine)[..., None]
    # worn, lighter edges at the top and bottom of the piece, darker creases
    ed = np.minimum(c.v, 1 - c.v)
    out *= (1 + wear * np.exp(-ed * c.h / c.px(0.012)) * (0.6 + 0.4 * noise(h, w, 2, s + 4)))[..., None]
    cr = noise(h, w, c.px(0.008), s + 21, aniso=(0.25, 1.0))
    out *= (1 - 0.10 * np.clip(cr - 1.0, 0, 2))[..., None]
    out *= baked_light(c, 0.2)[..., None]
    return out


def metal(c, col, seed=0, scratches=0.08, hi=0.3):
    h, w = c.h, c.w
    s = c.seed + seed
    out = rgb(col, h, w)
    br = noise(h, w, 1.2, s, aniso=(0.15, 3.0))
    out *= (1 + 0.05 * br + 0.06 * fbm(h, w, s + 5, base=c.px(0.04)))[..., None]
    # painted specular: a bright band where the surface faces up and toward the viewer
    spec = np.clip(c.ny * 0.7 + 0.3 - 0.3 * np.abs(c.N[..., 0]), 0, 1) ** 3
    out += (hi * spec)[..., None]
    sc = np.clip(noise(h, w, 0.7, s + 8, aniso=(0.2, 4.0)) - 2.2, 0, 1)
    out += (scratches * sc)[..., None]
    ed = np.minimum(c.v, 1 - c.v)
    out *= (1 - 0.25 * np.exp(-ed * c.h / c.px(0.006)))[..., None]
    out *= baked_light(c, 0.15)[..., None]
    return out


def rivets(c, out, v0, every, col=(0.75, 0.72, 0.66), r=0.004):
    uu = c.u * c.w
    vv = (c.v - v0) * c.h
    cu = (uu % c.px(every)) - c.px(every) / 2
    d = np.sqrt(cu ** 2 + vv ** 2)
    m = np.clip(1 - (d - c.px(r)) / 1.2, 0, 1)
    sh = np.clip(1 - (np.sqrt(cu ** 2 + (vv + c.px(r) * 0.6) ** 2) - c.px(r)) / 1.5, 0, 1) * (1 - m)
    out[:] = out * (1 - 0.35 * sh[..., None])
    out[:] = out * (1 - m[..., None]) + np.asarray(col) * (0.8 + 0.4 * np.clip(-cu / max(c.px(r), 1), -1, 1))[..., None] * m[..., None]
    return out


def tmul(k, vec):
    """Brighten/darken by k (array) and shift hue toward vec only where k is non-zero."""
    k = np.asarray(k)[..., None]
    v = np.asarray(vec, dtype=float)
    return (1 + k) * (1 + np.abs(k) * (v - 1) * 4.0)


def pack(rgb_, a):
    a = np.broadcast_to(np.asarray(a, dtype=float), rgb_.shape[:2])
    return np.concatenate([np.clip(rgb_, 0, 1), a[..., None]], axis=-1)


def gray(val, tintcol=(1.0, 1.0, 1.0)):
    return val[..., None] * np.asarray(tintcol)


# ------------------------------------------------------------------ region painters
def p_linen(c, laces=False, side_seam=True):
    val = cloth(c, 0.52, 0.08, 0.035)
    # seams down the sides, a hem at the bottom with stitches, a neckline edge
    if side_seam:
        for u0 in (0.25, 0.75):
            d = ((c.u - u0) * c.w + c.w / 2) % c.w - c.w / 2
            val *= 1 - 0.14 * line(d, 0.6, 1.5)
    val *= 1 - 0.18 * np.exp(-c.v * c.h / c.px(0.012))
    val *= 1 - 0.16 * np.exp(-(1 - c.v) * c.h / c.px(0.01))
    val += 0.10 * stitch_v(c, 0.025)
    out = gray(val)
    a = np.ones((c.h, c.w))
    if laces:
        # a laced slit at the front of the neck: two eyelet rows with a criss-cross cord
        top = c.y > (c.y.max() - 0.13)
        du = ((c.u - 0.5) * c.w)
        cord = np.abs(np.abs(du) - c.px(0.012) * np.abs(np.sin((c.y * 1000 / 18.0) * math.pi))) < max(1.2, c.px(0.0025))
        m = (top & cord & (np.abs(du) < c.px(0.016))).astype(float)
        m = ndimage.gaussian_filter(m, 0.6)
        out = out * (1 - m[..., None]) + np.array([0.28, 0.2, 0.13]) * m[..., None]
        a = a * (1 - np.clip(m * 1.5, 0, 1))
    return pack(out, a)


def p_hood(c):
    """Heavy wool: broad soft folds running down from the crown, a turned edge round the face."""
    val = cloth(c, 0.5, 0.13, 0.025, seed=21)
    val *= 1 - 0.18 * smooth(0.85, 1.0, c.v)          # the inside of the turned edge
    val += 0.06 * smooth(0.8, 0.9, c.v) * smooth(1.0, 0.9, c.v)
    return pack(gray(val), 1.0)


def p_mantle(c):
    val = cloth(c, 0.5, 0.12, 0.025, seed=22)
    val *= 1 - 0.2 * np.exp(-c.v * c.h / c.px(0.014))   # shadow under the hem
    val += 0.08 * stitch_v(c, 0.035)
    return pack(gray(val), 1.0)


def p_tunic(c):
    val = cloth(c, 0.5, 0.11, 0.03, seed=1)
    # deep fold shadows in the skirt of the tunic
    low = smooth(1.0, 0.75, c.y)
    f = np.sin(c.u * math.pi * 2 * 9 + noise(c.h, c.w, 6, c.seed + 2) * 0.8)
    val += 0.07 * low * f
    val *= 1 - 0.22 * np.exp(-c.v * c.h / c.px(0.016))
    val += 0.10 * stitch_v(c, 0.03) + 0.06 * stitch_v(c, 0.045)
    for u0 in (0.25, 0.75):
        d = ((c.u - u0) * c.w + c.w / 2) % c.w - c.w / 2
        val *= 1 - 0.16 * line(d, 0.6, 1.5)
    # an embroidered band round the hem (tinted with the accent shade of the cloth)
    band = edge_band(c, 0.055, 0.085)
    val = val * (1 - 0.25 * band) + 0.08 * band * dashes(c.u * c.w, c.px(0.02), 0.5)
    return pack(gray(val), 1.0)


def p_sleeve(c, cuff=True):
    val = cloth(c, 0.5, 0.08, 0.035, seed=2)
    # wrinkles bunch at the elbow
    el = np.exp(-((c.v - 0.45) * c.h / c.px(0.05)) ** 2)
    val += 0.08 * el * np.sin(c.v * c.h / c.px(0.008) + noise(c.h, c.w, 3, c.seed) * 1.2)
    if cuff:
        val *= 1 - 0.2 * np.exp(-c.v * c.h / c.px(0.01))
        val += 0.1 * stitch_v(c, 0.03)
    # seam under the arm
    d = ((c.u - 0.0) * c.w + c.w / 2) % c.w - c.w / 2
    val *= 1 - 0.14 * line(d, 0.6, 1.4)
    return pack(gray(val), 1.0)


def p_trousers(c):
    val = cloth(c, 0.5, 0.1, 0.04, seed=3)
    # creases behind the knee and above the boot, a patched knee
    val += 0.07 * np.exp(-((c.y - 0.36) / 0.04) ** 2) * np.sin(c.u * 60)
    knee = np.exp(-(((c.y - 0.5) / 0.055) ** 2 + ((np.abs(c.u - 0.5) * c.w) / c.px(0.045)) ** 2) ** 2)
    patch = (knee > 0.5).astype(float)
    patch = ndimage.gaussian_filter(patch, 0.7)
    val = val * (1 - 0.06 * patch)
    ring = np.clip(patch * (1 - patch) * 4, 0, 1)
    val += 0.05 * ring * dashes(c.u * c.w + c.v * c.h, c.px(0.008))
    for u0 in (0.0,):
        d = ((c.u - u0) * c.w + c.w / 2) % c.w - c.w / 2
        val *= 1 - 0.12 * line(d, 0.6, 1.4)
    return pack(gray(val), 1.0)


def p_seat(c):
    val = cloth(c, 0.5, 0.06, 0.04, seed=4)
    d = (c.u - 0.5) * c.w
    val *= 1 - 0.18 * line(d, 0.6, 1.2) * (c.y < c.y.max() - 0.02)
    val += 0.08 * stitch_u(c, 0.5 + 0.012 * c.w / c.w)
    return pack(gray(val), 1.0)


def p_skirt(c):
    val = cloth(c, 0.5, 0.06, 0.03, seed=5)
    th = np.array([theta_of_u(u) for u in c.u[0]])[None, :]
    val += 0.09 * np.sin(th * 8.0) * smooth(0.95, 0.2, c.y)
    val *= 1 - 0.2 * np.exp(-c.v * c.h / c.px(0.012))
    band = edge_band(c, 0.03, 0.06)
    val = val * (1 - 0.22 * band)
    val += 0.1 * stitch_v(c, 0.022)
    return pack(gray(val), 1.0)


def p_trim(c):
    val = cloth(c, 0.52, 0.03, 0.06, seed=6)
    zig = np.abs(((c.u * c.w / c.px(0.02)) % 1.0) - 0.5) * 2
    pat = line((c.v - 0.5) * c.h - (zig - 0.5) * c.h * 0.5, 0.7, 1.0)
    val = val * (1 - 0.25 * pat) + 0.0
    val += 0.18 * (np.abs(c.v - 0.5) > 0.38)
    return pack(gray(val), 1.0)


def p_bodice(c):
    val = cloth(c, 0.5, 0.05, 0.03, seed=7)
    # boned panels and a laced front
    for u0 in (0.38, 0.62, 0.25, 0.75, 0.12, 0.88):
        d = (c.u - u0) * c.w
        val *= 1 - 0.18 * line(d, 0.5, 1.3)
        val += 0.05 * line(d - 1.5, 0.4, 1.0)
    out = gray(val)
    du = (c.u - 0.5) * c.w
    zz = c.y * 1000 / 22.0
    cord = np.abs(np.abs(du) - c.px(0.016) * np.abs(((zz % 1.0) - 0.5) * 2)) < max(1.0, c.px(0.0028))
    m = (cord & (np.abs(du) < c.px(0.019))).astype(float)
    gap = (np.abs(du) < c.px(0.012)).astype(float) * 0.5
    m = ndimage.gaussian_filter(m, 0.6)
    out = out * (1 - 0.4 * gap[..., None])
    a = np.ones((c.h, c.w))
    out = out * (1 - m[..., None]) + np.array([0.86, 0.80, 0.66]) * m[..., None]
    a = a * (1 - np.clip(1.5 * m, 0, 1))
    eye = (np.abs(np.abs(du) - c.px(0.019)) < c.px(0.004)) & ((zz % 1.0) < 0.25)
    e = ndimage.gaussian_filter(eye.astype(float), 0.5)
    out = out * (1 - e[..., None]) + np.array([0.7, 0.62, 0.4]) * e[..., None]
    a = a * (1 - np.clip(1.5 * e, 0, 1))
    return pack(out, a)


LEATHER = (0.42, 0.27, 0.16)
LEATHER_D = (0.27, 0.17, 0.10)
BOOT = (0.36, 0.23, 0.14)
STEEL = (0.58, 0.60, 0.63)
IRON = (0.34, 0.34, 0.36)
BRASS = (0.74, 0.57, 0.28)


def p_leather(c, col=LEATHER, stitches=True, seed=0):
    out = leather(c, col, seed=seed)
    if stitches:
        st = stitch_v(c, 0.06) + stitch_v(c, 0.94)
        out = out * (1 - 0.3 * st[..., None]) + np.array([0.62, 0.5, 0.36]) * 0.3 * st[..., None]
    return pack(out, 0.0)


def p_jerkin(c):
    out = leather(c, (0.40, 0.26, 0.15), seed=11)
    # panels: side seams, a shoulder yoke, stitched edges, three buckled straps across the front
    for u0 in (0.25, 0.75, 0.38, 0.62):
        d = ((c.u - u0) * c.w + c.w / 2) % c.w - c.w / 2
        out *= (1 - 0.25 * line(d, 0.6, 1.4))[..., None]
    st = stitch_v(c, 0.05) + stitch_v(c, 0.955)
    out = out * (1 - 0.35 * st[..., None]) + 0.35 * st[..., None] * np.array([0.66, 0.55, 0.40])
    du = (c.u - 0.5) * c.w
    ytop = c.y.max()
    for k in range(3):
        yc = ytop - 0.17 - k * 0.11
        strap = (np.abs(c.y - yc) < 0.011) & (np.abs(du) < c.px(0.055))
        s = ndimage.gaussian_filter(strap.astype(float), 0.6)
        out = out * (1 - s[..., None]) + np.array(LEATHER_D) * (0.9 + 0.2 * np.clip(c.ny, -1, 1))[..., None] * s[..., None]
        bk = (np.abs(c.y - yc) < 0.014) & (np.abs(du - c.px(0.012)) < c.px(0.009))
        hole = (np.abs(c.y - yc) < 0.007) & (np.abs(du - c.px(0.012)) < c.px(0.004))
        b_ = ndimage.gaussian_filter((bk & ~hole).astype(float), 0.5)
        out = out * (1 - b_[..., None]) + np.array(BRASS) * b_[..., None]
    out *= (1 - 0.35 * np.exp(-(np.abs(du) / c.px(0.004)) ** 2) * (c.v > 0.1))[..., None]
    return pack(out, 0.0)


def p_belt(c):
    out = leather(c, (0.30, 0.19, 0.11), seed=12)
    st = stitch_v(c, 0.2) + stitch_v(c, 0.8)
    out = out * (1 - 0.3 * st[..., None]) + 0.3 * st[..., None] * np.array([0.6, 0.48, 0.32])
    # punched holes beside the buckle
    du = (c.u - 0.5) * c.w
    for k in range(1, 5):
        d = np.sqrt((du - c.px(0.04 + 0.025 * k)) ** 2 + ((c.v - 0.5) * c.h) ** 2)
        hole = np.clip(1 - (d - c.px(0.003)) / 1.0, 0, 1)
        out *= (1 - 0.6 * hole)[..., None]
    return pack(out, 0.0)


def p_boot(c, part):
    col = BOOT if part != 'boot_sole' else (0.17, 0.12, 0.09)
    out = leather(c, col, wear=0.18, seed={'boot_shaft': 1, 'boot_cuff': 2, 'boot_foot': 3, 'boot_sole': 4}[part])
    if part == 'boot_shaft':
        # creases round the ankle and a back seam
        out *= (1 - 0.12 * np.clip(np.sin(c.v * 50) * np.exp(-((c.y - 0.12) / 0.03) ** 2), 0, 1))[..., None]
        d = ((c.u - 0.0) * c.w + c.w / 2) % c.w - c.w / 2
        out *= (1 - 0.25 * line(d, 0.6, 1.4))[..., None]
        st = stitch_u(c, 0.0 + 2.0 / c.w)
        out += (0.15 * st)[..., None] * np.array([0.6, 0.5, 0.35])
    if part == 'boot_cuff':
        out *= (1.08 - 0.25 * np.exp(-c.v * c.h / c.px(0.01)))[..., None]
        st = stitch_v(c, 0.85)
        out += (0.15 * st)[..., None] * np.array([0.6, 0.5, 0.35])
    if part == 'boot_foot':
        # toe cap seam and a scuffed toe
        out *= (1 - 0.25 * line((c.v - 0.62) * c.h, 0.6, 1.3) * (c.y > 0.04))[..., None]
        out *= (1 + 0.15 * smooth(0.75, 1.0, c.v) * np.clip(noise(c.h, c.w, 1.5, 3), 0, 2))[..., None]
    if part == 'boot_sole':
        out *= (1 - 0.2 * (c.y < 0.004))[..., None]
    return pack(out, 0.0)


def p_metal(c, col=STEEL, rim=True, riv=0.0):
    out = metal(c, col, seed=1)
    if rim:
        rb = edge_band(c, 0.0, 0.07) + edge_band(c, 0.93, 1.0)
        out = out * (1 - 0.25 * rb[..., None]) + np.array(BRASS) * 0.25 * rb[..., None]
    if riv:
        out = rivets(c, out, 0.12, riv)
    return pack(out, 0.0)


def p_cuirass(c):
    out = metal(c, STEEL, seed=3, hi=0.35)
    # a central ridge, a gilded neck edge and rivets along the hem
    du = (c.u - 0.5) * c.w
    out += (0.18 * np.exp(-(du / c.px(0.006)) ** 2) * (c.v > 0.3))[..., None]
    out *= (1 - 0.12 * np.exp(-((np.abs(du) - c.px(0.01)) / c.px(0.004)) ** 2))[..., None]
    rb = edge_band(c, 0.95, 1.0)
    out = out * (1 - 0.6 * rb[..., None]) + np.array(BRASS) * 0.6 * rb[..., None]
    out = rivets(c, out, 0.04, 0.05)
    return pack(out, 0.0)


def p_pickhead(c):
    # dark forged iron: a matte body, faint hammer scale, and only a narrow ground edge at the tips
    val = 0.27 + 0.05 * fbm(c.h, c.w, c.seed, base=c.px(0.02))
    spec = np.clip(c.ny * 0.6 + 0.4, 0, 1) ** 3
    val = val * baked_light(c, 0.2) + 0.06 * spec
    sc = np.clip(noise(c.h, c.w, 0.7, 4, aniso=(0.2, 4.0)) - 2.0, 0, 1)
    val += 0.06 * sc
    # a narrow ground edge: the last centimetre of the spike and the chisel's cutting lip
    val += 0.42 * np.maximum(smooth(0.312, 0.33, -c.z), smooth(0.289, 0.30, c.z))
    return pack(gray(val), 1.0)


def p_wood(c):
    out = rgb((0.50, 0.34, 0.20), c.h, c.w)
    g = noise(c.h, c.w, 1.0, c.seed, aniso=(8.0, 0.4))
    out *= (1 + 0.12 * g + 0.06 * fbm(c.h, c.w, c.seed + 1, base=c.px(0.03)))[..., None]
    knots = np.clip(noise(c.h, c.w, 2.5, c.seed + 5) - 2.3, 0, 1)
    out *= (1 - 0.35 * knots)[..., None]
    out *= baked_light(c, 0.2)[..., None]
    return pack(out, 0.0)


def p_wrap(c):
    out = leather(c, (0.33, 0.21, 0.12), seed=13)
    spiral = np.sin((c.u * c.w * 0.5 + c.v * c.h) / max(c.px(0.012), 1.0) * math.pi)
    out *= (1 - 0.22 * np.clip(-spiral, 0, 1) ** 0.5)[..., None]
    return pack(out, 0.0)


def p_blade(c):
    out = metal(c, (0.72, 0.74, 0.78), seed=5, hi=0.25, scratches=0.04)
    # a bright honed edge, a darker fuller down the middle
    out += (0.18 * smooth(0.6, 0.9, np.abs(np.cos(c.u * 2 * math.pi))))[..., None]
    out *= (1 - 0.15 * np.exp(-(np.abs(c.u - 0.25) * c.w / 1.5) ** 2) - 0.15 * np.exp(-(np.abs(c.u - 0.75) * c.w / 1.5) ** 2))[..., None]
    return pack(out, 0.0)


# ------------------------------------------------------------------ skin
def p_face(c, b):
    """The face: painted in (theta, t) head coordinates, matching head.py's landmarks."""
    th = np.array([theta_of_u(u, HD.DENSE) for u in c.u[0]])[None, :].repeat(c.h, 0)
    t = np.interp(c.v, HD.V_V, HD.V_T)
    a = np.abs(th)
    m = b == 'm'
    # metric face-plane coordinates around the front
    X = th * 0.092
    Y = HD.shape_t(t) * HD.HEAD_POS[b][1]
    s = c.seed
    val = 0.495 + 0.014 * fbm(c.h, c.w, s, base=6) + 0.01 * noise(c.h, c.w, 1.0, s + 1)
    col = gray(val, (1.04, 0.99, 0.95))
    tint = np.ones((c.h, c.w))

    def blend(mask, color, alpha_to=None):
        nonlocal col, tint
        mask = np.clip(mask, 0, 1)
        col = col * (1 - mask[..., None]) + np.asarray(color) * mask[..., None]
        if alpha_to is not None:
            tint = tint * (1 - mask) + alpha_to * mask
    # warm cheeks, nose and ears; cool shadow under the jaw; the scalp a touch darker
    col *= tmul((0.06 * gauss(a, 0.75, 0.35) * gauss(t, 0.5, 0.08)), [1.0, 0.96, 0.95])
    col *= tmul((0.06 * gauss(th, 0, 0.12) * gauss(t, 0.47, 0.06)), [1.02, 0.95, 0.94])
    col *= (1 - 0.05 * smooth(0.12, -0.1, t))[..., None]
    # the shadow the jaw casts on the neck: a soft edge just under the jawline that fades down the
    # throat, so the neck reads as skin joining the chest rather than a dark post
    col *= (1 - 0.12 * smooth(0.03, -0.03, t) * smooth(-0.24, -0.08, t) * (0.6 + 0.4 * smooth(0.3, 1.2, a)))[..., None]
    col *= (1 - 0.06 * smooth(0.82, 1.0, t))[..., None]
    if m:
        # a shaved shadow on the jaw and upper lip
        stub = gauss(a, 0.0, 1.3) * smooth(0.42, 0.30, t) * smooth(-0.1, 0.05, t) * (1 - 0.7 * gauss(th, 0, 0.3) * gauss(t, 0.32, 0.03))
        col *= tmul(-(0.09 * stub), [1.0, 1.0, 1.03])
    # eye sockets and lids: soft shadow above and below
    for sg in (-1, 1):
        ex, ey = sg * 0.42 * 0.092, HD.shape_t(0.622) * HD.HEAD_POS[b][1]
        dx, dy = X - ex, Y - ey
        sock = np.exp(-((dx / 0.022) ** 2 + (dy / 0.016) ** 2))
        col *= tmul(-(0.2 * sock), [1.0, 0.96, 0.97])
        # almond eye: white, iris, pupil, a dark upper lid line and lashes
        hw, hh = (0.0145 if m else 0.0155), (0.0058 if m else 0.0066)
        lid = dy - hh * (1 - (dx / hw) ** 2) * 1.0
        low = dy + hh * 0.75 * (1 - (dx / hw) ** 2)
        inside = (np.abs(dx) < hw) & (lid < 0) & (low > 0)
        ins = ndimage.gaussian_filter(inside.astype(float), 0.6)
        blend(ins, (0.83, 0.80, 0.76), 0.0)
        ir = np.sqrt((dx - sg * 0.0005) ** 2 + (dy + 0.0004) ** 2)
        iris = np.clip(1 - (ir - 0.0042) / 0.0008, 0, 1) * ins
        iris_col = np.array([0.30, 0.22, 0.14]) * (1 - 0.35 * np.clip(1 - ir / 0.0042, 0, 1)[..., None]) + 0.0
        col = col * (1 - iris[..., None]) + iris_col * iris[..., None]
        pup = np.clip(1 - (ir - 0.0018) / 0.0006, 0, 1) * ins
        blend(pup, (0.05, 0.04, 0.04))
        cat = np.clip(1 - (np.sqrt((dx + sg * 0.0016) ** 2 + (dy - 0.0016) ** 2) - 0.0007) / 0.0005, 0, 1) * ins
        blend(cat, (0.95, 0.93, 0.9))
        lidline = np.clip(1 - np.abs(lid) / 0.0011, 0, 1) * (np.abs(dx) < hw * 1.08)
        lash = lidline * (1.0 if not m else 0.8)
        if not m:
            # a little wing of lashes at the outer corner
            wing = np.clip(1 - np.abs(dy - 0.0035 * (np.abs(dx) - hw) / 0.004) / 0.001, 0, 1) * (np.abs(dx) > hw * 0.8) * (np.abs(dx) < hw * 1.25) * (dx * sg < 0)
            lash = np.maximum(lash, wing)
        blend(lash, (0.10, 0.07, 0.06), 0.0)
        crease = np.clip(1 - np.abs(lid - 0.0042) / 0.0012, 0, 1) * (np.abs(dx) < hw)
        col *= (1 - 0.12 * crease)[..., None]
        lowl = np.clip(1 - np.abs(low) / 0.001, 0, 1) * (np.abs(dx) < hw)
        col *= (1 - 0.15 * lowl)[..., None]
        # brows: thick on the men, arched on the women; hair-coloured (alpha 0.5)
        bx = dx * sg * -1
        arch = 0.0105 + (0.0025 if not m else 0.0012) * (1 - ((bx + 0.002) / 0.016) ** 2)
        thick = (0.0034 if m else 0.002) * np.clip(1 - np.abs(bx + 0.004) / 0.02, 0.35, 1)
        brow = np.clip(1 - np.abs(dy - arch) / thick, 0, 1) * (np.abs(dx) < 0.0175) * (bx > -0.016)
        brow = brow * (0.75 + 0.25 * noise(c.h, c.w, 0.6, s + 7, aniso=(1.0, 0.3)))
        brow = ndimage.gaussian_filter(np.clip(brow, 0, 1), 0.5)
        col = col * (1 - brow[..., None]) + np.array([0.30, 0.30, 0.30]) * brow[..., None]
        tint = tint * (1 - brow) + 0.5 * brow
    # nose: nostrils and a shaded underside
    for sg in (-1, 1):
        nx = X - sg * 0.0085
        ny = Y - HD.shape_t(0.44) * HD.HEAD_POS[b][1]
        nos = np.exp(-((nx / 0.0026) ** 2 + (ny / 0.0016) ** 2))
        col *= tmul(-(0.35 * nos), [1.0, 0.92, 0.92])
    col *= (1 - 0.22 * gauss(th, 0, 0.2) * gauss(t, 0.425, 0.014))[..., None]
    # the sides of the nose and the fold from nose to mouth
    col *= (1 - 0.13 * gauss(a, 0.15, 0.05) * smooth(0.42, 0.48, t) * smooth(0.68, 0.58, t))[..., None]
    col *= (1 - 0.08 * gauss(a - (0.22 + 0.9 * (0.45 - np.clip(t, 0.3, 0.45))), 0.0, 0.04) * smooth(0.30, 0.34, t) * smooth(0.46, 0.42, t))[..., None]
    # lips: a red-brown upper and fuller lower lip, a dark line between
    mx = X / (0.024 if m else 0.026)
    up_ = (Y - HD.shape_t(0.352) * HD.HEAD_POS[b][1]) / 0.0042
    lo_ = (Y - HD.shape_t(0.292) * HD.HEAD_POS[b][1]) / (0.0048 if m else 0.0056)
    lips = (np.exp(-(mx ** 2) ** 2 - up_ ** 2) * 0.9 + np.exp(-(mx ** 2) ** 1.5 - lo_ ** 2)).clip(0, 1)
    lip_col = np.array([1.0, 0.72, 0.70]) if m else np.array([1.05, 0.62, 0.64])
    col = col * (1 - lips[..., None] * 0.75) + col * lip_col * lips[..., None] * 0.75
    col *= (1 - 0.12 * np.exp(-(mx ** 2) ** 2 - up_ ** 2))[..., None]
    mline = np.clip(1 - np.abs((Y - HD.shape_t(0.322) * HD.HEAD_POS[b][1])) / 0.0011, 0, 1) * np.clip(1 - np.abs(mx) ** 4, 0, 1)
    col *= (1 - 0.65 * mline)[..., None]
    col *= (1 + 0.06 * np.exp(-((Y - HD.shape_t(0.292) * HD.HEAD_POS[b][1] - 0.002) / 0.002) ** 2 - mx ** 4))[..., None]
    # hand-painted planes: light down the nose bridge and forehead, shade under the cheekbones and lip
    col *= (1 + 0.07 * gauss(th, 0, 0.1) * smooth(0.45, 0.6, t) * smooth(0.85, 0.7, t))[..., None]
    col *= (1 + 0.05 * gauss(th, 0, 0.5) * gauss(t, 0.8, 0.06))[..., None]
    col *= (1 - 0.15 * gauss(a, 0.75, 0.25) * gauss(t, 0.40, 0.05))[..., None]
    col *= (1 - 0.18 * gauss(th, 0, 0.35) * gauss(t, 0.255, 0.02))[..., None]
    col *= (1 - 0.06 * gauss(a, 0.95, 0.3) * gauss(t, 0.62, 0.06))[..., None]
    # the sides of the face turn away from the light; the jaw line and temples carry a painted shadow
    col *= (1 - 0.24 * smooth(0.7, 1.5, a) * smooth(0.95, 0.75, t))[..., None]
    col *= (1 - 0.18 * gauss(a, 1.1, 0.35) * gauss(t, 0.12, 0.06))[..., None]
    col *= (1 - 0.10 * gauss(a, 0.18, 0.06) * gauss(t, 0.53, 0.07))[..., None]
    if not m:
        blush = gauss(a, 0.7, 0.22) * gauss(t, 0.47, 0.06)
        col *= tmul((0.07 * blush), [1.0, 0.95, 0.95])
    col *= baked_light(c, 0.08)[..., None]
    return pack(col, tint)


def p_skin(c, knuckles=False):
    val = 0.5 + 0.02 * fbm(c.h, c.w, c.seed, base=5)
    col = gray(val, (1.04, 0.99, 0.95))
    if knuckles:
        col *= tmul((0.05 * np.sin(c.v * math.pi * 2)), [1.02, 0.97, 0.96])
        # fingernail tips are lighter
        col *= (1 + 0.08 * smooth(0.8, 1.0, c.v))[..., None]
    col *= baked_light(c, 0.12)[..., None]
    return pack(col, 1.0)


def p_hair(c, crown_v=0.0, locks=False):
    h, w = c.h, c.w
    s = c.seed
    # strands: long streaks along v, clumped; a sheen band; darker roots and lighter tips
    st = noise(h, w, 0.9, s, aniso=(6.0, 0.35))
    cl = noise(h, w, 2.5, s + 1, aniso=(4.0, 0.6))
    val = 0.5 + 0.09 * st + 0.08 * cl
    sheen = np.exp(-((c.v - 0.32) / 0.08) ** 2) * (0.6 + 0.4 * noise(h, w, 3, s + 2, aniso=(1, 0.3)))
    val += 0.12 * sheen
    val *= 1 - 0.2 * smooth(0.75, 1.0, c.v)
    gaps = np.clip(cl - 1.0, 0, 2)
    val *= 1 - 0.18 * gaps
    if locks:
        # the same swept locks as the shell geometry (hair.py): dark partings between, a lit crest on each
        import hair as HR
        th = np.array([theta_of_u(u, 0.35) for u in c.u[0]])[None, :].repeat(h, 0)
        ph = np.abs(np.sin(th * HR.LOCKS * 0.5 + np.clip(c.v / 0.9, 0, 1) * HR.SWEEP))
        k = smooth(0.0, 0.35, c.v)
        val *= 1 - 0.32 * k * (1 - ph) ** 3
        val *= 1 + 0.10 * k * ph ** 6
    val *= baked_light(c, 0.12)
    return pack(gray(val), 1.0)


CREAM = (0.80, 0.75, 0.63)


def _seam(c, u0, k=0.14, w=0.6, soft=1.5):
    d = ((c.u - u0) * c.w + c.w / 2) % c.w - c.w / 2
    return 1 - k * line(d, w, soft)


def p_work_shirt(c):
    """Cream linen: matte, broad soft folds, blousing gathered above the belt, side seams."""
    val = cloth(c, 0.5, 0.06, 0.02, seed=21)
    # the shirt bags out over the belt: a few broad horizontal folds at the waist
    wz = smooth(0.86, 0.92, c.y) * smooth(1.06, 0.98, c.y)
    val += 0.07 * wz * np.sin((c.y - 0.9) / 0.022 * math.pi + 0.8 * noise(c.h, c.w, c.px(0.03), c.seed + 4))
    # diagonal pull folds from the chest toward the waist
    val += 0.035 * smooth(1.08, 1.2, c.y) * smooth(1.42, 1.3, c.y) * np.sin(c.u * math.pi * 12 + c.y * 30)
    for u0 in (0.25, 0.75):
        val *= _seam(c, u0)
    val *= 1 - 0.16 * np.exp(-c.v * c.h / c.px(0.01))
    val += 0.06 * stitch_v(c, 0.02)
    out = gray(val / 0.5) * np.asarray(CREAM)
    return pack(out, 0.0)


def p_work_sleeve(c):
    val = cloth(c, 0.5, 0.05, 0.02, seed=22)
    # broad folds bunched round the elbow (low on the sleeve), a few long ones down from the shoulder
    el = np.exp(-((c.v - 0.18) / 0.12) ** 2)
    val += 0.09 * el * np.sin(c.v * 26.0 + c.u * 5.0 + noise(c.h, c.w, c.px(0.02), c.seed) * 0.9)
    val += 0.03 * np.sin(c.u * math.pi * 8) * smooth(0.4, 0.8, c.v)
    val *= _seam(c, 0.0)
    val *= 1 - 0.12 * np.exp(-c.v * c.h / c.px(0.008))
    out = gray(val / 0.5) * np.asarray(CREAM)
    return pack(out, 0.0)


def p_cuff_roll(c):
    """A rolled cuff: two layers of folded linen, the lower edge in shadow, the top lip catching light."""
    val = cloth(c, 0.5, 0.03, 0.02, seed=23)
    val *= 0.82 + 0.25 * smooth(0.1, 0.55, c.v) - 0.12 * np.exp(-((c.v - 0.55) / 0.06) ** 2)
    val *= 1 + 0.08 * np.exp(-((c.v - 0.8) / 0.08) ** 2)
    val += 0.03 * np.sin(c.u * math.pi * 6 + c.v * 3)
    out = gray(val / 0.5) * np.asarray(CREAM)
    return pack(out, 0.0)


def p_collar(c):
    val = cloth(c, 0.52, 0.02, 0.02, seed=24)
    val *= 0.88 + 0.16 * c.v
    val += 0.05 * stitch_v(c, 0.7)
    return pack(gray(val / 0.5) * np.asarray(CREAM), 0.0)


def _tinted_leather(c, base=0.5, seed=0, wear=0.10):
    """Leather painted around mid grey so the player's colour tints it (alpha 1)."""
    out = leather(c, (base, base, base), seed=seed, wear=0.0)
    lum = out.mean(axis=-1)
    ed = np.minimum(c.v, 1 - c.v)
    lum = lum * (1 + wear * np.exp(-ed * c.h / c.px(0.014)) * (0.5 + 0.5 * np.clip(noise(c.h, c.w, 2, c.seed + 6), -1, 2)))
    return lum


def p_vest(c):
    """The leather vest: side seams, a shoulder yoke across the back, darker stitched seams, a front
    closure with brass toggles, worn lighter edges and a few creases at the waist."""
    val = _tinted_leather(c, 0.5, seed=31)
    th = np.array([theta_of_u(u) for u in c.u[0]])[None, :].repeat(c.h, 0)
    a = np.abs(th)
    for u0 in (0.25, 0.75):
        val *= _seam(c, u0, 0.3, 0.7, 1.4)
    # back yoke: a curved seam across the shoulder blades, the yoke a touch darker
    ytop = c.y.max()
    yoke_y = ytop - 0.16 + 0.03 * np.cos(th)
    back = smooth(1.6, 2.2, a)
    yk = line((c.y - yoke_y) * c.ppm, 0.7, 1.4) * back
    val *= 1 - 0.32 * yk
    val *= 1 - 0.07 * back * (c.y > yoke_y)
    val += 0.07 * stitch_u_y(c, yoke_y - 0.006) * back
    # waist creases (front and sides)
    cr = np.exp(-((c.y - 1.06) / 0.035) ** 2) * (np.sin(c.u * math.pi * 20 + c.y * 40) > 0.6)
    val *= 1 - 0.08 * ndimage.gaussian_filter(cr.astype(float), 1.0)
    # front edges of the opening: a dark seam line and edge stitching either side
    du = (c.u - 0.5) * c.w
    val *= 1 - 0.38 * np.exp(-(du / c.px(0.004)) ** 2)
    val += 0.07 * (line(np.abs(du) - c.px(0.012), 0.4, 0.8) * dashes(c.v * c.h, c.px(0.012)))
    val = val * baked_light(c, 0.12)
    out = gray(val)
    alpha = np.ones((c.h, c.w))
    # brass toggles down the front
    for k in range(3):
        yc = ytop - 0.27 - k * 0.075
        d = np.sqrt((du * 1.0) ** 2 + ((c.y - yc) * c.ppm) ** 2)
        m = np.clip(1 - (d - c.px(0.006)) / 1.2, 0, 1)
        out = out * (1 - m[..., None]) + np.array(BRASS) * (0.85 + 0.3 * np.clip(c.ny, -1, 1))[..., None] * m[..., None]
        alpha = alpha * (1 - m)
    return pack(out, alpha)


def stitch_u_y(c, y0, every=0.012):
    d = (c.y - y0) * c.ppm
    return line(d, c.px(0.0015) * 0.6, 0.8) * dashes(c.u * c.w, c.px(every))


def p_vest_edge(c):
    val = _tinted_leather(c, 0.42, seed=32, wear=0.18)
    val += 0.07 * stitch_v(c, 0.55)
    return pack(gray(val), 1.0)


def p_quilt(c):
    """Quilted leather pads: a diamond grid of stitched channels, puffed between."""
    out = leather(c, (0.34, 0.21, 0.12), seed=33, wear=0.15)
    g = c.px(0.022)
    a = (c.u * c.w + c.v * c.h) / g
    b = (c.u * c.w - c.v * c.h) / g
    da = np.abs((a % 1.0) - 0.5)
    db = np.abs((b % 1.0) - 0.5)
    ch = np.maximum(np.exp(-((0.5 - da) * g / 1.0) ** 2), np.exp(-((0.5 - db) * g / 1.0) ** 2))
    puff = (1 - np.minimum(0.5 - da, 0.5 - db) * 2)
    out *= (1 - 0.35 * ch)[..., None]
    out *= (0.92 + 0.12 * (1 - puff))[..., None]
    out *= (1 - 0.3 * np.exp(-c.v * c.h / c.px(0.008)))[..., None]
    return pack(out, 0.0)


def painter(region):
    r = region
    if r.startswith('face_'):
        return lambda c: p_face(c, r[-1])
    if r.startswith('ear_') or r == 'arm_skin':
        return lambda c: p_skin(c)
    if r.startswith('hand_'):
        return lambda c: p_skin(c, knuckles=True)
    if r.startswith('hair') and not r.endswith('_x'):
        return lambda c: p_hair(c, locks=True)
    if r.startswith('hair') or r.startswith('beard'):
        return p_hair
    table = {
        'work_shirt': p_work_shirt, 'work_sleeve': p_work_sleeve, 'cuff_roll': p_cuff_roll, 'collar': p_collar, 'vest': p_vest,
        'vest_edge': p_vest_edge, 'quilt': p_quilt, 'hood': p_hood, 'mantle': p_mantle,
        'linen_torso': lambda c: p_linen(c, laces=True), 'under_torso': lambda c: p_linen(c), 'blouse_torso': lambda c: p_linen(c),
        'linen_sleeve': lambda c: p_sleeve(c), 'tunic_torso': p_tunic, 'tunic_sleeve': lambda c: p_sleeve(c), 'trim': p_trim,
        'bodice': p_bodice, 'trousers': p_trousers, 'seat': p_seat, 'skirt': p_skirt,
        'jerkin': p_jerkin, 'belt': p_belt, 'bracer': lambda c: p_leather(c, (0.36, 0.22, 0.13), seed=3),
        'wrap': p_wrap, 'strap': lambda c: p_leather(c, LEATHER_D, seed=4), 'pouch': lambda c: p_leather(c, (0.45, 0.30, 0.18), seed=5),
        'pauldron_leather': lambda c: pack(rivets(c, leather(c, (0.38, 0.24, 0.14), seed=6), 0.1, 0.03), 0.0),
        'buckle': lambda c: pack(metal(c, BRASS, seed=2, hi=0.4), 0.0),
        'boot_shaft': lambda c: p_boot(c, 'boot_shaft'), 'boot_cuff': lambda c: p_boot(c, 'boot_cuff'),
        'boot_foot': lambda c: p_boot(c, 'boot_foot'), 'boot_sole': lambda c: p_boot(c, 'boot_sole'),
        'pauldron_steel': lambda c: p_metal(c, riv=0.03), 'cuirass': p_cuirass, 'fauld': lambda c: p_metal(c, riv=0.04),
        'vambrace': lambda c: p_metal(c), 'greave': lambda c: p_metal(c), 'helm': lambda c: p_metal(c, rim=False, riv=0.03),
        'wood': p_wood, 'pickhead': p_pickhead, 'iron': lambda c: pack(metal(c, IRON, seed=9, hi=0.25), 0.0), 'blade': p_blade,
    }
    return table[r]
