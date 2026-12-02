extends SceneTree
# Dev tool (paper style prototype): matching captures of the classic and the paper hero.
#   cd app && xvfb-run -a -s "-screen 0 720x1280x24" godot --path . --rendering-driver opengl3 \
#       --fixed-fps 30 --script res://../tools/paper_shot.gd -- OUT_DIR MODE STYLE [hour]
# MODE: stills (game camera all round, close-ups, night, behind the well), walk, run, swing, turn
# STYLE: paper | classic. Clips write numbered frames (30 fps): ffmpeg -i OUT/f_%04d.png ...
var out := "/tmp/paper"
var mode := "stills"
var style := "paper"
var hour := 14.0
var world
var t := 0.0
var step := 0
var frame := 0
var plan := []
var started := false
var close_cam: Camera3D = null
const SPOT := Vector3(1.5, 0, 4.6)
const LOOK := {"body": 0, "hair_style": 0, "hair_color": 0, "face": 3, "shirt": 0, "top": 2, "pants": 0}


func _initialize() -> void:
	var a := OS.get_cmdline_user_args()
	if a.size() > 0: out = a[0]
	if a.size() > 1: mode = a[1]
	if a.size() > 2: style = a[2]
	if a.size() > 3: hour = float(a[3])
	DirAccess.make_dir_recursive_absolute(out)
	root.size = Vector2i(720, 1280)
	world = load("res://scripts/world.gd").new()
	world.art_style = style
	root.add_child(world)


func _cam(pos: Vector3, pitch: float, zoom: float, yaw: float) -> void:
	if close_cam != null:
		world.camera.current = true
	world.cam_yaw = deg_to_rad(yaw)
	world.cam_pitch = deg_to_rad(pitch)
	world.cam_zoom = zoom
	world._snap_camera()


func _close(feet: Vector3, off: Vector3, look_h: float, fov: float) -> void:
	if close_cam == null:
		close_cam = Camera3D.new()
		world.add_child(close_cam)
	close_cam.fov = fov
	close_cam.near = 0.05
	close_cam.position = feet + off
	close_cam.look_at(feet + Vector3(0, look_h, 0), Vector3.UP)
	close_cam.current = true


func _shot(name: String) -> void:
	root.get_texture().get_image().save_png(out + "/" + name + ".png")
	print("shot ", name)


func _process(delta: float) -> bool:
	if not started:
		started = true
		world.debug_hour = hour
		world.set_season("summer")
		world.show_area("town")
		world.build_hero(LOOK, "starter")
		world._update_sky(true)
		world.hero.position = SPOT
		world.hero.rotation.y = deg_to_rad(180.0)
		return false
	t += delta
	match mode:
		"stills":
			return _stills()
		"walk", "run":
			return _walk(mode == "run")
		"swing":
			return _swing()
		"turn":
			return _turn()
	return true


func _stills() -> bool:
	if plan.is_empty():
		# [name, kind, args...]: game camera at eight yaws, close-ups, high camera
		for y in [0, 45, 90, 135, 180, 225, 270, 315]:
			plan.append(["game_yaw%03d" % y, "cam", 30.0, 7.5, 180.0 + y])
		plan.append(["high_cam", "cam", 75.0, 9.0, 200.0])
		plan.append(["close_front", "close", Vector3(0, 1.1, -3.4), 1.0, 34.0])
		plan.append(["close_34", "close", Vector3(-2.4, 1.1, -2.4), 1.0, 34.0])
		plan.append(["close_side", "close", Vector3(-3.4, 1.1, 0.0), 1.0, 34.0])
		plan.append(["close_back", "close", Vector3(0, 1.1, 3.4), 1.0, 34.0])
		plan.append(["behind_well", "well"])
		plan.append(["square_wide", "cam", 35.0, 11.0, 200.0])
	if t < 1.5:
		return false
	if step >= plan.size() * 2:
		return true
	var p: Array = plan[step / 2]
	if step % 2 == 0:
		world.hero.position = SPOT
		world.hero.rotation.y = deg_to_rad(180.0)
		match p[1]:
			"cam":
				_cam(SPOT, p[2], p[3], p[4])
			"close":
				_close(SPOT, p[2], p[3], p[4])
			"well":
				# the hero half behind the well, seen from the square
				world.hero.position = Vector3(-1.16, 0, 6.6)
				_cam(Vector3(-1.16, 0, 6.6), 26.0, 7.0, 180.0)
		t = 1.2
	else:
		_shot(p[0])
		t = 0.0
	step += 1
	return false


func _walk(run: bool) -> bool:
	if step == 0:
		if t < 1.5:
			return false
		world.hero.position = Vector3(-2.4 if not run else -8.0, 0, -3.6)
		_cam(Vector3(0, 0, -3.6), 18.0, 5.0, 180.0)
		world._walk_path([Vector2(2.4, -3.6)] if not run else [Vector2(8.0, -3.6)])
		step = 1
		return false
	# follow camera is the game's own; save every frame
	_shot("f_%04d" % frame)
	frame += 1
	return frame >= (80 if not run else 110)


func _swing() -> bool:
	if step == 0:
		if t < 1.5:
			return false
		world.hero.rotation.y = deg_to_rad(90.0)
		_cam(SPOT, 22.0, 4.5, 180.0)
		step = 1
		return false
	if frame % 30 == 5:
		world.hero.swing()
	_shot("f_%04d" % frame)
	frame += 1
	return frame >= 95


func _turn() -> bool:
	# the camera circles the standing hero once: every view and every flip
	if t < 1.5 and frame == 0:
		return false
	_cam(SPOT, 26.0, 5.0, 180.0 + frame * 3.0)
	_shot("f_%04d" % frame)
	frame += 1
	return frame >= 120
