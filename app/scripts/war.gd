extends Node
# City War on the phone: watches /war, pulls you into the Hollow Deep when your battle starts,
# draws the Crystal, banner posts and gates, and runs the sword: tap an enemy, a ring closes in,
# tap STRIKE in the gold band for a critical (the centre of the band is a perfect hit).
# The server times every ring and decides every hit; the phone only shows it.

const UI = preload("res://scripts/ui.gd")
const CITY_COL := {"ember": Color("#e0503c"), "tide": Color("#3c82e6")}
const CITY_NAME := {"ember": "EMBERHOLD", "tide": "TIDEMARK"}
const GOLD_BAND := [0.80, 0.97]
const PERFECT_BAND := [0.86, 0.91]

var M
var state := {}             # the latest /war answer's "war"
var phase := ""
var in_battle := false
var poll_t := 0.0
var busy := false
var hud: PanelContainer = null
var score_l: Label
var info_l: Label
var hp_bar: ProgressBar
var hp_l: Label
var gate_btn: Button
var block_btn: Button
var markers: Node3D = null
var post_nodes := []
var crystal_mat: StandardMaterial3D
var ring: Control = null
var ring_id := ""
var ring_d := 1.0
var ring_t0 := 0
var ring_target := ""
var last_events := {}
var result_shown := ""
var was_down := false
var zoom_before := 8.5
var pitch_before := 0.52


func setup(m) -> void:
	M = m


# ---------------------------------------------------------------- polling
func _process(delta: float) -> void:
	if M == null or M.api == null or str(M.api.token) == "" or M.profile.is_empty():
		return
	poll_t -= delta
	if ring != null:
		ring.queue_redraw()
		var frac := float(Time.get_ticks_msec() - ring_t0) / 1000.0 / ring_d
		if frac > 1.25:
			_strike()
	if poll_t > 0.0 or busy:
		return
	poll_t = _poll_every()
	_poll()


# Look again soon (after a sign-up, say), instead of waiting for the next slow poll.
func poke() -> void:
	poll_t = minf(poll_t, 0.3)


func _poll_every() -> float:
	if in_battle:
		return 0.5
	var st := str(state.get("state", ""))
	if st == "countdown" or (phase == "war_call" and M.city_signed):
		return 2.0
	if phase == "war_call":
		return 10.0
	return 60.0


func _poll() -> void:
	busy = true
	var r: Dictionary = await M.api.get_json("/war")
	busy = false
	if not r.get("ok", false):
		return
	var w: Dictionary = r.get("war", {})
	phase = str(w.get("phase", ""))
	M.city_signed = w.get("i_signed", false) == true
	state = w.get("war", {}) if typeof(w.get("war")) == TYPE_DICTIONARY else {}
	var st := str(state.get("state", ""))
	var me = state.get("me")
	var fighting: bool = st == "battle" and typeof(me) == TYPE_DICTIONARY and str(me.get("state", "")) != "gone"
	if st == "countdown" and M.city_signed:
		M.set_war_banner("THE WAR STARTS IN %ds - stay in town!" % int(state.get("go_in", 0)))
	elif phase == "war_call" and M.city_signed and st == "":
		var s: Dictionary = w.get("signed", {})
		M.set_war_banner("WAR CALL: Emberhold %d/%d  Tidemark %d/%d" % [int(s.get("ember", 0)), int(w.get("min", 2)), int(s.get("tide", 0)), int(w.get("min", 2))])
	elif phase == "war_call" and not M.city_signed and st in ["", "countdown"]:
		M.set_war_banner("THE WAR CALL IS OPEN! Sign up to fight for your city.")
	else:
		M.set_war_banner("")      # in battle the HUD shows the score
	poll_t = minf(poll_t, _poll_every())
	if fighting and not in_battle:
		_enter()
	elif in_battle and not fighting:
		_leave()
	if in_battle and typeof(me) == TYPE_DICTIONARY:
		var down := float(me.get("down", 0)) > 0
		if down and not was_down:
			_to_spawn()            # knocked out: the server put you back at your gate
		was_down = down
	if in_battle:
		_update_hud()
		_update_markers()
		_new_events()
	if st == "done" and result_shown != str(w.get("week", "")) and typeof(me) == TYPE_DICTIONARY:
		result_shown = str(w.get("week", ""))
		_show_result(w)


# ---------------------------------------------------------------- in and out of the Hollow Deep
func _enter() -> void:
	in_battle = true
	M.close_panel()
	M.world.show_area("hollow")
	var f: Dictionary = state.get("field", {})
	var city := str(state.get("my_city", "ember"))
	_to_spawn()
	# pull the camera back and up so the whole field fits above the battle panel
	zoom_before = M.world.cam_zoom
	pitch_before = M.world.cam_pitch
	M.world.set_zoom(maxf(zoom_before, 11.5))
	M.world.set_pitch(deg_to_rad(48.0))
	M.live.on_area("hollow")
	_build_markers(f)
	_build_hud()
	M.play("horn")
	M.vibrate_pattern("level")
	M.toast("TO WAR! Hold the Crystal. Tap an enemy to swing.", UI.GOLD)
	M.world.others.set_war_colors(true)


# Stand just inside your own gate (the start, and after a knockout), facing the Crystal.
func _to_spawn() -> void:
	var f: Dictionary = state.get("field", {})
	var city := str(state.get("my_city", "ember"))
	var g: Array = f.get("spawns", {}).get(city, f.get("gates", {}).get(city, [0, 1.5]))
	var c: Array = f.get("crystal", [0, 1.5])
	M.world._place_hero({"p": [g[0], 0, g[1]], "look": [c[0], 0, c[1]]})


func _leave() -> void:
	in_battle = false
	_cancel_ring()
	if hud != null:
		hud.queue_free()
		hud = null
	markers = null
	M.world.others.set_war_colors(false)
	M.world.show_area("town")
	M.world.set_zoom(zoom_before)
	M.world.set_pitch(pitch_before)


func _build_markers(f: Dictionary) -> void:
	markers = Node3D.new()
	M.world.area_root.add_child(markers)
	crystal_mat = _mat(Color("#bde8ff"), 1.6)
	var c: Array = f.get("crystal", [0, 1.5])
	var cr := MeshInstance3D.new()
	var pm := PrismMesh.new()
	pm.size = Vector3(0.9, 2.2, 0.9)
	cr.mesh = pm
	cr.material_override = crystal_mat
	cr.position = Vector3(c[0], 1.3, c[1])
	markers.add_child(cr)
	var ringm := MeshInstance3D.new()
	var tm := TorusMesh.new()
	tm.inner_radius = float(f.get("crystal_r", 2.2)) - 0.08
	tm.outer_radius = float(f.get("crystal_r", 2.2))
	ringm.mesh = tm
	ringm.material_override = _mat(Color("#bde8ff"), 0.6)
	ringm.position = Vector3(c[0], 0.05, c[1])
	markers.add_child(ringm)
	var lbl: Label3D = M.world._label3d("HEARTSEAM CRYSTAL", 22, Color("#bde8ff"))
	lbl.position = Vector3(c[0], 2.9, c[1])
	markers.add_child(lbl)
	post_nodes.clear()
	for p in f.get("posts", []):
		var pole := MeshInstance3D.new()
		var cy := CylinderMesh.new()
		cy.top_radius = 0.06
		cy.bottom_radius = 0.08
		cy.height = 2.4
		pole.mesh = cy
		pole.material_override = _mat(Color("#8a5a2b"), 0.0)
		pole.position = Vector3(p[0], 1.2, p[1])
		markers.add_child(pole)
		var flag := MeshInstance3D.new()
		var bm := BoxMesh.new()
		bm.size = Vector3(0.9, 0.6, 0.05)
		flag.mesh = bm
		var fm := _mat(Color("#cccccc"), 0.3)
		flag.material_override = fm
		flag.position = Vector3(p[0] + 0.48, 2.05, p[1])
		markers.add_child(flag)
		post_nodes.append(fm)
	for city in f.get("gates", {}).keys():
		var g: Array = f["gates"][city]
		var gate := MeshInstance3D.new()
		var gb := BoxMesh.new()
		gb.size = Vector3(0.4, 1.5, 2.6)
		gate.mesh = gb
		gate.material_override = _mat(CITY_COL.get(city, Color.WHITE), 0.4)
		gate.position = Vector3(g[0] + (-0.6 if g[0] < 0 else 0.6), 0.75, g[1])
		markers.add_child(gate)
		var gl: Label3D = M.world._label3d(CITY_NAME.get(city, city) + " GATE", 22, CITY_COL.get(city, Color.WHITE))
		gl.position = Vector3(gate.position.x, 2.1, g[1])
		markers.add_child(gl)


func _mat(c: Color, glow: float) -> StandardMaterial3D:
	var m := StandardMaterial3D.new()
	m.albedo_color = c
	if glow > 0.0:
		m.emission_enabled = true
		m.emission = c
		m.emission_energy_multiplier = glow
	return m


func _update_markers() -> void:
	if markers == null or not is_instance_valid(markers):
		return
	var cry = state.get("crystal")
	crystal_mat.emission = CITY_COL.get(str(cry), Color("#bde8ff"))
	crystal_mat.albedo_color = crystal_mat.emission
	var posts: Array = state.get("posts", [])
	for i in range(min(posts.size(), post_nodes.size())):
		var c: Color = CITY_COL.get(str(posts[i]), Color("#cccccc"))
		post_nodes[i].albedo_color = c
		post_nodes[i].emission = c


# ---------------------------------------------------------------- HUD
func _build_hud() -> void:
	hud = PanelContainer.new()
	hud.add_theme_stylebox_override("panel", UI.box(Color(0.08, 0.09, 0.11, 0.86), UI.AMBER, 3, 10))
	hud.set_anchors_and_offsets_preset(Control.PRESET_BOTTOM_WIDE)
	hud.offset_left = 10
	hud.offset_right = -10
	hud.offset_top = -330
	hud.offset_bottom = -10
	M.content.add_child(hud)
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 6)
	hud.add_child(v)
	score_l = UI.add_label(v, "", 24, UI.GOLD, true)
	info_l = UI.add_label(v, "", 17, UI.CREAM, true)
	info_l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	var hr := UI.add_row(v, 8)
	hp_l = UI.add_label(hr, "HP 100", 18, UI.WHITE)
	hp_bar = UI.add_bar(hr, 1.0, UI.TEAL, 18)
	hp_bar.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	var br := UI.add_row(v, 8)
	block_btn = UI.add_button(br, "BLOCK", "teal", 84, 26)
	gate_btn = UI.add_button(br, "HIT THEIR GATE", "amber", 84, 22)
	block_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	gate_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	block_btn.pressed.connect(_block)
	gate_btn.pressed.connect(func(): attack("gate"))
	UI.add_label(v, "Tap an enemy to swing, then tap STRIKE as the ring hits gold.", 15, UI.MUTED, true)


func _update_hud() -> void:
	if hud == null:
		return
	var sc: Dictionary = state.get("score", {})
	var left := int(state.get("left", 0))
	score_l.text = "EMBERHOLD %d  -  %d TIDEMARK    %d:%02d" % [int(sc.get("ember", 0)), int(sc.get("tide", 0)), left / 60, left % 60]
	var lines := PackedStringArray()
	var duel := int(state.get("duel", 0))
	if duel > 0:
		var ch: Dictionary = state.get("champs", {})
		lines.append("CHAMPION'S DUEL: %s vs %s (%ds). Everyone else waits at the gate." % [str(ch.get("ember", "?")), str(ch.get("tide", "?")), duel])
	var cry = state.get("crystal")
	lines.append("Crystal: %s" % (CITY_NAME.get(str(cry), "nobody yet")))
	var gt: Dictionary = state.get("gate", {})
	lines.append("Gates: Emberhold %d  -  Tidemark %d" % [int(gt.get("ember", 0)), int(gt.get("tide", 0))])
	var me: Dictionary = state.get("me", {})
	if str(me.get("state", "")) == "reserve":
		lines.append("You are in RESERVE. You step in when a teammate is knocked out.")
	if float(me.get("down", 0)) > 0:
		lines.append("KNOCKED OUT - back in %ds" % int(ceil(float(me["down"]))))
	lines.append("Your points %d  -  knockouts %d  -  crits %d" % [int(me.get("pts", 0)), int(me.get("kos", 0)), int(me.get("crits", 0))])
	info_l.text = "\n".join(lines)
	var hp := int(me.get("hp", 100))
	hp_l.text = "HP %d" % hp
	hp_bar.value = hp
	hp_bar.max_value = 100
	var f: Dictionary = state.get("field", {})
	var enemy := "tide" if str(state.get("my_city", "")) == "ember" else "ember"
	var g: Array = f.get("gates", {}).get(enemy, [99, 99])
	var hp_pos: Vector3 = M.world.hero.position
	gate_btn.visible = Vector2(hp_pos.x - float(g[0]), hp_pos.z - float(g[1])).length() < float(f.get("reach", 2.6)) + 2.0


func _new_events() -> void:
	for e in state.get("events", []):
		var key := "%s:%s:%s" % [str(e.get("t", "")), str(e.get("k", "")), str(e.get("x", ""))]
		if last_events.has(key):
			continue
		last_events[key] = true
		match str(e.get("k", "")):
			"ko":
				M.log_msg("KNOCKOUT: %s" % str(e.get("x", "")), UI.GOLD)
			"duel":
				M.log_msg("Champion's Duel: %s" % ("a draw" if str(e.get("x", "")) == "draw" else str(e.get("x", "")) + " wins and takes the Crystal"), UI.GOLD)
				M.play("horn")
			"gate":
				M.log_msg("%s's gate is broken!" % str(e.get("x", "")), UI.RED)
				M.play("boom")
			"left":
				M.log_msg("%s left the battle." % str(e.get("x", "")), UI.MUTED)


func _show_result(w: Dictionary) -> void:
	var win = state.get("winner")
	var mine := str(state.get("my_city", ""))
	var cover: Control = M._show_overlay()
	var box := UI.add_card(cover, "deep")
	var won: bool = str(win) == mine
	UI.add_label(box, "VICTORY!" if won else ("A DRAW" if win == null else "DEFEAT"), 40, UI.GOLD if won else UI.MUTED, true)
	var sc: Dictionary = state.get("score", {})
	UI.add_label(box, "Emberhold %d  -  %d Tidemark" % [int(sc.get("ember", 0)), int(sc.get("tide", 0))], 24, UI.WHITE, true)
	UI.add_label(box, ("Your city takes its share of the enemy treasury. Winners who fought get paid straight into their accounts." if won
		else "You still earned war marks for fighting. Dig hard this week: the losing city digs 15% faster."), 18, UI.CREAM, true).autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	UI.add_button(box, "BACK TO TOWN", "amber", 64, 24).pressed.connect(M._close_overlay)
	M.play("victory" if won else "lose")
	M.refresh_profile()


# ---------------------------------------------------------------- the sword
func attack(target: String) -> void:
	if not in_battle or ring != null:
		return
	var r: Dictionary = await M.api.post("/war/ring", {"target": target})
	if not r.get("ok", false):
		M.toast(str(r.get("message", "Can't swing now.")), UI.RED)
		return
	var rg: Dictionary = r["ring"]
	ring_id = str(rg["id"])
	ring_d = float(rg["d"])
	ring_t0 = Time.get_ticks_msec()
	ring_target = target
	_show_ring()
	M.play("click")


func _show_ring() -> void:
	ring = RingView.new()
	ring.war = self
	ring.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	ring.mouse_filter = Control.MOUSE_FILTER_STOP
	M.content.add_child(ring)
	ring.gui_input.connect(func(ev):
		if (ev is InputEventScreenTouch and ev.pressed) or (ev is InputEventMouseButton and ev.pressed):
			_strike())


func _cancel_ring() -> void:
	if ring != null:
		ring.queue_free()
		ring = null
	ring_id = ""


func _strike() -> void:
	if ring == null:
		return
	var dt := float(Time.get_ticks_msec() - ring_t0) / 1000.0
	var rid := ring_id
	_cancel_ring()
	var r: Dictionary = await M.api.post("/war/strike", {"id": rid, "dt": dt})
	if not r.get("ok", false):
		return
	var hit := str(r.get("hit", ""))
	match hit:
		"perfect":
			M.toast("PERFECT! %d" % int(r.get("dmg", 0)), UI.GOLD)
			M.play("rare")
			M.vibrate(60)
		"crit":
			M.toast("CRITICAL! %d" % int(r.get("dmg", 0)), UI.GOLD)
			M.play("anvil")
			M.vibrate(40)
		"normal":
			M.toast("Hit %d" % int(r.get("dmg", 0)), UI.WHITE)
			M.play("thud")
		"glance":
			M.toast("Too early - glancing blow %d" % int(r.get("dmg", 0)), UI.MUTED)
			M.play("thud", 0.8)
		"miss":
			M.toast("Missed!", UI.MUTED)
		"too_far":
			M.toast("They stepped out of reach.", UI.MUTED)
	if r.get("blocked", false):
		M.log_msg("Blocked! Half damage.", UI.TEAL_L)
	if r.get("ko") != null:
		M.toast("KNOCKOUT! %s" % str(r["ko"]), UI.GOLD)
		M.play("victory")
	var at = M.world.others.position_of(ring_target) if ring_target != "gate" else null
	if at != null:
		M.world._face(at)
	M.world.hero.emote("flex")


func _block() -> void:
	var r: Dictionary = await M.api.post("/war/block", {})
	if r.get("ok", false):
		M.toast("SHIELD UP", UI.TEAL_L)
		M.play("clink")


class RingView extends Control:
	var war

	func _draw() -> void:
		var c := size / 2.0
		var r0: float = min(size.x, size.y) * 0.32
		var r1: float = r0 * 0.22
		var frac := clampf(float(Time.get_ticks_msec() - war.ring_t0) / 1000.0 / war.ring_d, 0.0, 1.3)
		draw_rect(Rect2(Vector2.ZERO, size), Color(0, 0, 0, 0.25))
		var rg0: float = lerp(r0, r1, GOLD_BAND[0])
		var rg1: float = lerp(r0, r1, GOLD_BAND[1])
		draw_arc(c, (rg0 + rg1) / 2.0, 0, TAU, 64, Color(1.0, 0.8, 0.25, 0.55), abs(rg0 - rg1))
		var rp0: float = lerp(r0, r1, PERFECT_BAND[0])
		var rp1: float = lerp(r0, r1, PERFECT_BAND[1])
		draw_arc(c, (rp0 + rp1) / 2.0, 0, TAU, 64, Color(1.0, 0.95, 0.6, 0.95), abs(rp0 - rp1))
		var r: float = lerp(r0, r1, minf(frac, 1.0))
		draw_arc(c, r, 0, TAU, 64, Color.WHITE, 6.0)
		var f := ThemeDB.fallback_font
		draw_string(f, c + Vector2(-90, r0 + 60), "TAP TO STRIKE", HORIZONTAL_ALIGNMENT_CENTER, 180, 30, Color.WHITE)
