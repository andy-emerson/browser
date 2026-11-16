// What's under the pointer stays still, and a click lands only on it (D127,
// D132, D135; src/wrapper/mod.md, "Keeping what's under the pointer still").
// Run by the engine at the start of every document, in every frame, in an
// isolated world of the browser's own: it shares the page's DOM but none of
// its scripts' objects, and it has no channel to the browser. The click
// guard runs in every frame; the anchoring only in the top-level page.
// Nothing here waits on a clock: it acts only in the engine's own callbacks
// (events, a MutationObserver and a ResizeObserver).
(() => {
  'use strict';
  const topLevel = window.top === window;

  // Every listener is on the window, in the capture phase, so it runs
  // before any listener of the page's. document.open() takes them away,
  // and the engine then runs this script afresh for the rewritten
  // document, so nothing here puts them back.
  const listen = (type, fn) => window.addEventListener(type, fn, true);

  // ---- The click guard (D135), in every frame.
  // What is under the pointer is learned from the engine's pointer events
  // when the pointer is somewhere new on the screen; an event at the same
  // place (the engine's own, after the page changed or scrolled under a
  // still pointer) teaches nothing. A frame's first event teaches only the
  // place: a frame can be made under a still pointer, so it can't know
  // that the pointer moved.
  let under = null;
  let sx = null;
  let sy = null;
  const learn = (e) => {
    if (e.screenX === sx && e.screenY === sy) return;
    const first = sx === null;
    sx = e.screenX;
    sy = e.screenY;
    if (first && !topLevel) return;
    under = e.target;
  };
  listen('mouseover', learn);
  listen('mousemove', learn);
  // A stopped press still gives the page user activation, which the
  // engine grants before any listener runs. A detached input's
  // showPicker() spends it (it needs activation and uses it up) and shows
  // nothing.
  const spend = () => {
    try {
      document.createElement('input').showPicker();
    } catch (e) {
      // No activation to spend.
    }
  };
  // A press, a release or a context menu from the pointer that lands on
  // anything else, or a click whose target neither is it nor holds it (a
  // click's target is the nearest element holding both its press and its
  // release), is stopped, its default action (following a link, say)
  // prevented and its activation spent. A click from the keyboard (detail
  // 0) and the page's own events (not trusted) are left alone.
  const lands = (e, ancestor) => under !== null && (e.target === under || (ancestor && e.target.contains(under)));
  const guard = (ancestor) => (e) => {
    if (!e.isTrusted || (ancestor && e.detail === 0) || lands(e, ancestor)) return;
    e.stopImmediatePropagation();
    e.preventDefault();
    spend();
  };
  for (const type of ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'contextmenu']) listen(type, guard(false));
  for (const type of ['click', 'auxclick', 'dblclick']) listen(type, guard(true));

  // ---- Anchoring (D127, D132), in the top-level page only.
  // The element under the pointer, anything at all, and the places that
  // keep it where it is on screen: one for each scrolling element around
  // it, innermost first, then one for the page. Each place is a scroller
  // (an element, or null for the page), the child of it that holds the
  // element (the element itself, or the next scrolling element out), and
  // where that child sits in the scroller's content. A scroll of the
  // scroller doesn't change that; a change of layout inside it, above the
  // child, does.
  let held = null;
  let places = [];
  const scrolls = (el) => ['auto', 'scroll', 'hidden', 'overlay'].includes(getComputedStyle(el).overflowY);
  const chain = () => {
    const out = [];
    let child = held;
    for (let el = held.parentElement; el && el !== document.body && el !== document.documentElement; el = el.parentElement) {
      if (scrolls(el)) {
        out.push([el, child]);
        child = el;
      }
    }
    out.push([null, child]);
    return out;
  };
  const offset = (scroller, child) => scroller
    ? child.getBoundingClientRect().top - scroller.getBoundingClientRect().top + scroller.scrollTop
    : child.getBoundingClientRect().top + window.scrollY;
  const remember = () => {
    places = held ? chain().map(([scroller, child]) => [scroller, child, offset(scroller, child)]) : [];
  };
  // What can move the held element without a change to the DOM (a CSS
  // transition or animation, a web font, an image or a video taking its
  // size) is a change of size of something before it: an earlier sibling
  // of it or of one of its ancestors. Those are watched with a
  // ResizeObserver, whose calls come after the engine lays out and before
  // it draws. Only elements newly watched are added, so its first call for
  // each, which it always makes, comes once.
  let watched = new Set();
  const sizes = new ResizeObserver(() => keep());
  const watch = () => {
    const want = new Set();
    for (let el = held; el && el !== document.documentElement; el = el.parentElement) {
      for (let s = el.previousElementSibling; s; s = s.previousElementSibling) want.add(s);
    }
    for (const el of watched) if (!want.has(el)) sizes.unobserve(el);
    for (const el of want) if (!watched.has(el)) sizes.observe(el);
    watched = want;
  };
  const hold = (el) => {
    held = el;
    remember();
    watch();
  };
  // After a change to the page: each scroller, innermost first, scrolls by
  // as much as its child moved inside it, so the element stays where it was
  // on screen whichever part of the page changed. An element no longer in
  // the page is let go.
  function keep() {
    if (!held) return;
    if (!held.isConnected) {
      hold(null);
      return;
    }
    for (const [scroller, child, was] of places) {
      if (!child.isConnected || (scroller && !scroller.isConnected)) break;
      const moved = offset(scroller, child) - was;
      if (moved !== 0) (scroller || window).scrollBy({ top: moved, left: 0, behavior: 'instant' });
    }
    remember();
    watch();
  }
  if (topLevel) {
    // The pointer reaches an element: hold it, before the page's own
    // mouseover can change anything. An embedded frame is one element of
    // this page like any other.
    listen('mouseover', (e) => hold(e.target instanceof Element ? e.target : null));
    // The pointer leaves the page: hold nothing.
    listen('mouseout', (e) => {
      if (!e.relatedTarget) hold(null);
    });
    // Any scroll, the page's or an element's, the user's or the page's
    // own: take the places again, so no scroll is undone by the next change.
    listen('scroll', remember);
    // A resource that finished loading (an image, say) can change its size
    // without any change to the DOM.
    listen('load', keep);
  }

  // Changes to the page: the observer is called once the script that made
  // them has run, before the engine draws the next frame.
  if (topLevel) new MutationObserver(keep).observe(document, { childList: true, subtree: true, attributes: true, characterData: true });
})();
