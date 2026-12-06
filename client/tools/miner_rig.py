"""Bake walk-cycle sprite sheets for the miner from Gage's front/side/back turnaround.

The drawing is cut into a paper-doll rig (body, arms, thigh/shin/foot per leg) and posed
by one shared gait, so every view steps in sync and a view swap never changes the step.

Feet are planted: during stance a foot slides backward in the sprite at exactly the rate
the body moves forward, so the game advances the frame by DISTANCE walked (CYCLE_M per
loop), never by time. Front/back views add the depth shift of a foot ahead of or behind
the body as seen from the chase camera (DEPTH_K), so planted feet hold there too.

Output, per view: assets/miner/walk_<view>.png, 8 x 4 frames of FW x FH px.
  frames 0..23   walk cycle, phase = i / 24
  frames 24..27  settle from passing pose (frame 7) to idle   (t = .75 .5 .25 0)
  frames 28..31  settle from passing pose (frame 19) to idle
Ground line sits at GY px from the frame top; the frame is centred on the hips.

Run:  python3 client/tools/miner_rig.py   (needs pillow, numpy, scipy, opencv-python-headless)
"""
import json
import math
import os
import sys

import cv2
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "..", "assets", "miner")

FW, FH, GY = 256, 560, 516
COLS, ROWS = 8, 4
N_WALK = 24
STANCE = 14 / 24.0          # fraction of the cycle a foot is planted
# ---- tuning (bake time). Re-run this script after changing any of these. ----
# Two strides share one phase convention (contact at 0 / .5, passing at frames 7 / 19), so the
# game can switch gait mid-walk without a hitch. Speed changes cadence (distance-driven).
GAITS = {
    #        R: px the planted ankle travels each side of the hip (half the step)
    #        LIFT: px peak swing-foot lift; ACCEPT: px knee give after contact (~1% height)
    "walk": {"R": 72.0, "LIFT": 30.0, "ACCEPT": 5.0, "SWAY": 3.0},
    "slow": {"R": 50.0, "LIFT": 22.0, "ACCEPT": 3.0, "SWAY": 2.0},
}
ACCEPT_AT = 0.07            # phase of deepest knee give after each contact
ARM_LAG = 0.04              # arms trail the legs slightly (own curve, not the leg curve)
SETTLE_DIP = 3.0            # px small weight drop while the feet come together after a stop
HEAD_STEADY = 230.0         # px pelvis-to-head: shoulders counter-roll so the head stays put
R = GAITS["walk"]["R"]
LIFT = GAITS["walk"]["LIFT"]
PX_PER_M = 512.0 / 1.75
CYCLE_PX = 2 * R / STANCE   # body travel per full cycle (two steps)
CYCLE_M = CYCLE_PX / PX_PER_M
ACCEPT = GAITS["walk"]["ACCEPT"]
SWAY = GAITS["walk"]["SWAY"]
DEPTH_K = 2.8 / 4.6           # chase camera height / distance (chase_camera.gd up / back): ground depth -> sprite y
ARM_SIDE = 15.0             # deg arm swing in profile
ARM_FB = 3.0                # deg arm swing in front/back
CREAM = (247, 239, 222)

CFG = {
    "side": {
        "hip": (58, 286), "knee": (61, 384), "ankle": (63, 476),
        "cut_y": 293, "shin_foot_y": 462,
        # far boot's toe peeking above the near toe: removed from the foot piece
        "far_toe": [(0, 446), (52, 446), (52, 476), (30, 482), (0, 490)],
        "arms": [{"poly": [(42, 106), (68, 100), (82, 116), (86, 170), (84, 214), (74, 240),
                           (70, 270), (70, 300), (60, 314), (30, 314), (24, 292), (34, 256),
                           (44, 228), (46, 190), (40, 148)], "pivot": (60, 126)}],
    },
    "front": {
        "center": 121.5, "leg_top": 300, "boot_top": 418,
        "arms": [
            {"poly": [(68, 124), (74, 140), (72, 170), (66, 196), (60, 210), (44, 246), (42, 290), (32, 314), (6, 314), (0, 300), (0, 280), (7, 244), (22, 208), (34, 184), (48, 128)], "pivot": (62, 132), "leg": "R"},
            {"poly": [(175, 124), (169, 140), (171, 170), (177, 196), (183, 210), (199, 246), (201, 290), (211, 314), (237, 314), (243, 300), (243, 280), (236, 244), (221, 208), (209, 184), (195, 128)], "pivot": (181, 132), "leg": "L"},
        ],
    },
    "back": {
        "center": 120.5, "leg_top": 300, "boot_top": 418,
        "arms": [
            {"poly": [(68, 124), (74, 140), (72, 170), (66, 196), (60, 210), (44, 246), (42, 290), (32, 314), (6, 314), (0, 300), (0, 280), (7, 244), (22, 208), (34, 184), (48, 128)], "pivot": (62, 132), "leg": "L"},
            {"poly": [(173, 124), (167, 140), (169, 170), (175, 196), (181, 210), (197, 246), (199, 290), (209, 314), (235, 314), (241, 300), (241, 280), (234, 244), (219, 208), (207, 184), (193, 128)], "pivot": (179, 132), "leg": "R"},
        ],
    },
}


# ---------------------------------------------------------------- gait
def leg_motion(q):
    """Ankle forward offset f (px, + = ahead of hip), lift (px), foot pitch (deg, + = heel up)."""
    q %= 1.0
    if q < STANCE:
        u = q / STANCE
        f = R - 2 * R * u
        lift = 0.0
        pitch = 0.0
        if u < 0.12:                      # heel strike, toe still up
            pitch = -10.0 * (1 - u / 0.12)
        elif u > 0.72:                    # push-off, heel rising
            pitch = 22.0 * ((u - 0.72) / 0.28) ** 1.5
        return f, lift, pitch, True
    u = (q - STANCE) / (1 - STANCE)
    e = 0.5 - 0.5 * math.cos(math.pi * u)
    f = -R + 2 * R * e
    lift = LIFT * math.sin(math.pi * min(1.0, u * 1.08)) if u < 0.926 else LIFT * math.sin(math.pi * u) * 0.6
    lift = max(0.0, lift)
    pitch = 22.0 * (1 - u) ** 2 - 10.0 * u ** 3
    return f, lift, pitch, False


BOB = None


def set_gait(name):
    global R, LIFT, ACCEPT, SWAY, CYCLE_PX, CYCLE_M
    g = GAITS[name]
    R, LIFT, ACCEPT, SWAY = g["R"], g["LIFT"], g["ACCEPT"], g["SWAY"]
    CYCLE_PX = 2 * R / STANCE
    CYCLE_M = CYCLE_PX / PX_PER_M


def build_bob(side_rig):
    """Hip drop per walk frame: just enough for both legs to reach the ground (planted feet),
    smoothed so the body rides level, never bouncing."""
    global BOB
    need = np.zeros(N_WALK)
    for i in range(N_WALK):
        p = i / N_WALK
        fa, la, pa, _ = leg_motion(p)
        fb, lb, pb, _ = leg_motion(p + 0.5)
        need[i] = max(side_rig.need_bob(fa, la, pa), side_rig.need_bob(fb, lb, pb), 2.0)
    # designed curve: knee gives just after each contact (weight acceptance), body rises a
    # little as it passes over the planted foot; then never less than the legs need
    base = need.min()
    design = np.array([base + ACCEPT * (0.5 + 0.5 * math.cos(4 * math.pi * (i / N_WALK - ACCEPT_AT)))
                       for i in range(N_WALK)])
    lo = np.maximum(design, need)
    k = np.array([1, 2, 3, 2, 1], float)
    k /= k.sum()
    sm = np.array([sum(k[j] * lo[(i + j - 2) % N_WALK] for j in range(5)) for i in range(N_WALK)])
    BOB = np.maximum(sm, need)
    print("  bob px per frame:", np.round(BOB, 1).tolist())


def gait_pose(p):
    fa, la, pa, sa = leg_motion(p)
    fb, lb, pb, sb = leg_motion(p + 0.5)
    bob = float(BOB[int(round(p * N_WALK)) % N_WALK])
    return {"L": (fa, la, pa), "R": (fb, lb, pb), "bob": bob,
            # left arm back (+) when the left leg is forward; smooth, trailing the legs
            "swing": math.cos(2 * math.pi * (p - ARM_LAG)),
            # pelvis over the planted foot: +1 = over the left foot (mid-stance at ~.29)
            "sway": math.cos(2 * math.pi * (p - STANCE / 2)),
            "sway_px": SWAY}


def blend(pose, t):
    """Settle toward the rest pose (t = 1 pose, 0 rest) with a small weight drop on the way."""
    return {"L": tuple(v * t for v in pose["L"]), "R": tuple(v * t for v in pose["R"]),
            "bob": pose["bob"] * t + SETTLE_DIP * math.sin(math.pi * t) * (1.0 if t < 1 else 0.0),
            "swing": pose["swing"] * t, "sway": pose["sway"] * t, "sway_px": pose["sway_px"]}


# ---------------------------------------------------------------- image helpers
def load(view):
    """Source drawing with its cream sticker border removed; outline() redraws one border
    around each finished frame, so joints and cut edges never show a border of their own."""
    a = np.array(Image.open(os.path.join(ASSETS, f"{view}.png")).convert("RGBA"))
    op = a[..., 3] > 0
    near_edge = op & ~ndimage.binary_erosion(op, iterations=8)
    c = a[..., :3].astype(int)
    cream = (c[..., 0] >= 212) & (c[..., 1] >= 200) & (c[..., 2] >= 175) & (c.max(-1) - c.min(-1) < 60)
    a[near_edge & cream] = 0
    # drop specks left between the border and the line art
    keep = ndimage.binary_opening(a[..., 3] > 0, iterations=1)
    a[~keep] = 0
    # light anti-alias fringe left from the border: turn it into line-art ink so a piece
    # drawn over another always ends in a clean dark edge, never light dots
    op = a[..., 3] > 0
    rim = op & ~ndimage.binary_erosion(op, iterations=2)
    lum = a[..., :3].astype(int).mean(-1)
    sel = rim & (lum > 110)
    a[sel, :3] = (34, 31, 36)
    a[op, 3] = 255
    return a


def feather(img, y_full, y_zero, oy):
    """Fade a piece's alpha to 0 between source rows y_full and y_zero (canvas offset oy)."""
    a = np.array(img).astype(np.float32)
    yy = np.arange(FH, dtype=np.float32)[:, None] - oy
    t = np.clip((y_zero - yy) / float(y_zero - y_full), 0, 1) if y_zero > y_full else \
        np.clip((yy - y_zero) / float(y_full - y_zero), 0, 1)
    a[..., 3] *= t
    return Image.fromarray(a.astype(np.uint8))


def poly_mask(shape, poly):
    im = Image.new("L", (shape[1], shape[0]), 0)
    ImageDraw.Draw(im).polygon(poly, fill=255)
    return np.array(im) > 0


def layer(src, mask, ox, oy):
    """Masked copy of src placed into an FW x FH transparent canvas at (ox, oy)."""
    out = np.zeros((FH, FW, 4), np.uint8)
    h, w = src.shape[:2]
    piece = src.copy()
    piece[~mask] = 0
    out[oy:oy + h, ox:ox + w] = piece
    return Image.fromarray(out)


def inpaint(src, mask, region=None):
    """Fill the pixels under `mask` row by row, blending the colours just left and right of
    each masked run (taken from `region`, default: opaque and unmasked). Flat cel colours
    (vest, apron, pants) continue cleanly behind a moved arm or hand."""
    out = src.copy()
    if region is None:
        region = (src[..., 3] > 0) & ~mask
    h, w = mask.shape
    for y in range(h):
        xs = np.where(mask[y])[0]
        if len(xs) == 0:
            continue
        good = np.where(region[y])[0]
        if len(good) == 0:
            continue
        for run in np.split(xs, np.where(np.diff(xs) > 1)[0] + 1):
            x0, x1 = run[0], run[-1]
            lft = good[good < x0][-7:]
            rgt = good[good > x1][:7]
            # median of the nearest pixels skips 1-2 px line art at the run's edges
            cl = np.median(src[y, lft, :3], 0) if len(lft) else None
            cr = np.median(src[y, rgt, :3], 0) if len(rgt) else None
            if cl is None or cr is None:      # run touches the silhouette edge: nothing behind it
                out[y, run] = 0
                continue
            t = np.linspace(0, 1, len(run))[:, None]
            out[y, run, :3] = (cl * (1 - t) + cr * t).astype(np.uint8)
            out[y, run, 3] = 255
    return out


def arm_mask(src, poly):
    """Arm pixels: inside the hand-placed polygon AND near skin or glove colours."""
    a = src.astype(int)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    skin = (r > 150) & (r - b > 40) & (g > 90)
    glove = (abs(r - g) < 18) & (abs(g - b) < 18) & (r < 110)
    m = poly_mask(src.shape, poly) & (src[..., 3] > 0)
    core = ndimage.binary_opening((skin | glove) & m, iterations=1)
    lab, n = ndimage.label(core)
    if n:
        sizes = ndimage.sum(core, lab, range(1, n + 1))
        keep = np.zeros(n + 1, bool)
        keep[1:] = sizes > 40
        core = keep[lab]
    near = ndimage.binary_dilation(core, iterations=3)
    return ndimage.binary_fill_holes(near & m)


def put(canvas, piece, pivot, angle, dest):
    """Rotate piece CCW by angle (deg) about pivot, then move pivot to dest; composite."""
    t = piece.rotate(angle, resample=Image.BICUBIC, center=pivot,
                     translate=(dest[0] - pivot[0], dest[1] - pivot[1]))
    canvas.alpha_composite(t)


def rot(v, deg):
    a = math.radians(deg)
    return (v[0] * math.cos(a) + v[1] * math.sin(a), -v[0] * math.sin(a) + v[1] * math.cos(a))


def ccw_angle(v0, v1):
    return -math.degrees(math.atan2(v1[1], v1[0]) - math.atan2(v0[1], v0[0]))


def darken(img, k):
    a = np.array(img).astype(np.float32)
    a[..., :3] *= k
    return Image.fromarray(a.clip(0, 255).astype(np.uint8))


def outline(img):
    """Re-draw the cream sticker border around the final silhouette (covers cut edges)."""
    a = np.array(img)
    m = a[..., 3] > 100
    d = ndimage.binary_dilation(m, structure=ndimage.generate_binary_structure(2, 1), iterations=2)
    d = ndimage.binary_dilation(d, structure=ndimage.generate_binary_structure(2, 2), iterations=2)
    base = np.zeros_like(a)
    base[d] = (*CREAM, 255)
    base[a[..., 3] > 8] = (34, 31, 36, 255)      # under soft piece edges: ink, never cream
    out = Image.fromarray(base)
    out.alpha_composite(img)
    return out


# ---------------------------------------------------------------- side view rig
class SideRig:
    def __init__(self):
        c = CFG["side"]
        src = load("side")
        h, w = src.shape[:2]
        self.ox = int(round(FW / 2 - c["hip"][0]))
        self.oy = GY - h
        o = np.array([self.ox, self.oy])
        self.hip = np.array(c["hip"]) + o
        self.knee = np.array(c["knee"]) + o
        self.ankle = np.array(c["ankle"]) + o
        opaque = src[..., 3] > 0
        ys = np.arange(h)[:, None] * np.ones((1, w), int)
        arm = arm_mask(src, c["arms"][0]["poly"])
        legs_all = opaque & (ys >= c["cut_y"])
        src_legs = inpaint(src, legs_all & arm, legs_all & ~arm)
        legs = legs_all
        far_toe = poly_mask(src.shape, c["far_toe"])
        kn = c["knee"][1]
        thigh_m = legs & (ys < kn + 10)
        shin_m = legs & (ys >= kn - 10) & (ys < c["shin_foot_y"] + 6) & ~far_toe
        foot_m = legs & (ys >= c["shin_foot_y"]) & ~far_toe
        # thigh: extend upward under the apron so a swung thigh never shows a wedge gap
        top = c["cut_y"]
        ext = src_legs.copy()
        for y in range(top - 22, top):
            ext[y] = src_legs[top + 2]
        thigh_m = thigh_m | ((ys >= top - 22) & (ys < top) & (src[top + 2][None, :, 3] > 0))
        self.thigh = layer(ext, thigh_m, self.ox, self.oy)
        self.thigh = feather(self.thigh, kn - 4, kn + 10, self.oy)
        self.shin = feather(layer(src_legs, shin_m, self.ox, self.oy),
                            c["shin_foot_y"] - 2, c["shin_foot_y"] + 6, self.oy)
        self.foot = layer(src_legs, foot_m, self.ox, self.oy)
        body = inpaint(src, arm & (ys < c["cut_y"]), opaque & ~arm & (ys < c["cut_y"]))
        self.body = layer(body, (body[..., 3] > 0) & (ys < c["cut_y"]), self.ox, self.oy)
        self.arm = layer(src, arm, self.ox, self.oy)
        self.shoulder = np.array(c["arms"][0]["pivot"]) + o
        self.L1 = np.linalg.norm(self.knee - self.hip)
        self.L2 = np.linalg.norm(self.ankle - self.knee)
        toe = np.array([o[0] + 6, GY - 4])
        heel = np.array([o[0] + 90, GY - 4])
        self.toe_off = toe - self.ankle
        self.heel_off = heel - self.ankle

    def ankle_target(self, f, lift, pitch):
        """Ankle position for a foot whose flat-foot ankle would sit f px ahead of the hip.
        pitch > 0: heel raised, foot rocks on the toe; pitch < 0: toe raised, rocks on the heel.
        The contact point (toe or heel) stays where the flat foot had it, so it stays planted."""
        base = np.array([self.ankle[0] - f, self.ankle[1]], float)
        if pitch > 0:
            contact = base + self.toe_off
            A = contact - np.array(rot(self.toe_off, pitch))
        elif pitch < 0:
            contact = base + self.heel_off
            A = contact - np.array(rot(self.heel_off, pitch))
        else:
            A = base
        A[1] -= lift
        return A

    def need_bob(self, f, lift, pitch):
        """Smallest hip drop (px) that lets this leg reach its ankle target with a soft knee."""
        A = self.ankle_target(f, lift, pitch)
        Lm = (self.L1 + self.L2) * 0.985
        dx = A[0] - self.hip[0]
        reach = math.sqrt(max(1.0, Lm ** 2 - dx ** 2))
        return (A[1] - reach) - self.hip[1]

    def leg(self, canvas, hip, f, lift, pitch, dark):
        A = self.ankle_target(f, lift, pitch)
        d = A - hip
        dist = np.linalg.norm(d)
        Lm = (self.L1 + self.L2) * 0.999
        if dist > Lm:
            self.clamped = max(getattr(self, "clamped", 0.0), dist - Lm)
            A = hip + d / dist * Lm
            d = A - hip
            dist = Lm
        # two-bone IK, knee bends forward (-x)
        a = (self.L1 ** 2 - self.L2 ** 2 + dist ** 2) / (2 * dist)
        hh = math.sqrt(max(0.0, self.L1 ** 2 - a ** 2))
        mid = hip + d * (a / dist)
        perp = np.array([-d[1], d[0]]) / dist
        k1, k2 = mid + perp * hh, mid - perp * hh
        K = k1 if k1[0] < k2[0] else k2
        th = ccw_angle(self.knee - self.hip, K - hip)
        sh = ccw_angle(self.ankle - self.knee, A - K)
        parts = [(self.foot, self.ankle, pitch, A), (self.shin, self.knee, sh, K), (self.thigh, self.hip, th, hip)]
        for img, piv, ang, dest in parts:
            if dark:
                img = darken(img, 0.6)
            put(canvas, img, tuple(piv), ang, tuple(dest))

    def render(self, pose):
        cv = Image.new("RGBA", (FW, FH), (0, 0, 0, 0))
        bob = pose["bob"]
        hip = self.hip + np.array([0, bob])
        sw = pose["swing"]
        # far side first: right arm, right leg (darkened)
        put(cv, darken(self.arm, 0.6), tuple(self.shoulder), -ARM_SIDE * sw, tuple(self.shoulder + [0, bob]))
        self.leg(cv, hip, *pose["R"], dark=True)
        self.leg(cv, hip, *pose["L"], dark=False)
        put(cv, self.body, (0, 0), 0, (0, bob))
        put(cv, self.arm, tuple(self.shoulder), ARM_SIDE * sw, tuple(self.shoulder + [0, bob]))
        return outline(cv)


# ---------------------------------------------------------------- front / back rig
class FrontBackRig:
    def __init__(self, view):
        c = CFG[view]
        self.view = view
        src = load(view)
        h, w = src.shape[:2]
        self.ox = int(round(FW / 2 - c["center"]))
        self.oy = GY - h
        opaque = src[..., 3] > 0
        ys = np.arange(h)[:, None] * np.ones((1, w), int)
        xs = np.ones((h, 1), int) * np.arange(w)[None, :]
        arms = []
        arm_all = np.zeros_like(opaque)
        for a in c["arms"]:
            m = poly_mask(src.shape, a["poly"]) & opaque
            arm_all |= m
            arms.append((layer(src, m, self.ox, self.oy), np.array(a["pivot"]) + [self.ox, self.oy], a["leg"]))
        legs = opaque & (ys >= c["leg_top"]) & ~arm_all
        legs_ext = opaque & (ys >= c["leg_top"] - 10) & ~arm_all   # hidden under the hem
        screen_left = xs < c["center"]
        # front view: screen-left leg is the character's right; back view: their left
        left_is_L = view == "back"
        self.legs = {
            ("L" if left_is_L else "R"): layer(src, legs_ext & screen_left, self.ox, self.oy),
            ("R" if left_is_L else "L"): layer(src, legs_ext & ~screen_left, self.ox, self.oy),
        }
        body = inpaint(src, arm_all, opaque & ~arm_all)
        self.body = layer(body, (body[..., 3] > 0) & ~legs, self.ox, self.oy)
        self.arms = arms
        self.top = c["leg_top"] + self.oy
        self.boot = c["boot_top"] + self.oy
        self.sign = -1.0 if view == "back" else 1.0     # foot ahead: up on screen in back view

    def leg(self, img, bob, f, lift, pitch, sx=0.0):
        a = np.array(img).astype(np.float32)
        dy = self.sign * DEPTH_K * f - lift
        y0, y1 = self.top + bob, self.boot + dy
        out = np.zeros_like(a)
        yo = np.arange(FH, dtype=np.float32)
        src = np.where(yo < y0, yo - bob, 0.0) + np.where(yo >= y0, 1.0, 0.0) * np.where(yo < y1,
                       self.top + (yo - y0) * (self.boot - self.top) / max(1.0, (y1 - y0)),
                       yo - dy)
        valid = (src >= 0) & (src <= FH - 1)
        s0 = np.floor(src).astype(int).clip(0, FH - 1)
        s1 = (s0 + 1).clip(0, FH - 1)
        fr = (src - s0)[:, None, None]
        rows = a[s0] * (1 - fr) + a[s1] * fr
        out[valid] = rows[valid]
        if abs(sx) > 0.01:
            # pelvis shift fades down the leg to zero at the boot: planted boot never moves
            u = np.clip((yo - y0) / max(1.0, (y1 - y0)), 0, 1)
            shift = sx * (1 - u)
            res = np.zeros_like(out)
            for y in np.where(np.abs(shift) > 0.01)[0]:
                k0 = int(math.floor(shift[y]))
                w = shift[y] - k0
                res[y] = np.roll(out[y], k0, axis=0) * (1 - w) + np.roll(out[y], k0 + 1, axis=0) * w
            keep = np.abs(shift) <= 0.01
            res[keep] = out[keep]
            out = res
        return Image.fromarray(out.clip(0, 255).astype(np.uint8))

    def render(self, pose):
        cv = Image.new("RGBA", (FW, FH), (0, 0, 0, 0))
        bob = pose["bob"]
        # the leg further from the camera is drawn first
        order = sorted(["L", "R"], key=lambda k: -self.sign * pose[k][0])
        # pelvis over the planted foot; character's left is screen-left in back view
        sx = pose.get("sway", 0.0) * pose.get("sway_px", 0.0) * (-1.0 if self.view == "back" else 1.0)
        for k in order:
            cv.alpha_composite(self.leg(self.legs[k], bob, *pose[k], sx=sx))
        # upper body: carried by the pelvis, shoulders counter-roll so the head stays steady
        pel = np.array([FW / 2.0, float(self.top)])
        roll = math.degrees(sx / HEAD_STEADY)
        put(cv, self.body, tuple(pel), roll, (pel[0] + sx, pel[1] + bob))
        for img, piv0, leg in self.arms:
            o = rot(np.array(piv0, float) - pel, roll)
            piv = (pel[0] + sx + o[0], pel[1] + o[1])
            # arm swings opposite its own-side leg; tilt toward the body as it comes forward
            fwd = -(pose["swing"] if leg == "L" else -pose["swing"])
            inward = 1.0 if piv[0] < FW / 2 else -1.0
            ang = -inward * ARM_FB * fwd
            put(cv, img, tuple(piv0), ang + roll, (piv[0], piv[1] + bob + self.sign * -2.0 * fwd))
        return outline(cv)


# ---------------------------------------------------------------- bake
def frames_for(rig):
    out = []
    for i in range(N_WALK):
        out.append(rig.render(gait_pose(i / N_WALK)))
    for pf in (7, 19):
        base = gait_pose(pf / N_WALK)
        for t in (0.75, 0.5, 0.25, 0.0):
            out.append(rig.render(blend(base, t)))
    return out


def contacts():
    """Per walk frame: [L ankle ahead of hip (m), R ahead (m), L planted, R planted]."""
    rows = []
    for i in range(N_WALK):
        p = i / N_WALK
        fa, _, _, sa = leg_motion(p)
        fb, _, _, sb = leg_motion(p + 0.5)
        rows.append([round(fa / PX_PER_M, 4), round(fb / PX_PER_M, 4), int(sa), int(sb)])
    return rows


def clearance(side_rig):
    """Lowest swing-foot sole height (px) through mid-swing, to prove the toes clear."""
    worst = 1e9
    for i in range(200):
        q = STANCE + (1 - STANCE) * (0.15 + 0.7 * i / 199)
        f, lift, pitch, _ = leg_motion(q)
        A = side_rig.ankle_target(f, lift, pitch)
        for off in (side_rig.toe_off, side_rig.heel_off):
            y = A[1] + rot(off, pitch)[1]
            worst = min(worst, (GY - 4) - y)
    return worst


def sheet(frames):
    s = Image.new("RGBA", (FW * COLS, FH * ROWS), (0, 0, 0, 0))
    for i, f in enumerate(frames):
        s.paste(f, ((i % COLS) * FW, (i // COLS) * FH))
    return s


def main():
    views = ["side", "front", "back"]
    meta = {"frame_w": FW, "frame_h": FH, "ground_y": GY, "cols": COLS, "rows": ROWS,
            "walk_frames": N_WALK, "px_per_m": PX_PER_M, "depth_k": DEPTH_K,
            "passing": [7, 19], "settle": [24, 28], "idle": 27, "gaits": {}}
    side = SideRig()
    for g in GAITS:
        set_gait(g)
        print("gait", g)
        build_bob(side)
        print("  swing clearance px (min, mid-swing):", round(clearance(side), 1))
        for v in views:
            rig = side if v == "side" else FrontBackRig(v)
            rig.clamped = 0
            fr = frames_for(rig)
            if rig.clamped:
                print("  %s leg reach clamped by up to %.1f px" % (v, rig.clamped))
            name = f"walk_{v}.png" if g == "walk" else f"walk_{g}_{v}.png"
            sheet(fr).save(os.path.join(ASSETS, name), optimize=True)
            print("  baked", name)
        meta["gaits"][g] = {"cycle_m": round(CYCLE_M, 4), "contacts": contacts(),
                            "sheet": "walk_%s.png" if g == "walk" else "walk_" + g + "_%s.png"}
    meta["cycle_m"] = meta["gaits"]["walk"]["cycle_m"]
    with open(os.path.join(ASSETS, "walk.json"), "w") as fh:
        json.dump(meta, fh, indent=1)


if __name__ == "__main__":
    main()
