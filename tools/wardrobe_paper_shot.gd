extends SceneTree
# Dev tool (paper style phase 3): today's five tailor mannequin outfits (generated hats, capes, vests,
# belts, bracers, cuffs, picks) worn by five people, in the current art style, against a local TEST
# server. Checks every piece lands on a person and saves front, side and back captures.
#   cd app && xvfb-run -a -s "-screen 0 720x1280x24" godot --path . --rendering-driver opengl3 \
#       --script res://../tools/wardrobe_paper_shot.gd -- http://localhost:18555 OUT_DIR [paper|classic]
const ApiScript = preload("res://scripts/api.gd")
const Person = preload("res://scripts/paper/person.gd")
const COS = preload("res://scripts/cosmetics.gd")
var out := "/tmp/wardrobe"
var url := "http://localhost:18555"
var style := "paper"
var world
var folk := []
var cam: Camera3D
var fails := 0
var done := false


func _initialize() -> void:
	var a := OS.get_cmdline_user_args()
	if a.size() > 0: url = a[0]
	if a.size() > 1: out = a[1]
	if a.size() > 2: style = a[2]
	DirAccess.make_dir_recursive_absolute(out)
	root.size = Vector2i(720, 1280)
	world = load("res://scripts/world.gd").new()
	root.add_child(world)
	_run()


func _process(_d: float) -> bool:
	return done


func check(ok: bool, what: String) -> void:
	print(("PASS " if ok else "FAIL ") + what)
	if not ok:
		fails += 1


func wait(s: float) -> void:
	await create_timer(s).timeout


func _run() -> void:
	var api = ApiScript.new()
	api.base_url = url
	root.add_child(api)
	await process_frame
	var r: Dictionary = await api.post("/auth/login", {"username": "tester3", "password": "test1234"})
	api.token = str(r.get("token", ""))
	COS.api = api
	world.show_area("town")
	world.build_hero({"body": 0}, "starter")
	world.set_art_style(style)
	await wait(1.0)
	var t: Dictionary = await api.get_json("/tailor")
	var mq: Array = t.get("mannequins", [])
	check(mq.size() == 5, "five mannequin outfits from the tailor")
	var looks := [{"body": 0, "skin": 1, "hair_style": 1, "face": 3}, {"body": 1, "skin": 0, "hair_style": 6, "top": 3},
		{"body": 0, "skin": 3, "hair_style": 0, "face": 5, "top": 1}, {"body": 1, "skin": 4, "hair_style": 7, "legs": 1},
		{"body": 0, "skin": 2, "hair_style": 4, "top": 2}]
	for i in mq.size():
		var p = Person.make()
		world.add_child(p)
		p.build(looks[i], "iron")
		p.position = Vector3(-2.4 + i * 1.2, 0, 9.0)
		p.rotation.y = PI
		p.set_wear(mq[i]["pieces"], str(mq[i].get("title", "")), str(mq[i].get("glow", "")))
		folk.append(p)
	await wait(3.0)
	var worn := 0
	for p in folk:
		worn += p.wear_nodes.size()
	check(worn >= 20, "wardrobe pieces are on the people (%d)" % worn)
	cam = Camera3D.new()
	cam.fov = 50
	world.add_child(cam)
	cam.position = Vector3(0.0, 2.0, 15.8)
	cam.look_at(Vector3(0.0, 1.05, 9.0))
	cam.current = true
	for k in 3:
		await wait(0.8)
		root.get_texture().get_image().save_png("%s/wardrobe_%s_%d.png" % [out, style, k])
		for p in folk:
			p.rotation.y += PI * 0.5
	print("DONE fails=%d" % fails)
	done = true
	quit()
