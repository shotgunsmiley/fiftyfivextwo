"""Bone weights for the character kit: rule-based by body region, smooth blends across the joints.

Bones (flat skeleton; app/scripts/char_kit.gd drives them from hero.gd's pivots every frame):
"""
import numpy as np
from geo import smooth
import body as BD
import head as HD

BONES = ['pelvis', 'spine', 'chest', 'neck', 'head', 'uparm_l', 'forearm_l', 'uparm_r', 'forearm_r',
         'thigh_l', 'shin_l', 'foot_l', 'thigh_r', 'shin_r', 'foot_r', 'skirt_f', 'skirt_b']
BI = {n: i for i, n in enumerate(BONES)}


def rest(b):
    """Bind-pose origin of every bone (translation only)."""
    j = BD.J[b]
    hx = j['hip_x']
    o = {
        'pelvis': (0, j['pelvis'], 0), 'spine': (0, j['waist'], 0), 'chest': (0, j['waist'], 0),
        'neck': (0, j['neck'], 0), 'head': (0, j['neck'], 0),
        'uparm_l': (-j['sh_x'], j['sh_y'], 0), 'forearm_l': (-j['sh_x'], j['elbow'], 0),
        'uparm_r': (j['sh_x'], j['sh_y'], 0), 'forearm_r': (j['sh_x'], j['elbow'], 0),
        'thigh_l': (-hx, j['hip_y'], 0), 'shin_l': (-hx, j['knee'], 0), 'foot_l': (-hx, j['ankle'], 0),
        'thigh_r': (hx, j['hip_y'], 0), 'shin_r': (hx, j['knee'], 0), 'foot_r': (hx, j['ankle'], 0),
        'skirt_f': (0, j['pelvis'] - 0.06, 0), 'skirt_b': (0, j['pelvis'] - 0.06, 0),
    }
    return [o[n] for n in BONES]


def _torso_chain(b, P, W):
    j = BD.J[b]
    y = P[:, 1]
    x = P[:, 0]
    w_spine = smooth(j['waist'] - 0.07, j['waist'] - 0.01, y)
    w_chest = smooth(j['waist'] + 0.05, j['waist'] + 0.15, y)
    w_neck = smooth(j['neck'] - 0.07, j['neck'] - 0.01, y)
    pel = 1 - w_spine
    spi = w_spine * (1 - w_chest)
    che = w_chest * (1 - w_neck)
    nec = w_neck
    # the shoulder caps follow the arms halfway
    k = j['sh_x'] / 0.225
    arm = smooth(0.145 * k, 0.215 * k, np.abs(x)) * smooth(j['sh_y'] - 0.14, j['sh_y'] - 0.04, y) * 0.55
    che_arm = che * arm
    che = che - che_arm
    W['pelvis'] += pel
    W['spine'] += spi
    W['chest'] += che
    W['neck'] += nec
    W['uparm_r'] += che_arm * (x > 0)
    W['uparm_l'] += che_arm * (x <= 0)


def _head(b, P, W):
    j = BD.J[b]
    chin = HD.HEAD_POS[b][0]
    y = P[:, 1]
    q = y + 0.6 * (-P[:, 2])
    w_head = smooth(chin - 0.005, chin + 0.035, q)
    w_neck = smooth(j['neck'] - 0.08, j['neck'] - 0.02, y) * (1 - w_head)
    W['head'] += w_head
    W['neck'] += w_neck
    W['chest'] += (1 - w_head) * (1 - smooth(j['neck'] - 0.08, j['neck'] - 0.02, y))


def _arm(b, P, W, s):
    j = BD.J[b]
    y = P[:, 1]
    top = smooth(j['sh_y'] - 0.07, j['sh_y'] + 0.02, y) * 0.5
    fore = smooth(j['elbow'] + 0.035, j['elbow'] - 0.035, y)
    W['chest'] += top
    W['uparm_' + s] += (1 - top) * (1 - fore)
    W['forearm_' + s] += (1 - top) * fore


def _leg(b, P, W, s):
    j = BD.J[b]
    y = P[:, 1]
    pel = smooth(j['hip_y'] - 0.04, j['hip_y'] + 0.07, y) * 0.6
    shin = smooth(j['knee'] + 0.045, j['knee'] - 0.045, y)
    foot = smooth(j['ankle'] + 0.07, j['ankle'] + 0.01, y)
    W['pelvis'] += pel
    rest_ = 1 - pel
    W['thigh_' + s] += rest_ * (1 - shin)
    W['shin_' + s] += rest_ * shin * (1 - foot)
    W['foot_' + s] += rest_ * shin * foot


def _seat(b, P, W):
    j = BD.J[b]
    y = P[:, 1]
    x = P[:, 0]
    low = smooth(j['hip_y'] + 0.02, j['hip_y'] - 0.08, y) * smooth(0.0, 0.05, np.abs(x)) * 0.7
    W['pelvis'] += 1 - low
    W['thigh_r'] += low * (x > 0)
    W['thigh_l'] += low * (x <= 0)


def _skirt(b, P, W, tunic=False):
    j = BD.J[b]
    y = P[:, 1]
    x = P[:, 0]
    z = P[:, 2]
    top = j['hip_y'] + 0.03
    low = smooth(top, top - (0.25 if not tunic else 0.15), y)
    side = smooth(0.02, 0.12, np.abs(x))
    if tunic:
        # tunic tails: follow the legs a little, mostly the hips
        th = low * 0.45 * side
        W['thigh_r'] += th * (x > 0)
        W['thigh_l'] += th * (x <= 0)
        W['pelvis'] += 1 - th
        return
    fb = low * (1 - 0.6 * side)
    W['skirt_f'] += fb * (z < 0)
    W['skirt_b'] += fb * (z >= 0)
    th = low * 0.6 * side
    W['thigh_r'] += th * (x > 0)
    W['thigh_l'] += th * (x <= 0)
    W['pelvis'] += 1 - fb - th


def _hair_long(b, P, W):
    j = BD.J[b]
    y = P[:, 1]
    chin = HD.HEAD_POS[b][0]
    head = smooth(chin - 0.02, chin + 0.06, y)
    neck = (1 - head) * smooth(j['neck'] - 0.12, j['neck'] - 0.02, y)
    W['head'] += head
    W['neck'] += neck
    W['chest'] += 1 - head - neck


def weights(b, part, P):
    W = {n: np.zeros(len(P)) for n in BONES}
    r = part.bones
    if r in ('head', 'beard_long'):
        if r == 'head' and part.region.startswith('face_'):
            _head(b, P, W)
        else:
            W['head'] += 1.0
    elif r in ('torso',):
        y = P[:, 1]
        hip = BD.J[b]['hip_y']
        if P[:, 1].min() < hip - 0.03:
            # hems below the hips (shirt tails, jerkins) blend toward the legs
            W2 = {n: np.zeros(len(P)) for n in BONES}
            _torso_chain(b, P, W)
            _skirt(b, P, W2, tunic=True)
            k = smooth(hip + 0.02, hip - 0.06, y)
            for n in BONES:
                W[n] = W[n] * (1 - k) + W2[n] * k
        else:
            _torso_chain(b, P, W)
    elif r == 'tunic':
        y = P[:, 1]
        hip = BD.J[b]['hip_y']
        W2 = {n: np.zeros(len(P)) for n in BONES}
        _torso_chain(b, P, W)
        _skirt(b, P, W2, tunic=True)
        k = smooth(hip + 0.02, hip - 0.06, y)
        for n in BONES:
            W[n] = W[n] * (1 - k) + W2[n] * k
    elif r in ('arm_r', 'arm_l'):
        _arm(b, P, W, r[-1])
    elif r in ('hand_r', 'hand_l'):
        W['forearm_' + r[-1]] += 1.0
    elif r in ('leg_r', 'leg_l', 'boot_r', 'boot_l'):
        _leg(b, P, W, r[-1])
    elif r in ('foot_r', 'foot_l'):
        W['foot_' + r[-1]] += 1.0
    elif r == 'seat':
        _seat(b, P, W)
    elif r == 'skirt':
        _skirt(b, P, W)
    elif r == 'hair_long':
        _hair_long(b, P, W)
    elif r == 'rigid':
        return np.zeros((len(P), 4), dtype=np.int32), np.zeros((len(P), 4))
    else:
        raise ValueError('no weight rule ' + str(r))
    M = np.stack([W[n] for n in BONES], axis=1)
    M = np.clip(M, 0, None)
    idx = np.argsort(-M, axis=1)[:, :4]
    w = np.take_along_axis(M, idx, axis=1)
    w[w < 0.01] = 0.0
    s = w.sum(axis=1, keepdims=True)
    bad = s[:, 0] <= 0
    w[bad, 0] = 1.0
    idx[bad, 0] = BI['chest']
    s = w.sum(axis=1, keepdims=True)
    return idx.astype(np.int32), w / s
