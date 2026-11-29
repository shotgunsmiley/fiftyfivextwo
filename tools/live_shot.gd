extends SceneTree
# Dev tool (1.4): screenshots worlds + live players against a LOCAL server filled by tools/live_bots.py.
#   cd app && xvfb-run godot --path . --rendering-driver opengl3 --script res://../tools/live_shot.gd -- OUT_DIR
# Needs user://fiftyfivextwo_session.json (a token) and settings pointing at the local server.
var out := "/tmp/live"
var t := 0.0
var step := 0
var main
var gif_i := 0
var gif_on := false
var gif_t := 0.0


func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	if args.size() > 0:
		out = args[0]
	DirAccess.make_dir_recursive_absolute(out + "/gif")
	root.size = Vector2i(720, 1280)
	main = load("res://main.tscn").instantiate()
	root.add_child(main)


func _snap(name: String) -> void:
	root.get_texture().get_image().save_png(out + "/" + name + ".png")
	print("shot ", name, "  players drawn: ", main.world.others.count(), "  mode: ", main.live.mode)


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


func _nearest() -> String:
	var best := ""
	var bd := 1e9
	for nm in main.world.others.others.keys():
		var d: float = main.world.others.others[nm]["n"].position.distance_to(main.world.hero.position)
		if d < bd:
			bd = d
			best = nm
	return best


func _process(delta: float) -> bool:
	t += delta
	if gif_on:
		gif_t += delta
		if gif_t >= 0.1:
			gif_t = 0.0
			var img := root.get_texture().get_image()
			img.resize(360, 640, Image.INTERPOLATE_LANCZOS)
			img.save_png(out + "/gif/f%03d.png" % gif_i)
			gif_i += 1
	var plan := [
		[9.0, func(): _snap("01_world_picker")],
		[9.5, func(): _press("PLAY ON WORLD 1")],
		[17.0, func(): _snap("02_town_world1")],
		[17.5, func(): main.world.set_zoom(15.0); main.world.set_pitch(deg_to_rad(52.0))],
		[21.0, func(): _snap("03_town_world1_overview")],
		[21.5, func(): main.world.set_zoom(8.5); main.world.set_pitch(deg_to_rad(30.0)); main._on_player_tapped(_nearest())],
		[25.0, func(): _snap("04_tap_a_player")],
		[25.5, func(): main._close_overlay(); main.api.post("/chat/send", {"channel": "lobby", "text": "hello World 1!"}); main.world.others.say_self("hello World 1!")],
		[26.5, func(): _snap("05_chat_over_head")],
		[27.0, func(): main.world.set_zoom(11.0); main.world.set_pitch(deg_to_rad(38.0)); gif_on = true],
		[35.0, func(): gif_on = false],
		[35.5, func(): main.choose_world()],
		[38.0, func(): _snap("06_switch_world")],
		[38.5, func(): _press("PLAY ON WORLD 2")],
		[46.0, func(): _snap("07_town_world2")],
	]
	if step < plan.size() and t >= plan[step][0]:
		plan[step][1].call()
		step += 1
	return step >= plan.size() and t > 46.5
