"""CLI: print the England v Ghana World Cup 2026 match from a live feed.

Usage:
    python -m football_stats            # one-shot
    python -m football_stats --watch    # poll every 30s for live updates
"""

from __future__ import annotations

import argparse
import os
import sys
import time

from .feeds import find_england_ghana


def _load_dotenv() -> None:
    """Minimal .env loader so APIFOOTBALL_KEY works without extra deps."""
    path = os.path.join(os.getcwd(), ".env")
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip())


def render(match) -> str:
    if match is None:
        return "No England v Ghana match found in the available feeds yet."
    lines = [str(match)]
    if match.events:
        lines.append("")
        lines.extend(f"  {ev}" for ev in match.events)
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="England v Ghana live feed")
    parser.add_argument(
        "--watch",
        action="store_true",
        help="poll every --interval seconds until the match finishes",
    )
    parser.add_argument("--interval", type=int, default=30, help="poll seconds")
    args = parser.parse_args(argv)

    _load_dotenv()
    api_key = os.environ.get("APIFOOTBALL_KEY", "").strip()
    if not api_key:
        print(
            "Note: APIFOOTBALL_KEY not set - using the no-key openfootball "
            "fallback (results, not minute-by-minute live).\n",
            file=sys.stderr,
        )

    if not args.watch:
        print(render(find_england_ghana(api_key)))
        return 0

    try:
        while True:
            match = find_england_ghana(api_key)
            print("\033[2J\033[H", end="")  # clear screen
            print(render(match))
            if match is not None and match.status == "finished":
                return 0
            time.sleep(args.interval)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
