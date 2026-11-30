extends SceneTree
# Dev tool (graphics polish): screenshots the town from fixed camera spots with no server.
#   cd app && xvfb-run -s "-screen 0 720x1280x24" godot --path . --rendering-driver opengl3 --script res://../tools/gfx_shot.gd -- OUT_DIR [hour] [quality]
var out := "/tmp/gfx"
var hour := 14.0
var quality := ""
var season := "summer"
var top_view := ""
var people := false    # close-ups of the player and townsfolk instead of town views
var look := "m"        # people mode: "m" or "f" hero
var close_cam: Camera3D = null
var t := 0.0
var step := 0
var world
var plan := []
var ready_done := false


func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	if args.size() > 0:
		out = args[0]
	if args.size() > 1:
		hour = float(args[1])
	if args.size() > 2:
		quality = args[2]
	if args.size() > 3:
		season = args[3]
	if args.size() > 4:
		top_view = args[4]
	if args.size() > 5 and args[5] == "people":
		people = true
	if args.size() > 6:
		look = args[6]
	DirAccess.make_dir_recursive_absolute(out)
	root.size = Vector2i(720, 1280)
	world = load("res://scripts/world.gd").new()
	if quality != "":
		world.gfx_quality = quality
	root.add_child(world)
	plan = [
		["square", Vector3(2.5, 0, 4.0), 30.0, 9.5, 200.0],
		["hall", Vector3(5.0, 0, -3.5), 35.0, 9.0, 40.0],
		["mine", Vector3(0, 0, -6.0), 28.0, 9.0, 160.0],
		["wide", Vector3(0, 0, 3.0), 45.0, 22.0, 180.0],
		["tavern", Vector3(4.5, 0, 5.5), 26.0, 7.0, 225.0],
		["cottage", Vector3(20.5, 0, -3.0), 30.0, 8.0, 0.0],
		["duel", Vector3(-28.0, 0, -1.0), 34.0, 11.0, 90.0],
		["exchange_road", Vector3(20.0, 0, 0.0), 32.0, 10.0, 90.0],
	]


func _process(delta: float) -> bool:
	if not ready_done:
		ready_done = true
		world.debug_hour = hour
		world.set_season(season)
		world.show_area("town")
		world.build_hero({}, "starter")
		world._update_sky(true)
		if people:
			if look == "f":
				world.build_hero({"body": 1, "hair_style": 3, "face": 0, "shirt": 4, "top": 3, "legs": 1, "hair_color": 3}, "iron")
			else:
				world.build_hero({"body": 0, "hair_style": 4, "face": 3, "shirt": 2, "top": 1}, "iron")
			# [name, pos, pitch, zoom, yaw, hero_rot, (close-up camera offset from the feet, look-at height, fov)]
			plan = [
				["p_face", Vector3(1.5, 0, 5.0), 14.0, 3.2, 180.0, 0.0, Vector3(0.0, 1.74, -1.1), 1.7, 30.0],
				["p_face_34", Vector3(1.5, 0, 5.0), 14.0, 3.2, 180.0, 0.0, Vector3(-0.78, 1.76, -0.8), 1.7, 30.0],
				["p_face_side", Vector3(1.5, 0, 5.0), 14.0, 3.2, 180.0, 0.0, Vector3(-1.1, 1.72, -0.02), 1.69, 30.0],
				["p_side", Vector3(1.5, 0, 5.0), 12.0, 3.3, 180.0, 90.0],
				["p_front", Vector3(1.5, 0, 5.0), 14.0, 3.2, 180.0, 0.0],
				["p_three_q", Vector3(1.5, 0, 5.0), 18.0, 3.4, 225.0, 0.0],
				["p_back", Vector3(1.5, 0, 5.0), 24.0, 3.6, 0.0, 0.0],
				["p_game_cam", Vector3(1.5, 0, 5.0), 30.0, 8.5, 160.0, 0.0],
				["p_folk", Vector3(-6.0, 0, 3.5), 28.0, 7.0, 300.0, 60.0],
				["p_folk2", Vector3(6.5, 0, -3.0), 28.0, 7.0, 60.0, 200.0],
			]
		return false
	t += delta
	if step == -1:
		return false
	if world.area == "" or world.hero == null:
		return false
	if step >= plan.size() * 2:
		if top_view != "":
			if step < 999:
				step = 999
				_top()
			return false
		return true
	if t < 2.0:
		return false
	var i := step / 2
	var p: Array = plan[i]
	if step % 2 == 0:
		world.hero.position = p[1]
		if p.size() > 5:
			world.hero.rotation.y = deg_to_rad(p[5])
		world.cam_yaw = deg_to_rad(p[4])
		world.cam_pitch = deg_to_rad(p[2])
		world.cam_zoom = p[3]
		world._snap_camera()
		if p.size() > 6:
			if close_cam == null:
				close_cam = Camera3D.new()
				world.add_child(close_cam)
			close_cam.fov = p[8]
			close_cam.near = 0.05
			close_cam.position = p[1] + p[6]
			close_cam.look_at(p[1] + Vector3(0, p[7], 0), Vector3.UP)
			close_cam.current = true
		elif close_cam != null:
			world.camera.current = true
		t = 1.0
	else:
		root.get_texture().get_image().save_png(out + "/" + p[0] + ".png")
		print("shot ", p[0])
		t = 0.0
	step += 1
	return false


# a straight-down map of the area (for placing props): x right, z down, 1 px = 2 cm
func _top() -> void:
	var parts := top_view.split(",")    # cx,cz,size_m
	var cam := Camera3D.new()
	cam.projection = Camera3D.PROJECTION_ORTHOGONAL
	cam.size = float(parts[2])
	cam.far = 200.0
	root.add_child(cam)
	cam.look_at_from_position(Vector3(float(parts[0]), 60, float(parts[1])), Vector3(float(parts[0]), 0, float(parts[1])), Vector3.FORWARD)
	cam.current = true
	for i in range(3):
		await process_frame
	root.size = Vector2i(1280, 1280)
	for i in range(3):
		await process_frame
	root.get_texture().get_image().save_png(out + "/top.png")
	print("shot top")
	quit()
