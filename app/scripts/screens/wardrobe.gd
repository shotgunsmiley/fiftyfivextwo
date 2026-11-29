extends VBoxContainer
# THE WARDROBE (1.3) - wear your cosmetics. Looks only: nothing here changes stats or rewards.
#  OUTFIT  eight slots (head, back, neck, body, waist, hands, feet, pickaxe look). Tap a slot to see
#          what you own for it, tap WEAR. Your adventurer turns slowly above the panel.
#          Wearing all 8 pieces of one themed set lights a glow around you and shows its title.
#  CAPES   commitment capes: one per skill, a tier for every 24 hours of active time (up to 7).
#  Lost Satchels found while mining are opened here.

const UI = preload("res://scripts/ui.gd")
const COS = preload("res://scripts/cosmetics.gd")

var M
var tabs := {}
var tab := "outfit"
var body: VBoxContainer
var head_row: HBoxContainer
var satchel_btn: Button
var data := {}
var slot := "head"
var open_detail := ""
var saved_yaw := 0.0
var spinning := false


func init(m) -> void:
	M = m
	size_flags_vertical = Control.SIZE_EXPAND_FILL
	head_row = UI.add_row(self, 8)
	UI.add_label(head_row, "WARDROBE", 30, UI.GOLD)
	satchel_btn = UI.add_button(head_row, "SATCHEL", "amber", 52, 18)
	satchel_btn.custom_minimum_size = Vector2(250, 52)
	satchel_btn.size_flags_horizontal = Control.SIZE_SHRINK_END
	satchel_btn.pressed.connect(_open_satchel)
	UI.add_space(head_row, 0).custom_minimum_size = Vector2(60, 0)      # room for the X
	tabs = UI.add_tabs(self, ["outfit", "capes"], ["OUTFIT", "COMMITMENT CAPES"], _set_tab)
	body = UI.add_scroll(self)


func on_open() -> void:
	if M.world.hero != null:
		saved_yaw = M.world.hero.rotation.y
	M.world.closeup = true
	spinning = true
	await _load()
	_set_tab(tab)


func on_close() -> void:
	spinning = false
	M.world.closeup = false
	if M.world.hero != null:
		M.world.hero.rotation.y = saved_yaw


func _process(delta: float) -> void:
	if spinning and M != null and M.world.hero != null and is_visible_in_tree():
		M.world.hero.rotation.y += delta * 0.6


func _load() -> void:
	var r: Dictionary = await M.api.get_json("/wardrobe")
	if not r.get("ok", false):
		M.error_toast(r)
		return
	data = r
	satchel_btn.text = "OPEN SATCHEL (%d)" % int(r.get("satchels", 0))
	satchel_btn.disabled = int(r.get("satchels", 0)) < 1
	satchel_btn.visible = true


func _set_tab(t: String) -> void:
	tab = t
	UI.set_tab(tabs, t)
	UI.clear(body)
	if data.is_empty():
		UI.add_label(body, "Opening the wardrobe...", 18, UI.MUTED)
		return
	if t == "capes":
		_capes()
	else:
		_outfit()


func _item(id: String) -> Dictionary:
	for v in data.get("items", []):
		if str(v["id"]) == id:
			return v
	return {}


func _outfit() -> void:
	var worn: Dictionary = data.get("worn", {})
	var fs = data.get("full_set")
	if fs != null and typeof(fs) == TYPE_DICTIONARY:
		var fc := UI.add_card(body, "gold")
		UI.add_label(fc, "FULL SET: %s" % str(fs["name"]), 20, Color(str(fs["glow"])).lightened(0.3))
		UI.add_label(fc, "Your title \"%s\" shows above you and the set glows." % str(fs["title"]), 16, UI.CREAM)
	var grid := GridContainer.new()
	grid.columns = 4
	grid.add_theme_constant_override("h_separation", 6)
	grid.add_theme_constant_override("v_separation", 6)
	body.add_child(grid)
	var names: Dictionary = data.get("slot_names", {})
	for s in data.get("slots", []):
		var sk: String = s
		var w: Dictionary = _item(str(worn.get(sk, "")))
		var b := Button.new()
		b.text = "%s\n%s" % [str(names.get(sk, sk)).to_upper(), _short(str(w.get("name", "-")))]
		b.custom_minimum_size = Vector2(0, 74)
		b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		b.add_theme_font_size_override("font_size", 15)
		b.clip_text = true
		UI.style_button(b, "amber" if sk == slot else ("teal" if not w.is_empty() else "stone"))
		b.pressed.connect(func():
			slot = sk
			M.play("click")
			_set_tab("outfit"))
		grid.add_child(b)
	var mine := (data.get("items", []) as Array).filter(func(v): return str(v["slot"]) == slot)
	mine.sort_custom(func(a, b): return _rank(str(a["rarity"])) > _rank(str(b["rarity"])))
	UI.add_label(body, "%s  -  %d owned" % [str(names.get(slot, slot)).to_upper(), mine.size()], 18, UI.AMBER)
	if mine.is_empty():
		UI.add_label(body, "Nothing for this slot yet. Lost Satchels turn up while you mine, the Tailor by the Exchange sells plain pieces, and the TRADE post has other players' finds.", 17, UI.MUTED)
	for v in mine:
		_item_card(v, str(worn.get(slot, "")) == str(v["id"]))


func _short(t: String) -> String:
	return t if t.length() <= 16 else t.substr(0, 15) + "."


func _rank(r: String) -> int:
	return ["Common", "Fine", "Rare", "Epic", "Mythic"].find(r)


static func swatch(parent: Node, col: Color, size: int = 40) -> ColorRect:
	var c := ColorRect.new()
	c.color = col
	c.custom_minimum_size = Vector2(size, size)
	c.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	parent.add_child(c)
	return c


static func item_lines(card: Node, v: Dictionary, full: bool) -> void:
	var bits := [str(v.get("rarity", "")), str(v.get("finish", ""))]
	if int(v.get("serial", 0)) > 0:
		bits.append("#%d" % int(v["serial"]))
	if bool(v.get("bound", false)):
		bits.append("bound to you")
	UI.add_label(card, "  ".join(PackedStringArray(bits)), 15, UI.MUTED)
	if not full:
		return
	if v.has("set"):
		UI.add_label(card, "Part of %s (%s)" % [str(v["set"]), str(v["theme"])], 16, UI.GOLD)
	var attrs: Array = v.get("attrs", [])
	if not attrs.is_empty():
		UI.add_label(card, "Special: " + ", ".join(PackedStringArray(attrs)), 16, UI.VOID)
	var made := []
	if str(v.get("material", "")) != "":
		made.append(str(v["material"]).capitalize())
	if str(v.get("pattern", "")) not in ["", "solid"]:
		made.append(str(v["pattern"]).capitalize() + " pattern")
	if not made.is_empty():
		UI.add_label(card, ", ".join(PackedStringArray(made)), 15, UI.CREAM)
	if str(v.get("story", "")) != "":
		UI.add_label(card, str(v["story"]) + ".", 15, UI.TEAL_L)


func _item_card(v: Dictionary, worn: bool) -> void:
	var c := UI.add_card(body, "gold" if worn else "dark")
	var row := UI.add_row(c, 8)
	swatch(row, Color(str(v.get("swatch", "#888888"))))
	var nm := UI.add_label(row, str(v["name"]), 19, COS.rarity_color(str(v["rarity"])))
	nm.size_flags_stretch_ratio = 2.0
	var id: String = v["id"]
	var wb := UI.add_button(row, "TAKE OFF" if worn else "WEAR", "stone" if worn else "amber", 50, 17)
	wb.custom_minimum_size = Vector2(124, 50)
	wb.size_flags_horizontal = Control.SIZE_SHRINK_END
	wb.pressed.connect(func(): _wear("" if worn else id))
	item_lines(c, v, open_detail == id)
	var more := UI.add_button(c, "LESS" if open_detail == id else "DETAILS", "dark", 38, 14)
	more.pressed.connect(func():
		open_detail = "" if open_detail == id else id
		_set_tab("outfit"))


func _wear(id: String) -> void:
	var r: Dictionary = await M.api.post("/wardrobe/wear", {"id": id} if id != "" else {"id": "", "slot": slot})
	if not r.get("ok", false):
		M.error_toast(r)
		return
	M.play("click")
	_apply_look(r)
	var keep: int = data.get("satchels", 0)
	data = r
	data["satchels"] = r.get("satchels", keep)
	_set_tab("outfit")
	var fs = r.get("full_set")
	if id != "" and fs != null and typeof(fs) == TYPE_DICTIONARY:
		M.toast("Full set! \"%s\"" % str(fs["title"]), Color(str(fs["glow"])).lightened(0.3))
		M.play("levelup")


func _apply_look(r: Dictionary) -> void:
	if not r.has("look"):
		return
	var a: Dictionary = M.profile.get("appearance", {}).duplicate()
	var lk: Dictionary = r["look"]
	for k in lk.keys():
		a[k] = lk[k]
	M.profile["appearance"] = a
	M.update_hud()


func _open_satchel() -> void:
	satchel_btn.disabled = true
	var r: Dictionary = await M.api.post("/wardrobe/satchel", {})
	if not r.get("ok", false):
		M.error_toast(r)
		satchel_btn.disabled = false
		return
	data = r
	satchel_btn.text = "OPEN SATCHEL (%d)" % int(r.get("satchels", 0))
	satchel_btn.disabled = int(r.get("satchels", 0)) < 1
	M.profile["satchels"] = int(r.get("satchels", 0))
	var found: Array = r.get("found", [])
	var kind := str(r.get("found_kind", "item"))
	M.play("rare")
	if found.is_empty():
		_set_tab(tab)
		return
	slot = str(found[0]["slot"])
	open_detail = str(found[0]["id"])
	tab = "outfit"
	_set_tab("outfit")
	var card := UI.add_card(body, "gold")
	body.move_child(card.get_parent(), 0)
	var head: String = {"set": "A WHOLE THEMED SET!", "kit": "A rare hand-made piece!", "piece": "A piece of a themed set!"}.get(kind, "Inside the satchel:")
	UI.add_label(card, head, 20, UI.GOLD)
	for v in found:
		var row := UI.add_row(card, 8)
		swatch(row, Color(str(v.get("swatch", "#888888"))), 32)
		UI.add_label(row, "%s  (%s)" % [str(v["name"]), str(v["rarity"])], 18, COS.rarity_color(str(v["rarity"])))
	M.toast("Found: %s" % str(found[0]["name"]) if found.size() == 1 else "Found a whole set: %s" % str(found[0].get("set", "")), COS.rarity_color(str(found[0]["rarity"])))


func _capes() -> void:
	UI.add_label(body, "A cape for every skill. Each 24 hours of active time in a skill (only time spent actually doing it) earns the next tier, up to tier 7. Capes are bound to you and can't be traded.", 16, UI.MUTED)
	for c in data.get("commit", []):
		var card := UI.add_card(body, "dark")
		var row := UI.add_row(card, 8)
		swatch(row, Color(str(c.get("colour", "#888888"))), 32)
		var tier := int(c["tier"])
		UI.add_label(row, str(c["name"]).to_upper(), 19, UI.AMBER)
		UI.add_label(row, "Tier %d of %d" % [tier, int(c["max"])] if tier > 0 else "No cape yet", 17, UI.GOLD if tier > 0 else UI.MUTED)
		var hours := float(c["hours"])
		if c.get("next_hours") == null:
			UI.add_label(card, "%s hours. The highest tier: well committed." % str(hours), 15, UI.GREEN)
			UI.add_bar(card, 1.0, UI.GOLD, 12)
		else:
			var nh := float(c["next_hours"])
			UI.add_label(card, "%s of %s hours for tier %d" % [str(hours), str(int(nh)), tier + 1], 15, UI.CREAM)
			UI.add_bar(card, (hours - (nh - 24.0)) / 24.0, UI.TEAL, 12)
