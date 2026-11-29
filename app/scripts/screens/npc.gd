extends VBoxContainer
# 1.5 TALK - the panel for whoever you tapped: a townsperson, the well or a bench.
# What they say comes from the server (/town/talk); what they can do for you comes from /town.

const UI = preload("res://scripts/ui.gd")

var M
var title: Label
var role: Label
var body: VBoxContainer
var lines := []            # what they said this visit
var rumour := {}
var sitting := false
var sit_left := 0.0
var sit_label: Label = null


func init(m) -> void:
	M = m
	size_flags_vertical = Control.SIZE_EXPAND_FILL
	title = UI.add_title(self, "")
	role = UI.add_label(self, "", 20, UI.TEAL_L)
	body = UI.add_scroll(self)


func _key() -> String:
	return M.town.current


func on_open() -> void:
	lines = []
	rumour = {}
	sitting = false
	var k := _key()
	if k == "well":
		title.text = "THE WISHING WELL"
		role.text = "Every Emblem tossed fills the pool. Overflow = WISH HOUR."
		if M.town.heard_treasure.has("well"):
			M.town.search("well")
	elif k == "bench":
		title.text = "A BENCH"
		role.text = "Sit for half a minute to feel Well Rested (+10% XP for 10 minutes)."
	else:
		title.text = M.town.npc_name(k).to_upper()
		role.text = M.town.ROLES.get(k, "")
		var r: Dictionary = await M.api.post("/town/talk", {"npc": k})
		if r.get("ok", false):
			lines = r.get("lines", [])
			rumour = r.get("rumour", {})
			if str(rumour.get("kind", "")) == "treasure":
				M.town.heard_treasure[str(rumour.get("place", ""))] = true
	redraw()
	M.town.refresh()


func on_close() -> void:
	if sitting:
		sitting = false
		M.api.post("/town/rest", {"phase": "up"})


func _process(delta: float) -> void:
	if not sitting:
		return
	sit_left -= delta
	if sit_label != null and is_instance_valid(sit_label):
		sit_label.text = "Resting... %d" % maxi(0, ceili(sit_left))
	if sit_left <= 0.0:
		sitting = false
		_stand()


func redraw() -> void:
	if body == null:
		return
	UI.clear(body)
	var st: Dictionary = M.town.state
	var k := _key()
	if not lines.is_empty():
		var c := UI.add_card(body, "parch")
		for l in lines:
			UI.add_label(c, "\"" + str(l) + "\"", 22, UI.INK)
	match k:
		"well":
			_well(st)
		"bench":
			_bench()
		"healer":
			_healer(st)
		"dorran", "kestrel":
			_spar(st, k)
		"varga":
			_drill(st)
		"vell", "brannoc":
			_rival(st)
		"odo", "fenna":
			_contracts(st)
		"rosalind":
			UI.add_button(body, "PLAY THE FLOWER GAMES", "amber").pressed.connect(func(): M.go("garden"))
		"gutch":
			_foreman(st)
		"bram":
			_cook(st)
		"hollis":
			_feed(st)
		"ansel":
			_lamps(st)
		"nettle":
			_tonic(st)
		_:
			if str(rumour.get("kind", "")) == "treasure":
				var place := str(rumour.get("place", ""))
				UI.add_label(body, "Go and look there today. You only get one search per hint.", 18, UI.MUTED)
				UI.add_button(body, "GO LOOK", "teal").pressed.connect(func(): M.go(place))
			UI.add_label(body, "Townsfolk say something new every day.", 18, UI.MUTED)


func _act(path: String, payload: Dictionary, ok_text: String) -> Dictionary:
	var r: Dictionary = await M.api.post(path, payload)
	if r.get("ok", false):
		if ok_text != "":
			M.toast(ok_text, UI.GOLD)
		M.refresh_profile()
	else:
		M.error_toast(r)
	await M.town.refresh()
	redraw()
	return r


func _bar(parent: Node, label: String, have: float, goal: float, color: Color) -> void:
	UI.add_label(parent, "%s  %s / %s" % [label, UI.n(int(have)), UI.n(int(goal))], 20, UI.CREAM)
	UI.add_bar(parent, have / maxf(1.0, goal), color, 18)


func _left(secs) -> String:
	var s := int(secs)
	return "%d:%02d" % [s / 60, s % 60] if s < 3600 else "%dh %02dm" % [s / 3600, (s % 3600) / 60]


# ------------------------------------------------------------------ each kind of townsperson
func _well(st: Dictionary) -> void:
	var w: Dictionary = st.get("well", {})
	var c := UI.add_card(body)
	_bar(c, "Pool", float(w.get("pool", 0)), float(w.get("goal", 60)), UI.TEAL)
	var brief: Dictionary = st.get("brief", {})
	if int(brief.get("wish", 0)) > 0:
		UI.add_label(c, "WISH HOUR is on: double ore for %s." % _left(brief["wish"]), 20, UI.GOLD)
	var left := int(w.get("daily", 5)) - int(w.get("mine_today", 0))
	UI.add_label(c, "You can toss %d more today. Tossed Emblems are gone for good." % left, 18, UI.MUTED)
	var row := UI.add_row(c)
	var b1 := UI.add_button(row, "TOSS 1", "amber")
	b1.disabled = left < 1
	b1.pressed.connect(func(): _act("/town/well", {"amount": 1}, "Plink! You made a wish."))
	var b2 := UI.add_button(row, "TOSS %d" % maxi(left, 1), "teal")
	b2.disabled = left < 2
	b2.pressed.connect(func(): _act("/town/well", {"amount": left}, "Splash! You made %d wishes." % left))


func _bench() -> void:
	var b := UI.add_button(body, "SIT AND REST", "teal")
	sit_label = UI.add_label(body, "", 22, UI.CREAM, true)
	var buffs: Dictionary = M.town.state.get("brief", {}).get("buffs", {})
	if buffs.has("rested"):
		sit_label.text = "You're Well Rested for %s." % _left(buffs["rested"])
	b.pressed.connect(func():
		var r: Dictionary = await M.api.post("/town/rest", {"phase": "sit"})
		if r.get("ok", false):
			sitting = true
			sit_left = float(r.get("need", 25)) + 0.5
			b.disabled = true)


func _stand() -> void:
	var r: Dictionary = await M.api.post("/town/rest", {"phase": "up"})
	if r.get("rested", false):
		M.toast("Well Rested: +10% XP for 10 minutes.", UI.TEAL_L)
	await M.town.refresh()
	redraw()


func _healer(st: Dictionary) -> void:
	var buffs: Dictionary = st.get("brief", {}).get("buffs", {})
	if buffs.has("second_wind"):
		UI.add_label(body, "Second Wind is on. Your next duel loss won't cost you any rating.", 20, UI.GREEN)
	elif st.get("heal_ready", false):
		UI.add_button(body, "PATCH ME UP (SECOND WIND)", "green").pressed.connect(func():
			_act("/town/heal", {}, "Second Wind: your next loss is on the house."))
	else:
		UI.add_label(body, "Come back tomorrow for another Second Wind.", 20, UI.MUTED)


func _spar(st: Dictionary, k: String) -> void:
	var s: Dictionary = st.get("spar", {}).get(k, {})
	var c := UI.add_card(body)
	UI.add_label(c, "Today: %s, %d points or more in practice." % [UI.game_name(str(s.get("game", ""))), int(s.get("target", 0))], 22, UI.CREAM)
	UI.add_label(c, "Beat both sparring partners in one day for a ribbon from Varga.", 18, UI.MUTED)
	if s.get("beaten", false):
		UI.add_label(c, "You beat %s today." % M.town.npc_name(k), 20, UI.GREEN)
		return
	var row := UI.add_row(c)
	UI.add_button(row, "PRACTICE", "teal").pressed.connect(func(): M.go("arena"))
	UI.add_button(row, "I BEAT IT", "amber").pressed.connect(func(): _act("/town/spar", {"npc": k}, "You out-duelled %s!" % M.town.npc_name(k)))


func _drill(st: Dictionary) -> void:
	var d: Dictionary = st.get("drill", {})
	var rb: Dictionary = st.get("ribbons", {})
	var c := UI.add_card(body)
	UI.add_label(c, "Today's drill: %s, %d points or more in practice." % [UI.game_name(str(d.get("game", ""))), int(d.get("target", 0))], 22, UI.CREAM)
	_bar(c, "Ribbons this week", float(rb.get("n", 0)), float(rb.get("need", 7)), UI.GOLD)
	if not d.get("beaten", false):
		var row := UI.add_row(c)
		UI.add_button(row, "PRACTICE", "teal").pressed.connect(func(): M.go("arena"))
		UI.add_button(row, "I PASSED", "amber").pressed.connect(func(): _act("/town/drill", {}, "Varga gives you a ribbon."))
	else:
		UI.add_label(c, "Drill passed today.", 20, UI.GREEN)
	if int(rb.get("n", 0)) >= int(rb.get("need", 7)) and not rb.get("claimed", false):
		UI.add_button(c, "TRADE 7 RIBBONS FOR A SATCHEL", "green").pressed.connect(func(): _act("/town/ribbons", {}, ""))


func _rival(st: Dictionary) -> void:
	var rv: Dictionary = st.get("rival", {})
	var c := UI.add_card(body)
	if str(rv.get("name", "")) == "":
		UI.add_label(c, "No rival for you this week yet.", 20, UI.MUTED)
		return
	UI.add_label(c, "This week's rival: %s" % str(rv["name"]), 24, UI.GOLD)
	var bt = rv.get("beaten", false)
	if typeof(bt) == TYPE_STRING and bt == "unclaimed":
		UI.add_button(c, "CLAIM YOUR REWARD", "green").pressed.connect(func(): _act("/town/rival", {}, "The whole town heard you beat your rival!"))
	elif bt == true:
		UI.add_label(c, "Beaten! A new rival on Monday.", 20, UI.GREEN)
	else:
		UI.add_label(c, "Beat them in a duel this week for a satchel and Duelling XP.", 18, UI.MUTED)
		UI.add_button(c, "FIND A DUEL", "teal").pressed.connect(func(): M.go("arena"))


func _contracts(st: Dictionary) -> void:
	UI.add_label(body, "Town reputation: %d" % int(st.get("rep", 0)), 20, UI.TEAL_L)
	for con in st.get("contracts", []):
		var c := UI.add_card(body)
		UI.add_label(c, str(con.get("why", "")), 20, UI.CREAM)
		var ore := str(con.get("ore", ""))
		var rw: Dictionary = con.get("reward", {})
		_bar(c, "Deliver %s" % UI.ore_name(ore), minf(float(con.get("have", 0)), float(con.get("qty", 1))), float(con.get("qty", 1)), UI.AMBER)
		var pay := "Pays %d %s + %d Mining XP" % [int(rw.get("qty", 0)), UI.ore_name(str(rw.get("ore", ""))), int(rw.get("xp", 0))]
		if rw.get("satchel", false):
			pay += " + a satchel"
		UI.add_label(c, pay, 18, UI.MUTED)
		if con.get("done", false):
			UI.add_label(c, "Filled. New contracts on Monday.", 18, UI.GREEN)
		else:
			var b := UI.add_button(c, "DELIVER", "amber", 56, 22)
			b.disabled = int(con.get("have", 0)) < int(con.get("qty", 1))
			var cid := str(con.get("id", ""))
			b.pressed.connect(func(): _act("/town/contract", {"id": cid}, "Contract filled. The clerk tips his hat."))


func _foreman(st: Dictionary) -> void:
	for s in st.get("skills", []):
		if str(s.get("id", "")) == "mining":
			var c := UI.add_card(body)
			_bar(c, "Mining level %d" % int(s["level"]), float(s["xp"]) - float(s["floor"]), maxf(1.0, float(s["next"]) - float(s["floor"])), UI.AMBER)
	UI.add_button(body, "GO MINING", "amber").pressed.connect(func(): M.go("mine"))


func _cook(st: Dictionary) -> void:
	var buffs: Dictionary = st.get("brief", {}).get("buffs", {})
	if buffs.has("meal"):
		UI.add_label(body, "Well fed: +15% XP for %s." % _left(buffs["meal"]), 20, UI.GREEN)
	var fish: Dictionary = st.get("fish", {})
	if fish.is_empty():
		UI.add_label(body, "You have no fish. Catch some at the lake first.", 20, UI.MUTED)
		return
	for f in fish:
		var row := UI.add_row(body)
		UI.add_label(row, "%s x%d" % [str(f), int(fish[f])], 22, UI.CREAM)
		var name := str(f)
		var b := UI.add_button(row, "COOK", "amber", 52, 20)
		b.custom_minimum_size.x = 140
		b.size_flags_horizontal = Control.SIZE_SHRINK_END
		b.pressed.connect(func(): _act("/town/cook", {"fish": name}, "Bram serves up a %s stew." % name))


func _feed(st: Dictionary) -> void:
	var f: Array = st.get("feed", [])
	if f.is_empty():
		UI.add_label(body, "No news yet today.", 20, UI.MUTED)
	for e in f:
		UI.add_label(body, "- " + str(e.get("text", "")), 20, UI.CREAM)


func _lamps(st: Dictionary) -> void:
	var lp: Dictionary = st.get("lamp", {})
	var brief: Dictionary = st.get("brief", {})
	var c := UI.add_card(body)
	if int(brief.get("lantern", 0)) > 0:
		UI.add_label(c, "LANTERN NIGHT: satchels drop twice as often for %s." % _left(brief["lantern"]), 22, UI.GOLD)
		return
	_bar(c, "Lamp fuel (crystal ore)", float(lp.get("fuel", 0)), float(lp.get("goal", 120)), UI.TEAL_L)
	UI.add_label(c, "Each crystal you give is worth 6 Mining XP.", 18, UI.MUTED)
	var row := UI.add_row(c)
	for n in [1, 5, 10]:
		var amt: int = n
		UI.add_button(row, "GIVE %d" % amt, "teal", 56, 22).pressed.connect(func(): _act("/town/lamp", {"amount": amt}, "Ansel tops up the lamps."))


func _tonic(st: Dictionary) -> void:
	var c := UI.add_card(body)
	UI.add_label(c, "Tonics in your bag: %d / %d" % [int(st.get("tonics", 0)), int(st.get("tonic_max", 3))], 22, UI.CREAM)
	UI.add_label(c, "A miss uses one up and keeps your perfect-strike streak.", 18, UI.MUTED)
	var b := UI.add_button(c, "BREW ONE (4 IRON, 1 CRYSTAL)", "green")
	b.disabled = int(st.get("tonics", 0)) >= int(st.get("tonic_max", 3))
	b.pressed.connect(func(): _act("/town/tonic", {}, "Nettle corks a fresh tonic."))
