# Town character conversation pass
In the Tavern, players can type a question or address a town character by name.
The current speaker can answer a short follow-up without needing its name repeated.
Replies are about the current game, the character's occupation, or places in town.
Nearby characters may answer clear greetings or game questions, but do not reply
to every lobby message. Existing movement and activity schedules remain in place.

Each conversation has a bounded in-memory window (150 seconds, at most seven
replies spaced out per bot and player). Public worlds and private message routes
are kept separate. Direct responses are authored and run on the game server;
player messages and transcripts are not forwarded to an external model. No
balance, mining, matchmaking, reward, or player data changes. Optional ambient
model lines take only fictional character facts. No new provider is needed.

Town character identity is visible on inspection and answered truthfully if asked.
The duel picker discloses that it can include automated town characters; the
Tavern itself does not interrupt ordinary conversation with labels or menus.

Test with @name and “how do I mine iron?”; wait for a reply, then type “how so?”
or ask what the character is doing. Start a conversation with another role and
compare their greeting and tool advice. Test two accounts, a private channel,
an expired conversation, and unrelated lobby text to check routing.
