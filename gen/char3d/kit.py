"""The piece catalogue: which Parts make each swappable piece (per body and LOD).

Runtime pieces (app/scripts/char_kit.gd merges the ones a look needs into one skinned mesh):
  {b}_head  {b}_hands  {b}_top_{tee|long|vest|bodice}  {b}_legs_{trousers|skirt}  {b}_boots
  {b}_hair{0-7}  {b}_beard{2,3,5}  {b}_gear_{pauldrons|breastplate|vambraces|greaves|helm}
Tools are separate rigid meshes: tool_pickaxe, tool_sword.
"""
import math
import numpy as np
from geo import Part, gauss, smooth, loft, tube, rot_x, rot_y, rot_z
import head as HD
import body as BD
import hair as HR
import gear as GR

TOPS = ['tee', 'long', 'vest', 'bodice']
LEGS = ['trousers', 'skirt']


def _neck_extend():
    # skin below the jaw down into the chest (shows through V and scoop necklines)
    for b, rows in (('m', [(-1.05, .092, .080, .072, .010, 2.4, 0.0), (-0.88, .074, .066, .068, .013, 2.3, 0.0)]),
                    ('f', [(-1.05, .082, .072, .064, .010, 2.4, 0.0), (-0.88, .064, .058, .060, .013, 2.3, 0.0)])):
        tab = HD.HEAD_TABLE[b]
        if tab[0][0] > -1.0:
            HD.HEAD_TABLE[b] = rows + tab


_neck_extend()
HEAD_T = [-1.05, -0.88] + HD.HEAD_T


def head(b, lod):
    if lod:
        T = [-1.05, -0.7, -0.24, -0.03, 0.08, 0.18, 0.27, 0.33, 0.39, 0.45, 0.53, 0.61, 0.68, 0.77, 0.88, 0.96, 1.0]
        h = HD.build_head(b, K=20, T=T)
    else:
        h = HD.build_head(b, T=HEAD_T)
    parts = [h]
    if not lod:
        parts += HD.build_ears(b)
    return parts


def hands(b, lod):
    return [BD.fist(b, 1, lod=lod), BD.fist(b, -1, lod=lod)]


def top(b, kind, lod):
    j = BD.J[b]
    K = 28 if not lod else 14
    rows = 14 if not lod else 7
    aK = 12 if not lod else 8
    out = []
    m = b == 'm'
    sh_y = j['sh_y']
    if kind == 'tee':
        hem = lambda th: 0.87 - 0.02 * np.cos(th) ** 2 if m else 0.88 - 0.015 * np.cos(th) ** 2
        ease = lambda y: 0.011 + 0.006 * gauss(y, 0.92, 0.06)
        out.append(BD.torso_garment(b, 'shirt', 'linen_torso', 'shirt', 'cloth', None, 1.555 if m else 1.515, 0.11 if m else 0.08, ease,
                                    K=K, rows=rows, hem_fn=hem, neck_w=0.35))
        for s in (1, -1):
            out.append(BD.arm_tube(b, s, 'sleeve', 'linen_sleeve', 'shirt', 'cloth', sh_y - 0.20, sh_y - 0.01, ease=0.013, K=aK, rows=4 if not lod else 2,
                                   dome=True, flare_end=0.008))
            out.append(BD.arm_tube(b, s, 'arm', 'arm_skin', 'skin', 'skin', j['wrist'] - 0.01, sh_y - 0.15, K=aK - 2, rows=10 if not lod else 5))
            if not lod:
                out.append(BD.arm_tube(b, s, 'wrap', 'wrap', 'none', 'leather', j['wrist'] - 0.004, j['wrist'] + 0.05, ease=0.004, K=aK - 2, rows=3))
    elif kind == 'long':
        def hem(th):
            # a split tunic: longer front and back panels, shorter at the sides
            a = np.abs(th)
            return (0.66 if m else 0.68) + 0.07 * gauss(a, math.pi / 2, 0.35)
        ease = lambda y: 0.013 + 0.004 * gauss(y, 1.0, 0.04)
        flare = lambda y: 0.018 * smooth(0.95, 0.66, y)
        out.append(BD.torso_garment(b, 'tunic', 'tunic_torso', 'shirt', 'cloth', None, 1.56 if m else 1.52, 0.05, ease, K=K, rows=rows + 2,
                                    hem_fn=hem, neck_w=0.6, flare=flare, bones='tunic'))
        for s in (1, -1):
            out.append(BD.arm_tube(b, s, 'sleeve', 'tunic_sleeve', 'shirt', 'cloth', j['wrist'] + 0.02, sh_y - 0.01,
                                   ease=lambda y: 0.012 + 0.006 * gauss(y, j['wrist'] + 0.15, 0.06), K=aK, rows=12 if not lod else 6, dome=True))
            out.append(BD.arm_tube(b, s, 'bracer', 'bracer', 'none', 'leather', j['wrist'] + 0.0, j['wrist'] + 0.12,
                                   ease=lambda y: 0.016 + 0.004 * smooth(j['wrist'] + 0.05, j['wrist'] + 0.12, y), K=aK, rows=4 if not lod else 2,
                                   flare_end=0.002))
        if not lod:
            out.append(BD.band(b, 'collar', 'trim', 'accent', 'cloth', (1.535 if m else 1.495), (1.556 if m else 1.516), 0.010, thick=0.006, K=K,
                               tilt=-0.04))
    elif kind == 'vest':
        # undershirt: sleeves and the top of the chest, then a leather jerkin over it
        ease = 0.009
        out.append(BD.torso_garment(b, 'undershirt', 'under_torso', 'shirt', 'cloth', 1.18 if m else 1.15, 1.552 if m else 1.512, 0.045, ease,
                                    K=K, rows=rows - 4 if not lod else rows - 2, neck_w=0.35))
        for s in (1, -1):
            out.append(BD.arm_tube(b, s, 'sleeve', 'tunic_sleeve', 'shirt', 'cloth', j['wrist'] + 0.02, sh_y - 0.01,
                                   ease=lambda y: 0.011 + 0.008 * gauss(y, j['wrist'] + 0.12, 0.06), K=aK, rows=12 if not lod else 6, dome=True))
            out.append(BD.arm_tube(b, s, 'bracer', 'bracer', 'none', 'leather', j['wrist'] + 0.0, j['wrist'] + 0.11,
                                   ease=lambda y: 0.017 + 0.004 * smooth(j['wrist'] + 0.05, j['wrist'] + 0.11, y), K=aK, rows=4 if not lod else 2))
        hem = lambda th: (0.80 if m else 0.82) - 0.02 * np.cos(th) ** 2
        ease2 = lambda y: 0.022 + 0.008 * smooth(1.0, 0.82, y)
        out.append(BD.torso_garment(b, 'jerkin', 'jerkin', 'none', 'leather', None, 1.548 if m else 1.508, 0.15 if m else 0.12, ease2, K=K, rows=rows,
                                    hem_fn=hem, neck_w=0.32))
        if not lod:
            out.append(BD.band(b, 'jerkin_trim', 'trim', 'accent', 'cloth', (0.80 if m else 0.82) - 0.004, (0.80 if m else 0.82) + 0.024, 0.030,
                               thick=0.005, K=K, tilt=0.02))
        out += GR.pauldron(b, -1, 'leather', lod)
    elif kind == 'bodice':
        ease = 0.008
        out.append(BD.torso_garment(b, 'blouse', 'blouse_torso', 'shirt', 'cloth', 1.10 if not m else 1.12, 1.50 if not m else 1.545, 0.10, ease,
                                    K=K, rows=rows - 4, neck_w=0.9))
        for s in (1, -1):
            out.append(BD.arm_tube(b, s, 'puff', 'linen_sleeve', 'shirt', 'cloth', sh_y - 0.17, sh_y - 0.01,
                                   ease=lambda y: 0.016 + 0.012 * gauss(y, sh_y - 0.08, 0.05), K=aK, rows=5 if not lod else 3, dome=True, flare_end=-0.004))
            out.append(BD.arm_tube(b, s, 'arm', 'arm_skin', 'skin', 'skin', j['wrist'] - 0.01, sh_y - 0.12, K=aK - 2, rows=10 if not lod else 5))
        hem = lambda th: (0.90 if not m else 0.92) - 0.03 * np.cos(th) ** 2
        top_fn = 1.34 if not m else 1.37
        out.append(BD.torso_garment(b, 'corset', 'bodice', 'accent', 'cloth', None, top_fn, -0.03, 0.017, K=K, rows=10 if not lod else 6,
                                    hem_fn=hem, neck_w=0.5))
    return out


def legs(b, kind, lod):
    j = BD.J[b]
    out = []
    K = 16 if not lod else 9
    if kind == 'trousers':
        ease = lambda y: 0.008 + 0.016 * gauss(y, 0.45, 0.04) + 0.012 * gauss(y, 0.68, 0.14) - 0.008 * smooth(0.40, 0.34, y)
        for s in (1, -1):
            out.append(BD.leg_tube(b, s, 'trouser_leg', 'trousers', 'pants', 'cloth', 0.31, 0.985, ease=ease, K=K, rows=12 if not lod else 6))
        out.append(BD.seat(b, 'seat', 'seat', 'pants', 0.80 if b == 'm' else 0.79, 1.05 if b == 'm' else 1.03, 0.010, K=28 if not lod else 14,
                           rows=6 if not lod else 3))
    else:
        # a long skirt: rings from the waist to the ankles, gathered folds toward the hem
        p = Part('skirt', 'skirt', 'pants', 'cloth', 'skirt')
        Kf = 30 if not lod else 16
        us, th = BD._us(Kf)
        ys = [1.05, 1.0, 0.92, 0.82, 0.70, 0.56, 0.42, 0.28, 0.16, 0.085] if b == 'f' else [1.06, 1.0, 0.92, 0.82, 0.70, 0.56, 0.42, 0.28, 0.16, 0.085]
        if lod:
            ys = ys[::2] + [ys[-1]]
        rings = []
        for y in ys:
            yy = np.full_like(th, y)
            e = 0.012 + 0.10 * smooth(0.95, 0.10, y) ** 1.2
            q = BD.torso_point(b, th, np.maximum(yy, 0.82), e)
            q[:, 1] = y
            # broader at the back and sides, folds deepen toward the hem
            fold = 0.012 * smooth(0.95, 0.2, y) * np.sin(th * 8.0)
            cen = np.array([0, y, 0.01])
            d = q - cen
            ln = np.linalg.norm(d[:, [0, 2]], axis=1, keepdims=True) + 1e-9
            q[:, [0, 2]] += d[:, [0, 2]] / ln * fold[:, None]
            rings.append(q)
        loft(p, rings, vs=np.linspace(0, 1, len(rings)))
        out.append(p)
    return out


def boots(b, lod):
    return BD.boot(b, 1, lod) + BD.boot(b, -1, lod)


def belt(b, kind, lod):
    m = b == 'm'
    out = []
    K = 30 if not lod else 16
    if kind == 'bodice':
        return out
    y0 = 0.995 if m else 0.985
    if kind == 'long':
        y0 = 1.005 if m else 0.99
    ease = {'tee': 0.020, 'long': 0.030, 'vest': 0.036, 'bodice': 0.02}[kind]
    out.append(BD.band(b, 'belt', 'belt', 'none', 'leather', y0, y0 + 0.042, ease, thick=0.007, K=K, tilt=0.012))
    # buckle: a frame with a pin, and a pouch on the right hip
    c = BD.torso_point(b, np.array([0.0]), np.array([y0 + 0.021 + 0.012]), ease + 0.010)[0]
    bk = Part('buckle', 'buckle', 'none', 'metal', 'torso')
    BD.rbox(bk, c, (0.024, 0.026, 0.005))
    out.append(bk)
    if not lod:
        pc = BD.torso_point(b, np.array([-1.05]), np.array([y0 - 0.03]), ease + 0.030)[0]
        po = Part('pouch', 'pouch', 'none', 'leather', 'torso')
        R = rot_y(-1.05 + math.pi)
        tube(po, np.array([pc + [0, 0.035, 0], pc + [0, 0.0, 0], pc + [0, -0.035, 0], pc + [0, -0.045, 0]]),
             [(0.034, 0.016), (0.038, 0.02), (0.034, 0.018), (0.02, 0.01)], K=8, up=(math.sin(-1.05) * -1, 0, -math.cos(-1.05)))
        out.append(po)
    return out


def outfit_pieces(b, lod):
    """All runtime pieces for one body at one LOD: {piece_name: [Part]}."""
    P = {}
    P['%s_head' % b] = head(b, lod)
    P['%s_hands' % b] = hands(b, lod)
    for t in TOPS:
        P['%s_top_%s' % (b, t)] = top(b, t, lod) + belt(b, t, lod)
    for l in LEGS:
        P['%s_legs_%s' % (b, l)] = legs(b, l, lod)
    P['%s_boots' % b] = boots(b, lod)
    for s in range(8):
        h = HR.build_hair(b, s, lod)
        if h:
            P['%s_hair%d' % (b, s)] = h
    for f in (2, 3, 5):
        P['%s_beard%d' % (b, f)] = HR.build_beard(b, f, lod)
    for g in GR.GEAR:
        P['%s_gear_%s' % (b, g)] = GR.build(b, g, lod)
    return P


def tools(lod):
    return {'tool_pickaxe': GR.pickaxe(lod), 'tool_sword': GR.sword(lod)}
