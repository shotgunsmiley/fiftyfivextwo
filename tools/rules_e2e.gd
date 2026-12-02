extends SceneTree
# D06 / D08 in the real game: a free challenge carries a table rule; the invite card shows it, greys
# out the tile that conflicts, adds the accepter's tile with a worked example, and the accepted duel
# has both rules locked. The town loop bar opens GUIDES with the NPC recommendation.
const ApiScript = preload("res://scripts/api.gd")
var main
var out := "/tmp/rules"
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
	for a in [api, api2]:
		await a.post("/stakes/ack", {"version": 1})
	var bad: Dictionary = await api2.post("/pvp/challenge", {"username": "tester1", "game": "quickdraw", "stake": 10, "tile": "close"})
	check(str(bad.get("error", "")) == "rules_free_play", "staked challenges cannot carry rule tiles (%s)" % str(bad.get("error", "")))
	var ch: Dictionary = await api2.post("/pvp/challenge", {"username": "tester1", "game": "quickdraw", "stake": 0, "tile": "close"})
	check(ch.get("ok", false), "free challenge with CLOSE CALLS sent")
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
	# D06: the guides sheet from town
	await main.loop_bar.refresh()
	await wait(0.5)
	var gb := _find(main.loop_bar.box, "GUIDES")
	check(gb != null, "GUIDES on the loop bar")
	if gb != null:
		gb.pressed.emit()
		await wait(2.0)
		var gt := _text(main.sheets.body)
		check("Hollis says" in gt and "Foreman Gutch says" in gt and "Your good name" in gt, "NPCs recommend guides and helpers")
		root.get_texture().get_image().save_png(out + "/guides.png")
		main.sheets.close()
	# D08: the invite card in the arena
	main.open_panel("arena")
	await wait(2.0)
	var arena = main.screens["arena"]
	await arena._set_tab("duels")
	await arena._refresh()
	await wait(1.0)
	var t := _text(arena.body)
	check("Their table rule: CLOSE CALLS" in t, "the invite shows their tile")
	var nd := _find(arena.body, "NO DRAWS")
	check(nd != null and nd.disabled, "the conflicting tile is greyed out")
	var ud := _find(arena.body, "UNDERDOG")
	check(ud != null and not ud.disabled, "a compatible tile can be added")
	if ud != null:
		ud.pressed.emit()
		await wait(1.5)
	t = _text(arena.body)
	check("EXAMPLE" in t and "Ana 50" in t, "worked example for the pair (%s)" % t.substr(t.find("EXAMPLE"), 120))
	root.get_texture().get_image().save_png(out + "/invite_rules.png")
	var sv := _find(arena.body, "SAVE THESE RULES")
	if sv != null:
		sv.pressed.emit()
		await wait(1.0)
	var rr: Dictionary = await api.get_json("/rules")
	check(rr.get("saved", []).size() == 1 and rr["saved"][0]["tiles"].size() == 2, "the pair is saved by name")
	var acc := _find(arena.body, "ACCEPT")
	if acc != null:
		acc.pressed.emit()
		await wait(2.5)
	var st: Dictionary = await api2.get_json("/pvp/status")
	var rules: Array = []
	for m in st.get("matches", []):
		if m.has("rules"):
			rules = m["rules"]
			break
	rules.sort()
	check(rules == ["close", "underdog"], "both rules are locked on the duel (%s)" % str(rules))
	root.get_texture().get_image().save_png(out + "/accepted.png")
	print("DONE fails=%d" % fails)
	done = true


func _text(n: Node) -> String:
	var t := ""
	if n is Label:
		t += (n as Label).text + "\n"
	for c in n.get_children():
		t += _text(c)
	return t


func _find(n: Node, t: String) -> Button:
	if n is Button and (n as Button).text == t:
		return n
	for c in n.get_children():
		var b := _find(c, t)
		if b != null:
			return b
	return null
