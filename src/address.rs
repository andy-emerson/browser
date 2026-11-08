//! The address field: what the user typed becomes a URL, and the engine's URL
//! is split for display (WHY.md D8, D35).

use url::{Host, Url};

/// A URL split into three runs of text: `domain` is emphasized, `before` and
/// `after` are de-emphasized. Joined, they are exactly the URL.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Display {
    pub before: String,
    pub domain: String,
    pub after: String,
}

/// Splits an engine-reported URL for display. The registrable domain is
/// emphasized (as Chrome does); for IP addresses, `localhost` and hosts with
/// no registrable domain, the whole host is. URLs without a host are shown
/// entirely de-emphasized.
pub fn display(url: &str) -> Display {
    let whole = || Display { before: url.to_string(), domain: String::new(), after: String::new() };
    let Ok(parsed) = Url::parse(url) else { return whole() };
    let Some(host_str) = parsed.host_str() else { return whole() };
    // Find the host in the original text (after "scheme://" and any userinfo).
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

    // A trailing dot is part of the host text but not of its domain.
    let dot = usize::from(host_str.ends_with('.') && host_str.len() > 1);
    let host_end = host_end - dot;
    let bare = &host_str[..host_str.len() - dot];
    let emphasized = match parsed.host() {
        Some(Host::Domain(_)) => psl::domain_str(bare).filter(|r| r.len() <= bare.len()).unwrap_or(bare),
        _ => bare,
    };
    // The registrable domain is the tail of the host.
    let domain_start = host_end - emphasized.len();
    Display {
        before: url[..domain_start].to_string(),
        domain: url[domain_start..host_end].to_string(),
        after: url[host_end..].to_string(),
    }
}

/// Turns what the user typed into a URL to load, or `None` if it isn't one.
///
/// A scheme is kept as typed (the request policy decides whether it may
/// load). Without one, local addresses get `http://` and everything else
/// `https://`. Text with spaces, or without a dot or port, is not an address;
/// v1 has no search.
pub fn normalize_input(input: &str) -> Option<String> {
    let input = input.trim();
    if input.is_empty() || input.contains(char::is_whitespace) {
        return None;
    }
    // "user:pass@host" is a host with credentials, not a scheme, unless the
    // part before the colon is a scheme that takes an @ ("mailto:a@b.c").
    const AT_SCHEMES: &[&str] = &["mailto", "sms", "tel", "xmpp", "data", "javascript", "about", "blob", "file"];
    let credentials_first = input.find('@').map_or(false, |at| !input[..at].contains('/'))
        && input.split_once(':').map_or(false, |(s, rest)| {
            !rest.starts_with("//") && !AT_SCHEMES.contains(&s.to_ascii_lowercase().as_str())
        });
    let has_scheme = !credentials_first
        && input.split_once(':').map_or(false, |(s, rest)| {
            !s.is_empty()
                && s.chars().all(|c| c.is_ascii_alphanumeric() || "+-.".contains(c))
                && s.chars().next().map_or(false, |c| c.is_ascii_alphabetic())
                // "localhost:3000" is a host and port, not a scheme.
                && !rest.chars().next().map_or(false, |c| c.is_ascii_digit())
        });
    if has_scheme {
        return Url::parse(input).ok().map(|u| u.to_string());
    }
    let local = Url::parse(&format!("http://{input}")).ok()?;
    let host = local.host()?;
    let is_local = crate::policy::is_loopback(&host);
    // The host as typed, to judge its form (the parser reads "42" as an
    // IPv4 address).
    let typed_host = input
        .rsplit_once('@')
        .map_or(input, |(_, h)| h)
        .split(['/', '?', '#'])
        .next()
        .unwrap_or("");
    let typed_host = if typed_host.starts_with('[') {
        typed_host.split(']').next().unwrap_or("")
    } else {
        typed_host.split(':').next().unwrap_or("")
    };
    let labels: Vec<&str> = typed_host.trim_end_matches('.').split('.').collect();
    let well_formed = !labels.iter().any(|l| l.is_empty() || l.starts_with('-') || l.ends_with('-'));
    let looks_like_host = typed_host.starts_with('[')
        || (well_formed
            && match host {
                Host::Ipv4(_) => labels.len() == 4 && labels.iter().all(|l| l.chars().all(|c| c.is_ascii_digit())),
                Host::Ipv6(_) => false,
                Host::Domain(_) => is_local || (labels.len() > 1 && labels.iter().any(|l| l.chars().any(|c| c.is_ascii_alphabetic()))),
            });
    if !looks_like_host {
        return None;
    }
    let scheme = if is_local { "http" } else { "https" };
    Url::parse(&format!("{scheme}://{input}")).ok().map(|u| u.to_string())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn split(url: &str) -> (String, String, String) {
        let d = display(url);
        assert_eq!(format!("{}{}{}", d.before, d.domain, d.after), url, "parts rejoin");
        (d.before, d.domain, d.after)
    }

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

    #[test]
    fn numbers_and_malformed_names_are_not_addresses() {
        for input in ["42", "1234", "2130706433", "1.2.3", "a.", "..", "-.-", ".example.com", "-x.example", "x-.example", "a.-b.example"] {
            assert_eq!(normalize_input(input), None, "{input}");
        }
        assert_eq!(normalize_input("192.168.1.1").as_deref(), Some("https://192.168.1.1/"));
        assert_eq!(normalize_input("[::1]:3000").as_deref(), Some("http://[::1]:3000/"));
        assert_eq!(normalize_input("example.com.").as_deref(), Some("https://example.com./"));
    }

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
}
