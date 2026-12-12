# Install on Synology, QNAP, TrueNAS or Portainer

Read [Before you start](before-you-start.md) first.

These all work the same way: you paste a short Compose file into the NAS's container app and start it.
Run it on the NAS that holds your music, so PlaylistMaker can write into Navidrome's playlists folder.

```yaml
services:
  playlistmaker:
    image: ghcr.io/plainthreatlabs/playlistmaker:latest
    container_name: playlistmaker
    user: "1026:100"                            # the playlists folder's owner: see below
    environment:
      TZ: Etc/UTC                               # your time zone, e.g. Europe/London
    volumes:
      - /volume1/music/Playlists:/playlists     # your playlists folder
      - playlistmaker-data:/data
    ports:
      - "9718:9718"
    mem_limit: 128m
    security_opt: [no-new-privileges]
    cap_drop: [ALL]
    read_only: true
    restart: unless-stopped

volumes:
  playlistmaker-data:
```

Change two lines before you paste it:

- **The playlists folder:** the part before `:/playlists` is the folder's path on the NAS, such as
  `/volume1/music/Playlists` (Synology) or `/mnt/tank/music/Playlists` (TrueNAS): the path as your NAS's
  shell sees it. On QNAP, Container Station's folder picker and the NAS's SSH shell show the full path.
- **`user:`** is the user and group PlaylistMaker runs as, by number. It has to be allowed to write to the
  playlists folder. If your Navidrome container has a `user:` line (or `PUID` and `PGID`), use the same
  numbers. Otherwise connect to the NAS over SSH and run `ls -lnd` followed by the folder's path: the third
  and fourth columns are the numbers. Use those of a normal user, never `0`. If they show `0` (a folder made
  by an admin), run `id` over SSH as your own user and use its `uid` and `gid`, then give the folder to that
  user: `sudo chown <uid>:<gid>` followed by the folder's path. Navidrome may only need to read the folder, so
  if the page later says it can't write, see
  [Troubleshooting](troubleshooting.md#playlistmaker-cant-write-to-its-playlists-folder).

If port 9718 is already used on your NAS, change the first number, for example `"9719:9718"`, and use that
port in the addresses below.

## Where to paste it

- **Synology (Container Manager, DSM 7.2 or newer):** **Project**, **Create**. Give it the name `playlistmaker`, pick any
  folder, choose **Create docker-compose.yml**, paste the file and finish the wizard.
- **TrueNAS (24.10 or newer):** **Apps**, **Discover Apps**, the menu at the top right, **Install via
  YAML**. Name it `playlistmaker` and paste the file.
- **Portainer:** **Stacks**, **Add stack**. Name it `playlistmaker`, paste the file into the web editor,
  **Deploy the stack**.
- **QNAP (Container Station):** **Applications**, **Create**. Name it `playlistmaker`, paste the file,
  **Create**.

## Get the setup code

In the same app, open the list of containers, click the `playlistmaker` container and open its **Logs** (or
**Log**). Near the end is a line like `setup code: a1b2-c3d4`. The code is new every time PlaylistMaker
starts.

If you would rather use a terminal: connect to the NAS over SSH and run `docker logs playlistmaker` (some NAS
systems need `sudo` in front).

## Open the setup page

Go to `http://<your NAS address>:9718`, enter the code and fill in the page
([shown here with pictures](setup-page.md)). For Navidrome's address, give the address you use in a browser,
such as `http://192.0.2.10:4533`, not `localhost`.

The page is reachable from your whole home network, and the password you choose there protects it.

If the page says it can't write to its playlists folder, the `user:` line doesn't match the folder yet:
[Troubleshooting](troubleshooting.md#playlistmaker-cant-write-to-its-playlists-folder).

## Try it

Press **New playlist**, click the example **Recently added** and press **Create playlist**. The playlist
appears on the page at once, and in Navidrome after its next scan. In Navidrome, an admin can start a scan
from the activity icon at the top right. Then see [Using each feature](features.md).

## Updating

When a new version is out, PlaylistMaker's page shows a banner, and its **Updates** page has the release
notes and these same steps.

In the same app, download the newest `ghcr.io/plainthreatlabs/playlistmaker:latest` image and recreate the
container. In Portainer: open the stack, **Editor**, **Update the stack**, with **Re-pull image and
redeploy** turned on. The other apps have a similar action on the project or app. Your answers are in the
data volume (its name ends in `playlistmaker-data`) and your playlists in your playlists folder; both are kept.
