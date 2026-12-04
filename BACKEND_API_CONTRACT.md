# fiftyfiveXtwo backend API contract

Source baseline: `bf85647ca480c77ef709279ccd41ce8663be4a84` (server reports `1.8.11`). This is the protocol of the existing Python server, not a proposal for a new backend. The normal deployment has 327 table-registered JSON routes, plus the dispatcher routes below. No production service or data is needed to reproduce this audit.

## HTTP transport and authentication

- JSON requests are objects encoded in UTF-8. Send `Content-Type: application/json` on POST. GET inputs go in the query string; Python handlers receive each parsed key as an array of strings. POST body limit: 200,000 bytes. Unless a wrapper checks the raw path, trailing slashes are stripped.
- Regular authenticated routes use `Authorization: Bearer <session token>`, **not** a query field or JSON token. Registration and login return `{ok:true,token,profile}`. Session lifetime: 30 days. Optional-auth routes can vary their response for an authenticated player. Admin routes use a separate Bearer token and are not for the game client. Never ship admin credentials. Owner tools use normal auth with an additional server-side owner check.
- JSON failures normally use `{ok:false,error:string,message:string}`. Handle HTTP status and inspect `error` for branching; do not key logic on the display message. Missing auth to a protected route gives 401 `login_required`. Common dispatcher outcomes include 404 `not_found`, 413 `too_large`, 429 `slow_down`, and 500 `server_error`. Try later with bounded backoff on rate limits; do not automatically repeat writes unless the route documents retry behavior.
- `GET /` maps to `GET /health`: `{ok,service,version,uptime,storage}` in normal mode. There is no player count in this response.

### Routes outside the JSON tables

| Route | Request | Response |
|---|---|---|
| `OPTIONS *` | No body | `{ok:true}`; see [Handler](server.py#L1628) for headers. |
| `GET /` | None | Alias for `/health`. |
| `GET /live` | WebSocket upgrade; then in-band authentication below | HTTP 101 or JSON 426 `upgrade_required` without upgrade. |
| `POST /auth/logout` | Bearer token; empty object | `{ok:true}`; revokes that token if valid, otherwise a no-op. |
| `GET /c/{id}` | Public share-card ID from POST `/share/create` | HTML 200 or HTML 404. |
| `GET /owner-tools`, `GET /owner-tools.js` | No body; served only when owner tools are enrolled | Owner web UI HTML and JS; not game client endpoints. The mutation checks the owner's session independently. |

Test-mode only (`FIFTYFIVEXTWO_TEST_SERVER=1`): public `POST /test/seed`, authenticated `POST /test/reset_me`, `/test/finish_duel`, and `/test/xp`. [testmode.py](testmode.py#L113) registers them. The optional maintenance listener is not the normal game API.

## First playable slice

| Step | Exact request | Read from reply |
|---|---|---|
| Register | `POST /auth/register` with `username:string` (3–16 letters/digits/underscore), `password:string` (6–100 chars), `dob:"YYYY-MM-DD"`, `terms_accepted:true`, `terms_version:"2026-11-21"`. Optional `invite`; age/terms enforced by default. | `token`, `profile`; distinguish bad credentials, duplicate name, age and terms errors. |
| Log in | `POST /auth/login` with `username:string,password:string`. | `token`, `profile`. |
| Bootstrap | `GET /me` using session Bearer; `GET /worlds` is public. | `profile`, current `world`, and `worlds`; the public worlds reply also gives `tick`. Use server appearance as the canonical selection. |
| Enter town | `GET /live` upgrade and send `hi`, or authenticated `POST /live/poll`; see below. | World acknowledgement and incremental peer state. |
| Inspect veins | `GET /mine/veins`, session Bearer. | `veins[]`, including `id`, `unlocked`, `locked_reason`, HP; `daily_mult`, `day_blocks`. |
| Start one swing | `POST /mine/start` with `tier:integer` from the veins list. | `id:string`, `challenge:{tier,speed,offset,zone_center,zone_width}`, `expires_in` (seconds). Challenge is server-issued and tied to the account, not a client-generated hit. |
| Commit the swing | `POST /mine/strike` with `id:string,tap_ms:integer` (elapsed from challenge start); optional retry ID `action_id` where handled by [wallet](wallet.py). | `quality`, `ore_gained`, `ore`, `damage`, `vein_hp`, `vein_max`, `cleared`, `emblems`, `gear`, `balance`, `ore_inv`, XP/level/title. Show results from the server. |

### WebSocket and polling: complete event list

Use `wss://<host>/live` in production. First JSON text frame must be `hi` with the HTTP session token. Use normal client masking and send one message per frame; the server caps inbound payloads at 16,384 bytes. WebSocket ping opcode 9 gets a pong opcode 10; this is separate from application ping.

| Direction | JSON object and behavior |
|---|---|
| Client → server | `{t:"hi",tok:string,w?:integer,a?:string,x?:number,z?:number}`: join the world and optionally an area at position. Areas: `town`, `mine`, `lake`, and `hollow` (City War checks entry). Omitted/invalid worlds resolve to an open world; default open world is 1. |
| Client → server | `{t:"at",a:string,x?:number,z?:number}`: area change or rebuild; clear local remote peers and accept a fresh area update. |
| Client → server | `{t:"go",x?:number,z?:number,p?:[[number,number],...],s?:number}`: start/stop a path in world X/Z; at most 48 waypoints. Speed is in world m/s, defaults to 2 and is server-limited. Rendering interpolates server-estimated motion, not the reverse. |
| Client → server | `{t:"busy",b?:string}`: short lowercase activity tag with underscores, or empty. |
| Client → server | `{t:"emo",e:string}`: `wave`, `dance`, `flex`, `slump`, `cheer`, `wow`, `laugh`, `gg`, `fire`, `salute`. |
| Client → server | `{t:"ping"}`: liveness and last-seen refresh. Default read timeout is 45 seconds. |
| Server → client | `{t:"hi",w:integer,you:string,tick:number,worlds:World[]}`: successful join. World rows are `{id,name,players,cap,default,full,last}`. |
| Server → client | `{t:"err",error:string,message?:string}`: failed initial auth or join, then close. |
| Server → client | `{t:"pong"}`: reply to application ping. |
| Server → client | `{t:"tick",w?:integer,worlds?:World[],j?:Join[],l?:string[],m?:Move[],b?:Busy[],k?:Look[],c?:Chat[],e?:Emote[]}`. All collections are optional deltas, not full snapshots. See below. |
| Server → client | `{t:"bye",why:string}` before closing when delivery is possible. Close/reconnect handling must not assume a final JSON frame arrives. |

Tick rows keyed by `i` (peer username):

- `j` join: `{i,lv,k,x,z,p,s,b,say}`; `lv` is level, `k` is the appearance object; `p` is remaining X/Z waypoints, `s` speed, `b` busy tag, `say` current bubble or empty.
- `l` left: array of usernames, not objects.
- `m` move: `{i,x,z,p,s}`; `b` busy update: `{i,b}`; `k` appearance/level update: `{i,lv,k}`; `c` bubble: `{i,m}` where `m` is text; `e` emote: `{i,e}`.
- First tick includes `w` and `worlds`. Normal default tick interval is 0.6 seconds; no delta need be sent when nothing changed. Peers are scoped to world and area.
- Chat is **not** sent as a WebSocket `say` event. POST `/chat/send` with `channel?:string,text:string`; lobby messages can appear as live chat bubbles. Historical messages have `{id,channel,from,level,crew,text,t}`, with optional event-specific fields. Read `/chat/history?channel=lobby`; use server-provided channels for private conversations.
- HTTP fallback: bearer-authenticated `POST /live/poll` with `{w?,a?,x?,z?,msgs?:Event[]}`. The first poll or a world change uses the top-level placement fields; later placement goes in an `at` event. `msgs` takes up to 20 events, usually `at`, `go`, `busy`, `emo`. Reply `{ok:true,ticks:Tick[],w,ws?:true}`. An active socket in the same world is not replaced by a late poll. The old client polls about every 1.2 seconds; idle fallback expires after 8 seconds. `POST /live/leave` with an empty object returns `{ok:true}`.

Sources: [live dispatch](server.py#L7420), [delta construction](server.py#L7484), [WebSocket handler](server.py#L7670), [City War hooks](city_war.py#L1305).

### Signed phone-node check-ins (separate from live presence)

This is not required for a walk or first swing, but is required for the existing node contribution flow. Keep the RSA private key on-device. Send only the public PEM, and base64 encode RSA PKCS#1 v1.5/SHA-256 signatures over the exact UTF-8 message.

1. `POST /node/register`: `{pub:string,label?:string,tz?:integer}` → `{ok,node_id,new}`. Obtain the canonical node ID from the reply.
2. `POST /node/challenge`: `{node_id:string}` → `{ok,nonce,message,expires_in}`; sign the returned message as-is.
3. `POST /node/handshake`: `{node_id:string,nonce:string,sig:string}` → `{ok,node_token,expires_in,policy,interval,last_seq}`.
4. `POST /node/heartbeat`: `{node_token:string,seq:integer,ts:integer,mining:boolean,sig:string,tz?:integer}`; sign `fiftyfivextwo-heartbeat:<node_id>:<seq>:<ts>:<0-or-1>` with epoch seconds and incrementing sequence. The request also needs the normal session Bearer token. Use the returned `interval`, and re-handshake when the node token expires. `ok` is not proof of credited contribution: read `counted` and `reason`.
5. `GET /node/status` gives state; `POST /node/remove` takes `{node_id:string}`. Ordinary `POST /heartbeat` is presence, not a signed node check-in. Emblems are non-redeemable in the current game.

Sources: [registration/signing handlers](server.py#L1898), [profile field assertions](test_app_contract.py), [wallet rules](wallet.py).

## Core state shapes observed on a fresh synthetic account

These are **type maps**, not JSON examples to send; an empty object/list or null means it was unpopulated in this fixture. A populated account, other branches, config and later progress can add fields/change nullability. For persisted state, see the server-only storage note below.

### GET /me

```json
{
  "ok": "boolean",
  "profile": {
    "username": "string",
    "level": "integer",
    "title": "string",
    "xp": "integer",
    "xp_level_start": "integer",
    "xp_next": "integer",
    "appearance": {
      "skin": "integer",
      "body": "integer",
      "face": "integer",
      "hair_style": "integer",
      "hair_color": "integer",
      "shirt": "integer",
      "pants": "integer",
      "accent": "integer",
      "wear": [],
      "set_title": "string",
      "set_glow": "string"
    },
    "crew": "null",
    "elo": {
      "quickdraw": "integer",
      "sequence": "integer",
      "sniper": "integer",
      "strikeoff": "integer",
      "tempo": "integer",
      "cartrun": "integer",
      "oresort": "integer",
      "stack": "integer"
    },
    "ranks": {
      "quickdraw": "string",
      "sequence": "string",
      "sniper": "string",
      "strikeoff": "string",
      "tempo": "string",
      "cartrun": "string",
      "oresort": "string",
      "stack": "string"
    },
    "wins": "integer",
    "losses": "integer",
    "draws": "integer",
    "balance": "integer",
    "ore": {
      "coal": "integer",
      "iron": "integer",
      "crystal": "integer",
      "void": "integer"
    },
    "gear": {
      "pickaxe": {
        "recipe": "string",
        "name": "string",
        "slot": "string",
        "tier": "string",
        "stars": "integer",
        "dur": "integer",
        "max_dur": "integer",
        "starter": "boolean",
        "broken": "boolean",
        "repair_cost": "integer",
        "upgrade_cost": {
          "emblems": "integer",
          "ore": {
            "iron": "integer"
          }
        },
        "repair_ore": {},
        "can_repair": "boolean",
        "needs_repair": "boolean"
      }
    },
    "best": {},
    "cosmetics": [
      "string"
    ],
    "day_blocks": "integer",
    "week_blocks": "integer",
    "lifetime_blocks": "integer",
    "daily_mult": "number",
    "flagged": "boolean",
    "vein_hp": {},
    "luck": {
      "wagered": "integer",
      "paid": "integer",
      "bets": "integer"
    },
    "uid": "string",
    "pet": "string",
    "badge_count": "integer",
    "founding": "boolean",
    "gems": {
      "amber": "integer",
      "garnet": "integer",
      "sapphire": "integer",
      "voidstone": "integer"
    },
    "pets": [],
    "streak": "integer",
    "best_streak": "integer",
    "deepest": "integer",
    "tutorial": "boolean",
    "invite_code": "string",
    "ac_hold": "boolean",
    "fish_total": "integer",
    "fish": {},
    "badges": [
      {
        "id": "string",
        "earned": "integer",
        "name": "string",
        "desc": "string"
      }
    ],
    "shown_title": "string",
    "titles": [
      "string"
    ],
    "taunt": "integer",
    "win_streak": "integer",
    "knight_wins": "integer",
    "vein_clears": {},
    "likes": "integer",
    "dyes": [],
    "fish_best": {},
    "fish_names": [
      "string"
    ],
    "gem_names": [
      "string"
    ],
    "crew_color": "integer",
    "bestiary": {},
    "satchels": "integer",
    "fight": {
      "hp": "integer",
      "hp_max": "integer",
      "st": "integer",
      "st_max": "integer",
      "armor": "integer",
      "pocket": "string",
      "pocket_heal": "integer",
      "rummage_ms": "integer",
      "next": "null",
      "enc": "null",
      "breath_used": "boolean",
      "ko": "null",
      "bag": "null",
      "down_here": [],
      "practice": "null",
      "log": []
    },
    "ticket": "null",
    "wallet": {
      "balance": "integer",
      "fresh": "integer",
      "eligible": "integer",
      "ver": "integer",
      "rules_version": "integer",
      "rules_ack": "integer",
      "needs_rules": "boolean",
      "label": "string",
      "reserved": "integer",
      "min_bet": "integer",
      "max_bet": "integer",
      "earned": {},
      "session": "null"
    },
    "onboard": {
      "choice": "string",
      "guide": "string",
      "chosen_at": "integer",
      "arrived_at": "integer"
    },
    "trial": {
      "gate": "integer",
      "gated": "boolean",
      "bank": "integer",
      "ready_in": "integer",
      "passed": []
    }
  },
  "new_badges": [],
  "events": {
    "deep_dive": "boolean",
    "hidden_vein": "null",
    "season": "string",
    "ore_mult": "number",
    "xp_mult": "number"
  },
  "away": "null",
  "inbox": [],
  "daily": {
    "forecast": {
      "ore": "string",
      "bonus": "number",
      "rain": "boolean",
      "say": "string"
    },
    "cart_ready": "boolean",
    "knight_ms": "integer",
    "knight_done": "boolean",
    "week_days": "integer",
    "chest_ready": "boolean",
    "merchant": {
      "here": "boolean",
      "item": "string",
      "name": "string",
      "price": {
        "crystal": "integer",
        "iron": "integer"
      }
    },
    "comeback": "integer"
  },
  "worlds": [
    {
      "id": "integer",
      "name": "string",
      "players": "integer",
      "cap": "integer",
      "default": "boolean",
      "full": "boolean",
      "last": "boolean"
    }
  ],
  "world": "integer",
  "town": {
    "surge": "integer",
    "wish": "integer",
    "lantern": "integer",
    "total_level": "integer",
    "buffs": {},
    "tonics": "integer",
    "xp_mult": "number"
  }
}
```

### GET /mine/veins

```json
{
  "ok": "boolean",
  "veins": [
    {
      "id": "integer",
      "name": "string",
      "ore": "string",
      "hp": "integer",
      "hp_left": "integer",
      "emblems": "integer",
      "unlocked": "boolean",
      "locked_reason": "string",
      "level": "integer",
      "trait": "string",
      "clears": "integer",
      "mastery": "string"
    }
  ],
  "daily_mult": "number",
  "day_blocks": "integer",
  "forecast": {
    "ore": "string",
    "bonus": "number",
    "rain": "boolean",
    "say": "string"
  },
  "cart_ready": "boolean"
}
```

### POST /mine/start

```json
{
  "ok": "boolean",
  "id": "string",
  "challenge": {
    "tier": "integer",
    "speed": "number",
    "offset": "number",
    "zone_center": "number",
    "zone_width": "number"
  },
  "expires_in": "integer",
  "events": {
    "deep_dive": "boolean",
    "hidden_vein": "null",
    "season": "string",
    "ore_mult": "number",
    "xp_mult": "number"
  },
  "streak": "integer"
}
```

### GET /worlds

```json
{
  "ok": "boolean",
  "worlds": [
    {
      "id": "integer",
      "name": "string",
      "players": "integer",
      "cap": "integer",
      "default": "boolean",
      "full": "boolean",
      "last": "boolean"
    }
  ],
  "tick": "number"
}
```

### Live appearance object (tick k)

```json
{
  "skin": "integer",
  "body": "integer",
  "face": "integer",
  "hair_style": "integer",
  "hair_color": "integer",
  "shirt": "integer",
  "pants": "integer",
  "accent": "integer",
  "crew_color": "integer",
  "win_streak": "integer",
  "taunt": "string",
  "title": "string",
  "wear": [],
  "set_title": "string",
  "set_glow": "string"
}
```

### GET /health

```json
{
  "ok": "boolean",
  "service": "string",
  "version": "string",
  "uptime": "integer",
  "storage": "string"
}
```

### Server-only storage

Do not mirror or submit the save file. Root save sections observed at import/signup: `accounts`, `actions`, `audit_log`, `bounties`, `citywar`, `crew_names`, `crews`, `friend_requests`, `friends`, `ghosts`, `hidden`, `invites`, `item_serial`, `items`, `koth`, `ledger`, `market`, `matches`, `messages`, `migrations`, `mod`, `names`, `node_carry`, `node_rewards`, `node_sessions`, `node_settled`, `nodes`, `open_sets`, `quests`, `queue`, `reactions`, `receipts`, `rentals`, `rift_quest_since`, `schema`, `season_awards`, `seq`, `series`, `sessions`, `set_serial`, `shares`, `tailor`, `territory`, `tournaments`, `town`, `users`, `wallet_links`. See [blank_db](server.py#L188) and [migrations.py](migrations.py) for storage, and the HTTP profile and live appearance above for client state. Some state is in-memory only, notably live connections and mining challenges.

## Installed JSON route inventory (327 normal-mode registrations)

Derived from the effective route tables after all Python install hooks at the audited revision. Each row lists literal request keys, defaults, literal response keys and error codes found in the bound implementations. Parenthesized defaults are Python expressions, not JSON types. A listed key is not necessarily required. Inferred key sets are not exhaustive schemas: responses can add computed keys in state builders, and delegated/dynamic keys, other errors and input-dependent branches are governed by the linked handler and its helpers. A dash means no corresponding literal was extracted, not a guarantee of no fields. Parse compatible responses by key and allow additive fields.

| Route | Access | Query (GET) / JSON body (POST) | Literal response keys | Handler errors and source |
|---|---|---|---|---|
| `GET /admin/anticheat` | admin Bearer | `clear` (validated by handler) | `flagged`, `ok` | —; [`h_admin_ac`](server.py#L4367) |
| `GET /admin/audit` | admin Bearer | — | `burned_total`, `by_reason_in_kept_ledger`, `circulating`, `duplicate_ledger_rewards`, `duplicate_reward_records`, `flagged_players`, `ledger_balanced`, `ledger_entries_kept`, `minted_total`, `node_policy`, `node_reward_records`, `node_rewards_issued`, `nodes_active`, `nodes_online_now`, `nodes_removed`, `ok`, `pending_units`, `rejected_signatures_or_replays`, `reward_params`, `reward_records_match_ledger`, `top_node_earners` | —; [`h_admin_audit`](server.py#L2091) |
| `GET /admin/boss` | admin Bearer | `lead` (validated by handler); `spawn` (validated by handler) | `boss`, `forced`, `monsters`, `ok`, `state` | —; [`h_admin_boss`](server.py#L6266) |
| `GET /admin/cashout/audit` | admin Bearer | `n` (validated by handler) | `chain_ok`, `entries`, `first_bad`, `ok` | —; [`h_admin_cashout_audit`](server.py#L6453) |
| `POST /admin/cashout/flags` | admin Bearer | `flag` (default `''`); `reason` (default `''`); `value` (direct access, validated by handler) | `flags`, `ok` | `bad_flag`, `bad_value`, `license_required`, `reason_required`; [`h_admin_cashout_flags`](server.py#L6458) [`_need_reason`](server.py#L6440) |
| `POST /admin/cashout/jurisdiction` | admin Bearer | `caps` (validated by handler); `code` (default `''`); `effective` (default `''`); `license_ref` (default `''`); `reason` (default `''`); `status` (default `''`) | `jurisdiction`, `ok` | `bad_code`, `bad_status`, `reason_required`; [`h_admin_cashout_jurisdiction`](server.py#L6485) [`_need_reason`](server.py#L6440) |
| `POST /admin/cashout/kill` | admin Bearer | `reason` (default `''`) | `flags`, `ok` | —; [`h_admin_cashout_kill`](server.py#L6476) |
| `POST /admin/cashout/license` | admin Bearer | `approved_caps` (validated by handler); `approved_features` (validated by handler); `approved_states` (validated by handler); `date` (default `''`); `expiry` (default `''`); `license_id` (default `''`); `reason` (default `''`) | `license`, `ok` | `bad_expiry`, `bad_license`, `license_expired`, `reason_required`; [`h_admin_cashout_license`](server.py#L6500) [`_need_reason`](server.py#L6440) |
| `GET /admin/cashout/status` | admin Bearer | — | `audit`, `emblems_cash_value`, `flags`, `jurisdiction_default`, `jurisdictions`, `license`, `ok`, `payout_rail`, `payouts_effective` | —; [`h_admin_cashout_status`](server.py#L6446) |
| `POST /admin/mods` | admin Bearer | `name` (default `''`); `remove` (validated by handler) | `mods`, `ok` | `no_player`; [`h_admin_mods`](mod_tools.py#L317) |
| `GET /arena/alerts` | session Bearer | — | `invites`, `match_ready`, `ok`, `ticket` | —; [`h_alerts`](competition.py#L724) [`view`](duels.py#L398) [`h_alerts`](arena.py#L105) |
| `GET /arena/friends` | session Bearer | — | `friends`, `hidden`, `ok` | —; [`h_arena_friends`](social.py#L68) |
| `POST /arena/meetup` | session Bearer | `game` (default `''`); `t` (validated by handler); `title` (default `''`) | `meetup`, `ok` | `bad_game`, `bad_time`, `too_many`; [`wrapper`](progression.py#L173) [`h_meetup`](arena.py#L166) |
| `POST /arena/meetup/cancel` | session Bearer | `id` (validated by handler) | `ok` | `no_meetup`; [`wrapper`](progression.py#L173) [`h_meetup_cancel`](arena.py#L199) |
| `POST /arena/meetup/join` | session Bearer | `id` (validated by handler); `leave` (validated by handler) | `meetup`, `ok` | `no_meetup`; [`wrapper`](progression.py#L173) [`h_meetup_join`](arena.py#L186) |
| `GET /arena/meetups` | session Bearer | — | `meetups`, `now`, `ok` | —; [`h_meetups`](arena.py#L161) |
| `POST /arena/open` | session Bearer | `accept` (validated by handler); `action_id` (default `''`); `confirm_eligible` (validated by handler); `fund` (default `'fresh'`, validated by handler); `game` (validated by handler); `id` (validated by handler); `invite_id` (validated by handler); `stake` (validated by handler) | `eligible`, `fresh`, `ok`, `open` | `already_posted`, `bad_fund`, `choose_funds`, `confirm_eligible`, `not_enough`; [`wrapper`](progression.py#L173) [`handler`](wallet.py#L241) [`_duel_stake_of`](wallet.py#L189) [`_split`](wallet.py#L267) [`h_open`](duels.py#L226) |
| `POST /arena/open/accept` | session Bearer | `accept` (validated by handler); `action_id` (default `''`); `confirm_eligible` (validated by handler); `fund` (default `'fresh'`, validated by handler); `id` (validated by handler); `invite_id` (validated by handler); `stake` (validated by handler); `terms_hash` (validated by handler) | `eligible`, `fresh`, `match`, `ok`, `status` | `bad_fund`, `choose_funds`, `confirm_eligible`, `insufficient_emblems`, `invite_gone`, `not_enough`, `own_challenge`, `terms_changed`; [`wrapper`](progression.py#L173) [`handler`](wallet.py#L241) [`_duel_stake_of`](wallet.py#L189) [`_split`](wallet.py#L267) [`h_open_accept`](duels.py#L244) |
| `POST /arena/open/cancel` | session Bearer | `id` (validated by handler) | `ok` | `invite_gone`; [`wrapper`](progression.py#L173) [`h_open_cancel`](duels.py#L273) |
| `POST /arena/presence` | session Bearer | `hidden` (validated by handler) | `hidden`, `ok` | —; [`wrapper`](progression.py#L173) [`h_presence`](social.py#L79) |
| `GET /arena/queues` | session Bearer | — | `estimates`, `mine`, `ok`, `queues`, `stakes`, `suggest` | —; [`h_queues`](competition.py#L715) [`h_queues`](arena.py#L98) |
| `GET /arena/rival` | session Bearer | `name` (validated by handler) | `ok`, `records`, `season`, `total`, `vs` | `player_not_found`; [`h_rival`](duels.py#L349) |
| `POST /arena/rivalry` | session Bearer | `game` (default `''`); `name` (validated by handler); `t` (validated by handler) | `ok`, `rivalry` | `bad_game`, `bad_time`, `not_rivals`, `player_not_found`, `too_many`; [`wrapper`](progression.py#L173) [`h_rivalry`](social.py#L102) |
| `POST /arena/rivalry/cancel` | session Bearer | `id` (validated by handler) | `ok` | `no_rivalry`; [`wrapper`](progression.py#L173) [`h_rivalry_cancel`](social.py#L124) |
| `GET /arena/square` | session Bearer | — | `ok`, `open` | —; [`h_square`](duels.py#L220) |
| `POST /arena/switch` | session Bearer | `stake` (validated by handler) | `ok`, `status`, `ticket` | `not_queued`; [`wrapper`](progression.py#L173) [`h_switch`](arena.py#L123) |
| `GET /arena/watch` | session Bearer | — | `live`, `ok` | —; [`h_watch`](social.py#L152) [`_viewers`](social.py#L144) |
| `POST /arena/watch/join` | session Bearer | `id` (validated by handler) | `ok`, `state`, `viewers`, `viewing` | `no_match`, `playing`; [`wrapper`](progression.py#L173) [`h_watch_join`](social.py#L163) [`_viewers`](social.py#L144) |
| `POST /arena/watch/leave` | session Bearer | `id` (default `''`) | `ok` | —; [`wrapper`](progression.py#L173) [`h_watch_leave`](social.py#L174) [`_viewers`](social.py#L144) |
| `POST /auth/login` | public | `password` (default `''`); `username` (default `''`) | `ok`, `profile`, `token` | `bad_login`, `banned`, `locked`; [`h_login`](mod_tools.py#L344) [`h_login`](server.py#L3723) [`h_login`](server.py#L841) |
| `POST /auth/register` | public | `dob` (validated by handler); `invite` (default `''`); `password` (default `''`); `terms_accepted` (validated by handler); `terms_version` (validated by handler); `username` (default `''`) | `ok`, `profile`, `token` | `bad_password`, `bad_username`, `name_reserved`, `name_taken`, `terms_required`, `too_many_accounts`, `underage`; [`h_register`](server.py#L6380) [`h_register`](server.py#L3698) [`h_register`](server.py#L2317) [`h_register`](server.py#L813) |
| `GET /badges` | session Bearer | — | `all`, `badges`, `new`, `ok`, `pet`, `pet_info`, `pets` | —; [`h_badges_x`](server.py#L5186) [`h_badges`](server.py#L2271) |
| `GET /boss` | optional Bearer | — | — | —; [`h_boss`](server.py#L6160) |
| `POST /boss/start` | session Bearer | — | `boss`, `challenge`, `id`, `ok` | `knocked_out`, `no_boss`; [`wrapper`](progression.py#L173) [`handler`](combat.py#L486) [`h_boss_start`](server.py#L6176) |
| `POST /boss/strike` | session Bearer | `action_id` (default `''`); `id` (validated by handler); `tap_ms` (validated by handler) | — | `bad_timing`, `no_boss`, `too_fast`, `too_slow`; [`wrapper`](progression.py#L173) [`handler`](wallet.py#L216) [`handler`](combat.py#L468) [`w`](town_collect.py#L140) [`w`](town_life.py#L297) [`h`](town_collect.py#L157) [`w`](server.py#L7090) [`h_boss_strike`](server.py#L6194) |
| `GET /bounties` | session Bearer | — | `bounties`, `ok` | —; [`h_bounties`](server.py#L2660) |
| `POST /bounty/post` | session Bearer | `amount` (validated by handler); `game` (validated by handler) | `bounty`, `ok` | `bad_amount`, `bad_game`, `no_score`, `too_many`; [`wrapper`](progression.py#L173) [`h_bounty_post`](server.py#L4177) [`h_bounty_post`](server.py#L2665) |
| `GET /cabin` | session Bearer | `user` (validated by handler) | `available`, `ok`, `owner`, `shelves` | —; [`h_cabin_x`](server.py#L5136) [`h_cabin`](server.py#L3082) |
| `POST /cabin/like` | session Bearer | `username` (validated by handler) | `likes`, `ok` | `liked`, `self`; [`wrapper`](progression.py#L173) [`h_cabin_like`](server.py#L5154) |
| `POST /cabin/place` | session Bearer | `item` (validated by handler); `slot` (validated by handler) | `ok` | `bad_slot`, `not_owned`; [`wrapper`](progression.py#L173) [`h_cabin_place`](server.py#L3089) |
| `POST /cart/claim` | session Bearer | `action_id` (default `''`) | `ok`, `ore`, `ore_inv` | `cart_gone`; [`wrapper`](progression.py#L173) [`handler`](wallet.py#L216) [`h_cart_claim`](server.py#L4782) |
| `GET /cashout/status` | session Bearer | — | `available`, `message`, `ok`, `reason` | —; [`h_cashout_status`](server.py#L6520) |
| `GET /champ/feed` | session Bearer | `after` (validated by handler); `id` (validated by handler) | `game`, `id`, `ok`, `players`, `snapshots`, `state` | `no_match`; [`h_champ_feed`](competition.py#L199) |
| `GET /champ/live` | session Bearer | — | `live`, `ok` | —; [`h_champ_live`](competition.py#L194) |
| `GET /chat/history` | optional Bearer | `channel` (default `['lobby']`) | `channel`, `messages`, `ok` | `channel_forbidden`; [`h_history`](server.py#L1521) |
| `POST /chat/send` | session Bearer | `channel` (validated by handler); `text` (validated by handler) | `message`, `ok` | `channel_forbidden`, `empty`, `muted`, `slow_mode`; [`wrapper`](progression.py#L173) [`w`](player_bots.py#L1185) [`h_send`](mod_tools.py#L357) [`on_chat`](player_bots.py#L1131) [`h_send_live`](server.py#L7790) [`h_send`](server.py#L1529) |
| `POST /chest/claim` | session Bearer | `action_id` (default `''`) | `got`, `ok`, `profile` | `chest_locked`, `chest_open`; [`wrapper`](progression.py#L173) [`handler`](wallet.py#L216) [`h_chest_claim`](server.py#L4805) |
| `GET /city` | session Bearer | — | — | —; [`h_city`](city_war.py#L1201) |
| `POST /city/crew_move` | session Bearer | `cancel` (validated by handler); `city` (default `''`); `go` (validated by handler) | `city`, `move`, `moved`, `ok` | `bad_city`, `crew_moved`, `crew_small`, `no_crew`, `no_vote`, `not_leader`, `not_now`, `same_city`, `too_uneven`, `you_moved`; [`wrapper`](progression.py#L173) [`h_crew_move`](city_war.py#L1123) [`place`](city_war.py#L235) [`_dev`](city_war.py#L230) |
| `POST /city/crew_move/yes` | session Bearer | `no` (validated by handler) | `move`, `ok` | `no_vote`, `you_moved`; [`wrapper`](progression.py#L173) [`h_crew_move_yes`](city_war.py#L1184) [`place`](city_war.py#L235) [`_dev`](city_war.py#L230) |
| `POST /city/donate` | session Bearer | `amount` (validated by handler) | `balance`, `ok`, `treasury` | `bad_amount`; [`wrapper`](progression.py#L173) [`h_donate`](city_war.py#L1224) [`place`](city_war.py#L235) [`_dev`](city_war.py#L230) |
| `POST /city/friend` | session Bearer | `name` (default `''`) | `city`, `ok`, `same` | `friend_refused`, `no_player`, `not_yourself`; [`wrapper`](progression.py#L173) [`h_join_friend`](city_war.py#L1255) [`place`](city_war.py#L235) [`_dev`](city_war.py#L230) |
| `POST /city/hello` | session Bearer | — | — | —; [`wrapper`](progression.py#L173) [`h_hello`](city_war.py#L1207) [`place`](city_war.py#L235) [`_dev`](city_war.py#L230) |
| `POST /city/lore` | session Bearer | — | `ok` | —; [`wrapper`](progression.py#L173) [`h_lore`](city_war.py#L1213) |
| `GET /cosmetic/mesh` | session Bearer | `body` (validated by handler); `ids` (validated by handler) | `body`, `meshes`, `ok` | —; [`h_cos_mesh`](server.py#L6909) [`_virtual`](server.py#L6861) |
| `POST /crawler/start` | session Bearer | `anchor` (default `''`) | — | `gone`, `knocked_out`, `no_anchor`; [`wrapper`](progression.py#L173) [`h_start`](loot.py#L168) |
| `POST /crawler/strike` | session Bearer | `action_id` (default `''`); `id` (validated by handler); `tap_ms` (validated by handler) | — | `bad_timing`; [`wrapper`](progression.py#L173) [`handler`](wallet.py#L216) [`h_strike`](loot.py#L198) |
| `GET /crew` | session Bearer | — | `cost`, `crew`, `ok`, `top` | —; [`h_crew`](server.py#L1450) |
| `POST /crew/color` | session Bearer | `color` (validated by handler) | `color`, `ok` | `bad_color`, `not_owner`; [`wrapper`](progression.py#L173) [`w`](server.py#L7825) [`h_crew_color`](server.py#L4978) |
| `POST /crew/create` | session Bearer | `name` (default `''`); `tag` (default `''`) | `crew`, `ok` | `bad_name`, `bad_tag`, `in_crew`, `name_taken`; [`wrapper`](progression.py#L173) [`w`](server.py#L7825) [`h_crew_create`](server.py#L1456) |
| `POST /crew/join` | session Bearer | `name` (default `''`) | `crew`, `ok` | `crew_full`, `crew_not_found`, `in_crew`; [`wrapper`](progression.py#L173) [`w`](server.py#L7825) [`h_crew_join`](server.py#L1475) |
| `POST /crew/leave` | session Bearer | — | `ok` | —; [`wrapper`](progression.py#L173) [`w`](server.py#L7825) [`h_crew_leave`](server.py#L1489) |
| `GET /crew/territory` | session Bearer | — | `bonus`, `ok`, `veins`, `week` | —; [`h_territory`](server.py#L2406) |
| `GET /cup` | session Bearer | `id` (validated by handler) | `cup`, `ok` | `no_cup`; [`h_cup`](competition.py#L526) |
| `POST /cup/create` | session Bearer | `game` (default `''`); `name` (default `''`); `open` (default `True`); `preset` (validated by handler); `size` (validated by handler) | `cup`, `ok` | `bad_game`, `bad_preset`, `bad_size`, `not_officer`; [`wrapper`](progression.py#L173) [`h_cup_create`](competition.py#L414) |
| `POST /cup/join` | session Bearer | `id` (validated by handler) | `cup`, `ok` | `crew_only`, `full`, `no_cup`; [`wrapper`](progression.py#L173) [`h_cup_join`](competition.py#L436) |
| `POST /cup/start` | session Bearer | `id` (validated by handler) | `cup`, `ok` | `no_cup`, `too_few`; [`wrapper`](progression.py#L173) [`h_cup_start`](competition.py#L472) |
| `GET /cups` | session Bearer | — | `cups`, `ok`, `presets` | —; [`h_cups`](competition.py#L518) |
| `GET /deeds` | session Bearer | — | `newcomer`, `ok`, `reputation` | —; [`h_deeds`](deeds.py#L97) |
| `POST /deeds/escort` | session Bearer | `name` (default `''`) | `ok`, `reputation`, `thanked` | `not_counted`, `not_newcomer`, `not_together`, `player_not_found`; [`wrapper`](progression.py#L173) [`h_escort`](deeds.py#L83) |
| `GET /diary` | session Bearer | — | `entries`, `ok`, `shared`, `timeline` | —; [`h_diary`](social.py#L195) |
| `POST /diary` | session Bearer | `mood` (default `''`); `text` (default `''`) | `entry`, `ok` | `empty`; [`wrapper`](progression.py#L173) [`h_diary_write`](social.py#L210) |
| `POST /diary/delete` | session Bearer | `id` (validated by handler) | `ok` | `no_entry`; [`wrapper`](progression.py#L173) [`h_diary_delete`](social.py#L224) |
| `GET /diary/feedback` | session Bearer | — | `ok`, `sent` | —; [`h_feedback_mine`](social.py#L264) |
| `POST /diary/feedback` | session Bearer | `copy_hash` (default `''`); `ids` (validated by handler) | `already`, `copy_hash`, `ok`, `shared` | `copy_changed`; [`wrapper`](progression.py#L173) [`h_feedback`](social.py#L250) |
| `POST /diary/feedback/preview` | session Bearer | `ids` (validated by handler) | `copy`, `copy_hash`, `from`, `ok` | —; [`wrapper`](progression.py#L173) [`h_feedback_preview`](social.py#L245) |
| `POST /duels/cheer` | session Bearer | `id` (validated by handler) | `cheers`, `ok` | `cheered`, `no_match`, `own_duel`; [`wrapper`](progression.py#L173) [`h_cheer`](server.py#L5051) |
| `GET /duels/live` | session Bearer | — | `duels`, `ok` | —; [`h_duels_live_x`](server.py#L5080) [`h_duels_live`](server.py#L2867) |
| `POST /duels/react` | session Bearer | `emote` (validated by handler); `id` (validated by handler) | `ok` | `bad_reaction`; [`wrapper`](progression.py#L173) [`h_duel_react`](server.py#L2893) |
| `GET /duels/replay` | session Bearer | `id` (validated by handler) | `challenge`, `game`, `id`, `ok`, `reactions`, `result`, `sides`, `stake`, `state` | `no_match`, `still_live`; [`h_duel_replay_x`](server.py#L5068) [`h_duel_replay`](server.py#L4202) [`h_duel_replay`](server.py#L2878) |
| `GET /economy` | public | — | `burned`, `circulating`, `house_net`, `in_escrow`, `in_tournament_pots`, `ledger_check`, `minted`, `ok`, `players` | —; [`h_economy`](server.py#L4352) [`h_economy`](server.py#L876) |
| `POST /emote` | session Bearer | `emote` (default `''`, validated by handler) | `ok` | `bad_emote`, `slow_mode`; [`wrapper`](progression.py#L173) [`h_emote_live`](server.py#L7797) [`h_emote`](server.py#L2906) |
| `GET /expedition` | session Bearer | — | `cost`, `deepest`, `expedition`, `ok` | —; [`h_expedition`](server.py#L2942) |
| `POST /expedition/descend` | session Bearer | `route` (validated by handler) | `challenge`, `cleared`, `expedition`, `floor`, `haul`, `hp`, `hp_max`, `offset`, `oil`, `oil_per_strike`, `ok`, `ore`, `speed`, `tier`, `zone_center`, `zone_width` | `bad_route`, `vein_first`; [`wrapper`](progression.py#L173) [`h_descend`](branches.py#L62) [`w`](town_world.py#L392) [`exp_view`](branches.py#L48) [`exp_floor`](branches.py#L39) [`w`](town_collect.py#L140) [`exp_view`](server.py#L2935) [`exp_floor`](server.py#L2927) [`w`](town_life.py#L297) [`_on_descend`](town_collect.py#L233) [`w`](server.py#L7090) [`h_exp_descend`](server.py#L2993) |
| `POST /expedition/exit` | session Bearer | — | — | `no_expedition`; [`wrapper`](progression.py#L173) [`h_exp_exit`](server.py#L3019) |
| `POST /expedition/start` | session Bearer | `hollow` (validated by handler) | `expedition`, `ok` | `in_expedition`, `sealed`, `too_tired`; [`wrapper`](progression.py#L173) [`w`](town_world.py#L379) [`h_exp_start`](server.py#L3889) [`h_exp_start`](server.py#L2945) |
| `POST /expedition/strike` | session Bearer | `action_id` (default `''`); `tap_ms` (validated by handler) | — | `bad_timing`, `no_vein`, `too_fast`; [`wrapper`](progression.py#L173) [`handler`](wallet.py#L216) [`w`](town_life.py#L297) [`w`](server.py#L7090) [`h_exp_strike`](server.py#L3898) [`h_exp_strike`](server.py#L2956) |
| `GET /fault` | session Bearer | — | — | —; [`h_fault`](fault.py#L85) |
| `POST /fault/extract` | session Bearer | `action_id` (default `''`) | `fault`, `ok`, `ore`, `ore_inv`, `xp`, `xp_gain` | `nothing_loose`; [`wrapper`](progression.py#L173) [`handler`](wallet.py#L216) [`h_extract`](fault.py#L133) |
| `POST /fault/pocket` | session Bearer | `action_id` (default `''`) | `already`, `by`, `fault`, `gems`, `got`, `ok`, `opened`, `ore` | `no_pocket`; [`wrapper`](progression.py#L173) [`handler`](wallet.py#L216) [`h_pocket`](fault.py#L159) |
| `POST /fault/shore` | session Bearer | `action_id` (default `''`) | `fault`, `ok` | `settling`, `steady`; [`wrapper`](progression.py#L173) [`handler`](wallet.py#L216) [`h_shore`](fault.py#L147) |
| `POST /fault/strike` | session Bearer | `action_id` (default `''`); `face` (default `''`); `x` (validated by handler); `y` (validated by handler) | — | `bad_cell`, `bad_face`, `extract_first`, `settling`, `too_fast`; [`wrapper`](progression.py#L173) [`handler`](wallet.py#L216) [`h_strike`](fault.py#L89) |
| `GET /fight` | session Bearer | — | — | —; [`h_fight`](combat.py#L294) |
| `POST /fight/act` | session Bearer | `action` (default `''`) | — | `already_countered`, `bad_action`, `not_fighting`, `too_fast`; [`wrapper`](progression.py#L173) [`h_act`](combat.py#L298) |
| `POST /fight/bag` | session Bearer | — | — | `no_bag`; [`wrapper`](progression.py#L173) [`h_bag`](combat.py#L400) |
| `POST /fight/eat` | session Bearer | `fish` (default `''`); `from` (default `'pocket'`) | — | `empty_pocket`, `knocked_out`, `no_fish`, `rummaging`; [`wrapper`](progression.py#L173) [`h_eat`](combat.py#L323) |
| `POST /fight/pocket` | session Bearer | `fish` (default `''`) | — | `in_fight`, `no_fish`; [`wrapper`](progression.py#L173) [`h_pocket`](combat.py#L351) |
| `POST /fight/practice/start` | session Bearer | — | — | `knocked_out`; [`wrapper`](progression.py#L173) [`h_practice_start`](combat.py#L414) |
| `POST /fight/practice/strike` | session Bearer | `action_id` (default `''`); `id` (validated by handler); `tap_ms` (validated by handler) | — | `bad_timing`; [`wrapper`](progression.py#L173) [`handler`](wallet.py#L216) [`h_practice_strike`](combat.py#L435) |
| `POST /fight/revive` | session Bearer | `username` (default `''`) | `ok`, `revived` | `no_player`, `not_down`, `not_here`; [`wrapper`](progression.py#L173) [`h_revive`](combat.py#L369) |
| `POST /fish/cast` | session Bearer | `spot` (default `'lake'`, validated by handler) | `bite_ms`, `ok`, `spot`, `window_ms` | `bad_spot`, `fish_tired`, `no_ferry`, `review_hold`; [`wrapper`](progression.py#L173) [`w`](town_world.py#L267) [`w`](server.py#L7090) [`h_spot`](town_world.py#L255) [`h_fish_cast`](server.py#L3859) [`h_fish_cast`](server.py#L3033) |
| `POST /fish/reel` | session Bearer | `action_id` (default `''`); `tap_ms` (validated by handler) | `caught`, `fish`, `ok`, `rarity`, `reaction_ms`, `record`, `size_cm`, `why`, `xp` | `bad_timing`, `no_cast`; [`wrapper`](progression.py#L173) [`handler`](wallet.py#L216) [`w`](town_world.py#L278) [`w`](town_collect.py#L140) [`w`](town_life.py#L297) [`_on_fish`](town_collect.py#L205) [`w`](server.py#L7090) [`h_fish_reel_x`](server.py#L5173) [`h_fish_reel`](server.py#L3867) [`h_fish_reel`](server.py#L3040) |
| `POST /flowers/table/leave` | session Bearer | — | `mine`, `ok`, `tables` | —; [`wrapper`](progression.py#L173) [`h_leave`](competition.py#L589) [`h_tables`](competition.py#L565) |
| `POST /flowers/table/sit` | session Bearer | `seat` (validated by handler); `table` (validated by handler) | `mine`, `ok`, `tables` | `no_table`, `seat_taken`; [`wrapper`](progression.py#L173) [`h_sit`](competition.py#L570) [`h_tables`](competition.py#L565) |
| `GET /flowers/tables` | session Bearer | — | `mine`, `ok`, `tables` | —; [`h_tables`](competition.py#L565) |
| `GET /foreman` | session Bearer | — | — | —; [`h_foreman`](economy.py#L32) |
| `POST /foreman/sell` | session Bearer | `action_id` (default `''`); `emblems` (validated by handler); `ore` (default `''`) | — | `bad_ore`, `foreman_full`, `not_enough_ore`, `too_new`; [`wrapper`](progression.py#L173) [`handler`](wallet.py#L216) [`h_foreman_sell`](economy.py#L36) |
| `POST /forge` | session Bearer | `recipe` (validated by handler) | `ok`, `profile` | `bad_recipe`, `insufficient_emblems`, `renting`; [`wrapper`](progression.py#L173) [`w`](town_collect.py#L140) [`w`](town_life.py#L297) [`h`](town_collect.py#L157) [`w`](server.py#L7090) [`h_forge`](server.py#L4225) [`h_forge`](server.py#L980) |
| `POST /friend/request` | session Bearer | `username` (default `''`) | `ok` | `already_friends`, `already_pending`, `player_not_found`, `too_many_requests`; [`wrapper`](progression.py#L173) [`w`](player_bots.py#L1196) [`h_friend_request`](server.py#L4320) [`h_friend_request`](server.py#L1561) |
| `POST /friend/respond` | session Bearer | `accept` (validated by handler); `id` (validated by handler) | `ok` | `not_found`; [`wrapper`](progression.py#L173) [`h_friend_respond`](server.py#L1573) |
| `GET /friends` | session Bearer | — | `friends`, `ok`, `pending` | —; [`h_friends`](social.py#L284) [`h_friends_live`](server.py#L7808) [`h_friends`](server.py#L3316) [`h_friends`](server.py#L1549) |
| `GET /games` | session Bearer | — | `gotd`, `luck`, `ok`, `skill` | —; [`h_games`](server.py#L5538) |
| `POST /gear/name` | session Bearer | `name` (default `''`); `slot` (validated by handler) | `ok`, `profile` | `bad_name`, `no_gear`; [`wrapper`](progression.py#L173) [`h_gear_name`](server.py#L4913) |
| `POST /ghost/start` | session Bearer | `game` (validated by handler); `username` (default `''`) | `challenge`, `ghost`, `id`, `ok` | `no_ghost`; [`wrapper`](progression.py#L173) [`w`](server.py#L4035) [`w`](server.py#L4009) [`h_ghost_start`](server.py#L2633) |
| `POST /ghost/submit` | session Bearer | `id` (validated by handler); `result` (direct access, validated by handler) | `detail`, `ghost_name`, `ghost_score`, `ok`, `score`, `won` | —; [`wrapper`](progression.py#L173) [`w`](town_collect.py#L140) [`w`](town_life.py#L297) [`h`](town_collect.py#L157) [`w`](server.py#L7090) [`w`](server.py#L4058) [`h_ghost_submit`](server.py#L2647) |
| `GET /ghosts` | session Bearer | `game` (validated by handler) | `game`, `ghosts`, `ok` | `bad_game`; [`h_ghosts`](server.py#L2616) |
| `POST /gift` | session Bearer | `id` (validated by handler); `ore` (default `''`); `qty` (validated by handler); `username` (direct access, validated by handler) | `left_today`, `ok`, `ore_inv` | `bad_gift`, `friends_only`, `gift_full`, `gift_limit`, `not_enough`, `war_day`; [`wrapper`](progression.py#L173) [`w`](city_war.py#L1289) [`h_gift`](server.py#L4952) |
| `GET /goal` | session Bearer | — | — | —; [`h_goal`](loop.py#L289) |
| `POST /goal/pin` | session Bearer | `id` (default `''`) | — | `no_goal`; [`wrapper`](progression.py#L173) [`h_goal_pin`](loop.py#L299) [`h_goal`](loop.py#L289) |
| `POST /goal/suggest/dismiss` | session Bearer | — | `ok` | —; [`wrapper`](progression.py#L173) [`h_suggest_dismiss`](loop.py#L308) |
| `GET /health` | public | — | `ok`, `service`, `storage`, `uptime`, `version` | —; [`h_health`](testmode.py#L119) [`h_health`](server.py#L6312) |
| `POST /heartbeat` | session Bearer | — | `ok`, `online`, `players`, `server_time` | —; [`wrapper`](progression.py#L173) [`h_heartbeat`](server.py#L860) |
| `GET /koth` | session Bearer | — | `keep`, `ok`, `thrones` | —; [`h_koth`](server.py#L2715) |
| `POST /koth/challenge` | session Bearer | `game` (validated by handler) | `challenge`, `id`, `ok`, `throne` | `already_king`, `bad_game`; [`wrapper`](progression.py#L173) [`w`](server.py#L4044) [`_koth_guarded`](server.py#L4193) [`w`](server.py#L4044) [`w`](server.py#L4009) [`h_koth_challenge`](server.py#L2718) |
| `POST /koth/submit` | session Bearer | `id` (validated by handler); `result` (direct access, validated by handler) | `crowned`, `detail`, `ok`, `score`, `throne` | —; [`wrapper`](progression.py#L173) [`w`](town_collect.py#L140) [`w`](town_life.py#L297) [`h`](town_collect.py#L157) [`w`](server.py#L7090) [`w`](server.py#L4058) [`h_koth_submit`](server.py#L2734) |
| `GET /leaderboard` | optional Bearer | `board` (default `['miners']`, validated by handler) | `board`, `me`, `ok`, `top`, `value_name`, `week` | `bad_board`; [`h_leaderboard`](server.py#L4356) [`h_leaderboard`](server.py#L1584) |
| `GET /league` | session Bearer | — | `me`, `ok`, `rules`, `season`, `titles`, `top` | —; [`h_league`](competition.py#L664) |
| `GET /ledger` | session Bearer | `limit` (default `['40']`) | `balance`, `entries`, `ok` | —; [`h_ledger`](server.py#L865) |
| `POST /live/leave` | session Bearer | — | `ok` | —; [`wrapper`](progression.py#L173) [`h_live_leave`](server.py#L7591) |
| `POST /live/poll` | session Bearer | `a` (default `''`, direct access); `msgs` (validated by handler); `w` (validated by handler); `x` (validated by handler); `z` (validated by handler) | `ok`, `ticks`, `w`, `ws` | `live_full`, `world_full`; [`wrapper`](progression.py#L173) [`h_live_poll`](server.py#L7575) [`live_join`](server.py#L7361) [`_live_place`](city_war.py#L1305) [`_live_place`](server.py#L7401) |
| `GET /loop/awards` | session Bearer | `since` (validated by handler) | `awards`, `now`, `ok` | —; [`h_awards`](loop.py#L215) |
| `GET /loop/hints` | session Bearer | — | `hints`, `ok` | —; [`h_hints`](loop.py#L86) |
| `GET /loop/resume` | session Bearer | — | — | —; [`h_resume`](loop.py#L343) |
| `GET /loop/run` | session Bearer | — | `hint`, `ok`, `run` | —; [`h_run`](loop.py#L176) |
| `POST /loop/run/claim` | session Bearer | `run_id` (validated by handler) | `got`, `ok`, `replayed`, `run`, `took`, `xp` | `no_run`, `not_finished`; [`wrapper`](progression.py#L173) [`h_run_claim`](loop.py#L194) |
| `POST /loop/run/start` | session Bearer | — | `already`, `hint`, `ok`, `run` | `claim_first`; [`wrapper`](progression.py#L173) [`h_run_start`](loop.py#L181) |
| `GET /loop/timing` | session Bearer | — | `ok`, `timing` | —; [`h_timing_get`](loop.py#L380) |
| `POST /loop/timing` | session Bearer | `device` (default `''`); `kind` (default `''`); `ms` (validated by handler); `queue_ms` (validated by handler) | `ok` | `bad_kind`, `bad_ms`; [`wrapper`](progression.py#L173) [`h_timing`](loop.py#L351) |
| `POST /loop/where` | session Bearer | `place` (default `''`) | `kept`, `ok` | —; [`wrapper`](progression.py#L173) [`h_where`](loop.py#L317) |
| `POST /loot/claim` | session Bearer | `chest` (default `''`) | `chest`, `gems`, `items`, `ok`, `ore`, `pity`, `rare` | `already_claimed`, `no_chest`; [`wrapper`](progression.py#L173) [`h_claim`](loot.py#L150) |
| `GET /luck/cavein` | session Bearer | — | `game`, `ok` | —; [`h_cave_state`](server.py#L1394) |
| `POST /luck/cavein/cashout` | session Bearer | — | — | `no_cavein`, `open_one_first`; [`wrapper`](progression.py#L173) [`h_cave_cashout2`](server.py#L5698) |
| `POST /luck/cavein/reveal` | session Bearer | `cell` (validated by handler) | — | `bad_cell`, `no_cavein`; [`wrapper`](progression.py#L173) [`h_cave_reveal2`](server.py#L5674) |
| `POST /luck/cavein/start` | session Bearer | `bet` (validated by handler); `caves` (validated by handler); `confirm_eligible` (validated by handler); `currency` (default `'emblems'`); `fund` (default `'fresh'`); `ore` (default `'coal'`) | `bet`, `cur`, `eligible`, `fresh`, `kind` | `bad_bet`, `bad_caves`, `bad_fund`, `bad_ore`, `choose_funds`, `confirm_eligible`, `finish_cavein`, `not_enough`; [`wrapper`](progression.py#L173) [`h_cave_start2`](server.py#L5648) [`stake_of`](wallet.py#L294) [`stake_of`](server.py#L5566) [`_split`](wallet.py#L267) |
| `POST /luck/chests/double` | session Bearer | — | — | `no_chests`; [`wrapper`](progression.py#L173) [`h_chests_double`](server.py#L5860) |
| `POST /luck/chests/start` | session Bearer | `bet` (validated by handler); `confirm_eligible` (validated by handler); `currency` (default `'emblems'`); `fund` (default `'fresh'`); `ore` (default `'coal'`); `pick` (validated by handler) | `bet`, `cur`, `eligible`, `fresh`, `kind` | `bad_bet`, `bad_fund`, `bad_ore`, `bad_pick`, `choose_funds`, `confirm_eligible`, `finish_chests`, `not_enough`; [`wrapper`](progression.py#L173) [`h_chests_start`](server.py#L5835) [`stake_of`](wallet.py#L294) [`stake_of`](server.py#L5566) [`_split`](wallet.py#L267) |
| `POST /luck/chests/take` | session Bearer | — | — | `no_chests`; [`wrapper`](progression.py#L173) [`h_chests_take`](server.py#L5883) |
| `POST /luck/dice` | session Bearer | `bet` (validated by handler); `confirm_eligible` (validated by handler); `currency` (default `'emblems'`); `fund` (default `'fresh'`); `ore` (default `'coal'`); `target` (validated by handler) | `bet`, `cur`, `eligible`, `fresh`, `kind` | `bad_bet`, `bad_fund`, `bad_ore`, `bad_target`, `choose_funds`, `confirm_eligible`, `not_enough`; [`wrapper`](progression.py#L173) [`h_dice2`](server.py#L5634) [`stake_of`](wallet.py#L294) [`stake_of`](server.py#L5566) [`_split`](wallet.py#L267) |
| `POST /luck/drop` | session Bearer | `bet` (validated by handler); `confirm_eligible` (validated by handler); `currency` (default `'emblems'`); `fund` (default `'fresh'`); `ore` (default `'coal'`); `risk` (default `'medium'`) | `bet`, `cur`, `eligible`, `fresh`, `kind` | `bad_bet`, `bad_fund`, `bad_ore`, `bad_risk`, `choose_funds`, `confirm_eligible`, `not_enough`; [`wrapper`](progression.py#L173) [`h_drop`](server.py#L5813) [`stake_of`](wallet.py#L294) [`stake_of`](server.py#L5566) [`_split`](wallet.py#L267) |
| `GET /luck/fair` | session Bearer | — | `fair`, `house_edge`, `max_bet`, `min_bet`, `ok` | —; [`h_fair`](server.py#L1279) |
| `POST /luck/flip` | session Bearer | `bet` (validated by handler); `confirm_eligible` (validated by handler); `currency` (default `'emblems'`); `fund` (default `'fresh'`); `ore` (default `'coal'`); `pick` (validated by handler) | `bet`, `cur`, `eligible`, `fresh`, `kind` | `bad_bet`, `bad_fund`, `bad_ore`, `bad_pick`, `choose_funds`, `confirm_eligible`, `not_enough`; [`wrapper`](progression.py#L173) [`h_flip2`](server.py#L5621) [`stake_of`](wallet.py#L294) [`stake_of`](server.py#L5566) [`_split`](wallet.py#L267) |
| `GET /luck/flowers` | session Bearer | — | `fair`, `fpoker`, `hotcold`, `house_edge`, `max_bet`, `min_bet`, `ok`, `ore_max_bet` | —; [`h_flowers_info`](server.py#L6647) |
| `POST /luck/fpoker` | session Bearer | `action_id` (default `''`); `bet` (validated by handler); `confirm_eligible` (validated by handler); `currency` (default `'emblems'`); `expect_ver` (validated by handler); `fund` (default `'fresh'`); `ore` (default `'coal'`) | `bet`, `cur`, `eligible`, `fresh`, `kind` | `bad_bet`, `bad_fund`, `bad_ore`, `choose_funds`, `confirm_eligible`, `not_enough`, `stale_wallet`; [`wrapper`](progression.py#L173) [`h`](competition.py#L599) [`handler`](wallet.py#L382) [`h_fpoker`](server.py#L6631) [`stake_of`](wallet.py#L294) [`stake_of`](server.py#L5566) [`_split`](wallet.py#L267) |
| `GET /luck/highlow` | session Bearer | — | `game`, `ok` | —; [`h_hl_state`](server.py#L5790) |
| `POST /luck/highlow/cashout` | session Bearer | — | — | `guess_first`, `no_highlow`; [`wrapper`](progression.py#L173) [`h_hl_cashout`](server.py#L5776) |
| `POST /luck/highlow/guess` | session Bearer | `guess` (validated by handler) | — | `bad_guess`, `no_highlow`; [`wrapper`](progression.py#L173) [`h_hl_guess`](server.py#L5744) |
| `POST /luck/highlow/start` | session Bearer | `bet` (validated by handler); `confirm_eligible` (validated by handler); `currency` (default `'emblems'`); `fund` (default `'fresh'`); `ore` (default `'coal'`) | `bet`, `cur`, `eligible`, `fresh`, `kind` | `bad_bet`, `bad_fund`, `bad_ore`, `choose_funds`, `confirm_eligible`, `finish_highlow`, `not_enough`; [`wrapper`](progression.py#L173) [`h_hl_start`](server.py#L5733) [`stake_of`](wallet.py#L294) [`stake_of`](server.py#L5566) [`_split`](wallet.py#L267) |
| `POST /luck/hotcold` | session Bearer | `action_id` (default `''`); `bet` (validated by handler); `confirm_eligible` (validated by handler); `currency` (default `'emblems'`); `expect_ver` (validated by handler); `fund` (default `'fresh'`); `ore` (default `'coal'`); `pick` (validated by handler) | `bet`, `cur`, `eligible`, `fresh`, `kind` | `bad_bet`, `bad_fund`, `bad_ore`, `bad_pick`, `choose_funds`, `confirm_eligible`, `not_enough`, `stale_wallet`; [`wrapper`](progression.py#L173) [`h`](competition.py#L599) [`handler`](wallet.py#L382) [`h_hotcold`](server.py#L6616) [`stake_of`](wallet.py#L294) [`stake_of`](server.py#L5566) [`_split`](wallet.py#L267) |
| `GET /luck/info` | session Bearer | — | `cards`, `chests`, `chests_open`, `double`, `drop`, `drop_probs`, `fair`, `free_spin_ready`, `free_wheel`, `gotd_luck`, `highlow`, `house_edge`, `max_bet`, `min_bet`, `ok`, `ore_max_bet`, `wheel` | —; [`h_luck_info`](economy.py#L112) [`h_luck_info`](server.py#L5940) |
| `POST /luck/seed` | session Bearer | `client_seed` (validated by handler) | `fair`, `ok`, `revealed` | `bad_seed`, `finish_cavein`, `finish_run`; [`wrapper`](progression.py#L173) [`h_fair_seed`](server.py#L5953) [`h_fair_seed`](server.py#L1282) |
| `POST /luck/wheel` | session Bearer | `bet` (validated by handler); `confirm_eligible` (validated by handler); `currency` (default `'emblems'`); `fund` (default `'fresh'`); `ore` (default `'coal'`) | `bet`, `cur`, `eligible`, `fresh`, `kind` | `bad_bet`, `bad_fund`, `bad_ore`, `choose_funds`, `confirm_eligible`, `not_enough`; [`wrapper`](progression.py#L173) [`h_wheel`](server.py#L5909) [`stake_of`](wallet.py#L294) [`stake_of`](server.py#L5566) [`_split`](wallet.py#L267) |
| `POST /luck/wheel/free` | session Bearer | — | `free_layout`, `nonce`, `ok`, `ore_inv`, `prize`, `segment`, `server_hash` | `spun`; [`wrapper`](progression.py#L173) [`h_wheel_free`](server.py#L5921) |
| `GET /market` | session Bearer | — | `fee`, `listings`, `ok` | —; [`h_market_w`](server.py#L7185) [`h_market`](server.py#L3136) |
| `POST /market/buy` | session Bearer | `id` (validated by handler); `username` (direct access, validated by handler) | `balance`, `ok` | `gone`, `insufficient_emblems`, `own_listing`, `satchels_full`, `war_day`; [`wrapper`](progression.py#L173) [`w`](economy.py#L151) [`w`](city_war.py#L1289) [`h_market_buy`](server.py#L4158) [`h_market_buy`](server.py#L3154) |
| `POST /market/cancel` | session Bearer | `id` (validated by handler) | `ok` | `gone`; [`wrapper`](progression.py#L173) [`h_market_cancel`](server.py#L3171) |
| `POST /market/sell` | session Bearer | `action_id` (default `''`); `item` (default `''`); `kind` (default `''`); `price` (validated by handler); `qty` (validated by handler) | `listing`, `ok` | `bad_listing`, `too_many`; [`wrapper`](progression.py#L173) [`handler`](wallet.py#L216) [`h_market_sell_w`](server.py#L7196) [`h_market_sell`](server.py#L4153) [`h_market_sell`](server.py#L3141) |
| `GET /me` | session Bearer | — | `ok`, `profile` | —; [`me`](owner_tools.py#L63) [`h_me`](mod_tools.py#L366) [`h_me`](town_life.py#L156) [`h_me_live`](server.py#L7817) [`h_me`](server.py#L4833) [`h_me`](server.py#L2299) [`h_me`](server.py#L857) |
| `POST /me/flags` | session Bearer | `tutorial` (direct access) | `ok`, `tutorial` | —; [`wrapper`](progression.py#L173) [`h_flags`](server.py#L2307) |
| `POST /me/onboard` | session Bearer | `arrived` (default `''`); `cancel` (validated by handler); `choice` (default `''`); `reset` (validated by handler) | `error`, `message`, `ok`, `onboard`, `tutorial` | —; [`wrapper`](progression.py#L173) [`h_onboard`](onboarding.py#L38) [`counts`](onboarding.py#L31) |
| `POST /mentor` | session Bearer | `username` (default `''`) | `mentor`, `ok` | `mentor_too_new`, `player_not_found`, `too_experienced`; [`wrapper`](progression.py#L173) [`h_mentor`](server.py#L2329) |
| `GET /merchant` | session Bearer | — | `merchant`, `ok` | —; [`h_merchant`](server.py#L5115) |
| `POST /merchant/buy` | session Bearer | — | `ok`, `profile` | `not_enough`, `not_here`, `owned`; [`wrapper`](progression.py#L173) [`h_merchant_buy`](server.py#L5119) |
| `POST /mine/start` | session Bearer | `tier` (validated by handler) | `challenge`, `expires_in`, `id`, `ok` | `bad_tier`, `vein_locked`; [`wrapper`](progression.py#L173) [`h_mine_start`](server.py#L2419) [`h_mine_start`](server.py#L893) |
| `POST /mine/steady` | session Bearer | `action` (default `''`); `id` (default `''`); `sid` (default `''`); `tier` (validated by handler) | — | `bad_action`, `bad_check`, `bad_tier`, `locked`, `no_check`, `no_pickaxe`, `not_on`, `steady_elsewhere`, `too_late`; [`wrapper`](progression.py#L173) [`h_steady`](steady.py#L121) |
| `POST /mine/strike` | session Bearer | `action_id` (default `''`); `id` (validated by handler); `tap_ms` (validated by handler) | `balance`, `cleared`, `daily_mult`, `damage`, `emblems`, `gear`, `level`, `level_up`, `marker`, `ok`, `ore`, `ore_gained`, `ore_inv`, `quality`, `title`, `vein_hp`, `vein_max`, `xp` | `bad_timing`, `too_fast`, `too_slow`; [`wrapper`](progression.py#L173) [`handler`](wallet.py#L216) [`h_strike`](loop.py#L392) [`w`](steady.py#L188) [`w`](quests.py#L116) [`h_mine_strike`](city_war.py#L352) [`w`](town_collect.py#L140) [`w`](town_life.py#L331) [`_on_strike`](town_collect.py#L198) [`w`](town_life.py#L297) [`w`](server.py#L7090) [`h_mine_strike_w`](server.py#L7040) [`h_mine_strike`](server.py#L4667) [`h_mine_strike`](server.py#L3795) [`h_mine_strike`](server.py#L2427) [`h_mine_strike`](server.py#L912) |
| `GET /mine/vein` | session Bearer | `tier` (validated by handler) | — | —; [`h_vein`](loop.py#L251) |
| `GET /mine/veins` | session Bearer | — | `daily_mult`, `day_blocks`, `ok`, `veins` | —; [`h_veins`](server.py#L4765) [`h_veins`](server.py#L884) |
| `GET /mine/visit` | session Bearer | — | `last`, `ok`, `visit` | —; [`h_visit`](loop.py#L144) |
| `POST /mine/visit/end` | session Bearer | `visit_id` (validated by handler) | `ok`, `recap`, `replayed` | —; [`wrapper`](progression.py#L173) [`h_visit_end`](loop.py#L152) |
| `POST /mod/announce` | session Bearer | `minutes` (validated by handler); `text` (default `''`) | `announce`, `ok` | `empty`; [`wrapper`](progression.py#L173) [`h_announce`](mod_tools.py#L215) |
| `POST /mod/announce/clear` | session Bearer | — | `ok` | —; [`wrapper`](progression.py#L173) [`h_announce_clear`](mod_tools.py#L230) |
| `POST /mod/ban` | session Bearer | `length` (default `'1d'`); `name` (default `''`); `reason` (default `''`) | `banned`, `length`, `ok` | `no_player`, `reason_needed`; [`wrapper`](progression.py#L173) [`h_ban`](mod_tools.py#L180) [`_target`](mod_tools.py#L63) |
| `POST /mod/chat/delete` | session Bearer | `id` (default `''`) | `ok` | `no_message`; [`wrapper`](progression.py#L173) [`h_delete_chat`](mod_tools.py#L203) |
| `POST /mod/kick` | session Bearer | `name` (default `''`); `reason` (default `''`) | `ok` | `no_player`; [`wrapper`](progression.py#L173) [`h_kick`](mod_tools.py#L170) [`_target`](mod_tools.py#L63) |
| `GET /mod/log` | session Bearer | — | `log`, `ok` | —; [`h_log`](mod_tools.py#L262) |
| `GET /mod/lookup` | session Bearer | `name` (default `['']`) | `ok`, `player` | —; [`h_lookup`](mod_tools.py#L245) |
| `GET /mod/me` | session Bearer | — | `announce`, `ban_choices`, `mod`, `mute_choices`, `ok`, `open_reports` | —; [`h_mod_me`](mod_tools.py#L286) |
| `POST /mod/mute` | session Bearer | `length` (default `'1h'`); `name` (default `''`); `reason` (default `''`) | `length`, `muted`, `ok` | `no_player`; [`wrapper`](progression.py#L173) [`h_mute`](mod_tools.py#L152) [`_target`](mod_tools.py#L63) |
| `POST /mod/report/close` | session Bearer | `id` (default `''`); `note` (default `''`) | `ok` | `no_report`; [`wrapper`](progression.py#L173) [`h_report_close`](mod_tools.py#L274) |
| `GET /mod/reports` | session Bearer | `show` (default `['open']`) | `ok`, `reports` | —; [`h_reports`](mod_tools.py#L267) |
| `POST /mod/unban` | session Bearer | `name` (default `''`); `reason` (default `''`) | `ok` | `no_player`; [`wrapper`](progression.py#L173) [`h_unban`](mod_tools.py#L195) [`_target`](mod_tools.py#L63) |
| `POST /mod/unmute` | session Bearer | `name` (default `''`) | `ok` | `no_player`; [`wrapper`](progression.py#L173) [`h_unmute`](mod_tools.py#L162) [`_target`](mod_tools.py#L63) |
| `GET /museum` | session Bearer | — | `exhibits`, `ok` | —; [`h_museum`](livelihoods.py#L124) |
| `GET /network/stats` | public | — | — | —; [`h_network`](server.py#L4348) [`h_network`](server.py#L3312) |
| `POST /node/challenge` | session Bearer | `node_id` (validated by handler) | `expires_in`, `message`, `nonce`, `ok` | —; [`wrapper`](progression.py#L173) [`h_node_challenge`](server.py#L1936) |
| `POST /node/handshake` | session Bearer | `node_id` (validated by handler); `nonce` (default `''`); `sig` (default `''`) | `expires_in`, `interval`, `last_seq`, `node_token`, `ok`, `policy` | `bad_signature`, `challenge_expired`; [`wrapper`](progression.py#L173) [`h_node_handshake`](server.py#L1942) |
| `POST /node/heartbeat` | session Bearer | `mining` (validated by handler); `node_token` (default `''`); `seq` (validated by handler); `sig` (default `''`); `ts` (validated by handler); `tz` (validated by handler) | `counted`, `daily_cap`, `ok`, `policy`, `reason`, `units_this_hour`, `units_today` | `bad_signature`, `clock`, `node_session_expired`, `replayed`; [`wrapper`](progression.py#L173) [`w`](steady.py#L228) [`w`](town_life.py#L388) [`h_node_heartbeat`](server.py#L3337) [`h_node_heartbeat`](server.py#L1960) |
| `POST /node/register` | session Bearer | `label` (default `'Phone'`, default `existing.get('label', '')`); `pub` (default `''`); `tz` (validated by handler) | `new`, `node_id`, `ok` | `bad_key`, `node_taken`, `too_many_nodes`; [`wrapper`](progression.py#L173) [`h_node_register`](server.py#L4331) [`h_node_register`](server.py#L3327) [`h_node_register`](server.py#L1913) |
| `POST /node/remove` | session Bearer | `node_id` (default `''`) | `ok` | `unknown_node`; [`wrapper`](progression.py#L173) [`h_node_remove`](server.py#L2013) |
| `GET /node/status` | session Bearer | — | `daily_cap`, `interval`, `mint_policy`, `next_settlement_in`, `nodes`, `ok`, `payout_minutes`, `policy`, `rewards`, `total_earned`, `units_per_emblems`, `units_today` | —; [`h_node_status`](loop.py#L411) [`h_node_status`](server.py#L2023) |
| `GET /npc/recommend` | session Bearer | `need` (validated by handler) | `line`, `need`, `npc`, `ok`, `top` | —; [`h_recommend`](deeds.py#L120) |
| `GET /onboard/counts` | session Bearer | — | `counts`, `ok` | —; [`h_onboard_counts`](onboarding.py#L68) [`counts`](onboarding.py#L31) |
| `POST /owner/emblems` | session Bearer | `reason` (validated by handler); `username` (validated by handler) | — | `action_conflict`, `bad_action`, `bad_grant`, `bad_recipient`, `bad_username`, `cashout_guard`, `daily_limit`, `insufficient_emblems`, `not_found`, `note_required`, `save_pending`; [`grant`](owner_tools.py#L12) |
| `POST /pet` | session Bearer | `pet` (default `''`) | `ok`, `pet` | `not_earned`; [`wrapper`](progression.py#L173) [`h_pet`](server.py#L2277) |
| `GET /player` | session Bearer | `name` (default `['']`) | `ok`, `player` | `no_player`; [`h_player`](mod_tools.py#L381) [`h_player`](server.py#L7599) |
| `POST /practice/start` | session Bearer | `game` (validated by handler) | `challenge`, `id`, `ok` | —; [`wrapper`](progression.py#L173) [`h_practice_start`](server.py#L2587) [`h_practice_start`](server.py#L1051) |
| `POST /practice/submit` | session Bearer | `id` (validated by handler); `result` (direct access, validated by handler) | `best`, `bounties_claimed`, `detail`, `game`, `new_best`, `ok`, `score` | —; [`wrapper`](progression.py#L173) [`w`](town_collect.py#L140) [`w`](town_life.py#L362) [`h`](town_collect.py#L157) [`w`](town_life.py#L297) [`w`](server.py#L7090) [`h_practice_submit_x`](server.py#L5089) [`w`](server.py#L4058) [`h_practice_submit`](server.py#L2591) |
| `GET /prefs/popup` | session Bearer | — | `counts`, `mine`, `ok`, `styles` | —; [`h_popup`](prefs.py#L30) |
| `POST /prefs/popup` | session Bearer | `style` (default `''`) | `counts`, `mine`, `ok` | `bad_style`; [`wrapper`](progression.py#L173) [`h_popup_set`](prefs.py#L34) |
| `POST /profile/appearance` | session Bearer | `appearance` (validated by handler) | `appearance`, `ok` | `bad_appearance`, `not_owned`; [`wrapper`](progression.py#L173) [`w`](server.py#L7825) [`h_appearance`](server.py#L1398) |
| `POST /pvp/cancel` | session Bearer | `accept` (validated by handler); `action_id` (default `''`); `confirm_eligible` (validated by handler); `fund` (default `'fresh'`, validated by handler); `id` (validated by handler); `invite_id` (validated by handler); `stake` (validated by handler) | `eligible`, `fresh`, `ok` | `bad_fund`, `choose_funds`, `confirm_eligible`, `not_enough`, `not_queued`; [`wrapper`](progression.py#L173) [`handler`](wallet.py#L241) [`_duel_stake_of`](wallet.py#L189) [`_split`](wallet.py#L267) [`h_pvp_cancel`](server.py#L1100) |
| `POST /pvp/challenge` | session Bearer | `accept` (validated by handler); `action_id` (default `''`); `confirm_eligible` (validated by handler); `fund` (default `'fresh'`, validated by handler); `game` (validated by handler); `id` (validated by handler); `invite_id` (validated by handler); `stake` (validated by handler); `tile` (validated by handler); `username` (default `''`) | `eligible`, `fresh`, `invite_id`, `ok` | `bad_fund`, `choose_funds`, `confirm_eligible`, `not_enough`, `player_not_found`, `rules_free_play`, `too_many_invites`; [`wrapper`](progression.py#L173) [`handler`](wallet.py#L241) [`_duel_stake_of`](wallet.py#L189) [`_split`](wallet.py#L267) [`h`](deeds.py#L228) [`h_challenge`](duels.py#L87) [`h_pvp_challenge`](server.py#L4116) [`h_pvp_challenge`](server.py#L1109) |
| `POST /pvp/forfeit` | session Bearer | `match_id` (validated by handler) | `match`, `ok` | `no_match`, `spectator`; [`wrapper`](progression.py#L173) [`h`](competition.py#L165) [`h`](social.py#L181) [`h_pvp_forfeit`](server.py#L1180) |
| `POST /pvp/invite/cancel` | session Bearer | `invite_id` (validated by handler) | `ok` | `invite_gone`; [`wrapper`](progression.py#L173) [`h_invite_cancel`](duels.py#L146) |
| `POST /pvp/invite/edit` | session Bearer | `game` (validated by handler); `invite_id` (validated by handler); `stake` (validated by handler) | — | `invite_gone`; [`wrapper`](progression.py#L173) [`h_invite_edit`](duels.py#L115) [`_rechallenge`](duels.py#L107) [`_funds`](duels.py#L103) |
| `POST /pvp/play` | session Bearer | `match_id` (validated by handler) | `challenge`, `id`, `ok` | `already_played`, `duel_forfeited`, `no_match`, `spectator`; [`wrapper`](progression.py#L173) [`h`](competition.py#L165) [`h`](social.py#L181) [`w`](server.py#L7090) [`h_pvp_play_x`](server.py#L5042) [`w`](server.py#L4025) [`w`](server.py#L4009) [`h_pvp_play`](server.py#L1161) |
| `POST /pvp/queue` | session Bearer | `accept` (validated by handler); `action_id` (default `''`); `confirm_eligible` (validated by handler); `fund` (default `'fresh'`, validated by handler); `game` (default `''`, validated by handler); `id` (validated by handler); `invite_id` (validated by handler); `stake` (validated by handler) | `eligible`, `fresh`, `match`, `ok`, `status` | `bad_fund`, `choose_funds`, `confirm_eligible`, `not_enough`; [`wrapper`](progression.py#L173) [`handler`](wallet.py#L241) [`_duel_stake_of`](wallet.py#L189) [`_split`](wallet.py#L267) [`h_queue`](competition.py#L111) [`h_queue`](arena.py#L217) [`h_pvp_queue`](server.py#L4102) [`h_pvp_queue`](server.py#L1074) |
| `POST /pvp/rematch` | session Bearer | `accept` (validated by handler); `action_id` (default `''`); `confirm_eligible` (validated by handler); `fund` (default `'fresh'`, validated by handler); `id` (validated by handler); `invite_id` (validated by handler); `match_id` (validated by handler); `stake` (validated by handler) | `eligible`, `fresh` | `already`, `bad_fund`, `choose_funds`, `confirm_eligible`, `no_rematch`, `not_enough`; [`wrapper`](progression.py#L173) [`handler`](wallet.py#L241) [`_duel_stake_of`](wallet.py#L189) [`_split`](wallet.py#L267) [`h_rematch`](duels.py#L186) [`_rechallenge`](duels.py#L107) [`_funds`](duels.py#L103) |
| `POST /pvp/respond` | session Bearer | `accept` (validated by handler); `action_id` (default `''`); `confirm_eligible` (validated by handler); `confirm_raise` (validated by handler); `fund` (default `'fresh'`, validated by handler); `id` (validated by handler); `invite_id` (validated by handler); `stake` (validated by handler); `terms_hash` (validated by handler); `tile` (validated by handler) | `eligible`, `fresh`, `match`, `ok`, `status` | `bad_fund`, `choose_funds`, `confirm_eligible`, `confirm_raise`, `insufficient_emblems`, `invite_gone`, `not_enough`, `rules_free_play`, `terms_changed`; [`wrapper`](progression.py#L173) [`handler`](wallet.py#L241) [`_duel_stake_of`](wallet.py#L189) [`_split`](wallet.py#L267) [`h`](deeds.py#L246) [`h_respond`](duels.py#L157) [`h_pvp_respond`](server.py#L4125) [`h_pvp_respond`](server.py#L1125) |
| `GET /pvp/status` | session Bearer | — | `elo`, `invites`, `matches`, `ok`, `queue`, `rake`, `ranks`, `sent`, `stakes` | —; [`h`](deeds.py#L283) [`view`](duels.py#L398) [`h_pvp_status`](server.py#L1148) |
| `POST /pvp/submit` | session Bearer | `id` (validated by handler); `match_id` (validated by handler); `result` (direct access, validated by handler) | `detail`, `match`, `ok`, `score` | `no_match`, `spectator`; [`wrapper`](progression.py#L173) [`h`](competition.py#L165) [`h`](social.py#L181) [`w`](town_collect.py#L140) [`w`](town_life.py#L297) [`h`](town_collect.py#L157) [`w`](server.py#L7090) [`w`](server.py#L4058) [`h_pvp_submit`](server.py#L2604) [`h_pvp_submit`](server.py#L1191) |
| `GET /quests` | session Bearer | — | `ok`, `quests`, `resets_in` | —; [`h_quests`](server.py#L1030) |
| `POST /quests/claim` | session Bearer | `action_id` (default `''`); `quest_id` (validated by handler) | `balance`, `emblems`, `ok`, `ore`, `ore_amt` | `already_claimed`, `not_complete`, `not_found`; [`wrapper`](progression.py#L173) [`handler`](wallet.py#L216) [`h_claim`](server.py#L1034) |
| `GET /recipes` | public | — | `max_stars`, `ok`, `recipes`, `repair_rate` | —; [`h_recipes`](server.py#L970) |
| `POST /rent/cancel` | session Bearer | `id` (validated by handler) | `ok` | `gone`; [`wrapper`](progression.py#L173) [`h_rent_cancel`](server.py#L3252) |
| `POST /rent/offer` | session Bearer | `price` (validated by handler); `slot` (validated by handler) | `ok`, `rental` | `bad_price`, `broken`, `no_gear`; [`wrapper`](progression.py#L173) [`h_rent_offer`](server.py#L4165) [`h_rent_offer`](server.py#L3215) |
| `POST /rent/take` | session Bearer | `id` (validated by handler) | `ok`, `profile` | `already_renting`, `gone`, `insufficient_emblems`, `own_gear`; [`wrapper`](progression.py#L173) [`h_rent_take`](server.py#L4170) [`h_rent_take`](server.py#L3231) |
| `GET /rentals` | session Bearer | — | `fee`, `ok`, `rentals`, `returned` | —; [`h_rentals`](server.py#L3207) |
| `POST /repair` | session Bearer | `slot` (validated by handler) | `cost`, `ok`, `ore`, `profile` | `insufficient_emblems`, `no_gear`, `not_damaged`, `not_enough_ore`; [`wrapper`](progression.py#L173) [`w`](town_collect.py#L140) [`w`](town_life.py#L297) [`h`](town_collect.py#L157) [`h_repair`](server.py#L4529) |
| `POST /report` | session Bearer | `name` (default `''`); `note` (default `''`); `reason` (default `'other'`) | `already`, `ok` | `no_player`, `not_yourself`, `slow_mode`; [`wrapper`](progression.py#L173) [`h_report`](mod_tools.py#L294) [`_target`](mod_tools.py#L63) |
| `GET /rules` | session Bearer | — | `conflicts`, `free_only`, `ok`, `saved`, `tiles` | —; [`h_rules`](deeds.py#L197) |
| `POST /rules/delete` | session Bearer | `name` (validated by handler) | `ok`, `saved` | —; [`wrapper`](progression.py#L173) [`h_rules_delete`](deeds.py#L221) |
| `GET /rules/example` | session Bearer | `tiles` (validated by handler) | — | —; [`h_rules_example`](deeds.py#L202) |
| `POST /rules/save` | session Bearer | `name` (default `''`); `tiles` (validated by handler) | `ok`, `saved` | `no_tiles`, `too_many`; [`wrapper`](progression.py#L173) [`h_rules_save`](deeds.py#L207) |
| `GET /season` | session Bearer | — | `divisions`, `games`, `kit`, `kit_text`, `ok`, `season`, `widen_after` | —; [`h_season`](competition.py#L100) |
| `GET /series` | session Bearer | — | `invites`, `ok`, `series` | —; [`h_series_status`](server.py#L2839) |
| `POST /series/challenge` | session Bearer | `accept` (validated by handler); `action_id` (default `''`); `confirm_eligible` (validated by handler); `fund` (default `'fresh'`, validated by handler); `game` (validated by handler); `id` (validated by handler); `invite_id` (validated by handler); `stake` (validated by handler); `username` (default `''`) | `eligible`, `fresh`, `ok`, `series` | `bad_fund`, `choose_funds`, `confirm_eligible`, `not_enough`, `player_not_found`, `too_many_invites`; [`wrapper`](progression.py#L173) [`handler`](wallet.py#L241) [`_duel_stake_of`](wallet.py#L189) [`_split`](wallet.py#L267) [`h_series_challenge`](server.py#L4135) [`h_series_challenge`](server.py#L2771) |
| `POST /series/respond` | session Bearer | `accept` (validated by handler); `action_id` (default `''`); `confirm_eligible` (validated by handler); `fund` (default `'fresh'`, validated by handler); `id` (validated by handler); `invite_id` (validated by handler); `stake` (validated by handler) | `eligible`, `fresh`, `ok`, `series`, `state` | `bad_fund`, `choose_funds`, `confirm_eligible`, `insufficient_emblems`, `no_series`, `not_enough`; [`wrapper`](progression.py#L173) [`handler`](wallet.py#L241) [`_duel_stake_of`](wallet.py#L189) [`_split`](wallet.py#L267) [`h_series_respond`](server.py#L4144) [`h_series_respond`](server.py#L2784) |
| `POST /share/create` | session Bearer | `kind` (validated by handler); `match_id` (validated by handler) | `id`, `ok`, `path` | `bad_kind`, `no_win`, `slow_down`; [`wrapper`](progression.py#L173) [`h_share_create`](server.py#L4340) [`h_share_create`](server.py#L3350) |
| `GET /shop` | public | — | `items`, `ok` | —; [`h_shop`](server.py#L1422) |
| `POST /shop/buy` | session Bearer | `item` (validated by handler) | `balance`, `cosmetics`, `ok` | `bad_item`, `owned`; [`wrapper`](progression.py#L173) [`h_buy`](server.py#L1425) |
| `POST /skill/step` | session Bearer | `entered` (validated by handler); `id` (validated by handler) | `correct`, `done`, `ok`, `reached`, `runes` | `bad_result`, `game_over`, `no_challenge`, `too_fast`; [`wrapper`](progression.py#L173) [`h_skill_step`](server.py#L3970) |
| `GET /spawns` | session Bearer | `area` (validated by handler) | `area`, `chests`, `ok`, `spawns` | —; [`h_spawns`](loot.py#L68) |
| `GET /stakes` | session Bearer | `stake` (validated by handler) | `estimate`, `ok`, `wallet` | —; [`h_wallet`](wallet.py#L449) |
| `POST /stakes/ack` | session Bearer | `version` (validated by handler) | `ok`, `wallet` | `bad_version`; [`wrapper`](progression.py#L173) [`h_ack`](wallet.py#L532) |
| `POST /stakes/finish` | session Bearer | — | `message`, `ok`, `pending`, `session`, `wallet` | —; [`wrapper`](progression.py#L173) [`h_session_finish`](wallet.py#L433) |
| `GET /stakes/quote` | session Bearer | `fund` (validated by handler); `game` (validated by handler); `stake` (validated by handler) | — | `bad_game`; [`h_quote`](wallet.py#L461) |
| `GET /stakes/receipt` | session Bearer | `id` (validated by handler) | `ok`, `receipt` | `no_receipt`; [`h_receipt`](wallet.py#L524) |
| `GET /stakes/receipts` | session Bearer | `day` (validated by handler); `game` (validated by handler); `id` (validated by handler); `page` (validated by handler); `result` (validated by handler) | `ok`, `page`, `pages`, `receipts`, `total` | —; [`h_receipts`](wallet.py#L499) |
| `POST /stakes/start` | session Bearer | — | `ok`, `wallet` | —; [`wrapper`](progression.py#L173) [`h_session_start`](wallet.py#L442) |
| `POST /stash/claim` | session Bearer | `action_id` (default `''`); `slot` (default `''`) | `ok`, `profile` | `nothing`, `renting`; [`wrapper`](progression.py#L173) [`handler`](wallet.py#L216) [`h_stash_claim`](server.py#L3260) |
| `GET /story` | session Bearer | — | `ok`, `story` | —; [`h_story`](quests.py#L72) |
| `POST /story/rift` | session Bearer | `action` (default `''`) | `ok`, `quest`, `say` | `bad_action`, `not_enough_ore`, `not_yet`, `started`, `too_low`; [`wrapper`](progression.py#L173) [`h_rift`](quests.py#L76) |
| `GET /tailor` | session Bearer | — | `day`, `mannequins`, `ok`, `resets_in`, `stock`, `styles` | —; [`h_tailor`](server.py#L7112) [`_virtual`](server.py#L6861) |
| `POST /tailor/buy` | session Bearer | `k` (validated by handler) | `commit`, `full_set`, `items`, `medieval`, `ok`, `satchels`, `slot_names`, `slots`, `worn` | `bad_item`, `sold`; [`wrapper`](progression.py#L173) [`h_tailor_buy`](server.py#L7134) [`h_wardrobe`](server.py#L6961) |
| `POST /taunt` | session Bearer | `taunt` (validated by handler) | `ok`, `taunt`, `text` | `bad_taunt`; [`wrapper`](progression.py#L173) [`w`](server.py#L7825) [`h_taunt`](server.py#L4904) |
| `GET /team` | session Bearer | `id` (validated by handler) | `ok`, `team` | `no_team`; [`h_team`](competition.py#L374) |
| `POST /team/create` | session Bearer | `game` (validated by handler); `mode` (default `''`) | `ok`, `team` | `bad_game`, `bad_mode`, `in_team`; [`wrapper`](progression.py#L173) [`h_team_create`](competition.py#L233) |
| `POST /team/join` | session Bearer | `id` (validated by handler); `side` (validated by handler) | `ok`, `team` | `full`, `in_team`, `no_team`; [`wrapper`](progression.py#L173) [`h_team_join`](competition.py#L249) |
| `POST /team/leave` | session Bearer | `id` (validated by handler) | `ok` | `no_team`; [`wrapper`](progression.py#L173) [`h_team_leave`](competition.py#L265) |
| `POST /team/ready` | session Bearer | `id` (validated by handler) | `ok`, `team` | `no_team`, `someone_busy`; [`wrapper`](progression.py#L173) [`h_team_ready`](competition.py#L290) |
| `GET /teams` | session Bearer | — | `ok`, `teams` | —; [`h_teams`](competition.py#L382) |
| `POST /title` | session Bearer | `title` (default `''`) | `ok`, `profile` | `not_earned`; [`wrapper`](progression.py#L173) [`w`](server.py#L7825) [`h_title`](server.py#L4895) |
| `POST /tournament/enter` | session Bearer | `game` (validated by handler) | `ok`, `tournament` | `already_entered`, `bad_game`; [`wrapper`](progression.py#L173) [`h_t_enter`](server.py#L4212) [`h_t_enter`](server.py#L1211) |
| `POST /tournament/start` | session Bearer | `game` (validated by handler) | `attempts_left`, `challenge`, `id`, `ok` | `bad_game`, `no_attempts`; [`wrapper`](progression.py#L173) [`w`](server.py#L4009) [`h_t_start`](server.py#L1231) |
| `POST /tournament/submit` | session Bearer | `id` (validated by handler); `result` (direct access, validated by handler) | `detail`, `improved`, `ok`, `score`, `tournament` | `tournament_closed`; [`wrapper`](progression.py#L173) [`w`](town_collect.py#L140) [`w`](town_life.py#L297) [`h`](town_collect.py#L157) [`w`](server.py#L7090) [`w`](server.py#L4058) [`h_t_submit`](server.py#L1245) |
| `GET /tournaments` | session Bearer | — | `active`, `ok`, `recent`, `week` | —; [`h_tournaments`](server.py#L1205) |
| `GET /town` | session Bearer | — | `brief`, `contracts`, `crystal`, `drill`, `feed`, `fish`, `forecast`, `heal_ready`, `heard`, `lamp`, `npcs`, `ok`, `rep`, `ribbons`, `rival`, `skills`, `spar`, `tonic_cost`, `tonic_max`, `tonics`, `total_level`, `well` | —; [`h_town`](town_world.py#L116) [`h_town`](town_collect.py#L117) [`h_town`](town_life.py#L505) |
| `POST /town/assemble` | session Bearer | — | `made`, `ok`, `pieces`, `scraps` | `not_enough`; [`wrapper`](progression.py#L173) [`h_assemble`](town_collect.py#L307) |
| `POST /town/bait` | session Bearer | — | `bait`, `ok` | `bait_full`, `not_enough_ore`; [`wrapper`](progression.py#L173) [`h_bait`](town_collect.py#L357) |
| `POST /town/charter` | session Bearer | — | — | `not_yet`, `satchels_full`; [`wrapper`](progression.py#L173) [`h_charter`](town_collect.py#L438) |
| `GET /town/collect` | session Bearer | — | — | —; [`h_collect`](town_collect.py#L784) |
| `POST /town/commission` | session Bearer | — | — | `done`, `forge_first`, `not_enough_ore`; [`wrapper`](progression.py#L173) [`h_commission`](town_collect.py#L476) |
| `POST /town/contract` | session Bearer | `id` (default `''`); `npc` (validated by handler) | — | `done`, `no_contract`, `not_enough_ore`; [`wrapper`](progression.py#L173) [`w`](town_collect.py#L140) [`h_contract`](town_life.py#L860) [`h`](town_collect.py#L240) |
| `POST /town/cook` | session Bearer | `fish` (default `''`); `npc` (validated by handler) | — | `no_fish`; [`wrapper`](progression.py#L173) [`w`](town_collect.py#L140) [`h_cook`](town_life.py#L715) [`h`](town_collect.py#L240) |
| `POST /town/curio_cape` | session Bearer | — | `item`, `ok` | `claimed`, `not_yet`; [`wrapper`](progression.py#L173) [`h_curio_cape`](town_collect.py#L319) |
| `POST /town/drill` | session Bearer | `npc` (validated by handler) | — | `already_beaten`; [`wrapper`](progression.py#L173) [`w`](town_collect.py#L140) [`h_drill`](town_life.py#L805) [`h`](town_collect.py#L240) |
| `GET /town/duels` | session Bearer | — | `duels`, `left_today`, `ok` | —; [`h_duels`](town_collect.py#L587) |
| `POST /town/harvest` | session Bearer | — | — | `not_ready`; [`wrapper`](progression.py#L173) [`h_harvest`](town_collect.py#L563) |
| `POST /town/heal` | session Bearer | — | `brief`, `ok`, `second_wind` | `healed_today`; [`wrapper`](progression.py#L173) [`h_heal`](town_life.py#L747) |
| `POST /town/lamp` | session Bearer | `amount` (validated by handler); `npc` (validated by handler) | — | `bad_amount`, `lamps_lit`, `not_enough_ore`; [`wrapper`](progression.py#L173) [`w`](town_collect.py#L140) [`h_lamp`](town_life.py#L662) [`h`](town_collect.py#L240) |
| `GET /town/notices` | session Bearer | — | `notices`, `now`, `ok` | —; [`h_notices`](social.py#L134) |
| `POST /town/petal_tonic` | session Bearer | — | `ok`, `petals`, `tonics` | `not_enough`, `tonics_full`; [`wrapper`](progression.py#L173) [`h_petal_tonic`](town_collect.py#L294) |
| `POST /town/plant` | session Bearer | — | `ok`, `plot`, `seeds` | `no_seeds`, `plot_full`; [`wrapper`](progression.py#L173) [`h_plant`](town_collect.py#L546) |
| `POST /town/predict` | session Bearer | `match` (default `''`); `pick` (default `''`) | `ok` | `bad_pick`, `enough`, `no_match`, `own_duel`, `picked`; [`wrapper`](progression.py#L173) [`h_predict`](town_collect.py#L600) |
| `POST /town/rekindle` | session Bearer | `skill` (default `''`) | `ok`, `skill`, `stars` | `bad_skill`, `max_stars`, `not_yet`; [`wrapper`](progression.py#L173) [`h_rekindle`](town_collect.py#L398) |
| `POST /town/rest` | session Bearer | `phase` (default `'sit'`) | `brief`, `message`, `need`, `ok`, `rested`, `secs`, `sitting` | —; [`wrapper`](progression.py#L173) [`h_rest`](town_life.py#L690) |
| `POST /town/ribbons` | session Bearer | — | `ok`, `satchel` | `claimed`, `not_enough`, `satchels_full`; [`wrapper`](progression.py#L173) [`h_ribbons`](town_life.py#L821) |
| `POST /town/riddle` | session Bearer | `answer` (default `''`) | `ok`, `right`, `tries_left` | `no_tries`, `not_weekend`, `solved`; [`wrapper`](progression.py#L173) [`h_riddle`](town_collect.py#L513) |
| `POST /town/rival` | session Bearer | `npc` (validated by handler) | — | `claimed`, `not_yet`; [`wrapper`](progression.py#L173) [`w`](town_collect.py#L140) [`h_rival`](town_life.py#L840) [`h`](town_collect.py#L240) |
| `POST /town/search` | session Bearer | `npc` (validated by handler); `place` (default `''`) | `already`, `found`, `ok` | —; [`wrapper`](progression.py#L173) [`w`](town_collect.py#L140) [`h_search`](town_life.py#L603) [`h`](town_collect.py#L240) |
| `POST /town/seed` | session Bearer | — | `ok`, `seeds` | —; [`wrapper`](progression.py#L173) [`h_seed`](town_collect.py#L542) |
| `POST /town/spar` | session Bearer | `npc` (default `''`, validated by handler) | — | `already_beaten`, `no_npc`; [`wrapper`](progression.py#L173) [`w`](town_collect.py#L140) [`h_spar`](town_life.py#L778) [`h`](town_collect.py#L240) |
| `POST /town/talk` | session Bearer | `npc` (default `''`, validated by handler) | — | `no_npc`; [`wrapper`](progression.py#L173) [`h_talk`](town_world.py#L101) [`w`](town_collect.py#L140) [`h_talk`](town_life.py#L545) [`h`](town_collect.py#L240) |
| `POST /town/tonic` | session Bearer | — | `ok`, `tonics` | `not_enough_ore`, `tonics_full`; [`wrapper`](progression.py#L173) [`h_tonic`](town_life.py#L733) |
| `POST /town/well` | session Bearer | `amount` (validated by handler); `npc` (validated by handler) | — | `well_full`; [`wrapper`](progression.py#L173) [`w`](town_collect.py#L140) [`h_well`](town_life.py#L638) [`h`](town_collect.py#L240) |
| `POST /trade/cancel` | session Bearer | `action_id` (default `''`); `expect_ver` (validated by handler); `id` (validated by handler) | `balance`, `buyer`, `can_cancel`, `can_equip`, `can_fulfill`, `can_sign`, `can_withdraw`, `id`, `maker`, `mine`, `miner`, `name`, `need`, `ok`, `order`, `ore`, `origin`, `recipe`, `reward`, `slot`, `state`, `t` | `cannot_cancel`, `no_order`, `stale_wallet`; [`wrapper`](progression.py#L173) [`handler`](wallet.py#L216) [`h_cancel`](livelihoods.py#L238) [`_expect`](livelihoods.py#L48) [`_view`](livelihoods.py#L94) |
| `POST /trade/equip` | session Bearer | `action_id` (default `''`); `expect_ver` (validated by handler); `id` (validated by handler) | `exhibit`, `gear`, `ok`, `profile` | `not_signed`, `renting`, `slot_full`, `stale_wallet`; [`wrapper`](progression.py#L173) [`handler`](wallet.py#L216) [`h_equip`](livelihoods.py#L207) [`_expect`](livelihoods.py#L48) |
| `POST /trade/fulfill` | session Bearer | `action_id` (default `''`); `expect_ver` (validated by handler); `id` (validated by handler) | `buyer`, `can_cancel`, `can_equip`, `can_fulfill`, `can_sign`, `can_withdraw`, `id`, `maker`, `mine`, `miner`, `name`, `need`, `ok`, `order`, `ore`, `origin`, `recipe`, `reward`, `slot`, `state`, `t` | `not_open`, `own_order`, `stale_wallet`; [`wrapper`](progression.py#L173) [`handler`](wallet.py#L216) [`h_fulfill`](livelihoods.py#L151) [`_expect`](livelihoods.py#L48) [`_view`](livelihoods.py#L94) |
| `GET /trade/list` | session Bearer | — | `balance`, `buyer`, `can_cancel`, `can_equip`, `can_fulfill`, `can_sign`, `can_withdraw`, `id`, `maker`, `mine`, `miner`, `name`, `need`, `ok`, `open_cap`, `orders`, `origin`, `recipe`, `reward`, `reward_max`, `slot`, `state`, `t`, `wallet_ver`, `your_ore` | —; [`h_list`](livelihoods.py#L115) [`_view`](livelihoods.py#L94) |
| `POST /trade/post` | session Bearer | `action_id` (default `''`); `expect_ver` (validated by handler); `recipe` (validated by handler); `reward` (validated by handler) | `balance`, `buyer`, `can_cancel`, `can_equip`, `can_fulfill`, `can_sign`, `can_withdraw`, `id`, `maker`, `mine`, `miner`, `name`, `need`, `ok`, `order`, `origin`, `recipe`, `reward`, `slot`, `state`, `t` | `bad_recipe`, `bad_reward`, `stale_wallet`, `too_many`; [`wrapper`](progression.py#L173) [`handler`](wallet.py#L216) [`h_post`](livelihoods.py#L129) [`_expect`](livelihoods.py#L48) [`_view`](livelihoods.py#L94) |
| `POST /trade/sign` | session Bearer | `action_id` (default `''`); `expect_ver` (validated by handler); `id` (validated by handler) | `balance`, `buyer`, `can_cancel`, `can_equip`, `can_fulfill`, `can_sign`, `can_withdraw`, `id`, `maker`, `mine`, `miner`, `name`, `need`, `ok`, `order`, `origin`, `recipe`, `reward`, `slot`, `state`, `t` | `bad_recipe`, `no_order`, `not_ready`, `not_third`, `stale_wallet`; [`wrapper`](progression.py#L173) [`handler`](wallet.py#L216) [`h_sign`](livelihoods.py#L174) [`_expect`](livelihoods.py#L48) [`_view`](livelihoods.py#L94) |
| `POST /trial/start` | session Bearer | — | — | `no_trial`, `trial_wait`; [`h_start`](progression.py#L121) |
| `POST /trial/strike` | session Bearer | `id` (validated by handler); `tap_ms` (validated by handler) | `failed`, `gate`, `good`, `level`, `need`, `ok`, `passed`, `quality`, `title`, `trial`, `xp` | `bad_timing`, `no_trial`; [`h_strike`](progression.py#L132) |
| `POST /upgrade` | session Bearer | `slot` (validated by handler) | `ok`, `profile` | `insufficient_emblems`, `max_stars`, `no_gear`; [`wrapper`](progression.py#L173) [`w`](town_collect.py#L140) [`w`](town_life.py#L297) [`h`](town_collect.py#L157) [`h_upgrade`](server.py#L1011) |
| `GET /war` | session Bearer | — | `ok`, `war` | —; [`h_war`](city_war.py#L1218) |
| `POST /war/block` | session Bearer | — | `ok`, `until` | `too_fast`; [`wrapper`](progression.py#L173) [`h_block`](city_war.py#L828) |
| `POST /war/ring` | session Bearer | `target` (default `''`) | `ok`, `ring` | `cannot_swing`, `duel_on`, `no_target`, `not_here`, `too_far`, `too_fast`; [`wrapper`](progression.py#L173) [`h_ring`](city_war.py#L686) |
| `GET /war/shop` | session Bearer | — | — | —; [`h_marks_shop`](city_war.py#L1039) |
| `POST /war/shop/buy` | session Bearer | `id` (default `''`) | — | `bad_item`, `not_enough_marks`, `not_ready`, `owned`, `satchels_full`, `week_limit`; [`wrapper`](progression.py#L173) [`h_marks_buy`](city_war.py#L1044) [`place`](city_war.py#L235) [`_dev`](city_war.py#L230) |
| `POST /war/signup` | session Bearer | — | `ok`, `war` | `not_online`, `war_closed`, `war_late`, `war_over`; [`wrapper`](progression.py#L173) [`h_signup`](city_war.py#L456) [`place`](city_war.py#L235) [`_dev`](city_war.py#L230) |
| `POST /war/strike` | session Bearer | `action_id` (default `''`); `dt` (default `elapsed`); `id` (default `''`) | `dmg`, `hit`, `ok` | `no_ring`; [`wrapper`](progression.py#L173) [`handler`](wallet.py#L216) [`h_strike`](city_war.py#L737) |
| `POST /war/unsign` | session Bearer | — | `ok` | —; [`wrapper`](progression.py#L173) [`h_unsign`](city_war.py#L477) |
| `GET /wardrobe` | session Bearer | — | `commit`, `full_set`, `items`, `medieval`, `ok`, `satchels`, `slot_names`, `slots`, `worn` | —; [`w`](economy.py#L169) [`h_wardrobe`](server.py#L6961) |
| `POST /wardrobe/medieval/open` | session Bearer | `action_id` (validated by handler) | `commit`, `full_set`, `items`, `medieval`, `ok`, `satchels`, `slot_names`, `slots`, `worn` | `bad_action`, `no_satchel`; [`wrapper`](progression.py#L173) [`open_medieval`](medieval_cosmetics.py#L88) [`h_wardrobe`](server.py#L6961) |
| `POST /wardrobe/satchel` | session Bearer | — | `commit`, `full_set`, `items`, `medieval`, `ok`, `satchels`, `slot_names`, `slots`, `worn` | `no_satchel`; [`wrapper`](progression.py#L173) [`w`](economy.py#L160) [`h_satchel_open`](server.py#L7027) [`h_wardrobe`](server.py#L6961) |
| `POST /wardrobe/wear` | session Bearer | `id` (validated by handler); `slot` (validated by handler) | `commit`, `full_set`, `items`, `medieval`, `ok`, `satchels`, `slot_names`, `slots`, `worn` | `bad_slot`, `not_owned`; [`wrapper`](progression.py#L173) [`w`](server.py#L7825) [`h_wear`](server.py#L6969) [`h_wardrobe`](server.py#L6961) |
| `POST /wave` | session Bearer | `username` (validated by handler) | `ok` | `self`, `wave_limit`, `waved`; [`wrapper`](progression.py#L173) [`h_wave`](server.py#L4933) |
| `GET /world` | session Bearer | — | — | —; [`h_world`](town_world.py#L535) |
| `POST /world/bread` | session Bearer | — | `brief`, `ok`, `secs` | `had_bread`, `not_open`; [`wrapper`](progression.py#L173) [`h_bread`](town_world.py#L214) |
| `POST /world/chapter` | session Bearer | — | — | `finished`, `not_yet`; [`wrapper`](progression.py#L173) [`h_chapter`](town_world.py#L340) |
| `POST /world/donate` | session Bearer | `amount` (validated by handler); `ore` (default `''`); `project` (default `''`) | — | `bad_amount`, `done`, `enough`, `no_project`, `not_enough_ore`, `not_needed`; [`wrapper`](progression.py#L173) [`h_donate`](town_world.py#L159) |
| `POST /world/house/buy` | session Bearer | — | `balance`, `house`, `ok` | `have_house`, `street_full`; [`wrapper`](progression.py#L173) [`h_house_buy`](town_world.py#L414) |
| `POST /world/season/claim` | session Bearer | `action_id` (default `''`) | — | `nothing`; [`wrapper`](progression.py#L173) [`handler`](wallet.py#L216) [`h_season_claim`](town_world.py#L484) |
| `POST /world/spot` | session Bearer | `spot` (default `'lake'`) | `ok`, `spot` | `bad_spot`, `no_ferry`; [`wrapper`](progression.py#L173) [`h_spot`](town_world.py#L255) |
| `GET /world/street` | session Bearer | — | `houses`, `mine`, `ok`, `price`, `street` | —; [`h_street`](town_world.py#L430) |
| `GET /worlds` | public | — | `ok`, `tick`, `worlds` | —; [`h_worlds`](server.py#L7347) |

## Audit verification

- Imported the production-default Python module with an isolated file store, enumerating all seven final route tables, then cross-checked HTTP routes handled outside those tables and the conditional test registrations.
- Started the real Python entry point with a fresh temporary JSON datastore. Verified health, signup and login, authenticated profile, worlds, poll, a real WebSocket town join and ping/pong, a mining start/strike, and token invalidation on logout. No missing-file errors or tracebacks. No live server was accessed.
- Existing client contract checks passed 275 field checks using the repository’s local relaxed fixture config; default production rules correctly block the script’s immediate stake from a fresh account. Existing wardrobe tests passed 7/7.
- This is a baseline audit, not a post-deletion run. The deletion still requires approval.
