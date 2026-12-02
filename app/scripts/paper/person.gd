extends RefCounted
# Makes a person in the current art style: a paper cut-out in PAPER, the 3D body in CLASSIC.
# Every place that adds someone to the world (townsfolk, shopkeepers, other players, bots, boss
# fighters, duel opponents) asks here, so the whole game switches style together.
const HeroScript = preload("res://scripts/hero.gd")
const PaperHeroScript = preload("res://scripts/paper/paper_hero.gd")

static var paper := false


static func make():
	return PaperHeroScript.new() if paper else HeroScript.new()
