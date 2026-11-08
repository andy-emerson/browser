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
| 4b | Copy one long line of 100,000 characters (on macOS: `head -c 75000 /dev/urandom \| base64 \| tr -d '\\n' \| pbcopy`). Type `printf %s '`, paste, then type `' \| wc -c` and press Return. | It prints 100000. The browser stays responsive throughout. |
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
| 16 | In a terminal, run `exit`. | A line says the shell has exited. Closing the entry and opening it again starts a new shell. |
| 17 | With only one terminal, close it. | A new terminal is shown; the closed one stays listed and stopped. |
| 18 | Type `file:///etc/passwd` (or `http://example.com`) in the address field over a terminal. | A refusal notice appears in the bar. No entry is added to the pane. |

## Notes

- Keyboard shortcuts for the pane and new entries arrive in M10; in M2
  everything is done by clicking.
- Managing folders (creating, renaming, moving entries) arrives in M9.
