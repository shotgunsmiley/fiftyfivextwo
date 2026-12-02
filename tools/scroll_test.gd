extends SceneTree
# Dev tool (1.7): opens every window in the real game, signed in to a local TEST server, and drags a
# finger up from the middle of the window (usually on a card or a button). Each scrollable window must
# move, the press must not fire a button, and the window must stay open.
#   FIFTYFIVEXTWO_TEST_SERVER=1 PORT=18555 python3 server.py &   (then POST /test/seed)
#   cd app && xvfb-run -a -s "-screen 0 720x1280x24" godot --path . --rendering-driver opengl3 \
#       --script res://../tools/scroll_test.gd -- http://localhost:18555 OUTDIR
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


func _write(path: String, d: Dictionary) -> void:
	var f := FileAccess.open(path, FileAccess.WRITE)
	f.store_string(JSON.stringify(d))
	f.close()


func touch(p: Vector2, pressed: bool) -> void:
	var e := InputEventScreenTouch.new()
	e.index = 0
	e.position = p
	e.pressed = pressed
	Input.parse_input_event(e)


func drag(from: Vector2, dy: float, steps: int = 12) -> void:
	touch(from, true)
	await process_frame
	var p := from
	for i in steps:
		var e := InputEventScreenDrag.new()
		e.index = 0
		e.relative = Vector2(0, dy / steps)
		p += e.relative
		e.position = p
		Input.parse_input_event(e)
		await process_frame
	await wait(0.2)              # lift slowly: no fling, so the distance is exact
	touch(p, false)
	await process_frame
	await process_frame


func _scrolls(n: Node) -> String:
	var t := ""
	if n is ScrollContainer and (n as ScrollContainer).is_visible_in_tree():
		var b := (n as ScrollContainer).get_v_scroll_bar()
		t += "[%s room %d] " % [(n as ScrollContainer).get_global_rect(), int(b.max_value - b.page)]
	for c in n.get_children():
		t += _scrolls(c)
	return t


# the height the window's content wants, not counting what scroll windows hide
func _need(n: Control) -> float:
	var m := 0.0
	for c in n.get_children():
		if c is Control and (c as Control).visible:
			m = maxf(m, (c as Control).get_combined_minimum_size().y)
	return m


func _run() -> void:
	var api = ApiScript.new()
	api.base_url = url
	root.add_child(api)
	await process_frame
	var r: Dictionary = await api.post("/auth/login", {"username": "tester1", "password": "test1234"})
	check(r.get("ok", false), "login tester1")
	_write("user://fiftyfivextwo_session.json", {"token": str(r.get("token", ""))})
	# 1.7 first visit: answer the first question so its card does not sit over every window
	api.token = str(r.get("token", ""))
	await api.post("/me/onboard", {"choice": "explore"})
	await api.post("/me/onboard", {"cancel": true})
	_write("user://fiftyfivextwo_settings.json", {"server": url, "popup_asked": true, "popup_style": "classic",
		"tutorial_done": true, "art": "paper"})
	main = load("res://main.tscn").instantiate()
	root.add_child(main)
	for i in 40:
		await wait(0.5)
		if main.content != null and main.current == "":
			break
	await wait(2.0)
	if main.tutorial != null and is_instance_valid(main.tutorial):
		main.tutorial.queue_free()
		main.tutorial = null
	main._close_overlay()
	var ts = null
	for c in main.get_children():
		if c.get_script() == preload("res://scripts/touch_scroll.gd"):
			ts = c
	check(ts != null, "touch scroller is installed")
	var tested := 0
	for pname in main.SCREENS.keys():
		if pname in ["npc", "mod"]:
			continue
		main._close_overlay()
		main.close_panel()
		main.open_panel(pname)
		await wait(2.5)
		main._close_overlay()      # the city story and other one-off windows
		await process_frame
		var screen = main.screens.get(pname)
		if screen == null:
			continue
		var rect: Rect2 = screen.get_global_rect()
		var mid := Vector2(360, clampf(rect.position.y + rect.size.y * 0.6, 200, 1180))
		var sc: ScrollContainer = ts.find_scroll(mid)
		if sc == null:
			print("SKIP %s: nothing to scroll at %s; windows here: %s" % [pname, mid, _scrolls(screen)])
			print("  %s needs %d px, has %d" % [pname, int(_need(screen)), int(screen.size.y)])
			check(_need(screen) <= screen.size.y + 4, "%s: everything fits or scrolls" % pname)
			root.get_texture().get_image().save_png("%s/fit_%s.png" % [out, pname])
			continue
		tested += 1
		sc.scroll_vertical = 0
		await process_frame
		var bar := sc.get_v_scroll_bar()
		var room := bar.max_value - bar.page
		var n0: int = ts.dragged
		await drag(mid, -minf(240.0, room + 40.0))
		var moved := sc.scroll_vertical
		check(moved >= minf(200.0, room) - 2, "%s scrolls with a finger drag (moved %d of %d)" % [pname, moved, int(room)])
		check(ts.dragged == n0 + 1, "%s: drag was taken as a scroll" % pname)
		check(main.current == pname and main.overlay == null, "%s: no button fired, window still open" % pname)
		root.get_texture().get_image().save_png("%s/scroll_%s.png" % [out, pname])
		# drag back down
		await drag(mid, minf(240.0, room + 40.0))
		check(sc.scroll_vertical <= moved - 150 or sc.scroll_vertical == 0, "%s scrolls back up" % pname)
	check(tested >= 8, "at least 8 windows were tall enough to test (%d)" % tested)
	# a drag that starts on a button must not press it; a plain tap still must
	main._close_overlay()
	main.close_panel()
	main.open_panel("life")
	await wait(2.0)
	main._close_overlay()
	var lsc: ScrollContainer = ts.find_scroll(Vector2(360, 700))
	if lsc != null:
		lsc.scroll_vertical = 0
		var b := Button.new()
		b.text = "TEST BUTTON"
		b.custom_minimum_size = Vector2(600, 120)
		var hits := [0]
		b.pressed.connect(func(): hits[0] += 1)
		lsc.get_child(0).add_child(b)
		lsc.get_child(0).move_child(b, 0)
		await wait(0.3)
		var c := b.get_global_rect().get_center()
		await drag(c, -150)
		check(hits[0] == 0, "a drag that starts on a button does not press it")
		check(lsc.scroll_vertical > 100, "and it scrolls the window (%d)" % lsc.scroll_vertical)
		lsc.scroll_vertical = 0
		await wait(0.3)
		c = b.get_global_rect().get_center()
		touch(c, true)
		await process_frame
		touch(c, false)
		await wait(0.2)
		check(hits[0] == 1, "a plain tap still presses the button")
		touch(c, true)
		await process_frame
		var e := InputEventScreenDrag.new()
		e.index = 0
		e.relative = Vector2(0, -8)
		e.position = c + e.relative
		Input.parse_input_event(e)
		await process_frame
		touch(c + e.relative, false)
		await wait(0.2)
		check(hits[0] == 2, "a tap with a small wobble still presses the button")
	print("DONE fails=%d tested=%d" % [fails, tested])
	done = true
	quit()
