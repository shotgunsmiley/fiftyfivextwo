extends VBoxContainer
# FLOWER GAMES - played in the Flower Garden next to the Ultimate Exchange (garden.gd, 1.3).
#  HOT/COLD      plant one seed and call it: red, orange, yellow are hot; blue, purple,
#                pastel are cold. White and black are rare and go to the house.
#  FLOWER POKER  you and the flower host each plant five. Best hand of colours wins:
#                five of a kind > four > full house > three > two pair > pair > bust.
#                The same hand on both sides is a push and your bet comes back.
# Both games are house-banked and provably fair (the same seeds as the Hall of Chance),
# and return 97% over time. Emblems are a for-fun game currency with no cash value.
# This node has no scroll of its own: garden.gd adds it inside its scrolling body. With
# in_world set, the flowers really grow on the garden beds in front of you.

const UI = preload("res://scripts/ui.gd")
const PRESETS := [5, 10, 25, 50, 100]
const ORES := ["coal", "iron", "crystal", "void"]
const FLOWER_COL := {"red": Color("#d23a2e"), "orange": Color("#ee8a24"), "yellow": Color("#f0d23a"), "blue": Color("#3a6ee0"),
	"purple": Color("#8a46c8"), "pastel": Color("#f0a6c8"), "rainbow": Color("#e0507a"), "white": Color("#f6f4ee"), "black": Color("#3a3638")}

# Remembered between visits (Sand Duel builds a fresh node each time the tab opens).
static var tab := "hotcold"
static var bet := 10
static var cur := "emblems"
static var ore_kind := "coal"
static var info := {}

var M
var tabs := {}
var body: VBoxContainer
var busy := false
var in_world := false


func init(m) -> void:
	M = m
	add_theme_constant_override("separation", 10)
	UI.add_label(self, "Flower games. House keeps 3%. No cash value.", 17, UI.MUTED)
	tabs = UI.add_tabs(self, ["hotcold", "poker", "rules"], ["HOT / COLD", "FLOWER POKER", "HOW IT WORKS"], _set_tab)
	for k in tabs.keys():
		tabs[k].add_theme_font_size_override("font_size", 17)
	body = VBoxContainer.new()
	body.add_theme_constant_override("separation", 10)
	add_child(body)
	_set_tab(tab)
	_load_info()


func _load_info() -> void:
	var r: Dictionary = await M.api.get_json("/luck/flowers")
	if r.get("ok", false) and is_inside_tree():
		info = r
		if not busy:
			_set_tab(tab)


func _set_tab(t: String) -> void:
	tab = t
	busy = false
	UI.set_tab(tabs, t)
	UI.clear(body)
	match t:
		"hotcold":
			_render_hotcold()
		"poker":
			_render_poker()
		"rules":
			_render_rules()


func _unit() -> String:
	return "Emblems" if cur == "emblems" else ore_kind


func _have() -> int:
	return int(M.profile.get("balance", 0)) if cur == "emblems" else int(M.profile.get("ore", {}).get(ore_kind, 0))


func _b(extra: Dictionary) -> Dictionary:
	var d := {"bet": bet, "currency": cur, "ore": ore_kind}
	d.merge(extra, true)
	return d


func _apply(r: Dictionary) -> void:
	var x := {}
	if r.has("balance"):
		x["balance"] = r["balance"]
	if r.has("ore_inv"):
		x["ore_inv"] = r["ore_inv"]
	M.apply(x)


func _bet_row(parent: Node) -> void:
	var card := UI.add_card(parent, "deep")
	var crow := UI.add_row(card, 6)
	var eb := UI.add_button(crow, "EMBLEMS", "amber" if cur == "emblems" else "stone", 42, 16)
	var ob := UI.add_button(crow, ("ORE: %s" % ore_kind.to_upper()) if cur == "ore" else "ORE", "amber" if cur == "ore" else "stone", 42, 16)
	eb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	ob.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	eb.pressed.connect(func():
		cur = "emblems"
		_set_tab(tab))
	ob.pressed.connect(func():
		if cur == "ore":
			ore_kind = ORES[(ORES.find(ore_kind) + 1) % ORES.size()]
		cur = "ore"
		_set_tab(tab))
	var row := UI.add_row(card, 6)
	var minus := UI.add_button(row, "-", "stone", 46, 24)
	var amount := UI.add_label(row, "%d %s" % [bet, _unit()], 24, UI.GOLD, true)
	amount.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	var plus := UI.add_button(row, "+", "stone", 46, 24)
	minus.pressed.connect(func():
		bet = maxi(1, bet - (10 if bet > 20 else 1))
		amount.text = "%d %s" % [bet, _unit()])
	plus.pressed.connect(func():
		bet = mini(500, bet + (10 if bet >= 20 else 1))
		amount.text = "%d %s" % [bet, _unit()])
	var pr := UI.add_row(card, 4)
	for p in PRESETS:
		var pb := UI.add_button(pr, str(p), "dark", 38, 16)
		pb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		pb.pressed.connect(func():
			bet = p
			amount.text = "%d %s" % [bet, _unit()])
	UI.add_label(card, "You have %s %s." % [UI.n(_have()), _unit()], 15, UI.MUTED)


# A row of coloured flower chips with names under them.
func _chips(parent: Node, colours: Array, size_px: int = 40) -> HBoxContainer:
	var row := HBoxContainer.new()
	row.alignment = BoxContainer.ALIGNMENT_CENTER
	row.add_theme_constant_override("separation", 8)
	parent.add_child(row)
	for c in colours:
		var v := VBoxContainer.new()
		v.add_theme_constant_override("separation", 2)
		row.add_child(v)
		var sw := Panel.new()
		sw.custom_minimum_size = Vector2(size_px, size_px)
		sw.add_theme_stylebox_override("panel", UI.box(FLOWER_COL.get(str(c), Color.GRAY), UI.OUTLINE, 3))
		v.add_child(sw)
		var l := UI.add_label(v, str(c).capitalize(), 11, UI.CREAM, true)
		l.custom_minimum_size = Vector2(maxi(size_px + 8, 54), 0)
		l.autowrap_mode = TextServer.AUTOWRAP_OFF
	return row


func _result(res: Label, r: Dictionary, push := false) -> void:
	var unit := "Emblems" if str(r.get("currency", "emblems")) == "emblems" else str(r.get("ore", "ore"))
	if push:
		res.text = "PUSH. Same hand - your %s %s come back." % [UI.n(r["payout"]), unit]
		res.add_theme_color_override("font_color", UI.AMBER)
		M.play("chime")
	elif r["win"]:
		res.text = "YOU WIN +%s %s" % [UI.n(r["payout"]), unit]
		res.add_theme_color_override("font_color", UI.GREEN)
		M.play("win")
		M.vibrate(60)
	else:
		res.text = "The house wins this one."
		res.add_theme_color_override("font_color", UI.RED)
		M.play("lose")
	_apply(r)


# A short "the seed is growing" beat before the colour shows.
func _grow(disp: Label) -> void:
	for s in ["Planting.", "Planting..", "Planting..."]:
		disp.text = s
		await get_tree().create_timer(0.25).timeout
		if not is_inside_tree():
			return


# Flower Poker: the five flowers pop up one after another.
func _reveal(box: VBoxContainer, colours: Array) -> void:
	var shown := []
	for c in colours:
		if not is_inside_tree():
			return
		shown.append(c)
		UI.clear(box)
		_chips(box, shown, 30)
		M.play("click", 0.9 + 0.08 * shown.size())
		await get_tree().create_timer(0.22).timeout


# ------------------------------------------------------------------ hot / cold
func _render_hotcold() -> void:
	var card := UI.add_card(body, "dark")
	var mult := float(info.get("hotcold", {}).get("multiplier", 2.02))
	UI.add_label(card, "HOT OR COLD", 24, UI.AMBER)
	UI.add_label(card, "Plant a seed and call it. A right call pays %.2fx. White or black: the house wins." % mult, 16, UI.MUTED)
	_chips(card, ["red", "orange", "yellow"], 26)
	_chips(card, ["blue", "purple", "pastel"], 26)
	var disp := UI.add_label(card, "Pick hot or cold to plant.", 22, UI.WHITE, true)
	var res := UI.add_label(card, "", 22, UI.WHITE, true)
	var row := UI.add_row(card, 8)
	var hb := UI.add_button(row, "HOT", "amber", 64, 28)
	var cb := UI.add_button(row, "COLD", "teal", 64, 28)
	hb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	cb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	hb.pressed.connect(func(): _hotcold("hot", disp, res))
	cb.pressed.connect(func(): _hotcold("cold", disp, res))
	_bet_row(body)


func _hotcold(pick: String, disp: Label, res: Label) -> void:
	if busy:
		return
	busy = true
	res.text = ""
	disp.text = "Planting..."
	disp.add_theme_color_override("font_color", UI.WHITE)
	var r: Dictionary = await M.api.post("/luck/hotcold", _b({"pick": pick}))
	if not r.get("ok", false):
		busy = false
		disp.text = "Pick hot or cold to plant."
		M.error_toast(r)
		return
	M.play("click")
	if in_world:
		await M.world.plant_flowers([str(r["flower"])], [])
	else:
		await _grow(disp)
	if not is_inside_tree():
		return
	var f := str(r["flower"])
	disp.text = "%s - %s" % [f.to_upper(), {"hot": "HOT", "cold": "COLD", "special": "THE HOUSE TAKES IT"}[str(r["kind"])]]
	disp.add_theme_color_override("font_color", FLOWER_COL.get(f, UI.WHITE).lightened(0.15))
	_result(res, r)
	busy = false


# ------------------------------------------------------------------ flower poker
func _render_poker() -> void:
	var card := UI.add_card(body, "dark")
	var fp: Dictionary = info.get("fpoker", {})
	UI.add_label(card, "FLOWER POKER", 24, UI.AMBER)
	UI.add_label(card, "You and the host plant five each. Better hand pays %.2fx. Same hand is a push." % float(fp.get("multiplier", 1.91)), 16, UI.MUTED)
	var you := UI.add_label(card, "YOU", 18, UI.TEAL_L)
	var mine_box := VBoxContainer.new()
	card.add_child(mine_box)
	var host := UI.add_label(card, "HOST", 18, UI.AMBER)
	var house_box := VBoxContainer.new()
	card.add_child(house_box)
	var res := UI.add_label(card, "", 22, UI.WHITE, true)
	var go := UI.add_button(card, "PLANT FIVE", "amber", 64, 28)
	go.pressed.connect(func(): _poker(you, host, mine_box, house_box, res))
	_bet_row(body)


func _poker(you: Label, host: Label, mine_box: VBoxContainer, house_box: VBoxContainer, res: Label) -> void:
	if busy:
		return
	busy = true
	res.text = ""
	UI.clear(mine_box)
	UI.clear(house_box)
	you.text = "YOU"
	host.text = "HOST"
	var r: Dictionary = await M.api.post("/luck/fpoker", _b({}))
	if not r.get("ok", false):
		busy = false
		M.error_toast(r)
		return
	M.play("click")
	if in_world:
		await M.world.plant_flowers(r["mine"], r["house"])
		if not is_inside_tree():
			return
		_chips(mine_box, r["mine"], 30)
		_chips(house_box, r["house"], 30)
	else:
		await _reveal(mine_box, r["mine"])
		await _reveal(house_box, r["house"])
	if not is_inside_tree():
		return
	you.text = "YOU: %s" % str(r["my_hand"]).to_upper()
	host.text = "HOST: %s" % str(r["house_hand"]).to_upper()
	_result(res, r, str(r["result"]) == "push")
	busy = false


# ------------------------------------------------------------------ rules
func _render_rules() -> void:
	var card := UI.add_card(body, "dark")
	var hc: Dictionary = info.get("hotcold", {})
	var fp: Dictionary = info.get("fpoker", {})
	UI.add_label(card, "HOT / COLD", 22, UI.AMBER)
	UI.add_label(card, "Hot: red, orange, yellow (16%% each). Cold: blue, purple, pastel (16%% each). White and black are 2%% each and lose for you. A right call pays %.4fx." % float(hc.get("multiplier", 2.0208)), 16)
	UI.add_label(card, "FLOWER POKER", 22, UI.AMBER)
	UI.add_label(card, "Seven colours, all equally likely: red, orange, yellow, blue, purple, pastel and rainbow. Hands from best: five of a kind, four of a kind, full house, three of a kind, two pair, one pair, bust.", 16)
	var odds: Array = fp.get("hand_odds", [])
	var hands: Array = fp.get("hands", [])
	for i in range(hands.size() - 1, -1, -1):
		UI.add_label(card, "  %s  %.2f%%" % [str(hands[i]), float(odds[i]) * 100.0 if i < odds.size() else 0.0], 15, UI.MUTED)
	UI.add_label(card, "Win chance %.1f%%, push %.1f%%. A win pays %.4fx and a push returns your bet." % [float(fp.get("win_chance", 0.338)) * 100.0, float(fp.get("push_chance", 0.324)) * 100.0, float(fp.get("multiplier", 1.9113))], 16)
	UI.add_label(card, "FAIR PLAY", 22, UI.AMBER)
	UI.add_label(card, "Every flower comes from the same provably fair seeds as the Hall of Chance. Check or rotate your seeds on the Hall's FAIR tab. Both games return 97 percent over time. Emblems are a for-fun game currency with no cash value.", 16)
