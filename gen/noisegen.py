"""Graphics polish: a small tileable noise texture for the world shader (broad grass/dirt
variation, irregular blends between ground zones). R = broad blobs, G = finer detail,
B = a second broad layer offset from R. Run: python noisegen.py <out_dir>"""
import math, os, random, sys
from PIL import Image

N = 128
OUT = sys.argv[1] if len(sys.argv) > 1 else '.'

def lattice(seed, period):
    rng = random.Random(seed)
    return [[rng.random() for _ in range(period)] for _ in range(period)]

def vnoise(g, period, x, y):
    fx, fy = x * period / N, y * period / N
    x0, y0 = int(fx) % period, int(fy) % period
    x1, y1 = (x0 + 1) % period, (y0 + 1) % period
    tx, ty = fx - int(fx), fy - int(fy)
    tx, ty = tx * tx * (3 - 2 * tx), ty * ty * (3 - 2 * ty)
    a = g[y0][x0] + (g[y0][x1] - g[y0][x0]) * tx
    b = g[y1][x0] + (g[y1][x1] - g[y1][x0]) * tx
    return a + (b - a) * ty

def fbm(seed, x, y, octs):
    return sum(vnoise(LAT[(seed, p)], p, x, y) * w for p, w in octs)

LAT = {}
for seed in (1, 2, 3):
    for p in (4, 8, 16, 32):
        LAT[(seed, p)] = lattice(seed * 100 + p, p)
img = Image.new('RGB', (N, N))
for y in range(N):
    for x in range(N):
        r = fbm(1, x, y, ((4, 0.55), (8, 0.3), (16, 0.15)))
        g = fbm(2, x, y, ((16, 0.5), (32, 0.5)))
        b = fbm(3, x, y, ((4, 0.6), (8, 0.4)))
        img.putpixel((x, y), tuple(int(max(0, min(255, round(v * 255)))) for v in (r, g, b)))
os.makedirs(OUT, exist_ok=True)
img.save(os.path.join(OUT, 'noise.png'))
