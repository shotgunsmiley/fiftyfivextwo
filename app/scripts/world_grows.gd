extends Node
# 1.7 THE WORLD GROWS - what the town builds together, shown in the world.
# The Old Bakery (a boarded-up cottage until it is rebuilt, then Tilda bakes there), the Watchtower
# (scaffolding, then a tower), the Lantern Row signpost, and down at the underground lake the Ferry
# (a wreck by the dock until it is built) with Bosun Pell, who sails you to the Saltmarsh.

const UI = preload("res://scripts/ui.gd")
const MD = preload("res://scripts/model_data.gd")

const WATCH_AT := Vector3(-12.5, 0, -18.0)
const STREET_AT := Vector3(15.5, 0, -2.6)
const BOAT_AT := Vector3(1.35, 0, -2.4)
const PELL_AT := Vector3(1.7, 0, 0.9)
const BREAD_AT := Vector3(4.6, 0, -7.4)

var T                       # town_life.gd
var world
var root_town: Node = null
var root_lake: Node = null
var done_seen := {}         # project -> done, as last drawn
var marsh_trip := false     # true while we are sailing to / standing in the Saltmarsh


func setup(town) -> void:
	T = town
	world = town.world


func _process(_d: float) -> void:
	if world == null:
		return
	if world.area != "lake":
		marsh_trip = false
	if world.area == "town" and T.built_root != null and is_instance_valid(T.built_root):
		if root_town == null or not is_instance_valid(root_town) or root_town.get_parent() != T.built_root:
			_build_town()
		elif _changed():
			root_town.queue_free()
			root_town = null
	elif world.area == "lake":
		if root_lake == null or not is_instance_valid(root_lake) or root_lake.get_parent() != world.area_root:
			_build_lake()


func _projects() -> Dictionary:
	var out := {}
	for p in T.state.get("world", {}).get("projects", []):
		out[str(p.get("id", ""))] = p
	return out


func _done(pid: String) -> bool:
	return bool(_projects().get(pid, {}).get("done", false))


func _changed() -> bool:
	for pid in ["bakery", "watchtower", "ferry"]:
		if done_seen.get(pid, false) != _done(pid):
			return true
	return false


func _box(parent: Node, at: Vector3, size: Vector3, col: Color, rot := Vector3.ZERO) -> MeshInstance3D:
	var m := MeshInstance3D.new()
	var b := BoxMesh.new()
	b.size = size
	var mat := StandardMaterial3D.new()
	mat.albedo_color = col
	b.material = mat
	m.mesh = b
	m.position = at
	m.rotation = rot
	parent.add_child(m)
	return m


func _sign(parent: Node, at: Vector3, text: String, col := Color("#ffe6b0"), size := 34) -> Label3D:
	var l := Label3D.new()
	l.text = text
	l.billboard = BaseMaterial3D.BILLBOARD_ENABLED
	l.font_size = size
	l.pixel_size = 0.0045
	l.outline_size = 8
	l.modulate = col
	l.outline_modulate = Color(0, 0, 0, 0.85)
	l.position = at
	parent.add_child(l)
	return l


# ------------------------------------------------------------------ the town
func _build_town() -> void:
	root_town = Node3D.new()
	root_town.name = "WorldGrows"
	T.built_root.add_child(root_town)
	for pid in ["bakery", "watchtower", "ferry"]:
		done_seen[pid] = _done(pid)
	var wood := Color("#6b4a2e")
	var dark := Color("#3f2a18")
	# the Old Bakery: the sixth cottage
	var cot := []
	for item in MD.TOWN:
		if str(item["m"]) == "cottage":
			cot.append(item)
	if cot.size() >= 6:
		var c: Dictionary = cot[5]
		var at := Vector3(float(c["p"][0]), 0, float(c["p"][2]))
		var r := deg_to_rad(float(c["r"]))
		var front := Vector3(sin(r), 0, cos(r))
		var door := at + front * 1.95
		if _done("bakery"):
			_sign(root_town, door + Vector3(0, 2.9, 0), "THE BAKERY", UI.GOLD)
			# the bakery's own doorstep is hemmed in by the market, so Tilda sells from a bread
			# cart out on the open square where everyone can walk up to her
			var cart: Vector3 = T.reach(BREAD_AT)
			var n = world._folk({"skin": 1, "hair_style": 4, "hair_color": 2, "shirt": 9, "pants": 3, "accent": 1, "face": 2},
				cart, Vector3(0, 0, 0))
			n.reparent(root_town)
			var side := Vector3(0.9, 0, 0.5)
			_box(root_town, cart + side + Vector3(0, 0.45, 0), Vector3(0.9, 0.5, 0.6), wood)
			_box(root_town, cart + side + Vector3(0, 0.78, 0), Vector3(0.7, 0.16, 0.4), Color("#d9a35a"))
			_sign(root_town, cart + Vector3(0, 2.6, 0), "FRESH BREAD", UI.GOLD, 26)
			T._name(n, "tilda")
		else:
			_box(root_town, door + Vector3(0, 1.0, 0), Vector3(1.4, 0.16, 0.08), wood, Vector3(0, r, 0.7))
			_box(root_town, door + Vector3(0, 1.0, 0), Vector3(1.4, 0.16, 0.08), wood, Vector3(0, r, -0.7))
			_sign(root_town, door + Vector3(0, 2.9, 0), "THE OLD BAKERY\n(boarded up - help rebuild it)", Color("#ffd36b"), 28)
		world.pickables.append({"pos": door + Vector3(0, 1.2, 0), "kind": "place", "id": "proj:bakery", "nomap": true})
	# the Watchtower
	var w := WATCH_AT
	var h := 6.5 if _done("watchtower") else 2.4
	for dx in [-1.1, 1.1]:
		for dz in [-1.1, 1.1]:
			_box(root_town, w + Vector3(dx, h / 2.0, dz), Vector3(0.28, h, 0.28), dark)
	if _done("watchtower"):
		_box(root_town, w + Vector3(0, h, 0), Vector3(3.0, 0.22, 3.0), wood)
		for side in [Vector3(0, h + 0.5, 1.45), Vector3(0, h + 0.5, -1.45)]:
			_box(root_town, w + side, Vector3(3.0, 0.9, 0.12), wood)
		for side in [Vector3(1.45, h + 0.5, 0), Vector3(-1.45, h + 0.5, 0)]:
			_box(root_town, w + side, Vector3(0.12, 0.9, 3.0), wood)
		_box(root_town, w + Vector3(0, h + 1.9, 0), Vector3(3.3, 0.3, 3.3), Color("#7a2a26"))
		for dx in [-1.3, 1.3]:
			for dz in [-1.3, 1.3]:
				_box(root_town, w + Vector3(dx, h + 1.4, dz), Vector3(0.16, 1.0, 0.16), dark)
		_sign(root_town, w + Vector3(0, h + 2.7, 0), "THE WATCHTOWER", UI.GOLD)
	else:
		_box(root_town, w + Vector3(0, 1.2, 1.1), Vector3(2.4, 0.14, 0.1), wood, Vector3(0, 0, 0.5))
		_box(root_town, w + Vector3(0, 1.2, -1.1), Vector3(2.4, 0.14, 0.1), wood, Vector3(0, 0, -0.5))
		_box(root_town, w + Vector3(0.6, 0.25, 0.4), Vector3(1.6, 0.5, 0.9), wood)
		_sign(root_town, w + Vector3(0, 3.2, 0), "THE WATCHTOWER\n(help build it)", Color("#ffd36b"), 28)
	world.pickables.append({"pos": w + Vector3(0, 1.5, 0), "kind": "place", "id": "proj:watchtower", "nomap": true})
	# the Lantern Row signpost
	var s := STREET_AT
	_box(root_town, s + Vector3(0, 0.95, 0), Vector3(0.12, 1.9, 0.12), dark)
	_box(root_town, s + Vector3(0, 1.7, 0), Vector3(1.6, 0.42, 0.07), wood)
	_sign(root_town, s + Vector3(0, 2.3, 0), "LANTERN ROW\nhouses for sale", Color("#ffe6b0"), 28)
	world.pickables.append({"pos": s + Vector3(0, 1.4, 0), "kind": "place", "id": "street", "nomap": true})


# ------------------------------------------------------------------ the lake (and the Saltmarsh)
func _build_lake() -> void:
	root_lake = Node3D.new()
	root_lake.name = "WorldGrowsLake"
	world.area_root.add_child(root_lake)
	var wood := Color("#6b4a2e")
	var dark := Color("#3f2a18")
	var b := BOAT_AT
	if _done("ferry"):
		_box(root_lake, b + Vector3(0, 0.05, 0), Vector3(1.1, 0.35, 2.6), wood)
		_box(root_lake, b + Vector3(0, 0.25, 1.25), Vector3(1.1, 0.4, 0.12), dark)
		_box(root_lake, b + Vector3(0, 0.25, -1.25), Vector3(1.1, 0.4, 0.12), dark)
		_box(root_lake, b + Vector3(0, 1.0, 0), Vector3(0.1, 1.7, 0.1), dark)
		_box(root_lake, b + Vector3(0, 1.3, 0.25), Vector3(0.05, 0.9, 0.6), Color("#d8ccb0"))
		_sign(root_lake, b + Vector3(0, 2.3, 0), "FERRY TO THE SALTMARSH", UI.GOLD, 28)
	else:
		_box(root_lake, b + Vector3(0, -0.05, 0), Vector3(1.0, 0.3, 2.4), dark, Vector3(0.18, 0.3, 0.25))
		_box(root_lake, b + Vector3(0.3, 0.2, 0.7), Vector3(0.9, 0.1, 0.25), wood, Vector3(0, 0.6, 0.4))
		_sign(root_lake, b + Vector3(0, 1.6, 0), "THE OLD FERRY\n(a wreck - help rebuild it)", Color("#ffd36b"), 26)
	var n = world._folk({"skin": 2, "hair_style": 3, "hair_color": 4, "shirt": 2, "pants": 0, "accent": 3, "face": 4},
		PELL_AT, Vector3(0, 0, -1.0), "none")
	n.reparent(root_lake)
	T._name(n, "ferryman")
	if marsh_trip:
		_sign(root_lake, Vector3(0, 3.4, -4.6), "THE SALTMARSH", Color("#cfe9a4"), 44)
		for i in range(22):
			var a := TAU * float(i) / 22.0
			var at := Vector3(cos(a) * 5.0, 0, -4.6 + sin(a) * 5.0)
			_box(root_lake, at + Vector3(0, 0.55, 0), Vector3(0.06, 1.1 + 0.4 * sin(i * 1.7), 0.06), Color("#6f7a3a"), Vector3(0.1 * sin(i), 0, 0.1 * cos(i)))
		var fog := OmniLight3D.new()
		fog.light_color = Color("#a8d080")
		fog.omni_range = 9.0
		fog.light_energy = 0.9
		fog.position = Vector3(0, 2.5, -4.6)
		root_lake.add_child(fog)


# Bosun Pell sails you across. The server remembers which water you fish in.
func sail(to_marsh: bool) -> void:
	var r: Dictionary = await T.M.api.post("/world/spot", {"spot": "marsh" if to_marsh else "lake"})
	if not r.get("ok", false):
		T.M.error_toast(r)
		return
	marsh_trip = to_marsh
	if root_lake != null and is_instance_valid(root_lake):
		root_lake.queue_free()
		root_lake = null
	T.M.toast("You sail to the Saltmarsh." if to_marsh else "Back at the lake.", UI.TEAL_L)
	T.M.close_panel()
	T.M.open_lake()


# Opening the lake any other way means the ordinary lake.
func on_lake_opened() -> void:
	if marsh_trip:
		return
	if str(T.state.get("world", {}).get("spot", "lake")) == "marsh":
		await T.M.api.post("/world/spot", {"spot": "lake"})
		T.refresh()
