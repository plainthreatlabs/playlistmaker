"""Tests for PlaylistMaker's page login and form posts. Run them in the image, from this folder:

    docker build -t playlistmaker:test .
    docker run --rm -v "$PWD":/src:ro -w /src playlistmaker:test python -B -m unittest -v test_playlist_maker
"""
import base64
import http.client
import http.server
import json
import os
import socketserver
import tempfile
import threading
import time
import unittest
import urllib.parse

os.environ["PLAYLIST_DIR"] = tempfile.mkdtemp()
os.environ["DATA_DIR"] = tempfile.mkdtemp()
ENV_KEYS = ("PAGE_USER", "PAGE_PASSWORD", "NAVIDROME_URL", "NAVIDROME_USER", "NAVIDROME_PASSWORD", "ALLOWED_HOSTS")
for k in ENV_KEYS:          # a known start, whatever the container has
    os.environ.pop(k, None)

import pagekit as pk  # noqa: E402
import playlist_maker as pm  # noqa: E402

pm.LOGIN_WAIT = 0.05     # the wait after a wrong login has its own test; the others needn't take 2 s each

PASSWORD = "made-up-password-for-the-test"


def basic(user, password):
    return "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()


GOOD = basic("playlistmaker", PASSWORD)
SAVE = {"name": "Test", "rf": "genre", "ro": "contains", "rv": "rock", "rv2": ""}


class FakeNavidrome(http.server.BaseHTTPRequestHandler):
    """Just enough of Navidrome's API for the preview: login, list, create, tracks, delete. Records each call."""
    def log_message(self, *a):
        pass

    def answer(self, code, data=None, headers=()):
        raw = json.dumps(data).encode() if data is not None else b""
        self.send_response(code)
        for k, v in headers:
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def refused(self):
        """True after answering 401 to a token the test marked expired, as Navidrome does."""
        if self.headers.get("x-nd-authorization", "").removeprefix("Bearer ") in self.server.state.get("expired", ()):
            self.answer(401, {"error": "token expired"})
            return True
        return False

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"null")
        st = self.server.state
        st["calls"].append(("POST", self.path, body))
        if self.path == "/auth/login":
            if st.get("fail_login"):
                return self.answer(401, {"error": "no"})
            if st.get("busy"):                              # Navidrome's limit on logins in a row
                return self.answer(429, {"error": "too many"})
            st["logins"] = st.get("logins", 0) + 1
            return self.answer(200, {"token": f"t{st['logins']}", "isAdmin": not st.get("not_admin")})
        if self.refused():
            return None
        if st.get("fail_create"):
            return self.answer(500, {"error": "boom"})
        st["playlists"].append({"id": "new1", "name": body["name"], "ownerName": "u", "rules": body["rules"]})
        return self.answer(200, {"id": "new1"})

    def do_GET(self):
        st = self.server.state
        st["calls"].append(("GET", self.path, None))
        if self.path.startswith("/rest/ping"):             # Navidrome's answer without a login
            return self.answer(200, {"subsonic-response": {"status": "failed", "type": "navidrome"}})
        if self.refused():
            return None
        if self.path.startswith("/api/playlist/new1/tracks"):
            if st.get("fail_tracks"):
                return self.answer(500, {"error": "boom"})
            return self.answer(200, st["tracks"], [("x-total-count", "42")])     # written as a proxy might
        return self.answer(200, st["playlists"])

    def do_DELETE(self):
        st = self.server.state
        st["calls"].append(("DELETE", self.path, None))
        if self.refused():
            return
        st["playlists"] =[p for p in st["playlists"] if "/api/playlist/" + p["id"] != self.path]
        self.answer(200, {})


class NotHttp(socketserver.BaseRequestHandler):
    """Another service's port: answers, but not with HTTP."""
    def handle(self):
        self.request.recv(65536)        # read the request first: closing with it unread resets the connection
        self.request.sendall(b"SSH-2.0-made-up\r\n")


def start_fake(test, **state):
    """A FakeNavidrome for one test: (its address, its recorded state)."""
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FakeNavidrome)
    srv.state = dict({"calls": [], "playlists": [], "tracks": []}, **state)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def undo():
        srv.shutdown()
        srv.server_close()
    test.addCleanup(undo)
    return f"http://127.0.0.1:{srv.server_address[1]}", srv.state


class PageLogin(unittest.TestCase):
    def setUp(self):
        self._old = pm.PAGE_PASSWORD
        pm.PAGE_PASSWORD = PASSWORD
        pm._good_logins.clear()
        self.file = pm.path_for("Keep")
        with open(self.file, "w", encoding="utf-8") as f:
            f.write('{"name": "Keep", "all": [{"contains": {"genre": "jazz"}}]}\n')
        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), pm.Handler)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        pm.PAGE_PASSWORD = self._old
        for f in os.listdir(pm.DIR):
            os.remove(os.path.join(pm.DIR, f))

    def call(self, method, path, auth=None, form=None, origin=None):
        headers = {"Content-Type": "application/x-www-form-urlencoded"} if form is not None else {}
        if auth:
            headers["Authorization"] = auth
        if origin:
            headers["Origin"] = origin
        c = http.client.HTTPConnection("127.0.0.1", self.srv.server_address[1], timeout=5)
        c.request(method, path, body=urllib.parse.urlencode(form) if form is not None else None, headers=headers)
        r = c.getresponse()
        r.text = r.read().decode("utf-8", "replace")
        c.close()
        return r

    def test_health_is_open(self):
        self.assertEqual(self.call("GET", "/health").status, 200)

    def test_the_logo_is_the_favicon_and_on_every_page(self):
        icon = self.call("GET", "/favicon.ico")          # no login: a browser asks for it before the login
        self.assertEqual((icon.status, icon.getheader("Content-Type")), (200, "image/svg+xml"))
        self.assertTrue(icon.text.startswith("<svg ") and icon.text.endswith("</svg>"))
        for path in ("/", "/new", "/settings"):
            page = self.call("GET", path, GOOD).text
            self.assertIn("h1::before", page)
            self.assertIn("data:image/svg+xml,%3Csvg", page)

    def test_every_page_has_the_menu_row_with_its_own_page_marked(self):
        for path, current in (("/", "Playlists"), ("/settings", "Settings")):
            page = self.call("GET", path, GOOD).text
            self.assertIn('<nav class="nav" aria-label="Pages">', page)
            self.assertIn(f'aria-current="page">{current}</a>', page)
            self.assertIn('<a href="/settings"', page)
        self.assertIn('href="/new">New playlist</a>', self.call("GET", "/", GOOD).text)
        self.assertIn('<nav class="nav" aria-label="Pages">', self.call("GET", "/new", GOOD).text)

    def test_the_list_and_the_form_are_separate_pages(self):
        page = self.call("GET", "/", GOOD).text
        self.assertIn("Your playlists", page)
        self.assertIn('href="/edit?name=Keep">Edit</a>', page)
        self.assertIn('href="/new?copy=Keep">Duplicate</a>', page)
        self.assertIn("form.del", page)                    # the confirm before a delete
        self.assertNotIn('action="/save"', page)
        self.assertNotIn("getElementById('add')", page)    # the form's script would fail without the form
        for path in ("/new", "/edit?name=Keep"):
            page = self.call("GET", path, GOOD).text
            self.assertIn('action="/save"', page)
            self.assertNotIn("Your playlists", page)
            self.assertNotIn('class="del"', page)
            self.assertIn('<a class="btn" href="/">Cancel</a>', page)
        self.assertIn("<h1>New playlist</h1>", self.call("GET", "/new", GOOD).text)
        self.assertIn("<h1>Edit playlist</h1>", self.call("GET", "/edit?name=Keep", GOOD).text)
        self.assertEqual(self.call("GET", "/edit", GOOD).getheader("Location"), "/")
        self.assertIn("Couldn", self.call("GET", "/edit?name=Missing", GOOD).text)
        self.assertEqual(self.call("GET", "/new").status, 401)
        self.assertEqual(self.call("GET", "/edit?name=Keep").status, 401)

    def test_a_save_that_fails_stays_on_the_form(self):
        page = self.call("POST", "/save", GOOD, dict(SAVE, name="Keep")).text
        self.assertIn("already exists", page)
        self.assertIn('action="/save"', page)
        self.assertNotIn("Your playlists", page)

    def test_the_default_login_user_is_playlistmaker(self):
        self.assertEqual(pm.PAGE_USER, "playlistmaker")

    def test_a_playlists_folder_it_cannot_write_is_named(self):
        old = pm.DIR
        pm.DIR = os.path.join(old, "missing")
        try:
            page = self.call("GET", "/", GOOD).text
            self.assertIn("can't write to its playlists folder", page)
            self.assertIn(f"runs as user {os.getuid()}", page)
        finally:
            pm.DIR = old
        self.assertNotIn("can't write to its playlists folder", self.call("GET", "/", GOOD).text)

    def test_page_asks_for_the_login(self):
        r = self.call("GET", "/")
        self.assertEqual(r.status, 401)
        self.assertIn("Basic", r.getheader("WWW-Authenticate") or "")
        self.assertEqual(self.call("GET", "/", GOOD).status, 200)

    def test_wrong_login_is_refused(self):
        for auth in (basic("playlistmaker", "wrong"), basic("someone", PASSWORD), basic("playlistmaker", ""), "Basic !!!", "Bearer " + PASSWORD):
            self.assertEqual(self.call("GET", "/", auth).status, 401, auth)

    def test_wrong_logins_take_turns_and_a_known_login_skips_the_queue(self):
        pm.LOGIN_WAIT = 0.5
        self.addCleanup(setattr, pm, "LOGIN_WAIT", 0.05)
        self.assertEqual(self.call("GET", "/", GOOD).status, 200)
        results = []
        guesses = [threading.Thread(target=lambda: results.append(self.call("GET", "/", basic("playlistmaker", "guess")).status))
                   for _ in range(4)]
        start = time.monotonic()
        for g in guesses:
            g.start()
        time.sleep(0.2)
        t0 = time.monotonic()
        self.assertEqual(self.call("GET", "/", GOOD).status, 200)       # not held up by the guesses
        self.assertLess(time.monotonic() - t0, 0.4)
        for g in guesses:
            g.join()
        self.assertEqual(results, [401] * 4)
        self.assertGreater(time.monotonic() - start, 1.9)               # four wrong ones, 0.5 s each, in turn

    def test_wrong_login_is_logged_without_what_was_typed(self):
        said = []
        real, pm.log = pm.log, said.append
        try:
            self.call("GET", "/")                                   # a browser's first try: no login yet
            self.assertEqual(said, [])
            self.call("GET", "/", basic("playlistmaker", "guess-one"))
            self.call("GET", "/", GOOD)
        finally:
            pm.log = real
        self.assertEqual(said, ["wrong page login from 127.0.0.1"])

    def test_names_that_point_outside_the_folder_go_nowhere(self):
        outside = os.path.join(os.path.dirname(pm.DIR), "outside.nsp")
        with open(outside, "w", encoding="utf-8") as f:
            f.write("{}\n")
        self.addCleanup(os.remove, outside)
        for name in ("../outside", "..", ".", "..\\outside", "/etc/passwd"):
            self.assertEqual(self.call("POST", "/delete", GOOD, {"name": name}).status, 404, name)
        self.assertTrue(os.path.isfile(outside) and os.path.isfile(self.file))
        self.assertEqual(self.call("POST", "/save", GOOD, {**SAVE, "name": "../outside"}).status, 303)
        self.assertEqual(sorted(os.listdir(pm.DIR)), ["Keep.nsp", "outside.nsp"])      # saved inside, as "outside"
        with open(outside, encoding="utf-8") as f:
            self.assertEqual(f.read(), "{}\n")                                  # untouched

    def test_a_rename_onto_another_playlist_is_refused(self):
        self.assertEqual(self.call("POST", "/save", GOOD, SAVE).status, 303)     # "Test"
        with open(pm.path_for("Test"), encoding="utf-8") as f:
            before = f.read()
        r = self.call("POST", "/save", GOOD, {**SAVE, "orig": "Keep"})          # Keep renamed to Test
        self.assertEqual(r.status, 200)
        self.assertIn("already exists", r.text)
        with open(pm.path_for("Test"), encoding="utf-8") as f:
            self.assertEqual(f.read(), before)
        self.assertTrue(os.path.isfile(self.file))                              # Keep is still there

    def test_only_files_the_page_can_open_are_listed(self):          # on Linux, X.NSP is not X.nsp
        with open(os.path.join(pm.DIR, "Shouting.NSP"), "w", encoding="utf-8") as f:
            f.write('{"name": "Shouting", "all": [{"contains": {"genre": "rock"}}]}\n')
        self.assertEqual([name for name, _ in pm.list_playlists()], ["Keep"])

    def test_a_flood_of_logins_is_logged_once_a_minute(self):
        said = []
        real, pm.log = pm.log, said.append
        pm._busy.update(n=0, logged=0.0)
        for _ in range(8):                                                       # every place in the queue taken
            pm._login_queue.acquire()
        try:
            for _ in range(5):
                self.assertEqual(self.call("GET", "/", GOOD).status, 503)
        finally:
            for _ in range(8):
                pm._login_queue.release()
            pm.log = real
            pm._busy.update(n=0, logged=0.0)
        self.assertEqual(said, ["1 page login(s) refused unchecked, too many at once; the last from 127.0.0.1"])
        self.assertEqual(self.call("GET", "/", GOOD).status, 200)

    def test_delete_needs_the_login(self):
        self.assertEqual(self.call("POST", "/delete", form={"name": "Keep"}).status, 401)
        self.assertEqual(self.call("POST", "/delete", basic("playlistmaker", "wrong"), {"name": "Keep"}).status, 401)
        self.assertTrue(os.path.isfile(self.file))
        self.assertEqual(self.call("POST", "/delete", GOOD, {"name": "Keep"}).status, 303)
        self.assertFalse(os.path.exists(self.file))

    def test_save_needs_the_login(self):
        self.assertEqual(self.call("POST", "/save", form=SAVE).status, 401)
        self.assertFalse(os.path.exists(pm.path_for("Test")))
        self.assertEqual(self.call("POST", "/save", GOOD, SAVE).status, 303)
        self.assertTrue(os.path.isfile(pm.path_for("Test")))

    def test_other_sites_are_still_refused_with_the_login(self):
        self.assertEqual(self.call("POST", "/delete", GOOD, {"name": "Keep"}, origin="http://evil.example").status, 403)
        self.assertTrue(os.path.isfile(self.file))

    def test_own_address_is_allowed_without_allowed_hosts(self):
        own = f"http://127.0.0.1:{self.srv.server_address[1]}"     # what http.client sends as Host
        self.assertEqual(self.call("POST", "/save", GOOD, SAVE, origin=own).status, 303)
        for bad in ("null", "http://127.0.0.1", "http://127.0.0.1:1"):
            self.assertEqual(self.call("POST", "/delete", GOOD, {"name": "Keep"}, origin=bad).status, 403, bad)
        self.assertTrue(os.path.isfile(self.file))

    def test_allowed_hosts_replaces_the_own_address(self):
        old, pm.ALLOWED = pm.ALLOWED, {"music.example:8080"}
        try:
            own = f"http://127.0.0.1:{self.srv.server_address[1]}"
            self.assertEqual(self.call("POST", "/delete", GOOD, {"name": "Keep"}, origin=own).status, 403)
            self.assertEqual(self.call("POST", "/delete", GOOD, {"name": "Keep"}, origin="http://music.example:8080").status, 303)
        finally:
            pm.ALLOWED = old

    def write(self, name, text):
        with open(pm.path_for(name), "w", encoding="utf-8") as f:
            f.write(text)

    def test_odd_hand_made_files_do_not_break_the_page(self):
        self.write("Short range", '{"name": "Short range", "all": [{"inTheRange": {"year": [1990]}}]}')
        self.write("Number", '{"name": "Number", "all": 5}')
        self.write("Not json", "{")
        self.assertEqual(self.call("GET", "/", GOOD).status, 200)

    def test_settings_the_form_cannot_show_are_never_overwritten(self):
        text = '{"name": "Offset", "all": [{"contains": {"genre": "jazz"}}], "sort": "-year,title", "offset": 10}\n'
        self.write("Offset", text)
        self.assertFalse(pm.form_can_show(pm.json.loads(text)))
        self.assertEqual(self.call("POST", "/save", GOOD, dict(SAVE, name="Offset", orig="Offset")).status, 200)
        with open(pm.path_for("Offset"), encoding="utf-8") as f:
            self.assertEqual(f.read(), text)

    def test_bad_numbers_are_refused_not_crashed_on(self):
        for field in ({"limit": "²"}, {"rf": "dateadded", "ro": "inTheLast", "rv": "²"}):
            self.assertEqual(self.call("POST", "/save", GOOD, dict(SAVE, **field)).status, 200, field)
        self.assertFalse(os.path.exists(pm.path_for("Test")))

    def test_descending_sort_is_written_the_way_every_navidrome_reads(self):
        form = dict(SAVE, sort="year", order="desc")
        self.assertEqual(self.call("POST", "/save", GOOD, form).status, 303)
        with open(pm.path_for("Test"), encoding="utf-8") as f:
            nsp = pm.json.load(f)
        self.assertEqual((nsp["sort"], nsp["order"]), ("year", "desc"))
        self.assertTrue(pm.descending(nsp))
        self.assertTrue(pm.descending({"sort": "-year"}))
        self.assertFalse(pm.descending({"sort": "-year", "order": "desc"}))     # the global order reverses it again

    def test_visible_to_everyone_is_saved_and_kept_on_edit(self):
        self.assertEqual(self.call("POST", "/save", GOOD, dict(SAVE, public="yes")).status, 303)
        with open(pm.path_for("Test"), encoding="utf-8") as f:
            self.assertIs(pm.json.load(f)["public"], True)
        page = self.call("GET", "/edit?name=Test", GOOD).text
        self.assertIn('type="hidden" name="public" value="yes"', page)    # Navidrome ignores a later change
        self.assertNotIn('type="checkbox" name="public"', page)
        self.assertIn('type="checkbox" name="public"', self.call("GET", "/new", GOOD).text)
        self.assertEqual(self.call("POST", "/save", GOOD, dict(SAVE, orig="Test")).status, 303)
        with open(pm.path_for("Test"), encoding="utf-8") as f:
            self.assertNotIn("public", pm.json.load(f))

    def test_examples_fill_the_form_and_unknown_ones_are_ignored(self):
        for key, nsp in pm.STARTERS.items():
            self.assertTrue(pm.form_can_show(nsp), key)
        page = self.call("GET", "/new?starter=nineties", GOOD).text
        self.assertIn('value="The 90s"', page)
        self.assertIn("1990", page)
        page = self.call("GET", "/new?starter=%3Cscript%3Ealert(1)%3C/script%3E", GOOD)
        self.assertEqual(page.status, 200)
        self.assertNotIn("<script>alert", page.text)
        self.assertEqual(sorted(os.listdir(pm.DIR)), ["Keep.nsp"])        # an example saves nothing

    def test_duplicate_starts_a_new_playlist(self):
        page = self.call("GET", "/new?copy=Keep", GOOD).text
        self.assertIn('value="Keep copy"', page)
        self.assertIn('name="orig" value=""', page)
        self.write("Grouped", '{"name": "Grouped", "all": [{"any": [{"is": {"genre": "a"}}]}]}')
        self.assertIn("settings the form", self.call("GET", "/new?copy=Grouped", GOOD).text)
        self.assertIn("Couldn", self.call("GET", "/new?copy=..%2F..%2Fetc%2Fpasswd", GOOD).text)
        page = self.call("GET", "/edit?name=Keep&copy=Keep", GOOD).text        # edit ignores copy: no rename by accident
        self.assertIn('name="orig" value="Keep"', page)
        self.assertIn('value="Keep"', page)
        self.assertNotIn("Keep copy", page)

    def fake_navidrome(self, **state):
        url, st = start_fake(self, **state)
        old = pm.NAVIDROME_URL, pm.ND_USER, pm.ND_PASS, pm.CAN_PREVIEW
        pm.NAVIDROME_URL, pm.ND_USER, pm.ND_PASS, pm.CAN_PREVIEW = url, "u", "p", True

        def undo():
            pm.NAVIDROME_URL, pm.ND_USER, pm.ND_PASS, pm.CAN_PREVIEW = old
        self.addCleanup(undo)
        return st

    def test_preview_shows_the_songs_and_leaves_nothing_behind(self):
        leftover = {"id": "old9", "name": pm.PREVIEW_NAME, "ownerName": "u", "rules": {"all": []}}
        someone_elses = {"id": "theirs", "name": pm.PREVIEW_NAME, "ownerName": "someone", "rules": {"all": []}}
        st = self.fake_navidrome(playlists=[leftover, someone_elses, {"id": "mine", "name": "Mine", "ownerName": "u"}],
                                 tracks=[{"title": "<b>Made-up song</b>", "artist": "Nobody"}, {"title": "Another"}])
        r = self.call("POST", "/preview", GOOD, dict(SAVE, rf="loved", ro="is", rv="true"))
        self.assertEqual(r.status, 200)
        self.assertIn("42 songs match", r.text)
        self.assertIn("&lt;b&gt;Made-up song&lt;/b&gt;", r.text)             # titles from Navidrome are escaped
        self.assertIn("account PlaylistMaker signs in with", r.text)        # loved is per account
        self.assertIn('value="Test"', r.text)                               # the form comes back as it was
        create = next(c for c in st["calls"] if c[:2] == ("POST", "/api/playlist"))[2]
        self.assertEqual(create["rules"], {"all": [{"is": {"loved": True}}], "sort": "random"})
        self.assertIs(create["public"], False)
        self.assertEqual([p["id"] for p in st["playlists"]], ["theirs", "mine"])  # only our leftover and the new one go
        self.assertEqual(sorted(os.listdir(pm.DIR)), ["Keep.nsp"])          # nothing saved

    def test_preview_failure_says_so_and_saves_nothing(self):
        self.fake_navidrome(fail_create=True)
        r = self.call("POST", "/preview", GOOD, SAVE)
        self.assertIn("Navidrome answered 500", r.text)
        self.assertEqual(sorted(os.listdir(pm.DIR)), ["Keep.nsp"])
        self.assertIn("enter a value", self.call("POST", "/preview", GOOD, dict(SAVE, rv="")).text)   # checked first

    def test_preview_deletes_its_playlist_when_reading_the_songs_fails(self):
        st = self.fake_navidrome(fail_tracks=True)
        self.assertIn("Navidrome answered 500", self.call("POST", "/preview", GOOD, SAVE).text)
        self.assertIn(("DELETE", "/api/playlist/new1", None), st["calls"])
        self.assertEqual(st["playlists"], [])

    def test_preview_says_when_navidrome_refuses_the_login(self):
        st = self.fake_navidrome(fail_login=True)
        self.assertIn("Navidrome refused the login", self.call("POST", "/preview", GOOD, SAVE).text)
        self.assertEqual(len(st["calls"]), 1)

    def test_navidrome_login_is_kept_between_calls(self):
        # Navidrome allows 5 logins in 20 s by default: a login per click ran into it after a few previews
        st = self.fake_navidrome()
        for _ in range(3):
            self.assertIn("42 songs match", self.call("POST", "/preview", GOOD, SAVE).text)
        self.call("POST", "/delete", GOOD, {"name": "Keep"})
        self.assertEqual(st["logins"], 1)

    def test_a_token_navidrome_refuses_is_replaced_once(self):
        st = self.fake_navidrome()
        self.call("POST", "/preview", GOOD, SAVE)
        st["expired"] = {"t1"}                                 # expired, or the password changed in Navidrome
        self.assertIn("42 songs match", self.call("POST", "/preview", GOOD, SAVE).text)
        self.assertEqual(st["logins"], 2)
        st["expired"] = {"t2", "t3"}                           # a new token refused too: said, not looped
        self.assertIn("Navidrome refused the login", self.call("POST", "/preview", GOOD, SAVE).text)
        self.assertEqual(st["logins"], 3)

    def test_preview_needs_the_account_and_the_login(self):
        self.assertNotIn("Preview songs", self.call("GET", "/new", GOOD).text)
        self.assertEqual(self.call("POST", "/preview", GOOD, SAVE).status, 404)
        self.fake_navidrome()
        self.assertIn("Preview songs", self.call("GET", "/new", GOOD).text)
        self.assertEqual(self.call("POST", "/preview", None, SAVE).status, 401)
        self.assertEqual(self.call("POST", "/preview", GOOD, SAVE, origin="http://evil.example").status, 403)

    def test_no_login_chosen_yet_sends_everything_to_setup(self):
        pm.PAGE_PASSWORD = ""
        for r in (self.call("GET", "/"), self.call("GET", "/", basic("playlistmaker", "")), self.call("GET", "/settings"),
                  self.call("POST", "/delete", basic("playlistmaker", ""), {"name": "Keep"})):
            self.assertEqual((r.status, r.getheader("Location")), (303, "/setup"))
        self.assertTrue(os.path.isfile(self.file))
        self.assertEqual(self.call("GET", "/health").status, 200)
        page = self.call("GET", "/setup").text
        self.assertIn("Setup code", page)
        self.assertNotIn(pm.SETUP_CODE, page)                           # only the log has it
        self.assertIn("docker logs playlistmaker", page)                # where the log is, folded under the hint
        self.assertNotIn('class="nav"', page)                           # no menu before setup: nothing else opens


class UpdatesPage(unittest.TestCase):
    """The Updates page and the banner (the check itself is in test_updates)."""
    call = PageLogin.call

    def setUp(self):
        self._old = pm.PAGE_PASSWORD, pm.UPDATES
        pm.PAGE_PASSWORD = PASSWORD
        pm._good_logins.clear()
        pm.UPDATES = pm.updates.Updates("PlaylistMaker", "plainthreatlabs/playlistmaker", "1.2.0", tempfile.mkdtemp(),
                                        lambda m: None, env={})
        pm.UPDATES.fetch = lambda: [{"tag_name": "v9.0.0", "body": "**Changed**\n- Something new."},
                                    {"tag_name": "v1.2.0", "body": "This one."}]
        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), pm.Handler)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.srv.server_address[1]}"

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        pm.PAGE_PASSWORD, pm.UPDATES = self._old

    def test_the_page_needs_the_login(self):
        self.assertEqual(self.call("GET", "/updates").status, 401)
        for path in ("/updates/check", "/updates/dismiss", "/updates/auto"):
            self.assertEqual(self.call("POST", path, form={"auto": "off"}).status, 401)
        self.assertTrue(pm.UPDATES.auto())

    def test_the_page_shows_this_version_and_checks_on_a_post_only(self):
        page = self.call("GET", "/updates", GOOD).text
        self.assertIn("<h1>Updates</h1>", page)
        self.assertIn("1.2.0", page)
        self.assertIn('aria-current="page">Updates</a>', page)
        self.assertEqual(pm.UPDATES.releases(), [])          # a GET asks nothing
        r = self.call("POST", "/updates/check", GOOD, {}, origin=self.base)
        self.assertEqual((r.status, r.getheader("Location")), (303, "/updates"))
        page = self.call("GET", "/updates", GOOD).text
        self.assertIn("Version 9.0.0 is available", page)
        self.assertIn("<li>Something new.</li>", page)

    def test_another_site_cant_post(self):
        r = self.call("POST", "/updates/auto", GOOD, {"auto": "off"}, origin="http://elsewhere.example")
        self.assertEqual(r.status, 403)
        self.assertTrue(pm.UPDATES.auto())

    def test_the_banner_shows_under_the_menu_but_not_on_the_forms(self):
        pm.UPDATES.check()
        page = self.call("GET", "/", GOOD).text
        self.assertIn("PlaylistMaker 9.0.0 is available", page)
        self.assertIn('href="/updates">Updates</a>', page)
        for path in ("/new", "/settings"):                  # Dismiss there would lose what was typed
            page = self.call("GET", path, GOOD).text
            self.assertNotIn("9.0.0 is available", page)
            self.assertIn('href="/updates">Updates</a>', page)
        r = self.call("POST", "/updates/dismiss", GOOD, {"back": "/"}, origin=self.base)
        self.assertEqual((r.status, r.getheader("Location")), (303, "/"))
        self.assertNotIn("9.0.0 is available", self.call("GET", "/", GOOD).text)

    def test_another_updates_path_is_not_found(self):
        r = self.call("POST", "/updates/other", GOOD, {}, origin=self.base)
        self.assertEqual(r.status, 404)

    def test_version_is_the_newest_in_the_changelog(self):
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "CHANGELOG.md"), encoding="utf-8") as f:
            top = next(line[3:].strip() for line in f if line.startswith("## "))
        self.assertEqual(pm.VERSION, top, "VERSION in playlist_maker.py and the top section of CHANGELOG.md differ")


class Setup(unittest.TestCase):
    """The setup page on a first start, and the settings page after it."""
    PW = "a-made-up-page-password"

    def setUp(self):
        self._dir = pm.DATA_DIR, pm.SETTINGS_FILE
        pm.load()
        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), pm.Handler)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.nd_url, self.nd = start_fake(self)

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        for k in ENV_KEYS:
            os.environ.pop(k, None)
        pm.DATA_DIR, pm.SETTINGS_FILE = self._dir
        if os.path.exists(pm.SETTINGS_FILE):
            os.remove(pm.SETTINGS_FILE)
        pm.load()

    call = PageLogin.call

    def form(self, **kw):
        f = {"code": pm.SETUP_CODE, "PAGE_USER": "me", "PAGE_PASSWORD": self.PW, "PAGE_PASSWORD2": self.PW,
             "NAVIDROME_URL": self.nd_url, "NAVIDROME_USER": "u", "NAVIDROME_PASSWORD": "made-up-nd-password"}
        f.update(kw)
        return f

    def saved(self):
        return pm.pk.load_settings(pm.SETTINGS_FILE)

    def test_setup_saves_the_answers_and_the_login_works(self):
        self.assertTrue(pm.setup_needed())
        r = self.call("POST", "/setup", form=self.form())
        self.assertEqual(r.status, 303)
        self.assertEqual(os.stat(pm.SETTINGS_FILE).st_mode & 0o777, 0o600)
        s = self.saved()
        self.assertNotIn(self.PW, json.dumps(s))                        # the page password is kept as a hash only
        self.assertEqual((s["PAGE_USER"], s["NAVIDROME_URL"], s["NAVIDROME_USER"]), ("me", self.nd_url, "u"))
        self.assertTrue(pm.CAN_PREVIEW)
        self.assertEqual(self.call("GET", "/", basic("me", self.PW)).status, 200)
        self.assertEqual(self.call("GET", "/", basic("me", self.PW + "x")).status, 401)
        self.assertEqual(self.call("GET", "/setup").getheader("Location"), "/")
        self.assertEqual(self.call("POST", "/setup", form=self.form(PAGE_PASSWORD="taken-over-123")).status, 401)
        pm.load()                                                       # as after a restart
        self.assertEqual(self.call("GET", "/", basic("me", self.PW)).status, 200)

    def test_wrong_setup_code_saves_nothing(self):
        r = self.call("POST", "/setup", form=self.form(code="0000-0000"))
        self.assertIn("the setup code", r.text)
        self.assertFalse(os.path.exists(pm.SETTINGS_FILE))
        self.assertTrue(pm.setup_needed())

    def test_setup_checks_the_answers_and_never_echoes_passwords(self):
        bad = [({"PAGE_PASSWORD": "short", "PAGE_PASSWORD2": "short"}, "at least 10"),
               ({"PAGE_PASSWORD2": "something-else-1"}, "different"),
               ({"PAGE_USER": "a:b"}, "without a colon"),
               ({"NAVIDROME_URL": "ftp://x.example"}, "Enter Navidrome"),
               ({"NAVIDROME_URL": "http://u:p@x.example"}, "Enter Navidrome"),
               ({"NAVIDROME_URL": "http://127.0.0.1:1"}, "Nothing answered"),
               ({"NAVIDROME_PASSWORD": ""}, "password too")]
        for change, says in bad:
            r = self.call("POST", "/setup", form=self.form(**change))
            self.assertIn(says, r.text, change)
            self.assertNotIn(self.PW, r.text)
            self.assertNotIn("made-up-nd-password", r.text)
            self.assertFalse(os.path.exists(pm.SETTINGS_FILE), change)
        self.nd["not_admin"] = True
        self.assertIn("isn&#x27;t an admin", self.call("POST", "/setup", form=self.form()).text)
        self.nd["busy"] = True                     # not "check the address": the address is right
        self.assertIn("Wait half a minute", self.call("POST", "/setup", form=self.form()).text)
        self.nd["fail_login"] = True
        self.assertIn("refused that user name", self.call("POST", "/setup", form=self.form()).text)
        self.assertFalse(os.path.exists(pm.SETTINGS_FILE))

    def test_setup_without_an_account(self):
        self.assertEqual(self.call("POST", "/setup", form=self.form(NAVIDROME_USER="", NAVIDROME_PASSWORD="")).status, 303)
        self.assertNotIn("NAVIDROME_USER", self.saved())
        self.assertFalse(pm.CAN_PREVIEW)
        self.assertIn(("GET", "/rest/ping?f=json", None), self.nd["calls"])

    def test_setup_from_another_site_is_refused(self):
        r = self.call("POST", "/setup", form=self.form(), origin="http://evil.example")
        self.assertEqual(r.status, 403)
        self.assertFalse(os.path.exists(pm.SETTINGS_FILE))

    def test_settings_page_keeps_passwords_left_empty(self):
        self.call("POST", "/setup", form=self.form())
        login = basic("me", self.PW)
        page = self.call("GET", "/settings", login).text
        self.assertIn('value="u"', page)
        for secret in ("made-up-nd-password", self.saved()["PAGE_PASSWORD_HASH"]):
            self.assertNotIn(secret, page)
        before = self.saved()
        r = self.call("POST", "/settings", login, {"PAGE_USER": "me", "PAGE_PASSWORD": "", "NAVIDROME_URL": self.nd_url + "/",
                                                   "NAVIDROME_USER": "u", "NAVIDROME_PASSWORD": ""})
        self.assertEqual(r.status, 303)
        self.assertEqual(self.saved(), before)                          # empty boxes kept both passwords
        self.assertEqual(self.call("POST", "/settings", login, {"PAGE_USER": "me", "NAVIDROME_URL": self.nd_url,
                                                                "NAVIDROME_USER": ""}).status, 303)
        self.assertNotIn("NAVIDROME_PASSWORD", self.saved())            # an empty user name removes the account
        self.assertFalse(pm.CAN_PREVIEW)
        self.assertEqual(self.call("POST", "/settings", None, {"PAGE_USER": "x"}).status, 401)

    def test_saved_navidrome_password_never_goes_to_a_new_address(self):
        self.call("POST", "/setup", form=self.form())
        other_url, other = start_fake(self)
        r = self.call("POST", "/settings", basic("me", self.PW), {"PAGE_USER": "me", "NAVIDROME_URL": other_url,
                                                                  "NAVIDROME_USER": "u", "NAVIDROME_PASSWORD": ""})
        self.assertIn("password again", r.text)
        self.assertEqual(other["calls"], [])
        self.assertEqual(self.saved()["NAVIDROME_URL"], self.nd_url)

    def test_an_env_navidrome_password_never_goes_to_a_new_address(self):
        os.environ.update(NAVIDROME_USER="u", NAVIDROME_PASSWORD="made-up-nd-password")
        pm.load()
        self.call("POST", "/setup", form=self.form())
        self.assertEqual(self.saved()["NAVIDROME_URL"], self.nd_url)
        other_url, other = start_fake(self)
        r = self.call("POST", "/settings", basic("me", self.PW), {"PAGE_USER": "me", "NAVIDROME_URL": other_url})
        self.assertIn("address there too (NAVIDROME_URL)", r.text)
        self.assertEqual(other["calls"], [])
        self.assertEqual(self.saved()["NAVIDROME_URL"], self.nd_url)

    def test_a_bad_content_length_is_refused(self):
        for value, status in (("-1", 413), ("lots", 400), ("70000", 413)):
            conn = http.client.HTTPConnection("127.0.0.1", self.srv.server_address[1], timeout=10)
            conn.putrequest("POST", "/setup")
            conn.putheader("Content-Length", value)
            conn.endheaders()
            self.assertEqual(conn.getresponse().status, status, value)
            conn.close()

    def test_an_address_that_is_not_http_is_caught(self):
        srv = socketserver.TCPServer(("127.0.0.1", 0), NotHttp)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        r = self.call("POST", "/setup", form=self.form(NAVIDROME_URL=f"http://127.0.0.1:{srv.server_address[1]}"))
        self.assertIn("not like Navidrome", r.text)
        self.assertFalse(os.path.exists(pm.SETTINGS_FILE))

    def test_settings_in_env_win_and_are_not_offered(self):
        os.environ.update(PAGE_PASSWORD="an-env-password", NAVIDROME_URL=self.nd_url)
        pm.load()
        self.assertFalse(pm.setup_needed())
        page = self.call("GET", "/settings", basic("playlistmaker", "an-env-password")).text
        self.assertIn("Set in .env", page)
        self.assertNotIn('name="PAGE_PASSWORD"', page)
        self.assertNotIn('name="NAVIDROME_URL"', page)

    def test_a_broken_settings_file_shuts_the_page_instead_of_reopening_setup(self):
        with open(pm.SETTINGS_FILE, "w") as fh:
            fh.write("{")
        pm.load()
        self.assertFalse(pm.setup_needed())
        self.assertEqual(self.call("GET", "/").status, 503)
        self.assertEqual(self.call("POST", "/setup", form=self.form()).status, 503)

    def test_without_a_data_folder_setup_says_so(self):
        old = pm.DIR
        pm.DIR = os.path.join(old, "missing")          # a folder problem shows on the setup page too
        try:
            self.assertIn("can't write to its playlists folder", self.call("GET", "/setup").text)
        finally:
            pm.DIR = old
        pm.DATA_DIR = os.path.join(pm.DATA_DIR, "missing")
        pm.SETTINGS_FILE = os.path.join(pm.DATA_DIR, "settings.json")
        self.assertIn("can't save settings", self.call("GET", "/setup").text)
        self.assertIn("can't save settings", self.call("POST", "/setup", form=self.form()).text)


class Look(unittest.TestCase):
    """The page shell: the menu and the figures that open a page move into its top panel."""

    def test_the_menu_and_figures_move_into_the_top_panel(self):
        menu = pk.nav([("/", "One"), ("/two", "Two")], "/")
        html = pk.page("T", menu + '<table class="tiles"><tr><td>2</td></tr></table><p>rest</p>')
        top, main = html.split("<main>", 1)
        self.assertIn('<nav class="nav"', top)
        self.assertIn('<table class="tiles"', top)
        self.assertEqual(main.count("<nav"), 0)
        self.assertTrue(main.startswith("<p>rest</p>"))

    def test_only_what_opens_the_page_moves(self):
        html = pk.page("T", "<p>first</p>" + pk.nav([("/", "One")], "/"))
        top, main = html.split("<main>", 1)
        self.assertNotIn("<nav", top)
        self.assertIn("<nav", main)

    def test_the_font_stacks_fit_in_a_style_attribute(self):
        self.assertNotIn('"', pk.FONT + pk.LABEL)                # they go inside style="..."
        self.assertIn(f'font-family:{pk.LABEL}', pk.section("Heading"))

    def test_a_page_that_reloads_itself_does_not_blink_each_time(self):
        once_more = pk.page("T", "", refresh="5").count(pk.NO_BLINK) - pk.page("T", "").count(pk.NO_BLINK)
        self.assertEqual(once_more, 1)                            # the reduced-motion rule reads the same
        self.assertIn("!important", pk.NO_BLINK)                # the blinking rule is more specific than this one


if __name__ == "__main__":
    unittest.main()
