// The `pane-drag` test hook (test-hooks builds only; `main.md`, "Test
// hooks"): drags in the rows pane made of the pointer's own events, as a
// mouse makes them (pointerdown, pointermove with the button held,
// pointerup and the click after it), fired in the page at points in the
// pane's coordinates, so a test sees exactly what the pane is given and
// what it does. It is a script of the browser's, not the pane's: the pane
// is the real one, drawn from Rust's state, and what it sends goes through
// the real IPC. (The same drags made with the real mouse, xdotool, are the
// scenarios' held drags.)
//
// Called as (state, program), `state` the pane's state as Rust has it now
// and `program` the step's message: { runs: [run, ...] }, each run one
// drag from a pane drawn afresh from `state` (any drag left over is ended
// first), or with `fresh: false` from the pane as it is. A run is
// { ops: [op, ...], live: bool, fresh: bool }, or { rule: [g, ...] }: the
// pane's rule (window.mako.crossing) called with each drawn geometry g,
// its answers returned. Ops:
//   ["press", point]    the button pressed at the point, on what is there.
//   ["move", point]     the pointer moved to the point, the button held.
//   ["glide", point, n] n moves along the line from where it is to the point.
//   ["release", point]  the button released at the point, and the click
//                       a browser fires after it, on what is there.
//   ["lose", point]     a move with the button no longer held (its release
//                       went elsewhere).
//   ["cancel"]          pointercancel.
//   ["key-click", point] Enter pressed on what is there and the click it
//                       makes there (a button activated by the keyboard).
//   ["escape"]          Escape pressed.
//   ["key", name]       the key `name` pressed (a keydown, as "Enter",
//                       "Escape", "F2", " ") on what has the keyboard.
//                       A third element "shift" holds Shift (Shift+F10).
//   ["context", point]  the context menu (a right-click) at the point.
//   ["focus", point]    the element at the point given the keyboard.
//   ["type", text]      `text` put in the field that has the keyboard, as
//                       typing replaces what is selected there (an input
//                       event after it).
//   ["click", point, n] a click at the point, the n-th of a run of clicks
//                       (2: a double-click's second), without a press.
//   ["el-click", point] the element at the point clicked as an assistive
//                       tool or a script does (el.click(): no pointer
//                       before it, detail 0).
//   ["blur"]            the window loses the keyboard.
//   ["update", state]   the pane is given `state` mid-drag, as Rust's push.
//   ["edit", id]        Rust's word that section `id` is new (window.mako.edit).
//   ["spoil", fields]   the next message the pane sends (but a preview or
//                       an end-press, S4) has `fields` put over its own (a live run's
//                       goes on so to Rust: a message Rust refuses, as a
//                       pane bug would make).
//   ["seek", rows, [dx, dy], n]  moves by (dx, dy) at a time, at most n
//                       times, until the list is drawn as `rows` (as
//                       logged, below); `found` says whether it was.
//   ["style", css]      a style sheet added to the pane (gone when the next
//                       fresh run begins); logged with `list`, the list's
//                       [clientWidth, offsetWidth, clientHeight,
//                       scrollHeight], and `gutter`, whether the engine
//                       knows scrollbar-gutter: stable.
// A point is [x, y]; { on: name, fx, fy }, the point at (fx, fy) of the
// live box of the element named (its data-mako: "pill e3", "grip e4",
// "placeholder e5", "row e8"); "here", where the pointer last was; or
// { from: "here", dx, dy }, that moved by (dx, dy).
//
// A run that isn't live keeps what the pane sends: each message is noted
// and not passed on, so many drops can be made against one state. A live
// run's messages go on to Rust too (only one live drop a step: Rust's
// answer comes after the step).
//
// What is logged for each op: `rows`, the list as drawn, each row as
// "ROW:PAGE|PAGE" with the placeholder starred ("e4:e3|*e5"; a row being
// dragged "*e4:e3|e5"; a new row "new:*e5"), a section's header as
// "§SECTION" ("§e9+" collapsed, "*§e9+" the target of a drop into it,
// "*§e9" a section dragged by its header),
// a row in a section indented by two spaces, an empty section's hint as
// "  (empty)", `edit`, the field a section is renamed in ({ name, value,
// focused, selected: [start, end] }, or null), `names`, the headers'
// names as drawn, `focus`, what has the
// keyboard (its data-mako, or null), `selected`, the rows drawn
// selected (their data-mako), `at` the point, `copy` the
// copy's box (or null), `ph` the placeholder's box, its row's box and the
// number of pills in that row (or null), `sent`, the messages the op made
// the pane send, each without its number, but for its previews (S4),
// which are `previews`, each the drop it named (or null, or "end" for an
// end-press), `seq`, the
// sent messages' numbers, `busy`,
// and with a third element "drawn" every row's and pill's box.
((STATE, PROG) => {
  const list = document.getElementById("list");
  const handlers = window.webkit && window.webkit.messageHandlers;
  const ipc = handlers && handlers.ipc;
  const real = ipc && ipc.postMessage;
  let live = false;
  let spoil = null;
  let sent = [];
  const seqs = [];
  // The drops the pane said it shows (S4's `preview`), and "end" for each
  // `end-press` (a press or a drag over with no select and no drop), kept
  // apart from `sent`: they are no action, and the checks of what a drag
  // sends read its actions alone.
  const previews = [];
  let kept = false;
  try {
    Object.defineProperty(ipc, "postMessage", {
      configurable: true, writable: true,
      value(m) {
        const told = (t) => t === "preview" || t === "end-press";
        if (spoil && !told(JSON.parse(String(m)).type)) {
          m = JSON.stringify({ ...JSON.parse(String(m)), ...spoil });
          spoil = null;
        }
        const { seq, ...message } = JSON.parse(String(m));
        if (message.type === "preview") previews.push(message.drop);
        else if (message.type === "end-press") previews.push("end");
        else {
          sent.push(message);
          seqs.push(seq ?? null);
        }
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
  const box = (el) => { const r = el.getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; };
  const tail = (el) => el.dataset.mako.replace(/^\S+ /, "");
  function rows() {
    const out = [];
    for (const el of list.children) {
      if (el.classList.contains("head")) {
        const star = el.classList.contains("target") || el.classList.contains("placeholder") ? "*" : "";
        out.push(`${star}§${tail(el)}${el.classList.contains("collapsed") ? "+" : ""}`);
      } else if (el.classList.contains("row")) {
        const star = el.classList.contains("placeholder") ? "*" : "";
        const pills = [...el.querySelectorAll(".pill")].map((p) => (p.classList.contains("placeholder") ? "*" : "") + tail(p));
        out.push(`${el.classList.contains("in") ? "  " : ""}${star}${tail(el)}:${pills.join("|")}`);
      } else if (el.classList.contains("end") && el.textContent) {
        out.push("  (empty)");
      }
    }
    return out;
  }
  function drawn() {
    return [...list.querySelectorAll(".row")].map((r) => ({
      name: r.dataset.mako, box: box(r),
      pills: [...r.querySelectorAll(".pill")].map((p) => ({ name: p.dataset.mako, box: box(p) })),
    }));
  }
  let here = [0, 0];
  function point(p) {
    if (p === "here") return here;
    if (p.from === "here") return [here[0] + (p.dx || 0), here[1] + (p.dy || 0)];
    if (Array.isArray(p)) return p;
    const el = byName(p.on);
    if (!el) return null;
    const r = el.getBoundingClientRect();
    return [r.left + r.width * (p.fx ?? 0.5), r.top + r.height * (p.fy ?? 0.5)];
  }
  function fire(type, [x, y], buttons) {
    const at = document.elementFromPoint(x, y) || document.body;
    const init = { bubbles: true, cancelable: true, composed: true, clientX: x, clientY: y, button: type === "pointermove" ? -1 : 0,
                   buttons, pointerId: 1, pointerType: "mouse", isPrimary: true, view: window };
    at.dispatchEvent(type === "click" ? new MouseEvent(type, init) : new PointerEvent(type, init));
  }
  function reset() {
    for (const el of document.querySelectorAll("style[data-pane-drag]")) el.remove();
    window.dispatchEvent(new PointerEvent("pointercancel", { pointerId: 1, isPrimary: true }));
    window.mako.update({ ...STATE, rows: [], sections: [], handled: Number.MAX_SAFE_INTEGER });
    window.mako.update(STATE);
  }
  function op(o) {
    const n = sent.length;
    const np = previews.length;
    const [kind, arg, extra] = o;
    let at = null;
    if (kind === "press" || kind === "move" || kind === "release" || kind === "lose") {
      at = point(arg);
      if (at) {
        here = at;
        if (kind === "press") fire("pointerdown", at, 1);
        else if (kind === "move") fire("pointermove", at, 1);
        else if (kind === "lose") fire("pointermove", at, 0);
        else { fire("pointerup", at, 0); fire("click", at, 0); }
      }
    } else if (kind === "glide") {
      const to = point(arg);
      const from = here;
      const steps = typeof extra === "number" ? extra : 10;
      if (to) {
        for (let i = 1; i <= steps; i++) {
          here = [from[0] + ((to[0] - from[0]) * i) / steps, from[1] + ((to[1] - from[1]) * i) / steps];
          fire("pointermove", here, 1);
        }
        at = to;
      }
    } else if (kind === "seek") {
      const want = JSON.stringify(arg);
      for (let i = 0; i < o[3] && JSON.stringify(rows()) !== want; i++) {
        here = [here[0] + extra[0], here[1] + extra[1]];
        fire("pointermove", here, 1);
      }
      at = here;
    } else if (kind === "key-click") {
      at = point(arg);
      const el = at && (document.elementFromPoint(at[0], at[1]) || document.body);
      if (el) {
        el.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true, cancelable: true }));
        el.dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true, clientX: at[0], clientY: at[1], view: window }));
      }
    } else if (kind === "cancel") {
      fire("pointercancel", here, 0);
    } else if (kind === "key") {
      (document.activeElement || document.body).dispatchEvent(new KeyboardEvent("keydown", { key: arg, bubbles: true, cancelable: true, shiftKey: extra === "shift" }));
    } else if (kind === "context") {
      at = point(arg);
      if (at) {
        here = at;
        const el = document.elementFromPoint(at[0], at[1]) || document.body;
        el.dispatchEvent(new MouseEvent("contextmenu", { bubbles: true, cancelable: true, composed: true, clientX: at[0], clientY: at[1], button: 2, view: window }));
      }
    } else if (kind === "focus") {
      at = point(arg);
      const el = at && document.elementFromPoint(at[0], at[1]);
      const f = el && el.closest("[tabindex], button, input");
      if (f) f.focus();
    } else if (kind === "type") {
      const el = document.activeElement;
      if (el && el.tagName === "INPUT") {
        el.setRangeText(arg, el.selectionStart, el.selectionEnd, "end");
        el.dispatchEvent(new Event("input", { bubbles: true }));
      }
    } else if (kind === "click") {
      at = point(arg);
      if (at) {
        here = at;
        const el = document.elementFromPoint(at[0], at[1]) || document.body;
        el.dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true, composed: true, clientX: at[0], clientY: at[1],
                                                   detail: extra || 1, view: window }));
      }
    } else if (kind === "el-click") {
      at = point(arg);
      let el = at && document.elementFromPoint(at[0], at[1]);
      // An icon's SVG has no click(): its nearest HTML element is clicked.
      while (el && !(el instanceof HTMLElement)) el = el.parentElement;
      if (el) el.click();
    } else if (kind === "escape") {
      (document.activeElement || document.body).dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true, cancelable: true }));
    } else if (kind === "blur") {
      window.dispatchEvent(new FocusEvent("blur"));
    } else if (kind === "update") {
      window.mako.update(arg);
    } else if (kind === "edit") {
      window.mako.edit(arg);
    } else if (kind === "spoil") {
      spoil = arg;
    } else if (kind === "style") {
      const st = document.createElement("style");
      st.dataset.paneDrag = "";
      st.textContent = arg;
      document.head.appendChild(st);
    }
    const copy = document.querySelector(".copy");
    const ph = list.querySelector(".placeholder");
    const phRow = ph && (ph.classList.contains("row") || ph.classList.contains("head") ? ph : ph.closest(".row"));
    const e = errors.splice(0);
    const input = list.querySelector("input");
    const edit = input && { name: input.dataset.mako, value: input.value, focused: input === document.activeElement,
                            selected: [input.selectionStart, input.selectionEnd] };
    const active = document.activeElement;
    const names = [...list.querySelectorAll(".head .name")].map((n) => n.textContent);
    const selected = [...list.querySelectorAll(".row.selected")].map((r) => r.dataset.mako);
    return { op: kind, at, rows: rows(), selected, edit, names, focus: (active && active.dataset && active.dataset.mako) || null, ...(kind === "seek" ? { found: JSON.stringify(rows()) === JSON.stringify(arg) } : {}), copy: copy ? box(copy) : null,
             ph: ph ? { box: box(ph), row: box(phRow), n: phRow.querySelectorAll(".pill").length } : null, sent: sent.slice(n), seq: seqs.slice(n), previews: previews.slice(np),
             lb: [list.getBoundingClientRect().left + list.clientLeft, list.getBoundingClientRect().left + list.clientLeft + list.clientWidth],
             busy: list.getAttribute("aria-busy") === "true", ...(e.length ? { errors: e } : {}),
             ...(kind === "style" ? { list: [list.clientWidth, list.offsetWidth, list.clientHeight, list.scrollHeight],
                                      gutter: CSS.supports("scrollbar-gutter", "stable") } : {}),
             ...(o[o.length - 1] === "drawn" ? { drawn: drawn() } : {}) };
  }
  function ops(r) {
    if (r.fresh !== false) reset();
    live = r.live === true;
    const out = r.ops.map(op);
    live = false;
    return { ops: out };
  }
  try {
    const runs = PROG.runs.map((r) => (r.rule ? { rule: r.rule.map((g) => (window.mako.crossing ? window.mako.crossing(g) : "no rule")) } : ops(r)));
    return { runs };
  } catch (e) {
    return { error: String((e && e.stack) || e) };
  } finally {
    delete ipc.postMessage;
    window.removeEventListener("error", caught);
  }
})
