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
		[32.0, func(): _snap("02_exchange_buy")],
		[32.5, func(): _press("SELL")],
		[35.0, func(): _snap("03_exchange_sell")],
		[35.5, func(): _press("MY OFFERS")],
		[38.0, func(): _snap("04_exchange_my_offers")],
		[38.5, func(): _press("X")],
		[40.0, func(): _snap("05_after_close")],
		[40.5, func(): main.go("garden")],
		[52.0, func(): _snap("06_garden_open")],
		[52.5, func(): _press("COLD")],
		[58.0, func(): _snap("07_garden_hotcold")],
		[58.5, func(): _press("FLOWER POKER")],
		[59.0, func(): _press("PLANT FIVE")],
		[68.0, func(): _snap("08_garden_poker")],
		[68.5, func(): main.back()],
		[70.0, func(): _snap("09_garden_closed")],
		[70.5, func(): main.go("arena")],
		[95.0, func(): _press("FLOWERS")],
		[97.0, func(): _snap("10_duel_flowers_tab")],
		[97.5, func(): main.back()],
		[98.0, func(): main.back()],
		[98.5, func(): _snap("11_back_twice_toast")],
	]
	while step < plan.size() and t >= plan[step][0]:
		plan[step][1].call()
		step += 1
	return step >= plan.size()
