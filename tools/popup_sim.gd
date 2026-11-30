extends SceneTree
# Dev tool (1.5): a bot plays through every window in every pop-up style and checks the layout rules.
#   cd app && xvfb-run godot --path . --rendering-driver opengl3 --script res://../tools/popup_sim.gd -- OUT_DIR
# Prints one line per problem ("FLAW style panel: what") and a summary; saves a screenshot of each flaw.
var out := "/tmp/popup_sim"
var main
var done := false
var flaws := []
var checks := 0
const PANELS := ["npc", "forge", "market", "tavern", "profile", "layout", "city", "life", "board", "exchange", "menu", "wardrobe"]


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


func flaw(style: String, what: String, where: String) -> void:
	var line := "FLAW %s %s: %s" % [style, where, what]
	if line in flaws:
		return
	flaws.append(line)
	print(line)
	root.get_texture().get_image().save_png("%s/%s_%s_%d.png" % [out, style, where, flaws.size()])


func ok(cond: bool, style: String, what: String, where: String) -> void:
	checks += 1
	if not cond:
		flaw(style, what, where)


func _inside(a: Rect2, b: Rect2, tol := 2.0) -> bool:
	return a.position.x >= b.position.x - tol and a.position.y >= b.position.y - tol and a.end.x <= b.end.x + tol and a.end.y <= b.end.y + tol


func _vis(c) -> bool:
	return c != null and is_instance_valid(c) and c.is_visible_in_tree()


func _clean() -> void:
	main._close_overlay()
	main.close_panel()
	if main.tutorial != null and is_instance_valid(main.tutorial):
		main.tutorial.queue_free()
		main.tutorial = null


func _run() -> void:
	print("SIM start")
	await _wait(9.0)
	print("SIM go")
	main.settings["popup_asked"] = true
	_clean()
	await _wait(0.5)
	var vp := Rect2(Vector2.ZERO, Vector2(720, 1280))
	for s in preload("res://scripts/popup_style.gd").STYLES:
		var k: String = s[0]
		main.settings["popup_style"] = k
		main.ps.apply()
		_clean()
		await _wait(0.4)
		var content: Rect2 = main.content.get_global_rect()
		var topbar: Rect2 = main.top_bar.get_global_rect()
		var nav: Rect2 = main.nav_bar.get_global_rect()
		ok(_inside(topbar, vp), k, "top bar runs off the screen", "hud")
		ok(main.hud["level"].get_line_count() <= 1, k, "the level text in the top bar wraps onto two lines", "hud")
		if _vis(main.ps.inbox_btn):
			ok(_inside(main.ps.inbox_btn.get_global_rect(), vp), k, "INBOX button is off the screen", "hud")
		for p in PANELS:
			var pn: String = p
			if pn == "npc":
				main.town.current = "gutch"
			if pn == "menu":
				main.nav_to("menu")
			else:
				main.open_panel(pn)
			await _wait(0.6)
			if pn == "npc":
				root.get_texture().get_image().save_png("%s/ok_%s.png" % [out, k])
			if k == "radial" and pn == "menu":
				# the ring: every place on screen, none on top of another
				var btns := []
				if main.overlay != null:
					for c in main.overlay.get_children():
						if c is Button:
							btns.append(c.get_global_rect())
				ok(btns.size() >= 5, k, "MENU ring did not open", "menu")
				for i in btns.size():
					ok(_inside(btns[i], vp), k, "a ring button is off the screen", "menu")
					for j in range(i + 1, btns.size()):
						ok(not btns[i].grow(-4).intersects(btns[j].grow(-4)), k, "ring buttons overlap", "menu")
				main._close_overlay()
				await _wait(0.2)
				continue
			main.log_msg("Sim: checking the game log stays visible", Color.WHITE)
			await _wait(0.1)
			var scr = main.screens.get(pn)
			if scr == null or scr.get_parent() == null:
				flaw(k, "window did not open", pn)
				continue
			var holder: Control = scr.get_parent().get_parent()
			var hr := holder.get_global_rect()
			ok(_inside(hr, content), k, "window spills outside the play area (%s)" % str(hr), pn)
			ok(hr.size.x >= 520, k, "window too narrow (%d px)" % int(hr.size.x), pn)
			ok(hr.size.y >= 380, k, "window too short (%d px)" % int(hr.size.y), pn)
			if _vis(main.close_btn):
				var xr: Rect2 = main.close_btn.get_global_rect()
				ok(_inside(xr, content), k, "the X sits outside the play area (over the top bar)", pn)
				ok(xr.size.x >= 44 and xr.size.y >= 44, k, "the X is smaller than a finger", pn)
			else:
				flaw(k, "no X to close the window", pn)
			var grab = holder.find_child("Grab", true, false)
			if _vis(grab):
				ok(_inside(grab.get_global_rect(), content), k, "the drag handle sits outside the play area", pn)
			if _vis(main.ps.rail):
				ok(not main.ps.rail.get_global_rect().intersects(hr.grow(-2)), k, "the tab rail covers the window", pn)
				ok(_inside(main.ps.rail.get_global_rect(), content), k, "the tab rail spills off the play area", pn)
			if _vis(main.msg_log) and main.msg_log.get_child_count() > 0:
				ok(not main.msg_log.get_global_rect().intersects(hr.grow(-2)), k, "the game log is hidden under the window", pn)
			if _vis(main.minimap):
				ok(not main.minimap.get_global_rect().intersects(hr.grow(-2)), k, "the minimap is under the window", pn)
			if _vis(main.ps.dim):
				ok(main.ps.dim.get_index() < holder.get_index(), k, "the dim layer is on top of the window", pn)
			# toasts must show above the window
			main.toast("Test toast", Color.WHITE)
			await _wait(0.1)
			ok(main.toast_label.get_index() > holder.get_index(), k, "toasts appear under the window", pn)
			if _vis(main.close_btn):
				ok(not main.toast_label.get_global_rect().intersects(main.close_btn.get_global_rect()), k, "a message covers the X", pn)
			# a pop-up over the window (a report or a story page) must fit on the screen
			var v: Control = main._show_overlay()
			var card = preload("res://scripts/ui.gd").add_card(v, "deep")
			var big := Control.new()
			big.custom_minimum_size = Vector2(600, 760)
			card.add_child(big)
			await _wait(0.2)
			ok(_inside(card.get_global_rect(), vp), k, "a tall pop-up runs off the screen", pn)
			main._close_overlay()
			# drag the handle down: the window should shrink or close, never get stuck
			if pn in main.SHEET_PANELS:
				var tall_before: bool = not main.is_short(pn)
				main._on_grab_release(pn, 200.0)
				await _wait(0.4)
				if main.current == pn and scr.get_parent() != null:
					var h2: Control = scr.get_parent().get_parent()
					ok(_inside(h2.get_global_rect(), content), k, "after dragging down the window spills out", pn)
				main.set_sheet(pn, not tall_before)
			# back closes it (unless dragging down already did), and nothing is left behind
			if main.current == pn:
				main.back()
				await _wait(0.4)
			main.exit_armed = 0.0
			ok(main.current == "", k, "back did not close the window", pn)
			ok(not _vis(main.ps.dim), k, "the dim layer stays after closing", pn)
			if main.current != "":
				_clean()
				await _wait(0.2)
		# cards: swipe flips
		if k == "cards":
			main.open_panel("tavern")
			await _wait(0.5)
			var before: String = main.current
			main.ps.on_swipe(before, -200.0, 0.0)
			await _wait(0.8)
			ok(main.current != before, k, "a sideways swipe did not flip to another window", "swipe")
			_clean()
		# one at a time: three toasts in a row all get seen, in order
		if k == "centre":
			var seen := []
			main.toast("one", Color.WHITE)
			main.toast("two", Color.WHITE)
			main.toast("three", Color.WHITE)
			for i in 75:
				await _wait(0.2)
				if main.toast_label.visible and main.toast_label.text != "Test toast" and not main.toast_label.text in seen:
					seen.append(main.toast_label.text)
			ok(seen == ["one", "two", "three"], k, "queued messages were lost or out of order (%s)" % str(seen), "toasts")
		# inbox: lore goes in, opening it plays the story
		if k == "inbox":
			main.ps.inbox.clear()
			main._city_lore()
			await _wait(0.3)
			ok(main.overlay == null, k, "the story still popped up", "inbox")
			ok(main.ps.inbox.size() == 1, k, "the story did not reach the inbox", "inbox")
			main.ps.open_inbox()
			await _wait(0.3)
			ok(main.overlay != null, k, "the inbox did not open", "inbox")
			_clean()
	# switching back to classic leaves nothing behind
	main.settings["popup_style"] = "classic"
	main.ps.apply()
	ok(not _vis(main.ps.rail), "classic", "the tab rail stays after switching away", "hud")
	ok(main.ps.inbox_btn == null or not main.ps.inbox_btn.visible, "classic", "the INBOX button stays after switching away", "hud")
	print("SIM DONE: %d checks, %d flaws" % [checks, flaws.size()])
	done = true
