extends SceneTree
# Dev tool: checks the camera controls (drag, pinch, limits, compass) and saves a minimap shot.
#   cd app && xvfb-run godot --path . --rendering-driver opengl3 --script res://../tools/cam_test.gd
var world
var mm
var f := 0
class FakeM:
	var world
	var settings := {}
	func toast(_a, _b = null): pass
	func vibrate(_m): pass
func _initialize():
	root.size = Vector2i(720, 1280)
	world = load("res://scripts/world.gd").new()
	root.add_child(world)
func _process(_d):
	f += 1
	if f == 2:
		world.show_area("town")
		world.build_hero({}, "starter")
		world.hero.position = Vector3(0, 0, 6.5)
		var M = FakeM.new(); M.world = world
		mm = load("res://scripts/minimap.gd").new(); mm.setup(M)
		var cl := CanvasLayer.new(); root.add_child(cl); cl.add_child(mm); mm.position = Vector2(560, 12)
		# drag: press, move right 200 and down 100
		var z0 = world.cam_zoom; var y0 = world.cam_yaw; var p0 = world.cam_pitch
		var b := InputEventMouseButton.new(); b.button_index = MOUSE_BUTTON_LEFT; b.pressed = true; b.position = Vector2(300, 700)
		world._unhandled_input(b)
		for i in 10:
			var m := InputEventMouseMotion.new(); m.position = Vector2(300 + 20 * (i + 1), 700 + 10 * (i + 1)); m.relative = Vector2(20, 10)
			world._unhandled_input(m)
		b = b.duplicate(); b.pressed = false; world._unhandled_input(b)
		print("drag yaw ", rad_to_deg(world.cam_yaw - y0), " pitch ", rad_to_deg(p0), "->", rad_to_deg(world.cam_pitch))
		# pinch out (fingers apart) should zoom in
		for idx in 2:
			var t := InputEventScreenTouch.new(); t.index = idx; t.pressed = true; t.position = Vector2(300 + idx * 100, 600)
			world._unhandled_input(t)
		var d := InputEventScreenDrag.new(); d.index = 1; d.position = Vector2(500, 600); world._unhandled_input(d)
		print("pinch zoom ", z0, "->", world.cam_zoom)
		for idx in 2:
			var t := InputEventScreenTouch.new(); t.index = idx; t.pressed = false; world._unhandled_input(t)
		# extreme clamp
		world.set_pitch(10.0); print("max pitch ", rad_to_deg(world.cam_pitch))
		world.cam_tall = true; world.set_pitch(10.0); print("tall max pitch ", rad_to_deg(world.cam_pitch))
		world.set_zoom(100.0); print("max zoom ", world.cam_zoom)
		world.cam_far = true; world.set_zoom(100.0); print("far max zoom ", world.cam_zoom)
		world.reset_view(); world.cam_yaw = 1.0; world.face_compass(0.0)
	if f == 4:
		print("yaw while turning ", rad_to_deg(world.cam_yaw))
	if f == 90:
		print("yaw after compass ", rad_to_deg(world.cam_yaw), " goal ", world._yaw_goal)
		world.cam_yaw = deg_to_rad(-60); world._snap_camera()
	if f == 100:
		root.get_texture().get_image().save_png("/tmp/claude-0/shots/minimap.png")
		return true
	return false
