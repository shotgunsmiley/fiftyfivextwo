extends "res://scripts/screens/market.gd"
# THE ULTIMATE EXCHANGE - the trading post (1.3). Players buy and sell ore, gems and fish
# with each other for Emblems, using the same player market the server already runs.
#  BUY        other players' offers
#  SELL       list your own items at your price
#  MY OFFERS  what you have up for sale; cancel to take it back
# The flower games that used to live here moved to the FLOWERS tab of Sand Duel.


func init(m) -> void:
	title_text = "ULTIMATE EXCHANGE"
	sub_text = "The trading post. Buy and sell with other players. Test Emblems, no cash value."
	tab_keys = ["buy", "sell", "mine"]
	tab_labels = ["BUY", "SELL", "MY OFFERS"]
	super.init(m)
