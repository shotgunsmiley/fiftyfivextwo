"""fiftyfiveXtwo 1.5 quests. The first one, "The Rift Below", gates the Void Rift (vein tier 4).

Steps (Foreman Gutch gives it):
  1. Reach level 12 and talk to Gutch to start.
  2. Clear 5 crystal veins after starting.
  3. Bring Gutch 150 crystal ore. The Void Rift opens (it still needs level 15 and a Crystal pickaxe).

Players who were already around before the quest arrived and could already reach the rift (level 15+, or holding void
ore or void gear) are grandfathered in. Nothing here makes or moves Emblems.
"""
S = None

RIFT_START_LEVEL = 12
RIFT_VEINS = 5
RIFT_CRYSTAL = 150
RIFT_TIER = 4


class _NS:
    def __init__(self, g):
        object.__setattr__(self, '_g', g)

    def __getattr__(self, k):
        return self._g[k]

    def __setattr__(self, k, v):
        self._g[k] = v


def Q(u):
    return u.setdefault('story', {})


def _grandfathered(u):
    since = S.DB.get('rift_quest_since')
    if not since or u.get('created', since) >= since:
        return False
    if S.level_for(u.get('xp', 0)) >= 15 or u.get('ore', {}).get('void', 0) > 0:
        return True
    return any(isinstance(g, dict) and g.get('tier') == 'void' for g in (u.get('gear') or {}).values())


def rift(u):
    q = Q(u).get('rift')
    if q is None and _grandfathered(u):
        q = Q(u)['rift'] = {'step': 'done', 'grand': True, 't': int(S.now())}
    return q


def rift_done(u):
    q = rift(u)
    return bool(q) and q.get('step') == 'done'


def rift_view(u):
    q = rift(u) or {}
    lvl = S.level_for(u.get('xp', 0))
    step = q.get('step', 'new')
    lines = {
        'new': 'Gutch has a job for a miner of level %d or more.' % RIFT_START_LEVEL,
        'veins': 'Clear %d crystal veins in the Emblem Crystal Grotto (%d so far).' % (RIFT_VEINS, q.get('veins', 0)),
        'bring': 'Bring Gutch %d crystal ore (you have %d).' % (RIFT_CRYSTAL, u.get('ore', {}).get('crystal', 0)),
        'done': 'Done. The Void Rift is open to you.',
    }
    return {'id': 'rift', 'name': 'The Rift Below', 'step': step, 'text': lines.get(step, ''),
            'veins': q.get('veins', 0), 'veins_need': RIFT_VEINS, 'crystal_need': RIFT_CRYSTAL,
            'can_start': step == 'new' and lvl >= RIFT_START_LEVEL, 'start_level': RIFT_START_LEVEL,
            'can_hand_in': step == 'bring' and u.get('ore', {}).get('crystal', 0) >= RIFT_CRYSTAL,
            'grand': bool(q.get('grand'))}


def h_story(u, q):
    return {'ok': True, 'story': [rift_view(u)]}


def h_rift(u, b):
    """POST /story/rift {action: 'start' | 'hand_in'}"""
    act = str(b.get('action', ''))
    q = rift(u)
    if act == 'start':
        if q:
            raise S.ApiError('started', 'You already have this quest.')
        if S.level_for(u.get('xp', 0)) < RIFT_START_LEVEL:
            raise S.ApiError('too_low', 'Gutch wants miners of level %d or more for this one.' % RIFT_START_LEVEL)
        Q(u)['rift'] = {'step': 'veins', 'veins': 0, 't': int(S.now())}
        S.save()
        return {'ok': True, 'quest': rift_view(u),
                'say': "Something is singing under the crystal. Crack %d crystal veins and bring me %d crystal, and I'll show you the way down." % (RIFT_VEINS, RIFT_CRYSTAL)}
    if act == 'hand_in':
        if not q or q.get('step') != 'bring':
            raise S.ApiError('not_yet', 'Gutch is not ready for that yet.')
        if u['ore'].get('crystal', 0) < RIFT_CRYSTAL:
            raise S.ApiError('not_enough_ore', 'Gutch needs %d crystal.' % RIFT_CRYSTAL)
        u['ore']['crystal'] -= RIFT_CRYSTAL
        q['step'] = 'done'
        q['done_t'] = int(S.now())
        try:
            S.town_life.feed('%s finished "The Rift Below" and can now mine the Void Rift.' % u['username'], 'news')
        except Exception:
            pass
        S.save()
        return {'ok': True, 'quest': rift_view(u), 'say': "That's the stuff. The rift is past the old crystal face. Mind the cold."}
    raise S.ApiError('bad_action', 'Start or hand in.')


def _tier_wrap(fn):
    def w(u, t):
        ok, why = fn(u, t)
        if ok and t.get('id') == RIFT_TIER and not rift_done(u):
            return False, 'Finish the quest "The Rift Below" (Foreman Gutch)'
        return ok, why
    return w


def _strike_wrap(fn):
    def w(u, b):
        out = fn(u, b)
        if isinstance(out, dict) and out.get('cleared') and out.get('ore') == 'crystal':
            q = Q(u).get('rift')
            if q and q.get('step') == 'veins':
                q['veins'] = q.get('veins', 0) + 1
                if q['veins'] >= RIFT_VEINS:
                    q['step'] = 'bring'
                out['quest'] = rift_view(u)
        return out
    return w


def install(g):
    global S
    S = _NS(g)
    S.DB.setdefault('rift_quest_since', S.now())
    S.tier_status = _tier_wrap(S.tier_status)
    S.POST_AUTH['/mine/strike'] = _strike_wrap(S.POST_AUTH['/mine/strike'])
    S.GET_AUTH['/story'] = h_story
    S.POST_AUTH['/story/rift'] = h_rift
