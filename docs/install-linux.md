# Install on Linux with Docker Compose

Read [Before you start](before-you-start.md) first. You need Docker with the Compose plugin
(`docker compose version`), on the machine that holds Navidrome's playlists folder. If `docker` answers
"permission denied", put `sudo` in front of each `docker` command. To change a file, open it with
`nano compose.yaml` (Ctrl-O saves, Ctrl-X leaves).

## 1. Make a folder and get the Compose file

```sh
mkdir playlistmaker && cd playlistmaker
curl -fsSLo compose.yaml https://raw.githubusercontent.com/plainthreatlabs/playlistmaker/main/compose.example.yaml
```

Open `compose.yaml` and change `/path/to/music/Playlists` to your playlists folder, keeping `:/playlists`
after it.

PlaylistMaker runs as user 911 inside the container, and it has to be able to write to that folder. Either
give the folder to that user:

```sh
sudo chown 911 /path/to/music/Playlists
```

or remove the `#` in front of `user:` in `compose.yaml` and put the folder owner's ids there. This shows
them:

```sh
stat -c '%u:%g' /path/to/music/Playlists
```

Navidrome only reads the files; PlaylistMaker writes them readable by everyone.

## 2. Start it and get the setup code

```sh
docker compose up -d
docker logs playlistmaker
```

Run both on the machine where Docker runs (a terminal on it, or over SSH), the first one inside the
`playlistmaker` folder from step 1: `docker compose` commands only work in the folder that holds
`compose.yaml`.

Near the end of the log is a line like `setup code: a1b2-c3d4`. The code is new at every start.

## 3. Open the setup page

On the Docker host itself, open <http://localhost:9718>.

The example Compose file publishes the page on `127.0.0.1` only. If the host has no browser, either tunnel
the port from your own computer (`ssh -L 9718:127.0.0.1:9718 that-machine`, then open
<http://localhost:9718>), or change the `ports` line to `"9718:9718"` and open
`http://<the host's address>:9718` (see [Opening the page to other devices](../README.md#opening-the-page-to-other-devices)).

Enter the code and fill in the page ([shown here with pictures](setup-page.md)). For Navidrome's address,
use its address on your network: inside the container, `localhost` is the container itself. When you press
**Save and start**, your browser asks for the login you chose.

## 4. Try it

Press **New playlist**, click the example **Recently added** and press **Create playlist**. The file appears
in your playlists folder at once, and the playlist in Navidrome after its next scan. In Navidrome, an admin
can start a scan from the activity icon at the top right. Then see [Using each feature](features.md).

If the page says it can't write to its playlists folder, step 1's owner is not right yet:
[Troubleshooting](troubleshooting.md#playlistmaker-cant-write-to-its-playlists-folder).

## One command, no Compose file

```sh
docker run -d --name playlistmaker --restart unless-stopped \
  -p 127.0.0.1:9718:9718 -v /path/to/music/Playlists:/playlists -v playlistmaker-data:/data \
  --read-only --cap-drop ALL --security-opt no-new-privileges --memory 128m \
  ghcr.io/plainthreatlabs/playlistmaker:latest
docker logs playlistmaker
```

Add `--user <uid>:<gid>` before the image name if the folder belongs to someone else than user 911.

## Updating

When a new version is out, PlaylistMaker's page shows a banner, and its **Updates** page has the release
notes and these same steps.

```sh
docker compose pull && docker compose up -d
```

Your answers are in the data volume (`playlistmaker-data` in the Compose file) and are kept.

With the one-command install instead, pull the new image, remove the container and run the same
`docker run` command again (the data volume keeps your answers):

```sh
docker pull ghcr.io/plainthreatlabs/playlistmaker:latest
docker rm -f playlistmaker
```

then the `docker run` line from above.
