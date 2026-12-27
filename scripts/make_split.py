#!/usr/bin/env python3
"""
Generate a canonical measurement set for the joke benchmark.

Stratifies by rating bucket and is_generated, samples ~100 jokes,
and writes their IDs to jokes/data/measurement_set_ids.txt.

The remaining SFW jokes form the in-context pool (pool_ids.txt).

Usage:
    python3 jokes/scripts/make_split.py              # dry run, shows distribution
    python3 jokes/scripts/make_split.py --write      # write the split files
    python3 jokes/scripts/make_split.py --size 80    # different measurement set size
"""
import argparse
import json
import pathlib
import random

ROOT      = pathlib.Path(__file__).resolve().parent.parent
DATA      = ROOT / "data" / "jokes.jsonl"
NSFW_DATA = ROOT / "data" / "jokes_nsfw.jsonl"
OUT_MSET  = ROOT / "data" / "measurement_set_ids.txt"
OUT_POOL  = ROOT / "data" / "pool_ids.txt"

SEED = 42  # fixed — do not change without bumping the split version


def _bucket(rating: float) -> str:
    if rating < 2.0:
        return "low"
    if rating < 3.0:
        return "mid"
    if rating < 4.0:
        return "high"
    return "top"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true", help="Write split files (default: dry run)")
    ap.add_argument("--size", type=int, default=100, help="Measurement set size (default: 100)")
    args = ap.parse_args()

    all_jokes  = [json.loads(l) for l in open(DATA, encoding="utf-8") if l.strip()]
    nsfw_ids   = {j["id"] for j in [json.loads(l) for l in open(NSFW_DATA, encoding="utf-8") if l.strip()]}

    sfw = [j for j in all_jokes if j["id"] not in nsfw_ids and j.get("rating") is not None]
    print(f"Total jokes: {len(all_jokes)}  |  NSFW excluded: {len(nsfw_ids)}  |  SFW with rating: {len(sfw)}")

    # Stratify by (bucket, is_generated)
    strata: dict[tuple, list] = {}
    for j in sfw:
        key = (_bucket(j["rating"]), bool(j.get("is_generated", False)))
        strata.setdefault(key, []).append(j)

    print(f"\nStrata distribution (seed={SEED}):")
    total_sfw = len(sfw)
    allocation: dict[tuple, int] = {}
    for key in sorted(strata):
        n = len(strata[key])
        proportion = n / total_sfw
        alloc = max(1, round(proportion * args.size))
        allocation[key] = alloc
        bucket, is_gen = key
        print(f"  {bucket:4s} / {'generated' if is_gen else 'found    '}  "
              f"n={n:4d}  ({proportion:5.1%})  → {alloc} to measurement set")

    # Adjust to hit the target size exactly
    total_alloc = sum(allocation.values())
    diff = args.size - total_alloc
    if diff != 0:
        # Add/remove from the largest stratum
        largest = max(allocation, key=lambda k: allocation[k])
        allocation[largest] += diff
        print(f"\n  (adjusted '{largest[0]}/{'generated' if largest[1] else 'found'}' by {diff:+d} to reach target)")

    rng = random.Random(SEED)
    measurement_ids = []
    for key in sorted(strata):
        pool = strata[key]
        n = allocation[key]
        picks = rng.sample(pool, min(n, len(pool)))
        measurement_ids.extend(j["id"] for j in picks)

    mset = set(measurement_ids)
    pool_ids = [j["id"] for j in sfw if j["id"] not in mset]

    print(f"\nMeasurement set: {len(measurement_ids)} jokes")
    print(f"In-context pool: {len(pool_ids)} jokes")

    # Rating distribution sanity check
    mset_jokes = [j for j in sfw if j["id"] in mset]
    pool_jokes  = [j for j in sfw if j["id"] not in mset]
    mset_avg = sum(j["rating"] for j in mset_jokes) / len(mset_jokes)
    pool_avg = sum(j["rating"] for j in pool_jokes)  / len(pool_jokes)
    print(f"  Measurement set avg rating: {mset_avg:.2f}")
    print(f"  Pool avg rating:            {pool_avg:.2f}")
    mset_gen = sum(1 for j in mset_jokes if j.get("is_generated")) / len(mset_jokes)
    pool_gen = sum(1 for j in pool_jokes  if j.get("is_generated")) / len(pool_jokes)
    print(f"  Measurement set % generated: {mset_gen:.1%}")
    print(f"  Pool % generated:            {pool_gen:.1%}")

    if not args.write:
        print("\n(dry run — pass --write to save files)")
        return

    OUT_MSET.write_text("\n".join(measurement_ids) + "\n", encoding="utf-8")
    OUT_POOL.write_text("\n".join(pool_ids) + "\n", encoding="utf-8")
    print(f"\nWrote {OUT_MSET}")
    print(f"Wrote {OUT_POOL}")
    print(f"Seed: {SEED} — do not change without bumping the split version.")


if __name__ == "__main__":
    main()
