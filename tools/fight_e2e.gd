extends SceneTree
# Phase 3 check in the real game: open the town square, fight the training dummy, react to its
# moves with DODGE, and see HP, stamina, the tell and the log move. Needs a local test server:
#   FIFTYFIVEXTWO_TEST_SERVER=1 PORT=18555 python3 server.py &   (then POST /test/seed)
#   cd app && xvfb-run -a -s "-screen 0 720x1280x24" godot --path . --rendering-driver opengl3 \
#       --script res://../tools/fight_e2e.gd -- http://localhost:18555 OUTDIR
const ApiScript = preload("res://scripts/api.gd")
var main
var out := "/tmp/fight"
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


func shot(name: String) -> void:
	root.get_texture().get_image().save_png("%s/%s.png" % [out, name])


func _run() -> void:
	var api = ApiScript.new()
	api.base_url = url
	root.add_child(api)
	await process_frame
	var r: Dictionary = await api.post("/auth/login", {"username": "tester2", "password": "test1234"})
	check(r.get("ok", false), "login tester2")
	api.token = str(r.get("token", ""))
	await api.post("/me/onboard", {"choice": "explore"})
	await api.post("/me/onboard", {"cancel": true})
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
	main.open_panel("boss")
	await wait(2.0)
	main._close_overlay()
	var bp = main.screens.get("boss")
	check(bp != null and bp.practice_btn.visible, "town square shows PRACTICE")
	bp.practice_btn.pressed.emit()
	await wait(2.5)
	var hud = bp.hud
	check(bp.practice and bp.strike_btn.visible, "practice mode with a strike button")
	check(hud.f.get("next") != null, "the dummy has a next move")
	var hp0 := int(hud.f.get("practice", {}).get("hp", 0))
	var dodged := 0
	var tells := 0
	var last_i := -1
	var t := 0.0
	var struck := 0
	var shot_tell := false
	while t < 16.0:
		var nx = hud.f.get("next")
		if hud.tell_lbl.text != "" and nx != null and int(nx.get("i", -1)) != last_i:
			last_i = int(nx.get("i", -1))
			tells += 1
			if not shot_tell:
				shot("tell")
				shot_tell = true
			hud.dodge_btn.button_down.emit()
			dodged += 1
		elif not bp.busy and bp.challenge_id != "" and bp.bar.elapsed() > 400 and fmod(t, 1.2) < 0.06:
			bp._on_strike()
			struck += 1
		await wait(0.05)
		t += 0.05
	await wait(1.0)
	await hud.refresh()
	shot("after")
	var hp1 := int(hud.f.get("practice", {}).get("hp", 0))
	check(struck > 3 and hp1 < hp0, "strikes hurt the dummy (%d -> %d, %d strikes)" % [hp0, hp1, struck])
	check(tells >= 2, "saw the tell of %d moves" % tells)
	var log: Array = hud.f.get("log", [])
	var countered := 0
	for e in log:
		if str(e.get("counter", "")) == "dodge":
			countered += 1
	check(countered >= 1, "a dodge counted (%d in the log)" % countered)
	check(int(hud.f.get("st", 0)) <= 100 and hud.st_bar.value <= 1.0, "stamina shown")
	print("hp=", hud.f.get("hp"), " st=", hud.f.get("st"), " log=", log)
	bp._toggle_practice()
	await wait(0.5)
	check(not bp.practice and main.world.dummy == null, "back to the square, dummy gone")
	# ---- crawlers in the Deep Veins: fight one to the end and open your loot
	main.go("mine")
	await wait(3.0)
	main._close_overlay()
	await main.poll_crawlers()
	await wait(1.0)
	check(main.world.crawlers.size() >= 1, "crawlers in the mine (%d)" % main.world.crawlers.size())
	var aid := ""
	for k in main.world.crawlers:
		aid = str(k)
		break
	var ore0 := 0
	for k in main.profile.get("ore", {}):
		ore0 += int(main.profile["ore"][k])
	main.world.crawler_tapped.emit(aid)
	await wait(2.0)
	check(bp.crawler == aid and bp.strike_btn.visible, "tapping a crawler opens its fight")
	shot("crawler")
	var killed := false
	t = 0.0
	while t < 60.0 and bp.crawler != "":
		if not bp.busy and bp.challenge_id != "" and not bp.bar.ch.is_empty():
			var e: int = bp.bar.elapsed()
			if e > 300 and absf(bp.bar.pos_at(float(e)) - float(bp.bar.ch.get("zone_center", 0.5))) < 0.03:
				if int(hud.f.get("hp", 100)) < 40 and str(hud.f.get("pocket", "")) == "":
					pass
				bp._on_strike()
		var nx2 = hud.f.get("next")
		if hud.tell_lbl.text != "" and nx2 != null and int(nx2.get("i", -1)) != last_i:
			last_i = int(nx2.get("i", -1))
			hud.dodge_btn.button_down.emit()
		if bp.result.text.find("falls") >= 0:
			killed = true
		await wait(0.02)
		t += 0.02
	check(killed, "the crawler falls (%.0f s)" % t)
	await wait(2.5)
	var ore1 := 0
	for k in main.profile.get("ore", {}):
		ore1 += int(main.profile["ore"][k])
	check(ore1 > ore0, "loot landed (%d -> %d ore)" % [ore0, ore1])
	shot("crawler_after")
	print("DONE fails=%d" % fails)
	done = true
