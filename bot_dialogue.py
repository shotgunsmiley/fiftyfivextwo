"""Short, authored chat for the town's simulated adventurers.

No model API, gameplay calls, persistent transcript, or echo of player input.
The caller owns routing, audience checks and delivery.
"""
import re
from collections import OrderedDict
from dataclasses import dataclass

MEMORY_SECONDS = 150
MAX_SESSIONS = 384
MIN_PAUSE = 2.8
MAX_TURNS = 7

# The five gameplay archetypes wear different voices without changing rules.
VOICES = (
    ("Hey. Just brushing ore dust off my sleeves.", "I look after old tools. Good steel deserves a second life.",
     "Try coal first. Let the marker come to you; a rushed swing costs more time than waiting.",
     "Haldor keeps the good whetstones behind the counter. Take your pick to the Forge before it breaks."),
    ("Hey. I was about to take the long way round the square.", "I keep a sketchbook of the town. The lamps look different every night.",
     "I start on coal when I'm rusty. Once the rhythm feels right, I move up a seam.",
     "If my pick is starting to rattle, I head for the Forge. That's my excuse to take a walk."),
    ("Hello. I'm checking what the Exchange has today.", "I tally ore at the Exchange. A weatherproof ledger is worth more than fancy boots.",
     "Coal's useful even when you can mine iron. I check my recipe before I pick a seam.",
     "The Forge lists the cost before you commit. I check my ore pouch first and make one trip."),
    ("Hey. Just taking a breather outside Sand Duel.", "I like close matches. If I lose by a hair, at least I know what to practice.",
     "Steady beats fast in the mine. I reset my rhythm after a miss instead of chasing the next swing.",
     "Your pick helps underground. It won't win your duels for you. Haldor can help with the first problem."),
    ("Hey. I've got time before the lanterns come on.", "I mostly come for the quiet. Give me a bench and a half-decent view.",
     "I do a few swings at the first seam when I only have a minute. No need to race the clock.",
     "Pop into the Forge when you've got enough ore. Haldor's easier to find than the bottom of my tool bag."),
)

DETAILS = {
    "Brannoc": "I still use the handle my aunt cut from ashwood.", "Mira_Vale": "I draw the bridges first so I don't forget how to get home.",
    "Tobbin": "I keep one odd coin between the pages of my ledger.", "Ashka": "I practice with my off hand when nobody is watching.",
    "OldPell": "The quiet bench by the well is my favorite place in town.", "Ysolde": "I keep a spare pick handle wrapped in sailcloth.",
    "Kettle": "Someone at the lake taught me to draw boats from the back.", "Rook77": "I learned sums by sorting stones into little piles.",
    "Fenna": "I mark practice scores with chalk, not ink. There's always tomorrow.", "Durgan": "I time my trips by the bells, not by a clock.",
    "Lark": "I can recognize my own pick by the sound it makes on stone.", "Sable": "The shadow under the Exchange roof is my favorite thing to sketch.",
    "Quill": "I carry two pencils so I can lend one without losing mine.", "Hobnail": "My lucky boots are lucky because I've patched both soles.",
    "Wren_iron": "I like watching the lake when the wind drops.", "Cinderjack": "I polish old tools when the mine gets too crowded.",
    "Marlo": "There's a tiny roofline I draw on the corner of every page.", "Tamsin_x": "I mark every borrowed tool in a separate column.",
    "Grubb": "I lost my first practice match by pressing start instead of strike.", "Pikefist": "The only thing I rush for is a seat out of the rain.",
}

PATTERNS = {
    "identity": r"\b(?:are (?:you|u) (?:an? )?(?:bot|npc|ai|real|human)|bot\s*\?|npc\s*\?|who controls you)\b|^(?:bot|npc|ai)\s*\?$",
    "farewell": r"\b(?:bye|later then|good night|gn|see you)\b",
    "starter": r"\b(?:new here|new to this|just (?:started|joined)|get started|what (?:do|should) i do|first time|where do i start|help me start|how (?:do|does) (?:i|this|it) (?:start|work))\b",
    "presence": r"^(?:hey )?(?:any(?:one|body) (?:here|around|on(?:line)?)|you (?:there|around)|is (?:anyone|anybody) here|anyone playing)\b",
    "feeling": r"\b(?:how are (?:you|u|ya)|how(?: is| s) it going|how(?: is| s) your (?:day|night)|you good|hru)\b",
    "trade": r"\b(?:sell|buy|trade|price|exchange|worth|foreman)\b",
    "gear": r"\b(?:forge|repair|pickaxe|upgrade|gear|broken|haldor)\b",
    "mine": r"\b(?:mine|mining|ore|coal|iron|crystal|void|vein|swing|streak)\b",
    "duel": r"\b(?:duel|practice|quickdraw|sniper|sand)\b",
    "war": r"\b(?:war|saturday|hollow|tunnel|emberhold|tidemark)\b",
    "town": r"\b(?:town|tavern|board|lake|fish|well|bench|quest)\b",
    "doing": r"\b(?:what are you doing|what are you up to|where are you going|where are you headed)\b",
    "about": r"\b(?:who are you|tell me about (?:yourself|you)|what do you do|why are you here)\b",
    "thanks": r"\b(?:thanks|thank you|cheers|thx|appreciate it)\b",
    "greet": r"\b(?:hey+|hi+|hello|yo|sup|morning|evening|good day|whats up|what s up)\b",
}
TOPICS = {key: re.compile(p) for key, p in PATTERNS.items()}
FOLLOW = re.compile(r"^(?:why\b|how(?: come| so)?\b|and\b|then\b|what about\b|really\b|yeah\b|okay\b|ok\b|tell me more\b|is it\b|does it\b)")
QUESTION_START = re.compile(r"^(?:hey )?(?:what|where|why|how|when|which|can|could|should|does|do)\b")
OPENERS = {"greet", "presence", "starter", "feeling", "doing", "about", "identity"}
ORE = re.compile(r"\b(coal|iron|crystal|void)\b")


def words(text):
    return " ".join(re.findall(r"[a-z0-9?]+", str(text).lower()[:240]))


def topic_of(text, previous=""):
    low = words(text)
    for key, pattern in TOPICS.items():
        if pattern.search(low):
            return key
    if previous not in ("", "unknown", "greet", "thanks", "identity", "farewell") and FOLLOW.search(low):
        return previous
    return "unknown"


def invites_reply(text):
    low = words(text)
    topic = topic_of(low)
    return topic in OPENERS or (topic not in {"unknown", "farewell", "thanks"} and ("?" in low or QUESTION_START.search(low)))


@dataclass
class Turn:
    updated: float
    topic: str = ""
    subject: str = ""
    count: int = 0
    visits: int = 0
    last: str = ""


class Dialogue:
    def __init__(self):
        self.sessions = OrderedDict()
        self.routes = OrderedDict()

    @staticmethod
    def _bound(table):
        while len(table) > MAX_SESSIONS:
            table.popitem(last=False)

    def previous_speaker(self, room, player, text, now):
        seen = self.routes.get((room, player))
        if seen and now - seen[0] <= MEMORY_SECONDS:
            low = words(text)
            if FOLLOW.search(low) or topic_of(low) in ("thanks", "farewell", "feeling", "about", "doing"):
                return seen[1]
        return None

    def reply(self, bot, name, persona, room, player, text, now, activity=""):
        key = (room, player, bot)
        turn = self.sessions.get(key)
        if not turn or now - turn.updated > MEMORY_SECONDS:
            turn = Turn(now - MIN_PAUSE)
        if turn.count >= MAX_TURNS or (turn.count and now - turn.updated < MIN_PAUSE):
            return None
        topic = topic_of(text, turn.topic)
        match = ORE.search(words(text))
        subject = match[1] if match else turn.subject if topic == turn.topic else ""
        visits = (turn.visits + 1) if topic == turn.topic else 1
        line = line_for(name, persona, topic, subject, visits, activity)
        if line == turn.last:
            return None
        self.sessions[key] = Turn(now, topic, subject, turn.count + 1, visits, line)
        self.sessions.move_to_end(key)
        route = (room, player)
        if topic == "farewell":
            self.routes.pop(route, None)
        else:
            self.routes[route] = (now, bot)
            self.routes.move_to_end(route)
        self._bound(self.sessions)
        self._bound(self.routes)
        return line[:120]


def line_for(name, persona, topic, ore, visit, activity=""):
    greeting, about, mining, gear = VOICES[persona % len(VOICES)]
    if topic == "identity":
        return "I'm a town character. You'll see me around the mine and the square."
    if topic in ("greet", "presence"):
        if visit > 1:
            return "Still here. Heading underground, or feeling out the town?"
        if topic == "presence":
            return (
                "I'm around. First time down here, or hunting a particular ore?",
                "I'm here. Taking the long way past the lamps. Looking for somewhere in town?",
                "Over by the Exchange. Need help finding a buyer or just saying hello?",
                "Around the square. Going for a practice round or just getting your bearings?",
                "Yep. Quiet night by the well. What brought you into town?",
            )[persona % 5]
        return greeting
    if topic == "feeling":
        return (
            "Good, now that my pick doesn't rattle. Find anything worth keeping today?",
            "Can't complain. The lamps are just coming on. Have you had a look around town?",
            "Doing fine. The last tally finally adds up. Are you mining or trading today?",
            "Better after a practice round. Still getting that first tap right. How's your run?",
            "Quiet evening, which suits me. Did you come in from the mines?",
        )[persona % 5] if visit == 1 else DETAILS.get(name, about)
    if topic == "starter":
        return ("Find Old Garrick by the crystal. His first route takes you to coal; you can try it with the iron pick you start with."
                if visit == 1 else "Once the swing marker reaches gold, tap. If you miss, let it pass once rather than chasing it.")
    if topic == "doing":
        return {"mine": "I'm in the middle of a mining trip. I'll head back up when I've had a few more swings.",
                "trade": "I'm checking the Exchange. I want to see what's listed before I head back.",
                "duelq": "I'm waiting near Sand Duel. Just taking a moment to get my timing right.",
                "chores": "I'm working through the town board. I like getting one thing finished at a time."
                }.get(activity, greeting)
    if topic == "about":
        return about if visit == 1 else DETAILS.get(name, "If you need me later, look near the crystal.")
    if topic == "mine":
        if ore in ("iron", "crystal", "void"):
            if visit == 1:
                return f"For {ore}, check the vein list in the mine. If it's locked, work the seams you can reach first."
            return f"While you're on {ore}, watch the gold window instead of the pick. It helps me keep my timing steady."
        return mining if visit == 1 else "Gold is the perfect-hit window. If you miss, watch one pass before you swing again."
    if topic == "gear":
        return gear if visit == 1 else "The Forge shows repair and upgrade separately. I repair when the pick is worn and save upgrades for later."
    if topic == "trade":
        if visit > 1:
            return "I compare the Foreman's offer and the Exchange listings. If I'm in a hurry, the Foreman is the easy stop."
        return f"Check the Ultimate Exchange before selling your {ore}. Prices are set by the listings." if ore else "The Ultimate Exchange is east of the crystal. Check the listings before you offer ore."
    if topic == "duel":
        return "The Sand Duel grounds are west of the crystal. Try a free practice round to learn the timing." if visit == 1 else "Pick one game to get comfortable with. I like Quickdraw because you know right away where you missed."
    if topic == "war":
        return "Check the City War board for this week's tunnel and call time. Good mining strikes help your city dig." if visit == 1 else "The board has the current signups. I'd check there rather than guess from how busy town looks."
    if topic == "town":
        return "Start at the crystal. The Exchange is east, Sand Duel is west, and the board has the town notices." if visit == 1 else "When I lose my bearings, I head back to the crystal and take the road signs from there."
    if topic == "thanks":
        return ("Anytime. Keep the pick steady.", "Sure. See you by the lamps.", "You're welcome. Happy trading.",
                "Anytime. Good luck in practice.", "No trouble. See you around.")[persona % 5]
    if topic == "farewell":
        return "See you around. Safe walk back."
    return "I'm not sure about that one. I can tell you about the mine, the Forge, or the roads out of town."
