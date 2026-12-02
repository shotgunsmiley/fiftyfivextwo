"""Paper style world tiles: 16 painted, tileable detail patterns (one per world material id, the same
ids as gen/models.py MAT_OF and the classic textures/atlas.png). Grey multipliers: 128 = the model's
own colour, darker = ink and shade, lighter = paper showing through. Every tile carries paper grain.

  python3 gen/paper/world_tiles.py app/paper     -> paper_tiles.png (4x4 tiles of 256 px)
"""
import math
import os
import random
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage

T = 256
INK = 34          # ink line grey (x2 in the shader: about a quarter of the paint colour)


def canvas(v=128):
    return Image.new("L", (T * 3, T * 3), v)


def wrap_draw(img, fn):
    """call fn(draw, ox, oy) for the nine tile copies so shapes cross the edges seamlessly"""
    d = ImageDraw.Draw(img)
    for oy in (0, T, 2 * T):
        for ox in (0, T, 2 * T):
            fn(d, ox, oy)


def crop(img):
    return img.crop((T, T, 2 * T, 2 * T))


def grain(arr, rng, amt=6.0, fib=3.0):
    g = ndimage.gaussian_filter(rng.normal(0, 1, (T, T)), 0.8, mode="wrap")
    f = ndimage.gaussian_filter(rng.normal(0, 1, (T, T)), (0.7, 6.0), mode="wrap")
    return arr + amt * g / g.std() + fib * f / f.std()


def wobble_poly(cx, cy, r, n, rng, jag=0.18):
    pts = []
    a0 = rng.random() * math.tau
    for i in range(n):
        a = a0 + i * math.tau / n + rng.uniform(-0.25, 0.25) * math.tau / n
        rr = r * (1 + rng.uniform(-jag, jag))
        pts.append((cx + math.cos(a) * rr, cy + math.sin(a) * rr))
    return pts


def soft_patches(rng, k=6, amp=10.0):
    n = ndimage.gaussian_filter(rng.normal(0, 1, (T, T)), T / k / 3.0, mode="wrap")
    n = n - n.mean()
    return amp * n / (n.std() + 1e-6)


# ---------------------------------------------------------------- tiles
def t_plain(rng):
    return np.full((T, T), 128.0) + soft_patches(rng, 4, 4)


def t_cloth(rng):
    y, x = np.mgrid[0:T, 0:T]
    w = 128 + 5 * np.sin(x * math.tau / 8) * np.sin(y * math.tau / 8)
    return w + soft_patches(rng, 5, 4)


def t_wood(rng):
    img = canvas(130)
    planks = 4
    h = T / planks
    def f(d, ox, oy):
        r = random.Random(7)
        for i in range(planks):
            y0 = oy + i * h
            # grain strokes
            for k in range(9):
                yy = y0 + r.uniform(6, h - 6)
                x0 = ox + r.uniform(0, T)
                ln = r.uniform(40, 140)
                d.line([(x0, yy), (x0 + ln * 0.5, yy + r.uniform(-2, 2)), (x0 + ln, yy + r.uniform(-3, 3))],
                       fill=int(r.uniform(96, 112)), width=2)
            # a knot now and then
            if r.random() < 0.6:
                kx, ky = ox + r.uniform(20, T - 20), y0 + h / 2
                d.ellipse([kx - 7, ky - 4, kx + 7, ky + 4], outline=INK + 30, width=2)
            d.line([(ox, y0), (ox + T, y0)], fill=INK, width=4)
            # butt joints, staggered
            jx = ox + (i * 97 + 40) % T
            d.line([(jx, y0), (jx, y0 + h)], fill=INK, width=3)
    wrap_draw(img, f)
    return np.asarray(crop(img).filter(ImageFilter.GaussianBlur(0.6)), float)


def stones(rng, rows, jag, gap, light=140, var=10, mortar=None):
    """hand-cut stone blocks in staggered rows, each its own shade, inked round the edges"""
    img = canvas(mortar if mortar is not None else 96)
    h = T / rows
    def f(d, ox, oy):
        r = random.Random(11)
        for i in range(rows):
            x = (i % 2) * r.uniform(20, 50)
            while x < T:
                w = r.uniform(h * 1.1, h * 2.0)
                if x + w > T - h * 0.6:
                    w = T - x
                pts = []
                x0, y0, x1, y1 = ox + x + gap, oy + i * h + gap, ox + x + w - gap, oy + (i + 1) * h - gap
                for (px, py) in ((x0, y0), ((x0 + x1) / 2, y0), (x1, y0), (x1, (y0 + y1) / 2), (x1, y1), ((x0 + x1) / 2, y1), (x0, y1), (x0, (y0 + y1) / 2)):
                    pts.append((px + r.uniform(-jag, jag), py + r.uniform(-jag, jag)))
                d.polygon(pts, fill=int(light + r.uniform(-var, var)), outline=INK, width=3)
                # a chip or crack
                if r.random() < 0.35:
                    cx, cy = (x0 + x1) / 2 + r.uniform(-8, 8), (y0 + y1) / 2
                    d.line([(cx, cy - 6), (cx + 5, cy), (cx + 2, cy + 7)], fill=INK + 40, width=2)
                x += w
    wrap_draw(img, f)
    return np.asarray(crop(img).filter(ImageFilter.GaussianBlur(0.7)), float)


def t_stone(rng):
    return stones(rng, 5, 3.0, 2.0)


def t_cobble(rng):
    """flagstones: irregular cells with dark grout, each stone its own shade, a highlight on top"""
    g = 4
    pts = np.array([[(i + 0.5 + rng.uniform(-0.32, 0.32)) * T / g, (j + 0.5 + rng.uniform(-0.32, 0.32)) * T / g]
                    for i in range(g) for j in range(g)])
    y, x = np.mgrid[0:T, 0:T]
    d1 = np.full((T, T), 1e9)
    d2 = np.full((T, T), 1e9)
    idx = np.zeros((T, T), int)
    for i, (px, py) in enumerate(pts):
        for oy in (-T, 0, T):
            for ox in (-T, 0, T):
                d = np.hypot(x - px - ox, y - py - oy)
                closer = d < d1
                d2 = np.where(closer, d1, np.minimum(d2, d))
                idx = np.where(closer, i, idx)
                d1 = np.where(closer, d, d1)
    edge = d2 - d1
    shade = np.array([rng.uniform(-14, 14) for _ in pts])[idx]
    out = 138 + shade
    out = np.where(edge < 7.0, 128 - 40 * (1 - edge / 7.0), out)
    out = np.where(edge < 3.0, INK + 10, out)
    # a soft highlight along each stone's upper edge
    hi = (edge > 3) & (edge < 9)
    out = out + np.where(hi, 6, 0)
    return ndimage.gaussian_filter(out, 0.6, mode="wrap")


def t_foliage(rng):
    """grass and leaves: soft patches with short inked blade tufts"""
    img = canvas(128)
    def f(d, ox, oy):
        r = random.Random(5)
        for _ in range(70):
            cx, cy = ox + r.uniform(0, T), oy + r.uniform(0, T)
            for k in range(3):
                a = -math.pi / 2 + r.uniform(-0.6, 0.6)
                ln = r.uniform(7, 15)
                d.line([(cx + k * 3, cy), (cx + k * 3 + math.cos(a) * ln, cy + math.sin(a) * ln)], fill=int(r.uniform(88, 104)), width=2)
        for _ in range(22):
            cx, cy = ox + r.uniform(0, T), oy + r.uniform(0, T)
            d.ellipse([cx - 9, cy - 5, cx + 9, cy + 5], fill=int(r.uniform(140, 150)))
    wrap_draw(img, f)
    return np.asarray(crop(img).filter(ImageFilter.GaussianBlur(0.8)), float) + soft_patches(rng, 5, 7)


def t_leaves(rng):
    """layered leaf clusters, each a rounded paper cut with an inked edge and a lighter top"""
    img = canvas(104)
    d = ImageDraw.Draw(img)
    r = random.Random(21)
    blobs = [(r.uniform(0, T), r.uniform(0, T), r.uniform(16, 26), int(r.uniform(124, 150))) for _ in range(46)]
    for oy in (0, T, 2 * T):
        for (x, y, rad, v) in blobs:
            for ox in (0, T, 2 * T):
                cx, cy = ox + x, oy + y
                d.ellipse([cx - rad, cy - rad * 0.8, cx + rad, cy + rad * 0.8], fill=v, outline=INK + 10, width=3)
                d.arc([cx - rad * 0.7, cy - rad * 0.6, cx + rad * 0.5, cy + rad * 0.3], 200, 290, fill=min(255, v + 22), width=3)
    return np.asarray(crop(img).filter(ImageFilter.GaussianBlur(0.6)), float)


def t_dirt(rng):
    img = canvas(128)
    def f(d, ox, oy):
        r = random.Random(9)
        for _ in range(9):
            cx, cy = ox + r.uniform(0, T), oy + r.uniform(0, T)
            rad = r.uniform(3, 6)
            d.polygon(wobble_poly(cx, cy, rad, 7, r), fill=int(r.uniform(138, 150)), outline=INK + 50, width=2)
        for _ in range(60):
            cx, cy = ox + r.uniform(0, T), oy + r.uniform(0, T)
            d.ellipse([cx - 1.4, cy - 1.4, cx + 1.4, cy + 1.4], fill=int(r.uniform(96, 112)))
    wrap_draw(img, f)
    return np.asarray(crop(img).filter(ImageFilter.GaussianBlur(0.6)), float) + soft_patches(rng, 4, 8)


def t_roof(rng):
    """overlapping shingles with rounded ends, inked: each row lies over the top of the one below"""
    img = canvas(100)
    rows = 6
    h = T / rows
    w = T / 6
    d = ImageDraw.Draw(img)
    r = random.Random(3)
    shades = [[int(134 + r.uniform(-10, 10)) for j in range(6)] for i in range(rows)]
    for i in reversed(range(-1, rows * 3 + 1)):
        for j in range(-1, 19):
            x = j * w + (i % 2) * w / 2
            y = i * h
            d.rounded_rectangle([x + 1, y - h * 0.6, x + w - 1, y + h * 1.0], radius=w * 0.42,
                                fill=shades[i % rows][j % 6], outline=INK, width=3)
    return np.asarray(crop(img).filter(ImageFilter.GaussianBlur(0.6)), float)


def t_metal(rng):
    y, x = np.mgrid[0:T, 0:T]
    return 128 + 6 * np.sin((x + y) * math.tau / 32) + soft_patches(rng, 3, 8)


def t_plaster(rng):
    img = canvas(132)
    def f(d, ox, oy):
        r = random.Random(13)
        for _ in range(4):
            cx, cy = ox + r.uniform(0, T), oy + r.uniform(0, T)
            pts = [(cx, cy)]
            for k in range(4):
                pts.append((pts[-1][0] + r.uniform(-12, 12), pts[-1][1] + r.uniform(4, 14)))
            d.line(pts, fill=INK + 55, width=2)
    wrap_draw(img, f)
    return np.asarray(crop(img).filter(ImageFilter.GaussianBlur(0.6)), float) + soft_patches(rng, 3, 9)


def t_leather(rng):
    return 128 + soft_patches(rng, 6, 7)


def t_hair(rng):
    y, x = np.mgrid[0:T, 0:T]
    return 128 + 8 * np.sin(x * math.tau / 10 + 2 * np.sin(y * math.tau / T)) + soft_patches(rng, 4, 4)


def t_straw(rng):
    """thatch: rows of straw bundles, strokes hanging down, an inked row edge"""
    img = canvas(122)
    rows = 5
    h = T / rows
    def f(d, ox, oy):
        r = random.Random(17)
        for i in range(rows):
            y0 = oy + i * h
            for k in range(60):
                x = ox + r.uniform(0, T)
                d.line([(x, y0 + r.uniform(0, 6)), (x + r.uniform(-3, 3), y0 + h + r.uniform(-4, 4))],
                       fill=int(r.uniform(120, 158)), width=2)
            d.line([(ox, y0 + h - 2), (ox + T, y0 + h - 2)], fill=INK + 20, width=3)
    wrap_draw(img, f)
    return np.asarray(crop(img).filter(ImageFilter.GaussianBlur(0.6)), float)


def t_ore(rng):
    return stones(rng, 6, 5.0, 2.5, light=134, var=20)


def t_sand(rng):
    y, x = np.mgrid[0:T, 0:T]
    out = 130 + 5 * np.sin((x + 0.35 * y) * math.tau / 42 + 1.5 * np.sin(y * math.tau / T))
    out += rng.normal(0, 4, (T, T))
    return ndimage.gaussian_filter(out, 0.5, mode="wrap") + soft_patches(rng, 4, 5)


def t_blocks(rng):
    return stones(rng, 8, 1.0, 1.5, light=136, var=8, mortar=104)


TILES = [t_plain, t_cloth, t_wood, t_stone, t_cobble, t_leaves, t_dirt, t_roof, t_metal, t_plaster,
         t_leather, t_foliage, t_straw, t_ore, t_sand, t_blocks]


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "app/paper"
    os.makedirs(out, exist_ok=True)
    atlas = Image.new("L", (T * 4, T * 4))
    for i, fn in enumerate(TILES):
        rng = np.random.default_rng(100 + i)
        arr = fn(rng)
        arr = grain(arr, rng)
        atlas.paste(Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "L"), ((i % 4) * T, (i // 4) * T))
    atlas.convert("RGB").save(os.path.join(out, "paper_tiles.png"), optimize=True)
    print("tiles", atlas.size)


if __name__ == "__main__":
    main()
