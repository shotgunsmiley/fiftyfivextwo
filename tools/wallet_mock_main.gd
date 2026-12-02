extends Control
# Dev tool: the few parts of main.gd that the flower-games screen calls, so tools/wallet_e2e.gd
# can drive the real screen script against a real (local test) server without the 3D world.
const UI = preload("res://scripts/ui.gd")
const ApiScript = preload("res://scripts/api.gd")
var api
var profile := {}
var settings := {}
var world = null
var panel: VBoxContainer
var ts
var sc: ScrollContainer
var toasts: Array = []
var pending_challenge := ""


func setup(url: String) -> void:
	size = Vector2(720, 1280)
	theme = UI.make_theme()
	var bg := ColorRect.new()
	bg.color = Color("#1e1a16")
	bg.size = size
	add_child(bg)
	ts = preload("res://scripts/touch_scroll.gd").new()
	add_child(ts)
	api = ApiScript.new()
	api.base_url = url
	add_child(api)
	sc = ScrollContainer.new()
	sc.position = Vector2(16, 16)
	sc.size = Vector2(688, 1248)
	add_child(sc)
	panel = VBoxContainer.new()
	panel.custom_minimum_size = Vector2(680, 0)
	sc.add_child(panel)


func open_flowers() -> void:
	var f = load("res://scripts/screens/flowers.gd").new()
	panel.add_child(f)
	f.init(self)


func open_arena():
	var a = load("res://scripts/screens/arena.gd").new()
	a.custom_minimum_size = Vector2(680, 1240)
	panel.add_child(a)
	a.init(self)
	a.open = true
	return a


func go(_w = null) -> void:
	pass


func refresh_profile() -> void:
	pass


func share_card(_d = null) -> void:
	pass


func close_panel() -> void:
	pass


func toast(t: String, _c = null) -> void:
	toasts.append(t)
	print("TOAST ", t)


func error_toast(r: Dictionary) -> void:
	toast("ERROR " + str(r.get("message", r.get("error", ""))))


func play(_a = null, _b = null) -> void:
	pass


func vibrate(_ms = 0) -> void:
	pass


func apply(r: Dictionary) -> void:
	if r.has("profile"):
		profile = r["profile"]
	if r.has("balance"):
		profile["balance"] = r["balance"]
