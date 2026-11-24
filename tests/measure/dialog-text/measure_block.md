

## MEASURE (dialog-cap measurement only; never shipped)

```rust
mod dialog_measure {
    use super::*;
    use std::io::Write;
    use std::time::{Duration, Instant};

    struct M {
        base: Instant,
        last_tick: f64,
        last_frame: f64,
        last_big: f64,
        gaps: Vec<(f64, f64)>,
        frame_gaps: Vec<(f64, f64)>,
        marks: Vec<(String, f64)>,
        window_start: f64,
        signal: Option<f64>,
        first_draw: Option<f64>,
        centres: Vec<(f64, f64)>,
        dialogs: Option<std::rc::Weak<Dialogs>>,
        done: usize,
        runs: usize,
        resize: Vec<(i32, i32)>,
        resizing: Option<usize>,
        resize_at: f64,
        answer_ms: f64,
        out: std::fs::File,
    }

    thread_local! {
        static STATE: RefCell<Option<M>> = const { RefCell::new(None) };
        static BASE: Instant = Instant::now();
    }

    pub fn now_ms() -> f64 {
        BASE.with(|b| b.elapsed().as_secs_f64() * 1000.0)
    }

    pub fn marks(list: &[(&str, f64)]) {
        STATE.with(|s| {
            if let Some(m) = s.borrow_mut().as_mut() {
                for (n, t) in list {
                    m.marks.push((n.to_string(), *t));
                }
            }
        });
    }

    pub fn centred(a: f64, b: f64) {
        STATE.with(|s| {
            if let Some(m) = s.borrow_mut().as_mut() {
                m.centres.push((a, b));
            }
        });
    }

    pub fn watch_draw<W: IsA<gtk::Widget>>(w: &W) {
        w.connect_local("draw", true, |_| {
            let t = now_ms();
            STATE.with(|s| {
                if let Some(m) = s.borrow_mut().as_mut() {
                    if m.first_draw.is_none() && m.signal.is_some() {
                        m.first_draw = Some(t);
                    }
                }
            });
            None
        });
    }

    pub fn signal(dialogs: &Rc<Dialogs>) {
        let t = now_ms();
        let fresh = STATE.with(|s| s.borrow().is_none());
        if fresh {
            start(dialogs, t);
        }
        STATE.with(|s| {
            if let Some(m) = s.borrow_mut().as_mut() {
                m.signal = Some(t);
                m.marks.push(("signal".into(), t));
            }
        });
    }

    fn start(dialogs: &Rc<Dialogs>, t: f64) {
        let out = std::fs::OpenOptions::new()
            .create(true)
            .append(true)
            .open(std::env::var("DM_OUT").unwrap_or_else(|_| "/dev/null".into()))
            .expect("DM_OUT");
        let runs = std::env::var("DM_RUNS").ok().and_then(|r| r.parse().ok()).unwrap_or(6);
        let resize = match std::env::var("DM_RESIZE").ok().as_deref() {
            Some("1") => vec![(1000, 700), (400, 600), (1400, 900)],
            _ => Vec::new(),
        };
        let m = M {
            base: Instant::now(),
            last_tick: t,
            last_frame: t,
            last_big: t,
            gaps: Vec::new(),
            frame_gaps: Vec::new(),
            marks: Vec::new(),
            window_start: t,
            signal: None,
            first_draw: None,
            centres: Vec::new(),
            dialogs: Some(Rc::downgrade(dialogs)),
            done: 0,
            runs,
            resize,
            resizing: None,
            resize_at: 0.0,
            answer_ms: 0.0,
            out,
        };
        let _ = m.base;
        STATE.with(|s| *s.borrow_mut() = Some(m));
        glib::timeout_add_local(Duration::from_millis(1), tick);
        if let Some(top) = dialogs.webview.upgrade().and_then(|w| w.toplevel()) {
            top.add_tick_callback(|_, _| {
                let t = now_ms();
                STATE.with(|s| {
                    if let Some(m) = s.borrow_mut().as_mut() {
                        let gap = t - m.last_frame;
                        if gap > 20.0 {
                            m.frame_gaps.push((m.last_frame, t));
                        }
                        m.last_frame = t;
                    }
                });
                glib::ControlFlow::Continue
            });
        }
    }

    fn tick() -> glib::ControlFlow {
        let t = now_ms();
        let act = STATE.with(|s| {
            let mut s = s.borrow_mut();
            let m = s.as_mut()?;
            let gap = t - m.last_tick;
            if gap > 2.0 {
                m.gaps.push((m.last_tick, t));
            }
            if gap > 3.0 {
                m.last_big = t;
            }
            m.last_tick = t;
            let since = if m.resizing.is_some() { m.resize_at } else { m.first_draw? };
            if t - m.last_big < 1000.0 || t - since < 300.0 {
                return None;
            }
            Some(finish(m, t))
        });
        if let Some(Some(next)) = act {
            next();
        }
        glib::ControlFlow::Continue
    }

    fn finish(m: &mut M, t: f64) -> Option<Box<dyn FnOnce()>> {
        let sig = m.signal.unwrap_or(m.window_start);
        let rel = |v: &Vec<(f64, f64)>| -> Vec<[f64; 2]> {
            v.iter().filter(|g| g.1 > m.window_start).map(|g| [g.0 - sig, g.1 - sig]).collect()
        };
        let record = serde_json::json!({
            "phase": m.resizing.map(|i| format!("resize{i}")).unwrap_or_else(|| "show".into()),
            "size": m.resizing.and_then(|i| m.resize.get(i).copied()),
            "view": m.dialogs.as_ref().and_then(|d| d.upgrade()).map(|d| d.at.get()),
            "index": m.done,
            "window_start": m.window_start - sig,
            "first_draw": m.first_draw.map(|f| f - sig),
            "quiet_from": m.last_big - sig,
            "finish": t - sig,
            "answer_ms": m.answer_ms,
            "marks": m.marks.iter().map(|(n, v)| (n.clone(), v - sig)).collect::<Vec<_>>(),
            "centres": m.centres.iter().map(|c| [c.0 - sig, c.1 - c.0]).collect::<Vec<_>>(),
            "gaps": rel(&m.gaps),
            "frame_gaps": rel(&m.frame_gaps),
        });
        let _ = writeln!(m.out, "{record}");
        let _ = m.out.flush();
        m.gaps.clear();
        m.frame_gaps.clear();
        m.marks.clear();
        m.centres.clear();
        m.window_start = t;
        // Resizes, if asked, after the first measured (non-warm-up) show.
        if !m.resize.is_empty() && m.done >= 1 {
            let next = m.resizing.map_or(0, |i| i + 1);
            if next < m.resize.len() {
                m.resizing = Some(next);
                m.resize_at = t;
                m.last_big = t;
                let (w, h) = m.resize[next];
                let dialogs = m.dialogs.clone();
                return Some(Box::new(move || {
                    if let Some(top) = dialogs
                        .and_then(|d| d.upgrade())
                        .and_then(|d| d.webview.upgrade())
                        .and_then(|w| w.toplevel())
                        .and_then(|t| t.downcast::<gtk::Window>().ok())
                    {
                        top.resize(w, h);
                    }
                }));
            }
            m.resizing = None;
        }
        m.done += 1;
        m.signal = None;
        m.first_draw = None;
        if m.done >= m.runs {
            std::process::exit(0);
        }
        let dialogs = m.dialogs.clone();
        Some(Box::new(move || {
            let a = now_ms();
            if let Some(d) = dialogs.and_then(|d| d.upgrade()) {
                d.answer(true);
            }
            let b = now_ms();
            STATE.with(|s| {
                if let Some(m) = s.borrow_mut().as_mut() {
                    m.answer_ms = b - a;
                    m.marks.push(("answered".into(), b));
                }
            });
        }))
    }
}
```
