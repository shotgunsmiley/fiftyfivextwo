extends Node3D
class_name Village
## Sunny cross-plaza village after Gage's top-down concept: mine citadel to the north,
## market plaza with stalls in the middle, sunken colosseum to the south, cliffs either side.
## Procedural placeholder geometry; the road line is where the portrait camera looks.

var mats := {}
var rng := RandomNumberGenerator.new()
var rock_pos := Vector3.ZERO

func build() -> void:
	rng.seed = 55
	_build_env()
	_build_a()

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
	# solid if it stands in the walking band (not floor slabs, not roofs or flags overhead)
	if s.y >= 0.5 and p.y + s.y / 2.0 > 0.3 and p.y - s.y / 2.0 < 1.6:
		var sb := StaticBody3D.new()
		var cs := CollisionShape3D.new()
		var bs := BoxShape3D.new()
		bs.size = s
		cs.shape = bs
		sb.add_child(cs)
		mi.add_child(sb)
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
	e.background_color = Color("9fd3e8")
	e.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	e.ambient_light_color = Color("fff2d6")
	e.ambient_light_energy = 0.55
	e.fog_enabled = true
	e.fog_light_color = Color("cfe3e6")
	e.fog_density = 0.004
	we.environment = e
	add_child(we)
	var sun := DirectionalLight3D.new()
	sun.rotation_degrees = Vector3(-52, -30, 0)
	sun.light_color = Color("fff0cf")
	sun.light_energy = 1.35
	add_child(sun)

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
		cyl(p, 0.09, 5.6, Color("5e3d22"))
	var cols = [Color("c0463b"), Color("e0b23a"), Color("3b78b0"), Color("f2ead6"), Color("4c9a5a")]
	var n := 16
	for i in n:
		var t := float(i) / (n - 1)
		var x := lerpf(a.x, b.x, t)
		var y := 5.4 - sin(t * PI) * 0.55
		box(Vector3(x, y - 0.14, a.z), Vector3(0.22, 0.24, 0.04), cols[i % cols.size()], Vector3(0, 0, 45))
		if i < n - 1:
			# rope segment to the next flag, so the pennants hang from something
			var t2 := float(i + 1) / (n - 1)
			var p1 := Vector3(x, y + 0.02, a.z)
			var p2 := Vector3(lerpf(a.x, b.x, t2), 5.42 - sin(t2 * PI) * 0.55, a.z)
			var seg := box((p1 + p2) / 2.0, Vector3(p1.distance_to(p2) + 0.02, 0.035, 0.035), Color("4a3524"))
			seg.rotation.z = atan2(p2.y - p1.y, p2.x - p1.x)

# ---------- building blocks ----------
func _stall(p: Vector3, awn: Color, side: int) -> void:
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
		box(p + Vector3(0, 0.1 + i * 0.12, 5.0 - i * 1.0), Vector3(5.0, 0.2, 1.0), Color("b9ad97"))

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
	cyl(p + Vector3(0, -0.5, 0), 11.5, 0.6, Color("d9b878"))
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
