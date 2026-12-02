extends Node3D
# An adventurer (the player, a townsperson or a duel opponent).
# v1.2: built from the character kit (gen/hero_kit.py): sculpted faceted body parts, one rigid
# bone each (pelvis, torso, head, arms, legs, feet), male or female, with swappable tops,
# trousers or a skirt, hairstyles and facial hair.
# Walking and running are 8-key cycles sampled at a stepped 15 fps; the legs (lower layer) and
# the arms/torso (upper layer) are posed separately so a swing or emote can play over a walk.
# Other animations: idle, pickaxe swing, cheer, stumble, emotes, and for Quickdraw duels:
# draw sword, en-garde, lunge-strike, knocked down, get up, victory.

signal impact

const MD = preload("res://scripts/model_data.gd")
const MB = preload("res://scripts/mesh_builder.gd")
const COS = preload("res://scripts/cosmetics.gd")
const KIT = preload("res://scripts/char_kit.gd")
const KIT_SHADER = preload("res://shaders/hero.gdshader")
const KIT_SOLID_SHADER = preload("res://shaders/hero_solid.gdshader")
const ANIM_FPS := 15.0
# appearance slot -> kit piece. hair_style keeps its old meaning for 0-3 (crop, long, braid, mohawk).
const HAIR_KIT := [2, 3, 7, 6, 0, 1, 4, 5]      # crop, long, braid, mohawk, swept, bald, ponytail, bun
const FACE_KIT := [0, 5, 3, 1, 4, 2]            # plain, freckles, moustache, short beard, scar, grand beard
const TOPS := ["tee", "long", "vest", "bodice"]
const LEGS := ["trousers", "skirt"]
# 8 keys per cycle for the left leg (the right leg runs 4 keys later). Degrees; lift in metres.
# Walk keys (left leg): 0 heel strike, 1 loading (the knee gives), 2 mid stance, 3 heel rise,
# 4 push-off (the other heel lands), 5 toe-off with the knee folding, 6 mid swing, 7 reach.
const WALK := {"thigh": [27, 21, 6, -9, -20, -10, 14, 27], "knee": [3, 17, 7, 5, 22, 50, 40, 8],
	"foot": [16, 0, 0, -6, -24, -18, 2, 12], "lift": [0, 0, 0, 0, 0, 0, 0, 0], "lean": -4.0, "arm": 0.8, "elbow": 14.0, "elbow_k": 0.5, "stride": 1.62}
const RUN := {"thigh": [38, 20, -10, -32, -22, 20, 52, 48], "knee": [20, 42, 22, 40, 95, 105, 65, 30],
	"foot": [8, 0, -25, -40, -20, 0, 10, 10], "lift": [0, 0, 0.02, 0.07, 0, 0, 0.02, 0.07], "lean": -12.0, "arm": 0.95, "elbow": 80.0, "elbow_k": 0.3, "stride": 2.0}
const SOLE := [Vector3(0, -0.09, 0.07), Vector3(0, -0.09, -0.08)]   # heel and ball of each boot (foot space)

var parts := {}
var walking := false
var swinging := false
var acting := false
var walk_t := 0.0           # seconds into the walk/run cycle (classic characters)
var walk_phase := 0.0       # 1.6: where the stride is, 0..1, driven by the ground actually covered
var _last_xz := Vector2.INF
var _still_t := 0.0         # how long a "walking" character has not moved (previews walk on the spot)
var _settle := 0.0          # 1.6: the weight settling after a stop, counts down from 1
var _carry := 0.0           # 1.6: 0 = pickaxe hanging (rest, mining), 1 = carried for walking
var _yaw_goal := NAN        # 1.6: walkers turn toward this instead of snapping
var move_speed := 1.6       # metres per second while walking; picks walk or run and the cycle length
var hip_y := 0.95           # pelvis height at rest
var body := "m"
var idle_t := 0.0
var torso_y := 0.0
var pick_light: OmniLight3D = null
var pick_tier := "starter"
var tool := "pickaxe"        # "pickaxe", "sword" or "none"
var stance := false          # holding the en-garde pose (duels)
var home_yaw := 0.0          # facing to return to after a duel knockdown
var shadow: MeshInstance3D = null    # soft round shadow on the ground (stays flat when the body falls)
var glow_light: OmniLight3D = null   # rhythm glow on the tool / duel win-streak glow on the sword
const CREW_COLORS := ["#3f7a6e", "#b8902e", "#a8552a", "#6e4e9a", "#2e6fb0", "#b03a3a", "#3a8a3a", "#d0d0c8"]
# v1.3 wardrobe: worn cosmetics (from appearance["wear"]), the full-set glow and title, mannequins
var wear_views := []
var wear_nodes := []
var wear_title := ""
var wear_glow := ""
const SIT_THIGH := 85.0
const SIT_KNEE := 85.0
const SIT_ARM := 25.0
const SIT_ELBOW := 40.0
var seated := false          # 1.4 town life: sitting on a bench
var still := false           # mannequins: no idle sway
var show_title := true
var step_anim := true         # held 15 fps poses (the classic rhythm); paper style turns it off
var pick_mesh: MeshInstance3D = null
var set_light: OmniLight3D = null
var _ov := {}
var _wear_gen := 0
# 1.6 skinned characters (char_kit.gd): one skinned mesh per LOD driven by the pivots above
var skinned := false
var skel: Skeleton3D = null
var body_lod: Array = []          # [near MeshInstance3D, far MeshInstance3D]
var _bone_idx := {}
var _look_names: Array = []
var _look_mat: ShaderMaterial = null
var hair_hidden := false
var gear: Array = []              # armour pieces worn (NPC guards, champions): pauldrons, breastplate, ...
var role := ""                    # 1.6 townsfolk roles: "traveler", "rogue", "guard", "worker" (posture)
# 1.6: how each role carries itself: forward lean (deg), arm swing share, head pitch (deg), knee give
const POSTURE := {"traveler": [-6.0, 0.65, 7.0, 0.0], "rogue": [-4.0, 0.7, 2.0, 5.0], "guard": [1.5, 0.55, -2.0, 0.0],
	"worker": [-2.0, 0.85, 0.0, 2.0]}
static var force_classic := false
var _sync_phase := false     # benchmarks: build the 1.5 characters instead of the 1.6 kit
static var _shadow_mat: StandardMaterial3D = null
static var _kit_mat: ShaderMaterial = null
static var _kit_solid: ShaderMaterial = null


func build(appearance: Dictionary, tier: String) -> void:
	for c in get_children():
		if c is OmniLight3D and c.get_parent() == self and c != pick_light:
			continue          # the world's miner lamp lives on the hero; keep it across rebuilds
		remove_child(c)
		c.queue_free()
	parts.clear()
	pick_light = null
	pick_tier = tier
	var A: Dictionary = MD.APPEARANCE
	var slots: Dictionary = MD.SLOTS
	var picks: Dictionary = A["pick"]
	var ov := {
		int(slots["skin"]): Color(A["skin"][_pick(appearance, "skin", A["skin"].size())]),
		int(slots["hair"]): Color(A["hair_color"][_pick(appearance, "hair_color", A["hair_color"].size())]),
		int(slots["shirt"]): Color(A["shirt"][_pick(appearance, "shirt", A["shirt"].size())]),
		int(slots["pants"]): Color(A["pants"][_pick(appearance, "pants", A["pants"].size())]),
		int(slots["accent"]): Color(CREW_COLORS[int(appearance["crew_color"])]) if int(appearance.get("crew_color", -1)) >= 0 and int(appearance.get("crew_color", -1)) < CREW_COLORS.size() else Color(A["accent"][_pick(appearance, "accent", A["accent"].size())]),
		int(slots["pick"]): Color(picks.get(tier, picks["starter"])),
	}
	if appearance.has("skin_col"):           # mannequins: pale carved wood
		ov[int(slots["skin"])] = Color(str(appearance["skin_col"]))
	# shaded skin (nostrils, inner ears, lid creases) and lips follow the chosen skin tone
	var sk: Color = ov[int(slots["skin"])]
	ov[MD.SKIN_D] = Color(sk.r * 0.74, sk.g * 0.62, sk.b * 0.58)
	ov[MD.LIP] = sk.lerp(Color("#9a4048"), 0.38).darkened(0.08)
	_ov = ov
	body = "f" if int(appearance.get("body", 0)) == 1 else "m"
	var top: String = TOPS[_pick(appearance, "top", TOPS.size())]
	var legs: String = LEGS[_pick(appearance, "legs", LEGS.size())]
	var rig: Dictionary = MD.KIT_RIG[body]
	skinned = KIT.available() and not force_classic
	skel = null
	body_lod = []
	hair_hidden = false
	var ga = appearance.get("gear", [])
	gear = ga if typeof(ga) == TYPE_ARRAY else []
	role = str(appearance.get("role", ""))
	if appearance.has("tool"):
		tool = str(appearance["tool"])
	for part in rig:
		var e: Array = rig[part]
		var kind: String = e[0]
		var pivot := Node3D.new()
		pivot.name = part
		var off: Array = e[2]
		pivot.position = Vector3(off[0], off[1], off[2])
		if e[1] == "":
			add_child(pivot)
		else:
			parts[e[1]].add_child(pivot)
		parts[part] = pivot
		var side: String = part.right(1) if part.ends_with("_l") or part.ends_with("_r") else ""
		var model := ""
		match kind:
			"pelvis": model = "kit%s_pelvis_%s" % [body, legs]
			"torso": model = "kit%s_torso_%s" % [body, top]
			"head": model = "kit%s_head" % body
			"hair": model = "kit_hair%d" % HAIR_KIT[_pick(appearance, "hair_style", HAIR_KIT.size())]
			"beard": model = "kit_beard%d" % FACE_KIT[_pick(appearance, "face", FACE_KIT.size())]
			"skirt": model = "kit%s_skirt_%s" % [body, part.right(1)] if legs == "skirt" else ""
			"uparm", "forearm": model = "kit%s_%s_%s_%s" % [body, kind, top, side]
			_: model = "kit%s_%s_%s" % [body, kind, side]
		if model != "" and not skinned and str(MD.MODELS[model]["c"]) != "":
			var mi := MB.instance(model, ov, true)
			mi.material_override = _kit_material() if kind in ["hair", "beard", "skirt"] else _kit_solid_material()
			pivot.add_child(mi)
	# tools hang from the right fist (the old rig's tool models, unchanged)
	for t in ["pickaxe", "sword"]:
		var pv := Node3D.new()
		pv.name = t
		pv.position = Vector3(0, -0.31 if body == "m" else -0.295, -0.012)
		parts["forearm_r"].add_child(pv)
		var tm: MeshInstance3D
		if skinned:
			tm = MeshInstance3D.new()
			tm.mesh = KIT.tool_mesh("tool_" + t)
		else:
			tm = MB.instance("hero_" + t, ov, true)
			tm.material_override = _kit_solid_material()
		pv.add_child(tm)
		parts[t] = pv
		if t == "pickaxe":
			pick_mesh = tm
	if skinned:
		# true-to-life head size; hats and helmets from the wardrobe sit on a scaled mount
		var hw := Node3D.new()
		hw.name = "head_wear"
		hw.scale = Vector3.ONE * 0.84
		hw.position = Vector3(0, -0.012 if body == "m" else -0.035, 0.004)
		parts["head"].add_child(hw)
		parts["head_wear"] = hw
		_build_skinned(appearance, top, legs)
		for t in ["pickaxe", "sword"]:
			(parts[t].get_child(0) as MeshInstance3D).material_override = _look_mat
	else:
		# a bigger head, the old-school way: faces and hats read from the gameplay camera
		parts["head"].scale = Vector3.ONE * 1.12
	# names older code uses
	parts["arm_r"] = parts["uparm_r"]
	parts["arm_l"] = parts["uparm_l"]
	parts["leg_l"] = parts["thigh_l"]
	parts["leg_r"] = parts["thigh_r"]
	hip_y = parts["pelvis"].position.y
	torso_y = parts["torso"].position.y
	if tier == "crystal" or tier == "void":
		pick_light = OmniLight3D.new()
		pick_light.light_color = Color("#5fe0cf") if tier == "crystal" else Color("#a979f0")
		pick_light.omni_range = 1.6
		pick_light.light_energy = 0.8
		pick_light.position = Vector3(0, 0.7, 0)
		parts["pickaxe"].add_child(pick_light)
	set_tool(tool)
	_rest_pose()
	_make_shadow()
	glow_light = null
	set_light = null
	still = bool(appearance.get("mannequin", false))
	if still:
		for k in ["hair", "beard"]:
			for c in parts[k].get_children():
				c.visible = false
		if skinned:
			_set_hair_hidden(true)
	var wv = appearance.get("wear", [])
	wear_views = wv if typeof(wv) == TYPE_ARRAY else []
	wear_title = str(appearance.get("set_title", ""))
	wear_glow = str(appearance.get("set_glow", ""))
	_wear_gen += 1
	wear_nodes.clear()
	_apply_wear(_wear_gen)


# ------------------------------------------------------------------ wardrobe
# Hang each worn piece on its bone. Meshes come from the server the first time (cached after).
func _apply_wear(gen: int) -> void:
	if wear_views.is_empty():
		return
	var missing := false
	for v in wear_views:
		if not COS.ready_for(v, body):
			missing = true
	if missing:
		await COS.fetch(wear_views, body)
		if gen != _wear_gen or not is_instance_valid(self) or not parts.has("torso"):
			return
	for v in wear_views:
		var made: Array = COS.instances(v, body, _ov)
		if made.is_empty():
			continue
		for e in made:
			var bone: String = e[0]
			if bone == "head" and parts.has("head_wear"):
				bone = "head_wear"
			if parts.has(bone):
				parts[bone].add_child(e[1])
				wear_nodes.append(e[1])
		if bool(v.get("hides_hair", false)):
			for c in parts["hair"].get_children():
				c.visible = false
			if skinned:
				_set_hair_hidden(true)
		if str(v.get("slot", "")) == "tool" and pick_mesh != null:
			pick_mesh.visible = false
	if wear_glow != "":
		set_light = OmniLight3D.new()
		set_light.light_color = Color(wear_glow)
		set_light.omni_range = 2.4
		set_light.light_energy = 0.7
		set_light.position = Vector3(0, 0.2, -0.45)
		parts["torso"].add_child(set_light)
		if wear_title != "" and show_title:
			var lb := Label3D.new()
			lb.text = wear_title
			lb.billboard = BaseMaterial3D.BILLBOARD_ENABLED
			lb.font_size = 40
			lb.pixel_size = 0.0045
			lb.outline_size = 10
			lb.modulate = Color(wear_glow).lightened(0.35)
			lb.outline_modulate = Color(0, 0, 0, 0.85)
			lb.no_depth_test = false
			lb.position = Vector3(0, 2.18, 0)
			add_child(lb)
			wear_nodes.append(lb)


# Wear a different set of pieces without rebuilding the body (the Wardrobe and try-on use this).
func set_wear(views: Array, title: String = "", glow: String = "") -> void:
	for n in wear_nodes:
		if is_instance_valid(n):
			n.queue_free()
	wear_nodes.clear()
	if set_light != null and is_instance_valid(set_light):
		set_light.queue_free()
	set_light = null
	for c in parts["hair"].get_children():
		c.visible = not still
	if skinned:
		_set_hair_hidden(still)
	if pick_mesh != null:
		pick_mesh.visible = true
	wear_views = views
	wear_title = title
	wear_glow = glow
	_wear_gen += 1
	_apply_wear(_wear_gen)


# ------------------------------------------------------------------ 1.6 skinned body
func _build_skinned(appearance: Dictionary, top: String, legs: String) -> void:
	var A: Dictionary = MD.APPEARANCE
	var hs := _pick(appearance, "hair_style", HAIR_KIT.size())
	var face := _pick(appearance, "face", FACE_KIT.size())
	var names := ["%s_head" % body, "%s_hands" % body, "%s_top_%s" % [body, top], "%s_legs_%s" % [body, legs], "%s_boots" % body]
	if face in [2, 3, 5]:
		names.append("%s_beard%d" % [body, face])
	for g in gear:
		names.append("%s_gear_%s" % [body, str(g)])
	var hair_piece := "%s_hair%d" % [body, hs]
	_look_names = names
	var slots: Dictionary = MD.SLOTS
	var tints := {"skin": _ov[int(slots["skin"])], "hair": _ov[int(slots["hair"])], "shirt": _ov[int(slots["shirt"])],
		"pants": _ov[int(slots["pants"])], "accent": _ov[int(slots["accent"])], "metal": _ov[int(slots["pick"])]}
	_look_mat = KIT.material(tints)
	skel = KIT.make_skeleton(body)
	add_child(skel)
	_bone_idx.clear()
	var bn: Array = KIT.bones()
	for i in range(bn.size()):
		_bone_idx[str(bn[i])] = i
	body_lod = []
	for lod in [0, 1]:
		var mi := MeshInstance3D.new()
		mi.name = "body_lod%d" % lod
		mi.skin = KIT.skin(body)
		mi.material_override = _look_mat
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		skel.add_child(mi)
		mi.skeleton = NodePath("..")
		if lod == 0:
			mi.visibility_range_end = KIT.LOD_DIST
			mi.visibility_range_end_margin = 1.0
		else:
			mi.visibility_range_begin = KIT.LOD_DIST
			mi.visibility_range_begin_margin = 1.0
		body_lod.append(mi)
	set_meta("hair_piece", hair_piece)
	_refresh_body_mesh()
	KIT.sync(skel, parts, self, _bone_idx)


func _refresh_body_mesh() -> void:
	if body_lod.is_empty():
		return
	var names := _look_names.duplicate()
	var hp := str(get_meta("hair_piece", ""))
	# a helm or hood covers the hair (the hair shells would push through it otherwise)
	var covered := gear.has("helm") or gear.has("hood")
	if not hair_hidden and not covered and KIT.has_piece(hp):
		names.insert(2, hp)
	for lod in [0, 1]:
		(body_lod[lod] as MeshInstance3D).mesh = KIT.look_mesh(names, lod)


func _set_hair_hidden(on: bool) -> void:
	if not skinned or on == hair_hidden:
		return
	hair_hidden = on
	_refresh_body_mesh()


# Triangles drawn for this character at a LOD (for the benchmark).
func tri_count(lod: int = 0) -> int:
	if body_lod.is_empty():
		return 0
	var m: ArrayMesh = (body_lod[lod] as MeshInstance3D).mesh
	return m.surface_get_array_index_len(0) / 3 if m != null and m.get_surface_count() > 0 else 0


# A soft glow on the held tool: rhythm on the pickaxe, a win streak on the sword.
static func _kit_material() -> ShaderMaterial:
	if _kit_mat == null:
		_kit_mat = ShaderMaterial.new()
		_kit_mat.shader = KIT_SHADER
	return _kit_mat


static func _kit_solid_material() -> ShaderMaterial:
	if _kit_solid == null:
		_kit_solid = ShaderMaterial.new()
		_kit_solid.shader = KIT_SOLID_SHADER
	return _kit_solid


func set_glow(on: bool, color: Color = Color("#ffd36b")) -> void:
	var holder: String = "sword" if tool == "sword" else "pickaxe"
	if not parts.has(holder):
		return
	if on:
		if glow_light == null or not is_instance_valid(glow_light):
			glow_light = OmniLight3D.new()
			glow_light.omni_range = 1.4
			glow_light.position = Vector3(0, 0.6, 0)
			parts[holder].add_child(glow_light)
		glow_light.light_color = color
		glow_light.light_energy = 1.6
	elif glow_light != null and is_instance_valid(glow_light):
		glow_light.queue_free()
		glow_light = null


# A soft dark disc under the feet: grounds the character the way old-school games did.
func _make_shadow() -> void:
	if _shadow_mat == null:
		var g := Gradient.new()
		g.set_color(0, Color(0, 0, 0, 0.55))
		g.set_color(1, Color(0, 0, 0, 0.0))
		g.add_point(0.55, Color(0, 0, 0, 0.42))
		var tex := GradientTexture2D.new()
		tex.gradient = g
		tex.fill = GradientTexture2D.FILL_RADIAL
		tex.fill_from = Vector2(0.5, 0.5)
		tex.fill_to = Vector2(1.0, 0.5)
		tex.width = 64
		tex.height = 64
		_shadow_mat = StandardMaterial3D.new()
		_shadow_mat.albedo_texture = tex
		_shadow_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
		_shadow_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		_shadow_mat.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
		_shadow_mat.render_priority = -1
	shadow = MeshInstance3D.new()
	var q := QuadMesh.new()
	q.size = Vector2(1.0, 1.0)
	q.orientation = PlaneMesh.FACE_Y
	shadow.mesh = q
	shadow.material_override = _shadow_mat
	shadow.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	shadow.top_level = true
	add_child(shadow)
	_follow_shadow()


func _follow_shadow() -> void:
	if shadow == null or not is_inside_tree():
		return
	var gp := global_position
	# a body lying on the ground (duel knockdown) casts a longer shadow
	var lying := absf(rotation.x) > 0.6
	shadow.global_position = Vector3(gp.x, (gp.y if absf(rotation.x) < 0.6 else 0.0) + 0.03, gp.z)
	if lying:
		shadow.global_position += Vector3(sin(rotation.y), 0, cos(rotation.y)) * 0.85
	shadow.scale = Vector3(1.0, 1.0, 1.9) if lying else Vector3.ONE
	shadow.rotation = Vector3(0, rotation.y, 0)


func _pick(appearance: Dictionary, key: String, count: int) -> int:
	return clampi(int(appearance.get(key, 0)), 0, count - 1)


const ROD_TILT := -0.55
const ROD_OUT := -0.3


func set_tool(kind: String) -> void:
	tool = kind
	if parts.has("pickaxe"):
		parts["pickaxe"].visible = kind == "pickaxe"
		parts["sword"].visible = kind == "sword"
		# tools hang point-down from the hand at rest
		parts["pickaxe"].rotation = Vector3(PI, 0, 0)
		parts["sword"].rotation = Vector3(PI * 0.62, 0, 0)
		if kind == "rod":
			parts["pickaxe"].rotation = Vector3(ROD_TILT, 0, ROD_OUT)     # paper fishing rod: up and out over the water


# ------------------------------------------------------------------ pose helpers (degrees)
func _arms(r: float, l: float, er: float = 12.0, el: float = 12.0) -> void:
	parts["uparm_r"].rotation.x = deg_to_rad(r)
	parts["uparm_l"].rotation.x = deg_to_rad(l)
	parts["forearm_r"].rotation.x = deg_to_rad(er)
	parts["forearm_l"].rotation.x = deg_to_rad(el)


func _legs(tl: float, tr: float, kl: float = 0.0, kr: float = 0.0) -> void:
	parts["thigh_l"].rotation.x = deg_to_rad(tl)
	parts["thigh_r"].rotation.x = deg_to_rad(tr)
	parts["shin_l"].rotation.x = deg_to_rad(-kl)
	parts["shin_r"].rotation.x = deg_to_rad(-kr)
	# boots stay flat on the ground
	parts["foot_l"].rotation.x = deg_to_rad(kl - tl)
	parts["foot_r"].rotation.x = deg_to_rad(kr - tr)
	_skirt()


func _rest_pose() -> void:
	if not parts.has("torso"):
		return
	for k in ["pelvis", "torso", "head", "uparm_l", "uparm_r", "forearm_l", "forearm_r", "thigh_l", "thigh_r", "shin_l", "shin_r", "foot_l", "foot_r", "skirt_f", "skirt_b"]:
		parts[k].rotation = Vector3.ZERO
	parts["pelvis"].position.y = hip_y
	parts["pelvis"].position.x = 0.0
	parts["torso"].position.y = torso_y
	_arms(10, 10, 22, 22)
	parts["uparm_r"].rotation.z = deg_to_rad(9)
	parts["uparm_l"].rotation.z = deg_to_rad(-9)
	_stance()


# feet a little apart and turned out (the classic standing pose)
func _stance() -> void:
	parts["thigh_l"].rotation.z = deg_to_rad(-6)
	parts["thigh_r"].rotation.z = deg_to_rad(6)
	parts["foot_l"].rotation = Vector3(-parts["thigh_l"].rotation.x - parts["shin_l"].rotation.x, deg_to_rad(-12), deg_to_rad(6))
	parts["foot_r"].rotation = Vector3(-parts["thigh_r"].rotation.x - parts["shin_r"].rotation.x, deg_to_rad(12), deg_to_rad(-6))
	_skirt()


# the skirt panels follow the leg that pushes them: the front one the leg furthest forward
func _skirt() -> void:
	var a: float = parts["thigh_l"].rotation.x
	var b: float = parts["thigh_r"].rotation.x
	parts["skirt_f"].rotation.x = maxf(0.0, maxf(a, b)) * 0.85
	parts["skirt_b"].rotation.x = minf(0.0, minf(a, b)) * 0.85


func _pose_v(v: Vector4) -> void:      # tween target: (shoulder r, shoulder l, elbow r, elbow l)
	_arms(v.x, v.y, v.z, v.w)


func _cur_arms() -> Vector4:
	return Vector4(rad_to_deg(parts["uparm_r"].rotation.x), rad_to_deg(parts["uparm_l"].rotation.x),
		rad_to_deg(parts["forearm_r"].rotation.x), rad_to_deg(parts["forearm_l"].rotation.x))


# speed in metres per second: under 3 m/s is a walk, faster is a run. The cycle length follows the
# speed so the planted foot keeps pace with the ground.
func set_walking(on: bool, speed: float = 1.6) -> void:
	if on and seated:
		sit(false)
	if on != walking and skinned and parts.has("torso"):
		_snapshot()
	if on and not walking:
		# the first step: start from the left foot taking weight, the right leg about to swing
		walk_phase = 0.2
		_still_t = 0.0
	if walking and not on and skinned:
		_settle = 1.0
	walking = on
	move_speed = speed
	if on and parts.has("torso") and not skinned:
		for k in ["thigh_l", "thigh_r", "foot_l", "foot_r"]:
			parts[k].rotation = Vector3.ZERO
	if not on and parts.has("torso") and not swinging and not acting and not stance:
		_rest_pose()


# 1.6: starting and stopping blend over a few frames instead of snapping between poses
const BLEND_TIME := 0.24
const BLEND_PARTS := ["pelvis", "torso", "head", "uparm_l", "uparm_r", "forearm_l", "forearm_r", "thigh_l", "thigh_r", "shin_l", "shin_r", "foot_l", "foot_r"]
var _snap := {}
var _blend := 0.0


func _snapshot() -> void:
	_snap.clear()
	for k in BLEND_PARTS:
		_snap[k] = [parts[k].quaternion, parts[k].position]
	_blend = BLEND_TIME


func _blend_in(delta: float) -> void:
	if _blend <= 0.0 or _snap.is_empty():
		return
	_blend = maxf(0.0, _blend - delta)
	var k := smoothstep(0.0, 1.0, 1.0 - _blend / BLEND_TIME)
	for n in _snap:
		var node: Node3D = parts[n]
		node.quaternion = (_snap[n][0] as Quaternion).slerp(node.quaternion, k)
		node.position = (_snap[n][1] as Vector3).lerp(node.position, k)


static func _key(arr: Array, f: float) -> float:
	# 1.6: Catmull-Rom through the keys (smooth, no corners between poses)
	var n := arr.size()
	var i := int(floor(f)) % n
	var t: float = f - floor(f)
	var p0 := float(arr[(i - 1 + n) % n])
	var p1 := float(arr[i])
	var p2 := float(arr[(i + 1) % n])
	var p3 := float(arr[(i + 2) % n])
	var t2: float = t * t
	return 0.5 * ((2.0 * p1) + (p2 - p0) * t + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2 + (3.0 * p1 - p0 - 3.0 * p2 + p3) * t2 * t)


# One frame of the walk or run cycle. phase 0..1. upper = false leaves the arms/torso to an action.
func _cycle_pose(C: Dictionary, phase: float, upper: bool) -> void:
	var f := phase * 8.0
	var fr := f + 4.0
	var tl := _key(C["thigh"], f)
	var tr := _key(C["thigh"], fr)
	var kl := _key(C["knee"], f)
	var kr := _key(C["knee"], fr)
	if skinned and C == WALK:
		# 1.6: through stance (heel strike to push-off) the standing leg is solved so its boot slides
		# back at an even pace under the hips: matched to the stride, it stays planted on the ground
		tl = _stance_thigh(C, phase, tl, kl)
		tr = _stance_thigh(C, fmod(phase + 0.5, 1.0), tr, kr)
	parts["thigh_l"].rotation = Vector3(deg_to_rad(tl), 0, 0)
	parts["thigh_r"].rotation = Vector3(deg_to_rad(tr), 0, 0)
	parts["shin_l"].rotation = Vector3(deg_to_rad(-kl), 0, 0)
	parts["shin_r"].rotation = Vector3(deg_to_rad(-kr), 0, 0)
	parts["foot_l"].rotation = Vector3(deg_to_rad(_key(C["foot"], f) - (tl - kl)), 0, 0)
	parts["foot_r"].rotation = Vector3(deg_to_rad(_key(C["foot"], fr) - (tr - kr)), 0, 0)
	var walk := C == WALK
	if skinned:
		# weight over the standing boot: the hips shift toward it (left is -x) a little after the
		# heel lands, and the hip over the swinging leg drops a touch
		var sway := sin((phase - 0.06) * TAU)
		var shift := -sway * (0.024 if walk else 0.014)
		parts["pelvis"].position.x = shift
		parts["pelvis"].rotation = Vector3(0, deg_to_rad(tl * 0.16), -sway * (0.03 if walk else 0.02))
		# the legs stay in their tracks: the thighs take out the hip shift, turn and tilt, so a
		# planted boot does not skate sideways under the moving hips
		var pr: Vector3 = parts["pelvis"].rotation
		for sd in ["l", "r"]:
			var lean_in := -shift / 0.86 - pr.z
			parts["thigh_" + sd].rotation.y = -pr.y
			parts["thigh_" + sd].rotation.z = lean_in
			parts["foot_" + sd].rotation.z = -lean_in
	else:
		parts["pelvis"].position.x = sin(phase * TAU) * 0.008
		parts["pelvis"].rotation = Vector3(0, deg_to_rad(tl * 0.18), sin(phase * TAU) * (0.035 if C == WALK else 0.025))
	_skirt()
	if upper:
		var lean: float = C["lean"]
		var al: float = tr * float(C["arm"])
		var ar: float = tl * float(C["arm"])
		var pos: Array = POSTURE.get(role, [0.0, 1.0, 0.0, 0.0])
		if skinned and C == WALK:
			lean += float(pos[0])
			al *= float(pos[1]) / 0.8
			ar *= float(pos[1]) / 0.8
		var carry := skinned and tool == "pickaxe" and walk
		if carry:
			ar = tl * 0.3            # the pickaxe hand: a small swing, the weight in the fist
		if skinned:
			# shoulders counter-turn against the hips and stay level; the head keeps looking ahead
			var pr: Vector3 = parts["pelvis"].rotation
			parts["torso"].rotation = Vector3(deg_to_rad(lean), -pr.y * 1.7, -pr.z * 0.85)
			var net_yaw: float = pr.y + parts["torso"].rotation.y
			parts["head"].rotation = Vector3(deg_to_rad(-lean * 0.7 + float(pos[2])), -net_yaw * 0.9, -(pr.z + parts["torso"].rotation.z) * 0.8)
		else:
			parts["torso"].rotation = Vector3(deg_to_rad(lean), deg_to_rad(-tl * 0.3), -sin(phase * TAU) * 0.03)
			parts["head"].rotation = Vector3(deg_to_rad(-lean * 0.7), deg_to_rad(tl * 0.12), sin(phase * TAU) * 0.02)
		parts["uparm_l"].rotation = Vector3(deg_to_rad(al), 0, deg_to_rad(-5))
		parts["uparm_r"].rotation = Vector3(deg_to_rad(ar), 0, deg_to_rad(9 if carry else 5))
		parts["forearm_l"].rotation = Vector3(deg_to_rad(float(C["elbow"]) + maxf(0.0, al) * float(C["elbow_k"])), 0, 0)
		parts["forearm_r"].rotation = Vector3(deg_to_rad((20.0 + ar * 0.2) if carry else float(C["elbow"]) + maxf(0.0, ar) * float(C["elbow_k"])), 0, 0)
	_ground(_key(C["lift"], f))


var _legs_len := Vector2.ZERO
var _walk_stride := 0.0          # metres per walk cycle that keeps the planted boot still


func _foot_x(th: float, kn: float) -> float:
	return _legs_len.x * sin(deg_to_rad(th)) + _legs_len.y * sin(deg_to_rad(th - kn))


func _stance_thigh(C: Dictionary, leg_phase: float, th: float, kn: float) -> float:
	if _legs_len == Vector2.ZERO:
		_legs_len = Vector2(absf(parts["shin_l"].position.y), absf(parts["foot_l"].position.y))
		# (x1.06: the boot rolls from heel to ball through stance, which carries the contact forward)
		_walk_stride = 2.12 * (_foot_x(C["thigh"][0], C["knee"][0]) - _foot_x(C["thigh"][4], C["knee"][4]))
	if leg_phase >= 0.5:
		return th
	var x0 := _foot_x(C["thigh"][0], C["knee"][0])
	var x4 := _foot_x(C["thigh"][4], C["knee"][4])
	var want := lerpf(x0, x4, leg_phase / 0.5)
	var a := deg_to_rad(th)
	var k := deg_to_rad(kn)
	for i in 3:
		var fx := _legs_len.x * sin(a) + _legs_len.y * sin(a - k) - want
		var d := _legs_len.x * cos(a) + _legs_len.y * cos(a - k)
		a -= fx / maxf(d, 0.2)
	return rad_to_deg(a)


# lowest sole touches the floor (plus a little lift for the run's airborne frames)
func _ground(lift: float) -> void:
	var pel: Node3D = parts["pelvis"]
	pel.position.y = hip_y
	var low := 1e9
	for s in ["l", "r"]:
		var n: Node3D = parts["foot_" + s]
		var xf := n.transform
		var p := n.get_parent()
		while p != self:
			xf = (p as Node3D).transform * xf
			p = p.get_parent()
		for q in SOLE:
			low = minf(low, (xf * q).y)
	pel.position.y = hip_y - low + lift


func _process(delta: float) -> void:
	if not parts.has("torso"):
		return
	_animate(delta)
	if skel != null:
		# far characters (the low-detail mesh) pose their skeleton every other frame
		var cam := get_viewport().get_camera_3d()
		if cam != null and cam.global_position.distance_squared_to(global_position) > KIT.LOD_DIST * KIT.LOD_DIST:
			_sync_phase = not _sync_phase
			if _sync_phase:
				return
		KIT.sync(skel, parts, self, _bone_idx)


func _animate(delta: float) -> void:
	_follow_shadow()
	if pick_light:
		pick_light.light_energy = 0.7 + 0.25 * sin(Time.get_ticks_msec() * 0.004)
	if set_light != null and is_instance_valid(set_light):
		set_light.light_energy = 0.6 + 0.15 * sin(Time.get_ticks_msec() * 0.0025)
	if still:
		return
	if skinned:
		_turn(delta)
		_carry_tool(delta)
	if walking and skinned:
		var C: Dictionary = RUN if move_speed >= 3.0 else WALK
		# the stride follows the ground actually covered, so a planted boot holds its spot (and a
		# blocked or slowed walker's feet slow with him)
		var xz := Vector2(position.x, position.z)
		var moved := 0.0 if _last_xz == Vector2.INF else xz.distance_to(_last_xz)
		_last_xz = xz
		if moved > 1.5:
			moved = 0.0      # a teleport, not a step
		if moved < 0.0005:
			_still_t += delta
		else:
			_still_t = 0.0
		if _still_t > 0.25:
			moved = delta * move_speed     # walking on the spot (previews, a stalled remote player)
		var stride: float = _walk_stride * scale.z if C == WALK and _walk_stride > 0.3 else float(C["stride"])
		walk_phase = fmod(walk_phase + moved / stride, 1.0)
		_cycle_pose(C, walk_phase, not swinging and not acting)
		_blend_in(delta)
		return
	_last_xz = Vector2(position.x, position.z)
	if walking:
		walk_t += delta
		var C: Dictionary = RUN if move_speed >= 3.0 else WALK
		var cycle: float = float(C["stride"]) / maxf(0.5, move_speed)
		# 1.6: sampled every frame (the old stepped 15 fps rhythm read as jerky with smooth bodies);
		# the paper style turns step_anim off too
		var tt: float = walk_t if (skinned or not step_anim) else floor(walk_t * ANIM_FPS) / ANIM_FPS
		_cycle_pose(C, fmod(tt / cycle, 1.0), not swinging and not acting)
		_blend_in(delta)
		return
	if swinging or acting or stance:
		return
	idle_t += delta
	var b := sin(idle_t * 1.8)
	parts["torso"].position.y = torso_y + b * 0.006
	parts["torso"].rotation.y = sin(idle_t * 0.5) * 0.03
	parts["head"].rotation.y = sin(idle_t * 0.37) * 0.25 * clampf(sin(idle_t * 0.13) * 3.0, 0.0, 1.0)
	# relaxed and grounded: knees a little bent, arms forward and loose
	parts["pelvis"].position.y = hip_y - 0.007
	_arms(10.0 + b * 1.5, 10.0 - b * 1.5, 22.0 + b * 2.0, 22.0 - b * 2.0)
	_legs(7, 7, 14, 14)
	_stance()
	if skinned and _settle > 0.0:
		# arriving: the weight drops into the knees and comes back up, the chest follows
		_settle = maxf(0.0, _settle - delta / 0.5)
		var dip := sin((1.0 - _settle) * PI)
		parts["pelvis"].position.y -= dip * 0.014
		_legs(7 + dip * 5, 7 + dip * 5, 14 + dip * 10, 14 + dip * 10)
		parts["torso"].position.y -= dip * 0.004
	if skinned:
		# breathing and a slow weight shift from foot to foot
		var w := sin(idle_t * 0.42)
		parts["pelvis"].rotation.z = w * 0.025
		parts["pelvis"].position.x = w * 0.012
		parts["torso"].rotation.z = -w * 0.02
		var pos: Array = POSTURE.get(role, [0.0, 1.0, 0.0, 0.0])
		parts["torso"].rotation.x = 0.015 + b * 0.012 + (sin((1.0 - _settle) * PI) * 0.04 if _settle > 0.0 else 0.0) - deg_to_rad(float(pos[0])) * 0.6
		parts["head"].rotation.x = deg_to_rad(float(pos[2])) * 0.7
	_blend_in(delta)


# 1.6: walkers turn smoothly toward where they are heading (world.gd sets the goal)
func turn_toward(yaw: float) -> void:
	_yaw_goal = yaw


func cancel_turn() -> void:
	_yaw_goal = NAN


func _turn(delta: float) -> void:
	if is_nan(_yaw_goal):
		return
	var d := angle_difference(rotation.y, _yaw_goal)
	if absf(d) < 0.002:
		rotation.y = _yaw_goal
		if not walking:
			_yaw_goal = NAN
		return
	# quick enough to stay responsive, eased so a sharp turn reads as a pivot over a couple of steps
	rotation.y += d * (1.0 - exp(-11.0 * delta))


# 1.6: walking, the pickaxe is carried at its balance point, angled forward and down, so the head
# rides at knee height outside the boot; at rest and for mining it hangs from the fist as before.
const PICK_HANG := Vector3(PI, 0, 0)
const PICK_CARRY_ROT := Vector3(PI + 0.44, 0, 0)
const PICK_GRIP := 0.25          # metres up the handle from the butt


func _carry_tool(delta: float) -> void:
	if not parts.has("pickaxe") or tool != "pickaxe":
		return
	var want := 1.0 if walking and move_speed < 3.0 and not swinging and not acting else 0.0
	_carry = move_toward(_carry, want, delta / (0.12 if swinging else 0.3))
	var k := smoothstep(0.0, 1.0, _carry)
	var hand := Vector3(0, -0.31 if body == "m" else -0.295, -0.012)
	var rot := PICK_HANG.lerp(PICK_CARRY_ROT, k)
	var pv: Node3D = parts["pickaxe"]
	pv.rotation = rot
	pv.position = hand - Basis.from_euler(rot) * Vector3(0, PICK_GRIP * k, 0)


# 1.4 town life: sit down on a bench (seat_y = seat height above the hero's feet), or get up
func sit(on: bool, seat_y: float = 0.5) -> void:
	if not parts.has("torso"):
		return
	seated = on
	stance = on
	if not on:
		_rest_pose()
		return
	for k in ["pelvis", "torso", "head"]:
		parts[k].rotation = Vector3.ZERO
	_legs(SIT_THIGH, SIT_THIGH, SIT_KNEE, SIT_KNEE)
	parts["thigh_l"].rotation.z = deg_to_rad(-4)
	parts["thigh_r"].rotation.z = deg_to_rad(4)
	parts["pelvis"].position.y = seat_y / maxf(0.01, scale.y) + 0.06
	parts["torso"].position.y = torso_y
	_arms(SIT_ARM, SIT_ARM, SIT_ELBOW, SIT_ELBOW)
	parts["uparm_r"].rotation.z = deg_to_rad(10)
	parts["uparm_l"].rotation.z = deg_to_rad(-10)


# ------------------------------------------------------------------ mining
func swing() -> void:
	if swinging or not parts.has("torso"):
		return
	swinging = true
	if tool != "pickaxe":
		set_tool("pickaxe")
	var P: Dictionary = MD.POSES
	var up := Vector4(P["raise"]["arm_r"], P["raise"]["arm_l"], P["raise"]["elbow_r"], P["raise"]["elbow_l"])
	var down := Vector4(P["strike"]["arm_r"], P["strike"]["arm_l"], P["strike"]["elbow_r"], P["strike"]["elbow_l"])
	var idle := Vector4(10, 10, 22, 22)
	var tw := create_tween()
	tw.tween_method(_pose_v, _cur_arms(), up, 0.1).set_trans(Tween.TRANS_SINE)
	tw.parallel().tween_property(parts["torso"], "rotation:x", -0.14, 0.1)
	tw.parallel().tween_method(func(k: float): _legs(-8 * k, 10 * k, 14 * k, 10 * k), 0.0, 1.0, 0.1)
	tw.tween_method(_pose_v, up, down, 0.07).set_trans(Tween.TRANS_QUAD).set_ease(Tween.EASE_IN)
	tw.parallel().tween_property(parts["torso"], "rotation:x", 0.22, 0.07)
	tw.tween_callback(func(): impact.emit())
	tw.tween_interval(0.1)
	tw.tween_method(_pose_v, down, idle, 0.22).set_trans(Tween.TRANS_SINE)
	tw.parallel().tween_property(parts["torso"], "rotation:x", 0.0, 0.22)
	tw.parallel().tween_method(func(k: float): _legs(-8 * k, 10 * k, 14 * k, 10 * k), 1.0, 0.0, 0.22)
	await tw.finished
	swinging = false


func _act(fn: Callable) -> void:
	if acting or swinging or not parts.has("torso"):
		return
	acting = true
	await fn.call()
	if not stance:
		_rest_pose()
	acting = false


func cheer() -> void:
	await _act(func():
		var tw := create_tween()
		tw.tween_method(_pose_v, _cur_arms(), Vector4(170, 170, 10, 10), 0.15)
		tw.parallel().tween_method(func(k: float): _legs(0, 0, 30 * k, 30 * k), 0.0, 1.0, 0.1)
		tw.tween_property(self, "position:y", 0.32, 0.18).set_ease(Tween.EASE_OUT).set_trans(Tween.TRANS_QUAD)
		tw.parallel().tween_method(func(k: float): _legs(0, 0, 30 * k, 30 * k), 1.0, 0.0, 0.12)
		tw.tween_property(self, "position:y", 0.0, 0.2).set_ease(Tween.EASE_IN).set_trans(Tween.TRANS_QUAD)
		tw.tween_method(_pose_v, Vector4(170, 170, 10, 10), Vector4(150, 160, 40, 30), 0.12)
		tw.tween_method(_pose_v, Vector4(150, 160, 40, 30), Vector4(170, 170, 10, 10), 0.12)
		tw.tween_interval(0.15)
		await tw.finished)


func stumble() -> void:
	await _act(func():
		var tw := create_tween()
		tw.tween_property(parts["torso"], "rotation:x", -0.25, 0.1)
		tw.parallel().tween_method(_pose_v, _cur_arms(), Vector4(40, -30, 30, 20), 0.1)
		tw.parallel().tween_method(func(k: float): _legs(-12 * k, 6 * k, 10 * k, 20 * k), 0.0, 1.0, 0.1)
		tw.tween_property(parts["torso"], "rotation:z", 0.12, 0.08)
		tw.tween_property(parts["torso"], "rotation:z", -0.12, 0.1)
		tw.tween_property(parts["torso"], "rotation:z", 0.0, 0.08)
		tw.parallel().tween_property(parts["torso"], "rotation:x", 0.0, 0.15)
		tw.tween_property(parts["head"], "rotation:y", 0.35, 0.08)
		tw.tween_property(parts["head"], "rotation:y", -0.35, 0.12)
		tw.tween_property(parts["head"], "rotation:y", 0.0, 0.08)
		await tw.finished)


func emote(kind: String) -> void:
	match kind:
		"cheer", "gg":
			await cheer()
		"dance":
			await _act(func():
				var tw := create_tween()
				for i in range(4):
					tw.tween_property(self, "rotation:y", rotation.y + PI * 0.5 * (i + 1), 0.25)
					tw.parallel().tween_method(_pose_v, Vector4(120, 20, 60, 20), Vector4(20, 120, 20, 60), 0.25)
					tw.parallel().tween_method(func(k: float): _legs(20 * k, -20 * k, 30 * k, 10), 0.0 if i % 2 == 0 else 1.0, 1.0 if i % 2 == 0 else 0.0, 0.25)
				await tw.finished)
		"wave", "salute":
			await _act(func():
				var tw := create_tween()
				tw.tween_method(_pose_v, _cur_arms(), Vector4(150, 6, 70, 12), 0.15)
				for i in range(3):
					tw.tween_property(parts["forearm_r"], "rotation:z", 0.45, 0.14)
					tw.tween_property(parts["forearm_r"], "rotation:z", -0.25, 0.14)
				tw.tween_property(parts["forearm_r"], "rotation:z", 0.0, 0.1)
				await tw.finished)
		"flex", "fire":
			await _act(func():
				var tw := create_tween()
				tw.tween_method(_pose_v, _cur_arms(), Vector4(90, 90, 110, 110), 0.15)
				tw.parallel().tween_property(parts["uparm_r"], "rotation:z", -1.2, 0.15)
				tw.parallel().tween_property(parts["uparm_l"], "rotation:z", 1.2, 0.15)
				tw.tween_property(parts["torso"], "position:y", torso_y + 0.04, 0.2)
				tw.tween_interval(0.5)
				tw.tween_property(parts["uparm_r"], "rotation:z", 0.0, 0.15)
				tw.parallel().tween_property(parts["uparm_l"], "rotation:z", 0.0, 0.15)
				await tw.finished)
		"slump", "laugh", "wow":
			await _act(func():
				var tw := create_tween()
				tw.tween_property(parts["torso"], "rotation:x", 0.35 if kind == "slump" else -0.2, 0.25)
				tw.parallel().tween_property(parts["head"], "rotation:x", 0.4 if kind == "slump" else -0.3, 0.25)
				if kind == "laugh":
					for i in range(4):
						tw.tween_property(parts["torso"], "position:y", torso_y + 0.03, 0.08)
						tw.tween_property(parts["torso"], "position:y", torso_y, 0.08)
				else:
					tw.tween_interval(0.7)
				tw.tween_property(parts["head"], "rotation:x", 0.0, 0.2)
				await tw.finished)
		_:
			await cheer()


# ------------------------------------------------------------------ sword duels
# En-garde: knees bent, sword up and forward, off-hand back.
const GUARD := Vector4(62, 20, 70, 50)


func en_garde() -> void:
	stance = true
	if tool != "sword":
		set_tool("sword")
	parts["sword"].rotation = Vector3(deg_to_rad(95), 0, 0)
	for k in ["head", "uparm_l", "uparm_r"]:
		parts[k].rotation.z = 0.0
		parts[k].rotation.y = 0.0
	var tw := create_tween()
	tw.parallel().tween_property(parts["torso"], "rotation:z", 0.0, 0.2)
	tw.parallel().tween_property(parts["torso"], "rotation:y", 0.0, 0.2)
	tw.tween_method(_pose_v, _cur_arms(), GUARD, 0.25).set_trans(Tween.TRANS_SINE)
	tw.parallel().tween_method(func(k: float): _legs(18 * k, -14 * k, 28 * k, 22 * k), 0.0, 1.0, 0.25)
	tw.parallel().tween_property(parts["torso"], "position:y", torso_y - 0.06, 0.25)
	tw.parallel().tween_property(parts["torso"], "rotation:x", 0.08, 0.25)
	await tw.finished


# Step in and slash. dist = how far to travel toward the opponent (local -z).
func lunge(dist: float, fast: bool = true) -> void:
	acting = true
	var fwd := -global_transform.basis.z.normalized()
	var start := position
	var t1 := 0.09 if fast else 0.16
	var tw := create_tween()
	tw.tween_method(_pose_v, _cur_arms(), Vector4(165, 30, 60, 40), t1).set_trans(Tween.TRANS_SINE)
	tw.parallel().tween_property(parts["torso"], "rotation:x", -0.15, t1)
	tw.tween_method(_pose_v, Vector4(165, 30, 60, 40), Vector4(50, -10, 0, 30), 0.08).set_trans(Tween.TRANS_QUAD).set_ease(Tween.EASE_IN)
	tw.parallel().tween_property(self, "position", start + fwd * dist, 0.1)
	tw.parallel().tween_property(parts["torso"], "rotation:x", 0.3, 0.08)
	tw.parallel().tween_method(func(k: float): _legs(40 * k + 18 * (1 - k), -30 * k - 14 * (1 - k), 20, 10), 0.0, 1.0, 0.1)
	tw.tween_callback(func(): impact.emit())
	await tw.finished
	acting = false


# Hit: knocked backward onto the ground.
func knocked_down(spin: float = 0.0) -> void:
	acting = true
	stance = false
	# the blow twists the body so it falls diagonally (stays on screen)
	var back := global_transform.basis.z.normalized().rotated(Vector3.UP, spin)
	var tw := create_tween()
	tw.tween_property(parts["torso"], "rotation:x", -0.5, 0.08)
	tw.parallel().tween_property(self, "rotation:y", rotation.y + spin, 0.14).set_trans(Tween.TRANS_QUAD).set_ease(Tween.EASE_OUT)
	tw.parallel().tween_method(_pose_v, _cur_arms(), Vector4(120, 130, 20, 20), 0.08)
	tw.parallel().tween_property(self, "position", position + back * 0.2, 0.12)
	tw.tween_property(self, "rotation:x", PI * 0.47, 0.32).set_trans(Tween.TRANS_QUAD).set_ease(Tween.EASE_IN)
	tw.parallel().tween_property(self, "position", position + back * 0.3 + Vector3(0, 0.12, 0), 0.32)
	tw.parallel().tween_method(func(k: float): _legs(30 * k, 20 * k, 10 * k, 30 * k), 0.0, 1.0, 0.3)
	tw.parallel().tween_method(_pose_v, Vector4(120, 130, 20, 20), Vector4(160, 140, 0, 10), 0.3)
	tw.tween_property(self, "position:y", 0.04, 0.06)
	tw.tween_property(self, "position:y", 0.12, 0.08)
	await tw.finished
	if parts["sword"].visible:
		parts["sword"].rotation.x = deg_to_rad(150)
	acting = false


func get_up(home: Vector3) -> void:
	acting = true
	var tw := create_tween()
	tw.tween_property(self, "rotation:x", 0.0, 0.35).set_trans(Tween.TRANS_SINE)
	tw.parallel().tween_property(self, "rotation:y", home_yaw, 0.4)
	tw.parallel().tween_property(self, "position", home, 0.4)
	tw.parallel().tween_property(parts["torso"], "rotation:x", 0.0, 0.35)
	await tw.finished
	acting = false
	await en_garde()


# Back to the start mark, still in guard.
func return_to(home: Vector3) -> void:
	acting = true
	var tw := create_tween()
	tw.tween_property(self, "position", home, 0.3).set_trans(Tween.TRANS_SINE)
	tw.parallel().tween_property(self, "rotation:y", home_yaw, 0.3)
	tw.parallel().tween_property(parts["torso"], "rotation:x", 0.08, 0.3)
	await tw.finished
	acting = false
	await en_garde()


func false_start() -> void:
	acting = true
	var tw := create_tween()
	tw.tween_property(parts["torso"], "rotation:x", 0.35, 0.1)
	tw.tween_property(parts["torso"], "rotation:z", 0.15, 0.08)
	tw.tween_property(parts["torso"], "rotation:z", -0.15, 0.1)
	tw.tween_property(parts["torso"], "rotation:z", 0.0, 0.08)
	tw.tween_property(parts["torso"], "rotation:x", 0.08, 0.15)
	await tw.finished
	acting = false


func victory() -> void:
	stance = false
	acting = true
	parts["sword"].rotation = Vector3(deg_to_rad(15), 0, 0)
	var tw := create_tween()
	tw.tween_method(_pose_v, _cur_arms(), Vector4(175, 10, 0, 20), 0.25)
	tw.parallel().tween_method(func(k: float): _legs(0, 0, 6, 6), 0.0, 1.0, 0.2)
	tw.parallel().tween_property(parts["torso"], "rotation:x", -0.1, 0.25)
	tw.parallel().tween_property(parts["torso"], "position:y", torso_y, 0.25)
	tw.tween_property(self, "position:y", 0.15, 0.15)
	tw.tween_property(self, "position:y", 0.0, 0.15)
	await tw.finished
	acting = false


static func random_look(rng: RandomNumberGenerator) -> Dictionary:
	var look := {"skin": rng.randi_range(0, 4), "hair_style": rng.randi_range(0, 7), "hair_color": rng.randi_range(0, 5),
		"shirt": rng.randi_range(0, 5), "pants": rng.randi_range(0, 3), "accent": rng.randi_range(0, 3), "face": rng.randi_range(0, 5),
		"body": rng.randi_range(0, 1), "top": rng.randi_range(0, 2), "legs": 0}
	if look["body"] == 1:
		look["face"] = [0, 1, 4][rng.randi_range(0, 2)]     # no beards on the women
		look["top"] = rng.randi_range(0, 3)
		look["legs"] = rng.randi_range(0, 1)
		if look["hair_style"] == 5:
			look["hair_style"] = 6
	# 1.6: a role, so posture, clothes and kit say who someone is at a glance
	var r := rng.randf()
	if r < 0.22:
		role_look(look, "traveler")
	elif r < 0.36:
		role_look(look, "guard")
	elif r < 0.48:
		role_look(look, "rogue")
	elif r < 0.66:
		role_look(look, "worker")
	else:
		look["tool"] = "none"
	return look


# Dress a look for a town role (keeps the face, skin and body).
static func role_look(look: Dictionary, r: String) -> Dictionary:
	look["role"] = r
	look.erase("gear")
	match r:
		"traveler":     # hooded wool, long tunic, a staff-free hands-down walk
			look["gear"] = ["hood"]
			look["hair_style"] = 5
			look["top"] = 1
			look["legs"] = 0
			look["accent"] = [0, 2][int(look.get("skin", 0)) % 2]
			look["shirt"] = [1, 2, 5][int(look.get("face", 0)) % 3]
			look["tool"] = "none"
		"rogue":        # dark leathers, the hood down to a mantle-less vest, a short blade
			look["top"] = 2
			look["legs"] = 0
			look["shirt"] = 10
			look["pants"] = 0
			look["tool"] = "sword"
		"guard":        # plate over the tunic, sword at hand, upright
			look["gear"] = ["breastplate", "pauldrons", "vambraces"]
			look["top"] = 1
			look["legs"] = 0
			look["tool"] = "sword"
		"worker":       # the miner's work clothes and a pickaxe
			look["top"] = 0
			look["legs"] = 0
			look["tool"] = "pickaxe"
	return look
