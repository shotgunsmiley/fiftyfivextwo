import unittest
from bot_dialogue import Dialogue, MAX_SESSIONS, MEMORY_SECONDS, VOICES, invites_reply, topic_of

class ConversationTests(unittest.TestCase):
    def setUp(self):
        self.d = Dialogue()

    def ask(self, text, t=10., bot="a", player="p", room=("world",1), persona=0, **kw):
        return self.d.reply(bot, "Brannoc", persona, room, player, text, t, **kw)

    def test_full_chat_with_follow_up(self):
        ask = "hey Brannoc, how do I mine iron?"
        self.assertIn("iron", self.ask(ask))
        self.assertEqual(self.d.previous_speaker(("world",1),"p","how so?",14), "a")
        self.assertIn("gold", self.ask("how so?", 14))
        self.assertIn("iron", self.d.sessions[(("world",1), "p", "a")].last)
        self.assertIn("Forge", self.ask("where can I repair my pickaxe?",18))
        self.assertIn("Anytime", self.ask("thanks",22))
        self.assertIn("Safe walk", self.ask("bye",26))
        self.assertIsNone(self.d.previous_speaker(("world",1),"p","how so?",27))

    def test_speaker_and_activity_vary(self):
        self.assertEqual(len({self.ask("hi", i+10, persona=i, bot=str(i)) for i in range(len(VOICES))}),5)
        self.assertIn("mining trip",self.ask("what are you up to?",20,activity="mine"))
        self.assertIn("weatherproof", self.ask("tell me about yourself",25,persona=2))

    def test_natural_openers_without_punctuation(self):
        for line in ("anyone here", "how do i mine iron", "how do i get started", "how are you", "what are you doing"):
            self.assertTrue(invites_reply(line), line)
        self.assertFalse(invites_reply("i mined iron earlier"))
        self.assertFalse(invites_reply("weather is quiet today"))
        self.assertEqual(topic_of("where are you headed"), "doing")
        self.assertEqual(len({self.ask("how are you", persona=i, bot=str(i)) for i in range(len(VOICES))}), 5)
        self.assertIn("Old Garrick", self.ask("just joined", bot="new"))
 
    def test_bounds_privacy_and_truthful_identity(self):
        self.assertIn("town character",self.ask("Are you a bot?"))
        self.assertEqual(topic_of("bot?"),"identity")
        self.assertIsNone(self.ask("mine?", 10.01))
        self.assertIsNone(self.d.previous_speaker(("dm","private"),"p","why?",15))
        self.assertIsNone(self.d.previous_speaker(("world",2),"p","why?",15))
        self.assertIsNone(self.d.previous_speaker(("world",1),"other","why?",15))
        self.assertIsNone(self.d.previous_speaker(("world",1),"p","why?",10+MEMORY_SECONDS+1))
        for p in range(MAX_SESSIONS+20):
            result=self.ask("hello EXTERNAL_CREDENTIAL dummy-value", 200+p, player=str(p))
            self.assertNotIn("dummy-value",result)
        self.assertLessEqual(len(self.d.sessions),MAX_SESSIONS)
        self.assertLessEqual(len(self.d.routes),MAX_SESSIONS)
        self.assertFalse(invites_reply("i just ate a sandwich"))
        self.assertTrue(invites_reply("where is the forge?"))

if __name__ == "__main__":
    unittest.main()
