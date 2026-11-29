extends VBoxContainer
# THE FLOWER GARDEN (1.3) - its own fenced place right next to the Ultimate Exchange.
# Hot/Cold and Flower Poker (flowers.gd), with the flowers growing on the beds in 3D.
# Opens as a low panel so the camera can look over your shoulder at the beds.

const UI = preload("res://scripts/ui.gd")
const FlowerGames = preload("res://scripts/screens/flowers.gd")

var M
var body: VBoxContainer


func init(m) -> void:
	M = m
	size_flags_vertical = Control.SIZE_EXPAND_FILL
	UI.add_title(self, "FLOWER GARDEN")
	body = UI.add_scroll(self)


func on_open() -> void:
	UI.clear(body)
	var fg = FlowerGames.new()
	fg.in_world = true
	body.add_child(fg)
	fg.init(M)


func on_close() -> void:
	if M and M.world:
		M.world.clear_flowers()
		# swing the camera round to the south side so you look back over the garden at the
		# Exchange (from behind you the pavilion's columns would block the view)
		if M.world.area == "town" and M.world.hero != null:
			M.world._yaw_goal = M.world.hero.rotation.y + PI
