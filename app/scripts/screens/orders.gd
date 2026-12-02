extends VBoxContainer
# Phase 5 trade loop. ORDERS, not the exchange: a buyer locks Emblems, a miner brings
# the ore, a third person signs the piece onto the buyer. Equipping it files the origin.

const UI = preload("res://scripts/ui.gd")

var M
var tabs := {}
var tab := "board"
var body: VBoxContainer
var recipes := {}
var ids: Array = []
var pick := 0
var reward_box: LineEdit
var list := {}


func init(m) -> void:
	M = m
	size_flags_vertical = Control.SIZE_EXPAND_FILL
	UI.add_title(self, "ORDERS", "Post a piece, bring the ore, or sign it. The reward stays locked until a third person signs.")
	tabs = UI.add_tabs(self, ["board", "museum"], ["BOARD", "MUSEUM"], _set_tab)
	body = UI.add_scroll(self)


func on_open() -> void:
	_set_tab(tab)


func on_close() -> void:
	pass


func _set_tab(t: String) -> void:
	tab = t
	UI.set_tab(tabs, t)
	UI.clear(body)
	UI.add_label(body, "Loading...", 20, UI.MUTED)
	if t == "museum":
		await _museum()
	else:
		await _board()


func _ver(r: Dictionary) -> int:
	return int(r.get("wallet_ver", -1))


func _board() -> void:
	if recipes.is_empty():
		var rec: Dictionary = await M.api.get_json("/recipes")
		if rec.get("ok", false):
			recipes = rec.get("recipes", {})
			ids = recipes.keys()
			ids.sort()
			if ids.find("iron_pickaxe") >= 0:
				pick = ids.find("iron_pickaxe")
	var r: Dictionary = await M.api.get_json("/trade/list")
	if tab != "board":
		return
	UI.clear(body)
	if not r.get("ok", false):
		M.error_toast(r)
		return
	list = r
	_post_card(r)
	var orders: Array = r.get("orders", [])
	if orders.is_empty():
		UI.add_label(body, "No orders yet. Post one, or wait for a neighbour to.", 18, UI.MUTED)
	for o in orders:
		_order_card(o, r)


func _post_card(r: Dictionary) -> void:
	var c := UI.add_card(body, "parch")
	UI.add_label(c, "POST A PIECE", 22, UI.INK)
	UI.add_label(c, "You lock the reward. You do not bring the ore, and you do not sign it.", 16, Color("#5a4a30"))
	if ids.is_empty():
		UI.add_label(c, "The forge list did not load.", 18, UI.RED)
		return
	var rid := str(ids[pick % ids.size()])
	var rec: Dictionary = recipes[rid]
	var piece := UI.add_button(c, "PIECE: %s" % str(rec["name"]), "stone", 52, 18)
	piece.pressed.connect(func():
		pick += 1
		_set_tab("board"))
	var need: Array = []
	for k in rec.get("cost_ore", {}).keys():
		need.append("%s %s" % [UI.n(rec["cost_ore"][k]), UI.ore_name(str(k)).to_lower()])
	UI.add_label(c, "A miner brings " + " + ".join(PackedStringArray(need)) + ".", 16, Color("#5a4a30"))
	reward_box = UI.add_input(c, "Reward Emblems (1-%d)" % int(r.get("reward_max", 500)))
	reward_box.text = str(int(rec.get("cost_emblems", 40)))
	var b := UI.add_button(c, "POST THIS ORDER", "amber", 56, 20)
	b.pressed.connect(func(): _post(rid, int(r.get("wallet_ver", -1))))


func _post(rid: String, ver: int) -> void:
	var reward := int(reward_box.text) if reward_box != null and reward_box.text.is_valid_int() else 0
	var body := {"recipe": rid, "reward": reward}
	if ver >= 0:
		body["expect_ver"] = ver
	var r: Dictionary = await M.api.post("/trade/post", body)
	if r.get("ok", false):
		M.toast("Reward locked. A miner can bring the ore.", UI.GOLD)
		M.play("coin")
		M.refresh_profile()
		_set_tab("board")
	else:
		M.error_toast(r)
		_set_tab("board")


func _order_card(o: Dictionary, r: Dictionary) -> void:
	var c := UI.add_card(body, "gold" if bool(o.get("mine", false)) else "dark")
	var state := str(o.get("state", ""))
	var label: String = str({"open": "NEEDS ORE", "fulfilled": "NEEDS A SIGNATURE", "signed": "READY TO EQUIP"}.get(state, state.to_upper()))
	UI.add_label(c, "%s  -  %s" % [str(o.get("name", "")), label], 22, UI.INK if bool(o.get("mine", false)) else UI.TEAL_L)
	var who := "Posted by %s" % str(o.get("buyer", ""))
	if str(o.get("miner", "")) != "":
		who += "  -  ore from %s" % str(o["miner"])
	if str(o.get("maker", "")) != "":
		who += "  -  signed by %s" % str(o["maker"])
	UI.add_label(c, who, 16, Color("#5a4a30") if bool(o.get("mine", false)) else UI.MUTED)
	UI.add_label(c, "Reward %d Emblems, locked until it is signed." % int(o.get("reward", 0)), 16, Color("#5a4a30") if bool(o.get("mine", false)) else UI.MUTED)
	var bits: Array = []
	var yours: Dictionary = r.get("your_ore", {})
	for k in o.get("need", {}).keys():
		bits.append("%s/%s %s" % [UI.n(yours.get(k, 0)), UI.n(o["need"][k]), UI.ore_name(str(k)).to_lower()])
	if not bits.is_empty():
		UI.add_label(c, "Your ore: " + ", ".join(PackedStringArray(bits)), 16, UI.MUTED)
	if str(o.get("origin", "")) != "":
		UI.add_label(c, str(o["origin"]), 16, UI.GOLD)
	var id := str(o.get("id", ""))
	var ver := _ver(r)
	if bool(o.get("can_fulfill", false)):
		var b := UI.add_button(c, "BRING THE ORE", "teal", 52, 18)
		b.pressed.connect(func(): _act("/trade/fulfill", id, ver, "Ore handed over."))
	if bool(o.get("can_sign", false)):
		var b2 := UI.add_button(c, "SIGN IT", "amber", 52, 18)
		b2.pressed.connect(func(): _act("/trade/sign", id, ver, "Signed. The reward is yours, and the piece waits for the buyer."))
	if bool(o.get("can_equip", false)):
		var b3 := UI.add_button(c, "EQUIP IT", "green", 52, 18)
		b3.pressed.connect(func(): _act("/trade/equip", id, ver, "Equipped. The museum has its origin."))
	if bool(o.get("can_withdraw", false)):
		var b4 := UI.add_button(c, "TAKE THE ORE BACK", "stone", 52, 18)
		b4.pressed.connect(func(): _act("/trade/cancel", id, ver, "Ore returned. The order is open again."))
	if bool(o.get("can_cancel", false)):
		var b5 := UI.add_button(c, "CANCEL ORDER", "red", 52, 18)
		b5.pressed.connect(func(): _act("/trade/cancel", id, ver, "Cancelled. Your Emblems are back."))


func _act(path: String, id: String, ver: int, done: String) -> void:
	var body := {"id": id}
	if ver >= 0:
		body["expect_ver"] = ver
	var r: Dictionary = await M.api.post(path, body)
	if r.get("ok", false):
		M.toast(done, UI.TEAL_L)
		M.play("anvil")
		if r.has("profile"):
			M.apply(r)
		else:
			M.refresh_profile()
		_set_tab(tab)
	else:
		M.error_toast(r)
		_set_tab(tab)


func _museum() -> void:
	var r: Dictionary = await M.api.get_json("/museum")
	if tab != "museum":
		return
	UI.clear(body)
	if not r.get("ok", false):
		M.error_toast(r)
		return
	var rows: Array = r.get("exhibits", [])
	if rows.is_empty():
		UI.add_label(body, "Nothing filed yet. A signed piece is filed when its buyer equips it.", 18, UI.MUTED)
		return
	for ex in rows:
		var c := UI.add_card(body, "stone")
		UI.add_label(c, str(ex.get("item", "Piece")), 22, UI.TEAL_L)
		UI.add_label(c, str(ex.get("origin", "")), 18, UI.GOLD)
		UI.add_label(c, "Reward that was locked: %d Emblems." % int(ex.get("reward", 0)), 16, UI.MUTED)
