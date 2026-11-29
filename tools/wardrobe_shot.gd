extends SceneTree
# Dev tool (1.3): screenshots the Wardrobe, the Tailor and the cosmetics TRADE tab against a local
# server. Same set-up as ui_shot.gd (a session token and settings pointing at the local server).
#   cd app && xvfb-run godot --path . --script res://../tools/wardrobe_shot.gd -- OUT_DIR
var out := "/tmp/wardrobe"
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
		if n is Button and n.is_visible_in_tree() and n.text.begins_with(text):
			n.pressed.emit()
			return true
		stack.append_array(n.get_children())
	print("no button ", text)
	return false


func _process(delta: float) -> bool:
	t += delta
	var plan := [
		[10.0, func(): _snap("01_town_full_set")],
		[10.5, func(): main.open_panel("wardrobe")],
		[16.0, func(): _snap("02_wardrobe_outfit"); print("cam ", main.world.camera.position, " hero ", main.world.hero.position, " fov ", main.world.camera.fov, " yaw ", main.world.cam_yaw)],
		[16.5, func(): _press("BACK")],
		[19.0, func(): _snap("03_wardrobe_back_slot")],
		[19.5, func(): _press("COMMITMENT CAPES")],
		[21.0, func(): _snap("04_wardrobe_capes")],
		[21.5, func(): _press("OUTFIT")],
		[22.0, func(): _press("OPEN SATCHEL")],
		[26.0, func(): _snap("05_wardrobe_satchel")],
		[26.5, func(): _press("X")],
		[27.0, func(): main.go("tailor")],
		[50.0, func(): _snap("06_tailor_outfits"); print("cam ", main.world.camera.position, " hero ", main.world.hero.position, " fov ", main.world.camera.fov, " yaw ", main.world.cam_yaw)],
		[50.5, func(): _press("STOCK")],
		[53.0, func(): _snap("07_tailor_stock")],
		[53.5, func(): _press("TRY")],
		[57.0, func(): _snap("08_tailor_try_piece")],
		[57.5, func(): _press("STYLES")],
		[59.0, func(): _snap("09_tailor_styles")],
		[59.5, func(): _press("X")],
		[62.0, func(): _snap("10_tailor_mannequins")],
		[62.5, func(): main.go("exchange")],
		[85.0, func(): _press("SELL")],
		[87.0, func(): _press("COSMETIC")],
		[91.0, func(): _snap("11_trade_sell_cosmetic")],
	]
	if step < plan.size() and t >= plan[step][0]:
		plan[step][1].call()
		step += 1
	return step >= plan.size() and t > 92.0
