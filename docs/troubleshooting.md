# Troubleshooting

The setup page checks Navidrome's address and the account when you press **Save and start** and says what is
wrong. This page explains those messages and a few problems from after setup.

## The setup page

### I can't find the setup code

It is in PlaylistMaker's log, on a line like `setup code: a1b2-c3d4`. Where to read the log:

- **A terminal on the machine where Docker runs** (on another machine, connect over SSH first): run
  `docker logs playlistmaker` from any folder.
- **Docker Desktop:** **Containers**, click **playlistmaker**, the **Logs** tab.
- **Unraid:** the **Docker** tab, click PlaylistMaker's icon, **Logs**.
- **A NAS or Portainer:** the `playlistmaker` container in the container app, then **Logs** (or **Log**).

The code changes every time PlaylistMaker starts, so read it again after a restart. Once setup is done there
is no code any more: the page asks for the login you chose.

### The page doesn't open

- Check the container is running.
- With the example Compose file the page answers on the Docker machine only, at `http://localhost:9718`.
  From another device, see step 3 of the [Linux guide](install-linux.md).
- If something else uses port 9718, change the first number on the `ports` line and use that port.

### "That isn't the setup code"

The code is new at every start: take the last `setup code:` line in the log. Nothing was saved.

### "Nothing answered at" the address

PlaylistMaker runs in a container, and inside a container `localhost` and `127.0.0.1` mean the container
itself. Give Navidrome's address on your network, such as `http://192.0.2.10:4533`.

If the address is right, check the port (Navidrome's is 4533 unless you changed it), and that it starts with
`http://`, or `https://` if that is how you open Navidrome. An `https://` address with a certificate you made
yourself isn't accepted; use Navidrome's `http://` address on your network instead.

### "Something answered at the address, but not like Navidrome does"

The address reaches a program, but not Navidrome: usually another program's port, or a reverse proxy's
login page in front of Navidrome. Use the address and port Navidrome itself answers on.

### "Navidrome's address answered with an error (HTTP ...)"

Something at the address answered, but with an error page. Usually a reverse proxy in front of Navidrome asks
for its own login, or Navidrome runs under a path (its `BaseURL`, such as `/music`) that the address leaves out:
add the path, as in `http://192.0.2.10:4533/music`, or use the address Navidrome itself answers on.

### "Navidrome refused that user name and password"

Check them by signing in to Navidrome with them. Leave the user name empty to set PlaylistMaker up without
an account.

### "Navidrome took the login, but ... isn't an admin"

PlaylistMaker's account has to be an admin in Navidrome, because it removes playlists that belong to
Navidrome's first admin. In Navidrome, open the menu at the top right, **Users**, open the user and tick **Is Admin**.

### "Navidrome refused for a moment after several logins in a row"

Navidrome allows only a few logins in a short time (by default 5 in 20 seconds), counting every app and
browser that signs in from the same address. Wait half a minute and try again. PlaylistMaker itself keeps
its login, so this comes from several tries in a row, not from using the page.

### "PlaylistMaker can't save settings" or "Couldn't save the settings in /data"

The reason is in the log (`docker logs playlistmaker`). PlaylistMaker needs a data folder it can write, at `/data` in the container. The example Compose files have one (the
`playlistmaker-data` volume). On Unraid, run `chown -R 99:100 /mnt/user/appdata/playlistmaker` in the
Unraid terminal and reload the page.

### "Navidrome's address changed: enter the Navidrome account's password again"

PlaylistMaker sends the saved Navidrome password only to the address it was saved for. With a new address,
type the password again (on the Settings page). When the account is set in `.env`, the page doesn't change
the address at all: change `NAVIDROME_URL` in `.env` too.

## After setup

### "PlaylistMaker can't write to its playlists folder"

The page shows this, with the user number PlaylistMaker runs as, when it can't write to the folder mounted at
`/playlists`. The folder on your machine has to let that user write. Either:

- **Make PlaylistMaker run as the folder's owner:** set `user:` in the Compose file to the owner's numbers.
  On Linux or a NAS, `ls -lnd /path/to/the/folder` shows them in the third and fourth columns. On Unraid the
  template's `99:100` is right for folders on your shares.
- **Or give the folder to PlaylistMaker's user:** `sudo chown <that number> /path/to/the/folder`.

Then reload the page. On Docker Desktop this doesn't happen; check the folder's path in `compose.yaml`.

If you change `user:` after finishing the setup page, the saved settings still belong to the old user, and the
page then says settings.json can't be read: see [that entry](#the-page-says-settingsjson-cant-be-read). The
`chown` above avoids this.

### "Couldn't change the playlist file: ..."

Saving, renaming or deleting a playlist file failed; the message ends with the reason. "Permission denied" or
"Read-only file system" means the playlists folder isn't writable: see the entry above. "No space left on
device" means the disk is full.

### "Navidrome refused the login, so there is no preview" (or "didn't answer", "answered ...")

Preview signs in to Navidrome with PlaylistMaker's account. "Refused the login": the account's password was
changed or the account removed in Navidrome; type the password again on the **Settings** page. "Didn't
answer": Navidrome is down or its address changed. Saving playlists still works without Preview.

### A playlist doesn't show in Navidrome

- Navidrome imports playlists on its scans. An admin can start one from the activity icon at the top right.
  Navidrome picks up new playlist files on its scheduled scans (`ScanSchedule`) and, in newer versions, when
  it sees the folder change. If neither happens, nothing is imported until a scan is started.
- The folder has to be one Navidrome imports playlists from: inside its music folder, or one named in its
  `PlaylistsPath` (inside the music folder). Check the `.nsp` file is there, and that Navidrome's
  `AutoImportPlaylists` is on (it is by default).
- Another user doesn't see it: Navidrome gives imported playlists to its first admin, and others see them
  once they are public. See [Visible to every Navidrome user](features.md#visible-to-every-navidrome-user).

### A deleted playlist is still in Navidrome

Navidrome keeps a playlist after its file is gone. Delete it in Navidrome, or give PlaylistMaker an admin
account so it does that for you ([Deleting a playlist in Navidrome too](features.md#deleting-a-playlist-in-navidrome-too)).

### "PlaylistMaker preview (temporary)" is in Navidrome

A preview was cut off halfway. The next preview removes it, or delete it in Navidrome.

### A rule on ratings or loved songs previews differently

Ratings, loved songs and play counts are kept per Navidrome user. The preview uses PlaylistMaker's account,
the real playlist its owner's. See [Preview](features.md#preview).

### The page says "cross-site request refused"

A form arrived from another address than the one the page was opened at. That happens behind a reverse proxy
that changes the address: list the names you open the page under in `ALLOWED_HOSTS`
([Changing a setting](features.md#changing-a-setting)).

### The page says settings.json can't be read

The settings file in the data folder is damaged or can't be read by PlaylistMaker's user. That user changes when
`user:` is changed after setup: set it back, or give the data folder to the new user, from the folder with
`compose.yaml`, using the two numbers on your `user:` line in place of `1000:1000`:

```sh
docker compose run --rm --user 0 --cap-add CHOWN --entrypoint chown playlistmaker -R 1000:1000 /data
docker compose restart
```

On Unraid, run `chown -R 99:100 /mnt/user/appdata/playlistmaker`.

If the file is damaged: `docker exec playlistmaker rm /data/settings.json`, then `docker restart playlistmaker`,
and run setup again (on Unraid, delete `/mnt/user/appdata/playlistmaker/settings.json` and restart the
container). If that is refused (the user was changed), or on a NAS: stop the project or stack, delete its data
volume (its name ends in `playlistmaker-data`), start it again and run setup again. Your playlists are not
touched.

### The Updates page says it couldn't reach GitHub

The daily update check needs the container to reach `api.github.com` over HTTPS. A firewall or a network
without internet access stops it; PlaylistMaker works as before, and only the update check is missing. It
tries again after six hours, or press **Check now** once the network is back. To stop it trying, press
**Stop checking by itself** on the Updates page, or set `UPDATE_CHECK=off`
([Changing a setting](features.md#changing-a-setting)). "GitHub refused for now (too many requests from this
address)" means many devices behind the same address asked GitHub lately; it goes away by itself.

### I forgot the page password

Delete the saved settings and restart PlaylistMaker: `docker exec playlistmaker rm /data/settings.json`, then
`docker restart playlistmaker` (on Unraid, delete `/mnt/user/appdata/playlistmaker/settings.json` and restart the
container). The setup page opens again with a new setup code. Your playlists stay in their folder.

## Still stuck

Open an issue at <https://github.com/plainthreatlabs/playlistmaker/issues> with the last 50 lines of the log
(`docker logs --tail 50 playlistmaker`). PlaylistMaker never writes passwords to its log, but check before
you paste.
