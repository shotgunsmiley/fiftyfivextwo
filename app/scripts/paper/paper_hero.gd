extends "res://scripts/hero.gd"
# Paper-cutout character (paper style prototype).
#
# The game's own body (hero.gd) still runs underneath: every pivot, pose, tween, walk and run cycle,
# swing, duel move and the hooks other scripts use (parts["pickaxe"], parts["arm_r"], ...) are
# unchanged, only its meshes are removed. Each frame the 3D pose is projected onto a flat card that
# turns to face the camera, and drives one skinned mesh of illustrated paper pieces (one draw call).
#
# Five views are drawn (front, front 3/4, side, back 3/4, back); the other three are mirrors.
# Changing view plays a quick paper flip. When the camera looks steeply down, the card leans back.

const ATLAS := preload("res://paper/atlas_miner.png")
const RIG_PATH := "res://paper/miner.json"
const PAPER_SHADER := preload("res://shaders/paper_char.gdshader")
const BONES := ["pelvis", "torso", "head", "uparm_r", "uparm_l", "forearm_r", "forearm_l",
	"thigh_r", "thigh_l", "shin_r", "shin_l", "foot_r", "foot_l", "tool"]
const VIEWS := [-135, -90, -45, 0, 45, 90, 135, 180]
const LAYER_GAP := 0.004       # metres between paper layers (keeps them from z-fighting)
const HYSTERESIS := 7.0        # degrees past a view's edge before it changes (no flicker while turning)
const FLIP_TIME := 0.15

static var _rig = null
static var _meshes := {}
static var _mat: ShaderMaterial = null
static var _skin: Skin = null

var paper: Node3D = null
var pskel: Skeleton3D = null       # (1.6 hero.gd already has its own skel)
var pmesh: MeshInstance3D = null
var view := 0
var _pending_view := 0
var _flip_t := 1.0
var _flip_min := 1.0
var _swapped := true
var _bone_nodes := {}
var _a := 0.0                   # radians of the drawn view
var lean_deg := 0.0


func _init() -> void:
	step_anim = false           # fluid motion: no held 15 fps poses


func build(appearance: Dictionary, tier: String) -> void:
	# the paper puppet follows the classic pivot body (1.6's skinned body is not built underneath)
	var was: bool = force_classic
	force_classic = true
	super.build(appearance, tier)
	force_classic = was
	# keep the invisible body for the animation; drop its 3D meshes
	for k in parts:
		for c in (parts[k] as Node3D).get_children():
			if c is MeshInstance3D:
				c.queue_free()
	pick_mesh = null
	_make_paper()


func _apply_wear(_gen: int) -> void:
	pass                        # wardrobe cosmetics come in phase 3


static func _load_rig() -> void:
	if _rig != null:
		return
	var f := FileAccess.open(RIG_PATH, FileAccess.READ)
	_rig = JSON.parse_string(f.get_as_text())
	_mat = ShaderMaterial.new()
	_mat.shader = PAPER_SHADER
	_mat.set_shader_parameter("atlas", ATLAS)
	_skin = Skin.new()
	for i in BONES.size():
		_skin.add_bind(i, Transform3D.IDENTITY)


static func paper_material() -> ShaderMaterial:
	_load_rig()
	return _mat


static func _swap(n: String) -> String:
	if n.ends_with("_r"):
		return n.left(-2) + "_l"
	if n.ends_with("_l"):
		return n.left(-2) + "_r"
	return n


# One mesh per view, shared by every paper character. A piece's quad sits around its joint at the
# origin and is skinned 100% to its bone, so the bone pose alone places it.
static func _mesh_for(v: int) -> ArrayMesh:
	if _meshes.has(v):
		return _meshes[v]
	_load_rig()
	var mirrored := v < 0
	var base: Dictionary = _rig["views"][str(absi(v))]
	var ppm: float = float(_rig["ppm"])
	var aw: float = float(_rig["atlas"][0])
	var ah: float = float(_rig["atlas"][1])
	var order: Array = (base["order"] as Array).duplicate()
	if mirrored and order.has("tool"):
		# the pick stays in the right hand, which is now the far one
		order.erase("tool")
		order.insert(order.find("forearm_l"), "tool")
	var verts := PackedVector3Array()
	var uvs := PackedVector2Array()
	var bones := PackedInt32Array()
	var weights := PackedFloat32Array()
	var idx := PackedInt32Array()
	for li in order.size():
		var art: String = order[li]
		var bone: String = _swap(art) if mirrored else art
		var pc: Dictionary = base["pieces"][art]
		var r: Array = pc["rect"]
		var pv: Array = pc["pivot"]
		var x0: float = -float(pv[0]) / ppm
		var x1: float = (float(r[2]) - float(pv[0])) / ppm
		var y0: float = -(float(r[3]) - float(pv[1])) / ppm
		var y1: float = float(pv[1]) / ppm
		var u0: float = float(r[0]) / aw
		var u1: float = (float(r[0]) + float(r[2])) / aw
		var v0: float = float(r[1]) / ah
		var v1: float = (float(r[1]) + float(r[3])) / ah
		if mirrored:
			var t := x0
			x0 = -x1
			x1 = -t
			var tu := u0
			u0 = u1
			u1 = tu
		var z := li * LAYER_GAP
		var b := BONES.find(bone)
		var s := verts.size()
		verts.append_array([Vector3(x0, y1, z), Vector3(x1, y1, z), Vector3(x1, y0, z), Vector3(x0, y0, z)])
		uvs.append_array([Vector2(u0, v0), Vector2(u1, v0), Vector2(u1, v1), Vector2(u0, v1)])
		for k in 4:
			bones.append_array([b, 0, 0, 0])
			weights.append_array([1.0, 0.0, 0.0, 0.0])
		idx.append_array([s, s + 1, s + 2, s, s + 2, s + 3])
	var arr := []
	arr.resize(Mesh.ARRAY_MAX)
	arr[Mesh.ARRAY_VERTEX] = verts
	arr[Mesh.ARRAY_TEX_UV] = uvs
	arr[Mesh.ARRAY_BONES] = bones
	arr[Mesh.ARRAY_WEIGHTS] = weights
	arr[Mesh.ARRAY_INDEX] = idx
	var m := ArrayMesh.new()
	m.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr)
	_meshes[v] = m
	return m


func _make_paper() -> void:
	_load_rig()
	paper = Node3D.new()
	paper.name = "paper"
	add_child(paper)
	pskel = Skeleton3D.new()
	paper.add_child(pskel)
	for b in BONES:
		pskel.add_bone(b)
	pmesh = MeshInstance3D.new()
	pskel.add_child(pmesh)
	pmesh.skeleton = NodePath("..")
	pmesh.skin = _skin
	pmesh.material_override = _mat
	pmesh.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	pmesh.custom_aabb = AABB(Vector3(-1.4, -0.4, -1.4), Vector3(2.8, 2.9, 2.8))
	_bone_nodes.clear()
	for b in BONES:
		var n: String = "pickaxe" if b == "tool" else b
		_bone_nodes[b] = parts.get(n)
	view = 0
	_pending_view = 0
	_flip_t = 1.0
	_swapped = true
	pmesh.mesh = _mesh_for(0)
	_paper_update(0.0)


func set_tool(kind: String) -> void:
	super.set_tool(kind)
	if paper != null:
		_bone_nodes["tool"] = parts.get("sword" if kind == "sword" else "pickaxe")


func _process(delta: float) -> void:
	super._process(delta)
	_paper_update(delta)


static func _ang_diff(x: float, y: float) -> float:
	return absf(wrapf(x - y, -180.0, 180.0))


func _paper_update(delta: float) -> void:
	if paper == null or not is_inside_tree():
		return
	var cam := get_viewport().get_camera_3d()
	if cam == null:
		return
	var inv := global_transform.affine_inverse()
	var cl: Vector3 = inv * cam.global_position
	var d := Vector2(cl.x, cl.z)
	if d.length() < 0.001:
		d = Vector2(0, -1)
	d = d.normalized()
	# a: 0 when we face the camera, +90 when we face screen right (we show our right side)
	var a := rad_to_deg(atan2(d.x, -d.y))
	if _ang_diff(a, float(_pending_view)) > 22.5 + HYSTERESIS:
		var best := 0
		var bd := 999.0
		for v in VIEWS:
			var dd := _ang_diff(a, float(v))
			if dd < bd:
				bd = dd
				best = v
		if best != _pending_view:
			var jump := _ang_diff(float(best), float(_pending_view))
			var crosses := (best < 0) != (_pending_view < 0) or best == 0 or best == 180 or _pending_view == 0 or _pending_view == 180
			_flip_min = 0.04 if (jump > 50.0 or crosses) else 0.5
			_pending_view = best
			_flip_t = 0.0
			_swapped = false
	if _flip_t < 1.0:
		_flip_t = minf(1.0, _flip_t + delta / FLIP_TIME)
		if _flip_t >= 0.5 and not _swapped:
			_swapped = true
			view = _pending_view
			pmesh.mesh = _mesh_for(view)
	elif not _swapped:
		_swapped = true
		view = _pending_view
		pmesh.mesh = _mesh_for(view)
	var k := absf(_flip_t * 2.0 - 1.0)
	var fx := lerpf(_flip_min, 1.0, k * k * (3.0 - 2.0 * k))
	# face the camera; lean back a little when it looks steeply down
	var horiz := Vector2(cl.x, cl.z).length()
	var elev := rad_to_deg(atan2(cl.y - 1.0, maxf(horiz, 0.01)))
	lean_deg = clampf((elev - 34.0) * 0.6, 0.0, 32.0)
	var yaw := atan2(d.x, d.y)
	paper.transform = Transform3D(Basis(Vector3.UP, yaw) * Basis(Vector3.RIGHT, -deg_to_rad(lean_deg)) * Basis.from_scale(Vector3(fx, 1, 1)), Vector3.ZERO)
	# project the body's pose onto the card, in the drawn view
	_a = deg_to_rad(float(view))
	var ca := cos(_a)
	var sa := sin(_a)
	for i in BONES.size():
		var b: String = BONES[i]
		var node: Node3D = _bone_nodes[b]
		if node == null or not is_instance_valid(node):
			continue
		var t: Transform3D = inv * node.global_transform
		var p := t.origin
		var pos := Vector3(-p.x * ca - p.z * sa, p.y, 0.0)
		var axis_l := Vector3.UP
		var rest := Vector2(0, 1)
		var stretch := false
		match b:
			"pelvis", "torso", "head":
				pass
			"foot_r", "foot_l":
				axis_l = Vector3(0, 0, -1)
				rest = Vector2(sa, 0)
			"tool":
				rest = Vector2(0, -1)
				stretch = true
			_:
				axis_l = Vector3.DOWN
				rest = Vector2(0, -1)
				stretch = true
		var v3 := (t.basis * axis_l).normalized()
		var v2 := Vector2(-v3.x * ca - v3.z * sa, v3.y)
		var ang := 0.0
		var sc := 1.0
		if rest.length() > 0.2 and v2.length() > 0.05:
			ang = rest.angle_to(v2)
			if b.begins_with("foot"):
				ang *= clampf(absf(sa) * 1.4, 0.0, 1.0)
		if stretch:
			sc = clampf(v2.length(), 0.32, 1.0)
		pskel.set_bone_pose_position(i, pos)
		pskel.set_bone_pose_rotation(i, Quaternion(Vector3.BACK, ang))
		pskel.set_bone_pose_scale(i, Vector3(1.0, sc, 1.0))
