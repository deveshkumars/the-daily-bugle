/* Old Kindle browsers: ES3 only. No let/const, arrow functions, fetch or JSON.

   1. Keeps the date and time current, always in US Eastern (Richmond and
      Providence). Kindles often have the wrong time zone, and sometimes the wrong
      time, so the time comes from the web server and the zone is worked out here.
   2. Every 10 minutes, asks whether a newer build exists and reloads only if so.
      That avoids needless e-ink flashes, and a lost connection never replaces the
      page with an error screen. */
var skew = 0; /* server time minus Kindle time, in ms */
var DAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
var MONTHS = ["January", "February", "March", "April", "May", "June", "July",
  "August", "September", "October", "November", "December"];

function firstSunday(year, month) { /* day of the month, 1 to 7 */
  return 1 + (7 - new Date(Date.UTC(year, month, 1)).getUTCDay()) % 7;
}

function eastern(ms) { /* a Date whose UTC fields read as Eastern time */
  var year = new Date(ms).getUTCFullYear();
  var starts = Date.UTC(year, 2, firstSunday(year, 2) + 7, 7);
  var ends = Date.UTC(year, 10, firstSunday(year, 10), 6);
  var hours = ms >= starts && ms < ends ? -4 : -5;
  return new Date(ms + hours * 3600000);
}

function put(id, text) { /* touch the screen only when the text changes */
  var el = document.getElementById(id);
  if (el && el.innerHTML !== text) { el.innerHTML = text; }
}

function show() {
  var t = eastern(new Date().getTime() + skew);
  var h = t.getUTCHours(), m = t.getUTCMinutes();
  put("clock", (h % 12 || 12) + ":" + (m < 10 ? "0" : "") + m + (h < 12 ? " AM" : " PM"));
  put("date", DAYS[t.getUTCDay()] + ", " + MONTHS[t.getUTCMonth()] + " " +
    t.getUTCDate() + ", " + t.getUTCFullYear());
}

function tick() {
  show();
  setTimeout(tick, 60000 - (new Date().getTime() + skew) % 60000 + 50);
}

function check() {
  var x = new XMLHttpRequest();
  x.onreadystatechange = function () {
    if (x.readyState !== 4 || x.status !== 200) { return; }
    var server = Date.parse(x.getResponseHeader("Date") || "");
    if (server) { skew = server - new Date().getTime(); show(); }
    var latest = x.responseText.replace(/\s/g, "");
    if (/^\d{14}$/.test(latest) && latest > BUILD) { location.reload(true); }
  };
  try {
    x.open("GET", ROOT + "version.txt?" + new Date().getTime(), true);
    x.send(null);
  } catch (e) { /* offline: try again next time */ }
}

tick();
check();
setInterval(check, 600000);
