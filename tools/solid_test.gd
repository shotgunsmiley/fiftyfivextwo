extends SceneTree
# Dev tool (1.4 solid people): walks the hero into and past people and checks nobody overlaps.
#   xvfb-run godot --path app --rendering-driver opengl3 --script res://../tools/solid_test.gd -- OUT_DIR
# Prints PASS/FAIL per case and saves a top-down shot at the end of each case.
var world
var out := "/tmp/solid"
var frames := 0
var case_i := -1
var t_case := 0.0
var min_d := 99.0
var fails := 0
var cases := []
var soft = null


func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	if args.size() > 0:
		out = args[0]
	DirAccess.make_dir_recursive_absolute(out)
	root.size = Vector2i(720, 1280)
	world = load("res://scripts/world.gd").new()
	world.debug_hour = 13.0
	root.add_child(world)


func _start(i: int) -> void:
	case_i = i
	t_case = 0.0
	min_d = 99.0
	var c: Dictionary = cases[i]
	world._place_hero({"p": c["from"], "look": c["to"]})
	if c.has("npc"):
		var n = world.npcs[0]
		n["n"].position = Vector3(c["npc"][0], 0, c["npc"][2])
		n["busy"] = false
		n["wait"] = 1e9
		if c.has("npc_to"):
			var g := Vector2(c["npc_to"][0], c["npc_to"][2])
			n["pts"] = world._path_between(Vector2(c["npc"][0], c["npc"][2]), g, n["n"])
			n["goal"] = g
			n["speed"] = 1.6
			n["hold"] = 0.0
			n["cd"] = 0.0
			n["paused"] = false
			n["busy"] = true
			n["n"].set_walking(true)
	if c.has("player"):
		var h = load("res://scripts/hero.gd").new()
		world.add_child(h)
		h.build({}, "starter")
		h.position = Vector3(c["player"][0], 0, c["player"][2])
		world.add_player_body(h)
		soft = h
	world.walk_to_point(Vector3(c["to"][0], 0, c["to"][2]))


func _min_gap() -> float:
	var h := Vector2(world.hero.position.x, world.hero.position.z)
	var best := 99.0
	for p in world._people(world.hero):
		best = minf(best, h.distance_to(p))
	return best


var shot_wait := -1
var shot_name := ""


func _top_shot(name: String) -> void:
	world.cam_pitch = deg_to_rad(80.0)
	world.cam_zoom = 7.0
	world._snap_camera()
	shot_name = name
	shot_wait = 3


func _process(delta: float) -> bool:
	frames += 1
	if frames == 2:
		world.show_area("town")
		world.build_hero({}, "starter")
		for n in world.npcs:
			n["wait"] = 1e9
		var folk = world.district_folk
		var healer: Vector3 = folk[0].position
		var mq: Vector3 = world.mannequins[2].position
		var clerk: Vector3 = folk[folk.size() - 1].position
		cases = [
			# tap right on the healer: stop beside them, on your side
			{"name": "tap_on_healer", "from": [healer.x, 0, healer.z + 5.0], "to": [healer.x, 0, healer.z], "stop_near": healer},
			# walk straight through the healer's spot to the far side: go around
			{"name": "through_healer", "from": [healer.x, 0, healer.z + 3.0], "to": [healer.x, 0, healer.z - 2.0]},
			# walk along the mannequin row
			{"name": "past_mannequins", "from": [mq.x - 3.5, 0, mq.z + 1.4], "to": [mq.x + 3.5, 0, mq.z + 1.4]},
			# tap on a clerk
			{"name": "tap_on_clerk", "from": [clerk.x - 4.0, 0, clerk.z + 3.0], "to": [clerk.x, 0, clerk.z], "stop_near": clerk, "near": 2.2},
			# a townsperson stands in the road in town
			{"name": "townsperson_in_road", "from": [0, 0, 6.5], "to": [6.0, 0, 3.19], "npc": [3.0, 0, 4.9]},
			# a townsperson walks straight at you while you walk: nobody passes through anybody
			{"name": "townsperson_head_on", "from": [0, 0, 6.5], "to": [6.5, 0, -3.75], "npc": [5.5, 0, -2.0], "npc_to": [0.5, 0, 5.5]},
			# another live player stands where you tap: stop beside them, not on them
			{"name": "tap_on_player", "from": [-3.0, 0, 9.0], "to": [3.0, 0, 9.0], "player": [3.0, 0, 9.0]},
			{"name": "townsperson_crossing", "from": [-6.0, 0, 3.5], "to": [6.0, 0, 3.5], "npc": [0.0, 0, -0.5], "npc_to": [0.0, 0, 7.0]},
		]
		return false
	if frames < 30:
		return false
	if case_i < 0:
		_start(0)
		return false
	if shot_wait > 0:
		shot_wait -= 1
		if shot_wait == 0:
			root.get_texture().get_image().save_png(out + "/" + shot_name + ".png")
			if case_i + 1 < cases.size():
				_start(case_i + 1)
			else:
				print("DONE fails=%d" % fails)
				quit(1 if fails > 0 else 0)
		return false
	t_case += delta
	if t_case > 0.15:
		min_d = minf(min_d, _min_gap())
	var walking: bool = not world._hero_walk.is_empty()
	if (not walking and t_case > 0.5) or t_case > 15.0:
		var c: Dictionary = cases[case_i]
		var ok := min_d >= 0.38
		var msg := "%s: closest person %.2f m" % [c["name"], min_d]
		if c.has("stop_near"):
			var sn: Vector3 = c["stop_near"]
			var ds := Vector2(world.hero.position.x, world.hero.position.z).distance_to(Vector2(sn.x, sn.z))
			msg += ", stopped %.2f m from them" % ds
			ok = ok and ds < float(c.get("near", 1.3))
		if c.has("player"):
			var sp: Vector3 = soft.position
			var dp := Vector2(world.hero.position.x, world.hero.position.z).distance_to(Vector2(sp.x, sp.z))
			msg += ", ended %.2f m from the other player" % dp
			ok = dp >= 0.55 and dp < 1.3
			world.remove_player_body(soft)
			soft.queue_free()
		if t_case > 15.0:
			msg += " (timed out)"
			ok = false
		print(("PASS " if ok else "FAIL ") + msg)
		if not ok:
			fails += 1
		_top_shot("%02d_%s" % [case_i, c["name"]])
	return false
