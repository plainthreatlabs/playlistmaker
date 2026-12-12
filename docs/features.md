# Using each feature

One section per feature: what it does, what it needs, how to use it and how to check it worked. Set
PlaylistMaker up first ([Before you start](before-you-start.md), then your install guide).

- [Changing a setting](#changing-a-setting)
- [Making a playlist](#making-a-playlist)
- [Examples](#examples)
- [Visible to every Navidrome user](#visible-to-every-navidrome-user)
- [Editing, duplicating and deleting](#editing-duplicating-and-deleting)
- [Playlist files made by hand](#playlist-files-made-by-hand)
- [With a Navidrome account](#with-a-navidrome-account)
- [Updates](#updates)

Backing up, going back a version and removing PlaylistMaker are in the README:
[Back up, roll back, remove](../README.md#back-up-roll-back-remove).

## Changing a setting

Settings live in one of two places.

**On the Settings page.** Everything the setup page asked is changed there: follow **Settings** in the row of links
under the page title, change the answer and press **Save settings**. It takes effect at once. Saving checks
Navidrome again, so Navidrome has to be running.

**As a named setting.** `ALLOWED_HOSTS` is never on the page, and any setting can be given by name instead
([the list](../README.md#settings)). A named setting wins over the Settings page, which then shows it as "Set
in .env" (it says so wherever the named setting was given). Where you put one depends on your install:

- **Docker Desktop, Linux, or a NAS (a Compose file):** add a line under `environment:` in `compose.yaml`,
  lined up with `TZ`, in the form `NAME: value`. Then apply it with `docker compose up -d` (on a NAS, save
  and redeploy the project or stack). Put a value with special characters in double quotes
  (`NAME: "value"`), and write a `$` as `$$`. On Docker Desktop or Linux, passwords are better kept in a
  `.env` file beside `compose.yaml`: download the example with
  `curl -fsSLo .env https://raw.githubusercontent.com/plainthreatlabs/playlistmaker/main/.env.example` (on
  Windows type `curl.exe` instead of `curl`), keep it private (on Linux or a Mac, `chmod 600 .env`), fill it
  in, removing the `#` at the start of each line you fill in, and remove the `#` in front of `env_file` in
  `compose.yaml`. In `.env`, put a value with a `$` or `#` in single quotes: `PAGE_PASSWORD='my$password'`. A
  NAS Compose editor has no `.env` beside it: put the settings under `environment:`.
- **Unraid:** `ALLOWED_HOSTS` is already in the template: click PlaylistMaker's icon, **Edit**, turn on
  **Advanced View** and fill in **Allowed hosts**. For any other setting, click **Edit**, then **Add another Path, Port, Variable, Label or
  Device** at the bottom: **Config Type** Variable, **Key** the setting's name, **Value** its value. **Apply**.

## Making a playlist

Press **New playlist** at the top of the playlists page. On the page it opens, give the playlist a name and
add rules with **Add a rule**. Each rule is a field, a test and a value:

- **Text** (genre, artist, album artist, album, title): *contains*, *does not contain*, *is*, *is not*,
  *starts with*, *ends with*.
- **Numbers** (year, rating in stars, play count, length in seconds, tempo): *is*, *is not*, *is more than*, *is less than*, *is between*.
- **Dates** (date added, last played): *in the last* or *not in the last* so many days, *before*, *after* a date.
- **Loved:** loved or not loved.

Choose whether a song has to match **all** of the rules or **any** of them, how to sort (Navidrome's default,
random, or by a field either way round), and optionally a maximum number of songs, at most 5000. A
**Description (optional)** is saved with the playlist and shown in Navidrome. Press **Create playlist**.

A name can be up to 80 characters. It is also the file name, so `/ \ : * ? " < > |` in it become spaces.

The file `<name>.nsp` appears in your playlists folder at once, and the playlist in Navidrome after its next
scan. Navidrome then keeps it up to date by itself: a new song that matches joins it, with no need to open
PlaylistMaker again. To see it in Navidrome straight away, an admin can start a scan from the activity icon
at the top right.

Ratings, loved songs and play counts are kept per Navidrome user. The playlist uses those of its owner,
Navidrome's first admin user.

## Examples

**Start from an example** above the form fills it in: recently added, never played, top rated, forgotten
favourites and the 90s. Nothing is saved until you press **Create playlist**, so change anything first.

## Visible to every Navidrome user

Navidrome gives imported playlists to its first admin user, and the other users see a playlist only once it
is public. Tick **Visible to every Navidrome user** on a new playlist for that. Navidrome's
`DefaultPlaylistPublicVisibility` option does the same for every imported playlist.

Current versions of Navidrome read the tick (0.65.0 does); an older one ignores it and keeps the playlist private.
Navidrome reads the tick only when it first imports a playlist, so the edit form doesn't offer it. To change
it later, make the playlist public or private in Navidrome.

## Editing, duplicating and deleting

Each playlist on the playlists page has:

- **Edit:** opens the playlist on a page of its own, with its rules filled in. Changing the name renames the
  file. **Cancel** goes back without saving.
- **Duplicate:** a new playlist from the same rules, to save under another name.
- **Delete:** removes the file, after asking.

Navidrome keeps a playlist after its file is deleted or renamed. Without a Navidrome account the page says
so, and you delete the old playlist in Navidrome yourself. With an account it is removed for you (below).

## Playlist files made by hand

PlaylistMaker lists every `.nsp` file in its folder. A file with settings the form can't show (grouped
rules, several sort fields, `offset`) gets a **Delete** button only, so saving from the form never loses
them; change it in the file. A file that isn't valid says so on the page. Other playlists (`.m3u`) are left
alone and not shown.

## With a Navidrome account

Give PlaylistMaker a Navidrome admin account of its own on the Settings page (or as `NAVIDROME_USER` and
`NAVIDROME_PASSWORD`). Make it just for PlaylistMaker, so you can remove it at any time: in Navidrome,
open the menu at the top right, **Users**, **Create**, and tick **Is Admin**.

### Preview

The form gets a **Preview songs** button. Navidrome has no way to ask what some rules would match, so
PlaylistMaker makes a private playlist called "PlaylistMaker preview (temporary)" from them, reads how many
songs it holds and the first 20, and deletes it again straight away. It happens only when you press the
button, and nothing is saved in the playlists folder. If Navidrome stops answering halfway, that playlist can
be left behind: the next preview removes it, or delete it in Navidrome.

<img src="images/preview.png" width="560" alt="A preview: 100 songs match, the first 20 listed (made-up songs in the demo)">

Loved songs, ratings and play counts are kept per Navidrome user. The preview uses those of PlaylistMaker's
account, while the real playlist uses those of its owner (Navidrome's first admin), so rules on them can
preview differently unless both are the same account.

### Deleting a playlist in Navidrome too

With the account set, deleting or renaming a playlist on the page also removes the old one in Navidrome, and
the message after it says so.

Navidrome's playlists are matched by file name, so if another folder Navidrome imports from holds a smart
playlist file with the same name, that playlist is removed too.

To stop using the account, empty its user name on the Settings page, and remove the user in Navidrome.

## Updates

PlaylistMaker tells you when a new version is out. Once a day it asks GitHub for its list of releases; nothing
about your setup or your music is sent. When there is a newer version:

- a banner under the row of links says so, with a link to the **Updates** page (not on a playlist's page or
  Settings, where **Dismiss** would lose what you typed). **Dismiss** hides it for a week; a version newer
  still brings it back at once.
- the **Updates** page (in the row of links) shows each newer version's release notes and the steps to
  update for each kind of install.

<img src="images/updates.png" width="560" alt="The Updates page: version 1.4.0 is available, with its release notes, a Check now button and the steps to update for Docker Compose, Unraid and a NAS">

**Check now** on the Updates page asks GitHub straight away. **Stop checking by itself** turns the daily
check off (only Check now asks then), and the same button turns it back on. `UPDATE_CHECK=off` as a named
setting ([Changing a setting](#changing-a-setting)) turns it off for good, and the page can't switch it on.
The Updates page's choices are saved in the data volume (`update.json`).

PlaylistMaker doesn't install updates itself. To replace its own image it would need the Docker socket, and
anything holding that controls the whole computer, so the page shows the one command or click that does it
instead: the same steps as your install guide's **Updating** section. Settings and playlists are kept.

**To check it worked:** the Updates page says "Last checked: just now" after **Check now**, and "This is the
newest version" or "Version ... is available". If it says it couldn't reach GitHub, see
[Troubleshooting](troubleshooting.md#the-updates-page-says-it-couldnt-reach-github).
