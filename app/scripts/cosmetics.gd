extends RefCounted
# v1.3 Wardrobe: turns the server's cosmetic meshes into 3D pieces and hangs them on a character.
# Every cosmetic is built on the server from its recipe (gen/item_gen.py); the app gets, per bone,
# int16 vertex positions (1/8000 m) and one rgb + flags byte group per triangle (flag 1 = glows).
# The hand-made pieces are models baked into model_data.gd and come as [[bone, model], ...].
# Meshes are cached by item id + revision + body, in memory, for the whole session.

const MB = preload("res://scripts/mesh_builder.gd")
const KIT_SHADER = preload("res://shaders/hero.gdshader")
const RARITY_COLORS := {"Common": "#b8b4a8", "Fine": "#6cc05a", "Rare": "#5a96ee", "Epic": "#b070f0", "Mythic": "#f0b83a"}

static var api = null                 # set by main.gd
static var _data := {}                # "id:rev:body" -> server mesh entry
static var _meshes := {}              # "id:rev:body:i" -> ArrayMesh
static var _waiting := {}             # "id:body" -> true while a request is out
static var _mat: ShaderMaterial = null
static var _glow: StandardMaterial3D = null


static func _key(v: Dictionary, body: String) -> String:
	return "%s:%s:%s" % [str(v.get("id", "")), str(v.get("rev", 1)), body]


static func rarity_color(r: String) -> Color:
	return Color(RARITY_COLORS.get(r, "#b8b4a8"))


# Fetch every mesh in views (items with id + rev) that is not cached yet. One request per call.
static func fetch(views: Array, body: String) -> void:
	if api == null:
		return
	var need := []
	for v in views:
		if v.has("kit"):
			continue
		var k := _key(v, body)
		if _data.has(k) or _waiting.has(str(v["id"]) + body):
			continue
		need.append(str(v["id"]))
	if need.is_empty():
		return
	for i in need:
		_waiting[i + body] = true
	var r: Dictionary = await api.get_json("/cosmetic/mesh?body=%s&ids=%s" % [body, ",".join(PackedStringArray(need))])
	for i in need:
		_waiting.erase(i + body)
	if r.get("ok", false):
		var ms: Dictionary = r["meshes"]
		for id in ms.keys():
			var e: Dictionary = ms[id]
			_data["%s:%s:%s" % [id, str(e.get("rev", 1)), body]] = e


static func ready_for(v: Dictionary, body: String) -> bool:
	return v.has("kit") or _data.has(_key(v, body))


static func _material() -> ShaderMaterial:
	if _mat == null:
		_mat = ShaderMaterial.new()
		_mat.shader = KIT_SHADER
	return _mat


static func _glow_material() -> StandardMaterial3D:
	if _glow == null:
		_glow = StandardMaterial3D.new()
		_glow.vertex_color_use_as_albedo = true
		_glow.vertex_color_is_srgb = true
		_glow.cull_mode = BaseMaterial3D.CULL_DISABLED
		_glow.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	return _glow


static func _build(verts_b64: String, cols_b64: String) -> ArrayMesh:
	var vb: PackedByteArray = Marshalls.base64_to_raw(verts_b64)
	var cb: PackedByteArray = Marshalls.base64_to_raw(cols_b64)
	var st := SurfaceTool.new()
	var sg := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	sg.begin(Mesh.PRIMITIVE_TRIANGLES)
	var n_s := 0
	var n_g := 0
	var ntri := cb.size() / 4
	for t in range(ntri):
		var col := Color8(cb[t * 4], cb[t * 4 + 1], cb[t * 4 + 2])
		var lit := (cb[t * 4 + 3] & 1) == 1
		var s := sg if lit else st
		var p := []
		for n in range(3):
			var o := (t * 9 + n * 3) * 2
			p.append(Vector3(vb.decode_s16(o), vb.decode_s16(o + 2), vb.decode_s16(o + 4)) / 8000.0)
		if lit:
			sg.set_normal((p[1] - p[0]).cross(p[2] - p[0]).normalized())
		for n in range(3):
			s.set_color(col)
			s.add_vertex(p[n])
		if lit:
			n_g += 1
		else:
			n_s += 1
	var mesh := ArrayMesh.new()
	if n_s > 0:
		st.index()
		st.generate_normals()
		st.commit(mesh)
		mesh.surface_set_material(mesh.get_surface_count() - 1, _material())
	if n_g > 0:
		sg.commit(mesh)
		mesh.surface_set_material(mesh.get_surface_count() - 1, _glow_material())
	return mesh


# -> [[bone, MeshInstance3D], ...] for one item, or [] while its mesh is not here yet.
# ov: the wearer's colour overrides (hand-made pieces use the accent colour as their dye).
static func instances(v: Dictionary, body: String, ov: Dictionary = {}) -> Array:
	var out := []
	if v.has("kit"):
		var km: Dictionary = v["kit"]
		var lst: Array = km.get(body, km.get("m", []))
		for e in lst:
			out.append([str(e[0]), _kit_instance(str(e[1]), ov)])
		return out
	var k := _key(v, body)
	if not _data.has(k):
		return out
	var e: Dictionary = _data[k]
	if e.has("kit"):
		for x in e["kit"]:
			out.append([str(x[0]), _kit_instance(str(x[1]), ov)])
		return out
	var parts: Array = e.get("parts", [])
	for i in range(parts.size()):
		var p: Array = parts[i]
		var mk := k + ":" + str(i)
		if not _meshes.has(mk):
			_meshes[mk] = _build(str(p[1]), str(p[2]))
		var m := MeshInstance3D.new()
		m.mesh = _meshes[mk]
		out.append([str(p[0]), m])
	return out


# a hand-made piece: the character shader on its solid surface, lamps and crystals keep glowing
static func _kit_instance(model: String, ov: Dictionary) -> MeshInstance3D:
	var mi := MB.instance(model, ov, true)
	if mi.mesh.get_surface_count() > 0 and mi.mesh.surface_get_material(0) is ShaderMaterial:
		mi.set_surface_override_material(0, _material())
	return mi
