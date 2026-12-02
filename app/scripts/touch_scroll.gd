extends Node
# 1.7: drag a finger anywhere inside a window to scroll it, even when the finger lands on a card,
# a button or a picture. Godot's own ScrollContainer only scrolls when the drag starts on empty
# space, and most of our windows are wall-to-wall cards, so on a phone they felt stuck.
# A drag past SLOP takes over: the button under the finger is let go (so it does not fire), the
# nearest scrolling window under the finger moves with it, and a fling keeps it going briefly.
const SLOP := 14.0
const FRICTION := 5.0          # how fast a fling slows down (per second)
const MIN_FLING := 60.0        # px/s below which a fling just stops

var _down := false
var _dragging := false
var _start := Vector2.ZERO
var _sc: ScrollContainer = null
var _vel := 0.0
var _fling: ScrollContainer = null
var _last_t := 0
var dragged := 0               # count of drags taken over (tests read it)


func _input(e: InputEvent) -> void:
	if e is InputEventScreenTouch:
		if (e as InputEventScreenTouch).index != 0:
			return
		if e.pressed:
			_begin(e.position)
		else:
			_end()
	elif e is InputEventScreenDrag:
		if (e as InputEventScreenDrag).index == 0:
			_move(e.position, e.relative)
	elif e is InputEventMouseButton and e.device != InputEvent.DEVICE_ID_EMULATION:
		# a real mouse (desktop / tests); touch already arrives above
		if (e as InputEventMouseButton).button_index == MOUSE_BUTTON_LEFT:
			if e.pressed:
				_begin(e.position)
			else:
				_end()
			return
	elif e is InputEventMouseMotion and e.device != InputEvent.DEVICE_ID_EMULATION:
		if _down:
			_move(e.position, e.relative)
			return
	# while a drag is ours, the copies Godot makes for the mouse go nowhere either
	if _dragging and (e is InputEventMouseMotion or e is InputEventMouseButton):
		get_viewport().set_input_as_handled()


func _begin(p: Vector2) -> void:
	_down = true
	_dragging = false
	_start = p
	_sc = null
	_fling = null
	_vel = 0.0
	_last_t = Time.get_ticks_msec()


func _move(p: Vector2, rel: Vector2) -> void:
	if not _down:
		return
	if not _dragging:
		var d := p - _start
		if absf(d.y) < SLOP or absf(d.y) < absf(d.x) * 0.8:
			return
		_sc = find_scroll(p)
		if _sc == null:
			_down = false         # nothing to scroll here: leave the drag to the world
			return
		_dragging = true
		dragged += 1
		_let_go_of_button()
		rel = d                   # catch up the distance spent inside the slop
	if _sc == null or not is_instance_valid(_sc):
		return
	_sc.scroll_vertical = int(round(_sc.scroll_vertical - rel.y))
	var now := Time.get_ticks_msec()
	var dt: float = maxf(float(now - _last_t) / 1000.0, 0.001)
	_last_t = now
	_vel = lerpf(_vel, -rel.y / dt, 0.4)
	get_viewport().set_input_as_handled()


func _end() -> void:
	if _dragging:
		get_viewport().set_input_as_handled()
		if Time.get_ticks_msec() - _last_t < 80 and absf(_vel) > MIN_FLING:
			_fling = _sc
	_down = false
	_dragging = false
	_sc = null


func _process(delta: float) -> void:
	if _fling == null:
		return
	if not is_instance_valid(_fling) or not _fling.is_visible_in_tree() or absf(_vel) < MIN_FLING:
		_fling = null
		return
	var before := _fling.scroll_vertical
	_fling.scroll_vertical = int(round(before + _vel * delta))
	if _fling.scroll_vertical == before:
		_fling = null             # hit the top or bottom
		return
	_vel *= maxf(0.0, 1.0 - FRICTION * delta)


# The button the finger pressed is waiting for the finger to lift. Lift it somewhere far away so
# it un-presses without firing.
func _let_go_of_button() -> void:
	var r := InputEventMouseButton.new()
	r.button_index = MOUSE_BUTTON_LEFT
	r.pressed = false
	r.device = InputEvent.DEVICE_ID_EMULATION     # so _input above ignores it
	r.position = Vector2(-10000, -10000)
	r.global_position = r.position
	get_viewport().push_input.call_deferred(r)


# The deepest visible ScrollContainer under the point that has more content than fits.
func find_scroll(p: Vector2) -> ScrollContainer:
	var best: Array = [null]
	_walk(get_tree().root, p, best)
	return best[0]


func _walk(n: Node, p: Vector2, best: Array) -> void:
	if n is CanvasItem and not (n as CanvasItem).visible:
		return
	if n is ScrollContainer:
		var s := n as ScrollContainer
		if s.vertical_scroll_mode != ScrollContainer.SCROLL_MODE_DISABLED and s.get_global_rect().has_point(p):
			var bar := s.get_v_scroll_bar()
			if bar != null and bar.max_value - bar.page > 1.0:
				best[0] = s
	for c in n.get_children():
		_walk(c, p, best)
