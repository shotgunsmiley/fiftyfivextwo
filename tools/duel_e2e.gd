extends SceneTree
# Dev tool (1.7 wallet, duels): drives the real SAND DUEL > DUELS screen as tester1 against a local
# TEST server, with tester2 played through the API. Saves portrait screenshots of each step.
#   cd app && xvfb-run -a -s "-screen 0 720x1280x24" godot --path . --rendering-driver opengl3 \
#       --script res://../tools/duel_e2e.gd -- http://localhost:18555 OUTDIR
const MockM = preload("res://../tools/wallet_mock_main.gd")
const ApiScript = preload("res://scripts/api.gd")
var M
var api2
var arena
var out := "/tmp"
var fails := 0


func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	root.size = Vector2i(720, 1280)
	out = args[1] if args.size() > 1 else "/tmp"
	M = MockM.new()
	root.add_child(M)
	M.setup(args[0] if args.size() > 0 else "http://localhost:18555")
	api2 = ApiScript.new()
	api2.base_url = M.api.base_url
	root.add_child(api2)
	_run()


func check(ok: bool, what: String) -> void:
	print(("PASS " if ok else "FAIL ") + what)
	if not ok:
		fails += 1


func find_button(n: Node, t: String) -> Button:
	if n is Button and (n as Button).is_visible_in_tree() and ((n as Button).text == t or (t.ends_with("*") and (n as Button).text.begins_with(t.trim_suffix("*")))):
		return n
	for c in n.get_children():
		var b := find_button(c, t)
		if b != null:
			return b
	return null


func all_text(n: Node) -> String:
	var t := ""
	if n is Label:
		t += (n as Label).text + "\n"
	for c in n.get_children():
		t += all_text(c)
	return t


func tap(t: String) -> bool:
	var b := find_button(M.panel, t)
	if b == null:
		print("no button ", t)
		return false
	b.pressed.emit()
	return true


func wait(s: float) -> void:
	await create_timer(s).timeout


func shot(name: String) -> void:
	await process_frame
	await process_frame
	root.get_texture().get_image().save_png("%s/%s.png" % [out, name])


func login(api, who: String) -> Dictionary:
	var r: Dictionary = await api.post("/auth/login", {"username": who, "password": "test1234"})
	api.token = str(r.get("token", ""))
	await api.post("/test/reset_me", {})
	return r


func _run() -> void:
	await wait(0.2)
	await api2.post("/test/seed", {})
	var r := await login(M.api, "tester1")
	check(r.get("ok", false), "login tester1")
	await login(api2, "tester2")
	await api2.post("/stakes/ack", {"version": 1})
	var me: Dictionary = await M.api.get_json("/me")
	M.profile = me.get("profile", me)
	arena = M.open_arena()
	await arena._set_tab("duels")
	await wait(1.0)
	await shot("d01_duels_open")
	var txt := all_text(M.panel)
	check("POT 20 (two stakes of 10). 1 burns. Winner gets 19 back (net +9)." in txt, "pot / burn / gross before staking (A08)")
	check("WIN  ->  90 fresh / 19 eligible" in txt, "win branch shown")
	tap("FIND OPPONENT")
	await wait(1.0)
	check("HOW STAKES WORK" in all_text(M.panel), "rules card before the first duel stake")
	tap("GOT IT")
	await wait(1.5)
	tap("FIND OPPONENT")
	await wait(1.5)
	await arena._refresh()
	await wait(0.5)
	await shot("d02_searching")
	txt = all_text(M.panel)
	check("Searching for a" in txt and "10 Emblems are held" in txt, "queued; 10 shown as held")
	tap("CANCEL SEARCH")
	await wait(1.5)
	await arena._refresh()
	await wait(0.5)
	txt = all_text(M.panel)
	check("100" in txt and not ("are held" in txt), "cancel: stake back, nothing held (A15)")
	# a real match: tester2 queues, tester1 finds it, the test shortcut settles it as tester1's win
	await api2.post("/pvp/queue", {"game": "quickdraw", "stake": 10})
	tap("FIND OPPONENT")
	await wait(1.5)
	var fin: Dictionary = await M.api.post("/test/finish_duel", {"result": "win"})
	check(fin.get("ok", false), "match settled (test shortcut)")
	await arena._refresh()
	await wait(0.8)
	await shot("d03_after_win")
	check("WON +19 Emblems" in all_text(M.panel), "win shows +19")
	tap("RECEIPTS")
	await wait(1.5)
	tap("DUEL")
	await wait(1.5)
	await shot("d04_receipts_duel")
	txt = all_text(M.panel)
	check("Duel  WIN  stake 10  net +9" in txt and "90 fresh / 19 eligible" in txt, "duel win receipt: net +9, 90 fresh / 19 eligible")
	tap("BACK")
	await wait(1.0)
	# tester2 challenges tester1 for 25; tester1 sees the quote on the invite and accepts with only 90 fresh: fine
	var w2: Dictionary = await api2.post("/pvp/challenge", {"username": "tester1", "game": "sequence", "stake": 25})
	check(w2.get("ok", false), "tester2 challenges tester1")
	await arena._refresh()
	await wait(0.8)
	await shot("d05_invite_quote")
	check("POT 50 (two stakes of 25). 2 burns. Winner gets 48 back" in all_text(M.panel), "invite shows pot / burn / gross before ACCEPT")
	tap("ACCEPT")
	await wait(1.5)
	fin = await M.api.post("/test/finish_duel", {"result": "draw"})
	await arena._refresh()
	await wait(0.8)
	await shot("d06_after_draw")
	check("Draw - each Emblem went back to its own pile." in all_text(M.panel), "draw message")
	var wr: Dictionary = await M.api.get_json("/stakes")
	var w: Dictionary = wr.get("wallet", {})
	check(int(w.get("fresh", 0)) == 90 and int(w.get("eligible", 0)) == 19, "after the draw: still 90 fresh / 19 eligible")
	print("DONE fails=%d" % fails)
	quit()
