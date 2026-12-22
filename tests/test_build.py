import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import build


class Markdown(unittest.TestCase):
    def test_supported_syntax(self):
        text = "# Day\n\n## AI\n\nTwo\nlines, **bold** and *it*.\n\n- one\n- two\n"
        self.assertEqual(
            build.markdown(text),
            "<h1>Day</h1>\n<h2>AI</h2>\n<p>Two lines, <b>bold</b> and <i>it</i>.</p>\n"
            "<ul><li>one</li><li>two</li></ul>")

    def test_links_keep_awkward_urls(self):
        self.assertEqual(build.inline("**[A *b*](https://x.com/a*b*c?d=1&e=2)**, ok"),
                         '<b><a href="https://x.com/a*b*c?d=1&amp;e=2">A <i>b</i></a></b>, ok')

    def test_plain_asterisks_stay(self):
        self.assertEqual(build.inline("2 * 3 * 4"), "2 * 3 * 4")

    def test_html_and_script_links_are_not_live(self):
        self.assertNotIn("<script", build.markdown("<script>x</script>"))
        self.assertNotIn("<a", build.markdown("[x](javascript:alert)"))


class Feed(unittest.TestCase):
    now = dt.datetime(2026, 12, 20, 12, tzinfo=dt.timezone.utc)

    def parse(self, item):
        raw = f"<rss><channel><item>{item}</item></channel></rss>".encode()
        return build.parse_feed(raw, "Src", self.now)

    def test_cleans_story(self):
        story, = self.parse(
            "<title>A &amp;amp; B</title><link>https://x.com</link>"
            "<pubDate>Sun, 20 Dec 2026 10:00:00 GMT</pubDate>"
            "<description>&lt;p&gt;Hi&amp;#xa0;there&lt;/p&gt;</description>")
        self.assertEqual((story["title"], story["summary"]), ("A & B", "Hi there"))

    def test_drops_old_undated_and_unsafe(self):
        ok = "<pubDate>Sun, 20 Dec 2026 10:00:00 GMT</pubDate>"
        old = "<pubDate>Tue, 01 Dec 2026 10:00:00 GMT</pubDate>"
        self.assertEqual(self.parse(f"<title>T</title><link>https://x.com</link>{old}"), [])
        self.assertEqual(self.parse("<title>T</title><link>https://x.com</link>"), [])
        self.assertEqual(self.parse(f"<title>T</title><link>javascript:x</link>{ok}"), [])


class TextVersions(unittest.TestCase):
    def test_npr_stories_map_to_text_npr_org(self):
        cases = {
            "https://www.npr.org/2026/12/21/nx-s1-6087207/congress-nvidia-bill":
                "https://text.npr.org/nx-s1-6087207",
            "https://www.npr.org/sections/health/2023/01/05/1147000000/flu":
                "https://text.npr.org/1147000000",
            "https://www.npr.org/sections/the-picture-show/2026/12/21/g-s1-159407/images": None,
            "https://www.npr.org/sections/news/": None,
            "https://www.wric.com/2026/12/21/123456789/story": None,
        }
        for link, expected in cases.items():
            self.assertEqual(build.text_version(link), expected, link)

    def test_text_only_feed_skips_stories_without_a_text_copy(self):
        raw = ("<rss><channel>"
               "<item><title>A</title><link>https://www.npr.org/2026/12/20/nx-s1-1/a</link>"
               "<pubDate>Sun, 20 Dec 2026 10:00:00 GMT</pubDate></item>"
               "<item><title>B</title><link>https://www.npr.org/2026/12/20/g-s1-2/b</link>"
               "<pubDate>Sun, 20 Dec 2026 10:00:00 GMT</pubDate></item>"
               "</channel></rss>").encode()
        now = dt.datetime(2026, 12, 20, 12, tzinfo=dt.timezone.utc)
        story, = build.parse_feed(raw, "NPR", now, text_only=True)
        self.assertEqual((story["link"], story["page"]),
                         ("https://text.npr.org/nx-s1-1", "https://www.npr.org/2026/12/20/nx-s1-1/a"))
        self.assertEqual(len(build.parse_feed(raw, "NPR", now)), 2)


class Previews(unittest.TestCase):
    def test_takes_story_paragraphs_and_skips_captions(self):
        page = """<html><body><p>Menu</p><div id="storytext" class="storytext">
          <div class="bucketwrap image"><img src="x.jpg"><div class="caption">
            <p>A photo caption.</p></div></div>
          <p>First &amp; <a href="/x">linked</a> paragraph.</p>
          <aside><p>Related story</p></aside>
          <p>Second<br>paragraph.</p>
        </div><p>Footer</p></body></html>"""
        parser = build.StoryText()
        parser.feed(page)
        self.assertEqual(parser.paragraphs, ["First & linked paragraph.", "Second paragraph."])

    def test_opening_keeps_whole_paragraphs_within_the_limit(self):
        self.assertEqual(build.opening(["a" * 50, "b" * 40, "c" * 30], 100), ["a" * 50, "b" * 40])
        self.assertEqual(len(build.opening(["word " * 100], 200)[0]), 200)
        kept = build.opening(["a" * 400, "word " * 100], 800)
        self.assertEqual(len(kept), 2)
        self.assertTrue(kept[1].endswith("\u2026") and len(kept[1]) <= 400)
        self.assertEqual(build.opening(["a" * 700, "word " * 100], 800), ["a" * 700])
        self.assertEqual(build.opening([], 100), [])

    def test_reuses_earlier_previews_without_fetching(self):
        story = {"link": "https://text.npr.org/nx-s1-1", "page": "https://www.npr.org/x"}
        build.add_previews([story], [{"link": story["link"], "preview": ["Kept."]}])
        self.assertEqual(story["preview"], ["Kept."])


class NewsPage(unittest.TestCase):
    now = dt.datetime(2026, 12, 20, 12, tzinfo=build.EASTERN)

    def story(self, title, hour, text=False):
        return {"title": title, "link": "https://x.com/" + title, "source": "Src",
                "when": f"2026-12-20T{hour:02d}:00:00+00:00", "summary": "", "text": text}

    def test_all_tab_shares_space_and_national_has_its_own(self):
        data = {p["id"]: {"weather": None, "news": [self.story(f"{p['id']}{i}", 10, True)
                                                    for i in range(10)]}
                for p in build.NEWS_SECTIONS}
        everything = build.news_page(data, self.now)
        for place in build.NEWS_SECTIONS:
            self.assertEqual(everything.count(f"{place['name']} | Src"), 4)
        national = build.news_page(data, self.now, "national")
        self.assertIn('<td class=on><a href="news-national.html">National</a></td>', national)
        self.assertEqual(national.count('class="story"'), 10)
        self.assertNotIn("Full text", national)

    def test_national_tab_shows_previews_one_story_to_a_screen(self):
        story = dict(self.story("n", 10), preview=["One.", "Two."])
        data = {p["id"]: {"weather": None, "news": [story]} for p in build.NEWS_SECTIONS}
        national = build.news_page(data, self.now, "national")
        self.assertIn('<div class="story alone">', national)
        self.assertIn("<p>One.</p><p>Two.</p>", national)
        everything = build.news_page(data, self.now)
        self.assertNotIn("alone", everything)
        self.assertNotIn("<p>One.</p>", everything)

    def test_older_data_without_national_still_builds(self):
        data = {c["id"]: {"weather": None, "news": []} for c in build.CITIES}
        self.assertIn("No stories right now", build.news_page(data, self.now, "national"))


class Dashboard(unittest.TestCase):
    now = dt.datetime(2026, 12, 20, 12, tzinfo=build.EASTERN)
    data = {c["id"]: {"weather": None, "news": []} for c in build.CITIES}

    def test_shows_both_cities_or_the_chosen_one(self):
        both = build.dashboard(self.data, self.now)
        self.assertIn("<h2>Richmond</h2>", both)
        self.assertIn("<h2>Providence</h2>", both)
        one = build.dashboard(self.data, self.now, "providence")
        self.assertNotIn("<h2>Richmond</h2>", one)
        self.assertIn("<h2>Providence</h2>", one)
        self.assertIn('<td class=on><a href="weather-providence.html">', one)
        self.assertIn('<td><a href="weather-richmond.html">', one)


class Editions(unittest.TestCase):
    def test_every_edition_is_named_for_its_date(self):
        names = [p.stem for p in build.FOR_YOU.glob("*.md")]
        self.assertEqual(sorted(names), sorted(str(day) for day, _ in build.editions()))


if __name__ == "__main__":
    unittest.main()
