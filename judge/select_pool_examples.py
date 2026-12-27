#!/usr/bin/env python3
"""
Select k-shot examples from the pool for a given target joke using TF-IDF cosine similarity.

Writes selections to a JSON cache (pool_selections.json) keyed by joke ID, so the
same examples are used across all models and runs.

Usage:
    # Pre-compute selections for all measurement set jokes
    python select_pool_examples.py \\
        --data ../data/jokes.jsonl \\
        --pool-ids ../data/pool_ids.txt \\
        --measurement-set ../data/measurement_set_ids.txt \\
        --k 10 --write

    # Look up selections for a single joke
    python select_pool_examples.py --query j042

    # Show the formatted few-shot block for a joke (for prompt debugging)
    python select_pool_examples.py --query j042 --show-prompt
"""
from __future__ import annotations

import argparse
import json
import math
import pathlib
import re
import sys

JUDGE_DIR = pathlib.Path(__file__).parent
DATA_DIR  = JUDGE_DIR.parent / "data"
CACHE     = JUDGE_DIR / "pool_selections.json"

SEED = 42
DEFAULT_K = 10


# ---------------------------------------------------------------------------
# Minimal TF-IDF (no sklearn dependency)
# ---------------------------------------------------------------------------

def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z']+", text.lower())


def _tf(tokens: list[str]) -> dict[str, float]:
    n = len(tokens)
    counts: dict[str, int] = {}
    for t in tokens:
        counts[t] = counts.get(t, 0) + 1
    return {t: c / n for t, c in counts.items()} if n else {}


def _build_idf(docs: list[list[str]]) -> dict[str, float]:
    n = len(docs)
    df: dict[str, int] = {}
    for doc in docs:
        for t in set(doc):
            df[t] = df.get(t, 0) + 1
    return {t: math.log((n + 1) / (c + 1)) + 1.0 for t, c in df.items()}


def _tfidf_vec(tokens: list[str], idf: dict[str, float]) -> dict[str, float]:
    tf = _tf(tokens)
    return {t: v * idf.get(t, 1.0) for t, v in tf.items()}


def _cosine(a: dict[str, float], b: dict[str, float]) -> float:
    dot = sum(a.get(t, 0.0) * v for t, v in b.items())
    na  = math.sqrt(sum(v * v for v in a.values()))
    nb  = math.sqrt(sum(v * v for v in b.values()))
    return dot / (na * nb) if na and nb else 0.0


# ---------------------------------------------------------------------------
# Format few-shot block (pool jokes shown WITH annotations for context)
# ---------------------------------------------------------------------------

def _format_example(j: dict) -> str:
    d = j.get("reasoning_draft") or {}
    lines = [
        f"Joke ({j['id']}, rating={j.get('rating', '?')}, "
        f"{'generated' if j.get('is_generated') else 'found'}):",
        f"> {j['text']}",
    ]
    for field in ("belief", "pivot", "verdict", "craft"):
        v = (d.get(field) or "").strip()
        if v:
            lines.append(f"{field}: {v}")
    lines.append(f"score: {j['rating']}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    ap = argparse.ArgumentParser(description="Select k-shot pool examples by TF-IDF similarity.")
    ap.add_argument("--data",            type=pathlib.Path, default=DATA_DIR / "jokes.jsonl")
    ap.add_argument("--pool-ids",        type=pathlib.Path, default=DATA_DIR / "pool_ids.txt")
    ap.add_argument("--measurement-set", type=pathlib.Path, default=DATA_DIR / "measurement_set_ids.txt")
    ap.add_argument("--k",               type=int, default=DEFAULT_K)
    ap.add_argument("--write",           action="store_true",
                    help="Write selections to pool_selections.json")
    ap.add_argument("--query",           type=str, default=None,
                    help="Look up cached selections for one joke ID")
    ap.add_argument("--show-prompt",     action="store_true",
                    help="With --query: print the formatted few-shot block")
    args = ap.parse_args()

    # Handle --query mode (read-only, no need to load everything)
    if args.query:
        if not CACHE.exists():
            print(f"No cache at {CACHE}. Run with --write first.", file=sys.stderr)
            sys.exit(1)
        selections = json.loads(CACHE.read_text(encoding="utf-8"))
        entry = selections.get(args.query)
        if entry is None:
            print(f"Joke {args.query!r} not found in cache.", file=sys.stderr)
            sys.exit(1)
        ids = entry["example_ids"]
        print(f"Pool examples for {args.query} (k={len(ids)}):")
        for i, eid in enumerate(ids, 1):
            print(f"  {i:2d}. {eid}")
        if args.show_prompt and "examples" in entry:
            print("\n--- FEW-SHOT BLOCK ---")
            print("\n\n---\n".join(entry["examples"]))
        return

    # Load data
    all_jokes = [json.loads(l) for l in args.data.read_text(encoding="utf-8").splitlines() if l.strip()]
    joke_map  = {j["id"]: j for j in all_jokes}

    if not args.pool_ids.exists():
        print(f"Pool IDs file not found: {args.pool_ids}", file=sys.stderr)
        print("Run jokes/scripts/make_split.py --write first.", file=sys.stderr)
        sys.exit(1)
    if not args.measurement_set.exists():
        print(f"Measurement set file not found: {args.measurement_set}", file=sys.stderr)
        sys.exit(1)

    pool_ids  = set(args.pool_ids.read_text(encoding="utf-8").split())
    mset_ids  = set(args.measurement_set.read_text(encoding="utf-8").split())

    pool_jokes = [j for j in all_jokes if j["id"] in pool_ids and j.get("rating") is not None]
    mset_jokes = [j for j in all_jokes if j["id"] in mset_ids]

    print(f"Pool size: {len(pool_jokes)}  |  Measurement set: {len(mset_jokes)}  |  k={args.k}")

    # Build TF-IDF
    all_docs   = [_tokenize(j["text"]) for j in pool_jokes]
    idf        = _build_idf(all_docs)
    pool_vecs  = [_tfidf_vec(doc, idf) for doc in all_docs]

    # Select for each measurement joke
    selections: dict[str, dict] = {}
    for target in mset_jokes:
        t_tokens = _tokenize(target["text"])
        t_vec    = _tfidf_vec(t_tokens, idf)
        sims     = [(i, _cosine(t_vec, pv)) for i, pv in enumerate(pool_vecs)]
        sims.sort(key=lambda x: x[1], reverse=True)
        top_k = [pool_jokes[i] for i, _ in sims[:args.k]]
        selections[target["id"]] = {
            "example_ids": [j["id"] for j in top_k],
            "examples":    [_format_example(j) for j in top_k],
        }

    print(f"Computed selections for {len(selections)} measurement jokes.")

    if not args.write:
        # Show a sample
        sample_id = next(iter(selections))
        sample = selections[sample_id]
        print(f"\nSample (target={sample_id}): {sample['example_ids']}")
        print("(pass --write to save pool_selections.json)")
        return

    CACHE.write_text(json.dumps(selections, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {CACHE}")


if __name__ == "__main__":
    main()
