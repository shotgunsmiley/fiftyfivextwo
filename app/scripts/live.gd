extends Node
# 1.4 live connection: which world you are on, and everyone else in it.
# Opens a WebSocket to <server>/live. If that will not connect (some mobile networks), it
# polls POST /live/poll every 1.2 s instead and keeps trying the WebSocket once a minute.
# The phone only sends where it is going (the tapped path) and what it is doing; the server
# sends back, every 0.6 s, what changed for the other players in the same world and area.

signal ticked(p: Dictionary)          # one server tick: j(oined), l(eft), m(oved), b(usy), k (look), c(hat), e(mote)
signal welcomed(world: int, worlds: Array)
signal state_changed(mode: String)    # "off", "connecting", "live", "poll"
signal refused(code: String, message: String)

const POLL_EVERY := 1.2
const PING_EVERY := 15.0
const CONNECT_TIMEOUT := 8.0
const WS_RETRY := 60.0

var M                       # main.gd
var world := 0              # 0 = not in a world
var mode := "off"
var worlds: Array = []
var ws: WebSocketPeer = null
var _t := 0.0               # seconds in the current connect / since the last ping
var _fails := 0
var _retry_in := 0.0
var _poll_in := 0.0
var _polling := false
var _queue: Array = []      # messages waiting for the next poll
var _area := ""
var _busy := ""
var _stopped_by_server := false


func setup(main) -> void:
	M = main


func join(w: int) -> void:
	world = w
	_stopped_by_server = false
	_fails = 0
	_queue.clear()
	if ws != null:
		ws.close()
		ws = null
	if mode == "poll":
		await M.api.post("/live/leave", {})
	_open_ws()


func stop() -> void:
	if ws != null:
		ws.close()
		ws = null
	if mode == "poll":
		M.api.post("/live/leave", {})
	world = 0
	_set_mode("off")


func world_name(w: int = -1) -> String:
	return "World %d" % (world if w < 0 else w)


# ---------------------------------------------------------------- what the hero does
func _here() -> Dictionary:
	var h: Node3D = M.world.hero
	return {"a": _area, "x": snappedf(h.position.x, 0.01), "z": snappedf(h.position.z, 0.01)}


func on_area(area: String) -> void:
	_area = area if area in ["town", "mine", "lake", "hollow"] else ""
	_busy = ""
	var m := _here()
	m["t"] = "at"
	send(m)


func on_hero_moved(points: Array, speed: float) -> void:
	var h: Node3D = M.world.hero
	var p := []
	for q in points:
		p.append([snappedf(q.x, 0.01), snappedf(q.y, 0.01)])
	send({"t": "go", "x": snappedf(h.position.x, 0.01), "z": snappedf(h.position.z, 0.01), "p": p, "s": speed})


func set_busy(what: String) -> void:
	if what == _busy:
		return
	_busy = what
	send({"t": "busy", "b": what})


func send(msg: Dictionary) -> void:
	if world == 0:
		return
	if mode == "live" and ws != null and ws.get_ready_state() == WebSocketPeer.STATE_OPEN:
		ws.send_text(JSON.stringify(msg))
	elif mode == "poll":
		_queue.append(msg)
		if _queue.size() > 20:
			_queue = _queue.slice(_queue.size() - 20)


# ---------------------------------------------------------------- connection
func _set_mode(m: String) -> void:
	if m != mode:
		mode = m
		state_changed.emit(m)


func _ws_url() -> String:
	var b: String = M.api.base_url
	if b.begins_with("https://"):
		return "wss://" + b.substr(8) + "/live"
	if b.begins_with("http://"):
		return "ws://" + b.substr(7) + "/live"
	return b + "/live"


func _open_ws() -> void:
	_said_hi = false
	ws = WebSocketPeer.new()
	ws.inbound_buffer_size = 1 << 18
	ws.heartbeat_interval = 0.0
	if ws.connect_to_url(_ws_url()) != OK:
		_ws_failed()
		return
	_t = 0.0
	if mode != "poll":
		_set_mode("connecting")


func _ws_failed() -> void:
	if ws != null:
		ws.close()
	ws = null
	if world == 0 or _stopped_by_server:
		return
	_fails += 1
	if _fails >= 2:
		if mode != "poll":
			_set_mode("poll")
			_poll_in = 0.0
		_retry_in = WS_RETRY
	else:
		_retry_in = 2.0


func _process(delta: float) -> void:
	if world == 0:
		return
	if ws != null:
		ws.poll()
		var st := ws.get_ready_state()
		if st == WebSocketPeer.STATE_CONNECTING:
			_t += delta
			if _t > CONNECT_TIMEOUT:
				_ws_failed()
		elif st == WebSocketPeer.STATE_OPEN:
			if mode != "live" and not _said_hi:
				_said_hi = true
				var hi := _here()
				hi["t"] = "hi"
				hi["tok"] = M.api.token
				hi["w"] = world
				ws.send_text(JSON.stringify(hi))
			while ws != null and ws.get_available_packet_count() > 0:
				var d = JSON.parse_string(ws.get_packet().get_string_from_utf8())
				if typeof(d) == TYPE_DICTIONARY:
					_on_msg(d)
			_t += delta
			if _t > PING_EVERY and ws != null:
				_t = 0.0
				ws.send_text("{\"t\":\"ping\"}")
		elif st == WebSocketPeer.STATE_CLOSED:
			_said_hi = false
			var was_live := mode == "live"
			ws = null
			if _stopped_by_server:
				_set_mode("off")
				return
			if was_live:
				# a dropped signal or a server restart: try again straight away
				_fails = 0
				_set_mode("connecting")
				_retry_in = 1.5
			else:
				_ws_failed()
	elif _retry_in > 0.0:
		_retry_in -= delta
		if _retry_in <= 0.0:
			_open_ws()
	if mode == "poll":
		_poll_in -= delta
		if _poll_in <= 0.0 and not _polling:
			_poll_in = POLL_EVERY
			_poll()


var _said_hi := false


func _on_msg(d: Dictionary) -> void:
	match str(d.get("t", "")):
		"hi":
			_fails = 0
			world = int(d.get("w", world))
			worlds = d.get("worlds", [])
			_set_mode("live")
			welcomed.emit(world, worlds)
			_t = 0.0
		"tick":
			if d.has("worlds") and typeof(d["worlds"]) == TYPE_ARRAY:
				worlds = d["worlds"]
			ticked.emit(d)
		"err":
			_stopped_by_server = true
			refused.emit(str(d.get("error", "")), str(d.get("message", "")))
		"bye":
			if str(d.get("why", "")) == "replaced":
				_stopped_by_server = true
				refused.emit("replaced", "You joined from another phone, so this one left the world.")


func _poll() -> void:
	_polling = true
	var body := _here()
	body["w"] = world
	body["msgs"] = _queue
	_queue = []
	var r: Dictionary = await M.api.post("/live/poll", body)
	_polling = false
	if mode != "poll":
		return
	if not r.get("ok", false):
		var code := str(r.get("error", ""))
		if code == "not_found":
			# a server from before 1.4: no live players there, so stop asking
			_stopped_by_server = true
			stop()
			return
		if code in ["world_full", "live_full"]:
			_stopped_by_server = true
			stop()
			refused.emit(code, str(r.get("message", "")))
		return
	world = int(r.get("w", world))
	for p in r.get("ticks", []):
		if typeof(p) == TYPE_DICTIONARY:
			if p.has("worlds") and typeof(p["worlds"]) == TYPE_ARRAY:
				worlds = p["worlds"]
				welcomed.emit(world, worlds)
			ticked.emit(p)
