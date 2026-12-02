extends Node
# fiftyfiveXtwo v5 - app controller.
# Owns the server connection, the 3D world, the HUD (top bar + travel bar),
# and opens the location panels (Mine, Forge, Arena, Gambit Hall, Tavern, Board, Profile).
# Emblems are an in-game balance that can only be mined in game. It cannot be bought or cashed out.

const UI = preload("res://scripts/ui.gd")
const ApiScript = preload("res://scripts/api.gd")
const WorldScript = preload("res://scripts/world.gd")
const NodeScript = preload("res://scripts/node_client.gd")
const LoginScript = preload("res://scripts/screens/login.gd")
const LiveScript = preload("res://scripts/live.gd")
const WarScript = preload("res://scripts/war.gd")
const SCREENS := {
	"mine": preload("res://scripts/screens/mine_panel.gd"),
	"forge": preload("res://scripts/screens/forge.gd"),
	"arena": preload("res://scripts/screens/arena.gd"),
	"hall": preload("res://scripts/screens/hall.gd"),
	"exchange": preload("res://scripts/screens/exchange.gd"),
	"garden": preload("res://scripts/screens/garden.gd"),
	"tavern": preload("res://scripts/screens/tavern.gd"),
	"board": preload("res://scripts/screens/board.gd"),
	"profile": preload("res://scripts/screens/profile.gd"),
	"expedition": preload("res://scripts/screens/expedition.gd"),
	"fishing": preload("res://scripts/screens/fishing.gd"),
	"cabin": preload("res://scripts/screens/cabin.gd"),
	"mod": preload("res://scripts/screens/mod_panel.gd"),
	"city": preload("res://scripts/screens/city.gd"),
	"market": preload("res://scripts/screens/market.gd"),
	"network": preload("res://scripts/screens/network.gd"),
	"boss": preload("res://scripts/screens/boss_panel.gd"),
	"wardrobe": preload("res://scripts/screens/wardrobe.gd"),
	"tailor": preload("res://scripts/screens/tailor.gd"),
	"menu": preload("res://scripts/screens/menu_grid.gd"),
	"layout": preload("res://scripts/screens/layout.gd"),
	"npc": preload("res://scripts/screens/npc.gd"),
	"life": preload("res://scripts/screens/life.gd"),
	"orders": preload("res://scripts/screens/orders.gd"),
}
const TutorialScript = preload("res://scripts/tutorial.gd")
const GuideScript = preload("res://scripts/guide.gd")
const MinimapScript = preload("res://scripts/minimap.gd")
const PixelFont = preload("res://scripts/pixel_font.gd")
const PopupStyle = preload("res://scripts/popup_style.gd")
# 1.3 menu layout. Menus open as sheets from the bottom: short (bottom half, the world stays in view)
# or tall (up to the top bar). These always open short: the areas, and screens that show your adventurer.
const FIXED_SHORT := ["mine", "expedition", "fishing", "cabin", "boss", "garden", "wardrobe", "tailor", "menu"]
# these can be either; the player picks in LAYOUT or by dragging the sheet's handle
const SHEET_PANELS := ["forge", "exchange", "market", "arena", "hall", "tavern", "board", "profile", "network", "layout", "npc", "life", "orders"]
const SHORT_DEFAULT := ["forge", "exchange", "market", "npc"]
const SHEET_NAMES := {"forge": "Forge", "exchange": "Trade post", "market": "Market", "arena": "Sand Duel", "hall": "Gambit Hall",
	"tavern": "Tavern", "board": "Notice Board", "profile": "Profile (ME)", "network": "Emblem Crystal", "layout": "Layout",
	"npc": "Talking to someone", "life": "Town Life", "orders": "Orders"}
const SHORT_TOP := 0.52
# everything the bottom bar or the MENU grid can take you to: key -> [icon, label]
const DEST := {"town": ["house", "TOWN"], "mine": ["pickaxe", "MINE"], "forge": ["anvil", "FORGE"], "arena": ["swords", "DUEL"],
	"hall": ["dice", "HALL"], "exchange": ["coin", "TRADE"], "tavern": ["bubble", "TAVERN"], "board": ["scroll", "BOARD"],
	"garden": ["flower", "GARDEN"], "market": ["stall", "MARKET"], "tailor": ["scissors", "TAILOR"], "wardrobe": ["hanger", "WARDROBE"],
	"network": ["emblem_crystal", "CRYSTAL"], "cabin": ["house", "HOME"], "settings": ["gear", "SETTINGS"], "layout": ["layout", "LAYOUT"],
	"life": ["star", "TOWN LIFE"], "city": ["banner", "CITY WAR"], "orders": ["anvil", "ORDERS"]}
const DEST_ORDER := ["town", "city", "life", "mine", "forge", "orders", "arena", "hall", "exchange", "tavern", "board", "garden", "market", "tailor", "wardrobe",
	"network", "cabin", "settings", "layout"]
const BAR_DEFAULT := ["town", "mine", "exchange", "tavern"]
# Panels that are the whole UI of an area: closing one leaves that area instead of just the panel.
const AREA_PANELS := ["mine", "expedition", "fishing", "cabin", "boss"]
const TIER_PITCH := {1: 0.85, 2: 1.0, 3: 1.25, 4: 0.7}
const BADGE_NAMES := {"founding": "Founding Miner", "first_vein": "First Crack", "veins_100": "Seasoned Miner",
	"veins_1000": "Mountain Mover", "streak_10": "On Fire", "streak_25": "Inferno", "node_1h": "Node Online",
	"node_10h": "Node Veteran", "node_100h": "Backbone", "gem_first": "Glitter", "duel_1": "First Blood",
	"duel_25": "Duelist", "angler": "Angler", "deep_8": "Deep Diver", "deep_15": "Abyss Walker",
	"slay_golem": "Golem Slayer", "slay_wyrm": "Wyrm Slayer", "slay_spider": "Spider Slayer", "slay_wraith": "Wraith Slayer",
	"slay_drake": "Drake Slayer", "monster_hunter": "Monster Hunter", "boss_mvp": "Champion of the Square", "final_blow": "Final Blow"}
const SOUNDS := ["clink", "thud", "coin", "rare", "levelup", "rune0", "rune1", "rune2", "rune3", "buzz", "go",
	"anvil", "click", "flip", "roll", "boom", "win", "lose", "payday", "chime", "horn", "roar", "mhit", "victory", "escape"]
const SETTINGS_PATH := "user://fiftyfivextwo_settings.json"
const SESSION_PATH := "user://fiftyfivextwo_session.json"

var api
var world
var node    # node_client.gd: this phone as a network node
var ui_root: Control
var layout: VBoxContainer
var top_bar: PanelContainer
var content: Control
var nav_bar: PanelContainer
var toast_label: Label
var overlay: Control = null
var hud := {}
var nav_buttons := {}
var profile := {}
var screens := {}
var town = null            # 1.5 living town (scripts/town_life.gd)
var current := ""
var close_btn: Button          # the X in the corner of the open panel
var nav_row: HBoxContainer
var counters_row: HBoxContainer
var counters_btn: Button
var counters_open := false
var exit_armed := 0.0          # seconds left in which a second back press quits
var pending_place := ""
var settings := {"sound": true, "vibrate": true, "server": ""}
var chat_return := ""             # the area panel the chat was opened over
var players := {}
var beat := 0.0
var safe_top := 0.0
var hero_key := ""
var pending_challenge := ""
var pet_key := "-"
var tutorial = null
var guide = null           # 1.7 first-visit choice and route (guide.gd)
var msg_log: VBoxContainer = null     # the game log: last few lines of what just happened
var daily := {}                       # today's forecast, cart, chest, knight target, merchant (from /me)
var forge_badge: Label = null         # the red "!" on FORGE when gear needs repair
var photo := false
const TIPS := [
	"Tip: a strike in the gold is perfect - three in a row make your pick glow.",
	"Tip: the mine cart comes once a day. Check the mine.",
	"Tip: play 5 days in a week to open the weekly chest.",
	"Tip: press and hold anything in the world to examine it.",
	"Tip: beat the Training Knight in a Quickdraw practice for a daily ore purse.",
	"Tip: repairs take ore, and better ore counts.",
	"Tip: rain in town means the fish bite - extra xp at the lake.",
	"Tip: name your pickaxe at the Forge. It deserves it.",
	"Tip: a crew that mines together gets +10% ore.",
	"Tip: the merchant visits at the weekend with a rare dye.",
]
var minimap = null
var last_payday_epoch := -1
var audio    # audio.gd: ambience and music
# 1.4 worlds + live players
var live                      # live.gd
var overlay_soft := false     # the open overlay is a menu that back / CLOSE may shut
var war_ctl                   # war.gd: City War battles
var city_signed := false
var city := {}                # the latest /city answer
var war_banner: PanelContainer = null
var war_banner_label: Label = null
var is_mod := false           # the server lists this account as a moderator (MOD panel)
var mod_target := ""          # the player the MOD panel should open on
var announce_seen := ""
var follow_name := ""         # FOLLOW: the player your adventurer is walking after
var follow_t := 0.0
var friends_t := 0.0
# v5.5 world bosses
var boss := {}                # the latest /boss answer
var boss_at_ms := 0           # when it arrived (the clocks tick locally from here)
var boss_book := {}           # monster -> name, trick, loot
var bestiary := {}            # monster -> kills, fights, best damage, escapes
var boss_log := []
var boss_poll := 2.0
var boss_banner: PanelContainer = null
var alerts = null              # 1.8 arena alerts banner and queue chip (alerts.gd)
var loop_bar = null            # 1.8 session loop: 5-minute run, resume, pinned goal (loop_bar.gd)
var simple_mine := false       # a brand-new miner sees only the coal swing
var hud_held := false          # a full window (the fault) hides the bars under it
var sheets = null              # 1.8 diary, watch and notice sheets (diary.gd)
var award_since := 0.0         # A34: rewards after this server time are itemized at payday
var timing := {}               # A40: how long earning 100 / qualifying 100 took this app session
var boss_banner_label: Label = null
var boss_banner_btn: Button = null
var boss_heard := {}          # "<k>:<what>" -> true, so each warning plays once
var boss_rewards_seen := {}
var boss_banner_t := 0.0
var ps                        # popup_style.gd: how windows open (the player's pick)
var toast_tween: Tween = null


func _ready() -> void:
	get_tree().quit_on_go_back = false
	_load_settings()
	ps = PopupStyle.new(self)
	add_child(preload("res://scripts/touch_scroll.gd").new())   # 1.7: drag anywhere in a window to scroll
	api = ApiScript.new()
	add_child(api)
	if str(settings.get("server", "")) != "":
		api.base_url = str(settings["server"])
	api.session_expired.connect(_on_session_expired)
	preload("res://scripts/cosmetics.gd").api = api
	api.notice.connect(_on_notice)
	node = NodeScript.new()
	node.setup(self)
	add_child(node)
	world = WorldScript.new()
	world.brightness = [1.0, 1.2, 1.4][clampi(int(settings.get("brightness_i", 0)), 0, 2)]
	world.gfx_quality = str(settings.get("gfx", "auto"))
	world.art_style = str(settings.get("art", "paper"))       # 1.7: the paper look is the default
	apply_camera_settings()
	add_child(world)
	world.place_tapped.connect(go)
	world.tapped_away.connect(back)
	world.vein_tapped.connect(_on_vein_tapped)
	world.examined.connect(func(t: String): log_msg(t, UI.TEAL_L))
	world.gfx.auto_lowered.connect(func(): log_msg("Graphics set to LOW for smoother play. Change it in ME > MORE.", UI.MUTED))
	world.photo_tapped.connect(end_photo_mode)
	live = LiveScript.new()
	live.setup(self)
	add_child(live)
	world.hero_moved.connect(live.on_hero_moved)
	world.area_ready.connect(live.on_area)
	world.player_tapped.connect(_on_player_tapped)
	war_ctl = WarScript.new()
	war_ctl.setup(self)
	add_child(war_ctl)
	world.ground_tapped.connect(func(): follow_name = "")
	world.crawler_tapped.connect(_on_crawler_tapped)
	world.area_ready.connect(func(_a): crawler_poll = 0.2)
	live.ticked.connect(_on_live_tick)
	live.welcomed.connect(_on_live_welcome)
	live.refused.connect(_on_live_refused)
	live.state_changed.connect(func(_m): _update_world_badge())
	node.beat.connect(func(_c): world.network_flare())
	town = preload("res://scripts/town_life.gd").new()
	add_child(town)
	town.setup(self)
	audio = preload("res://scripts/audio.gd").new()
	add_child(audio)
	audio.setup(self)
	for s in SOUNDS:
		var p := AudioStreamPlayer.new()
		p.stream = load("res://sounds/%s.wav" % s)
		p.max_polyphony = 4
		add_child(p)
		players[s] = p
	var layer := CanvasLayer.new()
	add_child(layer)
	ui_root = Control.new()
	ui_root.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	ui_root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	ui_root.theme = UI.make_theme()
	layer.add_child(ui_root)
	_compute_safe_area()
	world.show_area("town")
	world.build_hero({}, "starter")
	world.input_enabled = false
	_start()


func _compute_safe_area() -> void:
	var safe := DisplayServer.get_display_safe_area()
	var win := DisplayServer.window_get_size()
	var vis := get_viewport().get_visible_rect().size
	if win.y > 0 and safe.position.y > 0:
		safe_top = float(safe.position.y) * vis.y / float(win.y)
	safe_top = clampf(safe_top, 0.0, 120.0)


# ---------------------------------------------------------------- start / login
func _start() -> void:
	var cover := _show_overlay()
	var box := UI.add_card(cover, "deep")
	UI.add_title(box, "FIFTYFIVEXTWO", "Mine. Forge. Compete.")
	var status := UI.add_label(box, "Connecting to fiftyfiveXtwo...", 22, UI.MUTED, true)
	UI.add_label(box, TIPS[randi() % TIPS.size()], 18, UI.TEAL_L, true).autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	if not settings.get("intro_seen", false):
		_close_overlay()
		audio.hush()
		await world.play_intro()
		settings["intro_seen"] = true
		save_settings()
		audio.set_area("town")
		cover = _show_overlay()
		box = UI.add_card(cover, "deep")
		UI.add_title(box, "FIFTYFIVEXTWO", "Swing the pick. Power the network.")
		status = UI.add_label(box, "Connecting to fiftyfiveXtwo...", 22, UI.MUTED, true)
	var ok: bool = await api.wake(func(t): status.text = t)
	if not ok:
		status.text = "The fiftyfiveXtwo server did not answer. Check your connection."
		var retry := UI.add_button(box, "TRY AGAIN", "teal")
		retry.pressed.connect(func(): _close_overlay(); _start())
		return
	var saved := _read_json(SESSION_PATH)
	if str(saved.get("token", "")) != "":
		api.token = str(saved["token"])
		status.text = "Signing in..."
		var r: Dictionary = await api.get_json("/me")
		if r.get("ok", false):
			_close_overlay()
			enter_game(r["profile"], r)
			return
	_close_overlay()
	_show_login()


func _show_login() -> void:
	var cover := _show_overlay()
	var login = LoginScript.new()
	login.init(self)
	login.logged_in.connect(_on_logged_in)
	cover.add_child(login)


func _on_logged_in(token: String, prof: Dictionary) -> void:
	api.token = token
	_write_json(SESSION_PATH, {"token": token})
	_close_overlay()
	enter_game(prof)


func _on_session_expired() -> void:
	if overlay != null:
		return
	_write_json(SESSION_PATH, {})
	live.stop()
	world.others.clear_all()
	api.token = ""
	node.stop()
	close_panel()
	_set_hud_visible(false)
	world.input_enabled = false
	_show_login()


func logout() -> void:
	await api.post("/auth/logout", {})
	_on_session_expired()


func _show_overlay() -> Control:
	_close_overlay()
	var shade := ColorRect.new()
	shade.color = Color(0.08, 0.09, 0.11, 0.86)
	shade.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	ui_root.add_child(shade)
	overlay = shade
	var center := CenterContainer.new()
	center.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	overlay.add_child(center)
	var v := VBoxContainer.new()
	v.custom_minimum_size = Vector2(620, 0)
	center.add_child(v)
	if ps != null:
		ps.place_overlay(center)
	return v


func _close_overlay() -> void:
	overlay_soft = false
	if overlay != null:
		ui_root.remove_child(overlay)
		overlay.queue_free()
		overlay = null


# ---------------------------------------------------------------- HUD
func enter_game(prof: Dictionary, me: Dictionary = {}) -> void:
	profile = prof
	simple_mine = _brand_new(prof)
	if layout == null:
		_build_hud()
	_set_hud_visible(true)
	update_hud()
	world.input_enabled = true
	go("town")
	api.post("/heartbeat", {})
	node.start_session(str(prof.get("uid", "")))
	_check_staff(me)
	_city_hello()
	var ev: Dictionary = me.get("events", {})
	if ev.has("season"):
		world.set_season(str(ev["season"]))
	for b in me.get("new_badges", []):
		badge_toast(str(b))
	if me.has("daily"):
		_handle_me(me)
	else:
		_fetch_me_extras()
	_fetch_tailor()
	_first_visit(prof)
	if live.world == 0:
		choose_world(true)
	ps.apply()
	# 1.5: ask once how windows should open (not during the tutorial, not over another window)
	get_tree().create_timer(8.0).timeout.connect(func():
		if tutorial == null and (guide == null or guide.dest == ""):
			ps.first_run_prompt())


# 1.7 (A41/A42): a new player picks MINE, DUEL, EXPLORE or Garrick's tour; a picked place gets a
# glowing trail that comes back after any interruption until they get there.
func _brand_new(prof: Dictionary) -> bool:
	if bool(settings.get("coal_swung", false)):
		return false
	if int(prof.get("lifetime_blocks", 0)) > 0:
		return false
	var ore = prof.get("ore", {})
	if typeof(ore) == TYPE_DICTIONARY:
		for k in ore:
			if int(ore[k]) > 0:
				return false
	return true


func _first_visit(prof: Dictionary) -> void:
	if guide == null:
		guide = GuideScript.new()
		guide.setup(self)
		guide.offset_top = 150 + safe_top
		ui_root.add_child(guide)
	var ob = prof.get("onboard")
	if not (ob is Dictionary):
		# an older server without the first question: Garrick's tour as before
		if not prof.get("tutorial", true):
			start_tutorial()
		return
	if not prof.get("tutorial", true):
		if str(ob.get("choice", "")) == "tour":
			start_tutorial()
		elif overlay == null:
			guide.ask()
		return
	var g := str(ob.get("guide", ""))
	if g != "":
		guide.start(g)
	elif guide.dest != "":
		guide.clear()


func start_tutorial() -> void:
	if tutorial != null:
		return
	tutorial = TutorialScript.new()
	tutorial.setup(self)
	tutorial.set_anchors_and_offsets_preset(Control.PRESET_TOP_WIDE)
	tutorial.offset_top = 150 + safe_top
	tutorial.offset_left = 16
	tutorial.offset_right = -16
	tutorial.finished.connect(func(): tutorial = null)
	ui_root.add_child(tutorial)
	tutorial.on_screen(current)


func _set_hud_visible(v: bool) -> void:
	if layout != null:
		layout.visible = v


func _build_hud() -> void:
	layout = VBoxContainer.new()
	layout.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	layout.mouse_filter = Control.MOUSE_FILTER_IGNORE
	layout.add_theme_constant_override("separation", 0)
	ui_root.add_child(layout)
	if alerts == null:
		alerts = preload("res://scripts/alerts.gd").new()
		ui_root.add_child(alerts)
		alerts.setup(self)
		loop_bar = preload("res://scripts/loop_bar.gd").new()
		ui_root.add_child(loop_bar)
		loop_bar.setup(self)
		sheets = preload("res://scripts/diary.gd").new()
		ui_root.add_child(sheets)
		sheets.setup(self)
	UI.add_space(layout, int(safe_top))
	top_bar = PanelContainer.new()
	top_bar.add_theme_stylebox_override("panel", UI.box(Color("#2b2724"), UI.AMBER, 4, 4))
	layout.add_child(top_bar)
	# 1.3: one slim row. The ore counters fold into the ORE button unless LAYOUT says always show them.
	var tv := VBoxContainer.new()
	tv.add_theme_constant_override("separation", 4)
	top_bar.add_child(tv)
	var r1 := UI.add_row(tv, 8)
	UI.add_icon(r1, "coin", 32)
	hud["emblems"] = UI.add_label(r1, "0 Emblems", 24, UI.GOLD)
	hud["emblems"].size_flags_horizontal = Control.SIZE_SHRINK_BEGIN
	hud["emblems"].autowrap_mode = TextServer.AUTOWRAP_OFF
	counters_btn = UI.add_button(r1, "ORE +", "stone", 44, 17)
	counters_btn.custom_minimum_size = Vector2(88, 44)
	counters_btn.size_flags_horizontal = Control.SIZE_SHRINK_BEGIN
	counters_btn.pressed.connect(func():
		play("click")
		counters_open = not counters_open
		_apply_counters())
	hud["level"] = UI.add_label(r1, "", 17, UI.TEAL_L)
	hud["level"].horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	# 1.4: which world you are on and how many are around you; tap to switch worlds
	hud["world"] = UI.add_button(r1, "WORLD", "stone", 44, 16)
	hud["world"].custom_minimum_size = Vector2(84, 44)
	hud["world"].size_flags_horizontal = Control.SIZE_SHRINK_END
	hud["world"].pressed.connect(func(): play("click"); choose_world())
	ps.make_inbox_button(r1)
	var me := UI.add_button(r1, "ME", "teal", 55, 20)
	me.custom_minimum_size = Vector2(84, 44)
	me.size_flags_horizontal = Control.SIZE_SHRINK_END
	me.pressed.connect(func(): open_panel("profile"))
	counters_row = UI.add_row(tv, 6)
	for k in ["coal", "iron", "crystal", "void"]:
		UI.add_icon(counters_row, UI.ORE_ICONS[k], 28)
		hud["ore_" + k] = UI.add_label(counters_row, "0", 22)
	hud["xp"] = UI.add_bar(tv, 0.0, UI.TEAL, 6)
	_apply_counters()
	_build_boss_banner()
	content = Control.new()
	content.size_flags_vertical = Control.SIZE_EXPAND_FILL
	content.mouse_filter = Control.MOUSE_FILTER_IGNORE
	layout.add_child(content)
	toast_label = Label.new()
	toast_label.add_theme_font_size_override("font_size", 24)
	toast_label.add_theme_color_override("font_color", UI.WHITE)
	toast_label.add_theme_stylebox_override("normal", UI.box(Color(0.1, 0.1, 0.12, 0.9), UI.AMBER, 3))
	toast_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	toast_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	toast_label.set_anchors_and_offsets_preset(Control.PRESET_TOP_WIDE)
	toast_label.offset_left = 130         # clear of the X in either corner, in every style
	toast_label.offset_right = -130
	toast_label.offset_top = 14
	toast_label.visible = false
	toast_label.mouse_filter = Control.MOUSE_FILTER_IGNORE
	content.add_child(toast_label)
	_build_world_overlay()
	nav_bar = PanelContainer.new()
	nav_bar.add_theme_stylebox_override("panel", UI.box(Color("#1f2328"), UI.OUTLINE, 4))
	layout.add_child(nav_bar)
	nav_row = HBoxContainer.new()
	nav_row.add_theme_constant_override("separation", 4)
	nav_bar.add_child(nav_row)
	_build_nav()
	UI.add_space(layout, 6)


# ---------------------------------------------------------------- 1.3 layout: bar, MENU, sheets
func bar_keys() -> Array:
	var b = settings.get("bar", [])
	if typeof(b) != TYPE_ARRAY or b.size() != 4:
		return BAR_DEFAULT.duplicate()
	var out := []
	for k in b:
		if not DEST.has(str(k)) or str(k) in out:
			return BAR_DEFAULT.duplicate()
		out.append(str(k))
	return out


func _build_nav() -> void:
	UI.clear(nav_row)
	nav_buttons.clear()
	forge_badge = null
	var keys := bar_keys()
	if str(settings.get("menu_side", "right")) == "left":
		keys.push_front("menu")
	else:
		keys.append("menu")
	for k in keys:
		var d: Array = DEST.get(k, ["menu", "MENU"])
		nav_buttons[k] = _nav_item(nav_row, k, d[0], d[1])
	_mark_nav(current if current != "" else str(world.area))


# Called by the LAYOUT screen after any change.
func apply_layout() -> void:
	save_settings()
	if nav_row == null:
		return
	_build_nav()
	_apply_counters()
	update_hud()
	if close_btn != null and is_instance_valid(close_btn):
		_place_close_button(close_btn)


func _apply_counters() -> void:
	if counters_row == null:
		return
	var always := str(settings.get("counters", "fold")) == "always"
	counters_row.visible = always or counters_open
	counters_btn.visible = not always
	counters_btn.text = "ORE -" if counters_open else "ORE +"


func is_short(pname: String) -> bool:
	if ps != null:
		var o: int = ps.short_override(pname)
		if o != -1:
			return o == 1
	if pname in FIXED_SHORT:
		return true
	if pname in SHEET_PANELS:
		var sh = settings.get("sheet", {})
		var d := "short" if pname in SHORT_DEFAULT else "tall"
		return str(sh.get(pname, d) if typeof(sh) == TYPE_DICTIONARY else d) == "short"
	return false


func set_sheet(pname: String, short: bool) -> void:
	if not pname in SHEET_PANELS:
		return
	var sh = settings.get("sheet", {})
	if typeof(sh) != TYPE_DICTIONARY:
		sh = {}
	sh[pname] = "short" if short else "tall"
	settings["sheet"] = sh
	save_settings()
	if current == pname:
		var screen = screens.get(pname)
		if screen != null and screen.get_parent() != null and screen.get_parent().get_parent() is Control:
			if ps != null and ps.owns_geometry():
				ps.frame(screen.get_parent().get_parent(), pname)
			else:
				screen.get_parent().get_parent().anchor_top = SHORT_TOP if short else 0.0
		_after_sheet_change()


func _after_sheet_change() -> void:
	_place_world_overlay()
	world.low_frame = current != "" and is_short(current)
	world.tap_closes = current != "" and is_short(current) and not current in AREA_PANELS


# Where a bar button or MENU tile takes you.
func nav_to(key: String) -> void:
	match key:
		"menu":
			if current == "menu":
				back()
			elif ps != null and ps.key() == "radial":
				ps.radial_menu()
			else:
				open_panel("menu")
		"wardrobe", "layout":
			open_panel(key)
		"settings":
			if not screens.has("profile"):
				var s = SCREENS["profile"].new()
				s.init(self)
				screens["profile"] = s
			screens["profile"].tab = "settings"
			open_panel("profile")
		_:
			go(key)


func _nav_item(parent: Node, key: String, icon_name: String, label: String) -> PanelContainer:
	var p := PanelContainer.new()
	p.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	p.custom_minimum_size = Vector2(0, 84)
	p.add_theme_stylebox_override("panel", UI.box(UI.PANEL, UI.OUTLINE, 3))
	parent.add_child(p)
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 2)
	v.mouse_filter = Control.MOUSE_FILTER_IGNORE
	p.add_child(v)
	var ic := UI.add_icon(v, icon_name, 40)
	ic.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var l := UI.add_label(v, label, 16, UI.WHITE, true)
	l.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var b := Button.new()
	b.flat = true
	b.add_theme_stylebox_override("focus", StyleBoxEmpty.new())
	b.pressed.connect(func():
		play("click")
		# tapping the lit button again closes what it opened
		if (current == key or (key == "settings" and current == "profile")) and key != "town":
			back()
		else:
			nav_to(key))
	p.add_child(b)
	return p


func _mark_nav(active: String) -> void:
	for k in nav_buttons.keys():
		var p: PanelContainer = nav_buttons[k]
		p.add_theme_stylebox_override("panel", UI.box(Color("#5a4618") if k == active else UI.PANEL, UI.AMBER if k == active else UI.OUTLINE, 3))


func update_hud() -> void:
	if hud.is_empty():
		return
	hud["emblems"].text = "%s Emblems" % UI.n(profile.get("balance", 0))
	_apply_counters()
	var ore: Dictionary = profile.get("ore", {})
	for k in ["coal", "iron", "crystal", "void"]:
		hud["ore_" + k].text = UI.n(ore.get(k, 0))
	var shown := str(profile.get("shown_title", ""))
	hud["level"].text = "Lv %s %s" % [UI.n(profile.get("level", 1)), shown if shown != "" else str(profile.get("title", ""))]
	if ps != null and ps.inbox_on():
		hud["level"].text = "Lv %s" % UI.n(profile.get("level", 1))     # room for the INBOX button
	var xs := float(profile.get("xp_level_start", 0))
	var xn := float(profile.get("xp_next", 25))
	hud["xp"].value = clampf((float(profile.get("xp", 0)) - xs) / maxf(1.0, xn - xs), 0.0, 1.0)
	var gear: Dictionary = profile.get("gear", {})
	var pick := "starter"
	if gear.has("pickaxe") and not gear["pickaxe"].get("broken", false):
		pick = str(gear["pickaxe"]["tier"])
	var look: Dictionary = profile.get("appearance", {}).duplicate()
	look["crew_color"] = int(profile.get("crew_color", -1))
	var key := str(look) + pick
	if key != hero_key:
		hero_key = key
		world.build_hero(look, pick)
	world.pick_nick = str(gear.get("pickaxe", {}).get("nick", "")) if gear.has("pickaxe") else ""
	# repair reminder on the FORGE button
	var worn := false
	for slot in gear.keys():
		var g: Dictionary = gear[slot]
		if float(g.get("dur", 1)) < 0.2 * float(g.get("max_dur", 1)):
			worn = true
	if forge_badge == null and not nav_buttons.is_empty():
		forge_badge = Label.new()
		forge_badge.text = "!"
		forge_badge.add_theme_font_size_override("font_size", 30)
		forge_badge.add_theme_color_override("font_color", UI.RED)
		forge_badge.add_theme_color_override("font_outline_color", Color.BLACK)
		forge_badge.add_theme_constant_override("outline_size", 6)
		forge_badge.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
		forge_badge.vertical_alignment = VERTICAL_ALIGNMENT_TOP
		forge_badge.mouse_filter = Control.MOUSE_FILTER_IGNORE
		nav_buttons.get("forge", nav_buttons.get("menu")).add_child(forge_badge)
	if forge_badge:
		forge_badge.visible = worn
	var pk := str(profile.get("pet", ""))
	if pk != pet_key:
		pet_key = pk
		world.set_pet(pk)


# Merge a server reply into the cached profile.
func apply(r: Dictionary) -> void:
	if r.has("profile"):
		profile = r["profile"]
	if r.has("balance"):
		profile["balance"] = r["balance"]
	if r.has("ore_inv"):
		profile["ore"] = r["ore_inv"]
	if r.has("xp"):
		profile["xp"] = r["xp"]
	if r.has("level"):
		profile["level"] = r["level"]
	if r.has("title"):
		profile["title"] = r["title"]
	if r.has("gear"):
		profile["gear"] = r["gear"]
	if r.has("trial") and typeof(r["trial"]) == TYPE_DICTIONARY:
		var was: bool = profile.get("trial", {}).get("gated", false)
		profile["trial"] = r["trial"]
		if r["trial"].get("gated", false) and not was:
			toast("Level %d trial: prove your swing to go higher. Your XP is saved." % int(r["trial"].get("gate", 10)), UI.GOLD)
	update_hud()


# v1.3 wardrobe news that can come back from any action (a satchel while mining, a commitment cape)
func _on_notice(r: Dictionary) -> void:
	if town != null:
		town.on_reply(r)
	if r.has("satchel"):
		profile["satchels"] = int(r["satchel"])
		toast("A Lost Satchel! Open it in ME > WARDROBE.", UI.GOLD)
		log_msg("You found a Lost Satchel in the rubble.", UI.GOLD)
		play("rare")
	if r.has("commit_up"):
		var cu: Dictionary = r["commit_up"]
		toast("You earned the %s!" % str(cu.get("name", "Commitment Cape")), UI.GOLD)
		log_msg("New commitment cape: %s. Wear it from the Wardrobe." % str(cu.get("name", "")), UI.GOLD)
		play("levelup")


# 1.3: dress the Tailor's mannequins in today's sets
func _fetch_tailor() -> void:
	var r: Dictionary = await api.get_json("/tailor")
	if r.get("ok", false):
		world.dress_mannequins(r.get("mannequins", []))


func refresh_profile() -> void:
	var r: Dictionary = await api.get_json("/me")
	if r.get("ok", false):
		profile = r["profile"]
		update_hud()
		is_mod = r.get("mod", false) == true
		_show_announce(r.get("announce"))


# ---------------------------------------------------------------- travel + panels
const LOOP_PLACES := ["mine", "fishing", "arena", "forge", "garden", "expedition", "market", "exchange", "cabin"]


func go(place: String) -> void:
	if place == "orders":
		open_panel("orders")
		return
	if place in LOOP_PLACES and api != null and api.token != "":
		api.post("/loop/where", {"place": place})     # A39 resume, A38 repeat visits
	if place == "boss":
		open_boss()
		return
	if place.begins_with("npc:") or place.begins_with("proj:") or place in ["well", "bench", "stand", "street"]:
		pending_place = place
		if world.area != "town" and not town.has_here(place) and not place.begins_with("proj:") and place != "street":
			close_panel()
			world.show_area("town")
			await get_tree().create_timer(0.4).timeout
		town.go(place)
		return
	if place == "life":
		pending_place = place
		open_panel("life")
		return
	# chat from anywhere: the tavern chat opens where you stand, no walk to the tavern
	if place == "tavern":
		pending_place = place
		_mark_nav(place)
		chat_return = current if current in AREA_PANELS else ""
		open_panel("tavern")
		return
	pending_place = place
	_mark_nav(place)
	if place == "town":
		close_panel()
		audio.set_area("boss" if str(boss.get("state", "")) == "live" else "town")
		_fetch_leaders()
		if world.area != "town":
			world.show_area("town")
		else:
			world.walk_to(world.spot_for_place("town"), "town")
		return
	if place == "mine":
		if world.area != "mine":
			close_panel()
			world.show_area("mine")
		open_panel("mine")
		audio.set_area("mine")
		return
	if place == "cabin":
		close_panel()
		world.show_area("cabin")
		audio.set_area("cabin")
		open_panel("cabin")
		return
	audio.set_area({"arena": "arena", "tavern": "tavern"}.get(place, "town"))
	close_panel()
	if world.area != "town":
		world.show_area("town")
	await world.walk_to(world.spot_for_place(place), place)
	if pending_place == place:
		open_panel(place)


func _on_vein_tapped(tier: int) -> void:
	if world.area == "hollow":
		return
	if current != "mine":
		open_panel("mine")
	screens["mine"].select_tier(tier)


func open_panel(pname: String) -> void:
	if not SCREENS.has(pname):
		return
	if current != "" and current != pname:
		close_panel()
	if not screens.has(pname):
		var s = SCREENS[pname].new()
		s.init(self)
		screens[pname] = s
	var screen = screens[pname]
	if screen.get_parent() == null:
		var holder := PanelContainer.new()
		holder.name = "Holder"
		holder.add_theme_stylebox_override("panel", UI.box(UI.CREAM if pname == "mine" else Color(0.11, 0.12, 0.14, 0.94), UI.INK if pname == "mine" else UI.AMBER, 4, 0))
		holder.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
		holder.offset_left = 10
		holder.offset_right = -10
		holder.offset_top = 8
		holder.offset_bottom = -8
		holder.grow_vertical = Control.GROW_DIRECTION_END
		holder.clip_contents = true
		if is_short(pname):
			holder.anchor_top = SHORT_TOP
		var sheet := not pname in AREA_PANELS
		if sheet:
			# room for the grab handle and the X above the screen's own title
			var sb: StyleBox = holder.get_theme_stylebox("panel")
			sb.content_margin_top = 48
		if ps != null:
			ps.frame(holder, pname)
		content.add_child(holder)
		# the screen fills a plain Control so the close button can sit over its top-right corner
		var inner := Control.new()
		inner.name = "Inner"
		holder.add_child(inner)
		inner.add_child(screen)
		screen.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
		# area panels (mine, lake, cabin...) are the whole UI of a place: TOWN or back leaves them
		if sheet:
			inner.add_child(_make_grab(pname))
			close_btn = _make_close_button()
			inner.add_child(close_btn)
		content.move_child(toast_label, content.get_child_count() - 1)
		if ps != null:
			ps.after_add(holder, pname)
	current = pname
	_place_world_overlay()
	_after_sheet_change()
	node.set_active(pname == "mine" or pname == "expedition")
	tutorial_event("open_" + pname)
	if guide != null:
		guide.on_open(pname)
	_mark_nav("settings" if pname == "profile" and screen.tab == "settings" else pname)
	live.set_busy(pname)
	if not pname in ["menu", "layout"]:
		follow_name = ""
	screen.on_open()


func close_panel() -> void:
	if current == "":
		return
	var screen = screens.get(current)
	current = ""
	live.set_busy("")
	world.low_frame = false
	world.tap_closes = false
	node.set_active(false)
	if tutorial != null and is_instance_valid(tutorial):
		tutorial.on_screen("")
	_place_world_overlay()
	if screen != null:
		screen.on_close()
		var inner = screen.get_parent()
		if inner != null:
			inner.remove_child(screen)
			var holder = inner.get_parent()
			if holder != null and holder.get_parent() == content:
				content.remove_child(holder)
				holder.queue_free()
	close_btn = null
	if ps != null:
		ps.on_close()
	if screen != null and screen == screens.get("tavern") and chat_return != "":
		call_deferred("_chat_back")


# closing the chat puts back the mine or lake panel you opened it over
func _chat_back() -> void:
	var back := chat_return
	chat_return = ""
	if current == "" and back != "" and (world.area == back or (back == "fishing" and world.area == "lake")):
		open_panel(back)


func _make_close_button() -> Button:
	var b := Button.new()
	b.name = "Close"
	b.text = "X"
	b.tooltip_text = "Close"
	b.custom_minimum_size = Vector2(64, 44)
	b.add_theme_font_size_override("font_size", 26)
	UI.style_button(b, "stone")
	_place_close_button(b)
	b.focus_mode = Control.FOCUS_NONE
	b.pressed.connect(func():
		play("click")
		back())
	return b


# The X sits in the strip above the screen, on the side the player picked in LAYOUT.
func _place_close_button(b: Button) -> void:
	var left := str(settings.get("close_side", "right")) == "left"
	b.set_anchors_preset(Control.PRESET_TOP_LEFT if left else Control.PRESET_TOP_RIGHT)
	b.offset_left = 0 if left else -64
	b.offset_right = 64 if left else 0
	b.offset_top = -46
	b.offset_bottom = -2


# The handle strip at the top of a sheet: drag up for tall, down for short or to close; tap to switch.
func _make_grab(pname: String) -> Control:
	var g := Control.new()
	g.name = "Grab"
	g.set_anchors_preset(Control.PRESET_TOP_WIDE)
	g.offset_left = 0
	g.offset_right = 0
	g.offset_top = -48
	g.offset_bottom = 0
	g.mouse_filter = Control.MOUSE_FILTER_STOP
	var pill := ColorRect.new()
	pill.color = Color("#8a8378")
	pill.mouse_filter = Control.MOUSE_FILTER_IGNORE
	pill.set_anchors_preset(Control.PRESET_CENTER_TOP)
	pill.offset_left = -44
	pill.offset_right = 44
	pill.offset_top = 16
	pill.offset_bottom = 24
	g.add_child(pill)
	var y0 := [0.0, 0.0]
	g.gui_input.connect(func(ev):
		if ev is InputEventMouseButton and ev.button_index == MOUSE_BUTTON_LEFT:
			if ev.pressed:
				y0[0] = ev.global_position.y
				y0[1] = ev.global_position.x
			else:
				if ps != null and ps.on_swipe(pname, ev.global_position.x - y0[1], ev.global_position.y - y0[0]):
					return
				_on_grab_release(pname, ev.global_position.y - y0[0]))
	return g


func _on_grab_release(pname: String, dy: float) -> void:
	if current != pname:
		return
	var adjustable := pname in SHEET_PANELS
	var short := is_short(pname)
	if absf(dy) < 14.0:
		if adjustable:
			play("click")
			set_sheet(pname, not short)
	elif dy < -40.0:
		if adjustable and short:
			play("click")
			set_sheet(pname, false)
	elif dy > 40.0:
		if adjustable and not short:
			play("click")
			set_sheet(pname, true)
		else:
			back()


func _panel_blocks_close() -> bool:
	var screen = screens.get(current)
	return screen != null and screen.has_method("blocks_close") and screen.blocks_close()


# One "back" for everything: the X on a panel, tapping the lit menu button again, and the
# Android back button all come here.
func back() -> void:
	if overlay != null:
		if overlay_soft:
			_close_overlay()
		return
	if current != "" and _panel_blocks_close():
		toast("Finish this round first.", UI.AMBER)
		return
	if current == "boss":
		go("town")
		return
	if current != "" and not current in AREA_PANELS:
		close_panel()
		_mark_nav(world.area)
		if world.area == "town":
			audio.set_area("boss" if str(boss.get("state", "")) == "live" else "town")
		return
	if world.area in ["expedition", "lake"]:
		go("mine")
	elif world.area != "town":
		go("town")
	elif current != "":
		close_panel()
		_mark_nav("town")
	elif exit_armed > 0.0:
		get_tree().quit()
	else:
		exit_armed = 2.0
		toast("Press back again to leave the game.", UI.CREAM)


func _notification(what: int) -> void:
	if what == NOTIFICATION_WM_GO_BACK_REQUEST:
		back()


# ---------------------------------------------------------------- feedback
func toast(text: String, color: Color = UI.WHITE) -> void:
	if toast_label == null:
		return
	if ps != null and ps.hold_toast(text, color):
		return
	toast_label.text = text
	toast_label.add_theme_color_override("font_color", color)
	toast_label.visible = true
	toast_label.modulate.a = 1.0
	# one fade at a time: an older toast's fade must not hide this one early
	if toast_tween != null and toast_tween.is_valid():
		toast_tween.kill()
	var tw := create_tween()
	toast_tween = tw
	tw.tween_interval(1.4 if ps != null and ps.toasts_waiting() else 2.4)
	tw.tween_property(toast_label, "modulate:a", 0.0, 0.5)
	tw.tween_callback(func():
		toast_label.visible = false
		if ps != null:
			ps.next_toast())


# ---------------------------------------------------------------- game log + minimap
func _build_world_overlay() -> void:
	msg_log = VBoxContainer.new()
	msg_log.mouse_filter = Control.MOUSE_FILTER_IGNORE
	msg_log.alignment = BoxContainer.ALIGNMENT_END
	msg_log.add_theme_constant_override("separation", 2)
	msg_log.grow_vertical = Control.GROW_DIRECTION_BEGIN
	content.add_child(msg_log)
	minimap = MinimapScript.new()
	minimap.setup(self)
	minimap.anchor_left = 1.0
	minimap.anchor_right = 1.0
	minimap.offset_left = -minimap.custom_minimum_size.x - 12
	minimap.offset_right = -12
	minimap.offset_top = 12
	minimap.offset_bottom = 12 + minimap.custom_minimum_size.y
	content.add_child(minimap)
	_place_world_overlay()


# The log sits just above whatever covers the bottom of the world view.
func _place_world_overlay() -> void:
	if msg_log == null:
		return
	var low := current != "" and is_short(current)
	var full := current != "" and not low
	msg_log.visible = not full
	minimap.visible = not full and world.area != "cabin"
	var y := SHORT_TOP if low else 1.0
	if low and ps != null:
		y = ps.short_top(current)          # the log sits just above the window, whatever the style
	msg_log.anchor_left = 0.0
	msg_log.anchor_right = 0.78
	msg_log.anchor_top = y
	msg_log.anchor_bottom = y
	msg_log.offset_left = 14
	msg_log.offset_right = 0
	msg_log.offset_bottom = -2 if low else -10
	msg_log.offset_top = msg_log.offset_bottom - 4 * 30


func log_msg(text: String, color: Color = UI.WHITE) -> void:
	if msg_log == null:
		return
	var l := Label.new()
	l.text = text
	l.add_theme_font_override("font", PixelFont.font())
	l.add_theme_font_size_override("font_size", PixelFont.SIZE * 2)
	l.add_theme_color_override("font_color", color)
	l.add_theme_color_override("font_outline_color", Color(0, 0, 0, 0.95))
	l.add_theme_constant_override("outline_size", 6)
	l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	l.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
	l.mouse_filter = Control.MOUSE_FILTER_IGNORE
	msg_log.add_child(l)
	while msg_log.get_child_count() > 4:
		var old := msg_log.get_child(0)
		msg_log.remove_child(old)
		old.queue_free()
	var tw := l.create_tween()
	tw.tween_interval(7.0)
	tw.tween_property(l, "modulate:a", 0.0, 1.2)
	tw.tween_callback(l.queue_free)


func _fetch_leaders() -> void:
	var r: Dictionary = await api.get_json("/leaderboard")
	if r.get("ok", false):
		var names := []
		for row in r.get("top", []):
			if typeof(row) == TYPE_DICTIONARY:
				names.append(str(row.get("username", row.get("name", "?"))))
		world.set_leaders(names)


# ---------------------------------------------------------------- daily info, inbox, "while you were away"
func _fetch_me_extras() -> void:
	var r: Dictionary = await api.get_json("/me")
	if r.get("ok", false):
		profile = r["profile"]
		update_hud()
		_handle_me(r)


func _handle_me(r: Dictionary) -> void:
	if r.has("daily"):
		daily = r["daily"]
		world.set_rain(bool(daily.get("forecast", {}).get("rain", false)))
		world.set_merchant(bool(daily.get("merchant", {}).get("here", false)))
	var away = r.get("away")
	if away != null and typeof(away) == TYPE_DICTIONARY:
		var parts := ["Welcome back! You were away %d hours." % int(away["hours"])]
		if int(away.get("node_emblems", 0)) > 0:
			parts.append("Your phone node earned %d Emblems." % int(away["node_emblems"]))
		if int(away.get("duels_won", 0)) + int(away.get("duels_lost", 0)) > 0:
			parts.append("Duels settled: %d won, %d lost." % [int(away["duels_won"]), int(away["duels_lost"])])
		if away.get("comeback", false):
			parts.append("Comeback bonus: double xp for 30 minutes!")
		for line in parts:
			log_msg(line, UI.GOLD)
		toast(parts[0] + ("  Double xp for 30 min!" if away.get("comeback", false) else ""), UI.GOLD)
	for it in r.get("inbox", []):
		match str(it.get("kind", "")):
			"wave":
				log_msg("%s waves at you." % str(it.get("from", "")), UI.TEAL_L)
			"gift":
				log_msg("%s sent you %d %s." % [str(it.get("from", "")), int(it.get("qty", 0)), str(it.get("ore", ""))], UI.GOLD)
			"like":
				log_msg("%s liked your cabin." % str(it.get("from", "")), UI.TEAL_L)
			"news":
				log_msg(str(it.get("text", "")), UI.TEAL_L)
	if bool(daily.get("chest_ready", false)):
		garrick_once("chest", "You've been down here five days this week. There's a chest in the mine with your name on it.")


# Different buzz patterns so you can feel what happened without looking.
func vibrate_pattern(kind: String) -> void:
	if not settings.get("vibrate", true):
		return
	var pat: Array = {"perfect": [35], "great": [22], "good": [14], "gem": [40, 70, 40], "level": [60, 60, 60, 60, 120]}.get(kind, [20])
	for i in range(pat.size()):
		if i % 2 == 0:
			Input.vibrate_handheld(int(pat[i]))
		if i < pat.size() - 1:
			await get_tree().create_timer(float(pat[i]) / 1000.0 + 0.03).timeout


# Garrick says something the first time a thing happens - once only, ever.
func garrick_once(key: String, text: String) -> void:
	var seen: Array = settings.get("quips", [])
	if key in seen:
		return
	seen.append(key)
	settings["quips"] = seen
	save_settings()
	log_msg("Garrick: " + text, Color("#ffd36b"))


# Photo mode: hide every menu until you tap the screen.
func photo_mode() -> void:
	close_panel()
	_mark_nav(world.area)
	photo = true
	layout.visible = false
	if tutorial != null and is_instance_valid(tutorial):
		tutorial.visible = false
	world.photo_mode = true
	var hint := Label.new()
	hint.text = "PHOTO MODE - drag to turn, tap to return"
	hint.add_theme_font_size_override("font_size", 20)
	hint.add_theme_color_override("font_outline_color", Color.BLACK)
	hint.add_theme_constant_override("outline_size", 6)
	hint.set_anchors_and_offsets_preset(Control.PRESET_CENTER_TOP)
	hint.offset_top = 40 + safe_top
	ui_root.add_child(hint)
	var tw := hint.create_tween()
	tw.tween_interval(2.5)
	tw.tween_property(hint, "modulate:a", 0.0, 0.6)
	tw.tween_callback(hint.queue_free)


func end_photo_mode() -> void:
	if not photo:
		return
	photo = false
	layout.visible = true
	world.photo_mode = false
	if tutorial != null and is_instance_valid(tutorial):
		tutorial.visible = true


func error_toast(r: Dictionary) -> void:
	if str(r.get("error", "")) == "not_found":
		# the server hasn't been updated to this version of the app yet
		toast("That isn't on the server yet - it arrives with the next server update.", UI.RED)
		play("buzz")
		return
	toast(str(r.get("message", r.get("error", "Something went wrong."))), UI.RED)
	play("buzz")


func play(sound: String, pitch: float = 1.0) -> void:
	if settings.get("sound", true) and players.has(sound):
		players[sound].pitch_scale = pitch
		players[sound].play()


# Pickaxe sounds change with the vein: deep thunk on coal, ringing on crystal, eerie on void.
func play_tier(sound: String, tier: int) -> void:
	play(sound, float(TIER_PITCH.get(tier, 1.0)) * randf_range(0.96, 1.04))


func badge_toast(id: String) -> void:
	if id.begins_with("pet:"):
		toast("NEW PET UNLOCKED: %s! Equip it in ME." % id.substr(4).capitalize(), UI.GOLD)
	elif id == "invite_reward":
		toast("Your friend reached level 5 - you both got Lantern Trim!", UI.GOLD)
	else:
		toast("BADGE EARNED: %s" % BADGE_NAMES.get(id, id), UI.GOLD)
	if ps != null and ps.inbox_on():
		ps.inbox_add("Badge: %s" % BADGE_NAMES.get(id, id.capitalize()), "You earned this. See it in ME.")
	play("rare")
	vibrate(100)


func tutorial_event(name: String) -> void:
	if tutorial != null and is_instance_valid(tutorial):
		tutorial.event(name)


func share_card(body: Dictionary) -> void:
	var r: Dictionary = await api.post("/share/create", body)
	if not r.get("ok", false):
		error_toast(r)
		return
	var url: String = api.base_url + str(r["path"])
	DisplayServer.clipboard_set(url)
	toast("Share link copied! Paste it anywhere.", UI.TEAL_L)
	OS.shell_open(url)


func open_expedition() -> void:
	close_panel()
	_mark_nav("mine")
	world.show_area("expedition", {"tier": 1, "floor": 0})
	audio.set_area("mine")
	open_panel("expedition")


func open_lake() -> void:
	close_panel()
	_mark_nav("mine")
	world.show_area("lake")
	audio.set_area("lake")
	open_panel("fishing")
	if town != null and town.grows != null:
		town.grows.on_lake_opened()


func vibrate(ms: int) -> void:
	if settings.get("vibrate", true):
		Input.vibrate_handheld(ms)


func _process(delta: float) -> void:
	exit_armed = maxf(0.0, exit_armed - delta)
	if close_btn != null and is_instance_valid(close_btn):
		close_btn.visible = not _panel_blocks_close()
	if api == null or api.token == "" or layout == null or not layout.visible:
		return
	_boss_tick(delta)
	if alerts != null:
		alerts.tick(delta)
	if loop_bar != null:
		loop_bar.tick(delta)
	if sheets != null:
		sheets.tick(delta)
	_timing_tick(delta)
	_crawler_tick(delta)
	_follow_tick(delta)
	friends_t -= delta
	if friends_t <= 0.0 and live.world != 0:
		friends_t = 120.0
		_refresh_friend_names()
	beat += delta
	if beat > 45.0:
		beat = 0.0
		api.post("/heartbeat", {})
	# payday: right after each 10-minute settlement, check whether this phone was paid
	var now_s := int(Time.get_unix_time_from_system())
	var ep := int((now_s - 20) / 600)
	if last_payday_epoch < 0:
		last_payday_epoch = ep
	elif ep != last_payday_epoch:
		last_payday_epoch = ep
		_check_payday()


func _check_payday() -> void:
	var before := int(profile.get("balance", 0))
	var r: Dictionary = await api.get_json("/me")
	if not r.get("ok", false):
		return
	profile = r["profile"]
	update_hud()
	_handle_me(r)
	var gained := int(profile.get("balance", 0)) - before
	if gained <= 0:
		return
	# A34: each reward is its own line, so a network check-in never hides a mining award (or the reverse)
	var aw: Dictionary = await api.get_json("/loop/awards?since=%s" % str(award_since))
	var list: Array = aw.get("awards", []) if aw.get("ok", false) else []
	award_since = float(aw.get("now", award_since))
	var net := 0
	for a in list:
		var amt := int(a.get("amount", 0))
		log_msg("%s: +%d Emblems" % [str(a.get("label", "Reward")), amt], UI.GOLD if str(a.get("kind", "")) == "checkin" else UI.TEAL_L)
		if str(a.get("kind", "")) == "checkin":
			net += amt
	if net > 0:
		toast("PAYDAY!  +%d Emblems from network check-ins%s" % [net, "" if list.size() == 1 else " (and %d more rewards, see the log)" % (list.size() - 1)], UI.GOLD)
		play("payday")
		vibrate(150)
		world.coin_shower()
	elif list.is_empty() and node.ready_state == "ready":
		toast("PAYDAY!  +%d Emblems" % gained, UI.GOLD)


# ---------------------------------------------------------------- settings
func apply_camera_settings() -> void:
	world.cam_tall = bool(settings.get("cam_tall", false))
	world.cam_far = bool(settings.get("cam_far", false))
	world.cam_inv_yaw = bool(settings.get("cam_inv_yaw", false))
	world.cam_inv_pitch = bool(settings.get("cam_inv_pitch", false))
	world.set_pitch(world.cam_pitch)
	world.set_zoom(world.cam_zoom)


func _load_settings() -> void:
	var s := _read_json(SETTINGS_PATH)
	for k in s.keys():
		settings[k] = s[k]


func save_settings() -> void:
	_write_json(SETTINGS_PATH, settings)


func _read_json(path: String) -> Dictionary:
	if not FileAccess.file_exists(path):
		return {}
	var data = JSON.parse_string(FileAccess.get_file_as_string(path))
	return data if typeof(data) == TYPE_DICTIONARY else {}


func _write_json(path: String, data: Dictionary) -> void:
	var f := FileAccess.open(path, FileAccess.WRITE)
	if f != null:
		f.store_string(JSON.stringify(data))
		f.close()



# ===================================================================== v5.5 WORLD BOSSES
# One shared monster for everybody. We ask the server what it is doing every few seconds
# (slower when nothing is happening), show a banner on every screen during the 3-minute
# countdown and the fight, sound the horn, and show what you won afterwards.

func _build_boss_banner() -> void:
	boss_banner = PanelContainer.new()
	boss_banner.add_theme_stylebox_override("panel", UI.box(Color("#3a1712"), Color("#ff9a5a"), 3, 0))
	boss_banner.visible = false
	# 1.5: a thin strip; only its GO button catches taps, the rest lets taps through to the world
	boss_banner.mouse_filter = Control.MOUSE_FILTER_IGNORE
	layout.add_child(boss_banner)
	var row := HBoxContainer.new()
	row.mouse_filter = Control.MOUSE_FILTER_IGNORE
	row.add_theme_constant_override("separation", 8)
	boss_banner.add_child(row)
	boss_banner_label = Label.new()
	boss_banner_label.add_theme_font_size_override("font_size", 17)
	boss_banner_label.add_theme_color_override("font_color", Color("#ffd36b"))
	boss_banner_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	boss_banner_label.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	boss_banner_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	row.add_child(boss_banner_label)
	boss_banner_btn = UI.add_button(row, "GO", "red", 44, 18)
	boss_banner_btn.custom_minimum_size = Vector2(124, 52)
	boss_banner_btn.size_flags_horizontal = Control.SIZE_SHRINK_END
	boss_banner_btn.pressed.connect(open_boss)


# ------------------------------------------------------------------ 1.7 phase 3: crawlers in the Deep Veins
var crawler_poll := 1.0
var crawlers: Array = []
var _claiming := {}


func _crawler_tick(delta: float) -> void:
	if world.area != "mine":
		if not crawlers.is_empty():
			crawlers = []
		return
	crawler_poll -= delta
	if crawler_poll <= 0.0:
		crawler_poll = 6.0
		poll_crawlers()


func poll_crawlers() -> void:
	var r: Dictionary = await api.get_json("/spawns?area=mine")
	if not r.get("ok", false):
		return
	crawlers = r.get("spawns", [])
	world.set_crawlers(crawlers)
	for c in r.get("chests", []):
		claim_chest(str(c.get("chest", "")))


# Your share of a crawler you helped kill (E04): each member rolls and opens their own, once.
func claim_chest(cid: String) -> void:
	if cid == "" or _claiming.has(cid):
		return
	_claiming[cid] = true
	var r: Dictionary = await api.post("/loot/claim", {"chest": cid})
	if not r.get("ok", false):
		return
	if r.has("ore"):
		profile["ore"] = r["ore"]
	if r.has("gems"):
		profile["gems"] = r["gems"]
	var got := {}
	for it in r.get("items", []):
		var nm: String = UI.ore_name(str(it[1])).to_lower() if str(it[0]) == "ore" else str(it[1])
		got[nm] = int(got.get(nm, 0)) + int(it[2])
	var parts := []
	for nm in got:
		parts.append("%d %s" % [int(got[nm]), nm])
	var txt := "Loot: " + ", ".join(PackedStringArray(parts))
	if r.get("rare", false):
		txt = "RARE DROP! " + txt
		play("levelup")
	toast(txt, UI.GOLD if r.get("rare", false) else UI.TEAL_L)
	log_msg(txt, UI.TEAL_L)
	update_hud()


func _on_crawler_tapped(aid: String) -> void:
	var p = world.crawler_pos(aid)
	if p != null:
		var to: Vector3 = p + (world.hero.position - p).normalized() * 1.4
		world.walk_to({"p": [to.x, 0, to.z], "look": [p.x, 0, p.z]}, "")
	if current != "boss":
		open_panel("boss")
	screens["boss"].fight_crawler(aid)


func poll_boss_soon() -> void:
	boss_poll = minf(boss_poll, 0.4)


func _boss_tick(delta: float) -> void:
	boss_poll -= delta
	if boss_poll <= 0.0:
		boss_poll = 30.0
		_poll_boss()
	boss_banner_t -= delta
	if boss_banner_t <= 0.0:
		boss_banner_t = 0.25
		_update_boss_banner()


func _boss_age() -> float:
	return (Time.get_ticks_msec() - boss_at_ms) / 1000.0


func _poll_boss() -> void:
	var r: Dictionary = await api.get_json("/boss")
	if not r.get("ok", false):
		boss_poll = 20.0
		return
	if r.has("monsters"):
		boss_book = r["monsters"]
	if r.has("bestiary"):
		bestiary = r["bestiary"]
	if r.has("log"):
		boss_log = r["log"]
	on_boss_view(r)
	if r.get("reward") != null and typeof(r["reward"]) == TYPE_DICTIONARY:
		show_boss_reward(r["reward"])


func on_boss_view(v: Dictionary) -> void:
	var prev := str(boss.get("state", "idle"))
	var prev_k := int(boss.get("k", -1))
	boss = v
	boss_at_ms = Time.get_ticks_msec()
	var st := str(v.get("state", "idle"))
	var k := int(v.get("k", -1))
	var nm := str(v.get("name", "monster"))
	world.set_boss(v, str(profile.get("username", "")))
	# when to ask again
	match st:
		"countdown":
			boss_poll = clampf(float(v.get("spawn_in", 5)) + 0.5, 0.5, 6.0)
		"live":
			boss_poll = 2.0 if current == "boss" else 4.0
		"won", "escaped":
			boss_poll = 12.0
		_:
			var nxt: Dictionary = v.get("next", {})
			boss_poll = clampf(float(nxt.get("in_s", 30)) + 0.5, 1.0, 30.0)
	# warnings: once per event
	if st == "countdown" and not boss_heard.has("%d:c" % k):
		boss_heard["%d:c" % k] = true
		play("horn")
		vibrate_pattern("level")
		toast("A %s IS COMING!  Meet in the town square." % nm.to_upper(), Color("#ffd36b"))
		log_msg("Garrick: %s Trick: %s" % [nm + " incoming!", str(v.get("trick", ""))], Color("#ffd36b"))
	if st == "live" and not boss_heard.has("%d:l" % k):
		boss_heard["%d:l" % k] = true
		play("roar")
		vibrate(200)
		if world.area == "town":
			world.shake = maxf(world.shake, 0.5)
		toast("THE %s IS HERE!  Tap FIGHT to join." % nm.to_upper(), UI.RED)
		if current == "boss" or (world.area == "town" and current == ""):
			audio.set_area("boss")
	if st in ["won", "escaped"] and prev == "live" and prev_k == k and not boss_heard.has("%d:e" % k):
		boss_heard["%d:e" % k] = true
		play("victory" if st == "won" else "escape")
		if st == "won":
			log_msg("The %s is defeated! %d miners fought it." % [nm, int(v.get("fighters", 0))], UI.GOLD)
		else:
			log_msg("The %s got away... it will be back." % nm, UI.MUTED)
		if world.area == "town":
			audio.set_area("town")
	if current == "boss" and screens.has("boss"):
		screens["boss"].on_view(v)
	_update_boss_banner()


func _update_boss_banner() -> void:
	if boss_banner == null:
		return
	var st := str(boss.get("state", "idle"))
	var age := _boss_age()
	var nm := str(boss.get("name", "")).to_upper()
	var show := false
	match st:
		"countdown":
			var left := maxf(0.0, float(boss.get("spawn_in", 0)) - age)
			boss_banner_label.text = "%s arrives in %d:%02d" % [nm, int(left) / 60, int(left) % 60]
			boss_banner_btn.text = "GO"
			show = true
			var k := int(boss.get("k", -1))
			if left <= 60.0 and left > 50.0 and not boss_heard.has("%d:60" % k):
				boss_heard["%d:60" % k] = true
				play("chime")
				log_msg("One minute until the %s arrives!" % str(boss.get("name", "monster")), Color("#ffd36b"))
			if left <= 10.0 and left > 0.5 and not boss_heard.has("%d:10" % k):
				boss_heard["%d:10" % k] = true
				play("horn", 1.25)
			# the banner glows faster as it gets close
			var glow := 0.5 + 0.5 * sin(Time.get_ticks_msec() / 1000.0 * (2.0 + 8.0 * (1.0 - minf(1.0, left / 60.0))))
			boss_banner.modulate = Color(1, 1, 1).lerp(Color(1.25, 1.1, 1.0), glow)
		"live":
			var hp := float(boss.get("hp", 0))
			var mx := maxf(1.0, float(boss.get("max_hp", 1)))
			var left2 := maxf(0.0, float(boss.get("time_left", 0)) - age)
			boss_banner_label.text = "%s  %d%%  -  %d fighting  -  %d:%02d" % [nm, int(ceil(100.0 * hp / mx)), int(boss.get("fighting_now", 0)), int(left2) / 60, int(left2) % 60]
			boss_banner_btn.text = "FIGHT"
			boss_banner.modulate = Color.WHITE
			show = true
		"won", "escaped":
			show = age < 25.0
			boss_banner_label.text = ("%s DEFEATED!" % nm) if st == "won" else ("%s GOT AWAY" % nm)
			boss_banner_btn.text = "SEE"
			boss_banner.modulate = Color.WHITE
	boss_banner.visible = show and layout != null and layout.visible
	boss_banner_btn.visible = current != "boss"


func open_boss() -> void:
	close_panel()
	_mark_nav("town")
	pending_place = "boss"
	if world.area != "town":
		world.show_area("town")
	open_panel("boss")


func show_boss_reward(rw: Dictionary) -> void:
	var key := "%s:%s" % [str(rw.get("k", "")), str(rw.get("monster", ""))]
	if boss_rewards_seen.has(key):
		return
	boss_rewards_seen[key] = true
	# let the monster fall (or flee) before the loot screen covers it
	var m = world.monster
	if world.area == "town" and m != null and is_instance_valid(m) and m.dead:
		await get_tree().create_timer(3.6).timeout
	refresh_profile()
	_poll_boss_book()
	var won: bool = not rw.get("escaped", false)
	if not won:
		# it got away: a small consolation, told quietly (no screen in the way)
		var bits := []
		var ore0: Dictionary = rw.get("ore", {})
		for k in ore0.keys():
			bits.append("%s %s" % [UI.n(ore0[k]), UI.ore_name(str(k)).to_lower()])
		var line := "The %s got away. You keep %s and %d xp." % [str(rw.get("name", "monster")), ", ".join(PackedStringArray(bits)), int(rw.get("xp", 0))]
		toast(line, UI.MUTED)
		log_msg(line, UI.MUTED)
		return
	var v := _show_overlay()
	var card := UI.add_card(v, "dark")
	UI.add_label(card, ("VICTORY!" if won else "IT GOT AWAY..."), 40, UI.GOLD if won else UI.MUTED, true)
	UI.add_label(card, ("The %s is defeated." if won else "The %s escaped. You keep a little loot.") % str(rw.get("name", "monster")), 22, UI.WHITE, true)
	UI.add_space(card, 6)
	UI.add_label(card, "Your damage: %s  (%d%% of the fight)" % [UI.n(rw.get("damage", 0)), int(round(float(rw.get("share", 0)) * 100.0))], 22, UI.TEAL_L, true)
	if rw.get("mvp", false):
		UI.add_label(card, "CHAMPION OF THE SQUARE - most damage!", 22, UI.GOLD, true)
	if rw.get("final_blow", false):
		UI.add_label(card, "You landed the FINAL BLOW!", 22, UI.GOLD, true)
	var row := UI.add_row(card, 8)
	row.alignment = BoxContainer.ALIGNMENT_CENTER
	var ore: Dictionary = rw.get("ore", {})
	for k in ore.keys():
		UI.add_icon(row, UI.ORE_ICONS.get(str(k), "coal"), 34)
		UI.add_label(row, "+%s" % UI.n(ore[k]), 24, UI.WHITE)
	UI.add_label(card, "+%s xp" % UI.n(rw.get("xp", 0)), 24, Color("#9be8ff"), true)
	if rw.get("gem") != null:
		UI.add_label(card, "+1 %s!" % str(rw["gem"]).to_upper(), 24, UI.GOLD, true)
	for b in rw.get("badges", []):
		UI.add_label(card, "BADGE: %s" % BADGE_NAMES.get(str(b), str(b)), 22, UI.GOLD, true)
	UI.add_space(card, 8)
	var ok := UI.add_button(card, "HOORAY!" if won else "NEXT TIME", "amber" if won else "stone", 70, 26)
	ok.pressed.connect(_close_overlay)
	if won:
		play("rare")
		vibrate_pattern("level")
		if world.area == "town":
			world.level_up_fx(int(profile.get("level", 1)))


func _poll_boss_book() -> void:
	var r: Dictionary = await api.get_json("/boss")
	if r.get("ok", false):
		bestiary = r.get("bestiary", bestiary)
		boss_log = r.get("log", boss_log)


# ================================================================== 1.4 worlds + live players
# Two worlds share one map, one account and one bag; only the crowd differs.
# World 2 is closed for now (2026-11-29): everyone plays on World 1 and the picker stays hidden.
# Set this back to true (and open World 2 on the server) to bring the picker back.
const WORLD_PICKER := false


func choose_world(first: bool = false) -> void:
	if not WORLD_PICKER:
		if first or live.world == 0:
			settings["world"] = 1
			save_settings()
			_join_world(1)
		else:
			toast("Everyone plays on one world for now.", UI.TEAL_L)
		return
	var cover := _show_overlay()
	overlay_soft = not first
	var shade := overlay
	var box := UI.add_card(cover, "deep")
	UI.add_title(box, "CHOOSE A WORLD", "Same account, same bag. Only the crowd is different.")
	var status := UI.add_label(box, "Checking who is playing...", 18, UI.MUTED, true)
	var r: Dictionary = await api.get_json("/worlds")
	if overlay != shade or not is_instance_valid(status):
		return
	var list: Array = r.get("worlds", [])
	if list.is_empty():
		list = [{"id": 1, "players": 0, "default": true}, {"id": 2, "players": 0}]
	status.text = "" if r.get("ok", false) else "Could not count players right now."
	var last: int = int(settings.get("world", 1)) if int(live.world) == 0 else int(live.world)
	for w in list:
		var wid := int(w.get("id", 1))
		var here: bool = wid == int(live.world)
		var card := UI.add_card(box, "teal" if wid == last else "dark")
		var row := UI.add_row(card, 10)
		UI.add_icon(row, "house", 40)
		var col := VBoxContainer.new()
		col.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		row.add_child(col)
		UI.add_label(col, "WORLD %d" % wid, 26, UI.GOLD)
		var n := int(w.get("players", 0))
		var notes := PackedStringArray()
		notes.append("%d playing" % n if n != 1 else "1 playing")
		if w.get("default", false):
			notes.append("main world")
		if here:
			notes.append("you are here")
		elif wid == last:
			notes.append("your last world")
		UI.add_label(col, "  -  ".join(notes), 17, UI.TEAL_L if wid == last else UI.MUTED)
		var full: bool = w.get("full", false) and not here
		var b := UI.add_button(card, "FULL" if full else ("STAY HERE" if here else "PLAY ON WORLD %d" % wid), "stone" if full else ("teal" if wid == last else "amber"), 58, 22)
		b.disabled = full
		b.pressed.connect(func():
			play("click")
			settings["world"] = wid
			save_settings()
			_close_overlay()
			if not here:
				_join_world(wid))
	UI.add_label(box, "Your level, Emblems, items and friends are the same on both worlds. Chat in the Tavern is per world.", 16, UI.MUTED, true).autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	if not first:
		UI.add_button(box, "CLOSE", "stone", 50, 20).pressed.connect(_close_overlay)


func _join_world(wid: int) -> void:
	world.others.clear_all()
	follow_name = ""
	await live.join(wid)
	_update_world_badge()


func _on_live_welcome(wid: int, _worlds: Array) -> void:
	settings["world"] = wid
	save_settings()
	_update_world_badge()
	_refresh_friend_names()
	log_msg(("You are on World %d. Tap another player to say hello." % wid) if WORLD_PICKER else "Other players are in town with you. Tap one to say hello.", UI.TEAL_L)


func _on_live_tick(p: Dictionary) -> void:
	world.others.apply(p)
	if p.has("j") or p.has("l"):
		_update_world_badge()


func _on_live_refused(code: String, message: String) -> void:
	world.others.clear_all()
	_update_world_badge()
	toast(message if message != "" else "Could not join that world.", UI.RED)
	if code in ["world_full"]:
		choose_world()


func _update_world_badge() -> void:
	if not hud.has("world"):
		return
	var b: Button = hud["world"]
	if live.world == 0 or live.mode == "off":
		b.text = "WORLD"
		UI.style_button(b, "stone")
		return
	var n: int = world.others.count() + 1
	b.text = ("W%d  %d" % [live.world, n]) if WORLD_PICKER else ("%d HERE" % n)
	UI.style_button(b, "teal" if live.mode == "live" else ("amber" if live.mode == "poll" else "stone"))


func _refresh_friend_names() -> void:
	var r: Dictionary = await api.get_json("/friends")
	if not r.get("ok", false):
		return
	var names := []
	for f in r.get("friends", []):
		names.append(str(f.get("username", "")))
	world.others.set_friends(names)


# Tap another player: who they are, and what you can do together.
func _on_player_tapped(nm: String) -> void:
	if war_ctl != null and war_ctl.in_battle:
		var mine := str(city.get("city", ""))
		if world.others.city_of(nm) != "" and world.others.city_of(nm) == mine:
			toast("%s is on your side." % nm, UI.TEAL_L)
		else:
			war_ctl.attack(nm)
		return
	play("click")
	var cover := _show_overlay()
	overlay_soft = true
	var shade := overlay
	var box := UI.add_card(cover, "deep")
	UI.add_title(box, nm.to_upper(), "")
	var info := UI.add_label(box, "Looking them up...", 18, UI.MUTED, true)
	info.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	var r1 := UI.add_row(box, 8)
	var r2 := UI.add_row(box, 8)
	var add := UI.add_button(r1, "ADD FRIEND", "teal", 58, 20)
	var duel := UI.add_button(r1, "CHALLENGE", "amber", 58, 20)
	var fol := UI.add_button(r2, "FOLLOW", "stone", 58, 20)
	var wave := UI.add_button(r2, "WAVE", "stone", 58, 20)
	for b in [add, duel, fol, wave]:
		b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	var r3 := UI.add_row(box, 8)
	var rep := UI.add_button(r3, "REPORT", "stone", 50, 18)
	rep.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	rep.pressed.connect(func(): _report_player(nm))
	if is_mod:
		var mb := UI.add_button(r3, "MOD", "amber", 50, 18)
		mb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		mb.pressed.connect(func():
			_close_overlay()
			mod_target = nm
			open_panel("mod"))
	UI.add_button(box, "CLOSE", "stone", 50, 20).pressed.connect(_close_overlay)
	add.pressed.connect(func():
		var rr: Dictionary = await api.post("/friend/request", {"username": nm})
		if rr.get("ok", false):
			toast("Friend request sent to %s." % nm, UI.TEAL_L)
			_close_overlay()
		else:
			error_toast(rr))
	duel.pressed.connect(func():
		pending_challenge = nm
		_close_overlay()
		go("arena"))
	fol.pressed.connect(func():
		_close_overlay()
		follow_name = nm
		follow_t = 0.0
		toast("Following %s. Tap the ground to stop." % nm, UI.CREAM))
	wave.pressed.connect(func():
		_close_overlay()
		var at = world.others.position_of(nm)
		if at != null:
			world._face(at)
		world.hero.emote("wave")
		var rr: Dictionary = await api.post("/emote", {"emote": "wave"})
		if not rr.get("ok", false) and str(rr.get("error", "")) != "slow_mode":
			error_toast(rr))
	var r: Dictionary = await api.get_json("/player?name=%s" % nm.uri_encode())
	# (closed while we waited: the card and its labels are gone)
	if overlay != shade or not is_instance_valid(info):
		return
	if not r.get("ok", false):
		info.text = str(r.get("message", "Could not look them up."))
		return
	var p: Dictionary = r["player"]
	var lines := PackedStringArray()
	var head := "Level %s" % UI.n(p.get("level", 1))
	if str(p.get("title", "")) != "":
		head += "  -  %s" % str(p["title"])
	if str(p.get("crew", "")) != "":
		head += "  -  crew [%s]" % str(p["crew"])
	lines.append(head)
	lines.append("Best duel: %s, %s (%s)" % [UI.game_name(str(p.get("best_game", "quickdraw"))), str(p.get("rank", "")), UI.n(p.get("best_elo", 1200))])
	var nb := int(p.get("badges", 0))
	lines.append("%s badge%s  -  playing since %s" % [UI.n(nb), "" if nb == 1 else "s", str(p.get("since", ""))])
	info.text = "\n".join(lines)
	info.add_theme_color_override("font_color", UI.CREAM)
	if p.get("friend", false):
		add.text = "FRIENDS"
		add.disabled = true
	if p.get("staff", false):
		info.text += "\nMODERATOR"


# ---------------------------------------------------------------- City War
func _city_hello() -> void:
	var r: Dictionary = await api.post("/city/hello", {"dev": OS.get_unique_id()})
	if not r.get("ok", false):
		return
	city = r
	if not r.get("lore_seen", false):
		_city_lore()


func city_name(key: String) -> String:
	return {"ember": "Emberhold", "tide": "Tidemark"}.get(key, key)


func _city_lore() -> void:
	var pages := [
		["THE HEARTSEAM", "Long ago one kingdom stood over a glowing vein of ore called the Heartseam. When the old king died, his twin heirs split the land, and a great quake buried the vein deep beneath the hills."],
		["TWO CITIES", "EMBERHOLD, the forge city, says the Heartseam is its birthright. TIDEMARK, the harbour city, says it belongs to whoever reaches it first. Every week both cities dig toward it."],
		["THE HOLLOW DEEP", "On Saturday the tunnels break through into the Hollow Deep. Sign up at the War Call, hold the Crystal, and your city takes a share of the enemy treasury."]]
	var mine := str(city.get("city", ""))
	if ps != null and ps.inbox_on():
		ps.inbox_add("Story: The Heartseam", "", func(): _lore_page(pages, 0, mine))
		return
	_lore_page(pages, 0, mine)


func _lore_page(pages: Array, i: int, mine: String) -> void:
	var cover := _show_overlay()
	var box := UI.add_card(cover, "deep")
	if i < pages.size():
		UI.add_label(box, pages[i][0], 34, UI.GOLD, true)
		var l := UI.add_label(box, pages[i][1], 20, UI.CREAM, true)
		l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		UI.add_button(box, "NEXT", "amber", 64, 24).pressed.connect(func(): _lore_page(pages, i + 1, mine))
		return
	UI.add_label(box, "WELCOME, CITIZEN OF", 22, UI.CREAM, true)
	UI.add_label(box, city_name(mine).to_upper(), 40, Color("#ff7a66") if mine == "ember" else Color("#7ab0ff"), true)
	var l2 := UI.add_label(box, "The game placed you here to keep the cities even. It's your city for good. Got a friend in the other city? You have 24 hours to use their name as a friend code (CITY WAR > MY CITY).", 18, UI.MUTED, true)
	l2.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	UI.add_button(box, "FOR %s!" % city_name(mine).to_upper(), "amber", 64, 24).pressed.connect(func():
		_close_overlay()
		play("horn")
		api.post("/city/lore", {}))


func set_war_banner(text: String) -> void:
	if war_banner == null:
		if layout == null:
			return
		war_banner = PanelContainer.new()
		war_banner.add_theme_stylebox_override("panel", UI.box(Color("#1d2440"), Color("#ffd36b"), 3, 0))
		war_banner.mouse_filter = Control.MOUSE_FILTER_IGNORE
		layout.add_child(war_banner)
		if boss_banner != null:
			layout.move_child(war_banner, boss_banner.get_index() + 1)
		var row := HBoxContainer.new()
		row.mouse_filter = Control.MOUSE_FILTER_IGNORE
		war_banner.add_child(row)
		war_banner_label = UI.add_label(row, "", 16, Color("#ffd36b"))
		war_banner_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		war_banner_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		war_banner_label.mouse_filter = Control.MOUSE_FILTER_IGNORE
		var b := UI.add_button(row, "CITY", "amber", 44, 16)
		b.custom_minimum_size = Vector2(96, 44)
		b.pressed.connect(func(): open_panel("city"))
	war_banner.visible = text != "" and not (ps != null and ps.inbox_on() and boss_banner != null and boss_banner.visible)
	war_banner_label.text = text


# ---------------------------------------------------------------- moderators + reports
func _check_staff(me: Dictionary = {}) -> void:
	if me.is_empty():
		me = await api.get_json("/me")
	is_mod = me.get("mod", false) == true
	_show_announce(me.get("announce"))
	if me.get("muted") != null:
		log_msg("A moderator muted your chat %s." % str(me["muted"]), UI.RED)


func _show_announce(a) -> void:
	if typeof(a) != TYPE_DICTIONARY:
		return
	var text := str(a.get("text", ""))
	if text == "" or text == announce_seen:
		return
	announce_seen = text
	toast("ANNOUNCEMENT: " + text, UI.GOLD)
	if ps != null and ps.inbox_on():
		ps.inbox_add("News from the moderators", text)
	log_msg("ANNOUNCEMENT: " + text, UI.GOLD)


func _report_player(nm: String) -> void:
	var cover := _show_overlay()
	overlay_soft = true
	var box := UI.add_card(cover, "deep")
	UI.add_title(box, "REPORT %s" % nm.to_upper(), "A moderator will look at it. False reports can get you muted.")
	var note := UI.add_input(box, "What happened? (optional)")
	for pair in [["cheating", "CHEATING OR BOTTING"], ["abuse", "ABUSE OR HARASSMENT"], ["spam", "SPAM"], ["name", "BAD NAME"], ["other", "SOMETHING ELSE"]]:
		var why: String = pair[0]
		UI.add_button(box, pair[1], "stone", 52, 18).pressed.connect(func():
			var rr: Dictionary = await api.post("/report", {"name": nm, "reason": why, "note": note.text})
			_close_overlay()
			if rr.get("ok", false):
				toast("Thanks. Your report was sent.", UI.TEAL_L)
			else:
				error_toast(rr))
	UI.add_button(box, "CANCEL", "stone", 50, 20).pressed.connect(_close_overlay)


func _follow_tick(delta: float) -> void:
	if follow_name == "":
		return
	follow_t -= delta
	if follow_t > 0.0:
		return
	follow_t = 1.2
	var at = world.others.position_of(follow_name)
	if at == null or world.area != "town" and not world.area in ["mine", "lake", "hollow"]:
		toast("%s is not here any more." % follow_name, UI.MUTED)
		follow_name = ""
		return
	var me: Vector3 = world.hero.position
	var d := me.distance_to(at)
	if d > 2.2:
		# stop a little short, on your side of them
		var goal: Vector3 = at + (me - at).normalized() * 1.3
		world.walk_to_point(goal)



# A40: wall-clock time (queue and animations included) from the first profile of this app session
# until 100 Emblems were earned, and separately until 100 became eligible. Sent once each, with
# the time spent in an arena queue reported apart.
func _timing_tick(delta: float) -> void:
	if profile.is_empty():
		return
	var w: Dictionary = profile.get("wallet", {}) if typeof(profile.get("wallet")) == TYPE_DICTIONARY else {}
	var earned := 0
	for v in (w.get("earned", {}) as Dictionary).values():
		earned += int(v)
	var elig := int(w.get("eligible", 0))
	if timing.is_empty():
		timing = {"t0": Time.get_ticks_msec(), "earned0": earned, "elig0": elig, "queue_ms": 0.0, "sent": {}}
		award_since = Time.get_unix_time_from_system()
		return
	if alerts != null and alerts.chip.visible:
		timing["queue_ms"] = float(timing["queue_ms"]) + delta * 1000.0
	for k in [["earn100", earned - int(timing["earned0"])], ["qualify100", elig - int(timing["elig0"])]]:
		if int(k[1]) >= 100 and not timing["sent"].has(k[0]):
			timing["sent"][k[0]] = true
			api.post("/loop/timing", {"kind": k[0], "ms": Time.get_ticks_msec() - int(timing["t0"]), "queue_ms": int(timing["queue_ms"]), "device": OS.get_model_name()})
