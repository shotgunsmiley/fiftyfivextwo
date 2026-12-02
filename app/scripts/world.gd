extends Node3D
# The 3D world: the town hub, the Deep Veins mine, the underground lake, expedition
# floors and the home cabin, plus the adventurer and a third-person camera.
# Tap a building or vein to walk there; drag to look around.
# v5: textured models, a real sky with day/night from the phone's clock, flickering
# torches, a crystal that glows with the network, weather, townsfolk, birds, pets,
# and mining effects (chips, sparks, cracks, ore flying to your bag, screen shake).

signal place_tapped(place: String)
signal vein_tapped(tier: int)
signal arrived(place: String)
signal intro_finished
signal examined(text: String)          # long-press on something: a line for the game log
signal photo_tapped
signal tapped_away                      # 1.3: a tap on the world above a short menu closes the menu
signal hero_moved(points: Array, speed: float)   # 1.4: the path you tapped (live.gd tells your world)
signal area_ready(area: String)                  # 1.4: a new area is built and you stand at its spawn
signal player_tapped(username: String)           # 1.4: a tap on another live player
signal ground_tapped                             # 1.4: a tap on open ground (stops FOLLOW)
signal crawler_tapped(anchor: String)            # 1.7: a tap on a crawler in the Deep Veins

const MD = preload("res://scripts/model_data.gd")
const MB = preload("res://scripts/mesh_builder.gd")
const HeroScript = preload("res://scripts/hero.gd")
const PaperHeroScript = preload("res://scripts/paper/paper_hero.gd")
const Person = preload("res://scripts/paper/person.gd")
const MonsterScript = preload("res://scripts/monster.gd")
const SKY_SHADER = preload("res://shaders/sky.gdshader")
const WATER_SHADER = preload("res://shaders/water.gdshader")
const CLOUDS = preload("res://textures/clouds.png")
const PixelFont = preload("res://scripts/pixel_font.gd")
const GfxScript = preload("res://scripts/gfx.gd")
const PLACE_NAMES := {"mine": "The Deep Veins", "forge": "Forge", "arena": "Sand Duel", "hall": "Hall of Chance", "exchange": "Ultimate Exchange",
	"garden": "Flower Garden", "tavern": "Tavern", "board": "Notice Board", "market": "Market", "network": "Emblem Crystal", "tailor": "The Tailor"}
# long-press "examine" lines
const EXAMINE := {
	"mine": "The way down to the Deep Veins. Warm air drifts up the shaft.",
	"forge": "The smithy. Ore and a few Emblems become a pickaxe here.",
	"arena": "Sand Duel. Hot sand, sandstone walls and a healer next door. Skill duels, cups and the flower games.",
	"exchange": "The Ultimate Exchange. The trading post: buy and sell ore, gems, fish and cosmetics with other players.",
	"garden": "The Flower Garden. Plant a seed and read the flowers: Hot/Cold and Flower Poker.",
	"tailor": "The Tailor. Five mannequins wear today's themed sets. Plain pieces for sale inside.",
	"heal": "The healing hall. The healer patches up duellists for free.",
	"hall": "The Hall of Chance. Provably fair, still a gamble.",
	"tavern": "Warm, loud, smells of stew. Miners swap news and challenges here.",
	"board": "Notices, bounties and the week's cup.",
	"market": "Stalls where miners trade gems, fish and ore.",
	"network": "The Emblem Crystal. It flares every time a phone on the network checks in.",
	"vein1": "A coal seam. Soft, black and everywhere.",
	"vein2": "An iron vein streaked with rust. Needs mining level 3.",
	"vein3": "Emblem crystal grows here. Needs level 8 and an iron pickaxe.",
	"vein4": "A rift of void stone. It hums. Needs level 15 and a crystal pickaxe.",
	"hero": "That's you. Ore dust in your hair, as it should be.",
	"ground": "Packed earth. Nothing interesting.",
}

const PLACES := {"mine": "town_mine", "forge": "town_forge", "arena": "town_arena", "hall": "town_gambit_hall", "exchange": "exchange_trade",
	"garden": "town_exchange", "tavern": "town_tavern", "board": "town_board", "market": "town_market", "network": "town_network", "tailor": "town_tailor"}
const PLACE_MODELS := {"mine_entrance": "mine", "forge": "forge", "scoreboard": "arena", "duel_gate": "arena", "gambit_hall": "hall",
	"exchange_hall": "exchange", "name_board": "exchange", "flower_green": "garden", "garden_sign": "garden",
	"tavern": "tavern", "notice_board": "board", "stall0": "market", "stall1": "market", "monument": "network", "tailor_shop": "tailor"}
const VEIN_MODELS := {1: "vein_coal", 2: "vein_iron", 3: "vein_crystal", 4: "vein_void"}
const ORE_COLORS := {1: Color("#2c2b2a"), 2: Color("#8a5536"), 3: Color("#3fd0bd"), 4: Color("#8a5cd0")}
const CHIP_COLORS := {1: Color("#55524c"), 2: Color("#77726a"), 3: Color("#3a322c"), 4: Color("#2a2420")}

var area := ""
var area_opts := {}
var area_root: Node3D
var hero   # hero.gd instance (left untyped so its own methods can be called)
var camera: Camera3D
var sun: DirectionalLight3D
var env: Environment
var sky_mat: ShaderMaterial
var pickables := []        # [{"pos": Vector3, "kind": "place"/"vein", "id": ...}]
var cam_yaw := 0.0
# v1.2 classic MMO camera: it orbits the hero on a pitch and a zoom the player sets.
# Drag left/right turns it, drag up/down tilts it, pinch zooms. Tap the minimap to face north.
const PITCH_LO := 22.5             # degrees above the ground
const PITCH_HI := 67.5
const PITCH_HI_TALL := 86.0        # "high camera" setting: look almost straight down
const PITCH_DEFAULT := 30.0
const ZOOM_DEFAULT := 8.5          # metres from the hero's chest
var cam_pitch := deg_to_rad(PITCH_DEFAULT)
var cam_zoom := ZOOM_DEFAULT
var cam_tall := false              # settings: high camera
var cam_far := false               # settings: extra zoom (closer and further)
var cam_inv_yaw := false           # settings: invert left/right drag
var cam_inv_pitch := false         # settings: invert up/down drag
var _outdoor_zoom := ZOOM_DEFAULT
var _yaw_goal = null               # float while turning to a compass point
var _touches := {}
var _pinch_d0 := 0.0
var _pinch_z0 := 0.0
var low_frame := false     # true while a panel covers the bottom of the screen
var tap_closes := false    # 1.3: set by main.gd while a short menu is open
var closeup := false       # 1.3 Wardrobe / Tailor try-on: the camera frames the hero up close
var mannequins: Array = []           # 1.3 the Tailor's five mannequins (hero.gd, display only)
var mannequin_sets: Array = []       # today's sets from /tailor
var last_mannequin := -1             # the mannequin tapped last (the Tailor opens on its set)
var walking_tween: Tween = null
# 1.4 solid people: everyone (townsfolk, clerks, the merchant, mannequins, you) blocks paths.
const BODY_GAP := 0.7      # how close a walker's centre may come to another person's
const BUMP_GAP := 0.45     # someone this close, in front of you, makes you go around
const SOFT_GAP := 0.6      # other live players: walk through them, but never stop on one
var soft_bodies: Array = []          # Node3D of other live players (add_player_body)
var _hero_walk := {}                 # the hero's walk: {"n", "pts", "goal", "speed", "hold", "cd"}
var _walk_serial := 0
signal walk_ended
const CELL := 0.5          # walk grid resolution (metres)
const HERO_PAD := 0.35     # how close a body may get to a solid object
const WALK_SPEED := 2.0    # v1.2: metres per second for short walks
const RUN_SPEED := 5.0     # and for runs (anything over RUN_AFTER metres)
const RUN_AFTER := 5.0
var astar: AStarGrid2D = null
var grid_half := 15.0
var grid_n := 0
var grid_min := Vector2(-15, -15)   # v1.1: the walk grid is a rectangle (the town is wide, not round)
var grid_nz := 0
var walk_shapes: Array = []         # town: MD.TOWN_WALK (circles + boxes); others: one circle or square
var walk_limit := 14.5
var solids: Array = []
var input_enabled := true
var _press_pos := Vector2.ZERO
var _dragged := false
var _pressed := false
var _press_ms := 0
var signs: Array = []
var headlamp: OmniLight3D = null
var photo_mode := false
var hidden_tier := 0        # glittering vein right now (the minimap marks it)
var raining := false
var rain: CPUParticles3D = null
var merchant_here := false
var merchant: Node3D = null
var leaders_label: Label3D = null
var leaders: Array = []
var star_timer := 12.0
var pet_busy := false
var pick_nick := ""

var flickers := []         # [{"l": OmniLight3D, "base": float, "kind": String, "seed": float}]
var monument_light: OmniLight3D = null
var flare_boost := 0.0
var shake := 0.0
var vein_nodes := {}       # tier -> MeshInstance3D
var vein_cracks := {}      # tier -> [Node3D]
var hidden_fx: CPUParticles3D = null
var combo_fx: CPUParticles3D = null
var npcs := []
var birds := []
var pet: Node3D = null
var pet_kind := ""
var pet_t := 0.0
var weather: CPUParticles3D = null
var season := ""
var night := 0.0
var gfx = null             # graphics polish (1.5): blob shadows, bloom, haze, motes - see gfx.gd
var gfx_quality := "auto"  # player setting (ME > MORE > GRAPHICS): "auto", "high" or "low"
var art_style := "classic"   # paper style prototype (ME > MORE > SETTINGS): "classic" or "paper"
var _hero_look := {}
var _hero_tier := "starter"
var brightness := 1.0      # player setting (ME > MORE > BRIGHTNESS): 1.0, 1.2 or 1.4
var sky_timer := 0.0
var lantern: OmniLight3D = null
var water: MeshInstance3D = null
var bobber: Node3D = null
var line_mesh: ImmediateMesh = null
var rod: MeshInstance3D = null
var cinematic := false
var trophies_root: Node3D = null
var debug_hour := -1.0     # set >= 0 to force a time of day (screenshots)
# v5.5 world bosses: the monster comes to the east side of the square
const BOSS_POS := Vector3(5.6, 0, 1.6)
const BOSS_FACE := Vector3(3.0, 0, 2.8)     # it faces the monument side, where the fighters gather
const FIGHTER_ANGLES := [50.0, -50.0, 98.0, -98.0, 145.0]
var boss_state := ""        # "", countdown, live, won, escaped
var boss_kind := ""
var boss_k := -1
var boss_v := {}
var boss_spawn_at := 0.0    # seconds (ticks clock) when the countdown ends
var monster = null          # monster.gd instance
var boss_circle: Node3D = null
var boss_circle_label: Label3D = null
var boss_tag: Label3D = null
var fighters := {}          # username -> {"n": hero, "next": float}
var boss_focus := false     # the fight panel is open: frame the monster
var my_name := ""
# v1.1 districts
var flower_nodes: Array = []
var district_folk: Array = []
var spar_gen := 0
var others    # 1.4 remote_players.gd: the other live players in your world and area


func _ready() -> void:
	env = Environment.new()
	env.background_mode = Environment.BG_COLOR
	env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.fog_enabled = true
	sky_mat = ShaderMaterial.new()
	sky_mat.shader = SKY_SHADER
	sky_mat.set_shader_parameter("clouds", CLOUDS)
	var sky := Sky.new()
	sky.sky_material = sky_mat
	sky.radiance_size = Sky.RADIANCE_SIZE_32
	env.sky = sky
	var we := WorldEnvironment.new()
	we.environment = env
	add_child(we)
	sun = DirectionalLight3D.new()
	sun.rotation_degrees = Vector3(-52, -38, 0)
	add_child(sun)
	gfx = GfxScript.new()
	add_child(gfx)
	gfx.setup(self)
	gfx.set_quality(gfx_quality)
	camera = Camera3D.new()
	camera.fov = 55.0
	camera.far = 160.0
	camera.current = true
	add_child(camera)
	area_root = Node3D.new()
	add_child(area_root)
	hero = (PaperHeroScript if art_style == "paper" else HeroScript).new()
	if art_style == "paper":
		hero.wear_cap = true       # your miner's cap
	add_child(hero)
	MB.set_paper(art_style == "paper")
	Person.paper = art_style == "paper"
	others = preload("res://scripts/remote_players.gd").new()
	add_child(others)
	others.setup(self)
	var m: int = int(Time.get_datetime_dict_from_system()["month"])
	set_season("winter" if m in [12, 1, 2] else "spring" if m in [3, 4, 5] else "summer" if m in [6, 7, 8] else "fall")


func build_hero(appearance: Dictionary, pick_tier: String) -> void:
	_hero_look = appearance
	_hero_tier = pick_tier
	hero.build(appearance, pick_tier)
	rod = null
	if area == "lake":
		_hold_rod(true)


# Paper style prototype: swap the hero's body between the classic 3D one and the paper cut-out.
# Everything the world hangs on the hero (head lamp, lantern) moves across; gameplay is untouched.
func set_art_style(style: String) -> void:
	style = "paper" if style == "paper" else "classic"
	if style == art_style:
		return
	art_style = style
	MB.set_paper(style == "paper")
	Person.paper = style == "paper"
	if hero == null:
		return
	_stop_hero_walk()
	var old: Node3D = hero
	var nh = (PaperHeroScript if style == "paper" else HeroScript).new()
	if style == "paper":
		nh.wear_cap = true
	add_child(nh)
	nh.transform = old.transform
	for c in old.get_children():
		if c is OmniLight3D or c.name in ["headlamp", "lantern"]:
			c.reparent(nh, false)
	hero = nh
	old.queue_free()
	hero.build(_hero_look, _hero_tier)
	rod = null
	if area == "lake":
		_hold_rod(true)
	# everyone else switches too: other players come back in the new style on the next update,
	# and the place is rebuilt so its townsfolk, shopkeepers and fighters do
	if area != "":
		var a := area
		area = ""                  # show_area skips the place you are already in
		show_area(a, area_opts)


func show_area(area_name: String, opts: Dictionary = {}) -> void:
	if area_name == area and opts == area_opts:
		return
	# the cabin is small: remember the outdoor zoom and use a close one inside
	if area_name == "cabin" and area != "cabin":
		_outdoor_zoom = cam_zoom
		cam_zoom = 3.7
	elif area_name != "cabin" and area == "cabin":
		cam_zoom = _outdoor_zoom
	area = area_name
	area_opts = opts
	set_zoom(cam_zoom)
	for c in area_root.get_children():
		area_root.remove_child(c)
		c.queue_free()
	pickables.clear()
	flower_nodes.clear()
	district_folk.clear()
	spar_gen += 1
	flickers.clear()
	vein_nodes.clear()
	vein_cracks.clear()
	npcs.clear()
	birds.clear()
	monument_light = null
	hidden_fx = null
	monster = null
	boss_circle = null
	boss_circle_label = null
	boss_tag = null
	fighters.clear()
	others.clear_all()
	water = null
	bobber = null
	line_mesh = null
	trophies_root = null
	if lantern:
		lantern.queue_free()
		lantern = null
	var town := area_name == "town"
	var layout: Array
	var lights: Array
	match area_name:
		"town":
			layout = MD.TOWN
			lights = MD.TOWN_LIGHTS
			solids = MD.TOWN_SOLIDS
		"cabin":
			layout = MD.CABIN
			lights = MD.CABIN_LIGHTS
			solids = MD.CABIN_SOLIDS
		"lake":
			layout = MD.LAKE
			lights = MD.LAKE_LIGHTS
			solids = MD.LAKE_SOLIDS
		"expedition":
			layout = MD.EXPED
			lights = MD.EXPED_LIGHTS
			solids = MD.EXPED_SOLIDS
		_:
			layout = MD.MINE
			lights = MD.MINE_LIGHTS
			solids = MD.MINE_SOLIDS
	for item in layout:
		var mi := MB.instance(item["m"])
		var p: Array = item["p"]
		mi.position = Vector3(p[0], p[1], p[2])
		mi.rotation_degrees.y = float(item.get("r", 0))
		var s := float(item.get("s", 1.0))
		mi.scale = Vector3(s, s, s)
		area_root.add_child(mi)
		if town and PLACE_MODELS.has(item["m"]):
			# the garden beds are tappable but only the garden sign gets a minimap letter
			# 1.5: the tap target is the model's own footprint, so a bench is small and a hall is big
			var bb: AABB = mi.get_aabb()
			var foot := clampf(maxf(bb.size.x, bb.size.z) * s * 0.5, 0.6, 3.0)
			var ph := clampf(bb.size.y * s * 0.5, 0.5, 1.5)
			pickables.append({"pos": mi.position + Vector3(0, ph, 0), "kind": "place", "id": PLACE_MODELS[item["m"]],
				"nomap": item["m"] == "flower_green", "r": foot, "gate": item["m"] == "duel_gate"})
		if town and item["m"] in ["name_board", "duel_gate", "garden_sign", "tailor_shop"]:
			_name_plate(mi, item["m"])
		if item.has("vein"):
			pickables.append({"pos": mi.position + Vector3(0, 1.0, 0), "kind": "vein", "id": int(item["vein"])})
			vein_nodes[int(item["vein"])] = mi
	if area_name == "expedition":
		var tier := clampi(int(opts.get("tier", 1)), 1, 4)
		var v := MB.instance(VEIN_MODELS[tier])
		var ep: Array = MD.EXPED_VEIN
		v.position = Vector3(ep[0], ep[1], ep[2])
		v.rotation_degrees.y = float(opts.get("floor", 1)) * 47.0
		area_root.add_child(v)
		vein_nodes[tier] = v
	var cave := area_name in ["mine", "lake", "expedition", "hollow"]
	for L in lights:
		var o := OmniLight3D.new()
		var lp: Array = L["p"]
		o.position = Vector3(lp[0], lp[1], lp[2])
		o.light_color = Color(L["c"])
		o.omni_range = float(L["r"]) * (1.4 if cave else 1.0)
		o.light_energy = float(L["e"]) * (2.4 if cave else (1.3 if area_name == "cabin" else 1.0))
		area_root.add_child(o)
		var kind := "fire" if L["c"] in ["#ffb35c", "#ff9a40", "#ffd9a0"] else "crystal"
		flickers.append({"l": o, "base": o.light_energy, "kind": kind, "seed": randf() * 100.0})
		if town and lp[0] == 0 and lp[2] == 0:
			monument_light = o
	env.fog_enabled = true
	env.fog_mode = Environment.FOG_MODE_DEPTH
	env.fog_sun_scatter = 0.0
	env.fog_aerial_perspective = 0.0
	env.fog_density = 1.0
	env.fog_light_energy = 1.0
	if town:
		env.background_mode = Environment.BG_SKY
		# v1.1: a clearer, sunnier town - the haze starts further out over the bigger map
		env.fog_depth_begin = 42.0
		env.fog_depth_end = 95.0
		env.fog_depth_curve = 1.6
		_update_sky(true)
		_spawn_townsfolk()
		_spawn_district_folk()
		_spawn_birds()
		MB.set_snow(0.75 if season == "winter" else 0.0)
	else:
		env.background_mode = Environment.BG_COLOR
		MB.set_snow(0.0)
		sun.light_energy = 0.0 if area_name == "cabin" else 0.35
		sun.light_color = Color("#d8c8b0")
		if area_name == "cabin":
			env.background_color = Color("#1a120c")
			env.ambient_light_color = Color("#b8987a")
			env.ambient_light_energy = 0.8
			env.fog_light_color = Color("#1a120c")
			env.fog_depth_begin = 14.0
			env.fog_depth_end = 30.0
			env.fog_depth_curve = 1.0
		else:
			var deep := float(opts.get("floor", 0))
			# v5.2: lighter caves - the old values made the mine and lake hard to read on a phone
			env.background_color = Color("#14100d") if area_name == "expedition" else Color("#1e1712")
			env.ambient_light_color = Color("#a99a84").darkened(clampf(deep * 0.03, 0.0, 0.4))
			env.ambient_light_energy = 1.9
			env.fog_light_color = env.background_color
			env.fog_depth_begin = maxf(5.0, 11.0 - deep * 0.3)
			env.fog_depth_end = maxf(14.0, 28.0 - deep * 0.6)
			env.fog_depth_curve = 1.2
	env.tonemap_mode = Environment.TONE_MAPPER_FILMIC
	env.tonemap_exposure = (1.0 if town else (1.0 if area_name == "cabin" else 1.25)) * brightness
	_char_light()
	# a warm lamp on the miner's belt so the ground around you is always readable underground
	if headlamp == null:
		headlamp = OmniLight3D.new()
		headlamp.light_color = Color("#ffd9a0")
		headlamp.omni_range = 8.5
		headlamp.light_energy = 1.6
		headlamp.position = Vector3(0, 2.2, 0.6)
		hero.add_child(headlamp)
	headlamp.visible = area_name in ["mine", "lake", "hollow"]
	if area_name in ["mine", "lake", "expedition", "hollow"]:
		# daylight falling down the exit shaft by the ladder
		var shaft := OmniLight3D.new()
		shaft.light_color = Color("#cfe0ff")
		shaft.omni_range = 9.0
		shaft.light_energy = 1.5
		shaft.position = Vector3(0, 4.5, 8.0) if area_name == "mine" else Vector3(6.0, 4.5, 4.8)
		area_root.add_child(shaft)
	env.adjustment_enabled = true
	env.adjustment_brightness = 1.0
	env.adjustment_contrast = 1.03 if town else 1.06
	env.adjustment_saturation = 1.2 if town else 1.05
	if town:
		_build_signs()
		_build_leaders()
		_spawn_merchant()
		_update_rain()
	elif rain:
		rain.emitting = false
		rain.visible = false
	if area_name == "mine":
		# crystals glow brighter at night (by the phone's clock)
		var h := int(Time.get_datetime_dict_from_system()["hour"])
		if h >= 20 or h < 6:
			for f in flickers:
				if f["kind"] == "crystal":
					f["base"] = float(f["base"]) * 1.6
	if area_name == "lake":
		_build_water()
	if area_name == "expedition":
		lantern = OmniLight3D.new()
		lantern.light_color = Color("#ffcf8a")
		lantern.omni_range = 7.0
		lantern.light_energy = 1.6
		lantern.position = Vector3(0.3, 1.6, 0.2)
		hero.add_child(lantern)
	gfx.on_area(area_name, layout)
	_set_weather_visible(town)
	_build_grid({"town": 14.5, "cabin": 3.9}.get(area_name, 8.5))
	var spawn_key: String = {"town": "town_spawn", "cabin": "cabin_spawn", "lake": "lake_spawn", "expedition": "exped_spawn"}.get(area_name, "mine_spawn")
	_place_hero(MD.SPOTS[spawn_key])
	_hold_rod(area_name == "lake")
	if pet != null:
		pet.position = hero.position + Vector3(0.8, 0, 0.8)
	if town and boss_state != "":
		_apply_boss("", false)
	area_ready.emit(area_name)


# v1.1: carved names on the Ultimate Exchange board and over the Sand Duel gate
func _name_plate(mi: Node3D, model: String) -> void:
	var l := Label3D.new()
	l.font_size = 64
	l.outline_size = 10
	l.modulate = Color("#f4d27a")
	l.outline_modulate = Color("#1a120a")
	l.double_sided = true
	if model == "garden_sign":
		# one label per face, so the sign reads right from the Exchange and from inside the garden
		l.text = "FLOWER GARDEN"
		l.pixel_size = 0.0058
		l.position = Vector3(0, 1.55, 0.08)
		l.double_sided = false
		var back := l.duplicate() as Label3D
		back.position = Vector3(0, 1.55, -0.08)
		back.rotation.y = PI
		mi.add_child(back)
	elif model == "tailor_shop":
		l.text = "TAILOR"
		l.pixel_size = 0.0068
		l.position = Vector3(0, 3.55, 2.29)
		l.double_sided = false
	elif model == "name_board":
		l.text = "ULTIMATE EXCHANGE"
		l.pixel_size = 0.0062
		l.position = Vector3(0, 2.3, 0.1)
	else:
		l.text = "SAND DUEL"
		l.pixel_size = 0.0075
		l.position = Vector3(0.6, 3.55, 0)
		l.rotation.y = PI / 2
	mi.add_child(l)


func _vec(a: Array) -> Vector3:
	return Vector3(a[0], a[1], a[2])


func _place_hero(spot: Dictionary) -> void:
	if walking_tween:
		walking_tween.kill()
	_stop_hero_walk()
	hero.position = _vec(spot["p"])
	_face(_vec(spot["look"]))
	cam_yaw = hero.rotation.y
	_snap_camera()


# 1.6 characters: keep skin and cloth out of clipping when the sun and ambient add up past 1
func _char_light() -> void:
	if sun == null or env == null:
		return
	# Painted characters want soft, even light: the town's bright sun plus ambient clipped them on the
	# lit side and left faces muddy in shadow. Lit sides land at the day's brightness, with a flat
	# share of it as fill, so the sun still models the form and lanterns still warm him at night.
	var total: float = maxf(sun.light_energy + env.ambient_light_energy, 0.01)
	var bright := clampf(total / 2.45, 0.3, 1.0)
	var flat := 0.62 * bright
	HeroScript.KIT.set_light({"light_scale": clampf((bright - flat) / total, 0.15, 1.0), "day_fill": flat})


func _face(target: Vector3, who: Node3D = null) -> void:
	var body: Node3D = hero if who == null else who
	var t := Vector3(target.x, body.position.y, target.z)
	if t.distance_to(body.position) > 0.05:
		if body.has_method("cancel_turn"):
			body.cancel_turn()
		body.look_at(t, Vector3.UP)


func spot_for_place(place: String) -> Dictionary:
	if place == "town":
		return MD.SPOTS["town_spawn"]
	return MD.SPOTS.get(PLACES.get(place, ""), MD.SPOTS["town_spawn"])


func spot_for_vein(tier: int) -> Dictionary:
	if area == "expedition":
		return MD.SPOTS["exped_vein"]
	return MD.SPOTS["vein%d" % tier]


func spot(name: String) -> Dictionary:
	return MD.SPOTS.get(name, MD.SPOTS["town_spawn"])


# ------------------------------------------------------------------ sky, day and night
func _update_sky(force: bool = false) -> void:
	if area != "town":
		return
	var d := Time.get_datetime_dict_from_system()
	var h := float(d["hour"]) + float(d["minute"]) / 60.0
	if debug_hour >= 0.0:
		h = debug_hour
	var elev := sin((h - 6.0) / 24.0 * TAU)            # -1 midnight, 0 at 6:00 and 18:00, 1 at noon
	var day := clampf(elev * 2.5 + 0.35, 0.0, 1.0)
	night = 1.0 - clampf(elev * 4.0 + 0.6, 0.0, 1.0)
	var dusk := clampf(1.0 - absf(elev) * 4.0, 0.0, 1.0)
	# v5.5.1: a bright moonlit night - still clearly night, but everything stays easy to see on a phone
	var zen := Color("#22305a").lerp(Color("#4f8ad0"), day)
	var hor := Color("#3d4c72").lerp(Color("#b8d0e0"), day).lerp(Color("#e0956a"), dusk * 0.55)
	sky_mat.set_shader_parameter("zenith", zen)
	sky_mat.set_shader_parameter("horizon", hor)
	sky_mat.set_shader_parameter("ground", hor.darkened(0.45))
	sky_mat.set_shader_parameter("night", night)
	sky_mat.set_shader_parameter("cloud_col", Color("#5a6684").lerp(Color("#fff8ee"), day).lerp(Color("#f0b090"), dusk * 0.5))
	sky_mat.set_shader_parameter("cloud_cover", 0.9 if season == "winter" else 0.72)
	var az := (h / 24.0) * TAU
	var sun_dir := Vector3(sin(az) * 0.8, maxf(elev, -0.2), -cos(az) * 0.6).normalized()
	sky_mat.set_shader_parameter("sun_dir", sun_dir)
	# at night the moon takes over: a cool light from high in the sky, so shapes keep their shading
	var light_dir := sun_dir if elev > -0.05 else Vector3(-0.35, 0.8, 0.45).normalized()
	sun.look_at_from_position(light_dir * 10.0, Vector3.ZERO, Vector3.UP if absf(light_dir.y) < 0.95 else Vector3.FORWARD)
	var sun_e := clampf(elev * 2.0 + 0.15, 0.0, 1.3)
	var moon_e := 0.75 * night
	sun.light_energy = maxf(sun_e, moon_e)
	sun.light_color = Color("#ffb070").lerp(Color("#fff0d6"), clampf(elev * 3.0, 0.0, 1.0)) if sun_e >= moon_e else Color("#b8c8f0")
	# v1.1: high, warm ambient light so the shaded sides stay bright (the classic flat-lit look)
	env.ambient_light_color = Color("#8a98c4").lerp(Color("#d8d2bc"), day)
	env.ambient_light_energy = lerpf(1.0, 1.15, day)
	env.tonemap_exposure = (1.0 + 0.2 * night) * brightness
	env.fog_light_color = hor
	gfx.on_sky(hor, day, night, dusk)
	_char_light()
	for f in flickers:
		if f["kind"] == "fire":
			f["base_now"] = float(f["base"]) * (1.0 + night * 0.9)


# ------------------------------------------------------------------ weather
func set_season(s: String) -> void:
	season = s
	if weather:
		weather.queue_free()
		weather = null
	if s == "winter" or s == "fall" or s == "spring":
		weather = CPUParticles3D.new()
		weather.amount = 180 if s == "winter" else 40
		weather.lifetime = 6.0
		weather.preprocess = 6.0
		weather.emission_shape = CPUParticles3D.EMISSION_SHAPE_BOX
		weather.emission_box_extents = Vector3(14, 0.5, 14)
		weather.direction = Vector3(0.2, -1, 0.1)
		weather.spread = 15.0
		weather.gravity = Vector3(0, -1.2 if s == "winter" else -0.8, 0)
		weather.initial_velocity_min = 0.4
		weather.initial_velocity_max = 1.0
		var qm := QuadMesh.new()
		qm.size = Vector2(0.08, 0.08) if s == "winter" else Vector2(0.14, 0.1)
		var mat := StandardMaterial3D.new()
		mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		mat.billboard_mode = BaseMaterial3D.BILLBOARD_PARTICLES
		mat.albedo_color = {"winter": Color("#f4f8ff"), "fall": Color("#c8682a"), "spring": Color("#f0b8c8")}[s]
		qm.material = mat
		weather.mesh = qm
		weather.angular_velocity_min = -90.0
		weather.angular_velocity_max = 90.0
		add_child(weather)
	if area != "":
		_set_weather_visible(area == "town")
		if area == "town":
			MB.set_snow(0.75 if s == "winter" else 0.0)
			_update_sky(true)


func _set_weather_visible(on: bool) -> void:
	if weather:
		weather.visible = on
		weather.emitting = on


# ------------------------------------------------------------------ network flare
# Called by the app every time this phone's heartbeat is accepted by the network.
func network_flare() -> void:
	flare_boost = 1.0


# ------------------------------------------------------------------ townsfolk + birds
func _spawn_townsfolk() -> void:
	var rng := RandomNumberGenerator.new()
	rng.seed = 2007
	for i in range(5):
		var n = Person.make()
		area_root.add_child(n)
		n.build(HeroScript.random_look(rng), "starter")
		var w: Array = MD.WANDER[i * 2 % MD.WANDER.size()]
		n.position = Vector3(w[0], 0, w[2])
		n.scale = Vector3.ONE * rng.randf_range(0.92, 1.05)
		npcs.append({"n": n, "wait": rng.randf_range(0.5, 4.0), "busy": false})


func _npc_step(npc: Dictionary, delta: float) -> void:
	var n: Node3D = npc["n"]
	if npc["busy"]:
		# 1.4: townsfolk step along their path each frame and give way to anyone in front
		if _step_walker(npc, delta, false):
			npc["busy"] = false
			npc["wait"] = randf_range(2.0, 7.0)
			n.set_walking(false)
			if randf() < 0.3:
				n.emote(["wave", "laugh", "flex"][randi() % 3])
		return
	npc["wait"] = float(npc["wait"]) - delta
	if npc["wait"] > 0.0:
		return
	var w: Array = MD.WANDER[randi() % MD.WANDER.size()]
	var pts := _path_between(Vector2(n.position.x, n.position.z), Vector2(w[0], w[2]), n)
	if pts.is_empty():
		npc["wait"] = 2.0
		return
	npc["busy"] = true
	npc["pts"] = pts
	npc["goal"] = pts[pts.size() - 1]
	npc["speed"] = 1.6
	npc["hold"] = 0.0
	npc["cd"] = 0.0
	npc["paused"] = false
	n.set_walking(true)


func _spawn_birds() -> void:
	for i in range(4):
		var b := MB.instance("bird")
		area_root.add_child(b)
		birds.append({"n": b, "r": randf_range(9.0, 18.0), "h": randf_range(10.0, 14.0), "a": randf() * TAU,
			"s": randf_range(0.25, 0.45) * (1 if i % 2 == 0 else -1), "c": Vector3(randf_range(-6, 6), 0, randf_range(-6, 6))})


# ------------------------------------------------------------------ pets
func set_pet(kind: String) -> void:
	if pet != null:
		pet.queue_free()
		pet = null
	pet_kind = kind
	if kind == "":
		return
	pet = Node3D.new()
	add_child(pet)
	pet.add_child(MB.instance("pet_" + kind))
	if kind == "bat":
		for side in [-1, 1]:
			var w := MB.instance("pet_bat_wing")
			w.name = "wing_l" if side < 0 else "wing_r"
			w.scale = Vector3(side, 1, 1)
			w.position = Vector3(0.06 * side, 0.04, 0)
			pet.add_child(w)
	if kind == "sprite":
		var l := OmniLight3D.new()
		l.light_color = Color("#5fe0cf")
		l.omni_range = 2.0
		l.light_energy = 0.7
		pet.add_child(l)
	pet.position = hero.position + Vector3(0.8, 0, 0.8)


func _pet_step(delta: float) -> void:
	if pet == null or hero == null:
		return
	pet_t += delta
	var side: Vector3 = hero.global_transform.basis.x
	var back: Vector3 = hero.global_transform.basis.z
	var goal: Vector3 = hero.position + side * 0.7 + back * 0.6
	var fly := pet_kind != "golem"
	goal.y = (1.1 + sin(pet_t * 2.2) * 0.15) if fly else 0.0
	var d := pet.position.distance_to(goal)
	if d > 0.15:
		pet.position = pet.position.lerp(goal, clampf(delta * (2.0 + d), 0.0, 1.0))
		var flat := Vector3(goal.x, pet.position.y, goal.z)
		if flat.distance_to(pet.position) > 0.2:
			pet.look_at(flat, Vector3.UP)
	if pet_kind == "golem":
		pet.rotation.z = sin(pet_t * 9.0) * 0.08 * clampf(d * 2.0, 0.0, 1.0)
	elif pet_kind == "bat":
		var f := sin(pet_t * 18.0) * 0.8
		var wl = pet.get_node_or_null("wing_l")
		var wr = pet.get_node_or_null("wing_r")
		if wl:
			wl.rotation.z = f
			wr.rotation.z = -f
	elif pet_kind == "sprite":
		pet.rotation.y += delta * 2.0


# ------------------------------------------------------------------ mining effects
func _burst(pos: Vector3, color: Color, amount: int, speed: float, size: float, glow: bool, life: float = 0.7) -> void:
	var p := CPUParticles3D.new()
	p.one_shot = true
	p.explosiveness = 0.95
	p.amount = amount
	p.lifetime = life
	p.direction = Vector3(0, 1, 0)
	p.spread = 70.0
	p.initial_velocity_min = speed * 0.5
	p.initial_velocity_max = speed
	p.gravity = Vector3(0, -9.0, 0) if not glow else Vector3(0, -3.0, 0)
	p.scale_amount_min = 0.6
	p.scale_amount_max = 1.2
	var bm := BoxMesh.new()
	bm.size = Vector3(size, size, size)
	var m := StandardMaterial3D.new()
	m.albedo_color = color
	if glow:
		m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	bm.material = m
	p.mesh = bm
	p.position = pos
	area_root.add_child(p)
	p.emitting = true
	var tw := p.create_tween()
	tw.tween_interval(life + 0.4)
	tw.tween_callback(p.queue_free)


func _vein_point(tier: int) -> Vector3:
	var v = vein_nodes.get(tier)
	if v == null:
		return hero.position + (-hero.global_transform.basis.z) * 1.4 + Vector3(0, 0.9, 0)
	return (v as Node3D).position + Vector3(0, 0.9, 0) + (hero.position - (v as Node3D).position).normalized() * 0.8


# quality: "perfect" / "great" / "good" / "miss"
func hit_fx(tier: int, quality: String) -> void:
	var at := _vein_point(tier)
	if quality == "miss":
		_burst(at, CHIP_COLORS.get(tier, Color("#55524c")), 4, 2.0, 0.05, false)
		shake = maxf(shake, 0.02)
		return
	var big := quality == "perfect"
	_burst(at, CHIP_COLORS.get(tier, Color("#55524c")), 18 if big else 10, 4.5 if big else 3.2, 0.09, false)
	_burst(at, Color("#ffd36b"), 16 if big else 6, 5.5 if big else 3.5, 0.035, true, 0.45)
	if tier >= 3:
		_burst(at, ORE_COLORS[tier], 10 if big else 5, 3.0, 0.06, true, 0.8)
	shake = maxf(shake, {"perfect": 0.16, "great": 0.09, "good": 0.05}.get(quality, 0.03))
	if big:
		var fl := OmniLight3D.new()
		fl.light_color = Color("#ffe0a0")
		fl.omni_range = 4.0
		fl.light_energy = 3.0
		fl.position = at
		area_root.add_child(fl)
		var tw := fl.create_tween()
		tw.tween_property(fl, "light_energy", 0.0, 0.25)
		tw.tween_callback(fl.queue_free)
	var v = vein_nodes.get(tier)
	if v != null:
		var tw2 := create_tween()
		var base: Vector3 = (v as Node3D).position
		tw2.tween_property(v, "position", base + Vector3(randf_range(-0.05, 0.05), 0, randf_range(-0.05, 0.05)), 0.04)
		tw2.tween_property(v, "position", base, 0.06)


# Health left as a fraction: the vein shrinks a little and cracks pile up at its base.
func vein_damage(tier: int, frac: float) -> void:
	var v = vein_nodes.get(tier)
	if v == null:
		return
	var s := lerpf(0.86, 1.0, clampf(frac, 0.0, 1.0))
	(v as Node3D).scale = Vector3(s, s, s)
	var want := int((1.0 - clampf(frac, 0.0, 1.0)) * 5.0)
	var have: Array = vein_cracks.get(tier, [])
	while have.size() < want:
		var r := MB.instance("rock%d" % (have.size() % 3))
		var a := randf() * TAU
		r.position = (v as Node3D).position + Vector3(cos(a) * 1.15, -0.1, sin(a) * 1.15)
		r.scale = Vector3.ONE * randf_range(0.18, 0.3)
		area_root.add_child(r)
		have.append(r)
	vein_cracks[tier] = have


func vein_cleared(tier: int) -> void:
	var at := _vein_point(tier)
	_burst(at, CHIP_COLORS.get(tier, Color("#55524c")), 30, 6.0, 0.12, false, 1.0)
	_burst(at, ORE_COLORS.get(tier, Color.WHITE), 20, 5.0, 0.07, true, 1.0)
	shake = 0.25
	for r in vein_cracks.get(tier, []):
		if is_instance_valid(r):
			r.queue_free()
	vein_cracks[tier] = []
	var v = vein_nodes.get(tier)
	if v != null:
		# depleted: the vein is gone, a grey stump is left, then fresh ore grows back
		var vn := v as Node3D
		vn.visible = false
		var stump := MB.instance("rock%d" % (tier % 3))
		stump.position = vn.position + Vector3(0, -0.05, 0)
		stump.scale = Vector3(0.55, 0.4, 0.55)
		area_root.add_child(stump)
		float_text(vn.position + Vector3(0, 1.0, 0), "Vein cleared!", Color("#ffd36b"), 2, 0.6, 1.3)
		var tw := create_tween()
		tw.tween_interval(1.1)
		tw.tween_callback(func():
			if is_instance_valid(stump):
				stump.queue_free()
			if is_instance_valid(vn):
				vn.visible = true
				vn.scale = Vector3(0.25, 0.25, 0.25)
				_burst(vn.position + Vector3(0, 0.9, 0), ORE_COLORS.get(tier, Color.WHITE), 12, 2.0, 0.05, true, 0.8))
		tw.tween_property(vn, "scale", Vector3.ONE, 0.7).set_trans(Tween.TRANS_BACK).set_ease(Tween.EASE_OUT)
	hero.cheer()


# Small chunks of ore fly from the vein up to the top of the screen (the ore counter).
func ore_fly(tier: int, count: int) -> void:
	var at := _vein_point(tier)
	for i in range(clampi(count, 1, 8)):
		var bm := BoxMesh.new()
		bm.size = Vector3(0.12, 0.12, 0.12)
		var m := StandardMaterial3D.new()
		m.albedo_color = ORE_COLORS.get(tier, Color.WHITE)
		m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		bm.material = m
		var mi := MeshInstance3D.new()
		mi.mesh = bm
		mi.position = at
		area_root.add_child(mi)
		var target := camera.project_position(Vector2(120 + i * 18, 150), 2.5)
		mi.set_meta("t", target)
		var mid := at.lerp(target, 0.5) + Vector3(randf_range(-0.6, 0.6), 1.2, randf_range(-0.6, 0.6))
		var tw := mi.create_tween()
		tw.tween_interval(i * 0.05)
		tw.tween_property(mi, "position", mid, 0.25).set_ease(Tween.EASE_OUT)
		tw.parallel().tween_property(mi, "rotation", Vector3(3, 2, 1), 0.5)
		tw.tween_property(mi, "position", target, 0.3).set_ease(Tween.EASE_IN)
		tw.parallel().tween_property(mi, "scale", Vector3(0.3, 0.3, 0.3), 0.3)
		tw.tween_callback(mi.queue_free)


func set_hidden_vein(tier: int) -> void:
	hidden_tier = tier
	if hidden_fx:
		hidden_fx.queue_free()
		hidden_fx = null
	var v = vein_nodes.get(tier)
	if tier <= 0 or v == null:
		return
	hidden_fx = CPUParticles3D.new()
	hidden_fx.amount = 24
	hidden_fx.lifetime = 1.4
	hidden_fx.emission_shape = CPUParticles3D.EMISSION_SHAPE_SPHERE
	hidden_fx.emission_sphere_radius = 1.2
	hidden_fx.gravity = Vector3(0, 0.6, 0)
	var qm := QuadMesh.new()
	qm.size = Vector2(0.07, 0.07)
	var m := StandardMaterial3D.new()
	m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	m.billboard_mode = BaseMaterial3D.BILLBOARD_PARTICLES
	m.albedo_color = Color("#ffe27a")
	qm.material = m
	hidden_fx.mesh = qm
	hidden_fx.position = (v as Node3D).position + Vector3(0, 1.0, 0)
	area_root.add_child(hidden_fx)


# Streak flame on the pickaxe: 0 = off, grows with the combo.
func set_combo(level: int) -> void:
	if combo_fx and is_instance_valid(combo_fx):
		combo_fx.queue_free()
	combo_fx = null
	if level <= 0 or not hero.parts.has("pickaxe"):
		return
	combo_fx = CPUParticles3D.new()
	combo_fx.amount = 8 + level * 6
	combo_fx.lifetime = 0.5
	combo_fx.direction = Vector3(0, 1, 0)
	combo_fx.spread = 20.0
	combo_fx.gravity = Vector3(0, 2.5, 0)
	combo_fx.initial_velocity_min = 0.2
	combo_fx.initial_velocity_max = 0.6
	combo_fx.emission_shape = CPUParticles3D.EMISSION_SHAPE_SPHERE
	combo_fx.emission_sphere_radius = 0.08
	var qm := QuadMesh.new()
	qm.size = Vector2(0.06 + level * 0.015, 0.06 + level * 0.015)
	var m := StandardMaterial3D.new()
	m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	m.billboard_mode = BaseMaterial3D.BILLBOARD_PARTICLES
	m.albedo_color = Color("#ff8a2a") if level < 4 else Color("#7fe3d3")
	qm.material = m
	combo_fx.mesh = qm
	combo_fx.position = Vector3(0, 0.78, 0)
	hero.parts["pickaxe"].add_child(combo_fx)


# Payday: a shower of coins around the hero.
func coin_shower() -> void:
	var p := CPUParticles3D.new()
	p.one_shot = true
	p.explosiveness = 0.4
	p.amount = 40
	p.lifetime = 1.6
	p.emission_shape = CPUParticles3D.EMISSION_SHAPE_SPHERE
	p.emission_sphere_radius = 1.2
	p.gravity = Vector3(0, -6.0, 0)
	p.initial_velocity_min = 0.5
	p.initial_velocity_max = 1.5
	p.angular_velocity_min = -360.0
	p.angular_velocity_max = 360.0
	var cm := CylinderMesh.new()
	cm.top_radius = 0.07
	cm.bottom_radius = 0.07
	cm.height = 0.02
	cm.radial_segments = 8
	var m := StandardMaterial3D.new()
	m.albedo_color = Color("#e8b04a")
	m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	cm.material = m
	p.mesh = cm
	p.position = hero.position + Vector3(0, 3.0, 0)
	add_child(p)
	p.emitting = true
	flare_boost = 1.0
	var tw := p.create_tween()
	tw.tween_interval(2.2)
	tw.tween_callback(p.queue_free)


func set_lantern(frac: float) -> void:
	if lantern:
		lantern.light_energy = lerpf(0.35, 1.6, clampf(frac, 0.0, 1.0))
		lantern.omni_range = lerpf(3.0, 7.0, clampf(frac, 0.0, 1.0))


# ------------------------------------------------------------------ fishing
func _build_water() -> void:
	water = MeshInstance3D.new()
	var pm := PlaneMesh.new()
	var r: float = MD.LAKE_WATER["radius"]
	pm.size = Vector2(r * 2.2, r * 2.2)
	pm.subdivide_width = 12
	pm.subdivide_depth = 12
	var m := ShaderMaterial.new()
	m.shader = WATER_SHADER
	pm.material = m
	water.mesh = pm
	var c: Array = MD.LAKE_WATER["center"]
	water.position = Vector3(c[0], 0.06, c[1])
	area_root.add_child(water)


func _hold_rod(on: bool) -> void:
	if not hero.parts.has("pickaxe"):
		return
	if hero.has_method("rod_tip"):
		# paper: the rod is a drawn tool piece in the hand
		if on:
			hero.set_tool("rod")
		elif hero.tool == "rod":
			hero.set_tool("pickaxe")
		return
	hero.parts["pickaxe"].visible = not on
	if on and rod == null:
		rod = MeshInstance3D.new()
		var cm := CylinderMesh.new()
		cm.top_radius = 0.008
		cm.bottom_radius = 0.02
		cm.height = 1.6
		var m := StandardMaterial3D.new()
		m.albedo_color = Color("#6b4a2b")
		cm.material = m
		rod.mesh = cm
		rod.position = Vector3(0, -0.3, -0.55)
		rod.rotation.x = -1.2
		hero.parts["forearm_r" if hero.parts.has("forearm_r") else "arm_r"].add_child(rod)
	if rod:
		rod.visible = on


func _rod_tip() -> Vector3:
	if hero.has_method("rod_tip"):
		return hero.rod_tip()
	if rod == null:
		return hero.position + Vector3(0, 1.5, 0)
	return rod.global_transform * Vector3(0, 0.8, 0)


func cast_line() -> void:
	if bobber:
		bobber.queue_free()
	bobber = Node3D.new()
	var sm := SphereMesh.new()
	sm.radius = 0.06
	sm.height = 0.12
	var m := StandardMaterial3D.new()
	m.albedo_color = Color("#d83a2a")
	m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	sm.material = m
	var mi := MeshInstance3D.new()
	mi.mesh = sm
	bobber.add_child(mi)
	area_root.add_child(bobber)
	var lm := MeshInstance3D.new()
	line_mesh = ImmediateMesh.new()
	lm.mesh = line_mesh
	var lmat := StandardMaterial3D.new()
	lmat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	lmat.albedo_color = Color("#e8e0d0")
	lm.material_override = lmat
	area_root.add_child(lm)
	bobber.position = _rod_tip()
	var land := Vector3(randf_range(-0.6, 0.6), 0.1, -2.6 - randf() * 1.2)
	var tw := create_tween()
	tw.tween_property(hero.parts["arm_r"], "rotation:x", deg_to_rad(150), 0.15)
	tw.tween_property(hero.parts["arm_r"], "rotation:x", deg_to_rad(40), 0.12)
	tw.parallel().tween_property(bobber, "position", (bobber.position + land) * 0.5 + Vector3(0, 1.4, 0), 0.25)
	tw.tween_property(bobber, "position", land, 0.3).set_ease(Tween.EASE_IN)


func bobber_bite() -> void:
	if bobber == null:
		return
	var y := bobber.position.y
	var tw := create_tween()
	for i in range(3):
		tw.tween_property(bobber, "position:y", y - 0.12, 0.08)
		tw.tween_property(bobber, "position:y", y, 0.1)
	_burst(bobber.position, Color("#9ff3e6"), 8, 1.6, 0.04, true, 0.5)


func reel(caught: bool) -> void:
	if bobber == null:
		return
	if caught:
		var f := MB.instance("trophy_fish")
		f.position = bobber.position
		area_root.add_child(f)
		var tw := f.create_tween()
		tw.tween_property(f, "position", hero.position + Vector3(0, 2.2, 0), 0.5).set_trans(Tween.TRANS_QUAD).set_ease(Tween.EASE_OUT)
		tw.parallel().tween_property(f, "rotation:y", TAU * 2, 0.5)
		tw.tween_interval(0.6)
		tw.tween_callback(f.queue_free)
		_burst(bobber.position, Color("#9ff3e6"), 14, 3.0, 0.05, true, 0.6)
	var tw2 := create_tween()
	tw2.tween_property(bobber, "position", _rod_tip(), 0.35)
	tw2.tween_callback(func():
		if bobber:
			bobber.queue_free()
			bobber = null
		if line_mesh:
			line_mesh.clear_surfaces())
	tw2.tween_property(hero.parts["arm_r"], "rotation:x", deg_to_rad(8), 0.2)


# ------------------------------------------------------------------ cabin trophies
func set_trophies(shelves: Array) -> void:
	if trophies_root:
		trophies_root.queue_free()
	trophies_root = Node3D.new()
	area_root.add_child(trophies_root)
	for i in range(mini(shelves.size(), MD.SHELF_SLOTS.size())):
		var t = shelves[i]
		if t == null or typeof(t) != TYPE_DICTIONARY:
			continue
		var id := str(t.get("id", ""))
		var model := "trophy_badge"
		if id.begins_with("fish:"):
			model = "trophy_fish"
		elif id.begins_with("gem:"):
			var g := id.substr(4)
			model = "trophy_gem_" + ("void" if g == "voidstone" else g)
		elif id.begins_with("pet:"):
			model = "pet_" + id.substr(4)
		var mi := MB.instance(model)
		var s: Array = MD.SHELF_SLOTS[i]
		mi.position = Vector3(s[0], s[1], s[2])
		trophies_root.add_child(mi)


# ------------------------------------------------------------------ intro fly-through
func play_intro() -> void:
	cinematic = true
	input_enabled = false
	var pts := [Vector3(0, 30, 40), Vector3(26, 18, 10), Vector3(14, 9, -20), Vector3(-8, 6, -16), Vector3(0, 5.2, 13.9)]
	var looks := [Vector3(0, 0, 0), Vector3(0, 2, 0), Vector3(0, 1, -10), Vector3(0, 1.5, -13), Vector3(0, 1, 6.5)]
	camera.position = pts[0]
	camera.look_at(looks[0], Vector3.UP)
	var tw := create_tween()
	for i in range(1, pts.size()):
		var a: Vector3 = looks[i - 1]
		var b: Vector3 = looks[i]
		var from: Vector3 = pts[i - 1]
		var to: Vector3 = pts[i]
		tw.tween_method(func(t: float):
			camera.position = from.lerp(to, t)
			camera.look_at(a.lerp(b, t), Vector3.UP), 0.0, 1.0, 2.2).set_trans(Tween.TRANS_SINE).set_ease(Tween.EASE_IN_OUT)
	await tw.finished
	cinematic = false
	input_enabled = true
	intro_finished.emit()


# ------------------------------------------------------------------ solid objects + paths
func _blocked(p: Vector2, pad: float = HERO_PAD) -> bool:
	for s in solids:
		var d := p - Vector2(float(s[0]), float(s[1]))
		if s.size() == 3:
			if d.length() < float(s[2]) + pad:
				return true
		else:
			var r := float(s[4])
			var lx := d.x * cos(r) - d.y * sin(r)
			var lz := d.x * sin(r) + d.y * cos(r)
			if absf(lx) < float(s[2]) + pad and absf(lz) < float(s[3]) + pad:
				return true
	return false


func _build_grid(limit: float) -> void:
	walk_limit = limit
	if area == "town":
		walk_shapes = MD.TOWN_WALK
	elif area == "cabin":
		walk_shapes = [["b", -limit, -limit, limit, limit]]
	else:
		walk_shapes = [["c", 0.0, 0.0, limit]]
	var lo := Vector2(1e9, 1e9)
	var hi := Vector2(-1e9, -1e9)
	for sh in walk_shapes:
		if sh[0] == "c":
			lo = lo.min(Vector2(float(sh[1]) - float(sh[3]), float(sh[2]) - float(sh[3])))
			hi = hi.max(Vector2(float(sh[1]) + float(sh[3]), float(sh[2]) + float(sh[3])))
		else:
			lo = lo.min(Vector2(float(sh[1]), float(sh[2])))
			hi = hi.max(Vector2(float(sh[3]), float(sh[4])))
	grid_min = lo - Vector2.ONE
	grid_half = maxf(hi.x - lo.x, hi.y - lo.y) * 0.5 + 1.0
	grid_n = int(ceil((hi.x - lo.x + 2.0) / CELL)) + 1
	grid_nz = int(ceil((hi.y - lo.y + 2.0) / CELL)) + 1
	astar = AStarGrid2D.new()
	astar.region = Rect2i(0, 0, grid_n, grid_nz)
	astar.cell_size = Vector2(CELL, CELL)
	astar.diagonal_mode = AStarGrid2D.DIAGONAL_MODE_ONLY_IF_NO_OBSTACLES
	astar.update()
	for i in range(grid_n):
		for k in range(grid_nz):
			if not _walkable(_cell_pos(Vector2i(i, k))):
				astar.set_point_solid(Vector2i(i, k), true)
	# solid objects: only test the cells under each object's bounding square (fast on phones)
	for s in solids:
		var c := Vector2(float(s[0]), float(s[1]))
		var rad: float = (float(s[2]) if s.size() == 3 else Vector2(float(s[2]), float(s[3])).length()) + HERO_PAD + CELL
		var a := _cell_of(c - Vector2(rad, rad))
		var b := _cell_of(c + Vector2(rad, rad))
		for i in range(a.x, b.x + 1):
			for k in range(a.y, b.y + 1):
				var q := Vector2i(i, k)
				if not astar.is_point_solid(q) and _blocked_by(s, _cell_pos(q), HERO_PAD):
					astar.set_point_solid(q, true)


func _walkable(p: Vector2) -> bool:
	for sh in walk_shapes:
		if sh[0] == "c":
			if p.distance_to(Vector2(float(sh[1]), float(sh[2]))) <= float(sh[3]):
				return true
		elif p.x >= float(sh[1]) and p.x <= float(sh[3]) and p.y >= float(sh[2]) and p.y <= float(sh[4]):
			return true
	return false


func _blocked_by(s: Array, p: Vector2, pad: float) -> bool:
	var d := p - Vector2(float(s[0]), float(s[1]))
	if s.size() == 3:
		return d.length() < float(s[2]) + pad
	var r := float(s[4])
	var lx := d.x * cos(r) - d.y * sin(r)
	var lz := d.x * sin(r) + d.y * cos(r)
	return absf(lx) < float(s[2]) + pad and absf(lz) < float(s[3]) + pad


func _cell_pos(c: Vector2i) -> Vector2:
	return grid_min + Vector2(c.x * CELL, c.y * CELL)


func _cell_of(p: Vector2) -> Vector2i:
	var c := Vector2i(roundi((p.x - grid_min.x) / CELL), roundi((p.y - grid_min.y) / CELL))
	return Vector2i(clampi(c.x, 0, grid_n - 1), clampi(c.y, 0, grid_nz - 1))


# Nearest walkable cell (searching outward in rings). With toward, ties go to the side
# nearest that point (so you stop on your side of a person, not behind them); soft also
# keeps clear of other live players.
func _free_cell(c: Vector2i, toward = null, soft: bool = false) -> Vector2i:
	if not astar.is_point_solid(c) and not (soft and _near_soft(_cell_pos(c))):
		return c
	for r in range(1, 24):
		var best := Vector2i(-1, -1)
		var best_d := 1e9
		for i in range(-r, r + 1):
			for k in range(-r, r + 1):
				if maxi(absi(i), absi(k)) != r:
					continue
				var q := c + Vector2i(i, k)
				if q.x < 0 or q.y < 0 or q.x >= grid_n or q.y >= grid_nz or astar.is_point_solid(q):
					continue
				if soft and _near_soft(_cell_pos(q)):
					continue
				var d := Vector2(i, k).length()
				if toward != null:
					d += 0.12 * _cell_pos(q).distance_to(toward)
				if d < best_d:
					best_d = d
					best = q
		if best.x >= 0:
			return best
	return c


func _clear_line(a: Vector2, b: Vector2) -> bool:
	var steps := int(ceil(a.distance_to(b) / 0.2))
	for i in range(1, steps + 1):
		var p := a.lerp(b, float(i) / float(steps))
		# v1.1: test the walk grid (solids already padded) instead of every object: fast on phones
		if not _walkable(p) or astar.is_point_solid(_cell_of(p)):
			return false
	return true


# Waypoints (x/z) from start to target, going around anything solid. 1.4: people count as
# solid too. walker is who is walking (they do not block themselves).
func _path_between(start: Vector2, target: Vector2, walker: Node3D = null) -> Array:
	var marked := _mark_people(start, walker)
	var out := _path_cells(start, target, walker == hero)
	for q in marked:
		astar.set_point_solid(q, false)
	return out


func _path_cells(start: Vector2, target: Vector2, soft: bool) -> Array:
	var goal := target
	var goal_cell := _cell_of(goal)
	if astar.is_point_solid(goal_cell) or _blocked(goal) or not _walkable(goal) or (soft and _near_soft(goal)):
		goal_cell = _free_cell(goal_cell, start, soft)
		goal = _cell_pos(goal_cell)
	if _clear_line(start, goal):
		return [goal]
	var ids: Array = astar.get_id_path(_free_cell(_cell_of(start)), goal_cell)
	if ids.is_empty():
		return [goal] if not _blocked(goal) and not astar.is_point_solid(goal_cell) else []
	var pts: Array = []
	for c in ids:
		pts.append(_cell_pos(c))
	pts.append(goal)
	var out: Array = []
	var cur := start
	var i := 0
	while i < pts.size():
		var j := pts.size() - 1
		while j > i and not _clear_line(cur, pts[j]):
			j -= 1
		out.append(pts[j])
		cur = pts[j]
		i = j + 1
	return out


# Everyone who stands in the way: townsfolk, district folk (clerks, healer, duellists,
# mannequins), the merchant, and the hero. Other live players are soft and not in here.
func _people(except: Node3D) -> Array:
	var out: Array = []
	for n in district_folk:
		if is_instance_valid(n) and n != except:
			out.append(Vector2(n.position.x, n.position.z))
	for npc in npcs:
		var n = npc["n"]
		if is_instance_valid(n) and n != except:
			out.append(Vector2(n.position.x, n.position.z))
	if merchant != null and is_instance_valid(merchant) and merchant != except:
		out.append(Vector2(merchant.position.x, merchant.position.z))
	if hero != null and hero != except:
		out.append(Vector2(hero.position.x, hero.position.z))
	return out


# Blocks the walk-grid cells around each person for one path search; returns them so the
# caller can free them again. Cells right by the walker's own feet stay open.
func _mark_people(start: Vector2, walker: Node3D) -> Array:
	var marked: Array = []
	if astar == null:
		return marked
	for p in _people(walker):
		var a := _cell_of(p - Vector2(BODY_GAP, BODY_GAP))
		var b := _cell_of(p + Vector2(BODY_GAP, BODY_GAP))
		for i in range(a.x, b.x + 1):
			for k in range(a.y, b.y + 1):
				var q := Vector2i(i, k)
				var cp := _cell_pos(q)
				if astar.is_point_solid(q) or cp.distance_to(p) >= BODY_GAP or cp.distance_to(start) < 0.45:
					continue
				astar.set_point_solid(q, true)
				marked.append(q)
	return marked


func _near_soft(p: Vector2) -> bool:
	for n in soft_bodies:
		if is_instance_valid(n) and p.distance_to(Vector2(n.position.x, n.position.z)) < SOFT_GAP:
			return true
	for nm in fighters:
		var n = fighters[nm]["n"]
		if is_instance_valid(n) and p.distance_to(Vector2(n.position.x, n.position.z)) < SOFT_GAP:
			return true
	return false


# Other live players (1.4 worlds): you can walk through them, but a tap never leaves you
# standing inside one. Call with each player's Node3D when it appears.
func add_player_body(n: Node3D) -> void:
	if not soft_bodies.has(n):
		soft_bodies.append(n)


func remove_player_body(n: Node3D) -> void:
	soft_bodies.erase(n)


# Is a person standing right in front of this walker, on the way to next?
func _someone_ahead(n: Node3D, at: Vector2, next: Vector2) -> bool:
	var dir := next - at
	if dir.length() < 0.01:
		return false
	dir = dir.normalized()
	for p in _people(n):
		var v: Vector2 = p - at
		var l := v.length()
		if l < BUMP_GAP and v.dot(dir) > 0.3 * l:
			return true
	return false


# Moves one walker along its waypoints for this frame. If someone steps in front, the hero
# goes around them; townsfolk wait a moment first (they give way to you), then go around.
# Returns true when the walk is over (arrived, or boxed in for too long).
func _step_walker(w: Dictionary, delta: float, is_hero: bool) -> bool:
	var n: Node3D = w["n"]
	var pts: Array = w["pts"]
	if pts.is_empty() or not is_instance_valid(n):
		return true
	var at := Vector2(n.position.x, n.position.z)
	w["cd"] = float(w["cd"]) - delta
	if _someone_ahead(n, at, pts[0]):
		w["hold"] = float(w["hold"]) + delta
		if float(w["cd"]) <= 0.0 and (is_hero or float(w["hold"]) > 1.2):
			w["cd"] = 0.5
			var np := _path_between(at, w["goal"], n)
			if not np.is_empty() and not _someone_ahead(n, at, np[0]):
				w["pts"] = np
				pts = np
				w["hold"] = 0.0
				if is_hero:
					hero_moved.emit(np.duplicate(), float(w["speed"]))   # 1.4: others see the new way round
		if float(w["hold"]) > 0.0:
			if not w.get("paused", false):
				w["paused"] = true
				n.set_walking(false)
			return float(w["hold"]) > (3.0 if is_hero else 4.0)
	else:
		w["hold"] = 0.0
	if w.get("paused", false):
		w["paused"] = false
		n.set_walking(true, float(w["speed"]))
	var step := float(w["speed"]) * delta
	while step > 0.0 and not pts.is_empty():
		var q: Vector2 = pts[0]
		var d := at.distance_to(q)
		if d > 0.05:
			if n.has_method("turn_toward") and n.skinned:
				# 1.6: turn smoothly toward the next point instead of snapping
				n.turn_toward(atan2(-(q.x - at.x), -(q.y - at.y)))
			else:
				_face(Vector3(q.x, 0, q.y), n)
		if d <= step:
			at = q
			step -= d
			pts.pop_front()
		else:
			at += (q - at) / d * step
			step = 0.0
	n.position = Vector3(at.x, 0, at.y)
	return pts.is_empty()


func _stop_hero_walk() -> void:
	_walk_serial += 1
	if not _hero_walk.is_empty():
		_hero_walk = {}
		if hero != null:
			hero.set_walking(false)
		walk_ended.emit()


func _path_to(target: Vector2) -> Array:
	return _path_between(Vector2(hero.position.x, hero.position.z), target, hero)


# Returns true when the hero got there, false when another walk (or a jump) cut it short.
func _walk_path(points: Array) -> bool:
	if walking_tween:
		walking_tween.kill()
	_stop_hero_walk()
	var my := _walk_serial
	if points.is_empty():
		return true
	# v1.2: short hops are a walk, anything longer is a run. The speeds match the stride of the
	# walk and run cycles in hero.gd so the feet do not slide.
	var total := 0.0
	var at: Vector2 = Vector2(hero.position.x, hero.position.z)
	for q in points:
		total += at.distance_to(q)
		at = q
	var run_speed := WALK_SPEED if total < RUN_AFTER else RUN_SPEED
	hero_moved.emit(points, run_speed)
	hero.set_walking(true, run_speed)
	# 1.4: the hero steps along the path each frame (see _step_walker), so it can go around
	# townsfolk who wander into the way instead of walking through them.
	_hero_walk = {"n": hero, "pts": points.duplicate(), "goal": points[points.size() - 1],
		"speed": run_speed, "hold": 0.0, "cd": 0.0}
	await walk_ended
	return _walk_serial == my


# Walk to a spot, then face what it looks at. Emits arrived(tag) at the end.
func walk_to(spot_d: Dictionary, tag: String = "") -> void:
	var target := _vec(spot_d["p"])
	if hero.position.distance_to(target) > 0.1:
		if not await _walk_path(_path_to(Vector2(target.x, target.z))):
			return
	_face(_vec(spot_d["look"]))
	cam_yaw = hero.rotation.y
	arrived.emit(tag)


func walk_to_point(p: Vector3) -> void:
	if await _walk_path(_path_to(Vector2(p.x, p.z))):
		# 1.4: tapped on a person (or a spot taken): you stop beside it, so turn to face it
		if Vector2(hero.position.x - p.x, hero.position.z - p.z).length() > 0.3:
			_face(p)


func _cam_target() -> Vector3:
	var c := _cam_raw()
	if area == "cabin":
		c = Vector3(clampf(c.x, -4.2, 4.2), minf(c.y, 3.3), clampf(c.z, -4.2, 4.2))
	elif area in ["mine", "lake", "expedition", "hollow"]:
		# the cave walls ring the centre (0, -1) at about 11 m and the exit ladder stands at
		# about 9.6 m; keep the camera inside both and lift it a little when it is pulled in
		var cen := Vector2(0.0, -1.0)
		var flat := Vector2(c.x, c.z) - cen
		var lim := 8.9
		if flat.length() > lim:
			var over := flat.length() - lim
			flat = flat.normalized() * lim
			c = Vector3(flat.x + cen.x, c.y + minf(1.6, over * 0.5), flat.y + cen.y)
	return c


func _cam_raw() -> Vector3:
	if _boss_cam():
		var d := Vector3(hero.position.x - BOSS_POS.x, 0, hero.position.z - BOSS_POS.z).normalized()
		var side := d.cross(Vector3.UP)
		return hero.position + d * 5.6 + side * 2.6 + Vector3(0, 5.2 if low_frame else 3.6, 0)
	var back := Vector3(sin(cam_yaw), 0, cos(cam_yaw))
	if closeup:
		return hero.position + back * 6.4 + Vector3(0, 1.5, 0)
	if low_frame and _at_green():
		# v1.1 flower games: look over your shoulder at the planting green (panel covers the bottom)
		var ec := Vector3(float(MD.EXCH_C[0]), 0, float(MD.EXCH_C[1]))
		return ec + Vector3(1.4, 6.4, 5.2)
	if low_frame:
		var y := cam_yaw + _clear_side()
		var side := Vector3(sin(y), 0, cos(y))
		if _in_exchange():
			# under the Exchange hall's roof: stay low and close so you see the booths, not the roof
			return hero.position + side * 3.4 + Vector3(0, 2.0, 0)
		return hero.position + side * (5.4 if area != "cabin" else 4.0) + Vector3(0, 4.0 if area != "cabin" else 2.8, 0)
	return hero.position + Vector3(0, 1.0, 0) + back * (cam_zoom * cos(cam_pitch)) + Vector3(0, cam_zoom * sin(cam_pitch), 0)


# 1.4: with a panel open the camera looks at you from the side. In a tight spot (a clerk's counter,
# the healer's hall) that side can be inside a building, so try other sides until one is clear.
var _side_key := Vector3(INF, 0, 0)
var _side_val := 0.8


func _in_exchange() -> bool:
	if area != "town":
		return false
	var hc := Vector2(float(MD.EXCH_C[0]), float(MD.EXCH_C[1]) - 3.0)
	return Vector2(hero.position.x, hero.position.z).distance_to(hc) < 6.5


func _clear_side() -> float:
	if area != "town":
		return 0.8
	var key := Vector3(snappedf(hero.position.x, 0.5), snappedf(hero.position.z, 0.5), snappedf(cam_yaw, 0.1))
	if key == _side_key:
		return _side_val
	_side_key = key
	_side_val = 0.8
	for off in [0.8, -0.8, 1.6, -1.6, 2.4, -2.4, 0.0, PI]:
		var y: float = cam_yaw + off
		var dir := Vector2(sin(y), cos(y))
		var clear := true
		var d := 0.8
		while d <= 5.4:
			if _blocked(Vector2(hero.position.x, hero.position.z) + dir * d, 0.2):
				clear = false
				break
			d += 0.4
		if clear:
			_side_val = off
			break
	return _side_val


func _look_point() -> Vector3:
	if _boss_cam():
		# aim low so the monster sits in the half of the screen above the fight panel
		return BOSS_POS.lerp(hero.position, 0.2) + Vector3(0, -0.4 if low_frame else 1.6, 0)
	var fwd := Vector3(-sin(cam_yaw), 0, -cos(cam_yaw))
	if closeup:
		return hero.position + Vector3(0, -0.25, 0)
	if low_frame and _at_green():
		return Vector3(float(MD.EXCH_C[0]), 0, float(MD.EXCH_C[1])) + Vector3(0.0, -2.2, 13.0)
	if low_frame and _in_exchange():
		return hero.position + fwd * 0.6 + Vector3(0, -0.3, 0)
	if low_frame:
		return hero.position + fwd * 1.1 + Vector3(0, -1.5, 0)
	return hero.position + Vector3(0, 1.0, 0)


func _snap_camera() -> void:
	camera.position = _cam_target()
	camera.look_at(_look_point(), Vector3.UP)


func zoom_range() -> Vector2:
	if area == "cabin":
		return Vector2(2.4, 5.0)
	return Vector2(3.0, 22.0) if cam_far else Vector2(4.5, 15.0)


func pitch_range() -> Vector2:
	return Vector2(deg_to_rad(PITCH_LO), deg_to_rad(PITCH_HI_TALL if cam_tall else PITCH_HI))


func set_zoom(z: float) -> void:
	var r := zoom_range()
	cam_zoom = clampf(z, r.x, r.y)


func set_pitch(p: float) -> void:
	var r := pitch_range()
	cam_pitch = clampf(p, r.x, r.y)


# old-style "distance back, height up" framing (used by the screenshot tool)
func set_cam_offset(back: float, up: float) -> void:
	var rel := Vector2(back, up - 1.0)
	cam_zoom = rel.length()
	cam_pitch = atan2(rel.y, rel.x)


# compass: turn to face north (or east/south/west), like clicking a compass
func face_compass(dir_deg: float = 0.0) -> void:
	_yaw_goal = -deg_to_rad(dir_deg)


func reset_view() -> void:
	cam_pitch = deg_to_rad(PITCH_DEFAULT)
	set_zoom(ZOOM_DEFAULT if area != "cabin" else 3.7)
	face_compass(0.0)


func _process(delta: float) -> void:
	if hero == null:
		return
	var t := Time.get_ticks_msec() / 1000.0
	# torches flicker; crystals breathe and flare on each network flare
	flare_boost = maxf(0.0, flare_boost - delta * 0.8)
	for f in flickers:
		var l: OmniLight3D = f["l"]
		if not is_instance_valid(l):
			continue
		var base := float(f.get("base_now", f["base"]))
		var sd := float(f["seed"])
		if f["kind"] == "fire":
			l.light_energy = base * (0.86 + 0.1 * sin(t * 9.0 + sd) + 0.06 * sin(t * 23.0 + sd * 2.0))
		else:
			l.light_energy = base * (0.85 + 0.15 * sin(t * 1.6 + sd)) + (flare_boost * 2.5 if l == monument_light else flare_boost * 0.6)
	sky_timer -= delta
	if sky_timer <= 0.0:
		sky_timer = 5.0
		_update_sky()
	if not _hero_walk.is_empty() and _step_walker(_hero_walk, delta, true):
		_hero_walk = {}
		hero.set_walking(false)
		walk_ended.emit()
	for npc in npcs:
		if is_instance_valid(npc["n"]):
			_npc_step(npc, delta)
	if area == "town" and boss_state != "":
		_boss_step(delta, t)
	for b in birds:
		var n: Node3D = b["n"]
		if not is_instance_valid(n):
			continue
		b["a"] = float(b["a"]) + delta * float(b["s"])
		var a := float(b["a"])
		var c: Vector3 = b["c"]
		n.position = c + Vector3(cos(a) * float(b["r"]), float(b["h"]) + sin(a * 3.0) * 0.4, sin(a) * float(b["r"]))
		n.rotation.y = -a + (PI if float(b["s"]) > 0 else 0.0)
		n.scale = Vector3(1.0, 1.0 + sin(t * 10.0 + a) * 0.6, 1.0)
	_pet_step(delta)
	if area == "town" and night > 0.6:
		star_timer -= delta
		if star_timer <= 0.0:
			star_timer = randf_range(18.0, 45.0)
			_shooting_star()
	if rain and rain.visible:
		rain.position = Vector3(hero.position.x, 9.0, hero.position.z)
	if weather and weather.visible:
		weather.position = Vector3(hero.position.x, 10.0, hero.position.z)
	if bobber and line_mesh:
		line_mesh.clear_surfaces()
		line_mesh.surface_begin(Mesh.PRIMITIVE_LINES)
		line_mesh.surface_add_vertex(_rod_tip())
		line_mesh.surface_add_vertex(bobber.position)
		line_mesh.surface_end()
	if cinematic:
		return
	_cam_keys(delta)
	if _yaw_goal != null:
		var g := float(_yaw_goal)
		cam_yaw = lerp_angle(cam_yaw, g, 1.0 - exp(-delta * 9.0))
		if absf(angle_difference(cam_yaw, g)) < 0.002:
			cam_yaw = g
			_yaw_goal = null
	var k := 1.0 - exp(-delta * 5.0)
	camera.position = camera.position.lerp(_cam_target(), k)
	camera.look_at(_look_point(), Vector3.UP)
	if shake > 0.0:
		camera.position += Vector3(randf_range(-1, 1), randf_range(-1, 1), randf_range(-1, 1)) * shake * 0.3
		shake = maxf(0.0, shake - delta * 1.2)


func _unhandled_input(event) -> void:
	if not input_enabled:
		return
	if event is InputEventMouseButton and event.button_index == MOUSE_BUTTON_LEFT:
		if event.pressed:
			_pressed = true
			_press_pos = event.position
			_dragged = false
			_press_ms = Time.get_ticks_msec()
		else:
			if _pressed and not _dragged:
				if tap_closes and not photo_mode:
					# 1.5: one tap closes the short window AND walks there (it never opens another place)
					tapped_away.emit()
					_walk_tap(event.position)
				elif Time.get_ticks_msec() - _press_ms >= 450:
					_examine(event.position)
				else:
					_tap(event.position)
			_pressed = false
	elif event is InputEventMouseMotion and _pressed:
		if event.position.distance_to(_press_pos) > TAP_SLOP:
			_dragged = true
		if _dragged and _touches.size() < 2:
			_yaw_goal = null
			cam_yaw -= event.relative.x * 0.008 * (-1.0 if cam_inv_yaw else 1.0)
			set_pitch(cam_pitch + event.relative.y * 0.005 * (-1.0 if cam_inv_pitch else 1.0))
	elif event is InputEventMouseButton and event.pressed and event.button_index in [MOUSE_BUTTON_WHEEL_UP, MOUSE_BUTTON_WHEEL_DOWN]:
		set_zoom(cam_zoom * (0.9 if event.button_index == MOUSE_BUTTON_WHEEL_UP else 1.1))
	elif event is InputEventMagnifyGesture:
		set_zoom(cam_zoom / maxf(0.2, event.factor))
	elif event is InputEventScreenTouch:
		if event.pressed:
			_touches[event.index] = event.position
		else:
			_touches.erase(event.index)
		if _touches.size() == 2:
			# a second finger starts a pinch; the press can no longer be a tap
			_pressed = false
			_dragged = true
			var ps: Array = _touches.values()
			_pinch_d0 = maxf(20.0, (ps[0] as Vector2).distance_to(ps[1]))
			_pinch_z0 = cam_zoom
	elif event is InputEventScreenDrag:
		_touches[event.index] = event.position
		if _touches.size() == 2:
			var ps: Array = _touches.values()
			var d := maxf(20.0, (ps[0] as Vector2).distance_to(ps[1]))
			set_zoom(_pinch_z0 * _pinch_d0 / d)


# arrow keys turn and tilt the camera (handy on a tablet keyboard or in testing)
func _cam_keys(delta: float) -> void:
	if not input_enabled:
		return
	var turn := float(Input.is_key_pressed(KEY_LEFT)) - float(Input.is_key_pressed(KEY_RIGHT))
	var tilt := float(Input.is_key_pressed(KEY_UP)) - float(Input.is_key_pressed(KEY_DOWN))
	if turn != 0.0:
		_yaw_goal = null
		cam_yaw += turn * delta * 2.2
	if tilt != 0.0:
		set_pitch(cam_pitch + tilt * delta * 1.4)


# 1.5: how far (in screen px) a tap may land from a thing and still count as a tap on it.
# It follows the thing's size on screen (so zooming in makes targets bigger), within these bounds.
const TAP_SLOP := 30.0            # a finger moving further than this is a camera drag, not a tap
const PICK_R := {"place": 1.2, "vein": 0.9, "boss": 1.8}   # metres around the pick point (a pickable's own "r" wins)
const PICK_MIN := 44.0
const PICK_MAX := 110.0


func screen_radius(at: Vector3, metres: float, lo: float = PICK_MIN, hi: float = PICK_MAX) -> float:
	var a := camera.unproject_position(at)
	var b := camera.unproject_position(at + camera.global_transform.basis.x * metres)
	return clampf(a.distance_to(b), lo, hi)


# The place, vein or boss whose own target the tap is inside (nearest first), or null.
func pick_thing(pos: Vector2):
	var best = null
	var best_score := 1.0
	for p in pickables:
		if camera.is_position_behind(p["pos"]):
			continue
		var r := screen_radius(p["pos"], float(p.get("r", PICK_R.get(p["kind"], 1.2))))
		var score := camera.unproject_position(p["pos"]).distance_to(pos) / r
		if score < best_score:
			best_score = score
			best = p
	return best


func _ground_at(pos: Vector2):
	var origin := camera.project_ray_origin(pos)
	var dir := camera.project_ray_normal(pos)
	if dir.y < -0.01:
		return origin + dir * (-origin.y / dir.y)
	return null


func _walk_tap(pos: Vector2) -> void:
	var at = _ground_at(pos)
	if at != null:
		tap_marker(at)
		ground_tapped.emit()
		walk_to_point(at)


func _tap(pos: Vector2) -> void:
	if photo_mode:
		photo_tapped.emit()
		return
	# a tap on your pet makes it do a trick
	if pet != null and not camera.is_position_behind(pet.position + Vector3(0, 0.4, 0)):
		if camera.unproject_position(pet.position + Vector3(0, 0.4, 0)).distance_to(pos) < screen_radius(pet.position, 0.5, 30.0, 60.0):
			pet_trick()
			return
	# 1.4: other live players come first (they stand in front of the buildings)
	var who: String = others.pick(pos, camera)
	if who != "":
		player_tapped.emit(who)
		return
	var best = pick_thing(pos)
	if best != null:
		if best.get("gate", false) and _gate_walk_out(best, pos):
			return
		if best["kind"] == "place":
			last_mannequin = int(best.get("mq", -1))
			place_tapped.emit(best["id"])
		elif best["kind"] == "boss":
			place_tapped.emit("boss")
		elif best["kind"] == "crawler":
			crawler_tapped.emit(str(best["id"]))
		else:
			vein_tapped.emit(best["id"])
		return
	_walk_tap(pos)


# 1.5.1: the Sand Duel gate is a tap target that takes you INTO the duel ground. Seen from
# inside, it fills the road out, so a tap to leave used to walk you back to the pits. From the
# duel side a tap on the gate now walks you out through it: to the spot you tapped if that is
# on the town side, else just past the gate.
const GATE_OUT := 2.5   # metres past the gate on the town side

func gate_inside(gate_x: float) -> bool:
	return hero.position.x < gate_x - 0.3


func _gate_walk_out(gate: Dictionary, pos: Vector2) -> bool:
	var gx := float(gate["pos"].x)
	if not gate_inside(gx):
		return false
	var at = _ground_at(pos)
	var out := Vector3(gx + GATE_OUT, 0, clampf(float(gate["pos"].z), -1.0, 1.0))
	if at != null and at.x > gx + 0.5:
		out = at
	tap_marker(out)
	ground_tapped.emit()
	walk_to_point(out)
	return true


# ================================================================== v5.2 polish
# Floating text over the world: XP drops, ore gained, hit quality. Pixel font, rises and fades.
func float_text(at: Vector3, text: String, color: Color, scale_px: int = 2, rise: float = 1.2, life: float = 1.1) -> void:
	var l := Label3D.new()
	l.text = text
	# (the bitmap pixel font drops thin glyphs in 3D, so floating text uses the regular font)
	l.font_size = 20 * scale_px
	l.pixel_size = 0.0045
	l.modulate = color
	l.outline_size = 10
	l.outline_modulate = Color(0, 0, 0, 0.9)
	l.billboard = BaseMaterial3D.BILLBOARD_ENABLED
	l.no_depth_test = true
	l.fixed_size = false
	l.render_priority = 5
	l.position = at
	add_child(l)
	var tw := l.create_tween()
	tw.tween_property(l, "position", at + Vector3(0, rise, 0), life).set_trans(Tween.TRANS_SINE).set_ease(Tween.EASE_OUT)
	tw.parallel().tween_property(l, "modulate:a", 0.0, life * 0.45).set_delay(life * 0.55)
	tw.tween_callback(l.queue_free)


# After a strike: "+4 xp" rises from the miner's head, "+3 coal" pops off the rock.
func xp_drop(tier: int, xp: int, ore: int, ore_name: String) -> void:
	if xp > 0:
		float_text(hero.position + Vector3(0.0, 1.9, 0.0), "+%d xp" % xp, Color("#9be8ff"), 2, 0.55, 1.0)
	if ore > 0:
		var c: Color = ORE_COLORS.get(tier, Color.WHITE)
		if tier <= 2:
			c = Color("#e8d8c0") if tier == 2 else Color("#cfcac2")
		float_text(_vein_point(tier) + Vector3(randf_range(-0.2, 0.2), 0.1, 0), "+%d %s" % [ore, ore_name], c, 2, 0.6, 1.1)


# Level up: rockets shoot up around the miner and burst in colour.
func level_up_fx(level: int) -> void:
	hero.cheer()
	float_text(hero.position + Vector3(0, 1.4, 0), "LEVEL %d!" % level, Color("#ffd36b"), 3, 0.8, 2.4)
	var colors := [Color("#ffd36b"), Color("#7fe3d3"), Color("#ff8a6a"), Color("#b48cf0"), Color("#9be8ff")]
	for i in range(5):
		var a := TAU * i / 5.0 + randf() * 0.4
		var start: Vector3 = hero.position + Vector3(cos(a) * 0.9, 0.3, sin(a) * 0.9)
		var top: Vector3 = start + Vector3(cos(a) * 0.7, randf_range(1.5, 2.3), sin(a) * 0.7)
		var rocket := MeshInstance3D.new()
		var bm := BoxMesh.new()
		bm.size = Vector3(0.08, 0.2, 0.08)
		var m := StandardMaterial3D.new()
		m.albedo_color = colors[i]
		m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		bm.material = m
		rocket.mesh = bm
		rocket.position = start
		area_root.add_child(rocket)
		var tw := rocket.create_tween()
		tw.tween_interval(i * 0.18)
		tw.tween_property(rocket, "position", top, 0.55).set_trans(Tween.TRANS_QUAD).set_ease(Tween.EASE_OUT)
		var col: Color = colors[i]
		tw.tween_callback(func():
			_burst(rocket.position, col, 26, 4.0, 0.07, true, 1.1)
			_burst(rocket.position, Color.WHITE, 8, 2.0, 0.04, true, 0.6)
			rocket.queue_free())
	shake = maxf(shake, 0.12)


# A ring on the ground where you tapped to walk.
func tap_marker(at: Vector3) -> void:
	var ring := MeshInstance3D.new()
	var tm := TorusMesh.new()
	tm.inner_radius = 0.26
	tm.outer_radius = 0.34
	tm.rings = 16
	tm.ring_segments = 4
	var m := StandardMaterial3D.new()
	m.albedo_color = Color("#7fe3d3")
	m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	tm.material = m
	ring.mesh = tm
	ring.scale = Vector3(1, 0.15, 1)
	ring.position = Vector3(at.x, at.y + 0.05, at.z)
	area_root.add_child(ring)
	var tw := ring.create_tween()
	tw.tween_property(ring, "scale", Vector3(0.35, 0.15, 0.35), 0.55).set_trans(Tween.TRANS_QUAD).set_ease(Tween.EASE_IN)
	tw.parallel().tween_property(m, "albedo_color:a", 0.0, 0.55)
	tw.tween_callback(ring.queue_free)


# Wooden signposts in front of each building, facing the town square.
func _build_signs() -> void:
	signs.clear()
	var seen := {}
	for p in pickables:
		if p["kind"] != "place" or seen.has(p["id"]):
			continue
		seen[p["id"]] = true
		var id: String = p["id"]
		if id == "network" or id == "tailor":       # the Tailor has its own sign over the awning
			continue
		var spot_d: Dictionary = MD.SPOTS.get(PLACES.get(id, ""), {})
		if spot_d.is_empty():
			continue
		# stand the sign just beside the walk-up spot, towards the building, facing the square
		var sp: Vector3 = _vec(spot_d["p"])
		var lk: Vector3 = _vec(spot_d["look"])
		var to_b := (lk - sp)
		to_b.y = 0
		to_b = to_b.normalized()
		var side := to_b.cross(Vector3.UP).normalized()
		var at := sp + to_b * 1.1 + side * 1.25
		var name: String = PLACE_NAMES.get(id, id.capitalize())
		# 1.5: a framed plank board on a capped post (gfx.gd), same size as before
		var post: Node3D = gfx.signpost(0.24 + 0.115 * name.length(), 0.46, 1.75)
		post.position = at
		area_root.add_child(post)
		var face_z: float = post.get_meta("face_z")
		for side_z in [face_z, -face_z]:
			var l := Label3D.new()
			l.text = name
			l.font_size = 46
			l.pixel_size = 0.0052
			l.modulate = Color("#ffe6b0")
			l.outline_size = 8
			l.outline_modulate = Color("#2a1a0c")
			l.double_sided = false
			l.position = Vector3(0, 1.75, side_z)
			if side_z < 0:
				l.rotation.y = PI
			post.add_child(l)
		# face the town square (the crystal at the centre)
		var face_dir := -Vector3(at.x, 0, at.z).normalized()
		post.rotation.y = atan2(face_dir.x, face_dir.z)
		signs.append(post)


# Long-press: tell the player what they are looking at.
func _examine(pos: Vector2) -> void:
	var who: String = others.pick(pos, camera)
	if who != "":
		examined.emit("%s. Another adventurer on this world. Tap them to say hello." % who)
		return
	var best = null
	var best_d := 150.0
	for p in pickables:
		if camera.is_position_behind(p["pos"]):
			continue
		var d := camera.unproject_position(p["pos"]).distance_to(pos)
		if d < best_d:
			best_d = d
			best = p
	var key := "ground"
	if hero and not camera.is_position_behind(hero.position + Vector3(0, 1, 0)) and camera.unproject_position(hero.position + Vector3(0, 1, 0)).distance_to(pos) < minf(best_d, 90.0):
		key = "hero"
	elif best != null:
		key = (str(best["id"]) if best["kind"] == "place" else "vein%d" % int(best["id"]))
	var line: String = EXAMINE.get(key, EXAMINE["ground"])
	if key == "hero" and pick_nick != "":
		line += " Your pickaxe, \"%s\", is ready." % pick_nick
	examined.emit(line)


# ================================================================== v5.3 extras
# A glowing arc that follows the pickaxe swing (colour of the vein).
func swing_trail(tier: int, quality: String) -> void:
	var to := _vein_point(tier)
	var from: Vector3 = hero.position + Vector3(0, 2.0, 0)
	var col: Color = Color("#ffd36b") if quality == "perfect" else (ORE_COLORS.get(tier, Color.WHITE) if tier >= 3 else Color("#e8e0d0"))
	for i in range(6):
		var k := i / 5.0
		var p: Vector3 = from.lerp(to, k) + Vector3(0, sin(k * PI) * 0.45, 0)
		var tw := create_tween()
		tw.tween_interval(k * 0.06)
		tw.tween_callback(func(): _burst(p, col, 2, 0.4, 0.045, true, 0.28))


func lucky_fx(tier: int) -> void:
	var at := _vein_point(tier)
	_burst(at, Color("#ffd36b"), 40, 6.0, 0.08, true, 1.0)
	_burst(at, Color.WHITE, 16, 3.0, 0.05, true, 0.6)
	var fl := OmniLight3D.new()
	fl.light_color = Color("#ffd36b")
	fl.omni_range = 7.0
	fl.light_energy = 5.0
	fl.position = at + Vector3(0, 0.5, 0)
	area_root.add_child(fl)
	var tw := fl.create_tween()
	tw.tween_property(fl, "light_energy", 0.0, 0.6)
	tw.tween_callback(fl.queue_free)
	float_text(at + Vector3(0, 0.4, 0), "LUCKY!", Color("#ffd36b"), 3, 0.7, 1.2)
	shake = maxf(shake, 0.2)


# Rain in town on rainy days (the daily forecast).
func set_rain(on: bool) -> void:
	raining = on
	_update_rain()


func _update_rain() -> void:
	if rain == null:
		rain = CPUParticles3D.new()
		rain.amount = 260
		rain.lifetime = 1.1
		rain.preprocess = 1.2
		rain.emission_shape = CPUParticles3D.EMISSION_SHAPE_BOX
		rain.emission_box_extents = Vector3(14, 0.5, 14)
		rain.direction = Vector3(0.08, -1, 0)
		rain.spread = 3.0
		rain.gravity = Vector3(0, -20, 0)
		rain.initial_velocity_min = 6.0
		rain.initial_velocity_max = 8.0
		var bm := BoxMesh.new()
		bm.size = Vector3(0.03, 0.55, 0.03)
		var mat := StandardMaterial3D.new()
		mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		mat.albedo_color = Color(0.8, 0.86, 0.98, 0.75)
		mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
		bm.material = mat
		rain.mesh = bm
		add_child(rain)
	var on := raining and area == "town"
	rain.visible = on
	rain.emitting = on


# The weekend merchant stands by the market stalls.
func set_merchant(on: bool) -> void:
	merchant_here = on
	if area == "town":
		_spawn_merchant()


func _spawn_merchant() -> void:
	if merchant != null and is_instance_valid(merchant):
		merchant.queue_free()
		merchant = null
	if not merchant_here or area != "town":
		return
	merchant = Person.make()
	area_root.add_child(merchant)
	merchant.build({"skin": 3, "hair_style": 3, "hair_color": 4, "shirt": 8, "pants": 2, "accent": 1, "face": 4}, "starter")
	merchant.set_tool("none")
	var sp: Vector3 = _vec(MD.SPOTS["town_market"]["p"])
	merchant.position = sp + Vector3(1.6, 0, 0.8)
	merchant.rotation.y = atan2(-merchant.position.x, -merchant.position.z) + PI
	var l := Label3D.new()
	l.text = "Wandering Merchant"
	l.font_size = 40
	l.pixel_size = 0.005
	l.modulate = Color("#ffd36b")
	l.outline_size = 8
	l.billboard = BaseMaterial3D.BILLBOARD_ENABLED
	l.position = Vector3(0, 2.4, 0)
	merchant.add_child(l)
	pickables.append({"pos": merchant.position + Vector3(0, 1.0, 0), "kind": "place", "id": "market", "r": 0.75})


# The notice board shows this week's top three miners.
func set_leaders(names: Array) -> void:
	leaders = names
	if area == "town":
		_build_leaders()


func _build_leaders() -> void:
	if leaders_label != null and is_instance_valid(leaders_label):
		leaders_label.queue_free()
	leaders_label = null
	if leaders.is_empty():
		return
	var at := Vector3.ZERO
	for p in pickables:
		if p["kind"] == "place" and p["id"] == "board":
			at = p["pos"]
	if at == Vector3.ZERO:
		return
	var lines := ["TOP MINERS THIS WEEK"]
	for i in range(mini(3, leaders.size())):
		lines.append("%d. %s" % [i + 1, str(leaders[i])])
	leaders_label = Label3D.new()
	leaders_label.text = "\n".join(PackedStringArray(lines))
	leaders_label.font_size = 34
	leaders_label.pixel_size = 0.0055
	leaders_label.modulate = Color("#ffe6b0")
	leaders_label.outline_size = 8
	leaders_label.outline_modulate = Color("#2a1a0c")
	leaders_label.billboard = BaseMaterial3D.BILLBOARD_FIXED_Y
	leaders_label.position = at + Vector3(0, 1.3, 0)
	area_root.add_child(leaders_label)


# Tap your pet: it hops and spins.
func pet_trick() -> void:
	if pet == null or pet_busy:
		return
	pet_busy = true
	var base := pet.position
	var tw := create_tween()
	tw.tween_property(pet, "position", base + Vector3(0, 0.7, 0), 0.2).set_trans(Tween.TRANS_QUAD).set_ease(Tween.EASE_OUT)
	tw.parallel().tween_property(pet, "rotation:y", pet.rotation.y + TAU, 0.4)
	tw.tween_property(pet, "position", base, 0.2).set_trans(Tween.TRANS_QUAD).set_ease(Tween.EASE_IN)
	tw.tween_callback(func():
		pet_busy = false
		_burst(pet.position + Vector3(0, 0.3, 0), Color("#ffd36b"), 8, 1.5, 0.04, true, 0.5))
	examined.emit({"golem": "Your golem does a heavy little hop.", "bat": "Your bat loops the loop.",
		"sprite": "Your sprite spins and sparkles."}.get(pet_kind, "Your pet does a trick."))


# A shooting star across the night sky over town.
func _shooting_star() -> void:
	var star := MeshInstance3D.new()
	var bm := BoxMesh.new()
	bm.size = Vector3(0.12, 0.12, 2.4)
	var m := StandardMaterial3D.new()
	m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	m.albedo_color = Color(1, 1, 0.92, 0.95)
	m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	bm.material = m
	star.mesh = bm
	var a := randf() * TAU
	var from := Vector3(cos(a) * 40, randf_range(32, 42), sin(a) * 40)
	var to := from + Vector3(-cos(a) * 35, -9, -sin(a) * 35).rotated(Vector3.UP, randf_range(-0.6, 0.6))
	star.position = from
	add_child(star)
	star.look_at_from_position(from, to, Vector3.UP)
	var tw := star.create_tween()
	tw.tween_property(star, "position", to, 1.1)
	tw.parallel().tween_property(m, "albedo_color:a", 0.0, 1.1).set_delay(0.5)
	tw.tween_callback(star.queue_free)



# ===================================================================== v5.5 WORLD BOSSES
# main.gd polls /boss and hands every answer to set_boss(). The square shows a glowing
# summoning circle during the 3-minute countdown, then the monster with the players who
# are fighting it (the top six by damage) swinging around it.

func _boss_cam() -> bool:
	return boss_focus and area == "town" and boss_state in ["countdown", "live", "won", "escaped"]


func boss_reach() -> float:
	return float(MonsterScript.REACH.get(boss_kind, 2.6))


# 1.7 phase 3: crawlers at their anchors in the Deep Veins (loot.py). The server says which are
# there; this keeps one small monster per anchor, tappable, and lets it die when killed.
const CRAWLER_LOOK := {"crawler": ["spider", 0.3], "glowcrawler": ["wraith", 0.32]}
var crawlers := {}               # anchor -> monster node


func set_crawlers(list: Array) -> void:
	var keep := {}
	if area == "mine":
		for row in list:
			if not row.has("hp"):
				continue
			var aid := str(row["anchor"])
			keep[aid] = true
			var look: Array = CRAWLER_LOOK.get(str(row.get("kind", "")), ["spider", 0.3])
			var n = crawlers.get(aid)
			if n != null and is_instance_valid(n) and (n.dead or n.get_meta("n", -1) != int(row.get("n", 0))):
				n = null
			if n == null or not is_instance_valid(n):
				n = MonsterScript.new()
				area_root.add_child(n)
				n.build(str(look[0]))
				n.scale = Vector3.ONE * float(look[1])
				var p: Array = row["p"]
				n.position = Vector3(p[0], p[1], p[2])
				n.rotation.y = atan2(hero.position.x - n.position.x, hero.position.z - n.position.z) if hero else 0.0
				n.set_meta("n", int(row.get("n", 0)))
				n.set_meta("name", str(row.get("name", "Crawler")))
				crawlers[aid] = n
	for aid in crawlers.keys():
		if not keep.has(aid):
			var n = crawlers[aid]
			if n != null and is_instance_valid(n):
				if area == "mine" and not n.dead:
					n.die()
					get_tree().create_timer(2.5).timeout.connect(func():
						if is_instance_valid(n):
							n.queue_free())
				else:
					n.queue_free()
			crawlers.erase(aid)
	pickables = pickables.filter(func(pk): return pk["kind"] != "crawler")
	for aid in crawlers:
		var n = crawlers[aid]
		pickables.append({"pos": n.position + Vector3(0, 0.6, 0), "kind": "crawler", "id": aid, "r": 0.9, "nomap": true})


func crawler_hit(aid: String, quality: String, dmg: int) -> void:
	var n = crawlers.get(aid)
	if n == null or not is_instance_valid(n):
		return
	n.hit(quality, dmg)
	var top: Vector3 = n.position + Vector3(randf_range(-0.2, 0.2), 1.2, 0)
	if dmg > 0:
		float_text(top, "-%d" % dmg, Color("#ffd36b") if quality == "perfect" else Color.WHITE, 2, 0.8, 0.9)
	else:
		float_text(top, "MISS", Color("#e64c4c"), 2, 0.6, 0.9)


func crawler_pos(aid: String):
	var n = crawlers.get(aid)
	return n.position if n != null and is_instance_valid(n) else null


# 1.7 phase 3: the training dummy on the square (the practice fight, when no monster is about)
var dummy: Node3D = null


func practice_dummy(on: bool) -> void:
	if not on:
		if dummy and is_instance_valid(dummy):
			dummy.queue_free()
		dummy = null
		return
	if (dummy and is_instance_valid(dummy)) or area != "town":
		return
	dummy = Node3D.new()
	dummy.name = "TrainingDummy"
	var wood := StandardMaterial3D.new()
	wood.albedo_color = Color("#8a5a32")
	var straw := StandardMaterial3D.new()
	straw.albedo_color = Color("#d8b864")
	var parts := [[CylinderMesh.new(), Vector3(0, 0.9, 0), Vector3(0.09, 1.8, 0.09), wood],
		[BoxMesh.new(), Vector3(0, 1.35, 0), Vector3(1.1, 0.12, 0.12), wood],
		[CapsuleMesh.new(), Vector3(0, 1.15, 0), Vector3(0.62, 0.9, 0.45), straw],
		[SphereMesh.new(), Vector3(0, 1.85, 0), Vector3(0.42, 0.42, 0.42), straw]]
	for pdef in parts:
		var mi := MeshInstance3D.new()
		var m: PrimitiveMesh = pdef[0]
		if m is CylinderMesh:
			m.top_radius = 0.5
			m.bottom_radius = 0.5
			m.height = 1.0
		elif m is CapsuleMesh:
			m.radius = 0.5
			m.height = 1.0
		elif m is SphereMesh:
			m.radius = 0.5
			m.height = 1.0
		m.material = pdef[3]
		mi.mesh = m
		mi.position = pdef[1]
		mi.scale = pdef[2]
		dummy.add_child(mi)
	dummy.position = BOSS_POS
	area_root.add_child(dummy)


func dummy_hit(quality: String, dmg: int) -> void:
	if dummy == null or not is_instance_valid(dummy):
		return
	var top := BOSS_POS + Vector3(randf_range(-0.3, 0.3), 2.2, 0)
	if dmg > 0:
		var col: Color = {"perfect": Color("#ffd36b"), "great": Color("#7fe3d3"), "good": Color("#ffffff")}.get(quality, Color.WHITE)
		float_text(top, "-%d" % dmg, col, 3 if quality == "perfect" else 2, 0.9, 1.0)
		var tw := dummy.create_tween()
		tw.tween_property(dummy, "rotation:z", 0.18, 0.06)
		tw.tween_property(dummy, "rotation:z", -0.1, 0.1)
		tw.tween_property(dummy, "rotation:z", 0.0, 0.12)
	else:
		float_text(top, "MISS", Color("#e64c4c"), 2, 0.6, 0.9)


func boss_spot() -> Dictionary:
	var d := (BOSS_FACE - BOSS_POS).normalized()
	var p := BOSS_POS + d * boss_reach()
	return {"p": [p.x, 0, p.z], "look": [BOSS_POS.x, 0, BOSS_POS.z]}


func set_boss(v: Dictionary, me: String = "") -> void:
	if me != "":
		my_name = me
	var prev := boss_state
	var st := str(v.get("state", "idle"))
	boss_v = v
	if st == "idle":
		st = ""
	if st == "countdown":
		boss_spawn_at = Time.get_ticks_msec() / 1000.0 + float(v.get("spawn_in", 0))
	var k := int(v.get("k", -1))
	if k != boss_k and prev != "" and st != "":
		prev = ""          # a different event: nothing to animate from
	boss_state = st
	boss_kind = str(v.get("monster", ""))
	boss_k = k
	if area == "town":
		_apply_boss(prev, true)


func _apply_boss(prev: String, animate: bool) -> void:
	# the monster (or its circle) can be tapped like a building to join the fight
	for p in pickables.duplicate():
		if p["kind"] == "boss":
			pickables.erase(p)
	if boss_state in ["countdown", "live"]:
		pickables.append({"pos": BOSS_POS + Vector3(0, 1.6, 0), "kind": "boss", "id": "boss"})
	match boss_state:
		"countdown":
			_clear_monster()
			if boss_circle == null:
				_make_circle()
		"live":
			if boss_circle != null:
				_burst(BOSS_POS + Vector3(0, 0.4, 0), Color("#ff9a5a"), 40, 5.0, 0.1, true, 1.0)
				boss_circle.queue_free()
				boss_circle = null
				boss_circle_label = null
			if monster != null and (not is_instance_valid(monster) or monster.kind != boss_kind or monster.dead):
				_clear_monster()
			if monster == null:
				_make_monster(animate and prev == "countdown")
			var hp := float(boss_v.get("hp", 1))
			var mx := maxf(1.0, float(boss_v.get("max_hp", 1)))
			monster.set_tricks(boss_v.get("tricks", {}), hp / mx)
			_update_tag()
			_update_fighters()
		"won", "escaped":
			if boss_circle != null:
				boss_circle.queue_free()
				boss_circle = null
			if monster != null and is_instance_valid(monster) and not monster.dead:
				if animate and prev == "live":
					monster.gone.connect(_on_monster_gone)
					if boss_state == "won":
						monster.die()
						_boss_fireworks()
						for f in fighters.values():
							if is_instance_valid(f["n"]):
								f["n"].cheer()
					else:
						monster.flee()
				else:
					_clear_monster()
			if boss_tag != null:
				boss_tag.text = "%s - %s" % [str(boss_v.get("name", "")), "DEFEATED!" if boss_state == "won" else "GOT AWAY"]
		_:
			_clear_monster()
			if boss_circle != null:
				boss_circle.queue_free()
				boss_circle = null
				boss_circle_label = null


func _clear_monster() -> void:
	if monster != null and is_instance_valid(monster):
		monster.queue_free()
	monster = null
	if boss_tag != null and is_instance_valid(boss_tag):
		boss_tag.queue_free()
	boss_tag = null
	for f in fighters.values():
		if is_instance_valid(f["n"]):
			f["n"].queue_free()
	fighters.clear()


func _on_monster_gone() -> void:
	await get_tree().create_timer(7.0).timeout
	if boss_state != "live" and boss_state != "countdown":
		_clear_monster()


func _make_circle() -> void:
	boss_circle = Node3D.new()
	boss_circle.position = BOSS_POS
	area_root.add_child(boss_circle)
	for r in [[1.9, 0.07, "#ff9a5a"], [1.35, 0.05, "#ffd36b"]]:
		var ring := MeshInstance3D.new()
		var tm := TorusMesh.new()
		tm.inner_radius = float(r[0]) - float(r[1])
		tm.outer_radius = float(r[0])
		tm.rings = 28
		tm.ring_segments = 4
		var m := StandardMaterial3D.new()
		m.albedo_color = Color(str(r[2]))
		m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		tm.material = m
		ring.mesh = tm
		ring.position.y = 0.05
		ring.scale = Vector3(1, 0.3, 1)
		ring.name = "ring"
		boss_circle.add_child(ring)
	# rune stones around the rim
	for i in range(6):
		var a := TAU * i / 6.0
		var st := MeshInstance3D.new()
		var bm := BoxMesh.new()
		bm.size = Vector3(0.22, 0.12, 0.22)
		var m2 := StandardMaterial3D.new()
		m2.albedo_color = Color("#ffd36b")
		m2.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		bm.material = m2
		st.mesh = bm
		st.position = Vector3(cos(a) * 1.62, 0.08, sin(a) * 1.62)
		st.rotation.y = a
		boss_circle.add_child(st)
	var p := CPUParticles3D.new()
	p.amount = 40
	p.lifetime = 1.8
	p.emission_shape = CPUParticles3D.EMISSION_SHAPE_RING
	p.emission_ring_axis = Vector3.UP
	p.emission_ring_radius = 1.8
	p.emission_ring_inner_radius = 1.2
	p.emission_ring_height = 0.05
	p.direction = Vector3.UP
	p.spread = 8.0
	p.gravity = Vector3(0, 1.2, 0)
	p.initial_velocity_min = 0.4
	p.initial_velocity_max = 1.0
	var bm2 := BoxMesh.new()
	bm2.size = Vector3(0.06, 0.06, 0.06)
	var m3 := StandardMaterial3D.new()
	m3.albedo_color = Color("#ff9a5a")
	m3.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	bm2.material = m3
	p.mesh = bm2
	boss_circle.add_child(p)
	var l := OmniLight3D.new()
	l.light_color = Color("#ff8a4a")
	l.omni_range = 5.0
	l.light_energy = 1.4
	l.position = Vector3(0, 0.8, 0)
	l.name = "glow"
	boss_circle.add_child(l)
	boss_circle_label = _label3d("", 30, Color("#ffd36b"))
	boss_circle_label.position = Vector3(0, 2.4, 0)
	boss_circle.add_child(boss_circle_label)


func _label3d(text: String, size_px: int, color: Color) -> Label3D:
	var l := Label3D.new()
	l.text = text
	l.font_size = size_px
	l.pixel_size = 0.006
	l.modulate = color
	l.outline_size = 12
	l.outline_modulate = Color(0, 0, 0, 0.9)
	l.billboard = BaseMaterial3D.BILLBOARD_ENABLED
	l.no_depth_test = true
	l.render_priority = 4
	return l


func _make_monster(arrive: bool) -> void:
	monster = MonsterScript.new()
	area_root.add_child(monster)
	monster.build(boss_kind)
	monster.position = BOSS_POS
	var d := BOSS_FACE - BOSS_POS
	monster.rotation.y = atan2(d.x, d.z)
	boss_tag = _label3d("", 26, Color("#ffd36b"))
	boss_tag.position = BOSS_POS + Vector3(0, float(MonsterScript.HEIGHT.get(boss_kind, 3.5)) + 0.5, 0)
	area_root.add_child(boss_tag)
	if arrive:
		monster.arrive()
		shake = maxf(shake, 0.6)


func _update_tag() -> void:
	if boss_tag == null:
		return
	var hp := float(boss_v.get("hp", 0))
	var mx := maxf(1.0, float(boss_v.get("max_hp", 1)))
	var pct := int(ceil(100.0 * hp / mx))
	var bars := int(round(10.0 * hp / mx))
	boss_tag.text = "%s\n%s%s  %d%%" % [str(boss_v.get("name", "")).to_upper(), "|".repeat(bars), ".".repeat(10 - bars), pct]
	var tr: Dictionary = boss_v.get("tricks", {})
	boss_tag.modulate = Color("#d8e6f0") if tr.has("hardened") else (Color("#ff7a5a") if tr.has("enraged") else Color("#ffd36b"))


func _update_fighters() -> void:
	var want := []
	for row in boss_v.get("top", []):
		var nm := str(row.get("username", ""))
		if nm != "" and nm != my_name and want.size() < FIGHTER_ANGLES.size():
			want.append(row)
	var keep := {}
	for row in want:
		keep[str(row["username"])] = true
	for nm in fighters.keys():
		if not keep.has(nm):
			if is_instance_valid(fighters[nm]["n"]):
				fighters[nm]["n"].queue_free()
			fighters.erase(nm)
	var base := (BOSS_FACE - BOSS_POS).normalized()
	var i := 0
	for row in want:
		var nm := str(row["username"])
		var ang := deg_to_rad(float(FIGHTER_ANGLES[i]))
		var dir := base.rotated(Vector3.UP, ang)
		var at := BOSS_POS + dir * (boss_reach() + 0.15)
		if not fighters.has(nm):
			var h = Person.make()
			area_root.add_child(h)
			var look = row.get("look", {})
			h.build(look if typeof(look) == TYPE_DICTIONARY else {}, "iron")
			var tag := _label3d(nm, 18, Color("#9be8ff"))
			tag.position = Vector3(0, 2.25, 0)
			h.add_child(tag)
			fighters[nm] = {"n": h, "next": randf_range(0.3, 1.6)}
		var f: Dictionary = fighters[nm]
		var hn: Node3D = f["n"]
		hn.position = at
		_face(BOSS_POS, hn)
		i += 1


func _boss_step(delta: float, t: float) -> void:
	if boss_circle != null and is_instance_valid(boss_circle):
		boss_circle.rotation.y += delta * 0.6
		var left := maxf(0.0, boss_spawn_at - Time.get_ticks_msec() / 1000.0)
		if boss_circle_label != null:
			boss_circle_label.text = "%s\n%d:%02d" % [str(boss_v.get("name", "")).to_upper(), int(left) / 60, int(left) % 60]
		var g := boss_circle.get_node_or_null("glow")
		if g != null:
			g.light_energy = 1.2 + 0.6 * sin(t * (3.0 + 6.0 * (1.0 - minf(1.0, left / 60.0))))
	if boss_state == "live" and monster != null and is_instance_valid(monster) and not monster.dead:
		var burrowed: bool = boss_v.get("tricks", {}).has("burrowed")
		for nm in fighters.keys():
			var f: Dictionary = fighters[nm]
			f["next"] = float(f["next"]) - delta
			if float(f["next"]) <= 0.0 and is_instance_valid(f["n"]):
				f["next"] = randf_range(0.9, 2.2)
				f["n"].swing()
				if not burrowed:
					monster.hit("good", 1, false)


# A hit from this player (the panel calls this with the server's answer).
func boss_hit(quality: String, dmg: int, note: String) -> void:
	if monster == null or not is_instance_valid(monster):
		return
	monster.hit(quality, dmg)
	var top := BOSS_POS + Vector3(randf_range(-0.5, 0.5), float(MonsterScript.HEIGHT.get(boss_kind, 3.0)) * 0.7, 0)
	if dmg > 0:
		var col: Color = {"perfect": Color("#ffd36b"), "great": Color("#7fe3d3"), "good": Color("#ffffff")}.get(quality, Color.WHITE)
		float_text(top, "-%d" % dmg, col, 3 if quality == "perfect" else 2, 0.9, 1.0)
		shake = maxf(shake, 0.08 if quality != "perfect" else 0.16)
	elif quality == "miss":
		float_text(top, "MISS", Color("#e64c4c"), 2, 0.6, 0.9)
		if boss_kind == "wraith":
			monster.heal_fx()
			float_text(top + Vector3(0, 0.4, 0), "+3", Color("#c9a0ff"), 2, 0.7, 1.0)
	else:
		float_text(top, "BLOCKED" if note.find("underground") < 0 else "UNDERGROUND", Color("#d8e6f0"), 2, 0.6, 1.0)


func _boss_fireworks() -> void:
	var colors := [Color("#ffd36b"), Color("#7fe3d3"), Color("#ff8a6a"), Color("#b48cf0"), Color("#9be8ff")]
	for i in range(9):
		var a := TAU * i / 9.0
		var start := BOSS_POS + Vector3(cos(a) * 2.5, 0.3, sin(a) * 2.5)
		var top := start + Vector3(cos(a) * 1.0, randf_range(3.5, 5.5), sin(a) * 1.0)
		var col: Color = colors[i % colors.size()]
		var tw := create_tween()
		tw.tween_interval(0.6 + i * 0.25)
		tw.tween_callback(func():
			_burst(top, col, 34, 4.5, 0.08, true, 1.3)
			_burst(top, Color.WHITE, 10, 2.0, 0.05, true, 0.7))
	shake = maxf(shake, 0.4)



# ME > MORE > BRIGHTNESS: lifts the whole picture (town, mine, lake, cabin).
func set_brightness(b: float) -> void:
	brightness = clampf(b, 0.8, 1.6)
	if area == "town":
		_update_sky(true)
	else:
		env.tonemap_exposure = (1.0 if area == "cabin" else 1.25) * brightness


# ===================================================================== v1.1 DISTRICTS
# People who live in Sand Duel and at the Ultimate Exchange: a healer at the hall door,
# two sparring duellists in the middle pit, a flower host on the green, clerks in the booths.
func _folk(look: Dictionary, at: Vector3, face: Vector3, tool := "") -> Node3D:
	var n = Person.make()
	area_root.add_child(n)
	n.build(look, "starter")
	n.position = at
	_face(face, n)
	if tool != "":
		n.set_tool(tool)
	district_folk.append(n)
	return n


func _spawn_district_folk() -> void:
	var dc := Vector3(float(MD.DUEL_C[0]), 0, float(MD.DUEL_C[1]))
	var ec := Vector3(float(MD.EXCH_C[0]), 0, float(MD.EXCH_C[1]))
	# the healer: white robe, red trim, by the hall door
	_folk({"skin": 1, "hair_style": 1, "hair_color": 4, "shirt": 9, "pants": 2, "accent": 2, "face": 0},
		dc + Vector3(1.3, 0, -4.4), dc + Vector3(1.3, 0, 2.0))
	# two duellists sparring in the middle pit
	# 1.6: in plate, so they read as fighters from across the square
	var a = _folk({"skin": 2, "hair_style": 0, "hair_color": 1, "shirt": 4, "pants": 1, "accent": 1, "face": 3, "role": "guard",
		"top": 1, "gear": ["breastplate", "pauldrons", "vambraces", "greaves"]},
		dc + Vector3(-1.1, 0, 6.0), dc + Vector3(1.1, 0, 6.0), "sword")
	var b = _folk({"skin": 0, "hair_style": 2, "hair_color": 2, "shirt": 3, "pants": 0, "accent": 3, "face": 1, "role": "guard",
		"top": 1, "gear": ["pauldrons", "vambraces"]},
		dc + Vector3(1.1, 0, 6.0), dc + Vector3(-1.1, 0, 6.0), "sword")
	_spar(a, b, spar_gen)
	# a watcher at the rail of each outer pit
	# the two rival scouts: a rogue in dark leathers and a hooded traveller
	_folk(HeroScript.role_look(HeroScript.random_look(_rng(11)), "rogue"), dc + Vector3(-9.6, 0, 2.2), dc + Vector3(-9.6, 0, 6.0), "sword")
	_folk(HeroScript.role_look(HeroScript.random_look(_rng(12)), "traveler"), dc + Vector3(9.0, 0, 2.2), dc + Vector3(9.6, 0, 6.0), "none")
	# the flower host stands across the green from you; clerks behind two booths
	_folk({"skin": 3, "hair_style": 1, "hair_color": 0, "shirt": 7, "pants": 3, "accent": 1, "face": 2},
		ec + Vector3(0, 0, 14.6), ec + Vector3(0, 0, 9.6))
	pickables.append({"pos": ec + Vector3(0, 1.5, 14.6), "kind": "place", "id": "garden", "nomap": true})
	_spawn_mannequins()
	for i in [1, 6]:
		var ang := TAU * (float(i) + 0.5) / 8.0
		var at := ec + Vector3(0, 0, -3.0) + Vector3(cos(ang), 0, sin(ang)) * 2.55
		_folk(HeroScript.random_look(_rng(20 + i)), at, at + Vector3(cos(ang), 0, sin(ang)) * 3.0)


func _rng(seed_v: int) -> RandomNumberGenerator:
	var r := RandomNumberGenerator.new()
	r.seed = seed_v
	return r


func _spar(a, b, gen: int) -> void:
	await get_tree().process_frame
	if not is_instance_valid(a) or not is_instance_valid(b):
		return
	a.home_yaw = a.rotation.y
	b.home_yaw = b.rotation.y
	a.en_garde()
	b.en_garde()
	var home_a: Vector3 = a.position
	var home_b: Vector3 = b.position
	var turn := 0
	while gen == spar_gen and is_instance_valid(a) and is_instance_valid(b):
		await get_tree().create_timer(randf_range(1.6, 3.2)).timeout
		if gen != spar_gen or not is_instance_valid(a) or not is_instance_valid(b):
			return
		var att = a if turn % 2 == 0 else b
		var home: Vector3 = home_a if turn % 2 == 0 else home_b
		turn += 1
		await att.lunge(0.7)
		if gen != spar_gen or not is_instance_valid(att):
			return
		await get_tree().create_timer(0.35).timeout
		if gen != spar_gen or not is_instance_valid(att):
			return
		await att.return_to(home)


# Flower games: plant the flowers on the green in front of the hero, one after another.
# mine = the player's colours (one for Hot/Cold, five for Flower Poker); house = the host's.
func plant_flowers(mine: Array, house: Array) -> void:
	clear_flowers()
	if area != "town":
		return
	var ec := Vector3(float(MD.EXCH_C[0]), 0, float(MD.EXCH_C[1]))
	var rows := [[mine, 11.3], [house, 13.4]]
	for row in rows:
		var cols: Array = row[0]
		var n := cols.size()
		for i in range(n):
			var x := (float(i) - float(n - 1) / 2.0) * 0.85
			var f := MB.instance("flower_" + str(cols[i]))
			f.position = ec + Vector3(x, 0.13, float(row[1]))
			f.rotation.y = randf() * TAU
			f.scale = Vector3.ONE * 0.05
			area_root.add_child(f)
			flower_nodes.append(f)
			_burst(f.position + Vector3(0, 0.1, 0), Color("#5a3f26"), 10, 1.6, 0.06, false, 0.5)
			var tw := create_tween()
			tw.tween_property(f, "scale", Vector3.ONE * 1.25, 0.28).set_trans(Tween.TRANS_BACK).set_ease(Tween.EASE_OUT)
			await get_tree().create_timer(0.22).timeout
		await get_tree().create_timer(0.25).timeout


func clear_flowers() -> void:
	for f in flower_nodes:
		if is_instance_valid(f):
			f.queue_free()
	flower_nodes.clear()


func _at_green() -> bool:
	if area != "town":
		return false
	var sp: Array = MD.SPOTS["town_exchange"]["p"]
	return Vector2(hero.position.x - float(sp[0]), hero.position.z - float(sp[2])).length() < 3.0


# ===================================================================== 1.3 THE TAILOR
# Five mannequins on stands under the awning, each wearing one of today's themed sets.
func _spawn_mannequins() -> void:
	mannequins.clear()
	var tc := Vector3(float(MD.TAILOR_C[0]), 0, float(MD.TAILOR_C[1]))
	for k in range(5):
		var at := tc + Vector3((k - 2) * 1.15, 0.3, 2.75)
		var n = _folk({"skin": 0, "skin_col": "#c9a46c", "hair_style": 5, "face": 0, "body": k % 2, "top": 0, "legs": 0,
			"shirt": 0, "pants": 0, "accent": 0, "mannequin": true}, at, at + Vector3(0, 0, 3), "none")
		n.show_title = false
		mannequins.append(n)
		pickables.append({"pos": at + Vector3(0, 1.0, 0), "kind": "place", "id": "tailor", "nomap": true, "mq": k, "r": 0.6})
	dress_mannequins(mannequin_sets)


func dress_mannequins(sets: Array) -> void:
	mannequin_sets = sets
	for k in range(mannequins.size()):
		var n = mannequins[k]
		if not is_instance_valid(n) or k >= sets.size():
			continue
		var st: Dictionary = sets[k]
		n.set_wear(st.get("pieces", []))
