// The pane's drag diagnostic (test-hooks builds only; wrapper/mod.md,
// `pane_test_hooks`): set up before the pane's page runs, it shows where
// the page is told a drag is, and tells Rust. While a drag is over the
// pane it draws a small crosshair at the clientX, clientY each dragover,
// dragenter and drop carries, outlines what the pane's preview shows (the
// page's copy, or the new row's line), and labels both: the point, the
// row under it, and the target shown. Greys only. And it sends Rust a
// `drag-sample` (the point, screenX and screenY, the view's inner size,
// devicePixelRatio, the row under the point and the target shown) when
// the drag is first seen over the pane, each time the row under the point or the target
// shown changes, and at the drop; Rust logs it with the pointer's own
// place as the system has it (wrapper `pointer_in`). Its elements have no
// id and no data-mako, take no pointer events, and live outside the list,
// so the pane and the tests' hooks don't see them.
(() => {
  let parts = null;
  let inside = false;
  let last = null;
  function make() {
    if (parts) return parts;
    const fixed = (el, css) => {
      Object.assign(el.style, { position: "fixed", pointerEvents: "none", zIndex: "2147483647", display: "none" }, css);
      document.documentElement.appendChild(el);
      return el;
    };
    const line = (css) => fixed(document.createElement("div"),
      Object.assign({ background: "#1e1e1e", boxShadow: "0 0 0 1px #ffffff" }, css));
    parts = {
      h: line({ width: "21px", height: "1px" }),
      v: line({ width: "1px", height: "21px" }),
      ring: fixed(document.createElement("div"), { border: "2px dashed #1e1e1e", boxShadow: "0 0 0 1px #ffffff", boxSizing: "border-box" }),
      label: fixed(document.createElement("div"), {
        font: "11px/1.3 ui-monospace, Menlo, monospace", background: "#e6e6e6", color: "#1e1e1e",
        border: "1px solid #5f5f5f", borderRadius: "3px", padding: "1px 4px", whiteSpace: "pre",
      }),
    };
    return parts;
  }
  function hide() {
    inside = false;
    last = null;
    if (parts) for (const el of Object.values(parts)) el.style.display = "none";
  }
  const rowName = (el) => (el && el.dataset && el.dataset.mako ? el.dataset.mako.replace(/^row /, "") : null);
  // What the preview shows, as drawn (as the tests' pane-drag hook reads it).
  function shownNow() {
    const s = document.querySelector("#list .preview");
    if (!s) return { el: null, text: "nothing" };
    const b = s.getBoundingClientRect();
    if (s.dataset.mako === "preview-row") {
      const mid = b.top + b.height / 2;
      const rows = [...document.querySelectorAll("#list .row")].filter((r) => r.getBoundingClientRect().height > 0);
      const above = rows.filter((r) => { const q = r.getBoundingClientRect(); return q.top + q.height / 2 < mid; }).pop();
      const below = rows.find((r) => { const q = r.getBoundingClientRect(); return q.top + q.height / 2 >= mid; });
      return { el: s, text: `new row between ${rowName(above) || "top"} and ${rowName(below) || "end"}` };
    }
    const row = s.closest(".row");
    const place = [...row.querySelectorAll(".pill")]
      .filter((p) => p !== s && p.getBoundingClientRect().width > 0 && p.getBoundingClientRect().left < b.left).length;
    return { el: s, text: `${s.dataset.mako.slice(8)} to place ${place} of ${rowName(row)}` };
  }
  function sample(kind, e, row, shown) {
    try {
      window.ipc.postMessage(JSON.stringify({
        type: "drag-sample", event: kind, x: e.clientX, y: e.clientY, sx: e.screenX, sy: e.screenY,
        w: window.innerWidth, h: window.innerHeight, dpr: window.devicePixelRatio, row, shown,
      }));
    } catch (err) {
      // No IPC: nothing to tell.
    }
  }
  function seen(kind, e) {
    const p = make();
    const x = e.clientX;
    const y = e.clientY;
    Object.assign(p.h.style, { display: "block", left: `${x - 10}px`, top: `${y}px` });
    Object.assign(p.v.style, { display: "block", left: `${x}px`, top: `${y - 10}px` });
    const under = document.elementFromPoint(x, y);
    const row = rowName(under && under.closest && under.closest("#list .row"));
    const shown = shownNow();
    if (shown.el) {
      const b = shown.el.getBoundingClientRect();
      Object.assign(p.ring.style, { display: "block", left: `${b.left - 2}px`, top: `${b.top - 2}px`,
                                    width: `${b.width + 4}px`, height: `${b.height + 4}px` });
    } else {
      p.ring.style.display = "none";
    }
    p.label.textContent = `${kind} ${Math.round(x)},${Math.round(y)} over ${row || "no row"}\n${shown.text}`;
    const right = x + 14 + 200 > window.innerWidth;
    Object.assign(p.label.style, { display: "block", top: `${Math.min(y + 14, window.innerHeight - 34)}px`,
                                   left: right ? "auto" : `${x + 14}px`, right: right ? `${window.innerWidth - x + 14}px` : "auto" });
    const now = `${row}|${shown.text}`;
    if (kind === "drop") sample("drop", e, row, shown.text);
    else if (!inside) sample("enter", e, row, shown.text);
    else if (now !== last) sample("change", e, row, shown.text);
    inside = kind !== "drop";
    last = now;
  }
  // Bubbling to the document, so after the pane's own listeners (on the
  // list) have shown the drop.
  for (const kind of ["dragenter", "dragover", "drop"]) document.addEventListener(kind, (e) => seen(kind, e));
  document.addEventListener("dragend", hide);
  document.addEventListener("dragleave", (e) => {
    if (e.clientX <= 0 || e.clientY <= 0 || e.clientX >= window.innerWidth || e.clientY >= window.innerHeight) hide();
  });
})();
