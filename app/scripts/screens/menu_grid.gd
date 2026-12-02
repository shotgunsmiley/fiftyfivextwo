extends VBoxContainer
# MENU (1.3 menu layout): every place and screen that is not on the bottom bar, as big tiles.
# What is on the bar is the player's choice (ME > MORE > LAYOUT, or the LAYOUT tile here).

const UI = preload("res://scripts/ui.gd")

var M
var grid: GridContainer


func init(m) -> void:
	M = m
	size_flags_vertical = Control.SIZE_EXPAND_FILL
	var hr := UI.add_row(self, 8)
	UI.add_label(hr, "MENU", 28, UI.GOLD)
	var sc := ScrollContainer.new()
	sc.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	sc.size_flags_vertical = Control.SIZE_EXPAND_FILL
	add_child(sc)
	grid = GridContainer.new()
	grid.columns = 4
	grid.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	grid.add_theme_constant_override("h_separation", 8)
	grid.add_theme_constant_override("v_separation", 8)
	sc.add_child(grid)


func on_open() -> void:
	UI.clear(grid)
	var bar: Array = M.bar_keys()
	for k in M.DEST_ORDER:
		if k in bar:
			continue
		_tile(k)
	_tool("scroll", "DIARY", func(): M.sheets.open_diary())
	_tool("scroll", "GUIDES", func(): M.sheets.open_guides())
	_tool("swords", "WATCH", func(): M.sheets.open_watch())


func on_close() -> void:
	pass


func _tile(key: String) -> void:
	var d: Array = M.DEST[key]
	var p := PanelContainer.new()
	p.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	p.custom_minimum_size = Vector2(0, 100)
	p.add_theme_stylebox_override("panel", UI.box(UI.CREAM, UI.INK, 3))
	grid.add_child(p)
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 4)
	v.alignment = BoxContainer.ALIGNMENT_CENTER
	v.mouse_filter = Control.MOUSE_FILTER_IGNORE
	p.add_child(v)
	var ic := UI.add_icon(v, d[0], 44)
	ic.mouse_filter = Control.MOUSE_FILTER_IGNORE
	ic.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
	var l := UI.add_label(v, d[1], 16, UI.INK, true)
	l.mouse_filter = Control.MOUSE_FILTER_IGNORE
	if key == "forge" and M.forge_badge != null and M.forge_badge.visible:
		l.text = d[1] + " !"
		l.add_theme_color_override("font_color", UI.RED)
	var b := Button.new()
	b.flat = true
	b.focus_mode = Control.FOCUS_NONE
	b.pressed.connect(func():
		M.play("click")
		M.close_panel()
		M.nav_to(key))
	p.add_child(b)


func _tool(icon_name: String, label: String, on_press: Callable) -> void:
	var p := PanelContainer.new()
	p.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	p.custom_minimum_size = Vector2(0, 100)
	p.add_theme_stylebox_override("panel", UI.box(UI.CREAM, UI.INK, 3))
	grid.add_child(p)
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 4)
	v.alignment = BoxContainer.ALIGNMENT_CENTER
	v.mouse_filter = Control.MOUSE_FILTER_IGNORE
	p.add_child(v)
	var ic := UI.add_icon(v, icon_name, 44)
	ic.mouse_filter = Control.MOUSE_FILTER_IGNORE
	ic.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
	var l := UI.add_label(v, label, 16, UI.INK, true)
	l.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var b := Button.new()
	b.flat = true
	b.focus_mode = Control.FOCUS_NONE
	b.pressed.connect(func():
		M.play("click")
		M.close_panel()
		on_press.call())
	p.add_child(b)
