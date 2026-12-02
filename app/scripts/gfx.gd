extends Node
# Graphics polish (1.5): everything that makes the town look grounded and cosy on a phone,
# kept in one place so world.gd only calls in at a few points.
#   * soft blob shadows under every model (two MultiMeshes per area: round and box shaped)
#   * the town terrain material (zones and broad variation, see world.gdshader)
#   * plain code-built blocks get the textured matte look (block.gdshader)
#   * wooden signposts and a carved stone plaque instead of bare boxes
#   * light bloom on lamps, crystals and lit windows; warm horizon haze
#   * drifting motes by day and fireflies at night, near the camera only
#   * HIGH / LOW / AUTO graphics: AUTO drops to LOW by itself if the phone can't keep up
# Nothing here adds real-time lights or shadow maps, which are what slow phones down.

signal auto_lowered

const MB = preload("res://scripts/mesh_builder.gd")
const HeroScript = preload("res://scripts/hero.gd")
const PaperHeroScript = preload("res://scripts/paper/paper_hero.gd")
const COS = preload("res://scripts/cosmetics.gd")
const BLOCK_SHADER = preload("res://shaders/block.gdshader")
const ATLAS = preload("res://textures/atlas.png")

# models that sit flat on the ground or are the ground: no blob under these
const NO_BLOB := ["town_ground", "town_trim", "flower_green", "flower_patch", "duel_pit", "exchange_hall", "cave_floor",
	"cave_walls", "rug", "dock", "cabin_room", "bird"]
const ROUND := ["tree", "oak", "pine", "palm", "bush", "rock0", "rock1", "rock2", "barrel", "bucket", "flowerpot", "well",
	"monument", "lamp_post", "hay", "sack", "planter", "cactus", "desert_rock0", "desert_rock1", "mushrooms", "shade_tent",
	"altar", "rubble", "vein_coal", "vein_iron", "vein_crystal", "vein_void"]
const TREES := ["tree", "oak", "pine", "palm"]

var world
var quality := "auto"       # "auto" (HIGH, drops to LOW if the phone struggles), "high" or "low"
var low := false
var particles: CPUParticles3D = null
var _blob_tex := {}         # "round" / "box" / "dot" -> ImageTexture
var _blob_mat := {}
var _block_mats := {}
var _area := ""
var _area_t := 0.0
var _slow_t := 0.0
var _night := 0.0
var _dot_mat: StandardMaterial3D = null


func setup(w) -> void:
	world = w
	_blob_tex["round"] = _make_blob("round")
	_blob_tex["box"] = _make_blob("box")
	_blob_tex["dot"] = _make_blob("dot")
	get_tree().node_added.connect(_on_node_added)
	apply_quality()


# ------------------------------------------------------------------ quality
func set_quality(q: String) -> void:
	quality = q if q in ["auto", "high", "low"] else "auto"
	low = quality == "low"
	_slow_t = 0.0
	apply_quality()


func apply_quality() -> void:
	if world == null or world.env == null:
		return
	var env: Environment = world.env
	# soft bloom: only things brighter than white (lamps, crystals, lit windows, fireflies) bleed light
	env.glow_enabled = not low
	env.glow_normalized = true
	env.glow_intensity = 0.8
	env.glow_strength = 1.0
	env.glow_bloom = 0.0
	env.glow_blend_mode = Environment.GLOW_BLEND_MODE_ADDITIVE
	env.glow_hdr_threshold = 0.7
	env.glow_hdr_scale = 2.0
	env.glow_hdr_luminance_cap = 6.0
	for i in range(7):
		env.set_glow_level(i, 1.0 if i in [1, 2, 3] else 0.0)
	MB.set_world_param("detail", 0.0 if low else 1.0)
	if particles != null:
		particles.visible = not low and _area == "town"
		particles.emitting = particles.visible


func _process(delta: float) -> void:
	if world == null:
		return
	if particles != null and particles.visible and world.hero != null:
		particles.global_position = world.hero.global_position + Vector3(0, 1.2, 0)
	if quality != "auto" or low:
		return
	_area_t += delta
	if _area_t < 8.0:
		return
	var fps := Engine.get_frames_per_second()
	if fps > 0.0 and fps < 24.0:
		_slow_t += delta
	else:
		_slow_t = maxf(0.0, _slow_t - delta * 0.5)
	if _slow_t > 6.0:
		low = true
		apply_quality()
		auto_lowered.emit()


# ------------------------------------------------------------------ per area
func on_area(area_name: String, layout: Array) -> void:
	_area = area_name
	_area_t = 0.0
	_slow_t = 0.0
	var kids: Array = world.area_root.get_children()
	var groups := {"round": [], "box": []}
	for i in range(mini(layout.size(), kids.size())):
		var item: Dictionary = layout[i]
		var mi = kids[i]
		if not (mi is MeshInstance3D):
			continue
		var m: String = item["m"]
		if m == "town_ground":
			mi.set_surface_override_material(0, MB.ground_material())
		if m in NO_BLOB or m.begins_with("flower_"):
			continue
		var b := _blob_for(m, mi)
		if not b.is_empty():
			groups[b["shape"]].append(b)
	for shape in groups:
		if groups[shape].is_empty():
			continue
		var mm := MultiMesh.new()
		mm.transform_format = MultiMesh.TRANSFORM_3D
		mm.use_colors = true
		var q := QuadMesh.new()
		q.size = Vector2(1, 1)
		q.orientation = PlaneMesh.FACE_Y
		mm.mesh = q
		mm.instance_count = groups[shape].size()
		for j in range(groups[shape].size()):
			var b: Dictionary = groups[shape][j]
			mm.set_instance_transform(j, b["xf"])
			mm.set_instance_color(j, Color(1, 1, 1, b["a"]))
		var mmi := MultiMeshInstance3D.new()
		mmi.name = "Blobs_" + shape
		mmi.multimesh = mm
		mmi.material_override = _blob_material(shape)
		mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		world.area_root.add_child(mmi)
	if area_name == "town":
		# a little more depth: haze starts nearer but stays light, and takes the horizon's colour
		world.env.fog_depth_begin = 26.0
		world.env.fog_depth_end = 118.0
		world.env.fog_depth_curve = 1.25
		world.env.fog_sun_scatter = 0.12
	else:
		world.env.fog_sun_scatter = 0.0
	if particles == null:
		_make_particles()
	apply_quality()


func _blob_for(m: String, mi: MeshInstance3D) -> Dictionary:
	if mi.mesh == null:
		return {}
	var bb: AABB = mi.mesh.get_aabb()
	var s := mi.scale.x
	var cx := (bb.position.x + bb.size.x * 0.5) * s
	var cz := (bb.position.z + bb.size.z * 0.5) * s
	var sx := bb.size.x * s
	var sz := bb.size.z * s
	var a := 0.6
	var shape := "round" if m in ROUND else "box"
	if m in TREES:
		var r := minf(sx, sz) * 0.8
		sx = r; sz = r; cx = 0.0; cz = 0.0; a = 0.4
	elif m == "lamp_post":
		sx = 0.8; sz = 0.8; a = 0.5
	elif sx * sz > 6.0:
		sx *= 1.06; sz *= 1.06; a = 0.5          # buildings: a soft dark skirt where walls meet the ground
	else:
		sx = maxf(sx * 1.45, 0.5); sz = maxf(sz * 1.45, 0.5)
	var basis := Basis(Vector3.UP, mi.rotation.y)
	var off := basis * Vector3(cx, 0, cz)
	# trees and rocks are sunk a little into slopes, so lift their blob back out of the ground
	var sunk := m in TREES or m.begins_with("rock") or m.begins_with("desert_rock")
	var y := mi.position.y + (0.2 if sunk and absf(mi.position.y) > 0.01 else 0.045)
	var xf := Transform3D(basis * Basis.from_scale(Vector3(sx, 1.0, sz)), mi.position + off + Vector3(0, y - mi.position.y, 0))
	return {"shape": shape, "xf": xf, "a": a}


# one soft shadow for something built in code (signposts, plaques, carts)
func add_blob(parent: Node3D, at: Vector3, size: Vector2, alpha := 0.55, shape := "round") -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	var q := QuadMesh.new()
	q.size = size
	q.orientation = PlaneMesh.FACE_Y
	mi.mesh = q
	var m: StandardMaterial3D = _blob_material(shape).duplicate()
	m.albedo_color = Color(1, 1, 1, alpha)
	mi.material_override = m
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	mi.position = at + Vector3(0, 0.035, 0)
	parent.add_child(mi)
	return mi


func _blob_material(shape: String) -> StandardMaterial3D:
	if not _blob_mat.has(shape):
		var m := StandardMaterial3D.new()
		m.albedo_texture = _blob_tex[shape]
		m.vertex_color_use_as_albedo = true
		m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
		m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		m.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
		m.render_priority = -1
		_blob_mat[shape] = m
	return _blob_mat[shape]


func _make_blob(kind: String) -> ImageTexture:
	var n := 64
	var img := Image.create(n, n, false, Image.FORMAT_RGBA8)
	for y in range(n):
		for x in range(n):
			var u := (x + 0.5) / (n * 0.5) - 1.0
			var v := (y + 0.5) / (n * 0.5) - 1.0
			var a := 0.0
			if kind == "box":
				var d := pow(pow(absf(u), 4.0) + pow(absf(v), 4.0), 0.25)
				a = 1.0 - smoothstep(0.45, 1.0, d)
			else:
				var d := sqrt(u * u + v * v)
				a = pow(1.0 - smoothstep(0.0, 1.0, d), 1.4)
			if kind == "dot":
				img.set_pixel(x, y, Color(1, 1, 1, a))
			else:
				img.set_pixel(x, y, Color(0, 0, 0, a))
	img.generate_mipmaps()
	return ImageTexture.create_from_image(img)


# ------------------------------------------------------------------ sky, haze and night lights
func on_sky(hor: Color, day: float, night: float, dusk: float) -> void:
	_night = night
	# a warm haze at the horizon: the sky's bottom edge and the fog share one colour, so the
	# hills fade into the sky instead of ending in a line
	var haze := hor.lerp(Color("#f2dcb8"), 0.16 * day + 0.25 * dusk)
	world.sky_mat.set_shader_parameter("horizon", haze)
	world.env.fog_light_color = haze
	# windows light up from dusk; lamps and crystals glow a little harder at night
	var lit := clampf(night * 1.4 + dusk * 0.5, 0.0, 1.0)
	MB.set_glow_param("night", lit)
	# people: a warm rim of sunlight by day, a cool moonlit one at night
	var rc := Color("#fff2d8").lerp(Color("#ffd0a0"), dusk * 0.6).lerp(Color("#a8c0ff"), night)
	for m in [HeroScript._kit_material(), HeroScript._kit_solid_material(), COS._material()]:
		m.set_shader_parameter("rim_color", rc)
		m.set_shader_parameter("rim", 0.4 + 0.15 * night)
		m.set_shader_parameter("spec_light", 1.0 - 0.55 * night)
		m.set_shader_parameter("fill", 0.15 * night)
	HeroScript.KIT.set_light({"rim_color": rc, "rim": 0.4 + 0.15 * night, "spec_light": 1.0 - 0.55 * night, "fill": 0.15 * night})
	MB.set_glow_param("boost", 1.0 + 0.35 * night)
	# paper characters: painted colour tinted by the hour (warm at dusk, moonlit blue at night)
	var pt := Color(1, 1, 1).lerp(Color("#ffd9b0"), dusk * 0.5).lerp(Color("#7d8fbf"), night * 0.85)
	PaperHeroScript.paper_material().set_shader_parameter("tint", pt)
	if particles != null:
		_style_particles()


# ------------------------------------------------------------------ ambient particles
func _make_particles() -> void:
	particles = CPUParticles3D.new()
	particles.name = "AmbientMotes"
	particles.amount = 26
	particles.lifetime = 7.0
	particles.preprocess = 7.0
	particles.local_coords = false
	particles.emission_shape = CPUParticles3D.EMISSION_SHAPE_BOX
	particles.emission_box_extents = Vector3(9.0, 1.4, 9.0)
	particles.direction = Vector3(0.4, 0.3, 0.2)
	particles.spread = 180.0
	particles.gravity = Vector3(0, 0.015, 0)
	particles.initial_velocity_min = 0.05
	particles.initial_velocity_max = 0.22
	var q := QuadMesh.new()
	q.size = Vector2(0.07, 0.07)
	particles.mesh = q
	_dot_mat = StandardMaterial3D.new()
	_dot_mat.albedo_texture = _blob_tex["dot"]
	_dot_mat.vertex_color_use_as_albedo = true
	_dot_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	_dot_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	_dot_mat.billboard_mode = BaseMaterial3D.BILLBOARD_PARTICLES
	_dot_mat.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
	particles.material_override = _dot_mat
	particles.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	world.add_child(particles)
	_style_particles()


func _style_particles() -> void:
	var g := Gradient.new()
	if _night > 0.5:
		# fireflies: brighter than white so the bloom gives them a soft halo
		var c := Color(1.6, 1.9, 0.7)
		g.set_color(0, Color(c, 0.0))
		g.set_color(1, Color(c, 0.0))
		g.add_point(0.2, Color(c, 1.0))
		g.add_point(0.45, Color(c, 0.25))
		g.add_point(0.7, Color(c, 1.0))
		particles.scale_amount_min = 0.9
		particles.scale_amount_max = 1.3
	else:
		# dust and pollen catching the sun
		var c := Color(1.0, 0.95, 0.8)
		g.set_color(0, Color(c, 0.0))
		g.set_color(1, Color(c, 0.0))
		g.add_point(0.3, Color(c, 0.6))
		g.add_point(0.75, Color(c, 0.6))
		particles.scale_amount_min = 0.5
		particles.scale_amount_max = 0.9
	particles.color_ramp = g


# ------------------------------------------------------------------ textured blocks
func _on_node_added(n: Node) -> void:
	if n is MeshInstance3D and world != null and world.area_root != null and world.area_root.is_ancestor_of(n):
		_texturize.call_deferred(n)


func _texturize(mi: MeshInstance3D) -> void:
	if not is_instance_valid(mi) or mi.material_override != null:
		return
	var mesh := mi.mesh
	if not (mesh is BoxMesh or mesh is CylinderMesh or mesh is PrismMesh):
		return
	var mat = mesh.material
	if not (mat is StandardMaterial3D):
		return
	var sm: StandardMaterial3D = mat
	if sm.shading_mode != BaseMaterial3D.SHADING_MODE_PER_PIXEL or sm.transparency != BaseMaterial3D.TRANSPARENCY_DISABLED \
			or sm.emission_enabled or sm.albedo_texture != null:
		return
	mi.material_override = block_material(sm.albedo_color)


func block_material(c: Color, tile := -1) -> ShaderMaterial:
	if tile < 0:
		tile = _tile_for(c)
	var key := c.to_html(false) + str(tile)
	if not _block_mats.has(key):
		var m := ShaderMaterial.new()
		m.shader = BLOCK_SHADER
		m.set_shader_parameter("atlas", ATLAS)
		m.set_shader_parameter("color", c)
		m.set_shader_parameter("tile", tile)
		_block_mats[key] = m
	return _block_mats[key]


# pick a pixel texture from a block's colour: grey stone, brown wood, red roof tiles,
# green reeds, pale plaster
func _tile_for(c: Color) -> int:
	var mx := maxf(c.r, maxf(c.g, c.b))
	var mn := minf(c.r, minf(c.g, c.b))
	var sat := (mx - mn) / maxf(mx, 0.001)
	if sat < 0.2:
		return 3
	if c.g > c.r:
		return 5
	if c.r > c.g * 1.8:
		return 7
	if c.get_luminance() >= 0.55:
		return 9
	return 2


# ------------------------------------------------------------------ signposts and plaques
# A wooden signpost: a post with a little cap, a framed plank board and iron brackets.
# Labels go on the board's faces at z = +/- meta "face_z".
func signpost(board_w: float, board_h := 0.46, board_y := 1.75) -> Node3D:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var dark := Color("#553a22")
	var wood := Color("#a07548")
	var light := Color("#b08454")
	var iron := Color("#3c3f42")
	_box(st, Vector3(0, (board_y + board_h * 0.5 + 0.12) * 0.5, -0.11), Vector3(0.13, board_y + board_h * 0.5 + 0.12, 0.13), dark, 2)
	_box(st, Vector3(0, board_y + board_h * 0.5 + 0.17, -0.11), Vector3(0.2, 0.06, 0.2), wood, 2)
	# board: two planks with a groove between, inside a darker frame
	var d := 0.07
	_box(st, Vector3(0, board_y + board_h * 0.25, 0), Vector3(board_w, board_h * 0.5 - 0.01, d), wood, 2)
	_box(st, Vector3(0, board_y - board_h * 0.25, 0), Vector3(board_w, board_h * 0.5 - 0.01, d), light, 2)
	var fw := 0.05
	_box(st, Vector3(0, board_y + board_h * 0.5 + fw * 0.5, 0), Vector3(board_w + fw * 2, fw, d + 0.03), dark, 2)
	_box(st, Vector3(0, board_y - board_h * 0.5 - fw * 0.5, 0), Vector3(board_w + fw * 2, fw, d + 0.03), dark, 2)
	for sx in [-1.0, 1.0]:
		_box(st, Vector3(sx * (board_w * 0.5 + fw * 0.5), board_y, 0), Vector3(fw, board_h, d + 0.03), dark, 2)
		_box(st, Vector3(sx * board_w * 0.3, board_y + board_h * 0.5 + 0.03, -0.06), Vector3(0.04, 0.1, 0.1), iron, 8)
	var mi := MeshInstance3D.new()
	mi.mesh = st.commit()
	mi.material_override = MB.solid_material()
	var post := Node3D.new()
	post.add_child(mi)
	post.set_meta("face_z", d * 0.5 + 0.018)
	add_blob(post, Vector3(0, 0, -0.11), Vector2(0.7, 0.7), 0.5)
	return post


# A carved stone plaque on a stepped base, with a sunk panel for the names.
func plaque(w := 1.6, h := 1.3) -> Node3D:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var stone := Color("#8a8276")
	var dark := Color("#5f594f")
	var light := Color("#a39b8c")
	_box(st, Vector3(0, 0.1, 0), Vector3(w + 0.4, 0.2, 0.6), dark, 3)
	_box(st, Vector3(0, 0.26, 0), Vector3(w + 0.2, 0.12, 0.45), stone, 3)
	_box(st, Vector3(0, 0.32 + h * 0.5, 0), Vector3(w, h, 0.24), stone, 3)
	_box(st, Vector3(0, 0.32 + h * 0.5, 0.115), Vector3(w - 0.24, h - 0.3, 0.02), dark, 3)
	_box(st, Vector3(0, 0.32 + h * 0.5, -0.115), Vector3(w - 0.24, h - 0.3, 0.02), dark, 3)
	_box(st, Vector3(0, 0.32 + h + 0.06, 0), Vector3(w + 0.12, 0.12, 0.32), light, 3)
	_box(st, Vector3(0, 0.32 + h + 0.15, 0), Vector3(w * 0.5, 0.08, 0.2), light, 3)
	var mi := MeshInstance3D.new()
	mi.mesh = st.commit()
	mi.material_override = MB.solid_material()
	var root := Node3D.new()
	root.add_child(mi)
	add_blob(root, Vector3.ZERO, Vector2(w + 1.0, 1.1), 0.55, "box")
	return root


static func _box(st: SurfaceTool, c: Vector3, s: Vector3, col: Color, tile: int) -> void:
	var h := s * 0.5
	var v := [Vector3(-h.x, -h.y, -h.z), Vector3(h.x, -h.y, -h.z), Vector3(h.x, h.y, -h.z), Vector3(-h.x, h.y, -h.z),
		Vector3(-h.x, -h.y, h.z), Vector3(h.x, -h.y, h.z), Vector3(h.x, h.y, h.z), Vector3(-h.x, h.y, h.z)]
	var faces := [[4, 5, 6, 7, Vector3.BACK], [1, 0, 3, 2, Vector3.FORWARD], [5, 1, 2, 6, Vector3.RIGHT],
		[0, 4, 7, 3, Vector3.LEFT], [7, 6, 2, 3, Vector3.UP], [0, 1, 5, 4, Vector3.DOWN]]
	var cc := Color(col.r, col.g, col.b, (float(tile) + 0.5) / 16.0)
	for f in faces:
		for k in [0, 1, 2, 0, 2, 3]:
			st.set_color(cc)
			st.set_normal(f[4])
			st.add_vertex(c + v[f[k]])
