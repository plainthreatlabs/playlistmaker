"""PlaylistMaker: a web form that writes Navidrome smart-playlist (.nsp) files.

Fill in a name, rules, sort and limit; the file lands in /playlists (mount Navidrome's playlists folder there) and
Navidrome picks it up on its next scan. Existing smart playlists are listed with Edit, Duplicate and
Delete, and examples fill in the form. With a Navidrome account set, Preview shows the songs the rules match.

On first start it needs no settings: the setup page (opened with a code printed to the log) asks for the page login,
Navidrome's address and an optional Navidrome account, and saves them to settings.json in DATA_DIR. The same answers
can also come from the environment, which wins. The page is behind a login (HTTP Basic); until one is chosen only
the setup page, /health and the logo answer. Only *.nsp files in the playlists folder are ever touched.
"""
import base64
import hashlib
import hmac
import http.client
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pagekit as pk  # noqa: E402
import updates  # noqa: E402

VERSION = "1.4.0"       # the release this is; the release workflow refuses a tag that doesn't match it

PORT = int(os.environ.get("PORT", "9718"))
DIR = os.environ.get("PLAYLIST_DIR", "/playlists")
# The setup page saves its answers here (settings.json, readable by PlaylistMaker's user only). A setting in the
# environment (.env) wins over a saved one, so the setup page never appears when .env already has them all.
DATA_DIR = os.environ.get("DATA_DIR", "/data")
SETTINGS_FILE = os.path.join(DATA_DIR, "settings.json")
DEFAULT_URL = "http://navidrome:4533"
# The names the page is opened under. A form post from any other site is refused (a browser sends a saved login along).
# Empty = the name the request was sent to (its Host header), which is right unless a proxy in front changes it.
ALLOWED = {h.strip().lower() for h in os.environ.get("ALLOWED_HOSTS", "").split(",") if h.strip()}
SETUP_CODE = pk.new_code()      # printed to the log at start while setup is needed; opens the setup page
# Set by apply_settings() from the environment and settings.json:
# the page login (no password = only the setup page and /health answer: the page writes and deletes files),
# Navidrome's address, and an optional Navidrome admin account, used to remove a deleted or renamed playlist in
# Navidrome too (it never drops one by itself when its file goes) and for Preview.
PAGE_USER = PAGE_PASSWORD = PAGE_HASH = NAVIDROME_URL = ND_USER = ND_PASS = ""
CAN_PREVIEW = False
FROM_ENV = set()            # the settings .env holds, which the setup and settings pages show but can't change
SETTINGS_ERROR = ""         # settings.json is there but can't be read: the page says so instead of opening setup
_good_logins = set()        # digests of Authorization headers that matched, so the slow hash runs once per login
# Logins not seen before are checked one at a time, and a wrong one holds the next back LOGIN_WAIT seconds, so
# guessing the page password is slow even in parallel (as pagekit.code_ok does for the setup code). A login
# that worked once skips the queue, so its owner isn't slowed down by someone guessing.
LOGIN_WAIT = 2.0
_login_lock = threading.Lock()
_login_queue = threading.BoundedSemaphore(8)
# Logins refused unchecked because the queue was full: counted, and logged at most once a minute, so a flood
# can't fill the log.
_busy = {"n": 0, "logged": 0.0}
_busy_lock = threading.Lock()
_settings_lock = threading.Lock()


def _env(name):
    return os.environ.get(name, "").replace("\ufeff", "").strip()


def apply_settings(saved):
    """Use these saved settings, with each one the environment sets taking its place."""
    global PAGE_USER, PAGE_PASSWORD, PAGE_HASH, NAVIDROME_URL, ND_USER, ND_PASS, CAN_PREVIEW, FROM_ENV
    env = {k for k in ("PAGE_USER", "PAGE_PASSWORD", "NAVIDROME_URL") if _env(k)}
    if _env("NAVIDROME_USER") or _env("NAVIDROME_PASSWORD"):        # the account is a pair: both from one place
        env |= {"NAVIDROME_USER", "NAVIDROME_PASSWORD"}
    FROM_ENV = env              # swapped whole, so another request never sees it half-built
    pick = {k: (_env(k) if k in FROM_ENV else str(saved.get(k) or "")) for k in
            ("PAGE_USER", "NAVIDROME_URL", "NAVIDROME_USER", "NAVIDROME_PASSWORD")}
    PAGE_USER = pick["PAGE_USER"] or "playlistmaker"
    PAGE_PASSWORD = _env("PAGE_PASSWORD")
    PAGE_HASH = "" if PAGE_PASSWORD else str(saved.get("PAGE_PASSWORD_HASH") or "")
    NAVIDROME_URL = pick["NAVIDROME_URL"] or DEFAULT_URL
    ND_USER, ND_PASS = pick["NAVIDROME_USER"], pick["NAVIDROME_PASSWORD"]
    CAN_PREVIEW = bool(ND_USER and ND_PASS)
    _good_logins.clear()


def load():
    """Read settings.json and apply it. A file that can't be read shuts the page rather than reopening setup."""
    global SETTINGS_ERROR
    try:
        saved = pk.load_settings(SETTINGS_FILE)
        SETTINGS_ERROR = ""
    except (OSError, ValueError) as e:
        saved = {}
        SETTINGS_ERROR = f"{SETTINGS_FILE} can't be read ({type(e).__name__}). Fix it, or delete it to run setup again."
        print(SETTINGS_ERROR, flush=True)
    apply_settings(saved)


def setup_needed():
    return not (PAGE_PASSWORD or PAGE_HASH) and not SETTINGS_ERROR


load()

# field -> (label, kind). kind picks the operators and the value box.
FIELDS = {
    "genre": ("Genre", "text"), "artist": ("Artist", "text"), "albumartist": ("Album artist", "text"),
    "album": ("Album", "text"), "title": ("Title", "text"),
    "year": ("Year", "number"), "rating": ("Rating (stars)", "number"), "playcount": ("Play count", "number"),
    "duration": ("Length in seconds", "number"), "bpm": ("Tempo (BPM)", "number"),
    "loved": ("Loved", "bool"),
    "dateadded": ("Date added", "date"), "lastplayed": ("Last played", "date"),
}
OPS = {
    "text": [("contains", "contains"), ("notContains", "does not contain"), ("is", "is"), ("isNot", "is not"),
             ("startsWith", "starts with"), ("endsWith", "ends with")],
    "number": [("is", "is"), ("isNot", "is not"), ("gt", "is more than"), ("lt", "is less than"),
               ("inTheRange", "is between")],
    "bool": [("is", "is")],
    "date": [("inTheLast", "in the last"), ("notInTheLast", "not in the last"),
             ("after", "after"), ("before", "before")],
}
SORTS = [("random", "Random"), ("", "Navidrome's default"), ("title", "Title"), ("artist", "Artist"), ("album", "Album"), ("year", "Year"),
         ("rating", "Rating"), ("playcount", "Play count"), ("lastplayed", "Last played"), ("dateadded", "Date added")]
_TXT, _NUM, _DATE = ("A to Z", "Z to A"), ("Lowest first", "Highest first"), ("Oldest first", "Newest first")
SORT_DIRS = {"title": _TXT, "artist": _TXT, "album": _TXT, "year": _DATE, "lastplayed": _DATE, "dateadded": _DATE,
             "rating": _NUM, "playcount": _NUM}
LIMIT_MAX = 5000
BAD_NAME = re.compile(r'[\x00-\x1f/\\:*?"<>|]')
# Preview: Navidrome has no "what would these rules match" call, so the page makes a private playlist from the
# rules, reads its first songs and deletes it again. Only with the account above, and only on a button press.
PREVIEW_NAME = "PlaylistMaker preview (temporary)"
PREVIEW_SONGS = 20
_preview_lock = threading.Lock()        # one at a time: each run clears leftovers of earlier ones by this name
PER_USER = {"loved", "rating", "playcount", "lastplayed"}       # these differ between Navidrome accounts

# Examples that fill in the form (nothing is saved until Save). Only these keys are looked up, never echoed.
STARTERS = {
    "recent": {"name": "Recently added", "all": [{"inTheLast": {"dateadded": 30}}], "sort": "dateadded", "order": "desc", "limit": 200},
    "never": {"name": "Never played", "all": [{"is": {"playcount": 0}}], "sort": "random", "limit": 100},
    "top": {"name": "Top rated", "all": [{"gt": {"rating": 3}}], "sort": "rating", "order": "desc", "limit": 200},
    "forgotten": {"name": "Forgotten favourites", "all": [{"is": {"loved": True}}, {"notInTheLast": {"lastplayed": 365}}],
                  "sort": "random", "limit": 100},
    "nineties": {"name": "The 90s", "all": [{"inTheRange": {"year": [1990, 1999]}}], "sort": "random", "limit": 200},
}


def log(msg):
    print(time.strftime("%Y-%m-%d %H:%M:%S"), msg, flush=True)


# The daily update check and the Updates page (updates.py); its answer is kept in DATA_DIR when it can be written.
UPDATES = updates.Updates("PlaylistMaker", "plainthreatlabs/playlistmaker", VERSION, DATA_DIR, log)


def _nd(path, token=None, body=None, method=None, headers_into=None, base=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["x-nd-authorization"] = "Bearer " + token
    req = urllib.request.Request((base or NAVIDROME_URL).rstrip("/") + path, headers=headers, method=method,
                                 data=json.dumps(body).encode() if body is not None else None)
    with urllib.request.urlopen(req, timeout=10) as r:
        raw = r.read()
        if headers_into is not None:        # lower-cased: a proxy may change how a header name is written
            headers_into.update((k.lower(), v) for k, v in r.headers.items())
    return json.loads(raw) if raw else None


# PlaylistMaker's Navidrome login, kept between calls: Navidrome allows only a few logins in a row (5 in 20 s by
# default) and answers 429 after that, so a login per click failed after a few previews.
_session = {"key": None, "token": ""}
_session_lock = threading.Lock()


def _nd_account(path, body=None, method=None, headers_into=None):
    """A Navidrome API call as PlaylistMaker's account. Logs in when there is no token for the current settings
    yet, and once more when Navidrome refuses the one it has (expired, or the password was changed there)."""
    key = (NAVIDROME_URL, ND_USER, ND_PASS)
    refused = None
    for _ in range(2):
        with _session_lock:
            # after a 401, log in again only if no other thread has done so meanwhile
            if _session["key"] != key or (refused and _session["token"] == refused):
                _session["key"] = None          # no stale token if this login fails
                _session["token"] = _nd("/auth/login", body={"username": key[1], "password": key[2]},
                                        base=key[0])["token"]
                _session["key"] = key
            token = _session["token"]
        try:
            return _nd(path, token, body, method, headers_into, base=key[0])
        except urllib.error.HTTPError as e:
            if e.code != 401 or refused:
                raise
            refused = token
    return None     # not reached: the second pass returns or raises


def _nd_reason(e):
    """A short reason for a failed Navidrome call, for the page."""
    if isinstance(e, urllib.error.HTTPError):
        if e.code == 429:
            return "Navidrome refused for a moment after several logins in a row (429)"
        return "Navidrome refused the login" if e.code in (401, 403) else f"Navidrome answered {e.code}"
    return "Navidrome didn't answer"


def navidrome_preview(nsp):
    """(how many songs match, [(title, artist)] of the first PREVIEW_SONGS) for these rules, made in Navidrome as a
    private playlist that is deleted again. Raises OSError/ValueError/KeyError when Navidrome fails."""
    rules = {k: nsp[k] for k in ("all", "any", "sort", "order", "limit") if k in nsp}
    with _preview_lock:
        for p in _nd_account("/api/playlist?_start=0&_end=1000") or []:       # left by a run that was cut off
            # An admin sees every user's playlists: only a smart one of this account's, by this name, is ours.
            if isinstance(p, dict) and p.get("name") == PREVIEW_NAME and p.get("ownerName") == ND_USER and p.get("rules"):
                _nd_account("/api/playlist/" + urllib.parse.quote(p["id"]), method="DELETE")
        made = _nd_account("/api/playlist", {"name": PREVIEW_NAME, "public": False, "rules": rules})
        pid = urllib.parse.quote(made["id"])
        try:
            got = {}
            tracks = _nd_account(f"/api/playlist/{pid}/tracks?_start=0&_end={PREVIEW_SONGS}", headers_into=got) or []
        finally:
            _nd_account("/api/playlist/" + pid, method="DELETE")
    total = int(got.get("x-total-count") or len(tracks))
    return total, [(str(t.get("title") or ""), str(t.get("artist") or "")) for t in tracks if isinstance(t, dict)]


def navidrome_remove(name):
    """Remove the Navidrome playlist built from <name>.nsp. Returns None when no account is set up, else
    (True, how many removed) or (False, a short reason)."""
    if not (ND_USER and ND_PASS):
        return None
    try:
        found = _nd_account("/api/playlist?_start=0&_end=1000") or []
        ids = [p["id"] for p in found if os.path.basename(p.get("path") or "") == name + ".nsp"]
        for i in ids:
            _nd_account("/api/playlist/" + urllib.parse.quote(i), method="DELETE")
        return True, len(ids)
    except urllib.error.HTTPError as e:
        return False, _nd_reason(e)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:    # the last two: an odd answer
        log(f"navidrome_remove({name}) failed: {type(e).__name__}: {e}")
        return False, _nd_reason(e)


def clean_url(text):
    """Navidrome's address without a trailing slash, or "" when it isn't a plain http(s) address."""
    url = (text or "").strip().rstrip("/")
    try:
        p = urllib.parse.urlsplit(url)
        _ = p.port      # raises ValueError on a port that isn't a number
    except ValueError:
        return ""
    if p.scheme not in ("http", "https") or not p.hostname or p.username or p.password or p.query or p.fragment:
        return ""
    return url


def check_navidrome(url, user, password):
    """"" when Navidrome answers at `url` and takes the account (when one is given), else what to fix (plain text)."""
    try:
        if user:
            got = _nd("/auth/login", body={"username": user, "password": password}, base=url)
            if not isinstance(got, dict) or not got.get("token"):
                return f"Something answered at {url}, but not like Navidrome does."
            if not got.get("isAdmin"):
                return f"Navidrome took the login, but {user} isn't an admin, so it can't remove other users' playlists."
        else:
            got = _nd("/rest/ping?f=json", base=url)       # answers without a login, with an error that names it
            if not isinstance(got, dict) or "subsonic-response" not in got:
                return f"Something answered at {url}, but not like Navidrome does."
    except urllib.error.HTTPError as e:
        if user and e.code in (401, 403):
            return "Navidrome refused that user name and password."
        if e.code == 429:       # Navidrome's limit on logins in a row; the address is right
            return "Navidrome refused for a moment after several logins in a row (HTTP 429). Wait half a minute and save again."
        return f"Navidrome's address answered with an error (HTTP {e.code}). Check the address."
    except (ValueError, http.client.HTTPException):     # not JSON, or not HTTP at all (e.g. another service's port)
        return f"Something answered at {url}, but not like Navidrome does."
    except OSError:
        return (f"Nothing answered at {url}. Use an address PlaylistMaker's container can reach: localhost is the "
                "container itself, so use the server's name or address.")
    return ""


def basic_ok(header):
    """True when `header` is the right HTTP Basic login. Never true without a page password. None (also
    false) when too many logins are waiting and this one was refused without being checked."""
    if not (PAGE_PASSWORD or PAGE_HASH) or not (header or "").startswith("Basic "):
        return False
    # keyed on the password in use too, so a login checked against the old one just before a change can't
    # leave an entry that still opens the page afterwards
    digest = hashlib.sha256(f"{PAGE_HASH or PAGE_PASSWORD}\n{header}".encode()).digest()
    if digest in _good_logins:
        return True
    if not _login_queue.acquire(blocking=False):    # a flood: refused unchecked, so it can't pile up threads
        return None
    try:
        with _login_lock:
            if _login_matches(header):
                _good_logins.add(digest)
                return True
            time.sleep(LOGIN_WAIT)
            return False
    finally:
        _login_queue.release()


def _log_busy(address):
    with _busy_lock:
        _busy["n"] += 1
        now = time.monotonic()
        if _busy["logged"] and now - _busy["logged"] < 60:
            return
        n, _busy["n"], _busy["logged"] = _busy["n"], 0, now
    log(f"{n} page login(s) refused unchecked, too many at once; the last from {address}")


def _login_matches(header):
    try:
        user, _, password = base64.b64decode(header[6:], validate=True).decode("utf-8").partition(":")
    except ValueError:
        return False
    # both checked in full, so the time taken doesn't show which one was wrong
    pw_ok = (hmac.compare_digest(password.encode(), PAGE_PASSWORD.encode()) if PAGE_PASSWORD
             else pk.password_ok(password, PAGE_HASH))
    return bool(hmac.compare_digest(user.encode(), PAGE_USER.encode()) & pw_ok)


def safe_name(name):
    name = re.sub(r"\s+", " ", BAD_NAME.sub(" ", name or "")).strip(" .")     # "../x" is "x", not " x"
    return name[:80].rstrip(" .")


def path_for(name):
    return os.path.join(DIR, name + ".nsp")


def op_kind(field):
    return FIELDS[field][1]


def parse_rules(form):
    """Turn the posted form into (nsp dict, error). Raises nothing; returns (None, message) on bad input."""
    name = safe_name(form.get("name", [""])[0])
    if not name:
        return None, "Give the playlist a name."
    fields, ops = form.get("rf", []), form.get("ro", [])
    v1, v2 = form.get("rv", []), form.get("rv2", [])
    rules = []
    for i, field in enumerate(fields):
        op, a, b = (ops[i] if i < len(ops) else ""), (v1[i] if i < len(v1) else "").strip(), (v2[i] if i < len(v2) else "").strip()
        if not field and not a:
            continue                                  # a blank row
        if field not in FIELDS:
            return None, f"Row {i + 1}: pick a field."
        kind = op_kind(field)
        if op not in dict(OPS[kind]):
            return None, f"Row {i + 1}: pick what to do with {FIELDS[field][0].lower()}."
        if kind == "bool":
            val = a == "true"
        elif kind == "text":
            if not a:
                return None, f"Row {i + 1}: enter a value for {FIELDS[field][0].lower()}."
            val = a
        elif kind == "date":
            if op in ("inTheLast", "notInTheLast"):
                if not a.isdecimal():                 # not isdigit: that takes "²", which int() refuses
                    return None, f"Row {i + 1}: enter a whole number of days."
                val = int(a)
            else:
                if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", a):
                    return None, f"Row {i + 1}: enter a date like 2026-03-15."
                val = a
        else:
            try:
                num = float(a)
                val = int(num) if num == int(num) else num
                if op == "inTheRange":
                    num2 = float(b)
                    val = [val, int(num2) if num2 == int(num2) else num2]
            except (ValueError, OverflowError):
                return None, f"Row {i + 1}: enter a number" + (" in both boxes." if op == "inTheRange" else ".")
        rules.append({op: {field: val}})
    if not rules:
        return None, "Add at least one rule."
    mode = "any" if form.get("mode", ["all"])[0] == "any" else "all"
    nsp = {"name": name}
    comment = form.get("comment", [""])[0].strip()[:300]
    if comment:
        nsp["comment"] = comment
    nsp[mode] = rules
    sort = form.get("sort", ["random"])[0]
    if sort not in dict(SORTS):
        sort = "random"
    if sort:                                           # empty = leave it to Navidrome's default
        nsp["sort"] = sort
        if sort != "random" and form.get("order", ["asc"])[0] == "desc":
            nsp["order"] = "desc"      # not "-year": older Navidrome reads only this, newer reads both
    lim = form.get("limit", [""])[0].strip()
    if lim:
        if not lim.isdecimal() or not 0 < int(lim) <= LIMIT_MAX:
            return None, f"Limit must be a whole number from 1 to {LIMIT_MAX}, or empty for no limit."
        nsp["limit"] = int(lim)
    if form.get("public", [""])[0] == "yes":
        nsp["public"] = True
    return nsp, None


def list_playlists():
    out = []
    try:
        # only files the page can open by name: X.NSP is one on a Windows or Mac folder, not on Linux
        names = sorted(f for f in os.listdir(DIR) if f.lower().endswith(".nsp") and os.path.isfile(path_for(f[:-4])))
    except OSError:
        return out
    for f in names:
        try:
            with open(os.path.join(DIR, f), encoding="utf-8") as fh:
                d = json.load(fh)
            out.append((f[:-4], d if isinstance(d, dict) else None))
        except (OSError, ValueError):
            out.append((f[:-4], None))
    return out


def describe_rule(rule):
    (op, body), = rule.items()
    if op in ("all", "any"):                      # a group made by hand: describe what is inside it
        return ("All of: " if op == "all" else "Any of: ") + " · ".join(describe_rule(r) for r in body)
    (field, val), = body.items()
    if field not in FIELDS:
        return f"{pk.esc(field)} {pk.esc(op)} {pk.esc(val)}"
    label = FIELDS[field][0]
    opname = pk.esc(dict(OPS[op_kind(field)]).get(op, op))
    if field == "loved":
        return "Loved" if val else "Not loved"
    if isinstance(val, list):
        val = f"{val[0]} and {val[1]}"
    unit = " days" if op in ("inTheLast", "notInTheLast") else ""
    return f"{label} {opname} <b>{pk.esc(val)}</b>{unit}"


def summary(nsp):
    """The rules as HTML: a lead line, then one line per rule."""
    mode = "all" if "all" in nsp else "any"
    rules = nsp.get(mode, [])
    try:
        parts = [describe_rule(r) for r in rules]
    except Exception:
        return "Custom rules made outside this page."
    if not parts:
        return "No rules."
    lead = "Songs that match all of these:" if mode == "all" else "Songs that match any of these:"
    return f'<div class="cnote">{lead}</div>' + "".join(f'<div class="rl">{p}</div>' for p in parts)


def descending(nsp):
    """Navidrome's "-year" sorts one field down; "order": "desc" reverses the whole sort, so both together go up."""
    return str(nsp.get("sort") or "").startswith("-") != (str(nsp.get("order") or "").lower() == "desc")


def sort_text(nsp):
    s = str(nsp.get("sort") or "")
    if not s:
        return "Navidrome's default"
    if s == "random":
        return "Random"
    key = s.lstrip("-+")
    pair = SORT_DIRS.get(key, _NUM)
    way = pair[1 if descending(nsp) else 0]
    way = way if way[1:3] == " t" else way[0].lower() + way[1:]       # keep "A to Z" capitalised
    return f"{dict(SORTS).get(key, key)}, {way}"


# PlaylistMaker's mark: a P around a small dot, in the same style as Curator's. Served as the favicon and drawn
# beside every page title.
LOGO = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="14" fill="#1c1c1a"/>'
        '<path d="M21 50V14h10a13 13 0 0 1 0 26h-10" fill="none" stroke="#f7f5ef" stroke-width="7" stroke-linecap="round" '
        'stroke-linejoin="round"/><circle cx="32" cy="27" r="5" fill="#f2a93b"/></svg>')
BRAND_CSS = ('h1::before{content:"";display:inline-block;width:1.3em;height:1.3em;margin-right:.42em;vertical-align:-.3em;'
             'border-radius:22%;box-shadow:0 0 0 1px #4a5560;'   # a ring: the dark mark sits on the dark top panel
             f'background:url("data:image/svg+xml,{urllib.parse.quote(LOGO)}") center/contain no-repeat}}')
ICON_HEADERS = {"Cache-Control": "public, max-age=86400"}

# Labels, inputs, buttons, hints and the menu row come from pagekit, the same in every app; this is only what this
# page has of its own.
CSS = BRAND_CSS + """
.pf{background:#fff;border-radius:6px;padding:6px 18px 18px;margin:0 0 20px}
.pf>h2:first-child{margin-top:18px}.head .cact{margin:0}
.pf label{display:block;font-weight:600;font-size:13.5px;margin:14px 0 4px}
.pf input[type=text],.pf input[type=password],.pf input[type=number],.pf input[type=date],.pf select{width:100%%;
  padding:9px 11px;min-height:42px}
.pf .row{display:grid;grid-template-columns:1.2fr 1.4fr 1.6fr auto;gap:8px;align-items:start;margin:0 0 8px}
.pf .row .vals{display:flex;gap:8px}.pf .row .vals>*{flex:1;min-width:0}
.pf .row .vals .unit{flex:none;align-self:center;color:%(muted)s;font-size:14px}
.pf .rm{padding:9px 14px;min-height:42px}.pf .rm:hover{border-color:%(muted)s}
.pf .two{display:grid;grid-template-columns:1fr 1fr 1fr;gap:12px}
.pf .actions{display:flex;gap:8px;flex-wrap:wrap;margin-top:20px}
.pf .actions button,.pf .actions a.btn{padding:10px 18px;font-size:15px}
.starters{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:0 0 14px;font-size:14px}
label.tick{display:flex;gap:8px;align-items:center;margin:12px 0 0;font-weight:400;font-size:14.5px}
ol.songs{margin:6px 0 0;padding-left:22px;line-height:1.6}
.mode{display:flex;gap:20px;flex-wrap:wrap;margin:4px 0 12px}.mode label{display:flex;gap:7px;align-items:center;margin:0;
  font-size:14.5px;font-weight:500}
.rl{font-size:14.5px;margin-top:3px}
@media (max-width:760px){
  .pf .row{grid-template-columns:1fr;border:1px solid %(line)s;border-radius:8px;padding:10px}
  .pf .rm{width:100%%}
}
@media (max-width:640px){
  .pf{border-left:0;border-right:0;border-radius:0;margin-left:-16px;margin-right:-16px;padding:6px 16px 18px}
  .pf .two{grid-template-columns:1fr}
  .pf .actions,.pf .actions button,.pf .actions a.btn{width:100%%;text-align:center}
  .cact a.btn{width:100%%;text-align:center;padding:12px 16px}
}
""" % {"line": pk.LINE, "muted": pk.MUTED}

JS = """
var FIELDS=%FIELDS%, OPS=%OPS%, INIT=%INIT%, DIRS=%DIRS%;
var rows=document.getElementById('rows');
function opt(v,t,sel){return '<option value="'+v+'"'+(sel?' selected':'')+'>'+t+'</option>';}
function valBox(kind,op,a,b,f){
  if(kind==='bool')return '<select name="rv" aria-label="Value">'+opt('true','Loved',a!=='false')+opt('false','Not loved',a==='false')+'</select><input type="hidden" name="rv2">';
  var days=kind==='date'&&(op==='inTheLast'||op==='notInTheLast');
  var t=kind==='number'||days?'number':kind==='date'?'date':'text';
  var ph=kind==='text'&&(f==='genre'||f==='album')?' placeholder="e.g. jazz"':'';
  var h='<input type="'+t+'" name="rv" aria-label="Value" value="'+esc(a)+'"'+ph+' '+(days?'min="0" step="1"':t==='number'?'min="0" step="any"':'')+'>';
  if(days)h+='<span class="unit">days</span>';
  if(op==='inTheRange')h+='<span class="unit">and</span><input type="number" name="rv2" aria-label="Upper value" value="'+esc(b)+'" step="any">';else h+='<input type="hidden" name="rv2">';
  return h;
}
function esc(s){return String(s==null?'':s).replace(/&/g,'&amp;').replace(/"/g,'&quot;').replace(/</g,'&lt;');}
function addRow(f,op,a,b,at){
  f=f||'genre'; var kind=FIELDS[f][1]; op=op||OPS[kind][0][0];
  var d=document.createElement('div'); d.className='row';
  var fs='<select name="rf" aria-label="Field">'+Object.keys(FIELDS).map(function(k){return opt(k,FIELDS[k][0],k===f);}).join('')+'</select>';
  var os='<select name="ro" aria-label="Condition">'+OPS[kind].map(function(o){return opt(o[0],o[1],o[0]===op);}).join('')+'</select>';
  d.innerHTML=fs+os+'<div class="vals">'+valBox(kind,op,a,b,f)+'</div><button type="button" class="rm">Remove</button>';
  if(at)rows.replaceChild(d,at);else rows.appendChild(d);
  d.querySelector('[name=rf]').onchange=function(){var nf=this.value;addRow(nf,OPS[FIELDS[nf][1]][0][0],'','',d);};
  d.querySelector('[name=ro]').onchange=function(){var a=d.querySelector('[name=rv]'),b=d.querySelector('[name=rv2]');
    addRow(d.querySelector('[name=rf]').value,this.value,a&&a.tagName==='INPUT'?a.value:'',b?b.value:'',d);};
  d.querySelector('.rm').onclick=function(){d.remove();};
}
document.getElementById('add').onclick=function(){addRow();};
INIT.forEach(function(r){addRow(r[0],r[1],r[2],r[3]);}); if(!INIT.length)addRow('genre','contains','');
document.getElementById('sortsel').onchange=function(){
  var o=document.getElementById('dirsel'),cur=o.value||o.getAttribute('data-order'),d=DIRS[this.value]||DIRS[''];
  o.innerHTML=opt('asc',d[0],cur!=='desc')+opt('desc',d[1],cur==='desc');
  document.getElementById('orderbox').style.display=(this.value==='random'||this.value==='')?'none':'block';};
document.getElementById('sortsel').onchange();
"""

LIST_JS = """
var NDAUTO=%NDAUTO%;
Array.prototype.forEach.call(document.querySelectorAll('form.del'),function(f){f.onsubmit=function(){
  return confirm('Delete "'+f.getAttribute('data-name')+'"? This cannot be undone.'+(NDAUTO?'':' Navidrome keeps its copy until you delete the playlist there too.'));};});
"""


def init_rows(nsp):
    """The rows for the editor, as [field, op, a, b], from an existing .nsp (empty if it can't be shown)."""
    rows = []
    try:        # a file made by hand can hold anything; one odd file must not break the whole page
        for rule in nsp.get("all", nsp.get("any", [])):
            (op, body), = rule.items()
            (field, val), = body.items()
            if field not in FIELDS or op not in dict(OPS[op_kind(field)]):
                return []
            if isinstance(val, list):
                rows.append([field, op, str(val[0]), str(val[1])])
            elif isinstance(val, bool):
                rows.append([field, op, "true" if val else "false", ""])
            else:
                rows.append([field, op, str(val), ""])
    except (ValueError, AttributeError, TypeError, IndexError):
        return []
    return rows


FORM_KEYS = {"name", "comment", "all", "any", "sort", "order", "limit", "public"}


def form_can_show(nsp):
    """True when the form shows every part of this playlist, so saving it from the form loses nothing."""
    if not isinstance(nsp, dict) or not set(nsp) <= FORM_KEYS or ("all" in nsp) == ("any" in nsp):
        return False
    if str(nsp.get("sort") or "").lstrip("-+") not in dict(SORTS) or str(nsp.get("order") or "asc").lower() not in ("asc", "desc"):
        return False        # e.g. several sort fields ("-year,title"), which the form can't show
    return bool(init_rows(nsp))


def form_html(editing, nsp):
    nsp = nsp or {}
    name = nsp.get("name", "")
    mode = "any" if "any" in nsp else "all"
    sort = str(nsp.get("sort", "" if nsp else "random") or "")     # a file with no sort key keeps Navidrome's default
    order = "desc" if descending(nsp) else "asc"
    sort = sort.lstrip("-+")
    rows = init_rows(nsp)
    dirs = {k: list(v) for k, v in SORT_DIRS.items()}
    dirs[""] = list(_NUM)
    js = (JS.replace("%FIELDS%", json.dumps({k: list(v) for k, v in FIELDS.items()}))
          .replace("%OPS%", json.dumps({k: [list(o) for o in v] for k, v in OPS.items()}))
          .replace("%DIRS%", json.dumps(dirs))
          .replace("%INIT%", json.dumps(rows).replace("</", "<\\/")))
    sort_opts = "".join(f'<option value="{k}"{" selected" if k == sort else ""}>{pk.esc(t)}</option>' for k, t in SORTS)
    public = nsp.get("public") is True
    if editing:     # Navidrome reads "public" only when it first imports a playlist, so an edit keeps what the file says
        public_box = '<input type="hidden" name="public" value="yes">' if public else ""
    else:
        public_box = (f'<label class="tick"><input type="checkbox" name="public" value="yes"{" checked" if public else ""}>'
                      ' Visible to every Navidrome user</label>')
    starters = "" if editing else '<div class="starters">Start from an example: ' + " ".join(
        f'<a class="btn" href="/new?starter={k}">{pk.esc(v["name"])}</a>' for k, v in STARTERS.items()) + "</div>"
    preview_btn = '<button type="submit" formaction="/preview#preview">Preview songs</button>' if CAN_PREVIEW else ""
    body = f"""{starters}
<form method="post" action="/save" class="pf">
<input type="hidden" name="orig" value="{pk.esc(editing)}">
<label for="f-name">Playlist name</label>
<input type="text" id="f-name" name="name" value="{pk.esc(name)}" maxlength="80" required placeholder="e.g. Road trip">
<label for="f-comment">Description (optional)</label>
<input type="text" id="f-comment" name="comment" value="{pk.esc(nsp.get('comment', ''))}" maxlength="300">
<fieldset><legend>Include songs that match</legend>
<div class="mode"><label><input type="radio" name="mode" value="all"{" checked" if mode == "all" else ""}> All of the rules</label>
<label><input type="radio" name="mode" value="any"{" checked" if mode == "any" else ""}> Any of the rules</label></div></fieldset>
<div id="rows"></div>
<button type="button" id="add">Add a rule</button>
<div class="two">
<div><label for="sortsel">Sort by</label><select name="sort" id="sortsel">{sort_opts}</select></div>
<div id="orderbox"><label for="dirsel">Direction</label><select name="order" id="dirsel" data-order="{order}"></select></div>
<div><label for="f-limit">Maximum songs (optional)</label><input type="number" id="f-limit" name="limit" min="1" max="{LIMIT_MAX}" value="{pk.esc(nsp.get('limit', ''))}" placeholder="No maximum"></div>
</div>
{public_box}
<div class="actions"><button class="primary" type="submit">{"Save changes" if editing else "Create playlist"}</button>
{preview_btn}<a class="btn" href="/">Cancel</a></div>
</form>"""
    return body, js


def preview_html(nsp, total, songs):
    """The songs a preview found, under the form. Titles and artists come from Navidrome, so they are escaped."""
    head = "1 song matches" if total == 1 else f"{total} songs match"
    sub = (f"The first {len(songs)}, in the playlist's order" if total > len(songs) else "") if songs else ""
    lines = "".join(f"<li>{pk.esc(t)}{' &middot; ' + pk.esc(a) if a else ''}</li>" for t, a in songs)
    text = f'<ol class="songs">{lines}</ol>' if songs else pk.esc("No songs match these rules yet.")
    used = {f for r in nsp.get("all", nsp.get("any", [])) if isinstance(r, dict) for b in r.values() if isinstance(b, dict) for f in b}
    if used & PER_USER:
        text += pk.note("Loved, ratings and plays are those of the Navidrome account PlaylistMaker signs in with; "
                        "the real playlist uses its owner's.")
    return pk.section("Preview", anchor="preview") + pk.cards([pk.card(pk.esc(head), pk.esc(sub), [], text)])


HELP = "https://github.com/plainthreatlabs/playlistmaker/blob/main/docs/troubleshooting.md"


def folder_problem():
    """What to fix when the playlists folder can't be written, else "": for the log. The folder's owner on the
    host decides this, so a new install on a NAS meets it first; the page says so too (folder_banner)."""
    if pk.can_write(DIR):
        return ""
    return (f"PlaylistMaker can't write to its playlists folder ({DIR}), so saving and deleting won't work. "
            f"It runs as user {os.getuid()}: let that user write to the folder you mounted there, or set user: "
            f"in the Compose file to the folder's owner. See Troubleshooting: {HELP}")


def folder_banner():
    """The page's short form of folder_problem(), with a link to the fix; its words match the heading in
    docs/troubleshooting.md."""
    if pk.can_write(DIR):
        return ""
    return pk.banner(f"PlaylistMaker can't write to its playlists folder (it runs as user {os.getuid()}), so saving "
                     "and deleting won't work. "
                     f'<a href="{HELP}#playlistmaker-cant-write-to-its-playlists-folder">How to fix it</a>', "error")


def banners(error="", msg=""):
    body = pk.banner(pk.esc(msg), "ok") if msg else ""
    if error:
        body += pk.banner(pk.esc(error), "error")
    return body + folder_banner()


def open_navidrome():
    return f'<a class="btn" href="{pk.esc(NAVIDROME_URL)}" target="_blank" rel="noopener">Open Navidrome</a>'


def render(error="", msg=""):
    """The playlists page: one card per playlist, with Edit, Duplicate and Delete."""
    plist = list_playlists()
    cards = []
    for name, data in plist:
        q = urllib.parse.quote(name)
        editable = form_can_show(data)          # a file made by hand may hold more than the form shows
        act = (f'<a class="btn" href="/edit?name={q}">Edit</a><a class="btn" href="/new?copy={q}">Duplicate</a>' if editable else "") + (
               f'<form class="del" method="post" action="/delete" data-name="{pk.esc(name)}">'
               f'<input type="hidden" name="name" value="{pk.esc(name)}"><button class="danger" type="submit">Delete</button></form>') if data else ""
        facts = [("Sorted by", pk.esc(sort_text(data)), "")] if data else []
        if data and data.get("limit"):
            facts.append(("Maximum songs", pk.esc(data["limit"]), ""))
        if data and data.get("public") is True:
            facts.append(("Visible to", "Everyone", ""))
        text = pk.esc("This file can't be read. Fix or remove it in the playlists folder.") if not data else summary(data) + (
            "" if editable else pk.note("This playlist has settings the form can't show. Change it in its file in "
                                        "the playlists folder."))
        cards.append(pk.card(pk.esc(name), pk.esc(data.get("comment", "")) if data else "", facts, text, act))
    body = banners(error, msg) + pk.section("Your playlists", n=len(plist))
    body += pk.cards(cards) if cards else pk.empty("No smart playlists yet. Press New playlist to make the first one.")
    head = '<div class="cact"><a class="btn" href="/new">New playlist</a>' + open_navidrome() + "</div>"
    js = LIST_JS.replace("%NDAUTO%", "true" if ND_USER and ND_PASS else "false")
    return pk.page("Smart playlists", menu("/") + body, sub="Playlists that fill themselves from rules",
                   action=head, css=CSS, js=js)


def render_form(editing="", nsp=None, error="", preview=""):
    """The page for a new playlist, or for changing one (`editing` is its name), with the preview under it."""
    form_body, js = form_html(editing, nsp)
    body = banners(error) + form_body + preview
    return pk.page("Edit playlist" if editing else "New playlist", menu("/new") + body,
                   sub="Pick the rules; Navidrome fills the playlist and keeps it up to date",
                   action='<div class="cact">' + open_navidrome() + "</div>", css=CSS, js=js)


def menu(current):
    """The row of links under the title (Settings only where they can be saved), and under it the banner when a
    newer version is out. Not on the form pages (a playlist's, Settings), where Dismiss would lose what was typed."""
    nav = pk.nav([("/", "Playlists")] + ([("/settings", "Settings")] if pk.can_write(DATA_DIR) else [])
                 + [("/updates", "Updates")], current)
    return nav + ("" if current in ("/new", "/settings", "/updates") else UPDATES.banner(current))


def render_updates():
    return pk.page("Updates", menu("/updates") + UPDATES.page(), sub=f"PlaylistMaker {pk.esc(UPDATES.version)}",
                   css=CSS + updates.PAGE_CSS)


def settings_html(setup, values=None, error=""):
    """The setup page (first start, opened with the code from the log) or the settings page (behind the login).
    Saved passwords are never put on a page: an empty password box keeps the saved one."""
    v = values if values is not None else {"PAGE_USER": PAGE_USER, "NAVIDROME_URL": NAVIDROME_URL, "NAVIDROME_USER": ND_USER}

    def field(key, label, kind="text", hint="", required=False):
        if key in FROM_ENV:
            return f'<div class="flabel">{label}</div>' + pk.hint("Set in .env, so it can only be changed there.")
        value = "" if kind == "password" else pk.esc(v.get(key, ""))
        return (f'<label for="s-{key}">{label}</label><input type="{kind}" id="s-{key}" name="{key}" value="{value}"'
                f'{" required" if required else ""} autocomplete="{"new-password" if kind == "password" else "off"}">'
                + hint)

    keep = "" if setup else ' <span class="n">(leave empty to keep the saved one)</span>'
    title = "Set up PlaylistMaker" if setup else "Settings"
    top = "" if setup else menu("/settings")
    body = pk.banner(pk.esc(error), "error") if error else ""
    body += folder_banner()     # not a reason to stop setup, but the first thing a new install should fix
    if not pk.can_write(DATA_DIR):
        body += pk.banner("PlaylistMaker can't save settings, because its data folder is missing or read-only. "
                          f'<a href="{HELP}#playlistmaker-cant-save-settings-or-couldnt-save-the-settings-in-data">'
                          "How to fix it</a>", "error")
        return pk.page(title, top + body, css=CSS)
    code = field("code", "Setup code", required=True, hint=pk.setup_code_hint("PlaylistMaker", "playlistmaker")) if setup else ""
    pw_hint = pk.hint("At least 10 characters. Your browser asks for this login when you open the page.") if setup else ""
    body += f"""
<form method="post" action="{"/setup" if setup else "/settings"}" class="pf">
{code}
{pk.section("Login for this page")}
{field("PAGE_USER", "User name", required=True)}
{field("PAGE_PASSWORD", "Password" + keep, "password", pw_hint, required=setup)}
{"" if "PAGE_PASSWORD" in FROM_ENV else field("PAGE_PASSWORD2", "The password again", "password", required=setup)}
{pk.section("Navidrome")}
{field("NAVIDROME_URL", "Navidrome's address", required=True, hint=pk.hint(
        "The address you open Navidrome at, like <code>http://navidrome.example.com:4533</code>. "
        "PlaylistMaker must be able to reach it too."))}
{pk.section("A Navidrome account (optional)")}
{pk.hint("With a Navidrome admin account made for PlaylistMaker, you can preview a playlist's songs, and "
         "deleting or renaming here also does it in Navidrome. Leave empty to skip.")}
{field("NAVIDROME_USER", "User name")}
{field("NAVIDROME_PASSWORD", "Password" + keep, "password")}
<div class="actions"><button class="primary" type="submit">{"Save and start" if setup else "Save settings"}</button>
{"" if setup else '<a class="btn" href="/">Cancel</a>'}</div>
</form>"""
    sub = "First start: choose the page login and tell PlaylistMaker where Navidrome is" if setup else ""
    return pk.page(title, top + body, sub=sub, css=CSS)


def save_from_form(form, setup):
    """Check the setup or settings form, test Navidrome, then save and use it. Returns "" when saved, else what to
    fix. Settings that .env holds are left alone. One save at a time, so two never merge into the same old file."""
    with _settings_lock:
        if setup and not setup_needed():
            return "PlaylistMaker is already set up. Open the page and log in."
        return _save_from_form(form, setup)


def _save_from_form(form, setup):
    def get(k, strip=True):
        x = form.get(k, [""])[0]
        return x.strip() if strip else x
    saved = {} if setup else pk.load_settings(SETTINGS_FILE)
    new = dict(saved)
    if "PAGE_USER" not in FROM_ENV:
        user = get("PAGE_USER")
        if not user or ":" in user or len(user) > 64:
            return "Choose a user name for the page login, without a colon."
        new["PAGE_USER"] = user
    if "PAGE_PASSWORD" not in FROM_ENV:
        pw = get("PAGE_PASSWORD", strip=False)
        if pw or setup:
            if len(pw) < 10:
                return "Choose a page password of at least 10 characters."
            if pw != get("PAGE_PASSWORD2", strip=False):
                return "The two page passwords are different."
            new["PAGE_PASSWORD_HASH"] = pk.hash_password(pw)
    url = NAVIDROME_URL
    if "NAVIDROME_URL" not in FROM_ENV:
        url = clean_url(get("NAVIDROME_URL"))
        if not url:
            return "Enter Navidrome's address like http://navidrome.example.com:4533."
        new["NAVIDROME_URL"] = url
    same_place = url == NAVIDROME_URL       # a saved password is only ever sent where it was sent before
    if "NAVIDROME_USER" in FROM_ENV:
        if not setup and not same_place:    # else the next Preview would send the .env password to the new one
            return "The Navidrome account is set in .env, so change Navidrome's address there too (NAVIDROME_URL)."
        nd_user, nd_pw = (ND_USER, ND_PASS) if same_place else ("", "")     # at setup: just ask if Navidrome is there
    else:
        nd_user, nd_pw = get("NAVIDROME_USER"), get("NAVIDROME_PASSWORD", strip=False)
        if not nd_user:
            new.pop("NAVIDROME_USER", None)
            new.pop("NAVIDROME_PASSWORD", None)
        else:
            if not nd_pw and nd_user == saved.get("NAVIDROME_USER"):
                if not same_place:
                    return "Navidrome's address changed: enter the Navidrome account's password again."
                nd_pw = saved.get("NAVIDROME_PASSWORD", "")
            if not nd_pw:
                return "Enter the Navidrome account's password too."
            new["NAVIDROME_USER"], new["NAVIDROME_PASSWORD"] = nd_user, nd_pw
    problem = check_navidrome(url, nd_user, nd_pw)
    if problem:
        return problem
    pk.save_settings(SETTINGS_FILE, new)
    apply_settings(new)
    log("setup saved" if setup else "settings saved")
    return ""

class Handler(pk.PageHandler):
    timeout = 30    # a client that stops sending mid-request frees its thread (the setup page needs no login)

    def login_needed(self):
        """Replies and returns True unless this request carries the page login."""
        if SETTINGS_ERROR:
            self.reply(503, SETTINGS_ERROR)
            return True
        if setup_needed():          # no login chosen yet: only the setup page answers
            self.reply(303, "", headers={"Location": "/setup"})
            return True
        auth = self.headers.get("Authorization")
        ok = basic_ok(auth)
        if ok:
            return False
        if ok is None:      # busy, not wrong: a browser that got 401 would ask for the password again
            _log_busy(self.client_address[0])
            self.reply(503, "too many logins at once: try again in a few seconds", headers={"Retry-After": "5"})
            return True
        if auth:      # a browser's first request has none, so only a login that was tried and wrong is logged
            log(f"wrong page login from {self.client_address[0]}")      # never what was typed
        self.reply(401, "login needed", headers={"WWW-Authenticate": 'Basic realm="PlaylistMaker", charset="UTF-8"'})
        return True

    def get(self, path):
        if path == "/favicon.ico":  # the logo shows nothing private, and a browser asks for it before the login
            return self.reply(200, LOGO, "image/svg+xml", ICON_HEADERS)
        if path == "/setup":        # open without a login, but saving needs the setup code from the log
            if setup_needed():
                return self.reply(200, settings_html(True, values={"PAGE_USER": PAGE_USER, "NAVIDROME_URL": NAVIDROME_URL}), pk.HTML)
            return self.reply(303, "", headers={"Location": "/"})
        if self.login_needed():
            return
        if path == "/settings":
            return self.reply(200, settings_html(False), pk.HTML)
        if path == "/updates":
            return self.reply(200, render_updates(), pk.HTML)
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        if path == "/":
            return self.reply(200, render(msg=(q.get("msg") or [""])[0][:200]), pk.HTML)
        if path not in ("/new", "/edit"):
            return False
        edit = safe_name((q.get("name") or [""])[0]) if path == "/edit" else ""
        copy = safe_name((q.get("copy") or [""])[0]) if path == "/new" else ""
        if path == "/edit" and not edit:
            return self.reply(303, "", headers={"Location": "/"})
        nsp = None
        if edit or copy:
            name = edit or copy
            try:
                with open(path_for(name), encoding="utf-8") as fh:
                    nsp = json.load(fh)
            except (OSError, ValueError):
                self.reply(200, render(error=f"Couldn't open the playlist \"{name}\"."), pk.HTML)
                return
            if not form_can_show(nsp):      # saving from the form would drop what it can't show
                self.reply(200, render(error=f"\"{name}\" has settings the form can't show. Edit its file instead."), pk.HTML)
                return
            if copy:                        # a new playlist that starts from this one
                nsp = dict(nsp, name=safe_name(copy[:75] + " copy"))
        elif (q.get("starter") or [""])[0] in STARTERS:
            nsp = json.loads(json.dumps(STARTERS[q["starter"][0]]))     # a copy, so the examples never change
        self.reply(200, render_form(editing=edit, nsp=nsp), pk.HTML)

    def _redirect(self, msg):
        self.reply(303, "", headers={"Location": "/?msg=" + urllib.parse.quote(msg)})

    def do_POST(self):
        path = self.path.split("?")[0]
        setup = path == "/setup" and setup_needed()
        if not setup and self.login_needed():
            return
        src = self.headers.get("Origin") or self.headers.get("Referer") or ""     # neither: curl, not a browser
        host = (self.headers.get("Host") or "").lower()
        allowed = ALLOWED or ({host} if host else set())    # never {""}: "Origin: null" has an empty netloc
        if src and urllib.parse.urlparse(src).netloc.lower() not in allowed:
            log(f"refused cross-site POST from {src[:100]!r}")
            return self.reply(403, "cross-site request refused")
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return self.reply(400, "bad Content-Length")
        if not 0 <= length <= 65536:     # read(-1) would read until the client stops sending
            return self.reply(413, "too large")
        form = urllib.parse.parse_qs(self.rfile.read(length).decode("utf-8", "replace"), keep_blank_values=True)
        try:
            if setup or path == "/settings":
                return self.settings_post(form, setup)
            if path == "/save":
                return self.save(form)
            if path == "/delete":
                return self.delete(form)
            if path == "/preview" and CAN_PREVIEW:
                return self.show_preview(form)
            if (to := UPDATES.post(path, lambda k: form.get(k, [""])[0])) is not None:
                return self.reply(303, "", headers={"Location": to})
        except OSError as e:
            log(f"{path} failed: {type(e).__name__}: {e}")
            return self.reply(500, render(error=f"Couldn't change the playlist file: {e}"), pk.HTML)
        self.reply(404, "not found")

    def save(self, form):
        nsp, err = parse_rules(form)
        orig = safe_name(form.get("orig", [""])[0])
        if err:
            return self.reply(200, render_form(editing=orig, nsp=self._echo(form), error=err), pk.HTML)
        name = nsp["name"]
        target = path_for(name)
        if os.path.exists(target) and name != orig:
            return self.reply(200, render_form(editing=orig, nsp=nsp, error=f'A playlist called "{name}" already exists. Pick another name, or edit that one.'), pk.HTML)
        if os.path.exists(target):          # name == orig: never overwrite rules the form can't show
            try:
                with open(target, encoding="utf-8") as fh:
                    cur = json.load(fh)
            except ValueError:
                cur = None
            if not form_can_show(cur):
                return self.reply(200, render(error=f"\"{name}\" has settings the form can't show. Edit its file instead."), pk.HTML)
        tmp = target + ".tmp"       # not .nsp, so Navidrome never reads a half-written file
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(nsp, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
        os.chmod(tmp, 0o664)
        os.replace(tmp, target)
        if orig and orig != name and os.path.exists(path_for(orig)):
            os.remove(path_for(orig))      # renamed
        log(f"saved {name}.nsp ({'edit' if orig else 'new'})")
        msg = f'Saved "{name}". It shows up in Navidrome after its next scan.'
        if orig and orig != name:
            msg += " " + self._nd_note(orig, f'The old playlist "{orig}"')
        self._redirect(msg)

    def save_settings(self, form, setup):
        """"" when saved, else what to fix; the demo replaces this, as it saves nothing and contacts nothing."""
        return save_from_form(form, setup)

    def settings_post(self, form, setup):
        if setup and not pk.code_ok(form.get("code", [""])[0], SETUP_CODE):
            log(f"wrong setup code from {self.client_address[0]}")
            err = "That isn't the setup code. It is in PlaylistMaker's log, and is new each time PlaylistMaker starts."
        elif not pk.can_write(DATA_DIR):
            err = "PlaylistMaker can't save settings without a data folder it can write."
        else:
            try:
                err = self.save_settings(form, setup)
            except (OSError, ValueError) as e:
                log(f"saving settings failed: {type(e).__name__}: {e}")
                err = f"Couldn't save the settings in {DATA_DIR} ({type(e).__name__}). The reason is in the log."
        if not err:
            return self._redirect("Saved. Your browser now asks for the login you chose." if setup else "Settings saved.")
        echo = {k: form.get(k, [""])[0] for k in ("PAGE_USER", "NAVIDROME_URL", "NAVIDROME_USER")}   # never the passwords
        self.reply(200, settings_html(setup, echo, err), pk.HTML)

    def preview(self, nsp):
        """(total, songs) for these rules; the demo replaces this with made-up songs."""
        return navidrome_preview(nsp)

    def show_preview(self, form):
        """The form again, as it was filled in, with the songs the rules match under it. Saves nothing."""
        nsp, err = parse_rules(form)
        orig = safe_name(form.get("orig", [""])[0])
        if err:
            return self.reply(200, render_form(editing=orig, nsp=self._echo(form), error=err), pk.HTML)
        try:
            total, songs = self.preview(nsp)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:     # HTTPError is an OSError
            log(f"preview failed: {type(e).__name__}: {e}")
            return self.reply(200, render_form(editing=orig, nsp=nsp, error=f"{_nd_reason(e)}, so there is no preview. "
                                          f"If a playlist called \"{PREVIEW_NAME}\" is left in Navidrome, delete it there."), pk.HTML)
        self.reply(200, render_form(editing=orig, nsp=nsp, preview=preview_html(nsp, total, songs)), pk.HTML)

    @staticmethod
    def _nd_note(name, what):
        """A sentence about removing `what` from Navidrome after its file was deleted."""
        res = navidrome_remove(name)
        if res is None:
            return f"{what} stays in Navidrome until you delete it there."
        if res[0]:
            return f"{what} was removed from Navidrome too." if res[1] else f"{what} wasn't in Navidrome yet."
        return f"{res[1]}, so {what[0].lower() + what[1:]} stays in Navidrome until you delete it there."

    def _echo(self, form):
        """Keep what was typed when validation fails: rebuild an nsp-like dict without validating."""
        nsp = {"name": form.get("name", [""])[0], "comment": form.get("comment", [""])[0]}
        rules = []
        f, o, a, b = form.get("rf", []), form.get("ro", []), form.get("rv", []), form.get("rv2", [])
        for i, field in enumerate(f):
            if field in FIELDS and i < len(o) and o[i] in dict(OPS[op_kind(field)]):
                v = a[i] if i < len(a) else ""
                if op_kind(field) == "bool":
                    val = v == "true"
                elif o[i] == "inTheRange":
                    val = [v, b[i] if i < len(b) else ""]
                else:
                    val = v
                rules.append({o[i]: {field: val}})
        nsp["any" if form.get("mode", ["all"])[0] == "any" else "all"] = rules
        sort = form.get("sort", ["random"])[0]
        if sort:
            nsp["sort"] = sort
            if sort != "random" and form.get("order", ["asc"])[0] == "desc":
                nsp["order"] = "desc"
        if form.get("limit", [""])[0]:
            nsp["limit"] = form["limit"][0]
        if form.get("public", [""])[0] == "yes":
            nsp["public"] = True
        return nsp

    def delete(self, form):
        name = safe_name(form.get("name", [""])[0])
        target = path_for(name)
        if not name or not os.path.isfile(target):
            return self.reply(404, render(error="That playlist no longer exists."), pk.HTML)
        os.remove(target)
        log(f"deleted {name}.nsp")
        self._redirect(f'Deleted "{name}". ' + self._nd_note(name, "It"))


def main():
    os.makedirs(DIR, exist_ok=True) if not os.path.isdir(DIR) else None
    pk.start_server(PORT, Handler)
    log(f"PlaylistMaker on :{PORT}, writing to {DIR}")
    if problem := folder_problem():
        log(problem)
    UPDATES.start()
    if FROM_ENV:
        log("settings from .env, which the setup page can't change: " + ", ".join(sorted(FROM_ENV)))
    if setup_needed():
        log(f"setup code: {SETUP_CODE}  (open the page and enter it to set PlaylistMaker up)")
        if not pk.can_write(DATA_DIR):
            log(f"{DATA_DIR} isn't writable, so the setup page can't save: mount a data folder there")
    while True:
        time.sleep(3600)


if __name__ == "__main__":
    main()
