JDScraper — JebDunnuck.com Site Scraper and Local Server

Overview

- Scrapes pages and subpages from a target site (default: https://www.jebdunnuck.com) after logging in with your credentials.
- Saves the full site tree to local files, with a polite random delay between page fetches (10–60 seconds by default).
- Optionally downloads first‑party assets (images, CSS, JS) and rewrites in‑site links to point to local files for offline viewing.
- Serves the scraped content locally via a simple HTTP server for convenient browsing.

Quick Start

1) Create a virtualenv and install dependencies

   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt

2) Scrape the site (you’ll be prompted for login)

   python -m jdscraper scrape --base-url https://www.jebdunnuck.com \
       --out out --delay-min 10 --delay-max 60 --download-assets

   Flags
   - --base-url: Base site URL to crawl.
   - --login-url: Optional explicit login page URL (auto-detected if omitted).
   - --out: Output directory (default: out).
   - --delay-min/--delay-max: Polite delay (seconds) between page fetches.
   - --max-pages: Safety cap; omit to traverse entire reachable site.
   - --download-assets/--no-download-assets: Toggle first‑party asset download.
   - --respect-robots: Respect robots.txt for crawling.
   - --resume/--no-resume: Resume from saved crawl state (default: on).
   - --reseed/--no-reseed: Always re-queue the base URL to discover new content on subsequent runs (default: on).
   - --revisit-ttl: Seconds after which visited pages are revisited to refresh content (0 disables; default: 0).
   - --probe-url: URL to probe for login status (defaults to --login-url or --base-url).

3) Serve the scraped content locally

   python -m jdscraper serve --out out --port 8000

Notes & Tips

- Login: The scraper attempts to detect a login form automatically (common WordPress patterns). You can supply a specific login URL via --login-url if detection fails. Your password is requested securely (not echoed). Cookies are stored in out/session.pkl to reuse sessions across runs.
- Auto-login: If valid cookies are present, the scraper probes --probe-url (or --login-url/base URL) and skips the login prompt when authenticated.
- Resume: The crawler saves state to out/crawl_state.pkl (visited pages, queue, timestamps). With --resume (default), it restores that state on the next run and continues. With --reseed (default), it also re-queues the base URL so newly posted content linked from the homepage is discovered on subsequent runs.
- Refresh: With --revisit-ttl set (>0), previously visited pages are considered stale after the TTL and will be re-fetched on subsequent runs (or in the same run if re-discovered), ensuring new or updated material is picked up.
- Scope: Only in‑domain links are crawled; external links are left as-is. Assets are downloaded only for the same domain when --download-assets is set.
- Delays: The scraper sleeps a uniform random interval between each page fetch to be polite. Assets may be fetched without additional delay to keep total time reasonable.
- Robots: Use --respect-robots to opt into robots.txt rules.
- Disclaimer: Use responsibly and in accordance with the website’s Terms of Use. This tool is provided for personal, lawful use only.

Testing

- Install pytest in your environment: `pip install pytest`
- Run tests: `pytest -q`
