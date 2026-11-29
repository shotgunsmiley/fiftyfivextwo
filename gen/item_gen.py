"""fiftyfiveXtwo random cosmetic generator (Generator Lab, step 1).

An item is a recipe: {family, seed, rarity, palette, pattern, finish, attrs}. The same recipe always
builds the same mesh. A family is a set of parts with sliders kept inside safe limits; colours come
from colour channels (main, second, trim, glow) picked from one palette, then a pattern and a finish
(Pristine .. Battered) are painted onto the faces. Rarity sets the material and how many extras.

Coordinates are the kit's bone spaces (see cosmetics_kit.py). Output: per item, a list of
[bone, verts(flat xyz), colours(flat rgb)] per body shape.
"""
import math, random, colorsys, json, sys
from hero_kit import sec, BODY

# ------------------------------------------------------------------ tables
RARITIES = [('Common', 55, '#9a968c'), ('Fine', 25, '#5aa04a'), ('Rare', 13, '#3f78c8'), ('Epic', 5.5, '#8a4ec0'), ('Mythic', 1.5, '#e0a82a')]
RANK = {r[0]: i for i, r in enumerate(RARITIES)}

PALETTES = {   # name: (main colours, second colours, glow, adjectives)
    'Ember': (['#8a2e1e', '#a8441e', '#6e2418', '#c0582a'], ['#2a1e1a', '#e0a040', '#4a2a1e'], '#ff8a2a', ['Ember', 'Cinder', 'Smoulder']),
    'Frost': (['#c8d8e4', '#7fa4c0', '#e8eef4', '#4a6a8a'], ['#2e4470', '#ffffff', '#9ab8cc'], '#9ff3ff', ['Frost', 'Rime', 'Glacier']),
    'Forest': (['#2e5a2a', '#46703a', '#24401e', '#5a7a3a'], ['#6e4a2c', '#c8b070', '#1e2e18'], '#a8f070', ['Forest', 'Thicket', 'Bramble']),
    'Dune': (['#c8a870', '#a8844a', '#d8c090', '#8a6a3a'], ['#6e4a2c', '#f0e0b8', '#3a2a1c'], '#ffd36b', ['Dune', 'Sandswept', 'Mirage']),
    'Royal': (['#2e3a8a', '#4a2e7a', '#1e2a5a', '#6a2e6e'], ['#e0c060', '#e8e0d0', '#1a1a2e'], '#c8a0ff', ['Royal', 'Regal', 'Crowned']),
    'Void': (['#2a1e3a', '#3e2c52', '#1a1424', '#4a2a5a'], ['#6a3fa8', '#0e0c12', '#8a6ab8'], '#b48cf0', ['Void', 'Umbral', 'Hollow']),
    'Tide': (['#2a6a7a', '#1f5a52', '#3a8a8a', '#1e4a6a'], ['#d8e8e0', '#0e2a3a', '#7fc0b0'], '#7fe3d3', ['Tide', 'Brine', 'Coral']),
    'Rust': (['#8a5536', '#6e3a24', '#a86a40', '#5a3a2a'], ['#3a3a3a', '#c89060', '#2a1e1a'], '#ffa060', ['Rust', 'Copperleaf', 'Oxide']),
    'Ash': (['#5a5a5a', '#77726a', '#3a3a3a', '#9a968c'], ['#1e1e1e', '#d0ccc0', '#6a3a2a'], '#e8e0d0', ['Ash', 'Slate', 'Soot']),
    'Blossom': (['#c06a8a', '#e0a0b0', '#a04a6a', '#f0c8d0'], ['#f8f0e8', '#5a2a3a', '#7a9a5a'], '#ffc0e0', ['Blossom', 'Petal', 'Rosebud']),
    'Moss': (['#6a7a3a', '#4e5c30', '#8a9a4a', '#3a4a2a'], ['#a08a4a', '#2a2a1a', '#c8c088'], '#d0ff80', ['Moss', 'Lichen', 'Fern']),
    'Midnight': (['#1a2238', '#202a4a', '#141a2a', '#2a3458'], ['#c4ccd6', '#e0c060', '#3a4a7a'], '#80b0ff', ['Midnight', 'Starless', 'Nightfall']),
}
METALS = {'iron': '#85898c', 'dark iron': '#4c4f52', 'steel': '#c4ccd6', 'gold': '#c8a030', 'copper': '#b0683a', 'bronze': '#9a7a3a', 'silver': '#d8dce0'}
LEATHERS = ['#5a3e26', '#3a2a1c', '#6e4a2c', '#8a6438', '#2e2218']
FURS = ['#e8e4d8', '#c8b898', '#8a6a4a', '#5a4a3a', '#d8d0c0']
GEMS = {'garnet': '#c0304a', 'sapphire': '#4a78e0', 'amber': '#e0a030', 'emerald': '#30b060', 'amethyst': '#9a50e0', 'moonstone': '#d8e8f0'}
PATTERNS = ['solid', 'solid', 'stripes', 'bands', 'checks', 'two-tone', 'speckle', 'fade', 'diamond', 'trimmed']
FINISHES = [(0.0, 0.07, 'Pristine'), (0.07, 0.15, 'Fine-kept'), (0.15, 0.38, 'Worn'), (0.38, 0.45, 'Weathered'), (0.45, 1.01, 'Battered')]

# family: (slot, bones, display nouns, weight)
FAMILIES = {
    'brimmed':  ('head', ['head'], ['Hat', 'Brimcap', 'Wanderer\'s Hat', 'Lamp Helm'], 10),
    'pointed':  ('head', ['head'], ['Peak', 'Spire Hat', 'Steeple', 'Cone Hat'], 8),
    'helm':     ('head', ['head'], ['Helm', 'Warcap', 'Skullguard', 'Hornhelm'], 10),
    'crown':    ('head', ['head'], ['Circlet', 'Crown', 'Diadem', 'Coronet'], 7),
    'hood':     ('head', ['head'], ['Hood', 'Cowl', 'Mantle Hood'], 7),
    'mushroom': ('head', ['head'], ['Cap', 'Shroomcap', 'Toadstool'], 4),
    'softcap':  ('head', ['head'], ['Cap', 'Beret', 'Slouch Cap'], 6),
    'cape':     ('back', ['torso'], ['Cape', 'Cloak', 'Shroud', 'Mantle'], 14),
    'pendant':  ('neck', ['torso'], ['Pendant', 'Amulet', 'Medallion', 'Charm'], 8),
    'vest':     ('body', ['torso'], ['Vest', 'Jerkin', 'Hauberk', 'Cuirass'], 7),
    'tabard':   ('body', ['torso'], ['Tabard', 'Surcoat', 'Coat'], 6),
    'belt':     ('waist', ['pelvis'], ['Belt', 'Girdle', 'Sash'], 6),
    'bracers':  ('hands', ['forearm_l', 'forearm_r'], ['Bracers', 'Vambraces', 'Cuffs'], 6),
    'cuffs':    ('feet', ['shin_l', 'shin_r'], ['Boot Cuffs', 'Greaves', 'Leg Wraps'], 5),
    'pick':     ('tool', ['pickaxe'], ['Pick', 'Pickaxe', 'Delver\'s Pick'], 6),
}
PLACES = ['the Deep Seam', 'Ember Vein', 'the Sand Duel', 'Quarry Row', 'the Exchange', 'Lantern Shaft', 'the Old Forge', 'Saltwater Lake',
          'the Crystal Hollow', 'Town Square', 'the Void Pocket', 'Copper Gulch']
FINDERS = ['Gage', 'Mira', 'Tobin', 'Rook', 'Sefa', 'Juno', 'Bram', 'Ilsa', 'Corwin', 'Dax']
RARE_WORDS_A = ['Gloom', 'Storm', 'Dusk', 'Ash', 'Star', 'Iron', 'Wild', 'Bright', 'Grim', 'Sun', 'Mire', 'Rune', 'Glimmer', 'Thorn', 'Ember', 'Frost', 'Hollow', 'Gold']
RARE_WORDS_B = ['crest', 'veil', 'ward', 'song', 'shard', 'fang', 'wake', 'brand', 'mark', 'bloom', 'bane', 'call', 'spire', 'heart', 'mantle', 'whisper']


def hexc(h):
    h = h.lstrip('#')
    return [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]


def jitter(rgb, rnd, amt=0.05):
    h, l, s = colorsys.rgb_to_hls(*rgb)
    h = (h + rnd.uniform(-amt, amt) * 0.3) % 1.0
    l = min(0.95, max(0.04, l + rnd.uniform(-amt, amt)))
    s = min(1.0, max(0.0, s + rnd.uniform(-amt, amt)))
    return list(colorsys.hls_to_rgb(h, l, s))


# ------------------------------------------------------------------ geometry builder with colour tags
class G:
    def __init__(self):
        self.tris = []   # (a, b, c, tag)

    def tri(self, a, b, c, tag, grp=None):
        if grp is None:
            grp = (tuple((a[q] + b[q] + c[q]) / 3 for q in range(3)), len(self.tris))
        self.tris.append((tuple(a), tuple(b), tuple(c), tag, grp))

    def quad(self, a, b, c, d, tag):
        grp = (tuple((a[q] + b[q] + c[q] + d[q]) / 4 for q in range(3)), len(self.tris))
        self.tri(a, b, c, tag, grp); self.tri(a, c, d, tag, grp)

    def loft(self, rings, cap_bot=False, cap_top=False):
        for k in range(len(rings) - 1):
            lo, tag = rings[k]
            hi = rings[k + 1][0]
            n = len(lo)
            for i in range(n):
                j = (i + 1) % n
                self.quad(lo[j], lo[i], hi[i], hi[j], tag)
        for cap, r, tag in ((cap_bot, rings[0][0], rings[0][1]), (cap_top, rings[-1][0], rings[-2][1] if len(rings) > 1 else rings[-1][1])):
            if cap:
                c = tuple(sum(p[q] for p in r) / len(r) for q in range(3))
                for i in range(len(r)):
                    self.tri(c, r[i], r[(i + 1) % len(r)], tag)

    def tube(self, p0, p1, r0, r1, tag, sides=6):
        ax = [p1[i] - p0[i] for i in range(3)]
        L = math.sqrt(sum(a * a for a in ax)) or 1.0
        ax = [a / L for a in ax]
        ref = (0, 1, 0) if abs(ax[1]) < 0.9 else (1, 0, 0)
        u = [ax[1] * ref[2] - ax[2] * ref[1], ax[2] * ref[0] - ax[0] * ref[2], ax[0] * ref[1] - ax[1] * ref[0]]
        ul = math.sqrt(sum(a * a for a in u)); u = [a / ul for a in u]
        v = [ax[1] * u[2] - ax[2] * u[1], ax[2] * u[0] - ax[0] * u[2], ax[0] * u[1] - ax[1] * u[0]]
        ring = lambda p, r: [tuple(p[k] + r * (math.cos(2 * math.pi * i / sides) * u[k] + math.sin(2 * math.pi * i / sides) * v[k]) for k in range(3)) for i in range(sides)]
        a, b = ring(p0, r0), ring(p1, r1)
        for i in range(sides):
            j = (i + 1) % sides
            self.quad(a[i], a[j], b[j], b[i], tag)
            self.tri(tuple(p0), a[j], a[i], tag)
            self.tri(tuple(p1), b[i], b[j], tag)

    def blob(self, cx, cy, cz, rx, ry, rz, tag, seg=8, rings=5, top_frac=1.0, noise=0.0, rnd=None):
        rows = []
        kmax = max(1, int(round(rings * top_frac)))
        for k in range(kmax + 1):
            phi = math.pi * k / rings
            row = []
            for i in range(seg):
                th = 2 * math.pi * i / seg + (math.pi / seg if k % 2 else 0)
                f = 1.0 + (rnd.uniform(-noise, noise) if (rnd and 0 < k < rings) else 0)
                row.append((cx + rx * f * math.sin(phi) * math.cos(th), cy + ry * f * math.cos(phi), cz + rz * f * math.sin(phi) * math.sin(th)))
            rows.append(row)
        for k in range(kmax):
            for i in range(seg):
                j = (i + 1) % seg
                a, b, c, d = rows[k][i], rows[k][j], rows[k + 1][j], rows[k + 1][i]
                if k == 0:
                    self.tri(a, c, d, tag)
                else:
                    self.quad(a, b, c, d, tag)

    def box(self, cx, cy, cz, sx, sy, sz, tag):
        hx, hy, hz = sx / 2, sy / 2, sz / 2
        v = [(cx - hx, cy - hy, cz - hz), (cx + hx, cy - hy, cz - hz), (cx + hx, cy + hy, cz - hz), (cx - hx, cy + hy, cz - hz),
             (cx - hx, cy - hy, cz + hz), (cx + hx, cy - hy, cz + hz), (cx + hx, cy + hy, cz + hz), (cx - hx, cy + hy, cz + hz)]
        for f in ((4, 5, 6, 7), (1, 0, 3, 2), (5, 1, 2, 6), (0, 4, 7, 3), (7, 6, 2, 3), (0, 1, 5, 4)):
            self.quad(v[f[0]], v[f[1]], v[f[2]], v[f[3]], tag)

    def star(self, c, r_out, r_in, n, normal_z, tag, rot=math.pi / 2):
        """flat star / burst facing -z (normal_z < 0) at centre c."""
        for k in range(n):
            a0 = rot + 2 * math.pi * k / n
            a1 = a0 + math.pi / n
            a_1 = a0 - math.pi / n
            tip = (c[0] + r_out * math.cos(a0), c[1] + r_out * math.sin(a0), c[2])
            i1 = (c[0] + r_in * math.cos(a1), c[1] + r_in * math.sin(a1), c[2])
            i0 = (c[0] + r_in * math.cos(a_1), c[1] + r_in * math.sin(a_1), c[2])
            self.tri(c, tip, i1, tag); self.tri(c, i0, tip, tag)


def ring(y, rx, rz, n=10, dz=0.0, dx=0.0, ph=math.pi / 2):
    return sec(y, rx, rz, n=n, dz=dz, dx=dx, ph=ph)


# ------------------------------------------------------------------ families
def f_brimmed(g, rnd, R, X):
    h = rnd.uniform(0.1, 0.2) + (0.04 if X['style'] == 'tall' else 0)
    flat = X['style'] == 'flat'
    rr = [ring(0.165, 0.126, 0.136, dz=0.01), ring(0.165 + h * 0.5, 0.124, 0.134, dz=0.01),
          ring(0.165 + h * (0.95 if flat else 0.85), 0.115 if flat else 0.09, 0.125 if flat else 0.1, dz=0.012),
          ring(0.165 + h * (1.0 if flat else 1.05), 0.09 if flat else 0.035, 0.1 if flat else 0.04, dz=0.012)]
    g.loft([(rr[0], 'band'), (rring(rr[0], 0.02), 'main'), (rr[2], 'main'), (rr[3], 'main')], cap_top=True)
    bw = rnd.uniform(0.02, 0.13) if X['style'] != 'wide' else rnd.uniform(0.15, 0.2)
    droop = rnd.uniform(-0.03, 0.04)
    inner, outer = ring(0.165, 0.126, 0.136, n=12, dz=0.01), ring(0.16, 0.126 + bw, 0.136 + bw, n=12, dz=0.01)
    front = X['style'] == 'peak'
    for i in range(12):
        j = (i + 1) % 12
        o1, o2 = list(outer[i]), list(outer[j])
        for o in (o1, o2):
            ang = math.atan2(o[2], o[0])
            o[1] -= droop * (0.5 + 0.5 * math.cos(2 * ang))
            if X['style'] == 'wide' and o[0] > 0.05:   # pinned up on the right
                o[1] += 0.12 * (o[0] - 0.05) / 0.3
            if front and o[2] > 0.0:   # a peaked cap: no brim at the back
                o[0], o[2] = o[0] * 0.8, o[2] * 0.78
        g.quad(inner[i], inner[j], o2, o1, 'second' if X['two_brim'] else 'main')
    yb = 0.175
    g.loft([(ring(yb, 0.128, 0.138, n=12, dz=0.01), 'band'), (ring(yb + 0.025, 0.127, 0.137, n=12, dz=0.01), 'band')])
    for e in X['extras']:
        if e == 'lamp':
            g.box(0, 0.24, -0.138, 0.06, 0.055, 0.04, 'metal'); g.blob(0, 0.24, -0.16, 0.024, 0.022, 0.01, 'glow', seg=6, rings=3)
        elif e == 'feather':
            feather(g, rnd, (-0.12, 0.2, 0.02))
        elif e == 'gem':
            g.blob(0, yb + 0.012, -0.142, 0.018, 0.02, 0.01, 'gem', seg=6, rings=3)
        elif e == 'pin':
            g.star((0.1, yb + 0.012, -0.1), 0.03, 0.012, 5, -1, 'trim')
        elif e == 'ridge':
            g.tube((0, 0.165 + h * 0.9, -0.1), (0, 0.165 + h * 1.02, 0.0), 0.014, 0.014, 'trim', 4)
            g.tube((0, 0.165 + h * 1.02, 0.0), (0, 0.165 + h * 0.9, 0.11), 0.014, 0.014, 'trim', 4)


def rring(r, dy):
    return [(x, y + dy, z) for (x, y, z) in r]


def feather(g, rnd, root):
    bend = rnd.uniform(0.04, 0.12)
    L = rnd.uniform(0.22, 0.36)
    sx = -1 if root[0] < 0 else 1
    pts = [(root[0] + sx * bend * (t ** 1.5), root[1] + L * t, root[2] + 0.1 * t + 0.08 * t * t) for t in (0, 0.25, 0.5, 0.75, 1.0)]
    for k in range(4):
        a, b = pts[k], pts[k + 1]
        w0, w1 = 0.012 + 0.01 * min(k, 2), (0.012 + 0.01 * min(k + 1, 2)) if k < 3 else 0.002
        tag = 'second' if k < 3 else 'trim'
        g.quad((a[0] - w0, a[1], a[2]), (a[0] + w0 * 0.3, a[1], a[2]), (b[0] + w1 * 0.3, b[1], b[2]), (b[0] - w1, b[1], b[2]), tag)


def f_pointed(g, rnd, R, X):
    H = rnd.uniform(0.2, 0.42)
    bend = rnd.uniform(0.0, 0.2)
    n = 14
    bw = rnd.uniform(1.4, 2.2)
    rin = ring(0.19, 0.118, 0.128, n=n, dz=0.01)
    rout = [(x * bw, 0.19 - 0.035 * (0.5 + 0.5 * math.cos(math.atan2(z, x) * 2)) * rnd.uniform(0.7, 1.0), z * bw) for (x, y, z) in rin]
    for i in range(n):
        j = (i + 1) % n
        g.quad(rin[i], rin[j], rout[j], rout[i], 'main')
    rings = []
    steps = 6
    for k in range(steps + 1):
        t = k / steps
        w = 0.118 * (1 - t) ** 0.9 + 0.004
        rings.append((ring(0.19 + H * t, w, w * 1.08, n=n, dz=0.01 + bend * t * t), 'band' if k == 0 else 'main'))
    g.loft(rings, cap_top=True)
    if 'tip' in X['extras']:
        g.blob(0, 0.19 + H, 0.01 + bend, 0.025, 0.025, 0.025, 'trim', seg=6, rings=4)
    if 'emblem' in X['extras']:
        z = -0.112 + 0.01
        if rnd.random() < 0.5:
            g.star((0, 0.29, -0.11), 0.035, 0.014, 5, -1, 'trim')
        else:
            for k in range(8):   # crescent
                a0, a1 = math.radians(60 + 30 * k), math.radians(90 + 30 * k)
                g.quad((0.035 * math.cos(a0), 0.29 + 0.035 * math.sin(a0), -0.11), (0.035 * math.cos(a1), 0.29 + 0.035 * math.sin(a1), -0.11),
                       (0.02 * math.cos(a1) + 0.01, 0.29 + 0.02 * math.sin(a1), -0.11), (0.02 * math.cos(a0) + 0.01, 0.29 + 0.02 * math.sin(a0), -0.11), 'trim')
    if 'stars' in X['extras']:
        for k in range(6):
            t = rnd.uniform(0.15, 0.7); a = rnd.uniform(-2.6, -0.5)
            w = 0.118 * (1 - t) ** 0.9 + 0.006
            g.star((w * math.cos(a) * 1.02, 0.19 + H * t, 0.01 + bend * t * t + w * 1.08 * math.sin(a) * 1.02), 0.016, 0.006, 4, -1, 'glow')


def f_helm(g, rnd, R, X):
    top = rnd.uniform(0.3, 0.36)
    g.loft([(ring(0.12, 0.122, 0.132, dz=0.01), 'band'), (ring(0.165, 0.124, 0.134, dz=0.01), 'main'),
            (ring(0.25, 0.117, 0.127, dz=0.012), 'main'), (ring(top - 0.02, 0.07, 0.08, dz=0.014), 'main'),
            (ring(top, 0.02, 0.02, dz=0.014), 'main')], cap_top=True)
    for e in X['extras']:
        if e == 'rivets':
            for i in range(10):
                a = 2 * math.pi * i / 10 + math.pi / 2
                g.blob(0.127 * math.cos(a), 0.142, 0.01 + 0.137 * math.sin(a), 0.008, 0.008, 0.008, 'trim', seg=4, rings=2)
        elif e == 'nose':
            g.quad((-0.018, 0.17, -0.128), (0.018, 0.17, -0.128), (0.01, 0.08, -0.15), (-0.01, 0.08, -0.15), 'band')
        elif e == 'cheeks':
            for sx in (-1, 1):
                g.quad((sx * 0.124, 0.14, -0.04), (sx * 0.124, 0.14, 0.06), (sx * 0.112, 0.05, 0.04), (sx * 0.112, 0.05, -0.05), 'main')
        elif e == 'crest':
            hh = rnd.uniform(0.05, 0.11)
            pts = [(0, 0.25, -0.12), (0, top + 0.005, -0.05), (0, top, 0.04), (0, 0.24, 0.13)]
            for k in range(3):
                a, b = pts[k], pts[k + 1]
                g.quad(a, b, (b[0], b[1] + hh * (1 if k < 2 else 0.5), b[2] + 0.03), (a[0], a[1] + hh * (0.6 if k == 0 else 1), a[2] + 0.03), 'second')
        elif e == 'spike':
            g.tube((0, top - 0.01, 0.014), (0, top + rnd.uniform(0.06, 0.12), 0.02), 0.02, 0.002, 'trim', 5)
        elif e.startswith('horns'):
            kind = e.split(':')[1]
            sc = rnd.uniform(0.75, 1.15)
            for sx in (-1, 1):
                if kind == 'up':
                    pts = [(0.1, 0.23, 0.0), (0.16, 0.25, 0.0), (0.2, 0.3, -0.01), (0.21, 0.36, -0.03), (0.2, 0.41, -0.05)]
                elif kind == 'curl':
                    pts = [(0.1, 0.23, 0.0), (0.16, 0.245, 0.0), (0.2, 0.28, -0.015), (0.21, 0.33, -0.04), (0.19, 0.365, -0.07), (0.16, 0.37, -0.09)]
                else:   # ram: curls back and down beside the head
                    pts = [(0.1, 0.25, -0.02), (0.15, 0.29, 0.0), (0.18, 0.28, 0.06), (0.17, 0.2, 0.08), (0.16, 0.15, 0.03), (0.17, 0.15, -0.03)]
                pts = [(sx * (0.1 + (p[0] - 0.1) * sc), 0.23 + (p[1] - 0.23) * sc, p[2] * sc) for p in pts]
                n = len(pts)
                for k in range(n - 1):
                    r0 = 0.03 * (1 - k / n) + 0.002
                    r1 = 0.03 * (1 - (k + 1) / n) + 0.002
                    g.tube(pts[k], pts[k + 1], r0, r1, 'horn' if k < n - 2 else 'horntip', 6)
        elif e == 'gem':
            g.blob(0, 0.21, -0.136, 0.018, 0.022, 0.01, 'gem', seg=6, rings=3)
        elif e == 'antlers':
            antlers(g, rnd, 0.24)
        elif e == 'visor':
            g.loft([(ring(0.135, 0.127, 0.137, n=12, dz=0.01), 'band'), (ring(0.17, 0.128, 0.138, n=12, dz=0.01), 'band')])
            g.quad((-0.08, 0.158, -0.142), (0.08, 0.158, -0.142), (0.08, 0.148, -0.143), (-0.08, 0.148, -0.143), 'dark')
        elif e == 'skull':
            skull_face(g, -0.14)
        elif e == 'wings':
            for sx in (-1, 1):
                for k in range(3):
                    y = 0.2 + 0.035 * k
                    g.tri((sx * 0.12, y, 0.0), (sx * 0.12, y + 0.04, 0.03), (sx * (0.2 + 0.04 * k), y + 0.09 + 0.02 * k, 0.07 + 0.02 * k), 'trim' if k % 2 else 'second')


def antlers(g, rnd, y0):
    for sx in (-1, 1):
        base = (sx * 0.09, y0, 0.0)
        main = [base, (sx * 0.15, y0 + 0.08, 0.01), (sx * 0.2, y0 + 0.17, 0.0), (sx * 0.22, y0 + 0.26, -0.02)]
        for k in range(3):
            g.tube(main[k], main[k + 1], 0.016 - 0.004 * k, 0.012 - 0.004 * k, 'horn', 5)
        for k, (p, d) in enumerate([(main[1], (0.0, 0.08, -0.05)), (main[2], (sx * -0.05, 0.08, -0.03)), (main[2], (sx * 0.06, 0.06, 0.02))]):
            g.tube(p, (p[0] + d[0], p[1] + d[1], p[2] + d[2]), 0.01, 0.003, 'horn', 4)


def skull_face(g, z):
    """dark eye sockets and a toothy jaw edge on the front of a helm/hood at depth z."""
    for sx in (-1, 1):
        c = (sx * 0.042, 0.16, z - 0.004)
        for k in range(6):
            a0, a1 = 2 * math.pi * k / 6, 2 * math.pi * (k + 1) / 6
            g.tri(c, (c[0] + 0.025 * math.cos(a0), c[1] + 0.022 * math.sin(a0), c[2]), (c[0] + 0.025 * math.cos(a1), c[1] + 0.022 * math.sin(a1), c[2]), 'dark')
    g.tri((0, 0.13, z - 0.004), (-0.012, 0.11, z - 0.004), (0.012, 0.11, z - 0.004), 'dark')
    for k in range(6):
        x = -0.05 + 0.02 * k
        g.tri((x, 0.1, z), (x + 0.02, 0.1, z), (x + 0.01, 0.075, z - 0.002), 'trim')


def f_crown(g, rnd, R, X):
    y0 = rnd.uniform(0.17, 0.2)
    hb = rnd.uniform(0.02, 0.05)
    flare = rnd.uniform(1.0, 1.1)
    g.loft([(ring(y0, 0.11, 0.121, n=14, dz=0.01), 'trim'), (ring(y0 + hb, 0.11 * flare, 0.121 * flare, n=14, dz=0.01), 'trim')])
    kind = X['points']
    n = rnd.choice([5, 7, 9, 12])
    for k in range(n):
        a = 2 * math.pi * k / n - math.pi / 2
        if kind == 'leaf' and math.sin(a) > 0.7:
            continue
        front = max(0.0, -math.sin(a))
        hh = rnd.uniform(0.04, 0.06) + 0.06 * front ** 2
        bx, bz = 0.112 * flare * math.cos(a), 0.01 + 0.123 * flare * math.sin(a)
        ox, oz = math.cos(a), math.sin(a)
        tx, tz = -math.sin(a), math.cos(a)
        yb = y0 + hb
        if kind == 'halo':
            continue
        if kind in ('spike', 'crystal'):
            g.tube((bx, yb - 0.01, bz), (bx + ox * 0.03, yb + hh * (1.6 if kind == 'crystal' else 1), bz + oz * 0.03), 0.016 if kind == 'crystal' else 0.012, 0.002,
                   'glow' if kind == 'crystal' and k % 2 == 0 else ('second' if kind == 'crystal' else 'trim'), 4)
        elif kind == 'leaf':
            bl, br = (bx - tx * 0.018, yb, bz - tz * 0.018), (bx + tx * 0.018, yb, bz + tz * 0.018)
            mid = (bx + ox * 0.025, yb + hh * 0.9, bz + oz * 0.025)
            tip = (bx + ox * 0.06 + tx * 0.01, yb + hh * 1.6, bz + oz * 0.06 + tz * 0.01)
            tag = 'main' if k % 2 else 'second'
            g.tri(bl, br, mid, tag); g.tri(mid, br, tip, tag)
        elif kind == 'points':
            bl, br = (bx - tx * 0.028, yb, bz - tz * 0.028), (bx + tx * 0.028, yb, bz + tz * 0.028)
            g.tri(bl, br, (bx, yb + hh, bz), 'trim')
            g.blob(bx, yb + hh, bz, 0.009, 0.009, 0.009, 'gem', seg=5, rings=3)
        else:   # knobs
            g.blob(bx, yb + 0.012, bz, 0.016, 0.016, 0.016, 'trim', seg=6, rings=3)
    if kind == 'halo':
        hy, hr = 0.39, 0.13
        for k in range(16):
            a0, a1 = 2 * math.pi * k / 16, 2 * math.pi * (k + 1) / 16
            g.tube((hr * math.cos(a0), hy, 0.04 + hr * math.sin(a0)), (hr * math.cos(a1), hy, 0.04 + hr * math.sin(a1)), 0.01, 0.01, 'glow', 4)
        for k in range(8):
            a = 2 * math.pi * k / 8
            g.tube((hr * math.cos(a), hy, 0.04 + hr * math.sin(a)), (hr * 1.35 * math.cos(a), hy + 0.01, 0.04 + hr * 1.35 * math.sin(a)), 0.008, 0.001, 'trim', 4)
    for e in X['extras']:
        if e == 'antlers':
            antlers(g, rnd, y0 + hb)
        if e == 'gem':
            g.blob(0, y0 + hb * 0.5, -0.125 * flare, 0.02, 0.024, 0.01, 'gem', seg=6, rings=3)
        elif e == 'gems':
            for a in (-0.6, 0.6):
                g.blob(0.112 * math.sin(a), y0 + hb * 0.5, -0.123 * math.cos(a), 0.012, 0.014, 0.008, 'gem', seg=5, rings=3)
        elif e == 'cap':   # velvet cap inside the crown
            g.blob(0, y0 + hb * 0.4, 0.01, 0.1, 0.12, 0.11, 'main', seg=10, rings=6, top_frac=0.5)


def f_hood(g, rnd, R, X):
    tip = rnd.uniform(0.0, 0.18)
    loose = rnd.uniform(1.0, 1.12)
    rings = [(ring(-0.04, 0.16 * loose, 0.15 * loose, n=12, dz=0.03), 'trim' if X['trimmed'] else 'main'),
             (ring(0.0, 0.15 * loose, 0.145 * loose, n=12, dz=0.03), 'main'), (ring(0.1, 0.135 * loose, 0.14 * loose, n=12, dz=0.02), 'main'),
             (ring(0.22, 0.128 * loose, 0.14 * loose, n=12, dz=0.02), 'main'), (ring(0.3, 0.09, 0.11, n=12, dz=0.03), 'main'),
             (ring(0.34, 0.03, 0.05, n=12, dz=0.06 + tip * 0.3), 'main')]
    # open the face: drop faces whose centre is at the front between chin and brow
    tmp = G()
    tmp.loft(rings, cap_top=True)
    for a, b, c, tag, grp in tmp.tris:
        cx = (a[0] + b[0] + c[0]) / 3; cy = (a[1] + b[1] + c[1]) / 3; cz = (a[2] + b[2] + c[2]) / 3
        if cz < -0.06 and abs(cx) < 0.09 and 0.0 < cy < 0.25:
            continue
        g.tri(a, b, c, tag)
    if tip > 0.06:
        g.tube((0, 0.33, 0.08), (0, 0.3 - tip * 0.3, 0.16 + tip), 0.04, 0.004, 'main', 6)
    # a rim around the face opening
    pts = [(-0.09, 0.0, -0.11), (-0.1, 0.12, -0.13), (-0.07, 0.24, -0.13), (0.0, 0.27, -0.13), (0.07, 0.24, -0.13), (0.1, 0.12, -0.13), (0.09, 0.0, -0.11)]
    for k in range(len(pts) - 1):
        g.tube(pts[k], pts[k + 1], 0.014, 0.014, 'trim' if X['trimmed'] else 'second', 5)
    for e in X.get('extras', []):
        if e == 'mask':
            g.loft([(sec(0.0, 0.112, 0.118, n=10, dz=0.0, ph=math.pi / 2, front=1.08), 'second'), (sec(0.12, 0.114, 0.12, n=10, ph=math.pi / 2, front=1.1), 'second')])
        elif e == 'beastskull':
            g.blob(0, 0.31, -0.06, 0.1, 0.06, 0.12, 'horn', seg=8, rings=5, top_frac=0.6)
            g.box(0, 0.29, -0.17, 0.08, 0.045, 0.1, 'horn')
            for sx in (-1, 1):
                g.blob(sx * 0.045, 0.31, -0.13, 0.016, 0.014, 0.01, 'dark', seg=5, rings=3)
                g.tube((sx * 0.07, 0.33, 0.0), (sx * 0.17, 0.42, 0.05), 0.022, 0.004, 'horntip', 5)
            for k in range(5):
                x = -0.032 + 0.016 * k
                g.tri((x, 0.268, -0.215), (x + 0.012, 0.268, -0.215), (x + 0.006, 0.245, -0.212), 'horn')
        elif e == 'antlers':
            antlers(g, rnd, 0.3)
        elif e == 'skull':
            skull_face(g, -0.15)


def f_mushroom(g, rnd, R, X):
    r = rnd.uniform(0.17, 0.25)
    hh = rnd.uniform(0.11, 0.2)
    g.blob(0, 0.2, 0.01, r, hh, r, 'main', seg=12, rings=8, top_frac=0.5)
    gi, go = ring(0.2, 0.11, 0.12, n=12, dz=0.01), ring(0.2, r, r, n=12, dz=0.01, ph=0)
    for i in range(12):
        g.quad(gi[i], gi[(i + 1) % 12], go[(i + 1) % 12], go[i], 'second')
    spots = X['spots']
    for k in range(spots):
        th = rnd.uniform(0, 2 * math.pi); ph = rnd.uniform(0.1, 1.15)
        x, y, z = r * math.sin(ph) * math.cos(th), 0.2 + hh * math.cos(ph), 0.01 + r * math.sin(ph) * math.sin(th)
        s = rnd.uniform(0.018, 0.034)
        g.blob(x * 1.01, y + 0.004, z * 1.01, s, s * 0.5, s, 'glow' if X['glowing_spots'] else 'trim', seg=6, rings=3)


def f_softcap(g, rnd, R, X):
    puff = rnd.uniform(1.0, 1.25)
    tilt = rnd.uniform(-0.05, 0.05)
    g.loft([(ring(0.17, 0.118, 0.128, dz=0.01), 'main'), (ring(0.235, 0.13 * puff, 0.138 * puff, dx=tilt, dz=0.01), 'main'),
            (ring(0.29, 0.11 * puff, 0.12 * puff, dx=tilt * 2), 'main'), (ring(0.31, 0.03, 0.04, dx=tilt * 2.5), 'main')], cap_top=True)
    g.loft([(ring(0.165, 0.121, 0.131, dz=0.01), 'band'), (ring(0.19, 0.122, 0.132, dz=0.01), 'band')])
    for e in X['extras']:
        if e == 'feather':
            feather(g, rnd, (-0.12 if tilt <= 0 else 0.12, 0.2, 0.02))
        elif e == 'pin':
            g.star((-0.09, 0.2, -0.1), 0.028, 0.011, 6, -1, 'trim')
        elif e == 'pompom':
            g.blob(tilt * 2.5, 0.32, 0.0, 0.035, 0.03, 0.035, 'second', seg=6, rings=4, noise=0.2, rnd=rnd)


def f_cape(g, rnd, R, X, body):
    length = X['length']
    flare = rnd.uniform(0.24, 0.4)
    cols, rows = 10, 8
    top_y, bot_y = 0.47, -length
    hem = X['hem']
    grid = []
    for r in range(rows + 1):
        t = r / rows
        y = top_y + (bot_y - top_y) * t
        half = 0.17 + (flare - 0.17) * t ** 0.8
        row = []
        for c in range(cols + 1):
            u = c / cols * 2 - 1
            z = 0.14 + 0.16 * t ** 1.3 + 0.05 * (1 - u * u) * (0.3 + t) - 0.04 * (1 - t) ** 6
            if t == 0:
                z = 0.06 + 0.06 * (1 - u * u)
            yy = y
            if r == rows:
                if hem == 'ragged':
                    yy += rnd.uniform(0, 0.14) * (1 if c % 2 else 0.3)
                elif hem == 'pointed':
                    yy -= 0.12 * (1 - abs(u))
                elif hem == 'scalloped':
                    yy += 0.035 * (1 if c % 2 else 0)
                elif hem == 'split':
                    yy += 0.2 * (1 - min(1, abs(u) * 4)) if abs(u) < 0.25 else 0
            row.append((u * half, yy, z))
        grid.append(row)
    for r in range(rows):
        for c in range(cols):
            a, b, cc, d = grid[r][c], grid[r][c + 1], grid[r + 1][c + 1], grid[r + 1][c]
            tag = 'main'
            if X['edge_trim'] and (c == 0 or c == cols - 1 or r == rows - 1):
                tag = 'trim'
            g.quad(a, b, cc, d, tag)
    if X['emblem']:
        t = 0.3
        ey = top_y + (bot_y - top_y) * t
        ez = 0.14 + 0.16 * t ** 1.3 + 0.05 * (0.3 + t) + 0.012
        shape = X['emblem']
        if shape == 'diamond':
            g.quad((0, ey + 0.1, ez), (0.07, ey, ez), (0, ey - 0.1, ez), (-0.07, ey, ez), 'trim')
            g.quad((0, ey + 0.055, ez + 0.003), (0.038, ey, ez + 0.003), (0, ey - 0.055, ez + 0.003), (-0.038, ey, ez + 0.003), 'second')
        elif shape == 'star':
            g.star((0, ey, ez), 0.09, 0.04, rnd.choice([5, 6, 8]), 1, 'trim')
        elif shape == 'circle':
            for k in range(12):
                a0, a1 = 2 * math.pi * k / 12, 2 * math.pi * (k + 1) / 12
                g.tri((0, ey, ez), (0.075 * math.cos(a0), ey + 0.075 * math.sin(a0), ez), (0.075 * math.cos(a1), ey + 0.075 * math.sin(a1), ez), 'trim')
            g.star((0, ey, ez + 0.003), 0.05, 0.02, 4, 1, 'second')
        else:   # crossed picks
            for s in (-1, 1):
                g.quad((s * -0.07, ey - 0.09, ez), (s * -0.055, ey - 0.1, ez), (s * 0.07, ey + 0.08, ez), (s * 0.055, ey + 0.09, ez), 'trim')
                g.quad((s * 0.02, ey + 0.1, ez + 0.002), (s * 0.1, ey + 0.06, ez + 0.002), (s * 0.08, ey + 0.05, ez + 0.002), (s * 0.03, ey + 0.08, ez + 0.002), 'trim')
    if X['mantle']:
        g.loft([(ring(0.36, 0.25, 0.17, n=12), 'second'), (ring(0.43, 0.235, 0.16, n=12), 'second'), (ring(0.49, 0.15, 0.115, n=12), 'second'),
                (ring(0.53, 0.09, 0.085, n=12), 'second')])
        if X['fur_collar']:
            g.blob(0, 0.5, 0.0, 0.17, 0.05, 0.13, 'fur', seg=12, rings=5, noise=0.2, rnd=rnd)
    if X.get('leaf_mantle'):
        for k in range(18):
            a = 2 * math.pi * k / 18
            r0x, r0z = 0.2 * math.cos(a), 0.14 * math.sin(a)
            base = (r0x, 0.47, r0z)
            tip = (r0x * 1.6, 0.3, r0z * 1.6 + (0.02 if r0z > 0 else -0.02))
            side = (-math.sin(a) * 0.04, 0, math.cos(a) * 0.04)
            g.tri((base[0] - side[0], base[1], base[2] - side[2]), (base[0] + side[0], base[1], base[2] + side[2]), tip, 'second' if k % 2 else 'main')
    for sx in (-1, 1):
        g.blob(sx * 0.1, 0.45, -0.07, 0.02, 0.02, 0.012, 'trim', seg=6, rings=3)


def chain(g, by, bz):
    for sx in (-1, 1):
        pts = [(sx * 0.06, 0.5, -0.04), (sx * 0.075, 0.45, -0.1), (sx * 0.045, 0.39, -0.135), (0, by, bz)]
        for k in range(3):
            g.tube(pts[k], pts[k + 1], 0.006, 0.006, 'trim', 4)


def f_pendant(g, rnd, R, X):
    y = rnd.uniform(0.27, 0.33)
    chain(g, y + 0.035, -0.15)
    s = rnd.uniform(0.8, 1.3)
    shape = X['shape']
    z = -0.156
    if shape == 'disc':
        for k in range(12):
            a0, a1 = 2 * math.pi * k / 12, 2 * math.pi * (k + 1) / 12
            g.tri((0, y, z - 0.004), (0.035 * s * math.cos(a0), y + 0.035 * s * math.sin(a0), z), (0.035 * s * math.cos(a1), y + 0.035 * s * math.sin(a1), z), 'trim')
        g.blob(0, y, z - 0.006, 0.014 * s, 0.014 * s, 0.006, 'gem', seg=6, rings=3)
    elif shape == 'sunburst':
        g.star((0, y, z), 0.06 * s, 0.032 * s, rnd.choice([8, 10, 12]), -1, 'trim')
        g.blob(0, y, z - 0.006, 0.018 * s, 0.018 * s, 0.008, 'gem', seg=6, rings=3)
    elif shape == 'teardrop':
        g.blob(0, y - 0.01, z, 0.022 * s, 0.035 * s, 0.012, 'gem', seg=6, rings=4)
        g.blob(0, y + 0.022 * s, z + 0.002, 0.012, 0.01, 0.01, 'trim', seg=5, rings=3)
    elif shape == 'crescent':
        for k in range(8):
            a0, a1 = math.radians(200 + 18 * k), math.radians(218 + 18 * k)
            g.quad((0.04 * s * math.cos(a0), y + 0.04 * s * math.sin(a0), z), (0.04 * s * math.cos(a1), y + 0.04 * s * math.sin(a1), z),
                   (0.025 * s * math.cos(a1), y + 0.02 * s + 0.025 * s * math.sin(a1), z), (0.025 * s * math.cos(a0), y + 0.02 * s + 0.025 * s * math.sin(a0), z), 'trim')
        g.blob(0, y - 0.02 * s, z - 0.004, 0.01, 0.01, 0.006, 'gem', seg=5, rings=3)
    elif shape == 'tooth':
        g.tube((0, y + 0.02, z), (0.008, y - 0.05 * s, z - 0.01), 0.014 * s, 0.002, 'horn', 5)
        g.box(0, y + 0.022, z, 0.022, 0.012, 0.018, 'trim')
    elif shape == 'fangs':
        for k in range(5):
            x = -0.05 + 0.025 * k
            yy = y + 0.03 - abs(x) * 0.4
            g.tube((x, yy, z), (x * 1.1, yy - 0.045 * s, z - 0.006), 0.009, 0.001, 'horn', 4)
        g.blob(0, y + 0.03, z, 0.014, 0.014, 0.01, 'gem', seg=5, rings=3)
    else:   # cluster
        for k in range(3):
            a = math.radians(90 + 120 * k)
            g.blob(0.016 * s * math.cos(a), y + 0.016 * s * math.sin(a), z, 0.014 * s, 0.014 * s, 0.01, 'gem', seg=6, rings=3)
        g.blob(0, y, z + 0.004, 0.02 * s, 0.02 * s, 0.006, 'trim', seg=6, rings=3)


def torso_rings(B, g_scale, n, extra_bottom=None):
    bust = B['bust']
    R = [(-0.02, B['hipw'] * 0.98, 0.125, 1.0), (0.0, B['waist'], 0.11, 1.0), (0.12, B['waist'] + 0.02, 0.118, 1.0), (0.27, B['chest'], 0.132, 1.08 * bust),
         (0.37, B['shoulder'], 0.128, 1.05 * (1 + (bust - 1) * 0.4)), (0.44, B['top'] * 1.02, 0.11, 1.0)]
    if extra_bottom:
        R = extra_bottom + R
    return [sec(y, w * g_scale, d * g_scale, n=n, front=f) for (y, w, d, f) in R]


def f_vest(g, rnd, R, X, body):
    B = BODY[body]
    rings = torso_rings(B, 1.075, 16)
    scales = X['scales']
    for k in range(len(rings) - 1):
        lo, hi = rings[k], rings[k + 1]
        for i in range(16):
            j = (i + 1) % 16
            cx = (lo[i][0] + lo[j][0]) / 2; cz = (lo[i][2] + lo[j][2]) / 2
            if X['open'] and cz < -0.05 and abs(cx) < 0.035:
                continue
            g.quad(lo[j], lo[i], hi[i], hi[j], 'band' if k == len(rings) - 2 else 'main')
        if scales and k < len(rings) - 2:
            off = 0.5 if k % 2 else 0.0
            for i in range(16):
                f0, f1 = (i + off) / 16, (i + 1 + off) / 16
                def at(rg, f, out):
                    t = (f * 16) % 1.0; i0 = int(f * 16) % 16
                    p0, p1 = rg[i0], rg[(i0 + 1) % 16]
                    return tuple((p0[q] + (p1[q] - p0[q]) * t) * (out if q != 1 else 1.0) for q in range(3))
                tl, tr, ml, mr = at(hi, f0, 1.02), at(hi, f1, 1.02), at(lo, f0 + 0.01, 1.05), at(lo, f1 - 0.01, 1.05)
                bot = at(lo, (f0 + f1) / 2, 1.06); bot = (bot[0], bot[1] - 0.03, bot[2])
                g.quad(tl, tr, mr, ml, 'main'); g.tri(ml, mr, bot, 'second')
    fz = -0.132 * 1.08 * B['bust'] * 1.075 * math.cos(math.pi / 8)
    if 'buttons' in X['extras']:
        for y in (0.08, 0.18, 0.28):
            for sx in ((-1, 1) if X['open'] else (0,)):
                g.blob(sx * 0.05, y, fz * (0.95 if y < 0.2 else 1.0) - 0.012, 0.01, 0.01, 0.006, 'trim', seg=5, rings=3)
    if 'straps' in X['extras']:
        for sx in (-1, 1):
            g.quad((sx * 0.07, 0.44, -0.115), (sx * 0.12, 0.44, -0.105), (sx * 0.12, 0.47, 0.1), (sx * 0.07, 0.47, 0.1), 'band')
    if 'pauldrons' in X['extras'] or 'rays' in X['extras']:
        big = 1.35 if 'rays' in X['extras'] else 1.0
        for sx in (-1, 1):
            g.blob(sx * B['SH_X'] * 1.05, 0.41, 0.0, 0.08 * big, 0.06 * big, 0.08 * big, 'second', seg=8, rings=5, top_frac=0.55)
            if 'rays' in X['extras']:
                for k in range(5):
                    a = math.radians(-50 + 25 * k)
                    p0 = (sx * B['SH_X'] * 1.05, 0.44, 0.0)
                    g.tube(p0, (p0[0] + sx * 0.14 * math.cos(a) * 0.6, p0[1] + 0.11 * math.cos(a), p0[2] + 0.13 * math.sin(a)), 0.016, 0.002, 'glow' if k % 2 else 'trim', 4)
    if 'ribs' in X['extras']:
        for k in range(5):
            y = 0.12 + 0.055 * k
            w = 0.1 - 0.01 * abs(k - 2)
            for sx in (-1, 1):
                g.tube((sx * 0.012, y, fz - 0.014), (sx * w, y - 0.02, fz * 0.75 - 0.01), 0.012, 0.009, 'horn', 5)
        g.tube((0, 0.06, fz - 0.016), (0, 0.38, fz - 0.016), 0.014, 0.014, 'horn', 5)
    if 'chains' in X['extras']:
        for sx in (-1, 1):
            a, b = (sx * 0.15, 0.42, fz * 0.7 - 0.02), (-sx * 0.12, 0.06, fz - 0.02)
            for k in range(8):
                t0, t1 = k / 8, (k + 0.7) / 8
                g.tube(tuple(a[q] + (b[q] - a[q]) * t0 for q in range(3)), tuple(a[q] + (b[q] - a[q]) * t1 for q in range(3)), 0.01, 0.01, 'metal', 4)
    if 'gemstud' in X['extras']:
        for k in range(9):
            y = 0.1 + 0.035 * k
            x = 0.06 * math.sin(k * 1.7)
            g.blob(x, y, fz - 0.014, 0.012, 0.014, 0.008, 'gem', seg=5, rings=3)


def f_tabard(g, rnd, R, X, body):
    B = BODY[body]
    hem = rnd.uniform(0.15, 0.4)
    rings = torso_rings(B, 1.07, 12, extra_bottom=[(-hem, B['hipw'] * 1.25, 0.16, 1.0)])
    for k in range(len(rings) - 1):
        lo, hi = rings[k], rings[k + 1]
        for i in range(12):
            j = (i + 1) % 12
            cx = (lo[i][0] + lo[j][0]) / 2
            side = abs(cx) > B['hipw'] * 1.05 and k == 0 and X['split_sides']
            if side:
                continue
            g.quad(lo[j], lo[i], hi[i], hi[j], 'trim' if (k == 0 and X['hem_trim']) else 'main')
    fz = -0.132 * 1.08 * B['bust'] * 1.07 * math.cos(math.pi / 8) - 0.012
    if X['emblem']:
        g.star((0, 0.25, fz), 0.06, 0.025, rnd.choice([4, 5, 6, 8]), -1, 'second')
    if X.get('sash'):
        g.quad((-0.17, 0.43, fz * 0.75), (-0.1, 0.45, fz * 0.75), (0.17, 0.02, fz - 0.004), (0.1, 0.0, fz - 0.004), 'second')
    if X['belt']:
        g.loft([(sec(0.03, B['waist'] * 1.12, 0.125, n=12), 'band'), (sec(0.075, B['waist'] * 1.12, 0.125, n=12), 'band')])
        g.box(0, 0.052, -0.13, 0.04, 0.04, 0.012, 'trim')


def f_belt(g, rnd, R, X):
    hw = 0.215
    wdt = rnd.uniform(0.035, 0.06)
    g.loft([(sec(0.085 - wdt / 2, hw, 0.135, n=12), 'band'), (sec(0.085 + wdt / 2, hw - 0.01, 0.13, n=12), 'band')])
    bk = X['buckle']
    if bk == 'square':
        g.box(0, 0.085, -0.135, 0.055, wdt + 0.015, 0.02, 'trim'); g.box(0, 0.085, -0.142, 0.028, wdt - 0.01, 0.01, 'band')
    elif bk == 'round':
        g.blob(0, 0.085, -0.14, 0.032, 0.032, 0.012, 'trim', seg=8, rings=4)
    else:
        g.star((0, 0.085, -0.146), 0.04, 0.018, 6, -1, 'trim')
    slots = [(-0.2, -0.05), (0.2, -0.04), (-0.13, 0.11), (0.13, 0.11)]
    rnd.shuffle(slots)
    for k, e in enumerate(X['extras']):
        sx, sz = slots[k % 4]
        if e == 'pouch':
            g.box(sx, 0.03, sz, 0.05, 0.08, 0.07, 'leather'); g.box(sx, 0.07, sz, 0.056, 0.02, 0.076, 'band')
        elif e == 'lantern':
            g.tube((sx, 0.07, sz), (sx, -0.02, sz), 0.004, 0.004, 'metal', 4)
            g.box(sx, -0.07, sz, 0.05, 0.08, 0.05, 'metal'); g.box(sx, -0.07, sz, 0.035, 0.06, 0.055, 'glow')
        elif e == 'hammer':
            g.tube((sx, 0.12, sz), (sx, -0.2, sz), 0.012, 0.012, 'leather', 5); g.box(sx, 0.13, sz, 0.03, 0.035, 0.1, 'metal')
        elif e == 'tassels':
            for t in range(3):
                g.tube((sx + 0.015 * (t - 1), 0.07, sz), (sx + 0.02 * (t - 1), -0.12, sz), 0.006, 0.004, 'second', 4)
        elif e == 'charm':
            g.tube((sx, 0.07, sz), (sx, 0.0, sz), 0.003, 0.003, 'trim', 4); g.blob(sx, -0.02, sz, 0.018, 0.024, 0.012, 'gem', seg=6, rings=3)


def f_bracers(g, rnd, R, X, side):
    L = rnd.uniform(0.1, 0.17)
    r = rnd.uniform(0.064, 0.074)
    y1 = -0.22
    rings = [(sec(y1, r - 0.006, r - 0.006, n=8), 'band'), (sec(y1 + 0.02, r, r, n=8), 'main'), (sec(y1 + L, r + 0.004, r + 0.004, n=8), 'band'),
             (sec(y1 + L + 0.012, r + 0.006, r + 0.006, n=8), 'band')]
    g.loft(rings)
    if X['glow_line']:
        g.loft([(sec(y1 + L * 0.45, r + 0.002, r + 0.002, n=8), 'glow'), (sec(y1 + L * 0.45 + 0.01, r + 0.002, r + 0.002, n=8), 'glow')])
    if X['spikes']:
        for k in range(3):
            g.tube((r * 0.9 * (1 if side == 'r' else -1), y1 + L * (0.25 + 0.25 * k), 0), (r * 1.6 * (1 if side == 'r' else -1), y1 + L * (0.3 + 0.25 * k), 0), 0.012, 0.002, 'trim', 4)
    if X['plate']:
        g.box(0, y1 + L * 0.5, -r - 0.004, 0.035, L * 0.7, 0.01, 'trim')


def f_cuffs(g, rnd, R, X, side):
    kind = X['kind']
    if kind == 'fur':
        g.blob(0, -0.27, 0, 0.082, 0.045, 0.085, 'fur', seg=9, rings=5, noise=0.18, rnd=rnd)
        g.blob(0, -0.3, 0, 0.078, 0.03, 0.082, 'second', seg=9, rings=4, noise=0.15, rnd=rnd)
    elif kind == 'fold':
        g.loft([(sec(-0.32, 0.078, 0.082, n=8), 'main'), (sec(-0.24, 0.086, 0.09, n=8), 'main'), (sec(-0.235, 0.07, 0.075, n=8), 'band')])
        g.loft([(sec(-0.3, 0.08, 0.084, n=8), 'trim'), (sec(-0.29, 0.08, 0.084, n=8), 'trim')])
    else:   # greave
        g.loft([(sec(-0.33, 0.074, 0.08, n=8), 'main'), (sec(-0.2, 0.072, 0.082, n=8), 'main'), (sec(-0.08, 0.07, 0.08, n=8), 'main')])
        g.quad((-0.03, -0.08, -0.09), (0.03, -0.08, -0.09), (0.035, -0.32, -0.086), (-0.035, -0.32, -0.086), 'trim')
        g.blob(0, -0.2, -0.09, 0.025, 0.025, 0.012, 'second', seg=6, rings=3)


def f_pick(g, rnd, R, X):
    handle_len = rnd.uniform(0.7, 0.86)
    g.tube((0, -0.12, 0), (0, handle_len, 0), 0.028, 0.032, 'leather' if X['wood'] else 'band', 6)
    for y in sorted(rnd.sample([0.0, 0.15, 0.3, 0.45], X['bands'])):
        g.tube((0, y, 0), (0, y + 0.03, 0), 0.036, 0.036, 'trim', 6)
    hy = handle_len - 0.03
    shape = X['shape']
    for sz in (-1, 1):
        if shape == 'crystal':
            g.tube((0, hy, 0), (0, hy + 0.03, sz * 0.16), 0.055, 0.04, 'main', 4)
            g.tube((0, hy + 0.03, sz * 0.16), (0, hy - 0.09, sz * 0.4), 0.04, 0.004, 'glow', 4)
            g.tube((0, hy + 0.05, sz * 0.08), (0.02, hy + 0.18, sz * 0.14), 0.02, 0.002, 'glow', 4)
        elif shape == 'crescent':
            pts = [(0, hy, 0), (0, hy + 0.06, sz * 0.14), (0, hy + 0.04, sz * 0.27), (0, hy - 0.04, sz * 0.36)]
            for k in range(3):
                g.tube(pts[k], pts[k + 1], 0.045 - 0.012 * k, 0.033 - 0.012 * k, 'main' if k < 2 else 'second', 5)
        elif shape == 'single' and sz > 0:
            g.box(0, hy + 0.01, sz * 0.09, 0.08, 0.08, 0.1, 'main')
        else:
            g.tube((0, hy, 0), (0, hy + 0.03, sz * 0.18), 0.05, 0.038, 'main', 5)
            g.tube((0, hy + 0.03, sz * 0.18), (0, hy - 0.06, sz * 0.36), 0.038, 0.008, 'second', 5)
    g.box(0, hy + 0.01, 0, 0.1, 0.12, 0.11, 'band')
    if X['gem']:
        for sx in (-1, 1):
            g.blob(sx * 0.052, hy + 0.01, 0, 0.012, 0.025, 0.025, 'gem', seg=6, rings=3)


# ------------------------------------------------------------------ recipe roll
def pick_weighted(rnd, items):
    tot = sum(w for _, w in items)
    x = rnd.uniform(0, tot)
    for it, w in items:
        x -= w
        if x <= 0:
            return it
    return items[-1][0]


def roll(seed, family=None, rarity=None):
    rnd = random.Random(seed)
    fam = family or pick_weighted(rnd, [(k, v[3]) for k, v in FAMILIES.items()])
    rar = rarity or pick_weighted(rnd, [(r[0], r[1]) for r in RARITIES])
    rk = RANK[rar]
    pal = rnd.choice(list(PALETTES))
    pat = rnd.choice(PATTERNS)
    fin = round(min(1.0, rnd.random() ** 2.2), 3)
    # material: what the main surface is made of
    metal_fams = {'helm', 'crown', 'bracers', 'cuffs', 'pick', 'vest'}
    mats = ['cloth'] if fam not in metal_fams else ['leather', 'metal']
    if fam in ('belt',):
        mats = ['leather']
    if fam == 'pendant':
        mats = ['metal']
    if fam in ('crown', 'pick'):
        mats = ['metal'] + (['crystal'] if rk >= 3 else [])
    if fam in ('cape', 'hood', 'tabard', 'softcap', 'brimmed', 'pointed') and rk >= 2:
        mats.append('fine cloth')
    mat = rnd.choice(mats)
    attrs = []
    if rk >= 1 and rnd.random() < 0.05 + 0.04 * rk:
        attrs.append('Gilded')
    if rnd.random() < 0.01 + 0.03 * rk:
        attrs.append('Glowing')
    if rnd.random() < 0.015:
        attrs.append('Lucky Pattern')
    if rnd.random() < 0.002 * (1 + rk):
        attrs.append('Aura')
    n_extra = [0, 1, 2, 3, 4][rk]
    X = {}
    E = []
    def extras(pool):
        p = list(pool); rnd.shuffle(p)
        return p[:n_extra + (1 if rnd.random() < 0.3 else 0)]
    if fam == 'brimmed':
        X['style'] = rnd.choice(['round', 'flat', 'tall', 'peak']); X['two_brim'] = rnd.random() < 0.4
        E = extras(['lamp', 'feather', 'gem', 'pin', 'ridge'])
    elif fam == 'pointed':
        E = extras(['tip', 'emblem', 'stars'])
    elif fam == 'helm':
        E = extras(['rivets', 'nose', 'cheeks', 'crest', 'spike', 'horns:' + rnd.choice(['up', 'curl', 'ram']), 'gem'])
        if rk >= 2 and not any(e.startswith('horns') for e in E) and rnd.random() < 0.5:
            E.append('horns:' + rnd.choice(['up', 'curl', 'ram']))
    elif fam == 'crown':
        X['points'] = rnd.choice(['spike', 'leaf', 'points', 'knobs'] + (['crystal'] if rk >= 3 else []))
        E = extras(['gem', 'gems', 'cap'])
    elif fam == 'hood':
        X['trimmed'] = rk >= 1 and rnd.random() < 0.6
    elif fam == 'mushroom':
        X['spots'] = rnd.randint(4, 8 + 3 * rk); X['glowing_spots'] = rk >= 2 or 'Glowing' in attrs
    elif fam == 'softcap':
        E = extras(['feather', 'pin', 'pompom'])
    elif fam == 'cape':
        X['length'] = rnd.choice([0.42, 0.55, 0.66, 0.8, 0.88])
        X['hem'] = rnd.choice(['straight', 'straight', 'ragged', 'pointed', 'scalloped', 'split'])
        X['edge_trim'] = rk >= 1 and rnd.random() < 0.7
        X['emblem'] = rnd.choice([None, 'diamond', 'star', 'circle', 'picks']) if rk >= 1 else None
        X['mantle'] = rk >= 2 and rnd.random() < 0.5
        X['fur_collar'] = X['mantle'] and rnd.random() < 0.5
    elif fam == 'pendant':
        X['shape'] = rnd.choice(['disc', 'sunburst', 'teardrop', 'crescent', 'tooth', 'cluster'])
    elif fam == 'vest':
        X['scales'] = mat == 'metal' and rnd.random() < 0.7; X['open'] = rnd.random() < 0.4
        E = extras(['buttons', 'straps', 'pauldrons'])
    elif fam == 'tabard':
        X['split_sides'] = rnd.random() < 0.5; X['hem_trim'] = rk >= 1; X['emblem'] = rk >= 1 and rnd.random() < 0.7; X['belt'] = rnd.random() < 0.6
    elif fam == 'belt':
        X['buckle'] = rnd.choice(['square', 'round', 'star'])
        E = [rnd.choice(['pouch', 'lantern', 'hammer', 'tassels', 'charm']) for _ in range(min(4, 1 + n_extra))]
    elif fam == 'bracers':
        X['glow_line'] = rk >= 2 or 'Glowing' in attrs; X['spikes'] = rnd.random() < 0.2 + 0.1 * rk; X['plate'] = rnd.random() < 0.5
    elif fam == 'cuffs':
        X['kind'] = rnd.choice(['fur', 'fold', 'greave'])
    elif fam == 'pick':
        X['shape'] = 'crystal' if mat == 'crystal' else rnd.choice(['classic', 'crescent', 'single'])
        X['wood'] = rnd.random() < 0.6; X['bands'] = rnd.randint(0, 3); X['gem'] = rk >= 2
    X['extras'] = E
    rec = {'seed': seed, 'family': fam, 'rarity': rar, 'palette': pal, 'pattern': pat if rnd.random() > 0.05 or 'Lucky Pattern' in attrs else 'solid',
           'finish': fin, 'material': mat, 'attrs': attrs, 'x': X, 'serial': rnd.randint(1, 400)}
    rec['name'] = make_name(rnd, rec)
    rec['story'] = 'Found by %s at %s' % (rnd.choice(FINDERS), rnd.choice(PLACES))
    return rec


def make_name(rnd, rec):
    fam = rec['family']
    noun = rnd.choice(FAMILIES[fam][2])
    if fam == 'helm' and any(e.startswith('horns') for e in rec['x'].get('extras', [])):
        noun = rnd.choice(['Hornhelm', 'Horned Helm', 'Ramhelm'])
    adj = rnd.choice(PALETTES[rec['palette']][3])
    mat_word = {'metal': rnd.choice(['Iron', 'Forged', 'Riveted']), 'crystal': 'Crystal', 'leather': rnd.choice(['Leather', 'Hide']),
                'fine cloth': rnd.choice(['Silk', 'Velvet', 'Embroidered']), 'cloth': rnd.choice(['Wool', 'Linen', 'Woven'])}[rec['material']]
    fin = [f[2] for f in FINISHES if f[0] <= rec['finish'] < f[1]][0]
    rk = RANK[rec['rarity']]
    if rk == 0:
        name = '%s %s' % (mat_word if rnd.random() < 0.5 else adj, noun)
    elif rk == 1:
        name = '%s %s %s' % (adj, mat_word, noun) if rnd.random() < 0.5 else '%s-%s %s' % (adj, rec['pattern'] if rec['pattern'] not in ('solid', 'trimmed') else 'trimmed', noun)
    elif rk == 2:
        name = '%s%s %s' % (rnd.choice(RARE_WORDS_A), rnd.choice(RARE_WORDS_B), noun)
    else:
        name = 'The %s%s %s of %s' % (rnd.choice(RARE_WORDS_A), rnd.choice(RARE_WORDS_B), noun, rnd.choice(PLACES).replace('the ', ''))
    if 'Gilded' in rec['attrs']:
        name = 'Gilded ' + name if not name.startswith('The ') else name.replace('The ', 'The Gilded ', 1)
    if rec['finish'] >= 0.45 and rk < 3 and rnd.random() < 0.5:
        name = 'Battered ' + name
    return name


# ------------------------------------------------------------------ colouring
def colours_for(rec):
    if rec.get('colours'):
        C = {k: hexc(v) for k, v in rec['colours'].items()}
        C.setdefault('metal', hexc(METALS['dark iron'])); C.setdefault('dark', hexc('#141010'))
        C.setdefault('horn', hexc('#d8ccb0')); C.setdefault('horntip', hexc('#5a4a3a')); C.setdefault('fur', hexc('#e8e4d8'))
        C.setdefault('leather', hexc('#3a2a1c')); C.setdefault('gem', C['glow']); C.setdefault('band', [c * 0.6 for c in C['main']])
        return C
    rnd = random.Random(rec['seed'] * 7 + 1)
    main_l, second_l, glow, _ = PALETTES[rec['palette']]
    mat = rec['material']
    rk = RANK[rec['rarity']]
    if mat == 'metal':
        mname = rnd.choice(['iron', 'dark iron', 'steel', 'bronze', 'copper'] + (['silver', 'gold'] if rk >= 2 else []))
        main = jitter(hexc(METALS[mname]), rnd, 0.03)
        second = hexc(rnd.choice(main_l))
    elif mat == 'leather':
        main = jitter(hexc(rnd.choice(LEATHERS)), rnd, 0.03)
        second = hexc(rnd.choice(main_l))
    elif mat == 'crystal':
        main = hexc(METALS[rnd.choice(['silver', 'gold', 'dark iron'])])
        second = hexc(glow)
    else:
        main = jitter(hexc(rnd.choice(main_l)), rnd)
        second = jitter(hexc(rnd.choice(second_l)), rnd)
    trim_metal = 'gold' if ('Gilded' in rec['attrs'] or (rk >= 3 and rnd.random() < 0.6)) else rnd.choice(['iron', 'bronze', 'copper', 'silver', 'gold' if rk >= 1 else 'iron'])
    trim = hexc(METALS[trim_metal]) if rnd.random() < 0.75 or 'Gilded' in rec['attrs'] else jitter(hexc(rnd.choice(second_l)), rnd)
    band = hexc(rnd.choice(LEATHERS)) if rnd.random() < 0.5 else [c * 0.6 for c in main]
    gem = hexc(rnd.choice(list(GEMS.values())))
    return {'main': main, 'second': second, 'trim': trim, 'band': band, 'glow': hexc(glow), 'gem': gem, 'metal': hexc(METALS['dark iron']),
            'leather': hexc(rnd.choice(LEATHERS)), 'fur': hexc(rnd.choice(FURS)), 'horn': hexc('#d8ccb0'), 'horntip': hexc('#5a4a3a'), 'dark': hexc('#141010')}


def paint(rec, g):
    C = colours_for(rec)
    rnd = random.Random(rec['seed'] * 13 + 5)
    pat = rec['pattern']
    fin = rec['finish']
    freq = rnd.uniform(18, 40)
    out = []
    ys = [p[1] for t in g.tris for p in t[:3]]
    ymin, ymax = (min(ys), max(ys)) if ys else (0, 1)
    glowing = 'Glowing' in rec['attrs']
    for (a, b, c, tag, grp) in g.tris:
        (cx, cy, cz), gid = grp
        rnd = random.Random(rec['seed'] * 1000003 + gid)
        col = list(C.get(tag, C['main']))
        lit = tag == 'glow'
        if tag == 'main':
            ang = math.atan2(cz, cx)
            if pat == 'stripes' and int(math.floor(ang * 6 / math.pi)) % 2:
                col = list(C['second'])
            elif pat == 'bands' and int(math.floor(cy * freq)) % 3 == 0:
                col = list(C['second'])
            elif pat == 'checks' and (int(math.floor(ang * 5 / math.pi)) + int(math.floor(cy * freq * 0.7))) % 2:
                col = list(C['second'])
            elif pat == 'two-tone' and (cx > 0) != (rec['seed'] % 2 == 0):
                col = list(C['second'])
            elif pat == 'speckle' and rnd.random() < 0.18:
                col = list(C['second'])
            elif pat == 'fade':
                t = (cy - ymin) / max(1e-6, ymax - ymin)
                col = [C['main'][q] * (1 - t) + C['second'][q] * t for q in range(3)]
            elif pat == 'diamond' and (int(math.floor((ang * 3 + cy * freq * 0.5))) + int(math.floor((ang * 3 - cy * freq * 0.5)))) % 2:
                col = list(C['second'])
            elif pat == 'cracks':
                lit = rnd.random() < 0.13
                col = list(C['glow']) if lit else [cc * 0.9 for cc in C['main']]
            elif pat == 'zigzag' and int(math.floor(cy * freq + 1.5 * abs(((ang * 4 / math.pi) % 2) - 1)))% 3 == 0:
                col = list(C['second'])
            elif pat == 'trimmed' and (cy - ymin) / max(1e-6, ymax - ymin) < 0.08:
                col = list(C['trim'])
            if glowing and rnd.random() < 0.08:
                col = list(C['glow'])
                lit = True
        # finish: wear darkens and desaturates random faces, and dulls metal
        if fin > 0.15 and tag not in ('glow', 'gem'):
            w = (fin - 0.15) / 0.85
            if rnd.random() < 0.15 + 0.5 * w:
                k = 1.0 - rnd.uniform(0.05, 0.3) * w
                grey = sum(col) / 3
                col = [(cc * 0.75 + grey * 0.25 * w) * k + 0.02 * w for cc in col]
        out.append((a, b, c, col, lit))
    return out


def build(rec, body='m'):
    """-> list of [bone, verts, cols]."""
    fam = rec['family']
    slot, bones = FAMILIES[fam][0], FAMILIES[fam][1]
    res = []
    for bone in bones:
        g = G()
        rnd = random.Random(rec['seed'] * 31 + 7)   # same shape for left and right
        X = rec['x']
        if fam in ('cape',):
            f_cape(g, rnd, None, X, body)
        elif fam == 'vest':
            f_vest(g, rnd, None, X, body)
        elif fam == 'tabard':
            f_tabard(g, rnd, None, X, body)
        elif fam == 'bracers':
            f_bracers(g, rnd, None, X, bone[-1])
        elif fam == 'cuffs':
            f_cuffs(g, rnd, None, X, bone[-1])
        else:
            globals()['f_' + fam](g, rnd, None, X)
        tris = paint(rec, g)
        verts, cols = [], []
        for a, b, c, col, lit in tris:
            for p in (a, b, c):
                verts.extend(round(v, 4) for v in p)
                cols.extend(round(v, 3) for v in col)
        res.append([bone, verts, cols])
    return res


def encode(rec, body='m'):
    """Compact mesh for the app: per bone [bone, base64 int16 xyz (1/8000 m), base64 rgb+flags per triangle].
    flags bit 0 = glows (drawn unlit)."""
    import base64, struct
    fam = rec['family']
    out = []
    for bone in FAMILIES[fam][1]:
        g = G()
        rnd = random.Random(rec['seed'] * 31 + 7)
        X = rec['x']
        if fam in ('cape', 'vest', 'tabard'):
            globals()['f_' + fam](g, rnd, None, X, body)
        elif fam in ('bracers', 'cuffs'):
            globals()['f_' + fam](g, rnd, None, X, bone[-1])
        else:
            globals()['f_' + fam](g, rnd, None, X)
        tris = paint(rec, g)
        vs, cs = [], bytearray()
        for a, b, c, col, lit in tris:
            for p in (a, b, c):
                vs.extend(max(-32767, min(32767, int(round(v * 8000)))) for v in p)
            cs.extend(max(0, min(255, int(round(v * 255)))) for v in col)
            cs.append(1 if lit else 0)
        out.append([bone, base64.b64encode(struct.pack('<%dh' % len(vs), *vs)).decode(), base64.b64encode(bytes(cs)).decode()])
    return out


HIDES_HAIR = {'brimmed', 'pointed', 'helm', 'hood', 'mushroom', 'softcap'}


def lab(n, seed0, out, families=None):
    items = []
    rnd = random.Random(seed0)
    for k in range(n):
        s = rnd.randint(1, 10 ** 9)
        rec = roll(s, family=(families[k % len(families)] if families else None))
        rec['slot'] = FAMILIES[rec['family']][0]
        rec['hides_hair'] = rec['family'] in HIDES_HAIR
        rec['parts'] = {'m': build(rec, 'm'), 'f': build(rec, 'f')}
        items.append(rec)
    json.dump(items, open(out, 'w'))
    return items


if __name__ == '__main__':
    items = lab(int(sys.argv[1]), int(sys.argv[2]), sys.argv[3])
    from collections import Counter
    print(Counter(i['rarity'] for i in items), Counter(i['family'] for i in items))
    for i in items[:12]:
        print(i['rarity'], '|', i['name'], '|', i['palette'], i['pattern'], i['finish'], i['attrs'])
