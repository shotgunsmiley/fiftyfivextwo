extends SceneTree
# Dev tool (1.6 characters): frame cost of N animated characters seen from the game camera.
#   cd app && xvfb-run -a -s "-screen 0 1280x720x24" godot --path . --rendering-driver opengl3 \
#     --script res://../tools/char_bench.gd -- N [kit|classic]
# Prints one line: draw calls, primitives, mean/p95 frame time, CPU time of the characters' animation per frame.
const HeroScript = preload("res://scripts/hero.gd")
const KIT = preload("res://scripts/char_kit.gd")

var n := 10
var kind := "kit"
var heroes := []
var frame := 0
var times := []
var proc := []
var last := 0
var calls := 0.0
var prims := 0.0
const WARM := 60
const SAMPLES := 240


func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	if args.size() > 0:
		n = int(args[0])
	if args.size() > 1:
		kind = args[1]
	HeroScript.force_classic = kind == "classic"
	DisplayServer.window_set_vsync_mode(DisplayServer.VSYNC_DISABLED)
	Engine.max_fps = 0
	root.size = Vector2i(1280, 720)
	var env := Environment.new()
	env.background_mode = Environment.BG_COLOR
	env.background_color = Color("#8fb4d0")
	env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.ambient_light_color = Color("#d8d2bc")
	var we := WorldEnvironment.new()
	we.environment = env
	root.add_child(we)
	var sun := DirectionalLight3D.new()
	sun.rotation_degrees = Vector3(-50, -30, 0)
	root.add_child(sun)
	var g := MeshInstance3D.new()
	var pm := PlaneMesh.new()
	pm.size = Vector2(60, 60)
	g.mesh = pm
	root.add_child(g)
	var cam := Camera3D.new()
	root.add_child(cam)
	cam.current = true
	cam.fov = 50.0
	# the game's follow camera: about 9 m back and 7 m up, looking down at the player
	cam.look_at_from_position(Vector3(0, 7.0, -9.0), Vector3(0, 0.8, 2.0), Vector3.UP)
	var rng := RandomNumberGenerator.new()
	rng.seed = 55
	var cols := int(ceil(sqrt(float(n))))
	for i in range(n):
		var h = HeroScript.new()
		root.add_child(h)
		var look := {"body": rng.randi_range(0, 1), "skin": rng.randi_range(0, 4), "hair_style": rng.randi_range(0, 7), "hair_color": rng.randi_range(0, 5),
			"shirt": rng.randi_range(0, 9), "pants": rng.randi_range(0, 3), "accent": rng.randi_range(0, 3), "face": rng.randi_range(0, 5),
			"top": rng.randi_range(0, 3), "legs": rng.randi_range(0, 1)}
		h.build(look, "iron")
		@warning_ignore("integer_division")
		var r := i / cols
		h.position = Vector3((i % cols - (cols - 1) * 0.5) * 1.3, 0, r * 1.6)
		h.rotation.y = rng.randf() * TAU
		h.set_walking(i % 3 != 0, 2.0 if i % 2 == 0 else 5.0)
		h.set_process(false)
		heroes.append(h)


func _process(delta: float) -> bool:
	frame += 1
	# the characters' own per-frame work (animation + skeleton sync), timed on the CPU
	var t0 := Time.get_ticks_usec()
	for h in heroes:
		h._process(delta)
	var cpu := (Time.get_ticks_usec() - t0) / 1000.0
	var now := Time.get_ticks_usec()
	if frame > WARM and last > 0:
		times.append((now - last) / 1000.0)
		proc.append(cpu)
		calls = max(calls, Performance.get_monitor(Performance.RENDER_TOTAL_DRAW_CALLS_IN_FRAME))
		prims = max(prims, Performance.get_monitor(Performance.RENDER_TOTAL_PRIMITIVES_IN_FRAME))
	last = now
	if times.size() >= SAMPLES:
		var s := times.duplicate()
		s.sort()
		var mean := 0.0
		for t in times:
			mean += t
		mean /= times.size()
		var pm := 0.0
		for t in proc:
			pm += t
		pm /= proc.size()
		print("BENCH kind=%s n=%d draw_calls=%d primitives=%d frame_ms_mean=%.2f frame_ms_p95=%.2f anim_cpu_ms=%.3f adapter=%s" % [kind, n, calls, prims, mean,
			s[int(s.size() * 0.95)], pm, RenderingServer.get_video_adapter_name()])
		quit()
		return true
	return false
