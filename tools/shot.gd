extends SceneTree
# Dev tool: renders the 3D town (no server needed) and saves screenshots.
#   cd app && xvfb-run godot --path . --rendering-driver opengl3 --script res://../tools/shot.gd -- OUT_DIR [HOUR]
# Each shot: [name, hero x, hero z, camera yaw (deg), camera distance, camera height]
var world
var frames := 0
var out := "/tmp/shots"
var shots := [
	["town", 0.0, 6.5, 0.0, 7.4, 5.2],
	["town_high", 0.0, 10.0, 0.0, 16.0, 11.0],
	["duel_overview", -30.0, 2.0, -70.0, 15.0, 9.0],
	["duel_pits", -36.0, 0.5, 200.0, 11.0, 8.0],
	["duel_hall", -42.0, -1.0, 0.0, 8.0, 4.5],
	["exchange_overview", 42.0, 20.0, 0.0, 14.0, 9.0],
	["exchange_close", 42.0, 9.6, 0.0, 7.4, 5.2],
	["road_west", -14.0, 0.0, -90.0, 7.4, 5.2],
	# v1.2 classic camera: [.., pitch deg, zoom m]
	["cam_default", 0.0, 6.5, 0.0, 0, 0, 30.0, 8.5],
	["cam_low_close", 0.0, 6.5, 0.0, 0, 0, 22.5, 4.5],
	["cam_high_far", 0.0, 6.5, 0.0, 0, 0, 67.5, 15.0],
	["cam_tall_extra", 0.0, 6.5, 0.0, 0, 0, 86.0, 22.0],
	["cam_east_exchange", 34.0, 9.6, -90.0, 0, 0, 40.0, 12.0],
]
var cur := -1


func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	if args.size() > 0:
		out = args[0]
	DirAccess.make_dir_recursive_absolute(out)
	root.size = Vector2i(720, 1280)
	world = load("res://scripts/world.gd").new()
	world.debug_hour = float(args[1]) if args.size() > 1 else 13.0
	root.add_child(world)


func _setup(i: int) -> void:
	var s: Array = shots[i]
	world.hero.position = Vector3(s[1], 0, s[2])
	world.cam_yaw = deg_to_rad(s[3])
	world.hero.rotation.y = world.cam_yaw
	world.set_cam_offset(s[4], s[5])
	if s.size() > 6:
		world.cam_pitch = deg_to_rad(s[6])
	if s.size() > 7:
		world.cam_zoom = s[7]
	world._snap_camera()


func _process(_d: float) -> bool:
	frames += 1
	if frames == 2:
		world.show_area("town")
		world.build_hero({}, "starter")
		for n in world.npcs:
			n["busy"] = true
		cur = 0
		_setup(0)
		return false
	if cur >= 0 and frames % 12 == 0:
		root.get_texture().get_image().save_png(out + "/" + str(shots[cur][0]) + ".png")
		cur += 1
		if cur >= shots.size():
			return true
		_setup(cur)
	return false
