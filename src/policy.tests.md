# Policy: tests

These tests pin down the request policy described in `policy.md`, one rule of
D20 at a time. They are the body of the `tests` module inside `policy`, so
`super::*` is the policy module.

```rust
use super::*;
```

## Shorthands

The three kinds of request, two typical initiators (a public page, and a
local app served from `localhost`), and two assertions that print the
request when they fail.

```rust
const USER: Kind = Kind::TopLevel { user_initiated: true };
const PAGE_NAV: Kind = Kind::TopLevel { user_initiated: false };
const SUB: Kind = Kind::Subresource;
const PUBLIC: Option<&str> = Some("https://public.example/page");
const LOCAL_APP: Option<&str> = Some("http://localhost:5173/");

fn allow(t: &str, k: Kind, i: Option<&str>) {
    assert_eq!(classify(t, k, i), Decision::Allow, "{t} {k:?} from {i:?}");
}
fn refuse(t: &str, k: Kind, i: Option<&str>, r: Reason) {
    assert_eq!(classify(t, k, i), Decision::Refuse(r), "{t} {k:?} from {i:?}");
}
```

## HTTPS pages and local apps

An HTTPS page on a public host is allowed for every kind of request.

```rust
#[test]
fn https_page_the_user_asked_for_is_allowed() {
    allow("https://example.com/", USER, None);
    allow("https://example.com/", USER, PUBLIC);
    allow("https://other.example/", PAGE_NAV, PUBLIC);
    allow("https://cdn.example/x.js", SUB, PUBLIC);
}
```

Local apps, at each of the three loopback hosts, may be opened over plain
HTTP; their own requests back to the local machine (scripts, the
WebSocket a development server uses for reloading, an API on another port)
and their navigations within themselves are allowed.

```rust
#[test]
fn local_apps_may_use_plain_http_and_websockets() {
    for t in ["http://localhost:5173/", "http://127.0.0.1:8000/", "http://[::1]:3000/"] {
        allow(t, USER, None);
        allow(t, USER, PUBLIC);
    }
    allow("http://localhost:5173/app.js", SUB, LOCAL_APP);
    allow("ws://localhost:5173/hmr", SUB, LOCAL_APP);
    allow("http://127.0.0.1:9000/api", SUB, LOCAL_APP);
    allow("http://localhost:5173/next", PAGE_NAV, LOCAL_APP);
}
```

Plain HTTP anywhere else is refused: from a public page, from a local app,
and even when typed, for LAN devices and for loopback addresses other than
`127.0.0.1`.

```rust
#[test]
fn other_plain_http_is_refused() {
    refuse("http://example.com/", USER, None, Reason::PlainHttp);
    refuse("http://example.com/img.png", SUB, PUBLIC, Reason::PlainHttp);
    refuse("ws://example.com/socket", SUB, PUBLIC, Reason::PlainHttp);
    refuse("http://example.com/x", SUB, LOCAL_APP, Reason::PlainHttp);
    refuse("http://192.168.1.1/", USER, None, Reason::PlainHttp);
    refuse("http://127.0.0.2/", USER, None, Reason::PlainHttp);
}
```

## The local network

A public page may not reach the local machine or the local network, by
subresource or by navigation, over any scheme. The user may still go there
themselves, and `172.32.x.x`, just past the private `172.16/12` range, is
public.

```rust
#[test]
fn public_pages_may_not_reach_the_local_network() {
    refuse("http://localhost:8080/", SUB, PUBLIC, Reason::LocalFromPublic);
    refuse("ws://localhost:8080/", SUB, PUBLIC, Reason::LocalFromPublic);
    refuse("http://localhost:8080/", PAGE_NAV, PUBLIC, Reason::LocalFromPublic);
    refuse("https://192.168.1.1/admin", SUB, PUBLIC, Reason::LocalFromPublic);
    refuse("https://10.0.0.5/", PAGE_NAV, PUBLIC, Reason::LocalFromPublic);
    refuse("https://printer.local/", SUB, PUBLIC, Reason::LocalFromPublic);
    refuse("https://[fd00::1]/", SUB, PUBLIC, Reason::LocalFromPublic);
    refuse("https://172.20.0.1/", SUB, PUBLIC, Reason::LocalFromPublic);
    allow("https://192.168.1.1/", USER, PUBLIC);
    allow("https://172.32.0.1/", SUB, PUBLIC);
}
```

Local hosts written in unusual forms are still local: IPv4-mapped IPv6,
the unspecified addresses, trailing dots, single-label names and each local
suffix. Names that only look local at a glance, because they begin with
`127.` or `10.`, are public.

```rust
#[test]
fn local_network_in_unusual_forms_is_still_local() {
    for t in [
        "https://[::ffff:127.0.0.1]:8443/",
        "https://[::ffff:192.168.1.1]/",
        "https://[::]:8443/",
        "https://localhost.:8443/",
        "https://foo.localhost.:8443/",
        "https://printer.local./",
        "https://router/",
        "https://nas.lan/",
        "https://db.internal/",
        "https://box.home.arpa/",
        "https://0.0.0.0:8080/",
    ] {
        refuse(t, SUB, PUBLIC, Reason::LocalFromPublic);
    }
    allow("https://127.example.com/", SUB, PUBLIC);
    allow("https://10.cdn.example/", SUB, PUBLIC);
}
```

A device's page may load its own files and navigate within itself, but may
not reach other devices.

```rust
#[test]
fn a_device_page_the_user_opened_may_load_its_own_files() {
    let device = Some("https://192.168.1.1/");
    allow("https://192.168.1.1/style.css", SUB, device);
    allow("https://192.168.1.1/next", PAGE_NAV, device);
    refuse("https://192.168.1.2/x", SUB, device, Reason::LocalFromPublic);
}
```

A local app may reach its own machine but not the LAN.

```rust
#[test]
fn local_apps_may_not_reach_the_lan() {
    refuse("https://192.168.1.1/", SUB, LOCAL_APP, Reason::LocalFromPublic);
    refuse("https://192.168.1.1/", PAGE_NAV, LOCAL_APP, Reason::LocalFromPublic);
}
```

An initiator with no host, one that doesn't parse, or none at all, never
opens the local network.

```rust
#[test]
fn unusual_initiators_do_not_open_the_local_network() {
    for i in ["about:blank", "data:text/html,x", "blob:https://e.example/1", "garbage"] {
        refuse("https://192.168.1.1/", SUB, Some(i), Reason::LocalFromPublic);
    }
    refuse("https://192.168.1.1/", SUB, None, Reason::LocalFromPublic);
}
```

The loopback-to-loopback exception holds over HTTPS and `wss:` too, but only
for `127.0.0.1`, not the rest of `127.0.0.0/8`.

```rust
#[test]
fn local_apps_may_reach_the_local_machine_over_https_too() {
    allow("https://localhost:8443/", SUB, LOCAL_APP);
    allow("wss://localhost:8443/", SUB, LOCAL_APP);
    allow("https://127.0.0.1:8443/", PAGE_NAV, LOCAL_APP);
    refuse("https://127.0.0.2/", SUB, LOCAL_APP, Reason::LocalFromPublic);
    refuse("https://127.0.0.2/", SUB, PUBLIC, Reason::LocalFromPublic);
}
```

A local app is recognised whichever loopback form its page's URL uses.

```rust
#[test]
fn local_apps_are_recognised_in_every_loopback_form() {
    for i in ["http://[::1]:3000/", "http://LOCALHOST.:3000/", "http://[::ffff:127.0.0.1]/"] {
        allow("http://localhost:1/", SUB, Some(i));
    }
}
```

"Same host" ignores the port, letter case and a trailing dot.

```rust
#[test]
fn same_host_ignores_port_case_and_trailing_dot() {
    allow("https://192.168.1.1:8443/", SUB, Some("https://192.168.1.1/"));
    allow("https://Printer.Local./x", SUB, Some("https://printer.local/"));
}
```

The edges of the carrier-grade NAT range, `100.64.0.0/10`: addresses just
outside it are public, and its last block is local. Then the start of that
range, link-local IPv4 and link-local IPv6 are each refused from public
pages.

```rust
#[test]
fn addresses_next_to_local_ranges_are_public() {
    for t in ["https://100.63.255.1/", "https://100.128.0.1/", "https://8.64.0.1/", "https://101.100.0.1/"] {
        allow(t, SUB, PUBLIC);
    }
    refuse("https://100.127.255.1/", SUB, PUBLIC, Reason::LocalFromPublic);
}

#[test]
fn every_local_range_is_refused_from_public_pages() {
    for t in ["https://100.64.0.1/", "https://169.254.1.1/", "https://[fe80::1]/"] {
        refuse(t, SUB, PUBLIC, Reason::LocalFromPublic);
    }
}
```

## Schemes

`blob:` URLs may be loaded by a page but not navigated to; frames may start
as `about:blank` or `about:srcdoc`.

```rust
#[test]
fn blob_urls_are_page_content_not_destinations() {
    refuse("blob:https://e.example/1", USER, None, Reason::DataOrJavascript);
    refuse("blob:https://e.example/1", PAGE_NAV, PUBLIC, Reason::DataOrJavascript);
    allow("blob:https://e.example/1", SUB, PUBLIC);
}

#[test]
fn frames_may_start_blank_or_from_srcdoc() {
    allow("about:blank", PAGE_NAV, PUBLIC);
    allow("about:srcdoc", PAGE_NAV, PUBLIC);
}
```

`file:` is refused, typed or loaded; so are schemes that launch other apps,
and `ftp:`.

```rust
#[test]
fn file_urls_are_refused() {
    refuse("file:///etc/passwd", USER, None, Reason::File);
    refuse("file:///etc/passwd", SUB, PUBLIC, Reason::File);
}

#[test]
fn schemes_that_launch_other_apps_are_refused() {
    for t in ["mailto:a@example.com", "tel:123", "zoommtg://x", "vscode://file/x", "ftp://example.com/"] {
        refuse(t, PAGE_NAV, PUBLIC, Reason::OtherScheme);
        refuse(t, USER, None, Reason::OtherScheme);
    }
}
```

`data:` is refused as a page, even when typed, but allowed as an inline
image; `javascript:` is refused as both.

```rust
#[test]
fn top_level_data_and_javascript_urls_are_refused() {
    refuse("data:text/html,<h1>hi</h1>", PAGE_NAV, PUBLIC, Reason::DataOrJavascript);
    refuse("data:text/html,<h1>hi</h1>", USER, None, Reason::DataOrJavascript);
    refuse("javascript:alert(1)", USER, None, Reason::DataOrJavascript);
    refuse("javascript:alert(1)", SUB, PUBLIC, Reason::DataOrJavascript);
    allow("data:image/png;base64,AAAA", SUB, PUBLIC);
}
```

## Credentials, garbage and `about:`

Credentials are refused in every kind of request, including the lookalike
form with a name before the `@`; text that is not a URL is refused as
unparseable; and of `about:` pages, `about:blank` is allowed and the others
refused.

```rust
#[test]
fn urls_carrying_credentials_are_refused() {
    refuse("https://user:pw@example.com/", USER, None, Reason::Credentials);
    refuse("https://bank.example@evil.example/", PAGE_NAV, PUBLIC, Reason::Credentials);
    refuse("https://user@example.com/img", SUB, PUBLIC, Reason::Credentials);
}

#[test]
fn garbage_is_refused() {
    refuse("not a url", USER, None, Reason::Unparseable);
    refuse("", USER, None, Reason::Unparseable);
}

#[test]
fn about_blank_only() {
    allow("about:blank", USER, None);
    refuse("about:config", USER, None, Reason::OtherScheme);
}
```
