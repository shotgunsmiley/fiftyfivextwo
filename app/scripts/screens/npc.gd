extends VBoxContainer
# 1.5 TALK - the panel for whoever you tapped: a townsperson, the well or a bench.
# What they say comes from the server (/town/talk); what they can do for you comes from /town.

const UI = preload("res://scripts/ui.gd")
const RIDDLE_NAMES := {"well": "WELL", "network": "CRYSTAL", "forge": "FORGE", "tavern": "TAVERN", "board": "BOARD", "arena": "SAND DUEL",
	"garden": "GARDEN", "tailor": "TAILOR", "mine": "MINE", "market": "MARKET", "exchange": "EXCHANGE", "hall": "HALL"}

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
	elif k.begins_with("proj:"):
		var pv := _project(M.town.state, k.substr(5))
		title.text = str(pv.get("name", "A TOWN PROJECT")).to_upper()
		role.text = str(pv.get("gives", ""))
	elif k == "street":
		title.text = "LANTERN ROW"
		role.text = "A street of houses. Buy a deed and your home gets an address anyone can visit."
	elif k == "stand":
		title.text = "THE SPECTATOR STAND"
		role.text = "Call the winner of a live duel. A right call pays 3 iron."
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
	M.town.stand_up()


func _process(delta: float) -> void:
	if not sitting:
		return
	if not M.world.hero.seated:
		# walked off the bench before the rest was done
		sitting = false
		M.api.post("/town/rest", {"phase": "up"})
		M.town.stand_up()
		if sit_label != null and is_instance_valid(sit_label):
			sit_label.text = "You got up too soon."
		redraw()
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
	if M.town.server_old:
		UI.add_label(body, "Town Life arrives with the next server update. Until then the townsfolk have nothing to say.", 20, UI.MUTED, true)
		return
	if not lines.is_empty():
		var c := UI.add_card(body, "parch")
		for l in lines:
			UI.add_label(c, "\"" + str(l) + "\"", 22, UI.INK)
	match k:
		"well":
			_well(st)
		"bench":
			_bench()
		"stand":
			_stand_view()
		"street":
			_street_view()
		"tilda":
			_baker(st)
		"ferryman":
			_ferry(st)
		"maren":
			_story(st)
			_maps(st)
		"odile":
			_curios(st)
		"haldor":
			_smith(st)
		"merchant":
			_riddle(st)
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
			_plot(st)
			UI.add_button(body, "PLAY THE FLOWER GAMES", "amber").pressed.connect(func(): M.go("garden"))
		"gutch":
			_story(st)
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
			if k.begins_with("proj:"):
				_project_view(st, k.substr(5))
				return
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
		b.disabled = true
		var r: Dictionary = await M.api.post("/town/rest", {"phase": "sit"})
		if r.get("ok", false):
			sitting = true
			sit_left = float(r.get("need", 25)) + 0.5
			sit_label.text = "Resting... %d" % ceili(sit_left)
			M.town.sit_down()
		else:
			b.disabled = false
			M.error_toast(r))


func _stand() -> void:
	var r: Dictionary = await M.api.post("/town/rest", {"phase": "up"})
	M.town.stand_up()
	if r.get("rested", false):
		M.toast("Well Rested: +10% XP for 10 minutes.", UI.TEAL_L)
	elif not r.get("ok", false):
		M.error_toast(r)
	else:
		M.toast(str(r.get("message", "You get up.")), UI.MUTED)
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
	await _rift_quest()
	_buyback()


# 1.5: Gutch's quest, "The Rift Below", opens the Void Rift.
func _rift_quest() -> void:
	var c := UI.add_card(body, "deep")
	UI.add_label(c, "QUEST: THE RIFT BELOW", 22, UI.GOLD)
	var st := UI.add_label(c, "...", 17, UI.MUTED)
	st.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	var r: Dictionary = await M.api.get_json("/story")
	if not is_instance_valid(st):
		return
	if not r.get("ok", false) or (r.get("story", []) as Array).is_empty():
		st.text = "Gutch has nothing for you right now."
		return
	var q: Dictionary = r["story"][0]
	var step := str(q.get("step", ""))
	st.text = str(q.get("text", ""))
	st.add_theme_color_override("font_color", UI.TEAL_L if step == "done" else UI.CREAM)
	if step == "veins":
		_bar(c, "Crystal veins", float(q.get("veins", 0)), float(q.get("veins_need", 5)), UI.TEAL)
	if step == "new":
		var b := UI.add_button(c, "TAKE THE JOB" if q.get("can_start", false) else "REACH LEVEL %d FIRST" % int(q.get("start_level", 12)), "amber", 50, 18)
		b.disabled = not q.get("can_start", false)
		b.pressed.connect(func(): _act("/story/rift", {"action": "start"}, "Gutch: crack 5 crystal veins and bring me 150 crystal."))
	elif step == "bring":
		var h := UI.add_button(c, "HAND IN %d CRYSTAL" % int(q.get("crystal_need", 150)), "amber", 50, 18)
		h.disabled = not q.get("can_hand_in", false)
		h.pressed.connect(func(): _act("/story/rift", {"action": "hand_in"}, "The Void Rift is open to you!"))


# 1.5: Gutch buys spare ore for a few Emblems a day.
func _buyback() -> void:
	var c := UI.add_card(body, "teal")
	UI.add_label(c, "SELL SPARE ORE", 22, UI.GOLD)
	var st := UI.add_label(c, "Asking Gutch...", 18, UI.MUTED)
	var r: Dictionary = await M.api.get_json("/foreman")
	if not is_instance_valid(st):
		return
	if not r.get("ok", false):
		st.text = str(r.get("message", "Gutch is busy."))
		return
	var left := int(r.get("left_today", 0))
	st.text = "He pays %d more Emblems today (up to %d a day)." % [left, int(r.get("day_cap", 10))]
	st.add_theme_color_override("font_color", UI.CREAM)
	var rates: Dictionary = r.get("rates", {})
	var ore: Dictionary = r.get("ore", {})
	for k in ["coal", "iron", "crystal", "void"]:
		var kind: String = k
		var rate := int(rates.get(kind, 0))
		var have := int(ore.get(kind, 0))
		var can := mini(left, have / maxi(1, rate))
		var row := UI.add_row(c, 8)
		var l := UI.add_label(row, "%s: %s for 1 Emblem  (you have %s)" % [UI.ore_name(kind), UI.n(rate), UI.n(have)], 17, UI.CREAM)
		l.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		var b := UI.add_button(row, ("SELL FOR %d" % can) if can > 0 else "SELL", "amber", 50, 16)
		b.custom_minimum_size.x = 150
		b.disabled = can <= 0
		b.pressed.connect(func(): _act("/foreman/sell", {"ore": kind}, "Gutch pays you %d Emblems." % can))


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
	var col: Dictionary = st.get("collect", {})
	var pb := UI.add_button(c, "PETAL TONIC (3 PETALS, YOU HAVE %d)" % int(col.get("petals", 0)), "teal", 56, 20)
	pb.disabled = int(col.get("petals", 0)) < 3 or b.disabled
	pb.pressed.connect(func(): _act("/town/petal_tonic", {}, "Nettle brews a petal tonic."))
	var lc := UI.add_card(body, "teal")
	UI.add_label(lc, "Legend bait in your bag: %d" % int(col.get("bait", 0)), 22, UI.WHITE)
	var ln = col.get("legend_now")
	UI.add_label(lc, ("A legend is about RIGHT NOW: the %s." % str(ln)) if ln != null else "No legend is about right now. Townsfolk sometimes know when.", 18, UI.CREAM)
	UI.add_button(lc, "BUY BAIT (2 CRYSTAL)", "amber", 56, 22).pressed.connect(func(): _act("/town/bait", {}, "A pot of legend bait."))


# ------------------------------------------------------------------ 1.6 collections
func _maps(st: Dictionary) -> void:
	var col: Dictionary = st.get("collect", {})
	var c := UI.add_card(body)
	var per := int(col.get("scraps_per_piece", 10))
	_bar(c, "Map scraps", float(int(col.get("scraps", 0)) % per if int(col.get("scraps", 0)) < per else per), float(per), UI.AMBER)
	UI.add_label(c, "Map pieces: %d   Scraps: %d" % [int(col.get("pieces", 0)), int(col.get("scraps", 0))], 22, UI.CREAM)
	UI.add_label(c, "Scraps turn up in the mine, the deep, the lake and in rumoured stashes. The pieces show the way out of the valley.", 18, UI.MUTED)
	var b := UI.add_button(c, "PIECE IT TOGETHER", "amber")
	b.disabled = int(col.get("scraps", 0)) < per
	b.pressed.connect(func(): _act("/town/assemble", {}, "Maren inks another piece of the map."))


func _curios(st: Dictionary) -> void:
	var col: Dictionary = st.get("collect", {})
	UI.add_label(body, "THE CURIO BOOK  %d / %d" % [int(col.get("found", 0)), int(col.get("total", 30))], 24, UI.GOLD)
	for pg in col.get("pages", []):
		var c := UI.add_card(body)
		var have := 0
		for it in pg.get("items", []):
			if it.get("have", false):
				have += 1
		UI.add_label(c, "%s  %d/5   (title: %s)" % [str(pg.get("name", "")), have, str(pg.get("title", ""))], 20, UI.GOLD if have == 5 else UI.CREAM)
		var names := []
		for it in pg.get("items", []):
			names.append(str(it["name"]) if it.get("have", false) else "???")
		UI.add_label(c, ", ".join(PackedStringArray(names)), 18, UI.MUTED)
	if int(col.get("found", 0)) >= int(col.get("total", 30)) and not col.get("cape", false):
		UI.add_button(body, "CLAIM THE CURATOR'S MANTLE", "green").pressed.connect(func(): _act("/town/curio_cape", {}, "Odile drapes the Curator's Mantle over your shoulders."))


func _smith(st: Dictionary) -> void:
	var col: Dictionary = st.get("collect", {})
	var cm: Dictionary = col.get("commission", {})
	var c := UI.add_card(body)
	UI.add_label(c, "THIS WEEK'S COMMISSION", 22, UI.GOLD)
	UI.add_label(c, str(cm.get("why", "")), 20, UI.CREAM)
	var need: Dictionary = cm.get("need", {})
	var parts := []
	for o in need:
		parts.append("%d %s" % [int(need[o]), UI.ore_name(str(o))])
	UI.add_label(c, "Bring: " + ", ".join(PackedStringArray(parts)), 20, UI.WHITE)
	UI.add_label(c, "Anvil work this week: %d (needs 1)" % int(cm.get("forged", 0)), 18, UI.MUTED)
	if cm.get("done", false):
		UI.add_label(c, "Filled. Your name is on the wall.", 20, UI.GREEN)
	else:
		var row := UI.add_row(c)
		UI.add_button(row, "TO THE ANVIL", "teal").pressed.connect(func(): M.go("forge"))
		UI.add_button(row, "DELIVER", "amber").pressed.connect(func(): _act("/town/commission", {}, "Haldor carves your name on the Wall of Makers."))
	var w := UI.add_card(body, "stone")
	UI.add_label(w, "THE WALL OF MAKERS", 22, UI.GOLD)
	var mk: Array = col.get("makers", [])
	if mk.is_empty():
		UI.add_label(w, "No names yet. Be the first.", 18, UI.CREAM)
	for m in mk:
		UI.add_label(w, str(m.get("name", "")), 20, UI.CREAM)


func _riddle(st: Dictionary) -> void:
	var rd: Dictionary = st.get("collect", {}).get("riddle", {})
	var c := UI.add_card(body, "parch")
	if not rd.get("weekend", false):
		UI.add_label(c, "The merchant only visits on weekends. A new riddle every Saturday.", 20, UI.INK)
		return
	UI.add_label(c, str(rd.get("q", "")), 22, UI.INK)
	if rd.get("solved", false):
		UI.add_label(body, "Solved! Riddles solved: %d (4 makes you a Riddler)." % int(rd.get("solved_total", 0)), 20, UI.GREEN)
		return
	UI.add_label(body, "Guesses left: %d. What am I?" % int(rd.get("tries_left", 0)), 20, UI.CREAM)
	var grid := GridContainer.new()
	grid.columns = 3
	body.add_child(grid)
	for ch in rd.get("choices", []):
		var ans := str(ch)
		var b := UI.add_button(grid, RIDDLE_NAMES.get(ans, ans.to_upper()), "dark", 56, 18)
		b.disabled = int(rd.get("tries_left", 0)) <= 0
		b.pressed.connect(func():
			var r: Dictionary = await _act("/town/riddle", {"answer": ans}, "")
			if r.get("ok", false):
				M.toast("Right! A satchel for you." if r.get("right", false) else "\"Hah! No.\"", UI.GOLD if r.get("right", false) else UI.RED))


func _plot(st: Dictionary) -> void:
	var col: Dictionary = st.get("collect", {})
	var c := UI.add_card(body)
	UI.add_label(c, "YOUR POTS  (seeds: %d, petals: %d)" % [int(col.get("seeds", 0)), int(col.get("petals", 0))], 22, UI.GOLD)
	var plot: Array = col.get("plot", [])
	var ready := 0
	for p in plot:
		var left := int(p.get("left", 0))
		if left <= 0:
			ready += 1
		UI.add_label(c, "%s flower - %s" % [str(p.get("c", "")).capitalize(), "READY" if left <= 0 else "ready in " + _left(left)], 18, UI.CREAM)
	if plot.size() < int(col.get("plot_size", 4)):
		UI.add_label(c, "%d empty pots." % (int(col.get("plot_size", 4)) - plot.size()), 18, UI.MUTED)
	var row := UI.add_row(c)
	var pl := UI.add_button(row, "PLANT A SEED", "teal", 56, 22)
	pl.disabled = int(col.get("seeds", 0)) < 1 or plot.size() >= int(col.get("plot_size", 4))
	pl.pressed.connect(func(): _act("/town/plant", {}, "You plant a seed."))
	var hv := UI.add_button(row, "HARVEST", "amber", 56, 22)
	hv.disabled = ready == 0
	hv.pressed.connect(func(): _act("/town/harvest", {}, "Petals and a little ore from your pots."))


func _stand_view() -> void:
	var r: Dictionary = await M.api.get_json("/town/duels")
	if not r.get("ok", false) or M.current != "npc" or _key() != "stand":
		return
	var duels: Array = r.get("duels", [])
	UI.add_label(body, "Calls left today: %d" % int(r.get("left_today", 0)), 18, UI.MUTED)
	if duels.is_empty():
		UI.add_label(body, "No duels on right now. Check back soon, or start one yourself.", 20, UI.CREAM)
		UI.add_button(body, "FIND A DUEL", "teal").pressed.connect(func(): M.go("arena"))
		return
	for d in duels:
		var c := UI.add_card(body)
		UI.add_label(c, "%s  -  %s" % [UI.game_name(str(d.get("game", ""))), " vs ".join(PackedStringArray(d.get("players", [])))], 20, UI.CREAM)
		if d.get("my_pick") != null:
			UI.add_label(c, "You called it. Wait for the result.", 18, UI.GREEN)
			continue
		var row := UI.add_row(c)
		var uids: Array = d.get("uids", [])
		var names: Array = d.get("players", [])
		for i in range(mini(uids.size(), names.size())):
			var pick := str(uids[i])
			var mid := str(d.get("id", ""))
			UI.add_button(row, str(names[i]), "amber", 52, 20).pressed.connect(func(): _act("/town/predict", {"match": mid, "pick": pick}, "Called it. We'll see!"))


# ------------------------------------------------------------------ 1.7 the world grows
func _project(st: Dictionary, pid: String) -> Dictionary:
	for p in st.get("world", {}).get("projects", []):
		if str(p.get("id", "")) == pid:
			return p
	return {}


func _project_view(st: Dictionary, pid: String) -> void:
	var p := _project(st, pid)
	if p.is_empty():
		return
	title.text = str(p.get("name", "A TOWN PROJECT")).to_upper()
	role.text = str(p.get("gives", ""))
	var c := UI.add_card(body, "gold")
	if p.get("done", false):
		UI.add_label(c, "FINISHED! Built by %d players." % int(p.get("n_donors", 0)), 22, UI.GREEN)
	else:
		UI.add_label(c, "Everyone in town builds this together. Give at least 2% and you get a satchel when it's done.", 18, UI.CREAM)
		var needs: Dictionary = p.get("needs", {})
		var have: Dictionary = p.get("have", {})
		var mine: Dictionary = M.profile.get("ore", {})
		for o in needs:
			var ore := str(o)
			var left := int(needs[o]) - int(have.get(o, 0))
			_bar(c, UI.ore_name(ore), float(have.get(o, 0)), float(needs[o]), UI.AMBER)
			if left <= 0:
				continue
			var row := UI.add_row(c)
			for n in [10, 50, 250]:
				var amt: int = mini(n, left)
				var b := UI.add_button(row, "GIVE %d" % amt, "teal", 50, 18)
				b.disabled = int(mine.get(ore, 0)) < amt
				b.pressed.connect(func(): _act("/world/donate", {"project": pid, "ore": ore, "amount": amt}, "Thank you! Your name goes on the list."))
	var d := UI.add_card(body, "stone")
	UI.add_label(d, "BUILDERS", 20, UI.GOLD)
	var names: Array = p.get("donors", [])
	UI.add_label(d, ", ".join(PackedStringArray(names)) if not names.is_empty() else "Nobody yet. Be the first name on it.", 18, UI.CREAM)


func _street_view() -> void:
	var r: Dictionary = await M.api.get_json("/world/street")
	if not r.get("ok", false) or M.current != "npc" or _key() != "street":
		return
	var mine = r.get("mine")
	if mine == null:
		var c := UI.add_card(body, "gold")
		UI.add_label(c, "A house deed costs %d Emblems. The Emblems are gone for good, the house is yours for good." % int(r.get("price", 400)), 20, UI.CREAM)
		var b := UI.add_button(c, "BUY A DEED (%d EMBLEMS)" % int(r.get("price", 400)), "amber")
		b.disabled = int(M.profile.get("balance", 0)) < int(r.get("price", 400))
		b.pressed.connect(func(): _act("/world/house/buy", {}, "Welcome home to Lantern Row!"))
	else:
		UI.add_label(body, "You live at No. %d %s. Decorate it from HOME." % [int(mine.get("no", 0)), str(mine.get("street", ""))], 20, UI.GREEN)
	var houses: Array = r.get("houses", [])
	if houses.is_empty():
		UI.add_label(body, "The street is empty. Every house is for sale.", 18, UI.MUTED)
	for h in houses:
		var row := UI.add_row(body)
		UI.add_label(row, "No. %d  %s" % [int(h.get("no", 0)), str(h.get("owner", ""))], 20, UI.CREAM)
		var owner := str(h.get("owner", ""))
		var vb := UI.add_button(row, "VISIT", "teal", 48, 18)
		vb.custom_minimum_size.x = 120
		vb.size_flags_horizontal = Control.SIZE_SHRINK_END
		vb.pressed.connect(func():
			M.go("cabin")
			if M.screens.has("cabin"):
				M.screens["cabin"].visit(owner)
				M.screens["cabin"].on_open())


func _baker(st: Dictionary) -> void:
	var w: Dictionary = st.get("world", {})
	if w.get("bread_ready", false):
		UI.add_button(body, "TAKE TODAY'S LOAF", "amber").pressed.connect(func(): _act("/world/bread", {}, "Warm bread: +10% XP for 30 minutes."))
	else:
		UI.add_label(body, "Come back tomorrow for another loaf.", 20, UI.MUTED)


func _ferry(st: Dictionary) -> void:
	var w: Dictionary = st.get("world", {})
	var p := _project(st, "ferry")
	if not p.get("done", false):
		_project_view(st, "ferry")
		return
	if w.get("marsh_open", false):
		var row := UI.add_row(body)
		UI.add_button(row, "SAIL TO THE SALTMARSH", "teal").pressed.connect(func(): M.town.grows.sail(true))
		UI.add_button(row, "STAY AT THE LAKE", "stone").pressed.connect(func(): M.town.grows.sail(false))
		UI.add_label(body, "The Saltmarsh has its own six fish, and The Grey Lady swims there.", 18, UI.MUTED)
	else:
		UI.add_label(body, "Finish chapter 3 of the Sundered Map (ask Foreman Gutch) and I'll take you across.", 20, UI.CREAM)


func _story(st: Dictionary) -> void:
	var sv: Dictionary = st.get("world", {}).get("story", {})
	if sv.is_empty():
		return
	var c := UI.add_card(body, "void")
	UI.add_label(c, "THE SUNDERED MAP  %d/%d" % [int(sv.get("done", 0)), int(sv.get("total", 5))], 22, UI.GOLD)
	for ch in sv.get("chapters", []):
		if ch.get("done", false):
			UI.add_label(c, "Chapter %d: %s - done" % [int(ch["id"]), str(ch["title"])], 18, UI.GREEN)
		elif ch.has("needs"):
			UI.add_label(c, "Chapter %d: %s" % [int(ch["id"]), str(ch["title"])], 22, UI.WHITE)
			UI.add_label(c, str(ch.get("story", "")), 18, UI.CREAM)
			for n in ch["needs"]:
				UI.add_label(c, "%s %s  %d/%d" % ["[x]" if n.get("ok", false) else "[ ]", str(n["text"]), int(n["have"]), int(n["need"])], 18,
					UI.GREEN if n.get("ok", false) else UI.WHITE)
			var b := UI.add_button(c, "FINISH THE CHAPTER", "amber", 56, 22)
			b.disabled = not ch.get("ready", false)
			b.pressed.connect(func(): _act("/world/chapter", {}, "Chapter finished!"))
			return
	if int(sv.get("done", 0)) >= int(sv.get("total", 5)):
		UI.add_label(c, "You've walked the whole map. The valley is open.", 18, UI.TEAL_L)
