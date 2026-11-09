# Address: tests

These tests check both directions of `address.md`: how an engine URL is
split for display, and which typed text becomes which URL. They are the body
of the `tests` module inside `address`, so `super::*` is the address module.

```rust
use super::*;
```

## Display

`split` runs `display` and first checks its invariant, that the three parts
rejoin to exactly the URL, so every display test below checks it too.

```rust
fn split(url: &str) -> (String, String, String) {
    let d = display(url);
    assert_eq!(format!("{}{}{}", d.before, d.domain, d.after), url, "parts rejoin");
    (d.before, d.domain, d.after)
}
```

The registrable domain is emphasized, including under a multi-part public
suffix (`co.uk`) and with no path; a lookalike host shows the domain that
actually controls it.

```rust
#[test]
fn registrable_domain_is_emphasized() {
    assert_eq!(
        split("https://mail.example.com/inbox?x=1"),
        ("https://mail.".into(), "example.com".into(), "/inbox?x=1".into())
    );
    assert_eq!(
        split("https://www.bbc.co.uk/news"),
        ("https://www.".into(), "bbc.co.uk".into(), "/news".into())
    );
    assert_eq!(split("https://example.com"), ("https://".into(), "example.com".into(), "".into()));
}

#[test]
fn lookalike_hosts_show_who_controls_them() {
    let (_, domain, _) = split("https://paypal.com.login.evil.example/secure");
    assert_eq!(domain, "evil.example");
}
```

A name before an `@`, and a username and password, stay de-emphasized;
ports stay outside the emphasis.

```rust
#[test]
fn a_name_before_an_at_sign_is_not_the_domain() {
    assert_eq!(
        split("https://bank.example@evil.example/login"),
        ("https://bank.example@".into(), "evil.example".into(), "/login".into())
    );
    assert_eq!(
        split("https://u:p@www.example.com:8443/"),
        ("https://u:p@www.".into(), "example.com".into(), ":8443/".into())
    );
}

#[test]
fn ports_stay_outside_the_emphasis() {
    assert_eq!(
        split("https://app.example.com:8443/x"),
        ("https://app.".into(), "example.com".into(), ":8443/x".into())
    );
}
```

`localhost` and IP addresses are emphasized whole; URLs with no host, and
text that isn't a URL, are not emphasized at all.

```rust
#[test]
fn local_and_ip_hosts_are_emphasized_whole() {
    assert_eq!(
        split("http://localhost:5173/"),
        ("http://".into(), "localhost".into(), ":5173/".into())
    );
    assert_eq!(split("http://127.0.0.1:8000/a"), ("http://".into(), "127.0.0.1".into(), ":8000/a".into()));
    assert_eq!(split("http://[::1]:3000/"), ("http://".into(), "[::1]".into(), ":3000/".into()));
}

#[test]
fn urls_without_hosts_are_not_emphasized() {
    assert_eq!(split("about:blank"), ("about:blank".into(), "".into(), "".into()));
    assert_eq!(split("not a url"), ("not a url".into(), "".into(), "".into()));
}
```

## Typed input

Ordinary input: a name gets `https://`, local apps get `http://`, a typed
scheme is kept (including `http://` for a public host, which the policy will
refuse), and single words, text with spaces and empty text are not
addresses.

```rust
#[test]
fn typed_input_becomes_a_url() {
    assert_eq!(normalize_input("example.com").as_deref(), Some("https://example.com/"));
    assert_eq!(normalize_input("  example.com/a b ").as_deref(), None);
    assert_eq!(normalize_input("localhost:5173").as_deref(), Some("http://localhost:5173/"));
    assert_eq!(normalize_input("127.0.0.1:8000/x").as_deref(), Some("http://127.0.0.1:8000/x"));
    assert_eq!(normalize_input("https://example.com/x").as_deref(), Some("https://example.com/x"));
    assert_eq!(normalize_input("http://example.com").as_deref(), Some("http://example.com/"));
    assert_eq!(normalize_input("mailto:a@b.c").as_deref(), Some("mailto:a@b.c"));
    assert_eq!(normalize_input("hello").as_deref(), None);
    assert_eq!(normalize_input("hello world").as_deref(), None);
    assert_eq!(normalize_input("").as_deref(), None);
}
```

Numbers the URL parser would read as IPv4 addresses, and names with empty
labels or misplaced hyphens, are not addresses. A full IPv4 address, a
bracketed IPv6 loopback with a port, and a name with a trailing dot are.

```rust
#[test]
fn numbers_and_malformed_names_are_not_addresses() {
    for input in ["42", "1234", "2130706433", "1.2.3", "a.", "..", "-.-", ".example.com", "-x.example", "x-.example", "a.-b.example"] {
        assert_eq!(normalize_input(input), None, "{input}");
    }
    assert_eq!(normalize_input("192.168.1.1").as_deref(), Some("https://192.168.1.1/"));
    assert_eq!(normalize_input("[::1]:3000").as_deref(), Some("http://[::1]:3000/"));
    assert_eq!(normalize_input("example.com.").as_deref(), Some("https://example.com./"));
}
```

Typed credentials are kept, so the policy can refuse them with its own
reason; and a trailing dot falls outside the emphasized domain.

```rust
#[test]
fn credentials_in_input_are_kept_for_the_policy_to_refuse() {
    assert_eq!(normalize_input("user:pass@example.com").as_deref(), Some("https://user:pass@example.com/"));
}

#[test]
fn trailing_dot_hosts_emphasize_the_domain() {
    assert_eq!(
        split("https://www.example.com./x"),
        ("https://www.".into(), "example.com".into(), "./x".into())
    );
}
```
