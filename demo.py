"""PlaylistMaker's page with made-up playlists: a look before you install.

    docker run --rm -p 127.0.0.1:9718:9718 ghcr.io/plainthreatlabs/playlistmaker python demo.py

Then open http://localhost:9718. The demo asks for no login and contacts nothing: the playlists are invented,
and saving or deleting changes only a temporary folder that is gone when the demo stops. The setup and settings
pages are there to look at, but save nothing.
"""
import json
import os
import shutil
import tempfile
import time

DIR = tempfile.mkdtemp(prefix="playlistmaker-demo-")
DATA = tempfile.mkdtemp(prefix="playlistmaker-demo-data-")
for name in ("PAGE_USER", "PAGE_PASSWORD", "NAVIDROME_URL", "NAVIDROME_USER", "NAVIDROME_PASSWORD", "ALLOWED_HOSTS"):
    os.environ.pop(name, None)       # the demo never uses real settings, whatever the container was given
os.environ.update(PLAYLIST_DIR=DIR, DATA_DIR=DATA)
PORT = int(os.environ.get("DEMO_PORT", "9718"))

import playlist_maker as pm  # noqa: E402

PLAYLISTS = [
    {"name": "Rainy Sunday", "comment": "Slow and quiet", "all": [{"contains": {"genre": "jazz"}}, {"gt": {"rating": 3}}],
     "sort": "random", "limit": 60},
    {"name": "Fresh this month", "all": [{"inTheLast": {"dateadded": 30}}], "sort": "-dateadded"},
    {"name": "Forgotten favourites", "comment": "Loved, but not played this year",
     "all": [{"is": {"loved": True}}, {"notInTheLast": {"lastplayed": 365}}], "sort": "random", "limit": 100},
    {"name": "Nineties", "any": [{"inTheRange": {"year": [1990, 1999]}}], "sort": "year"},
    {"name": "Long road", "comment": "Made by hand, with grouped rules",
     "all": [{"any": [{"contains": {"genre": "rock"}}, {"contains": {"genre": "folk"}}]}, {"gt": {"duration": 300}}]},
]


pm.NAVIDROME_URL = "http://navidrome.example.com:4533"     # set here, not in the environment, so the setup page offers it
pm.CAN_PREVIEW = True       # with made-up songs below: the demo has no Navidrome


class Demo(pm.Handler):
    def login_needed(self):
        return False        # the demo runs on your own machine, has made-up playlists and keeps nothing

    def save_settings(self, form, setup):
        return "The demo saves no settings and contacts nothing."

    def preview(self, nsp):
        total = min(137, nsp.get("limit") or 137)
        return total, [(f"Example song {i}", f"Example artist {'ABCDE'[i % 5]}") for i in range(1, min(total, pm.PREVIEW_SONGS) + 1)]


def write_examples():
    for nsp in PLAYLISTS:
        with open(pm.path_for(nsp["name"]), "w", encoding="utf-8") as fh:
            json.dump(nsp, fh, indent=2)


def main():
    write_examples()
    pm.pk.start_server(PORT, Demo)
    pm.log(f"PlaylistMaker demo on port {PORT}: made-up playlists, no login, nothing kept")
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        pass
    finally:
        shutil.rmtree(DIR, ignore_errors=True)
        shutil.rmtree(DATA, ignore_errors=True)


if __name__ == "__main__":
    main()
