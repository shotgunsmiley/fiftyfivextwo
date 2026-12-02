extends SceneTree
# Dev tool (1.7 wallet): drives the real flower-games screen against a local TEST server and saves
# portrait screenshots of each step. Taps are real Button presses found by their text.
#   FIFTYFIVEXTWO_TEST_SERVER=1 PORT=18555 python3 server.py &   (then POST /test/seed)
#   cd app && xvfb-run -a -s "-screen 0 720x1280x24" godot --path . --rendering-driver opengl3 \
#       --script res://../tools/wallet_e2e.gd -- http://localhost:18555 OUTDIR
const MockM = preload("res://../tools/wallet_mock_main.gd")
var M
var out := "/tmp"
var fails := 0


func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	root.size = Vector2i(720, 1280)
	out = args[1] if args.size() > 1 else "/tmp"
	M = MockM.new()
	root.add_child(M)
	M.setup(args[0] if args.size() > 0 else "http://localhost:18555")
	_run()


func check(ok: bool, what: String) -> void:
	print(("PASS " if ok else "FAIL ") + what)
	if not ok:
		fails += 1


func find_button(n: Node, prefix: String) -> Button:
	if n is Button and ((n as Button).text == prefix or (prefix.ends_with("*") and (n as Button).text.begins_with(prefix.trim_suffix("*")))) and (n as Button).is_visible_in_tree():
		return n
	for c in n.get_children():
		var b := find_button(c, prefix)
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


func tap(prefix: String) -> bool:
	var b := find_button(M.panel, prefix)
	if b == null:
		print("no button ", prefix)
		return false
	b.pressed.emit()
	return true


func wait(s: float) -> void:
	await create_timer(s).timeout


func shot(name: String) -> void:
	await process_frame
	await process_frame
	root.get_texture().get_image().save_png("%s/%s.png" % [out, name])


func _run() -> void:
	await wait(0.2)
	var r: Dictionary = await M.api.post("/auth/login", {"username": "tester1", "password": "test1234"})
	check(r.get("ok", false), "login tester1")
	M.api.token = str(r.get("token", ""))
	M.profile = r.get("profile", {})
	await M.api.post("/test/reset_me", {})
	var me: Dictionary = await M.api.get_json("/me")
	M.profile = me.get("profile", me)
	M.open_flowers()
	await wait(1.5)
	await shot("01_flowers_open")
	var txt := all_text(M.panel)
	check("FRESH" in txt and "ELIGIBLE" in txt, "wallet strip shows fresh and eligible")
	check("MAX LOSS: 10" in txt, "quote shows max loss beside the stake")
	tap("HOT")
	await wait(1.0)
	await shot("02_rules_card_first_stake")
	check("HOW STAKES WORK" in all_text(M.panel), "rules card before the first stake")
	tap("WIN")
	await wait(0.3)
	check("90 fresh / 19 eligible" in all_text(M.panel), "lesson: win gives 90 fresh / 19 eligible")
	await shot("03_lesson_win")
	tap("DRAW")
	await wait(0.2)
	check("100 fresh / 0 eligible" in all_text(M.panel), "lesson: draw gives 100 / 0")
	tap("GOT IT")
	await wait(1.5)
	tap("HOT")
	await wait(3.0)
	await shot("04_after_round_receipt")
	txt = all_text(M.panel)
	check("RECEIPT" in txt and "Now:" in txt, "receipt after the round")
	tap("RECEIPTS")
	await wait(1.5)
	await shot("05_receipts")
	check("Page 1 of 1 (1)" in all_text(M.panel), "history lists the round")
	tap("BACK TO THE FLOWERS")
	await wait(1.0)
	tap("ALL")
	await wait(1.0)
	tap("HOT")
	await wait(1.0)
	await shot("06_stake_all_confirm")
	check("STAKE EVERYTHING?" in all_text(M.panel), "ALL needs its own confirmation")
	tap("CANCEL")
	await wait(1.0)
	tap("PRACTICE")
	await wait(1.0)
	tap("COLD")
	await wait(2.0)
	await shot("07_practice")
	check("PRACTICE - nothing staked" in all_text(M.panel), "practice round writes nothing")
	tap("EMBLEMS")
	await wait(1.0)
	tap("FINISH SESSION")
	await wait(1.5)
	await shot("08_finish_session")
	check("SESSION FINISHED" in all_text(M.panel), "finish session shows totals")
	print("DONE fails=%d" % fails)
	quit()
