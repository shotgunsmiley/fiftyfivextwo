extends VBoxContainer
# 1.5 TOWN LIFE - your skills and the town's shared goals in one place.
# Six skills to level 30 and a Total Level; the Wishing Well, the Emblem Crystal and the lamps,
# which every player online fills together; your buffs; and the Town Crier's news.

const UI = preload("res://scripts/ui.gd")
const WHO := [["hollis", "Town crier"], ["gutch", "Mine foreman"], ["varga", "Daily drill"], ["odo", "Contracts"],
	["bram", "Cook"], ["nettle", "Tonics, bait"], ["ansel", "Lamps"], ["healer", "Healer"], ["vell", "Rival"],
	["maren", "Maps"], ["odile", "Curio Book"], ["haldor", "Commission"], ["rosalind", "Seeds, pots"], ["merchant", "Riddle"],
	["stand", "Watch duels"]]

var M
var body: VBoxContainer


func init(m) -> void:
	M = m
	size_flags_vertical = Control.SIZE_EXPAND_FILL
	UI.add_title(self, "TOWN LIFE")
	body = UI.add_scroll(self)


func on_open() -> void:
	redraw()
	M.town.refresh()


func on_close() -> void:
	pass


func _left(secs) -> String:
	var s := int(secs)
	return "%d:%02d" % [s / 60, s % 60] if s < 3600 else "%dh %02dm" % [s / 3600, (s % 3600) / 60]


func _act(path: String, payload: Dictionary = {}) -> void:
	var r: Dictionary = await M.api.post(path, payload)
	if r.get("ok", false):
		M.toast("Done!", UI.GOLD)
		M.refresh_profile()
	else:
		M.error_toast(r)
	await M.town.refresh()
	redraw()


func _goal(parent: Node, label: String, have: float, goal: float, color: Color, live_secs: int, live_text: String) -> void:
	if live_secs > 0:
		UI.add_label(parent, "%s: %s" % [live_text, _left(live_secs)], 22, UI.GOLD)
		return
	UI.add_label(parent, "%s  %s / %s" % [label, UI.n(int(have)), UI.n(int(goal))], 20, UI.CREAM)
	UI.add_bar(parent, have / maxf(1.0, goal), color, 18)


func redraw() -> void:
	if body == null:
		return
	UI.clear(body)
	var st: Dictionary = M.town.state
	if st.is_empty():
		UI.add_label(body, "Town Life arrives with the next server update. Until then the townsfolk have nothing to say." if M.town.server_old else "Loading the town...", 22, UI.MUTED, true)
		return
	var brief: Dictionary = st.get("brief", {})
	# the town's shared goals
	var g := UI.add_card(body, "gold")
	UI.add_label(g, "THE TOWN'S GOALS (everyone helps)", 22, UI.GOLD)
	var w: Dictionary = st.get("well", {})
	_goal(g, "Wishing Well", float(w.get("pool", 0)), float(w.get("goal", 60)), UI.TEAL, int(brief.get("wish", 0)), "WISH HOUR, double ore")
	var cr: Dictionary = st.get("crystal", {})
	_goal(g, "Emblem Crystal charge", float(cr.get("charge", 0)), float(cr.get("goal", 400)), UI.TEAL_L, int(brief.get("surge", 0)), "CRYSTAL SURGE, double XP")
	var lp: Dictionary = st.get("lamp", {})
	_goal(g, "Lamp fuel", float(lp.get("fuel", 0)), float(lp.get("goal", 120)), UI.AMBER, int(brief.get("lantern", 0)), "LANTERN NIGHT, double satchels")
	# your buffs
	var buffs: Dictionary = brief.get("buffs", {})
	if not buffs.is_empty() or int(brief.get("tonics", 0)) > 0:
		var b := UI.add_card(body, "teal")
		var names := {"rested": "Well Rested +10% XP", "meal": "Well Fed +15% XP", "second_wind": "Second Wind (one free duel loss)"}
		for k in buffs:
			UI.add_label(b, "%s  %s" % [names.get(k, k), _left(buffs[k])], 20, UI.WHITE)
		if int(brief.get("tonics", 0)) > 0:
			UI.add_label(b, "Tonics: %d (save a mining streak)" % int(brief["tonics"]), 20, UI.WHITE)
	var col: Dictionary = st.get("collect", {})
	# the weekly charter
	var ch: Dictionary = col.get("charter", {})
	if not ch.is_empty():
		var cc := UI.add_card(body, "teal")
		UI.add_label(cc, "TOWN CHARTER  %d/7 this week   Stamps %d/%d" % [int(ch.get("done", 0)), int(ch.get("stamps", 0)), int(ch.get("stamps_goal", 10))], 22, UI.GOLD)
		for gl in ch.get("goals", []):
			var ok: bool = int(gl.get("have", 0)) >= int(gl.get("need", 1))
			UI.add_label(cc, "%s %s  %d/%d" % ["[x]" if ok else "[ ]", str(gl.get("text", "")), int(gl.get("have", 0)), int(gl.get("need", 1))], 18, UI.GREEN if ok else UI.WHITE)
		var can: bool = (int(ch.get("done", 0)) >= 5 and not ch.get("satchel_claimed", false)) or (int(ch.get("done", 0)) >= 7 and not ch.get("stamp_claimed", false))
		if can:
			UI.add_button(cc, "CLAIM CHARTER REWARD", "green").pressed.connect(func(): _act("/town/charter"))
		else:
			UI.add_label(cc, "5 goals = a satchel. All 7 = a stamp. 10 stamps = the Sunburst Torc.", 16, UI.MUTED)
	# skills
	var s := UI.add_card(body)
	UI.add_label(s, "SKILLS   Total level %d" % int(st.get("total_level", 0)), 22, UI.GOLD)
	for sk in st.get("skills", []):
		var row := UI.add_row(s, 8)
		var l := UI.add_label(row, "%s %d" % [str(sk.get("name", "")), int(sk.get("level", 1))], 20, UI.CREAM)
		l.custom_minimum_size.x = 250
		l.size_flags_horizontal = Control.SIZE_SHRINK_BEGIN
		var span := maxf(1.0, float(sk.get("next", 0)) - float(sk.get("floor", 0)))
		var frac := 1.0 if int(sk.get("next", 0)) == 0 else (float(sk.get("xp", 0)) - float(sk.get("floor", 0))) / span
		var bar := UI.add_bar(row, frac, UI.AMBER, 16)
		bar.size_flags_vertical = Control.SIZE_SHRINK_CENTER
		var stars := int(col.get("stars", {}).get(str(sk.get("id", "")), 0))
		if stars > 0:
			l.text += " " + "*".repeat(stars)
		if int(sk.get("level", 1)) >= 30 and stars < 5:
			var sid := str(sk.get("id", ""))
			var rb := UI.add_button(row, "REKINDLE", "void", 44, 16)
			rb.custom_minimum_size.x = 130
			rb.size_flags_horizontal = Control.SIZE_SHRINK_END
			rb.pressed.connect(func(): _act("/town/rekindle", {"skill": sid}))
	# who to see
	var who := UI.add_card(body)
	UI.add_label(who, "WHO TO SEE", 22, UI.GOLD)
	var grid := GridContainer.new()
	grid.columns = 3
	grid.add_theme_constant_override("h_separation", 6)
	grid.add_theme_constant_override("v_separation", 6)
	who.add_child(grid)
	for pair in WHO:
		var key: String = pair[0]
		var bt := UI.add_button(grid, str(pair[1]).to_upper(), "dark", 52, 18)
		bt.pressed.connect(func(): M.go(key if key == "stand" else "npc:" + key))
	# 1.7 the season and the town's projects
	var wv: Dictionary = st.get("world", {})
	var sn: Dictionary = wv.get("season", {})
	if not sn.is_empty():
		var sc := UI.add_card(body, "gold")
		UI.add_label(sc, "%s  -  tier %d/%d  (ends in %d days)" % [str(sn.get("name", "")).to_upper(), int(sn.get("tier", 0)), int(sn.get("tiers", 20)),
			int(sn.get("ends_in", 0)) / 86400], 22, UI.GOLD)
		var per := float(sn.get("per_tier", 400))
		UI.add_bar(sc, (float(sn.get("xp", 0)) - per * float(sn.get("tier", 0))) / per if int(sn.get("tier", 0)) < int(sn.get("tiers", 20)) else 1.0, UI.GOLD, 18)
		UI.add_label(sc, "Every XP in any skill climbs the season. Tier 20 is a cape you can only get this season.", 16, UI.MUTED)
		var unclaimed := 0
		for t in range(1, int(sn.get("tier", 0)) + 1):
			if not t in sn.get("claimed", []):
				unclaimed += 1
		if unclaimed > 0:
			UI.add_button(sc, "CLAIM %d SEASON REWARDS" % unclaimed, "green").pressed.connect(func(): _act("/world/season/claim"))
	var pj := UI.add_card(body)
	UI.add_label(pj, "TOWN PROJECTS (everyone builds)", 22, UI.GOLD)
	for p in wv.get("projects", []):
		var pid := str(p.get("id", ""))
		var row := UI.add_row(pj, 8)
		var l := UI.add_label(row, "%s  %s" % [str(p.get("name", "")), "DONE" if p.get("done", false) else "%d%%" % int(float(p.get("frac", 0)) * 100)], 18,
			UI.GREEN if p.get("done", false) else UI.CREAM)
		l.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		var b := UI.add_button(row, "VIEW", "dark", 44, 16)
		b.custom_minimum_size.x = 110
		b.size_flags_horizontal = Control.SIZE_SHRINK_END
		b.pressed.connect(func(): M.go("proj:" + pid))
	var row2 := UI.add_row(pj, 8)
	UI.add_button(row2, "THE SUNDERED MAP", "void", 48, 16).pressed.connect(func(): M.go("npc:gutch"))
	UI.add_button(row2, "LANTERN ROW", "stone", 48, 16).pressed.connect(func(): M.go("street"))
	# collections at a glance
	var cl := UI.add_card(body)
	UI.add_label(cl, "COLLECTIONS", 22, UI.GOLD)
	UI.add_label(cl, "Curio Book %d/%d   Map pieces %d (scraps %d)   Monster rank %d" % [int(col.get("found", 0)), int(col.get("total", 30)),
		int(col.get("pieces", 0)), int(col.get("scraps", 0)), int(col.get("monster", {}).get("rank", 0))], 18, UI.CREAM)
	var fs: Array = col.get("firsts", [])
	if not fs.is_empty():
		var fc := UI.add_card(body, "stone")
		UI.add_label(fc, "WORLD FIRSTS", 22, UI.GOLD)
		for e in fs:
			UI.add_label(fc, "%s, %s" % [str(e.get("name", "")), str(e.get("label", ""))], 18, UI.CREAM)
	# news
	var f: Array = st.get("feed", [])
	if not f.is_empty():
		var n := UI.add_card(body)
		UI.add_label(n, "TOWN CRIER", 22, UI.GOLD)
		for i in range(mini(8, f.size())):
			UI.add_label(n, "- " + str(f[i].get("text", "")), 18, UI.CREAM)
