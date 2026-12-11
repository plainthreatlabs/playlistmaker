# Before you start

Five minutes of preparation makes the setup page quick. You need the first three things; the account is
optional and can be added later from the Settings page.

## 1. Navidrome and its playlists folder

PlaylistMaker writes smart playlist files (`.nsp`) into a folder, and Navidrome turns each file into a
playlist on its next scan. So you need:

- **A Navidrome version that reads smart playlists.** Navidrome still calls them a beta feature; any recent
  version has them. PlaylistMaker is tested with Navidrome 0.65.0.
- **A folder Navidrome imports playlists from.** By default Navidrome imports playlists found anywhere inside
  its music folder, so a new `Playlists` folder in your music library works, for example
  `/volume1/music/Playlists` or `/mnt/user/music/Playlists`. If you have set Navidrome's `PlaylistsPath`,
  use one of the folders it names.

Make the folder now. It can start empty. Note its path on the machine that holds your music: the install
guide asks for it. If Navidrome runs in Docker, its music folder is the path on the left of the `:/music`
volume line in Navidrome's own Compose file or template; add `/Playlists` to it.

PlaylistMaker writes into that folder, so it has to run on a machine that has the folder: the machine
Navidrome runs on is the easy choice.

## 2. Navidrome's address

The address you type in a browser to open Navidrome from another device, such as `http://192.0.2.10:4533`.
Use the machine's network address, not `localhost` (see
[Troubleshooting](troubleshooting.md#nothing-answered-at-the-address) for why). The page links to it, so it
has to work from your browser too.

## 3. A way to run it

Pick the guide for the machine that will run PlaylistMaker:

- [Windows or Mac (Docker Desktop)](install-docker-desktop.md)
- [Unraid](install-unraid.md)
- [Synology, QNAP, TrueNAS or Portainer](install-nas.md)
- [Linux with Docker Compose](install-linux.md)

## Optional

- **A Navidrome admin account for PlaylistMaker.** With one, the page can show which songs a set of rules
  picks before you save it, and deleting or renaming a playlist also removes the old one in Navidrome. Make
  an account just for PlaylistMaker, so you can remove it at any time: in Navidrome, open the menu at the top
  right, **Users**, **Create**, and tick **Is Admin**. See [With a Navidrome account](features.md#with-a-navidrome-account).
- **Other Navidrome users.** Navidrome gives imported playlists to its first admin user, and the others see a
  playlist only once it is public. The form has a tick box for that; see
  [Visible to every user](features.md#visible-to-every-navidrome-user).
