extends SceneTree
# A22/A23 in the real game: tester1 is in the mine, tester2 challenges over the API and the
# banner drops in; tester1 queues and the IN QUEUE chip follows them out of the arena.
const ApiScript = preload("res://scripts/api.gd")
var main
var out := "/tmp/alerts"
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
	await wait(2.0)
	var r: Dictionary = await api2.post("/pvp/challenge", {"username": "tester1", "game": "quickdraw", "stake": 10})
	check(r.get("ok", false), "tester2 challenges tester1 (%s)" % str(r.get("error", "")))
	await wait(8.0)
	var al = main.alerts
	check(al != null and al.banner.visible and al.banner_text.text.contains("tester2 challenges you"), "the challenge banner drops in over the mine (%s)" % (al.banner_text.text if al else ""))
	root.get_texture().get_image().save_png(out + "/invite.png")
	await api2.post("/pvp/cancel_invite", {})
	var inv: Array = (await api.get_json("/arena/alerts")).get("invites", [])
	for i in inv:
		await api.post("/pvp/respond", {"invite_id": i["id"], "accept": false})
	await wait(7.0)
	check(not al.banner.visible, "the banner goes when the challenge is answered elsewhere")
	var q: Dictionary = await api.post("/pvp/queue", {"game": "quickdraw", "stake": 10})
	check(str(q.get("status", "")) == "waiting", "tester1 queues (%s)" % str(q.get("status", q.get("error", ""))))
	await wait(7.0)
	check(al.chip.visible and al.chip.text.begins_with("IN QUEUE"), "the queue chip shows in the mine (%s)" % al.chip.text)
	root.get_texture().get_image().save_png(out + "/chip.png")
	await api.post("/pvp/cancel", {})
	print("DONE fails=%d" % fails)
	done = true
