extends Camera3D
class_name ChaseCamera
## Third-person camera: above and behind the miner, watching them walk forward.
## Its yaw trails the miner's heading, so a turn first shows the profile, then the camera
## swings in behind. The pitch is fixed to match the bake (tools/miner_rig.py DEPTH_K:
## height / distance = 0.5), which keeps planted feet planted in the back and front views.

@export var back := 4.6
@export var up := 2.8             # keep up / back == DEPTH_K in tools/miner_rig.py
@export var look_ahead := 2.4
@export var look_height := 0.95
@export var follow_time := 0.55   # s, how far the camera yaw trails the heading
@export var pos_time := 0.0       # no positional smoothing: camera and feet move together

@export var hold_angle := deg_to_rad(100.0)  # walking toward the camera: don't swing round
var zoom := 1.0                   # distance multiplier; pitch never changes with zoom
var zoom_goal := 1.0
const ZOOM_MIN := 0.6
const ZOOM_MAX := 1.8

var target: Miner
var fixed := false                # stationary camera (gait lab)

func hold_at(pos: Vector3, look: Vector3) -> void:
	fixed = true
	global_position = pos
	look_at(look, Vector3.UP)
var cam_yaw := 0.0
var focus := Vector3.ZERO

func follow() -> void:
	fixed = false
	snap()

func snap() -> void:
	cam_yaw = target.yaw
	zoom = zoom_goal
	focus = target.global_position
	_apply()

func tick(dt: float) -> void:
	# trail the heading while he walks away or sideways; when he turns to walk toward the
	# camera, hold the yaw so his front and full body stay in view instead of orbiting
	# judged on where he is heading (not mid-turn), so a turn-round is held from the start
	var rel := absf(wrapf(target.want_yaw - cam_yaw, -PI, PI))
	if rel < hold_angle and target.speed > 0.05:
		cam_yaw = lerp_angle(cam_yaw, target.yaw, 1.0 - exp(-dt / follow_time))
	zoom = lerpf(zoom, zoom_goal, 1.0 - exp(-dt / 0.15))
	if pos_time > 0.0:
		focus = focus.lerp(target.global_position, 1.0 - exp(-dt / pos_time))
	else:
		focus = target.global_position
	if fixed:
		return
	_apply()

func _apply() -> void:
	var fwd := Vector3(-sin(cam_yaw), 0, -cos(cam_yaw))
	global_position = focus - fwd * back * zoom + Vector3.UP * up * zoom
	look_at(focus + fwd * look_ahead * zoom + Vector3.UP * look_height, Vector3.UP)

func zoom_by(f: float) -> void:
	zoom_goal = clampf(zoom_goal * f, ZOOM_MIN, ZOOM_MAX)
