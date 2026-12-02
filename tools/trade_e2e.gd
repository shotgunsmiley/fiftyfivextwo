extends SceneTree
# Phase 5 on the real client: ORDERS on the town bar posts an order and cancels it.
# Then three tester accounts finish one piece and the museum shows the origin.
const ApiScript = preload("res://scripts/api.gd")
var main
var out := "/tmp/trade"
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
	await api.post("/stakes/ack", {"version": 1})


func _run() -> void:
	var api = ApiScript.new()
	api.base_url = url
	root.add_child(api)
	var api2 = ApiScript.new()
	api2.base_url = url
	root.add_child(api2)
	var api3 = ApiScript.new()
	api3.base_url = url
	root.add_child(api3)
	await process_frame
	await login(api, "tester1")
	await login(api2, "tester2")
	await login(api3, "tester3")
	await api.post("/test/reset_me", {})
	await api2.post("/test/reset_me", {})
	await api3.post("/test/reset_me", {})
	await api.post("/stakes/ack", {"version": 1})
	await api2.post("/stakes/ack", {"version": 1})
	await api3.post("/stakes/ack", {"version": 1})
	var before: Dictionary = await api.get_json("/trade/list")
	var seen := {}
	for o in before.get("orders", []):
		seen[str(o.get("id", ""))] = true
	_write("user://fiftyfivextwo_session.json", {"token": api.token})
	_write("user://fiftyfivextwo_settings.json", {"server": url, "popup_asked": true, "popup_style": "classic",
		"tutorial_done": true, "art": "paper"})
	main = load("res://main.tscn").instantiate()
	root.add_child(main)
	for i in 40:
		await wait(0.5)
		if main.content != null and main.current == "":
			break
	await wait(1.5)
	main._close_overlay()
	await main.loop_bar.refresh()
	await wait(0.4)
	var ob := _find(main.loop_bar.box, "ORDERS")
	check(ob != null, "ORDERS on the town bar")
	if ob != null:
		ob.pressed.emit()
	await wait(1.5)
	var post := _find(main, "POST THIS ORDER")
	check(post != null, "the order form is open")
	if post != null:
		post.pressed.emit()
	await wait(1.5)
	var listed: Dictionary = await api.get_json("/trade/list")
	var new_id := ""
	for o in listed.get("orders", []):
		if not seen.has(str(o.get("id", ""))) and str(o.get("state", "")) == "open":
			new_id = str(o.get("id", ""))
	check(new_id != "", "the posted order is open")
	root.get_texture().get_image().save_png(out + "/posted.png")
	var cancel := _find(main, "CANCEL ORDER")
	check(cancel != null, "CANCEL ORDER is on the card")
	if cancel != null:
		cancel.pressed.emit()
	await wait(1.5)
	listed = await api.get_json("/trade/list")
	var still := false
	for o in listed.get("orders", []):
		if str(o.get("id", "")) == new_id:
			still = true
	check(not still, "cancel cleared that order")
	# one finished piece: tester2 brings the ore, tester3 signs, tester1 equips
	await api2.post("/test/xp", {"ore": {"iron": 12, "coal": 8}})
	var made: Dictionary = await api.post("/trade/post", {"recipe": "iron_pickaxe", "reward": 40})
	check(made.get("ok", false), "tester1 posted an iron pickaxe (%s)" % str(made.get("error", "")))
	var jid := str(made.get("id", ""))
	var filled: Dictionary = await api2.post("/trade/fulfill", {"id": jid})
	check(filled.get("ok", false), "tester2 brought the ore (%s)" % str(filled.get("error", "")))
	var signed: Dictionary = await api3.post("/trade/sign", {"id": jid})
	check(signed.get("ok", false) and str(signed.get("origin", "")).begins_with("Signed by tester3"), "tester3 signed it")
	await main.screens["orders"]._set_tab("board")
	await wait(1.2)
	var equip := _find(main, "EQUIP IT")
	check(equip != null, "EQUIP IT shows for the buyer")
	if equip != null:
		equip.pressed.emit()
	await wait(1.5)
	var gear: Dictionary = {}
	var me: Dictionary = await api.get_json("/me")
	if typeof(me.get("profile")) == TYPE_DICTIONARY:
		gear = me["profile"].get("gear", {}).get("pickaxe", {})
	check(str(gear.get("maker", "")) == "tester3", "the equipped pickaxe names tester3")
	var museum_btn := _find(main, "MUSEUM")
	if museum_btn != null:
		museum_btn.pressed.emit()
	await wait(1.2)
	var museum: Dictionary = await api.get_json("/museum")
	var rows: Array = museum.get("exhibits", [])
	check(rows.size() >= 1 and str(rows[0].get("origin", "")).contains("tester2"), "the museum keeps the origin")
	var sheet := ""
	if main.screens.has("orders"):
		sheet = _text(main.screens["orders"])
	check("Signed by tester3" in sheet, "the museum tab shows the signature")
	root.get_texture().get_image().save_png(out + "/museum.png")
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
