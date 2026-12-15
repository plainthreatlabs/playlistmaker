# Install on Windows or Mac (Docker Desktop)

Read [Before you start](before-you-start.md) first. This takes about ten minutes.

This guide is for a computer that holds your music: PlaylistMaker writes into Navidrome's playlists folder,
so it has to run where that folder is. If your music is on a NAS, follow the [NAS guide](install-nas.md)
instead.

## 1. Install Docker Desktop

Download it from [docker.com](https://www.docker.com/products/docker-desktop/) and install it:

- **Windows:** run the installer, accept the offer to use WSL 2, then start Docker Desktop.
- **Mac:** pick the download for your Mac's chip (Apple or Intel; **About This Mac** in the Apple menu shows
  which), open the downloaded file, drag **Docker** into **Applications**, then open Docker from Applications.

The first time it starts, accept the terms. A Mac then offers the recommended settings: choose them and enter
your Mac's password. You can skip signing in to a Docker account. Wait until Docker Desktop says the engine
is running.

PlaylistMaker only has to run while you use its page; Navidrome keeps the playlists up to date by itself. To
have it there whenever the computer is on, turn on **Start Docker Desktop when you sign in** in Docker
Desktop's settings.

## 2. Make a folder for PlaylistMaker

Make a folder named `playlistmaker`, for example in Documents.

Open a terminal in that folder:

- **Windows:** open the folder in File Explorer, click the address bar, type `powershell` and press Enter.
- **Mac:** open Terminal, type `cd ` (with the space), drag the folder onto the window and press Return.

Then download PlaylistMaker's Compose file into it, already named `compose.yaml`
([this file](../compose.example.yaml), if you want to read it first). On Windows:

```
curl.exe -fsSLo compose.yaml https://raw.githubusercontent.com/plainthreatlabs/playlistmaker/main/compose.example.yaml
```

On a Mac:

```
curl -fsSLo compose.yaml https://raw.githubusercontent.com/plainthreatlabs/playlistmaker/main/compose.example.yaml
```

The command prints nothing when it works.

Open `compose.yaml` in a text editor (Notepad, TextEdit) and change `/path/to/music/Playlists` to your
playlists folder, keeping `:/playlists` after it:

- **Windows:** with forward slashes, for example `- C:/Users/me/Music/Playlists:/playlists`.
- **Mac:** for example `- /Users/me/Music/Playlists:/playlists`.

Docker Desktop lets the container write to folders on your computer, so there are no permissions to set.

## 3. Start PlaylistMaker

In the same terminal, run:

```
docker compose up -d
```

The first start downloads PlaylistMaker, which takes a minute.

## 4. Get the setup code

In the same terminal window, run:

```
docker logs playlistmaker
```

Near the end is a line like `setup code: a1b2-c3d4`. The code is new every time PlaylistMaker starts.

Without a terminal: in Docker Desktop, open **Containers**, click **playlistmaker** and look at the **Logs**
tab.

## 5. Open the setup page

Go to <http://localhost:9718> in a browser on the same computer, enter the code and fill in the page
([shown here with pictures](setup-page.md)).

For Navidrome's address, use this computer's network address, such as `http://192.0.2.10:4533`, even if
Navidrome runs on this same computer: inside the container `localhost` is the container itself. Windows shows
the address under **Settings**, **Network & internet**, **Properties**; a Mac under **System Settings**,
**Network**, **Details**. (`http://host.docker.internal:4533` also reaches Navidrome on this computer, but
the page's link to Navidrome may not open with it.)

When you press **Save and start**, your browser asks for the login you chose.

## 6. Try it

Press **New playlist**, click the example **Recently added** and press **Create playlist**. The playlist
appears on the page at once, and in Navidrome after its next scan. In Navidrome, an admin can start a scan
from the activity icon at the top right.

Then see [Using each feature](features.md).

## Updating

When a new version is out, PlaylistMaker's page shows a banner, and its **Updates** page has the release
notes and these same steps.

Open a terminal in the `playlistmaker` folder as in step 2, then:

```
docker compose pull
docker compose up -d
```

Your answers are in the data volume (`playlistmaker-data` in the Compose file) and your playlists in your
playlists folder; both are kept.
