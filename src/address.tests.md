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
    assert_eq!(normalize_input("192.168.1.1").as_deref(), Some("http://192.168.1.1/"));
    assert_eq!(normalize_input("[::1]:3000").as_deref(), Some("http://[::1]:3000/"));
    assert_eq!(normalize_input("example.com.").as_deref(), Some("https://example.com./"));
}
```

A local-network address typed without a scheme gets `http://`, as other
browsers do: the devices there (routers, printers, NAS boxes) usually serve
plain HTTP, and D9 allows plain HTTP to them. That covers a private IPv4
address, a single-label name given with a port, and a name with a local
suffix. (A single word typed alone, such as `hello`, is still not an
address.)

```rust
#[test]
fn local_network_input_gets_http() {
    let mut wrong = Vec::new();
    for (input, want) in [
        ("192.168.77.1:8080/typed", "http://192.168.77.1:8080/typed"),
        ("10.0.0.5", "http://10.0.0.5/"),
        ("nas:8080/typed", "http://nas:8080/typed"),
        ("printer.local:8080/typed", "http://printer.local:8080/typed"),
        ("router.lan", "http://router.lan/"),
        ("box.home.arpa/admin", "http://box.home.arpa/admin"),
    ] {
        let got = normalize_input(input);
        if got.as_deref() != Some(want) {
            wrong.push(format!("{input} -> {got:?}, want {want}"));
        }
    }
    assert!(wrong.is_empty(), "{wrong:#?}");
}
```

A public name or address typed without a scheme still gets `https://`.

```rust
#[test]
fn public_input_without_a_scheme_gets_https() {
    for (input, want) in [
        ("example.com", "https://example.com/"),
        ("public.test:8443/typed", "https://public.test:8443/typed"),
        ("8.8.8.8", "https://8.8.8.8/"),
    ] {
        assert_eq!(normalize_input(input).as_deref(), Some(want), "{input}");
    }
}
```

Typed credentials are kept, so the policy can refuse them with its own
reason.

```rust
#[test]
fn credentials_in_input_are_kept_for_the_policy_to_refuse() {
    assert_eq!(normalize_input("user:pass@example.com").as_deref(), Some("https://user:pass@example.com/"));
}
```

An `@` after the host, in the path, query or fragment, is part of the
address, not credentials: such text is an address of the site before the
`@`, with that path, and its host is never the text after the `@`. Each
case is checked twice: the URL as a whole, and the host the URL parser
reads from it, so a URL that kept the text but moved the host can't pass.
`a.example/@evil.example` is the hostile form: what follows the `@` looks
like a host and must not become one. A typed scheme and typed credentials
still work as before alongside such a path, and the controls show that a
single word before the `/` is still not an address, so these cases pass
only because the host before the `@` is read.

```rust
fn host_of(url: &str) -> String {
    url::Url::parse(url).ok().and_then(|u| u.host_str().map(str::to_string)).unwrap_or_default()
}

#[test]
fn an_at_sign_after_the_host_is_part_of_the_address() {
    for (input, want, host) in [
        ("youtube.com/@channel", "https://youtube.com/@channel", "youtube.com"),
        ("medium.com/@writer/post", "https://medium.com/@writer/post", "medium.com"),
        ("https://example.com/a@b", "https://example.com/a@b", "example.com"),
        ("example.com/?q=a@b", "https://example.com/?q=a@b", "example.com"),
        ("example.com/a@b", "https://example.com/a@b", "example.com"),
        ("example.com#x@y", "https://example.com/#x@y", "example.com"),
        ("a.example/@evil.example", "https://a.example/@evil.example", "a.example"),
        ("a.example/x@evil.example/y", "https://a.example/x@evil.example/y", "a.example"),
        ("localhost:3000/@me", "http://localhost:3000/@me", "localhost"),
    ] {
        let got = normalize_input(input);
        assert_eq!(got.as_deref(), Some(want), "{input}");
        assert_eq!(host_of(got.as_deref().unwrap_or("")), host, "host of {input}");
    }
}

#[test]
fn credentials_before_the_host_are_still_credentials_beside_an_at_in_the_path() {
    let got = normalize_input("user:pass@example.com/@channel");
    assert_eq!(got.as_deref(), Some("https://user:pass@example.com/@channel"));
    let parsed = url::Url::parse(got.as_deref().unwrap()).unwrap();
    assert_eq!((parsed.username(), parsed.password(), parsed.host_str()), ("user", Some("pass"), Some("example.com")));
    // And the policy still refuses it for its credentials.
    assert_eq!(
        crate::policy::check(got.as_deref().unwrap(), true),
        crate::policy::Decision::Refuse(crate::policy::Reason::Credentials)
    );
}

#[test]
fn a_single_word_before_an_at_path_is_still_not_an_address() {
    for input in ["hello/@channel", "hello/?q=a@b.example", "hello#a@b.example"] {
        assert_eq!(normalize_input(input), None, "{input}");
    }
}
```

A trailing dot falls outside the emphasized domain.

```rust
#[test]
fn trailing_dot_hosts_emphasize_the_domain() {
    assert_eq!(
        split("https://www.example.com./x"),
        ("https://www.".into(), "example.com".into(), "./x".into())
    );
}
```

A backslash before an `@` is read as the URL parser and the engine read it,
as a `/`: `hello\@evil.example` is `hello/@evil.example`, and
`a.example\@evil.example` is `a.example/@evil.example`. So the host is the
text before the `\`, and the text after the `@` is only a path. Each is
checked against its `/` form, which the tests above pin. The `/` forms are
also checked to differ from each other (one is an address, one isn't), so
the comparison isn't between two results that are always the same.
`a.example\@1.2.3` is the case where taking the host from after the `@`
would refuse an address the `/` form accepts.

```rust
#[test]
fn a_backslash_before_an_at_is_read_as_a_slash() {
    // Control: the forms compared give different results, and the
    // hostile one is pinned above.
    assert_eq!(normalize_input("hello/@evil.example"), None, "control");
    assert_eq!(
        normalize_input("a.example/@evil.example").as_deref(),
        Some("https://a.example/@evil.example"),
        "control"
    );
    let differ: Vec<_> = [
        ("hello\\@evil.example", "hello/@evil.example"),
        ("a.example\\@evil.example", "a.example/@evil.example"),
        ("a.example\\@1.2.3", "a.example/@1.2.3"),
    ]
    .into_iter()
    .map(|(backslash, slash)| (backslash, normalize_input(backslash), normalize_input(slash)))
    .filter(|(_, b, s)| b != s)
    .collect();
    assert!(differ.is_empty(), "read differently from the / form (input, got, / form gives): {differ:?}");
}
```
