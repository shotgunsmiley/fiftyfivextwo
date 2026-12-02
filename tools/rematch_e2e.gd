extends SceneTree
# Dev tool (1.8 phase 4: A27-A29, B21, B27): equal rematch first, raised rematch needs a fresh yes,
# edited terms invalidate an old accept, the dueling square inspect-then-accept, season records.
# tester1 drives the real arena screen; tester2 plays through the API.
#   cd app && xvfb-run -a -s "-screen 0 720x1280x24" godot --path . --rendering-driver opengl3 \
#       --script res://../tools/rematch_e2e.gd -- http://localhost:18555 OUTDIR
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


func inv2() -> Array:
	return (await api2.get_json("/pvp/status")).get("invites", [])


func _run() -> void:
	await wait(0.2)
	DirAccess.make_dir_recursive_absolute(out)
	await api2.post("/test/seed", {})
	var r := await login(M.api, "tester1")
	check(r.get("ok", false), "login tester1")
	await login(api2, "tester2")
	await M.api.post("/stakes/ack", {"version": 1})
	await api2.post("/stakes/ack", {"version": 1})
	var me: Dictionary = await M.api.get_json("/me")
	M.profile = me.get("profile", me)
	arena = M.open_arena()
	await arena._set_tab("duels")
	await wait(1.0)
	# a first duel: tester2 challenges, tester1 accepts on screen, tester1 wins
	await api2.post("/pvp/challenge", {"username": "tester1", "game": "quickdraw", "stake": 10})
	await arena._refresh()
	await wait(0.5)
	check("Terms v1" in all_text(M.panel), "the challenge shows its terms version (A27)")
	tap("ACCEPT")
	await wait(1.5)
	await M.api.post("/test/finish_duel", {"result": "win"})
	await arena._refresh()
	await wait(0.8)
	await shot("r01_after_win")
	var txt := all_text(M.panel)
	check(find_button(M.panel, "REMATCH (10)") != null, "REMATCH offers the same stake first (A28)")
	check(find_button(M.panel, "DOUBLE OR NOTHING*") == null, "no double or nothing")
	check("This season, Quickdraw: " in txt and " won, " in txt, "season record by game (B27)")
	tap("REMATCH (10)")
	await wait(1.5)
	var iv: Array = await inv2()
	check(iv.size() == 1 and str(iv[0].get("kind", "")) == "rematch" and int(iv[0]["stake"]) == 10, "tester2 gets a rematch at 10")
	var acc: Dictionary = await api2.post("/pvp/respond", {"invite_id": iv[0]["id"], "accept": true, "terms_hash": iv[0]["terms_hash"]})
	check(str(acc.get("status", "")) == "matched", "rematch accepted at the same stake")
	await M.api.post("/test/finish_duel", {"result": "draw"})
	await arena._refresh()
	await wait(0.8)
	# A29: a raised rematch needs tester2's own confirmation
	tap("OFFER *")
	await wait(1.5)
	iv = await inv2()
	check(iv.size() == 1 and str(iv[0].get("kind", "")) == "raised" and int(iv[0].get("previous", 0)) == 10 and int(iv[0]["stake"]) == 20, "raised rematch offered (20, was 10)")
	var nr: Dictionary = await api2.post("/pvp/respond", {"invite_id": iv[0]["id"], "accept": true, "terms_hash": iv[0]["terms_hash"]})
	check(str(nr.get("error", "")) == "confirm_raise", "accepting a raise without confirming it is refused")
	await api2.post("/pvp/respond", {"invite_id": iv[0]["id"], "accept": false})
	await arena._refresh()
	await wait(0.8)
	await shot("r02_raise_declined")
	# A27: tester2 edits the terms after tester1 looked; tester1's stale accept is refused
	await api2.post("/pvp/challenge", {"username": "tester1", "game": "sniper", "stake": 10})
	await arena._refresh()
	await wait(0.8)
	iv = (await M.api.get_json("/pvp/status")).get("invites", [])
	var sent: Array = (await api2.get_json("/pvp/status")).get("sent", [])
	await api2.post("/pvp/invite/edit", {"invite_id": sent[0]["id"], "stake": 25})
	M.toasts.clear()
	tap("ACCEPT")
	await wait(1.5)
	check(str(M.toasts).contains("The terms changed"), "a stale accept is refused (%s)" % str(M.toasts))
	await arena._refresh()
	await wait(0.8)
	await shot("r03_terms_changed")
	txt = all_text(M.panel)
	check("Terms v2" in txt and "CHANGED" in txt, "the new terms are marked as changed")
	tap("ACCEPT")
	await wait(1.5)
	var st: Dictionary = await M.api.get_json("/pvp/status")
	var m0: Dictionary = st.get("matches", [{}])[0]
	check(str(m0.get("state", "")) == "active" and int(m0.get("stake", 0)) == 25, "accepted at the new terms (25)")
	await M.api.post("/test/finish_duel", {"result": "loss"})
	# B21: tester2 posts on the square; tester1 inspects, then accepts
	var op: Dictionary = await api2.post("/arena/open", {"game": "sequence", "stake": 10})
	check(op.get("ok", false), "tester2 posts on the dueling square (%s)" % str(op.get("error", "")))
	await arena._refresh()
	await wait(0.8)
	await shot("r04_square")
	check("DUELING SQUARE" in all_text(M.panel) and ", 10 Emblems" in all_text(M.panel) and "tester2: " in all_text(M.panel), "the square lists tester2's challenge")
	tap("INSPECT")
	await wait(0.8)
	await shot("r05_inspect")
	txt = all_text(M.panel)
	check("Most you can lose: 10" in txt and "Pot 20, burn 1, winner gets 19 back" in txt, "inspect shows the exact terms")
	tap("ACCEPT THESE TERMS")
	await wait(1.5)
	st = await M.api.get_json("/pvp/status")
	m0 = st.get("matches", [{}])[0]
	check(str(m0.get("state", "")) == "active" and str(m0.get("game", "")) == "sequence" and str(m0.get("kind", "")) == "square", "square duel on")
	await M.api.post("/test/finish_duel", {"result": "win"})
	print("DONE fails=%d" % fails)
	quit()
