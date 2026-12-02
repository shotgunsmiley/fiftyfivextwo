extends VBoxContainer
# THE ARENA - skill wagering. Three pure-skill games (no gear bonuses):
# Quickdraw (reaction), Rune Sequence (memory), Vein Sniper (precision).
#  PRACTICE     free, sets your personal best
#  DUELS        stake Emblems 1v1. Both players get the same challenge; higher score
#               takes the pot. 5% of every pot is burned. Rated by ELO.
#  TOURNAMENTS  weekly. 50 Emblems entry for 5 attempts; best score counts;
#               the pot pays the top 3 (50/30/20) when the week ends.

const UI = preload("res://scripts/ui.gd")
const WUI = preload("res://scripts/screens/wallet_ui.gd")
const SkillGame = preload("res://scripts/games/skill_game.gd")
const GAMES := ["quickdraw", "sequence", "sniper", "strikeoff", "tempo", "cartrun", "oresort", "stack"]
const ABOUT := {"quickdraw": "Reaction. Tap the moment the pad turns green. 5 rounds.",
	"sequence": "Memory. Repeat the runes; one more every round.",
	"sniper": "Precision. Hit the glowing vein before it fades. 12 targets.",
	"strikeoff": "Mining race. Ten strikes, each faster than the last. Land them in the gold.",
	"tempo": "Rhythm. Hammer the glowing ingots on the beat. The forge speeds up.",
	"cartrun": "Reflexes. Switch rails to dodge falling rocks; grab gems on the way.",
	"oresort": "Speed. Sort each ore into the right bin before time runs out. 3 lives.",
	"stack": "Precision. Drop swinging crates; only the overlap stays. Build high."}
const SHORT := {"quickdraw": "QUICK", "sequence": "RUNES", "sniper": "SNIPER", "strikeoff": "STRIKE", "tempo": "TEMPO",
	"cartrun": "CART", "oresort": "SORT", "stack": "STACK"}
const DuelView = preload("res://scripts/duel_view.gd")
# The Training Knight: the sparring partner in practice and cups.
const KNIGHT_LOOK := {"skin": 0, "hair_style": 0, "hair_color": 4, "shirt": 0, "pants": 3, "accent": 1, "face": 4}
const EMOTE_TEXT := {"cheer": "Cheer", "wow": "Wow", "laugh": "Ha!", "gg": "GG", "fire": "Fire", "salute": "Salute"}

var M
var tabs := {}
var tab := "practice"
var body: VBoxContainer
var shell: VBoxContainer
var playing := false
var status := {}
var duel_game := "quickdraw"
var duel_stake := 10
var queues := {}                  # 1.8 A21: who is waiting, by game and stake
var meetups := []
var square := []                # B21 open challenges on the dueling square
var arena_friends := {}         # A46 friends in the arena (and whether I am hidden)
var season := {}                # B22/B23 season rating and division
var league := {}                # B30 free league standings
var champ_id := ""              # B28 the championship feed being watched
var champ_seq := 0
var challenge_name := ""
var chal_tile := ""             # D08 the rule tile I put on a free challenge
var resp_tile := {}             # D08 invite id -> the tile I add when accepting
var rules_saved := []           # D08 my named rule sets
var rules_loaded := false
const TILES := {"close": "CLOSE CALLS", "nodraw": "NO DRAWS", "underdog": "UNDERDOG", "even": "EVEN"}
const TILE_TEXT := {"close": "Within 5% is a draw.", "nodraw": "A dead heat goes to whoever finished first.",
	"underdog": "The lower-ranked score counts 10% more.", "even": "No handicaps."}
const TILE_CONFLICTS := [["close", "nodraw"], ["underdog", "even"]]
var poll := 0.0
var open := false
var more := "thrones"
var more_tabs := {}
var ghost_game := "quickdraw"
var bounty_game := "quickdraw"
var sheet := false              # 1.7: a wallet sheet (rules card, fund choice, receipts) is showing; polling waits
var hist_filter := {}


func init(m) -> void:
	M = m
	size_flags_vertical = Control.SIZE_EXPAND_FILL
	shell = VBoxContainer.new()
	shell.size_flags_vertical = Control.SIZE_EXPAND_FILL
	add_child(shell)
	UI.add_title(shell, "SAND DUEL", "Pure skill. Same challenge for both players. No gear bonuses.")
	tabs = UI.add_tabs(shell, ["practice", "duels", "teams", "tournaments", "flowers", "more"], ["PRACTICE", "DUELS", "TEAMS", "CUPS", "FLOWERS", "MORE"], _set_tab)
	for k in tabs.keys():
		tabs[k].add_theme_font_size_override("font_size", 15)        # six tabs fit across a phone
	for k in tabs.keys():
		tabs[k].add_theme_font_size_override("font_size", 17)
	body = UI.add_scroll(shell)
	UI.set_tab(tabs, tab)


func on_open() -> void:
	open = true
	if str(M.pending_challenge) != "":
		prefill_challenge(M.pending_challenge)
		M.pending_challenge = ""
	_set_tab(tab)


func on_close() -> void:
	open = false


# While a skill game or a sword fight is on screen, the close button hides and Android back
# is ignored, so a stray tap cannot walk you out of a staked duel.
func blocks_close() -> bool:
	return playing


func prefill_challenge(username: String) -> void:
	challenge_name = username
	tab = "duels"


func _set_tab(t: String) -> void:
	tab = t
	UI.set_tab(tabs, t)
	await _refresh()


func _process(delta: float) -> void:
	if not open or playing or tab != "duels":
		return
	poll += delta
	if poll > 4.0:
		poll = 0.0
		_refresh()


func _refresh() -> void:
	if playing or sheet:
		return
	if tab == "practice":
		_render_practice()
	elif tab == "duels":
		var r: Dictionary = await M.api.get_json("/pvp/status")
		var qs: Dictionary = await M.api.get_json("/arena/queues")      # A21/A24/A26
		if qs.get("ok", false):
			queues = qs
		var mu: Dictionary = await M.api.get_json("/arena/meetups")     # A25
		var sq: Dictionary = await M.api.get_json("/arena/square")      # B21
		var af: Dictionary = await M.api.get_json("/arena/friends")     # A46
		if af.get("ok", false):
			arena_friends = af
		var se: Dictionary = await M.api.get_json("/season")            # B22/B23
		if se.get("ok", false):
			season = se
		var lg: Dictionary = await M.api.get_json("/league")            # B30
		if lg.get("ok", false):
			league = lg
		if sq.get("ok", false):
			square = sq.get("open", [])
		if mu.get("ok", false):
			meetups = mu.get("meetups", [])
		await WUI.refresh(M, duel_stake)
		if r.get("ok", false) and tab == "duels" and not playing and not sheet:
			status = r
			_render_duels()
	elif tab == "teams":
		await _render_teams()
	elif tab == "more":
		await _render_more()
	elif tab == "flowers":
		UI.clear(body)
		var c := UI.add_card(body, "dark")
		UI.add_label(c, "FLOWER GARDEN", 24, UI.AMBER)
		UI.add_label(c, "Hot/Cold and Flower Poker are played in the Flower Garden, the fenced green right next to the Ultimate Exchange. The flowers grow on the beds in front of you.", 17, UI.MUTED)
		var gb := UI.add_button(c, "GO TO THE FLOWER GARDEN", "amber", 60, 22)
		gb.pressed.connect(func(): M.go("garden"))
	else:
		var r2: Dictionary = await M.api.get_json("/tournaments")
		if r2.get("ok", false) and tab == "tournaments" and not playing:
			_render_tournaments(r2)


# ------------------------------------------------------------------ practice
# A 4-wide grid of game buttons (8 games no longer fit on one row).
func _game_grid(parent: Node, selected: String, on_pick: Callable) -> void:
	var grid := GridContainer.new()
	grid.columns = 4
	grid.add_theme_constant_override("h_separation", 6)
	grid.add_theme_constant_override("v_separation", 6)
	parent.add_child(grid)
	for g in GAMES:
		var gb := UI.add_button(grid, SHORT[g], "amber" if g == selected else "stone", 46, 16)
		gb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		var gg: String = g
		gb.pressed.connect(func(): on_pick.call(gg))


func _render_practice() -> void:
	UI.clear(body)
	var best: Dictionary = M.profile.get("best", {})
	var gs: Dictionary = await M.api.get_json("/games")
	if tab != "practice":
		return
	UI.clear(body)
	var stats := {}
	if gs.get("ok", false):
		for row in gs["skill"]:
			stats[row["game"]] = row
		var gd: Dictionary = gs["gotd"]
		var gc := UI.add_card(body, "gold")
		UI.add_label(gc, "GAME OF THE DAY: %s" % str(gd["skill_name"]).to_upper(), 24, UI.GOLD)
		UI.add_label(gc, "+20 xp a run (%d left today). Today's top 3 win a gem tomorrow.  Luck game of the day: %s." % [int(gd["xp_left"]), str(gd["luck_name"])], 17, UI.WHITE)
		var board: Array = gd.get("board", [])
		if not board.is_empty():
			var parts := []
			for i in range(mini(3, board.size())):
				parts.append("%d. %s %s" % [i + 1, str(board[i]["username"]), UI.n(board[i]["score"])])
			UI.add_label(gc, "  ".join(PackedStringArray(parts)), 17, UI.TEAL_L)
		var pb := UI.add_button(gc, "PLAY %s" % str(gd["skill_name"]).to_upper(), "amber", 52, 20)
		var gsk: String = gd["skill"]
		pb.pressed.connect(func(): _play("practice", gsk, ""))
	for g in GAMES:
		var st: Dictionary = stats.get(g, {})
		var card := UI.add_card(body, "gold" if st.get("gotd", false) else "dark")
		var head := UI.add_row(card, 6)
		UI.add_label(head, UI.game_name(g).to_upper() + ("   NEW" if g in ["tempo", "cartrun", "oresort", "stack"] else ""), 26, UI.TEAL_L)
		var rk := UI.add_label(head, str(st.get("rank", "")), 18, UI.AMBER)
		rk.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
		rk.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		UI.add_label(card, ABOUT[g], 18, UI.MUTED)
		UI.add_label(card, "Personal best: %s" % UI.n(best.get(g)), 20, UI.GOLD)
		if not st.is_empty() and int(st.get("played", 0)) > 0:
			var line := "Played %s" % UI.n(st["played"])
			if st.get("win_rate") != null:
				line += "  -  duels %d-%d (%d%%)" % [int(st["wins"]), int(st["losses"]), int(round(float(st["win_rate"]) * 100))]
			var rec: Array = st.get("recent", [])
			if not rec.is_empty():
				var rs := []
				for x in rec.slice(-5):
					rs.append(UI.n(x))
				line += "  -  recent: " + ", ".join(PackedStringArray(rs))
			UI.add_label(card, line, 16, UI.MUTED)
		if g == "quickdraw" and M.daily.has("knight_ms"):
			var done: bool = M.daily.get("knight_done", false)
			UI.add_label(card, ("Today's Training Knight: %d ms average - " % int(M.daily["knight_ms"])) + ("beaten today!" if done else "beat it for an ore purse"), 18, UI.TEAL_L if done else UI.AMBER)
		var b := UI.add_button(card, "PRACTICE", "teal", 58, 22)
		b.pressed.connect(func(): _play("practice", g, ""))
	UI.add_label(body, "No signal? Practice still works offline; your score just is not saved.", 16, UI.MUTED)


# ------------------------------------------------------------------ duels
func _render_duels() -> void:
	UI.clear(body)
	if not rules_loaded:
		rules_loaded = true
		_load_rules()
	var ranks: Dictionary = status.get("ranks", {})
	var elo: Dictionary = status.get("elo", {})
	var rc := UI.add_card(body, "deep")
	UI.add_label(rc, "YOUR RANKS", 20, UI.AMBER)
	for g in GAMES:
		UI.add_label(rc, "%s - %s (%s)" % [UI.game_name(g), str(ranks.get(g, "Bronze")), UI.n(elo.get(g, 1200))], 20)
	_season_card()
	_wallet_card()
	var invites: Array = status.get("invites", [])
	for inv in invites:
		var ic := UI.add_card(body, "gold")
		var kind := str(inv.get("kind", "challenge"))
		var head := "%s challenges you: %s for %s Emblems" % [inv["from"], UI.game_name(inv["game"]), UI.n(inv["stake"])]
		if kind == "rematch":
			head = "%s wants a rematch: %s for %s Emblems (same as last time or lower)" % [inv["from"], UI.game_name(inv["game"]), UI.n(inv["stake"])]
		elif kind == "raised":
			head = "%s wants a RAISED rematch: %s Emblems, up from %s" % [inv["from"], UI.n(inv["stake"]), UI.n(inv.get("previous", 0))]
		UI.add_label(ic, head, 22, UI.GOLD)
		# A27: the exact terms you are agreeing to, with their version
		UI.add_label(ic, "Terms v%d  #%s  -  %d:%02d left%s" % [int(inv.get("v", 1)), str(inv.get("terms_hash", "")), int(inv.get("expires_in", 0)) / 60, int(inv.get("expires_in", 0)) % 60,
			"  -  CHANGED since first sent" if int(inv.get("v", 1)) > 1 else ""], 15, UI.AMBER if int(inv.get("v", 1)) > 1 else UI.MUTED)
		if int(inv["stake"]) > 0:
			var ql := UI.add_label(ic, _duel_quote(int(inv["stake"])), 15, UI.CREAM)
			ql.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		if int(inv["stake"]) == 0:
			_invite_tiles(ic, inv)
		var row := UI.add_row(ic)
		var acc := UI.add_button(row, "ACCEPT", "green", 56, 22)
		var dec := UI.add_button(row, "DECLINE", "red", 56, 22)
		var iid: String = inv["id"]
		acc.pressed.connect(func(): _respond(iid, true))
		dec.pressed.connect(func(): _respond(iid, false))
	var q = status.get("queue")
	var card := UI.add_card(body, "stone")
	if q != null:
		UI.add_label(card, "Searching for a %s opponent at %s Emblems... (%ss)" % [UI.game_name(q["game"]), UI.n(q["stake"]), UI.n(q["waiting"])], 22, UI.TEAL_L)
		var mine = queues.get("mine")
		if typeof(mine) == TYPE_DICTIONARY:
			UI.add_label(card, "Wait: " + str(mine.get("estimate", {}).get("text", "")) + " (estimate)", 16, UI.MUTED)
		if typeof(mine) == TYPE_DICTIONARY and mine.has("band_text"):
			var wi = mine.get("widen_in")
			UI.add_label(card, str(mine["band_text"]) + ((" - wider search in %ds" % int(wi)) if wi != null else ""), 16, UI.TEAL_L)
		UI.add_label(card, "You can keep mining or fishing while you wait. A banner pops up the moment someone takes you on.", 15, UI.MUTED)
		var sg = queues.get("suggest")
		if typeof(sg) == TYPE_DICTIONARY:
			var sv2 := int(sg["stake"])
			var sw := UI.add_button(card, "%d WAITING AT %d EMBLEMS - SWITCH TO IT" % [int(sg["waiting"]), sv2], "amber", 52, 18)
			sw.pressed.connect(func(): _stake_post("/arena/switch", {"stake": sv2}, sv2, "Switched to %d Emblems." % sv2))
		var cancel := UI.add_button(card, "CANCEL SEARCH", "red", 56, 22)
		cancel.pressed.connect(func(): _post("/pvp/cancel", {}, "Search cancelled. Stake returned."))
	else:
		UI.add_label(card, "FIND A DUEL", 22, UI.AMBER)
		_game_grid(card, duel_game, func(g: String):
			duel_game = g
			_render_duels())
		UI.add_label(card, "Stake (Emblems):", 18, UI.MUTED)
		var sr := UI.add_row(card, 4)
		for s in status.get("stakes", [0, 10, 25, 50, 100, 250]):
			var sv := int(s)
			var waiting := int(queues.get("queues", {}).get(duel_game, {}).get(str(sv), 0))
			var sb := UI.add_button(sr, str(sv) + ("  (%d)" % waiting if waiting > 0 else ""), "amber" if sv == duel_stake else ("teal" if waiting > 0 else "stone"), 50, 18)
			sb.pressed.connect(func():
				duel_stake = sv
				_render_duels()
			)
		var dq := UI.add_label(card, _duel_quote(duel_stake), 15, UI.CREAM)
		dq.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		var occ := int(queues.get("queues", {}).get(duel_game, {}).get(str(duel_stake), 0))
		UI.add_label(card, ("%d waiting at this stake now. " % occ if occ > 0 else "Nobody waiting at this stake yet. ") + str(queues.get("estimates", {}).get(duel_game, {}).get(str(duel_stake), {}).get("text", "")), 16, UI.TEAL_L if occ > 0 else UI.MUTED)
		var find := UI.add_button(card, "FIND OPPONENT", "amber", 62, 24)
		find.pressed.connect(func(): _queue())
		UI.add_label(card, "Winner takes the pot minus 5% (burned). Draws and cancels put every Emblem back in the pile it came from. A stake of 0 is a practice match: nothing is staked.", 16, UI.MUTED)
		var cc := UI.add_card(body, "dark")
		UI.add_label(cc, "CHALLENGE A PLAYER", 20, UI.AMBER)
		var name_in := UI.add_input(cc, "Their username")
		name_in.text = challenge_name
		if duel_stake == 0:
			UI.add_label(cc, "TABLE RULES (free duels only): pick one, they can add one.", 16, UI.TEAL_L, true)
			_tile_row(cc, [], chal_tile, func(t: String):
				challenge_name = name_in.text.strip_edges()
				chal_tile = t
				_render_duels())
			if chal_tile != "":
				_example(cc, [chal_tile])
			for c in rules_saved:
				var first := str(c["tiles"][0])
				var sb2 := UI.add_button(cc, "SAVED: %s  (%s)" % [str(c["name"]), " + ".join(c["tiles"].map(func(x): return TILES.get(str(x), str(x))))], "stone", 40, 14)
				sb2.pressed.connect(func():
					challenge_name = name_in.text.strip_edges()
					chal_tile = first
					_render_duels())
		var send := UI.add_button(cc, "SEND CHALLENGE (%s, %d EMBLEMS)" % [UI.game_name(duel_game), duel_stake], "teal", 56, 20)
		send.pressed.connect(func():
			challenge_name = name_in.text.strip_edges()
			var cb := {"username": challenge_name, "game": duel_game, "stake": duel_stake}
			if duel_stake == 0 and chal_tile != "":
				cb["tile"] = chal_tile
			_stake_post("/pvp/challenge", cb, duel_stake, "Challenge sent!")
		)
	var sent: Array = status.get("sent", [])
	for s in sent:
		var sc := UI.add_card(body, "stone")
		UI.add_label(sc, "Waiting for %s to accept your %s %s (%s Emblems). Terms v%d #%s." % [s["to"], UI.game_name(s["game"]),
			{"rematch": "rematch", "raised": "raised rematch"}.get(str(s.get("kind", "")), "challenge"), UI.n(s["stake"]), int(s.get("v", 1)), str(s.get("terms_hash", ""))], 17, UI.MUTED)
		# A27: changing a term sends new terms; their earlier view of the old ones no longer counts
		var er := UI.add_row(sc, 4)
		var sid: String = s["id"]
		for sv in [0, 10, 25, 50, 100]:
			if sv == int(s["stake"]):
				continue
			var v2: int = sv
			var eb := UI.add_button(er, "%d" % sv, "stone", 44, 16)
			eb.pressed.connect(func(): _stake_post("/pvp/invite/edit", {"invite_id": sid, "stake": v2}, v2, "New terms sent (stake %d)." % v2))
		var wd := UI.add_button(sc, "WITHDRAW (STAKE BACK)", "red", 46, 16)
		wd.pressed.connect(func(): _post("/pvp/invite/cancel", {"invite_id": sid}, "Challenge withdrawn. Stake returned."))
	var matches: Array = status.get("matches", [])
	if not matches.is_empty():
		UI.add_label(body, "YOUR DUELS", 22, UI.AMBER)
	for m in matches:
		var mc := UI.add_card(body, "dark")
		UI.add_label(mc, "vs %s (%s)  -  %s  -  %s Emblems" % [m["opponent"], UI.n(m["opponent_elo"]), UI.game_name(m["game"]), UI.n(m["stake"])], 20)
		if m["state"] == "active":
			if m["my_score"] == null:
				var mid: String = m["id"]
				var g2: String = m["game"]
				var pb := UI.add_button(mc, "PLAY NOW (%s min left)" % UI.n(float(m["deadline_in"]) / 60.0), "amber", 58, 22)
				pb.pressed.connect(func(): _play("pvp", g2, mid))
				UI.add_label(mc, "You only get one run - leaving mid-game scores 0.", 16, UI.MUTED)
			else:
				UI.add_label(mc, "Your score: %s. %s" % [UI.n(m["my_score"]), "Opponent has played - settling..." if m["they_played"] else "Waiting for your opponent to play."], 18, UI.TEAL_L)
		else:
			var res = m.get("result")
			var txt := "Cancelled - stakes refunded."
			var col := UI.MUTED
			if res != null:
				if res.get("winner") == null:
					txt = "Draw - each Emblem went back to its own pile." if str(res.get("reason", "")) == "draw" else "Nobody played - refunded to the same piles."
				elif str(res["winner"]) == str(M.profile.get("username", "")):
					txt = "WON +%s Emblems  (%s vs %s)" % [UI.n(res.get("payout", 0)), UI.n(m["my_score"]), UI.n(m["their_score"])]
					col = UI.GREEN
				else:
					txt = "LOST  (%s vs %s)" % [UI.n(m["my_score"]), UI.n(m["their_score"])]
					col = UI.RED
			UI.add_label(mc, txt, 20, col)
			var rec: Dictionary = m.get("record", {})
			if not rec.is_empty():
				UI.add_label(mc, "This season, %s: %d won, %d lost, %d drawn" % [UI.game_name(str(m["game"])), int(rec.get("wins", 0)), int(rec.get("losses", 0)), int(rec.get("draws", 0))], 15, UI.MUTED)
			if res != null:
				var mid2: String = m["id"]
				var won: bool = res.get("winner") != null and str(res["winner"]) == str(M.profile.get("username", ""))
				var st2 := int(m["stake"])
				var br := UI.add_row(mc, 6)
				if won:
					var sh := UI.add_button(br, "SHARE WIN", "teal", 50, 18)
					sh.pressed.connect(func(): M.share_card({"kind": "duel", "match_id": mid2}))
				if res.get("winner") != null:
					var wb := UI.add_button(br, "REPLAY", "stone", 50, 18)
					wb.pressed.connect(func(): _show_replay(mid2))
				var rc2: Dictionary = m.get("record", {})
				if int(rc2.get("wins", 0)) + int(rc2.get("losses", 0)) + int(rc2.get("draws", 0)) >= 3:
					# A47: rivals can put a match on the town notices
					var opp: String = m["opponent"]
					var g3: String = m["game"]
					var pv := UI.add_button(mc, "PLAN A RIVALRY MATCH (%s)" % local_when(next_local(20)), "stone", 44, 15)
					pv.pressed.connect(func():
						var t3 := next_local(20)
						_post("/arena/rivalry", {"name": opp, "game": g3, "t": t3}, "Rivalry match posted to town for %s." % local_when(t3)))
				if m.get("rematch_open", false):
					UI.add_label(mc, "Rematch offered - waiting for an answer.", 15, UI.TEAL_L)
				elif not m.get("rematch_done", false) and (res.get("winner") != null or str(res.get("reason", "")) == "draw"):
					# A28: the same stake first; A29: raising is a separate offer they must accept fresh
					var rr := UI.add_row(mc, 6)
					var rm := UI.add_button(rr, "REMATCH (%d)" % st2, "amber", 50, 18)
					rm.pressed.connect(func(): _stake_post("/pvp/rematch", {"match_id": mid2}, st2, "Rematch offered at the same stake."))
					var up := _raise_of(st2)
					if up > st2:
						var rb := UI.add_button(rr, "OFFER %d" % up, "stone", 50, 16)
						rb.pressed.connect(func(): _stake_post("/pvp/rematch", {"match_id": mid2, "stake": up}, up, "Raised rematch offered. They have 2 minutes to accept."))
	_square_card()
	_friends_card()
	_meetups_card()


func _raise_of(st: int) -> int:
	for s in status.get("stakes", [0, 10, 25, 50, 100, 250]):
		if int(s) > maxi(st, 0) and int(s) >= st * 2:
			return int(s)
	return st


# B21: open challenges on the dueling square. Inspect shows the exact terms before you can accept.
func _square_card() -> void:
	var c := UI.add_card(body, "deep")
	UI.add_label(c, "DUELING SQUARE", 22, UI.AMBER)
	var mine = status.get("square")
	if typeof(mine) == TYPE_DICTIONARY:
		UI.add_label(c, "Your challenge is up: %s for %d Emblems (%d min left)." % [UI.game_name(str(mine["game"])), int(mine["stake"]), int(mine["expires_in"]) / 60], 17, UI.TEAL_L)
		var oid: String = mine["id"]
		var wd := UI.add_button(c, "TAKE IT DOWN (STAKE BACK)", "red", 46, 16)
		wd.pressed.connect(func(): _post("/arena/open/cancel", {"id": oid}, "Taken down. Stake returned."))
	for o in square:
		if o.get("mine", false):
			continue
		var row := UI.add_row(c, 6)
		var l := UI.add_label(row, "%s: %s, %d Emblems" % [str(o["by"]), UI.game_name(str(o["game"])), int(o["stake"])], 17)
		l.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		var od: Dictionary = o
		var ib := UI.add_button(row, "INSPECT", "teal", 44, 16)
		ib.pressed.connect(func(): _inspect_open(od))
	if square.is_empty() or (square.size() == 1 and square[0].get("mine", false)):
		UI.add_label(c, "No open challenges on the square right now.", 16, UI.MUTED)
	if typeof(mine) != TYPE_DICTIONARY:
		var g := duel_game
		var st := duel_stake
		var pb := UI.add_button(c, "POST %s FOR %d ON THE SQUARE" % [UI.game_name(g).to_upper(), st], "amber", 50, 17)
		pb.pressed.connect(func(): _stake_post("/arena/open", {"game": g, "stake": st}, st, "Your challenge is on the square."))


func _inspect_open(o: Dictionary) -> void:
	sheet = true
	UI.clear(body)
	var c := UI.add_card(body, "gold")
	UI.add_label(c, "%s's CHALLENGE" % str(o["by"]).to_upper(), 24, UI.GOLD)
	var t: Dictionary = o.get("terms", {})
	for line in ["Game: %s" % UI.game_name(str(o["game"])), "Stake: %d Emblems each" % int(o["stake"]),
			"Pot %d, burn %d, winner gets %d back" % [int(o["pot"]), int(o["burn"]), int(o["gross"])],
			"Most you can lose: %d" % int(o["max_loss"]), "Rules: %s" % (", ".join(t.get("rules", [])) if not t.get("rules", []).is_empty() else "standard"),
			"Terms v%d  #%s" % [int(t.get("v", 1)), str(o["terms_hash"])]]:
		UI.add_label(c, line, 18)
	var ql := UI.add_label(c, _duel_quote(int(o["stake"])), 15, UI.CREAM)
	ql.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	var oid: String = o["id"]
	var h: String = o["terms_hash"]
	var st := int(o["stake"])
	var ab := UI.add_button(c, "ACCEPT THESE TERMS", "green", 56, 20)
	ab.pressed.connect(func():
		sheet = false
		_stake_post("/arena/open/accept", {"id": oid, "terms_hash": h}, st, "Duel on!"))
	var bk := UI.add_button(c, "BACK", "stone", 50, 18)
	bk.pressed.connect(_close_sheet)


# A25: arena meetups are kept in server time; each phone shows its own weekday and clock.
static func local_when(t: int, bias_min: int = 999999) -> String:
	if bias_min == 999999:
		bias_min = int(Time.get_time_zone_from_system().get("bias", 0))
	var d := Time.get_datetime_dict_from_unix_time(t + bias_min * 60)
	var days := ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
	var h := int(d["hour"])
	return "%s %d:%02d %s" % [days[int(d["weekday"])], 12 if h % 12 == 0 else h % 12, int(d["minute"]), "AM" if h < 12 else "PM"]


# the next 8 PM on this phone, at least `min_ahead` seconds from now
static func next_local(hour: int, min_ahead: int = 600) -> int:
	var bias := int(Time.get_time_zone_from_system().get("bias", 0)) * 60
	var now := int(Time.get_unix_time_from_system())
	var local := now + bias
	var t := local - (local % 86400) + hour * 3600 - bias
	while t < now + min_ahead:
		t += 86400
	return t


# B22/B23/B30: this season's rating and division for the picked game, and the free league.
func _season_card() -> void:
	if season.is_empty():
		return
	var c := UI.add_card(body, "deep")
	var g: Dictionary = season.get("games", {}).get(duel_game, {})
	UI.add_label(c, "SEASON %s - %s: %s (%d)" % [str(season.get("season", "")), UI.game_name(duel_game), str(g.get("division", "Bronze")).to_upper(), int(g.get("rating", 1000))], 18, UI.AMBER)
	UI.add_label(c, str(season.get("kit_text", "")), 14, UI.MUTED, true)
	var me = league.get("me")
	var top: Array = league.get("top", [])
	var line := "FREE LEAGUE (stake 0 duels): "
	if typeof(me) == TYPE_DICTIONARY:
		line += "you are #%d with %d pts" % [int(me["rank"]), int(me["pts"])]
	else:
		line += "play a free duel to join"
	if not top.is_empty():
		line += "  -  leader %s (%d)" % [str(top[0]["username"]), int(top[0]["pts"])]
	UI.add_label(c, line, 15, UI.TEAL_L, true)


# A46: friends who are in the arena right now (only fresh sessions, never someone who hides).
func _friends_card() -> void:
	var c := UI.add_card(body, "dark")
	UI.add_label(c, "FRIENDS IN THE ARENA", 20, UI.AMBER)
	var fl: Array = arena_friends.get("friends", [])
	if fl.is_empty():
		UI.add_label(c, "None of your friends are in the arena right now.", 16, UI.MUTED)
	for f in fl:
		UI.add_label(c, "%s - %s" % [str(f["username"]), str(f["text"])], 17, UI.TEAL_L)
	var hidden := bool(arena_friends.get("hidden", false))
	var hb := UI.add_button(c, "YOUR ARENA PRESENCE: %s (TAP TO %s)" % ["HIDDEN" if hidden else "SHOWN TO FRIENDS", "SHOW" if hidden else "HIDE"], "stone", 44, 15)
	hb.pressed.connect(func(): _post("/arena/presence", {"hidden": not hidden}, "Friends can no longer see you in the arena." if not hidden else "Friends can see you in the arena again."))


func _meetups_card() -> void:
	var mc := UI.add_card(body, "deep")
	UI.add_label(mc, "ARENA MEETUPS", 20, UI.AMBER)
	if meetups.is_empty():
		UI.add_label(mc, "Nothing planned. Set one up and the town board shows it to everyone.", 16, UI.MUTED)
	for x in meetups:
		var row := UI.add_row(mc, 6)
		UI.add_label(row, "%s  -  %s, %s (%d going)" % [local_when(int(x["t"])), str(x["title"]), UI.game_name(str(x["game"])), int(x["going"])], 16, UI.CREAM)
		var xid := str(x["id"])
		if bool(x.get("me", false)):
			UI.add_label(row, "GOING", 15, UI.TEAL_L)
		else:
			var jb := UI.add_button(row, "I'M IN", "teal", 44, 15)
			jb.custom_minimum_size.x = 110
			jb.size_flags_horizontal = Control.SIZE_SHRINK_END
			jb.pressed.connect(func(): _post("/arena/meetup/join", {"id": xid}, "See you there!"))
	var pr := UI.add_row(mc, 6)
	for opt in [["IN 1 HOUR", -1], ["8 PM", 20], ["TOMORROW 8 PM", 44]]:
		var label: String = opt[0]
		var hr: int = opt[1]
		var b := UI.add_button(pr, label, "stone", 46, 15)
		b.pressed.connect(func():
			var t := int(Time.get_unix_time_from_system()) + 3600 if hr < 0 else next_local(hr % 24, 600 + (86400 if hr >= 24 else 0))
			_post("/arena/meetup", {"title": "%s meetup" % UI.game_name(duel_game), "game": duel_game, "t": t}, "Meetup set for %s." % local_when(t)))


func _queue(extra: Dictionary = {}) -> void:
	if not _rules_ok(duel_stake):
		return
	var b := {"game": duel_game, "stake": duel_stake, "fund": "fresh", "action_id": _aid()}
	b.merge(extra, true)
	var r: Dictionary = await M.api.post("/pvp/queue", b)
	if not r.get("ok", false):
		if not _fund_error(r, duel_stake, func(x: Dictionary): _queue(x)):
			M.error_toast(r)
		return
	WUI.store(M, r)
	if r["status"] == "matched":
		M.toast("Opponent found: %s! Play your run." % str(r["match"]["opponent"]), UI.GOLD)
		M.play("go")
	else:
		M.toast("Searching for an opponent...", UI.TEAL_L)
	await _refresh()


func _respond(iid: String, yes: bool, raise_ok: bool = false) -> void:
	var st := 0
	var h := ""
	var kind := ""
	var prev := 0
	for inv in status.get("invites", []):
		if str(inv["id"]) == iid:
			st = int(inv["stake"])
			h = str(inv.get("terms_hash", ""))
			kind = str(inv.get("kind", ""))
			prev = int(inv.get("previous", 0))
	if yes and kind == "raised" and not raise_ok:
		# A29: a raised rematch needs its own clear yes, with the new maximum loss in front of you
		sheet = true
		UI.clear(body)
		var c := UI.add_card(body, "gold")
		UI.add_label(c, "RAISE THE STAKE?", 26, UI.GOLD)
		UI.add_label(c, "Last duel: %d Emblems. This rematch: %d Emblems." % [prev, st], 20)
		var ql := UI.add_label(c, _duel_quote(st), 16, UI.CREAM)
		ql.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		var yes_b := UI.add_button(c, "YES, RAISE TO %d" % st, "amber", 58, 20)
		yes_b.pressed.connect(func():
			sheet = false
			_respond(iid, true, true))
		var no_b := UI.add_button(c, "NO THANKS", "stone", 52, 18)
		no_b.pressed.connect(func():
			sheet = false
			_respond(iid, false))
		return
	if yes:
		var extra := {"terms_hash": h}
		if st == 0 and str(resp_tile.get(iid, "")) != "":
			extra["tile"] = str(resp_tile[iid])
		if kind == "raised":
			extra["confirm_raise"] = true
		await _stake_post("/pvp/respond", {"invite_id": iid, "accept": true}, st, "Duel on!", extra)
	else:
		await _post("/pvp/respond", {"invite_id": iid, "accept": false}, "Declined.")


# ------------------------------------------------------------------ D08 table rules
func _load_rules() -> void:
	var r: Dictionary = await M.api.get_json("/rules")
	if r.get("ok", false):
		rules_saved = r.get("saved", [])


static func tile_clash(a: String, b: String) -> bool:
	for c in TILE_CONFLICTS:
		if (c[0] == a and c[1] == b) or (c[0] == b and c[1] == a):
			return true
	return false


func _tile_row(parent: Control, taken: Array, picked: String, on_pick: Callable) -> void:
	var tr := UI.add_row(parent, 4)
	for k in TILES:
		var key: String = k
		if taken.has(key):
			continue
		var clash := false
		for t in taken:
			clash = clash or tile_clash(key, str(t))
		var b := UI.add_button(tr, TILES[key], "amber" if picked == key else "stone", 40, 13)
		b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		if clash:
			b.disabled = true
			b.tooltip_text = "Cannot be used with the other player's tile."
		b.pressed.connect(func(): on_pick.call("" if picked == key else key))
	if picked != "":
		UI.add_label(parent, "%s: %s" % [TILES[picked], TILE_TEXT[picked]], 14, UI.MUTED, true)


func _example(parent: Control, tiles: Array) -> void:
	var l := UI.add_label(parent, "Worked example...", 14, UI.MUTED, true)
	var r: Dictionary = await M.api.get_json("/rules/example?tiles=" + ",".join(tiles))
	if is_instance_valid(l) and r.get("ok", false):
		l.text = "EXAMPLE  " + "\n".join(r.get("lines", []))


func _invite_tiles(ic: Control, inv: Dictionary) -> void:
	var theirs: Array = inv.get("terms", {}).get("rules", [])
	var iid := str(inv["id"])
	var mine := str(resp_tile.get(iid, ""))
	UI.add_label(ic, ("Their table rule: " + ", ".join(theirs.map(func(x): return TILES.get(str(x), str(x))))) if not theirs.is_empty()
		else "No table rules yet. You can add one:", 15, UI.TEAL_L, true)
	_tile_row(ic, theirs, mine, func(t: String):
		resp_tile[iid] = t
		_render_duels())
	var all := theirs.duplicate()
	if mine != "":
		all.append(mine)
	if all.is_empty():
		return
	_example(ic, all)
	UI.add_label(ic, "Rules lock when you accept and decide the result.", 14, UI.MUTED)
	var sv := UI.add_button(ic, "SAVE THESE RULES", "stone", 40, 14)
	sv.pressed.connect(func():
		var nm := " + ".join(all.map(func(x): return TILES.get(str(x), str(x))))
		var r: Dictionary = await M.api.post("/rules/save", {"name": nm.left(24), "tiles": all})
		if r.get("ok", false):
			rules_saved = r.get("saved", [])
			M.toast("Saved: " + nm, UI.TEAL_L)
		else:
			M.error_toast(r))


# ------------------------------------------------------------------ 1.7 wallet in duels (A03 A05 A06 A08 A12 A15)
func _aid() -> String:
	return "%d-%d" % [int(Time.get_unix_time_from_system() * 1000.0), randi() % 1000000]


func _wallet_card() -> void:
	var w := WUI.wallet_of(M)
	if w.is_empty():
		return
	var est := {"rounds": int(ceil(float(maxi(0, int(w.get("fresh", 0)))) / float(duel_stake))) if duel_stake > 0 else null,
		"remainder": (int(w.get("fresh", 0)) % duel_stake) if duel_stake > 0 else 0}
	WUI.strip(body, M, duel_stake, est, _show_receipts, _finish_session)
	if int(w.get("reserved", 0)) > 0:
		UI.add_label(body, "%d Emblems are held in open duels and challenges. They come back to their own pile if a duel is cancelled or drawn." % int(w["reserved"]), 15, UI.MUTED)


# The pot, the burn and what each outcome leaves you with, before you stake (fresh pays first).
func _duel_quote(stake: int) -> String:
	if stake <= 0:
		return "PRACTICE MATCH: nothing is staked, nothing is won. Rank only."
	var w := WUI.wallet_of(M)
	var f := int(w.get("fresh", M.profile.get("balance", 0)))
	var e := int(w.get("eligible", 0))
	var pot := stake * 2
	var burn := int(pot * 0.05)
	var gross := pot - burn
	var ff := clampi(f, 0, stake)
	var fe := stake - ff
	var lines := ["POT %d (two stakes of %d). %d burns. Winner gets %d back (net +%d)." % [pot, stake, burn, gross, gross - stake], "MAX LOSS: %d" % stake]
	if not w.is_empty():
		lines.append("WIN  ->  %d fresh / %d eligible" % [f - ff, e - fe + gross])
		lines.append("LOSS  ->  %d fresh / %d eligible" % [f - ff, e - fe])
		lines.append("DRAW  ->  %d fresh / %d eligible (all back)" % [f, e])
		if fe > 0:
			lines.append("You only have %d fresh: you will be asked before any eligible Emblems are used." % maxi(f, 0))
	return "\n".join(lines)


func _rules_ok(stake: int) -> bool:
	if stake <= 0 or not bool(WUI.wallet_of(M).get("needs_rules", false)):
		return true
	sheet = true
	UI.clear(body)
	WUI.lesson(body, M, _close_sheet)
	return false


func _close_sheet() -> void:
	sheet = false
	await _refresh()


func _show_receipts() -> void:
	sheet = true
	UI.clear(body)
	WUI.history(body, M, hist_filter, _close_sheet)


func _finish_session() -> void:
	sheet = true
	UI.clear(body)
	WUI.finish(body, M, _close_sheet)


# Not enough fresh: offer the exact eligible top-up (or cancel) instead of a bare error.
func _fund_error(r: Dictionary, stake: int, retry: Callable) -> bool:
	if str(r.get("error", "")) not in ["choose_funds", "confirm_eligible"]:
		return false
	var w := WUI.wallet_of(M)
	var f := maxi(0, int(w.get("fresh", 0)))
	var e := int(w.get("eligible", 0))
	var need := stake - f
	sheet = true
	UI.clear(body)
	var card := UI.add_card(body, "dark")
	UI.add_label(card, "NOT ENOUGH FRESH", 24, UI.AMBER)
	UI.add_label(card, "You have %d fresh and %d eligible. This stake is %d." % [f, e, stake], 18)
	if need <= e:
		var use := UI.add_button(card, "USE %d ELIGIBLE FOR THE REST" % need, "amber", 52, 17)
		use.pressed.connect(func():
			sheet = false
			retry.call({"fund": "mixed", "confirm_eligible": need}))
	var no := UI.add_button(card, "CANCEL - KEEP BOTH PILES", "stone", 52, 17)
	no.pressed.connect(_close_sheet)
	return true


func _stake_post(path: String, body_data: Dictionary, stake: int, ok_text: String, extra: Dictionary = {}) -> void:
	if not _rules_ok(stake):
		return
	var b := body_data.duplicate()
	b["fund"] = "fresh"
	b["action_id"] = _aid()
	b.merge(extra, true)
	var r: Dictionary = await M.api.post(path, b)
	if r.get("ok", false):
		WUI.store(M, r)
		M.toast(ok_text, UI.TEAL_L)
		M.refresh_profile()
	elif not _fund_error(r, stake, func(x: Dictionary): _stake_post(path, body_data, stake, ok_text, x)):
		M.error_toast(r)
	await _refresh()


func _post(path: String, body_data: Dictionary, ok_text: String) -> void:
	var r: Dictionary = await M.api.post(path, body_data)
	if r.get("ok", false):
		M.toast(ok_text, UI.TEAL_L)
		M.refresh_profile()
	else:
		M.error_toast(r)
	await _refresh()


# ------------------------------------------------------------------ teams, crew cups, championships (B24-B26, B28)
func _render_teams() -> void:
	var tr: Dictionary = await M.api.get_json("/teams")
	var cr: Dictionary = await M.api.get_json("/cups")
	var ch: Dictionary = await M.api.get_json("/champ/live")
	if tab != "teams" or playing or sheet:
		return
	UI.clear(body)
	var tc := UI.add_card(body, "dark")
	UI.add_label(tc, "TEAM DUELS (2 v 2, free)", 22, UI.AMBER)
	UI.add_label(tc, "DOUBLES: the lead plays Quickdraw, the anchor plays Rune Sequence, both at once. RELAY: leg 1 then leg 2 in one game; scores add up.", 15, UI.MUTED, true)
	var mk := UI.add_row(tc, 6)
	var d1 := UI.add_button(mk, "NEW DOUBLES", "amber", 46, 16)
	d1.pressed.connect(func(): _post("/team/create", {"mode": "doubles"}, "Doubles open: get three more players."))
	var gg := duel_game
	var d2 := UI.add_button(mk, "NEW RELAY (%s)" % UI.game_name(gg).to_upper(), "amber", 46, 16)
	d2.pressed.connect(func(): _post("/team/create", {"mode": "relay", "game": gg}, "Relay open: get three more players."))
	for t in tr.get("teams", []):
		var c := UI.add_card(body, "stone")
		var tid := str(t["id"])
		UI.add_label(c, "%s %s  -  %s" % [str(t["mode"]).to_upper(), (" (" + UI.game_name(str(t["game"])) + ")") if t.get("game") != null else "", str(t["state"]).to_upper()], 18, UI.GOLD)
		UI.add_label(c, "TEAM A: %s   vs   TEAM B: %s" % [" & ".join(t["a"]) if not t["a"].is_empty() else "-", " & ".join(t["b"]) if not t["b"].is_empty() else "-"], 16)
		if str(t["state"]) == "forming":
			UI.add_label(c, "Ready: %d of 4  (%s)" % [t["ready"].size(), ", ".join(t["ready"])], 15, UI.MUTED)
			var row := UI.add_row(c, 6)
			if not t.get("mine", false):
				UI.add_button(row, "JOIN A", "teal", 44, 15).pressed.connect(func(): _post("/team/join", {"id": tid, "side": "a"}, "Joined team A."))
				UI.add_button(row, "JOIN B", "teal", 44, 15).pressed.connect(func(): _post("/team/join", {"id": tid, "side": "b"}, "Joined team B."))
			else:
				UI.add_button(row, "READY", "green", 44, 15).pressed.connect(func(): _post("/team/ready", {"id": tid}, "Ready! Legs open when all four are ready."))
				UI.add_button(row, "LEAVE", "stone", 44, 15).pressed.connect(func(): _post("/team/leave", {"id": tid}, "Left the team duel."))
		var i := 0
		for leg in t.get("legs", []):
			i += 1
			var sc = leg.get("scores", [])
			UI.add_label(c, "%s: %s vs %s (%s)%s" % [(["LEAD", "ANCHOR"][i - 1] if str(t["mode"]) == "doubles" and i <= 2 else "LEG %d" % i), leg["players"][0], leg["players"][1], UI.game_name(str(leg["game"])),
				("  %s - %s" % [str(sc[0]), str(sc[1])]) if sc.size() == 2 and sc[0] != null else ""], 15, UI.CREAM)
		var res = t.get("result")
		if typeof(res) == TYPE_DICTIONARY:
			UI.add_label(c, ("%s WIN - %s" % [" & ".join(res["winners"]), str(res["why"])]) if not res["winners"].is_empty() else str(res["why"]).to_upper(), 17, UI.GREEN)
			for n in res.get("notes", []):
				UI.add_label(c, str(n), 14, UI.MUTED)
		elif str(t["state"]) == "live" and t.get("mine", false):
			UI.add_label(c, "Your leg is in YOUR DUELS on the DUELS tab: PLAY NOW.", 15, UI.TEAL_L)
	var cc := UI.add_card(body, "dark")
	UI.add_label(cc, "CREW CUPS", 22, UI.AMBER)
	UI.add_label(cc, "Crew leaders publish a cup: game, rules preset, free entry, 4 or 8 places. Byes fill empty places.", 15, UI.MUTED, true)
	var g4 := duel_game
	var mkc := UI.add_button(cc, "PUBLISH A %s CUP (4 PLACES, OPEN)" % UI.game_name(g4).to_upper(), "amber", 46, 15)
	mkc.pressed.connect(func(): _post("/cup/create", {"game": g4, "preset": "standard", "size": 4, "open": true}, "Cup published."))
	for c2 in cr.get("cups", []):
		var k := UI.add_card(body, "stone")
		var cid := str(c2["id"])
		UI.add_label(k, "%s [%s]  -  %s, %s" % [str(c2["name"]), str(c2["crew"]), UI.game_name(str(c2["game"])), str(c2["preset_text"])], 18, UI.GOLD)
		UI.add_label(k, str(c2["terms"]), 14, UI.MUTED, true)
		UI.add_label(k, "Players (%d/%d): %s" % [c2["players"].size(), int(c2["size"]), ", ".join(c2["players"])], 15)
		var rn := 0
		for rnd in c2.get("rounds", []):
			rn += 1
			for p in rnd:
				UI.add_label(k, "R%d: %s vs %s%s%s" % [rn, p["a"], p["b"], ("  -> " + str(p["winner"])) if str(p["winner"]) != "" else "", ("  (" + str(p["note"]) + ")") if str(p["note"]) != "" else ""], 15, UI.CREAM)
		if str(c2["champion"]) != "":
			UI.add_label(k, "CHAMPION: %s" % str(c2["champion"]), 18, UI.GREEN)
		if str(c2["state"]) == "open":
			var kr := UI.add_row(k, 6)
			if not c2.get("mine", false):
				UI.add_button(kr, "JOIN", "teal", 44, 15).pressed.connect(func(): _post("/cup/join", {"id": cid}, "You're in the cup."))
			UI.add_button(kr, "START (HOST)", "amber", 44, 15).pressed.connect(func(): _post("/cup/start", {"id": cid}, "Cup started: round one is in YOUR DUELS."))
	var lc := UI.add_card(body, "deep")
	UI.add_label(lc, "CHAMPIONSHIPS", 22, UI.AMBER)
	var live: Array = ch.get("live", [])
	if live.is_empty():
		UI.add_label(lc, "No finals or team duels right now.", 16, UI.MUTED)
	for x in live:
		var row2 := UI.add_row(lc, 6)
		var l := UI.add_label(row2, "%s  (%s)" % [str(x["title"]), str(x["state"])], 16)
		l.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		var mid := str(x["id"])
		UI.add_button(row2, "FOLLOW", "teal", 44, 15).pressed.connect(func(): _champ(mid))


# B28: ordered snapshots; joining late shows everything so far, and watching never touches the duel.
func _champ(mid: String) -> void:
	sheet = true
	champ_id = mid
	champ_seq = 0
	UI.clear(body)
	UI.add_label(body, "LIVE FEED", 24, UI.GOLD)
	var feed_box := VBoxContainer.new()
	body.add_child(feed_box)
	var bk := UI.add_button(body, "BACK", "stone", 46, 16)
	bk.pressed.connect(func():
		champ_id = ""
		_close_sheet())
	while champ_id == mid and is_inside_tree():
		var r: Dictionary = await M.api.get_json("/champ/feed?id=%s&after=%d" % [mid, champ_seq])
		if r.get("ok", false):
			for sn in r.get("snapshots", []):
				champ_seq = maxi(champ_seq, int(sn["seq"]))
				UI.add_label(feed_box, "%d. %s" % [int(sn["seq"]), str(sn["text"])], 17, UI.GREEN if str(sn["kind"]) == "result" else UI.CREAM, true)
			if str(r.get("state", "")) != "active":
				break
		await get_tree().create_timer(3.0).timeout


# ------------------------------------------------------------------ tournaments
func _render_tournaments(r: Dictionary) -> void:
	UI.clear(body)
	UI.add_label(body, "Week %s. Entry 50 Emblems = 5 attempts. 10%% of entries is burned; the rest is the prize pot." % str(r["week"]), 18, UI.MUTED)
	for t in r["active"]:
		var card := UI.add_card(body, "dark")
		var g: String = t["game"]
		UI.add_label(card, "%s CUP" % UI.game_name(g).to_upper(), 24, UI.TEAL_L)
		UI.add_label(card, "Pot: %s Emblems   Players: %s" % [UI.n(t["pot"]), UI.n(t["players"])], 20, UI.GOLD)
		var top: Array = t["top"]
		for row in top.slice(0, 5):
			UI.add_label(card, "#%s  %s  -  %s" % [UI.n(row["place"]), row["username"], UI.n(row["score"])], 18)
		if t["my_best"] != null:
			UI.add_label(card, "Your best: %s (place %s)" % [UI.n(t["my_best"]), UI.n(t["my_place"])], 18, UI.WHITE)
		var left := int(t["my_attempts_left"])
		if left > 0:
			var pb := UI.add_button(card, "PLAY ATTEMPT (%d left)" % left, "amber", 58, 22)
			pb.pressed.connect(func(): _play("tournament", g, ""))
		else:
			var eb := UI.add_button(card, "ENTER - 50 EMBLEMS", "teal", 58, 22)
			eb.pressed.connect(func(): _enter(g))
	var recent: Array = r.get("recent", [])
	if not recent.is_empty():
		UI.add_label(body, "LAST RESULTS", 20, UI.AMBER)
		for t in recent:
			for p in t["payouts"]:
				UI.add_label(body, "%s %s: #%s %s won %s Emblems" % [t["week"], UI.game_name(t["game"]), UI.n(p["place"]), p["username"], UI.n(p["prize"])], 16, UI.MUTED)


func _enter(g: String) -> void:
	var r: Dictionary = await M.api.post("/tournament/enter", {"game": g})
	if r.get("ok", false):
		M.toast("Entered the %s Cup!" % UI.game_name(g), UI.GOLD)
		M.play("coin")
		M.refresh_profile()
	else:
		M.error_toast(r)
	await _refresh()


# ------------------------------------------------------------------ playing
func _play(mode: String, game: String, match_id: String) -> void:
	if playing:
		return
	var r: Dictionary
	if mode == "practice":
		r = await M.api.post("/practice/start", {"game": game})
		if not r.get("ok", false) and str(r.get("error", "")) == "network":
			r = {"ok": true, "id": "", "challenge": SkillGame.local_challenge(game), "offline": true}
			M.toast("Offline practice - your score will not be saved.", UI.AMBER)
	elif mode == "pvp":
		r = await M.api.post("/pvp/play", {"match_id": match_id})
	elif mode == "koth":
		r = await M.api.post("/koth/challenge", {"game": game})
	elif mode == "ghost":
		r = await M.api.post("/ghost/start", {"game": game, "username": match_id})
	else:
		r = await M.api.post("/tournament/start", {"game": game})
	if not r.get("ok", false):
		M.error_toast(r)
		await _refresh()
		return
	playing = true
	shell.visible = false
	var sg = SkillGame.new()
	sg.cid = "" if r.get("offline", false) else str(r.get("id", ""))
	add_child(sg)
	var heading: String = {"practice": "PRACTICE", "pvp": "DUEL", "tournament": "CUP ATTEMPT", "koth": "THRONE CHALLENGE",
		"ghost": "GHOST RACE"}[mode] + " - " + UI.game_name(game).to_upper()
	if mode == "ghost" and r.has("ghost"):
		heading += "  vs %s (%s)" % [str(r["ghost"]["username"]), UI.n(r["ghost"]["score"])]
	if game == "quickdraw":
		sg.duel_info = _duel_info(mode, r)
	sg.run(M, r["challenge"], heading)
	var result: Dictionary = await sg.finished
	remove_child(sg)
	sg.queue_free()
	shell.visible = true
	playing = false
	if result.is_empty():
		M.toast("Run abandoned." + (" It counts as 0 in a duel." if mode == "pvp" else ""), UI.AMBER)
		if mode == "pvp":
			await M.api.post("/pvp/forfeit", {"match_id": match_id})
		await _refresh()
		return
	if r.get("offline", false):
		var local := SkillGame.local_score(r["challenge"], result)
		M.toast("Offline score: %s (not saved)" % UI.n(local), UI.GOLD)
		await _refresh()
		return
	var path: String = {"practice": "/practice/submit", "pvp": "/pvp/submit", "tournament": "/tournament/submit",
		"koth": "/koth/submit", "ghost": "/ghost/submit"}[mode]
	var s: Dictionary = await M.api.post(path, {"id": r["id"], "result": result})
	if not s.get("ok", false):
		M.error_toast(s)
		await _refresh()
		return
	var msg := "Score %s - %s" % [UI.n(s["score"]), str(s["detail"])]
	if mode == "practice":
		M.tutorial_event("practice")
		if s.get("new_best", false):
			msg = "NEW PERSONAL BEST! " + msg
			M.play("rare")
		else:
			M.play("coin")
		var best: Dictionary = M.profile.get("best", {})
		best[game] = s["best"]
		M.profile["best"] = best
		var kn = s.get("knight")
		if kn != null and typeof(kn) == TYPE_DICTIONARY:
			if kn.has("reward"):
				var rw: Dictionary = kn["reward"]
				var parts := []
				for k in rw.keys():
					parts.append("%d %s" % [int(rw[k]), str(k)])
				M.toast("You beat the Training Knight! Purse: %s" % ", ".join(PackedStringArray(parts)), UI.GOLD)
				M.log_msg("Training Knight beaten (%d ms vs %d ms): %s." % [int(kn["avg"]), int(kn["target"]), ", ".join(PackedStringArray(parts))], UI.GOLD)
				M.daily["knight_done"] = true
				M.refresh_profile()
			elif not kn.get("done", false) and int(kn.get("avg", 9999)) < 9999:
				M.log_msg("The Training Knight was faster today: %d ms vs your %d ms." % [int(kn["target"]), int(kn["avg"])], UI.AMBER)
		for bc in s.get("bounties_claimed", []):
			M.toast("BOUNTY CLAIMED! +%s Emblems from %s" % [UI.n(bc["amount"]), str(bc["by"])], UI.GOLD)
			M.play("win")
	elif mode == "tournament":
		msg += "   (cup best improved)" if s.get("improved", false) else ""
		M.play("coin")
	elif mode == "koth":
		msg = ("YOU TOOK THE THRONE! " if s.get("crowned", false) else "The king holds. ") + msg
		M.play("win" if s.get("crowned", false) else "lose")
	elif mode == "ghost":
		msg = ("YOU BEAT %s'S GHOST! " % str(s["ghost_name"]) if s.get("won", false) else "The ghost wins this time. ") + msg + "  (ghost: %s)" % UI.n(s["ghost_score"])
		M.play("win" if s.get("won", false) else "lose")
	else:
		M.play("coin")
	M.toast(msg, UI.GOLD)
	M.vibrate(60)
	M.refresh_profile()
	if mode == "pvp" and game == "quickdraw":
		# if the other player already drew, show the whole sword fight now
		var rep: Dictionary = await M.api.get_json("/duels/replay?id=" + match_id)
		if rep.get("ok", false) and str(rep.get("state", "active")) != "active":
			await _sword_fight(rep)
			return
		M.toast("Your opponent hasn't drawn yet. Watch the sword fight from DUELS once they do.", UI.TEAL_L)
	await _refresh()


# Who you cross swords with in Quickdraw, and (when known) how fast they are each round.
func _duel_info(mode: String, r: Dictionary) -> Dictionary:
	var me_look: Dictionary = M.profile.get("appearance", {}).duplicate()
	me_look["win_streak"] = int(M.profile.get("win_streak", 0))
	me_look["crew_color"] = int(M.profile.get("crew_color", -1))
	var tier: String = str(M.world.hero.pick_tier) if M.world and M.world.hero else "iron"
	var rng := RandomNumberGenerator.new()
	rng.randomize()
	var knight_rts := []
	var kt := int(M.daily.get("knight_ms", 300))
	for i in range(5):
		knight_rts.append(clampi(kt + rng.randi_range(-30, 30), 180, 480))
	match mode:
		"ghost":
			var g: Dictionary = r.get("ghost", {})
			var res = g.get("result", {})
			return {"me_look": me_look, "me_tier": tier, "op_name": str(g.get("username", "Ghost")) + "'s ghost", "op_look": g.get("look", KNIGHT_LOOK),
				"op_rts": res.get("reactions", knight_rts) if typeof(res) == TYPE_DICTIONARY else knight_rts}
		"pvp":
			var o: Dictionary = r.get("opponent", {})
			return {"me_look": me_look, "me_tier": tier, "op_name": str(o.get("username", "Opponent")), "op_look": o.get("look", KNIGHT_LOOK), "op_rts": [],
				"rivalry": r.get("rivalry", {})}
		"koth":
			var t: Dictionary = r.get("throne", {})
			if t.get("king") == null:
				return {"me_look": me_look, "me_tier": tier, "op_name": "Empty throne", "op_look": KNIGHT_LOOK, "op_rts": knight_rts}
			# the throne keeps only the king's total, so the king fights at their average speed
			var avg := clampi(500 - int(t.get("score", 1000)) / 5, 150, 480)
			var rts := []
			for i in range(5):
				rts.append(clampi(avg + rng.randi_range(-25, 25), 140, 500))
			return {"me_look": me_look, "me_tier": tier, "op_name": "King " + str(t["king"]), "op_look": t.get("king_look", KNIGHT_LOOK), "op_rts": rts}
		_:
			return {"me_look": me_look, "me_tier": tier, "op_name": "Training Knight", "op_look": KNIGHT_LOOK, "op_rts": knight_rts}


# Full-screen replay of a finished Quickdraw duel, round by round.
func _sword_fight(rep: Dictionary) -> void:
	var sides: Array = rep.get("sides", [])
	if sides.size() < 2:
		await _refresh()
		return
	var mine: Dictionary = sides[0] if sides[0].get("me", false) else sides[1]
	var theirs: Dictionary = sides[1] if sides[0].get("me", false) else sides[0]
	var spectator: bool = not sides[0].get("me", false) and not sides[1].get("me", false)
	if spectator:
		mine = sides[0]
		theirs = sides[1]
	var a = mine.get("replay")
	var b = theirs.get("replay")
	if typeof(a) != TYPE_DICTIONARY or typeof(b) != TYPE_DICTIONARY or not a.has("reactions") or not b.has("reactions"):
		await _refresh()
		return
	playing = true
	shell.visible = false
	var box := VBoxContainer.new()
	box.size_flags_vertical = Control.SIZE_EXPAND_FILL
	add_child(box)
	UI.add_label(box, "QUICKDRAW DUEL - %s Emblems" % UI.n(rep.get("stake", 0)), 24, UI.GOLD)
	var dv = DuelView.new()
	box.add_child(dv)
	var mlook: Dictionary = mine.get("look", {})
	dv.setup(M, mlook, "iron", str(theirs.get("username", "Opponent")), theirs.get("look", KNIGHT_LOOK))
	dv.set_rivalry(rep.get("rivalry", {}))
	if int(rep.get("cheers", 0)) > 0:
		dv.cheers = int(rep["cheers"])
	dv.custom_minimum_size = Vector2(0, 560)
	if spectator:
		dv.me_name = str(mine.get("username", "A"))
		dv.names.get_child(0).text = dv.me_name
	var row := UI.add_row(box, 8)
	var skip := UI.add_button(row, "SKIP", "stone", 54, 20)
	var fill := Control.new()
	fill.size_flags_vertical = Control.SIZE_EXPAND_FILL
	box.add_child(fill)
	var st := {"done": false}          # lambdas capture locals by value, so share a dictionary
	skip.pressed.connect(func(): st["done"] = true)
	var res = rep.get("result")
	var final_w := ""
	if res != null and typeof(res) == TYPE_DICTIONARY and res.get("winner") != null:
		final_w = "me" if str(res["winner"]) == str(mine.get("username", "")) else "op"
	await get_tree().create_timer(0.8).timeout
	var fight := func(): await dv.replay(a["reactions"], b["reactions"], final_w)
	fight.call()
	while not st["done"] and is_instance_valid(dv):
		await get_tree().create_timer(0.25).timeout
		if dv.caption.text.ends_with("WINS THE DUEL!") or dv.caption.text.ends_with("wins the duel.") or dv.caption.text.begins_with("A draw"):
			skip.text = "CONTINUE"
	remove_child(box)
	box.queue_free()
	shell.visible = true
	playing = false
	await _refresh()


# ------------------------------------------------------------------ more: thrones, ghosts, bounties, best-of-3, watch
func _render_more() -> void:
	UI.clear(body)
	more_tabs = UI.add_tabs(body, ["thrones", "ghosts", "bounties", "series", "watch"], ["KING", "GHOSTS", "BOUNTY", "BEST OF 3", "WATCH"],
		func(k):
			more = k
			_refresh())
	UI.set_tab(more_tabs, more)
	match more:
		"thrones":
			var r: Dictionary = await M.api.get_json("/koth")
			if not r.get("ok", false) or tab != "more":
				return
			UI.add_label(body, "Beat the king's score to take the throne. Challengers pay 10 Emblems into the pot; when the king falls they keep 80%% of it and 20%% is burned.", 17, UI.MUTED)
			for t in r["thrones"]:
				var c := UI.add_card(body, "gold" if t["king"] == M.profile.get("username") else "dark")
				var g: String = t["game"]
				UI.add_label(c, "%s THRONE" % UI.game_name(g).to_upper(), 22, UI.TEAL_L)
				if t["king"] == null:
					UI.add_label(c, "Empty! The first score claims it for free.", 18, UI.GOLD)
				else:
					UI.add_label(c, "King: %s  -  score %s  -  pot %s Emblems  -  %s defenses" % [t["king"], UI.n(t["score"]), UI.n(t["pot"]), UI.n(t.get("defenses", 0))], 18, UI.GOLD)
				if t["king"] != M.profile.get("username"):
					var b := UI.add_button(c, "CHALLENGE (%s Emblems)" % (UI.n(t["entry"]) if t["king"] != null else "free"), "amber", 54, 20)
					b.pressed.connect(func(): _play("koth", g, ""))
				else:
					UI.add_label(c, "You hold this throne. Every failed challenge grows your pot.", 17, UI.GREEN)
		"ghosts":
			_game_grid(body, ghost_game, func(g: String):
				ghost_game = g
				_refresh())
			var r2: Dictionary = await M.api.get_json("/ghosts?game=" + ghost_game)
			if not r2.get("ok", false) or tab != "more":
				return
			UI.add_label(body, "Race the exact run another player set. Same challenge, their score to beat.", 17, UI.MUTED)
			if r2["ghosts"].is_empty():
				UI.add_label(body, "No ghosts yet. Set a score in practice to leave yours.", 18)
			for gh in r2["ghosts"]:
				var c2 := UI.add_card(body, "dark")
				UI.add_label(c2, "%s  -  %s  (%s)" % [gh["username"], UI.n(gh["score"]), gh["why"]], 20)
				var who: String = gh["username"]
				var rb := UI.add_button(c2, "RACE THIS GHOST", "teal", 50, 18)
				rb.pressed.connect(func(): _play("ghost", ghost_game, who))
		"bounties":
			var r3: Dictionary = await M.api.get_json("/bounties")
			if not r3.get("ok", false) or tab != "more":
				return
			UI.add_label(body, "Put Emblems on your best practice score. Anyone who beats it in practice takes the bounty (5% is burned). Unclaimed bounties come back after 7 days.", 17, UI.MUTED)
			var pc := UI.add_card(body, "stone")
			_game_grid(pc, bounty_game, func(g: String):
				bounty_game = g
				_refresh())
			var amt := UI.add_input(pc, "Bounty in Emblems (10 - 1000)")
			var post := UI.add_button(pc, "POST BOUNTY ON MY %s SCORE" % UI.game_name(bounty_game).to_upper(), "amber", 54, 18)
			post.pressed.connect(func(): _post("/bounty/post", {"game": bounty_game, "amount": int(amt.text)}, "Bounty posted!"))
			for b in r3["bounties"]:
				var c3 := UI.add_card(body, "gold" if not b["mine"] else "dark")
				UI.add_label(c3, "%s Emblems - beat %s's %s score of %s" % [UI.n(b["amount"]), b["by"], UI.game_name(b["game"]), UI.n(b["target"])], 19, UI.GOLD)
				UI.add_label(c3, "%s days left" % UI.n(float(b["ends_in"]) / 86400.0), 16, UI.MUTED)
				if not b["mine"]:
					var g3: String = b["game"]
					var tb := UI.add_button(c3, "TRY FOR IT (practice)", "teal", 48, 18)
					tb.pressed.connect(func(): _play("practice", g3, ""))
		"series":
			var r4: Dictionary = await M.api.get_json("/series")
			if not r4.get("ok", false) or tab != "more":
				return
			UI.add_label(body, "First to two wins takes the pot (5% burned). Challenge a friend; each game shows up in DUELS.", 17, UI.MUTED)
			for inv in r4["invites"]:
				var ic := UI.add_card(body, "gold")
				UI.add_label(ic, "%s wants a best-of-3 %s for %s Emblems" % [inv["from"], UI.game_name(inv["game"]), UI.n(inv["stake"])], 20, UI.GOLD)
				var row := UI.add_row(ic)
				var sid: String = inv["id"]
				var a := UI.add_button(row, "ACCEPT", "green", 50, 18)
				var sst := int(inv["stake"])
				a.pressed.connect(func(): _stake_post("/series/respond", {"id": sid, "accept": true}, sst, "Series on! Play game 1 in DUELS."))
				var d := UI.add_button(row, "DECLINE", "red", 50, 18)
				d.pressed.connect(func(): _post("/series/respond", {"id": sid, "accept": false}, "Declined."))
			var sc := UI.add_card(body, "stone")
			UI.add_label(sc, "CHALLENGE TO A BEST OF 3  (%s, %d Emblems)" % [UI.game_name(duel_game), duel_stake], 19, UI.AMBER)
			UI.add_label(sc, "Pick the game and stake in DUELS first.", 15, UI.MUTED)
			var nm := UI.add_input(sc, "Their username")
			var go_b := UI.add_button(sc, "SEND", "amber", 50, 18)
			go_b.pressed.connect(func(): _stake_post("/series/challenge", {"username": nm.text.strip_edges(), "game": duel_game, "stake": duel_stake}, duel_stake, "Best-of-3 challenge sent!"))
			for se in r4["series"]:
				var c4 := UI.add_card(body, "dark")
				var w: Dictionary = se["wins"]
				var line := "vs %s  -  %s  -  %s Emblems  -  " % [se["opponent"], UI.game_name(se["game"]), UI.n(se["stake"])]
				for k in w.keys():
					line += "%s %s  " % [k, UI.n(w[k])]
				UI.add_label(c4, line, 18)
				var st := str(se["state"])
				UI.add_label(c4, {"active": "Game %s in progress - play it in DUELS." % UI.n(se["games"]), "invited": "Waiting for them to accept.",
					"settled": "Winner: %s" % str(se.get("winner")) if se.get("winner") != null else "Draw - refunded."}.get(st, st), 17, UI.TEAL_L)
		"watch":
			var r5: Dictionary = await M.api.get_json("/duels/live")
			if not r5.get("ok", false) or tab != "more":
				return
			UI.add_label(body, "Duels being played right now and just finished. Tap one to watch the replay and react.", 17, UI.MUTED)
			for d in r5["duels"].slice(0, 25):
				var c5 := UI.add_card(body, "dark")
				var state := "LIVE (%d/2 played)" % int(d["played"]) if d["state"] == "active" else ("Winner: %s" % str(d["winner"]) if d["winner"] != null else "Draw")
				UI.add_label(c5, "%s vs %s  -  %s  -  %s Emblems" % [d["a"], d["b"], UI.game_name(d["game"]), UI.n(d["stake"])], 19)
				UI.add_label(c5, state + ("   %s reactions" % UI.n(d["reactions"]) if int(d["reactions"]) > 0 else ""), 16, UI.TEAL_L if d["state"] == "active" else UI.MUTED)
				var mid: String = d["id"]
				var vrow := UI.add_row(c5, 6)
				var vb := UI.add_button(vrow, "WATCH", "teal", 46, 18)
				vb.pressed.connect(func(): _show_replay(mid))
				var chb := UI.add_button(vrow, "CHEER (%d)" % int(d.get("cheers", 0)), "amber", 46, 18)
				chb.pressed.connect(func():
					var rr: Dictionary = await M.api.post("/duels/cheer", {"id": mid})
					if rr.get("ok", false):
						chb.text = "CHEERED (%d)" % int(rr["cheers"])
						chb.disabled = true
						M.play("coin", 1.3)
					else:
						M.error_toast(rr))


func _show_replay(mid: String) -> void:
	var r: Dictionary = await M.api.get_json("/duels/replay?id=" + mid)
	if not r.get("ok", false):
		M.error_toast(r)
		return
	UI.clear(body)
	var back := UI.add_button(body, "BACK", "stone", 50, 18)
	back.pressed.connect(func(): _refresh())
	UI.add_label(body, "%s DUEL - %s Emblems" % [UI.game_name(r["game"]).to_upper(), UI.n(r["stake"])], 24, UI.GOLD)
	for side in r["sides"]:
		var c := UI.add_card(body, "dark")
		UI.add_label(c, "%s  -  %s" % [side["username"], UI.n(side["score"]) if side["score"] != null else "not played yet"], 21, UI.TEAL_L)
		if side.get("detail") != null:
			UI.add_label(c, str(side["detail"]), 17, UI.MUTED)
		var rep = side.get("replay")
		if rep != null and typeof(rep) == TYPE_DICTIONARY:
			var bits := []
			if rep.has("reactions"):
				for x in rep["reactions"]:
					bits.append("early!" if int(x) < 0 else "%d ms" % int(x))
			elif rep.has("taps"):
				bits.append("%d strikes" % rep["taps"].size())
			elif rep.has("hits"):
				var n_hit := 0
				for h in rep["hits"]:
					if h.get("hit", false):
						n_hit += 1
				bits.append("%d of %d veins hit" % [n_hit, rep["hits"].size()])
			elif rep.has("reached"):
				bits.append("reached %d runes" % int(rep["reached"]))
			UI.add_label(c, "Round by round: " + ", ".join(bits), 17)
	var res = r.get("result")
	if res != null and res.get("winner") != null:
		UI.add_label(body, "WINNER: %s" % str(res["winner"]), 24, UI.GOLD)
	if int(r.get("cheers", 0)) > 0:
		UI.add_label(body, "%d spectators cheered this duel." % int(r["cheers"]), 18, UI.AMBER)
	var rv: Dictionary = r.get("rivalry", {})
	if rv.get("rival", false):
		UI.add_label(body, "RIVALS - your record: %d won, %d lost" % [int(rv["wins"]), int(rv["losses"])], 18, Color("#ff8a6a"))
	if str(r.get("game", "")) == "quickdraw" and str(r.get("state", "")) != "active":
		var fb := UI.add_button(body, "WATCH THE SWORD FIGHT", "amber", 60, 22)
		fb.pressed.connect(func(): _sword_fight(r))
	var er := UI.add_row(body, 6)
	for e in EMOTE_TEXT.keys():
		var eb := UI.add_button(er, EMOTE_TEXT[e], "stone", 48, 16)
		var ek: String = e
		eb.pressed.connect(func():
			var rr: Dictionary = await M.api.post("/duels/react", {"id": mid, "emote": ek})
			if rr.get("ok", false):
				M.toast("Sent: " + EMOTE_TEXT[ek], UI.TEAL_L)
				M.play("click"))
	var reacts: Array = r.get("reactions", [])
	if not reacts.is_empty():
		var t := ""
		for x in reacts.slice(-12):
			t += "%s: %s   " % [x["from"], EMOTE_TEXT.get(x["emote"], x["emote"])]
		UI.add_label(body, t, 16, UI.MUTED)
