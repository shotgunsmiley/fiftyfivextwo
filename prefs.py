"""fiftyfiveXtwo 1.5 player preferences the server keeps: the pop-up style each player picked.
GET /prefs/popup -> {counts: {style: players}, mine}; POST /prefs/popup {style}.
The counts show players which styles are popular (and tell us which one people like most).
"""
S = None

POPUP_STYLES = ('classic', 'side', 'full', 'sheet', 'talk', 'cards', 'centre', 'drawer', 'radial', 'inbox', 'ledger')


class _NS:
    def __init__(self, g):
        object.__setattr__(self, '_g', g)

    def __getattr__(self, k):
        return self._g[k]

    def __setattr__(self, k, v):
        self._g[k] = v


def popup_counts():
    n = {k: 0 for k in POPUP_STYLES}
    for x in S.DB['users'].values():
        k = x.get('popup_style')
        if k in n:
            n[k] += 1
    return n


def h_popup(u, q):
    return {'ok': True, 'counts': popup_counts(), 'mine': u.get('popup_style', 'classic'), 'styles': list(POPUP_STYLES)}


def h_popup_set(u, b):
    k = str(b.get('style', ''))
    if k not in POPUP_STYLES:
        raise S.ApiError('bad_style', 'That is not a pop-up style.')
    u['popup_style'] = k
    S.save()
    return {'ok': True, 'mine': k, 'counts': popup_counts()}


def install(g):
    global S
    S = _NS(g)
    S.GET_AUTH['/prefs/popup'] = h_popup
    S.POST_AUTH['/prefs/popup'] = h_popup_set
