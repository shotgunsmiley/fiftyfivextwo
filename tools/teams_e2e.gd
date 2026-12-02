extends SceneTree
# Dev tool (1.8 phase 4: B22-B26, B28-B30): the season card, a doubles team duel from the TEAMS
# tab (three testers over the API), its live championship feed, and a flower table seat.
#   cd app && xvfb-run -a -s "-screen 0 720x1280x24" godot --path . --rendering-driver opengl3 \
#       --script res://../tools/teams_e2e.gd -- http://localhost:18555 OUTDIR
const MockM = preload("res://../tools/wallet_mock_main.gd")
const ApiScript = preload("res://scripts/api.gd")
var M
var api2
var api3
var api4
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
	api3 = ApiScript.new()
	api3.base_url = M.api.base_url
	root.add_child(api3)
	api4 = ApiScript.new()
	api4.base_url = M.api.base_url
	root.add_child(api4)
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
	DirAccess.make_dir_recursive_absolute(out)
	await api2.post("/test/seed", {})
	var r := await login(M.api, "tester1")
	check(r.get("ok", false), "login tester1")
	await login(api2, "tester2")
	await login(api3, "tester3")
	await login(api4, "tester4")
	var me: Dictionary = await M.api.get_json("/me")
	M.profile = me.get("profile", me)
	arena = M.open_arena()
	await arena._set_tab("duels")
	await wait(1.0)
	check("SEASON " in all_text(M.panel) and "BRONZE (1000)" in all_text(M.panel), "season card: division and rating (B22/B23)")
	check("FREE LEAGUE" in all_text(M.panel), "free league line (B30)")
	await shot("t01_season")
	await arena._set_tab("teams")
	await wait(1.0)
	tap("NEW DOUBLES")
	await wait(1.5)
	var ts: Array = (await api2.get_json("/teams")).get("teams", [])
	check(not ts.is_empty(), "doubles created")
	var tid := str(ts[0]["id"])
	await api2.post("/team/join", {"id": tid, "side": "a"})
	await api3.post("/team/join", {"id": tid, "side": "b"})
	await api4.post("/team/join", {"id": tid, "side": "b"})
	for a in [api2, api3, api4]:
		await a.post("/team/ready", {"id": tid})
	await arena._refresh()
	await wait(1.0)
	check("Ready: 3 of 4" in all_text(M.panel), "three of four ready")
	await shot("t02_forming")
	tap("READY")
	await wait(1.5)
	await arena._refresh()
	await wait(1.0)
	var txt := all_text(M.panel)
	check("LEAD: tester1 vs tester3 (Quickdraw)" in txt and "ANCHOR: tester2 vs tester4 (Rune Sequence)" in txt, "both legs open at once (doubles)")
	await shot("t03_live")
	await M.api.post("/test/finish_duel", {"result": "win"})
	await api2.post("/test/finish_duel", {"result": "win"})
	await arena._refresh()
	await wait(1.0)
	txt = all_text(M.panel)
	check("tester1 & tester2 WIN" in txt, "team A wins (%s)" % ("WIN" in txt))
	await shot("t04_result")
	tap("FOLLOW")
	await wait(2.0)
	txt = all_text(M.panel)
	check("LIVE FEED" in txt and "1. Doubles leg" in txt and "Team result" in txt, "the championship feed catches up in order (B28)")
	await shot("t05_feed")
	tap("BACK")
	await wait(1.0)
	# B29: a flower table seat
	M.open_flowers()
	await wait(1.0)
	var fl = M.panel.get_child(M.panel.get_child_count() - 1)
	fl._set_tab("tables")
	await wait(1.5)
	var sit := find_button(fl, "SIT")
	check(sit != null, "tables show free seats")
	sit.pressed.emit()
	await wait(1.5)
	check(find_button(fl, "YOU") != null and find_button(fl, "LEAVE MY SEAT") != null, "seated at a table (B29)")
	await shot("t06_tables")
	find_button(fl, "LEAVE MY SEAT").pressed.emit()
	await wait(1.5)
	check(find_button(fl, "YOU") == null, "leaving frees the seat")
	print("DONE fails=%d" % fails)
	quit()
