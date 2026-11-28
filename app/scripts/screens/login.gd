extends VBoxContainer
# Sign in or create an account. Username + password; the server keeps the account.
# New accounts also give a date of birth (18+ only) and accept the Terms and Privacy Policy.

signal logged_in(token: String, profile: Dictionary)

const UI = preload("res://scripts/ui.gd")
const ApiScript = preload("res://scripts/api.gd")

const TERMS_URL := "https://shotgunsmiley.github.io/fiftyfivextwo/terms.html"
const PRIVACY_URL := "https://shotgunsmiley.github.io/fiftyfivextwo/privacy.html"
const TERMS_VERSION := "2026-11-21"
const MIN_AGE := 18
const HINT := "New here? Pick a name and password, add your date of birth, tick the box, then tap CREATE."
const SERVER_ERRORS := {
	"underage": "You must be 18 or older to play fiftyfiveXtwo.",
	"terms_required": "Please accept the Terms to continue.",
}

var M
var user_in: LineEdit
var pass_in: LineEdit
var invite_in: LineEdit
var dob_in: LineEdit
var terms_chk: CheckBox
var create_btn: Button
var status: Label
var busy := false
var dob_warned := false      # the status line is showing a date-of-birth problem


func init(m) -> void:
	M = m
	add_theme_constant_override("separation", 14)
	var card := UI.add_card(self, "deep")
	UI.add_title(card, "FIFTYFIVEXTWO", "Mine Emblem ore. Forge your gear. Prove your skill.")
	UI.add_space(card, 8)
	user_in = UI.add_input(card, "Username (3-16 letters, numbers, _)")
	pass_in = UI.add_input(card, "Password (6+ characters)", true)
	invite_in = UI.add_input(card, "Invite code (optional, new accounts)")
	pass_in.text_submitted.connect(func(_t): _go("/auth/login"))
	# new accounts only: date of birth, then the 18+ / Terms box
	UI.add_label(card, "New account? Also fill in:", 18, UI.AMBER)
	dob_in = UI.add_input(card, "Date of birth (YYYY-MM-DD)")
	dob_in.max_length = 10
	dob_in.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
	dob_in.text_changed.connect(_on_dob_changed)
	terms_chk = UI.add_check(card, "I am 18 or older and accept the Terms and Privacy Policy")
	terms_chk.toggled.connect(func(_on): _refresh_create())
	var links := UI.add_row(card, 6)
	var tb := UI.add_button(links, "READ TERMS", "dark", 46, 17)
	tb.pressed.connect(func(): OS.shell_open(TERMS_URL))
	var pb := UI.add_button(links, "READ PRIVACY", "dark", 46, 17)
	pb.pressed.connect(func(): OS.shell_open(PRIVACY_URL))
	var row := UI.add_row(card)
	var login := UI.add_button(row, "LOG IN", "amber")
	login.pressed.connect(func(): _go("/auth/login"))
	create_btn = UI.add_button(row, "CREATE", "teal")
	create_btn.pressed.connect(func(): _go("/auth/register"))
	status = UI.add_label(card, HINT, 20, UI.MUTED, true)
	UI.add_label(card, "Emblems are a test balance with no cash value. New Emblems are only created by your phone acting as a network node while you mine.", 16, UI.MUTED, true)
	var adv := UI.add_button(card, "SERVER SETTINGS", "dark", 48, 18)
	adv.pressed.connect(_server_box)
	_refresh_create()


# Digits only; the dashes are put in for you, so the number keypad is enough.
func _on_dob_changed(t: String) -> void:
	var digits := ""
	for ch in t:
		if ch >= "0" and ch <= "9" and digits.length() < 8:
			digits += ch
	var f := digits.substr(0, 4)
	if digits.length() > 4:
		f += "-" + digits.substr(4, 2)
	if digits.length() > 6:
		f += "-" + digits.substr(6, 2)
	if f != t:
		dob_in.text = f
		dob_in.caret_column = f.length()
	_refresh_create()


# Returns the date as "YYYY-MM-DD" if it is a real, past date, otherwise "".
func _valid_dob() -> String:
	var t := dob_in.text.strip_edges()
	if t.length() != 10 or t[4] != "-" or t[7] != "-":
		return ""
	var ys := t.substr(0, 4)
	var ms := t.substr(5, 2)
	var ds := t.substr(8, 2)
	if not (ys.is_valid_int() and ms.is_valid_int() and ds.is_valid_int()):
		return ""
	var y := ys.to_int()
	var mo := ms.to_int()
	var d := ds.to_int()
	if y < 1900 or mo < 1 or mo > 12 or d < 1:
		return ""
	var dim := [31, 29 if (y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
	if d > int(dim[mo - 1]):
		return ""
	var now := Time.get_date_dict_from_system()
	if y * 10000 + mo * 100 + d > int(now["year"]) * 10000 + int(now["month"]) * 100 + int(now["day"]):
		return ""
	return t


# Whole years old today for a valid "YYYY-MM-DD".
func _age(dob: String) -> int:
	var y := dob.substr(0, 4).to_int()
	var mo := dob.substr(5, 2).to_int()
	var d := dob.substr(8, 2).to_int()
	var now := Time.get_date_dict_from_system()
	var a := int(now["year"]) - y
	if int(now["month"]) < mo or (int(now["month"]) == mo and int(now["day"]) < d):
		a -= 1
	return a


# CREATE only works once the date of birth is valid (and 18+) and the box is ticked.
func _refresh_create() -> void:
	var dob := _valid_dob()
	var ok_age := dob != "" and _age(dob) >= MIN_AGE
	create_btn.disabled = busy or not (ok_age and terms_chk.button_pressed)
	if dob != "" and not ok_age:
		_say(SERVER_ERRORS["underage"], UI.RED)
		dob_warned = true
	elif dob == "" and dob_in.text.length() == 10:
		_say("That date of birth does not look right. Use YYYY-MM-DD.", UI.RED)
		dob_warned = true
	elif dob_warned:
		dob_warned = false
		_say(HINT, UI.MUTED)


func _say(t: String, c: Color) -> void:
	status.text = t
	status.add_theme_color_override("font_color", c)


func _go(path: String) -> void:
	if busy:
		return
	var uname := user_in.text.strip_edges()
	if uname.length() < 3 or pass_in.text.length() < 6:
		_say("Usernames need 3+ characters and passwords 6+.", UI.RED)
		return
	var body := {"username": uname, "password": pass_in.text, "invite": invite_in.text.strip_edges()}
	if path == "/auth/register":
		var dob := _valid_dob()
		if dob == "":
			_say("Enter your date of birth as YYYY-MM-DD.", UI.RED)
			return
		if _age(dob) < MIN_AGE:
			_say(SERVER_ERRORS["underage"], UI.RED)
			return
		if not terms_chk.button_pressed:
			_say(SERVER_ERRORS["terms_required"], UI.RED)
			return
		body["dob"] = dob
		body["terms_accepted"] = true
		body["terms_version"] = TERMS_VERSION
	busy = true
	_refresh_create()
	_say("Working...", UI.MUTED)
	var r: Dictionary = await M.api.post(path, body)
	busy = false
	_refresh_create()
	if r.get("ok", false):
		M.play("coin")
		logged_in.emit(str(r["token"]), r["profile"])
	else:
		var err := str(r.get("error", ""))
		_say(str(SERVER_ERRORS.get(err, r.get("message", "Could not sign in."))), UI.RED)
		M.play("buzz")


func _server_box() -> void:
	var card := UI.add_card(self, "dark")
	UI.add_label(card, "Server address (leave empty for the default):", 18, UI.MUTED)
	var e := UI.add_input(card, ApiScript.DEFAULT_SERVER)
	e.text = str(M.settings.get("server", ""))
	var save := UI.add_button(card, "SAVE SERVER", "stone", 52, 20)
	save.pressed.connect(func():
		var v := e.text.strip_edges().trim_suffix("/")
		M.settings["server"] = v
		M.api.base_url = v if v != "" else ApiScript.DEFAULT_SERVER
		M.save_settings()
		status.text = "Server set to " + M.api.base_url
	)
