extends SceneTree
# Dev tool (1.3 menu layout): screenshots the HUD, the MENU grid, short and tall menus and LAYOUT
# against a local server.
#   cd app && xvfb-run godot --path . --script res://../tools/menu_shot.gd -- OUT_DIR
var out := "/tmp/menus"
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


func _process(delta: float) -> bool:
	t += delta
	var plan := [
		[10.0, func(): _snap("01_town")],
		[10.5, func(): main.nav_to("menu")],
		[13.0, func(): _snap("02_menu")],
		[13.5, func(): main.nav_to("forge")],
		[33.0, func(): _snap("03_forge_short")],
		[33.5, func(): main.nav_to("exchange")],
		[54.0, func(): _snap("04_trade_short")],
		[54.5, func(): main.nav_to("board")],
		[74.0, func(): _snap("05_board_tall")],
		[74.5, func(): main.nav_to("tavern")],
		[94.0, func(): _snap("06_tavern_tall")],
		[94.5, func(): main.nav_to("settings")],
		[97.0, func(): _snap("07_settings")],
		[97.5, func(): main.nav_to("layout")],
		[100.0, func(): _snap("08_layout")],
		[100.5, func():
			main.settings["close_side"] = "left"
			main.settings["menu_side"] = "left"
			main.settings["bar"] = ["mine", "forge", "board", "tavern"]
			main.apply_layout()
			main.counters_open = true
			main._apply_counters()],
		[103.0, func(): _snap("09_layout_custom")],
		[103.5, func(): main.nav_to("wardrobe")],
		[110.0, func(): _snap("10_wardrobe")],
	]
	if step < plan.size() and t >= plan[step][0]:
		plan[step][1].call()
		step += 1
	return step >= plan.size() and t > 111.0
