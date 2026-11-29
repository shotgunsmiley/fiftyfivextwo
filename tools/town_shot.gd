extends SceneTree
# Dev tool (1.5): screenshots the living town - names over heads, the NPC talk panels, the well,
# a bench and the TOWN LIFE panel - against a local server. Same set-up as ui_shot.gd.
#   cd app && xvfb-run godot --path . --script res://../tools/town_shot.gd -- OUT_DIR
var out := "/tmp/town"
var t := 0.0
var step := 0
var main
var mode := ""
var picked := false


func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	if args.size() > 0:
		out = args[0]
	if args.size() > 1:
		mode = args[1]
	DirAccess.make_dir_recursive_absolute(out)
	root.size = Vector2i(720, 1280)
	main = load("res://main.tscn").instantiate()
	root.add_child(main)


func _snap(name: String) -> void:
	root.get_texture().get_image().save_png(out + "/" + name + ".png")
	print("shot ", name)


func _process(delta: float) -> bool:
	t += delta
	if not picked and t > 8.0:    # 1.4: answer the world picker
		picked = true
		if main.overlay != null:
			main._close_overlay()
			main._join_world(1)
	var plan := []
	if mode == "w17":    # 1.7: projects, Lantern Row, the lake ferry, the story, seasons
		plan = [
			[9.0, func(): main.go("proj:bakery")],
			[11.0, func(): _snap("w01_bakery_project")],
			[11.5, func(): main.go("proj:ferry")],
			[13.0, func(): _snap("w02_ferry_project")],
			[13.5, func(): main.go("street")],
			[15.0, func(): _snap("w03_lantern_row")],
			[15.5, func(): main.go("npc:gutch")],
			[27.0, func(): _snap("w04_story")],
			[27.5, func(): main.go("life")],
			[29.0, func(): main.screens["life"].body.get_parent().scroll_vertical = 0],
			[29.5, func(): _snap("w05_life_top")],
			[30.0, func(): main.close_panel(); main.open_lake()],
			[38.0, func(): _snap("w06_lake")],
			[38.5, func(): main.go("npc:ferryman")],
			[46.0, func(): _snap("w07_ferryman")],
			[46.5, func(): main.close_panel(); main.go("town")],
			[56.0, func(): _snap("w08_town")],
		]
	elif mode == "front":    # people who stand still: you talk to them from the front
		plan = [
			[10.0, func(): main.go("npc:odo")],
			[30.0, func(): _snap("f01_clerk")],
			[30.5, func(): main.go("npc:healer")],
			[52.0, func(): _snap("f02_healer")],
			[52.5, func(): main.go("npc:dorran")],
			[60.0, func(): _snap("f03_sparring")],
			[60.5, func(): main.go("npc:varga")],
			[75.0, func(): _snap("f04_champion")],
			[75.5, func(): main.go("npc:merchant")],
			[95.0, func(): _snap("f05_merchant")],
		]
	elif mode == "bench":
		plan = [
			[10.0, func(): main.go("bench")],
			[20.0, func(): _snap("b01_bench_panel")],
			[20.5, func(): main.screens["npc"].body.get_child(0).emit_signal("pressed")],
			[23.0, func(): _snap("b02_sitting")],
			[47.5, func(): _snap("b03_rested")],
			[49.0, func(): main.close_panel(); main.open_panel("life")],
			[51.0, func(): _snap("b04_buff_in_life")],
		]
	elif mode == "w17done":    # everything built, chapter 3 read
		plan = [
			[9.0, func(): _snap("d01_town_built")],
			[10.5, func(): main.go("npc:tilda")],
			[22.0, func(): _snap("d02_baker")],
			[22.3, func(): main.close_panel()],
			[23.5, func(): _snap("d02b_baker_world")],
			[24.0, func(): main.open_lake()],
			[30.0, func(): _snap("d03_ferry_built")],
			[30.5, func(): main.go("npc:ferryman")],
			[38.0, func(): _snap("d04_ferryman")],
			[38.5, func(): main.town.grows.sail(true)],
			[47.0, func(): _snap("d05_saltmarsh")],
			[47.5, func(): main.open_expedition()],
			[51.0, func(): _snap("d06_hollow_button")],
		]
	if plan.is_empty(): plan = [
		[9.0, func(): _snap("01_town")],
		[9.5, func(): main.go("npc:hollis")],
		[17.0, func(): _snap("02_crier")],
		[17.5, func(): main.go("npc:wren")],
		[27.0, func(): _snap("03_townsfolk")],
		[27.5, func(): main.go("well")],
		[35.0, func(): _snap("04_well")],
		[35.5, func(): main.go("npc:gutch")],
		[45.0, func(): _snap("05_foreman")],
		[45.5, func(): main.go("npc:bram")],
		[55.0, func(): _snap("06_cook")],
		[55.5, func(): main.go("npc:ansel")],
		[70.0, func(): _snap("07_lamplighter")],
		[70.5, func(): main.go("npc:nettle")],
		[85.0, func(): _snap("08_herbalist")],
		[85.5, func(): main.go("npc:healer")],
		[105.0, func(): _snap("09_healer")],
		[105.5, func(): main.go("npc:dorran")],
		[112.0, func(): _snap("10_sparring")],
		[112.5, func(): main.go("stand")],
		[120.0, func(): _snap("11_stand")],
		[120.5, func(): main.go("npc:varga")],
		[140.0, func(): _snap("12_champion")],
		[140.5, func(): main.go("npc:odo")],
		[170.0, func(): _snap("13_contracts")],
		[170.5, func(): main.go("npc:maren")],
		[195.0, func(): _snap("14_cartographer")],
		[195.5, func(): main.go("npc:odile")],
		[215.0, func(): _snap("15_curio_keeper")],
		[215.5, func(): main.go("npc:haldor")],
		[245.0, func(): _snap("16_smith")],
		[245.5, func(): main.go("npc:merchant")],
		[248.0, func(): _snap("17_riddle")],
		[248.5, func(): main.go("npc:rosalind")],
		[285.0, func(): _snap("18_seeds")],
		[285.5, func(): main.go("life")],
		[290.0, func(): _snap("19_town_life")],
		[290.5, func(): main.screens["life"].body.get_parent().scroll_vertical = 1100],
		[292.0, func(): _snap("20_town_life_more")],
		[292.5, func(): main.close_panel(); main.go("town")],
		[300.0, func(): _snap("21_square")],
	]
	if step < plan.size() and t >= plan[step][0]:
		plan[step][1].call()
		step += 1
	return step >= plan.size() and t > plan[plan.size() - 1][0] + 1.0
