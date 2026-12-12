// The terminal page's test hook, built into test-hooks builds only
// (src/wrapper/mod.md, build_terminal). It runs as part of the page's setup script,
// before the page's own scripts, and gives the page a window.mako.screen()
// that returns the terminal's text (every line of its buffer, scrollback
// included), and a window.mako.options() that returns xterm.js's font
// family and size, its columns and rows, its selected text, the screen's
// pointer (CSS cursor) and whether a link's hover underline shows (D249),
// the target address shown on hover, the notice's text and where its
// Open and Dismiss buttons are (their centres, in the page's own
// coordinates), for the integration tests to read. It also tells the browser
// when the page's notice comes on screen, with a message that isn't a
// terminal message ({"type":"test-notice"}), so the browser drops it and
// logs it as ipc-dropped, with the page and its length (a press on the
// question's Open is told the same way, {"type":"test-open-pressed-x…"},
// one x for each click of its count, so its length tells a single press
// from a double click's second): the page's one
// notice, for a paste that is too large, never reaches Rust otherwise.
//
// The page keeps its terminal to itself, so this reaches it by watching two
// globals being set. xterm.js defines window.Terminal when it loads; it is
// replaced with a subclass that remembers the terminal the page makes.
// The page then sets window.mako; screen and options are added to that
// object as it is set. Both are accessor properties on window, so the page's own plain
// assignments go through them unchanged.
"use strict";
(() => {
  let made = null;
  let Terminal;
  Object.defineProperty(window, "Terminal", {
    configurable: true,
    get() { return Terminal; },
    set(T) {
      Terminal = class extends T {
        constructor(...args) {
          super(...args);
          made = this;
        }
      };
    },
  });
  let mako;
  Object.defineProperty(window, "mako", {
    configurable: true,
    get() { return mako; },
    set(value) {
      mako = value;
      if (mako) {
        mako.screen = function () {
          if (!made) return "";
          const lines = [];
          const buf = made.buffer.active;
          for (let i = 0; i < buf.length; i++) lines.push(buf.getLine(i).translateToString(true));
          return lines.join("\n");
        };
        mako.options = function () {
          if (!made) return null;
          const screen = document.querySelector(".xterm-screen");
          // A link's hover underline, not a program's own (SGR 4) or the
          // dashed one xterm.js gives every OSC 8 link, which are classes.
          const spans = document.querySelectorAll('.xterm-rows span:not([class*="xterm-underline-"])');
          return {
            fontFamily: made.options.fontFamily, fontSize: made.options.fontSize, cols: made.cols, rows: made.rows,
            selection: made.getSelection(),
            linkCursor: screen ? getComputedStyle(screen).cursor : null,
            linkUnderlined: [...spans].some((s) => getComputedStyle(s).textDecorationLine.includes("underline")),
            linkTarget: (() => { const t = document.getElementById("link-target"); return t && !t.hidden ? t.textContent : null; })(),
            notice: (() => { const n = document.getElementById("notice"); return n && !n.hidden ? n.innerText : null; })(),
            askButtons: (() => {
              const r = (id) => { const b = document.getElementById(id); if (!b || !b.offsetParent) return null;
                const x = b.getBoundingClientRect(); return [x.left + x.width / 2, x.top + x.height / 2]; };
              return { open: r("ask-open"), dismiss: r("ask-dismiss") };
            })(),
          };
        };
      }
    },
  });
  // The notice element is in the page's body, which comes after this
  // script; it is watched once the document is parsed.
  document.addEventListener("DOMContentLoaded", () => {
    const notice = document.getElementById("notice");
    if (!notice) return;
    // A press on the question's Open, with its click count, told the
    // same way ({"type":"test-open-pressed-<detail>"}), so a test can
    // see where a press landed.
    const open = document.getElementById("ask-open");
    if (open) {
      open.addEventListener("mousedown", (e) => {
        window.ipc.postMessage(JSON.stringify({ type: "test-open-pressed-" + "x".repeat(e.detail) }));
      }, true);
    }
    new MutationObserver(() => {
      if (!notice.hidden) window.ipc.postMessage(JSON.stringify({ type: "test-notice" }));
    }).observe(notice, { attributes: true, attributeFilter: ["hidden"] });
  });
})();
