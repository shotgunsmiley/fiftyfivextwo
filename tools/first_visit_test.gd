extends SceneTree
# Dev tool (1.7, A41/A42): a new player's first visit in the real game against a local TEST server.
# Picks DUEL, checks the trail and beacon, "closes the app" and relaunches (the route must come back),
# then walks there and checks the route clears on arrival. Saves screenshots.
#   FIFTYFIVEXTWO_TEST_SERVER=1 PORT=18555 python3 server.py &   (then POST /test/seed)
#   cd app && xvfb-run -a -s "-screen 0 720x1280x24" godot --path . --rendering-driver opengl3 \
#       --script res://../tools/first_visit_test.gd -- http://localhost:18555 OUTDIR
const ApiScript = preload("res://scripts/api.gd")
var main
var out := "/tmp"
var url := "http://localhost:18555"
var fails := 0
var done := false


func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	url = args[0] if args.size() > 0 else url
	out = args[1] if args.size() > 1 else out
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


func shot(n: String) -> void:
	await process_frame
	await process_frame
	root.get_texture().get_image().save_png("%s/%s.png" % [out, n])


func _write(path: String, d: Dictionary) -> void:
	var f := FileAccess.open(path, FileAccess.WRITE)
	f.store_string(JSON.stringify(d))
	f.close()


func find_named(n: Node, nm: String) -> Node:
	if n.name == nm:
		return n
	for c in n.get_children():
		var x := find_named(c, nm)
		if x != null:
			return x
	return null


func launch() -> void:
	main = load("res://main.tscn").instantiate()
	root.add_child(main)
	for i in 40:
		await wait(0.5)
		if main.content != null and main.guide != null:
			break
	await wait(3.0)


func _run() -> void:
	var api = ApiScript.new()
	api.base_url = url
	root.add_child(api)
	await process_frame
	var r: Dictionary = await api.post("/auth/login", {"username": "tester2", "password": "test1234"})
	check(r.get("ok", false), "login tester2")
	api.token = str(r.get("token", ""))
	await api.post("/me/flags", {"tutorial": false})
	await api.post("/me/onboard", {"reset": true})
	_write("user://fiftyfivextwo_session.json", {"token": api.token})
	_write("user://fiftyfivextwo_settings.json", {"server": url, "popup_asked": true, "popup_style": "classic", "art": "paper", "intro_seen": true})
	await launch()
	if main.overlay != null and find_named(main.overlay, "Choice_duel") == null:
		print("another pop-up came first: closing it")
		main._close_overlay()
		await wait(0.5)
	var duel: Button = find_named(main.ui_root, "Choice_duel")
	check(duel != null and main.overlay != null, "A41: a new player is asked what to do first")
	check(find_named(main.ui_root, "Choice_mine") != null and find_named(main.ui_root, "Choice_explore") != null, "A41: MINE and EXPLORE are offered too")
	await shot("fv01_choice")
	duel.pressed.emit()
	await wait(2.0)
	main._close_overlay()          # the city story can pop up for a new player
	await wait(0.5)
	check(main.guide.dest == "arena", "A42: picking DUEL sets a route to Sand Duel")
	check(main.tutorial == null, "Garrick's tour does not start on top of the route")
	check(main.guide.trail.visible and main.guide.trail.multimesh.visible_instance_count > 3, "A42: a trail of dots is on the ground (%d)" % main.guide.trail.multimesh.visible_instance_count)
	check(main.guide.chip.visible, "the GO TO chip shows")
	await shot("fv02_route")
	# interruption: another window over the town hides the chip, closing it brings it back
	main.open_panel("profile")
	await wait(1.0)
	check(not main.guide.chip.visible, "a tall window hides the chip")
	main.close_panel()
	await wait(0.5)
	check(main.guide.chip.visible, "closing the window brings it back")
	# "close the app": drop the whole game and start again
	main.queue_free()
	await wait(1.0)
	var mr: Dictionary = await api.get_json("/me")
	check(str(mr.get("profile", {}).get("onboard", {}).get("guide", "")) == "arena", "the server kept the route")
	await launch()
	main._close_overlay()
	await wait(0.5)
	check(main.guide.dest == "arena" and main.guide.trail.visible, "A42: after relaunch the route is restored")
	check(main.overlay == null, "the first question is not asked again")
	await shot("fv03_restored")
	# walk there with the chip's button
	var walk: Button = null
	for b in main.guide.chip.find_children("*", "Button", true, false):
		if (b as Button).text == "WALK THERE":
			walk = b
	walk.pressed.emit()
	for i in 60:
		await wait(0.5)
		if main.current == "arena":
			break
	await wait(1.0)
	check(main.current == "arena", "WALK THERE takes you to Sand Duel")
	check(main.guide.dest == "" and not main.guide.trail.visible, "A42: arriving clears the route")
	await shot("fv04_arrived")
	mr = await api.get_json("/me")
	check(str(mr.get("profile", {}).get("onboard", {}).get("guide", "x")) == "", "the server cleared the route")
	print("DONE fails=%d" % fails)
	done = true
	quit()
