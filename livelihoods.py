"""1.8 phase 5: one trade loop (master prompt B13, B18, B46).

A buyer posts a piece and locks the Emblem reward in escrow. A different player
brings the recipe's ore. A third player signs it: the reward is paid once, to
the signer, and the piece is forged onto the buyer with a maker and an origin
the server wrote. The buyer equips it, and only then does the museum keep the
origin. Cancel, or three days with nobody finishing it, returns the Emblems to
the piles they left and the ore to the miner. Nothing here mints Emblems.

    POST /trade/post {recipe, reward}     POST /trade/fulfill {id}
    POST /trade/sign {id}                 POST /trade/equip {id}
    POST /trade/cancel {id}               GET  /trade/list
    GET  /museum
"""
import wallet

S = None
OPEN_CAP = 3
TTL = 3 * 86400
KEEP = 200


def _jobs():
    return S.DB.setdefault('trades', {})


def _museum():
    return S.DB.setdefault('museum', [])


def _job(jid):
    job = _jobs().get(str(jid or ''))
    if not job:
        raise S.ApiError('no_order', 'That order is gone.')
    return job


def _name(uid):
    u = S.DB['users'].get(uid or '')
    return u['username'] if u else ''


def _touch(u):
    w = wallet.W(u)
    w['ver'] = int(w.get('ver', 0)) + 1


def _expect(u, b):
    if not isinstance(b, dict) or 'expect_ver' not in b or b.get('expect_ver') is None:
        return
    ev = S.to_int(b.get('expect_ver'), -1)
    if ev != int(wallet.W(u).get('ver', 0)):
        raise S.ApiError('stale_wallet', 'Your Emblems changed since this screen loaded. Look again, then try once more.')


def _lock(u, amt, ref):
    # fresh is spent first. wallet.W() then clamps eligible to whatever balance remains,
    # so the shortfall leaves the eligible pile and we only record the split.
    have = wallet.fresh(u)
    take_f = min(max(0, have), amt)
    take_e = amt - take_f
    S.move(S.U(u['uid']), 'escrow', amt, 'trade_post', ref)
    wallet.W(u)
    _touch(u)
    return {'fresh': take_f, 'eligible': take_e}


def _unlock(u, job):
    S.move('escrow', S.U(u['uid']), int(job['reward']), 'trade_refund', job['id'])
    w = wallet.W(u)
    w['eligible'] = int(w['eligible']) + int((job.get('split') or {}).get('eligible', 0))
    _touch(u)


def _pay(smith, job):
    S.move('escrow', S.U(smith['uid']), int(job['reward']), 'trade_paid', job['id'])
    _touch(smith)


def _return_ore(job):
    held = job.get('held') or {}
    miner = S.DB['users'].get(job.get('miner') or '')
    if miner and held:
        for k, n in held.items():
            miner['ore'][k] = int(miner['ore'].get(k, 0)) + int(n)
    job['held'] = {}
    job['miner'] = ''


def _active(buyer):
    return sum(1 for j in _jobs().values() if j['buyer'] == buyer and j['state'] in ('open', 'fulfilled'))


def _view(job, u):
    buyer, miner, smith = job['buyer'], job.get('miner') or '', job.get('smith') or ''
    other = S.DB['users'].get(buyer)
    linked_buyer = bool(other and S.linked(u, other))
    miner_u = S.DB['users'].get(miner)
    linked_miner = bool(miner and miner_u and S.linked(u, miner_u))
    me = u['uid']
    return {
        'id': job['id'], 'recipe': job['recipe'], 'name': job['name'], 'slot': job['slot'],
        'need': dict(job['need']), 'reward': int(job['reward']), 'state': job['state'],
        'buyer': _name(buyer), 'miner': _name(miner), 'maker': _name(smith),
        'origin': job.get('origin') or '', 't': int(job['t']),
        'mine': me == buyer,
        'can_fulfill': job['state'] == 'open' and me != buyer and not linked_buyer,
        'can_sign': job['state'] == 'fulfilled' and me not in (buyer, miner) and not linked_buyer and not linked_miner,
        'can_equip': job['state'] == 'signed' and me == buyer,
        'can_cancel': job['state'] in ('open', 'fulfilled') and me == buyer,
        'can_withdraw': job['state'] == 'fulfilled' and me == miner,
    }


def h_list(u, q):
    rows = [j for j in _jobs().values() if j['state'] in ('open', 'fulfilled', 'signed')]
    rows.sort(key=lambda j: -j['t'])
    return {'ok': True, 'orders': [_view(j, u) for j in rows[:40]],
            'your_ore': {k: int(u['ore'].get(k, 0)) for k in S.ORES},
            'balance': int(u['balance']), 'wallet_ver': int(wallet.W(u).get('ver', 0)),
            'open_cap': OPEN_CAP, 'reward_max': S.MAX_BET}


def h_museum(u, q):
    rows = list(reversed(_museum()))
    return {'ok': True, 'exhibits': rows[:40]}


def h_post(u, b):
    _expect(u, b)
    S.require_seasoned(u, 'post an order')
    rid = str(b.get('recipe') or '')
    recipe = S.RECIPES.get(rid)
    if not recipe:
        raise S.ApiError('bad_recipe', 'Pick a piece the forge knows.')
    reward = S.to_int(b.get('reward'), 0)
    if reward < 1 or reward > S.MAX_BET:
        raise S.ApiError('bad_reward', 'The reward is 1 to %d Emblems.' % S.MAX_BET)
    if _active(u['uid']) >= OPEN_CAP:
        raise S.ApiError('too_many', 'You already have %d orders waiting. Finish or cancel one.' % OPEN_CAP)
    jid = S.next_id('tr')
    split = _lock(u, reward, jid)
    job = {'id': jid, 'buyer': u['uid'], 'miner': '', 'smith': '', 'recipe': rid, 'name': recipe['name'],
           'slot': recipe['slot'], 'tier': recipe['tier'], 'need': dict(recipe['cost_ore']), 'held': {},
           'reward': reward, 'split': split, 'state': 'open', 't': int(S.now()), 'origin': '', 'paid': False}
    _jobs()[jid] = job
    S.save()
    return {'ok': True, 'id': jid, 'order': _view(job, u), 'balance': int(u['balance'])}


def h_fulfill(u, b):
    _expect(u, b)
    S.require_seasoned(u, 'bring ore for an order')
    job = _job(b.get('id'))
    if job['state'] != 'open':
        raise S.ApiError('not_open', 'That order is not waiting for ore.')
    if job['buyer'] == u['uid']:
        raise S.ApiError('own_order', 'Someone else brings the ore for your order.')
    buyer = S.DB['users'].get(job['buyer'])
    if buyer:
        S.block_linked(u, buyer, 'fill an order for')
    for k, n in job['need'].items():
        if int(u['ore'].get(k, 0)) < int(n):
            raise S.ApiError('need_' + k, 'You need %d %s.' % (n, k))
    for k, n in job['need'].items():
        u['ore'][k] = int(u['ore'].get(k, 0)) - int(n)
    job['held'] = dict(job['need'])
    job['miner'] = u['uid']
    job['state'] = 'fulfilled'
    S.save()
    return {'ok': True, 'order': _view(job, u), 'ore': dict(u['ore'])}


def h_sign(u, b):
    _expect(u, b)
    S.require_seasoned(u, 'sign an order')
    job = _job(b.get('id'))
    if job['state'] != 'fulfilled' or job.get('paid'):
        raise S.ApiError('not_ready', 'That order is not ready to sign.')
    if u['uid'] in (job['buyer'], job.get('miner')):
        raise S.ApiError('not_third', 'The signer is a third person, not the buyer or the miner.')
    buyer = S.DB['users'].get(job['buyer'])
    miner = S.DB['users'].get(job.get('miner') or '')
    if not buyer or not miner:
        raise S.ApiError('no_order', 'That order is gone.')
    S.block_linked(u, buyer, 'sign an order for')
    S.block_linked(u, miner, 'sign an order with')
    recipe = S.RECIPES.get(job['recipe'])
    if not recipe:
        raise S.ApiError('bad_recipe', 'That piece is no longer forged.')
    origin = 'Signed by %s for %s. Ore from %s.' % (u['username'], buyer['username'], miner['username'])
    item = {'recipe': job['recipe'], 'name': recipe['name'], 'slot': recipe['slot'], 'tier': recipe['tier'],
            'stars': 0, 'dur': recipe['durability'], 'max_dur': recipe['durability'],
            'maker': u['username'], 'maker_uid': u['uid'], 'miner': miner['username'],
            'buyer': buyer['username'], 'origin': origin, 'trade_id': job['id']}
    _pay(u, job)
    job['paid'] = True
    job['smith'] = u['uid']
    job['origin'] = origin
    job['item'] = item
    job['state'] = 'signed'
    S.bump(u, 'smith')
    S.save()
    return {'ok': True, 'order': _view(job, u), 'balance': int(u['balance']), 'origin': origin}


def h_equip(u, b):
    _expect(u, b)
    job = _job(b.get('id'))
    if job['state'] != 'signed' or job['buyer'] != u['uid']:
        raise S.ApiError('not_signed', 'Only the buyer can equip a signed piece.')
    item = dict(job.get('item') or {})
    if not item:
        raise S.ApiError('not_signed', 'That piece was never signed.')
    slot = item['slot']
    cur = u['gear'].get(slot)
    if cur and cur.get('rental'):
        raise S.ApiError('renting', 'You are renting gear in that slot. Wait for the rental to end first.')
    u.setdefault('stash', {})
    parked = slot + '_returned'
    if cur:
        if parked in u['stash']:
            raise S.ApiError('slot_full', 'Claim the gear waiting in your stash, then equip this.')
        u['stash'][parked] = cur
    u['gear'][slot] = item
    job['state'] = 'equipped'
    ex = {'id': S.next_id('mx'), 'trade': job['id'], 't': int(S.now()), 'item': item['name'], 'recipe': item['recipe'],
          'slot': slot, 'maker': item['maker'], 'miner': item.get('miner', ''), 'buyer': item.get('buyer', ''),
          'origin': item.get('origin', ''), 'reward': int(job['reward'])}
    museum = _museum()
    museum.append(ex)
    if len(museum) > KEEP:
        del museum[:-KEEP]
    S.save()
    return {'ok': True, 'gear': S.gear_view(u), 'exhibit': ex, 'profile': S.profile_view(u)}


def h_cancel(u, b):
    _expect(u, b)
    job = _job(b.get('id'))
    if job['state'] == 'fulfilled' and u['uid'] == job.get('miner') and u['uid'] != job['buyer']:
        _return_ore(job)
        job['state'] = 'open'
        S.save()
        return {'ok': True, 'order': _view(job, u), 'ore': dict(u['ore'])}
    if job['state'] not in ('open', 'fulfilled') or job['buyer'] != u['uid']:
        raise S.ApiError('cannot_cancel', 'That order can no longer be cancelled.')
    buyer = S.DB['users'].get(job['buyer'])
    if not buyer:
        raise S.ApiError('no_order', 'That order is gone.')
    _return_ore(job)
    if not job.get('paid'):
        _unlock(buyer, job)
    job['state'] = 'cancelled'
    S.save()
    return {'ok': True, 'balance': int(buyer['balance']), 'order': _view(job, u)}


def _expire():
    cut = S.now() - TTL
    for job in list(_jobs().values()):
        if job['state'] in ('open', 'fulfilled') and job['t'] < cut and not job.get('paid'):
            buyer = S.DB['users'].get(job['buyer'])
            _return_ore(job)
            if buyer:
                _unlock(buyer, job)
            job['state'] = 'expired'
    done = [j for j in _jobs().values() if j['state'] in ('cancelled', 'expired', 'equipped')]
    if len(done) > KEEP:
        drop = sorted(done, key=lambda j: j['t'])[:len(done) - KEEP]
        for j in drop:
            _jobs().pop(j['id'], None)


def install(g):
    global S
    import sys
    S = sys.modules[g['__name__']]
    wallet.ONCE_ROUTES.extend(['/trade/post', '/trade/fulfill', '/trade/sign', '/trade/equip', '/trade/cancel'])
    P, G = g['POST_AUTH'], g['GET_AUTH']
    P.update({'/trade/post': h_post, '/trade/fulfill': h_fulfill, '/trade/sign': h_sign,
              '/trade/equip': h_equip, '/trade/cancel': h_cancel})
    G.update({'/trade/list': h_list, '/museum': h_museum})
    prev = g['pvp_housekeeping']

    def pvp_housekeeping():
        prev()
        _expire()
    g['pvp_housekeeping'] = pvp_housekeeping
