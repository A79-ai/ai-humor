"""Thin CLI wrapper: score one joke and print the result as JSON.

Usage:
    # From jokes/judge/
    python score.py "Why did the scarecrow win an award? Outstanding in his field."
    echo "Some joke." | python score.py -

    # As an installed CLI
    frameshift score "..."
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

# Allow running directly from jokes/judge/ without installing the package.
sys.path.insert(0, str(Path(__file__).parent))
import judge as _judge  # noqa: E402


def score_joke(text: str, api_key: str | None = None) -> dict:
    """Score a single joke. Returns the full result dict (score + diagnosis)."""
    key = api_key or os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise SystemExit("ERROR: provide --api-key or set ANTHROPIC_API_KEY")
    client = _judge.anthropic.Anthropic(api_key=key)
    return _judge.call_api(client, "cli", text)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Score a joke using the FrameShift rubric.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  frameshift score "Why did the scarecrow win an award? Outstanding in his field."
  echo "Some joke text." | frameshift score -
        """,
    )
    parser.add_argument(
        "joke",
        nargs="?",
        help='Joke text. Use "-" to read from stdin.',
    )
    parser.add_argument(
        "--api-key",
        help="Anthropic API key (defaults to ANTHROPIC_API_KEY env var).",
    )
    parser.add_argument(
        "--pretty",
        action="store_true",
        help="Pretty-print the JSON output.",
    )
    args = parser.parse_args()

    if args.joke is None or args.joke == "-":
        text = sys.stdin.read().strip()
    else:
        text = args.joke.strip()

    if not text:
        parser.error("No joke text provided.")

    result = score_joke(text, api_key=args.api_key)
    # Strip internal cache/usage fields from CLI output
    output = {k: v for k, v in result.items() if k not in ("usage", "_raw")}
    indent = 2 if args.pretty else None
    print(json.dumps(output, indent=indent))


if __name__ == "__main__":
    main()
