extends Node3D
## Movement test scene: the miner walks the village with the chase camera.
##   godot --path client            play: tap / click the ground to walk there, drag to steer,
##                                   pinch or mouse wheel to zoom, WASD / arrows also steer
##   godot --path client -- demo    scripted route for the review clip (taps, zoom, turns)
##   add --write-movie /tmp/clip/f.png --fixed-fps 60 to record the demo frame by frame.

var village: Village
var miner: Miner
var cam: ChaseCamera
var stick: Control
var marker: Node3D
var demo := false
var t := 0.0

# steering: a drag is a thumb-stick (camera-relative, camera frame frozen while dragging so
# holding "left" walks left instead of circling); a short tap is walk-to-point
var touches := {}                  # index -> position
var drag_id := -1
var drag_from := Vector2.ZERO
var drag_t := 0.0
var drag_vec := Vector2.ZERO
var dragging := false
var pinch_dist := 0.0
var ref_yaw := 0.0
var steering := false
var goal := Vector3.ZERO
var has_goal := false
var steer_amount := 1.0

const TAP_MOVE_PX := 22.0
const START := Vector3(0, 0, 9)
# demo: [time s, action, value]
const DEMO := [
	[1.0, "tap", Vector3(0, 0, 1.0)],      # tap ahead: walk forward toward the mine
	[4.6, "zoom", 1.55],                   # zoom out
	[5.4, "tap", Vector3(-3.0, 0, -3.5)],  # tap ahead-left: turn left
	[7.4, "tap", Vector3(1.5, 0, -5.0)],   # tap right: turn right
	[9.6, "tap", Vector3(0.8, 0, 3.0)],    # tap behind: turn round, walk toward the camera
	[10.2, "zoom", 0.8],                   # zoom in on the front view
	[13.6, "tap", Vector3(0.0, 0, -2.0)],  # tap ahead: turn back toward the mine
	[16.0, "zoom", 1.0],
]
const DEMO_END := 17.5

func _ready() -> void:
	if "lab" in OS.get_cmdline_user_args():
		set_process(false)
		set_process_input(false)
		add_child(preload("res://gait_lab.gd").new())
		return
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
	miner.setup()
	miner.position = START
	miner.cam = cam
	cam.target = miner
	cam.snap()
	marker = _make_marker()
	add_child(marker)
	stick = preload("res://stick.gd").new()
	var cl := CanvasLayer.new()
	add_child(cl)
	cl.add_child(stick)

func _process(dt: float) -> void:
	t += dt
	if demo:
		_run_demo(dt)
	steer_amount = 1.0
	var dir := _stick_dir()
	if dir != Vector2.ZERO:
		has_goal = false
	elif has_goal:
		var to := Vector2(goal.x - miner.position.x, goal.z - miner.position.z)
		# stop early enough that finishing the step lands on the spot
		if to.length() <= maxf(0.12, miner.stop_distance() * 0.9) and miner.speed > 0.0:
			has_goal = false
		elif to.length() > 0.12:
			dir = to.normalized()
		else:
			has_goal = false
	miner.steer(dir, steer_amount)
	miner.tick(dt)
	cam.tick(dt)
	miner.place_card()
	marker.visible = has_goal
	if has_goal:
		marker.position = goal
		var s := 1.0 + 0.12 * sin(t * 8.0)
		marker.scale = Vector3(s, 1, s)

func _run_demo(dt: float) -> void:
	for ev in DEMO:
		if t >= ev[0] and t - dt < ev[0]:
			if ev[1] == "tap":
				_set_goal(ev[2])
			elif ev[1] == "zoom":
				cam.zoom_goal = ev[2]
	if t >= DEMO_END:
		get_tree().quit()

func _set_goal(p: Vector3) -> void:
	goal = Vector3(p.x, 0, p.z)
	has_goal = true

func _stick_dir() -> Vector2:
	var v := drag_vec if dragging else Vector2.ZERO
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
	steer_amount = v.length()       # partial stick = slower, shorter steps
	var fwd := Vector2(-sin(ref_yaw), -cos(ref_yaw))
	var right := Vector2(cos(ref_yaw), -sin(ref_yaw))
	return (right * v.x + fwd * -v.y).normalized()

func _ground_at(screen: Vector2) -> Variant:
	var o := cam.project_ray_origin(screen)
	var n := cam.project_ray_normal(screen)
	if n.y > -0.01:
		return null
	return o + n * (-o.y / n.y)

func _input(e: InputEvent) -> void:
	if e is InputEventMouseButton and e.pressed:
		if e.button_index == MOUSE_BUTTON_WHEEL_UP:
			cam.zoom_by(1.0 / 1.1)
		elif e.button_index == MOUSE_BUTTON_WHEEL_DOWN:
			cam.zoom_by(1.1)
		return
	if e is InputEventScreenTouch:
		if e.pressed:
			touches[e.index] = e.position
			if touches.size() == 1:
				drag_id = e.index
				drag_from = e.position
				drag_t = t
				drag_vec = Vector2.ZERO
				dragging = false
			elif touches.size() == 2:
				# second finger: pinch zoom, cancel the drag
				dragging = false
				drag_id = -1
				drag_vec = Vector2.ZERO
				stick.hide_stick()
				var p: Array = touches.values()
				pinch_dist = (p[0] as Vector2).distance_to(p[1])
		else:
			if e.index == drag_id:
				if not dragging and e.position.distance_to(drag_from) < TAP_MOVE_PX * _ui_scale() and t - drag_t < 0.5:
					var hit = _ground_at(e.position)
					if hit != null:
						_set_goal(hit)
				dragging = false
				drag_id = -1
				drag_vec = Vector2.ZERO
				stick.hide_stick()
			touches.erase(e.index)
	elif e is InputEventScreenDrag:
		touches[e.index] = e.position
		if touches.size() >= 2:
			var p: Array = touches.values()
			var d := (p[0] as Vector2).distance_to(p[1])
			if pinch_dist > 1.0 and d > 1.0:
				cam.zoom_by(pinch_dist / d)
			pinch_dist = d
		elif e.index == drag_id:
			var r := 70.0 * _ui_scale()
			if not dragging and e.position.distance_to(drag_from) >= TAP_MOVE_PX * _ui_scale():
				dragging = true
				stick.show_at(drag_from)
			if dragging:
				drag_vec = ((e.position - drag_from) / r).limit_length(1.0)
				stick.move_knob(drag_from + drag_vec * r)

func _ui_scale() -> float:
	return get_viewport().get_visible_rect().size.y / 1170.0

func _make_marker() -> Node3D:
	# small gold ring on the ground where the player tapped
	var m := MeshInstance3D.new()
	var tm := TorusMesh.new()
	tm.inner_radius = 0.26
	tm.outer_radius = 0.36
	tm.rings = 24
	m.mesh = tm
	var mat := StandardMaterial3D.new()
	mat.albedo_color = Color(0.96, 0.86, 0.55, 0.85)
	mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	m.material_override = mat
	m.scale = Vector3(1, 0.15, 1)
	m.position.y = 0.2
	var root := Node3D.new()
	root.add_child(m)
	root.visible = false
	return root
