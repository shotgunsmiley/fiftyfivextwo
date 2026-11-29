extends VBoxContainer
# THE TAILOR (1.3) - the clothes shop next to the Ultimate Exchange.
#  OUTFITS  five mannequins wear today's themed sets. Display only: try one on to see it on your
#           adventurer, but sets only come from Lost Satchels and the TRADE post.
#  STOCK    plain Common pieces for Emblems. New stock every day, one of each (first come).
#  STYLES   the hair styles, colours and trims that used to be in the SHOP.
# Emblems spent here are burned. Cosmetics never change how the game plays.

const UI = preload("res://scripts/ui.gd")
const COS = preload("res://scripts/cosmetics.gd")
const WD = preload("res://scripts/screens/wardrobe.gd")

var M
var tabs := {}
var tab := "outfits"
var body: VBoxContainer
var data := {}
var pick := 0
var trying := ""              # "mq<k>" or a stock id while a try-on is shown
var saved_yaw := 0.0
var spinning := false


func init(m) -> void:
	M = m
	size_flags_vertical = Control.SIZE_EXPAND_FILL
	var hr := UI.add_row(self, 8)
	UI.add_label(hr, "THE TAILOR", 30, UI.GOLD)
	UI.add_space(hr, 0).custom_minimum_size = Vector2(60, 0)
	tabs = UI.add_tabs(self, ["outfits", "stock", "styles"], ["OUTFITS", "STOCK", "STYLES"], _set_tab)
	body = UI.add_scroll(self)


func on_open() -> void:
	if M.world.hero != null:
		saved_yaw = M.world.hero.rotation.y
	M.world.closeup = true
	spinning = true
	if M.world.last_mannequin >= 0:
		pick = M.world.last_mannequin
		tab = "outfits"
		M.world.last_mannequin = -1
	trying = ""
	_set_tab(tab)
	await _load()
	_set_tab(tab)
	if tab == "outfits":
		_try_set(pick)


func on_close() -> void:
	spinning = false
	M.world.closeup = false
	_take_off()
	if M.world.hero != null:
		M.world.hero.rotation.y = saved_yaw


func _process(delta: float) -> void:
	if spinning and M != null and M.world.hero != null and is_visible_in_tree():
		M.world.hero.rotation.y += delta * 0.6


func _load() -> void:
	var r: Dictionary = await M.api.get_json("/tailor")
	if not r.get("ok", false):
		M.error_toast(r)
		return
	data = r
	M.world.dress_mannequins(r.get("mannequins", []))


func _set_tab(t: String) -> void:
	tab = t
	UI.set_tab(tabs, t)
	UI.clear(body)
	if data.is_empty():
		UI.add_label(body, "The tailor looks up from the cutting table...", 18, UI.MUTED)
		return
	match t:
		"outfits":
			_outfits()
		"stock":
			_stock()
		_:
			_styles()


# ---------------------------------------------------------------- try-on (shown on your adventurer only)
func _own_wear() -> Array:
	var w = M.profile.get("appearance", {}).get("wear", [])
	return w if typeof(w) == TYPE_ARRAY else []


func _try_set(k: int) -> void:
	var mq: Array = data.get("mannequins", [])
	if k < 0 or k >= mq.size() or M.world.hero == null:
		return
	trying = "mq%d" % k
	M.world.hero.set_wear(mq[k]["pieces"], str(mq[k]["title"]), str(mq[k]["glow"]))


func _try_piece(v: Dictionary) -> void:
	if M.world.hero == null:
		return
	var views := _own_wear().filter(func(w): return str(w.get("slot", "")) != str(v["slot"]))
	views.append(v)
	trying = str(v["id"])
	M.world.hero.set_wear(views)


func _take_off() -> void:
	if trying == "" or M.world.hero == null:
		trying = ""
		return
	trying = ""
	var a: Dictionary = M.profile.get("appearance", {})
	M.world.hero.set_wear(_own_wear(), str(a.get("set_title", "")), str(a.get("set_glow", "")))


# ---------------------------------------------------------------- tabs
func _outfits() -> void:
	UI.add_label(body, "Today's themed sets on the mannequins. Display only: sets come from Lost Satchels while mining, or the TRADE post.", 16, UI.MUTED)
	var mq: Array = data.get("mannequins", [])
	for k in range(mq.size()):
		var st: Dictionary = mq[k]
		var c := UI.add_card(body, "gold" if trying == "mq%d" % k else "dark")
		var row := UI.add_row(c, 8)
		WD.swatch(row, Color(str(st["glow"])), 32)
		UI.add_label(row, str(st["name"]), 19, COS.rarity_color(str(st["rarity"])))
		var kk := k
		var on := trying == "mq%d" % k
		var tb := UI.add_button(row, "TAKE OFF" if on else "TRY ON", "stone" if on else "amber", 50, 17)
		tb.custom_minimum_size = Vector2(130, 50)
		tb.size_flags_horizontal = Control.SIZE_SHRINK_END
		tb.pressed.connect(func():
			M.play("click")
			if on:
				_take_off()
			else:
				pick = kk
				_try_set(kk)
			_set_tab("outfits"))
		UI.add_label(c, "%s  -  %s  -  full-set title \"%s\"" % [str(st["theme"]), str(st["rarity"]), str(st["title"])], 15, UI.MUTED)
		if on:
			var names := []
			for p in st["pieces"]:
				names.append(str(p["name"]).replace(str(st["title"]) + " ", ""))
			UI.add_label(c, ", ".join(PackedStringArray(names)), 15, UI.CREAM)
	UI.add_label(body, "New sets go up every day.", 15, UI.MUTED)


func _stock() -> void:
	UI.add_label(body, "Plain Common pieces, sewn today. One of each - first come, first served. Emblems spent here are burned.", 16, UI.MUTED)
	for v in data.get("stock", []):
		var c := UI.add_card(body, "gold" if trying == str(v["id"]) else "dark")
		var row := UI.add_row(c, 8)
		WD.swatch(row, Color(str(v.get("swatch", "#888888"))), 36)
		UI.add_label(row, "%s\n%s" % [str(v["name"]), str(v["slot_name"])], 17, COS.rarity_color(str(v["rarity"])))
		var vv: Dictionary = v
		var on := trying == str(v["id"])
		var tb := UI.add_button(row, "OFF" if on else "TRY", "stone", 50, 16)
		tb.custom_minimum_size = Vector2(76, 50)
		tb.size_flags_horizontal = Control.SIZE_SHRINK_END
		tb.pressed.connect(func():
			if on:
				_take_off()
			else:
				_try_piece(vv)
			_set_tab("stock"))
		var bb := UI.add_button(row, "SOLD" if v["sold"] else "%s E" % UI.n(v["price"]), "amber", 50, 16)
		bb.custom_minimum_size = Vector2(110, 50)
		bb.size_flags_horizontal = Control.SIZE_SHRINK_END
		bb.disabled = bool(v["sold"]) or float(M.profile.get("balance", 0)) < float(v["price"])
		bb.pressed.connect(func(): _buy(int(vv["k"])))


func _buy(k: int) -> void:
	var r: Dictionary = await M.api.post("/tailor/buy", {"k": k})
	if not r.get("ok", false):
		M.error_toast(r)
		await _load()
		_set_tab("stock")
		return
	M.apply({"balance": r["balance"]})
	M.play("coin")
	M.toast("Sewn and wrapped: %s. Wear it from ME > WARDROBE." % str(r["bought"]["name"]), UI.GOLD)
	await _load()
	_set_tab("stock")


func _styles() -> void:
	UI.add_label(body, "Hair styles, colours and trims. Wear them on ME > LOOK.", 16, UI.MUTED)
	for s in data.get("styles", []):
		var c := UI.add_card(body, "dark")
		var row := UI.add_row(c)
		UI.add_label(row, str(s["name"]), 19, UI.WHITE)
		if s.get("owned", false):
			UI.add_label(row, "OWNED", 17, UI.GREEN)
			continue
		var b := UI.add_button(row, "%s Emblems" % UI.n(s["price"]), "amber", 50, 17)
		b.custom_minimum_size = Vector2(150, 50)
		b.size_flags_horizontal = Control.SIZE_SHRINK_END
		b.disabled = float(M.profile.get("balance", 0)) < float(s["price"])
		var sid: String = s["id"]
		b.pressed.connect(func():
			var r: Dictionary = await M.api.post("/shop/buy", {"item": sid})
			if r.get("ok", false):
				M.profile["cosmetics"] = r["cosmetics"]
				M.apply({"balance": r["balance"]})
				M.play("rare")
				M.toast("Unlocked! Wear it on ME > LOOK.", UI.GOLD)
				await _load()
			else:
				M.error_toast(r)
			_set_tab("styles"))
