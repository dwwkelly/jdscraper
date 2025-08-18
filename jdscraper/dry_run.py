import os
import pickle
import time
from pathlib import Path
from typing import Dict, Tuple, Optional

from .scraper import Scraper


def make_scraper(out_dir: Path, pages: Dict[str, Tuple[bytes, str]], base_url: str = "https://dry.run") -> Scraper:
    s = Scraper(
        base_url=base_url,
        login_url=None,
        out_dir=str(out_dir),
        delay_min=0,
        delay_max=0,
        max_pages=None,
        download_assets=False,
        respect_robots=False,
        resume=True,
        reseed=True,
        revisit_ttl=0,
        probe_url=None,
    )

    # Monkeypatch login and auth to avoid prompts and network
    s._ensure_login = lambda: None  # type: ignore
    s._is_authenticated = lambda: True  # type: ignore

    def fake_fetch(url: str):
        # Normalize without fragments/queries mostly irrelevant here
        if url.endswith("/"):
            key = url[:-1]
        else:
            key = url
        if key in pages:
            content, ctype = pages[key]
            return content, ctype, key
        # Default empty page
        return b"<html><body>404</body></html>", "text/html", key

    s._fetch = fake_fetch  # type: ignore
    return s


def run_dry_run() -> None:
    base = "https://dry.run"
    out = Path("out/dryrun")
    if out.exists():
        # Clean previous run outputs
        for p in out.rglob("*"):
            if p.is_file():
                try:
                    p.unlink()
                except Exception:
                    pass
    out.mkdir(parents=True, exist_ok=True)

    # Initial site with one linked page
    pages_v1: Dict[str, Tuple[bytes, str]] = {
        base: (b"<html><body><a href='/page1'>p1</a></body></html>", "text/html"),
        f"{base}/page1": (b"<html><body>page1</body></html>", "text/html"),
    }
    s1 = make_scraper(out, pages_v1, base)
    s1.run()

    state_path = out / "crawl_state.pkl"
    assert state_path.exists(), "crawl_state.pkl not created"
    data1 = pickle.load(open(state_path, "rb"))
    visited1 = set(data1.get("visited", []))
    assert base in visited1 and f"{base}/page1" in visited1, "Initial pages not visited"

    # Update site: root now links to a new page
    pages_v2: Dict[str, Tuple[bytes, str]] = {
        base: (b"<html><body><a href='/page1'>p1</a> <a href='/new'>new</a></body></html>", "text/html"),
        f"{base}/page1": (b"<html><body>page1</body></html>", "text/html"),
        f"{base}/new": (b"<html><body>new page</body></html>", "text/html"),
    }
    s2 = make_scraper(out, pages_v2, base)
    s2.run()

    data2 = pickle.load(open(state_path, "rb"))
    visited2 = set(data2.get("visited", []))
    assert f"{base}/new" in visited2, "New page was not discovered on reseed"

    print("Dry run OK: resume + reseed + state save/load verified.")


if __name__ == "__main__":
    run_dry_run()

