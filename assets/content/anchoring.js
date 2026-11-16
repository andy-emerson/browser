// What's under the pointer stays still, and a click lands only on it (D127,
// D132, D135; src/wrapper/mod.md, "Keeping what's under the pointer still"). Run by the engine in every
// top-level page, at document start, in an isolated world of the browser's
// own: it shares the page's DOM but none of its scripts' objects, and it
// has no channel to the browser. Nothing here waits on a clock: it acts
// only in the engine's own callbacks (events and a MutationObserver).
(() => {
  'use strict';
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
  // After a change to the page: each scroller, innermost first, scrolls by
  // as much as its child moved inside it, so the element stays where it was
  // on screen whichever part of the page changed. An element no longer in
  // the page is let go.
  const keep = () => {
    if (!held) return;
    if (!held.isConnected) {
      held = null;
      places = [];
      return;
    }
    for (const [scroller, child, was] of places) {
      if (!child.isConnected || (scroller && !scroller.isConnected)) break;
      const moved = offset(scroller, child) - was;
      if (moved !== 0) (scroller || window).scrollBy({ top: moved, left: 0, behavior: 'instant' });
    }
    remember();
  };
  // The pointer reaches an element: hold it. Capture on the window runs
  // before any listener of the page's on the element, so the places are
  // taken before the page's own mouseover can change anything. An embedded
  // frame is one element of this page like any other.
  window.addEventListener('mouseover', (e) => {
    held = e.target instanceof Element ? e.target : null;
    remember();
  }, true);
  // The pointer leaves the page: hold nothing.
  window.addEventListener('mouseout', (e) => {
    if (!e.relatedTarget) {
      held = null;
      places = [];
    }
  }, true);
  // Any scroll, the page's or an element's, the user's or the page's own:
  // take the places again, so no scroll is undone by the next change.
  window.addEventListener('scroll', remember, true);
  // Changes to the page: the observer is called once the script that made
  // them has run, before the engine draws the next frame.
  new MutationObserver(keep).observe(document, { childList: true, subtree: true, attributes: true, characterData: true });
  // A resource that finished loading (an image, say) can change its size
  // without any change to the DOM.
  window.addEventListener('load', keep, true);

  // A click lands only on what was under the pointer when it last moved
  // (D135). What is under it is learned from the engine's pointer events
  // when the pointer is somewhere new on the screen; an event at the same
  // place (the engine's own, after the page changed or scrolled under a
  // still pointer) teaches nothing.
  let under = null;
  let sx = null;
  let sy = null;
  const learn = (e) => {
    if (e.screenX === sx && e.screenY === sy) return;
    sx = e.screenX;
    sy = e.screenY;
    under = e.target;
  };
  window.addEventListener('mouseover', learn, true);
  window.addEventListener('mousemove', learn, true);
  // A press, a release or a click from the pointer that lands on anything
  // else is stopped before any listener of the page's (capture on the
  // window comes first) and without its default action (following a link,
  // say). A click's target is the nearest element holding both its press
  // and its release, so it may hold what is under the pointer rather than
  // be it. A click from the keyboard (no pointer: detail 0) and the page's
  // own events (not trusted) are left alone.
  const lands = (e, ancestor) => under !== null && (e.target === under || (ancestor && e.target.contains(under)));
  const guard = (ancestor) => (e) => {
    if (!e.isTrusted || (ancestor && e.detail === 0) || lands(e, ancestor)) return;
    e.stopImmediatePropagation();
    e.preventDefault();
  };
  for (const type of ['pointerdown', 'mousedown', 'pointerup', 'mouseup']) window.addEventListener(type, guard(false), true);
  for (const type of ['click', 'auxclick', 'dblclick']) window.addEventListener(type, guard(true), true);
})();
