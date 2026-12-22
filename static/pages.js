/* Old Kindle browsers: ES3 only. See clock.js.

   Splits a page into screenfuls with Back page and Next page buttons, so nothing
   scrolls. Breaks fall between stories, paragraphs and table rows, never through
   them. The page number is kept in the address (#p2), so a reload or coming back
   from a story returns to the same place. With JavaScript off, pages just scroll. */
(function () {
  var view = document.getElementById("view"), body = document.getElementById("body");
  var turn = document.getElementById("turn");
  var back = document.getElementById("back"), next = document.getElementById("next");
  var BLOCKS = /^(H1|H2|H3|P|LI|UL|TR|TABLE|DIV)$/, HEADING = /^H[123]$/;
  var WHOLE = /^(story|outlook)( |$)/; /* classes kept in one piece */
  var ALONE = /(^| )alone( |$)/; /* a story that gets a screen to itself */
  var OVERLAP = 40; /* repeated when something taller than the screen must be cut */
  var pages = [], current = 0, width = 0, height = 0;

  function top(el) { /* distance from the top of the body */
    var y = 0;
    while (el && el !== body) { y += el.offsetTop; el = el.offsetParent; }
    return y;
  }

  function before(el) { /* the previous element, skipping text */
    do { el = el.previousSibling; } while (el && el.nodeType !== 1);
    return el;
  }

  function hasBlocks(el) {
    var all = el.getElementsByTagName("*");
    for (var i = 0; i < all.length; i++) {
      if (BLOCKS.test(all[i].tagName)) { return true; }
    }
    return false;
  }

  function split(room) { /* fills pages with {from, to} */
    var all = body.getElementsByTagName("*"), solid = [], breaks = [], forced = [];
    var total = body.offsetHeight, from = 0, i, j, el, y, prev, best, clean;
    for (i = 0; i < all.length; i++) {
      el = all[i];
      if (!BLOCKS.test(el.tagName)) { continue; }
      y = top(el);
      if (WHOLE.test(el.className) || !hasBlocks(el)) {
        solid.push([y, y + el.offsetHeight]);
      }
      prev = before(el);
      if (prev && !HEADING.test(prev.tagName)) { breaks.push(y); }
      if (prev && ALONE.test(el.className) && ALONE.test(prev.className)) { forced.push(y); }
    }
    pages = [];
    for (;;) {
      best = 0;
      for (i = 0; i < forced.length && !best; i++) {
        if (forced[i] > from && forced[i] <= from + room) { best = forced[i]; }
      }
      if (best) { pages.push({ from: from, to: best }); from = best; continue; }
      if (total - from <= room) { break; }
      for (i = 0; i < breaks.length; i++) {
        y = breaks[i];
        if (y <= from || y > from + room || y <= best) { continue; }
        clean = true;
        for (j = 0; j < solid.length && clean; j++) {
          /* offsetTop and offsetHeight are rounded, so a block can seem to end 1px
             into the next one: allow for that or the break between them is lost. */
          clean = y <= solid[j][0] + 1 || y >= solid[j][1] - 1;
        }
        if (clean) { best = y; }
      }
      pages.push({ from: from, to: best || from + room });
      from = best || from + room - OVERLAP;
    }
    pages.push({ from: from, to: total });
  }

  function show(n) {
    current = Math.max(0, Math.min(n, pages.length - 1));
    var p = pages[current];
    body.style.top = -p.from + "px";
    view.style.height = p.to - p.from + "px";
    view.style.marginBottom = height - (p.to - p.from) + "px"; /* buttons stay put */
    back.style.visibility = current ? "visible" : "hidden";
    next.style.visibility = current < pages.length - 1 ? "visible" : "hidden";
    document.getElementById("count").innerHTML = (current + 1) + " of " + pages.length;
  }

  function go(n) {
    show(n);
    location.replace("#p" + (current + 1));
    return false;
  }

  function layout(first) {
    var place = pages.length ? pages[current].from : 0, n = 0;
    width = window.innerWidth;
    view.className = "paged";
    view.style.height = view.style.marginBottom = "0px";
    body.style.top = "0px";
    turn.style.display = "none";
    if (body.offsetHeight + document.getElementById("page").offsetHeight <= window.innerHeight) {
      pages = [];
      view.className = view.style.height = view.style.marginBottom = body.style.top = "";
      return;
    }
    turn.style.display = "";
    height = window.innerHeight - document.getElementById("page").offsetHeight;
    if (height < 150) { height = 150; } /* tiny window: the rest scrolls */
    split(height);
    if (first) {
      n = parseInt((/^#p(\d+)$/.exec(location.hash) || [0, 1])[1], 10) - 1;
    } else {
      while (n < pages.length - 1 && pages[n + 1].from <= place) { n++; }
    }
    show(n);
  }

  var tall = window.innerHeight;
  back.onclick = function () { return go(current - 1); };
  next.onclick = function () { return go(current + 1); };
  window.onresize = function () {
    if (window.innerWidth === width && window.innerHeight === tall) { return; }
    tall = window.innerHeight;
    layout(false);
  };
  layout(true);
})();
