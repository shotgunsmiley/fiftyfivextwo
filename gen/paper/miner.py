"""The paper miner (prototype outfit): felt cap with a brass emblem, short beard, cream linen shirt
with rolled sleeves, chestnut leather vest, belt and pouch, slate trousers, tall boots, pickaxe.

Joint positions follow the game's male rig (KIT_RIG "m" in app/scripts/model_data.gd) so every
piece reaches the next joint whatever pose the game's animation code puts the body in.

  python3 gen/paper/miner.py app/paper            -> atlas_miner.png + miner.json
  python3 gen/paper/miner.py app/paper --preview /tmp/sheet.png
"""
import json
import math
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paperkit import Solid, render_piece, pack  # noqa: E402

PALETTE = [
    "#e0b08a",  # 0 skin
    "#c88d68",  # 1 skin shade (knuckles, ear)
    "#4a2f1f",  # 2 hair / beard
    "#e6d9bb",  # 3 shirt linen
    "#8c4b2b",  # 4 vest chestnut
    "#3a2a1d",  # 5 belt
    "#c9a24a",  # 6 brass
    "#4b4a40",  # 7 trousers
    "#5c3b25",  # 8 boot
    "#2e2119",  # 9 sole
    "#6f6436",  # 10 cap felt
    "#47401f",  # 11 cap band
    "#9c6b3c",  # 12 wood
    "#8b9095",  # 13 iron
    "#24180f",  # 14 eye
    "#fbf4e4",  # 15 catch-light
    "#7a3b30",  # 16 lip line
    "#d99b84",  # 17 blush
    "#73472a",  # 18 boot cuff
    "#6a4026",  # 19 pouch / binding
    "#a85f37",  # 20 vest stitch light
]


def P(arr):
    return np.asarray(arr)


def wrap(p):
    return (p + math.pi) % (2 * math.pi) - math.pi


# ------------------------------------------------------------------ materials
def m_torso(phi, y):
    a = np.abs(phi)
    out = np.full(phi.shape, 3)
    vest = (y < 0.40) & (a > 0.16 + 0.55 * np.clip(y / 0.40, 0, 1) ** 1.5)
    out = np.where(vest, 4, out)
    out = np.where(vest & (y < 0.02), 4, out)
    # vest edge stitch line just inside the opening
    edge = (y < 0.40) & (np.abs(a - (0.16 + 0.55 * np.clip(y / 0.40, 0, 1) ** 1.5) - 0.07) < 0.018)
    out = np.where(edge, 20, out)
    # open collar: skin in a small V, then the neck
    v = (y > 0.33) & (a < 0.33 * np.clip((y - 0.33) / 0.11, 0, 1))
    out = np.where(v, 0, out)
    out = np.where(y > 0.445, 0, out)
    return out


def m_pelvis(phi, y):
    out = np.full(phi.shape, 7)
    belt = (y > 0.045) & (y < 0.11)
    out = np.where(belt, 5, out)
    out = np.where(belt & (np.abs(phi) < 0.13), 6, out)
    pouch = (phi > 0.85) & (phi < 1.45) & (y > -0.07) & (y < 0.06)
    out = np.where(pouch, 19, out)
    return out


def m_trousers(phi, y):
    return np.full(phi.shape, 7)


def m_shin(phi, y):
    out = np.full(phi.shape, 7)
    out = np.where(y < -0.165, 18, out)
    out = np.where(y < -0.195, 8, out)
    return out


def m_foot(phi, y):
    out = np.full(phi.shape, 8)
    return np.where(y < -0.075, 9, out)


def m_uparm(phi, y):
    return np.full(phi.shape, 3)


def m_forearm(phi, y):
    out = np.full(phi.shape, 0)
    return np.where(y > -0.06, 3, out)


def m_fist(phi, y):
    out = np.full(phi.shape, 0)
    front = np.abs(phi) < 1.3
    for ky in (-0.275, -0.298, -0.32):
        out = np.where(front & (np.abs(y - ky) < 0.0035), 1, out)
    return out


def m_head(phi, y):
    a = np.abs(phi)
    out = np.full(phi.shape, 0)
    # short hair at the back and sides (the cap covers the top)
    out = np.where((a > 1.6) & (y > 0.085), 2, out)
    out = np.where((a > 1.25) & (y > 0.185), 2, out)
    # trimmed beard along the jaw, moustache, mouth
    beard = (y < 0.115 - 0.03 * np.clip((a - 0.9) / 0.7, 0, 1)) & (a < 1.6)
    out = np.where(beard, 2, out)
    out = np.where((y > 0.072) & (y < 0.084) & (a < 0.22), 16, out)
    out = np.where((y >= 0.084) & (y < 0.112) & (a < 0.48), 2, out)
    # eyes with a catch-light, heavy brows, a hint of colour on the cheeks
    for s in (-1, 1):
        e = ((phi - s * 0.36) / 0.085) ** 2 + ((y - 0.152) / 0.021) ** 2 < 1
        out = np.where(e, 14, out)
        c = ((phi - s * 0.36 + 0.025) / 0.028) ** 2 + ((y - 0.158) / 0.0065) ** 2 < 1
        out = np.where(c, 15, out)
        b = (y > 0.181 + 0.012 * np.abs(phi - s * 0.36)) & (y < 0.199) & (np.abs(phi - s * 0.38) < 0.2)
        out = np.where(b, 2, out)
        bl = ((phi - s * 0.62) / 0.13) ** 2 + ((y - 0.122) / 0.018) ** 2 < 1
        out = np.where(bl & (out == 0), 17, out)
    return out


def m_nose(phi, y):
    return np.full(phi.shape, 0)


def m_ear(phi, y):
    return np.full(phi.shape, 0)


def m_cap(phi, y):
    out = np.full(phi.shape, 10)
    out = np.where(y < 0.25, 11, out)
    em = (np.abs(phi) / 0.16) ** 2 + ((y - 0.272) / 0.02) ** 2 < 1
    return np.where(em, 6, out)


def m_brim(phi, y):
    return np.full(phi.shape, 11)


def m_handle(phi, y):
    out = np.full(phi.shape, 12)
    return np.where((y < -0.545) & (y > -0.585), 19, out)


def m_pickhead(phi, y):
    return np.full(phi.shape, 13)


# ------------------------------------------------------------------ pieces (pivot at the joint)
def pieces():
    head = [
        Solid([(-0.012, 0, 0.035, 0.03, 0.025), (0.01, 0, 0.035, 0.068, 0.058), (0.05, 0, 0.02, 0.097, 0.086),
               (0.10, 0, 0.005, 0.113, 0.106), (0.15, 0, -0.005, 0.118, 0.114), (0.20, 0, -0.01, 0.118, 0.12),
               (0.25, 0, -0.015, 0.11, 0.115), (0.29, 0, -0.015, 0.09, 0.095), (0.32, 0, -0.015, 0.055, 0.06),
               (0.335, 0, -0.015, 0.015, 0.015)], m_head, "head", inner_ink=False),
        Solid([(0.10, 0, 0.108, 0.016, 0.016), (0.118, 0, 0.115, 0.025, 0.032), (0.143, 0, 0.112, 0.02, 0.026),
               (0.17, 0, 0.104, 0.011, 0.012)], m_nose, "nose"),
        Solid([(0.105, 0.118, -0.015, 0.012, 0.02), (0.135, 0.124, -0.015, 0.02, 0.03), (0.165, 0.122, -0.015, 0.018, 0.028),
               (0.19, 0.116, -0.015, 0.01, 0.014)], m_ear, "ear_r"),
        Solid([(0.105, -0.118, -0.015, 0.012, 0.02), (0.135, -0.124, -0.015, 0.02, 0.03), (0.165, -0.122, -0.015, 0.018, 0.028),
               (0.19, -0.116, -0.015, 0.01, 0.014)], m_ear, "ear_l"),
        Solid([(0.212, 0, -0.012, 0.126, 0.127), (0.26, 0, -0.014, 0.124, 0.126), (0.31, 0, -0.022, 0.108, 0.112),
               (0.35, 0, -0.03, 0.08, 0.086), (0.375, 0, -0.035, 0.035, 0.04)], m_cap, "cap", inner_ink=False),
        Solid([(0.205, 0, 0.05, 0.118, 0.125), (0.222, 0, 0.055, 0.118, 0.128)], m_brim, "brim"),
    ]
    torso = [Solid([(-0.07, 0, 0.0, 0.145, 0.10), (0.0, 0, 0.005, 0.15, 0.105), (0.12, 0, 0.012, 0.165, 0.115),
                    (0.24, 0, 0.016, 0.18, 0.12), (0.33, 0, 0.01, 0.2, 0.113), (0.385, 0, 0.0, 0.222, 0.1),
                    (0.42, 0, -0.005, 0.185, 0.085), (0.44, 0, -0.005, 0.095, 0.07), (0.47, 0, 0.0, 0.063, 0.06),
                    (0.56, 0, 0.01, 0.058, 0.058)], m_torso, "torso", inner_ink=True)]
    pelvis = [Solid([(-0.11, 0, 0.0, 0.11, 0.08), (-0.075, 0, 0.0, 0.148, 0.1), (-0.04, 0, 0.0, 0.157, 0.105),
                     (0.03, 0, 0.004, 0.158, 0.106), (0.08, 0, 0.004, 0.156, 0.104), (0.12, 0, 0.004, 0.153, 0.102)],
                    m_pelvis, "pelvis")]
    thigh = [Solid([(0.045, 0, 0, 0.04, 0.04), (0.0, 0, 0, 0.083, 0.088), (-0.10, 0, 0.004, 0.079, 0.084),
                    (-0.25, 0, 0.002, 0.068, 0.072), (-0.38, 0, 0, 0.058, 0.062), (-0.43, 0, 0, 0.055, 0.058),
                    (-0.465, 0, 0, 0.028, 0.028)], m_trousers, "thigh")]
    shin = [Solid([(0.045, 0, 0, 0.032, 0.032), (0.0, 0, 0, 0.056, 0.058), (-0.10, 0, -0.01, 0.055, 0.06),
                   (-0.165, 0, -0.004, 0.057, 0.06), (-0.17, 0, -0.004, 0.064, 0.067), (-0.195, 0, -0.004, 0.064, 0.067),
                   (-0.2, 0, -0.004, 0.057, 0.06), (-0.30, 0, 0, 0.052, 0.055), (-0.40, 0, 0, 0.047, 0.05),
                   (-0.43, 0, 0, 0.028, 0.03)], m_shin, "shin", inner_ink=True)]
    foot = [Solid([(0.035, 0, 0.0, 0.03, 0.035), (0.0, 0, 0.008, 0.048, 0.058), (-0.045, 0, 0.03, 0.052, 0.105),
                   (-0.075, 0, 0.035, 0.054, 0.115), (-0.095, 0, 0.035, 0.05, 0.11)], m_foot, "foot")]
    uparm = [Solid([(0.03, 0, 0, 0.04, 0.04), (0.0, 0, 0, 0.058, 0.06), (-0.06, 0, 0, 0.056, 0.058),
                    (-0.20, 0, 0, 0.046, 0.05), (-0.30, 0, 0, 0.044, 0.047), (-0.335, 0, 0, 0.028, 0.028)], m_uparm, "uparm")]
    forearm = [
        Solid([(0.04, 0, 0, 0.034, 0.034), (0.0, 0, 0, 0.056, 0.056), (-0.055, 0, 0, 0.056, 0.056), (-0.06, 0, 0, 0.046, 0.046),
               (-0.20, 0, 0.0, 0.039, 0.04), (-0.245, 0, 0, 0.033, 0.034)], m_forearm, "forearm"),
        Solid([(-0.235, 0, 0.004, 0.03, 0.03), (-0.255, 0, 0.006, 0.044, 0.046), (-0.29, 0, 0.008, 0.049, 0.05),
               (-0.325, 0, 0.006, 0.042, 0.044), (-0.345, 0, 0.004, 0.018, 0.02)], m_fist, "fist"),
    ]
    tool = [
        Solid([(0.075, 0, 0, 0.012, 0.012), (0.06, 0, 0, 0.018, 0.018), (-0.6, 0, 0, 0.018, 0.018), (-0.61, 0, 0, 0.012, 0.012)], m_handle, "handle"),
        Solid([(-0.578, 0, 0, 0.02, 0.03), (-0.595, 0, 0.0, 0.026, 0.14), (-0.615, 0, -0.004, 0.028, 0.165),
               (-0.635, 0, -0.008, 0.024, 0.15), (-0.648, 0, -0.01, 0.016, 0.05)], m_pickhead, "pickhead"),
    ]
    return {"head": head, "torso": torso, "pelvis": pelvis, "thigh": thigh, "shin": shin, "foot": foot,
            "uparm": uparm, "forearm": forearm, "tool": tool}


def mirror(solids):
    """the left limb: same shapes, mirrored across the body's centre plane (right <-> left)"""
    out = []
    for s in solids:
        sl = [(y, -cr, cf, rx, rz) for y, cr, cf, rx, rz in zip(s.y, s.cr, s.cf, s.rx, s.rz)]
        mat = s.mat
        out.append(Solid(sl, (lambda m: (lambda phi, y: m(-phi, y)))(mat), s.name, s.inner_ink, s.shade))
    return out


# body-space joint for each piece (right, up): only used for the preview composite
JOINTS = {"pelvis": (0, 0.95), "torso": (0, 1.06), "head": (0, 1.58), "uparm_r": (0.225, 1.45), "uparm_l": (-0.225, 1.45),
          "forearm_r": (0.225, 1.15), "forearm_l": (-0.225, 1.15), "thigh_r": (0.095, 0.89), "thigh_l": (-0.095, 0.89),
          "shin_r": (0.095, 0.48), "shin_l": (-0.095, 0.48), "foot_r": (0.095, 0.08), "foot_l": (-0.095, 0.08),
          "tool": (0.225, 0.84)}

# paint order, back to front, per drawn view (0 front ... 180 back; 45/90/135 show the right side)
SIDE = ["forearm_l", "uparm_l", "foot_l", "shin_l", "thigh_l", "foot_r", "shin_r", "thigh_r",
        "torso", "pelvis", "head", "tool", "forearm_r", "uparm_r"]
ORDER = {
    0: ["foot_l", "foot_r", "shin_l", "shin_r", "torso", "pelvis", "thigh_l", "thigh_r", "head", "tool",
        "forearm_l", "forearm_r", "uparm_l", "uparm_r"],
    45: SIDE,
    90: SIDE,
    135: ["forearm_l", "uparm_l", "foot_l", "shin_l", "thigh_l", "tool", "foot_r", "shin_r", "thigh_r",
          "torso", "pelvis", "head", "forearm_r", "uparm_r"],
    180: ["tool", "foot_l", "foot_r", "shin_l", "shin_r", "torso", "pelvis", "thigh_l", "thigh_r", "head",
          "forearm_l", "forearm_r", "uparm_l", "uparm_r"],
}
VIEWS = [0, 45, 90, 135, 180]
PPM = 320


def build():
    base = pieces()
    sets = {}
    for k in ["head", "torso", "pelvis", "tool"]:
        sets[k] = base[k]
    for k in ["thigh", "shin", "foot", "uparm", "forearm"]:
        sets[k + "_r"] = base[k]
        sets[k + "_l"] = mirror(base[k])
    images, meta = {}, {}
    for v in VIEWS:
        for name, solids in sets.items():
            img, piv = render_piece(solids, v, PALETTE, ppm=PPM, seed=hash((v, name)) % 10000)
            key = "%s@%d" % (name, v)
            images[key] = img
            meta[key] = piv
    return images, meta


def preview(images, meta, path):
    """rest-pose composite of all five views, side by side, on a parchment card"""
    W = 260 * len(VIEWS)
    sheet = Image.new("RGBA", (W, 760), (214, 200, 170, 255))
    for i, v in enumerate(VIEWS):
        a = math.radians(v)
        ox, oy = 130 + i * 260, 700
        for name in ORDER[v]:
            key = "%s@%d" % (name, v)
            im = images[key]
            px, py = meta[key]
            r, u = JOINTS[name]
            sx = -r * math.cos(a)
            x = ox + sx * PPM - px
            y = oy - u * PPM - py
            sheet.alpha_composite(im, (int(round(x)), int(round(y))))
    sheet.save(path)


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "app/paper"
    images, meta = build()
    if "--preview" in sys.argv:
        preview(images, meta, sys.argv[sys.argv.index("--preview") + 1])
    os.makedirs(out, exist_ok=True)
    atlas, rects = pack(images)
    atlas.save(os.path.join(out, "atlas_miner.png"), optimize=True)
    views = {}
    for v in VIEWS:
        pcs = {}
        for name in ORDER[v]:
            key = "%s@%d" % (name, v)
            x, y, w, h = rects[key]
            px, py = meta[key]
            pcs[name] = {"rect": [x, y, w, h], "pivot": [round(px, 2), round(py, 2)]}
        views[str(v)] = {"pieces": pcs, "order": ORDER[v]}
    json.dump({"ppm": PPM, "atlas": [atlas.width, atlas.height], "views": views}, open(os.path.join(out, "miner.json"), "w"))
    print("atlas", atlas.size, len(rects), "pieces")


if __name__ == "__main__":
    main()
