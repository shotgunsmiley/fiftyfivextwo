extends VBoxContainer
# CITY WAR: your home city, the weekly tunnel race, the Saturday War Call, the treasury, and past wars.

const UI = preload("res://scripts/ui.gd")
const COL := {"ember": Color("#E2603B"), "tide": Color("#3B8FE2")}
const PHASES := {
	"dig": "DIGGING WEEK: mine to push your tunnel toward the enemy.",
	"dig_closed": "SATURDAY: the tunnels are sealed. The War Call opens at 10 AM.",
	"war_call": "WAR CALL IS OPEN until 10 PM. Sign up while you are in town.",
	"spoils": "The War Call is closed. A new dig starts Sunday.",
}

var M
var body: VBoxContainer
var data: Dictionary = {}
var poll_t := 0.0
var open := false


func init(m) -> void:
	M = m
	size_flags_vertical = Control.SIZE_EXPAND_FILL
	UI.add_label(UI.add_row(self, 8), "CITY WAR", 28, UI.GOLD)
	body = UI.add_scroll(self)


func on_open() -> void:
	open = true
	_load()


func on_close() -> void:
	open = false


func _process(dt: float) -> void:
	if not open or data.is_empty():
		return
	poll_t += dt
	var every := 5.0 if str(data.get("phase", "")) == "war_call" else 30.0
	if poll_t >= every:
		poll_t = 0.0
		_load(true)


func _load(quiet := false) -> void:
	var st: Label = null
	if not quiet:
		UI.clear(body)
		st = UI.add_label(body, "Loading your city...", 18, UI.MUTED)
	var r: Dictionary = await M.api.get_json("/city")
	if not open:
		return
	if not r.get("ok", false):
		if st and is_instance_valid(st):
			st.text = str(r.get("message", "Could not reach the city."))
			st.add_theme_color_override("font_color", UI.RED)
		return
	data = r
	M.city = r
	var wv = r.get("war", {})
	M.city_signed = wv is Dictionary and bool(wv.get("i_signed", false))
	_draw()


func _cname(c: String) -> String:
	var cs = data.get("cities", {})
	var one = cs.get(c, {}) if cs is Dictionary else {}
	return str(one.get("name", c.capitalize())) if one is Dictionary else c.capitalize()


func _draw() -> void:
	UI.clear(body)
	var me := str(data.get("city", ""))
	var other := "tide" if me == "ember" else "ember"
	var cities: Dictionary = data.get("cities", {})

	# home
	var c := UI.add_card(body, "teal")
	UI.add_label(c, "CITIZEN OF %s" % _cname(me).to_upper(), 24, COL.get(me, UI.GOLD))
	UI.add_label(c, str(PHASES.get(str(data.get("phase", "")), "")), 17, UI.CREAM).autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	if data.get("shield", false):
		UI.add_label(c, "New-player shield: you keep your full share this week even if your city loses.", 15, UI.TEAL_L).autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	var marks := int(data.get("war_marks", 0))
	var mrow := UI.add_row(c, 8)
	var ml := UI.add_label(mrow, "War Marks: %s" % UI.n(marks), 16, UI.GOLD)
	ml.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	UI.add_button(mrow, "MARKS SHOP", "stone", 44, 15).pressed.connect(_shop)

	# treasuries
	var t := UI.add_card(body, "dark")
	UI.add_label(t, "TREASURIES", 17, UI.MUTED)
	for k in [me, other]:
		var info: Dictionary = cities.get(k, {})
		var row := UI.add_row(t, 8)
		var nl := UI.add_label(row, str(info.get("name", k)), 20, COL.get(k, UI.CREAM))
		nl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		UI.add_label(row, "%s Emblems" % UI.n(info.get("treasury", 0)), 20, UI.GOLD)
		var sub := "%s active this week" % UI.n(info.get("active", 0))
		if int(info.get("streak", 0)) > 1:
			sub += "  -  %d wins in a row" % int(info["streak"])
		UI.add_label(t, sub, 14, UI.MUTED)
	UI.add_label(t, "Every Emblem you mine adds a quarter more to your city's treasury (you keep yours). The war winners take 30% of the loser's treasury, split among the winning fighters.", 14, UI.MUTED).autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	var drow := UI.add_row(t, 6)
	for amt in [100, 500, 2000]:
		var a: int = amt
		var b := UI.add_button(drow, "GIVE %s" % UI.n(a), "stone", 44, 15)
		b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		b.pressed.connect(func(): _donate(a))

	# dig race
	var dig: Dictionary = data.get("dig", {})
	var dm := float(dig.get(me, 0))
	var do_ := float(dig.get(other, 0))
	var d := UI.add_card(body, "dark")
	UI.add_label(d, "TUNNEL RACE", 17, UI.MUTED)
	for k in [me, other]:
		var feet := float(dig.get(k, 0))
		UI.add_label(d, "%s: %s ft" % [_cname(k), UI.n(int(feet))], 17, COL.get(k, UI.CREAM))
		UI.add_bar(d, feet / max(1.0, max(dm, do_)), COL.get(k, UI.TEAL), 14)
	UI.add_label(d, "Your digging this week: %s ft (daily cap %s). Mine in the cave: every timed strike pushes the tunnel." % [UI.n(int(data.get("my_dig", 0))), UI.n(int(data.get("day_cap", 0)))], 15, UI.CREAM).autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	if str(data.get("underdog", "")) == me:
		UI.add_label(d, "Underdog boost: your city lost last week, so your digging counts 15% more.", 14, UI.TEAL_L).autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	var top: Array = data.get("top_diggers", [])
	if not top.is_empty():
		var names := PackedStringArray()
		for e in top:
			names.append("%s %s" % [str(e.get("name", "")), UI.n(int(e.get("feet", 0)))])
		UI.add_label(d, "Top diggers: " + ",  ".join(names), 14, UI.MUTED).autowrap_mode = TextServer.AUTOWRAP_WORD_SMART

	_war_card(me, other)
	_friend_card()
	_crew_move_card(me, other)
	_history()


func _war_card(me: String, other: String) -> void:
	var wv: Dictionary = data.get("war", {})
	var c := UI.add_card(body, "deep")
	UI.add_label(c, "SATURDAY WAR CALL", 20, UI.GOLD)
	var signed: Dictionary = wv.get("signed", {})
	var need := int(wv.get("min", 2))
	UI.add_label(c, "Signed up: %s %d   -   %s %d   (needs %d each)" % [_cname(me), int(signed.get(me, 0)), _cname(other), int(signed.get(other, 0)), need], 16, UI.CREAM).autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	var war: Dictionary = wv.get("war", {})
	var state := str(war.get("state", ""))
	if state == "countdown":
		UI.add_label(c, "Battle starts in %d s. Stay in town!" % int(war.get("go_in", 0)), 18, UI.TEAL_L)
	elif state == "battle":
		var sc: Dictionary = war.get("score", {})
		UI.add_label(c, "BATTLE ON: %s %s  -  %s %s  (%d min left)" % [_cname(me), UI.n(sc.get(me, 0)), _cname(other), UI.n(sc.get(other, 0)), int(war.get("left", 0)) / 60], 18, UI.GOLD).autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	elif state == "done":
		var win := str(war.get("winner", ""))
		UI.add_label(c, "This week's war is over. " + ("%s won." % _cname(win) if win != "" and win != "<null>" else "It was a draw."), 18, UI.CREAM)
	if str(data.get("phase", "")) == "war_call" and state != "done":
		if wv.get("i_signed", false):
			UI.add_label(c, "You are signed up. Stay in town and the war will pull you in.", 16, UI.TEAL_L).autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
			UI.add_button(c, "UNSIGN", "stone", 50, 18).pressed.connect(_unsign)
		else:
			UI.add_button(c, "SIGN UP TO FIGHT", "amber", 58, 22).pressed.connect(_signup)
	else:
		UI.add_label(c, "Everyone gets the same sword. Tap a foe to swing, then tap again as the ring hits the gold band for a critical hit.", 14, UI.MUTED).autowrap_mode = TextServer.AUTOWRAP_WORD_SMART


func _friend_card() -> void:
	if not data.get("friend_code_ok", false):
		return
	var c := UI.add_card(body, "dark")
	UI.add_label(c, "JOIN A FRIEND (one time, first 24 hours)", 17, UI.MUTED)
	var row := UI.add_row(c, 8)
	var inp := UI.add_input(row, "Friend's username")
	inp.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	var go := UI.add_button(row, "JOIN", "teal", 54, 18)
	go.pressed.connect(func():
		var nm := inp.text.strip_edges()
		if nm == "":
			M.toast("Type your friend's name first.", UI.RED)
			return
		var r: Dictionary = await M.api.post("/city/friend", {"name": nm})
		if r.get("ok", false):
			M.toast("You are with %s now." % nm, UI.TEAL_L)
			_load()
		else:
			M.error_toast(r))


func _crew_move_card(me: String, other: String) -> void:
	var mvv = data.get("crew_move")
	if not (mvv is Dictionary):
		return
	var mv: Dictionary = mvv
	var c := UI.add_card(body, "dark")
	UI.add_label(c, "MOVE WITH YOUR CREW", 17, UI.MUTED)
	if bool(mv.get("used", false)):
		UI.add_label(c, "Your crew already moved cities once.", 15, UI.CREAM)
		return
	if bool(mv.get("me_used", false)):
		UI.add_label(c, "You already moved cities once.", 15, UI.CREAM)
		return
	var need := int(mv.get("min", 3))
	if not bool(mv.get("open", false)):
		UI.add_label(c, "A crew of %d or more can move to the other city together, once. Sunday to Friday only, and only if the cities stay even." % need, 15, UI.CREAM).autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		if bool(mv.get("leader", false)) and bool(mv.get("allowed_now", false)) and int(mv.get("size", 0)) >= need:
			UI.add_button(c, "ASK CREW TO MOVE TO %s" % _cname(other).to_upper(), "teal", 50, 16).pressed.connect(func(): _crew_move({"city": other}))
		return
	var yes: Array = mv.get("yes", [])
	UI.add_label(c, "Vote to move to %s: %d of %d needed said yes (%s)." % [_cname(str(mv.get("to", ""))), yes.size(), need, ", ".join(PackedStringArray(yes))], 15, UI.CREAM).autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	var row := UI.add_row(c, 6)
	if bool(mv.get("leader", false)):
		var go := UI.add_button(row, "MOVE NOW", "amber", 48, 16)
		go.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		go.pressed.connect(func(): _crew_move({"go": true}))
		var no := UI.add_button(row, "CANCEL", "stone", 48, 16)
		no.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		no.pressed.connect(func(): _crew_move({"cancel": true}))
	elif bool(mv.get("i_said_yes", false)):
		UI.add_button(row, "I CHANGED MY MIND", "stone", 48, 16).pressed.connect(func(): _crew_yes(true))
	else:
		UI.add_button(row, "I'M IN", "teal", 48, 16).pressed.connect(func(): _crew_yes(false))


func _crew_move(b: Dictionary) -> void:
	M.play("click")
	var r: Dictionary = await M.api.post("/city/crew_move", b)
	if r.get("ok", false):
		if r.has("moved"):
			M.toast("Your crew moved to %s." % str(r.get("city", "")), UI.TEAL_L)
		_load(true)
	else:
		M.error_toast(r)


func _crew_yes(no: bool) -> void:
	M.play("click")
	var r: Dictionary = await M.api.post("/city/crew_move/yes", {"no": no})
	if r.get("ok", false):
		_load(true)
	else:
		M.error_toast(r)


func _history() -> void:
	var hist: Array = data.get("history", [])
	if hist.is_empty():
		return
	var c := UI.add_card(body, "dark")
	UI.add_label(c, "PAST WEEKS", 17, UI.MUTED)
	for h in hist:
		var win = h.get("winner")
		var kind := str(h.get("kind", ""))
		var txt := str(h.get("week", ""))
		if win == null or str(win) == "":
			txt += ":  no winner"
		elif kind == "war":
			txt += ":  %s won the war, took %s" % [_cname(str(win)), UI.n(h.get("moved", 0))]
		elif kind == "forfeit":
			txt += ":  %s won by forfeit, took %s" % [_cname(str(win)), UI.n(h.get("moved", 0))]
		else:
			txt += ":  no war, %s dug deeper, took %s" % [_cname(str(win)), UI.n(h.get("moved", 0))]
		UI.add_label(c, txt, 15, UI.CREAM).autowrap_mode = TextServer.AUTOWRAP_WORD_SMART


func _shop() -> void:
	M.play("click")
	UI.clear(body)
	var st := UI.add_label(body, "Opening the shop...", 18, UI.MUTED)
	var r: Dictionary = await M.api.get_json("/war/shop")
	if not open:
		return
	if not r.get("ok", false):
		st.text = str(r.get("message", "Could not open the shop."))
		return
	UI.clear(body)
	var c := UI.add_card(body, "deep")
	UI.add_label(c, "WAR MARKS SHOP", 20, UI.GOLD)
	UI.add_label(c, "You have %s War Marks. Fight in a Saturday war to earn more: 3 for a win, 1 for a loss. Everything here is for show; Marks never turn into Emblems." % UI.n(r.get("marks", 0)), 15, UI.CREAM).autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	for it in r.get("items", []):
		var row := UI.add_row(body, 8)
		var txt := "%s  -  %d Marks" % [str(it.get("name", "")), int(it.get("cost", 0))]
		if str(it.get("kind", "")) == "satchel":
			txt += "  (%d left this week)" % int(it.get("left_this_week", 0))
		elif str(it.get("kind", "")) == "title":
			txt = "Title: " + txt
		var l := UI.add_label(row, txt, 16, UI.CREAM)
		l.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		if it.get("owned", false):
			UI.add_label(row, "OWNED", 15, UI.TEAL_L)
		else:
			var id := str(it.get("id", ""))
			UI.add_button(row, "BUY", "amber", 44, 15).pressed.connect(func(): _buy_mark(id))
	UI.add_button(body, "BACK TO CITY", "stone", 50, 16).pressed.connect(func(): _load())


func _buy_mark(id: String) -> void:
	var r: Dictionary = await M.api.post("/war/shop/buy", {"id": id})
	if r.get("ok", false):
		M.toast("Bought with War Marks.", UI.TEAL_L)
		M.refresh_profile()
		_shop()
	else:
		M.error_toast(r)


func _donate(a: int) -> void:
	M.play("click")
	var r: Dictionary = await M.api.post("/city/donate", {"amount": a})
	if r.get("ok", false):
		M.toast("You gave %s Emblems to %s." % [UI.n(a), _cname(str(data.get("city", "")))], UI.TEAL_L)
		M.refresh_profile()
		_load(true)
	else:
		M.error_toast(r)


func _signup() -> void:
	M.play("click")
	var r: Dictionary = await M.api.post("/war/signup", {})
	if r.get("ok", false):
		M.city_signed = true
		if M.war_ctl != null:
			M.war_ctl.poke()
		M.toast("Signed up. Stay in town!", UI.TEAL_L)
		_load(true)
	else:
		M.error_toast(r)


func _unsign() -> void:
	var r: Dictionary = await M.api.post("/war/unsign", {})
	if r.get("ok", false):
		M.city_signed = false
		_load(true)
	else:
		M.error_toast(r)
