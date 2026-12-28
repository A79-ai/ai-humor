"""Produce the canonical stratified eval / dev split.

Writes data/eval_ids.json — a frozen list of joke IDs in the held-out eval set.
Everything else in the eval-eligible pool is the dev set.

Run once; commit the output. Never re-run with a different seed.

Stratification targets (rating band → n_eval):
  Found (~22% per band):   1.0-1.5→1, 2.0→6, 2.25→2, 2.5→14, 2.75→18,
                            3.0→27, 3.25→18, 3.5→11, 4.0→2, 4.5+→1
  Generated (~30% per band): 1.0-1.5→6, 2.0→15, 2.25→5, 2.5→42, 2.75→27, 3.0→5 (all)
"""
from __future__ import annotations

import json
import random
from pathlib import Path

HERE = Path(__file__).parent
DATA = HERE.parent / "data"
SEED = 42


def rating_band(r: float) -> str:
    if r <= 1.5:  return "1.0-1.5"
    if r <= 2.0:  return "2.0"
    if r <= 2.25: return "2.25"
    if r <= 2.5:  return "2.5"
    if r <= 2.75: return "2.75"
    if r <= 3.0:  return "3.0"
    if r <= 3.25: return "3.25"
    if r <= 3.5:  return "3.5"
    if r <= 4.0:  return "4.0"
    return "4.5+"


FOUND_TARGETS = {
    "1.0-1.5": 1,
    "2.0":     6,
    "2.25":    2,
    "2.5":     14,
    "2.75":    18,
    "3.0":     27,
    "3.25":    18,
    "3.5":     11,
    "4.0":     2,
    "4.5+":    1,
}

GENERATED_TARGETS = {
    "1.0-1.5": 6,
    "2.0":     15,
    "2.25":    5,
    "2.5":     42,
    "2.75":    27,
    "3.0":     5,  # take all — too sparse to subsample
}


def sample_band(jokes: list[dict], n: int, rng: random.Random) -> list[str]:
    if n >= len(jokes):
        return [j["id"] for j in jokes]
    return [j["id"] for j in rng.sample(jokes, n)]


def main() -> None:
    jokes = []
    with open(DATA / "jokes.jsonl", encoding="utf-8") as f:
        for line in f:
            jokes.append(json.loads(line))

    eligible = [
        j for j in jokes
        if not j.get("in_judge_prompt") and j.get("rating") is not None
    ]

    found = [j for j in eligible if not j.get("is_generated")]
    generated = [j for j in eligible if j.get("is_generated")]

    # Group by band
    def by_band(pool: list[dict]) -> dict[str, list[dict]]:
        bands: dict[str, list[dict]] = {}
        for j in pool:
            b = rating_band(j["rating"])
            bands.setdefault(b, []).append(j)
        return bands

    rng = random.Random(SEED)
    eval_ids: list[str] = []

    for band, target in FOUND_TARGETS.items():
        pool = by_band(found).get(band, [])
        eval_ids.extend(sample_band(pool, target, rng))

    for band, target in GENERATED_TARGETS.items():
        pool = by_band(generated).get(band, [])
        eval_ids.extend(sample_band(pool, target, rng))

    out = DATA / "eval_ids.json"
    out.write_text(json.dumps(sorted(eval_ids), indent=2), encoding="utf-8")
    print(f"Wrote {len(eval_ids)} eval IDs to {out}")

    # Summary
    eval_set = {j["id"] for j in eligible if j["id"] in set(eval_ids)}
    found_eval = sum(1 for j in found if j["id"] in eval_set)
    gen_eval   = sum(1 for j in generated if j["id"] in eval_set)
    found_dev  = len(found) - found_eval
    gen_dev    = len(generated) - gen_eval
    print(f"  Eval:  {found_eval} found + {gen_eval} generated = {found_eval + gen_eval}")
    print(f"  Dev:   {found_dev} found + {gen_dev} generated = {found_dev + gen_dev}")


if __name__ == "__main__":
    main()
