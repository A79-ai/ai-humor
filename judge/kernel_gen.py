#!/usr/bin/env python3
"""
Kernel-based joke generation experiment.

Takes the pivot annotation from each funny joke (rating >= 3.0) as the kernel,
gives it to a model with full joke meta-knowledge, and asks it to generate a
novel joke that uses the same kernel but forbids the original structure.

Usage:
    python jokes/judge/kernel_gen.py \
        --data jokes/data/jokes.jsonl \
        --out jokes/judge/kernel_gen_sonnet.jsonl \
        --model claude-sonnet-5-5 \
        --min-rating 3.0 \
        --limit 30

    python jokes/judge/kernel_gen.py \
        --data jokes/data/jokes.jsonl \
        --out jokes/judge/kernel_gen_opus.jsonl \
        --model claude-opus-5-5 \
        --min-rating 4.0
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import anthropic

JUDGE_DIR = pathlib.Path(__file__).parent
CACHE_DIR = JUDGE_DIR / "kernel_gen_cache"

_SYSTEM = """\
You are a joke writer with a precise understanding of how jokes work mechanically.

A joke has three parts:
  SETUP   — installs a specific, confident belief in the reader's mind
  KERNEL  — a word, phrase, or situation that works in two incompatible ways
  PAYOFF  — exploits the kernel's second meaning to overturn the belief

Rules for a working joke:
1. The setup must plant exactly ONE belief, stated or felt as fact — not a puzzle, not a question.
2. The belief must be confident enough to be worth overturning, innocent enough that the reader isn't suspicious.
3. The kernel must carry both readings simultaneously. Neither reading can feel forced.
4. The payoff must follow logically from the setup — a punchline that could have been anything falls flat.
5. The reader must close the gap themselves. Don't narrate the resolution or explain the pivot.
6. Economy. Every word in the setup must earn its place. Padding kills timing.

Common failures to avoid:
- Setup poses a puzzle instead of installing a belief
- Reader already suspects the double meaning before the payoff
- Punchline could work with any setup (coincidental convergence)
- Characters know things they shouldn't, or don't know things they must
- Narrating the resolution instead of letting the reader close the gap

You will be given a KERNEL — the pivot around which a joke is built — and asked to write a \
novel joke using it. You must use that exact kernel. The setup and payoff must be entirely \
your own invention.
"""

_USER_TEMPLATE = """\
KERNEL: {kernel_phrase}

This kernel works because: {kernel_explanation}

Write one original joke that uses this kernel as its pivot. Requirements:
- The setup must install a belief that the kernel's first reading supports
- The payoff must reveal the kernel's second reading and overturn that belief
- Do NOT use this setup or scenario: {original_setup_hint}
- Do not explain the joke. The reader closes the gap.

Reply with JSON only:
{{"joke": "<the full joke, setup and payoff>", "belief": "<what the setup installs>", "how_kernel_used": "<which two readings and how>"}}
"""


import re as _re

def _extract_kernel(j: dict) -> dict | None:
    rd = j.get("reasoning_draft") or {}
    pivot = (rd.get("pivot") or "").strip()
    belief = (rd.get("belief") or "").strip()
    if not pivot or not belief:
        return None

    # Only use jokes with a quoted kernel phrase at the start of the pivot.
    # These are the lexical pivots — a word or phrase that carries two readings.
    # Situation-based pivots (no leading quote) can't be reused in a novel joke.
    quoted = _re.match(r"""^['‘’“"](.*?)['’”‘"]""", pivot)
    if not quoted:
        return None
    kernel_phrase = quoted.group(1).strip()
    # Reject if the phrase was truncated (quote not closed within reasonable length)
    if not kernel_phrase or len(kernel_phrase.split()) > 7 or kernel_phrase.endswith(("wasn", "couldn", "didn")):
        return None

    return {
        "joke_id": j["id"],
        "rating": j.get("rating"),
        "original_text": j.get("text", ""),
        "kernel_phrase": kernel_phrase,
        "kernel_explanation": pivot,
        "original_belief": belief,
    }


def _original_setup_hint(original_text: str) -> str:
    # Give the model just enough to know what to avoid — first sentence or first 80 chars
    sentences = original_text.split(".")
    first = sentences[0].strip()
    return first[:100] if first else original_text[:100]


def _cache_path(model: str, prompt: str) -> pathlib.Path:
    key = hashlib.sha256(f"{model}\x00{prompt}".encode()).hexdigest()[:16]
    return CACHE_DIR / f"{key}.json"


def generate_one(client: anthropic.Anthropic, model: str, kernel: dict) -> dict:
    user_msg = _USER_TEMPLATE.format(
        kernel_phrase=kernel["kernel_phrase"],
        kernel_explanation=kernel["kernel_explanation"],
        original_setup_hint=_original_setup_hint(kernel["original_text"]),
    )

    cp = _cache_path(model, user_msg)
    if cp.exists():
        cached = json.loads(cp.read_text(encoding="utf-8"))
        return {**cached, "_cached": True}

    resp = client.messages.create(
        model=model,
        max_tokens=2000,
        thinking={"type": "adaptive"},
        system=_SYSTEM,
        messages=[{"role": "user", "content": user_msg}],
        timeout=90,
    )
    raw = next((b.text for b in resp.content if type(b).__name__ == "TextBlock"), "").strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1].lstrip("json").strip()

    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        parsed = {"_parse_error": raw[:200]}

    result = {
        "joke_id": kernel["joke_id"],
        "original_rating": kernel["rating"],
        "kernel_phrase": kernel["kernel_phrase"],
        "kernel_explanation": kernel["kernel_explanation"],
        "original_text": kernel["original_text"],
        "generated_joke": parsed.get("joke", ""),
        "generated_belief": parsed.get("belief", ""),
        "how_kernel_used": parsed.get("how_kernel_used", ""),
        "model": model,
        "usage": {
            "input_tokens": resp.usage.input_tokens,
            "output_tokens": resp.usage.output_tokens,
        },
    }
    if "_parse_error" not in parsed:
        CACHE_DIR.mkdir(exist_ok=True)
        cp.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    return result


def main() -> None:
    ap = argparse.ArgumentParser(description="Generate novel jokes from annotated kernels.")
    ap.add_argument("--data", type=pathlib.Path, default=JUDGE_DIR.parent / "data" / "jokes.jsonl")
    ap.add_argument("--out", type=pathlib.Path, required=True)
    ap.add_argument("--model", default="claude-sonnet-5-6")
    ap.add_argument("--min-rating", type=float, default=3.0)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    jokes = [json.loads(l) for l in args.data.read_text(encoding="utf-8").splitlines() if l.strip()]
    funny = [j for j in jokes if (j.get("rating") or 0) >= args.min_rating]

    kernels = [k for j in funny if (k := _extract_kernel(j)) is not None]

    # Deterministic order
    import random
    rng = random.Random(args.seed)
    rng.shuffle(kernels)

    if args.limit:
        kernels = kernels[:args.limit]

    n = len(kernels)
    # Rough cost: ~600 input + 200 output tokens per call at Sonnet pricing
    est_cost = n * (600 * 3 + 200 * 15) / 1_000_000
    print(f"Kernel generation | model={args.model} | jokes={n} | est cost=${est_cost:.2f}")

    if args.dry_run:
        for k in kernels[:3]:
            print(f"  [{k['joke_id']} r={k['rating']}] kernel: {k['kernel_phrase']!r}")
            print(f"    avoid: {_original_setup_hint(k['original_text'])!r}")
        print("(dry run)")
        return

    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

    results = []
    cache_hits = errors = 0
    counter = 0
    _lock = threading.Lock()

    def handle(kernel: dict) -> None:
        nonlocal cache_hits, errors, counter
        try:
            r = generate_one(client, args.model, kernel)
            with _lock:
                counter += 1
                results.append(r)
                joke_preview = (r.get("generated_joke") or "")[:60]
                if r.get("_cached"):
                    cache_hits += 1
                    print(f"[{counter:4}/{n}] {kernel['joke_id']}  (cached)")
                else:
                    print(f"[{counter:4}/{n}] {kernel['joke_id']}  → {joke_preview!r}")
        except Exception as e:
            with _lock:
                errors += 1
                counter += 1
                print(f"[{counter:4}/{n}] {kernel['joke_id']}  ERROR: {e}", file=sys.stderr)

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futs = {pool.submit(handle, k): k for k in kernels}
        for fut in as_completed(futs):
            try:
                fut.result()
            except Exception as e:
                print(f"Worker error: {e}", file=sys.stderr)

    # Sort back to shuffled order
    id_order = {k["joke_id"]: i for i, k in enumerate(kernels)}
    results.sort(key=lambda r: id_order.get(r["joke_id"], 999))

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        for r in results:
            out = {k: v for k, v in r.items() if k not in ("usage", "_cached")}
            f.write(json.dumps(out, ensure_ascii=False) + "\n")

    total_in = sum(r.get("usage", {}).get("input_tokens", 0) for r in results if not r.get("_cached"))
    total_out = sum(r.get("usage", {}).get("output_tokens", 0) for r in results if not r.get("_cached"))
    cost = (total_in * 3 + total_out * 15) / 1_000_000
    print(f"\nDone. {len(results)} generated → {args.out}")
    print(f"Cache hits: {cache_hits} | Errors: {errors} | API cost: ${cost:.2f}")


if __name__ == "__main__":
    main()
