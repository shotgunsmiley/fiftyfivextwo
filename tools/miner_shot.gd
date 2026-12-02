extends SceneTree
# Dev tool (1.6 miner): the starter miner in the real town, from the game's own portrait camera.
#   cd app && xvfb-run -a -s "-screen 0 720x1280x24" godot --path . --rendering-driver opengl3 \
#     --script res://../tools/miner_shot.gd -- OUT_DIR [stills|clip|route|face|slip] [season] [debug] [clip zoom]
# face: three face close-ups only. stills: standing by the tavern (game camera), rear three-quarter and side while walking, face
#   close-ups, a front/side/back turnaround. debug 4 renders everything plain grey (shape check).
# clip: a gameplay run at 30 fps saved as PNG frames (stand, walk across, walk away, turn, stop,
#   mine). Run it with --fixed-fps 30 so game time matches the video, then ffmpeg -framerate 30.
# slip: walks a straight line back and forth and prints how far the planted boot slides.
# route: walks the same town route with townsfolk about and prints frame-time stats.
var out := "/tmp/miner"
var mode := "stills"
var season := "winter"
var dbg := 0
var zoom_k := 1.0     # clip: camera distance as a share of the game's default
var world
var t := 0.0
var started := false
var close_cam: Camera3D = null
var frame := 0
var times := []

const LOOK := {}     # the starter look: what a new player gets
const TAVERN := Vector3(1.5, 0, 5.0)
const CLIP := Vector3(3.0, 0, 5.0)     # the clip's patch of open square, clear of the well


func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	if args.size() > 0:
		out = args[0]
	if args.size() > 1:
		mode = args[1]
	if args.size() > 2:
		season = args[2]
	if args.size() > 3:
		dbg = int(args[3])
	if args.size() > 4:
		zoom_k = float(args[4])
	DirAccess.make_dir_recursive_absolute(out)
	root.size = Vector2i(720, 1280)
	world = load("res://scripts/world.gd").new()
	root.add_child(world)


func _process(delta: float) -> bool:
	if not started:
		started = true
		world.debug_hour = 14.0
		world.set_season(season)
		world.show_area("town")
		world.build_hero(LOOK, "starter")
		world._update_sky(true)
		if dbg and world.hero._look_mat != null:
			world.hero._look_mat.set_shader_parameter("debug", dbg)
		match mode:
			"stills":
				_stills()
			"clip":
				_clip()
			"route":
				_route()
			"face":
				_faces()
			"slip":
				_slip_run()
			"folk":
				_folk_lineup()
			"fit":
				_fit()
	return false


func _wait(s: float) -> void:
	await create_timer(s).timeout


func _shot(name: String) -> void:
	await process_frame
	await process_frame
	root.get_texture().get_image().save_png(out + "/" + name + ".png")
	print("shot ", name)


func _cam(yaw_deg: float, pitch_deg: float = -1.0, zoom: float = -1.0) -> void:
	if close_cam != null:
		close_cam.queue_free()
		close_cam = null
	world.camera.current = true
	world.cam_yaw = deg_to_rad(yaw_deg)
	if pitch_deg >= 0.0:
		world.cam_pitch = deg_to_rad(pitch_deg)
	if zoom > 0.0:
		world.cam_zoom = zoom
	world._snap_camera()


func _close(off: Vector3, look_h: float, fov: float) -> void:
	if close_cam == null:
		close_cam = Camera3D.new()
		world.add_child(close_cam)
	close_cam.fov = fov
	close_cam.near = 0.05
	var h: Node3D = world.hero
	close_cam.position = h.position + h.basis * off
	close_cam.look_at(h.position + Vector3(0, look_h, 0), Vector3.UP)
	close_cam.current = true


func _stills() -> void:
	var h = world.hero
	var p0: float = world.cam_pitch
	var z0: float = world.cam_zoom
	h.position = TAVERN
	h.rotation.y = deg_to_rad(200.0)
	await _wait(2.0)
	# 1. standing by the tavern from the normal game camera (default pitch and zoom)
	_cam(160.0, rad_to_deg(p0), z0)
	await _wait(0.5)
	await _shot("game_stand")
	# 2-3. walking: rear three-quarter at normal zoom, and from the side
	var dest := TAVERN + Vector3(-3.5, 0, -2.0)
	world._walk_path([Vector2(dest.x, dest.z)])
	await _wait(0.55)
	_cam(rad_to_deg(h.rotation.y) + 180.0 + 35.0, rad_to_deg(p0), z0)
	await _shot("game_walk_rear34")
	h.position = TAVERN
	world._walk_path([Vector2(TAVERN.x + 3.5, TAVERN.z)])
	await _wait(0.6)
	_close(Vector3(-3.2, 1.2, 0.0), 0.9, 30.0)
	await _shot("walk_side")
	await _wait(0.18)
	_close(Vector3(-3.2, 1.2, 0.0), 0.9, 30.0)
	await _shot("walk_side2")
	await _wait(1.5)
	# 4. close-ups and a turnaround, standing
	h.position = TAVERN
	h.rotation.y = 0.0
	await _wait(1.0)
	_close(Vector3(0.0, 1.72, -1.0), 1.66, 30.0)
	await _shot("face")
	_close(Vector3(-1.0, 1.70, -0.02), 1.66, 30.0)
	await _shot("face_side")
	_close(Vector3(0.0, 1.1, -3.6), 0.92, 32.0)
	await _shot("turn_front")
	_close(Vector3(-3.6, 1.1, 0.0), 0.92, 32.0)
	await _shot("turn_side")
	_close(Vector3(0.0, 1.1, 3.6), 0.92, 32.0)
	await _shot("turn_back")
	_close(Vector3(-2.6, 1.3, -2.6), 0.92, 32.0)
	await _shot("turn_34")
	quit()


# Just the face close-ups (quick look-dev loop).
func _faces() -> void:
	var h = world.hero
	h.position = TAVERN
	h.rotation.y = 0.0
	await _wait(1.0)
	_close(Vector3(0.0, 1.72, -1.0), 1.66, 30.0)
	await _shot("face")
	_close(Vector3(-1.0, 1.70, -0.02), 1.66, 30.0)
	await _shot("face_side")
	_close(Vector3(-0.7, 1.70, -0.7), 1.66, 30.0)
	await _shot("face_34")
	_close(Vector3(0.0, 1.1, -3.6), 0.92, 32.0)
	await _shot("turn_front")
	_close(Vector3(-2.6, 1.3, 2.6), 0.92, 32.0)
	await _shot("turn_back34")
	_close(Vector3(1.1, 0.35, -0.6), 0.12, 34.0)
	await _shot("pick")
	quit()


# The gameplay clip: frames are written as fast as they render, then played back at 30 fps.
const FPS := 30.0
var _rec := false
var _n := 0


func _clip() -> void:
	Engine.max_fps = 0
	var h = world.hero
	h.position = CLIP + Vector3(2.5, 0, 0)
	h.rotation.y = deg_to_rad(90.0)
	_cam(0.0, -1.0, world.cam_zoom * zoom_k)          # from the tavern side, so the square's crystal stays behind him
	await _wait(2.0)
	_rec = true
	await _hold(1.5)                                             # standing
	await _walk_to(CLIP + Vector3(-1.5, 0, 0))                 # across the camera
	await _hold(0.4)
	await _walk_to(CLIP + Vector3(-1.5, 0, -2.2))              # away from the camera
	await _walk_to(CLIP + Vector3(1.8, 0, -2.2))               # a sharp turn
	await _hold(1.0)                                             # stop and settle
	await _walk_to(CLIP + Vector3(1.8, 0, -0.7))               # a short tap toward the camera
	await _hold(0.5)
	h.swing()                                                    # begin mining
	await _hold(0.9)
	h.swing()
	await _hold(1.2)
	_rec = false
	print("frames ", _n)
	print("SLIP planted-boot drift: mean %.3f m/s (signed along heading %.3f) over %.1f s of stance (walk speed %.1f m/s)" % [_slip / maxf(_slip_t, 0.001), _slip_signed / maxf(_slip_t, 0.001), _slip_t, world.WALK_SPEED])
	quit()


func _hold(s: float) -> void:
	var k := int(s * FPS)
	for i in k:
		await _frame()


func _walk_to(p: Vector3) -> void:
	var done := [false]
	var go := func():
		await world._walk_path([Vector2(p.x, p.z)])
		done[0] = true
	go.call()
	var guard := 0
	while not done[0] and guard < 600:
		await _frame()
		guard += 1


# Advance the game by exactly 1/30 s per saved frame, so playback speed is real.
func _frame() -> void:
	Engine.time_scale = 1.0
	await process_frame
	_slip_sample()
	if _rec:
		root.get_texture().get_image().save_png("%s/f%05d.png" % [out, _n])
		_n += 1


func _slip_run() -> void:
	Engine.max_fps = 0
	var h = world.hero
	h.position = TAVERN + Vector3(-2.0, 0, 0)
	h.rotation.y = deg_to_rad(-90.0)
	await _wait(1.0)
	for i in 2:
		await _walk_to(TAVERN + Vector3(2.4, 0, 0))
		await _hold(0.4)
		await _walk_to(TAVERN + Vector3(-2.0, 0, 0))
		await _hold(0.4)
	print("SLIP planted-boot drift: mean %.3f m/s (signed along heading %.3f) over %.1f s" % [_slip / maxf(_slip_t, 0.001), _slip_signed / maxf(_slip_t, 0.001), _slip_t])
	quit()


# The miner beside the townsfolk roles (traveller, rogue, guard, worker, plain), front and back.
func _folk_lineup() -> void:
	var HS = load("res://scripts/hero.gd")
	var rng := RandomNumberGenerator.new()
	rng.seed = 5
	var row := []
	var roles := ["traveler", "rogue", "", "guard", "worker"]
	for i in roles.size():
		var lk: Dictionary = HS.random_look(rng)
		if roles[i] != "":
			HS.role_look(lk, roles[i])
		var n = HS.new()
		world.add_child(n)
		n.build(lk, "starter")
		if lk.has("tool"):
			n.set_tool(lk["tool"])
		row.append(n)
	var h = world.hero
	row.insert(2, h)
	# open snow between the square and the tavern, shot from the tavern side
	var c := Vector3(3.7, 0, 5.0)
	for i in row.size():
		row[i].position = c + Vector3(-2.25 + 0.9 * i, 0, 0)
		row[i].rotation.y = PI
	await _wait(1.5)
	if close_cam == null:
		close_cam = Camera3D.new()
		world.add_child(close_cam)
	close_cam.fov = 68.0
	close_cam.current = true
	close_cam.position = c + Vector3(0, 1.5, 7.6)
	close_cam.look_at(c + Vector3(0, 0.9, 0), Vector3.UP)
	await _shot("folk_front")
	for n in row:
		n.rotation.y = 0.0
	await _shot("folk_back")
	for n in row:
		n.rotation.y = -PI * 0.5
		n.set_walking(true, 1.6)
	await _wait(0.45)
	await _shot("folk_walk_side")
	quit()


# Clothing fit check: every body and top (plus armour and the hood), close on the neck and
# shoulders from the game's elevated 3/4 angle, front, side and back, standing and mid-stride.
const FIT_LOOKS := {
	"m_work": {}, "m_long": {"top": 1}, "m_vest": {"top": 2}, "m_bodice": {"top": 3},
	"f_work": {"body": 1}, "f_long": {"body": 1, "top": 1}, "f_vest": {"body": 1, "top": 2}, "f_bodice": {"body": 1, "top": 3, "legs": 1},
	"m_guard": {"top": 1, "gear": ["breastplate", "pauldrons", "vambraces", "greaves"], "role": "guard", "tool": "sword"},
	"m_hood": {"top": 1, "gear": ["hood"], "hair_style": 5, "role": "traveler", "accent": 2},
	"f_helm": {"body": 1, "top": 1, "gear": ["helm", "pauldrons"]},
}


func _fit() -> void:
	var h = world.hero
	var only: String = season if FIT_LOOKS.has(season) else ""
	h.position = TAVERN
	for key in FIT_LOOKS:
		if only != "" and key != only:
			continue
		var lk: Dictionary = FIT_LOOKS[key].duplicate()
		if not lk.has("tool"):
			lk["tool"] = "pickaxe"
		world.build_hero(lk, "starter")
		h = world.hero
		if dbg and h._look_mat != null:
			h._look_mat.set_shader_parameter("debug", dbg)
		h.position = TAVERN
		h.rotation.y = 0.0
		h.set_walking(false)
		await _wait(0.8)
		var hy: float = 1.5 if key.begins_with("f") else 1.55
		# the game camera looks down at about 35 degrees from his front-right
		_close(Vector3(0.75, hy + 0.55, -0.75), hy - 0.05, 30.0)
		await _shot(key + "_a_high34")
		_close(Vector3(0.0, hy + 0.05, -0.95), hy - 0.06, 30.0)
		await _shot(key + "_b_front")
		_close(Vector3(-0.95, hy + 0.05, 0.0), hy - 0.06, 30.0)
		await _shot(key + "_c_side")
		_close(Vector3(0.0, hy + 0.1, 0.95), hy - 0.06, 30.0)
		await _shot(key + "_d_back")
		_close(Vector3(0.45, hy + 0.95, -0.35), hy + 0.2, 30.0)
		await _shot(key + "_d2_crown")
		_close(Vector3(1.9, 1.9, -2.6), 0.95, 34.0)
		await _shot(key + "_e_body34")
		# mid-stride and arms up (combat / mining) to check the fit while moving
		h.set_walking(true, 2.0)
		await _wait(0.42)
		_close(Vector3(1.9, 1.9, -2.6), 0.95, 34.0)
		await _shot(key + "_f_walk")
		h.set_walking(true, 5.0)
		await _wait(0.3)
		_close(Vector3(1.9, 1.9, -2.6), 0.95, 34.0)
		await _shot(key + "_f2_run")
		h.set_walking(false)
		await _wait(0.4)
		if h.tool == "sword":
			h.en_garde()
			await _wait(0.3)
			h.lunge(0.7)
			await _wait(0.18)
			_close(Vector3(1.6, 1.8, -2.2), 1.1, 38.0)
			await _shot(key + "_g_lunge")
			await _wait(1.2)
			continue
		h.swing()
		await _wait(0.09)
		_close(Vector3(1.6, 1.8, -2.2), 1.1, 38.0)
		await _shot(key + "_g_raise")
		await _wait(0.8)
		h.rotation.y = 0.0
	quit()


# Foot slip: while one boot is the lower (planted) one, how far its sole slides over the ground.
var _slip := 0.0
var _slip_t := 0.0
var _slip_prev := {}
var _slip_signed := 0.0


func _slip_sample() -> void:
	var h = world.hero
	if not h.walking or not h.skinned or h._blend > 0.0:
		_slip_prev = {}
		return
	# the lowest sole point (heel or ball) of either boot is the one on the ground
	var best := ""
	var low := 1e9
	var bp := Vector3.ZERO
	for s in ["l", "r"]:
		var f: Node3D = h.parts["foot_" + s]
		for q in h.SOLE:
			var p: Vector3 = f.global_transform * q
			if p.y < low:
				low = p.y
				best = s + str(q.z)
				bp = p
	if _slip_prev.get("foot", "") == best:
		var a: Vector3 = _slip_prev["p"]
		var fwd: Vector3 = -h.global_transform.basis.z
		_slip += Vector2(bp.x - a.x, bp.z - a.z).length()
		_slip_signed += (bp - a).dot(fwd)
		_slip_t += 1.0 / FPS
	_slip_prev = {"foot": best, "p": bp}


# The same town route each run: across the square, past the tavern and back, with townsfolk about.
func _route() -> void:
	Engine.max_fps = 0
	DisplayServer.window_set_vsync_mode(DisplayServer.VSYNC_DISABLED)
	var h = world.hero
	h.position = TAVERN
	await _wait(3.0)
	var pts := [Vector3(-4, 0, 2), Vector3(-4, 0, -4), Vector3(5, 0, -4), Vector3(6, 0, 4), TAVERN]
	var t0 := Time.get_ticks_usec()
	var last := t0
	var done := [false]
	var go := func():
		for p in pts:
			await world._walk_path([Vector2(p.x, p.z)])
		done[0] = true
	go.call()
	while not done[0]:
		await process_frame
		var now := Time.get_ticks_usec()
		times.append((now - last) / 1000.0)
		last = now
	var s := times.duplicate()
	s.sort()
	var mean := 0.0
	for x in times:
		mean += x
	mean /= max(1, times.size())
	print("ROUTE frames=%d mean_ms=%.2f p95_ms=%.2f max_ms=%.2f draw_calls=%d primitives=%d skinned=%s adapter=%s" % [times.size(), mean,
		s[int(s.size() * 0.95)], s[s.size() - 1], Performance.get_monitor(Performance.RENDER_TOTAL_DRAW_CALLS_IN_FRAME),
		Performance.get_monitor(Performance.RENDER_TOTAL_PRIMITIVES_IN_FRAME), str(h.skinned), RenderingServer.get_video_adapter_name()])
	quit()
