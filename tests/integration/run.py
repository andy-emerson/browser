#!/usr/bin/env python3
"""Integration checks for Untitled Browser on Linux.

Runs the real browser under a virtual display (Xvfb) against the test server
in tests/support/server.py, and checks what the server received and what the
browser logged (UB_TEST_LOG). Requires: Xvfb, xdotool, ImageMagick `import`,
dbus-run-session, and the test hosts and certificate set up by
tests/support/setup-linux.sh.

Usage: tests/integration/run.py [scenario ...]   (default: all)
Exits non-zero if any check fails. Screenshots go to $UB_ARTIFACTS
(default /tmp/ub-artifacts).

The browser's test hooks (UB_TEST_SCRIPT, UB_EXIT_AFTER_MS and the rest) are
built only with the Cargo feature `test-hooks`. So the suite first builds the
plain binary and keeps a copy of it (for the `test-hooks` scenario, which
checks that it ignores the hooks), then builds the binary with the feature,
which every scenario runs. It also builds the T1 spike's drag source
(examples/spike_pane_drag.rs), a second program the outside-drops and
page-drops scenarios drag text from. The M5 scenarios (upload, clipboard,
permissions, page-drops) also need xclip.

At launch the browser shows the empty view (D54): nothing is selected and
nothing runs. So a scenario that needs a terminal makes one first, with the
pane's `new` (the step `NEW`), and one that types an address with nothing
selected gets a new page row (UB_START_URL does the same).

Ids: the navigator gives a new page its id before its row, so in a run that
starts with no rows the first New (or typed address) makes page e1 in row
e2, the next page e3 in row e4, and so on. Pane messages name rows by row id
(`select`, `move`, `unpair`, `pair`'s `row`) and pages by page id (`close`,
`pair`'s `page`). The test log's `entry` fields hold page ids.

The test-log events the scenarios read are listed under "M3: test-log
events" below.
"""
import json
import re
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BIN = ROOT / "target" / "debug" / "untitled-browser"
TEST_HOOKS_FEATURE = "test-hooks"
DRAG_SOURCE = ROOT / "target" / "debug" / "examples" / "spike_pane_drag"
CERT_DIR = Path(os.environ.get("UB_TEST_CERTS", "/home/claude/testenv"))
ART = Path(os.environ.get("UB_ARTIFACTS", "/tmp/ub-artifacts"))
DISPLAY = ":99"

WORK = Path(tempfile.mkdtemp(prefix="ub-it-"))
SERVER_LOG = WORK / "server.log"
PLAIN_BIN = WORK / "untitled-browser-plain"
results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail and not ok else ""))


LAST_HOME = {}


def clean_env(extra):
    # A clean environment: no proxy settings or secrets reach the browser.
    home = WORK / f"home-{time.time_ns()}"
    home.mkdir()
    LAST_HOME["path"] = home
    env = {
        "PATH": "/usr/local/bin:/usr/bin:/bin",
        "HOME": str(home),
        "DISPLAY": DISPLAY,
        "XDG_RUNTIME_DIR": str(WORK / "run"),
        "LANG": "C.UTF-8",
        "NO_AT_BRIDGE": "1",
    }
    env.update(extra)
    (WORK / "run").mkdir(mode=0o700, exist_ok=True)
    return env


def server_log():
    if not SERVER_LOG.exists():
        return []
    return [json.loads(l) for l in SERVER_LOG.read_text().splitlines() if l.strip()]


def paths():
    return [e["path"] for e in server_log()]


def reset_server_log():
    SERVER_LOG.write_text("")


class Fields(dict):
    """An event's detail. A field it lacks reads as MISSING rather than
    raising, so an event of another shape fails the checks that read it
    instead of ending the run."""
    def __missing__(self, key):
        return MISSING


MISSING = "<missing>"


def events(log):
    """The events in `log`, a file the browser may still be writing. A last
    line without its newline is one being written: the read is retried a
    few times for it to be finished, and if it still isn't, that line alone
    is left out. Every complete line must be JSON: a bad one still raises."""
    if not log.exists():
        return []
    for attempt in range(5):
        text = log.read_text()
        if not text or text.endswith("\n"):
            break
        time.sleep(0.02)
    lines = text.split("\n")
    if not text.endswith("\n"):
        lines = lines[:-1]  # the unfinished last line
    ev = [json.loads(l) for l in lines if l.strip()]
    for e in ev:
        if isinstance(e.get("detail"), dict):
            e["detail"] = Fields(e["detail"])
    return ev


RETRIES = []


def run_browser(start_url, ms=5000, data_dir=None, extra=None, during=None, cwd=None, _retry=True):
    """Runs the browser to completion and returns its event log path.

    If GTK can't connect to the virtual display at start-up (a flake of the
    test display, before any browser code runs), the run is retried once and
    the retry is reported."""
    log = WORK / f"events-{time.time_ns()}.log"
    env = clean_env({
        "UB_TEST_LOG": str(log),
        "UB_DATA_DIR": str(data_dir or (WORK / f"data-{time.time_ns()}")),
        "UB_EXIT_AFTER_MS": str(ms),
        **({"UB_START_URL": start_url} if start_url else {}),
        **(extra or {}),
    })
    err = WORK / f"stderr-{time.time_ns()}.log"
    proc = subprocess.Popen(["dbus-run-session", "--", str(BIN)], env=env, cwd=cwd or str(WORK),
                            stdout=subprocess.DEVNULL, stderr=open(err, "w"))
    if during:
        during()
    code = proc.wait(timeout=ms / 1000 + 30)
    ev = events(log)
    if code != 0 and _retry and GTK_FLAKE in err.read_text(errors="replace"):
        RETRIES.append(start_url)
        time.sleep(1)
        return run_browser(start_url, ms, data_dir, extra, during, cwd, _retry=False)
    if code != 0 or not any(e["event"] == "content-rules-installed" for e in ev):
        panic = [l for l in err.read_text(errors="replace").splitlines() if "panicked" in l or "RUST_BACKTRACE" in l]
        ART.mkdir(parents=True, exist_ok=True)
        shutil.copy(err, ART / f"crash-{time.time_ns()}.log")
        check(f"browser ran with its content rules ({start_url})", False, f"exit {code} {panic[:2]}")
    return log


def xdo(*args):
    return subprocess.run(["xdotool", *args], env={"DISPLAY": DISPLAY, "PATH": "/usr/bin:/bin"},
                          capture_output=True, text=True).stdout.strip()


def window_id():
    for _ in range(50):
        wid = xdo("search", "--name", "Untitled Browser")
        if wid:
            return wid.split()[0]
        time.sleep(0.1)
    return None


def screenshot(name):
    ART.mkdir(parents=True, exist_ok=True)
    subprocess.run(["import", "-window", "root", str(ART / f"{name}.png")],
                   env={"DISPLAY": DISPLAY, "PATH": "/usr/bin:/bin"}, capture_output=True)


def window_pixels(wid, points):
    """The colours at `points` (window coordinates) as the display shows
    them now: an observation from outside the browser."""
    ART.mkdir(parents=True, exist_ok=True)
    shot = WORK / f"px-{time.time_ns()}.png"
    env = {"DISPLAY": DISPLAY, "PATH": "/usr/bin:/bin"}
    subprocess.run(["import", "-window", str(wid), str(shot)], env=env, capture_output=True)
    fmt = " ".join(f"%[pixel:p{{{x},{y}}}]" for x, y in points)
    out = subprocess.run(["convert", str(shot), "-format", fmt, "info:"], env=env,
                         capture_output=True, text=True).stdout.split()
    return out if len(out) == len(points) else None


# ---------------------------------------------------------------- scenarios

def scenario_public_subresources():
    """D20: what a public HTTPS page may and may not load."""
    reset_server_log()
    run_browser("https://public.test:8443/public-subresources")
    p = paths()
    check("public page loads over HTTPS", "/public-subresources" in p, p)
    check("public page may load HTTPS subresources", "/sub/https-from-public" in p, p)
    check("public page may open a secure WebSocket", "/sub/wss-from-public" in p, p)
    # The last five are not mixed content, so only the browser's rules stop them.
    # (An image URL carrying credentials is not checked: D20's credentials
    # refusal is about navigations, and whether WebKit loads one is its own.)
    for refused in ["/sub/http-from-public", "/sub/local-from-public",
                    "/sub/ws-from-public", "/sub/ws-local-from-public", "/sub/fetch-local-from-public",
                    "/sub/https-local-from-public", "/sub/https-loopback-ip-from-public",
                    "/sub/fetch-https-local-from-public", "/sub/wss-local-from-public"]:
        check(f"refused never reaches the server: {refused}", refused not in p, p)


def scenario_local_app():
    """D20: a local app's requests back to the local machine are allowed."""
    reset_server_log()
    run_browser("http://localhost:8080/local-app")
    p = paths()
    check("local app loads over plain HTTP", "/local-app" in p, p)
    check("local app may load its own HTTP subresources", "/sub/local-own" in p, p)
    check("local app may open a WebSocket to itself", "/sub/ws-local-own" in p, p)
    check("local app may load public HTTPS", "/sub/https-from-local" in p, p)
    # No trusted part is involved, so it is left alone; D9's HTTPS rule is for
    # pages navigated to, not a page's own subresources.
    check("a local app's plain-HTTP subresource to a public site loads", "/sub/http-from-local" in p, p)


def file_page():
    """A page on disk, file:///…/file-page.html. Opened, it shows green and
    reports itself to a public server (/report/file-page-loaded?<its query>),
    so whether it opened is seen from outside; it also asks for three things
    on the local machine (/sub/file-to-local…), which the local-network guard
    must refuse, since a file page counts as public (D20)."""
    f = WORK / "file-page.html"
    f.write_text("""<!doctype html><title>file page</title>
<style>html, body { margin: 0; height: 100%; background: #0f0; }</style>
<script>
const tag = location.search.slice(1) || 'none';
new Image().src = 'https://other.test:8443/report/file-page-loaded?' + tag;
new Image().src = 'http://localhost:8080/sub/file-to-local?' + tag;
new Image().src = 'https://localhost:8443/sub/file-to-local-https?' + tag;
fetch('https://127.0.0.1:8443/sub/file-fetch-local?' + tag).catch(() => {});
</script>""")
    return "file://" + str(f)


def commits(log, pred):
    """The URLs the engine reported committing (page-load, started) that
    match `pred`: what WebKit did, not what the browser decided."""
    return [e["detail"]["url"] for e in events(log)
            if e["event"] == "page-load" and e["detail"]["started"] is True and pred(e["detail"]["url"])]


def app_launch_handler():
    """A stand-in mail app: XDG folders in which `mailto:` opens a script
    that appends the URL to a marker file. Returns (extra env, marker)."""
    base = WORK / f"xdg-{time.time_ns()}"
    (base / "data" / "applications").mkdir(parents=True)
    (base / "config").mkdir()
    marker = base / "launched"
    (base / "data" / "applications" / "ub-test-mail.desktop").write_text(
        "[Desktop Entry]\nType=Application\nName=UB test mail\n"
        f"Exec=sh -c 'echo \"$1\" >> {marker}' sh %u\nMimeType=x-scheme-handler/mailto;\n")
    (base / "config" / "mimeapps.list").write_text(
        "[Default Applications]\nx-scheme-handler/mailto=ub-test-mail.desktop\n")
    return {"XDG_DATA_HOME": str(base / "data"), "XDG_CONFIG_HOME": str(base / "config")}, marker


def scenario_top_level_navigation():
    """D9, D20: navigations a public page starts, judged from outside the
    browser (the server's log, what the engine committed, a stand-in app).
    Each run's /report/nav-ran shows the page's script ran (the control)."""
    import base64
    from urllib.parse import quote
    # If the data: page ever loaded, its image would reach the server.
    data_page = "data:text/html;base64," + base64.b64encode(
        b'<img src="https://other.test:8443/report/data-page-loaded">').decode()
    env, marker = app_launch_handler()
    # Control for the mailto case: the stand-in app really opens mailto: here.
    subprocess.run(["gio", "open", "mailto:control@example.com"], capture_output=True,
                   env={"PATH": "/usr/bin:/bin", "HOME": str(WORK), **env}, timeout=10)
    time.sleep(0.5)
    check("control: the stand-in mail app opens mailto: in this environment (gio open)",
          marker.exists() and "mailto:control@example.com" in marker.read_text(),
          marker.read_text() if marker.exists() else "no marker")
    fpage = file_page() + "?nav"
    cases = [
        # (target, what it proves, expected outcome)
        ("http://public.test:8080/nav-target-http", "plain HTTP to a public site is refused (D9)", "refused"),
        (fpage, "a page can't open a file: URL (left to WebKit, D20)", "file"),
        (data_page, "a page can't open a data: URL (left to WebKit, D20)", "data"),
        ("mailto:someone@example.com", "a page can't launch another app (left to WebKit, D20)", "app"),
        ("https://user:pw@other.test:8443/nav-target-creds", "a page's link carrying credentials is refused (D20)", "refused"),
        ("http://localhost:8080/nav-target-local", "a page's script may go to a local page, which opens (D20)", "opens"),
        ("https://other.test:8443/nav-target-ok", "a page may go to another public HTTPS page (control)", "opens"),
        ("javascript:fetch('https://other.test:8443/report/page-js-ran')",
         "a page-started javascript: URL runs inside the page (D20)", "js"),
    ]
    for target, proves, outcome in cases:
        reset_server_log()
        log = run_browser("https://public.test:8443/nav?to=" + quote(target, safe=""), ms=4000,
                          extra=env if outcome == "app" else None)
        p = paths()
        ran = "/report/nav-ran" in p
        same = lambda u: u.rstrip("/") == target.rstrip("/")
        if outcome == "opens":
            from urllib.parse import urlsplit
            path = urlsplit(target).path
            ok = ran and path in p and commits(log, same)
            seen = (p, commits(log, same))
        elif outcome == "refused":
            ok = ran and not any(x.startswith("/nav-target") for x in p) and not commits(log, same)
            seen = (p, commits(log, same))
        elif outcome == "file":
            ok = ran and not any(x.startswith("/report/file-page-loaded") for x in p) \
                and not commits(log, lambda u: u.startswith("file:"))
            seen = (p, commits(log, lambda u: u.startswith("file:")))
        elif outcome == "data":
            ok = ran and "/report/data-page-loaded" not in p and not commits(log, lambda u: u.startswith("data:"))
            seen = (p, commits(log, lambda u: u.startswith("data:")))
        elif outcome == "app":
            launched = marker.read_text() if marker.exists() else ""
            ok = ran and "someone@example.com" not in launched
            seen = (ran, launched)
        else:  # js
            ok = ran and "/report/page-js-ran" in p
            seen = p
        check(f"page navigation: {proves}", ok, seen)


def scenario_redirects_and_frames():
    """D20: a public site's redirect to a local page opens it (a sign-in
    callback); frames are subresources, so a public page can't frame a local
    app."""
    reset_server_log()
    from urllib.parse import quote
    callback = "http://localhost:8080/callback?code=abc123"
    log = run_browser("https://public.test:8443/redirect?to=" + quote(callback, safe=""), ms=4000)
    p = paths()
    check("the public page answering with the redirect was reached", any(x.startswith("/redirect?") for x in p), p)
    check("a public site's redirect to a local sign-in callback reaches it (D20)", "/callback?code=abc123" in p, p)
    check("the local callback page opens (the engine commits it)",
          commits(log, lambda u: u == callback) != [], commits(log, lambda u: True))
    reset_server_log()
    run_browser("http://localhost:8080/redirect?to=" + quote("http://localhost:8080/redirected-within", safe=""), ms=4000)
    check("a local app may redirect within itself", "/redirected-within" in paths(), paths())
    reset_server_log()
    log = run_browser("https://public.test:8443/frames", ms=4000)
    p = paths()
    ev = [e["detail"] for e in events(log) if e["event"] == "navigation"]
    check("srcdoc frames are allowed", any(d["url"] == "about:srcdoc" and d["decision"] == "Allow" for d in ev), ev)
    check("an HTTPS frame loads", "/sub/frame-https" in p, p)
    check("a public page can't frame a local app", "/sub/frame-local-from-public" not in p, p)


def click_content_after(delay):
    def drive():
        wid = window_id()
        time.sleep(delay)
        xdo("mousemove", "--window", wid, "600", "400", "click", "1")
    return drive


def scenario_popups_and_fullscreen():
    """D12 (until M7): new windows are refused, even when the page asks on a
    click. D20: page full screen is allowed when asked on a click (the
    window and leaving it are checked by the `fullscreen` scenario)."""
    reset_server_log()
    log = run_browser("https://public.test:8443/popup", ms=5000, during=click_content_after(2.5))
    p = paths()
    check("pop-up asked on a click reaches the browser's handler and is refused",
          any(e["event"] == "new-window-refused" for e in events(log)), p)
    check("pop-up target never loaded", "/popup-target" not in p, p)
    check("the page saw the pop-up refused", "/report/popup-refused" in p, p)
    # Without a click: left to WebKit's own pop-up blocking (D20).
    reset_server_log()
    run_browser("https://public.test:8443/popup-noclick", ms=4000)
    p = paths()
    check("control: the page that opens a pop-up without a click ran", any(x.startswith("/report/popup-noclick-") for x in p), p)
    check("a pop-up without a click never loads (left to WebKit, D20)", "/popup-target-noclick" not in p, p)
    reset_server_log()
    run_browser("https://public.test:8443/fullscreen", ms=5000, during=click_content_after(2.5))
    p = paths()
    check("page full screen is granted (asked on a click)", "/report/fullscreen-granted" in p, p)


# ------------------------------------------- requests (D9, D20, D60; B11)

LAN_IP = "192.168.77.1"
LAN_NAMES = ["nas", "printer.local", "router.lan", "svc.internal", "box.home.arpa"]
LOCAL_TARGETS = ["localhost", "127.0.0.1", LAN_IP, *LAN_NAMES]   # server.py's LOCAL_TARGETS
REQUEST_KINDS = ["img", "script", "fetch", "iframe", "wss"]       # server.py's REQUEST_KINDS
HOSTS_MARK = "# ub-integration local-network scenario"


def netlink_addr(op, ip, ifname="lo"):
    """Adds (op "add") or removes ("del") the address ip/32 on `ifname`
    through rtnetlink, as `ip addr add|del` would. Returns the kernel's
    error code (0 for success)."""
    import socket
    import struct
    idx = socket.if_nametoindex(ifname)
    raw = socket.inet_aton(ip)

    def attr(kind, data):
        n = 4 + len(data)
        return struct.pack("HH", n, kind) + data + b"\0" * ((4 - n % 4) % 4)
    body = struct.pack("BBBBI", socket.AF_INET, 32, 0, 0, idx) + attr(1, raw) + attr(2, raw)
    kind, flags = (20, 1 | 4 | 0x400 | 0x200) if op == "add" else (21, 1 | 4)
    s = socket.socket(socket.AF_NETLINK, socket.SOCK_RAW, socket.NETLINK_ROUTE)
    try:
        s.bind((0, 0))
        s.send(struct.pack("IHHII", 16 + len(body), kind, flags, 1, 0) + body)
        return struct.unpack("i", s.recv(4096)[16:20])[0]
    finally:
        s.close()


def can_bind(ip):
    import socket
    s = socket.socket()
    try:
        s.bind((ip, 0))
        return True
    except OSError:
        return False
    finally:
        s.close()


def direct_get(url):
    """Fetches `url` from this script, with no proxy and the test CA: the
    positive control that a test host resolves, answers and is trusted."""
    import ssl
    import urllib.request
    ctx = ssl.create_default_context(cafile=str(CERT_DIR / "ca.crt"))
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPSHandler(context=ctx))
    try:
        return opener.open(url, timeout=3).status == 200
    except Exception:
        return False


class LocalNetwork:
    """A stand-in local network for one scenario: the address 192.168.77.1
    on the loopback interface, the local-form names LAN_NAMES pointing at it
    in /etc/hosts, and a second test server listening there (plain HTTP on
    8080, HTTPS on 8443 with a certificate from the test CA for the address
    and the names), logging to the same server log. Everything it adds is
    removed on exit. Needs root."""

    def __enter__(self):
        self.added_ip = self.hosts_added = False
        self.server = None
        if not can_bind(LAN_IP):
            self.added_ip = netlink_addr("add", LAN_IP) == 0
        hosts = Path("/etc/hosts")
        text = hosts.read_text()
        if HOSTS_MARK not in text:
            hosts.write_text(text + ("" if text.endswith("\n") else "\n")
                             + f"{LAN_IP} {' '.join(LAN_NAMES)} {HOSTS_MARK}\n")
            self.hosts_added = True
        d = WORK / "lan-cert"
        d.mkdir(exist_ok=True)
        (d / "ext.cnf").write_text("subjectAltName=" + ",".join([f"IP:{LAN_IP}"] + [f"DNS:{n}" for n in LAN_NAMES])
                                   + "\nbasicConstraints=CA:FALSE\nextendedKeyUsage=serverAuth\n")
        subprocess.run(["openssl", "req", "-newkey", "rsa:2048", "-nodes", "-subj", "/CN=lan.test",
                        "-keyout", d / "lan.key", "-out", d / "lan.csr"], capture_output=True)
        subprocess.run(["openssl", "x509", "-req", "-in", d / "lan.csr", "-CA", CERT_DIR / "ca.crt",
                        "-CAkey", CERT_DIR / "ca.key", "-CAcreateserial", "-CAserial", d / "ca.srl",
                        "-days", "2", "-extfile", d / "ext.cnf", "-out", d / "lan.crt"], capture_output=True)
        self.server = subprocess.Popen([sys.executable, str(ROOT / "tests/support/server.py"), str(SERVER_LOG),
                                        str(d / "lan.crt"), str(d / "lan.key")],
                                       env={**os.environ, "UB_TEST_BIND": LAN_IP},
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1)
        return self

    def controls(self):
        """Checks, from outside the browser, that every local test host
        answers: so a request the browser refuses is refused by the browser,
        not lost to a host that isn't there."""
        reset_server_log()
        ok = {h: direct_get(f"https://{h}:8443/sub/direct-{h}") for h in [LAN_IP, *LAN_NAMES]}
        ok["http"] = direct_get(f"http://{LAN_IP}:8080/sub/direct-http")
        check("control: the local-network test server answers on 192.168.77.1 and every local-form name, "
              "over HTTPS (trusted) and plain HTTP", all(ok.values()) and len(paths()) == len(ok), (ok, paths()))
        reset_server_log()

    def __exit__(self, *exc):
        if self.server:
            self.server.terminate()
            self.server.wait(timeout=5)
        if self.hosts_added:
            hosts = Path("/etc/hosts")
            hosts.write_text("".join(l for l in hosts.read_text().splitlines(True) if HOSTS_MARK not in l))
        if self.added_ip:
            netlink_addr("del", LAN_IP)
        return False


def run_typing(addresses, ms, start=None, pause=2.0):
    """Runs the browser and types each address into the address field in
    turn, `pause` seconds apart (the first after the window is up). Returns
    the event log."""
    def drive():
        wid = window_id()
        time.sleep(2.0)
        for a in addresses:
            type_address(wid, a)
            time.sleep(pause)
    return run_browser(start, ms=ms, during=drive)


def scenario_local_network_guard():
    """D20, D60: a public page's own requests (images, scripts, fetches,
    frames, WebSockets) never reach the local machine or the local network,
    in any of the local forms; a local app reaches the local network and
    public HTTPS servers. All over HTTPS, so WebKit's mixed-content blocking
    can't be what refuses them. Observed in the servers' log."""
    with LocalNetwork() as lan:
        lan.controls()
        reset_server_log()
        run_browser("https://public.test:8443/public-to-local", ms=6000)
        p = paths()
        check("control: the public page loaded", "/public-to-local" in p, p)
        for kind in REQUEST_KINDS:
            check(f"control: a public page's {kind} reaches a public HTTPS server", f"/sub/ctl-{kind}" in p, p)
        for host in LOCAL_TARGETS:
            reached = [k for k in REQUEST_KINDS if f"/sub/{k}-{host}" in p]
            check(f"a public page's own requests ({', '.join(REQUEST_KINDS)}) never reach {host}",
                  reached == [], reached)

        reset_server_log()
        run_browser("http://localhost:8080/local-to-lan", ms=5000)
        p = paths()
        check("control: the local app loaded and reached itself",
              "/local-to-lan" in p and "/sub/local-own-lan-ctl" in p, p)
        check("a local app reaches a public server over HTTPS (D20)", "/sub/public-https-from-local-lan" in p, p)
        check("a local app reaches the local network by address over plain HTTP (D9, D20)",
              "/sub/lan-img-from-local" in p, p)
        check("a local app reaches the local network by a single-label name over plain HTTP (D9, D20)",
              "/sub/lan-fetch-from-local" in p, p)
        check("a local app reaches the local network by a .local name over HTTPS (D20)",
              "/sub/lan-https-from-local" in p, p)


def scenario_plain_http():
    """D9: plain HTTP is allowed to the local machine and the local network,
    typed or linked; to a public site it is refused, typed or linked. A
    typed address that loads after each refusal shows the field still worked."""
    from urllib.parse import quote
    with LocalNetwork() as lan:
        lan.controls()
        reset_server_log()
        log = run_typing([f"http://{LAN_IP}:8080/typed-lan",
                          "http://nas:8080/typed-lan-name",
                          "http://public.test:8080/typed-http-public",
                          "https://other.test:8443/typed-after-http"], ms=13000)
        p = paths()
        check("a typed plain-HTTP address on the local network opens (by address)",
              "/typed-lan" in p and commits(log, lambda u: u == f"http://{LAN_IP}:8080/typed-lan"), p)
        check("a typed plain-HTTP address on the local network opens (by single-label name)",
              "/typed-lan-name" in p and commits(log, lambda u: u == "http://nas:8080/typed-lan-name"), p)
        check("control: the address typed after them loads", "/typed-after-http" in p, p)
        check("a typed plain-HTTP address on a public site is refused (the server never sees it)",
              "/typed-http-public" not in p, p)

        # Typed without a scheme: local-network addresses get http:// (D9,
        # as other browsers do); a public name still gets https:// (the
        # server log records the port each request arrived on).
        reset_server_log()
        log = run_typing([f"{LAN_IP}:8080/noscheme-lan-ip",
                          "nas:8080/noscheme-lan-name",
                          "printer.local:8080/noscheme-lan-local",
                          "public.test:8443/noscheme-public"], ms=13000)
        srv = server_log()
        p = paths()
        for path, url, what in [
            ("/noscheme-lan-ip", f"http://{LAN_IP}:8080/noscheme-lan-ip", "a local-network IP"),
            ("/noscheme-lan-name", "http://nas:8080/noscheme-lan-name", "a single-label name"),
            ("/noscheme-lan-local", "http://printer.local:8080/noscheme-lan-local", "a .local name"),
        ]:
            check(f"{what} typed without a scheme opens over plain http://",
                  any(e["path"] == path and e["port"] == 8080 for e in srv) and commits(log, lambda u: u == url) != [],
                  (p, commits(log, lambda u: True)))
        check("a public name typed without a scheme opens over https://",
              any(e["path"] == "/noscheme-public" and e["port"] == 8443 for e in srv)
              and commits(log, lambda u: u == "https://public.test:8443/noscheme-public") != [],
              (p, commits(log, lambda u: True)))

        for target, path, allowed, proves in [
            (f"http://{LAN_IP}:8080/linked-lan", "/linked-lan", True,
             "a clicked plain-HTTP link from a public page to the local network opens"),
            ("http://public.test:8080/linked-http-public", "/linked-http-public", False,
             "a clicked plain-HTTP link to a public site is refused"),
        ]:
            reset_server_log()
            log = run_browser("https://public.test:8443/link?to=" + quote(target, safe=""), ms=5000,
                              during=click_content_after(2.5))
            p = paths()
            check(f"control: the link page loaded and the click landed ({path})", "/report/link-clicked" in p, p)
            opened = path in p and commits(log, lambda u: u == target) != []
            check(proves, opened if allowed else path not in p, (p, commits(log, lambda u: True)))


def scenario_going_local():
    """D20: going to a local page from a public one is allowed: a clicked
    link opens it (the server sees the request and the engine commits it).
    The redirect and script cases are in redirects-frames and navigation."""
    from urllib.parse import quote
    reset_server_log()
    target = "http://localhost:8080/linked-local"
    log = run_browser("https://public.test:8443/link?to=" + quote(target, safe=""), ms=5000,
                      during=click_content_after(2.5))
    p = paths()
    check("control: the public link page loaded and the click landed", "/report/link-clicked" in p, p)
    check("a clicked link from a public page to localhost reaches it", "/linked-local" in p, p)
    check("the local page opens (the engine commits it)", commits(log, lambda u: u == target) != [],
          commits(log, lambda u: True))


def scenario_typed_addresses():
    """D20: typed addresses. Credentials are refused; a typed file: URL
    opens the file, which then counts as public to the local-network guard.
    (A typed javascript: URL is in attacks.)"""
    reset_server_log()
    log = run_typing(["https://user:pass@public.test:8443/typed-creds",
                      "https://public.test:8443/typed-after-creds"], ms=8000)
    p = paths()
    check("control: the address typed after the credentials loads", "/typed-after-creds" in p, p)
    check("a typed address carrying credentials is refused (the server never sees it)",
          "/typed-creds" not in p, p)

    reset_server_log()
    fpage = file_page() + "?typed"
    log = run_typing([fpage], ms=6000)
    p = paths()
    check("a typed file: URL opens (the engine commits it)", commits(log, lambda u: u.startswith("file:")) != [],
          commits(log, lambda u: True))
    check("a typed file: URL opens (its content runs and reaches a public server)",
          "/report/file-page-loaded?typed" in p, p)
    check("a file page counts as public: its requests to the local machine never arrive",
          not any(x.startswith("/sub/file-") for x in p), p)


def red_share(wid):
    """The share of a 5 x 5 grid of points in the middle of the content view
    that show red, read from the screen."""
    points = [(x, y) for x in range(450, 751, 75) for y in range(200, 601, 100)]
    seen = rgb_at(wid, points)
    return sum(1 for c in seen if hue(c) == "red") / len(points)


def scenario_pdf():
    """B11, D60: a PDF on an HTTPS site displays, typed or linked. The PDF is
    one page of solid red; the control is the plain red page, read the same
    way, which shows the pixels are read where the page is drawn."""
    from urllib.parse import quote
    pdf = "https://public.test:8443/doc.pdf"
    for key, start, action in [
        # (run, start URL, what the user does after 2 s)
        ("control-red-page", "https://public.test:8443/red", None),
        ("typed", None, lambda wid: type_address(wid, pdf)),
        ("linked", "https://public.test:8443/link?to=" + quote("/doc.pdf", safe=""),
         lambda wid: xdo("mousemove", "--window", wid, "600", "400", "click", "1")),
    ]:
        reset_server_log()
        out = {}

        def drive():
            wid = window_id()
            time.sleep(2.0)
            if action:
                action(wid)
            time.sleep(4.0)
            screenshot(f"pdf-{key}")
            out["red"] = red_share(wid)
        run_browser(start, ms=9000, during=drive)
        p = paths()
        if key == "control-red-page":
            check("pdf control: the red page reads as red at the sampled points",
                  "/red" in p and out.get("red", 0) >= 0.9, (p, out))
        else:
            check(f"pdf {key}: control: the server was asked for the PDF", "/doc.pdf" in p, p)
            check(f"a {key} PDF on an HTTPS site displays (its red page is on screen)",
                  out.get("red", 0) >= 0.5, out)


def scenario_address_field():
    """D8, D35: the address field shows the engine's URL, not what the page claims."""
    reset_server_log()
    data = WORK / f"address-{time.time_ns()}"
    log = run_browser("https://public.test:8443/title-spoof", ms=6000, data_dir=data)
    addr = [e["detail"] for e in events(log) if e["event"] == "address"]
    last = addr[-1] if addr else {}
    nav = (data / "navigator.toml").read_text() if (data / "navigator.toml").exists() else ""
    # Positive control: the browser did see the page's spoofing title.
    check("the page's title reached the browser (its saved page)", "https://bank.example/login" in nav, nav)
    check("address follows the engine after pushState",
          last.get("url") == "https://public.test:8443/title-spoof/pushed", last)
    check("registrable domain is emphasized", last.get("domain") == "public.test", last)
    check("page title never reaches the address", all("bank.example" not in d.get("url", "") for d in addr), addr)
    # The address follows a pushState made while nothing else is happening.
    # The page pushes 3 s after its load ends (as the browser logs it); the
    # field must show it within 1.5 s of that. Nothing else wakes the browser
    # here, so this observes whether its own polling runs while idle.
    reset_server_log()
    data = WORK / f"idle-push-{time.time_ns()}"
    log = run_browser("https://public.test:8443/idle-push", ms=8000, data_dir=data)
    ev = events(log)
    t_loaded = next((e["t"] for e in ev if e["event"] == "page-load" and not e["detail"]["started"]
                     and e["detail"]["url"].endswith("/idle-push")), None)
    t_shown = next((e["t"] for e in ev if e["event"] == "address"
                    and e["detail"]["url"].endswith("/idle-push/pushed")), None)
    lag = round(t_shown - t_loaded - 3.0, 2) if t_loaded and t_shown else None
    check("an idle page's pushState reaches the address within 1.5 s", lag is not None and lag <= 1.5,
          f"lag after the push: {lag} s")
    # The same pushState is saved to the page in the navigator. Positive
    # control: the address field showed the pushed address (so the page
    # loaded and pushed), and a page was saved.
    final = last_address(ev)
    saved = saved_page_urls(data)
    check("an idle page's pushState: the address field ends on the pushed address",
          final == "https://public.test:8443/idle-push/pushed", final)
    check("an idle page's pushState: a page is saved", len(saved) == 1, saved)
    check("an idle page's pushState is saved to its page in the navigator (what the address field shows)",
          saved == [final], (saved, final))

    # A page that changes its address while it is still loading: its saved
    # page must hold the address it ends on, the one the address field shows.
    reset_server_log()
    data = WORK / f"load-push-{time.time_ns()}"
    log = run_browser("https://public.test:8443/load-push", ms=7000, data_dir=data)
    ev = events(log)
    srv = server_log()
    ran = next((e for e in srv if e["path"].startswith("/report/load-push-ran")), None)
    t_done = next((e["t"] for e in ev if e["event"] == "page-load" and not e["detail"]["started"]
                   and "/load-push" in e["detail"]["url"]), None)
    final = last_address(ev)
    saved = saved_page_urls(data)
    # Positive controls: the page loaded, its script changed the address, it
    # did so before the load ended (the slow image was asked for, and the
    # load finished after the script reported), and the field followed it.
    check("load-time replaceState: the page loaded and its slow image was asked for",
          "/load-push" in paths() and "/slow" in paths(), paths())
    check("load-time replaceState: the script changed the address",
          ran is not None and ran["path"].endswith("at=%2Fload-push%2Freplaced"), ran)
    check("load-time replaceState: it happened while the page was still loading",
          ran is not None and t_done is not None and ran["t"] < t_done, (ran and ran["t"], t_done))
    check("load-time replaceState: the address field ends on the replaced address",
          final == "https://public.test:8443/load-push/replaced", final)
    check("load-time replaceState: a page is saved", len(saved) == 1, saved)
    check("load-time replaceState is saved to its page in the navigator (what the address field shows)",
          saved == [final], (saved, final))

    # An idle page's hash change reaches the address as promptly as pushState.
    reset_server_log()
    log = run_browser("https://public.test:8443/idle-hash", ms=8000)
    ev = events(log)
    t_loaded = next((e["t"] for e in ev if e["event"] == "page-load" and not e["detail"]["started"]
                     and e["detail"]["url"].endswith("/idle-hash")), None)
    t_shown = next((e["t"] for e in ev if e["event"] == "address"
                    and e["detail"]["url"].endswith("/idle-hash#h2")), None)
    # Positive control: the page loaded, and showed its address before the change.
    check("an idle page's hash change: the page loaded and its address was shown first",
          t_loaded is not None and any(e["event"] == "address" and e["detail"]["url"].endswith("/idle-hash")
                                       for e in ev), t_loaded)
    lag = round(t_shown - t_loaded - 3.0, 2) if t_loaded and t_shown else None
    check("an idle page's hash change reaches the address within 1.5 s", lag is not None and lag <= 1.5,
          f"lag after the change: {lag} s")


def last_address(ev):
    """The address field's final URL, from the last bar state logged."""
    addr = [e["detail"]["url"] for e in ev if e["event"] == "address"]
    return addr[-1] if addr else None


def parse_nav(text):
    """A navigator.toml's text, parsed, or None if it is empty or not TOML."""
    import tomllib
    try:
        return tomllib.loads(text) if text else None
    except tomllib.TOMLDecodeError:
        return None


def read_nav(data):
    """The navigator.toml in `data`, parsed, or None."""
    f = data / "navigator.toml"
    return parse_nav(f.read_text()) if f.exists() else None


def nav_rows(nav):
    """A parsed version-2 file's rows as (row id, [page, ...]), left first;
    each page a dict with id, title, url and kind. None if `nav` is not a
    version-2 file."""
    if not nav or nav.get("version") != 2:
        return None
    return [(r.get("id"), [r["left"]] + ([r["right"]] if r.get("right") else [])) for r in nav.get("row", [])]


def nav_pages(nav):
    """Every page in a parsed version-2 file, in row order, left first."""
    return [p for _, pages in (nav_rows(nav) or []) for p in pages]


def nav_shape(nav):
    """A version-2 file's rows as [(row id, [page id, ...])], or None."""
    rows = nav_rows(nav)
    return None if rows is None else [(r, [p.get("id") for p in pages]) for r, pages in rows]


def saved_page_urls(data):
    """The URLs of the web pages in the navigator.toml saved in `data`."""
    return [p.get("url", "") for p in nav_pages(read_nav(data)) if p.get("kind") == "page"]


def write_rows(data, rows):
    """Writes a version-2 navigator.toml into `data` (D44), as the browser
    would have saved it. `rows` is [(row id, left, right or None)], each page
    (page id, url, kind)."""
    data.mkdir(parents=True, exist_ok=True)
    q = json.dumps
    out = ["version = 2", ""]
    for row, *pages in rows:
        out += ["[[row]]", f"id = {q(row)}", 'folder = ""', ""]
        for side, page in zip(["left", "right"], pages):
            if page:
                pid, url, kind = page
                out += [f"[row.{side}]", f"id = {q(pid)}", 'title = ""', f"url = {q(url)}", f"kind = {q(kind)}", ""]
    (data / "navigator.toml").write_text("\n".join(out))


def pane_pages(detail):
    """The pages a `pane` event lists: its rows' left and right pages."""
    return [p for r in detail.get("rows", []) for p in [r.get("left"), r.get("right")] if p]


def pane_titles(ev):
    """Every page title the pane was sent, in order."""
    return [p.get("title") for e in ev if e["event"] == "pane" for p in pane_pages(e["detail"])]


def scenario_chrome_lock():
    """D7: the chrome view refuses to leave its bundled page."""
    reset_server_log()
    log = run_browser(None, ms=3000, extra={"UB_TEST_CHROME_NAV": "https://public.test:8443/chrome-hijack"})
    ev = events(log)
    check("the hijack target was never requested", "/chrome-hijack" not in paths(), paths())
    check("chrome view refused the navigation",
          any(e["event"] == "trusted-navigation-refused" and "chrome-hijack" in e["detail"]["url"] for e in ev), ev)


def scenario_ui():
    """T2, T9: layout on resize, typing an address, back and forward, a non-address."""
    reset_server_log()
    out = {}

    def drive():
        wid = window_id()
        out["wid"] = wid
        time.sleep(2.5)
        screenshot("ui-1-start")
        # Type an address (click the field first: the launch shows the empty
        # view, D54, and the field may not have the keyboard).
        xdo("mousemove", "--window", wid, "400", "22", "click", "1")
        time.sleep(0.4)
        xdo("type", "--delay", "20", "localhost:8080/typed-one")
        xdo("key", "Return")
        time.sleep(1.5)
        xdo("mousemove", "--window", wid, "400", "22", "click", "1")
        time.sleep(0.4)
        xdo("type", "--delay", "20", "localhost:8080/typed-two")
        xdo("key", "Return")
        time.sleep(1.5)
        screenshot("ui-2-typed")
        # Back (the second button; the first is the menu).
        xdo("mousemove", "--window", wid, "62", "22", "click", "1")
        time.sleep(1.5)
        screenshot("ui-3-back")
        # Forward (the third button).
        xdo("mousemove", "--window", wid, "100", "22", "click", "1")
        time.sleep(1.5)
        # A public page, then back to the local app (the user's own action).
        xdo("mousemove", "--window", wid, "400", "22", "click", "1")
        time.sleep(0.4)
        xdo("type", "--delay", "20", "public.test:8443/public-page")
        xdo("key", "Return")
        time.sleep(1.5)
        xdo("mousemove", "--window", wid, "62", "22", "click", "1")
        time.sleep(1.5)
        # Not an address.
        xdo("mousemove", "--window", wid, "400", "22", "click", "1")
        time.sleep(0.4)
        xdo("type", "--delay", "20", "hello")
        xdo("key", "Return")
        time.sleep(0.8)
        screenshot("ui-4-notice")
        # Resize.
        xdo("windowsize", wid, "900", "600")
        time.sleep(1.5)
        screenshot("ui-5-resized")

    log = run_browser(None, ms=20000, during=drive)
    ev = events(log)
    p = paths()
    check("window found", out.get("wid"), out)
    check("typed address loads (localhost gets http://)", "/typed-one" in p and "/typed-two" in p, p)
    urls = [e["detail"]["url"] for e in ev if e["event"] == "address"]
    i_two = min((i for i, u in enumerate(urls) if u.endswith("/typed-two")), default=-1)
    after = urls[i_two + 1:] if i_two >= 0 else []
    check("back returns to the first page", any(u.endswith("/typed-one") for u in after), after)
    j = max((i for i, u in enumerate(after) if u.endswith("/typed-one")), default=-1)
    check("forward returns to the second page", j >= 0 and any(u.endswith("/typed-two") for u in after[j:]), after)
    # Observed from outside the browser's decisions: what the engine committed.
    done = commits(log, lambda u: True)
    k = max((i for i, u in enumerate(done) if u.endswith("/public-page")), default=-1)
    check("control: the public page was typed and loaded", k >= 0 and "/public-page" in p, (done, p))
    check("back from a website to a local app is allowed (the user's action; the engine commits it)",
          k >= 0 and any(u == "http://localhost:8080/typed-two" for u in done[k + 1:]), done[k:])
    check("a non-address shows a notice", any(e["event"] == "address" and e["detail"]["notice"].startswith("Not an address") for e in ev), [])
    sizes = [e["detail"] for e in ev if e["event"] == "layout"]
    check("views re-laid out on resize (as the engine reports them)",
          any(s["width"] == 900 and s["height"] == 600 and s["bar"] == [0, 0, 900, 44]
              and s["content"][2:] == [900, 556] for s in sizes), sizes[-3:])
    # wry reports the content view's position as 0,0 under GTK; the
    # screenshot ui-5-resized shows where it actually is.


def type_address(wid, text):
    xdo("mousemove", "--window", wid, "400", "22", "click", "1")
    time.sleep(0.4)
    xdo("type", "--delay", "15", text)
    xdo("key", "Return")


def scenario_attacks():
    """Attacks found in review: each must leave the local app untouched."""
    from urllib.parse import quote
    # 1. A local app links to a public page that redirects back to localhost.
    # Going to a local page is allowed (D20): the redirect opens it.
    reset_server_log()
    run_browser("http://localhost:8080/link-to-public-redirect", ms=5000)
    p = paths()
    check("the public page was reached", any(x.startswith("/redirect") for x in p), p)
    check("its redirect back to localhost opens the local page (D20)", "/PWNED-redirect" in p, p)

    # 2 and 3: a page's own navigation can't borrow a user action. Going to a
    # local page is now open to pages too (D20), so the target is a file: page,
    # which a user may type (D20) and a page may not open.
    fpage = file_page()

    # 2. Back to a pushState entry; the page navigates on popstate.
    reset_server_log()

    def press_back():
        wid = window_id()
        time.sleep(2.5)
        xdo("mousemove", "--window", wid, "62", "22", "click", "1")
    log = run_browser("https://public.test:8443/pop?to=" + quote(fpage + "?pop", safe=""), ms=5000, during=press_back)
    # Positive control: Back reached the page, so its navigation was tried.
    check("the user's Back reached the page (popstate ran)", "/report/popstate" in paths(), paths())
    check("back can't be borrowed by the page's own navigation (to a file: page)",
          not any(x.startswith("/report/file-page-loaded") for x in paths())
          and not commits(log, lambda u: u.startswith("file:")), paths())

    # 3. A page keeps trying to open a file: page while the user loads one slowly.
    reset_server_log()

    def type_slow():
        wid = window_id()
        time.sleep(2.0)
        type_address(wid, "localhost:8080/slow")
    log = run_browser("https://public.test:8443/racer?to=" + quote(fpage + "?race", safe=""), ms=8000, during=type_slow)
    p = paths()
    check("the racing page was loaded", any(x.startswith("/racer") for x in p), p)
    check("the user's slow local page loaded", "/slow" in p, p)
    check("the old page couldn't borrow the user's address (to a file: page)",
          not any(x.startswith("/report/file-page-loaded") for x in p)
          and not commits(log, lambda u: u.startswith("file:")), p)

    # 4. A typed javascript: address never runs.
    reset_server_log()

    def type_js():
        wid = window_id()
        time.sleep(2.0)
        type_address(wid, "javascript:fetch('https://other.test:8443/JSRAN')")
        time.sleep(1.0)
        # Positive control: the address field took typed input just after.
        type_address(wid, "other.test:8443/after-js")
        time.sleep(1.0)
    run_browser("https://public.test:8443/download-page", ms=6500, during=type_js)
    check("a typed javascript: address doesn't run", "/JSRAN" not in paths(), paths())
    check("an address typed after it loads (the field was working)", "/after-js" in paths(), paths())

    # 5. Downloads are refused until G9 is decided.
    reset_server_log()
    cwd = WORK / "cwd-download"
    cwd.mkdir()
    log = run_browser("https://public.test:8443/download", ms=4000, cwd=str(cwd))
    written = [f for f in WORK.rglob("evil*.desktop")]
    check("the download was asked for (server reached)", "/download" in paths(), paths())
    check("the download request was refused", any(e["event"] == "download-refused" for e in events(log)), [])
    check("no downloaded file was written", written == [], written)

    # 6. window.close() can't destroy the content view.
    reset_server_log()

    def after_close():
        wid = window_id()
        time.sleep(2.5)
        type_address(wid, "localhost:8080/after-close")
        time.sleep(1.5)
    run_browser("https://public.test:8443/closer", ms=6000, during=after_close)
    check("the view still works after the page calls window.close()", "/after-close" in paths(), paths())


def scenario_bridge_and_stores():
    """D7 and D28 in the shipped browser itself: no bridge in content views;
    the chrome view never sees the content view's cookies."""
    reset_server_log()
    run_browser("https://public.test:8443/bridge-probe", ms=4000)
    reports = [x for x in paths() if x.startswith("/report/bridge-")]
    check("a page sees no message bridge", reports == ["/report/bridge-undefined-undefined-undefined-undefined"], reports)
    reset_server_log()
    log = run_browser("http://localhost:8080/cookie-set", ms=4000, extra={"UB_TEST_COOKIE_PROBE": "http://localhost:8080/"})
    probes = [e["detail"] for e in events(log) if e["event"] == "cookie-probe"]
    last = probes[-1] if probes else {}
    home = LAST_HOME["path"]
    # The GPU driver's shader cache is the graphics stack's, not a web store.
    written = sorted(str(f.relative_to(home)) for f in home.rglob("*")
                     if f.is_file() and not f.relative_to(home).parts[:2] == (".cache", "mesa_shader_cache"))
    check("nothing is written outside the data folder (the trusted views keep no store on disk)",
          written == [], written)
    check("the content view holds its cookie", "persist" in last.get("content", []), probes)
    check("the chrome view shares none of it", last.get("chrome") == [], probes)


def scenario_long_domain():
    """D35: a long look-alike subdomain can't push the real domain out of view.
    Judged from the screenshot long-domain.png."""
    long_host = "accounts.google.com.signin.v3.challenge.0123456789abcdef0123456789abcdef.public.test"

    def shoot():
        wid = window_id()
        time.sleep(3)
        xdo("windowsize", wid, "640", "480")
        time.sleep(1.5)
        screenshot("long-domain")
    log = run_browser(f"https://{long_host}:8443/x", ms=4000, during=shoot)
    addr = [e["detail"] for e in events(log) if e["event"] == "address" and e["detail"]["url"]]
    check("the long host loaded and public.test is the emphasized domain",
          addr and addr[-1]["domain"] == "public.test", addr[-1:] if addr else [])


def scenario_navigation_state():
    """Cases from the correctness review of the navigation state."""
    from urllib.parse import quote
    # A public page's script runs as soon as it commits, after a local app
    # sent the view there: its own requests are judged as the public page's.
    reset_server_log()
    run_browser("http://localhost:8080/link-to-public-js", ms=5000)
    p = paths()
    check("the public page committed", "/js-to-local" in p, p)
    check("control: its script ran and reached a public server", "/report/js-to-local-ran" in p, p)
    check("its script's own requests can't reach localhost the moment it commits",
          "/PWNED-js" not in p and "/PWNED-js-img" not in p, p)
    # A local app with srcdoc and public frames can still follow its own links.
    reset_server_log()
    run_browser("http://localhost:8080/local-with-frames", ms=5000)
    p = paths()
    check("a local app with frames follows its own link", "/local-own-next" in p, p)
    # A typed local app that redirects within itself, from a public page.
    reset_server_log()

    def type_redirecting():
        wid = window_id()
        time.sleep(2.0)
        type_address(wid, "localhost:8080/redirect?to=" + quote("/after-login", safe=""))
    run_browser("https://public.test:8443/download-page", ms=6000, during=type_redirecting)
    check("a typed local app may redirect within itself", "/after-login" in paths(), paths())
    # A public page submitting a POST form to the local app (while the user
    # presses Back): a navigation to a local page, which D20 allows.
    reset_server_log()

    def press_back():
        wid = window_id()
        time.sleep(2.0)
        xdo("mousemove", "--window", wid, "62", "22", "click", "1")
        time.sleep(1.0)
    log = run_browser("https://public.test:8443/post-racer", ms=5000, during=press_back)
    posts = [e["path"] for e in server_log() if e.get("method") == "POST"]
    check("the form-posting page was loaded", "/post-racer" in paths(), paths())
    check("a form POST from a public page to the local app reaches it (D20)", "/PWNED-post" in posts, posts)
    check("the local page the form posted to opens (the engine commits it)",
          commits(log, lambda u: u == "http://localhost:8080/PWNED-post") != [], commits(log, lambda u: True))
    # The address stays on the committed page while a same-origin load is slow.
    reset_server_log()
    seen = {}

    def watch():
        window_id()
        time.sleep(2.0)
        screenshot("slow-same-origin")
    log = run_browser("https://public.test:8443/slow-same-origin", ms=6000, during=watch)
    ev = events(log)
    loads = [e for e in ev if e["event"] in ("page-load", "address")]
    i_commit_slow = next((i for i, e in enumerate(loads) if e["event"] == "page-load" and e["detail"]["started"] and e["detail"]["url"].endswith("/slow")), None)
    early = loads[:i_commit_slow] if i_commit_slow is not None else loads
    check("the slow page committed", i_commit_slow is not None, [])
    check("before it commits, the address never shows it",
          all(not e["detail"]["url"].endswith("/slow") for e in early if e["event"] == "address"),
          [e["detail"]["url"] for e in early if e["event"] == "address"])
    # The address stays on the committed page after a refused navigation
    # (plain HTTP to a public site, D9; going to localhost is now allowed, D20).
    reset_server_log()
    log = run_browser("https://public.test:8443/nav?to=" + quote("http://public.test:8080/nav-target-http", safe=""), ms=4000)
    addrs = [e["detail"]["url"] for e in events(log) if e["event"] == "address" and e["detail"]["url"]]
    check("after a refused navigation the address shows the page still showing",
          "/report/nav-ran" in paths() and addrs and all(not a.startswith("http://public.test") for a in addrs)
          and addrs[-1].startswith("https://public.test:8443/nav"), addrs[-3:])


# ------------------------------------------------------------------ M2

def script(*steps):
    """UB_TEST_SCRIPT steps: (ms, target, message)."""
    return {"UB_TEST_SCRIPT": json.dumps([list(x) for x in steps])}


def screens(log):
    return [e["detail"]["text"] for e in events(log) if e["event"] == "screen"]


# The launch shows nothing (D54), so a scenario that needs a terminal makes
# one first: page e1 in row e2, selected and focused (D43).
NEW = (0, "pane", {"type": "new"})


def arranges(ev):
    return [e["detail"] for e in ev if e["event"] == "arrange"]


def pane_message_times(ev, name):
    """When each pane message whose Debug form starts with `name` was handled."""
    return [e["t"] for e in ev if e["event"] == "pane-message" and e["detail"]["message"].split(" ")[0] == name]


BASH = "/bin/bash --norc --noprofile"
ZSH = "/usr/bin/zsh -f"


def scenario_terminal():
    """M2: New makes a terminal (D43); input, output, resize, full-screen
    programs work; typing exit closes the terminal (D53), removing it (D41)."""
    data = WORK / f"term-{time.time_ns()}"
    log = run_browser(None, ms=6000, data_dir=data, extra={
        "UB_TEST_SHELL": BASH,
        **script(NEW,
                 (2000, "type", "echo m2-$((40+2))\r"),
                 (3000, "screen", ""),
                 (3500, "type", "printf '\\033[?1049h\\033[2J\\033[5;5HFULLSCREEN-UP'; sleep 2\r"),
                 (4500, "screen", ""))})
    ev = events(log)
    arr = arranges(ev)
    check("nothing is shown at launch (D54)", arr and arr[0]["selected"] is None and arr[0]["shown"] == [], arr[:1])
    check("New shows a terminal in a new row", any(a["selected"] == "e2" and a["shown"] == ["e1"] for a in arr), arr[-1:])
    pages = nav_pages(read_nav(data))
    check("navigator.toml (version 2) records the terminal",
          [(p.get("id"), p.get("kind")) for p in pages] == [("e1", "terminal")], pages)
    sc = screens(log)
    check("input reaches the shell and output comes back", sc and "m2-42" in sc[0], sc[:1])
    check("full-screen programs draw (alternate screen)", len(sc) > 1 and "FULLSCREEN-UP" in sc[1] and "m2-42" not in sc[1], sc[1:2])

    # Resizing reaches the shell.
    def resize():
        wid = window_id()
        time.sleep(2.5)
        xdo("windowsize", wid, "900", "600")
    log = run_browser(None, ms=6000, extra={
        "UB_TEST_SHELL": BASH,
        **script(NEW, (1800, "type", "stty size\r"), (2200, "screen", ""),
                 (4000, "type", "stty size\r"), (4500, "screen", ""))}, during=resize)
    sc = screens(log)
    sizes = [re.findall(r"^(\d+) (\d+)$", s, re.M) for s in sc]
    check("the shell sees the window's size change",
          len(sizes) == 2 and sizes[0] and sizes[1] and sizes[0][-1] != sizes[1][-1], sizes)

    # The user's default shell starts when none is given.
    log = run_browser(None, ms=4000, extra=script(NEW, (2000, "type", "echo default-$((2+2))\r"), (3000, "screen", "")))
    sc = screens(log)
    check("the default shell starts", sc and "default-4" in sc[-1], sc[-1:])

    # Full-screen programs: a screenshot of top, for the record.
    def top():
        window_id()
        time.sleep(3.5)
        screenshot("m2-top")
    run_browser(None, ms=5000, extra={"UB_TEST_SHELL": BASH, **script(NEW, (1800, "type", "top\r"))}, during=top)

    # A shell that can't start, or ends at once, closes its terminal and
    # says so in the bar if it was an error (D53): see scenario_shell_end.

    # Endless output doesn't keep the terminal from responding.
    log = run_browser(None, ms=9000, extra={
        "UB_TEST_SHELL": BASH,
        **script(NEW, (2000, "type", "yes flood\r"), (5000, "type", "\u0003"), (5500, "type", "echo after-$((6*7))\r"),
                 (8000, "screen", ""))})
    sc = screens(log)
    check("Ctrl-C stops endless output promptly, and the shell responds", sc and "after-42" in sc[-1], sc[-1][-300:] if sc else sc)

    # Typing exit closes that terminal (D53), exactly as its close button
    # does: the page is removed, and its row with it (D41), and as it was
    # the selected row, nothing is selected afterwards (D54). The same steps
    # are run twice, ending e1 once by typing exit and once by the pane's
    # close, and the two outcomes are compared. The shell's PID, printed by
    # the shell itself, is watched from outside the browser while it still
    # runs.
    close_run = exit_or_close("close")
    exit_run = exit_or_close("exit")
    for r in (close_run, exit_run):
        check(f"control ({r['how']}): the shell ran a command and reported its PID, which was running",
              r["pid"] is not None and r["alive_before"], (r["pid"], r["alive_before"]))
        check(f"control ({r['how']}): the browser was still running when the shell was observed",
              r["browser_running"], r["browser_running"])
        check(f"control ({r['how']}): before the end, the file held both terminals",
              [p.get("id") for p in nav_pages(parse_nav(r["nav_before"]))] == ["e1", "e3"], r["nav_before"])
    empty = (None, [], ["e3"])  # nothing selected or shown; e3 still runs
    check("control: closing e1 stops it and shows the empty view (its row goes, D41, D54)",
          close_run["stopped"] == ["e1"] and close_run["final"] == empty, (close_run["stopped"], close_run["final"]))
    check("control: closing the terminal ends its shell", close_run["gone_after"], close_run["proc"])
    check("control: closing removes the page and its row from the file",
          nav_shape(parse_nav(close_run["nav"])) == [("e4", ["e3"])], close_run["nav"])
    check("typing exit logs the page stopped", exit_run["stopped"] == ["e1"], exit_run["stopped"])
    check("typing exit changes what is shown as close does",
          exit_run["final"] is not None and exit_run["final"] == close_run["final"], (exit_run["final"], close_run["final"]))
    check("after exit the page and its row are removed from the file, as close removes them",
          nav_shape(parse_nav(exit_run["nav"])) == [("e4", ["e3"])], exit_run["nav"])
    check("typing exit ends the shell process", exit_run["gone_after"], exit_run["proc"])
    check("the ended terminal's screen is never read again (no screen of e1 after it stopped)",
          exit_run["dead_screens"] == [], exit_run["dead_screens"])


def proc_state(pid):
    """The state letter of `pid` from /proc, or None if it is gone."""
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0]
    except (FileNotFoundError, IndexError):
        return None


def exit_or_close(how):
    """Two terminals in two rows (e1 in e2, e3 in e4); row e2 selected again
    after New made e4; e1's shell prints its PID; then e1 is ended by typing
    exit (`how` = "exit") or by the pane's close. Returns what was
    observed."""
    data = WORK / f"exit-{how}-{time.time_ns()}"
    end = (4600, "type", "exit\r") if how == "exit" else (4600, "pane", {"type": "close", "page": "e1"})
    seen = {"pid": None, "alive_before": False, "proc": [], "gone_after": False, "browser_running": False,
            "nav_before": ""}
    before = set(WORK.glob("events-*.log"))

    def watch():
        start = time.time()
        log = None
        while time.time() - start < 4.2:
            new = sorted(set(WORK.glob("events-*.log")) - before)
            log = new[-1] if new else None
            if log:
                for e in events(log):
                    if e["event"] == "screen" and "SH-PID=" in e["detail"]["text"]:
                        t = e["detail"]["text"]
                        seen["pid"] = int(re.search(r"SH-PID=(\d+);RDYX", t).group(1))
                if seen["pid"]:
                    break
            time.sleep(0.1)
        pid = seen["pid"]
        if not pid:
            return
        # The file once the select (3.8 s) is handled, before the end (4.6 s).
        while time.time() - start < 6.0 and not any(
                e["event"] == "pane-message" and e["detail"]["message"].startswith("Select") for e in events(log)):
            time.sleep(0.05)
        f = data / "navigator.toml"
        seen["nav_before"] = f.read_text() if f.exists() else ""
        state = proc_state(pid)
        seen["proc"].append(("before", state))
        seen["alive_before"] = state is not None and state != "Z"
        # The exit or close is at 4.6 s; look 1.9 s after it, before the
        # browser quits at 8 s.
        time.sleep(max(0, start + 6.5 - time.time()))
        state = proc_state(pid)
        seen["proc"].append(("after", state))
        seen["gone_after"] = state is None or state == "Z"
        seen["browser_running"] = log is not None and not any(e["event"] == "exit" for e in events(log))
    log = run_browser(None, ms=8000, data_dir=data, during=watch, extra={
        "UB_TEST_SHELL": BASH,
        **script(NEW,
                 (2000, "type", "printf 'SH%s=%s;RDY%s\\n' -PID $$ X\r"),
                 (2600, "screen", ""),
                 (3000, "pane", {"type": "new"}),
                 (3800, "pane", {"type": "select", "row": "e2"}),
                 end,
                 (7000, "screen", ""))})
    ev = events(log)
    arr = arranges(ev)
    i_stop = next((i for i, e in enumerate(ev) if e["event"] == "entry-stopped"), len(ev))
    f = data / "navigator.toml"
    seen.update({
        "how": how,
        "stopped": [e["detail"]["entry"] for e in ev if e["event"] == "entry-stopped"],
        "final": (arr[-1]["selected"], arr[-1]["shown"], sorted(arr[-1]["running"])) if arr else None,
        "dead_screens": [e["detail"]["text"][-120:] for e in ev[i_stop:]
                         if e["event"] == "screen" and e["detail"]["entry"] == "e1"],
        "nav": f.read_text() if f.exists() else "",
    })
    return seen


SHELL_END = ROOT / "tests" / "support" / "shell-end.sh"
# A bar notice that says the shell ended with an error: it names an error,
# the exit status, the signal, or that the shell couldn't start.
ERROR_NOTICE = re.compile(r"error|status|signal|exit code|exited with|couldn.t start|failed to start|killed", re.I)
NOT_AN_ADDRESS = "Not an address"


def shell_end_run(label, shell, pidfile=None):
    """One terminal, made by New at start, whose shell ends by itself. The
    steps after the end observe: the focused terminal's text (5.5 s), a bar
    notice that has nothing to do with the shell (typing a non-address,
    5.7 s: a control that bar notices are seen at all), then the pane's
    second New (6.2 s: a control that the browser still handles messages).
    Returns what was observed; `pre` is the events before the second New."""
    data = WORK / f"end-{time.time_ns()}"
    seen = {"pid": None, "proc": [], "alive_before": False, "gone_after": False}

    def watch():
        start = time.time()
        # The shell-end.sh shell starts at about 1 s and ends 3 s later; its
        # PID is read and checked as soon as it is written.
        while pidfile and not seen["pid"] and time.time() - start < 3.5:
            if pidfile.exists() and pidfile.read_text().strip():
                seen["pid"] = int(pidfile.read_text().strip())
            time.sleep(0.05)
        if seen["pid"]:
            s = proc_state(seen["pid"])
            seen["proc"].append(("before", round(time.time() - start, 1), s))
            seen["alive_before"] = s is not None and s != "Z"
            time.sleep(max(0, start + 6.0 - time.time()))
            s = proc_state(seen["pid"])
            seen["proc"].append(("after", round(time.time() - start, 1), s))
            seen["gone_after"] = s is None or s == "Z"
    log = run_browser(None, ms=8000, data_dir=data, during=watch, extra={
        "UB_TEST_SHELL": shell,
        **script(NEW,
                 (2200, "screen", ""),
                 (5500, "screen", ""),
                 (5700, "bar", {"type": "navigate", "input": "hello"}),
                 (6200, "pane", {"type": "new"}),
                 (7200, "screen", ""))})
    ev = events(log)
    news = [i for i, e in enumerate(ev) if e["event"] == "pane-message" and e["detail"]["message"] == "New"]
    i_new = news[1] if len(news) > 1 else None
    pre = ev[:i_new] if i_new is not None else ev
    post = ev[i_new:] if i_new is not None else []
    i_end = next((i for i, e in enumerate(pre) if e["event"] in ("shell-exited", "shell-failed")
                  and e["detail"]["entry"] == "e1"), None)
    after_end = pre[i_end:] if i_end is not None else []
    arr = arranges(pre)
    notices = [e["detail"]["notice"] for e in after_end if e["event"] == "address" and e["detail"]["notice"]]
    f = data / "navigator.toml"
    seen.update({
        "ended": i_end is not None,
        "stopped": [e["detail"]["entry"] for e in pre if e["event"] == "entry-stopped"],
        "last_arrange": arr[-1] if arr else None,
        "early_screen": [e["detail"]["text"] for e in pre if e["event"] == "screen"][:1],
        "dead_screens": [e["detail"]["text"][-120:] for e in after_end
                         if e["event"] == "screen" and e["detail"]["entry"] == "e1"],
        "shell_notices": [n for n in notices if not n.startswith(NOT_AN_ADDRESS)],
        "control_notice": any(n.startswith(NOT_AN_ADDRESS) for n in notices),
        "opened_pre": [e["detail"]["entry"] for e in pre if e["event"] == "entry-opened"
                       and e["detail"]["kind"] == "terminal"],
        "opened_post": [e["detail"]["entry"] for e in post if e["event"] == "entry-opened"
                        and e["detail"]["kind"] == "terminal"],
        "new_handled": i_new is not None,
        "ran_to_exit": any(e["event"] == "exit" for e in ev),
        "listed": any(e["event"] == "pane" and any(p.get("id") == "e1" for p in pane_pages(e["detail"]))
                      for e in pre),
        "nav": f.read_text() if f.exists() else "",
    })
    return seen


def scenario_shell_end():
    """D53: a shell that ends by itself closes its terminal as the close
    button does; an error end gets a one-line bar notice, a clean one none;
    a terminal whose shell ended is never replaced automatically, so a shell
    that ends at once can't start an endless cycle of new terminals."""
    cases = []  # (label, shell, error?, pidfile)
    for label, args, error in [("exit 3 after running", "status 3", True),
                               ("killed by a signal", "signal KILL", True),
                               ("exit 0 after running", "status 0", False)]:
        pf = WORK / f"pid-{time.time_ns()}"
        cases.append((label, f"/bin/sh {SHELL_END} {pf} 3 {args}", error, pf))
    cases += [("/bin/false at once", "/bin/false", True, None),
              ("a shell that can't start", "/nonexistent/shell", True, None),
              ("/bin/true at once", "/bin/true", False, None)]
    for label, shell, error, pf in cases:
        r = shell_end_run(label, shell, pf)
        # Controls: the shell ended (as the browser saw it), and while it ran
        # it was a real process the terminal showed; bar notices are seen in
        # this run; the browser ran to its scheduled exit.
        check(f"control ({label}): the browser saw the shell end", r["ended"], r["stopped"])
        if pf:
            check(f"control ({label}): the shell ran and the terminal showed it",
                  r["early_screen"] and "SHELL-END-RUNNING" in r["early_screen"][0], r["early_screen"])
            check(f"control ({label}): its process was running before it ended",
                  r["pid"] is not None and r["alive_before"], r["proc"])
        check(f"control ({label}): a bar notice (a typed non-address) is seen after the end",
              r["control_notice"], r["shell_notices"])
        check(f"control ({label}): the browser ran to its scheduled exit", r["ran_to_exit"], [])
        # Claim 1: it closes as the close button does: the page is removed
        # (D41), and as its row was the selected one, the empty view shows.
        la = r["last_arrange"]
        check(f"{label}: the terminal closes (page stopped, not running, nothing selected)",
              r["stopped"] == ["e1"] and la is not None and "e1" not in la["running"] and la["shown"] == []
              and la["selected"] is None, (r["stopped"], la))
        check(f"control ({label}): the pane listed the terminal before it ended", r["listed"], [])
        pages = nav_pages(parse_nav(r["nav"]))
        check(f"{label}: the ended terminal is removed from the file (version 2)",
              parse_nav(r["nav"]) is not None and parse_nav(r["nav"]).get("version") == 2
              and "e1" not in [p.get("id") for p in pages], r["nav"])
        check(f"{label}: the dead terminal's text isn't shown afterwards", r["dead_screens"] == [], r["dead_screens"])
        if pf:
            check(f"{label}: the shell's process is gone", r["gone_after"], r["proc"])
        # Claim 2: an error gets a one-line notice; a clean exit none.
        if error:
            check(f"{label}: the bar shows a one-line notice that the shell ended with an error",
                  any(ERROR_NOTICE.search(n) and "\n" not in n for n in r["shell_notices"]), r["shell_notices"])
        else:
            check(f"{label}: no notice appears in the bar", r["shell_notices"] == [], r["shell_notices"])
        # Claim 3: no automatic replacement. Before the second New, only the
        # first New's terminal was made; the second makes exactly one more
        # (whose shell ends the same way, and isn't replaced either).
        check(f"{label}: no terminal is made automatically (only the first New's, through 6.2 s)",
              r["opened_pre"] == ["e1"], r["opened_pre"])
        check(f"control ({label}): the pane's second New is handled afterwards and makes one terminal",
              r["new_handled"] and r["opened_post"][:1] == ["e3"], r["opened_post"])
        check(f"{label}: the new terminal isn't replaced automatically either (2 made in all)",
              r["new_handled"] and len(r["opened_pre"]) + len(r["opened_post"]) == 2,
              (r["opened_pre"], r["opened_post"]))


def scenario_address_after_last_terminal():
    """D53: when the only terminal's shell ends, the empty view shows and the
    address field still takes typed input: an address typed into it loads."""
    # Positive control: typing into the address field loads a page in this
    # setup (a page shown, no terminal involved).
    reset_server_log()

    def type_on_page():
        wid = window_id()
        time.sleep(2.5)
        type_address(wid, "localhost:8080/typed-control")
        time.sleep(1.5)
    run_browser("http://localhost:8080/start-control", ms=6000, during=type_on_page)
    p = paths()
    check("control: the start page loaded", "/start-control" in p, p)
    check("control: an address typed into the field loads", "/typed-control" in p, p)

    # The only terminal (made by New) has a shell that ends at once; then an
    # address is typed.
    reset_server_log()
    seen = {"wid": None, "typed_at": None}
    t0 = time.time()

    def type_after_end():
        seen["wid"] = wid = window_id()
        time.sleep(max(0, t0 + 3.5 - time.time()))
        seen["typed_at"] = round(time.time() - t0, 1)
        if wid:
            type_address(wid, "localhost:8080/after-last-terminal")
        time.sleep(2.0)
    data = WORK / f"last-term-{time.time_ns()}"
    log = run_browser(None, ms=7500, data_dir=data, during=type_after_end,
                      extra={"UB_TEST_SHELL": "/bin/true", **script(NEW)})
    ev = events(log)
    i_end = next((i for i, e in enumerate(ev) if e["event"] in ("shell-exited", "shell-failed")
                  and e["detail"]["entry"] == "e1"), None)
    i_nav = next((i for i, e in enumerate(ev) if e["event"] == "chrome-message"
                  and "after-last-terminal" in e["detail"]["message"]), None)
    before_typing = ev[:i_nav] if i_nav is not None else ev
    arr = arranges(before_typing)
    opened = [e["detail"]["entry"] for e in ev if e["event"] == "entry-opened"]
    p = paths()
    # Controls: the terminal was opened, its shell really ended and the
    # browser stopped the page; before the typing, the empty view showed
    # (nothing selected or shown, nothing running); the window was found to
    # type into.
    check("control (last terminal): New's terminal opened", opened[:1] == ["e1"], opened)
    check("control (last terminal): its shell ended", i_end is not None,
          [e["event"] for e in ev][:20])
    check("control (last terminal): the page stopped",
          any(e["event"] == "entry-stopped" and e["detail"]["entry"] == "e1" for e in ev), [])
    check("control (last terminal): the empty view showed before typing (nothing selected, shown or running)",
          bool(arr) and arr[-1]["selected"] is None and arr[-1]["shown"] == [] and arr[-1]["running"] == [], arr[-1:])
    check("control (last terminal): the window was found and typed into", seen["wid"] is not None, seen)
    # Claim: the address field works after the last terminal closed.
    check("after the last terminal closes, the typed address reaches the browser", i_nav is not None,
          [e["detail"]["message"] for e in ev if e["event"] == "chrome-message"])
    check("after the last terminal closes, an address typed into the field loads",
          "/after-last-terminal" in p, (p, seen))


def scenario_paste():
    """D11, D36: a paste never runs anything; pastes with line breaks or
    hidden or control characters are refused; one line reaches the prompt."""
    for name, shell in [("bash", BASH), ("zsh", ZSH)]:
        log = run_browser(None, ms=6000, extra={
            "UB_TEST_SHELL": shell,
            **script(NEW, (2000, "paste", "echo pasted-$((1+1))"),
                     (3000, "screen", ""),
                     (3500, "type", "\r"),
                     (4500, "screen", ""))})
        sc = screens(log)
        before = sc[0] if sc else ""
        after = sc[-1] if sc else ""
        check(f"{name}: a one-line paste reaches the prompt", "echo pasted-$((1+1))" in before, before)
        check(f"{name}: it doesn't run before Enter", "pasted-2" not in before.replace("echo pasted-$((1+1))", ""), before)
        check(f"{name}: it runs after Enter", "pasted-2" in after.replace("echo pasted-$((1+1))", ""), after)

    for label, text in [("zero-width space", "echo hidden\u200b"), ("escape sequence", "x\u001b[201~echo PWNED"),
                        ("text-direction override", "echo \u202eabc"), ("line break", "echo one-$((5+5))\necho two"),
                        ("trailing newline", "echo one-$((5+5))\n"), ("Windows line break", "echo one-$((5+5))\r\n")]:
        # After the paste, Enter and a marker command are typed: the marker
        # shows the shell was alive and reading, so an empty screen can't
        # pass for a refused paste, and Enter would run anything that got in.
        log = run_browser(None, ms=5500, extra={
            "UB_TEST_SHELL": BASH,
            **script(NEW, (2000, "paste", text), (3000, "type", "\r"), (3300, "type", "echo alive-$((3+4))\r"),
                     (4300, "screen", ""))})
        ev = events(log)
        pastes = [e["detail"] for e in ev if e["event"] == "paste"]
        sc = screens(log)
        last = sc[-1] if sc else ""
        check(f"a paste with a {label} is refused", pastes and pastes[0]["accepted"] is False, pastes)
        check(f"the shell was alive and reading after it ({label})", "alive-7" in last, last[-300:])
        rest = last.replace("echo alive-$((3+4))", "")
        check(f"nothing of it reaches the shell ({label})",
              "echo" not in rest and "PWNED" not in rest and "one-10" not in rest and "hidden" not in rest
              and "abc" not in rest, last[-300:])

    # A large paste reaches the shell whole (it is bigger than one keystroke
    # message may be).
    big = "#" + "x" * (100 * 1024)
    log = run_browser(None, ms=7000, extra={
        "UB_TEST_SHELL": f"/usr/bin/python3 {ROOT / 'tests' / 'support' / 'count-input.py'}",
        **script(NEW, (2000, "paste", big), (6000, "screen", ""))})
    sc = screens(log)
    pastes = [e["detail"] for e in events(log) if e["event"] == "paste"]
    check("a 100 KB paste is accepted", pastes and pastes[0]["accepted"] is True, pastes)
    check("and reaches the program whole", sc and f"GOT {len(big)}" in sc[-1], sc[-1][-200:] if sc else sc)


def scenario_pane_and_navigator():
    """M2 and M3: the menu button opens and closes the pane, which leaves
    nothing on screen when closed; New and close (D41: close removes the
    page); hidden pages keep running; the navigator survives relaunch, and
    the launch shows the empty view (D54)."""
    # Click the menu button, open and closed; New in between (as the pane's
    # message: the pane's buttons are T10's).
    data = WORK / f"nav-{time.time_ns()}"
    # Points inside where the pane opens, away from any text, and a point
    # well inside the content area (last), read from the display with the
    # pane closed, open, and closed again.
    PANE_POINTS = [(130, 600), (240, 400), (700, 600)]
    px = {}

    def clicks():
        wid = window_id()
        time.sleep(2.5)
        screenshot("m2-pane-closed")
        px["before"] = window_pixels(wid, PANE_POINTS)
        xdo("mousemove", "--window", wid, "25", "22", "click", "1")
        time.sleep(1.0)
        screenshot("m2-pane-open")
        px["open"] = window_pixels(wid, PANE_POINTS)
        time.sleep(1.5)  # the second New, at 4.0 s
        screenshot("m2-new-terminal")
        xdo("mousemove", "--window", wid, "25", "22", "click", "1")
        time.sleep(1.0)
        px["after"] = window_pixels(wid, PANE_POINTS)
    log = run_browser(None, ms=9000, data_dir=data, during=clicks, extra={
        "UB_TEST_SHELL": BASH, **script(NEW, (4000, "pane", {"type": "new"}))})
    def content_fills(shot):
        # The pane's area shows exactly what the content area shows.
        return bool(shot) and shot[0] == shot[2] and shot[1] == shot[2]
    check("on screen, the content fills the window before the pane opens", content_fills(px.get("before")), px)
    check("on screen, the open pane covers its area", px.get("open") and px.get("before")
          and all(o != b for o, b in zip(px["open"][:2], px["before"][:2])), px)
    check("on screen, the closed pane leaves nothing: its area shows the content again",
          content_fills(px.get("after")), px)
    arr = arranges(events(log))
    check("the menu button opens the pane", any(a["pane"] for a in arr), arr)
    check("New makes and shows a second terminal, in a second row",
          any(a["selected"] == "e4" and a["shown"] == ["e3"] for a in arr), [a["shown"] for a in arr])
    check("the menu button closes the pane, and the content takes the space",
          arr and arr[-1]["pane"] is False and arr[-1]["area"][0] == 0 and (arr[-1]["left"] or [None])[0] == 0,
          arr[-1:])
    check("two terminals are saved, one row each",
          nav_shape(read_nav(data)) == [("e2", ["e1"]), ("e4", ["e3"])]
          and [p.get("kind") for p in nav_pages(read_nav(data))] == ["terminal", "terminal"], read_nav(data))

    # A hidden page keeps running; closing stops it and removes it (D41).
    reset_server_log()
    data = WORK / f"life-{time.time_ns()}"
    snap = {}

    def before_close():
        # Between New (3.5 s) and close (6.5 s): the page is still listed, so
        # the removal check below can't pass for want of a page.
        time.sleep(5.5)
        f = data / "navigator.toml"
        snap["nav"] = f.read_text() if f.exists() else ""
    log = run_browser(None, ms=9000, data_dir=data, during=before_close, extra={
        "UB_TEST_SHELL": BASH,
        **script((1500, "bar", {"type": "navigate", "input": "localhost:8080/timer"}),  # e1 in e2
                 (3500, "pane", {"type": "new"}),                                      # e3 in e4; e1 hidden
                 (6500, "pane", {"type": "close", "page": "e1"}))})
    ev = events(log)
    t_hide = next(iter(pane_message_times(ev, "New")), None)
    t_close = next(iter(pane_message_times(ev, "Close")), None)
    ticks = [e["t"] for e in server_log() if e["path"].startswith("/tick")]
    check("a typed address with nothing selected makes a page in a new row",
          any(e["event"] == "entry-opened" and e["detail"] == {"entry": "e1", "kind": "page"} for e in ev), [])
    hidden = [t for t in ticks if t_hide and t_close and t_hide + 0.5 < t < t_close] if t_hide and t_close else []
    after = [t for t in ticks if t_close and t > t_close + 0.7]
    check("the page keeps running while hidden (3 s hidden)", len(hidden) >= 5, (len(hidden), t_hide, t_close))
    check("closing stops it", t_close is not None and after == [], len(after))
    stopped = [e for e in ev if e["event"] == "entry-stopped"]
    check("closing stops the page's view", any(e["detail"]["entry"] == "e1" for e in stopped), stopped)
    check("control: before the close, the file held the page and its address",
          nav_shape(parse_nav(snap.get("nav", ""))) == [("e2", ["e1"]), ("e4", ["e3"])]
          and "localhost:8080/timer" in snap.get("nav", ""), snap)
    check("closing removes the page, and its row, from the navigator (D41)",
          nav_shape(read_nav(data)) == [("e4", ["e3"])], read_nav(data))

    # A refused typed address makes no page; closing the only terminal shows
    # the empty view (D54), and the old shell's last events are dropped.
    data = WORK / f"refused-{time.time_ns()}"
    log = run_browser(None, ms=6000, data_dir=data, extra={
        "UB_TEST_SHELL": BASH,
        **script(NEW,
                 (1500, "bar", {"type": "navigate", "input": "http://public.test/"}),
                 (2500, "pane", {"type": "close", "page": "e1"}))})
    ev = events(log)
    opened = [e["detail"] for e in ev if e["event"] == "entry-opened"]
    nav = read_nav(data)
    # Positive control: the typed address was handled, and refused.
    check("the typed address was refused with a notice",
          any(e["event"] == "address" and e["detail"]["notice"].startswith("Refused: plain HTTP") for e in ev), [])
    check("a typed address the policy refuses makes no page",
          not any(o["kind"] == "page" for o in opened)
          and not any(p.get("kind") == "page" for p in nav_pages(nav)), (opened, nav))
    arr = arranges(ev)
    check("closing the only terminal shows the empty view (nothing selected, shown or running)",
          arr and arr[-1]["selected"] is None and arr[-1]["shown"] == [] and arr[-1]["running"] == [], arr[-1:])
    check("closing the only terminal leaves no rows", nav_shape(nav) == [], nav)
    exited = [e for e in ev if e["event"] == "shell-exited"]
    stale = [e["detail"]["key"] for e in ev if e["event"] == "stale-event"]
    # Positive control: the closed shell's exit did happen, and was dropped.
    check("the closed shell's exit arrives and is dropped as stale", any(k.startswith("e1#") for k in stale), stale)
    check("the closed shell's exit is not handled", exited == [], exited)

    # Changes a page makes by itself are not written as they happen: a page
    # changing its title 50 times is written once, at quit (no user action
    # follows the typed address). Adapted from the check that such changes
    # were batched once a second.
    data = WORK / f"title-flood-{time.time_ns()}"
    log = run_browser(None, ms=7000, data_dir=data, extra={
        "UB_TEST_SHELL": BASH,
        **script((1500, "bar", {"type": "navigate", "input": "localhost:8080/title-flood"}))})
    ev = events(log)
    nav = (data / "navigator.toml").read_text()
    i_nav = next((i for i, e in enumerate(ev) if e["event"] == "chrome-message" and "title-flood" in e["detail"]["message"]), None)
    i_typed = next((i for i, e in enumerate(ev) if i_nav is not None and i > i_nav and e["event"] == "navigator-saved"), None)
    i_exit = next((i for i, e in enumerate(ev) if e["event"] == "exit"), None)
    titles = pane_titles(ev)
    # Positive controls: the typed address was saved at once, the flood
    # reached the browser, and the browser quit by itself.
    check("title flood: the typed address is saved at once", i_typed is not None, [e["event"] for e in ev[i_nav or 0:][:12]])
    check("title flood: the page's titles reached the browser (Title 50 seen)", "Title 50" in titles, titles[-3:])
    check("title flood: the browser quit by itself", i_exit is not None, [])
    saves = [i for i, e in enumerate(ev) if e["event"] == "navigator-saved"]
    # The save at quit is the one logged just before or just after "exit".
    during = [i for i in saves if i_typed is not None and i_exit is not None
              and i_typed < i and i not in (i_exit - 1, i_exit + 1)]
    check("a page changing its title often is not written while it changes", i_exit is not None and during == [],
          (during, i_exit))
    check("title flood: it is written at quit", i_exit is not None and (i_exit - 1 in saves or i_exit + 1 in saves),
          (saves[-2:], i_exit))
    check("its last title is saved", [p.get("title") for p in nav_pages(parse_nav(nav))] == ["Title 50"], nav)

    # Relaunch: the rows and their order survive; the launch shows the empty
    # view, and nothing loads or runs until a row is selected (D54).
    data = WORK / f"relaunch-{time.time_ns()}"
    run_browser(None, ms=6000, data_dir=data, extra={
        "UB_TEST_SHELL": BASH,
        **script((1500, "bar", {"type": "navigate", "input": "localhost:8080/first-page"}),  # e1 in e2
                 (3000, "pane", {"type": "new"}))})                                         # e3 in e4
    saved = (data / "navigator.toml").read_text()
    reset_server_log()
    log = run_browser(None, ms=4000, data_dir=data, extra={"UB_TEST_SHELL": BASH})
    again = (data / "navigator.toml").read_text()
    ev = events(log)
    arr = arranges(ev)
    check("the saved page holds its address",
          [p.get("url") for p in nav_pages(parse_nav(saved))][:1] == ["http://localhost:8080/first-page"], saved)
    check("the rows survive relaunch in their order, unchanged",
          saved == again and nav_shape(parse_nav(again)) == [("e2", ["e1"]), ("e4", ["e3"])], again)
    check("nothing is selected or running at relaunch",
          arr and all(a["selected"] is None and a["shown"] == [] and a["running"] == [] for a in arr), arr[:1])
    check("no page or terminal is opened at relaunch", not any(e["event"] == "entry-opened" for e in ev), [])
    check("no page loads until its row is selected", "/first-page" not in paths(), paths())
    # Positive control: selecting the saved page's row loads it.
    reset_server_log()
    run_browser(None, ms=4000, data_dir=data, extra={
        "UB_TEST_SHELL": BASH, **script((1500, "pane", {"type": "select", "row": "e2"}))})
    check("the saved page loads when its row is selected", "/first-page" in paths(), paths())

    # A damaged navigator file is kept aside and the browser starts with the
    # empty view, and says so: a damaged version-1 file, and a version-2 file
    # with an id the IPC section of ui.md would refuse.
    for label, text in [("version 1", "version = 1\n[[entry]]\nid = 7\n"),
                        ("version 2", 'version = 2\n[[row]]\nid = "x"\nfolder = ""\n[row.left]\n'
                                      'id = "e1"\ntitle = ""\nurl = ""\nkind = "terminal"\n')]:
        data = WORK / f"damaged-{time.time_ns()}"
        data.mkdir()
        (data / "navigator.toml").write_text(text)
        log = run_browser(None, ms=3500, data_dir=data, extra={"UB_TEST_SHELL": BASH})
        ev = events(log)
        kept = list(data.glob("navigator.toml.damaged-*"))
        panes = [e["detail"] for e in ev if e["event"] == "pane"]
        arr = arranges(ev)
        check(f"a damaged navigator file ({label}) is kept aside", len(kept) == 1 and kept[0].read_text() == text, kept)
        check(f"after a damaged file ({label}) the browser starts with the empty view and says so",
              panes and "couldn't be read" in panes[0]["notice"] and panes[0].get("rows") == []
              and arr and all(a["selected"] is None for a in arr), (panes[:1], arr[:1]))


def file_stat(f):
    """What a rewrite of `f` changes, observed from outside the browser: the
    browser renames a new file over the old one, so a rewrite gives a new
    inode (or, if the number is reused, new times)."""
    try:
        s = os.stat(f)
        return (s.st_ino, s.st_mtime_ns, s.st_ctime_ns)
    except FileNotFoundError:
        return None


def latest_log(before):
    """The newest event log not in `before` (the run that has just started)."""
    new = sorted(set(WORK.glob("events-*.log")) - before)
    return new[-1] if new else None


def scenario_navigator_writes():
    """navigator.toml (version 2, D44) is written when its text changes, and
    only then: after each structural action (pair, unpair, move, close) the
    file holds the rows as they now are; selecting rows and clicking views,
    which change only the selection and the focus, don't rewrite it; exit
    with nothing pending doesn't either. Observed from outside, by the
    file's stat and text."""
    data = WORK / f"writes-{time.time_ns()}"
    f = data / "navigator.toml"
    ms = 12500
    polls = []  # (wall time, stat, text), taken while the browser runs
    clicked = {}
    before = set(WORK.glob("events-*.log"))

    def drive():
        # Polls the file; once the third select is handled, clicks the right
        # view of the selected pair, then its left view: real clicks, which
        # move the focus (D38) and change nothing in the file.
        wid = window_id()
        end = time.time() + ms / 1000 + 3
        while time.time() < end:
            st = file_stat(f)
            try:
                text = f.read_text() if st else ""
            except FileNotFoundError:
                text = ""
            polls.append((time.time(), st, text))
            if wid and "right" not in clicked:
                log = latest_log(before)
                if log and len(pane_message_times(events(log), "Select")) >= 3:
                    time.sleep(0.4)
                    clicked["right"] = time.time()
                    xdo("mousemove", "--window", wid, "900", "400", "click", "1")
                    time.sleep(0.5)
                    clicked["left"] = time.time()
                    xdo("mousemove", "--window", wid, "300", "400", "click", "1")
            time.sleep(0.05)
    log = run_browser(None, ms=ms, data_dir=data, during=drive, extra={
        "UB_TEST_SHELL": BASH,
        **script((1500, "bar", {"type": "navigate", "input": "localhost:8080/download-page"}),  # e1 in e2
                 (2500, "pane", {"type": "new"}),                                               # e3 in e4
                 (3000, "pane", {"type": "new"}),                                               # e5 in e6
                 (3500, "pane", {"type": "pair", "page": "e3", "row": "e2", "side": "right"}),  # e2 = e1 | e3
                 # quiet: 2 s
                 (5500, "pane", {"type": "select", "row": "e2"}),
                 (6000, "pane", {"type": "select", "row": "e6"}),
                 (6500, "pane", {"type": "select", "row": "e2"}),
                 # the clicks, about 7 and 7.5 s; quiet to 9 s
                 (9000, "pane", {"type": "unpair", "row": "e2"}),     # e2 = e1, then e7 = e3
                 (10000, "pane", {"type": "move", "row": "e6", "to": 0}),
                 (11000, "pane", {"type": "close", "page": "e5"}))})  # e6 goes
    final = file_stat(f)
    ev = events(log)

    def first(kind):
        return next(iter(pane_message_times(ev, kind)), None)
    t_pair, t_unpair, t_move, t_close = first("Pair"), first("Unpair"), first("Move"), first("Close")
    t_select = first("Select")

    def changes(a, b):
        """Rewrites seen between wall times a and b: stat changes from the
        last poll before a."""
        before = [s for t, s, _ in polls if t < a]
        inside = [s for t, s, _ in polls if a <= t < b]
        if not before or not inside:
            return None
        seen, n = before[-1], 0
        for s in inside:
            if s != seen:
                n, seen = n + 1, s
        return n

    def shape_at(t):
        """The rows the file held at wall time t (the last poll before it)."""
        texts = [x for tt, _, x in polls if tt < t]
        return nav_shape(parse_nav(texts[-1])) if texts else None

    # Positive controls: the timeline happened as scripted, the polls cover
    # it, the file was settled before the selects, the selects changed the
    # selected row, and the clicks reached the browser and moved the focus.
    ok = bool(t_pair and t_select and t_unpair and t_move and t_close
              and t_pair < t_select < t_unpair < t_move < t_close)
    check("writes: control: pair, selects, unpair, move and close arrived in order",
          ok, (t_pair, t_select, t_unpair, t_move, t_close))
    check("writes: control: the file existed and was polled through the run",
          ok and polls and polls[0][0] < t_pair and polls[-1][0] > t_close + 1.0
          and all(s is not None for t, s, _ in polls if t > t_pair), (len(polls),))
    check("writes: control: the file was quiet for 1 s before the selects (a settled baseline)",
          ok and changes(t_select - 1.0, t_select) == 0, changes(t_select - 1.0, t_select) if ok else None)
    arr = [(e["t"], e["detail"]) for e in ev if e["event"] == "arrange"]
    sel = [a["selected"] for t, a in arr if ok and t_select <= t < t_unpair]
    check("writes: control: selecting really changed the selected row (e2, e6, e2)",
          [s for i, s in enumerate(sel) if i == 0 or s != sel[i - 1]][:3] == ["e2", "e6", "e2"], sel)
    clicks = [(e["t"], e["detail"]["page"]) for e in ev if e["event"] == "view-clicked"]
    focus = [e["detail"]["page"] for e in ev if e["event"] == "focus" and clicked and e["t"] >= clicked["right"]]
    check("writes: control: both clicks reached the browser (the right view's page e3, then the left's e1)",
          [p for t, p in clicks if clicked and t >= clicked["right"]][:2] == ["e3", "e1"], (clicks, clicked))
    check("writes: control: the clicks moved the focus (to e3, then to e1)", focus[:2] == ["e3", "e1"], focus)

    # The claim, quiet part: selects and clicks don't rewrite the file.
    n = changes(t_select, t_unpair) if ok else None
    check("selecting rows and clicking views doesn't rewrite navigator.toml", n == 0, f"{n} rewrites")
    # The claim, structural part: each action rewrites the file, which then
    # holds version 2 with the rows as they now are.
    for label, t, want in [
        ("pairing e3 into e2 on the right", t_pair, [("e2", ["e1", "e3"]), ("e6", ["e5"])]),
        ("unpairing e2 (left first; the right page gets a new row after it)", t_unpair,
         [("e2", ["e1"]), ("e7", ["e3"]), ("e6", ["e5"])]),
        ("moving e6 to the top", t_move, [("e6", ["e5"]), ("e2", ["e1"]), ("e7", ["e3"])]),
        ("closing e5 (its row goes)", t_close, [("e2", ["e1"]), ("e7", ["e3"])]),
    ]:
        n = changes(t, t + 0.9) if ok else None
        check(f"{label} rewrites navigator.toml (within 0.9 s)", n and n >= 1, f"{n} rewrites")
        got = shape_at(t + 0.9) if ok else None
        check(f"after {label}, the file is version 2 with those rows", got == want, (got, want))
    last = polls[-1][1] if polls else None
    check("exit with nothing pending doesn't rewrite it", final is not None and final == last, (last, final))
    pages = nav_pages(read_nav(data))
    check("the final file holds the page and the terminal, with their kinds and the page's address",
          [(p.get("id"), p.get("kind")) for p in pages] == [("e1", "page"), ("e3", "terminal")]
          and pages[0].get("url") == "http://localhost:8080/download-page", pages)
    # Positive control for exit: a page's title, set about a second before
    # exit with no user action after it, is in the file after it (written at
    # quit).
    data2 = WORK / f"writes-exit-{time.time_ns()}"
    run_browser(None, ms=2600, data_dir=data2, extra={
        "UB_TEST_SHELL": BASH,
        **script((1500, "bar", {"type": "navigate", "input": "localhost:8080/download-page"}))})
    titles = [p.get("title") for p in nav_pages(read_nav(data2))]
    check("a page title set just before exit is in the file after it", titles == ["download"], titles)


def poll_file(f, until, polls):
    """Appends (wall time, stat, text) for `f` every 50 ms until `until`."""
    while time.time() < until:
        st = file_stat(f)
        try:
            text = f.read_text() if st else ""
        except FileNotFoundError:
            text = ""
        polls.append((time.time(), st, text))
        time.sleep(0.05)


def scenario_page_changes_wait_for_the_user():
    """No timers: the navigator file is written at once after a user action
    that changes it, and at quit; a page's own title change is not written
    on a timer, only with the next user action that saves, or at quit.
    Observed from outside, by the file's stat and text."""
    LATE = "LATE-TITLE-SET"

    def t_of(ev, pred):
        return next((e["t"] for e in ev if pred(e)), None)

    def title_seen(ev):
        return t_of(ev, lambda e: e["event"] == "pane" and any(x.get("title") == LATE for x in pane_pages(e["detail"])))

    # 1. A following user action writes it.
    data = WORK / f"late-title-{time.time_ns()}"
    f = data / "navigator.toml"
    ms = 10000
    polls = []
    log = run_browser(None, ms=ms, data_dir=data, during=lambda: poll_file(f, time.time() + ms / 1000 + 3, polls), extra={
        "UB_TEST_SHELL": BASH,
        **script((1500, "bar", {"type": "navigate", "input": "localhost:8080/late-title"}),  # e1 in e2; the
                 # page sets its title 1.5 s after it loads, about 3.2 s
                 (7500, "pane", {"type": "new"}))})                                     # e3 in e4: a user action
    ev = events(log)
    t_typed = t_of(ev, lambda e: e["event"] == "chrome-message" and "late-title" in e["detail"]["message"])
    t_title = title_seen(ev)
    t_new = next(iter(pane_message_times(ev, "New")), None)
    ok = bool(t_typed and t_title and t_new)
    # Positive controls: the timeline happened (typed address, the page's
    # title reaching the browser, then the user's New, with 3 s of quiet
    # between the title and New); the typed address was written at once; the
    # polls cover the run.
    check("late title: the typed address, the page's title and the user's New happened in order, 3 s apart",
          ok and t_typed < t_title and t_title + 3.0 < t_new, (t_typed, t_title, t_new))
    after_typed = [txt for t, st, txt in polls if ok and t_typed < t < t_typed + 0.5]
    check("late title: the typed address is written at once (within 0.5 s)",
          any("localhost:8080/late-title" in x for x in after_typed), after_typed[-1:])
    check("late title: the file was polled through the run",
          ok and polls and polls[0][0] < t_typed and polls[-1][0] > t_new + 1.0, len(polls))
    # The claim: nothing is written from shortly after the typed address
    # until the user's next action, though the page set its title (and its
    # first title) in between; then the action writes the new title.
    quiet = [(t, st, txt) for t, st, txt in polls if ok and t_typed + 0.5 <= t < t_new]
    stats = {st for t, st, txt in quiet}
    check("a page's own title change is not written while the user does nothing (3 s and more)",
          ok and quiet and len(stats) == 1, f"{len(stats)} different file states in {len(quiet)} polls")
    check("a page's own title change is not in the file before the user's next action",
          ok and quiet and all(LATE not in txt for t, st, txt in quiet), [txt for t, st, txt in quiet][-1:])
    after_new = [txt for t, st, txt in polls if ok and t_new <= t < t_new + 1.0]
    check("the user's next action writes the page's new title (within 1 s)",
          any(LATE in x for x in after_new), after_new[-1:])

    # 2. Quitting writes it.
    data = WORK / f"late-title-quit-{time.time_ns()}"
    f = data / "navigator.toml"
    ms = 6500
    polls = []
    log = run_browser(None, ms=ms, data_dir=data, during=lambda: poll_file(f, time.time() + ms / 1000 + 3, polls), extra={
        "UB_TEST_SHELL": BASH,
        **script((1500, "bar", {"type": "navigate", "input": "localhost:8080/late-title"}))})
    ev = events(log)
    t_title = title_seen(ev)
    t_exit = t_of(ev, lambda e: e["event"] == "exit")
    final = f.read_text() if f.exists() else ""
    check("late title at quit: the page's title reached the browser, 3 s before quit",
          t_title and t_exit and t_title + 3.0 < t_exit, (t_title, t_exit))
    before_exit = [txt for t, st, txt in polls if t_title and t_exit and t_title < t < t_exit - 0.2]
    check("late title at quit: the file existed and was polled before quit", bool(before_exit) and all(before_exit), len(before_exit))
    check("late title at quit: not in the file while the browser ran",
          bool(before_exit) and all(LATE not in x for x in before_exit), before_exit[-1:])
    check("quitting writes the page's new title", LATE in final, final)


def notice_pixel_run(label, point, trigger, notice_seen, action, hold, setup=()):
    """Runs the browser, triggers a notice (`trigger`, a script step, after
    the steps in `setup`, if any), and
    reads the display's colour at `point` (window coordinates, inside the
    notice's padding): before the notice, 1 s after it, `hold` s after it
    with no action, and 1 s after `action` (a function of the window id), a
    user action in the view. `notice_seen(event)` says which logged event
    is the notice. Returns what was observed."""
    seen = {"before": None, "shown": None, "held": None, "after": None, "t_before": None, "t_notice": None}
    before_logs = set(WORK.glob("events-*.log"))

    def drive():
        wid = window_id()
        seen["wid"] = wid
        start = time.time()
        log = None
        while time.time() - start < 15 and seen["t_notice"] is None:
            new = sorted(set(WORK.glob("events-*.log")) - before_logs)
            log = new[-1] if new else None
            evs = events(log) if log else []
            if seen["before"] is None and any(e["event"] == "content-rules-installed" for e in evs):
                time.sleep(1.0)
                seen["t_before"] = time.time()
                seen["before"] = window_pixels(wid, [point])
            hit = next((e for e in evs if notice_seen(e)), None)
            if hit:
                seen["t_notice"] = hit["t"]
            time.sleep(0.05)
        t = seen["t_notice"]
        if t is None or not wid:
            return
        time.sleep(max(0, t + 1.0 - time.time()))
        seen["shown"] = window_pixels(wid, [point])
        screenshot(f"notice-{label}-shown")
        time.sleep(max(0, t + hold - time.time()))
        seen["held"] = window_pixels(wid, [point])
        seen["t_held"] = round(time.time() - t, 1)
        screenshot(f"notice-{label}-held")
        action(wid)
        time.sleep(1.0)
        seen["after"] = window_pixels(wid, [point])
        screenshot(f"notice-{label}-after-action")

    log = run_browser(None, ms=int((hold + 9) * 1000), during=drive, extra={"UB_TEST_SHELL": BASH, **script(*setup, trigger)})
    seen["events"] = events(log)
    return seen


# Inside the notices' padding, clear of their text: the bar's notice ends
# 8 px inside the field's right edge, which is 8 px inside the window's;
# the terminal's notice ends 12 px from the content view's right and bottom.
BAR_NOTICE_POINT = (1180, 22)
# The first row in the open pane, as the pane is laid out today: the pane
# starts below the bar (44 px); its buttons take 53 px, the list's padding
# 8 px, and a row is 40 px tall. T10 redraws the pane and may move it.
PANE_FIRST_ENTRY = ("100", "125")
TERMINAL_NOTICE_POINT = (1184, 784)


def scenario_notices():
    """No timers: the bar's notice and the terminal's notice stay until the
    user's next action in that view, rather than hiding after 4 or 6 s.
    Observed on the display, at a point inside each notice."""
    def check_run(label, r, hold):
        # Positive controls: the notice was logged; the point was read before
        # it and shows something else once it appears (so the point is on
        # the notice, and an unchanged display can't pass).
        check(f"{label}: control: the notice was given", r["t_notice"] is not None, [])
        check(f"{label}: control: the display was read before the notice",
              r["before"] is not None and r["t_before"] is not None and r["t_notice"] is not None
              and r["t_before"] < r["t_notice"], (r["t_before"], r["t_notice"]))
        check(f"{label}: control: the notice shows on screen at the point", r["shown"] and r["before"]
              and r["shown"] != r["before"], (r["before"], r["shown"]))
        check(f"{label}: the notice is still on screen {hold} s later, with no user action",
              r["shown"] and r["held"] == r["shown"], (r["shown"], r["held"], r.get("t_held")))
        check(f"{label}: the notice goes with the user's next action in that view",
              r["after"] and r["after"] != r["shown"], (r["shown"], r["after"]))

    def click_field(wid):
        xdo("mousemove", "--window", wid, "400", "22", "click", "1")

    bar = notice_pixel_run(
        "bar", BAR_NOTICE_POINT, (2000, "bar", {"type": "navigate", "input": "http://public.test/"}),
        lambda e: e["event"] == "address" and e["detail"]["notice"].startswith("Refused: plain HTTP"),
        click_field, hold=6.5)
    check_run("bar (refused address)", bar, 6.5)

    def type_key(wid):
        xdo("key", "x")  # to the focused view: the terminal New made

    term = notice_pixel_run(
        "terminal", TERMINAL_NOTICE_POINT, (2000, "paste", "echo one\necho two"),
        lambda e: e["event"] == "paste" and e["detail"]["accepted"] is False,
        type_key, hold=7.0, setup=[NEW])
    check_run("terminal (refused paste)", term, 7.0)

    # The bar's notice also goes with a user action in the side pane: a
    # click on a row there. A terminal is made and the pane opened by the
    # script before the notice (the pane as the bar's menu message, so no
    # click in the bar is made), and the click selects the first row, the
    # terminal's row e2. Control: the click reached the pane (its select
    # message is logged after the notice), and nothing was clicked in the
    # bar. The click's position assumes today's pane layout
    # (PANE_FIRST_ENTRY); T10 redraws the pane.
    def click_pane_entry(wid):
        xdo("mousemove", "--window", wid, *PANE_FIRST_ENTRY, "click", "1")

    pane = notice_pixel_run(
        "bar-pane-click", BAR_NOTICE_POINT, (2500, "bar", {"type": "navigate", "input": "http://public.test/"}),
        lambda e: e["event"] == "address" and e["detail"]["notice"].startswith("Refused: plain HTTP"),
        click_pane_entry, hold=4.0, setup=[NEW, (1500, "bar", {"type": "toggle-pane"})])
    ev = pane["events"]
    t_notice = pane["t_notice"]
    arr = arranges(ev)
    shows = [e["detail"]["message"] for e in ev if e["event"] == "pane-message"
             and t_notice is not None and e["t"] > t_notice and e["detail"]["message"].startswith("Select")]
    bar_msgs = [e["detail"]["message"] for e in ev if e["event"] == "chrome-message"
                and t_notice is not None and e["t"] > t_notice]
    check("bar notice, pane click: control: the pane was open", any(a["pane"] for a in arr), arr[-1:])
    check("bar notice, pane click: control: the click reached the pane (it selected row e2)",
          any('"e2"' in m for m in shows), shows)
    check("bar notice, pane click: control: nothing reached the bar after the notice", bar_msgs == [], bar_msgs)
    check_run("bar (refused address), cleared from the pane", pane, 4.0)


def scenario_user_navigation_saves():
    """A navigation the user started is written to navigator.toml when it
    commits, holding the new URL: an address typed on the page already
    shown, with no further action, and Back from the bar. Observed from
    outside, by the file's text, as navigator-writes does."""
    data = WORK / f"user-nav-{time.time_ns()}"
    f = data / "navigator.toml"
    FIRST, SECOND = "http://localhost:8080/commit-first", "http://localhost:8080/commit-second"
    ms = 13000
    polls = []
    reset_server_log()
    log = run_browser(None, ms=ms, data_dir=data, during=lambda: poll_file(f, time.time() + ms / 1000 + 3, polls), extra={
        "UB_TEST_SHELL": BASH,
        **script((1500, "bar", {"type": "navigate", "input": "localhost:8080/commit-first"}),   # e1 in e2
                 (4000, "bar", {"type": "navigate", "input": "localhost:8080/commit-second"}),  # on e1, focused
                 # 3 s with no action
                 (7000, "pane", {"type": "new"}),  # e3 in e4: a user action that saves
                 (8000, "pane", {"type": "select", "row": "e2"}),
                 (9500, "bar", {"type": "back"}))})
    ev = events(log)

    def t_of(pred):
        return next((e["t"] for e in ev if pred(e)), None)

    def page_url(text):
        return next((p.get("url") for p in nav_pages(parse_nav(text)) if p.get("id") == "e1"), None)

    t_typed = t_of(lambda e: e["event"] == "chrome-message" and "commit-second" in e["detail"]["message"])
    t_commit2 = t_of(lambda e: e["event"] == "page-load" and e["detail"]["started"]
                     and e["detail"]["url"] == SECOND)
    t_new = next(iter(pane_message_times(ev, "New")), None)
    t_back = t_of(lambda e: e["event"] == "chrome-message" and e["detail"]["message"] == "Back")
    t_commit1 = t_of(lambda e: e["event"] == "page-load" and e["detail"]["started"]
                     and e["detail"]["url"] == FIRST and t_back is not None and e["t"] > t_back)
    t_exit = t_of(lambda e: e["event"] == "exit")
    at = lambda a, b: [page_url(txt) for t, st, txt in polls if a is not None and b is not None and a <= t < b]

    # Typed on the page already shown. Controls: the timeline happened (the
    # typed address committed with 2 s and more of quiet before the next
    # action), it loaded in e1 (no new page), and before it was typed the
    # file held the first address, not the second.
    ok = bool(t_typed and t_commit2 and t_new and t_commit2 + 2.0 < t_new)
    check("user nav: control: the typed address committed on the shown page, 2 s before the next action",
          ok and "/commit-second" in paths(), (t_typed, t_commit2, t_new))
    opened_before_new = [e["detail"]["entry"] for e in ev if e["event"] == "entry-opened"
                         and t_new is not None and e["t"] < t_new]
    check("user nav: control: the typed address made no new page (it loaded in e1)",
          opened_before_new == ["e1"], opened_before_new)
    before = at(t_typed - 1.0 if t_typed else None, t_typed)
    check("user nav: control: before it was typed, the file held the first address",
          bool(before) and all(u == FIRST for u in before), before[-1:])
    after = at(t_commit2, t_commit2 + 1.0 if t_commit2 else None)
    check("a typed address on the shown page is written when it commits (within 1 s, no further action)",
          ok and SECOND in after, after[-1:])
    quiet_end = at(t_new - 0.3 if t_new else None, t_new)
    check("a typed address on the shown page: the file holds it before the next action",
          ok and bool(quiet_end) and all(u == SECOND for u in quiet_end), quiet_end[-1:])

    # Back from the bar. Controls: Back committed the first address again,
    # well before quit; just before Back the file held the second address
    # (the New at 7 s saves it, whatever the commit did).
    okb = bool(t_back and t_commit1 and t_exit and t_commit1 + 1.5 < t_exit)
    check("user nav, back: control: Back committed the earlier page, 1.5 s before quit",
          okb, (t_back, t_commit1, t_exit))
    pre_back = at(t_back - 0.5 if t_back else None, t_back)
    check("user nav, back: control: just before Back the file held the later address",
          bool(pre_back) and all(u == SECOND for u in pre_back), pre_back[-1:])
    after_back = at(t_commit1, t_commit1 + 1.0 if t_commit1 else None)
    check("Back from the bar is written when it commits: the file holds the earlier address (within 1 s)",
          okb and FIRST in after_back, after_back[-1:])


def browser_pid(launcher_pid, timeout=10):
    """The browser's own process under `launcher_pid` (dbus-run-session):
    the descendant whose executable is BIN."""
    want = os.path.realpath(BIN)
    end = time.time() + timeout
    while time.time() < end:
        todo, seen = [launcher_pid], []
        while todo:
            p = todo.pop()
            seen.append(p)
            try:
                for t in Path(f"/proc/{p}/task").iterdir():
                    todo += [int(c) for c in (t / "children").read_text().split()]
            except (FileNotFoundError, ProcessLookupError):
                pass
        for p in seen[1:]:
            try:
                if os.path.realpath(f"/proc/{p}/exe") == want:
                    return p
            except OSError:
                pass
        time.sleep(0.1)
    return None


def scenario_signals():
    """SIGTERM, SIGINT and SIGHUP make the browser save navigator.toml and
    exit cleanly. A page changes its own title (not written yet, as
    page-changes shows); then the signal is sent to the browser's process.
    The process exits within a few seconds with status 0, and the file holds
    the new title."""
    import signal as sigmod
    LATE = "LATE-TITLE-SET"
    for name in ["SIGTERM", "SIGINT", "SIGHUP"]:
        sig = getattr(sigmod, name)
        data = WORK / f"signal-{name}-{time.time_ns()}"
        f = data / "navigator.toml"
        log = WORK / f"events-{time.time_ns()}.log"
        env = clean_env({
            "UB_TEST_LOG": str(log), "UB_DATA_DIR": str(data), "UB_TEST_SHELL": BASH,
            # A far exit time, so the run can't end by itself during the check.
            "UB_EXIT_AFTER_MS": "60000",
            **script((1500, "bar", {"type": "navigate", "input": "localhost:8080/late-title"})),
        })
        proc = subprocess.Popen(["dbus-run-session", "--", str(BIN)], env=env, cwd=str(WORK),
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        seen = {"pid": None, "title": False, "file_before": "", "code": None, "secs": None, "gone": False}
        try:
            seen["pid"] = pid = browser_pid(proc.pid)
            end = time.time() + 15
            while time.time() < end and not seen["title"]:
                seen["title"] = any(e["event"] == "pane" and any(x.get("title") == LATE for x in pane_pages(e["detail"]))
                                    for e in events(log))
                time.sleep(0.1)
            time.sleep(0.5)
            seen["file_before"] = f.read_text() if f.exists() else ""
            if pid:
                t0 = time.time()
                os.kill(pid, sig)
                try:
                    seen["code"] = proc.wait(timeout=5)
                    seen["secs"] = round(time.time() - t0, 2)
                except subprocess.TimeoutExpired:
                    pass
                st = proc_state(pid)
                seen["gone"] = st is None or st == "Z"
        finally:
            if proc.poll() is None:
                os.killpg(proc.pid, 9)
                proc.wait(timeout=10)
            for _ in range(50):
                if not xdo("search", "--name", "Untitled Browser"):
                    break
                time.sleep(0.1)
        final = f.read_text() if f.exists() else ""
        # Controls: the browser's process was found; the page's title reached
        # the browser; before the signal the file held the page but not its
        # title.
        check(f"{name}: control: the browser's process was found", seen["pid"] is not None, seen)
        check(f"{name}: control: the page's title reached the browser", seen["title"], seen)
        check(f"{name}: control: before the signal the file holds the page but not its new title",
              "localhost:8080/late-title" in seen["file_before"] and LATE not in seen["file_before"],
              seen["file_before"])
        check(f"{name}: the browser exits within 5 s", seen["secs"] is not None and seen["gone"],
              (seen["secs"], seen["gone"]))
        check(f"{name}: it exits cleanly (status 0)", seen["code"] == 0, seen["code"])
        check(f"{name}: the file holds the page's new title after it", LATE in final, final)


def sigterm_caught(pid):
    """Whether /proc says `pid` catches SIGTERM (its SigCgt mask), or None
    if the process is gone."""
    import signal as sigmod
    try:
        for line in Path(f"/proc/{pid}/status").read_text().splitlines():
            if line.startswith("SigCgt:"):
                return bool(int(line.split()[1], 16) & (1 << (sigmod.SIGTERM - 1)))
    except (FileNotFoundError, ProcessLookupError):
        return None
    return None


GTK_FLAKE = "Failed to initialize gtk backend"


def signal_during_startup(delay, _retry=True):
    """Launches the browser with a fresh data folder and sends its process
    SIGTERM. With `delay` a number, the signal is sent that many seconds
    after /proc first shows the process catching SIGTERM (the first line of
    main has run); with `delay` None, as soon as the browser's process is
    seen, before it catches it. Returns what was observed.

    The browser's stderr is kept. If it exits non-zero because GTK couldn't
    connect to the virtual display (the display's start-up flake, before
    any browser code runs, which `run_browser` also retries), the run is
    retried once and the retry reported. Any other non-zero exit is kept."""
    import signal as sigmod
    data = WORK / f"sig-start-{time.time_ns()}"
    log = WORK / f"events-{time.time_ns()}.log"
    env = clean_env({"UB_TEST_LOG": str(log), "UB_DATA_DIR": str(data), "UB_TEST_SHELL": BASH,
                     "UB_EXIT_AFTER_MS": "60000"})
    err = WORK / f"stderr-{time.time_ns()}.log"
    proc = subprocess.Popen(["dbus-run-session", "--", str(BIN)], env=env, cwd=str(WORK),
                            stdout=subprocess.DEVNULL, stderr=open(err, "w"), start_new_session=True)
    seen = {"pid": None, "caught_at_send": None, "sent_after": None, "code": None, "secs": None}
    try:
        want, end = os.path.realpath(BIN), time.time() + 10
        while time.time() < end and not seen["pid"]:
            for p in Path("/proc").iterdir():
                if p.name.isdigit():
                    try:
                        if os.path.realpath(p / "exe") == want and os.getsid(int(p.name)) == proc.pid:
                            seen["pid"] = int(p.name)
                            break
                    except OSError:
                        pass
            if not seen["pid"]:
                time.sleep(0.001)
        pid = seen["pid"]
        if pid and delay is not None:
            while time.time() < end and sigterm_caught(pid) is False:
                time.sleep(0.001)
            t_caught = time.time()
            time.sleep(max(0, t_caught + delay - time.time()))
            seen["sent_after"] = round(time.time() - t_caught, 3)
        if pid:
            seen["caught_at_send"] = sigterm_caught(pid)
            os.kill(pid, sigmod.SIGTERM)
            t0 = time.time()
            try:
                seen["code"] = proc.wait(timeout=10)
                seen["secs"] = round(time.time() - t0, 2)
            except subprocess.TimeoutExpired:
                pass
    finally:
        if proc.poll() is None:
            os.killpg(proc.pid, 9)
            proc.wait(timeout=10)
        for _ in range(50):
            if not xdo("search", "--name", "Untitled Browser"):
                break
            time.sleep(0.1)
    stderr = err.read_text(errors="replace") if err.exists() else ""
    if seen["code"] not in (0, None) and _retry and GTK_FLAKE in stderr:
        RETRIES.append(f"signal at startup ({delay})")
        time.sleep(1)
        return signal_during_startup(delay, _retry=False)
    if seen["code"] != 0:
        ART.mkdir(parents=True, exist_ok=True)
        shutil.copy(err, ART / f"signal-startup-{time.time_ns()}.log")
    ev = [e["event"] for e in events(log)]
    seen["stage"] = "rules installed" if "content-rules-installed" in ev else "before the rules were installed"
    seen["saved"] = (data / "navigator.toml").exists()
    seen["stderr"] = [l for l in stderr.splitlines() if "panicked" in l or GTK_FLAKE in l][:2]
    return seen


def scenario_signal_at_startup():
    """A termination signal during startup still exits cleanly: with a
    fresh data folder, SIGTERM is sent to the browser's process 0, 0.05, 0.1
    and 0.2 s after /proc first shows it catching SIGTERM (so the first line
    of main has run; before that, while its libraries load, no code of the
    browser's can catch it), and its exit status must be 0 each time.
    Whether the file was written is reported, not checked (early on there
    may be nothing to save yet). A signal sent before the handler exists is
    run once as a reported control: it may end with 143."""
    for delay in [0, 0.05, 0.1, 0.2]:
        r = signal_during_startup(delay)
        label = f"SIGTERM {delay} s after the handler appears"
        check(f"{label}: control: the browser's process was found, caught SIGTERM, and was signalled",
              r["pid"] is not None and r["caught_at_send"] is True and r["sent_after"] is not None, r)
        check(f"{label}: the browser exits", r["secs"] is not None, r)
        check(f"{label}: it exits cleanly (status 0)", r["code"] == 0,
              f"status {r['code']}, sent {r['sent_after']} s after, {r['stage']}, navigator.toml written: {r['saved']}, "
              f"stderr {r['stderr']}")
    r = signal_during_startup(None)
    print(f"     (reported, not checked) SIGTERM before the handler: caught at send {r['caught_at_send']}, "
          f"status {r['code']}, {r['stage']}")


def scenario_test_hooks():
    """The test hooks exist only in a test-hooks build: the plain binary
    holds none of their names, and run with UB_EXIT_AFTER_MS and UB_TEST_LOG
    set it neither exits by itself nor writes the log."""
    HOOKS = ["UB_TEST_LOG", "UB_TEST_SCRIPT", "UB_TEST_SHELL", "UB_TEST_COOKIE_PROBE",
             "UB_TEST_CHROME_NAV", "UB_START_URL", "UB_EXIT_AFTER_MS"]
    plain = PLAIN_BIN.read_bytes() if PLAIN_BIN.exists() else b""
    hooked = BIN.read_bytes() if BIN.exists() else b""
    # Controls: the search finds a name that is not a hook in both, and the
    # hooks in the test-hooks build.
    check("test hooks: control: the plain binary was built and is searchable", b"UB_DATA_DIR" in plain, len(plain))
    check("test hooks: control: the test-hooks binary holds every hook",
          all(h.encode() in hooked for h in HOOKS), [h for h in HOOKS if h.encode() not in hooked])
    check("the plain binary holds none of the test hooks",
          plain and not any(h.encode() in plain for h in HOOKS), [h for h in HOOKS if h.encode() in plain])

    # window.ub.screen(), the terminal's text for the checks, is a test
    # hook: the terminal page embedded in the plain binary doesn't define it.
    # Controls: the page is found in the binary and is the real one, and the
    # pattern finds the definition the page used to carry. That the
    # test-hooks build still supplies it is checked here by a run that reads
    # the screen (and by every scenario that does).
    defines = re.compile(rb"""\bscreen\s*\([^)]*\)\s*\{|\bscreen\s*:|\.screen\s*=[^=]|["']screen["']\s*:""")
    title = plain.find(b"<title>Terminal</title>")
    start = plain.lower().rfind(b"<!doctype html>", 0, title) if title >= 0 else -1
    end = plain.find(b"</html>", title) if title >= 0 else -1
    page = plain[start:end + 7] if start >= 0 and end >= 0 else b""
    check("test hooks: control: the pattern finds the old screen() definition",
          bool(defines.search(b"window.ub = {\n    screen() {\n")), [])
    check("test hooks: control: the plain binary's terminal page is found",
          b"pasteAccepted" in page and b"new Terminal(" in page, len(page))
    found = [m.group(0) for m in defines.finditer(page)]
    check("the plain binary's terminal page defines no window.ub.screen", page and found == [], found)
    log = run_browser(None, ms=4000, extra={
        "UB_TEST_SHELL": BASH, **script(NEW, (2000, "type", "echo hook-$((1+1))\r"), (3000, "screen", ""))})
    sc = screens(log)
    check("test hooks: a test-hooks build still reads the terminal's screen",
          sc and "hook-2" in sc[-1].replace("echo hook-$((1+1))", ""), sc[-1:])

    def launch(binary, log, data):
        env = clean_env({"UB_EXIT_AFTER_MS": "500", "UB_TEST_LOG": str(log), "UB_DATA_DIR": str(data),
                         "UB_TEST_SHELL": BASH})
        return subprocess.Popen(["dbus-run-session", "--", str(binary)], env=env, cwd=str(WORK),
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)

    def stop(proc):
        if proc.poll() is None:
            os.killpg(proc.pid, 15)
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, 9)
                proc.wait(timeout=10)
        for _ in range(50):
            if not xdo("search", "--name", "Untitled Browser"):
                break
            time.sleep(0.1)

    # Control: the test-hooks binary, with the same environment, exits by
    # itself and writes its log.
    log = WORK / f"hooks-{time.time_ns()}.log"
    proc = launch(BIN, log, WORK / f"hooks-data-{time.time_ns()}")
    try:
        code = proc.wait(timeout=20)
    except subprocess.TimeoutExpired:
        code = None
    stop(proc)
    check("test hooks: control: the test-hooks binary exits by itself and writes its log",
          code == 0 and log.exists(), (code, log.exists()))

    if not PLAIN_BIN.exists():
        check("the plain binary ignores UB_EXIT_AFTER_MS", False, "no plain binary")
        return
    log = WORK / f"plain-{time.time_ns()}.log"
    proc = launch(PLAIN_BIN, log, WORK / f"plain-data-{time.time_ns()}")
    try:
        wid = window_id()
        time.sleep(4.0)
        running = proc.poll() is None
    finally:
        stop(proc)
    check("test hooks: control: the plain binary started and opened its window", wid is not None, wid)
    check("the plain binary ignores UB_EXIT_AFTER_MS=500 (still running 4 s later)", running, proc.returncode)
    check("the plain binary ignores UB_TEST_LOG (no log written)", not log.exists(), log)


# ------------------------------------------------------------------ M3

# M3: test-log events. What the scenarios read from UB_TEST_LOG, emitted by
# main.md (and the wrapper, src/wrapper/). An `entry` field holds a
# page id; a `row` field a row id. Each is {"event", "detail", "t"}.
#
# Kept from M2, with page ids for entries:
#   chrome-message {message}      the bar's message, Rust's Debug form
#   pane-message   {message}      the pane's message, Debug form: "Ready",
#                                 "New", 'Select { row: "e2" }',
#                                 'Move { row: "e6", to: 0 }',
#                                 'Pair { page: "e3", row: "e2", side: Right }',
#                                 'Unpair { row: "e2" }', 'Close { page: "e5" }'
#   entry-opened   {entry, kind}  a page's view was built ("page"/"terminal")
#   entry-stopped  {entry}        a page's view was dropped
#   entry-open-failed {entry}
#   stale-event    {key}          key "PAGE#GEN"
#   shell-exited   {entry, how}; shell-failed {entry, error}
#   page-load      {entry, started, user, url}
#   navigation     {entry, url, user, redirect, form, decision}
#   new-window-refused, download-refused {entry, url}
#   main-load-started {entry, url}; main-load-failed {entry}
#   screen {entry, text}; paste {entry, accepted, ...}
#   address        {url, domain, notice, terminal}   for the focused page
#   layout         {width, height, bar, content}     content: the applied
#                                 bounds of the selected row's left (or only)
#                                 view, null with nothing selected
#   navigator-saved {}; navigator-save-failed {error}; navigator-damaged {kept, saving}
#   cookie-probe   {content, chrome, pane}; content-rules-installed; exit; quit
#   ipc-dropped; trusted-navigation-refused
#
# Changed:
#   arrange  {pane, selected, shown, focus, dimmed, running, area, left, right}
#            selected: the selected row's id, or null (the empty view);
#            shown: the page ids on screen, left first ([] for none);
#            focus: the focused page's id, or null with nothing selected;
#            dimmed: the unfocused page of a selected pair, else null;
#            running: every page with a running view;
#            area, left, right: the layout's rectangles [x, y, w, h]
#            (ui::Arrangement), left and right null when absent.
#            Logged at launch (the empty view) and whenever the views are
#            placed.
#   pane     the PaneState sent to the pane: {rows, notice}; rows a list of
#            {id, folder, selected, left, right}, left and right each a page
#            {id, title, detail, ...} (right null for a single row). The
#            scenarios read only rows[].id, the pages' id and title, and
#            notice; T10 may add fields.
#
# New:
#   view-clicked {page}
#            the platform reported a mouse press on a content or terminal
#            view (spike T2), logged as it arrives, before it is acted on.
#   focus    {page, dimmed}  the focus was applied to a view (keys go only
#            to `page`; `dimmed` is the page dimmed, or null), logged after
#            a select, a click, and any action that moves the focus.
#   drag-refused {view}  a trusted view ("bar", "pane" or "terminal")
#            refused a drag that started outside it (the drag guard, spike
#            T1, B15); logged at least once per refused drag.
#
# Script targets (UB_TEST_SCRIPT): "type", "paste" and "screen" act on the
# focused page when it is a terminal, and do nothing otherwise.
#
# For T10 (to be added by its writer; the T10 scenario reads them):
#   pane     each page in rows[].left and rows[].right gains
#            running: bool   whether the page has a running view (the dot).
#   pane-rects {label, items}
#            logged in answer to the script step [ms, "pane-rects", label]:
#            the pane page's elements that carry a `data-ub` attribute, each
#            {ub, rect, visible}: `ub` the attribute's value, `rect` its
#            getBoundingClientRect() as [x, y, width, height] in CSS pixels
#            of the pane's view, `visible` whether it can be seen (its rect
#            has a size and el.checkVisibility({opacityProperty: true,
#            visibilityProperty: true}) is true). `label` is the step's
#            message, given back so the scenario can wait for that answer.
#            The script, like `screen`'s, is Rust's (test-hooks only), not
#            the pane page's. The `data-ub` values the scenario looks for:
#              "new"            the New button
#              "row ROW"        a row; "grip ROW" its grip
#              "pill PAGE"      a page's pill; "close PAGE" its close button
#              "unpair ROW"     a pair's unpair button (only on pairs)
#              "dot PAGE"       the running dot (absent, or not visible,
#                               for a page that isn't running)
#              "drop-marker"    the mark of where a drag would drop: visible
#                               while a drop place is marked, absent or not
#                               visible otherwise (pane-ui-refresh reads it)
#            Where the elements sit is the pane's choice: the scenario reads
#            their positions from this event.
#
# T11 needs no new event: `arrange` is logged whenever the views are placed,
# so on every divider motion that moves them. T9 and T12 need none either.

L_PAIR, R_PAIR = (300, 400), (900, 400)  # inside each half of a pair, pane closed, 1200 wide


def wait_for(before, pred, timeout):
    """Waits for the run started after `before` to log an event matching
    `pred`; returns that event, or None."""
    end = time.time() + timeout
    while time.time() < end:
        log = latest_log(before)
        hit = next((e for e in events(log) if pred(e)), None) if log else None
        if hit:
            return hit
        time.sleep(0.05)
    return None


def loaded(page):
    return lambda e: e["event"] == "page-load" and not e["detail"]["started"] and e["detail"]["entry"] == page


TAB_MARKER = "localhost:8080/tab-escaped"   # typed after the Tabs
BAR_MARKER = "localhost:8080/bar-control"   # typed into the address field


def scenario_focus_keys():
    """T8, D38: keys reach only the focused view. Two web pages are paired;
    a real click on the right one focuses it, and typed keys reach it alone.
    Then a click on the left one, Tab pressed six times, and an address-like
    marker typed with Return: every key, the Tabs included, reaches the left
    page, and none reaches the right page or the bar. Each page reports its
    keys to the server; had the keys reached the address field, Return
    would send the marker as an address, which the bar logs and the server
    sees, and a key on one of its buttons would send that button's message.
    Control: the marker typed into the address field itself does reach the
    bar and the server."""
    reset_server_log()
    data = WORK / f"keys-{time.time_ns()}"
    write_rows(data, [("e2", ("e1", "http://localhost:8080/keys?name=L", "page"), None),
                      ("e4", ("e3", "http://localhost:8080/keys?name=R", "page"), None)])
    seen = {}
    before = set(WORK.glob("events-*.log"))

    def drive():
        wid = window_id()
        ok = wait_for(before, loaded("e1"), 12) and wait_for(before, loaded("e3"), 12)
        seen["loaded"] = bool(ok)
        if not wid or not ok:
            return
        time.sleep(1.0)
        seen["right"] = time.time()
        xdo("mousemove", "--window", wid, *map(str, R_PAIR), "click", "1")
        time.sleep(0.5)
        xdo("type", "--delay", "60", "abc")
        time.sleep(1.0)
        seen["left"] = time.time()
        xdo("mousemove", "--window", wid, *map(str, L_PAIR), "click", "1")
        time.sleep(0.5)
        xdo("type", "--delay", "60", "p")
        time.sleep(0.5)
        for _ in range(6):
            xdo("key", "Tab")
            time.sleep(0.15)
        xdo("type", "--delay", "60", TAB_MARKER)
        xdo("key", "Return")
        time.sleep(1.5)
        seen["end"] = time.time()
        # Control: the same text typed into the address field reaches the bar.
        type_address(wid, BAR_MARKER)
        time.sleep(1.5)
    log = run_browser(None, ms=16000, data_dir=data, during=drive, extra={
        **script((300, "pane", {"type": "pair", "page": "e3", "row": "e2", "side": "right"}),
                 (600, "pane", {"type": "select", "row": "e2"}))})
    ev = events(log)
    srv = server_log()

    def keys(name, a, b):
        from urllib.parse import parse_qs, urlsplit
        return [parse_qs(urlsplit(e["path"]).query).get("k", [""])[0] for e in srv
                if e["path"].startswith(f"/key?name={name}&") and a is not None and b is not None and a <= e["t"] < b]
    r, l, end = seen.get("right"), seen.get("left"), seen.get("end")
    arr = arranges(ev)
    # Controls: the pair was shown; both pages loaded; both clicks reached
    # the browser; the focused page gets the keys typed after each click.
    check("focus keys: control: the pair e1 | e3 is shown", any(a["shown"] == ["e1", "e3"] for a in arr), arr[-1:])
    check("focus keys: control: both pages loaded", seen.get("loaded") and "/keys?name=L" in paths()
          and "/keys?name=R" in paths(), paths())
    clicks = [e["detail"]["page"] for e in ev if e["event"] == "view-clicked"]
    check("focus keys: control: the clicks reached the browser (e3, then e1)", clicks[:2] == ["e3", "e1"], clicks)
    check("focus keys: control: after clicking the right page, it gets the typed keys",
          keys("R", r, l) == ["a", "b", "c"], keys("R", r, l))
    check("focus keys: control: after clicking the left page, it gets the typed key",
          keys("L", l, end)[:1] == ["p"], keys("L", l, end))
    # The claim.
    check("keys typed after clicking the right page don't reach the left one", keys("L", r, l) == [], keys("L", r, l))
    check("after clicking the left page, Tab and typing never reach the right one",
          l is not None and keys("R", l, end + 1.0 if end else None) == [], keys("R", l, end + 1.0 if end else None))
    lx = keys("L", l, end)
    # Whether the page sees the Tab keys themselves is the fix's choice (a
    # guard may keep Tab from leaving without passing it on), so only the
    # text typed after them is checked. Modifier keys are left out too:
    # typing the marker's ":" presses Shift, which the page also reports.
    ignored = {"Tab", "Shift", "Control", "Alt", "Meta"}
    check("after clicking the left page and pressing Tab 6 times, the typed text still reaches it, whole",
          [k for k in lx if k not in ignored] == ["p"] + list(TAB_MARKER) + ["Enter"], lx)
    print(f"     (reported, not checked) Tab keys the left page saw: {lx.count('Tab')} of 6")
    bar_msgs = [e["detail"]["message"] for e in ev if e["event"] == "chrome-message"]
    check("focus keys: control: text typed into the address field reaches the bar and loads",
          any(BAR_MARKER in m for m in bar_msgs) and any(p.endswith(BAR_MARKER.split("/", 1)[1]) for p in paths()),
          (bar_msgs, paths()))
    # The bar: no message at all from it between the left click and the end
    # (a key on its address field or one of its buttons would send one), and
    # the marker never sent as an address.
    from_bar = [e["detail"]["message"] for e in ev if e["event"] == "chrome-message"
                and l is not None and end is not None and l <= e["t"] <= end]
    check("after clicking the left page, Tab and typing never reach the bar (no bar message, no marker)",
          l is not None and from_bar == [] and not any(TAB_MARKER in m for m in bar_msgs)
          and not any("tab-escaped" in p for p in paths()), from_bar or bar_msgs)


def scenario_hidden_timer():
    """T8, D41: a hidden page keeps running. A page whose timer changes its
    title every 300 ms (and reports each change) is shown, then another row
    is selected; its title keeps changing while hidden, as the server's
    reports and the title saved at quit show."""
    reset_server_log()
    data = WORK / f"hidden-{time.time_ns()}"
    write_rows(data, [("e2", ("e1", "http://localhost:8080/title-timer", "page"), None),
                      ("e4", ("e3", "http://localhost:8080/download-page", "page"), None)])
    log = run_browser(None, ms=8500, data_dir=data, extra={
        **script((300, "pane", {"type": "select", "row": "e2"}),
                 (3000, "pane", {"type": "select", "row": "e4"}))})
    ev = events(log)
    sel = pane_message_times(ev, "Select")
    t_show, t_hide = (sel + [None, None])[:2]
    t_exit = next((e["t"] for e in ev if e["event"] == "exit"), None)
    from urllib.parse import parse_qs, urlsplit
    ticks = [(e["t"], int(parse_qs(urlsplit(e["path"]).query)["n"][0])) for e in server_log()
             if e["path"].startswith("/tick?n=")]
    ok = bool(t_show and t_hide and t_exit)
    shown = [t for t, n in ticks if ok and t_show < t < t_hide]
    hidden = [t for t, n in ticks if ok and t_hide + 0.5 < t < t_exit - 0.2]
    n_hide = max((n for t, n in ticks if ok and t < t_hide), default=None)
    titles = [p.get("title") for p in nav_pages(read_nav(data)) if p.get("id") == "e1"]
    n_saved = int(titles[0].split()[1]) if titles and re.fullmatch(r"T \d+", titles[0] or "") else None
    arr = [a for t, a in [(e["t"], e["detail"]) for e in ev if e["event"] == "arrange"] if ok and t > t_hide]
    hidden_titles = [p.get("title") for e in ev if e["event"] == "pane" and ok and e["t"] > t_hide + 0.5
                     for p in pane_pages(e["detail"]) if p.get("id") == "e1"]
    # Controls: the timeline happened; the timer ran while shown.
    check("hidden timer: control: shown, then another row selected, then quit", ok, (t_show, t_hide, t_exit))
    check("hidden timer: control: the timer ran while its page was shown", len(shown) >= 3, len(shown))
    check("hidden timer: control: the other row is shown, and the timer's page still runs",
          arr and arr[-1]["shown"] == ["e3"] and "e1" in arr[-1]["running"], arr[-1:])
    # The claim.
    check("a hidden page's timer keeps running (reports while hidden)", len(hidden) >= 10,
          (len(hidden), round(t_exit - t_hide, 1) if ok else None))
    check("a hidden page's title keeps changing (the title saved at quit is 10 changes past the one at hiding)",
          n_hide is not None and n_saved is not None and n_saved >= n_hide + 10, (n_hide, titles))
    check("the pane is told the hidden page's new titles", len(set(hidden_titles)) >= 5, hidden_titles[-3:])


def data_listing(data):
    """Every file in the data folder, relative to it, except the compiled
    content rules (the browser's own files, D28)."""
    return sorted(str(f.relative_to(data)) for f in data.rglob("*")
                  if f.is_file() and f.relative_to(data).parts[0] != "content-rules")


def scenario_page_stores():
    """T8, D46: every page has its own store, in memory only. A cookie set in
    one page is absent from another page on the same site, and absent from
    the first page's after a restart; the data folder holds no site data,
    and nothing is written outside it."""
    reset_server_log()
    data = WORK / f"stores-{time.time_ns()}"
    # e1 sets a long-lived and a session cookie, then visits
    # /cookie-check?same-session itself; e3 is on the same site.
    write_rows(data, [("e2", ("e1", "http://localhost:8080/cookie-set?then=check", "page"), None),
                      ("e4", ("e3", "http://localhost:8080/cookie-check?view=other", "page"), None)])
    run_browser(None, ms=6000, data_dir=data, extra={
        **script((300, "pane", {"type": "select", "row": "e2"}),
                 (3000, "pane", {"type": "select", "row": "e4"}))})
    home1 = LAST_HOME["path"]
    srv = server_log()
    same = [e["cookie"] for e in srv if e["path"] == "/cookie-check?same-session"]
    other = [e["cookie"] for e in srv if e["path"] == "/cookie-check?view=other"]
    # Control: the page that set the cookies sends them back.
    check("page stores: control: the page that set its cookies sends them",
          any("persist=yes" in c and "session=yes" in c for c in same), same)
    check("page stores: control: the other page on the same site was loaded", other != [], other)
    check("a cookie set in one page is absent from another page on the same site",
          other != [] and all(c == "" for c in other), other)

    # Restart, with page e1 now pointing at the check (the file is the
    # browser's own; only e1's address is changed).
    nav = read_nav(data)
    check("page stores: control: the first run saved both rows", nav_shape(nav) == [("e2", ["e1"]), ("e4", ["e3"])], nav)
    write_rows(data, [("e2", ("e1", "http://localhost:8080/cookie-check?after-restart", "page"), None),
                      ("e4", ("e3", "http://localhost:8080/cookie-check?view=other", "page"), None)])
    reset_server_log()
    run_browser(None, ms=3500, data_dir=data, extra={**script((300, "pane", {"type": "select", "row": "e2"}))})
    home2 = LAST_HOME["path"]
    after = [e["cookie"] for e in server_log() if e["path"] == "/cookie-check?after-restart"]
    check("page stores: control: after the restart the page loaded", after != [], after)
    check("a page's cookie is absent after a restart", after != [] and all(c == "" for c in after), after)

    # Nothing a page stored is on disk: the data folder holds only the
    # navigator (and the compiled content rules), and nothing is written
    # outside it. Control: the listing sees the navigator file.
    listing = data_listing(data)
    check("page stores: control: the data folder listing sees navigator.toml", "navigator.toml" in listing, listing)
    check("the data folder holds no site data (only navigator.toml)", listing == ["navigator.toml"], listing)
    check("no shared site-data folder is made (D46)", not (data / "site-data").exists(),
          sorted(str(p.relative_to(data)) for p in data.iterdir()))
    for n, home in [(1, home1), (2, home2)]:
        # The GPU driver's shader cache is the graphics stack's, not a web store.
        written = sorted(str(f.relative_to(home)) for f in home.rglob("*")
                         if f.is_file() and not f.relative_to(home).parts[:2] == (".cache", "mesa_shader_cache"))
        check(f"nothing is written outside the data folder (run {n})", written == [], written)


def scenario_empty_launch():
    """T8, D54: with saved rows, the browser launches with no row selected
    and nothing running: no page loads (the server sees nothing) and no
    shell starts (its PID file is never written), and the launch doesn't
    rewrite the file. Control: selecting the rows starts both."""
    reset_server_log()
    data = WORK / f"empty-{time.time_ns()}"
    pidfile = WORK / f"empty-pid-{time.time_ns()}"
    write_rows(data, [("e2", ("e1", "http://localhost:8080/should-not-load", "page"), None),
                      ("e4", ("e3", "", "terminal"), None)])
    f = data / "navigator.toml"
    text_before, stat_before = f.read_text(), file_stat(f)
    shell = f"/bin/sh {SHELL_END} {pidfile} 30 status 0"
    log = run_browser(None, ms=4000, data_dir=data, extra={"UB_TEST_SHELL": shell})
    ev = events(log)
    arr = arranges(ev)
    panes = [e["detail"] for e in ev if e["event"] == "pane"]
    check("empty launch: control: the browser ran to its exit", any(e["event"] == "exit" for e in ev), [])
    check("empty launch: control: the pane was told the saved rows",
          panes and [r.get("id") for r in panes[-1].get("rows", [])] == ["e2", "e4"], panes[-1:])
    check("at launch no row is selected and nothing is shown or running (logged at launch)",
          arr and all(a["selected"] is None and a["shown"] == [] and a["running"] == [] and a["focus"] is None
                      for a in arr), arr[:2])
    check("at launch no page or terminal view is built", not any(e["event"] == "entry-opened" for e in ev), [])
    check("at launch no saved page loads (the server sees no request)", server_log() == [], paths())
    check("at launch no shell starts (its PID file is never written)", not pidfile.exists(), pidfile)
    check("the launch doesn't rewrite navigator.toml", file_stat(f) == stat_before and f.read_text() == text_before,
          (stat_before, file_stat(f)))
    # Control: the same file, with the rows selected, starts both.
    reset_server_log()
    log = run_browser(None, ms=5000, data_dir=data, extra={
        "UB_TEST_SHELL": shell,
        **script((800, "pane", {"type": "select", "row": "e4"}), (1600, "pane", {"type": "select", "row": "e2"}))})
    opened = [e["detail"] for e in events(log) if e["event"] == "entry-opened"]
    check("empty launch: control: selecting the rows starts the terminal and the page",
          {"entry": "e3", "kind": "terminal"} in opened and {"entry": "e1", "kind": "page"} in opened, opened)
    check("empty launch: control: the shell then starts (its PID file is written)", pidfile.exists(), pidfile)
    check("empty launch: control: the page then loads", "/should-not-load" in paths(), paths())


def region_brightness(shot, box):
    """The mean grey level (0 to 255) of `box` (x0, y0, x1, y1) in `shot`."""
    x0, y0, x1, y1 = box
    out = subprocess.run(["convert", str(shot), "-crop", f"{x1 - x0}x{y1 - y0}+{x0}+{y0}", "+repage",
                          "-colorspace", "Gray", "-format", "%[fx:mean*255]", "info:"],
                         env={"DISPLAY": DISPLAY, "PATH": "/usr/bin:/bin"}, capture_output=True, text=True).stdout
    try:
        return round(float(out.strip()), 1)
    except ValueError:
        return None


def scenario_dimming():
    """T8, G18: in a selected pair the unfocused view is dimmed and the
    focused one isn't, read as brightness from screenshots (as spike T3
    did). Both pages are plain white, so a darker half is the dimming.
    Clicking the other half swaps them; a single row is not dimmed."""
    data = WORK / f"dim-{time.time_ns()}"
    write_rows(data, [("e2", ("e1", "http://localhost:8080/bright?n=L", "page"), None),
                      ("e4", ("e3", "http://localhost:8080/bright?n=R", "page"), None),
                      ("e6", ("e5", "http://localhost:8080/bright?n=S", "page"), None)])
    LEFT, RIGHT = (50, 100, 550, 750), (650, 100, 1150, 750)  # inside each half, window coordinates
    seen = {}
    before = set(WORK.glob("events-*.log"))

    def shoot(name):
        ART.mkdir(parents=True, exist_ok=True)
        shot = ART / f"dim-{name}.png"
        subprocess.run(["import", "-window", seen["wid"], str(shot)], env={"DISPLAY": DISPLAY, "PATH": "/usr/bin:/bin"},
                       capture_output=True)
        seen[name] = (region_brightness(shot, LEFT), region_brightness(shot, RIGHT))

    def drive():
        seen["wid"] = wid = window_id()
        ok = wait_for(before, loaded("e1"), 12) and wait_for(before, loaded("e3"), 12)
        if not wid or not ok:
            return
        time.sleep(1.0)
        shoot("left-focused")
        xdo("mousemove", "--window", wid, *map(str, R_PAIR), "click", "1")
        time.sleep(1.0)
        shoot("right-focused")
        if wait_for(before, lambda e: e["event"] == "pane-message" and '"e6"' in e["detail"]["message"], 10):
            wait_for(before, loaded("e5"), 8)
            time.sleep(1.0)
            shoot("single")
    log = run_browser(None, ms=12000, data_dir=data, during=drive, extra={
        **script((300, "pane", {"type": "pair", "page": "e3", "row": "e2", "side": "right"}),
                 (600, "pane", {"type": "select", "row": "e2"}),
                 (8000, "pane", {"type": "select", "row": "e6"}))})
    ev = events(log)
    lf, rf, single = seen.get("left-focused"), seen.get("right-focused"), seen.get("single")

    def bright(v):
        return v is not None and v >= 200

    def dim(v, than):
        return v is not None and than is not None and v <= 0.75 * than

    focus = [(e["detail"]["page"], e["detail"]["dimmed"]) for e in ev if e["event"] == "focus"]
    check("dimming: control: the screenshots were taken", lf and rf and single, seen)
    check("dimming: control: a single page (no pair) is not dimmed, and the page is white",
          single and bright(single[0]) and bright(single[1]), single)
    check("in a pair focused on the left, the left view is not dimmed", lf and bright(lf[0]), lf)
    check("in a pair focused on the left, the right view is dimmed", lf and dim(lf[1], lf[0]), lf)
    check("after a click on the right view, it is not dimmed", rf and bright(rf[1]), rf)
    check("after a click on the right view, the left view is dimmed", rf and dim(rf[0], rf[1]), rf)
    check("dimming: the log agrees (focus e1 with e3 dimmed, then e3 with e1 dimmed, then e5 with none)",
          ("e1", "e3") in focus and ("e3", "e1") in focus and ("e5", None) in focus
          and focus.index(("e1", "e3")) < focus.index(("e3", "e1")) < focus.index(("e5", None)), focus)


def window_origin(wid):
    """The window's top-left corner on the screen."""
    m = re.search(r"Position: (-?\d+),(-?\d+)", xdo("getwindowgeometry", wid))
    return (int(m.group(1)), int(m.group(2))) if m else None


def drag(x1, y1, x2, y2):
    """A real pointer drag on the screen, in 20 steps, as spike T1 made."""
    xdo("mousemove", str(x1), str(y1))
    time.sleep(0.3)
    xdo("mousedown", "1")
    time.sleep(0.2)
    for i in range(1, 21):
        xdo("mousemove", str(x1 + (x2 - x1) * i // 20), str(y1 + (y2 - y1) * i // 20))
        time.sleep(0.05)
    time.sleep(0.3)
    xdo("mousemove", str(x2), str(y2 + 1))
    time.sleep(0.3)
    xdo("mouseup", "1")
    time.sleep(0.8)


def scenario_outside_drops():
    """T8, D7, D45, B15: a text dragged in from another program reaches no
    trusted view's page: the address field (then Return, which would send
    what was dropped), a terminal, and the pane. The drag source is the T1
    spike's source window (a second process), and the source is told no
    drop happened. Control: the same drag onto a web page reaches it."""
    if not DRAG_SOURCE.exists():
        check("outside drops: control: the drag source (examples/spike_pane_drag) was built", False, DRAG_SOURCE)
        return
    reset_server_log()
    data = WORK / f"drops-{time.time_ns()}"
    write_rows(data, [("e2", ("e1", "http://localhost:8080/drop-target", "page"), None)])
    src_out = WORK / f"drag-source-{time.time_ns()}.log"
    seen = {"drags": []}
    before = set(WORK.glob("events-*.log"))

    def drive():
        wid = window_id()
        env = clean_env({"SPIKE_ROLE": "source", "SPIKE_SECONDS": "40"})
        src = subprocess.Popen(["dbus-run-session", "--", str(DRAG_SOURCE)], env=env, cwd=str(WORK),
                               stdout=open(src_out, "w"), stderr=subprocess.DEVNULL, start_new_session=True)
        try:
            sid = None
            for _ in range(100):
                found = xdo("search", "--name", "spike-source")
                if found:
                    sid = found.split()[0]
                    break
                time.sleep(0.1)
            if not wid or not sid or not wait_for(before, lambda e: e["event"] == "entry-opened", 10):
                return
            time.sleep(3.0)  # the terminal and the source page load
            bo, so = window_origin(wid), window_origin(sid)
            seen["origins"] = (bo, so)
            if not bo or not so:
                return
            start = (so[0] + 100, so[1] + 20)  # "outside text", the source's first item

            def to(x, y):
                return (bo[0] + x, bo[1] + y)
            # 1. Onto the address field, then Return.
            seen["drags"].append(("bar", time.time()))
            drag(*start, *to(300, 22))
            xdo("key", "Return")
            time.sleep(1.0)
            screenshot("drops-bar")
            # 2. Onto the terminal (New's, shown full width).
            seen["drags"].append(("terminal", time.time()))
            drag(*start, *to(300, 600))
            time.sleep(0.5)
            # 3. Onto the open pane.
            xdo("mousemove", "--window", wid, "25", "22", "click", "1")
            time.sleep(1.0)
            seen["drags"].append(("pane", time.time()))
            drag(*start, *to(130, 600))
            time.sleep(0.5)
            xdo("mousemove", "--window", wid, "25", "22", "click", "1")
            time.sleep(0.5)
            # 4. Control: onto a web page, once the script has selected it.
            if wait_for(before, lambda e: e["event"] == "pane-message" and '"e2"' in e["detail"]["message"], 20) \
                    and wait_for(before, loaded("e1"), 8):
                time.sleep(1.0)
                seen["drags"].append(("page", time.time()))
                drag(*start, *to(300, 600))
                time.sleep(1.0)
        finally:
            if src.poll() is None:
                os.killpg(src.pid, 15)
                try:
                    src.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    os.killpg(src.pid, 9)
    log = run_browser(None, ms=26000, data_dir=data, during=drive, extra={
        "UB_TEST_SHELL": BASH,
        **script(NEW, (17000, "pane", {"type": "select", "row": "e2"}))})
    ev = events(log)
    ends = []
    for line in src_out.read_text(errors="replace").splitlines() if src_out.exists() else []:
        if line.startswith("IPC source "):
            try:
                m = json.loads(line[len("IPC source "):])
            except json.JSONDecodeError:
                continue
            if m.get("ev") == "source-dragend":
                ends.append(m.get("dropEffect"))
    names = [n for n, _ in seen["drags"]]
    effects = dict(zip(names, ends)) if len(ends) == len(names) else {}
    refused = {e["detail"].get("view") for e in ev if e["event"] == "drag-refused"}
    drops = [e["path"] for e in server_log() if e["path"].startswith("/report/drop")]
    # Controls: every drag was made, the source saw each one end, and the
    # drag onto a web page reached the page with its text.
    check("outside drops: control: all four drags were made", names == ["bar", "terminal", "pane", "page"], seen)
    check("outside drops: control: the source saw each drag end", len(ends) == len(names), ends)
    check("outside drops: control: the text dragged onto a web page reached it",
          drops == ["/report/drop?text=outside-text"], drops)
    # The claim.
    bar_msgs = [e["detail"]["message"] for e in ev if e["event"] == "chrome-message"]
    check("text dropped on the address field never reaches the bar (Return sends nothing of it)",
          not any("outside-text" in m for m in bar_msgs), bar_msgs)
    for view in ["bar", "terminal", "pane"]:
        check(f"the {view} refuses the outside drag (drag-refused logged)", view in refused, sorted(refused))
        check(f"the source is told no drop happened on the {view} (dropEffect none, B15)",
              effects.get(view) == "none", effects)
    print(f"     (reported, not checked) the source's dropEffect on the web page: {effects.get('page')}")


# The bar's buttons, centred at y 22: menu, Back, Forward, then Reload (Stop
# while a page loads), each 34 px wide, 4 px apart, from x 8.
BAR_BUTTONS = {"back": (63, 22), "forward": (101, 22), "reload": (139, 22), "stop": (139, 22)}
BB_ONE, BB_TWO = "http://localhost:8080/bb-one", "http://localhost:8080/bb-two"


def bar_button_run(button, how):
    """One run: page bb-one is typed, then bb-two in the same page; for
    Forward, Back is sent first; for Stop, the slow page (2 s) is typed and
    the button pressed while it loads. Then `button` is pressed, by a real click
    on it (`how` = "click") or as the bar's message ("script"). Returns what
    was observed."""
    reset_server_log()
    steps = [(1500, "bar", {"type": "navigate", "input": "localhost:8080/bb-one"}),
             (3500, "bar", {"type": "navigate", "input": "localhost:8080/bb-two"})]
    if button == "forward":
        steps.append((5500, "bar", {"type": "back"}))
    if button == "stop":
        steps.append((5500, "bar", {"type": "navigate", "input": "localhost:8080/slow"}))
    ready = {"back": "bb-two", "reload": "bb-two", "forward": "bb-one", "stop": None}[button]
    action_ms = 7500 if button != "stop" else 6000
    if how == "script":
        steps.append((action_ms, "bar", {"type": button}))
    seen = {"t_action": None}
    before = set(WORK.glob("events-*.log"))

    def drive():
        wid = window_id()
        if how != "click" or not wid:
            return
        if button == "stop":
            hit = wait_for(before, lambda e: e["event"] == "chrome-message" and "/slow" in e["detail"]["message"], 15)
            time.sleep(0.5)
        else:
            # The page the button acts on has loaded (for Forward, the one Back returned to).
            time.sleep(0.2)
            hit = wait_for(before, lambda e: e["event"] == "page-load" and e["detail"]["started"]
                           and e["detail"]["url"].endswith("/" + ready)
                           and (button != "forward" or any(x["event"] == "chrome-message" and x["detail"]["message"] == "Back"
                                                           for x in events(latest_log(before)))), 15)
            time.sleep(1.0)
        if hit:
            seen["t_action"] = time.time()
            xdo("mousemove", "--window", wid, *map(str, BAR_BUTTONS[button]), "click", "1")
            time.sleep(0.3)
            xdo("mousemove", "--window", wid, "600", "500")  # off the button, so a hover doesn't linger
    log = run_browser(None, ms=11000, during=drive, extra=script(*steps))
    ev = events(log)
    name = button.capitalize()
    t_msg = next((e["t"] for e in ev if e["event"] == "chrome-message" and e["detail"]["message"] == name), None)
    after = [e for e in ev if t_msg is not None and e["t"] >= t_msg]
    srv = server_log()
    return {
        "events": ev,
        "t_msg": t_msg,
        "ran_to_exit": any(e["event"] == "exit" for e in ev),
        "addr_after": [e["detail"]["url"] for e in after if e["event"] == "address"],
        "last_addr": last_address(ev),
        "fetched_after": [e["path"] for e in srv if t_msg is not None and e["t"] >= t_msg],
        "committed_after": [e["detail"]["url"] for e in after if e["event"] == "page-load" and e["detail"]["started"]],
        "clicked": seen["t_action"],
    }


def scenario_bar_buttons():
    """M1 (T9 of M1), M3 T9: the bar's Reload, Back, Forward and Stop, each
    pressed on a shown page by a real click on the button and by the bar's
    message: the browser keeps running, Reload fetches the page again, and
    the address field still shows the page (for Back and Forward, the page
    they go to; for Stop, bb-two, the page showing when the slow load was
    stopped, and never, even briefly, the stopped page: D8)."""
    want = {"reload": BB_TWO, "back": BB_ONE, "forward": BB_TWO, "stop": BB_TWO}
    for button in ["reload", "back", "forward", "stop"]:
        for how in ["click", "script"]:
            label = f"{button} ({'real click' if how == 'click' else 'bar message'})"
            r = bar_button_run(button, how)
            # Controls: the press reached the browser as the bar's message
            # (for a real click, made on the button after the page loaded).
            if how == "click":
                check(f"{label}: control: the button was clicked once the page was ready", r["clicked"] is not None, r)
            check(f"{label}: control: the bar's {button} message reached the browser", r["t_msg"] is not None,
                  [e["detail"]["message"] for e in r["events"] if e["event"] == "chrome-message"])
            # The claim.
            check(f"{label}: the browser doesn't crash (it runs to its scheduled exit)", r["ran_to_exit"],
                  [e["event"] for e in r["events"]][-5:])
            if button == "reload":
                check(f"{label}: the page is fetched again (the server sees it after the press)",
                      "/bb-two" in r["fetched_after"], r["fetched_after"])
            if button == "stop":
                check(f"{label}: the stopped page never commits", not any(u.endswith("/slow") for u in r["committed_after"]),
                      r["committed_after"])
                check(f"{label}: the address never shows the stopped page",
                      not any(u.endswith("/slow") for u in r["addr_after"]), r["addr_after"])
            check(f"{label}: the address field shows {want[button].rsplit('/', 1)[1]} afterwards",
                  r["t_msg"] is not None and r["last_addr"] == want[button], (r["last_addr"], r["addr_after"][-3:]))
            if button in ("back", "forward"):
                print(f"     (reported, not checked) {label}: fetched after the press: {r['fetched_after']}")


# ------------------------------------------------------------- M3, T9 to T12

def loads_between(ev, page, a, b=None):
    """The URLs page `page` committed (page-load, started) in [a, b)."""
    return [e["detail"]["url"] for e in ev if e["event"] == "page-load" and e["detail"]["started"]
            and e["detail"]["entry"] == page and a is not None and e["t"] >= a and (b is None or e["t"] < b)]


def addresses_between(ev, a, b=None):
    """The `address` events' details logged in [a, b)."""
    return [e["detail"] for e in ev if e["event"] == "address"
            and a is not None and e["t"] >= a and (b is None or e["t"] < b)]


def fetched_between(a, b=None):
    """The paths the server was asked for in [a, b)."""
    return [e["path"] for e in server_log() if a is not None and e["t"] >= a and (b is None or e["t"] < b)]


def first_time(ev, pred, after=None):
    """The time of the first event matching `pred` (after `after`), or None."""
    return next((e["t"] for e in ev if pred(e) and (after is None or e["t"] > after)), None)


def is_pane_msg(prefix):
    return lambda e: e["event"] == "pane-message" and e["detail"]["message"].startswith(prefix)


def is_bar_msg(text):
    return lambda e: e["event"] == "chrome-message" and text in e["detail"]["message"]


class ProcWatch:
    """Polls a shell's PID file and the PID's state every 50 ms, in a
    thread, so a scenario can ask what the state was at a given time."""

    def __init__(self, pidfile):
        import threading
        self.pidfile, self.pid, self.states, self.stop = pidfile, None, [], False
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def run(self):
        while not self.stop:
            if self.pid is None and self.pidfile.exists() and self.pidfile.read_text().strip():
                self.pid = int(self.pidfile.read_text().strip())
            if self.pid:
                self.states.append((time.time(), proc_state(self.pid)))
            time.sleep(0.05)

    def at(self, t):
        """Whether the shell was alive at time t: True, False, or None (no sample)."""
        before = [s for tt, s in self.states if t is not None and tt <= t]
        if not before:
            return None
        return before[-1] is not None and before[-1] != "Z"

    def done(self):
        self.stop = True
        self.thread.join(timeout=2)
        if self.pid and proc_state(self.pid) not in (None, "Z"):
            os.kill(self.pid, 9)  # leave no stray process if the browser didn't end it


T9_LEFT, T9_RIGHT = "http://localhost:8080/t9-left", "http://localhost:8080/t9-right"
T9_TYPED_R, T9_TYPED_L = "http://localhost:8080/t9-typed-right", "http://localhost:8080/t9-typed-left"


def focused_page_run(kind, how):
    """One run of a pair, e1 (a web page, left) | e3 (a web page, or a
    terminal, right), selected. The focus goes to e3, by a real click on it
    (`how` = "click") or by messages (unpairing and pairing e3 into the
    selected row again, which focuses the dropped page); an address is
    typed; then the focus goes back to e1 (a click, or selecting the row),
    and another address is typed. Returns what was observed."""
    reset_server_log()
    data = WORK / f"t9-{kind}-{how}-{time.time_ns()}"
    pidfile = WORK / f"t9-pid-{time.time_ns()}"
    right = ("e3", T9_RIGHT, "page") if kind == "web" else ("e3", "", "terminal")
    write_rows(data, [("e2", ("e1", T9_LEFT, "page"), None), ("e4", right, None)])
    steps = [(300, "pane", {"type": "pair", "page": "e3", "row": "e2", "side": "right"}),
             (600, "pane", {"type": "select", "row": "e2"})]
    if how == "script":
        steps += [(3500, "pane", {"type": "unpair", "row": "e2"}),
                  (4000, "pane", {"type": "pair", "page": "e3", "row": "e2", "side": "right"}),
                  (5500, "bar", {"type": "navigate", "input": T9_TYPED_R.split("//")[1]}),
                  (7500, "pane", {"type": "select", "row": "e2"}),
                  (8500, "bar", {"type": "navigate", "input": T9_TYPED_L.split("//")[1]})]
    seen = {}
    before = set(WORK.glob("events-*.log"))
    watch = ProcWatch(pidfile) if kind == "terminal" else None

    def drive():
        wid = window_id()
        right_ready = (lambda: wait_for(before, loaded("e3"), 12)) if kind == "web" else \
            (lambda: wait_for(before, lambda e: e["event"] == "entry-opened" and e["detail"]["entry"] == "e3", 12))
        ok = wait_for(before, loaded("e1"), 12) and right_ready()
        seen["ready"] = bool(ok)
        if how != "click" or not wid or not ok:
            return
        time.sleep(1.5)
        xdo("mousemove", "--window", wid, *map(str, R_PAIR), "click", "1")
        time.sleep(1.5)
        screenshot(f"t9-{kind}-right-focused")
        type_address(wid, T9_TYPED_R.split("//")[1])
        time.sleep(2.5)
        xdo("mousemove", "--window", wid, *map(str, L_PAIR), "click", "1")
        time.sleep(1.5)
        type_address(wid, T9_TYPED_L.split("//")[1])
        time.sleep(2.0)
        screenshot(f"t9-{kind}-end")
    try:
        log = run_browser(None, ms=11000 if how == "script" else 15000, data_dir=data, during=drive, extra={
            "UB_TEST_SHELL": f"/bin/sh {SHELL_END} {pidfile} 30 status 0", **script(*steps)})
    finally:
        if watch:
            watch.done()
    ev = events(log)
    if how == "click":
        t_right = first_time(ev, lambda e: e["event"] == "view-clicked" and e["detail"]["page"] == "e3")
    else:
        pairs = [e["t"] for e in ev if is_pane_msg("Pair")(e)]
        t_right = pairs[1] if len(pairs) > 1 else None
    t_typed_r = first_time(ev, is_bar_msg("t9-typed-right"))
    if how == "click":
        t_left = first_time(ev, lambda e: e["event"] == "view-clicked" and e["detail"]["page"] == "e1", t_typed_r)
    else:
        t_left = first_time(ev, is_pane_msg("Select"), t_typed_r)
    t_typed_l = first_time(ev, is_bar_msg("t9-typed-left"))
    seen.update({"ev": ev, "data": data, "watch": watch, "t_right": t_right, "t_typed_r": t_typed_r,
                 "t_left": t_left, "t_typed_l": t_typed_l})
    return seen


def scenario_focused_page():
    """T9, D38, D42: the bar follows the focused page of a pair. After the
    focus moves to the right page (a real click on it, or messages), the
    address field shows that page's address; a typed address navigates it
    and not the left page; over a terminal, its shell ends and a web page
    takes its place. Then the same for the left page, which is the control
    that the other side can be navigated (so "left untouched" can't pass
    because the left page can't be navigated at all). In a pair of two web
    pages and in a pair of a web page and a terminal."""
    for kind in ["web", "terminal"]:
        for how in ["click", "script"]:
            label = f"focused page ({kind} pair, {'real clicks' if how == 'click' else 'messages'})"
            r = focused_page_run(kind, how)
            ev, t_right, t_typed_r, t_left, t_typed_l = r["ev"], r["t_right"], r["t_typed_r"], r["t_left"], r["t_typed_l"]
            arr = arranges(ev)
            ok = bool(t_right and t_typed_r and t_left and t_typed_l and t_right < t_typed_r < t_left < t_typed_l)
            # Controls: the pair was shown and ready; the timeline happened.
            check(f"{label}: control: the pair e1 | e3 is shown, and both sides were ready",
                  r.get("ready") and any(a["shown"] == ["e1", "e3"] for a in arr), arr[-1:])
            check(f"{label}: control: focus right, type, focus left, type, in that order",
                  ok, (t_right, t_typed_r, t_left, t_typed_l))
            pre = addresses_between(ev, 0, t_right)
            check(f"{label}: control: before the focus moves, the address field shows the left page",
                  pre and pre[-1]["url"] == T9_LEFT, pre[-1:])
            # The focus moves right.
            focus = [e["detail"]["page"] for e in ev if e["event"] == "focus" and ok and t_right <= e["t"] < t_typed_r]
            check(f"{label}: control: the focus moved to e3", focus[-1:] == ["e3"], focus)
            after = addresses_between(ev, t_right, t_typed_r)
            if kind == "web":
                check(f"{label}: with the right page focused, the address field shows its address",
                      after and after[-1]["url"] == T9_RIGHT, after[-1:])
            else:
                check(f"{label}: with the terminal focused, the address field shows the terminal (no address)",
                      after and after[-1]["terminal"] is True and after[-1]["url"] == "", after[-1:])
            # A typed address goes to the right page only.
            got_r = loads_between(ev, "e3", t_typed_r, t_left)
            check(f"{label}: an address typed with the right page focused loads in it",
                  ok and T9_TYPED_R in got_r and "/t9-typed-right" in fetched_between(t_typed_r, t_left), got_r)
            check(f"{label}: ... and not in the left page", ok and loads_between(ev, "e1", t_typed_r, t_left) == [],
                  loads_between(ev, "e1", t_typed_r, t_left))
            addr = addresses_between(ev, t_typed_r, t_left)
            check(f"{label}: ... and the address field shows it", addr and addr[-1]["url"] == T9_TYPED_R, addr[-1:])
            if kind == "terminal":
                w = r["watch"]
                stopped = first_time(ev, lambda e: e["event"] == "entry-stopped" and e["detail"]["entry"] == "e3", t_typed_r)
                opened = [e["detail"] for e in ev if e["event"] == "entry-opened" and ok and e["t"] >= t_typed_r]
                check(f"{label}: control: the terminal's shell was running when the address was typed",
                      w.at(t_typed_r) is True, w.states[:1])
                check(f"{label}: typing over the terminal ends its shell (D42)",
                      ok and w.at(t_typed_r + 1.5) is False, [s for t, s in w.states if t >= t_typed_r][:3])
                check(f"{label}: ... its view is dropped and a web page's view takes its place",
                      stopped is not None and {"entry": "e3", "kind": "page"} in opened, (stopped, opened))
                check(f"{label}: ... in the same place, the right of the pair",
                      arr and arr[-1]["shown"] == ["e1", "e3"], arr[-1:])
                pages = {p.get("id"): p for p in nav_pages(read_nav(r["data"]))}
                check(f"{label}: ... and it is saved as a web page with that address",
                      pages.get("e3", {}).get("kind") == "page" and pages.get("e3", {}).get("url") == T9_TYPED_R,
                      pages.get("e3"))
            # The focus moves back left.
            back = addresses_between(ev, t_left, t_typed_l)
            check(f"{label}: with the left page focused again, the address field shows the left page's address",
                  back and back[-1]["url"] == T9_LEFT, back[-1:])
            got_l = loads_between(ev, "e1", t_typed_l)
            check(f"{label}: control: an address typed with the left page focused loads in it",
                  ok and T9_TYPED_L in got_l, got_l)
            check(f"{label}: ... and not in the right page", ok and loads_between(ev, "e3", t_typed_l) == [],
                  loads_between(ev, "e3", t_typed_l))


H_A1, H_A2 = "http://localhost:8080/h-a1", "http://localhost:8080/h-a2"
H_B1, H_B2 = "http://localhost:8080/h-b1", "http://localhost:8080/h-b2"


def focused_history_run(how):
    """A pair e1 | e3 where both pages have two pages of history (e1: a1
    then a2; e3: b1 then b2), focused on e3. Then Back, Forward and Reload
    are pressed (real clicks on the bar's buttons, or the bar's messages);
    then the focus moves to e1 (a real click, or selecting the row) and
    Back is pressed again. Returns the events."""
    reset_server_log()
    data = WORK / f"t9-history-{how}-{time.time_ns()}"
    write_rows(data, [("e2", ("e1", H_A1, "page"), None), ("e4", ("e3", H_B1, "page"), None)])
    steps = [(300, "pane", {"type": "select", "row": "e4"}),                  # e3: b1
             (1800, "bar", {"type": "navigate", "input": "localhost:8080/h-b2"}),
             (3300, "pane", {"type": "select", "row": "e2"}),                 # e1: a1
             (4800, "bar", {"type": "navigate", "input": "localhost:8080/h-a2"}),
             (6300, "pane", {"type": "pair", "page": "e3", "row": "e2", "side": "right"})]  # focus e3
    if how == "script":
        steps += [(8000, "bar", {"type": "back"}), (10000, "bar", {"type": "forward"}),
                  (12000, "bar", {"type": "reload"}), (14000, "pane", {"type": "select", "row": "e2"}),
                  (15500, "bar", {"type": "back"})]
    before = set(WORK.glob("events-*.log"))
    seen = {}

    def drive():
        wid = window_id()
        if how != "click" or not wid:
            return
        hit = wait_for(before, is_pane_msg("Pair"), 15) and wait_for(before, loaded("e1"), 5)
        seen["ready"] = bool(hit)
        if not hit:
            return
        time.sleep(1.5)
        for button in ["back", "forward", "reload"]:
            xdo("mousemove", "--window", wid, *map(str, BAR_BUTTONS[button]), "click", "1")
            time.sleep(0.3)
            xdo("mousemove", "--window", wid, "600", "500")
            time.sleep(1.7)
        xdo("mousemove", "--window", wid, *map(str, L_PAIR), "click", "1")
        time.sleep(1.5)
        xdo("mousemove", "--window", wid, *map(str, BAR_BUTTONS["back"]), "click", "1")
        time.sleep(0.3)
        xdo("mousemove", "--window", wid, "600", "500")
        time.sleep(1.5)
    log = run_browser(None, ms=18000, data_dir=data, during=drive, extra=script(*steps))
    return events(log), seen


def scenario_focused_history():
    """T9, D38: Back, Forward and Reload act on the focused page of a pair
    only. Each press is checked against what each page committed and what
    the server was asked for between it and the next press. Control: Back
    pressed with the left page focused acts on it, so the left page could
    have gone back all along."""
    for how in ["click", "script"]:
        label = f"focused history ({'real clicks' if how == 'click' else 'bar messages'})"
        ev, seen = focused_history_run(how)
        presses = [(e["detail"]["message"], e["t"]) for e in ev if e["event"] == "chrome-message"
                   and e["detail"]["message"] in ("Back", "Forward", "Reload")]
        names = [n for n, _ in presses]
        check(f"{label}: control: Back, Forward, Reload, then Back reached the browser", names == [
            "Back", "Forward", "Reload", "Back"], names)
        if names != ["Back", "Forward", "Reload", "Back"]:
            continue
        t_pair = first_time(ev, is_pane_msg("Pair"))
        (_, t_back), (_, t_fwd), (_, t_rel), (_, t_back2) = presses
        if how == "click":
            t_left = first_time(ev, lambda e: e["event"] == "view-clicked" and e["detail"]["page"] == "e1", t_rel)
        else:
            t_left = first_time(ev, is_pane_msg("Select"), t_rel)
        # Controls: the histories were made; e3 was focused when the presses began.
        check(f"{label}: control: e3 went b1 then b2, and e1 a1 then a2, before the presses",
              loads_between(ev, "e3", 0, t_pair) == [H_B1, H_B2] and loads_between(ev, "e1", 0, t_pair) == [H_A1, H_A2],
              (loads_between(ev, "e3", 0, t_pair), loads_between(ev, "e1", 0, t_pair)))
        focus = [e["detail"]["page"] for e in ev if e["event"] == "focus" and t_pair is not None
                 and t_pair <= e["t"] < t_back]
        check(f"{label}: control: e3 is focused when Back is pressed", focus[-1:] == ["e3"], focus)
        check(f"{label}: control: the focus moved to e1 before the last Back",
              t_left is not None and t_left < t_back2, (t_left, t_back2))
        for name, a, b, page, other, want in [("Back", t_back, t_fwd, "e3", "e1", H_B1),
                                             ("Forward", t_fwd, t_rel, "e3", "e1", H_B2),
                                             ("Reload", t_rel, t_left, "e3", "e1", H_B2),
                                             ("Back, e1 focused", t_back2, None, "e1", "e3", H_A1)]:
            got = loads_between(ev, page, a, b)
            check(f"{label}: {name} acts on {page} (it commits {want.rsplit('/', 1)[1]})", got[-1:] == [want], got)
            check(f"{label}: {name} leaves {other} alone (it commits nothing)", loads_between(ev, other, a, b) == [],
                  loads_between(ev, other, a, b))
            addr = addresses_between(ev, a, b)
            check(f"{label}: after {name}, the address field shows {want.rsplit('/', 1)[1]}",
                  addr and addr[-1]["url"] == want, addr[-1:])
        fetched = fetched_between(t_rel, t_left)
        check(f"{label}: Reload fetches the focused page again, and not the other",
              "/h-b2" in fetched and not any(p.startswith("/h-a") for p in fetched), fetched)


PANE_AT = (0, 44)  # the pane's view in the window: at the left, below the bar (ui::compute)


def pane_items(ev, label):
    """The answer to the script step [ms, "pane-rects", label]: {ub: (rect,
    visible)}, or None if none was logged."""
    for e in ev:
        if e["event"] == "pane-rects" and e["detail"]["label"] == label:
            items = e["detail"]["items"]
            return {i.get("ub"): (i.get("rect"), i.get("visible")) for i in (items if isinstance(items, list) else [])
                    if isinstance(i, dict)}
    return None


def shown_in_pane(items, ub):
    return bool(items) and ub in items and items[ub][1] is True


def pane_shape(detail):
    """A `pane` event's rows as [(row id, left id, right id or None)]."""
    return [(r.get("id"), (r.get("left") or {}).get("id"), (r.get("right") or {}).get("id"))
            for r in detail.get("rows", [])]


def last_pane(ev, a, b=None):
    """The last `pane` event's detail logged in [a, b), or None."""
    hits = [e["detail"] for e in ev if e["event"] == "pane" and a is not None and e["t"] >= a
            and (b is None or e["t"] < b)]
    return hits[-1] if hits else None


# When the scenario asks the pane where things are ("pane-rects", at these
# times), and what it does with the answer.
T10_STEPS = [(3000, "start"), (4500, "hover-e5"), (5500, "no-hover"), (6500, "pair-right"), (11000, "pair-left"),
             (15500, "paired"), (17000, "unpaired"), (18500, "hover-e3"), (20000, "move"), (24500, "new"),
             (26000, "select"), (27500, "final")]


def scenario_pane_ui():
    """T10, D40, D41, D45: the pane's interface, used with the real mouse.
    Four single rows (e2: e1, e4: e3, e6: e5, e8: e7), e2 selected, the
    pane open. The scenario asks the pane where its elements are (the
    `pane-rects` hook) and then, with xdotool: hovers a pill (its close
    button appears), drags pill e5 onto the right of row e2 (pair, right)
    and pill e7 onto the left of row e4 (pair, left), clicks e4's unpair
    button, hovers and clicks e3's close button, drags e4's grip above e2
    (move), clicks New, and clicks row e2 (select). Each action must send
    its validated message (`pane-message`, logged only once ui.md's IPC section accepted
    it), and the `pane` state that follows must show it done. Screenshots
    go to $UB_ARTIFACTS as t10-*.png. Outside drops stay refused: see the
    outside-drops scenario."""
    reset_server_log()
    data = WORK / f"t10-{time.time_ns()}"
    write_rows(data, [("e2", ("e1", "http://localhost:8080/t10-a", "page"), None),
                      ("e4", ("e3", "http://localhost:8080/t10-b", "page"), None),
                      ("e6", ("e5", "http://localhost:8080/t10-c", "page"), None),
                      ("e8", ("e7", "http://localhost:8080/t10-d", "page"), None)])
    seen = {"acts": [], "rects": {}}
    before = set(WORK.glob("events-*.log"))

    def drive():
        wid = window_id()
        if not wid:
            return
        xdo("mousemove", "--window", wid, "700", "600")  # off the pane
        bo = window_origin(wid)

        def rects(label):
            hit = wait_for(before, lambda e: e["event"] == "pane-rects" and e["detail"]["label"] == label, 12)
            seen["rects"][label] = pane_items([hit], label) if hit else None
            return seen["rects"][label]

        def at(label, ub, fx=0.5, fy=0.5):
            item = (seen["rects"].get(label) or {}).get(ub)
            r = item[0] if item else None
            if not (isinstance(r, list) and len(r) == 4 and bo):
                return None
            return (bo[0] + PANE_AT[0] + int(r[0] + r[2] * fx), bo[1] + PANE_AT[1] + int(r[1] + r[3] * fy))

        def click(p, name):
            if p:
                seen["acts"].append((name, time.time()))
                xdo("mousemove", *map(str, p), "click", "1")
                time.sleep(0.3)

        def drag_from(src, dst, name):
            if src and dst:
                seen["acts"].append((name, time.time()))
                drag(*src, *dst)

        if not rects("start"):
            return
        screenshot("t10-start")
        p = at("start", "pill e5")
        if p:
            xdo("mousemove", *map(str, p))
        rects("hover-e5")
        screenshot("t10-hover")
        xdo("mousemove", "--window", wid, "700", "600")
        rects("no-hover")
        rects("pair-right")
        drag_from(at("pair-right", "pill e5"), at("pair-right", "row e2", 0.8), "pair-right")
        rects("pair-left")
        drag_from(at("pair-left", "pill e7"), at("pair-left", "row e4", 0.2), "pair-left")
        rects("paired")
        screenshot("t10-paired")
        click(at("paired", "unpair e4"), "unpair")
        rects("unpaired")
        p = at("unpaired", "pill e3")
        if p:
            xdo("mousemove", *map(str, p))
        rects("hover-e3")
        click(at("hover-e3", "close e3"), "close")
        rects("move")
        drag_from(at("move", "grip e4"), at("move", "row e2", 0.5, 0.2), "move")
        rects("new")
        click(at("new", "new"), "new")
        rects("select")
        click(at("select", "pill e1", 0.25), "select")
        rects("final")
        screenshot("t10-final")

    log = run_browser(None, ms=29500, data_dir=data, during=drive, extra={
        "UB_TEST_SHELL": BASH,
        **script((300, "bar", {"type": "toggle-pane"}), (600, "pane", {"type": "select", "row": "e2"}),
                 *[(ms, "pane-rects", label) for ms, label in T10_STEPS])})
    ev = events(log)
    R = seen["rects"]
    start, hover, nohover, paired = R.get("start"), R.get("hover-e5"), R.get("no-hover"), R.get("paired")
    # Controls: the hook answered; the pane listed the four rows.
    check("pane ui: control: the pane answered where its elements are (pane-rects)", bool(start),
          sorted(start)[:12] if start else [e["event"] for e in ev if "rect" in e["event"]])
    panes = [e for e in ev if e["event"] == "pane"]
    t_first = seen["acts"][0][1] if seen["acts"] else None
    p0 = last_pane(ev, 0, t_first)
    check("pane ui: control: the pane was told the four rows, e2 selected",
          p0 and pane_shape(p0) == [("e2", "e1", None), ("e4", "e3", None), ("e6", "e5", None), ("e8", "e7", None)]
          and [r.get("selected") for r in p0["rows"]] == [True, False, False, False], p0)
    # The rows, grips and pills.
    for row, page in [("e2", "e1"), ("e4", "e3"), ("e6", "e5"), ("e8", "e7")]:
        check(f"pane ui: row {row} shows, with a grip and the pill of {page}",
              all(shown_in_pane(start, u) for u in (f"row {row}", f"grip {row}", f"pill {page}")),
              {u: (start or {}).get(u) for u in (f"row {row}", f"grip {row}", f"pill {page}")})
    check("pane ui: the New button shows", shown_in_pane(start, "new"), (start or {}).get("new"))
    check("pane ui: a single row has no unpair button",
          bool(start) and not any(u.startswith("unpair ") for u in start), sorted(u for u in start or {} if "unpair" in u))
    # The close button on hover. Control: it is hidden without the hover.
    check("pane ui: control: without a hover, e5's close button is hidden",
          bool(start) and bool(nohover) and not shown_in_pane(start, "close e5") and not shown_in_pane(nohover, "close e5"),
          ((start or {}).get("close e5"), (nohover or {}).get("close e5")))
    check("pane ui: hovering e5's pill shows its close button", shown_in_pane(hover, "close e5"),
          (hover or {}).get("close e5"))
    check("pane ui: ... and only its own (e7's stays hidden)", bool(hover) and not shown_in_pane(hover, "close e7"),
          (hover or {}).get("close e7"))
    # The running dot. Control: a page not running has none, and gets one once it runs.
    check("pane ui: the running page e1 shows a dot", shown_in_pane(start, "dot e1"), (start or {}).get("dot e1"))
    check("pane ui: pages not running show no dot (e3, e5, e7)",
          bool(start) and not any(shown_in_pane(start, f"dot {p}") for p in ("e3", "e5", "e7")),
          {p: (start or {}).get(f"dot {p}") for p in ("e3", "e5", "e7")})
    check("pane ui: once e5 runs (paired into the shown row), it shows a dot", shown_in_pane(paired, "dot e5"),
          (paired or {}).get("dot e5"))
    running = {pg.get("id"): pg.get("running") for pg in pane_pages(p0 or {})}
    check("pane ui: the pane state says which pages run (e1 only, at first)",
          running == {"e1": True, "e3": False, "e5": False, "e7": False}, running)
    # The pair's unpair buttons.
    check("pane ui: each pair shows an unpair button",
          shown_in_pane(paired, "unpair e2") and shown_in_pane(paired, "unpair e4"),
          sorted(u for u in paired or {} if "unpair" in u))

    # The actions: each sends its message, and only it, and the state follows.
    acts = seen["acts"]
    names = [n for n, _ in acts]
    want = [("pair-right", 'Pair { page: "e5", row: "e2", side: Right }', [("e2", "e1", "e5"), ("e4", "e3", None), ("e8", "e7", None)]),
            ("pair-left", 'Pair { page: "e7", row: "e4", side: Left }', [("e2", "e1", "e5"), ("e4", "e7", "e3")]),
            ("unpair", 'Unpair { row: "e4" }', None),
            ("close", 'Close { page: "e3" }', [("e2", "e1", "e5"), ("e4", "e7", None)]),
            ("move", 'Move { row: "e4", to: 0 }', [("e4", "e7", None), ("e2", "e1", "e5")]),
            ("new", "New", None),
            ("select", 'Select { row: "e2" }', None)]
    check("pane ui: control: every action was made (its positions were found)", names == [w[0] for w in want], names)
    times = dict(acts)
    order = [w[0] for w in want]
    for i, (name, msg, shape) in enumerate(want):
        a = times.get(name)
        b = next((times[n] for n in order[i + 1:] if n in times), None)
        got = [e["detail"]["message"] for e in ev if e["event"] == "pane-message" and a is not None
               and e["t"] >= a and (b is None or e["t"] < b)]
        check(f"pane ui: {name} sends {msg}", msg in got, got)
        check(f"pane ui: {name} sends nothing else", a is not None and got == [msg], got)
        after = last_pane(ev, a, b)
        if shape is not None:
            check(f"pane ui: after {name}, the pane shows the rows as they now are",
                  after and pane_shape(after) == shape, pane_shape(after) if after else None)
        if name == "unpair":
            s = pane_shape(after) if after else []
            check("pane ui: after unpair, e4 holds e7 alone and e3 has a row of its own right after it",
                  len(s) == 3 and s[0] == ("e2", "e1", "e5") and s[1] == ("e4", "e7", None) and s[2][1:] == ("e3", None), s)
        if name == "new":
            rows = (after or {}).get("rows", [])
            check("pane ui: after New, a terminal row is added at the end, selected",
                  len(rows) == 3 and (rows[-1].get("left") or {}).get("detail") == "Terminal" and rows[-1].get("selected"),
                  rows[-1:] if rows else rows)
        if name == "select":
            rows = (after or {}).get("rows", [])
            check("pane ui: after the click on row e2, it is selected",
                  [r.get("id") for r in rows if r.get("selected")] == ["e2"], [(r.get("id"), r.get("selected")) for r in rows])


def scenario_pane_ui_refresh():
    """T10 review: the pane refreshed during a drag. Row e2's page changes
    its title every 300 ms (/title-timer), so while it runs the pane is sent
    a new state, and redraws its rows, several times a second, the dragged
    row's element with them. Rows e2, e4, e6, e8; e2 selected; pane open.

    A. A real drag of e8's grip is held while a scripted move (e2 to the
       end) reorders the rows, so e8 goes from index 3 to 2; then it is
       dropped on the lower half of e2, now the last row. With the current
       index that is Move { row: "e8", to: 3 } (e8 below e2); with the
       index the drag started with it is no move at all. The pane must then
       show e8 last, and no drop marker.
    B. A real drag of e4's grip is held over row e6 while the pane redraws
       (control: the drop marker shows), then moved off the pane, onto the
       page, and released there: no message is sent, and no drop marker is
       left.
    C. Then a fresh drag (e4's grip above e8) still sends the right move:
       the state a lost dragend leaves behind doesn't spoil the next drag.

    The drop marker is read from the pane-rects hook as the element with
    data-ub "drop-marker"."""
    reset_server_log()
    data = WORK / f"t10-refresh-{time.time_ns()}"
    write_rows(data, [("e2", ("e1", "http://localhost:8080/title-timer", "page"), None),
                      ("e4", ("e3", "http://localhost:8080/t10r-b", "page"), None),
                      ("e6", ("e5", "http://localhost:8080/t10r-c", "page"), None),
                      ("e8", ("e7", "http://localhost:8080/t10r-d", "page"), None)])
    seen = {"rects": {}, "t": {}}
    before = set(WORK.glob("events-*.log"))

    def drive():
        wid = window_id()
        if not wid:
            return
        xdo("mousemove", "--window", wid, "700", "600")
        bo = window_origin(wid)

        def rects(label):
            hit = wait_for(before, lambda e: e["event"] == "pane-rects" and e["detail"]["label"] == label, 12)
            seen["rects"][label] = pane_items([hit], label) if hit else None
            return seen["rects"][label]

        def at(label, ub, fx=0.5, fy=0.5):
            item = (seen["rects"].get(label) or {}).get(ub)
            r = item[0] if item else None
            if not (isinstance(r, list) and len(r) == 4 and bo):
                return None
            return (bo[0] + PANE_AT[0] + int(r[0] + r[2] * fx), bo[1] + PANE_AT[1] + int(r[1] + r[3] * fy))

        def press(p):
            xdo("mousemove", *map(str, p))
            time.sleep(0.3)
            xdo("mousedown", "1")
            time.sleep(0.2)
            for i in range(1, 6):  # start the drag: a few small moves down
                xdo("mousemove", str(p[0]), str(p[1] + 4 * i))
                time.sleep(0.05)

        def glide(p, q, steps=10):
            for i in range(1, steps + 1):
                xdo("mousemove", str(p[0] + (q[0] - p[0]) * i // steps), str(p[1] + (q[1] - p[1]) * i // steps))
                time.sleep(0.05)

        # A.
        if not rects("a"):
            return
        g = at("a", "grip e8")
        if not g:
            return
        seen["t"]["a"] = time.time()
        press(g)
        mid = at("a", "row e4", 0.5, 0.5)
        if mid:
            glide((g[0], g[1] + 20), mid)
        # Hold (over row e4) through the scripted move, then find e2 where it now is.
        wait_for(before, is_pane_msg('Move { row: "e2"'), 6)
        rects("a-held")
        dst = at("a-held", "row e2", 0.5, 0.8)
        if dst and mid:
            glide(mid, dst)
            time.sleep(0.6)  # over e2's lower half, through two redraws
        seen["t"]["a-drop"] = time.time()
        xdo("mouseup", "1")
        time.sleep(0.8)
        rects("a-after")
        screenshot("t10-refresh-a")
        # B.
        rects("b")
        g = at("b", "grip e4")
        over = at("b", "row e6", 0.5, 0.75)
        if not (g and over):
            return
        seen["t"]["b"] = time.time()
        press(g)
        glide((g[0], g[1] + 20), over)
        rects("b-held")
        screenshot("t10-refresh-b-held")
        off = (bo[0] + 700, bo[1] + 500)
        glide(over, off)
        time.sleep(0.4)
        seen["t"]["b-release"] = time.time()
        xdo("mouseup", "1")
        time.sleep(0.8)
        rects("b-after")
        screenshot("t10-refresh-b-after")
        # C.
        rects("c")
        g, dst = at("c", "grip e4"), at("c", "row e8", 0.5, 0.2)
        if g and dst:
            seen["t"]["c"] = time.time()
            drag(*g, *dst)
        rects("c-after")
        seen["t"]["end"] = time.time()

    log = run_browser(None, ms=24000, data_dir=data, during=drive, extra=script(
        (300, "bar", {"type": "toggle-pane"}), (600, "pane", {"type": "select", "row": "e2"}),
        (3000, "pane-rects", "a"), (5000, "pane", {"type": "move", "row": "e2", "to": 3}),
        (5400, "pane-rects", "a-held"), (8000, "pane-rects", "a-after"),
        (9000, "pane-rects", "b"), (11000, "pane-rects", "b-held"), (13500, "pane-rects", "b-after"),
        (14500, "pane-rects", "c"), (19500, "pane-rects", "c-after")))
    ev = events(log)
    R, T = seen["rects"], seen["t"]

    def user_msgs(a, b):
        return [e["detail"]["message"] for e in ev if e["event"] == "pane-message" and a is not None
                and e["t"] >= a and (b is None or e["t"] < b) and e["detail"]["message"] != "Ready"
                and not e["detail"]["message"].startswith('Move { row: "e2"')]

    def marker(label):
        return shown_in_pane(R.get(label), "drop-marker")

    t_moved = first_time(ev, is_pane_msg('Move { row: "e2"'))
    redraws = [e["t"] for e in ev if e["event"] == "pane" and T.get("a") and T["a"] <= e["t"] < (T.get("a-drop") or 0)]
    # Controls: the pane answered; the drag was held across the scripted
    # reorder and across redraws; e8 was at index 2 when it was dropped.
    check("pane refresh: control: the pane answered where its elements are", bool(R.get("a")), sorted(R))
    check("pane refresh: control: drag A was held through the scripted reorder",
          T.get("a") and T.get("a-drop") and t_moved and T["a"] < t_moved < T["a-drop"], (T, t_moved))
    check("pane refresh: control: the pane was redrawn at least 3 times during drag A", len(redraws) >= 3, len(redraws))
    mid = last_pane(ev, t_moved or 0, T.get("a-drop"))
    check("pane refresh: control: when A was dropped, the rows were e4, e6, e8, e2 (e8 at index 2)",
          mid and [r[0] for r in pane_shape(mid)] == ["e4", "e6", "e8", "e2"], mid and pane_shape(mid))
    got = user_msgs(T.get("a"), T.get("b"))
    check('pane refresh: A, dropped below e2 after a redraw, sends Move { row: "e8", to: 3 } (the current index)',
          got == ['Move { row: "e8", to: 3 }'], got)
    after = last_pane(ev, T.get("a-drop") or 0, T.get("b"))
    check("pane refresh: after A, e8 is last", after and [r[0] for r in pane_shape(after)] == ["e4", "e6", "e2", "e8"],
          after and pane_shape(after))
    check("pane refresh: after A, no drop marker is left", R.get("a-after") is not None and not marker("a-after"),
          (R.get("a-after") or {}).get("drop-marker"))
    # B.
    check("pane refresh: control: during drag B, over a row, the drop marker shows", marker("b-held"),
          (R.get("b-held") or {}).get("drop-marker"))
    got = user_msgs(T.get("b"), T.get("c"))
    check("pane refresh: B, released off the pane after redraws, sends no message", T.get("b") and got == [], got)
    check("pane refresh: after B, no drop marker is left", R.get("b-after") is not None and not marker("b-after"),
          (R.get("b-after") or {}).get("drop-marker"))
    # C.
    order_c = [r[0] for r in pane_shape(last_pane(ev, T.get("b") or 0, T.get("c")) or {})]
    got = user_msgs(T.get("c"), None)
    want_to = order_c.index("e8") - 1 if "e8" in order_c and "e4" in order_c and order_c.index("e4") < order_c.index("e8") \
        else (order_c.index("e8") if "e8" in order_c else None)
    check(f"pane refresh: C, a fresh drag of e4 above e8, sends Move {{ row: \"e4\", to: {want_to} }}",
          T.get("c") and got == [f'Move {{ row: "e4", to: {want_to} }}'], (order_c, got))
    end = last_pane(ev, T.get("c") or 0)
    s = [r[0] for r in pane_shape(end)] if end else []
    check("pane refresh: after C, e4 is just above e8, and no drop marker is left",
          "e4" in s and "e8" in s and s.index("e4") + 1 == s.index("e8") and R.get("c-after") is not None
          and not marker("c-after"), (s, (R.get("c-after") or {}).get("drop-marker")))


def rgb_at(wid, points):
    """The (r, g, b) at each of `points` (window coordinates), from one
    screenshot of the window, or None for a point that couldn't be read."""
    env = {"DISPLAY": DISPLAY, "PATH": "/usr/bin:/bin"}
    shot = WORK / f"rgb-{time.time_ns()}.png"
    subprocess.run(["import", "-window", str(wid), str(shot)], env=env, capture_output=True)
    out = []
    for x, y in points:
        s = subprocess.run(["convert", str(shot), "-crop", f"1x1+{x}+{y}", "+repage", "-format",
                            "%[fx:int(255*r)] %[fx:int(255*g)] %[fx:int(255*b)]", "info:"],
                           env=env, capture_output=True, text=True).stdout.split()
        out.append(tuple(int(v) for v in s) if len(s) == 3 else None)
    return out


def hue(rgb):
    """"red" or "blue" for a point showing one of the two pages (dimmed or not), else "other"."""
    if not rgb:
        return None
    r, g, b = rgb
    return "red" if r > 60 and r > 2 * b and r > 2 * g else "blue" if b > 60 and b > 2 * r and b > 2 * g else "other"


DIVIDER_WIDTH, MIN_PAGE_WIDTH = 6, 200  # ui.md
WIN_W, WIN_H = 1200, 800                # the window main.md opens


def pointer_drag(xs, y, record):
    """A real drag with the mouse held: presses at window x xs[0], moves to
    each of xs[1:] in turn, and releases. Window coordinates are made screen
    coordinates by the caller (`record["origin"]`). Appends (time, x) for
    each position reached, and returns (time pressed, time released)."""
    ox, oy = record["origin"]
    xdo("mousemove", str(ox + xs[0]), str(oy + y))
    time.sleep(0.3)
    t_down = time.time()
    xdo("mousedown", "1")
    time.sleep(0.2)
    for x in xs[1:]:
        xdo("mousemove", str(ox + x), str(oy + y))
        record["moves"].append((time.time(), x))
        time.sleep(0.15)
    time.sleep(0.3)
    t_up = time.time()
    xdo("mouseup", "1")
    time.sleep(0.8)
    return t_down, t_up


def scenario_divider():
    """T11, D39: the native divider between a pair. A pair of a red page
    (left) and a blue one (right) is shown, pane closed, 1200 wide. Real
    xdotool drags on the divider (mousedown, mousemove, mouseup), moving
    over both content views: the `arrange` event's left and right
    rectangles follow the pointer (the divider centred on it), never
    narrower than MIN_PAGE_WIDTH; the screen shows the pages where the log
    says. A click on a page after the drag keeps the split (the control
    for the reset); selecting another row and this one again resets it to
    50/50. A drag that starts on a page, not the divider, moves nothing.
    navigator.toml is unchanged by the drags."""
    reset_server_log()
    data = WORK / f"divider-{time.time_ns()}"
    f = data / "navigator.toml"
    write_rows(data, [("e2", ("e1", "http://localhost:8080/red", "page"), None),
                      ("e4", ("e3", "http://localhost:8080/blue", "page"), None),
                      ("e6", ("e5", "http://localhost:8080/bright?n=D", "page"), None)])
    seen = {"moves": [], "drags": {}}
    before = set(WORK.glob("events-*.log"))
    y = 400
    below = WIN_H - 44
    available = WIN_W - DIVIDER_WIDTH

    def drive():
        wid = window_id()
        ok = wid and wait_for(before, loaded("e1"), 12) and wait_for(before, loaded("e3"), 12)
        if not ok:
            return
        time.sleep(1.5)
        seen["origin"] = window_origin(wid)
        if not seen["origin"]:
            return
        arr = [a for a in arranges(events(latest_log(before))) if a["shown"] == ["e1", "e3"]]
        left = arr[-1]["left"] if arr else None
        if not (isinstance(left, list) and len(left) == 4):
            return
        x0 = left[0] + left[2] + DIVIDER_WIDTH // 2  # the divider's centre
        seen["file_before"] = (file_stat(f), f.read_text() if f.exists() else "")
        seen["rgb_before"] = rgb_at(wid, [(700, y), (500, y)])
        screenshot("divider-start")
        # 1. Right, from the divider into the right page, 20 px at a time.
        seen["drags"]["right"] = pointer_drag([x0 + 20 * i for i in range(11)], y, seen)
        seen["rgb_after_right"] = rgb_at(wid, [(700, y), (850, y)])
        screenshot("divider-right")
        # 2. Past the right minimum, then all the way back past the left one.
        x1 = x0 + 200
        seen["drags"]["clamp"] = pointer_drag([x1] + list(range(x1 + 50, 1151, 50)) + list(range(1050, 49, -100)), y, seen)
        seen["rgb_after_clamp"] = rgb_at(wid, [(150, y), (250, y)])
        # 3. From the left minimum to x 500.
        x2 = MIN_PAGE_WIDTH + DIVIDER_WIDTH // 2
        seen["drags"]["back"] = pointer_drag([x2] + list(range(x2 + 50, 501, 50)) + [500], y, seen)
        screenshot("divider-500")
        # Control: a click on the right page (focus moves; the views are placed again).
        seen["t_click"] = time.time()
        xdo("mousemove", "--window", wid, "900", str(y), "click", "1")
        time.sleep(1.0)
        # A drag that starts on the left page, not the divider.
        seen["drags"]["page"] = pointer_drag([300, 350, 400, 450], y, {"origin": seen["origin"], "moves": []})
        seen["file_after"] = (file_stat(f), f.read_text() if f.exists() else "")
        seen["t_done"] = time.time()

    log = run_browser(None, ms=26000, data_dir=data, during=drive, extra={
        **script((300, "pane", {"type": "pair", "page": "e3", "row": "e2", "side": "right"}),
                 (600, "pane", {"type": "select", "row": "e2"}),
                 (22000, "pane", {"type": "select", "row": "e6"}),
                 (23500, "pane", {"type": "select", "row": "e2"}))})
    ev = events(log)
    timed = [(e["t"], e["detail"]) for e in ev if e["event"] == "arrange"]
    pair = [(t, a) for t, a in timed if a["shown"] == ["e1", "e3"]]
    drags = seen["drags"]

    def width_at(t):
        """The left page's width in the last arrange of the pair at or before t."""
        hits = [a["left"][2] for tt, a in pair if tt <= t and isinstance(a["left"], list)]
        return hits[-1] if hits else None

    def expect(x):
        return max(MIN_PAGE_WIDTH, min(available - MIN_PAGE_WIDTH, x - DIVIDER_WIDTH // 2))

    check("divider: control: the pair was shown split 50/50 at first",
          pair and pair[0][1]["left"] == [0, 44, available // 2, below], pair[:1])
    t_sel6 = first_time(ev, is_pane_msg('Select { row: "e6"'))
    check("divider: control: all four drags were made before the reselect",
          set(drags) == {"right", "clamp", "back", "page"} and seen.get("t_done") is not None
          and t_sel6 is not None and seen["t_done"] < t_sel6, (sorted(drags), seen.get("t_done"), t_sel6))
    # The claim: the views follow the pointer during the drag.
    for name in ["right", "clamp", "back"]:
        if name not in drags:
            check(f"divider: the {name} drag follows the pointer", False, "not made")
            continue
        t_down, t_up = drags[name]
        moves = [(t, x) for t, x in seen["moves"] if t_down <= t <= t_up]
        during = {a["left"][2] for t, a in pair if t_down <= t <= t_up + 0.5 and isinstance(a["left"], list)}
        hit = [x for t, x in moves if expect(x) in during]
        check(f"divider: the {name} drag follows the pointer (the left page's width tracks each position)",
              moves and len(hit) >= 0.8 * len(moves), (len(hit), len(moves), sorted(during)[:20]))
        final = width_at(t_up + 0.7)
        check(f"divider: after the {name} drag, the left page ends where the pointer let go",
              moves and final == expect(moves[-1][1]), (final, moves[-1:] and expect(moves[-1][1])))
    # The right page takes the rest, beside the divider, in every arrange of the pair.
    bad = [(a["left"], a["right"]) for t, a in pair if not (
        isinstance(a["left"], list) and isinstance(a["right"], list) and a["left"][:2] == [0, 44]
        and a["right"] == [a["left"][2] + DIVIDER_WIDTH, 44, available - a["left"][2], below] and a["left"][3] == below)]
    check("divider: in every arrangement the right page takes the rest, beside the divider", pair and bad == [], bad[:3])
    # The minimum width. Controls: the pointer went past both limits, and the widths reached them.
    widths = [w for t, a in pair for w in (a["left"][2] if isinstance(a["left"], list) else None,
                                           a["right"][2] if isinstance(a["right"], list) else None)]
    check("divider: no page is ever narrower than MIN_PAGE_WIDTH", widths and all(
        isinstance(w, int) and w >= MIN_PAGE_WIDTH for w in widths), sorted(w for w in widths if w is not None)[:3])
    check("divider: control: dragged past the right limit, the left page stops at the largest width",
          available - MIN_PAGE_WIDTH in {a["left"][2] for t, a in pair if isinstance(a["left"], list)},
          sorted({a["left"][2] for t, a in pair if isinstance(a["left"], list)})[-3:])
    check("divider: control: dragged past the left limit, the left page stops at MIN_PAGE_WIDTH",
          MIN_PAGE_WIDTH in {a["left"][2] for t, a in pair if isinstance(a["left"], list)},
          sorted({a["left"][2] for t, a in pair if isinstance(a["left"], list)})[:3])
    # On screen.
    rb, rr, rc = seen.get("rgb_before"), seen.get("rgb_after_right"), seen.get("rgb_after_clamp")
    check("divider: control: on screen, x 700 shows the right (blue) page before the drag, x 500 the left (red)",
          rb and [hue(c) for c in rb] == ["blue", "red"], rb)
    check("divider: on screen, after dragging to x 800, x 700 shows the left (red) page, x 850 the right (blue)",
          rr and [hue(c) for c in rr] == ["red", "blue"], rr)
    check("divider: on screen, at the left limit, x 150 shows the left page and x 250 the right",
          rc and [hue(c) for c in rc] == ["red", "blue"], rc)
    # Control for the reset: a click after the drag keeps the split.
    t_click = seen.get("t_click")
    click_arr = [a for t, a in pair if t_click and t_click <= t < (seen.get("t_done") or 0)]
    check("divider: control: a click on a page after the drag keeps the split (the views are placed, at 497)",
          click_arr and all(isinstance(a["left"], list) and a["left"][2] == expect(500) for a in click_arr),
          [a["left"] for a in click_arr][:3])
    if "page" in drags:
        t_down, t_up = drags["page"]
        moved = {a["left"][2] for t, a in pair if t_down <= t <= t_up + 0.5 and isinstance(a["left"], list)}
        check("divider: a drag that starts on a page, not the divider, moves nothing",
              width_at(t_up + 0.7) == expect(500) and moved <= {expect(500)}, (moved, width_at(t_up + 0.7)))
    # The reset.
    t_sel2 = first_time(ev, is_pane_msg('Select { row: "e2"'), t_sel6)
    other = [a for t, a in timed if t_sel6 and t >= t_sel6 and (t_sel2 is None or t < t_sel2)]
    check("divider: control: selecting row e6 shows its page alone", other and other[-1]["shown"] == ["e5"], other[-1:])
    again = [a for t, a in pair if t_sel2 and t >= t_sel2]
    check("divider: selecting another row and this one again resets the split to 50/50",
          again and again[0]["left"] == [0, 44, available // 2, below]
          and again[0]["right"] == [available // 2 + DIVIDER_WIDTH, 44, available - available // 2, below],
          again[:1])
    # Not saved.
    fb, fa = seen.get("file_before"), seen.get("file_after")
    check("divider: control: before the drags the file held the pair (the pair rewrote it)",
          fb and nav_shape(parse_nav(fb[1])) == [("e2", ["e1", "e3"]), ("e6", ["e5"])], fb and fb[1])
    check("divider: the drags don't rewrite navigator.toml", fb and fa and fb == fa, (fb and fb[0], fa and fa[0]))
    nav = read_nav(data)
    extra = sorted({k for k in (nav or {}) if k not in ("version", "row")}
                   | {k for r in (nav or {}).get("row", []) for k in r if k not in ("id", "folder", "left", "right")})
    check("divider: the file keeps no divider (only version and rows)", nav is not None and extra == [], extra)
    divider_buttons()
    divider_repair()


def pair_widths(ev, a, b=None, shown=("e1", "e3")):
    """The left page's widths in the arranges of the pair `shown` logged in [a, b)."""
    return [e["detail"]["left"][2] for e in ev if e["event"] == "arrange" and e["detail"]["shown"] == list(shown)
            and isinstance(e["detail"]["left"], list) and a is not None and e["t"] >= a and (b is None or e["t"] < b)]


def divider_start(before):
    """Waits for the red | blue pair; returns (window id, origin, divider x) or None."""
    wid = window_id()
    if not (wid and wait_for(before, loaded("e1"), 12) and wait_for(before, loaded("e3"), 12)):
        return None
    time.sleep(1.0)
    return wid, window_origin(wid), divider_x(before)


def divider_x(before, shown=("e1", "e3")):
    """The divider's centre, from the last arrange of the pair `shown`."""
    arr = [a for a in arranges(events(latest_log(before))) if a["shown"] == list(shown) and isinstance(a["left"], list)]
    return arr[-1]["left"][0] + arr[-1]["left"][2] + DIVIDER_WIDTH // 2 if arr else None


def divider_buttons():
    """T11 review: only button 1 drags the divider. On the divider:
    (1) button 3 alone, pressed and moved: the split must not move;
    (2) button 1 pressed and moved 40 px (a real drag, which may move the
    split there), then button 3 pressed, button 1 released, and moved with
    button 3 held, then with nothing held: the split must stay where it was
    when button 1 was released. Control (3): button 1 alone, pressed and
    moved, moves it, and it stays when moved on with no button."""
    reset_server_log()
    data = WORK / f"divider-buttons-{time.time_ns()}"
    write_rows(data, [("e2", ("e1", "http://localhost:8080/red", "page"), None),
                      ("e4", ("e3", "http://localhost:8080/blue", "page"), None)])
    before = set(WORK.glob("events-*.log"))
    seen = {}
    y = 400

    def drive():
        got = divider_start(before)
        if not got or not got[1] or not got[2]:
            return
        wid, o, d = got

        def mv(x):
            xdo("mousemove", str(o[0] + x), str(o[1] + y))
            time.sleep(0.2)

        def btn(*a):
            xdo(*a)
            time.sleep(0.25)
        # 1. Button 3 alone.
        mv(d)
        seen["b3"] = time.time()
        btn("mousedown", "3")
        for x in (d - 40, d - 80, d - 120):
            mv(x)
        btn("mouseup", "3")
        mv(d - 140)
        time.sleep(0.5)
        seen["b3-end"] = time.time()
        btn("key", "Escape")
        # 2. Button 1, moved; then 3; then 1 released; moved with 3 held, then with none.
        d = divider_x(before) or d
        mv(d)
        seen["b13"] = time.time()
        btn("mousedown", "1")
        mv(d + 40)
        btn("mousedown", "3")
        btn("mouseup", "1")
        seen["b13-up1"], seen["b13-at"] = time.time(), d + 40
        for x in (d + 40, d + 80, d + 120):
            mv(x)
        btn("mouseup", "3")
        for x in (d + 140, d + 160):
            mv(x)
        time.sleep(0.5)
        seen["b13-end"] = time.time()
        btn("key", "Escape")
        # 3. Control: button 1 alone.
        d = divider_x(before) or d
        mv(d)
        seen["b1"] = time.time()
        btn("mousedown", "1")
        for x in (d + 40, d + 80, d + 100):
            mv(x)
        btn("mouseup", "1")
        time.sleep(0.6)
        seen["b1-end"], seen["b1-to"] = time.time(), d + 100
        mv(d + 200)  # moved on with no button: the split stays
        time.sleep(0.5)
        seen["end"] = time.time()

    log = run_browser(None, ms=16000, data_dir=data, during=drive, extra=script(
        (300, "pane", {"type": "pair", "page": "e3", "row": "e2", "side": "right"}),
        (600, "pane", {"type": "select", "row": "e2"})))
    ev = events(log)
    start = (WIN_W - DIVIDER_WIDTH) // 2

    def last(t):
        w = pair_widths(ev, 0, t)
        return w[-1] if w else None
    check("divider buttons: control: all three presses were made", all(k in seen for k in ("b3-end", "b13-end", "end")),
          sorted(seen))
    w3 = pair_widths(ev, seen.get("b3"), seen.get("b13"))
    check("divider buttons: button 3 alone, pressed on the divider and moved, doesn't move the split",
          seen.get("b3") is not None and last(seen["b3"]) == start and set(w3) <= {start}, sorted(set(w3)))
    held = seen.get("b13-at", 0) - DIVIDER_WIDTH // 2
    w13 = pair_widths(ev, seen.get("b13-up1"), seen.get("b1"))
    check("divider buttons: control: button 1 pressed and moved 40 px moved the split there",
          seen.get("b13-up1") is not None and last(seen["b13-up1"]) == held, (last(seen.get("b13-up1")), held))
    check("divider buttons: after button 3 is pressed and button 1 released, moving doesn't move the split",
          seen.get("b13-up1") is not None and set(w13) <= {held} and last(seen.get("b1")) == held,
          (sorted(set(w13)), held))
    w1 = pair_widths(ev, seen.get("b1"), seen.get("b1-end"))
    want = seen.get("b1-to", 0) - DIVIDER_WIDTH // 2
    check("divider buttons: control: button 1 alone moves the split, to where it was released",
          w1 and w1[-1] == want and len(set(w1)) >= 2, (sorted(set(w1)), want))
    after = pair_widths(ev, seen.get("b1-end"), None)
    check("divider buttons: control: after button 1 is released, moving on leaves the split",
          seen.get("end") is not None and set(after) <= {want} and last(seen["end"]) == want, sorted(set(after)))


def divider_repair():
    """T11 review, D39: a pair formed again in the selected row starts at
    50/50. Row e2 (red e1 | blue e3) is selected and the split dragged to x
    800; unpairing e2 and pairing e3 back into it, on the right, must show
    50/50. Dragged again (to x 900), then unpaired and paired with the sides swapped
    (e3 on the left), it must show 50/50 again. Controls: each drag took
    effect, and the unpair showed e1 alone."""
    reset_server_log()
    data = WORK / f"divider-repair-{time.time_ns()}"
    write_rows(data, [("e2", ("e1", "http://localhost:8080/red", "page"), None),
                      ("e4", ("e3", "http://localhost:8080/blue", "page"), None)])
    before = set(WORK.glob("events-*.log"))
    seen = {"moves": [], "drags": []}
    y = 400
    half = (WIN_W - DIVIDER_WIDTH) // 2

    def drive():
        got = divider_start(before)
        if not got or not got[1] or not got[2]:
            return
        wid, seen["origin"], d = got
        seen["drags"].append(pointer_drag(list(range(d, 801, 40)) + [800], y, seen))
        pairs = lambda e: e["event"] == "pane-message" and e["detail"]["message"].startswith("Pair")  # noqa: E731
        # The second pair (the first is the script's at 300 ms), then drag again.
        end = time.time() + 12
        while time.time() < end and len([e for e in events(latest_log(before)) if pairs(e)]) < 2:
            time.sleep(0.05)
        time.sleep(1.0)
        d = divider_x(before)
        if d:
            seen["drags"].append(pointer_drag(list(range(d, 901, 40)) + [900], y, seen))

    log = run_browser(None, ms=17000, data_dir=data, during=drive, extra=script(
        (300, "pane", {"type": "pair", "page": "e3", "row": "e2", "side": "right"}),
        (600, "pane", {"type": "select", "row": "e2"}),
        (8000, "pane", {"type": "unpair", "row": "e2"}),
        (9000, "pane", {"type": "pair", "page": "e3", "row": "e2", "side": "right"}),
        (14000, "pane", {"type": "unpair", "row": "e2"}),
        (15000, "pane", {"type": "pair", "page": "e3", "row": "e2", "side": "left"})))
    ev = events(log)
    unpairs = [e["t"] for e in ev if is_pane_msg("Unpair")(e)]
    pairs = [e["t"] for e in ev if is_pane_msg("Pair")(e)]
    ok = len(unpairs) == 2 and len(pairs) == 3 and len(seen["drags"]) == 2 \
        and seen["drags"][0][1] < unpairs[0] < pairs[1] < seen["drags"][1][0] < seen["drags"][1][1] < unpairs[1] < pairs[2]
    check("divider re-pair: control: drag, unpair, pair, drag, unpair, pair (swapped) happened in that order", ok,
          (seen["drags"], unpairs, pairs))
    if not ok:
        return
    check("divider re-pair: control: the first drag moved the split (left 797)",
          pair_widths(ev, 0, unpairs[0])[-1:] == [797], pair_widths(ev, 0, unpairs[0])[-3:])
    single = [e["detail"]["shown"] for e in ev if e["event"] == "arrange" and unpairs[0] <= e["t"] < pairs[1]]
    check("divider re-pair: control: unpairing showed e1 alone in the selected row", single[-1:] == [["e1"]], single)
    again = pair_widths(ev, pairs[1], seen["drags"][1][0])
    check("divider re-pair: the pair formed again in the selected row starts at 50/50",
          again[:1] == [half], again[:3])
    w2 = pair_widths(ev, seen["drags"][1][0], unpairs[1])
    check("divider re-pair: control: the second drag moved the split (to left 897)", w2[-1:] == [897], w2[-3:])
    swapped = pair_widths(ev, pairs[2], None, shown=("e3", "e1"))
    check("divider re-pair: formed again with the sides swapped (e3 | e1), it starts at 50/50",
          swapped[:1] == [half], swapped[:3])


def scenario_relaunch_rows():
    """T12, D44, D54: rows, sides and order survive a relaunch, and the
    relaunch shows the empty view. Run 1 pairs e3 into e2 on the LEFT and e7
    into e6 on the right, moves e6 to the top, selects both rows (so every
    page runs, the terminal e5 too) and quits. Run 2 launches on that file:
    the pane is told the same rows, sides and order, nothing is selected,
    nothing runs (no view, no request, no shell), and the file is not
    rewritten. Run 3, the control: selecting e6 shows e5 on the left and e7
    on the right. Already covered elsewhere: single rows and their order
    (pane-navigator), nothing running at launch with a page and a terminal
    saved (empty-launch)."""
    reset_server_log()
    data = WORK / f"relaunch-rows-{time.time_ns()}"
    pid1, pid2 = WORK / f"rr-pid1-{time.time_ns()}", WORK / f"rr-pid2-{time.time_ns()}"
    write_rows(data, [("e2", ("e1", "http://localhost:8080/t12-a", "page"), None),
                      ("e4", ("e3", "http://localhost:8080/t12-b", "page"), None),
                      ("e6", ("e5", "", "terminal"), None),
                      ("e8", ("e7", "http://localhost:8080/t12-c", "page"), None)])
    log = run_browser(None, ms=5500, data_dir=data, extra={
        "UB_TEST_SHELL": f"/bin/sh {SHELL_END} {pid1} 30 status 0",
        **script((300, "pane", {"type": "pair", "page": "e3", "row": "e2", "side": "left"}),
                 (600, "pane", {"type": "pair", "page": "e7", "row": "e6", "side": "right"}),
                 (900, "pane", {"type": "move", "row": "e6", "to": 0}),
                 (1200, "pane", {"type": "select", "row": "e6"}),
                 (2700, "pane", {"type": "select", "row": "e2"}))})
    ev1 = events(log)
    want = [("e6", ["e5", "e7"]), ("e2", ["e3", "e1"])]
    nav1 = read_nav(data)
    f = data / "navigator.toml"
    text1, stat1 = (f.read_text(), file_stat(f)) if f.exists() else ("", None)
    p1 = [e["detail"] for e in ev1 if e["event"] == "pane"]
    a1 = arranges(ev1)
    check("relaunch rows: control: run 1 saved the pairs, sides and order (e6: e5 | e7, then e2: e3 | e1)",
          nav_shape(nav1) == want, nav_shape(nav1))
    check("relaunch rows: control: at the end of run 1, e2 was selected and all four pages ran",
          a1 and a1[-1]["selected"] == "e2" and sorted(a1[-1]["running"]) == ["e1", "e3", "e5", "e7"], a1[-1:])
    check("relaunch rows: control: run 1's shell started", pid1.exists(), pid1)

    def titled(detail):
        return [(r.get("id"), (r.get("left") or {}).get("id"), (r.get("left") or {}).get("title"),
                 (r.get("right") or {}).get("id"), (r.get("right") or {}).get("title")) for r in detail.get("rows", [])]
    reset_server_log()
    log = run_browser(None, ms=4000, data_dir=data, extra={"UB_TEST_SHELL": f"/bin/sh {SHELL_END} {pid2} 30 status 0"})
    ev2 = events(log)
    p2 = [e["detail"] for e in ev2 if e["event"] == "pane"]
    a2 = arranges(ev2)
    check("after a relaunch, the pane is told the same rows, sides and order (and titles)",
          p1 and p2 and titled(p2[0]) == titled(p1[-1]) and pane_shape(p2[0]) == [("e6", "e5", "e7"), ("e2", "e3", "e1")],
          (titled(p1[-1]) if p1 else None, titled(p2[0]) if p2 else None))
    check("after a relaunch, no row is selected (the selection isn't saved)",
          p2 and all(not r.get("selected") for r in p2[0].get("rows", [])) and a2 and all(a["selected"] is None for a in a2),
          (p2[:1], a2[:1]))
    check("after a relaunch, nothing is shown or running", a2 and all(a["shown"] == [] and a["running"] == [] for a in a2),
          a2[:1])
    check("after a relaunch, no view is built, no page is asked for, no shell starts",
          not any(e["event"] == "entry-opened" for e in ev2) and server_log() == [] and not pid2.exists(),
          ([e["detail"] for e in ev2 if e["event"] == "entry-opened"], paths(), pid2.exists()))
    check("the relaunch doesn't rewrite navigator.toml", stat1 and file_stat(f) == stat1 and f.read_text() == text1,
          (stat1, file_stat(f)))
    # Control: the sides are the sides on screen.
    log = run_browser(None, ms=4000, data_dir=data, extra={
        "UB_TEST_SHELL": f"/bin/sh {SHELL_END} {pid2} 30 status 0", **script((800, "pane", {"type": "select", "row": "e6"}))})
    a3 = arranges(events(log))
    check("relaunch rows: control: selecting e6 after a relaunch shows e5 on the left and e7 on the right",
          any(a["shown"] == ["e5", "e7"] and isinstance(a["left"], list) and isinstance(a["right"], list)
              and a["left"][0] < a["right"][0] for a in a3), a3[-1:])


def scenario_close_last():
    """T12, D41, D54: closing the last page shows the empty view. A pair of
    two web pages is selected; closing its right page leaves the left one
    shown (the control: closing isn't clearing); closing that one, the last
    page there is, shows the empty view: nothing selected, shown or
    running, no rows in the pane or the file, and the bar shows no address.
    Already covered elsewhere: the only terminal closed (pane-navigator),
    a terminal's shell ending (shell-end, address-after-last-terminal), and
    the selected row's last page closed with other rows left (terminal's
    exit-or-close runs)."""
    reset_server_log()
    data = WORK / f"close-last-{time.time_ns()}"
    write_rows(data, [("e2", ("e1", "http://localhost:8080/t12-x", "page"), None),
                      ("e4", ("e3", "http://localhost:8080/t12-y", "page"), None)])
    log = run_browser(None, ms=6500, data_dir=data, extra=script(
        (300, "pane", {"type": "pair", "page": "e3", "row": "e2", "side": "right"}),
        (600, "pane", {"type": "select", "row": "e2"}),
        (3000, "pane", {"type": "close", "page": "e3"}),
        (4500, "pane", {"type": "close", "page": "e1"})))
    ev = events(log)
    closes = [e["t"] for e in ev if is_pane_msg("Close")(e)]
    t1, t2 = (closes + [None, None])[:2]
    mid = [a for t, a in [(e["t"], e["detail"]) for e in ev if e["event"] == "arrange"] if t1 and t2 and t1 <= t < t2]
    end = [a for t, a in [(e["t"], e["detail"]) for e in ev if e["event"] == "arrange"] if t2 and t >= t2]
    check("close last: control: both pages loaded in the pair", any(a["shown"] == ["e1", "e3"] for a in arranges(ev))
          and "/t12-x" in paths() and "/t12-y" in paths(), paths())
    check("close last: control: closing the right page leaves the left one shown, running",
          mid and mid[-1]["selected"] == "e2" and mid[-1]["shown"] == ["e1"] and mid[-1]["running"] == ["e1"], mid[-1:])
    check("closing the last page shows the empty view (nothing selected, shown or running)",
          end and end[-1]["selected"] is None and end[-1]["shown"] == [] and end[-1]["running"] == []
          and end[-1]["focus"] is None, end[-1:])
    stopped = [e["detail"]["entry"] for e in ev if e["event"] == "entry-stopped"]
    check("closing the last page stops both views", stopped == ["e3", "e1"], stopped)
    pane = last_pane(ev, t2)
    check("closing the last page leaves the pane no rows", pane is not None and pane.get("rows") == [], pane)
    addr = addresses_between(ev, t2)
    check("closing the last page leaves the bar with no address", addr and addr[-1]["url"] == "", addr[-1:])
    check("closing the last page leaves no rows in the file", nav_shape(read_nav(data)) == [], read_nav(data))


def store_reports():
    """The /store-check reports the server got: [{at, ls, idb, cache}]."""
    from urllib.parse import parse_qs, urlsplit
    return [{k: v[0] for k, v in parse_qs(urlsplit(e["path"]).query, keep_blank_values=True).items()}
            for e in server_log() if e["path"].startswith("/report/store?")]


def scenario_relaunch_stores():
    """T12, D46: nothing a page stored survives a relaunch, read by the page
    itself. Page e1 stores a value in localStorage, IndexedDB and the Cache
    API, then reads them back in the same page (the control: the stores
    work in this run). Page e3, on the same site, finds nothing (each page
    has its own store). After a relaunch, page e1 finds nothing. Already
    covered elsewhere: cookies across a restart, no site data in the data
    folder and nothing written outside it (page-stores)."""
    reset_server_log()
    data = WORK / f"relaunch-stores-{time.time_ns()}"
    write_rows(data, [("e2", ("e1", "http://localhost:8080/store-set", "page"), None),
                      ("e4", ("e3", "http://localhost:8080/store-check?other", "page"), None)])
    run_browser(None, ms=5500, data_dir=data, extra=script(
        (300, "pane", {"type": "select", "row": "e2"}), (3000, "pane", {"type": "select", "row": "e4"})))
    reps = {r.get("at"): r for r in store_reports()}
    same, other = reps.get("same"), reps.get("other")
    check("relaunch stores: control: the page reads back its localStorage and IndexedDB values in the same run",
          same and same.get("ls") == "v-ls" and same.get("idb") == "v-idb", same)
    cache_works = bool(same) and same.get("cache") == "v-cache"
    print(f"     (reported) the Cache API in a page, same run: {same and same.get('cache')!r}")
    check("relaunch stores: another page on the same site finds none of them",
          other and other.get("ls") == "" and other.get("idb") == "" and other.get("cache") in ("", "unavailable"), other)
    nav = read_nav(data)
    check("relaunch stores: control: the first run saved both rows", nav_shape(nav) == [("e2", ["e1"]), ("e4", ["e3"])], nav)
    write_rows(data, [("e2", ("e1", "http://localhost:8080/store-check?after-restart", "page"), None),
                      ("e4", ("e3", "http://localhost:8080/store-check?other", "page"), None)])
    reset_server_log()
    run_browser(None, ms=4000, data_dir=data, extra=script((300, "pane", {"type": "select", "row": "e2"})))
    after = {r.get("at"): r for r in store_reports()}.get("after-restart")
    check("relaunch stores: control: after the relaunch the page loaded and reported", after is not None, store_reports())
    check("after a relaunch, the page's localStorage is empty", after and after.get("ls") == "", after)
    check("after a relaunch, the page's IndexedDB is empty", after and after.get("idb") == "", after)
    if cache_works:
        check("after a relaunch, the page's Cache API store is empty", after and after.get("cache") in ("", "unavailable"), after)
    check("relaunch stores: the data folder holds no site data (only navigator.toml)",
          data_listing(data) == ["navigator.toml"], data_listing(data))


# ------------------------------------------------------------- Simplify T7

def tree(d):
    """Every file and folder under `d`, relative to it, with each file's
    text: what a launch must leave alone, observed from outside."""
    out = {}
    for f in sorted(d.rglob("*")):
        rel = str(f.relative_to(d))
        if f.is_symlink():
            out[rel] = ("link", os.readlink(f))
        elif f.is_dir():
            out[rel] = ("dir",)
        else:
            out[rel] = ("file", f.read_bytes())
    return out


def plant_site_data(data):
    """A `site-data` folder as an M2 build left it: cookies and other
    WebKit stores, in nested folders, one file read-only."""
    sd = data / "site-data"
    (sd / "localstorage").mkdir(parents=True)
    (sd / "databases" / "indexeddb" / "v1").mkdir(parents=True)
    (sd / "cookies.sqlite").write_bytes(b"SQLite format 3\0" + b"tracking=1" * 50)
    (sd / "localstorage" / "https_public.test_8443.localstorage").write_text("x")
    (sd / "databases" / "indexeddb" / "v1" / "store").write_text("y")
    ro = sd / "hsts-storage.sqlite"
    ro.write_text("z")
    ro.chmod(0o444)
    return sd


def scenario_old_site_data():
    """D65: at launch, a `site-data` folder left in the data folder by M2
    builds is deleted, and nothing else is touched: navigator.toml, the
    compiled content rules, other files and folders (some with similar
    names), and anything outside the data folder a link inside it points
    to. A launch without the folder works as before."""
    data = WORK / f"old-site-data-{time.time_ns()}"
    write_rows(data, [("e2", ("e1", "http://localhost:8080/first-page", "page"), None),
                      ("e4", ("e3", "", "terminal"), None)])
    # A first launch with no site-data folder: it works as before, and makes
    # the compiled content rules, which the second launch must leave alone.
    log = run_browser(None, ms=3000, data_dir=data, extra={"UB_TEST_SHELL": BASH})
    ev = events(log)
    panes = [e["detail"] for e in ev if e["event"] == "pane"]
    check("old site data: a launch without the folder runs to its exit", any(e["event"] == "exit" for e in ev), [])
    check("old site data: a launch without the folder loads the saved rows, with no notice",
          panes and [r.get("id") for r in panes[-1].get("rows", [])] == ["e2", "e4"]
          and not panes[0].get("notice"), panes[:1])
    check("old site data: a launch without the folder makes none", not (data / "site-data").exists(),
          sorted(p.name for p in data.iterdir()))
    check("old site data: control: the first launch made the content rules", (data / "content-rules").is_dir(),
          sorted(p.name for p in data.iterdir()))

    # The second launch, with the old folder planted beside other things.
    sd = plant_site_data(data)
    (data / "site-data-notes.txt").write_text("keep")
    (data / "site-data.bak").mkdir()
    (data / "site-data.bak" / "cookies.sqlite").write_text("keep")
    (data / "other").mkdir()
    (data / "other" / "site-data").mkdir()
    (data / "other" / "site-data" / "keep").write_text("keep")
    outside = WORK / f"outside-{time.time_ns()}"
    outside.mkdir()
    (outside / "precious").write_text("keep")
    (data / "linked").symlink_to(outside)
    keep = {k: v for k, v in tree(data).items() if not (k == "site-data" or k.startswith("site-data/"))}
    outside_before = tree(outside)
    nav_stat = file_stat(data / "navigator.toml")
    check("old site data: control: the planted folder holds files", len(list(sd.rglob("*"))) >= 6, list(sd.rglob("*")))
    log = run_browser(None, ms=3000, data_dir=data, extra={"UB_TEST_SHELL": BASH})
    ev = events(log)
    panes = [e["detail"] for e in ev if e["event"] == "pane"]
    check("old site data: control: the launch runs to its exit and loads the saved rows",
          any(e["event"] == "exit" for e in ev)
          and panes and [r.get("id") for r in panes[-1].get("rows", [])] == ["e2", "e4"], panes[-1:])
    check("the old site-data folder is deleted at launch (D65)", not os.path.lexists(sd),
          sorted(str(p.relative_to(data)) for p in data.rglob("*")))
    after = tree(data)
    check("deleting the old site-data folder touches nothing else in the data folder", after == keep,
          sorted(set(after) ^ set(keep)) or [k for k in keep if after.get(k) != keep[k]])
    check("navigator.toml is not rewritten by the launch", file_stat(data / "navigator.toml") == nav_stat,
          (nav_stat, file_stat(data / "navigator.toml")))
    check("what a link in the data folder points to is not touched", tree(outside) == outside_before, tree(outside))

    # The link case on its own: `site-data` is a link to a folder outside.
    # Whatever is done with the link, the folder it points to is kept.
    data2 = WORK / f"old-site-data-link-{time.time_ns()}"
    data2.mkdir()
    target = WORK / f"link-target-{time.time_ns()}"
    target.mkdir()
    (target / "precious").write_text("keep")
    (data2 / "site-data").symlink_to(target)
    log = run_browser(None, ms=2500, data_dir=data2, extra={"UB_TEST_SHELL": BASH})
    check("old site data: control: the launch with a linked site-data runs to its exit",
          any(e["event"] == "exit" for e in events(log)), [])
    check("a site-data link's target outside the data folder is kept",
          (target / "precious").exists() and (target / "precious").read_text() == "keep", tree(target))


def scenario_out_of_range_ids():
    """B12, D31: a navigator.toml holding an id the browser can't continue
    from (the last nine-digit id, whose next is invalid, or one with too
    many digits) is set aside, kept beside the new one, and the browser
    starts with the empty navigator and says so; at the next launch it says
    nothing. Control: a file just below the edge loads."""
    def launch(data):
        log = run_browser(None, ms=3000, data_dir=data, extra={"UB_TEST_SHELL": BASH})
        ev = events(log)
        return ev, [e["detail"] for e in ev if e["event"] == "pane"]

    # Control: the highest id e999999997 loads; no file is set aside.
    data = WORK / f"ids-ok-{time.time_ns()}"
    write_rows(data, [("e2", ("e999999997", "", "terminal"), None)])
    ev, panes = launch(data)
    check("out-of-range ids: control: a file whose highest id is e999999997 loads",
          panes and [r.get("id") for r in panes[-1].get("rows", [])] == ["e2"] and not panes[0].get("notice")
          and not list(data.glob("navigator.toml.damaged-*")), panes[:1])

    for label, rows in [
        ("the last nine-digit id, as a page's", [("e2", ("e999999999", "", "terminal"), None)]),
        ("the last nine-digit id, as a row's", [("e999999999", ("e1", "", "terminal"), None)]),
        ("the last nine-digit id, as a right page's", [("e2", ("e1", "", "terminal"), ("e999999999", "", "page"))]),
        ("an id of too many digits", [("e2", ("e9999999999", "", "terminal"), None)]),
    ]:
        data = WORK / f"ids-{time.time_ns()}"
        write_rows(data, rows)
        text = (data / "navigator.toml").read_text()
        ev, panes = launch(data)
        kept = list(data.glob("navigator.toml.damaged-*"))
        arr = arranges(ev)
        check(f"a file holding {label} is set aside, kept unchanged",
              len(kept) == 1 and kept[0].read_text() == text, kept)
        check(f"after a file holding {label} the browser starts empty and says so",
              panes and "couldn't be read" in panes[0].get("notice", "") and panes[0].get("rows") == []
              and arr and all(a["selected"] is None for a in arr), (panes[:1], arr[:1]))
        check(f"a file holding {label}: the damage is logged once",
              sum(e["event"] == "navigator-damaged" for e in ev) == 1, [e for e in ev if e["event"] == "navigator-damaged"])
        # Said once: the next launch has nothing to say, and sets nothing aside.
        ev2, panes2 = launch(data)
        check(f"a file holding {label}: the next launch says nothing and keeps the one file aside",
              panes2 and not panes2[0].get("notice") and len(list(data.glob("navigator.toml.damaged-*"))) == 1
              and not any(e["event"] == "navigator-damaged" for e in ev2), (panes2[:1], list(data.glob("*"))))


# ------------------------------------------------------------- Simplify T6

def ocr(png):
    """The text tesseract reads in a screenshot, lower-cased ('' if none).
    The shot is enlarged three times first: at its own size tesseract
    misreads the bar's small, partly dimmed text."""
    big = WORK / f"ocr-{time.time_ns()}.png"
    subprocess.run(["convert", str(png), "-resize", "300%", str(big)], capture_output=True)
    r = subprocess.run(["tesseract", str(big), "-", "--psm", "11"], capture_output=True, text=True)
    return r.stdout.lower()


X_ENV = {"DISPLAY": DISPLAY, "PATH": "/usr/bin:/bin"}


def x_state(wid):
    """The window's geometry and _NET_WM_STATE, as the X server has them."""
    geo = xdo("getwindowgeometry", "--shell", str(wid)) if wid else ""
    st = subprocess.run(["xprop", "-id", str(wid), "_NET_WM_STATE"], env=X_ENV, capture_output=True, text=True).stdout if wid else ""
    return {"geometry": " ".join(geo.split()), "state": st.strip()}


def top_windows():
    """The top-level windows the X server shows now, as {id: (x, y, width,
    height)}: the root's viewable children (there is no window manager
    here, so no frames between)."""
    out = subprocess.run(["xwininfo", "-root", "-children"], env=X_ENV, capture_output=True, text=True).stdout
    wins = {}
    for wid in re.findall(r"^\s+(0x[0-9a-f]+) ", out, re.M):
        info = subprocess.run(["xwininfo", "-id", wid], env=X_ENV, capture_output=True, text=True).stdout
        if "Map State: IsViewable" in info:
            wins[int(wid, 16)] = tuple(int(re.search(rf"{k}:\s+(-?\d+)", info).group(1)) for k in
                                       ("Absolute upper-left X", "Absolute upper-left Y", "Width", "Height"))
    return wins


def screen_rect():
    info = subprocess.run(["xwininfo", "-root"], env=X_ENV, capture_output=True, text=True).stdout
    return (0, 0, *(int(re.search(rf"{k}:\s+(\d+)", info).group(1)) for k in ("Width", "Height")))


def full_screen_x(wid, rect):
    """Whether the X server has the window full screen: its _NET_WM_STATE
    says so, or it covers the screen. With no window manager, GTK writes
    _NET_WM_STATE_FULLSCREEN itself for a window made full screen before it
    is shown, and nothing resizes it; a window already shown that asks
    changes neither (a WebKitGTK probe for Simplify T6 showed that)."""
    return "_NET_WM_STATE_FULLSCREEN" in x_state(wid)["state"] or rect == screen_rect()


def the_new_window(wins, main):
    """The one top-level window in `wins` besides the main one, as (id,
    rect), or None if there is none or more than one."""
    new = [(w, g) for w, g in wins.items() if w != main]
    return new[0] if len(new) == 1 else None


def focus_window(win):
    """Gives a window the keyboard and the pointer, as a window manager
    gives them to a new full-screen window. There is none here."""
    wid, (x, y, w, h) = win
    xdo("mousemove", str(x + w // 2), str(y + h // 2))
    xdo("windowfocus", str(wid))
    time.sleep(0.3)


def window_shot(wid, name):
    """A screenshot of one window as the display shows it, saved as an artifact."""
    ART.mkdir(parents=True, exist_ok=True)
    shot = ART / f"{name}.png"
    subprocess.run(["import", "-window", str(wid), str(shot)], env=X_ENV, capture_output=True)
    return shot


def shot_difference(a, b):
    """The share of pixels that differ by more than 10% between two shots
    (1.0 if they can't be compared, as when their sizes differ)."""
    r = subprocess.run(["compare", "-metric", "AE", "-fuzz", "10%", str(a), str(b), "null:"],
                       env=X_ENV, capture_output=True, text=True)
    size = subprocess.run(["identify", "-format", "%w %h", str(a)], env=X_ENV, capture_output=True, text=True).stdout.split()
    try:
        return float(r.stderr.split()[0]) / (int(size[0]) * int(size[1]))
    except (ValueError, IndexError):
        return 1.0


SAME_SHOT = 0.005   # at most this share of pixels may differ for "looks as before"


def fs_reports(a=None, b=None):
    """The /fullscreen-keys page's reports between times a and b: (t, path)."""
    return [(e["t"], e["path"]) for e in server_log() if e["path"].startswith("/report/fs-")
            and (a is None or e["t"] >= a) and (b is None or e["t"] < b)]


def fs_states(reps):
    """The page's full-screen states reported, as (t, in, width, height)."""
    from urllib.parse import parse_qs, urlsplit
    out = []
    for t, p in reps:
        if p.startswith("/report/fs-state"):
            q = parse_qs(urlsplit(p).query)
            out.append((t, q["in"][0] == "1", int(q["w"][0]), int(q["h"][0])))
    return out


def fullscreen_run(mode):
    """Loads /fullscreen-keys?mode=<mode> as the only page and clicks it to
    ask for full screen. Then it leaves: by Esc (`plain`, after first
    leaving by a bare `f` and clicking to enter again; `keep`, where the
    page tries to keep full screen) or by the page's own
    document.exitFullscreen() (`exit`). Then (not `keep`) the page is
    clicked where it was. `screen` is `plain` without the `f`, with the
    main window first resized so that the page's place in it is the
    screen's size. Observes the X server's top-level windows, the
    main window's geometry, state and pixels, the display (OCR) and the
    page's reports, before, during and after."""
    seen = {}

    def drive():
        wid = window_id()
        if not wid:
            return
        main = seen["main"] = int(wid)
        time.sleep(3.0)
        if mode == "screen":
            # The window resized so that the page's place is the screen's size.
            vw, vh = fs_states(fs_reports())[-1][2:]
            g = top_windows()[main]
            sw, sh = screen_rect()[2:]
            xdo("windowsize", wid, str(g[2] + sw - vw), str(g[3] + sh - vh))
            time.sleep(2.0)
        xdo("mousemove", "--window", wid, "600", "400")
        time.sleep(0.3)
        seen["wins_before"] = top_windows()
        seen["x_before"] = x_state(wid)
        seen["shot_before"] = window_shot(wid, f"fs-{mode}-before")
        seen["ocr_before"] = ocr(seen["shot_before"])
        seen["t_click"] = time.time()
        xdo("click", "1")
        time.sleep(2.0)
        seen["wins_during"] = top_windows()
        seen["x_during"] = x_state(wid)
        fs = seen["fs"] = the_new_window(seen["wins_during"], main)
        if fs:
            seen["fs_full"], seen["fs_state"] = full_screen_x(*fs), x_state(fs[0])
            seen["ocr_fs"] = ocr(window_shot(fs[0], f"fs-{mode}-window"))
            focus_window(fs)
        seen["ocr_during"] = root_ocr(f"fs-{mode}-during")
        seen["t_shot"] = time.time()
        if mode == "plain":
            seen["t_f"] = time.time()
            xdo("key", "f")
            time.sleep(2.0)
            seen["wins_after_f"] = top_windows()
            xdo("mousemove", "--window", wid, "600", "400")
            time.sleep(0.5)
            seen["shot_after_f"] = window_shot(wid, "fs-plain-after-f")
            seen["ocr_after_f"] = ocr(seen["shot_after_f"])
            seen["t_again"] = time.time()
            xdo("click", "1")
            time.sleep(2.0)
            seen["wins_again"] = top_windows()
            again = the_new_window(seen["wins_again"], main)
            if again:
                focus_window(again)
        seen["t_leave"] = time.time()
        if mode == "exit":
            end = time.time() + 12
            while time.time() < end and not any(p == "/report/fs-exit" for _, p in fs_reports()):
                time.sleep(0.1)
            seen["t_leave"] = next((t for t, p in fs_reports() if p == "/report/fs-exit"), time.time())
        else:
            xdo("key", "Escape")
        time.sleep(3.0)
        seen["wins_after"] = top_windows()
        seen["x_after"] = x_state(wid)
        xdo("mousemove", "--window", wid, "600", "400")
        time.sleep(0.5)
        seen["shot_after"] = window_shot(wid, f"fs-{mode}-after")
        seen["ocr_after"] = ocr(seen["shot_after"])
        seen["t_click_after"] = time.time()
        if mode != "keep":
            xdo("click", "1")
            time.sleep(1.5)
        seen["t_end"] = time.time()

    reset_server_log()
    run_browser(f"https://public.test:8443/fullscreen-keys?mode={mode}", ms=34000, during=drive)
    seen["reports"] = fs_reports()
    return seen


def scenario_fullscreen():
    """D66 (and D20): a page may go full screen, asked on a click. It then
    moves into a new top-level window holding only it, full screen; the
    main window is left as it was. Leaving is WebKit's: Esc, even when the
    page cancels the key and asks again, or the page's own
    exitFullscreen(), and on Linux a bare `f` too, as WebKitGTK does
    (webkitWebViewBaseKeyPressEvent leaves on Esc, f and F before the page
    sees the key); macOS follows its own engine. The page then returns to
    its place in the main window, the same page, still working, also when
    its place there is the screen's size (`screen`; `plain` is its
    control). Nothing of ours is shown in full screen: no notice, no exit
    button, no bar.

    Observed from outside under Xvfb, which has no window manager: the X
    server's top-level windows, their geometry and _NET_WM_STATE (see
    `full_screen_x`), screenshots of each window (OCR and pixels), and the
    page's own reports (document.fullscreenElement, its viewport, the keys
    and clicks it sees, its load). The harness gives the full-screen
    window the keyboard, as a window manager would."""
    for mode in ["plain", "screen", "keep", "exit"]:
        r = fullscreen_run(mode)
        reps = r["reports"]
        t_click, t_leave = r.get("t_click"), r.get("t_leave")
        if r.get("t_end") is None:
            check(f"full screen ({mode}): control: the run reached its end", False, {k: r.get(k) for k in ("main", "t_click", "t_leave")})
            continue
        main, fs = r["main"], r["fs"]
        states = fs_states(reps)
        before = [s for s in states if s[0] < t_click]
        during = [s for s in states if t_click <= s[0] < r.get("t_f", t_leave)]
        after = [s for s in states if t_leave <= s[0] < r["t_click_after"]]
        print(f"     full screen ({mode}): reports {[p for _, p in reps]}")
        print(f"     full screen ({mode}): windows before {r['wins_before']}, during {r['wins_during']}, after {r['wins_after']}")
        print(f"     full screen ({mode}): main X before {r['x_before']}, during {r['x_during']}, after {r['x_after']}")
        check(f"full screen ({mode}): control: the page loaded, not in full screen",
              before and not before[-1][1], before)
        if mode == "screen":
            size = [tuple(int(v) for v in re.findall(r"\d+", p)) for t, p in reps
                    if p.startswith("/report/fs-resize") and t < t_click]
            check("full screen (screen): control: before the click the page's place is the screen's size",
                  size and size[-1] == screen_rect()[2:], (size[-1:], r["wins_before"]))
        check(f"full screen ({mode}): control: before the click the X server shows one top-level window, "
              f"the browser's, not full screen",
              list(r["wins_before"]) == [main] and "FULLSCREEN" not in r["x_before"]["state"], (r["wins_before"], r["x_before"]))
        # Control: OCR reads the page's large word and the bar's small text
        # (the address), so short text of ours would be read; and nothing
        # on the display says "esc" before full screen.
        check(f"full screen ({mode}): control: OCR reads the page's word and the address in the main window, and no 'esc'",
              "page" in r["ocr_before"] and "public.test" in r["ocr_before"] and "esc" not in r["ocr_before"],
              r["ocr_before"][:200])
        entered = any(s[1] for s in during)
        check(f"full screen ({mode}): a page may go full screen, asked on a click",
              entered and any(p == "/report/fs-granted" for t, p in reps if t_click <= t < t_leave),
              [p for t, p in reps if t >= t_click][:6])
        check(f"full screen ({mode}): the page goes full screen in a second top-level window, full screen",
              fs and r.get("fs_full"), (r["wins_during"], r.get("fs_state")))
        big = [s for s in during if s[1]]
        check(f"full screen ({mode}): the full-screen window holds the page alone: its word is read there, "
              f"and its viewport is the window's size",
              fs and "page" in r["ocr_fs"] and big and (big[-1][2], big[-1][3]) == fs[1][2:],
              (fs, big[-1:], r.get("ocr_fs", "")[:200]))
        check(f"full screen ({mode}): while the page is full screen, the main window is still shown, "
              f"its geometry and state unchanged",
              main in r["wins_before"] and r["wins_during"].get(main) == r["wins_before"][main]
              and r["x_during"] == r["x_before"],
              (r["wins_during"].get(main), r["x_during"]))
        # The display is read while the page is still full screen (no
        # state out of it before the shot), and the page's word is read in it.
        check(f"full screen ({mode}): nothing of ours is shown in full screen: no bar in its window, "
              f"no notice or exit button on the display",
              fs and "page" in r["ocr_fs"] and "public.test" not in r["ocr_fs"]
              and "page" in r["ocr_during"] and not any(not s[1] for s in during if s[0] < r["t_shot"])
              and "esc" not in r["ocr_during"] and "exit" not in r["ocr_during"], r["ocr_during"][:300])
        if mode == "plain":
            t_f, t_again = r["t_f"], r["t_again"]
            out_f = [s for s in states if t_f <= s[0] < t_again]
            diff_f = shot_difference(r["shot_before"], r["shot_after_f"])
            check("full screen (plain, Linux): a bare f leaves full screen, as Esc does: the page is out of it, "
                  "and its window is gone",
                  entered and out_f and not out_f[-1][1] and list(r["wins_after_f"]) == [main], (out_f, r["wins_after_f"]))
            check(f"full screen (plain, Linux): after f the page is back in its place: the main window looks as before "
                  f"(its word read there, {diff_f:.4f} of pixels differ)",
                  entered and "page" in r["ocr_after_f"] and diff_f <= SAME_SHOT, r["ocr_after_f"][:200])
            again = [s for s in states if t_again <= s[0] < t_leave]
            check("full screen (plain): control: after f, a click there reaches the page and enters full screen "
                  "again, in a second window, before Esc",
                  any(p == "/report/fs-click" for t, p in reps if t_again <= t < t_leave)
                  and any(s[1] for s in again) and the_new_window(r["wins_again"], main), (again, r["wins_again"]))
            entered = entered and any(s[1] for s in again)
        if mode == "exit":
            check("full screen (exit): control: the page called document.exitFullscreen()",
                  any(p == "/report/fs-exit" for _, p in reps), [p for _, p in reps])
        how = "the page's exitFullscreen()" if mode == "exit" else "Esc"
        check(f"full screen ({mode}): {how} leaves full screen: the page is out of it, and its window is gone",
              entered and after and not after[-1][1] and list(r["wins_after"]) == [main], (after, r["wins_after"]))
        check(f"full screen ({mode}): after leaving, the main window's geometry and state are as before",
              main in r["wins_before"] and r["wins_after"].get(main) == r["wins_before"][main]
              and r["x_after"] == r["x_before"], r["x_after"])
        diff = shot_difference(r["shot_before"], r["shot_after"])
        check(f"full screen ({mode}): after leaving, the page is back in its place: the main window looks as before "
              f"(its word read there, {diff:.4f} of pixels differ)",
              entered and "page" in r["ocr_after"] and diff <= SAME_SHOT, r["ocr_after"][:200])
        loads = [p for _, p in reps if p == "/report/fs-load"]
        check(f"full screen ({mode}): it is the same page, not loaded again", len(loads) == 1, loads)
        if mode != "keep":
            check(f"full screen ({mode}): back in the main window the page still works: a click there reaches it",
                  any(p == "/report/fs-click" for t, p in reps if t >= r["t_click_after"]),
                  [p for t, p in reps if t >= r["t_click_after"]])
        else:
            out = next((i for i, s in enumerate(after) if not s[1]), None)
            check("full screen (keep): after Esc the page stays out of full screen (3 s)",
                  entered and out is not None and not any(s[1] for s in after[out:])
                  and not any(p == "/report/fs-granted" for t, p in reps if t >= t_leave), after)
            # Control: the page did try to keep full screen after Esc: it
            # asked again (refused or not), or saw Esc and cancelled it.
            tried = [p for t, p in reps if t >= t_leave and (p.startswith("/report/fs-refused") or p == "/report/fs-granted"
                                                             or p.startswith("/report/fs-esc"))]
            check("full screen (keep): control: after Esc the page tried to keep full screen", entered and tried,
                  [p for t, p in reps if t >= t_leave])


def root_ocr(name):
    """OCR of the whole display now, saved as an artifact named `name`."""
    ART.mkdir(parents=True, exist_ok=True)
    shot = ART / f"{name}.png"
    subprocess.run(["import", "-window", "root", str(shot)], env=X_ENV, capture_output=True)
    return ocr(shot)


def run_start(before, timeout=10):
    """The time of the first event the run started after `before` logged:
    when the browser started, which is what its script's times count from."""
    end = time.time() + timeout
    while time.time() < end:
        log = latest_log(before)
        ev = events(log) if log else []
        if ev:
            return ev[0]["t"]
        time.sleep(0.05)
    return None


def until(t):
    time.sleep(max(0.0, t - time.time()))


def late_reports(name, a=None):
    """The /fs-delayed page `name`'s reports at or after time a, as paths."""
    return [e["path"] for e in server_log() if e["path"].startswith("/report/fsd-") and f"n={name}" in e["path"]
            and (a is None or e["t"] >= a)]


def late_run(case):
    """A page asks for full screen 1.5 s after the user's click on it. The
    cases: `shown` (control: nothing else happens), `hidden` (the user
    selects another row before the request), `pair-focused` (control: the
    page is a pair's left, focused), `pair-unfocused` (the user clicks the
    pair's other page before the request). At 7 s the top-level windows
    are read, and Esc is pressed (in the full-screen window, if there is
    one). Returns what was observed."""
    pair = case.startswith("pair")
    data = WORK / f"late-{case}-{time.time_ns()}"
    if pair:
        write_rows(data, [("e2", ("e1", "https://public.test:8443/fs-delayed?n=A", "page"),
                           ("e3", "http://localhost:8080/bright?n=R", "page"))])
    else:
        write_rows(data, [("e2", ("e1", "https://public.test:8443/fs-delayed?n=A", "page"), None),
                          ("e4", ("e3", "http://localhost:8080/bright?n=R", "page"), None)])
    steps = [(300, "pane", {"type": "select", "row": "e2"})]
    if case == "hidden":
        # 0.6 s after the click at 4.0 s, 0.9 s before the page's request.
        steps.append((4600, "pane", {"type": "select", "row": "e4"}))
    seen = {}
    before = set(WORK.glob("events-*.log"))

    def drive():
        wid = window_id()
        t0 = run_start(before)
        if not (wid and t0 and wait_for(before, loaded("e1"), 12) and (not pair or wait_for(before, loaded("e3"), 12))):
            return
        seen["main"] = int(wid)
        arr = arranges(events(latest_log(before)))
        left = arr[-1]["left"] if arr else None
        right = arr[-1]["right"] if arr else None
        if not isinstance(left, list):
            return
        until(t0 + 4.0)
        seen["t_click"] = time.time()
        xdo("mousemove", "--window", wid, str(left[0] + 100), str(left[1] + 200), "click", "1")
        if case == "pair-unfocused" and isinstance(right, list):
            until(t0 + 4.5)
            seen["t_click_other"] = time.time()
            xdo("mousemove", "--window", wid, str(right[0] + 100), str(right[1] + 200), "click", "1")
        until(t0 + 7.0)
        seen["wins"] = top_windows()
        fs = the_new_window(seen["wins"], seen["main"])
        if fs:
            focus_window(fs)
        xdo("key", "Escape")
        time.sleep(2.0)
        seen["wins_after"] = top_windows()

    reset_server_log()
    log = run_browser(None, ms=13000, data_dir=data, during=drive, extra=script(*steps))
    seen["events"] = events(log)
    seen["reports"] = late_reports("A")
    return seen


def scenario_fullscreen_focus():
    """Simplify T6 review, D20: only the page that is shown and focused may
    go full screen. A page asks 1.5 s after a click (WebKit still grants
    that); if by then its row is no longer shown, or the user has clicked
    the pair's other page, the request is refused: the page sees no full
    screen (an error), and no full-screen window appears (D66). Controls:
    the same request with nothing in between is granted, in a second
    window, which Esc closes."""
    for case in ["shown", "hidden", "pair-focused", "pair-unfocused"]:
        r = late_run(case)
        reps = r["reports"]
        t_click = r.get("t_click")
        print(f"     late full screen ({case}): reports {reps}")
        print(f"     late full screen ({case}): windows at 7 s {r.get('wins')}, after Esc {r.get('wins_after')}")
        check(f"late full screen ({case}): control: the run reached the click, and the page saw it",
              t_click is not None and "/report/fsd-clicked?n=A" in reps, reps)
        if t_click is None:
            continue
        ev, main = r["events"], r["main"]
        granted = "/report/fsd-granted?n=A" in reps
        entered = "/report/fsd-state?in=1&n=A" in reps
        if case in ("shown", "pair-focused"):
            check(f"late full screen ({case}): control: the shown, focused page's late request is granted, "
                  f"in a second window", granted and entered and the_new_window(r["wins"], main), (reps, r["wins"]))
            check(f"late full screen ({case}): control: Esc exits, and the second window is gone",
                  "/report/fsd-state?in=0&n=A" in reps and list(r["wins_after"]) == [main], (reps, r["wins_after"]))
            continue
        if case == "hidden":
            arr = [a for e in ev if e["event"] == "arrange" and e["t"] >= t_click for a in [e["detail"]]]
            check("late full screen (hidden): control: the other row was selected after the click",
                  any(a["selected"] == "e4" and a["shown"] == ["e3"] for a in arr), [(a["selected"], a["shown"]) for a in arr])
        else:
            foc = [e["detail"] for e in ev if e["event"] == "focus" and e["t"] >= r.get("t_click_other", 1e18)]
            check("late full screen (pair-unfocused): control: the click on the other page moved the focus to it",
                  any(f["page"] == "e3" for f in foc), foc)
        what = "a hidden page's" if case == "hidden" else "the unfocused page of a pair's"
        check(f"{what} late request for full screen is refused (the page sees an error, not full screen)",
              not granted and not entered and "/report/fsd-refused?n=A" in reps, reps)
        check(f"after {what} request, no full-screen window appears (the main window is the only one)",
              list(r["wins"]) == [main], r["wins"])


def scenario_fullscreen_restore():
    """D66, Simplify T6 review: a page of a pair going full screen leaves
    the main window as it was, and returns to its side: a pair, the pane
    open, the focus on the left, the right dimmed, the divider dragged off
    the middle. Observed in the main window's pixels before and after.
    Then the main window changes while the page is full screen (below)."""
    data = WORK / f"fs-restore-{time.time_ns()}"
    write_rows(data, [("e2", ("e1", "https://public.test:8443/fullscreen-keys", "page"),
                       ("e3", "http://localhost:8080/bright?n=R", "page"))])
    seen = {}
    before = set(WORK.glob("events-*.log"))

    def drive():
        start = divider_start(before)
        if not start or start[2] is None:
            return
        wid, origin, x = start
        rec = {"origin": origin, "moves": []}
        pointer_drag([x, x - 60, x - 120, x - 160], 400, rec)
        time.sleep(1.0)
        arr = [a for a in arranges(events(latest_log(before)))]
        seen["before"] = arr[-1] if arr else None
        left = seen["before"]["left"] if seen["before"] else None
        if not isinstance(left, list):
            return
        main = seen["main"] = int(wid)
        point = (str(left[0] + 100), str(left[1] + 200))
        xdo("mousemove", "--window", wid, *point)
        time.sleep(0.5)
        seen["x_before"] = x_state(wid)
        seen["shot_before"] = window_shot(wid, "fs-restore-before")
        seen["t_click"] = time.time()
        xdo("click", "1")
        time.sleep(2.0)
        seen["wins"] = top_windows()
        seen["x_during"] = x_state(wid)
        fs = the_new_window(seen["wins"], main)
        if fs:
            focus_window(fs)
        seen["t_esc"] = time.time()
        xdo("key", "Escape")
        time.sleep(2.0)
        seen["wins_after"] = top_windows()
        seen["after"] = arranges(events(latest_log(before)))[-1]
        xdo("mousemove", "--window", wid, *point)
        time.sleep(0.5)
        seen["shot_after"] = window_shot(wid, "fs-restore-after")
        seen["ocr_after"] = ocr(seen["shot_after"])

    reset_server_log()
    log = run_browser(None, ms=16000, data_dir=data, during=drive, extra=script(
        (300, "bar", {"type": "toggle-pane"}), (600, "pane", {"type": "select", "row": "e2"})))
    b, a = seen.get("before"), seen.get("after")
    reps = fs_reports()
    states = fs_states(reps)
    t_click, t_esc, main = seen.get("t_click"), seen.get("t_esc"), seen.get("main")
    print(f"     restore: before {b}\n     restore: after  {a}\n     restore: reports {[p for _, p in reps]}")
    print(f"     restore: windows during {seen.get('wins')}, after {seen.get('wins_after')}")
    ok_before = b and b["pane"] and b["shown"] == ["e1", "e3"] and b["focus"] == "e1" and b["dimmed"] == "e3" \
        and isinstance(b["left"], list) and isinstance(b["right"], list) and abs(b["left"][2] - b["right"][2]) > 40
    check("restore: control: before full screen, a pair with the pane open, left focused, right dimmed, "
          "the divider off the middle", ok_before, b)
    entered = t_click is not None and any(s[1] for s in states if t_click <= s[0] < t_esc)
    check("restore: control: the left page went full screen, in a second window",
          entered and the_new_window(seen.get("wins", {}), main), (states, seen.get("wins")))
    check("while the left page is full screen, the main window keeps its size and state",
          entered and seen.get("x_during") == seen.get("x_before"), seen.get("x_during"))
    check("restore: control: Esc left full screen, and the second window is gone",
          entered and states and not states[-1][1] and list(seen.get("wins_after", {})) == [main],
          (states, seen.get("wins_after")))
    # The claim is the pixels: the pair, the pane, the focus and dimming and
    # the divider all show in them (the logged layout is printed above).
    diff = shot_difference(seen["shot_before"], seen["shot_after"]) if entered else 1.0
    check(f"after full screen, the main window looks as before: the pair, pane, focus, dimming and divider, "
          f"the page back on its side (its word read there, {diff:.4f} of pixels differ)",
          entered and "page" in seen.get("ocr_after", "") and diff <= SAME_SHOT, seen.get("ocr_after", "")[:200])

    # While the page is full screen, the main window changes under it: a
    # script step closes the pane at 6 s and the window is resized at 6.5 s.
    # The page stays full screen in its window, and on Esc comes back drawn
    # on the pair's left in the new layout: the left half of the content
    # area reads its word, the right half (the plain white page) doesn't.
    data = WORK / f"fs-layout-{time.time_ns()}"
    write_rows(data, [("e2", ("e1", "https://public.test:8443/fullscreen-keys", "page"),
                       ("e3", "http://localhost:8080/bright?n=R", "page"))])
    seen = {}
    before = set(WORK.glob("events-*.log"))

    def drive_layout():
        wid, t0 = window_id(), run_start(before)
        if not (wid and t0 and wait_for(before, loaded("e1"), 12) and wait_for(before, loaded("e3"), 12)):
            return
        main = seen["main"] = int(wid)
        left = arranges(events(latest_log(before)))[-1]["left"]
        if not isinstance(left, list):
            return
        until(t0 + 4.0)
        seen["t_click"] = time.time()
        xdo("mousemove", "--window", wid, str(left[0] + 100), str(left[1] + 200), "click", "1")
        until(t0 + 5.5)
        seen["fs"] = the_new_window(top_windows(), main)
        until(t0 + 6.5)
        xdo("windowsize", wid, "1000", "700")
        until(t0 + 8.0)
        seen["wins"] = top_windows()
        seen["x_during"] = x_state(wid)
        if seen["fs"]:
            focus_window(seen["fs"])
        seen["t_esc"] = time.time()
        xdo("key", "Escape")
        time.sleep(2.5)
        seen["wins_after"] = top_windows()
        xdo("mousemove", "--window", wid, "250", "400")
        time.sleep(0.5)
        shot = window_shot(wid, "fs-layout-after")
        for side, x in (("left", 0), ("right", 510)):
            part = ART / f"fs-layout-after-{side}.png"
            subprocess.run(["convert", str(shot), "-crop", f"490x656+{x}+44", "+repage", str(part)], capture_output=True)
            seen[f"ocr_{side}"] = ocr(part)

    reset_server_log()
    log = run_browser(None, ms=14000, data_dir=data, during=drive_layout, extra=script(
        (300, "bar", {"type": "toggle-pane"}), (600, "pane", {"type": "select", "row": "e2"}),
        (6000, "bar", {"type": "toggle-pane"})))
    states = fs_states(fs_reports())
    t_click, t_esc, main, fs = seen.get("t_click"), seen.get("t_esc"), seen.get("main"), seen.get("fs")
    print(f"     layout: reports {[p for _, p in fs_reports()]}\n     layout: windows during {seen.get('wins')}, "
          f"after {seen.get('wins_after')}; main during {seen.get('x_during')}")
    toggled = [e["t"] for e in events(log) if e["event"] == "chrome-message" and "TogglePane" in e["detail"]["message"]]
    check("layout: control: the pane was toggled and the window resized while the page was full screen",
          t_click and any(t_click < t < t_esc for t in toggled) and "WIDTH=1000 HEIGHT=700" in seen.get("x_during", {}).get("geometry", ""),
          (toggled, seen.get("x_during")))
    check("layout: while the main window changes, the page stays full screen in its window",
          fs and seen["wins"].get(fs[0]) == fs[1] and any(s[1] for s in states if t_click <= s[0] < t_esc)
          and not any(not s[1] for s in states if t_click + 1.5 <= s[0] < t_esc), (fs, seen.get("wins"), states))
    from urllib.parse import parse_qs, urlsplit
    sizes = [(t, int(q["w"][0]), int(q["h"][0])) for t, x in fs_reports() if x.startswith("/report/fs-resize")
             for q in [parse_qs(urlsplit(x).query)]]
    off = [z for z in sizes if t_click and t_click + 1.5 <= z[0] < t_esc and fs and z[1:] != fs[1][2:]]
    check("layout: while the main window changes, the full-screen page keeps its window's size "
          "(the page sees no resize to its place in the main window)", fs and not off, (fs and fs[1], off))
    check("layout: on Esc the page leaves full screen, and its window is gone",
          fs and states and not states[-1][1] and list(seen.get("wins_after", {})) == [main], (states, seen.get("wins_after")))
    check("layout: after Esc the page is back on the pair's left in the new layout, drawn (its word read there, "
          "not on the right)", t_esc and "page" in seen.get("ocr_left", "") and "page" not in seen.get("ocr_right", "page"),
          (seen.get("ocr_left", "")[:100], seen.get("ocr_right", "")[:100]))


def scenario_harness_events():
    """The harness's own reading of the event log (no browser): a last line
    still being written (no newline) is left out, a complete bad line still
    raises, and a complete log reads whole."""
    f = WORK / "events-harness-check.txt"
    good = json.dumps({"event": "a", "t": 1, "detail": {}})
    f.write_text(good + "\n" + good + "\n" + '{"event": "b", "t": 2, "det')
    check("harness: an unfinished last line is left out", len(events(f)) == 2, events(f))
    f.write_text(good + "\n" + "not json\n" + good + "\n")
    try:
        events(f)
        raised = False
    except json.JSONDecodeError:
        raised = True
    check("harness: a complete bad line still raises", raised)
    f.write_text(good + "\n" + '{"event": "b"')
    try:
        events(f)
        raised = False
    except json.JSONDecodeError:
        raised = True
    check("harness: control: only the unfinished last line is forgiven, once finished it is read",
          not raised and (f.write_text(good + "\n" + '{"event": "b", "t": 2}\n') or len(events(f)) == 2))


# ------------------------------------------- M5: app essentials (WebKit's own)
#
# What the browser already does through WebKit, pinned before M5's own
# decisions are made. Each check observes from outside the browser: the
# server's log of what the page reported, the system clipboard (xclip), and
# the display's window list (xdotool).

def reports(prefix):
    """The page's reports to the server whose path starts with
    /report/<prefix>, each as (path, its query as a dict of single values)."""
    from urllib.parse import parse_qs, urlsplit
    out = []
    for p in paths():
        if p.startswith("/report/" + prefix):
            u = urlsplit(p)
            out.append((u.path, {k: v[0] for k, v in parse_qs(u.query, keep_blank_values=True).items()}))
    return out


def wait_server(pred, timeout):
    """Waits for a request in the server's log whose path matches `pred`."""
    end = time.time() + timeout
    while time.time() < end:
        if any(pred(p) for p in paths()):
            return True
        time.sleep(0.1)
    return False


def visible_windows():
    """The names of the windows the display shows now, read with xdotool:
    what a person at the screen would see, whoever made them."""
    ids = xdo("search", "--onlyvisible", "--name", "").split()
    return sorted({xdo("getwindowname", i) for i in ids})


XENV = {"DISPLAY": DISPLAY, "PATH": "/usr/bin:/bin"}


class Clipboard:
    """The display's system clipboard (CLIPBOARD selection), seen with
    xclip from outside the browser. `seed` makes xclip own it with a text,
    so that "unchanged" means something; `read` returns what its owner
    gives now, or None when nothing owns it."""
    def __init__(self):
        self.owner = None

    def seed(self, text):
        """Seeds the clipboard, retrying (up to 5 times) until a read gives
        the text back; returns whether it did."""
        for _ in range(5):
            self.stop()
            self.owner = subprocess.Popen(["xclip", "-selection", "clipboard", "-quiet", "-i"], env=XENV,
                                          stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                          stderr=subprocess.DEVNULL)
            self.owner.stdin.write(text.encode())
            self.owner.stdin.close()
            time.sleep(0.3)
            if self.read() == text:
                return True
            time.sleep(0.5)
        return False

    def read(self):
        try:
            r = subprocess.run(["xclip", "-selection", "clipboard", "-o"], env=XENV,
                               capture_output=True, text=True, timeout=5)
        except subprocess.TimeoutExpired:
            return None
        return r.stdout if r.returncode == 0 else None

    def stop(self):
        if self.owner and self.owner.poll() is None:
            self.owner.terminate()
            self.owner.wait(timeout=5)
        self.owner = None


def click_page():
    """A real click in the middle of the content view (window coordinates)."""
    wid = window_id()
    xdo("mousemove", "--window", wid, "600", "400", "click", "1")


UPLOAD_TEXT = "uploaded-by-the-m5-test\nsecond line\n"


def scenario_upload():
    """M5, behaviour 1: clicking a page's file input opens the system file
    chooser (a GTK window titled "Select File", seen in the display's window
    list), and the file chosen in it (Ctrl+L, its path, Return) reaches the
    page with its name, size and contents (the page's report to the
    server). Control: the click reached the page."""
    reset_server_log()
    f = WORK / "m5-upload-me.txt"
    f.write_text(UPLOAD_TEXT)
    seen = {"chooser": None, "before": None}

    def drive():
        if not window_id() or not wait_server(lambda p: p == "/upload", 10):
            return
        time.sleep(1.5)
        seen["before"] = visible_windows()
        click_page()
        for _ in range(60):
            found = xdo("search", "--onlyvisible", "--name", "^Select File$").split()
            if found:
                seen["chooser"] = found[0]
                break
            time.sleep(0.1)
        if not seen["chooser"]:
            return
        seen["windows"] = visible_windows()
        time.sleep(1.0)
        xdo("windowfocus", "--sync", seen["chooser"])
        time.sleep(0.3)
        xdo("key", "ctrl+l")
        time.sleep(0.5)
        xdo("type", "--delay", "20", str(f))
        time.sleep(0.5)
        xdo("key", "Return")
        wait_server(lambda p: p.startswith("/report/upload?") or p == "/report/upload-none", 5)
        time.sleep(0.5)
        seen["after"] = visible_windows()
    run_browser("https://public.test:8443/upload", ms=16000, during=drive)
    got = reports("upload")
    check("upload: control: the click on the file input reached the page",
          any(p == "/report/upload-clicked" for p, _ in got), got)
    check("upload: control: no file chooser was showing before the click",
          seen["before"] is not None and "Select File" not in seen["before"], seen["before"])
    check('upload: the click opens the system file chooser (a "Select File" window in the display\'s window list)',
          seen["chooser"] is not None and "Select File" in seen.get("windows", []), seen)
    files = [q for p, q in got if p == "/report/upload"]
    want = {"name": f.name, "size": str(len(UPLOAD_TEXT.encode())), "text": UPLOAD_TEXT[:40]}
    check("upload: the chosen file reaches the page with its name, size and contents",
          files == [want], (got, want))
    check("upload: the file chooser closes once a file is chosen",
          seen.get("after") is not None and "Select File" not in seen["after"], seen.get("after"))


def clip_run(label, ops, when, clip):
    """One run of /clip?do=<ops>&when=<when>, with the clipboard seeded
    first. With when=click the page is clicked once it has loaded. Returns
    (the clipboard before the click or wait, after it, the page's reports).
    With when=synthetic the page clicks its own button 2 s after load, after
    the "before" read and before the "after" one."""
    reset_server_log()
    seed = f"seed-{label}-{time.time_ns()}"
    seen = {"seed": seed, "seeded": clip.seed(seed)}

    def drive():
        if not window_id() or not wait_server(lambda p: p.startswith("/report/clip-ran"), 10):
            return
        time.sleep(1.0)
        seen["before"] = clip.read()
        if when == "click":
            click_page()
            wait_server(lambda p: p.startswith("/report/clip-result"), 5)
            time.sleep(1.5)
        else:
            time.sleep(2.5)  # past the page's 1.5 s timer
        seen["after"] = clip.read()
    run_browser(f"https://public.test:8443/clip?do={ops}&when={when}", ms=9000, during=drive)
    clip.stop()
    results_ = [q for p, q in reports("clip-result")]
    ran = [q for p, q in reports("clip-ran")]
    clicked = any(p == "/report/clip-clicked" for p, _ in reports("clip-clicked"))
    check(f"clipboard {label}: control: the page's script ran", len(ran) == 1, ran)
    check(f"clipboard {label}: control: the seeded text was on the system clipboard before the browser started",
          seen["seeded"], seen)
    if when in ("click", "synthetic"):
        check(f"clipboard {label}: control: ... and still there just before the click",
              seen.get("before") == seed, seen)
    if when == "click":
        check(f"clipboard {label}: control: the click reached the page", clicked, reports(""))
    if when == "synthetic":
        synth = [q for p, q in reports("clip-synthetic-click")]
        check(f"clipboard {label}: control: the page's own button.click() ran its click handler, untrusted",
              synth == [{"trusted": "false"}], synth)
    return seen, results_


def scenario_clipboard():
    """M5, behaviours 2 and 3: a page changes the system clipboard only
    during a real click, and never reads it without a paste.

    The clipboard is seeded by xclip before each run and read by xclip
    during it, from outside the browser; the page reports each outcome to
    the server. Six runs: writeText on a click, execCommand('copy') on a
    click, both on load and on a timer (no click), both from the page's own
    button.click() (a click event that is not a user gesture), and readText
    and execCommand('paste') with and without a click.

    readText without a click documents WebKit: it stays refused even with
    wry's clipboard option on (javascript-can-access-clipboard), so no
    browser setting seen so far makes it fail."""
    clip = Clipboard()
    try:
        # 2. Writes during a click change the clipboard.
        seen, res = clip_run("write on a click", "write", "click", clip)
        check("clipboard: navigator.clipboard.writeText during a click resolves",
              [r["r"] for r in res] == ["ok"], res)
        check("clipboard: ... and the system clipboard then holds the page's text",
              seen.get("after") == "clip-write-click", seen)
        seen, res = clip_run("copy on a click", "exec", "click", clip)
        check("clipboard: execCommand('copy') of a selection during a click returns true",
              [r["r"] for r in res] == ["true"], res)
        check("clipboard: ... and the system clipboard then holds the selected text",
              seen.get("after") == "selected-by-exec-click", seen)
        # 2. Without a click they don't.
        seen, res = clip_run("writes without a click", "write,exec", "load", clip)
        by = {(r["tag"], r["op"]): r["r"] for r in res}
        check("clipboard: control: the page tried both writes on load and on its timer",
              set(by) == {("load", "write"), ("load", "exec"), ("timer", "write"), ("timer", "exec")}, res)
        for tag in ["load", "timer"]:
            check(f"clipboard: writeText on {tag} (no click) is refused with NotAllowedError",
                  by.get((tag, "write")) == "err:NotAllowedError", by)
            check(f"clipboard: execCommand('copy') on {tag} (no click) returns false",
                  by.get((tag, "exec")) == "false", by)
        check("clipboard: ... and the system clipboard still holds the seeded text",
              seen.get("after") is not None and seen.get("after") == seen["seed"], seen)
        # 2. A click the page makes itself (button.click()) is not a user gesture.
        seen, res = clip_run("writes on a synthetic click", "write,exec", "synthetic", clip)
        by = {(r["tag"], r["op"]): r["r"] for r in res}
        check("clipboard: control: the page tried both writes from its synthetic click",
              set(by) == {("synthetic", "write"), ("synthetic", "exec")}, res)
        check("clipboard: writeText from the page's own button.click() is refused with NotAllowedError",
              by.get(("synthetic", "write")) == "err:NotAllowedError", by)
        check("clipboard: execCommand('copy') from the page's own button.click() returns false",
              by.get(("synthetic", "exec")) == "false", by)
        check("clipboard: ... and the system clipboard still holds the seeded text",
              seen.get("after") is not None and seen.get("after") == seen["seed"], seen)
        # 3. Reads are refused, with or without a click.
        for label, when in [("reads on a click", "click"), ("reads without a click", "load")]:
            seen, res = clip_run(label, "read,paste", when, clip)
            tags = ["click"] if when == "click" else ["load", "timer"]
            by = {(r["tag"], r["op"]): r for r in res}
            check(f"clipboard {label}: control: the page tried both reads ({', '.join(tags)})",
                  set(by) == {(t, o) for t in tags for o in ["read", "paste"]}, res)
            for tag in tags:
                r = by.get((tag, "read"), {})
                what = ("clipboard: navigator.clipboard.readText on a click is refused" if tag == "click" else
                        f"clipboard: documents WebKit: navigator.clipboard.readText on {tag} (no click) is refused")
                check(f"{what} (the seeded text never reaches the page)",
                      r.get("r", "").startswith("err:") and seen["seed"] not in r.get("text", ""), r)
                r = by.get((tag, "paste"), {})
                check(f"clipboard: execCommand('paste') on {tag} returns false and pastes nothing",
                      r.get("r") == "false" and r.get("text") == "", r)
            check(f"clipboard {label}: control: the seeded text was still on the clipboard to be read",
                  seen.get("after") == seen["seed"], seen)
            print(f"     (reported, not checked) readText's refusal: {[by[(t, 'read')].get('r') for t in tags if (t, 'read') in by]}")
    finally:
        clip.stop()


def scenario_permissions():
    """M5, behaviour 4: a public HTTPS page's permission requests are
    refused without a prompt, asked on load and asked on a real click (so
    WebKit's rule that some requests need a click can't be what refuses
    them). getCurrentPosition fails with code 1 (PERMISSION_DENIED); an
    allow-all permission handler makes it fail with code 2 here (no
    position source), so the check catches a grant.

    Notifications document WebKit's behaviour in a private (incognito)
    session: there WebKit never sends a notification request to the
    browser, on load or on a click, and answers "denied" itself. So these
    checks can't fail through a permission decision; the on-click one would
    only catch incognito being turned off (with a granting handler it then
    resolves "granted").

    The microphone is not checked: on this machine getUserMedia fails
    (OverconstrainedError, no capture device) before any permission request,
    so a check would pass even with an allow-all handler. The page's answer
    is printed as a note. Testing it needs WebKit's mock capture devices in
    the test-hooks build, a src/ change for later.

    No prompt window: the display's top-level window list (xdotool), sampled
    from before the page asks through each run, only ever holds the
    browser's own windows ('' and "Untitled Browser"). The upload scenario
    shows the same list does see WebKit's own windows."""
    own = {"", "Untitled Browser"}
    for when in ["load", "click"]:
        reset_server_log()
        seen = {"windows": set(), "samples": 0}

        def drive():
            if not window_id():
                return
            seen["base"] = visible_windows()
            seen["windows"] |= set(seen["base"])
            if when == "click" and wait_server(lambda p: p == "/report/perm-ran-secure-true", 10):
                time.sleep(1.0)
                click_page()
            end = time.time() + 10
            while time.time() < end:
                seen["windows"] |= set(visible_windows())
                seen["samples"] += 1
                time.sleep(0.4)
        run_browser(f"https://public.test:8443/perm?when={when}", ms=14000, during=drive)
        got = [p[len("/report/perm-"):] for p, _ in reports("perm-")]
        label = f"permissions (asked on {'a click' if when == 'click' else 'load'})"
        check(f"{label}: control: the page's script ran in a secure context", "ran-secure-true" in got, got)
        if when == "click":
            check(f"{label}: control: the click reached the page", "clicked" in got, got)
        check(f"{label}: control: the window list was sampled through the run, and its first sample "
              "holds only the browser's own windows",
              seen["samples"] >= 10 and "Untitled Browser" in seen.get("base", [])
              and set(seen.get("base", [])) <= own, seen)
        check(f'{label}: documents WebKit (private session): Notification.permission is not "granted" before the page asks',
              any(g.startswith("notif-initial-") for g in got) and "notif-initial-granted" not in got, got)
        check(f'{label}: documents WebKit (private session): Notification.requestPermission() resolves "denied"',
              "notif-denied" in got, got)
        check(f"{label}: geolocation fails with code 1 (permission denied)",
              "geo-err-1" in got and "geo-granted" not in got, got)
        # Not evidence: no capture device here, so getUserMedia fails before
        # any permission request (see the docstring).
        print(f"     (note, not checked) the microphone's answer: {[g for g in got if g.startswith('mic-')]}")
        print(f"     (reported, not checked) what the page saw: {got}")
        check(f"{label}: no prompt window (top-level windows only)", seen["windows"] <= own,
              sorted(seen["windows"]))


def scenario_page_drops():
    """M5, behaviour 5: text dragged from another program onto a web page
    arrives there, as text/plain with its text (the page's report to the
    server). The source is examples/spike_pane_drag's source window, a
    second process. Controls: the drag was made and the source saw it end.
    (Files dragged in don't arrive under the test display, so they are not
    tested.)"""
    if not DRAG_SOURCE.exists():
        check("page drops: control: the drag source (examples/spike_pane_drag) was built", False, DRAG_SOURCE)
        return
    reset_server_log()
    src_out = WORK / f"drag-source-{time.time_ns()}.log"
    seen = {}

    def drive():
        wid = window_id()
        env = clean_env({"SPIKE_ROLE": "source", "SPIKE_SECONDS": "30"})
        src = subprocess.Popen(["dbus-run-session", "--", str(DRAG_SOURCE)], env=env, cwd=str(WORK),
                               stdout=open(src_out, "w"), stderr=subprocess.DEVNULL, start_new_session=True)
        try:
            sid = None
            for _ in range(100):
                found = xdo("search", "--name", "spike-source")
                if found:
                    sid = found.split()[0]
                    break
                time.sleep(0.1)
            if not wid or not sid or not wait_server(lambda p: p == "/page-drop", 10):
                return
            time.sleep(3.0)  # the source's page loads
            bo, so = window_origin(wid), window_origin(sid)
            if not bo or not so:
                return
            seen["dragged"] = True
            drag(so[0] + 100, so[1] + 20, bo[0] + 600, bo[1] + 500)  # "outside text", onto the page
            wait_server(lambda p: p.startswith("/report/page-drop"), 3)
        finally:
            if src.poll() is None:
                os.killpg(src.pid, 15)
                try:
                    src.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    os.killpg(src.pid, 9)
    run_browser("http://localhost:8080/page-drop", ms=16000, during=drive)
    ends = []
    for line in src_out.read_text(errors="replace").splitlines() if src_out.exists() else []:
        if line.startswith("IPC source "):
            try:
                m = json.loads(line[len("IPC source "):])
            except json.JSONDecodeError:
                continue
            if m.get("ev") == "source-dragend":
                ends.append(m.get("dropEffect"))
    check("page drops: control: the drag was made", seen.get("dragged"), seen)
    check("page drops: control: the source saw the drag end", len(ends) == 1, ends)
    got = reports("page-")
    check("page drops: the drag reaches the page (dragenter)", any(p == "/report/page-dragenter" for p, _ in got), got)
    drops = [q for p, q in got if p == "/report/page-drop"]
    check("page drops: the dropped text arrives, typed text/plain, with its text",
          len(drops) == 1 and "text/plain" in drops[0]["types"].split(",") and drops[0]["text"] == "outside-text",
          drops)
    print(f"     (reported, not checked) the drop's types: {[d['types'] for d in drops]}; source dropEffect: {ends}")


SCENARIOS = {
    "upload": scenario_upload,
    "clipboard": scenario_clipboard,
    "permissions": scenario_permissions,
    "page-drops": scenario_page_drops,
    "harness-events": scenario_harness_events,
    "fullscreen-focus": scenario_fullscreen_focus,
    "fullscreen-restore": scenario_fullscreen_restore,
    "fullscreen": scenario_fullscreen,
    "old-site-data": scenario_old_site_data,
    "out-of-range-ids": scenario_out_of_range_ids,
    "terminal": scenario_terminal,
    "shell-end": scenario_shell_end,
    "address-after-last-terminal": scenario_address_after_last_terminal,
    "paste": scenario_paste,
    "pane-navigator": scenario_pane_and_navigator,
    "navigator-writes": scenario_navigator_writes,
    "page-changes": scenario_page_changes_wait_for_the_user,
    "notices": scenario_notices,
    "test-hooks": scenario_test_hooks,
    "user-navigation-saves": scenario_user_navigation_saves,
    "signals": scenario_signals,
    "signal-at-startup": scenario_signal_at_startup,
    "navigation-state": scenario_navigation_state,
    "attacks": scenario_attacks,
    "bridge-stores": scenario_bridge_and_stores,
    "long-domain": scenario_long_domain,
    "public": scenario_public_subresources,
    "local": scenario_local_app,
    "navigation": scenario_top_level_navigation,
    "redirects-frames": scenario_redirects_and_frames,
    "popups": scenario_popups_and_fullscreen,
    "local-network": scenario_local_network_guard,
    "plain-http": scenario_plain_http,
    "going-local": scenario_going_local,
    "typed": scenario_typed_addresses,
    "pdf": scenario_pdf,
    "address": scenario_address_field,
    "chrome-lock": scenario_chrome_lock,
    "ui": scenario_ui,
    "focus-keys": scenario_focus_keys,
    "hidden-timer": scenario_hidden_timer,
    "page-stores": scenario_page_stores,
    "empty-launch": scenario_empty_launch,
    "dimming": scenario_dimming,
    "outside-drops": scenario_outside_drops,
    "bar-buttons": scenario_bar_buttons,
    "focused-page": scenario_focused_page,
    "focused-history": scenario_focused_history,
    "pane-ui": scenario_pane_ui,
    "pane-ui-refresh": scenario_pane_ui_refresh,
    "divider": scenario_divider,
    "relaunch-rows": scenario_relaunch_rows,
    "close-last": scenario_close_last,
    "relaunch-stores": scenario_relaunch_stores,
}


def build():
    """Builds the plain binary and keeps a copy as PLAIN_BIN, then builds the
    test-hooks binary at BIN. If the test-hooks build fails, that is a
    failed check, and the scenarios run the plain binary left at BIN (whose
    hooks, if it still has them, let them run)."""
    plain = subprocess.run(["cargo", "build", "--bin", "untitled-browser"], cwd=ROOT,
                           capture_output=True, text=True)
    check("the plain binary builds", plain.returncode == 0, plain.stderr[-2000:])
    if plain.returncode == 0:
        shutil.copy2(BIN, PLAIN_BIN)
    hooks = subprocess.run(["cargo", "build", "--bin", "untitled-browser", "--features", TEST_HOOKS_FEATURE],
                           cwd=ROOT, capture_output=True, text=True)
    check(f"the test-hooks binary builds (cargo build --features {TEST_HOOKS_FEATURE})", hooks.returncode == 0,
          hooks.stderr[-600:])
    HOOKS_BUILT["ok"] = hooks.returncode == 0
    if hooks.returncode != 0:
        # The failed build leaves the plain binary at BIN.
        print("     (running the scenarios with the plain binary)")
    # The outside-drops and page-drops scenarios' drag source: the T1 spike, as a second
    # program. Building it doesn't touch BIN.
    source = subprocess.run(["cargo", "build", "--example", DRAG_SOURCE.name], cwd=ROOT,
                            capture_output=True, text=True)
    check("the drag source (T1 spike) builds", source.returncode == 0, source.stderr[-600:])


HOOKS_BUILT = {"ok": False}


def main():
    names = sys.argv[1:] or list(SCENARIOS)
    build()
    xvfb = None
    if subprocess.run(["xdpyinfo", "-display", DISPLAY], capture_output=True).returncode != 0:
        xvfb = subprocess.Popen(["Xvfb", DISPLAY, "-screen", "0", "1400x900x24"],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1)
    server = subprocess.Popen([sys.executable, str(ROOT / "tests/support/server.py"), str(SERVER_LOG),
                               str(CERT_DIR / "srv.crt"), str(CERT_DIR / "srv.key")],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1)
    if server.poll() is not None:
        print("FAIL the test server could not start (are ports 8080 and 8443 free?)")
        sys.exit(1)
    try:
        for n in names:
            print(f"== {n}")
            SCENARIOS[n]()
    finally:
        server.terminate()
        if xvfb:
            xvfb.terminate()
        shutil.rmtree(WORK, ignore_errors=True)
    failed = [r for r in results if not r[1]]
    if RETRIES:
        print(f"\nRetried after a display start-up failure: {RETRIES}")
    print(f"\n{len(results) - len(failed)} passed, {len(failed)} failed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
