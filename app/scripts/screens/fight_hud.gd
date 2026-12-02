extends VBoxContainer
# 1.7 phase 3: your side of a fight (boss and practice dummy). The server decides everything
# (combat.py); this shows it and sends your reactions.
#   HP and STAMINA bars
#   the monster's tell: SWIPE / SLAM / ROAR with a shrinking bar, DODGE or BRACE inside it
#   EAT: the fish in your pocket is instant; otherwise you rummage in your bag for 2.5 s
#   knocked out: a countdown; other fighters can revive you. Revive buttons for anyone down near you.
#   your recovery bag, if you dropped one

const UI = preload("res://scripts/ui.gd")
const TELL_COL := {"swipe": Color("#ff8a5a"), "slam": Color("#ff4a3a"), "roar": Color("#c49aff")}
const TIP := {"swipe": "DODGE it, or BRACE for half", "slam": "DODGE it!", "roar": "BRACE or lose stamina"}

var M
var f := {}                    # last /fight view
var at_ms := 0                 # when it arrived
var hp_bar: ProgressBar
var st_bar: ProgressBar
var hp_lbl: Label
var st_lbl: Label
var tell_lbl: Label
var tell_bar: ProgressBar
var dodge_btn: Button
var brace_btn: Button
var eat_btn: Button
var ko_lbl: Label
var help_box: HFlowContainer
var bag_btn: Button
var note_lbl: Label
var _asked_i := -1
var _poll_t := 0.0
var _busy := false
var shown_i := -1              # tests read this


# The HUD itself (HP, stamina, the tell) sits above the strike bar; DODGE and BRACE go in the
# strike row so a thumb reaches them; EAT, notes, knockout and revives go in `lower`.
func setup(m, button_row: Control, lower: Control) -> void:
	M = m
	add_theme_constant_override("separation", 4)
	var r1 := UI.add_row(self, 6)
	hp_lbl = UI.add_label(r1, "HP", 15, Color("#7ee07a"))
	hp_lbl.custom_minimum_size = Vector2(76, 0)
	hp_bar = UI.add_bar(r1, 1.0, Color("#4caf50"), 16)
	st_lbl = UI.add_label(r1, "ST", 15, Color("#f0c850"))
	st_lbl.custom_minimum_size = Vector2(70, 0)
	st_bar = UI.add_bar(r1, 1.0, Color("#d8a830"), 16)
	hp_bar.size_flags_stretch_ratio = 1.6
	tell_lbl = UI.add_label(self, "", 22, UI.WHITE, true)
	tell_lbl.custom_minimum_size = Vector2(0, 30)
	tell_bar = UI.add_bar(self, 0.0, Color("#ff4a3a"), 6)
	tell_bar.modulate.a = 0.0
	dodge_btn = UI.add_button(button_row, "DODGE", "teal", 88, 22)
	brace_btn = UI.add_button(button_row, "BRACE", "stone", 88, 22)
	for b in [dodge_btn, brace_btn]:
		b.custom_minimum_size = Vector2(132, 88)
		b.size_flags_horizontal = Control.SIZE_SHRINK_END
	dodge_btn.button_down.connect(func(): _act("dodge"))
	brace_btn.button_down.connect(func(): _act("brace"))
	note_lbl = UI.add_label(lower, "", 16, UI.MUTED, true)
	note_lbl.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	ko_lbl = UI.add_label(lower, "", 20, UI.RED, true)
	ko_lbl.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	help_box = HFlowContainer.new()
	lower.add_child(help_box)
	eat_btn = UI.add_button(lower, "EAT", "amber", 48, 17)
	eat_btn.pressed.connect(_eat)
	bag_btn = UI.add_button(lower, "", "amber", 48, 17)
	bag_btn.pressed.connect(_pick_bag)
	bag_btn.visible = false


func apply(v) -> void:
	if typeof(v) != TYPE_DICTIONARY or not v.has("hp"):
		return
	var old_log: Array = f.get("log", [])
	f = v
	at_ms = Time.get_ticks_msec()
	_render()
	_react(old_log, v.get("log", []))


func refresh() -> void:
	var r: Dictionary = await M.api.get_json("/fight")
	if r.get("ok", false):
		apply(r)


func in_fight() -> bool:
	return f.get("next") != null or f.get("ko") != null


func _render() -> void:
	var hp := int(f.get("hp", 100))
	var hmax := maxi(1, int(f.get("hp_max", 100)))
	hp_bar.value = float(hp) / hmax
	hp_lbl.text = "HP %d" % hp
	eat_btn.visible = hp < hmax or str(f.get("pocket", "")) != ""
	var fill := Color("#4caf50") if hp > hmax * 0.5 else (Color("#e0a030") if hp > hmax * 0.25 else Color("#e04a3a"))
	hp_bar.add_theme_stylebox_override("fill", UI.box(fill, UI.OUTLINE, 2))
	var st := int(f.get("st", 100))
	st_bar.value = float(st) / maxi(1, int(f.get("st_max", 100)))
	st_lbl.text = "ST %d" % st
	var pocket := str(f.get("pocket", ""))
	eat_btn.text = ("EAT %s +%d" % [_short(pocket), int(f.get("pocket_heal", 0))]) if pocket != "" else "EAT (bag)"
	var ko = f.get("ko")
	ko_lbl.visible = ko != null
	dodge_btn.visible = f.get("next") != null
	brace_btn.visible = dodge_btn.visible
	for b in [dodge_btn, brace_btn, eat_btn]:
		b.disabled = ko != null or int(f.get("rummage_ms", 0)) > 0
	for c in help_box.get_children():
		c.queue_free()
	for d in f.get("down_here", []):
		var nm := str(d.get("username", ""))
		var rb := UI.add_button(help_box, "REVIVE " + nm.to_upper(), "teal", 46, 16)
		rb.pressed.connect(func(): _revive(nm))
	var bag = f.get("bag")
	bag_btn.visible = bag != null and typeof(bag) == TYPE_DICTIONARY
	if bag_btn.visible:
		var parts := []
		for k in bag.get("ore", {}):
			parts.append("%d %s" % [int(bag["ore"][k]), UI.ore_name(str(k)).to_lower()])
		bag_btn.text = "PICK UP YOUR BAG (%s) - %d min left" % [", ".join(PackedStringArray(parts)), int(bag.get("left_s", 0)) / 60]


static func _short(fish: String) -> String:
	return fish.split(" ")[-1] if fish.length() > 10 else fish


func _process(delta: float) -> void:
	if M == null or f.is_empty():
		return
	var age := Time.get_ticks_msec() - at_ms
	var ko = f.get("ko")
	if ko != null:
		var left := maxf(0.0, (float(ko.get("left_ms", 0)) - age) / 1000.0)
		ko_lbl.text = "KNOCKED OUT!  %ds  -  another fighter can revive you, or you wake up in town." % int(ceil(left))
		tell_lbl.text = ""
		tell_bar.modulate.a = 0.0
		if left <= 0.0 and _poll_t <= 0.0:
			_poll_t = 1.5
			refresh()
	var nx = f.get("next")
	if nx != null and ko == null:
		var hit_in := float(nx.get("hit_in_ms", 0)) - age
		var tell := float(nx.get("tell_ms", 1000))
		var mv := str(nx.get("move", ""))
		if hit_in <= tell and hit_in > -150.0:
			tell_lbl.text = "%s!  %s" % [str(nx.get("name", "")), TIP.get(mv, "")]
			if nx.get("countered", false):
				tell_lbl.text = "%s - you're ready." % str(nx.get("name", ""))
			tell_lbl.add_theme_color_override("font_color", TELL_COL.get(mv, UI.WHITE))
			tell_bar.modulate.a = 1.0
			tell_bar.value = clampf(hit_in / tell, 0.0, 1.0)
			if shown_i != int(nx.get("i", -1)):
				shown_i = int(nx.get("i", -1))
				M.play("thud", 1.6)
				M.vibrate(8)
		else:
			tell_lbl.text = ""
			tell_bar.modulate.a = 0.0
		if hit_in < -250.0 and _asked_i != int(nx.get("i", -1)):
			_asked_i = int(nx.get("i", -1))
			refresh()
	elif ko == null:
		tell_lbl.text = ""
		tell_bar.modulate.a = 0.0
	var rm := int(f.get("rummage_ms", 0))
	if rm > 0 and age > rm + 100 and _poll_t <= 0.0:
		_poll_t = 1.0
		refresh()
	_poll_t -= delta
	if in_fight() and _poll_t <= -2.5:
		_poll_t = 0.0
		refresh()


# A monster move landed since the last view: show what it did.
func _react(old_log: Array, log: Array) -> void:
	var seen := {}
	for e in old_log:
		seen[JSON.stringify(e)] = true
	for e in log:
		if seen.has(JSON.stringify(e)):
			continue
		if e.has("move"):
			var nm := str(e["move"]).to_upper()
			if int(e.get("dmg", 0)) > 0:
				note_lbl.text = "%s hits you for %d%s" % [nm, int(e["dmg"]), "  (braced)" if str(e.get("counter", "")) == "brace" else ""]
				note_lbl.add_theme_color_override("font_color", UI.RED)
				M.world.hero.stumble()
				M.vibrate(40)
				M.play("thud")
			elif int(e.get("drain", 0)) > 0:
				note_lbl.text = "The ROAR shakes you: -%d stamina" % int(e["drain"])
				note_lbl.add_theme_color_override("font_color", Color("#c49aff"))
			else:
				note_lbl.text = "%s %s!" % ["DODGED the" if str(e.get("counter", "")) == "dodge" else "BRACED for the", nm]
				note_lbl.add_theme_color_override("font_color", UI.TEAL_L)
				M.play("click", 1.3)
			if e.get("breath", false):
				note_lbl.text += "   BORROWED BREATH: you hang on with 1 HP!"
				note_lbl.add_theme_color_override("font_color", UI.GOLD)
			if e.get("ko", false):
				M.play("thud", 0.6)
				M.vibrate(120)
		elif e.has("ate"):
			note_lbl.text = "You eat a %s: +%d HP" % [str(e["ate"]), int(e.get("heal", 0))]
			note_lbl.add_theme_color_override("font_color", Color("#7ee07a"))
		elif e.has("revived_by"):
			note_lbl.text = "%s pulled you back up!" % str(e["revived_by"])
			note_lbl.add_theme_color_override("font_color", UI.GOLD)
		elif e.get("woke", false):
			note_lbl.text = "You wake up in town. Your bag is where you fell."
			note_lbl.add_theme_color_override("font_color", UI.MUTED)


func _act(action: String) -> void:
	if _busy:
		return
	_busy = true
	var r: Dictionary = await M.api.post("/fight/act", {"action": action})
	_busy = false
	if r.get("ok", false):
		apply(r)
		if not r.get("counted", false):
			note_lbl.text = str(r.get("note", ""))
			note_lbl.add_theme_color_override("font_color", UI.MUTED)
	elif str(r.get("error", "")) in ["no_stamina", "too_fast", "already_countered", "not_fighting", "rummaging"]:
		note_lbl.text = str(r.get("message", ""))
		note_lbl.add_theme_color_override("font_color", UI.AMBER)
	else:
		M.error_toast(r)


func _eat() -> void:
	if _busy:
		return
	var body := {"from": "pocket"}
	if str(f.get("pocket", "")) == "":
		var fish := best_fish(M.profile.get("fish", {}))
		if fish == "":
			note_lbl.text = "No fish to eat. Catch some at the Underground Lake."
			return
		body = {"from": "bag", "fish": fish}
	_busy = true
	var r: Dictionary = await M.api.post("/fight/eat", body)
	_busy = false
	if r.get("ok", false):
		if body["from"] == "bag":
			var fd: Dictionary = M.profile.get("fish", {})
			fd[body["fish"]] = maxi(0, int(fd.get(body["fish"], 0)) - 1)
			note_lbl.text = "Rummaging in your bag..."
			note_lbl.add_theme_color_override("font_color", UI.MUTED)
		apply(r)
	else:
		M.error_toast(r)


# The biggest heal you own (fish later in the list heal more).
static func best_fish(have: Dictionary) -> String:
	var order := ["Void Leviathan", "Lantern Eel", "Crystal Carp", "Rock Perch", "Glowgill", "Cave Minnow"]
	for n in order:
		if int(have.get(n, 0)) > 0:
			return n
	return ""


func fill_pocket() -> void:
	var fish := best_fish(M.profile.get("fish", {}))
	if fish == "":
		M.toast("No fish to pack. Catch some at the Underground Lake.", UI.AMBER)
		return
	var r: Dictionary = await M.api.post("/fight/pocket", {"fish": fish})
	if r.get("ok", false):
		var fd: Dictionary = M.profile.get("fish", {})
		fd[fish] = maxi(0, int(fd.get(fish, 0)) - 1)
		apply(r)
		M.toast("%s packed in your pocket: instant +%d HP in a fight." % [fish, int(r.get("pocket_heal", 0))], UI.TEAL_L)
	else:
		M.error_toast(r)


func _revive(nm: String) -> void:
	var r: Dictionary = await M.api.post("/fight/revive", {"username": nm})
	if r.get("ok", false):
		M.toast("You pulled %s back up!" % nm, UI.GOLD)
		refresh()
	else:
		M.error_toast(r)


func _pick_bag() -> void:
	var r: Dictionary = await M.api.post("/fight/bag", {})
	if r.get("ok", false):
		var ore: Dictionary = M.profile.get("ore", {})
		for k in r.get("recovered", {}):
			ore[k] = int(ore.get(k, 0)) + int(r["recovered"][k])
		M.toast("Bag recovered.", UI.TEAL_L)
		apply(r)
	else:
		M.error_toast(r)
