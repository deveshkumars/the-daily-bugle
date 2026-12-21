# The Daily Bugle

News and weather for Richmond and Providence, in HTML simple enough for an old Kindle.

**http://dailybugle.deveshkumar.net** (https works too)

| Page | What it shows |
| --- | --- |
| Today | Date, time, and weather for both cities |
| News | Local headlines, for both cities or either one |
| For You | The day's file from `content/for-you/`, with links to earlier days |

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

Weather comes from the National Weather Service. Headlines link to their publishers.
