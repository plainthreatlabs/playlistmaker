<img src="logo.svg" width="88" alt="PlaylistMaker logo">

# PlaylistMaker

PlaylistMaker is a small web page for [Navidrome](https://www.navidrome.org) smart playlists. You fill in a
name and a few rules ("genre contains jazz, rating more than 3, at most 60 songs, random order"), and it
writes the playlist file into a folder Navidrome reads. Navidrome builds the playlist on its next scan and
keeps it up to date from then on. The page also lists your smart playlists, with Edit, Duplicate and Delete,
and can show which songs a set of rules would pick before you save it.

It is a small Python program in one container, using Python's standard library only. It is not affiliated
with Navidrome.

<img src="docs/images/list.png" width="400" alt="The page listing five smart playlists with their rules, each with Edit, Duplicate and Delete; the one made by hand has Delete only">
<img src="docs/images/edit.png" width="400" alt="The new playlist form filled in from the Forgotten favourites example: Loved is loved, last played not in the last 365 days, random, 100 songs, with the Visible to every Navidrome user tick box and the Preview songs button">
<img src="docs/images/preview.png" width="400" alt="A preview: 100 songs match, the first 20 listed (made-up songs in the demo), and a note that loved songs and ratings are those of PlaylistMaker's Navidrome account">

## Look before you install

The demo shows the page with made-up playlists. It asks for no login, contacts nothing and keeps nothing:

```sh
docker run --rm -p 127.0.0.1:9718:9718 ghcr.io/plainthreatlabs/playlistmaker python demo.py
```

Open <http://localhost:9718>. Saving and deleting work, but only on a temporary folder that is gone when you
stop the demo with Ctrl-C, and Preview shows made-up songs. The demo has no login, so it listens on this computer only.

## What it does

- **Rules** on genre, artist, album artist, album, title, year, rating, play count, length, tempo (BPM),
  loved, date added and last played. Text rules match with *contains*, *is*, *starts with* and the like;
  numbers with *is*, *more than*, *less than* and *between*; dates with *in the last N days*, *before* and
  *after*. A playlist matches **all** of its rules or **any** of them.
- **Sort and size:** Navidrome's default, random, or by title, artist, album, year, rating, play count, last played or date added,
  either way round, with an optional maximum number of songs.
- **Examples** that fill in the form: recently added, never played, top rated, forgotten favourites, the 90s.
  Nothing is saved until you press **Create playlist**.
- **Preview** the songs a set of rules picks: how many match, and the first 20. Needs a Navidrome account;
  see below.
- **Visible to every Navidrome user:** a tick box on a new playlist, so the other users of your Navidrome
  see it too.
- **Edit, duplicate and delete** the smart playlists already in the folder. A file made by hand with settings
  the form can't show (grouped rules, several sort fields, `offset`) gets a Delete button only, so saving from
  the form never loses them.
- **Says when there is a new version:** a banner on the page, and an **Updates** page with the new version's
  release notes, a **Check now** button and the steps to update. PlaylistMaker doesn't update itself; see
  [Updates](docs/features.md#updates).

Each playlist is a Navidrome smart playlist file (`<name>.nsp`), so you can also open and change it by hand.

## Safety

- **Only playlist files.** It reads, writes and deletes `*.nsp` files in its playlists folder and nothing
  else. Your music is never touched, and other playlists (`.m3u`) are left alone and not shown.
- **Talks to Navidrome, and to GitHub once a day.** The update check asks GitHub (`api.github.com`) for the list
  of PlaylistMaker releases; nothing about your setup or your music is sent. Turn it off on the Updates page
  or with `UPDATE_CHECK=off`; then GitHub is asked only when you press **Check now** there.
- **Always asks for a login.** The page can delete playlists, so every page needs the login (only
  `/health` and the logo don't), and a form sent from another site is refused. Until setup is done, only
  the setup page answers, and it saves only with the setup code from the log. See [Opening the page to other devices](#opening-the-page-to-other-devices).
- **In Navidrome, with an account only.** Without a Navidrome account it only writes files. With one,
  Preview makes a private temporary playlist and deletes it straight away, and deleting or renaming a
  playlist on the page also removes the old one in Navidrome. Navidrome matches it by file name, so a smart
  playlist with the same file name in another folder Navidrome imports from is removed too.

## What you need

- Navidrome, with a version that reads smart playlist (`.nsp`) files. Navidrome still calls smart playlists
  a beta feature. PlaylistMaker is tested with Navidrome 0.65.0.
- A folder Navidrome imports playlists from. By default Navidrome imports playlists found inside its music
  folder, so a `Playlists` folder in your music library works. If you have set Navidrome's `PlaylistsPath`,
  use one of the folders it names.
- Optional: a Navidrome admin account of PlaylistMaker's own, for Preview and for deleting in Navidrome too.
- Docker, on the machine that holds that folder: a PC or Mac with Docker Desktop, a NAS, Unraid or Linux.

Tested on Linux, on Docker Desktop for Windows and for an Intel Mac, and on a QNAP NAS. Apple silicon,
Unraid, Synology, TrueNAS and Portainer should work the same way but have not been tried; a report in the
issues, good or bad, is welcome.

## Install

Start with [Before you start](docs/before-you-start.md), then follow the guide for the machine that will
run PlaylistMaker:

| Where | Guide |
|---|---|
| Windows or Mac | [Docker Desktop](docs/install-docker-desktop.md) |
| Unraid | [Unraid template](docs/install-unraid.md) |
| Synology, QNAP, TrueNAS, Portainer | [Paste a Compose file](docs/install-nas.md) |
| Linux | [Docker Compose](docs/install-linux.md) |

Each guide ends at the setup page; [The setup page](docs/setup-page.md) explains it with a picture. Then [Using each feature](docs/features.md) for how to use each one and check it works, and
[Troubleshooting](docs/troubleshooting.md) if something doesn't work. The image is
`ghcr.io/plainthreatlabs/playlistmaker`, built for Intel/AMD and 64-bit ARM machines.

## Quick start

If you know Docker Compose:

```sh
curl -fsSLo compose.yaml https://raw.githubusercontent.com/plainthreatlabs/playlistmaker/main/compose.example.yaml
# edit compose.yaml: your playlists folder, and user: if that folder isn't writable by uid 911
docker compose up -d                          # to build it yourself: clone the repository, uncomment "build: ." and add --build
docker logs playlistmaker                     # shows the setup code
```

Open `http://localhost:9718` on the Docker host and enter the setup code from the log (a line like
`setup code: a1b2-c3d4`). The setup page asks for:

1. **Login for this page:** a user name and a password of at least 10 characters, typed twice. Your
   browser asks for it from then on.
2. **Navidrome's address,** such as `http://192.0.2.10:4533`. PlaylistMaker checks that Navidrome answers
   there.
3. **A Navidrome account** (optional): an admin account of PlaylistMaker's own, checked when you save.

<img src="docs/images/setup.png" width="400" alt="The setup page: a setup code box, the page login's user name and password, Navidrome's address, and an optional Navidrome account">

Then make a playlist: **Start from an example**, **Recently added**, **Create playlist**. The file appears in
your playlists folder at once, and the playlist in Navidrome after its next scan (an admin can start one from
the activity icon at the top right).

If Docker runs on another machine, either tunnel the port (`ssh -L 9718:127.0.0.1:9718 that-machine`) or
publish it on that machine's LAN address in `compose.yaml` (see [Opening the page to other devices](#opening-the-page-to-other-devices)).

### About the setup page

- It appears only while no page password is set, and it saves only with the setup code, which is new at every
  start. Once it is done it is gone until you start over (below).
- The answers are saved to `settings.json` in the data volume (`/data`), readable only by PlaylistMaker's
  user. The page password is saved as a salted hash; the Navidrome account's password has to be saved as it
  is, because PlaylistMaker signs in with it. Passwords are never shown on a page again.
- To change an answer later, use the **Settings** link under the page title. A password box left empty
  there keeps the saved password. To start over (a forgotten page password, say), delete `settings.json` and restart:
  `docker exec playlistmaker rm /data/settings.json` then `docker restart playlistmaker` (on Unraid, delete
  `/mnt/user/appdata/playlistmaker/settings.json` and restart the container). The setup page then appears
  again with a new code. Your playlist files are not touched.

### Without the setup page

Download the example beside `compose.yaml` as `.env`
(`curl -fsSLo .env https://raw.githubusercontent.com/plainthreatlabs/playlistmaker/main/.env.example`; on
Windows type `curl.exe` instead of `curl`), keep it private (on Linux or a Mac, `chmod 600 .env`), fill it in,
removing the `#` at the start of each line you fill in, and remove the `#` in front of `env_file` in
`compose.yaml`. With `PAGE_PASSWORD` and `NAVIDROME_URL` in `.env`, the setup page never appears.

## Settings

A setting given in `.env` or under `environment:` wins over the setup page, which then shows it as
"Set in .env" (it says so wherever the named setting was given). [Changing a setting](docs/features.md#changing-a-setting) shows where to put one on each
install.

| Setting | What it does |
|---|---|
| `PAGE_PASSWORD` | The page login's password. Until one is set, here or on the setup page, only the setup page answers. |
| `PAGE_USER` | The login's user name. Default `playlistmaker`. |
| `NAVIDROME_URL` | Navidrome's address. The page links to it, and the account below signs in there, so it has to work both from your browser and from inside the container. |
| `NAVIDROME_USER`, `NAVIDROME_PASSWORD` | Optional: a Navidrome admin account, for Preview and for deleting in Navidrome too; see below. |
| `ALLOWED_HOSTS` | Optional, and only here: the addresses you open the page at, as in the browser's address bar without `http://` (`music.example.com`, or `192.0.2.10:9718` when there is a port), comma-separated. When set, it replaces the page's own address, so list every address you use, the direct one too. Only needed when a reverse proxy changes the name a request arrives with. |
| `UPDATE_CHECK` | `off` stops the daily update check, `on` keeps it on; either way the Updates page can't change it then. Without it the Updates page has the switch (on to start with). |
| `TZ` | The time zone of the log's times, e.g. `Europe/London`. |
| `PLAYLIST_DIR` | The folder inside the container. Default `/playlists`; change the volume instead. |
| `DATA_DIR` | Where the setup page saves its settings. Default `/data`; change the volume instead. |

## With a Navidrome account

Give PlaylistMaker a Navidrome admin account of its own, on the setup page or in `.env`, and the page can do
two more things ([details](docs/features.md#with-a-navidrome-account)):

- **Preview:** a **Preview songs** button shows how many songs a set of rules picks and the first 20, before
  you save. Navidrome has no way to ask that, so PlaylistMaker makes a private temporary playlist, reads it
  and deletes it straight away; nothing is saved in the playlists folder.
- **Deleting in Navidrome too:** Navidrome keeps a playlist after its file is deleted or renamed. With the
  account, deleting or renaming a playlist on the page also removes the old one in Navidrome.

Loved songs, ratings and play counts are kept per Navidrome user, so rules on them preview with the
account's own, while the real playlist uses its owner's (Navidrome's first admin).

## Opening the page to other devices

The page can delete playlists, so it always asks for the login, and you should not expose it to the internet.
The example Compose file publishes it on `127.0.0.1` only. To reach it from other devices at home, change the
port line to `"9718:9718"` (or `"192.0.2.10:9718:9718"` with the machine's own LAN address, to open it on that
address only). The login is HTTP Basic, so put the page behind HTTPS if
anyone else is on the network.

A form sent from any other site is refused, so a web page elsewhere can't use your saved login to change your
playlists. The page compares where a form came from with the address it was opened at. If a reverse proxy in
front changes that address, list the names you open the page under in `ALLOWED_HOSTS`. `/health` and the logo
(`/favicon.ico`) stay open without a login because they show nothing private and change nothing. The setup page is open too, but only until setup
is done, and saving it needs the setup code from the log.

## Back up, roll back, remove

Updating is in your install guide (each has an **Updating** section), and on PlaylistMaker's **Updates**
page once a new version is out.

- **Back up:** your playlists are plain `.nsp` files in your playlists folder, so a backup of your music
  folder already has them. PlaylistMaker's own answers (the setup page's) are in `settings.json` in its data
  volume; without it you run the setup page again, nothing more.
- **Roll back:** put the version you had before in place of `latest` in the image line (for example
  `ghcr.io/plainthreatlabs/playlistmaker:1.0.0`, without a `v`; the versions are listed under **Packages** on
  the GitHub page) and apply it as for an update. Settings and playlists are kept. A version in place of
  `latest` also keeps you on that version: an update then needs the new number in the image line.
- **Remove:** from the folder with `compose.yaml`, `docker compose down -v` removes the container and its
  data volume. With the one-command install, `docker rm -f playlistmaker` and then
  `docker volume rm playlistmaker-data`. On a NAS, delete the project or stack and its volume (its name ends
  in `playlistmaker-data`). On Unraid, remove the container on the **Docker** tab and delete
  `/mnt/user/appdata/playlistmaker`. The downloaded image stays until you delete it too:
  `docker image rm ghcr.io/plainthreatlabs/playlistmaker` (add `:` and the version if your image line has
  one), or in Docker Desktop's **Images**. Then remove
  the Navidrome account you made for it, if any. Your playlist files stay in their folder, and the
  playlists stay in Navidrome until you delete them there.

## Tests

```sh
docker build -t playlistmaker:test .
docker run --rm -v "$PWD":/src:ro -w /src playlistmaker:test python -B -m unittest -v test_playlist_maker test_updates
docker run --rm -v "$PWD":/src:ro -w /src playlistmaker:test python -B -m unittest test_demo
```

## From Plain Threat

PlaylistMaker is made by Plain Threat Labs, the tools side of the [Plain Threat](https://plainthreat.com)
security newsletter. Also from Plain Threat Labs: [Curator](https://github.com/plainthreatlabs/curator), which
keeps a separate Kids library on Plex, Jellyfin or Emby.

## Licence

MIT. See [LICENSE](LICENSE).
