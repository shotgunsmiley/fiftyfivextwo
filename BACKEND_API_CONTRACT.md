# fiftyfiveXtwo Backend API Contract

Generated for clean client reboot. All endpoints are defined in `server.py` (and supporting modules that update the route tables). The server is pure Python stdlib HTTP + a custom WebSocket at `/live`.

## Authentication

- Most authenticated routes require a session token (returned by `/auth/register` and `/auth/login`).
- Token is typically passed in the `Authorization` header or as a JSON field (see individual handlers).
- Sessions last `SESSION_DAYS` (default 30).
- Admin routes require `FIFTYFIVEXTWO_ADMIN_TOKEN` (query or header).

## HTTP Endpoints

### Public (no auth)

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/health` | Service status, version, storage, player count |
| GET | `/economy` | Economy overview |
| GET | `/recipes` | Forge recipes |
| GET | `/shop` | Cosmetic shop |
| GET | `/network/stats` | Network/node stats |
| GET | `/leaderboard` | Leaderboards (optional auth for personal rank) |
| GET | `/chat/history` | Recent chat |
| POST | `/auth/register` | Create account (username, password, DOB, terms) |
| POST | `/auth/login` | Login → session token |

### Authenticated (session required)

**Core / Me**
- GET `/me` — full player state
- GET `/ledger` — Emblem movement history
- POST `/heartbeat` — keep-alive / node time
- POST `/profile/appearance` — set look
- GET `/badges`
- POST `/me/flags`

**Mining**
- GET `/mine/veins`
- POST `/mine/start`
- POST `/mine/strike`

**Forge / Gear**
- POST `/forge`
- POST `/repair`
- POST `/upgrade`

**Quests**
- GET `/quests`
- POST `/quests/claim`

**PvP / Duels / Practice**
- GET `/pvp/status`
- POST `/pvp/queue`, `/pvp/cancel`, `/pvp/challenge`, `/pvp/respond`, `/pvp/play`, `/pvp/submit`, `/pvp/forfeit`, `/pvp/rematch`
- POST `/practice/start`, `/practice/submit`
- GET `/duels/live`, `/duels/replay`
- POST `/duels/cheer`, `/duels/react`
- GET `/ghosts` + POST `/ghost/start`, `/ghost/submit`
- GET `/bounties` + POST `/bounty/post`
- GET `/koth` + POST `/koth/challenge`, `/koth/submit`
- Series endpoints (`/series/...`)

**Tournaments**
- GET `/tournaments`
- POST `/tournament/enter`, `/tournament/start`, `/tournament/submit`

**Luck Games**
- GET `/luck/fair`, `/luck/cavein`, `/luck/info`, `/luck/highlow`, `/luck/flowers`
- POST `/luck/flip`, `/luck/dice`, `/luck/cavein/start|reveal|cashout`, `/luck/seed`
- POST `/luck/hotcold`, `/luck/fpoker`, `/luck/highlow/*`, `/luck/chests/*`, `/luck/wheel`, `/luck/drop`

**Social**
- GET `/friends`, `/crew`, `/crew/territory`
- POST `/crew/create|join|leave|color`
- POST `/chat/send`
- POST `/friend/request|respond`
- POST `/emote`, `/taunt`, `/wave`, `/gift`

**Nodes**
- POST `/node/register|challenge|handshake|heartbeat|remove`
- GET `/node/status`

**Other systems**
- Fishing: POST `/fish/cast`, `/fish/reel`
- Expeditions: GET `/expedition` + POST `/expedition/start|strike|descend|exit`
- Cabin: GET `/cabin` + POST `/cabin/place|like`
- Market: GET `/market` + POST `/market/sell|buy|cancel`
- Wardrobe / Cosmetics: GET `/wardrobe`, `/tailor`, `/cosmetic/mesh` + POST `/wardrobe/wear|satchel`, `/tailor/buy`
- Boss: GET `/boss` + POST `/boss/start|strike`
- Pets, mentor, rentals, stash, skill steps, etc.

### Admin (requires admin token)

- GET `/admin/audit`, `/admin/anticheat`, `/admin/boss`, `/admin/cashout/*`
- POST `/admin/cashout/flags|kill|jurisdiction|license`

### Live / Worlds

- WebSocket: `GET /live` (Upgrade: websocket)
- Fallback: POST `/live/poll`, POST `/live/leave`
- GET `/worlds`

## WebSocket Protocol (`/live`)

Clients connect to `wss://.../live` (or poll). 

**Client → Server messages** (`{"t": "...", ...}`):
- `go` — set path / destination
- `area` / position updates
- `say` — chat bubble
- `emote`
- `ping` (implicit keep-alive)
- etc. (see `live_handle` in server.py)

**Server → Client**:
- Periodic state diffs (players in same world/area)
- `{"t": "bye", "why": "..."}` on disconnect
- Tick every `LIVE_TICK` (0.6s)

Worlds: 1 (default, open), 2 (optional via env). Areas: `town`, `mine`, `lake`. Positions are server-authoritative with speed caps.

## Core State Structures

**Global DB** (`blank_db()`):
```json
{
  "users": {}, "names": {}, "sessions": {},
  "accounts": {"mint":0, "burn":0, "house":0, "escrow":0, "pots":0},
  "ledger": [], "matches": {}, "queue": [], "invites": [],
  "tournaments": {}, "crews": {}, "crew_names": {},
  "messages": [], "friend_requests": [], "friends": [],
  "quests": {}, "seq": 0,
  "nodes": {}, "node_sessions": {}, "node_rewards": [], ...
}
```

**User object** (after `user_fix` / `_v5_defaults`):
- `uid`, `username`, `balance`, `ore` (dict), `gems`, `gear`, `appearance`
- `activity`, `world`, `badges`, `lifetime_blocks`, `best_streak`
- `fishing`, `node_tz`, tutorial flags, etc.

All Emblem movements are double-entry via `move(src, dst, amount, reason)`.

## Notes for New Client

- No WebSocket for most game actions — those are ordinary JSON POST/GET.
- `/live` is only for multiplayer presence, movement, and local chat bubbles.
- Full request/response schemas live in the `h_*` functions in `server.py` and the imported modules (`duels.py`, `economy.py`, `quests.py`, etc.).
- Version reported by `/health` is the live server version (currently ~1.8.x).
- Storage: Postgres when `DATABASE_URL` is set, otherwise local JSON file.

This contract is the authoritative summary of what any new client must speak. Refer to the Python source for exact field names and validation.
