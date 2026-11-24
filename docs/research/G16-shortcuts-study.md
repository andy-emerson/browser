# Study: browser shortcuts vs terminal keys

The project was renamed Mako on 2026-11-22.

Scope: Untitled Browser (wry/tao, WebKit; macOS + Linux). Views are web pages or xterm.js terminals. This is a research record for a decision the Human has not yet made. Key names: `C-x` = Ctrl+x, `M-x` = Meta/Alt/Option+x, `Cmd` = ⌘.

Legend: **U** = near-universal (Chrome, Firefox, Safari agree on the platform), **2/3** = two of three, **1** = one browser. "–" = not listed in that browser's official doc.

---

## 1. Browser shortcuts

### 1.1 Common set

| Action | Linux (Chrome / Firefox) | macOS (Chrome / Firefox / Safari) | Universality |
|---|---|---|---|
| New tab | Ctrl+T | Cmd+T | U |
| Close tab | Ctrl+W (also Ctrl+F4) | Cmd+W | U |
| Reopen closed tab | Ctrl+Shift+T | Cmd+Shift+T | U |
| New window | Ctrl+N | Cmd+N | U |
| Close window | Ctrl+Shift+W (Alt+F4) | Cmd+Shift+W | U (Safari: not in its list) |
| Private window | Chrome Ctrl+Shift+N; Firefox Ctrl+Shift+P | Chrome Cmd+Shift+N; Firefox Cmd+Shift+P | split by engine |
| Reopen closed window | Firefox Ctrl+Shift+N | Firefox Cmd+Shift+N; Safari Shift+Cmd+T | 1 each |
| Next / previous tab | Ctrl+Tab / Ctrl+Shift+Tab; Ctrl+PgDn / Ctrl+PgUp | Chrome & Firefox Cmd+Opt+→/←; **Safari Ctrl+Tab / Ctrl+Shift+Tab** and Shift+Cmd+] / [ | U on Linux; mixed on macOS |
| Tab 1–8 / last tab | Ctrl+1–8 / Ctrl+9 (Firefox also Alt+1–9) | Cmd+1–8 / Cmd+9 | U |
| Move tab left/right | Ctrl+Shift+PgUp/PgDn | Chrome Ctrl+Shift+PgUp/PgDn | 2/3 |
| Focus address bar | Ctrl+L, Alt+D, F6 | Cmd+L | U |
| Search from address bar | Ctrl+K, Ctrl+E | Firefox Cmd+K | 2/3 Linux, 1 macOS |
| Back / Forward | Alt+← / Alt+→ (Firefox also Ctrl+[ / Ctrl+]) | Cmd+[ / Cmd+] (Chrome, Firefox also Cmd+←/→) | U |
| Stop | Esc | Esc (Firefox Cmd+.) | U |
| Reload | Ctrl+R, F5 | Cmd+R | U |
| Hard reload | Ctrl+Shift+R, Shift/Ctrl+F5 | Cmd+Shift+R | U (Chrome/Firefox) |
| Find / next / previous | Ctrl+F (F3) / Ctrl+G / Ctrl+Shift+G | Cmd+F / Cmd+G / Cmd+Shift+G | U |
| Zoom in / out / reset | Ctrl++ / Ctrl+- / Ctrl+0 | Cmd++ / Cmd+- / Cmd+0 | U |
| Devtools | F12, Ctrl+Shift+I (Firefox), Ctrl+Shift+J (Chrome) | Cmd+Opt+I | U (Chrome/Firefox) |
| Inspector / console | Firefox Ctrl+Shift+C / Ctrl+Shift+K | Firefox Cmd+Opt+C / Cmd+Opt+K; Chrome Cmd+Opt+J | 1–2 |
| View source | Ctrl+U | Chrome Cmd+Opt+U; Firefox Cmd+U | 2/3 |
| History | Ctrl+H | Chrome Cmd+Y; Firefox Cmd+Shift+H | 2/3 Linux, split macOS |
| Downloads | Chrome Ctrl+J | Chrome Cmd+Shift+J | 1 |
| Bookmark page / all tabs | Ctrl+D / Ctrl+Shift+D | Cmd+D / Cmd+Shift+D | 2/3 |
| Bookmarks bar / manager / sidebar | Ctrl+Shift+B / Ctrl+Shift+O / Firefox Ctrl+B | Cmd+Shift+B / … / Firefox Cmd+B; Safari Ctrl+Cmd+1 | 2/3 |
| Print / Save / Open file | Ctrl+P / Ctrl+S / Ctrl+O | Cmd+P / Cmd+S / Cmd+O | U (Chrome list + Safari Cmd+P) |
| Mute tab | Firefox Ctrl+M | **Firefox Control+M** | 1 |
| Full screen | F11 | Ctrl+Cmd+F (macOS-wide) | U |
| Quit | Firefox Ctrl+Q / Ctrl+Shift+Q | Cmd+Q | U |
| Copy/Cut/Paste/Undo/Select all | Ctrl+C/X/V/Z/A | Cmd+C/X/V/Z/A | U (OS convention) |

Notes:
- Firefox notes Linux shortcuts "only work if they are not used by the desktop environment", and that with GNOME's Emacs key theme Ctrl+K goes to text boxes instead of the search bar.
- macOS text fields (including a web page's inputs and the address bar) natively give Control-A/E/B/F/P/N/H/D/K/Y/O/T/L Emacs-style editing (Apple doc). So on macOS, Ctrl+letter already means "terminal-ish editing" even in browser text fields.
- **Arc**: Cmd+T opens its command bar/new tab, Cmd+S toggles sidebar, Cmd+Shift+C copies URL, Cmd+D pins (not bookmark), Ctrl+Tab cycles recent tabs, Ctrl+Shift+= split view.
- **Brave**: Chromium; assumed identical to Chrome (unchecked). **Orion**: WebKit, Safari-like (unchecked; no official list found).

## 2. Terminal keys

### 2.1 Control characters (what Ctrl+key sends to the program)

Ctrl clears the top bits of the ASCII code: Ctrl+@ → NUL, Ctrl+A–Z → 0x01–0x1A, Ctrl+[ → ESC, Ctrl+\ → FS, Ctrl+] → GS, Ctrl+^ → RS, Ctrl+_ → US (pbxbook). Consequences: Ctrl+I ≡ Tab, Ctrl+M ≡ Enter, Ctrl+J ≡ LF, Ctrl+H ≡ Backspace, Ctrl+[ ≡ Esc; Ctrl+Shift+letter and Ctrl+digit have no distinct C0 code (only distinguishable via CSI-u / kitty keyboard protocol).

tty line discipline defaults (glibc manual): Ctrl+C SIGINT, Ctrl+\ SIGQUIT, Ctrl+Z SIGTSTP, Ctrl+Y DSUSP (BSD/macOS), Ctrl+D EOF, Ctrl+W word erase, Ctrl+U kill line, Ctrl+R reprint, Ctrl+V literal next, Ctrl+S / Ctrl+Q stop / start output.

### 2.2 Line editors (emacs mode, the default)

| Key | bash (readline) | zsh (ZLE) |
|---|---|---|
| C-a / C-e | beginning / end of line | same |
| C-b / C-f | back / forward char | same |
| C-p / C-n | previous / next history | same |
| C-r / C-s | reverse / forward incremental search | same |
| C-k | kill to end of line | same |
| C-u | unix-line-discard (to start) | kill-whole-line |
| C-w | unix-word-rubout | backward-kill-word |
| C-y / M-y | yank / yank-pop | same |
| C-t | transpose chars | same |
| C-l | clear screen | same |
| C-d | delete char / EOF on empty line | same |
| C-_ | undo | same |
| C-q | (tty XON) | push-line |
| C-x … | prefix (e.g. C-x Rubout) | prefix |
| M-b / M-f / M-d / M-DEL | word back / fwd / kill / back-kill | same |
| M-. / M-_ | yank last arg | same |
| M-< / M->, M-p / M-n | history start/end, non-incremental search | – |

zsh uses the vi keymap instead if `$VISUAL`/`$EDITOR` contains "vi".

### 2.3 Common TUI programs

- **vim** (Normal): C-a/C-x inc/dec number, C-b/C-f page, C-d/C-u half page, C-e/C-y scroll line, C-o/C-i jump list, C-r redo, C-v block visual, **C-w window-command prefix**, C-t tag pop, C-] tag jump, C-^ alternate file, C-l redraw, C-z suspend. Insert: C-w delete word, C-n/C-p complete, C-r register, C-o one normal command, C-t/C-d indent.
- **nano**: ^O write, ^S save, ^X exit, ^W search, ^Q search back, ^K cut, ^U paste, ^G help, ^R insert file, ^T spell/execute, ^V/^Y page, ^A/^E line ends, ^Z suspend.
- **less**: ^F/^B (^V) page, ^D/^U half page, ^E/^N/^J and ^Y/^P/^K line, ^R/^L repaint, ^G info; in its prompt ^U, ^G, ^L, ^V.
- **tmux**: prefix **C-b** (many users rebind to C-a, the GNU screen prefix); every tmux command is prefix + key.
- **Esc / Alt**: vim, emacs, readline all depend on Esc and on Alt arriving as an ESC prefix (Meta).

### 2.4 Terminal emulators' own shortcuts

| Emulator | Platform | Copy / Paste | New tab / Close tab / New window | Tab switch | Find | Zoom | Other |
|---|---|---|---|---|---|---|---|
| macOS Terminal | macOS | Cmd+C / Cmd+V | Cmd+T / Cmd+W / Cmd+N | **Ctrl+Tab / Ctrl+Shift+Tab** | Cmd+F, Cmd+G | Cmd++ / Cmd+- | **Cmd+K clear**, Cmd+L clear to mark, Cmd+D split, Cmd+Opt+O toggles "Option as Meta" |
| iTerm2 | macOS | Cmd (menu) | Cmd | Cmd | Cmd+F | Cmd | Left/Right Option: "Esc+" recommended for Meta; CSI-u reporting optional ("not recommended", prefers kitty protocol) |
| Warp | macOS / Linux | Cmd+C/V / **Ctrl+Shift+C/V** | Cmd+T / **Ctrl+Shift+T** | Cmd+1–9 / **Ctrl+1–9** | Cmd+F / Ctrl+Shift+F | – | Ctrl+L clear (to shell); Cmd+K clear blocks (mac); Cmd+P / Ctrl+Shift+P palette |
| GNOME Terminal | Linux | Ctrl+Shift+C/V | Ctrl+Shift+T / Ctrl+Shift+W / Ctrl+Shift+N | Ctrl+PgUp/PgDn, Alt+1–0 | Ctrl+Shift+F/G/H | Ctrl++ / Ctrl+- / Ctrl+0 | Ctrl+Shift+Q close window, F11 |
| GNOME Console | Linux | (overlay; unchecked) | Ctrl+Shift+T / Ctrl+Shift+W | – | – | menu | not configurable (issue 176) |
| Konsole | Linux | Ctrl+Shift+C/V | Ctrl+Shift+T / Ctrl+Shift+W / Ctrl+Shift+N | Shift+←/→ | Ctrl+Shift+F, F3 | Ctrl++ / Ctrl+- / Ctrl+0 | Ctrl+Shift+K clear+reset |
| kitty | Linux (macOS uses Cmd) | Ctrl+Shift+C/V | Ctrl+Shift+T / Ctrl+Shift+Q / Ctrl+Shift+Enter | (kitty_mod) | – | – | all via `kitty_mod` = Ctrl+Shift |
| WezTerm | both | Super+C/V **and** Ctrl+Shift+C/V | Super/Ctrl+Shift + T / W / N | **Ctrl+Tab**, Ctrl+PgUp/PgDn, Super/Ctrl+Shift+1–9 | Super/Ctrl+Shift+F | Ctrl and Super + / - / 0 | Super/Ctrl+Shift+K clear scrollback |
| Alacritty | both | Ctrl+Shift+C/V / Cmd+C/V | (no tabs); Cmd+N mac | – | Ctrl+Shift+F/B / Cmd+F/B | Ctrl or Cmd + = / - / 0 | Ctrl+L to shell; Cmd+K clear (mac) |

Pattern: **Linux emulators move their own actions to Ctrl+Shift** (exception: zoom stays on plain Ctrl, tab-switch uses Ctrl+PgUp/PgDn); **macOS emulators use Cmd** and leave Ctrl to the program, except Terminal.app's Ctrl+Tab. GNOME Terminal's stated rationale: browser-style shortcuts "clash with longstanding keyboard combos used by many terminal applications", e.g. Ctrl+T transposes; so it shifts Ctrl+T and Ctrl+W for consistency.

## 3. Overlaps

### 3.1 Linux (browser = Ctrl, terminal = Ctrl)

Plain Ctrl+letter: almost every letter is wanted by both.

| Key | Browser wants | Terminal wants | Severity |
|---|---|---|---|
| Ctrl+A | select all | line start; tmux/screen prefix; vim increment | high |
| Ctrl+B | Firefox bookmarks sidebar | char back; **tmux prefix**; vim/less page up | high |
| Ctrl+C | copy | **SIGINT** | critical |
| Ctrl+D | bookmark | **EOF**, delete char; vim/less half page | critical |
| Ctrl+E | address-bar search | line end; vim/less scroll | high |
| Ctrl+F | find | char forward; vim/less page down | high |
| Ctrl+G | find next | readline abort; nano help; less info | med |
| Ctrl+H | history | Backspace (^H) | high |
| Ctrl+J | Chrome downloads | LF (Enter) | high |
| Ctrl+K | search bar | kill line; nano cut | high |
| Ctrl+L | address bar | clear screen; redraw | high |
| Ctrl+M | Firefox mute | CR (Enter) | high |
| Ctrl+N | new window | next history; vim down/complete | high |
| Ctrl+O | open file | nano write; vim jump back | med |
| Ctrl+P | print | previous history; vim complete | high |
| Ctrl+Q | Firefox quit | XON; zsh push-line | med |
| Ctrl+R | reload | **reverse history search**; vim redo | critical |
| Ctrl+S | save page | XOFF / forward search; nano save | med |
| Ctrl+T | new tab | transpose; vim tag pop | high |
| Ctrl+U | view source | kill line; vim/less half page up | high |
| Ctrl+V | paste | literal next; vim block visual; nano page | high |
| Ctrl+W | **close tab** | **word erase**; **vim window prefix**; nano search | critical (destructive) |
| Ctrl+X | cut | readline/emacs prefix; nano exit; vim decrement | high |
| Ctrl+Y | (text-field redo; unchecked) | yank; DSUSP; vim scroll | med |
| Ctrl+Z | undo | **SIGTSTP** | critical |
| Ctrl+[ / Ctrl+] | Firefox back / forward | ESC / GS (telnet escape, vim tag) | high (Ctrl+[ = Esc) |
| Ctrl+- | zoom out | ^_ = undo (hterm confirms Ctrl-Minus sends ^_) | med |
| Ctrl++ / Ctrl+0 | zoom | none (no C0) | low; same as emulators |
| Ctrl+1–9 | select tab | none in C0; usable only via CSI-u | low |
| Ctrl+Tab / Ctrl+Shift+Tab | tab switch | none in C0 (Tab); vim/tmux via extended keys | low |
| Ctrl+PgUp/PgDn | tab switch | xterm sequences; rarely used | low; emulators agree with browser |
| Ctrl+F4 | close tab | rare | low |
| Ctrl+Shift+T / W / N | reopen tab / close window / incognito (Chrome) or reopen window (Firefox) | **emulator convention**: new tab / close tab / new window | med: same keys, different meaning |
| Ctrl+Shift+C / V | Firefox inspector / (paste plain text; unchecked for Chrome) | emulator copy / paste | med |
| Ctrl+Shift+F / G / K / Q | – / find previous / Firefox console / Firefox quit | emulator find / – / Konsole clear / GNOME Terminal close window | low–med |
| Ctrl+Shift+R / I / J / P / B / D / O / Del | browser functions | (none standard) | none for shell; only matter if bar adopts Ctrl+Shift |
| Alt+D | address bar | **M-d kill word** | high |
| Alt+F | Chrome menu | **M-f forward word** | high |
| Alt+← / Alt+→ | back / forward | word move in some shells/editors | med |
| Alt+1–9 | Firefox tab select | readline digit-argument; GNOME Terminal tab select | low |
| Alt+Home | Firefox home | rare | low |
| F5 / F6 / F11 / F12 / F3 | reload / focus cycle / full screen / devtools / find | htop, mc and other TUIs use F-keys | med |
| Esc | stop / close find | vim, readline Meta prefix | critical if taken |

### 3.2 macOS (browser = Cmd, terminal = Ctrl/Option)

Cmd+letter never reaches a shell in macOS terminals; programs only see Ctrl and Option. So Cmd vs Ctrl separates almost everything. Exactly where it does not:

| Key | Browser wants | Terminal wants | Note |
|---|---|---|---|
| **Ctrl+Tab / Ctrl+Shift+Tab** | Safari tab switch; Arc recent tabs | Terminal.app tab switch (same meaning); programs: Tab/no code | Chrome/Firefox use Cmd+Opt+arrows; low risk |
| **Ctrl+M** | Firefox mute | CR (Enter) | 1 browser only |
| Ctrl+F5, Ctrl+Return, Ctrl+Shift+PgUp/PgDn, Ctrl+←/→ | Chrome address bar / tab moves | Ctrl+←/→ word-move in some setups | Chrome only |
| **Option+letter** | none (macOS types special chars, e.g. Option+B) | **Meta**: M-b, M-f, M-d, M-., M-y | conflict is with macOS text input, not the browser; Terminal.app/iTerm2 make it a setting |
| Option+←/→ | word move in text fields | word move (Terminal.app) | same meaning |
| Opt+Home | Firefox home | – | low |
| **Cmd+K** | Firefox search bar; (Apple: add link in editors) | Terminal.app / iTerm2 / Alacritty **clear**; Warp clear blocks; VS Code keeps Cmd+K = clear in terminal | app-vs-app, depends on focus |
| Cmd+L | address bar | Terminal.app clear-to-mark | app-vs-app |
| Cmd+D | bookmark (Chrome/Firefox), Arc pin | **split pane** (Terminal.app, Warp) | app-vs-app |
| Cmd+F / Cmd+G | find in page | find in scrollback | same meaning, different target |
| Cmd+C / Cmd+V / Cmd+A | copy/paste/select page | copy/paste terminal selection | same meaning, different target |
| Cmd++ / Cmd+- / Cmd+0 | page zoom | font size | same meaning, different target |
| Cmd+T / W / N, Cmd+1–9, Cmd+Shift+[ / ] | tabs/windows | tabs/windows (Terminal, Warp, WezTerm) | same meaning |
| Cmd+R / Cmd+[ / ] | reload / back / forward | Wave: restart command / move tab | minor |
| Esc | stop / exit full screen | vim etc. | same as Linux |
| Ctrl+Space, Cmd+Space, Cmd+`, Cmd+Tab, Cmd+H/M/Q | OS-owned (input source, Spotlight, window/app switch) | – | must not be taken by either |

## 4. Resolution per overlap

### 4.1 Prior art (how others resolve the same clash)

- **VS Code integrated terminal**: when the terminal is focused, keys go to the shell *except* a hard-coded list of workbench commands (`terminal.integrated.commandsToSkipShell`, user-editable, `-cmd` removes one). `sendKeybindingsToShell` flips to "most keys to shell". Chords (Ctrl+K …) skip the shell by default (`allowChords`). Alt menu mnemonics are disabled in the terminal because Alt keys "are often important shell hotkeys" (`allowMnemonics`). Linux copy/paste = Ctrl+Shift+C/V; Ctrl+F goes to VS Code's find (removable from the skip list); Select All has no Linux default "as it may conflict with shell hotkeys"; on macOS Cmd+K = clear, so Cmd+K chords don't work in the terminal.
- **hterm / ChromeOS Terminal / Secure Shell**: in a browser *tab*, "Chrome blocks tab contents from getting access to" Ctrl+W/N/T; fix is "Open as Window" (dedicated window gets the keys). Per-key `keybindings` pref with actions `PASS` (to browser/OS), `DEFAULT` (terminal), `CANCEL`. Defaults: `ctrl-c-copy` false (Ctrl+C sends ^C, Ctrl+Shift+C copies; FAQ: Ctrl+C copies only when text is selected, non-mac), `ctrl-v-paste` false (Ctrl+Shift+V pastes), `ctrl-plus-minus-zero-zoom` true (if false, Ctrl+Shift+± zooms and Ctrl+- sends ^_), `pass-ctrl-number` / `pass-meta-number` / `pass-alt-number` null = autodetect by platform and window type.
- **Warp**: macOS Cmd for app actions; Linux Ctrl+Shift (T, C, V, F, P), but Ctrl+1–9 for tab select; Ctrl+L stays with the shell.
- **Wave Terminal** (legacy docs): Cmd on macOS, **Alt** on Linux/Windows, "because we generally try to reserve the Ctrl key" for terminal commands and system copy/paste. (Current docs page did not render; current defaults unchecked.)
- **GNOME Terminal / Konsole / kitty / WezTerm / Alacritty**: Ctrl+Shift on Linux; Cmd (Super) on macOS. WezTerm binds both Super and Ctrl+Shift for each action, plus Ctrl+Tab.
- **GNOME Console**: Ctrl+Shift+W closes a tab; a 43-beta bug made plain Ctrl+W close the window, reported as serious for Vim users (C-w window prefix); shortcuts not configurable.
- **JupyterLab / code-server** (browser-hosted terminals): code-server FAQ: "Many shortcuts will not work by default, since they'll be 'caught' by the browser"; fix = install as PWA or remap. JupyterLab Desktop: Ctrl+W can quit the app; mitigation is a quit-confirmation / `beforeunload` prompt for unsaved work. (No authoritative JupyterLab terminal routing doc found.)

Relevant to this project: Untitled Browser is a native host, like hterm's "Open as Window" or a PWA: no outer browser reserves keys, so the app decides routing. On Linux, WebKitGTK by default lets the GtkWindow handle accelerators *before* web content (WebKit bug 273780, comment 1); if an app shortcut is installed as a GTK accelerator on Ctrl+W, the terminal view will not see Ctrl+W unless routing is done manually. macOS menu key-equivalent ordering under wry: unchecked.

### 4.2 Per-overlap proposals

"Focus-routing" below = the key's meaning depends on whether a terminal view has focus. Each proposal is the Agent's own reasoning unless a source is named; none rests on a `WHY.md` principle (WHY.md not read for this study).

| Overlap | Proposed resolution | Reasoning | Alternative(s) |
|---|---|---|---|
| Linux Ctrl+C / D / Z / \ / R / W / U / K / A / E / L / T / N / P / B / F / H / J / M / V / X / Y / O / Q / S / G / [ / ] (all plain Ctrl+letter) | Terminal focused: send to the program. Page/bar focused: browser meaning. | Every Linux terminal emulator and VS Code do this; losing ^C/^D/^Z/^R/^W makes a shell unusable. | (a) Browser wins everywhere: simplest, breaks shell. (b) hterm-style per-key PASS list for users. |
| Linux app actions while terminal focused (new tab, close tab, new window, find, copy, paste, address bar) | Ctrl+Shift+T / W / N / F / C / V / L | GNOME Terminal, Konsole, kitty, WezTerm, Alacritty, Warp, VS Code (copy/paste), hterm all use Ctrl+Shift. | (a) Alt (Wave): collides with M-b/M-f/M-d and Alt+D/Alt+F. (b) Super: often taken by the desktop. (c) Ctrl+Shift everywhere, even in pages (see 5-C). |
| Linux Ctrl+Shift+T / W / N / C (browser meanings: reopen tab, close window, incognito, inspector) | Adopt the terminal-emulator meaning (new tab, close tab, new window, copy) **when terminal focused**; keep browser meaning in pages. | Terminal users expect emulator meaning; Ctrl+Shift+W "close window" vs "close tab" is the dangerous mismatch. | Make them mean the same everywhere (emulator meaning), giving up reopen-tab/close-window on those keys. |
| Linux Ctrl+C copy vs SIGINT | ^C to program; Ctrl+Shift+C copies. | hterm default and all Linux emulators. | hterm FAQ option: Ctrl+C copies only when a selection exists (surprising when a stale selection exists). |
| Linux Ctrl+Tab / Ctrl+Shift+Tab / Ctrl+PgUp / Ctrl+PgDn | App always (switch rows/views), even with terminal focused. | No C0 code; WezTerm and GNOME Terminal take these too; browsers agree. | Pass to program when CSI-u/kitty protocol is active (tmux/vim users). |
| Linux Ctrl+1–9 | App always (select row N). | No C0 code; Warp does this; hterm autodetects. | Alt+1–9 (GNOME Terminal); conflicts with readline digit-argument. |
| Linux Ctrl++ / Ctrl+0 / Ctrl+- | App zoom always (zoom terminal font in terminal, page in page). | All Linux emulators keep zoom on plain Ctrl; hterm default. Cost: Ctrl+- (^_ undo) lost. | hterm option: Ctrl+Shift+± zoom, Ctrl+- sends ^_. |
| Linux Alt+D / Alt+F / Alt+←/→ / Alt+1–9 | Terminal focused: send as Meta to program. | VS Code disables Alt mnemonics in terminal for this reason. | Browser wins (breaks M-d/M-f). |
| Linux F5 / F6 / F11 / F12 / F3 | F11 app always; others to program when terminal focused. | htop/mc need F-keys; GNOME Terminal keeps only F11. | Browser wins for all F-keys. |
| Esc | Always to the focused view (program or page). | vim/readline Meta prefix. | — |
| macOS Cmd+letter | App always. | Cmd never reaches programs in any macOS terminal. | — |
| macOS Ctrl+letter | Terminal focused: to program; page focused: page/WebKit (Cocoa text editing). | Matches Terminal.app/iTerm2; Cocoa fields already treat Ctrl as Emacs editing. | — |
| macOS Ctrl+Tab / Ctrl+Shift+Tab | App (next/prev row), all focus states. | Safari and Terminal.app both use it for tabs. | Cmd+Shift+] / [ only, giving Ctrl+Tab to programs. |
| macOS Option+letter | Terminal: Option as Meta by default (xterm.js `macOptionIsMeta`), with a setting to restore special characters. | Shell users need M-b/M-f/M-d; Terminal.app/iTerm2 expose it as a setting (iTerm2 recommends Esc+). | Default off (macOS norm, Terminal.app default): non-US layouts need Option to type characters. |
| macOS Cmd+K | Terminal focused: clear; page focused: focus address/search. | Terminal.app, iTerm2, Alacritty, VS Code convention. | Always address search (Firefox), lose clear. |
| macOS Cmd+L / Cmd+D / Cmd+F / Cmd+C/V/A / Cmd+±0 | Same keys, target follows focus (address bar / split? / find in scrollback / terminal selection / terminal font). | Same meaning both sides; only the target differs. | Cmd+L always address bar (browser-first). |
| OS-owned (Cmd+Space, Ctrl+Space, Cmd+`, Cmd+Tab, Cmd+H/M/Q; Linux desktop Super keys, Ctrl+Alt+T) | Never bind. | Owned by the OS / desktop. | — |

## 5. Overall approaches

| Approach | User: good | User: bad | Developer: good | Developer: bad |
|---|---|---|---|---|
| **A. Browser wins** (Ctrl/Cmd always app) | Same keys everywhere; matches browsers | Linux terminal loses ^C ^D ^R ^W ^T ^L…; effectively unusable for shells | One routing rule; GTK accelerators work as-is | Linux terminal feature is crippled; would need a "pass next key" escape |
| **B. Focus routing + platform convention** (macOS: Cmd = app, Ctrl/Option = terminal; Linux: in terminal plain Ctrl → program, app actions on Ctrl+Shift; in pages browser keys) | Matches every terminal emulator and VS Code; browser keys intact in pages | Linux shortcuts change with focus (Ctrl+T vs Ctrl+Shift+T); Ctrl+Shift+T/W/N mean different things by focus | Well-trodden; macOS nearly free | Must route keys before GTK accelerators fire (WebKitGTK default order); two keymaps on Linux to document and test |
| **C. One app modifier on Linux regardless of focus** (Ctrl+Shift for app actions everywhere, or Alt like Wave) | Consistent across focus; plain Ctrl always belongs to the view | Pages lose Ctrl+T/W/L muscle memory; Alt variant breaks Meta (M-b/M-f/M-d) | One keymap per platform | Diverges from both browsers and Linux tab conventions; Ctrl+Shift+T/W browser meanings lost |
| **D. B plus a configurable skip/pass list** (VS Code `commandsToSkipShell` / hterm `keybindings` PASS/DEFAULT) | Power users can fix their one key (e.g. tmux Ctrl+B, Ctrl+Tab) | Settings surface to learn | Escape hatch for edge cases | Config format, docs, and tests; a stable format outlives the change (decision needed) |

**Labelled recommendation (Agent's own reasoning, not a WHY.md principle):** B as the default, because it is the convention shared by every Linux terminal emulator surveyed, VS Code, Warp and hterm, and on macOS it costs almost nothing since Cmd never reaches programs. D can be added later without changing B's defaults. Open sub-decisions B leaves for the owner: meaning of Ctrl+Shift+T/W/N with a terminal focused, macOS Option-as-Meta default, whether Ctrl+Tab/Ctrl+1–9 stay app-owned in terminals, Cmd+K/Cmd+L in terminals. The owner rules.

---

Sources:
- https://support.google.com/chrome/answer/157179
- https://support.mozilla.org/en-US/kb/keyboard-shortcuts-perform-firefox-tasks-quickly
- https://support.apple.com/en-au/guide/safari/cpsh003/mac
- https://support.apple.com/102650
- https://resources.arc.net/hc/en-us/articles/20595231349911-Keyboard-Shortcuts
- https://support.apple.com/guide/terminal/trmlshtcts
- https://iterm2.com/documentation-preferences-profiles-keys.html
- https://docs.warp.dev/getting-started/keyboard-shortcuts
- https://help.gnome.org/gnome-terminal/adv-keyboard-shortcuts.html
- https://lists.gnome.org/archives/usability/2006-November/msg00007.html
- https://gitlab.gnome.org/GNOME/console/-/issues/176
- https://wiki.ubuntu.com/DesktopTeam/TestPlans/GNOMEConsole
- https://docs.kde.org/stable5/en/konsole/konsole/commandreference.html
- https://www.mankier.com/1/kitty
- https://wezterm.org/config/default-keys.html
- https://alacritty.org/config-alacritty-bindings.html
- https://www.gnu.org/s/bash/manual/html_node/Commands-For-Killing.html
- https://w3.pppl.gov/info/bash/Commands_For_Moving.html
- https://w3.pppl.gov/info/bash/Commands_For_History.html
- https://zsh.sourceforge.io/Doc/Release/Zsh-Line-Editor.html
- https://vimhelp.org/index.txt.html
- https://nano-editor.org/dist/v3/cheatsheet.html
- https://www.mankier.com/1/less
- https://man.openbsd.org/tmux
- https://pbxbook.com/other/ctrlcods.html
- https://ftp.gnu.org/old-gnu/Manuals/glibc/html_node/Signal-Characters.html
- https://ftp.gnu.org/old-gnu/Manuals/glibc/html_node/Editing-Characters.html
- https://ftp.gnu.org/old-gnu/Manuals/glibc/html_node/Start-Stop-Characters.html
- https://ftp.gnu.org/old-gnu/Manuals/glibc/html_node/Other-Special.html
- https://code.visualstudio.com/docs/terminal/advanced
- https://code.visualstudio.com/docs/terminal/basics
- https://chromium.googlesource.com/apps/libapps/+/hterm-1.74/nassh/doc/FAQ.md
- https://chromium.googlesource.com/apps/libapps/+/HEAD/hterm/docs/KeyboardBindings.md
- https://chromium.googlesource.com/apps/libapps/+/034ffa7abb98c6412a814dfed0851cb729f5b780/hterm/js/hterm_preference_manager.js
- https://legacydocs.waveterm.dev/reference/keyboard
- https://coder.com/docs/code-server/FAQ
- https://www.github.com/jupyterlab/jupyterlab-desktop/issues/822
- https://bugs.webkit.org/show_bug.cgi?id=273780

Evidence: checked by fetching the official docs above (via a summarising fetch tool, so exact wording is second-hand) for Chrome, Firefox, Safari, Arc, macOS text editing, Terminal.app, iTerm2 (Option key only), Warp, GNOME Terminal, Konsole, kitty (man page), WezTerm, Alacritty, bash readline (older manual pages for moving/history), zsh ZLE, vim, nano, less, tmux prefix, tty control characters, VS Code, hterm, Wave (legacy docs), code-server, JupyterLab Desktop, WebKitGTK accelerator order. Unchecked: Brave and Orion shortcuts (assumed Chromium/Safari-like); current Wave docs (page did not render); GNOME Console's full shortcut list; kitty on macOS; Chrome Ctrl+Shift+V/Ctrl+Shift+C (not in Chrome's page); browser text-field Ctrl+Y; xterm.js `attachCustomKeyEventHandler`/`macOptionIsMeta` semantics; how wry/tao on macOS orders menu key equivalents vs WKWebView; VS Code's default skip list contents. Nothing was tested in Untitled Browser itself; the project's WHY.md/HOW.md were not read.
