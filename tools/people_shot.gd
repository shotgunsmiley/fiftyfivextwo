extends SceneTree
# Dev tool (paper style phase 3): a line-up of townspeople in the current art style, to check that
# every look (men, women, roles, hair, hats, armour, tools) cuts out right as paper.
#   cd app && xvfb-run -a -s "-screen 0 720x1280x24" godot --path . --rendering-driver opengl3 \
#       --script res://../tools/people_shot.gd -- OUT_DIR [paper|classic] [seed]
const HeroScript = preload("res://scripts/hero.gd")
const Person = preload("res://scripts/paper/person.gd")
var out := "/tmp/people"
var style := "paper"
var seed := 7
var world
var t := 0.0
var step := 0
var cam: Camera3D
var folk := []


func _initialize() -> void:
	var a := OS.get_cmdline_user_args()
	if a.size() > 0: out = a[0]
	if a.size() > 1: style = a[1]
	if a.size() > 2: seed = int(a[2])
	DirAccess.make_dir_recursive_absolute(out)
	root.size = Vector2i(720, 1280)
	world = load("res://scripts/world.gd").new()
	root.add_child(world)


func _process(delta: float) -> bool:
	t += delta
	match step:
		0:
			world.show_area("town")
			world.build_hero({"body": 0, "face": 3, "top": 2}, "starter")
			world.set_art_style(style)
			step = 1
			t = 0.0
		1:
			if t < 1.0:
				return false
			var rng := RandomNumberGenerator.new()
			rng.seed = seed
			var looks := []
			for i in 12:
				looks.append(HeroScript.random_look(rng))
			looks[0] = HeroScript.role_look(looks[0], "guard")
			looks[1] = HeroScript.role_look(looks[1], "traveler")
			looks[2] = HeroScript.role_look(looks[2], "rogue")
			looks[3]["body"] = 1
			looks[3]["legs"] = 1
			looks[3]["top"] = 3
			var base := Vector3(-3.0, 0, 9.0)
			for i in looks.size():
				var p = Person.make()
				world.add_child(p)
				p.build(looks[i], ["starter", "iron", "crystal", "void"][i % 4])
				if looks[i].has("tool"):
					p.set_tool(str(looks[i]["tool"]))
				p.position = base + Vector3((i % 6) * 1.2, 0, -(i / 6) * 1.6)
				p.rotation.y = PI if i % 3 else PI * 0.75
				folk.append(p)
			cam = Camera3D.new()
			cam.fov = 40
			world.add_child(cam)
			cam.position = Vector3(0.0, 2.2, 15.5)
			cam.look_at(Vector3(0.0, 1.0, 8.2))
			cam.current = true
			step = 2
			t = 0.0
		2:
			if t < 1.0:
				return false
			root.get_texture().get_image().save_png("%s/lineup_%s.png" % [out, style])
			for p in folk:
				p.rotation.y += PI * 0.5
			step = 3
			t = 0.0
		3:
			if t < 0.6:
				return false
			root.get_texture().get_image().save_png("%s/lineup_%s_side.png" % [out, style])
			cam.current = false
			world.camera.current = true
			step = 4
			t = 0.0
		4:
			if t < 1.5:
				return false
			root.get_texture().get_image().save_png("%s/town_%s.png" % [out, style])
			quit()
	return false
