# Navigation: tests

These tests play the engine's part: they mark the user's navigations,
commit pages and cancel loads, and check what the navigator reports. They
are the body of the `tests` module inside `navigation`, so `super::*` is
that module.

```rust
use super::*;
```

## The committed page

A new navigator has no page; a commit makes its URL the page showing, and
the next commit replaces it. This fails if a commit stops recording its URL.

```rust
#[test]
fn the_committed_page_is_the_last_commit() {
    let mut n = Navigator::default();
    assert_eq!(n.committed(), None);
    n.commit("https://a.example/");
    n.commit("https://b.example/");
    assert_eq!(n.committed(), Some("https://b.example/"));
}
```

## The user's mark

The first commit is the user's, since nothing had loaded; after it, a commit
is the user's only when the mark was set, and the mark is used up by it.
This fails if the mark outlives the commit (every later page commit would
save) or isn't reported (the user's commit wouldn't save, D58).

```rust
#[test]
fn a_commit_is_the_users_when_marked_or_first() {
    let mut n = Navigator::default();
    assert!(n.commit("https://a.example/"), "the first commit");
    assert!(!n.commit("https://b.example/"), "a page's own commit");
    n.user_started();
    assert!(n.commit("https://c.example/"), "the user's commit");
    assert!(!n.commit("https://d.example/"), "the mark was used up");
}
```

A stopped or failed load clears the mark, so the page's next commit isn't
taken as the user's. This fails if `cancel` leaves the mark.

```rust
#[test]
fn cancel_clears_the_mark() {
    let mut n = Navigator::default();
    n.commit("https://a.example/");
    n.user_started();
    n.cancel();
    assert!(!n.commit("https://b.example/"));
}
```
