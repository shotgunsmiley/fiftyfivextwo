extends RefCounted
# 1.5 POP-UP STYLE: each player picks how windows open (MENU > LAYOUT, or the one-time picker).
# The ten styles come from how other phone games handle lots of windows; "classic" keeps the old sheets.
# main.gd asks this helper where a panel goes and what it looks like; the panels themselves don't change.

const UI = preload("res://scripts/ui.gd")

const STYLES := [
	["classic", "CLASSIC", "The way it was: sheets from the bottom, short or tall."],
	["side", "SIDE TABS", "A rail of tabs on the right; windows dock beside it and the town stays in view."],
	["full", "FULL SCREEN", "Every window takes the whole screen. Nothing peeks through."],
	["sheet", "SNAP SHEET", "One rounded sheet that slides up. Drag the handle for half or full."],
	["talk", "TALK BOX", "People talk to you in a speech box at the bottom, like a story game."],
	["cards", "CARDS", "Windows float as cards. Swipe the top strip sideways to flip between bar places."],
	["centre", "ONE AT A TIME", "One window in the middle, the town dimmed. Messages wait their turn."],
	["drawer", "SIDE DRAWER", "Windows slide in from the right; the town peeks out on the left."],
	["radial", "RADIAL", "MENU opens a ring of places. Windows stay small at the bottom."],
	["inbox", "INBOX", "Story, badges and news wait in an INBOX instead of popping up. One banner at a time."],
	["ledger", "LEDGER", "Windows open like an old leather ledger, edge to edge."],
]
const RAIL := ["life", "city", "forge", "wardrobe", "board", "menu"]
const RAIL_W := 96

var M
var rail: VBoxContainer = null
var dim: ColorRect = null
var inbox_btn: Button = null
var inbox := []           # {title, text, open (Callable or null), t}
var toasts := []          # waiting toasts in ONE AT A TIME


func _init(m) -> void:
	M = m


func key() -> String:
	var k := str(M.settings.get("popup_style", "classic"))
	for s in STYLES:
		if s[0] == k:
			return k
	return "classic"


func name_of(k: String) -> String:
	for s in STYLES:
		if s[0] == k:
			return s[1]
	return k


func inbox_on() -> bool:
	return key() == "inbox"


func set_style(k: String) -> void:
	M.settings["popup_style"] = k
	M.save_settings()
	apply()
	M.api.post("/prefs/popup", {"style": k})


# Called after login and whenever the style changes: rail, inbox button, banners.
func apply() -> void:
	var k := key()
	if rail != null and is_instance_valid(rail):
		rail.queue_free()
	rail = null
	if k == "side" and M.content != null:
		_build_rail()
	if inbox_btn != null and is_instance_valid(inbox_btn):
		inbox_btn.visible = k == "inbox"
		_inbox_label()
	if M.war_banner != null and M.war_banner_label != null:
		M.set_war_banner(M.war_banner_label.text)
	if k != "centre":
		toasts.clear()
	if M.hud.has("level"):
		M.update_hud()


# ---------------------------------------------------------------- panels
func short_override(pname: String) -> int:
	# -1 = use the player's short/tall choice; 1 = short (town stays in view); 0 = tall
	if pname in M.AREA_PANELS:
		return -1
	match key():
		"side", "radial":
			return 1
		"talk":
			return 1 if pname == "npc" else -1
		"full", "cards", "centre", "drawer", "ledger":
			return 0
		"sheet":
			var sh = M.settings.get("sheet", {})
			return 0 if typeof(sh) == TYPE_DICTIONARY and str(sh.get(pname, "short")) == "tall" else 1
	return -1


# Where the top of a short window sits (the game log goes just above it).
func short_top(pname: String) -> float:
	if pname in M.AREA_PANELS:
		return M.SHORT_TOP
	match key():
		"side":
			return 0.40
		"sheet":
			return 0.45
		"talk":
			return 0.46 if pname == "npc" else M.SHORT_TOP
		"radial":
			return 0.52
	return M.SHORT_TOP


func owns_geometry() -> bool:
	return key() != "classic" and key() != "inbox"


func _box(bg: Color, border: Color, w: int, radius: int) -> StyleBoxFlat:
	var sb := StyleBoxFlat.new()
	sb.bg_color = bg
	sb.border_color = border
	sb.set_border_width_all(w)
	sb.set_corner_radius_all(radius)
	sb.content_margin_left = 12
	sb.content_margin_right = 12
	sb.content_margin_top = 48
	sb.content_margin_bottom = 12
	return sb


func _anchors(h: Control, l: float, t: float, r: float, b: float, ol: float, ot: float, orr: float, ob: float) -> void:
	h.anchor_left = l
	h.anchor_top = t
	h.anchor_right = r
	h.anchor_bottom = b
	h.offset_left = ol
	h.offset_top = ot
	h.offset_right = orr
	h.offset_bottom = ob


# Shape and skin of a panel's holder. Area panels (mine, lake, cabin...) keep their own layout.
func frame(h: PanelContainer, pname: String) -> void:
	if pname in M.AREA_PANELS:
		return
	var k := key()
	var short: bool = M.is_short(pname)
	match k:
		"side":
			_anchors(h, 0, short_top(pname), 1, 1, 10, 0, -(RAIL_W + 14), -8)
			h.add_theme_stylebox_override("panel", _box(Color(0.11, 0.12, 0.14, 0.95), UI.AMBER, 4, 16))
		"full":
			_anchors(h, 0, 0, 1, 1, 0, 0, 0, 0)
			h.add_theme_stylebox_override("panel", _box(Color(0.10, 0.11, 0.13, 1.0), UI.AMBER, 2, 0))
		"sheet":
			_anchors(h, 0, short_top(pname) if short else 0.04, 1, 1, 0, 0, 0, 0)
			var sb := _box(Color(0.11, 0.12, 0.14, 0.97), UI.AMBER, 4, 0)
			sb.corner_radius_top_left = 32
			sb.corner_radius_top_right = 32
			sb.border_width_bottom = 0
			h.add_theme_stylebox_override("panel", sb)
		"talk":
			if pname == "npc":
				_anchors(h, 0, short_top(pname), 1, 1, 14, 0, -14, -10)
				var tb := _box(Color(0.12, 0.10, 0.08, 0.97), UI.CREAM, 6, 24)
				tb.shadow_color = Color(0, 0, 0, 0.5)
				tb.shadow_size = 10
				h.add_theme_stylebox_override("panel", tb)
			else:
				_anchors(h, 0, _short_top() if short else 0.04, 1, 1, 0, 0, 0, 0)
				var sb2 := _box(Color(0.11, 0.12, 0.14, 0.97), UI.AMBER, 4, 0)
				sb2.corner_radius_top_left = 32
				sb2.corner_radius_top_right = 32
				h.add_theme_stylebox_override("panel", sb2)
		"cards":
			_anchors(h, 0, 0.05, 1, 0.97, 34, 0, -34, 0)
			var cb := _box(Color(0.13, 0.14, 0.16, 0.98), UI.AMBER, 4, 28)
			cb.shadow_color = Color(0, 0, 0, 0.6)
			cb.shadow_size = 14
			cb.shadow_offset = Vector2(0, 8)
			h.add_theme_stylebox_override("panel", cb)
		"centre":
			_anchors(h, 0, 0.07, 1, 0.93, 40, 0, -40, 0)
			h.add_theme_stylebox_override("panel", _box(Color(0.13, 0.14, 0.16, 1.0), UI.GOLD, 4, 20))
		"drawer":
			_anchors(h, 0.14, 0, 1, 1, 0, 0, 0, 0)
			var db := _box(Color(0.11, 0.12, 0.14, 0.98), UI.AMBER, 0, 0)
			db.border_width_left = 5
			h.add_theme_stylebox_override("panel", db)
		"radial":
			_anchors(h, 0, short_top(pname), 1, 1, 18, 0, -18, -10)
			h.add_theme_stylebox_override("panel", _box(Color(0.11, 0.12, 0.14, 0.96), UI.AMBER, 4, 24))
		"ledger":
			_anchors(h, 0, 0, 1, 1, 6, 4, -6, -4)
			var lb := _box(Color("#2a2015"), Color("#8a6440"), 10, 12)
			lb.content_margin_left = 18
			lb.content_margin_right = 18
			h.add_theme_stylebox_override("panel", lb)


func _short_top() -> float:
	return M.SHORT_TOP


# After the holder is in the tree: backdrop, slide-in.
func after_add(h: PanelContainer, pname: String) -> void:
	_drop_dim()
	if pname in M.AREA_PANELS:
		return
	match key():
		"centre":
			dim = ColorRect.new()
			dim.color = Color(0.03, 0.04, 0.05, 0.82)
			dim.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
			dim.mouse_filter = Control.MOUSE_FILTER_STOP
			dim.gui_input.connect(func(ev):
				if ev is InputEventMouseButton and ev.pressed:
					M.back())
			M.content.add_child(dim)
			M.content.move_child(dim, h.get_index())
			_pop(h)
		"sheet", "talk", "radial", "side":
			_slide(h, Vector2(0, 260))
		"drawer":
			_slide(h, Vector2(520, 0))
		"cards":
			_slide(h, Vector2(0, 60))


func on_close() -> void:
	_drop_dim()


func _drop_dim() -> void:
	if dim != null and is_instance_valid(dim):
		dim.queue_free()
	dim = null


func _slide(h: Control, from: Vector2) -> void:
	await M.get_tree().process_frame
	if not is_instance_valid(h):
		return
	var end := h.position
	h.position = end + from
	h.modulate.a = 0.4
	var tw := h.create_tween().set_parallel(true)
	tw.tween_property(h, "position", end, 0.2).set_trans(Tween.TRANS_QUAD).set_ease(Tween.EASE_OUT)
	tw.tween_property(h, "modulate:a", 1.0, 0.2)


func _pop(h: Control) -> void:
	h.modulate.a = 0.0
	h.create_tween().tween_property(h, "modulate:a", 1.0, 0.15)


# CARDS: a sideways swipe on the top strip flips to the next place on the bottom bar.
func on_swipe(pname: String, dx: float, dy: float) -> bool:
	if key() != "cards" or absf(dx) < 90.0 or absf(dx) < absf(dy) * 1.5:
		return false
	var ring := []
	for k in M.bar_keys():
		if M.SCREENS.has(k) and not k in M.AREA_PANELS:
			ring.append(k)
	for k in ["life", "city", "board", "profile"]:
		if not k in ring:
			ring.append(k)
	var i := ring.find(pname)
	if i < 0:
		return false
	var nxt: String = ring[(i + (1 if dx < 0 else -1) + ring.size()) % ring.size()]
	M.play("click")
	if M.DEST.has(nxt):
		M.nav_to(nxt)
	else:
		M.open_panel(nxt)
	return true


# ---------------------------------------------------------------- overlays (story, results, reports)
func place_overlay(center: Control) -> void:
	match key():
		"talk", "radial", "side", "sheet":
			# down where the thumb is, but never lower than fits: a tall box climbs back up
			var box: Control = center.get_child(0)
			var fit := func():
				if not is_instance_valid(center) or not is_instance_valid(box):
					return
				var h: float = maxf(1.0, M.ui_root.size.y)
				center.anchor_top = clampf(1.0 - (box.size.y + 60.0) / h, 0.0, 0.42)
			box.resized.connect(fit)
			fit.call()
		"drawer":
			center.anchor_left = 0.14


# ---------------------------------------------------------------- toasts
func hold_toast(text: String, color: Color) -> bool:
	if key() != "centre" or M.toast_label == null or not M.toast_label.visible:
		return false
	# the same message twice in a row is only shown once
	if M.toast_label.text == text or (not toasts.is_empty() and toasts[-1][0] == text):
		return true
	if toasts.size() < 6:
		toasts.append([text, color])
	return true


func toasts_waiting() -> bool:
	return key() == "centre" and not toasts.is_empty()


func next_toast() -> void:
	if toasts.is_empty():
		return
	var t = toasts.pop_front()
	M.toast(t[0], t[1])


# ---------------------------------------------------------------- SIDE TABS rail
func _build_rail() -> void:
	rail = VBoxContainer.new()
	rail.name = "StyleRail"
	rail.add_theme_constant_override("separation", 8)
	rail.anchor_left = 1
	rail.anchor_right = 1
	rail.anchor_top = 0.40
	rail.anchor_bottom = 1
	rail.offset_left = -RAIL_W
	rail.offset_right = -6
	rail.offset_top = 0
	rail.offset_bottom = -8
	M.content.add_child(rail)
	for k in RAIL:
		var kk: String = k
		var label: String = "MENU" if kk == "menu" else str(M.DEST.get(kk, ["", kk.to_upper()])[1])
		var b := UI.add_button(rail, label.replace(" ", "\n"), "stone", 70, 14)
		b.custom_minimum_size = Vector2(RAIL_W - 6, 70)
		b.focus_mode = Control.FOCUS_NONE
		b.pressed.connect(func():
			M.play("click")
			if M.current == kk:
				M.back()
			else:
				M.nav_to(kk))
	M.content.move_child(M.toast_label, M.content.get_child_count() - 1)


# ---------------------------------------------------------------- RADIAL: MENU opens a ring of places
func radial_menu() -> void:
	M.close_panel()
	M._close_overlay()
	var shade := ColorRect.new()
	shade.color = Color(0.05, 0.06, 0.08, 0.80)
	shade.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	M.ui_root.add_child(shade)
	M.overlay = shade
	M.overlay_soft = true
	shade.gui_input.connect(func(ev):
		if ev is InputEventMouseButton and ev.pressed:
			M._close_overlay())
	var places := []
	var bar: Array = M.bar_keys()
	for k in M.DEST_ORDER:
		if not k in bar and k != "town" and places.size() < 10:
			places.append(k)
	var sz: Vector2 = M.ui_root.size
	var c := Vector2(sz.x * 0.5, sz.y * 0.5)
	var r := minf(sz.x * 0.36, 260.0)
	for i in places.size():
		var k: String = places[i]
		var a := -PI / 2.0 + TAU * float(i) / float(places.size())
		var b := _round_button(shade, str(M.DEST[k][1]).replace(" ", "\n"), "stone", 118)
		b.position = c + Vector2(cos(a), sin(a)) * r - Vector2(59, 59)
		b.pressed.connect(func():
			M._close_overlay()
			M.play("click")
			M.nav_to(k))
	var all := _round_button(shade, "ALL", "amber", 132)
	all.position = c - Vector2(66, 66)
	all.pressed.connect(func():
		M._close_overlay()
		M.open_panel("menu"))
	M.play("click")


func _round_button(parent: Control, text: String, kind: String, d: int) -> Button:
	var b := Button.new()
	b.text = text
	b.custom_minimum_size = Vector2(d, d)
	b.size = Vector2(d, d)
	b.focus_mode = Control.FOCUS_NONE
	UI.style_button(b, kind)
	for st in ["normal", "hover", "pressed"]:
		var sb = b.get_theme_stylebox(st)
		if sb is StyleBoxFlat:
			var s2: StyleBoxFlat = sb.duplicate()
			s2.set_corner_radius_all(d / 2)
			b.add_theme_stylebox_override(st, s2)
	b.add_theme_font_size_override("font_size", 16)
	parent.add_child(b)
	return b


# ---------------------------------------------------------------- INBOX
func make_inbox_button(row: Control) -> void:
	inbox_btn = UI.add_button(row, "INBOX", "amber", 44, 15)
	inbox_btn.custom_minimum_size = Vector2(96, 44)
	inbox_btn.size_flags_horizontal = Control.SIZE_SHRINK_END
	inbox_btn.visible = inbox_on()
	inbox_btn.pressed.connect(open_inbox)


func _inbox_label() -> void:
	if inbox_btn != null and is_instance_valid(inbox_btn):
		inbox_btn.text = "INBOX %d" % inbox.size() if not inbox.is_empty() else "INBOX"


# Adds a message. open: shows it in full when tapped (else the text is shown).
func inbox_add(title: String, text: String, open = null) -> void:
	inbox.push_front({"title": title, "text": text, "open": open, "t": Time.get_ticks_msec()})
	if inbox.size() > 30:
		inbox.resize(30)
	_inbox_label()
	if inbox_btn != null and is_instance_valid(inbox_btn):
		var tw := inbox_btn.create_tween()
		tw.tween_property(inbox_btn, "modulate", Color(1.4, 1.4, 1.0), 0.15)
		tw.tween_property(inbox_btn, "modulate", Color.WHITE, 0.3)


func open_inbox() -> void:
	M.play("click")
	var v: Control = M._show_overlay()
	M.overlay_soft = true
	var card := UI.add_card(v, "deep")
	UI.add_label(card, "INBOX", 30, UI.GOLD, true)
	if inbox.is_empty():
		UI.add_label(card, "Nothing waiting. Story, badges and news land here instead of popping up.", 18, UI.MUTED, true).autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	for it in inbox:
		var item: Dictionary = it
		var b := UI.add_button(card, str(item["title"]), "stone", 56, 18)
		b.alignment = HORIZONTAL_ALIGNMENT_LEFT
		b.pressed.connect(func(): _open_item(item))
	var row := UI.add_row(card, 8)
	if not inbox.is_empty():
		UI.add_button(row, "CLEAR ALL", "stone", 54, 18).pressed.connect(func():
			inbox.clear()
			_inbox_label()
			M._close_overlay())
	UI.add_button(row, "CLOSE", "amber", 54, 18).pressed.connect(M._close_overlay)


func _open_item(item: Dictionary) -> void:
	inbox.erase(item)
	_inbox_label()
	M._close_overlay()
	if item.get("open") is Callable and (item["open"] as Callable).is_valid():
		(item["open"] as Callable).call()
		return
	var v: Control = M._show_overlay()
	M.overlay_soft = true
	var card := UI.add_card(v, "deep")
	UI.add_label(card, str(item["title"]), 26, UI.GOLD, true).autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	UI.add_label(card, str(item["text"]), 19, UI.CREAM, true).autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	UI.add_button(card, "OK", "amber", 58, 20).pressed.connect(M._close_overlay)


# ---------------------------------------------------------------- the picker (LAYOUT, and once after the update)
func picker(parent: Control, counts: Dictionary, on_pick: Callable, on_preview: Callable = Callable()) -> void:
	var cur := key()
	for s in STYLES:
		var k: String = s[0]
		var card := UI.add_card(parent, "teal" if k == cur else "dark")
		var row := UI.add_row(card, 8)
		var l := UI.add_label(row, s[1], 20, UI.GOLD if k == cur else UI.CREAM)
		l.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		var n := int(counts.get(k, 0))
		if n > 0:
			UI.add_label(row, "%d player%s" % [n, "" if n == 1 else "s"], 14, UI.MUTED)
		UI.add_label(card, s[2], 15, UI.MUTED).autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		var brow := UI.add_row(card, 8)
		if on_preview.is_valid():
			var pv := UI.add_button(brow, "PREVIEW", "teal", 48, 16)
			pv.size_flags_horizontal = Control.SIZE_EXPAND_FILL
			pv.pressed.connect(func(): on_preview.call(k))
		var b := UI.add_button(brow, "IN USE" if k == cur else "USE THIS", "amber" if k != cur else "dark", 48, 16)
		b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		b.disabled = k == cur and not on_preview.is_valid()
		b.pressed.connect(func(): on_pick.call(k))


var _first_counts := {}
var preview_bar: Control = null
const PREVIEW_PANEL := "board"     # the window opened to show a style off


func first_run_prompt() -> void:
	if M.settings.has("popup_style") or M.settings.get("popup_asked", false):
		return
	if M.overlay != null or M.current != "":
		return
	M.settings["popup_asked"] = true
	M.save_settings()
	var r: Dictionary = await M.api.get_json("/prefs/popup")
	if M.overlay != null or M.current != "":
		return
	_first_counts = r.get("counts", {}) if r.get("ok", false) else {}
	_first_picker()


func _first_picker() -> void:
	var v: Control = M._show_overlay()
	M.overlay_soft = true
	var sc := ScrollContainer.new()
	sc.custom_minimum_size = Vector2(620, 900)
	sc.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	v.add_child(sc)
	var inner := VBoxContainer.new()
	inner.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	inner.add_theme_constant_override("separation", 8)
	sc.add_child(inner)
	UI.add_label(inner, "HOW SHOULD WINDOWS OPEN?", 26, UI.GOLD, true)
	UI.add_label(inner, "Tap PREVIEW to try a style on a real window first. You can change it any time in MENU > LAYOUT.", 17, UI.CREAM, true).autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	picker(inner, _first_counts, func(k):
		set_style(k)
		M._close_overlay()
		M.toast("Windows now open as %s." % name_of(k), UI.TEAL_L), preview)


# 1.5.1: try a style before you pick it. The style is used for real (not saved), a sample window
# opens in it, and a bar at the top asks KEEP THIS or BACK TO LIST.
func preview(k: String) -> void:
	M._close_overlay()
	M.close_panel()
	M.settings["popup_style"] = k      # in memory only until KEEP
	apply()
	M.open_panel(PREVIEW_PANEL)
	_preview_bar(k)


func _preview_bar(k: String) -> void:
	_drop_preview_bar()
	var bar := PanelContainer.new()
	bar.add_theme_stylebox_override("panel", _box(Color(0.07, 0.08, 0.1, 0.94), UI.GOLD, 2, 10))
	bar.anchor_left = 0.0
	bar.anchor_right = 1.0
	bar.offset_left = 16
	bar.offset_right = -16
	bar.offset_top = 70
	bar.z_index = 50
	M.ui_root.add_child(bar)
	preview_bar = bar
	var col := VBoxContainer.new()
	col.add_theme_constant_override("separation", 6)
	bar.add_child(col)
	UI.add_label(col, "PREVIEW: %s" % name_of(k), 20, UI.GOLD, true)
	var row := UI.add_row(col, 8)
	var back := UI.add_button(row, "BACK TO LIST", "dark", 52, 16)
	back.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	back.pressed.connect(func():
		_drop_preview_bar()
		M.close_panel()
		M.settings.erase("popup_style")
		apply()
		_first_picker())
	var keep := UI.add_button(row, "KEEP THIS", "amber", 52, 16)
	keep.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	keep.pressed.connect(func():
		_drop_preview_bar()
		M.close_panel()
		set_style(k)
		M.toast("Windows now open as %s." % name_of(k), UI.TEAL_L))


func _drop_preview_bar() -> void:
	if preview_bar != null and is_instance_valid(preview_bar):
		preview_bar.queue_free()
	preview_bar = null
