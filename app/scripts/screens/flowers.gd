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
const WUI = preload("res://scripts/screens/wallet_ui.gd")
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
static var fund := "fresh"          # 1.7: which pile pays the stake (fresh unless you choose)
static var confirm_elig := 0
static var stake_all := false       # the ALL preset needs its own confirmation (A07)
static var all_ok := false
static var hist_filter := {}

var M
var tabs := {}
var body: VBoxContainer
var busy := false
var in_world := false
var top: VBoxContainer             # 1.7 wallet strip
var quote_lbl: Label
var last_receipt := {}
var _qgen := 0


func init(m) -> void:
	M = m
	add_theme_constant_override("separation", 10)
	UI.add_label(self, "Flower games. House keeps 3%. Test Emblems, no cash value.", 17, UI.MUTED)
	top = VBoxContainer.new()
	top.add_theme_constant_override("separation", 6)
	add_child(top)
	tabs = UI.add_tabs(self, ["hotcold", "poker", "tables", "rules"], ["HOT / COLD", "FLOWER POKER", "TABLES", "HOW IT WORKS"], _set_tab)
	for k in tabs.keys():
		tabs[k].add_theme_font_size_override("font_size", 17)
	body = VBoxContainer.new()
	body.add_theme_constant_override("separation", 10)
	add_child(body)
	_set_tab(tab)
	_load_info()
	_refresh_wallet()


func _refresh_wallet() -> void:
	if cur != "emblems":
		UI.clear(top)
		return
	var r: Dictionary = await WUI.refresh(M, bet)
	if not is_inside_tree():
		return
	UI.clear(top)
	if not r.get("ok", false):
		# an older server without the 1.7 wallet: the games work as before, without receipts
		if str(r.get("error", "")) != "network":
			UI.add_label(top, "Fresh/eligible wallet and receipts arrive with the next server update.", 14, UI.MUTED, true)
		return
	WUI.strip(top, M, bet, r.get("estimate", {}), _show_history, _finish_session)
	_requote()


func _requote() -> void:
	if quote_lbl == null or not is_instance_valid(quote_lbl):
		return
	if cur != "emblems" or tab == "rules":
		quote_lbl.text = "PRACTICE: demo flowers, nothing is staked." if cur == "practice" else ""
		return
	_qgen += 1
	var g := _qgen
	var game := "fpoker" if tab == "poker" else "hotcold"
	var r: Dictionary = await M.api.get_json("/stakes/quote?game=%s&stake=%d&fund=%s" % [game, bet, fund])
	if g != _qgen or not is_instance_valid(quote_lbl):
		return
	quote_lbl.text = WUI.quote_text(r)


# A sheet that takes over the body (rules card, fund choice, receipts, session totals).
func _sheet() -> VBoxContainer:
	UI.clear(body)
	busy = true
	return body


func _close_sheet() -> void:
	busy = false
	_set_tab(tab)
	_refresh_wallet()


func _show_history() -> void:
	WUI.history(_sheet(), M, hist_filter, _close_sheet)


func _finish_session() -> void:
	WUI.finish(_sheet(), M, _close_sheet)


func _show_rules(then: Callable = Callable()) -> void:
	WUI.lesson(_sheet(), M, func():
		_close_sheet()
		if then.is_valid():
			then.call())


# Before a real stake: the rules card once per rules version, and ALL needs its own yes.
func _gate(go: Callable) -> bool:
	if cur != "emblems":
		return true
	if bool(WUI.wallet_of(M).get("needs_rules", false)):
		_show_rules()
		return false
	if stake_all and not all_ok:
		var card := UI.add_card(_sheet(), "dark")
		UI.add_label(card, "STAKE EVERYTHING?", 24, UI.RED)
		UI.add_label(card, "This stakes all %d of your fresh Emblems on one round. You could lose all %d." % [bet, bet], 18)
		var row := UI.add_row(card, 8)
		var yes := UI.add_button(row, "YES, STAKE %d" % bet, "red", 52, 17)
		var no := UI.add_button(row, "CANCEL", "stone", 52, 17)
		yes.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		no.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		yes.pressed.connect(func():
			all_ok = true
			_close_sheet())
		no.pressed.connect(func():
			stake_all = false
			bet = 10
			_close_sheet())
		return false
	return true


func _fund_choice(r: Dictionary) -> void:
	var w := WUI.wallet_of(M)
	var f := maxi(0, int(w.get("fresh", 0)))
	var e := int(w.get("eligible", 0))
	var need := bet - f
	var card := UI.add_card(_sheet(), "dark")
	UI.add_label(card, "NOT ENOUGH FRESH", 24, UI.AMBER)
	UI.add_label(card, "You have %d fresh and %d eligible. This stake is %d." % [f, e, bet], 18)
	if need <= e:
		var use := UI.add_button(card, "USE %d ELIGIBLE FOR THE REST" % need, "amber", 52, 17)
		use.pressed.connect(func():
			fund = "mixed"
			confirm_elig = need
			_close_sheet()
			M.toast("Next stake: %d fresh + %d eligible." % [f, need], UI.GOLD))
	if f >= 1:
		var low := UI.add_button(card, "LOWER THE STAKE TO %d" % f, "stone", 52, 17)
		low.pressed.connect(func():
			bet = f
			_close_sheet())
	var no := UI.add_button(card, "CANCEL", "stone", 52, 17)
	no.pressed.connect(_close_sheet)


func _action_id() -> String:
	return "%d-%d" % [int(Time.get_unix_time_from_system() * 1000.0), randi() % 1000000]


func _after_stake(r: Dictionary) -> void:
	fund = "fresh"
	confirm_elig = 0
	stake_all = false
	all_ok = false
	WUI.store(M, r)
	last_receipt = r.get("receipt", {})


# A failed stake that the wallet can explain: offer the choice instead of a bare error.
func _stake_error(r: Dictionary) -> bool:
	var e := str(r.get("error", ""))
	if e == "choose_funds" or e == "confirm_eligible":
		fund = "fresh"
		_fund_choice(r)
		return true
	if e == "stale_wallet":
		M.toast(str(r.get("message", "")), UI.AMBER)
		_refresh_wallet()
		return true
	return false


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
		"tables":
			_render_tables()
		"rules":
			_render_rules()


# B29: named tables with four seats, kept on the server. Rounds you play while seated carry the
# table on their receipt; leaving frees the seat and the receipts stay as they were.
func _render_tables() -> void:
	var r: Dictionary = await M.api.get_json("/flowers/tables")
	if tab != "tables" or not r.get("ok", false):
		return
	UI.clear(body)
	UI.add_label(body, "Sit at a table to play next to friends. Rounds you play while seated show the table on the receipt.", 15, UI.MUTED, true)
	var mine = r.get("mine")
	for t in r.get("tables", []):
		var c := UI.add_card(body, "dark")
		var tid := str(t["id"])
		UI.add_label(c, str(t["name"]).to_upper(), 20, UI.AMBER)
		var row := UI.add_row(c, 4)
		var i := 0
		for nm in t["seats"]:
			var seat := i
			var here := typeof(mine) == TYPE_DICTIONARY and str(mine["table"]) == tid and int(mine["seat"]) == seat
			var b := UI.add_button(row, ("YOU" if here else (str(nm) if str(nm) != "" else "SIT")), "teal" if here else ("stone" if str(nm) != "" else "amber"), 44, 14)
			b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
			if str(nm) == "":
				b.pressed.connect(func():
					var s2: Dictionary = await M.api.post("/flowers/table/sit", {"table": tid, "seat": seat})
					if not s2.get("ok", false):
						M.error_toast(s2)
					_set_tab("tables"))
			i += 1
	if typeof(mine) == TYPE_DICTIONARY:
		var lv := UI.add_button(body, "LEAVE MY SEAT", "red", 46, 16)
		lv.pressed.connect(func():
			await M.api.post("/flowers/table/leave", {})
			_set_tab("tables"))


func _unit() -> String:
	return "Emblems" if cur == "emblems" else ("demo" if cur == "practice" else ore_kind)


func _have() -> int:
	return int(M.profile.get("balance", 0)) if cur == "emblems" else int(M.profile.get("ore", {}).get(ore_kind, 0))


func _b(extra: Dictionary) -> Dictionary:
	var d := {"bet": bet, "currency": "emblems" if cur == "practice" else cur, "ore": ore_kind, "action_id": _action_id(), "fund": fund}
	if fund != "fresh":
		d["confirm_eligible"] = confirm_elig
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
	var pb0 := UI.add_button(crow, "PRACTICE", "amber" if cur == "practice" else "stone", 42, 16)
	eb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	ob.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	pb0.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	pb0.pressed.connect(func():
		cur = "practice"
		_set_tab(tab)
		_refresh_wallet())
	eb.pressed.connect(func():
		cur = "emblems"
		_set_tab(tab)
		_refresh_wallet())
	ob.pressed.connect(func():
		if cur == "ore":
			ore_kind = ORES[(ORES.find(ore_kind) + 1) % ORES.size()]
		cur = "ore"
		_set_tab(tab)
		_refresh_wallet())
	var row := UI.add_row(card, 6)
	var minus := UI.add_button(row, "-", "stone", 46, 24)
	var amount := UI.add_label(row, "%d %s" % [bet, _unit()], 24, UI.GOLD, true)
	amount.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	var plus := UI.add_button(row, "+", "stone", 46, 24)
	minus.pressed.connect(func():
		bet = maxi(1, bet - (10 if bet > 20 else 1))
		stake_all = false
		amount.text = "%d %s" % [bet, _unit()]
		_requote())
	plus.pressed.connect(func():
		bet = mini(500, bet + (10 if bet >= 20 else 1))
		stake_all = false
		amount.text = "%d %s" % [bet, _unit()]
		_requote())
	var pr := UI.add_row(card, 4)
	for p in PRESETS:
		var pb := UI.add_button(pr, str(p), "dark", 38, 16)
		pb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		pb.pressed.connect(func():
			bet = p
			stake_all = false
			amount.text = "%d %s" % [bet, _unit()]
			_requote())
	if cur == "emblems":
		var ab := UI.add_button(pr, "ALL", "red", 38, 16)
		ab.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		ab.pressed.connect(func():
			bet = clampi(int(WUI.wallet_of(M).get("fresh", _have())), 1, 500)
			stake_all = true
			all_ok = false
			amount.text = "%d %s (ALL)" % [bet, _unit()]
			_requote())
	if cur == "practice":
		UI.add_label(card, "PRACTICE: demo flowers only. Nothing is staked and nothing is saved.", 15, UI.AMBER)
	elif cur == "ore":
		UI.add_label(card, "You have %s %s." % [UI.n(_have()), _unit()], 15, UI.MUTED)
	quote_lbl = UI.add_label(card, "", 15, UI.CREAM)
	quote_lbl.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_requote()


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
	if bool(r.get("demo", false)):
		res.text += "\n(PRACTICE - nothing staked)"
		return
	_apply(r)
	_after_stake(r)
	if not last_receipt.is_empty():
		WUI.receipt(body, last_receipt)
		_refresh_wallet()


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
	var ho: Dictionary = info.get("hotcold", {})
	var hodds: Dictionary = ho.get("odds", {})
	var special := float(hodds.get("white", 0.0)) + float(hodds.get("black", 0.0))
	var win := 1.0 - special
	UI.add_label(card, WUI.odds_line("hotcold", {"win": win / 2.0, "loss_wrong_side": win / 2.0, "loss_white_black": special, "multiplier": mult}), 15, UI.MUTED, true).autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_bet_row(body)


func _hotcold(pick: String, disp: Label, res: Label) -> void:
	if busy:
		return
	busy = true
	res.text = ""
	disp.text = "Planting..."
	disp.add_theme_color_override("font_color", UI.WHITE)
	if not _gate(func(): pass):
		return
	var r: Dictionary = _demo_hotcold(pick) if cur == "practice" else await M.api.post("/luck/hotcold", _b({"pick": pick}))
	if not r.get("ok", false):
		busy = false
		disp.text = "Pick hot or cold to plant."
		if not _stake_error(r):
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
	disp.text = "%s - %s" % [f.to_upper(), {"hot": "HOT (warm colour)", "cold": "COLD (cool colour)", "special": "WHITE/BLACK: THE HOUSE TAKES IT"}[str(r["kind"])]]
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
	var pw := float(fp.get("win_chance", 0.0))
	UI.add_label(card, WUI.odds_line("fpoker", {"win": pw, "push": fp.get("push_chance", 0.0), "loss": pw, "multiplier": fp.get("multiplier", 0.0)}), 15, UI.MUTED, true).autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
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
	if not _gate(func(): pass):
		return
	var r: Dictionary = _demo_poker() if cur == "practice" else await M.api.post("/luck/fpoker", _b({}))
	if not r.get("ok", false):
		busy = false
		if not _stake_error(r):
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
	var lb := UI.add_button(body, "HOW STAKES WORK (FRESH AND ELIGIBLE)", "amber", 50, 17)
	lb.pressed.connect(func(): _show_rules())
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


# ------------------------------------------------------------------ practice (A44): local demo flowers, no wallet writes
func _demo_hotcold(pick: String) -> Dictionary:
	var x := randf() * 100.0
	var f := "red"
	var acc := 0.0
	for e in [["red", 16], ["orange", 16], ["yellow", 16], ["blue", 16], ["purple", 16], ["pastel", 16], ["white", 2], ["black", 2]]:
		acc += float(e[1])
		if x < acc:
			f = str(e[0])
			break
	var kind := "hot" if f in ["red", "orange", "yellow"] else ("cold" if f in ["blue", "purple", "pastel"] else "special")
	var win := kind == pick
	return {"ok": true, "demo": true, "flower": f, "kind": kind, "win": win, "payout": int(bet * 2.0208) if win else 0, "currency": "emblems"}


func _demo_poker() -> Dictionary:
	var cols := ["red", "orange", "yellow", "blue", "purple", "pastel", "rainbow"]
	var mine := []
	var house := []
	for i in 5:
		mine.append(cols[randi() % 7])
		house.append(cols[randi() % 7])
	var mr := _rank(mine)
	var hr := _rank(house)
	var names := ["Bust", "One pair", "Two pair", "Three of a kind", "Full house", "Four of a kind", "Five of a kind"]
	var result := "win" if mr > hr else ("push" if mr == hr else "lose")
	return {"ok": true, "demo": true, "mine": mine, "house": house, "my_hand": names[mr], "house_hand": names[hr], "result": result,
		"win": result == "win", "payout": int(bet * 1.9113) if result == "win" else (bet if result == "push" else 0), "currency": "emblems"}


func _rank(hand: Array) -> int:
	var counts := {}
	for c in hand:
		counts[c] = int(counts.get(c, 0)) + 1
	var v: Array = counts.values()
	v.sort()
	v.reverse()
	if v[0] == 5:
		return 6
	if v[0] == 4:
		return 5
	if v[0] == 3:
		return 4 if v[1] == 2 else 3
	if v[0] == 2:
		return 2 if v[1] == 2 else 1
	return 0
