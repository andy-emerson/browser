// What the user is about to click, or reading, stays still, and a click
// lands only on what was under the pointer (D127, D132, D135, D140; the
// Human's ruling of 2026-11-19; src/wrapper/mod.md, "Keeping what's under
// the pointer still").
// Run by the engine at the start of every document, in every frame, in an
// isolated world of the browser's own: it shares the page's DOM but none of
// its scripts' objects. Its one channel to the browser is the click
// guard's message, in that world only (below, "The guard at the widget").
// The click guard runs in every frame; the anchoring only in the
// top-level page.
// Nothing here waits on a clock: it acts only in the engine's own callbacks
// (events, MutationObservers and a ResizeObserver).
(() => {
  'use strict';
  const topLevel = window.top === window;

  // Every listener is in the capture phase, on the window (one on the
  // document), so it runs before any listener of the page's. Each acts
  // only on the engine's own events (trusted), never on one the page made
  // (dispatchEvent), and only while this copy is the one running (the
  // mark, below). document.open() takes them all away, and the engine
  // doesn't always run this script afresh in the rewritten document, so
  // this copy puts them back itself (below, "A rewrite").
  const installed = [];
  const listen = (type, fn, target = window) => {
    const f = (e) => {
      if (e.isTrusted && window.makoAnchoring === me) fn(e);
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
  // this one may have been moved or put under it since it stopped; unless
  // it is back where it left this document, on the same element in the
  // same links, buttons and forms (`left`, below), which is then known
  // again. (A
  // document around a frame the pointer is in hears none of the moves in
  // it, so it doesn't know where in the frame the pointer is.) A frame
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
  const again = window.makoAnchoring !== undefined;
  window.makoAnchoring = me;
  let away = !topLevel || again;
  // Whether the pointer is over this document itself (not off it, nor in
  // a frame of it): what the guard at the widget is told about.
  let here = false;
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
  // The guard at the widget (Q37). The page can see a press before the
  // guard below does: document.open() takes this script's listeners
  // away, and a page that adds its own on the window at once, before
  // this script can put them back (the engine gives no synchronous way:
  // no mutation event reaches this world during document.open(), probed
  // in WebKitGTK 2.4x), has them run first, since a target's listeners
  // run in the order they were added, whatever world added them. So the
  // browser itself holds the press back, before the engine sees it: this
  // copy tells it, through a message handler that exists only in this
  // world (window.webkit here is this world's, not the page's), whether a
  // press at the still pointer would be stopped here, each time that can
  // have changed; the browser drops every press while any copy says so,
  // and forgets them all when the pointer moves (D135: any movement
  // re-learns). The guard below stays, learning as it always has: it
  // stops what no copy can tell (a link put over the pointer's spot in a
  // frame's area, below), and it is all there is where the browser has no
  // such handler. A message is "<copy> 0", or
  // "<copy> 1 <x> <y>" with the place on the screen where this copy last
  // learned the pointer (the browser disregards a 1 for a place the
  // pointer has since left: it was sent before this copy saw the move),
  // or "<copy> 1" with no place when the pointer is in a frame of this
  // document (whose moves this copy doesn't hear), sent only when it
  // differs from the last one.
  const copy = Math.random().toString(36).slice(2);
  let sent = false;
  function tell(blocked) {
    if (blocked === sent) return;
    sent = blocked;
    try {
      window.webkit.messageHandlers.makoGuard.postMessage(copy + (!blocked ? ' 0' : here ? ` 1 ${sx} ${sy}` : ' 1'));
    } catch (e) {
      // No handler: the browser doesn't guard at the widget.
    }
  }
  // Only a copy that knows what is under the pointer tells: one that
  // knows only the place (a frame the pointer just came into) would say 1
  // until its next event, and a press can come between. The pointer is
  // over this document, or in a frame of it: then what it learned is the
  // frame's element, at the place the pointer came into the frame (its
  // moves in the frame aren't heard here), so the frame replaced, or moved
  // from that place, is told; something put over the pointer's spot
  // elsewhere in the frame's area isn't, and is the guard's below.
  function check() {
    if (window.makoAnchoring === me && under !== null) {
      tell((here || frameElement(under)) && !(document.elementFromPoint(cx, cy) === under && same()));
    }
  }
  // In the top-level page this one record is also where the pointer's
  // anchor comes from, so a new element under the pointer chooses the
  // anchor again (below). New as the anchor sees it: inside an open shadow
  // root (`inside`, below), since an event's target, here outside the
  // component, is the component itself wherever in it the pointer is
  // (the engine retargets it), so a move from the component's margin onto
  // its own button would otherwise choose nothing again. Only a target
  // with an open shadow root (a component) is looked into, so a move
  // anywhere else makes no hit test.
  let deep = null;
  const take = (el) => {
    const was = deep;
    under = el;
    deep = el instanceof Element ? inside(el) : el;
    links = linksOf(el);
    if (topLevel && deep !== was) remember();
    check();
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
  // What was under the pointer when it left the document, and where
  // (below, "The pointer leaves"), until the next event.
  let left = null;
  const learn = (e) => {
    cx = e.clientX;
    cy = e.clientY;
    if (e.screenX === sx && e.screenY === sy && !away) return;
    settle();
    // Back where the pointer left the document, on the same element in
    // the same links, buttons and forms: the pointer is over the element
    // that was under it when it last stopped, so that is known again. The
    // document was taken from under a still pointer and put back (its row
    // shown again: a hidden page's view is moved off the window, and
    // WebKit gives the page a mouseout then, and a mouseover when it is
    // back, unless the whole crossing doesn't reach WebKit, as sometimes
    // happens), or the pointer went out and came back to the same pixel.
    // An event anywhere else in between drops what was kept.
    const now = away && left !== null && e.target === left.el ? linksOf(e.target) : null;
    const back = now !== null && e.screenX === left.sx && e.screenY === left.sy
      && now.length === left.links.length && now.every((el, i) => el === left.links[i]);
    left = null;
    const placeOnly = away && !back;
    sx = e.screenX;
    sy = e.screenY;
    away = frameElement(e.target);
    here = !away;
    // The browser forgets what it was told at every move (below). Once
    // this copy knows what is under the pointer it tells it again,
    // whatever it told it last: a 1 sent before this copy saw the move may
    // reach the browser after the move.
    sent = placeOnly ? false : null;
    if (!placeOnly) take(e.target);
  };
  listen('mouseover', learn);
  listen('mousemove', learn);
  // The pointer leaves the document: what was under it here is forgotten,
  // and kept aside with the place it left from (`left`, above), if this
  // copy knew it.
  listen('mouseout', (e) => {
    if (e.relatedTarget) return;
    left = !away && under !== null ? { el: under, links, sx: e.screenX, sy: e.screenY } : null;
    away = true;
    here = false;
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
    check();
  });
  listen('scrollend', () => {
    if (turn) {
      if (scrolling) retake();
      turn = false;
      scrolling = false;
    }
    check();
  });
  // What moves without a change to the DOM or a scroll: a transition or
  // an animation that ended, a resource that loaded (the document's load
  // events, below in the top-level page; here for every frame).
  for (const type of ['transitionend', 'animationend']) listen(type, check);
  listen('load', check, document);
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
  // The link under a press or Enter, for a lane that waits until it is
  // selected (D218): its address and its text, through the guard's handler.
  // Registered before the press listeners, so a press this guard stops
  // still names the link.
  // An SVG <a> has no innerText, and its href is an animated string, not
  // the address: that is its href attribute, resolved against the page.
  const linkText = (el) => (el.innerText || el.textContent || "").replace(/\s+/g, " ").trim().slice(0, 200);
  const linkHref = (el) => {
    if (typeof el.href === "string") return el.href;
    try {
      return new URL(el.getAttribute("href"), el.baseURI).href;
    } catch (err) {
      return null;
    }
  };
  const noteLink = (e) => {
    if (e.type === "keydown" && e.key !== "Enter") return;
    const el = e.target instanceof Element ? e.target.closest("a[href], area[href]") : null;
    if (!el) return;
    const href = linkHref(el);
    if (!href) return;
    try {
      window.webkit.messageHandlers.makoGuard.postMessage("L\t" + href + "\t" + linkText(el));
    } catch (err) {
      // No handler: the lane's title stays empty until the page loads.
    }
  };
  for (const type of ["pointerdown", "auxclick", "keydown"]) listen(type, noteLink);
  for (const type of ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'contextmenu']) listen(type, press);
  for (const type of ['click', 'auxclick', 'dblclick']) listen(type, click);

  // ---- A local page's link out of its folder (the Human's ruling of
  // 2026-12-05 06:22, (a); src/wrapper/macos.md, "A local page's links
  // out of its folder"). A link the user clicks on a local page opens a
  // Markdown or table file wherever it is; any other file only in the
  // page's folder or below. WebKit on macOS reads a local page's folder
  // only, and drops a link out of it before the browser is asked, so this
  // reports such a click to the browser and prevents its default: one to
  // a viewer's file (viewerFile) the browser judges as a followed link and
  // opens itself; one to any other file it refuses, with its notice,
  // rather than leave the click doing nothing. Only on macOS (WebKitGTK follows
  // such a link itself), through the guard's handler, in this world only;
  // only in the top-level page, and only for the user's own click (listen: trusted),
  // not stopped by the guard above (registered before this), on a file:
  // link with no host, out of the page's folder, with no target naming
  // another window:
  // the primary button with no modifier opens it here, the middle button
  // or ⌘ behind. Return on a focused link is reported when the engine's
  // click from the key is trusted.
  // The viewers' files by name, as the browser names them
  // (viewer::markdown::is_md, grid::OPENS_BY_ITSELF); the browser judges
  // each again by its own rule.
  const viewerFile = /\.(md|csv|tsv|parquet|pq|arrow|ipc|feather)$/i;
  const fileLink = (e) => {
    const handler = window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.makoGuard;
    if (!handler || !navigator.platform.startsWith('Mac') || location.protocol !== 'file:' || e.defaultPrevented) return;
    const behind = e.button === 1 || (e.button === 0 && e.metaKey);
    if (!behind && (e.button !== 0 || e.ctrlKey || e.shiftKey || e.altKey)) return;
    const el = e.target instanceof Element ? e.target.closest('a[href], area[href]') : null;
    if (!el) return;
    const named = (el.getAttribute('target') || '').toLowerCase();
    if (named !== '' && named !== '_self' && named !== '_top') return;
    let to;
    try {
      to = new URL(linkHref(el));
    } catch (err) {
      return;
    }
    // A file: link with a host (file://server/...) is no local file here:
    // WebKit handles it as before.
    if (to.protocol !== 'file:' || to.host !== '') return;
    to.hash = '';
    // Judged by the decoded path, as the browser judges it: a slash hidden
    // by its encoding (%2F, %5C) makes a path that reads as the folder's
    // but leads elsewhere, so such a link counts as out of the folder.
    // A path that doesn't decode (a bare %, %ZZ, bytes that aren't UTF-8)
    // can't be judged as the browser would read it, so it counts as out of
    // the folder and as no viewer's file: refused, with the notice.
    let path = null;
    try {
      path = decodeURIComponent(to.pathname);
    } catch (err) {
      path = null;
    }
    const hidden = path === null || /%2f|%5c/i.test(to.pathname);
    if (!hidden && to.href.startsWith(new URL('.', location.href).href)) return;
    e.preventDefault();
    const how = path !== null && viewerFile.test(path) ? (behind ? 'behind' : 'here') : 'refused';
    try {
      handler.postMessage('F\t' + how + '\t' + to.href);
    } catch (err) {
      // The handler went: the link stays where WebKit left it.
    }
  };
  if (topLevel) for (const type of ['click', 'auxclick']) listen(type, fileLink);

  // A web page's link to a file: address (the Human's rulings of
  // 2026-12-08 and 2026-12-09): WebKit refuses it without asking the
  // browser, so the user's own click on one, in the top-level page, is
  // reported and its default prevented; the browser asks before it
  // opens. Reported: a click of the primary button (plain, or with Ctrl
  // or ⌘), a middle click (auxclick), and Return on a focused link
  // (the engine's click from the key, trusted, with the key's Ctrl or ⌘),
  // each with its button and modifiers, from which the browser tells a
  // link opened behind from one opened here (ui::opens_behind); a click
  // with Shift or Alt is left to WebKit, which refuses it. Reported with
  // the page's origin as this script sees it (the browser checks it
  // against the page it holds) and whether the link names another window
  // (its target, or the page's <base target>), which opens in a new lane.
  // A download attribute is ignored.
  // The address is the one pressed: the link, its address, its target and
  // the button are noted at the user's press (pointerdown), and a click
  // whose link, address or button isn't that one, as when the page swaps
  // the address or moves what was pressed into another link, is
  // prevented and not reported. A press vouches for one click only: a
  // click of the primary button, or an auxclick of the middle one, from a
  // pointer forgets it, reported or not (a Shift- or Alt-click left to
  // WebKit too), and so does a rewrite (document.open(), below). An
  // auxclick of another button (the right one, back, forward) returns
  // before forgetting, which is harmless: it is never reported; its own
  // press, if no other button was held, had a pointerdown, which noted no
  // link (only the primary and middle buttons note one); and a press
  // noted before it vouches only for a click of its own button. WebKitGTK gives a held button no click once another button
  // has clicked (probed), so there one press can't make two clicks
  // anyway; the forgetting keeps the rule on an engine that would. A
  // click that is part of a double click (detail 2 or more) is never
  // reported, so a double click asks once. A click from a key
  // (detail 0) has no press: it is reported as a key's, and the browser
  // always asks for it. The origin is the page's own (self.origin: "null"
  // when sandboxed), sent with the page's address, which the browser
  // checks against the page it holds. Both systems. Known limits:
  // - A link inside a shadow root, or an SVG link, isn't found by
  //   closest() from the event's target, and is left to WebKit, which
  //   refuses it.
  // - After document.open() this script puts its listeners back only
  //   once it sees the rewrite, so a page's own capture listener on the
  //   window can then run before ours. In that case the swap-at-press
  //   guard doesn't hold: the page can change the link's address at the
  //   press before this script notes it, and the click is reported with
  //   the changed address. It is still the user's own click, and the
  //   question names the address that would open. Opened with no
  //   question only if the changed address is a file Open was already
  //   remembered for, from this site, while trusted (memory is per file):
  //   the page can't reach any other file this way. The press
  //   noted before the rewrite is forgotten, so it can't vouch for a
  //   later click. Untested: the harness can't order the page's listener
  //   ahead of ours reliably.
  // - A tap with no pointerdown before its click is prevented and not
  //   reported: the link does nothing (it fails closed).
  // - A click counted as the second of a double click (a click soon
  //   after a near miss, say) is prevented and not reported: it does
  //   nothing; click again (it fails closed).
  const linkLane = (el) => {
    const base = document.querySelector('base[target]');
    const named = (el.getAttribute('target') ?? (base ? base.getAttribute('target') : '') ?? '').toLowerCase();
    return named !== '' && named !== '_self' && named !== '_top' && named !== '_parent';
  };
  let pressedLink = null;
  let pressedHref = null;
  let pressedLane = false;
  let pressedButton = null;
  const forgetPress = () => {
    pressedLink = null;
    pressedHref = null;
    pressedLane = false;
    pressedButton = null;
  };
  const pressLink = (e) => {
    const el = (e.button === 0 || e.button === 1) && e.target instanceof Element ? e.target.closest('a[href], area[href]') : null;
    pressedLink = el;
    pressedHref = el ? linkHref(el) : null;
    pressedLane = el ? linkLane(el) : false;
    pressedButton = el ? e.button : null;
  };
  const webFileLink = (e) => {
    const handler = window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.makoGuard;
    if (!handler || !/^https?:$/.test(location.protocol)) return;
    if (e.button !== (e.type === 'auxclick' ? 1 : 0)) return;
    const keyed = e.detail === 0 && e.type === 'click';
    const press = { link: pressedLink, href: pressedHref, lane: pressedLane, button: pressedButton };
    if (!keyed) forgetPress();
    if (e.shiftKey || e.altKey) return;
    const el = e.target instanceof Element ? e.target.closest('a[href], area[href]') : null;
    if (!el) return;
    const href = linkHref(el);
    if (!href || !/^file:/i.test(href)) return;
    if (e.detail > 1 || (!keyed && (el !== press.link || href !== press.href || e.button !== press.button))) {
      e.preventDefault();
      return;
    }
    const newLane = keyed ? linkLane(el) : press.lane;
    const page = location.href.split('#')[0];
    // The button (p primary, m middle, k a key) and then the modifiers
    // held, c for Ctrl and m for ⌘.
    const how = (keyed ? 'k' : e.button === 1 ? 'm' : 'p') + (e.ctrlKey ? 'c' : '') + (e.metaKey ? 'm' : '');
    e.preventDefault();
    try {
      handler.postMessage(['W', self.origin, page, newLane ? '1' : '0', how, href].join('\t'));
    } catch (err) {
      // The handler went: the link does what WebKit does with it.
    }
  };
  if (topLevel) {
    listen('pointerdown', pressLink);
    listen('click', webFileLink);
    listen('auxclick', webFileLink);
  }

  // A rewrite: document.open() empties the document (a change of its
  // children, which this observer sees once the page's script has run)
  // and takes every listener away. If the engine then runs this script
  // afresh (WebKitGTK does when markup is written into the new document,
  // or it is closed), the new copy takes over by its mark. If it doesn't
  // (the page builds the new document with DOM calls and leaves it open),
  // this copy goes on: it puts its listeners back (adding one that is still
  // there does nothing, so a page that only replaced its root element
  // loses nothing), and starts again away, as a new copy would, with
  // nothing under the pointer, no turn and no press.
  const rewrites = new MutationObserver((records) => {
    if (window.makoAnchoring !== me) {
      // Rewritten under the pointer, and run afresh: the fresh copy knows
      // nothing of the pointer yet, so this one tells the browser.
      if (here) tell(true);
      rewrites.disconnect();
      shifted.disconnect();
      return;
    }
    if (!records.some((r) => r.removedNodes.length > 0)) return;
    for (const [target, type, f] of installed) target.addEventListener(type, f, true);
    away = true;
    left = null;
    turn = false;
    reached = false;
    scrolling = false;
    keying = false;
    pressed = false;
    // The noted press of a link is forgotten too (see webFileLink).
    forgetPress();
    take(null);
    if (here) tell(true);
  });
  rewrites.observe(document, { childList: true });

  // ---- Anchoring, in the top-level page only (D127, D132; the Human's
  // ruling of 2026-11-19, which replaces D158's reliance on the engine's
  // own scroll anchoring). One routine and two anchors:
  //   - pointer anchoring: while the pointer rests on something clickable
  //     that has a box, the thing under it stays still. A floating box the
  //     page positions itself (computed position fixed or absolute) is
  //     that thing too, unless it overlays other clickable content, in
  //     which case what is underneath it is held (the Human's ruling of
  //     2026-11-26, option A). An element with an empty box is never the
  //     anchor, of either kind;
  //   - our own scroll anchoring: otherwise, the element being read stays
  //     still, chosen as the CSS scroll-anchoring spec chooses its anchor
  //     node (https://drafts.csswg.org/css-scroll-anchoring/).
  // The script doesn't ask whether the engine anchors on its own (WebKitGTK
  // has it only as an experimental feature, off; WKWebView doesn't).
  //
  // Clickable (D158's list, as the Human narrowed it in M5's Q30, and as
  // its review widened it by D158's own reason, resting on a control
  // suggests a click; the Human's ruling of 2026-11-21 took two of the
  // review's rules out again): links (a[href], area[href]); buttons and
  // fields (an editable region is a field); labels and summary; video and
  // audio with controls; an element with an interactive ARIA role (a row
  // only when it can take the focus, with a tabindex of any value: a grid
  // moves the focus between its rows with tabindex -1); one with a tabindex
  // of 0 or more (-1 only lets a script focus it: a page gives it to
  // containers such as its main); and one with an onclick attribute.
  // Containers aren't clickable: structure, text, a container with a
  // landmark role (<main role="main">), media without controls and embedded
  // content, an embedded frame among it. Nor is an element by its cursor. A
  // page can give the pointer cursor to a wrapper around all of it, and an
  // embedded frame can fill its page; counted, either would be what is held
  // wherever the pointer rests, which holds nothing inside it still and
  // leaves our own scroll anchoring nothing to do: anchoring would be off
  // everywhere on that page. The cost: a button made by script (a listener
  // this world can't see, on a plain element) and a control in a frame
  // aren't held still. That costs comfort only: the click guard (D135,
  // D140) still stops a click on whatever came under the still pointer.
  // Something inside a clickable element counts as it (a span in a link is
  // the link), so the element found is the nearest clickable one from the
  // pointer's out, and that is what stays still. A role is a list of words,
  // the first the page's choice and the rest fallbacks; any of them
  // interactive counts.
  const roles = ['button', 'link', 'checkbox', 'radio', 'menuitem', 'menuitemcheckbox', 'menuitemradio', 'tab',
    'option', 'switch', 'slider', 'spinbutton', 'combobox', 'textbox', 'searchbox', 'treeitem', 'gridcell',
    'scrollbar', 'columnheader'];
  const clickableSel = 'a[href], area[href], button, input, select, textarea, label, summary, '
    + 'video[controls], audio[controls], [contenteditable]:not([contenteditable="false" i]), [onclick], '
    + '[role~="row" i][tabindex], ' + roles.map((r) => `[role~="${r}" i]`).join(', ');
  // The element's parent as the page is drawn (the flat tree): the slot
  // it is shown in, if a shadow root shows it in one (an open one: a
  // closed one's slot isn't given), else its parent, and out of a shadow
  // root into its host. That is what holds it on the page: so the page's
  // own text inside a component's button (<button><slot></slot></button>)
  // is the button's.
  const outer = (el) => el.assignedSlot || el.parentElement
    || (el.parentNode instanceof ShadowRoot ? el.parentNode.host : null);
  const isClickable = (el) => el.matches(clickableSel)
    || (el.hasAttribute('tabindex') && Number.parseInt(el.getAttribute('tabindex'), 10) >= 0);
  const nearestClickable = (el) => {
    for (let up = el; up; up = outer(up)) if (isClickable(up)) return up;
    return null;
  };
  // A web component's own buttons are in its shadow root, and what the
  // engine says is under the pointer, here in the page, is the component
  // (its host). So from the pointer's place the hit test is made again
  // inside each open shadow root on the way down, to the element under
  // the pointer in the component. A closed shadow root can't be looked
  // into: its component counts only as itself. The anchor then held is
  // the element in the component, and what holds it is looked for out
  // through its host (`outer`). A change inside a shadow root isn't heard
  // (the page's MutationObserver doesn't reach into one), so what is held
  // is held against changes in the page around the component and changes
  // of the size of what holds it.
  const inside = (el) => {
    for (let root = el.shadowRoot; root && sx !== null && !away; root = el.shadowRoot) {
      const hit = root.elementFromPoint(cx, cy);
      if (!hit || hit === el || hit.getRootNode() !== root) break;
      el = hit;
    }
    return el;
  };
  // The pointer's anchor comes from the one record the click guard keeps:
  // the point and the element there when the pointer stopped. If the page
  // took that element out, the anchor is re-found from the point: whatever
  // is there now. The guard's own record is not changed by that, so a
  // click is still stopped until the pointer moves.
  // An image map's area has no box of its own (the engine gives it an
  // empty one), so what stays still for it is the image it is an area of:
  // of the images that use its map, the one under the pointer. The area's
  // own empty box is not the anchor's: the image is what is judged, for
  // an empty box and for floating.
  const boxOf = (el) => {
    const map = el instanceof HTMLAreaElement ? el.closest('map') : null;
    if (!map || !map.name) return el;
    const root = map.getRootNode();
    const images = Array.from(root.querySelectorAll('img[usemap]')).filter((img) => img.useMap === '#' + map.name);
    const at = images.find((img) => {
      const r = img.getBoundingClientRect();
      return cx >= r.left && cx < r.right && cy >= r.top && cy < r.bottom;
    });
    return at || images[0] || el;
  };
  // Gone, hidden, or with nothing to hold still. Hidden is display: none
  // (which the hidden attribute gives), on the element or on anything it
  // is shown inside, out through its slot or its host: it then has no
  // client rects, which is also what not being rendered gives. An empty
  // box measures 0×0. Visibility hidden and opacity 0 still have a box,
  // and still count. A width or a height the stand-in document doesn't
  // give is not 0 (it has no getClientRects).
  const vanished = (el) => {
    if (!(el instanceof Element) || !el.isConnected) return true;
    if (typeof el.getClientRects === 'function' && el.getClientRects().length === 0) return true;
    const r = el.getBoundingClientRect();
    return r.width === 0 && r.height === 0;
  };
  // The floating box `el` lies in, or null. Only fixed and absolute:
  // sticky and relative stay put with the page. Walking outward from
  // `el` (itself included), through its slot or its host, it finds the
  // first fixed or absolute element. That element begins an unbroken run
  // of fixed and absolute elements, and the box is the outermost of the
  // run, so an absolutely positioned link and the overlay it fills are
  // one box. The first ancestor that is not fixed or absolute ends the
  // run, so a virtualised row positioned against a relative list is its
  // own box even when an app shell further out is absolute. The page's
  // own root is not a floating box.
  const floatingBox = (el) => {
    let box = null;
    for (let up = el; up && up !== document.body && up !== document.documentElement; up = outer(up)) {
      const p = getComputedStyle(up).position;
      if (p === 'fixed' || p === 'absolute') box = up;
      else if (box) break;
    }
    return box;
  };
  // `el` lies inside `box` (or is `box`), walking out through its slot or
  // its host. An element is beneath a floating box only when this is false
  // both ways: it neither lies inside the box nor contains it.
  const within = (el, box) => {
    for (let up = el; up; up = outer(up)) if (up === box) return true;
    return false;
  };
  // What `el` is as the pointer's anchor: the element to hold, or why it
  // isn't one. 'no' is not clickable and not floating (plain text, the
  // page's margin): the search stops and what is being read is held, as
  // before. 'float' is in a floating box but not clickable, and 'empty'
  // is an empty box: both are skipped, and the next element at the pointer
  // is tried. A clickable element with a box that lies in a floating box
  // is `{ float, box, floater }`: `box` is held, unless a qualifying
  // element lies beneath that box (neither inside it nor containing it;
  // pointed, below). The clickable element
  // is judged, not a badge inside it, so an absolutely positioned badge in
  // a button in normal flow is the button. An image map's area is judged
  // by its image.
  const considered = (el) => {
    if (!(el instanceof Element)) return 'no';
    const found = nearestClickable(inside(el));
    if (!found) return floatingBox(el) ? 'float' : 'no';
    const box = boxOf(found);
    if (!box || vanished(box)) return 'empty';
    const floater = floatingBox(box) || (found !== box ? floatingBox(found) : null);
    if (floater) return { float: true, box, floater };
    return box;
  };
  // The element under the pointer when it stopped. A clickable element in
  // normal flow, with a box, is the anchor and no list is made. An empty
  // box is skipped. A clickable element in a floating box is the anchor,
  // unless the list finds a qualifying element beneath that box (clickable,
  // with a box, and neither inside it nor containing it): the box then
  // overlays other clickable content, and what is underneath is held
  // instead (the Human's ruling of 2026-11-26, option A). An ancestor of
  // the box contains it, so it is not underneath: a virtualised list with
  // a tabindex of 0, or a click role, is not returned in place of the row,
  // and a row re-rendered inside that list is still held. Nothing
  // qualifying beneath means the candidate is kept: a virtualised row, a
  // masonry tile, the page inside an app shell. The list is made only
  // then, and for an empty box. A hit that isn't clickable and isn't
  // floating ends the search, the first hit and every hit after it (so a
  // link merely painted under some text is not held). Nothing is listed
  // while the pointer is in a frame of this document (away), or while its
  // place isn't known: the element under it there is the frame, and a
  // list would take whatever of this document lies behind the frame; a
  // floating candidate is then not the anchor, because what is beneath it
  // wasn't seen. If none qualifies, there is no pointer anchor.
  // The list and the walks that judge a floating box are not made again
  // while the pointer has not moved and the last result has not been
  // invalidated: it is reused. What invalidates it is a mutation the
  // document's observer hears, a resize or a load (`pointedStamp` in
  // `keep`, below), and any scroll event the window hears, the page's or
  // a box's (the scroll listener, below). A move changes the pointer. A
  // style sheet's insertRule, and a change inside a shadow root, bump no
  // stamp.
  let pointedStamp = 0;
  let pointedCache = null;
  const pointedNow = () => {
    let el = under;
    if (el !== null && !el.isConnected && sx !== null && !away) el = document.elementFromPoint(cx, cy);
    if (!(el instanceof Element)) return null;
    let answer = considered(el);
    if (answer instanceof Element) return answer;
    if (answer === 'no' || sx === null || away || typeof document.elementsFromPoint !== 'function') return null;
    let keeper = answer.float ? answer : null;
    const seen = new Set([el]);
    for (const hit of document.elementsFromPoint(cx, cy)) {
      if (!(hit instanceof Element) || seen.has(hit)) continue;
      seen.add(hit);
      if (keeper && (within(hit, keeper.floater) || within(keeper.floater, hit))) continue;
      answer = considered(hit);
      if (answer === 'no') break;
      if (answer === 'float' || answer === 'empty') continue;
      if (answer instanceof Element) return answer;
      if (keeper) return answer.box;
      keeper = answer;
    }
    return keeper ? keeper.box : null;
  };
  const pointed = () => {
    const cache = pointedCache;
    if (cache && cache.stamp === pointedStamp && cache.cx === cx && cache.cy === cy && cache.sx === sx
      && cache.sy === sy && cache.under === under && cache.deep === deep && cache.away === away) {
      return cache.result;
    }
    const result = pointedNow();
    pointedCache = { stamp: pointedStamp, cx, cy, sx, sy, under, deep, away, result };
    return result;
  };

  // Our own scroll anchoring chooses its anchor as the spec does: none if
  // the root opts out (overflow-anchor: none), and the page holds none
  // while it is at its top (scrolled zero on the block axis; a box
  // scrolled in it still holds what is read in it, below); else the field being typed in, if it is in
  // the view; else the deepest element at the top of the view that isn't
  // excluded (display: none, which the hidden attribute gives; position
  // fixed or sticky; overflow-anchor: none; each with all it holds), and
  // not one with an empty box (not rendered, or a border box of 0×0).
  // Absolutely positioned elements are not excluded here: the spec's
  // exclusion doesn't apply to the page. The pointer's anchor skips a
  // floating box only when it overlays other clickable content (above);
  // this anchor doesn't.
  //
  // The spec finds that element by examining the page's elements in
  // document order from its root; on a long page that costs as much as
  // the page is long, at every scroll and every change. Here it is found
  // from the place instead: the engine's hit test (elementFromPoint) just
  // inside the top of the view. Its cost is the engine's: in WebKitGTK it
  // grows with the siblings it passes (measured on a page of paragraphs:
  // about 0.5 ms at 10,000 of them, 5 ms at 100,000), far less than a walk
  // in script, but enough that the script makes as few as it can: the
  // middle of the top of the view first, then, only if nothing is found
  // there (a gutter, the page's margin), points further left and right.
  // (elementsFromPoint, which gives every element under a point, costs
  // more than that: the walk's first replacement used it. What is being
  // read is never found with it. The pointer's anchor uses it only to see
  // through an empty box, or to decide whether a floating box overlays
  // other clickable content, and reuses what it found until a mutation, a
  // resize, a load or a scroll invalidates it, or the pointer moves
  // (`pointed`, above).) The element
  // hit is the candidate, unless it is excluded or inside something
  // excluded (a fixed header over the top of the view, say): then the
  // point moves down to just below that, and the hit test is made again.
  // The first candidate found is the one; the spec would take the first in
  // document order, which for points side by side in one column is the
  // same element. If that element holds others and is only partly in
  // the view (the point fell in a gap between its children, a margin,
  // say), points a little further down, in the middle only, find the
  // deepest one inside it, as the spec's examination would; an element
  // wholly in the view is the spec's anchor itself.
  //
  // A box inside the page that clips (its overflow not visible) holds
  // what is read in it as the engines' scroll anchoring does, followed
  // here where they agree. Blink (Chrome) examines nested boxes like any
  // other: its search doesn't stop at a scroll container, and measures
  // through the box's scroll (scroll_anchor.cc, Examine and RelativeBounds,
  // https://chromium.googlesource.com/chromium/src/third_party/+/main/blink/renderer/core/layout/scroll_anchor.cc);
  // a scroll container scrolled zero on the block axis has no anchor of
  // its own (NotifyBeforeLayout; the spec's step 2,
  // https://drafts.csswg.org/css-scroll-anchoring/#anchor-node-selection).
  // Gecko (Firefox) descends into a nested scroll container too, overflow
  // hidden included, unless it has or can keep its own anchor (scrolled
  // away from zero, overflow-anchor auto): then it is a leaf, the page's
  // anchor is the box, and the box holds its content by its own scroll
  // (ExamineAnchorCandidate and CanMaintainAnchor in
  // https://searchfox.org/mozilla-central/source/layout/generic/ScrollAnchorContainer.cpp).
  // Chrome then also scrolls the page by the same change, a double jump
  // (measured in Chrome 153: a box scrolled 200 px, 100 px inserted at its
  // top: the box and the page each scroll 100 px, and what was at the top
  // of the view moves 100 px up); Firefox doesn't, and nor does this. So
  // for the one being read: a scroll container (overflow neither visible
  // nor clip on an axis) scrolled away from its top when the anchor is
  // chosen holds it by its own scroll; any other box (at its top, or one
  // that only clips) is passed through and the page holds it. Each
  // engine decides this when the anchor is chosen (before the change is
  // laid out); so does this, and the anchor is chosen again at every
  // scroll, the box's own included.
  //
  // Simplified from the spec, each because nothing here needs more:
  //   - A box holds what is read in it only if it is around the page's
  //     anchor (at the top of the view); the spec gives every scrolled box
  //     an anchor of its own, at the top of its own view.
  //   - The anchor is an element, never a text node, and its box is its
  //     border box (getBoundingClientRect), not its scrollable overflow.
  //   - The view is the window's inner size: scroll-padding doesn't narrow
  //     it, and a scrollbar is counted in it.
  //   - The hit test passes by what has visibility hidden and what has
  //     pointer-events none, so neither is ever the anchor; what they hold
  //     and is hit can be. Below something excluded it looks again only
  //     a few times at each point.
  //   - Of the priority candidates, only the focused field: the spec's
  //     other one, the match of the engine's find in page, can't be seen
  //     from here. Scroll snapping is not taken into account.
  //   - The spec excludes an absolutely positioned element whose containing
  //     block is outside the scroller; for the page that never happens, so
  //     nothing is excluded for it. A floating overlay is a question for
  //     the pointer's anchor only (above), not for this one.
  //   - The page's scroll is taken on the block axis only (y).
  const excluded = (s) => s.display === 'none' || s.position === 'fixed' || s.position === 'sticky'
    || s.overflowAnchor === 'none';
  const clips = (s) => s.overflowX !== 'visible' || s.overflowY !== 'visible';
  const scrollContainer = (s) => !['visible', 'clip'].includes(s.overflowX) || !['visible', 'clip'].includes(s.overflowY);
  const isPage = (el) => el === document.body || el === document.documentElement;
  // What the element stands for as the page's anchor: [itself, null];
  // or, if it is in something excluded, [null, the outermost excluded
  // element].
  const candidate = (el) => {
    let out = null;
    for (let up = el; up && !isPage(up); up = up.parentElement) if (excluded(getComputedStyle(up))) out = up;
    return out ? [null, out] : [el, null];
  };
  // px into the view, and fractions of its width.
  const downs = [1, 8, 32, 96, 256];
  const acrosses = [0.5, 0.25, 0.75, 0.05];
  // The first candidate at `y`, trying the points `xs` across in turn: at
  // each the element hit, or below what excluded it; with `within`, only a
  // candidate strictly inside it.
  const probe = (y, within, xs) => {
    for (const fx of xs) {
      for (let down = y, tries = 0; tries < 4 && down < window.innerHeight; tries++) {
        const hit = document.elementFromPoint(window.innerWidth * fx, down);
        if (!(hit instanceof Element) || isPage(hit)) break;
        const [c, out] = candidate(hit);
        if (c !== null) {
          if (vanished(c)) {
            down = Math.max(down + 1, c.getBoundingClientRect().bottom + 1);
            continue;
          }
          if (within === null || (c !== within && within.contains(c))) return c;
          break;
        }
        down = Math.max(down + 1, out.getBoundingClientRect().bottom + 1);
      }
    }
    return null;
  };
  const clipped = (r) => r.bottom <= 0 || r.top >= window.innerHeight || r.right <= 0 || r.left >= window.innerWidth;
  // The spec's first choice: the field being typed in, if nothing around
  // it is excluded and it is in the view at all.
  const textTypes = ['text', 'search', 'url', 'tel', 'email', 'password', 'number'];
  const typedIn = () => {
    const f = document.activeElement;
    if (!(f instanceof Element)) return null;
    if (!(f.isContentEditable || f.localName === 'textarea' || (f.localName === 'input' && textTypes.includes(f.type)))) {
      return null;
    }
    if (clipped(f.getBoundingClientRect())) return null;
    const t = candidate(f)[0];
    return t && !vanished(t) ? t : null;
  };
  const reading = () => {
    if (getComputedStyle(document.documentElement).overflowAnchor === 'none') return null;
    const typed = typedIn();
    if (typed) return typed;
    let c = null;
    let i = 0;
    while (c === null && i < downs.length && downs[i] < window.innerHeight) c = probe(downs[i++], null, acrosses);
    while (c !== null && c.firstElementChild && c.getBoundingClientRect().top < 0
      && i < downs.length && downs[i] < window.innerHeight) c = probe(downs[i++], c, [0.5]) || c;
    return c;
  };

  // The anchor, and the places that keep it where it is on screen: one
  // for each box around it that may hold it, innermost first, then one
  // for the page. Each place is the box (null for the page), where the
  // anchor sits in the box's content, and the box's height. A scroll of
  // the box doesn't change where the anchor sits in it; a change of
  // layout inside it, above the anchor, does. The box that holds a change
  // is the innermost in which the anchor moved, unless that box is passed
  // through; the boxes that may hold, and which are passed through:
  //   - For the one being read, the engines' (above): each scroll
  //     container around it scrolled away from its top when the anchor is
  //     chosen; none is passed through.
  //   - For the pointer's, D132 (the Human: content changing above the
  //     thing inside a panel scrolls the panel), which no engine has: each
  //     box whose overflow isn't visible, decided when the change lands.
  //     A box whose height the change changed (its height follows its
  //     content: a wrapper that only clips) is passed through, and what
  //     is outside it holds the thing; any other holds it by its own
  //     scroll (a panel; a box with overflow hidden, which a script can
  //     scroll), or, if it can't scroll that far (a fixed-height card or
  //     ticker with nothing to scroll), nothing holds it, and the click
  //     guard stops a still click on what came under the pointer.
  // Round 3 decided both by one rule, whether the user could scroll the
  // box when the anchor was chosen; the review of round 3 found that it
  // scrolled the page for a change inside a fixed-height box under the
  // pointer, and for one in a panel that only then filled up.
  let anchor = null;
  const holders = (el, read) => {
    const out = [];
    for (let up = outer(el); up && !isPage(up); up = outer(up)) {
      const s = getComputedStyle(up);
      if (read ? scrollContainer(s) && up.scrollTop !== 0 : clips(s)) out.push(up);
    }
    // The spec's "no anchor while scrolled zero" is each scroller's own:
    // the page at its top holds nothing read, a box scrolled in it still
    // does (as Firefox's nested scroller does).
    if (!read || window.scrollY > 0) out.push(null);
    return out;
  };
  const offset = (scroller, child) => scroller
    ? child.getBoundingClientRect().top - scroller.getBoundingClientRect().top + scroller.scrollTop
    : child.getBoundingClientRect().top + window.scrollY;
  // What can move the anchor without a change to the DOM (a CSS
  // transition or animation, a web font, an image or a video taking its
  // size) is a change of size of something before it: an earlier sibling
  // of it or of one of its ancestors. A ResizeObserver, whose calls come
  // after the engine lays out and before it draws, watches the anchor's
  // ancestors, each of which a change of size of anything it holds
  // resizes too (unless its own size is set), and the few siblings
  // nearest before the anchor and before each ancestor, which covers a
  // parent whose size is set. So what is watched is about as much as the
  // page is deep, not as long. It is chosen again only when the anchor is
  // another element, and only elements newly watched are added, so its
  // first call for each, which it always makes, comes once.
  const nearest = 16;
  let watched = new Set();
  let watchedFor = null;
  const sizes = new ResizeObserver(() => keep([]));
  const watch = () => {
    const el = anchor && anchor.el;
    if (el === watchedFor) return;
    watchedFor = el;
    const want = new Set();
    for (let up = el; up && up !== document.documentElement; up = outer(up)) {
      if (up !== el) want.add(up);
      let k = 0;
      for (let s = up.previousElementSibling; s && k < nearest; s = s.previousElementSibling, k++) want.add(s);
    }
    for (const w of watched) if (!want.has(w)) sizes.unobserve(w);
    for (const w of want) if (!watched.has(w)) sizes.observe(w);
    watched = want;
  };
  // Choose the anchor (the pointer's when it applies, else the one being
  // read) and measure it. Called whenever what it would choose can have
  // changed: the pointer stopped somewhere else, anything scrolled, the
  // page finished loading, and after every adjustment, so the next change
  // is measured from where things are now.
  function remember() {
    const el = pointed();
    const read = el ? null : reading();
    const a = el || (read && !vanished(read) ? read : null);
    const places = a ? holders(a, !el) : [];
    anchor = places.length > 0
      ? { el: a, reading: !el, places: places.map((box) => [box, offset(box, a), box && box.getBoundingClientRect().height]) }
      : null;
    watch();
  }
  // The spec's suppression of the reading anchor's adjustment, narrowed
  // to what a script's change can be seen to be: a change of the inline
  // style of the anchor or of anything around it, up to the page, that
  // changes one of the properties the spec names (its position, offsets,
  // margins, padding, size or transform), told from the style attribute's
  // value before the change. A change of a class, or of a style sheet,
  // that changes those properties isn't seen, and so suppresses nothing;
  // nor is the spec's other trigger, an element becoming or ceasing to be
  // absolutely positioned.
  const triggers = ['position', 'top', 'right', 'bottom', 'left', 'transform', 'translate', 'rotate', 'scale',
    'margin-top', 'margin-right', 'margin-bottom', 'margin-left', 'padding-top', 'padding-right', 'padding-bottom',
    'padding-left', 'width', 'height', 'min-width', 'min-height', 'max-width', 'max-height'];
  let before = null;
  const suppresses = (r) => {
    if (r.type !== 'attributes' || r.attributeName !== 'style' || !r.target.style || !r.target.contains(anchor.el)) {
      return false;
    }
    if (before === null) before = document.createElement('div');
    before.style.cssText = r.oldValue || '';
    return triggers.some((p) => before.style.getPropertyValue(p) !== r.target.style.getPropertyValue(p));
  };
  // After a change to the page: the box that holds the change (above)
  // scrolls by exactly as much as the anchor's place in it moved, so the
  // anchor is where it was on screen, or as near as the box can scroll;
  // then the anchor is chosen and measured again,
  // so a second call for the same change (the ResizeObserver's after the
  // MutationObserver's, say) finds it moved by nothing: one change, one
  // scroll. An anchor that is gone, hidden (display: none, or not
  // rendered) or whose box measures 0×0 moves nothing: measured as it
  // stands it would read as the top, and the page would jump by the whole
  // of where it was. The anchor is then chosen again (below, always).
  // Where nothing moved nothing is scrolled, not even by zero: a scroll of zero is not
  // nothing to the engine, it ends a smooth scroll on its way (the
  // page's, or the user's Page Down), which the review of this script's
  // first build measured. So code review proposal A53, which dropped this
  // test as redundant, doesn't hold. A real adjustment during a smooth
  // scroll still ends it, as a scroll of the page's own would.
  //
  // The page's adjustment of the reading anchor is also left out while
  // the page is at its top (the spec's last suppression trigger, each
  // scroller's own), and the reading anchor's wherever the spec
  // suppresses it (above).
  //
  // A copy whose document was rewritten, and run afresh by the engine,
  // stops for good.
  function keep(records) {
    if (window.makoAnchoring !== me) {
      sizes.disconnect();
      changes.disconnect();
      return;
    }
    // A mutation, a resize or a load: the pointer's element is found again.
    // A scroll does not come through here; it invalidates the same cache
    // on its own listener (below). A style sheet's insertRule and a change
    // inside a shadow root are neither, and bump no stamp.
    pointedStamp++;
    // After the adjustment, so what the guard is told is what is under the
    // pointer once the anchoring has held it.
    adjust(records);
    check();
  }
  function adjust(records) {
    if (anchor !== null && !vanished(anchor.el)
      && !(anchor.reading && records.some(suppresses))) {
      for (const [box, was, height] of anchor.places) {
        if (box && !box.isConnected) break;
        if (box === null && anchor.reading && !(window.scrollY > 0)) break;
        const moved = offset(box, anchor.el) - was;
        if (moved === 0 || (box && !anchor.reading && box.getBoundingClientRect().height !== height)) continue;
        (box || window).scrollBy({ top: moved, left: 0, behavior: 'instant' });
        break;
      }
    }
    remember();
  }
  const changes = new MutationObserver(keep);
  if (topLevel) {
    // Any scroll, the page's or a box's, the user's or the page's own:
    // choose and measure again, so no scroll is undone by the next
    // change (the spec's anchor is chosen afresh after a scroll too).
    // The same event invalidates the pointer's cached element (`pointed`):
    // a script can scroll under a still pointer and change what the list
    // would find, with no mutation, resize or load.
    listen('scroll', () => {
      pointedStamp++;
      remember();
    });
    // The page's load. The engine sends the event of a scroll only at its
    // next frame, and a page that scrolls itself as it loads and then
    // changes may do both before that frame. So once the page's own
    // listeners of the load have run (a listener added during the capture
    // phase runs in the window's bubble phase after every one the page
    // had, and looks only at the event it was added for), the anchor is
    // chosen again, at whatever scroll the page set. A page that scrolls
    // itself at another time and changes before the next frame is still
    // measured from the anchor chosen before its scroll: at its top, none.
    listen('load', (e) => {
      keep([]);
      window.addEventListener('load', (later) => {
        if (later === e && window.makoAnchoring === me) remember();
      }, { once: true });
    });
    // A resource that finished loading (an image, say) can change its size
    // without any change to the DOM. Its load event never reaches the
    // window (the event's path stops at the document), so it is heard on
    // the document.
    listen('load', () => keep([]), document);
    // Changes to the page: the observer is called once the script that
    // made them has run, before the engine draws the next frame. The old
    // value of each attribute is kept for the suppression (above).
    changes.observe(document, { childList: true, subtree: true, attributes: true, attributeOldValue: true,
      characterData: true });
  }
  // Any change to the document, in every frame, may put something else
  // under the pointer. Made last, so in the top-level page it is called
  // after the anchoring's own observer has held what it holds.
  const shifted = new MutationObserver(check);
  shifted.observe(document, { childList: true, subtree: true, attributes: true, characterData: true });
})();
