extends SceneTree
# Dev tool (1.4 solid people): records frames of the hero walking at people, for before/after clips.
#   xvfb-run godot --path app --rendering-driver opengl3 --script res://../tools/solid_clip.gd -- OUT_DIR
# Uses only calls that also exist in 1.3.0, so the same script records the "before" too.
var world
var out := "/tmp/clip"
var frames := 0
var scene_i := -1
var t := 0.0
var shot := 0
var went := false
var scenes := []


func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	if args.size() > 0:
		out = args[0]
	DirAccess.make_dir_recursive_absolute(out)
	root.size = Vector2i(540, 720)
	world = load("res://scripts/world.gd").new()
	world.debug_hour = 13.0
	root.add_child(world)


func _start(i: int) -> void:
	scene_i = i
	t = 0.0
	shot = 0
	went = false
	var s: Dictionary = scenes[i]
	world._place_hero({"p": s["from"], "look": s["to"]})
	if s.has("npc"):
		world.npcs[0]["n"].position = Vector3(s["npc"][0], 0, s["npc"][2])
		world.npcs[0]["n"].rotation.y = PI * 0.75
	world.cam_yaw = deg_to_rad(float(s["yaw"]))
	world.cam_pitch = deg_to_rad(52.0)
	world.cam_zoom = 9.0
	world._snap_camera()


func _process(delta: float) -> bool:
	frames += 1
	if frames == 2:
		world.show_area("town")
		world.build_hero({}, "starter")
		for n in world.npcs:
			n["wait"] = 1e9
		var healer: Vector3 = world.district_folk[0].position
		scenes = [
			{"name": "road", "from": [0, 0, 6.5], "to": [6.0, 0, 3.19], "npc": [3.0, 0, 4.85], "yaw": -20.0},
			{"name": "healer", "from": [healer.x - 1.0, 0, healer.z + 5.0], "to": [healer.x, 0, healer.z], "yaw": 10.0},
		]
		return false
	if frames < 30:
		return false
	if scene_i < 0:
		_start(0)
		return false
	t += delta
	if t > 0.5 and not went:
		went = true
		var s: Dictionary = scenes[scene_i]
		world.walk_to_point(Vector3(s["to"][0], 0, s["to"][2]))
	if t > 0.4:
		root.get_texture().get_image().save_png("%s/%s_%03d.png" % [out, scenes[scene_i]["name"], shot])
		shot += 1
	if shot >= 75:
		if scene_i + 1 < scenes.size():
			_start(scene_i + 1)
		else:
			quit()
	return false
