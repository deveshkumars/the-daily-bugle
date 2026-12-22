#!/usr/bin/env python3
"""Build The Daily Bugle: plain HTML pages for an old Kindle browser.

Standard library only. Usage: python3 build.py [output_dir]   (default: _site)

Weather and news are fetched here, at build time, so the Kindle only ever
downloads finished HTML. If a source fails, the last good copy is reused from
the data.json published with the live site.
"""
import datetime as dt
import html
import json
import re
import shutil
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
FOR_YOU = ROOT / "content" / "for-you"
SITE_URL = "https://dailybugle.deveshkumar.net"
FALLBACK_URLS = [SITE_URL + "/data.json", "http://dailybugle.deveshkumar.net/data.json"]
EASTERN = ZoneInfo("America/New_York")  # both cities

CITIES = [
    {
        "id": "richmond",
        "name": "Richmond",
        "point": "37.5407,-77.436",
        "feeds": [
            ("The Richmonder", "https://www.richmonder.org/rss/"),
            ("WRIC 8News", "https://www.wric.com/news/local-news/richmond/feed/"),
            ("WTVR CBS 6", "https://www.wtvr.com/news/local-news.rss"),
            ("VPM News", "https://www.vpm.org/news.rss"),
        ],
    },
    {
        "id": "providence",
        "name": "Providence",
        "point": "41.824,-71.4128",
        "feeds": [
            ("WPRI 12", "https://www.wpri.com/news/local-news/providence/feed/"),
            ("Rhode Island Current", "https://rhodeislandcurrent.com/feed/"),
            ("Providence Business News", "https://pbn.com/feed/"),
        ],
    },
]

# Every NPR story has a plain-text copy at text.npr.org, which an old Kindle can read in full.
NATIONAL = {
    "id": "national",
    "name": "National",
    "feeds": [
        ("NPR News", "https://feeds.npr.org/1001/rss.xml"),
        ("NPR Politics", "https://feeds.npr.org/1014/rss.xml"),
        ("NPR Technology", "https://feeds.npr.org/1019/rss.xml"),
        ("NPR Business", "https://feeds.npr.org/1006/rss.xml"),
    ],
    "text_only": True,  # skip stories with no text version, such as photo galleries
}
NEWS_SECTIONS = CITIES + [NATIONAL]

STORIES_PER_CITY = 12
STORIES_PER_SOURCE = 5  # stops one busy feed from filling the page
MAX_STORY_AGE = dt.timedelta(days=5)
SUMMARY_CHARS = 180


# ---------- fetching ----------

def fetch(url, tries=3):
    headers = {"User-Agent": "Mozilla/5.0 (compatible; daily-bugle-site)"}
    for attempt in range(tries):
        try:
            request = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(request, timeout=25) as response:
                return response.read()
        except Exception:
            if attempt == tries - 1:
                raise
            time.sleep(2 * (attempt + 1))


def fetch_json(url):
    return json.loads(fetch(url))


def get_weather(point):
    """National Weather Service: no API key needed."""
    links = fetch_json("https://api.weather.gov/points/" + point)["properties"]
    periods = fetch_json(links["forecast"])["properties"]["periods"]
    hours = fetch_json(links["forecastHourly"])["properties"]["periods"]
    alerts = fetch_json("https://api.weather.gov/alerts/active?point=" + point)["features"]

    now = dt.datetime.now(dt.timezone.utc)
    current = [h for h in hours if dt.datetime.fromisoformat(h["endTime"]) > now][0]
    upcoming = [p for p in periods if dt.datetime.fromisoformat(p["endTime"]) > now]
    return {
        "updated": now.isoformat(),
        "temp": current["temperature"],
        "sky": current["shortForecast"],
        "wind": current["windSpeed"],
        "periods": [
            {
                "name": p["name"],
                "day": p["isDaytime"],
                "temp": p["temperature"],
                "sky": p["shortForecast"],
                "rain": (p.get("probabilityOfPrecipitation") or {}).get("value") or 0,
            }
            for p in upcoming[:4]
        ],
        "alerts": sorted({a["properties"]["event"] for a in alerts}),
    }


def plain(text):
    """Feed markup -> plain text an old Kindle font can draw."""
    text = re.sub(r"<[^>]*>", " ", html.unescape(text or ""))
    text = html.unescape(text)
    text = "".join(c for c in text if ord(c) <= 0xFFFF and c not in "\ufe0f\u200b\u200d")
    return " ".join(text.split())


def shorten(text, limit=SUMMARY_CHARS):
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0].rstrip(" ,;:.-\u2013\u2014") + "\u2026"


def text_version(link):
    """A light text-only copy of a story the Kindle can open, or None.

    npr.org/2026/12/21/nx-s1-6087207/slug -> text.npr.org/nx-s1-6087207
    npr.org/2023/01/05/1147000000/slug    -> text.npr.org/1147000000
    """
    match = re.match(r"https?://(?:www\.)?npr\.org/(?:[\w-]+/)*\d{4}/\d{2}/\d{2}/"
                     r"(nx-s\d+-\d+|\d{9,})(?:/|$)", link)
    return f"https://text.npr.org/{match.group(1)}" if match else None


def parse_feed(raw, source, now, text_only=False):
    stories = []
    for item in ET.fromstring(raw).iter("item"):
        title = plain(item.findtext("title"))
        link = (item.findtext("link") or "").strip()
        try:
            when = parsedate_to_datetime(item.findtext("pubDate"))
        except (TypeError, ValueError):
            continue
        if when.tzinfo is None:
            when = when.replace(tzinfo=dt.timezone.utc)
        if not title or not link.startswith(("http://", "https://")):
            continue
        if now - when > MAX_STORY_AGE:
            continue
        text_link = text_version(link)
        if text_only and not text_link:
            continue
        summary = plain(item.findtext("description"))
        summary = re.sub(r"\s*The post .* appeared first on .*$", "", summary)
        stories.append({
            "title": title,
            "link": text_link or link,
            "text": bool(text_link),
            "source": source,
            "when": min(when, now).astimezone(dt.timezone.utc).isoformat(),
            "summary": shorten(summary),
        })
    stories.sort(key=lambda s: s["when"], reverse=True)
    return stories[:STORIES_PER_SOURCE]


def get_news(feeds, previous, text_only=False):
    now = dt.datetime.now(dt.timezone.utc)
    stories, failed = [], []
    for source, url in feeds:
        try:
            found = parse_feed(fetch(url), source, now, text_only)
            print(f"  {source}: {len(found)} stories")
        except Exception as error:
            print(f"  {source}: FAILED ({error}), reusing earlier stories")
            failed.append(source)
            found = [
                s for s in previous if s["source"] == source
                and now - dt.datetime.fromisoformat(s["when"]) <= MAX_STORY_AGE
            ]
        stories += found
    seen, unique = set(), []
    for story in sorted(stories, key=lambda s: s["when"], reverse=True):
        key = story["title"].lower()
        if key not in seen:
            seen.add(key)
            unique.append(story)
    return unique[:STORIES_PER_CITY]


def load_previous():
    for url in FALLBACK_URLS:
        try:
            return json.loads(fetch(url, tries=1))
        except Exception:
            continue
    print("No earlier data.json to fall back on")
    return {}


def gather():
    previous = load_previous()
    data = {}
    for city in CITIES:
        print(city["name"])
        old = previous.get(city["id"], {})
        try:
            weather = get_weather(city["point"])
            print(f"  weather: {weather['temp']}F {weather['sky']}")
        except Exception as error:
            print(f"  weather: FAILED ({error}), reusing earlier forecast")
            weather = old.get("weather")
        data[city["id"]] = {
            "weather": weather,
            "news": get_news(city["feeds"], old.get("news", [])),
        }
    print(NATIONAL["name"])
    data[NATIONAL["id"]] = {
        "weather": None,
        "news": get_news(NATIONAL["feeds"], previous.get(NATIONAL["id"], {}).get("news", []),
                         NATIONAL["text_only"]),
    }
    return data


# ---------- formatting ----------

esc = html.escape


def long_date(day):
    return f"{day:%A}, {day:%B} {day.day}, {day.year}"


def clock_time(when):
    return f"{when.hour % 12 or 12}:{when:%M} {'AM' if when.hour < 12 else 'PM'}"


def stamp(iso, today):
    when = dt.datetime.fromisoformat(iso).astimezone(EASTERN)
    if when.date() == today:
        return clock_time(when)
    if when.date() == today - dt.timedelta(days=1):
        return "Yesterday"
    return f"{when:%a}, {when:%b} {when.day}"


def inline(text):
    """**bold**, *italic* and [text](http...) links. Everything else is escaped."""
    urls = []

    def hold(match):  # keep URLs out of reach while adding emphasis
        urls.append(match.group(2))
        return f"\0{len(urls) - 1}\1{match.group(1)}\2"

    text = re.sub(r"[\0-\2]", "", esc(text))
    text = re.sub(r"\[([^\]]+)\]\((https?://[^\s)]+)\)", hold, text)
    text = re.sub(r"\*\*(\S(?:.*?\S)?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"\*(\S(?:[^*]*\S)?)\*", r"<i>\1</i>", text)
    text = re.sub("\0(\\d+)\1", lambda m: f'<a href="{urls[int(m.group(1))]}">', text)
    return text.replace("\2", "</a>")


def markdown(text):
    """The small Markdown subset documented in CLAUDE.md."""
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    out, paragraph, items = [], [], []

    def flush():
        if paragraph:
            out.append("<p>" + inline(" ".join(paragraph)) + "</p>")
            paragraph.clear()
        if items:
            out.append("<ul>" + "".join(f"<li>{inline(i)}</li>" for i in items) + "</ul>")
            items.clear()

    for line in text.splitlines():
        line = line.strip()
        heading = re.match(r"(#{1,3})\s+(.+)", line)
        bullet = re.match(r"[-*]\s+(.+)", line)
        if not line:
            flush()
        elif heading:
            flush()
            level = len(heading.group(1))
            out.append(f"<h{level}>{inline(heading.group(2))}</h{level}>")
        elif bullet:
            if paragraph:
                flush()
            items.append(bullet.group(1))
        elif items:
            items[-1] += " " + line
        else:
            paragraph.append(line)
    flush()
    return "\n".join(out)


# ---------- pages ----------

def page(title, active, body, build_id, root=""):
    tabs = [("index.html", "Today"), ("news.html", "News"), ("for-you.html", "For You")]
    nav = "".join(
        f'<td{" class=on" if name == active else ""}><a href="{root}{href}">{name}</a></td>'
        for href, name in tabs
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<link rel="stylesheet" type="text/css" href="{root}style.css">
<noscript><meta http-equiv="refresh" content="1800"></noscript>
</head>
<body>
<div id="page">
<table class="nav"><tr>{nav}</tr></table>
<div id="view"><div id="body">
{body}
</div></div>
<table class="nav" id="turn" style="display:none"><tr>
<td><a id="back" href="#">Back page</a></td>
<td id="count"></td>
<td><a id="next" href="#">Next page</a></td>
</tr></table>
</div>
<script type="text/javascript">var BUILD = "{build_id}", ROOT = "{root}";</script>
<script type="text/javascript" src="{root}clock.js"></script>
<script type="text/javascript" src="{root}pages.js"></script>
</body>
</html>
"""


def weather_cells(city, weather, today):
    """(current conditions, forecast), stacked so a small screen can break between them."""
    head = f"<h2>{city['name']}</h2>"
    if not weather:
        return head + "<p>Weather is unavailable right now.</p>", ""
    alerts = "".join(f'<p class="alert">{esc(a)}</p>' for a in weather["alerts"])
    rows = "".join(
        f"<tr><td><b>{esc(p['name'])}</b><br>{esc(p['sky'])}"
        + (f" ({p['rain']}%)" if p["rain"] >= 20 else "")
        + f"</td><td class=deg>{p['temp']}&deg;</td></tr>"
        for p in weather["periods"]
    )
    return (
        f"{head}{alerts}<p class=temp>{weather['temp']}&deg;</p>"
        f"<p class=sky>{esc(weather['sky'])}<br>Wind {esc(weather['wind'])}</p>",
        f"<h3 class=small>{city['name']} forecast</h3>"
        f"<table class=outlook>{rows}</table>"
        f"<p class=small>Updated {stamp(weather['updated'], today)}</p>"
    )


def city_tabs(home, everything, prefix, chosen, places=CITIES):
    """Links that switch a page between all places and just one."""
    choices = [(home, everything, None)] + [
        (f"{prefix}-{c['id']}.html", c["name"], c["id"]) for c in places
    ]
    tabs = "".join(
        f'<td{" class=on" if cid == chosen else ""}><a href="{href}">{name}</a></td>'
        for href, name, cid in choices
    )
    return f'<table class="nav sub"><tr>{tabs}</tr></table>'


def dashboard(data, now, chosen=None):
    cells = [
        weather_cells(c, data[c["id"]]["weather"], now.date())
        for c in CITIES if chosen in (None, c["id"])
    ]
    rows = "".join(
        "<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in zip(*cells)
    )
    return f"""<div class="masthead">The Daily Bugle</div>
<div class="date" id="date">{long_date(now)}</div>
<div class="clock" id="clock">{clock_time(now)}</div>
{city_tabs("index.html", "Both", "weather", chosen)}
<table class="cities">{rows}</table>"""


def news_page(data, now, chosen=None):
    stories = []
    for place in NEWS_SECTIONS:
        if chosen in (None, place["id"]):
            # The combined page takes an equal share from each place so none crowds out the rest.
            limit = STORIES_PER_CITY if chosen else STORIES_PER_CITY // len(NEWS_SECTIONS)
            news = data.get(place["id"], {}).get("news", [])
            stories += [(place["name"], s) for s in news[:limit]]
    stories.sort(key=lambda pair: pair[1]["when"], reverse=True)

    rows = []
    for place_name, s in stories:
        label = f"{place_name} | " if chosen is None else ""
        full = " | Full text" if s.get("text") else ""
        summary = f"<p>{esc(s['summary'])}</p>" if s["summary"] else ""
        rows.append(
            f'<div class="story"><h3><a href="{esc(s["link"])}">{esc(s["title"])}</a></h3>'
            f'<p class="small">{label}{esc(s["source"])} | {stamp(s["when"], now.date())}{full}</p>'
            f"{summary}</div>"
        )
    body = "".join(rows) or "<p>No stories right now. The page will try again shortly.</p>"
    tabs = city_tabs("news.html", "All", "news", chosen, NEWS_SECTIONS)
    return (
        f'<h1>News</h1>{tabs}{body}'
        f'<p class="small">Updated {long_date(now)}, {clock_time(now)}</p>'
    )


def editions():
    """[(date, path)] newest first. Files not named YYYY-MM-DD.md are ignored."""
    found = []
    for path in FOR_YOU.glob("*.md"):
        try:
            found.append((dt.date.fromisoformat(path.stem), path))
        except ValueError:
            pass
    return sorted(found, reverse=True)


def edition_page(day, path, older, newer, root, note=""):
    links = []
    if older:
        links.append(f'<a href="{root}for-you/{older}.html">&laquo; {older:%b} {older.day}</a>')
    if newer:
        links.append(f'<a href="{root}for-you/{newer}.html">{newer:%b} {newer.day} &raquo;</a>')
    pager = f'<p class="pager">{" &nbsp; ".join(links)}</p>' if links else ""
    return (
        f'<h1>For You</h1><p class="small">{long_date(day)}</p>{note}'
        f'<div class="edition">{markdown(path.read_text(encoding="utf-8"))}</div>{pager}'
    )


def build(out, data, now):
    build_id = now.strftime("%Y%m%d%H%M%S")
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(ROOT / "static", out)
    (out / "for-you").mkdir()

    def write(name, title, active, body, root=""):
        text = page(title, active, body, build_id, root)
        (out / name).write_text(text, encoding="utf-8")

    write("index.html", "The Daily Bugle", "Today", dashboard(data, now))
    write("news.html", "News - The Daily Bugle", "News", news_page(data, now))
    for city in CITIES:
        write(f"weather-{city['id']}.html", f"{city['name']} Weather - The Daily Bugle", "Today",
              dashboard(data, now, city["id"]))
    for place in NEWS_SECTIONS:
        write(f"news-{place['id']}.html", f"{place['name']} News - The Daily Bugle", "News",
              news_page(data, now, place["id"]))

    today = now.date()
    published = [e for e in editions() if e[0] <= today]  # future files wait their turn
    for index, (day, path) in enumerate(published):
        older = published[index + 1][0] if index + 1 < len(published) else None
        newer = published[index - 1][0] if index else None
        title = f"For You, {day:%b} {day.day} - The Daily Bugle"
        write(f"for-you/{day}.html", title, "For You",
              edition_page(day, path, older, newer, "../"), "../")
        if index == 0:
            note = "" if day == today else (
                '<p class="alert">Today\'s edition is not in yet. This is the latest one.</p>')
            write("for-you.html", "For You - The Daily Bugle", "For You",
                  edition_page(day, path, older, None, "", note))
    if not published:
        write("for-you.html", "For You - The Daily Bugle", "For You",
              "<h1>For You</h1><p>No editions yet.</p>")

    (out / "data.json").write_text(json.dumps(data), encoding="utf-8")
    (out / "version.txt").write_text(build_id, encoding="utf-8")


def main():
    out = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "_site"
    data = gather()
    if not any(d["weather"] or d["news"] for d in data.values()):
        sys.exit("Every source failed; leaving the live site as it is.")
    build(out, data, dt.datetime.now(EASTERN))
    print("Built", out)


if __name__ == "__main__":
    main()
