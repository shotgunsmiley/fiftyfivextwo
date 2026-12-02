extends Node3D
# 1.4 live players: everyone else in your world and area, in their own look, walking the
# paths their phones tapped. Updates come from live.gd every server tick (0.6 s); between
# ticks each player glides along its path at the speed its phone walked it.
# Other players do not block you (no one can trap you in a doorway).

const HeroScript = preload("res://scripts/hero.gd")
const Person = preload("res://scripts/paper/person.gd")
const MAX_DRAWN := 30
const BUSY_ICONS := {"forge": "anvil", "arena": "swords", "hall": "dice", "exchange": "coin", "garden": "flower",
	"tavern": "bubble", "board": "scroll", "market": "stall", "tailor": "scissors", "wardrobe": "hanger",
	"network": "emblem_crystal", "profile": "star", "mine": "pickaxe", "fishing": "star", "boss": "swords",
	"menu": "menu", "layout": "layout", "square": "banner"}     # square: an open challenge (B21)
const SAY_SECONDS := 5.0
const NAME_COLOR := Color("#f5e7b8")
const FRIEND_COLOR := Color("#7fe3d3")

var W                        # world.gd
var others := {}             # username -> {n, tag, path: Array[Vector2], speed, busy, bubble, bubble_t, key}
var friends := {}            # username (lower case) -> true: their name plates show in teal
var _cull_t := 0.0
var my_bubble: Label3D = null
var my_bubble_t := 0.0
var war_colors := false       # City War: name plates show each player's city colour in the Hollow Deep
const CITY_COLORS := {"ember": Color("#ff7a66"), "tide": Color("#7ab0ff")}


func setup(w) -> void:
	W = w


func count() -> int:
	return others.size()


func clear_all() -> void:
	for nm in others.keys():
		_remove(nm)


func apply(p: Dictionary) -> void:
	for r in p.get("j", []):
		_add(r)
	for nm in p.get("l", []):
		_remove(str(nm))
	for r in p.get("m", []):
		_move(r)
	for r in p.get("b", []):
		_busy(str(r.get("i", "")), str(r.get("b", "")))
	for r in p.get("k", []):
		_relook(r)
	for r in p.get("c", []):
		say(str(r.get("i", "")), str(r.get("m", "")))
	for r in p.get("e", []):
		var o = others.get(str(r.get("i", "")))
		if o != null and is_instance_valid(o["n"]):
			o["n"].emote(str(r.get("e", "wave")))
	if p.has("j"):
		_cull_t = 0.0


func _plate(nm: String, lv: int) -> String:
	return "%s  (Lv %d)" % [nm, lv]


func _add(r: Dictionary) -> void:
	var nm := str(r.get("i", ""))
	if nm == "":
		return
	if others.has(nm):
		_relook(r)
		_move(r)
		_busy(nm, str(r.get("b", "")))
		return
	var h = Person.make()
	add_child(h)
	var look = r.get("k", {})
	look = look if typeof(look) == TYPE_DICTIONARY else {}
	h.build(look, "starter")
	h.position = Vector3(float(r.get("x", 0)), 0, float(r.get("z", 0)))
	var lv := int(r.get("lv", 1))
	var tag: Label3D = W._label3d(_plate(nm, lv), 24, FRIEND_COLOR if friends.has(nm.to_lower()) else NAME_COLOR)
	tag.position = Vector3(0, 2.5 if str(look.get("set_title", "")) != "" else 2.28, 0)
	h.add_child(tag)
	W.add_player_body(h)   # soft: you walk through other players but never stop on one
	others[nm] = {"n": h, "tag": tag, "path": [], "speed": 2.0, "busy": null, "bubble": null, "bubble_t": 0.0,
		"key": JSON.stringify(look), "lv": lv, "walking": false, "city": str(look.get("city", ""))}
	_tint(nm)
	_move(r)
	_busy(nm, str(r.get("b", "")))
	if str(r.get("say", "")) != "":
		say(nm, str(r["say"]))


func _remove(nm: String) -> void:
	var o = others.get(nm)
	if o == null:
		return
	W.remove_player_body(o["n"])
	if is_instance_valid(o["n"]):
		o["n"].queue_free()
	others.erase(nm)


func _move(r: Dictionary) -> void:
	var o = others.get(str(r.get("i", "")))
	if o == null or not is_instance_valid(o["n"]):
		return
	var h: Node3D = o["n"]
	var start := Vector2(float(r.get("x", h.position.x)), float(r.get("z", h.position.z)))
	var cur := Vector2(h.position.x, h.position.z)
	var path: Array = []
	if cur.distance_to(start) > 4.0:
		h.position = Vector3(start.x, 0, start.y)       # too far behind: catch up at once
	elif cur.distance_to(start) > 0.3:
		path.append(start)
	for q in r.get("p", []):
		if typeof(q) == TYPE_ARRAY and q.size() >= 2:
			path.append(Vector2(float(q[0]), float(q[1])))
	o["path"] = path
	o["speed"] = clampf(float(r.get("s", 2.0)), 0.5, 5.0)


func _busy(nm: String, what: String) -> void:
	var o = others.get(nm)
	if o == null or not is_instance_valid(o["n"]):
		return
	if o["busy"] != null and is_instance_valid(o["busy"]):
		o["busy"].queue_free()
	o["busy"] = null
	if what == "" or not BUSY_ICONS.has(what):
		return
	var tex = load("res://icons/%s.png" % BUSY_ICONS[what])
	if tex == null:
		return
	var s := Sprite3D.new()
	s.texture = tex
	s.pixel_size = 0.0075
	s.billboard = BaseMaterial3D.BILLBOARD_ENABLED
	s.no_depth_test = true
	s.render_priority = 4
	s.position = Vector3(0, float(o["tag"].position.y) + 0.42, 0)
	o["n"].add_child(s)
	o["busy"] = s


func _relook(r: Dictionary) -> void:
	var o = others.get(str(r.get("i", "")))
	if o == null or not is_instance_valid(o["n"]) or not r.has("k"):
		return
	var look = r.get("k", {})
	look = look if typeof(look) == TYPE_DICTIONARY else {}
	var key := JSON.stringify(look)
	o["city"] = str(look.get("city", o.get("city", "")))
	_tint(str(r["i"]))
	var lv := int(r.get("lv", o["lv"]))
	if lv != int(o["lv"]):
		o["lv"] = lv
		o["tag"].text = _plate(str(r["i"]), lv)
	if key == o["key"]:
		return
	o["key"] = key
	var h = o["n"]
	var keep: Array = []
	for k in ["tag", "busy", "bubble"]:
		if o[k] != null and is_instance_valid(o[k]):
			h.remove_child(o[k])
			keep.append(o[k])
	h.build(look, "starter")
	for n in keep:
		h.add_child(n)
	if o["walking"]:
		h.set_walking(true, o["speed"])


func _bubble(parent: Node3D, text: String, y: float) -> Label3D:
	var l: Label3D = W._label3d(text, 26, Color("#ffe25a"))
	l.width = 300.0
	l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	l.outline_size = 10
	l.position = Vector3(0, y, 0)
	parent.add_child(l)
	return l


# A chat line over someone's head (the classic yellow text) for a few seconds.
func say(nm: String, text: String) -> void:
	var o = others.get(nm)
	if o == null or not is_instance_valid(o["n"]) or text.strip_edges() == "":
		return
	if o["bubble"] != null and is_instance_valid(o["bubble"]):
		o["bubble"].queue_free()
	o["bubble"] = _bubble(o["n"], text.left(120), float(o["tag"].position.y) + 0.85)
	o["bubble_t"] = SAY_SECONDS


func say_self(text: String) -> void:
	if my_bubble != null and is_instance_valid(my_bubble):
		my_bubble.queue_free()
	my_bubble = _bubble(W.hero, text.left(120), 2.6)
	my_bubble_t = SAY_SECONDS


func set_friends(names: Array) -> void:
	friends.clear()
	for n in names:
		friends[str(n).to_lower()] = true
	for nm in others.keys():
		_tint(nm)


func set_war_colors(on: bool) -> void:
	war_colors = on
	for nm in others.keys():
		_tint(nm)


func city_of(nm: String) -> String:
	var o = others.get(nm)
	return "" if o == null else str(o.get("city", ""))


func _tint(nm: String) -> void:
	var o = others.get(nm)
	if o == null or not is_instance_valid(o["tag"]):
		return
	var col: Color = FRIEND_COLOR if friends.has(nm.to_lower()) else NAME_COLOR
	if war_colors and CITY_COLORS.has(str(o.get("city", ""))):
		col = CITY_COLORS[str(o["city"])]
	o["tag"].modulate = col


func position_of(nm: String):
	var o = others.get(nm)
	if o == null or not is_instance_valid(o["n"]):
		return null
	return o["n"].position


# The player whose body is under a tap, or "".
func pick(screen_pos: Vector2, cam: Camera3D) -> String:
	# 1.5: a direct hit on the body only (about half a metre round it on screen, 30-64 px),
	# so tapping the ground near a passer-by walks instead of opening their card
	var best := ""
	var best_s := 1.0
	for nm in others.keys():
		var h: Node3D = others[nm]["n"]
		if not is_instance_valid(h) or not h.visible:
			continue
		for y in [0.5, 1.0, 1.5]:
			var at := h.position + Vector3(0, y, 0)
			if cam.is_position_behind(at):
				continue
			var a := cam.unproject_position(at)
			var r := clampf(a.distance_to(cam.unproject_position(at + cam.global_transform.basis.x * 0.42)), 30.0, 64.0)
			var sc := a.distance_to(screen_pos) / r
			if sc < best_s:
				best_s = sc
				best = nm
	return best


func _process(delta: float) -> void:
	if my_bubble != null:
		my_bubble_t -= delta
		if my_bubble_t <= 0.0:
			if is_instance_valid(my_bubble):
				my_bubble.queue_free()
			my_bubble = null
	_cull_t -= delta
	if _cull_t <= 0.0:
		_cull_t = 0.5
		_cull()
	for nm in others.keys():
		var o: Dictionary = others[nm]
		var h = o["n"]
		if not is_instance_valid(h):
			continue
		if o["bubble"] != null:
			o["bubble_t"] = float(o["bubble_t"]) - delta
			if float(o["bubble_t"]) <= 0.0:
				if is_instance_valid(o["bubble"]):
					o["bubble"].queue_free()
				o["bubble"] = null
		var path: Array = o["path"]
		if path.is_empty():
			if o["walking"]:
				o["walking"] = false
				h.set_walking(false)
			continue
		var sp := float(o["speed"])
		# a little faster while there is a lot left, so a late update does not leave them behind
		var left := 0.0
		var at := Vector2(h.position.x, h.position.z)
		for q in path:
			left += at.distance_to(q)
			at = q
		var step := sp * delta * (1.0 + clampf((left - sp * 2.0) / 20.0, 0.0, 0.5))
		if not o["walking"]:
			o["walking"] = true
			h.set_walking(true, sp)
		while step > 0.0 and not path.is_empty():
			var cur := Vector2(h.position.x, h.position.z)
			var tgt: Vector2 = path[0]
			var d := cur.distance_to(tgt)
			if d > 0.02:
				W._face(Vector3(tgt.x, 0, tgt.y), h)
			if d <= step:
				h.position = Vector3(tgt.x, 0, tgt.y)
				step -= d
				path.pop_front()
			else:
				var nxt := cur + (tgt - cur) / d * step
				h.position = Vector3(nxt.x, 0, nxt.y)
				step = 0.0


# Only the nearest MAX_DRAWN are drawn, so a crowded square stays smooth on older phones.
func _cull() -> void:
	if others.size() <= MAX_DRAWN:
		for nm in others.keys():
			if is_instance_valid(others[nm]["n"]):
				others[nm]["n"].visible = true
		return
	var me: Vector3 = W.hero.position
	var names := others.keys()
	names.sort_custom(func(a, b): return (others[a]["n"].position as Vector3).distance_squared_to(me) < (others[b]["n"].position as Vector3).distance_squared_to(me))
	for i in range(names.size()):
		var h = others[names[i]]["n"]
		if is_instance_valid(h):
			h.visible = i < MAX_DRAWN
