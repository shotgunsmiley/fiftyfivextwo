extends Control
# 1.8 phase 4, A22/A23: arena alerts from any screen.
# A banner drops in when someone challenges you or your queued duel is ready, wherever you are
# (mine, lake, town). A small chip shows your queue ticket so you can keep mining while you wait.
# It polls /arena/alerts; on resume it polls at once, and an invitation that expired while the
# phone slept is simply gone (the server refunds it).

const UI = preload("res://scripts/ui.gd")
const POLL := 6.0

var M
var t := 1.0
var banner: PanelContainer
var banner_text: Label
var banner_row: HBoxContainer
var chip: Button
var seen := {}
var shown_id := ""
var busy := false
var last := {}


func setup(m) -> void:
	M = m
	set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	banner = PanelContainer.new()
	banner.add_theme_stylebox_override("panel", UI.box(Color(0.12, 0.10, 0.06, 0.97), UI.GOLD, 4, 4))
	banner.set_anchors_and_offsets_preset(Control.PRESET_TOP_WIDE)
	banner.offset_left = 16
	banner.offset_right = -16
	banner.offset_top = 96 + M.safe_top
	banner.visible = false
	add_child(banner)
	var v := VBoxContainer.new()
	banner.add_child(v)
	banner_text = UI.add_label(v, "", 19, UI.GOLD, true)
	banner_row = UI.add_row(v, 8)
	chip = Button.new()
	chip.add_theme_font_size_override("font_size", 15)
	UI.style_button(chip, "dark")
	chip.set_anchors_and_offsets_preset(Control.PRESET_TOP_LEFT)
	chip.offset_left = 12                # just under the top bar, clear of every panel's buttons
	chip.offset_top = 88 + M.safe_top
	chip.offset_bottom = 124 + M.safe_top
	chip.offset_right = 300
	chip.visible = false
	chip.pressed.connect(func(): M.go("arena"))
	add_child(chip)


func _notification(what: int) -> void:
	if what == NOTIFICATION_APPLICATION_RESUMED:
		t = 0.0                     # resync at once after the phone wakes


func tick(delta: float) -> void:
	t -= delta
	if t > 0.0 or busy:
		return
	t = POLL
	busy = true
	var r: Dictionary = await M.api.get_json("/arena/alerts")
	busy = false
	if r.get("ok", false):
		apply(r)


func apply(r: Dictionary) -> void:
	last = r
	var tk = r.get("ticket")
	if typeof(tk) == TYPE_DICTIONARY:
		chip.text = "IN QUEUE: %s %d  -  %d:%02d" % [UI.game_name(str(tk["game"])).to_upper(), int(tk["stake"]), int(tk["waiting"]) / 60, int(tk["waiting"]) % 60]
		chip.visible = M.current != "arena"
		if chip.visible:
			move_to_front()
	else:
		chip.visible = false
	var inv: Array = r.get("invites", [])
	var ready = r.get("match_ready")
	var live_ids := {}
	for i in inv:
		live_ids["i" + str(i["id"])] = true
	if typeof(ready) == TYPE_DICTIONARY:
		live_ids["m" + str(ready["id"])] = true
	if shown_id != "" and not live_ids.has(shown_id):
		hide_banner()                # it expired or was answered elsewhere
	if banner.visible:
		return
	if typeof(ready) == TYPE_DICTIONARY and not seen.has("m" + str(ready["id"])) and M.current != "arena":
		_show_match(ready)
		return
	for i in inv:
		if not seen.has("i" + str(i["id"])):
			_show_invite(i)
			return


func _show_invite(i: Dictionary) -> void:
	shown_id = "i" + str(i["id"])
	seen[shown_id] = true
	var what := "challenges you"
	match str(i.get("kind", "")):
		"rematch":
			what = "wants a rematch"
		"raised":
			what = "wants a RAISED rematch (was %d)" % int(i.get("previous", 0))
	banner_text.text = "%s %s: %s for %d Emblems (%d:%02d left)" % [str(i["from"]), what, UI.game_name(str(i["game"])), int(i["stake"]), int(i["expires_in"]) / 60, int(i["expires_in"]) % 60]
	UI.clear(banner_row)
	var see := UI.add_button(banner_row, "SEE IT", "green", 50, 18)
	see.pressed.connect(func():
		hide_banner()
		M.go("arena"))
	var later := UI.add_button(banner_row, "LATER", "stone", 50, 18)
	later.pressed.connect(hide_banner)
	banner.visible = true
	move_to_front()
	M.play("coin")
	M.vibrate(120)


func _show_match(m: Dictionary) -> void:
	shown_id = "m" + str(m["id"])
	seen[shown_id] = true
	banner_text.text = "Your duel is ready: %s vs %s for %d Emblems. %d min to play." % [UI.game_name(str(m["game"])), str(m["vs"]), int(m["stake"]), int(m["left"]) / 60]
	UI.clear(banner_row)
	var go := UI.add_button(banner_row, "PLAY", "amber", 50, 18)
	go.pressed.connect(func():
		hide_banner()
		M.go("arena"))
	var later := UI.add_button(banner_row, "LATER", "stone", 50, 18)
	later.pressed.connect(hide_banner)
	banner.visible = true
	move_to_front()
	M.play("coin")
	M.vibrate(200)


# A33 and other one-off notes: the same banner with a single OK.
func note(title: String, text: String, action: String = "", on_action: Callable = Callable()) -> void:
	shown_id = ""
	banner_text.text = title + "\n" + text
	UI.clear(banner_row)
	if action != "":
		var ab := UI.add_button(banner_row, action, "teal", 46, 18)
		ab.pressed.connect(func():
			hide_banner()
			on_action.call())
	var ok := UI.add_button(banner_row, "OK", "stone", 46, 18)
	ok.pressed.connect(hide_banner)
	banner.visible = true
	move_to_front()


func hide_banner() -> void:
	banner.visible = false
	shown_id = ""
