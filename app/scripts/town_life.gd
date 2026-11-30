extends Node
# 1.5 LIVING TOWN - every townsperson has a name and a job.
# This sits beside the world and leaves its spawning alone: once the town is built it names the
# folk world.gd already made, adds the new residents (the Foreman, the Cook, the Crier and three
# cottage folk), and makes every one of them, the well and the benches tappable.
# Tapping one walks you over and opens the NPC panel (screens/npc.gd) for them.

const UI = preload("res://scripts/ui.gd")
const MD = preload("res://scripts/model_data.gd")
const HeroScript = preload("res://scripts/hero.gd")

# world.gd's district folk, in the order _spawn_district_folk makes them
const DISTRICT_KEYS := ["healer", "dorran", "kestrel", "vell", "brannoc", "rosalind",
	"", "", "", "", "", "odo", "fenna"]
const WANDER_KEYS := ["wren", "tobin", "mara", "pip", "hesk"]
const NAMES := {"wren": "Wren Ashby", "tobin": "Old Tobin", "mara": "Mara Flint", "pip": "Pip Callow", "hesk": "Hesk the Carter",
	"healer": "Sister Ilse", "dorran": "Dorran", "kestrel": "Kestrel", "vell": "Scout Vell", "brannoc": "Scout Brannoc",
	"odo": "Clerk Odo", "fenna": "Clerk Fenna", "rosalind": "Rosalind", "gutch": "Foreman Gutch", "bram": "Bram",
	"hollis": "Hollis", "ansel": "Ansel", "nettle": "Nettle", "varga": "Varga", "maren": "Maren", "odile": "Odile",
	"haldor": "Haldor", "merchant": "Wandering Merchant", "tilda": "Tilda", "ferryman": "Bosun Pell"}
const ROLES := {"wren": "Townsfolk", "tobin": "Townsfolk", "mara": "Townsfolk", "pip": "Townsfolk", "hesk": "Townsfolk",
	"healer": "Healer", "dorran": "Sparring partner", "kestrel": "Sparring partner", "vell": "Rival scout",
	"brannoc": "Rival scout", "odo": "Contracts", "fenna": "Contracts", "rosalind": "Flower host", "gutch": "Mine foreman",
	"bram": "Tavern cook", "hollis": "Town crier", "ansel": "Lamplighter", "nettle": "Herbalist", "varga": "Retired champion",
	"maren": "Cartographer", "odile": "Curio keeper", "haldor": "Smith", "merchant": "Weekend riddles", "tilda": "Baker",
	"ferryman": "Ferryman"}
# where the new residents stand: [position, the point they face, look]
const NEW_FOLK := {
	"gutch": [Vector3(2.0, 0, -9.2), Vector3(0, 0, -6.0),
		{"skin": 2, "hair_style": 3, "hair_color": 1, "shirt": 1, "pants": 1, "accent": 3, "face": 3}, "pickaxe"],
	"bram": [Vector3(7.2, 0, 5.6), Vector3(4.6, 0, 4.6),
		{"skin": 1, "hair_style": 0, "hair_color": 3, "shirt": 9, "pants": 2, "accent": 0, "face": 2}, ""],
	"hollis": [Vector3(2.8, 0, 2.2), Vector3(0, 0, 6.0),
		{"skin": 0, "hair_style": 1, "hair_color": 2, "shirt": 6, "pants": 3, "accent": 1, "face": 1}, ""],
	"haldor": [Vector3(-8.4, 0, -4.6), Vector3(-6.4, 0, -3.0),
		{"skin": 2, "hair_style": 3, "hair_color": 4, "shirt": 5, "pants": 1, "accent": 2, "face": 3, "body": 0}, "pickaxe"],
}
# three of the six cottages have a resident now (MD.TOWN cottages, in order)
const COTTAGE_FOLK := {0: "ansel", 2: "nettle", 1: "varga", 3: "maren", 4: "odile"}
const COTTAGE_LOOKS := {
	"ansel": {"skin": 3, "hair_style": 2, "hair_color": 4, "shirt": 2, "pants": 0, "accent": 2, "face": 0},
	"nettle": {"skin": 1, "hair_style": 4, "hair_color": 3, "shirt": 7, "pants": 2, "accent": 3, "face": 2},
	"varga": {"skin": 2, "hair_style": 5, "hair_color": 4, "shirt": 4, "pants": 1, "accent": 1, "face": 4},
	"maren": {"skin": 0, "hair_style": 2, "hair_color": 1, "shirt": 3, "pants": 3, "accent": 0, "face": 1},
	"odile": {"skin": 3, "hair_style": 4, "hair_color": 0, "shirt": 8, "pants": 2, "accent": 2, "face": 2},
}
const SEARCH_PLACES := ["well", "forge", "tavern", "board", "market", "arena", "garden", "tailor", "exchange", "hall"]

var M
var world
var state := {}            # the last /town reply
var folk := {}             # npc key -> Node3D
var picks := []            # pickables we added (wanderers move, so their spots follow them)
var built_root: Node = null
var retry_t := 0.0
var server_old := false     # the server has no town routes yet (app is newer than the server)
var current := ""          # the npc (or "well" / "bench") the panel is showing
var heard_treasure := {}   # place -> true, today's treasure rumours we heard
var crier_label: Label3D = null
var plaque_label: Label3D = null
var crier_i := 0
var crier_t := 0.0
var loading := false
var grows = null           # 1.7 world_grows.gd


func setup(m) -> void:
	M = m
	world = m.world
	world.arrived.connect(_on_arrived)
	grows = preload("res://scripts/world_grows.gd").new()
	add_child(grows)
	grows.setup(self)


func _process(delta: float) -> void:
	if world == null or world.area != "town":
		return
	if built_root != world.area_root.get_node_or_null("TownLife") or built_root == null:
		if world.npcs.size() >= 5 and world.district_folk.size() >= 6:
			_build()
		return
	for p in picks:
		var n = p.get("node")
		if n != null and is_instance_valid(n):
			p["pos"] = n.position + Vector3(0, 1.0, 0)
	# the first /town load waits for sign-in; keep trying until the town's state is here
	if state.is_empty() and not loading and not server_old:
		retry_t -= delta
		if retry_t <= 0.0:
			retry_t = 2.0
			refresh()
	crier_t -= delta
	if crier_t <= 0.0:
		crier_t = 9.0
		_crier_next()


# ------------------------------------------------------------------ building the town's people
func _build() -> void:
	var marker := Node3D.new()
	marker.name = "TownLife"
	world.area_root.add_child(marker)
	built_root = marker
	folk.clear()
	picks.clear()
	crier_label = null
	for i in range(mini(world.npcs.size(), WANDER_KEYS.size())):
		var n = world.npcs[i]["n"]
		_name(n, WANDER_KEYS[i])
	for i in range(mini(world.district_folk.size(), DISTRICT_KEYS.size())):
		var key: String = DISTRICT_KEYS[i]
		if key != "":
			_name(world.district_folk[i], key)
	for key in NEW_FOLK:
		var d: Array = NEW_FOLK[key]
		var n = world._folk(d[2], d[0], d[1], str(d[3]))
		_name(n, key)
	var cot := []
	for item in MD.TOWN:
		if str(item["m"]) == "cottage":
			cot.append(item)
	for idx in COTTAGE_FOLK:
		if idx >= cot.size():
			continue
		var c: Dictionary = cot[idx]
		var at := Vector3(float(c["p"][0]), 0, float(c["p"][2]))
		var r := deg_to_rad(float(c["r"]))
		var front := Vector3(sin(r), 0, cos(r))
		var key: String = COTTAGE_FOLK[idx]
		var n = world._folk(COTTAGE_LOOKS[key], reach(at + front * 3.0), at + front * 6.0)
		_name(n, key)
	# the well and the benches
	for item in MD.TOWN:
		var m := str(item["m"])
		if m == "well" or m == "bench" or m == "shade_tent":
			var p := Vector3(float(item["p"][0]), 0.9, float(item["p"][2]))
			world.pickables.append({"pos": p, "kind": "place", "id": "stand" if m == "shade_tent" else m, "nomap": true, "at": p})
	_build_plaque()
	if folk.has("hollis"):
		crier_label = Label3D.new()
		crier_label.billboard = BaseMaterial3D.BILLBOARD_ENABLED
		crier_label.font_size = 26
		crier_label.pixel_size = 0.0042
		crier_label.outline_size = 8
		crier_label.modulate = Color("#fff3c4")
		crier_label.outline_modulate = Color(0, 0, 0, 0.85)
		crier_label.width = 380
		crier_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		crier_label.position = Vector3(0, 2.95, 0)
		folk["hollis"].add_child(crier_label)
	crier_t = 0.5
	refresh()


# 1.6 the World Firsts plaque in the square: a stone slab with the names of the firsts
func _build_plaque() -> void:
	var at := Vector3(-4.6, 0, -1.6)
	var slab := MeshInstance3D.new()
	var bm := BoxMesh.new()
	bm.size = Vector3(1.6, 1.3, 0.22)
	var mat := StandardMaterial3D.new()
	mat.albedo_color = Color("#7d7468")
	bm.material = mat
	slab.mesh = bm
	slab.position = at + Vector3(0, 0.65, 0)
	slab.rotation.y = atan2(-at.x, -at.z)
	built_root.add_child(slab)
	plaque_label = Label3D.new()
	plaque_label.billboard = BaseMaterial3D.BILLBOARD_FIXED_Y
	plaque_label.font_size = 26
	plaque_label.pixel_size = 0.004
	plaque_label.outline_size = 6
	plaque_label.modulate = Color("#ffe6b0")
	plaque_label.outline_modulate = Color(0, 0, 0, 0.85)
	plaque_label.position = at + Vector3(0, 1.75, 0)
	plaque_label.text = "WORLD FIRSTS\n(be the first!)"
	built_root.add_child(plaque_label)
	world.pickables.append({"pos": at + Vector3(0, 1.0, 0), "kind": "place", "id": "life", "nomap": true})


func _update_plaque() -> void:
	if plaque_label == null or not is_instance_valid(plaque_label):
		return
	var f: Array = state.get("collect", {}).get("firsts", [])
	var lines := ["WORLD FIRSTS"]
	for i in range(mini(4, f.size())):
		lines.append("%s - %s" % [str(f[f.size() - 1 - i].get("name", "")), str(f[f.size() - 1 - i].get("label", "")).replace("first to ", "")])
	if f.is_empty():
		lines.append("(be the first!)")
	plaque_label.text = "\n".join(PackedStringArray(lines))


func _name(n: Node3D, key: String) -> void:
	if n == null or not is_instance_valid(n):
		return
	folk[key] = n
	var l := Label3D.new()
	l.text = NAMES.get(key, key)
	l.billboard = BaseMaterial3D.BILLBOARD_ENABLED
	l.font_size = 34
	l.pixel_size = 0.0042
	l.outline_size = 8
	l.modulate = Color("#ffd36b")
	l.outline_modulate = Color(0, 0, 0, 0.85)
	l.position = Vector3(0, 2.32, 0)
	n.add_child(l)
	var r := Label3D.new()
	r.text = ROLES.get(key, "")
	r.billboard = BaseMaterial3D.BILLBOARD_ENABLED
	r.font_size = 24
	r.pixel_size = 0.0042
	r.outline_size = 6
	r.modulate = Color("#cfe9e4")
	r.outline_modulate = Color(0, 0, 0, 0.85)
	r.position = Vector3(0, 2.12, 0)
	n.add_child(r)
	var p := {"pos": n.position + Vector3(0, 1.0, 0), "kind": "place", "id": "npc:" + key, "nomap": true, "node": n, "r": 0.6}
	world.pickables.append(p)
	picks.append(p)


func _crier_next() -> void:
	if crier_label == null or not is_instance_valid(crier_label):
		return
	var f: Array = state.get("feed", [])
	if f.is_empty():
		crier_label.text = "Hear ye! Fill the Wishing Well, charge the Crystal, light the lamps!"
		return
	crier_i = (crier_i + 1) % mini(f.size(), 5)
	crier_label.text = str(f[crier_i].get("text", ""))


# ------------------------------------------------------------------ server state
func refresh() -> void:
	if loading or M.api.token == "" or M.content == null:
		return
	loading = true
	var r: Dictionary = await M.api.get_json("/town")
	loading = false
	server_old = str(r.get("error", "")) == "not_found"
	if r.get("ok", false):
		state = r
		_update_plaque()
		if M.current == "npc" or M.current == "life":
			var s = M.screens.get(M.current)
			if s != null:
				s.redraw()


# is this person (or thing) in the area we're standing in right now?
func has_here(place: String) -> bool:
	if place.begins_with("npc:"):
		var n = folk.get(place.substr(4))
		return n != null and is_instance_valid(n) and n.is_inside_tree()
	return world.area == "town"


func npc_name(key: String) -> String:
	return NAMES.get(key, key)


# ------------------------------------------------------------------ walking up to someone
# main.go() hands "npc:<key>", "well" and "bench" here.
func go(place: String) -> void:
	var n: Node3D = null
	var target := Vector3.ZERO
	if place.begins_with("npc:"):
		var key := place.substr(4)
		n = folk.get(key)
		if n == null or not is_instance_valid(n):
			# someone with no body in town right now (the merchant on a weekday): just talk
			current = key
			M.close_panel()
			M.open_panel("npc")
			return
		target = n.global_position
		_hold(key)
	elif place.begins_with("proj:") or place == "street":
		current = place
		M.close_panel()
		M.open_panel("npc")
		return
	else:
		var best = null
		var bd := 1e9
		for p in world.pickables:
			if str(p.get("id", "")) == place:
				var d: float = world.hero.position.distance_to(p["pos"])
				if d < bd:
					bd = d
					best = p
		if best == null:
			return
		target = Vector3(best["pos"].x, 0, best["pos"].z)
	current = place.substr(4) if place.begins_with("npc:") else place
	M.close_panel()
	var hp: Vector3 = world.hero.position
	var away := Vector3(hp.x - target.x, 0, hp.z - target.z)
	if away.length() < 0.1:
		away = Vector3(0, 0, 1)
	var stand := target + away.normalized() * 1.35
	# someone who stands still (a clerk at a counter, the healer by her hall): talk to them from the
	# front, where there's room, so the camera behind you isn't stuck inside a wall
	if n != null and is_instance_valid(n) and not _wanders(n):
		var f := -n.global_transform.basis.z
		f.y = 0.0
		if f.length() > 0.1:
			var front := target + f.normalized() * 1.35
			var f2 := Vector2(front.x, front.z)
			if world._walkable(f2) and not world._blocked(f2, 0.3):
				stand = front
	await world.walk_to({"p": [stand.x, 0, stand.z], "look": [target.x, 0, target.z]}, "")
	if n != null and is_instance_valid(n):
		world._face(world.hero.position, n)
	M.open_panel("npc")


func _wanders(n: Node3D) -> bool:
	for d in world.npcs:
		if d["n"] == n:
			return true
	return false


# The nearest spot to p that you can walk up to (some cottages sit at the edge of the town).
func reach(p: Vector3) -> Vector3:
	var p2 := Vector2(p.x, p.z)
	if world._walkable(p2) and not world._blocked(p2, 0.6):
		return p
	for ring in range(1, 14):
		var rad := 0.5 * ring
		for k in range(16):
			var a := TAU * float(k) / 16.0
			var q := p2 + Vector2(cos(a), sin(a)) * rad
			if world._walkable(q) and not world._blocked(q, 0.6):
				return Vector3(q.x, p.y, q.y)
	return p


# ------------------------------------------------------------------ benches
var sit_from := Vector3.ZERO
var seated := false


# Sit the hero down on the nearest bench: on the seat, facing out, legs over the edge.
func sit_down() -> void:
	var best = null
	var bd := 1e9
	for item in MD.TOWN:
		if str(item["m"]) != "bench":
			continue
		var at := Vector3(float(item["p"][0]), 0, float(item["p"][2]))
		var d: float = world.hero.position.distance_to(at)
		if d < bd:
			bd = d
			best = item
	if best == null or bd > 4.0:
		return
	var at := Vector3(float(best["p"][0]), 0, float(best["p"][2]))
	var r := deg_to_rad(float(best["r"]))
	var front := Vector3(sin(r), 0, cos(r))
	# sit on whichever side of the seat you walked up from
	if (world.hero.position - at).dot(front) < 0.0:
		front = -front
	sit_from = world.hero.position
	world.hero.set_walking(false)
	world.hero.position = at + front * 0.12
	world._face(world.hero.position + front * 3.0)
	world.hero.sit(true, 0.5)
	seated = true


func stand_up() -> void:
	if not seated:
		return
	seated = false
	if not world.hero.seated:
		return          # already walked off (tapping elsewhere gets you up)
	world.hero.sit(false)
	if sit_from != Vector3.ZERO:
		world.hero.position = sit_from


# a wandering townsperson stops for a chat
func _hold(key: String) -> void:
	for d in world.npcs:
		if d["n"] == folk.get(key):
			# stop where they are (1.4 walkers step each frame while "busy") and wait for the chat
			if d.get("busy", false):
				d["busy"] = false
				d["paused"] = false
				d["n"].set_walking(false)
			d["wait"] = 25.0


func _on_arrived(tag: String) -> void:
	if tag in SEARCH_PLACES and heard_treasure.has(tag):
		search(tag)


func search(place: String) -> void:
	var r: Dictionary = await M.api.post("/town/search", {"place": place})
	if r.get("found", false):
		heard_treasure.erase(place)
		var parts := []
		var rw: Dictionary = r.get("reward", {})
		for o in ["coal", "iron", "crystal", "void"]:
			if rw.has(o):
				parts.append("%d %s" % [int(rw[o]), UI.ore_name(o)])
		M.toast("You found a hidden stash! " + ", ".join(PackedStringArray(parts)), UI.GOLD)
		M.log_msg("%s was right: a stash near %s. %s." % [str(r.get("from", "")), place, ", ".join(PackedStringArray(parts))], UI.GOLD)
		M.play("rare")
		M.refresh_profile()
	elif r.get("already", false):
		heard_treasure.erase(place)


# ------------------------------------------------------------------ replies that carry town news
func on_reply(r: Dictionary) -> void:
	if r.has("skill_up"):
		var su: Dictionary = r["skill_up"]
		M.toast("%s level %d!" % [str(su.get("name", "")), int(su.get("level", 0))], UI.GOLD)
		M.log_msg("Your %s is now level %d." % [str(su.get("name", "")), int(su.get("level", 0))], UI.GOLD)
		M.play("levelup")
	if r.has("tonic_saved"):
		M.toast("Nettle's tonic kept your x%d streak!" % int(r["tonic_saved"]), UI.TEAL_L)
	if r.has("wish_ore"):
		M.log_msg("Wish Hour: +%d ore." % int(r["wish_ore"]), UI.TEAL_L)
	if r.has("curio"):
		var cu: Dictionary = r["curio"]
		M.toast("Curio found: %s! (Odile's Curio Book)" % str(cu.get("name", "")), UI.GOLD)
		M.log_msg("You found a curio: %s." % str(cu.get("name", "")), UI.GOLD)
		M.play("rare")
	elif r.has("scrap"):
		M.log_msg("You found a map scrap (%d). Maren the Cartographer collects them." % int(r["scrap"]), UI.TEAL_L)
	if r.has("legend"):
		M.toast("LEGENDARY CATCH: %s!" % str(r["legend"]), UI.GOLD)
	if r.has("wish") or r.has("lantern") or r.has("curio"):
		refresh()
