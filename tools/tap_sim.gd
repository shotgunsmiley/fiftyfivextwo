extends SceneTree
# Dev tool (1.5): a bot taps all over town, with 10 other players walking about, and checks that taps go
# where the player means: open ground walks, a place or a player opens only on a real hit, one tap above a
# short window closes it and walks, and banners let taps through.
#   cd app && xvfb-run godot --path . --rendering-driver opengl3 --script res://../tools/tap_sim.gd -- OUT_DIR
var out := "/tmp/tap_sim"
var main
var world
var done := false
var flaws := []
var checks := 0
var last_place := ""
var hits := {"place": 0, "vein": 0, "player": 0, "ground": 0}


func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	if args.size() > 0:
		out = args[0]
	DirAccess.make_dir_recursive_absolute(out)
	root.size = Vector2i(720, 1280)
	main = load("res://main.tscn").instantiate()
	root.add_child(main)
	_run()


func _process(_d: float) -> bool:
	return done


func _wait(s: float) -> void:
	await create_timer(s).timeout


func flaw(what: String) -> void:
	if what in flaws:
		return
	flaws.append(what)
	print("FLAW ", what)
	root.get_texture().get_image().save_png("%s/flaw_%d.png" % [out, flaws.size()])


func ok(cond: bool, what: String) -> void:
	checks += 1
	if not cond:
		flaw(what)


func _clean() -> void:
	main._close_overlay()
	main.close_panel()
	if main.tutorial != null and is_instance_valid(main.tutorial):
		main.tutorial.queue_free()
		main.tutorial = null


func _tap(p: Vector2) -> void:
	var e := InputEventMouseButton.new()
	e.button_index = MOUSE_BUTTON_LEFT
	e.position = p
	e.global_position = p
	e.pressed = true
	Input.parse_input_event(e)
	await process_frame
	var u := e.duplicate()
	u.pressed = false
	Input.parse_input_event(u)
	await process_frame
	await process_frame


func _reset_hits() -> void:
	for k in hits:
		hits[k] = 0


func _total() -> int:
	var n := 0
	for k in hits:
		n += hits[k]
	return n


# What the 1.4 rules would have done with this tap (players within 70 px, then anything within 150 px).
func _old_rule(p: Vector2) -> String:
	var cam: Camera3D = world.camera
	for nm in world.others.others:
		var h: Node3D = world.others.others[nm]["n"]
		for y in [0.6, 1.3]:
			var at := h.position + Vector3(0, y, 0)
			if not cam.is_position_behind(at) and cam.unproject_position(at).distance_to(p) < 70.0:
				return "player"
	for it in world.pickables:
		if not cam.is_position_behind(it["pos"]) and cam.unproject_position(it["pos"]).distance_to(p) < 150.0:
			return it["kind"]
	return "ground"


func _old_place(p: Vector2) -> bool:
	for it in world.pickables:
		if not world.camera.is_position_behind(it["pos"]) and world.camera.unproject_position(it["pos"]).distance_to(p) < 150.0:
			return true
	return false


func _spawn_players() -> void:
	var j := []
	var c: Vector3 = world.hero.position
	for i in 10:
		var a := TAU * i / 10.0
		var r := 3.0 + 2.5 * float(i % 3)
		j.append({"i": "Walker%d" % i, "x": c.x + cos(a) * r, "z": c.z + sin(a) * r, "lv": 5})
	world.others.apply({"j": j})


# Walked into the mine or a building by accident: go back to the plaza.
func _home() -> void:
	_clean()
	main.nav_to("town")
	await _wait(2.5)
	_clean()
	world.others.clear_all()
	_spawn_players()
	await _wait(0.3)


func _run() -> void:
	print("TAP start")
	await _wait(9.0)
	main.settings["popup_asked"] = true
	main.settings["popup_style"] = "classic"
	main.ps.apply()
	_clean()
	world = main.world
	world.place_tapped.connect(func(pl): hits["place"] += 1; last_place = str(pl))
	world.vein_tapped.connect(func(_t): hits["vein"] += 1)
	world.player_tapped.connect(func(_n): hits["player"] += 1)
	world.ground_tapped.connect(func(): hits["ground"] += 1)
	print("TAP area ", world.area)
	_spawn_players()
	await _wait(1.0)
	root.get_texture().get_image().save_png("%s/town.png" % out)
	var content: Rect2 = main.content.get_global_rect()
	var area := Rect2(content.position + Vector2(20, 20), content.size - Vector2(40, 40))
	var rng := RandomNumberGenerator.new()
	rng.seed = 55

	# a picture of where taps go: red = opens a place, blue = opens a player, clear = walks
	var img := root.get_texture().get_image()
	img.convert(Image.FORMAT_RGBA8)
	for gy in range(0, img.get_height(), 6):
		for gx in range(0, img.get_width(), 6):
			var q := Vector2(gx + 3, gy + 3)
			if not area.has_point(q):
				continue
			var col := Color(0, 0, 0, 0)
			if world.others.pick(q, world.camera) != "":
				col = Color(0.2, 0.4, 1.0, 0.45)
			elif world.pick_thing(q) != null:
				col = Color(1.0, 0.2, 0.2, 0.45)
			elif _old_rule(q) != "ground":
				col = Color(1.0, 0.9, 0.2, 0.25)
			if col.a > 0:
				for yy in 6:
					for xx in 6:
						if gx + xx < img.get_width() and gy + yy < img.get_height():
							img.set_pixel(gx + xx, gy + yy, img.get_pixel(gx + xx, gy + yy).blend(col))
	img.save_png("%s/targets.png" % out)

	# 0. same scene, same 400 spots: how many would open something under the 1.4 rules and now
	var a_old := 0
	var a_new := 0
	var p_old := 0
	var p_new := 0
	for i in 400:
		var q := Vector2(rng.randf_range(area.position.x, area.end.x), rng.randf_range(area.position.y, area.end.y))
		if _old_rule(q) != "ground":
			a_old += 1
		if world.others.pick(q, world.camera) != "" or world.pick_thing(q) != null:
			a_new += 1
		if _old_place(q):
			p_old += 1
		if world.pick_thing(q) != null:
			p_new += 1
	print("TAP same spots: %d%% opened something with the 1.4 rules, %d%% now" % [a_old * 100 / 400, a_new * 100 / 400])
	print("TAP same spots, places only: %d%% with the 1.4 rules, %d%% now" % [p_old * 100 / 400, p_new * 100 / 400])
	ok(a_new < a_old, "taps open things as often as before (%d of 400, was %d)" % [a_new, a_old])
	ok(p_new * 2 <= p_old, "places still grab too many taps (%d of 400, was %d)" % [p_new, p_old])

	# 1. random taps all over the screen: most should walk, and none should be lost
	var walked := 0
	var old_walk := 0
	var lost := 0
	var why := {}
	var n := 200
	for i in n:
		var p := Vector2(rng.randf_range(area.position.x, area.end.x), rng.randf_range(area.position.y, area.end.y))
		if main.minimap != null and main.minimap.get_global_rect().grow(6).has_point(p):
			p.x -= 200.0   # the minimap has its own taps (face north, reset camera)
		if _old_rule(p) == "ground":
			old_walk += 1
		_reset_hits()
		await _tap(p)
		if hits["ground"] > 0:
			walked += 1
		if _total() == 0:
			lost += 1
			print("TAP lost at ", p, " current=", main.current)
		for k in hits:
			if hits[k] > 0 and k != "ground":
				var key: String = k + (":" + last_place if k == "place" else "")
				why[key] = int(why.get(key, 0)) + 1
		if main.current != "" or main.overlay != null:
			_clean()
			await _wait(0.1)
		if world.area != "town":
			await _home()
		if i % 20 == 19:
			# the hero wanders while walking; bring the players along so the town stays busy
			world.others.clear_all()
			_spawn_players()
			await _wait(0.3)
	print("TAP random: %d/%d walked now, %d/%d with the 1.4 rules, %d lost, opened %s" % [walked, n, old_walk, n, lost, str(why)])
	ok(walked >= old_walk, "fewer random taps walked than with the 1.4 rules (%d, was %d)" % [walked, old_walk])
	ok(lost <= int(n * 0.05), "%d of %d taps did nothing" % [lost, n])

	# 2. a tap right on each place you can see still opens it
	await _home()
	var tried := 0
	var opened := 0
	var cam: Camera3D = world.camera
	var places := []
	for it in world.pickables:
		if cam.is_position_behind(it["pos"]):
			continue
		var sp := cam.unproject_position(it["pos"])
		if area.has_point(sp):
			places.append(it)
	for it in places.slice(0, 12):
		var sp := cam.unproject_position(it["pos"])
		# skip one hidden behind a walker (a player in front wins, as it should)
		if world.others.pick(sp, cam) != "":
			continue
		tried += 1
		_reset_hits()
		await _tap(sp)
		if hits["place"] + hits["vein"] > 0:
			opened += 1
		elif hits["player"] > 0:
			tried -= 1   # a walker stepped in front, and players in front win, as they should
		else:
			var got = world.pick_thing(sp)
			flaw("a tap right on %s did not open it (hits %s, picks %s)" % [str(it["id"]), str(hits), str(got["id"]) if got != null else "nothing"])
		_clean()
		await _wait(0.2)
		if world.area != "town":
			await _home()
		cam = world.camera
	print("TAP places: %d/%d opened" % [opened, tried])
	ok(tried > 0, "no places on screen to test")

	# 3. a tap on a player's body opens them; a tap on the ground beside them walks
	await _home()
	cam = world.camera
	var body_ok := 0
	var side_ok := 0
	var people := 0
	for nm in world.others.others:
		var h: Node3D = world.others.others[nm]["n"]
		var at := h.position + Vector3(0, 1.0, 0)
		if cam.is_position_behind(at):
			continue
		var sp := cam.unproject_position(at)
		if not area.has_point(sp):
			continue
		people += 1
		_reset_hits()
		await _tap(sp)
		if hits["player"] > 0:
			body_ok += 1
		_clean()
		await _wait(0.1)
		var beside := cam.unproject_position(h.position + cam.global_transform.basis.x * 1.4)
		if area.has_point(beside) and world.pick_thing(beside) == null and world.others.pick(beside, cam) == "":
			_reset_hits()
			await _tap(beside)
			if hits["ground"] > 0:
				side_ok += 1
			else:
				flaw("a tap on the ground next to %s did not walk" % nm)
			_clean()
			await _wait(0.1)
		cam = world.camera
	print("TAP players: %d/%d bodies opened, %d walks beside them" % [body_ok, people, side_ok])
	ok(people == 0 or body_ok >= people - 1, "tapping a player's body missed (%d of %d)" % [body_ok, people])

	# 4. one tap above a short window closes it and walks
	await _home()
	main.town.current = "gutch"
	main.open_panel("npc")
	await _wait(0.3)
	if not main.is_short("npc"):
		main.set_sheet("npc", true)
	await _wait(0.6)
	if main.current == "npc" and main.is_short("npc"):
		var top: float = main.content.get_global_rect().position.y + main.content.get_global_rect().size.y * 0.25
		var p := Vector2(360, top)
		var tries := 0
		while (world.pick_thing(p) != null or world.others.pick(p, world.camera) != "") and tries < 20:
			p.x = 60 + tries * 30
			tries += 1
		_reset_hits()
		await _tap(p)
		await _wait(0.3)
		ok(main.current == "", "a tap on the world did not close the window")
		ok(hits["ground"] > 0, "a tap on the world closed the window but did not walk")
		ok(hits["place"] + hits["player"] == 0, "a tap that closed the window also opened something")
	else:
		flaw("the NPC window did not open short (%s), so close-and-walk was not tested" % main.current)
	_clean()
	await _wait(0.3)

	# 5. banners let taps through (only their button catches them)
	main.set_war_banner("City War: Saturday 8 PM. Sign up in CITY to fight for your home.")
	await _wait(0.4)
	var wb: Control = main.war_banner
	if wb != null and wb.visible:
		var r := wb.get_global_rect()
		ok(r.size.y <= 90, "the war banner is thick (%d px)" % int(r.size.y))
		var p := r.position + Vector2(r.size.x * 0.3, r.size.y * 0.5)
		_reset_hits()
		await _tap(p)
		ok(_total() > 0, "a tap on the war banner text was swallowed")
		root.get_texture().get_image().save_png("%s/banner.png" % out)
		_clean()
		await _wait(0.2)
		var btn: Button = null
		for b in wb.find_children("*", "Button", true, false):
			btn = b
		if btn != null:
			await _tap(btn.get_global_rect().get_center())
			await _wait(0.4)
			ok(main.current == "city", "the CITY button on the banner did not open CITY")
	else:
		flaw("the war banner did not show")
	main.set_war_banner("")
	_clean()
	print("TAP DONE: %d checks, %d flaws" % [checks, flaws.size()])
	done = true
