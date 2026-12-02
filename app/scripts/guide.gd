extends Control
# 1.7 first visit (master prompt A41/A42).
# A new player picks what to do first: MINE, DUEL, EXPLORE, or Old Garrick's TOUR. The pick lays a
# glowing trail on the town ground to that place, with a beacon over it and a GO chip under the top
# bar. Opening the place clears the guide. The server keeps the route, so closing the app part-way
# (or another window, a duel invite, a phone call) brings it back.

const UI = preload("res://scripts/ui.gd")
const DEST_NAME := {"mine": "THE MINE", "arena": "SAND DUEL", "board": "THE NOTICE BOARD"}
const CHOICE_DEST := {"mine": "mine", "duel": "arena", "explore": "board", "tour": ""}
const DOT_GAP := 0.9          # metres between trail dots
const MAX_DOTS := 90

var M
var dest := ""
var chip: PanelContainer
var chip_text: Label
var trail: MultiMeshInstance3D
var beacon: Node3D
var _t := 0.0
var _last_from := Vector2(INF, INF)
var asking := false            # the first question is waiting for an answer
var _ask_overlay = null
var choices_shown := 0         # tests read these
var arrivals := 0


func setup(m) -> void:
	M = m
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	set_anchors_and_offsets_preset(Control.PRESET_TOP_WIDE)
	offset_left = 16
	offset_right = -16
	_build_chip()


# ------------------------------------------------------------------ the first question (A41)
func ask() -> void:
	asking = true
	if M.overlay != null:
		return                     # another pop-up first (the city story); _process asks after it
	choices_shown += 1
	var v: Control = M._show_overlay()
	_ask_overlay = M.overlay
	var card := UI.add_card(v, "deep")
	UI.add_label(card, "WHAT DO YOU WANT TO DO FIRST?", 28, UI.GOLD, true)
	UI.add_label(card, "Pick one and a glowing trail on the ground shows you the way. You can do all of them later.", 18, UI.CREAM, true).autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_choice(card, "mine", "pickaxe", "MINE", "Swing a pick in the Deep Veins and earn Emblems (for fun, no cash value).")
	_choice(card, "duel", "swords", "DUEL", "Skill games against other players. Same challenge for both.")
	_choice(card, "explore", "house", "EXPLORE", "Walk the town, meet people, read the Notice Board.")
	var tour := UI.add_button(card, "SHOW ME AROUND  (Old Garrick's tour)", "stone", 56, 18)
	tour.pressed.connect(func(): pick("tour"))


func _choice(card: Control, key: String, icon: String, title: String, sub: String) -> void:
	var b := UI.add_button(card, "", "amber", 104, 26)
	b.name = "Choice_" + key
	var row := HBoxContainer.new()
	row.mouse_filter = Control.MOUSE_FILTER_IGNORE
	row.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	row.offset_left = 16
	row.offset_right = -12
	row.add_theme_constant_override("separation", 14)
	b.add_child(row)
	var ic := UI.add_icon(row, icon, 56)
	ic.mouse_filter = Control.MOUSE_FILTER_IGNORE
	ic.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	var col := VBoxContainer.new()
	col.mouse_filter = Control.MOUSE_FILTER_IGNORE
	col.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	col.alignment = BoxContainer.ALIGNMENT_CENTER
	row.add_child(col)
	var t := UI.add_label(col, title, 26, UI.INK)
	t.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var s := UI.add_label(col, sub, 16, UI.INK)
	s.mouse_filter = Control.MOUSE_FILTER_IGNORE
	s.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	b.pressed.connect(func(): pick(key))


func pick(key: String) -> void:
	asking = false
	M._close_overlay()
	var r: Dictionary = await M.api.post("/me/onboard", {"choice": key})
	if r.get("ok", false):
		M.profile["onboard"] = r["onboard"]
		M.profile["tutorial"] = r.get("tutorial", M.profile.get("tutorial", false))
	if key == "tour":
		M.start_tutorial()
		return
	if not r.get("ok", false):
		M.api.post("/me/flags", {"tutorial": true})     # older server: still skip Garrick
	start(CHOICE_DEST[key])
	var where: String = DEST_NAME.get(dest, "")
	M.toast("Follow the glowing trail to %s, or tap WALK THERE." % where.to_lower().capitalize(), UI.TEAL_L)


# ------------------------------------------------------------------ the route (A42)
func start(d: String) -> void:
	if not DEST_NAME.has(d):
		return
	dest = d
	M.settings["guide"] = d
	M.save_settings()
	chip_text.text = "GO TO " + str(DEST_NAME[d])
	_last_from = Vector2(INF, INF)
	_ensure_world_bits()
	_update_world(true)


func clear() -> void:
	dest = ""
	M.settings.erase("guide")
	M.save_settings()
	if chip:
		chip.visible = false
	if trail:
		trail.visible = false
	if beacon:
		beacon.visible = false


func cancel() -> void:
	M.api.post("/me/onboard", {"cancel": true})
	if M.profile.has("onboard"):
		M.profile["onboard"]["guide"] = ""
	clear()


# main.open_panel tells us each window that opens; the destination's own window means you are there
func on_open(pname: String) -> void:
	if dest != "" and pname == dest:
		arrivals += 1
		var d := dest
		M.api.post("/me/onboard", {"arrived": d})
		if M.profile.has("onboard"):
			M.profile["onboard"]["guide"] = ""
		clear()
		M.play("levelup")
		M.toast("You made it to %s!" % str(DEST_NAME[d]).to_lower().capitalize(), UI.GOLD)


func _build_chip() -> void:
	chip = PanelContainer.new()
	chip.add_theme_stylebox_override("panel", UI.box(Color(0.07, 0.08, 0.1, 0.92), UI.GOLD, 3, 10))
	chip.mouse_filter = Control.MOUSE_FILTER_STOP
	chip.visible = false
	add_child(chip)
	chip.set_anchors_and_offsets_preset(Control.PRESET_TOP_WIDE)
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 8)
	chip.add_child(row)
	chip_text = UI.add_label(row, "", 20, UI.GOLD)
	chip_text.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	chip_text.autowrap_mode = TextServer.AUTOWRAP_OFF
	chip_text.clip_text = true
	chip_text.custom_minimum_size = Vector2(200, 0)
	chip_text.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	var go := UI.add_button(row, "WALK THERE", "amber", 48, 17)
	go.custom_minimum_size = Vector2(170, 48)
	go.size_flags_horizontal = Control.SIZE_SHRINK_END
	go.pressed.connect(func():
		if dest != "":
			M.go(dest))
	var x := UI.add_button(row, "X", "stone", 48, 18)
	x.custom_minimum_size = Vector2(52, 48)
	x.size_flags_horizontal = Control.SIZE_SHRINK_END
	x.pressed.connect(cancel)


func _process(delta: float) -> void:
	if M == null:
		return
	# another pop-up replaced the question (or came first): ask again once it is closed
	if asking and M.overlay == null:
		ask()
	if dest == "":
		return
	# the chip waits while a tall window or a pop-up covers the town
	var covered: bool = M.overlay != null or (M.current != "" and not M.is_short(M.current))
	chip.visible = not covered
	_t += delta
	if beacon and beacon.visible:
		var arrow: Node3D = beacon.get_node("Arrow")
		arrow.position.y = 4.2 + sin(_t * 3.0) * 0.35
		arrow.rotation.y += delta * 1.5
	if trail and trail.visible:
		var mat := trail.material_override as StandardMaterial3D
		mat.emission_energy_multiplier = 1.6 + sin(_t * 4.0) * 0.6
	if fmod(_t, 0.35) < delta:
		_update_world(false)


func _ensure_world_bits() -> void:
	if trail != null and is_instance_valid(trail):
		return
	var dot := CylinderMesh.new()
	dot.top_radius = 0.22
	dot.bottom_radius = 0.22
	dot.height = 0.05
	dot.radial_segments = 10
	var mat := StandardMaterial3D.new()
	mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	mat.albedo_color = Color("#ff9a1f")
	mat.emission_enabled = true
	mat.emission = Color("#ff7a00")
	mat.emission_energy_multiplier = 1.6
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.mesh = dot
	mm.instance_count = MAX_DOTS
	mm.visible_instance_count = 0
	trail = MultiMeshInstance3D.new()
	trail.name = "GuideTrail"
	trail.multimesh = mm
	trail.material_override = mat
	trail.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	M.world.add_child(trail)
	beacon = Node3D.new()
	beacon.name = "GuideBeacon"
	M.world.add_child(beacon)
	var col := MeshInstance3D.new()
	var cm := CylinderMesh.new()
	cm.top_radius = 0.5
	cm.bottom_radius = 0.7
	cm.height = 6.0
	col.mesh = cm
	col.position.y = 3.0
	var cmat := StandardMaterial3D.new()
	cmat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	cmat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	cmat.albedo_color = Color(1.0, 0.82, 0.4, 0.22)
	cmat.cull_mode = BaseMaterial3D.CULL_DISABLED
	col.material_override = cmat
	col.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	beacon.add_child(col)
	var arrow := MeshInstance3D.new()
	arrow.name = "Arrow"
	var pm := PrismMesh.new()
	pm.size = Vector3(0.9, 0.9, 0.25)
	arrow.mesh = pm
	arrow.rotation_degrees = Vector3(180, 0, 0)     # points down at the door
	arrow.position.y = 4.2
	arrow.material_override = mat
	beacon.add_child(arrow)


# Lays dots along the walking path from the hero to the destination. Only in town: anywhere else
# the chip's WALK THERE takes you back to town first.
func _update_world(force: bool) -> void:
	if trail == null or not is_instance_valid(trail) or M.world.hero == null:
		return
	var in_town: bool = M.world.area == "town"
	trail.visible = in_town
	beacon.visible = in_town
	if not in_town:
		return
	var spot: Dictionary = M.world.spot_for_place(dest)
	var target: Vector3 = M.world._vec(spot["p"])
	beacon.position = Vector3(target.x, target.y, target.z)
	var from := Vector2(M.world.hero.position.x, M.world.hero.position.z)
	if not force and from.distance_to(_last_from) < 0.6:
		return
	_last_from = from
	var pts: Array = M.world._path_between(from, Vector2(target.x, target.z), M.world.hero)
	if pts.is_empty():
		pts = [Vector2(target.x, target.z)]
	var mm := trail.multimesh
	var n := 0
	var prev := from
	var carry := DOT_GAP * 0.8          # first dot a little in front of your feet
	for p in pts:
		var q: Vector2 = p
		var seg := q - prev
		var length := seg.length()
		var at := carry
		while at < length and n < MAX_DOTS:
			var w := prev + seg * (at / length)
			mm.set_instance_transform(n, Transform3D(Basis(), Vector3(w.x, M.world.hero.position.y + 0.09, w.y)))
			n += 1
			at += DOT_GAP
		carry = at - length
		prev = q
	mm.visible_instance_count = n
	# chip text says how far
	var dist := int(round(from.distance_to(Vector2(target.x, target.z))))
	chip_text.text = "GO TO %s   %d m" % [DEST_NAME[dest], dist]
