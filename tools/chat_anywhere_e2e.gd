extends SceneTree
# The tavern chat opens where you stand: from the mine it opens over the mine (no walk to the tavern),
# and closing it puts the mine panel back. Needs a local test server (see fight_e2e.gd).
const ApiScript = preload("res://scripts/api.gd")
var main
var out := "/tmp/chat"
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
	var r: Dictionary = await api.post("/auth/login", {"username": "tester2", "password": "test1234"})
	api.token = str(r.get("token", ""))
	await api.post("/me/onboard", {"choice": "explore"})
	await api.post("/me/onboard", {"cancel": true})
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
	check(main.world.area == "mine" and main.current == "mine", "in the mine")
	main.go("tavern")
	await wait(1.5)
	check(main.current == "tavern", "chat opens at once (%s)" % main.current)
	check(main.world.area == "mine", "still in the mine, no walk to the tavern (%s)" % main.world.area)
	root.get_texture().get_image().save_png(out + "/chat_in_mine.png")
	main.close_panel()
	await wait(1.0)
	check(main.current == "mine", "closing the chat puts the mine panel back (%s)" % main.current)
	main.go("town")
	await wait(3.0)
	main.go("tavern")
	await wait(1.5)
	check(main.current == "tavern" and main.world.area == "town", "chat opens in town too")
	main.close_panel()
	await wait(0.5)
	check(main.current == "", "closing in town leaves the town view")
	print("DONE fails=%d" % fails)
	done = true
