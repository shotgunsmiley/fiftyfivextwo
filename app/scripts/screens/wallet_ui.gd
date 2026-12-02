extends RefCounted
# 1.7 WALLET (master prompt phase 2): the pieces the flower games show around a stake.
#   strip      fresh and eligible counters, the test label, rounds left at this stake   (A01 A10 A16 A17)
#   quote      max loss and the balances each outcome would leave, from the server        (A03 A04 A09)
#   lesson     the rules card with the ten-Emblem example you can tap through           (A02 A43 A45)
#   receipt    staked, returned, net, eligible gained, fresh left, and the receipt ID     (A11 A12 A13 A14)
#   history    every receipt, filtered by game, result, day or ID, paged                 (A18)
#   finish     session totals, one tap                                                  (A20)
# Emblems are test Emblems with no cash value; "eligible" is a preview game rule only.

const UI = preload("res://scripts/ui.gd")
const RULES_VERSION := 1
const RESULT_COL := {"win": Color("#7bd36a"), "loss": Color("#e0605a"), "push": Color("#e8b84a"), "draw": Color("#e8b84a"), "refund": Color("#9ab0c0")}


static func wallet_of(M) -> Dictionary:
	var w = M.profile.get("wallet", {})
	return w if typeof(w) == TYPE_DICTIONARY else {}


static func store(M, r: Dictionary) -> void:
	if r.has("wallet") and typeof(r["wallet"]) == TYPE_DICTIONARY:
		M.profile["wallet"] = r["wallet"]
		M.profile["balance"] = r["wallet"].get("balance", M.profile.get("balance", 0))


static func refresh(M, stake: int) -> Dictionary:
	var r: Dictionary = await M.api.get_json("/stakes?stake=%d" % stake)
	if r.get("ok", false):
		store(M, r)
	return r


# ------------------------------------------------------------------ strip
static func strip(parent: Node, M, stake: int, estimate: Dictionary, on_history: Callable, on_finish: Callable) -> void:
	var w := wallet_of(M)
	var card := UI.add_card(parent, "deep")
	var row := UI.add_row(card, 8)
	_counter(row, "FRESH", int(w.get("fresh", M.profile.get("balance", 0))), UI.TEAL_L)
	_counter(row, "ELIGIBLE", int(w.get("eligible", 0)), UI.GOLD)
	var est := ""
	if estimate.get("rounds") != null and stake > 0:
		est = "%d rounds of %d from fresh" % [int(estimate.get("rounds", 0)), stake]
		if int(estimate.get("remainder", 0)) > 0:
			est += " (last one is %d)" % int(estimate.get("remainder", 0))
	if est != "":
		UI.add_label(card, est, 15, UI.CREAM, true)
	UI.add_label(card, "TEST EMBLEMS - no cash value. Eligible is a preview game rule.", 13, UI.MUTED, true)
	var br := UI.add_row(card, 6)
	var hb := UI.add_button(br, "RECEIPTS", "stone", 40, 15)
	var fb := UI.add_button(br, "FINISH SESSION", "dark", 40, 15)
	hb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	fb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	hb.pressed.connect(on_history)
	fb.pressed.connect(on_finish)


static func _counter(row: Node, title: String, v: int, col: Color) -> void:
	var box := VBoxContainer.new()
	box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	box.add_theme_constant_override("separation", 0)
	row.add_child(box)
	UI.add_label(box, title, 14, UI.MUTED, true)
	UI.add_label(box, UI.n(v), 28, col, true)


# ------------------------------------------------------------------ quote
static func quote_text(q: Dictionary) -> String:
	if not q.get("ok", false):
		return ""
	var b: Dictionary = q.get("branches", {})
	var lines := ["MAX LOSS: %d" % int(q.get("max_loss", 0))]
	var od: String = odds_line(q.get("game", ""), q.get("odds", {}))
	if od != "":
		lines.append(od)
	for k in ["win", "push", "draw", "loss"]:
		if b.has(k):
			var x: Dictionary = b[k]
			lines.append("%s  ->  %d fresh / %d eligible  (net %s)" % [k.to_upper(), int(x["fresh"]), int(x["eligible"]), _signed(int(x["net"]))])
	if q.get("problem") != null:
		lines.append(str(q["problem"].get("message", "")))
	return "\n".join(lines)


# A09: the odds of each outcome, one line, shown beside the bet (from the quote or /luck/flowers)
static func odds_line(game: String, o) -> String:
	if typeof(o) != TYPE_DICTIONARY or o.is_empty():
		return ""
	var pc := func(x) -> String: return "%.1f%%" % (float(x) * 100.0)
	if game == "hotcold":
		return "ODDS: right call %s, wrong side %s, white/black %s. Pays %.2fx." % [pc.call(o.get("win", 0)), pc.call(o.get("loss_wrong_side", 0)), pc.call(o.get("loss_white_black", 0)), float(o.get("multiplier", 0))]
	if game == "fpoker":
		return "ODDS: win %s, push %s, lose %s. Pays %.2fx." % [pc.call(o.get("win", 0)), pc.call(o.get("push", 0)), pc.call(o.get("loss", 0)), float(o.get("multiplier", 0))]
	return ""


static func _signed(v: int) -> String:
	return ("+%d" % v) if v > 0 else str(v)


# ------------------------------------------------------------------ lesson / rules card
# The ten-Emblem example: 100 fresh, stake 10 in a duel (two tens, 5% burn).
const LESSON := {
	"win": [90, 19, "WIN: the pot is 20, 1 burns, you get 19 back. All 19 are eligible. 90 fresh stay fresh."],
	"loss": [90, 0, "LOSS: your 10 is gone. 90 fresh stay fresh, nothing becomes eligible."],
	"draw": [100, 0, "DRAW: both tens come back to where they came from. 100 fresh, 0 eligible."]}


static func lesson(parent: Node, M, on_done: Callable) -> void:
	var card := UI.add_card(parent, "dark")
	UI.add_label(card, "HOW STAKES WORK", 24, UI.AMBER)
	UI.add_label(card, "Emblems you mine are FRESH. A settled win in a wager makes its whole return ELIGIBLE. Stakes come from fresh unless you choose otherwise. Test Emblems only - no cash value.", 16)
	UI.add_label(card, "TRY IT: you have 100 fresh and stake 10.", 18, UI.CREAM)
	var out := UI.add_label(card, "Tap an outcome.", 18, UI.WHITE, true)
	var nums := UI.add_label(card, "100 fresh / 0 eligible", 24, UI.GOLD, true)
	var row := UI.add_row(card, 6)
	for k in ["win", "loss", "draw"]:
		var b := UI.add_button(row, k.to_upper(), {"win": "teal", "loss": "red", "draw": "stone"}.get(k, "stone"), 48, 18)
		b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		b.pressed.connect(func():
			var e: Array = LESSON[k]
			nums.text = "%d fresh / %d eligible" % [int(e[0]), int(e[1])]
			out.text = str(e[2]))
	UI.add_label(card, "FLOWERS: HOT pays on red, orange, yellow. COLD pays on blue, purple, pastel. WHITE or BLACK: you lose either way. A win pays about 2x and the whole return is eligible.", 15, UI.MUTED)
	var ok := UI.add_button(card, "GOT IT", "amber", 52, 20)
	ok.pressed.connect(func():
		var r: Dictionary = await M.api.post("/stakes/ack", {"version": RULES_VERSION})
		store(M, r)
		on_done.call())


# ------------------------------------------------------------------ receipt
static func receipt(parent: Node, rc: Dictionary) -> void:
	if rc.is_empty():
		return
	var card := UI.add_card(parent, "deep")
	var res := str(rc.get("result", ""))
	UI.add_label(card, "RECEIPT  %s" % str(rc.get("id", "")).to_upper(), 16, UI.MUTED)
	UI.add_label(card, "%s - %s" % [str(rc.get("game_name", "")), res.to_upper()], 20, RESULT_COL.get(res, UI.WHITE))
	var from := "%d fresh" % int(rc.get("from_fresh", 0))
	if int(rc.get("from_eligible", 0)) > 0:
		from += " + %d eligible" % int(rc.get("from_eligible", 0))
	UI.add_label(card, "Staked %d (%s)" % [int(rc.get("stake", 0)), from], 16)
	UI.add_label(card, "Returned %d   Net %s" % [int(rc.get("gross", 0)), _signed(int(rc.get("net", 0)))], 16)
	if res in ["push", "draw", "refund"]:
		UI.add_label(card, "%s: every Emblem went back to its own pile. Nothing new became eligible." % res.capitalize(), 15, UI.AMBER)
		if int(rc.get("burn", 0)) > 0:
			UI.add_label(card, "Burned from the pot: %d" % int(rc["burn"]), 15, UI.MUTED)
	else:
		UI.add_label(card, "Fresh used %d   Newly eligible %d" % [int(rc.get("fresh_consumed", 0)), int(rc.get("eligible_gained", 0))], 16)
		if int(rc.get("burn", 0)) > 0:
			UI.add_label(card, "Pot %d, burned %d" % [int(rc.get("stake", 0)) * 2, int(rc["burn"])], 15, UI.MUTED)
	UI.add_label(card, "Now: %d fresh / %d eligible" % [int(rc.get("fresh_after", 0)), int(rc.get("eligible_after", 0))], 18, UI.GOLD)


# ------------------------------------------------------------------ history
static func history(parent: Node, M, filt: Dictionary, on_close: Callable) -> void:
	var card := UI.add_card(parent, "dark")
	UI.add_label(card, "YOUR RECEIPTS", 24, UI.AMBER)
	var fr := UI.add_row(card, 4)
	for k in ["", "win", "loss", "push", "draw", "refund"]:
		var b := UI.add_button(fr, "ALL" if k == "" else k.to_upper(), "amber" if str(filt.get("result", "")) == k else "stone", 40, 15)
		b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		b.pressed.connect(func():
			filt["result"] = k
			filt["page"] = 0
			_rerender(parent, M, filt, on_close))
	var gr := UI.add_row(card, 4)
	for g in [["", "ANY"], ["hotcold", "HOT/COLD"], ["fpoker", "POKER"], ["duel", "DUEL"], ["series", "BEST OF 3"]]:
		var b := UI.add_button(gr, g[1], "amber" if str(filt.get("game", "")) == g[0] else "stone", 40, 15)
		b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		b.pressed.connect(func():
			filt["game"] = g[0]
			filt["page"] = 0
			_rerender(parent, M, filt, on_close))
	var sr := UI.add_row(card, 4)
	var inp := UI.add_input(sr, "Receipt ID or day (2026-12-02)")
	inp.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	inp.text = str(filt.get("search", ""))
	var go := UI.add_button(sr, "FIND", "stone", 44, 15)
	go.pressed.connect(func():
		filt["search"] = inp.text.strip_edges()
		filt["page"] = 0
		_rerender(parent, M, filt, on_close))
	var list := VBoxContainer.new()
	list.add_theme_constant_override("separation", 6)
	card.add_child(list)
	UI.add_label(list, "Loading...", 16, UI.MUTED)
	var nav := UI.add_row(card, 6)
	var back := UI.add_button(card, "BACK", "amber", 50, 18)
	back.pressed.connect(on_close)
	var path := "/stakes/receipts?page=%d" % int(filt.get("page", 0))
	if str(filt.get("result", "")) != "":
		path += "&result=" + str(filt["result"])
	if str(filt.get("game", "")) != "":
		path += "&game=" + str(filt["game"])
	var s := str(filt.get("search", ""))
	if s != "":
		path += ("&day=" if s.count("-") == 2 and s.length() == 10 else "&id=") + s.uri_encode()
	var r: Dictionary = await M.api.get_json(path)
	if not is_instance_valid(list):
		return
	UI.clear(list)
	if not r.get("ok", false):
		UI.add_label(list, str(r.get("message", "Could not load receipts.")), 16, UI.RED)
		return
	if (r.get("receipts", []) as Array).is_empty():
		UI.add_label(list, "No receipts match.", 16, UI.MUTED)
	for rc in r.get("receipts", []):
		var t := Time.get_datetime_string_from_unix_time(int(float(rc.get("t", 0))) + _tz_offset(), true)
		var res := str(rc.get("result", ""))
		var l := UI.add_label(list, "%s  %s  %s  stake %d  net %s\n%s   now %d fresh / %d eligible" % [t.substr(5, 11), str(rc.get("game_name", "")), res.to_upper(),
			int(rc.get("stake", 0)), _signed(int(rc.get("net", 0))), str(rc.get("id", "")).to_upper(), int(rc.get("fresh_after", 0)), int(rc.get("eligible_after", 0))], 14, RESULT_COL.get(res, UI.WHITE))
		l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	UI.add_label(nav, "Page %d of %d (%d)" % [int(r.get("page", 0)) + 1, int(r.get("pages", 1)), int(r.get("total", 0))], 15, UI.MUTED)
	if int(r.get("page", 0)) > 0:
		var pb := UI.add_button(nav, "NEWER", "stone", 40, 15)
		pb.pressed.connect(func():
			filt["page"] = int(filt.get("page", 0)) - 1
			_rerender(parent, M, filt, on_close))
	if int(r.get("page", 0)) + 1 < int(r.get("pages", 1)):
		var nb := UI.add_button(nav, "OLDER", "stone", 40, 15)
		nb.pressed.connect(func():
			filt["page"] = int(filt.get("page", 0)) + 1
			_rerender(parent, M, filt, on_close))


static func _rerender(parent: Node, M, filt: Dictionary, on_close: Callable) -> void:
	UI.clear(parent)
	history(parent, M, filt, on_close)


static func _tz_offset() -> int:
	return int(Time.get_time_zone_from_system().get("bias", 0)) * 60


# ------------------------------------------------------------------ finish session
static func finish(parent: Node, M, on_close: Callable) -> void:
	var r: Dictionary = await M.api.post("/stakes/finish", {})
	store(M, r)
	var card := UI.add_card(parent, "dark")
	UI.add_label(card, "SESSION FINISHED", 24, UI.AMBER)
	if not r.get("ok", false):
		UI.add_label(card, str(r.get("message", "Could not reach the server. Your rounds are safe on the server.")), 16, UI.RED)
	else:
		var s = r.get("session")
		if s == null:
			UI.add_label(card, "No rounds this session.", 18)
		else:
			UI.add_label(card, "%d minutes, %d rounds, %d staked" % [int(s["minutes"]), int(s["rounds"]), int(s["staked"])], 18)
			UI.add_label(card, "Returned %d   Net %s" % [int(s["gross"]), _signed(int(s["net"]))], 18)
			UI.add_label(card, "Newly eligible %d   Mined/checked in %d" % [int(s["eligible_gained"]), int(s["earned"])], 18)
			UI.add_label(card, "Started %d fresh / %d eligible\nNow %d fresh / %d eligible" % [int(s["fresh_start"]), int(s["eligible_start"]), int(s["fresh_now"]), int(s["eligible_now"])], 18, UI.GOLD)
		if int(r.get("pending", 0)) > 0:
			UI.add_label(card, str(r.get("message", "")), 15, UI.AMBER)
	var b := UI.add_button(card, "DONE", "amber", 52, 20)
	b.pressed.connect(on_close)
