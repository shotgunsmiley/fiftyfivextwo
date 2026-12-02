"""Builds the skinned character kit for the game.

    /root/tools/bpyenv/bin/python gen/char3d/build.py [out_dir]     (default: app/chars)

Outputs (all generated, deterministic):
  kit.bin / kit.json   - every piece at 2 LODs: positions, normals, UVs, custom f32x4 (tint slot, baked AO,
                         atlas page, material), 4 bone indices + weights, triangle indices
  atlas_skin.png       - 1024x1024: faces, ears, hands, arms, hair, beards
  atlas_gear.png       - 1024x1024: clothing, leather, boots, armour, tools
"""
import os
import sys
import json
import math
import time
import numpy as np
from PIL import Image
from scipy import ndimage

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import geo
import kit
import skin as SK
import paint as PT

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, 'app', 'chars')
ATLAS = 1024
PAD = 4
SKIN_PREFIX = ('face_', 'ear_', 'hand_', 'arm_skin', 'hair', 'beard')
MULT = {'face_': 2.5, 'ear_': 1.2, 'hand_': 1.3, 'hair': 1.0, 'beard': 1.2, 'buckle': 2.0, 'pickhead': 1.5, 'blade': 1.4,
        'boot_sole': 0.5, 'seat': 0.8, 'trim': 1.3, 'iron': 1.5, 'wood': 1.2, 'wrap': 1.5}


def page_of(region):
    return 0 if region.startswith(SKIN_PREFIX) else 1


def island_uv(part):
    """UVs with several islands laid side by side in u inside the part's region."""
    UV = part.uvs().copy()
    isl = sorted(set(part.islands + [0]))
    if len(isl) <= 1:
        return UV
    n = len(isl)
    bounds = isl + [part.n]
    for i in range(n):
        a, b_ = bounds[i], bounds[i + 1]
        UV[a:b_, 0] = (i + UV[a:b_, 0]) / n
    return UV


def jac_lengths(P, F, UV):
    e1 = P[F[:, 1]] - P[F[:, 0]]
    e2 = P[F[:, 2]] - P[F[:, 0]]
    d1 = UV[F[:, 1]] - UV[F[:, 0]]
    d2 = UV[F[:, 2]] - UV[F[:, 0]]
    det = d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]
    ok = np.abs(det) > 1e-12
    inv = 1.0 / np.where(ok, det, 1)
    dPu = (e1 * d2[:, 1:2] - e2 * d1[:, 1:2]) * inv[:, None]
    dPv = (e2 * d1[:, 0:1] - e1 * d2[:, 0:1]) * inv[:, None]
    area = 0.5 * np.linalg.norm(np.cross(e1, e2), axis=1) * ok
    if area.sum() <= 0:
        return 0.05, 0.05
    lu = (np.linalg.norm(dPu, axis=1) * area).sum() / area.sum()
    lv = (np.linalg.norm(dPv, axis=1) * area).sum() / area.sum()
    return min(lu, 2.0), min(lv, 2.0)


def shelf_pack(sizes, scale):
    """sizes: {name: (w_m, h_m)} -> rects at px-per-metre 'scale', or None if they do not fit."""
    items = sorted(sizes.items(), key=lambda kv: -kv[1][1])
    x = y = rowh = 0
    rects = {}
    for name, (w, h) in items:
        W = max(8, int(round(w * scale)))
        H = max(8, int(round(h * scale)))
        if W + PAD * 2 > ATLAS:
            return None
        if x + W + PAD * 2 > ATLAS:
            x = 0
            y += rowh
            rowh = 0
        rects[name] = (x + PAD, y + PAD, W, H)
        x += W + PAD * 2
        rowh = max(rowh, H + PAD * 2)
        if y + rowh > ATLAS:
            return None
    return rects


def raster(UVpx, F, attrs, W, H):
    """Rasterise triangles (UV in pixels) carrying per-vertex attributes; returns (H, W, k), mask."""
    k = attrs.shape[1]
    out = np.zeros((H, W, k))
    mask = np.zeros((H, W), bool)
    for f in F:
        a, b, c = UVpx[f]
        x0 = max(int(math.floor(min(a[0], b[0], c[0]))), 0)
        x1 = min(int(math.ceil(max(a[0], b[0], c[0]))), W - 1)
        y0 = max(int(math.floor(min(a[1], b[1], c[1]))), 0)
        y1 = min(int(math.ceil(max(a[1], b[1], c[1]))), H - 1)
        if x1 < x0 or y1 < y0:
            continue
        xs, ys = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        d = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(d) < 1e-12:
            continue
        l1 = ((b[1] - c[1]) * (xs - c[0]) + (c[0] - b[0]) * (ys - c[1])) / d
        l2 = ((c[1] - a[1]) * (xs - c[0]) + (a[0] - c[0]) * (ys - c[1])) / d
        l3 = 1 - l1 - l2
        inside = (l1 >= -0.02) & (l2 >= -0.02) & (l3 >= -0.02)
        if not inside.any():
            continue
        val = l1[..., None] * attrs[f[0]] + l2[..., None] * attrs[f[1]] + l3[..., None] * attrs[f[2]]
        sub = out[y0:y1 + 1, x0:x1 + 1]
        sub[inside] = val[inside]
        mask[y0:y1 + 1, x0:x1 + 1] |= inside
    if not mask.all() and mask.any():
        idx = ndimage.distance_transform_edt(~mask, return_distances=False, return_indices=True)
        out = out[idx[0], idx[1]]
    return out, mask


def ao_bake(targets, occluders, rays=24, dist=0.22):
    """Per-vertex ambient occlusion by ray casting (Blender BVH). targets: list of (P, N)."""
    import bpy  # noqa: F401  (loads mathutils)
    from mathutils.bvhtree import BVHTree
    from mathutils import Vector
    V, Fs, base = [], [], 0
    for (P, F) in occluders:
        V.append(P)
        Fs.append(F + base)
        base += len(P)
    V = np.concatenate(V)
    Fs = np.concatenate(Fs)
    bvh = BVHTree.FromPolygons([tuple(v) for v in V], [tuple(f) for f in Fs], all_triangles=True)
    rng = np.random.default_rng(7)
    # a fixed set of cosine-weighted directions around +z, rotated to each normal
    u1, u2 = rng.random(rays), rng.random(rays)
    r = np.sqrt(u1)
    ph = 2 * math.pi * u2
    D = np.stack([r * np.cos(ph), r * np.sin(ph), np.sqrt(1 - u1)], axis=1)
    out = []
    for (P, N) in targets:
        ao = np.ones(len(P))
        for i in range(len(P)):
            n = N[i]
            t = np.cross(n, [0, 1, 0] if abs(n[1]) < 0.9 else [1, 0, 0])
            t /= np.linalg.norm(t) + 1e-12
            bt = np.cross(n, t)
            o = Vector(P[i] + n * 0.003)
            occ = 0.0
            for d in D:
                w = d[0] * t + d[1] * bt + d[2] * n
                hit = bvh.ray_cast(o, Vector(w), dist)
                if hit[0] is not None:
                    occ += 1.0 - (hit[3] / dist) ** 0.5 * 0.6
            ao[i] = 1.0 - occ / rays
        out.append(ao)
    return out


def main():
    t0 = time.time()
    os.makedirs(OUT, exist_ok=True)
    pieces = {}
    for lod in (0, 1):
        for b in 'mf':
            for name, parts in kit.outfit_pieces(b, lod).items():
                pieces[(name, lod)] = (b, parts)
        for name, parts in kit.tools(lod).items():
            pieces[(name, lod)] = ('m', parts)
    print('built geometry', len(pieces), 'pieces in %.1fs' % (time.time() - t0))
    # ---- region sizes from the LOD0 parts
    rep = {}
    for (name, lod), (b, parts) in pieces.items():
        if lod:
            continue
        for p in parts:
            UV = island_uv(p)
            P, F = p.positions(), p.faces()
            area = 0.5 * np.linalg.norm(np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]]), axis=1).sum()
            if p.region not in rep or area > rep[p.region][0]:
                rep[p.region] = (area, p, b, UV)
    sizes = [{}, {}]
    for reg, (area, p, b, UV) in rep.items():
        lu, lv = jac_lengths(p.positions(), p.faces(), UV)
        m = 1.0
        for k, v in MULT.items():
            if reg.startswith(k):
                m = v
        sizes[page_of(reg)][reg] = (lu * m, lv * m)
    rects = [None, None]
    scales = [0, 0]
    for pg in (0, 1):
        lo, hi = 50.0, 5000.0
        for _ in range(30):
            mid = (lo + hi) / 2
            if shelf_pack(sizes[pg], mid) is None:
                hi = mid
            else:
                lo = mid
        rects[pg] = shelf_pack(sizes[pg], lo)
        scales[pg] = lo
        print('atlas', pg, 'px/m %.0f' % lo, len(rects[pg]), 'regions')
    # ---- paint
    pages = [np.zeros((ATLAS, ATLAS, 4)), np.zeros((ATLAS, ATLAS, 4))]
    for reg, (area, p, b, UV) in rep.items():
        pg = page_of(reg)
        x, y, W, H = rects[pg][reg]
        P, F = p.positions(), p.faces()
        N = geo.smooth_normals(P, F, p.hard)
        UVpx = UV * np.array([W, H])
        maps, mask = raster(UVpx, F, np.concatenate([P, N], axis=1), W, H)
        ppm = scales[pg] * (W / max(sizes[pg][reg][0] * scales[pg], 1))
        c = PT.Ctx(reg, W, H, maps[..., :3], maps[..., 3:], mask, ppm)
        img = PT.painter(reg)(c)
        pages[pg][y:y + H, x:x + W] = img
        # bleed the edges into the padding so mipmaps do not pick up the neighbours
        pages[pg][y - PAD:y, x:x + W] = img[:1]
        pages[pg][y + H:y + H + PAD, x:x + W] = img[-1:]
        pages[pg][y - PAD:y + H + PAD, x - PAD:x] = pages[pg][y - PAD:y + H + PAD, x:x + 1]
        pages[pg][y - PAD:y + H + PAD, x + W:x + W + PAD] = pages[pg][y - PAD:y + H + PAD, x + W - 1:x + W]
    print('painted in %.1fs' % (time.time() - t0))
    # ---- per-vertex data, AO, weights
    cat = lambda n: n.split('_')[1] if not n.startswith('tool') else n
    defaults = {b: ['%s_head' % b, '%s_hands' % b, '%s_top_tee' % b, '%s_legs_trousers' % b, '%s_boots' % b] for b in 'mf'}

    def solid(name, lod):
        b, parts = pieces[(name, lod)]
        return [(p.positions(), p.faces()) for p in parts]
    out_bin = bytearray()
    index = {}
    for (name, lod), (b, parts) in sorted(pieces.items()):
        Ps, Ns, UVs, CUs, Bs, Ws, Fs = [], [], [], [], [], [], []
        base = 0
        if name.startswith('tool'):
            occ = solid(name, 0)
        else:
            occ = []
            c = cat(name)
            for d in defaults[b]:
                # the head's skin runs on under the clothes into the chest: the default shirt must not
                # bake its shadow into it, or an open neckline shows a dark stain on the chest
                if cat(d) != c and not (c == 'head' and cat(d) == 'top'):
                    occ += solid(d, 0)
            if c in ('hair', 'beard', 'gear'):
                occ += solid('%s_head' % b, 0)
            occ += [(p.positions(), p.faces()) for p in parts]
        tg = []
        for p in parts:
            P, F = p.positions(), p.faces()
            N = geo.smooth_normals(P, F, p.hard)
            tg.append((P, N))
        aos = ao_bake(tg, occ)
        for p, (P, N), ao in zip(parts, tg, aos):
            F = p.faces()
            UV = island_uv(p)
            pg = page_of(p.region)
            x, y, W, H = rects[pg][p.region]
            uv = np.stack([(x + 0.5 + UV[:, 0] * (W - 1)) / ATLAS, (y + 0.5 + UV[:, 1] * (H - 1)) / ATLAS], axis=1)
            bi, bw = SK.weights(b, p, P)
            cu = np.zeros((len(P), 4), dtype=np.uint8)
            cu[:, 0] = p.slot * 32
            cu[:, 1] = np.clip(ao * 255, 0, 255).astype(np.uint8)
            cu[:, 2] = pg * 255
            cu[:, 3] = p.mat * 32
            Ps.append(P); Ns.append(N); UVs.append(uv); CUs.append(cu); Bs.append(bi); Ws.append(bw)
            Fs.append(F[:, ::-1] + base)       # Godot: clockwise = front
            base += len(P)
        P = np.concatenate(Ps).astype(np.float32)
        N = np.concatenate(Ns).astype(np.float32)
        UV = np.concatenate(UVs).astype(np.float32)
        CU = (np.concatenate(CUs).astype(np.float32) / 255.0).astype(np.float32)
        Bi = np.concatenate(Bs).astype(np.int32)
        Bw = np.concatenate(Ws).astype(np.float32)
        F = np.concatenate(Fs).astype(np.int32)
        ent = {'nv': int(len(P)), 'ni': int(F.size), 'off': len(out_bin)}
        for arr in (P, N, UV, CU, Bi, Bw, F):
            out_bin += arr.tobytes()
        index.setdefault(name, {'body': b, 'lod': [None, None], 'tris': [0, 0]})
        index[name]['lod'][lod] = ent
        index[name]['tris'][lod] = int(len(F))
    meta = {'bones': SK.BONES, 'rest': {b: SK.rest(b) for b in 'mf'}, 'pieces': index,
            'layout': 'pos f32x3, nrm f32x3, uv f32x2, custom f32x4 (slot*32/255, ao, page, mat*32/255), bones i32x4, weights f32x4, idx i32'}
    with open(os.path.join(OUT, 'kit.bin'), 'wb') as f:
        f.write(out_bin)
    with open(os.path.join(OUT, 'kit.json'), 'w') as f:
        json.dump(meta, f, separators=(',', ':'))
    for pg, nm in ((0, 'atlas_skin.png'), (1, 'atlas_gear.png')):
        img = (np.clip(pages[pg], 0, 1) * 255 + 0.5).astype(np.uint8)
        Image.fromarray(img, 'RGBA').save(os.path.join(OUT, nm), optimize=True)
    print('wrote kit: %.1f MB, %d pieces, %.1fs' % (len(out_bin) / 1e6, len(index), time.time() - t0))


if __name__ == '__main__':
    main()
