extends SceneTree
# Dev tool: the hero fishing at the Underground Lake, to check the rod sits in the hand and the line
# leaves its tip (paper and classic).
#   cd app && xvfb-run -a -s "-screen 0 720x1280x24" godot --path . --rendering-driver opengl3 \
#       --script res://../tools/fishing_shot.gd -- OUT_DIR [paper|classic]
var out := "/tmp/fishing"
var style := "paper"
var world
var t := 0.0
var step := 0


func _initialize() -> void:
	var a := OS.get_cmdline_user_args()
	if a.size() > 0: out = a[0]
	if a.size() > 1: style = a[1]
	DirAccess.make_dir_recursive_absolute(out)
	root.size = Vector2i(720, 1280)
	world = load("res://scripts/world.gd").new()
	root.add_child(world)


func _shot(name: String) -> void:
	root.get_texture().get_image().save_png("%s/%s_%s.png" % [out, name, style])


func _cam(yaw: float) -> void:
	world.cam_yaw = deg_to_rad(yaw)
	world.cam_pitch = deg_to_rad(28.0)
	world.cam_zoom = 3.8
	world._snap_camera()
	world.hero._process(0.0)


func _process(delta: float) -> bool:
	t += delta
	match step:
		0:
			world.build_hero({"body": 0, "face": 3, "top": 2}, "void")
			world.set_art_style(style)
			world.show_area("lake")
			step = 1
			t = 0.0
		1:
			if t < 1.5:
				return false
			_cam(180.0)
			_shot("hold")
			world.cast_line()
			step = 2
			t = 0.0
		2:
			if t < 1.2:
				return false
			_shot("cast")
			_cam(250.0)
			_shot("side")
			_cam(180.0)
			print("tool=", world.hero.tool, " tip=", world._rod_tip(), " hero=", world.hero.position)
			world.reel(true)
			step = 3
			t = 0.0
		3:
			if t < 1.0:
				return false
			world.show_area("town")
			step = 4
			t = 0.0
		4:
			if t < 0.5:
				return false
			print("after leaving: tool=", world.hero.tool)
			_shot("town")
			quit()
	return false
