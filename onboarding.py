"""1.7 first visit (master prompt A41/A42).

A new player picks what to do first: MINE, DUEL, EXPLORE, or Old Garrick's TOUR. The pick sets a
guided route to that place. The route stays until the player arrives (or cancels), so closing the
app part-way brings it back next time, on any phone.

    POST /me/onboard {"choice": "mine"|"duel"|"explore"|"tour"}   pick (only the first pick counts
                                                                   toward the tally; later picks just
                                                                   move the route)
    POST /me/onboard {"arrived": "<dest>"}                         clears the route if it matches
    POST /me/onboard {"cancel": true}                              clears the route
    POST /me/onboard {"reset": true}                               asks the first question again
    profile_view(u)['onboard'] = {"choice", "guide", "chosen_at", "arrived_at"}
"""
import time

CHOICES = {'mine': 'mine', 'duel': 'arena', 'explore': 'board', 'tour': ''}


def onboard_of(u):
    o = u.get('onboard')
    if not isinstance(o, dict):
        o = {'choice': '', 'guide': '', 'chosen_at': 0, 'arrived_at': 0}
        u['onboard'] = o
    return o


def install(g):
    DB = g['DB']

    def counts():
        c = DB.get('onboard_counts')
        if not isinstance(c, dict):
            c = {k: 0 for k in CHOICES}
            DB['onboard_counts'] = c
        return c

    def h_onboard(u, b):
        o = onboard_of(u)
        if 'choice' in b:
            ch = str(b.get('choice', ''))
            if ch not in CHOICES:
                return {'ok': False, 'error': 'bad_choice', 'message': 'Pick mine, duel, explore or tour.'}
            if not o['choice']:
                c = counts()
                c[ch] = int(c.get(ch, 0)) + 1
            o['choice'] = ch
            o['guide'] = CHOICES[ch]
            o['chosen_at'] = int(time.time())
            o['arrived_at'] = 0
            if ch != 'tour':
                u['tutorial'] = True          # the choice replaces Garrick's tour (ME > SETTINGS can replay it)
        elif 'arrived' in b:
            if o['guide'] and str(b.get('arrived', '')) == o['guide']:
                o['guide'] = ''
                o['arrived_at'] = int(time.time())
        elif b.get('cancel'):
            o['guide'] = ''
        elif b.get('reset'):
            # ME > SETTINGS > SHOW THE TUTORIAL AGAIN: ask the first question again
            o['choice'] = ''
            o['guide'] = ''
        else:
            return {'ok': False, 'error': 'bad_request', 'message': 'Nothing to do.'}
        g['save']()
        return {'ok': True, 'onboard': dict(o), 'tutorial': u.get('tutorial', False)}

    def h_onboard_counts(u, q):
        return {'ok': True, 'counts': dict(counts())}

    g['POST_AUTH']['/me/onboard'] = h_onboard
    g['GET_AUTH']['/onboard/counts'] = h_onboard_counts
    prev_pv = g['profile_view']

    def profile_view(u, full=True):
        out = prev_pv(u, full)
        if isinstance(out, dict):
            out['onboard'] = dict(onboard_of(u))
        return out
    g['profile_view'] = profile_view
