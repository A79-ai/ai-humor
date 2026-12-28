"""Curate pivot_phrases.jsonl.

Auto-drops:
  - phrases longer than 4 words (descriptions, not idioms)
  - phrases on the crude-word blocklist

Writes:
  data/pivot_phrases.jsonl          — cleaned collection
  data/pivot_phrases_flagged.jsonl  — dropped entries with reason (for review)

Usage:
    python3 curate_pivot_phrases.py [--dry-run]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

HERE = Path(__file__).parent
DATA = HERE.parent / "data"

# Body-part or sexual-act terms that make a poor research benchmark pivot
CRUDE_WORDS = {
    "fisting", "dick", "cock", "pussy", "cunt", "tits", "boobs", "ass",
    "asshole", "fuck", "shit", "bitch", "blowjob", "handjob", "cum",
    "erection", "penis", "vagina", "clitoris", "orgasm", "masturbat",
    "dildo", "porn", "horny", "boner", "balls", "scrotum",
}


def is_crude(phrase: str) -> bool:
    low = phrase.lower()
    return any(w in low for w in CRUDE_WORDS)


def is_too_long(phrase: str) -> bool:
    return len(phrase.split()) > 4


def flag_reason(phrase: str) -> str | None:
    if not phrase:
        return "empty phrase"
    if is_crude(phrase):
        return "crude"
    if is_too_long(phrase):
        return "description (>4 words)"
    return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    phrases = []
    with open(DATA / "pivot_phrases.jsonl", encoding="utf-8") as f:
        for line in f:
            phrases.append(json.loads(line))

    kept = []
    flagged = []
    for p in phrases:
        phrase = (p.get("phrase") or "").strip()
        reason = flag_reason(phrase)
        if reason:
            flagged.append({**p, "_flag_reason": reason})
        else:
            kept.append(p)

    print(f"Total: {len(phrases)}")
    print(f"Kept:    {len(kept)}")
    print(f"Flagged: {len(flagged)}")

    from collections import Counter
    reasons = Counter(f["_flag_reason"] for f in flagged)
    for reason, n in reasons.most_common():
        print(f"  {reason}: {n}")

    if not args.dry_run:
        with open(DATA / "pivot_phrases.jsonl", "w", encoding="utf-8") as f:
            for p in kept:
                f.write(json.dumps(p) + "\n")
        with open(DATA / "pivot_phrases_flagged.jsonl", "w", encoding="utf-8") as f:
            for p in flagged:
                f.write(json.dumps(p) + "\n")
        print(f"\nWrote {len(kept)} to pivot_phrases.jsonl")
        print(f"Wrote {len(flagged)} to pivot_phrases_flagged.jsonl")
    else:
        print("\n(dry run — no files written)")

    # Sample of what gets dropped by each reason
    for reason in reasons:
        sample = [f for f in flagged if f["_flag_reason"] == reason][:5]
        print(f"\nSample [{reason}]:")
        for p in sample:
            print(f'  "{p.get("phrase","")}": {(p.get("example_text") or "")[:70]}')


if __name__ == "__main__":
    main()
