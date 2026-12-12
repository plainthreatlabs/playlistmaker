# Security

PlaylistMaker's page writes and deletes playlist files, and it can hold the login of a Navidrome admin account.

## Reporting a problem

Please report a vulnerability privately with GitHub's **Report a vulnerability** button on this repository's
Security tab, not in a public issue. You should get a reply within a week.

## Running it safely

- Finish the setup page soon after the first start. Until then the page answers only the setup page, and
  saving it needs the setup code from the container log.
- Choose a long page password. If you use a `.env` file, keep it out of version control and readable only by
  you (`chmod 600`).
- Do not expose the page to the internet. The login is HTTP Basic, so put the page behind HTTPS if anyone else
  is on your network.
- Leave the Navidrome account out, or give PlaylistMaker a Navidrome admin account of its own that nothing else uses.
- Mount only the playlists folder, never the whole music library.

## How the code is checked

Every push and pull request runs these checks in GitHub Actions (`.github/workflows/ci.yml`). All but the
tests and the first-start check also run on the developer's machine before each commit.

| Check | What it looks for |
|---|---|
| Tests | The unit tests and the demo, run inside the built image |
| First start | The image, started with no settings, sends the page to the setup page and logs a setup code; a new data volume is writable when the container runs as another user |
| Ruff | Syntax errors, undefined names, errors caught and dropped, and risky calls: shell commands, `eval`/`exec`, SQL built from strings, TLS checks switched off, unsafe XML, YAML or pickle; also wasted work, such as a list built only to take its first element (rules in `ruff.toml`) |
| ShellCheck | Mistakes in the shell script that reads the release notes (`.github/release-notes.sh`) |
| Gitleaks | Keys, tokens and passwords, in the whole history |
| Timeouts | A network call without a timeout |
| Compose | The example Compose file losing `no-new-privileges`, `cap_drop` or its memory limit, or an unpinned image (reviewed exceptions, with reasons, in `.composecheck`) |

A release image is published only after the tests pass on the tagged commit, and only when `CHANGELOG.md` has notes
for that version (`.github/workflows/release.yml`). The release page is then made from those notes.

## What is built in

- The container runs as a non-root user (uid 911). The example Compose file drops all capabilities, sets
  `no-new-privileges`, makes the root filesystem read-only, sets a memory limit and publishes the page on
  localhost only.
- Every request that changes something (save, delete, preview) needs the login and a POST from the page's
  own address; a request from another site is refused. Song titles and other text from Navidrome are escaped
  before they are shown.
- A wrong page login is written to the container log (`docker logs playlistmaker`) with the address it came
  from, never with what was typed, and waits 2 seconds, and new logins are checked one at a time, so
  the password can't be guessed quickly, even in parallel. A login that has worked once isn't held up.
  When more than eight new logins wait at once, the rest are refused unchecked and counted in one log line
  a minute, so a flood can't fill the log.
- The setup page is the one page open without a login, and only until setup is done. Saving it needs a
  one-time code that is printed to the container log and is new at each start; a wrong code is written to the
  log and waits 2 seconds, one attempt at a time. It contacts the Navidrome address it is given only after
  the code is right.
- Settings from the setup page are kept in `/data/settings.json`, readable by PlaylistMaker's user only. `/data`
  itself is open to any user inside the container, like `/tmp`, so that `user:` can be changed to the playlists
  folder's owner. The
  page password is kept as a salted PBKDF2 hash. The Navidrome account's password is kept as it is, because
  PlaylistMaker signs in to Navidrome with it. No page ever shows a saved password: the settings page leaves
  password boxes empty, and an empty box keeps the saved one. If the file can't be read, the page shuts
  (503) rather than open the setup page again.
- Preview creates and deletes one private playlist in Navidrome per button press, under a fixed name, with
  PlaylistMaker's Navidrome account. It writes nothing to the playlists folder.
- The base image and the GitHub Actions are pinned to exact versions. The program uses Python's standard
  library only.

## What is not covered

PlaylistMaker is a small project and has had no outside security audit. The published image is not scanned
for known vulnerabilities in its packages. Without HTTPS in front of the page, the login crosses the network
in a form anyone watching the traffic can read.
