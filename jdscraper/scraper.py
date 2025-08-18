import os
import pickle
import random
import sys
import time
from collections import deque
from dataclasses import dataclass
from getpass import getpass
from html import unescape
from pathlib import Path
from typing import Deque, Dict, Optional, Set, Tuple, List

import requests
from bs4 import BeautifulSoup

from .utils import (
    ensure_parent_dir,
    is_same_domain,
    join_url,
    make_relative_link,
    normalize_url,
    strip_query,
    url_to_relpath,
)


USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
)


@dataclass
class ScraperConfig:
    base_url: str
    login_url: Optional[str]
    out_dir: Path
    delay_min: int
    delay_max: int
    max_pages: Optional[int]
    download_assets: bool
    respect_robots: bool
    resume: bool
    reseed: bool
    revisit_ttl: int
    probe_url: Optional[str]


class Scraper:
    def __init__(
        self,
        base_url: str,
        login_url: Optional[str],
        out_dir: str,
        delay_min: int,
        delay_max: int,
        max_pages: Optional[int],
        download_assets: bool,
        respect_robots: bool,
        resume: bool = True,
        reseed: bool = True,
        revisit_ttl: Optional[int] = 0,
        probe_url: Optional[str] = None,
    ) -> None:
        self.cfg = ScraperConfig(
            base_url=base_url.rstrip("/"),
            login_url=login_url,
            out_dir=Path(out_dir),
            delay_min=delay_min,
            delay_max=delay_max,
            max_pages=max_pages,
            download_assets=download_assets,
            respect_robots=respect_robots,
            resume=resume,
            reseed=reseed,
            revisit_ttl=(revisit_ttl or 0),
            probe_url=probe_url,
        )
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        })
        self.cookies_path = self.cfg.out_dir / "session.pkl"
        self.visited: Set[str] = set()
        self.enqueued: Set[str] = set()
        self.queue: Deque[str] = deque()
        self.state_path = self.cfg.out_dir / "crawl_state.pkl"
        self.last_fetch: Dict[str, float] = {}

    def run(self) -> None:
        self.cfg.out_dir.mkdir(parents=True, exist_ok=True)
        self._load_cookies()
        self._ensure_login()
        print(
            f"Starting crawl at {self.cfg.base_url} — saving to {self.cfg.out_dir}"
        )
        # Load prior crawl state if requested
        state_loaded = False
        if self.cfg.resume:
            state_loaded = self._load_state()
        if not state_loaded:
            self.queue.append(self.cfg.base_url)
            self.enqueued.add(normalize_url(self.cfg.base_url))
        # Always reseed base to discover new links if requested
        if self.cfg.reseed:
            nbase = normalize_url(self.cfg.base_url)
            if nbase in self.visited:
                self.visited.discard(nbase)
            # Enqueue base regardless of prior enqueued state
            self.queue.append(self.cfg.base_url)
            self.enqueued.add(nbase)

        pages_fetched = 0
        try:
            while self.queue:
                if self.cfg.max_pages is not None and pages_fetched >= self.cfg.max_pages:
                    print(f"Reached max pages: {self.cfg.max_pages}")
                    break

                url = self.queue.popleft()
                nurl = normalize_url(url)
                if nurl in self.visited and not self._is_expired(nurl):
                    continue
                if nurl in self.visited and self._is_expired(nurl):
                    self.visited.discard(nurl)

                try:
                    content, ctype, final_url = self._fetch(url)
                except Exception as e:
                    print(f"[WARN] Fetch failed for {url}: {e}")
                    # Polite delay even on failure
                    self._sleep()
                    continue

                pages_fetched += 1
                self.visited.add(nurl)
                self.last_fetch[nurl] = time.time()

                saved_path = self._save_content(final_url, content, ctype)

                if ctype and "html" in ctype.lower():
                    try:
                        new_links = self._process_html(final_url, saved_path)
                        self._enqueue_links(new_links)
                    except Exception as e:
                        print(f"[WARN] HTML process failed for {final_url}: {e}")

                # Persist cookies/state occasionally
                if pages_fetched % 5 == 0:
                    self._save_cookies()
                    self._save_state()

                # Enforce polite delay between page fetches
                self._sleep()
        except KeyboardInterrupt:
            print("\nInterrupted by user. Saving state...")
        finally:
            self._save_cookies()
            self._save_state()
            print("Crawl complete.")

    # --- Session & Login ---

    def _load_cookies(self) -> None:
        if self.cookies_path.exists():
            try:
                with open(self.cookies_path, "rb") as f:
                    cookies = pickle.load(f)
                self.session.cookies.update(cookies)
                print("Loaded saved session cookies.")
            except Exception:
                print("[INFO] Could not load cookies; starting new session.")

    def _save_cookies(self) -> None:
        try:
            with open(self.cookies_path, "wb") as f:
                pickle.dump(self.session.cookies, f)
        except Exception as e:
            print(f"[WARN] Failed to save cookies: {e}")

    # --- Crawl State Persistence ---

    def _load_state(self) -> bool:
        if not self.state_path.exists():
            return False
        try:
            with open(self.state_path, "rb") as f:
                data = pickle.load(f)
            if not isinstance(data, dict):
                return False
            base = data.get("base_url")
            if base and normalize_url(base) != normalize_url(self.cfg.base_url):
                # Different project; ignore state
                print("[INFO] Found state for a different base URL; ignoring.")
                return False
            self.visited = set(data.get("visited", []))
            self.enqueued = set(data.get("enqueued", []))
            qlist: List[str] = list(data.get("queue", []))
            self.queue = deque(qlist)
            self.last_fetch = dict(data.get("last_fetch", {}))
            print(f"Loaded crawl state: {len(self.visited)} visited, {len(self.queue)} queued.")
            return True
        except Exception as e:
            print(f"[WARN] Failed to load crawl state: {e}")
            return False

    def _save_state(self) -> None:
        try:
            ensure_parent_dir(self.state_path)
            data = {
                "base_url": self.cfg.base_url,
                "visited": list(self.visited),
                "enqueued": list(self.enqueued),
                "queue": list(self.queue),
                "last_fetch": self.last_fetch,
            }
            with open(self.state_path, "wb") as f:
                pickle.dump(data, f)
        except Exception as e:
            print(f"[WARN] Failed to save crawl state: {e}")

    # --- Helpers ---

    def _is_expired(self, nurl: str) -> bool:
        ttl = self.cfg.revisit_ttl or 0
        if ttl <= 0:
            return False
        last = self.last_fetch.get(nurl)
        if last is None:
            return True
        return (time.time() - last) >= ttl

    def _is_authenticated(self) -> bool:
        probe = self.cfg.probe_url or self.cfg.login_url or self.cfg.base_url
        try:
            r = self.session.get(probe, timeout=30, allow_redirects=True)
        except Exception:
            return False
        if r.status_code >= 400:
            return False
        text = r.text.lower()
        # If a password field is present in a form, likely not logged in
        if "<form" in text and "password" in text:
            return False
        # If explicit logout is present, likely logged in
        if any(tok in text for tok in ["logout", "log out", "sign out", "my account"]):
            return True
        # Heuristic: if login URL was requested but got redirected elsewhere, assume authenticated
        if self.cfg.login_url and normalize_url(r.url) != normalize_url(self.cfg.login_url):
            return True
        return False

    def _ensure_login(self) -> None:
        # If existing cookies appear valid, skip prompting
        if self._is_authenticated():
            print("Existing session appears valid; skipping login.")
            return
        print("Login required to access content.")
        username = input("Username or email: ").strip()
        password = getpass("Password: ")
        if not username or not password:
            print("Username and password are required.")
            sys.exit(2)

        login_url = self.cfg.login_url
        if not login_url:
            # Try common login pages (WordPress patterns and generics)
            candidates = [
                "/wp-login.php",
                "/my-account/",
                "/account/",
                "/login",
                "/signin",
                "/sign-in",
            ]
            login_url = None
            for path in candidates:
                url = self.cfg.base_url + path
                try:
                    r = self.session.get(url, timeout=30)
                    if r.status_code == 200 and ("password" in r.text.lower()):
                        login_url = url
                        break
                except Exception:
                    continue
            if not login_url:
                login_url = self.cfg.base_url

        print(f"Attempting login at: {login_url}")
        # Best-effort: fetch form, submit including hidden fields
        r = self.session.get(login_url, timeout=30)
        r.raise_for_status()
        soup = BeautifulSoup(r.text, "lxml")
        form = None
        for f in soup.find_all("form"):
            if f.find("input", {"type": "password"}):
                form = f
                break
        if not form:
            # Fallback: post to wp-login.php
            post_url = login_url
            data = {"log": username, "pwd": password, "rememberme": "forever"}
        else:
            action = form.get("action") or login_url
            post_url = requests.compat.urljoin(login_url, action)
            method = (form.get("method") or "post").lower()
            inputs = form.find_all("input")
            data: Dict[str, str] = {}
            for inp in inputs:
                name = inp.get("name")
                if not name:
                    continue
                itype = (inp.get("type") or "text").lower()
                val = inp.get("value") or ""
                if itype == "password":
                    data[name] = password
                elif name.lower() in {"log", "username", "user", "user_login", "email", "user_email"}:
                    data[name] = username
                else:
                    data[name] = val
            if not any(k for k in data.keys() if k != "" and k != None):
                data = {"log": username, "pwd": password}
            if method != "post":
                # Force POST to be safe for creds
                method = "post"
        # Submit
        resp = self.session.post(post_url, data=data, timeout=30, allow_redirects=True)
        if resp.status_code not in (200, 302):
            print(f"[WARN] Login response status: {resp.status_code}")
        # Heuristic: if we still see a password field, login failed
        if "password" in resp.text.lower() and "logout" not in resp.text.lower():
            print("[WARN] Login may have failed (password form still present). Continuing anyway.")
        else:
            print("Login attempt completed.")
        # Verify authentication status after login attempt
        if not self._is_authenticated():
            print("[WARN] Session may not be authenticated; continuing anyway.")

    # --- Fetch & Save ---

    def _fetch(self, url: str) -> Tuple[bytes, Optional[str], str]:
        resp = self.session.get(url, timeout=60)
        resp.raise_for_status()
        ctype = resp.headers.get("Content-Type", "")
        # respect redirects final URL
        final_url = resp.url
        return resp.content, ctype, final_url

    def _save_content(self, url: str, content: bytes, content_type: Optional[str]) -> Path:
        rel = url_to_relpath(url, self.cfg.base_url)
        # Choose extension if needed for text/html without explicit filename
        if content_type and "html" in content_type.lower():
            if rel.suffix == "":
                if rel.name != "index.html":
                    rel = rel.with_suffix(".html")
        out_path = self.cfg.out_dir / rel
        ensure_parent_dir(out_path)
        mode = "wb"
        with open(out_path, mode) as f:
            f.write(content)
        print(f"Saved: {url} -> {out_path}")
        return out_path

    def _process_html(self, url: str, saved_path: Path) -> Set[str]:
        with open(saved_path, "rb") as f:
            raw = f.read()
        try:
            text = raw.decode("utf-8", errors="replace")
        except Exception:
            text = raw.decode("latin-1", errors="replace")
        soup = BeautifulSoup(text, "lxml")

        # Collect links for crawler
        discovered: Set[str] = set()
        for a in soup.find_all("a"):
            href = a.get("href")
            abs_url = join_url(url, href or "")
            if not abs_url:
                continue
            discovered.add(abs_url)

        # Asset tags to download and rewrite
        asset_attrs = [
            ("img", "src"),
            ("script", "src"),
            ("link", "href"),
        ]

        if self.cfg.download_assets:
            for tag, attr in asset_attrs:
                for el in soup.find_all(tag):
                    link = el.get(attr)
                    abs_url = join_url(url, link or "")
                    if not abs_url:
                        continue
                    # Only download first-party assets
                    if not is_same_domain(abs_url, self.cfg.base_url):
                        continue
                    try:
                        content, ctype, final = self._fetch(abs_url)
                        asset_path = self._save_content(final, content, ctype)
                        rel_link = make_relative_link(saved_path, asset_path)
                        el[attr] = rel_link
                    except Exception as e:
                        # Leave original link on failure
                        print(f"[WARN] Asset fetch failed {abs_url}: {e}")

        # Rewrite in-domain links to local paths
        for a in soup.find_all("a"):
            href = a.get("href")
            abs_url = join_url(url, href or "")
            if not abs_url:
                continue
            if not is_same_domain(abs_url, self.cfg.base_url):
                continue
            local_path = self.cfg.out_dir / url_to_relpath(abs_url, self.cfg.base_url)
            rel_link = make_relative_link(saved_path, local_path)
            a["href"] = rel_link

        # Save the possibly rewritten HTML back to disk
        html_bytes = soup.encode(formatter="html")
        with open(saved_path, "wb") as f:
            f.write(html_bytes)

        return discovered

    def _enqueue_links(self, links: Set[str]) -> None:
        for link in links:
            nurl = normalize_url(link)
            if nurl in self.enqueued:
                continue
            if nurl in self.visited and not self._is_expired(nurl):
                continue
            if nurl in self.visited and self._is_expired(nurl):
                self.visited.discard(nurl)
            # Stay in domain
            if not is_same_domain(nurl, self.cfg.base_url):
                continue
            # Skip common logout patterns
            if any(x in nurl.lower() for x in ["logout", "signout", "logoff"]):
                continue
            self.queue.append(nurl)
            self.enqueued.add(nurl)

    def _sleep(self) -> None:
        delay = random.uniform(self.cfg.delay_min, self.cfg.delay_max)
        delay = max(0, delay)
        print(f"Sleeping {delay:.1f}s for politeness...")
        time.sleep(delay)
