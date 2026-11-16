// What's under the pointer stays still, and a click lands only on it (D127,
// D132, D135, D140; src/wrapper/mod.md, "Keeping what's under the pointer still").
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

  // ---- The click guard (D135, D140), in every frame.
  // What the user does just happens; what the page does under a still
  // pointer never gets a click through. What is under the pointer is what
  // was there when it last stopped: it is learned from the engine's
  // pointer events when the pointer is somewhere new on the screen; an
  // event at the same place (the engine's own, after the page changed or
  // scrolled under a still pointer) teaches nothing.
  //
  // A document that hasn't had the pointer for a while (away) learns only
  // the place from its next event, wherever it is: the pointer was in
  // another document (it left this one, or went into a frame of it), and
  // this one may have been moved or put under it since it stopped. A frame
  // starts away, since it can be put under a still pointer, and so does a
  // page the engine runs this script in again after document.open() (a
  // mark on this world's window, which the rewrite keeps, says so). A
  // top-level page that has just loaded can't know where the pointer
  // stopped, so its first event stands in for the stop.
  const again = window.untitledAnchoring === true;
  window.untitledAnchoring = true;
  let away = !topLevel || again;
  let under = null;
  let links = [];
  let sx = null;
  let sy = null;
  let cx = 0;
  let cy = 0;
  // The links, buttons and forms the element is in, itself among them: a
  // page that wraps the thing under the pointer in a new link or form
  // changes these.
  const actionable = 'a, area, button, input, select, textarea, label, summary, form';
  const linksOf = (el) => {
    const out = [];
    for (let at = el && el.closest(actionable); at; at = at.parentElement && at.parentElement.closest(actionable)) out.push(at);
    return out;
  };
  const take = (el) => {
    under = el;
    links = linksOf(el);
  };
  const frameElement = (el) => el instanceof HTMLIFrameElement || el instanceof HTMLFrameElement
    || el instanceof HTMLObjectElement || el instanceof HTMLEmbedElement;
  // The user's own wheel or key is an action that lasts until it ends: a
  // key at its keyup, unless it began a scroll, and a wheel at once if it
  // can scroll nothing; a scroll they began ends at its scrollend. Then
  // what is under the pointer is taken once, at the pointer's place, and
  // learning stops again. Moving or pressing ends the action too (the
  // move teaches as any move does). A scroll the page makes is no action.
  let acting = false;
  let scrolling = false;
  const retake = () => {
    if (sx !== null && !away) take(document.elementFromPoint(cx, cy));
  };
  const done = () => {
    acting = false;
    scrolling = false;
    retake();
  };
  const learn = (e) => {
    cx = e.clientX;
    cy = e.clientY;
    if (e.screenX === sx && e.screenY === sy && !away) return;
    acting = false;
    const placeOnly = away;
    sx = e.screenX;
    sy = e.screenY;
    away = frameElement(e.target);
    if (!placeOnly) take(e.target);
  };
  listen('mouseover', learn);
  listen('mousemove', learn);
  // The pointer leaves the document: what was under it here is forgotten.
  listen('mouseout', (e) => {
    if (e.relatedTarget) return;
    away = true;
    take(null);
  });
  // Whether a wheel turn can scroll anything: an element it is over that
  // scrolls, or the page, with room left in the turn's direction.
  const room = (top, left, height, width, viewH, viewW, e) =>
    (e.deltaY > 0 && top + viewH < height - 1) || (e.deltaY < 0 && top > 0)
    || (e.deltaX > 0 && left + viewW < width - 1) || (e.deltaX < 0 && left > 0);
  const canScroll = (e) => {
    for (let el = e.target instanceof Element ? e.target : null; el && el !== document.body && el !== document.documentElement;
      el = el.parentElement) {
      if (['auto', 'scroll', 'overlay'].includes(getComputedStyle(el).overflowY)
        && room(el.scrollTop, el.scrollLeft, el.scrollHeight, el.scrollWidth, el.clientHeight, el.clientWidth, e)) return true;
    }
    const page = document.scrollingElement || document.documentElement;
    return room(window.scrollY, window.scrollX, page.scrollHeight, page.scrollWidth, window.innerHeight, window.innerWidth, e);
  };
  listen('wheel', (e) => {
    if (!e.isTrusted) return;
    if (canScroll(e)) acting = true;
    else if (!scrolling) done();
  });
  listen('keydown', (e) => {
    if (e.isTrusted) acting = true;
  });
  listen('keyup', (e) => {
    if (e.isTrusted && acting && !scrolling) done();
  });
  listen('scroll', () => {
    if (acting) scrolling = true;
  });
  listen('scrollend', () => {
    if (acting && scrolling) done();
  });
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
  // The element learned is still the one under the pointer, in the same
  // links and buttons.
  const same = () => {
    if (under === null || !under.isConnected) return false;
    const now = linksOf(under);
    return now.length === links.length && now.every((el, i) => el === links[i]);
  };
  // A press, a release or a context menu from the pointer lands only on
  // that element; a click only after a press that landed, on that element
  // or the nearest element holding both its press and its release (which
  // a drag can make an ancestor). Anything else is stopped, its default
  // action (following a link, say) prevented and its activation spent. A
  // click from the keyboard (detail 0) and the page's own events (not
  // trusted) are left alone.
  let pressed = false;
  const stop = (e) => {
    e.stopImmediatePropagation();
    e.preventDefault();
    spend();
  };
  const press = (e) => {
    if (!e.isTrusted) return;
    if (e.type === 'pointerdown' || e.type === 'mousedown') {
      pressed = e.target === under && same();
      acting = false;
      scrolling = false;
    }
    if (e.target !== under || !same()) stop(e);
  };
  const click = (e) => {
    if (!e.isTrusted || e.detail === 0) return;
    if (!pressed || !same() || !(e.target === under || e.target.contains(under))) stop(e);
  };
  for (const type of ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'contextmenu']) listen(type, press);
  for (const type of ['click', 'auxclick', 'dblclick']) listen(type, click);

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
