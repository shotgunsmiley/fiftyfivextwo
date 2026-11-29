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
		[30.0, func(): _snap("02_exchange_buy")],
		[30.5, func(): _press("SELL")],
		[33.0, func(): _snap("03_exchange_sell")],
		[33.5, func(): _press("MY OFFERS")],
		[36.0, func(): _snap("04_exchange_my_offers")],
		[36.5, func(): _press("X")],
		[38.0, func(): _snap("05_after_close")],
		[38.5, func(): main.go("arena")],
		[60.0, func(): _press("FLOWERS")],
		[63.0, func(): _snap("06_duel_flowers")],
		[63.5, func(): _press("COLD")],
		[67.0, func(): _snap("07_hotcold")],
		[67.5, func(): _press("FLOWER POKER")],
		[68.0, func(): _press("PLANT FIVE")],
		[74.0, func(): _snap("08_poker")],
		[74.5, func(): main.back()],
		[76.0, func(): _snap("09_back_closed")],
		[76.5, func(): main.back()],
		[77.0, func(): _snap("10_back_again_toast")],
		[77.5, func(): main.go("mine")],
		[90.0, func(): _snap("11_mine_panel")],
	]
	while step < plan.size() and t >= plan[step][0]:
		plan[step][1].call()
		step += 1
	return step >= plan.size()
