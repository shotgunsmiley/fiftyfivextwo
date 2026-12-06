extends Node3D
## Gait lab: a repeatable walk test on a ground grid, with a wall and contact markers.
##   godot --path client -- lab                     the current walk
##   godot --path client -- lab legacy=/tmp/legacy  the previous walk sheets + controller
## Each planted foot drops a bar on the ground (red = left, blue = right) where its boot
## should stay; if the boot drifts off its bar while the body passes over, the foot slides.
## Record with --write-movie /tmp/lab/f.png --fixed-fps 60.

var miner: Miner
var cam: ChaseCamera
var caption: Label
var markers: Array[Node3D] = []
var t := 0.0
var legacy_dir := ""
var ev_i := 0

const SIDE_CAM := Vector3(0, 4.2, 6.9)
# [time, action, args...]
var SCRIPT := [
	[0.0, "say", "Stationary camera · slow walk"],
	[0.0, "place", Vector3(-2.1, 0, 0), -90.0],
	[0.0, "cam_side"],
	[0.6, "go", Vector2(1, 0), 0.37],
	[2.2, "stop"],
	[2.9, "say", "Stationary camera · normal walk, stop"],
	[3.0, "go", Vector2(1, 0), 1.0],
	[3.7, "stop"],
	[4.5, "say", "Reversal from standing, then while walking"],
	[4.6, "go", Vector2(-1, 0), 1.0],
	[5.6, "go", Vector2(1, 0), 1.0],
	[6.4, "stop"],
	[7.4, "say", "Chase camera · walk, gentle turns"],
	[7.4, "place", Vector3(0, 0, 8), 0.0],
	[7.4, "cam_follow"],
	[7.8, "go", Vector2(0, -1), 1.0],
	[9.3, "go", Vector2(-0.55, -1), 1.0],
	[10.5, "go", Vector2(0.55, -1), 1.0],
	[11.7, "go", Vector2(0, -1), 1.0],
	[12.6, "say", "Chase camera · turn round toward camera"],
	[12.6, "go", Vector2(0, 1), 1.0],
	[14.1, "stop"],
	[14.9, "say", "Chase camera · walk left, stop on the other foot"],
	[14.9, "go", Vector2(-1, 0), 1.0],
	[16.3, "stop"],
	[17.4, "say", "Wall · walk into it and keep pushing, then slide along"],
	[17.4, "place", Vector3(0.6, 0, -6.0), 0.0],
	[17.4, "cam_follow"],
	[17.8, "go", Vector2(0, -1), 1.0],
	[21.0, "go", Vector2(0.6, -1), 1.0],
	[22.6, "stop"],
]
const END := 24.0

func _ready() -> void:
	for a in OS.get_cmdline_user_args():
		if a.begins_with("legacy="):
			legacy_dir = a.substr(7)
	_build_env()
	_build_ground()
	_build_wall(Vector3(0, 0, -10.2), Vector3(9, 1.4, 0.4))
	cam = ChaseCamera.new()
	cam.fov = 62
	cam.far = 300
	add_child(cam)
	cam.make_current()
	miner = Miner.new()
	add_child(miner)
	miner.setup(legacy_dir)
	miner.cam = cam
	cam.target = miner
	if legacy_dir != "":
		cam.pos_time = 0.08
	miner.planted.connect(_on_planted)
	var cl := CanvasLayer.new()
	add_child(cl)
	caption = Label.new()
	caption.position = Vector2(18, 18)
	caption.add_theme_font_size_override("font_size", 26)
	caption.add_theme_color_override("font_color", Color("2c2a30"))
	caption.add_theme_color_override("font_outline_color", Color("f2ead6"))
	caption.add_theme_constant_override("outline_size", 8)
	cl.add_child(caption)

func _process(dt: float) -> void:
	t += dt
	while ev_i < SCRIPT.size() and t >= SCRIPT[ev_i][0]:
		_do(SCRIPT[ev_i])
		ev_i += 1
	miner.tick(dt)
	cam.tick(dt)
	miner.place_card()
	if t >= END:
		get_tree().quit()

var steer_dir := Vector2.ZERO
var steer_amt := 1.0

func _do(ev: Array) -> void:
	match ev[1]:
		"say":
			caption.text = ("BEFORE · " if legacy_dir != "" else "AFTER · ") + ev[2]
		"place":
			miner.global_position = ev[2]
			miner.yaw = deg_to_rad(ev[3])
			miner.want_yaw = miner.yaw
			miner.steer(Vector2.ZERO)
			for m in markers:
				m.queue_free()
			markers.clear()
		"cam_side":
			cam.hold_at(SIDE_CAM, Vector3(0, 0.8, 0))
		"cam_follow":
			cam.follow()
		"go":
			miner.steer(ev[2].normalized(), ev[3])
		"stop":
			miner.steer(Vector2.ZERO)

func _on_planted(foot: int, at: Vector3) -> void:
	var m := MeshInstance3D.new()
	var bm := BoxMesh.new()
	bm.size = Vector3(0.55, 0.012, 0.035)
	m.mesh = bm
	var mt := StandardMaterial3D.new()
	mt.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	mt.albedo_color = Color("d0342c") if foot == 0 else Color("2f6fd6")
	m.material_override = mt
	add_child(m)
	m.global_position = Vector3(at.x, 0.012, at.z)
	m.rotation.y = miner.yaw
	markers.append(m)
	if markers.size() > 10:
		markers.pop_front().queue_free()

func _build_env() -> void:
	var we := WorldEnvironment.new()
	var e := Environment.new()
	e.background_mode = Environment.BG_COLOR
	e.background_color = Color("cfe3e6")
	e.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	e.ambient_light_color = Color("fff2d6")
	e.ambient_light_energy = 0.6
	we.environment = e
	add_child(we)
	var sun := DirectionalLight3D.new()
	sun.rotation_degrees = Vector3(-52, -30, 0)
	sun.light_energy = 1.2
	add_child(sun)

func _build_ground() -> void:
	var m := MeshInstance3D.new()
	var pm := PlaneMesh.new()
	pm.size = Vector2(80, 80)
	m.mesh = pm
	var base := StandardMaterial3D.new()
	base.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	base.albedo_color = Color(0.93, 0.89, 0.80)
	m.material_override = base
	add_child(m)
	# grid as thin strips (0.5 m, darker every 2 m) so it reads cleanly at any distance
	var fine := StandardMaterial3D.new()
	fine.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	fine.albedo_color = Color(0.74, 0.69, 0.60)
	var bold := StandardMaterial3D.new()
	bold.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	bold.albedo_color = Color(0.45, 0.39, 0.32)
	for i in range(-24, 25):
		var x := i * 0.5
		var b2 := i % 4 == 0
		_strip(Vector3(x, 0.002, -2.0), Vector3(0.035 if b2 else 0.018, 0.002, 28.0), bold if b2 else fine)
	for j in range(-28, 21):
		var z := j * 0.5
		var b3 := j % 4 == 0
		_strip(Vector3(0, 0.002, z), Vector3(24.0, 0.002, 0.035 if b3 else 0.018), bold if b3 else fine)

func _strip(p: Vector3, s: Vector3, mt: Material) -> void:
	var mi := MeshInstance3D.new()
	var bm := BoxMesh.new()
	bm.size = s
	mi.mesh = bm
	mi.material_override = mt
	mi.position = p
	add_child(mi)

func _build_wall(p: Vector3, s: Vector3) -> void:
	var sb := StaticBody3D.new()
	sb.position = p + Vector3(0, s.y / 2.0, 0)
	var cs := CollisionShape3D.new()
	var bs := BoxShape3D.new()
	bs.size = s
	cs.shape = bs
	sb.add_child(cs)
	var mi := MeshInstance3D.new()
	var bm := BoxMesh.new()
	bm.size = s
	mi.mesh = bm
	var mt := StandardMaterial3D.new()
	mt.albedo_color = Color("9b8c76")
	mi.material_override = mt
	sb.add_child(mi)
	add_child(sb)
