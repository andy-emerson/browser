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
which every scenario runs.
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
SPIKE = ROOT / "target" / "debug" / "examples" / "spike_stores"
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


def events(log):
    if not log.exists():
        return []
    return [json.loads(l) for l in log.read_text().splitlines() if l.strip()]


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
    if code != 0 and _retry and "Failed to initialize gtk backend" in err.read_text(errors="replace"):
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
    for refused in ["/sub/http-from-public", "/sub/local-from-public", "/sub/creds-from-public",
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
    check("local app may not load plain HTTP elsewhere", "/sub/http-from-local" not in p, p)


def scenario_top_level_navigation():
    """D20: navigations a public page starts."""
    import base64
    # If the data: page ever loaded, its image would reach the server.
    data_page = "data:text/html;base64," + base64.b64encode(
        b'<img src="https://other.test:8443/report/data-page-loaded">').decode()
    cases = {
        "http://public.test:8080/nav-target-http": "PlainHttp",
        "file:///etc/hostname": "File",
        data_page: "DataOrJavascript",
        "mailto:someone@example.com": "OtherScheme",
        "https://user:pw@other.test:8443/nav-target-creds": "Credentials",
        "http://localhost:8080/nav-target-local": "LocalFromPublic",
        "https://other.test:8443/nav-target-ok": "Allow",
    }
    for target, expected in cases.items():
        reset_server_log()
        from urllib.parse import quote
        log = run_browser("https://public.test:8443/nav?to=" + quote(target, safe=""), ms=4000)
        decisions = [e["detail"]["decision"] for e in events(log)
                     if e["event"] == "navigation" and e["detail"]["url"].rstrip("/") == target.rstrip("/")]
        want = "Allow" if expected == "Allow" else f"Refuse({expected})"
        committed = [e for e in events(log) if e["event"] == "page-load" and e["detail"]["url"].rstrip("/") == target.rstrip("/")]
        ran = "/report/nav-ran" in paths()
        if expected == "Allow":
            ok = ran and want in decisions and committed
        elif expected == "File":
            # WebKit refuses file: from an HTTPS page before asking the policy.
            ok = ran and (want in decisions or decisions == []) and not committed
        else:
            ok = ran and want in decisions and not committed
        check(f"page navigation to {target.split(':')[0]}…: {want}", ok, (decisions, committed))
        if target.startswith("data:"):
            check("the refused data: page never loaded (seen by the server)",
                  ran and "/report/data-page-loaded" not in paths(), paths())
        if target.startswith("http"):
            reached = any(pth.startswith("/nav-target") for pth in paths())
            check(f"server {'reached' if expected == 'Allow' else 'not reached'}: {target}",
                  reached == (expected == "Allow"), paths())


def scenario_redirects_and_frames():
    """D20: a redirect is judged from the page that answered with it; frames
    are judged like navigations (wry can't tell them apart)."""
    reset_server_log()
    from urllib.parse import quote
    log = run_browser("https://public.test:8443/redirect?to=" + quote("http://localhost:8080/redirected-local", safe=""), ms=4000)
    p = paths()
    check("the public page answering with the redirect was reached", any(x.startswith("/redirect?") for x in p), p)
    check("a public page can't redirect to a local app", "/redirected-local" not in p, p)
    check("the refused redirect is logged as LocalFromPublic",
          any(e["event"] == "navigation" and e["detail"]["url"].endswith("/redirected-local")
              and e["detail"]["decision"] == "Refuse(LocalFromPublic)" for e in events(log)), [])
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
    """D12 (until M7) and D20: new windows and page full screen are refused,
    even when the page asks on a click."""
    reset_server_log()
    log = run_browser("https://public.test:8443/popup", ms=5000, during=click_content_after(2.5))
    p = paths()
    check("pop-up asked on a click reaches the browser's handler and is refused",
          any(e["event"] == "new-window-refused" for e in events(log)), p)
    check("pop-up target never loaded", "/popup-target" not in p, p)
    check("the page saw the pop-up refused", "/report/popup-refused" in p, p)
    reset_server_log()
    run_browser("https://public.test:8443/fullscreen", ms=5000, during=click_content_after(2.5))
    p = paths()
    check("page full screen is switched off (asked on a click)", "/report/fullscreen-unavailable" in p, p)


def scenario_persistence():
    """D10, D26, D27, D28: long-lived cookies survive relaunch; session cookies don't."""
    data = WORK / "persist-data"
    reset_server_log()
    run_browser("http://localhost:8080/cookie-set?then=check", data_dir=data, ms=4000)
    same = [e["cookie"] for e in server_log() if e["path"] == "/cookie-check?same-session"]
    # Positive control: both cookies were set and sent while the browser ran.
    check("both cookies are sent within the session",
          any("session=yes" in c and "persist=yes" in c for c in same), same)
    reset_server_log()
    run_browser("http://localhost:8080/cookie-check", data_dir=data, ms=4000)
    cookies = [e["cookie"] for e in server_log() if e["path"] == "/cookie-check"]
    check("long-lived cookie survives relaunch", any("persist=yes" in c for c in cookies), cookies)
    check("session cookie ends when the browser quits", not any("session=yes" in c for c in cookies), cookies)
    cookie_files = [f for f in (data / "site-data").rglob("*") if f.is_file() and b"persist" in f.read_bytes()] if (data / "site-data").exists() else []
    check("the cookie is stored in the data folder (Linux)", cookie_files != [], cookie_files)


def scenario_store_isolation():
    """A3 (T3): a never-on-disk view shares nothing with the persistent store."""
    data = WORK / "spike-data"

    def spike(persistent, private):
        env = clean_env({"SPIKE_DATA_DIR": str(data), "SPIKE_PERSISTENT_URL": persistent,
                         "SPIKE_PRIVATE_URL": private})
        subprocess.run(["dbus-run-session", "--", str(SPIKE)], env=env, timeout=60,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    reset_server_log()
    spike("http://localhost:8080/cookie-set", "http://localhost:8080/ok?view=private-first")
    reset_server_log()
    spike("http://localhost:8080/cookie-check?view=persistent", "http://localhost:8080/cookie-check?view=private")
    log = server_log()
    persistent = [e["cookie"] for e in log if "view=persistent" in e["path"]]
    private = [e["cookie"] for e in log if "view=private" in e["path"]]
    check("persistent store keeps its cookie across relaunch", any("persist=yes" in c for c in persistent), persistent)
    check("never-on-disk view sees none of it", private != [] and all(c == "" for c in private), private)


def scenario_address_field():
    """D8, D35: the address field shows the engine's URL, not what the page claims."""
    reset_server_log()
    data = WORK / f"address-{time.time_ns()}"
    log = run_browser("https://public.test:8443/title-spoof", ms=6000, data_dir=data)
    addr = [e["detail"] for e in events(log) if e["event"] == "address"]
    last = addr[-1] if addr else {}
    nav = (data / "navigator.toml").read_text() if (data / "navigator.toml").exists() else ""
    # Positive control: the browser did see the page's spoofing title.
    check("the page's title reached the browser (navigator entry)", "https://bank.example/login" in nav, nav)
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
    # The same pushState is saved to the page's navigator entry. Positive
    # control: the address field showed the pushed address (so the page
    # loaded and pushed), and a page entry was saved.
    final = last_address(ev)
    saved = saved_page_urls(data)
    check("an idle page's pushState: the address field ends on the pushed address",
          final == "https://public.test:8443/idle-push/pushed", final)
    check("an idle page's pushState: a page entry is saved", len(saved) == 1, saved)
    check("an idle page's pushState is saved to its navigator entry (what the address field shows)",
          saved == [final], (saved, final))

    # A page that changes its address while it is still loading: its entry
    # must hold the address it ends on, the one the address field shows.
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
    check("load-time replaceState: a page entry is saved", len(saved) == 1, saved)
    check("load-time replaceState is saved to its navigator entry (what the address field shows)",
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


def saved_page_urls(data):
    """The URLs of the page entries in the navigator.toml saved in `data`."""
    import tomllib
    f = data / "navigator.toml"
    if not f.exists():
        return []
    return [e.get("url", "") for e in tomllib.loads(f.read_text()).get("entry", []) if e.get("kind") == "page"]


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
        # Type an address (the terminal has focus at launch, so click the field).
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
    navs = [e["detail"] for e in ev if e["event"] == "navigation"]
    k = max((i for i, n in enumerate(navs) if n["url"].endswith("/public-page")), default=-1)
    check("back from a website to a local app is allowed (the user's action)",
          k >= 0 and any(n["url"].endswith("/typed-two") and n["decision"] == "Allow" for n in navs[k + 1:]), navs[k:])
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
    reset_server_log()
    run_browser("http://localhost:8080/link-to-public-redirect", ms=5000)
    p = paths()
    check("the public page was reached", any(x.startswith("/redirect") for x in p), p)
    check("its redirect back to localhost was refused", "/PWNED-redirect" not in p, p)

    # 2. Back to a pushState entry; the page navigates on popstate.
    reset_server_log()

    def press_back():
        wid = window_id()
        time.sleep(2.5)
        xdo("mousemove", "--window", wid, "62", "22", "click", "1")
    log = run_browser("https://public.test:8443/pop", ms=5000, during=press_back)
    # Positive control: Back reached the page, so its navigation was tried.
    check("the user's Back reached the page (popstate ran)", "/report/popstate" in paths(), paths())
    check("back can't be borrowed by the page's own navigation", "/PWNED-pop" not in paths(), paths())

    # 3. A page keeps trying to reach localhost while the user loads it slowly.
    reset_server_log()

    def type_slow():
        wid = window_id()
        time.sleep(2.0)
        type_address(wid, "localhost:8080/slow")
    log = run_browser("https://public.test:8443/racer", ms=8000, during=type_slow)
    p = paths()
    check("the racing page was loaded", "/racer" in p, p)
    check("the user's slow local page loaded", "/slow" in p, p)
    check("the old page couldn't borrow the user's address", "/PWNED-race" not in p, p)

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
    # A public page's script runs as soon as it commits.
    reset_server_log()
    run_browser("http://localhost:8080/link-to-public-js", ms=5000)
    p = paths()
    check("the public page committed", "/js-to-local" in p, p)
    check("its script can't reach localhost the moment it commits", "/PWNED-js" not in p, p)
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
    # A public page submitting POST forms to the local app while the user presses Back.
    reset_server_log()

    def press_back():
        wid = window_id()
        time.sleep(2.0)
        xdo("mousemove", "--window", wid, "62", "22", "click", "1")
        time.sleep(1.0)
    run_browser("https://public.test:8443/post-racer", ms=5000, during=press_back)
    posts = [e for e in server_log() if e.get("method") == "POST"]
    check("the form-posting page was loaded", "/post-racer" in paths(), paths())
    check("no form POST reaches the local app", posts == [], posts)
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
    # The address stays on the committed page after a refused navigation.
    reset_server_log()
    log = run_browser("https://public.test:8443/nav?to=" + quote("http://localhost:8080/nav-target-local", safe=""), ms=4000)
    addrs = [e["detail"]["url"] for e in events(log) if e["event"] == "address" and e["detail"]["url"]]
    check("after a refused navigation the address shows the page still showing",
          addrs and all(not a.startswith("http://localhost") for a in addrs) and addrs[-1].startswith("https://public.test:8443/nav"), addrs[-3:])


# ------------------------------------------------------------------ M2

def script(*steps):
    """UB_TEST_SCRIPT steps: (ms, target, message)."""
    return {"UB_TEST_SCRIPT": json.dumps([list(x) for x in steps])}


def screens(log):
    return [e["detail"]["text"] for e in events(log) if e["event"] == "screen"]


BASH = "/bin/bash --norc --noprofile"
ZSH = "/usr/bin/zsh -f"


def scenario_terminal():
    """M2: the terminal is the launch view; input, output, resize, full-screen
    programs work; typing exit closes the terminal (D53)."""
    data = WORK / f"term-{time.time_ns()}"
    log = run_browser(None, ms=6000, data_dir=data, extra={
        "UB_TEST_SHELL": BASH,
        **script((2000, "type", "echo m2-$((40+2))\r"),
                 (3000, "screen", ""),
                 (3500, "type", "printf '\\033[?1049h\\033[2J\\033[5;5HFULLSCREEN-UP'; sleep 2\r"),
                 (4500, "screen", ""))})
    ev = events(log)
    arr = [e["detail"] for e in ev if e["event"] == "arrange"]
    check("the terminal is shown at launch", arr and arr[0]["shown"] == "e1", arr[:1])
    nav = (data / "navigator.toml").read_text() if (data / "navigator.toml").exists() else ""
    check("navigator.toml records the terminal", 'kind = "terminal"' in nav, nav)
    sc = screens(log)
    check("input reaches the shell and output comes back", sc and "m2-42" in sc[0], sc[:1])
    check("full-screen programs draw (alternate screen)", len(sc) > 1 and "FULLSCREEN-UP" in sc[1] and "m2-42" not in sc[1], sc[1:2])

    terminal_cursor_still()

    # Resizing reaches the shell.
    def resize():
        wid = window_id()
        time.sleep(2.5)
        xdo("windowsize", wid, "900", "600")
    log = run_browser(None, ms=6000, extra={
        "UB_TEST_SHELL": BASH,
        **script((1800, "type", "stty size\r"), (2200, "screen", ""),
                 (4000, "type", "stty size\r"), (4500, "screen", ""))}, during=resize)
    sc = screens(log)
    sizes = [re.findall(r"^(\d+) (\d+)$", s, re.M) for s in sc]
    check("the shell sees the window's size change",
          len(sizes) == 2 and sizes[0] and sizes[1] and sizes[0][-1] != sizes[1][-1], sizes)

    # The user's default shell starts when none is given.
    log = run_browser(None, ms=4000, extra=script((2000, "type", "echo default-$((2+2))\r"), (3000, "screen", "")))
    sc = screens(log)
    check("the default shell starts", sc and "default-4" in sc[-1], sc[-1:])

    # Full-screen programs: a screenshot of top, for the record.
    def top():
        window_id()
        time.sleep(3.5)
        screenshot("m2-top")
    run_browser(None, ms=5000, extra={"UB_TEST_SHELL": BASH, **script((1800, "type", "top\r"))}, during=top)

    # A shell that can't start, or ends at once, closes its terminal and
    # says so in the bar if it was an error (D53): see scenario_shell_end.

    # Endless output doesn't keep the terminal from responding.
    log = run_browser(None, ms=9000, extra={
        "UB_TEST_SHELL": BASH,
        **script((2000, "type", "yes flood\r"), (5000, "type", "\u0003"), (5500, "type", "echo after-$((6*7))\r"),
                 (8000, "screen", ""))})
    sc = screens(log)
    check("Ctrl-C stops endless output promptly, and the shell responds", sc and "after-42" in sc[-1], sc[-1][-300:] if sc else sc)

    # Typing exit closes that terminal (D53), exactly as its close button
    # does. The same steps are run twice, ending e1 once by typing exit and
    # once by the pane's close, and the two outcomes are compared. The
    # shell's PID, printed by the shell itself, is watched from outside the
    # browser while it still runs.
    close_run = exit_or_close("close")
    exit_run = exit_or_close("exit")
    for r in (close_run, exit_run):
        check(f"control ({r['how']}): the shell ran a command and reported its PID, which was running",
              r["pid"] is not None and r["alive_before"], (r["pid"], r["alive_before"]))
        check(f"control ({r['how']}): the browser was still running when the shell was observed",
              r["browser_running"], r["browser_running"])
    check("control: closing e1 stops it and shows e2",
          close_run["stopped"] == ["e1"] and close_run["final"] == ("e2", ["e2"]), (close_run["stopped"], close_run["final"]))
    check("control: closing the terminal ends its shell", close_run["gone_after"], close_run["proc"])
    check("typing exit logs the entry stopped", exit_run["stopped"] == ["e1"], exit_run["stopped"])
    check("typing exit changes the shown entry as close does",
          exit_run["final"] is not None and exit_run["final"] == close_run["final"], (exit_run["final"], close_run["final"]))
    check("after exit the entry stays listed", 'id = "e1"' in exit_run["nav"], exit_run["nav"])
    check("typing exit ends the shell process", exit_run["gone_after"], exit_run["proc"])
    last = exit_run["last_screen"]
    check("the old exit line isn't how exit ends: the shown screen is another entry's",
          last is not None and last["entry"] != "e1" and "shell has exited" not in last["text"], last)


def region_hash(wid, geometry):
    """A hash of the window's pixels in `geometry` (WxH+X+Y, window
    coordinates) as the display shows them now."""
    import hashlib
    shot = WORK / f"rg-{time.time_ns()}.png"
    env = {"DISPLAY": DISPLAY, "PATH": "/usr/bin:/bin"}
    subprocess.run(["import", "-window", str(wid), str(shot)], env=env, capture_output=True)
    raw = subprocess.run(["convert", str(shot), "-crop", geometry, "+repage", "rgb:-"], env=env,
                         capture_output=True).stdout
    return hashlib.sha256(raw).hexdigest() if raw else None


# The content area at the window's launch size, below the bar.
CONTENT_GEOMETRY = "1200x756+0+44"


def terminal_cursor_still():
    """The terminal's cursor doesn't blink. Observed on the display: with
    the terminal focused and idle, its area is read every 0.1 s for 3 s and
    must not change (xterm.js blinks every 0.6 s). The option itself can't be
    read through the page from here (the harness reads only the screen's
    text), so this is what is observed. Controls: keys typed from outside
    (xdotool) reach the terminal, so it has the keyboard focus (an unfocused
    xterm.js never blinks); the same reading sees the typing change the
    display; and the readings are taken."""
    seen = {"before": None, "after_typing": None, "idle": [], "wid": None}

    def drive():
        seen["wid"] = wid = window_id()
        time.sleep(2.5)
        seen["before"] = region_hash(wid, CONTENT_GEOMETRY)
        xdo("type", "--delay", "30", "echo focus-ok")
        time.sleep(0.8)
        seen["after_typing"] = region_hash(wid, CONTENT_GEOMETRY)
        end = time.time() + 3.0
        while time.time() < end:
            seen["idle"].append((round(time.time(), 2), region_hash(wid, CONTENT_GEOMETRY)))
            time.sleep(0.1)
    log = run_browser(None, ms=9000, during=drive, extra={"UB_TEST_SHELL": BASH, **script((8000, "screen", ""))})
    sc = screens(log)
    idle = [h for t, h in seen["idle"]]
    check("cursor: control: keys typed from outside reach the terminal (it has the focus)",
          sc and "echo focus-ok" in sc[-1], sc[-1][-200:] if sc else sc)
    check("cursor: control: the display reading sees the typing",
          seen["before"] and seen["after_typing"] and seen["before"] != seen["after_typing"], seen["wid"])
    check("cursor: control: the idle terminal was read at least 10 times over 3 s",
          len(idle) >= 10 and all(idle), len(idle))
    check("the terminal's cursor doesn't blink: the idle terminal's display doesn't change for 3 s",
          len(idle) >= 10 and len(set(idle)) == 1, f"{len(set(idle))} different images in {len(idle)} readings")


def proc_state(pid):
    """The state letter of `pid` from /proc, or None if it is gone."""
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0]
    except (FileNotFoundError, IndexError):
        return None


def exit_or_close(how):
    """Two terminals; e1 shown after e2; e1's shell prints its PID; then e1
    is ended by typing exit (`how` = "exit") or by the pane's close. Returns
    what was observed."""
    data = WORK / f"exit-{how}-{time.time_ns()}"
    end = (4600, "type", "exit\r") if how == "exit" else (4600, "pane", {"type": "close", "id": "e1"})
    seen = {"pid": None, "alive_before": False, "proc": [], "gone_after": False, "browser_running": False}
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
        **script((2000, "type", "printf 'SH%s=%s;RDY%s\\n' -PID $$ X\r"),
                 (2600, "screen", ""),
                 (3000, "pane", {"type": "new-terminal"}),
                 (3800, "pane", {"type": "show", "id": "e1"}),
                 end,
                 (7000, "screen", ""))})
    ev = events(log)
    arr = [e["detail"] for e in ev if e["event"] == "arrange"]
    sc = [e["detail"] for e in ev if e["event"] == "screen"]
    f = data / "navigator.toml"
    seen.update({
        "how": how,
        "stopped": [e["detail"]["entry"] for e in ev if e["event"] == "entry-stopped"],
        "final": (arr[-1]["shown"], sorted(arr[-1]["running"])) if arr else None,
        "last_screen": sc[-1] if sc else None,
        "nav": f.read_text() if f.exists() else "",
    })
    return seen


SHELL_END = ROOT / "tests" / "support" / "shell-end.sh"
# A bar notice that says the shell ended with an error: it names an error,
# the exit status, the signal, or that the shell couldn't start.
ERROR_NOTICE = re.compile(r"error|status|signal|exit code|exited with|couldn.t start|failed to start|killed", re.I)
NOT_AN_ADDRESS = "Not an address"


def shell_end_run(label, shell, pidfile=None):
    """One terminal, whose shell ends by itself. The steps after the end
    observe: the shown terminal's text (5.5 s), a bar notice that has nothing
    to do with the shell (typing a non-address, 5.7 s: a control that bar
    notices are seen at all), then the pane's New (6.2 s: a control that the
    browser still handles messages). Returns what was observed; `pre` is the
    events before New."""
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
        **script((2200, "screen", ""),
                 (5500, "screen", ""),
                 (5700, "bar", {"type": "navigate", "input": "hello"}),
                 (6200, "pane", {"type": "new-terminal"}),
                 (7200, "screen", ""))})
    ev = events(log)
    i_new = next((i for i, e in enumerate(ev) if e["event"] == "pane-message"
                  and "NewTerminal" in e["detail"]["message"]), None)
    pre = ev[:i_new] if i_new is not None else ev
    post = ev[i_new:] if i_new is not None else []
    i_end = next((i for i, e in enumerate(pre) if e["event"] in ("shell-exited", "shell-failed")
                  and e["detail"]["entry"] == "e1"), None)
    after_end = pre[i_end:] if i_end is not None else []
    arr = [e["detail"] for e in pre if e["event"] == "arrange"]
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
        # Claim 1: it closes as the close button does.
        la = r["last_arrange"]
        check(f"{label}: the terminal closes (entry stopped, not running, not shown)",
              r["stopped"] == ["e1"] and la is not None and "e1" not in la["running"] and la["shown"] != "e1",
              (r["stopped"], la))
        check(f"{label}: the closed entry stays listed", 'id = "e1"' in r["nav"], r["nav"])
        check(f"{label}: the dead terminal's text isn't shown afterwards", r["dead_screens"] == [], r["dead_screens"])
        if pf:
            check(f"{label}: the shell's process is gone", r["gone_after"], r["proc"])
        # Claim 2: an error gets a one-line notice; a clean exit none.
        if error:
            check(f"{label}: the bar shows a one-line notice that the shell ended with an error",
                  any(ERROR_NOTICE.search(n) and "\n" not in n for n in r["shell_notices"]), r["shell_notices"])
        else:
            check(f"{label}: no notice appears in the bar", r["shell_notices"] == [], r["shell_notices"])
        # Claim 3: no automatic replacement. Before New, only the launch
        # terminal was made; New makes exactly one more (whose shell ends
        # the same way, and isn't replaced either).
        check(f"{label}: no terminal is made automatically (only the launch one, through 6.2 s)",
              r["opened_pre"] == ["e1"], r["opened_pre"])
        check(f"control ({label}): the pane's New is handled afterwards and makes one terminal",
              r["new_handled"] and r["opened_post"][:1] == ["e2"], r["opened_post"])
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

    # The only terminal's shell ends at once; then an address is typed.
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
                      extra={"UB_TEST_SHELL": "/bin/true"})
    ev = events(log)
    i_end = next((i for i, e in enumerate(ev) if e["event"] in ("shell-exited", "shell-failed")
                  and e["detail"]["entry"] == "e1"), None)
    i_nav = next((i for i, e in enumerate(ev) if e["event"] == "chrome-message"
                  and "after-last-terminal" in e["detail"]["message"]), None)
    before_typing = ev[:i_nav] if i_nav is not None else ev
    arr = [e["detail"] for e in before_typing if e["event"] == "arrange"]
    opened = [e["detail"]["entry"] for e in ev if e["event"] == "entry-opened"]
    p = paths()
    # Controls: the terminal was opened, its shell really ended and the
    # browser stopped the entry; before the typing, the empty view showed
    # (nothing shown, nothing running); the window was found to type into.
    check("control (last terminal): the launch terminal opened", opened[:1] == ["e1"], opened)
    check("control (last terminal): its shell ended", i_end is not None,
          [e["event"] for e in ev][:20])
    check("control (last terminal): the entry stopped",
          any(e["event"] == "entry-stopped" and e["detail"]["entry"] == "e1" for e in ev), [])
    check("control (last terminal): the empty view showed before typing (nothing shown or running)",
          bool(arr) and arr[-1]["shown"] is None and arr[-1]["running"] == [], arr[-1:])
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
            **script((2000, "paste", "echo pasted-$((1+1))"),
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
            **script((2000, "paste", text), (3000, "type", "\r"), (3300, "type", "echo alive-$((3+4))\r"),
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
        **script((2000, "paste", big), (6000, "screen", ""))})
    sc = screens(log)
    pastes = [e["detail"] for e in events(log) if e["event"] == "paste"]
    check("a 100 KB paste is accepted", pastes and pastes[0]["accepted"] is True, pastes)
    check("and reaches the program whole", sc and f"GOT {len(big)}" in sc[-1], sc[-1][-200:] if sc else sc)


def scenario_pane_and_navigator():
    """M2: the menu button opens and closes the pane, which leaves nothing on
    screen when closed; New, show, close and delete; hidden pages keep
    running; the navigator survives relaunch."""
    # Click the menu button and the pane's "New terminal" button.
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
        xdo("mousemove", "--window", wid, "195", "70", "click", "1")
        time.sleep(1.5)
        screenshot("m2-new-terminal")
        xdo("mousemove", "--window", wid, "25", "22", "click", "1")
        time.sleep(1.0)
        px["after"] = window_pixels(wid, PANE_POINTS)
    log = run_browser(None, ms=9000, data_dir=data, extra={"UB_TEST_SHELL": BASH}, during=clicks)
    def content_fills(shot):
        # The pane's area shows exactly what the content area shows.
        return bool(shot) and shot[0] == shot[2] and shot[1] == shot[2]
    check("on screen, the content fills the window before the pane opens", content_fills(px.get("before")), px)
    check("on screen, the open pane covers its area", px.get("open") and px.get("before")
          and all(o != b for o, b in zip(px["open"][:2], px["before"][:2])), px)
    check("on screen, the closed pane leaves nothing: its area shows the content again",
          content_fills(px.get("after")), px)
    arr = [e["detail"] for e in events(log) if e["event"] == "arrange"]
    check("the menu button opens the pane", any(a["pane"] for a in arr), arr)
    check("the pane's New terminal makes and shows a second terminal",
          any(a["shown"] == "e2" for a in arr), [a["shown"] for a in arr])
    check("the menu button closes the pane, and the content takes the space",
          arr and arr[-1]["pane"] is False and arr[-1]["content"][0] == 0, arr[-1:])
    nav = (data / "navigator.toml").read_text()
    check("two terminals are saved", nav.count('kind = "terminal"') == 2, nav)

    # A hidden page keeps running; closing stops it; deleting removes it.
    reset_server_log()
    data = WORK / f"life-{time.time_ns()}"
    snap = {}

    def before_delete():
        # Between close (6.5 s) and delete (8.5 s): the closed entry is still
        # listed, so the delete check below can't pass for want of an entry.
        time.sleep(7.7)
        f = data / "navigator.toml"
        snap["nav"] = f.read_text() if f.exists() else ""
    log = run_browser(None, ms=11000, data_dir=data, during=before_delete, extra={
        "UB_TEST_SHELL": BASH,
        **script((1500, "bar", {"type": "navigate", "input": "localhost:8080/timer"}),
                 (3500, "pane", {"type": "show", "id": "e1"}),
                 (6500, "pane", {"type": "close", "id": "e2"}),
                 (8500, "pane", {"type": "delete", "id": "e2"}))})
    ev = events(log)
    t_hide = next((e["t"] for e in ev if e["event"] == "pane-message" and "Show" in e["detail"]["message"]), None)
    t_close = next((e["t"] for e in ev if e["event"] == "pane-message" and "Close" in e["detail"]["message"]), None)
    ticks = [e["t"] for e in server_log() if e["path"].startswith("/tick")]
    check("a typed address over the terminal makes a page entry", any(e["event"] == "entry-opened" and e["detail"]["entry"] == "e2" for e in ev), [])
    hidden = [t for t in ticks if t_hide and t_close and t_hide + 0.5 < t < t_close] if t_hide and t_close else []
    after = [t for t in ticks if t_close and t > t_close + 0.7]
    check("the page keeps running while hidden (3 s hidden)", len(hidden) >= 5, (len(hidden), t_hide, t_close))
    check("closing stops it", t_close is not None and after == [], len(after))
    stopped = [e for e in ev if e["event"] == "entry-stopped"]
    check("closing stops the entry's view", any(e["detail"]["entry"] == "e2" for e in stopped), stopped)
    nav = (data / "navigator.toml").read_text()
    check("a closed entry stays listed (saved before the delete)",
          'id = "e2"' in snap.get("nav", "") and "localhost:8080/timer" in snap.get("nav", ""), snap)
    check("deleting removes it from the navigator", "e2" not in nav and 'id = "e1"' in nav, nav)

    # A refused typed address makes no entry; closing the only terminal shows
    # a new one, and the old shell's last events don't reach it.
    data = WORK / f"refused-{time.time_ns()}"
    log = run_browser(None, ms=6000, data_dir=data, extra={
        "UB_TEST_SHELL": BASH,
        **script((1500, "bar", {"type": "navigate", "input": "http://public.test/"}),
                 (2500, "pane", {"type": "close", "id": "e1"}))})
    ev = events(log)
    opened = [e["detail"] for e in ev if e["event"] == "entry-opened"]
    nav = (data / "navigator.toml").read_text()
    # Positive control: the typed address was handled, and refused.
    check("the typed address was refused with a notice",
          any(e["event"] == "address" and e["detail"]["notice"].startswith("Refused: plain HTTP") for e in ev), [])
    check("a typed address the policy refuses makes no entry",
          not any(o["kind"] == "page" for o in opened) and 'kind = "page"' not in nav, (opened, nav))
    arr = [e["detail"] for e in ev if e["event"] == "arrange"]
    check("closing the only terminal shows a new one, not the closed one",
          arr and arr[-1]["shown"] == "e2" and arr[-1]["running"] == ["e2"], arr[-1:])
    exited = [e for e in ev if e["event"] == "shell-exited"]
    stale = [e["detail"]["key"] for e in ev if e["event"] == "stale-event"]
    # Positive control: the closed shell's exit did happen, and was dropped.
    check("the closed shell's exit arrives and is dropped as stale", any(k.startswith("e1#") for k in stale), stale)
    check("the closed shell's exit doesn't reach its replacement", exited == [], exited)

    # The same entry closed and opened again at once: the old shell's exit
    # arrives after the new view exists under the same entry id, and must
    # not end the new one (events are keyed by view generation). Observed on
    # the new terminal's screen: it still runs commands.
    data = WORK / f"reopen-{time.time_ns()}"
    log = run_browser(None, ms=6000, data_dir=data, extra={
        "UB_TEST_SHELL": BASH,
        **script((2500, "pane", {"type": "new-terminal"}),
                 (3000, "pane", {"type": "close", "id": "e1"}),
                 (3000, "pane", {"type": "show", "id": "e1"}),
                 (4000, "type", "echo again-$((3*3))\r"),
                 (5000, "screen", ""))})
    ev = events(log)
    sc = [e["detail"] for e in ev if e["event"] == "screen"]
    stale = [e["detail"]["key"] for e in ev if e["event"] == "stale-event"]
    opened = [e["detail"]["entry"] for e in ev if e["event"] == "entry-opened"]
    check("closing and reopening an entry starts a new view for it", opened.count("e1") == 2, opened)
    check("the old view's shell exit is dropped as stale", any(k.startswith("e1#") for k in stale), stale)
    check("the reopened terminal still runs commands",
          sc and sc[-1]["entry"] == "e1" and "again-9" in sc[-1]["text"].replace("echo again-$((3*3))", "")
          and "shell has exited" not in sc[-1]["text"], sc[-1:])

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
    titles = [x["title"] for e in ev if e["event"] == "pane" for x in e["detail"]["entries"]]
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
    check("its last title is saved", 'title = "Title 50"' in nav, nav)

    # Relaunch: the navigator and its order survive; the terminal is shown;
    # no page loads until clicked.
    data = WORK / f"relaunch-{time.time_ns()}"
    run_browser(None, ms=6000, data_dir=data, extra={
        "UB_TEST_SHELL": BASH,
        **script((1500, "bar", {"type": "navigate", "input": "localhost:8080/first-page"}),
                 (3000, "pane", {"type": "new-terminal"}),
                 (4000, "pane", {"type": "new-page"}))})
    saved = (data / "navigator.toml").read_text()
    reset_server_log()
    log = run_browser(None, ms=4000, data_dir=data, extra={"UB_TEST_SHELL": BASH})
    again = (data / "navigator.toml").read_text()
    arr = [e["detail"] for e in events(log) if e["event"] == "arrange"]
    check("the saved page entry holds its address", "http://localhost:8080/first-page" in saved, saved)
    check("the navigator survives relaunch in its order", saved == again and saved.index("e1") < saved.index("e2") < saved.index("e3"), again)
    check("the terminal is shown at relaunch", arr and arr[0]["shown"] == "e1" and arr[0]["running"] == ["e1"], arr[:1])
    check("no page loads until clicked", "/first-page" not in paths(), paths())
    # Positive control: clicking the saved page loads it.
    reset_server_log()
    run_browser(None, ms=4000, data_dir=data, extra={
        "UB_TEST_SHELL": BASH, **script((1500, "pane", {"type": "show", "id": "e2"}))})
    check("the saved page loads when clicked", "/first-page" in paths(), paths())

    # A damaged navigator file is kept aside and the browser starts.
    data = WORK / f"damaged-{time.time_ns()}"
    data.mkdir()
    (data / "navigator.toml").write_text("version = 1\n[[entry]]\nid = 7\n")
    log = run_browser(None, ms=3500, data_dir=data, extra={"UB_TEST_SHELL": BASH})
    ev = events(log)
    kept = list(data.glob("navigator.toml.damaged-*"))
    panes = [e["detail"] for e in ev if e["event"] == "pane"]
    check("a damaged navigator file is kept aside", len(kept) == 1 and "id = 7" in kept[0].read_text(), kept)
    check("the browser starts with a terminal and says so once", panes and "couldn't be read" in panes[0]["notice"]
          and any(a["shown"] == "e1" for a in [e["detail"] for e in ev if e["event"] == "arrange"]), panes[:1])


def file_stat(f):
    """What a rewrite of `f` changes, observed from outside the browser: the
    browser renames a new file over the old one, so a rewrite gives a new
    inode (or, if the number is reused, new times)."""
    try:
        s = os.stat(f)
        return (s.st_ino, s.st_mtime_ns, s.st_ctime_ns)
    except FileNotFoundError:
        return None


def scenario_navigator_writes():
    """The navigator file is written only when something it holds changes:
    showing and closing entries don't rewrite it; deleting one does; exit
    with nothing pending doesn't."""
    data = WORK / f"writes-{time.time_ns()}"
    f = data / "navigator.toml"
    ms = 11500
    polls = []  # (wall time, stat), taken while the browser runs

    def poll():
        end = time.time() + ms / 1000 + 3
        while time.time() < end:
            polls.append((time.time(), file_stat(f)))
            time.sleep(0.05)
    log = run_browser(None, ms=ms, data_dir=data, during=poll, extra={
        "UB_TEST_SHELL": BASH,
        **script((1500, "bar", {"type": "navigate", "input": "localhost:8080/download-page"}),  # e2, a page
                 (2500, "pane", {"type": "new-terminal"}),                                      # e3
                 # quiet: the page's own title, from ~1.7 s, is written with
                 # the new terminal at 2.5 s (a user action that saves)
                 (5000, "pane", {"type": "show", "id": "e2"}),
                 (5500, "pane", {"type": "show", "id": "e1"}),
                 (6000, "pane", {"type": "show", "id": "e3"}),
                 # 1.5 s quiet
                 (7500, "pane", {"type": "close", "id": "e2"}),
                 (8000, "pane", {"type": "close", "id": "e1"}),
                 # 1.5 s quiet
                 (9500, "pane", {"type": "delete", "id": "e2"}))})
    final = file_stat(f)
    ev = events(log)

    def first(kind):
        return next((e["t"] for e in ev if e["event"] == "pane-message" and e["detail"]["message"].startswith(kind)), None)
    t_show, t_close, t_delete = first("Show"), first("Close"), first("Delete")

    def changes(a, b):
        """Rewrites seen between wall times a and b: stat changes from the
        last poll before a."""
        before = [s for t, s in polls if t < a]
        inside = [s for t, s in polls if a <= t < b]
        if not before or not inside:
            return None
        seen, n = before[-1], 0
        for s in inside:
            if s != seen:
                n, seen = n + 1, s
        return n

    # Positive controls: the timeline happened as scripted, the polls cover
    # it, and the file was settled before the shows.
    check("the show, close and delete messages arrived in order",
          t_show and t_close and t_delete and t_show < t_close < t_delete, (t_show, t_close, t_delete))
    ok = bool(t_show and t_close and t_delete)
    check("the file existed and was polled through the run",
          ok and polls and polls[0][0] < t_show and polls[-1][0] > t_delete + 1.0
          and all(s is not None for t, s in polls if t > t_show - 1.0), (len(polls),))
    check("the file was quiet for 1 s before the shows (a settled baseline)",
          ok and changes(t_show - 1.0, t_show) == 0, changes(t_show - 1.0, t_show) if ok else None)
    arr = [(e["t"], e["detail"]) for e in ev if e["event"] == "arrange"]
    shown = [a["shown"] for t, a in arr if ok and t_show <= t < t_close]
    check("showing really changed the shown entry (e2, e1, e3)",
          [s for i, s in enumerate(shown) if i == 0 or s != shown[i - 1]][:3] == ["e2", "e1", "e3"], shown)
    stopped = [e["detail"]["entry"] for e in ev if e["event"] == "entry-stopped" and ok and t_close <= e["t"] < t_delete]
    check("closing really stopped e2 and e1", "e2" in stopped and "e1" in stopped, stopped)
    running = [a["running"] for t, a in arr if ok and t_close <= t < t_delete]
    check("the closed entries are no longer running", running and sorted(running[-1]) == ["e3"], running[-1:])

    # The claim.
    n = changes(t_show, t_close) if ok else None
    check("showing entries doesn't rewrite navigator.toml (1.5 s quiet after)", n == 0, f"{n} rewrites")
    n = changes(t_close, t_delete) if ok else None
    check("closing entries doesn't rewrite navigator.toml (1.5 s quiet after)", n == 0, f"{n} rewrites")
    # Positive control: the same observation sees a change that must be saved.
    n = changes(t_delete, t_delete + 1.5) if ok else None
    check("deleting an entry does rewrite navigator.toml (seen the same way)", n and n >= 1, f"{n} rewrites")
    last = polls[-1][1] if polls else None
    check("exit with nothing pending doesn't rewrite it", final is not None and final == last, (last, final))
    nav = f.read_text() if f.exists() else ""
    check("the final file lists e1 and e3, both terminals, and not the deleted page",
          'id = "e1"' in nav and 'id = "e3"' in nav and "e2" not in nav
          and nav.count('kind = "terminal"') == 2 and 'kind = "page"' not in nav, nav)
    # Positive control for exit: a page's title, set about a second before
    # exit with no user action after it, is in the file after it (written at
    # quit).
    data2 = WORK / f"writes-exit-{time.time_ns()}"
    run_browser(None, ms=2600, data_dir=data2, extra={
        "UB_TEST_SHELL": BASH,
        **script((1500, "bar", {"type": "navigate", "input": "localhost:8080/download-page"}))})
    nav2 = (data2 / "navigator.toml").read_text() if (data2 / "navigator.toml").exists() else ""
    check("a page title set just before exit is in the file after it",'title = "download"' in nav2, nav2)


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
        return t_of(ev, lambda e: e["event"] == "pane" and any(x["title"] == LATE for x in e["detail"]["entries"]))

    # 1. A following user action writes it.
    data = WORK / f"late-title-{time.time_ns()}"
    f = data / "navigator.toml"
    ms = 10000
    polls = []
    log = run_browser(None, ms=ms, data_dir=data, during=lambda: poll_file(f, time.time() + ms / 1000 + 3, polls), extra={
        "UB_TEST_SHELL": BASH,
        **script((1500, "bar", {"type": "navigate", "input": "localhost:8080/late-title"}),  # e2; the page
                 # sets its title 1.5 s after it loads, about 3.2 s
                 (7500, "pane", {"type": "new-terminal"}))})                            # e3: a user action
    ev = events(log)
    t_typed = t_of(ev, lambda e: e["event"] == "chrome-message" and "late-title" in e["detail"]["message"])
    t_title = title_seen(ev)
    t_new = t_of(ev, lambda e: e["event"] == "pane-message" and "NewTerminal" in e["detail"]["message"])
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
# The first entry in the open pane: the pane starts below the bar (44 px);
# its buttons take 53 px, the list's padding 8 px, and a row is 40 px tall.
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
        xdo("key", "x")  # to the focused view: the terminal, shown at launch

    term = notice_pixel_run(
        "terminal", TERMINAL_NOTICE_POINT, (2000, "paste", "echo one\necho two"),
        lambda e: e["event"] == "paste" and e["detail"]["accepted"] is False,
        type_key, hold=7.0)
    check_run("terminal (refused paste)", term, 7.0)

    # The bar's notice also goes with a user action in the side pane: a
    # click on an entry there. The pane is opened by the script before the
    # notice (as the bar's menu message, so no click in the bar is made), and
    # the click selects the first entry, the launch terminal e1. Control: the
    # click reached the pane (its show message is logged after the notice),
    # and nothing was clicked in the bar.
    def click_pane_entry(wid):
        xdo("mousemove", "--window", wid, *PANE_FIRST_ENTRY, "click", "1")

    pane = notice_pixel_run(
        "bar-pane-click", BAR_NOTICE_POINT, (2500, "bar", {"type": "navigate", "input": "http://public.test/"}),
        lambda e: e["event"] == "address" and e["detail"]["notice"].startswith("Refused: plain HTTP"),
        click_pane_entry, hold=4.0, setup=[(1500, "bar", {"type": "toggle-pane"})])
    ev = pane["events"]
    t_notice = pane["t_notice"]
    arr = [e["detail"] for e in ev if e["event"] == "arrange"]
    shows = [e["detail"]["message"] for e in ev if e["event"] == "pane-message"
             and t_notice is not None and e["t"] > t_notice and "Show" in e["detail"]["message"]]
    bar_msgs = [e["detail"]["message"] for e in ev if e["event"] == "chrome-message"
                and t_notice is not None and e["t"] > t_notice]
    check("bar notice, pane click: control: the pane was open", any(a["pane"] for a in arr), arr[-1:])
    check("bar notice, pane click: control: the click reached the pane (it selected e1)",
          any('"e1"' in m for m in shows), shows)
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
        **script((1500, "bar", {"type": "navigate", "input": "localhost:8080/commit-first"}),   # e2, a page
                 (4000, "bar", {"type": "navigate", "input": "localhost:8080/commit-second"}),  # on e2, shown
                 # 3 s with no action
                 (7000, "pane", {"type": "new-terminal"}),  # e3: a user action that saves
                 (8000, "pane", {"type": "show", "id": "e2"}),
                 (9500, "bar", {"type": "back"}))})
    ev = events(log)

    def t_of(pred):
        return next((e["t"] for e in ev if pred(e)), None)

    def page_url(text):
        import tomllib
        try:
            entries = tomllib.loads(text).get("entry", []) if text else []
        except tomllib.TOMLDecodeError:
            return None
        return next((e.get("url") for e in entries if e.get("id") == "e2"), None)

    t_typed = t_of(lambda e: e["event"] == "chrome-message" and "commit-second" in e["detail"]["message"])
    t_commit2 = t_of(lambda e: e["event"] == "page-load" and e["detail"]["started"]
                     and e["detail"]["url"] == SECOND)
    t_new = t_of(lambda e: e["event"] == "pane-message" and "NewTerminal" in e["detail"]["message"])
    t_back = t_of(lambda e: e["event"] == "chrome-message" and e["detail"]["message"] == "Back")
    t_commit1 = t_of(lambda e: e["event"] == "page-load" and e["detail"]["started"]
                     and e["detail"]["url"] == FIRST and t_back is not None and e["t"] > t_back)
    t_exit = t_of(lambda e: e["event"] == "exit")
    at = lambda a, b: [page_url(txt) for t, st, txt in polls if a is not None and b is not None and a <= t < b]

    # Typed on the page already shown. Controls: the timeline happened (the
    # typed address committed with 2 s and more of quiet before the next
    # action), it loaded in e2 (no new entry), and before it was typed the
    # file held the first address, not the second.
    ok = bool(t_typed and t_commit2 and t_new and t_commit2 + 2.0 < t_new)
    check("user nav: control: the typed address committed on the shown page, 2 s before the next action",
          ok and "/commit-second" in paths(), (t_typed, t_commit2, t_new))
    opened_before_new = [e["detail"]["entry"] for e in ev if e["event"] == "entry-opened"
                         and t_new is not None and e["t"] < t_new]
    check("user nav: control: the typed address made no new entry (it loaded in e2)",
          opened_before_new == ["e1", "e2"], opened_before_new)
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
                seen["title"] = any(e["event"] == "pane" and any(x["title"] == LATE for x in e["detail"]["entries"])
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


def cursor_escape_run(command):
    """One terminal: the shell runs `command` (a printf of cursor escapes),
    then '#' is typed from outside (xdotool) as the focus control, and the
    idle terminal area is read every 0.1 s for 3 s. Returns the readings and
    the screen's text at the end."""
    seen = {"idle": [], "wid": None}

    def drive():
        seen["wid"] = wid = window_id()
        time.sleep(3.0)
        xdo("type", "--delay", "30", "#")
        time.sleep(0.8)
        end = time.time() + 3.0
        while time.time() < end:
            seen["idle"].append(region_hash(wid, CONTENT_GEOMETRY))
            time.sleep(0.1)
    log = run_browser(None, ms=9000, during=drive, extra={
        "UB_TEST_SHELL": BASH, **script((2000, "type", command + "\r"), (8000, "screen", ""))})
    sc = screens(log)
    seen["screen"] = sc[-1] if sc else ""
    return seen


def scenario_cursor_escapes():
    """The cursor stays steady even when a program asks for blinking:
    ESC[n q with n = 0, 1, 3 or 5 (blinking shapes) and ESC[?12h (blink
    on). The shape may still change. Each case is paired with a control run
    whose command is the same length but asks for a steady cursor of another
    shape, so the two runs' screens differ only in the cursor: if any idle
    image of the case differs from the control's, the escape reached the
    terminal (its shape changed). ESC[?12h changes no shape, so its case
    also sets a steady bar first (ESC[6 q), against a steady block."""
    cases = [  # (label, asks for blinking, steady control of another shape)
        ("ESC[0 q (blinking block)", r"printf '\033[0 q'", r"printf '\033[4 q'"),
        ("ESC[1 q (blinking block)", r"printf '\033[1 q'", r"printf '\033[4 q'"),
        ("ESC[3 q (blinking underline)", r"printf '\033[3 q'", r"printf '\033[2 q'"),
        ("ESC[5 q (blinking bar)", r"printf '\033[5 q'", r"printf '\033[2 q'"),
        ("ESC[?12h (blink on, after a steady bar)", r"printf '\033[6 q\033[?12h'", r"printf '\033[2 q\033[?12l'"),
    ]
    controls = {}
    for label, case, control in cases:
        if control not in controls:
            controls[control] = cursor_escape_run(control)
        c = controls[control]
        r = cursor_escape_run(case)
        for name, x in (("control run", c), ("case", r)):
            check(f"cursor {label}: {name}: keys typed from outside reached the terminal after the printf",
                  re.search(r"[$#] #\s*$", x["screen"]) is not None and "printf" in x["screen"], x["screen"][-200:])
            check(f"cursor {label}: {name}: the idle terminal was read at least 10 times",
                  len(x["idle"]) >= 10 and all(x["idle"]), len(x["idle"]))
        check(f"cursor {label}: control: the steady control run's display doesn't change",
              len(set(c["idle"])) == 1, f"{len(set(c['idle']))} different images")
        check(f"cursor {label}: control: the escape reached the terminal (the cursor differs from the control's)",
              c["idle"] and r["idle"] and any(h != c["idle"][0] for h in r["idle"]), [])
        check(f"cursor stays steady after {label}: the idle display doesn't change for 3 s",
              len(r["idle"]) >= 10 and len(set(r["idle"])) == 1,
              f"{len(set(r['idle']))} different images in {len(r['idle'])} readings")


def scenario_signal_at_startup():
    """A termination signal during startup still exits cleanly: with a
    fresh data folder, SIGTERM is sent to the browser's process 0.05, 0.1,
    0.2 and 0.4 s after it starts (when its process is first seen), and its
    exit status must be 0 each time. Timed from outside; whether the file
    was written is reported, not checked (at the earliest points there may
    be nothing to save yet)."""
    import signal as sigmod
    for delay in [0.05, 0.1, 0.2, 0.4]:
        data = WORK / f"sig-start-{time.time_ns()}"
        log = WORK / f"events-{time.time_ns()}.log"
        env = clean_env({"UB_TEST_LOG": str(log), "UB_DATA_DIR": str(data), "UB_TEST_SHELL": BASH,
                         "UB_EXIT_AFTER_MS": "60000"})
        proc = subprocess.Popen(["dbus-run-session", "--", str(BIN)], env=env, cwd=str(WORK),
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        seen = {"pid": None, "sent_after": None, "code": None, "secs": None}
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
                time.sleep(0.005)
            t_seen = time.time()
            if seen["pid"]:
                time.sleep(max(0, t_seen + delay - time.time()))
                seen["sent_after"] = round(time.time() - t_seen, 3)
                os.kill(seen["pid"], sigmod.SIGTERM)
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
        ev = [e["event"] for e in events(log)]
        stage = "rules installed" if "content-rules-installed" in ev else "before the rules were installed"
        saved = (data / "navigator.toml").exists()
        check(f"SIGTERM {delay} s into startup: control: the browser's process was found and signalled",
              seen["pid"] is not None and seen["sent_after"] is not None, seen)
        check(f"SIGTERM {delay} s into startup: the browser exits",
              seen["secs"] is not None, seen)
        check(f"SIGTERM {delay} s into startup: it exits cleanly (status 0)", seen["code"] == 0,
              f"status {seen['code']}, sent {seen['sent_after']} s after start, {stage}, navigator.toml written: {saved}")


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
        "UB_TEST_SHELL": BASH, **script((2000, "type", "echo hook-$((1+1))\r"), (3000, "screen", ""))})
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


SCENARIOS = {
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
    "cursor-escapes": scenario_cursor_escapes,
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
    "persistence": scenario_persistence,
    "isolation": scenario_store_isolation,
    "address": scenario_address_field,
    "chrome-lock": scenario_chrome_lock,
    "ui": scenario_ui,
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
