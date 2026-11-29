extends VBoxContainer
# 1.5 TOWN LIFE - your skills and the town's shared goals in one place.
# Six skills to level 30 and a Total Level; the Wishing Well, the Emblem Crystal and the lamps,
# which every player online fills together; your buffs; and the Town Crier's news.

const UI = preload("res://scripts/ui.gd")
const WHO := [["hollis", "Town crier"], ["gutch", "Mine foreman"], ["varga", "Daily drill"], ["odo", "Contracts"],
	["bram", "Cook"], ["nettle", "Tonics"], ["ansel", "Lamps"], ["healer", "Healer"], ["vell", "Rival"]]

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
		UI.add_label(body, "Loading the town...", 22, UI.MUTED)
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
		bt.pressed.connect(func(): M.go("npc:" + key))
	# news
	var f: Array = st.get("feed", [])
	if not f.is_empty():
		var n := UI.add_card(body)
		UI.add_label(n, "TOWN CRIER", 22, UI.GOLD)
		for i in range(mini(8, f.size())):
			UI.add_label(n, "- " + str(f[i].get("text", "")), 18, UI.CREAM)
