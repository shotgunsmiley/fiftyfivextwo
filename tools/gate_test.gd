extends SceneTree
# Dev tool (1.5.1): walking out of Sand Duel. From inside the duel ground, taps on the gate (and on
# the road just past it) must walk you OUT, never back to the pits; from town, a tap on the gate
# still takes you into Sand Duel.
#   cd app && xvfb-run godot --path . --rendering-driver opengl3 --script res://../tools/gate_test.gd -- OUT_DIR
var out := "/tmp/gate_test"
var main
var world
var done := false
var fails := 0
var placed := ""


func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	if args.size() > 0:
		out = args[0]
	DirAccess.make_dir_recursive_absolute(out)
	root.size = Vector2i(720, 1280)
	main = load("res://main.tscn").instantiate()
	root.add_child(main)
	_run()


func _process(_d: float) -> bool:
	return done


func _wait(s: float) -> void:
	await create_timer(s).timeout


func _clean() -> void:
	main._close_overlay()
	main.close_panel()
	if main.tutorial != null and is_instance_valid(main.tutorial):
		main.tutorial.queue_free()
		main.tutorial = null


func _tap(p: Vector2) -> void:
	var e := InputEventMouseButton.new()
	e.button_index = MOUSE_BUTTON_LEFT
	e.position = p
	e.global_position = p
	e.pressed = true
	Input.parse_input_event(e)
	await process_frame
	var u := e.duplicate()
	u.pressed = false
	Input.parse_input_event(u)
	await process_frame
	await process_frame


func check(cond: bool, what: String) -> void:
	print(("PASS " if cond else "FAIL ") + what)
	if not cond:
		fails += 1


func _gate() -> Dictionary:
	for p in world.pickables:
		if p.get("gate", false):
			return p
	return {}


# Stand at x (on the road through the gate) looking along the road, the camera behind you.
func _stand(x: float, face_east: bool) -> void:
	_clean()
	world._hero_walk = {}
	world.hero.position = Vector3(x, 0, 0)
	world.cam_yaw = -PI / 2 if face_east else PI / 2
	world._yaw_goal = null
	await _wait(1.2)
	placed = ""


func _run() -> void:
	await _wait(9.0)
	main.settings["popup_asked"] = true
	main.settings["popup_style"] = "classic"
	main.ps.apply()
	_clean()
	world = main.world
	world.place_tapped.connect(func(pl): placed = str(pl))
	var g := _gate()
	check(not g.is_empty(), "the Sand Duel gate is a tap target")
	var gx := float(g["pos"].x)
	var cases := [
		["inside, tap the gate", -36.0, Vector3(gx, g["pos"].y, 0)],
		["inside near the gate, tap the gate", -30.0, Vector3(gx, g["pos"].y, 0)],
		["inside, tap the road just past the gate", -32.0, Vector3(gx + 1.5, 0, 0.4)],
		["inside, tap the road further out", -31.0, Vector3(gx + 6.0, 0, -0.5)],
	]
	for c in cases:
		await _stand(c[1], true)
		var sp: Vector2 = world.camera.unproject_position(c[2])
		await _tap(sp)
		await _wait(0.3)
		check(placed == "", "%s: no place opened (got '%s')" % [c[0], placed])
		await _wait(9.0)
		var hx: float = world.hero.position.x
		check(hx > gx, "%s: walked out (hero x %.1f, gate x %.1f)" % [c[0], hx, gx])
		root.get_texture().get_image().save_png("%s/%s.png" % [out, str(c[0]).replace(" ", "_").replace(",", "")])
	# from town the gate still leads in
	await _stand(-19.0, false)
	await _tap(world.camera.unproject_position(g["pos"]))
	await _wait(0.3)
	check(placed == "arena", "from town, tapping the gate opens Sand Duel (got '%s')" % placed)
	# inside, a plain ground tap deeper in still just walks
	await _stand(-30.0, false)
	await _tap(world.camera.unproject_position(Vector3(-36, 0, 0)))
	await _wait(6.0)
	check(placed == "" and world.hero.position.x < -33.0, "inside, a ground tap deeper in walks there")
	print("GATE done, %d failed" % fails)
	done = true
