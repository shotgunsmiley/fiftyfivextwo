extends SceneTree
# B11 in the real game: a tester lights the lamp, clears floor 1, sees the fork, takes the Rift,
# clears it, takes the Seam, and climbs out. Needs a local test server (see fight_e2e.gd).
const ApiScript = preload("res://scripts/api.gd")
var main
var out := "/tmp/expedition"
var url := "http://localhost:18555"
var fails := 0
var done := false


func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	url = args[0] if args.size() > 0 else url
	out = args[1] if args.size() > 1 else out
	DirAccess.make_dir_recursive_absolute(out)
	root.size = Vector2i(720, 1280)
	_run()


func _process(_d: float) -> bool:
	return done


func check(ok: bool, what: String) -> void:
	print(("PASS " if ok else "FAIL ") + what)
	if not ok:
		fails += 1


func wait(s: float) -> void:
	await create_timer(s).timeout


func _write(path: String, d: Dictionary) -> void:
	var f := FileAccess.open(path, FileAccess.WRITE)
	f.store_string(JSON.stringify(d))
	f.close()


func clear_floor(ex) -> bool:
	var t := 0.0
	while t < 40.0 and not bool(ex.trip.get("cleared", false)):
		if not ex.busy and not ex.bar.ch.is_empty():
			var e: int = ex.bar.elapsed()
			if e > 300 and absf(ex.bar.pos_at(float(e)) - float(ex.bar.ch.get("zone_center", 0.5))) < 0.012:
				ex.strike_btn.button_down.emit()
				await wait(0.6)
		await wait(0.01)
		t += 0.01
	await wait(0.6)
	return bool(ex.trip.get("cleared", false))


func _run() -> void:
	var api = ApiScript.new()
	api.base_url = url
	root.add_child(api)
	await process_frame
	var r: Dictionary = await api.post("/auth/login", {"username": "tester4", "password": "test1234"})
	api.token = str(r.get("token", ""))
	await api.post("/me/onboard", {"choice": "explore"})
	await api.post("/me/onboard", {"cancel": true})
	var g: Dictionary = await api.post("/test/xp", {"xp": 0, "ore": {"coal": 30}})
	check(g.get("ok", false), "test server gave coal")
	_write("user://fiftyfivextwo_session.json", {"token": api.token})
	_write("user://fiftyfivextwo_settings.json", {"server": url, "popup_asked": true, "popup_style": "classic",
		"tutorial_done": true, "art": "paper"})
	main = load("res://main.tscn").instantiate()
	root.add_child(main)
	for i in 40:
		await wait(0.5)
		if main.content != null and main.current == "":
			break
	await wait(2.0)
	main._close_overlay()
	main.go("expedition")
	await wait(2.5)
	main._close_overlay()
	var ex = main.screens.get("expedition")
	ex._start()
	await wait(2.0)
	check(not ex.trip.is_empty(), "lamp lit, floor 1")
	check(await clear_floor(ex), "floor 1 cleared")
	check(ex.deeper_btn.visible and ex.rift_btn.visible and not ex.strike_btn.visible, "the cave forks: SEAM and RIFT")
	root.get_texture().get_image().save_png(out + "/fork.png")
	ex.rift_btn.pressed.emit()
	await wait(2.0)
	check(ex.trip.get("route", "") == "rift" and str(ex.trip["challenge"]["ore"]) == "iron", "the Rift: an iron vein on floor 2")
	check(ex.title.text.contains("RIFT"), "title says RIFT (%s)" % ex.title.text)
	root.get_texture().get_image().save_png(out + "/rift.png")
	check(await clear_floor(ex), "rift floor cleared")
	ex.deeper_btn.pressed.emit()
	await wait(2.0)
	check(ex.trip.get("path", []) == ["rift", "seam"], "path rift then seam (%s)" % str(ex.trip.get("path")))
	ex._exit()
	await wait(2.0)
	check(ex.trip.is_empty(), "climbed out")
	print("DONE fails=%d" % fails)
	done = true
