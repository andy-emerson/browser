#!/usr/bin/env python3
"""Integration checks for Untitled Browser on Linux.

Runs the real browser under a virtual display (Xvfb) against the test server
in tests/support/server.py, and checks what the server received and what the
browser logged (UB_TEST_LOG). Requires root, Xvfb, xdotool, ImageMagick
`import`, dbus-run-session, and the test certificate set up by
tests/support/setup-linux.sh.

Usage: tests/integration/run.py [scenario ...]   (default: all)
Exits non-zero if any check fails. Screenshots and crash logs go to the
run's own artifacts folder, which the run prints: kept (moved to
/tmp/ub-artifacts/<run>) if a check failed, removed if all passed. Set
$UB_ARTIFACTS to choose the folder; it is then always kept. Callers need no lock: run it as it is, as many
times at once as wanted, alongside builds and `cargo test`.

The browser's test hooks (UB_TEST_SCRIPT, UB_EXIT_AFTER_MS and the rest) are
built only with the Cargo feature `test-hooks`. So the suite first builds the
plain binary and copies it into the run's own folder (for the `test-hooks`
scenario, which checks that it ignores the hooks), then builds the binary
with the feature, which every scenario runs, and copies it there too. It
also builds and copies the T1 spike's drag source
(examples/spike_pane_drag.rs), a second program the outside-drops
scenario drags text from, and the drop receiver
(examples/drop_receiver.rs), a second program the drag-out scenario
drags onto. The M5 scenarios (upload, clipboard,
permissions) also need xclip.

Runs are isolated, so two can't collide. The builds come first, each run's
builds and copies under one build lock (BUILD_LOCK), so a run copies the
binaries it built, and the scenarios run the copies, so another build can't
change them mid-run. Then the run waits for one of two slots (SLOTS: two at most, as the machine has two cores and some
scenarios have timing windows) and moves into its own network and mount
namespaces: its own loopback with its own test server on 8080 and 8443, its
own /etc/hosts holding the test hosts' line (public.test, other.test and a
long look-alike name, all 127.0.0.1), and its own Xvfb, with its own X
socket folder.

At launch the browser shows the empty view (D54): nothing is selected and
nothing runs. So a scenario that needs a terminal makes one first, with the
bar's `new` (M5 T13) and then the launcher's Terminal button (D118; make_terminal,
new_terminal), and one that types an address with nothing selected gets a
new page row (UB_START_URL does the same).

Ids: the navigator gives a new page its id before its row, so in a run that
starts with no rows the first New (or typed address) makes page e1 in row
e2, the next page e3 in row e4, and so on. Pane messages name rows by row id
(`select`, `move`, `unpair`, `pair`'s `row`) and pages by page id (`close`,
`pair`'s `page`). The test log's `entry` fields hold page ids.

The test-log events the scenarios read are listed under "M3: test-log
events" below.

The harness's own waits are on events only: what the browser logs, what
the test server is asked for, a file written, a process ending, the X
server's reports of windows, redraws and the clipboard's owner
(tests/support/waiting.py, and "waiting" below). A wait's deadline only
ends a wait that has failed. The sleeps left are each the subject of
their check, and say so where they are: a notice that must still show
after a while, a signal sent a given time after the handler exists, and
watch_on, which keeps a run going for a check that something never
happens or that nothing changes: spans of quiet in which nothing must be
written (navigator-writes, page-changes, user-navigation-saves), and
spans in which no request, commit, key, message, window, full screen,
respawned terminal or second report must come, in most of the converted
runs. Each such span is at least the one the run gave at commit 54ff932,
from the same moment, and its comment names that span.

Most runs take their steps live (UB_TEST_STEPS, the Steps class): the
harness sends each step once it has seen what the step must follow, and
ends the run with an `exit` step (or a SIGTERM, stop_after) once its drive
has seen what the checks need. A few runs are still paced by the
browser's own clock (UB_EXIT_AFTER_MS), each because the time is what its
checks observe, and each says so where it is: runs in which something
must never happen from the start, with no step of the harness's to watch
from (navigation's refused cases, the local frame in redirects-frames,
the pop-up without a click, public-to-local, the cookie
run's writes, the script that runs as its page commits, a relaunch that
must start nothing); and test-hooks, whose subject is the exit time
itself. On a slow enough machine such a run's time can run out before a
drive has done ("the browser ended first").
"""
import contextlib
import fcntl
import json
import re
import os
import signal
import shutil
import subprocess
import urllib.parse
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "support"))
import waiting  # noqa: E402  (tests/support/waiting.py)
TARGET = Path(os.environ.get("CARGO_TARGET_DIR", ROOT / "target"))
BUILT_BIN = TARGET / "debug" / "untitled-browser"
TEST_HOOKS_FEATURE = "test-hooks"
BUILT_DRAG_SOURCE = TARGET / "debug" / "examples" / "spike_pane_drag"
BUILT_DROP_RECEIVER = TARGET / "debug" / "examples" / "drop_receiver"
CERT_DIR = Path(os.environ.get("UB_TEST_CERTS", "/home/claude/testenv"))
DISPLAY = None  # set by start_display()
SLOTS = [Path("/home/claude/.ub-integration.slot1"), Path("/home/claude/.ub-integration.slot2")]
BUILD_LOCK = Path("/home/claude/.ub-integration.build")
LONG_HOST = "accounts.google.com.signin.v3.challenge.0123456789abcdef0123456789abcdef.public.test"
HOSTS_LINE = f"127.0.0.1 public.test other.test {LONG_HOST}\n"

WORK = Path(tempfile.mkdtemp(prefix="ub-it-"))
SERVER_LOG = WORK / "server.log"
# The run's own copies of what it runs, so a build elsewhere can't change them.
BIN = WORK / "untitled-browser"
PLAIN_BIN = WORK / "untitled-browser-plain"
DRAG_SOURCE = WORK / "spike_pane_drag"
DROP_RECEIVER = WORK / "drop_receiver"
ART = Path(os.environ.get("UB_ARTIFACTS", WORK / "artifacts"))
results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail and not ok else ""))


# ------------------------------------------------------------ waiting
#
# The harness waits only on events (tests/support/waiting.py): a file
# written (inotify), a process ending (its pidfd), the X server reporting a
# window or a redraw, a process's output. Each wait has a deadline, WAIT
# seconds unless a wait names its own, but the deadline only ends a wait
# that has already failed: it is reported as a failed check naming what was
# waited for, and the caller goes on to its own checks, which then fail
# too. A wait whose condition comes true ends at once. No wait of the
# harness's is paced by a clock, and no deadline decides that anything
# passed. (The few runs still paced by the browser's own clock are listed
# in the module's docstring.)

WAIT = int(os.environ.get("UB_WAIT", 30))
XCONN = None  # the run's X connection (waiting.X), set by start_display()


def wait_until(cond, what, timeout=WAIT, files=(), pids=(), x=False, sources=(), alive=None):
    """Waits for `cond()` to be true and returns its value. It is checked
    first, then again each time one of the sources reports something:
    `files` (paths of files or folders, through inotify; by default the
    run folder WORK, where the browsers' test logs and the server's log
    are written), `pids` (processes, by their end), `x` (the X server's
    window and drawing reports) and any other `sources`. With `alive` (a
    process), the wait also ends, failed, if that process ends first. If
    `timeout` seconds pass first, a failed check says what was waited for,
    and None is returned."""
    watches = waiting.Files(*(files or [WORK]))
    ends = [waiting.Exit(p) for p in pids if p]
    xs = [XCONN] if x and XCONN else []
    end = waiting.Exit(alive.pid) if alive else None
    if xs:
        XCONN.drain()
    gone = []

    def done():
        v = cond()
        if not v and end and end.ended():
            gone.append(True)
            return True
        return v
    try:
        v = waiting.wait(done, timeout, [watches, *ends, *xs, *sources, *([end] if end else [])])
    finally:
        watches.close()
        for e in ends + ([end] if end else []):
            e.close()
    if gone:
        check(f"waited for {what}", False, "the browser ended first")
        return None
    if not v:
        check(f"waited for {what}", False, f"not seen within {timeout} s")
    return v


def wait_proc(proc, what, timeout=WAIT):
    """Waits for the process `proc` (a Popen) to end, through its pidfd, and
    returns its exit status; None, with a failed check, if it is still
    running after `timeout` seconds."""
    with waiting.Exit(proc.pid) as e:
        ended = waiting.wait(e.ended, timeout, [e])
    if not ended:
        check(f"waited for {what} to end", False, f"still running after {timeout} s")
        return None
    return proc.wait()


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
        # No system bus unless a scenario gives one (logind-wake): gio would
        # otherwise find the host's own at /run/dbus/system_bus_socket.
        "DBUS_SYSTEM_BUS_ADDRESS": "unix:path=" + str(WORK / "no-system-bus"),
    }
    env.update(extra)
    (WORK / "run").mkdir(mode=0o700, exist_ok=True)
    return env


def server_log():
    """The server's log: one entry per request. A last line without its
    newline is one being written, and is left out (a wait is woken again
    when it is finished)."""
    if not SERVER_LOG.exists():
        return []
    lines = SERVER_LOG.read_text().split("\n")[:-1]
    return [json.loads(l) for l in lines if l.strip()]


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


_EVENTS = {}  # log path -> (its stat when read, its events)


def events(log):
    """The events in `log`, a file the browser may still be writing. A last
    line without its newline is one being written, and is left out: a wait
    for an event is woken again when the browser finishes writing it, and a
    read after the browser has ended sees the file whole. Every complete
    line must be JSON: a bad one still raises. The parse is kept while the
    file is unchanged (same inode, size and modification time), so a wait
    woken by some other file reads nothing again."""
    try:
        st = os.stat(log)
    except FileNotFoundError:
        return []
    key = (st.st_ino, st.st_size, st.st_mtime_ns)
    kept = _EVENTS.get(str(log))
    if kept and kept[0] == key:
        return list(kept[1])
    text = Path(log).read_text()
    lines = text.split("\n")
    if not text.endswith("\n"):
        lines = lines[:-1]  # the unfinished last line
    ev = [json.loads(l) for l in lines if l.strip()]
    for e in ev:
        if isinstance(e.get("detail"), dict):
            e["detail"] = Fields(e["detail"])
    _EVENTS[str(log)] = (key, ev)
    return list(ev)


def launch(extra, binary=None, data_dir=None, ms=None, cwd=None, err=None):
    """Starts the browser (BIN, or `binary`) under dbus-run-session in its own
    session, with a clean environment, its test log and data folder, and
    `extra`; its stderr goes to `err` if given. With `ms`, the browser exits
    by itself that many milliseconds after start (UB_EXIT_AFTER_MS); with
    None (the default) it has no exit time, and is ended from outside (a
    live `exit` step, a signal). Returns (the process, the test log's
    path)."""
    log = WORK / f"events-{time.time_ns()}.log"
    env = clean_env({
        "UB_TEST_LOG": str(log),
        "UB_DATA_DIR": str(data_dir or (WORK / f"data-{time.time_ns()}")),
        "UB_EXIT_AFTER_MS": str(ms) if ms is not None else None,
        **extra,
    })
    env = {k: v for k, v in env.items() if v is not None}  # an extra of None unsets a variable
    proc = subprocess.Popen(["dbus-run-session", "--", str(binary or BIN)], env=env, cwd=cwd or str(WORK),
                            stdout=subprocess.DEVNULL, stderr=open(err, "w") if err else subprocess.DEVNULL,
                            start_new_session=True)
    CURRENT.update(log=log, proc=proc)
    LAUNCHED.append(proc)
    return proc, log


CURRENT = {}  # the latest launch: its test log and its process
LAUNCHED = []  # every launch, so that none outlives the harness (see main)


class Steps:
    """The browser's live steps (UB_TEST_STEPS, main.md "Live steps"): a
    FIFO the harness writes one step to, `[target, message]`, whenever what
    the step must follow has been seen. The harness holds the FIFO open for
    reading and writing, so neither its writes nor the browser's open wait
    for the other end; the writes don't block either (O_NONBLOCK): a step
    the pipe has no room for is written as room comes, and if none comes
    within WAIT seconds (the browser has stopped reading) a failed check
    says so and the pipe is closed (see send), rather than the harness
    hanging. `exit` ends the browser as
    its exit time would (saving, logging "exit")."""

    def __init__(self):
        self.path = WORK / f"steps-{time.time_ns()}"
        os.mkfifo(self.path)
        self.fd = os.open(self.path, os.O_RDWR | os.O_NONBLOCK)

    def env(self):
        return {"UB_TEST_STEPS": str(self.path)}

    def send(self, target, message=None):
        """Sends a step, all of it (a write may take part of it); returns
        the time it was sent. If the pipe stays full for WAIT seconds (the
        browser has stopped reading), a failed check says so and the pipe
        is closed. The bytes of the step already written stay in the pipe;
        with the harness's end closed (its only writer), the browser's
        reader, if it reads again, gets them and then the end of its input:
        the part of a line before the end isn't a valid step and is
        ignored (main.md, "Live steps"), and the reader stops. Every later
        step then fails loudly (a failed check each) rather than being
        lost."""
        import select
        t = time.time()
        if self.fd is None:
            check(f"the step {target!r} sent: the steps' pipe was closed after an earlier step stalled", False)
            return t
        data = (json.dumps([target, message]) + "\n").encode()
        deadline = time.monotonic() + WAIT
        while data:
            try:
                data = data[os.write(self.fd, data):]
            except BlockingIOError:
                left = deadline - time.monotonic()
                if left <= 0 or not select.select([], [self.fd], [], left)[1]:
                    check(f"waited for the browser to read the step {target!r}", False,
                          f"the pipe stayed full for {WAIT} s; closed")
                    self.close()
                    break
        return t

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None


def stop(proc, first=15):
    """Ends a launch that is still running (`first`, SIGTERM by default, to
    its session, then SIGKILL), and waits for its window to go. A scenario
    whose check reads the files after a signal of its own passes 9, so the
    browser can't save on the way out."""
    if proc.poll() is None:
        os.killpg(proc.pid, first)
        if wait_proc(proc, "the browser, after its signal", 10) is None:
            os.killpg(proc.pid, 9)
            wait_proc(proc, "the browser, after SIGKILL", 10)
    no_window()


def no_window():
    """Waits for the X server to have no window named Untitled Browser: a
    browser that has ended has its windows destroyed once the X server sees
    its connection close, which it reports."""
    wait_until(lambda: not xdo("search", "--name", "Untitled Browser"), "the browser's window to go", x=True)


def run_browser(start_url, ms=5000, data_dir=None, extra=None, during=None, cwd=None, stop_after=False, steps=None):
    """Runs the browser to completion and returns its event log path.

    With `stop_after`, the run is ended as soon as `during` returns, by
    SIGTERM to the browser's process (a quit, as the signals scenario
    checks: it saves and logs "quit", not "exit"), and the browser is given
    no exit time (UB_EXIT_AFTER_MS unset, `ms` unused): the drive's waits
    decide when the run ends, and a slow machine (another run building
    alongside) can't run it out first. If the quit doesn't end it within
    WAIT seconds, it is killed (a failed check says so). Without
    `stop_after`, the run ends at the browser's own exit time, `ms`, and a
    drive that is still waiting then fails ("the browser ended first"): on
    a slow machine that time can run out, a race this harness can't close
    (the exit time is the browser's own clock).

    With `steps` (a Steps), the browser takes live steps from it and has
    no exit time either: once `during` returns, it is sent `exit`, and the
    run ends as a timed one does (saving, logging "exit"), but when the
    drive has seen what it needs rather than at a time. `during` may send
    `exit` itself first.

    If `during` raises, the browser is killed before the error goes on.

    There is no retry: GTK once failed now and then to open the display at
    start-up, which was the X server resetting itself as its last client
    left (start_display runs Xvfb with -noreset, see there)."""
    err = WORK / f"stderr-{time.time_ns()}.log"
    proc, log = launch({**({"UB_START_URL": start_url} if start_url else {}), **(steps.env() if steps else {}),
                        **(extra or {})}, data_dir=data_dir, ms=None if stop_after or steps else ms, cwd=cwd, err=err)
    try:
        if during:
            during()
        if steps and not stop_after:
            if proc.poll() is None:
                steps.send("exit")
            code = wait_proc(proc, f"the browser after its exit step ({start_url})")
        elif stop_after:
            pid = browser_pid(proc.pid) if proc.poll() is None else None
            if pid:
                os.kill(pid, 15)
            code = wait_proc(proc, f"the browser after its quit ({start_url})")
        else:
            code = wait_proc(proc, f"the browser ({start_url})", ms / 1000 + WAIT)
    except BaseException:
        stop(proc, 9)
        raise
    finally:
        if steps:
            steps.close()
    if code is None:
        stop(proc, 9)
    ev = events(log)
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
    """The browser's window, once the X server shows one named Untitled
    Browser (mapped and viewable, so it takes the pointer and the keys):
    checked each time the X server reports a top-level window created,
    mapped or changed. None, with a failed check, if none comes."""
    found = wait_until(lambda: xdo("search", "--onlyvisible", "--name", "Untitled Browser").split(),
                       "the browser's window on screen", x=True, alive=CURRENT.get("proc"))
    return found[0] if found else None


def screenshot(name):
    ART.mkdir(parents=True, exist_ok=True)
    subprocess.run(["import", "-window", "root", str(ART / f"{name}.png")],
                   env={"DISPLAY": DISPLAY, "PATH": "/usr/bin:/bin"}, capture_output=True)


def window_pixels(wid, points):
    """The colours at `points` (window coordinates) as the display shows
    them now, as text: an observation from outside the browser (read from
    the X server, as a screenshot is). None if any can't be read."""
    out = XCONN.rgb(wid, points) if wid else [None]
    return None if None in out else [f"rgb({r},{g},{b})" for r, g, b in out]


# ---------------------------------------------------------------- scenarios

def file_page():
    """A page on disk, file:///…/file-page.html. Opened, it shows green and
    reports itself to a public server (/report/file-page-loaded?<its query>),
    so whether it opened is seen from outside; it also asks for three things
    on the local machine (/sub/file-to-local…), which the local-network guard
    must refuse, since a file page counts as public (D20). Once its fetch has
    settled, it reports that too (/report/file-page-fetched?<its query>), so
    a run can end once nothing more can come of it."""
    f = WORK / "file-page.html"
    f.write_text("""<!doctype html><title>file page</title>
<style>html, body { margin: 0; height: 100%; background: #0f0; }</style>
<script>
const tag = location.search.slice(1) || 'none';
new Image().src = 'https://other.test:8443/report/file-page-loaded?' + tag;
new Image().src = 'http://localhost:8080/sub/file-to-local?' + tag;
new Image().src = 'https://localhost:8443/sub/file-to-local-https?' + tag;
fetch('https://127.0.0.1:8443/sub/file-fetch-local?' + tag).catch(() => {}).finally(() =>
  fetch('https://other.test:8443/report/file-page-fetched?' + tag, { keepalive: true }).catch(() => {}));
</script>""")
    return "file://" + str(f)


def commits(log, pred):
    """The URLs the engine reported committing (page-load, started) that
    match `pred`: what WebKit did, not what the browser decided."""
    return [e["detail"]["url"] for e in events(log)
            if e["event"] == "page-load" and e["detail"]["started"] is True and pred(e["detail"]["url"])]


def until(cond, what, watch=0.0):
    """A drive for steps_run: the run ends (its exit step) once `cond()`
    holds, read again as the run folder changes (the test log and the
    server's log are written there), and then `watch` s more (watch_on)."""
    def drive(st):
        if wait_until(cond, what, alive=CURRENT.get("proc")) and watch:
            watch_on(time.time(), watch)
    return drive


def watch_on(since, span):
    """The subject, not a wait: lets the run go on until `span` s after
    time `since`, for checks that something never happens or that nothing
    changes (a request, a commit, a write, a key, a message, a second
    report), which no event can show never will. Each caller's span is at
    least the one the run gave at commit 54ff932 from the same moment (the
    browser's fixed step times and exit time then), counted from the
    earliest that moment could have come, and its comment says which."""
    time.sleep(max(0.0, since + span - time.time()))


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
    # gio open returns once it has started the app; the app writes the marker.
    wait_until(lambda: marker.exists() and "mailto:control@example.com" in marker.read_text(),
               "the stand-in mail app's marker", files=[marker.parent])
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
        ("http://localhost:8080/nav-target-post", "a page's form POST to a local page reaches it and opens (D20)", "post"),
        ("javascript:fetch('https://other.test:8443/report/page-js-ran')",
         "a page-started javascript: URL runs inside the page (D20)", "js"),
    ]
    for target, proves, outcome in cases:
        reset_server_log()
        start = f"https://public.test:8443/nav?{'post=1&' if outcome == 'post' else ''}to=" + quote(target, safe="")
        extra = env if outcome == "app" else None
        same = lambda u: u.rstrip("/") == target.rstrip("/")
        if outcome in ("opens", "post"):
            # The run ends once the target page has committed.
            log = steps_run(start, until(lambda: commits(CURRENT["log"], same), "the target page to commit"), extra=extra)
        elif outcome == "js":
            log = steps_run(start, until(lambda: "/report/page-js-ran" in paths(), "the javascript: URL's report"),
                            extra=extra)
        else:
            # Kept timed: these cases check that something never happens
            # (no request, no commit, no app), and no event marks that it
            # never will; the exit time bounds the observation: 4 s from
            # start-up, as at 54ff932 (the same run, unchanged).
            log = run_browser(start, ms=4000, extra=extra)
        p = paths()
        ran = "/report/nav-ran" in p
        if outcome == "post":
            posts = [e["path"] for e in server_log() if e.get("method") == "POST"]
            ok = ran and "/nav-target-post" in posts and commits(log, same)
            seen = (posts, commits(log, same))
        elif outcome == "opens":
            from urllib.parse import urlsplit
            path = urlsplit(target).path
            ok = ran and path in p and commits(log, same)
            seen = (p, commits(log, same))
            own = [e["detail"]["user"] for e in events(log) if e["event"] == "page-load"
                   and e["detail"]["started"] is True and same(e["detail"]["url"])]
            check(f"page navigation: {proves}: its commit isn't taken for one the user started",
                  ran and bool(own) and not any(own), own)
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
        if target == cases[0][0]:
            addrs = [e["detail"]["url"] for e in events(log) if e["event"] == "address" and e["detail"]["url"]]
            check("after a refused navigation the address shows the page still showing",
                  ran and addrs and all(not a.startswith("http://public.test") for a in addrs)
                  and addrs[-1].startswith("https://public.test:8443/nav"), addrs[-3:])


def scenario_redirects_and_frames():
    """D20: a public site's redirect to a local page opens it (a sign-in
    callback); frames are subresources, so a public page can't frame a local
    app."""
    reset_server_log()
    from urllib.parse import quote
    callback = "http://localhost:8080/callback?code=abc123"
    log = steps_run("https://public.test:8443/redirect?to=" + quote(callback, safe=""),
                    until(lambda: commits(CURRENT["log"], lambda u: u == callback), "the callback page to commit"))
    p = paths()
    check("the public page answering with the redirect was reached", any(x.startswith("/redirect?") for x in p), p)
    check("a public site's redirect to a local sign-in callback reaches it (D20)", "/callback?code=abc123" in p, p)
    check("the local callback page opens (the engine commits it)",
          commits(log, lambda u: u == callback) != [], commits(log, lambda u: True))
    reset_server_log()
    steps_run("http://localhost:8080/redirect?to=" + quote("http://localhost:8080/redirected-within", safe=""),
              until(lambda: "/redirected-within" in paths(), "the redirect's target to be asked for"))
    check("a local app may redirect within itself", "/redirected-within" in paths(), paths())
    reset_server_log()
    # Kept timed: the check that the local frame is never asked for has no
    # event to end on; the exit time bounds it: 4 s from start-up, as at
    # 54ff932 (unchanged).
    log = run_browser("https://public.test:8443/frames", ms=4000)
    p = paths()
    ev = [e["detail"] for e in events(log) if e["event"] == "navigation"]
    check("srcdoc frames are allowed", any(d["url"] == "about:srcdoc" and d["decision"] == "Allow" for d in ev), ev)
    check("an HTTPS frame loads", "/sub/frame-https" in p, p)
    check("a public page can't frame a local app", "/sub/frame-local-from-public" not in p, p)


def click_content_after_load(then):
    """A drive (for steps_run) that clicks the middle of the content view
    once its page (e1, the start address) has loaded, then waits for what
    the click must bring (`then(t)`, t the click's time), after which the
    run ends."""
    def drive(st):
        wid = window_id()
        if wid and logged(loaded("e1"), "the start page to load"):
            t = time.time()
            xdo("mousemove", "--window", wid, "600", "400", "click", "1")
            then(t)
    return drive


def scenario_popups_and_fullscreen():
    """D105 (changing D96, and D12 through D109): a page that asks on a
    click for a new page that keeps its link to it (window.open without
    noopener) gets it; the scenario `popup-signin` checks where it opens
    and with whose store. A pop-up asked for without a click is refused,
    whatever its kind: left to WebKit's own pop-up blocking (D20), with no
    new row. D20: page full screen is allowed when asked on a click (the
    window and leaving it are checked by the `fullscreen` scenario)."""
    reset_server_log()
    def opened(t):
        # Changed by D105: until M4 the pop-up was refused (D12) and the
        # page told so (/report/popup-refused); now it opens at once.
        wait_server(lambda p: p == "/popup-target", "the pop-up's page to be asked for", after=t)
        wait_server(lambda p: p.startswith("/report/popup-"), "the page to report what window.open gave", after=t)
    log = steps_run("https://public.test:8443/popup", click_content_after_load(opened))
    p = paths()
    check("D105: a pop-up asked on a click, keeping its opener, isn't refused",
          not any(e["event"] == "new-window-refused" for e in events(log)),
          [e["detail"] for e in events(log) if e["event"] == "new-window-refused"])
    check("D105: ... its page loads at once (the server is asked for it, with no select)", "/popup-target" in p, p)
    check("D105: ... and the page gets a window from window.open", "/report/popup-opened" in p, p)
    # Without a click: left to WebKit's own pop-up blocking (D20).
    reset_server_log()
    # Kept timed: that the pop-up never loads has no event to end on; the
    # exit time bounds the observation: 4 s from start-up, as at 54ff932
    # (unchanged).
    log = run_browser("https://public.test:8443/popup-noclick", ms=4000)
    p = paths()
    check("control: the page that opens a pop-up without a click ran", any(x.startswith("/report/popup-noclick-") for x in p), p)
    check("a pop-up without a click never loads (left to WebKit, D20)", "/popup-target-noclick" not in p, p)
    check("D105: ... and makes no row (the pane only ever lists the start page's row)",
          one_row_only(events(log)), pane_shapes(events(log)))
    # D105: the other kinds of new page, without a click: window.open with
    # noopener, and the page's own click() on a target=_blank link.
    reset_server_log()
    # Kept timed, as the run above: 4 s from start-up.
    log = run_browser("https://public.test:8443/popup-noclick-more", ms=4000)
    p = paths()
    check("D105 control: the page that opens a noopener window and clicks a target=_blank link itself, "
          "with no click of the user's, ran both",
          "/report/popup-noclick-noopener-null" in p and "/report/popup-noclick-blank-clicked" in p, p)
    check("D105: without a click, window.open with noopener loads nothing",
          "/popup-target-noclick-noopener" not in p, p)
    check("D105: without a click, the page's own click() on a target=_blank link loads nothing",
          "/popup-target-noclick-blank" not in p, p)
    check("D105: ... and neither makes a row (the pane only ever lists the start page's row)",
          one_row_only(events(log)), pane_shapes(events(log)))
    reset_server_log()
    steps_run("https://public.test:8443/fullscreen", click_content_after_load(
        lambda t: wait_server(lambda p: p == "/report/fullscreen-granted", "the page to report full screen", after=t)))
    p = paths()
    check("page full screen is granted (asked on a click)", "/report/fullscreen-granted" in p, p)


# ------------------------------------------------------------- M4 T3: pop-ups
#
# D126 (changing D105, which changed D96; D46's stores; D109, no banner;
# D114, dialogs). Only a click opens a new page. A left click does what the
# link or the page asks: a new page (a target=_blank link, window.open with
# or without noopener, a sign-in window) opens at once as a new row right
# after its opener's row, shown, and a page opened by script keeps its
# opener, sharing its store, and can post a result to it and close itself
# (D113). The right-click menu is WebKit's own (D142): its "Open Link in
# New Window" makes a new row, shown, as a page's new page does.
# Dialogs show over the page that asked, never as a row, drawn by the
# browser (D114, D152; on Linux, Q20).
#
# What the scenarios read from the test log (no hook of their own):
#   pane          the rows, in order (a new row and where it sits; a row
#                 gone once its page closes itself)
#   arrange       `selected`, `shown` and `running` (a new row shown at
#                 once; the opener still running, off screen)
#   entry-opened  a page's view was built (a new page's at once, with no
#                 select)
#   entry-stopped a page's view was dropped (a page that closed itself)
#   new-window-refused  the browser refused a new page (what the code
#                 before M4 did to every pop-up; none now)
# and from outside the browser: the test server's log (what was asked
# for, with which cookies and credentials, and the pages' reports), the
# display's window list (no new window) and the screen's pixels (a dialog
# drawn over the page that asked, and not over the other half of a pair).
#
# The opener's rows: each run starts from a saved navigator with two rows,
# the opener's (e2: page e1) and another after it (e4: page e3, never
# loaded), so "right after the opener's row" is the middle of three, not
# merely the end. The relaunch shows the empty view (D54); the run selects
# e2, which loads the opener.

POPUP_OTHER = "https://public.test:8443/rows-second-never-loaded"
POPUP_ROWS = [("e2", "e1", None), ("e4", "e3", None)]   # the rows before any pop-up


def pane_shapes(ev):
    """Every `pane` event's rows as pane_shape gives them, in order."""
    return [pane_shape(e["detail"]) for e in ev if e["event"] == "pane"]


def one_row_only(ev):
    """Whether every `pane` event lists at most one row, and at least one
    does (so the check isn't vacuous)."""
    shapes = pane_shapes(ev)
    return bool(shapes) and any(len(s) == 1 for s in shapes) and all(len(s) <= 1 for s in shapes)


def popup_rows_data(opener_url):
    """A data folder holding a navigator with the opener's row and a row
    after it (see above)."""
    data = WORK / f"popup-rows-{time.time_ns()}"
    write_rows(data, [("e2", ("e1", opener_url, "page"), None),
                      ("e4", ("e3", POPUP_OTHER, "page"), None)])
    return data


def new_row(ev, after=None):
    """The first `pane` event (at or after `after`) that lists a row besides
    e2 and e4, as (its rows' shape, the new row's id, its page's detail),
    or None."""
    for e in ev:
        if e["event"] != "pane" or (after is not None and e["t"] < after):
            continue
        rows = e["detail"].get("rows", [])
        extra = [r for r in rows if r.get("id") not in ("e2", "e4")]
        if extra:
            return pane_shape(e["detail"]), extra[0].get("id"), Fields(extra[0].get("left") or {})
    return None


def opened_or_refused(after):
    """Waits for the browser to answer a new-page request made after time
    `after`: a new row in the pane, or a refusal (new-window-refused, what
    today's code does). Returns the event, or None with a failed check."""
    return logged(lambda e: (e["event"] == "pane" and new_row([e]) is not None) or e["event"] == "new-window-refused",
                  "a new row, or the new page refused", after=after)


def select_opener_and_click(st, opener_path):
    """Selects the opener's row (e2), waits for its page (e1) to load, and
    clicks the middle of the content view; returns the click's time, or
    None (failed checks say why)."""
    sel = handled(st, "pane", {"type": "select", "row": "e2"})
    wid = window_id()
    if not sel or not wid or not logged(loaded("e1"), f"the opener {opener_path} to load", after=sel["t"]):
        return None
    t = time.time()
    xdo("mousemove", "--window", wid, "600", "400", "click", "1")
    return t


def scenario_popup_signin():
    """D105, D126: a sign-in window. On a click, the opener (public.test, served
    with two cookies, a value in its localStorage) opens /signin-popup on
    its own origin with window.open, keeping its link. The new page opens at
    once, unasked by any select, as a new row right after the opener's row;
    it has its opener (window.opener), shares its opener's store (the
    opener's cookies reach the server with its request, and it reads the
    opener's localStorage value: D46 changed, as D96 says), posts
    "signed-in" to its opener, which receives it from public.test's origin,
    and closes itself. D113: its page goes with its window, as if the user
    had closed it: alone in its row, the row goes (the scenario
    `close-self` checks the same without a pop-up, and in a pair)."""
    reset_server_log()
    data = popup_rows_data("https://public.test:8443/signin-opener")
    seen = {}

    def drive(st):
        t = seen["click"] = select_opener_and_click(st, "/signin-opener")
        if t is None:
            return
        got = opened_or_refused(t)
        if not got or got["event"] == "new-window-refused":
            return
        wait_server(lambda p: p.startswith("/report/opener-got?"), "the opener to receive the pop-up's message", after=t)
        if wait_server(lambda p: p == "/report/signin-posted", "the pop-up to post and go on to close itself", after=t):
            # D113: its row goes once the page has closed itself.
            logged(lambda e: e["event"] == "pane" and e["t"] >= got["t"] and pane_shape(e["detail"]) == POPUP_ROWS,
                   "the pop-up's row to go once it closes itself", after=got["t"])
    log = steps_run(None, drive, data_dir=data)
    ev = events(log)
    t = seen.get("click") or 0
    p = [x["path"] for x in server_log()]
    check("signin control: the opener loaded and the click asked for the pop-up",
          seen.get("click") is not None and any(x.startswith("/report/signin-open-") for x in p), p)
    check("signin: the pop-up isn't refused",
          not any(e["event"] == "new-window-refused" for e in ev),
          [e["detail"] for e in ev if e["event"] == "new-window-refused"])
    check("signin: window.open gives the opener a window", "/report/signin-open-handle" in p, p)
    row = new_row(ev, after=t)
    check("signin: the pop-up becomes a new row, right after the opener's row (between e2 and e4)",
          row is not None and [r for r, _, _ in row[0]] == ["e2", row[1], "e4"] and row[0][1][2] is None,
          row and row[0])
    page = row and row[2]["id"]
    selects = [e for e in ev if e["event"] == "pane-message" and e["detail"]["message"].startswith("Select")
               and e["t"] >= t]
    req = next((x for x in server_log() if x["path"] == "/signin-popup" and x["t"] >= t), None)
    check("signin: it opens at once: its page is asked for with no select after the click",
          req is not None and not selects, (p, [e["detail"] for e in selects]))
    shown_at = [a for a in arranges([e for e in ev if e["t"] >= t]) if bool(page) and a["shown"] == [page]]
    check("signin: D126: ... and it is shown at once: its row is selected, its page on screen",
          bool(shown_at) and shown_at[0]["selected"] == (row and row[1]), arranges(ev)[-3:])
    check("signin: ... and its view is built and runs",
          bool(page) and any(e["event"] == "entry-opened" and e["detail"]["entry"] == page for e in ev)
          and any(page in a["running"] for a in arranges(ev)), (page, [e["detail"] for e in ev if e["event"] == "entry-opened"]))
    check("signin: the pop-up has its opener (window.opener)",
          any(x.startswith("/report/signin-popup?") and "opener=1" in x for x in p), p)
    check("signin: D46 changed: the opener's cookies are sent with the pop-up's request (shared store)",
          req is not None and "session=yes" in req["cookie"] and "persist=yes" in req["cookie"], req)
    check("signin: ... and the pop-up reads the opener's localStorage value (shared store)",
          any(x.startswith("/report/signin-popup?") and "ls=opener" in x for x in p), p)
    got = reports("opener-got")
    check("signin: the opener receives the pop-up's message, from the pop-up's origin",
          [q for _, q in got] == [{"data": "signed-in", "origin": "https://public.test:8443"}], got)
    check("signin: the pop-up went on to close itself (its last report before window.close)",
          "/report/signin-posted" in p, p)
    # D113: the page goes with its window, as if the user had closed it.
    after = pane_shapes([e for e in ev if e["t"] >= t])
    check("signin: D113: once it has closed itself, its row goes (the pane lists e2 and e4 again)",
          bool(page) and bool(after) and after[-1] == POPUP_ROWS and any(page in [x[1] for x in a] for a in after),
          after[-1:])
    check("signin: D113: ... and its view is dropped",
          bool(page) and any(e["event"] == "entry-stopped" and e["detail"]["entry"] == page and e["t"] >= t for e in ev),
          [e["detail"] for e in ev if e["event"] == "entry-stopped"])
    check("signin: D113: ... and the opener goes on running",
          bool(arranges(ev)) and "e1" in arranges(ev)[-1]["running"], arranges(ev)[-1:])


def popup_opens_run(label, opener_url, target_path, report_ok=None, ask=None, no_opener=True):
    """D126: a new page asked for (`label`), by default by a left click on
    a link or a page's handler. `ask(st)` asks for it (by default
    select_opener_and_click) and returns its time; `report_ok`, if given,
    is the control that the click ran the page's handler. The new page
    opens at once as a new row right after the opener's row, and is shown:
    its row selected, its page on screen, asked for and its view built with
    no select. With `no_opener`, the page has no opener (browsers cut the
    link for a target=_blank link and for noopener); otherwise whether it
    has one is the engine's, and only reported."""
    reset_server_log()
    data = popup_rows_data(opener_url)
    seen = {}
    ask = ask or (lambda st: select_opener_and_click(st, opener_url))

    def drive(st):
        t = seen["click"] = ask(st)
        if t is None:
            return
        got = opened_or_refused(t)
        if not got or got["event"] == "new-window-refused":
            return
        seen["row"] = new_row([got])
        if report_ok:
            wait_server(lambda p: p == report_ok, "the page's report of the click", after=t)
        wait_server(lambda p: p.startswith("/report/opener-check?"), "the new page's report", after=t)
    log = steps_run(None, drive, data_dir=data)
    ev = events(log)
    t = seen.get("click") or 0
    srv = server_log()
    p = [x["path"] for x in srv]
    check(f"{label} control: the opener loaded and the request was made" + (" (its handler ran)" if report_ok else ""),
          seen.get("click") is not None and (report_ok is None or report_ok in p), p)
    check(f"{label}: the new page isn't refused",
          not any(e["event"] == "new-window-refused" for e in ev),
          [e["detail"] for e in ev if e["event"] == "new-window-refused"])
    row = seen.get("row")
    check(f"{label}: the new page becomes a new row, right after the opener's row (between e2 and e4)",
          row is not None and [r for r, _, _ in row[0]] == ["e2", row[1], "e4"] and row[0][1][2] is None,
          row and row[0])
    page = row and row[2]["id"]
    later = [e for e in ev if e["t"] >= t]
    shown_at = [a for a in arranges(later) if bool(page) and a["shown"] == [page]]
    check(f"{label}: D126: it is shown at once: its row selected, its page on screen",
          bool(shown_at) and shown_at[0]["selected"] == (row and row[1]), arranges(later)[-3:])
    selects = [e for e in later if e["event"] == "pane-message" and e["detail"]["message"].startswith("Select")]
    check(f"{label}: ... it loads at once: {target_path} is asked for, with no select after the click",
          any(x["path"] == target_path and x["t"] >= t for x in srv) and not selects,
          (p, [e["detail"] for e in selects]))
    check(f"{label}: ... and its view is built",
          bool(page) and any(e["event"] == "entry-opened" and e["detail"]["entry"] == page for e in later),
          [e["detail"] for e in later if e["event"] == "entry-opened"])
    if no_opener:
        check(f"{label}: the new page has no opener (its link was cut, as browsers do)",
              any(x.startswith("/report/opener-check?") and "opener=0" in x for x in p), p)
    else:
        print(f"     (reported, not checked: the engine's) {label}: "
              f"{[x for x in p if x.startswith('/report/opener-check?')]}")


def scenario_popup_blank():
    """D126: a target=_blank link, and window.open with noopener, each on a
    left click, open at once as a new row after the opener's, shown.

    A page can't ask for its new page in the background: neither engine
    says so when the page is made, so every row a page opens is shown at
    once."""
    popup_opens_run("target=_blank link",
                    "https://public.test:8443/link?to=https%3A%2F%2Fother.test%3A8443%2Fopener-check%3Fname%3Dblank"
                    "&target=_blank", "/opener-check?name=blank", "/report/link-clicked")
    popup_opens_run("window.open noopener", "https://public.test:8443/open-noopener",
                    "/opener-check?name=noopener", "/report/noopener-open-null")


def scenario_popup_empty():
    """M5 T5, UB-P1's check, kept as the record of the engine's answer that
    the ruling rests on: a page that asks for a new page with no address,
    window.open() or window.open(''), on a click. WebKitGTK gives the
    new-window handler an empty URL for both (wry passes the request's URI
    as it is), so the new page's row is made with no address, and the
    page is a web page with no address until its first commit
    (about:blank) gives it one. window.open('about:blank') is the control:
    its URL is about:blank. UB-P1, as the Human ruled it on 2026-11-19: the
    launcher is its own kind, so such a page is never taken for the
    launcher; with it focused, before its first commit, the bar is never
    sent the launcher's state (`emptyPage`, which opens the address field
    for typing), as the `address` event's `empty` records it.

    This fails if WebKitGTK starts giving such a page an address (then the
    URL checks fail, and the case is gone), if a born page stops being
    made as a new running row, or if the bar is sent the launcher's state
    for it (as it was under UB-P1's ruling B, which told the launcher by a
    page having no address)."""
    for how, want in (("none", ""), ("empty", ""), ("blank", "about:blank")):
        reset_server_log()
        opener = f"https://public.test:8443/open-empty-{how}"
        data = popup_rows_data(opener)
        seen = {}

        def drive(st):
            t = select_opener_and_click(st, opener)
            if t is None:
                return
            got = opened_or_refused(t)
            if got and got["event"] == "pane":
                seen["row"] = new_row([got])
        log = steps_run(None, drive, data_dir=data)
        ev = events(log)
        label = f"popup empty ({how})"
        row = seen.get("row")
        check(f"{label}: control: the new page opens as a new running row after the opener's",
              row is not None and [r for r, _, _ in row[0]][::2] == ["e2", "e4"] and len(row[0]) == 3
              and row[2].get("running") is True, row)
        asked = [e["detail"].get("url") for e in ev if e["event"] == "new-window"]
        check(f"{label}: the engine gives the new-window handler the URL {want!r}", asked == [want], asked)
        print(f"     (reported, not checked) {label}: the new row's page in the pane at first: {row and row[2]}")
        page = row and row[2].get("id")
        focused = [e["t"] for e in ev if e["event"] == "arrange" and page and e["detail"].get("focus") == page]
        commit = [e["t"] for e in ev if e["event"] == "page-load" and e["detail"]["entry"] == page
                  and e["detail"]["started"] is True]
        start, end = (focused or [None])[0], (commit or [float("inf")])[0]
        sent = [e["detail"] for e in ev if e["event"] == "address" and start is not None and start <= e["t"] < end]
        check(f"{label}: UB-P1: with the new page focused, before its first commit, the bar is sent its "
              "state, and never as the launcher (its address field isn't opened for typing: emptyPage)",
              bool(sent) and not any(d.get("empty") for d in sent),
              (start, end, [(d.get("url"), d.get("empty")) for d in sent]))


def visible_ids():
    """The ids of the windows the display shows now (menus included)."""
    return set(xdo("search", "--onlyvisible", "--name", "").split())


def open_link_in_new_window(st, opener_url):
    """Selects the opener's row (e2), waits for its page (e1) to load, opens
    the right-click menu over the middle of the content view (a link),
    waits for the menu's window, and chooses WebKit's own second item over
    a link, "Open Link in New Window" (after "Open Link"), from the
    keyboard (Down, Down, Return). Returns the time of the right-click, or
    None (failed checks say why)."""
    sel = handled(st, "pane", {"type": "select", "row": "e2"})
    wid = window_id()
    if not sel or not wid or not logged(loaded("e1"), f"the opener {opener_url} to load", after=sel["t"]):
        return None
    before = visible_ids()
    t = time.time()
    xdo("mousemove", "--window", wid, "600", "400", "click", "3")
    if not wait_until(lambda: visible_ids() - before, "the right-click menu's window on screen", x=True,
                      alive=CURRENT.get("proc")):
        return None
    xdo("key", "Down")
    xdo("key", "Down")
    xdo("key", "Return")
    return t


def scenario_popup_menu():
    """D142: the right-click menu over a link is WebKit's own, and its "Open
    Link in New Window" makes a new row after the page's, shown and loaded
    at once (D126), as a page's new page does. The link has no target: a
    left click would load it in the same row. Whether the new page has an
    opener is the engine's, and only reported.

    Not checked (D142, left for later with G16): a row that waits, unloaded,
    until selected; nothing makes one now."""
    url = "https://public.test:8443/link?to=https%3A%2F%2Fother.test%3A8443%2Fopener-check%3Fname%3Dmenu"
    popup_opens_run("right-click, Open Link in New Window", url, "/opener-check?name=menu",
                    ask=lambda st: open_link_in_new_window(st, url), no_opener=False)


def close_self_run(label, rows, want_rows, closer, other):
    """D113: a page that closes itself (/close-self, window.close() once it
    has reported) goes with its window, as if the user had closed it. The
    run selects e2 from the saved `rows`; `closer` is the closing page's
    id, `other` the id of a page that must go on running, or None; once the
    page has closed itself, the pane must list `want_rows`."""
    reset_server_log()
    data = WORK / f"close-self-{time.time_ns()}"
    write_rows(data, rows)
    seen = {}

    def drive(st):
        sel = handled(st, "pane", {"type": "select", "row": "e2"})
        if not sel:
            return
        seen["t"] = sel["t"]
        if not wait_server(lambda p: p == "/report/close-self", "the page's report before it closes itself",
                           after=sel["t"]):
            return
        logged(lambda e: e["event"] == "entry-stopped" and e["detail"]["entry"] == closer,
               f"{label}: the closing page's view to be dropped", after=sel["t"])
        logged(lambda e: e["event"] == "pane" and pane_shape(e["detail"]) == want_rows,
               f"{label}: the pane to list {want_rows}", after=sel["t"])
    log = steps_run(None, drive, data_dir=data)
    ev = events(log)
    t = seen.get("t")
    p = paths()
    check(f"close-self {label} control: the page loaded and ran up to window.close()",
          t is not None and "/report/close-self" in p, p)
    later = [e for e in ev if t is not None and e["t"] >= t]
    shapes = pane_shapes(later)
    check(f"close-self {label}: D113: its part of the row goes, as if the user had closed it (the pane lists {want_rows})",
          bool(shapes) and shapes[-1] == want_rows, shapes[-1:])
    check(f"close-self {label}: D113: ... and its view is dropped",
          any(e["event"] == "entry-stopped" and e["detail"]["entry"] == closer for e in later),
          [e["detail"] for e in later if e["event"] == "entry-stopped"])
    last = arranges(later)[-1:] or [{}]
    if other:
        check(f"close-self {label}: D113: ... and the other page stays, running, its row selected and unpaired",
              other in last[0].get("running", []) and last[0].get("selected") == "e2", last)
    else:
        check(f"close-self {label}: D113: ... and, its row gone, nothing is selected (as a user's close of the "
              "selected row leaves it)", last[0].get("selected") is None and closer not in last[0].get("running", []),
              last)


def scenario_close_self():
    """D113: a page goes when its window goes, however it closes; here the
    page closes itself (window.close()). Alone in its row, the row goes; in
    a pair, the other page stays, unpaired. The sign-in window of
    `popup-signin` is checked the same way."""
    close_self_run("alone", [("e2", ("e1", "https://public.test:8443/close-self", "page"), None),
                             ("e4", ("e3", POPUP_OTHER, "page"), None)],
                   [("e4", "e3", None)], "e1", None)
    close_self_run("in a pair", [("e2", ("e1", "https://public.test:8443/blue", "page"),
                                  ("e3", "https://public.test:8443/close-self", "page"))],
                   [("e2", "e1", None)], "e3", "e1")


# Window coordinates, pane closed, 1200 wide, the bar 44 px high: the
# middle of each half of a pair's content views (the browser draws a dialog
# in the middle of the view that asked, dimming the view; M5, Q20), and a point near the top of the
# right half, outside any dialog.
DIALOG_LEFT, DIALOG_RIGHT, DIALOG_RIGHT_EDGE = (300, 420), (900, 420), (700, 120)
BLUE, GREEN = "rgb(0,0,255)", "rgb(0,204,0)"   # server.py's /blue and /dialogs


def dialog_run(label, right_url, ask, answer, done):
    """D105: a dialog shows over the page that asked, never as a row. A
    pair: /blue on the left, `right_url` on the right, the asker. A click
    on the right half asks (`ask(wid)`, which clicks) and moves the focus
    there, so the left half is dimmed (G18). Both pages are one colour, so
    the dialog must be drawn over the right half (its middle unlike its
    edge), with the left
    half as it is once the dialog has gone (the same dimmed blue: the
    dialog isn't over it), no new window on the display and no new row.
    `answer()` types the answer; `done(t)` waits for the outcome (the
    page's report, or the server's log) and returns it, or a false value
    if it isn't the one wanted; and the dialog is then gone from the right
    half's middle."""
    reset_server_log()
    data = WORK / f"dialog-{time.time_ns()}"
    write_rows(data, [("e2", ("e1", "https://public.test:8443/blue", "page"), ("e3", right_url, "page"))])
    seen = {}

    def drive(st):
        sel = handled(st, "pane", {"type": "select", "row": "e2"})
        wid = window_id()
        if not sel or not wid or not logged(loaded("e1"), "the left page to load", after=sel["t"]) \
                or not logged(loaded("e3"), "the asking page to load", after=sel["t"]):
            return
        points = [DIALOG_LEFT, DIALOG_RIGHT, DIALOG_RIGHT_EDGE]
        seen["before"] = shows(lambda: window_pixels(wid, points),
                               lambda v: v and v[0] == BLUE and v[1] == v[2] != BLUE, "the pair drawn")
        if not seen["before"] or seen["before"][0] != BLUE:
            return
        seen["windows_before"] = visible_windows()
        t = seen["t"] = time.time()
        ask(wid)
        if not logged(is_event("focus", page="e3"), "the focus on the asking page", after=t):
            return
        seen["during"] = shows(lambda: window_pixels(wid, points),
                               lambda v: v and v[0] != BLUE and v[1] != v[2],
                               f"{label}: a dialog drawn over the right half, the left half dimmed")
        seen["windows_during"] = visible_windows()
        screenshot(f"dialog-{label.replace(' ', '-')}")
        if not seen["during"] or seen["during"][1] == seen["during"][2]:
            return
        answer()
        seen["outcome"] = done(t)
        seen["after"] = shows(lambda: window_pixels(wid, points),
                              lambda v: v and v[1] == v[2], f"{label}: the dialog gone")
    log = steps_run(None, drive, data_dir=data)
    ev = events(log)
    t = seen.get("t", 0)
    before = seen.get("before") or [None, None, None]
    during = seen.get("during") or [None, None, None]
    after = seen.get("after") or [None, None, None]
    check(f"dialog {label}: control: the pair was drawn (the left half blue, the right half one colour, not blue)",
          before[0] == BLUE and before[1] == before[2] not in (None, BLUE), before)
    check(f"dialog {label}: it is drawn over the page that asked (the right half's middle unlike its edge)",
          during[1] is not None and during[1] != during[2], (before, during))
    check(f"dialog {label}: ... and not over the other page of the pair (its left half the same with and "
          "without the dialog)", during[0] is not None and during[0] == after[0], (during, after))
    check(f"dialog {label}: ... and not as a window (the display's window list is unchanged)",
          seen.get("windows_before") is not None and seen.get("windows_during") == seen["windows_before"],
          (seen.get("windows_before"), seen.get("windows_during")))
    shapes = pane_shapes([e for e in ev if e["t"] >= t])
    check(f"dialog {label}: ... nor as a row (the pane lists only e2: e1 | e3, and no view is built or refused)",
          bool(seen.get("t")) and all(x == [("e2", "e1", "e3")] for x in shapes) and
          not any(e["event"] in ("new-window-refused", "entry-opened") and e["t"] >= t for e in ev), shapes)
    check(f"dialog {label}: the answer typed into it reaches the page", bool(seen.get("outcome")), seen.get("outcome"))
    check(f"dialog {label}: once answered it is gone (the right half's middle like its edge again)",
          after[1] is not None and after[1] == after[2], (during, after))


def scenario_dialogs():
    """D105: dialogs (alert, confirm, prompt, and the sign-in box of HTTP
    authentication) show over the page that asked, never as a row. Each is
    asked for on a click in the right page of a pair and answered from the
    keyboard: alert with Return, confirm with Return (OK: true), prompt
    with a text and Return, the sign-in box with a user name, Tab, a
    password and Return (the server then gets the credentials and serves
    the page).

    Not run: a dialog asked for with no click (/dialogs?kind=alert&on=load).
    D114 decided dialogs come as the engine asks them, with or without a
    click; the browser draws each it is asked for, the same either way."""
    def click_right(wid):
        xdo("mousemove", "--window", wid, *map(str, R_PAIR), "click", "1")

    def outcome(kind, want):
        def done(t):
            e = wait_server(lambda p: p.startswith(f"/report/dialog?kind={kind}&"), f"the page's {kind} outcome", after=t)
            return e and e["path"] == f"/report/dialog?kind={kind}&r={want}" and e["path"]
        return done
    dialog_run("alert", "https://public.test:8443/dialogs?kind=alert", click_right,
               lambda: xdo("key", "Return"), outcome("alert", "undefined"))
    dialog_run("confirm", "https://public.test:8443/dialogs?kind=confirm", click_right,
               lambda: xdo("key", "Return"), outcome("confirm", "true"))
    dialog_run("prompt", "https://public.test:8443/dialogs?kind=prompt", click_right,
               lambda: (xdo("type", "ub-answer"), xdo("key", "Return")), outcome("prompt", "ub-answer"))

    def signed_in(t):
        # The server's log holds the credentials the browser sent; then the
        # page they unlock loads.
        sent = wait_until(lambda: next((x for x in server_log() if x["path"] == "/auth" and x["auth"] and x["t"] >= t),
                                       None), "the credentials typed into the sign-in box", alive=CURRENT.get("proc"))
        ok = sent and sent["auth"] == "Basic dWItdXNlcjp1Yi1wYXNz" and finished("https://public.test:8443/auth", after=t)
        return ok and f"/auth with {sent['auth']}"

    # The sign-in box: the right page is a link to /auth, which answers 401
    # until given the credentials; its sign-in box asks for them.
    dialog_run("sign-in box", "https://public.test:8443/link?to=/auth", click_right,
               lambda: (xdo("type", "ub-user"), xdo("key", "Tab"), xdo("type", "ub-pass"), xdo("key", "Return")),
               signed_in)

    # Escape cancels (M5, Q20): a confirm answers false, a prompt null even
    # with a text typed, and a sign-in box goes on without credentials, so
    # the server's own 401 page loads.
    dialog_run("confirm, Escape", "https://public.test:8443/dialogs?kind=confirm", click_right,
               lambda: xdo("key", "Escape"), outcome("confirm", "false"))
    dialog_run("prompt, Escape", "https://public.test:8443/dialogs?kind=prompt", click_right,
               lambda: (xdo("type", "ub-answer"), xdo("key", "Escape")), outcome("prompt", "null"))

    def not_signed_in(t):
        # The 401 page loads, and no credentials were ever sent.
        ok = finished("https://public.test:8443/auth", after=t)
        sent = [x for x in server_log() if x["path"] == "/auth" and x["auth"] and x["t"] >= t]
        return ok and not sent and "/auth loaded with no credentials"
    dialog_run("sign-in box, Escape", "https://public.test:8443/link?to=/auth", click_right,
               lambda: (xdo("type", "ub-user"), xdo("key", "Escape")), not_signed_in)


def dialog_box_event(after, kind=None):
    """The browser's own report that it drew a dialog's box (M5, Q20): its
    kind, its heading, and where the box, the panel under it and the page's
    view are, in window coordinates. None, with a failed check, if none
    comes: then the box on screen isn't the browser's."""
    return logged(lambda e: e["event"] == "dialog-box" and (kind is None or e["detail"]["kind"] == kind),
                  f"the browser's own {kind or 'dialog'} box drawn", after=after)


def scenario_dialog_box():
    """M5, Q20 (the Human's provisional default, 2026-11-19): on Linux the
    browser draws the page's dialogs itself, as on macOS (D152), not
    WebKitGTK. Checked here: the box is the browser's (it reports drawing
    it), headed by the page's host, in greys only, and stays inside its
    page's view even when the view is narrower than the box; the bar and
    the other rows go on working while a dialog shows, and a click on the
    dialog moves the focus to its page; and a sign-in box ends when its
    load fails (Stop), the box gone and nothing sent (D159). Return and
    Escape are `dialogs`'s.

    Round 2 of the review: the page under a box gets no key, even by Tab
    from the bar; the heading is the committed page's host, not a
    redirect's destination's; a tall message scrolls inside a box kept
    inside the page, its heading and buttons in sight; a field, its focus
    ring and the buttons are grey; the leave question (Escape stays, Return
    leaves); a page's dialog ends with its process; a sign-in box that
    WebKit no longer holds ends when the load fails (`Gone::Load`); and a
    password lasts until quit, beyond its view, and is forgotten once
    refused."""
    dialog_box_inside_run()
    dialog_box_usable_run()
    dialog_box_sign_in_stop_run()
    dialog_box_two_sign_ins_run()
    dialog_box_keys_run()
    dialog_box_redirect_run()
    dialog_box_tall_run()
    dialog_box_greys_run()
    dialog_box_leave_run()
    dialog_box_process_end_run()
    dialog_box_kept_password_run()
    dialog_box_wrong_password_run()


def dialog_parts(after):
    """The browser's report of where the shown box's fields and buttons
    are, once laid out (window coordinates), or None."""
    return logged(lambda e: e["event"] == "dialog-parts", "the box's parts laid out", after=after)


def inside(rect, area):
    x, y, w, h = rect
    ax, ay, aw, ah = area
    return ax <= x and ay <= y and x + w <= ax + aw and y + h <= ay + ah


def dialog_box_inside_run():
    """A pair, the dialogs page (an alert) left and /blue right. The divider
    is dragged so the left page is MIN_PAGE_WIDTH wide, narrower than the
    box; then a click on it asks. The box must be the browser's, and must
    not be drawn outside the left page: the right page beside where the box
    would spill shows the same with the dialog and
    once it is answered (the focus stays on the left page throughout)."""
    reset_server_log()
    data = WORK / f"dialog-box-{time.time_ns()}"
    write_rows(data, [("e2", ("e1", DIALOG_PAGE, "page"), ("e3", "https://public.test:8443/blue", "page"))])
    seen = {"moves": []}
    y = 400

    def drive(st):
        sel = handled(st, "pane", {"type": "select", "row": "e2"})
        wid = window_id()
        if not sel or not wid or not logged(loaded("e1"), "the dialogs page to load", after=sel["t"]) \
                or not logged(loaded("e3"), "the blue page to load", after=sel["t"]):
            return
        arr = logged(lambda e: e["event"] == "arrange" and e["detail"]["shown"] == ["e1", "e3"]
                     and isinstance(e["detail"]["left"], list), "the pair shown")
        seen["origin"] = window_origin(wid)
        if not arr or not seen["origin"]:
            return
        left = arr["detail"]["left"]
        x0 = left[0] + left[2] + DIVIDER_WIDTH // 2
        t = time.time()
        pointer_drag([x0, x0 - 100, x0 - 200, x0 - 300, 50], y, seen)
        narrow = logged(lambda e: e["event"] == "arrange" and e["detail"]["shown"] == ["e1", "e3"]
                        and isinstance(e["detail"]["left"], list) and e["detail"]["left"][2] == MIN_PAGE_WIDTH,
                        "the left page at its narrowest", after=t)
        if not narrow:
            return
        lx, ly, lw, lh = seen["view"] = narrow["detail"]["left"]
        mid = ly + lh // 2
        # Beside the left page, where a box wider than it would spill: the
        # right page just past the divider, and further in. (Not the bar:
        # its buttons change with the page's state, and the box, centred
        # and short, is far from it.)
        seen["outside"] = [(lx + lw + DIVIDER_WIDTH + 8, mid), (lx + lw + DIVIDER_WIDTH + 100, mid),
                           (lx + lw + DIVIDER_WIDTH + 8, mid - 40)]
        t = seen["t"] = time.time()
        xdo("mousemove", "--window", wid, str(lx + lw // 2), str(y), "click", "1")
        if not wait_server(lambda p: p.startswith("/report/dialog-clicked?kind=alert"), "the page's click", after=t):
            return
        box = dialog_box_event(t, "alert")
        seen["box"] = box and box["detail"]
        parts = dialog_parts(t)
        seen["parts"] = parts and parts["detail"]
        seen["during"] = shows(lambda: window_pixels(wid, [(lx + lw // 2, mid)]), lambda v: v and v != [GREEN],
                               "the alert drawn over the left page")
        seen["outside_during"] = window_pixels(wid, seen["outside"])
        if seen["box"]:
            bx, by, bw, bh = seen["box"]["box"]
            # The box's part inside the view, every 3 px.
            x1, y1, x2, y2 = max(bx, lx), max(by, ly), min(bx + bw, lx + lw), min(by + bh, ly + lh)
            seen["grid"] = rgb_at(wid, [(x, yy) for x in range(x1 + 1, x2 - 1, 3) for yy in range(y1 + 1, y2 - 1, 3)])
        screenshot("dialog-box-narrow")
        seen["answered"] = time.time()
        xdo("key", "Return")
        seen["report"] = wait_server(lambda p: p.startswith("/report/dialog?"), "the alert's answer",
                                     after=seen["answered"])
        seen["after"] = shows(lambda: window_pixels(wid, [(lx + lw // 2, mid)]), lambda v: v == [GREEN],
                              "the alert gone")
        seen["outside_after"] = window_pixels(wid, seen["outside"])
    steps_run(None, drive, data_dir=data)
    label = "dialog box: a page narrower than the box"
    box = seen.get("box") or {}
    view = seen.get("view")
    check(f"{label}: control: the left page was made {MIN_PAGE_WIDTH} px wide, narrower than the box",
          bool(view) and view[2] == MIN_PAGE_WIDTH, view)
    check(f"{label}: the box is the browser's own (it reports drawing the alert's box)", bool(box), box)
    check(f"{label}: ... headed by the page's host", box.get("heading") == "public.test", box.get("heading"))
    check(f"{label}: ... over the page's view only (the panel under it is the view's rectangle)",
          bool(view) and box.get("panel") == view, (box.get("panel"), view))
    parts = seen.get("parts") or {}
    check(f"{label}: ... made to fit the view: its width the view's, its buttons inside the view",
          bool(view) and bool(box.get("box")) and box["box"][2] <= view[2] and len(parts.get("buttons") or []) == 1
          and all(inside(b, view) for b in parts["buttons"]), (box.get("box"), parts, view))
    outside = (seen.get("outside_during"), seen.get("outside_after"))
    check(f"{label}: ... and nothing of it is drawn outside the view (beside it, on the right page, the same "
          "with the dialog and without)", outside[0] is not None and outside[0] == outside[1],
          outside)
    grid = [p for p in seen.get("grid") or [] if p]
    check(f"{label}: ... drawn in greys only (every {3}rd pixel of the box inside the view: red, green and blue equal)",
          len(grid) > 100 and all(r == g == b for r, g, b in grid),
          (len(grid), sorted({p for p in grid if not p[0] == p[1] == p[2]})[:8]))
    check(f"{label}: the alert drawn, then answered by Return, once, and gone",
          (seen.get("during") or [GREEN]) != [GREEN] and bool(seen.get("report"))
          and seen["report"]["path"] == "/report/dialog?kind=alert&r=undefined" and seen.get("after") == [GREEN],
          (seen.get("during"), seen.get("report"), seen.get("after")))


def dialog_box_usable_run():
    """A pair (e2: /blue | the dialogs page, an alert) and another row (e4:
    /blue?n=4). With the alert showing on the right page: a click on the
    left page moves the focus there, and the bar navigates it; the other
    row is selected and shown, and e2 again, the alert still drawn and
    still unanswered; then a click on the alert moves the focus to its page
    (the panel under the box passes the page's click on), and Return
    answers it, once."""
    reset_server_log()
    data = WORK / f"dialog-box-{time.time_ns()}"
    other = "https://public.test:8443/blue?n=4"
    to = "https://public.test:8443/blue?n=2"
    write_rows(data, [("e2", ("e1", "https://public.test:8443/blue", "page"), ("e3", DIALOG_PAGE, "page")),
                      ("e4", ("e5", other, "page"), None)])
    seen = {}
    points = [DIALOG_RIGHT, DIALOG_RIGHT_EDGE]

    def drawn(v):
        return v and v[0] != v[1]

    def drive(st):
        sel = handled(st, "pane", {"type": "select", "row": "e2"})
        wid = window_id()
        if not sel or not wid or not logged(loaded("e1"), "the left page to load", after=sel["t"]) \
                or not logged(loaded("e3"), "the dialogs page to load", after=sel["t"]):
            return
        t = seen["t"] = time.time()
        xdo("mousemove", "--window", wid, *map(str, R_PAIR), "click", "1")
        if not wait_server(lambda p: p.startswith("/report/dialog-clicked?kind=alert"), "the page's click", after=t):
            return
        seen["shown"] = shows(lambda: window_pixels(wid, points), drawn, "the alert drawn over the right page")
        if not drawn(seen["shown"]):
            return
        t = time.time()
        xdo("mousemove", "--window", wid, *map(str, L_PAIR), "click", "1")
        seen["left_clicked"] = logged(is_event("view-clicked", page="e1"), "the click on the left page", after=t)
        t = time.time()
        if handled(st, "bar", {"type": "navigate", "input": to}):
            seen["navigated"] = logged(lambda e: loaded("e1")(e) and e["detail"]["url"] == to,
                                       "the left page to load the address", after=t)
        seen["after_bar"] = window_pixels(wid, points)
        t = time.time()
        if handled(st, "pane", {"type": "select", "row": "e4"}):
            seen["other_row"] = logged(lambda e: e["event"] == "arrange" and e["detail"]["shown"] == ["e5"],
                                       "the other row shown", after=t)
            seen["other_px"] = shows(lambda: window_pixels(wid, [DR_MID, DR_EDGE]), lambda v: v == [BLUE, BLUE],
                                     "the other row's page drawn, no box over it")
        t = time.time()
        if handled(st, "pane", {"type": "select", "row": "e2"}) and \
                logged(lambda e: e["event"] == "arrange" and e["detail"]["shown"] == ["e1", "e3"], "e2 again", after=t):
            seen["back"] = shows(lambda: window_pixels(wid, points), drawn, "the alert drawn again")
        seen["unanswered"] = [e["path"] for e in server_log() if e["path"].startswith("/report/dialog?")]
        t = time.time()
        xdo("mousemove", "--window", wid, *map(str, DIALOG_RIGHT), "click", "1")
        seen["dialog_clicked"] = logged(is_event("view-clicked", page="e3"), "the click on the alert", after=t)
        if seen["dialog_clicked"]:
            logged(is_event("focus", page="e3"), "the focus on the right page", after=t)
        t = seen["answered"] = time.time()
        xdo("key", "Return")
        seen["report"] = wait_server(lambda p: p.startswith("/report/dialog?"), "the alert's answer", after=t)
        seen["gone"] = shows(lambda: window_pixels(wid, points), lambda v: v and v[0] == v[1], "the alert gone")
    steps_run(None, drive, data_dir=data)
    label = "dialog box: the rest of the browser while a dialog shows"
    check(f"{label}: control: the alert was drawn over the right page", drawn(seen.get("shown")), seen.get("shown"))
    check(f"{label}: a click on the other page of the pair reaches it", bool(seen.get("left_clicked")))
    check(f"{label}: ... and the bar navigates it", bool(seen.get("navigated")))
    check(f"{label}: ... the alert still drawn", drawn(seen.get("after_bar")), seen.get("after_bar"))
    check(f"{label}: another row is selected and shown", bool(seen.get("other_row")))
    check(f"{label}: ... with no box over it (its page blue in the middle and the corner)",
          seen.get("other_px") == [BLUE, BLUE], seen.get("other_px"))
    check(f"{label}: ... and back on the row, the alert is still drawn, unanswered",
          drawn(seen.get("back")) and seen.get("unanswered") == [], (seen.get("back"), seen.get("unanswered")))
    check(f"{label}: a click on the alert moves the focus to its page (the page's click is reported)",
          bool(seen.get("dialog_clicked")))
    check(f"{label}: ... and Return answers it, once, and it goes",
          bool(seen.get("report")) and seen["report"]["path"] == "/report/dialog?kind=alert&r=undefined"
          and [e["path"] for e in server_log() if e["path"].startswith("/report/dialog?")] ==
          ["/report/dialog?kind=alert&r=undefined"] and bool(seen.get("gone")) and seen["gone"][0] == seen["gone"][1],
          (seen.get("report"), seen.get("gone")))


def dialog_box_sign_in_stop_run():
    """D159: a sign-in box ends with its load. One page row, a link to
    /auth, which answers 401; its sign-in box shows; then Stop, which fails
    the load: the box goes, and no credentials are sent (nothing was
    typed, and nothing is answered as if it had been)."""
    reset_server_log()
    data = WORK / f"dialog-box-{time.time_ns()}"
    write_rows(data, [("e2", ("e1", "https://public.test:8443/link?to=/auth", "page"), None)])
    seen = {}
    points = [DR_MID, DR_EDGE]

    def drive(st):
        sel = handled(st, "pane", {"type": "select", "row": "e2"})
        wid = window_id()
        if not sel or not wid or not logged(loaded("e1"), "the link page to load", after=sel["t"]):
            return
        seen["before"] = shows(lambda: window_pixels(wid, points), lambda v: v and v[0] == v[1], "the link page drawn")
        t = seen["t"] = time.time()
        xdo("mousemove", "--window", wid, *map(str, DR_MID), "click", "1")
        if not wait_server(lambda p: p == "/auth", "the link followed to /auth", after=t):
            return
        seen["during"] = shows(lambda: window_pixels(wid, points), lambda v: v and v[0] != v[1],
                               "the sign-in box drawn")
        if not seen["during"] or seen["during"][0] == seen["during"][1]:
            return
        t = seen["stopped"] = time.time()
        if not handled(st, "bar", {"type": "stop"}):
            return
        seen["failed"] = logged(lambda e: e["event"] == "main-load-failed" and e["detail"]["entry"] == "e1",
                                "the load to fail", after=t)
        seen["after"] = shows(lambda: window_pixels(wid, points), lambda v: v and v[0] == v[1], "the sign-in box gone")
        # Nothing sent after Stop: watched 2 s, as dialog_stop_run (DIALOG_STOP_WATCH).
        watch_on(t, DIALOG_STOP_WATCH)
    steps_run(None, drive, data_dir=data)
    label = "dialog box: a sign-in box when its load fails"
    t = seen.get("t") or 0
    check(f"{label}: control: the sign-in box was drawn over the page",
          bool(seen.get("during")) and seen["during"][0] != seen["during"][1], seen.get("during"))
    check(f"{label}: control: Stop failed the load", bool(seen.get("failed")))
    check(f"{label}: the box goes with its load (the page's middle like its corner again)",
          bool(seen.get("after")) and seen["after"][0] == seen["after"][1], (seen.get("during"), seen.get("after")))
    sent = [x for x in server_log() if x["path"] == "/auth" and x["t"] >= t]
    check(f"{label}: ... and nothing is sent for it (/auth asked for once, with no credentials)",
          bool(t) and len(sent) == 1 and not sent[0]["auth"], sent)


def one_page_row(url):
    """A data folder with one row, e2, holding the page e1 at `url`."""
    data = WORK / f"dialog-box-{time.time_ns()}"
    write_rows(data, [("e2", ("e1", url, "page"), None)])
    return data


def select_e2(st, wait_load=True):
    """Selects row e2 and, with `wait_load`, waits for e1 to load; returns the window's id or None."""
    sel = handled(st, "pane", {"type": "select", "row": "e2"})
    wid = window_id()
    if not sel or not wid or (wait_load and not logged(loaded("e1"), "the page to load", after=sel["t"])):
        return None
    return wid


def box_drawn(wid, what="the box drawn"):
    return shows(lambda: window_pixels(wid, [DR_MID, DR_EDGE]), lambda v: v and v[0] != v[1], what)


def box_gone(wid, what="the box gone"):
    return shows(lambda: window_pixels(wid, [DR_MID, DR_EDGE]), lambda v: v and v[0] == v[1], what)


def drawn(v):
    return bool(v) and v[0] != v[1]


def dialog_box_two_sign_ins_run():
    """`Gone::Load`: a page whose load is held (an image waits on the
    harness) asks two sign-in boxes, of two realms, for two images: the
    first shows, the second waits behind it. WebKit holds only the newest
    request, and cancels only that one when the load fails; the first,
    shown, is ended by the browser (`end_dialogs(Gone::Load)`). Stop
    fails the load: both go, and no credentials are sent."""
    reset_server_log()
    gate = f"two-{time.time_ns()}"
    seen = {}

    def drive(st):
        wid = select_e2(st, wait_load=False)
        if not wid:
            return
        seen["asked"] = wait_until(lambda: len([e for e in events(CURRENT.get("log")) if e["event"] == "dialog-asked"
                                                and e["detail"]["kind"] == "sign-in"]) >= 2,
                                   "both sign-ins asked", alive=CURRENT.get("proc"))
        seen["during"] = box_drawn(wid, "a sign-in box drawn")
        if not drawn(seen["during"]):
            return
        ts = seen["stopped"] = time.time()
        if not handled(st, "bar", {"type": "stop"}):
            return
        seen["failed"] = logged(lambda e: e["event"] == "main-load-failed" and e["detail"]["entry"] == "e1",
                                "the load to fail", after=ts)
        seen["after"] = box_gone(wid, "both boxes gone")
        watch_on(ts, DIALOG_STOP_WATCH)
        seen["still"] = window_pixels(wid, [DR_MID, DR_EDGE])
        direct_get(f"http://127.0.0.1:8080/release/{gate}")
    steps_run(None, drive, data_dir=one_page_row(f"https://public.test:8443/dialog-two-sign-ins?gate={gate}"))
    label = "dialog box: two sign-in boxes when the load fails"
    check(f"{label}: control: both were asked, and one drawn", bool(seen.get("asked")) and drawn(seen.get("during")),
          seen.get("during"))
    check(f"{label}: control: Stop failed the load", bool(seen.get("failed")))
    check(f"{label}: both go with the load (the page's middle like its corner, {DIALOG_STOP_WATCH} s on)",
          bool(seen.get("still")) and seen["still"][0] == seen["still"][1], (seen.get("after"), seen.get("still")))
    sent = [x for x in server_log() if x["path"].startswith("/auth") and x["auth"]]
    check(f"{label}: ... and no credentials are sent", not sent, sent)


def dialog_box_keys_run():
    """The page under a box gets no key. The page reports every keydown;
    a click asks for /auth from script, whose sign-in box shows (the page
    itself isn't held). Then the bar's address field is clicked, and Tab
    and a digit are pressed, ten times: the keyboard goes round the bar
    and the box, never into the page."""
    reset_server_log()
    seen = {}

    def drive(st):
        wid = select_e2(st)
        if not wid:
            return
        # Control: with no box, a key typed reaches the page's listener.
        seen["control_t"] = time.time()
        xdo("key", "q")
        seen["control"] = wait_server(lambda p: p.startswith("/key?name=dk") and p.endswith("k=q"),
                                      "a key reaching the page with no box", after=seen["control_t"])
        t = time.time()
        xdo("mousemove", "--window", wid, *map(str, DR_EDGE), "click", "1")
        if not wait_server(lambda p: p == "/report/dk-clicked", "the page's click", after=t):
            return
        seen["box"] = dialog_box_event(t, "sign-in")
        seen["during"] = box_drawn(wid, "the sign-in box drawn")
        tk = seen["t"] = time.time()
        xdo("mousemove", "--window", wid, "600", "22", "click", "1")
        for i in range(10):
            xdo("key", "Tab")
            xdo("type", str(i))
        watch_on(tk, 2.0)
        seen["still"] = window_pixels(wid, [DR_MID, DR_EDGE])
        screenshot("dialog-box-keys")
        t2 = time.time()
        xdo("mousemove", "--window", wid, *map(str, DR_MID), "click", "1")
        xdo("key", "Escape")
        seen["answered"] = wait_server(lambda p: p.startswith("/report/dk-auth"), "the sign-in answered", after=t2)
        seen["end"] = time.time()
    steps_run(None, drive, data_dir=one_page_row("https://public.test:8443/dialog-keys"))
    label = "dialog box: keys while a box shows"
    t = seen.get("t")
    check(f"{label}: control: the sign-in box was drawn, and still is after the keys",
          bool(seen.get("box")) and drawn(seen.get("still")), seen.get("still"))
    check(f"{label}: control: with no box, a key typed reaches the page's listener", bool(seen.get("control")))
    keys = [e["path"] for e in server_log() if t and e["path"].startswith("/key?name=dk") and t <= e["t"]
            < seen.get("end", 0)]
    check(f"{label}: Tab from the bar and digits never reach the page under the box", bool(t) and keys == [], keys)


def dialog_box_redirect_run():
    """The heading names the committed page. A page on other.test goes,
    through a redirect, to a page on public.test whose body is held, so
    nothing commits; then the old page, still other.test's, asks a
    prompt: its heading must be other.test, not the redirect's
    destination. Escape answers it null."""
    reset_server_log()
    gate = f"dar-{time.time_ns()}"
    seen = {}

    def drive(st):
        wid = select_e2(st)
        if not wid:
            return
        t = seen["t"] = time.time()
        xdo("mousemove", "--window", wid, *map(str, DR_MID), "click", "1")
        seen["held"] = wait_server(lambda p: p.startswith("/held-page-answered?tag=dar"), "the held page answered",
                                   after=t)
        seen["asking"] = wait_server(lambda p: p == "/report/redirect-asking", "the old page asking", after=t)
        box = dialog_box_event(t, "prompt")
        seen["box"] = box and box["detail"]
        screenshot("dialog-box-redirect")
        ta = time.time()
        xdo("key", "Escape")
        seen["answer"] = wait_server(lambda p: p.startswith("/report/redirect-answered"), "the prompt answered",
                                     after=ta)
        direct_get(f"http://127.0.0.1:8080/release/{gate}")
    steps_run(None, drive, data_dir=one_page_row(f"https://other.test:8443/dialog-after-redirect?gate={gate}"))
    label = "dialog box: a page's prompt during its own navigation"
    check(f"{label}: control: the redirect's destination was answered, held, before the page asked",
          bool(seen.get("held")) and bool(seen.get("asking")) and seen["held"]["t"] <= seen["asking"]["t"],
          (seen.get("held"), seen.get("asking")))
    box = seen.get("box") or {}
    check(f"{label}: the heading is the committed page's host (other.test), not the destination's",
          box.get("heading") == "other.test", box.get("heading"))
    check(f"{label}: ... and Escape answers it null", bool(seen.get("answer"))
          and seen["answer"]["path"] == "/report/redirect-answered?r=null", seen.get("answer"))


def dialog_box_tall_run():
    """A prompt of 60 lines: the box stays inside the page's view, its
    heading at the top and its buttons in sight; the message scrolls."""
    reset_server_log()
    seen = {}

    def drive(st):
        wid = select_e2(st)
        if not wid:
            return
        t = time.time()
        xdo("mousemove", "--window", wid, *map(str, DR_MID), "click", "1")
        if not wait_server(lambda p: p == "/report/tall-asking", "the page asking", after=t):
            return
        box = dialog_box_event(t, "prompt")
        seen["box"] = box and box["detail"]
        parts = dialog_parts(t)
        seen["parts"] = parts and parts["detail"]
        screenshot("dialog-box-tall")
        ta = time.time()
        xdo("type", "tall")
        xdo("key", "Return")
        seen["answer"] = wait_server(lambda p: p.startswith("/report/tall-answered"), "the prompt answered", after=ta)
    steps_run(None, drive, data_dir=one_page_row("https://public.test:8443/dialog-tall?n=60"))
    label = "dialog box: a prompt of 60 lines"
    box, parts = seen.get("box") or {}, seen.get("parts") or {}
    view = box.get("view")
    check(f"{label}: the box is inside the page's view", bool(view) and inside(box.get("box", [0, 0, 0, 0]), view),
          (box.get("box"), view))
    check(f"{label}: ... its heading, field and buttons inside it too",
          bool(view) and bool(parts.get("heading")) and len(parts.get("fields") or []) == 1
          and len(parts.get("buttons") or []) == 2
          and all(inside(r, view) for r in [parts["heading"], *parts["fields"], *parts["buttons"]]), (parts, view))
    check(f"{label}: ... and the field still takes the answer", bool(seen.get("answer"))
          and seen["answer"]["path"] == "/report/tall-answered?r=tall", seen.get("answer"))


def dialog_box_greys_run():
    """A prompt over a full-width page, its field focused: every pixel of
    the field's frame and focus ring (3 px around it), of each button, and
    every 3rd of the rest of the box, has red, green and blue equal."""
    reset_server_log()
    seen = {}

    def drive(st):
        wid = select_e2(st)
        if not wid:
            return
        t = time.time()
        xdo("mousemove", "--window", wid, *map(str, DR_MID), "click", "1")
        if not wait_server(lambda p: p.startswith("/report/dialog-clicked?kind=prompt"), "the click", after=t):
            return
        box = dialog_box_event(t, "prompt")
        parts = dialog_parts(t)
        seen["drawn"] = box_drawn(wid)
        if not box or not parts:
            return
        bx, by, bw, bh = box["detail"]["box"]
        fx, fy, fw, fh = parts["detail"]["fields"][0]
        ring = [(x, y) for x in range(fx - 3, fx + fw + 3) for y in (fy - 3, fy - 2, fy - 1, fy, fy + fh - 1, fy + fh,
                                                                   fy + fh + 1, fy + fh + 2)]
        ring += [(x, y) for y in range(fy - 3, fy + fh + 3) for x in (fx - 3, fx - 2, fx - 1, fx, fx + fw - 1, fx + fw,
                                                                    fx + fw + 1, fx + fw + 2)]
        field = [(x, y) for x in range(fx, fx + fw) for y in range(fy, fy + fh)]
        buttons = [(x, y) for (ux, uy, uw, uh) in parts["detail"]["buttons"] for x in range(ux, ux + uw)
                   for y in range(uy, uy + uh)]
        rest = [(x, y) for x in range(bx + 1, bx + bw - 1, 3) for y in range(by + 1, by + bh - 1, 3)]
        seen["px"] = {k: [p for p in rgb_at(wid, pts) if p] for k, pts in
                      [("ring", ring), ("field", field), ("buttons", buttons), ("rest", rest)]}
        screenshot("dialog-box-greys")
        xdo("key", "Escape")
    steps_run(None, drive, data_dir=one_page_row("https://public.test:8443/dialogs?kind=prompt"))
    label = "dialog box: greys only"
    px = seen.get("px") or {}
    for part in ["ring", "field", "buttons", "rest"]:
        got = px.get(part) or []
        check(f"{label}: the {part} ({len(got)} pixels): red, green and blue equal",
              len(got) > 50 and all(r == g == b for r, g, b in got),
              sorted({p for p in got if not p[0] == p[1] == p[2]})[:8])


def dialog_box_leave_run():
    """The leave question (beforeunload): a click on the page navigates
    it, and the page asks to stay. Escape stays: the box goes, and the
    navigation doesn't happen (watched 2 s). A second click asks again,
    and Return leaves: the next page loads."""
    reset_server_log()
    seen = {}

    def drive(st):
        wid = select_e2(st)
        if not wid:
            return
        t = time.time()
        xdo("mousemove", "--window", wid, *map(str, DR_MID), "click", "1")
        box = dialog_box_event(t, "leave")
        seen["box"] = box and box["detail"]
        seen["drawn"] = box_drawn(wid, "the leave question drawn")
        ts = seen["stay"] = time.time()
        xdo("key", "Escape")
        seen["gone"] = box_gone(wid, "the leave question gone")
        watch_on(ts, DIALOG_STOP_WATCH)
        seen["stayed"] = [e["path"] for e in server_log() if e["path"].startswith("/blue?from=leave")]
        t2 = time.time()
        xdo("mousemove", "--window", wid, *map(str, DR_MID), "click", "1")
        seen["again"] = dialog_box_event(t2, "leave")
        tr = time.time()
        xdo("key", "Return")
        seen["left"] = logged(lambda e: loaded("e1")(e) and e["detail"]["url"].endswith("/blue?from=leave"),
                              "the next page loaded", after=tr)
    steps_run(None, drive, data_dir=one_page_row("https://public.test:8443/dialog-leave"))
    label = "dialog box: the leave question"
    check(f"{label}: it is the browser's, headed by the page's host",
          (seen.get("box") or {}).get("heading") == "public.test" and drawn(seen.get("drawn")), seen.get("box"))
    check(f"{label}: Escape stays on the page (the box gone, the next page never asked for)",
          bool(seen.get("gone")) and seen["gone"][0] == seen["gone"][1] and seen.get("stayed") == [],
          (seen.get("gone"), seen.get("stayed")))
    check(f"{label}: asked again, Return leaves (the next page loads)",
          bool(seen.get("again")) and bool(seen.get("left")))


def web_processes(pid):
    """The WebKitWebProcess processes under `pid`, by /proc."""
    import os
    kids = {}
    for p in os.listdir("/proc"):
        if p.isdigit():
            try:
                ppid = int(open(f"/proc/{p}/stat").read().rsplit(")", 1)[1].split()[1])
            except (OSError, ValueError, IndexError):
                continue
            kids.setdefault(ppid, []).append(int(p))
    out, todo = [], [pid]
    while todo:
        for c in kids.get(todo.pop(), []):
            todo.append(c)
            try:
                if "WebKitWebProcess" in open(f"/proc/{c}/cmdline").read():
                    out.append(c)
            except OSError:
                pass
    return set(out)


def dialog_box_process_end_run():
    """A page's dialog ends with its process (D159): an alert shows; the
    page's web process (the one made for its view) is killed; the box
    goes."""
    import os
    import signal
    reset_server_log()
    seen = {}

    def drive(st):
        if not bar_ready():
            return
        before = web_processes(CURRENT["proc"].pid)
        wid = select_e2(st)
        if not wid:
            return
        seen["procs"] = web_processes(CURRENT["proc"].pid) - before
        t = time.time()
        xdo("mousemove", "--window", wid, *map(str, DR_MID), "click", "1")
        seen["box"] = dialog_box_event(t, "alert")
        seen["drawn"] = box_drawn(wid, "the alert drawn")
        if not drawn(seen["drawn"]) or not seen["procs"]:
            return
        for p in seen["procs"]:
            os.kill(p, signal.SIGKILL)
        seen["gone"] = box_gone(wid, "the alert gone with its process")
        screenshot("dialog-box-process-end")
    steps_run(None, drive, data_dir=one_page_row(DIALOG_PAGE))
    label = "dialog box: a page's alert when its process ends"
    check(f"{label}: control: the alert drawn, and the view's own web process found",
          bool(seen.get("box")) and drawn(seen.get("drawn")) and len(seen.get("procs") or ()) >= 1,
          (seen.get("drawn"), seen.get("procs")))
    check(f"{label}: the box goes", bool(seen.get("gone")) and seen["gone"][0] == seen["gone"][1], seen.get("gone"))


def dialog_box_kept_password_run():
    """M5 T18 on Linux: a password lasts until quit, beyond its view. Two
    rows, each a link to /auth. In e2, the user signs in; e2's page is
    closed (its view, and its site-data store, go); then e4's page, a new
    view, follows its link: the server gets the password, and no box is
    drawn."""
    reset_server_log()
    data = WORK / f"dialog-box-{time.time_ns()}"
    link = "https://public.test:8443/link?to=/auth"
    write_rows(data, [("e2", ("e1", link, "page"), None), ("e4", ("e3", link, "page"), None)])
    seen = {}
    want = "Basic dWItdXNlcjp1Yi1wYXNz"

    def drive(st):
        wid = select_e2(st)
        if not wid:
            return
        t = time.time()
        xdo("mousemove", "--window", wid, *map(str, DR_MID), "click", "1")
        if not dialog_box_event(t, "sign-in"):
            return
        xdo("type", "ub-user")
        xdo("key", "Tab")
        xdo("type", "ub-pass")
        xdo("key", "Return")
        seen["first"] = wait_server(lambda p: p == "/auth", "the first sign-in", after=t) and \
            finished("https://public.test:8443/auth", after=t)
        tc = time.time()
        if not handled(st, "pane", {"type": "close", "page": "e1"}) or \
                not logged(is_event("entry-stopped", entry="e1"), "e2's page closed, its view stopped", after=tc):
            return
        seen["closed"] = True
        ts = time.time()
        if not handled(st, "pane", {"type": "select", "row": "e4"}) or \
                not logged(loaded("e3"), "e4's page loaded", after=ts):
            return
        t2 = seen["t2"] = time.time()
        xdo("mousemove", "--window", wid, *map(str, DR_MID), "click", "1")
        seen["second"] = wait_until(lambda: next((x for x in server_log() if x["path"] == "/auth" and x["auth"]
                                                  and x["t"] >= t2), None), "the second page's credentials",
                                    alive=CURRENT.get("proc"))
        seen["loaded"] = finished("https://public.test:8443/auth", after=t2)
    steps_run(None, drive, data_dir=data)
    label = "dialog box: a password kept until quit"
    check(f"{label}: control: the user signed in in e2, and e2's page was closed",
          bool(seen.get("first")) and bool(seen.get("closed")))
    t2 = seen.get("t2")
    boxes = [e for e in events(CURRENT.get("log")) if t2 and e["event"] == "dialog-box" and e["t"] >= t2]
    check(f"{label}: another view's request for the same realm is answered with it: the server gets it, the page loads",
          bool(seen.get("second")) and seen["second"]["auth"] == want and bool(seen.get("loaded")), seen.get("second"))
    check(f"{label}: ... and no box is drawn for it", bool(t2) and boxes == [], boxes)


def dialog_box_wrong_password_run():
    """A refused password is forgotten, so a refusal can't loop: a wrong
    password typed in the box is sent once, refused (401), and the box
    shows again, the name filled in."""
    reset_server_log()
    seen = {}
    wrong = "Basic dWItdXNlcjp3cm9uZw=="  # ub-user:wrong

    def drive(st):
        wid = select_e2(st)
        if not wid:
            return
        t = time.time()
        xdo("mousemove", "--window", wid, *map(str, DR_MID), "click", "1")
        if not dialog_box_event(t, "sign-in"):
            return
        xdo("type", "ub-user")
        xdo("key", "Tab")
        xdo("type", "wrong")
        tw = seen["t"] = time.time()
        xdo("key", "Return")
        seen["sent"] = wait_until(lambda: next((x for x in server_log() if x["path"] == "/auth" and x["auth"] == wrong
                                                and x["t"] >= tw), None), "the wrong password sent",
                                  alive=CURRENT.get("proc"))
        seen["again"] = dialog_box_event(tw, "sign-in")
        watch_on(tw, DIALOG_STOP_WATCH)
        seen["drawn"] = window_pixels(wid, [DR_MID, DR_EDGE])
        xdo("key", "Escape")
    steps_run(None, drive, data_dir=one_page_row("https://public.test:8443/link?to=/auth"))
    label = "dialog box: a wrong password"
    t = seen.get("t")
    sent = [x["auth"] for x in server_log() if t and x["path"] == "/auth" and x["auth"] and x["t"] >= t]
    check(f"{label}: it is sent once, and refused", sent == [wrong], sent)
    check(f"{label}: ... and the box shows again", bool(seen.get("again")) and drawn(seen.get("drawn")),
          seen.get("drawn"))


DR_MID, DR_EDGE = (600, 420), (100, 120)  # a full-width page's middle (where the alert is drawn) and its corner


DIALOG_PAGE = "https://public.test:8443/dialogs?kind=alert"


def dialog_focused(a, b=None):
    """The browser's reports that the keyboard went into a dialog (its
    panel or a field), logged at or after `a` and before `b`."""
    return ev_between("dialog-focused", a, b)


def scenario_dialog_hidden_row():
    """M5, Q20's review, round 3: a dialog in a row that isn't shown takes
    no key. Rows: e2 (e1, the dialogs page, a prompt) and e4 (e3, /blue).
    A click on e1 asks its prompt, which takes the keyboard. Then e4 is
    selected, e2's view moved off the window with its box (D30), and the
    bar's address field clicked, and Tab and a digit pressed ten times:
    the keyboard must never go into e1's prompt, and the prompt stays
    unanswered. Then e2 again, and a click on the box: the prompt takes the
    keyboard again, and the text typed and Return answer it with that text alone
    (no digit typed while it was hidden)."""
    reset_server_log()
    data = WORK / f"dialog-hidden-row-{time.time_ns()}"
    write_rows(data, [("e2", ("e1", "https://public.test:8443/dialogs?kind=prompt", "page"), None),
                      ("e4", ("e3", "https://public.test:8443/blue?n=4", "page"), None)])
    seen = {}

    def drive(st):
        wid = select_e2(st)
        if not wid:
            return
        t = time.time()
        xdo("mousemove", "--window", wid, *map(str, DR_MID), "click", "1")
        if not wait_server(lambda p: p.startswith("/report/dialog-clicked?kind=prompt"), "the page's click", after=t):
            return
        seen["box"] = dialog_box_event(t, "prompt")
        seen["focused_first"] = logged(lambda e: e["event"] == "dialog-focused", "the prompt taking the keyboard",
                                       after=t)
        t = time.time()
        if not handled(st, "pane", {"type": "select", "row": "e4"}) or \
                not logged(lambda e: e["event"] == "arrange" and e["detail"]["shown"] == ["e3"], "e4 shown", after=t):
            return
        seen["other"] = shows(lambda: window_pixels(wid, [DR_MID, DR_EDGE]), lambda v: v == [BLUE, BLUE],
                              "e4's page drawn, no box over it")
        tk = seen["t"] = time.time()
        xdo("mousemove", "--window", wid, "600", "22", "click", "1")
        for i in range(10):
            xdo("key", "Tab")
            xdo("type", str(i))
        watch_on(tk, 2.0)
        seen["end"] = time.time()
        seen["hidden_reports"] = [e["path"] for e in server_log() if e["path"].startswith("/report/dialog?")]
        t = time.time()
        if not handled(st, "pane", {"type": "select", "row": "e2"}) or \
                not logged(lambda e: e["event"] == "arrange" and e["detail"]["shown"] == ["e1"], "e2 again", after=t):
            return
        seen["back"] = box_drawn(wid, "the prompt drawn again")
        xdo("mousemove", "--window", wid, *map(str, DR_MID), "click", "1")
        seen["focused_back"] = logged(lambda e: e["event"] == "dialog-focused", "the prompt taking the keyboard again",
                                      after=t)
        ta = time.time()
        xdo("type", "back")
        xdo("key", "Return")
        seen["answer"] = wait_server(lambda p: p.startswith("/report/dialog?"), "the prompt answered", after=ta)
    steps_run(None, drive, data_dir=data)
    label = "dialog box: a prompt in a row that isn't shown"
    check(f"{label}: control: the prompt was the browser's box, and took the keyboard",
          bool(seen.get("box")) and bool(seen.get("focused_first")))
    check(f"{label}: control: the other row was shown, with no box over it", seen.get("other") == [BLUE, BLUE],
          seen.get("other"))
    t, end = seen.get("t"), seen.get("end")
    hidden = dialog_focused(t, end) if t else None
    check(f"{label}: Tab from the bar and digits never put the keyboard in the hidden row's prompt",
          bool(t) and hidden == [], hidden)
    check(f"{label}: ... and the prompt is not answered while hidden", seen.get("hidden_reports") == [],
          seen.get("hidden_reports"))
    check(f"{label}: back on its row (and a click on the box), it takes the keyboard again",
          drawn(seen.get("back")) and bool(seen.get("focused_back")), (seen.get("back"), seen.get("focused_back")))
    check(f"{label}: ... and it takes keys: the text typed and Return answer it with that text alone",
          bool(seen.get("answer")) and seen["answer"]["path"] == "/report/dialog?kind=prompt&r=back",
          seen.get("answer"))


def scenario_dialog_reload():
    """M5 T7, for T17 (dialogs end when you navigate; D159's intent, the
    Human, 2026-11-19): the focused page's navigations while its alert is
    showing. The browser draws the alert, over the page (M5, Q20; before,
    WebKitGTK drew it), while the page's script waits in `alert()`. Before T17 a reload waited behind the
    alert until it was answered, on Linux and on macOS. The claim checked
    here is the one T17 makes for every system: Reload, Back, Forward and
    a typed address don't wait behind the dialog showing: each, sent with the alert
    unanswered, commits and loads a page, and the alert is gone, answered
    (the page reports `alert()` returned). Reload under a confirm and under
    a prompt too: each is answered as cancelled (`false`, `null`), once. If one fails because the load
    doesn't come, the scenario then answers the alert (Return) and reports
    whether the load came after that: it waited behind the alert. And Stop
    doesn't end the alert: the page stays, so its dialog stays.

    Each is its own run, on one page row (e2: e1, /dialogs?kind=<the
    dialog>, one colour, which shows that dialog on a click). Back's run
    first goes from that page to /dialogs?kind=alert&n=2 (typed, no
    dialog), so it has a page to go back to; Forward's then goes Back, so it
    has one to go forward to. The dialog is seen on the screen (the page's
    middle unlike its corner) and the page's click reached the server
    first. A page that asks again as soon as its dialog returns is a known
    limit (M5 T17, to the Human), not checked here."""
    to = f"{DIALOG_PAGE}&n=2"
    typed = ({"type": "navigate", "input": to}, to)
    dialog_nav_run("reload", {"type": "reload"}, DIALOG_PAGE)
    dialog_nav_run("back", {"type": "back"}, DIALOG_PAGE, setup=[typed])
    dialog_nav_run("forward", {"type": "forward"}, to, setup=[typed, ({"type": "back"}, DIALOG_PAGE)])
    dialog_nav_run("a typed address", {"type": "navigate", "input": to}, to)
    for kind, answer in [("confirm", "false"), ("prompt", "null")]:
        page = DIALOG_PAGE.replace("kind=alert", f"kind={kind}")
        dialog_nav_run(f"reload under a {kind}", {"type": "reload"}, page, kind=kind, answer=answer)
    dialog_stop_run()


def dialog_alert_shown(st, seen, setup=(), kind="alert"):
    """The common start of a dialog-reload run: the row selected, the page
    loaded (and then each of `setup`'s (bar message, address) sent and that
    address loaded), and the page's dialog `kind` drawn over it after a
    click. Returns the window's id, or None if any step didn't happen (the
    controls then fail)."""
    sel = handled(st, "pane", {"type": "select", "row": "e2"})
    wid = window_id()
    if not sel or not wid or not logged(loaded("e1"), "the page to load", after=sel["t"]):
        return None
    for message, url in setup:
        t = time.time()
        if not handled(st, "bar", message) or not finished(url, after=t):
            return None
    points = [DR_MID, DR_EDGE]
    seen["before"] = shows(lambda: window_pixels(wid, points), lambda v: v and v[0] == v[1] == GREEN,
                           "the page drawn (one colour)")
    t = time.time()
    xdo("mousemove", "--window", wid, *map(str, DR_MID), "click", "1")
    xdo("mousemove", "--window", wid, *map(str, DR_EDGE))
    if not wait_server(lambda p: p.startswith(f"/report/dialog-clicked?kind={kind}"), "the page's click", after=t):
        return None
    seen["during"] = shows(lambda: window_pixels(wid, points), lambda v: v and v[0] != v[1],
                           f"the {kind} drawn over the page")
    if not seen["during"] or seen["during"][0] == seen["during"][1]:
        return None
    return wid


def dialog_controls(label, seen):
    during = seen.get("during") or [None, None]
    check(f"{label}: control: the page was drawn, one colour", seen.get("before") == [GREEN, GREEN],
          seen.get("before"))
    check(f"{label}: control: the alert was drawn over the page (its middle unlike its corner)",
          during[0] is not None and during[0] != during[1], during)


def dialog_nav_run(what, message, lands, setup=(), kind="alert", answer="undefined"):
    """One run: the navigation `message` sent from the bar with the page's
    dialog `kind` showing, which should load `lands` in the page at once,
    the dialog answered `answer` (as the page reports it), once."""
    reset_server_log()
    data = WORK / f"dialog-reload-{time.time_ns()}"
    start = DIALOG_PAGE.replace("kind=alert", f"kind={kind}")
    write_rows(data, [("e2", ("e1", start, "page"), None)])
    seen = {}
    points = [DR_MID, DR_EDGE]

    def drive(st):
        wid = dialog_alert_shown(st, seen, setup, kind)
        if not wid:
            return
        screenshot(f"dialog-reload-{what.split()[-1]}-dialog")
        t = seen["t"] = time.time()
        if not handled(st, "bar", message):
            return
        seen["landed"] = logged(lambda e: loaded("e1")(e) and e["detail"]["url"] == lands,
                                f"{lands} loaded, the {kind} unanswered", after=t)
        if seen["landed"]:
            seen["after"] = shows(lambda: window_pixels(wid, points), lambda v: v and v[0] == v[1] == GREEN,
                                  f"the {kind} gone, the page drawn again")
            return
        screenshot(f"dialog-reload-{what.split()[-1]}-waiting")
        seen["still"] = window_pixels(wid, points)
        seen["answered"] = time.time()
        xdo("key", "Return")
        seen["late"] = logged(loaded("e1"), f"the page loaded, once the {kind} was answered",
                              after=seen["answered"])
    log = steps_run(None, drive, data_dir=data)
    ev = events(log)
    t = seen.get("t")
    after = seen.get("after") or [None, None]
    srv = server_log()
    label = f"dialog reload: {what}"
    dialog_controls(label, seen)
    check(f"{label}: control: it reached the browser with the {kind} showing", t is not None, seen)
    commits = [e["t"] for e in ev if t and e["event"] == "page-load" and e["detail"]["started"]
               and e["detail"]["entry"] == "e1" and e["t"] >= t]
    answered = seen.get("answered")
    check(f"{label}{'' if kind != 'alert' else ' under an alert'} doesn't wait behind it: the page commits "
          f"before the {kind} is answered by the user", bool(commits) and (answered is None or commits[0] < answered),
          (commits, answered))
    check(f"{label}: ... and loads {lands}, with the {kind} gone (the page one colour again)",
          bool(seen.get("landed")) and after == [GREEN, GREEN], (seen.get("landed"), after))
    reports = [e for e in srv if t and e["path"].startswith("/report/dialog?") and e["t"] >= t]
    check(f"{label}: ... the {kind} answered as cancelled, once (the page reported {kind}() returned {answer})",
          [e["path"] for e in reports] == [f"/report/dialog?kind={kind}&r={answer}"]
          and (answered is None or reports[0]["t"] < answered), (reports, answered))
    asked = [e["t"] for e in srv if t and e["path"].startswith(f"/dialogs?kind={kind}") and e["t"] >= t]
    print(f"     (reported, not checked) after {what}: the page asked for at "
          f"{[round(a - t, 2) for a in asked] if t else None} s, the commits at "
          f"{[round(c - t, 2) for c in commits] if t else None} s; the {kind} answered by the scenario at "
          f"{round(answered - t, 2) if answered and t else None} s (None: not needed); the screen while waiting "
          f"{seen.get('still')}; the load after the answer {'came' if seen.get('late') else 'did not come'}"
          f"{'' if answered else ' (not reached)'}")


DIALOG_STOP_WATCH = 2.0   # s: see dialog_stop_run


def dialog_stop_run():
    """Stop with the alert showing leaves the alert: the page stays, so its
    dialog stays (D159). That nothing ends it is a check that something
    never happens, so the run watches DIALOG_STOP_WATCH s after Stop is
    handled (watch_on): once T17 ended dialogs, Reload, Back and a typed
    address sent under the alert committed within 0.03 s of being sent
    (this scenario's own report, M5 T17, Linux, two runs), so 2 s is over
    sixty times that. Then
    the scenario answers it (Return) and the page reports that it returned."""
    reset_server_log()
    data = WORK / f"dialog-reload-{time.time_ns()}"
    write_rows(data, [("e2", ("e1", DIALOG_PAGE, "page"), None)])
    seen = {}
    points = [DR_MID, DR_EDGE]

    def drive(st):
        wid = dialog_alert_shown(st, seen)
        if not wid:
            return
        t = seen["t"] = time.time()
        stopped = handled(st, "bar", {"type": "stop"})
        if not stopped:
            return
        watch_on(stopped["t"], DIALOG_STOP_WATCH)
        seen["watched"] = time.time()
        seen["still"] = window_pixels(wid, points)
        screenshot("dialog-reload-stop")
        seen["answered"] = time.time()
        xdo("key", "Return")
        seen["report"] = wait_server(lambda p: p.startswith("/report/dialog?"), "the alert's answer reported",
                                     after=seen["answered"])
    steps_run(None, drive, data_dir=data)
    t = seen.get("t")
    still = seen.get("still") or [None, None]
    srv = server_log()
    label = "dialog reload: stop"
    dialog_controls(label, seen)
    check(f"{label}: control: Stop reached the browser with the alert showing", seen.get("watched") is not None,
          seen)
    reports = [e for e in srv if t and e["path"].startswith("/report/dialog?") and e["t"] >= t]
    answered = seen.get("answered")
    check(f"{label}: Stop under an alert leaves it: still drawn {DIALOG_STOP_WATCH} s later",
          still[0] is not None and still[0] != still[1], still)
    check(f"{label}: ... and unanswered until the user answers it (then answered once)",
          answered is not None and [e["path"] for e in reports] == ["/report/dialog?kind=alert&r=undefined"]
          and reports[0]["t"] >= answered, (reports, answered))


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
        self.server = server_process(d / "lan.crt", d / "lan.key", env={**os.environ, "UB_TEST_BIND": LAN_IP})
        check("control: the local-network test server started", self.server is not None)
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
            wait_proc(self.server, "the local-network test server")
        if self.hosts_added:
            hosts = Path("/etc/hosts")
            hosts.write_text("".join(l for l in hosts.read_text().splitlines(True) if HOSTS_MARK not in l))
        if self.added_ip:
            netlink_addr("del", LAN_IP)
        return False


def run_typing(addresses, start=None, then=None, watch=()):
    """Runs the browser and types each address into the address field in
    turn (the first once the bar is ready, each next once the browser has
    opened or refused the one before); the run ends once the last is dealt
    with (and `then()`, if given, has returned), and, for each (i, span) in
    `watch`, no sooner than `span` s after address i was typed (watch_on).
    Returns the event log."""
    def drive(st):
        wid = window_id()
        if not (wid and bar_ready()):
            return
        typed = []
        for a in addresses:
            typed.append(time.time())
            type_and_wait(wid, a)
        if then:
            then()
        for i, span in watch:
            watch_on(typed[i], span)
    return steps_run(start, drive)


def type_and_wait(wid, text):
    """Types `text` into the address field with Return, and waits for the
    browser to have dealt with it: the bar's message reached it, and then
    the error page (refused, or not an address; M5 T9, D141), a notice, or
    a page load that finished or failed. Returns the bar's message event,
    or None."""
    t = time.time()
    type_address(wid, text)
    msg = logged(lambda e: e["event"] == "chrome-message" and e["detail"]["message"].startswith("Navigate")
                 and text in e["detail"]["message"], f"the typed {text!r} to reach the browser", after=t)
    if msg:
        logged(lambda e: (e["event"] == "address" and e["detail"]["notice"]) or e["event"] == "error-page"
               or (e["event"] == "page-load" and not e["detail"]["started"]) or e["event"] == "main-load-failed",
               f"the browser to open or refuse the typed {text!r}", after=msg["t"])
    return msg


def scenario_local_network_guard():
    """D20, D60: a public page's own requests (images, scripts, fetches,
    frames, WebSockets) never reach the local machine or the local network,
    in any of the local forms; a local app reaches the local network and
    public HTTPS servers. All over HTTPS, so WebKit's mixed-content blocking
    can't be what refuses them. Observed in the servers' log."""
    with LocalNetwork() as lan:
        lan.controls()
        reset_server_log()
        # Kept timed: these checks are mostly that requests never arrive,
        # and no event marks that they never will; the exit time bounds it:
        # 6 s from start-up, as at 54ff932 (unchanged).
        run_browser("https://public.test:8443/public-to-local", ms=6000)
        p = paths()
        check("control: the public page loaded", "/public-to-local" in p, p)
        for kind in REQUEST_KINDS:
            check(f"control: a public page's {kind} reaches a public HTTPS server", f"/sub/ctl-{kind}" in p, p)
        for host in LOCAL_TARGETS:
            reached = [k for k in REQUEST_KINDS if f"/sub/{k}-{host}" in p]
            check(f"a public page's own requests ({', '.join(REQUEST_KINDS)}) never reach {host}",
                  reached == [], reached)
        # VP-P5: one host pattern, after an optional `user:pass@`. Control:
        # an image with credentials reaches a public server, so WebKit sends
        # such a request at all and only the guard can stop the local ones.
        check("control: a public page's image with credentials (u:p@) reaches a public HTTPS server",
              "/sub/ctl-cred" in p, p)
        for host in LOCAL_TARGETS:
            check(f"a public page's image with credentials before the host (u:p@{host}) never reaches it",
                  f"/sub/cred-{host}" not in p, p)
        # With no block rules, only the image to localhost gets through: WebKit's
        # mixed-content blocking stops the others too (seen when the rules were
        # removed for a check), so for them these checks hold even without the guard.
        # The WebSocket and fetch checks observe that WebKit refuses (D20 leaves this to WebKit); no break of our code makes them fail.
        for refused in ["/sub/http-from-public", "/sub/ws-from-public", "/sub/http-local-from-public",
                        "/sub/ws-local-from-public", "/sub/fetch-local-from-public"]:
            by = "WebKit (D20)" if refused in ("/sub/ws-local-from-public", "/sub/fetch-local-from-public") else "the guard"
            check(f"a public page's plain-HTTP request (to a public site, or localhost) never reaches it, refused by {by}: {refused}",
                  refused not in p, p)

        reset_server_log()
        want = ["/local-to-lan", "/sub/local-own-lan-ctl", "/sub/public-https-from-local-lan", "/sub/lan-img-from-local",
                "/sub/lan-fetch-from-local", "/sub/lan-https-from-local", "/sub/ws-local-own", "/sub/frame-local-own",
                "/sub/http-from-local"]
        # Every check here is of a request that arrives: the run ends once all have.
        steps_run("http://localhost:8080/local-to-lan", until(lambda: all(w in paths() for w in want),
                                                              "the local app's requests"))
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
        check("a local app may open a WebSocket to itself", "/sub/ws-local-own" in p, p)
        check("a local app may frame a local page", "/sub/frame-local-own" in p, p)
        # No trusted part is involved, so it is left alone; D9's HTTPS rule is
        # for pages navigated to, not a page's own subresources.
        check("a local app's plain-HTTP subresource to a public site loads", "/sub/http-from-local" in p, p)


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
                          "https://other.test:8443/typed-after-http"],
                         # The refused address is watched 7 s from its typing
                         # (54ff932: typed at 6 s or later, exit at 13 s).
                         watch=[(2, 7.0)])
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
                          "public.test:8443/noscheme-public"])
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
            def followed(t, target=target, allowed=allowed):
                # The click reached the page, and the browser decided on the
                # link's navigation (and, allowed, its page loaded).
                wait_server(lambda p: p == "/report/link-clicked", "the page to report the click", after=t)
                logged(lambda e: e["event"] == "navigation" and e["detail"]["url"] == target,
                       "the browser's decision on the link", after=t)
                if allowed:
                    finished(target, after=t)
                else:
                    # Never requested: watched 2.5 s from the click
                    # (54ff932: clicked at 2.5 s or later, exit at 5 s).
                    watch_on(t, 2.5)
            log = steps_run("https://public.test:8443/link?to=" + quote(target, safe=""), click_content_after_load(followed))
            p = paths()
            check(f"control: the link page loaded and the click landed ({path})", "/report/link-clicked" in p, p)
            opened = path in p and commits(log, lambda u: u == target) != []
            # The run ends at the browser's decision (and, allowed, the
            # load): for a refused link, the decision itself must be the
            # refusal, so a link let through whose request came after the
            # run ended still fails.
            decisions = [e["detail"]["decision"] for e in events(log)
                         if e["event"] == "navigation" and e["detail"]["url"] == target]
            check(f"{proves}: the browser's decision", decisions != [] and all(
                d == "Allow" if allowed else d.startswith("Refuse") for d in decisions), decisions)
            check(proves, opened if allowed else path not in p, (p, commits(log, lambda u: True)))


def scenario_typed_addresses():
    """D20: typed addresses. Credentials are refused; a typed file: URL
    opens the file, which then counts as public to the local-network guard.
    (A typed javascript: URL is in attacks.)"""
    reset_server_log()
    log = run_typing(["https://user:pass@public.test:8443/typed-creds",
                      "https://public.test:8443/typed-after-creds"],
                     # Never requested: watched 6 s from its typing (54ff932:
                     # typed at 2 s or later, exit at 8 s).
                     watch=[(0, 6.0)])
    p = paths()
    check("control: the address typed after the credentials loads", "/typed-after-creds" in p, p)
    check("a typed address carrying credentials is refused (the server never sees it)",
          "/typed-creds" not in p, p)

    reset_server_log()
    fpage = file_page() + "?typed"
    # Its requests to the local machine must never arrive (they aren't
    # ordered before its report): watched 4 s from the typing (54ff932:
    # typed at 2 s or later, exit at 6 s).
    log = run_typing([fpage], then=lambda: wait_server(lambda p: p == "/report/file-page-fetched?typed",
                                                       "the file page's fetch to settle"), watch=[(0, 4.0)])
    p = paths()
    check("a typed file: URL opens (the engine commits it)", commits(log, lambda u: u.startswith("file:")) != [],
          commits(log, lambda u: True))
    check("a typed file: URL opens (its content runs and reaches a public server)",
          "/report/file-page-loaded?typed" in p, p)
    check("a file page counts as public: its requests to the local machine never arrive",
          not any(x.startswith("/sub/file-") for x in p), p)


def scenario_typed_address_bound():
    """M5 T5, UB-P2: one place bounds and refuses a typed address. What the
    bar sends is turned into the address to load (normalized) and only then
    held to the length a URL may be (8 KiB, ui::MAX_URL), so a URL is never
    kept or loaded over it, however short the text typed. Non-ASCII text in
    a path is percent-encoded when normalized, six bytes for each
    two-byte character, so text of about 4 KiB can make a URL of about
    12 KiB. Each address goes through the bar's own message (the `bar`
    step, which `ui::parse` reads as the bar's), with nothing selected
    before the first, so all go to page e1.

    - Control: text whose URL fits (about 6 KiB once encoded) loads, the
      server is asked for it, and it is the page's saved address.
    - Text of about 4 KiB whose URL is about 12 KiB is not an address: the
      error page says "Not an address" (M5 T9, D141; the bar's notice
      before), the server is never asked for it, and no page keeps it (the
      saved navigator holds no URL over 8 KiB).
    - Text over 8 KiB in a message within the message limit, and blank
      text, get the same error page (they were dropped without one when
      parse checked them; the bar never sends either).

    Fails on master: the bound is on the text, so the 12 KiB URL is loaded
    and kept, and the other two get no notice."""
    reset_server_log()
    data = WORK / f"bound-{time.time_ns()}"
    fits = "public.test:8443/ub-p2-fits-" + "\u00e9" * 1000
    long = "public.test:8443/ub-p2-long-" + "\u00e9" * 2100
    MAX_URL = 8 * 1024  # ui::MAX_URL
    over = "a" * (MAX_URL + 1)
    out = {}

    def outcome(t, what):
        return logged(lambda e: e["event"] == "error-page"
                      or (e["event"] == "page-load" and not e["detail"]["started"]), what, after=t)

    def drive(st):
        if not (window_id() and bar_ready()):
            return
        t = st.send("bar", {"type": "navigate", "input": fits})
        out["fits"] = outcome(t, "the fitting address loaded or refused")
        for key, text in [("long", long), ("over", over), ("blank", "   ")]:
            t = st.send("bar", {"type": "navigate", "input": text})
            out[key] = logged(lambda e: e["event"] == "error-page"
                              or (e["event"] == "page-load" and not e["detail"]["started"] and "ub-p2-long" in e["detail"]["url"]),
                              f"the {key} address refused (or loaded)", after=t)
    steps_run(None, drive, data_dir=data)
    p = paths()
    label = "typed address bound"
    enc = len(("https://" + long).encode()) + 4 * 2100  # each é: 2 bytes as UTF-8, 6 as %C3%A9
    check(f"{label}: control: the long text is under 8 KiB, its URL over it ({len(long.encode())} -> about {enc} bytes)",
          len(long.encode()) <= MAX_URL < enc, (len(long.encode()), enc))
    f = out.get("fits")
    check(f"{label}: control: an address whose URL fits (about 6 KiB) loads, the server asked for it",
          bool(f) and f["event"] == "page-load" and any(x.startswith("/ub-p2-fits-") for x in p),
          (f and f["detail"], [x[:40] for x in p]))
    for key, what in [("long", "text of about 4 KiB whose URL is about 12 KiB"),
                      ("over", f"text of {MAX_URL + 1} bytes"), ("blank", "blank text")]:
        e = out.get(key)
        check(f"{label}: {what} is not an address: the error page says so, for e1 (M5 T9)",
              bool(e) and e["event"] == "error-page" and e["detail"]["entry"] == "e1"
              and e["detail"]["reason"].startswith("Not an address"),
              e and {k: (v[:60] if isinstance(v, str) else v) for k, v in e["detail"].items()})
    check(f"{label}: the server is never asked for the 12 KiB URL", not any(x.startswith("/ub-p2-long-") for x in p),
          [x[:40] for x in p])
    saved = saved_page_urls(data)
    check(f"{label}: no page keeps a URL over 8 KiB; the page keeps the address that fitted",
          len(saved) == 1 and all(len(u.encode()) <= MAX_URL for u in saved) and "/ub-p2-fits-" in saved[0],
          [(u[:40], len(u)) for u in saved])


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
        # (run, start URL, what the user does once the start page has loaded
        # or, with none, the bar is ready)
        ("control-red-page", "https://public.test:8443/red", None),
        ("typed", None, lambda wid: type_address(wid, pdf)),
        ("linked", "https://public.test:8443/link?to=" + quote("/doc.pdf", safe=""),
         lambda wid: xdo("mousemove", "--window", wid, "600", "400", "click", "1")),
    ]:
        reset_server_log()
        out = {}

        def drive(st):
            wid = window_id()
            if not (wid and (logged(loaded("e1"), "the start page to load") if start else bar_ready())):
                return
            if action:
                action(wid)
            # Until the red page shows, read again at each redraw.
            want = 0.9 if key == "control-red-page" else 0.5
            out["red"] = shows(lambda: red_share(wid), lambda v: v >= want, f"pdf {key}: the red page on screen")
            screenshot(f"pdf-{key}")
        steps_run(start, drive)
        p = paths()
        if key == "control-red-page":
            check("pdf control: the red page reads as red at the sampled points",
                  "/red" in p and out.get("red", 0) >= 0.9, (p, out))
        else:
            check(f"pdf {key}: control: the server was asked for the PDF", "/doc.pdf" in p, p)
            check(f"a {key} PDF on an HTTPS site displays (its red page is on screen)",
                  out.get("red", 0) >= 0.5, out)


def scenario_address_field():
    """D8, D35: the address field shows the engine's URL, not what the page
    claims. One page claims a bank's address in its title, then while idle
    pushes a new address (3 s after load) and changes its hash (3 s after
    that): the field must show each within 1.5 s, which observes whether
    the browser's own polling runs while idle (nothing else wakes it)."""
    reset_server_log()
    data = WORK / f"idle-push-{time.time_ns()}"
    # The page's own timers push the address (the subject); the run ends
    # 4 s after the field shows the last of them, so an address shown
    # after it would be seen too (54ff932: the hash change shown at 6 s or
    # later, exit at 10 s).
    log = steps_run("https://public.test:8443/idle-push", until(
        lambda: any(e["event"] == "address" and e["detail"]["url"].endswith("/idle-push/pushed#h2")
                    for e in events(CURRENT["log"])), "the field to show the hash change", watch=4.0), data_dir=data)
    ev = events(log)
    addr = [e["detail"] for e in ev if e["event"] == "address"]
    nav = (data / "navigator.toml").read_text() if (data / "navigator.toml").exists() else ""
    # Positive control: the browser did see the page's spoofing title.
    check("the page's title reached the browser (its saved page)", "https://bank.example/login" in nav, nav)
    check("registrable domain is emphasized", (addr[-1] if addr else {}).get("domain") == "public.test", addr[-1:])
    check("page title never reaches the address", all("bank.example" not in d.get("url", "") for d in addr), addr)
    t_loaded = next((e["t"] for e in ev if e["event"] == "page-load" and not e["detail"]["started"]
                     and e["detail"]["url"].endswith("/idle-push")), None)
    for what, end, after in [("pushState", "/idle-push/pushed", 3.0), ("hash change", "/idle-push/pushed#h2", 6.0)]:
        t_shown = next((e["t"] for e in ev if e["event"] == "address" and e["detail"]["url"].endswith(end)), None)
        lag = round(t_shown - t_loaded - after, 2) if t_loaded and t_shown else None
        check(f"an idle page's {what} reaches the address within 1.5 s", lag is not None and lag <= 1.5,
              f"lag after the change: {lag} s")
    # The address it ends on is saved to its page in the navigator. Positive
    # control: the address field showed it (so the page loaded and changed
    # it), and a page was saved.
    final = last_address(ev)
    saved = saved_page_urls(data)
    check("an idle page's address change: the address field ends on it",
          final == "https://public.test:8443/idle-push/pushed#h2", final)
    check("an idle page's address change: a page is saved", len(saved) == 1, saved)
    check("an idle page's address change is saved to its page in the navigator (what the address field shows)",
          saved == [final], (saved, final))

    # A page that changes its address while it is still loading: its saved
    # page must hold the address it ends on, the one the address field shows.
    reset_server_log()
    data = WORK / f"load-push-{time.time_ns()}"
    # The run ends 5 s after the load has finished and the field shows the
    # replaced address after it, so an address shown later would be seen
    # (54ff932: shown at 2 s or later, the slow image's time, exit at 7 s).
    def replaced_shown():
        ev = events(CURRENT["log"])
        i = next((i for i, e in enumerate(ev) if e["event"] == "page-load" and not e["detail"]["started"]
                  and "/load-push" in e["detail"]["url"]), None)
        return i is not None and any(e["event"] == "address" and e["detail"]["url"].endswith("/load-push/replaced")
                                     for e in ev[i:])
    log = steps_run("https://public.test:8443/load-push", until(replaced_shown, "the field to show the replaced address",
                                                                 watch=5.0), data_dir=data)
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
    i_done = next((i for i, e in enumerate(ev) if e["event"] == "page-load" and not e["detail"]["started"]
                   and "/load-push" in e["detail"]["url"]), None)
    shown_early = [e["detail"]["url"] for e in ev[:i_done] if e["event"] == "address"] if i_done is not None else []
    check("load-time replaceState: the address field shows the replaced address only once the load finishes",
          bool(shown_early) and not any(u.endswith("/replaced") for u in shown_early), shown_early)
    check("load-time replaceState: the address field ends on the replaced address",
          final == "https://public.test:8443/load-push/replaced", final)
    check("load-time replaceState: a page is saved", len(saved) == 1, saved)
    check("load-time replaceState is saved to its page in the navigator (what the address field shows)",
          saved == [final], (saved, final))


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


# The navigator file's version the browser writes (UB-P1: 3, the launcher's
# own kind). The scenarios' own files are written in version 2 (write_rows),
# which the browser reads too; the rows of both have the same shape.
NAV_VERSION = 3


def nav_rows(nav):
    """A parsed version-2 or version-3 file's rows as (row id, [page, ...]),
    left first; each page a dict with id, title, url and kind. None if `nav`
    is neither."""
    if not nav or nav.get("version") not in (2, NAV_VERSION):
        return None
    return [(r.get("id"), [r["left"]] + ([r["right"]] if r.get("right") else [])) for r in nav.get("row", [])]


def nav_pages(nav):
    """Every page in a parsed version-2 or version-3 file, in row order, left first."""
    return [p for _, pages in (nav_rows(nav) or []) for p in pages]


def nav_shape(nav):
    """A version-2 or version-3 file's rows as [(row id, [page id, ...])], or None."""
    rows = nav_rows(nav)
    return None if rows is None else [(r, [p.get("id") for p in pages]) for r, pages in rows]


def saved_page_urls(data):
    """The URLs of the web pages in the navigator.toml saved in `data`."""
    return [p.get("url", "") for p in nav_pages(read_nav(data)) if p.get("kind") == "page"]


def write_rows(data, rows):
    """Writes a version-2 navigator.toml into `data` (D44), as a browser
    before UB-P1's version 3 would have saved it. `rows` is [(row id, left, right or None)], each page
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


def scenario_chrome_lock():
    """D7: our own views (the bar, the pane, the launcher New opens (D118),
    and a terminal made by its Terminal button) each refuse to leave their
    bundled page. The launcher's page is the build's to name: its refusal is
    the one from a page other than the other three's."""
    reset_server_log()
    made = {}

    def three_refusals(st):
        # The exit once each of the three views has refused the navigation.
        made["terminal"] = make_terminal(st)  # D118: New, then the launcher's Terminal button
        for page in ["/index.html", "/pane.html", "/terminal.html"]:
            logged(lambda e: e["event"] == "trusted-navigation-refused" and "chrome-hijack" in e["detail"]["url"]
                   and e["detail"].get("page") == page, f"the {page} view to refuse the navigation")
        logged(lambda e: e["event"] == "trusted-navigation-refused" and "chrome-hijack" in e["detail"]["url"]
               and e["detail"].get("page") not in OTHER_VIEWS, "the launcher's view to refuse the navigation")
        # The target must never be requested: watched 3 s after the
        # refusals (54ff932: the whole 3 s run, from launch).
        watch_on(time.time(), 3.0)
    OTHER_VIEWS = ("/index.html", "/pane.html", "/terminal.html")
    log = steps_run(None, three_refusals, extra={"UB_TEST_CHROME_NAV": "https://public.test:8443/chrome-hijack"})
    ev = events(log)
    check("control: New, then the launcher's Terminal button, made a terminal (D118)",
          bool(made.get("terminal")) and any(a["shown"] == ["e1"] for a in arranges(ev)), arranges(ev)[-1:])
    check("the hijack target was never requested", "/chrome-hijack" not in paths(), paths())
    refused = {e["detail"].get("page") for e in ev
               if e["event"] == "trusted-navigation-refused" and "chrome-hijack" in e["detail"]["url"]}
    for name, page in [("bar", "/index.html"), ("pane", "/pane.html"), ("terminal", "/terminal.html")]:
        check(f"the {name}'s view refused the navigation", page in refused, sorted(refused))
    check("the launcher's view refused the navigation (D118: it is one of our own views)",
          any(r not in OTHER_VIEWS for r in refused), sorted(refused))


def scenario_ui():
    """T2, T9: layout on resize, typing an address, back and forward, a non-address."""
    reset_server_log()
    out = {}

    def drive():
        wid = window_id()
        out["wid"] = wid
        if not (wid and bar_ready()):
            return
        screenshot("ui-1-start")
        # Type an address (type_address clicks the field first: the launch
        # shows the empty view, D54, and the field may not have the keyboard).
        one, two = "http://localhost:8080/typed-one", "http://localhost:8080/typed-two"
        last = {"t": time.time()}
        type_and_wait(wid, "localhost:8080/typed-one")
        last["t"] = time.time()
        type_and_wait(wid, "localhost:8080/typed-two")
        screenshot("ui-2-typed")

        def press(x, name, url, shown):
            # A button of the bar, once the bar shows the page `shown` (since
            # the step before); then its message, and the load it starts.
            bar_shows(shown, after=last["t"])
            t = last["t"] = time.time()
            xdo("mousemove", "--window", wid, x, "22", "click", "1")
            if logged(is_event("chrome-message", message=name), f"the bar's {name}", after=t):
                finished(url, after=t)
        # Back (the second button; the first is the menu).
        press("62", "Back", one, two)
        screenshot("ui-3-back")
        # Forward (the third button).
        press("100", "Forward", two, one)
        # A public page, then back to the local app (the user's own action).
        last["t"] = time.time()
        type_and_wait(wid, "public.test:8443/public-page")
        press("62", "Back", two, "https://public.test:8443/public-page")
        # Not an address: the error page (M5 T9, D141), and the field keeps
        # "hello"; Back (the second button) leaves it, to typed-two again.
        type_and_wait(wid, "hello")
        screenshot("ui-4-notice")
        held = logged(lambda e: e["event"] == "address" and e["detail"]["url"] == "hello", "the field to keep hello")
        if held and bar_ran(held):
            t = last["t"] = time.time()
            xdo("mousemove", "--window", wid, "62", "22", "click", "1")
            logged(is_event("error-page-gone", entry="e1"), "Back to leave the error page", after=t)
            bar_shows(two, after=t)
        # Activating the field shows the whole URL as editable text: End,
        # then a suffix, then Return sends the URL with the suffix (the keys
        # once the field is active, see click_field).
        t = time.time()
        click_field(wid)
        xdo("key", "End")
        xdo("type", "--delay", "20", "?edited")  # --delay: input pacing, not a wait
        xdo("key", "Return")
        finished(two + "?edited", after=t)
        # Resize.
        xdo("windowsize", wid, "900", "600")
        logged(lambda e: e["event"] == "layout" and e["detail"]["width"] == 900 and e["detail"]["height"] == 600,
               "the views laid out at 900 x 600")
        screenshot("ui-5-resized")

    log = run_browser(None, during=drive, stop_after=True)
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
    sent = [e["detail"]["message"] for e in ev if e["event"] == "chrome-message"]
    check("the activated address field holds the whole URL as editable text (End, a suffix, Return)",
          'Navigate { input: "http://localhost:8080/typed-two?edited" }' in sent, sent[-4:])
    check("a non-address shows the error page (M5 T9, D141), and the field keeps it",
          any(e["event"] == "error-page" and e["detail"]["reason"].startswith("Not an address") for e in ev)
          and any(e["event"] == "address" and e["detail"]["url"] == "hello" and e["detail"].get("refused") for e in ev), [])
    check("Back leaves the error page, to the page under it (M5 T9)",
          any(e["event"] == "error-page-gone" for e in ev), [])
    sizes = [e["detail"] for e in ev if e["event"] == "layout"]
    check("views re-laid out on resize (as the engine reports them)",
          any(s["width"] == 900 and s["height"] == 600 and s["bar"] == [0, 0, 900, 44]
              and s["content"][2:] == [900, 556] for s in sizes), sizes[-3:])
    # wry reports the content view's position as 0,0 under GTK; the
    # screenshot ui-5-resized shows where it actually is.


FIELD_BORDER = (300, 6)  # a point on the address field's top border (window coordinates)


def field_focus_colour():
    """The colour the bar's stylesheet gives the address input's border
    while it has the focus (`#input:focus`, its `--focus` token; the first
    value is the light theme's, which the test display uses): the inactive
    field, shown as text, has a lighter grey border, focused or not."""
    html = (ROOT / "assets" / "chrome" / "index.html").read_text()
    if not re.search(r"#input:focus\s*\{[^}]*border-color:\s*var\(--focus\)", html):
        return None
    m = re.search(r"--focus:\s*#([0-9a-fA-F]{6})", html)
    return tuple(int(m.group(1)[i:i + 2], 16) for i in (0, 2, 4)) if m else None


# Where the address field is clicked (window coordinates): well to the right
# of any address the scenarios type (about 530 px of text fits before it),
# and left of where a notice can reach (it takes at most 45% of the field,
# from its right end).
FIELD_CLICK = (700, 22)


def click_field(wid):
    """Clicks the address field and waits for the screen to show it
    activated: its input, focused, drawn with the focused border
    (field_focus_colour; see type_address).

    An empty page opens the field by itself (the bar's `emptyPage`), so
    the input may already be there, unfocused, before the click; the
    border then turns as the click gives the bar the keyboard, which may
    be before the page has handled the click itself. Keys typed then reach
    the input first, and the click, handled after some of them, puts the
    caret where it lands: FIELD_CLICK is to the right of any typed text,
    so that is the end of the text, where the caret already is, wherever
    the click falls among the keys."""
    want = [field_focus_colour()]
    xdo("mousemove", "--window", wid, *map(str, FIELD_CLICK), "click", "1")
    shows(lambda: XCONN.rgb(wid, [FIELD_BORDER]), lambda v: v == want, "the address field activated by the click")


# xdotool's --delay (ms between the keys it types) paces the keystrokes as
# a person types them; it is input, not a wait for anything to be ready.


def type_address(wid, text):
    """Clicks the address field and types `text`, then Return. The keys are
    typed once the screen shows the field activated by the click (its input
    drawn with the focused border, click_field):
    WebKit sends a view's mouse events and its keys in separate queues, the
    mouse's waiting for the page to have handled the one before, so keys
    typed at once overtook the click whenever the bar's page was busy (seen
    after a refused address: the keys reached the inactive field, and were
    lost)."""
    click_field(wid)
    xdo("type", "--delay", "15", text)  # --delay: input pacing, not a wait
    xdo("key", "Return")


def scenario_blank_field():
    """M5 T5, UB-P7 (ruled A: a committed about:blank is shown, as WebKit
    reports it): the address field opens with what it displays. A page
    (/nav) sends itself to about:blank; once that has committed the bar
    shows about:blank, and a real click on the field opens it holding
    about:blank, so Return at once sends it as typed. The policy allows a
    typed about:blank (`viewer::check` refuses nothing of it), so the page loads it again,
    as the user's navigation, as Return on a shown address does in other
    browsers. A control then types
    an address in the same field, and its message arrives: the bar's
    messages reach the browser in the order they are sent, so a message
    for about:blank, if sent, comes before it, with no wait on a time.

    Fails on master: the bar blanks about:blank when the field opens, so
    the field the display showed about:blank in opens empty, and Return
    sends nothing."""
    reset_server_log()
    out = {}
    start = "https://public.test:8443/nav?to=about%3Ablank"

    def drive(st):
        wid = window_id()
        if not (wid and bar_ready()):
            return
        out["shown"] = bar_shows("about:blank")
        if not out["shown"]:
            return
        t = out["t"] = time.time()
        click_field(wid)
        xdo("key", "Return")
        out["again"] = logged(lambda e: e["event"] == "page-load" and e["detail"]["started"] is True
                              and e["detail"]["url"] == "about:blank", "about:blank loaded again", after=t)
        type_address(wid, "public.test:8443/p7-after")
        out["after"] = logged(lambda e: e["event"] == "chrome-message" and "p7-after" in e["detail"]["message"],
                              "the control address typed after", after=t)
    log = steps_run(start, drive)
    ev = events(log)
    label = "blank field"
    check(f"{label}: control: the page went to about:blank, and the bar shows it (WebKit reports it)",
          bool(out.get("shown")) and commits(log, lambda u: u == "about:blank") != [],
          (bool(out.get("shown")), commits(log, lambda u: True)))
    t = out.get("t")
    navs = [e["detail"]["message"] for e in ev if t and e["t"] >= t and e["event"] == "chrome-message"
            and e["detail"]["message"].startswith("Navigate")]
    check(f"{label}: control: the address typed after reaches the browser", bool(out.get("after")), navs)
    check(f"{label}: the field opens with what it displays: Return in it sends about:blank, before the control",
          bool(out.get("after")) and len(navs) >= 2 and step_message({"type": "navigate", "input": "about:blank"})(navs[0])
          and "p7-after" in navs[1], navs)
    again = out.get("again")
    check(f"{label}: Return on the committed about:blank loads it again, as the user's navigation",
          bool(again) and again["detail"].get("user") is True, again and again["detail"])


def scenario_attacks():
    """Attacks found in review: each must leave the local app untouched.
    (A redirect back to a local page is redirects-frames'; a page can't open
    file: is navigation's.)"""
    # 1. A typed javascript: address never runs.
    reset_server_log()

    def type_js(st):
        wid = window_id()
        if not (wid and bar_ready() and logged(loaded("e1"), "the start page to load")):
            return
        js = "javascript:fetch('https://other.test:8443/JSRAN')"
        t = time.time()
        type_address(wid, js)
        logged(lambda e: e["event"] == "chrome-message" and "JSRAN" in e["detail"]["message"],
               "the typed javascript: address to reach the browser", after=t)
        # Positive control: the address field took typed input just after.
        type_and_wait(wid, "other.test:8443/after-js")
        # It must never run: watched 4.5 s from its typing (54ff932: typed
        # at 2 s or later, exit at 6.5 s).
        watch_on(t, 4.5)
    steps_run("https://public.test:8443/download-page", type_js)
    check("a typed javascript: address doesn't run", "/JSRAN" not in paths(), paths())
    check("an address typed after it loads (the field was working)", "/after-js" in paths(), paths())

    # 2. A download (D94) goes only to the system's Downloads folder: not
    # to the working folder, where a launcher could pick it up, and it is
    # not made executable.
    reset_server_log()
    cwd = WORK / "cwd-download"
    cwd.mkdir()
    home, folder = downloads_home()
    DL_SEEN.clear()
    steps_run(None, lambda st: (bar_ready() and download(st, "https://public.test:8443/download",
                                                               "the .desktop file")),
                    cwd=str(cwd), extra={"HOME": str(home)})
    written = [f for f in WORK.rglob("evil*.desktop")]
    check("the download was asked for (server reached)", "/download" in paths(), paths())
    check("the download is saved only in the Downloads folder", written != [] and
          all(f.parent == folder for f in written), written)
    check("it is not executable", written != [] and not any(os.stat(f).st_mode & 0o111 for f in written),
          [oct(os.stat(f).st_mode) for f in written])
    check("nothing is written to the working folder", list(cwd.iterdir()) == [], list(cwd.iterdir()))

    # 3. window.close() can't destroy a content view behind the browser's
    # back (wry's own answer). Changed by D113: the page now goes, as if the
    # user had closed it, and the browser goes on working.
    reset_server_log()
    seen = {}

    def after_close(st):
        wid = window_id()
        # Once the browser has dealt with the page's window.close(): it
        # drops the page's view, its row gone with it.
        seen["stopped"] = wid and bar_ready() and logged(is_event("entry-stopped", entry="e1"),
                                                        "the browser to drop the page after its window.close()")
        if seen["stopped"]:
            t = time.time()
            type_and_wait(wid, "localhost:8080/after-close")
            # The page the address opened finished loading in a view: the
            # browser still opens and loads pages.
            finished("http://localhost:8080/after-close", after=t)
    steps_run("https://public.test:8443/closer", after_close)
    check("D113: a page that calls window.close() goes (its view dropped by the browser)",
          bool(seen.get("stopped")), seen)
    check("... and the browser still works after it: an address typed then loads", "/after-close" in paths(), paths())


def scenario_bridge_and_stores():
    """D7 and D28 in the shipped browser itself: no bridge in content views;
    the chrome view never sees the content view's cookies."""
    reset_server_log()
    steps_run("https://public.test:8443/bridge-probe",
              until(lambda: any(x.startswith("/report/bridge-") for x in paths()), "the page's bridge report",
                    # a second, different report would be seen: watched 4 s
                    # (54ff932: the whole 4 s run, from launch)
                    watch=4.0))
    reports = [x for x in paths() if x.startswith("/report/bridge-")]
    check("a page sees no message bridge", reports == ["/report/bridge-undefined-undefined-undefined-undefined"], reports)
    reset_server_log()
    # Kept timed: that nothing is written outside the data folder has no
    # event to end on (WebKit may write its stores some time after a
    # change); the exit time bounds the observation: 4 s from start-up, as
    # at 54ff932 (unchanged).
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
    long_host = LONG_HOST

    def shoot(st):
        wid = window_id()
        if not (wid and logged(loaded("e1"), "the long host's page to load")):
            return
        t = time.time()
        xdo("windowsize", wid, "640", "480")
        logged(lambda e: e["event"] == "layout" and e["detail"]["width"] == 640, "the views laid out at 640 wide",
               after=t)
        screenshot("long-domain")
    log = steps_run(f"https://{long_host}:8443/x", shoot)
    addr = [e["detail"] for e in events(log) if e["event"] == "address" and e["detail"]["url"]]
    check("the long host loaded and public.test is the emphasized domain",
          addr and addr[-1]["domain"] == "public.test", addr[-1:] if addr else [])


def scenario_navigation_state():
    """Cases from the correctness review of the navigation state."""
    # A public page's script runs as soon as it commits, after a local app
    # sent the view there: its own requests are judged as the public page's.
    reset_server_log()
    # Kept timed: the claim is that requests never arrive; no event marks
    # that they never will, so the exit time bounds the observation: 5 s
    # from start-up, as at 54ff932 (unchanged).
    run_browser("http://localhost:8080/link-to-public-js", ms=5000)
    p = paths()
    check("the public page committed", "/js-to-local" in p, p)
    check("control: its script ran and reached a public server", "/report/js-to-local-ran" in p, p)
    check("its script's own requests can't reach localhost the moment it commits",
          "/PWNED-js" not in p and "/PWNED-js-img" not in p, p)
    # A local app with srcdoc and public frames can still follow its own links.
    reset_server_log()
    steps_run("http://localhost:8080/local-with-frames",
              until(lambda: "/local-own-next" in paths(), "the local app's own link to be followed"))
    p = paths()
    check("a local app with frames follows its own link", "/local-own-next" in p, p)
    # The address stays on the committed page while a same-origin load is slow.
    reset_server_log()

    def watch(st):
        # A screenshot while the slow page is asked for and not yet answered;
        # the run ends once it has committed.
        if window_id() and wait_server(lambda p: p == "/slow", "the slow page to be asked for"):
            screenshot("slow-same-origin")
            logged(lambda e: e["event"] == "page-load" and e["detail"]["started"] and e["detail"]["url"].endswith("/slow"),
                   "the slow page to commit")
    log = steps_run("https://public.test:8443/slow-same-origin", watch)
    ev = events(log)
    loads = [e for e in ev if e["event"] in ("page-load", "address")]
    i_commit_slow = next((i for i, e in enumerate(loads) if e["event"] == "page-load" and e["detail"]["started"] and e["detail"]["url"].endswith("/slow")), None)
    early = loads[:i_commit_slow] if i_commit_slow is not None else loads
    check("the slow page committed", i_commit_slow is not None, [])
    check("before it commits, the address never shows it",
          all(not e["detail"]["url"].endswith("/slow") for e in early if e["event"] == "address"),
          [e["detail"]["url"] for e in early if e["event"] == "address"])


# ------------------------------------------------------------------ M2

def arranges(ev):
    return [e["detail"] for e in ev if e["event"] == "arrange"]


def pane_message_times(ev, name):
    """When each pane message whose Debug form starts with `name` was handled."""
    return [e["t"] for e in ev if e["event"] == "pane-message" and e["detail"]["message"].split(" ")[0] == name]


def bar_message_times(ev, name):
    """As pane_message_times, for the bar's messages (New is the bar's, M5 T13)."""
    return [e["t"] for e in ev if e["event"] == "chrome-message" and e["detail"]["message"].split(" ")[0] == name]


def steps_run(start_url, drive, **kw):
    """run_browser with live steps (Steps): `drive(steps)` sends them as it
    sees what each must follow, and the run ends with an `exit` step once
    it returns."""
    st = Steps()
    return run_browser(start_url, during=lambda: drive(st), steps=st, **kw)


def step_message(message):
    """A predicate on the Debug form the browser logs (chrome-message or
    pane-message) for the bar or pane step `message`: its type, as the
    variant's name, and each of its fields as `name: value` (strings quoted,
    the side as its variant)."""
    name = "".join(w.capitalize() for w in message["type"].split("-"))
    fields = [f"{k}: {json.dumps(v, ensure_ascii=False) if k != 'side' else v.capitalize()}"
              for k, v in message.items() if k != "type"]

    def pred(text):
        return (text == name or text.startswith(name + " {")) and all(f in text for f in fields)
    return pred


def handled(st, target, message):
    """Sends a live step for the bar or the pane and waits for the browser
    to have handled that step (its own chrome-message or pane-message,
    matched by step_message)."""
    t = st.send(target, message)
    name = {"bar": "chrome-message", "pane": "pane-message"}[target]
    own = step_message(message)
    return logged(lambda e: e["event"] == name and own(e["detail"]["message"]),
                  f"the {target}'s {message.get('type')} handled", after=t)


def with_setup(steps, drive, takes_steps=True):
    """A drive for steps_run: sends `steps` ((target, message) for the bar
    or the pane), each once the one before has been handled (what a timed
    script did by its times), then runs the drive: `drive(st)`, or
    `drive()` with takes_steps=False."""
    def run(st):
        for target, message in steps:
            if not handled(st, target, message):
                return
        drive(st) if takes_steps else drive()
    return run


# D118 (M4 T5; it replaced D98): New opens a launcher, our own screen in
# the new row, holding a Terminal button; choosing Terminal makes a terminal
# in that row. Until then New made the terminal itself, so every scenario
# that needs a terminal made by New now presses the launcher's button too
# (make_terminal, new_terminal). The button is found with a new live step:
#
#   Step ["ui-rects", label]: asks each of our own views that exists (the
#   bar, the pane, the shown launcher, and any other view of ours) for its
#   elements the page names (by id, or by a `data-ub` attribute where it
#   gives no id), as ["pane-rects", label] asks the pane alone.
#   ui-rects {label, items}  logged once, after every view asked has
#            answered: `items` a list of {view, ub, rect, visible}, `view`
#            the view's name ("bar", "pane", "launcher", or another view's
#            own name), `ub` and `visible` as pane-rects gives them, and
#            `rect` [x, y, width, height] in the window's coordinates (the
#            view's place in the window added to the element's
#            getBoundingClientRect()). A view that isn't on screen (the
#            closed pane) reports its elements not visible, or none. Like
#            pane-rects, a test-hooks script of Rust's, not the views' own.
#   The launcher's Terminal button is its button#terminal (M5 T6, MN-P6:
#   found by the page's own id, no data-ub). Where in the launcher it sits
#   is the build's.
#   UB_TEST_CHROME_NAV (main.md, "Our views' navigation") is given to the
#   launcher's view once its page says it is ready (as to the bar's and the
#   pane's; a terminal's gets it as it is built), so chrome-lock sees it
#   refuse to leave its page (D7).
#
# Ids (internal, not a claim to the user): the launcher's row takes its
# page id as a New row did (page e3 in row e4 after one row), and what the
# launcher makes there (a terminal, or the page typed) keeps that id. The
# existing scenarios name their terminals by it (new_terminal(st, "e3"),
# close e1, pair e3, shell-end's e1 and e3), so make_terminal waits on it.
#
# The button is pressed with a real click, as the user presses it, so the
# message it sends is the launcher's own, whatever it is called.

WINDOW_AREA = (0, 0, 1200, 800)  # on the screen: the window is at 0, 0
LAUNCHER_TERMINAL = "button#terminal"  # the launcher's Terminal button, by its id
UI_ASKS = {"n": 0}


def ui_rects(st, label):
    """Our views' answer to ["ui-rects", label]: its items, or None (a
    failed check) if none is logged."""
    t = st.send("ui-rects", label)
    hit = logged(lambda e: e["event"] == "ui-rects" and e["detail"]["label"] == label,
                 f"our views' answer {label}", after=t)
    if not hit:
        return None
    items = hit["detail"]["items"]
    return [i for i in (items if isinstance(items, list) else []) if isinstance(i, dict)]


def ui_shown(items, ub):
    """The visible elements `ub` among a ui-rects answer's items."""
    return [i for i in items or [] if i.get("ub") == ub and i.get("visible") is True]


def terminal_button(st, what, timeout=WAIT):
    """Waits for the launcher's Terminal button to show (D118):
    asks our views where their elements are, and again after each drawing
    in the window since the last asking, until the button is visible.
    Returns that answer's items, or None, with a failed check, if it never
    shows within `timeout` s or nothing more is drawn."""
    deadline = time.monotonic() + timeout
    while True:
        XCONN.drain()
        since = XCONN.drawn_count
        UI_ASKS["n"] += 1
        items = ui_rects(st, f"{what} {UI_ASKS['n']}")
        if items is None or ui_shown(items, LAUNCHER_TERMINAL):
            return items
        left = deadline - time.monotonic()
        if left <= 0:
            check(f"waited for the Terminal button to show ({what})", False, f"not seen within {timeout} s")
            return None
        if not wait_until(lambda: XCONN.drawn_in(since, WINDOW_AREA), f"a drawing that may show the Terminal button ({what})",
                          timeout=left, x=True, alive=CURRENT.get("proc")):
            return None


def press_terminal_button(st, what, found=None):
    """Waits for the Terminal button (terminal_button) and clicks its middle
    with the real pointer, then moves the pointer off it, into the content
    area. Returns the time of the click, or None if it wasn't made; the
    answer that showed the button goes into `found["items"]`, if given."""
    wid = window_id()
    origin = window_origin(wid) if wid else None
    items = terminal_button(st, what)
    if found is not None:
        found["items"] = items
    if not (origin and items):
        return None
    r = ui_shown(items, LAUNCHER_TERMINAL)[0].get("rect")
    if not (isinstance(r, list) and len(r) == 4):
        check(f"the Terminal button's place is known ({what})", False, r)
        return None
    t = time.time()
    xdo("mousemove", str(origin[0] + int(r[0] + r[2] / 2)), str(origin[1] + int(r[1] + r[3] / 2)), "click", "1")
    xdo("mousemove", "--window", wid, "700", "500")
    return t


def make_terminal(st, entry="e1"):
    """New (the bar's, M5 T13), then the launcher's Terminal button (D118), and
    waits for the terminal's view to be built in the new row, as `entry`
    (entry-opened, kind terminal; the id the launcher's row took, see
    above). Returns that event, or None."""
    if not handled(st, "bar", {"type": "new"}):
        return None
    t = press_terminal_button(st, f"terminal {entry}")
    return t and logged(is_event("entry-opened", entry=entry, kind="terminal"),
                        f"the Terminal button to make {entry} a terminal", after=t)


def new_terminal(st, entry="e1"):
    """make_terminal, then waits for the terminal's page to be ready."""
    opened = make_terminal(st, entry)
    return opened and logged(is_event("terminal-ready", entry=entry), f"the terminal {entry} to be ready",
                             after=opened["t"])


def screen_until(st, ok, what, timeout=WAIT):
    """Reads the focused terminal's screen (a `screen` step) until `ok(text)`:
    again each time the terminal's page reports more output drawn after the
    last reading. Returns the text that satisfied it, or else the last read,
    with a failed check naming `what`: if the terminal draws nothing more,
    or if `timeout` seconds pass first (output that never stops drawing
    can't hold the harness)."""
    deadline = time.monotonic() + timeout
    last = None
    while True:
        left = deadline - time.monotonic()
        if left <= 0:
            check(f"waited for the terminal's screen ({what})", False, f"not seen within {timeout} s")
            return last
        t = st.send("screen")
        ev = logged(lambda e: e["event"] == "screen", f"the terminal's screen ({what})", after=t, timeout=left)
        if not ev:
            return last
        last = ev["detail"]["text"]
        if ok(last):
            return last
        left = deadline - time.monotonic()
        if left <= 0 or not logged(lambda e: e["event"] == "terminal-drawn", f"more output drawn ({what})",
                                   after=ev["t"], timeout=left):
            if left <= 0:
                check(f"waited for the terminal's screen ({what})", False, f"not seen within {timeout} s")
            return last


def screen_after(st, since, span, what):
    """The focused terminal's screen, read once `span` s have passed since
    time `since` (watch_on: for a check that something never shows, which no
    event can show never will). None, with a failed check, if it isn't read."""
    watch_on(since, span)
    ev = logged(lambda e: e["event"] == "screen", f"the terminal's screen ({what})", after=st.send("screen"))
    return ev and ev["detail"]["text"]


def drawn_since(t):
    """The bytes the terminal pages have reported drawn since time t."""
    return sum(e["detail"]["bytes"] for e in events(CURRENT["log"]) if e["event"] == "terminal-drawn" and e["t"] >= t)


BASH = "/bin/bash --norc --noprofile"
ZSH = "/usr/bin/zsh -f"


def scenario_terminal():
    """M2: New, then the launcher's Terminal button, makes a terminal
    (D118, which changed D43's New); input, output, resize, full-screen
    programs work; closing the terminal ends its shell (D53), removing it
    (D41)."""
    # This run leaves UB_DATA_DIR unset, so the navigator is saved in the
    # default data folder, ~/.local/share/untitled-browser (WHAT, "Own
    # files"), under the run's own scratch HOME.
    # Each step once the one before shows: the command typed once the
    # terminal is ready, its screen read until the output is there.
    seen = {}

    def m2(st):
        if not new_terminal(st):
            return
        st.send("type", "echo m2-$((40+2))\r")
        seen["first"] = screen_until(st, lambda t: "m2-42" in t.replace("echo m2-$((40+2))", ""), "the echo's output")
        st.send("type", "printf '\\033[?1049h\\033[2J\\033[5;5HFULLSCREEN-UP'; sleep 2\r")
        seen["full"] = screen_until(st, lambda t: "FULLSCREEN-UP" in t, "the full-screen program")
    log = steps_run(None, m2, extra={"UB_TEST_SHELL": BASH, "UB_DATA_DIR": None})
    ev = events(log)
    arr = arranges(ev)
    check("nothing is shown at launch (D54)", arr and arr[0]["selected"] is None and arr[0]["shown"] == [], arr[:1])
    check("New, then the Terminal button (D118), shows a terminal in a new row", any(a["selected"] == "e2" and a["shown"] == ["e1"] for a in arr), arr[-1:])
    data = LAST_HOME["path"] / ".local" / "share" / "untitled-browser"
    nav = read_nav(data)
    pages = nav_pages(nav)
    check(f"navigator.toml (version {NAV_VERSION}) records the terminal, in the default data folder when UB_DATA_DIR is unset",
          (nav or {}).get("version") == NAV_VERSION and [(p.get("id"), p.get("kind")) for p in pages] == [("e1", "terminal")],
          ((nav or {}).get("version"), pages))
    sc = [seen.get("first") or "", seen.get("full") or ""]
    check("input reaches the shell and output comes back", "m2-42" in sc[0], sc[:1])
    check("full-screen programs draw (alternate screen)", "FULLSCREEN-UP" in sc[1] and "m2-42" not in sc[1], sc[1:2])

    # Resizing reaches the shell.
    seen = {}

    def resize(st):
        # A size read off the screen, the window resized (and the views laid
        # out at the new size), then the size read again.
        wid = window_id()
        if not (wid and new_terminal(st)):
            return
        st.send("type", "stty size\r")
        seen["a"] = screen_until(st, lambda t: re.search(r"^\d+ \d+$", t, re.M), "the first size")
        t = time.time()
        xdo("windowsize", wid, "900", "600")
        logged(lambda e: e["event"] == "layout" and e["detail"]["width"] == 900, "the views laid out at 900 wide", after=t)
        logged(lambda e: e["event"] == "terminal-resize", "the terminal's new size", after=t)
        n = len(re.findall(r"^\d+ \d+$", seen["a"] or "", re.M))
        st.send("type", "stty size\r")
        seen["b"] = screen_until(st, lambda t: len(re.findall(r"^\d+ \d+$", t, re.M)) > n, "the second size")
    log = steps_run(None, resize, extra={"UB_TEST_SHELL": BASH})
    sc = [seen.get("a") or "", seen.get("b") or ""]
    sizes = [re.findall(r"^(\d+) (\d+)$", s, re.M) for s in sc]
    check("the shell sees the window's size change",
          len(sizes) == 2 and sizes[0] and sizes[1] and sizes[0][-1] != sizes[1][-1], sizes)

    # The user's default shell starts when none is given.
    seen = {}

    def default(st):
        if new_terminal(st):
            st.send("type", "echo default-$((2+2))\r")
            seen["sc"] = screen_until(st, lambda t: "default-4" in t.replace("echo default-$((2+2))", ""), "the output")
    log = steps_run(None, default)
    sc = [seen.get("sc") or ""]
    check("the default shell starts", "default-4" in sc[-1], sc[-1:])

    # A shell that can't start, or ends at once, closes its terminal and
    # says so in the bar if it was an error (D53): see scenario_shell_end.

    # Endless output doesn't keep the terminal from responding.
    seen = {}

    def flood(st):
        # Ctrl-C once the flood has drawn 1 MiB and run 3 s; the echo after
        # it read until its output shows.
        if not new_terminal(st):
            return
        t = st.send("type", "yes flood\r")
        wait_until(lambda: drawn_since(t) >= 1 << 20, "1 MiB of the flood drawn", alive=CURRENT.get("proc"))
        # And at least 3 s of flooding before the Ctrl-C (54ff932: typed at
        # 2 s, Ctrl-C at 5 s), whichever comes later, so the backlog the
        # Ctrl-C must cut through is no smaller than the timed run's.
        watch_on(t, 3.0)
        seen["ctrl_c"] = st.send("type", "\u0003")
        st.send("type", "echo after-$((6*7))\r")
        # "Promptly": the echo's output must show within FLOOD_STOP s of
        # the Ctrl-C (the old timed run read the screen 3 s after it).
        seen["sc"] = screen_until(st, lambda t: "after-42" in t.replace("echo after-$((6*7))", ""),
                                  "the echo after Ctrl-C", timeout=FLOOD_STOP)
        seen["shown"] = time.time()
    FLOOD_STOP = 3.0
    log = steps_run(None, flood, extra={"UB_TEST_SHELL": BASH})
    sc = [seen.get("sc") or ""]
    took = round(seen["shown"] - seen["ctrl_c"], 2) if "shown" in seen and "ctrl_c" in seen else None
    check(f"Ctrl-C stops endless output promptly (the shell's echo shows within {FLOOD_STOP:g} s), and the shell responds",
          "after-42" in sc[-1] and took is not None and took <= FLOOD_STOP, (took, sc[-1][-300:]))

    # Closing a terminal ends its shell (D53): the page is removed, and its
    # row with it (D41), and as it was the selected row, nothing is selected
    # afterwards (D54). The shell's PID, printed by the shell itself, is
    # watched from outside the browser while it still runs. (That typing
    # exit does the same is shell-end's.)
    r = close_terminal_run()
    check("close: control: the shell ran a command and reported its PID, which was running",
          r["pid"] is not None and r["alive_before"], (r["pid"], r["alive_before"]))
    check("close: control: the browser was still running when the shell was observed",
          r["browser_running"], r["browser_running"])
    check("close: control: before the close, the file held e1 and e3 (e5's ended shell removed it)",
          [p.get("id") for p in nav_pages(parse_nav(r["nav_before"]))] == ["e1", "e3"], r["nav_before"])
    check("a shell ending by itself (e5) leaves the other terminals (e1, e3) running, e1's shell alive",
          r["running_after_e5"] == [["e1", "e3"]] and r["alive_before"], (r["running_after_e5"], r["proc"]))
    check("closing e1 stops it and shows the empty view, leaving the other terminal e3 running (D41, D54)",
          r["stopped"] == ["e5", "e1"] and r["final"] == (None, [], ["e3"]), (r["stopped"], r["final"]))
    check("closing the terminal ends its shell", r["gone_after"], r["proc"])
    check("closing removes the page and its row from the file, and only those",
          nav_shape(parse_nav(r["nav"])) == [("e4", ["e3"])], r["nav"])


def proc_state(pid):
    """The state letter of `pid` from /proc, or None if it is gone."""
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0]
    except (OSError, IndexError):  # gone, even while being read (ESRCH)
        return None


def close_terminal_run():
    """Three terminals in three rows (e1 in e2, e3 in e4, e5 in e6); e5's
    shell then ends by itself (exit typed into it) while e1's and e3's run;
    row e2 is selected again; e1's shell prints its PID; then e1 is closed by
    the pane's close, leaving e3 running. Returns what was observed."""
    data = WORK / f"close-{time.time_ns()}"
    seen = {"pid": None, "alive_before": False, "proc": [], "gone_after": False, "browser_running": False,
            "nav_before": ""}
    before = set(WORK.glob("events-*.log"))

    def watch(st):
        # Each step once the one before has shown: e1's shell prints its PID
        # (read off its screen), two more terminals, e5's shell ends (exit
        # typed into it, the focused one), row e2 is selected again, the
        # file is read, then e1 is closed and its shell's end awaited.
        if not new_terminal(st):
            return
        st.send("type", "printf 'SH%s=%s;RDY%s\\n' -PID $$ X\r")
        text = screen_until(st, lambda t: re.search(r"SH-PID=(\d+);RDYX", t), "the shell's PID")
        m = re.search(r"SH-PID=(\d+);RDYX", text or "")
        pid = seen["pid"] = int(m.group(1)) if m else None
        if not pid:
            return
        log = latest_log(before)
        if not (new_terminal(st, "e3") and new_terminal(st, "e5")):
            return
        t = st.send("type", "exit\r")
        if not wait_for(before, is_event("entry-stopped", entry="e5"), "e5's shell to end and its page to stop", after=t):
            return
        t = st.send("pane", {"type": "select", "row": "e2"})
        wait_for(before, lambda e: e["event"] == "arrange" and e["detail"]["selected"] == "e2", "row e2 selected", after=t)
        f = data / "navigator.toml"
        seen["nav_before"] = f.read_text() if f.exists() else ""
        state = proc_state(pid)
        seen["proc"].append(("before", state))
        seen["alive_before"] = state is not None and state != "Z"
        # Once the close is handled, the shell's end, seen by its pidfd,
        # while the browser still runs.
        t = st.send("pane", {"type": "close", "page": "e1"})
        if wait_for(before, is_pane_msg("Close"), "the close", after=t):
            wait_until(lambda: proc_state(pid) in (None, "Z"), "the closed terminal's shell to end", pids=[pid])
        state = proc_state(pid)
        seen["proc"].append(("after", state))
        seen["gone_after"] = state is None or state == "Z"
        seen["browser_running"] = log is not None and not any(e["event"] == "exit" for e in events(log))
        # What the close did to the views, before the exit.
        wait_for(before, is_event("entry-stopped", entry="e1"), "e1 to stop", after=t)
        wait_for(before, lambda e: e["event"] == "arrange" and e["detail"]["selected"] is None, "the empty view", after=t)
        # Nothing else is stopped, and e3 keeps running: watched 3.4 s from
        # the close (54ff932: close at 4.6 s, exit at 8 s).
        watch_on(t, 3.4)
    log = steps_run(None, watch, data_dir=data, extra={"UB_TEST_SHELL": BASH})
    ev = events(log)
    arr = arranges(ev)
    f = data / "navigator.toml"
    i_e5 = next((i for i, e in enumerate(ev) if e["event"] == "entry-stopped" and e["detail"]["entry"] == "e5"), None)
    seen.update({
        "running_after_e5": [sorted(e["detail"]["running"]) for e in ev[i_e5 + 1:] if e["event"] == "arrange"][:1]
                            if i_e5 is not None else [],
        "stopped": [e["detail"]["entry"] for e in ev if e["event"] == "entry-stopped"],
        "final": (arr[-1]["selected"], arr[-1]["shown"], sorted(arr[-1]["running"])) if arr else None,
        "nav": f.read_text() if f.exists() else "",
    })
    return seen


SHELL_END = ROOT / "tests" / "support" / "shell-end.sh"
# A bar notice that says the shell ended with an error: it names an error,
# the exit status, the signal, or that the shell couldn't start.
ERROR_NOTICE = re.compile(r"error|status|signal|exit code|exited with|couldn.t start|failed to start|killed", re.I)
NOT_AN_ADDRESS = "Not an address"


def end_fifo():
    """A FIFO for a shell-end.sh shell to wait on: it ends when end_shell
    writes a line to it, and runs until its terminal ends it if nothing
    does."""
    f = WORK / f"end-{time.time_ns()}"
    os.mkfifo(f)
    return f


def shell_end(pidfile, fifo, how="status 0"):
    """UB_TEST_SHELL for a shell-end.sh shell (tests/support/shell-end.sh)."""
    return f"/bin/sh {SHELL_END} {pidfile} {fifo} {how}"


def shell_pid(pidfile):
    """Waits for a shell-end.sh shell to write its PID file; returns the PID."""
    text = wait_until(lambda: pidfile.exists() and pidfile.read_text().strip(), "the shell's PID file",
                      files=[pidfile.parent], alive=CURRENT.get("proc"))
    return int(text) if text else None


def end_shell(fifo, pid):
    """Tells the shell-end.sh shell waiting on `fifo` to end (a line on the
    FIFO), and waits for its process `pid` to end (its pidfd). The FIFO is
    held open, read and write, until then, so the line is kept even if the
    shell opens the FIFO only after it is written. Returns whether it
    ended."""
    fd = os.open(fifo, os.O_RDWR)
    try:
        os.write(fd, b"end\n")
        return bool(wait_until(lambda: proc_state(pid) in (None, "Z"), "the shell to end", pids=[pid]))
    finally:
        os.close(fd)


# s from a shell's end to the second New, {it ran first: span}: 54ff932's
# second New was at 6.2 s; a shell that ran ended 3 s after it started (at
# 3 s or later), one that ended at once could end at once.
RESPAWN_WINDOW = {True: 3.2, False: 6.2}
AFTER_NEW_WINDOW = 1.8  # s from the second New to the run's end (54ff932: 6.2 s to 8 s)


def shell_end_run(label, shell, pidfile=None, fifo=None):
    """One terminal, made by New and the Terminal button (D118), whose shell ends by itself. A
    shell-end.sh shell (with `pidfile` and `fifo`) is told to end once its
    terminal has been seen showing it running. The steps after the end
    observe, each once the one before has been handled: the focused
    terminal's text (a screen step, which a terminal that has gone doesn't
    answer), a refusal that has nothing to do with the shell (typing a
    non-address, which shows the error page in the empty view since M5
    T9: a control that the bar's messages are handled), then the
    second New (the bar's, M5 T13) and the Terminal button (D118; a control that the browser still handles messages),
    sent a set time after the end, and the run ends a set time after it
    (RESPAWN_WINDOW, AFTER_NEW_WINDOW: the spans in which no terminal must
    be made by itself). Returns what was observed; `pre` is the events
    before the second New."""
    data = WORK / f"end-{time.time_ns()}"
    seen = {"pid": None, "proc": [], "alive_before": False, "gone_after": False}
    before = set(WORK.glob("events-*.log"))

    def watch(st):
        start = time.time()
        if not make_terminal(st, "e1"):  # D118: New, then the Terminal button
            return
        if pidfile:
            # The shell-end.sh shell's PID, read and checked as soon as it is
            # written; it is ended once its terminal has shown it running.
            seen["pid"] = pid = shell_pid(pidfile)
            if not pid:
                return
            s = proc_state(pid)
            seen["proc"].append(("before", round(time.time() - start, 1), s))
            seen["alive_before"] = s is not None and s != "Z"
            wait_for(before, is_event("terminal-ready", entry="e1"), "the terminal to be ready")
            seen["running_screen"] = screen_until(st, lambda text: "SHELL-END-RUNNING" in text,
                                                  "the terminal to show the shell running")
            end_shell(fifo, pid)
            s = proc_state(pid)
            seen["proc"].append(("after", round(time.time() - start, 1), s))
            seen["gone_after"] = s is None or s == "Z"
        stopped = wait_for(before, is_event("entry-stopped", entry="e1"), "the terminal to close")
        if not stopped:
            return
        # Read by the dead-text check: no terminal is focused now, so
        # nothing must answer.
        st.send("screen")
        t = st.send("bar", {"type": "navigate", "input": "hello"})
        wait_for(before, lambda e: e["event"] == "error-page" and e["detail"]["entry"] == "",
                 "the error page in the empty view", after=t)
        # No terminal must be made automatically after the end: the second
        # New is sent RESPAWN_WINDOW s after it (watch_on).
        watch_on(stopped["t"], RESPAWN_WINDOW[bool(pidfile)])
        t = time.time()
        if not make_terminal(st, "e3"):  # D118: New, then the Terminal button
            return
        if not pidfile:  # its shell ends at once too
            wait_for(before, is_event("entry-stopped", entry="e3"), "the second terminal to close", after=t)
        # The run ends AFTER_NEW_WINDOW s after the second New, in which
        # the new terminal must not be replaced either.
        watch_on(t, AFTER_NEW_WINDOW)
    log = steps_run(None, watch, data_dir=data, extra={"UB_TEST_SHELL": shell})
    ev = events(log)
    news = [i for i, e in enumerate(ev) if e["event"] == "chrome-message" and e["detail"]["message"] == "New"]  # the bar's (M5 T13)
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
        # The screen read until it showed the shell running (screen_until).
        "early_screen": [seen.get("running_screen")] if seen.get("running_screen") else [],
        "dead_screens": [e["detail"]["text"][-120:] for e in after_end
                         if e["event"] == "screen" and e["detail"]["entry"] == "e1"],
        "shell_notices": notices,
        "control_notice": any(e["event"] == "error-page" and e["detail"]["reason"].startswith(NOT_AN_ADDRESS)
                              for e in after_end),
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
    button does; an error end gets a one-line bar notice (behind the notice
    icon since M5 T9, D141), a clean one none;
    a terminal whose shell ended is never replaced automatically, so a shell
    that ends at once can't start an endless cycle of new terminals."""
    cases = []  # (label, shell, error?, pidfile)
    for label, args, error in [("exit 3 after running", "status 3", True),
                               ("killed by a signal", "signal KILL", True),
                               ("exit 0 after running", "status 0", False)]:
        pf, fifo = WORK / f"pid-{time.time_ns()}", end_fifo()
        cases.append((label, shell_end(pf, fifo, args), error, pf, fifo))
    cases += [("/bin/false at once", "/bin/false", True, None, None),
              ("a shell that can't start", "/nonexistent/shell", True, None, None),
              ("/bin/true at once", "/bin/true", False, None, None)]
    for label, shell, error, pf, fifo in cases:
        r = shell_end_run(label, shell, pf, fifo)
        # Controls: the shell ended (as the browser saw it), and while it ran
        # it was a real process the terminal showed; bar notices are seen in
        # this run; the browser ran to its exit (the harness's exit step).
        check(f"control ({label}): the browser saw the shell end", r["ended"], r["stopped"])
        if pf:
            check(f"control ({label}): the shell ran and the terminal showed it",
                  r["early_screen"] and "SHELL-END-RUNNING" in r["early_screen"][0], r["early_screen"])
            check(f"control ({label}): its process was running before it ended",
                  r["pid"] is not None and r["alive_before"], r["proc"])
        check(f"control ({label}): a typed non-address is refused after the end (its error page)",
              r["control_notice"], r["shell_notices"])
        check(f"control ({label}): the browser ran to its exit (the harness's exit step)", r["ran_to_exit"], [])
        # Claim 1: it closes as the close button does: the page is removed
        # (D41), and as its row was the selected one, the empty view shows.
        la = r["last_arrange"]
        check(f"{label}: the terminal closes (page stopped, not running, nothing selected)",
              r["stopped"] == ["e1"] and la is not None and "e1" not in la["running"] and la["shown"] == []
              and la["selected"] is None, (r["stopped"], la))
        check(f"control ({label}): the pane listed the terminal before it ended", r["listed"], [])
        pages = nav_pages(parse_nav(r["nav"]))
        check(f"{label}: the ended terminal is removed from the file (version {NAV_VERSION})",
              parse_nav(r["nav"]) is not None and parse_nav(r["nav"]).get("version") == NAV_VERSION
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
        check(f"{label}: no terminal is made automatically (only the first New's, until the second New)",
              r["opened_pre"] == ["e1"], r["opened_pre"])
        check(f"control ({label}): the pane's second New is handled afterwards, and with the Terminal button (D118) makes one terminal",
              r["new_handled"] and r["opened_post"][:1] == ["e3"], r["opened_post"])
        check(f"{label}: the new terminal isn't replaced automatically either (2 made in all)",
              r["new_handled"] and len(r["opened_pre"]) + len(r["opened_post"]) == 2,
              (r["opened_pre"], r["opened_post"]))


def scenario_address_after_last_terminal():
    """D53: when the only terminal's shell ends, the empty view shows and the
    address field still takes typed input: an address typed into it loads.
    (That typing an address loads at all is ui's and focus-keys'.)"""
    # The only terminal (made by New and the Terminal button, D118) has a
    # shell that ends at once; then an address is typed.
    reset_server_log()
    seen = {"wid": None, "typed_at": None}
    t0 = time.time()

    def type_after_end(st):
        # Typed once the shell has ended and the empty view is arranged.
        seen["wid"] = wid = window_id()
        seen["made"] = bool(make_terminal(st))  # D118: New, then the Terminal button
        ended = logged(lambda e: e["event"] in ("shell-exited", "shell-failed") and e["detail"]["entry"] == "e1",
                       "the terminal's shell to end")
        if not (wid and ended and bar_ready()
                and logged(lambda e: e["event"] == "arrange" and e["detail"]["selected"] is None
                           and e["detail"]["running"] == [], "the empty view", after=ended["t"])):
            return
        seen["typed_at"] = round(time.time() - t0, 1)
        t = time.time()
        type_address(wid, "localhost:8080/after-last-terminal")
        wait_server(lambda p: p == "/after-last-terminal", "the typed address to be asked for", after=t)
    data = WORK / f"last-term-{time.time_ns()}"
    log = steps_run(None, type_after_end, data_dir=data, extra={"UB_TEST_SHELL": "/bin/true"})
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
    check("control (last terminal): the terminal (New, then the Terminal button, D118) opened",
          seen.get("made") is True and opened[:1] == ["e1"], (seen.get("made"), opened))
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
    def prompt(st):
        # The shell's prompt on its terminal's screen: it is reading.
        return new_terminal(st) and screen_until(st, lambda t: t.strip(), "the shell's prompt")

    PASTE_WINDOW = 1.0
    for name, shell in [("bash", BASH), ("zsh", ZSH)]:
        seen = {}

        def one_line(st):
            # The paste once the shell's prompt shows; "before" read once the
            # pasted line shows and 1 s has passed since the paste; Enter;
            # "after" read once its output shows.
            if not prompt(st):
                return
            t = st.send("paste", "echo pasted-$((1+1))")
            logged(lambda e: e["event"] == "paste", "the paste to reach the guard", after=t)
            if screen_until(st, lambda t: "echo pasted-$((1+1))" in t, "the pasted line"):
                # A paste that ran wrongly prints its output some time after
                # its line is drawn: the screen is read 1 s after the paste
                # (54ff932: paste at 2 s, screen at 3 s).
                seen["before"] = screen_after(st, t, PASTE_WINDOW, "before Enter")
            st.send("type", "\r")
            seen["after"] = screen_until(st, lambda t: "pasted-2" in t.replace("echo pasted-$((1+1))", ""),
                                         "the command's output")
        log = steps_run(None, one_line, extra={"UB_TEST_SHELL": shell})
        before, after = seen.get("before") or "", seen.get("after") or ""
        check(f"{name}: a one-line paste reaches the prompt", "echo pasted-$((1+1))" in before, before)
        check(f"{name}: it doesn't run before Enter", "pasted-2" not in before.replace("echo pasted-$((1+1))", ""), before)
        check(f"{name}: it runs after Enter", "pasted-2" in after.replace("echo pasted-$((1+1))", ""), after)

    # Each kind of refused text is the paste guard's unit tests (viewer.tests.md);
    # end to end, a line break and an escape sequence.
    for label, text in [("escape sequence", "x\u001b[201~echo PWNED"), ("line break", "echo one-$((5+5))\necho two")]:
        # After the paste, Enter and a marker command are typed: the marker
        # shows the shell was alive and reading, so an empty screen can't
        # pass for a refused paste, and Enter would run anything that got in.
        seen = {}

        def refused(st):
            if not prompt(st):
                return
            t = st.send("paste", text)
            logged(lambda e: e["event"] == "paste", "the paste to reach the guard", after=t)
            st.send("type", "\r")
            st.send("type", "echo alive-$((3+4))\r")
            if screen_until(st, lambda t: "alive-7" in t.replace("echo alive-$((3+4))", ""), "the marker"):
                # Nothing of it may show: the screen checked is read 2.3 s
                # after the paste (54ff932: paste at 2 s, screen at 4.3 s).
                seen["last"] = screen_after(st, t, 2.3, "after the marker")
        log = steps_run(None, refused, extra={"UB_TEST_SHELL": BASH})
        ev = events(log)
        pastes = [e["detail"] for e in ev if e["event"] == "paste"]
        last = seen.get("last") or ""
        check(f"a paste with a {label} is refused", pastes and pastes[0]["accepted"] is False, pastes)
        check(f"the shell was alive and reading after it ({label})", "alive-7" in last, last[-300:])
        rest = last.replace("echo alive-$((3+4))", "")
        check(f"nothing of it reaches the shell ({label})",
              "echo" not in rest and "PWNED" not in rest and "one-10" not in rest, last[-300:])

    # A real paste from the system clipboard (seeded by xclip, pasted with the
    # paste key in the terminal) takes the same guarded route: a two-line
    # text is refused and runs nothing, and, as the control, a one-line text
    # reaches the prompt. Enter is typed after each.
    clip = Clipboard()
    seeded = {}
    seen = {}

    def real_pastes(st):
        # Each paste once the terminal is ready and the click has focused
        # it; the next text is seeded once the guard has had the last (the
        # browser has read the clipboard). Enter reaches the shell after the
        # paste, in order, through the same terminal page. The screen is
        # read last, until the accepted paste's output shows.
        wid = window_id()
        if not (wid and prompt(st)):
            return
        pasted = {}
        for label, text in [("two lines", "echo one-$((5+5))\necho two"), ("one line", "echo real-$((2+3))")]:
            seeded[label] = clip.seed(text)
            t = pasted[label] = time.time()
            xdo("mousemove", "--window", wid, "600", "400", "click", "1")
            if not logged(is_event("focus", page="e1"), "the click to focus the terminal", after=t):
                return
            pasted[label] = time.time()
            xdo("key", "ctrl+shift+v")
            logged(lambda e: e["event"] == "paste", f"the {label} paste to reach the guard", after=t)
            xdo("type", "--delay", "20", "\n")  # --delay: input pacing, not a wait
        if screen_until(st, lambda t: "real-5" in t.replace("echo real-$((2+3))", ""),
                        "the accepted paste's output"):
            # The refused one must run nothing: the screen checked is read
            # 5.7 s after its paste key (54ff932: pressed at 2.3 s or later,
            # screen at 8 s).
            seen["last"] = screen_after(st, pasted["two lines"], 5.7, "after both pastes")
    try:
        log = steps_run(None, real_pastes, extra={"UB_TEST_SHELL": BASH})
    finally:
        clip.stop()
    pastes = [e["detail"] for e in events(log) if e["event"] == "paste"]
    last = seen.get("last") or ""
    check("real paste: control: the clipboard was seeded with each text", seeded == {"two lines": True, "one line": True},
          seeded)
    check("a real paste from the system clipboard reaches the terminal's guard: the two-line one refused, "
          "the one-line one accepted", [p["accepted"] for p in pastes] == [False, True], pastes)
    check("the refused real paste runs nothing, and the accepted one runs after Enter",
          "one-10" not in last and "echo two" not in last and "real-5" in
          last.replace("echo real-$((2+3))", ""), last[-300:])

    # A large paste reaches the shell whole (it is bigger than one keystroke
    # message may be), byte for byte: the program reports the SHA-256 of what
    # it read, so a tab (the one control character a paste may hold) or a
    # non-ASCII character changed on the way fails, even at the same length.
    import hashlib
    big = "#\tcafé\t" + "x" * (100 * 1024) + "\tend"
    want = big.encode()
    # The program counts what it reads until a Ctrl-D (EOT, which a paste
    # can't hold), typed after the paste: it reaches the shell after the
    # paste, in order, so the count ends with the paste, however it is cut up.
    # The paste once the program says it is reading (raw).
    seen = {}

    def big_paste(st):
        if not (new_terminal(st) and screen_until(st, lambda t: "READY" in t, "the program to read")):
            return
        t = st.send("paste", big)
        logged(lambda e: e["event"] == "paste", "the paste to reach the guard", after=t)
        st.send("type", "\u0004")
        seen["sc"] = screen_until(st, lambda t: "GOT " in t, "the program's count")
    log = steps_run(None, big_paste, extra={
        "UB_TEST_SHELL": f"/usr/bin/python3 {ROOT / 'tests' / 'support' / 'count-input.py'}"})
    sc = [seen["sc"]] if seen.get("sc") else []
    pastes = [e["detail"] for e in events(log) if e["event"] == "paste"]
    check("a 100 KB paste is accepted", pastes and pastes[0]["accepted"] is True, pastes)
    check("and reaches the program whole, byte for byte (tabs included)",
          sc and f"GOT {len(want)} {hashlib.sha256(want).hexdigest()}" in sc[-1], sc[-1][-200:] if sc else sc)


def scenario_pane_and_navigator():
    """M2 and M3: the menu button opens and closes the pane, which leaves
    nothing on screen when closed; New; a refused typed address makes no
    page; closing the only terminal shows the empty view (D54). Hidden
    pages, and closing one, are hidden-timer's; relaunch is relaunch-rows';
    damaged files are out-of-range-ids'; a page's own changes are
    page-changes'."""
    # Click the menu button, open and closed; New in between (as the pane's
    # message: the pane's buttons are T10's).
    data = WORK / f"nav-{time.time_ns()}"
    # Points inside where the pane opens, away from any text, and a point
    # well inside the content area (last), read from the display with the
    # pane closed, open, and closed again.
    PANE_POINTS = [(130, 600), (240, 400), (700, 600)]
    px = {}

    def clicks(st):
        # Each reading of the display once the browser has logged the
        # change, and then at each redraw until it shows what the check
        # looks for (the check itself reads that last reading). The second
        # New once the open pane has been read.
        wid = window_id()
        if not (wid and new_terminal(st)):
            return
        px["before"] = shows(lambda: window_pixels(wid, PANE_POINTS), content_fills,
                             "the content to fill the window, the pane closed")
        screenshot("m2-pane-closed")
        t = time.time()
        xdo("mousemove", "--window", wid, "25", "22", "click", "1")
        logged(lambda e: e["event"] == "arrange" and e["detail"]["pane"] is True, "the pane to open", after=t)
        b = px["before"] or [None, None]
        px["open"] = shows(lambda: window_pixels(wid, PANE_POINTS),
                           lambda v: bool(v) and all(o != x for o, x in zip(v[:2], b[:2])), "the open pane on screen")
        screenshot("m2-pane-open")
        t = time.time()
        if make_terminal(st, "e3"):  # D118: New, then the Terminal button
            logged(lambda e: e["event"] == "arrange" and e["detail"]["shown"] == ["e3"], "the second terminal shown",
                   after=t)
        screenshot("m2-new-terminal")
        t = time.time()
        xdo("mousemove", "--window", wid, "25", "22", "click", "1")
        logged(lambda e: e["event"] == "arrange" and e["detail"]["pane"] is False, "the pane to close", after=t)
        px["after"] = shows(lambda: window_pixels(wid, PANE_POINTS), content_fills,
                            "the content to fill the window again")
        # The final state (pane closed, two terminals saved) is read at the
        # exit: watched 4 s from the closing click (54ff932: clicked at 5 s
        # or later, exit at 9 s).
        watch_on(t, 4.0)
    def content_fills(shot):
        # The pane's area shows exactly what the content area shows.
        return bool(shot) and shot[0] == shot[2] and shot[1] == shot[2]
    log = steps_run(None, clicks, data_dir=data, extra={"UB_TEST_SHELL": BASH})
    check("on screen, the content fills the window before the pane opens", content_fills(px.get("before")), px)
    check("on screen, the open pane covers its area", px.get("open") and px.get("before")
          and all(o != b for o, b in zip(px["open"][:2], px["before"][:2])), px)
    check("on screen, the closed pane leaves nothing: its area shows the content again",
          content_fills(px.get("after")), px)
    arr = arranges(events(log))
    check("the menu button opens the pane", any(a["pane"] for a in arr), arr)
    check("New, then the Terminal button (D118), makes and shows a second terminal, in a second row",
          any(a["selected"] == "e4" and a["shown"] == ["e3"] for a in arr), [a["shown"] for a in arr])
    check("the menu button closes the pane, and the content takes the space",
          arr and arr[-1]["pane"] is False and arr[-1]["area"][0] == 0 and (arr[-1]["left"] or [None])[0] == 0,
          arr[-1:])
    check("two terminals are saved, one row each",
          nav_shape(read_nav(data)) == [("e2", ["e1"]), ("e4", ["e3"])]
          and [p.get("kind") for p in nav_pages(read_nav(data))] == ["terminal", "terminal"], read_nav(data))

    # A refused typed address makes no page; closing the only terminal shows
    # the empty view (D54), and the old shell's last events are dropped.
    data = WORK / f"refused-{time.time_ns()}"

    def refuse_and_close(st):
        # The address once the terminal runs, the close once it is refused,
        # the exit once the closed shell's exit has been dropped.
        if not new_terminal(st):
            return
        typed = st.send("bar", {"type": "navigate", "input": "http://public.test/"})
        logged(lambda e: e["event"] == "error-page" and e["detail"]["reason"].startswith("Refused: plain HTTP"),
               "the typed address refused", after=typed)
        t = st.send("pane", {"type": "close", "page": "e1"})
        logged(lambda e: e["event"] == "stale-event" and e["detail"]["key"].startswith("e1#"),
               "the closed shell's exit dropped as stale", after=t)
        # No page, no handled exit: watched 4.5 s from the typed address and
        # 3.5 s from the close (54ff932: typed at 1.5 s, closed at 2.5 s,
        # exit at 6 s).
        watch_on(typed, 4.5)
        watch_on(t, 3.5)
    log = steps_run(None, refuse_and_close, data_dir=data, extra={"UB_TEST_SHELL": BASH})
    ev = events(log)
    opened = [e["detail"] for e in ev if e["event"] == "entry-opened"]
    nav = read_nav(data)
    # Positive control: the typed address was handled, and refused.
    refused = [e for e in ev if e["event"] == "error-page" and e["detail"]["reason"].startswith("Refused: plain HTTP")]
    check("the typed address was refused, with the error page over the terminal (M5 T9, D141)",
          [e["detail"]["entry"] for e in refused] == ["e1"], [e["detail"] for e in refused])
    t_close = next(iter(pane_message_times(ev, "Close")), None)
    early = [e["detail"] for e in ev if e["event"] in ("entry-stopped", "shell-exited")
             and t_close is not None and e["t"] < t_close]
    check("the terminal under the error page keeps its shell until it is closed (M5 T9)",
          t_close is not None and early == [], early)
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
    t_close = next(iter(pane_message_times(ev, "Close")), None)
    early = [e["detail"]["key"] for e in ev if e["event"] == "stale-event" and t_close is not None and e["t"] < t_close]
    check("only a dropped view's events are stale: none before the close", t_close is not None and early == [],
          (t_close, early))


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
    """navigator.toml (version 3: D44 with the launcher's kind) is written when its text changes, and
    only then: after each structural action (pair, unpair, move, close) the
    file holds the rows as they now are; selecting rows and clicking views,
    which change only the selection and the focus, don't rewrite it; exit
    with nothing pending doesn't either (that quitting writes what is
    pending is page-changes'). Observed from outside, by the file's stat
    and text."""
    data = WORK / f"writes-{time.time_ns()}"
    f = data / "navigator.toml"
    states = FileStates(f)  # (wall time, stat, text) while the browser runs
    polls = states.polls
    clicked = {}
    before = set(WORK.glob("events-*.log"))

    def drive(st):
        # Records the file's states while the steps are sent live, each once
        # the one before is handled. The quiet spans are the harness's
        # (watch_on): what the checks observe is that nothing is written in
        # them, and only a clock makes a span of quiet. After the selects,
        # real clicks on the right view of the selected pair, then (once it
        # has the focus) its left view, which move the focus (D38) and
        # change nothing in the file.
        states.start()
        wid = window_id()
        if not wid:
            return
        t = st.send("bar", {"type": "navigate", "input": "localhost:8080/download-page"})  # e1 in e2
        if not wait_for(before, loaded("e1"), "e1 to load", after=t):
            return
        # Two terminals, each by New and then the Terminal button (D118).
        if not (make_terminal(st, "e3") and make_terminal(st, "e5")):                 # e3 in e4, e5 in e6
            return
        for message in [{"type": "pair", "page": "e3", "row": "e2", "side": "right"}]:  # e2 = e1 | e3
            done = handled(st, "pane", message)
            if not done:
                return
        watch_on(done["t"], 2.0)  # quiet: 2 s from the pair (54ff932: pair 3.5 s, select 5.5 s)
        first_select = None
        for row in ["e2", "e6", "e2"]:
            done = handled(st, "pane", {"type": "select", "row": row})
            if not done:
                return
            first_select = first_select or done["t"]
        if not wait_for(before, lambda e: e["event"] == "arrange" and e["detail"]["selected"] == "e2",
                        "the third select's views", after=done["t"]):
            return
        clicked["right"] = time.time()
        xdo("mousemove", "--window", wid, "900", "400", "click", "1")
        wait_for(before, is_event("focus", page="e3"), "the click to focus e3", after=clicked["right"])
        clicked["left"] = time.time()
        xdo("mousemove", "--window", wid, "300", "400", "click", "1")
        focused = wait_for(before, is_event("focus", page="e1"), "the click to focus e1", after=clicked["left"])
        if not focused:
            return
        # Quiet: the unpair no sooner than 3.5 s from the first select and
        # 1.6 s from the left click (54ff932: selects from 5.5 s, the left
        # click at 7.4 s or later, unpair at 9 s).
        watch_on(first_select, 3.5)
        watch_on(clicked["left"], 1.6)
        # Each structural action, then 1 s: the checks read the file's
        # state 0.9 s after each.
        for message in [{"type": "unpair", "row": "e2"},           # e2 = e1, then e7 = e3
                        {"type": "move", "row": "e6", "to": 0},
                        {"type": "close", "page": "e5"}]:          # e6 goes
            done = handled(st, "pane", message)
            if not done:
                return
            watch_on(done["t"], 1.0)  # 54ff932: the structural steps 1 s apart
        watch_on(done["t"], 1.5)  # past the close (54ff932: close at 11 s, exit at 12.5 s)
    log = steps_run(None, drive, data_dir=data, extra={"UB_TEST_SHELL": BASH})
    states.join()
    final = file_stat(f)
    ev = events(log)

    def first(kind):
        return next(iter(pane_message_times(ev, kind)), None)
    t_pair, t_unpair, t_move, t_close = first("Pair"), first("Unpair"), first("Move"), first("Close")
    t_select = first("Select")

    def changes(a, b):
        """Rewrites between wall times a and b: the changes of stat among the
        states the file was in (`held`), None if none was recorded by a."""
        states = [s for _, s, _ in held(polls, a, b)]
        if not any(t <= a for t, _, _ in polls):
            return None
        return sum(1 for x, y in zip(states, states[1:]) if x != y)

    def shape_at(t):
        """The version and rows the file held at wall time t (the last
        record before it)."""
        texts = [x for tt, _, x in polls if tt < t]
        nav = parse_nav(texts[-1]) if texts else None
        return ((nav or {}).get("version"), nav_shape(nav)) if texts else None

    # Positive controls: the timeline happened as sent, the polls cover
    # it, the file was settled before the selects, the selects changed the
    # selected row, and the clicks reached the browser and moved the focus.
    ok = bool(t_pair and t_select and t_unpair and t_move and t_close
              and t_pair < t_select < t_unpair < t_move < t_close)
    check("writes: control: pair, selects, unpair, move and close arrived in order",
          ok, (t_pair, t_select, t_unpair, t_move, t_close))
    check("writes: control: the file existed and its states were recorded through the run",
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
    # holds the version the browser writes, with the rows as they now are.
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
        check(f"after {label}, the file is version {NAV_VERSION} with those rows", got == (NAV_VERSION, want), (got, want))
    last = polls[-1][1] if polls else None
    check("exit with nothing pending doesn't rewrite it", final is not None and final == last, (last, final))
    pages = nav_pages(read_nav(data))
    check("the final file holds the page and the terminal, with their kinds and the page's address",
          [(p.get("id"), p.get("kind")) for p in pages] == [("e1", "page"), ("e3", "terminal")]
          and pages[0].get("url") == "http://localhost:8080/download-page", pages)


class FileStates:
    """The states of the file `f` (navigator.toml) while the latest launch
    runs, recorded in `polls` as (wall time, stat, text): once at the start,
    then each time the kernel reports a change in its folder (the browser
    writes a new file and renames it over the old one), and once more when
    the browser's process ends. A thread records, so the scenario can act
    meanwhile; `start` is called from the run's `during`, `join` after the
    run. Between two records the file was as the first of them says, so
    `held` gives every state it was in over a stretch of time."""

    def __init__(self, f):
        import threading
        self.f, self.polls = f, []
        self.thread = threading.Thread(target=self.run, daemon=True)

    def record(self):
        st = file_stat(self.f)
        try:
            text = self.f.read_text() if st else ""
        except FileNotFoundError:
            text = ""
        self.polls.append((time.time(), st, text))

    def start(self):
        self.proc = CURRENT["proc"]
        self.f.parent.mkdir(parents=True, exist_ok=True)  # the data folder, which the browser makes too
        self.watch = waiting.Files(self.f.parent)
        self.record()
        self.thread.start()

    def run(self):
        def step():
            # Runs after every report: the process's end stops the recording.
            if end.ended():
                return True
            self.record()
            return False
        with waiting.Exit(self.proc.pid) as end:
            self.ended = waiting.wait(step, 3600, [self.watch, end])
        self.record()
        self.watch.close()

    def join(self):
        self.thread.join(timeout=WAIT)
        check("the file's states were recorded until the browser ended",
              not self.thread.is_alive() and getattr(self, "ended", False))


def held(polls, a, b):
    """The (time, stat, text) states a file recorded by FileStates was in
    during [a, b): the one it was in at a (the last record before it) and
    each recorded after a and before b. Empty if a or b is None."""
    if a is None or b is None:
        return []
    before = [p for p in polls if p[0] <= a]
    return before[-1:] + [p for p in polls if a < p[0] < b]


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
    states = FileStates(f)
    polls = states.polls

    def late_title(st):
        # The address is typed (e1 in e2); the page changes its title 20
        # times, 1.0 s to 1.5 s after it loads, the last to LATE. The quiet
        # spans are the harness's (watch_on): what the checks observe is
        # that nothing is written in them.
        states.start()
        typed["t"] = st.send("bar", {"type": "navigate", "input": "localhost:8080/late-title"})
        if not wait_until(lambda: title_seen(events(CURRENT["log"])), "the page's last title to reach the browser",
                          alive=CURRENT.get("proc")):
            return None
        return title_seen(events(CURRENT["log"]))

    typed = {}

    def then_new(st):
        t = late_title(st)
        if t:
            # Quiet: the New no sooner than 6 s from the typing and 4.5 s
            # from the last title (54ff932: typed at 1.5 s, the title at
            # 3 s or later, New at 7.5 s).
            watch_on(typed["t"], 6.0)
            watch_on(t, 4.5)
            done = handled(st, "bar", {"type": "new"})  # e3 in e4: a user action
            if done:
                watch_on(done["t"], 2.5)  # 54ff932: New at 7.5 s, exit at 10 s
    log = steps_run(None, then_new, data_dir=data, extra={"UB_TEST_SHELL": BASH})
    states.join()
    ev = events(log)
    t_typed = t_of(ev, lambda e: e["event"] == "chrome-message" and "late-title" in e["detail"]["message"])
    t_title = title_seen(ev)
    t_new = next(iter(bar_message_times(ev, "New")), None)
    ok = bool(t_typed and t_title and t_new)
    # Positive controls: the timeline happened (typed address, the page's
    # title reaching the browser, then the user's New, with 3 s of quiet
    # between the title and New); the typed address was written at once; the
    # polls cover the run.
    check("late title: the typed address, the page's title and the user's New happened in order, 3 s apart",
          ok and t_typed < t_title and t_title + 3.0 < t_new, (t_typed, t_title, t_new))
    after_typed = [txt for t, st, txt in held(polls, t_typed, t_typed + 0.5)] if ok else []
    check("late title: the typed address is written at once (within 0.5 s)",
          any("localhost:8080/late-title" in x for x in after_typed), after_typed[-1:])
    check("late title: the file's states were recorded through the run",
          ok and polls and polls[0][0] < t_typed and polls[-1][0] > t_new + 1.0, len(polls))
    # The claim: nothing is written from shortly after the typed address
    # until the user's next action, though the page set its title (and its
    # first title) in between; then the action writes the new title.
    quiet = held(polls, t_typed + 0.5, t_new) if ok else []
    stats = {st for t, st, txt in quiet}
    check("a page's own title change is not written while the user does nothing (3 s and more)",
          ok and quiet and len(stats) == 1, f"{len(stats)} different file states in {len(quiet)} records")
    check("a page's own title change is not in the file before the user's next action",
          ok and quiet and all(LATE not in txt for t, st, txt in quiet), [txt for t, st, txt in quiet][-1:])
    after_new = [txt for t, st, txt in held(polls, t_new, t_new + 1.0)] if ok else []
    check("the user's next action writes the page's last title, of its 20 changes (within 1 s)",
          after_new and [p.get("title") for p in nav_pages(parse_nav(after_new[-1])) if p.get("id") == "e1"] == [LATE],
          after_new[-1:])

    # 2. Quitting writes it.
    data = WORK / f"late-title-quit-{time.time_ns()}"
    f = data / "navigator.toml"
    states = FileStates(f)
    polls = states.polls

    def then_quit(st):
        t = late_title(st)
        if t:
            # Quiet, then the exit: 5 s from the typing and 3.5 s from the
            # last title (54ff932: typed at 1.5 s, the title at 3 s or
            # later, exit at 6.5 s).
            watch_on(typed["t"], 5.0)
            watch_on(t, 3.5)
    log = steps_run(None, then_quit, data_dir=data, extra={"UB_TEST_SHELL": BASH})
    states.join()
    ev = events(log)
    t_title = title_seen(ev)
    t_exit = t_of(ev, lambda e: e["event"] == "exit")
    final = f.read_text() if f.exists() else ""
    check("late title at quit: the page's title reached the browser, 3 s before quit",
          t_title and t_exit and t_title + 3.0 < t_exit, (t_title, t_exit))
    before_exit = [txt for t, st, txt in held(polls, t_title, t_exit - 0.2 if t_exit else None)]
    check("late title at quit: the file existed and was recorded before quit", bool(before_exit) and all(before_exit), len(before_exit))
    check("late title at quit: not in the file while the browser ran",
          bool(before_exit) and all(LATE not in x for x in before_exit), before_exit[-1:])
    check("quitting writes the page's last title, of its 20 changes",
          [p.get("title") for p in nav_pages(parse_nav(final))] == [LATE], final)


def css_colour(page, name):
    """The first value the stylesheet of `page` (a file under assets/) gives
    the custom property `name`, as window_pixels gives a colour; its first
    is the light theme's, which the test display uses."""
    m = re.search(rf"{name}:\s*#([0-9a-fA-F]{{6}})", (ROOT / "assets" / page).read_text())
    return "rgb({},{},{})".format(*(int(m.group(1)[i:i + 2], 16) for i in (0, 2, 4))) if m else None


def notice_pixel_run(label, point, trigger, notice_seen, action, hold, setup=(), page="chrome/index.html"):
    """Runs the browser, triggers a notice (`trigger`, a live step
    (target, message), once the bar is ready and the steps in `setup`, if
    any, have been done: "new" (a terminal, ready), "new2" (a second one,
    e3, in a second row) or "pane" (the pane opened)), and
    reads the display's colour at `point` (window coordinates, inside the
    notice's padding): before the notice (the last reading, taken at each
    redraw, before the notice is logged), once it shows (the point shows
    the notice's background, as its page's stylesheet, `page`, gives it),
    `hold` s after it with no action, and once
    the point changes again after `action` (a function of the window id), a
    user action in the view. `notice_seen(event)` says which logged event
    is the notice. Returns what was observed."""
    seen = {"before": None, "shown": None, "held": None, "after": None, "t_before": None, "t_notice": None}
    before_logs = set(WORK.glob("events-*.log"))
    notice_colour = css_colour(page, "--notice-bg")

    def drive(st):
        wid = window_id()
        seen["wid"] = wid
        if not wid:
            return
        for step in setup:
            if step == "new" and not new_terminal(st):
                return
            if step == "new2" and not new_terminal(st, "e3"):
                return
            if step == "pane":
                t = st.send("bar", {"type": "toggle-pane"})
                logged(lambda e: e["event"] == "arrange" and e["detail"]["pane"] is True, "the pane open", after=t)
        if not bar_ready():
            return
        readings = []

        def notice_logged():
            readings.append((time.time(), window_pixels(wid, [point])))
            if len(readings) == 1:
                st.send(*trigger)  # after the first reading, the one before it
            log = latest_log(before_logs)
            return next((e for e in events(log) if notice_seen(e)), None) if log else None
        hit = wait_until(notice_logged, f"the {label} notice to be logged", x=True, alive=CURRENT.get("proc"))
        if not hit:
            return
        t = seen["t_notice"] = hit["t"]
        earlier = [r for r in readings if r[0] < t and r[1]]
        if earlier:
            seen["t_before"], seen["before"] = earlier[-1]
        # The notice is on screen once the point shows its background, the
        # colour its page's stylesheet gives it (the bar's page may still be
        # drawing itself when the notice is logged, so any change from the
        # reading before isn't yet the notice).
        seen["shown"] = shows(lambda: window_pixels(wid, [point]), lambda v: v == [notice_colour],
                              f"the {label} notice on screen ({notice_colour})")
        screenshot(f"notice-{label}-shown")
        # The subject, not a wait: the notice must still show `hold` s after
        # it was given, with no user action.
        time.sleep(max(0, t + hold - time.time()))
        seen["held"] = window_pixels(wid, [point])
        seen["t_held"] = round(time.time() - t, 1)
        screenshot(f"notice-{label}-held")
        # The action returns once the screen has been drawn after its view
        # handled it; the point is read once then, so a notice hidden by
        # anything later (a timer) reads as still there.
        acted = time.time()
        action(wid)
        seen["after"] = window_pixels(wid, [point])
        screenshot(f"notice-{label}-after-action")
        # Nothing else may reach the bar: the run goes on 1 s from the
        # action (54ff932: the run ended 1 s after it).
        watch_on(acted, 1.0)

    st = Steps()
    log = run_browser(None, during=lambda: drive(st), stop_after=True, steps=st, extra={"UB_TEST_SHELL": BASH})
    seen["events"] = events(log)
    return seen


# Inside the notices' padding, clear of their text. M5 T9 (D141): the
# bar's notice is behind its icon at the field's right end, which is 8 px
# inside the window's: the icon (26 px, 3 px inside the field's end, so
# x 1163 to 1189) is on the notice's grey while there is one, and its
# glyph's circle (12 px across, at its middle, x 1176) starts at x 1169,
# so x 1166 at the bar's middle is on the grey, clear of the glyph. The
# terminal's notice ends 12 px from the content view's right and bottom.
BAR_NOTICE_POINT = (1166, 22)
# The first row in the open pane, as the pane is laid out today: the pane
# starts below the bar (44 px); the list's padding takes 8 px, and a row is
# at least 44 px tall, with 2 px below it (pane.html), so y 72 is inside the
# first row and y 112 inside the second. T10 redraws the pane and may move
# it. M5 T13: the pane's buttons (53 px, New alone) are gone, so the rows
# start 53 px higher.
PANE_FIRST_ENTRY = ("100", "72")
TERMINAL_NOTICE_POINT = (1184, 784)
TERMINAL_AREA = (0, 44, 1200, 756)  # on the screen: the window is at 0, 0


def drawn_after(area, what, since=None):
    """Waits for the X server to report a drawing that meets `area` (x, y,
    width, height on the screen) after the first `since` drawings (by
    default, from now on)."""
    if since is None:
        XCONN.drain()
        since = XCONN.drawn_count
    return wait_until(lambda: XCONN.drawn_in(since, area), what, x=True, alive=CURRENT.get("proc"))


def scenario_notices():
    """No timers: the bar's notice and the terminal's notice stay until the
    user's next action in that view, rather than hiding after 4 or 6 s.
    Observed on the display, at a point inside each notice. M5 T9 (D141):
    the bar's notice is its notice icon, on the notice's grey while it has
    one; a refused address, the notice here before, is an error page now
    (refusal-pages), so the bar's notice is a shell's error end."""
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

    # The bar's action is a click on its field (click_field): it hides the
    # notice as the press arrives, before the field is activated, and
    # click_field returns once the field is drawn activated, so that drawing
    # has the notice hidden too. The notice is a terminal's shell ending
    # with an error (exit 3, typed into it).
    shell_error = ("type", "exit 3\r")

    def shell_notice(e):
        return e["event"] == "address" and bool(ERROR_NOTICE.search(e["detail"]["notice"]))

    bar = notice_pixel_run("bar", BAR_NOTICE_POINT, shell_error, shell_notice, click_field, hold=6.5, setup=["new"])
    check_run("bar (a shell's error end, the notice icon)", bar, 6.5)

    def type_key(wid):
        # To the focused view, the terminal New made. Its page hides the
        # notice as it handles the key and then sends the key on, which the
        # browser logs (terminal-input); the next drawing in the terminal's
        # area after that (its cursor blinks, so there is one) has it hidden.
        t = time.time()
        xdo("key", "x")
        if logged(is_event("terminal-input", entry="e1"), "the terminal to handle the key", after=t):
            drawn_after(TERMINAL_AREA, "the terminal drawn after the key")

    term = notice_pixel_run(
        "terminal", TERMINAL_NOTICE_POINT, ("paste", "echo one\necho two"),
        lambda e: e["event"] == "paste" and e["detail"]["accepted"] is False,
        type_key, hold=7.0, setup=["new"], page="terminal/terminal.html")
    check_run("terminal (refused paste)", term, 7.0)

    # The bar's notice also goes with a user action in the side pane: a
    # click on a row there. Two terminals are made and the pane opened by
    # the script before the notice (the pane as the bar's menu message, so
    # no click in the bar is made); the second's shell ends with an error,
    # which closes its row, and the click selects the first row, the first
    # terminal's row e2. Control: the click reached the pane (its select
    # message is logged after the notice), and nothing was clicked in the
    # bar. The click's position assumes today's pane layout
    # (PANE_FIRST_ENTRY); T10 redraws the pane.
    def click_pane_entry(wid):
        # The browser tells the bar to hide its notice before it applies the
        # pane's select, then sends the bar its state: once the bar's page
        # has run that state (bar_ran) it has run the hiding too. The select
        # also rearranges the window, which redraws it whole (reported as
        # two rectangles, the bar's 1200 x 44 and the rest), and that frame
        # may hold the bar's old picture, still showing the notice; the
        # bar's new picture then follows as a drawing of the bar alone, or
        # it is already in the whole window's frame and no drawing of the
        # bar follows. Both come about 0.1 s after the click, often before
        # the harness has read bar_ran from the log. So no drawing's shape
        # or order says which one hid it (B45): the screen at the notice's
        # point is read once the bar has run its state, and again at each
        # drawing reported, until it no longer shows the notice. When that
        # was seen is kept (`cleared`): within 1 s of bar_ran, so a notice
        # hidden later by something else (a timer) fails.
        notice = [css_colour("chrome/index.html", "--notice-bg")]
        t = time.time()
        xdo("mousemove", "--window", wid, *PANE_FIRST_ENTRY, "click", "1")
        sel = logged(is_pane_msg("Select"), "the pane's select", after=t)
        sent = sel and logged(lambda e: e["event"] == "address", "the bar's state after the select", after=sel["t"])
        ran = sent and bar_ran(sent)
        if ran:
            cleared["ran"] = ran["t"]

            def gone(v):
                if v is not None and v != notice:
                    cleared.setdefault("at", time.time())
                    return True
                return False
            shows(lambda: window_pixels(wid, [BAR_NOTICE_POINT]), gone,
                  "the bar drawn without its notice after the select")

    cleared = {}

    pane = notice_pixel_run(
        "bar-pane-click", BAR_NOTICE_POINT, shell_error, shell_notice,
        click_pane_entry, hold=4.0, setup=["new", "new2", "pane"])
    ev = pane["events"]
    t_notice = pane["t_notice"]
    arr = arranges(ev)
    selects = [e["detail"]["message"] for e in ev if e["event"] == "pane-message"
               and t_notice is not None and e["t"] > t_notice and e["detail"]["message"].startswith("Select")]
    bar_msgs = [e["detail"]["message"] for e in ev if e["event"] == "chrome-message"
                and t_notice is not None and e["t"] > t_notice]
    check("bar notice, pane click: control: the pane was open", any(a["pane"] for a in arr), arr[-1:])
    check("bar notice, pane click: control: the click reached the pane (it selected row e2)",
          any('"e2"' in m for m in selects), selects)
    check("bar notice, pane click: control: nothing reached the bar after the notice", bar_msgs == [], bar_msgs)
    gap = cleared.get("at") and cleared.get("ran") and cleared["at"] - cleared["ran"]
    check("bar notice, pane click: the notice was seen gone within 1 s of the bar running the select's state",
          isinstance(gap, float) and gap < 1.0, cleared)
    check_run("bar (a shell's error end), cleared from the pane", pane, 4.0)


# M5 T9 (D141): the sentences the error page gives, as ui.md's Refused
# gives them (the bar's notices' before T9).
NOT_AN_ADDRESS_SENTENCE = "Not an address. Type a web address, such as example.com"
PLAIN_HTTP_REFUSED = "Refused: plain HTTP is only allowed on your local network"
T9_PAGE = "http://localhost:8080/bright"
# A point in the content area clear of the error page's text (window
# coordinates; the page's text is in a 600 px column at the middle, from
# 72 px down).
ERROR_POINT = (1120, 700)


def is_error_page(entry, address=None):
    """A predicate: the error page shown for `entry` (the empty id for the
    empty view's; D141), for `address` if given."""
    return lambda e: e["event"] == "error-page" and e["detail"]["entry"] == entry \
        and (address is None or e["detail"]["address"] == address)


def field_holds(address, refused=True):
    """A predicate: the bar's state, as sent, holds `address` in the field
    (an `address` event: url), with no notice, and `refused` as given."""
    return lambda e: e["event"] == "address" and e["detail"]["url"] == address \
        and e["detail"].get("refused") is refused and not e["detail"]["notice"]


def refusal_run(st, entry, text, what):
    """Sends `text` as an address typed in the bar (the bar's own message),
    and waits for its error page to be shown for `entry`, its text to be
    read (error-page-text, a test hook), and the bar to have run the state
    holding the refused address; returns (the time sent, the error-page
    event, the text event, the bar's state event), Nones for what wasn't
    seen."""
    t = st.send("bar", {"type": "navigate", "input": text})
    shown = logged(is_error_page(entry), f"the error page for {what}", after=t)
    read = shown and logged(is_event("error-page-text", entry=entry), f"the error page's text for {what}", after=t)
    held = shown and logged(lambda e: field_holds(shown["detail"]["address"])(e),
                            f"the bar to hold the refused address for {what}", after=shown["t"])
    return t, shown, read, held and bar_ran(held) and held


def back_from_refusal(st, entry, what):
    """The bar's Back, handled; waits for the error page shown for `entry`
    to go (error-page-gone). Returns (the time, the gone event)."""
    t = time.time()
    handled(st, "bar", {"type": "back"})
    gone = logged(is_event("error-page-gone", entry=entry), f"Back to leave the error page ({what})", after=t)
    return t, gone


def scenario_refusal_pages():
    """M5 T9 (D141; Q19's provisional default, design B): an address the
    user typed and the browser refused shows our own error page in the
    view, in the place of the page it was typed for, and the address field
    holds the refused address throughout, with no notice. Back returns to
    the page as it was (not reloaded), and nothing of the refusal is saved.
    A navigator with one row, e2 (e1, /bright):

    1. With nothing selected (the empty view, D54), "hello" (not an
       address): the error page fills the content area; no row is made;
       Back leaves it, to the empty view.
    2. e2 selected, e1 showing /bright, then in turn: "hello", a typed
       `javascript:` URL, a public `http://` address, and (round 2) text
       holding a right-to-left override (U+202E), which the field and the
       page show escaped (%E2%80%AE). Each: the error
       page in e1's place (its heading, the address and the reason, read
       from the page's text), e1's own view still running under it, the
       field holding the refused address with `refused` and no notice
       until Back, the saved file unchanged while it shows; Back shows
       /bright again with no load of e1.
    Then the run quits (saving): the file holds e2 (e1, /bright) only.

    Fails on the code before T9: no error page is shown (error-page is
    never logged) and the bar gets a notice in the field instead."""
    reset_server_log()
    data = WORK / f"t9-refusals-{time.time_ns()}"
    write_rows(data, [("e2", ("e1", T9_PAGE, "page"), None)])
    cases = [("a typed non-address", "hello", "hello", "This isn't an address", NOT_AN_ADDRESS_SENTENCE),
             ("a typed javascript: URL", "javascript:alert(1)", "javascript:alert(1)", "This address was refused",
              SCRIPT_REFUSED),
             ("a typed public http:// address", "http://public.test/", "http://public.test/",
              "This address was refused", PLAIN_HTTP_REFUSED),
             # Round 2 (Q40's provisional default (c)): a right-to-left
             # override is shown escaped, as a URL writes it, in the field and
             # on the page; the rest as typed.
             ("typed text with a right-to-left override", "abc\u202edef.moc", "abc%E2%80%AEdef.moc",
              "This isn't an address", NOT_AN_ADDRESS_SENTENCE)]
    seen = {"cases": {}}

    error_bg = css_colour("error/error.html", "--bg")
    white = "rgb(255,255,255)"

    def drive(st):
        wid = window_id()
        if not (wid and bar_ready()):
            return

        def on_screen(ok, what):
            # The screen at ERROR_POINT, once it shows what `ok` says.
            return shows(lambda: window_pixels(wid, [ERROR_POINT]), ok, what)

        # 1. The empty view.
        r = refusal_run(st, "", "hello", "the empty view")
        seen["empty"] = {"t": r[0], "shown": r[1], "read": r[2], "held": r[3]}
        seen["empty"]["drawn"] = on_screen(lambda v: v == [error_bg], "the empty view's error page drawn")
        screenshot("t9-error-empty-view")
        tb, gone = back_from_refusal(st, "", "the empty view")
        seen["empty"].update(back=tb, gone=gone)
        seen["empty"]["undrawn"] = on_screen(lambda v: v is not None and v != [error_bg],
                                             "the empty view drawn again without the error page")
        after = gone and logged(lambda e: e["event"] == "address" and e["detail"].get("refused") is False,
                                "the bar's state after Back from the empty view's error page", after=gone["t"])
        seen["empty"]["after"] = after
        # 2. e2 selected, then each typed refusal.
        t = time.time()
        if not (handled(st, "pane", {"type": "select", "row": "e2"}) and finished(T9_PAGE, after=t)
                and bar_shows(T9_PAGE, after=t)):
            return
        seen["loaded"] = time.time()
        for label, text, address, _, _ in cases:
            r = refusal_run(st, "e1", text, label)
            c = seen["cases"][label] = {"t": r[0], "shown": r[1], "read": r[2], "held": r[3]}
            c["nav_during"] = (data / "navigator.toml").read_text() if (data / "navigator.toml").exists() else ""
            c["drawn"] = on_screen(lambda v: v == [error_bg], f"the error page drawn ({label})")
            screenshot("t9-error-" + {"a typed non-address": "non-address", "a typed javascript: URL": "javascript",
                                      "a typed public http:// address": "public-http",
                                      "typed text with a right-to-left override": "bidi"}[label])
            tb, gone = back_from_refusal(st, "e1", label)
            c.update(back=tb, gone=gone)
            c["after"] = gone and bar_shows(T9_PAGE, after=gone["t"])
            if not c["after"]:
                return
            c["undrawn"] = on_screen(lambda v: v == [white], f"{T9_PAGE} drawn again ({label})")
        seen["end"] = time.time()

    log = steps_run(None, drive, data_dir=data)
    ev = events(log)
    label = "T9 error page"

    def between(a, b, pred):
        return [e for e in ev if a is not None and e["t"] >= a and (b is None or e["t"] < b) and pred(e)]

    # 1. The empty view.
    em = seen.get("empty", {})
    sh, gone = em.get("shown"), em.get("gone")
    check(f"{label}, empty view: a typed non-address shows the error page in the empty view (its own place)",
          bool(sh) and sh["detail"]["heading"] == "This isn't an address" and sh["detail"]["address"] == "hello"
          and sh["detail"]["reason"] == NOT_AN_ADDRESS_SENTENCE, sh and sh["detail"])
    arr = between(sh and sh["t"], gone and gone["t"], lambda e: e["event"] == "arrange")
    check(f"{label}, empty view: it is placed in the content area, and no row is selected or made",
          bool(arr) and arr[-1]["detail"].get("errors") == {"": arr[-1]["detail"]["area"]}
          and arr[-1]["detail"]["selected"] is None and arr[-1]["detail"]["shown"] == [],
          arr[-1:] and arr[-1]["detail"])
    read = em.get("read")
    check(f"{label}, empty view: the page says what was refused and why (its text)",
          bool(read) and all(x in read["detail"]["text"] for x in ("This isn't an address", "hello",
                                                                     NOT_AN_ADDRESS_SENTENCE)),
          read and read["detail"])
    held = between(sh and sh["t"], gone and gone["t"], lambda e: e["event"] == "address")
    check(f"{label}, empty view: the field holds the typed text throughout, with no notice",
          bool(held) and all(field_holds("hello")(e) for e in held), [e["detail"] for e in held])
    check(f"{label}, empty view: on screen, the error page is drawn, and gone after Back",
          em.get("drawn") == [error_bg] and em.get("undrawn") not in (None, [error_bg]), (em.get("drawn"), em.get("undrawn")))
    rows = [e["detail"]["rows"] for e in between(em.get("t"), em.get("back"), lambda e: e["event"] == "pane")]
    check(f"{label}, empty view: the navigator still holds its one row (none made for the refusal)",
          all(len(r) == 1 for r in rows), rows[-1:])
    after = em.get("after")
    check(f"{label}, empty view: Back leaves the error page, to the empty view (nothing selected, no error page)",
          bool(gone) and bool(after) and after["detail"]["url"] == ""
          and not any(e["detail"].get("errors") for e in between(gone and gone["t"], seen.get("loaded"),
                                                                 lambda e: e["event"] == "arrange")),
          after and after["detail"])

    # 2. Over e1.
    first_open = [e for e in ev if e["event"] == "entry-opened" and e["detail"]["entry"] == "e1"]
    for case_label, text, address, heading, reason in cases:
        c = seen["cases"].get(case_label, {})
        sh, read, gone = c.get("shown"), c.get("read"), c.get("gone")
        name = f"{label}, {case_label}"
        check(f"{name}: the error page shows for e1, with its heading, the address and the reason",
              bool(sh) and sh["detail"] == {"entry": "e1", "address": address, "heading": heading, "reason": reason},
              sh and sh["detail"])
        check(f"{name}: the page says so (its text holds the heading, the address and the reason)",
              bool(read) and all(x in read["detail"]["text"] for x in (heading, address, reason)),
              read and read["detail"])
        arr = between(sh and sh["t"], gone and gone["t"], lambda e: e["event"] == "arrange")
        check(f"{name}: it is placed where e1 is (the row's left), and e1's own view still runs under it",
              bool(arr) and arr[-1]["detail"].get("errors") == {"e1": arr[-1]["detail"]["left"]}
              and arr[-1]["detail"]["shown"] == ["e1"] and "e1" in arr[-1]["detail"]["running"],
              arr[-1:] and arr[-1]["detail"])
        check(f"{name}: on screen, the error page is drawn in e1's place, and {T9_PAGE} again after Back",
              c.get("drawn") == [error_bg] and c.get("undrawn") == ["rgb(255,255,255)"], (c.get("drawn"), c.get("undrawn")))
        held = between(sh and sh["t"], gone and gone["t"], lambda e: e["event"] == "address")
        check(f"{name}: the field holds the refused address throughout, with no notice ({address})",
              bool(held) and all(field_holds(address)(e) for e in held), [e["detail"] for e in held])
        nav = parse_nav(c.get("nav_during", ""))
        check(f"{name}: while it shows, the saved file holds e1's own address, not the refused one",
              nav is not None and [(p.get("id"), p.get("url")) for p in nav_pages(nav)] == [("e1", T9_PAGE)],
              c.get("nav_during"))
        loads = between(c.get("t"), c.get("after") and c["after"]["t"],
                        lambda e: e["event"] in ("page-load", "entry-stopped", "entry-opened")
                        and e["detail"].get("entry") == "e1")
        check(f"{name}: Back leaves it and shows e1 as it was ({T9_PAGE}, no load, not stopped or rebuilt)",
              bool(gone) and bool(c.get("after")) and loads == [], [(e["event"], e["detail"]) for e in loads])
    check(f"{label}: control: e1's view was built once, at its row's selection", len(first_open) == 1,
          [e["detail"] for e in first_open])
    refused = [a for _, _, a, _, _ in cases] + ["hello", "\u202e"]
    nav = read_nav(data)
    check(f"{label}: the file holds e2 (e1, {T9_PAGE}) at the end, and no refused address ever",
          nav is not None and [(p.get("id"), p.get("url")) for p in nav_pages(nav)] == [("e1", T9_PAGE)]
          and not any(a in (data / "navigator.toml").read_text() for a in refused if a != "hello"),
          nav)
    in_field = [e["detail"]["notice"] for e in ev if e["event"] == "address" and e["detail"]["notice"]]
    check(f"{label}: no notice is given for any of them (they are error pages)", in_field == [], in_field)


def notice_icon(ev, label):
    """The notice icon (button#notice), the panel (section#notice-panel)
    and the panel's text (p#notice-text) in the bar-rects answer `label`:
    {name: item}."""
    for e in ev:
        if e["event"] == "bar-rects" and e["detail"]["label"] == label:
            return {i.get("ub"): i for i in e["detail"]["items"] if isinstance(i, dict)
                    and i.get("ub") in ("button#notice", "section#notice-panel", "p#notice-text", BAR_FIELD)}
    return {}


def icon_at_field_end(items):
    """Whether the visible notice icon lies inside the address field, at its
    right end (its right edge within 12 px of the field's, wholly in the
    field's right quarter)."""
    icon, field = items.get("button#notice", {}), items.get(BAR_FIELD, {})
    i, f = icon.get("rect"), field.get("rect")
    if not (icon.get("visible") is True and isinstance(i, list) and isinstance(f, list)):
        return False
    inside = f[0] - 0.5 <= i[0] and i[0] + i[2] <= f[0] + f[2] + 0.5 and f[1] - 0.5 <= i[1] and i[1] + i[3] <= f[1] + f[3] + 0.5
    return inside and (f[0] + f[2]) - (i[0] + i[2]) <= 12 and i[0] >= f[0] + 3 * f[2] / 4


def scenario_notice_icon():
    """M5 T9 (D141; Q19's provisional default, design A for every notice
    that isn't a refused address): a shell that ended with an error is
    told by the notice icon at the address field's right end, never in the
    field. The icon is always there (D121's rule): greyed out (disabled)
    with no notice, not greyed with one. A click on it opens its panel in
    the bar's own view, made taller for it (the content area starts lower),
    holding the notice's text; a second click closes it. A click on the
    field (the user's next action) takes the notice away: the panel
    closes, the bar's view is its own height again, and the icon is greyed.
    The field holds no notice throughout (the bar's state: no address, the
    empty view, `refused` false).

    Fails on the code before T9: there is no icon (button#notice is a
    div#notice, the notice in the field)."""
    seen = {}

    def area_top(after, top, what):
        return logged(lambda e: e["event"] == "arrange" and (e["detail"]["area"] or [0, 0])[1] == top,
                      what, after=after)

    def drive(st):
        wid = window_id()
        if not (wid and bar_ready()):
            return
        bar_rects(st, "t9 icon before")
        if not new_terminal(st):
            return
        t = st.send("type", "exit 3\r")
        if not logged(is_event("entry-stopped", entry="e1"), "the terminal to close after exit 3", after=t):
            return
        sent = logged(lambda e: e["event"] == "address" and e["detail"]["notice"], "the bar's notice", after=t)
        if not (sent and bar_ran(sent)):
            return
        seen["notice"] = sent
        items = notice_icon(events(CURRENT["log"]), "t9 icon lit") if bar_rects(st, "t9 icon lit") is not None else {}
        rect = (items.get("button#notice") or {}).get("rect")
        if not isinstance(rect, list):
            return
        screenshot("t9-icon-lit")
        x, y = str(int(rect[0] + rect[2] / 2)), str(int(rect[1] + rect[3] / 2))
        for n, (want, top) in enumerate([(True, 44 + 96), (False, 44), (True, 44 + 96)]):
            t = time.time()
            xdo("mousemove", "--window", wid, x, y, "click", "1")
            xdo("mousemove", "--window", wid, "600", "500")
            msg = logged(is_event("chrome-message", message=f"NoticePanel {{ open: {str(want).lower()} }}"),
                         f"the icon's click {n + 1} to {'open' if want else 'close'} the panel", after=t)
            seen[f"click{n}"] = msg and area_top(msg["t"], top, f"the content area to start at {top}")
            if not seen[f"click{n}"]:
                return
            bar_rects(st, f"t9 panel {n}")
            if n == 0:
                screenshot("t9-icon-panel")
        t = seen["field"] = time.time()
        click_field(wid)
        msg = logged(is_event("chrome-message", message="NoticePanel { open: false }"),
                     "the click on the field to close the panel", after=t)
        seen["closed"] = msg and area_top(msg["t"], 44, "the content area to start at 44 again")
        xdo("key", "Escape")
        bar_rects(st, "t9 icon after")
        # Round 3: a click on the icon and, at once, one on the field: the
        # field's (an action) takes the notice away, whichever of Rust's
        # answer to the icon and the field's click comes first; the panel
        # must end closed, with the bar its own height. A new notice is
        # made first (a second terminal's exit 3).
        if new_terminal(st, "e3"):
            t = st.send("type", "exit 3\r")
            again = logged(lambda e: e["event"] == "address" and e["detail"]["notice"], "a second notice", after=t)
            if again and bar_ran(again):
                t = seen["race"] = time.time()
                fx, fy = map(str, FIELD_CLICK)
                xdo("mousemove", "--window", wid, x, y, "click", "1", "mousemove", "--window", wid, fx, fy, "click", "1")
                watch_on(t, 2.0)
                seen["race_end"] = time.time()

    log = steps_run(None, drive, extra={"UB_TEST_SHELL": BASH})
    ev = events(log)
    label = "T9 notice icon"
    before, lit = notice_icon(ev, "t9 icon before"), notice_icon(ev, "t9 icon lit")
    panels = [notice_icon(ev, f"t9 panel {n}") for n in range(3)]
    after = notice_icon(ev, "t9 icon after")
    note = seen.get("notice")
    check(f"{label}: control: the shell's error end gave the bar a notice",
          bool(note) and bool(ERROR_NOTICE.search(note["detail"]["notice"])), note and note["detail"])
    for name, items, disabled in [("with no notice", before, True), ("with the notice", lit, False),
                                  ("after the field's click", after, True)]:
        icon = items.get("button#notice") or {}
        check(f"{label}: {name}, the icon is there at the field's right end, {'greyed out' if disabled else 'not greyed'}",
              icon_at_field_end(items) and icon.get("disabled") is disabled, icon)
        check(f"{label}: {name}, the panel is closed", (items.get("section#notice-panel") or {}).get("visible") is False,
              items.get("section#notice-panel"))
    text = (panels[0].get("p#notice-text") or {}).get("text")
    check(f"{label}: a click on the icon opens the panel in the bar's view (taller: the content starts at 140), "
          "holding the notice", bool(seen.get("click0")) and (panels[0].get("section#notice-panel") or {}).get("visible") is True
          and bool(note) and text == note["detail"]["notice"], (seen.get("click0") and seen["click0"]["detail"]["area"], text))
    panel = panels[0].get("section#notice-panel") or {}
    check(f"{label}: the panel is drawn below the bar's buttons, in the bar's own view",
          isinstance(panel.get("rect"), list) and panel["rect"][1] >= 44, panel)
    check(f"{label}: a second click closes it (the content starts at 44 again), and a third opens it",
          bool(seen.get("click1")) and (panels[1].get("section#notice-panel") or {}).get("visible") is False
          and bool(seen.get("click2")) and (panels[2].get("section#notice-panel") or {}).get("visible") is True,
          [p.get("section#notice-panel") for p in panels])
    check(f"{label}: the user's next action (a click on the field) takes the notice away and closes the panel",
          bool(seen.get("closed")), seen.get("closed") and seen["closed"]["detail"])
    r0, r1 = seen.get("race"), seen.get("race_end")
    panel = [e["detail"]["open"] for e in ev if e["event"] == "notice-panel" and r0 and e["t"] >= r0]
    tops = [(e["detail"]["area"] or [0, 0])[1] for e in ev if e["event"] == "arrange" and r0 and r1 and r0 <= e["t"] < r1]
    check(f"{label}: round 3: a click on the icon then at once on the field leaves the panel closed and the bar its "
          "own height (no empty panel)", bool(r0) and (not panel or panel[-1] is False) and (not tops or tops[-1] == 44),
          (panel, tops))
    held = [e["detail"] for e in ev if e["event"] == "address" and note and e["t"] >= note["t"]
            and e["t"] < seen.get("field", float("inf"))]
    check(f"{label}: the field holds no notice and no address throughout (the empty view's state)",
          bool(held) and all(d["url"] == "" and d.get("refused") is False for d in held), held)


def bar_item(ev, label, ub):
    """The item `ub` in the bar-rects answer `label` (the raw item: rect,
    visible, disabled, focused, text), or {}."""
    for e in ev:
        if e["event"] == "bar-rects" and e["detail"]["label"] == label:
            return next((i for i in e["detail"]["items"] if isinstance(i, dict) and i.get("ub") == ub), {})
    return {}


def scenario_notice_keyboard():
    """M5 T9 round 2: the notice icon works from the keyboard, and its notice
    is announced. The bar has the keyboard (a click on the field, then
    Escape) before the notice comes (a terminal's shell ends with exit 3).
    Then Tab, again until the icon has the focus (the bar's own reading of
    document.activeElement, by bar-rects): moving the focus is no action,
    so the notice stays and the icon stays enabled; Enter on the icon opens
    its panel. The notice is in the bar's live region (div#notice-live,
    role status) as soon as it comes, and the region is emptied when the
    notice goes.

    Fails on T9 round 1: the first Tab is a key, which took the notice away
    and greyed the icon before it could be reached; and the notice wasn't
    in any live region (the panel's, hidden, held it).

    Round 3: from the icon, Shift+Tab twice (shield, then the field), Tab
    twice (shield, icon) and Super alone, each keeping the notice: the
    order field, shield, icon both ways. Enter opens the panel; Shift+Tab
    to the shield keeps it; Right there, an action, takes the notice away
    and closes the panel. Fails on round 2: X11 sends Shift+Tab as
    ISO_Left_Tab, whose key WebKitGTK doesn't give as "Tab", and Super's
    key isn't "Meta", so both took the notice away."""
    seen = {"tabs": 0}

    def drive(st):
        wid = window_id()
        if not (wid and bar_ready()):
            return
        if not new_terminal(st):
            return
        click_field(wid)
        xdo("key", "Escape")
        t = st.send("type", "exit 3\r")
        sent = logged(lambda e: e["event"] == "address" and e["detail"]["notice"], "the bar's notice", after=t)
        if not (sent and bar_ran(sent)):
            return
        seen["notice"] = sent["detail"]["notice"]
        bar_rects(st, "kb lit")
        for n in range(12):
            xdo("key", "Tab")
            seen["tabs"] = n + 1
            bar_rects(st, f"kb tab {n}")
            if bar_item(events(CURRENT["log"]), f"kb tab {n}", "button#notice").get("focused"):
                seen["at"] = f"kb tab {n}"
                break
        if "at" not in seen:
            return
        # Round 3: the keys that move the focus, both ways, and a lone
        # modifier keep the notice; each is read after it (bar-rects).
        for key in ["shift+Tab", "shift+Tab", "Tab", "Tab", "super"]:
            xdo("key", key)
            k = len(seen.setdefault("moves", []))
            bar_rects(st, f"kb move {k}")
            seen["moves"].append(key)
        t = seen["enter"] = time.time()
        xdo("key", "Return")
        seen["opened"] = logged(is_event("chrome-message", message="NoticePanel { open: true }"),
                                "Enter on the icon to open its panel", after=t)
        bar_rects(st, "kb panel")
        # Back to the shield (the notice kept), then Right there, a key that
        # is an action: the notice goes, and the panel closes.
        xdo("key", "shift+Tab")
        bar_rects(st, "kb shield again")
        t = time.time()
        xdo("key", "Right")
        logged(is_event("chrome-message", message="NoticePanel { open: false }"), "Right to close the panel", after=t)
        bar_rects(st, "kb after")

    log = steps_run(None, drive, extra={"UB_TEST_SHELL": BASH})
    ev = events(log)
    label = "T9 notice keyboard"
    note = seen.get("notice")
    check(f"{label}: control: the shell's error end gave the bar a notice", bool(note) and bool(ERROR_NOTICE.search(note)),
          note)
    live = bar_item(ev, "kb lit", "div#notice-live")
    check(f"{label}: the notice is announced: the bar's live region (role status) holds it",
          bool(note) and live.get("text") == note, live)
    at = seen.get("at")
    icon = bar_item(ev, at, "button#notice") if at else {}
    check(f"{label}: Tab reaches the icon, which still has its notice (enabled) ({seen['tabs']} Tabs)",
          bool(at) and icon.get("disabled") is False, (seen["tabs"], icon))
    check(f"{label}: Enter on the icon opens its panel, which holds the notice",
          bool(seen.get("opened")) and bar_item(ev, "kb panel", "section#notice-panel").get("visible") is True
          and bar_item(ev, "kb panel", "p#notice-text").get("text") == note,
          (bar_item(ev, "kb panel", "section#notice-panel"), bar_item(ev, "kb panel", "p#notice-text")))
    want = [("shift+Tab", "button#shield"), ("shift+Tab", "div#display"), ("Tab", "button#shield"),
            ("Tab", "button#notice"), ("super", "button#notice")]
    got = []
    for k, (key, _) in enumerate(want):
        items = [e for e in ev if e["event"] == "bar-rects" and e["detail"]["label"] == f"kb move {k}"]
        its = items[0]["detail"]["items"] if items else []
        focused = next((i.get("ub") for i in its if i.get("focused") and i.get("ub") in
                        ("div#display", "button#shield", "button#notice")), None)
        got.append((key, focused, bar_item(ev, f"kb move {k}", "button#notice").get("disabled")))
    check(f"{label}: round 3: the focus moves field, shield, icon (Shift+Tab back from the icon to the shield and the "
          "field, Tab forward again), and Super alone keeps it on the icon",
          [(k, f) for k, f, _ in got] == want, got)
    check(f"{label}: round 3: Shift+Tab, Tab and Super alone each keep the notice (the icon stays enabled)",
          len(got) == 5 and all(d is False for _, _, d in got), got)
    check(f"{label}: round 3: Shift+Tab from the open panel's icon keeps the notice too",
          bar_item(ev, "kb shield again", "button#notice").get("disabled") is False
          and bar_item(ev, "kb shield again", "button#shield").get("focused") is True,
          (bar_item(ev, "kb shield again", "button#notice"), bar_item(ev, "kb shield again", "button#shield")))
    after_live = bar_item(ev, "kb after", "div#notice-live")
    check(f"{label}: Right (an action) takes the notice away: the live region is emptied, the icon greyed",
          after_live.get("text") == "" and bar_item(ev, "kb after", "button#notice").get("disabled") is True,
          (after_live, bar_item(ev, "kb after", "button#notice")))


def deep_file():
    """A page on disk at a path whose file: URL is over 8 KiB (ui::MAX_URL):
    twelve folders of 120 "é" each (240 bytes each, within a name's 255),
    each é written %C3%A9 in the URL, six bytes; the path itself is about
    2.9 KiB, within the system's limit. Returns its path."""
    d = WORK / "deep"
    for _ in range(12):
        d = d / ("é" * 120)
    d.mkdir(parents=True, exist_ok=True)
    f = d / "deep.html"
    f.write_text("<!doctype html><title>deep</title>")
    return f


def scenario_icon_notices():
    """M5 T9 round 2: the notices that aren't error pages go behind the
    notice icon, the field holding the page's own address, never what was
    refused:

    1. A page's own refused navigation (ViewEvent::Refused): /nav sends its
       page to a public http:// address (D9). The bar's notice is the
       plain-HTTP sentence; the field holds /nav's address; no error page.
    2. A launcher drop where some items open and one is refused: two files
       from outside at once, the first a plain page, the second at a path
       whose URL is over 8 KiB (not an address). The first opens in the
       launcher's row; the bar's notice says the other isn't an address; no
       error page; the field never holds the refused URL.

    Not covered: the error page's view failing to build (`show_refusal`'s
    fallback to the icon): no test hook can make a trusted view fail to
    build."""
    from urllib.parse import quote
    if not DRAG_SOURCE.exists():
        check("icon notices: control: the drag source (examples/spike_pane_drag) was built", False, DRAG_SOURCE)
        return
    label = "T9 icon notices"
    target = "http://public.test:8080/nav-target-http"
    start = "https://public.test:8443/nav?to=" + quote(target, safe="")
    seen = {}

    def drive_nav(st):
        if not (window_id() and bar_ready()):
            return
        seen["notice"] = logged(lambda e: e["event"] == "address" and e["detail"]["notice"],
                                "the bar's notice for the page's refused navigation")
    log = steps_run(start, drive_nav)
    ev = events(log)
    n = seen.get("notice")
    refused = [e["detail"] for e in ev if e["event"] == "navigation" and e["detail"].get("url", "").startswith(target)]
    check(f"{label}: control: the page's own navigation to {target} was refused (Refuse(PlainHttp))",
          any(d.get("decision") == "Refuse(PlainHttp)" and not d.get("user") for d in refused), refused)
    check(f"{label}: a page's own refused navigation goes behind the notice icon, the field holding the page's own "
          "address", bool(n) and n["detail"]["notice"] == PLAIN_HTTP_REFUSED and n["detail"]["url"].startswith(
              "https://public.test:8443/nav?") and n["detail"].get("refused") is False, n and n["detail"])
    check(f"{label}: ... with no error page", not any(e["event"] == "error-page" for e in ev), [])

    ok = WORK / "t9-ok.html"
    ok.write_text("<!doctype html><title>t9 ok</title>")
    deep = deep_file()
    ok_url = "file://" + str(ok)
    src_out = WORK / f"t9-source-{time.time_ns()}.log"

    def source_says(what):
        return [ln for ln in (src_out.read_text(errors="replace").splitlines() if src_out.exists() else [])
                if ln.startswith("IPC source ") and f'"ev":"{what}"' in ln]

    def drive_drop(st):
        wid = window_id()
        env = clean_env({"SPIKE_SECONDS": "300", "SPIKE_FILES": f"{ok}\n{deep}"})
        src = subprocess.Popen(["dbus-run-session", "--", str(DRAG_SOURCE)], env=env, cwd=str(WORK),
                               stdout=open(src_out, "w"), stderr=subprocess.DEVNULL, start_new_session=True)
        try:
            fid = wait_until(lambda: xdo("search", "--onlyvisible", "--name", "spike-file-source").split(),
                             "the drag source's file window", x=True, pids=[src.pid])
            if not (wid and fid and bar_ready()):
                return
            bo, fo = window_origin(wid), window_origin(fid[0])
            t = time.time()
            if not (handled(st, "bar", {"type": "new"}) and logged(is_event("launcher-ready", entry="e1"),
                                                                    "the launcher to be ready", after=t)):
                return
            n = len(source_says("source-dragend"))
            t = seen["drop"] = time.time()
            seen["dragged"] = drag_onto("launcher", fo[0] + 200, fo[1] + 60, bo[0] + 300, bo[1] + 600)
            wait_until(lambda: len(source_says("source-dragend")) > n, "the source to end the drag")
            seen["loaded"] = logged(lambda e: e["event"] == "page-load" and not e["detail"]["started"]
                                    and e["detail"]["entry"] == "e1" and e["detail"]["url"] == ok_url,
                                    "the first file to load in the launcher's row", after=t)
            seen["drop_notice"] = logged(lambda e: e["event"] == "address" and e["detail"]["notice"],
                                         "the bar's notice for the file left out", after=t)
        finally:
            if src.poll() is None:
                os.killpg(src.pid, 15)
                if wait_proc(src, "the drag source, after SIGTERM", 10) is None:
                    os.killpg(src.pid, 9)
                    wait_proc(src, "the drag source, after SIGKILL", 10)
    log = steps_run(None, drive_drop)
    ev = events(log)
    check(f"{label}: control: the two files were dragged onto the launcher", seen.get("dragged") is True, seen)
    check(f"{label}: control: the deep file's URL is over 8 KiB",
          len(("file://" + quote(str(deep))).encode()) > 8 * 1024, len(quote(str(deep))))
    check(f"{label}: of two files dropped on a launcher, the first opens in its row", bool(seen.get("loaded")), [])
    dn = seen.get("drop_notice")
    check(f"{label}: ... and the one left out goes behind the notice icon (not an address), with no error page",
          bool(dn) and dn["detail"]["notice"] == NOT_AN_ADDRESS_SENTENCE and not any(e["event"] == "error-page" for e in ev),
          dn and dn["detail"])
    leaked = [e["detail"]["url"][:80] for e in ev if e["event"] == "address" and "%C3%A9%C3%A9" in e["detail"]["url"]]
    check(f"{label}: ... and the field never holds the refused file's URL", leaked == [], leaked)


def scenario_user_navigation_saves():
    """A navigation the user started is written to navigator.toml when it
    commits, holding the new URL: an address typed on the page already
    shown, with no further action, and Back from the bar. Observed from
    outside, by the file's text, as navigator-writes does."""
    data = WORK / f"user-nav-{time.time_ns()}"
    f = data / "navigator.toml"
    FIRST, SECOND = "http://localhost:8080/commit-first", "http://localhost:8080/commit-second"
    states = FileStates(f)
    polls = states.polls
    reset_server_log()

    def commit(url, after):
        return logged(lambda e: e["event"] == "page-load" and e["detail"]["started"] and e["detail"]["url"] == url,
                      f"{url} to commit", after=after)

    def drive(st):
        # The steps live, each once the one before is handled or committed;
        # the quiet spans are the harness's (watch_on), since what the
        # checks observe is the file in them.
        # The spans match or exceed 54ff932's: typed at 1.5 s and 4 s, New
        # at 7 s, select at 8 s, Back at 9.5 s, exit at 13 s.
        states.start()
        t1 = st.send("bar", {"type": "navigate", "input": "localhost:8080/commit-first"})  # e1 in e2
        c = commit(FIRST, t1)
        if not (c and wait_until(lambda: "/commit-first" in paths(), "the first page asked for",
                                 alive=CURRENT.get("proc"))):
            return
        watch_on(t1, 2.5)  # 54ff932: 2.5 s between the two typed addresses
        t2 = st.send("bar", {"type": "navigate", "input": "localhost:8080/commit-second"})  # on e1, focused
        c = commit(SECOND, t2)
        if not c:
            return
        watch_on(t2, 3.0)  # no action: 54ff932's 3 s from the typing to the New
        new = handled(st, "bar", {"type": "new"})  # e3 in e4: a user action that saves
        if not new:
            return
        watch_on(new["t"], 1.0)  # 54ff932: 1 s from the New to the select
        t = st.send("pane", {"type": "select", "row": "e2"})
        if not logged(lambda e: e["event"] == "arrange" and e["detail"]["selected"] == "e2", "e2 shown again",
                      after=t):
            return
        watch_on(t, 1.5)  # 54ff932: 1.5 s from the select to Back
        t = st.send("bar", {"type": "back"})
        if commit(FIRST, t):
            watch_on(t, 3.5)  # 54ff932: 3.5 s from Back to the exit
    log = steps_run(None, drive, data_dir=data, extra={"UB_TEST_SHELL": BASH})
    states.join()
    ev = events(log)

    def t_of(pred):
        return next((e["t"] for e in ev if pred(e)), None)

    def page_url(text):
        return next((p.get("url") for p in nav_pages(parse_nav(text)) if p.get("id") == "e1"), None)

    t_typed = t_of(lambda e: e["event"] == "chrome-message" and "commit-second" in e["detail"]["message"])
    t_commit2 = t_of(lambda e: e["event"] == "page-load" and e["detail"]["started"]
                     and e["detail"]["url"] == SECOND)
    t_new = next(iter(bar_message_times(ev, "New")), None)
    t_back = t_of(lambda e: e["event"] == "chrome-message" and e["detail"]["message"] == "Back")
    t_commit1 = t_of(lambda e: e["event"] == "page-load" and e["detail"]["started"]
                     and e["detail"]["url"] == FIRST and t_back is not None and e["t"] > t_back)
    t_exit = t_of(lambda e: e["event"] == "exit")
    at = lambda a, b: [page_url(txt) for t, st, txt in held(polls, a, b)]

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
    # (the New saves it, whatever the commit did).
    okb = bool(t_back and t_commit1 and t_exit and t_commit1 + 1.5 < t_exit)
    check("user nav, back: control: Back committed the earlier page, 1.5 s before quit",
          okb, (t_back, t_commit1, t_exit))
    pre_back = at(t_back - 0.5 if t_back else None, t_back)
    check("user nav, back: control: just before Back the file held the later address",
          bool(pre_back) and all(u == SECOND for u in pre_back), pre_back[-1:])
    after_back = at(t_commit1, t_commit1 + 1.0 if t_commit1 else None)
    check("Back from the bar is written when it commits: the file holds the earlier address (within 1 s)",
          okb and FIRST in after_back, after_back[-1:])


def scenario_user_mark_superseded():
    """The user's mark belongs to its load (D58; ui.md, "The user's
    navigation"). On a page that has committed once (so the next commit is
    not the view's first, which is always the user's), the user types /slow
    (a response that takes 2 s), and, once the server has its request,
    types an address that redirects to /red. WebKit ends the /slow load,
    and reports it failed: that failure is the superseded load's, so it
    must not end the mark of the load that replaced it. /red then commits
    as the user's (`user: true`), and the navigator is saved at that commit
    (D58): the file holds /red, with no further action of the user's.
    Typing saves the address typed (`Rows::typed`), so the redirect is what
    makes the commit's save visible: only that save writes /red."""
    data = WORK / f"user-mark-{time.time_ns()}"
    FIRST, SLOW, RED = ("http://localhost:8080/commit-first", "http://localhost:8080/slow",
                        "http://localhost:8080/red")
    reset_server_log()
    s = {}

    def commit(url, after):
        return logged(lambda e: e["event"] == "page-load" and e["detail"]["started"] and e["detail"]["url"] == url,
                      f"{url} to commit", after=after)

    def drive(st):
        if not commit(FIRST, st.send("bar", {"type": "navigate", "input": "localhost:8080/commit-first"})):
            return
        t = st.send("bar", {"type": "navigate", "input": "localhost:8080/slow"})
        if not wait_server(lambda p: p == "/slow", "the server to have /slow's request", after=t):
            return
        t = s["red typed"] = st.send("bar", {"type": "navigate", "input": "localhost:8080/redirect?to=/red"})
        c = s["red"] = commit(RED, t)
        if not c:
            return
        s["failed"] = logged(is_event("main-load-failed", entry="e1", url=SLOW), "/slow's load to be reported failed",
                             after=t)
        # Read each time the data folder changes (the save renames a new
        # file over the old), until it holds /red or the wait fails.
        s["file"] = wait_until(lambda: next((p.get("url") for p in nav_pages(read_nav(data) or {})
                                             if p.get("id") == "e1" and p.get("url") == RED), None),
                               "the navigator file to hold /red", files=(data,), alive=CURRENT.get("proc"))

    log = steps_run(None, drive, data_dir=data)
    ev = events(log)
    red = s.get("red")
    failed = s.get("failed")
    check("user mark: control: /slow's load was ended by the next and reported failed, before /red committed",
          bool(failed and red) and failed["t"] <= red["t"], (failed, red and red["t"]))
    after = [e["detail"]["message"] for e in ev if e["event"] in ("chrome-message", "pane-message")
             and s.get("red typed") and e["t"] >= s["red typed"] and e["detail"]["message"] != "Ready"]
    check("user mark: control: after the redirect to /red was typed, the user did nothing more (the exit step is "
          "no message, and the bar's Ready is the bar's own)", len(after) == 1 and "redirect" in after[0], after)
    check("a typed address that supersedes a slow one commits as the user's (the superseded load's failure "
          "doesn't end its mark)", bool(red) and red["detail"]["user"] is True, red and red["detail"])
    check("... and the navigator is saved at that commit: the file holds the address committed",
          s.get("file") == RED, read_nav(data))


def descendants(pid):
    """The processes under `pid`, from /proc's lists of children."""
    todo, seen = [pid], []
    while todo:
        p = todo.pop()
        seen.append(p)
        try:
            for t in Path(f"/proc/{p}/task").iterdir():
                todo += [int(c) for c in (t / "children").read_text().split()]
        except (FileNotFoundError, ProcessLookupError):
            pass
    return seen[1:]


def browser_pid(launcher_pid, timeout=WAIT):
    """The browser's own process under `launcher_pid` (dbus-run-session):
    the descendant whose executable is BIN. /proc is read when the kernel
    reports BIN opened (its exec) and whenever the run folder changes (the
    browser's first event creates its test log), so a process that has
    already started is found at once. None if the launcher ends first (the
    browser has ended), or, with a failed check, after `timeout` seconds."""
    want = os.path.realpath(BIN)
    gone = waiting.Exit(launcher_pid)

    def found():
        for p in descendants(launcher_pid):
            try:
                if os.path.realpath(f"/proc/{p}/exe") == want:
                    return p
            except OSError:
                pass
        return "gone" if gone.ended() else None
    try:
        with waiting.Files(BIN, mask=waiting.IN_OPEN) as execs:
            pid = wait_until(found, "the browser's process", timeout, sources=[execs, gone])
    finally:
        gone.close()
    return pid if isinstance(pid, int) else None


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
        live = Steps()
        proc, log = launch({"UB_TEST_SHELL": BASH, **live.env()}, data_dir=data)
        seen = {"pid": None, "title": False, "file_before": "", "code": None, "secs": None, "gone": False}
        try:
            seen["pid"] = pid = browser_pid(proc.pid)
            if bar_ready():
                live.send("bar", {"type": "navigate", "input": "localhost:8080/late-title"})
            seen["title"] = bool(wait_until(
                lambda: any(e["event"] == "pane" and any(x.get("title") == LATE for x in pane_pages(e["detail"]))
                            for e in events(log)), "the page's title to reach the browser"))
            # The title must not be written yet: the file is read 0.5 s
            # after the title arrives (54ff932: 0.5 s).
            watch_on(time.time(), 0.5)
            seen["file_before"] = f.read_text() if f.exists() else ""
            if pid:
                t0 = time.time()
                os.kill(pid, sig)
                code = wait_proc(proc, f"the browser, after {name}")
                if code is not None:
                    seen["code"], secs = code, round(time.time() - t0, 2)
                    seen["secs"] = secs if secs <= 5 else None
                    seen["took"] = secs
                st = proc_state(pid)
                seen["gone"] = st is None or st == "Z"
        finally:
            stop(proc, 9)
            live.close()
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
              (seen.get("took"), seen["gone"]))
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


def signal_during_startup(delay):
    """Launches the browser with a fresh data folder and sends its process
    SIGTERM. With `delay` a number, the signal is sent that many seconds
    after the browser logs `termination-caught` (the first line of main has
    run, and the signals are caught); with `delay` None, as soon as the
    browser's process exists, before it catches them: when the kernel
    reports BIN opened for its exec, to the launcher's child that is not
    dbus-daemon (the one doing the exec). Returns what was observed. The
    browser's stderr is kept if it exits non-zero."""
    import signal as sigmod
    data = WORK / f"sig-start-{time.time_ns()}"
    err = WORK / f"stderr-{time.time_ns()}.log"
    seen = {"pid": None, "caught_at_send": None, "sent_after": None, "code": None, "secs": None}
    execs = waiting.Files(BIN, mask=waiting.IN_OPEN)
    proc, log = launch({"UB_TEST_SHELL": BASH}, data_dir=data, err=err)
    try:
        if delay is None:
            def app_child():
                for p in descendants(proc.pid):
                    try:
                        if os.path.basename(os.path.realpath(f"/proc/{p}/exe")) != "dbus-daemon":
                            return p
                    except OSError:
                        pass
                return None
            seen["pid"] = pid = wait_until(lambda: execs.reports and app_child(), "the browser's exec",
                                           sources=[execs])
        else:
            caught = wait_until(lambda: next((e for e in events(log) if e["event"] == "termination-caught"), None),
                                "the browser to catch termination signals (termination-caught)", pids=[proc.pid])
            seen["pid"] = pid = browser_pid(proc.pid) if caught else None
            if pid:
                # The subject, not a wait: the signal is sent this long after
                # the signals are caught, at each of several moments of startup.
                time.sleep(max(0, caught["t"] + delay - time.time()))
                seen["sent_after"] = round(time.time() - caught["t"], 3)
        if pid:
            seen["caught_at_send"] = sigterm_caught(pid)
            os.kill(pid, sigmod.SIGTERM)
            t0 = time.time()
            seen["code"] = wait_proc(proc, "the browser, after SIGTERM")
            seen["secs"] = round(time.time() - t0, 2) if seen["code"] is not None else None
    finally:
        execs.close()
        stop(proc, 9)
    stderr = err.read_text(errors="replace") if err.exists() else ""
    if seen["code"] != 0:
        ART.mkdir(parents=True, exist_ok=True)
        shutil.copy(err, ART / f"signal-startup-{time.time_ns()}.log")
    ev = [e["event"] for e in events(log)]
    seen["stage"] = "rules installed" if "content-rules-installed" in ev else "before the rules were installed"
    seen["saved"] = (data / "navigator.toml").exists()
    seen["stderr"] = [l for l in stderr.splitlines() if "panicked" in l][:2]
    return seen


def scenario_signal_at_startup():
    """A termination signal during startup still exits cleanly: with a
    fresh data folder, SIGTERM is sent to the browser's process 0, 0.05, 0.1
    and 0.2 s after it logs that it catches termination signals (so the
    first line of main has run; before that, while its libraries load, no
    code of the browser's can catch it), and its exit status must be 0 each
    time.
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
    """The test hooks exist only in a test-hooks build: run with
    UB_EXIT_AFTER_MS and UB_TEST_LOG set, the plain binary neither exits by
    itself nor writes the log. (That neither binary holds the other's hook
    names, window.ub.screen included, is tests/test_hooks.rs.)"""
    # Control: the test-hooks binary, with the same environment, exits by
    # itself and writes its log.
    proc, log = launch({"UB_TEST_SHELL": BASH}, ms=500)
    code = wait_proc(proc, "the test-hooks browser, which exits by itself")
    stop(proc)
    check("test hooks: control: the test-hooks binary exits by itself and writes its log",
          code == 0 and log.exists(), (code, log.exists()))

    if not PLAIN_BIN.exists():
        check("the plain binary ignores UB_EXIT_AFTER_MS", False, "no plain binary")
        return
    proc, log = launch({"UB_TEST_SHELL": BASH}, binary=PLAIN_BIN, ms=500)
    try:
        wid = window_id()
        # The subject, not a wait: the plain binary must still be running
        # 4 s on, well past the 500 ms the hook would have ended it at.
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
#   new-window-refused {entry, url}; download-refused {entry, url} (until
#                                 M4 T2: a download is now saved, see "M4")
#   main-load-failed {entry, url}   url: the address whose load failed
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
#            notice.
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
#   drag-over {view}  a view that takes drops from outside it ("bar",
#            "launcher") was told of a drag's motion over it and said it
#            may copy (Linux; M5 T19): the drag has reached that view, so a
#            release now drops there. Logged at each such motion.
#
# Step targets (UB_TEST_STEPS, as UB_TEST_SCRIPT's): "type", "paste" and "screen" act on the
# focused page when it is a terminal, and do nothing otherwise.
#
# Added in T10 (the pane-ui scenarios read them):
#   pane     each page in rows[].left and rows[].right gains
#            running: bool   whether the page has a running view (the dot).
#   pane-rects {label, items}
#            logged in answer to the step ["pane-rects", label]:
#            the pane page's elements it names, each {ub, rect, visible}:
#            `ub` the element's `data-ub`, or `<tag>#<id>` for one the page
#            gives an id instead (M5 T6, MN-P6), `rect` its
#            getBoundingClientRect() as [x, y, width, height] in CSS pixels
#            of the pane's view, `visible` whether it can be seen (its rect
#            has a size and el.checkVisibility({opacityProperty: true,
#            visibilityProperty: true}) is true). `label` is the step's
#            message, given back so the scenario can wait for that answer.
#            The script, like `screen`'s, is Rust's (test-hooks only), not
#            the pane page's. The names the scenario looks for:
#              "row ROW"        a row; "grip ROW" its grip
#              "pill PAGE"      a page's pill; "close PAGE" its close button
#              "unpair ROW"     a pair's unpair button (only on pairs)
#              "dot PAGE"       the running dot (absent, or not visible,
#                               for a page that isn't running)
#              "div#marker"     the mark of where a drag would drop: visible
#                               while a drop place is marked, absent or not
#                               visible otherwise (pane-ui-refresh reads it)
#            Where the elements sit is the pane's choice: the scenario reads
#            their positions from this event.
#
# T11 needs no new event: `arrange` is logged whenever the views are placed,
# so on every divider motion that moves them. T9 and T12 need none either.
#
# Added for waiting on events rather than on a clock:
#   terminal-input {entry}  a terminal's page sent typed input on (it has
#            handled the key).
#   bar-updated {seq}  the bar's page has run the state numbered `seq`
#            (the `address` event that reported it carries the same `seq`).
#   termination-caught {}   the first thing main does: from then on a
#            termination signal can't end the process outright
#            (signal-at-startup sends its signal a time after it).
#   terminal-ready {entry}  a terminal's page said it is ready: it takes
#            input and draws the shell's output from then on.
#   terminal-drawn {entry, bytes}  a terminal's page has drawn `bytes` more
#            of the shell's output.
#   terminal-resize {entry, cols, rows}  a terminal's page reported its new
#            size (and the shell is told it).
#
# Live steps (UB_TEST_STEPS, the Steps class): the same targets as the
# script's, sent by the harness when it has seen what each must follow,
# plus "exit", which ends the run as UB_EXIT_AFTER_MS would (saving,
# logging "exit").
#
# M4 T9, as T17 changed it (D154): the trust switch's test-log events and
# steps are listed under "M4, T17: the trust switch" below. The step
# "bar-rects" LABEL, as "pane-rects", is for the bar's page: it logs
# bar-rects {label, items}, each item {ub, rect, visible, tag} for an
# element the page names and for every button (ub its `data-ub`, or
# "<tag>#<id>"), rect in the bar view's CSS pixels. The address field is
# div#display; the shield, button#shield, sits inside it, at its left end,
# and no button is right of it (D131).
# Added in M4 T5 (D118): the step "ui-rects" and its event, specified above
# make_terminal.
# M5 T9 (D141): notices out of the address field.
#   error-page {entry, address, heading, reason}  the error page shown in
#            the place of page `entry` ("" for the empty view's), for an
#            address the user asked for that was refused.
#   error-page-gone {entry}; error-page-ready {entry}; error-page-text
#            {entry, text} (a test hook: the page's text, read by the
#            browser's own script once the page is ready)
#   address  gains `refused`: the field holds a refused address (its url);
#            `notice` is the notice behind the bar's icon, never in the field
#   arrange  gains `errors`: {entry: [x, y, w, h]} for each error page placed
#   focus    gains `error` true when the focused page's error page took it
#   bar-rects items gain `disabled` (a disabled control) and `text` (for an
#            element marked data-ub-text: the notice panel's p#notice-text);
#            the notice icon is button#notice, its panel section#notice-panel
#   chrome-message "NoticePanel { open: true }" / "... false }"

L_PAIR, R_PAIR = (300, 400), (900, 400)  # inside each half of a pair, pane closed, 1200 wide


def wait_for(before, pred, what, timeout=WAIT, after=None):
    """Waits for the run started after `before` to log an event matching
    `pred` (at or after time `after`, if given); returns that event, or
    None with a failed check naming `what`. The log is read again each time
    the run folder changes, which includes each line the browser writes."""
    def hit():
        log = latest_log(before)
        return next((e for e in events(log) if pred(e) and (after is None or e["t"] >= after)), None) if log else None
    return wait_until(hit, what, timeout, alive=CURRENT.get("proc"))


def logged(pred, what, after=None, timeout=WAIT):
    """wait_for on the latest launch's test log."""
    def hit():
        log = CURRENT.get("log")
        return next((e for e in events(log) if pred(e) and (after is None or e["t"] >= after)), None) if log else None
    return wait_until(hit, what, timeout, alive=CURRENT.get("proc"))


def is_event(name, **detail):
    """A predicate: an event named `name` whose detail has these values."""
    return lambda e: e["event"] == name and all(e["detail"][k] == v for k, v in detail.items())


def bar_ready():
    """Waits for the bar's page to say it is ready and to have run the state
    the browser then sends it, and for the pane's page to say it is ready
    too: until the pane's page has loaded, its view may take the keyboard
    from the bar. The bar then takes clicks and keys."""
    ready = logged(lambda e: e["event"] == "chrome-message" and e["detail"]["message"] == "Ready", "the bar to be ready")
    sent = ready and logged(lambda e: e["event"] == "address", "the bar's state after Ready", after=ready["t"])
    return sent and bar_ran(sent) and \
        logged(lambda e: e["event"] == "pane-message" and e["detail"]["message"] == "Ready", "the pane to be ready")


def bar_ran(sent):
    """Waits for the bar's page to have run the state the `address` event
    `sent` reports (its `bar-updated`, logged with the same number once the
    page has run it). The page runs a state some time after it is sent; a
    click or keys that reach it before then act on its old state (seen: a
    click on Back found it disabled)."""
    return logged(lambda e: e["event"] == "bar-updated" and e["detail"]["seq"] == sent["detail"]["seq"],
                  f"the bar to run its state {sent['detail']['seq']}")


def bar_shows(url, after=None):
    """Waits for the browser to send the bar its state for `url`, loaded
    (an `address` event: url, not loading), and for the bar's page to have
    run that very state: its buttons are then as that state says (Back
    enabled when the page can go back), for a click on them."""
    shown = logged(lambda e: e["event"] == "address" and e["detail"]["url"] == url and e["detail"]["loading"] is False,
                   f"the bar to show {url}, loaded", after)
    return shown and bar_ran(shown)


def finished(url, after=None):
    """Waits for a page load of `url` to finish (page-load, not started)."""
    return logged(lambda e: e["event"] == "page-load" and not e["detail"]["started"] and e["detail"]["url"] == url,
                  f"{url} to finish loading", after)


def shows(sample, ok, what, timeout=WAIT):
    """Waits for the screen to show what `ok(sample())` says, reading it
    again after each drawing the X server reports. Returns the last sample
    (whether or not it came true, a failed check if not), so the caller's
    own check reads what the screen showed."""
    last = {}

    def good():
        last["v"] = sample()
        return ok(last["v"])
    wait_until(good, what, timeout, x=True, alive=CURRENT.get("proc"))
    return last.get("v")


def loaded(page):
    return lambda e: e["event"] == "page-load" and not e["detail"]["started"] and e["detail"]["entry"] == page


def key_reports(srv, name, a, b):
    """The keys the /keys page `name` reported between times a and b (as the
    server got them), in the order the page saw them (its numbers: the
    reports are separate fetches, which can arrive out of order)."""
    from urllib.parse import parse_qs, urlsplit
    if a is None or b is None:
        return []
    got = [parse_qs(urlsplit(e["path"]).query) for e in srv
           if e["path"].startswith(f"/key?name={name}&") and a <= e["t"] < b]
    return [q.get("k", [""])[0] for q in sorted(got, key=lambda q: int(q.get("n", ["0"])[0]))]


def keys_reported(name, want, after):
    """Waits for the /keys page `name` to have reported every key in `want`
    (as many times as listed; others may come too) since time `after`. Its
    reports are separate fetches, which may reach the server out of order,
    so the wait is for all of them, not for the last typed."""
    from collections import Counter
    from urllib.parse import parse_qs, urlsplit

    def all_in():
        got = Counter(parse_qs(urlsplit(e["path"]).query).get("k", [""])[0] for e in server_log()
                      if e["path"].startswith(f"/key?name={name}&") and e["t"] >= after)
        return not (Counter(want) - got)
    return wait_until(all_in, f"page {name} to report the keys {''.join(want)!r}", alive=CURRENT.get("proc"))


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
        # Keys are typed once the click has moved the focus (the browser's
        # focus event), and the next step waits for the page to report the
        # last key typed: keys reach a view in the order they are typed.
        wid = window_id()
        ok = wait_for(before, loaded("e1"), "e1 to load") and wait_for(before, loaded("e3"), "e3 to load")
        seen["loaded"] = bool(ok)
        if not wid or not ok or not bar_ready():
            return

        seen["right"] = time.time()
        xdo("mousemove", "--window", wid, *map(str, R_PAIR), "click", "1")
        wait_for(before, is_event("focus", page="e3"), "the click to focus e3", after=seen["right"])
        xdo("type", "--delay", "60", "abc")  # --delay: input pacing, not a wait
        keys_reported("R", ["a", "b", "c"], seen["right"])
        # None may reach the left page: the left click no sooner than 1.7 s
        # from the right one (54ff932: 0.5 s, "abc", then 1 s).
        watch_on(seen["right"], 1.7)
        seen["left"] = time.time()
        xdo("mousemove", "--window", wid, *map(str, L_PAIR), "click", "1")
        wait_for(before, is_event("focus", page="e1"), "the click to focus e1", after=seen["left"])
        xdo("type", "--delay", "60", "p")  # --delay: input pacing, not a wait
        for _ in range(6):
            xdo("key", "Tab")
        xdo("type", "--delay", "60", TAB_MARKER)  # --delay: input pacing, not a wait
        xdo("key", "Return")
        typed = time.time()
        keys_reported("L", ["p"] + list(TAB_MARKER) + ["Enter"], seen["left"])
        # None may reach the bar: watched 1.5 s from the Return before the
        # bar is typed into (54ff932: 1.5 s).
        watch_on(typed, 1.5)
        seen["end"] = time.time()
        # Control: the same text typed into the address field reaches the bar.
        t = time.time()
        type_address(wid, BAR_MARKER)
        wait_server(lambda p: p.endswith(BAR_MARKER.split("/", 1)[1]), "the address typed into the field to load",
                    after=t)
        # None may reach the right page: watched 3.4 s from the Return
        # (54ff932: 1.5 s, the bar's typing, 1.5 s, then the run's end);
        # the check reads the right page's keys up to here.
        watch_on(typed, 3.4)
        seen["watched"] = time.time()
    log = steps_run(None, with_setup([("pane", {"type": "pair", "page": "e3", "row": "e2", "side": "right"}), ("pane", {"type": "select", "row": "e2"})], drive, takes_steps=False), data_dir=data, stop_after=True)
    ev = events(log)
    srv = server_log()

    def keys(name, a, b):
        return key_reports(srv, name, a, b)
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
    w = seen.get("watched")
    check("after clicking the left page, Tab and typing never reach the right one",
          l is not None and w is not None and keys("R", l, w) == [], keys("R", l, w))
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


def scenario_pane_select_keys():
    """D38: a row selected by a real click in the pane gives its page the
    keyboard, so keys typed next reach the page and not the pane the click
    was in. The page already runs (selected once and then hidden), so it
    gets the keyboard from the selection, not from its view being made.
    Controls: both pages loaded, the click reached the pane and selected the
    row, and the other page gets none of the keys."""
    reset_server_log()
    data = WORK / f"pane-keys-{time.time_ns()}"
    write_rows(data, [("e2", ("e1", "http://localhost:8080/keys?name=P", "page"), None),
                      ("e4", ("e3", "http://localhost:8080/keys?name=Q", "page"), None)])
    seen = {}
    before = set(WORK.glob("events-*.log"))

    def drive():
        # The keys are typed once the click's select has given e1 the focus,
        # and the run ends once page P reports the last of them.
        wid = window_id()
        seen["loaded"] = bool(wait_for(before, loaded("e1"), "e1 to load") and wait_for(before, loaded("e3"), "e3 to load"))
        if not wid or not seen["loaded"]:
            return
        # The second select (e4), sent by the setup, is arranged.
        if not wait_for(before, lambda e: e["event"] == "arrange" and e["detail"]["selected"] == "e4", "row e4 shown"):
            return
        seen["click"] = time.time()
        xdo("mousemove", "--window", wid, *PANE_FIRST_ENTRY, "click", "1")
        wait_for(before, is_event("focus", page="e1"), "the click's select to focus e1", after=seen["click"])
        seen["typed"] = time.time()
        xdo("type", "--delay", "60", "abc")  # --delay: input pacing, not a wait
        keys_reported("P", ["a", "b", "c"], seen["typed"])
        # None may reach page Q: watched 1.5 s from the typing (54ff932: 1.5 s).
        watch_on(seen["typed"], 1.5)
        seen["end"] = time.time()
    log = steps_run(None, with_setup([("bar", {"type": "toggle-pane"}), ("pane", {"type": "select", "row": "e2"}),
                                      ("pane", {"type": "select", "row": "e4"})], drive, takes_steps=False), data_dir=data, stop_after=True)
    ev = events(log)
    srv = server_log()
    a, b = seen.get("typed"), seen.get("end")

    def keys(name):
        return key_reports(srv, name, a, b)
    t = seen.get("click")
    selects = [e["detail"]["message"] for e in ev if e["event"] == "pane-message" and t is not None and e["t"] > t
               and e["detail"]["message"].startswith("Select")]
    check("pane select keys: control: both pages loaded", seen.get("loaded"), seen)
    check("pane select keys: control: the click in the pane selected row e2", any('"e2"' in m for m in selects), selects)
    check("pane select keys: control: the other page gets none of the keys", keys("Q") == [], keys("Q"))
    check("after a running page's row is selected by a click in the pane, typed keys reach the page",
          keys("P") == ["a", "b", "c"], keys("P"))


def scenario_hidden_timer():
    """T8, D41: a hidden page keeps running, and closing it stops it. A page
    whose timer changes its title every 300 ms (and reports each change) is
    shown, then another row is selected; its title keeps changing while
    hidden, as the server's reports and the title saved at quit show. A
    second timer page (e5, reporting /tick?timer=), started first and
    hidden since, is closed while hidden: its reports stop."""
    reset_server_log()
    data = WORK / f"hidden-{time.time_ns()}"
    write_rows(data, [("e2", ("e1", "http://localhost:8080/title-timer", "page"), None),
                      ("e4", ("e3", "http://localhost:8080/download-page", "page"), None),
                      ("e6", ("e5", "http://localhost:8080/timer", "page"), None)])
    def reports(prefix, n, after, what):
        # The pages' own timers are the subject here; the steps wait for
        # their reports rather than for fixed times.
        return wait_until(lambda: len([e for e in server_log() if e["path"].startswith(prefix) and e["t"] >= after]) >= n,
                          what, alive=CURRENT.get("proc"))

    def drive(st):
        shown = handled(st, "pane", {"type": "select", "row": "e2"})
        if not (shown and reports("/tick?n=", 3, shown["t"], "3 timer reports from e1 shown")):
            return
        hidden = handled(st, "pane", {"type": "select", "row": "e4"})
        if not (hidden and reports("/tick?n=", 10, hidden["t"] + 0.5, "10 timer reports from e1 hidden")
                and reports("/tick?timer=", 5, shown["t"] + 0.5, "5 timer reports from e5 hidden")):
            return
        closed = handled(st, "pane", {"type": "close", "page": "e5"})
        # e5 must stay silent after the close: watched 2.5 s from it
        # (54ff932: close at 6 s, exit at 8.5 s).
        if closed:
            watch_on(closed["t"], 2.5)

    log = steps_run(None, with_setup([("pane", {"type": "select", "row": "e6"})], drive), data_dir=data)
    ev = events(log)
    sel = pane_message_times(ev, "Select")
    t_show, t_hide = (sel[1:] + [None, None])[:2]
    t_close = next(iter(pane_message_times(ev, "Close")), None)
    other = [e["t"] for e in server_log() if e["path"].startswith("/tick?timer=")]
    check("hidden timer: control: the closed page ran while hidden, before the close",
          t_show and t_close and len([t for t in other if t_show + 0.5 < t < t_close]) >= 5, len(other))
    check("closing a hidden page stops it (no report after the close)",
          t_close is not None and [t for t in other if t > t_close + 0.7] == [], other[-3:])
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
    """T8, T12, D46: every page has its own store, in memory only, read by
    the pages themselves. Page e1 sets a long-lived and a session cookie and
    stores a value in localStorage, IndexedDB and the Cache API, then reads
    them back in the same page (the control: the stores work in this run).
    Page e3, on the same site, finds none of them (each page has its own
    store). After a relaunch, page e1 finds none of them; the data folder
    holds no site data, and nothing is written outside it."""
    reset_server_log()
    data = WORK / f"stores-{time.time_ns()}"
    write_rows(data, [("e2", ("e1", "http://localhost:8080/store-set", "page"), None),
                      ("e4", ("e3", "http://localhost:8080/store-check?other", "page"), None)])
    def store_report(at):
        return wait_until(lambda: any(r.get("at") == at for r in store_reports()), f"the store report {at}",
                          alive=CURRENT.get("proc"))

    def first(st):
        # The disk is checked after the exit: watched 5.2 s from the first
        # select and 2.5 s from the second (54ff932: selects at 0.3 s and
        # 3 s, exit at 5.5 s).
        s1 = handled(st, "pane", {"type": "select", "row": "e2"})
        if not (s1 and store_report("same")):
            return
        s2 = handled(st, "pane", {"type": "select", "row": "e4"})
        if s2 and store_report("other"):
            watch_on(s1["t"], 5.2)
            watch_on(s2["t"], 2.5)
    steps_run(None, first, data_dir=data)
    home1 = LAST_HOME["path"]
    reps = {r.get("at"): r for r in store_reports()}
    same, other = reps.get("same"), reps.get("other")
    cookies = {at: [e["cookie"] for e in server_log() if e["path"] == f"/store-check?{at}"] for at in ["same", "other"]}
    check("page stores: control: the page that set its cookies sends them",
          any("persist=yes" in c and "session=yes" in c for c in cookies["same"]), cookies)
    check("page stores: control: the page reads back its localStorage and IndexedDB values in the same run",
          same and same.get("ls") == "v-ls" and same.get("idb") == "v-idb", same)
    cache_works = bool(same) and same.get("cache") == "v-cache"
    print(f"     (reported) the Cache API in a page, same run: {same and same.get('cache')!r}")
    check("a cookie set in one page is absent from another page on the same site",
          cookies["other"] != [] and all(c == "" for c in cookies["other"]), cookies)
    check("another page on the same site finds none of its stores",
          other and other.get("ls") == "" and other.get("idb") == "" and other.get("cache") in ("", "unavailable"), other)
    nav = read_nav(data)
    check("page stores: control: the first run saved both rows", nav_shape(nav) == [("e2", ["e1"]), ("e4", ["e3"])], nav)
    # Relaunch, with page e1 now pointing at the check (the file is the
    # browser's own; only e1's address is changed).
    write_rows(data, [("e2", ("e1", "http://localhost:8080/store-check?after-restart", "page"), None),
                      ("e4", ("e3", "http://localhost:8080/store-check?other", "page"), None)])
    reset_server_log()
    def second(st):
        # Watched 3.7 s from the select (54ff932: select at 0.3 s, exit at 4 s).
        s1 = handled(st, "pane", {"type": "select", "row": "e2"})
        if s1 and store_report("after-restart"):
            watch_on(s1["t"], 3.7)
    steps_run(None, second, data_dir=data)
    home2 = LAST_HOME["path"]
    after = {r.get("at"): r for r in store_reports()}.get("after-restart")
    cookie = [e["cookie"] for e in server_log() if e["path"] == "/store-check?after-restart"]
    check("page stores: control: after the relaunch the page loaded and reported", after is not None, store_reports())
    check("a page's cookie is absent after a relaunch", cookie != [] and all(c == "" for c in cookie), cookie)
    check("after a relaunch, the page's localStorage is empty", after and after.get("ls") == "", after)
    check("after a relaunch, the page's IndexedDB is empty", after and after.get("idb") == "", after)
    if cache_works:
        check("after a relaunch, the page's Cache API store is empty", after and after.get("cache") in ("", "unavailable"), after)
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

    def bright(v):
        return v is not None and v >= 200

    def dim(v, than):
        return v is not None and than is not None and v <= 0.75 * than
    before = set(WORK.glob("events-*.log"))

    def shoot(name):
        ART.mkdir(parents=True, exist_ok=True)
        shot = ART / f"dim-{name}.png"
        subprocess.run(["import", "-window", seen["wid"], str(shot)], env={"DISPLAY": DISPLAY, "PATH": "/usr/bin:/bin"},
                       capture_output=True)
        return (region_brightness(shot, LEFT), region_brightness(shot, RIGHT))

    def drive(st):
        # Each screenshot once the browser has logged the focus it shows,
        # then again at each redraw until the halves read as the check
        # expects (the check reads the last one). Row e6 is selected once
        # the pair's shots are taken.
        seen["wid"] = wid = window_id()
        ok = wait_for(before, loaded("e1"), "e1 to load") and wait_for(before, loaded("e3"), "e3 to load")
        if not wid or not ok or not wait_for(before, is_event("focus", page="e1", dimmed="e3"), "e1 focused, e3 dimmed"):
            return
        seen["left-focused"] = shows(lambda: shoot("left-focused"), lambda v: bright(v[0]) and dim(v[1], v[0]),
                                     "the left page bright and the right dimmed")
        t = time.time()
        xdo("mousemove", "--window", wid, *map(str, R_PAIR), "click", "1")
        wait_for(before, is_event("focus", page="e3", dimmed="e1"), "the click to focus e3, e1 dimmed", after=t)
        seen["right-focused"] = shows(lambda: shoot("right-focused"), lambda v: bright(v[1]) and dim(v[0], v[1]),
                                      "the right page bright and the left dimmed")
        if handled(st, "pane", {"type": "select", "row": "e6"}):
            wait_for(before, loaded("e5"), "e5 to load")
            wait_for(before, is_event("focus", page="e5"), "e5 focused")
            seen["single"] = shows(lambda: shoot("single"), lambda v: bright(v[0]) and bright(v[1]),
                                   "the single page bright")
    log = steps_run(None, with_setup([("pane", {"type": "pair", "page": "e3", "row": "e2", "side": "right"}),
                                      ("pane", {"type": "select", "row": "e2"})], drive), data_dir=data, stop_after=True)
    ev = events(log)
    lf, rf, single = seen.get("left-focused"), seen.get("right-focused"), seen.get("single")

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


# How far (px, along x or along y) the pointer moves with the button down
# before a drag has surely begun: past WebKit's largest threshold, 40 px
# along either for a link (WebCore's LinkDragHysteresis; 3 px for text, and
# GTK's is 8).
DRAG_START = 45


def drag_icon(since):
    """The drag's icon among the windows the X server has reported mapped
    since `since` (an index into XCONN.windows): the one whose
    _NET_WM_WINDOW_TYPE says it is a drag-and-drop icon, as GTK marks the
    icon of a drag it starts. None if there is none yet."""
    for _, kind, w in XCONN.windows[since:]:
        if kind == "mapped":
            t = subprocess.run(["xprop", "-id", str(w), "_NET_WM_WINDOW_TYPE"], env=X_ENV,
                               capture_output=True, text=True).stdout
            if "_NET_WM_WINDOW_TYPE_DND" in t:
                return w
    return None


def press_and_begin(x, y, path, start=DRAG_START):
    """Presses button 1 at screen point (x, y) and moves along `path` (a list
    of points); once the pointer is `start` px past the press along x or y
    (DRAG_START, or less for an element WebKit drags sooner than a link; a
    drag shorter than that is never waited for), waits for the drag to
    begin: its source shows the drag's icon, a top-level window the X
    server reports mapped, marked as a drag icon (drag_icon). The rest of
    the path is moved along after that, so the drag sees it (events reach
    the source in order). Returns (the index into XCONN.windows at the
    press, the icon's window), or None if no drag began."""
    XCONN.drain()
    since = len(XCONN.windows)
    xdo("mousemove", str(x), str(y))
    xdo("mousedown", "1")
    icon = None
    for px, py in path:
        xdo("mousemove", str(px), str(py))
        if icon is None and max(abs(px - x), abs(py - y)) > start:
            icon = wait_until(lambda: drag_icon(since), "the drag to begin (its icon shown)", x=True)
            if not icon:
                return None
    return (since, icon) if icon else None


def release_and_end(began):
    """Releases button 1, and, for a drag that began (`began` from
    press_and_begin), waits for it to end: its icon is unmapped or
    destroyed."""
    xdo("mouseup", "1")
    if began is None:
        return False
    since, icon = began

    def ended():
        return any(k in ("unmapped", "destroyed") and w == icon for _, k, w in XCONN.windows[since:])
    return bool(wait_until(ended, "the drag to end (its icon gone)", x=True))


def drag(x1, y1, x2, y2, start=DRAG_START):
    """A real pointer drag on the screen, in 20 steps, as spike T1 made: the
    press, the moves (waiting for the drag to begin, see press_and_begin),
    a last move of one pixel (so the drag sees a motion at its end), and
    the release, waiting for the drag to end. Returns whether it began and
    ended."""
    path = [(x1 + (x2 - x1) * i // 20, y1 + (y2 - y1) * i // 20) for i in range(1, 21)] + [(x2, y2 + 1)]
    return release_and_end(press_and_begin(x1, y1, path, start))


def drag_onto(view, x1, y1, x2, y2, start=DRAG_START):
    """`drag`, onto a view that takes drops from outside it (`view`: "bar"
    or "launcher"), released only once that view has been told of the
    drag's motion over it (drag-over). GTK sends a view a drag's motions
    late under load, from an idle and only once the last was answered
    (gtkdnd.c, gtk_drag_update_idle), and a release drops where the last
    motion sent was (gtk_drag_end): released too soon, the drop lands on
    whatever the path crossed before, such as the page under the bar (B45,
    found in T19 for bar-drops: a native file meant for the address field
    dropped on e3). The path ends inside the view and doesn't leave it once
    in, so the release then drops there. Seen once in a full run (T19): no
    motion reached the bar in 30 s with the pointer held still on it, for
    two of the three page links; whether fresh motions end that is unknown
    (not seen again in 4 runs, each drag reaching the bar within 0.6 s,
    twice after one or two moves). Returns whether it began, reached the
    view and ended."""
    path = [(x1 + (x2 - x1) * i // 20, y1 + (y2 - y1) * i // 20) for i in range(1, 21)] + [(x2, y2 + 1)]
    t0 = time.time()
    began = press_and_begin(x1, y1, path, start)
    over = None
    if began:
        # As `settled` does: while the view hasn't the drag, the pointer
        # moves by a pixel (a fresh motion) after each drawing the X server
        # reports (the drag's icon follows the pointer), until the usual
        # wait ends; a failed wait names how many moves were made.
        end, nudge, moves = time.monotonic() + WAIT, 0, 0
        hit = lambda: next((e for e in events(CURRENT.get("log")) if is_event("drag-over", view=view)(e)
                            and e["t"] >= t0), None)
        while time.monotonic() < end and not (over := hit()):
            nudge = 1 - nudge
            XCONN.drain()
            since = XCONN.drawn_count
            xdo("mousemove", str(x2), str(y2 + 1 + nudge))
            moves += 1
            wait_until(lambda: hit() or XCONN.drawn_in(since, (0, 0, 10000, 10000)), "a drawing after the move",
                       x=True, alive=CURRENT.get("proc"))
        if not over:
            check(f"waited for the drag to reach the {view}", False, f"{moves} one-pixel moves, none reached it")
    return release_and_end(began) and bool(over)


PANE_DRAG_START = 10  # the pane's pills and grips are draggable elements, not links: WebKit drags them past 3 px


# M4 T4 (D97, D118): drops onto pages. No new test-log event or hook: the
# checks read page-load, navigation, entry-opened, launcher-ready,
# launcher-message, ipc-dropped, drag-refused, pane and the saved
# navigator.toml, and the test server's requests. A dropped file comes from
# the drag source's second window (examples/spike_pane_drag.rs,
# `spike-file-source`, Linux): a native GTK drag of the file named by
# SPIKE_FILE, its file:// URI in text/uri-list, as a file manager makes one.
# (The source page's "file" item is a web page's drag of a file:// URI.)
#
# Known on Linux, from this scenario's runs and WebKit's source: WebKitGTK
# gives no page a dropped file. Its DataTransfer::allowsFileAccess is false
# for every drag on GTK and WPE ("File drag access is disabled until
# https://webkit.org/b/271957 is resolved"), so a drop holding file paths
# shows the page only the types text/uri-list and text/html, getData of the
# URI list is empty, and `files` is empty: what the native file's drop onto
# /drop-target reports. So "a native file dropped on a page that takes
# drops reaches it" fails on Linux for the engine's reason, not ours. The
# Human ruled (D143): followed as the engine's, so that check is made on
# macOS only.
DROPPED_TITLE = "T4 dropped file"
NOT_AN_ADDRESS = "Not an address. Type a web address, such as example.com"
SCRIPT_REFUSED = "Refused: a typed address can't run a script"
FROM_PAGE_REFUSED = "Refused: a page's link can't open a file, data or blob address here"
PAGE_LINK_SCHEMES = ["file:", "data:", "blob:"]
# The launcher page's test-hooks drag listener (src/wrapper/mod.md,
# `drag_test_hooks`; M5 T12: the bar's page has it too): at load it sends
# {"type":"test-drag-hook"}, and on any drag event it sees,
# {"type":"test-saw-drag"}; neither is a launcher or a bar message, so each
# is logged as ipc-dropped with its page and its length.
LAUNCHER_HOOK_LEN = len('{"type":"test-drag-hook"}')
SAW_DRAG_LEN = len('{"type":"test-saw-drag"}')
BAR_PAGE = "/index.html"


def bar_never_saw_a_drag(ev, label):
    """M5 T12: the bar takes drops natively, never its page: its drag
    listener said it was there (once, at load), and never saw a drag."""
    hook = [e["detail"]["len"] for e in ev if e["event"] == "ipc-dropped" and e["detail"]["page"] == BAR_PAGE]
    check(f"{label}: control: the bar's page has the test-hooks drag listener (it said so once at load)",
          hook.count(LAUNCHER_HOOK_LEN) == 1, hook)
    check(f"{label}: the bar's page never saw a drag event (the drops are taken natively, out of its sight)",
          SAW_DRAG_LEN not in hook, hook)


def dropped_file():
    """The file the source drags (SPIKE_FILE): a page on disk that reports
    itself to a public server (/report/dropped-file-loaded) once opened, so
    whether it opened is seen from outside. Returns (its path, its size)."""
    f = WORK / "t4-dropped.html"
    f.write_text(f"""<!doctype html><title>{DROPPED_TITLE}</title>
<style>html, body {{ margin: 0; height: 100%; background: #ccf; }}</style>
<script>new Image().src = 'https://other.test:8443/report/dropped-file-loaded';</script>""")
    return f, f.stat().st_size


def many_files():
    """The files the source drags at once (SPIKE_FILES, D143): three pages
    on disk, titled "T4 many 1" to "T4 many 3", each reporting itself to a
    public server (/report/many-N-loaded) once opened. Returns their paths,
    in the order dragged."""
    files = []
    for n in (1, 2, 3):
        f = WORK / f"t4-many-{n}.html"
        f.write_text(f"""<!doctype html><title>T4 many {n}</title>
<style>html, body {{ margin: 0; height: 100%; background: #cfc; }}</style>
<script>new Image().src = 'https://other.test:8443/report/many-{n}-loaded';</script>""")
        files.append(f)
    return files


def scenario_outside_drops():
    """T8, D7, D45, B15: a text, a file URI and a link dragged in from
    another program, and (M4 T4) a file dragged natively, as a file manager
    does, reach no trusted view's page: the address field (then Return,
    which would send what was dropped), a terminal, and the pane.
    The drag source is the T1 spike's source window (a second process), and
    the source is told no drop happened. Each drag is matched to the item
    the source reports it ended, so a moved layout can't swap them.
    M5 T12: the address field now takes a link or text natively (still
    never its page): with e1 focused, the link opens in e1, the text (not
    an address) opens nothing, the file URI, which reaches GTK as text, is
    a URL as text, and (M5 Q10, the Human) the native file opens in e1 as
    its address typed would, the source told it was copied (bar-drops has
    the rest).

    M4 T4 (D97, D118), on the same run:
    - a page that takes drops (/drop-target, e1: it calls preventDefault on
      dragover and drop) gets all four, the native file as a file, by its
      name and size, and stays: no load;
    - (D144) the page that takes drops gets the link dropped again, and a
      click on its own link to that same address still opens it;
    - a page that takes none (/drop-none, e3) is left as it is (D97,
      D144): the text does nothing, and the link's navigation, which
      WebKit asks for, is refused, for exactly that address, so nothing
      commits; a file:// navigation WebKit asks for is refused too, and
      what it does otherwise with a dropped file is reported; then the
      same address typed in the bar still opens there;
      by WebKit's own navigation (no code of ours), and nothing more comes
      of them in a quiet span after the last;
    - a native file dropped on a launcher (New's empty row, our own view, e7 in
      row e8) opens there: e7 loads that file's file:// URL, the file's page
      runs, the pane shows row e8 holding it, and navigator.toml records it.
      The launcher's page sends nothing for it: the path reaches the browser
      through the native drop, never the page's own script.
    - (D143) on further launchers, each New's own, found by its events:
      three files dropped at once, on a launcher whose row was moved to the
      top first: the first opens in the launcher's row, the other two each
      in a new row of its own after it, in order (loads, pane, saved
      file); a link dragged from a page (http://localhost:8080/bright) and
      text that is an address (localhost:8080/red) each open in their
      launcher's row, as typed; a folder opens there as WebKit shows it (a
      content view, and its file:// URL allowed); text that isn't an
      address, a javascript: link and an over-long URL are refused there,
      each with its reason in the bar, and the launcher stays; (D147,
      D148) a file:, a data: and a blob: link dragged from one of our web
      pages (e3, paired beside the launcher, showing /drag-links) onto the
      launcher, the dimmed half of the pair, are refused there with their
      reason, and the launcher stays, until a native file from outside,
      dropped on it last, still dimmed, opens.
    - The launcher's page never sees a drag: in a test-hooks build it holds
      a listener that sends a message no launcher message parses
      (ipc-dropped) on any dragenter, dragover or drop, and another once at
      load, the control that the listener is there.
    Rows from the file: e2 (e1, /drop-target), e4 (e3, /drop-none); New's
    terminal is e5 in e6, the launcher e7 in e8."""
    if not DRAG_SOURCE.exists():
        check("outside drops: control: the drag source (examples/spike_pane_drag) was built", False, DRAG_SOURCE)
        return
    reset_server_log()
    data = WORK / f"drops-{time.time_ns()}"
    write_rows(data, [("e2", ("e1", "http://localhost:8080/drop-target", "page"), None),
                      ("e4", ("e3", "http://localhost:8080/drop-none", "page"), None)])
    dropped, dropped_size = dropped_file()
    dropped_url = "file://" + str(dropped)
    many = many_files()
    many_urls = ["file://" + str(f) for f in many]
    folder = WORK / "t4-folder"
    folder.mkdir(exist_ok=True)
    (folder / "inside.txt").write_text("T4 folder\n")
    folder_url = "file://" + str(folder)
    src_out = WORK / f"drag-source-{time.time_ns()}.log"
    seen = {"drags": []}
    before = set(WORK.glob("events-*.log"))

    def source_says(what):
        return [ln for ln in (src_out.read_text(errors="replace").splitlines() if src_out.exists() else [])
                if ln.startswith("IPC source ") and f'"ev":"{what}"' in ln]

    def drive(st):
        seen["start"] = time.time()
        wid = window_id()
        env = clean_env({"SPIKE_SECONDS": "300", "SPIKE_FILE": str(dropped),
                         "SPIKE_FILES": "\n".join(str(f) for f in many), "SPIKE_FOLDER": str(folder)})
        src = subprocess.Popen(["dbus-run-session", "--", str(DRAG_SOURCE)], env=env, cwd=str(WORK),
                               stdout=open(src_out, "w"), stderr=subprocess.DEVNULL, start_new_session=True)
        try:
            # The source's window on screen and its page's script run.
            sid = wait_until(lambda: xdo("search", "--onlyvisible", "--name", "spike-source").split(),
                             "the drag source's window", x=True, pids=[src.pid])
            sid = sid[0] if sid else None
            fid = wait_until(lambda: xdo("search", "--onlyvisible", "--name", "spike-file-source").split(),
                             "the drag source's file window", x=True, pids=[src.pid])
            fid = fid[0] if fid else None
            if not (wid and sid and fid and wait_until(lambda: source_says("source-loaded"), "the drag source's page")):
                return
            bo, so, fo = window_origin(wid), window_origin(sid), window_origin(fid)
            seen["origins"] = (bo, so, fo)
            if not bo or not so or not fo:
                return
            # The source page's items, each 40 px tall: text, a file URI, a
            # link, an address as text, a link to the test server; and the
            # file window's items: the native file, three files at once, a
            # folder.
            items = {"text": (so[0] + 100, so[1] + 20), "file": (so[0] + 100, so[1] + 60),
                     "link": (so[0] + 60, so[1] + 100), "address": (so[0] + 100, so[1] + 140),
                     "served": (so[0] + 60, so[1] + 180), "js": (so[0] + 100, so[1] + 220),
                     "long": (so[0] + 100, so[1] + 260), "native": (fo[0] + 200, fo[1] + 20),
                     "natives": (fo[0] + 200, fo[1] + 60), "folder": (fo[0] + 200, fo[1] + 100)}

            def to(x, y):
                return (bo[0] + x, bo[1] + y)

            def drags(view, x, y, then=None, kinds=("text", "file", "link", "native")):
                for kind in kinds:
                    at = items[kind]
                    # A click on the source's empty part first clears any
                    # selection a drag left, which the next drag would carry
                    # instead of its item (the source gets it before the
                    # drag's press, in order).
                    xdo("mousemove", str(so[0] + 200), str(so[1] + 300), "click", "1")
                    t0 = time.time()
                    n = len(source_says("source-dragend"))
                    drag(*at, *to(x, y))
                    # The source reports the drag's end with its drop effect.
                    wait_until(lambda: len(source_says("source-dragend")) > n, f"the source to end the {kind} drag")
                    if then:
                        then()
                    seen["drags"].append((view, kind, t0, time.time()))
            # 1. Onto the address field, then Return. (Return reaches the bar
            # after the drop; what it would send is read from the whole run.)
            # M5 T12: a link dropped there opens in the focused row, so the
            # focused row is e2's page, e1 (not a terminal, which the link
            # would replace, D42), and e1 is typed back to /drop-target
            # after, for step 4.
            if not (handled(st, "pane", {"type": "select", "row": "e2"}) and wait_for(before, loaded("e1"), "e1 to load")):
                return
            drags("bar", 300, 22, lambda: (xdo("key", "Return"), seen.update(returned=time.time())))
            screenshot("drops-bar")
            t = seen["bar_back"] = time.time()
            st.send("bar", {"type": "navigate", "input": "localhost:8080/drop-target"})
            if not wait_for(before, lambda e: e["event"] == "page-load" and not e["detail"]["started"]
                            and e["detail"]["entry"] == "e1" and e["detail"]["url"] == "http://localhost:8080/drop-target",
                            "e1 typed back to /drop-target", after=t):
                return
            t = time.time()
            # e5 in e6, shown full width: New, then the Terminal button (D118)
            if not (make_terminal(st, "e5") and wait_for(before, lambda e: e["event"] == "terminal-ready",
                                                         "New's terminal to be ready", after=t)):
                return
            # 2. Onto the terminal (New's and the Terminal button's, D118; shown full width).
            drags("terminal", 300, 600)
            # 3. Onto the open pane.
            t = time.time()
            xdo("mousemove", "--window", wid, "25", "22", "click", "1")
            if wait_for(before, lambda e: e["event"] == "arrange" and e["detail"]["pane"] is True, "the pane to open",
                        after=t):
                drags("pane", 130, 600)
            t = time.time()
            xdo("mousemove", "--window", wid, "25", "22", "click", "1")
            wait_for(before, lambda e: e["event"] == "arrange" and e["detail"]["pane"] is False, "the pane to close",
                     after=t)
            # 4. Onto a web page that takes drops, once the script has
            # selected it and it has loaded; each drop's report reaches the
            # server.
            if handled(st, "pane", {"type": "select", "row": "e2"}) and wait_for(before, loaded("e1"), "e1 to load"):
                drags("page", 300, 600)
                wait_until(lambda: len([q for q in paths() if q.startswith("/report/drop?")]) >= 4,
                           "the page to report the four drops")
                # D144: the link again, the last drop, so a mark of it (if
                # any) is left; then the keyboard (Tab to the page's own
                # link to the same address, Return) must still open it.
                # Back to the page, the link dropped once more, and a
                # click on the page's own link must open it too.
                link = "https://example.invalid/outside"
                drags("page-again", 300, 600, kinds=("link",))
                wait_until(lambda: len([q for q in paths() if q.startswith("/report/drop?")]) >= 5,
                           "the page to report the link dropped again")
                seen["e1_keys"] = time.time()
                xdo("key", "Tab")
                xdo("key", "Return")
                wait_for(before, lambda e: e["event"] == "page-load" and e["detail"]["started"]
                         and e["detail"]["entry"] == "e1" and e["detail"]["url"] == link,
                         "e1 to open its own link, by the keyboard", after=seen["e1_keys"])
                seen["e1_back"] = time.time()
                handled(st, "bar", {"type": "back"})
                wait_for(before, lambda e: e["event"] == "page-load" and not e["detail"]["started"]
                         and e["detail"]["entry"] == "e1" and e["detail"]["url"] == "http://localhost:8080/drop-target",
                         "e1 back at /drop-target", after=seen["e1_back"])
                drags("page-again", 300, 600, kinds=("link",))
                wait_until(lambda: len([q for q in paths() if q.startswith("/report/drop?")]) >= 6,
                           "the page to report the link dropped a third time")
                seen["e1_click"] = time.time()
                xdo("mousemove", *map(str, to(100, 44 + 30)), "click", "1")
                wait_for(before, lambda e: e["event"] == "page-load" and e["detail"]["started"]
                         and e["detail"]["entry"] == "e1" and e["detail"]["url"] == "https://example.invalid/outside",
                         "e1 to open its own link, clicked", after=seen["e1_click"])
            # 5. Onto a web page that takes none (T4, D97, D144), once
            # selected and loaded. The native file's drag waits for the
            # link's navigation to be refused. Watched 5 s from the end of
            # the last drag, so anything after it is seen; then the link's
            # address is typed in the bar, and must open in e3.
            if handled(st, "pane", {"type": "select", "row": "e4"}) and wait_for(before, loaded("e3"), "e3 to load"):
                def e3_finished(url, what, after):
                    return wait_for(before, lambda e: e["event"] == "page-load" and not e["detail"]["started"]
                                    and e["detail"]["entry"] == "e3" and e["detail"]["url"] == url, what, after=after)
                drags("no-zone", 300, 600, kinds=("text", "file"))
                t = time.time()
                drags("no-zone", 300, 600, kinds=("link",))
                wait_for(before, lambda e: e["event"] == "navigation" and e["detail"].get("entry") == "e3"
                         and e["detail"]["url"] == "https://example.invalid/outside", "the dropped link's navigation "
                         "in e3", after=t)
                drags("no-zone", 300, 600, kinds=("native",))
                screenshot("drops-no-zone")
                seen["no_zone_quiet"] = time.time()
                watch_on(seen["no_zone_quiet"], 5.0)
                seen["no_zone_end"] = time.time()
                st.send("bar", {"type": "navigate", "input": "https://example.invalid/outside"})
                e3_finished("https://example.invalid/outside", "the typed link to open in e3", seen["no_zone_end"])
                # 5b. D144: a page whose drop handler, not taking the drop,
                # adds an iframe: the iframe's navigation (to another
                # address) comes between the drop and WebKit's load of the
                # dropped link, and must not let the link through.
                t = time.time()
                st.send("bar", {"type": "navigate", "input": "localhost:8080/drop-frame"})
                if e3_finished("http://localhost:8080/drop-frame", "e3 to show /drop-frame", t):
                    seen["frame_t0"] = time.time()
                    drags("frame-page", 300, 600, kinds=("link",))
                    wait_for(before, lambda e: e["event"] == "navigation" and e["detail"].get("entry") == "e3"
                             and e["detail"]["url"] == "https://example.invalid/outside",
                             "the dropped link's navigation in e3 (/drop-frame)", after=seen["frame_t0"])
                    watch_on(time.time(), 5.0)
                    seen["frame_end"] = time.time()
            # 6. Onto New's launcher (T4, D97, D118): the native file only, once
            # the launcher's page is ready; then its page is waited for.
            t = time.time()
            if handled(st, "bar", {"type": "new"}) and wait_for(before, is_event("launcher-ready", entry="e7"),
                                                                 "New's launcher e7 to be ready", after=t):
                seen["launcher_ready"] = True
                drags("launcher", 300, 600, kinds=("native",))
                seen["launcher_dropped"] = time.time()
                wait_for(before, lambda e: e["event"] == "page-load" and not e["detail"]["started"]
                         and e["detail"]["entry"] == "e7" and e["detail"]["url"] == dropped_url,
                         "the dropped file to load in the launcher's row (e7)", after=t)
                wait_until(lambda: "/report/dropped-file-loaded" in paths(), "the dropped file's page to run")
                screenshot("drops-launcher")

            # 7-10 (T4, D143): onto further launchers, each opened by New and
            # found by its events: (entry, row, when New was sent).
            def launcher(name):
                t = time.time()
                if not handled(st, "bar", {"type": "new"}):
                    return None
                opened = wait_for(before, lambda e: e["event"] == "entry-opened" and e["detail"]["kind"] == "launcher",
                                  f"the {name} launcher to open", after=t)
                entry = opened and opened["detail"]["entry"]
                if not (entry and wait_for(before, is_event("launcher-ready", entry=entry),
                                           f"the {name} launcher ({entry}) to be ready", after=t)):
                    return None
                pane = wait_for(before, lambda e: e["event"] == "pane" and any(
                    (r.get("left") or {}).get("id") == entry for r in e["detail"]["rows"]),
                    f"the pane state to hold the {name} launcher's row", after=t)
                row = pane and next(r["id"] for r in pane["detail"]["rows"] if r["left"]["id"] == entry)
                if not row:
                    return None
                seen.setdefault("launchers", {})[name] = (entry, row, t)
                return entry, row

            def finished(entry, url, what):
                return wait_for(before, lambda e: e["event"] == "page-load" and not e["detail"]["started"]
                                and e["detail"]["entry"] == entry and e["detail"]["url"] == url, what)

            # 7. Three files at once, on a launcher moved to the top first,
            # so "after it" isn't the end of the list.
            got = launcher("many")
            if got and handled(st, "pane", {"type": "move", "row": got[1], "to": 0}):
                drags("launcher-many", 300, 600, kinds=("natives",))
                finished(got[0], many_urls[0], "the first of the three files to load in the launcher's row")
                wait_until(lambda: "/report/many-1-loaded" in paths(), "file 1 of the three to run")
                screenshot("drops-launcher-many")
                # The other two rows aren't shown, so they have no view yet
                # (a row's page opens when it is shown): each is selected in
                # turn, and must load its file.
                pane = wait_for(before, lambda e: e["event"] == "pane" and len(e["detail"]["rows"]) == 7,
                                "the pane state to hold seven rows after the three files", after=t)
                for k in (1, 2):
                    r = pane and pane["detail"]["rows"][k]
                    if r and handled(st, "pane", {"type": "select", "row": r["id"]}):
                        finished(r["left"]["id"], many_urls[k], f"file {k + 1} to load in its row, once selected")
                        wait_until(lambda: f"/report/many-{k + 1}-loaded" in paths(), f"file {k + 1} to run")
                        seen.setdefault("many_rows", []).append((r["id"], r["left"]["id"]))
            # 8. A link dragged from a page.
            got = launcher("link")
            if got:
                drags("launcher-link", 300, 600, kinds=("served",))
                finished(got[0], "http://localhost:8080/bright", "the dropped link to load in the launcher's row")
            # 9. Text that is an address.
            got = launcher("address")
            if got:
                drags("launcher-address", 300, 600, kinds=("address",))
                finished(got[0], "http://localhost:8080/red", "the dropped address to load in the launcher's row")
            # 10. A folder.
            got = launcher("folder")
            if got:
                drags("launcher-folder", 300, 600, kinds=("folder",))
                wait_for(before, lambda e: e["event"] == "navigation" and e["detail"].get("entry") == got[0]
                         and e["detail"]["url"].startswith(folder_url), "the dropped folder's navigation")
                screenshot("drops-launcher-folder")
            # 11. Drops the launcher refuses, each saying why (M5 T9, D141):
            # text that isn't an address (the text, and the over-long URL)
            # behind the bar's notice icon, the launcher left as it was
            # (round 2, Q40's provisional default (b): a page's text never
            # reaches the field or our page); the javascript: link, an
            # address the policy refuses, with its error page in the
            # launcher's place, which the bar's Back leaves for the next drop.
            got = launcher("refused")
            if got:
                for kind, notice in (("text", NOT_AN_ADDRESS), ("js", SCRIPT_REFUSED), ("long", NOT_AN_ADDRESS)):
                    t = time.time()
                    drags("launcher-refused", 300, 600, kinds=(kind,))
                    if kind != "js":
                        wait_for(before, lambda e: e["event"] == "address" and e["detail"]["notice"] == notice,
                                 f"the bar's notice icon for the refused {kind} drop", after=t)
                    elif wait_for(before, lambda e: e["event"] == "error-page" and e["detail"]["entry"] == got[0]
                                  and e["detail"]["reason"].startswith(notice),
                                  f"the error page for the refused {kind} drop", after=t):
                        t = time.time()
                        handled(st, "bar", {"type": "back"})
                        wait_for(before, is_event("error-page-gone", entry=got[0]),
                                 f"Back to leave the {kind} drop's error page", after=t)
            # 12. D147, D148: links dragged from one of our own web pages.
            # e3 is paired on the right of a new launcher's row, then shows
            # /drag-links; each of its links (at its bottom left) is dragged
            # onto the launcher (the left half, near its bottom left), then
            # the native file from outside. Both points are clear of the
            # drag source's windows, which overlap the window's middle. A
            # drag from e3 focuses e3 as it starts, so the launcher is the
            # dimmed half of the pair when each drop lands (D148: the
            # dimming lets drops through). Each refusal's error page shows in
            # the launcher's place (M5 T9, D141), and is left before the
            # next drag: a click on it (at the drop's point) focuses the
            # launcher, and the bar's Back leaves it; a click on e3's empty
            # top right then focuses e3 again, as the drags do, so the
            # launcher is the dimmed half for the native file.
            got = launcher("from-page")
            if got and handled(st, "pane", {"type": "pair", "page": "e3", "row": got[1], "side": "right"}):
                arranged = wait_for(before, lambda e: e["event"] == "arrange" and e["detail"]["shown"] == [got[0], "e3"]
                                    and e["detail"]["right"], "e3 and the launcher side by side",
                                    after=seen["launchers"]["from-page"][2])
                t = time.time()
                st.send("bar", {"type": "navigate", "input": "localhost:8080/drag-links"})
                if arranged and wait_for(before, lambda e: e["event"] == "page-load" and not e["detail"]["started"]
                                         and e["detail"]["entry"] == "e3"
                                         and e["detail"]["url"] == "http://localhost:8080/drag-links",
                                         "e3 to show /drag-links", after=t):
                    lx, ly, lw, lh = arranged["detail"]["left"]
                    rx, ry, rw, rh = arranged["detail"]["right"]
                    dx, dy = lx + 80, ly + lh - 80
                    screenshot("drops-from-page")
                    for n, scheme in enumerate(PAGE_LINK_SCHEMES):
                        t = time.time()
                        ok = drag(*to(rx + 100, ry + rh - 150 + 60 * n), *to(dx, dy))
                        seen.setdefault("from_page", []).append((scheme, ok, t))
                        if wait_for(before, lambda e: e["event"] == "error-page" and e["detail"]["entry"] == got[0]
                                    and e["detail"]["reason"] == FROM_PAGE_REFUSED,
                                    f"the error page for the {scheme} link dragged from a page", after=t):
                            t2 = time.time()
                            xdo("mousemove", *map(str, to(dx, dy)), "click", "1")
                            if wait_for(before, lambda e: e["event"] == "arrange" and e["detail"]["focus"] == got[0],
                                        "the click on the error page to focus the launcher's side", after=t2):
                                t2 = time.time()
                                handled(st, "bar", {"type": "back"})
                                wait_for(before, is_event("error-page-gone", entry=got[0]),
                                         f"Back to leave the {scheme} link's error page", after=t2)
                            t2 = time.time()
                            xdo("mousemove", *map(str, to(rx + rw - 40, ry + 40)), "click", "1")
                            wait_for(before, lambda e: e["event"] == "arrange" and e["detail"]["focus"] == "e3",
                                     "a click on e3 to focus it again", after=t2)
                    seen["from_page_native"] = time.time()
                    seen["from_page_dimmed"] = [e["detail"]["dimmed"] for e in events(latest_log(before))
                                                if e["event"] == "arrange"][-1:]
                    drags("launcher-from-page", dx, dy, kinds=("native",))
                    finished(got[0], dropped_url, "the native file to open in the dimmed launcher beside the page")
            seen["launchers_end"] = time.time()
            # Nothing may reach the bar from the drops: watched 37 s from the
            # last Return on the address field (54ff932: at least 37 s of
            # the drive's sleeps and drags came after it).
            if "returned" in seen:
                watch_on(seen["returned"], 37.0)
            seen["end"] = round(time.time() - seen["start"], 1)
        finally:
            if src.poll() is None:
                os.killpg(src.pid, 15)
                if wait_proc(src, "the drag source, after SIGTERM", 10) is None:
                    os.killpg(src.pid, 9)
                    wait_proc(src, "the drag source, after SIGKILL", 10)
    # The selects come once the pane's drags are over; the run is stopped
    # (a quit, which saves) once the launcher's drop is done.
    log = steps_run(None, drive, data_dir=data, stop_after=True, extra={"UB_TEST_SHELL": BASH})
    ev = events(log)
    ends = []
    for line in src_out.read_text(errors="replace").splitlines() if src_out.exists() else []:
        if line.startswith("IPC source "):
            try:
                m = json.loads(line[len("IPC source "):])
            except json.JSONDecodeError:
                continue
            if m.get("ev") == "source-dragend":
                ends.append((m.get("id"), m.get("dropEffect")))
    link_out = "https://example.invalid/outside"
    names = [(v, k) for v, k, _, _ in seen["drags"]]
    effects = dict(zip(names, [e for _, e in ends])) if len(ends) == len(names) else {}
    item_ids = {"text": "s-text", "file": "s-file", "link": "s-link", "native": "s-native-file",
                "natives": "s-native-files", "folder": "s-native-folder", "address": "s-address",
                "served": "s-served-link", "js": "s-js", "long": "s-long"}
    refused = [(e["detail"].get("view"), e["t"]) for e in ev if e["event"] == "drag-refused"]
    from urllib.parse import parse_qs, urlsplit
    drops = [{k: v[0] for k, v in parse_qs(urlsplit(e["path"]).query, keep_blank_values=True).items()}
             for e in server_log() if e["path"].startswith("/report/drop?")]
    # Controls: every drag was made, the source saw each one end with the
    # item it was meant to drag, and the three dragged onto the page that
    # takes drops reached it: the text with its text, the file and the link
    # as a URI list (WebKit doesn't give the page their text/plain).
    want = [(v, k) for v in ["bar", "terminal", "pane", "page"] for k in ["text", "file", "link", "native"]] \
        + [("no-zone", k) for k in ["text", "file", "link", "native"]] \
        + [("launcher", "native"), ("launcher-many", "natives"), ("launcher-link", "served"),
           ("launcher-address", "address"), ("launcher-folder", "folder"), ("launcher-refused", "text"),
           ("launcher-refused", "js"), ("launcher-refused", "long"), ("launcher-from-page", "native")]
    want.insert(want.index(("no-zone", "text")), ("page-again", "link"))
    want.insert(want.index(("no-zone", "text")), ("page-again", "link"))
    want.insert(want.index(("no-zone", "native")) + 1, ("frame-page", "link"))
    check("outside drops: control: all twenty-nine drags were made (text, a file URI, a link and a native file onto "
          "each trusted view, onto a page with a drop zone, then the link again, and one without; the native file, "
          "three files, a link, an address, a folder, and three to refuse onto launchers)",
          names == want, seen)
    check("outside drops: control: the source saw each drag end, of the item meant (text, file URI, link, native file)",
          [i for i, _ in ends] == [item_ids[k] for _, k in names], (ends, names))
    check("outside drops: control: the text, the file URI and the link dragged onto a web page reached it",
          len(drops) == 6 and drops[0].get("text") == "outside-text"
          and all("text/uri-list" in d.get("types", "").split(",") for d in drops[1:3]), drops)
    # The claim (T8, D7, D45): our own views refuse.
    # (The address typed on purpose after the drops on /drop-none is left out.)
    bar_msgs = [e["detail"]["message"] for e in ev if e["event"] == "chrome-message"
                and e["t"] < seen.get("no_zone_end", float("inf"))]
    check("nothing dropped on the address field reaches the bar (Return sends none of the text, file or link)",
          not any(x in m for m in bar_msgs for x in ["outside-text", "/etc/hostname", str(dropped), "example.invalid"]),
          bar_msgs)
    # M5 T12: the bar takes a link or text dropped on the address field
    # (bar-drops checks it), and (M5 Q10, the Human) a file dropped there
    # too, which opens as its address typed would. The file URI (s-file)
    # reaches GTK from the source's WebKit page as text only, so it is a
    # URL as text.
    for view, kind, t0, t1 in seen["drags"]:
        if view == "bar":
            if kind == "native":
                check("M5 Q10: the source is told the native file was copied on the bar, which takes a file",
                      effects.get(("bar", "native")) == "copy", effects)
            continue
        if view not in ("terminal", "pane"):
            continue
        kind = {"native": "native file"}.get(kind, kind)
        check(f"the {view} refuses the outside {kind} drag (drag-refused logged during it)",
              any(v == view and t0 <= t <= t1 for v, t in refused), refused)
        check(f"the source is told no drop of the {kind} happened on the {view} (dropEffect none, B15)",
              effects.get((view, {"native file": "native"}.get(kind, kind))) == "none", effects)
    window = {v + "/" + k: (t0, t1) for v, k, t0, t1 in seen["drags"]}
    # M5 T12, in step 1: the link dropped on the address field goes to the
    # focused row, e1; the text, which isn't an address, opens nothing; the
    # file URI, as text, may open as typed, but is cut short by the next
    # drag; and (M5 Q10) the native file, dropped last, opens in e1. Since
    # the native file now opens, it can cut the link's load short too, so
    # the link is checked here as asked for in e1 (its navigation allowed
    # there), not as committed. Whether a commit is marked the user's isn't
    # checked here either: the file URI's cut-short load, failing, clears
    # the mark (ViewNavigator::cancel) on Linux. bar-drops checks both,
    # with one drop at a time.
    b0, b1 = window.get("bar/text", (None,))[0], seen.get("bar_back")
    in_bar = [e for e in ev if b0 is not None and b1 is not None and b0 <= e["t"] < b1]
    e1_bar = [(e["detail"].get("entry"), e["detail"].get("url")) for e in in_bar
              if e["event"] == "page-load" and e["detail"]["started"]]
    e1_asked = [(e["detail"].get("entry"), e["detail"].get("url")) for e in in_bar
                if e["event"] == "navigation" and e["detail"].get("decision") == "Allow"]
    check("M5 T12: of the four dropped on the address field, the link goes to the focused row (e1, its navigation "
          "allowed there) and the native file opens there (committed); nothing else commits but the file URI "
          "dropped as text and the link", ("e1", link_out) in e1_asked and ("e1", dropped_url) in e1_bar
          and set(e1_bar) <= {("e1", link_out), ("e1", "file:///etc/hostname"), ("e1", dropped_url)},
          [(e["event"], e["detail"]) for e in in_bar if e["event"] in ("page-load", "navigation", "address", "chrome-message")])
    text_in = [e["detail"] for e in ev if e["event"] in ("address", "error-page")
               and "outside-text" in str(e["detail"].get("url", "")) + str(e["detail"].get("address", ""))]
    check("M5 T9 round 2: text dropped on the address field that isn't an address never reaches the field or an "
          "error page (it goes behind the notice icon)", b0 is not None and text_in == []
          and any(e["event"] == "address" and e["detail"]["notice"] == NOT_AN_ADDRESS and b1 is not None and b0 <= e["t"] < b1 for e in ev),
          text_in)
    nat_bar = [e["detail"] for e in ev if e["event"] == "page-load" and e["detail"]["started"] and b0 is not None
               and b1 is not None and b0 <= e["t"] < b1 and e["detail"].get("url") == dropped_url]
    check("M5 Q10: the native file dropped on the address field opens in the focused row (e1) as its address typed "
          "would (user)", len(nat_bar) == 1 and nat_bar[0].get("entry") == "e1" and nat_bar[0].get("user") is True,
          nat_bar)

    # T4 (D97): a page with a drop zone gets the file as a file, and stays.
    # macOS only (D143): WebKitGTK gives no page a dropped file (see the
    # note above DROPPED_TITLE), which is the engine's, followed. On Linux
    # what the page saw is reported instead.
    file_drop = drops[3] if len(drops) == 6 else {}
    if sys.platform == "darwin":
        check("T4: a native file dropped on a page that takes drops reaches it as a file, by its name and size",
              file_drop.get("files") == f"{dropped.name}:{dropped_size}", (file_drop, f"{dropped.name}:{dropped_size}"))
    else:
        print("     (skipped on Linux: WebKitGTK withholds dropped files from pages, D143, webkit.org/b/271957) "
              f"T4: a native file dropped on a page that takes drops reaches it as a file; the page saw {file_drop}")
    page_t0 = window.get("page/text", (None,))[0]
    e1_click = seen.get("e1_click")
    e1_keys, e1_back = seen.get("e1_keys"), seen.get("e1_back")
    e1_after = [e["detail"] for e in ev if page_t0 is not None and e1_keys is not None and page_t0 <= e["t"] < e1_keys
                and e["event"] in ("page-load", "navigation") and e["detail"].get("entry") == "e1"]
    check("T4: the page that takes drops stays: no load or navigation of e1 from its first drop to the keys",
          page_t0 is not None and e1_keys is not None and e1_after == [], e1_after)
    check("T4: the page that takes drops gets the link dropped again (D144: its drop isn't stopped)",
          len(drops) == 6 and all("text/uri-list" in d.get("types", "").split(",") for d in drops[4:]), drops)
    link = "https://example.invalid/outside"
    e1_keyed = [e["detail"] for e in ev if e1_keys is not None and e1_back is not None and e1_keys <= e["t"] < e1_back
                and e["detail"].get("entry") == "e1" and e["event"] in ("page-load", "navigation")]
    check("T4: after the link was dropped on the page that takes drops, Tab and Return on its own link to the same "
          "address still open it (a key press ends the mark, as a click does)",
          {"entry": "e1", "url": link, "decision": "Allow"} in e1_keyed
          and any(d.get("started") is True and d.get("url") == link for d in e1_keyed), e1_keyed)
    e1_clicked = [e["detail"] for e in ev if e1_click is not None and e["t"] >= e1_click
                  and e["detail"].get("entry") == "e1" and e["event"] in ("page-load", "navigation")]
    check("T4: after the link was dropped on the page that takes drops, a click on its own link to the same address "
          "still opens it (allowed, and committed in e1)",
          {"entry": "e1", "url": link, "decision": "Allow"} in e1_clicked
          and any(d.get("started") is True and d.get("url") == link for d in e1_clicked), e1_clicked)

    # T4 (D97, D144): a page without a drop zone is left as it is. A drop's
    # navigation can come after the next drag has begun, so the windows
    # run from the first drop to the end of the quiet span.
    nz_t0 = window.get("no-zone/text", (None,))[0]
    nz_file = window.get("no-zone/file", (None,))[0]
    nz_end = seen.get("no_zone_end")
    if nz_t0 is None or nz_file is None or nz_end is None:
        check("T4: control: the four drags onto the page that takes no drops were made", False, seen)
    else:
        def e3(a, b=None):
            return [e for e in ev if e["detail"].get("entry") == "e3" and e["t"] >= a and (b is None or e["t"] < b)]
        navs = [e["detail"] for e in e3(nz_t0, nz_end) if e["event"] == "navigation"]
        allowed = [n["url"] for n in navs if n.get("decision") == "Allow"]
        nz_refused = [n["url"] for n in navs if n.get("decision") != "Allow"]
        committed = [e["detail"]["url"] for e in e3(nz_t0, nz_end) if e["event"] == "page-load" and e["detail"]["started"]]
        check("T4: text dropped on a page that takes no drops leaves it as it is (no navigation of e3 before the "
              "next drag)", not [e for e in e3(nz_t0, nz_file) if e["event"] == "navigation"],
              [e["detail"] for e in e3(nz_t0, nz_file) if e["event"] == "navigation"])
        check("T4: a link dropped on a page that takes no drops leaves it as it is: no navigation of e3 allowed and "
              "nothing committed, from the first drop to the end of the quiet span", allowed == [] and committed == [],
              (allowed, committed))
        check("T4: the dropped link's navigation, which WebKit asks for, is refused, once, for exactly that address",
              nz_refused.count(link) == 1, nz_refused)
        files = [dropped_url, "file:///etc/hostname"]
        check("T4: nothing but the dropped addresses is refused in e3 (the link's, and a dropped file's if WebKit "
              "asks to open it)", set(nz_refused) <= {link, *files}, nz_refused)
        print(f"     (reported, not checked) on the page that takes no drops, WebKit asked to open the dropped files: "
              f"{[u for u in files if u in nz_refused]} (each refused); navigations: {navs}")
        typed_t = nz_end
        typed = [e["detail"] for e in e3(typed_t) if e["event"] in ("page-load", "navigation")]
        check("T4: the same address typed in the bar afterwards still opens in e3 (allowed, and committed)",
              {"entry": "e3", "url": link, "decision": "Allow"} in typed
              and any(d.get("started") is True and d.get("url") == link for d in typed), typed)
    print(f"     (reported, not checked) the source's dropEffect on the page without a drop zone: "
          f"{[(k, effects.get(('no-zone', k))) for k in item_ids]}")
    f0, f1 = seen.get("frame_t0"), seen.get("frame_end")
    fnav = [(e["event"], e["detail"]) for e in ev if f0 is not None and f1 is not None and f0 <= e["t"] < f1
            and e["detail"].get("entry") == "e3" and e["event"] in ("navigation", "page-load")]
    frame = "http://localhost:8080/bright"
    link_i = next((i for i, (k, d) in enumerate(fnav) if k == "navigation" and d["url"] == link), None)
    frame_i = next((i for i, (k, d) in enumerate(fnav) if k == "navigation" and d["url"] == frame), None)
    check("T4: control: on /drop-frame the iframe's navigation (allowed) came before the dropped link's",
          frame_i is not None and link_i is not None and frame_i < link_i
          and fnav[frame_i][1].get("decision") == "Allow", fnav)
    check("T4: an iframe navigating to another address between the drop and WebKit's load doesn't let the dropped "
          "link through: its navigation is refused (Refuse(Dropped)) and nothing of it commits",
          link_i is not None and fnav[link_i][1].get("decision") == "Refuse(Dropped)"
          and not any(k == "page-load" and d.get("started") and d.get("url") == link for k, d in fnav), fnav)
    check("T4: the page that takes no drops was asked for once (no reload)",
          paths().count("/drop-none") == 1, paths().count("/drop-none"))

    # T4 (D97, D118): a file dropped on the launcher opens there.
    check("T4: control: New's launcher e7 was ready before the file was dropped on it",
          seen.get("launcher_ready") is True, seen)
    l0, l1 = window.get("launcher/native", (None, None))
    e7_loads = [e["detail"]["url"] for e in ev if l0 is not None and e["t"] >= l0 and e["event"] == "page-load"
                and not e["detail"]["started"] and e["detail"]["entry"] == "e7"]
    check("T4: a file dropped on the launcher opens there: e7, the launcher's page, loads that file's file:// URL",
          e7_loads == [dropped_url], (e7_loads, dropped_url))
    check("T4: the dropped file's page ran (it reported itself to the server)",
          "/report/dropped-file-loaded" in paths(), paths())
    views = [e["detail"]["kind"] for e in ev if l0 is not None and e["t"] >= l0 and e["event"] == "entry-opened"
             and e["detail"]["entry"] == "e7"]
    check("T4: the launcher's row now holds a web page: a content view built for e7 after the drop",
          views == ["page"], views)
    # The pane before the next launcher's New (D143's, below).
    pane = last_pane(ev, l0, seen.get("launchers", {}).get("many", (None, None, None))[2]) if l0 is not None else None
    rows = [(r.get("id"), (r.get("left") or {}).get("id"), (r.get("left") or {}).get("title"), r.get("right"))
            for r in (pane or {}).get("rows", [])]
    check(f"T4: the pane shows row e8 holding the dropped file's page, e7, by its title ({DROPPED_TITLE!r}), alone",
          ("e8", "e7", DROPPED_TITLE, None) in rows and len(rows) == 4, rows)
    lmsgs = [e["detail"] for e in ev if l0 is not None and l0 <= e["t"] <= (l1 or l0)
             and e["event"] in ("launcher-message", "ipc-dropped")]
    check("T4: the launcher's page sends nothing for the drop (the path comes through the native drop, not its script)",
          l0 is not None and lmsgs == [], lmsgs)
    saved = (data / "navigator.toml").read_text() if (data / "navigator.toml").exists() else ""
    try:
        import tomllib
        saved_rows = tomllib.loads(saved).get("row", [])
    except Exception as e:  # noqa: BLE001  (a damaged file is a failed check, below)
        saved_rows = [str(e)]
    saved_e8 = [r.get("left") for r in saved_rows if isinstance(r, dict) and r.get("id") == "e8"]
    check("T4: navigator.toml records the launcher's row as the dropped file's page (e7, its file:// URL, a page)",
          len(saved_e8) == 1 and isinstance(saved_e8[0], dict) and saved_e8[0].get("id") == "e7"
          and saved_e8[0].get("url") == dropped_url and saved_e8[0].get("kind") == "page", saved_e8 or saved_rows)
    # T4 (D143): more drops on launchers.
    launchers = seen.get("launchers", {})
    order = ["many", "link", "address", "folder", "refused", "from-page"]
    starts = {n: launchers[n][2] for n in order if n in launchers}

    def until(name):
        later = [starts[n] for n in order[order.index(name) + 1:] if n in starts]
        return later[0] if later else seen.get("launchers_end")

    def loads_of(entry, a, b):
        return [e["detail"]["url"] for e in ev if e["event"] == "page-load" and not e["detail"]["started"]
                and e["detail"]["entry"] == entry and e["t"] >= a and (b is None or e["t"] < b)]

    def opened_as(entry, a):
        return [e["detail"]["kind"] for e in ev if e["event"] == "entry-opened" and e["detail"]["entry"] == entry
                and e["t"] >= a]

    saved_by_row = {r.get("id"): r for r in saved_rows if isinstance(r, dict)}
    for name in order:
        check(f"T4: control: the {name} launcher was opened and ready, and its drag made", name in launchers
              and any(v == f"launcher-{name}" for v, _, _, _ in seen["drags"]), (launchers, seen["drags"]))
    if "many" in launchers:
        entry, row, a = launchers["many"]
        b = until("many")
        check("T4: three files dropped at once: the first opens in the launcher's row (its entry loads that file)",
              loads_of(entry, a, b) == [many_urls[0]], (loads_of(entry, a, b), many_urls[0]))
        check("T4: three files dropped at once: the launcher's row now holds a web page (a content view after the drop)",
              opened_as(entry, a) == ["launcher", "page"], opened_as(entry, a))
        for n in (1, 2, 3):
            check(f"T4: three files dropped at once: file {n}'s page ran", f"/report/many-{n}-loaded" in paths(),
                  paths())
        others = seen.get("many_rows", [])
        for k, (orow, oentry) in enumerate(others, 1):
            check(f"T4: three files dropped at once: file {k + 1}'s row, once selected, loads that file",
                  loads_of(oentry, a, b) == [many_urls[k]], (orow, oentry, loads_of(oentry, a, b)))
        check("T4: control: both other rows were selected", len(others) == 2, others)
        pane = last_pane(ev, a, b)
        prow = [(r.get("id"), (r.get("left") or {}).get("title"), r.get("right")) for r in (pane or {}).get("rows", [])]
        check("T4: three files dropped at once: the pane shows the launcher's row first (it was moved there), holding "
              "file 1, then a new row of its own for file 2, then one for file 3, each alone; seven rows in all",
              len(prow) == 7 and prow[0] == (row, "T4 many 1", None) and prow[1][1:] == ("T4 many 2", None)
              and prow[2][1:] == ("T4 many 3", None) and len({r[0] for r in prow}) == 7, prow)
        firsts = [r.get("left") or {} for r in saved_rows[:3] if isinstance(r, dict)]
        check("T4: three files dropped at once: navigator.toml records the three rows at the top, in order, each a "
              "single web page of its file's file:// URL, the first the launcher's row and entry",
              len(firsts) == 3 and [p.get("url") for p in firsts] == many_urls
              and all(p.get("kind") == "page" for p in firsts) and saved_rows[0].get("id") == row
              and firsts[0].get("id") == entry and all("right" not in r for r in saved_rows[:3]),
              saved_rows[:3])
    for name, url in (("link", "http://localhost:8080/bright"), ("address", "http://localhost:8080/red")):
        if name not in launchers:
            continue
        entry, row, a = launchers[name]
        what = {"link": "a link dragged from a page", "address": "text that is an address"}[name]
        check(f"T4: {what}, dropped on a launcher, opens there: its entry loads {url}",
              loads_of(entry, a, until(name)) == [url], loads_of(entry, a, until(name)))
        check(f"T4: {what}, dropped on a launcher: its row now holds a web page (a content view after the drop)",
              opened_as(entry, a) == ["launcher", "page"], opened_as(entry, a))
        saved = (saved_by_row.get(row) or {}).get("left") or {}
        check(f"T4: {what}, dropped on a launcher: navigator.toml records its row as that page",
              saved.get("id") == entry and saved.get("url") == url and saved.get("kind") == "page", saved)
    if "folder" in launchers:
        entry, row, a = launchers["folder"]
        navs = [e["detail"] for e in ev if e["event"] == "navigation" and e["detail"].get("entry") == entry
                and e["t"] >= a]
        check("T4: a folder dropped on a launcher opens there: its row now holds a web page (a content view)",
              opened_as(entry, a) == ["launcher", "page"], opened_as(entry, a))
        check("T4: a folder dropped on a launcher opens there: the navigation to its file:// URL is allowed",
              any(n["url"].startswith(folder_url) and n.get("decision") == "Allow" for n in navs), navs)
        print(f"     (reported, not checked) the folder's loads: {loads_of(entry, a, None)}; saved: "
              f"{(saved_by_row.get(row) or {}).get('left')}")
    if "refused" in launchers:
        entry, row, a = launchers["refused"]
        b = until("refused")
        pages = [e["detail"] for e in ev if e["event"] == "error-page" and e["t"] >= a and (b is None or e["t"] < b)]
        notices = [e["detail"] for e in ev if e["event"] == "address" and e["t"] >= a
                   and (b is None or e["t"] < b) and e["detail"]["notice"]]
        check("T4, M5 T9 round 2: of the drops the launcher refuses, the text that isn't an address and the over-long "
              "URL each go behind the bar's notice icon, in order, the field holding no dropped text (the launcher's "
              "empty field)", [(d["notice"], d["url"]) for d in notices] == [(NOT_AN_ADDRESS, ""), (NOT_AN_ADDRESS, "")],
              notices)
        check("M5 T9: the javascript: link, which the policy refuses, shows the error page in the launcher's place, "
              "saying why", [(p["entry"], p["reason"], p["address"].split(":")[0]) for p in pages]
              == [(entry, SCRIPT_REFUSED, "javascript")], pages)
        held = [e["detail"] for e in ev if e["event"] == "address" and e["t"] >= a and (b is None or e["t"] < b)
                and e["detail"].get("refused")]
        check("M5 T9: while it shows, the field holds the javascript: link's address, with no notice",
              bool(held) and {d["url"] for d in held} == {p["address"] for p in pages}
              and not any(d["notice"] for d in held), held)
        js = [e["detail"] for e in ev if e["event"] == "navigation" and e["t"] >= a and (b is None or e["t"] < b)
              and e["detail"].get("user") is True]
        check("T4: the javascript: link dropped on the launcher is refused by the policy as typed (Refuse(Script))",
              len(js) == 1 and js[0]["url"].startswith("javascript:") and js[0]["decision"] == "Refuse(Script)", js)
        check("T4: the launcher that refused them stays a launcher (no content view built for it)",
              opened_as(entry, a) == ["launcher"], opened_as(entry, a))
        saved = (saved_by_row.get(row) or {}).get("left") or {}
        check("T4: navigator.toml still records it as a launcher (its own kind, no address; UB-P1)",
              saved.get("id") == entry and saved.get("url") == "" and saved.get("kind") == "launcher", saved)
    if "from-page" in launchers:
        entry, row, a = launchers["from-page"]
        fp = seen.get("from_page", [])
        n0 = seen.get("from_page_native")
        check("T4: control: the file:, data: and blob: links were each dragged from e3 onto the launcher (each "
              "drag began and ended)", [(u, ok) for u, ok, _ in fp] == [(u, True) for u in PAGE_LINK_SCHEMES], fp)
        refusals = [e["detail"] for e in ev if e["event"] == "navigation" and e["detail"].get("user") is True
                    and e["t"] >= a and (n0 is None or e["t"] < n0)]
        check("T4: a file:, a data: and a blob: link dragged from one of our web pages onto the launcher (the dimmed "
              "half of the pair, D148) are each refused, in order (D147, Refuse(FromPage))",
              [r.get("url", "").split(":")[0] + ":" for r in refusals] == PAGE_LINK_SCHEMES
              and all(r.get("decision") == "Refuse(FromPage)" for r in refusals), refusals)
        pages = [e["detail"] for e in ev if e["event"] == "error-page" and e["t"] >= a and (n0 is None or e["t"] < n0)]
        check("T4, M5 T9: the error page says why, in the launcher's place, for each of the three, holding the link's "
              "address", [(p["entry"], p["reason"], p["address"].split(":")[0] + ":") for p in pages]
              == [(entry, FROM_PAGE_REFUSED, s) for s in PAGE_LINK_SCHEMES], pages)
        held = [e["detail"] for e in ev if e["event"] == "address" and e["t"] >= a and (n0 is None or e["t"] < n0)
                and e["detail"].get("refused")]
        check("M5 T9: while each shows (the launcher focused), the field holds the link's address, with no notice",
              bool(held) and {d["url"] for d in held} <= {p["address"] for p in pages}
              and not any(d["notice"] for d in held), held)
        before_native = [e["detail"]["kind"] for e in ev if e["event"] == "entry-opened" and e["detail"]["entry"] == entry
                         and e["t"] >= a and (n0 is None or e["t"] < n0)]
        check("T4: the launcher stays a launcher while the page's links are refused", before_native == ["launcher"],
              before_native)
        check("T4: control: the launcher was the dimmed half when the native file was dropped on it",
              seen.get("from_page_dimmed") == [entry], seen.get("from_page_dimmed"))
        check("T4: a native file from outside the browser, dropped on the dimmed launcher, opens there (D148; D147 "
              "leaves it as it was)", n0 is not None and loads_of(entry, n0, None) == [dropped_url]
              and opened_as(entry, a) == ["launcher", "page"], (loads_of(entry, n0, None) if n0 else None,
                                                                 opened_as(entry, a)))
    # M5 T7 (M4's mutation gap at linux.md's `drag_finish`): a drop a
    # launcher takes is reported to the program it came from as taken
    # (GTK's drag-finish with success), as for any drop a program accepts:
    # the source sees it end with the copy it offered (dropEffect copy).
    # Telling it the drop failed would show "none", as for the drops our
    # trusted views refuse (above). Each drop here opened a page in the
    # launcher's row (checked above). Only the drags from the native
    # source (the file, the files, the folder) tell the two apart: with
    # the drop reported failed (M4's mutant, applied by hand, M5 T7), they
    # ended "none", while the two dragged from the source's web page (the
    # link, the address) still ended "copy", as WebKit reports its own
    # drag's end. Those two are kept as what a page sees.
    for view, kind in [("launcher", "native"), ("launcher-many", "natives"), ("launcher-link", "served"),
                       ("launcher-address", "address"), ("launcher-folder", "folder"),
                       ("launcher-from-page", "native")]:
        check(f"T7: the source is told the {kind} drop the {view} took succeeded (dropEffect copy)",
              effects.get((view, kind)) == "copy", effects)
    print(f"     (reported, not checked) the source's dropEffect for the drops the launcher refused after reading "
          f"them (text, js, long): {[e for (v, _), e in effects.items() if v == 'launcher-refused']}")
    # The launcher's page never sees a drag (test-hooks listener, above).
    hook = [e["detail"]["len"] for e in ev if e["event"] == "ipc-dropped" and e["detail"]["page"] == "/launcher.html"]
    n_launchers = len([e for e in ev if e["event"] == "entry-opened" and e["detail"]["kind"] == "launcher"])
    check("T4: control: every launcher's page has the test-hooks drag listener (it said so once at load)",
          n_launchers > 0 and hook.count(LAUNCHER_HOOK_LEN) == n_launchers, (hook, n_launchers))
    check("T4: no launcher's page ever saw a drag event (no other message from it was dropped)",
          [h for h in hook if h != LAUNCHER_HOOK_LEN] == [], hook)
    bar_never_saw_a_drag(ev, "outside drops")
    print(f"     (reported, not checked) the source's dropEffect: on the page with a drop zone "
          f"{[effects.get(('page', k)) for k in item_ids]}, on the launcher {effects.get(('launcher', 'native'))}; "
          f"drag-refused by the launcher during its drop: "
          f"{[t for v, t in refused if v == 'launcher' and l0 is not None and l0 <= t <= (l1 or l0)] != []}; "
          f"the drive ended {seen.get('end')} s after it began")


def scenario_drag_out():
    """M4 T6, D99: dragging out of a page follows the engine, with no code
    of ours. Text the page has selected, a link and an image are each
    dragged by a real pointer drag from a page in the browser onto another
    program, examples/drop_receiver.rs: plain GTK, taking drops only from
    other programs. The receiver prints what each drop carried; the page
    reports each drag's start and end, with the drop effect WebKit gives it.
    Each drag's drop and end are matched to it, so one item's failure fails
    only that item's checks.
    Each drag is released only once the receiver has answered its last
    motion. Controls: the receiver is ready (READY printed, its window
    shown), and the drop point is in its window and outside the browser's; each drag began and ended (its icon shown, then gone),
    and started on the item meant."""
    if not DROP_RECEIVER.exists():
        check("drag out: control: the drop receiver (examples/drop_receiver) was built", False, DROP_RECEIVER)
        return
    reset_server_log()
    out = WORK / f"drop-receiver-{time.time_ns()}.log"
    seen = {"drags": {}}

    def lines():
        return out.read_text(errors="replace").splitlines() if out.exists() else []

    def drops():
        return [json.loads(ln[len("DROP "):]) for ln in lines() if ln.startswith("DROP ")]

    def geometry(w):
        m = re.search(r"Position: (-?\d+),(-?\d+).*?Geometry: (\d+)x(\d+)", xdo("getwindowgeometry", w), re.S)
        return tuple(int(v) for v in m.groups()) if m else None

    def drive():
        wid = window_id()
        if not wid or not wait_server(lambda p: p == "/report/dragout-ready", "the drag-out page's image") \
                or not logged(loaded("e1"), "the drag-out page to load"):
            return
        rec = subprocess.Popen(["dbus-run-session", "--", str(DROP_RECEIVER)], env=clean_env({"RECEIVER_SECONDS": "60"}),
                               cwd=str(WORK), stdout=open(out, "w"), stderr=subprocess.DEVNULL, start_new_session=True)
        try:
            ready = wait_until(lambda: "READY" in lines(), "the drop receiver's READY", pids=[rec.pid])
            rid = ready and wait_until(lambda: xdo("search", "--onlyvisible", "--name", "^drop-receiver$").split(),
                                       "the drop receiver's window", x=True, pids=[rec.pid])
            bg, rg = geometry(wid), rid and geometry(rid[0])
            seen["geometry"] = (bg, rg)
            if not bg or not rg:
                return
            target = (rg[0] + rg[2] // 2, rg[1] + rg[3] // 2)
            # The drop point, as the X server places the two windows: in
            # the receiver's and outside the browser's, so with no window
            # manager stacking them a drop can't land in the browser.
            def inside(g):
                return g[0] <= target[0] < g[0] + g[2] and g[1] <= target[1] < g[1] + g[3]
            seen["placed"] = {"in-receiver": inside(rg), "outside-browser": not inside(bg)}
            # The page's items (page coordinates, below the 44 px bar; the
            # pane is closed), each pressed inside it.
            items = {"t": (60, 60), "l": (60, 190), "i": (80, 340)}
            for item, (x, y) in items.items():
                t0 = time.time()
                n = len(drops())
                # drag(), but released only once the receiver has answered
                # one of the drag's motions over it (its MOTION line, printed
                # after its answer is flushed, examples/drop_receiver.rs). A
                # release sent sooner can reach the source before any answer,
                # and the drag ends as refused. Not the last motion: GTK's
                # source sends no new position while it waits for an answer
                # and doesn't send it once answered, so the last moves may
                # never reach the receiver (seen: an answer at x 28, then
                # nothing for 30 s); the drop goes to the receiver all the same.
                x1, y1 = bg[0] + x, bg[1] + 44 + y
                path = [(x1 + (target[0] - x1) * k // 20, y1 + (target[1] - y1) * k // 20) for k in range(1, 21)]
                m = len(lines())
                began = press_and_begin(x1, y1, path + [(target[0], target[1] + 1)])
                answered = began and wait_until(lambda: any(ln.startswith("MOTION ") for ln in lines()[m:]),
                                                f"the receiver to answer the {item} drag")
                ok = release_and_end(began) and bool(answered)
                got = ok and wait_until(lambda: len(drops()) > n, f"the receiver to report the drop of {item}")
                end = ok and wait_server(lambda p: p.startswith("/report/dragout-end"), f"the page's end of {item}",
                                         after=t0)
                seen["drags"][item] = {"began-and-ended": bool(ok), "drops": drops()[n:] if got else [],
                                       "end": end and end["path"]}
            screenshot("drag-out")
        finally:
            if rec.poll() is None:
                os.killpg(rec.pid, 15)
                if wait_proc(rec, "the drop receiver, after SIGTERM", 10) is None:
                    os.killpg(rec.pid, 9)
                    wait_proc(rec, "the drop receiver, after SIGKILL", 10)
    run_browser("https://public.test:8443/drag-out", during=drive, stop_after=True)
    from urllib.parse import parse_qs, urlsplit
    starts = [q.get("id") for _, q in reports("dragout-start")]
    d = seen["drags"]

    def one(item):
        """The single drop the receiver reported during this item's drag."""
        got = d.get(item, {}).get("drops", [])
        return got[0] if len(got) == 1 else {}

    def end(item):
        """The page's end of this item's drag: (its id, its drop effect)."""
        p = d.get(item, {}).get("end")
        q = {k: v[0] for k, v in parse_qs(urlsplit(p).query).items()} if p else {}
        return q.get("id"), q.get("effect")
    check("drag out: control: the receiver was ready, and the drop point is in its window and outside the "
          "browser's", seen.get("placed") == {"in-receiver": True, "outside-browser": True}, seen.get("geometry"))
    check("drag out: control: the page saw each drag start, on the item meant (the text, the link, the image)",
          starts == ["t", "l", "i"], starts)
    for item, what in [("t", "text"), ("l", "link"), ("i", "image")]:
        check(f"drag out: control: the {what} drag began and ended, and the receiver reported one drop during it",
              d.get(item, {}).get("began-and-ended") is True and len(d.get(item, {}).get("drops", [])) == 1, d.get(item))
        check(f"drag out: the page is told the {what} drop happened (its own end, a drop effect other than none)",
              end(item)[0] == item and end(item)[1] not in (None, "none"), end(item))
    t, l, i = one("t"), one("l"), one("i")
    check("drag out: selected text dragged from a page reaches another program as that text",
          t.get("target") in ("UTF8_STRING", "text/plain;charset=utf-8", "text/plain")
          and t.get("text") == "dragged-out-text", t)
    check("drag out: a link dragged from a page reaches another program as its address (a URI list)",
          l.get("target") == "text/uri-list"
          and "https://example.invalid/dragged-out-link" in l.get("text", "").split(), l)
    check("drag out: the page's image dragged from it reaches another program as a PNG, 120x120 as served",
          i.get("target") == "image/png" and i.get("png") is True and (i.get("width"), i.get("height")) == (120, 120), i)
    print(f"     (reported, not checked) the targets each drag offered: "
          f"{[one(k).get('offered') for k in 'tli']}")


# The bar's buttons, centred at y 22: menu, Back, Forward, then Reload (Stop
# while a page loads), each 34 px wide, 4 px apart, from x 8.
BAR_BUTTONS = {"back": (63, 22), "forward": (101, 22), "reload": (139, 22), "stop": (139, 22)}
BB_TWO = "http://localhost:8080/bb-two"


def scenario_bar_buttons():
    """M1 (T9 of M1), M3 T9: the bar's Stop, pressed by a real click while
    the slow page (2 s) loads after bb-two: the browser keeps running, and
    the address field still shows bb-two, the page showing when the slow
    load was stopped, and never, even briefly, the stopped page (D8).
    Back, Forward and Reload by real clicks are checked by focused-history
    and ui."""
    reset_server_log()
    seen = {"t_action": None}
    before = set(WORK.glob("events-*.log"))

    def drive(st):
        # bb-one, then (once loaded) bb-two, then (once loaded) the slow page.
        # The click once the bar has been told the slow page is loading (its
        # button is then Stop): the bar's page has its state before the click
        # reaches it, as the browser sends the state before it handles the
        # click. The run ends once the stopped load is over (the bar is sent
        # a state no longer loading).
        wid = window_id()
        if not (wid and bar_ready()):
            return
        for page in ["bb-one", "bb-two"]:
            t = time.time()
            if not (handled(st, "bar", {"type": "navigate", "input": f"localhost:8080/{page}"})
                    and finished(f"http://localhost:8080/{page}", after=t)):
                return
        st.send("bar", {"type": "navigate", "input": "localhost:8080/slow"})
        msg = wait_for(before, lambda e: e["event"] == "chrome-message" and "/slow" in e["detail"]["message"],
                       "the slow page to be typed")
        if msg and wait_for(before, lambda e: e["event"] == "address" and e["detail"]["loading"] is True,
                            "the bar to show the slow page loading", after=msg["t"]):
            seen["t_action"] = time.time()
            xdo("mousemove", "--window", wid, *map(str, BAR_BUTTONS["stop"]), "click", "1")
            xdo("mousemove", "--window", wid, "600", "500")  # off the button, so a hover doesn't linger
            stop = wait_for(before, lambda e: e["event"] == "chrome-message" and e["detail"]["message"] == "Stop",
                            "the bar's Stop", after=seen["t_action"])
            if stop:
                wait_for(before, lambda e: e["event"] == "address" and e["detail"]["loading"] is False,
                         "the stopped load to be over", after=stop["t"])
            # The stopped page must never commit or show: watched past when
            # /slow answers (2 s after it is asked for), to 5.5 s after it
            # was typed (54ff932: typed at 5.5 s, exit at 11 s).
            watch_on(msg["t"], 5.5)
    ev = events(steps_run(None, drive))
    t_msg = next((e["t"] for e in ev if e["event"] == "chrome-message" and e["detail"]["message"] == "Stop"), None)
    after = [e for e in ev if t_msg is not None and e["t"] >= t_msg]
    addr_after = [e["detail"]["url"] for e in after if e["event"] == "address"]
    committed = [e["detail"]["url"] for e in after if e["event"] == "page-load" and e["detail"]["started"]]
    label = "stop (real click)"
    check(f"{label}: control: the button was clicked once the slow load began", seen["t_action"] is not None)
    check(f"{label}: control: the bar's stop message reached the browser", t_msg is not None,
          [e["detail"]["message"] for e in ev if e["event"] == "chrome-message"])
    check(f"{label}: the browser doesn't crash (it runs to its exit, the harness's exit step)",
          any(e["event"] == "exit" for e in ev),
          [e["event"] for e in ev][-5:])
    check(f"{label}: the stopped page never commits", not any(u.endswith("/slow") for u in committed), committed)
    check(f"{label}: the address never shows the stopped page", not any(u.endswith("/slow") for u in addr_after), addr_after)
    check(f"{label}: the address field shows bb-two afterwards", t_msg is not None and last_address(ev) == BB_TWO,
          (last_address(ev), addr_after[-3:]))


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
    """Watches a shell's PID file and the process it names, in a thread, so
    a scenario can ask whether the shell was alive at a given time: its
    state is recorded when the kernel reports the PID file written, and
    again when its pidfd reports the process ended. `states` holds (time,
    state letter or None)."""

    def __init__(self, pidfile):
        import threading
        self.pidfile, self.pid, self.states = pidfile, None, []
        self.stop_r, self.stop_w = os.pipe()
        self.files = waiting.Files(pidfile.parent)
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def run(self):
        class Stop:  # the pipe `done` writes to
            def fileno(s):
                return self.stop_r

            def drain(s):
                return False
        stop = Stop()

        def pid_written():
            if select_ready(self.stop_r):
                return "stop"
            text = self.pidfile.read_text().strip() if self.pidfile.exists() else ""
            return int(text) if text else None
        got = waiting.wait(pid_written, 3600, [self.files, stop])
        if not isinstance(got, int):
            return
        self.pid = got
        self.states.append((time.time(), proc_state(got)))
        with waiting.Exit(got) as end:
            waiting.wait(lambda: end.ended() or select_ready(self.stop_r), 3600, [end, stop])
            if end.ended():
                self.states.append((time.time(), proc_state(got)))

    def at(self, t):
        """Whether the shell was alive at time t: True, False, or None (not
        yet seen)."""
        before = [s for tt, s in self.states if t is not None and tt <= t]
        if not before:
            return None
        return before[-1] is not None and before[-1] != "Z"

    def ended(self):
        """Waits for the shell's process to end (the PID file written first)."""
        pid = self.pid or shell_pid(self.pidfile)
        return pid and wait_until(lambda: proc_state(pid) in (None, "Z"), "the shell to end", pids=[pid])

    def done(self):
        os.write(self.stop_w, b"x")
        self.thread.join(timeout=WAIT)
        self.files.close()
        os.close(self.stop_r)
        os.close(self.stop_w)
        if self.pid and proc_state(self.pid) not in (None, "Z"):
            os.kill(self.pid, 9)  # leave no stray process if the browser didn't end it


def select_ready(fd):
    """Whether the file descriptor `fd` has something to read now (a check,
    not a wait)."""
    import select
    return bool(select.select([fd], [], [], 0)[0])


T9_LEFT, T9_RIGHT = "http://localhost:8080/t9-left", "http://localhost:8080/t9-right"
T9_TYPED_R, T9_TYPED_L = "http://localhost:8080/t9-typed-right", "http://localhost:8080/t9-typed-left"


def focused_page_run(kind):
    """One run of a pair, e1 (a web page, left) | e3 (a web page, or a
    terminal, right), selected. The focus goes to e3, by a real click on
    it; an address is typed; then the focus goes back to e1 (a click), and
    another address is typed. Returns what was observed."""
    reset_server_log()
    data = WORK / f"t9-{kind}-{time.time_ns()}"
    pidfile, fifo = WORK / f"t9-pid-{time.time_ns()}", end_fifo()  # nothing ends it but its terminal
    right = ("e3", T9_RIGHT, "page") if kind == "web" else ("e3", "", "terminal")
    write_rows(data, [("e2", ("e1", T9_LEFT, "page"), None), ("e4", right, None)])
    steps = [("pane", {"type": "pair", "page": "e3", "row": "e2", "side": "right"}), ("pane", {"type": "select", "row": "e2"})]
    seen = {}
    before = set(WORK.glob("events-*.log"))
    watch = ProcWatch(pidfile) if kind == "terminal" else None

    def drive():
        # Each step once the browser has logged the one before: the pair
        # shown, each click's focus, each typed address's load. Over the
        # terminal, the typed address must end its shell, which is waited
        # for, so the quit at the end can't be what ended it.
        wid = window_id()
        right_ready = (lambda: wait_for(before, loaded("e3"), "e3 to load")) if kind == "web" else \
            (lambda: wait_for(before, is_event("terminal-ready", entry="e3"), "the terminal e3 to be ready"))
        ok = wait_for(before, loaded("e1"), "e1 to load") and right_ready() and bar_ready() \
            and wait_for(before, lambda e: e["event"] == "arrange" and e["detail"]["shown"] == ["e1", "e3"],
                         "the pair e1 | e3 shown")
        seen["ready"] = bool(ok)
        if not wid or not ok:
            return
        t = time.time()
        xdo("mousemove", "--window", wid, *map(str, R_PAIR), "click", "1")
        wait_for(before, is_event("focus", page="e3"), "the click to focus e3", after=t)
        screenshot(f"t9-{kind}-right-focused")
        msg = type_and_wait(wid, T9_TYPED_R.split("//")[1])
        if watch and watch.ended():
            seen["shell_ended"] = time.time()  # seen before the left click, the next step
        # Nothing may load in the left page: the left click no sooner than
        # 2.5 s from the Return (54ff932: 2.5 s), counted from the bar's
        # message, which the Return sends.
        watch_on(msg["t"] if msg else time.time(), 2.5)
        t = time.time()
        xdo("mousemove", "--window", wid, *map(str, L_PAIR), "click", "1")
        wait_for(before, is_event("focus", page="e1"), "the click to focus e1", after=t)
        msg = type_and_wait(wid, T9_TYPED_L.split("//")[1])
        # Nothing may load in the right page: watched 2 s from the Return
        # (54ff932: 2 s, then the end), counted from the bar's message.
        watch_on(msg["t"] if msg else time.time(), 2.0)
        screenshot(f"t9-{kind}-end")
    try:
        log = steps_run(None, with_setup(steps, drive, takes_steps=False), data_dir=data, stop_after=True,
                        extra={"UB_TEST_SHELL": shell_end(pidfile, fifo)})
    finally:
        if watch:
            watch.done()
    ev = events(log)
    t_right = first_time(ev, lambda e: e["event"] == "view-clicked" and e["detail"]["page"] == "e3")
    t_typed_r = first_time(ev, is_bar_msg("t9-typed-right"))
    t_left = first_time(ev, lambda e: e["event"] == "view-clicked" and e["detail"]["page"] == "e1", t_typed_r)
    t_typed_l = first_time(ev, is_bar_msg("t9-typed-left"))
    seen.update({"ev": ev, "data": data, "watch": watch, "t_right": t_right, "t_typed_r": t_typed_r,
                 "t_left": t_left, "t_typed_l": t_typed_l})
    return seen


def scenario_focused_page():
    """T9, D38, D42: the bar follows the focused page of a pair. After the
    focus moves to the right page (a real click on it), the
    address field shows that page's address; a typed address navigates it
    and not the left page; over a terminal, its shell ends and a web page
    takes its place. Then the same for the left page, which is the control
    that the other side can be navigated (so "left untouched" can't pass
    because the left page can't be navigated at all). In a pair of two web
    pages and in a pair of a web page and a terminal."""
    for kind in ["web", "terminal"]:
        label = f"focused page ({kind} pair, real clicks)"
        r = focused_page_run(kind)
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
            # The drive waits for the shell's end (its pidfd) before the left
            # click, so the end is placed by events, not by a span: after the
            # typed address (the control above) and before the left click,
            # the run's next step, long before the quit (B23: a fixed 1.5 s
            # from the address failed under load).
            ended = r.get("shell_ended")
            check(f"{label}: typing over the terminal ends its shell (D42), before the next step (the left click)",
                  ok and ended is not None and t_typed_r < ended < t_left,
                  (ended, [s for t, s in w.states if t >= t_typed_r][:3]))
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


def focused_history_run():
    """A pair e1 | e3 where both pages have two pages of history (e1: a1
    then a2; e3: b1 then b2), focused on e3. Then Back, Forward and Reload
    are pressed (real clicks on the bar's buttons); then the focus moves to
    e1 (a real click) and Back is pressed again. Returns the events."""
    reset_server_log()
    data = WORK / f"t9-history-{time.time_ns()}"
    write_rows(data, [("e2", ("e1", H_A1, "page"), None), ("e4", ("e3", H_B1, "page"), None)])
    before = set(WORK.glob("events-*.log"))
    seen = {}

    def histories(st):
        # Each step once the page the one before loads has finished: e3 gets
        # b1 then b2, e1 a1 then a2; then the pair (focus on e3).
        for row, first, second in [("e4", H_B1, H_B2), ("e2", H_A1, H_A2)]:
            # Selecting the row starts its page's first load (its view is
            # built then), so that load finishes after the select.
            sel = handled(st, "pane", {"type": "select", "row": row})
            if not (sel and finished(first, after=sel["t"])):
                return False
            t = time.time()
            if not (handled(st, "bar", {"type": "navigate", "input": second.split("//")[1]}) and finished(second, after=t)):
                return False
        return handled(st, "pane", {"type": "pair", "page": "e3", "row": "e2", "side": "right"})

    def drive(st):
        if not histories(st):
            return
        # Each press once the one before has loaded its page; the first once
        # the pair is shown and the bar has been sent e3's state (its
        # buttons enabled as e3's history allows: the bar's page has that
        # state before the click reaches it).
        wid = window_id()
        if not wid:
            return
        pair = wait_for(before, is_pane_msg("Pair"), "the pair") and wait_for(before, loaded("e1"), "e1 to load")
        hit = pair and wait_for(before, lambda e: e["event"] == "address" and e["detail"]["url"] == H_B2,
                                "the bar to show e3's page", after=pair["t"])
        seen["ready"] = bool(hit)
        if not hit:
            return

        last = {"t": hit["t"]}

        def press(button, name, url, shown):
            # Once the bar has run its state for `shown`, sent since the step before.
            bar_shows(shown, after=last["t"])
            t = last["t"] = time.time()
            xdo("mousemove", "--window", wid, *map(str, BAR_BUTTONS[button]), "click", "1")
            xdo("mousemove", "--window", wid, "600", "500")
            if wait_for(before, is_event("chrome-message", message=name), f"the bar's {name}", after=t):
                wait_for(before, lambda e: e["event"] == "page-load" and not e["detail"]["started"]
                         and e["detail"]["url"] == url, f"{url} to load after {name}", after=t)
            # Nothing may load in the other page: watched 2 s from the press
            # (54ff932: 2 s between presses, and to the left click).
            watch_on(t, 2.0)
        press("back", "Back", H_B1, H_B2)
        press("forward", "Forward", H_B2, H_B1)
        press("reload", "Reload", H_B2, H_B2)
        t = last["t"] = time.time()
        xdo("mousemove", "--window", wid, *map(str, L_PAIR), "click", "1")
        wait_for(before, is_event("focus", page="e1"), "the click to focus e1", after=t)
        watch_on(t, 1.5)  # 54ff932: 1.5 s from the left click to the last Back
        press("back", "Back", H_A1, H_A2)  # then 2 s, over 54ff932's 1.8 s to the end
    st = Steps()
    log = run_browser(None, during=lambda: drive(st), stop_after=True, steps=st, data_dir=data)
    return events(log), seen


def scenario_focused_history():
    """T9, D38: Back, Forward and Reload act on the focused page of a pair
    only. Each press is checked against what each page committed and what
    the server was asked for between it and the next press. Control: Back
    pressed with the left page focused acts on it, so the left page could
    have gone back all along."""
    label = "focused history (real clicks)"
    ev, seen = focused_history_run()
    presses = [(e["detail"]["message"], e["t"]) for e in ev if e["event"] == "chrome-message"
               and e["detail"]["message"] in ("Back", "Forward", "Reload")]
    names = [n for n, _ in presses]
    check(f"{label}: control: Back, Forward, Reload, then Back reached the browser", names == [
        "Back", "Forward", "Reload", "Back"], names)
    if names != ["Back", "Forward", "Reload", "Back"]:
        return
    t_pair = first_time(ev, is_pane_msg("Pair"))
    (_, t_back), (_, t_fwd), (_, t_rel), (_, t_back2) = presses
    t_left = first_time(ev, lambda e: e["event"] == "view-clicked" and e["detail"]["page"] == "e1", t_rel)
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


PANE_AT = (0, 44)  # the pane's view in the window: at the left, below the bar (ui::arrange)


def pane_items(ev, label):
    """The answer to the step ["pane-rects", label]: {ub: (rect,
    visible)}, or None if none was logged."""
    for e in ev:
        if e["event"] == "pane-rects" and e["detail"]["label"] == label:
            items = e["detail"]["items"]
            return {i.get("ub"): (i.get("rect"), i.get("visible")) for i in (items if isinstance(items, list) else [])
                    if isinstance(i, dict)}
    return None


def pane_point(store, origin, label, ub, fx=0.5, fy=0.5):
    """The screen point at (fx, fy) of element `ub` in the answer `label`
    kept in `store`, with the window at `origin`; None if unknown."""
    item = (store.get(label) or {}).get(ub)
    r = item[0] if item else None
    if not (isinstance(r, list) and len(r) == 4 and origin):
        return None
    return (origin[0] + PANE_AT[0] + int(r[0] + r[2] * fx), origin[1] + PANE_AT[1] + int(r[1] + r[3] * fy))


def shown_in_pane(items, ub):
    return bool(items) and ub in items and items[ub][1] is True


def marker_at(items, row, below):
    """Whether the pane's answer `items` shows its drop marker as the line at
    the lower edge of `row` (`below`) or at its upper edge."""
    r = items or {}
    box = (r.get(f"row {row}") or (None,))[0]
    mark = r.get("div#marker")
    return bool(box and mark and mark[1] and mark[0][1] == (box[1] + box[3] if below else box[1]) - 1)


def settled(rects, label, p, ok, since, redrawn):
    """Waits for the pane to have handled a drag at the pointer's place `p`:
    asks the pane (`rects(label)`) until `ok(answer)`. WebKit and GTK may
    not have handled the pointer's last moves (B45, found in T19): GTK's
    drag source sends the destination a motion only from an idle, and only
    once the destination has answered the one before (gtkdnd.c,
    gtk_drag_update_idle), and a release drops at the last motion sent,
    throwing away any still pending (gtk_drag_end); and WebKitGTK's drop
    target ignores motions while it fetches the drag's data, then enters
    the drag at (0, 0) (DropTargetGtk3.cpp; gtkdnd.c gives a position only
    with a drop). So while the answer isn't right, the pointer moves by a
    pixel within the same half row (a fresh motion), and the pane is asked
    again once `redrawn(since())` says the screen has been drawn since the
    move (`since` is taken just before it). Returns whether the answer was
    seen right; the usual wait's length ends the asking."""
    end, nudge = time.monotonic() + WAIT, 0
    while time.monotonic() < end:
        if ok(rects(label)):
            return True
        nudge = 1 - nudge
        mark = since()
        xdo("mousemove", str(p[0]), str(p[1] + nudge))
        if not redrawn(mark):
            return False
    return False


def pane_shape(detail):
    """A `pane` event's rows as [(row id, left id, right id or None)]."""
    return [(r.get("id"), (r.get("left") or {}).get("id"), (r.get("right") or {}).get("id"))
            for r in detail.get("rows", [])]


def last_pane(ev, a, b=None):
    """The last `pane` event's detail logged in [a, b), or None."""
    hits = [e["detail"] for e in ev if e["event"] == "pane" and a is not None and e["t"] >= a
            and (b is None or e["t"] < b)]
    return hits[-1] if hits else None


def scenario_pane_ui():
    """T10, D40, D41, D45: the pane's interface, used with the real mouse.
    Four single rows (e2: e1, e4: e3, e6: e5, e8: e7), e2 selected, the
    pane open. The scenario asks the pane where its elements are (the
    `pane-rects` hook) and then, with xdotool: reads the close buttons
    with the pointer off the pane (VP-P1: every close button is shown, the
    Human's rule that buttons never appear or disappear), hovers a pill
    (they stay shown), moves off it again (still shown), drags pill e5 onto the right of row e2 (pair, right)
    and pill e7 onto the left of row e4 (pair, left), clicks e4's unpair
    button, hovers and clicks e3's close button, drags e4's grip above e2
    (move), clicks New, and clicks row e2 (select). Each action must send
    its validated message (`pane-message`, logged only once ui.md's IPC section accepted
    it), and the `pane` state that follows must show it done. M5 T13: New
    is the bar's (D131), so it is clicked there, and sends the bar's New
    (`chrome-message`) and no pane message; the pane has no New. Screenshots
    go to $UB_ARTIFACTS as t10-*.png. Outside drops stay refused: see the
    outside-drops scenario."""
    reset_server_log()
    data = WORK / f"t10-{time.time_ns()}"
    write_rows(data, [("e2", ("e1", "http://localhost:8080/t10-a", "page"), None),
                      ("e4", ("e3", "http://localhost:8080/t10-b", "page"), None),
                      ("e6", ("e5", "http://localhost:8080/t10-c", "page"), None),
                      ("e8", ("e7", "http://localhost:8080/t10-d", "page"), None)])
    seen = {"acts": [], "rects": {}}
    PANE_AREA = (PANE_AT[0], PANE_AT[1], 260, 756)  # on the screen (ui::PANE_WIDTH; the window is at 0, 0)

    def drive(st):
        # Each step follows what it needs: an answer to the pane's last
        # question (pane-rects), the pane's redrawing after a hover (the
        # row's hover background shows or goes), or, after an action, its
        # message (pane-message) and the pane's state that follows (pane).
        wid = window_id()
        if not wid or not logged(lambda e: e["event"] == "pane-message" and e["detail"]["message"] == "Ready",
                                 "the pane to be ready"):
            return
        xdo("mousemove", "--window", wid, "700", "600")  # off the pane
        bo = window_origin(wid)

        def rects(label):
            t = st.send("pane-rects", label)
            hit = logged(lambda e: e["event"] == "pane-rects" and e["detail"]["label"] == label,
                         f"the pane's answer {label}", after=t)
            seen["rects"][label] = pane_items([hit], label) if hit else None
            return seen["rects"][label]

        def at(label, ub, fx=0.5, fy=0.5):
            return pane_point(seen["rects"], bo, label, ub, fx, fy)

        def hover(where, label, ub, shown):
            # The pane's answer `label` once the pane has redrawn after the
            # mouse moved `where`: asked again after each later redrawing
            # until `ub` is `shown` (or hidden), since a redrawing of the
            # pane's last change may come first. If it never is, the pane
            # stops redrawing and the wait fails, naming it.
            XCONN.drain()
            since = XCONN.drawn_count
            xdo("mousemove", *where)
            while drawn_after(PANE_AREA, f"the pane redrawn for {label}", since):
                since = XCONN.drawn_count
                got = rects(label)
                if got is None or shown_in_pane(got, ub) == shown:
                    return

        def done(name, t):
            msg = logged(lambda e: e["event"] == "pane-message", f"the pane's message for {name}", after=t)
            return msg and logged(lambda e: e["event"] == "pane", f"the pane's state after {name}", after=msg["t"])

        # Each action "sends nothing else" until the next one: the next
        # comes no sooner than these spans from it, 54ff932's (its actions
        # followed the answers at 6.5, 11, 15.5, 18.5, 20, 24.5 and 26 s,
        # and the run ended at 29.5 s).
        SPANS = {"pair-right": 4.5, "pair-left": 4.5, "unpair": 3.0, "close": 1.5, "move": 4.5, "new": 1.5,
                 "select": 3.5}

        def click(p, name):
            if p:
                t = time.time()
                seen["acts"].append((name, t))
                xdo("mousemove", *map(str, p), "click", "1")
                done(name, t)
                watch_on(t, SPANS[name])

        def drag_from(src, dst, name):
            if src and dst:
                t = time.time()
                seen["acts"].append((name, t))
                drag(*src, *dst, start=PANE_DRAG_START)
                done(name, t)
                watch_on(t, SPANS[name])

        if not rects("start"):
            return
        screenshot("t10-start")
        p = at("start", "pill e5")
        if p:
            hover(list(map(str, p)), "hover-e5", "close e5", True)
        screenshot("t10-hover")
        # Off the pill again: the close button must still show (VP-P1). A
        # pane that hides it again redraws without it, and the wait for it
        # shown runs out (the pane stops redrawing), failing below.
        hover(["--window", wid, "700", "600"], "no-hover", "close e5", True)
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
            hover(list(map(str, p)), "hover-e3", "close e3", True)
        click(at("hover-e3", "close e3"), "close")
        rects("move")
        drag_from(at("move", "grip e4"), at("move", "row e2", 0.5, 0.2), "move")
        # M5 T13: New is on the bar, clicked where the bar says it is.
        t_new, _ = click_bar_new(st, wid, "pane ui new")
        if t_new:
            seen["acts"].append(("new", t_new))
            msg = logged(lambda e: e["event"] == "chrome-message" and e["detail"]["message"] == "New",
                         "the bar's New", after=t_new)
            if msg:
                logged(lambda e: e["event"] == "pane", "the pane's state after new", after=msg["t"])
            watch_on(t_new, SPANS["new"])
        rects("select")
        click(at("select", "pill e1", 0.25), "select")
        rects("final")
        screenshot("t10-final")

    log = steps_run(None, with_setup([("bar", {"type": "toggle-pane"}), ("pane", {"type": "select", "row": "e2"})], drive),
                    data_dir=data, extra={"UB_TEST_SHELL": BASH})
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
    check("pane ui: the pane has no New button (M5 T13: New is the bar's)",
          bool(start) and "button#new" not in start, (start or {}).get("button#new"))
    check("pane ui: a single row has no unpair button",
          bool(start) and not any(u.startswith("unpair ") for u in start), sorted(u for u in start or {} if "unpair" in u))
    # The close buttons are always shown (VP-P1; the Human's rule: buttons
    # never appear or disappear). `visible` is checkVisibility with
    # opacityProperty, so a button at opacity 0 reads as hidden.
    closes = [f"close {p}" for p in ("e1", "e3", "e5", "e7")]
    check("pane ui: with the pointer off the pane, every row's close button shows (VP-P1)",
          bool(start) and all(shown_in_pane(start, u) for u in closes), {u: (start or {}).get(u) for u in closes})
    check("pane ui: hovering e5's pill, every close button still shows, e5's and the others'",
          bool(hover) and all(shown_in_pane(hover, u) for u in closes), {u: (hover or {}).get(u) for u in closes})
    check("pane ui: after the pointer leaves e5's pill, every close button still shows",
          bool(nohover) and all(shown_in_pane(nohover, u) for u in closes), {u: (nohover or {}).get(u) for u in closes})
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
        # New is the bar's (M5 T13): its message is the bar's, and the pane sends none.
        source = "chrome-message" if name == "new" else "pane-message"
        got = [e["detail"]["message"] for e in ev if e["event"] == source and a is not None
               and e["t"] >= a and (b is None or e["t"] < b)]
        check(f"pane ui: {name} sends {msg}", msg in got, got)
        check(f"pane ui: {name} sends nothing else", a is not None and got == [msg], got)
        if name == "new":
            pgot = [e["detail"]["message"] for e in ev if e["event"] == "pane-message" and a is not None
                    and e["t"] >= a and (b is None or e["t"] < b)]
            check("pane ui: new (the bar's) sends no pane message", pgot == [], pgot)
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
            check("pane ui: after New, a launcher row (not a terminal) is added at the end, selected (D118)",
                  len(rows) == 3 and (rows[-1].get("left") or {}).get("detail") != "Terminal" and rows[-1].get("selected"),
                  rows[-1:] if rows else rows)
            left = (rows[-1].get("left") or {}) if rows else {}
            check("pane ui: ... its pill is titled New, with the detail Launcher (Q17, D90's kind word)",
                  (left.get("title"), left.get("detail")) == ("New", "Launcher"), left)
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
    id "marker" (div#marker)."""
    reset_server_log()
    data = WORK / f"t10-refresh-{time.time_ns()}"
    write_rows(data, [("e2", ("e1", "http://localhost:8080/title-timer", "page"), None),
                      ("e4", ("e3", "http://localhost:8080/t10r-b", "page"), None),
                      ("e6", ("e5", "http://localhost:8080/t10r-c", "page"), None),
                      ("e8", ("e7", "http://localhost:8080/t10r-d", "page"), None)])
    seen = {"rects": {}, "t": {}, "settled": {}}
    before = set(WORK.glob("events-*.log"))

    def drive(st):
        # Each question to the pane (pane-rects) and the scripted move is a
        # live step, sent once what it must follow has been seen.
        wid = window_id()
        if not wid or not logged(lambda e: e["event"] == "pane-message" and e["detail"]["message"] == "Ready",
                                 "the pane to be ready"):
            return
        xdo("mousemove", "--window", wid, "700", "600")
        bo = window_origin(wid)

        def rects(label):
            t = st.send("pane-rects", label)
            hit = logged(lambda e: e["event"] == "pane-rects" and e["detail"]["label"] == label,
                         f"the pane's answer {label}", after=t)
            seen["rects"][label] = pane_items([hit], label) if hit else None
            return seen["rects"][label]

        def at(label, ub, fx=0.5, fy=0.5):
            return pane_point(seen["rects"], bo, label, ub, fx, fy)

        def press(p):
            # Start the drag with a few small moves down, and wait for it to
            # begin; the moves after it reach the drag in order.
            return press_and_begin(*p, [(p[0], p[1] + 4 * i) for i in range(1, 6)], PANE_DRAG_START)

        def glide(p, q, steps=10):
            for i in range(1, steps + 1):
                xdo("mousemove", str(p[0] + (q[0] - p[0]) * i // steps), str(p[1] + (q[1] - p[1]) * i // steps))

        def redraws(n, after):
            # The pane redraws when it is sent a new state (the title timer).
            # Returns the wait's value: true once the redraws are seen, None
            # if they never come (a failed check).
            return wait_until(lambda: len([e for e in events(latest_log(before)) if e["event"] == "pane" and e["t"] >= after]) >= n,
                       f"{n} redraws of the pane", alive=CURRENT.get("proc"))

        def settled_at(label, p, row, below):
            # The pane's marker at that edge of the row (settled); the title
            # timer redraws the pane several times a second.
            return settled(rects, label, p, lambda r: marker_at(r, row, below), time.time,
                           lambda t: redraws(1, t))

        def user_msg(after, what):
            # The pane's next message from the user's drag (not the scripted move).
            return logged(lambda e: e["event"] == "pane-message" and e["detail"]["message"] != "Ready"
                          and not e["detail"]["message"].startswith('Move { row: "e2"'), what, after=after)

        # A.
        if not rects("a"):
            return
        g = at("a", "grip e8")
        if not g:
            return
        seen["t"]["a"] = time.time()
        since = press(g)
        mid = at("a", "row e4", 0.5, 0.5)
        if mid:
            glide((g[0], g[1] + 20), mid)
        # Hold (over row e4) through the scripted move, then find e2 where it now is.
        t = st.send("pane", {"type": "move", "row": "e2", "to": 3})
        moved = logged(is_pane_msg('Move { row: "e2"'), "the scripted move of e2", after=t)
        if moved:
            logged(lambda e: e["event"] == "pane", "the pane's state after the scripted move", after=moved["t"])
        rects("a-held")
        dst = at("a-held", "row e2", 0.5, 0.8)
        if dst and mid:
            glide(mid, dst)
            redraws(2, time.time())  # over e2's lower half, through two redraws
            redraws(3, seen["t"]["a"])  # and through three since the drag began
            # The pane has the pointer there, so the drop goes there (a check
            # below, beside the drop's message).
            seen["settled"]["a"] = settled_at("a-settled", dst, "e2", True)
        seen["t"]["a-drop"] = time.time()
        release_and_end(since)
        # After the drop's message, two redraws: a drop marker the redraws
        # brought back would show by then.
        user_msg(seen["t"]["a-drop"], "the message of drop A")
        redraws(2, time.time())
        # The spans below match or exceed 54ff932's, each from the earliest
        # time its drop or release could come (its answers at 5.4, 8, 9,
        # 11, 13.5, 14.5 and 19.5 s; the exit at 24 s).
        watch_on(seen["t"]["a-drop"], 2.5)  # no marker left: 54ff932's drop at 5.5 s or later, a-after at 8 s
        rects("a-after")
        screenshot("t10-refresh-a")
        watch_on(seen["t"]["a-drop"], 3.5)  # A sends nothing else: B began at 9 s
        # B.
        rects("b")
        g = at("b", "grip e4")
        over = at("b", "row e6", 0.5, 0.75)
        if not (g and over):
            return
        seen["t"]["b"] = time.time()
        since = press(g)
        glide((g[0], g[1] + 20), over)
        # The marker shows once the pane has handled the drag over e6
        # (settled); the control below is whether it did.
        seen["settled"]["b"] = settled_at("b-held", over, "e6", True)
        screenshot("t10-refresh-b-held")
        # Released only once the page under the pointer (e2's /title-timer)
        # reports the drag entering it or moving over it: GTK has then moved
        # the drag to the page's view, so the release drops there, not on
        # the pane at the last motion GTK sent it (settled, above; seen once
        # in T19's round 2, a Move sent). The pane's own dragleave keeps its
        # last point inside, so its marker can't say this.
        off = (bo[0] + 700, bo[1] + 500)
        seen["t"]["b-off"] = time.time()
        glide(over, off)
        seen["page drag"] = wait_server(lambda p: p.startswith("/report/title-timer-drag?"),
                                        "the page under the pointer to report the drag", after=seen["t"]["b-off"])
        seen["t"]["b-release"] = time.time()
        release_and_end(since)
        # No message is awaited (none must come): two redraws after the
        # drag's end, as after A.
        redraws(2, time.time())
        watch_on(seen["t"]["b-release"], 2.5)  # 54ff932: released at 11 s or later, b-after at 13.5 s
        rects("b-after")
        screenshot("t10-refresh-b-after")
        watch_on(seen["t"]["b-release"], 3.5)  # B sends nothing: C began at 14.5 s
        # C.
        rects("c")
        g, dst = at("c", "grip e4"), at("c", "row e8", 0.5, 0.2)
        if g and dst:
            seen["t"]["c"] = time.time()
            # A drag as `drag` makes one, with the release once the pane has
            # the pointer above e8 (settled).
            path = [(g[0] + (dst[0] - g[0]) * i // 20, g[1] + (dst[1] - g[1]) * i // 20) for i in range(1, 21)]
            began = press_and_begin(*g, path, PANE_DRAG_START)
            if began:
                seen["settled"]["c"] = settled_at("c-held", dst, "e8", False)
            release_and_end(began)
            user_msg(seen["t"]["c"], "the message of drag C")
            redraws(2, time.time())
            watch_on(seen["t"]["c"], 5.0)  # 54ff932: C at 14.5 s or later, c-after at 19.5 s
        rects("c-after")
        if "c" in seen["t"]:
            watch_on(seen["t"]["c"], 9.5)  # C sends nothing else: 54ff932's exit at 24 s
        seen["t"]["end"] = time.time()

    log = steps_run(None, with_setup([("bar", {"type": "toggle-pane"}), ("pane", {"type": "select", "row": "e2"})], drive),
                    data_dir=data)
    ev = events(log)
    R, T = seen["rects"], seen["t"]

    def user_msgs(a, b):
        return [e["detail"]["message"] for e in ev if e["event"] == "pane-message" and a is not None
                and e["t"] >= a and (b is None or e["t"] < b) and e["detail"]["message"] != "Ready"
                and not e["detail"]["message"].startswith('Move { row: "e2"')]

    def marker(label):
        return shown_in_pane(R.get(label), "div#marker")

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
    # Controls: the pane had the pointer where each drop must go (its marker
    # there) before the release; without it a drop may land at a motion GTK
    # sent earlier (settled), and the message checks would test GTK's lag.
    check("pane refresh: control: before A's release, the pane showed its drop marker below e2",
          seen["settled"].get("a") is True, seen["settled"].get("a"))
    check('pane refresh: A, dropped below e2 after a redraw, sends Move { row: "e8", to: 3 } (the current index)',
          got == ['Move { row: "e8", to: 3 }'], got)
    after = last_pane(ev, T.get("a-drop") or 0, T.get("b"))
    check("pane refresh: after A, e8 is last", after and [r[0] for r in pane_shape(after)] == ["e4", "e6", "e2", "e8"],
          after and pane_shape(after))
    check("pane refresh: after A, no drop marker is left", R.get("a-after") is not None and not marker("a-after"),
          (R.get("a-after") or {}).get("div#marker"))
    # B.
    check("pane refresh: control: during drag B, over e6's lower half, the drop marker shows below e6",
          seen["settled"].get("b") is True and marker("b-held"), (R.get("b-held") or {}).get("div#marker"))
    check("pane refresh: control: before B's release, the page under the pointer reported the drag over it",
          bool(seen.get("page drag")), seen.get("page drag"))
    got = user_msgs(T.get("b"), T.get("c"))
    check("pane refresh: B, released off the pane after redraws, sends no message", T.get("b") and got == [], got)
    check("pane refresh: after B, no drop marker is left", R.get("b-after") is not None and not marker("b-after"),
          (R.get("b-after") or {}).get("div#marker"))
    # C.
    order_c = [r[0] for r in pane_shape(last_pane(ev, T.get("b") or 0, T.get("c")) or {})]
    got = user_msgs(T.get("c"), None)
    want_to = order_c.index("e8") - 1 if "e8" in order_c and "e4" in order_c and order_c.index("e4") < order_c.index("e8") \
        else (order_c.index("e8") if "e8" in order_c else None)
    check("pane refresh: control: before C's release, the pane showed its drop marker above e8",
          seen["settled"].get("c") is True, seen["settled"].get("c"))
    check(f"pane refresh: C, a fresh drag of e4 above e8, sends Move {{ row: \"e4\", to: {want_to} }}",
          T.get("c") and got == [f'Move {{ row: "e4", to: {want_to} }}'], (order_c, got))
    end = last_pane(ev, T.get("c") or 0)
    s = [r[0] for r in pane_shape(end)] if end else []
    check("pane refresh: after C, e4 is just above e8, and no drop marker is left",
          "e4" in s and "e8" in s and s.index("e4") + 1 == s.index("e8") and R.get("c-after") is not None
          and not marker("c-after"), (s, (R.get("c-after") or {}).get("div#marker")))


def scenario_pane_folders():
    """VP-PN19 (a bug): one order for the rows. A navigator.toml written by
    hand (G15) interleaves a folder: e2 (top level), e4 (folder Work), e6
    (top level). The pane shows the top level first, then each folder, so
    e2, e6, Work: e4; the navigator must keep its rows in that same order,
    since the pane works out a drop's place from the list. Pane open.

    A. The pane is told the rows grouped: e2, e6, e4 (today: the file's
       order, e2, e4, e6).
    B. A real drag of e2's grip over the lower half of e6 marks a drop
       (control: the marker shows). Moved on to the upper half of e6, the
       drop would put e2 where it already is, right above e6: the marker
       must go. Released there, nothing is sent. Today the list's order
       makes it a move (Move { row: "e2", to: 1 }) that changes nothing on
       the screen: the marker shows a line above e6, and the drop sends it.
    C. Control: a fresh drag of e6's grip onto e2's upper half sends
       Move { row: "e6", to: 0 }, and the pane shows e6, e2, e4.
    D. New (a pane step) adds its row after the last top-level row, before
       the folder's: e6, e2, the new row, e4 (today: at the very end).
    Then navigator.toml holds the rows in that order."""
    reset_server_log()
    data = WORK / f"pn19-{time.time_ns()}"
    data.mkdir(parents=True, exist_ok=True)
    q = json.dumps
    out = ["version = 2", ""]
    for row, folder, page, path in [("e2", "", "e1", "pn19-a"), ("e4", "Work", "e3", "pn19-b"), ("e6", "", "e5", "pn19-c")]:
        out += ["[[row]]", f"id = {q(row)}", f"folder = {q(folder)}", "",
                "[row.left]", f"id = {q(page)}", 'title = ""', f"url = {q('http://localhost:8080/' + path)}",
                'kind = "page"', ""]
    (data / "navigator.toml").write_text("\n".join(out))
    seen = {"rects": {}, "t": {}}
    PANE_AREA = (PANE_AT[0], PANE_AT[1], 260, 756)  # on the screen (ui::PANE_WIDTH; the window is at 0, 0)

    def drive(st):
        wid = window_id()
        if not wid or not logged(lambda e: e["event"] == "pane-message" and e["detail"]["message"] == "Ready",
                                 "the pane to be ready"):
            return
        xdo("mousemove", "--window", wid, "700", "600")  # off the pane
        bo = window_origin(wid)

        def rects(label):
            t = st.send("pane-rects", label)
            hit = logged(lambda e: e["event"] == "pane-rects" and e["detail"]["label"] == label,
                         f"the pane's answer {label}", after=t)
            seen["rects"][label] = pane_items([hit], label) if hit else None
            return seen["rects"][label]

        def at(label, ub, fx=0.5, fy=0.5):
            return pane_point(seen["rects"], bo, label, ub, fx, fy)

        def glide(p, q, steps=10):
            for i in range(1, steps + 1):
                xdo("mousemove", str(p[0] + (q[0] - p[0]) * i // steps), str(p[1] + (q[1] - p[1]) * i // steps))

        def settled_on(label, p, ok):
            # The pane's answer `label` judged by `ok` (settled), asked again
            # once the pane's area has been drawn after each pixel's move:
            # the drag's icon follows the pointer, so each move draws there.
            def mark():
                XCONN.drain()
                return XCONN.drawn_count
            return settled(rects, label, p, ok, mark, lambda since: drawn_after(PANE_AREA, f"the pane redrawn for {label}", since))

        if not rects("start"):
            return
        screenshot("pn19-start")
        # B.
        g, low, high = at("start", "grip e2"), at("start", "row e6", 0.5, 0.8), at("start", "row e6", 0.5, 0.2)
        if not (g and low and high):
            return
        seen["t"]["b"] = time.time()
        began = press_and_begin(*g, [(g[0], g[1] + 4 * i) for i in range(1, 6)], PANE_DRAG_START)
        glide((g[0], g[1] + 20), low)
        settled_on("b-low", low, lambda r: marker_at(r, "e6", True))
        screenshot("pn19-b-low")
        glide(low, high, 4)
        settled_on("b-high", high, lambda r: r is not None and not shown_in_pane(r, "div#marker"))
        screenshot("pn19-b-high")
        seen["t"]["b-drop"] = time.time()
        release_and_end(began)
        # B sends nothing: a drop's message comes as the drop is handled.
        # A new scenario, so no earlier span to match: 2 s, more than the
        # pane-ui scenario's shortest span after an action (1.5 s).
        watch_on(seen["t"]["b-drop"], 2.0)
        rects("b-after")
        # C.
        g, dst = at("b-after", "grip e6"), at("b-after", "row e2", 0.5, 0.2)
        if g and dst:
            seen["t"]["c"] = time.time()
            drag(*g, *dst, start=PANE_DRAG_START)
            msg = logged(lambda e: e["event"] == "pane-message" and e["detail"]["message"] != "Ready",
                         "the pane's message for drag C", after=seen["t"]["c"])
            if msg:
                logged(lambda e: e["event"] == "pane", "the pane's state after drag C", after=msg["t"])
        # D.
        seen["t"]["d"] = time.time()
        if handled(st, "bar", {"type": "new"}):
            logged(lambda e: e["event"] == "pane", "the pane's state after New", after=seen["t"]["d"])
        seen["t"]["end"] = time.time()

    log = steps_run(None, with_setup([("bar", {"type": "toggle-pane"})], drive), data_dir=data)
    ev = events(log)
    R, T = seen["rects"], seen["t"]

    def msgs(a, b):
        return [e["detail"]["message"] for e in ev if e["event"] == "pane-message" and a is not None
                and e["t"] >= a and (b is None or e["t"] < b) and e["detail"]["message"] != "Ready"]

    def order(detail):
        return [r[0] for r in pane_shape(detail)] if detail else None

    # A.
    first = next((e["detail"] for e in ev if e["event"] == "pane"), None)
    check("pane folders: control: the pane answered where its elements are", bool(R.get("start")), sorted(R))
    check("pane folders: control: the pane was told the three rows, e4 in folder Work",
          first and sorted(order(first)) == ["e2", "e4", "e6"]
          and {r.get("id"): r.get("folder") for r in first.get("rows", [])} == {"e2": "", "e4": "Work", "e6": ""}, first)
    check("pane folders: the rows of a file that interleaves a folder are kept top level first: e2, e6, e4",
          order(first) == ["e2", "e6", "e4"], order(first))
    # B.
    check("pane folders: control: dragging e2 over e6's lower half marks a drop",
          shown_in_pane(R.get("b-low"), "div#marker"), (R.get("b-low") or {}).get("div#marker"))
    check("pane folders: over e6's upper half, where e2 already is, no drop is marked",
          R.get("b-high") is not None and not shown_in_pane(R.get("b-high"), "div#marker"),
          (R.get("b-high") or {}).get("div#marker"))
    got = msgs(T.get("b"), T.get("c"))
    check("pane folders: dropping e2 right above e6, where it already is, sends nothing", T.get("b") and got == [], got)
    # C.
    got = msgs(T.get("c"), T.get("d"))
    check('pane folders: control: dragging e6 onto e2\'s upper half sends Move { row: "e6", to: 0 }',
          T.get("c") and got == ['Move { row: "e6", to: 0 }'], got)
    after_c = last_pane(ev, T.get("c") or 0, T.get("d"))
    check("pane folders: control: after it, the pane shows e6, e2, e4", order(after_c) == ["e6", "e2", "e4"],
          order(after_c))
    # D.
    after_d = last_pane(ev, T.get("d") or 0)
    o = order(after_d) or []
    check("pane folders: New adds its row after the last top-level row, before the folder's: e6, e2, new, e4",
          len(o) == 4 and o[:2] == ["e6", "e2"] and o[3] == "e4", o)
    nav = nav_shape(read_nav(data))
    check("pane folders: navigator.toml holds the rows in the same order", nav and [r for r, _ in nav] == o,
          (nav, o))


def rgb_at(wid, points):
    """The (r, g, b) at each of `points` (window coordinates), read from the
    X server as a screenshot is, or None for a point that couldn't be read."""
    return XCONN.rgb(wid, points) if wid else [None] * len(points)


def hue(rgb):
    """"red" or "blue" for a point showing one of the two pages (dimmed or not), else "other"."""
    if not rgb:
        return None
    r, g, b = rgb
    return "red" if r > 60 and r > 2 * b and r > 2 * g else "blue" if b > 60 and b > 2 * r and b > 2 * g else "other"


DIVIDER_WIDTH, MIN_PAGE_WIDTH = 6, 200  # ui.md
WIN_W, WIN_H = 1200, 800                # the window main.md opens


def split_at(x):
    """Where a drag of the divider to window x puts the left page's width:
    the divider centred on the pointer, no page narrower than MIN_PAGE_WIDTH."""
    return max(MIN_PAGE_WIDTH, min(WIN_W - DIVIDER_WIDTH - MIN_PAGE_WIDTH, x - DIVIDER_WIDTH // 2))


def split_now():
    """The left page's width in the latest launch's last arrange of a pair."""
    arr = [a for a in arranges(events(CURRENT["log"])) if len(a["shown"]) == 2 and isinstance(a["left"], list)]
    return arr[-1]["left"][2] if arr else None


def pointer_drag(xs, y, record, follows=True):
    """A real drag with the mouse held: presses at window x xs[0], moves to
    each of xs[1:] in turn, and releases. Window coordinates are made screen
    coordinates by the caller (`record["origin"]`). Appends (time, x) for
    each position reached, and returns (time pressed, time released).

    With `follows` (a drag of the divider), each move that should move the
    split waits for the browser to log the views arranged there, so every
    position is a motion of its own (motions sent faster are merged); a
    move to where the split already is waits for nothing (the browser
    arranges only when the split moves). Without it, nothing is waited for:
    the caller makes sure the drag was handled (`input_handled`)."""
    ox, oy = record["origin"]
    xdo("mousemove", str(ox + xs[0]), str(oy + y))
    t_down = time.time()
    xdo("mousedown", "1")
    for x in xs[1:]:
        t = time.time()
        xdo("mousemove", str(ox + x), str(oy + y))
        record["moves"].append((time.time(), x))
        if follows and split_at(x) != split_now():
            logged(lambda e: e["event"] == "arrange" and len(e["detail"]["shown"]) == 2
                   and isinstance(e["detail"]["left"], list) and e["detail"]["left"][2] == split_at(x),
                   f"the split to follow the pointer to x {x}", after=t)
    t_up = time.time()
    xdo("mouseup", "1")
    return t_down, t_up


def input_handled(wid, page="e3", at=R_PAIR):
    """Makes sure the browser has handled every pointer event sent so far:
    a click on page `page` (the right page of a pair, at `at`) is logged
    when the browser handles it, and it handles the X server's events in
    order. The click moves the focus to that page and arranges the views
    again, the split unchanged. Returns the time it was sent."""
    t = time.time()
    xdo("mousemove", "--window", wid, *map(str, at), "click", "1")
    logged(is_event("view-clicked", page=page), f"the click on {page}", after=t)
    return t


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
        # Each move of a drag waits for the split to follow it (pointer_drag);
        # each reading of the screen waits for it to show the pages as the
        # check expects, read again at each redraw.
        wid = window_id()
        ok = wid and wait_for(before, loaded("e1"), "e1 to load") and wait_for(before, loaded("e3"), "e3 to load")
        arr = ok and wait_for(before, lambda e: e["event"] == "arrange" and e["detail"]["shown"] == ["e1", "e3"]
                              and isinstance(e["detail"]["left"], list), "the pair e1 | e3 shown")
        if not arr:
            return
        seen["origin"] = window_origin(wid)
        if not seen["origin"]:
            return
        left = arr["detail"]["left"]
        if not (isinstance(left, list) and len(left) == 4):
            return
        x0 = left[0] + left[2] + DIVIDER_WIDTH // 2  # the divider's centre

        def screen(points, hues):
            return shows(lambda: rgb_at(wid, points), lambda v: [hue(c) for c in v] == hues,
                         f"the screen to show {hues} at {points}")
        seen["file_before"] = (file_stat(f), f.read_text() if f.exists() else "")
        seen["rgb_before"] = screen([(700, y), (500, y)], ["blue", "red"])
        screenshot("divider-start")
        # 1. Right, from the divider into the right page, 20 px at a time.
        seen["drags"]["right"] = pointer_drag([x0 + 20 * i for i in range(11)], y, seen)
        seen["rgb_after_right"] = screen([(700, y), (850, y)], ["red", "blue"])
        screenshot("divider-right")
        # 2. Past the right minimum, then all the way back past the left one.
        x1 = x0 + 200
        seen["drags"]["clamp"] = pointer_drag([x1] + list(range(x1 + 50, 1151, 50)) + list(range(1050, 49, -100)), y, seen)
        seen["rgb_after_clamp"] = screen([(150, y), (250, y)], ["red", "blue"])
        # 3. From the left minimum to x 500.
        x2 = MIN_PAGE_WIDTH + DIVIDER_WIDTH // 2
        seen["drags"]["back"] = pointer_drag([x2] + list(range(x2 + 50, 501, 50)) + [500], y, seen)
        screenshot("divider-500")
        # Control: a click on the right page (focus moves; the views are placed again).
        seen["t_click"] = input_handled(wid, at=(900, y))
        # A drag that starts on the left page, not the divider; then a click
        # handled after it, so any motion of the split it caused is logged.
        seen["drags"]["page"] = pointer_drag([300, 350, 400, 450], y, {"origin": seen["origin"], "moves": []},
                                             follows=False)
        seen["t_after_page"] = input_handled(wid, at=(900, y))
        # The file is read 0.8 s from the release (54ff932: 0.8 s).
        watch_on(seen["drags"]["page"][1], 0.8)
        seen["file_after"] = (file_stat(f), f.read_text() if f.exists() else "")
        seen["t_done"] = time.time()

    def drive_and_reselect(st):
        # The drags, then (once they are done) row e6 selected, and once it
        # shows, row e2 again, and the run ends once the pair shows again.
        drive()
        # The page drag must move nothing: watched 7 s from its release
        # before the reselect (54ff932: released by 15 s, reselect at 22 s).
        if "page" in seen["drags"]:
            watch_on(seen["drags"]["page"][1], 7.0)
        if handled(st, "pane", {"type": "select", "row": "e6"}) and \
                logged(lambda e: e["event"] == "arrange" and e["detail"]["shown"] == ["e5"], "row e6 shown"):
            t = time.time()
            if handled(st, "pane", {"type": "select", "row": "e2"}):
                logged(lambda e: e["event"] == "arrange" and e["detail"]["shown"] == ["e1", "e3"], "the pair again",
                       after=t)
    log = steps_run(None, with_setup([("pane", {"type": "pair", "page": "e3", "row": "e2", "side": "right"}),
                                      ("pane", {"type": "select", "row": "e2"})], drive_and_reselect), data_dir=data)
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
    # What the browser logged for a drag is read up to the next action (each
    # drag waits for the split to follow it, so nothing of it comes later),
    # and at most 0.5 s (0.7 s) after its release.
    nexts = {"right": "clamp", "clamp": "back", "back": None}

    def until(name, slack):
        t_up = drags[name][1]
        nxt = drags[nexts[name]][0] if nexts.get(name) in drags else seen.get("t_click")
        return min(t_up + slack, nxt) if nxt else t_up + slack
    for name in ["right", "clamp", "back"]:
        if name not in drags:
            check(f"divider: the {name} drag follows the pointer", False, "not made")
            continue
        t_down, t_up = drags[name]
        moves = [(t, x) for t, x in seen["moves"] if t_down <= t <= t_up]
        during = {a["left"][2] for t, a in pair if t_down <= t <= until(name, 0.5) and isinstance(a["left"], list)}
        hit = [x for t, x in moves if expect(x) in during]
        check(f"divider: the {name} drag follows the pointer (the left page's width tracks each position)",
              moves and len(hit) >= 0.8 * len(moves), (len(hit), len(moves), sorted(during)[:20]))
        final = width_at(until(name, 0.7))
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
        # Up to the click handled after it (seen["t_after_page"]), and its arrange.
        moved = {a["left"][2] for t, a in pair if t_down <= t <= (seen.get("t_done") or t_up + 0.5)
                 and isinstance(a["left"], list)}
        end = seen.get("t_done") or t_up + 0.7
        check("divider: a drag that starts on a page, not the divider, moves nothing",
              width_at(end) == expect(500) and moved <= {expect(500)}, (moved, width_at(end)))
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
    if not (wid and wait_for(before, loaded("e1"), "e1 to load") and wait_for(before, loaded("e3"), "e3 to load")
            and wait_for(before, lambda e: e["event"] == "arrange" and e["detail"]["shown"] == ["e1", "e3"]
                         and isinstance(e["detail"]["left"], list), "the pair e1 | e3 shown")):
        return None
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

        def mv(x, follows=False):
            # With `follows`, a move that should move the split waits for it.
            t = time.time()
            xdo("mousemove", str(o[0] + x), str(o[1] + y))
            if follows and split_at(x) != split_now():
                logged(lambda e: e["event"] == "arrange" and e["detail"]["shown"] == ["e1", "e3"]
                       and e["detail"]["left"][2] == split_at(x), f"the split to follow the pointer to x {x}", after=t)

        def btn(*a):
            xdo(*a)
        # Where the split must not move, nothing reports that it didn't: a
        # click on the right page is handled after every event before it,
        # in order, so once it is logged, anything those events did is too
        # (input_handled). Its arrange leaves the split as it was.
        # 1. Button 3 alone.
        mv(d)
        seen["b3"] = time.time()
        btn("mousedown", "3")
        for x in (d - 40, d - 80, d - 120):
            mv(x)
        btn("mouseup", "3")
        mv(d - 140)
        input_handled(wid)
        seen["b3-end"] = time.time()
        btn("key", "Escape")
        # The split must not move: the next press no sooner than 2.45 s from
        # the button 3 press (54ff932's moves and sleeps between them).
        watch_on(seen["b3"], 2.45)
        # 2. Button 1, moved; then 3; then 1 released; moved with 3 held, then with none.
        d = divider_x(before) or d
        mv(d)
        seen["b13"] = time.time()
        btn("mousedown", "1")
        mv(d + 40, follows=True)
        btn("mousedown", "3")
        btn("mouseup", "1")
        seen["b13-up1"], seen["b13-at"] = time.time(), d + 40
        for x in (d + 40, d + 80, d + 120):
            mv(x)
        btn("mouseup", "3")
        for x in (d + 140, d + 160):
            mv(x)
        input_handled(wid)
        seen["b13-end"] = time.time()
        btn("key", "Escape")
        # Likewise: 2.45 s from button 1's release (54ff932: the release,
        # then 0.25 s, moves and sleeps, to the next press).
        watch_on(seen["b13-up1"], 2.45)
        # 3. Control: button 1 alone.
        d = divider_x(before) or d
        mv(d)
        seen["b1"] = time.time()
        btn("mousedown", "1")
        for x in (d + 40, d + 80, d + 100):
            mv(x, follows=True)
        btn("mouseup", "1")
        seen["b1-end"], seen["b1-to"] = time.time(), d + 100
        mv(d + 200)  # moved on with no button: the split stays
        input_handled(wid)
        # The split stays to the end: 0.7 s from the release to "end"
        # (54ff932: 0.6 s, a move, 0.5 s), then to 6.7 s from "end" and
        # 8.25 s from the release: 54ff932's largest spans to its 16 s exit
        # if e3 opened at the 0.3 s pair step rather than later (6.4 s and
        # 7.95 s otherwise), so the larger is taken.
        watch_on(seen["b1-end"], 0.7)
        seen["end"] = time.time()
        watch_on(seen["end"], 6.7)
        watch_on(seen["b1-end"], 8.25)

    log = steps_run(None, with_setup([("pane", {"type": "pair", "page": "e3", "row": "e2", "side": "right"}), ("pane", {"type": "select", "row": "e2"})], drive, takes_steps=False), data_dir=data)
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

    def drive(st):
        # A drag; unpair (once e1 shows alone, it is done) and pair again; a
        # drag once the pair shows; unpair and pair with the sides swapped,
        # the run ending once that pair shows.
        got = divider_start(before)
        if not got or not got[1] or not got[2]:
            return
        wid, seen["origin"], d = got
        seen["drags"].append(pointer_drag(list(range(d, 801, 40)) + [800], y, seen))

        def regroup(side, shown):
            t = time.time()
            if not (handled(st, "pane", {"type": "unpair", "row": "e2"})
                    and wait_for(before, lambda e: e["event"] == "arrange" and e["detail"]["shown"] == ["e1"],
                                 "e1 shown alone", after=t)):
                return False
            t = time.time()
            return handled(st, "pane", {"type": "pair", "page": "e3", "row": "e2", "side": side}) and \
                wait_for(before, lambda e: e["event"] == "arrange" and e["detail"]["shown"] == shown,
                         f"the pair {shown} shown", after=t)
        if not regroup("right", ["e1", "e3"]):
            return
        d = divider_x(before)
        if d:
            seen["drags"].append(pointer_drag(list(range(d, 901, 40)) + [900], y, seen))
        regroup("left", ["e3", "e1"])

    log = steps_run(None, with_setup([("pane", {"type": "pair", "page": "e3", "row": "e2", "side": "right"}),
                                      ("pane", {"type": "select", "row": "e2"})], drive), data_dir=data)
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


def scenario_old_launcher():
    """UB-P1 (the Human, 2026-11-19; review round 2): the launcher is its
    own kind, and navigator.toml is version 3.

    1. A hand-written version-2 file holds an old-form launcher row (e4:
       e3, `kind = "page"`, no address) after a page row (e2: e1). A
       relaunch on it reads e3 as a launcher: selecting e4 opens our
       launcher view for e3, not a content view. Then a move (e4 to the
       top) saves the file, which is then version 3, with e3 written
       `kind = "launcher"` and the page row unchanged.
    2. The probe, reported and checked only as far as UB-P1 decides: a
       version-3 file holds a web page with no address (e2: e1, `kind =
       "page"`, `url = ""`), as a pop-up's row is saved before its first
       commit. Selecting e2 opens it as a web page (a content view, never
       the launcher, and the bar is never sent the launcher's state); what
       WebKitGTK then does with the empty address (wry's `load_url("")`,
       `webkit_web_view_load_uri`) is watched for 2 s after the view opens
       and reported: the page-load and navigation events, and what the bar
       shows.

    Fails before review round 2: the file saved in part 1 is version 2
    (and the version-3 file in part 2 is refused as unknown)."""
    reset_server_log()
    data = WORK / f"old-launcher-{time.time_ns()}"
    write_rows(data, [("e2", ("e1", "http://localhost:8080/ol-a", "page"), None),
                      ("e4", ("e3", "", "page"), None)])
    written = (data / "navigator.toml").read_text()
    seen = {}

    def part1(st):
        if not bar_ready():
            return
        sel = handled(st, "pane", {"type": "select", "row": "e4"})
        if not sel:
            return
        seen["opened"] = logged(is_event("entry-opened", entry="e3"), "e3's view to open", after=sel["t"])
        mv = handled(st, "pane", {"type": "move", "row": "e4", "to": 0})
        seen["saved"] = mv and logged(lambda e: e["event"] == "navigator-saved", "the move saved", after=mv["t"])
    log = steps_run(None, part1, data_dir=data)
    ev = events(log)
    label = "old launcher"
    written_pages = {p.get("id"): p for p in nav_pages(parse_nav(written))}
    check(f"{label}: control: the file read is version 2, e3 a web page with no address",
          written.startswith("version = 2\n") and written_pages.get("e3", {}).get("kind") == "page"
          and written_pages.get("e3", {}).get("url") == "", written)
    opened = seen.get("opened")
    check(f"{label}: selecting e4 opens e3 as a launcher, our own view (an old file's page with no address)",
          bool(opened) and opened["detail"]["kind"] == "launcher"
          and not any(e["event"] == "entry-opened" and e["detail"]["entry"] == "e3" and e["detail"]["kind"] != "launcher"
                      for e in ev), opened and opened["detail"])
    nav = read_nav(data)
    pages = {p.get("id"): p for p in nav_pages(nav)}
    check(f"{label}: after the next save the file is version {NAV_VERSION}, e3 written as a launcher "
          "(kind = \"launcher\", no address) and e1 as it was, e4 first",
          bool(seen.get("saved")) and (nav or {}).get("version") == NAV_VERSION
          and pages.get("e3", {}).get("kind") == "launcher" and pages.get("e3", {}).get("url") == ""
          and pages.get("e1", {}).get("kind") == "page" and pages.get("e1", {}).get("url") == "http://localhost:8080/ol-a"
          and nav_shape(nav) == [("e4", ["e3"]), ("e2", ["e1"])],
          ((nav or {}).get("version"), nav_shape(nav), pages))

    # 2. The probe: a version-3 page with no address.
    data = WORK / f"v3-empty-{time.time_ns()}"
    data.mkdir(parents=True, exist_ok=True)
    (data / "navigator.toml").write_text(
        'version = 3\n\n[[row]]\nid = "e2"\nfolder = ""\n\n[row.left]\nid = "e1"\ntitle = ""\nurl = ""\nkind = "page"\n')
    probe = {}

    def part2(st):
        if not bar_ready():
            return
        sel = handled(st, "pane", {"type": "select", "row": "e2"})
        if not sel:
            return
        probe["opened"] = logged(is_event("entry-opened", entry="e1"), "e1's view to open", after=sel["t"])
        if probe["opened"]:
            # Kept timed: what the engine does with an empty address is
            # unknown, so no event marks that it is done; watched 2 s.
            watch_on(probe["opened"]["t"], 2.0)
    log = steps_run(None, part2, data_dir=data)
    ev = events(log)
    label = "version-3 empty page"
    opened = probe.get("opened")
    check(f"{label}: the file is read (not set aside)", not any(e["event"] == "navigator-damaged" for e in ev),
          [e["detail"] for e in ev if e["event"] == "navigator-damaged"])
    check(f"{label}: selecting e2 opens e1 as a web page (a content view), never the launcher",
          bool(opened) and opened["detail"]["kind"] == "page"
          and not any(e["event"] == "entry-opened" and e["detail"]["kind"] == "launcher" for e in ev),
          opened and opened["detail"])
    t0 = opened["t"] if opened else None
    after = [e for e in ev if t0 is not None and e["t"] >= t0]
    sent = [e["detail"] for e in after if e["event"] == "address"]
    check(f"{label}: the bar is never sent the launcher's state for it", bool(sent) and not any(d.get("empty") for d in sent),
          [(d.get("url"), d.get("empty"), d.get("loading")) for d in sent])
    print(f"     (reported, not checked) {label}: page-load events: "
          f"{[(e['detail']['started'], e['detail']['url']) for e in after if e['event'] == 'page-load' and e['detail']['entry'] == 'e1']}")
    print(f"     (reported, not checked) {label}: navigation events: "
          f"{[(e['detail'].get('url'), e['detail'].get('decision')) for e in after if e['event'] == 'navigation']}")
    print(f"     (reported, not checked) {label}: the bar's states: "
          f"{[(d.get('url'), d.get('loading'), d.get('notice')) for d in sent]}")
    print(f"     (reported, not checked) {label}: the file afterwards: {(data / 'navigator.toml').read_text()!r}")
    print(f"     (reported, not checked) {label}: other events from e1: "
          f"{sorted({e['event'] for e in after if isinstance(e.get('detail'), dict) and e['detail'].get('entry') == 'e1'})}")


def scenario_relaunch_rows():
    """T12, D44, D54: rows, sides and order survive a relaunch, and the
    relaunch shows the empty view. Run 1 pairs e3 into e2 on the LEFT and e7
    into e6 on the right, moves e6 to the top, selects both rows (so every
    page runs, the terminal e5 too) and quits. Run 2 launches on that file:
    the pane is told the same rows, sides and order, nothing is selected,
    nothing runs (no view, no request, no shell), and the file is not
    rewritten. Run 3, the control: selecting e6 shows e5 on the left and e7
    on the right, the page loads and the shell starts."""
    reset_server_log()
    data = WORK / f"relaunch-rows-{time.time_ns()}"
    pid1, pid2 = WORK / f"rr-pid1-{time.time_ns()}", WORK / f"rr-pid2-{time.time_ns()}"
    write_rows(data, [("e2", ("e1", "http://localhost:8080/t12-a", "page"), None),
                      ("e4", ("e3", "http://localhost:8080/t12-b", "page"), None),
                      ("e6", ("e5", "", "terminal"), None),
                      ("e8", ("e7", "http://localhost:8080/t12-c", "page"), None)])
    def run1(st):
        # e6 (the terminal e5 and the page e7) runs once its shell has
        # written its PID file; then e2 is selected, and the run ends once
        # that is arranged.
        if not wait_until(lambda: pid1.exists(), "run 1's shell to start", alive=CURRENT.get("proc")):
            return
        sel = handled(st, "pane", {"type": "select", "row": "e2"})
        if sel:
            logged(lambda e: e["event"] == "arrange" and e["detail"]["selected"] == "e2", "e2 arranged", after=sel["t"])
            # The state at the end is read from the last arrangement:
            # watched 2.8 s from the select (54ff932: 2.7 s to 5.5 s).
            watch_on(sel["t"], 2.8)
    log = steps_run(None, with_setup([("pane", {"type": "pair", "page": "e3", "row": "e2", "side": "left"}),
                                      ("pane", {"type": "pair", "page": "e7", "row": "e6", "side": "right"}),
                                      ("pane", {"type": "move", "row": "e6", "to": 0}),
                                      ("pane", {"type": "select", "row": "e6"})], run1),
                    data_dir=data, extra={"UB_TEST_SHELL": shell_end(pid1, end_fifo())})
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
    # Kept timed: this run checks that nothing happens (no view, request,
    # shell or write), and no event marks that nothing more will; the exit
    # time bounds the observation: 4 s from start-up, as at 54ff932
    # (unchanged).
    log = run_browser(None, ms=4000, data_dir=data, extra={"UB_TEST_SHELL": shell_end(pid2, end_fifo())})
    ev2 = events(log)
    p2 = [e["detail"] for e in ev2 if e["event"] == "pane"]
    a2 = arranges(ev2)
    check("after a relaunch, the pane is told the same rows, sides and order (and titles)",
          p1 and p2 and titled(p2[0]) == titled(p1[-1]) and pane_shape(p2[0]) == [("e6", "e5", "e7"), ("e2", "e3", "e1")],
          (titled(p1[-1]) if p1 else None, titled(p2[0]) if p2 else None))
    check("after a relaunch, no row is selected (the selection isn't saved)",
          p2 and all(not r.get("selected") for r in p2[0].get("rows", [])) and a2 and all(a["selected"] is None for a in a2),
          (p2[:1], a2[:1]))
    check("after a relaunch, nothing is shown, running or focused",
          a2 and all(a["shown"] == [] and a["running"] == [] and a["focus"] is None for a in a2), a2[:1])
    check("after a relaunch, no view is built, no page is asked for, no shell starts",
          not any(e["event"] == "entry-opened" for e in ev2) and server_log() == [] and not pid2.exists(),
          ([e["detail"] for e in ev2 if e["event"] == "entry-opened"], paths(), pid2.exists()))
    check("the relaunch doesn't rewrite navigator.toml", stat1 and file_stat(f) == stat1 and f.read_text() == text1,
          (stat1, file_stat(f)))
    # Control: the sides are the sides on screen, and selecting starts them.
    def run3(st):
        if handled(st, "pane", {"type": "select", "row": "e6"}):
            wait_until(lambda: "/t12-c" in paths() and pid2.exists(), "e7 to be asked for and the shell to start",
                       alive=CURRENT.get("proc"))
    log = steps_run(None, run3, data_dir=data, extra={"UB_TEST_SHELL": shell_end(pid2, end_fifo())})
    a3 = arranges(events(log))
    check("relaunch rows: control: selecting e6 after a relaunch shows e5 on the left and e7 on the right",
          any(a["shown"] == ["e5", "e7"] and isinstance(a["left"], list) and isinstance(a["right"], list)
              and a["left"][0] < a["right"][0] for a in a3), a3[-1:])
    check("relaunch rows: control: then the page loads and the shell starts (its PID file is written)",
          "/t12-c" in paths() and pid2.exists(), (paths(), pid2.exists()))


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
    def drive(st):
        # Each close once what it follows has been seen: both pages asked
        # for, then the first close arranged; the run ends once the second
        # close has stopped its view and the bar has been told.
        if not wait_until(lambda: "/t12-x" in paths() and "/t12-y" in paths(), "both pages to be asked for",
                          alive=CURRENT.get("proc")):
            return
        c1 = handled(st, "pane", {"type": "close", "page": "e3"})
        if not (c1 and logged(lambda e: e["event"] == "arrange", "the arrangement after the first close", after=c1["t"])):
            return
        watch_on(c1["t"], 1.5)  # the left page stays shown: 54ff932's 1.5 s between the closes
        c2 = handled(st, "pane", {"type": "close", "page": "e1"})
        if c2:
            logged(is_event("entry-stopped", entry="e1"), "e1's view stopped", after=c2["t"])
            logged(lambda e: e["event"] == "address", "the bar's state after the last close", after=c2["t"])
            watch_on(c2["t"], 2.0)  # nothing more stopped or shown: 54ff932's close at 4.5 s, exit at 6.5 s
    log = steps_run(None, with_setup([("pane", {"type": "pair", "page": "e3", "row": "e2", "side": "right"}),
                                      ("pane", {"type": "select", "row": "e2"})], drive), data_dir=data)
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


def started():
    """When the latest launch was surely running its event loop: the pane's
    page reporting Ready (a `pane-message` "Ready"), which arrives through
    the event loop and so after Hooks::start set the exit time, if there
    was one. (The first `pane` event can come earlier, from a start URL's
    navigation inside Hooks::start.) A watch counted from here is no
    shorter than the same span counted, as UB_EXIT_AFTER_MS was, from that
    moment."""
    e = logged(lambda e: e["event"] == "pane-message" and e["detail"]["message"] == "Ready",
               "the pane's page ready")
    return e["t"] if e else time.time()


def until_pane(watch, **kw):
    """A run that ends (its exit step) once the pane has been told its rows
    (a `pane` event, sent when the pane's page is ready): everything the
    browser does at launch (the old site-data folder deleted, the content
    rules compiled, the navigator read) is done by then. For the checks
    that nothing else is touched or written, it runs `watch` s from then
    at least (watch_on, from started())."""
    def drive(st):
        watch_on(started(), watch)
    return steps_run(None, drive, **kw)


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
    log = until_pane(3.0, data_dir=data, extra={"UB_TEST_SHELL": BASH})  # 54ff932: 3 s runs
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
    log = until_pane(3.0, data_dir=data, extra={"UB_TEST_SHELL": BASH})  # 54ff932: 3 s runs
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
    log = until_pane(2.5, data_dir=data2, extra={"UB_TEST_SHELL": BASH})  # 54ff932: a 2.5 s run
    check("old site data: control: the launch with a linked site-data runs to its exit",
          any(e["event"] == "exit" for e in events(log)), [])
    check("a site-data link's target outside the data folder is kept",
          (target / "precious").exists() and (target / "precious").read_text() == "keep", tree(target))


def scenario_out_of_range_ids():
    """B12, D31: a navigator.toml holding an id the browser can't continue
    from (the last nine-digit id, whose next is invalid, or one with too
    many digits) is set aside, kept beside the new one, and the browser
    starts with the empty navigator and says so; at the next launch it says
    nothing. Control: a file just below the edge loads. This is also the
    end-to-end check of damaged-file handling in general."""
    def launch(data):
        log = until_pane(3.0, data_dir=data, extra={"UB_TEST_SHELL": BASH})  # 54ff932: 3 s runs
        ev = events(log)
        return ev, [e["detail"] for e in ev if e["event"] == "pane"]

    # Control: the highest id e999999997 loads; no file is set aside.
    data = WORK / f"ids-ok-{time.time_ns()}"
    write_rows(data, [("e2", ("e999999997", "", "terminal"), None)])
    ev, panes = launch(data)
    check("out-of-range ids: control: a file whose highest id is e999999997 loads",
          panes and [r.get("id") for r in panes[-1].get("rows", [])] == ["e2"] and not panes[0].get("notice")
          and not list(data.glob("navigator.toml.damaged-*")), panes[:1])

    # One bad id end to end, then a damaged version-1 file (set aside, no
    # next launch); which files are damaged (rows', right pages', too many
    # digits) is ui.tests.md's damaged_files_are_reported.
    for label, rows in [("the last nine-digit id, as a page's", [("e2", ("e999999999", "", "terminal"), None)]),
                        ("a damaged version-1 file", "version = 1\n[[entry]]\nid = 7\n")]:
        data = WORK / f"ids-{time.time_ns()}"
        if isinstance(rows, str):
            data.mkdir()
            (data / "navigator.toml").write_text(rows)
        else:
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
        if isinstance(rows, str):
            continue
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


def windows_over(wid, since, span):
    """The top-level windows (as top_windows) read now, again at each window
    report the X server makes until `span` s after time `since`, and once
    more then, merged: each window's latest geometry, and every window seen
    at any of the readings, so one that came and went is kept. With the
    main window's full-screen state at the end. For the checks that no other
    window appears and that the main window is as it should be, watched
    over the span 54ff932 gave them (its readings came that long after)."""
    merged = {}

    def sample():
        merged.update(top_windows())
        return False
    sample()
    left = since + span - time.time()
    if left > 0:
        waiting.wait(sample, left, [XCONN])
    sample()
    return merged, full_screen_x(wid)


def screen_rect():
    info = subprocess.run(["xwininfo", "-root"], env=X_ENV, capture_output=True, text=True).stdout
    return (0, 0, *(int(re.search(rf"{k}:\s+(\d+)", info).group(1)) for k in ("Width", "Height")))


FULLSCREEN_WM = ROOT / "tests" / "support" / "fullscreen-wm.py"


@contextlib.contextmanager
def fullscreen_wm():
    """Runs tests/support/fullscreen-wm.py while the block runs: it grants
    a window's request to go full screen, or to leave it, as a window
    manager does (there is none under Xvfb)."""
    wm = subprocess.Popen([sys.executable, str(FULLSCREEN_WM), DISPLAY], stdout=subprocess.PIPE, text=True)
    wm.stdout.readline()  # "ready"
    try:
        yield
    finally:
        wm.terminate()
        wm.wait()


def full_screen_x(wid):
    """Whether the X server has the window full screen: its _NET_WM_STATE
    says so and it covers the screen."""
    return "_NET_WM_STATE_FULLSCREEN" in x_state(wid)["state"] and top_windows().get(int(wid)) == screen_rect()


def window_shot(wid, name):
    """A screenshot of one window as the display shows it, saved as an artifact."""
    ART.mkdir(parents=True, exist_ok=True)
    shot = ART / f"{name}.png"
    subprocess.run(["import", "-window", str(wid), str(shot)], env=X_ENV, capture_output=True)
    return shot


def crop(shot, rect, name):
    """The part `rect` (x, y, width, height) of a shot, saved as an artifact."""
    part = ART / f"{name}.png"
    x, y, w, h = rect
    subprocess.run(["convert", str(shot), "-crop", f"{w}x{h}+{x}+{y}", "+repage", str(part)], capture_output=True)
    return part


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


def fs_states(reps, kind="fs-state"):
    """The page's full-screen states reported, as (t, in, width, height);
    with kind "fs-resize", its resizes, as (t, None, width, height)."""
    from urllib.parse import parse_qs, urlsplit
    out = []
    for t, p in reps:
        if p.startswith(f"/report/{kind}"):
            q = parse_qs(urlsplit(p).query)
            out.append((t, q["in"][0] == "1" if "in" in q else None, int(q["w"][0]), int(q["h"][0])))
    return out


def viewport(reps, a, b):
    """The page's viewport, (width, height), as last reported between times a and b."""
    last = [s for s in fs_states(reps) + fs_states(reps, "fs-resize") if a <= s[0] < b]
    return tuple(max(last)[2:]) if last else None


def fullscreen_run(mode):
    """Loads /fullscreen-keys?mode=<mode> as the only page and clicks it to
    ask for full screen. Then it leaves: by Esc (`plain`, after first
    leaving by a bare `f` and clicking to enter again; `keep`, where the
    page tries to keep full screen) or by the page's own
    document.exitFullscreen() (`exit`). Then (not `keep`) the page is
    clicked where it was. Observes the X server's top-level windows, the
    main window's geometry, state and pixels, the display (OCR) and the
    page's reports, before, during and after."""
    seen = {}

    def drive():
        # Each step once the page and the X server have reported the one
        # before (the page's own reports of its state, and the main window's
        # geometry and _NET_WM_STATE, read again at each window change the X
        # server reports); each screenshot once the screen shows what its
        # check reads (read again at each redraw).
        wid = window_id()
        if not wid or not bar_ready() or not wait_server(lambda p: p.startswith("/report/fs-state?in=0"),
                                                         "the page's first report of its state"):
            return
        seen["main"] = int(wid)
        xdo("mousemove", "--window", wid, "600", "400")
        seen["wins_before"], seen["fs_before"] = top_windows(), full_screen_x(wid)
        seen["shot_before"] = shows(lambda: window_shot(wid, f"fs-{mode}-before"),
                                    lambda sh: (lambda o: "page" in o and "public.test" in o)(ocr(sh)),
                                    "the page's word and the address on screen")
        seen["ocr_before"] = ocr(seen["shot_before"])

        def entered(after, what):
            wait_server(lambda p: p.startswith("/report/fs-state?in=1"), f"the page in full screen ({what})", after=after)
            return wait_until(lambda: full_screen_x(wid), f"the main window full screen ({what})", x=True)

        def left(after, what):
            wait_server(lambda p: p.startswith("/report/fs-state?in=0"), f"the page out of full screen ({what})",
                        after=after)
            return wait_until(lambda: not full_screen_x(wid) and top_windows().get(int(wid)) == seen["wins_before"].get(int(wid)),
                              f"the main window back as before ({what})", x=True)

        def back(name):
            # The window as before: the shot read again at each redraw until
            # it looks as before, the page's word read in it.
            return shows(lambda: window_shot(wid, name),
                         lambda sh: shot_difference(seen["shot_before"], sh) <= SAME_SHOT and "page" in ocr(sh),
                         f"the main window to look as before ({name})")
        seen["t_click"] = time.time()
        xdo("click", "1")
        entered(seen["t_click"], "the click")
        # 54ff932 read these 2 s after the click.
        seen["wins_during"], seen["fs_during"] = windows_over(wid, seen["t_click"], 2.0)
        shot = shows(lambda: window_shot(wid, f"fs-{mode}-during-window"), lambda sh: "page" in ocr(sh),
                     "the page's word in the full-screen window")
        seen["ocr_fs"] = ocr(shot)
        seen["ocr_during"] = root_ocr(f"fs-{mode}-during")
        seen["t_shot"] = time.time()
        if mode == "plain":
            seen["t_f"] = time.time()
            xdo("key", "f")
            left(seen["t_f"], "f")
            # 54ff932 read these 2 s after f.
            seen["wins_after_f"], seen["fs_after_f"] = windows_over(wid, seen["t_f"], 2.0)
            xdo("mousemove", "--window", wid, "600", "400")
            seen["shot_after_f"] = back("fs-plain-after-f")
            seen["ocr_after_f"] = ocr(seen["shot_after_f"])
            seen["t_again"] = time.time()
            xdo("click", "1")
            entered(seen["t_again"], "the click after f")
            seen["fs_again"] = windows_over(wid, seen["t_again"], 2.0)[1]  # 54ff932: 2 s after the click
        seen["t_leave"] = time.time()
        if mode == "exit":
            # The page leaves by its own exitFullscreen() on the key x, sent
            # once the display has been read in full screen.
            xdo("key", "x")
            hit = wait_server(lambda p: p == "/report/fs-exit", "the page's exitFullscreen()", after=seen["t_leave"])
            seen["t_leave"] = hit["t"] if hit else time.time()
        elif mode == "self":
            # First an ordinary key, x: WebKit leaves full screen only on Esc,
            # f and F, before the page sees them, so x reaches the page (its
            # report says it was still in full screen) and the window stays
            # full screen. Then, with no user action, the page leaves by its
            # own exitFullscreen(): the server answers the page's hold, which
            # the harness lets go now that it has read the display.
            seen["t_x"] = time.time()
            xdo("key", "x")
            seen["x_seen"] = wait_server(lambda p: p.startswith("/report/fs-key?k=x&"), "the key x to reach the page",
                                         after=seen["t_x"])
            # The window must stay full screen after x, which no event can
            # show it will: it is watched for 1 s from the page's report
            # (each window report the X server makes, and the state at the
            # end), so a leave WebKit made after the page saw the key would
            # be seen before the hold is let go.
            seen["fs_after_x"] = windows_over(wid, seen["x_seen"]["t"] if seen["x_seen"] else time.time(), 1.0)[1]
            seen["t_leave"] = seen["t_release"] = time.time()
            direct_get(f"http://127.0.0.1:8080/release/{hold}")
            hit = wait_server(lambda p: p.startswith("/report/fs-exit?by=hold"), "the page's exitFullscreen(), on its own",
                              after=seen["t_leave"])
            seen["t_leave"] = hit["t"] if hit else time.time()
        else:
            xdo("key", "Escape")
        if mode == "keep":
            # After Esc the page keeps asking to go full screen again, and
            # must stay out of it: read 3 s from Esc (54ff932: 3 s).
            watch_on(seen["t_leave"], 3.0)
        else:
            left(seen["t_leave"], "leaving")
        # 54ff932 read these 3 s after Esc (or the page's exit).
        seen["wins_after"], seen["fs_after"] = windows_over(wid, seen["t_leave"], 3.0)
        xdo("mousemove", "--window", wid, "600", "400")
        seen["shot_after"] = back(f"fs-{mode}-after")
        seen["ocr_after"] = ocr(seen["shot_after"])
        seen["t_click_after"] = time.time()
        if mode != "keep":
            xdo("click", "1")
            wait_server(lambda p: p == "/report/fs-click", "the click after leaving to reach the page",
                        after=seen["t_click_after"])
        seen["t_end"] = time.time()
        # The page is never loaded again, and (keep) never back in full
        # screen after Esc: watched to 34 s from start-up (started()) and
        # 28.7 s from leaving (54ff932: a 34 s run, left at 5.3 s or later),
        # whichever ends later.
        watch_on(started(), 34.0)
        watch_on(seen["t_leave"], 28.7)

    reset_server_log()
    hold = f"fs-self-{time.time_ns()}"
    extra = f"&hold={hold}" if mode == "self" else ""
    try:
        with fullscreen_wm():
            st = Steps()
            run_browser(f"https://public.test:8443/fullscreen-keys?mode={mode}{extra}", during=drive, steps=st)
    finally:
        if mode == "self":
            direct_get(f"http://127.0.0.1:8080/release/{hold}")
    seen["reports"] = fs_reports()
    return seen


def left_as_before(label, wins_before, wins_after, fs_after, main, shot_before, shot_after, ocr_after, entered):
    """The checks after leaving full screen: the main window is no longer
    full screen, is the only window, has its geometry back, and looks as
    before, the page's word read in it."""
    check(f"{label}: the main window is no longer full screen, and has its geometry back",
          entered and not fs_after and list(wins_after) == [main] and wins_after.get(main) == wins_before.get(main),
          (fs_after, wins_before, wins_after))
    diff = shot_difference(shot_before, shot_after) if entered else 1.0
    check(f"{label}: the main window looks as before, the page drawn in its place "
          f"(its word read there, {diff:.4f} of pixels differ)",
          entered and "page" in ocr_after and diff <= SAME_SHOT, ocr_after[:200])


def scenario_fullscreen():
    """D20, D66 on Linux: a page may go full screen, asked on a click. As
    WebKitGTK does, the main window itself goes full screen and shows only
    that page: no second window, and nothing of ours (no bar, no notice, no
    exit button). Leaving is WebKitGTK's: Esc, even when the page cancels
    the key and asks again, a bare `f` (webkitWebViewBaseKeyPressEvent
    leaves on Esc, f and F before the page sees the key), or the page's own
    exitFullscreen(), on the user's key x (`exit`) or with no user action
    (`self`, when the server answers the page's held request); an
    ordinary key, x, reaches the page and doesn't leave. The main window then comes back exactly as before,
    the same page in it, still working. macOS follows its own engine (D66:
    WebKit's own full-screen window), which can't be run here.

    Observed from outside under Xvfb: the X server's top-level windows,
    the main window's geometry and _NET_WM_STATE, screenshots (OCR and
    pixels), and the page's own reports (document.fullscreenElement, its
    viewport, the clicks it sees, its load). There is no window manager, so
    tests/support/fullscreen-wm.py grants the window's requests as one
    would."""
    for mode in ["plain", "keep", "exit", "self"]:
        r = fullscreen_run(mode)
        reps = r["reports"]
        t_click, t_leave = r.get("t_click"), r.get("t_leave")
        if r.get("t_end") is None:
            check(f"full screen ({mode}): control: the run reached its end", False, {k: r.get(k) for k in ("main", "t_click", "t_leave")})
            continue
        main = r["main"]
        states = fs_states(reps)
        before = [s for s in states if s[0] < t_click]
        during = [s for s in states if t_click <= s[0] < r.get("t_f", t_leave)]
        after = [s for s in states if t_leave <= s[0] < r["t_click_after"]]
        print(f"     full screen ({mode}): reports {[p for _, p in reps]}")
        print(f"     full screen ({mode}): windows before {r['wins_before']}, during {r['wins_during']}, after {r['wins_after']}")
        check(f"full screen ({mode}): control: the page loaded, not in full screen",
              before and not before[-1][1], before)
        check(f"full screen ({mode}): control: before the click the X server shows one top-level window, "
              f"the browser's, not full screen", list(r["wins_before"]) == [main] and not r["fs_before"], r["wins_before"])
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
        check(f"full screen ({mode}): no second top-level window appears", list(r["wins_during"]) == [main], r["wins_during"])
        check(f"full screen ({mode}): the main window goes full screen", r["fs_during"], r["wins_during"])
        size = viewport(reps, t_click, r["t_shot"])
        check(f"full screen ({mode}): the page fills the main window: its word is read there, and its viewport is "
              f"the window's size", entered and "page" in r["ocr_fs"] and r["wins_during"].get(main)
              and size == r["wins_during"][main][2:], (size, r["wins_during"].get(main)))
        # The display is read while the page is still full screen (no
        # state out of it before the shot), and the page's word is read in it.
        check(f"full screen ({mode}): nothing of ours is shown in full screen: no bar, no notice or exit button",
              entered and "page" in r["ocr_fs"] and "public.test" not in r["ocr_fs"]
              and "page" in r["ocr_during"] and not any(not s[1] for s in during if s[0] < r["t_shot"])
              and "esc" not in r["ocr_during"] and "exit" not in r["ocr_during"], r["ocr_during"][:300])
        if mode == "plain":
            t_f, t_again = r["t_f"], r["t_again"]
            out_f = [s for s in states if t_f <= s[0] < t_again]
            check("full screen (plain, Linux): a bare f leaves full screen, as Esc does",
                  entered and out_f and not out_f[-1][1], out_f)
            left_as_before("full screen (plain): after f", r["wins_before"], r["wins_after_f"], r["fs_after_f"], main,
                           r["shot_before"], r["shot_after_f"], r["ocr_after_f"], entered)
            again = [s for s in states if t_again <= s[0] < t_leave]
            check("full screen (plain): control: after f, a click there reaches the page and enters full screen "
                  "again before Esc", any(p == "/report/fs-click" for t, p in reps if t_again <= t < t_leave)
                  and any(s[1] for s in again) and r["fs_again"], again)
            entered = entered and any(s[1] for s in again)
        if mode == "exit":
            check("full screen (exit): control: the page called document.exitFullscreen()",
                  any(p == "/report/fs-exit" for _, p in reps), [p for _, p in reps])
        if mode == "self":
            t_x = r.get("t_x")
            x_states = [s for s in states if t_x is not None and t_x <= s[0] < t_leave]
            check("full screen (self): an ordinary key, x, reaches the page in full screen and the browser stays full "
                  "screen", entered and bool(r.get("x_seen")) and r["x_seen"]["path"].endswith("&in=1")
                  and r.get("fs_after_x") and not any(not s[1] for s in x_states),
                  ((r.get("x_seen") or {}).get("path"), r.get("fs_after_x"), x_states))
            # Only the first: the click after leaving enters full screen
            # again, and that entry's hold, already let go, is answered at
            # once, so a second report follows the user's click.
            first_exit = next((p for _, p in reps if p.startswith("/report/fs-exit?by=hold")), None)
            exit_t = next((t for t, p in reps if p.startswith("/report/fs-exit?by=hold")), None)
            check("full screen (self): control: the page called document.exitFullscreen() with no user action "
                  "(the server answered its hold, let go after x and before the next click)",
                  first_exit == "/report/fs-exit?by=hold&r=go" and exit_t is not None and r.get("t_release") is not None
                  and r["t_release"] <= exit_t < r["t_click_after"], (first_exit, exit_t, [p for _, p in reps]))
        how = "the page's exitFullscreen()" if mode in ("exit", "self") else "Esc"
        check(f"full screen ({mode}): {how} leaves full screen", entered and after and not after[-1][1], after)
        left_as_before(f"full screen ({mode}): after {how}", r["wins_before"], r["wins_after"], r["fs_after"], main,
                       r["shot_before"], r["shot_after"], r["ocr_after"], entered)
        loads = [p for _, p in reps if p == "/report/fs-load"]
        check(f"full screen ({mode}): it is the same page, not loaded again", len(loads) == 1, loads)
        if mode != "keep":
            check(f"full screen ({mode}): after leaving, the page still works: a click there reaches it",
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


def late_reports(name, a=None):
    """The /fs-delayed page `name`'s reports at or after time a, as paths."""
    return [e["path"] for e in server_log() if e["path"].startswith("/report/fsd-") and f"n={name}" in e["path"]
            and (a is None or e["t"] >= a)]


def late_run(case):
    """A page asks for full screen 1.5 s after the user's click on it. The
    cases: `shown` (control: nothing else happens), `hidden` (the user
    selects another row before the request, by a click on it in the pane,
    which is open in this case), `pair-focused` (control: the page is a
    pair's left, focused), `pair-unfocused` (the user clicks the pair's
    other page before the request). The user's action comes once the page
    has reported the click (its 1.5 s timer has started), and is handled
    before the request. Once the page has reported what came of its
    request, the top-level windows and whether the main window is full
    screen are read, and Esc is pressed. Returns what was observed."""
    pair = case.startswith("pair")
    data = WORK / f"late-{case}-{time.time_ns()}"
    if pair:
        write_rows(data, [("e2", ("e1", "https://public.test:8443/fs-delayed?n=A", "page"),
                           ("e3", "http://localhost:8080/bright?n=R", "page"))])
    else:
        write_rows(data, [("e2", ("e1", "https://public.test:8443/fs-delayed?n=A", "page"), None),
                          ("e4", ("e3", "http://localhost:8080/bright?n=R", "page"), None)])
    steps = [("pane", {"type": "select", "row": "e2"})]
    if case == "hidden":
        steps.append(("bar", {"type": "toggle-pane"}))
    seen = {}
    before = set(WORK.glob("events-*.log"))

    def drive():
        wid = window_id()
        if not (wid and wait_for(before, loaded("e1"), "e1 to load") and (not pair or wait_for(before, loaded("e3"), "e3 to load"))):
            return
        shown = ["e1", "e3"] if pair else ["e1"]
        arr = wait_for(before, lambda e: e["event"] == "arrange" and e["detail"]["shown"] == shown
                       and (case != "hidden" or e["detail"]["pane"] is True), "the page shown")
        if not arr:
            return
        seen["main"] = int(wid)
        left, right = arr["detail"]["left"], arr["detail"]["right"]
        if not isinstance(left, list):
            return
        seen["t_click"] = time.time()
        xdo("mousemove", "--window", wid, str(left[0] + 100), str(left[1] + 200), "click", "1")
        clicked = wait_server(lambda p: p == "/report/fsd-clicked?n=A", "the page to report the click",
                              after=seen["t_click"])
        if clicked and case == "hidden":
            # Row e4, the pane's second row (PANE_FIRST_ENTRY, 40 px down: inside it, see there).
            seen["t_select"] = time.time()
            xdo("mousemove", "--window", wid, PANE_FIRST_ENTRY[0], str(int(PANE_FIRST_ENTRY[1]) + 40), "click", "1")
            wait_for(before, lambda e: e["event"] == "arrange" and e["detail"]["selected"] == "e4",
                     "the click in the pane to select row e4", after=seen["t_select"])
        if clicked and case == "pair-unfocused" and isinstance(right, list):
            seen["t_click_other"] = time.time()
            xdo("mousemove", "--window", wid, str(right[0] + 100), str(right[1] + 200), "click", "1")
            wait_for(before, is_event("focus", page="e3"), "the click to focus e3", after=seen["t_click_other"])
        # What came of the request, as the page reports it.
        outcome = wait_server(lambda p: p in ("/report/fsd-granted?n=A", "/report/fsd-refused?n=A"),
                              "the page to report what came of its request", after=seen["t_click"])
        if outcome and outcome["path"] == "/report/fsd-granted?n=A":
            wait_until(lambda: full_screen_x(wid), "the main window full screen", x=True)
        # Read over 3 s from the click (54ff932: clicked at 4 s, read at 7 s):
        # nothing may go full screen in the refused cases.
        seen["wins"], seen["fs"] = windows_over(wid, seen["t_click"], 3.0)
        t = time.time()
        xdo("key", "Escape")
        if outcome and outcome["path"] == "/report/fsd-granted?n=A":
            wait_server(lambda p: p == "/report/fsd-state?in=0&n=A", "the page out of full screen after Esc", after=t)
            wait_until(lambda: not full_screen_x(wid), "the main window out of full screen", x=True)
        seen["wins_after"], seen["fs_after"] = windows_over(wid, t, 2.0)  # 54ff932: 2 s after Esc
        # A refused request must stay refused (no grant, no full screen in
        # the page's reports): watched 9 s from the click (54ff932: clicked
        # at 4 s, exit at 13 s).
        watch_on(seen["t_click"], 9.0)

    reset_server_log()
    with fullscreen_wm():
        log = steps_run(None, with_setup(steps, drive, takes_steps=False), data_dir=data)
    seen["events"] = events(log)
    seen["reports"] = late_reports("A")
    return seen


def scenario_fullscreen_focus():
    """Simplify T6 review, D20: only the page that is shown and focused may
    go full screen. A page asks 1.5 s after a click (WebKit still grants
    that); if by then its row is no longer shown, or the user has clicked
    the pair's other page, the request is refused: the page sees no full
    screen (an error), and the main window doesn't go full screen.
    Controls: the same request with nothing in between is granted, the
    main window full screen, and Esc leaves it."""
    for case in ["shown", "hidden", "pair-focused", "pair-unfocused"]:
        r = late_run(case)
        reps = r["reports"]
        t_click = r.get("t_click")
        print(f"     late full screen ({case}): reports {reps}")
        print(f"     late full screen ({case}): windows once the request was answered {r.get('wins')}, "
              f"after Esc {r.get('wins_after')}")
        check(f"late full screen ({case}): control: the run reached the click, and the page saw it",
              t_click is not None and "/report/fsd-clicked?n=A" in reps, reps)
        if t_click is None:
            continue
        ev, main = r["events"], r["main"]
        granted = "/report/fsd-granted?n=A" in reps
        entered = "/report/fsd-state?in=1&n=A" in reps
        if case in ("shown", "pair-focused"):
            check(f"late full screen ({case}): control: the shown, focused page's late request is granted, "
                  f"the main window full screen, no second window", granted and entered and r["fs"]
                  and list(r["wins"]) == [main], (reps, r["wins"]))
            check(f"late full screen ({case}): control: Esc leaves, the main window no longer full screen",
                  "/report/fsd-state?in=0&n=A" in reps and not r["fs_after"], (reps, r["wins_after"]))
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
        check(f"after {what} request, nothing goes full screen (the main window is the only one, not full screen)",
              list(r["wins"]) == [main] and not r["fs"], r["wins"])


def scenario_fullscreen_restore():
    """D66 on Linux, Simplify T6 review: a page of a pair goes full screen
    in the main window, which shows only it: no bar, no pane, not the
    pair's other page. Leaving puts the main window back exactly: the pair,
    the pane open, the focus on the left, the right dimmed, the divider
    dragged off the middle, all observed in its pixels. Then (below) a
    terminal in another row ends by itself while the page is full screen."""
    data = WORK / f"fs-restore-{time.time_ns()}"
    write_rows(data, [("e2", ("e1", "https://public.test:8443/fullscreen-keys", "page"),
                       ("e3", "http://localhost:8080/bright?n=R", "page"))])
    seen = {}
    before = set(WORK.glob("events-*.log"))

    def drive():
        # As fullscreen_run: each step once what it follows is reported.
        start = divider_start(before)
        if not start or start[2] is None:
            return
        wid, origin, x = start
        rec = {"origin": origin, "moves": []}
        # The pane is open, so the split isn't split_at(x): the drag is
        # done once the browser has arranged the pair off the middle.
        t = time.time()
        pointer_drag([x, x - 60, x - 120, x - 160], 400, rec, follows=False)
        moved = wait_for(before, lambda e: e["event"] == "arrange" and e["detail"]["shown"] == ["e1", "e3"]
                         and isinstance(e["detail"]["left"], list) and isinstance(e["detail"]["right"], list)
                         and abs(e["detail"]["left"][2] - e["detail"]["right"][2]) > 40, "the split dragged", after=t)
        seen["before"] = moved["detail"] if moved else None
        left = seen["before"]["left"] if seen["before"] else None
        if not isinstance(left, list):
            return
        main = seen["main"] = int(wid)
        point = (str(left[0] + 100), str(left[1] + 200))
        xdo("mousemove", "--window", wid, *point)
        seen["wins_before"] = top_windows()
        seen["shot_before"] = shows(lambda: window_shot(wid, "fs-restore-before"),
                                    lambda sh: (lambda o: all(w in o for w in ("page", "public.test", "bright")))(ocr(sh)),
                                    "the page's word, the address and the pane on screen")
        seen["ocr_before"] = ocr(seen["shot_before"])
        seen["t_click"] = time.time()
        xdo("click", "1")
        wait_server(lambda p: p.startswith("/report/fs-state?in=1"), "the page in full screen", after=seen["t_click"])
        wait_until(lambda: full_screen_x(wid), "the main window full screen", x=True)
        seen["wins"], seen["fs"] = windows_over(wid, seen["t_click"], 2.0)  # 54ff932: 2 s after the click
        seen["ocr_during"] = ocr(shows(lambda: window_shot(wid, "fs-restore-during"), lambda sh: "page" in ocr(sh),
                                       "the page's word in the full-screen window"))
        seen["t_esc"] = time.time()
        xdo("key", "Escape")
        wait_server(lambda p: p.startswith("/report/fs-state?in=0"), "the page out of full screen", after=seen["t_esc"])
        wait_until(lambda: not full_screen_x(wid) and top_windows().get(main) == seen["wins_before"].get(main),
                   "the main window back as before", x=True)
        seen["wins_after"], seen["fs_after"] = windows_over(wid, seen["t_esc"], 2.0)  # 54ff932: 2 s after Esc
        xdo("mousemove", "--window", wid, *point)
        seen["shot_after"] = shows(lambda: window_shot(wid, "fs-restore-after"),
                                   lambda sh: shot_difference(seen["shot_before"], sh) <= SAME_SHOT and "page" in ocr(sh),
                                   "the main window to look as before")
        seen["ocr_after"] = ocr(seen["shot_after"])

    reset_server_log()
    with fullscreen_wm():
        steps_run(None, with_setup([("bar", {"type": "toggle-pane"}), ("pane", {"type": "select", "row": "e2"})], drive, takes_steps=False),
                  data_dir=data)
    b = seen.get("before")
    states = fs_states(fs_reports())
    t_click, t_esc, main = seen.get("t_click"), seen.get("t_esc"), seen.get("main")
    print(f"     restore: before {b}\n     restore: reports {[p for _, p in fs_reports()]}")
    print(f"     restore: OCR before {seen.get('ocr_before', '')[:200]!r}, during {seen.get('ocr_during', '')[:200]!r}")
    ok_before = b and b["pane"] and b["shown"] == ["e1", "e3"] and b["focus"] == "e1" and b["dimmed"] == "e3" \
        and isinstance(b["left"], list) and isinstance(b["right"], list) and abs(b["left"][2] - b["right"][2]) > 40
    check("restore: control: before full screen, a pair with the pane open, left focused, right dimmed, "
          "the divider off the middle", ok_before, b)
    # Control: OCR reads the bar (the address) and the pane (the right
    # page's title) before full screen.
    check("restore: control: OCR reads the page's word, the address and the pane before full screen",
          all(w in seen.get("ocr_before", "") for w in ("page", "public.test", "bright")), seen.get("ocr_before", "")[:200])
    entered = t_click is not None and any(s[1] for s in states if t_click <= s[0] < t_esc)
    size = viewport(fs_reports(), t_click, t_esc) if entered else None
    check("restore: the left page goes full screen in the main window, no second window, and fills it",
          entered and seen["fs"] and list(seen["wins"]) == [main] and size == seen["wins"][main][2:],
          (size, seen.get("wins")))
    check("restore: in full screen only the page shows: its word is read, not the bar, the pane or the other page",
          entered and "page" in seen["ocr_during"]
          and not any(w in seen["ocr_during"] for w in ("public.test", "bright", "esc")), seen.get("ocr_during", "")[:200])
    check("restore: control: Esc left full screen", entered and states and not states[-1][1], states)
    if entered:
        left_as_before("restore: after Esc", seen["wins_before"], seen["wins_after"], seen["fs_after"], main,
                       seen["shot_before"], seen["shot_after"], seen["ocr_after"], entered)

    # A terminal in another row (selected first, so its shell runs) ends
    # by itself about 6 s in, while the page is full screen. The page stays
    # filling the window, with no resize to its old place; after Esc the
    # layout is the pair's as before, and the pane lists no terminal.
    data = WORK / f"fs-layout-{time.time_ns()}"
    write_rows(data, [("e2", ("e1", "https://public.test:8443/fullscreen-keys", "page"),
                       ("e3", "http://localhost:8080/bright?n=R", "page")),
                      ("e5", ("e4", "", "terminal"), None)])
    pf, fifo = WORK / f"pid-{time.time_ns()}", end_fifo()
    seen = {}
    before = set(WORK.glob("events-*.log"))

    def drive_layout():
        # The terminal's shell is told to end once the page is full screen.
        wid = window_id()
        if not (wid and wait_for(before, loaded("e1"), "e1 to load") and wait_for(before, loaded("e3"), "e3 to load")):
            return
        main = seen["main"] = int(wid)
        sel = wait_for(before, lambda e: e["event"] == "arrange" and e["detail"]["selected"] == "e2"
                       and e["detail"]["shown"] == ["e1", "e3"], "the pair e1 | e3 shown")
        if not sel:
            return
        b = seen["before"] = sel["detail"]
        if not isinstance(b["left"], list):
            return
        pid = shell_pid(pf)
        xdo("mousemove", "--window", wid, str(b["left"][0] + 100), str(b["left"][1] + 200))
        seen["wins_before"] = top_windows()
        seen["shot_before"] = shows(lambda: window_shot(wid, "fs-layout-before"), lambda sh: "page" in ocr(sh),
                                    "the pair on screen, the page's word read")
        seen["t_click"] = time.time()
        xdo("click", "1")
        wait_server(lambda p: p.startswith("/report/fs-state?in=1"), "the page in full screen", after=seen["t_click"])
        if wait_until(lambda: full_screen_x(wid), "the main window full screen", x=True):
            seen["t_entered"] = time.time()
        if pid:
            end_shell(fifo, pid)
        wait_for(before, lambda e: e["event"] == "shell-exited" and e["detail"]["entry"] == "e4",
                 "the terminal's shell to end")
        # The page stays full screen, filling the window, with no resize to
        # its old place: watched 1 s from the shell's end (54ff932: 1 s) and
        # 3.7 s from the click (54ff932: clicked at 3.8 s or later, the shell
        # ended near 6.5 s, Esc 1 s after).
        watch_on(time.time(), 1.0)
        seen["wins"], seen["fs"] = windows_over(wid, seen["t_click"], 3.7)
        seen["t_esc"] = time.time()
        xdo("key", "Escape")
        wait_server(lambda p: p.startswith("/report/fs-state?in=0"), "the page out of full screen", after=seen["t_esc"])
        wait_until(lambda: not full_screen_x(wid) and top_windows().get(main) == seen["wins_before"].get(main),
                   "the main window back as before", x=True)
        seen["wins_after"], seen["fs_after"] = windows_over(wid, seen["t_esc"], 2.5)  # 54ff932: 2.5 s after Esc
        xdo("mousemove", "--window", wid, str(b["left"][0] + 100), str(b["left"][1] + 200))
        w, h = seen["wins_before"][main][2:]
        rest = (b["area"][0], 0, w - b["area"][0], h)
        seen["shot_after"] = shows(lambda: window_shot(wid, "fs-layout-after"),
                                   lambda sh: shot_difference(crop(seen["shot_before"], rest, "fs-layout-before-rest"),
                                                              crop(sh, rest, "fs-layout-after-rest")) <= SAME_SHOT,
                                   "the bar and the pair to look as before")

    reset_server_log()
    with fullscreen_wm():
        log = steps_run(None, with_setup([("bar", {"type": "toggle-pane"}), ("pane", {"type": "select", "row": "e5"}),
                                          ("pane", {"type": "select", "row": "e2"})], drive_layout, takes_steps=False),
                        data_dir=data, extra={"UB_TEST_SHELL": shell_end(pf, fifo)})
    ev, reps = events(log), fs_reports()
    states, sizes = fs_states(reps), fs_states(reps, "fs-resize")
    t_click, t_esc, main, b = seen.get("t_click"), seen.get("t_esc"), seen.get("main"), seen.get("before")
    # From when the main window was seen full screen (the click's change
    # into it is over), to Esc.
    t_entered = seen.get("t_entered")
    print(f"     layout: reports {[p for _, p in reps]}\n     layout: windows during {seen.get('wins')}, "
          f"after {seen.get('wins_after')}")
    ended = [e["t"] for e in ev if e["event"] == "shell-exited" and e["detail"]["entry"] == "e4"]
    check("layout: control: the terminal's shell ended by itself while the page was full screen",
          t_click and any(t_click < t < t_esc for t in ended)
          and any(s[1] for s in states if t_click <= s[0] < min(ended)), (ended, states))
    full = seen.get("wins", {}).get(main)
    check("layout: when the terminal ends, the page stays full screen, filling the main window",
          t_entered and seen.get("fs") and not any(not s[1] for s in states if t_entered <= s[0] < t_esc), states)
    off = [s for s in sizes if t_entered and t_entered <= s[0] < t_esc and s[2:] != (full or ())[2:]]
    check("layout: the full-screen page sees no resize to its old place (its viewport stays the window's)",
          t_entered and full and not off, (full, off))
    check("layout: control: Esc left full screen", t_esc and states and not states[-1][1], states)
    panes = [e["detail"] for e in ev if e["event"] == "pane" and t_esc and e["t"] >= t_esc - 5]
    check("layout: after Esc the pane lists the pair's row and not the ended terminal's",
          panes and [x.get("id") for x in panes[-1].get("rows", [])] == ["e2"], panes[-1:])
    if t_esc and isinstance(b and b.get("area"), list):
        # The pane lost a row, so the claim is the rest of the window: the
        # bar and the pair, from the pane's right edge.
        w, h = seen["wins_before"][main][2:]
        rest = (b["area"][0], 0, w - b["area"][0], h)
        diff = shot_difference(crop(seen["shot_before"], rest, "fs-layout-before-rest"),
                               crop(seen["shot_after"], rest, "fs-layout-after-rest"))
        check(f"layout: after Esc the bar and the pair look as before, the page drawn on its side "
              f"({diff:.4f} of pixels differ)", not seen["fs_after"] and diff <= SAME_SHOT
              and "page" in ocr(seen["shot_after"]), seen["wins_after"])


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


def wait_server(pred, what, timeout=WAIT, after=None):
    """Waits for a request in the server's log (at or after time `after`, if
    given) whose path matches `pred`, and returns its entry; None, with a
    failed check naming `what`, if none comes. The log is read again each
    time the run folder changes, the server's log included."""
    return wait_until(lambda: next((e for e in server_log() if pred(e["path"]) and (after is None or e["t"] >= after)),
                                   None), what, timeout, alive=CURRENT.get("proc"))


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
        """Seeds the clipboard: xclip is given the text and, once the X
        server reports the clipboard's owner changed to another window
        (XFixes), a read must give the text back; returns whether it did."""
        self.stop()
        old = XCONN.clipboard_owner()
        self.owner = subprocess.Popen(["xclip", "-selection", "clipboard", "-quiet", "-i"], env=XENV,
                                      stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                      stderr=subprocess.DEVNULL)
        self.owner.stdin.write(text.encode())
        self.owner.stdin.close()
        owned = wait_until(lambda: XCONN.clipboard_owner() not in (0, old), "xclip to own the clipboard",
                           x=True, pids=[self.owner.pid])
        return bool(owned) and self.read() == text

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
            wait_proc(self.owner, "xclip")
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
        # The click once the page has loaded; the keys once the chooser is
        # on screen and has the focus (xdotool's --sync waits for the X
        # server to report it); the last reading once the page has reported
        # the file and the X server no longer shows the chooser.
        if not window_id() or not wait_server(lambda p: p == "/upload", "the upload page to be asked for") \
                or not logged(loaded("e1"), "the upload page to load"):
            return
        seen["before"] = visible_windows()
        click_page()
        found = wait_until(lambda: xdo("search", "--onlyvisible", "--name", "^Select File$").split(),
                           "the file chooser on screen", x=True)
        if not found:
            return
        c = seen["chooser"] = found[0]
        seen["windows"] = visible_windows()
        xdo("windowfocus", "--sync", c)
        xdo("key", "ctrl+l")
        xdo("type", "--delay", "20", str(f))  # --delay: input pacing, not a wait
        # The chooser checks the typed file by itself, and its Open button
        # (and Return) works only once it has: wait for the button to be
        # drawn enabled, its label dark (disabled, it is grey), at its
        # place 24 px above the chooser's bottom, 25 to 75 px from its right.
        m = re.search(r"Geometry: (\d+)x(\d+)", xdo("getwindowgeometry", c))
        if m:
            w, h = int(m.group(1)), int(m.group(2))
            label = [(w - 75 + i, h - 30 + j) for i in range(0, 50, 2) for j in range(0, 12, 2)]
            wait_until(lambda: min((sum(p) / 3 for p in XCONN.rgb(c, label) if p), default=255) < 80,
                       "the file chooser's Open button enabled", x=True)
        screenshot("upload-chooser")
        xdo("key", "Return")
        wait_server(lambda p: p.startswith("/report/upload?") or p == "/report/upload-none", "the page's report of the file")
        wait_until(lambda: "Select File" not in visible_windows(), "the file chooser to close", x=True)
        seen["after"] = visible_windows()
    # The chooser starts in the folder the browser runs in, as GTK's
    # startup-mode 'cwd' setting says, rather than in its Recent view:
    # switching from Recent to a folder, which Ctrl+L does, finishes later,
    # and loses the first keys typed meanwhile, with nothing to say when it
    # has finished.
    cfg = WORK / f"gsettings-{time.time_ns()}"
    (cfg / "glib-2.0" / "settings").mkdir(parents=True)
    (cfg / "glib-2.0" / "settings" / "keyfile").write_text("[org/gtk/settings/file-chooser]\nstartup-mode='cwd'\n")
    run_browser("https://public.test:8443/upload", during=drive, stop_after=True,
                extra={"GSETTINGS_BACKEND": "keyfile", "XDG_CONFIG_HOME": str(cfg)})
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
        # "Before" once the page has loaded; "after" once the page has
        # reported every result (on load and its timer, its own click, or
        # the real click) and, if a write succeeded, once the X server
        # reports the clipboard has a new owner.
        ran = window_id() and wait_server(lambda p: p.startswith("/report/clip-ran"), "the clip page's script")
        if not ran or not logged(loaded("e1"), "the clip page to load"):
            return
        watch_on(ran["t"], 1.0)  # "before" 1 s after the page's script ran, as 54ff932 read it
        owner = XCONN.clipboard_owner()
        seen["before"] = clip.read()
        t_before = time.time()
        if when == "click":
            click_page()
        if when == "key":
            # A real key press, with no click: the pointer is moved over the
            # page (a move is no user action) and a key typed.
            wid = window_id()
            xdo("mousemove", "--window", wid, "600", "400")
            xdo("key", "k")
        tags = {"click": ["click"], "load": ["load", "timer"], "synthetic": ["synthetic"], "key": ["key"]}[when]
        want = {(t, o) for t in tags for o in ops.split(",")}
        if wait_until(lambda: want <= {(q.get("tag"), q.get("op")) for _, q in reports("clip-result")},
                      f"the page's results ({', '.join(tags)})", alive=CURRENT.get("proc")):
            # The page sets its title once it has tried its last write; the
            # browser's process hears of it after any write the page asked it
            # for, so once the pane is told the title, a write that was let
            # through has been made (refused or not, this is what the
            # "after" reading waits for, rather than a time).
            logged(lambda e: e["event"] == "pane" and any(p.get("title") == f"clip-done-{tags[-1]}"
                                                          for p in pane_pages(e["detail"])),
                   "the page's title after its last write")
            if any(q.get("op") in ("write", "exec") and q.get("r") in ("ok", "true") for _, q in reports("clip-result")):
                wait_until(lambda: XCONN.clipboard_owner() not in (0, owner), "the clipboard's new owner", x=True)
        # "After" no sooner than 54ff932 read it: 1.5 s from the click's
        # result, or 2.5 s from "before" (past the page's 1.5 s timer), and
        # (synthetic) 1.5 s from the page's own click.
        if when in ("click", "key"):
            got = wait_server(lambda p: p.startswith("/report/clip-result"), "the click's result", after=t_before)
            watch_on(got["t"] if got else t_before, 1.5)
        else:
            watch_on(t_before, 2.5)
        if when == "synthetic":
            got = wait_server(lambda p: p.startswith("/report/clip-synthetic-click"), "the page's own click")
            if got:
                watch_on(got["t"], 1.5)
        seen["after"] = clip.read()
    run_browser(f"https://public.test:8443/clip?do={ops}&when={when}", during=drive, stop_after=True)
    clip.stop()
    results_ = [q for p, q in reports("clip-result")]
    ran = [q for p, q in reports("clip-ran")]
    clicked = any(p == "/report/clip-clicked" for p, _ in reports("clip-clicked"))
    check(f"clipboard {label}: control: the page's script ran", len(ran) == 1, ran)
    check(f"clipboard {label}: control: the seeded text was on the system clipboard before the browser started",
          seen["seeded"], seen)
    if when in ("click", "synthetic", "key"):
        check(f"clipboard {label}: control: ... and still there just before the click or key press",
              seen.get("before") == seed, seen)
    if when == "click":
        check(f"clipboard {label}: control: the click reached the page", clicked, reports(""))
    if when == "key":
        keys = [q for p, q in reports("clip-key")]
        check(f"clipboard {label}: control: the key press reached the page, trusted, and no click did",
              keys == [{"key": "k", "trusted": "true"}] and not clicked, (keys, clicked))
    if when == "synthetic":
        synth = [q for p, q in reports("clip-synthetic-click")]
        check(f"clipboard {label}: control: the page's own button.click() ran its click handler, untrusted",
              synth == [{"trusted": "false"}], synth)
    return seen, results_


def scenario_clipboard():
    """M5, behaviours 2 and 3, as D122 words them (it changes D95): a page
    changes the system clipboard only during the user's own action, as the
    engine's user activation decides (a real click, and a real key press
    too), and never reads it without a paste.

    The clipboard is seeded by xclip before each run and read by xclip
    during it, from outside the browser; the page reports each outcome to
    the server. Eight runs: writeText on a click, execCommand('copy') on a
    click, both on load and on a timer (no click), both from the page's own
    button.click() (a click event that is not a user gesture), writeText
    on a real key press with no click, execCommand('copy') on one, and
    readText and execCommand('paste') with and without a click.

    readText without a click documents WebKit: it stays refused even with
    wry's clipboard option on (javascript-can-access-clipboard), so no
    browser setting seen so far makes it fail."""
    clip = Clipboard()
    try:
        # 2. Writes during a click change the clipboard (D122: the user's
        # own action).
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
        # 2. Writes during a real key press, with no click, change it too:
        # a key press is a user action (D122). One write a run, so each
        # write's own text is seen on the clipboard.
        seen, res = clip_run("write on a key press", "write", "key", clip)
        check("clipboard: navigator.clipboard.writeText during a real key press (no click) resolves",
              [(r["tag"], r["r"]) for r in res] == [("key", "ok")], res)
        check("clipboard: ... and the system clipboard then holds the page's text",
              seen.get("after") == "clip-write-key", seen)
        seen, res = clip_run("copy on a key press", "exec", "key", clip)
        check("clipboard: execCommand('copy') of a selection during a real key press (no click) returns true",
              [(r["tag"], r["r"]) for r in res] == [("key", "true")], res)
        check("clipboard: ... and the system clipboard then holds the selected text",
              seen.get("after") == "selected-by-exec-key", seen)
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

    The microphone and the camera: the run sets UB_TEST_MOCK_CAPTURE, which
    turns on WebKit's fake capture devices, so the page has a device of each
    kind to ask for (the control: enumerateDevices lists them, which it does
    before any grant). getUserMedia for each then fails with NotAllowedError
    and never resolves with a stream. Without the devices it fails before
    any permission request (OverconstrainedError), so the control is what
    makes the claim evidence. The devices' control and claims are checked
    only on Linux: on macOS the hook does nothing, and the Mac check tries
    the real devices by hand.

    No prompt window: the display's top-level window list (xdotool), sampled
    from before the page asks through each run, only ever holds the
    browser's own windows ('' and "Untitled Browser"). The upload scenario
    shows the same list does see WebKit's own windows."""
    own = {"", "Untitled Browser"}
    for when in ["load", "click"]:
        reset_server_log()
        seen = {"windows": set(), "samples": 0, "through": False}

        def outcomes():
            got = [p[len("/report/perm-"):] for p, _ in reports("perm-")]
            done = lambda pre: any(g.startswith(pre) for g in got)  # noqa: E731
            return all([any(g.startswith("notif-") and not g.startswith("notif-initial-") for g in got),
                        done("geo-"), done("mic-"), done("cam-"),
                        done("devices-err") or done("devices-noapi")
                        or (done("devices-audioinput-") and done("devices-videoinput-"))])

        def drive():
            # The window list is read at the start and again at each window
            # the X server reports, until the page has reported what came of
            # every request (a prompt would be shown before its answer).
            if not window_id():
                return
            seen["base"] = visible_windows()
            seen["windows"] |= set(seen["base"])
            if when == "click" and wait_server(lambda p: p == "/report/perm-ran-secure-true", "the page's script") \
                    and logged(loaded("e1"), "the page to load"):
                click_page()

            def sample():
                seen["windows"] |= set(visible_windows())
                seen["samples"] += 1
                return outcomes()
            start = time.time()
            seen["through"] = bool(wait_until(sample, "the page to report every request's outcome", x=True,
                                              alive=CURRENT.get("proc")))
            # No prompt, no grant: the window list is read on each window the
            # X server reports for 10 s from the click (or the first reading)
            # (54ff932: sampled 10 s from then), and the page's reports
            # cover that span too.
            waiting.wait(lambda: sample() and False, max(0.0, start + 10.0 - time.time()), [XCONN])
            sample()
        run_browser(f"https://public.test:8443/perm?when={when}", during=drive, stop_after=True,
                    extra={"UB_TEST_MOCK_CAPTURE": "1"})
        got = [p[len("/report/perm-"):] for p, _ in reports("perm-")]
        label = f"permissions (asked on {'a click' if when == 'click' else 'load'})"
        check(f"{label}: control: the page's script ran in a secure context", "ran-secure-true" in got, got)
        if when == "click":
            check(f"{label}: control: the click reached the page", "clicked" in got, got)
        check(f"{label}: control: the window list was read through the run (until every request's outcome), "
              "and its first reading holds only the browser's own windows",
              seen["through"] and seen["samples"] >= 2 and "Untitled Browser" in seen.get("base", [])
              and set(seen.get("base", [])) <= own, seen)
        check(f'{label}: documents WebKit (private session): Notification.permission is not "granted" before the page asks',
              any(g.startswith("notif-initial-") for g in got) and "notif-initial-granted" not in got, got)
        check(f'{label}: documents WebKit (private session): Notification.requestPermission() resolves "denied"',
              "notif-denied" in got, got)
        check(f"{label}: geolocation fails with code 1 (permission denied)",
              "geo-err-1" in got and "geo-granted" not in got, got)
        # The fake devices exist only on Linux (UB_TEST_MOCK_CAPTURE).
        for kind in ["videoinput", "audioinput"] if sys.platform == "linux" else []:
            check(f"{label}: control: the page sees a fake {kind} device",
                  any(g.startswith(f"devices-{kind}-") and g != f"devices-{kind}-0" for g in got), got)
        for what, name in [("cam", "camera"), ("mic", "microphone")] if sys.platform == "linux" else []:
            check(f"{label}: the {name} is refused (NotAllowedError, no stream)",
                  f"{what}-err-NotAllowedError" in got and f"{what}-granted" not in got, got)
        print(f"     (reported, not checked) what the page saw: {got}")
        check(f"{label}: no prompt window (top-level windows only)", seen["windows"] <= own,
              sorted(seen["windows"]))


# ----------------------------------------------- M4, T17: the trust switch
#
# Written before the code (M4 T17, D154, changing D107, D111, D121, D130,
# D133's neighbours D140, D149 and D151). Trust is one switch for the whole
# open web (levels 2 and 3), shown by the shield. The browser starts
# untrusted at every launch, and the setting is never stored. Each web
# page's view takes its blocking rules from the switch once, when it is
# made; no trust change happens inside a living view, and the one change
# there is a newer set of lists swapped into every living untrusted view
# (scenarios blocklists-first-launch, blocklists-orphan-popups). Flipping the switch ends every
# web page: the pages on screen load again at once, under the new setting,
# and every other row waits unloaded until it is selected. The shield
# changes only when the user clicks it: no hold, never greyed, the
# launcher included. Our own views (level 1: the bar, the pane, the
# launcher, a terminal) and the local-network guard are unchanged. A
# pop-up follows the switch like any page. A download under way goes on.
#
# The test log and steps these scenarios read:
#   address  its `trust` is the switch, "trusted" or "untrusted", whatever
#            is focused (a web page, a terminal, the launcher, the empty
#            view): never null.
#   chrome-message "ToggleTrust"  the bar's {"type": "toggle-trust"}, with
#            no fields: it flips the switch.
#   trust-changed {trusted}  the switch was flipped; `trusted` its new
#            state. Then each web page's view is dropped (entry-stopped),
#            and each web page on screen gets a new one (entry-opened),
#            which loads the page's address as the navigator holds it.
#   Step "bar-rects" LABEL  as before; the shield is button#shield, its
#            aria-pressed "true" (trusted) or "false" (untrusted), never
#            anything else (M5 T6, MN-P6: the page's own state, no data-ub).
#            bar_items names it "shield trusted" or "shield untrusted".
#   Gone: trust.toml (neither read nor written), the bar's `shown`
#            confirmation (bar-shown), trust-held, trust-saved,
#            trust-damaged, and the "clock" and "bar-acks" steps.

PUBLIC_ORIGIN = "https://public.test:8443"
OTHER_ORIGIN = "https://other.test:8443"
TOGGLE = {"type": "toggle-trust"}


def bar_item_name(i):
    """A bar-rects item's name: its `ub`, but the shield (button#shield) by
    what its aria-pressed says, "shield trusted" or "shield untrusted"
    ("shield pressed=<value>" for anything else)."""
    if i.get("ub") != "button#shield":
        return i.get("ub")
    return "shield " + {"true": "trusted", "false": "untrusted"}.get(i.get("pressed"), f"pressed={i.get('pressed')}")


def bar_items(ev, label):
    """The answer to the step ["bar-rects", label]: {ub: (rect, visible)},
    or None if none was logged."""
    for e in ev:
        if e["event"] == "bar-rects" and e["detail"]["label"] == label:
            items = e["detail"]["items"]
            return {bar_item_name(i): (i.get("rect"), i.get("visible"))
                    for i in (items if isinstance(items, list) else []) if isinstance(i, dict)}
    return None


def shield_shown(items):
    """What the bar's page shows of the shield in a bar-rects answer:
    "trusted" or "untrusted", "none" for a greyed shield (D154 rules it
    out), "hidden" when no shield is visible, None when there was no
    answer at all."""
    if items is None:
        return None
    shown = [ub.split(" ", 1)[1] for ub, (_, visible) in items.items()
             if isinstance(ub, str) and ub.startswith("shield ") and visible is True]
    return shown[0] if len(shown) == 1 else ("hidden" if not shown else f"several: {shown}")


def shield_placed(items):
    """D131 in a bar-rects answer: the visible shield lies inside the
    address field's rect, in its left end (its left edge within 12 px of
    the field's, and wholly in the field's left quarter), and every visible
    button other than the shield ends left of the field, but the notice
    icon, which is inside the field at its right end (M5 T9, D141; checked
    by notice-icon). Returns (ok, what was seen)."""
    if not items:
        return False, items
    field = items.get(BAR_FIELD, (None, None))[0]
    shields = [r for ub, (r, v) in items.items() if isinstance(ub, str) and ub.startswith("shield ") and v is True]
    if not (isinstance(field, list) and len(shields) == 1):
        return False, (field, shields)
    (fx, fy, fw, fh), (sx, sy, sw, sh) = field, shields[0]
    inside = fx - 0.5 <= sx and sx + sw <= fx + fw + 0.5 and fy - 0.5 <= sy and sy + sh <= fy + fh + 0.5
    at_left = sx - fx <= 12 and sx + sw <= fx + fw / 4
    right = [ub for ub, (r, v) in items.items()
             if v is True and isinstance(ub, str) and not ub.startswith("shield ") and ub != "button#notice"
             and (ub.startswith("button#") or ub in BAR_UB_BUTTONS) and isinstance(r, list) and r[0] + r[2] > fx + 0.5]
    return inside and at_left and not right, {"field": field, "shield": shields[0], "right of the field": right}


# The bar's buttons that carry a data-ub of their own (the rest are listed
# as button#<id>): none since M5 T6 (MN-P6), the Downloads button being
# button#downloads. The address field is the page's div#display.
BAR_UB_BUTTONS = set()
BAR_FIELD = "div#display"


def last_bar_rect(ev):
    """The bar's view in the window, [x, y, w, h], from the last layout."""
    lay = [e["detail"].get("bar") for e in ev if e["event"] == "layout"]
    return lay[-1] if lay and isinstance(lay[-1], list) else [0, 0, 0, 0]


def bar_rects(st, label):
    """Sends ["bar-rects", label] and waits for its answer; returns the
    items, or None."""
    t = st.send("bar-rects", label)
    e = logged(lambda e: e["event"] == "bar-rects" and e["detail"]["label"] == label, f"the bar's elements ({label})",
               after=t)
    return bar_items([e], label) if e else None


def click_shield(st, wid, label):
    """A real click on the shield, where the bar's page says it is (read
    with bar-rects, labelled `label`), then the pointer moved off it.
    Returns (the click's time, the bar-rects items), the time None if no
    shield was found."""
    items = bar_rects(st, label)
    rect = next((r for ub, (r, v) in (items or {}).items()
                 if isinstance(ub, str) and ub.startswith("shield ") and v is True), None)
    if not (isinstance(rect, list) and len(rect) == 4):
        return None, items
    bar = last_bar_rect(events(CURRENT.get("log")))
    t = time.time()
    xdo("mousemove", "--window", wid, str(int(bar[0] + rect[0] + rect[2] / 2)), str(int(bar[1] + rect[1] + rect[3] / 2)),
        "click", "1")
    xdo("mousemove", "--window", wid, "600", "500")
    return t, items


def flipped(trusted, after, what="the switch to flip"):
    """Waits for trust-changed {trusted} at or after `after`; returns the
    event, or None."""
    return logged(is_event("trust-changed", trusted=trusted), f"{what} ({'trusted' if trusted else 'untrusted'})",
                  after=after)


def flip(st, trusted):
    """Sends the bar's toggle-trust and waits for the switch to flip to
    `trusted`; returns the trust-changed event, or None."""
    msg = handled(st, "bar", TOGGLE)
    return msg and flipped(trusted, msg["t"])


def reached_after(tag, t):
    """The BLOCK_RESOURCES names whose request for the page tagged `tag`
    reached the test server at or after time `t`."""
    got = {e["path"] for e in server_log() if e["t"] >= t}
    return {n for n, p in BLOCK_RESOURCES.items() if f"{p}?tag={tag}" in got}


def settled_after(tag, t, what=None):
    """Waits for the page tagged `tag` to report that its requests settled,
    at or after `t`; returns the names that reached the server from `t`,
    or None."""
    rep = wait_server(lambda p: p == f"/report/blocklist-settled?tag={tag}", what or f"the page tagged {tag} to settle",
                      after=t)
    return reached_after(tag, t) if rep else None


def ev_between(name, a, b, **detail):
    """The details of the events `name` (with these values) logged at or
    after `a` and before `b`."""
    return [e["detail"] for e in events(CURRENT.get("log")) if e["event"] == name and a is not None and e["t"] >= a
            and (b is None or e["t"] < b) and all(e["detail"][k] == v for k, v in detail.items())]


def entries(name, a, b=None):
    """The pages (`entry`) of the events `name` logged between `a` and `b`."""
    return sorted(d["entry"] for d in ev_between(name, a, b))


def pages_asked(path, a, b=None):
    """The server's log entries for `path` (its whole path, query
    included) between `a` and `b`."""
    return [e for e in server_log() if e["path"] == path and e["t"] >= a and (b is None or e["t"] < b)]


def trust_files(data):
    """Every file in `data` whose name starts with "trust"."""
    return sorted(p.name for p in data.glob("trust*"))


def scenario_trust_switch():
    """D154: one switch for the open web, untrusted at every launch.

    Rows: e2, a pair of two block-list pages on two sites (e1 public.test
    | e3 other.test); e6, one more (e5, on LONG_HOST); e8, a terminal (e7).
    A trust.toml of the old shape (D111) trusting public.test is in the
    data folder: the browser neither reads nor writes it.

    Run 1, a first launch (the lists are fetched and installed first). The
    empty view's shield shows untrusted, inside the address field. e5 is
    opened (its row selected), then the terminal, then e2: every web page
    is blocked, whatever its site. The terminal's shield shows the switch.
    The switch flipped to trusted (the bar's toggle): the pages on screen
    (e1, e3) get new views at once and load again with none of their
    listed requests blocked; e5, running off screen, is ended and waits:
    nothing of it is asked for until its row is selected, and then it
    loads trusted. The terminal is left running. Flipped back with e6 on
    screen: e5 loads again blocked; e1 and e3 wait, and load blocked when
    e2 is selected. An address typed into e1, and a real click on the
    shield as soon as the bar shows it, within 500 ms of that change (D130's
    old hold): the click flips the switch (no hold), and e1 loads its new
    address trusted. On the launcher (the
    bar's New, M5 T13) the shield shows the switch, and a real click on it flips
    it; the launcher's view is left as it is. The run ends trusted.

    Run 2, a relaunch on the same data folder: it starts untrusted: e1
    and e3 are blocked when e2 is selected. The trust.toml is untouched in
    both runs, and no other trust file is written."""
    reset_server_log()
    label = "trust switch"
    name = f"ts-{time.time_ns()}"
    write_lists(name)
    pub_page = lambda tag: blocklist_page("public.test", tag)  # noqa: E731
    data = WORK / f"trust-switch-{time.time_ns()}"
    write_rows(data, [("e2", ("e1", pub_page("w1"), "page"), ("e3", blocklist_page("other.test", "w3"), "page")),
                      ("e6", ("e5", blocklist_page(LONG_HOST, "w5"), "page"), None),
                      ("e8", ("e7", "", "terminal"), None)])
    old_trust = f'version = 1\ntrusted = ["{PUBLIC_ORIGIN}"]\n'
    (data / "trust.toml").write_text(old_trust)
    stat0 = file_stat(data / "trust.toml")
    hooks = {"UB_TEST_LIST_BASE": list_base(name), "UB_TEST_SHELL": BASH}
    s = {}

    def select(st, row, tags):
        """Selects `row` and waits for each of its pages (by tag) to settle;
        returns (the select's time, {tag: what reached the server})."""
        sel = handled(st, "pane", {"type": "select", "row": row})
        if not sel:
            return None, {}
        return sel["t"], {tag: settled_after(tag, sel["t"]) for tag in tags}

    def drive(st):
        if not (installed_after(0) and bar_ready()):
            return
        wid = window_id()
        log = CURRENT.get("log")
        addr = [e["detail"] for e in events(log) if e["event"] == "address"]
        s["empty"] = addr[-1] if addr else None
        s["empty shield"] = bar_rects(st, "the empty view")
        # e5 opened, then left running off screen.
        _, got = select(st, "e6", ["w5"])
        s["w5 untrusted"] = got.get("w5")
        # The terminal.
        sel = handled(st, "pane", {"type": "select", "row": "e8"})
        if sel and logged(is_event("terminal-ready", entry="e7"), "the terminal e7 to be ready", after=sel["t"]):
            term = logged(lambda e: e["event"] == "address" and e["detail"]["terminal"] is True,
                          "the bar to show the terminal", after=sel["t"])
            s["terminal"] = term and bar_ran(term) and term["detail"]
            s["terminal shield"] = bar_rects(st, "the terminal")
        # e2: both its pages, on two sites, blocked.
        _, got = select(st, "e2", ["w1", "w3"])
        s["w1 untrusted"], s["w3 untrusted"] = got.get("w1"), got.get("w3")
        # Flipped to trusted.
        f = s["flip 1"] = flip(st, True)
        if not f:
            return
        s["w1 trusted"] = settled_after("w1", f["t"], "e1 to load again, trusted")
        s["w3 trusted"] = settled_after("w3", f["t"], "e3 to load again, trusted")
        trusted_addr = logged(lambda e: e["event"] == "address" and e["detail"]["trust"] == "trusted",
                              "the bar to show the switch trusted", after=f["t"])
        s["trusted address"] = trusted_addr and trusted_addr["detail"]
        watch_on(f["t"], 1.5)  # e5 asks for nothing while it waits
        sel = handled(st, "pane", {"type": "select", "row": "e6"})
        if not sel:
            return
        s["t select e6"] = sel["t"]
        s["w5 trusted"] = settled_after("w5", sel["t"], "e5 to load, trusted, once its row is selected")
        # Flipped back, e6 on screen.
        f2 = s["flip 2"] = flip(st, False)
        if not f2:
            return
        s["w5 again"] = settled_after("w5", f2["t"], "e5 to load again, untrusted")
        watch_on(f2["t"], 1.0)  # e1 and e3 ask for nothing while they wait
        _, got = select(st, "e2", ["w1", "w3"])
        s["t select e2"] = _
        s["w1 back"], s["w3 back"] = got.get("w1"), got.get("w3")
        # An address typed into e1, and a real click on the shield as soon as the bar has run the state that
        # first shows it: within D130's old 500 ms, timed from that state's address event, so a hold would refuse
        # it. The shield's place is read first (it doesn't move), so the click needs no step after the change.
        url = pub_page("w9")
        items = s["typed shield"] = bar_rects(st, "before the address change")
        rect = next((r for ub, (r, v) in (items or {}).items()
                     if isinstance(ub, str) and ub.startswith("shield ") and v is True), None)
        bar = last_bar_rect(events(CURRENT.get("log")))
        typed = handled(st, "bar", {"type": "navigate", "input": url})
        shown = typed and logged(lambda e: e["event"] == "address" and e["detail"]["url"] == url,
                                 "the bar to show the typed address", after=typed["t"])
        if not (wid and shown and bar_ran(shown) and isinstance(rect, list) and len(rect) == 4):
            return
        t = time.time()
        xdo("mousemove", "--window", wid, str(int(bar[0] + rect[0] + rect[2] / 2)), str(int(bar[1] + rect[1] + rect[3] / 2)),
            "click", "1")
        xdo("mousemove", "--window", wid, "600", "500")
        s["typed click"] = logged(lambda e: e["event"] == "chrome-message" and e["detail"]["message"] == "ToggleTrust",
                                  "the click on the shield", after=t)
        s["click after change"] = s["typed click"] and s["typed click"]["t"] - shown["t"]
        f3 = s["flip 3"] = flipped(True, t, "the click just after the address changed to flip the switch")
        if not f3:
            return
        s["w9 trusted"] = settled_after("w9", f3["t"], "e1's typed address to load again, trusted")
        # The launcher.
        new = handled(st, "bar", {"type": "new"})
        if not (new and logged(lambda e: e["event"] == "launcher-ready", "the launcher to be ready", after=new["t"])):
            return
        s["t launcher"] = new["t"]
        t, s["launcher shield"] = click_shield(st, wid, "the launcher")
        f4 = s["flip 4"] = t and flipped(False, t, "the click on the launcher's shield to flip the switch")
        s["launcher after"] = bar_rects(st, "the launcher, after the flip")
        # The run ends trusted.
        s["flip 5"] = flip(st, True)
        s["t end"] = time.time()

    ev = events(steps_run(None, drive, data_dir=data, extra=hooks))
    tr = lambda d: d.get("trust", MISSING) if isinstance(d, dict) else MISSING  # noqa: E731
    check(f"{label}: at launch the switch is untrusted: the empty view's bar shows it (address trust)",
          tr(s.get("empty")) == "untrusted", s.get("empty"))
    check(f"{label}: ... and its shield shows it, not greyed out (D154)",
          shield_shown(s.get("empty shield")) == "untrusted", s.get("empty shield"))
    ok, what = shield_placed(s.get("empty shield"))
    check(f"{label}: the shield is inside the address field, at its left end, and no button is right of it (D131)",
          ok, what)
    for tag, what in [("w5", "e5 (LONG_HOST)"), ("w1", "e1 (public.test)"), ("w3", "e3 (other.test)")]:
        check(f"{label}: untrusted at launch, every web page is blocked: {what} (the guard still holds)",
              blocked_ok(s.get(f"{tag} untrusted")), s.get(f"{tag} untrusted"))
    check(f"{label}: ... a trust.toml trusting public.test is not read (D154: the setting is never stored)",
          blocked_ok(s.get("w1 untrusted")), s.get("w1 untrusted"))
    check(f"{label}: a terminal's bar shows the switch (address trust untrusted)",
          tr(s.get("terminal")) == "untrusted", s.get("terminal"))
    check(f"{label}: ... and its shield shows it, not greyed out", shield_shown(s.get("terminal shield")) == "untrusted",
          s.get("terminal shield"))
    f = s.get("flip 1")
    check(f"{label}: control: the bar's toggle flips the switch to trusted (trust-changed)", bool(f), f)
    ft = f and f["t"]
    for tag, what in [("w1", "e1"), ("w3", "e3")]:
        check(f"{label}: flipped to trusted, {what}, on screen, loads again at once with none of its listed requests "
              "blocked (the guard still holds)", unblocked_ok(s.get(f"{tag} trusted")), s.get(f"{tag} trusted"))
    sel5 = s.get("t select e6")
    check(f"{label}: ... the pages on screen got new views: e1 and e3 stopped and opened again",
          bool(ft) and {"e1", "e3"} <= set(entries("entry-stopped", ft, sel5)) and
          entries("entry-opened", ft, sel5) == ["e1", "e3"], ft and (entries("entry-stopped", ft, sel5),
                                                                     entries("entry-opened", ft, sel5)))
    check(f"{label}: ... e5, off screen, was ended (stopped) and not opened again",
          bool(ft) and "e5" in entries("entry-stopped", ft, sel5) and "e5" not in entries("entry-opened", ft, sel5),
          ft and entries("entry-stopped", ft, sel5))
    check(f"{label}: ... and asks for nothing while it waits, until its row is selected",
          bool(ft) and bool(sel5) and pages_asked("/blocklist-page?tag=w5", ft, sel5) == [],
          ft and sel5 and pages_asked("/blocklist-page?tag=w5", ft, sel5))
    check(f"{label}: ... selected, e5 loads trusted", unblocked_ok(s.get("w5 trusted")), s.get("w5 trusted"))
    check(f"{label}: ... the terminal, our own view, is left running (not stopped, not opened again)",
          bool(ft) and "e7" not in entries("entry-stopped", ft, None) and "e7" not in entries("entry-opened", ft, None),
          ft and (entries("entry-stopped", ft, None), entries("entry-opened", ft, None)))
    check(f"{label}: ... and the bar shows the switch trusted", tr(s.get("trusted address")) == "trusted",
          s.get("trusted address"))
    f2 = s.get("flip 2")
    check(f"{label}: flipped back, e5, on screen, loads again blocked", bool(f2) and blocked_ok(s.get("w5 again")),
          s.get("w5 again"))
    sel2 = s.get("t select e2")
    check(f"{label}: ... e1 and e3, off screen, were ended and waited",
          bool(f2) and bool(sel2) and {"e1", "e3"} <= set(entries("entry-stopped", f2["t"], sel2))
          and not {"e1", "e3"} & set(entries("entry-opened", f2["t"], sel2))
          and pages_asked("/blocklist-page?tag=w1", f2["t"], sel2) == []
          and pages_asked("/blocklist-page?tag=w3", f2["t"], sel2) == [],
          f2 and sel2 and (entries("entry-stopped", f2["t"], sel2), entries("entry-opened", f2["t"], sel2)))
    for tag, what in [("w1", "e1"), ("w3", "e3")]:
        check(f"{label}: ... and {what} loads blocked when its row is selected", blocked_ok(s.get(f"{tag} back")),
              s.get(f"{tag} back"))
    dt = s.get("click after change")
    check(f"{label}: control: the shield was found, and the click reached the browser within 500 ms of the state "
          "that first showed the typed address", bool(s.get("typed click")) and isinstance(dt, float) and 0 <= dt < 0.5,
          (dt, s.get("typed shield")))
    check(f"{label}: a real click on the shield just after the address changed flips the switch at once (no hold)",
          bool(s.get("flip 3")), s.get("flip 3"))
    check(f"{label}: ... and the page on screen loads its address as the navigator holds it, trusted",
          unblocked_ok(s.get("w9 trusted")), s.get("w9 trusted"))
    check(f"{label}: on the launcher, the shield shows the switch, not greyed out (D154)",
          shield_shown(s.get("launcher shield")) == "trusted", s.get("launcher shield"))
    check(f"{label}: ... and a real click on it flips the switch", bool(s.get("flip 4")), s.get("flip 4"))
    check(f"{label}: ... and its shield then shows untrusted", shield_shown(s.get("launcher after")) == "untrusted",
          s.get("launcher after"))
    tl = s.get("t launcher")
    ready = tl and [e for e in ev if e["event"] == "launcher-ready" and e["t"] >= tl]
    check(f"{label}: ... the launcher, our own view, is left as it is (it doesn't load again)",
          bool(s.get("flip 4")) and ready is not None and len(ready) == 1, ready)
    check(f"{label}: no click or toggle is ever held (no trust-held)", not any(e["event"] == "trust-held" for e in ev),
          [e["detail"] for e in ev if e["event"] == "trust-held"])
    check(f"{label}: control: the run ended trusted", bool(s.get("flip 5")), s.get("flip 5"))
    check(f"{label}: the trust.toml is untouched, and no other trust file is written",
          file_stat(data / "trust.toml") == stat0 and (data / "trust.toml").read_text() == old_trust
          and trust_files(data) == ["trust.toml"], trust_files(data))

    # Run 2: a relaunch starts untrusted.
    r = {}

    def drive2(st):
        if not (installed_after(0) and bar_ready()):
            return
        addr = [e["detail"] for e in events(CURRENT.get("log")) if e["event"] == "address"]
        r["empty"] = addr[-1] if addr else None
        sel = handled(st, "pane", {"type": "select", "row": "e2"})
        if sel:
            r["w9"] = settled_after("w9", sel["t"])
            r["w3"] = settled_after("w3", sel["t"])
    steps_run(None, drive2, data_dir=data, extra=hooks)
    check(f"{label}: a relaunch after a run that ended trusted starts untrusted (address trust)",
          tr(r.get("empty")) == "untrusted", r.get("empty"))
    check(f"{label}: ... and its pages are blocked", blocked_ok(r.get("w9")) and blocked_ok(r.get("w3")),
          (r.get("w9"), r.get("w3")))
    check(f"{label}: ... the trust.toml is still untouched", file_stat(data / "trust.toml") == stat0
          and trust_files(data) == ["trust.toml"], trust_files(data))


def pair_page_url(origin, tag, open_url="", every=None):
    from urllib.parse import quote
    return (f"{origin}/pair-page?tag={tag}" + (f"&open={quote(open_url, safe='')}" if open_url else "")
            + (f"&every={every}" if every else ""))


def pair_requests(kind, tag, after=0.0, before=None, asked_after=None, asked_before=None):
    """The server's log entries (time, n) of a pair page's `kind` ("listed",
    the tracker, or "unlisted") requests for the page tagged `tag`, between
    `after` and `before`; with `asked_after` (and `asked_before`), only those
    the page asked for at or after that time (and before that one), by its
    own clock (&at=, ms). A request without a readable stamp is kept: when
    it was asked for is unknown, so it is never excused."""
    path = {"listed": "/sub/ub-listed-tracker.json", "unlisted": "/sub/ub-unlisted.png"}[kind] + f"?tag={tag}&n="
    out = []
    for e in server_log():
        if not (e["path"].startswith(path) and e["t"] >= after and (before is None or e["t"] < before)):
            continue
        n, _, rest = e["path"][len(path):].partition("&at=")
        asked = int(rest) / 1000 if rest.isdigit() else None
        if asked is None or ((asked_after is None or asked >= asked_after)
                             and (asked_before is None or asked < asked_before)):
            out.append((e["t"], int(n) if n.isdigit() else 0))
    return out


def held_page_url(origin, tag, gate):
    return f"{origin}/held-page?tag={tag}&gate={gate}"


def scenario_trust_switch_popups():
    """D154: a pop-up follows the switch like any page. server.py's
    /pair-page (e1, public.test) opens a /blocklist-page (public.test) as
    a pop-up on a click; the pop-up's row is shown at once (D126).
    Untrusted (at launch): the pop-up is blocked, and so is its opener.
    Flipped to trusted with the pop-up's row on screen: the pop-up loads
    again, unblocked; the opener, off screen, is ended and waits (asks for
    nothing) until its row is selected, and then runs trusted. A pop-up it
    opens then is unblocked. Flipped back: that pop-up, on screen, loads
    again blocked."""
    reset_server_log()
    label = "trust switch pop-ups"
    name = f"tsp-{time.time_ns()}"
    write_lists(name)
    opener = pair_page_url(PUBLIC_ORIGIN, "q1", blocklist_page("public.test", "q1p"))
    s = {}

    def click_open(st, what):
        """Clicks the opener (e1, on screen) and waits for its pop-up to
        settle; returns (the click's time, what reached the server)."""
        wid = window_id()
        if not wid:
            return None, None
        t = time.time()
        xdo("mousemove", "--window", wid, "600", "400", "click", "1")
        opened = wait_server(lambda p: p.startswith("/report/pair-opened?tag=q1&"), f"the opener to open {what}",
                             after=t)
        return t, (opened and settled_after("q1p", t, f"{what} to settle"))

    def drive(st):
        if not installed_after(0):
            return
        t = select_opener_and_click(st, "the opener")
        if t is None:
            return
        s["popup untrusted"] = settled_after("q1p", t, "the pop-up to settle, untrusted")
        s["opener listed"] = pair_requests("listed", "q1")
        s["opener unlisted"] = pair_requests("unlisted", "q1")
        f = s["flip 1"] = flip(st, True)
        if not f:
            return
        s["popup trusted"] = settled_after("q1p", f["t"], "the pop-up, on screen, to load again trusted")
        watch_on(f["t"], 1.5)  # the opener asks for nothing while it waits
        sel = handled(st, "pane", {"type": "select", "row": "e2"})
        if not sel:
            return
        s["t select"] = sel["t"]
        s["opener ready"] = wait_server(lambda p: p.startswith("/report/pair-ready?tag=q1&"),
                                        "the opener to run again, its row selected", after=sel["t"])
        if not s["opener ready"]:
            return
        watch_on(s["opener ready"]["t"], 1.0)  # ten of its rounds of requests
        s["opener listed trusted"] = pair_requests("listed", "q1", after=s["opener ready"]["t"])
        t, s["popup 2"] = click_open(st, "a pop-up, trusted")
        f2 = s["flip 2"] = flip(st, False)
        if f2:
            s["popup 2 again"] = settled_after("q1p", f2["t"], "the second pop-up, on screen, to load again untrusted")

    steps_run(None, drive, data_dir=popup_rows_data(opener), extra={"UB_TEST_LIST_BASE": list_base(name)})
    check(f"{label}: untrusted, a pop-up is blocked from its first request (the guard still holds)",
          blocked_ok(s.get("popup untrusted")), s.get("popup untrusted"))
    check(f"{label}: ... and so is its opener (its listed requests never reach the server; its unlisted ones do)",
          s.get("opener listed") == [] and bool(s.get("opener unlisted")),
          ((s.get("opener listed") or [])[:3], len(s.get("opener unlisted") or [])))
    f = s.get("flip 1")
    check(f"{label}: flipped to trusted, the pop-up, on screen, loads again unblocked",
          bool(f) and unblocked_ok(s.get("popup trusted")), s.get("popup trusted"))
    sel = s.get("t select")
    check(f"{label}: ... its opener, off screen, asks for nothing while it waits (from 0.3 s after the flip)",
          bool(f) and bool(sel) and [p for p in paths_between(f["t"] + 0.3, sel) if "tag=q1&" in p] == [],
          f and sel and [p for p in paths_between(f["t"] + 0.3, sel) if "tag=q1&" in p][:5])
    check(f"{label}: ... and runs trusted once its row is selected (its listed requests reach the server)",
          bool(s.get("opener listed trusted")), (s.get("opener listed trusted") or [])[:3])
    check(f"{label}: a pop-up opened from a page while trusted is unblocked", unblocked_ok(s.get("popup 2")),
          s.get("popup 2"))
    check(f"{label}: flipped back, that pop-up, on screen, loads again blocked",
          bool(s.get("flip 2")) and blocked_ok(s.get("popup 2 again")), s.get("popup 2 again"))


def paths_between(a, b=None):
    """The paths the server was asked for between `a` and `b`."""
    return [e["path"] for e in server_log() if e["t"] >= a and (b is None or e["t"] < b)]


def scenario_trust_switch_loads():
    """D154: flipping the switch ends every web page, whatever it is doing.

    Part 1, a running page, ten times over: trusted, a /pair-page
    (public.test, e1), which asks for a listed tracker every 5 ms, reaches
    the server with them. Flipped to untrusted, the old page's view is
    dropped: from then on (its
    entry-stopped) the page asks for nothing, so no listed request it asked
    for from then on reaches the server; the page loads again and runs
    blocked. Requests are judged by when the page asked for them, by its own
    clock (&at=): a keepalive request asked for just before the drop, under
    the old setting, is still in flight then and reaches the server after
    (T19's measurement: up to some 50 ms later, under load), and isn't
    one sent after the flip. With a page that runs on after its view is
    dropped, the requests it asks for in that time are (T19: in 20 flips of
    a page asking every 5 ms, 31 asked for up to 53 ms after the drop, in 9
    of them; none once its web process is ended first). One flip catches
    that only about half the time, so there are ten (T19 review), each
    judged from its drop until the next flip back to trusted, after which
    the page loaded again trusted asks for its own.

    Part 2, a page mid-load: trusted, a /held-page is typed into e1 (its
    response answered, its body held, so it hasn't committed). Flipped to
    untrusted, then the body let go: none of that page's listed requests
    ever reaches the server, and the page, loaded again, is blocked.

    Part 3, a download under way (Linux): a slow download, part way, goes
    on through a flip that ends the page that started it, and finishes
    whole."""
    reset_server_log()
    DL_SEEN.clear()
    label = "trust switch loads"
    name = f"tsl-{time.time_ns()}"
    write_lists(name)
    home, folder = downloads_home()
    gate = f"tsl-{time.time_ns()}"
    s = {}

    def drive(st):
        try:
            if not (installed_after(0) and bar_ready()):
                return
            if not flip(st, True):
                return
            # Part 1.
            t = handled(st, "bar", {"type": "navigate", "input": pair_page_url(PUBLIC_ORIGIN, "m1", every=5)})
            s["windows"] = []
            for i in range(10):
                if i:
                    t = flip(st, True)
                    if not t:
                        return
                first = t and wait_server(lambda p: p.startswith("/sub/ub-listed-tracker.json?tag=m1&"),
                                          "the trusted page's listed requests to reach the server", after=t["t"])
                if not first:
                    return
                s["m1 listed before"] = i + 1
                f = flip(st, False)
                if not f:
                    return
                stopped = logged(is_event("entry-stopped", entry="e1"), "e1's view to be dropped", after=f["t"])
                again = wait_server(lambda p: p.startswith("/report/pair-ready?tag=m1&"),
                                    "e1 to run again, untrusted", after=f["t"])
                if not (stopped and again):
                    return
                s.setdefault("stopped", stopped["t"])
                s.setdefault("again", again["t"])
                watch_on(again["t"], 0.5)  # a hundred of the new page's rounds, and the old one's had it gone on
                s["windows"].append((stopped["t"], time.time()))
            s["flip 1"] = True
            s["m1 listed after"] = [r for a, b in s["windows"]
                                    for r in pair_requests("listed", "m1", after=a, asked_after=a, asked_before=b)]
            s["m1 listed in flight"] = [r for a, _ in s["windows"][:1] for r in pair_requests("listed", "m1", after=a)]
            s["m1 unlisted after"] = pair_requests("unlisted", "m1", after=s["again"])
            # Part 2.
            if not flip(st, True):
                return
            t = handled(st, "bar", {"type": "navigate", "input": held_page_url(PUBLIC_ORIGIN, "m2", gate)})
            s["answered"] = t and wait_server(lambda p: p == "/held-page-answered?tag=m2",
                                              "the held page to be answered, its body held", after=t["t"])
            if not s["answered"]:
                return
            s["committed before"] = commits(CURRENT["log"], lambda u: "tag=m2" in u)
            f2 = s["flip 2"] = flip(st, False)
            if not f2:
                return
            direct_get(f"http://127.0.0.1:8080/release/{gate}")
            s["m2"] = settled_after("m2", f2["t"], "the held page, loaded again, to settle")
            watch_on(time.time(), 0.5)  # the old load's requests, had its body reached a page
            s["m2 all"] = reached_after("m2", 0)
            # Part 3.
            t = st.send("bar", {"type": "navigate", "input": dl_url("slow", "flip.bin", SLOW, "F", first=SLOW_FIRST,
                                                                   gate="flip")})
            part = s["part"] = dl_latest(lambda i: i.get("name") == "flip.bin" and i.get("state") == "running"
                                         and isinstance(i.get("received"), int) and i["received"] > 0,
                                         "the download to be running, part way", after=t)
            if not part:
                return
            f3 = s["flip 3"] = flip(st, True)
            s["dl stopped"] = f3 and logged(is_event("entry-stopped", entry="e1"),
                                            "the page that started the download to be ended", after=f3["t"])
            direct_get("https://public.test:8443/dl/release?gate=flip")
            s["dl end"] = dl_latest(lambda i: i.get("id") == part.get("id") and i.get("state") != "running",
                                    "the download to end")
        finally:
            direct_get(f"http://127.0.0.1:8080/release/{gate}")
            direct_get("https://public.test:8443/dl/release?gate=flip")

    steps_run(None, drive, extra={"UB_TEST_LIST_BASE": list_base(name), "HOME": str(home)})
    check(f"{label}: control: trusted, a running page's listed requests reach the server, before each of ten flips",
          s.get("m1 listed before") == 10 and len(s.get("windows") or []) == 10, s.get("m1 listed before"))
    st_t = s.get("stopped")
    late = s.get("m1 listed after")
    check(f"{label}: flipped to untrusted, the running page's view is dropped (entry-stopped)", bool(st_t), sorted(s))
    check(f"{label}: ... from then on, none of its listed requests reaches the server (it asks for nothing more "
          "under the old setting; the page loaded again is blocked)", bool(st_t) and late == [],
          ((late or [])[:5], len(s.get("m1 listed in flight") or []), "reached after the drop in all"))
    check(f"{label}: ... and the page, loaded again, runs (its unlisted requests reach the server)",
          bool(s.get("m1 unlisted after")), len(s.get("m1 unlisted after") or []))
    check(f"{label}: control: the held page was answered and not committed when the switch flipped",
          bool(s.get("answered")) and s.get("committed before") == [] and bool(s.get("flip 2")),
          (s.get("answered"), s.get("committed before")))
    check(f"{label}: a page mid-load at the flip sends nothing under the old setting: none of its listed requests "
          "ever reaches the server", s.get("m2 all") is not None and not (LISTED & s["m2 all"]), s.get("m2 all"))
    check(f"{label}: ... and, loaded again, it is blocked", blocked_ok(s.get("m2")), s.get("m2"))
    part = s.get("part") or {}
    check(f"{label}: control: the download was running, part way, when the switch flipped",
          0 < (part.get("received") or 0) < SLOW and bool(s.get("flip 3")), part)
    check(f"{label}: control: the flip ended the page that started it", bool(s.get("dl stopped")), s.get("dl stopped"))
    end = s.get("dl end") or {}
    check(f"{label}: a download under way survives a flip: it finishes, whole",
          end.get("state") == "finished" and end.get("received") == SLOW
          and file_text(folder / "flip.bin") == dl_body("F", SLOW), end)


# ------------------------------------------- M4, T8: lifecycle triggers (D108)
#
# Main announces launch and waking from sleep in one place, and features
# register checks with it (main.md; the registry's unit tests are
# src/main.tests.md). Waking comes from the system: logind's
# PrepareForSleep(false) on Linux, through gio; macOS's
# NSWorkspaceDidWakeNotification (checked on the Mac, not here). No timer.
#
# New test hooks (test-hooks builds only; tests/test_hooks.rs lists the name):
#   UB_TEST_LIFECYCLE  a comma-separated list of names, e.g. "first,second".
#            For each name, in the list's order, a test check is registered
#            with the triggers before launch is announced, so that launch
#            runs it: registering is not a trigger (D115). In M4 no feature
#            registers until T11. Each time a test check runs it logs
#            `lifecycle` (below). Unset or empty: no test check. A plain build doesn't
#            read it (its name isn't in the binary).
#   step "wake"  a script or live step, ["wake", null] (the message is
#            ignored): announces a wake exactly as the system's wake does,
#            through the same call, so every registered check runs once.
#
# New test-log events:
#   lifecycle {trigger, check}
#            a test check ran: `trigger` "launch" or "wake", `check` its
#            name from UB_TEST_LIFECYCLE. Logged by the check itself, so its
#            order in the log is the order the checks ran.
#   wake-source {source, owner}
#            the system's wake reaches the browser from now on: `source`
#            "logind" (Linux) or "nsworkspace" (macOS). `owner` says
#            whether anything sends it at that moment: on Linux whether
#            org.freedesktop.login1 has an owner on the bus then (the
#            subscription still follows whoever owns it later); on macOS
#            always true, the system posting the notification itself.
#            On Linux it is
#            logged once the browser is subscribed to logind's
#            PrepareForSleep on the system bus, the subscription's match
#            rule already in place at the bus (the browser has had a reply
#            from the bus after adding it), so a signal sent after this
#            event reaches it. Logged once per launch, and not at all when
#            there is no system bus: the browser then runs on with wake
#            checks off, launch checks still run (the Human, 2026-11-15).
#            Whether it also logs why is the code writer's choice; no
#            scenario reads it. Losing the system bus later doesn't end the
#            browser either: wake checks stop, the browser runs on.
#
# The system bus is the one gio uses: DBUS_SYSTEM_BUS_ADDRESS if set (gio's
# own reading of the standard variable, not a test hook), else
# /run/dbus/system_bus_socket. clean_env points it at a path that doesn't exist, so the harness's runs have no system bus unless
# a scenario starts one, so every other scenario checks, by running at all,
# that a browser with no system bus still runs.

LIFECYCLE_CHECKS = "first,second"


def lifecycle_runs(ev, a=None, b=None):
    """The test checks' runs (`lifecycle` events) logged at or after `a`
    and before `b`, as (trigger, check), in the log's order."""
    return [(e["detail"]["trigger"], e["detail"]["check"]) for e in ev
            if e["event"] == "lifecycle" and (a is None or e["t"] >= a) and (b is None or e["t"] < b)]


def lifecycle_ran(trigger, check, n=1, after=None):
    """Waits for the test check `check` to have run for `trigger` `n` times
    (at or after `after`); returns the last of those runs' event."""
    def hit():
        log = CURRENT.get("log")
        runs = [e for e in events(log) if e["event"] == "lifecycle" and e["detail"]["trigger"] == trigger
                and e["detail"]["check"] == check and (after is None or e["t"] >= after)] if log else []
        return runs[n - 1] if len(runs) >= n else None
    return wait_until(hit, f"the check {check!r} run for {trigger} ({n})", alive=CURRENT.get("proc"))


LAUNCH_PAIR = [("launch", "first"), ("launch", "second")]
WAKE_PAIR = [("wake", "first"), ("wake", "second")]


def scenario_lifecycle():
    """D108, T8: launch and a wake (faked by the `wake` step) are each
    announced once to every registered check, in registration order. With
    two test checks registered (UB_TEST_LIFECYCLE): at launch each runs
    once for launch; nothing runs again while nothing happens (no timer);
    each `wake` step runs each once more, for wake. Control: without the
    hook, no `lifecycle` event, even after a wake step."""
    times = {}

    def drive(st):
        t0 = started()
        lifecycle_ran("launch", "second")
        watch_on(t0, 3.0)  # no wake comes by itself: no timer (a span of quiet)
        times["wake1"] = st.send("wake")
        lifecycle_ran("wake", "second", after=times["wake1"])
        watch_on(time.time(), 1.0)  # no second run for the one wake
        times["wake2"] = st.send("wake")
        lifecycle_ran("wake", "second", after=times["wake2"])
        watch_on(time.time(), 1.0)  # no second run for the second wake
    log = steps_run(None, drive, extra={"UB_TEST_LIFECYCLE": LIFECYCLE_CHECKS})
    ev = events(log)
    w1, w2 = times.get("wake1"), times.get("wake2")
    check("lifecycle: at launch, each registered check runs once, in registration order, for launch",
          w1 is not None and lifecycle_runs(ev, None, w1) == LAUNCH_PAIR, lifecycle_runs(ev, None, w1))
    check("lifecycle: a wake runs each registered check once, in registration order, for wake",
          w1 is not None and w2 is not None and lifecycle_runs(ev, w1, w2) == WAKE_PAIR, lifecycle_runs(ev, w1, w2))
    check("lifecycle: a second wake runs each once more",
          w2 is not None and lifecycle_runs(ev, w2) == WAKE_PAIR, lifecycle_runs(ev, w2))
    check("lifecycle: launch is announced once in all", lifecycle_runs(ev).count(("launch", "first")) == 1,
          lifecycle_runs(ev))
    # The harness has no system bus: the browser runs on with wake checks
    # off (the Human, 2026-11-15), so it says nothing reaches it from logind.
    # It runs on is shown by the checks above and the exit below.
    check("lifecycle: with no system bus, the browser doesn't claim logind's wake",
          not [e for e in ev if e["event"] == "wake-source"], [e["detail"] for e in ev if e["event"] == "wake-source"])
    check("lifecycle: control: the run ended by its exit step", any(e["event"] == "exit" for e in ev), [])

    # Control: the `lifecycle` events come from the hook's checks.
    def bare(st):
        started()
        t = st.send("wake")
        handled(st, "bar", {"type": "new"})  # a step sent after the wake has been handled: the wake was too
        times["bare"] = t
    log = steps_run(None, bare, extra={"UB_TEST_SHELL": BASH})
    ev = events(log)
    check("lifecycle: control: without UB_TEST_LIFECYCLE no check logs, even after a wake",
          not lifecycle_runs(ev) and any(e["event"] == "exit" for e in ev), lifecycle_runs(ev))


# The real Linux source, checked with a stand-in for logind: a private bus
# the browser is given as its system bus (DBUS_SYSTEM_BUS_ADDRESS), and
# tests/support/fake-logind.py on it, which owns org.freedesktop.login1 and
# sends PrepareForSleep as logind does. A second copy, the impostor, sends
# the same signal without owning the name.

FAKE_LOGIND = ROOT / "tests" / "support" / "fake-logind.py"


def gi_python():
    """The system's Python that has PyGObject (python3-gi, setup-linux.sh),
    which fake-logind.py needs: the harness's own Python may be another.
    None if there is none."""
    for py in ("/usr/bin/python3", *sorted(str(p) for p in Path("/usr/bin").glob("python3.[0-9]*")
                                          if re.fullmatch(r"python3\.\d+", p.name))):
        if subprocess.run([py, "-I", "-c", "import gi; gi.require_version('Gio', '2.0')"],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0:
            return py
    return None


class FakeLogind:
    """fake-logind.py on `address`, driven through its standard input; its
    status file is in WORK, so a wait on it is an inotify wait."""

    def __init__(self, address, impostor=False):
        self.status = WORK / f"logind-{'impostor-' if impostor else ''}{time.time_ns()}.txt"
        self.proc = subprocess.Popen([gi_python(), "-I", str(FAKE_LOGIND), address, str(self.status),
                                      *(["--impostor"] if impostor else [])],
                                     stdin=subprocess.PIPE, text=True, start_new_session=True)
        self.name = "the impostor" if impostor else "the fake logind"
        self.said("ready")

    def lines(self):
        return self.status.read_text().splitlines() if self.status.exists() else []

    def said(self, line, n=1):
        return wait_until(lambda: self.lines().count(line) >= n, f"{self.name}: {line}", pids=[self.proc.pid])

    def send(self, what):
        """Sends PrepareForSleep (`what` "sleep": true; "wake": false) and
        waits until it is on the bus; returns the time it was asked for."""
        t = time.time()
        n = self.lines().count(f"sent {what}") + 1
        self.proc.stdin.write(what + "\n")
        self.proc.stdin.flush()
        self.said(f"sent {what}", n)
        return t

    def close(self):
        with contextlib.suppress(BrokenPipeError):
            self.proc.stdin.close()
        if wait_proc(self.proc, self.name, 10) is None:
            self.proc.kill()
            self.proc.wait()


def private_bus():
    """A dbus-daemon of the run's own (the session configuration, which
    lets any client own any name), at a socket in WORK. Returns (the
    process, its address); it prints the address once it is listening."""
    sock = WORK / f"system-bus-{time.time_ns()}"
    proc = subprocess.Popen(["dbus-daemon", "--config-file=/usr/share/dbus-1/session.conf", "--nofork",
                             f"--address=unix:path={sock}", "--print-address=1"],
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, start_new_session=True)
    return proc, proc.stdout.readline().strip()


def scenario_logind_wake():
    """D108, T8, Linux: logind's PrepareForSleep(false) on the system bus is
    announced as a wake, once, to every registered check, in order; its
    PrepareForSleep(true) (going to sleep) is not, and neither is the same
    signal from a sender that isn't logind. The browser is given a private
    bus as its system bus, with fake-logind.py owning logind's name."""
    if not gi_python():
        check("logind wake: a Python with PyGObject (python3-gi) is installed, for the fake logind", False)
        return
    bus, address = private_bus()
    check("logind wake: control: the private bus is listening", address.startswith("unix:"), address)
    if not address:
        bus.kill()
        return
    logind = FakeLogind(address)
    impostor = FakeLogind(address, impostor=True)
    times = {}

    def drive(st):
        if not logged(is_event("wake-source", source="logind"), "the browser subscribed to logind's wake"):
            return
        lifecycle_ran("launch", "second")
        times["impostor"] = impostor.send("wake")
        times["sleep"] = logind.send("sleep")
        watch_on(times["impostor"], 3.0)  # neither the impostor's wake nor going to sleep is a wake
        times["wake"] = logind.send("wake")
        lifecycle_ran("wake", "second", after=times["wake"])
        watch_on(time.time(), 1.0)  # no second run for the one wake
    try:
        log = steps_run(None, drive, extra={"UB_TEST_LIFECYCLE": LIFECYCLE_CHECKS, "DBUS_SYSTEM_BUS_ADDRESS": address})
    finally:
        logind.close()
        impostor.close()
        bus.kill()
        bus.wait()
    ev = events(log)
    sources = [e["detail"] for e in ev if e["event"] == "wake-source"]
    check("logind wake: the browser says it listens to logind, once, and that logind's name has an owner",
          sources == [{"source": "logind", "owner": True}], sources)
    imp, wake = times.get("impostor"), times.get("wake")
    check("logind wake: control: at launch each check runs once for launch",
          lifecycle_runs(ev, None, imp) == LAUNCH_PAIR, lifecycle_runs(ev, None, imp))
    check("logind wake: neither going to sleep nor the impostor's signal is announced as a wake",
          imp is not None and wake is not None and lifecycle_runs(ev, imp, wake) == [], lifecycle_runs(ev, imp, wake))
    check("logind wake: logind's PrepareForSleep(false) runs each registered check once, in order, for wake",
          wake is not None and lifecycle_runs(ev, wake) == WAKE_PAIR, lifecycle_runs(ev, wake))
    check("logind wake: control: the run ended by its exit step", any(e["event"] == "exit" for e in ev), [])

    # The bus goes away while the browser runs: it runs on (wake checks
    # off, launch's run unaffected), and ends only by its own exit step. No
    # fake logind this time, so the browser says nothing owns logind's name.
    bus, address = private_bus()
    check("logind wake: control: the second private bus is listening", address.startswith("unix:"), address)
    if not address:
        bus.kill()
        return

    def lose_bus(st):
        if not logged(is_event("wake-source", source="logind"), "the browser subscribed on the second bus"):
            return
        lifecycle_ran("launch", "second")
        bus.kill()
        bus.wait()
        times["lost"] = time.time()
        watch_on(times["lost"], 3.0)  # the bus's loss doesn't end the browser (a span of quiet)
        times["wake-after"] = st.send("wake")
        lifecycle_ran("wake", "second", after=times["wake-after"])  # the browser still runs its loop and checks
    try:
        log = steps_run(None, lose_bus, extra={"UB_TEST_LIFECYCLE": LIFECYCLE_CHECKS, "DBUS_SYSTEM_BUS_ADDRESS": address})
    finally:
        if bus.poll() is None:
            bus.kill()
            bus.wait()
    ev = events(log)
    sources = [e["detail"] for e in ev if e["event"] == "wake-source"]
    check("logind wake: with nothing owning logind's name, the browser says so",
          sources == [{"source": "logind", "owner": False}], sources)
    lost = times.get("lost")
    check("logind wake: losing the bus: launch's run is unaffected",
          lost is not None and lifecycle_runs(ev, None, lost) == LAUNCH_PAIR, lifecycle_runs(ev, None, lost))
    check("logind wake: losing the bus doesn't quit the browser", not [e for e in ev if e["event"] == "quit"],
          [e["t"] for e in ev if e["event"] == "quit"])
    check("logind wake: after losing the bus, the browser runs on: a wake step runs each check once",
          times.get("wake-after") is not None and lifecycle_runs(ev, times["wake-after"]) == WAKE_PAIR,
          lifecycle_runs(ev, times.get("wake-after")))
    check("logind wake: after losing the bus, the run ended by its own exit step", any(e["event"] == "exit" for e in ev), [])


# ------------------------------------------------------------------ M4

# M4 T2: downloads (D94, D101, D104). What the code is to provide for these
# scenarios, emitted only in a test-hooks build like every event here:
#
#   downloads {open, items}
#            the downloads list's state, logged each time it changes: a
#            download added, its progress, its end, and the list opened or
#            closed. It is the state sent to whatever shows the list (as
#            `pane` is the pane's).
#            open:  whether the list is on screen.
#            items: this run's downloads, newest first (the order the list
#                   shows them), each
#                   {id, name, path, state, received, total}:
#                   id        a string, unique in the run, that never changes
#                   name      the file's name as saved (the last part of
#                             path), null while path is
#                   path      the absolute path it is saved to (null until
#                             the engine has decided it)
#                   state     "running", "finished", "failed" or
#                             "cancelled" (and "paused" on macOS)
#                   received  bytes received so far
#                   total     bytes expected, or null if the server didn't say
#   bar-rects {label, items}
#            logged in answer to the step ["bar-rects", label]: pane-rects'
#            script (main.md, "Live steps") run in the bar's view, so items
#            are the bar's elements it names, each {ub, rect, visible}. The
#            Downloads button is button#downloads (its id; M5 T6, MN-P6).
#            The bar's view is at the window's top left,
#            so its CSS pixels are window coordinates (BAR_BUTTONS).
#
# A step, as the list's cancel control would act:
#   ["download-cancel", id]  cancels the running download `id` (the
#            engine's cancel), as the list's own cancel control does.
#
# The list is opened by a real click on the Downloads button. Where the
# list shows is the code's choice: the scenario reads only its state.

DL_BUTTON = "button#downloads"  # the Downloads button, by its id


def downloads_home(folder="Fetched"):
    """A HOME for a downloads run whose system Downloads folder is
    $HOME/<folder>, as the user's XDG settings say (user-dirs.dirs), with a
    name other than the usual "Downloads", so a download that lands there
    was put where the system says, not where a guess would put it.
    Returns (home, the Downloads folder)."""
    home = WORK / f"dl-home-{time.time_ns()}"
    (home / ".config").mkdir(parents=True)
    (home / ".config" / "user-dirs.dirs").write_text(f'XDG_DOWNLOAD_DIR="$HOME/{folder}"\n')
    (home / folder).mkdir()
    return home, home / folder


def dl_url(kind, name, size=4096, fill="x", **q):
    """The test server's download `kind` (/dl/file, /dl/slow, /dl/broken)
    suggesting the file name `name`."""
    from urllib.parse import urlencode
    return f"https://public.test:8443/dl/{kind}?" + urlencode({"name": name, "size": size, "fill": fill, **q})


def dl_noise(size):
    """The bytes the server sends for a `noise=1` download of `size` bytes
    (server.py's noise): bytes that don't compress."""
    import hashlib
    return b"".join(hashlib.sha256(str(i).encode()).digest() for i in range(size // 32 + 1))[:size]


def dl_body(fill, size):
    """The bytes the server sends for a download of `size` bytes filled with `fill`."""
    return (fill.encode() * (size // len(fill) + 1))[:size]


def dl_states(ev, a=None):
    """The `downloads` events' details logged at or after time a."""
    return [e["detail"] for e in ev if e["event"] == "downloads" and (a is None or e["t"] >= a)]


def dl_items(detail):
    items = detail.get("items") if detail else None
    return [i for i in items if isinstance(i, dict)] if isinstance(items, list) else []


def dl_latest(pred, what, after=None):
    """Waits for a `downloads` event (at or after `after`) with an item
    matching `pred`; returns that item, or None with a failed check."""
    def hit(e):
        return e["event"] == "downloads" and any(pred(i) for i in dl_items(e["detail"]))
    e = logged(hit, what, after=after)
    return next((i for i in dl_items(e["detail"]) if pred(i)), None) if e else None


def bar_items_live(st, label):
    """Sends ["bar-rects", label] and waits for its answer: {ub: (rect,
    visible)}, or None with a failed check."""
    t = st.send("bar-rects", label)
    e = logged(lambda e: e["event"] == "bar-rects" and e["detail"]["label"] == label,
               f"the bar's elements ({label})", after=t)
    if not e:
        return None
    items = e["detail"]["items"]
    return {bar_item_name(i): (i.get("rect"), i.get("visible")) for i in (items if isinstance(items, list) else [])
            if isinstance(i, dict)}


def button_seen(st, label, width, seen):
    """Reads the bar's elements and records in `seen[label]` whether the
    Downloads button is there, visible, and wholly inside the bar (width
    `width`, its top 44 px): (ok, rect). Returns the rect, or None."""
    items = bar_items_live(st, label)
    item = (items or {}).get(DL_BUTTON)
    r = item[0] if item else None
    ok = bool(item and item[1] is True and isinstance(r, list) and len(r) == 4 and r[2] > 0 and r[3] > 0
              and r[0] >= 0 and r[1] >= 0 and r[0] + r[2] <= width and r[1] + r[3] <= 44)
    seen[label] = (ok, r if item else (sorted(items) if items is not None else None))
    return r if ok else None


def click_rect(wid, r):
    """A real click in the middle of `r` (window coordinates), then the
    pointer moved off it, so a hover doesn't linger."""
    xdo("mousemove", "--window", wid, str(int(r[0] + r[2] / 2)), str(int(r[1] + r[3] / 2)), "click", "1")
    xdo("mousemove", "--window", wid, "600", "500")


def open_list(st, wid, label, seen):
    """Opens the list by a real click on the Downloads button; returns the
    first `downloads` state logged open after the click, or None."""
    r = button_seen(st, label, 1200, seen)
    if not r:
        return None
    t = time.time()
    click_rect(wid, r)
    e = logged(lambda e: e["event"] == "downloads" and e["detail"]["open"] is True,
               f"the downloads list to open ({label})", after=t)
    return e["detail"] if e else None


def download(st, url, what, end=("finished",)):
    """Asks the focused page (or a new page, with nothing selected) for
    `url` through the bar, and waits for the list to hold its download in
    one of the states `end`. Returns the item, or None."""
    t = st.send("bar", {"type": "navigate", "input": url})
    item = dl_latest(lambda i: i.get("state") in end and i.get("id") not in DL_SEEN,
                     f"{what}: the download {'/'.join(end)} in the list", after=t)
    if item:
        DL_SEEN.add(item.get("id"))
    return item


DL_SEEN = set()  # the ids of the downloads a run has already waited for


def file_text(p):
    try:
        return Path(p).read_bytes()
    except (OSError, TypeError):
        return None


def under(p, folder):
    """Whether path p (resolved) is directly inside `folder`."""
    try:
        return Path(p).resolve().parent == Path(folder).resolve()
    except (OSError, TypeError):
        return False


def clean_name(n):
    return isinstance(n, str) and n not in ("", ".", "..") and "/" not in n \
        and not any(ord(c) < 32 or ord(c) == 127 for c in n)


SLOW = 1 << 20  # a slow download's size
NAME_MAX = 255 - len(".wkdownload")  # the longest download name kept (src/wrapper/mod.md, MAX_NAME)
SLOW_FIRST = 1 << 18  # what it sends before its gate


def scenario_downloads():
    """M4 T2, D94, D101, D104 on Linux: a download goes to the system's
    Downloads folder (the XDG setting, here $HOME/Fetched), never to the
    working folder or a guessed ~/Downloads. The Downloads button is on the
    bar, visible and inside it in every state reached (the empty view, a
    page, the list open, the pane open, a terminal focused, a narrow
    window). A real click opens the list: this run's downloads, newest
    first, with progress (bytes received of the total), and finished,
    failed or cancelled shown. A name that clashes with a file already
    there gets a new, numbered name, and neither file is overwritten. A
    hostile name (a path out of the folder, control characters, either
    raw or encoded) is saved inside the folder under a clean name. A
    running download can be cancelled (Linux: cancel only, D101). After a
    relaunch the list is empty (kept in memory only), and nothing the
    data folder holds names a download; the files stay. With no Downloads
    folder set, or one set that doesn't exist, a download goes to a newly
    created $HOME/Downloads (D112). Pause and resume are macOS-only and in
    the manual check. M5 T7 (M4's mutation gaps): a name of exactly the
    longest kept is kept whole, and longer ones are cut to exactly that
    length; the third name the browser numbers is "(2)"; a download with no
    size given shows no total, and one sent with `Content-Encoding:
    identity` shows its length."""
    reset_server_log()
    DL_SEEN.clear()
    home, folder = downloads_home()
    cwd = WORK / f"dl-cwd-{time.time_ns()}"
    cwd.mkdir()
    data = WORK / f"dl-data-{time.time_ns()}"
    (folder / "same.txt").write_bytes(b"seeded\n")  # a file already there, which nothing may overwrite
    out = {"items": {}, "button": {}}
    hostile = [("../../ub-escape-raw.txt", "H1", {}),
               ("ub\x01ctl\x1b[31m-red.txt", "H2", {}),
               ("../../ub-escape-star.txt", "H3", {"star": "1"}),
               ("..", "H4", {}),
               (".", "H5", {}),
               ("", "H6", {})]
    # D123: a suggested name that isn't a plain file name ("..", ".", empty)
    # is saved as "download", numbered as clashes are.
    not_plain = {"H4", "H5", "H6"}
    # D136: a name over 255 bytes keeps its extension, and the part before
    # it is cut at a whole character and marked with "…", to fit.
    long = [("L" * 300 + ".txt", "L1", {}, ".txt"),
            ("\u3042" * 100 + ".txt", "L2", {"star": "1"}, ".txt"),
            ("N" * 300, "L3", {}, "")]
    # M5 T7 (the mutation gaps of M4's report). The longest name kept is
    # NAME_MAX bytes (255 less ".wkdownload", which WebKitGTK adds while it
    # writes: src/wrapper/mod.md, MAX_NAME): a name of exactly that many is
    # kept whole, and one a byte longer is cut to exactly that many. A
    # limit set lower (the surviving mutant made it 23 bytes) cuts the
    # first; one set higher keeps the second whole. Then a download whose
    # response gives no size (no Content-Length): it has no total, and
    # ends finished, whole; a total read from the missing length (0, which
    # WebKit gives for "not said") would show a total of 0. And one sent
    # with `Content-Encoding: identity`, its bytes as they are: its total
    # is its length, as with no encoding (taking `identity` for an encoding
    # would hide it).
    edge = [("E" * (NAME_MAX - 4) + ".txt", "X1", {}, "kept"),
            ("O" * (NAME_MAX - 3) + ".txt", "X2", {}, "cut"),
            ("unsized.txt", "X3", {"length": "none"}, "unsized"),
            ("plain-identity.txt", "X4", {"encoding": "identity"}, "identity")]

    def drive(st):
        wid = window_id()
        if not (wid and bar_ready()):
            return
        button_seen(st, "the empty view", 1200, out["button"])
        # 1. A known file, then the list opened by a real click.
        it = out["items"]["known"] = download(st, dl_url("file", "known.txt", 5000, "K"), "a known file")
        if not it:
            return
        button_seen(st, "a page shown, after a download", 1200, out["button"])
        out["opened"] = open_list(st, wid, "before opening the list", out["button"])
        button_seen(st, "the list open", 1200, out["button"])
        # 2. A clashing name, twice.
        out["items"]["clash-a"] = download(st, dl_url("file", "same.txt", 3000, "A"), "a clashing name (1)")
        out["items"]["clash-b"] = download(st, dl_url("file", "same.txt", 3000, "B"), "a clashing name (2)")
        # 3. Hostile names.
        for name, fill, q in hostile:
            out["items"][fill] = download(st, dl_url("file", name, 2000, fill, **q), f"the hostile name {name!r}",
                                          end=("finished", "failed"))
        # 3b. Over-long names.
        for name, fill, q, _ in long:
            out["items"][fill] = download(st, dl_url("file", name, 2000, fill, **q), f"a name of {len(name.encode())} bytes",
                                          end=("finished", "failed"))
        # 3c. A name at the limit and one over it; no size given; identity.
        for name, fill, q, what in edge:
            out["items"][fill] = download(st, dl_url("file", name, 7000, fill, **q), f"the download {what!r}",
                                          end=("finished", "failed"))
        # 4. Progress: caught part way, then let go.
        t = st.send("bar", {"type": "navigate", "input": dl_url("slow", "slow.bin", SLOW, "S", first=SLOW_FIRST,
                                                               gate="progress")})
        part = dl_latest(lambda i: i.get("name") == "slow.bin" and i.get("state") == "running"
                         and isinstance(i.get("received"), int) and i["received"] > 0,
                         "the slow download's progress", after=t)
        out["part"] = part
        button_seen(st, "a download running", 1200, out["button"])
        direct_get("https://public.test:8443/dl/release?gate=progress")
        if part:
            out["items"]["slow"] = dl_latest(lambda i: i.get("id") == part.get("id") and i.get("state") == "finished",
                                             "the slow download to finish")
        # 5. Cancel, part way.
        t = st.send("bar", {"type": "navigate", "input": dl_url("slow", "cancel.bin", SLOW, "C", first=SLOW_FIRST,
                                                               gate="cancel")})
        part = dl_latest(lambda i: i.get("name") == "cancel.bin" and i.get("state") == "running"
                         and isinstance(i.get("received"), int) and i["received"] > 0,
                         "the download to cancel, running", after=t)
        if part:
            st.send("download-cancel", part.get("id"))
            out["cancelled"] = dl_latest(lambda i: i.get("id") == part.get("id") and i.get("state") == "cancelled",
                                         "the download to be cancelled")
        direct_get("https://public.test:8443/dl/release?gate=cancel")
        wait_server(lambda p: p.startswith("/dl/ended?gate=cancel"), "the cancelled response to be over")
        out["cancel-id"] = part and part.get("id")
        DL_SEEN.add(out["cancel-id"])
        # 5b. Cancel by a real click on the list's Cancel button
        # (data-ub="cancel-<id>"), while the download's progress keeps
        # changing: the button is pressed, the list is shown a new state,
        # and only then released, so a list that rebuilt its rows would lose
        # the click.
        t = st.send("bar", {"type": "navigate", "input": dl_url("trickle", "trickle.bin", 4 << 20, "T", gate="click")})
        tp = dl_latest(lambda i: i.get("name") == "trickle.bin" and i.get("state") == "running"
                       and isinstance(i.get("received"), int) and i["received"] > 0, "the trickling download", after=t)
        if tp:
            out["click-id"] = tp.get("id")
            DL_SEEN.add(tp.get("id"))
            r = (bar_items_live(st, "the trickling download's row") or {}).get(f"cancel-{tp.get('id')}")
            out["click-button"] = r
            if r and r[1] is True:
                x, y = int(r[0][0] + r[0][2] / 2), int(r[0][1] + r[0][3] / 2)
                xdo("mousemove", "--window", wid, str(x), str(y))
                t = time.time()
                xdo("mousedown", "1")
                got = tp.get("received")
                logged(lambda e: e["event"] == "downloads" and any(
                    i.get("id") == tp.get("id") and (i.get("received") or 0) > got for i in dl_items(e["detail"])),
                    "the list shown new progress while the button is held", after=t)
                xdo("mouseup", "1")
                xdo("mousemove", "--window", wid, "600", "500")
                out["click-cancelled"] = dl_latest(lambda i: i.get("id") == tp.get("id")
                                                   and i.get("state") == "cancelled", "the clicked download cancelled")
        direct_get("https://public.test:8443/dl/release?gate=click")
        # 6. A download that fails.
        out["items"]["broken"] = download(st, dl_url("broken", "broken.bin", 100000, "F", first=20000),
                                          "a download cut off", end=("failed",))
        # 6b. Compressed downloads (D128): the promised length is of the
        # compressed bytes, so it says nothing about the file's size. The
        # slow download, waited for by id, is marked seen first, so that
        # `download` waits for these.
        DL_SEEN.add((out["items"].get("slow") or {}).get("id"))
        out["items"]["gzip"] = download(st, dl_url("gzip", "packed.bin", 20000, noise="1"), "a gzip download, whole",
                                        end=("finished", "failed"))
        out["items"]["gzip-cut"] = download(st, dl_url("gzip", "packed-cut.txt", 200000, "Q", cut="1"),
                                            "a gzip download cut off", end=("finished", "failed"))
        # 7. The button in the other states.
        handled(st, "bar", {"type": "toggle-pane"})
        button_seen(st, "the pane open", 1200, out["button"])
        # New (the bar's, M5 T13) makes a terminal, page e3 in row e4: the typed
        # addresses all went to e1, the page the first one made.
        if new_terminal(st, entry="e3"):
            button_seen(st, "a terminal focused", 1200, out["button"])
        t = time.time()
        xdo("windowsize", wid, "480", "400")
        if logged(lambda e: e["event"] == "layout" and e["detail"]["width"] == 480, "the views laid out at 480 wide",
                  after=t):
            button_seen(st, "a narrow window (480 wide)", 480, out["button"])

    log = steps_run(None, drive, data_dir=data, cwd=str(cwd), extra={"HOME": str(home), "UB_TEST_SHELL": BASH})
    ev = events(log)
    p = paths()
    lists = dl_states(ev)
    last = lists[-1] if lists else None
    items = dl_items(last)
    label = "downloads"
    check(f"{label}: control: the server was asked for the known file", any(x.startswith("/dl/file?name=known.txt")
                                                                             for x in p), p[-5:])
    print(f"     (reported, not checked) download events: "
          f"{[e['event'] for e in ev if 'download' in e['event']][:6]}")

    # Where it goes.
    known = out["items"].get("known") or {}
    check(f"{label}: a known file is listed finished, its size received",
          known.get("state") == "finished" and known.get("received") == 5000 and known.get("total") == 5000, known)
    check(f"{label}: it is saved in the system Downloads folder (XDG: $HOME/Fetched), whole",
          file_text(folder / "known.txt") == dl_body("K", 5000), sorted(x.name for x in folder.iterdir()))
    check(f"{label}: the list names the file where it is (path, name)",
          known.get("path") and Path(known["path"]) == folder / "known.txt" and known.get("name") == "known.txt",
          known)
    check(f"{label}: nothing is written to the working folder", list(cwd.iterdir()) == [], list(cwd.iterdir()))
    check(f"{label}: nothing is written to a guessed ~/Downloads", not (home / "Downloads").exists(),
          list((home / "Downloads").iterdir()) if (home / "Downloads").exists() else None)

    # The button.
    for state in ["the empty view", "a page shown, after a download", "the list open", "a download running",
                  "the pane open", "a terminal focused", "a narrow window (480 wide)"]:
        ok, r = out["button"].get(state, (False, "not read"))
        check(f"{label}: the Downloads button is on the bar and visible: {state}", ok, r)

    # The list.
    opened = out.get("opened")
    check(f"{label}: a real click on the button opens the list, with the known file in it",
          opened is not None and [i.get("name") for i in dl_items(opened)][:1] == ["known.txt"], opened)
    started = []
    for d in lists:
        for i in dl_items(d):
            if i.get("id") not in started:
                started.append(i.get("id"))
    check(f"{label}: the list holds this run's downloads (all {3 + len(hostile) + len(long) + len(edge) + 6}), newest first",
          len(started) == 3 + len(hostile) + len(long) + len(edge) + 6 and [i.get("id") for i in items] == started[::-1],
          ([i.get("name") for i in items], started))
    part = out.get("part") or {}
    check(f"{label}: progress: a running download shows bytes received part way, of its total",
          part.get("total") == SLOW and isinstance(part.get("received"), int) and 0 < part["received"] < SLOW, part)
    slow = out["items"].get("slow") or {}
    check(f"{label}: progress: then finished, everything received, the file whole",
          slow.get("received") == SLOW and file_text(folder / "slow.bin") == dl_body("S", SLOW),
          (slow, (folder / "slow.bin").exists()))

    # A clashing name.
    a, b = out["items"].get("clash-a") or {}, out["items"].get("clash-b") or {}
    check(f"{label}: a clashing name: the file already there is untouched",
          file_text(folder / "same.txt") == b"seeded\n", file_text(folder / "same.txt"))
    names = [i.get("name") for i in (a, b)]
    check(f"{label}: a clashing name: each download gets its own numbered name, in the folder",
          all(isinstance(n, str) and n != "same.txt" and n.startswith("same") and re.search(r"\d", n)
              for n in names) and len(set(names)) == 2 and all(under(i.get("path"), folder) for i in (a, b)),
          names)
    check(f"{label}: a clashing name: both saved whole, neither overwritten",
          file_text(a.get("path")) == dl_body("A", 3000) and file_text(b.get("path")) == dl_body("B", 3000),
          [x.name for x in folder.iterdir()])

    # Hostile names.
    for name, fill, q in hostile:
        it = out["items"].get(fill) or {}
        how = f"{name!r}{' (encoded)' if q else ''}"
        check(f"{label}: the hostile name {how}: saved in the Downloads folder under a clean name, whole",
              it.get("state") == "finished" and under(it.get("path"), folder) and clean_name(it.get("name"))
              and Path(it["path"]).name == it.get("name") and file_text(it.get("path")) == dl_body(fill, 2000), it)
    named = [(out["items"].get(f) or {}).get("name") for _, f, _ in hostile if f in not_plain]
    check(f"{label}: a name that isn't a plain file name ('..', '.', empty) is saved as 'download', numbered (D123)",
          len(named) == 3 and len(set(named)) == 3
          and all(isinstance(n, str) and re.fullmatch(r"download( \(\d+\))?", n) for n in named), named)
    # M5 T7: the browser's own numbering (`numbered`, for a name it
    # replaced), as wry numbers: the first free of the name, then (1), (2),
    # in turn. The third is the one that needs the count to go up from (1):
    # a count that went down gave "download (0)".
    check(f"{label}: ... numbered in turn: the third of the same name is 'download (2)' (after 'download', "
          "'download (1)')", named == ["download", "download (1)", "download (2)"], named)
    # The run's XDG_RUNTIME_DIR (WORK/run) is left out: it holds sockets and
    # the document portal's FUSE mount (run/doc), which can't be stat'ed
    # once the portal has gone, and no download is written there.
    stray = [str(x) for x in WORK.rglob("*") if WORK / "run" not in x.parents and x.is_file()
             and x.parent != folder and any(f in x.name for f in ["ub-escape", "-red.txt"])]
    check(f"{label}: no hostile name lands outside the Downloads folder", stray == [], stray)

    # Over-long names (D136).
    for name, fill, q, ext in long:
        it = out["items"].get(fill) or {}
        n = it.get("name")
        stem = name[:len(name) - len(ext)] if ext else name
        cut = n[:len(n) - len(ext)] if isinstance(n, str) and ext else n
        check(f"{label}: a name of {len(name.encode())} bytes{' (multi-byte)' if q else ''}{'' if ext else ', no extension'}"
              f": saved whole, in the folder, under a name of at most 255 bytes",
              it.get("state") == "finished" and under(it.get("path"), folder) and isinstance(n, str)
              and len(n.encode()) <= 255 and file_text(it.get("path")) == dl_body(fill, 2000), it)
        check(f"{label}: a name of {len(name.encode())} bytes{' (multi-byte)' if q else ''}: it keeps its extension ({ext or 'none'}), and the part"
              f" before it is cut at a whole character and ends with '…'",
              isinstance(n, str) and n.endswith(ext) and isinstance(cut, str) and cut.endswith("…")
              and stem.startswith(cut[:-1]) and len(cut) > 1, n)

    # M5 T7: a name at the limit, one over it (NAME_MAX), no size given,
    # Content-Encoding: identity.
    for name, fill, q, what in edge:
        it = out["items"].get(fill) or {}
        check(f"{label}: the download {what!r} ends finished, saved whole in the folder",
              it.get("state") == "finished" and under(it.get("path"), folder)
              and file_text(it.get("path")) == dl_body(fill, 7000), it)
    kept, cut = out["items"].get("X1") or {}, out["items"].get("X2") or {}
    check(f"{label}: a name of exactly {NAME_MAX} bytes (the longest kept, D136) is kept whole",
          kept.get("name") == edge[0][0] and Path(kept.get("path") or "/").name == edge[0][0], kept.get("name"))
    n = cut.get("name")
    check(f"{label}: a name of {NAME_MAX + 1} bytes is cut to exactly {NAME_MAX} (the extension kept, the rest "
          "marked with '…')", n == "O" * (NAME_MAX - len("….txt".encode())) + "….txt"
          and len(n.encode()) == NAME_MAX, (n, len(n.encode()) if isinstance(n, str) else None))
    for fill, ext in (("L1", ".txt"), ("L3", "")):
        n = (out["items"].get(fill) or {}).get("name")
        check(f"{label}: an over-long name ({fill}, all one-byte characters) is cut to exactly {NAME_MAX} bytes, "
              "the longest allowed", isinstance(n, str) and len(n.encode()) == NAME_MAX,
              (n, len(n.encode()) if isinstance(n, str) else None))
    for fill, what in (("X3", "no size given (no Content-Length)"), ("X4", "Content-Encoding: identity")):
        it = out["items"].get(fill) or {}
        # Its states once bytes have come: the first, from before the
        # response's first bytes, has no total for any download.
        shown = [i.get("total") for d in lists for i in dl_items(d) if it.get("id") and i.get("id") == it.get("id")
                 and (i.get("received") or 0) > 0]
        want = None if fill == "X3" else 7000
        check(f"{label}: a download with {what} shows {'no total' if want is None else 'its length as its total'} "
              f"once its bytes come, and every byte received", shown != [] and all(t == want for t in shown)
              and it.get("received") == 7000, (sorted(set(map(str, shown))), it.get("received")))

    # Cancel and failure.
    cid = out.get("cancel-id")
    check(f"{label}: cancel: a running download, cancelled, is listed cancelled", bool(out.get("cancelled")),
          out.get("cancelled"))
    ends = [i.get("state") for i in items if cid and i.get("id") == cid]
    check(f"{label}: cancel: it stays cancelled after the server sends the rest", ends == ["cancelled"], ends)
    check(f"{label}: cancel: the file is not there whole",
          file_text(folder / "cancel.bin") != dl_body("C", SLOW), (folder / "cancel.bin").exists())
    check(f"{label}: cancel by a real click: the list's Cancel button is there and visible",
          bool(out.get("click-button")) and out["click-button"][1] is True, out.get("click-button"))
    check(f"{label}: cancel by a real click: pressed while the progress changes, the download is cancelled",
          bool(out.get("click-cancelled")), out.get("click-cancelled"))
    broken = out["items"].get("broken") or {}
    check(f"{label}: a download cut off is listed failed", broken.get("state") == "failed", broken)
    gz = out["items"].get("gzip") or {}
    check(f"{label}: a gzip download that arrived whole is listed finished, the file whole and decoded",
          gz.get("state") == "finished" and file_text(gz.get("path")) == dl_noise(20000), gz)
    gcut = out["items"].get("gzip-cut") or {}
    for what, it in [("whole", gz), ("cut off", gcut)]:
        shown = [i.get("total") for d in lists for i in dl_items(d) if it.get("id") and i.get("id") == it.get("id")]
        check(f"{label}: a gzip download ({what}) shows no total: its promised length is of the compressed bytes",
              it != {} and shown != [] and all(t is None for t in shown), sorted(set(map(str, shown))))
    print(f"     (reported, not checked) a gzip download cut off ends {gcut.get('state')!r}, "
          f"{gcut.get('received')} bytes, the file {'there' if gcut.get('path') and Path(gcut['path']).exists() else 'not there'}")
    bid = broken.get("id") or next((i.get("id") for d in lists for i in dl_items(d) if i.get("name") == "broken.bin"),
                                   None)
    shown = [i.get("state") for d in lists for i in dl_items(d) if bid and i.get("id") == bid]
    check(f"{label}: a download cut off is never shown finished (D128: fewer bytes than promised)",
          bid is not None and "finished" not in shown, sorted(set(shown)))

    # 8. A relaunch: the list is empty, the files stay.
    kept = sorted(x.name for x in folder.iterdir())
    relaunch = {"button": {}}

    def again(st):
        wid = window_id()
        if wid and bar_ready():
            relaunch["opened"] = open_list(st, wid, "after a relaunch", relaunch["button"])
    steps_run(None, again, data_dir=data, cwd=str(cwd), extra={"HOME": str(home)})
    opened = relaunch.get("opened")
    check(f"{label}: after a relaunch, the list opens empty", opened is not None and dl_items(opened) == [] and
          opened.get("items") == [], opened)
    check(f"{label}: after a relaunch, the downloaded files are still there", "known.txt" in kept and
          sorted(x.name for x in folder.iterdir()) == kept, kept)
    named = [str(f.relative_to(data)) for f in data.rglob("*") if f.is_file()
             and str(folder).encode() in f.read_bytes()]
    check(f"{label}: nothing in the data folder names a download (the list is kept in memory only)",
          data.exists() and named == [], named)

    # 9. No Downloads folder (D112): with no XDG setting for it, or one
    # naming a folder that doesn't exist, the browser creates ~/Downloads
    # and saves there, never in the working folder (wry's fallback) or in
    # the missing folder.
    for case, setting in [("no XDG setting", None), ("the XDG setting names a missing folder", "Missing")]:
        fhome = WORK / f"dl-nohome-{time.time_ns()}"
        (fhome / ".config").mkdir(parents=True)
        if setting:
            (fhome / ".config" / "user-dirs.dirs").write_text(f'XDG_DOWNLOAD_DIR="$HOME/{setting}"\n')
        fcwd = WORK / f"dl-nocwd-{time.time_ns()}"
        fcwd.mkdir()
        DL_SEEN.clear()
        got = {}

        def fallback(st):
            if window_id() and bar_ready():
                got["item"] = download(st, dl_url("file", "fallback.txt", 1500, "Z"), f"{case}: a download",
                                       end=("finished", "failed", "cancelled"))
        steps_run(None, fallback, cwd=str(fcwd), extra={"HOME": str(fhome)})
        it = got.get("item") or {}
        made = fhome / "Downloads"
        check(f"{label}: {case}: the download is listed finished, saved in a new $HOME/Downloads",
              it.get("state") == "finished" and it.get("path") and Path(it["path"]) == made / "fallback.txt", it)
        check(f"{label}: {case}: $HOME/Downloads was created and holds the file whole",
              file_text(made / "fallback.txt") == dl_body("Z", 1500),
              sorted(x.name for x in made.iterdir()) if made.is_dir() else None)
        check(f"{label}: {case}: nothing is written to the working folder", list(fcwd.iterdir()) == [],
              list(fcwd.iterdir()))
        if setting:
            check(f"{label}: {case}: the missing folder is not created", not (fhome / setting).exists(),
                  (fhome / setting).exists())

    # 10. A download the browser refuses (no Downloads folder can be had: no
    # XDG setting, and $HOME/Downloads is a file, so it can't be made) is
    # listed failed, not cancelled: the user didn't cancel it.
    rhome = WORK / f"dl-refuse-{time.time_ns()}"
    (rhome / ".config").mkdir(parents=True)
    (rhome / "Downloads").write_text("not a folder\n")
    rcwd = WORK / f"dl-refusecwd-{time.time_ns()}"
    rcwd.mkdir()
    DL_SEEN.clear()
    refused = {}

    def refuse(st):
        if window_id() and bar_ready():
            refused["item"] = download(st, dl_url("file", "refused.txt", 1500, "R"), "a refused download",
                                       end=("finished", "failed", "cancelled"))
    steps_run(None, refuse, cwd=str(rcwd), extra={"HOME": str(rhome)})
    it = refused.get("item") or {}
    check(f"{label}: a download the browser refuses (no Downloads folder can be made) is listed failed",
          it.get("state") == "failed", it)
    check(f"{label}: a refused download writes nothing, in the working folder or the home folder",
          list(rcwd.iterdir()) == [] and not [x for x in rhome.rglob("refused*")]
          and (rhome / "Downloads").read_text() == "not a folder\n",
          (list(rcwd.iterdir()), [str(x) for x in rhome.rglob("refused*")]))


def scenario_download_buttons():
    """M5 T5, UB-P8 (the Human's rule, D121's: buttons in our interface
    don't appear and disappear), on Linux. Each item in the downloads list
    has its Cancel button for as long as it is listed: shown while it runs,
    and still shown once it has ended (finished or failed), where it is
    disabled: a real click on it sends nothing. Pause and Resume, which
    Linux never has (D101), are never made, so they can't appear either.

    Three downloads, the list open (a real click): A and B held part way
    (/dl/slow with their own gates), C cut off (failed). The bar's elements
    are read with A and B running, and again once A has finished. Then A's
    Cancel and C's are clicked, and then B's, which is enabled: the bar's
    messages reach the browser in the order they are sent, so B's
    cancel-download arriving with none for A or C before it shows that the
    clicks on A's and C's sent nothing, with no wait on a time.

    Fails on master: an ended item's Cancel is hidden, and every item has
    Pause and Resume, hidden."""
    reset_server_log()
    DL_SEEN.clear()
    home, folder = downloads_home()
    out = {"button": {}}

    def running(name, t):
        return dl_latest(lambda i: i.get("name") == name and i.get("state") == "running"
                         and isinstance(i.get("received"), int) and i["received"] > 0, f"{name} running", after=t)

    def drive(st):
        wid = window_id()
        if not (wid and bar_ready()):
            return
        out["opened"] = open_list(st, wid, "the empty view", out["button"])
        a = running("p8-a.bin", st.send("bar", {"type": "navigate", "input": dl_url(
            "slow", "p8-a.bin", SLOW, "A", first=SLOW_FIRST, gate="p8-a")}))
        b = running("p8-b.bin", st.send("bar", {"type": "navigate", "input": dl_url(
            "slow", "p8-b.bin", SLOW, "B", first=SLOW_FIRST, gate="p8-b")}))
        c = download(st, dl_url("broken", "p8-c.bin", 100000, "C", first=20000), "a download cut off", end=("failed",))
        if not (a and b and c):
            return
        out["ids"] = ids = {"a": a.get("id"), "b": b.get("id"), "c": c.get("id")}
        out["running"] = bar_items_live(st, "A and B running, C failed")
        t = time.time()
        direct_get("https://public.test:8443/dl/release?gate=p8-a")
        out["a-end"] = dl_latest(lambda i: i.get("id") == ids["a"] and i.get("state") == "finished",
                                 "A finished", after=t)
        out["ended"] = items = bar_items_live(st, "A finished, B running, C failed")
        shown = {k: (items or {}).get(f"cancel-{ids[k]}") for k in ids}
        if not (shown["b"] and shown["b"][1] is True):
            return
        t = out["clicked"] = time.time()
        out["ended-clicked"] = []
        for k in ("a", "c"):
            if shown[k] and shown[k][1] is True:
                click_rect(wid, shown[k][0])
                out["ended-clicked"].append(k)
        click_rect(wid, shown["b"][0])
        out["b-msg"] = logged(lambda e: e["event"] == "chrome-message"
                              and step_message({"type": "cancel-download", "id": int(ids["b"][1:])})(e["detail"]["message"]),
                              "B's cancel-download, from its Cancel clicked last", after=t)
        out["b-end"] = dl_latest(lambda i: i.get("id") == ids["b"] and i.get("state") == "cancelled",
                                 "B cancelled", after=t)

    try:
        log = steps_run(None, drive, extra={"HOME": str(home)})
    finally:
        for g in ("p8-a", "p8-b"):
            try:
                direct_get(f"https://public.test:8443/dl/release?gate={g}")
            except Exception:
                pass
    ev = events(log)
    label = "download buttons"
    ids = out.get("ids") or {}
    check(f"{label}: control: the list opened by a real click, and the three downloads started",
          out.get("opened") is not None and len(ids) == 3, (out.get("opened"), ids))
    run, end = out.get("running") or {}, out.get("ended") or {}
    for k, what in [("a", "A (running)"), ("b", "B (running)")]:
        r = run.get(f"cancel-{ids.get(k)}")
        check(f"{label}: control: {what} has its Cancel, shown", bool(r) and r[1] is True, r)
    made = sorted(u for items in (run, end) for u in items
                  if isinstance(u, str) and (u.startswith("pause-") or u.startswith("resume-")))
    check(f"{label}: Linux has no Pause or Resume (D101): none is made for any item, running or ended",
          bool(run) and bool(end) and made == [], made)
    check(f"{label}: control: A finished", bool(out.get("a-end")), out.get("a-end"))
    for k, what in [("a", "A, finished"), ("c", "C, failed"), ("b", "B, still running")]:
        r = end.get(f"cancel-{ids.get(k)}")
        check(f"{label}: {what}, still has its Cancel, shown (it doesn't disappear)", bool(r) and r[1] is True, r)
    clicked = out.get("clicked")
    sent = [e["detail"]["message"] for e in ev if clicked and e["t"] >= clicked and e["event"] == "chrome-message"
            and e["detail"]["message"].startswith("CancelDownload")]
    b_msg = out.get("b-msg")
    check(f"{label}: control: a real click on B's Cancel (enabled) sends its cancel-download, and B is cancelled",
          bool(b_msg) and bool(out.get("b-end")), (sent, out.get("b-end")))
    check(f"{label}: a real click on an ended item's Cancel (A finished, C failed) sends nothing: it is disabled",
          out.get("ended-clicked") == ["a", "c"] and bool(b_msg) and len(sent) >= 1 and step_message({"type": "cancel-download", "id": int(ids.get("b", "d0")[1:])})(sent[0])
          and not any(f'"{ids.get(k)}"' in m for m in sent for k in ("a", "c")), (out.get("ended-clicked"), sent))
    final = [i for i in dl_items(dl_states(ev)[-1] if dl_states(ev) else None) if i.get("id") in (ids.get("a"), ids.get("c"))]
    check(f"{label}: A stays finished and C failed", sorted(i.get("state") for i in final) == ["failed", "finished"],
          final)


# ------------------------------------------------------------------ M4, T5

NP_FIRST, NP_TYPED = "http://localhost:8080/np-first", "http://localhost:8080/np-typed"


def scenario_new_page():
    """M4 T5, D118 (which replaced D98): New opens a launcher, our own
    screen (level 1) in the new row, holding a Terminal button, and leaves
    the keyboard in the bar's address field, so typing needs no click.
    Typing an address there loads that page in the launcher's row; the
    Terminal button makes a terminal in that row, whose shell runs. Each run
    starts from a file holding one page row (e2), and reads the pane's rows
    after New and after each. Needs the step ui-rects (specified above
    make_terminal) to find the button, which is pressed with a real click.
    That the launcher refuses navigation as our other views do is
    chrome-lock's; a file dropped on it is T4's (D97).

    1. New by a real click on the bar's New button (M5 T13: New is the
       bar's, D131), with e2 selected and
       loaded, then an address typed with real keys and no click: the keys
       can only reach the address field if New left it with the keyboard.
    2. New (the bar's message), then the Terminal button."""
    reset_server_log()
    want_focus = [field_focus_colour()]

    def pane_after(label, ok, after):
        return logged(lambda e: e["event"] == "pane" and ok(e["detail"]), f"the pane's rows {label}", after=after)

    def rows_of(detail):
        """A pane state's rows as (row id, selected, [left detail, right detail or None])."""
        return [(r.get("id"), r.get("selected"), (r.get("left") or {}).get("detail"),
                 (r.get("right") or {}).get("detail") if r.get("right") else None) for r in (detail or {}).get("rows", [])]

    def second(detail, want):
        rows = rows_of(detail)
        return len(rows) == 2 and rows[0] == ("e2", False, rows[0][2], None) and rows[1][:2] == ("e4", True) \
            and rows[1][3] is None and want(rows[1][2])

    def terminals(ev, a=None, b=None):
        return [e["detail"] for e in ev if (e["event"] == "terminal-ready" or
                (e["event"] == "entry-opened" and e["detail"]["kind"] == "terminal"))
                and (a is None or e["t"] >= a) and (b is None or e["t"] < b)]

    def content_views(ev, a, b=None):
        """The content views (web pages) built in [a, b): the launcher is ours, not one."""
        return [e["detail"] for e in ev if e["event"] == "entry-opened" and e["detail"]["kind"] == "page"
                and a is not None and e["t"] >= a and (b is None or e["t"] < b)]

    def in_row(ev, items, a, b=None):
        """Whether the launcher's Terminal button sits in the shown row: the
        last arrange in [a, b) shows row e4 alone, and the button, in the
        view named "launcher", lies inside that row's area (`left`)."""
        arr = [e["detail"] for e in ev if e["event"] == "arrange" and a is not None and e["t"] >= a
               and (b is None or e["t"] < b)]
        last = arr[-1] if arr else None
        btn = ui_shown(items, LAUNCHER_TERMINAL)
        if not (last and btn and last.get("selected") == "e4" and len(last.get("shown") or []) == 1):
            return False, (last, btn)
        L, r = last.get("left"), btn[0].get("rect")
        inside = isinstance(L, list) and isinstance(r, list) and len(r) == 4 and L[0] <= r[0] \
            and L[1] <= r[1] and r[0] + r[2] <= L[0] + L[2] and r[1] + r[3] <= L[1] + L[3]
        return btn[0].get("view") == "launcher" and inside, (L, btn)

    # 1. New, then typing.
    data = WORK / f"np-type-{time.time_ns()}"
    write_rows(data, [("e2", ("e1", NP_FIRST, "page"), None)])
    seen = {}

    def typing(st):
        wid = window_id()
        if not (wid and bar_ready() and logged(loaded("e1"), "the first page, e1, to load")):
            return
        seen["before"] = ui_rects(st, "np-before")
        seen["t_new"], _ = click_bar_new(st, wid, "np-bar")
        if seen["t_new"] is None:
            return
        new = logged(lambda e: e["event"] == "chrome-message" and e["detail"]["message"] == "New",
                     "the click's New", after=seen["t_new"])
        if not (new and pane_after("after New", lambda d: len(d.get("rows", [])) == 2, new["t"])):
            return
        seen["field"] = shows(lambda: XCONN.rgb(wid, [FIELD_BORDER]), lambda v: v == want_focus,
                              "the address field focused after New")
        seen["launcher"] = terminal_button(st, "np-launcher")
        # Typed with no click first: the keys go where the keyboard is.
        seen["t_type"] = time.time()
        xdo("type", "--delay", "15", "localhost:8080/np-typed")  # --delay: input pacing, not a wait
        xdo("key", "Return")
        nav = logged(lambda e: e["event"] == "chrome-message" and e["detail"]["message"].startswith("Navigate")
                     and "np-typed" in e["detail"]["message"], "the typed address to reach the browser",
                     after=seen["t_type"])
        if not (nav and finished(NP_TYPED, after=nav["t"]) and bar_shows(NP_TYPED, after=nav["t"])):
            return
        pane_after("after the typed page loads", lambda d: second(d, lambda x: x == "localhost"), nav["t"])
        seen["loaded"] = ui_rects(st, "np-loaded")

    log = steps_run(None, with_setup([("bar", {"type": "toggle-pane"}), ("pane", {"type": "select", "row": "e2"})],
                                     typing), data_dir=data, extra={"UB_TEST_SHELL": BASH})
    ev = events(log)
    t_new, t_type = seen.get("t_new"), seen.get("t_type")
    label = "launcher, typed"
    check(f"{label}: control: our views answered where their elements are (ui-rects), the pane's among them",
          bool(seen.get("before")) and any(i.get("view") == "pane" for i in seen["before"]), seen.get("before"))
    check(f"{label}: control: e1 was loaded and shown before New", "/np-first" in paths(), paths())
    check(f"{label}: control: the bar's New button was clicked", t_new is not None, seen)
    check(f"{label}: control: with no launcher shown, no Terminal button shows (it is part of the launcher)",
          seen.get("before") is not None and not ui_shown(seen["before"], LAUNCHER_TERMINAL),
          ui_shown(seen.get("before"), LAUNCHER_TERMINAL))
    msgs = [e["detail"]["message"] for e in ev if e["event"] == "chrome-message" and t_new is not None
            and e["t"] >= t_new and (t_type is None or e["t"] < t_type)]
    check(f"{label}: the click on New sends New, and only it", msgs == ["New"], msgs)
    after_new = last_pane(ev, t_new, t_type) if t_new is not None else None
    check(f"{label}: after New, a new row e4 at the end, selected, holds one thing, not a terminal; e2 is left alone",
          second(after_new, lambda x: x != "Terminal"), rows_of(after_new))
    check(f"{label}: New makes no terminal (no terminal view built, no shell started)", terminals(ev) == [],
          terminals(ev))
    check(f"{label}: the launcher is not a web page (no content view built by New)",
          t_new is not None and content_views(ev, t_new, t_type) == [], content_views(ev, t_new, t_type))
    ok, why = in_row(ev, seen.get("launcher"), t_new, t_type)
    check(f"{label}: the launcher, one of our own views, shows in the new row with its Terminal button", ok, why)
    check(f"{label}: after New, the address field has the keyboard: shown focused on screen",
          seen.get("field") == want_focus, (seen.get("field"), want_focus))
    nav_msgs = [e["detail"]["message"] for e in ev if e["event"] == "chrome-message" and t_type is not None
                and e["t"] >= t_type]
    check(f"{label}: an address typed after New, with no click, reaches the browser",
          any(m.startswith("Navigate") and "np-typed" in m for m in nav_msgs), nav_msgs)
    check(f"{label}: the server is asked for the typed address", "/np-typed" in paths(), paths())
    end = last_pane(ev, t_type) if t_type is not None else None
    check(f"{label}: the typed page loads in the launcher's row: still two rows, e4 selected, now the typed page",
          second(end, lambda x: x == "localhost"), rows_of(end))
    nav = read_nav(data)
    shape = [(r, [(p.get("kind"), p.get("url")) for p in pages]) for r, pages in nav_rows(nav) or []] if nav else None
    check(f"{label}: the file holds the two rows, row e4 the typed page",
          shape == [("e2", [("page", NP_FIRST)]), ("e4", [("page", NP_TYPED)])], nav)
    check(f"{label}: once the typed page has replaced the launcher, no Terminal button shows",
          seen.get("loaded") is not None and not ui_shown(seen["loaded"], LAUNCHER_TERMINAL), seen.get("loaded"))

    # 2. New, then the Terminal button.
    reset_server_log()
    data = WORK / f"np-button-{time.time_ns()}"
    write_rows(data, [("e2", ("e1", NP_FIRST, "page"), None)])
    seen = {}

    def button(st):
        wid = window_id()
        if not (wid and bar_ready()):
            return
        new = handled(st, "bar", {"type": "new"})
        if not (new and pane_after("after New", lambda d: len(d.get("rows", [])) == 2, new["t"])):
            return
        seen["t_new"] = new["t"]
        seen["field"] = shows(lambda: XCONN.rgb(wid, [FIELD_BORDER]), lambda v: v == want_focus,
                              "the address field focused after New")
        found = {}
        t = seen["t_press"] = press_terminal_button(st, "np-button", found)
        seen["launcher"] = found.get("items")
        if not t:
            return
        opened = logged(lambda e: e["event"] == "entry-opened" and e["detail"]["kind"] == "terminal",
                        "the button to make a terminal", after=t)
        if not (opened and logged(is_event("terminal-ready", entry=opened["detail"]["entry"]),
                                  "the terminal to be ready", after=opened["t"])):
            return
        st.send("type", "echo np-$((6*7))\r")
        seen["screen"] = screen_until(st, lambda x: "np-42" in x.replace("echo np-$((6*7))", ""), "the echo's output")
        pane_after("after the button", lambda d: second(d, lambda x: x == "Terminal"), t)
        seen["after"] = ui_rects(st, "np-terminal")

    log = steps_run(None, button, data_dir=data, extra={"UB_TEST_SHELL": BASH})
    ev = events(log)
    t_new, t_press = seen.get("t_new"), seen.get("t_press")
    label = "launcher, Terminal button"
    after_new = last_pane(ev, t_new, t_press) if t_new is not None else None
    check(f"{label}: after New, a new row e4 at the end, selected, holds one thing, not a terminal",
          second(after_new, lambda x: x != "Terminal"), rows_of(after_new))
    check(f"{label}: New alone makes no terminal", t_new is not None and terminals(ev, None, t_press) == [],
          terminals(ev, None, t_press))
    check(f"{label}: the launcher is not a web page (no content view built by New)",
          t_new is not None and content_views(ev, t_new) == [], content_views(ev, t_new))
    ok, why = in_row(ev, seen.get("launcher"), t_new, t_press)
    check(f"{label}: the launcher, one of our own views, shows in the new row with its Terminal button", ok, why)
    check(f"{label}: after New, the address field has the keyboard: shown focused on screen",
          seen.get("field") == want_focus, (seen.get("field"), want_focus))
    check(f"{label}: control: the Terminal button was clicked", t_press is not None, seen)
    made = [t_press is not None and e["t"] >= t_press for e in ev
            if e["event"] == "entry-opened" and e["detail"]["kind"] == "terminal"]
    check(f"{label}: the button makes one terminal (after the click), and only one", made == [True], made)
    sc = seen.get("screen") or ""
    check(f"{label}: the terminal's shell runs: input reaches it and its output comes back", "np-42" in sc, sc[-200:])
    end = last_pane(ev, t_press) if t_press is not None else None
    check(f"{label}: the terminal is in the launcher's row: still two rows, e4 selected, now a terminal",
          second(end, lambda x: x == "Terminal"), rows_of(end))
    nav = read_nav(data)
    shape = [(r, [p.get("kind") for p in pages]) for r, pages in nav_rows(nav) or []] if nav else None
    check(f"{label}: the file holds the two rows, row e4 the terminal (made by the button)",
          made == [True] and shape == [("e2", ["page"]), ("e4", ["terminal"])], nav)
    check(f"{label}: once the terminal has replaced the launcher, no Terminal button shows",
          seen.get("after") is not None and not ui_shown(seen["after"], LAUNCHER_TERMINAL), seen.get("after"))
    check(f"{label}: nothing was loaded from the server (the launcher asks for nothing)",
          not any("np-" in q for q in paths()), paths())


# ------------------------------------------------- M5 T12 and T13: the bar
#
# M5 T12: a link, or a URL as text, dropped on the address field opens in
# the focused row as a typed address would, with the same checks (D20's
# request policy, D147's refusals). M5 Q10 (the Human): a file dropped
# there opens too, as its file: address typed would. As in other browsers:
# a link or a file dropped on Chrome's or Firefox's address bar opens in
# the current tab.
# M5 T13: New sits on the bar, left of the address field (D131), opens the
# launcher (D118) as the pane's New did, and is gone from the pane.
#
# What these scenarios read, beyond what is specified above:
#   navigation {url, user, decision}  a dropped address the checks refuse
#            is logged as a typed one is (main.md, `user_address`): its
#            decision Refuse(...) as the policy gives it, and for a file:,
#            data: or blob: address dragged from one of our web pages
#            Refuse(FromPage), as on the launcher (D147).
#   page-load {entry, started, user, url}  a dropped address that opens
#            commits as a typed one does: user true.
#   bar-rects  the bar's New is button#new (its id), listed as every bar
#            button is; the address field is div#display (BAR_FIELD).
#   pane-rects the pane holds no button#new, shown or not.
#   chrome-message "New"  the bar's New, by a real click on button#new.
# Where on the bar New sits among the other buttons is the build's, so long
# as it is left of the field; the order right of the field is not checked
# (the Human is trying the shield and Downloads there, not a decision).

BAR_NEW = "button#new"  # the bar's New button, by its id
BAR_DRAG = "http://localhost:8080/bar-drag"
T13_FIRST, T13_TYPED = "http://localhost:8080/t13-first", "http://localhost:8080/t13-typed"


def field_drop_point(items):
    """Where a drag is dropped on the address field (window coordinates,
    the bar's CSS pixels being the window's): 60 px into the field from its
    left end, past the shield inside it, at its middle height. None if the
    bar's answer has no visible field."""
    f = (items or {}).get(BAR_FIELD, (None, None))
    r, visible = f
    if not (visible is True and isinstance(r, list) and len(r) == 4):
        return None
    return int(r[0] + 60), int(r[1] + r[3] / 2)


def scenario_bar_drops():
    """M5 T12: drops on the address field. Two rows from the file: e2
    (e1, /bright, never selected) and e4 (e3, /bar-drag, selected). Each
    drop lands 60 px into the address field (field_drop_point). In order:

    1. (D147) a file:, a data: and a blob: link dragged from e3, our own
       web page, are each refused (Refuse(FromPage)), and e3 stays: no
       load in e3 until the next drag; nothing of them loads, ever. Each
       shows the error page in e3's place, the field holding the link's
       address (M5 T9, D141), and the bar's Back leaves it, to e3, for the
       next drag.
    2. (M5 Q10, the Human) a native file from outside (the drag source's
       file window, as a file manager drags one) opens in the focused row,
       e3, as its file: address typed would: committed with user true, its
       page runs, no new row, and the source is told it was copied. While
       it is over the field the bar tells it it may copy (drag-over, never
       drag-refused), as it does the drags of 2b to 5.
    2b. The same file: address dragged from outside as text only opens
       in e3 the same way (committed again, user true; source told copy).
    2c. Two files dragged at once, the first a real file whose file: URL
       is over 8 KiB (deep_file), so its address is refused as a typed one
       is (not an address): the bar takes only the first, which, dropped,
       goes behind the notice icon as any dropped text that isn't an
       address does (M5 T9, Q40): no error page, no load in e3, and the
       second file is never opened.
    3. (D20) a javascript: URL from outside, as text and a URI list, is
       refused as a typed one is, and nothing of it commits.
    4. A URL as text from outside (localhost:8080/red) opens in the
       focused row, e3, as typed: committed with user true, the server
       asked for /red, still two rows, the bar showing it.
    5. e3 back on /bar-drag (typed), a plain link dragged from it (to
       /bright) opens in e3 as typed (user true: not the link's own click,
       which would commit with user false).
    Then the run quits (saving): the file holds the same two rows, e4's
    page /bright, e2's page as it was.

    What fails on the code before T12: the bar refuses every drag from
    outside it (drag-refused), so 1 logs no Refuse(FromPage), and 3, 4 and
    5 never load. What fails on the code before Q10: the bar refuses the
    native file and the two files while they are dragged over it (M5's
    Q18: drag-refused, never drag-over), and takes no file, so nothing of
    2 or 2c opens; the file's address as text (2b) opens as before."""
    if not DRAG_SOURCE.exists():
        check("bar drops: control: the drag source (examples/spike_pane_drag) was built", False, DRAG_SOURCE)
        return
    reset_server_log()
    data = WORK / f"bar-drops-{time.time_ns()}"
    write_rows(data, [("e2", ("e1", "http://localhost:8080/bright", "page"), None),
                      ("e4", ("e3", BAR_DRAG, "page"), None)])
    dropped = WORK / "t12-dropped.html"
    dropped.write_text("""<!doctype html><title>T12 dropped file</title>
<script>new Image().src = 'https://other.test:8443/report/t12-file-loaded';</script>""")
    dropped_url = "file://" + str(dropped)
    second = WORK / "t12-second.html"
    second.write_text("<!doctype html><title>T12 second file</title>")
    second_url = "file://" + str(second)
    deep = deep_file()
    src_out = WORK / f"t12-source-{time.time_ns()}.log"
    seen = {"outside": [], "from_page": []}

    def source_says(what):
        return [ln for ln in (src_out.read_text(errors="replace").splitlines() if src_out.exists() else [])
                if ln.startswith("IPC source ") and f'"ev":"{what}"' in ln]

    def e3_loaded(url, what, after):
        return logged(lambda e: e["event"] == "page-load" and not e["detail"]["started"]
                      and e["detail"]["entry"] == "e3" and e["detail"]["url"] == url, what, after=after)

    def drive(st):
        wid = window_id()
        env = clean_env({"SPIKE_SECONDS": "300", "SPIKE_FILE": str(dropped), "SPIKE_FILES": f"{deep}\n{second}"})
        src = subprocess.Popen(["dbus-run-session", "--", str(DRAG_SOURCE)], env=env, cwd=str(WORK),
                               stdout=open(src_out, "w"), stderr=subprocess.DEVNULL, start_new_session=True)
        try:
            sid = wait_until(lambda: xdo("search", "--onlyvisible", "--name", "spike-source").split(),
                             "the drag source's window", x=True, pids=[src.pid])
            fid = wait_until(lambda: xdo("search", "--onlyvisible", "--name", "spike-file-source").split(),
                             "the drag source's file window", x=True, pids=[src.pid])
            if not (wid and sid and fid and bar_ready()
                    and wait_until(lambda: source_says("source-loaded"), "the drag source's page")):
                return
            bo, so, fo = window_origin(wid), window_origin(sid[0]), window_origin(fid[0])
            if not (bo and so and fo):
                return
            t = seen["select"] = time.time()
            if not (handled(st, "pane", {"type": "select", "row": "e4"})
                    and e3_loaded(BAR_DRAG, "e3 to show /bar-drag", t)):
                return
            at = field_drop_point(bar_rects(st, "t12 field"))
            seen["field"] = at
            if not at:
                return
            fx, fy = bo[0] + at[0], bo[1] + at[1]
            # The source page's items (40 px each) and the file window's.
            items = {"js": (so[0] + 100, so[1] + 220), "address": (so[0] + 100, so[1] + 140),
                     "native": (fo[0] + 200, fo[1] + 20), "natives": (fo[0] + 200, fo[1] + 60),
                     "native_text": (fo[0] + 200, fo[1] + 140)}

            def outside(kind):
                # A click on the source's empty part first clears any
                # selection a drag left (see scenario_outside_drops).
                xdo("mousemove", str(so[0] + 200), str(so[1] + 300), "click", "1")
                n = len(source_says("source-dragend"))
                t0 = time.time()
                ok = drag_onto("bar", *items[kind], fx, fy)
                ended = wait_until(lambda: len(source_says("source-dragend")) > n, f"the source to end the {kind} drag")
                seen["outside"].append((kind, ok and bool(ended), t0))
                return t0

            # 1. From our own page: file:, data:, blob: (the page's items
            # at its top left, 60 px each, the link first).
            for n, scheme in enumerate(PAGE_LINK_SCHEMES):
                t0 = time.time()
                ok = drag_onto("bar", bo[0] + 150, bo[1] + 44 + 60 * (n + 1) + 30, fx, fy)
                hit = logged(lambda e: e["event"] == "navigation" and e["detail"].get("decision") == "Refuse(FromPage)"
                             and str(e["detail"].get("url", "")).startswith(scheme),
                             f"the {scheme} link from the page, dropped on the field, to be refused", after=t0)
                seen["from_page"].append((scheme, ok, t0, bool(hit)))
                page = logged(is_error_page("e3"), f"the error page for the {scheme} link", after=t0)
                held = page and logged(field_holds(page["detail"]["address"]),
                                       f"the field to hold the {scheme} link's address", after=page["t"])
                seen.setdefault("pages", []).append((scheme, page and page["detail"], held and held["detail"]))
                if held and bar_ran(held):
                    back_from_refusal(st, "e3", f"the {scheme} link")
            # 2. A native file from outside; 2b, its address as text; 2c,
            # two files, the first's address refused.
            t0 = seen["native"] = outside("native")
            if not e3_loaded(dropped_url, "the dropped file to load in e3", t0):
                return
            t0 = seen["native_text"] = outside("native_text")
            if not e3_loaded(dropped_url, "the dropped file's address as text to load in e3", t0):
                return
            t0 = seen["natives"] = outside("natives")
            seen["natives_notice"] = logged(lambda e: e["event"] == "address" and e["detail"]["notice"],
                                            "the bar's notice for the refused file", after=t0)
            # 3. A javascript: URL from outside: its error page shows in e3's
            # place (M5 T9), and the next drop, an address, replaces it.
            t0 = seen["js"] = outside("js")
            logged(lambda e: e["event"] == "navigation" and str(e["detail"].get("url", "")).startswith("javascript:")
                   and str(e["detail"].get("decision", "")).startswith("Refuse"),
                   "the javascript: URL dropped on the field to be refused", after=t0)
            seen["js_page"] = logged(is_error_page("e3"), "the error page for the javascript: URL", after=t0)
            # 4. A URL as text from outside.
            t0 = seen["address"] = outside("address")
            if not (e3_loaded("http://localhost:8080/red", "the dropped address to load in e3", t0)
                    and bar_shows("http://localhost:8080/red", after=t0)):
                return
            # 5. Back to /bar-drag, then its plain link.
            t0 = seen["back"] = time.time()
            st.send("bar", {"type": "navigate", "input": "localhost:8080/bar-drag"})
            if not e3_loaded(BAR_DRAG, "e3 back on /bar-drag", t0):
                return
            t0 = seen["link"] = time.time()
            seen["link_ok"] = drag_onto("bar", bo[0] + 150, bo[1] + 44 + 30, fx, fy)
            if e3_loaded("http://localhost:8080/bright", "the dropped link to load in e3", t0):
                seen["end"] = time.time()
        finally:
            if src.poll() is None:
                os.killpg(src.pid, 15)
                if wait_proc(src, "the drag source, after SIGTERM", 10) is None:
                    os.killpg(src.pid, 9)
                    wait_proc(src, "the drag source, after SIGKILL", 10)

    log = steps_run(None, drive, data_dir=data, stop_after=True)
    ev = events(log)
    label = "bar drops"
    ends = []
    for line in src_out.read_text(errors="replace").splitlines() if src_out.exists() else []:
        if line.startswith("IPC source "):
            try:
                m = json.loads(line[len("IPC source "):])
            except json.JSONDecodeError:
                continue
            if m.get("ev") == "source-dragend":
                ends.append((m.get("id"), m.get("dropEffect")))
    # Controls.
    check(f"{label}: control: the field's place was read from the bar (bar-rects)", seen.get("field") is not None, seen)
    check(f"{label}: control: the three links were dragged from the page (file:, data:, blob:)",
          [(s, ok) for s, ok, _, _ in seen["from_page"]] == [(s, True) for s in PAGE_LINK_SCHEMES], seen["from_page"])
    check(f"{label}: control: the five drags from outside were made and ended (native file, its address as text, "
          "two files, javascript:, address)",
          [(k, ok) for k, ok, _ in seen["outside"]]
          == [("native", True), ("native_text", True), ("natives", True), ("js", True), ("address", True)],
          seen["outside"])
    check(f"{label}: control: the source saw each drag end, of the item meant",
          [i for i, _ in ends] == ["s-native-file", "s-native-file-text", "s-native-files", "s-js", "s-address"], ends)
    check(f"{label}: control: the deep file's URL is over 8 KiB",
          len(("file://" + urllib.parse.quote(str(deep))).encode()) > 8 * 1024, len(urllib.parse.quote(str(deep))))
    check(f"{label}: control: the page's own link was dragged", seen.get("link_ok") is True, seen)

    def e3_events(a, b, names=("page-load", "navigation")):
        return [(e["event"], e["detail"]) for e in ev if a is not None and b is not None and a <= e["t"] < b
                and e["event"] in names and e["detail"].get("entry") == "e3"]

    def commits_of(pred):
        return [e["detail"] for e in ev if e["event"] == "page-load" and e["detail"]["started"] and pred(e["detail"]["url"])]

    # 1. D147: a page's file:, data: and blob: links.
    for scheme, _, _, hit in seen["from_page"]:
        check(f"{label}: a {scheme} link dragged from a web page onto the address field is refused (Refuse(FromPage), "
              "D147)", hit, [e["detail"] for e in ev if e["event"] == "navigation" and e["detail"].get("decision") != "Allow"])
    first = seen["from_page"][0][2] if seen["from_page"] else None
    stay = e3_events(first, seen.get("native"), ("page-load",))
    check(f"{label}: e3 stays as it was through the three refused drops (no load in e3)",
          first is not None and seen.get("native") is not None and stay == [], stay)
    leaked = commits_of(lambda u: any(u.startswith(s) for s in PAGE_LINK_SCHEMES) and u != dropped_url)
    check(f"{label}: nothing of the page's file:, data: or blob: links commits anywhere in the run", leaked == [], leaked)
    pages = seen.get("pages", [])
    check(f"{label}: M5 T9: each of the three shows the error page in e3's place, \"This link was refused\", why, and "
          "the link's address, which the field holds (with no notice)",
          [(s, (p or {}).get("heading"), (p or {}).get("reason"), str((p or {}).get("address", "")).startswith(s),
            (h or {}).get("url") == (p or {}).get("address")) for s, p, h in pages]
          == [(s, "This link was refused", FROM_PAGE_REFUSED, True, True) for s in PAGE_LINK_SCHEMES], pages)
    # 2. A native file opens as typed (M5 Q10, the Human).
    nat, txt, two, js0 = seen.get("native"), seen.get("native_text"), seen.get("natives"), seen.get("js")

    def file_commits(a, b):
        return [d for _, d in e3_events(a, b, ("page-load",)) if d.get("started") and d.get("url") == dropped_url]

    fc = file_commits(nat, txt)
    check(f"{label}: M5 Q10: a file from outside dropped on the address field opens in the focused row (committed "
          "in e3), as its address typed would (user)", len(fc) == 1 and fc[0].get("user") is True, e3_events(nat, txt))
    check(f"{label}: ... its page runs (it reported itself)", "/report/t12-file-loaded" in paths(),
          [p for p in paths() if "t12" in p])
    check(f"{label}: ... the source is told it was copied (dropEffect copy)",
          dict(ends).get("s-native-file") == "copy", ends)
    fc = file_commits(txt, two)
    check(f"{label}: M5 Q10: the same file: address dropped from outside as text opens in e3 the same way "
          "(committed, user)", len(fc) == 1 and fc[0].get("user") is True, e3_events(txt, two))
    check(f"{label}: ... the source is told it was copied (dropEffect copy)",
          dict(ends).get("s-native-file-text") == "copy", ends)
    # 2c. Two files, the first's address refused.
    dn = seen.get("natives_notice")
    check(f"{label}: M5 Q10: of two files dropped on the address field the bar takes the first, whose address "
          "(over 8 KiB) is refused as a typed one is (not an address), and, dropped, goes behind the notice icon "
          "(M5 T9, Q40)", bool(dn) and dn["detail"]["notice"] == NOT_AN_ADDRESS_SENTENCE
          and dn["detail"].get("url") == dropped_url, dn and dn["detail"])
    errs = [e["detail"] for e in ev if two is not None and js0 is not None and two <= e["t"] < js0
            and e["event"] == "error-page"]
    check(f"{label}: ... with no error page", two is not None and js0 is not None and errs == [], errs)
    check(f"{label}: ... e3 is left as it is (no load in e3 until the next drag)",
          two is not None and js0 is not None and e3_events(two, js0, ("page-load",)) == [],
          e3_events(two, js0, ("page-load",)))
    second_ev = [(e["event"], e["detail"]) for e in ev if e["event"] in ("navigation", "page-load")
                 and e["detail"].get("url") == second_url]
    check(f"{label}: ... and the second file is never opened (the bar takes only a drop's first item)",
          second_ev == [], second_ev)
    leaked = [e["detail"]["url"][:80] for e in ev if e["event"] == "address" and "%C3%A9%C3%A9" in e["detail"]["url"]]
    check(f"{label}: ... and the field never holds the refused file's URL", leaked == [], leaked)

    def bar_told(a, b):
        return [e["event"] for e in ev if a is not None and b is not None and a <= e["t"] < b
                and e["event"] in ("drag-over", "drag-refused") and e["detail"].get("view") == "bar"]

    for what, a, b in (("the file", nat, txt), ("the file's address as text", txt, two), ("the two files", two, js0),
                       ("the javascript: URL", js0, seen.get("address")),
                       ("the URL as text", seen.get("address"), seen.get("back")),
                       ("the page's link", seen.get("link"), seen.get("end"))):
        told = bar_told(a, b)
        check(f"{label}: {what}, dragged over the field, is told it may copy (drag-over, never drag-refused: the "
              "cursor shows a drop)", "drag-over" in told and "drag-refused" not in told, told)
    check(f"{label}: the URL as text's source is told it was copied (dropEffect copy)",
          dict(ends).get("s-address") == "copy", ends)
    # 3. D20: a javascript: URL.
    js_ev = [e["detail"] for e in ev if e["event"] == "navigation" and str(e["detail"].get("url", "")).startswith("javascript:")]
    check(f"{label}: a javascript: URL dropped on the address field is refused as a typed one is",
          bool(js_ev) and all(str(d.get("decision", "")).startswith("Refuse") for d in js_ev), js_ev)
    check(f"{label}: ... and nothing of it commits", commits_of(lambda u: u.startswith("javascript:")) == [],
          commits_of(lambda u: u.startswith("javascript:")))
    jp = seen.get("js_page")
    check(f"{label}: ... M5 T9: its error page shows in e3's place, \"This address was refused\"",
          bool(jp) and jp["detail"]["heading"] == "This address was refused" and jp["detail"]["reason"] == SCRIPT_REFUSED
          and jp["detail"]["address"].startswith("javascript:"), jp and jp["detail"])
    # 4. A URL as text from outside.
    a0, a1 = seen.get("address"), seen.get("back")
    red = [d for k, d in e3_events(a0, a1, ("page-load",)) if d.get("started") and d.get("url") == "http://localhost:8080/red"]
    check(f"{label}: a URL dropped from outside as text opens in the focused row (committed in e3), as typed (user)",
          len(red) == 1 and red[0].get("user") is True, e3_events(a0, a1))
    check(f"{label}: ... the server is asked for it", "/red" in paths(), paths())
    elsewhere = [e["detail"] for e in ev if a0 is not None and e["t"] >= a0 and e["event"] == "page-load"
                 and e["detail"].get("url") == "http://localhost:8080/red" and e["detail"].get("entry") != "e3"]
    check(f"{label}: ... and nowhere else (no other page loads it)", elsewhere == [], elsewhere)
    # 5. A link from a page.
    l0 = seen.get("link")
    bright = [d for k, d in e3_events(l0, float("inf"), ("page-load",))
              if d.get("started") and d.get("url") == "http://localhost:8080/bright"]
    check(f"{label}: a link dragged from a web page onto the address field opens in the focused row (committed "
          "in e3), as typed (user, not the link's own click)",
          len(bright) == 1 and bright[0].get("user") is True, e3_events(l0, float("inf")))
    # The rows: no row made or lost by any drop; the file as the end left it.
    sel = seen.get("select")
    rows = [pane_shape(e["detail"]) for e in ev if e["event"] == "pane" and sel is not None and e["t"] >= sel]
    check(f"{label}: no drop makes or ends a row: the pane lists e2 and e4 throughout, from the select on",
          bool(rows) and all(r == [("e2", "e1", None), ("e4", "e3", None)] for r in rows), rows)
    e1_loads = [e["detail"] for e in ev if e["event"] == "page-load" and e["detail"].get("entry") == "e1"]
    check(f"{label}: the unselected row's page, e1, is never loaded (the drops go to the focused row only)",
          e1_loads == [], e1_loads)
    nav = read_nav(data)
    shape = [(r, [(p.get("kind"), p.get("url")) for p in pages]) for r, pages in nav_rows(nav) or []] if nav else None
    check(f"{label}: the file holds the two rows, e4's page the dropped link's",
          shape == [("e2", [("page", "http://localhost:8080/bright")]), ("e4", [("page", "http://localhost:8080/bright")])],
          nav)
    bar_never_saw_a_drag(ev, label)


def new_on_bar(items):
    """D131 for New in a bar-rects answer: New (BAR_NEW) is visible, wholly
    inside the bar's top 44 px, on the field's line (their vertical spans
    overlap), and ends left of the address field (BAR_FIELD). Returns (ok,
    what was seen). While the field is open for typing (a launcher asks
    for an address, D118) the bar shows its input#input in div#display's
    place (both fill the field's box), so that is the field then (M5 T13's
    build: div#display is hidden while the input shows)."""
    new = (items or {}).get(BAR_NEW, (None, None))
    field = (items or {}).get(BAR_FIELD, (None, None))
    if field[1] is not True:
        field = (items or {}).get("input#input", field)
    (n, nv), (f, fv) = new, field
    if not (nv is True and fv is True and isinstance(n, list) and len(n) == 4 and isinstance(f, list) and len(f) == 4):
        return False, {"new": new, "field": field}
    inside = n[0] >= 0 and n[1] >= 0 and n[1] + n[3] <= 44 and n[2] > 0 and n[3] > 0
    line = n[1] < f[1] + f[3] and f[1] < n[1] + n[3]
    left = n[0] + n[2] <= f[0] + 0.5
    return inside and line and left, {"new": n, "field": f}


def click_bar_new(st, wid, label):
    """A real click on the bar's New, where the bar's page says it is (read
    with bar-rects, labelled `label`), then the pointer moved into the
    content area. Returns (the click's time or None, the bar-rects items)."""
    items = bar_rects(st, label)
    r, visible = (items or {}).get(BAR_NEW, (None, None))
    if not (visible is True and isinstance(r, list) and len(r) == 4):
        return None, items
    t = time.time()
    xdo("mousemove", "--window", wid, str(int(r[0] + r[2] / 2)), str(int(r[1] + r[3] / 2)), "click", "1")
    xdo("mousemove", "--window", wid, "700", "500")
    return t, items


def scenario_new_on_bar():
    """M5 T13: New on the bar (D131, D118). Buttons never appear or
    disappear, so New is checked visible and left of the address field in
    every state the runs pass through.

    1. From a file with one row (e2: e1, /t13-first), e2 selected and
       loaded: New is on the bar, left of the field. The pane opened: it
       answers where its elements are (its row e2 among them), and holds no
       New (no button#new at all, shown or hidden); the bar's New is still
       there. A real click on the bar's New sends the bar's New (and no pane
       message), opens a launcher (D118) in a new row e4 at the end,
       selected and focused, its page e3 ready, and leaves the keyboard in
       the address field: shown focused, and an address typed with no
       click opens in the launcher's row. New stays on the bar, left of the
       field, with the launcher and with the typed page.
    2. From no file (the empty view): New is on the bar, left of the field;
       a click on it opens a launcher e1 in row e2, selected; its Terminal
       button makes a terminal there; New is still on the bar with the
       terminal focused.

    What fails on the code before T13: the bar has no New, so every
    "New is on the bar" check and every click on it fails, and the pane
    still has its New."""
    reset_server_log()
    want_focus = [field_focus_colour()]
    seen = {}
    data = WORK / f"t13-page-{time.time_ns()}"
    write_rows(data, [("e2", ("e1", T13_FIRST, "page"), None)])

    def page_run(st):
        wid = window_id()
        t = time.time()
        if not (wid and bar_ready() and handled(st, "pane", {"type": "select", "row": "e2"})
                and logged(loaded("e1"), "e1 to load", after=t)):
            return
        seen["page"] = bar_rects(st, "t13 page")
        t = time.time()
        if not (handled(st, "bar", {"type": "toggle-pane"})
                and logged(lambda e: e["event"] == "arrange" and e["detail"]["pane"] is True, "the pane to open", after=t)):
            return
        t = st.send("pane-rects", "t13-pane")
        hit = logged(lambda e: e["event"] == "pane-rects" and e["detail"]["label"] == "t13-pane",
                     "the pane's answer t13-pane", after=t)
        seen["pane"] = pane_items([hit], "t13-pane") if hit else None
        t_new, seen["pane open"] = click_bar_new(st, wid, "t13 pane open")
        seen["t_new"] = t_new
        if t_new is None:
            return
        opened = logged(lambda e: e["event"] == "entry-opened" and e["detail"]["kind"] == "launcher",
                        "the bar's New to open a launcher", after=t_new)
        entry = opened and opened["detail"]["entry"]
        seen["entry"] = entry
        if not (entry and logged(is_event("launcher-ready", entry=entry), f"the launcher {entry} to be ready",
                                 after=t_new)):
            return
        seen["arrange"] = logged(lambda e: e["event"] == "arrange" and e["detail"]["focus"] == entry,
                                 "the launcher focused", after=t_new)
        seen["field"] = shows(lambda: XCONN.rgb(wid, [FIELD_BORDER]), lambda v: v == want_focus,
                              "the address field focused after the bar's New")
        seen["launcher"] = bar_rects(st, "t13 launcher")
        seen["t_type"] = time.time()
        xdo("type", "--delay", "15", "localhost:8080/t13-typed")  # --delay: input pacing, not a wait
        xdo("key", "Return")
        if logged(lambda e: e["event"] == "page-load" and not e["detail"]["started"] and e["detail"]["entry"] == entry
                  and e["detail"]["url"] == T13_TYPED, "the typed address to load in the launcher's row",
                  after=seen["t_type"]):
            seen["typed"] = bar_rects(st, "t13 typed")

    log = steps_run(None, page_run, data_dir=data)
    ev = events(log)
    label = "New on the bar"
    t_new, t_type = seen.get("t_new"), seen.get("t_type")
    for state in ("page", "pane open", "launcher", "typed"):
        ok, why = new_on_bar(seen.get(state))
        check(f"{label}: New is on the bar, left of the address field ({state})", ok, why)
    pane = seen.get("pane")
    check(f"{label}: control: the pane answered where its elements are, its row e2 among them",
          shown_in_pane(pane, "row e2"), sorted(pane or {})[:12])
    check(f"{label}: the pane has no New (no button#new, shown or hidden)",
          pane is not None and BAR_NEW not in pane, (pane or {}).get(BAR_NEW))
    check(f"{label}: control: the bar's New was clicked", t_new is not None, seen.get("pane open"))
    msgs = [e["detail"]["message"] for e in ev if e["event"] == "chrome-message" and t_new is not None
            and e["t"] >= t_new and (t_type is None or e["t"] < t_type)]
    check(f"{label}: the click on the bar's New sends the bar's New, and only it", msgs == ["New"], msgs)
    pmsgs = [e["detail"]["message"] for e in ev if e["event"] == "pane-message" and t_new is not None
             and e["t"] >= t_new and (t_type is None or e["t"] < t_type)]
    check(f"{label}: ... and no pane message", pmsgs == [], pmsgs)
    after = last_pane(ev, t_new, t_type) if t_new is not None else None
    entry = seen.get("entry")
    rows = [(r.get("id"), r.get("selected"), (r.get("left") or {}).get("id")) for r in (after or {}).get("rows", [])]
    check(f"{label}: it opens a launcher (D118) in a new row e4 at the end, selected, holding the launcher e3",
          entry == "e3" and rows == [("e2", False, "e1"), ("e4", True, "e3")], (entry, rows))
    arr = (seen.get("arrange") or {}).get("detail") or {}
    check(f"{label}: ... the launcher's row shown and the launcher focused",
          arr.get("selected") == "e4" and arr.get("shown") == ["e3"] and arr.get("focus") == "e3", arr)
    check(f"{label}: ... and the address field has the keyboard: shown focused on screen",
          seen.get("field") == want_focus, (seen.get("field"), want_focus))
    typed = [e["detail"] for e in ev if e["event"] == "page-load" and e["detail"]["started"] and t_type is not None
             and e["t"] >= t_type and e["detail"]["url"] == T13_TYPED]
    check(f"{label}: ... so an address typed with no click opens in the launcher's row (e3)",
          [d.get("entry") for d in typed] == ["e3"], typed)

    # 2. The empty view, then a terminal.
    data = WORK / f"t13-empty-{time.time_ns()}"
    data.mkdir(parents=True, exist_ok=True)
    seen = {}

    def empty_run(st):
        wid = window_id()
        if not (wid and bar_ready()):
            return
        seen["empty"] = bar_rects(st, "t13 empty")
        t_new, _ = click_bar_new(st, wid, "t13 empty click")
        seen["t_new"] = t_new
        if t_new is None:
            return
        opened = logged(lambda e: e["event"] == "entry-opened" and e["detail"]["kind"] == "launcher",
                        "the bar's New to open a launcher from the empty view", after=t_new)
        seen["entry"] = opened and opened["detail"]["entry"]
        seen["arrange"] = opened and logged(lambda e: e["event"] == "arrange" and e["detail"]["focus"] == seen["entry"],
                                            "the launcher focused", after=t_new)
        t = press_terminal_button(st, "t13 terminal")
        made = t and logged(lambda e: e["event"] == "entry-opened" and e["detail"]["kind"] == "terminal",
                            "the Terminal button to make a terminal", after=t)
        if made and logged(is_event("terminal-ready", entry=made["detail"]["entry"]), "the terminal to be ready",
                           after=made["t"]):
            seen["terminal"] = bar_rects(st, "t13 terminal")

    log = steps_run(None, empty_run, data_dir=data, extra={"UB_TEST_SHELL": BASH})
    ev = events(log)
    starts = [e["detail"] for e in ev if e["event"] == "arrange"][:1]
    check(f"{label}: control: the run starts in the empty view (nothing selected)",
          bool(starts) and starts[0].get("selected") is None, starts)
    for state in ("empty", "terminal"):
        ok, why = new_on_bar(seen.get(state))
        check(f"{label}: New is on the bar, left of the address field ({state})", ok, why)
    arr = (seen.get("arrange") or {}).get("detail") or {}
    check(f"{label}: from the empty view, the bar's New opens a launcher (e1 in a new row e2), selected and focused",
          seen.get("entry") == "e1" and arr.get("selected") == "e2" and arr.get("focus") == "e1", (seen.get("entry"), arr))


# ------------------------------------------------------------ anchoring (D127)
#
# M4 T15: while the pointer is over an element of a page, content added or
# resized above it doesn't move that element on screen: the page scrolls by
# the same amount. The browser's script runs in the engine's isolated world,
# with no channel to the browser, and the page can't see it. D132 refines
# what stays still: anything under the pointer, clickable or not; in a
# scrolling panel, the panel scrolls for a change inside it and the page for
# a change above it; an embedded frame is one thing on its page. D135: a
# click lands only on what was under the pointer when it last moved; one on
# anything else (the thing swapped under a still pointer) is ignored, and
# any movement of the pointer learns what is under it again. D140: what the
# user does (moves, scrolls by wheel or keys) just happens and what is under
# the pointer is learned after it; what the page does under a still pointer
# (inserting, resizing, swapping, wrapping, scrolling itself, rewriting its
# document) never gets a click through. What is under the pointer is what
# hover sees: a page or frame loaded under a still pointer takes the first
# thing the engine reports there.
#
# No new test-log event or hook: everything is measured by the page and
# reported to the test server (server.py's /anchor page, whose comment lists
# its reports), and acted on with real X input (xdotool). The harness picks
# the moment the page changes through the server's holds (/hold/<key>,
# /release/<key>): the page asks for its hold at load, the harness sees the
# request in the server's log and releases it once the pointer is where it
# should be, so every wait is on an event (D91).
#
# Geometry: the content view starts below the bar (BAR_HEIGHT, 44 px) at any
# width of pane, and the page's button spans the view's width at 250..370 px
# from the page's top, so window point ANCHOR_POINT (x 900, y 44 + 310) is
# over the button with the page unscrolled. The page reports the pointer's
# clientY at the button's mouseover, a control that the point is where the
# harness thinks. ANCHOR_AWAY (x 900, y 22) is on the bar, off the page.

ANCHOR_POINT = (900, 44 + 310)
ANCHOR_AWAY = (900, 22)
ANCHOR_SHIFT = 300  # px: the block inserted, or the banner's growth
ANCHOR_SLACK = 1    # px: getBoundingClientRect's fractions, rounded


def anchor_reports(run, what):
    """The /anchor page's reports anc-<what> for `run`, each its query as a
    dict, in the order the server got them."""
    return [q for p, q in reports("anc-") if p == f"/report/anc-{what}" and q.get("run") == run]


def anchor_report(run, what, after_n=0):
    """Waits for the page's report anc-<what> (the (after_n + 1)-th) and
    returns it; None, with a failed check, if it doesn't come."""
    got = wait_until(lambda: len(anchor_reports(run, what)) > after_n and anchor_reports(run, what)[after_n],
                     f"the anchoring page's report {what} ({run})", alive=CURRENT.get("proc"))
    return got or None


def release(run, name):
    """Answers the page's hold <run>-<name>, once the server has it (the
    page asked), so the page acts now."""
    key = f"{run}-{name}"
    if not wait_server(lambda p: p == f"/hold/{key}", f"the page to ask for its hold {name}"):
        return False
    return direct_get(f"http://127.0.0.1:8080/release/{key}")


def num(q, k):
    try:
        return float(q[k])
    except (TypeError, KeyError, ValueError):
        return None


def near(a, b):
    return a is not None and b is not None and abs(a - b) <= ANCHOR_SLACK


def arrive(wid, shape="", run=None):
    """Moves the pointer onto ANCHOR_POINT in two motions 1 px apart, each
    awaited in the page's own report of it (anc-pmove; in the frame shape,
    the frame's anc-fmove), so the page has seen the pointer move onto the
    spot before anything else happens (WebKit merges motions that come
    faster than the page takes them, so the second is made only once the
    page has had the first). Returns whether both came."""
    what, field = ("fmove", "fx") if shape == "frame" else ("pmove", "px")
    for x in (ANCHOR_POINT[0] - 1, ANCHOR_POINT[0]):
        seen = len(anchor_reports(run, what))
        xdo("mousemove", "--window", wid, "--sync", str(x), str(ANCHOR_POINT[1]))
        if not wait_until(lambda: any(num(q, field) == x for q in anchor_reports(run, what)[seen:]),
                          f"the page's report of the pointer at x {x}", alive=CURRENT.get("proc")):
            return False
    return True


def reopened(run, wid):
    """After the harness released ask-reopen's hold: waits for the
    rewritten page's second anc-ready, moves the pointer off the page and
    back onto the button (arrive), and returns the rewritten page's
    mouseover report (None, with a failed check, if any of it doesn't
    come)."""
    if not anchor_report(run, "ready", after_n=1):
        return None
    xdo("mousemove", "--window", wid, "--sync", *map(str, ANCHOR_AWAY))
    if not arrive(wid, "", run):
        return None
    return anchor_report(run, "over", after_n=1)


def anchor_run(mode, pointer="page", click=True, shape="", then=None, extra=""):
    """One run of /anchor?mode=<mode> (with `shape`, of /anchor-<shape>,
    server.py's other shapes of the page; `extra`, more of its query, such
    as T3's down= and kind=). With ask-insert-twice, once the first
    insertion has settled (`first`) the harness releases act2 and `settled`
    is the second's. With `then` (mode ask-reopen):
    the first release rewrites the page with document.open(), the pointer
    comes back onto the rewritten page's button (reopened), and the change
    is `then`'s, released by the hold act2; `over` is then the rewritten
    page's, and there is no probe. The pointer is moved first onto the
    bar (so the next move is a real motion into the page whatever the run
    before left), then, with pointer="page", onto the button
    (ANCHOR_POINT), and the harness waits for the page's mouseover report.
    The change: hover-insert makes it itself at that mouseover; the ask-
    modes are released by the harness then (pointer="bar": with the pointer
    still on the bar). Once the page reports it settled, the pointer is
    (again) at ANCHOR_POINT and, with `click`, clicks there once, a real
    click. Then the page's probe is released and read. Returns what the page
    reported: {ready, over, settled, click, probe (decoded), scrolls}."""
    reset_server_log()
    run = f"{shape or 'button'}-{mode}-{pointer}-{time.time_ns()}"
    got = {}

    def drive():
        wid = window_id()
        if not wid or not anchor_report(run, "ready") or not logged(loaded("e1"), "the anchoring page to load"):
            return
        got["ready"] = anchor_reports(run, "ready")[0]
        xdo("mousemove", "--window", wid, "--sync", *map(str, ANCHOR_AWAY))
        if pointer == "page":
            arrive(wid, shape, run)
            got["over"] = anchor_report(run, "over")
            if not got["over"]:
                return
        if mode.startswith("ask-") and not release(run, "act"):
            return
        if then:
            got["over"] = reopened(run, wid)
            if not got["over"] or not release(run, "act2"):
                return
        if mode not in ("wheel", "keys"):
            got["settled"] = anchor_report(run, "settled")
        if mode == "ask-insert-twice":
            got["first"] = got["settled"]
            if not got["first"] or not release(run, "act2"):
                return
            got["settled"] = anchor_report(run, "settled", after_n=1)
        if pointer != "page":
            arrive(wid, shape, run)
        if mode == "keys":
            # The keys go to the focused view: a click on the page gives it
            # the focus first (D38), and lands on the button.
            xdo("click", "1")
            got["focus_click"] = anchor_report(run, "click")
        if mode in ("wheel", "keys"):
            got.update(wheel(wid, run, keys=mode == "keys"))
        if click:
            xdo("click", "1")
            got["click"] = anchor_report(run, "click", after_n=1 if mode == "keys" else 0)
        if not then and release(run, "probe"):
            p = anchor_report(run, "probe")
            try:
                got["probe"] = json.loads(p["seen"]) if p else None
            except (KeyError, ValueError):
                got["probe"] = None
        got["scrolls"] = anchor_reports(run, "scroll")
    path = "/anchor" + (f"-{shape}" if shape else "")
    then_q = (f"&then={then}" if then else "") + extra
    run_browser(f"https://public.test:8443{path}?mode={mode}&run={run}{then_q}", during=drive, stop_after=True)
    print(f"     (reported) {shape or 'button'} {mode}{' then ' + then if then else ''}{extra}, pointer on the {pointer}: "
          + json.dumps({k: v for k, v in got.items() if k != "probe"}))
    return got


def wheel(wid, run, keys=False):
    """A real wheel scroll down (one click of button 5) with the pointer
    on the button, or with `keys` a real Page Down, then the page's state
    once the scroll has ended (the engine's scrollend event: WebKitGTK
    animates a wheel scroll over several frames, and fires scrollend at its
    end). Returns {wheel_scrolls, measure}."""
    if keys:
        # Held until the page has scrolled, as a person's key press is:
        # a key's scroll can begin after a quick release.
        xdo("keydown", "Next")
        anchor_report(run, "scroll")
        xdo("keyup", "Next")
    else:
        # One turn: after a quick series of turns the engine can end one
        # scroll and go on with the next turn's, and the user's scroll ends
        # at the first scrollend after their last turn, so the click right
        # after such a series may need a small move (D140's cost, the
        # Human's option B, 2026-11-16).
        xdo("click", "5")
    if not anchor_report(run, "scroll") or not anchor_report(run, "scrollend") or not release(run, "measure"):
        return {}
    return {"wheel_scrolls": len(anchor_reports(run, "scroll")), "measure": anchor_report(run, "measure")}


def visit_frame(wid, run):
    """Moves the pointer into the ask-cover frame (#ff, 370..490 px in the
    page) in two motions, each awaited in the frame's report of it, so the
    frame has had the pointer and learned its link."""
    y = 44 + 430
    for x in (ANCHOR_POINT[0] - 1, ANCHOR_POINT[0]):
        seen = len(anchor_reports(run, "fmove"))
        xdo("mousemove", "--window", wid, "--sync", str(x), str(y))
        if not wait_until(lambda: any(num(q, "fx") == x for q in anchor_reports(run, "fmove")[seen:]),
                          f"the frame's report of the pointer at x {x}", alive=CURRENT.get("proc")):
            return False
    return True


def anchor_swap_run(mode="ask-swap", then=None, shape="", before=None, still=False, ad=False, extra="", nav=True):
    """D135: one run of /anchor?mode=ask-swap (or ask-swap-frame, the link
    in an embedded frame; or ask-reopen then ask-swap, after the page
    rewrote itself with document.open(); with `still`, the pointer is left
    where it is through the rewrite, and with `ad` the rewritten page has
    the link in the button's place). With `shape`, of /anchor-<shape>.
    With `before`, the user does something first: "key", a click (to give
    the page the focus) and a key that scrolls nothing; "wheelup", a wheel
    up at the page's top, which scrolls nothing; "wheel", a wheel turn down (with extra="&cw=1" the
    page cancels it); "sideways", a wheel turn right; "keyhold", a focus
    click and a key held down through the page's change, released after
    it. `extra`: more of the page's query. With ask-cover the pointer
    first visits the frame below the button. The pointer is moved onto the
    button and the page's mouseover awaited, then the page swaps the button
    for a link of the same size, in the same place, under the still pointer.
    A real click there, and a real right click; then the pointer moves by
    1 px and clicks again. With nav=False no link is followed, and none is
    awaited. With ask-swap-insert (M5 T3), once the swap has settled the
    harness releases act2 and awaits the insertion's own settled report
    (`inserted`), all of it before the clicks.
    The first click report must be the second click's (at the moved spot,
    cx exactly one more: clientX is whole pixels), and its counts (n, downs, pdowns, ups: what the page saw)
    show whether the first click reached the page at all, and, still coming
    from the same page, that the first navigated nowhere; the link's
    target (anc-nav) is awaited after it, the second click's navigation.
    Returns {over, settled, click, nav, after_click}."""
    reset_server_log()
    run = f"swap-{mode}-{then}-{time.time_ns()}"
    got = {}

    def drive():
        wid = window_id()
        if not wid or not anchor_report(run, "ready") or not logged(loaded("e1"), "the anchoring page to load"):
            return
        xdo("mousemove", "--window", wid, "--sync", *map(str, ANCHOR_AWAY))
        if mode == "ask-cover" and not visit_frame(wid, run):
            return
        if not arrive(wid, shape, run):
            return
        got["over"] = anchor_report(run, "over")
        if not got["over"]:
            return
        if before == "key":
            xdo("click", "1")
            got["focus_click"] = anchor_report(run, "click")
            xdo("key", "a")
            got["keyup"] = anchor_report(run, "keyup")
        elif before == "wheelup":
            xdo("click", "4")
            got["wheel"] = anchor_report(run, "wheel")
        elif before in ("wheel", "sideways"):
            xdo("click", "--repeat", "3", "5" if before == "wheel" else "7")
            got["wheel"] = anchor_report(run, "wheel")
        elif before == "keyhold":
            xdo("click", "1")
            got["focus_click"] = anchor_report(run, "click")
            xdo("keydown", "a")
        if not release(run, "act"):
            return
        if still:
            if not anchor_report(run, "ready", after_n=1) or not release(run, "act2"):
                return
        elif then:
            got["over"] = reopened(run, wid)
            if not got["over"] or not release(run, "act2"):
                return
        got["settled"] = anchor_report(run, "settled")
        if mode == "ask-swap-insert":
            if not got["settled"] or not release(run, "act2"):
                return
            got["inserted"] = anchor_report(run, "settled", after_n=1)
        if before == "keyhold":
            xdo("keyup", "a")
            got["keyup"] = anchor_report(run, "keyup")
        x = ANCHOR_POINT[0] + 1
        got["mx"] = x
        xdo("click", "1")
        xdo("click", "3")
        xdo("mousemove", "--window", wid, "--sync", str(x), str(ANCHOR_POINT[1]))
        xdo("click", "1")
        got["click"] = anchor_report(run, "click", after_n=1 if got.get("focus_click") else 0)
        if mode == "ask-pagescroll" or not nav:
            return
        got["nav"] = anchor_report(run, "nav")
        click_t = [e["t"] for e in server_log() if e["path"].startswith("/report/anc-click?")]
        nav_t = [e["t"] for e in server_log() if e["path"].startswith("/report/anc-nav?")]
        got["after_click"] = bool(click_t and nav_t and min(nav_t) >= min(click_t))
    then_q = (f"&then={then}" if then else "") + ("&ad=1" if ad else "") + extra
    path = "/anchor" + (f"-{shape}" if shape else "")
    run_browser(f"https://public.test:8443{path}?mode={mode}&run={run}{then_q}", during=drive, stop_after=True)
    print(f"     (reported) swap ({shape or 'button'} {mode}{' then ' + then if then else ''}"
          f"{' after ' + before if before else ''}): " + json.dumps(got))
    return got


def still_checks(label, got, base=0):
    """The checks of a still click that must be stopped after a change the
    page made under the still pointer, with no link to follow (an
    anchor_swap_run of ask-pagescroll): it reaches none of the
    page's handlers and gives it no user activation, and after the 1 px
    move a click lands."""
    clicked = got.get("click")
    moved = clicked is not None and num(clicked, "cx") == got.get("mx", ANCHOR_POINT[0] + 1)
    one = str(base + 1)
    check(f"click guard, {label}: control: the pointer reached the button, and the page made its change",
          got.get("over") is not None and got.get("settled") is not None, (got.get("over"), got.get("settled")))
    check(f"click guard, {label}: the still click and right click reach none of the page's handlers "
          "(its first click report is the second click's, at the moved spot, counting one of each, no contextmenu)",
          moved and clicked.get("n") == one and clicked.get("downs") == one and clicked.get("pdowns") == one
          and clicked.get("ups") == one and clicked.get("ctx") == "0", clicked)
    check(f"click guard, {label}: the still clicks give the page no user activation",
          moved and clicked.get("act_before") == "false", clicked)


def swap_checks(label, got, on="swap", base=0):
    """The checks of an anchor_swap_run: the still click and right click
    reach nothing of the page's, follow no link and give the page no user
    activation; after the 1 px move the click lands and follows the link.
    `base`: the clicks the run made before the change (before="key"'s
    focus click), which the counts include."""
    over, settled, clicked = got.get("over"), got.get("settled"), got.get("click")
    one = str(base + 1)
    moved = clicked is not None and num(clicked, "cx") == got.get("mx", ANCHOR_POINT[0] + 1)
    check(f"click guard, {label}: control: the pointer reached the button, and the page swapped "
          "in the link in its place (same top, nothing scrolled)",
          over is not None and near(num(over, "cy"), ANCHOR_POINT[1] - 44) and settled is not None
          and near(num(settled, "top"), num(over, "top")) and near(num(settled, "sy"), 0), (over, settled))
    check(f"click guard, {label}: the still click and right click reach none of the page's handlers "
          "(its first click report is the second click's, at the moved spot, and counts one click, one mousedown, "
          "one pointerdown, one mouseup, no contextmenu)",
          moved and clicked.get("n") == one and clicked.get("downs") == one and clicked.get("pdowns") == one
          and clicked.get("ups") == one and clicked.get("ctx") == "0", clicked)
    check(f"click guard, {label}: the still clicks give the page no user activation "
          "(none seen before the second click's mousedown)",
          moved and clicked.get("act_before") == "false", clicked)
    check(f"click guard, {label}: the still click navigates nowhere "
          "(the page is still there for the next click, and the link's target is asked for only after it)",
          moved and got.get("after_click") is True, (clicked, got.get("nav"), got.get("after_click")))
    check(f"click guard, {label}, after a 1 px move: a click lands on the link, and its link is followed",
          clicked is not None and clicked.get("on") == on and got.get("nav") is not None, (clicked, got.get("nav")))


def anchored(label, got, shift=ANCHOR_SHIFT, scroller="sy", on="b", sy0=0, click=True):
    """The checks of a run whose change came above the hovered element.
    `scroller`: the report field that must grow by the change's height, the
    page's scrollY (sy) or, for a change inside the panel, the panel's
    scrollTop (pt); on the panel page, the other must not change. `on`: what
    the click must land on (the frame's own report says inframe). `sy0`:
    the page's scroll when the pointer arrives (the page's down=). The
    scroll must grow by exactly the change's height, so a second jump
    fails it. With click=False the run made no click (a select would open
    its menu), and the click's checks are left out."""
    over, settled, clicked = got.get("over"), got.get("settled"), got.get("click")
    before = num(over or {}, "top")
    check(f"anchoring, {label}: control: the pointer reached the button where the harness put it "
          f"(mouseover at clientY {ANCHOR_POINT[1] - 44}, button top 250, "
          + (f"page scrolled to {sy0})" if sy0 else "unscrolled)"),
          over is not None and near(num(over, "cy"), ANCHOR_POINT[1] - 44) and near(before, 250)
          and near(num(over, "sy"), sy0), over)
    check(f"anchoring, {label}: the button stays where it was on screen (its top two frames after the change)",
          settled is not None and near(num(settled, "top"), before), (over, settled))
    what = "the panel" if scroller == "pt" else "the page"
    check(f"anchoring, {label}: {what} scrolled by the change's height ({shift} px)",
          settled is not None and near(num(settled, scroller), num(over or {}, scroller) + shift if over else None),
          (over, settled))
    if over is not None and "pt" in over:
        other = "sy" if scroller == "pt" else "pt"
        check(f"anchoring, {label}: {'the page' if other == 'sy' else 'the panel'} didn't scroll",
              settled is not None and near(num(settled, other), num(over, other)), (over, settled))
    if not click:
        return
    check(f"anchoring, {label}: a real click at the same spot lands on {'the frame' if on == 'inframe' else 'it'}",
          clicked is not None and clicked.get("on") == on, clicked)
    check(f"anchoring, {label}: at the click the button is still where it was",
          clicked is not None and near(num(clicked, "top"), before), clicked)


def unseen(label, got, acted):
    """The checks that the page can't see or reach the browser's script.
    `acted`: whether the run's anchoring checks passed; the probe is
    evidence only once the script has acted while it watched."""
    p = got.get("probe")
    check(f"unseen, {label}: control: the page's probe ran, with its traps installed and counting a call",
          isinstance(p, dict) and len(p.get("installed", [])) >= 20 and p.get("selftest") is True,
          p and {k: p.get(k) for k in ("installed", "selftest")})
    if not isinstance(p, dict):
        return
    check(f"unseen, {label}: no window.webkit (no message handler reachable), at the first line or later",
          p.get("webkit") == [False, False], p.get("webkit"))
    check(f"unseen, {label}: no new names on window (getOwnPropertyNames) or new keys (Object.keys) "
          "since the page's first line, none gone",
          p.get("win_new") == [] and p.get("win_keys_new") == [] and p.get("win_gone") == [],
          {k: p.get(k) for k in ("win_new", "win_keys_new", "win_gone")})
    check(f"unseen, {label}: no new names on document", p.get("doc_new") == [], p.get("doc_new"))
    check(f"unseen, {label}: window has the same names as a fresh same-origin frame's window",
          p.get("frame_extra") == [] and p.get("frame_missing") == [],
          {k: p.get(k) for k in ("frame_extra", "frame_missing")})
    check(f"unseen, {label}: the DOM is as the page left it (elements, attributes, style sheets)",
          p.get("dom_ok") is True, p.get("dom"))
    check(f"unseen, {label}: none of the page's layout and scroll functions was called by anyone else",
          p.get("traps") == {}, p.get("traps"))
    check(f"unseen, {label}: the page saw none of it while the browser anchored",
          acted and p.get("traps") == {} and p.get("win_new") == [] and p.get("dom_ok") is True,
          "the run's anchoring checks failed: nothing was anchored for the probe to see" if not acted else p)


def anchor_passed(start):
    return all(ok for name, ok, _ in results[start:] if name.startswith("anchoring,"))


def scenario_anchoring():
    """D127 (M4 T15). Each run is one page load with real X input:

    - insert on hover: the page inserts 300 px above the button in the
      button's own mouseover: the button stays put on screen, the page
      scrolls 300 px, a real click at the spot lands on the button; the
      page can't see the script (unseen, below).
    - insert on ask: the same insertion, made later, at the harness's
      release, with the pointer resting on the button.
    - resize on ask: the banner above the button grows by 300 px.
    - control, pointer on the bar: the insertion moves the button 300 px
      down and the click lands on the inserted block, so the checks can see
      movement. (M5 T3: with the pointer off the page our own scroll
      anchoring holds the element at the top of the view; unscrolled, that
      is the space at the page's top, above the insertion, and the CSS
      spec selects no anchor at all at scroll 0, so the button still
      moves.)
    - insert below: a block inserted below the hovered button scrolls
      nothing.
    - wheel: a real wheel scroll with the pointer on the button scrolls the
      page as usual: the button moves up by what the page scrolled.
    - D132's shapes, each inserting on ask: a plain div (nothing
      clickable) is not held (M5 T3: it moves down with the insertion,
      the page doesn't scroll, and the still click is stopped); a button
      in a scrolling panel stays put, the
      panel scrolling for an insertion inside it above the button and the
      page for one above the panel; an embedded frame stays put, and the
      click lands in it.
    - click guard (D135): the page swaps the hovered button for a link
      under a still pointer: a real click there reaches none of the page's
      handlers and follows no link; after a 1 px move a click lands on the
      link and follows it. With nothing changed, a click with the pointer
      still lands on the button. The same for a link in an embedded frame
      swapped in, and after the page rewrote itself with document.open();
      none of the still clicks (a right click among them) gives the page
      user activation.
    - after document.open(), anchoring still works; and a banner grown by
      a CSS transition, with no change to the DOM, is anchored too.
    - D140: after the user's own scroll (a real wheel; a real Page Down,
      the page given the focus by a click first) a still click lands on
      what is now under the pointer. The page scrolling itself, or
      wrapping the button in a link under the still pointer: the still click and right click reach nothing of the
      page's and give it no activation (and the wrap's link isn't
      followed); after a 1 px move a click lands.
    - Every arrival onto the page is two motions 1 px apart, each awaited
      in the page's own report of it (arrive).

    unseen: in the hover and ask runs, the page's probe (server.py's
    /anchor) finds no window.webkit, no new names on window or document,
    the same names as a fresh frame's window, its DOM as it left it, and
    none of its trapped layout and scroll functions called by anyone else."""
    start = len(results)
    got = anchor_run("hover-insert")
    anchored("insert on hover", got)
    unseen("insert on hover", got, anchor_passed(start))

    start = len(results)
    got = anchor_run("ask-insert")
    anchored("insert on ask", got)
    unseen("insert on ask", got, anchor_passed(start))

    start = len(results)
    got = anchor_run("ask-resize")
    anchored("resize on ask", got)
    unseen("resize on ask", got, anchor_passed(start))

    # D132's "anything under the pointer counts, clickable or not" is
    # replaced by the Human's ruling of 2026-11-19 (M5 T3): only something
    # clickable is held under the pointer; with the pointer on plain text,
    # our own scroll anchoring holds the element at the top of the view
    # (here, unscrolled, the space at the page's top, above the insertion),
    # so the text moves down under the still pointer and the click guard
    # stops the still click. Flipped: this run held the plain text still,
    # and its probe moved to scenario own-anchoring's runs.
    left_alone("plain text, insert on ask", anchor_swap_run("ask-insert", shape="text", nav=False))

    # D132: a scrolling panel scrolls for a change inside it, the page for
    # a change above it; an embedded frame is one thing on its page (and,
    # by the ruling of 2026-11-19, a clickable one). The frame shape isn't
    # probed: its frame is a name on window (window[0]) and its hooks are
    # the page's.

    start = len(results)
    got = anchor_run("ask-insert-in", shape="panel")
    anchored("in a panel, insert inside the panel", got, scroller="pt")
    unseen("in a panel, insert inside the panel", got, anchor_passed(start))

    start = len(results)
    got = anchor_run("ask-insert", shape="panel")
    anchored("in a panel, insert above the panel", got)
    unseen("in a panel, insert above the panel", got, anchor_passed(start))

    got = anchor_run("ask-insert", shape="frame")
    anchored("an embedded frame, insert above it", got, on="inframe")

    swap_checks("swap under a still pointer", anchor_swap_run())
    swap_checks("an embedded frame swapped in under a still pointer", anchor_swap_run("ask-swap-frame"), on="inframe")
    swap_checks("swap after the page rewrote itself (document.open)", anchor_swap_run("ask-reopen", then="ask-swap"))

    got = anchor_run("ask-reopen", then="ask-insert")
    anchored("insert after the page rewrote itself (document.open)", got)

    got = anchor_run("ask-grow")
    anchored("a CSS transition grows the banner above", got)

    # D140: what the user does just happens, and what is under the pointer
    # is learned again after it; what the page does under a still pointer
    # never gets a click through.
    for how in ("wheel", "keys"):
        got = anchor_run(how)
        m, clicked = got.get("measure"), got.get("click")
        check(f"user's own scroll ({how}): control: the scroll moved the page, and something is at the spot",
              m is not None and (num(m, "sy") or 0) > 0 and m.get("at"), m)
        if how == "keys":
            check("user's own scroll (keys): control: the click that gave the page the focus landed on the button",
                  (got.get("focus_click") or {}).get("on") == "b", got.get("focus_click"))
        check(f"user's own scroll ({how}): a still click after it lands on what is now under the pointer",
              m is not None and clicked is not None and clicked.get("on") == m.get("at")
              and clicked.get("n") == ("2" if how == "keys" else "1"), (m, clicked))
    still_checks("the page scrolled itself under a still pointer", anchor_swap_run("ask-pagescroll"))
    swap_checks("the button wrapped in a link under a still pointer", anchor_swap_run("ask-wrap"), on="b")
    # D140, the user's action ends when it ends: after a key that scrolls
    # nothing, and a wheel that scrolls nothing, what the page then does
    # under the still pointer gets no click through.
    got = anchor_swap_run(before="key")
    check("click guard, after a key that scrolls nothing: control: the focus click landed on the button, "
          "and the page got the key", (got.get("focus_click") or {}).get("on") == "b" and got.get("keyup") is not None,
          (got.get("focus_click"), got.get("keyup")))
    swap_checks("a swap after a key that scrolls nothing", got, base=1)
    got = anchor_swap_run(before="wheelup")
    check("click guard, after a wheel that scrolls nothing: control: the page got the wheel, unscrolled",
          got.get("wheel") is not None and near(num(got.get("settled") or {}, "sy"), 0), got.get("wheel"))
    swap_checks("a swap after a wheel that scrolls nothing", got)
    # A document that hasn't had the pointer for a while learns nothing
    # from its next event at the same place.
    swap_checks("a frame the pointer visited, moved over the button by CSS", anchor_swap_run("ask-cover"), on="inframe")
    swap_checks("the page replaces the frame the pointer rests in",
                anchor_swap_run("ask-swap-frame", shape="frame"), on="inframe")
    swap_checks("the button wrapped in a form under a still pointer", anchor_swap_run("ask-wrap-form"), on="b")
    # Typing is the user's doing: once its key is released, what is under
    # the still pointer is learned again (here a suggestion the field
    # showed over itself as the letter was typed).
    reset_server_log()
    run = f"type-{time.time_ns()}"
    typed = {}

    def type_drive():
        wid = window_id()
        if not wid or not anchor_report(run, "ready") or not logged(loaded("e1"), "the anchoring page to load"):
            return
        xdo("mousemove", "--window", wid, "--sync", *map(str, ANCHOR_AWAY))
        if not arrive(wid, "", run) or not anchor_report(run, "over"):
            return
        xdo("click", "1")
        typed["focus_click"] = anchor_report(run, "click")
        xdo("key", "a")
        typed["sugg"] = anchor_report(run, "sugg")
        typed["keyup"] = anchor_report(run, "keyup")
        xdo("click", "1")
        typed["click"] = anchor_report(run, "click", after_n=1)
    run_browser(f"https://public.test:8443/anchor?mode=type&run={run}", during=type_drive, stop_after=True)
    print("     (reported) typing: " + json.dumps(typed))
    check("typing: control: the click on the field landed, and the letter typed showed the suggestion under the "
          "pointer", (typed.get("focus_click") or {}).get("on") == "b" and typed.get("sugg") is not None
          and typed.get("keyup") is not None, typed)
    check("typing: after the key's release, a still click lands on the suggestion now under the pointer",
          (typed.get("click") or {}).get("on") == "sugg" and (typed.get("click") or {}).get("n") == "2", typed.get("click"))

    # Round 4: the user's action is one thing (a move during the user's
    # own scroll ends nothing of it). WebKit gives the page no pointer
    # motion while a wheel scroll it is running goes on (the move arrives
    # after its scrollend), so that is checked in the simulation below.
    # A wheel turn the page cancels scrolls nothing and starts nothing; nor
    # does a sideways turn over a panel that can't scroll sideways. A key
    # held while the page scrolls itself is typing: its release learns
    # again (CA-P8 B).
    got = anchor_swap_run("ask-pagescroll", before="wheel", extra="&cw=1")
    check("click guard, a wheel the page cancels: control: the page got the wheel, and nothing but its own "
          "300 px scrolled", got.get("wheel") is not None and near(num(got.get("settled") or {}, "sy"), 300),
          (got.get("wheel"), got.get("settled")))
    still_checks("the page scrolled itself after a wheel it cancelled", got)
    got = anchor_swap_run("ask-pagescroll", shape="panel", before="sideways", extra="&wide=1")
    check("click guard, a sideways wheel over a panel that can't scroll sideways: control: the page got the wheel, "
          "and nothing but the page's own 300 px scrolled", got.get("wheel") is not None
          and near(num(got.get("settled") or {}, "sy"), 300) and near(num(got.get("settled") or {}, "pt"), 0),
          (got.get("wheel"), got.get("settled")))
    still_checks("the page scrolled itself after a sideways wheel over a panel that can't scroll sideways", got)
    # CA-P8 (ruled B): one rule after a key that scrolls nothing. Its
    # release learns what is under the still pointer again, as after
    # typing, even if the page scrolled while the key was held: the
    # exception for that case (pageScrolled) is gone.
    got = anchor_swap_run("ask-pagescroll", before="keyhold")
    check("click guard, a key held through the page's scroll: control: the focus click landed, and the page got "
          "the key's release after its scroll", (got.get("focus_click") or {}).get("on") == "b"
          and got.get("keyup") is not None and near(num(got.get("keyup"), "sy"), 300), (got.get("focus_click"), got.get("keyup")))
    clicked = got.get("click")
    check("click guard, a key held through the page's scroll (CA-P8 B): after the key's release, a still click "
          "lands, as after typing (the page's next click report is that click's, at the unmoved spot, its second "
          "click)", clicked is not None and num(clicked, "cx") == ANCHOR_POINT[0] and clicked.get("n") == "2", clicked)
    # The simulation (server.py's /anchor-sim): the browser's script, run
    # by the page in its own world against a stand-in window and document,
    # driven by stand-in events, for what real input can't make happen.
    reset_server_log()
    run = f"sim-{time.time_ns()}"
    sim = {}

    def read_sim():
        r = anchor_report(run, "sim")
        try:
            sim.update(json.loads(r["seen"]) if r else {})
        except (KeyError, ValueError):
            pass
    run_browser(f"https://public.test:8443/anchor-sim?run={run}", during=read_sim, stop_after=True)
    print("     (reported) simulation: " + json.dumps(sim))
    for name, want, what in [
        ("wheel_relearns", True, "control: after the user's wheel scroll, a press lands on what is now under the pointer"),
        ("sideways_can", True, "control: after a sideways wheel scroll of a panel that scrolls sideways, a press lands "
                                "on what is now under the pointer"),
        ("move_during_scroll_relearns", True, "a move during the user's wheel scroll ends nothing: at its scrollend "
                                              "what is now under the pointer is learned, and a press on it lands"),
        ("move_during_scroll_then_key_then_page_scroll", False,
         "after a move during the user's scroll and then a key, the page's own scroll is learned from nothing: "
         "a press on what it scrolled under the pointer is stopped"),
        ("cancelled_wheel_then_page_scroll", False, "a wheel the page cancels starts nothing: a press on what the "
                                                    "page's own scroll then put under the pointer is stopped"),
        ("key_held_through_page_scroll", True, "a key held while the page scrolls itself is typing (CA-P8 B): at "
                                               "the key's release what is now under the pointer is learned, and a "
                                               "press on it lands"),
        ("sideways_cannot", False, "a sideways wheel over a panel that can't scroll sideways starts nothing: a press "
                                   "on what the page's own scroll then put under the pointer is stopped"),
        ("mid_scroll_turn_then_page_scroll", False, "a turn during the user's scroll leaves nothing open after its "
                                                    "scrollend: a press on what the page's own scroll then put under "
                                                    "the pointer is stopped"),
        ("hidden_cancel_stopPropagation_then_page_scroll", False,
         "a turn the page cancels and hides from the window (stopPropagation) starts nothing: a press on what the "
         "page's own scroll then put under the pointer is stopped"),
        ("hidden_cancel_stopImmediatePropagation_then_page_scroll", False,
         "a turn the page cancels and hides from the window (stopImmediatePropagation) starts nothing: a press on "
         "what the page's own scroll then put under the pointer is stopped"),
        ("locked_page_turn_then_page_scroll", False, "a turn on a page whose scrolling is locked (overflow hidden) "
                                                     "starts nothing: a press on what the page's own scroll then put "
                                                     "under the pointer is stopped"),
    ]:
        check(f"click guard, simulated: {what}", sim.get(name) is want, sim.get(name))
    swap_checks("document.open() under a never-moving pointer, with a link in the button's place",
                anchor_swap_run("ask-reopen", then="ask-none", still=True, ad=True))

    got = anchor_run("ask-none")
    clicked = got.get("click")
    check("click guard, nothing changed: a click with the pointer still lands on the button",
          clicked is not None and clicked.get("on") == "b" and clicked.get("n") == "1", clicked)

    got = anchor_run("ask-insert", pointer="bar")
    ready, settled, clicked = got.get("ready"), got.get("settled"), got.get("click")
    check("anchoring control, pointer on the bar: the insertion moves the button down by 300 px",
          ready is not None and settled is not None
          and near(num(settled, "top"), num(ready, "top") + ANCHOR_SHIFT) and near(num(settled, "sy"), 0),
          (ready, settled))
    check("anchoring control, pointer on the bar: a click at the button's old spot lands on the inserted block",
          clicked is not None and clicked.get("on") == "ad", clicked)

    got = anchor_run("ask-below")
    over, settled, clicked = got.get("over"), got.get("settled"), got.get("click")
    check("anchoring, insert below: control: the pointer reached the button",
          over is not None and near(num(over, "cy"), ANCHOR_POINT[1] - 44), over)
    check("anchoring, insert below: the page doesn't scroll and the button stays put",
          over is not None and settled is not None and near(num(settled, "sy"), num(over, "sy"))
          and near(num(settled, "top"), num(over, "top")) and got.get("scrolls") == [], (over, settled, got.get("scrolls")))
    check("anchoring, insert below: the click lands on the button", clicked is not None and clicked.get("on") == "b",
          clicked)

    got = anchor_run("wheel", click=False)
    over, m = got.get("over"), got.get("measure")
    check("anchoring, wheel: control: the pointer reached the button",
          over is not None and near(num(over, "cy"), ANCHOR_POINT[1] - 44), over)
    check("anchoring, wheel: a real wheel scroll on the hovered button scrolls the page down",
          m is not None and (num(m, "sy") or 0) > 0, m)
    check("anchoring, wheel: the button moves up by what the page scrolled (nothing holds it in place)",
          over is not None and m is not None and near(num(m, "top"), num(over, "top") - (num(m, "sy") or 0))
          and near(num(over, "sy"), 0), (over, m))

# ------------------------------------------- M5, T3: our own anchoring
#
# Written before the code (M5 T3). The Human's ruling of 2026-11-19, which
# replaces D158's reliance on the engine: one script of ours with two
# anchors.
#   - Pointer anchoring: while the pointer rests on something clickable,
#     the thing under it stays still (D127, narrowed to clickable things).
#   - Our own scroll anchoring: otherwise (the pointer on plain text, on
#     the page's margin, or off the page), the element being read stays
#     still. Its anchor is chosen as the CSS scroll-anchoring spec chooses
#     one (https://drafts.csswg.org/css-scroll-anchoring/): roughly the
#     first element in the viewport, scanning from the top, that isn't
#     excluded; the spec selects none while the page is at its top.
#   - No third-party code, and no check of whether the engine anchors on
#     its own (WKWebView on macOS 26 doesn't; WebKitGTK has it only as an
#     experimental feature, off by default).
#   - "Clickable", for now: a[href], button, input, select, textarea,
#     label, summary, details; img, video, audio, canvas, svg, iframe,
#     object, embed; and anything with role, tabindex, an onclick
#     attribute, or contenteditable. Plain structure and text don't count.
#   - The click guard (D135, D140) is unchanged: one record, the point and
#     its element, set when the pointer stops, and re-found from the point
#     if the element goes; a click after the thing under a still pointer
#     changed is stopped until the pointer moves.
#
# Geometry: as scenario anchoring's, and with down=1000 (server.py's
# /anchor) the page is scrolled 1000 px from its top with everything where
# it is in the unscrolled page on screen: #lead, the 150 px space the page
# starts with, is at the top of the view (lt 0), and #b at 250..370 px.
# "The reading position" is #lead: the first element in the viewport. An
# insertion above it is ask-insert-top (at the body's top, above the
# viewport); one between it and #b is ask-insert (into #slot, at 200 px in
# the view); one below #b is ask-below.

DOWN = 1000  # px: the page's scroll from its top (down=)
DOWN_Q = f"&down={DOWN}"


def before_of(got):
    """The page's state before the change: its mouseover report with the
    pointer on the page, its ready report with the pointer on the bar."""
    return got.get("over") or got.get("ready")


def view_control(label, got, sy0, on_page=True):
    """The control of a run: the page was where the harness thinks before
    the change (scrolled to sy0, #lead at the view's top when scrolled, #b
    at 250 px), with the pointer on #b's spot if on_page; and the change
    settled."""
    b, settled = before_of(got), got.get("settled")
    check(f"anchoring, {label}: control: before the change the page was scrolled to {sy0}, "
          + ("the top of the view at #lead, " if sy0 else "") + "#b at 250 px"
          + (f", the pointer at clientY {ANCHOR_POINT[1] - 44}" if on_page else ", the pointer on the bar")
          + "; and the change settled",
          b is not None and settled is not None and near(num(b, "sy"), sy0) and near(num(b, "top"), 250)
          and (not sy0 or near(num(b, "lt"), 0))
          and (not on_page or near(num(b, "cy"), ANCHOR_POINT[1] - 44)), (b, settled))


# The panel page scrolled so that the panel (at 1200..1500 px with down=)
# starts 50 px above the view's top, and #b, inside it, is at the top.
BOX_DOWN_Q = f"&down={DOWN}&scroll={DOWN + 250}"


def in_box(label, got, sy0=DOWN + 250, pt0=0, on_page=False, page_by=0, panel_by=0, b_by=0, top0=None):
    """A run on the panel page: before the change the page was scrolled to
    sy0 and the panel to pt0, #b where the page put it (with the pointer on
    the bar, at the view's top; on the page, at 250); after it the page
    scrolled by page_by, the panel by panel_by, and #b moved by b_by on
    screen (0: it stayed)."""
    b, settled = before_of(got), got.get("settled")
    top0 = (250 if on_page else 0) if top0 is None else top0
    check(f"anchoring, {label}: control: before the change the page was scrolled to {sy0}, the panel to {pt0}, "
          f"#b at {top0}" + (f", the pointer at clientY {ANCHOR_POINT[1] - 44}" if on_page else ", the pointer on the bar")
          + "; and the change settled",
          b is not None and settled is not None and near(num(b, "sy"), sy0) and near(num(b, "pt"), pt0)
          and near(num(b, "top"), top0) and (not on_page or near(num(b, "cy"), ANCHOR_POINT[1] - 44)), (b, settled))
    for field, by, what in (("sy", page_by, "the page"), ("pt", panel_by, "the panel")):
        check(f"anchoring, {label}: {what} " + (f"scrolled by {by} px" if by else "didn't scroll"),
              b is not None and settled is not None and near(num(settled, field), num(b, field) + by), (b, settled))
    check(f"anchoring, {label}: #b " + (f"moved down by {b_by} px (not held)" if b_by else "stays where it was on screen"),
          b is not None and settled is not None and near(num(settled, "top"), num(b, "top") + b_by), (b, settled))


def reading_held(label, got, sy0=DOWN, on_page=True, shift=ANCHOR_SHIFT):
    """Our own scroll anchoring held the reading position: the element at
    the top of the view (#lead) is where it was, the page scrolled by
    exactly the insertion's height, and so #b, below it, is where it was
    too."""
    view_control(label, got, sy0, on_page)
    b, settled = before_of(got), got.get("settled")
    check(f"anchoring, {label}: the text at the top of the view stays where it was (#lead's top)",
          b is not None and settled is not None and near(num(settled, "lt"), num(b, "lt")), (b, settled))
    check(f"anchoring, {label}: the page scrolled by exactly the insertion's height ({shift} px), once",
          b is not None and settled is not None and near(num(settled, "sy"), sy0 + shift), (b, settled))
    check(f"anchoring, {label}: #b, below the reading position, is where it was too",
          b is not None and settled is not None and near(num(settled, "top"), num(b, "top")), (b, settled))


def not_held(label, got, sy0=0, on_page=True):
    """Nothing scrolled: the insertion came below the reading position (or,
    unscrolled, the spec selects no anchor), the pointer wasn't on
    anything clickable, so #b moved down by the insertion's height and the
    top of the view stayed."""
    view_control(label, got, sy0, on_page)
    b, settled = before_of(got), got.get("settled")
    check(f"anchoring, {label}: the page didn't scroll",
          b is not None and settled is not None and near(num(settled, "sy"), sy0), (b, settled))
    check(f"anchoring, {label}: the top of the view stays where it was (#lead's top)",
          b is not None and settled is not None and near(num(settled, "lt"), num(b, "lt")), (b, settled))
    check(f"anchoring, {label}: #b, under the pointer and not clickable, moved down by the insertion's height",
          b is not None and settled is not None and near(num(settled, "top"), num(b, "top") + ANCHOR_SHIFT), (b, settled))


def left_alone(label, got, sy0=0):
    """not_held for an anchor_swap_run (nav=False) of an insertion: and the
    still click at the spot, now on the block that came under the pointer,
    reaches none of the page's handlers; after a 1 px move a click lands on
    the block."""
    not_held(label, got, sy0)
    clicked = got.get("click")
    moved = clicked is not None and num(clicked, "cx") == got.get("mx", ANCHOR_POINT[0] + 1)
    check(f"anchoring, {label}: the still click and right click are stopped (the page's first click report is "
          "the second click's, at the moved spot, counting one click, mousedown, pointerdown and mouseup, no "
          "contextmenu)", moved and clicked.get("n") == "1" and clicked.get("downs") == "1"
          and clicked.get("pdowns") == "1" and clicked.get("ups") == "1" and clicked.get("ctx") == "0", clicked)
    check(f"anchoring, {label}, after a 1 px move: a click lands on the block now under the pointer",
          clicked is not None and clicked.get("on") == "ad", clicked)


def once_each(label, got, sy0=DOWN, held="lt"):
    """No double jump (ask-insert-twice, page scrolled from the top): each
    insertion moves the view once, by exactly its height. After the first
    the page is scrolled by 300, after the second by 600; `held` (lt, the
    top of the view, or top, the pointed button) never moves; and every
    scroll event the page saw was at one of those three places, so no
    insertion was followed by a scroll of twice its height, or by one and
    its undoing."""
    b, first, settled = before_of(got), got.get("first"), got.get("settled")
    ok_at = [sy0, sy0 + ANCHOR_SHIFT, sy0 + 2 * ANCHOR_SHIFT]
    check(f"anchoring, {label}: control: before the change the page was scrolled to {sy0}, and both insertions "
          "settled", b is not None and near(num(b, "sy"), sy0) and first is not None and settled is not None,
          (b, first, settled))
    check(f"anchoring, {label}: after the first insertion the page scrolled by exactly {ANCHOR_SHIFT} px, "
          f"and {held} is where it was", b is not None and first is not None
          and near(num(first, "sy"), sy0 + ANCHOR_SHIFT) and near(num(first, held), num(b, held)), (b, first))
    check(f"anchoring, {label}: after the second, by exactly {ANCHOR_SHIFT} px more, and {held} is where it was",
          b is not None and settled is not None and near(num(settled, "sy"), sy0 + 2 * ANCHOR_SHIFT)
          and near(num(settled, held), num(b, held)), (b, settled))
    seen = [num(q, "sy") for q in got.get("scrolls") or []]
    check(f"anchoring, {label}: every scroll the page saw was at {ok_at[0]}, {ok_at[1]} or {ok_at[2]} "
          "(no jump and back)", bool(seen) and all(any(near(y, w) for w in ok_at) for y in seen), seen)


# Review round 2 of M5 T3: the user's own scrolls, the cost of choosing
# the anchor on a long page, and the guard after a rewrite that runs no
# script.

LONG_PARAGRAPHS = 10000
# ms: the most the browser's script may take over one change on that page,
# the engine's layout apart (/anchor-long's anc-timed max; see below).
LONG_BOUND = 20.0


def page_run(path, query, drive_fn, label):
    """One page load of `path` (a page of server.py's) with real X input:
    drive_fn(run, wid) drives it and returns what it saw."""
    reset_server_log()
    run = f"{label}-{time.time_ns()}"
    got = {}

    def drive():
        wid = window_id()
        if not wid or not anchor_report(run, "ready") or not logged(loaded("e1"), f"the page {path} to load"):
            return
        got["ready"] = anchor_reports(run, "ready")[0]
        got.update(drive_fn(run, wid) or {})
    run_browser(f"https://public.test:8443{path}?run={run}{query}", during=drive, stop_after=True)
    print(f"     (reported) {path}{query}: " + json.dumps(got))
    return got


def scroll_run(how, mut):
    """/anchor-scroll: the page scrolled to 500; then, the page changing at
    every frame with mut, a smooth scroll the page makes to 4000 (smooth)
    or a real Page Down (key; a click on a line first gives the page the
    focus, D38). Returns {ready, go, end}."""
    def drive(run, wid):
        if how == "key":
            xdo("mousemove", "--window", wid, "--sync", "600", str(44 + 400))
            xdo("click", "1")
        else:
            xdo("mousemove", "--window", wid, "--sync", *map(str, ANCHOR_AWAY))
        if not release(run, "act"):
            return {}
        out = {"go": anchor_report(run, "go")}
        if how == "key":
            xdo("key", "Next")
        out["end"] = anchor_report(run, "end")
        return out
    return page_run("/anchor-scroll", f"&how={how}&mut={int(mut)}", drive, f"scroll-{how}-{int(mut)}")


def long_run(n=LONG_PARAGRAPHS):
    """/anchor-long: n paragraphs, the page scrolled near its bottom, the
    pointer on the bar; five insertions above the view, each timed by the
    page from the insertion to its own MutationObserver's call, which
    comes after the browser's script's. Returns {ready, timed}."""
    def drive(run, wid):
        xdo("mousemove", "--window", wid, "--sync", *map(str, ANCHOR_AWAY))
        if not release(run, "act"):
            return {}
        return {"timed": anchor_report(run, "timed")}
    return page_run("/anchor-long", f"&n={n}", drive, f"long-{n}")


def reopen_guard_run(how, extra=""):
    """/anchor-reopen: the page rewrites itself with document.open(),
    building the new document with DOM calls (dom) or with markup that has
    no script (plain); the pointer moves off the page and back onto the
    new button (arrive); the page swaps the button for a link under the
    still pointer; a real click and a real right click there, then a 1 px
    move and a click. Returns {ready, rebuilt, over, settled, click, mx}."""
    def drive(run, wid):
        xdo("mousemove", "--window", wid, "--sync", *map(str, ANCHOR_POINT))
        if not release(run, "act"):
            return {}
        out = {"rebuilt": anchor_report(run, "rebuilt")}
        xdo("mousemove", "--window", wid, "--sync", *map(str, ANCHOR_AWAY))
        if not out["rebuilt"] or not arrive(wid, "", run):
            return out
        out["over"] = anchor_report(run, "over")
        if not out["over"] or not release(run, "act2"):
            return out
        out["settled"] = anchor_report(run, "settled")
        x = ANCHOR_POINT[0] + 1
        out["mx"] = x
        xdo("click", "1")
        xdo("click", "3")
        xdo("mousemove", "--window", wid, "--sync", str(x), str(ANCHOR_POINT[1]))
        xdo("click", "1")
        out["click"] = anchor_report(run, "click")
        return out
    return page_run("/anchor-reopen", f"&how={how}" + extra, drive, f"reopen-{how}")


def inframe_guard_run(path):
    """/anchor-inframe(-nest) (round 5): the pointer comes from the bar into
    the innermost frame at x 699 and moves in it to 700, 899 and 900, each
    move seen by that frame (anc-fmove); then the document around it puts a
    link over the pointer's spot; a real click and a real right click
    there, a 1 px move and a click. Returns {ready, settled, click,
    fclicks}."""
    def moveto(run, wid, x):
        seen = len(anchor_reports(run, "fmove"))
        xdo("mousemove", "--window", wid, "--sync", str(x), str(ANCHOR_POINT[1]))
        return wait_until(lambda: any(num(q, "fx") == x for q in anchor_reports(run, "fmove")[seen:]),
                          f"the frame to see the pointer at {x}", alive=CURRENT.get("proc"))

    def drive(run, wid):
        out = {}
        xdo("mousemove", "--window", wid, "--sync", *map(str, ANCHOR_AWAY))
        for x in (699, 700, 899, 900):
            if not moveto(run, wid, x):
                return out
        if not release(run, "act"):
            return out
        out["settled"] = anchor_report(run, "settled")
        xdo("click", "1")
        xdo("click", "3")
        xdo("mousemove", "--window", wid, "--sync", str(ANCHOR_POINT[0] + 1), str(ANCHOR_POINT[1]))
        xdo("click", "1")
        out["click"] = anchor_report(run, "click")
        out["fclicks"] = anchor_reports(run, "fclick")
        return out
    return page_run(path, "", drive, "inframe" + path.replace("/", "-"))


def grab_guard_run(grab):
    """/anchor-grab (round 6): the pointer comes from the bar onto the
    button (899, 900), then onto the select (200). With grab, a click
    opens the select's popup (a grab), the pointer moves to 900 while the
    popup is on screen, and Escape closes it; without, the pointer just
    moves to 900. Either way the page then sees the pointer at 900 (the
    control). The page swaps the button for a link under the still
    pointer; a real click there, then a 1 px move and a click. Returns
    {ready, at900, settled, w0 (the page's counts before the still click),
    w (its reports after)}."""
    y = ANCHOR_POINT[1]

    def seen_at(run, x, since):
        return wait_until(lambda: any(num(q, "px") == x for q in anchor_reports(run, "pmove")[since:]),
                          f"the page to see the pointer at {x}", alive=CURRENT.get("proc"))

    def moveto(run, wid, x):
        since = len(anchor_reports(run, "pmove"))
        xdo("mousemove", "--window", wid, "--sync", str(x), str(y))
        return seen_at(run, x, since)

    def drive(run, wid):
        out = {}
        xdo("mousemove", "--window", wid, "--sync", *map(str, ANCHOR_AWAY))
        for x in (899, 900, 200):
            if not moveto(run, wid, x):
                return out
        since = len(anchor_reports(run, "pmove"))
        if grab:
            before = visible_ids()
            xdo("click", "1")
            if not wait_until(lambda: visible_ids() - before, "the select's popup on screen", x=True):
                return out
            xdo("mousemove", "--sync", "900", str(y))
            xdo("key", "Escape")
            out["at900"] = seen_at(run, 900, since)
        else:
            xdo("mousemove", "--window", wid, "--sync", "900", str(y))
            out["at900"] = seen_at(run, 900, since)
        if not out["at900"] or not release(run, "act"):
            return out
        out["settled"] = anchor_report(run, "settled")
        ws = anchor_reports(run, "w")
        out["w0"] = ws[-1] if ws else {"d": "0", "u": "0", "c": "0", "x": "0"}
        n = len(ws)
        xdo("click", "1")
        xdo("click", "3")
        xdo("mousemove", "--window", wid, "--sync", str(ANCHOR_POINT[0] + 3), str(y))
        xdo("click", "1")
        want = num(out["w0"], "c") + 1
        wait_until(lambda: any(num(q, "c") == want for q in anchor_reports(run, "w")[n:]),
                   "the page's click report of the moved click", alive=CURRENT.get("proc"))
        out["w"] = anchor_reports(run, "w")[n:]
        return out
    return page_run("/anchor-grab", "", drive, f"grab-{int(grab)}")


def scenario_own_anchoring():
    """M5 T3, the Human's ruling of 2026-11-19 (above). Each run is one page
    load with real X input, on server.py's /anchor page with its T3 modes
    and its down= and kind=:

    1. pointer anchoring: the pointer resting on a link, a block inserted
       above it: the link stays under the pointer (the page scrolls by the
       block's height) and a click lands on it; and with the page scrolled,
       the block inserted between the top of the view and the link: the
       link still wins over the reading position.
    2. our own scroll anchoring, the pointer on plain text or on the page's
       margin (the body), the page scrolled: a block inserted above the
       reading position keeps the text at the top of the view where it was
       (the page scrolls by its height); a block inserted between the top
       of the view and the pointed text moves nothing but the text.
    3. the pointer off the page (on the bar), the page scrolled, a block
       inserted above: the reading position holds.
    4. the pointer resting on the button, which the page replaces by a link
       of the same size; then a block inserted above: the anchor, re-found
       from the point, is the link, which stays where the button was; the
       still click and right click are stopped (the thing under the still
       pointer changed), and after a 1 px move a click lands on the link
       and follows it.
    5. no double jump, the page scrolled from the top: two insertions in a
       row above the reading position, with the pointer on the button, on
       plain text and on the bar: each moves the view once, by exactly its
       height.
    6. an insertion below the reading position, the pointer on plain text
       and on the bar: nothing moves.
    7. the page can't see the script (unseen) in a pointer-anchoring run,
       a scroll-anchoring run with the pointer on the page and one with it
       on the bar.
    8. each kind on the clickable list (all three groups: interactive,
       media and embedded, made interactive) is held under the pointer;
       a p and an a without href (plain) aren't, nor is a div (scenario
       anchoring's flipped run).

    Review round 2 of T3:
    9. a smooth scroll the page makes and a real Page Down run to their
       end, with the page still and with it changing at every frame (on
       /anchor-scroll);
    10. on a page of 10,000 paragraphs (/anchor-long), the script's work
       over one change stays under LONG_BOUND ms;
    11. at the page's top no anchor: a block inserted at the top and the
       button scrolled into view in one task leave the button at the top;
    12. a scrolling panel at its top, at the top of the view: a block
       inserted inside it scrolls the page, which holds what is read (as
       Chrome and Firefox do; round 2 had the panel stand for it);
    13. a class put on the body with an insertion suppresses nothing; a
       change of the body's padding with it suppresses the adjustment;
    14. the page's own (untrusted) pointer events after a swap don't let
       the still click through;
    15. after document.open() with no script in the new document (DOM
       calls, or plain markup: /anchor-reopen), the still click after a
       swap is stopped.

    Review round 3 of T3:
    16. everything inside a wrapper that clips but that the user can't
       scroll (overflow: hidden; overflow-x: hidden, whose overflow-y is
       then auto with nothing to scroll; overflow: clip), the page
       scrolled: a block inserted at the top of the wrapper, above the
       reading position, keeps the reading position; a link under the
       pointer, a block inserted above it inside the wrapper, stays under
       the pointer; and a real scrolling panel inside such a wrapper still
       scrolls itself, not the page, for a change inside it, under the
       pointer, and, scrolled, for what is read in it.
    17. (review round 4, Q42) boxes that clip, of fixed height: read in
       one at its top (overflow hidden, an empty overflow-y scroll, an
       exactly full overflow auto, a ticker), the page holds what is read,
       as Chrome and Firefox do; read in one scrolled away from its top
       (overflow hidden scrolled by the page's script, overflow auto), the
       box holds it and the page doesn't move; the pointer on the button
       in one (exactly full auto, hidden, scrolled hidden), the box holds
       it by its own scroll; in one that can't scroll to hold it (an empty
       overflow-y scroll, a ticker), nothing scrolls. Section 12, and 16's
       last run, are the engines' since round 4.
    18. (review round 4, Q37) as 15, with the page's own capture
       listeners on the window added at once after document.open(): the
       still click and right click reach neither them nor the link.
    19. (review round 5) the pointer resting in a frame (and in a frame in
       a frame), the document around it puts a link over the pointer's
       spot: the still click and right click reach neither; after a 1 px
       move a click lands on the link.
    20. (review round 5) the page at its top, a scrolled panel at the
       top of the view: a block inserted inside it, above what is read,
       scrolls the panel; the page doesn't move.
    21. (review round 6) the page rewritten with its own listeners first;
       the pointer moved while a select's popup (a grab) was open, then a
       link swapped under it: the still click reaches none of them; and
       the same after a plain move (the control).

    The breakage each catches: ours holding plain text under the pointer
    (2's and 6's text runs, 8's plain kinds: M4's script does); ours doing
    nothing without something under the pointer (2's margin run and 3: M4's
    script does); an anchor chosen other than at the top of the view (2's
    in-between run, 6); ours scrolling twice, or by twice the height, for
    one insertion (5); a kind of clickable left out of the test (its 8
    run); a record that lets go when its element is removed, instead of
    re-finding from the point (4: the link moves 300 px down); the guard
    loosened by the re-finding (4's still clicks); the script made visible
    to the page (7); a box the user can't scroll taken for a scroller, so
    that what is inside it is anchored to it and not held (16)."""
    # 1. Pointer anchoring.
    start = len(results)
    got = anchor_run("ask-insert", extra="&kind=link")
    anchored("a link under the pointer, insert above it", got)
    unseen("a link under the pointer, insert above it", got, anchor_passed(start))
    got = anchor_run("ask-insert", extra="&kind=link" + DOWN_Q)
    anchored("a link under the pointer, page scrolled, insert between the top of the view and the link", got,
             sy0=DOWN)
    check("anchoring, a link under the pointer, page scrolled, insert between the top of the view and the link: "
          "the link wins over the reading position (the top of the view moved up by the insertion's height)",
          got.get("over") is not None and got.get("settled") is not None
          and near(num(got["settled"], "lt"), num(got["over"], "lt") - ANCHOR_SHIFT), (got.get("over"), got.get("settled")))

    # 2. Our own scroll anchoring, the pointer on the page but on nothing
    # clickable.
    start = len(results)
    got = anchor_run("ask-insert-top", shape="text", click=False, extra=DOWN_Q)
    reading_held("plain text under the pointer, page scrolled, insert above the view", got)
    unseen("plain text under the pointer, page scrolled, insert above the view", got, anchor_passed(start))
    got = anchor_run("ask-insert-top", click=False, extra="&kind=margin" + DOWN_Q)
    reading_held("the pointer on the page's margin, page scrolled, insert above the view", got)
    got = anchor_run("ask-insert", shape="text", click=False, extra=DOWN_Q)
    not_held("plain text under the pointer, page scrolled, insert between the top of the view and the text",
             got, sy0=DOWN)

    # 3. The pointer off the page.
    start = len(results)
    got = anchor_run("ask-insert-top", pointer="bar", click=False, extra=DOWN_Q)
    reading_held("the pointer on the bar, page scrolled, insert above the view", got, on_page=False)
    unseen("the pointer on the bar, page scrolled, insert above the view", got, anchor_passed(start))

    # 4. The pointed element removed: re-found from the point.
    got = anchor_swap_run("ask-swap-insert")
    over, ins = got.get("over"), got.get("inserted")
    check("anchoring, the button replaced by a link under the still pointer, then a block above: control: the "
          "insertion settled", ins is not None, ins)
    check("anchoring, the button replaced by a link, then a block above: the link, re-found from the point, stays "
          "where the button was on screen, the page scrolled by the block's height",
          over is not None and ins is not None and near(num(ins, "top"), num(over, "top"))
          and near(num(ins, "sy"), num(over, "sy") + ANCHOR_SHIFT), (over, ins))
    swap_checks("the button replaced by a link, then a block above", got)

    # 5. No double jump.
    start = len(results)
    got = anchor_run("ask-insert-twice", extra=DOWN_Q)
    once_each("the pointer on the button, page scrolled, two insertions above the view", got, held="top")
    check("anchoring, the pointer on the button, two insertions above the view: a real click at the same spot "
          "lands on it", (got.get("click") or {}).get("on") == "b", got.get("click"))
    unseen("the pointer on the button, page scrolled, two insertions above the view", got, anchor_passed(start))
    once_each("plain text under the pointer, page scrolled, two insertions above the view",
              anchor_run("ask-insert-twice", shape="text", click=False, extra=DOWN_Q))
    once_each("the pointer on the bar, page scrolled, two insertions above the view",
              anchor_run("ask-insert-twice", pointer="bar", click=False, extra=DOWN_Q))

    # 6. Below the reading position: nothing moves.
    for pointer, what in (("page", "plain text under the pointer"), ("bar", "the pointer on the bar")):
        got = anchor_run("ask-below", shape="text", pointer=pointer, click=False, extra=DOWN_Q)
        b, settled = before_of(got), got.get("settled")
        view_control(f"{what}, page scrolled, insert below", got, DOWN, on_page=pointer == "page")
        check(f"anchoring, {what}, page scrolled, insert below: nothing moves (the page's scroll, the top of the "
              "view, #b), and every scroll the page saw was its own to 1000 at load",
              b is not None and settled is not None and near(num(settled, "sy"), DOWN)
              and near(num(settled, "lt"), num(b, "lt")) and near(num(settled, "top"), num(b, "top"))
              and all(near(num(q, "sy"), DOWN) for q in got.get("scrolls") or []), (b, settled, got.get("scrolls")))

    # 8. Each kind of clickable is held; plain ones aren't. (button and
    # iframe: scenario anchoring's runs.) A select would open its menu at a
    # click, and audio's controls would play: no click on those.
    for kind, what, click in [
            ("inlink", "a span inside a link", True), ("input", "an input", True), ("select", "a select", False),
            ("textarea", "a textarea", True), ("label", "a label", True), ("summary", "a summary", True),
            ("details", "the content of a details", True),
            ("img", "an img", True), ("video", "a video", True), ("audio", "an audio with controls", False),
            ("canvas", "a canvas", True), ("svg", "an svg", True),
            ("role", "a div with role=button", True), ("tabindex", "a div with tabindex", True),
            ("onclick", "a div with an onclick attribute", True), ("editable", "a contenteditable div", True)]:
        anchored(f"clickable: {what}, insert above it", anchor_run("ask-insert", click=click, extra=f"&kind={kind}"),
                 click=click)
    for kind, what in (("p", "a paragraph"), ("aname", "an a without href")):
        not_held(f"not clickable: {what}, insert above it", anchor_run("ask-insert", click=False, extra=f"&kind={kind}"))

    # 9. The user's own scrolls, and the page's, run to their end while
    # the page changes: no adjustment of nothing interrupts them.
    for mut in (False, True):
        changing = ", the page changing at every frame" if mut else ""
        got = scroll_run("smooth", mut)
        ready, end = got.get("ready"), got.get("end")
        check(f"anchoring, a smooth scroll the page makes from 500 to 4000{changing}: control: it started at 500",
              ready is not None and near(num(ready, "sy"), 500) and got.get("go") is not None, (ready, got.get("go")))
        check(f"anchoring, a smooth scroll the page makes from 500 to 4000{changing}: it ends at 4000",
              end is not None and near(num(end, "sy"), 4000), end)
        got = scroll_run("key", mut)
        ready, end = got.get("ready"), got.get("end")
        h = num(ready or {}, "h")
        check(f"anchoring, a real Page Down from 500{changing}: control: it started at 500",
              ready is not None and near(num(ready, "sy"), 500) and h, ready)
        check(f"anchoring, a real Page Down from 500{changing}: it scrolls at least half a viewport "
              f"(the page's scroll at its scrollend)",
              end is not None and h and num(end, "sy") >= 500 + h / 2, (ready, end))

    # 10. The cost of choosing the anchor, on a page of 10,000 paragraphs:
    # the browser's script, called first for each change, takes at most
    # LONG_BOUND ms, the engine's layout of the change (which any anchoring
    # needs, and the page makes at once) timed apart. M5 T3's first build
    # chose the reading anchor by a walk of the page from its top: 23 to
    # 50 ms a change here (largest of five 31 and 50 ms, two runs). Choosing
    # it by the engine's hit test at the top of the view: about 1 ms (the
    # engine's clock has 1 ms steps). The bound is 20 times that, so a slow
    # or busy machine doesn't fail it, and below what the walk cost, so a
    # walk does.
    got = long_run()
    ready, timed = got.get("ready"), got.get("timed")
    check(f"anchoring, {LONG_PARAGRAPHS} paragraphs, five insertions above the view: control: each was held "
          "(the page scrolled by 5 x 20 px)", timed is not None and near(num(timed, "sy"), num(timed, "sy0") + 100), timed)
    check(f"anchoring, {LONG_PARAGRAPHS} paragraphs: the browser's script takes at most {LONG_BOUND:.0f} ms "
          "over a change (the page's own timing of each insertion, its largest)",
          timed is not None and num(timed, "max") is not None and num(timed, "max") <= LONG_BOUND, timed)

    # 11. At the page's top no anchor is chosen (the spec): a block put in
    # at the top and the button then scrolled into view, in one task,
    # leaves the button at the view's top.
    got = anchor_run("ask-insert-into-view", pointer="bar", click=False)
    ready, settled = got.get("ready"), got.get("settled")
    check("anchoring, at the page's top a block inserted above and #b scrolled into view: control: the page was at "
          "its top, #b at 250", ready is not None and near(num(ready, "sy"), 0) and near(num(ready, "top"), 250), ready)
    check("anchoring, at the page's top a block inserted above and #b scrolled into view: #b is at the view's top "
          f"(the page scrolled to {ANCHOR_SHIFT + 250}, nothing more)",
          settled is not None and near(num(settled, "top"), 0) and near(num(settled, "sy"), ANCHOR_SHIFT + 250), settled)

    # 12. A panel at its top holds nothing of its own, as in Chrome and
    # Firefox (round 4; round 2 had the opposite): the panel at the top of
    # the view, unscrolled, a block inserted inside it above what is read:
    # the page scrolls, and what is read stays.
    in_box("a scrolling panel at its top, at the top of the view, a block inserted inside it",
           anchor_run("ask-insert-in", shape="panel", pointer="bar", click=False, extra=BOX_DOWN_Q),
           page_by=ANCHOR_SHIFT)

    # 13. The spec's suppression, narrowed: a class put on the body with
    # the insertion moves nothing and suppresses nothing; a change of the
    # body's padding (one of the spec's triggers, on an ancestor of the
    # anchor) does.
    reading_held("a class put on the body with an insertion above the view",
                 anchor_run("ask-insert-top-class", pointer="bar", click=False, extra=DOWN_Q), on_page=False)
    got = anchor_run("ask-insert-top-style", pointer="bar", click=False, extra=DOWN_Q)
    view_control("the body's padding changed with an insertion above the view", got, DOWN, on_page=False)
    check("anchoring, the body's padding changed with an insertion above the view: no adjustment (the spec "
          "suppresses it; the page's scroll stays at 1000)",
          got.get("settled") is not None and near(num(got["settled"], "sy"), DOWN), got.get("settled"))

    # 14. The page's own pointer events teach the guard nothing (D135): the
    # button swapped for a link, then the page's own mouseover and
    # mousemove on it, from elsewhere on the screen; the still click is
    # still stopped.
    swap_checks("the button swapped for a link, then the page's own pointer events on it",
                anchor_swap_run("ask-swap-fake"))

    # 15. The guard after a rewrite of the page in which no script runs
    # (document.open(), then DOM calls, or markup with no script, and no
    # document.close()): the button swapped under the still pointer, the
    # still click is stopped.
    for how, what in (("dom", "built with DOM calls"), ("plain", "written with no script")):
        got = reopen_guard_run(how)
        clicked = got.get("click")
        moved = clicked is not None and num(clicked, "cx") == got.get("mx")
        check(f"click guard, the page rewritten with document.open() and {what}: control: the pointer reached the "
              "new button, and the page swapped in the link", got.get("over") is not None
              and got.get("settled") is not None, (got.get("rebuilt"), got.get("over"), got.get("settled")))
        check(f"click guard, the page rewritten with document.open() and {what}: the still click and right click "
              "reach none of the page's handlers (its first click report is the second click's, at the moved spot, "
              "counting one of each, no contextmenu)", moved and clicked.get("n") == "1" and clicked.get("downs") == "1"
              and clicked.get("pdowns") == "1" and clicked.get("ups") == "1" and clicked.get("ctx") == "0", clicked)

    # 16. A box that clips but can't be scrolled by the user is no
    # scroller for anchoring: what is inside it is held as if the box
    # weren't there. Round 2 took any overflow but visible and clip
    # (overflow-y hidden, or the auto that overflow-x: hidden makes) for a
    # scrolling panel, and so held nothing inside such a wrapper.
    for wrap, what in (("hidden", "overflow: hidden"), ("x-hidden", "overflow-x: hidden"),
                       ("clip", "overflow: clip")):
        reading_held(f"inside a wrapper with {what}, page scrolled, insert at the wrapper's top, above the view",
                     anchor_run("ask-insert-top", pointer="bar", click=False, extra=f"&wrap={wrap}" + DOWN_Q),
                     on_page=False)
        anchored(f"a link under the pointer inside a wrapper with {what}, insert above it",
                 anchor_run("ask-insert", extra=f"&kind=link&wrap={wrap}"))
    # A real scrolling panel inside such a wrapper still is one.
    anchored("in a panel inside a wrapper with overflow: hidden, insert inside the panel",
             anchor_run("ask-insert-in", shape="panel", extra="&wrap=hidden"), scroller="pt")
    in_box("a scrolled panel inside a wrapper with overflow-x: hidden, at the top of the view, a block inserted "
           "inside it", anchor_run("ask-insert-in", shape="panel", pointer="bar", click=False,
                                   extra="&wrap=x-hidden&ptop=200" + BOX_DOWN_Q), pt0=200, panel_by=ANCHOR_SHIFT)

    # 17. Boxes that clip (review round 4, Q42). The one being read
    # follows the engines (Chrome's and Firefox's scroll anchoring): a box
    # scrolled away from its top holds its own content, by its own scroll;
    # any other box, whatever its overflow, is passed through, and the
    # page holds what is read inside it. (Chrome then also scrolls the
    # page, a double jump; Firefox doesn't, and nor does this.) What is
    # under the pointer follows D132: a box whose overflow isn't visible
    # holds what is inside it by its own scroll, or nothing does if it
    # can't scroll; unless the change made the box itself grow or shrink,
    # when the page holds it. Every run on the panel page; the panel at
    # 200..500 px with the button inside it at 250..370.
    for extra, what, page_by in (
            ("&box=hidden", "a 300 px box with overflow: hidden at its top", ANCHOR_SHIFT),
            ("&box=scroll&fill=0&bh=60", "a 300 px box with overflow-y: scroll and nothing to scroll", 60),
            ("&fill=130", "a 300 px box with overflow: auto, exactly full", ANCHOR_SHIFT)):
        in_box(f"read in {what}, at the top of the view, a block inserted inside it",
               anchor_run("ask-insert-in", shape="panel", pointer="bar", click=False, extra=extra + BOX_DOWN_Q),
               page_by=page_by)
    in_box("read in a 300 px ticker with overflow: hidden, at the top of the view, an item added at its top and its "
           "last dropped", anchor_run("ask-tick", shape="panel", pointer="bar", click=False,
                                      extra="&box=hidden&bh=40&fill=40" + BOX_DOWN_Q), page_by=40)
    for extra, what in (("&box=hidden&ptop=200", "overflow: hidden, scrolled by the page's script"),
                        ("&ptop=200", "overflow: auto, scrolled")):
        in_box(f"read in a 300 px box with {what}, at the top of the view, a block inserted inside it",
               anchor_run("ask-insert-in", shape="panel", pointer="bar", click=False, extra=extra + BOX_DOWN_Q),
               pt0=200, panel_by=ANCHOR_SHIFT)
    for extra, what, panel_by, b_by in (
            ("&fill=130", "a 300 px box with overflow: auto, exactly full", ANCHOR_SHIFT, 0),
            ("&box=hidden", "a 300 px box with overflow: hidden", ANCHOR_SHIFT, 0),
            ("&box=scroll&fill=0&bh=60", "a 300 px box with overflow-y: scroll and no room for the block", 0, 60)):
        in_box(f"the pointer on the button in {what}, a block inserted above it inside the box",
               anchor_run("ask-insert-in", shape="panel", click=False, extra=extra), sy0=0, on_page=True,
               panel_by=panel_by, b_by=b_by)
    in_box("the pointer on the button in a 300 px ticker with overflow: hidden, an item added at its top and its "
           "last dropped", anchor_run("ask-tick", shape="panel", click=False, extra="&box=hidden&bh=40&fill=40"),
           sy0=0, on_page=True, b_by=40)
    in_box("the pointer on the button in a 300 px box with overflow: hidden scrolled by the page's script, a block "
           "inserted above it inside the box", anchor_run("ask-insert-in", shape="panel", click=False,
                                                         extra="&box=hidden&ptop=200"),
           sy0=0, pt0=200, on_page=True, panel_by=ANCHOR_SHIFT)

    # 18. (review round 4, Q37) The page's own listener on the window, added
    # at once after document.open() and so before any the browser's script
    # could put back: the still click and right click after a swap reach
    # neither it nor the link; after a 1 px move a click reaches both.
    for how, what in (("dom", "built with DOM calls"), ("plain", "written with no script")):
        got = reopen_guard_run(how, "&listen=1")
        clicked = got.get("click")
        moved = clicked is not None and num(clicked, "cx") == got.get("mx")
        label = f"click guard, the page rewritten with document.open() and {what}, its own window listeners added at once"
        check(f"{label}: control: the pointer reached the new button, and the page swapped in the link",
              got.get("over") is not None and got.get("settled") is not None,
              (got.get("rebuilt"), got.get("over"), got.get("settled")))
        check(f"{label}: the still click and right click reach none of the link's handlers (its first click report is "
              "the moved click's, counting one of each, no contextmenu)", moved and clicked.get("n") == "1"
              and clicked.get("downs") == "1" and clicked.get("pdowns") == "1" and clicked.get("ups") == "1"
              and clicked.get("ctx") == "0", clicked)
        check(f"{label}: nor the page's window listeners (at the moved click they had seen one press, one release, "
              "one click, no contextmenu)", moved and clicked.get("wdowns") == "1" and clicked.get("wpdowns") == "1"
              and clicked.get("wups") == "1" and clicked.get("wclicks") == "1" and clicked.get("wctx") == "0", clicked)

    # 19. (review round 5) The pointer resting inside a frame, the
    # document around it puts a link over the pointer's spot, not over
    # where the pointer came into the frame: the still click and right
    # click reach neither the link nor the frame; after a 1 px move a click
    # lands on the link. In a frame, and in a frame in a frame.
    for path, what in (("/anchor-inframe", "a frame"), ("/anchor-inframe-nest", "a frame in a frame")):
        got = inframe_guard_run(path)
        clicked = got.get("click")
        label = f"click guard, the pointer resting in {what}, a link put over it by the document around it"
        check(f"{label}: control: the frame saw the pointer's moves and the link went in", got.get("settled") is not None,
              got.get("settled"))
        check(f"{label}: the still click and right click reach none of the link's handlers (its first click report is "
              "the moved click's, counting one press and one release, no contextmenu)",
              clicked is not None and num(clicked, "cx") == ANCHOR_POINT[0] + 1 and clicked.get("n") == "1"
              and clicked.get("downs") == "1" and clicked.get("ups") == "1" and clicked.get("ctx") == "0", clicked)
        check(f"{label}: nor the frame under the link", got.get("fclicks") == [], got.get("fclicks"))

    # 20. (review round 5) With the page at its top, a scrolled panel at
    # the top of the view still holds what is read in it: the spec's "no
    # anchor at the top" is each scroller's own (Firefox's nested
    # scroller keeps its anchor whatever the page's scroll).
    in_box("read in a scrolled panel at the top of the view, the page at its top, a block inserted inside it",
           anchor_run("ask-insert-in", shape="panel", pointer="bar", click=False, extra="&pfirst=1&ptop=200"),
           sy0=0, pt0=200, panel_by=ANCHOR_SHIFT, top0=50)

    # 21. (review round 6) After a grab (a select's popup) the pointer
    # moved while the popup was open and the page learned the new place
    # when it closed; then the page swaps a link under the still pointer:
    # the still click and right click reach none of the page's own
    # listeners (in first, after document.open()); the moved click does.
    # Without the grab, the same (the control).
    for grab, what in ((False, "after a plain move"), (True, "after the pointer moved during a select's popup")):
        got = grab_guard_run(grab)
        w0, ws = got.get("w0"), got.get("w") or []
        label = f"click guard, the page rewritten with its own listeners first, {what}, a link swapped under the still pointer"
        check(f"{label}: control: the page saw the pointer at 900 and the link went in",
              got.get("at900") is not None and got.get("settled") is not None, (got.get("at900"), got.get("settled")))
        first = ws[0] if ws else None
        check(f"{label}: the still click and right click reach none of the page's listeners (its first report after "
              "them is the moved click's press: one press more, no release, click or context menu)",
              w0 is not None and first is not None and num(first, "d") == num(w0, "d") + 1
              and num(first, "u") == num(w0, "u") and num(first, "c") == num(w0, "c") and num(first, "x") == num(w0, "x"),
              (w0, ws))

# ------------------------------------------- M4, T10: the block lists
#
# Written before the code (M4 T10; D102, D103, D107, D110, D120 B, D137).
# What these scenarios expect of the browser, which the code writer builds
# to:
#
# Hooks (environment variables, read only in a test-hooks build; a plain
# build doesn't hold their names, tests/test_hooks.rs):
#   UB_TEST_LIST_BASE  a URL ending in "/" that stands in for
#            "https://easylist.to/easylist/": the lists are fetched from
#            BASE + "easylist.txt" and BASE + "easyprivacy.txt", with the
#            same networking as the real ones (soup on Linux). Without it,
#            a test-hooks build fetches the real addresses, as a plain
#            build always does; the run's own network namespace has no way
#            out, and scenario blocklists-real-host checks where those
#            attempts go.
#   UB_TEST_HELPER_CRASH_ON  text: the compile helper (D137), when what it
#            is given to compile (the list text, or the rules converted
#            from it, whichever the helper receives) contains this text,
#            aborts (std::process::abort, SIGABRT) instead of compiling: it
#            stands in for a list line that crashes, hangs or exhausts
#            WebKit's rule compiler.
#   UB_TEST_RULES_REFUSE_ON  text: when what the helper is given contains
#            this text, the helper adds one rule WebKit can't compile (a
#            `url-filter` of "(", an unbalanced group; any rule WebKit
#            refuses will do) to the set before handing it to WebKit, so
#            WebKit refuses the whole set, as it would a hostile line the
#            converter let through.
#
# Step (UB_TEST_STEPS, test-hooks only):
#   "blocklists-fetch" (message ignored)  the lists are fetched again
#            from their base now, converted, and compiled in a helper, and
#            the result is swapped in or not by D120 B. Since T11 it asks about both lists whatever
#            their expiry, as a trigger asks about the lists that are due:
#            conditionally, with the validators of the texts in force, so
#            a list that hasn't changed is answered 304 and its text in
#            force is compiled with the changed one. It is how these
#            scenarios get a second rule set in one run, so that "the
#            previous rules stay in force" has a previous set to keep.
#
# Test-log events:
#   blocklist-helper {pid}  the browser started a helper process for one
#            compile; `pid` is its process id (not the browser's own).
#   blocklist-helper-ended {pid, code, signal}  the browser has reaped
#            that helper (it is gone, not a zombie): `code` its exit
#            status, or null if a signal ended it; `signal` that signal's
#            number, or null.
#   blocklist-installed {rules}  a rule set converted from the lists, and
#            accepted by WebKit, is in force from now on: while the browser
#            is untrusted, every web view, living or made after this event,
#            is blocked by it, alongside the local-network guard's rules
#            (D154: it is swapped into every living untrusted view before
#            this event, the new set added before the old is taken off; a
#            trusted view is left alone). `rules` is the
#            number of rules converted from the lists (an integer > 0).
#            Logged at first launch once the lists are ready, after each
#            later compile WebKit accepts, and at a launch that has a rule
#            set from before (whose rules are then in force before any
#            page loads).
#   blocklist-kept {reason, error}  a new rule set was not put in force,
#            and whatever was in force stays (the last set WebKit
#            accepted, or, at first launch, no list rules at all; the
#            local-network guard always). `reason`:
#              "helper-crashed"  the helper ended without a result (a
#                                signal, running out of memory, a non-zero
#                                exit);
#              "refused"         WebKit refused the rules;
#              "empty"           the lists gave no rules, and nothing was
#                                handed to WebKit (an empty set is never
#                                handed over);
#            other reasons (a failed download, say) may be logged too;
#            these scenarios don't read them. `error` is free text.
#
# While the browser is trusted (the switch, D154) a web view is made with
# the local-network guard's rules and none of the lists'.
#
# When the lists outgrow WebKit's 150,000-rule cap, the last set WebKit
# accepted stays in force (D145 B; scenario blocklists-caps, M5 T6). The
# notice D145 adds is shown the D141 way, which M5 T9 builds; no scenario
# here checks it.
#
# The stand-in lists are served by the test server (tests/support/
# server.py, /lists/<set>/<name>), and the page that asks for listed and
# unlisted things is its /blocklist-page; BLOCK_RESOURCES below mirrors the
# server's.

LISTS_DIR = WORK / "lists"   # server.py's LISTS: "lists" beside the server's log
LIST_FILES = ["easylist.txt", "easyprivacy.txt"]

EASYLIST = """[Adblock Plus 2.0]
! Title: EasyList (Untitled Browser's test stand-in)
! Expires: 4 days (update frequency)
||other.test^*/ub-ads/
/ub-listed-ad.
@@||other.test^*/ub-ads/ub-excepted-
"""
EASYPRIVACY = """[Adblock Plus 2.0]
! Title: EasyPrivacy (Untitled Browser's test stand-in)
! Expires: 4 days (update frequency)
/ub-listed-tracker.
"""
SECOND_FILTER = "/ub-second-listed.\n"   # a filter only the later lists add
CRASH_MARK = "ubhelpercrashmark"         # UB_TEST_HELPER_CRASH_ON
REFUSE_MARK = "ubwebkitrefusemark"       # UB_TEST_RULES_REFUSE_ON
EMPTY_LIST = "[Adblock Plus 2.0]\n! Title: nothing listed\n! Expires: 4 days (update frequency)\n"
LIST_HOOKS = {"UB_TEST_HELPER_CRASH_ON": CRASH_MARK, "UB_TEST_RULES_REFUSE_ON": REFUSE_MARK}

# server.py's BLOCK_RESOURCES: what /blocklist-page asks for, by name, and
# the path each is requested at (followed by ?tag=<the page's tag>).
BLOCK_RESOURCES = {
    "ad-domain": "/ub-ads/banner.png",             # EasyList, ||other.test^*/ub-ads/ (img)
    "ad-path": "/sub/ub-listed-ad.png",            # EasyList, /ub-listed-ad. (img)
    "tracker-script": "/sub/ub-listed-tracker.js",   # EasyPrivacy (script)
    "tracker-fetch": "/sub/ub-listed-tracker.json",  # EasyPrivacy (fetch)
    "excepted": "/ub-ads/ub-excepted-banner.png",  # EasyList's @@ exception: allowed
    "unlisted": "/sub/ub-unlisted.png",            # in no list
    "second": "/sub/ub-second-listed.png",         # listed only by SECOND_FILTER
    "local": "/sub/ub-local-from-public.png",      # localhost: the local-network guard refuses it
}
LISTED = {"ad-domain", "ad-path", "tracker-script", "tracker-fetch"}
REAL_LIST_HOSTS = ["easylist.to", "easylist-downloads.adblockplus.org", "secure.fanboy.co.nz"]
REAL_HOSTS_MARK = "# ub-integration real block-list hosts"
REAL_LOG = WORK / "real-list-hosts.log"


def list_base(name):
    return f"https://other.test:8443/lists/{name}/"


def blocklist_page(host, tag):
    return f"https://{host}:8443/blocklist-page?tag={tag}"


def write_lists(name, easylist=EASYLIST, easyprivacy=EASYPRIVACY, hold=False):
    """Writes the lists the test server serves under /lists/<name>/; with
    `hold`, their responses are held until release_lists."""
    d = LISTS_DIR / name
    d.mkdir(parents=True, exist_ok=True)
    for f, text in zip(LIST_FILES, [easylist, easyprivacy]):
        (d / f).write_text(text)
        if hold:
            (d / (f + ".hold")).write_text("")


def release_lists(name):
    """Lets the server answer the held list requests (deletes the .hold
    files); returns the time it did."""
    t = time.time()
    for f in LIST_FILES:
        with contextlib.suppress(FileNotFoundError):
            (LISTS_DIR / name / (f + ".hold")).unlink()
    return t


def list_requests(name, after=0.0):
    """The server's log entries for the lists of set `name`, at or after
    `after`."""
    return [e for e in server_log() if e["path"].split("?")[0].startswith(f"/lists/{name}/") and e["t"] >= after]


def wait_lists_asked(name, after=0.0, what="the browser to ask for both lists"):
    """Waits for the server to have been asked for both lists of `name` (at
    or after `after`); returns those entries, or None."""
    def both():
        got = list_requests(name, after)
        return got if {e["path"].split("?")[0].rsplit("/", 1)[1] for e in got} >= set(LIST_FILES) else None
    return wait_until(both, what, alive=CURRENT.get("proc"))


def reached(tag):
    """The BLOCK_RESOURCES names whose request for the page tagged `tag`
    reached the test server."""
    got = {e["path"] for e in server_log()}
    return {n for n, p in BLOCK_RESOURCES.items() if f"{p}?tag={tag}" in got}


def blocklist_load(st, url, tag):
    """Loads `url` (a /blocklist-page) in the focused page with the bar's
    navigate, as if typed (with nothing selected, it makes a new page), and
    waits for the page to report that every request settled. Returns
    (the time of the navigate, the names that reached the server), or
    (time, None) if the page never reported."""
    msg = handled(st, "bar", {"type": "navigate", "input": url})
    if not msg:
        return None, None
    rep = wait_server(lambda p: p == f"/report/blocklist-settled?tag={tag}", f"the page tagged {tag} to settle",
                      after=msg["t"])
    return msg["t"], (reached(tag) if rep else None)


def settled_page(tag):
    """Waits for the page tagged `tag` (loaded some other way, such as
    UB_START_URL) to report; returns the names that reached the server, or
    None."""
    rep = wait_server(lambda p: p == f"/report/blocklist-settled?tag={tag}", f"the page tagged {tag} to settle")
    return reached(tag) if rep else None


def blocked_ok(got, blocked=LISTED, allowed=("unlisted", "excepted")):
    """Whether a page's requests show `blocked` blocked (none reached the
    server) and `allowed` allowed (all did), with the local-network guard
    holding ("local" never reaches the server)."""
    return got is not None and not (set(blocked) & got) and set(allowed) <= got and "local" not in got


def unblocked_ok(got):
    """Whether every listed request reached the server (nothing was
    blocked by the lists), with the local-network guard still holding."""
    return got is not None and LISTED <= got and "unlisted" in got and "local" not in got


def helper_state(pid):
    """What /proc shows of `pid`: "gone" (no such process, or one that
    isn't the browser's executable: the pid was reused), "zombie" (ended
    but not reaped), or "running" (the browser's executable)."""
    try:
        status = Path(f"/proc/{pid}/status").read_text()
    except (FileNotFoundError, ProcessLookupError):
        return "gone"
    state = next((l.split()[1] for l in status.splitlines() if l.startswith("State:")), "?")
    if state.startswith("Z"):
        return "zombie" if Path(BIN).name.startswith(Path(f"/proc/{pid}/comm").read_text().strip()) else "gone"
    try:
        return "running" if os.path.realpath(f"/proc/{pid}/exe") == os.path.realpath(BIN) else "gone"
    except OSError:
        return "gone"


def stray_helpers(browser):
    """The processes under the browser's own (pid `browser`) that are the
    browser's executable, running or unreaped: a helper left behind.
    WebKit's own processes are other executables, and aren't counted."""
    return [p for p in descendants(browser) if helper_state(p) != "gone"]


def helpers_gone(log, after=0.0):
    """For every helper the run logged starting (at or after `after`):
    waits for its blocklist-helper-ended, then reads /proc. Returns
    (pids, {pid: state}, stray helpers under the browser), or
    (pids, None, None) if one never ended."""
    pids = [e["detail"]["pid"] for e in events(log) if e["event"] == "blocklist-helper" and e["t"] >= after]
    for pid in pids:
        if not logged(is_event("blocklist-helper-ended", pid=pid), f"the helper {pid} to be reaped", after=after):
            return pids, None, None
    proc = CURRENT.get("proc")
    browser = browser_pid(proc.pid) if proc and proc.poll() is None else None
    return pids, {p: helper_state(p) for p in pids}, (stray_helpers(browser) if browser else None)


def helpers_ok(h):
    pids, states, stray = h
    return bool(pids) and all(isinstance(p, int) for p in pids) and states is not None \
        and all(s == "gone" for s in states.values()) and stray == []


class RealListHosts:
    """The real block-list hosts, caught inside the run: REAL_LIST_HOSTS
    point at 127.0.0.1 in the run's own /etc/hosts, and a catcher listens on
    127.0.0.1:443 and :80 (nothing else of the suite's uses those ports)
    and writes a line to REAL_LOG for each connection: {port, name, t},
    `name` being the TLS ClientHello's server name, or the HTTP Host,
    as far as the first bytes show it (null if they don't). The run's
    network namespace has no way out, so nothing could reach the real
    hosts anyway; this shows whether the browser tried. Removed on exit.
    Needs root."""

    def __enter__(self):
        import socket
        import threading
        hosts = Path("/etc/hosts")
        text = hosts.read_text()
        if REAL_HOSTS_MARK not in text:
            hosts.write_text(text + ("" if text.endswith("\n") else "\n")
                             + f"127.0.0.1 {' '.join(REAL_LIST_HOSTS)} {REAL_HOSTS_MARK}\n")
        REAL_LOG.write_text("")
        self.socks = []
        for port in (443, 80):
            s = socket.socket()
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("127.0.0.1", port))
            s.listen(16)
            self.socks.append(s)
            threading.Thread(target=self._accept, args=(s, port), daemon=True).start()
        return self

    def _accept(self, s, port):
        import threading
        while True:
            try:
                conn, _ = s.accept()
            except OSError:
                return
            threading.Thread(target=self._take, args=(conn, port), daemon=True).start()

    def _take(self, conn, port):
        try:
            data = conn.recv(8192)
        except OSError:
            data = b""
        finally:
            conn.close()
        with open(REAL_LOG, "a") as f:
            f.write(json.dumps({"port": port, "name": first_name(data), "t": time.time()}) + "\n")

    def connections(self, after=0.0):
        lines = REAL_LOG.read_text().split("\n")[:-1] if REAL_LOG.exists() else []
        return [c for c in (json.loads(l) for l in lines if l.strip()) if c["t"] >= after]

    def __exit__(self, *exc):
        import socket
        for s in self.socks:
            with contextlib.suppress(OSError):
                s.shutdown(socket.SHUT_RDWR)
            s.close()
        hosts = Path("/etc/hosts")
        hosts.write_text("".join(l for l in hosts.read_text().splitlines(True) if REAL_HOSTS_MARK not in l))


def first_name(data):
    """The server name a connection's first bytes ask for: a TLS
    ClientHello's server_name, or an HTTP request's Host; None if neither
    can be read."""
    if data[:1] == b"\x16":
        try:
            i = 5 + 4 + 2 + 32
            i += 1 + data[i]
            i += 2 + int.from_bytes(data[i:i + 2], "big")
            i += 1 + data[i]
            end = i + 2 + int.from_bytes(data[i:i + 2], "big")
            i += 2
            while i + 4 <= end:
                kind, n = int.from_bytes(data[i:i + 2], "big"), int.from_bytes(data[i + 2:i + 4], "big")
                if kind == 0:
                    m = int.from_bytes(data[i + 7:i + 9], "big")
                    return data[i + 9:i + 9 + m].decode("ascii", "replace")
                i += 4 + n
        except (IndexError, ValueError):
            return None
        return None
    for line in data.decode("latin-1").split("\r\n")[1:]:
        if line.lower().startswith("host:"):
            return line.split(":", 1)[1].strip().split(":")[0]
    return None


def no_real_requests(real, label, after=0.0):
    c = real.connections(after)
    check(f"{label}: no request goes to the real list hosts ({', '.join(REAL_LIST_HOSTS)})", c == [], c)


def scenario_blocklists():
    """T10 (D102, D103), with D154: at first launch, with UB_TEST_LIST_BASE
    pointing at the test server, the browser asks for both lists by itself,
    with its own networking (not a web view's: no WebKit User-Agent), and
    installs the rules converted from them. Untrusted (the switch at
    launch), on a page (public.test) the listed ad (two EasyList filters,
    one by domain, one by path) and the listed tracker (EasyPrivacy, as a
    script and as a fetch) never reach the server; the unlisted request and
    the one an EasyList exception (@@) allows do; the local-network guard
    still refuses the page's request to localhost. The compile ran in a
    helper process, gone afterwards. (Trust is the switch's, scenario
    trust-switch.)

    Run 2, a relaunch on the same data folder, with the list server holding
    any new download: the first page (LONG_HOST), loaded at start, is
    blocked by the rules kept from run 1. No request goes to the real list
    hosts in either run."""
    reset_server_log()
    label = "blocklists"
    name = f"bl-{time.time_ns()}"
    write_lists(name)
    data = WORK / f"blocklists-{time.time_ns()}"
    hooks = {"UB_TEST_LIST_BASE": list_base(name)}
    public = lambda tag: blocklist_page("public.test", tag)  # noqa: E731
    s = {}
    with RealListHosts() as real:
        def drive(st):
            s["asked"] = wait_lists_asked(name)
            s["installed"] = logged(lambda e: e["event"] == "blocklist-installed", "the block rules to be installed")
            if not bar_ready():
                return
            _, s["u1"] = blocklist_load(st, public("u1"), "u1")
            s["helpers"] = helpers_gone(CURRENT.get("log"))
        steps_run(None, drive, data_dir=data, extra=hooks)
        asked = s.get("asked") or []
        check(f"{label}: at first launch, with no page asked for, the browser asks the list server for "
              "easylist.txt and easyprivacy.txt", bool(asked), list_requests(name))
        check(f"{label}: ... with its own networking, not a web view's (no WebKit User-Agent)",
              bool(asked) and all("AppleWebKit" not in e.get("ua", "") for e in asked), [e.get("ua") for e in asked])
        inst = s.get("installed")
        check(f"{label}: the rules converted from the lists are installed (blocklist-installed, rules > 0)",
              bool(inst) and isinstance(inst["detail"]["rules"], int) and inst["detail"]["rules"] > 0,
              inst and inst["detail"])
        check(f"{label}: untrusted, the listed ad and tracker never reach the server; the unlisted "
              "request and the exception do; the local-network guard still holds",
              blocked_ok(s.get("u1"), allowed=("unlisted", "excepted", "second")), s.get("u1"))
        check(f"{label}: the compile ran in a helper process, reaped and gone once it was done (D137)",
              helpers_ok(s.get("helpers", ([], None, None))), s.get("helpers"))
        no_real_requests(real, f"{label}, run 1")

        # Run 2: a relaunch. A new download, if one is made, is held, so it
        # can't be what blocks.
        write_lists(name, hold=True)
        r = {}
        long_page = blocklist_page(LONG_HOST, "r1")

        def drive2(st):
            try:
                r["r1"] = settled_page("r1")
            finally:
                release_lists(name)
        steps_run(long_page, drive2, data_dir=data, extra=hooks)
        check(f"{label}: after a relaunch, the first page (loaded at start) is blocked by the rules kept from the "
              "first launch", blocked_ok(r.get("r1")), r.get("r1"))
        no_real_requests(real, f"{label}, run 2")


# D156: a `$document` filter blocks the page itself. Its filter in the
# stand-in EasyList matches the unlisted image's name, so the same filter
# meets both a page's own image and a top-level page.
DOCUMENT_FILTER = "/ub-unlisted.$document\n"
# Q5: an exception that names documents with another type, or every type,
# undoes a page block. Each address has a page block and such an exception.
DOCUMENT_EXCEPTIONS = (
    "/ub-docexc-frame.$document\n@@/ub-docexc-frame.$document,subdocument\n"
    "/ub-docexc-all.$document\n@@/ub-docexc-all.$all\n"
)


def page_load_outcome(st, url):
    """Opens `url` in the focused page with the bar's navigate, as if typed,
    and waits for the load to commit or fail. Returns ("loaded" or
    "failed", whether the server was asked for the address's path), or
    (None, None).

    Only events that belong to this load count. WebKit's loads overlap: a
    failed load is followed by WebKit's own error page, which the next
    navigation cancels, and that cancel is a main-frame failure too; and a
    finished load is reported with the view's address when the report is
    made (wry), which may already be the typed one, before its own load has
    done anything (both seen under load, found in T19). So the load starts
    with the browser's judgement of this address (`navigation`, Allow); it
    failed if the main frame's load of this address fails after that (the
    failure names the address that failed), and it loaded if a load commits
    at this address (`page-load` started) and then finishes. (Whether the commit is
    marked as the user's isn't asked: the cancelled error page's failure
    can end that mark before this load commits, seen once, reported with
    T19.)"""
    msg = handled(st, "bar", {"type": "navigate", "input": url})
    if not msg:
        return None, None
    path = url.split(":8443", 1)[1]
    nav = logged(lambda e: e["event"] == "navigation" and e["detail"]["url"] == url
                 and e["detail"]["decision"] == "Allow", f"the browser to allow {url}", after=msg["t"])
    if not nav:
        return None, None
    end = logged(lambda e: (e["event"] == "main-load-failed" and e["detail"].get("url") == url)
                 or (e["event"] == "page-load" and e["detail"]["started"] and e["detail"]["url"] == url),
                 f"the load of {url} to commit or fail", after=nav["t"])
    if not end:
        return None, None
    if end["event"] == "main-load-failed":
        return "failed", path in paths()
    done = logged(lambda e: e["event"] == "page-load" and not e["detail"]["started"] and e["detail"]["url"] == url,
                  f"the load of {url} to finish", after=end["t"])
    return ("loaded" if done else None), path in paths()


def scenario_blocklists_document():
    """D156 (CA-P1 C): a `$document` filter blocks the page itself, and only
    the page. The stand-in EasyList adds /ub-unlisted.$document. Untrusted
    (the switch at launch), once the lists are installed:

    - a page (public.test's /blocklist-page) loads, its listed requests
      are blocked as ever, and its image /sub/ub-unlisted.png, which the
      `$document` filter's pattern matches, reaches the server: the filter
      is for documents, not every type. (Brave's conversion, an empty type
      list, which WebKit reads as every type, blocks it.)
    - typing https://public.test:8443/ub-unlisted.html opens WebKit's
      blocked page: the load fails (main-load-failed) and the server is
      never asked for it. (Brave's conversion, undone by the first-party
      document exception after it, lets the page load.)
    - control: typing https://public.test:8443/ub-other.html, which no
      filter matches, loads, and the server is asked for it.
    - Q5: the stand-in EasyList adds DOCUMENT_EXCEPTIONS too: typing
      https://public.test:8443/ub-docexc-frame.html, which a page block
      and a `$document,subdocument` exception match, loads, and the server
      is asked for it; so does ub-docexc-all.html, with a `$all` exception.
      (Before Q5 those exceptions came before the page blocks, which they
      then didn't undo.)"""
    reset_server_log()
    label = "blocklists-document"
    name = f"bld-{time.time_ns()}"
    write_lists(name, easylist=EASYLIST + DOCUMENT_FILTER + DOCUMENT_EXCEPTIONS)
    data = WORK / f"blocklists-document-{time.time_ns()}"
    hooks = {"UB_TEST_LIST_BASE": list_base(name)}
    s = {}
    with RealListHosts() as real:
        def drive(st):
            s["installed"] = logged(lambda e: e["event"] == "blocklist-installed", "the block rules to be installed")
            if not s["installed"] or not bar_ready():
                return
            _, s["d1"] = blocklist_load(st, blocklist_page("public.test", "d1"), "d1")
            s["listed"] = page_load_outcome(st, f"https://public.test:8443/ub-unlisted.html?tag=d2-{name}")
            s["other"] = page_load_outcome(st, f"https://public.test:8443/ub-other.html?tag=d3-{name}")
            s["docexc frame"] = page_load_outcome(st, f"https://public.test:8443/ub-docexc-frame.html?tag=d4-{name}")
            s["docexc all"] = page_load_outcome(st, f"https://public.test:8443/ub-docexc-all.html?tag=d5-{name}")
        steps_run(None, drive, data_dir=data, extra=hooks)
        check(f"{label}: the rules converted from the lists, with a $document filter, are installed",
              bool(s.get("installed")), s.get("installed"))
        check(f"{label}: untrusted, a page's listed requests are blocked, and its image that the $document "
              "filter's pattern matches reaches the server (the filter is for documents only)",
              blocked_ok(s.get("d1"), allowed=("unlisted", "excepted", "second")), s.get("d1"))
        check(f"{label}: a typed address the $document filter matches is blocked: the load fails, and the "
              "server is never asked for it", s.get("listed") == ("failed", False), s.get("listed"))
        check(f"{label}: control: a typed address no filter matches loads, and the server is asked for it",
              s.get("other") == ("loaded", True), s.get("other"))
        check(f"{label}: a typed address a page block and a $document,subdocument exception match loads, and the "
              "server is asked for it (the exception undoes the page block)",
              s.get("docexc frame") == ("loaded", True), s.get("docexc frame"))
        check(f"{label}: a typed address a page block and a $all exception match loads, and the server is asked "
              "for it", s.get("docexc all") == ("loaded", True), s.get("docexc all"))
        no_real_requests(real, label)


# M5: element hiding. The stand-in EasyList adds a generic hiding filter, one
# for public.test, one for every site but LONG_HOST, and a page exception
# (@@...$document) for one address; server.py's /hide-page has an element
# each names, and one none does.
HIDING_FILTERS = (
    "###ub-hide-g\npublic.test##.ub-hide-s\n"
    f"~{LONG_HOST}##.ub-hide-n\n"
    "@@||public.test^*/ub-hide-excepted$document\n"
)


def hide_report(st, url, tags):
    """Opens `url` (a /hide-page, or one with frames) in the focused page
    with the bar's navigate, as if typed, and waits for each page tagged in
    `tags` to report what its elements show. Returns {tag: {"g", "s", "n",
    "u", "x", "y", "e": the element's computed display}}, or None."""
    msg = handled(st, "bar", {"type": "navigate", "input": url})
    if not msg:
        return None
    got = {}
    for tag in tags:
        if not wait_server(lambda p: p.startswith(f"/report/hide?tag={tag}&"), f"the page tagged {tag} to report",
                           after=msg["t"]):
            return None
        from urllib.parse import parse_qs, urlsplit
        path = next(e["path"] for e in server_log() if e["path"].startswith(f"/report/hide?tag={tag}&"))
        got[tag] = {k: v[0] for k, v in parse_qs(urlsplit(path).query).items() if k in "gsnuxye"}
    return got


def scenario_blocklists_hiding():
    """M5: a list's element hiding applies on the page the user goes to, as
    in its frames, and its exceptions still undo it. The stand-in EasyList
    adds HIDING_FILTERS. Untrusted (the switch at launch), once the lists
    are installed, each page reports, at its load event, what its four
    elements show (server.py's /hide-page):

    - a page on public.test, with a frame from other.test: on the page, the
      generic filter's, public.test's and the every-site-but-LONG_HOST
      filter's elements are hidden (display none); in the frame, the
      generic filter's is hidden; in both, the element no filter names is
      shown (the control). (Before M5 the page itself hid nothing: every
      hiding rule came before the first-party document exception, which
      undoes the rules before it on the page's own load.)
    - a page on LONG_HOST, the site the third filter excepts: the generic
      filter's element is hidden, the third filter's is shown.
    - the page the exception (@@...$document) names, on public.test:
      nothing is hidden. (Checked at its load event, before it loads
      anything else: WebKit adds the hiding again on each later load the
      page makes, which the exception, for documents, doesn't undo.)"""
    reset_server_log()
    label = "blocklists-hiding"
    name = f"blh-{time.time_ns()}"
    write_lists(name, easylist=EASYLIST + HIDING_FILTERS)
    data = WORK / f"blocklists-hiding-{time.time_ns()}"
    hooks = {"UB_TEST_LIST_BASE": list_base(name)}
    from urllib.parse import quote
    s = {}
    with RealListHosts() as real:
        def drive(st):
            s["installed"] = logged(lambda e: e["event"] == "blocklist-installed", "the block rules to be installed")
            if not s["installed"] or not bar_ready():
                return
            frame = f"https://other.test:8443/hide-page?tag=h1f-{name}"
            s["top"] = hide_report(st, f"{PUBLIC_ORIGIN}/hide-page?tag=h1-{name}&frame={quote(frame, safe='')}",
                                   [f"h1-{name}", f"h1f-{name}"])
            s["long"] = hide_report(st, f"https://{LONG_HOST}:8443/hide-page?tag=h2-{name}", [f"h2-{name}"])
            s["excepted"] = hide_report(st, f"{PUBLIC_ORIGIN}/ub-hide-excepted?tag=h3-{name}", [f"h3-{name}"])
        steps_run(None, drive, data_dir=data, extra=hooks)
        top = (s.get("top") or {}).get(f"h1-{name}")
        frame = (s.get("top") or {}).get(f"h1f-{name}")
        long_ = (s.get("long") or {}).get(f"h2-{name}")
        exc = (s.get("excepted") or {}).get(f"h3-{name}")
        shown = lambda r, k: bool(r) and r.get(k) not in (None, "none")  # noqa: E731
        hidden = lambda r, k: bool(r) and r.get(k) == "none"  # noqa: E731
        check(f"{label}: the rules converted from the lists, with hiding filters, are installed",
              bool(s.get("installed")), s.get("installed"))
        check(f"{label}: on a page the user goes to, the generic, the site's and the every-site-but-one hiding "
              "filters' elements are hidden, and the element no filter names is shown",
              hidden(top, "g") and hidden(top, "s") and hidden(top, "n") and shown(top, "u"), top)
        check(f"{label}: in a frame from another site, the generic filter's element is hidden, and the element no "
              "filter names is shown", hidden(frame, "g") and shown(frame, "u"), frame)
        check(f"{label}: on the site a hiding filter excepts (~site##), its element is shown, and the generic "
              "filter's is hidden", shown(long_, "n") and hidden(long_, "g") and shown(long_, "u"), long_)
        check(f"{label}: on the page a page exception (@@...$document) names, nothing is hidden",
              exc is not None and all(shown(exc, k) for k in "gsnu"), exc)
        no_real_requests(real, label)


# The converter-skips audit, part B: a hiding exception (#@#) undoes the
# hiding of its selector on its sites. The stand-in EasyList adds a generic
# filter with an exception for other.test, and a filter for public.test with
# an exception for LONG_HOST, its subdomain.
UNHIDE_FILTERS = (
    "##.ub-hide-x\nother.test#@#.ub-hide-x\n"
    f"public.test##.ub-hide-y\n{LONG_HOST}#@#.ub-hide-y\n"
)


def scenario_blocklists_unhide():
    """The converter-skips audit, part B: a hiding exception (`#@#`) undoes
    the hiding filters of its selector on its sites, and hides nothing of
    its own. The stand-in EasyList adds UNHIDE_FILTERS. Untrusted (the
    switch at launch), once the lists are installed, each /hide-page
    reports what its elements show at its load event:

    - on public.test: the generic filter's element (.ub-hide-x) and
      public.test's (.ub-hide-y) are hidden;
    - on other.test, the generic filter's exception: .ub-hide-x is shown,
      and so is .ub-hide-y, which no filter for other.test names. (Before,
      the exception was a rule of its own, hide everywhere but there: the
      generic filter still hid .ub-hide-x on other.test, and the other
      exception hid .ub-hide-y on every site but LONG_HOST.)
    - on LONG_HOST, a subdomain of public.test that the second exception
      names: .ub-hide-y is shown, .ub-hide-x hidden.
    In each, the element no filter names is shown (the control)."""
    reset_server_log()
    label = "blocklists-unhide"
    name = f"blu-{time.time_ns()}"
    write_lists(name, easylist=EASYLIST + UNHIDE_FILTERS)
    data = WORK / f"blocklists-unhide-{time.time_ns()}"
    hooks = {"UB_TEST_LIST_BASE": list_base(name)}
    s = {}
    pages = [("public", PUBLIC_ORIGIN), ("other", "https://other.test:8443"), ("long", f"https://{LONG_HOST}:8443")]
    with RealListHosts() as real:
        def drive(st):
            s["installed"] = logged(lambda e: e["event"] == "blocklist-installed", "the block rules to be installed")
            if not s["installed"] or not bar_ready():
                return
            for key, origin in pages:
                tag = f"u-{key}-{name}"
                s[key] = (hide_report(st, f"{origin}/hide-page?tag={tag}", [tag]) or {}).get(tag)
        steps_run(None, drive, data_dir=data, extra=hooks)
        shown = lambda r, k: bool(r) and r.get(k) not in (None, "none")  # noqa: E731
        hidden = lambda r, k: bool(r) and r.get(k) == "none"  # noqa: E731
        check(f"{label}: the rules converted from the lists, with hiding exceptions, are installed",
              bool(s.get("installed")), s.get("installed"))
        top, other, long_ = s.get("public"), s.get("other"), s.get("long")
        check(f"{label}: on public.test, the generic filter's and public.test's elements are hidden, and the "
              "element no filter names is shown", hidden(top, "x") and hidden(top, "y") and shown(top, "u"), top)
        check(f"{label}: on other.test, which the generic filter's exception names, its element is shown, and "
              "so is the element only public.test's filter names (the other exception hides nothing)",
              shown(other, "x") and shown(other, "y") and shown(other, "u"), other)
        check(f"{label}: on a subdomain of public.test that an exception names, public.test's filter's element "
              "is shown, and the generic filter's hidden", shown(long_, "y") and hidden(long_, "x") and shown(long_, "u"),
              long_)
        no_real_requests(real, label)


# The converter-skips audit, part B: `$generichide` switches a site's generic
# hiding off. The stand-in EasyList adds one for public.test, beside
# HIDING_FILTERS.
GENERICHIDE_FILTER = "@@||public.test^$generichide\n"


def scenario_blocklists_generichide():
    """The converter-skips audit, part B: `@@||public.test^$generichide`
    switches off the generic hiding filters on public.test's pages (and its
    subdomains'), and leaves the site's own. The stand-in EasyList adds
    HIDING_FILTERS and GENERICHIDE_FILTER. Untrusted (the switch at launch),
    once the lists are installed, each /hide-page reports what its elements
    show at its load event, before it loads anything else (a limit, stated
    in blocklist.md: WebKit adds the generic hiding again with the page's
    next load, which the exception, for the page's own load, doesn't
    match):

    - on public.test: the generic filter's element (#ub-hide-g) and the
      every-site-but-LONG_HOST one's (.ub-hide-n) are shown, public.test's
      own (.ub-hide-s) is hidden. (Before, Brave's converter refused the
      filter, and both generic elements were hidden.)
    - on other.test (control): the generic filter's element is hidden."""
    reset_server_log()
    label = "blocklists-generichide"
    name = f"blg-{time.time_ns()}"
    write_lists(name, easylist=EASYLIST + HIDING_FILTERS + GENERICHIDE_FILTER)
    data = WORK / f"blocklists-generichide-{time.time_ns()}"
    hooks = {"UB_TEST_LIST_BASE": list_base(name)}
    s = {}
    pages = [("public", PUBLIC_ORIGIN), ("other", "https://other.test:8443")]
    with RealListHosts() as real:
        def drive(st):
            s["installed"] = logged(lambda e: e["event"] == "blocklist-installed", "the block rules to be installed")
            if not s["installed"] or not bar_ready():
                return
            for key, origin in pages:
                tag = f"g-{key}-{name}"
                s[key] = (hide_report(st, f"{origin}/hide-page?tag={tag}", [tag]) or {}).get(tag)
        steps_run(None, drive, data_dir=data, extra=hooks)
        shown = lambda r, k: bool(r) and r.get(k) not in (None, "none")  # noqa: E731
        hidden = lambda r, k: bool(r) and r.get(k) == "none"  # noqa: E731
        check(f"{label}: the rules converted from the lists, with a $generichide exception, are installed",
              bool(s.get("installed")), s.get("installed"))
        top, other = s.get("public"), s.get("other")
        check(f"{label}: on public.test, at its load, the generic filters' elements are shown and the site's own "
              "filter's is hidden", shown(top, "g") and shown(top, "n") and hidden(top, "s") and shown(top, "u"), top)
        check(f"{label}: control: on other.test the generic filter's element is hidden",
              hidden(other, "g") and shown(other, "u"), other)
        no_real_requests(real, label)


# The converter-skips audit, part B: an entity (`name.*`) is the site under
# any suffix. The stand-in EasyList adds a hiding filter for other.*.
ENTITY_FILTER = "other.*##.ub-hide-e\n"


def scenario_blocklists_entity():
    """The converter-skips audit, part B: a hiding filter for an entity
    (`other.*`: other under any suffix) hides on other.test and not
    elsewhere. The stand-in EasyList adds ENTITY_FILTER. Untrusted (the
    switch at launch), once the lists are installed, each /hide-page
    reports what its elements show at its load event:

    - on other.test, the entity's element (.ub-hide-e) is hidden. (Before,
      Brave's converter refused a filter whose sites are all entities.)
    - on public.test, it is shown.
    In each, the element no filter names is shown (the control). (The
    expressions approximate the public suffix, and match any host that is
    `other.` followed by more labels: blocklist.md, `top_sites`.)"""
    reset_server_log()
    label = "blocklists-entity"
    name = f"ble-{time.time_ns()}"
    write_lists(name, easylist=EASYLIST + ENTITY_FILTER)
    data = WORK / f"blocklists-entity-{time.time_ns()}"
    hooks = {"UB_TEST_LIST_BASE": list_base(name)}
    s = {}
    pages = [("other", "https://other.test:8443"), ("public", PUBLIC_ORIGIN)]
    with RealListHosts() as real:
        def drive(st):
            s["installed"] = logged(lambda e: e["event"] == "blocklist-installed", "the block rules to be installed")
            if not s["installed"] or not bar_ready():
                return
            for key, origin in pages:
                tag = f"e-{key}-{name}"
                s[key] = (hide_report(st, f"{origin}/hide-page?tag={tag}", [tag]) or {}).get(tag)
        steps_run(None, drive, data_dir=data, extra=hooks)
        shown = lambda r, k: bool(r) and r.get(k) not in (None, "none")  # noqa: E731
        hidden = lambda r, k: bool(r) and r.get(k) == "none"  # noqa: E731
        check(f"{label}: the rules converted from the lists, with an entity's hiding filter, are installed",
              bool(s.get("installed")), s.get("installed"))
        other, top = s.get("other"), s.get("public")
        check(f"{label}: on other.test, the entity other.*'s element is hidden, and the element no filter names "
              "is shown", hidden(other, "e") and shown(other, "u"), other)
        check(f"{label}: on public.test, the entity's element is shown", shown(top, "e") and shown(top, "u"), top)
        no_real_requests(real, label)


# Q46: a filter's sites are the top page's host. The stand-in EasyList adds
# a block for pages on other.test, a block with an exception for pages on
# other.test, and a block for pages anywhere but other.test (server.py's
# /site-page asks for an image each names), with HIDING_FILTERS.
SITE_FILTERS = (
    "/ub-site-block.$domain=other.test\n"
    "/ub-site-exc.\n@@/ub-site-exc.$domain=other.test\n"
    "/ub-site-notfrom.$domain=~other.test\n"
)


def site_load(st, url, tag):
    """Opens `url` (a /site-page) in the focused page with the bar's
    navigate, as if typed, and waits for it to report; returns the names
    of server.py's SITE_RESOURCES whose request reached the server, or
    None."""
    msg = handled(st, "bar", {"type": "navigate", "input": url})
    if not msg:
        return None
    if not wait_server(lambda p: p == f"/report/site-settled?tag={tag}", f"the page tagged {tag} to settle",
                       after=msg["t"]):
        return None
    got = {e["path"] for e in server_log()}
    return {n for n in ("ub-site-block", "ub-site-exc", "ub-site-notfrom", "ub-unlisted")
            if f"/sub/{n}.png?tag={tag}" in got}


def scenario_blocklists_sites():
    """Q46: a filter's sites (`$domain=`, `site##`) are the top page's host,
    not a site's address written anywhere in the top page's address. The
    stand-in EasyList adds SITE_FILTERS and HIDING_FILTERS. Untrusted (the
    switch at launch), once the lists are installed:

    - a page on other.test (control): the block for other.test's pages
      applies, the exception for them undoes its block, the block for every
      page but other.test's doesn't apply, the unlisted image loads.
    - a page on public.test (control): the reverse for the three.
    - a page on public.test whose own address names other.test's address
      in its query (`?via=https://other.test:8443/`), and one that names it
      in its fragment: as on public.test. (Before Q46 WebKit's if-domain
      matched that address as the page's site: the page got other.test's
      block and its exception, and escaped its `~other.test` block.)
    - a /hide-page on other.test whose query names public.test's address:
      public.test's hiding filter (.ub-hide-s) doesn't hide; the generic
      one does.
    - a /hide-page on LONG_HOST, a subdomain of public.test: public.test's
      hiding filter hides, as the list means a site with its subdomains."""
    reset_server_log()
    label = "blocklists-sites"
    name = f"bls-{time.time_ns()}"
    write_lists(name, easylist=EASYLIST + SITE_FILTERS + HIDING_FILTERS)
    data = WORK / f"blocklists-sites-{time.time_ns()}"
    hooks = {"UB_TEST_LIST_BASE": list_base(name)}
    oth = "https://other.test:8443"
    pages = [
        ("other", f"{oth}/site-page?tag=s1-{name}", f"s1-{name}"),
        ("public", f"{PUBLIC_ORIGIN}/site-page?tag=s2-{name}", f"s2-{name}"),
        ("query", f"{PUBLIC_ORIGIN}/site-page?tag=s3-{name}&via={oth}/", f"s3-{name}"),
        ("fragment", f"{PUBLIC_ORIGIN}/site-page?tag=s4-{name}#{oth}/", f"s4-{name}"),
    ]
    s = {}
    with RealListHosts() as real:
        def drive(st):
            s["installed"] = logged(lambda e: e["event"] == "blocklist-installed", "the block rules to be installed")
            if not s["installed"] or not bar_ready():
                return
            for key, url, tag in pages:
                s[key] = site_load(st, url, tag)
            s["hide via"] = hide_report(st, f"{oth}/hide-page?tag=s5-{name}&via={PUBLIC_ORIGIN}/", [f"s5-{name}"])
            s["hide long"] = hide_report(st, f"https://{LONG_HOST}:8443/hide-page?tag=s6-{name}", [f"s6-{name}"])
        steps_run(None, drive, data_dir=data, extra=hooks)
        check(f"{label}: the rules converted from the lists, with site filters, are installed",
              bool(s.get("installed")), s.get("installed"))
        on_other = {"ub-site-exc", "ub-site-notfrom", "ub-unlisted"}
        on_public = {"ub-site-block", "ub-unlisted"}
        check(f"{label}: control: on other.test, its block applies, its exception undoes a block, and the block for "
              "every site but other.test doesn't apply", s.get("other") == on_other, s.get("other"))
        check(f"{label}: control: on public.test, other.test's block and exception don't apply, and the block for "
              "every site but other.test does", s.get("public") == on_public, s.get("public"))
        check(f"{label}: on public.test with other.test's address in the page's query, as on public.test",
              s.get("query") == on_public, s.get("query"))
        check(f"{label}: on public.test with other.test's address in the page's fragment, as on public.test",
              s.get("fragment") == on_public, s.get("fragment"))
        via = (s.get("hide via") or {}).get(f"s5-{name}")
        check(f"{label}: on other.test with public.test's address in the page's query, public.test's hiding "
              "filter doesn't hide, and the generic one does",
              bool(via) and via.get("s") not in (None, "none") and via.get("g") == "none", via)
        long_ = (s.get("hide long") or {}).get(f"s6-{name}")
        check(f"{label}: on a subdomain of public.test, public.test's hiding filter hides",
              bool(long_) and long_.get("s") == "none", long_)
        no_real_requests(real, label)


# Q6: `$popup` filters block a pop-up to their address (WebKit's "popup"
# type), and `$document,popup` filters the page too. The stand-in EasyList
# adds one of each, and an exception for one address of the first; and,
# for a pop-up filter's sites, which are the opener's (Q6 round 2), a
# `$popup,domain=` filter, a `~domain` one, and a `$popup` block with an
# exception for pop-ups opened from public.test.
POPUP_FILTERS = (
    "/ub-popup-only.$popup\n/ub-docpop.$document,popup\n@@/ub-popup-only.html?ok=$popup\n"
    "/ub-popup-from.$popup,domain=public.test\n"
    "/ub-popup-notfrom.$popup,domain=~other.test\n"
    "/ub-popup-exc.$popup\n@@/ub-popup-exc.$popup,domain=public.test\n"
)


# An opener's origin with "#" and a query to add to its address, naming a
# site's address there (see `cases` in scenario_blocklists_popups).
VIA_PUBLIC = "#&via=https://public.test:8443/"
VIA_OTHER = "#&via=https://other.test:8443/"


def scenario_blocklists_popups():
    """Q6: `$popup` and `$document,popup` filters convert as written, and a
    pop-up filter's sites are the opener's. The stand-in EasyList adds
    POPUP_FILTERS. Untrusted (the switch at launch), once the lists are
    installed:

    - typing https://public.test:8443/ub-popup-only.html, which only the
      `$popup` filter matches, loads, and the server is asked for it: the
      filter is for pop-ups, not pages.
    - typing https://public.test:8443/ub-docpop.html, which the
      `$document,popup` filter matches, opens WebKit's blocked page: the
      load fails and the server is never asked for it (as D156 blocks a
      `$document` page).
    - a /pair-page opener that opens a pop-up on a click, for each case in
      `cases` below: a blocked pop-up's click runs (the page reports what
      window.open gave), the server is never asked for its address, and no
      new row opens before the next case's click; an opened one's address
      is asked for and it gets a row. Blocked: from public.test to the
      `$popup` address and to the `$document,popup` address; from
      public.test (the named opener) to other.test's /ub-popup-from.;
      from public.test (not the excluded opener) to other.test's
      /ub-popup-notfrom.; from other.test to public.test's /ub-popup-exc.
      (the exception names public.test as the opener, not the target).
      Opened: from public.test to the address the first exception names
      (the control); from other.test to public.test's /ub-popup-from.
      (the named site is the target, not the opener); from other.test (the
      excluded opener) to public.test's /ub-popup-notfrom.; from
      public.test to other.test's /ub-popup-exc. (excepted from there).
      And /ub-popup-from., /ub-popup-notfrom. and /ub-popup-exc. again,
      from an opener on the other site whose own address carries the named
      site's address in its query (`&via=https://<site>:8443/`): opened,
      blocked, blocked, as from any other opener.
      The blocked pop-ups' addresses are checked once every case has run,
      so one that loaded late would be seen."""
    reset_server_log()
    label = "blocklists-popups"
    name = f"blp-{time.time_ns()}"
    write_lists(name, easylist=EASYLIST + POPUP_FILTERS)
    data = WORK / f"blocklists-popups-{time.time_ns()}"
    hooks = {"UB_TEST_LIST_BASE": list_base(name)}
    pub, oth = PUBLIC_ORIGIN, "https://other.test:8443"
    # (tag, the opener's origin, the pop-up's address, opens, what it shows)
    cases = [
        ("pqo1", pub, f"{pub}/ub-popup-only.html?tag=pq1-{name}", False, "a pop-up to the $popup address"),
        ("pqo2", pub, f"{pub}/ub-docpop.html?tag=pq2-{name}", False, "a pop-up to the $document,popup address"),
        ("pqo3", pub, f"{pub}/ub-popup-only.html?ok=1&tag=pq3-{name}", True,
         "control: a pop-up to the address the exception (@@...$popup) names"),
        ("pqo4", pub, f"{oth}/ub-popup-from.html?tag=pq4-{name}", False,
         "a pop-up from the site a $popup,domain= filter names"),
        ("pqo5", oth, f"{pub}/ub-popup-from.html?tag=pq5-{name}", True,
         "a pop-up to the site a $popup,domain= filter names, opened from another site"),
        ("pqo6", pub, f"{oth}/ub-popup-notfrom.html?tag=pq6-{name}", False,
         "a pop-up to the site a $popup,domain=~ filter excludes, opened from another site"),
        ("pqo7", oth, f"{pub}/ub-popup-notfrom.html?tag=pq7-{name}", True,
         "a pop-up from the site a $popup,domain=~ filter excludes"),
        ("pqo8", oth, f"{pub}/ub-popup-exc.html?tag=pq8-{name}", False,
         "a pop-up to the site a $popup,domain= exception names, opened from another site"),
        ("pqo9", pub, f"{oth}/ub-popup-exc.html?tag=pq9-{name}", True,
         "a pop-up from the site a $popup,domain= exception names"),
        # The same three from an opener whose own address carries the named
        # site's address in its query: WebKit's if-domain matches that as
        # the top page's site (Q6 round 2's probe), the top-page condition
        # doesn't.
        ("pqo5v", oth + VIA_PUBLIC, f"{pub}/ub-popup-from.html?tag=pq5v-{name}", True,
         "a pop-up to the site a $popup,domain= filter names, opened from another site whose address names it"),
        ("pqo6v", pub + VIA_OTHER, f"{oth}/ub-popup-notfrom.html?tag=pq6v-{name}", False,
         "a pop-up to the site a $popup,domain=~ filter excludes, opened from another site whose address names it"),
        ("pqo8v", oth + VIA_PUBLIC, f"{pub}/ub-popup-exc.html?tag=pq8v-{name}", False,
         "a pop-up to the site a $popup,domain= exception names, opened from another site whose address names it"),
    ]
    s = {}

    def asked(url):
        path = url.split(":8443", 1)[1]
        return [e for e in server_log() if e["path"] == path]

    def open_from(st, tag, origin, url):
        """Opens a /pair-page opener on `origin` tagged `tag` whose click
        opens `url`, clicks it, and waits for the page to report what
        window.open gave. Returns (the click's time, the report's handle),
        or None."""
        origin, via = (origin.split("#", 1) + [""])[:2]
        opener = pair_page_url(origin, tag, url) + via
        t = handled(st, "bar", {"type": "navigate", "input": opener})
        if not (t and wait_server(lambda p: p.startswith(f"/sub/ub-unlisted.png?tag={tag}&"), f"the opener {tag} to run",
                                  after=t["t"])):
            return None
        wid = window_id()
        if not wid:
            return None
        tc = time.time()
        xdo("mousemove", "--window", wid, "600", "400", "click", "1")
        rep = wait_server(lambda p: p.startswith(f"/report/pair-opened?tag={tag}&"), f"the opener {tag} to report",
                          after=tc)
        if not rep:
            return None
        handle = next((e["path"].rsplit("handle=", 1)[1] for e in server_log()
                       if e["path"].startswith(f"/report/pair-opened?tag={tag}&") and e["t"] >= tc), None)
        return tc, handle

    with RealListHosts() as real:
        def drive(st):
            s["installed"] = logged(lambda e: e["event"] == "blocklist-installed", "the block rules to be installed")
            if not s["installed"] or not bar_ready():
                return
            s["direct popup"] = page_load_outcome(st, f"{pub}/ub-popup-only.html?tag=pd1-{name}")
            s["direct docpop"] = page_load_outcome(st, f"{pub}/ub-docpop.html?tag=pd2-{name}")
            for tag, origin, url, opens, _ in cases:
                s[tag] = open_from(st, tag, origin, url)
                if not s[tag]:
                    return
                if opens:
                    path = url.split(":8443", 1)[1]
                    s[tag + " asked"] = wait_server(lambda p: p == path, f"the pop-up {tag}'s address to be asked for",
                                                    after=s[tag][0])
                    s[tag + " row"] = logged(lambda e: e["event"] == "entry-opened", f"the pop-up {tag}'s row",
                                             after=s[tag][0])
        log = steps_run(None, drive, data_dir=data, extra=hooks)
        opened = [(e["t"], e["detail"]["entry"]) for e in events(log) if e["event"] == "entry-opened"]
        check(f"{label}: the rules converted from the lists, with $popup and $document,popup filters, are installed",
              bool(s.get("installed")), s.get("installed"))
        check(f"{label}: a typed address only the $popup filter matches loads, and the server is asked for it",
              s.get("direct popup") == ("loaded", True), s.get("direct popup"))
        check(f"{label}: a typed address the $document,popup filter matches is blocked: the load fails, and the "
              "server is never asked for it", s.get("direct docpop") == ("failed", False), s.get("direct docpop"))
        for i, (tag, origin, url, opens, what) in enumerate(cases):
            got = s.get(tag)
            if opens:
                check(f"{label}: {what} opens: the server is asked for its address, and it gets a row",
                      bool(got) and bool(s.get(tag + " asked")) and bool(s.get(tag + " row")),
                      (got, s.get(tag + " asked"), s.get(tag + " row")))
            else:
                start = got and got[0]
                nxt = s.get(cases[i + 1][0]) if i + 1 < len(cases) else None
                end = nxt and nxt[0]
                rows = [x for x in opened if start and x[0] >= start and (end is None or x[0] < end)]
                check(f"{label}: {what} never opens: the click ran, the server is never asked for the address, and "
                      "no row opens before the next case's click",
                      bool(got) and bool(end or i + 1 == len(cases)) and asked(url) == [] and rows == [],
                      (got, asked(url), rows))
        no_real_requests(real, label)


def blocklist_load_new(st, url, tag):
    """Loads `url` (a /blocklist-page) in a new view: the bar's New makes a
    launcher, and the address typed there replaces it with a web page in
    its row, a view made now. Waits for the page to report that every
    request settled. Returns (the time of the navigate, the names that
    reached the server), or (time, None)."""
    new = handled(st, "bar", {"type": "new"})
    if not (new and logged(lambda e: e["event"] == "launcher-ready", "the launcher to be ready", after=new["t"])):
        return None, None
    return blocklist_load(st, url, tag)


def rounds_after(tag, t):
    """The first round (n) of the pair page tagged `tag` whose unlisted
    request reached the server after `t`, or None. A round is sent as one
    listed and one unlisted request, so a round after this one was sent
    after `t` (to event waits' resolution: the round under way at `t`
    can't be told)."""
    late = [n for at, n in pair_requests("unlisted", tag, after=t)]
    return min(late) if late else None


def listed_after_round(tag, k):
    """The listed requests (time, n) of the pair page tagged `tag` from a
    round after `k`."""
    return [(t, n) for t, n in pair_requests("listed", tag) if n > k]


def scenario_blocklists_orphan_popups():
    """D154 (the swap into living untrusted views), for pages opened from
    other pages whose opener has closed. On Linux a pop-up is governed by
    its root opener's rules (`wrapper/linux.md`), so the swap must reach
    the root opener's store while any page it governs lives.

    Run 1 (first set): with the lists held, a /pair-page opener (public.test)
    opens a pop-up of the same kind; the opener's row is closed and the
    pop-up runs on. Once the lists arrive and are installed, the pop-up is
    blocked from the round after the first to reach the server after
    blocklist-installed, and goes on running.

    Run 2 (newer set): with the lists in force, the same, then a newer set
    (adding SECOND_FILTER) is put in force: the pop-up's listed requests
    never get through, and its next load (its row selected, an address
    typed) is blocked by the newer filter.

    Run 3 (a pop-up of a pop-up): with the lists in force, the opener opens
    a pop-up, which opens another; the root opener's row is closed. A newer
    set put in force blocks both pop-ups' next loads by its new filter,
    and no listed request of either gets through."""
    reset_server_log()
    label = "blocklists orphan pop-ups"
    pub = PUBLIC_ORIGIN

    def click_open(st, tag, after_rows):
        """Clicks the page on screen and waits for the pop-up tagged `tag`
        to run and get a row; returns its page id, or None."""
        wid = window_id()
        if not wid:
            return None
        t = time.time()
        xdo("mousemove", "--window", wid, "600", "400", "click", "1")
        runs = wait_server(lambda p: p.startswith(f"/sub/ub-unlisted.png?tag={tag}&"), f"the pop-up {tag} to run",
                           after=t)
        opened = logged(lambda e: e["event"] == "entry-opened" and e["detail"]["entry"] not in after_rows,
                        f"the pop-up {tag}'s row", after=t)
        return runs and opened and opened["detail"]["entry"]

    def close(st, page):
        c = handled(st, "pane", {"type": "close", "page": page})
        return c and logged(is_event("entry-stopped", entry=page), f"{page} to be stopped", after=c["t"])

    with RealListHosts() as real:
        # Run 1: the first set, after the opener closed.
        name = f"oa-{time.time_ns()}"
        write_lists(name, hold=True)
        a = {}

        def drive1(st):
            try:
                if not (wait_lists_asked(name, what="the lists to be asked for (held)") and bar_ready()):
                    return
                t = handled(st, "bar", {"type": "navigate", "input": pair_page_url(pub, "oa", pair_page_url(pub, "oap"))})
                if not (t and wait_server(lambda p: p.startswith("/sub/ub-unlisted.png?tag=oa&"), "the opener to run",
                                          after=t["t"])):
                    return
                a["popup"] = click_open(st, "oap", {"e1"})
                a["before"] = pair_requests("listed", "oap")
                a["closed"] = a["popup"] and close(st, "e1")
                if not a["closed"]:
                    return
                t = release_lists(name)
                a["installed"] = logged(lambda e: e["event"] == "blocklist-installed", "the first set to be installed",
                                        after=t)
                if a["installed"]:
                    watch_on(a["installed"]["t"], 2.0)  # twenty of the pop-up's rounds
            finally:
                release_lists(name)
        steps_run(None, drive1, extra={"UB_TEST_LIST_BASE": list_base(name)})
        check(f"{label}: run 1 control: before the lists, the pop-up's listed requests reach the server; its opener "
              "was closed", bool(a.get("before")) and bool(a.get("closed")), (len(a.get("before") or []), a.get("closed")))
        k = rounds_after("oap", a["installed"]["t"]) if a.get("installed") else None
        late = k is not None and listed_after_round("oap", k)
        check(f"{label}: run 1: its opener closed, the pop-up is blocked from its next round once the first set is in "
              "force", isinstance(k, int) and late == [], (k, (late or [])[:5]))
        check(f"{label}: run 1: ... and runs on", isinstance(k, int) and bool(pair_requests("unlisted", "oap",
                                                                                         after=a["installed"]["t"] + 1.0)),
              k)

        # Run 2: a newer set, after the opener closed.
        name = f"ob-{time.time_ns()}"
        write_lists(name)
        b = {}

        def drive2(st):
            if not (installed_after(0) and bar_ready()):
                return
            t = handled(st, "bar", {"type": "navigate", "input": pair_page_url(pub, "ob", pair_page_url(pub, "obp"))})
            if not (t and wait_server(lambda p: p.startswith("/sub/ub-unlisted.png?tag=ob&"), "the opener to run",
                                      after=t["t"])):
                return
            b["popup"] = click_open(st, "obp", {"e1"})
            b["closed"] = b["popup"] and close(st, "e1")
            if not b["closed"]:
                return
            write_lists(name, easylist=EASYLIST + SECOND_FILTER)
            t = st.send("blocklists-fetch")
            b["installed"] = installed_after(t)
            if not b["installed"]:
                return
            watch_on(b["installed"]["t"], 1.5)  # fifteen of the pop-up's rounds
            _, b["next"] = blocklist_load(st, blocklist_page("public.test", "obn"), "obn")
        steps_run(None, drive2, extra={"UB_TEST_LIST_BASE": list_base(name)})
        check(f"{label}: run 2 control: the pop-up opened and its opener was closed, then a newer set was installed",
              bool(b.get("closed")) and bool(b.get("installed")), sorted(b))
        check(f"{label}: run 2: no listed request of the pop-up ever gets through",
              bool(b.get("installed")) and pair_requests("listed", "obp") == [], pair_requests("listed", "obp")[:5])
        check(f"{label}: run 2: ... and its next load is blocked by the newer set's filter",
              blocked_ok(b.get("next"), blocked=LISTED | {"second"}), b.get("next"))

        # Run 3: a pop-up of a pop-up, the root opener closed.
        name = f"oc-{time.time_ns()}"
        write_lists(name)
        c = {}

        def drive3(st):
            if not (installed_after(0) and bar_ready()):
                return
            inner = pair_page_url(pub, "ocq")
            t = handled(st, "bar", {"type": "navigate",
                                    "input": pair_page_url(pub, "oc", pair_page_url(pub, "ocp", inner))})
            if not (t and wait_server(lambda p: p.startswith("/sub/ub-unlisted.png?tag=oc&"), "the opener to run",
                                      after=t["t"])):
                return
            c["p1"] = click_open(st, "ocp", {"e1"})
            c["p2"] = c["p1"] and click_open(st, "ocq", {"e1", c["p1"]})
            c["closed"] = c["p2"] and close(st, "e1")
            if not c["closed"]:
                return
            write_lists(name, easylist=EASYLIST + SECOND_FILTER)
            t = st.send("blocklists-fetch")
            c["installed"] = installed_after(t)
            if not c["installed"]:
                return
            watch_on(c["installed"]["t"], 1.5)
            _, c["p2 next"] = blocklist_load(st, blocklist_page("public.test", "ocqn"), "ocqn")
            rows = [e["detail"] for e in events(CURRENT["log"]) if e["event"] == "pane"]
            row = next((r["id"] for r in (rows[-1].get("rows", []) if rows else [])
                        if (r.get("left") or {}).get("id") == c["p1"]), None)
            if row and handled(st, "pane", {"type": "select", "row": row}):
                _, c["p1 next"] = blocklist_load(st, blocklist_page("public.test", "ocpn"), "ocpn")
        steps_run(None, drive3, extra={"UB_TEST_LIST_BASE": list_base(name)})
        check(f"{label}: run 3 control: a pop-up opened a pop-up, the root opener was closed, and a newer set was "
              "installed", bool(c.get("closed")) and bool(c.get("installed")), sorted(c))
        check(f"{label}: run 3: no listed request of either pop-up ever gets through",
              bool(c.get("installed")) and pair_requests("listed", "ocp") == [] and pair_requests("listed", "ocq") == [],
              (pair_requests("listed", "ocp")[:3], pair_requests("listed", "ocq")[:3]))
        check(f"{label}: run 3: the pop-up of the pop-up's next load is blocked by the newer set's filter",
              blocked_ok(c.get("p2 next"), blocked=LISTED | {"second"}), c.get("p2 next"))
        check(f"{label}: run 3: ... and so is the first pop-up's", blocked_ok(c.get("p1 next"), blocked=LISTED | {"second"}),
              c.get("p1 next"))
        no_real_requests(real, label)


def scenario_blocklists_first_launch():
    """T10 (D103), and D154's one change inside a living view: pages load
    unblocked until the first lists are ready; then every living untrusted
    view is swapped onto the set in force, and each newer set after it,
    the new set added before the old is taken off, so blocking never lifts.

    The list server holds both lists' responses. While it does, the browser
    has asked for them (at launch, by itself) but installed nothing, and a
    page's listed requests reach the server (the guard still holds). In the
    same view, a /pair-page (public.test), which asks for a listed tracker
    and an unlisted image every 100 ms, opens on a click a pop-up of the
    same kind; both reach the server with their listed requests. Once the
    server answers, the rules are installed: from the round after the
    first one to reach the server after blocklist-installed (event waits
    can't tell the round under way), neither page's listed requests reach
    the server, and both go on running. A newer set (adding SECOND_FILTER)
    swapped in lifts nothing: no listed request gets through, then or after;
    and the next load of the pop-up's view (focused, its row shown at once;
    `w2`, a /blocklist-page typed there) is blocked by the newer set's
    filter too. Trusted views are left alone: flipped to
    trusted, a newer set put in force leaves the page on screen unblocked
    on its next load."""
    reset_server_log()
    label = "blocklists first launch"
    name = f"fl-{time.time_ns()}"
    write_lists(name, hold=True)
    s = {}

    with RealListHosts() as real:
        def drive(st):
            try:
                s["asked"] = wait_lists_asked(name, what="the browser to ask for both lists (held)")
                if not bar_ready():
                    return
                log = CURRENT.get("log")
                s["early"] = [e for e in events(log) if e["event"] == "blocklist-installed"]
                _, s["w1"] = blocklist_load(st, blocklist_page("public.test", "w1"), "w1")
                # The opener, in the same view, and its pop-up.
                t = handled(st, "bar", {"type": "navigate",
                                        "input": pair_page_url(PUBLIC_ORIGIN, "fo", pair_page_url(PUBLIC_ORIGIN, "fop"))})
                if not (t and wait_server(lambda p: p.startswith("/sub/ub-listed-tracker.json?tag=fo&"),
                                          "the opener's listed requests, before the lists", after=t["t"])):
                    return
                wid = window_id()
                if not wid:
                    return
                t = time.time()
                xdo("mousemove", "--window", wid, "600", "400", "click", "1")
                s["popup before"] = wait_server(lambda p: p.startswith("/sub/ub-listed-tracker.json?tag=fop&"),
                                                "the pop-up's listed requests, before the lists", after=t)
                if not s["popup before"]:
                    return
                s["during"] = [e for e in events(log) if e["event"] == "blocklist-installed"]
                t = release_lists(name)
                s["installed"] = logged(lambda e: e["event"] == "blocklist-installed",
                                        "the block rules to be installed once the lists arrive", after=t)
                if not s["installed"]:
                    return
                watch_on(s["installed"]["t"], 1.5)  # fifteen rounds of each page
                s["k"] = {tag: rounds_after(tag, s["installed"]["t"]) for tag in ("fo", "fop")}
                # A newer set, swapped into the same views.
                write_lists(name, easylist=EASYLIST + SECOND_FILTER)
                t = st.send("blocklists-fetch")
                s["installed 2"] = installed_after(t)
                if not s["installed 2"]:
                    return
                watch_on(s["installed 2"]["t"], 1.5)  # fifteen rounds of each page after the swap
                s["end"] = time.time()
                _, s["w2"] = blocklist_load(st, blocklist_page("public.test", "w2"), "w2")
                # Trusted views are left alone.
                f = flip(st, True)
                if not f:
                    return
                _, s["w4"] = blocklist_load(st, blocklist_page("public.test", "w4"), "w4")
                write_lists(name, easylist=EASYLIST + SECOND_FILTER + "/ub-third-listed.\n")
                t = st.send("blocklists-fetch")
                s["installed 3"] = installed_after(t)
                if s["installed 3"]:
                    _, s["w5"] = blocklist_load(st, blocklist_page("public.test", "w5"), "w5")
            finally:
                release_lists(name)
        steps_run(None, drive, extra={"UB_TEST_LIST_BASE": list_base(name)})
        check(f"{label}: at first launch the browser asks for both lists by itself", bool(s.get("asked")),
              list_requests(name))
        check(f"{label}: while the lists are held, nothing is installed",
              s.get("early") == [] and s.get("during") == [], (s.get("early"), s.get("during")))
        check(f"{label}: a page loaded before the lists are ready isn't blocked (the guard still holds)",
              unblocked_ok(s.get("w1")), s.get("w1"))
        check(f"{label}: control: before the lists, the opener and its pop-up reach the server with their listed "
              "requests", bool(s.get("popup before")), s.get("popup before"))
        check(f"{label}: once the lists arrive, the rules are installed", bool(s.get("installed")),
              s.get("installed"))
        k = s.get("k") or {}
        for tag, what in [("fo", "the opener, a view made before the first set"),
                          ("fop", "its pop-up, which follows the opener's rules on Linux")]:
            got = k.get(tag)
            late = got is not None and [(t, n) for t, n in pair_requests("listed", tag) if n > got]
            check(f"{label}: {what}: blocked from its next round once the set is in force, and through the swap "
                  "of a newer set: no listed request gets through", got is not None and late == [],
                  (got, (late or [])[:5]))
            runs = got is not None and pair_requests("unlisted", tag, after=(s.get("installed 2") or {}).get("t", 0))
            check(f"{label}: ... and it goes on running through both (its unlisted requests reach the server)",
                  bool(runs), len(runs or []))
        check(f"{label}: control: a newer set (adding a filter) is installed", bool(s.get("installed 2")),
              s.get("installed 2"))
        check(f"{label}: ... swapped into the living view: its next load is blocked by the newer set's filter too",
              blocked_ok(s.get("w2"), blocked=LISTED | {"second"}), s.get("w2"))
        check(f"{label}: trusted, a page isn't blocked", unblocked_ok(s.get("w4")), s.get("w4"))
        check(f"{label}: ... and a newer set put in force leaves the trusted view alone: its next load isn't "
              "blocked", bool(s.get("installed 3")) and unblocked_ok(s.get("w5")), (s.get("installed 3"), s.get("w5")))
        no_real_requests(real, label)


def scenario_blocklists_failures():
    """T10 (D120 B, D137): a compile that fails keeps what was in force,
    and never hands WebKit an empty set.

    Run 1, a first launch whose lists hold a line the helper crashes on
    (UB_TEST_HELPER_CRASH_ON): the helper aborts (SIGABRT) and is reaped,
    the browser keeps running, logs blocklist-kept (helper-crashed) and
    installs nothing; a page loads unblocked by the lists, and the
    local-network guard still holds (its rules weren't dropped or swapped
    for an empty set).

    Run 2, a first launch with good lists, then four more fetches
    (the blocklists-fetch step), each list set adding SECOND_FILTER:
    one with the crash line (helper-crashed), one with a line that makes
    WebKit refuse the set (UB_TEST_RULES_REFUSE_ON; refused), and one
    whose lists give no rules (empty). After each, a view made then (D154:
    a view takes its rules when it is made) is blocked by the first rules,
    and not by the second set's new filter. Last, a good second set is
    installed, and a view made then is blocked by its new filter too (the
    control that a fetch does swap rules in). After every compile its
    helper is reaped and gone, and no helper is left under the browser."""
    reset_server_log()
    label = "blocklists failures"
    with RealListHosts() as real:
        name = f"fc-{time.time_ns()}"
        write_lists(name, easylist=EASYLIST + f"/{CRASH_MARK}.\n")
        s = {}

        def drive1(st):
            s["asked"] = wait_lists_asked(name)
            s["kept"] = logged(is_event("blocklist-kept", reason="helper-crashed"), "the helper's crash to be reported")
            s["helpers"] = helpers_gone(CURRENT.get("log"))
            if bar_ready():
                _, s["c0"] = blocklist_load(st, blocklist_page("public.test", "c0"), "c0")
        ev = events(steps_run(None, drive1, extra={"UB_TEST_LIST_BASE": list_base(name), **LIST_HOOKS}))
        ended = [e["detail"] for e in ev if e["event"] == "blocklist-helper-ended"]
        check(f"{label}: at first launch, a helper that crashes is reported (blocklist-kept, helper-crashed)",
              bool(s.get("asked")) and bool(s.get("kept")), (s.get("asked"), s.get("kept")))
        check(f"{label}: ... it ended by SIGABRT, and was reaped and gone; the browser kept running",
              any(e["signal"] == signal.SIGABRT for e in ended) and helpers_ok(s.get("helpers", ([], None, None))),
              (ended, s.get("helpers")))
        check(f"{label}: ... nothing is installed", not any(e["event"] == "blocklist-installed" for e in ev),
              [e["detail"] for e in ev if e["event"] == "blocklist-installed"])
        check(f"{label}: ... pages load unblocked by the lists, and the local-network guard still holds",
              unblocked_ok(s.get("c0")), s.get("c0"))

        name = f"fs-{time.time_ns()}"
        write_lists(name)
        public = lambda tag: blocklist_page("public.test", tag)  # noqa: E731
        r = {}

        def fetch_again(st, key, easylist, easyprivacy, reason):
            """Serves new lists, sends blocklists-fetch, and waits for the
            outcome: blocklist-kept with `reason`, or (reason None)
            blocklist-installed. Then the page is loaded in a new view."""
            write_lists(name, easylist=easylist, easyprivacy=easyprivacy)
            t = st.send("blocklists-fetch")
            r[key + " asked"] = wait_lists_asked(name, after=t, what=f"the lists to be fetched again ({key})")
            if not r[key + " asked"]:
                return False
            want = (lambda e: e["event"] == "blocklist-installed") if reason is None else \
                is_event("blocklist-kept", reason=reason)
            r[key + " outcome"] = logged(want, f"the outcome of the {key} fetch", after=t)
            r[key + " helpers"] = helpers_gone(CURRENT.get("log"), after=t)
            _, r[key] = blocklist_load_new(st, public(key), key)
            return bool(r[key + " outcome"])

        def drive2(st):
            r["installed"] = logged(lambda e: e["event"] == "blocklist-installed", "the first rules to be installed")
            r["helpers"] = helpers_gone(CURRENT.get("log"))
            if not (r["installed"] and bar_ready()):
                return
            r["t0"] = time.time()
            _, r["f1"] = blocklist_load(st, public("f1"), "f1")
            fetch_again(st, "crash", EASYLIST + SECOND_FILTER + f"/{CRASH_MARK}.\n", EASYPRIVACY, "helper-crashed")
            fetch_again(st, "refused", EASYLIST + SECOND_FILTER + f"/{REFUSE_MARK}.\n", EASYPRIVACY, "refused")
            fetch_again(st, "empty", EMPTY_LIST, EMPTY_LIST, "empty")
            r["t1"] = time.time()
            fetch_again(st, "second", EASYLIST + SECOND_FILTER, EASYPRIVACY, None)
        ev = events(steps_run(None, drive2, extra={"UB_TEST_LIST_BASE": list_base(name), **LIST_HOOKS}))
        check(f"{label}: control: the first rules are installed and block (the second set's filter isn't in them)",
              bool(r.get("installed")) and blocked_ok(r.get("f1"), allowed=("unlisted", "excepted", "second")),
              (r.get("installed"), r.get("f1")))
        check(f"{label}: control: that compile's helper was reaped and is gone", helpers_ok(r.get("helpers", ([], None, None))),
              r.get("helpers"))
        crash_ended = [e["detail"] for e in ev if e["event"] == "blocklist-helper-ended"
                       and r.get("crash asked") and e["t"] >= r["crash asked"][0]["t"]]
        for key, why in [("crash", "the helper crashes on it"), ("refused", "WebKit refuses it"),
                         ("empty", "it gives no rules")]:
            check(f"{label}: a fetched set {why}: blocklist-kept ({r.get(key + ' outcome') and r[key + ' outcome']['detail']})",
                  bool(r.get(key + " outcome")), (r.get(key + " asked"), r.get(key + " outcome")))
            check(f"{label}: ... the previous rules stay in force, and the new set's filter isn't",
                  blocked_ok(r.get(key), allowed=("unlisted", "excepted", "second")), r.get(key))
            if key != "empty":
                check(f"{label}: ... its helper was reaped and is gone, and none is left under the browser",
                      helpers_ok(r.get(key + " helpers", ([], None, None))), r.get(key + " helpers"))
            else:
                h = r.get(key + " helpers", ([], None, None))
                check(f"{label}: ... any helper it started was reaped and is gone, and none is left",
                      h[1] is not None and all(v == "gone" for v in h[1].values()) and h[2] == [], h)
        check(f"{label}: the crashed helper ended by SIGABRT", any(e["signal"] == signal.SIGABRT for e in crash_ended),
              crash_ended)
        t0, t1 = r.get("t0"), r.get("t1")
        between = [e["detail"] for e in ev if e["event"] == "blocklist-installed" and t0 and t1 and t0 <= e["t"] < t1]
        check(f"{label}: none of the three failed sets was installed", t1 is not None and between == [], between)
        check(f"{label}: control: a good second set is installed, and blocks its new filter too",
              bool(r.get("second outcome")) and blocked_ok(r.get("second"), blocked=LISTED | {"second"}),
              (r.get("second outcome"), r.get("second")))
        check(f"{label}: ... its helper was reaped and is gone", helpers_ok(r.get("second helpers", ([], None, None))),
              r.get("second helpers"))
        no_real_requests(real, label)


def scenario_blocklists_real_host():
    """T10: where the lists come from without the hook. A test-hooks build
    without UB_TEST_LIST_BASE asks the real host, easylist.to, over HTTPS
    at first launch (caught inside the run: the control that the catcher
    every T10 scenario runs would see such a request). The plain binary,
    given UB_TEST_LIST_BASE, ignores it (it has no hooks): it too asks
    easylist.to, and nothing of the test server's lists."""
    reset_server_log()
    label = "blocklists real host"
    name = f"rh-{time.time_ns()}"
    write_lists(name)
    with RealListHosts() as real:
        seen = {}

        def drive(st):
            seen["hooks"] = wait_until(lambda: [c for c in real.connections() if c["name"] == "easylist.to"],
                                       "the test-hooks build to ask easylist.to", files=[REAL_LOG],
                                       alive=CURRENT.get("proc"))
        steps_run(None, drive, extra={"UB_TEST_LIST_BASE": None})
        c = seen.get("hooks") or []
        check(f"{label}: without UB_TEST_LIST_BASE, a test-hooks build asks easylist.to over HTTPS at first launch",
              any(x["port"] == 443 for x in c), real.connections())
        t = time.time()
        if not PLAIN_BIN.exists():
            check(f"{label}: the plain binary was built", False)
            return
        proc, _ = launch({"UB_TEST_LIST_BASE": list_base(name)}, binary=PLAIN_BIN)
        try:
            plain = wait_until(lambda: [c for c in real.connections(t) if c["name"] == "easylist.to"],
                               "the plain binary to ask easylist.to", files=[REAL_LOG], alive=proc)
        finally:
            stop(proc)
        check(f"{label}: the plain binary ignores UB_TEST_LIST_BASE and asks easylist.to over HTTPS",
              bool(plain) and any(x["port"] == 443 for x in plain) and list_requests(name, t) == [],
              (real.connections(t), list_requests(name, t)))


# ------------------------------- M4, T10, review round 1: the block lists
#
# Written before the fixes (the Agent's review of T10, round 1). What the
# browser is to do, beyond "M4, T10: the block lists" above:
#
#   UB_TEST_HELPER_HANG_ON  text (test-hooks only): the compile helper,
#            when the lists it is given contain this text, never ends by
#            itself (it stands in for a compile that hangs).
#   One round at a time (D153): a trigger (launch, a wake, a
#            page load, or the blocklists-fetch step) that comes while a
#            round is under way, downloading or compiling, asks nothing and
#            ends nothing, and that round's result then takes over. A
#            helper that hangs keeps the last good set in force until the
#            browser quits. Quitting kills and reaps a helper still
#            running: no process is left.
#   Each list's body is capped (32 MiB); a larger one is a failed download
#            (blocklist-kept {reason: "download-failed"}), and the rules in
#            force stay. A redirect from HTTPS to plain HTTP is refused the
#            same way, and the HTTP copy is never asked for.
#   At a relaunch, the kept set is loaded from the store whatever its
#            record's count says (M5 T6, MN-P3 B): WebKit compiled it, and
#            WebKit's load is the answer.
#   The downloaded list files are deleted once their compile is done.

HANG_MARK = "ubhelperhangmark"
HANG_HOOKS = {**LIST_HOOKS, "UB_TEST_HELPER_HANG_ON": HANG_MARK}


def installed_after(t):
    return logged(lambda e: e["event"] == "blocklist-installed", "a rule set to be installed", after=t)


def scenario_blocklists_hang():
    """T10 review 1, item 1, and D153: one round at a time.

    Part A, a round downloading: with the lists' clock five days on (both
    due), changed lists (SECOND_FILTER) are served held, and the
    blocklists-fetch step asks for them; while they are held,
    a second blocklists-fetch, a wake and a page load ask nothing more (each
    list is asked once), and the page is blocked by the old rules; once
    released, that round's set is installed and the next load blocks its
    new filter.

    Part B, a round compiling that never ends (UB_TEST_HELPER_HANG_ON):
    with the lists' clock five days on, the round asks about both lists;
    EasyPrivacy's 304 restarts its expiry, and EasyList, changed, compiles
    and stays due until its set is in force. While it compiles, a
    blocklists-fetch, a wake and a page load each ask nothing and end
    nothing: no request, no blocklist-kept, the helper still
    running, and the rules in force (part A's) still block. Quitting with
    the hung helper leaves no process."""
    reset_server_log()
    label = "blocklists hang"
    name = f"bh-{time.time_ns()}"
    write_lists(name)
    public = lambda tag: blocklist_page("public.test", tag)  # noqa: E731
    r = {}
    with RealListHosts() as real:
        def drive(st):
            try:
                r["installed"] = installed_after(0)
                if not (r["installed"] and bar_ready()):
                    return
                # Part A: a round downloading.
                write_lists(name, easylist=EASYLIST + SECOND_FILTER, hold=True)
                st.send("lists-clock", 5 * DAY)  # both lists due, so the triggers below would ask
                r["ta"] = st.send("blocklists-fetch")
                r["asked a"] = wait_lists_asked(name, after=r["ta"], what="the held lists to be asked for")
                if not r["asked a"]:
                    return
                st.send("blocklists-fetch")
                tw = st.send("wake")
                lifecycle_ran("wake", PROBE, after=tw)
                r["wake a"] = logged(is_event("blocklist-update", trigger="wake"), "the lists' check to run for the "
                                     "wake while downloading", after=tw)
                _, r["page a"] = blocklist_load(st, public("ha"), "ha")
                watch_on(time.time(), 2.0)  # a second request any of them might make
                r["held installs"] = no_install_between(events(CURRENT.get("log")), r["ta"], None)
                r["tr"] = release_lists(name)
                r["installed a"] = installed_after(r["tr"])
                if not r["installed a"]:
                    return
                _, r["page a2"] = blocklist_load(st, public("ha2"), "ha2")
                # Part B: a round compiling that never ends.
                write_lists(name, easylist=EASYLIST + SECOND_FILTER + f"/{HANG_MARK}.\n")
                st.send("lists-clock", 5 * DAY)
                r["tb"] = st.send("blocklists-fetch")
                r["hung"] = logged(lambda e: e["event"] == "blocklist-helper", "the hanging helper to start",
                                   after=r["tb"])
                if not r["hung"]:
                    return
                hung = r["hung"]["detail"]["pid"]
                r["t during"] = time.time()
                st.send("blocklists-fetch")
                tw2 = st.send("wake")
                lifecycle_ran("wake", PROBE, after=tw2)
                r["wake b"] = logged(is_event("blocklist-update", trigger="wake"), "the lists' check to run for the "
                                     "wake while compiling", after=tw2)
                _, r["page b"] = blocklist_load(st, public("hb"), "hb")
                watch_on(time.time(), 2.0)  # a request, or the helper's end, any of them might cause
                r["hung running"] = helper_state(hung)
            finally:
                release_lists(name)
        ev = events(steps_run(None, drive, extra={"UB_TEST_LIST_BASE": list_base(name), "UB_TEST_LIFECYCLE": PROBE,
                                                  **HANG_HOOKS}))
        check(f"{label}: control: the first rules are installed", bool(r.get("installed")), r.get("installed"))
        req_a = list_requests(name, r["ta"]) if r.get("ta") else []
        req_a = [e for e in req_a if not r.get("tb") or e["t"] < r["tb"]]
        check(f"{label}: while a round downloads, another fetch, a wake and a page load ask nothing more: each list "
              "is asked once", sorted(e["path"].split("?")[0].rsplit("/", 1)[1] for e in req_a) == LIST_FILES,
              [e["path"] for e in req_a])
        wa = r.get("wake a") and r["wake a"]["detail"]
        check(f"{label}: ... the wake's check is logged as asking nothing", bool(wa) and wa.get("asked") == [], wa)
        check(f"{label}: ... nothing is installed while it downloads, and the page is blocked by the old rules",
              r.get("held installs") is not None
              and not [x for x in r["held installs"] if x[0] == "blocklist-installed"]
              and blocked_ok(r.get("page a"), allowed=("unlisted", "excepted", "second")),
              (r.get("held installs"), r.get("page a")))
        check(f"{label}: ... then that round's set is installed, and blocks its new filter",
              bool(r.get("installed a")) and blocked_ok(r.get("page a2"), blocked=LISTED | {"second"}),
              (r.get("installed a"), r.get("page a2")))
        hung = r.get("hung")
        check(f"{label}: control: a hanging helper started", bool(hung), hung)
        during = list_requests(name, r["t during"]) if r.get("t during") else None
        check(f"{label}: while it compiles, with EasyList due, another fetch, a wake and a page load ask nothing",
              during == [], during and [e["path"] for e in during])
        wb = r.get("wake b") and r["wake b"]["detail"]
        check(f"{label}: ... the wake's check is logged with EasyList due (its change not yet in force; EasyPrivacy's "
              "304 restarted its expiry) and nothing asked",
              bool(wb) and wb.get("due") == ["easylist.txt"] and wb.get("asked") == [], wb)
        t_exit = next((e["t"] for e in ev if e["event"] == "exit"), None)
        ended = [(e["event"], e["detail"]) for e in ev if e["event"] in ("blocklist-kept", "blocklist-helper-ended")
                 and r.get("t during") and e["t"] >= r["t during"] and (t_exit is None or e["t"] < t_exit)]
        check(f"{label}: ... and end nothing: no blocklist-kept and no helper ended before the quit, the helper "
              "still running", r.get("hung running") == "running" and t_exit is not None and ended == [],
              (r.get("hung running"), ended))
        check(f"{label}: ... the rules in force still block", blocked_ok(r.get("page b"), blocked=LISTED | {"second"}),
              r.get("page b"))
        check(f"{label}: quitting with a hung helper leaves no process (it was running before the quit)",
              bool(hung) and r.get("hung running") == "running" and helper_state(hung["detail"]["pid"]) == "gone",
              (hung, r.get("hung running"), hung and helper_state(hung["detail"]["pid"])))
        no_real_requests(real, label)


def scenario_blocklists_limits():
    """T10 review 1, items 2, 3, 5 and 6: an oversized list and a redirect
    from HTTPS to HTTP are failed downloads that keep the rules in force;
    the downloaded files are deleted after a compile. M5 T6 (MN-P3, ruled
    B: follow the engine): at a relaunch the kept set is loaded from the
    store whatever its record's count says, here a count over WebKit's
    150,000; whether the set loads is WebKit's answer, not the record's."""
    reset_server_log()
    label = "blocklists limits"
    name = f"bl-lim-{time.time_ns()}"
    write_lists(name)
    data = WORK / f"blocklists-limits-{time.time_ns()}"
    r = {}
    with RealListHosts() as real:
        def drive(st):
            r["installed"] = installed_after(0)
            if not (r["installed"] and bar_ready()):
                return
            r["files"] = sorted(p.name for p in (data / "block-lists").glob("*.txt"))
            big = EASYLIST + SECOND_FILTER + ("! padding to make the list too large\n" * (33 * 1024 * 1024 // 37 + 1))
            write_lists(name, easylist=big)
            t = st.send("blocklists-fetch")
            r["big"] = logged(is_event("blocklist-kept", reason="download-failed"), "the oversized list to fail",
                              after=t)
            r["big installed"] = [e for e in events(CURRENT.get("log")) if e["event"] == "blocklist-installed"
                                  and e["t"] >= t]
            _, r["page"] = blocklist_load(st, blocklist_page("public.test", "l1"), "l1")
        steps_run(None, drive, data_dir=data, extra={"UB_TEST_LIST_BASE": list_base(name)})
        check(f"{label}: control: the first rules are installed", bool(r.get("installed")), r.get("installed"))
        check(f"{label}: the downloaded list files are deleted once their compile is done", r.get("files") == [],
              r.get("files"))
        check(f"{label}: a list over the size cap is a failed download (blocklist-kept, download-failed), and "
              "nothing is installed", bool(r.get("big")) and r.get("big installed") == [],
              (r.get("big"), r.get("big installed")))
        check(f"{label}: ... the rules in force stay, and the oversized set's new filter isn't in force",
              blocked_ok(r.get("page"), allowed=("unlisted", "excepted", "second")), r.get("page"))

        # A relaunch on the same folder, whose kept set's record gives a
        # count over WebKit's cap (MN-P3, B): the set is loaded from the
        # store all the same, since WebKit compiled it and WebKit's load is
        # the answer. Any new download is held, so it can't be what blocks
        # the first page. This check fails if a launch judges the set by its
        # record's count (master before M5 T6: nothing installed at launch,
        # the first page unblocked).
        kept = data / "block-lists" / "installed.toml"
        text = kept.read_text() if kept.exists() else ""
        kept.write_text(re.sub(r"rules\s*=\s*\d+", "rules = 150001", text))
        write_lists(name, hold=True)
        q = {}

        def drive2(st):
            try:
                q["r1"] = settled_page("c1")
                q["installed"] = [e for e in events(CURRENT.get("log")) if e["event"] == "blocklist-installed"]
            finally:
                release_lists(name)
        steps_run(blocklist_page("public.test", "c1"), drive2, data_dir=data,
                  extra={"UB_TEST_LIST_BASE": list_base(name)})
        check(f"{label}: control: the kept set's record was found and changed", "rules = 150001" in kept.read_text()
              if kept.exists() else False, text)
        check(f"{label}: at a relaunch, a kept set whose record gives over WebKit's 150,000 rules is loaded from the "
              "store all the same (WebKit decides, MN-P3): it is installed at launch, with its record's count",
              [e["detail"].get("rules") for e in q.get("installed") or []][:1] == [150001], q.get("installed"))
        check(f"{label}: ... and the first page (loaded at start, any new download held) is blocked by it",
              blocked_ok(q.get("r1"), allowed=("unlisted", "excepted", "second")), q.get("r1"))

        # A first launch whose lists redirect from HTTPS to plain HTTP.
        name2 = f"bl-redir-{time.time_ns()}"
        write_lists(name2)
        s = {}

        def drive3(st):
            s["kept"] = logged(is_event("blocklist-kept", reason="download-failed"),
                               "the redirect to HTTP to be refused")
        ev = events(steps_run(None, drive3,
                              extra={"UB_TEST_LIST_BASE": f"https://other.test:8443/lists-redirect/{name2}/"}))
        plain = [e for e in list_requests(name2) if e["port"] == 8080]
        check(f"{label}: a redirect from HTTPS to plain HTTP is refused (blocklist-kept, download-failed), "
              "and nothing is installed",
              bool(s.get("kept")) and not any(e["event"] == "blocklist-installed" for e in ev), s.get("kept"))
        check(f"{label}: ... the HTTP copy is never asked for", plain == [], plain)
        no_real_requests(real, label)


# ------------------------------------------- M4, T11: updating the lists (D103)
#
# Written before the code (M4 T11; D103, D108, D115, D120 B, D137, D145,
# D149). What these scenarios expect of the browser, which the code writer
# builds to, beyond "M4, T10: the block lists" and "M4, T8: lifecycle
# triggers" above:
#
# The lists register one check with T8's lifecycle triggers, before launch
# is announced, so launch runs it (registering doesn't, D115). Each time it
# runs (at launch, and at each wake), each list whose expiry has passed is
# checked: a list's expiry is the time of its last successful check (a
# download, or a "not changed" answer) plus the period its own header
# names ("! Expires: 4 days (update frequency)" in EasyList today), read
# from that list's text, not assumed. A list never downloaded (a first
# launch) is due. A check is a conditional GET: it sends back the
# validators the server gave with that list's last download, If-None-Match
# with its ETag and If-Modified-Since with its Last-Modified, each one the
# server gave. 304 Not Modified downloads nothing and recompiles nothing,
# and restarts the list's expiry. 200 is a changed list: the rules are
# compiled again (in the helper, D137) from it and the other list's last
# good text, and swapped in only once WebKit has accepted them (D120 B):
# until then the rules in force stay, so no page load is ever unblocked
# by the swap. A failed check (an error status, a failed connection)
# keeps the rules in force and doesn't restart the expiry, so the next
# trigger checks again. The validators and the times of the last checks
# outlive a relaunch. Before expiry, no request at all; and time passing
# is not a trigger (no timer, D57). A page load is a trigger too (D150):
# each page load runs the same check as launch and waking, so a list whose
# expiry has passed, or whose last check failed (its expiry not
# restarted), or that states no expiry, is asked about at it. A list
# with no readable expiry is asked about at every trigger.
#
# Hooks (test-hooks builds only; tests/test_hooks.rs lists the env name):
#   UB_TEST_LISTS_CLOCK  a number of seconds added, from launch, to the
#            wall clock the lists' expiry is judged by (the lists' clock).
#            Only the lists read it: the test log's times and the shield's
#            clock (the `clock` step, ui::Clock::step) are untouched. Unset:
#            0. A relaunch with it set stands in for a relaunch that many
#            seconds later. (The steady clock T9's `clock` step moves can't
#            be used: it doesn't span a relaunch, and the expiry must.)
#   step "lists-clock" (message: a number of seconds)  moves the lists'
#            clock on by that many seconds, from where it is (steps add
#            up). It is not a trigger: nothing is checked until the next
#            launch, wake or page load.
# The lists' clock is the time both of recording a check and of judging
# an expiry, so a run's moves apply to both.
#
# Test-log events (new):
#   blocklist-update {trigger, due, asked}  the lists' check ran:
#            `trigger` "launch" or "wake" (as T8's `lifecycle` events name
#            them), or "page-load"; `due` the list files ("easylist.txt",
#            "easyprivacy.txt"), sorted, that were due (expiry passed, no
#            readable expiry, or never downloaded); `asked` those it then
#            asked the server about: `due`, or [] when a round already
#            under way meant nothing was asked. With nothing due, nothing
#            is asked. Logged every time the check runs.
#   blocklist-unchanged {list}  the server answered `list`'s check with
#            304 Not Modified: nothing downloaded, nothing compiled for it.
# Used as T10 defined them: blocklist-installed (a new set in force),
# blocklist-helper (a compile started), blocklist-kept {reason} (a set not
# put in force; a failed check is "download-failed", as a failed download
# is in T10).
#
# The test server (tests/support/server.py, "M4 T11") gives each list an
# ETag and a Last-Modified, answers 304 to a request that names them,
# logs each request's "inm" and "ims", and fails on request (<name>.status:
# a code, or "drop"). Its answers are in lists/<set>/answers.log.
#
# Each scenario registers a test check too (UB_TEST_LIFECYCLE=probe), so a
# wake is known to have been announced (T8's `lifecycle` event) before
# "nothing was asked" is judged.

DAY = 86400
PROBE = "probe"
EASYPRIVACY_2D = EASYPRIVACY.replace("Expires: 4 days", "Expires: 2 days")


def write_list(name, file, text, hold=False):
    """Writes one list of set `name`, leaving the other (and its mtime, so
    its Last-Modified) as it is; with `hold`, its response is held until
    release_lists."""
    d = LISTS_DIR / name
    d.mkdir(parents=True, exist_ok=True)
    (d / file).write_text(text)
    if hold:
        (d / (file + ".hold")).write_text("")


def list_flag(name, file, flag, value=None):
    """Sets (value a string) or removes (None) the server's flag file
    <file>.<flag> for a list: "status" ("500", "drop") or "noetag" ("")."""
    f = LISTS_DIR / name / f"{file}.{flag}"
    if value is None:
        with contextlib.suppress(FileNotFoundError):
            f.unlink()
    else:
        f.write_text(value)


def list_answers(name, after=0.0):
    """The answers the server gave for set `name`'s lists, at or after
    `after` (answers.log)."""
    f = LISTS_DIR / name / "answers.log"
    lines = f.read_text().split("\n")[:-1] if f.exists() else []
    return [a for a in (json.loads(l) for l in lines if l.strip()) if a["t"] >= after]


def by_list(entries, key):
    """{list file: [entries]} from server log entries (key "path") or
    answers (key "name")."""
    out = {}
    for e in entries:
        out.setdefault(e[key].split("?")[0].rsplit("/", 1)[-1], []).append(e)
    return out


def asked_between(name, a, b=None):
    """The list files of set `name` asked for at or after `a` and before
    `b`, one entry per request, sorted."""
    return sorted(e["path"].split("?")[0].rsplit("/", 1)[1] for e in list_requests(name, a)
                  if b is None or e["t"] < b)


def validators_sent(requests, first):
    """Whether each request sent back the validators of the list's first
    answer (`first`, {list: answer}): If-None-Match its ETag and
    If-Modified-Since its Last-Modified, each one the server gave (and
    none it didn't)."""
    if not requests:
        return False
    for e in requests:
        a = first.get(e["path"].split("?")[0].rsplit("/", 1)[1])
        if not a or e.get("inm") != a["etag"] or e.get("ims") != a["last_modified"]:
            return False
    return True


def first_answers(name):
    """{list: the first answer the server gave for it} (the first launch's
    downloads)."""
    return {f: a[0] for f, a in by_list(list_answers(name), "name").items()}


class ListDrive:
    """A run's wakes and the lists' check that each should run. Once one
    blocklist-update goes unlogged the rest are not waited for (each would
    only fail again after WAIT s)."""

    def __init__(self, st):
        self.st = st
        self.seen = None

    def update(self, trigger, after, what):
        """Waits for the lists' check to log its run for `trigger` (at or
        after `after`); returns the event's detail, or None."""
        if self.seen is False:
            return None
        e = logged(is_event("blocklist-update", trigger=trigger), f"the lists' check to run for {trigger} ({what})",
                   after=after)
        self.seen = bool(e)
        return e["detail"] if e else None

    def wake(self, what):
        """Sends a wake; waits for T8's test check to run for it (the wake
        was announced) and for the lists' check's run. Returns (the time of
        the wake, the lists' check's detail or None)."""
        t = self.st.send("wake")
        lifecycle_ran("wake", PROBE, after=t)
        return t, self.update("wake", t, what)


def no_install_between(ev, a, b):
    """The blocklist-helper and blocklist-installed events in [a, b)."""
    return [(e["event"], e["detail"]) for e in ev if e["event"] in ("blocklist-helper", "blocklist-installed")
            and a is not None and e["t"] >= a and (b is None or e["t"] < b)]


def scenario_list_updates():
    """T11 (D103, D108, D120 B): a first launch downloads each list once,
    unconditionally (D115: registering adds no second round), and the
    lists' check runs for launch. Then, on one run, the lists' clock moved
    by the lists-clock step:

    1. A wake before expiry asks nothing (due []).
    2. Three days on (EasyList and EasyPrivacy each say 4 days), still nothing.
    3. Five days on, with no trigger: nothing (time is not a trigger).
    4. A wake then: one conditional request per list, sending back the
       ETag and Last-Modified of its download; the server answers 304
       to both: blocklist-unchanged for each, no helper, nothing
       installed, and the rules in force still block.
    5. A wake just after: nothing asked (the 304 restarted the expiry;
       open question Q2).
    6. Five more days, EasyList changed (SECOND_FILTER) and its answer
       held: a wake checks both, EasyPrivacy 304; while EasyList downloads,
       a page is blocked by the old rules (the new filter isn't in force
       yet); once released, the new set is installed, and the next load
       blocks the new entry and still EasyPrivacy's tracker (its 304'd
       text was kept). Its helper was reaped."""
    reset_server_log()
    label = "list updates"
    name = f"lu-{time.time_ns()}"
    write_lists(name)
    public = lambda tag: blocklist_page("public.test", tag)  # noqa: E731
    r = {}
    with RealListHosts() as real:
        def drive(st):
            d = ListDrive(st)
            try:
                r["asked"] = wait_lists_asked(name)
                r["installed"] = installed_after(0)
                r["launch"] = d.update("launch", 0, "first launch")
                if not (r["installed"] and bar_ready()):
                    return
                r["first"] = first_answers(name)
                r["t1"], r["u1"] = d.wake("before expiry")
                watch_on(r["t1"], 2.0)  # a request the wake might make
                st.send("lists-clock", 3 * DAY)
                r["t2"], r["u2"] = d.wake("three days on")
                watch_on(r["t2"], 2.0)  # a request the wake might make
                r["t3"] = st.send("lists-clock", 2 * DAY)
                watch_on(r["t3"], 3.0)  # past expiry, nothing happens by itself
                r["t4"], r["u4"] = d.wake("five days on")
                r["asked4"] = wait_lists_asked(name, after=r["t4"], what="the lists to be checked past expiry")
                if not r["asked4"]:
                    return
                r["unchanged4"] = [logged(is_event("blocklist-unchanged", list=f), f"{f} found unchanged", after=r["t4"])
                                   for f in LIST_FILES]
                watch_on(time.time(), 2.0)  # a helper or an install that might follow the 304s
                _, r["p4"] = blocklist_load(st, public("p4"), "p4")
                r["t5"], r["u5"] = d.wake("just after the 304s")
                watch_on(r["t5"], 2.0)  # a request the wake might make
                write_list(name, "easylist.txt", EASYLIST + SECOND_FILTER, hold=True)
                st.send("lists-clock", 5 * DAY)
                r["t6"], r["u6"] = d.wake("ten days on, EasyList changed")
                r["asked6"] = wait_lists_asked(name, after=r["t6"], what="the lists to be checked again")
                if not r["asked6"]:
                    return
                r["privacy6"] = logged(is_event("blocklist-unchanged", list="easyprivacy.txt"),
                                       "EasyPrivacy found unchanged", after=r["t6"])
                _, r["p6 held"] = blocklist_load(st, public("p6a"), "p6a")
                r["held installs"] = no_install_between(events(CURRENT.get("log")), r["t6"], None)
                tr = release_lists(name)
                r["installed6"] = installed_after(tr)
                if r["installed6"]:
                    _, r["p6"] = blocklist_load(st, public("p6b"), "p6b")
                r["helpers6"] = helpers_gone(CURRENT.get("log"), after=r["t6"])
            finally:
                release_lists(name)
        ev = events(steps_run(None, drive, extra={"UB_TEST_LIST_BASE": list_base(name), "UB_TEST_LIFECYCLE": PROBE}))
        launch_asked = asked_between(name, 0, r.get("t1"))
        check(f"{label}: control: at first launch the lists are downloaded and installed", bool(r.get("installed")),
              r.get("installed"))
        check(f"{label}: at first launch each list is asked for once (D115: registering is not a second round)",
              r.get("t1") is not None and launch_asked == LIST_FILES, launch_asked)
        check(f"{label}: ... unconditionally (nothing to send back yet)",
              all(e.get("inm") is None and e.get("ims") is None for e in list_requests(name, 0)
                  if r.get("t1") and e["t"] < r["t1"]), list_requests(name))
        check(f"{label}: control: the server gave each list an ETag and a Last-Modified",
              sorted(r.get("first") or {}) == LIST_FILES and all(a["etag"] and a["last_modified"]
                                                                 for a in r["first"].values()), r.get("first"))
        check(f"{label}: the lists' check runs at launch, with both lists due (never downloaded)",
              bool(r.get("launch")) and r["launch"]["due"] == LIST_FILES, r.get("launch"))
        for key, a, b, what in [("u1", "t1", "t2", "a wake before expiry"),
                                ("u2", "t2", "t3", "a wake three days on (lists say 4 days)")]:
            got = asked_between(name, r[a], r[b]) if r.get(a) and r.get(b) else None
            check(f"{label}: {what}: the lists' check runs, with nothing due", bool(r.get(key)) and r[key]["due"] == [],
                  r.get(key))
            check(f"{label}: {what}: no request at all", got == [], got)
        quiet = asked_between(name, r["t3"], r["t4"]) if r.get("t3") and r.get("t4") else None
        check(f"{label}: past expiry, with no launch or wake, nothing is asked (no timer)", quiet == [], quiet)
        check(f"{label}: a wake past expiry: the lists' check runs with both due",
              bool(r.get("u4")) and r["u4"]["due"] == LIST_FILES, r.get("u4"))
        req4 = list_requests(name, r["t4"]) if r.get("t4") else []
        req4 = [e for e in req4 if not r.get("t5") or e["t"] < r["t5"]]
        check(f"{label}: ... it asks once per list", sorted(e["path"].split("?")[0].rsplit("/", 1)[1] for e in req4)
              == LIST_FILES, [e["path"] for e in req4])
        check(f"{label}: ... each request conditional: If-None-Match its ETag, If-Modified-Since its Last-Modified",
              validators_sent(req4, r.get("first") or {}), ([(e["path"], e.get("inm"), e.get("ims")) for e in req4],
                                                            r.get("first")))
        ans4 = [a["status"] for a in list_answers(name, r["t4"])] if r.get("t4") else []
        check(f"{label}: control: the server answered both 304", ans4[:2] == [304, 304], ans4)
        check(f"{label}: ... 304 is logged as unchanged for each list (blocklist-unchanged)",
              bool(r.get("unchanged4")) and all(r["unchanged4"]), r.get("unchanged4"))
        nothing = no_install_between(ev, r.get("t4"), r.get("t5"))
        check(f"{label}: ... nothing downloaded is compiled: no helper, nothing installed",
              r.get("t5") is not None and nothing == [], nothing)
        check(f"{label}: ... the rules in force still block", blocked_ok(r.get("p4"), allowed=("unlisted", "excepted",
                                                                                               "second")), r.get("p4"))
        got5 = asked_between(name, r["t5"], r["t6"]) if r.get("t5") and r.get("t6") else None
        check(f"{label}: a wake just after the 304s asks nothing: the check restarted the expiry (Q2)",
              bool(r.get("u5")) and r["u5"]["due"] == [] and got5 == [], (r.get("u5"), got5))
        req6 = list_requests(name, r["t6"]) if r.get("t6") else []
        check(f"{label}: five days later, a wake checks both lists again, once each, conditionally",
              sorted(e["path"].split("?")[0].rsplit("/", 1)[1] for e in req6) == LIST_FILES
              and validators_sent(req6, r.get("first") or {}), [(e["path"], e.get("inm"), e.get("ims")) for e in req6])
        check(f"{label}: ... EasyPrivacy, not changed, is logged unchanged", bool(r.get("privacy6")), r.get("privacy6"))
        check(f"{label}: while changed EasyList downloads, nothing is installed, and a page is blocked by the old "
              "rules (the new entry not yet)",
              r.get("held installs") is not None and not [x for x in r["held installs"] if x[0] == "blocklist-installed"]
              and blocked_ok(r.get("p6 held"), allowed=("unlisted", "excepted", "second")),
              (r.get("held installs"), r.get("p6 held")))
        check(f"{label}: once it arrives, the new set is installed, and the next load blocks its new entry, and "
              "still EasyPrivacy's tracker (its unchanged text kept)",
              bool(r.get("installed6")) and blocked_ok(r.get("p6"), blocked=LISTED | {"second"}),
              (r.get("installed6"), r.get("p6")))
        kept6 = [e["detail"] for e in ev if e["event"] == "blocklist-kept" and r.get("t6") and e["t"] >= r["t6"]]
        check(f"{label}: ... no set was refused or lost on the way (no blocklist-kept)", r.get("t6") is not None
              and kept6 == [], kept6)
        check(f"{label}: ... its compile ran in a helper, reaped and gone", helpers_ok(r.get("helpers6", ([], None, None))),
              r.get("helpers6"))
        no_real_requests(real, label)


def scenario_list_updates_failures():
    """T11 (D103, D120 B): a failed check keeps the rules in force and is
    tried again at the next trigger. Past expiry (five days on), with the
    server answering 500 for both lists: a wake checks them, the failure
    is logged (blocklist-kept, download-failed), nothing is installed, and
    a page is still blocked by the old rules. The next wake, with the
    clock not moved, checks again (the failure didn't restart the expiry),
    still conditionally. With the connection dropped instead (no answer),
    the same. Then with the server well again and EasyList changed, the
    next wake installs the new set, which blocks its new entry."""
    reset_server_log()
    label = "list updates failures"
    name = f"lf-{time.time_ns()}"
    write_lists(name)
    public = lambda tag: blocklist_page("public.test", tag)  # noqa: E731
    r = {}
    with RealListHosts() as real:
        def drive(st):
            d = ListDrive(st)
            r["installed"] = installed_after(0)
            if not (r["installed"] and bar_ready()):
                return
            r["first"] = first_answers(name)
            write_list(name, "easylist.txt", EASYLIST + SECOND_FILTER)  # changed, but not served while failing
            st.send("lists-clock", 5 * DAY)
            for key, status in [("f1", "500"), ("f2", "500"), ("f3", "drop")]:
                for f in LIST_FILES:
                    list_flag(name, f, "status", status)
                t, r[key + " update"] = d.wake(f"past expiry, the server failing ({key})")
                r[key + " t"] = t
                r[key + " asked"] = wait_lists_asked(name, after=t, what=f"the lists to be checked ({key})")
                if not r[key + " asked"]:
                    return
                r[key + " kept"] = logged(is_event("blocklist-kept", reason="download-failed"),
                                          f"the failed check to be reported ({key})", after=t)
                lt, r[key] = blocklist_load(st, public(key), key)
                r[key + " load t"] = lt
                # The page load is a trigger too (D150): the lists, still
                # expired, are asked about again, and fail again; that round
                # ends before the next wake.
                r[key + " load asked"] = wait_lists_asked(name, after=lt or time.time(),
                                                          what=f"the page load to check the lists again ({key})")
                if r[key + " load asked"]:
                    r[key + " load kept"] = logged(is_event("blocklist-kept", reason="download-failed"),
                                                   f"the page load's failed check to be reported ({key})",
                                                   after=r[key + " load asked"][-1]["t"])
            for f in LIST_FILES:
                list_flag(name, f, "status", None)
            t, r["f4 update"] = d.wake("the server well again")
            r["f4 t"] = t
            r["f4 asked"] = wait_lists_asked(name, after=t, what="the lists to be checked (well again)")
            r["installed4"] = installed_after(t) if r["f4 asked"] else None
            if r["installed4"]:
                _, r["f4"] = blocklist_load(st, public("f4"), "f4")
        ev = events(steps_run(None, drive, extra={"UB_TEST_LIST_BASE": list_base(name), "UB_TEST_LIFECYCLE": PROBE}))
        check(f"{label}: control: the first lists are installed", bool(r.get("installed")), r.get("installed"))
        for key, nxt, what in [("f1", "f2", "the server answers 500"),
                               ("f2", "f3", "the next wake, the clock not moved (a retry)"),
                               ("f3", "f4", "the next wake, the connection dropped")]:
            t, t_next = r.get(key + " t"), r.get(nxt + " t")
            req = list_requests(name, t) if t else []
            # Only this wake's answers, up to the next wake's: the later
            # wakes' answers (500, "drop", then 304 and 200) are another
            # step's.
            ans = [a["status"] for a in list_answers(name, t) if t_next is None or a["t"] < t_next] if t else []
            check(f"{label}: {what}: both lists are checked, conditionally",
                  bool(r.get(key + " update")) and r[key + " update"]["due"] == LIST_FILES
                  and validators_sent(req, r.get("first") or {}),
                  (r.get(key + " update"), [(e["path"], e.get("inm"), e.get("ims")) for e in req]))
            want = "drop" if key == "f3" else 500
            check(f"{label}: {what}: control: the server failed them", bool(ans) and all(a == want for a in ans), ans)
            check(f"{label}: {what}: the failure is reported (blocklist-kept, download-failed)",
                  bool(r.get(key + " kept")), r.get(key + " kept"))
            check(f"{label}: {what}: the rules in force still block, and the changed list's entry isn't in force",
                  blocked_ok(r.get(key), allowed=("unlisted", "excepted", "second")), r.get(key))
            lt = r.get(key + " load t")
            after_load = [e for e in list_requests(name, lt) if t_next is None or e["t"] < t_next] if lt else []
            check(f"{label}: {what}: the page load after the failed check asks again, once per list, conditionally "
                  "(still expired: a failure doesn't restart the expiry, D150)",
                  sorted(e["path"].split("?")[0].rsplit("/", 1)[1] for e in after_load) == LIST_FILES
                  and validators_sent(after_load, r.get("first") or {}) and bool(r.get(key + " load kept")),
                  ([(e["path"], e.get("inm"), e.get("ims")) for e in after_load], r.get(key + " load kept")))
        between = [x for x in no_install_between(ev, r.get("f1 t"), r.get("f4 t")) if x[0] == "blocklist-installed"]
        check(f"{label}: nothing was installed while the checks failed", r.get("f4 t") is not None and between == [],
              between)
        check(f"{label}: with the server well again, the next wake installs the changed lists, which block the new entry",
              bool(r.get("installed4")) and blocked_ok(r.get("f4"), blocked=LISTED | {"second"}),
              (r.get("f4 asked"), r.get("installed4"), r.get("f4")))
        no_real_requests(real, label)


def scenario_list_updates_expiry():
    """T11 (D103): each list's expiry is read from its own header. EasyList
    says 4 days and is served with a Last-Modified but no ETag;
    EasyPrivacy says 2 days. Three days on, a wake checks EasyPrivacy only
    (and EasyList isn't asked for); EasyPrivacy has changed
    (SECOND_FILTER), so a new set is installed, and the next load blocks
    the new entry and still EasyList's ad (EasyList's text kept, not
    downloaded again). A day and a half later (4.5 days from launch,
    1.5 from EasyPrivacy's update), a wake checks EasyList only, with
    If-Modified-Since its Last-Modified and no If-None-Match (it had no
    ETag); 304: nothing installed. A list without an Expires header is
    asked about at every trigger (D150): list-updates-no-expiry."""
    reset_server_log()
    label = "list updates expiry"
    name = f"le-{time.time_ns()}"
    write_lists(name, easyprivacy=EASYPRIVACY_2D)
    list_flag(name, "easylist.txt", "noetag", "")
    public = lambda tag: blocklist_page("public.test", tag)  # noqa: E731
    r = {}
    with RealListHosts() as real:
        def drive(st):
            d = ListDrive(st)
            r["installed"] = installed_after(0)
            if not (r["installed"] and bar_ready()):
                return
            r["first"] = first_answers(name)
            write_list(name, "easyprivacy.txt", EASYPRIVACY_2D + SECOND_FILTER)
            st.send("lists-clock", 3 * DAY)
            r["t1"], r["u1"] = d.wake("three days on")
            r["asked1"] = wait_until(lambda: list_requests(name, r["t1"]) or None, "EasyPrivacy to be checked",
                                     alive=CURRENT.get("proc"))
            if not r["asked1"]:
                return
            r["installed1"] = installed_after(r["t1"])
            if r["installed1"]:
                _, r["e1"] = blocklist_load(st, public("e1"), "e1")
            st.send("lists-clock", DAY + DAY // 2)
            r["t2"], r["u2"] = d.wake("four and a half days on")
            r["asked2"] = wait_until(lambda: list_requests(name, r["t2"]) or None, "EasyList to be checked",
                                     alive=CURRENT.get("proc"))
            if not r["asked2"]:
                return
            r["unchanged2"] = logged(is_event("blocklist-unchanged", list="easylist.txt"), "EasyList found unchanged",
                                     after=r["t2"])
            watch_on(time.time(), 2.0)  # a further request, a helper or an install that might follow
            _, r["e2"] = blocklist_load(st, public("e2"), "e2")
        ev = events(steps_run(None, drive, extra={"UB_TEST_LIST_BASE": list_base(name), "UB_TEST_LIFECYCLE": PROBE}))
        first = r.get("first") or {}
        check(f"{label}: control: EasyList was served with a Last-Modified and no ETag, EasyPrivacy with both",
              bool(first.get("easylist.txt")) and first["easylist.txt"]["etag"] is None
              and first["easylist.txt"]["last_modified"] and bool(first.get("easyprivacy.txt"))
              and first["easyprivacy.txt"]["etag"], first)
        req1 = asked_between(name, r["t1"], r.get("t2")) if r.get("t1") else None
        check(f"{label}: three days on, only EasyPrivacy (2 days) is due and asked for, not EasyList (4 days)",
              bool(r.get("u1")) and r["u1"]["due"] == ["easyprivacy.txt"] and req1 == ["easyprivacy.txt"],
              (r.get("u1"), req1))
        check(f"{label}: ... its new entry is installed, and the next load blocks it and still EasyList's ad "
              "(EasyList's text kept, not downloaded again)",
              bool(r.get("installed1")) and blocked_ok(r.get("e1"), blocked=LISTED | {"second"}),
              (r.get("installed1"), r.get("e1")))
        req2 = list_requests(name, r["t2"]) if r.get("t2") else []
        check(f"{label}: four and a half days on, only EasyList is due and asked for (EasyPrivacy's expiry restarted "
              "at its update)",
              bool(r.get("u2")) and r["u2"]["due"] == ["easylist.txt"]
              and [e["path"].split("?")[0].rsplit("/", 1)[1] for e in req2] == ["easylist.txt"], (r.get("u2"), req2))
        check(f"{label}: ... with If-Modified-Since its Last-Modified, and no If-None-Match (it had no ETag)",
              validators_sent(req2, first), [(e.get("inm"), e.get("ims")) for e in req2])
        nothing = no_install_between(ev, r.get("t2"), None)
        check(f"{label}: ... 304: unchanged, nothing compiled or installed, and the rules in force still block",
              bool(r.get("unchanged2")) and r.get("t2") is not None and nothing == []
              and blocked_ok(r.get("e2"), blocked=LISTED | {"second"}), (r.get("unchanged2"), nothing, r.get("e2")))
        no_real_requests(real, label)


def scenario_list_updates_page_load():
    """T11 review 1 (D150): a page load is a trigger. After the first
    lists are installed: a page load before expiry asks nothing; the lists'
    clock moved five days on (past both lists' 4 days) asks nothing by
    itself; then a page load, with no launch or wake and no round under
    way, asks about each list once, conditionally (its check runs for
    page-load with both due and asked); the server answers 304 to both;
    and a page load just after asks nothing (the 304s restarted the
    expiry)."""
    reset_server_log()
    label = "list updates page load"
    name = f"lp-{time.time_ns()}"
    write_lists(name)
    public = lambda tag: blocklist_page("public.test", tag)  # noqa: E731
    r = {}
    with RealListHosts() as real:
        def drive(st):
            r["installed"] = installed_after(0)
            if not (r["installed"] and bar_ready()):
                return
            r["first"] = first_answers(name)
            r["t0"] = time.time()
            _, r["p0"] = blocklist_load(st, public("p0"), "p0")
            watch_on(time.time(), 2.0)  # a request the page load before expiry might make
            r["t1"] = st.send("lists-clock", 5 * DAY)
            watch_on(r["t1"], 2.0)  # past expiry, nothing happens by itself
            r["l1"], r["p1"] = blocklist_load(st, public("p1"), "p1")
            r["u1"] = logged(is_event("blocklist-update", trigger="page-load"), "the lists' check to run for the "
                             "page load", after=r["l1"] or r["t1"])
            r["asked1"] = wait_lists_asked(name, after=r["l1"] or r["t1"], what="the page load to check the lists")
            if not r["asked1"]:
                return
            r["unchanged1"] = [logged(is_event("blocklist-unchanged", list=f), f"{f} found unchanged",
                                      after=r["l1"]) for f in LIST_FILES]
            r["l2"], r["p2"] = blocklist_load(st, public("p2"), "p2")
            watch_on(r["l2"] or time.time(), 2.0)  # a request the next page load might make
        steps_run(None, drive, extra={"UB_TEST_LIST_BASE": list_base(name), "UB_TEST_LIFECYCLE": PROBE})
        check(f"{label}: control: the first lists are installed", bool(r.get("installed")), r.get("installed"))
        before = asked_between(name, r["t0"], r["t1"]) if r.get("t0") and r.get("t1") else None
        check(f"{label}: a page load before expiry asks nothing", before == [], before)
        quiet = asked_between(name, r["t1"], r["l1"]) if r.get("t1") and r.get("l1") else None
        check(f"{label}: past expiry, with no trigger, nothing is asked (no timer)", quiet == [], quiet)
        req1 = [e for e in list_requests(name, r["l1"]) if not r.get("l2") or e["t"] < r["l2"]] if r.get("l1") else []
        check(f"{label}: past expiry, a page load with no round under way asks about each list once, conditionally",
              sorted(e["path"].split("?")[0].rsplit("/", 1)[1] for e in req1) == LIST_FILES
              and validators_sent(req1, r.get("first") or {}), [(e["path"], e.get("inm"), e.get("ims")) for e in req1])
        u1 = r.get("u1") and r["u1"]["detail"]
        check(f"{label}: ... its check is logged for page-load, with both due and both asked",
              bool(u1) and u1.get("due") == LIST_FILES and u1.get("asked") == LIST_FILES, u1)
        check(f"{label}: ... both answered 304 and logged unchanged",
              bool(r.get("unchanged1")) and all(r["unchanged1"]), r.get("unchanged1"))
        after = asked_between(name, r["l2"]) if r.get("l2") else None
        check(f"{label}: a page load just after asks nothing (the 304s restarted the expiry)", after == [], after)
        no_real_requests(real, label)


EASYPRIVACY_NO_EXPIRY = EASYPRIVACY.replace("! Expires: 4 days (update frequency)\n", "")


def scenario_list_updates_no_expiry():
    """T11 review 1 (D150): a list with no readable expiry is asked about at
    every trigger. EasyPrivacy states none; EasyList says 4 days. Run 1,
    after the first lists are installed, with the clock not moved: a wake
    asks EasyPrivacy only, conditionally (304); then a page load asks
    EasyPrivacy again, and not EasyList. Run 2, a relaunch on the same data
    folder: launch asks EasyPrivacy only."""
    reset_server_log()
    label = "list updates no expiry"
    name = f"ln-{time.time_ns()}"
    write_lists(name, easyprivacy=EASYPRIVACY_NO_EXPIRY)
    data = WORK / f"list-updates-no-expiry-{time.time_ns()}"
    base = {"UB_TEST_LIST_BASE": list_base(name), "UB_TEST_LIFECYCLE": PROBE}
    public = lambda tag: blocklist_page("public.test", tag)  # noqa: E731
    r = {}

    def only_privacy(after, what):
        return wait_until(lambda: list_requests(name, after) or None, what, alive=CURRENT.get("proc"))

    with RealListHosts() as real:
        def drive1(st):
            d = ListDrive(st)
            r["installed"] = installed_after(0)
            if not (r["installed"] and bar_ready()):
                return
            r["first"] = first_answers(name)
            r["tw"], r["uw"] = d.wake("no expiry, clock not moved")
            r["askedw"] = only_privacy(r["tw"], "EasyPrivacy to be checked at the wake")
            if not r["askedw"]:
                return
            r["unchangedw"] = logged(is_event("blocklist-unchanged", list="easyprivacy.txt"),
                                     "EasyPrivacy found unchanged at the wake", after=r["tw"])
            r["tl"], r["pl"] = blocklist_load(st, public("nl"), "nl")
            r["askedl"] = only_privacy(r["tl"] or time.time(), "EasyPrivacy to be checked at the page load")
            if r["askedl"]:
                r["unchangedl"] = logged(is_event("blocklist-unchanged", list="easyprivacy.txt"),
                                         "EasyPrivacy found unchanged at the page load", after=r["askedl"][0]["t"])
            watch_on(time.time(), 2.0)  # a request for EasyList that might follow
        steps_run(None, drive1, data_dir=data, extra=base)
        check(f"{label}: control: the first lists are installed", bool(r.get("installed")), r.get("installed"))
        uw = r.get("uw")
        reqw = asked_between(name, r["tw"], r.get("tl")) if r.get("tw") else None
        check(f"{label}: a wake, the clock not moved, asks EasyPrivacy (no expiry) only, not EasyList (4 days)",
              bool(uw) and uw["due"] == ["easyprivacy.txt"] and reqw == ["easyprivacy.txt"], (uw, reqw))
        check(f"{label}: ... conditionally, and the 304 is logged unchanged",
              validators_sent(list_requests(name, r["tw"])[:1] if r.get("tw") else [], r.get("first") or {})
              and bool(r.get("unchangedw")), (r.get("askedw"), r.get("unchangedw")))
        reql = asked_between(name, r["tl"]) if r.get("tl") else None
        check(f"{label}: a page load just after asks EasyPrivacy again, and not EasyList",
              reql == ["easyprivacy.txt"] and bool(r.get("unchangedl")), (reql, r.get("unchangedl")))

        def drive2(st):
            r["u2"] = ListDrive(st).update("launch", 0, "a relaunch, EasyPrivacy with no expiry")
            watch_on(started(), 3.0)  # a request the launch might make
        t2 = time.time()
        steps_run(None, drive2, data_dir=data, extra=base)
        got2 = asked_between(name, t2)
        check(f"{label}: a relaunch: launch asks EasyPrivacy only",
              bool(r.get("u2")) and r["u2"]["due"] == ["easyprivacy.txt"] and got2 == ["easyprivacy.txt"],
              (r.get("u2"), got2))
        no_real_requests(real, label)


def scenario_list_updates_relaunch():
    """T11 (D103, D108, D115): launch is a trigger, and what a check needs
    outlives a relaunch. Run 1, a first launch, downloads the lists. Run 2,
    a relaunch one day later (UB_TEST_LISTS_CLOCK): the lists' check runs
    for launch with nothing due, and nothing is asked. Run 3, a relaunch
    five days later, with EasyList changed and its answer held: the check
    runs for launch with both due; each list is asked once, with run 1's
    validators; the page loaded at start is blocked by the kept rules
    while the new list downloads (no gap at launch); once released, the
    new set is installed and the next load blocks its new entry. Both
    lists changed in run 3 (EasyPrivacy by a comment), as on the Mac in
    M4's step 111. Run 4, a relaunch a day after run 3 (six days on): the
    check that run 3's round recorded outlives the relaunch, so the check
    runs for launch with nothing due, and nothing is asked (on the Mac, a
    relaunch after such a round found both due)."""
    reset_server_log()
    label = "list updates relaunch"
    name = f"lr-{time.time_ns()}"
    write_lists(name)
    data = WORK / f"list-updates-relaunch-{time.time_ns()}"
    base = {"UB_TEST_LIST_BASE": list_base(name), "UB_TEST_LIFECYCLE": PROBE}
    r = {}
    with RealListHosts() as real:
        def drive1(st):
            r["installed"] = installed_after(0)
        steps_run(None, drive1, data_dir=data, extra=base)
        r["first"] = first_answers(name)
        check(f"{label}: control: run 1 installs the lists", bool(r.get("installed")), r.get("installed"))

        def drive2(st):
            lifecycle_ran("launch", PROBE)
            r["u2"] = ListDrive(st).update("launch", 0, "a relaunch a day later")
            watch_on(started(), 3.0)  # a request the launch might make
        t2 = time.time()
        steps_run(None, drive2, data_dir=data, extra={**base, "UB_TEST_LISTS_CLOCK": str(DAY)})
        got2 = asked_between(name, t2)
        check(f"{label}: a relaunch a day later: the lists' check runs for launch, with nothing due",
              bool(r.get("u2")) and r["u2"]["due"] == [], r.get("u2"))
        check(f"{label}: ... and nothing is asked", got2 == [], got2)

        write_list(name, "easylist.txt", EASYLIST + SECOND_FILTER, hold=True)
        write_list(name, "easyprivacy.txt", EASYPRIVACY + "! changed for run 3\n")

        def drive3(st):
            try:
                r["u3"] = ListDrive(st).update("launch", 0, "a relaunch five days later")
                r["asked3"] = wait_lists_asked(name, after=t3, what="the lists to be checked at launch")
                r["r3a"] = settled_page("r3a")
                r["early"] = [e for e in events(CURRENT.get("log")) if e["event"] == "blocklist-installed"]
                if not r["asked3"]:
                    return
                tr = release_lists(name)
                r["installed3"] = installed_after(tr)
                if r["installed3"] and bar_ready():
                    _, r["r3b"] = blocklist_load(st, blocklist_page("public.test", "r3b"), "r3b")
            finally:
                release_lists(name)
        t3 = time.time()
        steps_run(blocklist_page("public.test", "r3a"), drive3, data_dir=data,
                  extra={**base, "UB_TEST_LISTS_CLOCK": str(5 * DAY)})
        req3 = list_requests(name, t3)
        check(f"{label}: a relaunch five days later: the lists' check runs for launch with both due",
              bool(r.get("u3")) and r["u3"]["due"] == LIST_FILES, r.get("u3"))
        check(f"{label}: ... each list is asked once (D115), with the validators of run 1's download",
              sorted(e["path"].split("?")[0].rsplit("/", 1)[1] for e in req3) == LIST_FILES
              and validators_sent(req3, r["first"]), ([(e["path"], e.get("inm"), e.get("ims")) for e in req3],
                                                      r["first"]))
        early = r.get("early")
        check(f"{label}: ... while the changed EasyList downloads, the page loaded at start is blocked by the kept "
              "rules (the new entry not yet)",
              blocked_ok(r.get("r3a"), allowed=("unlisted", "excepted", "second")) and early is not None
              and len(early) <= 1, (r.get("r3a"), early))
        check(f"{label}: ... once it arrives, the new set is installed, and the next load blocks its new entry",
              bool(r.get("installed3")) and blocked_ok(r.get("r3b"), blocked=LISTED | {"second"}),
              (r.get("installed3"), r.get("r3b")))

        def drive4(st):
            r["u4"] = ListDrive(st).update("launch", 0, "a relaunch a day after run 3's round")
            watch_on(started(), 3.0)  # a request the launch might make
        t4 = time.time()
        steps_run(None, drive4, data_dir=data, extra={**base, "UB_TEST_LISTS_CLOCK": str(6 * DAY)})
        got4 = asked_between(name, t4)
        check(f"{label}: a relaunch a day after an update round: the lists' check runs for launch, with nothing due",
              bool(r.get("installed3")) and bool(r.get("u4")) and r["u4"]["due"] == [], r.get("u4"))
        check(f"{label}: ... and nothing is asked", got4 == [], got4)
        no_real_requests(real, label)



# ------------------------------------------- M5, T6: main's mutation gaps
#
# Written before the code (M5 T6), from M4's mutation run
# (claude/reviews/M4-mutation-testing.md): three ways the lists' updates
# could break that no scenario caught.
#
# - An update that drops an entry unblocks it, in a view that lived
#   through the swap (D154): the old set is taken off each living view
#   once the new one is on (wrapper/linux.md, ContentRules::remove_from;
#   main.md, refresh_blocking). A view made after the swap takes only the
#   new set, so only a living view can show the old set left behind.
# - A list of exactly MAX_LIST_BYTES is within the cap: it downloads and
#   its rules are installed (wrapper/linux.md's read_body: over the cap,
#   not at it, is a failed download; macOS's the same).
# - The cap on the rules is WebKit's (MAX_RULES, D145): a converted set of
#   exactly 150,000 rules is handed to WebKit and installed; one of
#   150,001 isn't handed over, and the round keeps the set in force
#   (blocklist-kept {reason: "too-many"}, its error naming the count). The
#   rule count is the converter's, read back from the blocklist-installed
#   events: padding lines /ub-pad-<n>. each convert to one rule, which a
#   control checks (the padded set's install gives exactly 150,000).

MAX_LIST_BYTES = 32 * 1024 * 1024   # wrapper/mod.md
MAX_RULES = 150_000                 # main.md: WebKit's maxRuleCount (D145)


def padded_to(text, size):
    """`text` followed by comment lines ("!") making it exactly `size`
    bytes (ASCII, so characters are bytes)."""
    line = "! padding to bring the list to its size\n"
    full, rest = divmod(size - len(text.encode()), len(line))
    tail = "" if rest == 0 else "\n" if rest == 1 else "!" + "x" * (rest - 2) + "\n"
    out = text + line * full + tail
    assert len(out.encode()) == size
    return out


def rule_padding(n):
    """`n` network filters, each its own rule, none matching anything the
    block-list page asks for."""
    return "".join(f"/ub-pad-{i}.\n" for i in range(n))


def shown_rows():
    """The rows and their pages, as the last `pane` event so far lists them
    ([(row id, left id, right id)]), or None."""
    d = last_pane(events(CURRENT.get("log")), 0)
    return pane_shape(d) if d else None


def list_outcome(t, what, timeout=WAIT):
    """The first blocklist-installed or blocklist-kept at or after `t`: the
    round's end, either way."""
    return logged(lambda e: e["event"] in ("blocklist-installed", "blocklist-kept"), what, after=t, timeout=timeout)


def scenario_list_updates_removal():
    """M5 T6 (mutation gap: ContentRules::remove_from, wrapper/linux.md;
    D154): the first lists hold SECOND_FILTER, and a page loaded in a new
    page is blocked by it. Then EasyList changes, without SECOND_FILTER,
    and the blocklists-fetch step updates the lists; once the new set is
    installed, the same page's view (the address typed in the focused
    page, so no new view) loads the page again: the dropped entry reaches
    the server, and the rest is still blocked. Fails if the old set is
    left on a living view beside the new one (remove_from doing nothing:
    "second" still blocked)."""
    reset_server_log()
    label = "list updates removal"
    name = f"lr-{time.time_ns()}"
    write_lists(name, easylist=EASYLIST + SECOND_FILTER)
    public = lambda tag: blocklist_page("public.test", tag)  # noqa: E731
    r = {}
    with RealListHosts() as real:
        def drive(st):
            r["installed"] = installed_after(0)
            if not (r["installed"] and bar_ready()):
                return
            _, r["p1"] = blocklist_load(st, public("p1"), "p1")
            r["rows1"] = shown_rows()
            write_lists(name)
            t = st.send("blocklists-fetch")
            r["outcome"] = list_outcome(t, "the changed lists' round to end")
            if not (r["outcome"] and r["outcome"]["event"] == "blocklist-installed"):
                return
            _, r["p2"] = blocklist_load(st, public("p2"), "p2")
            r["rows2"] = shown_rows()
        steps_run(None, drive, extra={"UB_TEST_LIST_BASE": list_base(name)})
        check(f"{label}: control: the first lists are installed", bool(r.get("installed")), r.get("installed"))
        check(f"{label}: control: the first set blocks the entry the update drops (and the rest)",
              blocked_ok(r.get("p1"), blocked=LISTED | {"second"}), r.get("p1"))
        check(f"{label}: control: the update's set is installed", bool(r.get("outcome"))
              and r["outcome"]["event"] == "blocklist-installed", r.get("outcome"))
        check(f"{label}: control: the second load was in the same page (no row added)",
              r.get("rows1") is not None and r.get("rows1") == r.get("rows2"), (r.get("rows1"), r.get("rows2")))
        check(f"{label}: in the view that lived through the swap, the entry the update dropped is no longer "
              "blocked, and the rest still is (the old set was taken off it)",
              blocked_ok(r.get("p2"), allowed=("unlisted", "excepted", "second")), r.get("p2"))
        no_real_requests(real, label)


def scenario_blocklists_caps():
    """M5 T6 (mutation gaps: read_body's size cap, wrapper/linux.md;
    compile_lists' MAX_RULES, main.md; D145). One run, after the first
    lists are installed, with the blocklists-fetch step:

    1. EasyList with SECOND_FILTER, padded with comments to exactly
       MAX_LIST_BYTES: it downloads and is installed, and a page is then
       blocked by SECOND_FILTER. Fails if a list at the cap is refused
       (`>` made `>=` or `==`: blocklist-kept, download-failed).
    2. EasyList padded with /ub-pad-<n>. filters so the set converts to
       exactly MAX_RULES: it is installed with that count (WebKit takes
       its cap). Fails if a set at the cap is refused (`>=`: too-many).
    3. EasyList without SECOND_FILTER, padded to MAX_RULES + 1 rules: the
       round keeps the set in force (blocklist-kept, too-many, its error
       naming 150001 rules), nothing is installed, and a page is still
       blocked by step 2's SECOND_FILTER. Fails if a set over the cap is
       handed to WebKit (`==`: WebKit refuses it, reason refused) or put in
       force. The notice D145 adds is M5 T9's (D141), not checked here."""
    reset_server_log()
    label = "blocklists caps"
    name = f"bl-caps-{time.time_ns()}"
    write_lists(name)
    public = lambda tag: blocklist_page("public.test", tag)  # noqa: E731
    r = {}
    with RealListHosts() as real:
        def drive(st):
            r["installed"] = installed_after(0)
            if not (r["installed"] and bar_ready()):
                return
            at_size = padded_to(EASYLIST + SECOND_FILTER, MAX_LIST_BYTES)
            write_lists(name, easylist=at_size)
            t1 = st.send("blocklists-fetch")
            r["size"] = list_outcome(t1, "the round of a list at the size cap to end")
            if not (r["size"] and r["size"]["event"] == "blocklist-installed"):
                return
            _, r["p1"] = blocklist_load(st, public("p1"), "p1")
            n1 = r["size"]["detail"]["rules"]
            write_lists(name, easylist=EASYLIST + SECOND_FILTER + rule_padding(MAX_RULES - n1))
            t2 = st.send("blocklists-fetch")
            # WebKit compiles 150,000 rules: the bound on the wait is longer.
            r["at cap"] = list_outcome(t2, "the round of a set at WebKit's rule cap to end", timeout=4 * WAIT)
            if not r["at cap"]:
                return
            write_lists(name, easylist=EASYLIST + rule_padding(MAX_RULES - n1 + 2))
            t3 = st.send("blocklists-fetch")
            r["over cap"] = list_outcome(t3, "the round of a set over WebKit's rule cap to end", timeout=4 * WAIT)
            r["over installs"] = [e["detail"] for e in events(CURRENT.get("log"))
                                  if e["event"] == "blocklist-installed" and e["t"] >= t3]
            _, r["p3"] = blocklist_load(st, public("p3"), "p3")
        steps_run(None, drive, extra={"UB_TEST_LIST_BASE": list_base(name)})
        check(f"{label}: control: the first lists are installed", bool(r.get("installed")), r.get("installed"))
        size = r.get("size")
        check(f"{label}: a list of exactly {MAX_LIST_BYTES} bytes (the size cap) downloads and its set is installed",
              bool(size) and size["event"] == "blocklist-installed", size)
        check(f"{label}: ... and is in force: its new filter blocks", blocked_ok(r.get("p1"), blocked=LISTED | {"second"}),
              r.get("p1"))
        cap = r.get("at cap")
        check(f"{label}: a set converted to exactly {MAX_RULES} rules (WebKit's cap) is installed, with that count",
              bool(cap) and cap["event"] == "blocklist-installed" and cap["detail"].get("rules") == MAX_RULES, cap)
        over = r.get("over cap")
        check(f"{label}: a set converted to {MAX_RULES + 1} rules isn't handed to WebKit: the round keeps the set in "
              f"force (blocklist-kept, too-many, naming {MAX_RULES + 1} rules)",
              bool(over) and over["event"] == "blocklist-kept" and over["detail"].get("reason") == "too-many"
              and str(MAX_RULES + 1) in over["detail"].get("error", ""), over)
        check(f"{label}: ... nothing is installed", r.get("over installs") == [], r.get("over installs"))
        check(f"{label}: ... and the set in force still blocks, its SECOND_FILTER included (D145: the last set "
              "WebKit accepted stays)", blocked_ok(r.get("p3"), blocked=LISTED | {"second"}), r.get("p3"))
        no_real_requests(real, label)

SCENARIOS = {
    "lifecycle": scenario_lifecycle,
    "logind-wake": scenario_logind_wake,
    "downloads": scenario_downloads,
    "download-buttons": scenario_download_buttons,
    "anchoring": scenario_anchoring,
    "own-anchoring": scenario_own_anchoring,
    "upload": scenario_upload,
    "clipboard": scenario_clipboard,
    "permissions": scenario_permissions,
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
    "refusal-pages": scenario_refusal_pages,
    "notice-icon": scenario_notice_icon,
    "notice-keyboard": scenario_notice_keyboard,
    "icon-notices": scenario_icon_notices,
    "test-hooks": scenario_test_hooks,
    "user-navigation-saves": scenario_user_navigation_saves,
    "user-mark-superseded": scenario_user_mark_superseded,
    "signals": scenario_signals,
    "signal-at-startup": scenario_signal_at_startup,
    "navigation-state": scenario_navigation_state,
    "attacks": scenario_attacks,
    "bridge-stores": scenario_bridge_and_stores,
    "long-domain": scenario_long_domain,
    "navigation": scenario_top_level_navigation,
    "redirects-frames": scenario_redirects_and_frames,
    "popups": scenario_popups_and_fullscreen,
    "popup-signin": scenario_popup_signin,
    "popup-blank": scenario_popup_blank,
    "popup-empty": scenario_popup_empty,
    "typed-address-bound": scenario_typed_address_bound,
    "blank-field": scenario_blank_field,
    "popup-menu": scenario_popup_menu,
    "dialogs": scenario_dialogs,
    "dialog-reload": scenario_dialog_reload,
    "dialog-box": scenario_dialog_box,
    "dialog-hidden-row": scenario_dialog_hidden_row,
    "close-self": scenario_close_self,
    "local-network": scenario_local_network_guard,
    "plain-http": scenario_plain_http,
    "typed": scenario_typed_addresses,
    "pdf": scenario_pdf,
    "address": scenario_address_field,
    "chrome-lock": scenario_chrome_lock,
    "ui": scenario_ui,
    "focus-keys": scenario_focus_keys,
    "pane-select-keys": scenario_pane_select_keys,
    "hidden-timer": scenario_hidden_timer,
    "page-stores": scenario_page_stores,
    "dimming": scenario_dimming,
    "outside-drops": scenario_outside_drops,
    "drag-out": scenario_drag_out,
    "bar-buttons": scenario_bar_buttons,
    "focused-page": scenario_focused_page,
    "focused-history": scenario_focused_history,
    "pane-ui": scenario_pane_ui,
    "pane-ui-refresh": scenario_pane_ui_refresh,
    "pane-folders": scenario_pane_folders,
    "divider": scenario_divider,
    "relaunch-rows": scenario_relaunch_rows,
    "old-launcher": scenario_old_launcher,
    "close-last": scenario_close_last,
    "trust-switch": scenario_trust_switch,
    "trust-switch-popups": scenario_trust_switch_popups,
    "trust-switch-loads": scenario_trust_switch_loads,
    "new-page": scenario_new_page,
    "bar-drops": scenario_bar_drops,
    "new-on-bar": scenario_new_on_bar,
    "blocklists": scenario_blocklists,
    "blocklists-document": scenario_blocklists_document,
    "blocklists-popups": scenario_blocklists_popups,
    "blocklists-hiding": scenario_blocklists_hiding,
    "blocklists-unhide": scenario_blocklists_unhide,
    "blocklists-generichide": scenario_blocklists_generichide,
    "blocklists-entity": scenario_blocklists_entity,
    "blocklists-sites": scenario_blocklists_sites,
    "blocklists-first-launch": scenario_blocklists_first_launch,
    "blocklists-orphan-popups": scenario_blocklists_orphan_popups,
    "blocklists-failures": scenario_blocklists_failures,
    "blocklists-real-host": scenario_blocklists_real_host,
    "blocklists-hang": scenario_blocklists_hang,
    "blocklists-limits": scenario_blocklists_limits,
    "list-updates": scenario_list_updates,
    "list-updates-failures": scenario_list_updates_failures,
    "list-updates-expiry": scenario_list_updates_expiry,
    "list-updates-relaunch": scenario_list_updates_relaunch,
    "list-updates-page-load": scenario_list_updates_page_load,
    "list-updates-no-expiry": scenario_list_updates_no_expiry,
    "list-updates-removal": scenario_list_updates_removal,
    "blocklists-caps": scenario_blocklists_caps,
}


def build(src=ROOT):
    """Builds the plain binary (in `src`, a checkout) and copies it to
    PLAIN_BIN, then builds the test-hooks binary and copies it to BIN. If
    the test-hooks build fails, that is a failed check, and the scenarios
    run the plain binary left in the target folder (whose hooks, if it still
    has them, let them run). The builds and copies hold BUILD_LOCK, so no
    other run's build lands in the target folder between a build and its
    copy."""
    env = {**os.environ, "CARGO_TARGET_DIR": str(TARGET)}
    with open(BUILD_LOCK, "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        plain = subprocess.run(["cargo", "build", "--bin", "untitled-browser"], cwd=src, env=env,
                               capture_output=True, text=True)
        check("the plain binary builds", plain.returncode == 0, plain.stderr[-2000:])
        if plain.returncode == 0:
            shutil.copy2(BUILT_BIN, PLAIN_BIN)
        hooks = subprocess.run(["cargo", "build", "--bin", "untitled-browser", "--features", TEST_HOOKS_FEATURE],
                               cwd=src, env=env, capture_output=True, text=True)
        check(f"the test-hooks binary builds (cargo build --features {TEST_HOOKS_FEATURE})", hooks.returncode == 0,
              hooks.stderr[-600:])
        HOOKS_BUILT["ok"] = hooks.returncode == 0
        if BUILT_BIN.exists():
            shutil.copy2(BUILT_BIN, BIN)
        # tests/test_hooks.rs in the test-hooks build: it holds every hook, so the
        # plain build's search for them (in `cargo test`) can't pass vacuously.
        t = subprocess.run(["cargo", "test", "--features", TEST_HOOKS_FEATURE, "--test", "test_hooks"],
                           cwd=src, env=env, capture_output=True, text=True)
        check(f"the test-hooks build holds every hook (cargo test --features {TEST_HOOKS_FEATURE} --test test_hooks)",
              t.returncode == 0, (t.stdout + t.stderr)[-1500:])
        if hooks.returncode != 0:
            # The failed build leaves the plain binary at BUILT_BIN.
            print("     (running the scenarios with the plain binary)")
        # The outside-drops scenario's drag source: the T1 spike, as a second
        # program.
        source = subprocess.run(["cargo", "build", "--example", DRAG_SOURCE.name], cwd=src, env=env,
                                capture_output=True, text=True)
        check("the drag source (T1 spike) builds", source.returncode == 0, source.stderr[-600:])
        if source.returncode == 0:
            shutil.copy2(BUILT_DRAG_SOURCE, DRAG_SOURCE)
        # The drag-out scenario's drop target, a plain GTK program.
        receiver = subprocess.run(["cargo", "build", "--example", DROP_RECEIVER.name], cwd=src, env=env,
                                  capture_output=True, text=True)
        check("the drop receiver (examples/drop_receiver) builds", receiver.returncode == 0, receiver.stderr[-600:])
        if receiver.returncode == 0:
            shutil.copy2(BUILT_DROP_RECEIVER, DROP_RECEIVER)


HOOKS_BUILT = {"ok": False}
HELD = {}


def take_slot():
    """Waits for one of the two SLOTS and holds it until the process ends:
    two runs at most, as the machine has two cores and some scenarios have
    timing windows. Both slot files are kept open while it waits, and each
    is tried again when the kernel reports one closed: a run holding a slot
    keeps its file open until it ends, and the close at its end is the
    report. (Its own tries close nothing, so they report nothing.) Runs
    queue here for as long as the runs before them take, so the deadline
    is long: 12 hours, after which the run fails."""
    files = [open(path, "a") for path in SLOTS]

    def free():
        for path, f in zip(SLOTS, files):
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return path, f
            except BlockingIOError:
                pass
        return None
    with waiting.Files(*SLOTS, mask=waiting.IN_CLOSE_WRITE | 0x10) as closes:  # 0x10: IN_CLOSE_NOWRITE
        got = waiting.wait(free, 12 * 3600, [closes])
    if not got:
        print("FAIL waited 12 hours for a slot (another run held both)")
        sys.exit(1)
    path, f = got
    for other in files:
        if other is not f:
            other.close()
    HELD.update(slot=path, file=f)


def isolate():
    """Moves this process (and so everything it starts) into its own network
    and mount namespaces: its own loopback, so its test servers' ports and
    the local-network scenario's address are its own, and its own /etc/hosts
    (a copy holding the test hosts' line, bind-mounted over it), so the line
    can't be lost and the local-network scenario's edits stay inside the
    run. Needs root."""
    os.unshare(os.CLONE_NEWNS | os.CLONE_NEWNET)
    subprocess.run(["mount", "--make-rprivate", "/"], check=True)
    hosts = WORK / "hosts"
    hosts.write_text("".join(l for l in Path("/etc/hosts").read_text().splitlines(True)
                             if "public.test" not in l and HOSTS_MARK not in l) + HOSTS_LINE)
    subprocess.run(["mount", "--bind", str(hosts), "/etc/hosts"], check=True)
    # Its own X socket folder too: another run's Xvfb may have the same
    # display number (abstract sockets are per network namespace, but the
    # socket file is not), and removes its socket file when it ends.
    Path("/tmp/.X11-unix").mkdir(mode=0o1777, exist_ok=True)
    subprocess.run(["mount", "-t", "tmpfs", "-o", "mode=1777", "tmpfs", "/tmp/.X11-unix"], check=True)
    import socket
    import struct
    s = socket.socket()  # lo up: SIOCGIFFLAGS, then SIOCSIFFLAGS with IFF_UP
    flags = struct.unpack("16sH", fcntl.ioctl(s, 0x8913, struct.pack("16sH", b"lo", 0))[:18])[1]
    fcntl.ioctl(s, 0x8914, struct.pack("16sH", b"lo", flags | 1))
    s.close()
    # With only 127.0.0.1, WebKit fails every load at once without trying
    # (seen: main-load-failed, nothing reaches the server), as if offline.
    # Any other address fixes it; this one is reserved for documentation
    # (TEST-NET-1), and nothing is served on it.
    netlink_addr("add", "192.0.2.1")


def start_display():
    """Starts the run's own Xvfb on a display number it picks as free, and
    sets DISPLAY to it. Returns the Xvfb process."""
    global DISPLAY, XCONN
    r, w = os.pipe()
    # -noreset: by default an X server resets itself each time its last
    # client leaves, and a client that connects during the reset has its
    # connection accepted and then closed (ECONNRESET, before the server's
    # reply to the connection setup), so XOpenDisplay fails. Between two
    # launches the browser and xdotool are often the last client, so GTK
    # sometimes couldn't open the display at a launch ("Failed to initialize
    # gtk backend"). Seen under load: about 3 in 100 XOpenDisplay calls fail
    # while other clients connect and leave, none with -noreset.
    xvfb = subprocess.Popen(["Xvfb", "-displayfd", str(w), "-screen", "0", "1400x900x24", "-noreset"],
                            pass_fds=(w,), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    os.close(w)
    number = os.read(r, 16).decode().strip()
    if not number:
        print(f"FAIL Xvfb could not start (exit {xvfb.wait()}): no display, so no scenario can run")
        sys.exit(1)
    DISPLAY = ":" + number
    xvfb.displayfd = r  # left open: Xvfb exits if the pipe's reader goes
    XENV["DISPLAY"] = X_ENV["DISPLAY"] = DISPLAY
    XCONN = waiting.X(DISPLAY)
    # The pointer and the keyboard xdotool drives are XTEST's devices. The
    # first event from one of them switches the X server's core device to
    # it, which a GTK program then handles; keys typed into the browser just
    # after that first switch were lost (seen: every first launch on a new
    # display, when nothing had moved the pointer yet). One move and one key
    # here, before any browser runs, make the switch once; with -noreset no
    # other device ever takes over.
    xdo("mousemove", "0", "0")
    xdo("key", "shift")
    return xvfb


def server_process(cert, key, env=None):
    """Starts tests/support/server.py with `cert` and `key` and waits for it
    to say it is listening ("ready" on its output). Returns the process, or
    None if it ended first."""
    server = subprocess.Popen([sys.executable, str(ROOT / "tests/support/server.py"), str(SERVER_LOG),
                               str(cert), str(key)], env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              text=True)
    ready = server.stdout.readline().strip() == "ready"  # a line, or the end of its output
    return server if ready else None


def start_server():
    server = server_process(CERT_DIR / "srv.crt", CERT_DIR / "srv.key")
    if not server:
        print("FAIL the test server could not start")
        sys.exit(1)
    return server


def keep_artifacts(keep):
    """Where the run's artifacts are left: ART if the caller chose it, else
    moved out of the run folder if `keep`, else nowhere (removed)."""
    if "UB_ARTIFACTS" in os.environ:
        return ART
    if keep and ART.exists():
        dest = Path("/tmp/ub-artifacts") / WORK.name
        dest.parent.mkdir(exist_ok=True)
        shutil.move(ART, dest)
        return dest
    return "none kept (all checks passed)" if not keep else "none written"


def main():
    names = sys.argv[1:] or list(SCENARIOS)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))  # so the run folder is removed
    procs = []
    print(f"Run folder {WORK}, artifacts in {ART} while it runs")
    try:
        build()
        take_slot()
        isolate()
        procs = [start_display(), start_server()]
        for n in names:
            print(f"== {n}")
            SCENARIOS[n]()
    finally:
        # A browser still running (the harness itself ended, by SIGTERM or
        # an error, during a run) is killed with its session, so it can't
        # outlive the harness and hold the display's slot.
        for p in LAUNCHED:
            # By process group, whether or not dbus-run-session (the group's
            # leader) is still there: the browser may outlive it.
            with contextlib.suppress(ProcessLookupError):
                os.killpg(p.pid, 9)
            p.poll()
        for p in procs:
            p.terminate()
        failed = [r for r in results if not r[1]]
        print(f"\nArtifacts: {keep_artifacts(bool(failed) or sys.exc_info()[0] is not None)}")
        shutil.rmtree(WORK, ignore_errors=True)
    print(f"\n{len(results) - len(failed)} passed, {len(failed)} failed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
