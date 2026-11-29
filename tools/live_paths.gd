extends SceneTree
# Dev tool (1.4): walkable town paths for tools/live_bots.py, computed with the game's own path finder.
#   cd app && godot --headless --path . --script res://../tools/live_paths.gd -- OUT.json
var world
var frames := 0


func _initialize() -> void:
	world = load("res://scripts/world.gd").new()
	root.add_child(world)


func _process(_d: float) -> bool:
	frames += 1
	if frames < 3:
		return false
	world.show_area("town")
	var stops := []
	for k in ["town_mine", "town_gambit_hall", "town_tavern", "town_board", "town_forge", "town_spawn", "town_market", "town_network"]:
		var p: Array = world.MD.SPOTS[k]["p"]
		stops.append({"name": k.substr(5), "p": Vector2(p[0], p[2])})
	var rng := RandomNumberGenerator.new()
	rng.seed = 55
	for i in range(28):
		var v := Vector2(rng.randf_range(-9, 9), rng.randf_range(-8, 9))
		if not world._blocked(v) and world._walkable(v):
			stops.append({"name": "", "p": v})
	var out := {"stops": [], "paths": {}}
	for s in stops:
		out["stops"].append({"name": s["name"], "x": s["p"].x, "z": s["p"].y})
	for i in range(stops.size()):
		for j in range(stops.size()):
			if i == j:
				continue
			var pts: Array = world._path_between(stops[i]["p"], stops[j]["p"])
			var arr := []
			for q in pts:
				arr.append([snappedf(q.x, 0.01), snappedf(q.y, 0.01)])
			out["paths"]["%d_%d" % [i, j]] = arr
	var args := OS.get_cmdline_user_args()
	var f := FileAccess.open(args[0] if args.size() > 0 else "/tmp/live_paths.json", FileAccess.WRITE)
	f.store_string(JSON.stringify(out))
	f.close()
	print("stops ", stops.size())
	return true
