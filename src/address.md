# Address: the address field's two directions

The address field in the navigation bar works in two directions, and this
module holds the text handling for both.

- **Out, for display.** The field shows the URL the engine reports for the
  shown page, never one a page supplies (D8), with the registrable domain
  emphasized and the rest de-emphasized (D35). `display` splits the URL into
  those three runs of text; `main.rs` sends them to the navigation bar's page.
- **In, from typing.** When the user types an address and presses Enter,
  `normalize_input` turns the text into a URL to load, or says it isn't an
  address at all. `main.rs` then checks the URL with the request policy, as
  a navigation the user asked for, before loading it.

Both are plain functions on strings, tested directly (the tests are in
`address.tests.md`).

```rust
use url::{Host, Url};
```

## Display

A URL for display is three runs of text: `domain` is emphasized, `before`
and `after` are de-emphasized. Joined, they are exactly the URL, character
for character. That is the invariant everything below protects: the field
must show the engine's URL as it is, so splitting it may only add emphasis,
never change, drop or reorder text.

```rust
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Display {
    pub before: String,
    pub domain: String,
    pub after: String,
}
```

`display` emphasizes the registrable domain, as Chrome does (D35): in
`https://mail.example.com/inbox` it is `example.com`, and in
`https://www.bbc.co.uk/` it is `bbc.co.uk`. The registrable domain is the
part of the host that someone registered, and so shows who controls the
page. A lookalike host such as `paypal.com.login.evil.example` puts a
familiar name in front of it, and emphasis on `evil.example` shows what it
hides. The public suffix list, which says where registrable domains begin,
comes from the `psl` crate.

The emphasis has to land on the URL's own text, so the function first finds
where the host is in that text. It parses the URL to learn the host, then
looks for it in the original: after `scheme://`, inside the authority (up to
the first `/`, `?` or `#`), and after the last `@`, so that a name before an
`@` (`https://bank.example@evil.example/`) is never taken for the host. The
search ignores ASCII letter case; lowercasing ASCII doesn't change byte
lengths, so a position found in the lowercased text is valid in the
original.

Whenever this can't be done, the whole URL is shown de-emphasized, with an
empty domain: when it doesn't parse, when it has no host (`about:blank`,
`data:`), when it has no `://`, and when the parsed host isn't in the text
as written, which can happen if the parser rewrote it (for example a Unicode
name into its ASCII form). De-emphasizing everything is the safe failure: it
emphasizes nothing that might be wrong.

```rust
pub fn display(url: &str) -> Display {
    let whole = || Display { before: url.to_string(), domain: String::new(), after: String::new() };
    let Ok(parsed) = Url::parse(url) else { return whole() };
    let Some(host_str) = parsed.host_str() else { return whole() };
    let Some(scheme_end) = url.find("://").map(|i| i + 3) else { return whole() };
    let rest = &url[scheme_end..];
    let authority_end = rest.find(['/', '?', '#']).unwrap_or(rest.len());
    let authority = &rest[..authority_end];
    let host_start_in_auth = authority.rfind('@').map_or(0, |i| i + 1);
    let Some(host_pos) = authority[host_start_in_auth..].to_ascii_lowercase().find(&host_str.to_ascii_lowercase())
    else {
        return whole();
    };
    let host_start = scheme_end + host_start_in_auth + host_pos;
    let host_end = host_start + host_str.len();
```

With the host found, the emphasized part is chosen. A trailing dot is part of
the host's text but not of its domain, so it is left out of the emphasis and
falls into `after` (a host that is only a dot keeps it). For a name, the
emphasis is its registrable domain; when there is none, as for `localhost`,
a single-label name or a bare public suffix, it is the whole host. For an IP
address it is the whole host, brackets included for IPv6. A port is outside
the host, so it is never emphasized.

The registrable domain is always the tail of the host, so it ends where the
host ends and starts its own length before that. The three runs are then cut
from the original text, so letter case is shown as the engine reported it.

```rust
    let dot = usize::from(host_str.ends_with('.') && host_str.len() > 1);
    let host_end = host_end - dot;
    let bare = &host_str[..host_str.len() - dot];
    let emphasized = match parsed.host() {
        Some(Host::Domain(_)) => psl::domain_str(bare).unwrap_or(bare),
        _ => bare,
    };
    let domain_start = host_end - emphasized.len();
    Display {
        before: url[..domain_start].to_string(),
        domain: url[domain_start..host_end].to_string(),
        after: url[host_end..].to_string(),
    }
}
```

## Typed input

`normalize_input` turns what the user typed into a URL to load, or `None` if
it isn't an address. v1 has no search, so text that isn't an address is not
sent anywhere; it is simply not loaded.

This function only shapes the text. It doesn't decide whether the URL may be
loaded: a scheme is kept as typed, and a URL with credentials is kept with
them, because the request policy (D9, D20) decides on those itself, and when
it refuses, the navigation bar tells the user why.

Surrounding whitespace is trimmed. Text that is empty, or has whitespace
inside it, is not an address.

The first question is whether the text starts with a scheme. Text with a
colon and an `@` may start with a scheme (`mailto:a@b.c`) or with a username
and password (`user:pass@host`). It is read as starting with credentials,
and so as having no scheme, when both of these hold:

- it has an `@` before the first `/`, `\`, `?` or `#` (an `@` after one of
  those is in the path, query or fragment, and is part of the address, as in
  `youtube.com/@channel`; a `\` counts as a `/`, because the URL parser and
  the engine read it as one in a web address); and
- it has a colon, and the text before the first colon is not one of the
  schemes known to take an `@` after it (`AT_SCHEMES`), and the text after
  that colon doesn't start with `//`.

`user@example.com:8080` passes this test too, which is harmless: it has no
scheme either.

Otherwise, it has a scheme when the part before the first colon has the
form of one (a letter, then letters, digits, `+`, `-` or `.`) and what follows
the colon doesn't start with a digit. The digit test is what keeps
`localhost:3000` and `example.com:8443` a host and port rather than a
scheme. A text with a scheme is parsed as it is, and returned in the
parser's standard form.

```rust
pub fn normalize_input(input: &str) -> Option<String> {
    let input = input.trim();
    if input.is_empty() || input.contains(char::is_whitespace) {
        return None;
    }
    const AT_SCHEMES: &[&str] = &["mailto", "sms", "tel", "xmpp", "data", "javascript", "about", "blob", "file"];
    let authority = input.split(['/', '\\', '?', '#']).next().unwrap_or("");
    let credentials_first = authority.contains('@')
        && input.split_once(':').map_or(false, |(s, rest)| {
            !rest.starts_with("//") && !AT_SCHEMES.contains(&s.to_ascii_lowercase().as_str())
        });
    let has_scheme = !credentials_first
        && input.split_once(':').map_or(false, |(s, rest)| {
            !s.is_empty()
                && s.chars().all(|c| c.is_ascii_alphanumeric() || "+-.".contains(c))
                && s.chars().next().map_or(false, |c| c.is_ascii_alphabetic())
                && !rest.chars().next().map_or(false, |c| c.is_ascii_digit())
        });
    if has_scheme {
        return Url::parse(input).ok().map(|u| u.to_string());
    }
```

Without a scheme, the text is parsed as if it followed `http://`, to read
its host the way the engine would. Text that doesn't parse that way, or has
no host, is not an address. A loopback host (by `policy::is_loopback`) is a
local app.

The parsed host isn't enough to judge whether the text looks like an
address, because the URL parser is generous: it reads `42`, `1.2.3` and
`2130706433` as IPv4 addresses. So the host is also cut out of the text as
typed: up to the first `/`, `\`, `?` or `#`, then after the last `@` in
that part, and then without its port, noting whether one was typed. (A
bracketed IPv6 host is cut at its `]` instead, since its colons are not a
port.) The `@` is searched for only
before the path, query and fragment, so in `a.example/@evil.example` the
typed host is `a.example`, and the text after the `@` is only a path. The
URL parser, given `http://` and the same text, ends the host at the same
characters, a `\` included, so the host checked here is the host the parsed
URL has: in `a.example\@evil.example` both are `a.example`.

The typed host, without a trailing dot, is split into labels. It looks like
an address when:

- it is a bracketed IPv6 address; or
- no label is empty or starts or ends with `-`, and
  - for an IPv4 host, it was typed as exactly four numbers;
  - for a name, it is a loopback name, a single label typed with a port
    (an intranet name such as `nas:8080`), or it has more than one label and
    some letter in it.

So a single word such as `hello`, or an intranet name such as `router`, is
not an address when typed alone; it has to be typed with a port or a
scheme. An IPv6
host can only come from brackets, so the `Ipv6` arm, reached only without
them, is never true.

```rust
    let local = Url::parse(&format!("http://{input}")).ok()?;
    let host = local.host()?;
    let loopback = crate::policy::is_loopback(&host);
    let typed_host = authority.rsplit_once('@').map_or(authority, |(_, h)| h);
    let (typed_host, with_port) = if typed_host.starts_with('[') {
        (typed_host.split(']').next().unwrap_or(""), typed_host.contains("]:"))
    } else {
        (typed_host.split(':').next().unwrap_or(""), typed_host.contains(':'))
    };
    let labels: Vec<&str> = typed_host.trim_end_matches('.').split('.').collect();
    let well_formed = !labels.iter().any(|l| l.is_empty() || l.starts_with('-') || l.ends_with('-'));
    let looks_like_host = typed_host.starts_with('[')
        || (well_formed
            && match host {
                Host::Ipv4(_) => labels.len() == 4 && labels.iter().all(|l| l.chars().all(|c| c.is_ascii_digit())),
                Host::Ipv6(_) => false,
                Host::Domain(_) => {
                    loopback
                        || (labels.len() == 1 && with_port)
                        || (labels.len() > 1 && labels.iter().any(|l| l.chars().any(|c| c.is_ascii_alphabetic())))
                }
            });
    if !looks_like_host {
        return None;
    }
```

Finally the scheme is chosen. An address on the local machine or the
local network (by `policy::is_local_network`) gets `http://`, as in other
browsers: local apps, routers, printers and NAS boxes mostly serve plain
HTTP, and D9 allows it to them. Everything else, every public site, gets
`https://`.

```rust
    if crate::policy::is_local_network(&host) {
        return Some(local.to_string());
    }
    Url::parse(&format!("https://{input}")).ok().map(|u| u.to_string())
}
```
