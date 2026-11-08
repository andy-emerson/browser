//! The page navigator's entries: what they are, which is shown, and how
//! they are saved (WHY.md D25, D29–D33).
//!
//! Pure state: no views. The browser asks this model what to do and turns
//! the answers into views.
//!
//! - **Shown**: the entry clicked last (D29). M2 shows one at a time.
//! - **Open**: entries clicked since launch keep running when hidden (D30).
//!   Entries not opened since launch are not loaded.
//! - **Close** stops an entry and keeps it listed; **delete** removes it.
//!   An entry that ends by itself (a terminal whose shell ended) stops as on
//!   close, but nothing is opened or made to replace it, so nothing may be
//!   shown (D53).
//! - **Terminals**: there can be several (D32); at launch, one is made if
//!   none exists, and it is shown (D23).
//! - A URL typed while a terminal is shown makes a new page entry (D33).
//!
//! Saved as `navigator.toml` (D31): a version, then one `[[entry]]` block per
//! entry, in the user's order.

use std::collections::HashSet;

use serde::{Deserialize, Serialize};

pub const FORMAT_VERSION: u32 = 1;
/// Longest title kept, in characters, and longest URL kept, in bytes.
pub const MAX_TITLE_CHARS: usize = 200;
pub const MAX_URL: usize = 8 * 1024;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Kind {
    Page,
    Terminal,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Entry {
    pub id: String,
    pub title: String,
    #[serde(default)]
    pub url: String,
    pub kind: Kind,
    /// The folder the entry is in; empty for the top level.
    #[serde(default)]
    pub folder: String,
}

#[derive(Debug, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct File {
    version: u32,
    #[serde(default, rename = "entry")]
    entries: Vec<Entry>,
}

/// Why a navigator file couldn't be used.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Damaged(pub String);

/// What the browser should do to its views after a change.
#[derive(Debug, Clone, PartialEq, Eq, Default)]
pub struct Effects {
    /// Entries whose view must be created (first opened since launch, or
    /// reopened after being closed).
    pub open: Vec<String>,
    /// Entries whose view must be destroyed.
    pub stop: Vec<String>,
    /// The entry to show, if it changed.
    pub show: Option<String>,
}

#[derive(Debug, Default)]
pub struct Entries {
    list: Vec<Entry>,
    next: u64,
    shown: Option<String>,
    open: HashSet<String>,
    /// Clicks, most recent last, to find what to show after the shown entry
    /// closes.
    history: Vec<String>,
}

impl Entries {
    /// Reads `navigator.toml` text.
    pub fn from_toml(text: &str) -> Result<Entries, Damaged> {
        let file: File = toml::from_str(text).map_err(|e| Damaged(e.message().to_string()))?;
        if file.version != FORMAT_VERSION {
            return Err(Damaged(format!("unknown format version {}", file.version)));
        }
        let mut ids = HashSet::new();
        for e in &file.entries {
            if !valid_id(&e.id) || !ids.insert(e.id.clone()) {
                return Err(Damaged(format!("bad or repeated entry id {:?}", e.id)));
            }
        }
        let next = file.entries.iter().filter_map(|e| e.id[1..].parse::<u64>().ok()).max().map_or(1, |n| n + 1);
        Ok(Entries { list: file.entries, next, ..Default::default() })
    }

    /// Writes `navigator.toml` text.
    pub fn to_toml(&self) -> String {
        let file = File { version: FORMAT_VERSION, entries: self.list.clone() };
        toml::to_string(&file).expect("navigator serializes")
    }

    pub fn list(&self) -> &[Entry] {
        &self.list
    }

    pub fn get(&self, id: &str) -> Option<&Entry> {
        self.list.iter().find(|e| e.id == id)
    }

    pub fn shown(&self) -> Option<&Entry> {
        self.shown.as_deref().and_then(|id| self.get(id))
    }

    pub fn is_open(&self, id: &str) -> bool {
        self.open.contains(id)
    }

    fn new_id(&mut self) -> String {
        self.next = self.next.max(1);
        let id = format!("e{}", self.next);
        self.next += 1;
        id
    }

    fn add(&mut self, kind: Kind, title: &str, url: &str) -> String {
        let id = self.new_id();
        self.list.push(Entry { id: id.clone(), title: title.to_string(), url: url.to_string(), kind, folder: String::new() });
        id
    }

    /// At launch: makes a terminal if there is none, and shows the first.
    pub fn launch(&mut self) -> Effects {
        let terminal = match self.list.iter().find(|e| e.kind == Kind::Terminal) {
            Some(e) => e.id.clone(),
            None => {
                let title = self.terminal_title();
                self.add(Kind::Terminal, &title, "")
            }
        };
        self.show(&terminal)
    }

    /// Shows an entry (it was clicked). Opens it if it isn't running.
    pub fn show(&mut self, id: &str) -> Effects {
        let mut fx = Effects::default();
        if self.get(id).is_none() {
            return fx;
        }
        if self.open.insert(id.to_string()) {
            fx.open.push(id.to_string());
        }
        self.history.retain(|h| h != id);
        self.history.push(id.to_string());
        if self.shown.as_deref() != Some(id) {
            self.shown = Some(id.to_string());
            fx.show = Some(id.to_string());
        }
        fx
    }

    /// Makes an empty page entry at the top level and shows it.
    pub fn new_page(&mut self) -> (String, Effects) {
        let id = self.add(Kind::Page, "New page", "");
        let fx = self.show(&id);
        (id, fx)
    }

    /// Makes a terminal entry and shows it.
    pub fn new_terminal(&mut self) -> (String, Effects) {
        let title = self.terminal_title();
        let id = self.add(Kind::Terminal, &title, "");
        let fx = self.show(&id);
        (id, fx)
    }

    /// Where a typed URL goes: the shown page entry, or a new page entry when
    /// a terminal (or nothing) is shown (D33). Returns the entry and effects.
    pub fn typed(&mut self, url: &str) -> (String, Effects) {
        match self.shown() {
            Some(e) if e.kind == Kind::Page => (e.id.clone(), Effects::default()),
            _ => {
                let (id, fx) = self.new_page();
                self.set_url(&id, url);
                (id, fx)
            }
        }
    }

    /// Stops an entry and keeps it listed (the user closed it). If it was
    /// shown, the entry clicked before it is shown instead.
    pub fn close(&mut self, id: &str) -> Effects {
        self.stop(id, true)
    }

    /// Stops an entry that ended by itself, such as a terminal whose shell
    /// ended (D53), and keeps it listed. If it was shown, the most recent
    /// other open entry is shown instead, or nothing: nothing is opened or
    /// made to replace it.
    pub fn ended(&mut self, id: &str) -> Effects {
        self.stop(id, false)
    }

    /// `close` (`replace`) or `ended`.
    fn stop(&mut self, id: &str, replace: bool) -> Effects {
        let mut fx = Effects::default();
        if self.open.remove(id) {
            fx.stop.push(id.to_string());
        }
        self.history.retain(|h| h != id);
        if self.shown.as_deref() == Some(id) {
            self.shown = None;
            let next = if replace { Some(self.next_to_show(id)) } else { self.last_open(id) };
            if let Some(next) = next {
                let more = self.show(&next);
                fx.open.extend(more.open);
                fx.show = more.show;
            }
        }
        fx
    }

    /// Removes an entry from the navigator.
    pub fn delete(&mut self, id: &str) -> Effects {
        if self.get(id).is_none() {
            return Effects::default();
        }
        let fx = self.close(id);
        self.list.retain(|e| e.id != id);
        self.open.remove(id);
        self.history.retain(|h| h != id);
        // If the deleted entry was all there was to show, show a terminal (D23).
        if self.shown().is_none() {
            let mut more = self.launch();
            more.stop = fx.stop;
            return more;
        }
        fx
    }

    /// The entry to show after `leaving` stops: the most recent other click
    /// that is still open, else another terminal, else a new terminal. Never
    /// `leaving` itself: a closed entry stays closed.
    fn next_to_show(&mut self, leaving: &str) -> String {
        if let Some(prev) = self.last_open(leaving) {
            return prev;
        }
        match self.list.iter().find(|e| e.kind == Kind::Terminal && e.id != leaving) {
            Some(e) => e.id.clone(),
            None => {
                let title = self.terminal_title();
                self.add(Kind::Terminal, &title, "")
            }
        }
    }

    /// The most recent click other than `leaving` that is still open.
    fn last_open(&self, leaving: &str) -> Option<String> {
        self.history.iter().rev().find(|h| *h != leaving && self.open.contains(*h)).cloned()
    }

    /// "Terminal", or "Terminal N" with the smallest N not already used.
    fn terminal_title(&self) -> String {
        let used = |t: &str| self.list.iter().any(|e| e.title == t);
        if !used("Terminal") {
            return "Terminal".to_string();
        }
        (2..).map(|n| format!("Terminal {n}")).find(|t| !used(t)).expect("a free name")
    }

    /// The entry's view couldn't be built: it isn't running, so a later
    /// click tries again.
    pub fn failed_to_open(&mut self, id: &str) {
        self.open.remove(id);
    }

    pub fn set_url(&mut self, id: &str, url: &str) -> bool {
        if url.len() > MAX_URL {
            return false;
        }
        match self.list.iter_mut().find(|e| e.id == id) {
            Some(e) if e.url != url => {
                e.url = url.to_string();
                true
            }
            _ => false,
        }
    }

    pub fn set_title(&mut self, id: &str, title: &str) -> bool {
        let title: String = title.trim().chars().take(MAX_TITLE_CHARS).collect();
        match self.list.iter_mut().find(|e| e.id == id) {
            Some(e) if !title.is_empty() && e.title != title => {
                e.title = title;
                true
            }
            _ => false,
        }
    }
}

/// Entry ids are `e` followed by 1 to 9 digits, without a leading zero.
pub fn valid_id(id: &str) -> bool {
    let digits = id.strip_prefix('e').unwrap_or("");
    (1..=9).contains(&digits.len()) && digits.chars().all(|c| c.is_ascii_digit()) && !digits.starts_with('0')
}

#[cfg(test)]
mod tests {
    use super::*;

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

    #[test]
    fn unknown_ids_are_not_updated() {
        let mut e = sample();
        assert!(!e.set_url("e99", "https://x/"));
        assert!(!e.set_title("e99", "x"));
    }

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
}
