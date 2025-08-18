import hashlib
import os
import re
from pathlib import Path
from typing import Optional

from urllib.parse import urlparse, urlunparse, urljoin, quote, unquote


SAFE_SEGMENT_RE = re.compile(r"[^A-Za-z0-9._-]+")


def normalize_url(url: str) -> str:
    """Normalize URL for deduping.

    - Strip fragment
    - Lowercase scheme
    - Normalize host (case + strip leading www.) and preserve port
    - Normalize path by unquoting/re-quoting
    """
    parsed = urlparse(url)
    parsed = parsed._replace(fragment="")
    # Normalize host and preserve port if present
    host, sep, port = parsed.netloc.partition(":")
    host = _normalize_host(host)
    netloc = host + (sep + port if port else "")
    # Normalize path: keep as-is but unquote/re-quote to avoid dup forms
    path = quote(unquote(parsed.path))
    return urlunparse((parsed.scheme.lower(), netloc, path, parsed.params, parsed.query, ""))


def _normalize_host(host: str) -> str:
    host = host.lower().strip(".")
    # Treat www subdomain as equivalent to apex
    if host.startswith("www."):
        host = host[4:]
    return host


def is_same_domain(url: str, base: str) -> bool:
    pu, pb = urlparse(url), urlparse(base)
    return _normalize_host(pu.netloc) == _normalize_host(pb.netloc)


def strip_query(url: str) -> str:
    p = urlparse(url)
    return urlunparse((p.scheme, p.netloc, p.path, p.params, "", ""))


def url_to_relpath(url: str, base: str) -> Path:
    """Return a relative local path for a URL under the site root.

    Rules:
    - If path ends with '/', write 'index.html' under that folder.
    - If last segment has a dot, keep that filename.
    - Else, create a folder with last segment and 'index.html'.
    - If there is a query, append a deterministic folder '__q_<sha1>'.
    - Always return a relative Path (no drive/root).
    """
    p = urlparse(url)
    site_root = urlparse(base)
    if not is_same_domain(url, base):
        # For external, keep netloc as folder to avoid collisions
        prefix = Path(safe_segment(p.netloc))
    else:
        prefix = Path("")

    path = p.path
    if not path or path.endswith("/"):
        rel = Path(path or "/")
        rel = rel / "index.html"
    else:
        last = Path(p.path).name
        if "." in last:
            rel = Path(p.path)
        else:
            rel = Path(p.path) / "index.html"

    # Query handling
    if p.query:
        qhash = hashlib.sha1(p.query.encode("utf-8")).hexdigest()[:10]
        rel = rel.parent / f"__q_{qhash}" / rel.name

    # Normalize and strip leading '/'
    rel = Path(str(rel).lstrip("/"))
    return (prefix / rel)


def safe_segment(name: str) -> str:
    name = SAFE_SEGMENT_RE.sub("-", name).strip("-")
    return name or "_"


def ensure_parent_dir(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)


def make_relative_link(from_file: Path, to_file: Path) -> str:
    """Return a relative path string from from_file to to_file for HTML href/src."""
    try:
        rel = os.path.relpath(to_file, start=from_file.parent)
    except ValueError:
        # On different drives or errors, fallback to absolute-ish path
        rel = str(to_file)
    # Use URL-style separators
    return rel.replace(os.sep, "/")


def join_url(base: str, link: str) -> Optional[str]:
    link = link.strip()
    if not link:
        return None
    if link.startswith("mailto:") or link.startswith("tel:"):
        return None
    if link.startswith("#"):
        return None
    return urljoin(base, link)
