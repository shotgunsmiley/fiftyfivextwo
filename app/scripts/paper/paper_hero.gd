extends "res://scripts/hero.gd"
# Paper-cutout person (paper style). Everyone in the game uses this when the art style is PAPER:
# you, other players, bots, townsfolk, shopkeepers and duel opponents. Each person picks pieces
# (face, hair, hat, top, sleeves, legs, armour, tool) from one shared atlas (gen/paper/people.py)
# and tints skin, hair and clothes with their own colours, so no two need their own art.
#
# The game's own body (hero.gd) still runs underneath: every pivot, pose, tween, walk and run cycle,
# swing, duel move and the hooks other scripts use (parts["pickaxe"], parts["arm_r"], ...) are
# unchanged, only its meshes are removed. Each frame the 3D pose is projected onto a flat card that
# turns to face the camera, and drives one skinned mesh of illustrated paper pieces (one draw call).
#
# Five views are drawn (front, front 3/4, side, back 3/4, back); the other three are mirrors.
# Changing view plays a quick paper flip. When the camera looks steeply down, the card leans back.

const ATLAS := preload("res://paper/atlas_people.png")
const MASK := preload("res://paper/people_mask.png")
const RIG_PATH := "res://paper/people.json"
const PAPER_SHADER := preload("res://shaders/paper_people.gdshader")
const BONES := ["pelvis", "torso", "head", "uparm_r", "uparm_l", "forearm_r", "forearm_l",
	"thigh_r", "thigh_l", "shin_r", "shin_l", "foot_r", "foot_l", "tool"]
const VIEWS := [-135, -90, -45, 0, 45, 90, 135, 180]
const LAYER_GAP := 0.004       # metres between paper layers (keeps them from z-fighting)
const HYSTERESIS := 7.0        # degrees past a view's edge before it changes (no flicker while turning)
const FLIP_TIME := 0.15
const COS_SHADER := preload("res://shaders/paper_cos.gdshader")
const COS_INK := preload("res://shaders/paper_cos_ink.gdshader")
const WEAR_DEPTH := 0.18       # wardrobe pieces keep this share of their depth when pressed flat
# appearance numbers -> drawn pieces (same meaning as hero.gd's kit)
const FACES := ["plain", "freckles", "moustache", "beard", "scar", "grand"]
const HAIRS := ["crop", "long", "braid", "mohawk", "swept", "", "ponytail", "bun"]

static var _rig = null
static var _meshes := {}         # "pieces signature|view" -> ArrayMesh, shared by everyone who looks alike
static var _skin: Skin = null
static var _mats: Array = []     # WeakRefs to every paper person's material (the time-of-day tint)
static var _tint := Color(1, 1, 1)
static var _bone_z := {}         # mesh key -> {bone index: front-most layer depth on that bone}
static var _cos_mat: ShaderMaterial = null

var paper: Node3D = null
var pskel: Skeleton3D = null       # (1.6 hero.gd already has its own skel)
var pmesh: MeshInstance3D = null
var pmat: ShaderMaterial = null
var wear_cap := false              # the player's miner's cap (set before build)
var pieces: Array = []             # piece keys this person wears, e.g. "head.m_beard"
var sig := ""
var view := 0
var _pending_view := 0
var _flip_t := 1.0
var _flip_min := 1.0
var _swapped := true
var _bone_nodes := {}
var _a := 0.0                   # radians of the drawn view
var lean_deg := 0.0
var _look := {}
var _flat := {}                    # bone -> Node3D that presses wardrobe pieces onto the card
var _wear_hides_hair := false
var _wear_hides_tool := false
var _wear_hides_hat := false


func _init() -> void:
	step_anim = false           # fluid motion: no held 15 fps poses


func build(appearance: Dictionary, tier: String) -> void:
	# the paper puppet follows the classic pivot body (1.6's skinned body is not built underneath)
	var was: bool = force_classic
	force_classic = true
	super.build(appearance, tier)
	force_classic = was
	_look = appearance
	# keep the invisible body for the animation; drop its 3D meshes
	for k in parts:
		for c in (parts[k] as Node3D).get_children():
			if c is MeshInstance3D:
				c.queue_free()
	pick_mesh = null
	_make_paper()


# Wardrobe pieces (every generated hat, cape, vest, belt, bracer and pick): the same 3D pieces the
# classic body wears, pressed flat onto the card at their bone, painted and inked like paper.
func _apply_wear(gen: int) -> void:
	if wear_views.is_empty() or paper == null:
		return
	var missing := false
	for v in wear_views:
		if not COS.ready_for(v, body):
			missing = true
	if missing:
		await COS.fetch(wear_views, body)
		if gen != _wear_gen or not is_instance_valid(self) or paper == null:
			return
	var hides_hair := false
	var hides_tool := false
	var hides_hat := false
	for v in wear_views:
		var made: Array = COS.instances(v, body, _ov)
		for e in made:
			var bone: String = {"head_wear": "head", "pickaxe": "tool", "sword": "tool", "hair": "head", "beard": "head"}.get(str(e[0]), str(e[0]))
			if not bone in BONES:
				(e[1] as Node).queue_free()
				continue
			var mi: MeshInstance3D = e[1]
			_paperize(mi)
			_flat_for(bone).add_child(mi)
			wear_nodes.append(mi)
		if bool(v.get("hides_hair", false)):
			hides_hair = true
		if str(v.get("slot", "")) == "tool":
			hides_tool = true
		if str(v.get("slot", "")) == "head":
			hides_hat = true            # a wardrobe hat replaces the miner's cap
	if hides_hair != _wear_hides_hair or hides_tool != _wear_hides_tool or hides_hat != _wear_hides_hat:
		_wear_hides_hair = hides_hair
		_wear_hides_tool = hides_tool
		_wear_hides_hat = hides_hat
		_set_pieces()
		pmesh.mesh = _mesh_for(view)
	_place_flats()
	if wear_glow != "":
		set_light = OmniLight3D.new()
		set_light.light_color = Color(wear_glow)
		set_light.omni_range = 2.4
		set_light.light_energy = 0.7
		set_light.position = Vector3(0, 1.3, 0.2)
		add_child(set_light)
		if wear_title != "" and show_title:
			var lb := Label3D.new()
			lb.text = wear_title
			lb.billboard = BaseMaterial3D.BILLBOARD_ENABLED
			lb.font_size = 40
			lb.pixel_size = 0.0045
			lb.outline_size = 10
			lb.modulate = Color(wear_glow).lightened(0.35)
			lb.outline_modulate = Color(0, 0, 0, 0.85)
			lb.position = Vector3(0, 2.18, 0)
			add_child(lb)
			wear_nodes.append(lb)


func set_wear(views: Array, title: String = "", glow: String = "") -> void:
	if _wear_hides_hair or _wear_hides_tool or _wear_hides_hat:
		_wear_hides_hair = false
		_wear_hides_tool = false
		_wear_hides_hat = false
		if paper != null:
			_set_pieces()
			pmesh.mesh = _mesh_for(view)
	super.set_wear(views, title, glow)


static func _cos_material() -> ShaderMaterial:
	if _cos_mat == null:
		_cos_mat = ShaderMaterial.new()
		_cos_mat.shader = COS_SHADER
		var ink := ShaderMaterial.new()
		ink.shader = COS_INK
		_cos_mat.next_pass = ink
		_mats.append(weakref(_cos_mat))
		_cos_mat.set_shader_parameter("tint", _tint)
	return _cos_mat


func _paperize(mi: MeshInstance3D) -> void:
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	var m: Mesh = mi.mesh
	if m == null:
		return
	for i in m.get_surface_count():
		var sm = mi.get_surface_override_material(i)
		if sm == null:
			sm = m.surface_get_material(i)
		if sm is StandardMaterial3D:
			continue                    # glowing bits (lamps, crystals) keep glowing
		mi.set_surface_override_material(i, _cos_material())


func _flat_for(bone: String) -> Node3D:
	if _flat.has(bone) and is_instance_valid(_flat[bone]):
		return _flat[bone]
	var at := BoneAttachment3D.new()
	at.bone_name = bone
	pskel.add_child(at)
	var f := Node3D.new()
	at.add_child(f)
	_flat[bone] = f
	return f


# Presses each bone's wardrobe pieces onto the card for the drawn view: across the screen they keep
# their shape, their depth is squashed to a sliver just in front of the bone's own paper piece.
func _place_flats() -> void:
	if _flat.is_empty():
		return
	var a := deg_to_rad(float(view))
	var ca := cos(a)
	var sa := sin(a)
	var zs: Dictionary = _bone_z.get(sig + "|" + str(view), {})
	for bone in _flat:
		var f: Node3D = _flat[bone]
		if not is_instance_valid(f):
			continue
		var bi := BONES.find(bone)
		var z0: float = float(zs.get(bi, 0.0)) + 0.003
		var bas := Basis(Vector3(-ca, 0, WEAR_DEPTH * sa), Vector3(0, 1, 0), Vector3(-sa, 0, -WEAR_DEPTH * ca))
		if bone == "tool":
			bas = bas * Basis(Vector3.RIGHT, PI)     # the classic pick points up its node; the paper one hangs down
		f.transform = Transform3D(bas, Vector3(0, 0, z0))


static func _load_rig() -> void:
	if _rig != null:
		return
	var f := FileAccess.open(RIG_PATH, FileAccess.READ)
	_rig = JSON.parse_string(f.get_as_text())
	_skin = Skin.new()
	for i in BONES.size():
		_skin.add_bind(i, Transform3D.IDENTITY)


# The time of day tints every paper person (gfx.gd calls this with the sky).
static func set_tint(c: Color) -> void:
	_tint = c
	var keep := []
	for w in _mats:
		var m = w.get_ref()
		if m != null:
			m.set_shader_parameter("tint", c)
			keep.append(w)
	_mats = keep


# Which paper pieces this person wears, from the same appearance numbers the classic body uses.
static func pieces_for(look: Dictionary, tool_kind: String, cap: bool) -> Array:
	var b := "f" if int(look.get("body", 0)) == 1 else "m"
	var face: String = FACES[posmod(int(look.get("face", 0)), FACES.size())]
	if b == "f" and not face in ["plain", "freckles", "scar"]:
		face = "plain"
	var hair: String = HAIRS[posmod(int(look.get("hair_style", 0)), HAIRS.size())]
	var top: String = TOPS[posmod(int(look.get("top", 0)), TOPS.size())]
	if b == "m" and top == "bodice":
		top = "vest"
	var gear: Array = look.get("gear", []) if typeof(look.get("gear", [])) == TYPE_ARRAY else []
	var hat := ""
	if gear.has("hood"):
		hat = "hood"
	elif gear.has("helm"):
		hat = "helm"
	elif cap or str(look.get("role", "")) == "worker":
		hat = "cap"
	var out := ["head.%s_%s" % [b, face], "torso.%s_%s" % [b, top], "pelvis." + b]
	if hat != "":
		out.append("hat.%s_%s" % [b, hat])
		if hat == "cap" and hair != "":
			if hair in ["mohawk", "swept", "bun"]:
				hair = "crop"
			out.append("hair.%s_%s" % [b, hair])
	elif hair != "":
		out.append("hair.%s_%s" % [b, hair])
	if b == "f" and int(look.get("legs", 0)) == 1:
		out.append("skirt.f_skirt")
	elif top == "long":
		out.append("skirt.%s_hem" % b)
	var up := "short" if top in ["tee", "bodice"] else "long"
	var low: String = {"tee": "bare", "bodice": "bare", "long": "long", "vest": "rolled"}[top]
	for side in ["r", "l"]:
		out.append("uparm_%s.%s_%s" % [side, b, up])
		out.append("forearm_%s.%s_%s" % [side, b, low])
		out.append("thigh_%s.%s" % [side, b])
		out.append("shin_%s.%s" % [side, b])
		out.append("foot_%s.%s" % [side, b])
		if gear.has("pauldrons"):
			out.append("pad_%s.%s" % [side, b])
		if gear.has("vambraces"):
			out.append("guard_%s.%s" % [side, b])
	if gear.has("breastplate"):
		out.append("armor.%s_plate" % b)
	if tool_kind in ["pickaxe", "sword", "rod"]:
		out.append("tool." + tool_kind)
	return out


static func _swap(n: String) -> String:
	if n.ends_with("_r"):
		return n.left(-2) + "_l"
	if n.ends_with("_l"):
		return n.left(-2) + "_r"
	return n


# One mesh per look and view, shared by everyone who looks alike. A piece's quad sits around its
# joint at the origin and is skinned 100% to its bone, so the bone pose alone places it.
static func mesh_for(pcs: Array, key: String, v: int) -> ArrayMesh:
	var mk := key + "|" + str(v)
	if _meshes.has(mk):
		return _meshes[mk]
	_load_rig()
	var mirrored := v < 0
	var av := absi(v)
	var ppm: float = float(_rig["ppm"])
	var aw: float = float(_rig["atlas"][0])
	var ah: float = float(_rig["atlas"][1])
	var layers: Dictionary = _rig["layers"]
	var all: Dictionary = _rig["pieces"]
	var order: Array = (_rig["order"][str(av)] as Array).duplicate()
	if mirrored and order.has("tool"):
		# the tool stays in the right hand, which is now the far one
		order.erase("tool")
		order.insert(order.find("forearm_l"), "tool")
	var by_layer := {}
	for pk in pcs:
		if layers.has(pk):
			by_layer[str(layers[pk][0])] = pk
	var verts := PackedVector3Array()
	var uvs := PackedVector2Array()
	var bones := PackedInt32Array()
	var weights := PackedFloat32Array()
	var idx := PackedInt32Array()
	var li := 0
	var bz := {}
	for layer in order:
		if not by_layer.has(layer):
			continue
		var pk: String = by_layer[layer]
		var ak := "%s@%d" % [pk, av]
		if not all.has(ak):
			continue                    # hidden in this view (hair behind a head...)
		var bone: String = str(layers[pk][1])
		if mirrored:
			bone = _swap(bone)
		var e: Array = all[ak]
		var x0: float = -float(e[4]) / ppm
		var x1: float = (float(e[2]) - float(e[4])) / ppm
		var y0: float = -(float(e[3]) - float(e[5])) / ppm
		var y1: float = float(e[5]) / ppm
		var u0: float = float(e[0]) / aw
		var u1: float = (float(e[0]) + float(e[2])) / aw
		var v0: float = float(e[1]) / ah
		var v1: float = (float(e[1]) + float(e[3])) / ah
		if mirrored:
			var t := x0
			x0 = -x1
			x1 = -t
			var tu := u0
			u0 = u1
			u1 = tu
		var z := li * LAYER_GAP
		li += 1
		var b := BONES.find(bone)
		bz[b] = z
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
	if not verts.is_empty():
		m.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr)
	_meshes[mk] = m
	_bone_z[mk] = bz
	return m


func _mesh_for(v: int) -> ArrayMesh:
	return mesh_for(pieces, sig, v)


func _set_pieces() -> void:
	var tk: String = tool if (tool == "rod" or not _wear_hides_tool) else "none"
	pieces = pieces_for(_look, tk, wear_cap and not (_wear_hides_hair or _wear_hides_hat))
	if _flat.has("tool") and is_instance_valid(_flat["tool"]):
		_flat["tool"].visible = tool != "rod"      # a wardrobe pickaxe waits while the rod is out
	if _wear_hides_hair:
		pieces = pieces.filter(func(k): return not (k.begins_with("hair.") or k.begins_with("hat.")))
	elif _wear_hides_hat:
		pieces = pieces.filter(func(k): return not k.begins_with("hat."))
	var sorted := pieces.duplicate()
	sorted.sort()
	sig = ",".join(sorted)


func _make_material() -> void:
	pmat = ShaderMaterial.new()
	pmat.shader = PAPER_SHADER
	pmat.set_shader_parameter("atlas", ATLAS)
	pmat.set_shader_parameter("mask", MASK)
	pmat.set_shader_parameter("tint", _tint)
	var S: Dictionary = MD.SLOTS
	var cols := {"c_skin": "skin", "c_hair": "hair", "c_shirt": "shirt", "c_pants": "pants", "c_accent": "accent", "c_metal": "pick"}
	for u in cols:
		var slot := int(S[cols[u]])
		if _ov.has(slot):
			pmat.set_shader_parameter(u, _ov[slot])
	_mats.append(weakref(pmat))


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
	_set_pieces()
	_make_material()
	pmesh.material_override = pmat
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
		var old := sig
		_set_pieces()
		if sig != old:
			pmesh.mesh = _mesh_for(view)


# Where the fishing line leaves the paper rod (world.gd draws the line from here).
const ROD_LEN := 1.25


func rod_tip() -> Vector3:
	var i := BONES.find("tool")
	if pskel == null or tool != "rod":
		return global_position + Vector3(0, 1.5, 0)
	return pskel.global_transform * pskel.get_bone_global_pose(i) * Vector3(0, -ROD_LEN, 0)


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
			_place_flats()
	elif not _swapped:
		_swapped = true
		view = _pending_view
		pmesh.mesh = _mesh_for(view)
		_place_flats()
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
