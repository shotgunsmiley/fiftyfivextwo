"""Paper people kit (paper style phase 3): every person in the game as a paper cut-out.

One atlas holds layered paper pieces that the game picks per person and tints per person:
  bodies   m / f (follows the game's KIT_RIG "m" and "f" joints)
  heads    6 faces for men (plain, freckles, moustache, short beard, scar, grand beard), 3 for women
  hair     crop, long, braid, mohawk, swept, ponytail, bun (bald = none), drawn over the head
  hats     miner's cap, hood, helm
  tops     tee, long tunic, vest, bodice (women)   legs: trousers, skirt
  armour   breastplate, pauldrons, vambraces
  tools    pickaxe, sword, rod
Skin, hair, shirt, trousers, accent and tool metal are painted white-based and come with a mask;
the game multiplies them by each person's colours, so one atlas dresses everyone.

  python3 gen/paper/people.py app/paper                 -> atlas_people.png, people_mask.png, people.json
  python3 gen/paper/people.py app/paper --preview /tmp/sheet.png
"""
import json
import math
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paperkit import Solid, render_piece, pack, pack_masks, HOLE  # noqa: E402

# palette: (paint, recolour slot). Slot paint is white-based: the game multiplies it by the colour.
# slots: 1 skin, 2 hair, 3 shirt, 4 trousers, 5 accent, 6 tool metal
PAL = [
    ("#ffffff", 1),  # 0 skin
    ("#d9c2b8", 1),  # 1 skin shade (knuckles, ears)
    ("#ffffff", 2),  # 2 hair
    ("#ffffff", 3),  # 3 shirt
    ("#e2e2e2", 5),  # 4 accent (vest, bodice)
    ("#3a2a1d", 0),  # 5 belt
    ("#c9a24a", 0),  # 6 brass
    ("#ffffff", 4),  # 7 trousers
    ("#5c3b25", 0),  # 8 boot
    ("#2e2119", 0),  # 9 sole
    ("#6f6436", 0),  # 10 cap felt
    ("#47401f", 0),  # 11 cap band
    ("#9c6b3c", 0),  # 12 wood
    ("#ffffff", 6),  # 13 tool metal
    ("#24180f", 0),  # 14 eye
    ("#fbf4e4", 0),  # 15 catch-light
    ("#7a3b30", 0),  # 16 lip line
    ("#f6d6cc", 1),  # 17 blush
    ("#73472a", 0),  # 18 boot cuff
    ("#6a4026", 0),  # 19 pouch / binding
    ("#ffffff", 5),  # 20 accent stitch (lighter than the accent)
    ("#b9c1c8", 0),  # 21 steel
    ("#6d757c", 0),  # 22 dark steel
    ("#c8c8c8", 3),  # 23 shirt shade (hood, hems)
    ("#b08878", 1),  # 24 freckle
    ("#d49a98", 1),  # 25 scar
    ("#a8a8a8", 2),  # 26 hair shade (beard edge, braid bands)
    ("#3b2618", 0),  # 27 lacing
]
PALETTE = [p[0] for p in PAL]
SLOTS = [p[1] for p in PAL]

SKIN, SKIN_SH, HAIR, SHIRT, ACC, BELT, BRASS, PANTS, BOOT, SOLE, CAP, CAPBAND, WOOD, METAL, EYE, CATCH, LIP, BLUSH, \
    CUFF, POUCH, STITCH, STEEL, DSTEEL, SHIRT_SH, FRECKLE, SCAR, HAIR_SH, LACE = range(28)

# KIT_RIG lengths: torso->head, uparm, forearm, thigh, shin
RIG = {"m": {"neck": 0.52, "uparm": 0.30, "forearm": 0.30, "thigh": 0.41, "shin": 0.40, "shoulder": 0.225},
       "f": {"neck": 0.50, "uparm": 0.28, "forearm": 0.28, "thigh": 0.40, "shin": 0.39, "shoulder": 0.19}}


def full(v):
    return lambda phi, y: np.full(phi.shape, v)


def scaled(slices, sy=1.0, sx=1.0, sz=1.0, dy=0.0):
    return [(y * sy + dy, cr * sx, cf * sz, rx * sx, rz * sz) for y, cr, cf, rx, rz in slices]


# ------------------------------------------------------------------ heads
HEAD = [(-0.012, 0, 0.035, 0.03, 0.025), (0.01, 0, 0.035, 0.068, 0.058), (0.05, 0, 0.02, 0.097, 0.086),
        (0.10, 0, 0.005, 0.113, 0.106), (0.15, 0, -0.005, 0.118, 0.114), (0.20, 0, -0.01, 0.118, 0.12),
        (0.25, 0, -0.015, 0.11, 0.115), (0.29, 0, -0.015, 0.09, 0.095), (0.32, 0, -0.015, 0.055, 0.06),
        (0.335, 0, -0.015, 0.015, 0.015)]
NOSE = [(0.10, 0, 0.108, 0.016, 0.016), (0.118, 0, 0.115, 0.025, 0.032), (0.143, 0, 0.112, 0.02, 0.026),
        (0.17, 0, 0.104, 0.011, 0.012)]
EAR = [(0.105, 0.118, -0.015, 0.012, 0.02), (0.135, 0.124, -0.015, 0.02, 0.03), (0.165, 0.122, -0.015, 0.018, 0.028),
       (0.19, 0.116, -0.015, 0.01, 0.014)]


def m_face(body, face):
    """face: plain, freckles, moustache, beard, scar, grand"""
    fem = body == "f"

    def f(phi, y):
        a = np.abs(phi)
        out = np.full(phi.shape, SKIN)
        if face == "beard":
            beard = (y < 0.115 - 0.03 * np.clip((a - 0.9) / 0.7, 0, 1)) & (a < 1.6)
            out = np.where(beard, HAIR, out)
        if face in ("moustache", "beard"):
            out = np.where((y >= 0.084) & (y < 0.112) & (a < 0.48), HAIR, out)
        out = np.where((y > 0.072) & (y < 0.084) & (a < (0.26 if fem else 0.22)), LIP, out)
        if fem:
            lips = ((phi / 0.2) ** 2 + ((y - 0.078) / 0.013) ** 2 < 1) & (y < 0.078)
            out = np.where(lips, BLUSH, out)
            out = np.where((y > 0.0725) & (y < 0.0815) & (a < 0.24), LIP, out)
        for s in (-1, 1):
            ry = 0.024 if fem else 0.021
            e = ((phi - s * 0.36) / 0.085) ** 2 + ((y - 0.152) / ry) ** 2 < 1
            out = np.where(e, EYE, out)
            c = ((phi - s * 0.36 + 0.025) / 0.028) ** 2 + ((y - 0.158) / 0.0065) ** 2 < 1
            out = np.where(c, CATCH, out)
            if fem:
                lash = (np.abs(y - 0.176) < 0.004) & (np.abs(phi - s * 0.38) < 0.11)
                out = np.where(lash, EYE, out)
                b = (y > 0.19 + 0.01 * np.abs(phi - s * 0.36)) & (y < 0.2) & (np.abs(phi - s * 0.37) < 0.15)
            else:
                b = (y > 0.181 + 0.012 * np.abs(phi - s * 0.36)) & (y < 0.199) & (np.abs(phi - s * 0.38) < 0.2)
            out = np.where(b, HAIR, out)
            bl = ((phi - s * 0.62) / 0.13) ** 2 + ((y - 0.122) / 0.018) ** 2 < 1
            out = np.where(bl & (out == SKIN), BLUSH, out)
            if face == "freckles":
                for fx, fy in ((0.5, 0.135), (0.6, 0.128), (0.55, 0.118), (0.68, 0.122), (0.45, 0.125)):
                    d = ((phi - s * fx) / 0.022) ** 2 + ((y - fy) / 0.005) ** 2 < 1
                    out = np.where(d & (out != EYE), FRECKLE, out)
        if face == "scar":
            sc = (np.abs((phi - 0.55) * 0.12 - (y - 0.15) * 0.9) < 0.006) & (y > 0.11) & (y < 0.2) & (phi > 0.4)
            out = np.where(sc, SCAR, out)
        return out
    return f


def grand_beard():
    def mat(phi, y):
        out = np.full(phi.shape, HAIR)
        return np.where((y > 0.05) & (np.abs(phi) > 1.5), HOLE, out)
    return Solid([(-0.12, 0, 0.06, 0.03, 0.03), (-0.08, 0, 0.065, 0.07, 0.05), (-0.02, 0, 0.06, 0.1, 0.07),
                  (0.04, 0, 0.05, 0.112, 0.085), (0.1, 0, 0.03, 0.118, 0.095), (0.115, 0, 0.02, 0.1, 0.09)],
                 mat, "beard", inner_ink=False)


def head_solids(body, face):
    sx = 0.94 if body == "f" else 1.0
    out = [Solid(scaled(HEAD, sx=sx, sz=0.97 if body == "f" else 1.0), m_face(body, face), "head", inner_ink=False),
           Solid(scaled(NOSE, sx=0.85 if body == "f" else 1.0, sz=0.96 if body == "f" else 1.0), full(SKIN), "nose"),
           Solid(scaled(EAR, sx=sx), full(SKIN_SH), "ear_r"),
           Solid(scaled([(y, -cr, cf, rx, rz) for y, cr, cf, rx, rz in EAR], sx=sx), full(SKIN_SH), "ear_l")]
    if face == "grand":
        out.append(grand_beard())
    return out


# ------------------------------------------------------------------ hair (over the head, under the hat)
def m_crop(front=0.27, side=1.15):
    def f(phi, y):
        a = np.abs(phi)
        out = np.full(phi.shape, HAIR)
        out = np.where((a < side) & (y < front + 0.03 * (a / side) ** 2), HOLE, out)
        out = np.where((a >= side) & (y < 0.15) & (a < 2.1), HOLE, out)    # over the ears: short at the sides
        return out
    return f


SHELL = [(0.13, 0, -0.012, 0.121, 0.124), (0.2, 0, -0.012, 0.126, 0.129), (0.26, 0, -0.016, 0.119, 0.124),
         (0.3, 0, -0.016, 0.098, 0.104), (0.33, 0, -0.016, 0.065, 0.07), (0.352, 0, -0.016, 0.02, 0.02)]


def hair_solids(style, body):
    sx = 0.94 if body == "f" else 1.0
    sh = scaled(SHELL, sx=sx)
    if style == "crop":
        return [Solid(sh, m_crop(), "crop", inner_ink=False)]
    if style == "swept":
        quiff = Solid(scaled([(0.27, 0, 0.06, 0.05, 0.03), (0.31, 0, 0.075, 0.085, 0.05), (0.35, 0, 0.06, 0.08, 0.05),
                              (0.37, 0, 0.03, 0.05, 0.04)], sx=sx), full(HAIR), "quiff", inner_ink=False)
        return [Solid(sh, m_crop(0.29), "swept", inner_ink=False), quiff]
    if style == "mohawk":
        ridge = Solid([(0.22, 0, -0.03, 0.022, 0.12), (0.3, 0, -0.02, 0.026, 0.13), (0.37, 0, -0.015, 0.024, 0.11),
                       (0.405, 0, -0.01, 0.018, 0.075), (0.42, 0, -0.01, 0.01, 0.03)], full(HAIR), "ridge", inner_ink=False)
        return [ridge]
    if style == "long":
        def ml(phi, y):
            a = np.abs(phi)
            out = np.full(phi.shape, HAIR)
            out = np.where((a < 1.05) & (y < 0.28), HOLE, out)
            out = np.where((a < 1.05) & (y < 0.31) & (a < 0.25), HAIR, out)          # a little parting fringe
            out = np.where((a < 1.05) & (y < 0.28), HOLE, out)
            return np.where((np.abs(a - 2.6) < 0.03) & (y < 0.12), HAIR_SH, out)
        return [Solid(scaled([(-0.2, 0, -0.07, 0.11, 0.07), (-0.1, 0, -0.06, 0.135, 0.1), (0.02, 0, -0.04, 0.135, 0.12),
                              (0.13, 0, -0.02, 0.13, 0.128), (0.2, 0, -0.012, 0.13, 0.132)] + SHELL[2:], sx=sx),
                      ml, "long", inner_ink=False)]
    if style == "braid":
        braid = Solid([(-0.3, 0, -0.13, 0.022, 0.022), (-0.26, 0, -0.13, 0.032, 0.03), (-0.15, 0, -0.135, 0.036, 0.034),
                       (-0.03, 0, -0.13, 0.04, 0.038), (0.08, 0, -0.12, 0.045, 0.045), (0.14, 0, -0.1, 0.04, 0.04)],
                      lambda phi, y: np.where(np.abs(((y + 0.3) * 18) % 1.0 - 0.5) < 0.12, HAIR_SH, HAIR), "braid")
        return [Solid(sh, m_crop(), "crop", inner_ink=False), braid]
    if style == "ponytail":
        tail = Solid([(-0.16, 0, -0.17, 0.02, 0.02), (-0.1, 0, -0.17, 0.04, 0.035), (0.0, 0, -0.16, 0.05, 0.045),
                      (0.12, 0, -0.14, 0.04, 0.04), (0.2, 0, -0.12, 0.03, 0.03)], full(HAIR), "tail")
        band = Solid([(0.185, 0, -0.123, 0.034, 0.034), (0.205, 0, -0.12, 0.034, 0.034)], full(LACE), "band")
        return [Solid(sh, m_crop(), "crop", inner_ink=False), tail, band]
    if style == "bun":
        bun = Solid([(0.25, 0, -0.12, 0.03, 0.03), (0.27, 0, -0.125, 0.06, 0.055), (0.31, 0, -0.125, 0.065, 0.06),
                     (0.35, 0, -0.12, 0.05, 0.045), (0.37, 0, -0.115, 0.02, 0.02)], full(HAIR), "bun")
        return [Solid(sh, m_crop(), "crop", inner_ink=False), bun]
    raise ValueError(style)


# ------------------------------------------------------------------ hats
def hat_solids(kind, body):
    sx = 0.94 if body == "f" else 1.0
    if kind == "cap":
        def mc(phi, y):
            out = np.full(phi.shape, CAP)
            out = np.where(y < 0.25, CAPBAND, out)
            em = (np.abs(phi) / 0.16) ** 2 + ((y - 0.272) / 0.02) ** 2 < 1
            return np.where(em, BRASS, out)
        return [Solid(scaled([(0.212, 0, -0.012, 0.126, 0.127), (0.26, 0, -0.014, 0.124, 0.126), (0.31, 0, -0.022, 0.108, 0.112),
                              (0.35, 0, -0.03, 0.08, 0.086), (0.375, 0, -0.035, 0.035, 0.04)], sx=sx), mc, "cap", inner_ink=False),
                Solid(scaled([(0.205, 0, 0.05, 0.118, 0.125), (0.222, 0, 0.055, 0.118, 0.128)], sx=sx), full(CAPBAND), "brim")]
    if kind == "hood":
        def mh(phi, y):
            a = np.abs(phi)
            out = np.full(phi.shape, SHIRT_SH)
            face = (a < 0.95) & (y > -0.01) & (y < 0.28 - 0.06 * (a / 0.95) ** 2)
            out = np.where(face, HOLE, out)
            rim = (a < 1.1) & (y > -0.03) & (y < 0.3 - 0.06 * (a / 1.1) ** 2) & ~face
            return np.where(rim, SHIRT, out)
        return [Solid(scaled([(-0.1, 0, -0.03, 0.17, 0.13), (-0.04, 0, -0.02, 0.15, 0.13), (0.03, 0, -0.01, 0.135, 0.135),
                              (0.12, 0, -0.015, 0.14, 0.142), (0.22, 0, -0.025, 0.142, 0.146), (0.3, 0, -0.04, 0.118, 0.13),
                              (0.36, 0, -0.06, 0.07, 0.09), (0.39, 0, -0.08, 0.02, 0.03)], sx=sx), mh, "hood", inner_ink=False)]
    if kind == "helm":
        def mh(phi, y):
            out = np.full(phi.shape, STEEL)
            out = np.where((y < 0.2) & (np.abs(phi) < 0.9), HOLE, out)
            out = np.where((y < 0.2) & (np.abs(phi) < 0.07), DSTEEL, out)            # nose guard
            out = np.where((y < 0.1) & (np.abs(phi) < 0.9), HOLE, out)
            return np.where(np.abs(y - 0.215) < 0.012, DSTEEL, out)
        return [Solid(scaled([(0.06, 0, -0.012, 0.128, 0.13), (0.15, 0, -0.012, 0.13, 0.132), (0.24, 0, -0.016, 0.13, 0.132),
                              (0.3, 0, -0.018, 0.108, 0.112), (0.35, 0, -0.02, 0.07, 0.075), (0.375, 0, -0.02, 0.02, 0.02)], sx=sx),
                      mh, "helm", inner_ink=False)]
    raise ValueError(kind)


# ------------------------------------------------------------------ torso
TORSO = [(-0.07, 0, 0.0, 0.145, 0.10), (0.0, 0, 0.005, 0.15, 0.105), (0.12, 0, 0.012, 0.165, 0.115),
         (0.24, 0, 0.016, 0.18, 0.12), (0.33, 0, 0.01, 0.2, 0.113), (0.385, 0, 0.0, 0.222, 0.1),
         (0.42, 0, -0.005, 0.185, 0.085), (0.44, 0, -0.005, 0.095, 0.07), (0.47, 0, 0.0, 0.063, 0.06),
         (0.56, 0, 0.01, 0.058, 0.058)]
TORSO_F = [(-0.07, 0, 0.0, 0.135, 0.095), (0.0, 0, 0.005, 0.128, 0.095), (0.1, 0, 0.008, 0.122, 0.098),
           (0.2, 0, 0.022, 0.14, 0.118), (0.27, 0, 0.03, 0.155, 0.125), (0.33, 0, 0.012, 0.165, 0.105),
           (0.375, 0, 0.0, 0.18, 0.09), (0.405, 0, -0.005, 0.15, 0.078), (0.425, 0, -0.005, 0.08, 0.062),
           (0.455, 0, 0.0, 0.052, 0.052), (0.54, 0, 0.01, 0.05, 0.05)]


def m_torso(top, body):
    top_y = 0.44 if body == "m" else 0.42

    def f(phi, y):
        a = np.abs(phi)
        out = np.full(phi.shape, SHIRT)
        if top == "vest":
            vest = (y < 0.40) & (a > 0.16 + 0.55 * np.clip(y / 0.40, 0, 1) ** 1.5)
            out = np.where(vest, ACC, out)
            edge = (y < 0.40) & (np.abs(a - (0.16 + 0.55 * np.clip(y / 0.40, 0, 1) ** 1.5) - 0.07) < 0.018)
            out = np.where(edge, STITCH, out)
            v = (y > 0.33) & (a < 0.33 * np.clip((y - 0.33) / 0.11, 0, 1))
            out = np.where(v, SKIN, out)
        elif top == "tee":
            neck = (y > top_y - 0.035) & (a < 0.6)
            out = np.where(neck, SKIN, out)
            out = np.where((np.abs(y - (top_y - 0.035)) < 0.008) & (a < 0.62), SHIRT_SH, out)
        elif top == "long":
            v = (y > 0.3) & (a < 0.28 * np.clip((y - 0.3) / 0.12, 0, 1))
            out = np.where(v, SKIN, out)
            trim = (y > 0.3) & (np.abs(a - 0.28 * np.clip((y - 0.3) / 0.12, 0, 1) - 0.035) < 0.025)
            out = np.where(trim, ACC, out)
            out = np.where((y > 0.0) & (y < 0.045), BELT, out)
        elif top == "bodice":
            bod = (y < 0.3) & (y > -0.07)
            out = np.where(bod, ACC, out)
            lace = bod & (a < 0.09) & (np.abs(((y + 0.07) * 22) % 1.0 - 0.5) < 0.18)
            out = np.where(lace, LACE, out)
            out = np.where(bod & (a < 0.012), LACE, out)
            neck = (y > top_y - 0.05) & (a < 0.7)
            out = np.where(neck, SKIN, out)
        out = np.where(y > top_y + 0.005, SKIN, out)
        return out
    return f


def torso_solids(top, body):
    return [Solid(TORSO if body == "m" else TORSO_F, m_torso(top, body), "torso", inner_ink=True)]


def armor_solids(body):
    base = TORSO if body == "m" else TORSO_F

    def mb(phi, y):
        out = np.full(phi.shape, STEEL)
        out = np.where((np.abs(phi) < 0.04) & (y > 0.05), DSTEEL, out)
        out = np.where(np.abs(y - 0.06) < 0.012, DSTEEL, out)
        return np.where(y > 0.4, HOLE, out)
    sl = [(y, cr, cf, rx * 1.08 + 0.004, rz * 1.12 + 0.006) for y, cr, cf, rx, rz in base if -0.02 <= y <= 0.43]
    return [Solid(sl, mb, "breastplate", inner_ink=True)]


# ------------------------------------------------------------------ pelvis, skirt
PELVIS = [(-0.11, 0, 0.0, 0.11, 0.08), (-0.075, 0, 0.0, 0.148, 0.1), (-0.04, 0, 0.0, 0.157, 0.105),
          (0.03, 0, 0.004, 0.158, 0.106), (0.08, 0, 0.004, 0.156, 0.104), (0.12, 0, 0.004, 0.153, 0.102)]


def m_pelvis(phi, y):
    out = np.full(phi.shape, PANTS)
    belt = (y > 0.045) & (y < 0.11)
    out = np.where(belt, BELT, out)
    out = np.where(belt & (np.abs(phi) < 0.13), BRASS, out)
    pouch = (phi > 0.85) & (phi < 1.45) & (y > -0.07) & (y < 0.06)
    return np.where(pouch, POUCH, out)


def pelvis_solids(body):
    sl = PELVIS if body == "m" else scaled(PELVIS, sx=1.04, sz=1.0)
    return [Solid(sl, m_pelvis, "pelvis")]


def skirt_solids(kind, body):
    if kind == "skirt":
        def ms(phi, y):
            out = np.full(phi.shape, PANTS)
            out = np.where(y > 0.05, BELT, out)
            return np.where((y < -0.5) & (y > -0.525), SHIRT_SH, out)
        return [Solid([(-0.56, 0, 0.0, 0.25, 0.21), (-0.4, 0, 0.0, 0.225, 0.19), (-0.2, 0, 0.0, 0.19, 0.15),
                       (-0.05, 0, 0.0, 0.165, 0.118), (0.07, 0, 0.004, 0.16, 0.11), (0.11, 0, 0.004, 0.156, 0.106)],
                      ms, "skirt", inner_ink=True, caps=False)]
    if kind == "hem":       # the long tunic below the belt
        def mh(phi, y):
            out = np.full(phi.shape, SHIRT)
            out = np.where((y < -0.24) & (y > -0.27), ACC, out)
            return np.where((np.abs(phi) < 0.025) & (y < -0.05), SHIRT_SH, out)
        sx = 1.04 if body == "f" else 1.0
        return [Solid(scaled([(-0.3, 0, 0.0, 0.2, 0.16), (-0.18, 0, 0.0, 0.18, 0.14), (-0.05, 0, 0.0, 0.165, 0.115),
                              (0.03, 0, 0.004, 0.162, 0.11)], sx=sx), mh, "hem", inner_ink=True, caps=False)]
    raise ValueError(kind)


# ------------------------------------------------------------------ arms and legs (right side; left is mirrored)
def limb_scale(body, k):
    r = RIG[body][k] / RIG["m"][k]
    return r, (0.88 if body == "f" else 1.0)


def uparm_solids(sleeve, body):
    sy, sx = limb_scale(body, "uparm")

    def mu(phi, y):
        out = np.full(phi.shape, SHIRT)
        if sleeve == "short":
            out = np.where(y < -0.13 * sy, SKIN, out)
            out = np.where(np.abs(y + 0.13 * sy) < 0.008, SHIRT_SH, out)
        return out
    return [Solid(scaled([(0.03, 0, 0, 0.04, 0.04), (0.0, 0, 0, 0.058, 0.06), (-0.06, 0, 0, 0.056, 0.058),
                          (-0.20, 0, 0, 0.046, 0.05), (-0.30, 0, 0, 0.044, 0.047), (-0.335, 0, 0, 0.028, 0.028)],
                         sy=sy, sx=sx, sz=sx), mu, "uparm")]


def m_fist(phi, y, sy=1.0):
    out = np.full(phi.shape, SKIN)
    front = np.abs(phi) < 1.3
    for ky in (-0.275, -0.298, -0.32):
        out = np.where(front & (np.abs(y - ky * sy) < 0.0035), SKIN_SH, out)
    return out


def forearm_solids(sleeve, body):
    sy, sx = limb_scale(body, "forearm")

    def mf(phi, y):
        out = np.full(phi.shape, SKIN)
        if sleeve == "rolled":
            out = np.where(y > -0.06 * sy, SHIRT, out)
        elif sleeve == "long":
            out = np.where(y > -0.2 * sy, SHIRT, out)
            out = np.where(np.abs(y + 0.2 * sy) < 0.01, SHIRT_SH, out)
        return out
    return [Solid(scaled([(0.04, 0, 0, 0.034, 0.034), (0.0, 0, 0, 0.056, 0.056), (-0.055, 0, 0, 0.056, 0.056), (-0.06, 0, 0, 0.046, 0.046),
                          (-0.20, 0, 0.0, 0.039, 0.04), (-0.245, 0, 0, 0.033, 0.034)], sy=sy, sx=sx, sz=sx), mf, "forearm"),
            Solid(scaled([(-0.235, 0, 0.004, 0.03, 0.03), (-0.255, 0, 0.006, 0.044, 0.046), (-0.29, 0, 0.008, 0.049, 0.05),
                          (-0.325, 0, 0.006, 0.042, 0.044), (-0.345, 0, 0.004, 0.018, 0.02)], sy=sy, sx=sx, sz=sx),
                  lambda phi, y: m_fist(phi, y, sy), "fist")]


def pad_solids(body):
    sy, sx = limb_scale(body, "uparm")

    def mp(phi, y):
        out = np.full(phi.shape, STEEL)
        return np.where(np.abs(y + 0.02) < 0.008, DSTEEL, out)
    return [Solid(scaled([(-0.09, 0.006, 0, 0.07, 0.07), (-0.04, 0.006, 0, 0.078, 0.078), (0.02, 0.006, 0, 0.074, 0.074),
                          (0.06, 0.0, 0, 0.045, 0.05)], sx=sx, sz=sx), mp, "pauldron", inner_ink=True)]


def guard_solids(body):
    sy, sx = limb_scale(body, "forearm")

    def mg(phi, y):
        out = np.full(phi.shape, STEEL)
        return np.where(np.abs(np.abs(phi) - 1.57) < 0.05, DSTEEL, out)
    return [Solid(scaled([(-0.06, 0, 0, 0.05, 0.05), (-0.12, 0, 0, 0.047, 0.048), (-0.2, 0, 0, 0.043, 0.044),
                          (-0.215, 0, 0, 0.042, 0.043)], sy=sy, sx=sx, sz=sx), mg, "vambrace", inner_ink=True, caps=False)]


def thigh_solids(body):
    sy, sx = limb_scale(body, "thigh")
    return [Solid(scaled([(0.045, 0, 0, 0.04, 0.04), (0.0, 0, 0, 0.083, 0.088), (-0.10, 0, 0.004, 0.079, 0.084),
                          (-0.25, 0, 0.002, 0.068, 0.072), (-0.38, 0, 0, 0.058, 0.062), (-0.43, 0, 0, 0.055, 0.058),
                          (-0.465, 0, 0, 0.028, 0.028)], sy=sy, sx=sx, sz=sx), full(PANTS), "thigh")]


def shin_solids(body):
    sy, sx = limb_scale(body, "shin")

    def ms(phi, y):
        out = np.full(phi.shape, PANTS)
        out = np.where(y < -0.165 * sy, CUFF, out)
        return np.where(y < -0.195 * sy, BOOT, out)
    return [Solid(scaled([(0.045, 0, 0, 0.032, 0.032), (0.0, 0, 0, 0.056, 0.058), (-0.10, 0, -0.01, 0.055, 0.06),
                          (-0.165, 0, -0.004, 0.057, 0.06), (-0.17, 0, -0.004, 0.064, 0.067), (-0.195, 0, -0.004, 0.064, 0.067),
                          (-0.2, 0, -0.004, 0.057, 0.06), (-0.30, 0, 0, 0.052, 0.055), (-0.40, 0, 0, 0.047, 0.05),
                          (-0.43, 0, 0, 0.028, 0.03)], sy=sy, sx=sx, sz=sx), ms, "shin", inner_ink=True)]


def foot_solids(body):
    s = 0.9 if body == "f" else 1.0

    def mf(phi, y):
        out = np.full(phi.shape, BOOT)
        return np.where(y < -0.075, SOLE, out)
    return [Solid(scaled([(0.035, 0, 0.0, 0.03, 0.035), (0.0, 0, 0.008, 0.048, 0.058), (-0.045, 0, 0.03, 0.052, 0.105),
                          (-0.075, 0, 0.035, 0.054, 0.115), (-0.095, 0, 0.035, 0.05, 0.11)], sx=s, sz=s), mf, "foot")]


# ------------------------------------------------------------------ tools
def tool_solids(kind):
    if kind == "pickaxe":
        def mh(phi, y):
            out = np.full(phi.shape, WOOD)
            return np.where((y < -0.545) & (y > -0.585), POUCH, out)
        return [Solid([(0.075, 0, 0, 0.012, 0.012), (0.06, 0, 0, 0.018, 0.018), (-0.6, 0, 0, 0.018, 0.018), (-0.61, 0, 0, 0.012, 0.012)], mh, "handle"),
                Solid([(-0.578, 0, 0, 0.02, 0.03), (-0.595, 0, 0.0, 0.026, 0.14), (-0.615, 0, -0.004, 0.028, 0.165),
                       (-0.635, 0, -0.008, 0.024, 0.15), (-0.648, 0, -0.01, 0.016, 0.05)], full(METAL), "pickhead")]
    if kind == "sword":
        def mb(phi, y):
            out = np.full(phi.shape, STEEL)
            return np.where(np.abs(np.abs(phi) - 1.57) < 0.25, DSTEEL, out)     # the fuller down the blade
        return [Solid([(0.11, 0, 0, 0.022, 0.022), (0.09, 0, 0, 0.026, 0.026), (0.075, 0, 0, 0.018, 0.018), (-0.06, 0, 0, 0.018, 0.018)],
                      lambda phi, y: np.where(np.abs(((y + 0.06) * 40) % 1.0 - 0.5) < 0.2, POUCH, BELT), "grip"),
                Solid([(-0.06, 0, 0, 0.022, 0.03), (-0.072, 0, 0, 0.025, 0.11), (-0.088, 0, 0, 0.022, 0.1), (-0.095, 0, 0, 0.018, 0.03)],
                      full(BRASS), "guard"),
                Solid([(-0.09, 0, 0, 0.009, 0.034), (-0.4, 0, 0, 0.008, 0.03), (-0.66, 0, 0, 0.007, 0.024), (-0.72, 0, 0, 0.003, 0.004)],
                      mb, "blade", caps=False)]
    if kind == "rod":
        # fishing rod: cork grip in the hand, a brass reel under it, a long tapered pole (points up the node)
        def mr(phi, y):
            out = np.full(phi.shape, WOOD)
            out = np.where(y > -0.13, CUFF, out)
            out = np.where((y <= -0.13) & (y > -0.16), BRASS, out)
            for g in (-0.45, -0.75, -1.0):
                out = np.where(np.abs(y - g) < 0.012, LACE, out)
            return out
        return [Solid([(0.15, 0, 0, 0.01, 0.01), (0.14, 0, 0, 0.021, 0.021), (-0.12, 0, 0, 0.02, 0.02), (-0.15, 0, 0, 0.017, 0.017),
                       (-0.6, 0, 0, 0.012, 0.012), (-1.1, 0, 0, 0.007, 0.007), (-1.25, 0, 0, 0.004, 0.004)], mr, "rod"),
                Solid([(0.03, 0, 0.04, 0.012, 0.012), (0.022, 0, 0.045, 0.034, 0.034), (-0.022, 0, 0.045, 0.034, 0.034),
                       (-0.03, 0, 0.04, 0.012, 0.012)], full(METAL), "reel")]
    raise ValueError(kind)


# ------------------------------------------------------------------ the library
FACES = {"m": ["plain", "freckles", "moustache", "beard", "scar", "grand"], "f": ["plain", "freckles", "scar"]}
HAIRS = ["crop", "long", "braid", "mohawk", "swept", "ponytail", "bun"]
HATS = ["cap", "hood", "helm"]
TOPS = {"m": ["tee", "long", "vest"], "f": ["tee", "long", "vest", "bodice"]}
SLEEVES_UP = ["short", "long"]
SLEEVES_LOW = ["bare", "rolled", "long"]


def mirror(solids):
    out = []
    for s in solids:
        sl = [(y, -cr, cf, rx, rz) for y, cr, cf, rx, rz in zip(s.y, s.cr, s.cf, s.rx, s.rz)]
        mat = s.mat
        out.append(Solid(sl, (lambda m: (lambda phi, y: m(-phi, y)))(mat), s.name, s.inner_ink, s.shade, caps=False))
    return out


def shifted(solids, dy):
    return [Solid([(y + dy, cr, cf, rx, rz) for y, cr, cf, rx, rz in zip(s.y, s.cr, s.cf, s.rx, s.rz)], s.mat, s.name, caps=False)
            for s in solids]


def library():
    """{piece key: (layer, bone, solids, occluders)}. A piece key is layer.variant (variant starts with the body)."""
    lib = {}
    for body in ("m", "f"):
        neck = RIG[body]["neck"]
        occ_neck = shifted(torso_solids("tee", body), -neck)       # a long beard stays in front of the chest
        for face in FACES[body]:
            lib["head.%s_%s" % (body, face)] = ("head", "head", head_solids(body, face), occ_neck if face == "grand" else [])
        occ_head = head_solids(body, "plain")[:1] + shifted(torso_solids("tee", body), -neck)
        for h in HAIRS:
            lib["hair.%s_%s" % (body, h)] = ("hair", "head", hair_solids(h, body), occ_head)
        for k in HATS:
            lib["hat.%s_%s" % (body, k)] = ("hat", "head", hat_solids(k, body), occ_head[:1] if k != "hood" else [])
        for t in TOPS[body]:
            lib["torso.%s_%s" % (body, t)] = ("torso", "torso", torso_solids(t, body), [])
        lib["armor.%s_plate" % body] = ("armor", "torso", armor_solids(body), [])
        lib["pelvis.%s" % body] = ("pelvis", "pelvis", pelvis_solids(body), [])
        lib["skirt.%s_skirt" % body] = ("skirt", "pelvis", skirt_solids("skirt", body), [])
        lib["skirt.%s_hem" % body] = ("skirt", "pelvis", skirt_solids("hem", body), [])
        for side in ("r", "l"):
            fl = (lambda s: s) if side == "r" else mirror
            for sv in SLEEVES_UP:
                lib["uparm_%s.%s_%s" % (side, body, sv)] = ("uparm_" + side, "uparm_" + side, fl(uparm_solids(sv, body)), [])
            for sv in SLEEVES_LOW:
                lib["forearm_%s.%s_%s" % (side, body, sv)] = ("forearm_" + side, "forearm_" + side, fl(forearm_solids(sv, body)), [])
            lib["pad_%s.%s" % (side, body)] = ("pad_" + side, "uparm_" + side, fl(pad_solids(body)), [])
            lib["guard_%s.%s" % (side, body)] = ("guard_" + side, "forearm_" + side, fl(guard_solids(body)), [])
            lib["thigh_%s.%s" % (side, body)] = ("thigh_" + side, "thigh_" + side, fl(thigh_solids(body)), [])
            lib["shin_%s.%s" % (side, body)] = ("shin_" + side, "shin_" + side, fl(shin_solids(body)), [])
            lib["foot_%s.%s" % (side, body)] = ("foot_" + side, "foot_" + side, fl(foot_solids(body)), [])
    for k in ("pickaxe", "sword", "rod"):
        lib["tool." + k] = ("tool", "tool", tool_solids(k), [])
    return lib


# paint order, back to front, per drawn view (0 front ... 180 back; 45/90/135 show the right side)
SIDE = ["forearm_l", "guard_l", "uparm_l", "pad_l", "foot_l", "shin_l", "thigh_l", "foot_r", "shin_r", "thigh_r",
        "torso", "armor", "pelvis", "skirt", "head", "hair", "hat", "tool", "forearm_r", "guard_r", "uparm_r", "pad_r"]
ORDER = {
    0: ["foot_l", "foot_r", "shin_l", "shin_r", "torso", "armor", "pelvis", "thigh_l", "thigh_r", "skirt", "head", "hair", "hat",
        "tool", "forearm_l", "guard_l", "forearm_r", "guard_r", "uparm_l", "pad_l", "uparm_r", "pad_r"],
    45: SIDE,
    90: SIDE,
    135: ["forearm_l", "guard_l", "uparm_l", "pad_l", "foot_l", "shin_l", "thigh_l", "tool", "foot_r", "shin_r", "thigh_r",
          "torso", "armor", "pelvis", "skirt", "head", "hair", "hat", "forearm_r", "guard_r", "uparm_r", "pad_r"],
    180: ["tool", "foot_l", "foot_r", "shin_l", "shin_r", "torso", "armor", "pelvis", "thigh_l", "thigh_r", "skirt", "head", "hair",
          "hat", "forearm_l", "guard_l", "forearm_r", "guard_r", "uparm_l", "pad_l", "uparm_r", "pad_r"],
}
VIEWS = [0, 45, 90, 135, 180]
PPM = 256


def build(only=None):
    lib = library()
    images, masks, meta = {}, {}, {}
    for key, (layer, bone, solids, occ) in lib.items():
        if only and not any(o in key for o in only):
            continue
        for v in VIEWS:
            img, piv, msk = render_piece(solids, v, PALETTE, ppm=PPM, seed=hash((v, key)) % 10000, occluders=occ, slots=SLOTS)
            if img.getbbox() is None:
                continue                      # wholly hidden in this view (hair behind the head...)
            k = "%s@%d" % (key, v)
            images[k] = img
            masks[k] = msk
            meta[k] = piv
    return lib, images, masks, meta


JOINTS = {"pelvis": (0, 0.95), "torso": (0, 1.06), "head": (0, 1.58), "hair": (0, 1.58), "hat": (0, 1.58), "uparm_r": (0.225, 1.45), "uparm_l": (-0.225, 1.45),
          "forearm_r": (0.225, 1.15), "forearm_l": (-0.225, 1.15), "thigh_r": (0.095, 0.89), "thigh_l": (-0.095, 0.89),
          "shin_r": (0.095, 0.48), "shin_l": (-0.095, 0.48), "foot_r": (0.095, 0.08), "foot_l": (-0.095, 0.08), "tool": (0.225, 0.84)}


def preview(lib, images, masks, meta, path, looks):
    """rest-pose composites, tinted like the game does it"""
    from PIL import ImageChops
    W = 200 * len(VIEWS)
    sheet = Image.new("RGBA", (W, 520 * len(looks)), (214, 200, 170, 255))
    for li, (pieces, cols) in enumerate(looks):
        for i, v in enumerate(VIEWS):
            a = math.radians(v)
            ox, oy = 100 + i * 200, 500 + li * 520
            for layer in ORDER[v]:
                for pk in pieces:
                    if lib[pk][0] != layer:
                        continue
                    k = "%s@%d" % (pk, v)
                    if k not in images:
                        continue
                    im = images[k].copy()
                    m = np.asarray(masks[k]) // 32
                    arr = np.asarray(im).astype(float)
                    for slot, c in cols.items():
                        sel = m == slot
                        cc = np.array([int(c[j:j + 2], 16) for j in (1, 3, 5)]) / 255.0
                        arr[sel, :3] *= cc
                    im = Image.fromarray(arr.astype(np.uint8), "RGBA")
                    px, py = meta[k]
                    r, u = JOINTS[lib[pk][1]]
                    sx = -r * math.cos(a)
                    sheet.alpha_composite(im, (int(round(ox + sx * PPM - px)), int(round(oy - u * PPM - py))))
    sheet.save(path)


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "app/paper"
    lib, images, masks, meta = build()
    if "--preview" in sys.argv:
        cols = {1: "#e0b08a", 2: "#4a3423", 3: "#e6d9bb", 4: "#4f4a43", 5: "#8c4b2b", 6: "#8b9095"}
        cols2 = {1: "#8a5c3c", 2: "#a8853f", 3: "#2e4470", 4: "#5c6066", 5: "#b8902e", 6: "#2A9D8F"}
        lm = ["head.m_beard", "hair.m_crop", "hat.m_cap", "torso.m_vest", "pelvis.m", "uparm_r.m_long", "uparm_l.m_long",
              "forearm_r.m_rolled", "forearm_l.m_rolled", "thigh_r.m", "thigh_l.m", "shin_r.m", "shin_l.m", "foot_r.m", "foot_l.m", "tool.pickaxe"]
        lf = ["head.f_freckles", "hair.f_long", "torso.f_bodice", "pelvis.f", "skirt.f_skirt", "uparm_r.f_short", "uparm_l.f_short",
              "forearm_r.f_bare", "forearm_l.f_bare", "thigh_r.f", "thigh_l.f", "shin_r.f", "shin_l.f", "foot_r.f", "foot_l.f"]
        lg = ["head.m_grand", "hat.m_helm", "torso.m_long", "armor.m_plate", "pelvis.m", "skirt.m_hem", "uparm_r.m_long", "uparm_l.m_long",
              "pad_r.m", "pad_l.m", "forearm_r.m_long", "forearm_l.m_long", "guard_r.m", "guard_l.m", "thigh_r.m", "thigh_l.m",
              "shin_r.m", "shin_l.m", "foot_r.m", "foot_l.m", "tool.sword"]
        lt = ["head.f_plain", "hat.f_hood", "torso.f_long", "pelvis.f", "skirt.f_hem", "uparm_r.f_long", "uparm_l.f_long",
              "forearm_r.f_long", "forearm_l.f_long", "thigh_r.f", "thigh_l.f", "shin_r.f", "shin_l.f", "foot_r.f", "foot_l.f"]
        preview(lib, images, masks, meta, sys.argv[sys.argv.index("--preview") + 1],
                [(lm, cols), (lf, cols2), (lg, cols), (lt, {**cols2, 3: "#4e5c30"})])
    os.makedirs(out, exist_ok=True)
    atlas, rects = pack(images, width=4096)
    mask = pack_masks(masks, rects, atlas.size)
    atlas.save(os.path.join(out, "atlas_people.png"), optimize=True)
    mask.save(os.path.join(out, "people_mask.png"), optimize=True)
    pieces = {}
    for k, (x, y, w, h) in rects.items():
        px, py = meta[k]
        pieces[k] = [x, y, w, h, round(px, 2), round(py, 2)]
    layers = {key: [lib[key][0], lib[key][1]] for key in lib}
    json.dump({"ppm": PPM, "atlas": [atlas.width, atlas.height], "views": VIEWS, "order": {str(v): ORDER[v] for v in VIEWS},
               "layers": layers, "pieces": pieces}, open(os.path.join(out, "people.json"), "w"))
    print("atlas", atlas.size, len(rects), "pieces")


if __name__ == "__main__":
    main()
