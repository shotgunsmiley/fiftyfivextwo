extends VBoxContainer
# LAYOUT (1.3 menu layout): the player decides where things go.
#  - which 4 places sit on the bottom bar, in which order (MENU always stays)
#  - MENU at the left or right end of the bar
#  - the X on the left or right
#  - each menu opens short (the world stays in view) or tall
#  - ore counters in the top bar: behind the ORE button, or always shown
# Saved on this phone with the other settings.

const UI = preload("res://scripts/ui.gd")

var M
var body: VBoxContainer
var pick := 0          # the bar slot being changed
var styles_open := false
var counts := {}       # how many players use each pop-up style


func init(m) -> void:
	M = m
	size_flags_vertical = Control.SIZE_EXPAND_FILL
	UI.add_label(UI.add_row(self, 8), "LAYOUT", 28, UI.GOLD)
	body = UI.add_scroll(self)


func on_open() -> void:
	_draw()
	var r: Dictionary = await M.api.get_json("/prefs/popup")
	if r.get("ok", false):
		counts = r.get("counts", {})
		if styles_open:
			_draw()


func on_close() -> void:
	pass


func _changed() -> void:
	M.play("click")
	M.apply_layout()
	_draw()


func _choice(parent: Node, options: Array, current: String, on_pick: Callable) -> void:
	var row := UI.add_row(parent, 8)
	for o in options:
		var key: String = o[0]
		var b := UI.add_button(row, o[1], "amber" if key == current else "stone", 54, 18)
		b.pressed.connect(func(): on_pick.call(key))


func _draw() -> void:
	UI.clear(body)
	var bar: Array = M.bar_keys()
	# ------------------------------------------------ 1.5 pop-up style
	var ps := UI.add_card(body, "teal")
	UI.add_label(ps, "POP-UP STYLE", 20, UI.GOLD)
	UI.add_label(ps, "How windows open. Now: %s" % M.ps.name_of(M.ps.key()), 17, UI.CREAM)
	var tb := UI.add_button(ps, "HIDE STYLES" if styles_open else "CHOOSE A STYLE", "amber", 54, 18)
	tb.pressed.connect(func():
		styles_open = not styles_open
		M.play("click")
		_draw())
	if styles_open:
		M.ps.picker(ps, counts, func(k):
			M.ps.set_style(k)
			M.play("click")
			M.toast("Windows now open as %s." % M.ps.name_of(k), UI.TEAL_L)
			# reopen this screen so the new style shows straight away
			M.close_panel()
			M.open_panel("layout"))
	# ------------------------------------------------ bottom bar
	var c := UI.add_card(body, "dark")
	UI.add_label(c, "BOTTOM BAR", 20, UI.GOLD)
	UI.add_label(c, "Tap a slot, then pick what goes there. MENU always stays on the bar, and it holds everything else.", 16, UI.MUTED)
	var slots := UI.add_row(c, 6)
	var left := str(M.settings.get("menu_side", "right")) == "left"
	if left:
		UI.add_button(slots, "MENU", "dark", 54, 16).disabled = true
	for i in range(4):
		var ii := i
		var b := UI.add_button(slots, "%d  %s" % [i + 1, M.DEST[bar[i]][1]], "amber" if i == pick else "teal", 54, 16)
		b.pressed.connect(func():
			pick = ii
			M.play("click")
			_draw())
	if not left:
		UI.add_button(slots, "MENU", "dark", 54, 16).disabled = true
	UI.add_label(c, "Slot %d: pick a place" % (pick + 1), 17, UI.AMBER)
	var grid := GridContainer.new()
	grid.columns = 4
	grid.add_theme_constant_override("h_separation", 6)
	grid.add_theme_constant_override("v_separation", 6)
	c.add_child(grid)
	for k in M.DEST_ORDER:
		var key: String = k
		var b := UI.add_button(grid, M.DEST[k][1], "amber" if bar[pick] == k else ("teal" if k in bar else "stone"), 54, 15)
		b.pressed.connect(func():
			var nb: Array = M.bar_keys()
			var was := nb.find(key)
			if was >= 0:
				nb[was] = nb[pick]          # already on the bar: the two swap places
			nb[pick] = key
			M.settings["bar"] = nb
			_changed())
	UI.add_label(c, "Teal = already on the bar (picking it swaps the two).", 15, UI.MUTED)
	# ------------------------------------------------ sides
	var s := UI.add_card(body, "dark")
	UI.add_label(s, "MENU BUTTON", 20, UI.GOLD)
	_choice(s, [["left", "LEFT END"], ["right", "RIGHT END"]], str(M.settings.get("menu_side", "right")), func(k):
		M.settings["menu_side"] = k
		_changed())
	UI.add_label(s, "CLOSE BUTTON (X)", 20, UI.GOLD)
	_choice(s, [["left", "LEFT"], ["right", "RIGHT"]], str(M.settings.get("close_side", "right")), func(k):
		M.settings["close_side"] = k
		_changed())
	UI.add_label(s, "Every menu also closes with a swipe down on its handle, a tap on the game above it, or the phone's back button.", 15, UI.MUTED)
	# ------------------------------------------------ heights
	var h := UI.add_card(body, "dark")
	UI.add_label(h, "MENU HEIGHT", 20, UI.GOLD)
	UI.add_label(h, "Short keeps the town in view above the menu. Tall shows more. You can also drag a menu's handle up or down.", 15, UI.MUTED)
	for p in M.SHEET_PANELS:
		var pk: String = p
		var row := UI.add_row(h, 8)
		UI.add_label(row, M.SHEET_NAMES.get(pk, pk), 18, UI.CREAM)
		var short: bool = M.is_short(pk)
		for o in [[true, "SHORT"], [false, "TALL"]]:
			var want: bool = o[0]
			var b := UI.add_button(row, o[1], "amber" if short == want else "stone", 50, 16)
			b.custom_minimum_size = Vector2(110, 44)
			b.size_flags_horizontal = Control.SIZE_SHRINK_END
			b.pressed.connect(func():
				M.set_sheet(pk, want)
				_changed())
	# ------------------------------------------------ counters
	var t := UI.add_card(body, "dark")
	UI.add_label(t, "ORE COUNTERS IN THE TOP BAR", 20, UI.GOLD)
	_choice(t, [["fold", "BEHIND ORE BUTTON"], ["always", "ALWAYS SHOWN"]], str(M.settings.get("counters", "fold")), func(k):
		M.settings["counters"] = k
		_changed())
	# ------------------------------------------------ reset
	var rb := UI.add_button(body, "RESET TO DEFAULT", "red", 54, 18)
	rb.pressed.connect(func():
		for k in ["bar", "menu_side", "close_side", "sheet", "counters", "popup_style"]:
			M.settings.erase(k)
		M.ps.apply()
		pick = 0
		M.set_sheet("layout", false)
		M.settings.erase("sheet")
		_changed()
		M.toast("Layout back to default.", UI.TEAL_L))
