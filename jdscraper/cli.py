import argparse
import sys

from .scraper import Scraper
from .server import serve_directory


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="jdscraper",
        description="Scrape a site (jebdunnuck.com by default) and serve locally.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_scrape = sub.add_parser("scrape", help="Scrape the site to local files")
    p_scrape.add_argument(
        "--base-url",
        default="https://www.jebdunnuck.com",
        help="Base URL to crawl (default: https://www.jebdunnuck.com)",
    )
    p_scrape.add_argument(
        "--login-url",
        default=None,
        help="Optional explicit login page URL (auto-detected if omitted)",
    )
    p_scrape.add_argument(
        "--out",
        default="out",
        help="Output directory for scraped content (default: out)",
    )
    p_scrape.add_argument(
        "--delay-min",
        type=int,
        default=10,
        help="Minimum delay between page fetches in seconds (default: 10)",
    )
    p_scrape.add_argument(
        "--delay-max",
        type=int,
        default=60,
        help="Maximum delay between page fetches in seconds (default: 60)",
    )
    p_scrape.add_argument(
        "--max-pages",
        type=int,
        default=None,
        help="Optional cap on number of pages to fetch",
    )
    p_scrape.add_argument(
        "--download-assets",
        dest="download_assets",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Download first-party assets (images/CSS/JS) (default: true)",
    )
    p_scrape.add_argument(
        "--respect-robots",
        action="store_true",
        help="Respect robots.txt (off by default)",
    )
    p_scrape.add_argument(
        "--resume",
        dest="resume",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Resume from saved crawl state if present (default: true)",
    )
    p_scrape.add_argument(
        "--reseed",
        dest="reseed",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Always (re)queue the base URL to discover new content (default: true)",
    )
    p_scrape.add_argument(
        "--revisit-ttl",
        type=int,
        default=0,
        help="Seconds after which previously visited pages are revisited (0=disable)",
    )
    p_scrape.add_argument(
        "--probe-url",
        default=None,
        help="URL to probe for login status (defaults to --login-url or --base-url)",
    )

    p_serve = sub.add_parser("serve", help="Serve a directory locally")
    p_serve.add_argument(
        "--out", default="out", help="Directory to serve (default: out)"
    )
    p_serve.add_argument(
        "--port", type=int, default=8000, help="Port to serve on (default: 8000)"
    )

    return parser


def cmd_scrape(args: argparse.Namespace) -> int:
    scraper = Scraper(
        base_url=args.base_url,
        login_url=args.login_url,
        out_dir=args.out,
        delay_min=args.delay_min,
        delay_max=args.delay_max,
        max_pages=args.max_pages,
        download_assets=args.download_assets,
        respect_robots=args.respect_robots,
        resume=args.resume,
        reseed=args.reseed,
        revisit_ttl=args.revisit_ttl,
        probe_url=args.probe_url,
    )
    scraper.run()
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    serve_directory(directory=args.out, port=args.port)
    return 0


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "scrape":
        return cmd_scrape(args)
    elif args.command == "serve":
        return cmd_serve(args)
    else:
        parser.error("Unknown command")
        return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
