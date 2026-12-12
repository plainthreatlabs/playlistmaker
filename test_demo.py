"""Tests for the demo. Run them on their own (PlaylistMaker reads its settings once, at import, and the
demo sets its own): python -B -m unittest test_demo"""
import os
import unittest
import urllib.error
import urllib.parse
import urllib.request

os.environ["DEMO_PORT"] = "18090"
os.environ["PAGE_PASSWORD"] = "a-real-password"                   # must be ignored
os.environ["NAVIDROME_URL"] = "http://real.example.com:4533"      # must be replaced
os.environ["NAVIDROME_USER"] = "someone"                          # must be ignored: the demo calls no Navidrome
import demo  # noqa: E402

BASE = "http://127.0.0.1:18090"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


OPENER = urllib.request.build_opener(NoRedirect)


def get(path):
    with OPENER.open(BASE + path, timeout=10) as r:
        return r.read().decode()


def post(path, form):
    req = urllib.request.Request(BASE + path, urllib.parse.urlencode(form, doseq=True).encode(), headers={"Origin": BASE})
    try:
        with OPENER.open(req, timeout=10) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


class Demo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        demo.write_examples()
        cls.srv = demo.pm.pk.start_server(demo.PORT, demo.Demo)

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def test_settings_are_the_demos(self):
        self.assertEqual(demo.pm.PAGE_PASSWORD, "")
        self.assertEqual(demo.pm.ND_USER, "")
        self.assertEqual(demo.pm.NAVIDROME_URL, "http://navidrome.example.com:4533")
        self.assertTrue(demo.pm.DIR.startswith(demo.DIR))

    def test_page_shows_the_made_up_playlists(self):
        page = get("/")
        for nsp in demo.PLAYLISTS:
            self.assertIn(nsp["name"], page)
        self.assertIn("navidrome.example.com", page)
        self.assertNotIn("real.example.com", page)
        self.assertIn("settings the form can't show", page)        # the hand-made one offers Delete only

    def test_save_and_delete_change_only_the_temporary_folder(self):
        form = {"name": "Demo test", "rf": "genre", "ro": "contains", "rv": "blues", "rv2": "", "sort": "random"}
        self.assertEqual(post("/save", form), 303)
        self.assertTrue(os.path.isfile(os.path.join(demo.DIR, "Demo test.nsp")))
        self.assertEqual(post("/delete", {"name": "Demo test"}), 303)
        self.assertFalse(os.path.exists(os.path.join(demo.DIR, "Demo test.nsp")))

    def test_preview_uses_made_up_songs_and_saves_nothing(self):
        form = {"name": "Preview test", "rf": "genre", "ro": "contains", "rv": "blues", "rv2": "", "sort": "random", "limit": "12"}
        req = urllib.request.Request(BASE + "/preview", urllib.parse.urlencode(form).encode(), headers={"Origin": BASE})
        with OPENER.open(req, timeout=10) as r:
            page = r.read().decode()
        self.assertIn("12 songs match", page)
        self.assertIn("Example song 12", page)
        self.assertFalse(os.path.exists(os.path.join(demo.DIR, "Preview test.nsp")))

    def test_settings_page_saves_nothing(self):
        self.assertIn("Navidrome", get("/settings"))
        form = {"PAGE_USER": "me", "PAGE_PASSWORD": "a-long-password-1", "PAGE_PASSWORD2": "a-long-password-1",
                "NAVIDROME_URL": "http://127.0.0.1:1"}
        req = urllib.request.Request(BASE + "/settings", urllib.parse.urlencode(form).encode(), headers={"Origin": BASE})
        with OPENER.open(req, timeout=10) as r:
            self.assertIn("The demo saves no settings", r.read().decode())
        self.assertEqual(os.listdir(demo.DATA), [])
        self.assertEqual(demo.pm.PAGE_HASH, "")

    def test_updates_page_shows_a_made_up_version_and_asks_nobody(self):
        self.assertNotIn("is available", get("/"))        # the banner starts dismissed, so the pictures stay plain
        page = get("/updates")
        self.assertIn(f"Version {demo.NEXT} is available", page)
        self.assertIn("An example fix.", page)
        demo.pm.UPDATES.state["tried"] = 0
        self.assertEqual(post("/updates/check", {}), 303)  # answered from the demo's own list
        self.assertEqual(demo.pm.UPDATES.state.get("error"), "")
        self.assertEqual(os.listdir(demo.DATA), [])

    def test_other_sites_are_still_refused(self):
        req = urllib.request.Request(BASE + "/delete", b"name=Nineties", headers={"Origin": "http://elsewhere.example"})
        with self.assertRaises(urllib.error.HTTPError) as cm:
            OPENER.open(req, timeout=10)
        self.assertEqual(cm.exception.code, 403)
        self.assertTrue(os.path.isfile(os.path.join(demo.DIR, "Nineties.nsp")))


if __name__ == "__main__":
    unittest.main()
