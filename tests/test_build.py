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


class Editions(unittest.TestCase):
    def test_every_edition_is_named_for_its_date(self):
        names = [p.stem for p in build.FOR_YOU.glob("*.md")]
        self.assertEqual(sorted(names), sorted(str(day) for day, _ in build.editions()))


if __name__ == "__main__":
    unittest.main()
