extends Camera3D
class_name ChaseCamera
## Third-person camera: above and behind the miner, watching them walk forward.
## Its yaw trails the miner's heading, so a turn first shows the profile, then the camera
## swings in behind. The pitch is fixed to match the bake (tools/miner_rig.py DEPTH_K:
## height / distance = 0.5), which keeps planted feet planted in the back and front views.

@export var back := 4.6
@export var up := 2.3
@export var look_ahead := 2.4
@export var look_height := 0.95
@export var follow_time := 0.55   # s, how far the camera yaw trails the heading
@export var pos_time := 0.08

var target: Miner
var cam_yaw := 0.0
var focus := Vector3.ZERO

func snap() -> void:
	cam_yaw = target.yaw
	focus = target.global_position
	_apply()

func tick(dt: float) -> void:
	cam_yaw = lerp_angle(cam_yaw, target.yaw, 1.0 - exp(-dt / follow_time))
	focus = focus.lerp(target.global_position, 1.0 - exp(-dt / pos_time))
	_apply()

func _apply() -> void:
	var fwd := Vector3(-sin(cam_yaw), 0, -cos(cam_yaw))
	global_position = focus - fwd * back + Vector3.UP * up
	look_at(focus + fwd * look_ahead + Vector3.UP * look_height, Vector3.UP)
