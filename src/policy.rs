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

/// A host name lowercased and without a trailing dot, so `LOCALHOST.` and
/// `localhost` are the same host.
fn domain_key(d: &str) -> String {
    d.trim_end_matches('.').to_ascii_lowercase()
}

/// Hosts a local app may be served from over plain HTTP.
pub fn is_loopback(host: &Host<&str>) -> bool {
    match host {
        Host::Domain(d) => domain_key(d) == "localhost",
        Host::Ipv4(ip) => ip.octets() == [127, 0, 0, 1],
        Host::Ipv6(ip) => ip.is_loopback() || ip.to_ipv4_mapped().map_or(false, |v4| v4.octets() == [127, 0, 0, 1]),
    }
}

/// Name suffixes used only on local networks.
const LOCAL_SUFFIXES: &[&str] = &[".localhost", ".local", ".internal", ".lan", ".home.arpa"];

/// Hosts on the local machine or local network. Public pages may not reach
/// these (D20). Names are judged by their form only: a public name whose DNS
/// points at a private address is not caught here.
pub fn is_local_network(host: &Host<&str>) -> bool {
    if is_loopback(host) {
        return true;
    }
    match host {
        Host::Domain(d) => {
            let d = domain_key(d);
            // A single-label name (no dot) is an intranet name.
            !d.contains('.') || LOCAL_SUFFIXES.iter().any(|s| d.ends_with(s))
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
                || ip.to_ipv4_mapped().map_or(false, |v4| is_local_network(&Host::Ipv4(v4)))
        }
    }
}

fn is_loopback_url(url: &Url) -> bool {
    url.host().map_or(false, |h| is_loopback(&h))
}

/// The host as a comparable string.
fn host_key(url: &Url) -> Option<String> {
    match url.host()? {
        Host::Domain(d) => Some(domain_key(d)),
        other => Some(other.to_string()),
    }
}

/// Classifies a request from a content view.
///
/// `initiator` is the URL of the page making the request (for a navigation,
/// the page being navigated away from), if known.
///
/// A request to the local machine or local network is allowed only when the
/// user asked for it, when it goes to the same host as the page making it (a
/// device's own page loading its own files), or when a local app reaches
/// back to the local machine. Everything else is refused (Default by trust).
pub fn classify(target: &str, kind: Kind, initiator: Option<&str>) -> Decision {
    let Ok(url) = Url::parse(target) else {
        return Decision::Refuse(Reason::Unparseable);
    };
    if !url.username().is_empty() || url.password().is_some() {
        return Decision::Refuse(Reason::Credentials);
    }
    let initiator = initiator.and_then(|i| Url::parse(i).ok());
    let from_local_app = initiator.as_ref().map_or(false, is_loopback_url);
    let same_host = match (&initiator, host_key(&url)) {
        (Some(i), Some(t)) => host_key(i).as_deref() == Some(t.as_str()),
        _ => false,
    };
    let user = matches!(kind, Kind::TopLevel { user_initiated: true });

    match url.scheme() {
        // Frames start as about:blank or about:srcdoc.
        "about" => match url.as_str() {
            "about:blank" | "about:srcdoc" => Decision::Allow,
            _ => Decision::Refuse(Reason::OtherScheme),
        },
        "data" | "javascript" | "blob" => match kind {
            // Inline images, generated media and the like are part of a page.
            Kind::Subresource if url.scheme() != "javascript" => Decision::Allow,
            _ => Decision::Refuse(Reason::DataOrJavascript),
        },
        "file" => Decision::Refuse(Reason::File),
        "https" | "wss" => {
            let local = url.host().map_or(false, |h| is_local_network(&h));
            let to_loopback = is_loopback_url(&url);
            if !local || user || same_host || (to_loopback && from_local_app) {
                Decision::Allow
            } else {
                Decision::Refuse(Reason::LocalFromPublic)
            }
        }
        "http" | "ws" => {
            if !is_loopback_url(&url) {
                Decision::Refuse(Reason::PlainHttp)
            } else if user || from_local_app {
                Decision::Allow
            } else {
                Decision::Refuse(Reason::LocalFromPublic)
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
        // Names that only look local at a glance are public.
        allow("https://127.example.com/", SUB, PUBLIC);
        allow("https://10.cdn.example/", SUB, PUBLIC);
    }

    #[test]
    fn a_device_page_the_user_opened_may_load_its_own_files() {
        let device = Some("https://192.168.1.1/");
        allow("https://192.168.1.1/style.css", SUB, device);
        allow("https://192.168.1.1/next", PAGE_NAV, device);
        // But not other devices.
        refuse("https://192.168.1.2/x", SUB, device, Reason::LocalFromPublic);
    }

    #[test]
    fn local_apps_may_not_reach_the_lan() {
        refuse("https://192.168.1.1/", SUB, LOCAL_APP, Reason::LocalFromPublic);
        refuse("https://192.168.1.1/", PAGE_NAV, LOCAL_APP, Reason::LocalFromPublic);
    }

    #[test]
    fn unusual_initiators_do_not_open_the_local_network() {
        for i in ["about:blank", "data:text/html,x", "blob:https://e.example/1", "garbage"] {
            refuse("https://192.168.1.1/", SUB, Some(i), Reason::LocalFromPublic);
        }
        refuse("https://192.168.1.1/", SUB, None, Reason::LocalFromPublic);
    }

    #[test]
    fn local_apps_may_reach_the_local_machine_over_https_too() {
        allow("https://localhost:8443/", SUB, LOCAL_APP);
        allow("wss://localhost:8443/", SUB, LOCAL_APP);
        allow("https://127.0.0.1:8443/", PAGE_NAV, LOCAL_APP);
        // Only 127.0.0.1 is a local app's machine, not the rest of 127/8.
        refuse("https://127.0.0.2/", SUB, LOCAL_APP, Reason::LocalFromPublic);
        refuse("https://127.0.0.2/", SUB, PUBLIC, Reason::LocalFromPublic);
    }

    #[test]
    fn local_apps_are_recognised_in_every_loopback_form() {
        for i in ["http://[::1]:3000/", "http://LOCALHOST.:3000/", "http://[::ffff:127.0.0.1]/"] {
            allow("http://localhost:1/", SUB, Some(i));
        }
    }

    #[test]
    fn same_host_ignores_port_case_and_trailing_dot() {
        allow("https://192.168.1.1:8443/", SUB, Some("https://192.168.1.1/"));
        allow("https://Printer.Local./x", SUB, Some("https://printer.local/"));
    }

    #[test]
    fn addresses_next_to_local_ranges_are_public() {
        // Carrier-grade NAT is 100.64.0.0/10 only.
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
