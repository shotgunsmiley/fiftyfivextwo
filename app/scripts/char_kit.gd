extends RefCounted
# 1.6 skinned characters: loads the character kit made by gen/char3d/build.py (res://chars/kit.bin,
# kit.json and the two 1024 atlases), merges the pieces a look needs into one skinned mesh per LOD
# (one draw call per character), and keeps the skeleton in step with hero.gd's pivot rig.
#
# hero.gd still animates its invisible pivot nodes (pelvis, torso, head, arms, legs, feet, skirt
# panels) exactly as before; sync() copies them onto a flat Skeleton3D every frame, adding two
# in-between bones (spine, neck) so the body bends smoothly instead of hinging.

const SHADER = preload("res://shaders/hero_kit.gdshader")
const ATLAS_SKIN = preload("res://chars/atlas_skin.png")
const ATLAS_GEAR = preload("res://chars/atlas_gear.png")
const LOD_DIST := 15.0          # metres from the camera where the far mesh takes over

static var _meta: Dictionary = {}
static var _bin: PackedByteArray = PackedByteArray()
static var _arrays := {}       # "piece:lod" -> Array (mesh arrays)
static var _looks := {}        # "names:lod" -> ArrayMesh
static var _skins := {}        # body -> Skin
static var _mats := {}         # colour key -> ShaderMaterial
static var _tool_meshes := {}
static var _light := {"rim_color": Color("#fff2d8"), "rim": 0.4, "fill": 0.0, "spec_light": 1.0, "light_scale": 1.0, "day_fill": 0.0}


static func available() -> bool:
	if _meta.is_empty():
		if not FileAccess.file_exists("res://chars/kit.json"):
			return false
		_meta = JSON.parse_string(FileAccess.get_file_as_string("res://chars/kit.json"))
		_bin = FileAccess.get_file_as_bytes("res://chars/kit.bin")
	return not _meta.is_empty() and _bin.size() > 0


static func has_piece(name: String) -> bool:
	return available() and _meta["pieces"].has(name)


static func bones() -> Array:
	return _meta["bones"]


static func piece_tris(name: String, lod: int) -> int:
	if not has_piece(name):
		return 0
	return int(_meta["pieces"][name]["tris"][lod])


static func _piece(name: String, lod: int) -> Array:
	var key := "%s:%d" % [name, lod]
	if _arrays.has(key):
		return _arrays[key]
	var e: Dictionary = _meta["pieces"][name]["lod"][lod]
	var nv: int = int(e["nv"])
	var ni: int = int(e["ni"])
	var o: int = int(e["off"])
	var a := []
	a.resize(Mesh.ARRAY_MAX)
	a[Mesh.ARRAY_VERTEX] = _vec3(_bin.slice(o, o + nv * 12).to_float32_array())
	o += nv * 12
	a[Mesh.ARRAY_NORMAL] = _vec3(_bin.slice(o, o + nv * 12).to_float32_array())
	o += nv * 12
	a[Mesh.ARRAY_TEX_UV] = _vec2(_bin.slice(o, o + nv * 8).to_float32_array())
	o += nv * 8
	a[Mesh.ARRAY_CUSTOM0] = _bin.slice(o, o + nv * 16).to_float32_array()
	o += nv * 16
	a[Mesh.ARRAY_BONES] = _bin.slice(o, o + nv * 16).to_int32_array()
	o += nv * 16
	a[Mesh.ARRAY_WEIGHTS] = _bin.slice(o, o + nv * 16).to_float32_array()
	o += nv * 16
	a[Mesh.ARRAY_INDEX] = _bin.slice(o, o + ni * 4).to_int32_array()
	_arrays[key] = a
	return a


static func _vec3(f: PackedFloat32Array) -> PackedVector3Array:
	var out := PackedVector3Array()
	out.resize(f.size() / 3)
	for i in range(out.size()):
		out[i] = Vector3(f[i * 3], f[i * 3 + 1], f[i * 3 + 2])
	return out


static func _vec2(f: PackedFloat32Array) -> PackedVector2Array:
	var out := PackedVector2Array()
	out.resize(f.size() / 2)
	for i in range(out.size()):
		out[i] = Vector2(f[i * 2], f[i * 2 + 1])
	return out


# Tints go in as plain colours: the Compatibility renderer passes textures and colour uniforms through
# unconverted, so the shader multiplies painted mid grey by 2 (an sRGB-to-linear step turned skin orange).
# (RGBA8 custom data reads back as zeros in the Compatibility renderer, so the custom channel is float)
const FORMAT := Mesh.ARRAY_CUSTOM_RGBA_FLOAT << Mesh.ARRAY_FORMAT_CUSTOM0_SHIFT


# One skinned mesh for a whole look (body, clothes, hair, armour): a single surface, a single draw.
static func look_mesh(names: Array, lod: int) -> ArrayMesh:
	var key := ",".join(PackedStringArray(names)) + ":%d" % lod
	if _looks.has(key):
		return _looks[key]
	var V := PackedVector3Array()
	var N := PackedVector3Array()
	var UV := PackedVector2Array()
	var C := PackedFloat32Array()
	var B := PackedInt32Array()
	var W := PackedFloat32Array()
	var I := PackedInt32Array()
	for n in names:
		if not has_piece(n):
			continue
		var a := _piece(n, lod)
		var base := V.size()
		V.append_array(a[Mesh.ARRAY_VERTEX])
		N.append_array(a[Mesh.ARRAY_NORMAL])
		UV.append_array(a[Mesh.ARRAY_TEX_UV])
		C.append_array(a[Mesh.ARRAY_CUSTOM0])
		B.append_array(a[Mesh.ARRAY_BONES])
		W.append_array(a[Mesh.ARRAY_WEIGHTS])
		var idx: PackedInt32Array = a[Mesh.ARRAY_INDEX]
		if base == 0:
			I.append_array(idx)
		else:
			var start := I.size()
			I.append_array(idx)
			for i in range(start, I.size()):
				I[i] += base
	var arr := []
	arr.resize(Mesh.ARRAY_MAX)
	arr[Mesh.ARRAY_VERTEX] = V
	arr[Mesh.ARRAY_NORMAL] = N
	arr[Mesh.ARRAY_TEX_UV] = UV
	arr[Mesh.ARRAY_CUSTOM0] = C
	arr[Mesh.ARRAY_BONES] = B
	arr[Mesh.ARRAY_WEIGHTS] = W
	arr[Mesh.ARRAY_INDEX] = I
	var m := ArrayMesh.new()
	if V.size() > 0:
		m.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr, [], {}, FORMAT)
	_looks[key] = m
	return m


# Rigid tools (pickaxe, sword): no bones.
static func tool_mesh(name: String, lod: int = 0) -> ArrayMesh:
	var key := "%s:%d" % [name, lod]
	if _tool_meshes.has(key):
		return _tool_meshes[key]
	var a := _piece(name, lod).duplicate()
	a[Mesh.ARRAY_BONES] = null
	a[Mesh.ARRAY_WEIGHTS] = null
	var m := ArrayMesh.new()
	m.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, a, [], {}, FORMAT)
	_tool_meshes[key] = m
	return m


static func rest(body: String) -> Array:
	return _meta["rest"][body]


static func skin(body: String) -> Skin:
	if _skins.has(body):
		return _skins[body]
	var s := Skin.new()
	var r: Array = rest(body)
	for i in range(r.size()):
		var p: Array = r[i]
		s.add_bind(i, Transform3D(Basis(), Vector3(p[0], p[1], p[2])).affine_inverse())
	_skins[body] = s
	return s


static func make_skeleton(body: String) -> Skeleton3D:
	var sk := Skeleton3D.new()
	sk.name = "Skeleton"
	var r: Array = rest(body)
	var names: Array = bones()
	for i in range(names.size()):
		sk.add_bone(str(names[i]))
		var p: Array = r[i]
		sk.set_bone_rest(i, Transform3D(Basis(), Vector3(p[0], p[1], p[2])))
	sk.reset_bone_poses()
	return sk


# One material per colour set (shared by everyone who looks the same).
static func material(tints: Dictionary) -> ShaderMaterial:
	var key := ""
	for k in ["skin", "hair", "shirt", "pants", "accent", "metal"]:
		key += (tints.get(k, Color.WHITE) as Color).to_html() + ","
	if _mats.has(key):
		return _mats[key]
	var m := ShaderMaterial.new()
	m.shader = SHADER
	m.set_shader_parameter("atlas_skin", ATLAS_SKIN)
	m.set_shader_parameter("atlas_gear", ATLAS_GEAR)
	for k in ["skin", "hair", "shirt", "pants", "accent", "metal"]:
		m.set_shader_parameter("tint_" + k, (tints.get(k, Color.WHITE) as Color))
	for k in _light:
		m.set_shader_parameter(k, _light[k])
	_mats[key] = m
	return m


# The time of day: a warm rim by day, a cool moonlit one and a soft fill at night (gfx.on_sky).
static func set_light(params: Dictionary) -> void:
	for k in params:
		_light[k] = params[k]
	for key in _mats:
		var m: ShaderMaterial = _mats[key]
		for k in params:
			m.set_shader_parameter(k, params[k])


# ------------------------------------------------------------------ skeleton sync
# parts: hero.gd's pivot dictionary; root: the hero node. Flat skeleton: every bone pose is its
# transform relative to the hero.
static func sync(sk: Skeleton3D, parts: Dictionary, root: Node3D, idx: Dictionary) -> void:
	var X := {}
	for k in ["pelvis", "torso", "head", "uparm_l", "forearm_l", "uparm_r", "forearm_r", "thigh_l", "shin_l", "foot_l",
			"thigh_r", "shin_r", "foot_r", "skirt_f", "skirt_b"]:
		var n: Node3D = parts[k]
		var p := n.get_parent()
		X[k] = (X[p.name] if X.has(p.name) else Transform3D()) * n.transform if p != root else n.transform
	var torso: Node3D = parts["torso"]
	var head: Node3D = parts["head"]
	var half_t := Quaternion.IDENTITY.slerp(torso.quaternion, 0.5)
	var half_h := Quaternion.IDENTITY.slerp(head.quaternion, 0.45)
	_pose(sk, idx["pelvis"], X["pelvis"])
	_pose(sk, idx["spine"], X["pelvis"] * Transform3D(Basis(half_t), torso.position))
	_pose(sk, idx["chest"], X["torso"])
	_pose(sk, idx["neck"], X["torso"] * Transform3D(Basis(half_h), head.position))
	for k in ["head", "uparm_l", "forearm_l", "uparm_r", "forearm_r", "thigh_l", "shin_l", "foot_l", "thigh_r", "shin_r", "foot_r", "skirt_f", "skirt_b"]:
		_pose(sk, idx[k], X[k])


static func _pose(sk: Skeleton3D, i: int, t: Transform3D) -> void:
	sk.set_bone_pose_position(i, t.origin)
	sk.set_bone_pose_rotation(i, t.basis.get_rotation_quaternion())
	sk.set_bone_pose_scale(i, t.basis.get_scale())
