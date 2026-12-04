"""Version-one account-bound paper cosmetics from earned Lost Satchels."""

import re
import secrets

VERSION = 1
VARIANTS = 8
ODDS = (('Common', 550), ('Fine', 250), ('Rare', 130), ('Epic', 55), ('Mythic', 15))
ACTION_ID = re.compile(r'[A-Za-z0-9_-]{1,64}')
# (paper ID, display name, Classic fallback family, expected slot, fallback colours)
_CATALOG = {
    'Common': (
        ('quarry_coif', 'Quarry Coif', 'hood', 'head', ('#a98c65', '#5d4836', '#d8bc87')),
        ('hearth_tunic', 'Hearth Tunic', 'tabard', 'body', ('#97634c', '#643c2e', '#dab685')),
        ('road_woolcloak', 'Road Woolcloak', 'cape', 'back', ('#777257', '#494533', '#b8a579')),
    ),
    'Fine': (
        ('moss_tail_hood', 'Moss-Tail Hood', 'hood', 'head', ('#657653', '#405039', '#a9a46e')),
        ('dyework_jerkin', 'Dyework Jerkin', 'vest', 'body', ('#9b664f', '#584046', '#c5a072')),
        ('wayfarer_mantle', 'Wayfarer Mantle', 'cape', 'back', ('#697f8a', '#40495e', '#c9ac77')),
    ),
    'Rare': (
        ('briar_chaperon', 'Briar Chaperon', 'softcap', 'head', ('#87575a', '#4b2f3b', '#c6a983')),
        ('tidemark_surcoat', 'Tidemark Surcoat', 'tabard', 'body', ('#427a78', '#284b56', '#bec2a3')),
        ('ravenwatch_cloak', 'Ravenwatch Cloak', 'cape', 'back', ('#424354', '#26293c', '#ab9d82')),
    ),
    'Epic': (
        ('ashwarden_warcap', 'Ashwarden Warcap', 'helm', 'head', ('#777b83', '#453d49', '#c38e62')),
        ('emberhold_herald_coat', 'Emberhold Herald Coat', 'tabard', 'body', ('#a64e3b', '#542f39', '#edb878')),
        ('gloamstag_mantle', 'Gloamstag Mantle', 'cape', 'back', ('#655081', '#342f54', '#c7ae82')),
    ),
    'Mythic': (
        ('heartseam_diadem', 'Heartseam Diadem', 'crown', 'head', ('#d7b46a', '#76455d', '#eed9ae')),
        ('oathweaver_surcoat', 'Oathweaver Surcoat', 'tabard', 'body', ('#a67b9d', '#604761', '#efcea1')),
        ('stormglass_cloak', 'Stormglass Cloak', 'cape', 'back', ('#55828f', '#324c6e', '#bcdfd8')),
    ),
}
_LOOKS = {row[0]: (rarity, row) for rarity, rows in _CATALOG.items() for row in rows}


def item_meta(rec):
    """Only emit versioned, allowlisted metadata; bad persisted records use Classic."""
    version, pid, variant, seed = (
        rec.get(key) for key in ('paper_v', 'paper_id', 'paper_variant', 'paper_seed')
    )
    if type(version) is not int or version != VERSION or not isinstance(pid, str):
        return {}
    row = _LOOKS.get(pid)
    if not row or type(variant) is not int or type(seed) is not int:
        return {}
    rarity, (_, _, family, slot, _) = row
    if (not 0 <= variant < VARIANTS or not 0 <= seed < (1 << 30)
            or (rec.get('rarity'), rec.get('family'), rec.get('slot')) != (rarity, family, slot)):
        return {}
    return {'paper_v': version, 'paper_id': pid, 'paper_variant': variant, 'paper_seed': seed}


def wardrobe_info(u):
    return {'version': VERSION, 'enabled': True, 'tailor_scraps': u.get('tailor_scraps', 0),
            'odds': [{'rarity': r, 'weight': weight / 10} for r, weight in ODDS]}


def _roll_rarity(ticket):
    for rarity, weight in ODDS:
        if ticket < weight:
            return rarity
        ticket -= weight
    raise ValueError('rarity draw out of range')


def _candidates(rarity):
    return [(row[0], variant) for row in _CATALOG[rarity] for variant in range(VARIANTS)]


def _recipe(ig, pid, variant, seed):
    rarity, (_, name, family, slot, colors) = _LOOKS[pid]
    rec = ig.roll(seed, family=family, rarity=rarity)
    rec.update(name=name, slot=slot, attrs=[], pattern='solid', finish=0.0,
               colours=dict(zip(('main', 'second', 'trim', 'glow'), (*colors, colors[2]))),
               paper_v=VERSION, paper_id=pid, paper_variant=variant, paper_seed=seed)
    if not item_meta(rec):
        raise ValueError('invalid medieval recipe')
    return rec


def install(server):
    """Bind the new authenticated action without replacing legacy satchel behavior."""
    def open_medieval(u, body):
        action_id = body.get('action_id')
        if not isinstance(action_id, str) or not ACTION_ID.fullmatch(action_id):
            raise server['ApiError']('bad_action', 'A valid action ID is required.')
        with server['DB_LOCK']:
            server['W'](u)
            receipts = u.get('medieval_receipts', {})
            receipt = receipts.get(action_id)
            replayed = receipt is not None
            if not replayed:
                if u['satchels'] < 1:
                    raise server['ApiError']('no_satchel', 'You have no Lost Satchels. They turn up while you mine.')
                rarity = _roll_rarity(secrets.randbelow(1000))
                items = server['DB']['items']
                owned = set()
                for iid in u['wardrobe']:
                    rec = items.get(iid)
                    if rec and rec.get('owner') == u['uid']:
                        meta = item_meta(rec)
                        if meta:
                            owned.add((meta['paper_id'], meta['paper_variant']))
                candidates = _candidates(rarity)
                first = secrets.choice(candidates)
                chosen = first
                if first in owned:
                    candidates.remove(first)
                    chosen = secrets.choice(candidates)
                if chosen in owned:
                    u['tailor_scraps'] = u.get('tailor_scraps', 0) + 1
                    receipt = {'id': None, 'rarity': rarity}
                else:
                    pid, variant = chosen
                    rec = _recipe(server['IG'], pid, variant, secrets.randbits(30))
                    item = server['_new_item'](u, rec, 'medieval_satchel', 'Found in an earned Lost Satchel.', bound=True)
                    receipt = {'id': item['id'], 'rarity': rarity}
                u['satchels'] -= 1
                # Committed in the same save as the award. Never recycle a successful
                # receipt ID: retries are safe across other opens and server restarts.
                u.setdefault('medieval_receipts', {})[action_id] = receipt
                server['save']()
            iid = receipt['id']
            rec = server['DB']['items'].get(iid) if iid else None
            out = server['h_wardrobe'](u, {})
            out.update(found=[server['item_view'](rec)] if rec else [],
                       found_kind='medieval_item' if iid else 'tailor_scraps',
                       scraps_added=0 if iid else 1, rolled_rarity=receipt['rarity'], replayed=replayed)
            return out

    server['POST_AUTH']['/wardrobe/medieval/open'] = open_medieval
