extends SceneTree
# Dev tool (1.6 characters): studio shots of characters, no server or town needed.
#   cd app && xvfb-run -a -s "-screen 0 1280x720x24" godot --path . --rendering-driver opengl3 \
#     --script res://../tools/char_shot.gd -- OUT_DIR [mode] [debug]
# mode "lineup" (default): six looks side by side, front and back. "face": head close-ups.
# "turn": one look from 8 angles. "anim": walk/run/idle frames. debug: shader debug view (0 off).
const HeroScript = preload("res://scripts/hero.gd")
const KIT = preload("res://scripts/char_kit.gd")

var out := "/tmp/chars"
var mode := "lineup"
var dbg := 0
var heroes := []
var cam: Camera3D
var frame := 0
var shots := []

const LOOKS := [
	{"body": 0, "skin": 1, "hair_style": 0, "hair_color": 0, "shirt": 0, "pants": 1, "accent": 2, "face": 3, "top": 2, "legs": 0},
	{"body": 0, "skin": 3, "hair_style": 4, "hair_color": 1, "shirt": 3, "pants": 0, "accent": 1, "face": 0, "top": 1, "legs": 0},
	{"body": 0, "skin": 0, "hair_style": 1, "hair_color": 2, "shirt": 9, "pants": 2, "accent": 0, "face": 5, "top": 0, "legs": 0},
	{"body": 1, "skin": 0, "hair_style": 6, "hair_color": 3, "shirt": 9, "pants": 3, "accent": 3, "face": 0, "top": 3, "legs": 1},
	{"body": 1, "skin": 2, "hair_style": 1, "hair_color": 0, "shirt": 1, "pants": 2, "accent": 1, "face": 1, "top": 1, "legs": 0},
	{"body": 1, "skin": 4, "hair_style": 7, "hair_color": 1, "shirt": 4, "pants": 1, "accent": 0, "face": 0, "top": 0, "legs": 1},
]


func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	if args.size() > 0:
		out = args[0]
	if args.size() > 1:
		mode = args[1]
	if args.size() > 2:
		dbg = int(args[2])
	DirAccess.make_dir_recursive_absolute(out)
	root.size = Vector2i(1280, 720)
	var env := Environment.new()
	env.background_mode = Environment.BG_COLOR
	env.background_color = Color("#5d6b78")
	env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.ambient_light_color = Color("#d8d2bc")
	env.ambient_light_energy = 1.15
	var we := WorldEnvironment.new()
	we.environment = env
	root.add_child(we)
	var sun := DirectionalLight3D.new()
	sun.rotation_degrees = Vector3(-50, -30, 0)
	sun.light_color = Color("#fff0d6")
	sun.light_energy = 1.0
	root.add_child(sun)
	var g := MeshInstance3D.new()
	var pm := PlaneMesh.new()
	pm.size = Vector2(40, 40)
	g.mesh = pm
	var gm := StandardMaterial3D.new()
	gm.albedo_color = Color("#6f6a5c")
	g.material_override = gm
	root.add_child(g)
	cam = Camera3D.new()
	root.add_child(cam)
	cam.current = true
	var looks := LOOKS
	if mode == "turn" or mode == "anim" or mode == "gear":
		looks = [LOOKS[0]]
	if mode == "gear":
		looks = [LOOKS[0].duplicate(), LOOKS[4].duplicate()]
		looks[0]["gear"] = ["pauldrons", "breastplate", "vambraces", "greaves", "helm"]
		looks[1]["gear"] = ["pauldrons", "vambraces"]
	if mode == "wear":
		looks = [LOOKS[0], LOOKS[1], LOOKS[2], LOOKS[3], LOOKS[4], LOOKS[5]]
	for i in range(looks.size()):
		var h = HeroScript.new()
		root.add_child(h)
		h.build(looks[i], "iron")
		if mode == "wear":
			h.set_wear(_wear_set(i % 3))
		h.position = Vector3((i - (looks.size() - 1) * 0.5) * 0.95, 0, 0)
		heroes.append(h)
		if dbg:
			h._look_mat.set_shader_parameter("debug", dbg)
	match mode:
		"lineup", "gear", "wear":
			var w := looks.size() * 0.95
			shots = [["front", Vector3(0, 1.0, -0.6 - w * 1.05), Vector3(0, 0.95, 0), 0.0],
				["back", Vector3(0, 1.0, 0.6 + w * 1.05), Vector3(0, 0.95, 0), 0.0],
				["three_q", Vector3(-w * 0.75, 1.3, -w * 0.75), Vector3(0, 0.95, 0), 0.0]]
		"face":
			shots = []
			for i in range(heroes.size()):
				var x: float = heroes[i].position.x
				shots.append(["face%d" % i, Vector3(x - 0.22, 1.76, -0.78), Vector3(x, 1.7, 0), 0.0])
		"profile":
			shots = []
			for i in range(heroes.size()):
				var x: float = heroes[i].position.x
				shots.append(["prof%d" % i, Vector3(x + 0.8, 1.68, -0.05), Vector3(x, 1.66, 0), 0.0])
		"turn":
			for k in range(8):
				var a := k * TAU / 8.0
				shots.append(["turn%d" % k, Vector3(sin(a) * -2.6, 1.15, -cos(a) * 2.6), Vector3(0, 0.95, 0), 0.0])
		"anim":
			for k in range(8):
				shots.append(["walk%d" % k, Vector3(-2.4, 1.1, -1.2), Vector3(0, 0.95, 0), 0.0])
			for k in range(8):
				shots.append(["run%d" % k, Vector3(-2.4, 1.1, -1.2), Vector3(0, 0.95, 0), 0.0])


func _process(delta: float) -> bool:
	frame += 1
	if frame < 4:
		return false
	var k := frame - 4
	@warning_ignore("integer_division")
	var i := k / 3
	if i >= shots.size():
		quit()
		return true
	var s: Array = shots[i]
	if k % 3 == 0:
		cam.fov = 40.0 if mode != "face" and mode != "profile" else 28.0
		if mode == "lineup" or mode == "gear" or mode == "wear":
			cam.fov = 34.0
		cam.look_at_from_position(s[1], s[2], Vector3.UP)
		if mode == "anim":
			var h = heroes[0]
			var run := str(s[0]).begins_with("run")
			h.set_walking(true, 5.0 if run else 2.0)
			var C: Dictionary = h.RUN if run else h.WALK
			var cycle: float = float(C["stride"]) / (5.0 if run else 2.0)
			h.walk_t = (int(str(s[0]).right(1)) / 8.0) * cycle
			h._animate(0.0001)
			KIT.sync(h.skel, h.parts, h, h._bone_idx)
	if k % 3 == 2:
		var img := root.get_texture().get_image()
		img.save_png("%s/%s.png" % [out, s[0]])
	return false


# wardrobe pieces from the built-in kit (no server needed): hats, capes, neck, body, waist, hands, feet
func _wear_set(k: int) -> Array:
	var sets := [
		[["head", "cos_head_hardhat", true], ["torso", "cos_back_commit7", false], ["torso", "cos_neck_emberstone", false]],
		[["head", "cos_head_hornback", true], ["torso", "cos_body_scaleweave_%s", false], ["pelvis", "cos_waist_prospector", false],
			["forearm_l", "cos_hands_ember_l", false], ["forearm_r", "cos_hands_ember_r", false], ["shin_l", "cos_feet_fur_l", false], ["shin_r", "cos_feet_fur_r", false]],
		[["head", "cos_head_duneleaf", false], ["torso", "cos_body_brigandine_%s", false], ["torso", "cos_back_shroud", false]],
	]
	var out := []
	for e in sets[k]:
		var kit := {}
		for b in ["m", "f"]:
			var model: String = str(e[1]) % b if str(e[1]).contains("%s") else str(e[1])
			kit[b] = [[e[0], model]]
		out.append({"kit": kit, "hides_hair": e[2]})
	return out
