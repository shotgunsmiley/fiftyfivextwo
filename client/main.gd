extends Node3D
## Movement test scene: the miner walks the village with the chase camera.
##   godot --path client                 play (touch-drag anywhere / WASD / arrows)
##   godot --path client -- demo         scripted route: walk, turn left, turn right, stop
##   add --write-movie /tmp/clip/f.png --fixed-fps 30 to record the demo frame by frame.

var village: Village
var miner: Miner
var cam: ChaseCamera
var stick: Control
var demo := false
var t := 0.0

# touch / key steering, camera-relative, with the camera frame frozen while steering so
# holding "left" walks left instead of circling as the camera swings round
var touch_id := -1
var touch_from := Vector2.ZERO
var touch_vec := Vector2.ZERO
var ref_yaw := 0.0
var steering := false

const START := Vector3(0, 0, 9)
# demo: [time s, world direction (x, z) or ZERO to stop]
const ROUTE := [
	[1.0, Vector2(0, -1)],     # walk forward, toward the mine
	[5.4, Vector2(-1, 0)],     # turn left
	[7.0, Vector2(0, -1)],     # turn right
	[9.0, Vector2(1, 0)],      # turn right
	[10.8, Vector2(0, -1)],    # turn left
	[12.4, Vector2.ZERO],      # stop
	[14.2, Vector2(0, 1)],     # turn round, walk toward the camera
	[15.6, Vector2.ZERO],      # stop
]
const DEMO_END := 17.6

func _ready() -> void:
	demo = "demo" in OS.get_cmdline_user_args()
	village = Village.new()
	add_child(village)
	village.build()
	cam = ChaseCamera.new()
	cam.fov = 62
	cam.far = 400
	add_child(cam)
	cam.make_current()
	miner = Miner.new()
	add_child(miner)
	miner.position = START
	miner.cam = cam
	cam.target = miner
	cam.snap()
	stick = preload("res://stick.gd").new()
	var cl := CanvasLayer.new()
	add_child(cl)
	cl.add_child(stick)

func _process(dt: float) -> void:
	t += dt
	if demo:
		var d := Vector2.ZERO
		for step in ROUTE:
			if t >= step[0]:
				d = step[1]
		miner.steer(d)
		if t >= DEMO_END:
			get_tree().quit()
	else:
		miner.steer(_input_dir())
	miner.tick(dt)
	cam.tick(dt)
	miner.place_card()

func _input_dir() -> Vector2:
	var v := touch_vec
	var k := Vector2(
		Input.get_axis("ui_left", "ui_right") + float(Input.is_key_pressed(KEY_D)) - float(Input.is_key_pressed(KEY_A)),
		Input.get_axis("ui_up", "ui_down") + float(Input.is_key_pressed(KEY_S)) - float(Input.is_key_pressed(KEY_W)))
	if k.length() > 0.1:
		v = k.limit_length(1.0)
	if v.length() < 0.15:
		steering = false
		return Vector2.ZERO
	if not steering:
		steering = true
		ref_yaw = cam.cam_yaw
	var fwd := Vector2(-sin(ref_yaw), -cos(ref_yaw))
	var right := Vector2(cos(ref_yaw), -sin(ref_yaw))
	return (right * v.x + fwd * -v.y).normalized()

func _input(e: InputEvent) -> void:
	if e is InputEventScreenTouch:
		if e.pressed and touch_id == -1:
			touch_id = e.index
			touch_from = e.position
			touch_vec = Vector2.ZERO
			stick.show_at(e.position)
		elif not e.pressed and e.index == touch_id:
			touch_id = -1
			touch_vec = Vector2.ZERO
			stick.hide_stick()
	elif e is InputEventScreenDrag and e.index == touch_id:
		var r := 70.0 * get_viewport().get_visible_rect().size.y / 1170.0
		touch_vec = ((e.position - touch_from) / r).limit_length(1.0)
		stick.move_knob(touch_from + touch_vec * r)
