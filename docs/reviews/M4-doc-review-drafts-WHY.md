# WHY.md changes for the M4 doc review (draft, not recorded; for the Human's approval)

## New entries

### D158. Scroll anchoring, and pointer anchoring over what you'd click
- **Question:** D127 holds what's under the pointer still. Engines now have scroll anchoring of their own (Chrome 56, Firefox 66, Safari 27, per caniuse), which holds what you're reading. When the two disagree (content inserted between the line you read and a resting pointer), which wins?
- **Options:** (1) The pointer always wins. (2) The pointer wins only over something clickable. (3) The pointer wins only if it moved recently. (4) The engine's alone, with the click guard.
- **Decision** (the Human, 2026-11-18): 2. Every page keeps the engine's scroll anchoring, untouched. While the pointer rests on something clickable (a link, a button, a field, an element with a click handler), what's under it is held still: the engine's anchoring runs, and ours corrects whatever it leaves. Anywhere else, the engine's alone. One record, set when the pointer stops: the point and the element at it; if the element goes, the anchor is re-found from the point. D127's feature is named pointer anchoring.
- **Why:** Resting on a control suggests a click; on text, reading. The click guard (D135, D140) blocks any click after a change under the pointer, so a wrong guess costs comfort, never a misclick. Over 1: an idle pointer doesn't disturb reading. Over 3: no arbitrary time. Over 4: keeps the feature. The engine can't be told its anchor, and switching it off would change styles the page can see, so both run; the spec applies the engine's adjustment before any script reads layout, so ours measures after it.
- **Principles:** Familiarity (the engine's feature where it has one), Security, Simplicity.
- **Reopen trigger:** on either engine, a page scrolled from the top shows a double jump, the pointed element moves, or the next click fails after an insertion: fall back to pointer anchoring alone, as built in M4.
- **Changes:** D127; the code-review proposal CA-P4 (A replaced).

### D159. When a dialog ends
- **Question:** A dialog on macOS (D152) can outlive what asked for it: an alert over a page the user has left, or a sign-in box for an abandoned load. When does each end?
- **Options for page dialogs (alert, confirm, prompt):** (A) when the new page commits or the page's process ends; (B) also when a navigation starts (Reload, Back, Forward, a typed address), but not when a load fails.
- **Decision** (the Human, 2026-11-18): B. Page dialogs end when a navigation starts in their view, when a new page commits, or when the page's process ends; a failed load leaves them. A sign-in box ends with its load: at the start of another navigation, a failure, the commit, or the process end. An ended dialog is answered as cancelled, once.
- **Why:** A page's dialog holds its web process, so under A a navigation the user starts could wait behind it and the browser look stuck (only cross-site loads, in a new process, would go ahead). Safari and Chrome close a page's dialogs when you navigate away. A page that stays (its load failed, or became a download) keeps its dialogs.
- **Principles:** Familiarity.
- **Changes:** D152.

### D160. Download from the link menu on macOS
- **Question:** On macOS, WebKit's own Download Linked File (and Download Image, Download Media) start a download announced only through a private call; nobody answers it, so WebKit cancels it and the item does nothing.
- **Options:** (A) answer the private call; (D) leave the dead item; (E) replace the items with our own using public API only (iCab's documented technique); (F) remove the items.
- **Decision** (the Human, 2026-11-18): E. Our items keep WebKit's titles and places. Choosing one triggers WebKit's own "Open … in New Window" item, so WebKit asks the public new-window call with the address; we start a download of it instead, judged by the request policy (D20) like a clicked link, and followed like any download. A download item without its partner is removed, so the menu never shows a dead item.
- **Why:** A works but rests on a call Apple may change without notice and the App Store refuses. D leaves an item users would think broken. F loses a familiar item. E uses public calls and documented labels only; if WebKit renames its items, ours don't appear and nothing breaks.
- **Principles:** Familiarity, Security (no private API; the request policy holds).
- **Reopen trigger:** Apple makes the call public, or the Mac check shows the menu's request isn't of type "other".
- **Changes:** D142.

### D161. No system bus on Linux (to discuss with the Human; not ruled)
- As built: with no system bus, or once it is lost, the browser runs on with wake checks off; launch checks still run.

## Rewritten entries

- **D127**, title: "Pointer anchoring: what's under the pointer stays still" (was "our own scroll anchoring"); add "Changed by: D158."
- **D142**, decision: "…the right-click menu is WebKit's own, except on macOS its download items, which are ours (D160)…"; drop "Changing the menu on macOS would mean reaching into wry's view class" from Why (no longer true).
- **D152**, the password: the code keeps a sign-in password for the view, until the view goes (a trust flip, D154, or a row unloaded and reloaded asks again), not until quit. **Question for the Human:** keep the code's rule (and reword D152), or make it last until quit as D152 says (G28)?

## Principles' evidence lists

- Familiarity gains D158, D159, D160; Security gains D158, D160; Simplicity gains D158.
