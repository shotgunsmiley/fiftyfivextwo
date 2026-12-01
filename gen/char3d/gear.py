"""Armour pieces (swappable, skinned like clothing) and the held tools (rigid, origin at the grip,
handle along +y, the way hero.gd hangs them from the right hand)."""
import math
import numpy as np
from geo import Part, gauss, smooth, loft, tube, rot_x, rot_y
import body as BD
import hair as HR
import head as HD

GEAR = ['pauldrons', 'breastplate', 'vambraces', 'greaves', 'helm', 'hood']


def pauldron(b, side, mat, lod):
    """Layered shoulder plates (two lames over a dome)."""
    j = BD.J[b]
    reg = 'pauldron_leather' if mat == 'leather' else 'pauldron_steel'
    K = 14 if not lod else 8
    out = []
    sh = j['sh_y']
    out.append(BD.arm_tube(b, side, 'pauldron', reg, 'none', mat, sh - 0.085, sh + 0.005, ease=lambda y: 0.014 + 0.005 * smooth(sh - 0.04, sh - 0.085, y),
                           K=K, rows=3 if not lod else 2, dome=True, flare_end=0.004))
    if not lod:
        # the lame sits just outside the dome's rim and follows the arm (no bell flare off the sleeve)
        out.append(BD.arm_tube(b, side, 'pauldron_lame', reg, 'none', mat, sh - 0.122, sh - 0.078, ease=0.017, K=K, rows=2, flare_end=0.003))
    return out


def build(b, kind, lod):
    j = BD.J[b]
    m = b == 'm'
    K = 32 if not lod else 16
    out = []
    if kind == 'pauldrons':
        out += pauldron(b, 1, 'metal', lod) + pauldron(b, -1, 'metal', lod)
    elif kind == 'breastplate':
        ease = lambda y: 0.034 + 0.006 * gauss(y, 1.3, 0.08)
        out.append(BD.torso_garment(b, 'cuirass', 'cuirass', 'none', 'metal', 0.97 if m else 0.95, 1.547 if m else 1.507, 0.035, ease, K=K,
                                    rows=12 if not lod else 6, neck_w=0.5))
        # tassets: two bands of plate below the waist
        for k in range(2 if not lod else 1):
            y0 = (0.90 if m else 0.88) - k * 0.055
            out.append(BD.band(b, 'fauld', 'fauld', 'none', 'metal', y0, y0 + 0.07, 0.036 + 0.01 * k, thick=0.006, K=K, tilt=0.02))
    elif kind == 'vambraces':
        for s in (1, -1):
            out.append(BD.arm_tube(b, s, 'vambrace', 'vambrace', 'none', 'metal', j['wrist'] - 0.005, j['elbow'] - 0.01,
                                   ease=lambda y: 0.020 + 0.006 * smooth(j['elbow'] - 0.1, j['elbow'], y), K=12 if not lod else 8, rows=4 if not lod else 2,
                                   flare_end=0.004))
    elif kind == 'greaves':
        for s in (1, -1):
            out.append(BD.leg_tube(b, s, 'greave', 'greave', 'none', 'metal', 0.36, j['knee'] - 0.02, ease=0.034, K=14 if not lod else 8,
                                   rows=4 if not lod else 2))
            out.append(BD.leg_tube(b, s, 'poleyn', 'greave', 'none', 'metal', j['knee'] - 0.04, j['knee'] + 0.06,
                                   ease=lambda y: 0.026 + 0.014 * gauss(y, j['knee'] + 0.01, 0.03), K=14 if not lod else 8, rows=3 if not lod else 2))
    elif kind == 'helm':
        hl = lambda th: np.interp(np.abs(th), [0, 0.6, 1.4, 2.4, math.pi], [0.70, 0.66, 0.52, 0.40, 0.38])
        out.append(HR.shell(b, 'helm', 'helm', hl, 0.012, K=32 if not lod else 16, rows=7 if not lod else 4, edge=0.02, slot='none', lock=0.0))
        out[-1].mat = 2
        # nasal guard
        if not lod:
            n = Part('nasal', 'helm', 'none', 'metal', 'head')
            path = HD.surface(b, np.zeros(4), np.array([0.70, 0.62, 0.54, 0.48]), np.array([0.026, 0.024, 0.036, 0.04]))
            tube(n, path, [0.008, 0.007, 0.006, 0.005], K=5, up=(1, 0, 0), squash=0.5)
            out.append(n)
    elif kind == 'hood':
        # a traveller's hood: thick wool framing the face, falling to the shoulders behind, with a
        # short mantle over the shoulders (worn with the bald/short hair so nothing pokes through)
        hl = lambda th: np.interp(np.abs(th), [0, 0.45, 0.85, 1.25, 1.8, math.pi], [0.86, 0.80, 0.40, -0.05, -0.40, -0.45])
        lf = lambda th, t, v: 0.016 * smooth(0.5, 1.0, v) * smooth(0.9, 2.2, np.abs(th)) + 0.008 * smooth(0.6, 1.0, v)
        out.append(HR.shell(b, 'hood', 'hood', hl, 0.02, K=32 if not lod else 16, rows=8 if not lod else 4, edge=0.012,
                            lift_fn=lf, slot='accent', lock=0.0))
        out[-1].mat = 0
        ease = lambda y: 0.05 + 0.02 * smooth(1.45, 1.30, y)
        out.append(BD.torso_garment(b, 'mantle', 'mantle', 'accent', 'cloth', 1.27 if m else 1.24, 1.56 if m else 1.51, 0.03, ease,
                                    K=K, rows=6 if not lod else 3, neck_w=0.5, fold=0.012))
    return out


# ------------------------------------------------------------------ tools (rigid)
def pickaxe(lod):
    p = Part('handle', 'wood', 'none', 'cloth', 'rigid')
    K = 8 if not lod else 5
    tube(p, np.array([[0, -0.12, 0], [0, 0.10, 0], [0, 0.45, 0], [0, 0.66, 0], [0, 0.74, 0]]), [0.019, 0.020, 0.022, 0.024, 0.023], K=K)
    g = Part('grip', 'wrap', 'none', 'leather', 'rigid')
    tube(g, np.array([[0, -0.085, 0], [0, 0.0, 0], [0, 0.07, 0]]), [0.0235, 0.024, 0.0235], K=K, cap0=False, cap1=False)
    h = Part('pickhead', 'pickhead', 'metal', 'metal', 'rigid')
    # the head: a curved spike one way and a flared chisel the other, through an iron eye
    path = np.array([[0, 0.655, -0.33], [0, 0.69, -0.24], [0, 0.712, -0.13], [0, 0.72, -0.03], [0, 0.72, 0.03], [0, 0.712, 0.12], [0, 0.69, 0.22],
                     [0, 0.66, 0.30]])
    rr = [(0.004, 0.003), (0.016, 0.013), (0.024, 0.02), (0.033, 0.03), (0.033, 0.03), (0.024, 0.02), (0.017, 0.03), (0.006, 0.042)]
    tube(h, path, rr, K=6 if not lod else 4, up=(0, 1, 0))
    e = Part('eye', 'iron', 'none', 'metal', 'rigid')
    tube(e, np.array([[0, 0.665, 0], [0, 0.685, 0], [0, 0.755, 0], [0, 0.765, 0]]), [0.03, 0.036, 0.036, 0.03], K=K)
    return [p, g, h, e]


def sword(lod):
    bl = Part('blade', 'blade', 'none', 'metal', 'rigid')
    ys = [0.10, 0.14, 0.40, 0.62, 0.74, 0.80]
    ws = [0.024, 0.028, 0.026, 0.022, 0.012, 0.0005]
    ts = [0.006, 0.0055, 0.005, 0.0045, 0.004, 0.0005]
    rings = []
    for y, w, t in zip(ys, ws, ts):
        # lens section: edges on +-z, thickness along x, a shallow fuller
        q = np.array([[0, y, -w], [-t, y, -w * 0.45], [-t * 0.7, y, 0], [-t, y, w * 0.45], [0, y, w], [t, y, w * 0.45], [t * 0.7, y, 0], [t, y, -w * 0.45], [0, y, -w]])
        rings.append(q)
    loft(bl, rings, vs=np.linspace(0, 1, len(rings)), cap0=True)
    gd = Part('guard', 'iron', 'none', 'metal', 'rigid')
    tube(gd, np.array([[0, 0.11, -0.11], [0, 0.095, -0.06], [0, 0.088, 0.0], [0, 0.095, 0.06], [0, 0.11, 0.11]]), [0.008, 0.011, 0.014, 0.011, 0.008],
         K=6 if not lod else 4, up=(1, 0, 0))
    gp = Part('grip', 'wrap', 'none', 'leather', 'rigid')
    tube(gp, np.array([[0, -0.095, 0], [0, 0.0, 0], [0, 0.085, 0]]), [0.017, 0.019, 0.017], K=8 if not lod else 5)
    pm = Part('pommel', 'iron', 'none', 'metal', 'rigid')
    tube(pm, np.array([[0, -0.14, 0], [0, -0.125, 0], [0, -0.105, 0], [0, -0.095, 0]]), [0.006, 0.022, 0.02, 0.01], K=8 if not lod else 5)
    return [bl, gd, gp, pm]
