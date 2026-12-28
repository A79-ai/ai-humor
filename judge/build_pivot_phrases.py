"""Extract pivot phrase collection from corpus origin traces.

Writes data/pivot_phrases.jsonl — one record per pivot-type kernel:
  {phrase, move, reading_summary, example_joke_id, example_score, example_text}

Pivot moves included: idiom_literalisation, polysemy, homophone
"""
from __future__ import annotations

import json
import re
from pathlib import Path

HERE = Path(__file__).parent
DATA = HERE.parent / "data"

PIVOT_MOVES = {"idiom_literalisation", "polysemy", "homophone"}


def extract_phrase(kernel: str) -> str | None:
    """Pull the first single-quoted phrase from the kernel description."""
    m = re.search(r"'([^']+)'", kernel)
    return m.group(1) if m else None


def main() -> None:
    jokes: dict[str, dict] = {}
    with open(DATA / "jokes.jsonl", encoding="utf-8") as f:
        for line in f:
            j = json.loads(line)
            jokes[j["id"]] = j

    scores: dict[str, float] = {}
    with open(HERE / "scores.jsonl", encoding="utf-8") as f:
        for line in f:
            s = json.loads(line)
            scores[s["id"]] = s["score"]

    pivots = []
    for jid, j in jokes.items():
        o = j.get("origin")
        if not o or o.get("kernel_move") not in PIVOT_MOVES:
            continue
        kernel = o["kernel"]
        phrase = extract_phrase(kernel)
        score = scores.get(jid)

        if score is None:
            quality = "unscored"
        elif score >= 3.25:
            quality = "high"
        elif score >= 2.75:
            quality = "medium"
        else:
            quality = "low"

        pivots.append({
            "phrase": phrase,
            "move": o["kernel_move"],
            "reading_summary": kernel,
            "example_joke_id": jid,
            "example_score": score,
            "example_text": j["text"],
            "quality": quality,
        })

    pivots.sort(key=lambda x: (x["example_score"] or 0), reverse=True)

    out = DATA / "pivot_phrases.jsonl"
    with open(out, "w", encoding="utf-8") as f:
        for p in pivots:
            f.write(json.dumps(p) + "\n")

    print(f"Wrote {len(pivots)} pivot phrases to {out}")
    for q in ("high", "medium", "low", "unscored"):
        n = sum(1 for p in pivots if p["quality"] == q)
        print(f"  {q}: {n}")
    print()
    print("High-quality pivot phrases:")
    for p in pivots:
        if p["quality"] == "high":
            phrase = ('"{}"'.format(p["phrase"])) if p["phrase"] else "(no phrase extracted)"
            jid = p["example_joke_id"]; sc = p["example_score"]; mv = p["move"]
            print(f"  {jid} {sc:.2f} [{mv}]: {phrase}")


if __name__ == "__main__":
    main()
