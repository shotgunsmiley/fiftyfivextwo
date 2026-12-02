extends VBoxContainer
# THE DEEP VEINS - skill mining.
# A marker sweeps the strike bar. Tap STRIKE while it is inside the zone:
# gold = perfect, bright teal = great, dark teal = good, outside = miss.
# Each vein has health. Ore and XP come from every good hit; while you mine, your phone also
# works as a network node, and node time is what earns new Emblems (paid every 10 minutes).

const UI = preload("res://scripts/ui.gd")

class StrikeBar extends Control:
	var ch := {}
	var t0 := 0
	var frozen := -1.0
	var result_q := ""

	func setup(c: Dictionary) -> void:
		ch = c
		t0 = Time.get_ticks_msec()
		frozen = -1.0
		result_q = ""

	func elapsed() -> int:
		return Time.get_ticks_msec() - t0

	func pos_at(t_ms: float) -> float:
		if ch.is_empty():
			return 0.0
		var phase := fposmod(t_ms / 1000.0 * float(ch["speed"]) + float(ch["offset"]), 2.0)
		return phase if phase <= 1.0 else 2.0 - phase

	func _process(_d: float) -> void:
		queue_redraw()

	func _draw() -> void:
		var w := size.x
		var h := size.y
		draw_rect(Rect2(0, 0, w, h), Color("#141518"))
		draw_rect(Rect2(4, 4, w - 8, h - 8), Color("#2b2724"))
		if ch.is_empty():
			return
		var c := float(ch["zone_center"])
		var z := float(ch["zone_width"])
		var bands := [[1.0, Color("#16655c")], [0.65, Color("#2A9D8F")], [0.3, Color("#FFC93C")]]
		for band in bands:
			var half: float = z / 2.0 * float(band[0])
			draw_rect(Rect2(4 + (c - half) * (w - 8), 6, half * 2.0 * (w - 8), h - 12), band[1])
		var p := frozen if frozen >= 0.0 else pos_at(float(elapsed()))
		var x := 4 + p * (w - 8)
		var mc := Color("#F5F5F2")
		if result_q == "miss":
			mc = Color("#E64C4C")
		elif result_q != "":
			mc = Color("#FFC93C")
		draw_rect(Rect2(x - 5, 0, 10, h), Color("#141518"))
		draw_rect(Rect2(x - 3, 2, 6, h - 4), mc)


var M
var bar: StrikeBar
var strike_btn: Button
var vein_label: Label
var hp_bar: ProgressBar
var info: Label
var result: Label
var node_label: Label
var streak_label: Label
var event_label: Label
var tier_btns := {}
var veins := []
var tier := 1
var challenge_id := ""
var active := false
var busy := false
var gen := 0
var broken_seen := {}     # gear slots already reported broken (so the warning shows once)
var daily_row: HBoxContainer
var cart_btn: Button
var chest_btn: Button
var crack_played := false
var sess := {}            # this visit to the mine, for the recap when you leave
# 1.5 steady swing: hands-free mining at about 40% while this screen stays open
var steady_btn: Button
var trial_btn: Button          # 1.7 D03: shown while a level trial holds you
var trial_ui = null
const Trial = preload("res://scripts/screens/trial.gd")
var fault_btn: Button          # 1.7 D07: Follow the Fault
var fault_ui = null
const Fault = preload("res://scripts/screens/fault.gd")
var ore_row: HBoxContainer
var more_row: HBoxContainer
var page_row: HBoxContainer
var swing_tab: Button
var jobs_tab: Button
var page := "swing"
var steady_label: Label
var steady_sid := ""
var steady_t := 0.0
var steady_busy := false
var steady_check: Button
var steady_check_id := ""
const MASTERY_COL := {"bronze": Color("#d08a50"), "silver": Color("#d8dde4"), "gold": Color("#ffd36b")}
const TRAIT_TXT := {"stubborn": "STUBBORN - tougher, +1 ore a hit", "rich": "RICH - +50% ore"}


func init(m) -> void:
	M = m
	size_flags_vertical = Control.SIZE_EXPAND_FILL
	add_theme_constant_override("separation", 10)
	page_row = UI.add_row(self, 6)
	swing_tab = UI.add_button(page_row, "SWING", "amber", 48, 18)
	jobs_tab = UI.add_button(page_row, "JOBS", "stone", 48, 18)
	swing_tab.pressed.connect(func(): _show_page("swing"))
	jobs_tab.pressed.connect(func(): _show_page("jobs"))
	var top := UI.add_row(self)
	vein_label = UI.add_label(top, "Coal Seam", 26, UI.GOLD)
	info = UI.add_label(top, "", 18, UI.MUTED)
	info.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	hp_bar = UI.add_bar(self, 1.0, UI.AMBER, 18)
	bar = StrikeBar.new()
	bar.custom_minimum_size = Vector2(0, 70)
	bar.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	bar.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(bar)
	strike_btn = UI.add_button(self, "STRIKE", "amber", 92, 38)
	strike_btn.button_down.connect(_on_strike)
	result = UI.add_label(self, "Tap a vein or pick one below. Strike when the marker is in the gold.", 20, UI.INK, true)
	var sr := UI.add_row(self, 6)
	streak_label = UI.add_label(sr, "", 19, UI.AMBER)
	event_label = UI.add_label(sr, "", 17, UI.GOLD)
	event_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	# the daily cart and weekly chest share the streak row, so the panel never grows
	daily_row = sr
	cart_btn = UI.add_button(sr, "CART!", "teal", 40, 16)
	cart_btn.custom_minimum_size = Vector2(120, 40)
	cart_btn.size_flags_horizontal = Control.SIZE_SHRINK_END
	cart_btn.pressed.connect(_claim_cart)
	chest_btn = UI.add_button(sr, "CHEST!", "amber", 40, 16)
	chest_btn.custom_minimum_size = Vector2(120, 40)
	chest_btn.size_flags_horizontal = Control.SIZE_SHRINK_END
	chest_btn.pressed.connect(_claim_chest)
	cart_btn.visible = false
	chest_btn.visible = false
	ore_row = UI.add_row(self, 6)
	for t in [1, 2, 3, 4]:
		# 62 tall so a locked vein can show "LOCKED" over its name on two lines
		var b := UI.add_button(ore_row, ["", "COAL", "IRON", "CRYSTAL", "VOID"][t], "stone", 62, 17)
		b.clip_text = false
		b.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		b.pressed.connect(func(): select_tier(t))
		tier_btns[t] = b
	more_row = UI.add_row(self, 6)
	var ex := UI.add_button(more_row, "EXPEDITION", "void", 46, 17)
	ex.pressed.connect(func(): M.open_expedition())
	var lk := UI.add_button(more_row, "UNDERGROUND LAKE", "teal", 46, 17)
	lk.pressed.connect(func(): M.open_lake())
	steady_btn = UI.add_button(more_row, "STEADY SWING", "stone", 46, 17)
	steady_btn.pressed.connect(_toggle_steady)
	fault_btn = UI.add_button(self, "FOLLOW THE FAULT (shared vein)", "red", 46, 17)
	fault_btn.pressed.connect(func():
		M.api.post("/loop/where", {"place": "fault"})
		fault_ui = Fault.new()
		fault_ui.open(M))
	trial_btn = UI.add_button(self, "PROVE IT", "red", 52, 19)
	trial_btn.visible = false
	trial_btn.pressed.connect(func():
		trial_ui = Trial.new()
		trial_ui.open(M))
	steady_label = UI.add_label(self, "", 16, UI.TEAL_L, true)
	steady_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	steady_label.visible = false
	steady_check = UI.add_button(self, "STILL MINING?", "amber", 64, 20)
	steady_check.top_level = true
	steady_check.custom_minimum_size = Vector2(240, 64)
	steady_check.visible = false
	steady_check.pressed.connect(_answer_check)
	node_label = UI.add_label(self, "", 17, UI.MUTED, true)
	node_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	M.node.status_changed.connect(func(text: String, color: Color):
		node_label.text = text
		node_label.add_theme_color_override("font_color", color))


func _fresh() -> bool:
	if bool(M.settings.get("coal_swung", false)):
		return false
	if int(M.profile.get("lifetime_blocks", 0)) > 0:
		return false
	var ore = M.profile.get("ore", {})
	if typeof(ore) == TYPE_DICTIONARY:
		for k in ore:
			if int(ore[k]) > 0:
				return false
	return true


func _show_page(p: String) -> void:
	page = "swing" if _fresh() else p
	var swing := page == "swing"
	bar.visible = swing
	strike_btn.visible = swing
	hp_bar.visible = swing
	result.visible = swing
	info.visible = swing
	if daily_row != null:
		daily_row.visible = swing
	ore_row.visible = not swing
	more_row.visible = not swing
	fault_btn.visible = not swing
	node_label.visible = not swing
	steady_label.visible = not swing and steady_label.text != ""
	jobs_tab.visible = not _fresh()
	page_row.visible = not _fresh()
	UI.style_button(swing_tab, "amber" if swing else "stone")
	UI.style_button(jobs_tab, "amber" if not swing else "stone")


func _apply_fresh() -> void:
	var fresh := _fresh()
	M.simple_mine = fresh
	if fresh:
		result.text = "Swing the coal."
		result.add_theme_color_override("font_color", UI.INK)
		page = "swing"
	_show_page(page)
	if M.loop_bar != null:
		M.loop_bar.visible = M.loop_bar.shown()


func on_open() -> void:
	active = true
	sess = {"t0": Time.get_ticks_msec(), "strikes": 0, "hits": 0, "veins": 0, "xp": 0, "gems": 0, "lucky": 0}
	_apply_layout()
	tier = int(M.settings.get("last_tier", tier))
	await _load_veins()
	if not _vein(tier).get("unlocked", false):
		tier = 1
	select_tier(tier, false)
	_apply_fresh()


func on_close() -> void:
	active = false
	if steady_sid != "":
		_steady_off("Steady swing stopped when you left the mine.")
		M.api.post("/mine/steady", {"action": "stop"})
	challenge_id = ""
	bar.setup({})
	M.world.hero.set_glow(false)
	M.simple_mine = _fresh()
	# A33: the visit recap comes from the server, which counted each confirmed strike once
	var gems := int(sess.get("gems", 0))
	sess = {}
	_visit_recap(gems)


func _visit_recap(gems: int) -> void:
	var r: Dictionary = await M.api.post("/mine/visit/end", {})
	var rc = r.get("recap")
	if not r.get("ok", false) or typeof(rc) != TYPE_DICTIONARY or int(rc.get("strikes", 0)) < 3:
		return
	var ores := []
	for k in (rc.get("ore", {}) as Dictionary).keys():
		ores.append("%d %s" % [int(rc["ore"][k]), str(k)])
	var line := "Mining visit: %s, %d strikes (%d%% hits), %d vein%s, +%d xp%s%s%s" % [str(rc["time"]), int(rc["strikes"]),
		int(100.0 * float(rc["hits"]) / maxf(1.0, float(rc["strikes"]))), int(rc["veins"]), "" if int(rc["veins"]) == 1 else "s", int(rc["xp"]),
		(", " + ", ".join(ores)) if not ores.is_empty() else "", (", +%d Emblems" % int(rc["emblems"])) if int(rc.get("emblems", 0)) > 0 else "",
		(", %d gem%s" % [gems, "" if gems == 1 else "s"]) if gems > 0 else ""]
	M.log_msg(line, UI.TEAL_L)
	if M.alerts != null:
		M.alerts.note("MINING VISIT", line, "WRITE IN DIARY", func(): M.sheets.open_diary(line))
	else:
		M.toast(line, UI.TEAL_L)


# One-thumb mode: the STRIKE button moves to the bottom of the panel, closest to the thumb.
func _apply_layout() -> void:
	var low: bool = M.settings.get("one_thumb", false)
	var want := get_child_count() - 1 if low else 3
	move_child(strike_btn, want)


func _claim_cart() -> void:
	cart_btn.disabled = true
	var r: Dictionary = await M.api.post("/cart/claim", {})
	cart_btn.visible = false
	if not r.get("ok", false):
		M.error_toast(r)
		return
	M.apply({"ore_inv": r["ore_inv"]})
	var parts := []
	for k in r["ore"].keys():
		parts.append("%d %s" % [int(r["ore"][k]), UI.ore_name(k).to_lower()])
	M.log_msg("The mine cart rattles in: %s." % ", ".join(PackedStringArray(parts)), UI.TEAL_L)
	M.play("coin")
	M.world.ore_fly(tier, 6)
	M.daily["cart_ready"] = false


func _claim_chest() -> void:
	chest_btn.disabled = true
	var r: Dictionary = await M.api.post("/chest/claim", {})
	chest_btn.visible = false
	if not r.get("ok", false):
		M.error_toast(r)
		return
	M.apply(r)
	var got: Dictionary = r["got"]
	var what := ("a %s dye" % str(got["dye"])) if got.has("dye") else ("a %s" % str(got.get("gem", "gem")))
	M.toast("WEEKLY CHEST: %s + 20 coal%s!" % [what, " + a satchel" if got.has("satchel") else ""], UI.GOLD)
	M.log_msg("You open the weekly chest: %s and 20 coal." % what, UI.GOLD)
	M.play("rare")
	M.vibrate_pattern("gem")
	M.world.level_up_fx(int(M.profile.get("level", 1)))
	M.daily["chest_ready"] = false


func _load_veins() -> void:
	var r: Dictionary = await M.api.get_json("/mine/veins")
	if not r.get("ok", false):
		M.error_toast(r)
		return
	veins = r["veins"]
	for v in veins:
		var t := int(v["id"])
		var b: Button = tier_btns[t]
		UI.style_button(b, "amber" if t == tier else ("stone" if v["unlocked"] else "dark"))
		var m := str(v.get("mastery", ""))
		b.text = ("" if v["unlocked"] else "LOCKED\n") + ["", "COAL", "IRON", "CRYSTAL", "VOID"][t] + {"bronze": " *", "silver": " **", "gold": " ***"}.get(m, "")
	info.text = "Veins today: %s" % UI.n(r.get("day_blocks", 0))
	cart_btn.visible = bool(r.get("cart_ready", false))
	cart_btn.disabled = false
	chest_btn.visible = bool(M.daily.get("chest_ready", false))
	chest_btn.disabled = false
	# Garrick's forecast, once a day
	var fc: Dictionary = r.get("forecast", {})
	var today := Time.get_date_string_from_system(true)
	if not fc.is_empty() and str(M.settings.get("forecast_day", "")) != today:
		M.settings["forecast_day"] = today
		M.save_settings()
		M.log_msg("Garrick: " + str(fc.get("say", "")), Color("#ffd36b"))
	if not fc.is_empty():
		event_label.text = "Today: +20%% %s" % str(fc.get("ore", "")) if event_label.text == "" else event_label.text


func _vein(t: int) -> Dictionary:
	for v in veins:
		if int(v["id"]) == t:
			return v
	return {}


func select_tier(t: int, walk: bool = true) -> void:
	var v := _vein(t)
	if v.is_empty():
		return
	if not v["unlocked"]:
		M.toast("%s is locked: %s" % [v["name"], v["locked_reason"]], UI.AMBER)
		M.play("buzz")
		return
	if steady_sid != "" and t != tier:
		M.api.post("/mine/steady", {"action": "stop"})
		_steady_off("Steady swing stopped when you changed veins. Tap STEADY SWING to start it here.")
	tier = t
	M.settings["last_tier"] = t
	for k in tier_btns.keys():
		var vv := _vein(k)
		UI.style_button(tier_btns[k], "amber" if k == tier else ("stone" if vv.get("unlocked", false) else "dark"))
	_vein_title(v)
	crack_played = false
	hp_bar.value = float(v["hp_left"]) / maxf(1.0, float(v["hp"]))
	if walk and M.world.area == "mine":
		M.world.walk_to(M.world.spot_for_vein(t), "vein")
	elif M.world.area == "mine":
		M.world.walk_to(M.world.spot_for_vein(t), "vein")
	_new_challenge()


func _vein_title(v: Dictionary) -> void:
	var tr := str(v.get("trait", ""))
	vein_label.text = str(v["name"]) + ("   [%s]" % tr.to_upper() if tr != "" else "")
	vein_label.add_theme_color_override("font_color", Color("#ff9a5a") if tr == "stubborn" else (Color("#7fe3d3") if tr == "rich" else UI.GOLD))


func _new_challenge() -> void:
	if not active:
		return
	gen += 1
	var my_gen := gen
	challenge_id = ""
	var r: Dictionary = await M.api.post("/mine/start", {"tier": tier})
	if not active or my_gen != gen:
		return
	if not r.get("ok", false):
		if str(r.get("error", "")) == "vein_locked":
			# usually a pickaxe that just broke: go back to the best vein still open
			await _load_veins()
			var best := 1
			for v in veins:
				if v.get("unlocked", false):
					best = maxi(best, int(v["id"]))
			M.toast("%s  Back to a vein you can mine." % str(r.get("message", "That vein is locked.")), UI.AMBER)
			M.log_msg("That vein needs better gear - mining the %s instead." % str(_vein(best).get("name", "coal seam")), UI.AMBER)
			if best != tier:
				select_tier(best)
			return
		M.error_toast(r)
		return
	challenge_id = str(r["id"])
	bar.setup(r["challenge"])
	_show_events(r.get("events", {}))
	strike_btn.disabled = false
	# A strike window lasts about 9 seconds; refresh it before it expires.
	await get_tree().create_timer(8.0).timeout
	if active and my_gen == gen and challenge_id != "" and not busy:
		_new_challenge()


func _process(dt: float) -> void:
	if active and trial_btn != null:
		var tr: Dictionary = M.profile.get("trial", {}) if typeof(M.profile.get("trial", {})) == TYPE_DICTIONARY else {}
		trial_btn.visible = tr.get("gated", false)
		if trial_btn.visible:
			trial_btn.text = Trial.button_text(tr)
	if steady_sid == "" or not active:
		return
	steady_t += dt
	if steady_t >= 5.0 and not steady_busy:
		steady_t = 0.0
		_steady_tick()


func _toggle_steady() -> void:
	M.play("click")
	if steady_sid != "":
		M.api.post("/mine/steady", {"action": "stop"})
		_steady_off("Steady swing off. Strike by hand for full ore.")
		return
	var r: Dictionary = await M.api.post("/mine/steady", {"action": "start", "tier": tier})
	if not r.get("ok", false):
		M.error_toast(r)
		return
	steady_sid = str(r.get("sid", ""))
	steady_t = 0.0
	UI.style_button(steady_btn, "teal")
	steady_btn.text = "STOP STEADY"
	steady_label.visible = true
	steady_label.text = "Steady swing: your miner swings on their own (about 40% of the ore and XP of striking by hand). Keep this screen open and answer \"Still mining?\" when it pops up."
	M.toast("Steady swing on.", UI.TEAL_L)


func _steady_off(msg: String) -> void:
	steady_sid = ""
	steady_check.visible = false
	UI.style_button(steady_btn, "stone")
	steady_btn.text = "STEADY SWING"
	if steady_label != null:
		steady_label.text = msg
		steady_label.visible = msg != ""


func _steady_tick() -> void:
	steady_busy = true
	var r: Dictionary = await M.api.post("/mine/steady", {"action": "tick", "sid": steady_sid})
	steady_busy = false
	if steady_sid == "":
		return
	if not r.get("ok", false):
		_steady_off(str(r.get("message", "Steady swing stopped.")))
		return
	if r.has("ore_inv"):
		M.profile["ore"] = r["ore_inv"]
	var got := int(r.get("ore_gained", 0))
	steady_label.text = "Steady swing: %s swings, +%s ore so far." % [UI.n(r.get("swings", 0)), UI.n(r.get("ore_total", 0))]
	if got > 0:
		info.text = "+%d %s" % [got, UI.ore_name(str(_vein(tier).get("ore", "coal")))]
	if r.has("stopped"):
		_steady_off(str(r["stopped"]))
		M.toast(str(r["stopped"]), UI.AMBER)
		return
	var chk = r.get("check")
	if chk is Dictionary:
		if steady_check_id != str(chk.get("id", "")) or not steady_check.visible:
			steady_check_id = str(chk.get("id", ""))
			var vs := get_viewport_rect().size
			var pos := Vector2(float(chk.get("x", 0.5)) * vs.x, float(chk.get("y", 0.5)) * vs.y) - steady_check.custom_minimum_size * 0.5
			steady_check.position = pos.clamp(Vector2.ZERO, vs - steady_check.custom_minimum_size)
			steady_check.visible = true
			M.play("buzz")
			M.vibrate(60)
	else:
		steady_check.visible = false


func _answer_check() -> void:
	steady_check.visible = false
	var r: Dictionary = await M.api.post("/mine/steady", {"action": "check", "sid": steady_sid, "id": steady_check_id})
	if not r.get("ok", false):
		_steady_off(str(r.get("message", "Steady swing stopped.")))
		M.error_toast(r)
	else:
		M.toast("Still mining!", UI.TEAL_L)


func _on_strike() -> void:
	if busy or not active:
		return
	if steady_sid != "":
		_steady_off("You picked up the pick yourself, so steady swing is off.")
	if challenge_id == "":
		_new_challenge()
		return
	var tap := bar.elapsed()
	if tap < 160:
		return
	busy = true
	strike_btn.disabled = true
	bar.frozen = bar.pos_at(float(tap))
	var cid := challenge_id
	challenge_id = ""
	gen += 1
	M.world.hero.swing()
	M.play_tier("clink", tier)
	var r: Dictionary = await M.api.post("/mine/strike", {"id": cid, "tap_ms": tap})
	busy = false
	if r.get("ok", false):
		M.node.note_strike()
		if str(r.get("quality", "miss")) != "miss":
			M.tutorial_event("strike")
	if not r.get("ok", false):
		if str(r.get("error", "")) != "too_fast":
			M.error_toast(r)
		await get_tree().create_timer(0.5).timeout
		_new_challenge()
		return
	_show_result(r)
	await get_tree().create_timer(0.55).timeout
	_new_challenge()


func _show_result(r: Dictionary) -> void:
	var q := str(r["quality"])
	bar.result_q = q
	var xp_before := int(M.profile.get("xp", 0))
	M.apply(r)
	var xp_gain := maxi(0, int(M.profile.get("xp", 0)) - xp_before)
	var colors := {"perfect": UI.GOLD, "great": UI.TEAL_L, "good": UI.TEAL, "miss": UI.RED}
	var text := q.to_upper() + "!"
	var w = M.world
	if r.get("flagged", false) and not M.profile.get("flagged", false):
		M.profile["flagged"] = true
		M.toast("Your account is under review: your tapping looked automated. Node pay is paused until a person checks it.", UI.RED)
	if r.get("taper", 1.0) < 1.0 and info.text.find("tired") < 0:
		info.text = "Long day: ore x%s" % str(r["taper"])
	w.hit_fx(tier, q)
	if not sess.is_empty():
		sess["strikes"] += 1
		sess["hits"] += 0 if q == "miss" else 1
		sess["xp"] += xp_gain
		sess["veins"] += 1 if r.get("cleared", false) else 0
		sess["gems"] += 1 if r.get("gem") != null else 0
	if q != "miss":
		# a second ping that rises with the quality, so you can hear a perfect without looking
		M.play("clink", {"perfect": 1.38, "great": 1.18, "good": 1.0}.get(q, 1.0))
		w.swing_trail(tier, q)
	if r.get("lucky", false):
		M.toast("LUCKY STRIKE!  Double ore", UI.GOLD)
		M.log_msg("A lucky strike - double ore!", UI.GOLD)
		M.play("rare")
		M.vibrate_pattern("gem")
		w.lucky_fx(tier)
		M.garrick_once("lucky", "Ha! Some days the rock just gives.")
	if int(r.get("first_perfect", 0)) > 0:
		w.float_text(w.hero.position + Vector3(0, 2.3, 0), "+25 first perfect today!", UI.GOLD, 2, 0.5, 1.6)
		M.log_msg("First perfect of the day: +25 xp.", UI.GOLD)
	var rh := int(r.get("rhythm", 0))
	w.hero.set_glow(rh > 0)
	if int(r.get("rally", 0)) >= 3 and str(event_label.text).find("RALLY") < 0:
		event_label.text = "CREW RALLY +10%"
		M.log_msg("Your crew is mining together: +10% ore.", UI.TEAL_L)
	if int(r.get("comeback", 0)) > 0:
		info.text = "Welcome back: double xp %d min" % maxi(1, int(r["comeback"]) / 60)
	if r.get("dye") != null:
		M.toast("You found %s DYE! Try it in ME > LOOK." % str(r["dye"]).to_upper(), UI.GOLD)
		M.log_msg("You found a pot of %s dye." % str(r["dye"]).to_lower(), UI.GOLD)
		M.play("rare")
	if q == "miss":
		text = "MISS - the pick glanced off the rock."
		M.play("thud")
		M.vibrate(15)
		w.hero.stumble()
	if q != "miss" and not bool(M.settings.get("coal_swung", false)):
		M.settings["coal_swung"] = true
		M.save_settings()
		_apply_fresh()
	var streak := int(r.get("streak", 0))
	# at a perfect-streak milestone the milestone line below is printed instead of the per-strike line
	var milestone: bool = q == "perfect" and streak in [10, 25, 50, 100]
	if q != "miss":
		var got := int(r["ore_gained"]) + int(r.get("bonus_ore", 0))
		text += "  +%s %s   (%s damage)" % [UI.n(got), UI.ore_name(str(r["ore"])), UI.n(r["damage"])]
		M.vibrate_pattern(q)
		w.ore_fly(tier, mini(got, 8))
		w.xp_drop(tier, xp_gain, got, UI.ore_name(str(r["ore"])).to_lower())
		if not milestone:
			M.log_msg("%s strike: +%d %s, +%d xp" % [q.capitalize(), got, UI.ore_name(str(r["ore"])).to_lower(), xp_gain], colors.get(q, UI.WHITE))
	w.vein_damage(tier, float(r["vein_hp"]) / maxf(1.0, float(r["vein_max"])))
	# the server caps the ore multiplier at x2.0; the display never shows more than that
	var combo := clampf(float(r.get("combo", 1.0)), 1.0, 2.0)
	w.set_combo(int(round((combo - 1.0) / 0.25)))
	if streak >= 3:
		var cs := str(snappedf(combo, 0.01))
		if cs.find(".") < 0:
			cs += ".0"
		streak_label.text = "STREAK %d  -  x%s ore" % [streak, cs] + ("  (MAX)" if combo >= 2.0 else "") + ("   RHYTHM +1" if rh > 0 else "")
	else:
		streak_label.text = ""
	if milestone:
		M.toast("%d PERFECT IN A ROW!" % streak, UI.GOLD)
		M.log_msg("%d perfect strikes in a row!" % streak, UI.GOLD)
		M.play("levelup", 1.2)
		w.level_up_fx(streak)
	if r.get("gem") != null:
		M.toast("A %s glitters in the rubble!  +1 gem" % str(r["gem"]).to_upper(), UI.GOLD)
		M.log_msg("You found a %s!" % str(r["gem"]), UI.GOLD)
		M.vibrate_pattern("gem")
		M.garrick_once("gem", "A gem! Keep it, trade it, or put it on your cabin shelf.")
		M.play("rare")
		M.vibrate(90)
	for b in r.get("new_badges", []):
		M.badge_toast(str(b))
	result.text = text
	result.add_theme_color_override("font_color", colors.get(q, UI.WHITE))
	hp_bar.value = float(r["vein_hp"]) / maxf(1.0, float(r["vein_max"]))
	var vs = r.get("vein_state")          # A35: the bar and the next milestone are the server's vein state
	if typeof(vs) == TYPE_DICTIONARY and vs.get("next_milestone") != null:
		vein_label.text = "%s   %d%%  -  %d more to %d clears" % [str(vs["name"]), int(vs["pct"]), int(vs["to_milestone"]), int(vs["next_milestone"])]
	if M.loop_bar != null:
		M.loop_bar.on_strike(r)
	if hp_bar.value < 0.25 and not crack_played and not r.get("cleared", false):
		crack_played = true
		M.play("thud", 0.55)          # the rock creaks: one or two more hits
	for v in veins:
		if int(v["id"]) == tier:
			v["hp_left"] = r["vein_hp"]
			v["hp"] = r["vein_max"]
			if r.get("cleared", false):
				var was_trait := str(v.get("trait", ""))
				v["trait"] = str(r.get("trait", ""))
				v["clears"] = int(r.get("clears", 0))
				crack_played = false
				_vein_title(v)
				if v["trait"] != "" and v["trait"] != was_trait:
					M.log_msg("The next vein looks %s." % TRAIT_TXT.get(v["trait"], v["trait"]).to_lower(), Color("#ff9a5a") if v["trait"] == "stubborn" else UI.TEAL_L)
				var c := int(v["clears"])
				if c in [100, 500, 2000]:
					var medal: String = {100: "BRONZE", 500: "SILVER", 2000: "GOLD"}[c]
					M.toast("%s MASTERY: %s (%d cleared)" % [medal, str(v["name"]).to_upper(), c], UI.GOLD)
					M.log_msg("You earned %s mastery of the %s." % [medal.to_lower(), str(v["name"]).to_lower()], UI.GOLD)
					_load_veins()
	if r.get("cleared", false):
		M.toast("VEIN CLEARED!  +%s EMBLEMS" % UI.n(r["emblems"]) if int(r["emblems"]) > 0 else "VEIN CLEARED!", UI.GOLD)
		M.play("coin")
		M.vibrate(80)
		w.vein_cleared(tier)
		M.log_msg("The %s is cleared. It grows back in a moment." % str(_vein(tier).get("name", "vein")).to_lower(), UI.GOLD)
		var qv = r.get("quest")
		if qv is Dictionary:
			if str(qv.get("step", "")) == "bring":
				M.log_msg("The Rift Below: that's 5 crystal veins. Take 150 crystal to Foreman Gutch.", UI.TEAL_L)
			else:
				M.log_msg("The Rift Below: %d of %d crystal veins." % [int(qv.get("veins", 0)), int(qv.get("veins_need", 5))], UI.TEAL_L)
	if r.get("level_up", false):
		M.toast("LEVEL UP!  Lv %s %s" % [UI.n(r["level"]), str(r["title"])], UI.GOLD)
		M.play("levelup")
		M.vibrate(120)
		w.level_up_fx(int(r["level"]))
		M.vibrate_pattern("level")
		M.garrick_once("level", "Look at you! Every few levels a new vein opens up.")
		M.log_msg("Congratulations - you reached mining level %s!" % UI.n(r["level"]), UI.GOLD)
		_load_veins()
	var gear: Dictionary = r.get("gear", {})
	for slot in gear.keys():
		var broken: bool = gear[slot].get("broken", false)
		if broken and not broken_seen.get(slot, false):
			M.toast("Your %s broke! Repair it at the Forge." % str(gear[slot]["name"]), UI.RED)
			M.garrick_once("broken", "Snapped it, did you? The Forge mends gear for ore.")
			M.log_msg("Your %s broke. Repair it at the Forge (mostly ore)." % str(gear[slot]["name"]).to_lower(), UI.RED)
		broken_seen[slot] = broken


func _show_events(ev: Dictionary) -> void:
	var h = ev.get("hidden_vein")
	var parts := []
	if ev.get("deep_dive", false):
		parts.append("WEEKEND DEEP DIVE x1.5")
	if h != null and typeof(h) == TYPE_DICTIONARY:
		parts.append("%s %s: %ss" % ["FROST GEODE" if h.get("kind") == "frost" else "GLITTER VEIN", ["", "COAL", "IRON", "CRYSTAL", "VOID"][int(h["tier"])], UI.n(h["ends_in"])])
		if M.world.area == "mine":
			M.world.set_hidden_vein(int(h["tier"]))
	elif M.world.area == "mine":
		M.world.set_hidden_vein(0)
	event_label.text = "  ".join(parts)
