extends SceneTree
# Dev tool: walkable paths for the server's player bots (player_bots.py), made with the game's own path finder.
#   cd app && godot --headless --path . --script res://../tools/bot_paths.gd -- ../bot_paths.json
var world
var frames := 0
const AREAS := {
	"town": ["town_mine", "town_gambit_hall", "town_tavern", "town_board", "town_forge", "town_spawn", "town_market", "town_network"],
	"mine": ["mine_spawn", "vein1", "vein2", "vein3", "vein4"],
	"lake": ["lake_spawn", "lake_fish"],
}
const EXTRA := {"town": 30, "mine": 8, "lake": 8}
const SPREAD := {"town": 38.0, "mine": 7.0, "lake": 7.0}


func _initialize() -> void:
	world = load("res://scripts/world.gd").new()
	root.add_child(world)


func _area(name: String) -> Dictionary:
	world.show_area(name)
	var stops := []
	for k in AREAS[name]:
		var p: Array = world.MD.SPOTS[k]["p"]
		stops.append({"name": k, "p": Vector2(p[0], p[2])})
	var rng := RandomNumberGenerator.new()
	rng.seed = 55
	var tries := 0
	var want: int = EXTRA[name]
	var r: float = SPREAD[name]
	while want > 0 and tries < 4000:
		tries += 1
		var v := Vector2(rng.randf_range(-r, r), rng.randf_range(-r * 0.4 if name == "town" else -r, r * 0.4 if name == "town" else r))
		if name == "town" and rng.randf() < 0.5:
			v = Vector2(rng.randf_range(-12, 12), rng.randf_range(-10, 11))
		if not world._blocked(v) and world._walkable(v):
			stops.append({"name": "", "p": v})
			want -= 1
	var out := {"stops": [], "paths": {}}
	for s in stops:
		out["stops"].append({"name": s["name"], "x": snappedf(s["p"].x, 0.01), "z": snappedf(s["p"].y, 0.01)})
	for i in range(stops.size()):
		for j in range(stops.size()):
			if i == j:
				continue
			var pts: Array = world._path_between(stops[i]["p"], stops[j]["p"])
			var arr := []
			for q in pts:
				arr.append([snappedf(q.x, 0.01), snappedf(q.y, 0.01)])
			if not arr.is_empty():
				out["paths"]["%d_%d" % [i, j]] = arr
	print(name, " stops ", stops.size(), " paths ", out["paths"].size())
	return out


func _process(_d: float) -> bool:
	frames += 1
	if frames < 3:
		return false
	var out := {}
	for a in AREAS:
		out[a] = _area(a)
	var args := OS.get_cmdline_user_args()
	var f := FileAccess.open(args[0] if args.size() > 0 else "/tmp/bot_paths.json", FileAccess.WRITE)
	f.store_string(JSON.stringify(out))
	f.close()
	return true
