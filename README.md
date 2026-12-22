# The Daily Bugle

News and weather for Richmond and Providence, in HTML simple enough for an old Kindle.

**http://dailybugle.deveshkumar.net** (https works too)

| Page | What it shows |
| --- | --- |
| Today | Date, time, and weather, for both cities or either one |
| News | Local headlines for each city, and a National tab of NPR stories, one to a screen with the opening of each article |
| For You | The day's file from `content/for-you/`, with links to earlier days |

Pages longer than the screen get Back page and Next page buttons (`static/pages.js`).
With JavaScript off they scroll instead.

## Run it locally

Needs Python 3.9 or later, nothing to install.

```bash
python3 build.py
python3 -m http.server 8000 -d _site
```

## How it updates

`.github/workflows/deploy.yml` rebuilds the site on every push and about every 30
minutes. Open pages check for a new build every 10 minutes and reload when there is one.
GitHub pauses scheduled runs after 60 days without repo activity; any commit prevents that.

To publish a For You edition, add `content/for-you/YYYY-MM-DD.md` and push. The format
is in [CLAUDE.md](CLAUDE.md).

Weather comes from the National Weather Service. Local headlines link to their publishers;
NPR headlines link to text.npr.org, NPR's text-only site. Old Kindles can't open it, so
the National tab shows the first few paragraphs of each article instead (about 800 characters).
