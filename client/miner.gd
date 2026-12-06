extends CharacterBody3D
class_name Miner
## The player character: an illustrated paper miner standing in the 3D village.
##
## Collision and visuals are separate: this body (capsule) is moved by move_and_slide and
## never animated; the paper card (Visual) only draws. Walk sheets are baked by
## tools/miner_rig.py from Gage's turnaround as a jointed paper rig with planted feet.
##
## How the walk stays grounded:
##  * Steps come from the distance actually travelled after collision (relative to the
##    floor), so a planted boot stays on its spot and pushing a wall doesn't walk.
##  * One gait phase is shared by every view and both strides (slow / walk), so turning
##    or changing speed never restarts the step.
##  * The view (back / side / front) follows heading relative to the camera, with a margin
##    so it can't flicker on a boundary.
##  * Starting eases the first lift in by distance; stopping finishes the step on a passing
##    pose, then the feet come together with a small weight drop. Sharp reversals stop,
##    pivot in place, and step off again instead of skating round a planted foot.

@export_group("Speed")
@export var walk_speed := 2.95            ## m/s top speed (about 7 steps a second)
@export var accel := 10.0                 ## m/s^2 toward the wanted speed
@export var slow_below := 1.5             ## m/s: under this use the short stride...
@export var walk_above := 1.9             ## ...and over this the full stride (hysteresis)
@export_group("Turning")
@export var turn_rate := 9.0              ## 1/s exponential approach to the wanted heading
@export var pivot_angle_deg := 120.0      ## reversals sharper than this pivot in place
@export var pivot_time := 0.16            ## s to swing round during a pivot
@export var view_margin_deg := 10.0       ## extra angle before the artwork swaps view
@export_group("Body")
@export var lean_per_accel := 0.010       ## card shear per m/s^2 of acceleration
@export var lean_forward_max := 0.07      ## lean while speeding up
@export var lean_back_max := 0.03         ## small recovery while braking
@export var lean_smooth := 0.10           ## s smoothing of the lean
@export_group("Start and stop")
@export var start_ease_m := 0.10          ## metres over which the first lift eases in
@export var settle_time := 0.22           ## s for the feet to come together after a stop
@export var blocked_ratio := 0.3          ## travel below this share of intended = blocked

const HEIGHT_M := 1.75

var meta := {}
var sheets := {}                 # "<gait>:<view>" -> Texture2D
var visual: Node3D
var sprite: Sprite3D
var mat: ShaderMaterial
var shadow: MeshInstance3D
var cam: Camera3D
var legacy := false              # comparison only: the previous controller's behaviour

var yaw := 0.0                   # facing; 0 = -Z (north), + = turning left
var want_yaw := 0.0
var want_move := false
var want_speed := 0.0
var speed := 0.0                 # intended ground speed along facing
var meas_speed := 0.0            # measured, smoothed
var phase := 0.0
var gait := "walk"
var view := "back"
var flip := false
var lean := 0.0

enum { IDLE, STARTING, WALKING, STOPPING, SETTLING, PIVOT }
var state := IDLE
var state_t := 0.0
var start_dist := 0.0
var stop_target := 0.0
var stop_left := 0.0
var settle_set := 24
var blocked_t := 0.0
var pivot_pending := false
var last_frame := -1
var last_stance := [0, 0]

signal planted(foot: int, at: Vector3)

func _ready() -> void:
	motion_mode = CharacterBody3D.MOTION_MODE_FLOATING
	var col := CollisionShape3D.new()
	var cap := CapsuleShape3D.new()
	cap.radius = 0.28
	cap.height = 1.6
	col.shape = cap
	col.position.y = 0.85
	add_child(col)

func setup(legacy_dir := "") -> void:
	legacy = legacy_dir != ""
	var src := legacy_dir if legacy else "res://assets/miner"
	meta = JSON.parse_string(FileAccess.get_file_as_string(src + "/walk.json"))
	if not meta.has("gaits"):
		# previous sheets used the same stride and timing, so the current contact table
		# applies; it lets the comparison show their contact markers too
		var cur: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://assets/miner/walk.json"))
		meta["gaits"] = {"walk": {"cycle_m": meta["cycle_m"], "sheet": "walk_%s.png",
			"contacts": cur["gaits"]["walk"]["contacts"]}}
	for g in meta["gaits"]:
		for v in ["back", "side", "front"]:
			var path: String = src + "/" + (meta["gaits"][g]["sheet"] as String) % v
			sheets[g + ":" + v] = ImageTexture.create_from_image(Image.load_from_file(path)) if legacy else load(path)
	phase = float(meta["passing"][0]) / meta["walk_frames"]
	_build()

func _build() -> void:
	visual = Node3D.new()
	add_child(visual)
	shadow = MeshInstance3D.new()
	var cm := CylinderMesh.new()
	cm.top_radius = 0.42
	cm.bottom_radius = 0.42
	cm.height = 0.01
	shadow.mesh = cm
	var sm := StandardMaterial3D.new()
	sm.albedo_color = Color(0.1, 0.08, 0.05, 0.32)
	sm.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	sm.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	shadow.material_override = sm
	shadow.scale = Vector3(1.0, 1.0, 0.75)
	shadow.position.y = 0.23   # above the plaza inlays (top at 0.2)
	visual.add_child(shadow)
	sprite = Sprite3D.new()
	sprite.pixel_size = HEIGHT_M / 512.0
	sprite.hframes = int(meta["cols"])
	sprite.vframes = int(meta["rows"])
	# frame is centred on the hips; lift it so the baked ground line sits at y = 0
	sprite.offset = Vector2(0, float(meta["ground_y"]) - float(meta["frame_h"]) / 2.0)
	mat = ShaderMaterial.new()
	mat.shader = preload("res://paper_sprite.gdshader")
	sprite.material_override = mat
	_set_sheet()
	sprite.frame = int(meta["idle"])
	visual.add_child(sprite)

func _set_sheet() -> void:
	var t: Texture2D = sheets[gait + ":" + view]
	sprite.texture = t
	mat.set_shader_parameter("tex", t)

## Walk toward a world direction (x, z) at a share (0..1] of top speed; zero stops.
func steer(dir: Vector2, amount := 1.0) -> void:
	if dir.length() > 0.15 and amount > 0.05:
		want_yaw = atan2(-dir.x, -dir.y)
		want_move = true
		want_speed = walk_speed * clampf(amount, 0.2, 1.0)
	else:
		want_move = false

func facing() -> Vector3:
	return Vector3(-sin(yaw), 0, -cos(yaw))

func _cycle() -> float:
	return float(meta["gaits"][gait]["cycle_m"])

func tick(dt: float) -> void:
	state_t += dt
	var turn_gap := absf(wrapf(want_yaw - yaw, -PI, PI))
	if not legacy and want_move and turn_gap > deg_to_rad(pivot_angle_deg) and state in [STARTING, WALKING]:
		pivot_pending = true
		_begin_stop()
	if state != PIVOT and not (pivot_pending and state in [STOPPING, SETTLING]):
		yaw = lerp_angle(yaw, want_yaw, 1.0 - exp(-turn_rate * dt))
	match state:
		IDLE:
			if pivot_pending or (want_move and not legacy and turn_gap > deg_to_rad(pivot_angle_deg)):
				pivot_pending = false
				_go(PIVOT)
			elif want_move and (legacy or not _wall_ahead()):
				_go(STARTING)
				start_dist = 0.0
		STARTING, WALKING:
			if not want_move:
				_begin_stop()
			else:
				speed = move_toward(speed, want_speed, accel * dt)
				if state == STARTING and start_dist >= start_ease_m:
					_go(WALKING)
		STOPPING:
			if want_move and not pivot_pending:
				_go(WALKING)
			else:
				# constant deceleration that lands exactly on the passing pose
				var a := speed * speed / maxf(0.001, 2.0 * stop_left)
				speed = maxf(0.3, speed - a * dt)
		SETTLING:
			speed = 0.0
			if pivot_pending and state_t >= settle_time * 0.5:
				pivot_pending = false
				_go(PIVOT)
			elif state_t >= settle_time:
				_go(IDLE)
			elif want_move and not pivot_pending and state_t > settle_time * 0.5:
				_go(STARTING)
				start_dist = 0.0
		PIVOT:
			speed = 0.0
			yaw = lerp_angle(yaw, want_yaw, clampf(dt / maxf(0.01, pivot_time - state_t + dt), 0.0, 1.0))
			if state_t >= pivot_time:
				yaw = want_yaw
				_go(STARTING if want_move else IDLE)
				start_dist = 0.0
	_move(dt)
	_pick_view()
	_pick_frame()
	_lean(dt)

func _move(dt: float) -> void:
	var intended := speed * dt
	if state == STOPPING:
		intended = minf(intended, stop_left)
	var before := global_position
	velocity = facing() * (intended / maxf(dt, 0.0001))
	move_and_slide()
	global_position.y = 0.0
	var travel := global_position - before - get_platform_velocity() * dt
	travel.y = 0.0
	var dist := travel.length()
	if legacy:
		dist = intended
	# blocked (a wall): don't walk on the spot at full speed
	if not legacy and intended > 0.0005 and dist < intended * blocked_ratio:
		blocked_t += dt
	else:
		blocked_t = 0.0
	# sliding along a wall: face the way he is actually going
	if not legacy and dist > intended * blocked_ratio and dist < intended * 0.95 and dist > 0.0005:
		var dir := travel / dist
		want_yaw = lerp_angle(want_yaw, atan2(-dir.x, -dir.z), 0.2)
	if state == STARTING:
		start_dist += dist
	if state == STOPPING:
		if blocked_t > 0.0:
			# against a wall: finish the step in place, quickly, rather than hanging mid-swing
			dist = minf(stop_left, 2.5 * dt)
		stop_left -= dist
	elif blocked_t > 0.08 and state in [STARTING, WALKING]:
		_begin_stop()
	phase = fposmod(phase + dist / _cycle(), 1.0)
	meas_speed = lerpf(meas_speed, dist / maxf(dt, 0.0001), 1.0 - exp(-dt / 0.12))
	if state == STOPPING and stop_left <= 0.0005:
		phase = stop_target
		speed = 0.0
		_go(SETTLING)
	if not legacy:
		var g := gait
		if meta["gaits"].has("slow"):
			if gait == "walk" and meas_speed < slow_below and state in [STARTING, WALKING]:
				g = "slow"
			elif gait == "slow" and meas_speed > walk_above:
				g = "walk"
		if g != gait and state in [STARTING, WALKING]:
			gait = g
			_set_sheet()

func _wall_ahead() -> bool:
	return test_move(global_transform, facing() * 0.12)

func _go(s: int) -> void:
	state = s
	state_t = 0.0

## Metres he still covers if told to stop now (he finishes the step).
func stop_distance() -> float:
	return _next_pass()[0] * _cycle()

func _next_pass() -> Array:
	var n: int = meta["walk_frames"]
	var best := 9.0
	var target := 0.0
	for pf in meta["passing"]:
		var p := float(pf) / n
		var d := fposmod(p - phase, 1.0)
		if d < 0.12:
			d += 1.0
		if d < best:
			best = d
			target = p
	return [best, target]

func _begin_stop() -> void:
	var np := _next_pass()
	var n: int = meta["walk_frames"]
	stop_target = np[1]
	stop_left = float(np[0]) * _cycle()
	settle_set = int(meta["settle"][0]) if is_equal_approx(stop_target, float(meta["passing"][0]) / n) else int(meta["settle"][1])
	speed = maxf(speed, 0.3)
	_go(STOPPING)

func _pick_view() -> void:
	if cam == null:
		return
	var fwd := -cam.global_transform.basis.z
	var cam_yaw := atan2(-fwd.x, -fwd.z)
	var rel := wrapf(yaw - cam_yaw, -PI, PI)
	var a := absf(rel)
	var h := deg_to_rad(view_margin_deg)
	var nv := view
	match view:
		"back":
			if a > PI / 4 + h:
				nv = "front" if a > 3 * PI / 4 else "side"
		"front":
			if a < 3 * PI / 4 - h:
				nv = "back" if a < PI / 4 else "side"
		"side":
			if a < PI / 4 - h:
				nv = "back"
			elif a > 3 * PI / 4 + h:
				nv = "front"
	# profile art faces screen-left; mirror it when he faces screen-right
	var nf := flip
	if nv == "side":
		if rel < -0.05:
			nf = true
		elif rel > 0.05:
			nf = false
	else:
		nf = false
	if nv != view:
		view = nv
		_set_sheet()
	flip = nf
	sprite.flip_h = flip

func _pick_frame() -> void:
	var n: int = meta["walk_frames"]
	# mirrored profile shows the other leg nearest the camera: offset half a loop
	var half := n / 2 if flip else 0
	var walk_frame := (int(round(phase * n)) + half) % n
	var set_a: int = meta["settle"][0]
	var set_b: int = meta["settle"][1]
	var s := settle_set
	if flip:
		s = set_b if s == set_a else set_a
	var f := walk_frame
	match state:
		IDLE, PIVOT:
			f = s + 3
		SETTLING:
			f = s + clampi(int(state_t / settle_time * 4.0), 0, 3)
		STARTING:
			# ease the first lift in over the first few centimetres actually travelled
			var k := 3 - clampi(int(start_dist / maxf(0.01, start_ease_m) * 4.0), 0, 3)
			if legacy:
				k = 3 - clampi(int(state_t / 0.12 * 4.0), 0, 3)
			if k > 0:
				f = s + k
	sprite.frame = f
	_emit_contacts(int(round(phase * n)) % n)

func _emit_contacts(i: int) -> void:
	var c: Array = meta["gaits"][gait].get("contacts", [])
	if c.is_empty() or i == last_frame:
		return
	last_frame = i
	var row: Array = c[i]
	for k in 2:
		var st := int(row[2 + k])
		if st == 1 and last_stance[k] == 0 and state in [STARTING, WALKING, STOPPING]:
			planted.emit(k, global_position + facing() * float(row[k]))
		last_stance[k] = st

func _lean(dt: float) -> void:
	var target := 0.0
	if not legacy:
		var acc := (want_speed - speed) / 0.25 if state == STARTING or (state == WALKING and speed < want_speed - 0.05) else 0.0
		if state == STOPPING:
			acc = -speed / 0.35
		target = clampf(acc * lean_per_accel, -lean_back_max, lean_forward_max)
	lean = lerpf(lean, target, 1.0 - exp(-dt / lean_smooth))
	# only the profile shows lean; facing screen-left means forward is -x on screen
	var s := 0.0
	if view == "side":
		s = lean if flip else -lean
	mat.set_shader_parameter("shear", s)

## Keep the card's baked ground line on the ground as seen from the camera: feet stepping
## toward the camera are drawn below the hip line, so the card slides toward the camera
## along the view ray (same picture, never clipped by the ground).
func place_card() -> void:
	if cam == null:
		return
	var to_cam := cam.global_position - global_position
	var d := to_cam.length()
	var pull := 0.45
	sprite.position = to_cam.normalized() * pull
	var k := (d - pull) / d
	sprite.scale = Vector3(k, k, k)
