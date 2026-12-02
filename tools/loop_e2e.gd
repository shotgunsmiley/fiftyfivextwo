extends SceneTree
# A31-A39 in the real game: the loop bar in town (5-MIN RUN with its time hint, PIN A GOAL),
# a run started from town lands in the mine, strikes count on the server, leaving the mine shows
# the visit recap, and town offers RESUME for the last place.
const ApiScript = preload("res://scripts/api.gd")
var main
var out := "/tmp/loop"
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
	await main.loop_bar.refresh()
	await wait(0.5)
	var lb = main.loop_bar
	check(lb.visible and lb.run_btn != null and lb.run_btn.text.begins_with("5-MIN RUN"), "town shows 5-MIN RUN (%s)" % (lb.run_btn.text if lb.run_btn else ""))
	check("estimate" in lb.run_btn.text, "the length is flagged as an estimate")
	root.get_texture().get_image().save_png(out + "/town_bar.png")
	var pin := _find(lb.box, "PIN A GOAL")
	check(pin != null, "PIN A GOAL offered")
	pin.pressed.emit()
	await wait(0.5)
	var first := _find(lb.box, "Clear 4 Veins*")
	check(first != null, "today's goals listed")
	first.pressed.emit()
	await wait(1.5)
	check(_find(lb.box, "GOAL: Clear 4 Veins*") != null, "the pinned goal shows its progress")
	lb.run_btn.pressed.emit()
	await wait(4.0)
	check(main.current == "mine" and not lb.run.is_empty(), "the run starts and lands in the mine")
	for i in 4:
		var st: Dictionary = await api.post("/mine/start", {"tier": 1})
		var tap := _ideal(st["challenge"])
		await wait(tap / 1000.0 + 0.05)
		var r: Dictionary = await api.post("/mine/strike", {"id": st["id"], "tap_ms": int(tap)})
		lb.on_strike(r)
		await wait(0.4)
	check(lb.run_btn.text.begins_with("RUN "), "the bar counts the run down in the mine (%s)" % lb.run_btn.text)
	root.get_texture().get_image().save_png(out + "/mine_bar.png")
	main.go("town")
	await wait(3.0)
	check(main.alerts.banner.visible and main.alerts.banner_text.text.begins_with("MINING VISIT"), "leaving the mine shows the visit recap (%s)" % main.alerts.banner_text.text)
	check(" strikes (" in main.alerts.banner_text.text and "+0 xp" not in main.alerts.banner_text.text, "strikes and xp from the server")
	root.get_texture().get_image().save_png(out + "/recap.png")
	main.alerts.hide_banner()
	await api.post("/loop/where", {"place": "fishing"})
	await main.loop_bar.refresh()
	await wait(0.5)
	check(_find(lb.box, "RESUME: THE LAKE") != null, "town offers RESUME: THE LAKE")
	root.get_texture().get_image().save_png(out + "/resume.png")
	print("DONE fails=%d" % fails)
	done = true


func _find(n: Node, t: String) -> Button:
	if n is Button and ((n as Button).text == t or (t.ends_with("*") and (n as Button).text.begins_with(t.trim_suffix("*")))):
		return n
	for c in n.get_children():
		var b := _find(c, t)
		if b != null:
			return b
	return null


func _ideal(ch: Dictionary) -> float:
	var best := -1.0
	for target in [float(ch["zone_center"]), 2.0 - float(ch["zone_center"])]:
		var t := fposmod(target - float(ch["offset"]), 2.0) / float(ch["speed"]) * 1000.0
		while t < 400.0:
			t += 2.0 / float(ch["speed"]) * 1000.0
		best = t if best < 0.0 else minf(best, t)
	return best
