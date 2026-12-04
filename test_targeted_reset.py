import copy
import os
import tempfile
import unittest
import uuid

tmp = tempfile.TemporaryDirectory()
os.environ['FIFTYFIVEXTWO_DATA_FILE'] = tmp.name + '/fixture.json'
os.environ['FIFTYFIVEXTWO_BOTS'] = '0'
os.environ.pop('DATABASE_URL', None)
import server as s
import targeted_reset as r

class Tests(unittest.TestCase):
    def setUp(self):
        s.DB.clear()
        s.DB.update(s.blank_db())
        for key in ('items', 'tailor', 'matches', 'series', 'trades'):
            s.DB[key] = {}
        for key in ('market', 'rentals', 'bounties'):
            s.DB[key] = []
        s.DB['bots'] = {'list': []}
        for name in ('accountowner', 'keeper1', 'keeper2', *['bot%02d' % x for x in range(20)]):
            u = s.new_user(name, 'test-password')
            s.DB['users'][u['uid']] = u
            s.DB['names'][name] = u['uid']
            if name.startswith('bot'):
                s.DB['bots']['list'].append({'uid': u['uid']})
            s.move('mint', s.U(u['uid']), 53, 'fixture')
            u['xp'] = 13337
            u['dob'] = '1995-01-01'
            u['terms_version'] = s.TERMS_VERSION
            s.create_session(u['uid'])
        self.owner = s.DB['names']['accountowner']
        self.other = s.DB['names']['keeper1']
        self.bot = s.DB['names']['bot00']

    def test_reset_and_grants(self):
        keeper = {uid: copy.deepcopy(s.DB['users'][uid]) for uid in (self.other, s.DB['names']['keeper2'])}
        untouched_sessions = {t: copy.deepcopy(x) for t,x in s.DB['sessions'].items() if x['uid'] in keeper}
        s.queue = s.DB['queue']
        s.queue.append({'uid': self.bot, 'stake': 10})
        s.move(s.U(self.bot), 'escrow', 10, 'pvp_queue')
        self.assertTrue(r.transform(vars(s), 'accountowner'))
        self.assertFalse(r.transform(vars(s), 'accountowner'))
        self.assertEqual(keeper, {uid: s.DB['users'][uid] for uid in keeper})
        self.assertEqual(untouched_sessions, s.DB['sessions'])
        u = s.DB['users'][self.owner]
        self.assertEqual(u['pw_hash'], s.hash_pw('test-password', u['pw_salt']))
        self.assertEqual(s.level_for(u['xp']), 99)
        self.assertTrue(all(s.town_life.skill_level(x) == 99 for x in s.town_life.L(u)['skills'].values()))
        self.assertEqual(u['appearance'], r.LOOK)
        self.assertIn('hair_color_4', u['cosmetics'])
        self.assertEqual(len(u['stash']), 9)
        self.assertEqual(len(u['wardrobe']), len(s.KIT_ITEMS) + len(s.COMMIT_SKILLS) + len(s.medieval_cosmetics._LOOKS)*s.medieval_cosmetics.VARIANTS + 1)
        for br in s.DB['bots']['list']:
            b = s.DB['users'][br['uid']]
            self.assertEqual((b['balance'], b['xp'], b['gear']['pickaxe']['recipe']), (0,0,'iron_pickaxe'))
        for granted_path in ('/owner/emblems',):
            fn = s.POST_AUTH[granted_path]
            action = {'action_id':str(uuid.uuid4()),'mode':'create','amount':100,'reason':'test grant'}
            with self.assertRaises(s.ApiError):
                fn(s.DB['users'][self.other], action)
            self.assertEqual(fn(u, action)['owner_balance'], 100)
            self.assertEqual(fn(u, action)['owner_balance'], 100)
            with self.assertRaises(s.ApiError):
                fn(u, dict(action, amount=101))
            gift = {'action_id':str(uuid.uuid4()),'mode':'give','amount':40,'username':'keeper1','reason':'test gift'}
            self.assertEqual(fn(u,gift)['owner_balance'],60)
            self.assertEqual(fn(u,gift)['owner_balance'],60)
            self.assertEqual(s.DB['users'][self.other]['balance'],93)
            self.assertEqual(sum(x['balance'] for x in s.DB['users'].values())+sum(s.DB['accounts'].values()),0)

    def test_refuses_wrong_scope_mixed_match_and_cashout(self):
        with self.assertRaisesRegex(RuntimeError, 'scope'):
            r.transform(vars(s), 'not-owner')
        s.DB['settings'] = {'CASHOUT_ENABLED': True}
        with self.assertRaisesRegex(RuntimeError, 'cash-out'):
            r.transform(vars(s), 'accountowner')
        s.DB['settings']={}
        s.DB['matches']['m']={'state':'active','players':[self.bot,self.other]}
        with self.assertRaisesRegex(RuntimeError, 'unresolved matches'):
            r.transform(vars(s), 'accountowner')
        self.assertNotIn('targeted_resets', s.DB)

if __name__ == '__main__':
    unittest.main()
