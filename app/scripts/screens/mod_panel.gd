extends VBoxContainer
# MOD: moderator tools. Only shows for accounts the server lists as moderators.
# Reports from players, look a player up (mute / kick / ban), announcements, and the mod log.
# Nothing here can create or move Emblems; the server refuses anyone who is not a moderator.

const UI = preload("res://scripts/ui.gd")

var M
var body: VBoxContainer
var tabs: Dictionary
var tab := "reports"
var target := ""          # the player being looked up


func init(m) -> void:
	M = m
	size_flags_vertical = Control.SIZE_EXPAND_FILL
	UI.add_label(UI.add_row(self, 8), "MODERATOR", 28, UI.GOLD)
	tabs = UI.add_tabs(self, ["reports", "player", "announce", "log"], ["REPORTS", "PLAYER", "ANNOUNCE", "LOG"], _set_tab)
	body = UI.add_scroll(self)


func on_open() -> void:
	if M.mod_target != "":
		target = M.mod_target
		M.mod_target = ""
		tab = "player"
	_set_tab(tab)


func on_close() -> void:
	pass


func _set_tab(t: String) -> void:
	tab = t
	UI.set_tab(tabs, t)
	UI.clear(body)
	match t:
		"reports":
			_reports()
		"player":
			_player()
		"announce":
			_announce()
		"log":
			_log()


func _ago(t: float) -> String:
	var s := int(Time.get_unix_time_from_system() - t)
	if s < 90:
		return "just now"
	if s < 5400:
		return "%d min ago" % int(s / 60)
	if s < 129600:
		return "%d h ago" % int(s / 3600)
	return "%d days ago" % int(s / 86400)


# ---------------------------------------------------------------- reports
func _reports() -> void:
	var st := UI.add_label(body, "Loading reports...", 18, UI.MUTED)
	var r: Dictionary = await M.api.get_json("/mod/reports")
	if tab != "reports" or not is_instance_valid(st):
		return
	st.queue_free()
	if not r.get("ok", false):
		UI.add_label(body, str(r.get("message", "Could not load reports.")), 18, UI.RED)
		return
	var list: Array = r.get("reports", [])
	if list.is_empty():
		UI.add_label(body, "No open reports. Nice and quiet.", 20, UI.TEAL_L)
		return
	for rep in list:
		var c := UI.add_card(body, "dark")
		UI.add_label(c, "%s reported %s" % [str(rep.get("from", "")), str(rep.get("who", ""))], 20, UI.GOLD)
		UI.add_label(c, "%s  -  %s" % [str(rep.get("reason", "")).to_upper(), _ago(float(rep.get("t", 0)))], 16, UI.MUTED)
		if str(rep.get("note", "")) != "":
			var n := UI.add_label(c, "\"%s\"" % str(rep["note"]), 17, UI.CREAM)
			n.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		var row := UI.add_row(c, 8)
		var look := UI.add_button(row, "LOOK UP", "teal", 50, 18)
		var done := UI.add_button(row, "CLOSE REPORT", "stone", 50, 18)
		look.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		done.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		var who := str(rep.get("who", ""))
		var rid := str(rep.get("id", ""))
		look.pressed.connect(func(): target = who; _set_tab("player"))
		done.pressed.connect(func():
			var rr: Dictionary = await M.api.post("/mod/report/close", {"id": rid, "note": "checked"})
			if rr.get("ok", false):
				M.toast("Report closed.", UI.TEAL_L)
				_set_tab("reports")
			else:
				M.error_toast(rr))


# ---------------------------------------------------------------- one player
func _player() -> void:
	var row := UI.add_row(body, 8)
	var inp := UI.add_input(row, "Username")
	inp.text = target
	inp.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	var go := UI.add_button(row, "FIND", "teal", 54, 20)
	go.pressed.connect(func():
		target = inp.text.strip_edges()
		_set_tab("player"))
	if target == "":
		UI.add_label(body, "Type a name, or tap a player in town and press MOD.", 17, UI.MUTED)
		return
	var st := UI.add_label(body, "Looking up %s..." % target, 18, UI.MUTED)
	var r: Dictionary = await M.api.get_json("/mod/lookup?name=%s" % target.uri_encode())
	if tab != "player" or not is_instance_valid(st):
		return
	st.queue_free()
	if not r.get("ok", false):
		UI.add_label(body, str(r.get("message", "No player by that name.")), 18, UI.RED)
		return
	var p: Dictionary = r["player"]
	var c := UI.add_card(body, "teal")
	UI.add_label(c, "%s  -  level %s%s" % [str(p["username"]), UI.n(p.get("level", 1)), "  -  MOD" if p.get("is_mod", false) else ""], 22, UI.GOLD)
	UI.add_label(c, "%s Emblems  -  joined %s  -  %s" % [UI.n(p.get("emblems", 0)), _ago(float(p.get("created", 0))),
		"ONLINE now" if p.get("online", false) else "seen " + _ago(float(p.get("last_seen", 0)))], 16, UI.CREAM)
	var flags := PackedStringArray()
	if p.get("muted", false):
		flags.append("MUTED")
	if p.get("banned", false):
		var ban = p.get("ban", {})
		flags.append("BANNED (%s)" % (str(ban.get("reason", "")) if ban is Dictionary else ""))
	if p.get("flagged", false):
		flags.append("ANTI-CHEAT FLAG")
	if not flags.is_empty():
		UI.add_label(c, "  -  ".join(flags), 17, UI.RED)
	var nm := str(p["username"])
	if not p.get("is_mod", false):
		_actions(nm, p)
	var chat: Array = p.get("recent_chat", [])
	if not chat.is_empty():
		var cc := UI.add_card(body, "dark")
		UI.add_label(cc, "RECENT CHAT (tap DELETE to remove a line)", 17, UI.MUTED)
		for m in chat:
			var rr := UI.add_row(cc, 6)
			var l := UI.add_label(rr, str(m.get("text", "")), 16, UI.CREAM)
			l.size_flags_horizontal = Control.SIZE_EXPAND_FILL
			l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
			var mid := str(m.get("id", ""))
			var d := UI.add_button(rr, "DELETE", "stone", 40, 14)
			d.pressed.connect(func(): _act("/mod/chat/delete", {"id": mid}, "Message deleted."))
	var reps: Array = p.get("reports", [])
	if not reps.is_empty():
		var rc := UI.add_card(body, "dark")
		UI.add_label(rc, "REPORTS ABOUT THEM: %d" % reps.size(), 17, UI.MUTED)
		for rep in reps:
			UI.add_label(rc, "%s: %s %s" % [str(rep.get("from", "")), str(rep.get("reason", "")), str(rep.get("note", ""))], 15, UI.CREAM).autowrap_mode = TextServer.AUTOWRAP_WORD_SMART


func _actions(nm: String, p: Dictionary) -> void:
	var c := UI.add_card(body, "dark")
	var why := UI.add_input(c, "Reason (shown to them if banned)")
	UI.add_label(c, "MUTE CHAT", 17, UI.MUTED)
	var mr := UI.add_row(c, 6)
	for k in ["10m", "1h", "24h", "7d", "perm"]:
		var len_key: String = k
		var b := UI.add_button(mr, k.to_upper(), "amber", 46, 16)
		b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		b.pressed.connect(func(): _act("/mod/mute", {"name": nm, "length": len_key, "reason": why.text}, "%s is muted." % nm))
	if p.get("muted", false):
		UI.add_button(c, "UNMUTE", "teal", 50, 18).pressed.connect(func(): _act("/mod/unmute", {"name": nm}, "%s can chat again." % nm))
	UI.add_label(c, "BAN", 17, UI.MUTED)
	var br := UI.add_row(c, 6)
	for k in ["1d", "7d", "30d", "perm"]:
		var len_key: String = k
		var b := UI.add_button(br, k.to_upper(), "stone", 46, 16)
		b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		b.pressed.connect(func(): _confirm("Ban %s for %s?" % [nm, len_key], func(): _act("/mod/ban", {"name": nm, "length": len_key, "reason": why.text}, "%s is banned." % nm)))
	if p.get("banned", false):
		UI.add_button(c, "UNBAN", "teal", 50, 18).pressed.connect(func(): _act("/mod/unban", {"name": nm}, "%s is unbanned." % nm))
	UI.add_button(c, "KICK (LOG THEM OUT)", "stone", 50, 18).pressed.connect(func(): _confirm("Kick %s?" % nm, func(): _act("/mod/kick", {"name": nm, "reason": why.text}, "%s was kicked." % nm)))


func _confirm(q: String, yes: Callable) -> void:
	var cover: Control = M._show_overlay()
	var box := UI.add_card(cover, "deep")
	UI.add_label(box, q, 24, UI.GOLD, true)
	var row := UI.add_row(box, 8)
	var y := UI.add_button(row, "YES", "amber", 60, 22)
	var n := UI.add_button(row, "NO", "stone", 60, 22)
	y.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	n.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	y.pressed.connect(func(): M._close_overlay(); yes.call())
	n.pressed.connect(M._close_overlay)


func _act(path: String, b: Dictionary, ok_text: String) -> void:
	M.play("click")
	var r: Dictionary = await M.api.post(path, b)
	if r.get("ok", false):
		M.toast(ok_text, UI.TEAL_L)
		_set_tab(tab)
	else:
		M.error_toast(r)


# ---------------------------------------------------------------- announcements
func _announce() -> void:
	var c := UI.add_card(body, "dark")
	UI.add_label(c, "Everyone sees this as a banner and in town chat.", 17, UI.MUTED)
	var inp := UI.add_input(c, "Announcement (200 letters)")
	var row := UI.add_row(c, 6)
	for mins in [30, 60, 240, 1440]:
		var m: int = mins
		var b := UI.add_button(row, ("%d MIN" % m) if m < 60 else ("%d H" % int(m / 60)), "amber", 50, 16)
		b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		b.pressed.connect(func():
			if inp.text.strip_edges() == "":
				M.toast("Write the announcement first.", UI.RED)
				return
			_act("/mod/announce", {"text": inp.text, "minutes": m}, "Announcement posted."))
	UI.add_button(body, "TAKE DOWN THE CURRENT ANNOUNCEMENT", "stone", 54, 18).pressed.connect(func(): _act("/mod/announce/clear", {}, "Announcement taken down."))


# ---------------------------------------------------------------- mod log
func _log() -> void:
	var st := UI.add_label(body, "Loading the log...", 18, UI.MUTED)
	var r: Dictionary = await M.api.get_json("/mod/log")
	if tab != "log" or not is_instance_valid(st):
		return
	st.queue_free()
	var list: Array = r.get("log", [])
	if list.is_empty():
		UI.add_label(body, "No mod actions yet.", 18, UI.MUTED)
	for e in list:
		var l := UI.add_label(body, "%s  %s %s %s  %s" % [_ago(float(e.get("t", 0))), str(e.get("mod", "")), str(e.get("action", "")).to_upper(),
			str(e.get("who", "")), str(e.get("detail", ""))], 15, UI.CREAM)
		l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
