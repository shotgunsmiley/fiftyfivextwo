extends SceneTree
# Dev tool: runs the real app against a local server and screenshots a few screens.
#   cd app && xvfb-run godot --path . --rendering-driver opengl3 --script res://../tools/ui_shot.gd -- OUT_DIR
# Needs user://fiftyfivextwo_session.json (a token) and settings pointing at the local server.
var out := "/tmp/ui"
var t := 0.0
var step := 0
var main


func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	if args.size() > 0:
		out = args[0]
	DirAccess.make_dir_recursive_absolute(out)
	root.size = Vector2i(720, 1280)
	main = load("res://main.tscn").instantiate()
	root.add_child(main)


func _snap(name: String) -> void:
	root.get_texture().get_image().save_png(out + "/" + name + ".png")
	print("shot ", name)


func _press(text: String) -> bool:
	var stack: Array = [root]
	while not stack.is_empty():
		var n: Node = stack.pop_back()
		if n is Button and n.is_visible_in_tree() and n.text == text:
			n.pressed.emit()
			return true
		stack.append_array(n.get_children())
	return false


func _process(delta: float) -> bool:
	t += delta
	var plan := [
		[8.0, func(): _snap("01_town")],
		[8.5, func(): main.go("exchange")],
		[30.0, func(): _snap("02_exchange_open")],
		[30.5, func(): _press("COLD")],
		[37.0, func(): _snap("03_hotcold")],
		[37.5, func(): _press("FLOWER POKER")],
		[39.0, func(): _press("PLANT FIVE")],
		[48.0, func(): _snap("04_poker")],
		[48.2, func(): _press("HOW IT WORKS")],
		[48.8, func(): _snap("05_rules")],
		[49.0, func(): _press("FLOWER POKER")],
		[49.5, func(): _press("PLANT FIVE")],
		[50.5, func(): pass],
		[58.0, func(): _snap("05b_poker_again")],
		[58.5, func(): main.go("arena")],
		[75.0, func(): _snap("06_sand_duel")],
		[75.5, func(): main.close_panel()],
		[78.0, func(): _snap("07_sand_duel_world")],
	]
	while step < plan.size() and t >= plan[step][0]:
		plan[step][1].call()
		step += 1
	return step >= plan.size()
