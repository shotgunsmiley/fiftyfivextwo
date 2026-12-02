extends VBoxContainer
# PROFILE - your adventurer's look (option C: one hero, customisable), the
# cosmetics shop (an Emblem sink), stats, settings and log out.

const UI = preload("res://scripts/ui.gd")
const MD = preload("res://scripts/model_data.gd")
const SLOTS := [["body", "BODY", 2], ["skin", "SKIN", 5], ["face", "FACE", 6], ["hair_style", "HAIR", 8], ["hair_color", "HAIR COLOUR", 6],
	["top", "TOP", 4], ["shirt", "TOP COLOUR", 12], ["legs", "BOTTOM", 2], ["pants", "BOTTOM COLOUR", 4], ["accent", "TRIM", 5]]
const FREE := {"skin": [0, 1, 2, 3, 4], "face": [0, 1, 2, 3], "hair_style": [0, 1, 4, 5, 6, 7], "hair_color": [0, 1, 2], "shirt": [0, 1], "pants": [0, 1], "accent": [0],
	"body": [0, 1], "top": [0, 1, 2, 3], "legs": [0, 1]}
const NAMES := {"body": ["Male", "Female"], "top": ["Short-sleeve Shirt", "Long-sleeve Shirt", "Vest", "Bodice"], "legs": ["Trousers", "Long Skirt"],
	"hair_style": ["Short Crop", "Long", "Braided Crest", "Miner Mohawk", "Swept Fringe", "Bald", "Ponytail", "Bun"]}
const FACE_NAMES := ["Plain", "Freckles", "Moustache", "Short Beard", "Scarred Veteran", "Grand Beard"]
const DYE_NAMES := ["Gold", "Teal", "Rose", "Bone White", "Coal Black", "Ember"]
const TAUNTS := ["(none)", "May the faster hand win.", "I have been practising.", "Blink and you lose.", "Again? Fine.", "Steel never lies."]
const FEEDBACK_URL := "https://forms.gle/qquXV7ohLNqy4Ee2A"
const GEM_COL := {"amber": Color("#e8a040"), "garnet": Color("#c0304a"), "sapphire": Color("#3a6ad0"), "voidstone": Color("#a77cf0")}

var M
var tabs := {}
var tab := "look"
var body: VBoxContainer
var draft := {}
var shop := []


func init(m) -> void:
	M = m
	size_flags_vertical = Control.SIZE_EXPAND_FILL
	UI.add_title(self, "YOUR PROFILE", "")
	tabs = UI.add_tabs(self, ["look", "shop", "badges", "stats", "settings"], ["LOOK", "WARDROBE", "JOURNAL", "STATS", "MORE"], _set_tab)
	body = UI.add_scroll(self)


func on_open() -> void:
	draft = M.profile.get("appearance", {}).duplicate()
	_set_tab(tab)


func on_close() -> void:
	# put the hero back to the saved look if a preview was not saved
	M.hero_key = ""
	M.update_hud()


func _set_tab(t: String) -> void:
	tab = t
	UI.set_tab(tabs, t)
	UI.clear(body)
	match t:
		"look":
			_look()
		"shop":
			await _shop()
		"stats":
			_stats()
		"badges":
			_journal()
			await _badges()
		"settings":
			_settings()


func _owned(slot: String, v: int) -> bool:
	return FREE[slot].has(v) or M.profile.get("cosmetics", []).has("%s_%d" % [slot, v])


func _look() -> void:
	# your shown title and your duel taunt
	var tc := UI.add_card(body, "deep")
	var titles: Array = M.profile.get("titles", [])
	var cur := str(M.profile.get("shown_title", ""))
	var trow := UI.add_row(tc)
	UI.add_label(trow, "TITLE", 20, UI.AMBER)
	var tl := UI.add_label(trow, cur if cur != "" else "(level title)", 20, UI.GOLD, true)
	var tb := UI.add_button(trow, ">", "stone", 52, 24)
	tb.custom_minimum_size = Vector2(70, 52)
	tb.pressed.connect(func():
		var opts := [""] + titles
		var i := opts.find(cur)
		var nxt: String = opts[(i + 1) % opts.size()]
		var r: Dictionary = await M.api.post("/title", {"title": nxt})
		if r.get("ok", false):
			M.profile = r["profile"]
			M.update_hud()
			_set_tab("look")
		else:
			M.error_toast(r))
	var arow := UI.add_row(tc)
	UI.add_label(arow, "DUEL TAUNT", 20, UI.AMBER)
	var ti := int(M.profile.get("taunt", 0))
	UI.add_label(arow, TAUNTS[clampi(ti, 0, TAUNTS.size() - 1)], 17, UI.WHITE, true)
	var ab := UI.add_button(arow, ">", "stone", 52, 24)
	ab.custom_minimum_size = Vector2(70, 52)
	ab.pressed.connect(func():
		var r: Dictionary = await M.api.post("/taunt", {"taunt": (ti + 1) % TAUNTS.size()})
		if r.get("ok", false):
			M.profile["taunt"] = r["taunt"]
			_set_tab("look")
		else:
			M.error_toast(r))
	UI.add_label(body, "Changes preview on your adventurer right away. Locked styles are on the WARDROBE tab and at the Tailor; dyes are found while mining.", 18, UI.MUTED)
	for s in SLOTS:
		var slot: String = s[0]
		var count: int = s[2]
		var card := UI.add_card(body, "dark")
		var row := UI.add_row(card)
		UI.add_label(row, s[1], 20, UI.AMBER)
		var prev := UI.add_button(row, "<", "stone", 52, 24)
		prev.custom_minimum_size = Vector2(70, 52)
		var v := int(draft.get(slot, 0))
		var lock := "" if _owned(slot, v) else "  (locked)"
		var shown := "%d / %d" % [v + 1, count]
		if slot == "face":
			shown = FACE_NAMES[clampi(v, 0, FACE_NAMES.size() - 1)]
		elif NAMES.has(slot):
			shown = NAMES[slot][clampi(v, 0, NAMES[slot].size() - 1)]
		elif slot == "accent" and v == 4:
			shown = "Lantern Trim"
		elif slot == "shirt" and v >= 6:
			shown = DYE_NAMES[v - 6] + " Dye"
			if lock != "":
				lock = "  (find it)"
		var lab := UI.add_label(row, shown + lock, 20, UI.WHITE if lock == "" else UI.RED, true)
		var nxt := UI.add_button(row, ">", "stone", 52, 24)
		nxt.custom_minimum_size = Vector2(70, 52)
		prev.pressed.connect(func(): _step(slot, count, -1))
		nxt.pressed.connect(func(): _step(slot, count, 1))
	var save := UI.add_button(body, "SAVE LOOK", "amber", 64, 26)
	save.pressed.connect(_save_look)


func _step(slot: String, count: int, d: int) -> void:
	draft[slot] = posmod(int(draft.get(slot, 0)) + d, count)
	_preview()
	_set_tab("look")


func _preview() -> void:
	var gear: Dictionary = M.profile.get("gear", {})
	var pick := "starter"
	if gear.has("pickaxe") and not gear["pickaxe"].get("broken", false):
		pick = str(gear["pickaxe"]["tier"])
	M.world.build_hero(draft, pick)


func _save_look() -> void:
	for s in SLOTS:
		if not _owned(s[0], int(draft.get(s[0], 0))):
			M.toast("Buy the locked style on the WARDROBE tab first.", UI.AMBER)
			return
	var r: Dictionary = await M.api.post("/profile/appearance", {"appearance": draft})
	if r.get("ok", false):
		M.profile["appearance"] = r["appearance"]
		M.hero_key = ""
		M.update_hud()
		M.play("coin")
		M.toast("Look saved!", UI.GOLD)
	else:
		M.error_toast(r)


func _shop() -> void:
	if shop.is_empty():
		var r: Dictionary = await M.api.get_json("/shop")
		if not r.get("ok", false):
			M.error_toast(r)
			return
		shop = r["items"]
	if tab != "shop":
		return
	var wc := UI.add_card(body, "gold")
	UI.add_label(wc, "WARDROBE", 22, UI.GOLD)
	var ns := int(M.profile.get("satchels", 0))
	UI.add_label(wc, "Hats, capes, armour, belts and pickaxe looks. Wear what you've found%s." % (" - and you have %d Lost Satchel%s to open" % [ns, "" if ns == 1 else "s"] if ns > 0 else ""), 17, UI.CREAM)
	var wb := UI.add_button(wc, "OPEN WARDROBE", "amber", 60, 24)
	wb.pressed.connect(func(): M.open_panel("wardrobe"))
	UI.add_label(body, "STYLES", 20, UI.AMBER)
	UI.add_label(body, "Cosmetics only - they never change how the game plays. Emblems spent here are burned.", 18, UI.MUTED)
	var owned: Array = M.profile.get("cosmetics", [])
	for item in shop:
		var card := UI.add_card(body, "dark")
		var row := UI.add_row(card)
		UI.add_label(row, str(item["name"]), 22, UI.WHITE)
		var iid: String = item["id"]
		if owned.has(iid):
			UI.add_label(row, "OWNED", 18, UI.GREEN)
		else:
			var b := UI.add_button(row, "%s Emblems" % UI.n(item["price"]), "amber", 52, 20)
			b.custom_minimum_size = Vector2(150, 52)
			b.size_flags_horizontal = Control.SIZE_SHRINK_END
			b.disabled = float(M.profile.get("balance", 0)) < float(item["price"])
			b.pressed.connect(func(): _buy(iid))


func _buy(iid: String) -> void:
	var r: Dictionary = await M.api.post("/shop/buy", {"item": iid})
	if r.get("ok", false):
		M.profile["cosmetics"] = r["cosmetics"]
		M.apply({"balance": r["balance"]})
		M.play("rare")
		M.toast("Unlocked! Equip it on the LOOK tab.", UI.GOLD)
	else:
		M.error_toast(r)
	_set_tab("shop")


func _stats() -> void:
	var vc := UI.add_card(body, "teal")
	var gems: Dictionary = M.profile.get("gems", {})
	UI.add_label(vc, "Best streak: %s perfect strikes   -   Deepest expedition: floor %s" % [UI.n(M.profile.get("best_streak", 0)), UI.n(M.profile.get("deepest", 0))], 18, UI.TEAL_L)
	UI.add_label(vc, "Gems: %s amber, %s garnet, %s sapphire, %s voidstone   -   Fish caught: %s" % [UI.n(gems.get("amber", 0)), UI.n(gems.get("garnet", 0)),
		UI.n(gems.get("sapphire", 0)), UI.n(gems.get("voidstone", 0)), UI.n(M.profile.get("fish_total", 0))], 17)
	# personal records
	var pr: Dictionary = M.profile
	var rc := UI.add_card(body, "dark")
	UI.add_label(rc, "PERSONAL RECORDS", 20, UI.AMBER)
	var bestd: Dictionary = pr.get("best", {})
	var fishb: Dictionary = pr.get("fish_best", {})
	var big := ""
	var big_cm := 0
	for k in fishb.keys():
		if int(fishb[k]) > big_cm:
			big_cm = int(fishb[k])
			big = str(k)
	var clears: Dictionary = pr.get("vein_clears", {})
	var most := 0
	for k in clears.keys():
		most = maxi(most, int(clears[k]))
	for line in ["Best Quickdraw score: %s" % UI.n(bestd.get("quickdraw", 0)),
			"Longest perfect streak: %s" % UI.n(pr.get("best_streak", 0)),
			"Deepest expedition: floor %s" % UI.n(pr.get("deepest", 0)),
			("Biggest fish: %s, %d cm" % [big, big_cm]) if big != "" else "Biggest fish: none yet",
			"Most cleared vein: %s times" % UI.n(most),
			"Duel win streak now: %s   -   Training Knight beaten: %s times" % [UI.n(pr.get("win_streak", 0)), UI.n(pr.get("knight_wins", 0))],
			"Cabin likes: %s" % UI.n(pr.get("likes", 0))]:
		UI.add_label(rc, line, 18)
	var p: Dictionary = M.profile
	var c := UI.add_card(body, "deep")
	UI.add_label(c, str(p.get("username", "")), 30, UI.GOLD)
	UI.add_label(c, "Level %s %s  -  %s XP" % [UI.n(p.get("level", 1)), str(p.get("title", "")), UI.n(p.get("xp", 0))], 20)
	var crew = p.get("crew")
	if crew != null:
		UI.add_label(c, "Crew: [%s] %s" % [crew["tag"], crew["name"]], 20, UI.TEAL_L)
	UI.add_label(c, "Veins cleared: %s today, %s this week, %s total" % [UI.n(p.get("day_blocks", 0)), UI.n(p.get("week_blocks", 0)), UI.n(p.get("lifetime_blocks", 0))], 18)
	UI.add_label(c, "Duels: %s won, %s lost, %s drawn" % [UI.n(p.get("wins", 0)), UI.n(p.get("losses", 0)), UI.n(p.get("draws", 0))], 18)
	var ranks: Dictionary = p.get("ranks", {})
	var elo: Dictionary = p.get("elo", {})
	var best: Dictionary = p.get("best", {})
	for g in ["quickdraw", "sequence", "sniper", "strikeoff", "tempo", "cartrun", "oresort", "stack"]:
		UI.add_label(c, "%s: %s (%s), best %s" % [UI.game_name(g), str(ranks.get(g, "Bronze")), UI.n(elo.get(g, 1200)), UI.n(best.get(g))], 18, UI.MUTED)
	var luck: Dictionary = p.get("luck", {})
	UI.add_label(c, "Gambit Hall: %s bets, %s Emblems wagered, %s paid out" % [UI.n(luck.get("bets", 0)), UI.n(luck.get("wagered", 0)), UI.n(luck.get("paid", 0))], 18, UI.MUTED)
	if p.get("flagged", false):
		UI.add_label(c, "Your strikes are being capped at GOOD after an unusual run of perfect hits.", 18, UI.RED)
	await _node_card()


func _node_card() -> void:
	var c := UI.add_card(body, "dark")
	UI.add_label(c, "THIS PHONE AS A NODE", 24, UI.GOLD)
	var r: Dictionary = await M.api.get_json("/node/status")
	if not is_instance_valid(c) or tab != "stats":
		return
	if not r.get("ok", false):
		UI.add_label(c, str(r.get("message", "Node status unavailable.")), 18, UI.RED)
		return
	var when := "while you mine" if str(r["policy"]) == "while_mining" else ("whenever the app is open" if str(r["policy"]) == "always" else "(rewards paused)")
	UI.add_label(c, "Your phone signs a heartbeat every %ss and earns %s. %s units = 1 Emblem, paid every %s minutes." % [UI.n(r["interval"]), when, UI.n(r["units_per_emblems"]), UI.n(r.get("payout_minutes", 10))], 17, UI.MUTED)
	UI.add_label(c, "Today: %s / %s units    Total earned: %s Emblems    Next payout in %s min" % [UI.n(r["units_today"]), UI.n(r["daily_cap"]), UI.n(r["total_earned"]), UI.n(int(r["next_settlement_in"]) / 60)], 18)
	for n in r["nodes"]:
		var here: bool = str(n["node_id"]) == M.node.node_id
		var line := "%s%s  -  %s  -  %s units" % [str(n["label"]), "  (this phone)" if here else "", "ONLINE" if n["online"] else str(n["status"]).to_upper(), UI.n(n["units_total"])]
		UI.add_label(c, line, 17, UI.TEAL_L if n["online"] else UI.MUTED)
		UI.add_label(c, "Node id " + str(n["node_id"]).left(16) + "...", 14, UI.MUTED)
		if str(n["status"]) == "active":
			var nid := str(n["node_id"])
			var rm := UI.add_button(c, "REMOVE THIS NODE", "stone", 48, 16)
			rm.pressed.connect(func():
				var x: Dictionary = await M.api.post("/node/remove", {"node_id": nid})
				if x.get("ok", false):
					if nid == M.node.node_id:
						M.node.stop()
					M.toast("Node removed.")
				_set_tab("stats"))
	if M.node.ready_state == "removed" or M.node.node_id == "":
		var add := UI.add_button(c, "ADD THIS PHONE AS A NODE", "teal", 54, 18)
		add.pressed.connect(func():
			M.node.re_add()
			M.toast("Setting up this phone as a node...")
			await get_tree().create_timer(2.0).timeout
			_set_tab("stats"))
	var rw: Array = r["rewards"]
	if not rw.is_empty():
		UI.add_label(c, "Recent node rewards", 18, UI.GOLD)
		for x in rw.slice(0, 6):
			UI.add_label(c, "+%s Emblems for %s units" % [UI.n(x["emblems"]), UI.n(x["units"])], 16, UI.MUTED)
	# 1.7: the Solana devnet card is hidden (Emblems are for fun only, no blockchain)


# Emblems on Solana devnet: a test token minted only by node rewards, sent to your own wallet.
func _devnet_card() -> void:
	var r: Dictionary = await M.api.get_json("/solana/mine")
	if tab != "stats" or not r.get("ok", false) or not r.get("enabled", false):
		return
	var c := UI.add_card(body, "dark")
	UI.add_label(c, "Emblems ON SOLANA DEVNET", 24, UI.GOLD)
	UI.add_label(c, "A test token with no cash value. Each node reward is also minted as devnet Emblems to your own Solana wallet (Phantom or Solflare set to devnet). Your game Emblems stay separate.", 16, UI.MUTED)
	UI.add_label(c, "On chain: %s Emblems    Waiting: %s Emblems" % [UI.n(r["confirmed_emblems"]), UI.n(r["pending_emblems"])], 18)
	var cur = r.get("sol_wallet")
	var input := UI.add_input(c, "Paste your devnet wallet address")
	input.text = "" if cur == null else str(cur)
	var row := UI.add_row(c, 8)
	var save_btn := UI.add_button(row, "SAVE WALLET", "teal", 54, 18)
	save_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	save_btn.pressed.connect(func():
		var x: Dictionary = await M.api.post("/solana/wallet", {"address": input.text.strip_edges()})
		if x.get("ok", false):
			M.toast("Wallet saved. Waiting rewards will be minted within a minute or two.", UI.TEAL_L)
			_set_tab("stats")
		else:
			M.error_toast(x))
	if cur != null and r.get("wallet_explorer") != null:
		var view := UI.add_button(row, "VIEW ON EXPLORER", "stone", 54, 18)
		view.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		var url := str(r["wallet_explorer"])
		view.pressed.connect(func(): OS.shell_open(url))
	UI.add_label(c, "Emblems mint: %s" % str(r["mint"]), 14, UI.MUTED)


func _settings() -> void:
	var c := UI.add_card(body, "dark")
	if M.WORLD_PICKER:
		var wb := UI.add_button(c, "WORLD: %s  (SWITCH)" % ("World %d" % M.live.world if M.live.world != 0 else "none"), "teal", 60, 22)
		wb.pressed.connect(func(): M.choose_world())
		UI.add_label(c, "Two worlds share one map and your account. Switch to play with a different crowd.", 15, UI.MUTED)
	if M.is_mod:
		var mb := UI.add_button(c, "MODERATOR TOOLS", "amber", 60, 22)
		mb.pressed.connect(func(): M.open_panel("mod"))
		UI.add_label(c, "Reports, mute, kick, ban, announcements and the mod log.", 15, UI.MUTED)
	var lay := UI.add_button(c, "MENU LAYOUT", "amber", 60, 22)
	lay.pressed.connect(func(): M.open_panel("layout"))
	UI.add_label(c, "Pick what sits on the bottom bar, which side the X is on, and how tall each menu opens.", 15, UI.MUTED)
	var snd := UI.add_button(c, "SOUND: %s" % ("ON" if M.settings.get("sound", true) else "OFF"), "teal" if M.settings.get("sound", true) else "stone", 60, 22)
	snd.pressed.connect(func():
		M.settings["sound"] = not M.settings.get("sound", true)
		M.save_settings()
		M.play("coin")
		_set_tab("settings")
	)
	var vib := UI.add_button(c, "VIBRATION: %s" % ("ON" if M.settings.get("vibrate", true) else "OFF"), "teal" if M.settings.get("vibrate", true) else "stone", 60, 22)
	vib.pressed.connect(func():
		M.settings["vibrate"] = not M.settings.get("vibrate", true)
		M.save_settings()
		M.vibrate(60)
		_set_tab("settings")
	)
	UI.add_label(c, "Server: %s" % M.api.base_url, 16, UI.MUTED)
	var mus := UI.add_button(c, "MUSIC: %s" % ("ON" if M.settings.get("music", true) else "OFF"), "teal" if M.settings.get("music", true) else "stone", 60, 22)
	mus.pressed.connect(func():
		M.settings["music"] = not M.settings.get("music", true)
		M.save_settings()
		M.audio.refresh()
		_set_tab("settings"))
	var amb := UI.add_button(c, "AMBIENT SOUND: %s" % ("ON" if M.settings.get("ambience", true) else "OFF"), "teal" if M.settings.get("ambience", true) else "stone", 60, 22)
	amb.pressed.connect(func():
		M.settings["ambience"] = not M.settings.get("ambience", true)
		M.save_settings()
		M.audio.refresh()
		_set_tab("settings"))
	var thumb := UI.add_button(c, "ONE-THUMB MODE: %s" % ("ON" if M.settings.get("one_thumb", false) else "OFF"), "teal" if M.settings.get("one_thumb", false) else "stone", 60, 22)
	thumb.pressed.connect(func():
		M.settings["one_thumb"] = not M.settings.get("one_thumb", false)
		M.save_settings()
		_set_tab("settings"))
	UI.add_label(c, "One-thumb mode puts the STRIKE button at the bottom, nearest your thumb.", 15, UI.MUTED)
	var levels := [["NORMAL", 1.0], ["BRIGHT", 1.2], ["BRIGHTEST", 1.4]]
	var bi := clampi(int(M.settings.get("brightness_i", 0)), 0, 2)
	var br := UI.add_button(c, "BRIGHTNESS: %s" % levels[bi][0], "teal" if bi > 0 else "stone", 60, 22)
	br.pressed.connect(func():
		var nb := (bi + 1) % levels.size()
		M.settings["brightness_i"] = nb
		M.save_settings()
		M.world.set_brightness(float(levels[nb][1]))
		_set_tab("settings"))
	UI.add_label(c, "Brighter picture for dark screens or night time.", 15, UI.MUTED)
	# 1.5 graphics: AUTO starts on HIGH and drops to LOW by itself if the phone can't keep up
	var gq: String = str(M.settings.get("gfx", "auto"))
	var names := {"auto": "AUTO", "high": "HIGH", "low": "LOW"}
	var gl: String = "AUTO (LOW for now)" if gq == "auto" and M.world.gfx.low else names.get(gq, "AUTO")
	var gb := UI.add_button(c, "GRAPHICS: %s" % gl, "teal" if gq != "low" else "stone", 60, 22)
	gb.pressed.connect(func():
		var nq: String = {"auto": "high", "high": "low", "low": "auto"}.get(gq, "auto")
		M.settings["gfx"] = nq
		M.save_settings()
		M.world.gfx.set_quality(nq)
		_set_tab("settings"))
	UI.add_label(c, "HIGH adds soft glow on lamps and crystals, floating motes and fireflies, and finer ground. LOW is smoother on older phones.", 15, UI.MUTED)
	# paper style prototype: switch the look between the classic 3D one and paper cut-outs
	var art: String = str(M.settings.get("art", "classic"))
	var ab := UI.add_button(c, "ART STYLE: %s" % ("PAPER (PREVIEW)" if art == "paper" else "CLASSIC"), "teal" if art == "paper" else "stone", 60, 22)
	ab.pressed.connect(func():
		var na: String = "classic" if art == "paper" else "paper"
		M.settings["art"] = na
		M.save_settings()
		M.world.set_art_style(na)
		_set_tab("settings"))
	UI.add_label(c, "PAPER is an early preview of a storybook look: you as a paper cut-out miner in a painted town. Other people stay classic for now.", 15, UI.MUTED)
	var cb2 := UI.add_button(c, "CROWD TEST", "stone", 60, 22)
	cb2.pressed.connect(func():
		M.close_panel()
		var b = preload("res://scripts/paper/paper_bench.gd").new()
		M.add_child(b)
		b.start(M.world))
	UI.add_label(c, "Walks 1, 10, 25 and 50 extra people around you and measures the frame rate (about 45 seconds). Run it in each art style to compare.", 15, UI.MUTED)
	UI.add_label(c, "CAMERA", 18, UI.GOLD)
	UI.add_label(c, "Drag to turn and tilt. Pinch to zoom. Tap the minimap to face north, hold it to reset the view.", 15, UI.MUTED)
	for opt in [["cam_tall", "HIGH CAMERA"], ["cam_far", "EXTRA ZOOM"], ["cam_inv_yaw", "INVERT LEFT/RIGHT"], ["cam_inv_pitch", "INVERT UP/DOWN"]]:
		var key: String = opt[0]
		var on: bool = M.settings.get(key, false)
		var cb := UI.add_button(c, "%s: %s" % [opt[1], "ON" if on else "OFF"], "teal" if on else "stone", 60, 22)
		cb.pressed.connect(func():
			M.settings[key] = not M.settings.get(key, false)
			M.save_settings()
			M.apply_camera_settings()
			_set_tab("settings"))
	UI.add_label(c, "High camera lets you look almost straight down. Extra zoom lets you get closer and pull further out.", 15, UI.MUTED)
	var ph := UI.add_button(c, "PHOTO MODE", "amber", 54, 20)
	ph.pressed.connect(func(): M.photo_mode())
	var intro := UI.add_button(c, "REPLAY THE INTRO", "stone", 54, 20)
	intro.pressed.connect(func():
		M.close_panel()
		M.go("town")
		await M.world.play_intro())
	var ic := UI.add_card(body, "teal")
	UI.add_label(ic, "INVITE A FRIEND", 20, UI.TEAL_L)
	UI.add_label(ic, "Your invite code: %s" % str(M.profile.get("invite_code", "")), 22, UI.GOLD)
	UI.add_label(ic, "When a friend signs up with your code and reaches level 5, you both get the Lantern Trim.", 16, UI.MUTED)
	var cp := UI.add_button(ic, "COPY CODE", "teal", 50, 18)
	cp.pressed.connect(func():
		DisplayServer.clipboard_set(str(M.profile.get("invite_code", "")))
		M.toast("Invite code copied!", UI.TEAL_L))
	if int(M.profile.get("level", 1)) < 5:
		var mc := UI.add_card(body, "dark")
		UI.add_label(mc, "FIND A MENTOR", 20, UI.AMBER)
		UI.add_label(mc, "Name a level 15+ player as your mentor. When you reach level 10 they earn the Mentor badge.", 16, UI.MUTED)
		var mn := UI.add_input(mc, "Mentor's username")
		var mb := UI.add_button(mc, "SET MENTOR", "amber", 50, 18)
		mb.pressed.connect(func():
			var rr: Dictionary = await M.api.post("/mentor", {"username": mn.text.strip_edges()})
			if rr.get("ok", false):
				M.toast("%s is now your mentor!" % str(rr["mentor"]), UI.GOLD)
			else:
				M.error_toast(rr))
	var c2 := UI.add_card(body, "dark")
	UI.add_label(c2, "fiftyfiveXtwo v%s. Emblems are an in-game balance earned by mining and by your phone acting as a node while you mine. It cannot be bought, sold or cashed out." % str(ProjectSettings.get_setting("application/config/version", "1.0.0")), 16, UI.MUTED)
	var fb := UI.add_button(c2, "SEND FEEDBACK", "teal", 54, 20)
	fb.pressed.connect(func(): OS.shell_open(FEEDBACK_URL))
	UI.add_label(c2, "Found a bug or have an idea? Tell us in a short form.", 15, UI.MUTED)
	var tut := UI.add_button(c2, "SHOW THE TUTORIAL AGAIN", "stone", 50, 18)
	tut.pressed.connect(func():
		await M.api.post("/me/flags", {"tutorial": false})
		await M.api.post("/me/onboard", {"reset": true})    # 1.7: ask the first question again
		M.profile["tutorial"] = false
		if M.profile.has("onboard"):
			M.profile["onboard"]["choice"] = ""
		M.close_panel()
		M.enter_game(M.profile))
	var out := UI.add_button(c2, "LOG OUT", "red", 60, 22)
	out.pressed.connect(func(): M.close_panel(); M.logout())
	_test_server_card()


# 1.7: only on a test server (its /health says test_server): reset this account to a known start.
func _test_server_card() -> void:
	var h: Dictionary = await M.api.get_json("/health")
	if not bool(h.get("test_server", false)) or not is_inside_tree():
		return
	var tc := UI.add_card(body, "teal")
	UI.add_label(tc, "TEST SERVER", 20, UI.TEAL_L)
	UI.add_label(tc, "You are on the test server (%s, save schema %d). Test Emblems only, no cash value." % [M.api.base_url.replace("https://", ""), int(h.get("schema", 0))], 15, UI.MUTED)
	var rb := UI.add_button(tc, "RESET MY TEST ACCOUNT", "teal", 54, 19)
	rb.pressed.connect(func():
		var r: Dictionary = await M.api.post("/test/reset_me", {})
		if r.get("ok", false):
			M.apply(r)
			M.toast(str(r.get("message", "Reset.")), UI.TEAL_L)
		else:
			M.error_toast(r))
	UI.add_label(tc, "Sets you to 100 fresh, 0 eligible, clears your receipts and shows the stakes card again.", 15, UI.MUTED)
	UI.add_label(tc, "Shortcut for your newest active duel (instead of playing both runs):", 15, UI.MUTED)
	var fr := UI.add_row(tc, 6)
	for res in ["win", "loss", "draw"]:
		var fb2 := UI.add_button(fr, res.to_upper(), "stone", 48, 17)
		fb2.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		fb2.pressed.connect(func():
			var r2: Dictionary = await M.api.post("/test/finish_duel", {"result": res})
			if r2.get("ok", false):
				M.toast("Duel settled as a %s. See SAND DUEL > DUELS." % res, UI.TEAL_L)
				M.refresh_profile()
			else:
				M.error_toast(r2))


# The journal: everything you can find, with blanks for what you have not found yet.
func _journal() -> void:
	var p: Dictionary = M.profile
	var j := UI.add_card(body, "deep")
	UI.add_label(j, "MINER'S JOURNAL", 22, UI.GOLD)
	var gems: Dictionary = p.get("gems", {})
	UI.add_label(j, "GEMS", 18, UI.AMBER)
	for g in p.get("gem_names", ["amber", "garnet", "sapphire", "voidstone"]):
		var n := int(gems.get(g, 0))
		UI.add_label(j, ("  %s  x%d" % [str(g).capitalize(), n]) if n > 0 else "  ? ? ?", 18, GEM_COL.get(g, UI.WHITE) if n > 0 else UI.MUTED)
	UI.add_label(j, "FISH (record size, weight)", 18, UI.AMBER)
	var fb: Dictionary = p.get("fish_best", {})
	var caught: Dictionary = p.get("fish", {})
	for f in p.get("fish_names", []):
		if fb.has(f):
			var cm := int(fb[f])
			var grams := int(0.012 * cm * cm * cm)
			UI.add_label(j, "  %s - %d cm, %s g  (caught %d)" % [f, cm, UI.n(grams), int(caught.get(f, 0))], 17, UI.TEAL_L)
		else:
			UI.add_label(j, "  ? ? ?", 17, UI.MUTED)
	UI.add_label(j, "DYES", 18, UI.AMBER)
	var dyes: Array = p.get("dyes", [])
	var parts := []
	for k in range(DYE_NAMES.size()):
		parts.append(DYE_NAMES[k] if dyes.has(k) else "?")
	UI.add_label(j, "  " + ", ".join(PackedStringArray(parts)), 17, UI.WHITE)
	UI.add_label(j, "VEIN MASTERY (bronze 100, silver 500, gold 2,000 cleared)", 18, UI.AMBER)
	var vc: Dictionary = p.get("vein_clears", {})
	for t in [1, 2, 3, 4]:
		var n := int(vc.get(str(t), 0))
		var medal := "gold" if n >= 2000 else ("silver" if n >= 500 else ("bronze" if n >= 100 else "-"))
		UI.add_label(j, "  %s: %s cleared  (%s)" % [["", "Coal Seam", "Iron Vein", "Crystal Grotto", "Void Rift"][t], UI.n(n), medal], 17)
	# v5.5: the monsters you have fought in the town square
	UI.add_label(j, "BESTIARY (monsters of the square)", 18, UI.AMBER)
	var book: Dictionary = p.get("bestiary", M.bestiary)
	var names := {"golem": "Rock Golem", "wyrm": "Cave Wyrm", "spider": "Crystal Spider", "wraith": "Void Wraith", "drake": "Ember Drake"}
	for mk in ["golem", "wyrm", "spider", "wraith", "drake"]:
		var b: Dictionary = book.get(mk, {})
		var nm := str(M.boss_book.get(mk, {}).get("name", names[mk]))
		if b.is_empty():
			UI.add_label(j, "  ? ? ?", 17, UI.MUTED)
		else:
			UI.add_label(j, "  %s - %d defeated, %d got away, best fight %s damage" % [nm, int(b.get("kills", 0)), int(b.get("escapes", 0)), UI.n(b.get("best_dmg", 0))], 17, UI.TEAL_L if int(b.get("kills", 0)) > 0 else UI.WHITE)


func _badges() -> void:
	var r: Dictionary = await M.api.get_json("/badges")
	if not r.get("ok", false) or tab != "badges":
		return
	UI.clear(body)
	_journal()
	var row := UI.add_row(body, 6)
	var home := UI.add_button(row, "MY CABIN", "amber", 56, 20)
	home.pressed.connect(func(): M.go("cabin"))
	var share := UI.add_button(row, "SHARE MY PROFILE", "teal", 56, 20)
	share.pressed.connect(func(): M.share_card({"kind": "profile"}))
	UI.add_label(body, "PETS - earned, never bought", 20, UI.AMBER)
	var info: Dictionary = r["pet_info"]
	var pets: Array = r["pets"]
	for k in info.keys():
		var c := UI.add_card(body, "gold" if r["pet"] == k else "dark")
		var have: bool = pets.has(k)
		UI.add_label(c, "%s  -  %s" % [info[k]["name"], "EQUIPPED" if r["pet"] == k else ("earned" if have else "locked")], 20, UI.TEAL_L if have else UI.MUTED)
		UI.add_label(c, "How: " + str(info[k]["how"]), 16, UI.MUTED)
		if have:
			var pk: String = k if r["pet"] != k else ""
			var b := UI.add_button(c, "PUT AWAY" if r["pet"] == k else "TAKE ALONG", "amber", 46, 18)
			b.pressed.connect(func():
				var rr: Dictionary = await M.api.post("/pet", {"pet": pk})
				if rr.get("ok", false):
					M.profile["pet"] = rr["pet"]
					M.update_hud()
				_set_tab("badges"))
	var earned := {}
	for b in r["badges"]:
		earned[b["id"]] = b
	UI.add_label(body, "BADGES  (%d of %d)" % [earned.size(), r["all"].size()], 20, UI.AMBER)
	if int(r.get("secret_left", 0)) > 0:
		UI.add_label(body, "...and %d secret badges nobody talks about." % int(r["secret_left"]), 17, UI.VOID)
	for b in r["all"]:
		var got: bool = earned.has(b["id"])
		var row2 := UI.add_row(body, 8)
		UI.add_icon(row2, "trophy" if got else "star", 34)
		UI.add_label(row2, "%s  -  %s" % [b["name"], b["desc"]], 18, UI.GOLD if got else UI.MUTED)
