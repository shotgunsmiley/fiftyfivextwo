extends RefCounted
# The shared fault vein. Paper stone tiles, a crack that points the way, and a timber brace.
# Opens as its own window: the mine buttons and the bottom bar stay hidden until you leave.

const UI = preload("res://scripts/ui.gd")
const GRID := 5

class Stone extends Control:
	var dir := ""
	var dist := -1
	var flash := 0.0
	var dust: Array = []

	func _ready() -> void:
		custom_minimum_size = Vector2(0, 86)
		size_flags_horizontal = Control.SIZE_EXPAND_FILL
		mouse_filter = Control.MOUSE_FILTER_STOP

	func show_cue(d: String, n: int) -> void:
		dir = d
		dist = n
		if n == 0:
			set_process(true)
		queue_redraw()

	func clear_cue() -> void:
		dir = ""
		dist = -1
		queue_redraw()

	func punch() -> void:
		flash = 1.0
		dust.clear()
		var c := size * 0.5
		for i in 8:
			dust.append({"p": c, "v": Vector2(randf_range(-1.0, 1.0), randf_range(-1.3, -0.15)) * randf_range(50.0, 110.0), "life": randf_range(0.28, 0.5)})
		set_process(true)
		queue_redraw()

	func _process(delta: float) -> void:
		var live := flash > 0.0 or dist == 0
		flash = maxf(0.0, flash - delta * 2.4)
		var keep: Array = []
		for g in dust:
			g["life"] = float(g["life"]) - delta
			g["p"] = g["p"] + g["v"] * delta
			g["v"] = g["v"] + Vector2(0, 180) * delta
			if float(g["life"]) > 0.0:
				keep.append(g)
				live = true
		dust = keep
		queue_redraw()
		if not live:
			set_process(false)

	func _dir() -> Vector2:
		match dir:
			"up": return Vector2(0, -1)
			"down": return Vector2(0, 1)
			"left": return Vector2(-1, 0)
			"right": return Vector2(1, 0)
			"up-left": return Vector2(-0.7, -0.7)
			"up-right": return Vector2(0.7, -0.7)
			"down-left": return Vector2(-0.7, 0.7)
			"down-right": return Vector2(0.7, 0.7)
		return Vector2.ZERO

	func _draw() -> void:
		var r := Rect2(3, 3, size.x - 6, size.y - 6)
		var paper := Color("#efe6d0")
		if dist == 0:
			paper = Color("#e7f6df")
		elif dist == 1:
			paper = Color("#f3d2b4")
		elif dist == 2:
			paper = Color("#f0e0bc")
		elif dist > 2:
			paper = Color("#ddd3c2")
		draw_rect(r, paper)
		for i in 3:
			draw_line(Vector2(r.position.x + 8, r.position.y + 16 + i * 18), Vector2(r.end.x - 8, r.position.y + 18 + i * 16), Color(0.35, 0.28, 0.18, 0.28), 1.0)
		draw_rect(r, Color("#2a2015"), false, 3.0)
		var shake := Vector2(randf_range(-1, 1), randf_range(-1, 1)) * flash * 4.0
		var mid := size * 0.5 + shake
		if dist == 0:
			var pulse := 8.0 + sin(Time.get_ticks_msec() / 180.0) * 3.0
			draw_circle(mid, pulse + 10.0, Color(0.45, 0.9, 0.55, 0.35))
			draw_line(mid + Vector2(-2, -28), mid + Vector2(7, 28), Color("#143024"), 7.0)
			draw_line(mid + Vector2(2, -28), mid + Vector2(-6, 28), Color("#f4fff6"), 3.0)
			draw_circle(mid, pulse, Color("#d8ffe4"))
		elif dir != "":
			var v := _dir()
			var reach := 18.0 + float(clampi(4 - dist, 0, 4)) * 6.0
			var tip := mid + v * reach
			var col := Color("#2a2015")
			var w := 3.0
			if dist <= 1:
				col = Color("#8a2a12")
				w = 6.0
			elif dist == 2:
				col = Color("#8a5a12")
				w = 5.0
			draw_line(mid, tip, col, w)
			var n := Vector2(-v.y, v.x)
			draw_line(tip, tip - v * 12.0 + n * 9.0, col, w)
			draw_line(tip, tip - v * 12.0 - n * 9.0, col, w)
		if flash > 0.0:
			draw_rect(r, Color(1, 1, 1, flash * 0.45))
		for g in dust:
			draw_rect(Rect2(g["p"], Vector2(5, 5)), Color(0.25, 0.18, 0.1, float(g["life"]) * 2.0))


class Mouth extends Control:
	var lit := false
	var title := "NORTH"

	func _ready() -> void:
		custom_minimum_size = Vector2(0, 78)
		size_flags_horizontal = Control.SIZE_EXPAND_FILL
		mouse_filter = Control.MOUSE_FILTER_STOP

	func _draw() -> void:
		var r := Rect2(4, 4, size.x - 8, size.y - 8)
		draw_rect(r, Color("#cbb892") if lit else Color("#a89478"))
		draw_rect(r, Color("#2a2015"), false, 3.0)
		var c := Vector2(size.x * 0.5, size.y * 0.78)
		var rad := minf(size.x, size.y) * 0.28
		draw_arc(c, rad, PI, TAU, 18, Color("#2a2015"), 4.0, true)
		draw_rect(Rect2(c.x - rad, c.y, rad * 2.0, 10), Color("#3a2a18") if not lit else Color("#f0c14a"))
		if lit:
			draw_circle(Vector2(size.x * 0.78, size.y * 0.28), 6, Color("#ffc93c"))
		var font := ThemeDB.fallback_font
		var ts := font.get_string_size(title, HORIZONTAL_ALIGNMENT_CENTER, -1, 16)
		draw_string(font, Vector2((size.x - ts.x) * 0.5, 22), title, HORIZONTAL_ALIGNMENT_LEFT, -1, 16, Color("#2a2015"))


class Brace extends Control:
	var amount := 1.0

	func _ready() -> void:
		custom_minimum_size = Vector2(0, 36)
		size_flags_horizontal = Control.SIZE_EXPAND_FILL

	func _draw() -> void:
		var r := Rect2(0, 6, size.x, size.y - 10)
		var wood := Color("#c4a574")
		if amount < 0.35:
			wood = Color("#b56a45")
		draw_rect(r, wood)
		draw_rect(r, Color("#2a2015"), false, 3.0)
		for i in 4:
			draw_line(Vector2(10, 12 + i * 5), Vector2(size.x - 10, 13 + i * 5), Color(0.45, 0.32, 0.16, 0.55), 1.0)
		var cracks := int((1.0 - amount) * 6.0)
		for i in cracks:
			var x := size.x * (0.18 + float(i) * 0.12)
			draw_line(Vector2(x, 6), Vector2(x + 10, size.y - 6), Color("#3a2414"), 2.0)
		if amount < 0.3:
			draw_line(Vector2(size.x * 0.55, 4), Vector2(size.x * 0.62, size.y - 2), Color("#6a2010"), 4.0)


var M
var head: Label
var cue_label: Label
var brace: Brace
var loose_icon: TextureRect
var loose_label: Label
var faces_label: Label
var face := "north"
var mouths := {}
var cells: Array = []
var grid: GridContainer
var extract_btn: Button
var shore_btn: Button
var pocket_btn: Button
var state := {}
var busy := false
var alive := true


func open(m) -> void:
	M = m
	var token := {}
	M.set_meta("fault_token", token)
	var v: Control = M._show_overlay()
	v.tree_exiting.connect(func():
		alive = false
		if is_instance_valid(M) and M.get_meta("fault_token") == token:
			M.hud_held = false
			if M.layout != null:
				M.layout.visible = true
			if M.loop_bar != null:
				M.loop_bar.visible = M.loop_bar.shown())
	M.hud_held = true
	M._set_hud_visible(false)
	if M.loop_bar != null:
		M.loop_bar.visible = false
	var card := UI.add_card(v, "parch")
	head = UI.add_label(card, "THE FAULT VEIN", 28, UI.INK, true)
	var fr := UI.add_row(card, 6)
	for f in ["north", "south"]:
		var mouth := Mouth.new()
		mouth.title = f.to_upper()
		mouth.gui_input.connect(_mouth_hit.bind(f))
		fr.add_child(mouth)
		mouths[f] = mouth
	faces_label = UI.add_label(card, "", 15, UI.INK, true)
	brace = Brace.new()
	card.add_child(brace)
	grid = GridContainer.new()
	grid.columns = GRID
	grid.add_theme_constant_override("h_separation", 4)
	grid.add_theme_constant_override("v_separation", 4)
	grid.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	card.add_child(grid)
	for y in GRID:
		for x in GRID:
			var c := Stone.new()
			var xx := x
			var yy := y
			c.gui_input.connect(func(e):
				if e is InputEventMouseButton and e.pressed and e.button_index == MOUSE_BUTTON_LEFT:
					_strike(xx, yy))
			grid.add_child(c)
			cells.append(c)
	cue_label = UI.add_label(card, "Tap a stone. The crack points the way.", 18, UI.INK, true)
	var lr := UI.add_row(card, 8)
	loose_icon = UI.add_icon(lr, "coal", 36)
	loose_icon.visible = false
	loose_label = UI.add_label(lr, "", 17, UI.INK, false)
	var ar := UI.add_row(card, 6)
	extract_btn = UI.add_button(ar, "EXTRACT", "green", 56, 20)
	extract_btn.pressed.connect(_extract)
	extract_btn.visible = false
	shore_btn = UI.add_button(ar, "SHORE", "amber", 56, 18)
	shore_btn.pressed.connect(_shore)
	shore_btn.visible = false
	pocket_btn = UI.add_button(card, "OPEN THE POCKET", "void", 64, 22)
	pocket_btn.visible = false
	pocket_btn.pressed.connect(_pocket)
	var close := UI.add_button(card, "LEAVE THE VEIN", "stone", 50, 18)
	close.pressed.connect(func(): M._close_overlay())
	_pick_face(face)
	await _load()
	_poll()


func _mouth_hit(e: InputEvent, which: String) -> void:
	if e is InputEventMouseButton and e.pressed and e.button_index == MOUSE_BUTTON_LEFT:
		_pick_face(which)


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
	for k in mouths:
		mouths[k].lit = k == f
		mouths[k].queue_redraw()
	_paint()


func _render(f: Dictionary) -> void:
	state = f
	if f.get("face") != null and str(f.get("face", "")) != "" and str(f["face"]) != face and int(f.get("loose", 0)) > 0:
		_pick_face(str(f["face"]))
	brace.amount = float(f.get("stability", 100)) / 100.0
	brace.queue_redraw()
	var fc: Dictionary = f.get("faces", {})
	var parts := []
	for k in ["north", "south"]:
		var d: Dictionary = fc.get(k, {})
		parts.append("%s: %s" % [k.to_upper(), ("found by " + str(d.get("by", ""))) if d.get("found", false) else "hidden"])
	faces_label.text = "   ".join(parts)
	var ore := str(f.get("ore", "coal"))
	var loose := int(f.get("loose", 0))
	loose_label.text = "%d loose %s" % [loose, UI.ore_name(ore)] if loose > 0 else ""
	loose_icon.visible = loose > 0
	if loose > 0:
		loose_icon.texture = load("res://icons/%s.png" % UI.ORE_ICONS.get(ore, "coal"))
	extract_btn.visible = loose > 0
	extract_btn.text = "EXTRACT"
	var coal := 0
	var bag = M.profile.get("ore", {})
	if typeof(bag) == TYPE_DICTIONARY:
		coal = int(bag.get("coal", 0))
	shore_btn.visible = coal >= 2 and brace.amount < 0.999
	var pk = f.get("pocket")
	pocket_btn.visible = pk != null and typeof(pk) == TYPE_DICTIONARY and bool(pk.get("mine", false)) and pk.get("claimed") == null
	if int(f.get("settling", 0)) > 0:
		cue_label.text = "The brace snapped. It settles in %d s." % int(f["settling"])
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
			var b: Stone = cells[y * GRID + x]
			var c = mine.get(Vector2i(x, y))
			if c == null:
				b.clear_cue()
			else:
				b.show_cue(str(c["dir"]), int(c["dist"]))


func _kick(power: float) -> void:
	if grid == null:
		return
	grid.pivot_offset = grid.size * 0.5
	var tw := grid.create_tween()
	tw.tween_property(grid, "rotation", power, 0.04)
	tw.tween_property(grid, "rotation", -power * 0.6, 0.06)
	tw.tween_property(grid, "rotation", 0.0, 0.08)


func _strike(x: int, y: int) -> void:
	if busy:
		return
	busy = true
	var tile: Stone = cells[y * GRID + x]
	tile.punch()
	M.world.hero.swing()
	var r: Dictionary = await M.api.post("/fault/strike", {"face": face, "x": x, "y": y})
	busy = false
	if not alive:
		return
	if not r.get("ok", false):
		if str(r.get("error", "")) != "too_fast":
			cue_label.text = str(r.get("message", ""))
		return
	var c: Dictionary = r["cue"]
	var dist := int(c["dist"])
	if int(c.get("buzz", 0)) > 0:
		M.vibrate(int(c["buzz"]))
	M.play("clink" if dist <= 1 else "thud")
	M.world.shake = 0.35 if dist <= 1 else 0.15
	_kick(0.03 if dist <= 1 else 0.015)
	if dist == 0:
		cue_label.text = "The rock splits open."
		M.play("coin")
		M.world.shake = 0.45
	else:
		cue_label.text = "The crack runs %s." % str(c["dir"]).replace("-", " ")
	if r.get("pocket_open", false):
		M.toast("Both faces found. A pocket opened between you.", UI.GOLD)
		M.play("rare")
	if r.get("collapsed", false):
		M.world.shake = 0.7
		M.play("boom")
		_kick(0.06)
		M.toast("The brace snapped. %d loose ore fell back into the rock." % int(r.get("lost", 0)), UI.RED)
	_render(r["fault"])


func _extract() -> void:
	var r: Dictionary = await M.api.post("/fault/extract", {})
	if not r.get("ok", false):
		M.error_toast(r)
		return
	var got: Dictionary = r["ore"]
	for k in got:
		M.toast("Took %d %s." % [int(got[k]), UI.ore_name(k)], UI.GOLD)
		M.play("coin")
	M.apply(r)
	_render(r["fault"])


func _shore() -> void:
	var r: Dictionary = await M.api.post("/fault/shore", {})
	if not r.get("ok", false):
		M.error_toast(r)
		return
	M.play("thud")
	cue_label.text = "The brace is set."
	_render(r["fault"])


func _pocket() -> void:
	var r: Dictionary = await M.api.post("/fault/pocket", {})
	if not r.get("ok", false):
		M.error_toast(r)
		return
	if r.get("opened", false):
		M.toast("The pocket is open: a sapphire and 4 crystal each.", UI.GOLD)
		M.play("rare")
	else:
		M.toast("%s opened it first. Your share is already yours." % str(r.get("by", "")), UI.TEAL_L)
	M.refresh_profile()
	_render(r["fault"])
