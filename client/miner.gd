extends Node3D
class_name Miner
## The player character: a 2D paper-doll miner standing in the 3D village.
##
## Walk sheets are baked by tools/miner_rig.py from Gage's front/side/back turnaround.
## Rules that keep the walk clean:
##  * The step frame advances by DISTANCE walked (one loop = cycle_m metres), never by
##    time, so a planted foot never slides on the ground, at any speed.
##  * All three views share one gait phase, so swapping view mid-stride keeps the step.
##  * The view (back / side / front) is picked from the character's heading relative to
##    the camera, with hysteresis so it never flickers on a boundary.
##  * Stopping finishes the step: the miner decelerates to land exactly on a passing pose,
##    then settles both feet together. Starting plays the settle in reverse.

const HEIGHT_M := 1.75
const STEPS_PER_S := 7.0         # Gage, 2026-12-06: about 7 steps a second
var walk_speed := 2.95           # m/s, set from cycle_m in _ready
const ACCEL := 10.0              # m/s^2 when starting
const TURN_RATE := 9.0           # 1/s, exponential approach to the wanted heading
const SETTLE_TIME := 0.16        # s to bring the lifted foot down when stopping
const VIEW_HYST := deg_to_rad(10.0)

var meta := {}
var sheets := {}
var sprite: Sprite3D
var shadow: MeshInstance3D

var yaw := 0.0                   # facing; 0 = -Z (north, toward the mine), + = turning left
var want_yaw := 0.0
var speed := 0.0
var want_move := false
var phase := 0.0                 # gait phase in [0, 1)
var view := "back"
var flip := false

enum { IDLE, STARTING, WALKING, STOPPING, SETTLING }
var state := IDLE
var state_t := 0.0
var stop_target := 0.0           # phase we are decelerating onto
var stop_left := 0.0             # metres left until we land on it
var settle_set := 24             # first settle frame for the passing pose we stopped on
var cam: Camera3D

func _ready() -> void:
	var f := FileAccess.open("res://assets/miner/walk.json", FileAccess.READ)
	meta = JSON.parse_string(f.get_as_text())
	for v in ["back", "side", "front"]:
		sheets[v] = load("res://assets/miner/walk_%s.png" % v)
	walk_speed = STEPS_PER_S / 2.0 * float(meta["cycle_m"])
	_build()
	phase = float(meta["passing"][0]) / meta["walk_frames"]

func _build() -> void:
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
	shadow.position.y = 0.17
	add_child(shadow)

	sprite = Sprite3D.new()
	sprite.pixel_size = HEIGHT_M / 512.0
	sprite.billboard = BaseMaterial3D.BILLBOARD_FIXED_Y
	sprite.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR
	sprite.alpha_cut = SpriteBase3D.ALPHA_CUT_OPAQUE_PREPASS
	sprite.shaded = false
	sprite.double_sided = true
	sprite.hframes = int(meta["cols"])
	sprite.vframes = int(meta["rows"])
	# frame is centred on the hips; lift it so the baked ground line sits at y = 0
	sprite.offset = Vector2(0, float(meta["ground_y"]) - float(meta["frame_h"]) / 2.0)
	sprite.texture = sheets["back"]
	sprite.frame = int(meta["idle"])
	add_child(sprite)

## Ask the miner to walk toward a world direction (x, z), or stop when dir is zero.
func steer(dir: Vector2) -> void:
	if dir.length() > 0.15:
		want_yaw = atan2(-dir.x, -dir.y)
		want_move = true
	else:
		want_move = false

func facing() -> Vector3:
	return Vector3(-sin(yaw), 0, -cos(yaw))

func tick(dt: float) -> void:
	yaw = lerp_angle(yaw, want_yaw, 1.0 - exp(-TURN_RATE * dt))
	state_t += dt
	var n: int = meta["walk_frames"]
	match state:
		IDLE:
			if want_move:
				_go(STARTING)
		STARTING, WALKING:
			if not want_move:
				_begin_stop()
			else:
				speed = minf(walk_speed, speed + ACCEL * dt)
				if state == STARTING and state_t > 0.12:
					_go(WALKING)
		STOPPING:
			if want_move:
				_go(WALKING)
			else:
				# constant deceleration that lands exactly on the passing pose
				var a := speed * speed / maxf(0.001, 2.0 * stop_left)
				speed = maxf(0.25, speed - a * dt)
				if speed * dt >= stop_left:
					speed = stop_left / maxf(dt, 0.0001)
		SETTLING:
			speed = 0.0
			if want_move:
				_go(STARTING)
			elif state_t >= SETTLE_TIME:
				_go(IDLE)
	var step := speed * dt
	if state == STOPPING:
		step = minf(step, stop_left)
		stop_left -= step
	position += facing() * step
	phase = fposmod(phase + step / float(meta["cycle_m"]), 1.0)
	if state == STOPPING and stop_left <= 0.0005:
		phase = stop_target
		speed = 0.0
		_go(SETTLING)
	_pick_view()
	_pick_frame(n)

func _go(s: int) -> void:
	state = s
	state_t = 0.0

## Metres the miner still covers if told to stop now (he finishes the step).
func stop_distance() -> float:
	var n: int = meta["walk_frames"]
	var best := 9.0
	for pf in meta["passing"]:
		var d := fposmod(float(pf) / n - phase, 1.0)
		if d < 0.12:
			d += 1.0
		best = minf(best, d)
	return best * float(meta["cycle_m"])

func _begin_stop() -> void:
	# finish the current step: next passing pose at least 0.12 of a loop ahead
	var n: int = meta["walk_frames"]
	var best := 9.0
	for pf in meta["passing"]:
		var p := float(pf) / n
		var d := fposmod(p - phase, 1.0)
		if d < 0.12:
			d += 1.0
		if d < best:
			best = d
			stop_target = p
	stop_left = best * float(meta["cycle_m"])
	settle_set = int(meta["settle"][0]) if is_equal_approx(stop_target, float(meta["passing"][0]) / n) else int(meta["settle"][1])
	if speed < 0.3:
		speed = 0.3
	_go(STOPPING)

func _pick_view() -> void:
	if cam == null:
		return
	var fwd := -cam.global_transform.basis.z
	var cam_yaw := atan2(-fwd.x, -fwd.z)
	var rel := wrapf(yaw - cam_yaw, -PI, PI)
	var a := absf(rel)
	var nv := view
	var h := VIEW_HYST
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
	if nv != view:
		view = nv
		sprite.texture = sheets[view]
	# profile art faces screen-left; mirror it when the miner faces screen-right
	var nf := view == "side" and rel < 0.0
	if view == "side" and absf(rel) < 0.05:
		nf = flip
	flip = nf
	sprite.flip_h = flip

func _pick_frame(n: int) -> void:
	# mirrored profile shows the other leg nearest the camera: offset half a loop
	var half := n / 2 if flip else 0
	var walk_frame := (int(round(phase * n)) + half) % n
	var set_a: int = meta["settle"][0]
	var set_b: int = meta["settle"][1]
	var s := settle_set
	if flip:
		s = set_b if s == set_a else set_a
	match state:
		IDLE:
			sprite.frame = s + 3
		SETTLING:
			sprite.frame = s + clampi(int(state_t / SETTLE_TIME * 4.0), 0, 3)
		STARTING:
			var k := clampi(3 - int(state_t / 0.12 * 4.0), 0, 3)
			sprite.frame = s + k if k > 0 else walk_frame
		_:
			sprite.frame = walk_frame

## Keep the billboard's baked ground line on the ground as seen from the camera: feet
## stepping toward the camera are drawn below the hip line, so the card is slid toward
## the camera along the view ray (same picture, never clipped by the ground).
func place_card() -> void:
	if cam == null:
		return
	var to_cam := cam.global_position - global_position
	var d := to_cam.length()
	var pull := 0.45
	sprite.position = to_cam.normalized() * pull
	var k := (d - pull) / d
	sprite.scale = Vector3(k, k, k)
