extends SceneTree
# Dev tool (1.3 menu size): screenshots the HUD and the main menus against a local server.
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
		[10.5, func(): main.go("forge")],
		[30.0, func(): _snap("02_forge")],
		[30.5, func(): main.go("exchange")],
		[52.0, func(): _snap("03_trade")],
		[52.5, func(): main.go("tavern")],
		[72.0, func(): _snap("04_tavern")],
		[72.5, func(): main.open_panel("profile")],
		[76.0, func(): _snap("05_profile")],
		[76.5, func(): main.open_panel("wardrobe")],
		[81.0, func(): _snap("06_wardrobe")],
		[81.5, func(): main.go("board")],
		[100.0, func(): _snap("07_board")],
	]
	if step < plan.size() and t >= plan[step][0]:
		plan[step][1].call()
		step += 1
	return step >= plan.size() and t > 101.0
