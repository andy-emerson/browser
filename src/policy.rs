//! The request policy for content views (WHY.md D20).
//!
//! Default by trust: content views get the page the user asked for over
//! HTTPS, and everything else is refused unless listed here. Local apps on the
//! local machine (`localhost`, `127.0.0.1`, `[::1]`) may use plain HTTP and
//! WebSockets, including requests back to the local machine; they stay
//! untrusted.
//!
//! `classify` is the single source of truth. Top-level navigations are
//! checked with it directly; subresources are refused by WebKit content rules
//! generated from the same lists in `content_rules`.

use url::{Host, Url};

/// What kind of request is being checked.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Kind {
    /// A navigation of the content view's main frame.
    TopLevel {
        /// True when the user typed the address (or no page is loaded yet).
        user_initiated: bool,
    },
    /// A request made by a page: an image, script, fetch, WebSocket, frame…
    Subresource,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Reason {
    Unparseable,
    Credentials,
    File,
    DataOrJavascript,
    OtherScheme,
    PlainHttp,
    LocalFromPublic,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Decision {
    Allow,
    Refuse(Reason),
}

/// Hosts a local app may be served from over plain HTTP.
pub fn is_loopback(host: &Host<&str>) -> bool {
    match host {
        Host::Domain(d) => d.eq_ignore_ascii_case("localhost"),
        Host::Ipv4(ip) => ip.octets() == [127, 0, 0, 1],
        Host::Ipv6(ip) => ip.is_loopback(),
    }
}

/// Hosts on the local machine or local network. Public pages may not reach
/// these (D20).
pub fn is_local_network(host: &Host<&str>) -> bool {
    if is_loopback(host) {
        return true;
    }
    match host {
        Host::Domain(d) => {
            let d = d.to_ascii_lowercase();
            d.ends_with(".localhost") || d == "local" || d.ends_with(".local")
        }
        Host::Ipv4(ip) => {
            let o = ip.octets();
            ip.is_loopback()
                || ip.is_private()
                || ip.is_link_local()
                || ip.is_unspecified()
                || (o[0] == 100 && (64..128).contains(&o[1])) // carrier-grade NAT
        }
        Host::Ipv6(ip) => {
            let s = ip.segments();
            ip.is_unspecified()
                || (s[0] & 0xfe00) == 0xfc00 // unique local
                || (s[0] & 0xffc0) == 0xfe80 // link local
                || ip.to_ipv4_mapped().map_or(false, |v4| {
                    is_local_network(&Host::Ipv4(v4))
                })
        }
    }
}

fn host_of(url: &Url) -> Option<Host<&str>> {
    url.host()
}

fn is_loopback_url(url: &Url) -> bool {
    host_of(url).map_or(false, |h| is_loopback(&h))
}

/// Classifies a request from a content view.
///
/// `initiator` is the URL of the page making the request (for a top-level
/// navigation, the page being navigated away from), if any.
pub fn classify(target: &str, kind: Kind, initiator: Option<&str>) -> Decision {
    let Ok(url) = Url::parse(target) else {
        return Decision::Refuse(Reason::Unparseable);
    };
    if !url.username().is_empty() || url.password().is_some() {
        return Decision::Refuse(Reason::Credentials);
    }
    let initiator = initiator.and_then(|i| Url::parse(i).ok());
    // A page is "public" unless it is a local app; no initiator means the
    // user is starting fresh.
    let from_local_app = initiator.as_ref().map_or(false, is_loopback_url);
    let from_public = initiator
        .as_ref()
        .map_or(false, |i| matches!(i.scheme(), "http" | "https") && !is_loopback_url(i));
    let user = matches!(kind, Kind::TopLevel { user_initiated: true });

    match url.scheme() {
        "about" => {
            if url.as_str() == "about:blank" {
                Decision::Allow
            } else {
                Decision::Refuse(Reason::OtherScheme)
            }
        }
        "data" | "javascript" | "blob" => match kind {
            // Inline images, generated media and the like are part of a page.
            Kind::Subresource if url.scheme() != "javascript" => Decision::Allow,
            _ => Decision::Refuse(Reason::DataOrJavascript),
        },
        "file" => Decision::Refuse(Reason::File),
        "https" | "wss" => {
            let local = host_of(&url).map_or(false, |h| is_local_network(&h));
            if local && from_public && !user {
                Decision::Refuse(Reason::LocalFromPublic)
            } else {
                Decision::Allow
            }
        }
        "http" | "ws" => {
            if !is_loopback_url(&url) {
                return Decision::Refuse(Reason::PlainHttp);
            }
            match kind {
                Kind::TopLevel { .. } if user || from_local_app || initiator.is_none() => {
                    Decision::Allow
                }
                Kind::Subresource if from_local_app => Decision::Allow,
                _ => Decision::Refuse(Reason::LocalFromPublic),
            }
        }
        _ => Decision::Refuse(Reason::OtherScheme),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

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

    #[test]
    fn https_page_the_user_asked_for_is_allowed() {
        allow("https://example.com/", USER, None);
        allow("https://example.com/", USER, PUBLIC);
        allow("https://other.example/", PAGE_NAV, PUBLIC);
        allow("https://cdn.example/x.js", SUB, PUBLIC);
    }

    #[test]
    fn local_apps_may_use_plain_http_and_websockets() {
        for t in ["http://localhost:5173/", "http://127.0.0.1:8000/", "http://[::1]:3000/"] {
            allow(t, USER, None);
            allow(t, USER, PUBLIC);
        }
        // A local app's own requests back to the local machine.
        allow("http://localhost:5173/app.js", SUB, LOCAL_APP);
        allow("ws://localhost:5173/hmr", SUB, LOCAL_APP);
        allow("http://127.0.0.1:9000/api", SUB, LOCAL_APP);
        // A local app navigating within itself.
        allow("http://localhost:5173/next", PAGE_NAV, LOCAL_APP);
    }

    #[test]
    fn other_plain_http_is_refused() {
        refuse("http://example.com/", USER, None, Reason::PlainHttp);
        refuse("http://example.com/img.png", SUB, PUBLIC, Reason::PlainHttp);
        refuse("ws://example.com/socket", SUB, PUBLIC, Reason::PlainHttp);
        // A local app may not reach plain HTTP elsewhere.
        refuse("http://example.com/x", SUB, LOCAL_APP, Reason::PlainHttp);
        // LAN devices are not local apps: plain HTTP is refused even when typed.
        refuse("http://192.168.1.1/", USER, None, Reason::PlainHttp);
        refuse("http://127.0.0.2/", USER, None, Reason::PlainHttp);
    }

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
        // The user may still go there themselves.
        allow("https://192.168.1.1/", USER, PUBLIC);
        // 172.32.x.x is public.
        allow("https://172.32.0.1/", SUB, PUBLIC);
    }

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

    #[test]
    fn top_level_data_and_javascript_urls_are_refused() {
        refuse("data:text/html,<h1>hi</h1>", PAGE_NAV, PUBLIC, Reason::DataOrJavascript);
        refuse("data:text/html,<h1>hi</h1>", USER, None, Reason::DataOrJavascript);
        refuse("javascript:alert(1)", USER, None, Reason::DataOrJavascript);
        refuse("javascript:alert(1)", SUB, PUBLIC, Reason::DataOrJavascript);
        // Inline images are part of a page.
        allow("data:image/png;base64,AAAA", SUB, PUBLIC);
    }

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
}
