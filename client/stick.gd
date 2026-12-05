extends Control
## Small floating thumb-stick drawn where the finger lands; hidden otherwise.

var base := Vector2.ZERO
var knob := Vector2.ZERO
var on := false

func _ready() -> void:
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	set_anchors_preset(Control.PRESET_FULL_RECT)

func show_at(p: Vector2) -> void:
	base = p
	knob = p
	on = true
	queue_redraw()

func move_knob(p: Vector2) -> void:
	knob = p
	queue_redraw()

func hide_stick() -> void:
	on = false
	queue_redraw()

func _draw() -> void:
	if not on:
		return
	var s := get_viewport_rect().size.y / 1170.0
	draw_circle(base, 70.0 * s, Color(0.17, 0.16, 0.19, 0.28))
	draw_arc(base, 70.0 * s, 0, TAU, 48, Color(0.91, 0.84, 0.68, 0.8), 3.0 * s, true)
	draw_circle(knob, 28.0 * s, Color(0.91, 0.84, 0.68, 0.9))
