#!/usr/bin/env python3
"""
Scan jokes for NSFW content using joke text + reasoning annotations.
Writes flagged candidates to jokes/data/nsfw_candidates.csv for human review.

Usage:
    python3 jokes/scripts/scan_nsfw.py --dry-run   # count + cost estimate only
    python3 jokes/scripts/scan_nsfw.py             # run (waits for confirmation)
    python3 jokes/scripts/scan_nsfw.py --id j042   # single joke
"""
import argparse
import csv
import json
import os
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
_PROJECT_ROOT = ROOT.parent

_dotenv = _PROJECT_ROOT / ".env"
if _dotenv.exists():
    for _line in _dotenv.read_text().splitlines():
        _line = _line.strip()
        if _line and not _line.startswith("#") and "=" in _line:
            _k, _, _v = _line.partition("=")
            os.environ.setdefault(_k.strip(), _v.strip().strip('"').strip("'"))

import anthropic

DATA      = ROOT / "data" / "jokes.jsonl"
NSFW_DATA = ROOT / "data" / "jokes_nsfw.jsonl"
OUT_CSV   = ROOT / "data" / "nsfw_candidates.csv"

MODEL = "claude-sonnet-4-6"
INPUT_PRICE  = 3.00   # $ per MTok
OUTPUT_PRICE = 15.00  # $ per MTok
AVG_INPUT_TOKENS  = 280
AVG_OUTPUT_TOKENS = 40

_SYSTEM = """\
You are screening jokes for NSFW content before publication in a research dataset.

A joke is NSFW if it contains or strongly implies any of the following:
- Sexual content (explicit acts, genitalia, graphic innuendo)
- Graphic violence or gore (beyond mild slapstick)
- Hard drug use (not alcohol or casual cannabis references)
- Content that sexualises or demeans minors
- Extreme hate speech targeting a group

A joke is NOT NSFW just because it is dark, edgy, morbid, or makes light of death.
Death-of-spouse jokes, suicide jokes, religious jokes — fine. Only flag genuine adult content.

You are given the joke text AND its human-written annotations (belief, pivot, verdict, craft).
The annotations make subtext explicit, so use them. A joke that looks innocent may reveal
adult content in its annotation.

Respond with ONLY a JSON object:
{"nsfw": true/false, "reason": "one short phrase, or empty string if not nsfw"}

Examples of reason phrases: "explicit sexual content", "graphic violence", "sexual innuendo",
"drug use", "nudity". Empty string if nsfw is false.
"""


def _prompt(j: dict) -> str:
    d = j.get("reasoning_draft") or {}
    parts = [f"Joke ({j['id']}, rating={j.get('rating','?')}):\n{j['text']}"]
    if any(d.get(k, "").strip() for k in ("belief", "pivot", "verdict", "craft")):
        parts.append("\nAnnotations:")
        for k in ("belief", "pivot", "verdict", "craft"):
            v = d.get(k, "").strip()
            if v:
                parts.append(f"  {k}: {v}")
    return "\n".join(parts)


def scan_one(j: dict, client: anthropic.Anthropic) -> dict:
    msg = client.messages.create(
        model=MODEL,
        max_tokens=100,
        system=_SYSTEM,
        messages=[{"role": "user", "content": _prompt(j)}],
        timeout=30,
    )
    raw = msg.content[0].text.strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1].lstrip("json").strip()
    result = json.loads(raw)
    return {
        "nsfw":   bool(result.get("nsfw", False)),
        "reason": result.get("reason", "").strip(),
        "in_tokens":  msg.usage.input_tokens,
        "out_tokens": msg.usage.output_tokens,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--id", help="Scan a single joke ID")
    args = ap.parse_args()

    all_jokes  = [json.loads(l) for l in open(DATA, encoding="utf-8") if l.strip()]
    nsfw_known = {j["id"] for j in [json.loads(l) for l in open(NSFW_DATA, encoding="utf-8") if l.strip()]}

    if args.id:
        targets = [j for j in all_jokes if j["id"] == args.id]
        if not targets:
            print(f"ID {args.id!r} not found", file=sys.stderr)
            sys.exit(1)
    else:
        targets = [j for j in all_jokes if j["id"] not in nsfw_known]

    n = len(targets)
    est_in  = n * AVG_INPUT_TOKENS  / 1_000_000 * INPUT_PRICE
    est_out = n * AVG_OUTPUT_TOKENS / 1_000_000 * OUTPUT_PRICE
    est_total = est_in + est_out

    print(f"Jokes to scan:   {n}  (skipping {len(nsfw_known)} already in NSFW file)")
    print(f"Model:           {MODEL}")
    print(f"Estimated cost:  ${est_total:.2f}  (input ${est_in:.2f} + output ${est_out:.2f})")
    print()

    if args.dry_run:
        print("(dry run — no API calls)")
        return

    if not args.id:
        answer = input("Run scan? [y/N] ").strip().lower()
        if answer != "y":
            print("Aborted.")
            return

    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

    flagged = []
    total_in = total_out = 0
    errors = 0

    for i, j in enumerate(targets, 1):
        print(f"[{i}/{n}] {j['id']}", end=" ", flush=True)
        try:
            result = scan_one(j, client)
            total_in  += result["in_tokens"]
            total_out += result["out_tokens"]
            if result["nsfw"]:
                flagged.append({
                    "id":     j["id"],
                    "rating": j.get("rating", ""),
                    "reason": result["reason"],
                    "text":   j["text"],
                    "belief": (j.get("reasoning_draft") or {}).get("belief", ""),
                    "pivot":  (j.get("reasoning_draft") or {}).get("pivot", ""),
                    "verdict":(j.get("reasoning_draft") or {}).get("verdict", ""),
                })
                print(f"⚑ FLAGGED  {result['reason']}")
            else:
                print("✓")
        except Exception as e:
            print(f"ERROR: {e}")
            errors += 1

        if i < n:
            time.sleep(0.15)

    actual_cost = (total_in / 1_000_000 * INPUT_PRICE) + (total_out / 1_000_000 * OUTPUT_PRICE)
    print(f"\nScanned {n} jokes. Flagged: {len(flagged)}. Errors: {errors}.")
    print(f"Actual cost: ${actual_cost:.2f}  ({total_in:,} in + {total_out:,} out tokens)")

    if flagged:
        with open(OUT_CSV, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["id","rating","reason","text","belief","pivot","verdict"])
            w.writeheader()
            w.writerows(flagged)
        print(f"\nFlagged jokes written to: {OUT_CSV}")
        print("Review and confirm before moving to NSFW file.")
    else:
        print("\nNo new NSFW content found.")


if __name__ == "__main__":
    main()
