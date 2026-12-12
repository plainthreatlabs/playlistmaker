# Install on Unraid

Read [Before you start](before-you-start.md) first.

PlaylistMaker is not in Community Applications yet, so add its template by hand. It takes one command.

## 1. Add the template

Open the Unraid terminal (the `>_` icon at the top right) and run:

```sh
wget -O /boot/config/plugins/dockerMan/templates-user/my-playlistmaker.xml https://raw.githubusercontent.com/plainthreatlabs/playlistmaker/main/unraid/playlistmaker.xml
```

## 2. Create the container

1. Go to the **Docker** tab and click **Add Container**.
2. In the **Template** list at the top, choose **playlistmaker**.
3. Set **Playlists folder** to Navidrome's playlists folder, for example `/mnt/user/music/Playlists`.
4. Set **Time zone** to yours, for example `Europe/London`. Leave the rest as it is.
5. Click **Apply**. Unraid downloads PlaylistMaker and starts it.

PlaylistMaker runs as Unraid's usual `nobody` user (99:100), which can write to your shares.

## 3. Get the setup code

On the **Docker** tab, click PlaylistMaker's icon and choose **Logs**. Near the end is a line like
`setup code: a1b2-c3d4`. The code is new every time PlaylistMaker starts.

Or in the Unraid terminal: `docker logs playlistmaker`.

## 4. Open the setup page

Click PlaylistMaker's icon and choose **WebUI** (or open `http://<your Unraid address>:9718`), enter the code
and fill in the page ([shown here with pictures](setup-page.md)). For Navidrome's address, give the address
you use in a browser, such as `http://192.0.2.10:4533`, not `localhost`.

The page is reachable from your whole home network, and the password you choose there protects it.

## 5. Try it

Press **New playlist**, click the example **Recently added** and press **Create playlist**. The playlist
appears on the page at once, and in Navidrome after its next scan. In Navidrome, an admin can start a scan
from the activity icon at the top right. Then see [Using each feature](features.md).

## Updating

When a new version is out, PlaylistMaker's page shows a banner, and its **Updates** page has the release
notes and these same steps.

On the **Docker** tab click **Check for Updates** at the bottom. When PlaylistMaker shows **apply update**,
click it. Your answers and playlists are kept.

## Where things are kept

The setup page's answers are in `/mnt/user/appdata/playlistmaker`, and the playlists in the folder you chose.

If the setup page says it can't save settings, or the page says it can't write to its playlists folder, run
this in the Unraid terminal with your folder, then reload the page:

```sh
chown -R 99:100 /mnt/user/appdata/playlistmaker /mnt/user/music/Playlists
```
