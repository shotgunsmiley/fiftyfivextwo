# fiftyfiveXtwo 1.0

A free retro 3D mining, forging and duel game for Android. Your phone acts as a network node while you mine, and that node time earns **Emblems**, the in-game currency.

**Download:** [fiftyfiveXtwo_v1.2.0.apk](https://shotgunsmiley.github.io/fiftyfivextwo/download/fiftyfiveXtwo_v1.2.0.apk) · **Website:** https://shotgunsmiley.github.io/fiftyfivextwo/ · **Discord:** https://discord.gg/7586k5jCED · **Feedback:** https://forms.gle/qquXV7ohLNqy4Ee2A

> **Emblems have no cash value.** It can't be bought, sold, sent to other players or cashed out. Players must be 18 or older. The cash-out code in `server.py` is a safety layer only: every switch is off and nothing in it can move money. Nothing cash-related gets switched on without the owner's lawyer clearing it in writing.

---

## What's new in 1.0

- **Sign-up step:** date of birth (18+ only) and a Terms and Privacy checkbox. The server checks both and records which Terms version was accepted.
- **Feedback button** in ME > Settings.
- **Fixes:** locked veins show "LOCKED" on two lines, the streak display tops out at x2.0 (MAX), no duplicate log line at streak milestones, duel result text clears the arena picture.
- **Safer saves:** the data file is written atomically, with rolling gzip backups and auto-restore if the file is corrupt.
- **Smaller `/health`:** only `ok`, `service`, `version`, `uptime` and `storage`.
- **Terms and Privacy pages** on the website (`docs/terms.html`, `docs/privacy.html`).
- **Fresh start.** This release is a full reset: new name (fiftyfiveXtwo), new currency (Emblems), a new app ID (`org.fiftyfivextwo.game`) and a new data file and database table. Old accounts, balances and saves do not carry over, and older builds cannot talk to this server. Because the app ID is new, an older install can stay on the phone; it just stops working.

---

## The game

| Place | What you do |
|---|---|
| **Town** | The plaza with the Emblem crystal. Townsfolk, monsters every 90 minutes, and doors to everything else. Since 1.1 the town is three times wider: roads run west to Sand Duel and east to the Ultimate Exchange. |
| **Mine** | Four veins (Coal, Iron, Crystal, Void). Time your strike in the gold zone. Perfect streaks give up to x2 ore. |
| **Forge** | Make, repair and upgrade pickaxes, gauntlets and visors. Gear only helps mining, never duels. |
| **Sand Duel** (was the Arena) | A desert duel ground west of the square: three walled sand pits, a healing hall, an altar and a scoreboard. Skill games (Quickdraw, Rune Sequence, Vein Sniper, Strike-Off): practice, staked duels, best-of-3, weekly cups, King of the Hill, bounties, ghost races. |
| **Gambit Hall** | House-banked luck games played with Emblems or ore only: Crystal Flip, Ore Dice, Cave-In, High-Low, Cart Drop, Three Chests, Lucky Wheel. Provably fair. |
| **Ultimate Exchange** | A stone pavilion east of the square, opened from TRADE. Since 1.3 it is the trading post: buy and sell ore, gems and fish with other players for Emblems (BUY, SELL, MY OFFERS). Hot/Cold and Flower Poker moved next door to the **Flower Garden**. |
| **Flower Garden** | The fenced planting green right next to the Exchange (1.3). Hot/Cold and Flower Poker, house-banked and provably fair, for Emblems or ore. The flowers grow on the beds in 3D. Sand Duel's FLOWERS tab walks you there. |
| **Tavern** | Chat: lobby, crew and friends. |
| **Board** | Quests, leaderboards and the economy page. |
| **More** | Cave expeditions, lake fishing, home cabin, pets, auction house, gear rental. |

## The Emblem economy

- **New Emblems comes only from phone-node time while mining** (10 counted heartbeats = 1 Emblem, settled every 10 minutes, capped per player and per hour), plus a one-time 10 Emblems starter grant.
- **Emblems leaves the game** through forging, repairs, upgrades, the cosmetic shop, crew creation, the 5% duel rake, cup and King of the Hill burns, bounty and market fees, and the luck-game house edge.
- **Double-entry ledger:** every movement leaves one account and arrives in another, so the total is always zero. Admins can check it at `/admin/audit`.
- **No token, no blockchain:** Emblems are a for-fun game currency only. The old Solana devnet token and wallet linking were removed in 1.1.

---

## Repo map

| Path | What it is |
|---|---|
| `app/` | The Godot 4.4 project (GL Compatibility, 720x1280 portrait). `main.tscn` is the only scene. |
| `app/scripts/` | All game code. `main.gd` runs the app, `api.gd` talks to the server, `ui.gd` holds the shared look, `world.gd` the 3D world, `screens/` one file per screen. `model_data.gd` is generated: don't hand-edit. |
| `app/icons`, `app/sounds`, `app/textures`, `app/shaders` | Art, audio and shaders. |
| `gen/` | Python generators for the 3D models, textures, pixel font and sounds. Rerun them to rebuild `model_data.gd` and the assets. |
| `gen/districts.py` | 1.1 town: Sand Duel, the Ultimate Exchange, the roads, ground and town dressing. Rebuild with `cd gen && python3 models.py ../app/scripts/model_data.gd`. |
| `tools/` | `shot.gd` renders the town for screenshots without a server; `ui_shot.gd` drives the real app against a local server. Run with `xvfb-run godot --path app --rendering-driver opengl3 --script res://../tools/shot.gd -- OUT_DIR`. |
| `server.py` | The whole game server: Python standard library only. |
| `requirements.txt` | `psycopg2-binary`, only used when `DATABASE_URL` is set. |
| `docs/` | The website (GitHub Pages): `index.html`, `terms.html`, `privacy.html`, and the APK in `docs/download/`. |
| `test_*.py` | Server tests (see below). |
| `sim_economy.py`, `sim_week.py` | Economy simulations with bot players on a fake clock. |
| `boss_bots.py` | Helper that brings bot players to fight a town monster on a local server. |
| `relaxed.env` | Looser rate limits for running the tests. Never use it on Render. |
| `player_bots.py`, `bot_paths.json` | Server-run player bots (5 per city per world) and their walk paths. Rebuild the paths with `tools/bot_paths.gd`. |

---

## Server (Render)

- Start command: `python3 server.py`. Render redeploys on every push to `main`.
- Live server: https://fiftyfivextwo.onrender.com/health

**Settings (Render > Environment):**

| Setting | Why |
|---|---|
| `DATABASE_URL` | A Postgres address (free Neon database). **Without it, the free plan wipes all accounts on every restart.** `/health` then shows `"storage": "postgres"`. |
| `FIFTYFIVEXTWO_ADMIN_TOKEN` | A long random secret. Needed for every `/admin/...` page. Keep it private. |

**Player bots** (`player_bots.py`): 5 bots per city in each open world log on and off on their own routine and play through the same handlers as phones (mining with a signed node, dig, Foreman, trade post, quests, luck games, staked duels, City War). They only run while the server is awake.

| Setting | Why |
|---|---|
| `FIFTYFIVEXTWO_BOTS` | `0` logs every bot out and keeps them off. Default on. Turn it off before going public. |
| `GROQ_API_KEY` | Free key from console.groq.com. Bots then answer players with `openai/gpt-oss-20b`; without it they use a line pool. Player chat near a bot is sent to Groq to write the reply. |
| `FIFTYFIVEXTWO_BOT_LLM_DAY` | Most model replies a day (default 800; Groq's free plan allows 1,000). |
| `FIFTYFIVEXTWO_BOTS_WITH_PLAYER` | Bots kept online in a world while a real player is in it (default 4). |

Other `FIFTYFIVEXTWO_...` settings (rate limits, caps, backups) have safe defaults. `FIFTYFIVEXTWO_REQUIRE_AGE_TERMS=0` turns off the sign-up age and Terms check, for local testing only.

Keep the server awake with a free ping to `/health` every 5 to 10 minutes (UptimeRobot or cron-job.org).

---

## Tests

Run from the repo root with the relaxed limits loaded:

```
set -a; . ./relaxed.env; set +a
python3 test_v1_signup.py
```

| Suite | Checks |
|---|---|
| `test_v1_signup.py` | Date of birth, 18+, Terms version, what's saved, no birth date in responses |
| `test_v1_cashout_guards.py` | Cash-out switches default off, licence record, kill switch, hash-chained audit log, admin routes hidden |
| `test_v5.py` | v5 features plus real HTTP |
| `test_attacks.py` | Bots, farms, floods, forged scores, password guessing (every attack must fail) |
| `test_games.py` | Luck games, payout rates, bad inputs (takes about 5 minutes) |
| `test_balance.py`, `test_bosses.py`, `test_extras.py`, `test_mint_policy.py`, `test_nodes.py` | Economy balance, monsters, extras, minting rules, phone nodes |
| `test_app_contract.py` | Every field the app reads is in the server's answers |
| `test_bots.py` | Player bots on a fake clock: accounts, routine, mining pay, no anti-cheat flags, chat replies, a staked duel, a Saturday war, the off switch (about 8 minutes) |

Last full run (2026-11-28, 1.1.0): every suite passes. `test_games.py` checks payout rates on random seeds, so the high-risk Cart Drop sample can now and then land just outside its range; run it again if only that line fails.

---

## Building the APK

1.0.0 was built with Godot 4.4.1 and its export templates, using the Android preset in `app/export_presets.cfg` (package `org.fiftyfivextwo.game`, arm64-v8a, Internet and Vibrate permissions).

- **Every update must be signed with the same key** (`fiftyfivextwo-release.jks`, alias `fiftyfivextwo`), or it won't install over the last version. 1.1.0 uses a new key (cert SHA-256 `a6fa2b8a…661e507a`) because the 1.0.0 key wasn't kept, so uninstall 1.0.0 before installing 1.1.0. `tools/build_apk.sh` builds and signs without a full Android SDK. The owner keeps the key and its password. **Never commit the keystore**: this repo is public.
- Before each build, raise `version/code` (1.0.0 is code 10, 1.1.0 is code 11) and `version/name` in `app/export_presets.cfg`, and `config/version` in `app/project.godot`.
- Put the signed APK at `docs/download/fiftyfiveXtwo_vX.Y.Z.apk` and update the download links in `docs/index.html`.

---

## Known limits

- Age is self-declared. There's no ID check.
- Skill games are timed on the phone. The server blocks impossible results and flags bot-like play, but a modified app could still send believable fake scores. Device integrity checks are a planned fix.
- The Terms and Privacy pages still have blanks (owner name, address, contact email, governing law, retention periods) to fill in.

---

## Version history

- **1.3.0**: TRADE opens the Ultimate Exchange as a player trading post. Hot/Cold and Flower Poker move to the new fenced Flower Garden next to the Exchange (Sand Duel's FLOWERS tab walks you there). Every menu panel gets an X to close it, tapping the lit menu button closes it, and the Android back button closes panels instead of quitting (press twice in town to leave).
- **1.1.0**: Bigger town. Sand Duel replaces the Arena, the new Ultimate Exchange has Hot/Cold and Flower Poker, brighter classic look (tiled fields, fences, cottages, sand and sandstone textures), healer, sparring duellists and a flower host. Solana devnet token and wallet linking removed. New signing key: uninstall 1.0.0 first.
- **1.0.0**: First full release. Age and Terms sign-up, feedback button, UI fixes, safer saves, Terms and Privacy pages, cash-out safety layer (off), new signing key.
- **5.5 / 5.5.1**: Monsters in the town square, 8 new games, moonlit nights and a brightness setting.
- **5.0**: New look and sound, expeditions, fishing, cabin, pets, thrones, ghosts, market, one-tap wallet link.
- **4.x**: Full rebuild in Godot 4: 3D world, skill mining, skill and luck games, double-entry ledger, phone nodes, devnet Emblem token.
- **3.x**: The original Kivy app.

All art is original, in a retro blocky RPG style.
