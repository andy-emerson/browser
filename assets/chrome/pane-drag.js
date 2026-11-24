// The `pane-drag` test hook (test-hooks builds only; `main.md`, "Test
// hooks"): drags in the rows pane made of the page's own DragEvents, fired
// at points in the pane's coordinates, so a test sees exactly what the pane
// is given and what it does, with no real pointer between (the Xvfb and
// xdotool setup holds a real drag's motions back, rows-drops). It is a
// script of the browser's, not the pane's: the pane is the real one, drawn
// from Rust's state, and what it sends goes through the real IPC.
//
// Called as (state, program), `state` the pane's state as Rust has it now
// and `program` the step's message: { runs: [run, ...] }, each run one drag
// from a pane drawn afresh from `state` (any drag left over is ended
// first), or with `fresh: false` from the pane as it is. A run is
// { ops: [op, ...], live: bool, fresh: bool } or a sweep or a chase
// (below). Ops:
//   ["start", name]   dragstart at the centre of the element named (its
//                     data-mako: "pill e3", "grip e4"), the drag's source.
//   ["over", point]   dragover at the point, fired at what is there.
//   ["drop", point]   drop at the point, then dragend at the source, as a
//                     release over the pane gives.
//   ["end"]           dragend at the source with no drop: Escape, or a
//                     release outside the pane.
//   ["leave"]         dragleave just outside the pane's left edge.
//   ["update", state] the pane is given `state` mid-drag, as Rust's push.
// A point is [x, y], or { on: name, fx, fy }: the point at (fx, fy) of the
// live box of the element named, or of what the preview shows when the
// name is "shown" (the new row's line if one shows, else the page's copy);
// or "here", the point of the last dragover or drop: a pointer that hasn't
// moved, whatever has moved under it; or { from: "here", dx, dy }, that
// point moved by (dx, dy).
//
// A run that isn't live keeps what the pane sends: each message is noted
// and not passed on, so many drops can be made against one state. A live
// run's messages go on to Rust too (only one live drop a step: Rust's
// answer comes after the step).
//
// What is logged for each op: `shown`, the preview as drawn (`shownNow`),
// `sent`, the messages the op made the pane send, each without its number
// (the pane numbers its drops, `seq`), and `seq`, their numbers. A sweep
// { sweep: { start, hold, nx, ny } } holds the drag at `hold`, notes what
// is shown and its box (a page's copy less its edge bands), and then for
// each of an nx by ny grid of points inside that box makes the same drag
// again, moves it on to the point and drops it there, noting what it sent. A chase { chase: { start, aim,
// moves } } aims a drag at a target as drawn now (`aim`: { row, place }, a
// place in a row, or { above, below }, a new row in a gap) and, after
// each move, aims again at where it is drawn then, `moves` times, noting
// what is shown after each.
((STATE, PROG) => {
  const list = document.getElementById("list");
  const handlers = window.webkit && window.webkit.messageHandlers;
  const ipc = handlers && handlers.ipc;
  const real = ipc && ipc.postMessage;
  let live = false;
  // What the pane sent, each message without its number, and the numbers.
  let sent = [];
  const seqs = [];
  let kept = false;
  try {
    Object.defineProperty(ipc, "postMessage", {
      configurable: true, writable: true,
      value(m) {
        const { seq, ...message } = JSON.parse(String(m));
        // The drag diagnostic's samples (pane-drag-diag.js) go on to Rust.
        if (message.type === "drag-sample") {
          real.call(ipc, m);
          return;
        }
        sent.push(message);
        seqs.push(seq ?? null);
        if (live) real.call(ipc, m);
      },
    });
    kept = ipc.postMessage !== real;
  } catch (e) {
    kept = false;
  }
  if (!kept) return { error: "the pane's messages could not be kept" };

  // Errors in the pane's own handlers, which dispatchEvent doesn't throw.
  const errors = [];
  const caught = (e) => errors.push(String(e.message || e.error));
  window.addEventListener("error", caught);

  const byName = (name) => [...document.querySelectorAll("[data-mako]")].find((el) => el.dataset.mako === name);
  const seen = (el) => {
    const r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0 && el.checkVisibility({ opacityProperty: true, visibilityProperty: true });
  };
  const box = (el) => { const r = el.getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; };
  const named = (prefix) => [...list.querySelectorAll("[data-mako]")].filter((el) => el.dataset.mako.startsWith(prefix) && seen(el));
  // What the preview shows, as drawn: the new row's line (or a new row's
  // copy) named "preview-row", else a page's copy, "preview PAGE".
  const shownEl = () => named("preview-row")[0] || named("preview ")[0] || null;
  const realRows = () => [...list.querySelectorAll(".row")].filter((el) => el.dataset.mako && el.dataset.mako.startsWith("row ") && seen(el));
  // The preview, described by what is drawn, not by the pane's own state:
  // a new row as the real rows drawn just above and below it (null at an
  // end), or a page's copy as the row it is in and its place there, the
  // number of the row's other visible pills left of it.
  function shownNow() {
    const s = shownEl();
    if (!s) return null;
    const b = s.getBoundingClientRect();
    const mid = b.top + b.height / 2;
    if (s.dataset.mako === "preview-row") {
      const rows = realRows().map((el) => [el.dataset.mako.slice(4), el.getBoundingClientRect()]);
      const above = rows.filter(([, r]) => r.top + r.height / 2 < mid).pop();
      const below = rows.find(([, r]) => r.top + r.height / 2 >= mid);
      return { above: above ? above[0] : null, below: below ? below[0] : null };
    }
    const row = s.closest(".row");
    const others = [...row.querySelectorAll(".pill")].filter((p) => p !== s && seen(p));
    return { row: (row.dataset.mako || "").slice(4), place: others.filter((p) => p.getBoundingClientRect().left < b.left).length,
             page: s.dataset.mako.slice(8) };
  }
  // Every row and pill as drawn, top to bottom and left to right, and the
  // preview's elements: for checks of what moved.
  function drawn() {
    return {
      rows: realRows().map((el) => ({ name: el.dataset.mako, box: box(el),
        pills: [...el.querySelectorAll(".pill")].filter(seen).sort((a, b) => a.getBoundingClientRect().left - b.getBoundingClientRect().left)
          .map((p) => ({ name: p.dataset.mako || null, box: box(p), opacity: getComputedStyle(p).opacity })) })),
      preview: [...list.querySelectorAll("[data-mako^='preview']")].filter(seen).map((el) => ({ name: el.dataset.mako, box: box(el) })),
    };
  }
  let here = null;
  function point(p) {
    if (p === "here") return here;
    if (p.from === "here") return here && [here[0] + (p.dx || 0), here[1] + (p.dy || 0)];
    if (Array.isArray(p)) return p;
    const el = p.on === "shown" ? shownEl() : byName(p.on);
    if (!el) return null;
    const r = el.getBoundingClientRect();
    return [r.left + r.width * (p.fx ?? 0.5), r.top + r.height * (p.fy ?? 0.5)];
  }
  function fire(type, x, y, at) {
    const dt = new DataTransfer();
    const e = new DragEvent(type, { bubbles: true, cancelable: true, clientX: x, clientY: y, dataTransfer: dt });
    (at || document.elementFromPoint(x, y) || document.body).dispatchEvent(e);
  }
  let source = null;
  // The pane drawn afresh from STATE. A drop kept from Rust leaves the
  // pane waiting for Rust's answer, which holds back STATE (Rust handled
  // no such drop): a state that says it answers every message, with no
  // rows, ends the wait first.
  function reset() {
    if (source) fire("dragend", 0, 0, source);
    source = null;
    window.mako.update({ ...STATE, rows: [], handled: Number.MAX_SAFE_INTEGER });
    window.mako.update(STATE);
  }
  function op(o) {
    const n = sent.length;
    const [kind, arg] = o;
    let at = null;
    if (kind === "start") {
      source = byName(arg);
      if (source) { const r = source.getBoundingClientRect(); fire("dragstart", r.left + r.width / 2, r.top + r.height / 2, source); }
    } else if (kind === "over" || kind === "drop") {
      at = point(arg);
      here = at;
      if (at) {
        fire(kind === "over" ? "dragover" : "drop", at[0], at[1]);
        if (kind === "drop" && source) { fire("dragend", at[0], at[1], source); source = null; }
      }
    } else if (kind === "end") {
      if (source) fire("dragend", 0, 0, source);
      source = null;
    } else if (kind === "leave") {
      fire("dragleave", -1, 100, document.body);
    } else if (kind === "update") {
      window.mako.update(arg);
    }
    const e = errors.splice(0);
    return { op: kind, at, shown: shownNow(), sent: sent.slice(n), seq: seqs.slice(n), ...(e.length ? { errors: e } : {}),
             ...(o[2] === "drawn" ? { drawn: drawn() } : {}) };
  }
  function ops(r) {
    if (r.fresh !== false) reset();
    live = r.live === true;
    const out = r.ops.map(op);
    live = false;
    return { ops: out };
  }
  function sweep({ start, hold, nx, ny }) {
    reset();
    op(["start", start]);
    const held = op(["over", hold]);
    const s = shownEl();
    // A page's copy, less its edge bands (a quarter of it at the top and
    // the bottom, D179), which offer the new row above or below; the new
    // row's line whole.
    const r = s && s.getBoundingClientRect();
    const band = r && s.dataset.mako !== "preview-row" ? r.height / 4 : 0;
    const b = r && { left: r.left, top: r.top + band, width: r.width, height: r.height - 2 * band };
    const out = { held: held.shown, at: held.at, box: b ? [b.left, b.top, b.width, b.height] : null, points: [] };
    if (!b) return out;
    for (let j = 0; j < ny; j++) {
      for (let i = 0; i < nx; i++) {
        const x = b.left + 1 + (b.width - 2) * (nx > 1 ? i / (nx - 1) : 0.5);
        const y = b.top + 1 + (b.height - 2) * (ny > 1 ? j / (ny - 1) : 0.5);
        reset();
        op(["start", start]);
        op(["over", hold]);
        const moved = op(["over", [x, y]]);
        const dropped = op(["drop", [x, y]]);
        out.points.push({ at: [x, y], shown: moved.shown, sent: dropped.sent });
      }
    }
    return out;
  }
  // Where the target is drawn now: a place in a row at the left quarter of
  // the row's visible pill now at that place (not the dragged one or a
  // copy), or the right quarter of its last; a gap midway between the rows
  // drawn on either side of it. Where the preview already shows it, its
  // middle.
  function aimAt(aim) {
    const now = shownNow();
    const same = now && (aim.row !== undefined ? now.row === aim.row && now.place === aim.place
                                               : now.above === aim.above && now.below === aim.below);
    if (same) return point({ on: "shown" });
    if (aim.row !== undefined) {
      const row = byName("row " + aim.row);
      const pills = [...row.querySelectorAll(".pill")].filter((p) => seen(p) && !p.classList.contains("preview")
        && (!source || p !== source) && getComputedStyle(p).opacity === "1")
        .sort((a, b) => a.getBoundingClientRect().left - b.getBoundingClientRect().left);
      if (!pills.length) return null;
      const p = pills[Math.min(aim.place, pills.length - 1)].getBoundingClientRect();
      const fx = aim.place < pills.length ? 0.25 : 0.75;
      return [p.left + p.width * fx, p.top + p.height / 2];
    }
    const a = aim.above && byName("row " + aim.above);
    const b = aim.below && byName("row " + aim.below);
    const ra = a && a.getBoundingClientRect();
    const rb = b && b.getBoundingClientRect();
    const x = list.getBoundingClientRect().left + list.clientWidth / 2;
    if (ra && rb) return [x, (ra.bottom + rb.top) / 2];
    if (ra) return [x, ra.bottom + 6];
    if (rb) return [x, rb.top - 6];
    return null;
  }
  function chase({ start, aim, moves }) {
    reset();
    op(["start", start]);
    const out = [];
    for (let i = 0; i < moves; i++) {
      const p = aimAt(aim);
      if (!p) break;
      out.push(op(["over", p]));
    }
    op(["end"]);
    return { moves: out };
  }
  try {
    const runs = PROG.runs.map((r) => (r.sweep ? sweep(r.sweep) : r.chase ? chase(r.chase) : ops(r)));
    return { runs };
  } catch (e) {
    return { error: String((e && e.stack) || e) };
  } finally {
    delete ipc.postMessage;
    window.removeEventListener("error", caught);
  }
})
