# Policy: tests

These tests pin down what `policy.md` says the browser itself refuses (D9,
D20), and which hosts count as local. They are the body of the `tests`
module inside `policy`, so `super::*` is the policy module.

```rust
use super::*;
```

## Shorthands

Two assertions that print the navigation when they fail, and one that
judges a URL's host.

```rust
fn allow(t: &str, typed: bool) {
    assert_eq!(check(t, typed), Decision::Allow, "{t} typed={typed}");
}
fn refuse(t: &str, typed: bool, r: Reason) {
    assert_eq!(check(t, typed), Decision::Refuse(r), "{t} typed={typed}");
}
fn local(u: &str) -> bool {
    Url::parse(u).unwrap().host().map_or(false, |h| is_local_network(&h))
}
```

## Plain HTTP

Plain HTTP is allowed to the local machine and the local network, typed or
navigated to by a page, and refused to public sites either way (D9). HTTPS
is allowed everywhere, local addresses included: going to a local page is
allowed (D20). This fails if plain HTTP is refused on the local network, or
allowed to a public site.

```rust
#[test]
fn plain_http_only_to_the_local_network() {
    for t in [
        "http://localhost:5173/",
        "http://127.0.0.1:8000/",
        "http://[::1]:3000/",
        "http://192.168.1.1/",
        "http://127.0.0.2/",
        "http://router/",
        "http://printer.local/",
    ] {
        allow(t, true);
        allow(t, false);
    }
    for t in ["http://example.com/", "http://172.32.0.1/", "http://127.example.com/"] {
        refuse(t, true, Reason::PlainHttp);
        refuse(t, false, Reason::PlainHttp);
    }
    for t in ["https://example.com/", "https://localhost:8443/", "https://192.168.1.1/", "https://10.0.0.5/"] {
        allow(t, true);
        allow(t, false);
    }
}
```

## Credentials, scripts and the rest

URLs carrying credentials are refused typed or not, including the lookalike
form with only a name before the `@`. A typed `javascript:` URL is refused;
a page's own runs in the page, so it is allowed. Text that is not a URL is
refused as unparseable. This fails if any of these refusals goes, or if a
page's `javascript:` link is refused.

```rust
#[test]
fn credentials_are_refused_typed_or_not() {
    refuse("https://user:pw@example.com/", true, Reason::Credentials);
    refuse("https://bank.example@evil.example/", false, Reason::Credentials);
    refuse("http://user@localhost:8080/", false, Reason::Credentials);
}

#[test]
fn a_typed_javascript_url_is_refused() {
    refuse("javascript:alert(1)", true, Reason::Script);
    refuse("JavaScript:alert(1)", true, Reason::Script);
    allow("javascript:alert(1)", false);
}

#[test]
fn garbage_is_refused() {
    refuse("not a url", true, Reason::Unparseable);
    refuse("", false, Reason::Unparseable);
}
```

What WebKit refuses by itself is left to it (D20), and a typed `file:` URL
opens: the check allows these, so that no code here repeats WebKit. This
fails if a refusal of WebKit's is added back here.

```rust
#[test]
fn what_webkit_refuses_is_left_to_it() {
    for t in [
        "file:///etc/passwd",
        "data:text/html,<h1>hi</h1>",
        "mailto:a@example.com",
        "about:blank",
        "about:srcdoc",
    ] {
        allow(t, false);
    }
    allow("file:///home/me/page.html", true);
}
```

## Which hosts are local

Every local form counts: loopback in its forms, the private, link-local,
unspecified and carrier-grade NAT ranges, IPv4-mapped local addresses,
unique-local and link-local IPv6, single-label names, and each local suffix,
in odd case and with a trailing dot. This fails if any local form is lost.

```rust
#[test]
fn local_network_in_every_form_is_local() {
    for t in [
        "https://localhost/",
        "https://LOCALHOST.:8443/",
        "https://127.0.0.2/",
        "https://[::1]/",
        "https://[::ffff:127.0.0.1]:8443/",
        "https://[::ffff:192.168.1.1]/",
        "https://[::]:8443/",
        "https://0.0.0.0:8080/",
        "https://10.0.0.5/",
        "https://172.16.0.1/",
        "https://172.31.255.255/",
        "https://192.168.1.1/",
        "https://169.254.1.1/",
        "https://100.64.0.1/",
        "https://100.127.255.1/",
        "https://[fd00::1]/",
        "https://[fe80::1]/",
        "https://router/",
        "https://ROUTER./",
        "https://foo.localhost.:8443/",
        "https://printer.local./",
        "https://nas.lan/",
        "https://db.internal/",
        "https://box.home.arpa/",
    ] {
        assert!(local(t), "{t} should be local");
    }
}
```

Addresses just outside the local ranges, and names that only begin like
local ones, are public. This fails if a range is drawn too wide.

```rust
#[test]
fn addresses_next_to_local_ranges_are_public() {
    for t in [
        "https://172.32.0.1/",
        "https://100.63.255.1/",
        "https://100.128.0.1/",
        "https://8.64.0.1/",
        "https://[fc::1]/",
        "https://[::ffff:8.8.8.8]/",
        "https://127.example.com/",
        "https://10.cdn.example/",
        "https://localhost.example/",
    ] {
        assert!(!local(t), "{t} should be public");
    }
}
```

`is_loopback` is narrower: only `localhost`, `127.0.0.1` and `[::1]` and
its mapped form. This fails if it widens to the whole local machine.

```rust
#[test]
fn loopback_is_the_usual_names_only() {
    let lb = |u: &str| is_loopback(&Url::parse(u).unwrap().host().unwrap());
    for t in ["http://localhost/", "http://LocalHost./", "http://127.0.0.1/", "http://[::1]/", "http://[::ffff:127.0.0.1]/"] {
        assert!(lb(t), "{t}");
    }
    for t in ["http://127.0.0.2/", "http://app.localhost/", "http://192.168.1.1/"] {
        assert!(!lb(t), "{t}");
    }
}
```
