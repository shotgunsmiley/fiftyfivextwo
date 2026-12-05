extends Node3D
# Direction preview: 3D town, 2D billboard miner, third-person chase camera.
# Run: godot --path client -- A   (or B).  Add "capture" to save PNGs and quit.

var variant := "A"
var capture := false
var mats := {}
var rng := RandomNumberGenerator.new()

var miner: Node3D
var sprite: Sprite3D
var pick_pivot: Node3D
var cam: Camera3D
var textures := {}
var heading := Vector2(0, -1)   # x,z direction the miner faces
var pos := Vector3(0, 0, 18)
var walk_t := 0.0
var swing := 0.0
var swing_on := false

# per-variant route (x,z waypoints) and rock position
var route: Array = []
var rock_pos := Vector3.ZERO

const PS := 1.75 / 512.0

func _ready() -> void:
	for a in OS.get_cmdline_user_args():
		if a == "A" or a == "B":
			variant = a
		if a == "capture":
			capture = true
	rng.seed = 55 if variant == "A" else 52
	for n in ["front", "side", "back"]:
		textures[n] = load("res://assets/miner/%s.png" % n)
	_build_env()
	if variant == "A":
		_build_a()
	else:
		_build_b()
	_build_miner()
	_build_hud()
	if capture:
		_run_capture()
	else:
		set_process(true)

# ---------- helpers ----------
func mat(c: Color, emit := false) -> StandardMaterial3D:
	var key := str(c) + str(emit)
	if mats.has(key):
		return mats[key]
	var m := StandardMaterial3D.new()
	m.albedo_color = c
	m.diffuse_mode = BaseMaterial3D.DIFFUSE_TOON
	m.specular_mode = BaseMaterial3D.SPECULAR_DISABLED
	m.roughness = 1.0
	if emit:
		m.emission_enabled = true
		m.emission = c
		m.emission_energy_multiplier = 1.4
	mats[key] = m
	return m

func box(p: Vector3, s: Vector3, c: Color, rot := Vector3.ZERO, emit := false) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	var bm := BoxMesh.new()
	bm.size = s
	mi.mesh = bm
	mi.material_override = mat(c, emit)
	mi.position = p
	mi.rotation_degrees = rot
	add_child(mi)
	return mi

func cyl(p: Vector3, r: float, h: float, c: Color, emit := false, top_r := -1.0) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	var cm := CylinderMesh.new()
	cm.top_radius = r if top_r < 0 else top_r
	cm.bottom_radius = r
	cm.height = h
	cm.radial_segments = 14
	mi.mesh = cm
	mi.material_override = mat(c, emit)
	mi.position = p + Vector3(0, h / 2.0, 0)
	add_child(mi)
	return mi

func ball(p: Vector3, r: float, c: Color, squash := 1.0) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	var sm := SphereMesh.new()
	sm.radius = r
	sm.height = r * 2.0 * squash
	sm.radial_segments = 14
	sm.rings = 8
	mi.mesh = sm
	mi.material_override = mat(c)
	mi.position = p
	add_child(mi)
	return mi

func lerp_col(a: Color, b: Color) -> Color:
	return a.lerp(b, rng.randf())

# ---------- environment ----------
func _build_env() -> void:
	var we := WorldEnvironment.new()
	we.name = "WorldEnvironment"
	var e := Environment.new()
	e.background_mode = Environment.BG_COLOR
	e.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	e.fog_enabled = true
	e.fog_density = 0.012
	if variant == "A":
		e.background_color = Color("9fd3e8")
		e.ambient_light_color = Color("fff2d6")
		e.ambient_light_energy = 0.55
		e.fog_light_color = Color("cfe3e6")
		e.fog_density = 0.004
	else:
		e.background_color = Color("2b2250")
		e.ambient_light_color = Color("6a63a8")
		e.ambient_light_energy = 0.9
		e.fog_light_color = Color("3d3270")
		e.fog_density = 0.020
	we.environment = e
	add_child(we)
	var sun := DirectionalLight3D.new()
	sun.rotation_degrees = Vector3(-52, -30, 0) if variant == "A" else Vector3(-40, 40, 0)
	sun.light_color = Color("fff0cf") if variant == "A" else Color("9aa5ff")
	sun.light_energy = 1.35 if variant == "A" else 0.8
	add_child(sun)
	cam = Camera3D.new()
	cam.fov = 76
	cam.far = 400
	add_child(cam)
	cam.make_current()

# ---------- Direction A: cross plaza, sunny (matches Gage's village concept) ----------
func cobble_mat(tint: Color, scale := 0.5) -> StandardMaterial3D:
	var key := "cobble" + str(tint)
	if mats.has(key):
		return mats[key]
	var img := Image.create(128, 128, false, Image.FORMAT_RGB8)
	var r := RandomNumberGenerator.new()
	r.seed = 7
	img.fill(tint.darkened(0.35))
	for row in 4:
		for col in 4:
			var off := 16 if row % 2 == 1 else 0
			var c := tint.lightened(r.randf_range(-0.07, 0.07))
			var x0 := col * 32 + off
			for x in range(x0 + 2, x0 + 30):
				for y in range(row * 32 + 2, row * 32 + 30):
					img.set_pixel(x % 128, y, c)
	var m := StandardMaterial3D.new()
	m.albedo_texture = ImageTexture.create_from_image(img)
	m.uv1_triplanar = true
	m.uv1_world_triplanar = true
	m.uv1_scale = Vector3(scale, scale, scale)
	m.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
	m.diffuse_mode = BaseMaterial3D.DIFFUSE_TOON
	m.specular_mode = BaseMaterial3D.SPECULAR_DISABLED
	mats[key] = m
	return m

func slab(p: Vector3, size: Vector3, tint: Color) -> void:
	var mi := box(p, size, tint)
	mi.material_override = cobble_mat(tint)

func _build_a() -> void:
	route = [Vector2(0, 18), Vector2(0, -9), Vector2(2.1, -10.9)]
	rock_pos = Vector3(3.5, 0, -11.2)
	var grass := Color("86a83e")
	var sand := Color("d9b266")
	var stone := Color("b2a78f")
	box(Vector3(0, -0.25, -4), Vector3(140, 0.5, 140), grass)
	for i in 22:
		var px := rng.randf_range(-20, 20)
		if absf(px) < 6:
			continue
		box(Vector3(px, -0.02, rng.randf_range(-30, 42)), Vector3(rng.randf_range(5, 11), 0.06, rng.randf_range(4, 9)), sand.lightened(rng.randf_range(-0.06, 0.04)), Vector3(0, rng.randf_range(0, 90), 0))
	# stone spine avenue + east/west cross road + plaza
	slab(Vector3(0, 0.03, 4), Vector3(4.2, 0.1, 80), stone)
	slab(Vector3(0, 0.04, 0), Vector3(54, 0.1, 4.2), stone)
	var plaza := cyl(Vector3(0, 0.0, 0), 6.4, 0.12, stone)
	plaza.material_override = cobble_mat(stone.lightened(0.05))
	cyl(Vector3(0, 0.12, 0), 3.0, 0.03, Color("d8c9a6"))
	cyl(Vector3(0, 0.15, 0), 2.4, 0.03, Color("b99a62"))
	for ang in [0, 90]:
		var st := box(Vector3(0, 0.19, 0), Vector3(0.45, 0.03, 6.0), Color("cfae6a"), Vector3(0, ang + 45, 0))
	for ang in [0, 90]:
		box(Vector3(0, 0.2, 0), Vector3(0.9, 0.03, 4.2), Color("e2cf9d"), Vector3(0, ang, 0))
	# empty paved plots in the plaza corners, as on the concept
	for sx in [-1, 1]:
		for sz in [-1, 1]:
			slab(Vector3(sx * 12.5, 0.05, sz * 8.5), Vector3(6.0, 0.1, 4.6), Color("b9ad98"))
	# market stalls ringed around the plaza
	var awn = [Color("c0463b"), Color("3b78b0"), Color("e0b23a"), Color("4c9a5a")]
	var spots = [Vector3(-5.6, 0, -4.2), Vector3(5.6, 0, -4.2), Vector3(-5.6, 0, 4.4), Vector3(5.6, 0, 4.4), Vector3(-9.5, 0, -2.6), Vector3(9.5, 0, -2.6), Vector3(-4.6, 0, 11.0), Vector3(4.6, 0, 11.0)]
	for i in spots.size():
		_stall(spots[i], awn[i % 4], -1 if spots[i].x < 0 else 1)
	# bunting strings across the avenue (festival feel from the concept)
	for bz in [7.0]:
		_bunting(Vector3(-7.5, 0, bz), Vector3(7.5, 0, bz))
	# colosseum, sunken, at the bottom of the spine
	_colosseum(Vector3(0, 0, 50), Color("c9bfa8"))
	# cliffs hugging the valley
	_cliffs(Color("8e7d68"), Color("66594a"), 17.0, 26.0, -62, 55)
	# mine citadel
	var rockc := Color("7a6c58")
	box(Vector3(0, 10, -41), Vector3(36, 20, 12), rockc)
	box(Vector3(-14, 13, -36), Vector3(8, 26, 8), rockc.lightened(0.06))
	box(Vector3(14, 13, -36), Vector3(8, 26, 8), rockc.lightened(0.06))
	for i in 9:
		box(Vector3(-17 + i * 4.25, 20.8, -34.8), Vector3(2.2, 1.8, 2.0), rockc.lightened(0.12))
	for sx in [-14, 14]:
		for k in 4:
			box(Vector3(sx - 3.0 + k * 2.0, 27.0, -36), Vector3(1.4, 1.6, 1.4), rockc.lightened(0.14))
	for i in 7:
		box(Vector3(-12 + i * 4.0, 9, -34.9), Vector3(1.0, 18, 0.6), rockc.darkened(0.12))
	_mine_gate(Vector3(0, 0, -34.9), Color("6a4a2c"))
	# lookout scaffold tower, left of the gate
	for dx in [-1.2, 1.2]:
		for dz in [-1.2, 1.2]:
			box(Vector3(-7.5 + dx, 4.5, -33.0 + dz), Vector3(0.25, 9, 0.25), Color("6a4a2c"))
	for h in [3.0, 6.0, 9.0]:
		box(Vector3(-7.5, h, -33.0), Vector3(2.8, 0.22, 2.8), Color("8a6238"))
	# glowing veins (small, set into the rock)
	for v in [Vector3(-10, 8, -34.7), Vector3(9, 10, -34.7), Vector3(-4, 14, -34.7), Vector3(12, 15, -34.7)]:
		box(v, Vector3(0.28, 1.6, 0.2), Color("ff9b3a") if v.x < 0 else Color("56c8ff"), Vector3(0, 0, 16), true)
	# trees on the grass between road and cliffs
	for i in 34:
		var tx := rng.randf_range(-17, 17)
		if absf(tx) < 4.2:
			continue
		var tz := rng.randf_range(-28, 40)
		if absf(tz) < 4.2 or (tx > 2.0 and tx < 12.0 and tz < -9.0 and tz > -22.0):
			continue
		_tree(Vector3(tx, 0, tz), Color("5f8f36"))
	# way out: stone gate across the east road, branching off the avenue
	slab(Vector3(9.5, 0.04, -19.0), Vector3(16, 0.1, 3.6), stone)
	_exit_gate(Vector3(3.7, 0, -19.0), Color("d6cab0"), Color("3b78b0"))
	_rock(rock_pos, Color("8c8378"))
	_lanterns_line(Color("ffd89a"), false)

func _bunting(a: Vector3, b: Vector3) -> void:
	for p in [a, b]:
		cyl(p, 0.09, 3.6, Color("5e3d22"))
	var cols = [Color("c0463b"), Color("e0b23a"), Color("3b78b0"), Color("f2ead6"), Color("4c9a5a")]
	var n := 16
	for i in n:
		var t := float(i) / (n - 1)
		var x := lerpf(a.x, b.x, t)
		var y := 3.4 - sin(t * PI) * 0.55
		box(Vector3(x, y, a.z), Vector3(0.22, 0.24, 0.04), cols[i % cols.size()], Vector3(0, 0, 45))

# ---------- Direction B: vertical spine, dusk canyon ----------
func _build_b() -> void:
	route = [Vector2(0, 18), Vector2(0, -15), Vector2(-0.2, -19.2)]
	rock_pos = Vector3(2.6, 0, -20.6)
	var ground := Color("4a4568")
	var stone := Color("807a9c")
	box(Vector3(0, -0.25, -10), Vector3(120, 0.5, 160), Color("2f2b4a"))
	# one long straight spine, widening in tiers
	box(Vector3(0, 0.03, -12), Vector3(7, 0.1, 82), stone)
	for i in 14:
		box(Vector3(0, 0.1, 24 - i * 6.5), Vector3(7, 0.04, 0.16), Color("5d5880"))
	# colosseum arena at south end
	_colosseum(Vector3(0, 0, 48), Color("8a84a8"))
	# canyon walls close in on both sides
	for side in [-1, 1]:
		for i in 22:
			var z = 36.0 - i * 4.6
			var h = rng.randf_range(9, 17) + (i * 0.6)
			box(Vector3(side * (7.2 + rng.randf_range(0, 1.2)), h / 2.0, z), Vector3(rng.randf_range(3, 5), h, 5.2), lerp_col(Color("57517a"), Color("6e6893")), Vector3(0, rng.randf_range(-8, 8), rng.randf_range(-3, 3)))
		for i in 12:
			var z2 = 34.0 - i * 8.0
			var h2 = rng.randf_range(20, 32)
			box(Vector3(side * rng.randf_range(10, 14), h2 / 2.0, z2), Vector3(rng.randf_range(5, 8), h2, 8), lerp_col(Color("4a4570"), Color("5f5a86")), Vector3(0, rng.randf_range(-20, 20), 0))
	# stalls tucked into alcoves along the spine, alternating sides
	var awn = [Color("e07a2e"), Color("8a4fc0"), Color("d6445f"), Color("3aa6a0")]
	for i in 6:
		var side = -1 if i % 2 == 0 else 1
		_stall(Vector3(side * 4.3, 0, 12 - i * 5.0), awn[i % 4], side)
	# mine: end of the spine, glowing forge mouth
	box(Vector3(0, 14, -46), Vector3(28, 28, 8), Color("4b4670"))
	box(Vector3(0, 28, -44), Vector3(34, 8, 8), Color("423d66"))
	_mine_gate(Vector3(0, 0, -41.8), Color("3a2a1f"))
	box(Vector3(0, 2.2, -41.6), Vector3(3.2, 4.2, 0.3), Color("ff8a2a"), Vector3.ZERO, true)
	var glow := OmniLight3D.new()
	glow.position = Vector3(0, 3.5, -39)
	glow.light_color = Color("ff8a2a")
	glow.omni_range = 22
	glow.light_energy = 2.2
	add_child(glow)
	for p in [Vector3(-8, 10, -41.4), Vector3(8, 14, -41.4)]:
		box(p, Vector3(0.5, 3.4, 0.3), Color("ff9b3a") if p.x < 0 else Color("56c8ff"), Vector3(0, 0, 14), true)
	# lantern posts down both sides
	_lanterns_line(Color("ffb454"), true)
	# exit: lit arch in the left canyon wall
	_exit_gate(Vector3(-5.4, 0, -30.0), Color("8a84a8"), Color("57d68d"), true)
	_rock(rock_pos, Color("6a6585"))
	for i in 8:
		_tree(Vector3(rng.randf_range(-5, 5) * 0 + (4.6 if i % 2 == 0 else -4.6), 0, 20 - i * 6.0), Color("3f5a56"), true)

# ---------- building blocks ----------
func _stall(p: Vector3, awn: Color, side: int) -> void:
	colliders.append(Vector3(p.x, p.z, 1.9))
	box(p + Vector3(0, 0.55, 0), Vector3(2.4, 1.1, 1.5), Color("8a5a34"))
	box(p + Vector3(0, 0.12, 0), Vector3(2.8, 0.1, 1.9), Color("5e3d22"))
	for dx in [-1.1, 1.1]:
		box(p + Vector3(dx, 1.4, side * 0.0 - 0.6), Vector3(0.12, 2.8, 0.12), Color("5e3d22"))
		box(p + Vector3(dx, 1.0, 0.7), Vector3(0.12, 2.0, 0.12), Color("5e3d22"))
	var roof := box(p + Vector3(0, 2.7, 0.05), Vector3(2.9, 0.12, 2.0), awn, Vector3(14, 0, 0))
	box(p + Vector3(0, 2.45, 0.78), Vector3(2.9, 0.4, 0.1), awn.lightened(0.35))
	box(p + Vector3(-0.5, 1.25, 0), Vector3(0.5, 0.35, 0.4), Color("d9a441"))
	box(p + Vector3(0.6, 1.2, 0.1), Vector3(0.4, 0.28, 0.4), Color("b04b3a"))

func _tree(p: Vector3, leaf: Color, dark := false) -> void:
	cyl(p, 0.18, 1.5, Color("5e3d22") if not dark else Color("2e2a40"))
	var s := rng.randf_range(1.0, 1.6)
	ball(p + Vector3(0, 2.2 * s, 0), 1.1 * s, leaf.lightened(rng.randf_range(-0.05, 0.1)), 1.1)
	ball(p + Vector3(0.4, 1.7 * s, 0.2), 0.8 * s, leaf, 1.0)

func _rock(p: Vector3, base: Color) -> void:
	colliders.append(Vector3(p.x, p.z, 1.5))
	var r := Node3D.new()
	r.position = p
	add_child(r)
	var parts = [
		[Vector3(0, 0.6, 0), Vector3(1.9, 1.3, 1.6), Vector3(0, 20, 0)],
		[Vector3(-0.5, 0.35, 0.4), Vector3(1.0, 0.7, 1.0), Vector3(0, 55, 0)],
		[Vector3(0.5, 1.0, -0.2), Vector3(1.1, 0.8, 1.0), Vector3(10, -15, 8)],
	]
	for pt in parts:
		var m := MeshInstance3D.new()
		var bm := BoxMesh.new()
		bm.size = pt[1]
		m.mesh = bm
		m.material_override = mat(base.lightened(rng.randf_range(-0.05, 0.08)))
		m.position = pt[0]
		m.rotation_degrees = pt[2]
		r.add_child(m)
	# ore flecks make it mineable
	for q in [Vector3(0.2, 1.1, 0.85), Vector3(-0.6, 0.55, 0.9), Vector3(0.8, 0.8, 0.7)]:
		var f := MeshInstance3D.new()
		var fm := BoxMesh.new()
		fm.size = Vector3(0.28, 0.28, 0.2)
		f.mesh = fm
		f.material_override = mat(Color("ffb64a"), true)
		f.position = q
		f.rotation_degrees = Vector3(20, 30, 15)
		r.add_child(f)

func _mine_gate(p: Vector3, wood: Color) -> void:
	box(p + Vector3(0, 2.0, 0.0), Vector3(4.2, 4.0, 0.6), Color("1a1512"))
	box(p + Vector3(-2.3, 2.3, 0.2), Vector3(0.5, 4.6, 0.6), wood)
	box(p + Vector3(2.3, 2.3, 0.2), Vector3(0.5, 4.6, 0.6), wood)
	box(p + Vector3(0, 4.7, 0.2), Vector3(5.4, 0.6, 0.7), wood)
	# stair run up to the gate
	for i in 4:
		box(p + Vector3(0, 0.1 + i * 0.12, 5.0 - i * 1.0), Vector3(5.0, 0.2, 1.0), Color("b9ad97") if variant == "A" else Color("807a9c"))

func _exit_gate(p: Vector3, stone: Color, accent: Color, in_wall := false) -> void:
	box(p + Vector3(0, 1.8, -1.6), Vector3(0.9, 3.6, 0.9), stone)
	box(p + Vector3(0, 1.8, 1.6), Vector3(0.9, 3.6, 0.9), stone)
	box(p + Vector3(0, 3.85, 0), Vector3(1.1, 0.8, 4.4), stone)
	box(p + Vector3(0, 3.0, 0), Vector3(0.3, 0.6, 2.2), accent, Vector3.ZERO, true)
	# EXIT sign board
	box(p + Vector3(0, 4.7, 0), Vector3(2.6, 0.8, 0.15), accent.darkened(0.25), Vector3.ZERO, true)
	var lbl := Label3D.new()
	lbl.text = "WAY OUT"
	lbl.font_size = 64
	lbl.pixel_size = 0.010
	lbl.modulate = Color("fff6dc")
	lbl.outline_size = 12
	lbl.position = p + Vector3(0, 4.7, 0.12)
	add_child(lbl)

func _colosseum(p: Vector3, c: Color) -> void:
	cyl(p + Vector3(0, -0.5, 0), 11.5, 0.6, Color("d9b878") if variant == "A" else Color("5d5880"))
	var n := 30
	for i in n:
		var a := TAU * i / n
		var q := p + Vector3(cos(a) * 12.5, 0, sin(a) * 12.5)
		for t in 3:
			var b := box(q + Vector3(cos(a), 0, sin(a)) * t * 0.95 + Vector3(0, 0.6 + t * 0.9, 0), Vector3(1.9, 1.2 + t * 1.8, 1.6), c.darkened(t * 0.06), Vector3(0, -rad_to_deg(a), 0))

func _cliffs(c1: Color, c2: Color, inner: float, outer: float, z0: float, z1: float) -> void:
	for side in [-1, 1]:
		for i in 26:
			var z = lerp(z0, z1, i / 25.0)
			var h = rng.randf_range(6, 14)
			var x = side * (inner + rng.randf_range(0, 9))
			if z > 36:
				x = side * (inner + 8 + rng.randf_range(0, 6))
			box(Vector3(x, h / 2.0, z), Vector3(rng.randf_range(5, 9), h, rng.randf_range(5, 8)), lerp_col(c1, c2), Vector3(rng.randf_range(-6, 6), rng.randf_range(0, 90), rng.randf_range(-5, 5)))
		for i in 10:
			var z2 = lerp(z0, 10.0, i / 9.0)
			var h2 = rng.randf_range(16, 28)
			box(Vector3(side * (outer + rng.randf_range(2, 10)), h2 / 2.0, z2), Vector3(rng.randf_range(8, 12), h2, rng.randf_range(8, 12)), lerp_col(c2, c1), Vector3(0, rng.randf_range(0, 90), 0))

func _lanterns_line(glow: Color, tall: bool) -> void:
	var xs := [-3.6, 3.6] if tall else [-3.2, 3.2]
	var count := 0
	for i in 9:
		var z = 22.0 - i * 6.5
		if not tall and (absf(z) < 8.0 or (z < -3.0 and z > -15.0)):
			continue
		for x in xs:
			cyl(Vector3(x, 0, z), 0.07, 3.0 if tall else 2.0, Color("2b2230"))
			box(Vector3(x, 3.1 if tall else 2.1, z), Vector3(0.24, 0.32, 0.24), glow, Vector3.ZERO, true)
			if tall and count < 4 and i in [1, 3, 5, 7] and x < 0:
				var l := OmniLight3D.new()
				l.position = Vector3(x, 3.2, z)
				l.light_color = glow
				l.omni_range = 9
				l.light_energy = 1.6
				add_child(l)
				count += 1

# ---------- miner (2D billboard in 3D world) ----------
const SPEED := 4.2
const STRIDE := 1.15          # metres per bob cycle: feet never slide
var input_vec := Vector2.ZERO
var cur_view := "back"
var cur_flip := false
var sprite2: Sprite3D
var fade := 1.0               # 0..1 crossfade progress between views
var joy_id := -1
var joy_origin := Vector2.ZERO
var joy_pos := Vector2.ZERO
var colliders: Array = []
var stride_t := 0.0
var joy_draw: Control

func _make_sprite() -> Sprite3D:
	var sp := Sprite3D.new()
	sp.pixel_size = PS
	sp.billboard = BaseMaterial3D.BILLBOARD_FIXED_Y
	sp.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
	sp.shaded = false
	sp.double_sided = true
	sp.transparent = true
	sp.alpha_cut = SpriteBase3D.ALPHA_CUT_DISABLED
	sp.texture = textures["back"]
	sp.offset = Vector2(0, 256)
	miner.add_child(sp)
	return sp

func _build_miner() -> void:
	miner = Node3D.new()
	add_child(miner)
	var sh := MeshInstance3D.new()
	var cm := CylinderMesh.new()
	cm.top_radius = 0.5
	cm.bottom_radius = 0.5
	cm.height = 0.02
	sh.mesh = cm
	var sm := StandardMaterial3D.new()
	sm.albedo_color = Color(0, 0, 0, 0.3)
	sm.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	sm.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	sh.material_override = sm
	sh.position.y = 0.16
	miner.add_child(sh)
	sprite = _make_sprite()    # current view
	sprite2 = _make_sprite()   # outgoing view, fades away
	sprite2.visible = false
	sprite.render_priority = 2
	sprite2.render_priority = 1
	_update_miner()

# which of the three drawn views to show, with hysteresis so it never flickers
func _pick_view() -> void:
	var cam_right := cam.global_transform.basis.x
	var view := Vector2(-cam.global_transform.basis.z.x, -cam.global_transform.basis.z.z).normalized()
	var d := heading.dot(view)            # +1 = walking away from camera
	var side_x := heading.x * cam_right.x + heading.y * cam_right.z
	var want := cur_view
	match cur_view:
		"back":
			if d < 0.42:
				want = "side"
		"front":
			if d > -0.42:
				want = "side"
		"side":
			if d > 0.70:
				want = "back"
			elif d < -0.70:
				want = "front"
	var want_flip := cur_flip
	if want == "side" and absf(side_x) > 0.15:
		want_flip = side_x < 0.0
	if want != cur_view or (want == "side" and want_flip != cur_flip):
		# start a short crossfade: old view stays under, new view fades in
		sprite2.texture = sprite.texture
		sprite2.flip_h = sprite.flip_h
		sprite2.offset = sprite.offset
		sprite2.visible = true
		cur_view = want
		cur_flip = want_flip
		sprite.texture = textures[cur_view]
		sprite.flip_h = cur_flip and cur_view == "side"
		sprite.offset = Vector2(0, 256)
		fade = 0.0

func _update_miner() -> void:
	_pick_view()
	var moving := walk_t > 0.0
	var bob := absf(sin(stride_t * PI)) * 0.03 if moving else 0.0
	miner.position = pos + Vector3(0, bob, 0)
	sprite.rotation.z = sin(stride_t * PI) * 0.018 if moving else 0.0
	sprite2.rotation.z = sprite.rotation.z
	sprite.modulate.a = fade
	sprite2.modulate.a = 1.0 - fade
	if fade >= 1.0:
		sprite2.visible = false
	var target := pos + Vector3(0, 1.1, 0)
	var want_cam := pos + Vector3(0, 3.5, 5.8)
	cam.position = cam.position.lerp(want_cam, 0.2) if cam_ready else want_cam
	cam_ready = true
	cam.look_at(cam.position + (target + Vector3(0, 0.3, -4.2) - want_cam), Vector3.UP)

var cam_ready := false

# one simulation step: move along input_vec, turn smoothly, collide, stay in town
func _tick(dt: float) -> void:
	var v := input_vec
	if v.length() > 1.0:
		v = v.normalized()
	if v.length() > 0.08:
		var target := v.normalized()
		var ang := heading.angle_to(target)
		var max_turn := 9.0 * dt
		heading = heading.rotated(clampf(ang, -max_turn, max_turn)).normalized()
		var step := Vector3(v.x, 0, v.y) * SPEED * dt
		var np := pos + step
		np.x = clampf(np.x, -15.0, 15.0)
		np.z = clampf(np.z, -31.0, 40.0)
		for c in colliders:
			var off := Vector2(np.x - c.x, np.z - c.y)
			if off.length() < c.z:
				var push: Vector2 = off.normalized() * c.z if off.length() > 0.001 else Vector2(c.z, 0)
				np.x = c.x + push.x
				np.z = c.y + push.y
		stride_t += (np - pos).length() / STRIDE
		pos = np
		walk_t = 1.0
	else:
		walk_t = 0.0
		stride_t = roundf(stride_t)   # settle feet instead of freezing mid-stride
	fade = minf(1.0, fade + dt / 0.12)
	_update_miner()

func _process(delta: float) -> void:
	if capture:
		return
	var k := Vector2(Input.get_axis("ui_left", "ui_right"), Input.get_axis("ui_up", "ui_down"))
	if joy_id != -2 and joy_pos != joy_origin and joy_id != -1:
		k = (joy_pos - joy_origin) / 80.0
	input_vec = k
	_tick(delta)

func _input(e: InputEvent) -> void:
	if e is InputEventScreenTouch or e is InputEventMouseButton:
		var pressed: bool = e.pressed
		var p: Vector2 = e.position
		if pressed and p.y > 500:
			joy_id = e.index if e is InputEventScreenTouch else 0
			joy_origin = p
			joy_pos = p
		elif not pressed:
			joy_id = -1
			joy_pos = joy_origin
			if joy_draw:
				joy_draw.queue_redraw()
	elif (e is InputEventScreenDrag or e is InputEventMouseMotion) and joy_id != -1:
		joy_pos = e.position
		var d := joy_pos - joy_origin
		if d.length() > 80.0:
			joy_pos = joy_origin + d.normalized() * 80.0
		if joy_draw:
			joy_draw.queue_redraw()

# ---------- HUD (small, parchment on iron, first-loop boxes only) ----------
func _build_hud() -> void:
	var cl := CanvasLayer.new()
	add_child(cl)
	var bar := PanelContainer.new()
	bar.position = Vector2(10, 12)
	var sb := StyleBoxFlat.new()
	sb.bg_color = Color("e8d7ae")
	sb.border_color = Color("2c2a30")
	sb.set_border_width_all(4)
	sb.set_corner_radius_all(6)
	bar.add_theme_stylebox_override("panel", sb)
	cl.add_child(bar)
	var hb := HBoxContainer.new()
	hb.add_theme_constant_override("separation", 10)
	bar.add_child(hb)
	var l1 := Label.new()
	l1.text = " EMBLEMS 12"
	l1.add_theme_color_override("font_color", Color("3b2a18"))
	l1.add_theme_font_size_override("font_size", 20)
	hb.add_child(l1)
	var bars := VBoxContainer.new()
	bars.custom_minimum_size = Vector2(200, 0)
	bars.add_theme_constant_override("separation", 6)
	hb.add_child(bars)
	for cc in [Color("c0463b"), Color("e0b23a")]:
		var pb := ProgressBar.new()
		pb.value = 80
		pb.show_percentage = false
		pb.custom_minimum_size = Vector2(190, 14)
		var fill := StyleBoxFlat.new()
		fill.bg_color = cc
		pb.add_theme_stylebox_override("fill", fill)
		var bg := StyleBoxFlat.new()
		bg.bg_color = Color("3a3436")
		pb.add_theme_stylebox_override("background", bg)
		bars.add_child(pb)
	joy_draw = Control.new()
	joy_draw.set_anchors_preset(Control.PRESET_FULL_RECT)
	joy_draw.mouse_filter = Control.MOUSE_FILTER_IGNORE
	joy_draw.draw.connect(func():
		if joy_id != -1:
			joy_draw.draw_circle(joy_origin, 80, Color(1, 1, 1, 0.12))
			joy_draw.draw_arc(joy_origin, 80, 0, TAU, 40, Color(1, 1, 1, 0.5), 3)
			joy_draw.draw_circle(joy_pos, 30, Color(1, 1, 1, 0.5)))
	cl.add_child(joy_draw)
	var inv := Button.new()
	inv.text = "INVENTORY"
	inv.custom_minimum_size = Vector2(110, 40)
	hb.add_child(inv)

# ---------- capture: one scripted, uninterrupted run (use with --write-movie) ----------
# Each entry: [seconds, input x, input y]. y<0 = away from camera.
const SCRIPT_RUN := [
	[0.6, 0, 0], [3.2, 0, -1], [1.4, 0.7, -0.7], [1.2, 0, -1], [1.6, -0.9, -0.45],
	[1.2, 1, 0], [0.8, 0, 0], [1.6, 0.7, 0.7], [1.2, 0, 1], [0.6, 0, 0],
	[1.8, 0, -1], [1.2, 0.8, -0.6], [1.0, 0, 0],
]

func _run_capture() -> void:
	set_physics_process(false)
	var dt := 1.0 / 30.0
	for seg in SCRIPT_RUN:
		var frames := int(seg[0] / dt)
		input_vec = Vector2(seg[1], seg[2])
		for i in frames:
			_tick(dt)
			await get_tree().process_frame
	get_tree().quit()
