extends SceneTree
# D07 in the real game: tester1 opens the Fault Vein from the mine and follows the cues to the
# north fault, a second miner (tester2, over the API) finds the south face, the pocket opens and
# tester1 opens it once. Needs a local test server (see fight_e2e.gd).
const ApiScript = preload("res://scripts/api.gd")
var main
var out := "/tmp/fault"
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


func login(api, who: String) -> void:
	var r: Dictionary = await api.post("/auth/login", {"username": who, "password": "test1234"})
	api.token = str(r.get("token", ""))
	await api.post("/me/onboard", {"choice": "explore"})
	await api.post("/me/onboard", {"cancel": true})


func _run() -> void:
	var api = ApiScript.new()
	api.base_url = url
	root.add_child(api)
	var api2 = ApiScript.new()
	api2.base_url = url
	root.add_child(api2)
	await process_frame
	await login(api, "tester1")
	await login(api2, "tester2")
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
	main.go("mine")
	await wait(3.0)
	main._close_overlay()
	var mp = main.screens.get("mine")
	mp.fault_btn.pressed.emit()
	await wait(1.5)
	var fu = mp.fault_ui
	check(fu != null and fu.cells.size() == 25, "the Fault Vein opens with a 5x5 face")
	var x := 2
	var y := 2
	var found := false
	for i in 8:
		fu.cells[y * 5 + x].button_down.emit()
		await wait(1.0)
		var cs: Array = fu.state.get("cues", [])
		var c: Dictionary = cs[-1] if not cs.is_empty() else {}
		if int(c.get("dist", 9)) == 0:
			found = true
			break
		var d := str(c.get("dir", ""))
		x += -1 if d.contains("left") else 1 if d.contains("right") else 0
		y += -1 if d.contains("up") else 1 if d.contains("down") else 0
	check(found and fu.cue_label.text.begins_with("THE FAULT"), "followed the cues to the north fault (%s)" % fu.cue_label.text)
	root.get_texture().get_image().save_png(out + "/found.png")
	# a second miner works the south face
	var sx := 2
	var sy := 2
	for i in 8:
		var r: Dictionary = await api2.post("/fault/strike", {"face": "south", "x": sx, "y": sy})
		var c: Dictionary = r.get("cue", {})
		if int(c.get("dist", 9)) == 0:
			break
		var d := str(c.get("dir", ""))
		sx += -1 if d.contains("left") else 1 if d.contains("right") else 0
		sy += -1 if d.contains("up") else 1 if d.contains("down") else 0
		await wait(0.5)
	await wait(4.0)
	check(fu.pocket_btn.visible, "the pocket opens for tester1")
	root.get_texture().get_image().save_png(out + "/pocket.png")
	var before := int(main.profile.get("gems", {}).get("sapphire", 0))
	fu.pocket_btn.pressed.emit()
	var r2: Dictionary = await api2.post("/fault/pocket", {})
	await wait(2.0)
	var r3: Dictionary = await api2.post("/fault/pocket", {})
	check(r2.get("ok", false) and r3.get("already", false), "two final strikes, one opening (second: %s)" % str(r2.get("opened", r2.get("already"))))
	check(int(main.profile.get("gems", {}).get("sapphire", 0)) == before + 1, "one sapphire, once")
	fu.extract_btn.pressed.emit()
	await wait(1.0)
	main._close_overlay()
	print("DONE fails=%d" % fails)
	done = true
