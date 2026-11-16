// What's under the pointer stays still (D127; src/wrapper/mod.md, "Keeping
// what's under the pointer still"). Run by the engine in every top-level
// page, at document start, in an isolated world of the browser's own: it
// shares the page's DOM but none of its scripts' objects, and it has no
// channel to the browser. Nothing here waits on a clock: it acts only in
// the engine's own callbacks (events and a MutationObserver).
(() => {
  'use strict';
  // The element under the pointer, and where it sits in the document: its
  // top in the viewport plus the window's scroll. A layout change moves
  // that sum; a scroll doesn't.
  let held = null;
  let at = 0;
  const where = () => held.getBoundingClientRect().top + window.scrollY;
  const remember = () => {
    if (held) at = where();
  };
  // After a change to the page: if the held element has moved in the
  // document, scroll the window by as much, so it stays where it was on
  // screen. An element no longer in the page is let go.
  const keep = () => {
    if (!held) return;
    if (!held.isConnected) {
      held = null;
      return;
    }
    const moved = where() - at;
    if (moved !== 0) window.scrollBy({ top: moved, left: 0, behavior: 'instant' });
    remember();
  };
  // The pointer reaches an element: hold it. Capture on the window runs
  // before any listener of the page's on the element, so the place is taken
  // before the page's own mouseover can change anything.
  window.addEventListener('mouseover', (e) => {
    held = e.target instanceof Element ? e.target : null;
    remember();
  }, true);
  // The pointer leaves the page: hold nothing.
  window.addEventListener('mouseout', (e) => {
    if (!e.relatedTarget) held = null;
  }, true);
  // Any scroll, the window's or an element's: take the place again, so a
  // scroll inside an element isn't undone by the next change.
  window.addEventListener('scroll', remember, true);
  // Changes to the page: the observer is called once the script that made
  // them has run, before the engine draws the next frame.
  new MutationObserver(keep).observe(document, { childList: true, subtree: true, attributes: true, characterData: true });
  // A resource that finished loading (an image, say) can change its size
  // without any change to the DOM.
  window.addEventListener('load', keep, true);
})();
