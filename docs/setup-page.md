# The setup page

The setup page opens the first time PlaylistMaker starts. It is one page with four parts: the setup code, the login for this page, Navidrome's address and an optional Navidrome account. When you press
**Save and start** it checks your answers, tells you what is wrong if a check fails, and saves nothing until
they all pass.

The pictures show made-up addresses. Yours will be the address of your own Navidrome.

<img src="images/setup.png" width="560" alt="The setup page: a setup code box, the page login's user name and password, Navidrome's address, and an optional Navidrome account">

## The setup code

Type the code from PlaylistMaker's log (a line like `setup code: a1b2-c3d4`). Your install guide says where
the log is; on any install, `docker logs playlistmaker` in a terminal on the machine where Docker runs shows
it. The code is new every time PlaylistMaker starts. A wrong code saves nothing, and each wrong try waits a
couple of seconds. After a wrong code, type the passwords again; the other boxes keep what you typed.

## Login for this page

A user name and a password of at least 10 characters, typed twice. Your browser asks for this login when you open the page
(most browsers remember it until you close them). PlaylistMaker keeps only a salted hash of the password.

## Navidrome

The address you open Navidrome at, with its port, such as `http://192.0.2.10:4533`. The box starts with
`http://navidrome:4533`, which is right only if Navidrome's container is named `navidrome` on the same Docker
network; otherwise replace it with your own address. PlaylistMaker checks
that Navidrome answers there. The page links to it, and the account below signs in there, so it has to work
from your browser and from inside PlaylistMaker's container: give the network address, not `localhost`.

## A Navidrome account (optional)

A Navidrome admin account of PlaylistMaker's own adds Preview and removes a deleted or renamed playlist in
Navidrome too ([With a Navidrome account](features.md#with-a-navidrome-account)). PlaylistMaker signs in with
it when you save, and refuses an account that isn't an admin. Leave the user name empty for none; you can
add one later.

## After saving

Your browser asks for the login you chose, and the page opens on your playlists. The setup page is gone until
you start over (below): PlaylistMaker doesn't ask for a setup code again, even after a restart.

## Changing an answer later

The page has a **Settings** link under its title. It shows the same boxes with your answers filled in, except
the passwords: a password box left empty keeps the saved password. To remove the Navidrome account, empty its
user name. **Save settings** takes effect at once. If you change the page login, your browser asks for the new one.

<img src="images/settings.png" width="560" alt="The Settings page: the page login's user name, empty password boxes, Navidrome's address and the Navidrome account's user name">

A setting given in a `.env` file shows as "Set in .env" and can only be changed there; see
[Changing a setting](features.md#changing-a-setting).

## Starting over

To start again from the setup page (a forgotten page password, say), delete the saved settings and restart:

```sh
docker exec playlistmaker rm /data/settings.json
docker restart playlistmaker
```

On Unraid, delete `/mnt/user/appdata/playlistmaker/settings.json` instead and restart the container. The log
then shows a new setup code. Your playlist files are not touched.
