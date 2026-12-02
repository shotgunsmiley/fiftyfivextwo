extends RefCounted
# Turns the generated model data (model_data.gd) into meshes.
# Each triangle has a palette colour. Optional extras per model:
#   "k"  - one brightness byte per vertex (128 = normal) for a hand-shaded wobble
#   "vc" - three colour bytes per vertex (blended terrain), used instead of the palette
#   "s"  - 1 = smooth (gouraud) shading, otherwise every face is flat
# Glowing colours (crystals, lamps, fire) go into a second surface drawn unshaded.
# v5: solid surfaces use the world shader, which lays a chunky pixel texture over each
# colour. The texture tile (material id) rides in the vertex colour's alpha channel.

const MD = preload("res://scripts/model_data.gd")
const WORLD_SHADER = preload("res://shaders/world.gdshader")
const ATLAS = preload("res://textures/atlas.png")
const NOISE = preload("res://textures/noise.png")
const GLOW_SHADER = preload("res://shaders/glow.gdshader")
const PAPER_WORLD_SHADER = preload("res://shaders/paper_world.gdshader")
const PAPER_TILES = preload("res://paper/paper_tiles.png")

static var _cache := {}
static var _solid: ShaderMaterial = null
static var _hero: ShaderMaterial = null
static var _glow: ShaderMaterial = null
static var _ground: ShaderMaterial = null


static func solid_material() -> ShaderMaterial:
	if _solid == null:
		_solid = ShaderMaterial.new()
		_solid.shader = WORLD_SHADER
		_solid.set_shader_parameter("atlas", ATLAS)
		_solid.set_shader_parameter("noise", NOISE)
	return _solid


# graphics polish: the town terrain gets its own copy of the world material that picks the
# texture per ground zone (grass, dirt, cobble, sand) and adds broad colour variation
static func ground_material() -> ShaderMaterial:
	if _ground == null:
		_ground = solid_material().duplicate()
		_ground.set_shader_parameter("is_ground", true)
	return _ground


# Paper style prototype: the world's shared materials switch to the paper shader in place, so
# every model already in the scene changes at once. Parameters set on them (snow, wind, detail,
# night) carry across because both shaders use the same names.
static var paper := false


static func set_paper(on: bool) -> void:
	paper = on
	for m in [solid_material(), ground_material()]:
		m.shader = PAPER_WORLD_SHADER if on else WORLD_SHADER
		if on:
			m.set_shader_parameter("tiles", PAPER_TILES)


static func hero_material() -> ShaderMaterial:
	if _hero == null:
		_hero = ShaderMaterial.new()
		_hero.shader = WORLD_SHADER
		_hero.set_shader_parameter("atlas", ATLAS)
		_hero.set_shader_parameter("is_hero", true)
		_hero.set_shader_parameter("tex_scale", 5.0)
	return _hero


static func glow_material() -> ShaderMaterial:
	if _glow == null:
		_glow = ShaderMaterial.new()
		_glow.shader = GLOW_SHADER
	return _glow


static func set_snow(amount: float) -> void:
	solid_material().set_shader_parameter("snow", clampf(amount, 0.0, 1.0))
	ground_material().set_shader_parameter("snow", clampf(amount, 0.0, 1.0))


static func set_wind(amount: float) -> void:
	solid_material().set_shader_parameter("wind", amount)
	ground_material().set_shader_parameter("wind", amount)


# graphics polish: one place to set the shader-wide look (LOW graphics, night windows)
static func set_world_param(name: String, value) -> void:
	solid_material().set_shader_parameter(name, value)
	ground_material().set_shader_parameter(name, value)


static func set_glow_param(name: String, value) -> void:
	glow_material().set_shader_parameter(name, value)


# overrides: {palette_index: Color} - used to recolour the hero (skin, hair, clothes, pickaxe).
# hero = true uses the character material (finer texture, no snow, no sway).
static func build(model_name: String, overrides: Dictionary = {}, hero: bool = false) -> ArrayMesh:
	var key := model_name + str(overrides) + ("h" if hero else "")
	if _cache.has(key):
		return _cache[key]
	var model: Dictionary = MD.MODELS[model_name]
	var verts: PackedFloat32Array = Marshalls.base64_to_raw(model["v"]).to_float32_array()
	var cols: PackedByteArray = Marshalls.base64_to_raw(model["c"])
	var bright := PackedByteArray()
	if model.has("k"):
		bright = Marshalls.base64_to_raw(model["k"])
	var vcols := PackedByteArray()
	if model.has("vc"):
		vcols = Marshalls.base64_to_raw(model["vc"])
	var smooth: bool = int(model.get("s", 0)) == 1
	# "f": per-triangle flags for faceted pieces inside a smooth model (noses, ears, hair locks). Each
	# such triangle gets its own UV so index() never welds it to a neighbour: its normal stays flat.
	var flats := PackedByteArray()
	if smooth and model.has("f"):
		flats = Marshalls.base64_to_raw(model["f"])
	var st_solid := SurfaceTool.new()
	var st_glow := SurfaceTool.new()
	st_solid.begin(Mesh.PRIMITIVE_TRIANGLES)
	st_glow.begin(Mesh.PRIMITIVE_TRIANGLES)
	var n_solid := 0
	var n_glow := 0
	var mats: Array = MD.MATS
	for t in range(cols.size()):
		var ci: int = cols[t]
		var entry: Array = MD.PALETTE[ci]
		var base: Color = overrides.get(ci, Color(entry[0]))
		var glow: bool = entry[1]
		var mat_a := (float(mats[ci]) + 0.5) / 16.0
		var b := t * 9
		var p := [Vector3(verts[b], verts[b + 1], verts[b + 2]),
			Vector3(verts[b + 3], verts[b + 4], verts[b + 5]),
			Vector3(verts[b + 6], verts[b + 7], verts[b + 8])]
		var nrm: Vector3 = (p[1] - p[0]).cross(p[2] - p[0]).normalized()
		var st := st_glow if glow else st_solid
		for n in range(3):
			var vi := t * 3 + n
			var col := base
			if not glow:
				if vcols.size() > 0 and not overrides.has(ci):
					col = Color8(vcols[vi * 3], vcols[vi * 3 + 1], vcols[vi * 3 + 2])
				if bright.size() > 0:
					var f := float(bright[vi]) / 128.0
					col = Color(col.r * f, col.g * f, col.b * f, 1.0)
				col.a = mat_a
			elif ci == MD.WINDOW:
				col.a = 0.5      # window glass: the glow shader lights it at night
			st.set_color(col)
			if flats.size() > 0 and not glow:
				st.set_uv(Vector2(float(t + 1) if flats[t] == 1 else 0.0, 0.0))
			if glow or not smooth:
				st.set_normal(nrm)
			st.add_vertex(p[n])
		if glow:
			n_glow += 1
		else:
			n_solid += 1
	var mesh := ArrayMesh.new()
	if n_solid > 0:
		if smooth:
			st_solid.index()
			st_solid.generate_normals()
		st_solid.commit(mesh)
		mesh.surface_set_material(mesh.get_surface_count() - 1, hero_material() if hero else solid_material())
	if n_glow > 0:
		st_glow.commit(mesh)
		mesh.surface_set_material(mesh.get_surface_count() - 1, glow_material())
	_cache[key] = mesh
	return mesh


static func instance(model_name: String, overrides: Dictionary = {}, hero: bool = false) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	mi.mesh = build(model_name, overrides, hero)
	return mi
