extends Control
# 1.8 phase 4 (A48 A49 A50): sheets that open over any screen from the loop bar.
#   DIARY   optional private writing after a session, with your own timeline. Only you can read it.
#           SHARE SELECTED shows the exact copy first; only a confirmed copy leaves the diary.
#   GUIDES  (D06) NPCs recommend players who really helped newcomers; newcomers thank the guide
#           standing next to them, and only the server-checked deeds count.
#   WATCH   live duels you can watch from town. Watching never joins the stake pool: you see the
#           replay the moment the duel settles.

const UI = preload("res://scripts/ui.gd")
const MOODS := ["great", "good", "meh", "rough"]

var M
var panel: PanelContainer
var body: VBoxContainer
var picked := {}
var mood := ""
var watching := ""
var watch_t := 0.0


func setup(m) -> void:
	M = m
	set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	panel = PanelContainer.new()
	panel.add_theme_stylebox_override("panel", UI.box(Color(0.10, 0.09, 0.08, 0.98), UI.AMBER, 4, 4))
	panel.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	panel.offset_left = 14
	panel.offset_right = -14
	panel.offset_top = 90 + M.safe_top
	panel.offset_bottom = -150
	panel.visible = false
	add_child(panel)
	var v := VBoxContainer.new()
	panel.add_child(v)
	body = UI.add_scroll(v)


func close() -> void:
	panel.visible = false


func _open() -> void:
	UI.clear(body)
	panel.visible = true
	move_to_front()


func tick(delta: float) -> void:
	if watching == "":
		return
	watch_t -= delta
	if watch_t > 0.0:
		return
	watch_t = 5.0
	var r: Dictionary = await M.api.get_json("/duels/replay?id=" + watching)
	if r.get("ok", false) and str(r.get("state", "")) != "active":
		var mid := watching
		watching = ""
		M.toast("The duel you were watching is over: here is the replay.", UI.GOLD)
		close()
		M.go("arena")
		await get_tree().create_timer(1.5).timeout
		if M.screens.has("arena"):
			M.screens["arena"]._show_replay(mid)


# ------------------------------------------------------------------ diary
func open_diary(prompt: String = "") -> void:
	_open()
	picked = {}
	var r: Dictionary = await M.api.get_json("/diary")
	UI.add_label(body, "YOUR DIARY", 24, UI.AMBER)
	UI.add_label(body, "Private: nobody else can read it. Write as much or as little as you like.", 15, UI.MUTED, true)
	var c := UI.add_card(body, "dark")
	if prompt != "":
		UI.add_label(c, prompt, 15, UI.TEAL_L, true)
	var inp := UI.add_input(c, "How did that session go?")
	inp.max_length = 600
	var mr := UI.add_row(c, 4)
	for md in MOODS:
		var mm: String = md
		var mb := UI.add_button(mr, md.to_upper(), "amber" if mood == md else "stone", 40, 14)
		mb.pressed.connect(func():
			mood = "" if mood == mm else mm
			for b in mr.get_children():
				UI.style_button(b, "amber" if (b as Button).text == mood.to_upper() else "stone"))
	var save := UI.add_button(c, "SAVE ENTRY", "green", 46, 17)
	save.pressed.connect(func():
		var w: Dictionary = await M.api.post("/diary", {"text": inp.text, "mood": mood})
		if w.get("ok", false):
			M.toast("Saved in your diary.", UI.TEAL_L)
			mood = ""
			open_diary()
		else:
			M.error_toast(w))
	var entries: Array = r.get("entries", [])
	if not entries.is_empty():
		UI.add_label(body, "ENTRIES  (tap to pick for feedback)", 18, UI.AMBER)
	for e in entries:
		var id := str(e["id"])
		var tt := Time.get_datetime_dict_from_unix_time(int(e["t"]) + int(Time.get_time_zone_from_system().get("bias", 0)) * 60)
		var eb := UI.add_button(body, "%02d/%02d %02d:%02d  %s%s" % [tt["month"], tt["day"], tt["hour"], tt["minute"],
			("[%s] " % str(e["mood"]).to_upper()) if str(e.get("mood", "")) != "" else "", str(e["text"]).left(70)], "stone", 44, 14)
		eb.alignment = HORIZONTAL_ALIGNMENT_LEFT
		eb.pressed.connect(func():
			if picked.has(id):
				picked.erase(id)
			else:
				picked[id] = true
			UI.style_button(eb, "teal" if picked.has(id) else "stone"))
	if not entries.is_empty():
		var sh := UI.add_button(body, "SHARE SELECTED AS FEEDBACK", "amber", 46, 16)
		sh.pressed.connect(_preview)
	var tl: Array = r.get("timeline", [])
	if not tl.is_empty():
		UI.add_label(body, "YOUR TIMELINE", 18, UI.AMBER)
		for x in tl:
			UI.add_label(body, str(x["text"]), 15, UI.MUTED, true)
	var cl := UI.add_button(body, "CLOSE", "stone", 46, 16)
	cl.pressed.connect(close)


func _preview() -> void:
	if picked.is_empty():
		M.toast("Pick the entries to share first (tap them).", UI.AMBER)
		return
	var ids := picked.keys()
	var r: Dictionary = await M.api.post("/diary/feedback/preview", {"ids": ids})
	if not r.get("ok", false):
		M.error_toast(r)
		return
	_open()
	UI.add_label(body, "THIS EXACT COPY WILL BE SHARED", 20, UI.GOLD)
	UI.add_label(body, "Only these entries. Everything else in your diary stays private.", 15, UI.MUTED, true)
	for c in r["copy"]:
		var cc := UI.add_card(body, "parch")
		UI.add_label(cc, str(c["text"]), 17, Color("#2b2724"), true)
	var h := str(r["copy_hash"])
	var ok := UI.add_button(body, "CONFIRM AND SHARE (%d)" % ids.size(), "green", 50, 17)
	ok.pressed.connect(func():
		var s: Dictionary = await M.api.post("/diary/feedback", {"ids": ids, "copy_hash": h})
		if s.get("ok", false):
			M.toast("Thanks! Shared %d entr%s." % [ids.size(), "y" if ids.size() == 1 else "ies"], UI.GOLD)
			open_diary()
		else:
			M.error_toast(s))
	var no := UI.add_button(body, "CANCEL", "stone", 46, 16)
	no.pressed.connect(func(): open_diary())


# ------------------------------------------------------------------ watch
func open_watch() -> void:
	_open()
	var r: Dictionary = await M.api.get_json("/arena/watch")
	UI.add_label(body, "WATCH LIVE DUELS", 24, UI.AMBER)
	UI.add_label(body, "Watching never puts you in the duel or the pot. You see the replay as soon as it ends.", 15, UI.MUTED, true)
	var live: Array = r.get("live", [])
	if live.is_empty():
		UI.add_label(body, "No duels running right now.", 17, UI.MUTED)
	for d in live:
		if d.get("playing", false):
			continue
		var row := UI.add_row(body, 6)
		var l := UI.add_label(row, "%s vs %s  -  %s, %d  (%d watching)" % [d["a"], d["b"], UI.game_name(str(d["game"])), int(d["stake"]), int(d["viewers"])], 16)
		l.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		var mid := str(d["id"])
		var wb := UI.add_button(row, "WATCH", "teal", 44, 15)
		wb.pressed.connect(func():
			var j: Dictionary = await M.api.post("/arena/watch/join", {"id": mid})
			if j.get("ok", false):
				watching = mid
				watch_t = 0.5
				M.toast("Watching. The replay opens when the duel ends.", UI.TEAL_L)
				close()
			else:
				M.error_toast(j))
	var cl := UI.add_button(body, "CLOSE", "stone", 46, 16)
	cl.pressed.connect(close)


# ------------------------------------------------------------------ guides (D06)
func open_guides() -> void:
	_open()
	var me: Dictionary = await M.api.get_json("/deeds")
	UI.add_label(body, "GUIDES AND HELPERS", 24, UI.AMBER)
	for need in ["guide", "helper"]:
		var r: Dictionary = await M.api.get_json("/npc/recommend?need=" + need)
		var c := UI.add_card(body, "dark")
		UI.add_label(c, str(r.get("line", "")), 16, UI.TEAL_L, true)
		for x in r.get("top", []):
			UI.add_label(c, "%s  -  guided %d, taught %d%s" % [str(x["username"]), int(x.get("escort", 0)), int(x.get("teach", 0)),
				"  (around now)" if x.get("online", false) else ""], 15, UI.CREAM)
	var rep: Dictionary = me.get("reputation", {})
	UI.add_label(body, "Your good name: guided %d newcomers, taught %d in free duels (last 30 days, each person counts once)." % [
		int(rep.get("escort", 0)), int(rep.get("teach", 0))], 15, UI.MUTED, true)
	if me.get("newcomer", false):
		var c2 := UI.add_card(body, "parch")
		UI.add_label(c2, "Did someone show you around? Thank them while you are both in the same place.", 16, Color("#2b2724"), true)
		var inp := UI.add_input(c2, "Their username")
		var tb := UI.add_button(c2, "THANK MY GUIDE", "green", 46, 16)
		tb.pressed.connect(func():
			var w: Dictionary = await M.api.post("/deeds/escort", {"name": inp.text.strip_edges()})
			if w.get("ok", false):
				M.toast("Thanks sent to %s." % str(w["thanked"]), UI.GOLD)
				open_guides()
			else:
				M.error_toast(w))
	else:
		UI.add_label(body, "Help a newcomer: walk them somewhere, or play them a free duel. It counts when they thank you or the duel ends.", 15, UI.MUTED, true)
	var cl := UI.add_button(body, "CLOSE", "stone", 46, 16)
	cl.pressed.connect(close)


# ------------------------------------------------------------------ notices (A47)
func open_notice(n: Dictionary) -> void:
	_open()
	var Arena = load("res://scripts/screens/arena.gd")
	UI.add_label(body, ("RIVALRY: " if str(n.get("kind", "")) == "rivalry" else "MEETUP: ") + str(n.get("title", "")).to_upper(), 22, UI.GOLD, true)
	UI.add_label(body, "%s  -  %s" % [UI.game_name(str(n.get("game", ""))), Arena.local_when(int(n["t"]))], 20)
	if n.has("record"):
		UI.add_label(body, "Their record: " + str(n["record"]), 17, UI.TEAL_L, true)
	if n.has("by"):
		UI.add_label(body, "Planned by %s, %d going" % [str(n["by"]), int(n.get("going", 1))], 16, UI.MUTED)
	UI.add_label(body, "Times are shown in your phone's own time zone.", 14, UI.MUTED)
	var go := UI.add_button(body, "GO TO THE ARENA", "amber", 46, 16)
	go.pressed.connect(func():
		close()
		M.go("arena"))
	var cl := UI.add_button(body, "CLOSE", "stone", 46, 16)
	cl.pressed.connect(close)
