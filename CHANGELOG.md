# Changelog

What changed in each version of PlaylistMaker. The release page on GitHub is made from the section for its tag
(`.github/workflows/release.yml`), so a new version gets its section here before the tag is pushed.

## 1.2.0

The playlists and the playlist form are now separate pages. Upgrading is optional; nothing needs to be done by hand.

**Changed**
- The playlists page shows only your playlists. **New playlist** opens the form on a page of its own, and so do
  **Edit** and **Duplicate**. **Cancel** goes back to the playlists.
- The examples, Preview songs and any error from saving stay on the form's page.

**Tests**
- The two pages are tested apart: the form never shows on the playlists page, and the list never on the form's.

**Docs**
- The guides say to press **New playlist** first, and their pictures show the new pages.

## 1.1.1

A small security and tidy-up release. Upgrading is recommended; nothing needs to be done by hand.

**Security**
- When too many logins arrive at once, the extra ones are answered with "busy, try again" (503) and counted in one log line a minute, so a flood can't fill the log.

**Fixed**
- Only playlist files the page can open are listed (on Linux, `X.NSP` is not shown since it can't be edited from the page).
- A name such as `../x` is saved as `x`.

**Docs**
- The README says where PlaylistMaker has been tested and which Navidrome version (0.65.0).
- Safety now notes that Navidrome matches a removed playlist by file name, so a smart playlist with the same file name in another imported folder is removed too.

## 1.1.0

Tidier pages

- The playlists and settings pages share one row of links under the title.
- The warning about the playlists folder is short, with a link to the fix.
- Plainer hints and labels, and new pictures in the guides.

Upgrade: pull the new image and restart. Settings and playlists are kept.

## 1.0.0

The first release. PlaylistMaker is a small web page for Navidrome smart playlists: fill in a name and a few rules, and it writes the playlist file into a folder Navidrome reads. Navidrome builds the playlist and keeps it up to date.

- Rules on genre, artist, album, year, rating, play count, loved, date added, last played and more; sort, shuffle and a maximum number of songs.
- Examples to start from, a preview of the songs a set of rules picks, and Edit, Duplicate and Delete for the smart playlists you already have.
- A setup page on the first start; no settings file to edit. Every page needs a login.

Try it first without installing anything: the demo in the README ("Look before you install") shows the page with made-up playlists.

Install: Docker Desktop (Windows or Mac), Linux, a NAS (Synology, QNAP) or Unraid. Start with the README.

Image: `ghcr.io/plainthreatlabs/playlistmaker:1.0.0` (also `:1.0` and `:latest`), for Intel/AMD and 64-bit ARM.
