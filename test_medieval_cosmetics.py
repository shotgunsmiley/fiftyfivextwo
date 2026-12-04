"""Run with python test_medieval_cosmetics.py; exercises real routes on local temp state."""
import concurrent.futures
import importlib
import os
import tempfile
import unittest
from collections import Counter
from unittest.mock import patch

import medieval_cosmetics as M


class MedievalWardrobe(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.directory.cleanup)
        env = {k: v for k, v in os.environ.items()
               if not k.startswith('FIFTYFIVEXTWO_') and k != 'DATABASE_URL'}
        env.update(FIFTYFIVEXTWO_DATA_FILE=os.path.join(cls.directory.name, 'state.json'),
                   FIFTYFIVEXTWO_BACKUP_KEEP='0')
        patcher = patch.dict(os.environ, env, clear=True)
        patcher.start()
        cls.addClassCleanup(patcher.stop)
        cls.S = importlib.import_module('server')

    def register(self, name, ip):
        S = self.S
        S.REQ.ip = ip
        S.h_register({'username': name, 'password': 'secret123', 'dob': '1990-01-01',
                      'terms_accepted': True, 'terms_version': '2026-11-21'}, ip)
        u = S.DB['users'][S.DB['names'][name]]
        u['created'] -= 72 * 3600
        return S.W(u)

    def assert_problem(self, code, fn, *args):
        with self.assertRaises(self.S.ApiError) as ctx:
            fn(*args)
        self.assertEqual(ctx.exception.code, code)

    def test_ticket_odds_catalog_and_reproducible_classic_meshes(self):
        self.assertEqual(Counter(M._roll_rarity(t) for t in range(1000)), dict(M.ODDS))
        self.assertEqual(len(M._LOOKS), 15)
        for rarity, rows in M._CATALOG.items():
            self.assertEqual({row[3] for row in rows}, {'head', 'body', 'back'})
            self.assertEqual(len(M._candidates(rarity)), 24)
            for pid, _, _, _, _ in rows:
                for variant in range(M.VARIANTS):
                    a = M._recipe(self.S.IG, pid, variant, 24253)
                    self.assertEqual(a, M._recipe(self.S.IG, pid, variant, 24253))
                    self.assertEqual(M.item_meta(a)['paper_variant'], variant)
                    self.assertFalse(M.item_meta(dict(a, paper_variant=8)))
                    self.assertFalse(M.item_meta(dict(a, paper_v=True)))
                    self.assertFalse(M.item_meta(dict(a, slot='tool')))
                    self.assertFalse(M.item_meta(dict(a, paper_id='other')))
                for body in ('m', 'f'):
                    self.assertTrue(self.S.IG.encode(a, body))

    def test_duplicate_retry_scraps_preview_trade_and_saved_receipts(self):
        S = self.S
        a = self.register('medieval_a', '10.21.1.17')
        b = self.register('medieval_b', '10.21.2.17')
        open_medieval = S.POST_AUTH['/wardrobe/medieval/open']
        query = S.GET_AUTH['/wardrobe']
        self.assertEqual(query(a, {})['medieval'], M.wardrobe_info(a))
        for bad in (None, 'foo bar', True, 12, 'x' * 65):
            self.assert_problem('bad_action', open_medieval, a, {'action_id': bad})
        self.assert_problem('no_satchel', open_medieval, a, {'action_id': 'abc'})
        a['satchels'] = 4
        economy_before = (a['balance'], b['balance'], dict(S.DB['accounts']), len(S.DB['ledger']))
        p1, p2 = ('quarry_coif', 1), ('hearth_tunic', 2)
        scripted = iter([p1, p1, p2, p1, p2])

        def pick(allow):
            look = next(scripted)
            self.assertIn(look, allow)
            return look

        with patch.object(M.secrets, 'randbelow', return_value=0), patch.object(M.secrets, 'choice', side_effect=pick):
            first = open_medieval(a, {'action_id': 'abc'})
            reroll = open_medieval(a, {'action_id': 'def'})
            fallback = open_medieval(a, {'action_id': 'ghi'})
            replay = open_medieval(a, {'action_id': 'ghi'})
        self.assertEqual(first['found'][0]['paper_id'], p1[0])
        self.assertEqual(reroll['found'][0]['paper_id'], p2[0])
        self.assertEqual(first['rolled_rarity'], reroll['rolled_rarity'])
        self.assertEqual((fallback['found'], fallback['found_kind'], fallback['scraps_added']), ([], 'tailor_scraps', 1))
        self.assertTrue(replay['replayed'])
        self.assertEqual(a['satchels'], 1)
        self.assertEqual(query(a, {})['medieval']['tailor_scraps'], 1)
        self.assertEqual(query(b, {})['medieval']['tailor_scraps'], 0)
        self.assert_problem('no_satchel', open_medieval, b, {'action_id': 'abc'})
        item = first['found'][0]
        self.assertTrue(item['bound'])
        self.assertEqual(item['attrs'], [])
        iid = item['id']
        self.assert_problem('bound', S.POST_AUTH['/market/sell'], a,
                            {'kind': 'cosmetic', 'item': iid, 'qty': 1, 'price': 50})
        self.assertEqual(economy_before, (a['balance'], b['balance'], dict(S.DB['accounts']), len(S.DB['ledger'])))
        wear = S.POST_AUTH['/wardrobe/wear']
        self.assert_problem('not_owned', wear, b, {'id': iid})
        short = wear(a, {'id': iid})['look']['wear'][0]
        self.assertIn(short, S._look(a['uid'])['wear'])
        self.assertIn(short, S.profile_view(a)['appearance']['wear'])
        for body in ('m', 'f'):
            mesh = S.GET_AUTH['/cosmetic/mesh'](b, {'ids': [iid], 'body': [body]})['meshes'][iid]
            self.assertTrue(mesh['parts'])
            for key in ('paper_v', 'paper_id', 'paper_seed', 'paper_variant', 'slot', 'hides_hair'):
                self.assertEqual(mesh[key], short[key], key)
        legacy = S.POST_AUTH['/wardrobe/satchel'](a, {})
        self.assertIn(legacy['found_kind'], ('item', 'piece', 'kit', 'set'))
        self.assertFalse(any('paper_v' in r for r in legacy['found']))
        self.assertEqual(a['satchels'], 0)
        S.flush()
        saved = S.STORE.load()
        auid = a['uid']
        with patch.object(S, 'DB', saved):
            retry = open_medieval(saved['users'][auid], {'action_id': 'abc'})
            self.assertTrue(retry['replayed'])
            self.assertEqual(retry['found'], [item])
            self.assertEqual(retry['satchels'], 0)

    def test_parallel_same_action_consumes_one_satchel(self):
        S = self.S
        a = self.register('medieval_pair', '10.21.3.17')
        a['satchels'] = 2
        open_medieval = S.POST_AUTH['/wardrobe/medieval/open']
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            outcomes = list(pool.map(lambda _: open_medieval(a, {'action_id': 'same_request'}), range(2)))
        self.assertEqual(a['satchels'], 1)
        self.assertEqual(len(a['wardrobe']), 1)
        self.assertEqual(outcomes[0]['found'], outcomes[1]['found'])
        self.assertEqual(sum(out['replayed'] for out in outcomes), 1)


if __name__ == '__main__':
    unittest.main()
