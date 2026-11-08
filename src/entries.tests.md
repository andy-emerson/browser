# Entries: tests

These tests check the rules set out in `entries.md`: the file format, ids,
what launch shows, opening and keeping entries running, closing and deleting
and what replaces the shown entry, several terminals, typed URLs, and the
limits on titles and URLs. They are the body of the `tests` module inside
`entries`, so `super::*` is the entries module.

```rust
use super::*;
```

Most tests start from the same small navigator: a terminal, a page in a
folder, and a page at the top level. Its ids skip from `e2` to `e5`, so that
the id a new entry gets shows whether numbering continues from the highest id.

```rust
fn sample() -> Entries {
    Entries::from_toml(
        r#"
version = 1

[[entry]]
id = "e1"
title = "Terminal"
kind = "terminal"

[[entry]]
id = "e2"
title = "Notes app"
url = "http://localhost:5173/"
kind = "page"
folder = "Local"

[[entry]]
id = "e5"
title = "Docs"
url = "https://docs.example/"
kind = "page"
"#,
    )
    .unwrap()
}
```

## The file and ids

The sample file reads, writes back in the same order, and reads again to the
same list. A navigator that starts empty numbers its first entry `e1`, and a
loaded one continues after its highest id.

```rust
#[test]
fn the_file_round_trips_in_order() {
    let e = sample();
    let again = Entries::from_toml(&e.to_toml()).unwrap();
    assert_eq!(again.list(), e.list());
    assert_eq!(e.list().iter().map(|x| x.id.as_str()).collect::<Vec<_>>(), ["e1", "e2", "e5"]);
    assert!(e.to_toml().starts_with("version = 1"));
}

#[test]
fn a_fresh_navigator_numbers_from_one() {
    let mut e = Entries::default();
    e.launch();
    assert_eq!(e.list()[0].id, "e1");
}

#[test]
fn new_ids_never_repeat_old_ones() {
    let mut e = sample();
    let (id, _) = e.new_page();
    assert_eq!(id, "e6");
}
```

Text that isn't TOML, an unknown version, an unknown kind, an unknown key, a
repeated id and a malformed id are each reported as damaged. A file with a
version and no entries is a valid empty navigator.

```rust
#[test]
fn damaged_files_are_reported() {
    for text in [
        "not toml at all [",
        "version = 2",
        "version = 1\n[[entry]]\nid = \"e1\"\ntitle = \"x\"\nkind = \"spaceship\"",
        "version = 1\n[[entry]]\nid = \"e1\"\ntitle = \"x\"\nkind = \"page\"\nsurprise = 1",
        "version = 1\n[[entry]]\nid = \"e1\"\ntitle = \"a\"\nkind = \"page\"\n[[entry]]\nid = \"e1\"\ntitle = \"b\"\nkind = \"page\"",
        "version = 1\n[[entry]]\nid = \"../x\"\ntitle = \"a\"\nkind = \"page\"",
    ] {
        assert!(Entries::from_toml(text).is_err(), "{text:?}");
    }
    // An empty navigator is fine.
    assert!(Entries::from_toml("version = 1").unwrap().list().is_empty());
}
```

## Launch, showing and opening

Launch shows the first terminal, or makes one in an empty navigator. An entry
opens on its first click and stays open when another is shown, and clicking
the shown entry again changes nothing.

```rust
#[test]
fn launch_shows_a_terminal_and_makes_one_if_needed() {
    let mut e = sample();
    let fx = e.launch();
    assert_eq!(fx.show.as_deref(), Some("e1"));
    assert_eq!(fx.open, ["e1"]);
    let mut empty = Entries::from_toml("version = 1").unwrap();
    let fx = empty.launch();
    assert_eq!(empty.list().len(), 1);
    assert_eq!(empty.shown().unwrap().kind, Kind::Terminal);
    assert_eq!(fx.open, [empty.shown().unwrap().id.clone()]);
}

#[test]
fn entries_open_on_first_click_and_stay_open_when_hidden() {
    let mut e = sample();
    e.launch();
    assert!(!e.is_open("e2"));
    let fx = e.show("e2");
    assert_eq!(fx.open, ["e2"]);
    assert_eq!(fx.show.as_deref(), Some("e2"));
    let fx = e.show("e1");
    assert!(fx.open.is_empty() && fx.stop.is_empty());
    assert!(e.is_open("e2"), "hidden entries keep running");
    // Clicking the shown entry changes nothing.
    assert_eq!(e.show("e1"), Effects::default());
}
```

## Closing and deleting

Closing the shown entry stops it, keeps it listed, and shows the entry clicked
before it; clicking it again reopens it. Closing a hidden entry leaves what is
shown alone. Deleting removes the entry, and deleting the only terminal while
it is shown leaves a new terminal shown.

```rust
#[test]
fn closing_stops_and_keeps_the_entry_and_shows_the_one_before() {
    let mut e = sample();
    e.launch();
    e.show("e2");
    e.show("e5");
    let fx = e.close("e5");
    assert_eq!(fx.stop, ["e5"]);
    assert_eq!(fx.show.as_deref(), Some("e2"));
    assert!(e.get("e5").is_some());
    assert!(!e.is_open("e5"));
    // Clicking it again reopens it.
    assert_eq!(e.show("e5").open, ["e5"]);
}

#[test]
fn closing_a_hidden_entry_changes_what_is_shown_not_at_all() {
    let mut e = sample();
    e.launch();
    e.show("e2");
    e.show("e1");
    let fx = e.close("e2");
    assert_eq!(fx.stop, ["e2"]);
    assert_eq!(fx.show, None);
    assert_eq!(e.shown().unwrap().id, "e1");
}

#[test]
fn deleting_removes_the_entry() {
    let mut e = sample();
    e.launch();
    e.show("e2");
    let fx = e.delete("e2");
    assert_eq!(fx.stop, ["e2"]);
    assert!(e.get("e2").is_none());
    assert_eq!(e.shown().unwrap().id, "e1");
}

#[test]
fn deleting_the_last_shown_terminal_makes_a_new_one() {
    let mut e = Entries::from_toml("version = 1").unwrap();
    e.launch();
    let only = e.shown().unwrap().id.clone();
    let fx = e.delete(&only);
    assert_eq!(fx.stop, [only.clone()]);
    let t = e.shown().unwrap();
    assert_eq!(t.kind, Kind::Terminal);
    assert_ne!(t.id, only);
    assert_eq!(fx.open, [t.id.clone()]);
    assert!(!e.is_open(&only));
}
```

## Several terminals, typed URLs and new pages

A second terminal can be made beside the first, and is named "Terminal 2". A
URL typed over a terminal makes a new page with that URL (D33); typed over a
page, it goes to that page with no effects. New pages go to the end of the
list at the top level.

```rust
#[test]
fn there_can_be_several_terminals() {
    let mut e = sample();
    e.launch();
    let (t2, fx) = e.new_terminal();
    assert_eq!(fx.open, [t2.clone()]);
    assert_eq!(e.get(&t2).unwrap().title, "Terminal 2");
    assert_eq!(e.list().iter().filter(|x| x.kind == Kind::Terminal).count(), 2);
}

#[test]
fn a_url_typed_over_a_terminal_makes_a_new_page() {
    let mut e = sample();
    e.launch();
    let (id, fx) = e.typed("https://example.com/");
    assert_ne!(id, "e1");
    assert_eq!(e.get(&id).unwrap().kind, Kind::Page);
    assert_eq!(e.get(&id).unwrap().url, "https://example.com/");
    assert_eq!(fx.show.as_deref(), Some(id.as_str()));
    // Typed over a page, it navigates that page.
    let (same, fx) = e.typed("https://other.example/");
    assert_eq!(same, id);
    assert_eq!(fx, Effects::default());
}

#[test]
fn new_pages_go_to_the_top_level() {
    let mut e = sample();
    let (id, _) = e.new_page();
    assert_eq!(e.get(&id).unwrap().folder, "");
    assert_eq!(e.list().last().unwrap().id, id);
}
```

## What replaces a stopped entry

The tests in this group pin down `next_to_show` and its neighbours: closing
the only terminal shows a new one and never reopens the closed one; deleting
a hidden terminal leaves the shown page alone; after several closes, the most
recent click still running is shown; and a URL typed into a new empty page
goes to that page.

```rust
#[test]
fn closing_the_only_terminal_stops_it_and_shows_a_new_one() {
    let mut e = Entries::from_toml("version = 1").unwrap();
    e.launch();
    let fx = e.close("e1");
    assert_eq!(fx.stop, ["e1"]);
    assert!(!e.is_open("e1"), "a closed entry stays closed");
    let shown = e.shown().unwrap().id.clone();
    assert_ne!(shown, "e1");
    assert_eq!(fx.open, [shown]);
}

#[test]
fn deleting_a_hidden_last_terminal_keeps_what_is_shown() {
    let mut e = sample();
    e.launch();
    e.show("e2");
    let fx = e.delete("e1");
    assert_eq!(fx.stop, ["e1"]);
    assert_eq!(e.shown().unwrap().id, "e2");
}

#[test]
fn after_several_closes_the_most_recent_open_click_is_shown() {
    let mut e = sample();
    e.launch();
    e.show("e2");
    e.show("e5");
    e.show("e1");
    e.show("e5");
    e.close("e5");
    assert_eq!(e.shown().unwrap().id, "e1");
    e.close("e1");
    assert_eq!(e.shown().unwrap().id, "e2");
}

#[test]
fn a_url_typed_into_an_empty_new_page_goes_to_that_page() {
    let mut e = sample();
    let (id, _) = e.new_page();
    let (target, fx) = e.typed("https://example.com/");
    assert_eq!(target, id);
    assert_eq!(fx, Effects::default());
}
```

The setters ignore unknown ids.

```rust
#[test]
fn unknown_ids_are_not_updated() {
    let mut e = sample();
    assert!(!e.set_url("e99", "https://x/"));
    assert!(!e.set_title("e99", "x"));
}
```

With no other entry running, closing the only terminal shows a new terminal
rather than one of the pages that were never clicked. An entry whose view
failed to open is not chosen as the replacement.

```rust
#[test]
fn closing_the_only_terminal_shows_a_terminal_not_a_page() {
    // No other entry is open: a new terminal is shown, never a page
    // that wasn't clicked since launch.
    let mut e = sample();
    e.launch();
    let fx = e.close("e1");
    let shown = e.shown().unwrap();
    assert_eq!(shown.kind, Kind::Terminal);
    assert_ne!(shown.id, "e1");
    assert!(!e.is_open("e2") && !e.is_open("e5"));
    assert_eq!(fx.open, [shown.id.clone()]);
}

#[test]
fn an_entry_that_failed_to_open_is_not_shown_by_closing_another() {
    let mut e = sample();
    e.launch();
    e.show("e2");
    e.failed_to_open("e2");
    e.show("e5");
    let fx = e.close("e5");
    assert_eq!(e.shown().unwrap().id, "e1");
    assert!(fx.open.is_empty(), "{fx:?}");
}
```

## Limits on URLs and titles

A URL of exactly `MAX_URL` bytes is kept, and a long but ordinary one too.
Setting the URL an entry already has is no change. A URL longer than the
limit is refused. A long title, cut to the limit, counts as changed only the
first time.

```rust
#[test]
fn long_real_urls_are_kept() {
    let mut e = sample();
    let url = format!("https://x/{}", "a".repeat(MAX_URL - 10));
    assert_eq!(url.len(), MAX_URL);
    assert!(e.set_url("e2", &url));
    assert!(e.set_url("e5", &format!("https://x/{}", "b".repeat(4000))));
}

#[test]
fn setting_the_same_url_is_not_a_change() {
    let mut e = sample();
    assert!(e.set_url("e2", "https://new.example/"));
    assert!(!e.set_url("e2", "https://new.example/"), "no change, so nothing to save");
}

#[test]
fn overlong_urls_are_not_kept() {
    let mut e = sample();
    assert!(!e.set_url("e2", &format!("https://x/{}", "a".repeat(MAX_URL))));
}

#[test]
fn a_long_title_counts_as_changed_only_once() {
    let mut e = sample();
    let long = "x".repeat(500);
    assert!(e.set_title("e2", &long));
    assert!(!e.set_title("e2", &long));
}
```

## Names, retries and round trips

Terminal names use the smallest free number, so a deleted terminal's name is
given out again. An entry whose view failed to open opens again on the next
click.

```rust
#[test]
fn terminal_names_are_not_repeated() {
    let mut e = Entries::from_toml("version = 1").unwrap();
    e.launch();
    let (t2, _) = e.new_terminal();
    let (t3, _) = e.new_terminal();
    e.delete(&t2);
    let (t4, _) = e.new_terminal();
    assert_eq!(e.get(&t3).unwrap().title, "Terminal 3");
    assert_eq!(e.get(&t4).unwrap().title, "Terminal 2");
}

#[test]
fn a_failed_entry_is_retried_on_the_next_click() {
    let mut e = sample();
    e.launch();
    e.show("e2");
    e.failed_to_open("e2");
    e.show("e1");
    assert_eq!(e.show("e2").open, ["e2"]);
}
```

Changes made in a session (a new page, a URL, a deletion) survive writing and
reading the file, in order. Titles and URLs containing quotes, backslashes,
line breaks, TOML syntax, control characters and bidirectional marks survive
it too.

```rust
#[test]
fn changes_survive_the_file_in_order_with_folders() {
    let mut e = sample();
    e.launch();
    let (p, _) = e.new_page();
    e.set_url(&p, "https://new.example/");
    e.delete("e2");
    let again = Entries::from_toml(&e.to_toml()).unwrap();
    assert_eq!(again.list(), e.list());
    assert_eq!(again.list().iter().map(|x| x.id.as_str()).collect::<Vec<_>>(), ["e1", "e5", p.as_str()]);
}

#[test]
fn hostile_titles_and_urls_round_trip() {
    let mut e = sample();
    for t in ["\"quoted\" \\ back", "line\nbreak", "[[entry]]", "nul\u{0}esc\u{1b}", "'''", "\u{202e}rtl", "crlf\r\n"] {
        e.set_title("e2", t);
        e.set_url("e5", &format!("https://x/{t}"));
        let again = Entries::from_toml(&e.to_toml()).unwrap();
        assert_eq!(again.list(), e.list(), "{t:?}");
    }
}
```

Titles are trimmed, an empty one is ignored, and a long one is cut to 200
characters. Unknown ids change nothing, and `valid_id` accepts exactly the
format described in `entries.md`.

```rust
#[test]
fn titles_are_trimmed_and_bounded() {
    let mut e = sample();
    assert!(!e.set_title("e2", "   "));
    assert!(e.set_title("e2", &"x".repeat(500)));
    assert_eq!(e.get("e2").unwrap().title.len(), 200);
}

#[test]
fn unknown_ids_change_nothing() {
    let mut e = sample();
    assert_eq!(e.show("e99"), Effects::default());
    assert_eq!(e.delete("e99"), Effects::default());
    assert!(!valid_id("x1") && !valid_id("e") && !valid_id("e1a") && valid_id("e12"));
    assert!(!valid_id("e01") && !valid_id("e0") && !valid_id("e1234567890"));
}
```
