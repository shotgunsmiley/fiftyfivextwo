"""End-to-end chat route and delayed delivery, with no real account or model."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory


def run():
    with TemporaryDirectory() as tmp:
        os.environ["FIFTYFIVEXTWO_DATA_FILE"] = str(Path(tmp) / "game.json")
        os.environ["FIFTYFIVEXTWO_WORLDS_OPEN"] = "1,2"
        os.environ["FIFTYFIVEXTWO_BOTS"] = "0"
        os.environ.pop("DATABASE_URL", None)
        import server as S
        import player_bots as B

        def register(name, ip):
            r = S.h_register({"username": name, "password": "TestNotARealPassword!",
                              "dob": "1990-01-01", "terms_accepted": True,
                              "terms_version": S.TERMS_VERSION},ip)
            return S.session_user(r["token"])

        who = register("QAAdventurer", "qa-player")
        local = register("QABrannoc", "qa-bot")
        far = register("QADistant", "qa-far")
        local["city_how"] = far["city_how"] = "bot"
        bot = B.Bot({"uid":local["uid"], "world":1, "city":"ember", "persona":0, "ip":"qa-bot"})
        other = B.Bot({"uid":far["uid"], "world":2, "city":"tide", "persona":1, "ip":"qa-far"})
        B.BOTS.update({bot.uid:bot, other.uid:other})
        B._groq = lambda *_: (_ for _ in ()).throw(AssertionError("Direct chat must not use Groq"))
        S.live_join(who, {"w":1,"a":"town","x":0,"z":0}, "poll")
        S.live_join(local, {"w":1,"a":"town","x":45,"z":45}, "bot")
        S.live_join(far, {"w":2,"a":"town","x":0,"z":0}, "bot")
        t = [S.now()]
        S.now = lambda: t[0]
        balances = [who["balance"],local["balance"],far["balance"]]
        def say(line):
            t[0] += 5
            r = S.POST_AUTH["/chat/send"](who,{"channel":"lobby","text":line})
            assert r["ok"]
            assert not other.pending, "Different world was invited into the conversation"
            if bot.dialogue_pending:
                bot.say("this is queued ambient chatter")
                assert not any(m["text"]=="this is queued ambient chatter" for m in S.DB["messages"])
            pending, bot.pending = bot.pending, []
            assert len(pending) <= 1, "Multiple bot replies to one message"
            for scheduled, fn in pending:
                t[0] = max(t[0]+1,scheduled)
                fn()
            return [m["text"] for m in S.DB["messages"] if m.get("from") == local["username"]]

        assert say("weather is quiet today") == []
        assert say("@QADistant where is the forge?") == []
        assert "ore" in say("anyone here")[-1]
        assert "Old Garrick" in say("how do I get started")[-1]
        assert "iron" in say("how do I mine iron")[-1]
        assert "gold window" in say("how so?")[-1]
        assert "rattle" in say("how are you")[-1]
        assert "town character" in say("@QABrannoc are you human?")[-1]
        assert not B.BRAIN_Q
        assert [who["balance"],local["balance"],far["balance"]] == balances
        view = S.GET_AUTH["/player"](who, {"name":["QABrannoc"]})
        assert view["player"]["town_character"]
        print("PASS: real Tavern send path, named reply, follow-up, no world bleed/model calls/balance changes.")


if __name__ == "__main__":
    run()
