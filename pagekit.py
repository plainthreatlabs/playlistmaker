"""Shared pieces for the web page: the look, the page shell, the request handler, the setup code and password
helpers (standard library only).

    import pagekit as pk
    pk.start_server(9718, MyHandler)                       # MyHandler subclasses pk.PageHandler
    self.reply(200, pk.page("Playlists", body, sub="..."), pk.HTML)
"""
import hashlib
import hmac
import json
import os
import re
import secrets
import sys
import threading
import time
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# The look: a page's top is a dark front panel holding the title, the menu and any figures (shown as status
# lights); the rest is a cool steel-grey sheet. The fonts are ones devices already have, so nothing is downloaded:
# LABEL is a DIN-style face for headings and figures, FONT a readable face for the text.
FONT = "Seravek,'Gill Sans Nova',Ubuntu,Calibri,'DejaVu Sans','Segoe UI',Roboto,sans-serif"
LABEL = ("Bahnschrift,'DIN Alternate','DIN 2014','Barlow Semi Condensed','Roboto Condensed',sans-serif-condensed,"
         "'Arial Narrow',sans-serif")   # single quotes inside: both go into style="..." attributes
GREEN, RED, BLUE, AMBER, GREY, INK = "#1b7342", "#bf3a1f", "#1a5dc4", "#9c5a00", "#5a646e", "#1f262d"
MUTED = "#5a646e"
LINE = "#cbd2d8"
PANEL, PLATE = "#e8ebed", "#1a2026"   # page background; the panel at the top
HTML = "text/html; charset=utf-8"



def esc(s):
    return escape(str(s if s is not None else ""))


# ---------------------------------------------------------------- building blocks

def _dot(colour, size=8):
    return (f'<span style="display:inline-block;width:{size}px;height:{size}px;border-radius:50%;background:{colour};'
            f'margin-right:7px;vertical-align:1px"></span>')


def section(title, colour=INK, n=None, anchor=""):
    """A section heading, optionally with a count. A colour other than the default adds a small status dot."""
    dot = _dot(colour) if colour != INK else ""
    extra = f' <span style="color:{MUTED};font-weight:400">{n}</span>' if n is not None else ""
    ident = f' id="{anchor}"' if anchor else ""
    return (f'<h2{ident} style="scroll-margin-top:12px;font-family:{LABEL};font-size:18px;font-weight:600;margin:32px 0 10px;color:{INK};line-height:1.3">'
            f'{dot}{title}{extra}</h2>')


def note(text, colour=MUTED):
    return f'<div style="color:{colour};font-size:13px;margin-top:8px;line-height:1.5">{text}</div>'


def banner(text, kind="warn"):
    """A highlighted notice: kind 'warn' (amber: needs action soon), 'error' (red), 'ok' (green) or 'info' (grey:
    a lasting state such as a preview mode, which isn't a problem and so shouldn't look like one)."""
    style = {"warn": "background:#fbf3e2;border:1px solid #ecd9ad;",
             "info": f"background:#e3e7ea;border:1px solid {LINE};",
             "ok": "background:#eaf4ea;border:1px solid #c3dfc6;"}.get(kind, "background:#fbeae6;border:1px solid #efc3b9;")
    return f'<div style="{style}padding:10px 14px;border-radius:6px;margin:12px 0;line-height:1.5">{text}</div>'


def empty(text):
    """The line shown when a list has nothing in it."""
    return f'<div style="color:{MUTED};padding:4px 0 8px">{text}</div>'


def footer(text):
    return (f'<div style="color:{MUTED};font-size:13.5px;margin-top:36px;border-top:1px solid {LINE};padding-top:12px;'
            f'line-height:1.5">{text}</div>')


def card(title, sub="", facts=(), body="", action="", check="", badges="", href=""):
    """One item on a page: a row in a list (the standard for lists of things; use it instead of a table).
    title/sub: bold name and small grey line under it. badges: HTML shown under the title.
    facts: [(label, html, kind)] shown side by side (stacked on a phone); kind "new" makes the value green.
    body: HTML under the facts (reasons, notes, links). action: HTML for the buttons at the bottom
    (full width on a phone). check: a checkbox's HTML, shown left of the title. href: makes the title a link."""
    t = f'<a href="{esc(href)}">{title}</a>' if href else title
    out = (f'<div class="card"><div class="chead">{check}<div><div class="ctitle">{t}</div>'
           + (f'<div class="cgroup">{sub}</div>' if sub else "")
           + (f'<div class="cbadges">{badges}</div>' if badges else "") + '</div></div>')
    if facts:
        out += '<div class="facts">' + "".join(
            f'<div><span class="lab">{esc(lab)}</span><span class="val{" " + k if k else ""}">{val}</span></div>'
            for lab, val, k in facts) + '</div>'
    if body:
        out += f'<div class="cnotes">{body}</div>'
    if action:
        out += f'<div class="cact">{action}</div>'
    return out + '</div>'


def cards(items):
    """Wrap card(...) strings in the one bordered list that holds them."""
    return '<div class="cards">' + "".join(items) + "</div>"


def nav(items, current="", label="Pages", kind="page"):
    """The menu row between an app's pages, under the title: items [(href, text)]. The item whose href is
    `current` is marked as the one shown (kind "step" for the steps of a setup)."""
    return f'<nav class="nav" aria-label="{esc(label)}">' + "".join(
        f'<a href="{esc(href)}"' + (f' aria-current="{kind}"' if href == current else "") + f">{esc(text)}</a>"
        for href, text in items) + "</nav>"


def hint(text, more="", more_label="More about this"):
    """A field's help: one short line, and the rest folded away under `more_label` so the form stays short."""
    out = f'<div class="hint">{text}</div>'
    return out + (f'<details class="hint"><summary>{esc(more_label)}</summary>{more}</details>' if more else "")


def setup_code_hint(app, container, what="setup"):
    """Where the setup code (or another code from the log: `what`) is: the same words in every app."""
    return hint(f"It is in {esc(app)}'s log, on a line that starts with <code>{esc(what)} code:</code>. A new one is made "
                f"each time {esc(app)} starts.",
                f"In Docker Desktop: <b>Containers</b>, <b>{esc(container)}</b>, <b>Logs</b>. On a NAS: the container's "
                f"log in its container app. In a terminal: <code>docker logs {esc(container)}</code>.",
                "Where to find the log")


# ---------------------------------------------------------------- web page

PAGE_CSS = f"""
*{{box-sizing:border-box}}
body{{font-family:{FONT};color:{INK};background:{PANEL};margin:0;font-size:15.5px;line-height:1.55;
  -webkit-text-size-adjust:100%;font-variant-numeric:tabular-nums}}
main{{max-width:900px;margin:0 auto;padding:28px 28px 56px}}
.plate{{background:{PLATE};color:#e9edf0;border-bottom:3px solid #0e1216}}
.plate .in{{max-width:900px;margin:0 auto;padding:28px 28px 22px}}
.head{{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:flex-start;gap:12px 24px}}
.head form{{margin:0}}
h1{{margin:0;font-family:{LABEL};font-size:24px;font-weight:600;line-height:1.15}}
.sub{{color:#9aa6b1;font-size:14px;margin-top:3px}}.plate a{{color:#e9edf0}}
.plate button,.plate a.btn{{background:transparent;color:#e9edf0;border-color:#4a5560}}
.plate button:not([class]):hover,.plate a.btn:hover{{background:#27303a}}
.plate button.primary{{background:#e9edf0;color:{PLATE};border-color:#e9edf0}}.plate button.primary:hover{{background:#fff}}
.plate :focus-visible{{outline-color:#9cc0ff!important}}
.plate table.tiles,.plate table.tiles tbody{{display:block;background:transparent!important;border:0!important;margin:20px 0 0!important}}
.plate table.tiles tr{{display:flex;flex-wrap:wrap;gap:10px}}
.plate table.tiles td{{display:block;flex:1 1 120px;width:auto!important;background:#11161b;border:1px solid #2c353e!important;border-radius:4px}}
.plate table.tiles td>*{{display:flex!important;flex-direction:column-reverse;position:relative;padding:10px 12px 10px 34px!important}}
.plate table.tiles td>*::before{{content:"";position:absolute;left:13px;top:calc(50% - 6px);width:11px;height:11px;border-radius:50%;
  background:var(--c);box-shadow:0 0 0 2px #0b0f12,0 0 12px 2px var(--c)}}
.plate table.tiles td[data-off]>*::before{{background:#3a444e;box-shadow:0 0 0 2px #0b0f12}}
.plate table.tiles td[data-alert]>*::before{{animation:blink 1.1s ease-in-out 3}}
.plate table.tiles td>* div{{color:#9aa6b1!important;font-size:13px!important;margin:0!important}}
.plate table.tiles td>* div:last-child{{color:#e9edf0!important;font-family:{LABEL};font-size:24px!important;line-height:1.1!important}}
@keyframes blink{{50%{{opacity:.25;box-shadow:0 0 0 2px #0b0f12}}}}
a{{color:{BLUE};text-underline-offset:2px}}
h2,h3{{text-wrap:balance}}
code{{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:.88em;background:#e1e5e8;
  border-radius:3px;padding:1px 5px}}
pre{{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:12.5px}}
table{{border-collapse:collapse;width:100%;margin:4px 0 18px}}
main table.tiles{{background:#fff!important;border:0!important;border-radius:6px!important}}
main table.tiles td>* div:last-child{{font-family:{LABEL}}}
th{{text-align:left;font-size:12px;font-weight:600;color:{MUTED};padding:6px 10px;border-bottom:1px solid {LINE}}}
table:not(.tiles) td{{text-align:left;padding:10px;border-bottom:1px solid #e3e7ea;vertical-align:top;
  overflow-wrap:anywhere}}
table:not(.tiles) tr:last-child td{{border-bottom:0}}
td.c{{width:32px}}
button{{font:inherit;font-size:14.5px;font-weight:600;border-radius:4px;padding:8px 14px;cursor:pointer;
  border:1px solid {LINE};background:#fff;color:{INK}}}
button:not([class]):hover{{border-color:{MUTED}}}
button.primary{{background:{INK};color:#fff;border-color:{INK}}}button.primary:hover{{background:#36404a}}
button:focus-visible,a:focus-visible,summary:focus-visible{{outline:3px solid {BLUE};outline-offset:2px}}
input[type=checkbox]{{width:18px;height:18px;margin:2px 0 0;accent-color:{INK}}}
summary{{cursor:pointer;color:{MUTED};font-weight:500}}details{{margin:10px 0}}
ul,ol{{padding-left:20px}}
.small{{font-size:13px;color:{MUTED}}}
.cards{{background:#fff;border-radius:6px;margin:0 0 20px;overflow:hidden}}
.card{{padding:14px 18px 14px 20px;border-top:1px solid #e3e7ea}}.card:first-child{{border-top:0}}
.chead{{display:flex;gap:12px;align-items:flex-start}}
.chead input[type=checkbox]{{width:22px;height:22px;margin:1px 0 0;flex:none}}
.ctitle{{font-size:16.5px;font-weight:600;line-height:1.3;overflow-wrap:anywhere}}
.ctitle a{{color:{INK};text-decoration:none}}.ctitle a:hover{{text-decoration:underline}}
.cgroup{{font-size:14px;color:{MUTED};margin-top:1px}}
.cbadges{{margin-top:4px}}
.facts{{display:flex;flex-wrap:wrap;gap:6px 32px;margin:10px 0 0}}
.facts>div{{min-width:0}}
.facts .lab{{display:block;font-size:13px;color:{MUTED}}}
.facts .val{{display:block;font-size:15px;overflow-wrap:anywhere}}
.facts .val.new{{color:{GREEN};font-weight:600}}
.cnotes{{margin-top:10px;font-size:15px;line-height:1.55;max-width:70ch}}
.cnote{{font-size:14px;color:#454e57;margin-top:4px}}
.chg{{display:inline-block;margin-top:8px;font-size:14px}}
.cact{{margin-top:12px;display:flex;gap:8px;flex-wrap:wrap}}.cact form{{margin:0}}
.cact button{{padding:9px 16px}}
.bar{{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:12px 0 20px}}
.bar button{{padding:10px 18px;font-size:15px}}
.nav{{display:flex;flex-wrap:wrap;gap:4px;margin:0 0 20px}}
.nav a{{padding:6px 12px;border-radius:4px;color:{INK};text-decoration:none;font-size:14.5px;font-weight:500}}
.nav a:hover{{background:#dde2e6}}.nav a[aria-current]{{background:{INK};color:#fff}}
.plate .nav{{margin:20px 0 0}}.plate .nav+.nav{{margin-top:8px}}
.plate .nav a{{color:#c5ced6}}.plate .nav a:hover{{background:#27303a;color:#fff}}
.plate .nav a[aria-current]{{background:#e9edf0;color:{PLATE};font-weight:600}}
.hint{{color:{MUTED};font-size:13px;line-height:1.5;max-width:70ch;margin-top:4px}}
details.hint{{margin:2px 0 0}}details.hint summary{{font-size:13px}}details.hint[open] summary{{margin-bottom:2px}}
.flabel,legend{{display:block;font-weight:600;font-size:13.5px;color:{INK};padding:0;margin:14px 0 4px}}
.flabel .n,legend .n{{color:{MUTED};font-weight:400}}
fieldset{{border:0;padding:0;margin:0;min-width:0}}
input:not([type]),input[type=text],input[type=password],input[type=number],input[type=date],input[type=url],
input[type=email],textarea,select{{font:inherit;padding:8px 10px;border:1px solid {LINE};border-radius:4px;
  background:#fff;color:{INK};max-width:100%}}
input[type=radio]{{width:18px;height:18px;margin:2px 0 0;accent-color:{INK}}}
input:focus-visible,select:focus-visible,textarea:focus-visible{{outline:3px solid {BLUE};outline-offset:2px}}
a.btn{{display:inline-block;font-size:14.5px;font-weight:600;border-radius:4px;border:1px solid {LINE};background:#fff;
  color:{INK};text-decoration:none;padding:8px 14px;line-height:1.4}}a.btn:hover{{border-color:{MUTED}}}
button.danger{{color:{RED}}}button.danger:hover{{background:#fbeae6}}
@media (max-width:640px){{
  main{{padding:20px 16px 40px}}
  .plate .in{{padding:20px 16px 18px}}
  h1{{font-size:21px}}
  .plate table.tiles td{{flex-basis:40%}}
  .cards{{border-radius:0;margin-left:-16px;margin-right:-16px}}
  .card{{padding:14px 16px 14px 18px}}
  .facts{{flex-direction:column;gap:6px}}
  .cact,.cact form{{width:100%}}.cact button{{width:100%;padding:12px 16px}}
  .bar{{flex-direction:column;align-items:stretch}}.bar button{{width:100%;padding:12px 16px}}
  main table.tiles,main table.tiles tbody{{display:block}}
  main table.tiles tr{{display:flex;flex-wrap:wrap}}
  main table.tiles td{{flex:1 1 45%;border-left:0!important;border-top:1px solid {LINE}}}
  main table.tiles td:nth-child(-n+2){{border-top:0}}
  main table.tiles td:nth-child(even){{border-left:1px solid {LINE}!important}}
  table.stack thead{{display:none}}
  table.stack,table.stack tbody,table.stack tr,table.stack td{{display:block;width:auto!important}}
  table.stack tr{{position:relative;padding:12px 0;border-bottom:1px solid {LINE}}}
  table.stack tr:last-child{{border-bottom:0}}
  table.stack td{{border:0!important;padding:2px 0!important}}
  table.stack td[data-label]::before{{content:attr(data-label);display:block;font-size:12px;
    color:{MUTED};margin-top:8px}}
  table.stack td.c{{position:absolute;left:0;top:12px}}
  table.stack td.c~td{{padding-left:30px!important}}
}}
@media (prefers-reduced-motion:reduce){{.plate table.tiles td>*::before{{animation:none!important}}}}
"""


# a page that reloads itself would blink on every reload; !important beats the more specific td[data-alert] rule
NO_BLINK = ".plate table.tiles td>*::before{animation:none!important}"


def page(title, body, sub="", action="", css="", js="", refresh=None, width=900):
    """A full page. The top panel holds the title and subtitle, `action` (e.g. a button) on the right, and what
    the body opens with: the menu (pk.nav) and then the figures (pk.tiles), which show there as status lights."""
    navs, lights = "", ""
    while m := re.match(r'\s*(<nav class="nav[ "].*?</nav>|<table class="tiles".*?</table>)', body, re.S):
        if m.group(1).startswith("<nav"):
            navs += m.group(1)
        elif not lights:
            lights = m.group(1)
        else:
            break
        body = body[m.end():]
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            + (f'<meta http-equiv="refresh" content="{refresh}">' if refresh else "")
            + f'<title>{esc(title)}</title><style>{PAGE_CSS}main,.plate .in{{max-width:{width}px}}{NO_BLINK if refresh else ""}{css}</style></head><body>'
            f'<header class="plate"><div class="in"><div class="head"><div><h1>{esc(title)}</h1><div class="sub">{sub}</div></div>'
            f'{action}</div>{lights}{navs}</div></header><main>'
            f'{body}</main>' + (f'<script>{js}</script>' if js else "") + '</body></html>')


# Sent with every reply: no other site may show a page in a frame (a hidden frame is how a click gets stolen),
# and a browser may not guess a reply's type. A handler's own header of the same name wins.
SECURITY_HEADERS = {"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
                    "Content-Security-Policy": "frame-ancestors 'none'", "Referrer-Policy": "same-origin"}


class PageHandler(BaseHTTPRequestHandler):
    """Base for a page's handler: reply() helper, quiet logging, and GET /health for a health check.
    Subclasses implement get(path) and, if needed, do_POST."""

    def log_message(self, *a):
        pass

    def reply(self, code, body, ctype="text/plain; charset=utf-8", headers=()):
        data = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        for k, v in {**SECURITY_HEADERS, **dict(headers)}.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/health":
            return self.reply(200, "ok")
        try:
            if self.get(path) is False:
                self.reply(404, "not found")
        except Exception as e:      # the reason goes to the log, not to whoever asked for the page
            print(f"page failed: {path[:200]!r}: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
            self.reply(500, "The page failed. The reason is in the container's log.")

    def get(self, path):
        return False


# The setup page standard: an app starts without a .env, prints a one-time code to its log, and its setup page
# (open only with that code) saves the answers to a settings file in its data folder. These are the shared parts.

def new_code():
    """A one-time setup code like 'a1b2-c3d4'. Print it to the log, never to a page."""
    c = secrets.token_hex(4)
    return c[:4] + "-" + c[4:]


_code_lock = threading.Lock()
_code_queue = threading.BoundedSemaphore(8)


def _bare(code):
    return re.sub(r"[\s-]", "", code or "").lower()


def code_ok(given, code, wait=2.0):
    """True when `given` is `code` (spaces, dashes and case ignored). Codes are checked one at a time and a wrong
    one holds the lock for `wait` seconds, so sending guesses in parallel doesn't make them faster. Past 8 waiting,
    a guess is refused unchecked, so a flood can't pile up threads."""
    if not _code_queue.acquire(blocking=False):
        return False
    try:
        with _code_lock:
            if code and hmac.compare_digest(_bare(given).encode(), _bare(code).encode()):
                return True
            time.sleep(wait)
            return False
    finally:
        _code_queue.release()


def hash_password(password, iterations=200_000):
    """A salted PBKDF2 hash to save in place of a page password."""
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, iterations)
    return f"pbkdf2_sha256${iterations}${salt.hex()}${dk.hex()}"


def password_ok(password, stored):
    """True when `password` matches a hash_password() result. False for anything malformed."""
    try:
        algo, n, salt, want = stored.split("$")
        n, salt = int(n), bytes.fromhex(salt)
    except (AttributeError, ValueError):
        return False
    if algo != "pbkdf2_sha256" or not 1000 <= n <= 5_000_000:
        return False
    return hmac.compare_digest(hashlib.pbkdf2_hmac("sha256", password.encode(), salt, n).hex(), want)


def load_settings(path):
    """The settings saved at `path`; {} when there are none yet. Raises OSError or ValueError when the file is
    there but can't be read, so a broken file is never mistaken for a first start."""
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        return {}
    if not isinstance(data, dict):
        raise ValueError("not a JSON object")
    return data


def save_settings(path, values):
    """Write the settings readable by this user only, all at once (a crash leaves the old file, never half a one)."""
    tmp = path + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(values, fh, indent=2)
    os.chmod(tmp, 0o600)        # O_CREAT's mode doesn't apply to a .tmp left by an earlier crash
    os.replace(tmp, path)


def can_write(folder):
    """True when settings can be saved in `folder` (False for a missing folder or a read-only mount)."""
    return os.path.isdir(folder) and os.access(folder, os.W_OK)


def start_server(port, handler):
    srv = ThreadingHTTPServer(("0.0.0.0", port), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv
