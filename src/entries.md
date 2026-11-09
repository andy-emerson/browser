# Entries: the navigator file, version 1

Before M3 the navigator was a list of entries, saved as `navigator.toml`
version 1 (D31). `rows` reads such a file through this module and turns
each entry into a row (D44); nothing writes version 1 any more.

An entry has an id, a title, a URL, its kind and its folder. The URL and
the folder may be left out of the file, and are then empty. A key the
format doesn't define makes the file damaged (`deny_unknown_fields`). The
kind and the id rule are those of `rows`; `rows.tests.md` names them through
this module, so they are re-exported.

```rust
use serde::Deserialize;

use crate::rows::Damaged;
pub use crate::rows::{valid_id, Kind};

#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Entry {
    pub id: String,
    pub title: String,
    #[serde(default)]
    pub url: String,
    pub kind: Kind,
    #[serde(default)]
    pub folder: String,
}
```

The file is the version and the entries, each an `[[entry]]` table; unknown
top-level keys are refused. Besides what serde checks, `from_toml` refuses
any version but 1, and an id that is malformed or used twice.

```rust
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct File {
    version: u32,
    #[serde(default, rename = "entry")]
    entries: Vec<Entry>,
}

#[derive(Debug)]
pub struct Entries {
    list: Vec<Entry>,
}

impl Entries {
    pub fn from_toml(text: &str) -> Result<Entries, Damaged> {
        let file: File = toml::from_str(text).map_err(|e| Damaged(e.message().to_string()))?;
        if file.version != 1 {
            return Err(Damaged(format!("unknown format version {}", file.version)));
        }
        let mut ids = std::collections::HashSet::new();
        for e in &file.entries {
            if !valid_id(&e.id) || !ids.insert(&e.id) {
                return Err(Damaged(format!("bad or repeated entry id {:?}", e.id)));
            }
        }
        Ok(Entries { list: file.entries })
    }

    pub fn list(&self) -> &[Entry] {
        &self.list
    }
}
```
