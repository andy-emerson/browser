# Manual check: M2 Terminal, menu pane and navigator

Run on each platform before M2 can be called earned. The Linux steps are also
covered by `tests/integration/run.py`; this check is for what a person has to
see or do, and for macOS, where the automated checks don't run.

## Setup

As for M1 (`docs/manual-check-M1.md`). To start from an empty navigator,
remove `navigator.toml` from the browser's data folder first: Application
Support/untitled-browser on macOS, `~/.local/share/untitled-browser` on Linux.

## Steps

| # | Do | Expect |
|---|---|---|
| 1 | Start the browser. | The terminal fills the area below the navigation bar, with your usual shell and prompt. The address field says "Type an address to open a page". Typing goes to the shell. |
| 2 | Run `echo hello`, then `vim` (or `nano`), then quit it. Run `top`, then quit it. | Output appears. The editor and `top` take over the terminal and draw correctly; quitting returns to the prompt. |
| 3 | Resize the window, then run `stty size`. | The terminal follows the window; the size printed matches. |
| 4 | Copy one line such as `echo one` and paste it into the terminal (right-click › Paste). Then copy two lines, such as `echo one` and `echo two`, and paste them. | The one line appears at the prompt and doesn't run until you press Return. The two lines are refused with a notice that the paste contains a line break; nothing reaches the prompt. |
| 4b | Copy one long line of 100,000 characters (on macOS: `head -c 75000 /dev/urandom \| base64 \| tr -d '\n' \| pbcopy`). Type `printf %s '`, paste, then type `' \| wc -c` and press Return. | It prints 100000. The browser stays responsive throughout. |
| 4c | Run `yes`, wait two seconds, press Ctrl-C. | Output stops at once and the prompt returns. |
| 5 | Copy text containing a hidden character (for example from a page that hides one, or `printf 'echo hi​' | pbcopy` on macOS) and paste it. | Nothing reaches the prompt. A short notice says the paste was refused and names the character. |
| 6 | Click the menu button (three lines, at the left of the bar). | The menu pane opens on the left, listing the terminal. The terminal moves right to make room. |
| 7 | Click the menu button again. | The pane closes and leaves nothing on screen; the terminal fills the width again. |
| 8 | Open the pane. Type `example.com` in the address field. | A new page entry appears in the pane and is shown. The terminal keeps running (its dot stays lit). |
| 9 | Click the terminal entry, then the page entry. | Each is shown in turn. Anything running in the terminal kept running while it was hidden. |
| 10 | Click "New terminal". | A second terminal, with its own shell, is shown and listed. |
| 11 | Click "New page". | An empty page entry is shown, with the cursor in the address field. |
| 12 | Hover an open entry and click its close (×) button. | It stops (its dot goes out) but stays listed. Clicking it again opens it fresh. |
| 13 | Hover an entry and click its delete (bin) button. | It disappears from the pane. |
| 14 | Quit and restart the browser. | The pane lists the same entries in the same order. The terminal is shown. No page loads until you click it. |
| 15 | Quit, add a stray line such as `oops` to `navigator.toml`, and restart. | The browser starts with an empty navigator and a terminal. The pane says the saved navigator couldn't be read and names the copy it kept. |
| 16 | Open a second terminal (New terminal). In it, run `exit`. | That terminal closes, as its close button would: it stops (its dot goes out) but stays listed, and the other terminal is shown. No "shell has exited" line is left on screen, and no notice appears. |
| 16a | In a terminal, run `exec false` (the shell replaces itself with a program that exits with an error). | The terminal closes, and a one-line notice in the bar says the shell ended with an error (exit status 1). |
| 16b | In a terminal, run `sleep 300` and, while it runs, close that terminal with its close button. In another terminal, run `pgrep -fl "sleep 300"`. | Nothing is found: closing ended the program that was running in the foreground. |
| 16c | In a terminal, run `nohup sleep 300 >/dev/null 2>&1 &`, then close that terminal. In another terminal, run `pgrep -fl "sleep 300"`, then `pkill -f "sleep 300"`. | The `sleep` is still running (it was deliberately detached, so it survives, as on a desktop) and `pkill` ends it. |
| 16d | Close every terminal and page until nothing is left, then type `example.com` in the address field. | With nothing left, the view is empty and the address field shows "Type an address, or click New in the menu". Typing works, and the page opens. |
| 17 | With only one terminal and nothing else listed, close it with its close button. | A new terminal is shown; the closed one stays listed and stopped. (A shell that ends by itself is never replaced automatically; see 16d.) |
| 18 | Type `file:///etc/passwd` (or `http://example.com`) in the address field over a terminal. | A refusal notice appears in the bar. No entry is added to the pane. |

## macOS only

These check code that has only ever been read, never run, on macOS.

| # | Do | Expect |
|---|---|---|
| M1 | Start the browser and type into the terminal for a while, including a full-screen program (`top`). | Output appears promptly and typing always reaches the shell. (The terminal waits for input with `select` on macOS; a mistake there would show as a terminal that prints nothing.) |
| M2 | Open a page whose script calls `window.close()`, e.g. a local file served with `python3 -m http.server` containing `<script>setTimeout(()=>window.close(),500)</script>`, and open it at `localhost:8000`. | The page stays. (On Linux this is prevented on purpose; the macOS code may not prevent it. Record what happens.) |
| M3 | Run `cargo test` once. | Record the result. Some tests read Linux's `/proc` and are expected to fail on macOS; note which. |

## Notes

- Keyboard shortcuts for the pane and new entries arrive in M10; in M2
  everything is done by clicking.
- Managing folders (creating, renaming, moving entries) arrives in M9.
