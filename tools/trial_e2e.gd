extends SceneTree
# D03 in the real game: a tester held at the level-10 trial sees PROVE IT in the mine, takes the
# trial with well-timed strikes and passes. Needs a local test server (see fight_e2e.gd).
const ApiScript = preload("res://scripts/api.gd")
var main
var out := "/tmp/trial"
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


func _run() -> void:
	var api = ApiScript.new()
	api.base_url = url
	root.add_child(api)
	await process_frame
	var r: Dictionary = await api.post("/auth/login", {"username": "tester3", "password": "test1234"})
	api.token = str(r.get("token", ""))
	await api.post("/me/onboard", {"choice": "explore"})
	await api.post("/me/onboard", {"cancel": true})
	var g: Dictionary = await api.post("/test/xp", {"xp": 3000})
	check(g.get("ok", false), "test server gave XP")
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
	check(main.profile.get("trial", {}).get("gated", false) and int(main.profile.get("level", 0)) == 10, "held at level 10 with XP banked")
	main.go("mine")
	await wait(3.0)
	main._close_overlay()
	var mp = main.screens.get("mine")
	await wait(0.3)
	check(mp.trial_btn.visible, "PROVE IT shows in the mine")
	mp.trial_btn.pressed.emit()
	await wait(0.5)
	var tu = mp.trial_ui
	tu.btn.button_down.emit()          # BEGIN
	await wait(1.0)
	var t := 0.0
	while t < 30.0 and tu.head.text.begins_with("PROVE IT"):
		if not tu.busy and tu.cid != "" and not tu.bar.ch.is_empty():
			var e: int = tu.bar.elapsed()
			if e > 300 and absf(tu.bar.pos_at(float(e)) - float(tu.bar.ch.get("zone_center", 0.5))) < 0.012:
				tu.btn.button_down.emit()
		await wait(0.01)
		t += 0.01
	root.get_texture().get_image().save_png(out + "/trial_done.png")
	check(tu.head.text == "PROVEN!", "trial passed (%s)" % tu.head.text)
	check(int(main.profile.get("level", 0)) > 10, "level past 10 (%s)" % str(main.profile.get("level")))
	print("DONE fails=%d" % fails)
	done = true
