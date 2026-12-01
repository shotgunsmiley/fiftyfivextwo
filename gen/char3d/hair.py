"""Hair and beards: shells laid on the head surface (head.surface) with lifted, tapered edges and
locks along the hairline, plus volumes (long drape, braid, ponytail, bun, mohawk crest).
Style ids follow the game's appearance "hair_style": 0 crop, 1 long, 2 braid, 3 mohawk, 4 swept,
5 bald, 6 ponytail, 7 bun. Face ids: 0 plain, 1 freckles, 2 moustache, 3 short beard, 4 scar, 5 grand beard.
"""
import math
import numpy as np
from geo import Part, TAU, gauss, smooth, theta_of_u, loft, tube
import head as HD

LOCKS = 10        # hair is grouped into this many swept locks round the head
SWEEP = 2.4       # how far a lock twists from the crown to its tip (radians of the ridge pattern)


def _hairline(th, front, temple, side, back, jag=0.0, n=0):
    a = np.abs(th)
    t = np.interp(a, [0.0, 0.55, 0.95, 1.6, 2.2, math.pi], [front, front - 0.01, temple, side, (side + back) * 0.5, back])
    if jag:
        # rounded lock tips (a soft scallop, not a saw edge), fading out toward the back
        t = t - jag * (0.5 + 0.5 * np.cos(th * n)) ** 1.5 * (1.0 - 0.6 * smooth(1.2, 2.4, a))
    return t


def shell(b, name, region, hl, lift, K=36, rows=9, edge=0.003, lift_fn=None, dense=0.35, th_range=None, slot='hair', lock=0.0065, locks=LOCKS):
    """A cap from the crown down to the hairline. hl(theta) -> t of the hairline. lift: thickness at the crown.
    lift_fn(theta, t, v) -> extra lift. The last ring tucks back to the skin so the edge reads as a lock."""
    p = Part(name, region, slot, 'hair', 'head')
    if th_range is None:
        us = np.linspace(0, 1, K + 1)
        th = np.array([theta_of_u(u, dense) for u in us])
    else:
        th = np.linspace(th_range[0], th_range[1], K + 1)
    t_edge = hl(th)
    rings, vs = [], []
    # extra rings just under the crown: the skull curves fast there, and with only the regular rows
    # the flat chord between the crown cap and the first ring dipped inside the scalp (the pale patch
    # the gameplay camera saw on top of hair, helms and hoods)
    vlist = sorted(set([0.0, 0.03, 0.07] + [i / rows for i in range(1, rows + 1)]))
    for v in vlist:
        t = 1.0 - (1.0 - t_edge) * (v ** 0.85)
        L = lift * (1.0 - 0.55 * v ** 2) + (lift_fn(th, t, v) if lift_fn else 0.0)
        # clumped locks: ridges that run from the crown to the hairline
        # grouped locks: broad ridges that sweep round from the crown and deepen toward the tips
        L = L + lock * (np.abs(np.sin(th * locks * 0.5 + v * SWEEP)) ** 0.6 - 0.45) * smooth(0.0, 0.45, v)
        rings.append(HD.surface(b, th, t, L))
        vs.append(v * 0.9)
    # tuck: the underside of the edge, back down onto the skin just inside the hairline
    t_in = t_edge + 0.012
    rings.append(HD.surface(b, th, t_in, edge * 0.3))
    vs.append(1.0)
    # closed at the crown (an open crown showed the scalp as a bright spot)
    loft(p, rings, vs=vs, cap0=True)
    # orientation: outward from the head centre (the loft guesses from ring centres, which is
    # wrong for a cap); re-wind against the head's centre line
    _rewind(p, b)
    return p


def _rewind(p, b):
    chin, H = HD.HEAD_POS[b]
    P, F = p.positions(), p.faces()
    tri = P[F]
    nrm = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    mid = tri.mean(axis=1)
    c = np.stack([np.zeros(len(mid)), np.clip(mid[:, 1], chin + 0.3 * H, chin + 0.62 * H), np.zeros(len(mid))], axis=1)
    out = mid - c
    flip = np.einsum('ij,ij->i', nrm, out) < 0
    F = F.copy()
    F[flip] = F[flip][:, ::-1]
    p.F = [F]


def drape(b, name, region, t_top, y_bot, width, thick, K=20, rows=8, flare=0.02, bones='hair_long'):
    """Long hair falling down the back: rings of an arc (outer then inner surface) from the back of the head down."""
    p = Part(name, region, 'hair', 'hair', bones)
    chin, H = HD.HEAD_POS[b]
    y_top = chin + t_top * H
    rings, vs = [], []
    for i in range(rows + 1):
        s = i / rows
        y = y_top + (y_bot - y_top) * s
        a = np.linspace(-width, width, K // 2 + 1) + math.pi
        # follow the head at the top, then fall straight, flaring a little toward the ends
        t = np.clip((y - chin) / H, -0.7, 1.0)
        base = HD.surface(b, a, np.full_like(a, max(t_top - 0.25 * s, -0.7)), 0.01)
        hx = np.abs(base[:, 0]).max() + 0.0
        r_out = (0.016 + flare * s) + 0.004 * np.sin(a * 7.0 + s * 2)
        out = base.copy()
        out[:, 1] = y
        # keep clear of the back and shoulders below the head
        depth_min = (0.10 if b == 'm' else 0.098) * smooth(0.3, 1.0, s)
        out[:, 2] = np.maximum(out[:, 2] + r_out * np.cos(a - math.pi), depth_min * np.cos(a - math.pi) + 0.02)
        out[:, 0] = out[:, 0] * (1.0 + 0.35 * s) + np.sin(a - math.pi) * r_out
        inn = out.copy()
        inn[:, 2] -= thick * np.cos(a - math.pi)
        inn[:, 0] -= np.sin(a - math.pi) * thick * 0.5
        ring = np.vstack([out, inn[::-1], out[:1]])
        rings.append(ring)
        vs.append(s)
    loft(p, rings, vs=vs, cap1=False)
    P, F = p.positions(), p.faces()
    tri = P[F]
    nrm = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    mid = tri.mean(axis=1)
    out = mid - np.stack([np.zeros(len(mid)), mid[:, 1], np.full(len(mid), 0.06)], axis=1)
    flip = np.einsum('ij,ij->i', nrm, out) < 0
    F[flip] = F[flip][:, ::-1]
    p.F = [F]
    return p


def build_hair(b, style, lod=0):
    """Returns a list of Parts for one hairstyle (empty for bald)."""
    K = 36 if not lod else 18
    rows = 9 if not lod else 5
    reg = 'hair%d_%s' % (style, b)
    f = b == 'f'
    out = []
    if style == 5:
        return out
    if style in (0, 2, 6, 7):            # short cap; braid, ponytail and bun pull it back
        back = 0.30 if style == 0 else 0.34
        hl = lambda th: _hairline(th, 0.86, 0.80, 0.70, back, jag=0.022 if style == 0 else 0.012, n=7)
        lift = 0.010 if style == 0 else 0.008
        lf = (lambda th, t, v: 0.006 * gauss(th, 0.0, 0.5) * gauss(t, 0.86, 0.06)) if style == 0 else None
        out.append(shell(b, 'hair', reg, hl, lift, K=K, rows=rows, lift_fn=lf))
        if style == 2:   # braid: beads down the back of the neck
            chin, H = HD.HEAD_POS[b]
            top = HD.surface(b, np.array([math.pi]), np.array([0.32]), 0.008)[0]
            n = 7 if not lod else 4
            braid = Part('braid', reg + '_x', 'hair', 'hair', 'hair_long')
            for i in range(n):
                y = top[1] - 0.03 - i * 0.034
                z = top[2] + 0.01 + 0.03 * smooth(0, 3, i) + 0.004
                r = 0.017 - 0.0012 * i
                tube(braid, np.array([[0, y + r * 1.2, z], [0, y, z + 0.004], [0, y - r * 1.2, z]]), [r * 0.4, r, r * 0.4],
                     K=8 if not lod else 5, up=(1, 0, 0))
            out.append(braid)
        if style == 6:   # ponytail: a tie and a tapering tail
            top = HD.surface(b, np.array([math.pi]), np.array([0.5]), 0.01)[0]
            tail = Part('tail', reg + '_x', 'hair', 'hair', 'hair_long')
            path = np.array([[0, top[1], top[2] - 0.01], [0, top[1] - 0.03, top[2] + 0.03], [0, top[1] - 0.09, top[2] + 0.045],
                             [0, top[1] - 0.16, top[2] + 0.035], [0, top[1] - 0.22, top[2] + 0.03]])
            tube(tail, path, [0.022, 0.028, 0.026, 0.018, 0.004], K=10 if not lod else 6, up=(1, 0, 0))
            tie = Part('tie', 'strap', 'accent', 'leather', 'head')
            tube(tie, np.array([[0, top[1] + 0.006, top[2] - 0.006], [0, top[1] - 0.012, top[2] + 0.012]]), [0.017, 0.017], K=10 if not lod else 6, up=(1, 0, 0))
            out += [tail, tie]
        if style == 7:   # bun at the back of the crown
            c = HD.surface(b, np.array([math.pi]), np.array([0.78]), 0.03)[0]
            bun = Part('bun', reg + '_x', 'hair', 'hair', 'head')
            path = np.array([[0, c[1] + 0.035, c[2] - 0.01], [0, c[1] + 0.02, c[2] + 0.015], [0, c[1] - 0.005, c[2] + 0.025],
                             [0, c[1] - 0.03, c[2] + 0.01]])
            tube(bun, path, [0.01, 0.034, 0.034, 0.01], K=12 if not lod else 7, up=(1, 0, 0))
            out.append(bun)
    elif style == 1:                       # long: parted, over the ears, down the back
        hl = lambda th: _hairline(th, 0.86, 0.72, 0.40, 0.30, jag=0.015, n=8)
        lf = lambda th, t, v: 0.006 * smooth(0.5, 1.2, np.abs(th)) * smooth(0.75, 0.45, t) + 0.004 * np.sin(th * 9)
        out.append(shell(b, 'hair', reg, hl, 0.012, K=K, rows=rows, lift_fn=lf))
        chin, H = HD.HEAD_POS[b]
        y_bot = chin - (0.20 if f else 0.13)
        out.append(drape(b, 'drape', reg + '_x', 0.55, y_bot, 1.75, 0.018, K=22 if not lod else 12, rows=8 if not lod else 4))
    elif style == 3:                       # mohawk: shaved sides and a crest of spikes
        hl = lambda th: _hairline(th, 0.84, 0.80, 0.70, 0.30)
        out.append(shell(b, 'hair', reg, hl, 0.0035, K=K, rows=rows, lock=0.0))
        crest = Part('crest', reg + '_x', 'hair', 'hair', 'head')
        n = 11 if not lod else 6
        th = np.linspace(-0.22, 0.22, 7 if not lod else 5)
        rings = []
        for i in range(n + 1):
            s = i / n
            # walk from the forehead over the crown to the back of the head
            ang = s * math.pi
            tt = np.full_like(th, 0.83)
            if s < 0.5:
                tt = 0.83 + (1.0 - 0.83) * (s / 0.5)
                tht = th
            else:
                tt = 1.0 - (1.0 - 0.32) * ((s - 0.5) / 0.5)
                tht = math.pi - th
            spike = 0.042 + 0.022 * abs(math.sin(i * math.pi * 0.5)) - 0.02 * abs(s - 0.45)
            L = spike * np.cos(th / 0.22 * math.pi * 0.5) ** 0.7 + 0.002
            pts = HD.surface(b, tht, np.full_like(th, tt), L)
            rings.append(pts)
        # rings here run across the crest; loft along the walk
        R = np.stack(rings)              # (n+1, m, 3)
        across = [R[:, k, :] for k in range(R.shape[1])]
        loft(crest, across, vs=np.linspace(0, 1, len(across)))
        _rewind(crest, b)
        out.append(crest)
    elif style == 4:                       # swept: a fringe brushed to one side
        hl = lambda th: _hairline(th, 0.79, 0.75, 0.66, 0.30, jag=0.025, n=6)
        lf = lambda th, t, v: 0.016 * gauss(th, -0.35, 0.6) * gauss(t, 0.84, 0.07) + 0.004 * smooth(0.6, 1.0, t)
        out.append(shell(b, 'hair', reg, hl, 0.013, K=K, rows=rows, lift_fn=lf))
    return out


def build_beard(b, face, lod=0):
    out = []
    reg = 'beard%d' % face
    if face in (2, 3, 5):
        m = Part('moustache', 'beard2', 'hair', 'hair', 'head')
        K = 14 if not lod else 7
        th = np.linspace(-0.62, 0.62, K + 1)
        q = np.abs(th) / 0.62
        rings = []
        for i in range(5):
            v = i / 4
            t_lo = 0.345 - 0.075 * q ** 2.2
            t = t_lo + 0.05 * v * (1 - 0.4 * q)
            L = 0.0075 * (1 - q ** 3) * np.sin(math.pi * (0.15 + 0.7 * v)) + 0.0012
            rings.append(HD.surface(b, th, t, L))
        loft(m, rings, vs=np.linspace(0, 1, 5))
        _rewind(m, b)
        out.append(m)
    if face in (3, 5):
        K = 26 if not lod else 12
        th = np.linspace(-1.5, 1.5, K + 1)
        rows = 9 if not lod else 5
        p = Part('beard', 'beard3', 'hair', 'hair', 'head')
        rings = []
        grand = face == 5
        for i in range(rows + 1):
            v = i / rows
            # from under the jaw up to the cheeks; sideburns climb toward the ears
            t_low = -0.14 if grand else -0.03
            t_top = 0.30 + 0.24 * smooth(0.5, 1.4, np.abs(th))
            t = t_low + (t_top - t_low) * v
            # keep the lips clear: dip the beard away round the mouth
            mouth = gauss(th, 0.0, 0.38) * gauss(t, 0.31, 0.05)
            L = (0.0065 if not grand else 0.016) * (1.0 - 0.6 * v ** 2) * (1.0 - mouth) + 0.0012
            L = L * (1.0 - 0.85 * smooth(1.3, 1.5, np.abs(th)) * (v > 0.6))
            rings.append(HD.surface(b, th, t, L))
        # tuck the top edge back to the skin
        rings.append(HD.surface(b, th, t_top + 0.01, 0.0008))
        R = np.stack(rings)
        loft(p, list(R), vs=np.linspace(0, 1, len(R)))
        if grand:
            # a full beard falls from the chin over the chest
            g = Part('beard_long', 'beard5', 'hair', 'hair', 'beard_long')
            chin, H = HD.HEAD_POS[b]
            th2 = np.linspace(-0.9, 0.9, 11 if not lod else 6)
            rr = []
            for k, (dy, sc, fw) in enumerate([(0.0, 1.0, 0.0), (-0.04, 0.9, 0.01), (-0.08, 0.72, 0.018), (-0.12, 0.45, 0.02), (-0.15, 0.12, 0.016)]):
                base = HD.surface(b, th2, np.full_like(th2, -0.06), 0.014)
                c = base.mean(axis=0)
                q = c + (base - c) * np.array([sc, 1, sc])
                q[:, 1] = base[:, 1] + dy
                q[:, 2] -= fw
                rr.append(q)
            # close the back: mirror inward
            rings2 = []
            for q in rr:
                inner = q.copy()
                inner[:, 2] += 0.03
                rings2.append(np.vstack([q, inner[::-1], q[:1]]))
            loft(g, rings2, vs=np.linspace(0, 1, len(rings2)), cap1=True)
            out.append(g)
        _rewind(p, b)
        out.append(p)
    return out
