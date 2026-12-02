extends SceneTree
# Dev tool (paper style prototype): smoke test with no server. Switches the art style back and
# forth in the town, walks, swings, sits, cheers, fishes at the lake, then runs the crowd test.
#   cd app && xvfb-run -a -s "-screen 0 720x1280x24" godot --path . --rendering-driver opengl3 --script res://../tools/paper_test.gd [-- bench]
var world
var t := 0.0
var stage := 0
var bench := false
var fails := 0


func _initialize() -> void:
	bench = "bench" in OS.get_cmdline_user_args()
	root.size = Vector2i(720, 1280)
	world = load("res://scripts/world.gd").new()
	root.add_child(world)


func check(ok: bool, what: String) -> void:
	print(("PASS " if ok else "FAIL ") + what)
	if not ok:
		fails += 1


func _process(delta: float) -> bool:
	t += delta
	match stage:
		0:
			world.show_area("town")
			world.build_hero({"body": 0}, "starter")
			stage = 1
			t = 0.0
		1:
			if t < 0.5:
				return false
			world.set_art_style("paper")
			check(world.hero.has_method("_paper_update"), "hero is paper after switching")
			check(world.hero.parts.has("pickaxe") and world.hero.parts.has("arm_r"), "body hooks kept (pickaxe, arm_r)")
			world.walk_to_point(Vector3(3, 0, 3))
			stage = 2
			t = 0.0
		2:
			if t < 2.5:
				return false
			check(world.hero.position.distance_to(Vector3(3, 0, 3)) < 1.0, "paper hero walked to the tap")
			world.hero.swing()
			stage = 3
			t = 0.0
		3:
			if t < 0.8:
				return false
			world.hero.cheer()
			world.hero.emote("wave")
			stage = 4
			t = 0.0
		4:
			if t < 1.5:
				return false
			world.hero.sit(true, 0.5)
			world.hero.sit(false)
			world.show_area("lake")
			stage = 5
			t = 0.0
		5:
			if t < 1.0:
				return false
			world.cast_line()
			stage = 6
			t = 0.0
		6:
			if t < 1.0:
				return false
			world.reel(true)
			world.show_area("town")
			world.set_art_style("classic")
			check(not world.hero.has_method("_paper_update"), "hero is classic after switching back")
			check(world.hero.parts.has("torso"), "classic body rebuilt")
			world.set_art_style("paper")
			stage = 7
			t = 0.0
		7:
			if t < 1.0:
				return false
			check(world.hero.paper != null and world.hero.pmesh.mesh != null, "paper mesh present")
			if not bench:
				print("DONE fails=%d" % fails)
				return true
			var b = load("res://scripts/paper/paper_bench.gd").new()
			root.add_child(b)
			b.start(world)
			stage = 8
		8:
			if t > 60.0:
				print("DONE fails=%d" % fails)
				return true
	return false
