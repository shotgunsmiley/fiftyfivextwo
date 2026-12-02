extends SceneTree
# A46-A50 in the real game: a friend shows as queued in the arena; rivals post a rivalry match
# that town shows in local time; WATCH DUELS from town follows a live duel to its replay; the
# private DIARY saves an entry and shares only the picked one after previewing its exact copy.
const ApiScript = preload("res://scripts/api.gd")
var main
var out := "/tmp/social"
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
	var api3 = ApiScript.new()
	api3.base_url = url
	root.add_child(api3)
	await login(api3, "tester3")
	for a in [api, api2, api3]:
		await a.post("/stakes/ack", {"version": 1})
	# tester1 and tester2 become friends and rivals (3 practice duels)
	await api.post("/friend/request", {"username": "tester2"})
	var pend: Array = (await api2.get_json("/friends")).get("pending", [])
	if not pend.is_empty():
		await api2.post("/friend/respond", {"id": pend[0]["id"], "accept": true})
	for i in 3:
		var ch: Dictionary = await api2.post("/pvp/challenge", {"username": "tester1", "game": "quickdraw", "stake": 0})
		await api.post("/pvp/respond", {"invite_id": ch.get("invite_id", ""), "accept": true, "terms_hash": ch.get("terms_hash", "")})
		await api.post("/test/finish_duel", {"result": "win"})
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
	# A46: tester2 queues; tester1's friends list says so
	await api2.post("/pvp/queue", {"game": "sniper", "stake": 0})
	var fr: Array = (await api.get_json("/friends")).get("friends", [])
	check(not fr.is_empty() and str(fr[0].get("arena", "")).begins_with("queued for sniper"), "friend shows as queued in the arena (%s)" % (str(fr[0].get("arena")) if not fr.is_empty() else "no friends"))
	await api2.post("/arena/presence", {"hidden": true})
	fr = (await api.get_json("/friends")).get("friends", [])
	check(not fr.is_empty() and fr[0].get("arena") == null, "hidden presence is respected")
	await api2.post("/arena/presence", {"hidden": false})
	await api2.post("/pvp/cancel", {})
	# A47: a rivalry match goes up on the town notices
	var t := int(Time.get_unix_time_from_system()) + 7200
	var rv: Dictionary = await api.post("/arena/rivalry", {"name": "tester2", "game": "quickdraw", "t": t})
	check(rv.get("ok", false), "rivals post a rivalry match (%s)" % str(rv.get("error", "")))
	await main.loop_bar.refresh()
	await wait(0.5)
	var lb = main.loop_bar
	var nb := _find(lb.box, "RIVALRY: tester1 vs tester2*")
	check(nb != null, "town shows the rivalry notice")
	root.get_texture().get_image().save_png(out + "/town_notices.png")
	if nb != null:
		nb.pressed.emit()
		await wait(1.0)
		var txt := _text(main.sheets.body)
		check("Quickdraw" in txt and "tester1 3 - 0 tester2" in txt and "your phone's own time" in txt, "the notice opens with local time and the record")
		root.get_texture().get_image().save_png(out + "/notice.png")
		main.sheets.close()
	# A48: tester2 vs tester3 live; tester1 watches from town, then sees the replay
	var c2: Dictionary = await api2.post("/pvp/challenge", {"username": "tester3", "game": "sniper", "stake": 0})
	await api3.post("/pvp/respond", {"invite_id": c2.get("invite_id", ""), "accept": true, "terms_hash": c2.get("terms_hash", "")})
	_find(lb.box, "WATCH DUELS").pressed.emit()
	await wait(1.5)
	check("tester2 vs tester3" in _text(main.sheets.body), "WATCH lists the live duel")
	root.get_texture().get_image().save_png(out + "/watch.png")
	_find(main.sheets.body, "WATCH").pressed.emit()
	await wait(1.0)
	check(main.sheets.watching != "", "watching")
	var bal := int(main.profile.get("balance", 0))
	await api2.post("/test/finish_duel", {"result": "win"})
	await wait(10.0)
	check(main.current == "arena", "the replay opens in the arena when the duel ends")
	root.get_texture().get_image().save_png(out + "/replay.png")
	main.go("town")
	await wait(3.0)
	main._close_overlay()
	# A49 / A50: the diary
	await main.loop_bar.refresh()
	_find(lb.box, "DIARY").pressed.emit()
	await wait(1.0)
	var inp: LineEdit = _first_input(main.sheets.body)
	inp.text = "Watched a great sniper duel"
	_find(main.sheets.body, "SAVE ENTRY").pressed.emit()
	await wait(1.5)
	inp = _first_input(main.sheets.body)
	inp.text = "Private: I keep missing perfects"
	_find(main.sheets.body, "SAVE ENTRY").pressed.emit()
	await wait(1.5)
	check("Watched a great sniper duel" in _text_buttons(main.sheets.body), "entries kept in the diary")
	var other: Dictionary = await api2.get_json("/diary")
	check(other.get("entries", []).is_empty(), "another account sees none of it")
	_find(main.sheets.body, "*Watched a great sniper duel").pressed.emit()
	_find(main.sheets.body, "SHARE SELECTED AS FEEDBACK").pressed.emit()
	await wait(1.5)
	var pv := _text(main.sheets.body)
	check("THIS EXACT COPY" in pv and "Watched a great sniper duel" in pv and not ("keep missing" in pv), "the preview shows only the picked entry")
	root.get_texture().get_image().save_png(out + "/preview.png")
	_find(main.sheets.body, "CONFIRM AND SHARE (1)").pressed.emit()
	await wait(1.5)
	var sent: Array = (await api.get_json("/diary/feedback")).get("sent", [])
	check(sent.size() == 1 and sent[0]["copy"].size() == 1 and "sniper" in str(sent[0]["copy"][0]["text"]), "exactly that copy was shared")
	main.sheets.close()
	print("DONE fails=%d" % fails)
	done = true


func _text(n: Node) -> String:
	var t := ""
	if n is Label:
		t += (n as Label).text + "\n"
	for c in n.get_children():
		t += _text(c)
	return t


func _text_buttons(n: Node) -> String:
	var t := ""
	if n is Button:
		t += (n as Button).text + "\n"
	for c in n.get_children():
		t += _text_buttons(c)
	return t


func _first_input(n: Node) -> LineEdit:
	if n is LineEdit:
		return n
	for c in n.get_children():
		var e := _first_input(c)
		if e != null:
			return e
	return null


func _find(n: Node, t: String) -> Button:
	if n is Button and ((n as Button).text == t or (t.ends_with("*") and (n as Button).text.begins_with(t.trim_suffix("*"))) or (t.begins_with("*") and (n as Button).text.ends_with(t.trim_prefix("*")))):
		return n
	for c in n.get_children():
		var b := _find(c, t)
		if b != null:
			return b
	return null
