# W2 milestone plan: the Sidebar and the address field (draft for the Human)

Draft, 2026-11-28 (overnight, the Agent). Nothing in it is approved. It is the planning phase's steps 2–3, written ahead so the morning can start with rulings.

## Step 2: what W2 depends on and what gates it
- **Depends on:** W0, done (M6 is on `main`, `cb86573`).
- **Gates in HOW:** G31 (bookmarks).
- **Decisions the graph doesn't record yet, found here:** where new lanes go (D43's reopen trigger, which has been met); what the queue is (D18, "a future feature"); the search engines offered (this freezes `settings.toml`'s format); how autofill is shown and taken; where remote suggestions come from.

## A recommendation first: split W2 in two
W2 as drafted is likely more than two days. **Recommended:**
- **W2a, the address field:** search and autofill.
- **W2b, the Sidebar:** where new lanes go, the queue, bookmarks.

The two parts share no code. W2a is ungated apart from its own small questions below, so it can start first.

## Step 3: options for each decision
Users are modelled as people who know Safari and Chrome. The Human is the user here too.

### Q1 (W2a). The engines offered in the Search setting
| Option | User | Developer |
|---|---|---|
| (a) A fixed list: Brave (default), DuckDuckGo, Google, Bing | Familiar; Safari offers a fixed list | One field holding a name from the list |
| (b) The list plus a custom URL template | Covers any engine, Kagi too | A typed template needs checks (HTTPS, a `%s`); one more field |
| (c) Brave only | No choice | Nothing to store |

**Recommend (a).** Safari's model; it adds no checks for a typed template. Custom can come later with no format break if the field stays a name.

### Q2 (W2a). How autofill shows
| Option | User | Developer |
|---|---|---|
| (a) A list under the field (local matches, then the search line), with the top match completed inline in the field (Safari, Chrome) | What everyone knows; ↑↓, Enter, Esc, Tab | A panel view over the page, as the downloads panel is; the field's inline completion |
| (b) The list only, no inline completion | Simpler; slightly slower to use | No inline completion to get right |
| (c) Inline completion only | Minimal; hides the other matches | No panel |

**Recommend (a).** Familiarity. The panel follows the existing panel pattern (D172).

### Q3 (W2a). Remote suggestions (the trust member D215 named)
Brave's suggest API needs a subscription key, and whether a keyless endpoint may be used is **unchecked**. Options: (a) defer remote suggestions until a source is confirmed, building local suggestions only; (b) Brave's API with a key we hold, which costs money and holds a secret in a shipped app; (c) another engine's open suggest endpoint for remote suggestions only, which leaks keystrokes to a second company.

**Recommend (a).** W2a ships local autofill. The member "search suggestions" is added to the trust switch when a source exists.

### Q4 (W2b). Where new lanes go (reopens D43's placement)
Today New, a typed address with nothing selected, and a favorite or history item each add a loose lane after the last loose lane. A page opened from a page goes right after its opener.

| Option | User | Developer |
|---|---|---|
| (a) As now | Predictable; the list grows downward | Nothing to build |
| (b) Right after the selected lane, in its section | Chrome and Arc put new tabs next to what you're doing | A small change to `push`; sections get the lane |
| (c) At the top | Arc's "new tabs on top" | A small change; opposite of the opener rule |

**Recommend (b).** It keeps related lanes together and fits sections. With nothing selected, it falls back to (a).

### Q5 (W2b). The queue (D18)
| Option | User | Developer |
|---|---|---|
| (a) Drop it: Favorites, with sections, cover saving for later | Nothing new to learn | Nothing to build |
| (b) A "Later" section in Favorites whose items leave when opened | Reading later, with no new tab | A flag on a section |
| (c) A fourth Sidebar tab, Queue | A clear place for it | A tab, a file and messages |

**Recommend (a)**, on Minimalism: D18 said it serves reading later rather than running apps. **(b)** if you want it.

### Q6 (W2b). Bookmarks (G31)
| Option | User | Developer |
|---|---|---|
| (a) Close G31: Favorites are the bookmarks (pages and lanes, in sections) | One place, as Safari's Favorites are bookmarks | Nothing to build |
| (b) (a) plus importing bookmarks from Safari, Chrome or Firefox into Favorites | Moving over is easy | An HTML-bookmarks reader, files from outside (untrusted input) |
| (c) A separate Bookmarks tab | Two lists to learn | A second store |

**Recommend (a)**; (b) can be its own later item.

## Step 6 (sketch, once ruled): W2a's tasks
| # | Claim | Evidence |
|---|---|---|
| 1 | The address-or-search rule (D215) as a pure function, with the search URL built from the chosen engine | Unit tests: spaces, no dot, `localhost`, IPs, schemes, ports, Unicode |
| 2 | The Search setting in Settings and `settings.toml` (a bad value falls back alone) | Unit tests; a scenario |
| 3 | Local suggestions: history (only what's recorded), favorites and open lanes, ranked, sent to the panel | Unit tests of the ranking; nothing leaves the machine (a scenario with a network log) |
| 4 | The panel under the field, with keys and inline completion, on both systems | Scenarios; Mac steps |
| 5 | Docs and the manual-check steps | Review |

W2b's tasks wait on Q4–Q6.
