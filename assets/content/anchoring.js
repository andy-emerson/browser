// What the user is about to click, or reading, stays still, and a click
// lands only on what was under the pointer (D127, D132, D135, D140; the
// Human's ruling of 2026-11-19; src/wrapper/mod.md, "Keeping what's under
// the pointer still").
// Run by the engine at the start of every document, in every frame, in an
// isolated world of the browser's own: it shares the page's DOM but none of
// its scripts' objects, and it has no channel to the browser. The click
// guard runs in every frame; the anchoring only in the top-level page.
// Nothing here waits on a clock: it acts only in the engine's own callbacks
// (events, MutationObservers and a ResizeObserver).
(() => {
  'use strict';
  const topLevel = window.top === window;

  // Every listener is in the capture phase, on the window (one on the
  // document), so it runs before any listener of the page's. Each acts
  // only on the engine's own events (trusted), never on one the page made
  // (dispatchEvent), and only while this copy is the one running (the
  // mark, below). document.open() takes them all away; the engine runs
  // this script afresh in the rewritten document only if a script runs
  // in it, so this copy puts them back itself (below, "A rewrite").
  const installed = [];
  const listen = (type, fn, target = window) => {
    const f = (e) => {
      if (e.isTrusted && window.untitledAnchoring === me) fn(e);
    };
    installed.push([target, type, f]);
    target.addEventListener(type, f, true);
  };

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
  // mark on this world's window, which the rewrite keeps, says so), and a
  // copy that sees its document rewritten. A top-level page that has just
  // loaded can't know where the pointer stopped, so its first event stands
  // in for the stop. The mark is this copy's own, so that a copy whose
  // document was rewritten, and then run afresh by the engine, knows it is
  // no longer the one running: its listeners and observers then do
  // nothing, so nothing is guarded or anchored twice.
  const me = {};
  const again = window.untitledAnchoring !== undefined;
  window.untitledAnchoring = me;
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
  // In the top-level page this one record is also where the pointer's
  // anchor comes from, so a new element under the pointer chooses the
  // anchor again (below).
  const take = (el) => {
    const was = under;
    under = el;
    links = linksOf(el);
    if (topLevel && el !== was) remember();
  };
  const frameElement = (el) => el instanceof HTMLIFrameElement || el instanceof HTMLFrameElement
    || el instanceof HTMLObjectElement || el instanceof HTMLEmbedElement;
  // The user's own action that moves things under a still pointer is a
  // scroll they start (a turn): a wheel turn, or a scrolling key, that
  // something it is over (a scrolling element, or the page, unless its
  // scrolling is locked) can take in its direction, that reaches the
  // window uncancelled. Its scroll begins with the first scroll event
  // after it and ends at the first scrollend after the user's last turn:
  // then what is under the pointer is taken once, at the pointer's place,
  // and nothing stays open. A turn that has no scroll yet is over at the
  // user's next input or the next scrollend; one hidden from the window
  // (its bubble phase never came) starts nothing. A move or a press during
  // the scroll ends nothing of it (the move teaches as any move does). A
  // wheel turn that scrolls nothing teaches nothing, since nothing moved.
  // A key that scrolls nothing (typing, or a key the page cancelled) is
  // the user doing something too: once it is released, what is under the
  // pointer is taken once, whatever the page did while it was held.
  let turn = false;
  let reached = false;
  let scrolling = false;
  const retake = () => {
    if (sx !== null && !away) take(document.elementFromPoint(cx, cy));
  };
  const settle = () => {
    if (!scrolling) turn = false;
  };
  const learn = (e) => {
    cx = e.clientX;
    cy = e.clientY;
    if (e.screenX === sx && e.screenY === sy && !away) return;
    settle();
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
  // Whether a turn (dx, dy) can scroll anything: an element from `from`
  // out that scrolls on that axis (overflow-x for a sideways turn,
  // overflow-y otherwise), or the page, with room left in its direction,
  // unless the page's own overflow (the root's, or the body's when the
  // root's is visible) locks it.
  const room = (pos, size, view, d) => (d > 0 && pos + view < size - 1) || (d < 0 && pos > 0);
  const scrollsOn = (el, axis) => ['auto', 'scroll', 'overlay'].includes(getComputedStyle(el)[axis]);
  const pageLocked = (axis) => {
    let v = getComputedStyle(document.documentElement)[axis];
    if (v === 'visible' && document.body) v = getComputedStyle(document.body)[axis];
    return v === 'hidden' || v === 'clip';
  };
  const canScroll = (from, dx, dy) => {
    for (let el = from instanceof Element ? from : null; el && el !== document.body && el !== document.documentElement;
      el = el.parentElement) {
      if ((dy && scrollsOn(el, 'overflowY') && room(el.scrollTop, el.scrollHeight, el.clientHeight, dy))
        || (dx && scrollsOn(el, 'overflowX') && room(el.scrollLeft, el.scrollWidth, el.clientWidth, dx))) return true;
    }
    const page = document.scrollingElement || document.documentElement;
    return (dy && !pageLocked('overflowY') && room(window.scrollY, page.scrollHeight, window.innerHeight, dy))
      || (dx && !pageLocked('overflowX') && room(window.scrollX, page.scrollWidth, window.innerWidth, dx));
  };
  // The keys that scroll, by direction; not in a field, where they edit,
  // nor Space on a button, which presses it.
  const keyTurn = { PageDown: [0, 1], ' ': [0, 1], ArrowDown: [0, 1], End: [0, 1], PageUp: [0, -1], ArrowUp: [0, -1],
    Home: [0, -1], ArrowRight: [1, 0], ArrowLeft: [-1, 0] };
  const editing = (el, key) => el instanceof Element
    && el.closest(key === ' ' ? 'input, textarea, select, [contenteditable], button, summary' : 'input, textarea, select, [contenteditable]') !== null;
  // Whether the turn reaches the window uncancelled is known only once
  // the page's own listeners have run: a listener added during the
  // capture phase runs in the window's bubble phase after every one the
  // page had, and looks only at the event it was added for. A turn the
  // page cancels ends, unless its scroll is already going on.
  const start = (e, dx, dy) => {
    settle();
    if (!canScroll(e.target, dx, dy)) return;
    turn = true;
    reached = false;
    window.addEventListener(e.type, (later) => {
      if (later !== e) return;
      if (e.defaultPrevented) settle();
      else reached = true;
    }, { once: true });
  };
  listen('wheel', (e) => start(e, Math.sign(e.deltaX), Math.sign(e.deltaY)));
  let keying = false;
  listen('keydown', (e) => {
    keying = true;
    const keyed = keyTurn[e.key];
    if (keyed && !editing(e.target, e.key)) start(e, keyed[0], keyed[1]);
    else settle();
  });
  listen('keyup', (e) => {
    if (!keying) return;
    keying = false;
    if (!turn) retake();
  });
  listen('scroll', () => {
    if (turn && !scrolling) {
      if (reached) scrolling = true;
      else turn = false;
    }
  });
  listen('scrollend', () => {
    if (!turn) return;
    if (scrolling) retake();
    turn = false;
    scrolling = false;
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
  // trusted, which no listener here acts on) are left alone.
  let pressed = false;
  const stop = (e) => {
    e.stopImmediatePropagation();
    e.preventDefault();
    spend();
  };
  const press = (e) => {
    if (e.type === 'pointerdown' || e.type === 'mousedown') {
      pressed = e.target === under && same();
      settle();
    }
    if (e.target !== under || !same()) stop(e);
  };
  const click = (e) => {
    if (e.detail === 0) return;
    if (!pressed || !same() || !(e.target === under || e.target.contains(under))) stop(e);
  };
  for (const type of ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'contextmenu']) listen(type, press);
  for (const type of ['click', 'auxclick', 'dblclick']) listen(type, click);

  // A rewrite: document.open() empties the document (a change of its
  // children, which this observer sees once the page's script has run)
  // and takes every listener away. If the engine then runs this script
  // afresh (it does when a script runs in the new document), the new copy
  // takes over by its mark. If it doesn't (the page builds the new
  // document with DOM calls, or writes markup with no script in it), this
  // copy goes on: it puts its listeners back (adding one that is still
  // there does nothing, so a page that only replaced its root element
  // loses nothing), and starts again away, as a new copy would, with
  // nothing under the pointer, no turn and no press.
  const rewrites = new MutationObserver((records) => {
    if (window.untitledAnchoring !== me) {
      rewrites.disconnect();
      return;
    }
    if (!records.some((r) => r.removedNodes.length > 0)) return;
    for (const [target, type, f] of installed) target.addEventListener(type, f, true);
    away = true;
    turn = false;
    reached = false;
    scrolling = false;
    keying = false;
    pressed = false;
    take(null);
  });
  rewrites.observe(document, { childList: true });

  // ---- Anchoring, in the top-level page only (D127, D132; the Human's
  // ruling of 2026-11-19, which replaces D158's reliance on the engine's
  // own scroll anchoring). One routine and two anchors:
  //   - pointer anchoring: while the pointer rests on something clickable,
  //     the thing under it stays still;
  //   - our own scroll anchoring: otherwise, the element being read stays
  //     still, chosen as the CSS scroll-anchoring spec chooses its anchor
  //     node (https://drafts.csswg.org/css-scroll-anchoring/).
  // The script doesn't ask whether the engine anchors on its own (WebKitGTK
  // has it only as an experimental feature, off; WKWebView doesn't).
  //
  // Clickable (the Human's list, for now): what is interactive, media and
  // embedded content, and what a page made interactive. Plain structure
  // and text aren't. Something inside a clickable element counts as it
  // (a span in a link is the link), so the element found is the nearest
  // clickable one from the pointer's out, and that is what stays still.
  const clickable = 'a[href], button, input, select, textarea, label, summary, details, '
    + 'img, video, audio, canvas, svg, iframe, object, embed, '
    + '[role], [tabindex], [onclick], [contenteditable]';
  // The pointer's anchor comes from the one record the click guard keeps:
  // the point and the element there when the pointer stopped. If the page
  // took that element out, the anchor is re-found from the point: whatever
  // is there now. The guard's own record is not changed by that, so a
  // click is still stopped until the pointer moves.
  const pointed = () => {
    let el = under;
    if (el !== null && !el.isConnected && sx !== null && !away) el = document.elementFromPoint(cx, cy);
    return el instanceof Element ? el.closest(clickable) : null;
  };

  // Our own scroll anchoring chooses its anchor as the spec does, for the
  // page's own scrolling only. Simplified from the spec, each because
  // nothing here needs more:
  //   - Only the page anchors what is read in it. A scrolling element
  //     inside the page (a panel) has no anchor of its own; something
  //     clickable in one still stays still by pointer anchoring.
  //   - The anchor is an element, never a text node, and its box is its
  //     border box (getBoundingClientRect), not its scrollable overflow.
  //   - Of the priority candidates, only the focused field: the spec's
  //     other one, the match of the engine's find in page, can't be seen
  //     from here. Scroll snapping is not taken into account.
  //   - The spec excludes an absolutely positioned element whose containing
  //     block is outside the scroller; for the page that never happens, so
  //     nothing is excluded for it.
  //   - "Hidden" (the Human's word): an element without a box (display:
  //     none, which the hidden attribute gives) is left out with all it
  //     holds; one with visibility hidden or collapse is never the anchor
  //     itself, but what it holds can be, since that can be visible.
  //   - The page's scroll is taken on the block axis only (y).
  const excluded = (s) => s.display === 'none' || s.position === 'fixed' || s.position === 'sticky'
    || s.overflowAnchor === 'none';
  const veiled = (s) => s.visibility === 'hidden' || s.visibility === 'collapse';
  const clipped = (r) => r.bottom <= 0 || r.top >= window.innerHeight || r.right <= 0 || r.left >= window.innerWidth;
  const whole = (r) => r.top >= 0 && r.bottom <= window.innerHeight && r.left >= 0 && r.right <= window.innerWidth;
  // The spec's candidate examination, over the children of `n` in DOM
  // order: one excluded is skipped with all it holds; one wholly in the
  // viewport is the anchor; one partly in it is the anchor unless
  // something it holds is (the deepest wins); one wholly outside is
  // skipped. An element with display: contents has no box of its own, so
  // only what it holds is examined.
  const examine = (n) => {
    for (const c of n.children) {
      const s = getComputedStyle(c);
      if (excluded(s)) continue;
      if (s.display === 'contents') {
        const got = examine(c);
        if (got) return got;
        continue;
      }
      const r = c.getBoundingClientRect();
      if (clipped(r)) continue;
      if (whole(r) && !veiled(s)) return c;
      const got = examine(c);
      if (got) return got;
      if (!veiled(s)) return c;
    }
    return null;
  };
  // The spec's first choice: the field being typed in, if nothing around
  // it is excluded and it is in the viewport at all.
  const textTypes = ['text', 'search', 'url', 'tel', 'email', 'password', 'number'];
  const typedIn = () => {
    const f = document.activeElement;
    if (!(f instanceof Element)) return null;
    if (!(f.isContentEditable || f.localName === 'textarea' || (f.localName === 'input' && textTypes.includes(f.type)))) {
      return null;
    }
    for (let el = f; el; el = el.parentElement) if (excluded(getComputedStyle(el))) return null;
    return clipped(f.getBoundingClientRect()) ? null : f;
  };
  // No anchor if the page opts out. The spec selects none either while
  // the page is at its top; here that is decided when the page changes
  // (keep, below), not when the anchor is chosen. The spec's engine
  // chooses its anchor in the layout just before the change, which a
  // script can't see; this one is chosen ahead (at the last scroll, stop
  // of the pointer or change), and the engine sends the event of a
  // page's own scroll only at its next frame. A page that scrolls itself from its top and changes before
  // that frame is then measured from an anchor chosen at the top, an
  // element of the view as it last was, rather than from none.
  const reading = () => {
    if (getComputedStyle(document.documentElement).overflowAnchor === 'none') return null;
    return typedIn() || examine(document.documentElement);
  };

  // The anchor, and the places that keep it where it is on screen. For
  // the pointer's: one for each scrolling element around it, innermost
  // first, then one for the page, so that whichever changed, a panel or
  // the page above it, the thing stays still. For the one being read:
  // the page's only. Each place is a scroller (an element, or null for
  // the page), the child of it that holds the anchor (the anchor itself,
  // or the next scrolling element out), and where that child sits in the
  // scroller's content. A scroll of the scroller doesn't change that; a
  // change of layout inside it, above the child, does.
  let anchor = null;
  const scrolls = (el) => ['auto', 'scroll', 'hidden', 'overlay'].includes(getComputedStyle(el).overflowY);
  const chain = (el) => {
    const out = [];
    let child = el;
    for (let at = el.parentElement; at && at !== document.body && at !== document.documentElement; at = at.parentElement) {
      if (scrolls(at)) {
        out.push([at, child]);
        child = at;
      }
    }
    out.push([null, child]);
    return out;
  };
  const offset = (scroller, child) => scroller
    ? child.getBoundingClientRect().top - scroller.getBoundingClientRect().top + scroller.scrollTop
    : child.getBoundingClientRect().top + window.scrollY;
  // What can move the anchor without a change to the DOM (a CSS
  // transition or animation, a web font, an image or a video taking its
  // size) is a change of size of something before it: an earlier sibling
  // of it or of one of its ancestors. Those are watched with a
  // ResizeObserver, whose calls come after the engine lays out and before
  // it draws. Only elements newly watched are added, so its first call for
  // each, which it always makes, comes once.
  let watched = new Set();
  const sizes = new ResizeObserver(() => keep([]));
  const watch = () => {
    const want = new Set();
    for (let el = anchor && anchor.el; el && el !== document.documentElement; el = el.parentElement) {
      for (let s = el.previousElementSibling; s; s = s.previousElementSibling) want.add(s);
    }
    for (const el of watched) if (!want.has(el)) sizes.unobserve(el);
    for (const el of want) if (!watched.has(el)) sizes.observe(el);
    watched = want;
  };
  // Choose the anchor (the pointer's when it applies, else the one being
  // read) and measure it. Called whenever what it would choose can have
  // changed: the pointer stopped somewhere else, anything scrolled, and
  // after every adjustment, so the next change is measured from where
  // things are now.
  function remember() {
    const el = pointed();
    const read = el ? null : reading();
    anchor = el || read
      ? { el: el || read, reading: !el, places: (el ? chain(el) : [[null, read]]).map(([s, c]) => [s, c, offset(s, c)]) }
      : null;
    watch();
  }
  // After a change to the page: each scroller, innermost first, scrolls by
  // exactly as much as the anchor's place in it moved, so the anchor is
  // where it was on screen; then the anchor is chosen and measured again,
  // so a second call for the same change (the ResizeObserver's after the
  // MutationObserver's, say) finds it moved by nothing: one change, one
  // scroll. An anchor no longer in the page moves nothing.
  //
  // The anchor being read is also left alone where the spec suppresses
  // its adjustment. Simplified: the spec's trigger is a change to the
  // position, offsets, margins, padding, size or transform of the anchor
  // or of anything around it up to the scroller; here, a change of any
  // attribute of those elements (their style, their class), which is how a
  // script makes one. A change made by a style sheet alone, and the
  // spec's other trigger, an element in the scroller becoming or ceasing
  // to be absolutely positioned, aren't seen. And none while the page is
  // at its top, the spec's last, and its rule for choosing none there.
  //
  // A copy whose document was rewritten (above) stops for good.
  function keep(records) {
    if (window.untitledAnchoring !== me) {
      sizes.disconnect();
      changes.disconnect();
      return;
    }
    if (anchor !== null && anchor.el.isConnected && !(anchor.reading
      && (!(window.scrollY > 0) || records.some((r) => r.type === 'attributes' && r.target.contains(anchor.el))))) {
      for (const [scroller, child, was] of anchor.places) {
        if (!child.isConnected || (scroller && !scroller.isConnected)) break;
        (scroller || window).scrollBy({ top: offset(scroller, child) - was, left: 0, behavior: 'instant' });
      }
    }
    remember();
  }
  const changes = new MutationObserver(keep);
  if (topLevel) {
    // Any scroll, the page's or an element's, the user's or the page's
    // own: choose and measure again, so no scroll is undone by the next
    // change (the spec's anchor is chosen afresh after a scroll too).
    listen('scroll', remember);
    // A resource that finished loading (an image, say) can change its size
    // without any change to the DOM.
    listen('load', () => keep([]));
    // Changes to the page: the observer is called once the script that
    // made them has run, before the engine draws the next frame.
    changes.observe(document, { childList: true, subtree: true, attributes: true, characterData: true });
  }
})();
