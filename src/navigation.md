# Navigation: the page showing, and the user's navigation

Each content view has a `Navigator` (not to be confused with the rows the
user sees, `rows::Navigator`), shared by `main.rs` and the view's engine
callbacks in `views.rs`. It judges nothing: every navigation is checked by
`policy::check` alone, the same whoever started it (D20). It keeps two
things the browser needs to know about a view:

- **The committed page**: the document actually showing. The address field
  shows it (D8), so a URL still loading, or one that was refused, is never
  shown as if it were the page (`main.rs`, `shown_url`). It is updated from
  inside the engine's commit callback.
- **The mark of a navigation the user started**: an address typed, back,
  forward or reload, or a saved page selected. When the next load commits,
  the mark says the commit is most likely the user's, and `main.rs` saves
  the rows' navigator then (D58). The first commit of a view is always taken
  as the user's: nothing has loaded yet, so nothing but the user can have
  started it.

The mark isn't ended by time (D57), since no clock says how long the engine
takes. It ends at the next commit, when the user stops the load, and, on
Linux, when the engine reports that the main frame's load failed. macOS
reports no failure, so there a load that fails leaves the mark until the
next commit. Either way a mark left over only makes the next commit save the
navigator, as the user's action would have; a page's own commit with no mark
waits for the next save.

```rust
#[derive(Default)]
pub struct Navigator {
    committed: Option<String>,
    user: bool,
}
```

`committed` gives the page showing, if any. `user_started` sets the mark,
and `cancel` clears it, for a stopped or failed load.

```rust
impl Navigator {
    pub fn committed(&self) -> Option<&str> {
        self.committed.as_deref()
    }

    pub fn user_started(&mut self) {
        self.user = true;
    }

    pub fn cancel(&mut self) {
        self.user = false;
    }
```

When a load commits, its URL is the page showing, and the mark is used up.
`commit` returns whether the commit is taken as the user's: the mark was
set, or this is the view's first commit. A page's own navigation that
commits while the user's is still pending is reported as the user's too;
the caller only saves the navigator for it, which is harmless.

```rust
    pub fn commit(&mut self, url: &str) -> bool {
        let first = self.committed.is_none();
        self.committed = Some(url.to_string());
        std::mem::take(&mut self.user) || first
    }
}
```
