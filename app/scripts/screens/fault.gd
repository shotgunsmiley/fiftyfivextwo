extends RefCounted
# 1.7 phase 3, D07 FOLLOW THE FAULT: a shared vein with a seeded fracture map. Pick a face, strike
# cells, and follow the cues (which way the fault runs, how close it sounds, a buzz to match) to
# the fault line. Strikes loosen ore you keep only when you EXTRACT; every strike shakes the vein,
# so SHORE it with coal before it gives way. When two miners find the fault on opposite faces a
# pocket opens between them, and it opens once for the pair. Opens as a pop-up.

const UI = preload("res://scripts/ui.gd")
const GRID := 5

var M
var head: Label
var info: Label
var cue_label: Label
var stab: ProgressBar
var loose_label: Label
var faces_label: Label
var face := "north"
var face_btns := {}
var cells := []
var extract_btn: Button
var shore_btn: Button
var pocket_btn: Button
var state := {}
var busy := false
var alive := true


func open(m) -> void:
	M = m
	var v: Control = M._show_overlay()
	v.tree_exiting.connect(func(): alive = false)
	var card := UI.add_card(v, "deep")
	head = UI.add_label(card, "THE FAULT VEIN", 28, UI.GOLD, true)
	info = UI.add_label(card, "Strike a cell and listen: the crack tells you which way the fault runs and how close it is. Strikes loosen ore you keep when you EXTRACT. Every strike shakes the vein; shore it before it gives way.", 16, UI.CREAM, true)
	var fr := UI.add_row(card, 6)
	for f in ["north", "south"]:
		var b := UI.add_button(fr, f.to_upper() + " FACE", "stone", 48, 18)
		b.pressed.connect(_pick_face.bind(f))
		face_btns[f] = b
	faces_label = UI.add_label(card, "", 15, UI.TEAL_L, true)
	UI.add_label(card, "STABILITY", 14, UI.AMBER)
	stab = UI.add_bar(card, 1.0, UI.AMBER, 14)
	var grid := GridContainer.new()
	grid.columns = GRID
	grid.add_theme_constant_override("h_separation", 6)
	grid.add_theme_constant_override("v_separation", 6)
	grid.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	card.add_child(grid)
	for y in GRID:
		for x in GRID:
			var c := UI.add_button(grid, "", "stone", 76, 18)
			c.custom_minimum_size = Vector2(0, 76)
			c.button_down.connect(_strike.bind(x, y))
			cells.append(c)
	cue_label = UI.add_label(card, "Pick a face, then strike.", 20, UI.WHITE, true)
	loose_label = UI.add_label(card, "", 17, UI.TEAL_L, true)
	var ar := UI.add_row(card, 6)
	extract_btn = UI.add_button(ar, "EXTRACT", "green", 56, 20)
	extract_btn.pressed.connect(_extract)
	shore_btn = UI.add_button(ar, "SHORE (2 coal)", "amber", 56, 18)
	shore_btn.pressed.connect(_shore)
	pocket_btn = UI.add_button(card, "OPEN THE POCKET", "void", 64, 22)
	pocket_btn.visible = false
	pocket_btn.pressed.connect(_pocket)
	var close := UI.add_button(card, "LEAVE THE VEIN", "stone", 50, 18)
	close.pressed.connect(func(): M._close_overlay())
	_pick_face(face)
	await _load()
	_poll()


func _poll() -> void:
	while alive:
		await M.get_tree().create_timer(3.0).timeout
		if alive and not busy:
			await _load()


func _load() -> void:
	var r: Dictionary = await M.api.get_json("/fault")
	if alive and r.get("ok", false):
		_render(r)


func _pick_face(f: String) -> void:
	face = f
	for k in face_btns:
		UI.style_button(face_btns[k], "void" if k == f else "stone")
	_paint()


func _render(f: Dictionary) -> void:
	state = f
	if f.get("face") != null and str(f.get("face", "")) != "" and str(f["face"]) != face and int(f.get("loose", 0)) > 0:
		_pick_face(str(f["face"]))
	stab.value = float(f.get("stability", 100)) / 100.0
	var fc: Dictionary = f.get("faces", {})
	var parts := []
	for k in ["north", "south"]:
		var d: Dictionary = fc.get(k, {})
		parts.append("%s: %s" % [k.to_upper(), ("found by " + str(d.get("by", ""))) if d.get("found", false) else "hidden"])
	faces_label.text = "   ".join(parts)
	loose_label.text = "Loose %s: %d" % [UI.ore_name(str(f.get("ore", "iron"))), int(f.get("loose", 0))]
	extract_btn.disabled = int(f.get("loose", 0)) <= 0
	var pk = f.get("pocket")
	pocket_btn.visible = pk != null and typeof(pk) == TYPE_DICTIONARY and bool(pk.get("mine", false)) and pk.get("claimed") == null
	if int(f.get("settling", 0)) > 0:
		cue_label.text = "The vein gave way. It settles in %d s." % int(f["settling"])
	_paint()


func _paint() -> void:
	if cells.is_empty():
		return
	var mine := {}
	if str(state.get("face", "")) == face:
		for c in state.get("cues", []):
			mine[Vector2i(int(c["x"]), int(c["y"]))] = c
	for y in GRID:
		for x in GRID:
			var b: Button = cells[y * GRID + x]
			var c = mine.get(Vector2i(x, y))
			if c == null:
				b.text = ""
				UI.style_button(b, "stone")
				continue
			var dist := int(c["dist"])
			b.text = "X" if dist == 0 else _arrow(str(c["dir"]))
			UI.style_button(b, "green" if dist == 0 else "red" if dist == 1 else "amber" if dist == 2 else "dark")


static func _arrow(d: String) -> String:
	return {"up": "^", "down": "v", "left": "<", "right": ">", "up-left": "<^", "up-right": "^>",
		"down-left": "<v", "down-right": "v>"}.get(d, "")


func _strike(x: int, y: int) -> void:
	if busy:
		return
	busy = true
	M.world.hero.swing()
	var r: Dictionary = await M.api.post("/fault/strike", {"face": face, "x": x, "y": y})
	busy = false
	if not r.get("ok", false):
		if str(r.get("error", "")) != "too_fast":
			cue_label.text = str(r.get("message", ""))
		return
	var c: Dictionary = r["cue"]
	var dist := int(c["dist"])
	if int(c.get("buzz", 0)) > 0:
		M.vibrate(int(c["buzz"]))
	M.play("clink" if dist <= 1 else "thud")
	if dist == 0:
		cue_label.text = "THE FAULT! Your %s face is open." % face
		M.play("coin")
	else:
		cue_label.text = "%s, running %s." % [str(c["word"]).capitalize(), str(c["dir"]).replace("-", " and ")]
	if r.get("pocket_open", false):
		M.toast("Both faces found! A pocket opened between you.", UI.GOLD)
		M.play("rare")
	if r.get("collapsed", false):
		M.world.shake = 0.6
		M.play("boom")
		M.toast("The vein gave way! %d loose ore lost." % int(r.get("lost", 0)), UI.RED)
	_render(r["fault"])


func _extract() -> void:
	var r: Dictionary = await M.api.post("/fault/extract", {})
	if not r.get("ok", false):
		M.error_toast(r)
		return
	var got: Dictionary = r["ore"]
	for k in got:
		M.toast("Extracted %d %s, +%d XP" % [int(got[k]), UI.ore_name(k), int(r.get("xp_gain", 0))], UI.GOLD)
	M.apply(r)
	_render(r["fault"])


func _shore() -> void:
	var r: Dictionary = await M.api.post("/fault/shore", {})
	if not r.get("ok", false):
		M.error_toast(r)
		return
	M.play("thud")
	_render(r["fault"])


func _pocket() -> void:
	var r: Dictionary = await M.api.post("/fault/pocket", {})
	if not r.get("ok", false):
		M.error_toast(r)
		return
	if r.get("opened", false):
		M.toast("The pocket is open: a sapphire and 4 crystal each!", UI.GOLD)
		M.play("rare")
	else:
		M.toast("%s's strike opened it first. Your share is already yours." % str(r.get("by", "")), UI.TEAL_L)
	M.refresh_profile()
	_render(r["fault"])
