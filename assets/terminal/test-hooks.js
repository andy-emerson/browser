// The terminal page's test hook, built into test-hooks builds only
// (src/wrapper/mod.md, build_terminal). It runs as part of the page's setup script,
// before the page's own scripts, and gives the page a window.ub.screen()
// that returns the terminal's text (every line of its buffer, scrollback
// included), for the integration tests to read.
//
// The page keeps its terminal to itself, so this reaches it by watching two
// globals being set. xterm.js defines window.Terminal when it loads; it is
// replaced with a subclass that remembers the terminal the page makes.
// The page then sets window.ub; screen is added to that object as it is
// set. Both are accessor properties on window, so the page's own plain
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
  let ub;
  Object.defineProperty(window, "ub", {
    configurable: true,
    get() { return ub; },
    set(value) {
      ub = value;
      if (ub) {
        ub.screen = function () {
          if (!made) return "";
          const lines = [];
          const buf = made.buffer.active;
          for (let i = 0; i < buf.length; i++) lines.push(buf.getLine(i).translateToString(true));
          return lines.join("\n");
        };
      }
    },
  });
})();
