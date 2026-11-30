extends SceneTree
# Dev tool (1.5): screenshots every pop-up style against a LOCAL server.
#   cd app && xvfb-run godot --path . --rendering-driver opengl3 --script res://../tools/popup_shot.gd -- OUT_DIR
var out := "/tmp/popups"
var t := 0.0
var step := 0
var main
var plan := []


func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	if args.size() > 0:
		out = args[0]
	DirAccess.make_dir_recursive_absolute(out)
	root.size = Vector2i(720, 1280)
	main = load("res://main.tscn").instantiate()
	root.add_child(main)
	var at := 9.6
	plan.append([at, func():
		main.settings.erase("popup_style")
		main.settings.erase("popup_asked")
		main._close_overlay()
		main.close_panel()
		main.ps.first_run_prompt()])
	plan.append([at + 1.6, func(): _snap("00_first_run_picker")])
	at += 2.0
	var i := 1
	for s in preload("res://scripts/popup_style.gd").STYLES:
		var k: String = s[0]
		var n := i
		plan.append([at, func():
			main._close_overlay()
			main.close_panel()
			main.settings["popup_style"] = k
			main.ps.apply()
			main.town.current = "gutch"
			main.open_panel("npc")])
		plan.append([at + 1.4, func():
			main._close_overlay()
			_snap("%02d_%s" % [n, k])])
		at += 2.0
		if k == "radial":
			plan.append([at, func():
				main.close_panel()
				main.nav_to("menu")])
			plan.append([at + 0.8, func(): _snap("%02d_%s_menu" % [n, k])])
			at += 1.2
		if k == "inbox":
			plan.append([at, func():
				main.close_panel()
				main.ps.inbox_add("Story: The Heartseam", "", null)
				main.ps.inbox_add("Badge: Seasoned Miner", "You earned this.")
				main.ps.open_inbox()])
			plan.append([at + 0.8, func(): _snap("%02d_%s_list" % [n, k])])
			at += 1.2
		i += 1
	plan.append([at, func():
		main._close_overlay()
		main.settings["popup_style"] = "classic"
		main.ps.apply()
		main.open_panel("layout")
		main.screens["layout"].styles_open = true
		main.screens["layout"]._draw()])
	plan.append([at + 1.5, func(): _snap("99_layout_picker")])


func _snap(name: String) -> void:
	root.get_texture().get_image().save_png(out + "/" + name + ".png")
	print("shot ", name)


func _process(delta: float) -> bool:
	t += delta
	while step < plan.size() and t >= plan[step][0]:
		plan[step][1].call()
		step += 1
	return step >= plan.size()
