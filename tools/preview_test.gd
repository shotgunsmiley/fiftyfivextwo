extends SceneTree
# Dev tool (1.5.1): the first-run window-style picker lets you PREVIEW a style on a real window,
# then KEEP it or go BACK TO LIST (nothing is saved until KEEP).
#   cd app && xvfb-run godot --path . --rendering-driver opengl3 --script res://../tools/preview_test.gd -- OUT_DIR
var out := "/tmp/preview_test"
var main
var done := false
var fails := 0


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


func check(cond: bool, what: String) -> void:
	print(("PASS " if cond else "FAIL ") + what)
	if not cond:
		fails += 1


func shot(n: String) -> void:
	root.get_texture().get_image().save_png("%s/%s.png" % [out, n])


func _find_button(n: Node, text: String) -> Button:
	if n is Button and (n as Button).text == text and (n as Button).is_visible_in_tree():
		return n
	for c in n.get_children():
		var b := _find_button(c, text)
		if b != null:
			return b
	return null


func _run() -> void:
	await _wait(9.0)
	main._close_overlay()
	main.close_panel()
	if main.tutorial != null and is_instance_valid(main.tutorial):
		main.tutorial.queue_free()
		main.tutorial = null
	main.settings.erase("popup_style")
	main.settings.erase("popup_asked")
	main.ps.apply()
	main.ps.first_run_prompt()
	await _wait(1.5)
	shot("1_picker")
	check(main.overlay != null, "first-run picker shows")
	check(_find_button(main.overlay, "PREVIEW") != null, "picker has PREVIEW buttons")
	main.ps.preview("side")
	await _wait(1.2)
	shot("2_preview_side")
	check(main.current == main.ps.PREVIEW_PANEL, "a sample window opens (%s)" % main.current)
	check(main.ps.preview_bar != null, "preview bar shows")
	check(main.ps.key() == "side", "the previewed style is in use")
	_find_button(main.ps.preview_bar, "BACK TO LIST").pressed.emit()
	await _wait(1.0)
	shot("3_back")
	check(main.overlay != null and main.current == "", "BACK TO LIST reopens the picker")
	check(not main.settings.has("popup_style"), "nothing saved after BACK")
	main.ps.preview("ledger")
	await _wait(1.2)
	shot("4_preview_ledger")
	_find_button(main.ps.preview_bar, "KEEP THIS").pressed.emit()
	await _wait(1.0)
	shot("5_kept")
	check(str(main.settings.get("popup_style", "")) == "ledger" and main.current == "" and main.ps.preview_bar == null, "KEEP THIS saves the style and closes the preview")
	print("PREVIEW done, %d failed" % fails)
	done = true
