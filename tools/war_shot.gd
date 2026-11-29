extends SceneTree
# Dev tool (City War): screenshots the city panel, the War Call and a Hollow Deep battle against a LOCAL server
# whose clock is moved to a Saturday, with a few bots signed up.
#   cd app && xvfb-run godot --path . --rendering-driver opengl3 --script res://../tools/war_shot.gd -- OUT_DIR
var out := "/tmp/war"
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


func _foe() -> String:
	var fs: Dictionary = main.war_ctl.state.get("fighters", {})
	var mine := str(main.war_ctl.state.get("my_city", ""))
	for nm in fs:
		if str(fs[nm].get("c", "")) != mine:
			return str(nm)
	return ""


func _process(delta: float) -> bool:
	t += delta
	if OS.get_environment("WAR_DBG") != "" and int(t * 2) != int((t - delta) * 2):
		print("DBG t=%.1f phase=%s in=%s signed=%s st=%s me=%s" % [t, main.war_ctl.phase, main.war_ctl.in_battle, main.city_signed, main.war_ctl.state.get("state", ""), main.war_ctl.state.get("me", null)])
	var plan := [
		[9.0, func(): _snap("01_lore")],
		[9.5, func(): _press("NEXT")],
		[9.9, func(): _press("NEXT")],
		[10.3, func(): _press("NEXT")],
		[10.8, func(): _snap("02_welcome")],
		[11.0, func():
			for k in ["FOR EMBERHOLD!", "FOR TIDEMARK!"]:
				_press(k)],
		[13.0, func(): _snap("03_town_banner")],
		[13.5, func(): main.go("city")],
		[17.0, func(): _snap("04_city_panel")],
		[17.5, func(): _press("SIGN UP TO FIGHT")],
		[20.0, func(): _snap("05_signed_up")],
		[21.0, func(): main.back()],
		[34.0, func(): _snap("06_battle")],
		[36.0, func(): main.war_ctl.attack(_foe())],
		[36.6, func(): _snap("07_ring")],
		[42.0, func(): _snap("08_battle_later")],
		[50.0, func(): _snap("09_battle_more")],
	]
	while step < plan.size() and t >= plan[step][0]:
		plan[step][1].call()
		step += 1
	return step >= plan.size()
