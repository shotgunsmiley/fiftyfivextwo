extends Control
# 1.8 phase 4 (A31 A32 A37 A38 A39): the session loop, under the top bar in town and in the mine.
#   5-MIN RUN   a timed mining run with a definite finish (5:00 or 3 veins), then CLAIM
#   RESUME      the last place you were (the server checks it is still valid)
#   GOAL        one pinned goal with its progress; finishing it offers a new choice
#   TRY ...     after 3 visits in a row to one activity, one alternative (NO THANKS hides it today)
# Every length shown is the server's hint: the median of recent runs, or a flagged estimate.

const UI = preload("res://scripts/ui.gd")
const POLL := 12.0

var M
var box: VBoxContainer
var t := 0.5
var busy := false
var run := {}
var run_at := 0.0           # ticks (s) when `run` arrived; the countdown runs locally from there
var goal := {}
var notices := []          # A47 rivalry matches and meetups, published to town
var resume := {}
var hints := {}
var picking := false
var run_btn: Button
var run_label := ""


func setup(m) -> void:
	M = m
	set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	box = VBoxContainer.new()
	box.add_theme_constant_override("separation", 4)
	box.position = Vector2(12, 132 + M.safe_top)
	box.custom_minimum_size = Vector2(330, 0)
	add_child(box)
	visible = false


func _notification(what: int) -> void:
	if what == NOTIFICATION_APPLICATION_RESUMED:
		t = 0.0


func shown() -> bool:
	if M.hud_held or M.simple_mine:
		return false
	return M.current in ["", "mine"]


func tick(delta: float) -> void:
	visible = shown() or picking
	if run_btn != null and is_instance_valid(run_btn) and not run.is_empty():
		run_btn.text = _run_text()
	t -= delta
	if t > 0.0 or busy or not shown():
		return
	t = POLL
	await refresh()


func refresh() -> void:
	busy = true
	var r: Dictionary = await M.api.get_json("/loop/run")
	var g: Dictionary = await M.api.get_json("/goal")
	var rs: Dictionary = await M.api.get_json("/loop/resume")
	var h: Dictionary = await M.api.get_json("/loop/hints")
	var nt: Dictionary = await M.api.get_json("/town/notices")
	busy = false
	if nt.get("ok", false):
		notices = nt.get("notices", [])
	if r.get("ok", false):
		run = r["run"] if typeof(r.get("run")) == TYPE_DICTIONARY else {}
		run_at = Time.get_ticks_msec() / 1000.0
	if g.get("ok", false):
		goal = g
	if rs.get("ok", false):
		resume = rs
	if h.get("ok", false):
		hints = h.get("hints", {})
	if not picking:
		render()


# A strike answer carries the run, so the bar moves the moment a vein falls.
func on_strike(r: Dictionary) -> void:
	if r.get("cleared", false):
		t = minf(t, 1.0)                 # a vein fell: the pinned goal may have moved
	if typeof(r.get("run")) == TYPE_DICTIONARY:
		var was := bool(run.get("finished", false))
		run = r["run"]
		run_at = Time.get_ticks_msec() / 1000.0
		if not picking:
			render()
		if bool(run.get("finished", false)) and not was:
			M.toast("5-minute run done! Claim it from the bar.", UI.GOLD)


func _left() -> int:
	return maxi(0, int(run.get("left", 0)) - int(Time.get_ticks_msec() / 1000.0 - run_at))


func _run_text() -> String:
	if run.is_empty():
		return "5-MIN RUN  (%s)" % str(hints.get("run", {}).get("text", "about 5 minutes (estimate)")).to_lower()
	if bool(run.get("finished", false)) or _left() <= 0:
		return "CLAIM 5-MIN RUN  (+%d xp)" % int(run.get("reward", {}).get("xp", 0))
	return "RUN  %d:%02d  -  %d/%d veins" % [_left() / 60, _left() % 60, int(run.get("veins", 0)), int(run.get("target", 3))]


func render() -> void:
	UI.clear(box)
	run_btn = UI.add_button(box, _run_text(), "amber" if not run.is_empty() else "dark", 40, 15)
	run_btn.pressed.connect(_on_run)
	var rp := str(resume.get("place", "town"))
	if rp != "town" and M.current == "" and not (rp in ["mine", "fault"] and not run.is_empty()):
		var rb := UI.add_button(box, "RESUME: %s" % str(resume.get("label", rp)), "teal", 40, 15)
		rb.pressed.connect(func(): M.go(rp if rp != "fault" else "mine"))
	var p = goal.get("pinned")
	if typeof(p) == TYPE_DICTIONARY:
		var txt := "GOAL: %s  %d/%d" % [str(p["title"]), int(p["progress"]), int(p["target"])]
		if bool(p.get("done", false)):
			txt = "GOAL DONE: %s - PICK NEXT" % str(p["title"])
		var gb := UI.add_button(box, txt, "green" if bool(p.get("done", false)) else "stone", 40, 15)
		gb.pressed.connect(_pick)
	elif not goal.get("choices", []).is_empty():
		var pb := UI.add_button(box, "PIN A GOAL", "stone", 40, 15)
		pb.pressed.connect(_pick)
	if M.current == "":
		var ob := UI.add_button(box, "ORDERS", "amber", 40, 15)
		ob.pressed.connect(func(): M.open_panel("orders"))
		if not notices.is_empty():
			var n: Dictionary = notices[0]
			var Arena = load("res://scripts/screens/arena.gd")
			var nb2 := UI.add_button(box, "%s: %s  %s" % ["RIVALRY" if str(n.get("kind", "")) == "rivalry" else "MEETUP", str(n.get("title", "")), Arena.local_when(int(n["t"]))], "dark", 40, 14)
			nb2.pressed.connect(func(): M.sheets.open_notice(n))
		var sr := UI.add_row(box, 4)
		var wb := UI.add_button(sr, "WATCH DUELS", "stone", 40, 14)
		wb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		wb.pressed.connect(func(): M.sheets.open_watch())
		var db := UI.add_button(sr, "DIARY", "stone", 40, 14)
		db.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		db.pressed.connect(func(): M.sheets.open_diary())
		var gb2 := UI.add_button(sr, "GUIDES", "stone", 40, 14)
		gb2.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		gb2.pressed.connect(func(): M.sheets.open_guides())
	var sg = goal.get("suggest")
	if typeof(sg) == TYPE_DICTIONARY and M.current == "":
		var row := UI.add_row(box, 4)
		var place := str(sg["place"])
		var tb := UI.add_button(row, "TRY %s?" % str(sg["label"]), "teal", 40, 14)
		tb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		tb.pressed.connect(func(): M.go(place if place != "fault" else "mine"))
		var nb := UI.add_button(row, "NO THANKS", "stone", 40, 14)
		nb.pressed.connect(func():
			await M.api.post("/goal/suggest/dismiss", {})
			await refresh())


func _on_run() -> void:
	if run.is_empty():
		var r: Dictionary = await M.api.post("/loop/run/start", {})
		if not r.get("ok", false):
			M.error_toast(r)
			return
		run = r["run"]
		run_at = Time.get_ticks_msec() / 1000.0
		M.toast("5-minute run started: clear 3 veins or mine until the clock stops.", UI.TEAL_L)
		render()
		if M.current != "mine":
			M.go("mine")
		return
	if bool(run.get("finished", false)) or _left() <= 0:
		var c: Dictionary = await M.api.post("/loop/run/claim", {"run_id": run.get("id", "")})
		if c.get("ok", false):
			M.toast("Run claimed: +%d xp (%d veins, took %s)." % [int(c["got"]["xp"]), int(c["run"]["veins"]), str(c.get("took", ""))], UI.GOLD)
			M.log_msg("5-minute run: +%d xp." % int(c["got"]["xp"]), UI.GOLD)
			M.play("win")
			M.refresh_profile()
		else:
			M.error_toast(c)
		await refresh()
		return
	if M.current != "mine":
		M.go("mine")


func _pick() -> void:
	picking = true
	UI.clear(box)
	var c := UI.add_card(box, "dark")
	UI.add_label(c, "PIN ONE GOAL", 18, UI.AMBER)
	var list: Array = goal.get("choices", [])
	if list.is_empty() and typeof(goal.get("pinned")) != TYPE_DICTIONARY:
		UI.add_label(c, "Every goal today is done. New ones come at midnight UTC.", 15, UI.MUTED, true)
	for ch in list:
		var id := str(ch["id"])
		var b := UI.add_button(c, "%s  (%d/%d)" % [str(ch["title"]), int(ch["progress"]), int(ch["target"])], "stone", 40, 15)
		b.pressed.connect(func():
			var r: Dictionary = await M.api.post("/goal/pin", {"id": id})
			picking = false
			if r.get("ok", false):
				goal = r
				M.toast("Goal pinned. Its progress shows here.", UI.TEAL_L)
			render())
	var x := UI.add_button(c, "CLOSE", "stone", 40, 15)
	x.pressed.connect(func():
		picking = false
		render())
