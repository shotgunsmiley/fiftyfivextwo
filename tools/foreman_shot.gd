extends SceneTree
# Dev tool (1.5): screenshots Foreman Gutch's ore buy-back against a LOCAL server.
#   cd app && xvfb-run godot --path . --rendering-driver opengl3 --script res://../tools/foreman_shot.gd -- OUT_DIR
var out := "/tmp/foreman"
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


func _press_prefix(text: String) -> bool:
	var stack: Array = [root]
	while not stack.is_empty():
		var n: Node = stack.pop_back()
		if n is Button and n.is_visible_in_tree() and n.text.begins_with(text) and not n.disabled:
			n.pressed.emit()
			return true
		stack.append_array(n.get_children())
	return false


func _process(delta: float) -> bool:
	t += delta
	var plan := [
		[10.0, func():
			main.town.current = "gutch"
			main.open_panel("npc")],
		[15.0, func():
			var sc = main.get_tree().root.find_child("ScrollContainer", true, false)
			for n in main.get_tree().root.find_children("*", "ScrollContainer", true, false):
				if n.is_visible_in_tree():
					n.scroll_vertical = 100000],
		[16.0, func(): _snap("01_foreman")],
		[16.5, func(): _press_prefix("SELL FOR")],
		[20.0, func():
			for n in main.get_tree().root.find_children("*", "ScrollContainer", true, false):
				if n.is_visible_in_tree():
					n.scroll_vertical = 100000],
		[21.0, func(): _snap("02_sold")],
	]
	while step < plan.size() and t >= plan[step][0]:
		plan[step][1].call()
		step += 1
	return step >= plan.size()
