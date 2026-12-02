extends Node
# Crowd test (paper style prototype): walks 1, 10, 25 and then 50 extra people in circles around
# you, in whichever art style is on, and measures the frame rate for each step. Run it once in
# CLASSIC and once in PAPER on the same spot to compare. Results stay on screen until you tap.

const HeroScript = preload("res://scripts/hero.gd")
const PaperHeroScript = preload("res://scripts/paper/paper_hero.gd")
const STEPS := [1, 10, 25, 50]
const SETTLE := 3.0          # seconds to let a step warm up before measuring
const MEASURE := 8.0

var world
var people: Array = []
var step := -1
var t := 0.0
var times := PackedFloat32Array()
var results: Array = []
var label: Label
var layer: CanvasLayer
var center := Vector3.ZERO


func start(w) -> void:
	world = w
	center = world.hero.global_position
	layer = CanvasLayer.new()
	layer.layer = 50
	add_child(layer)
	var panel := PanelContainer.new()
	panel.position = Vector2(16, 120)
	var sb := StyleBoxFlat.new()
	sb.bg_color = Color(0.08, 0.06, 0.05, 0.78)
	sb.set_corner_radius_all(10)
	sb.set_content_margin_all(14)
	panel.add_theme_stylebox_override("panel", sb)
	panel.mouse_filter = Control.MOUSE_FILTER_PASS
	layer.add_child(panel)
	label = Label.new()
	label.add_theme_font_size_override("font_size", 26)
	label.add_theme_color_override("font_color", Color("#f3ead6"))
	panel.add_child(label)
	_next()


func _next() -> void:
	step += 1
	t = 0.0
	times.clear()
	if step >= STEPS.size():
		_finish()
		return
	var want: int = STEPS[step]
	var rng := RandomNumberGenerator.new()
	rng.seed = 55
	while people.size() < want:
		var h = (PaperHeroScript if world.art_style == "paper" else HeroScript).new()
		world.add_child(h)
		h.build(HeroScript.random_look(rng) if world.art_style != "paper" else {}, "starter")
		var i := people.size()
		people.append({"n": h, "r": 2.0 + float(i % 5) * 1.1, "a": rng.randf() * TAU, "s": 0.35 + rng.randf() * 0.4})
		h.set_walking(true, 2.0)


func _process(delta: float) -> void:
	if world == null:
		return
	for p in people:
		var h: Node3D = p["n"]
		var r: float = p["r"]
		p["a"] = float(p["a"]) + delta * 2.0 / r
		var a: float = p["a"]
		h.global_position = center + Vector3(cos(a) * r, 0, sin(a) * r)
		h.look_at(center + Vector3(cos(a + 0.1) * r, 0, sin(a + 0.1) * r), Vector3.UP)
	if step >= STEPS.size():
		return
	t += delta
	if t > SETTLE:
		times.append(delta)
	var fps := Engine.get_frames_per_second()
	label.text = "CROWD TEST (%s)\n%d extra people\nFPS now: %d\nstep %d of %d" % [world.art_style.to_upper(), people.size(), fps, step + 1, STEPS.size()]
	if t > SETTLE + MEASURE:
		var arr := Array(times)
		arr.sort()
		var sum := 0.0
		for v in arr:
			sum += v
		var avg := sum / maxf(1.0, arr.size())
		var p99: float = arr[int(arr.size() * 0.99)] if arr.size() > 0 else 0.0
		results.append("%2d people: %4.1f fps avg, %4.1f ms avg, %4.1f ms worst 1%%" % [people.size(), 1.0 / maxf(avg, 0.0001), avg * 1000.0, p99 * 1000.0])
		_next()


func _finish() -> void:
	for p in people:
		(p["n"] as Node).queue_free()
	people.clear()
	var txt := "CROWD TEST (%s) DONE\n%s\n\n%s\nTap here to close." % [world.art_style.to_upper(), OS.get_model_name(), "\n".join(results)]
	label.text = txt
	print(txt)
	label.mouse_filter = Control.MOUSE_FILTER_STOP
	label.gui_input.connect(func(e):
		if e is InputEventMouseButton and e.pressed:
			queue_free())
