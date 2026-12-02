extends RefCounted
# 1.7 phase 3, D03 PROVE IT: at levels 10, 20 ... 90 you prove your swing before going higher.
# Five strikes on a tighter bar; three GREAT or better pass. XP earned meanwhile waits in a bank
# and lands when you pass. Failing costs nothing (try again in a minute). Opens as a pop-up.

const UI = preload("res://scripts/ui.gd")
const MinePanel = preload("res://scripts/screens/mine_panel.gd")

var M
var bar
var btn: Button
var head: Label
var info: Label
var pips: Label
var cid := ""
var busy := false
var marks := []


static func button_text(t: Dictionary) -> String:
	return "PROVE IT: LEVEL %d TRIAL" % int(t.get("gate", 10))


func open(m) -> void:
	M = m
	var v: Control = M._show_overlay()
	var card := UI.add_card(v, "deep")
	var t: Dictionary = M.profile.get("trial", {})
	head = UI.add_label(card, "PROVE IT - LEVEL %d" % int(t.get("gate", 10)), 28, UI.GOLD, true)
	info = UI.add_label(card, "Five strikes on a tight bar. Land three GREAT or better to go past level %d. Your %s banked XP lands the moment you pass. Failing costs nothing." % [int(t.get("gate", 10)), UI.n(t.get("bank", 0))], 17, UI.CREAM, true)
	info.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	pips = UI.add_label(card, "", 30, UI.WHITE, true)
	bar = MinePanel.StrikeBar.new()
	bar.custom_minimum_size = Vector2(0, 76)
	bar.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	bar.mouse_filter = Control.MOUSE_FILTER_IGNORE
	card.add_child(bar)
	btn = UI.add_button(card, "BEGIN", "amber", 92, 34)
	btn.button_down.connect(_press)
	var close := UI.add_button(card, "NOT NOW", "stone", 52, 18)
	close.pressed.connect(func(): M._close_overlay())


func _press() -> void:
	if busy:
		return
	if cid == "":
		busy = true
		var r: Dictionary = await M.api.post("/trial/start", {})
		busy = false
		if not r.get("ok", false):
			info.text = str(r.get("message", "Not now."))
			return
		marks = []
		_next(r)
		return
	var tap: int = bar.elapsed()
	if tap < 160:
		return
	busy = true
	bar.frozen = bar.pos_at(float(tap))
	var id := cid
	cid = ""
	M.world.hero.swing()
	var r2: Dictionary = await M.api.post("/trial/strike", {"id": id, "tap_ms": tap})
	busy = false
	if not r2.get("ok", false):
		info.text = str(r2.get("message", ""))
		btn.text = "TRY AGAIN"
		return
	var q := str(r2.get("quality", "miss"))
	marks.append(q)
	bar.result_q = q
	M.play("clink" if q in ["perfect", "great"] else "thud")
	_pips()
	if r2.get("passed", false):
		head.text = "PROVEN!"
		info.text = "You're through. Level %d now, and your banked XP has landed." % int(r2.get("level", 0))
		M.play("levelup")
		M.apply(r2)
		if r2.has("trial"):
			M.profile["trial"] = r2["trial"]
		btn.text = "DONE"
		btn.button_down.disconnect(_press)
		btn.pressed.connect(func(): M._close_overlay())
		return
	if r2.get("failed", false):
		head.text = "NOT THIS TIME"
		info.text = "%d of %d great strikes. Nothing is lost; your XP stays banked. Try again in a minute." % [int(r2.get("good", 0)), int(r2.get("need", 3))]
		if r2.has("trial"):
			M.profile["trial"] = r2["trial"]
		btn.text = "TRY AGAIN"
		return
	await M.get_tree().create_timer(0.5).timeout
	_next(r2)


func _next(r: Dictionary) -> void:
	cid = str(r.get("id", ""))
	bar.frozen = -1.0
	bar.result_q = ""
	bar.setup(r.get("challenge", {}))
	btn.text = "STRIKE  %d / %d" % [int(r.get("round", 1)), int(r.get("of", 5))]
	_pips()


func _pips() -> void:
	var s := ""
	for q in marks:
		s += "★ " if q in ["perfect", "great"] else "· "
	pips.text = s
