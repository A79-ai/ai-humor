#!/usr/bin/env python3
"""
Judge whether a candidate's reasoning demonstrates equivalent comprehension
of why a joke works (or fails) compared to the ground truth annotation.

This is a holistic judgment — not field-by-field matching. Different wording,
different structure, same level of understanding = PASS.

Scoring:
  2 — equivalent comprehension: candidate identifies the same mechanism at the same depth
  1 — partial: candidate gets the right area but misses something material
  0 — miss: candidate gets the mechanism wrong or shows no real insight

Usage:
    python reasoning_judge.py \\
        --data ../data/jokes.jsonl \\
        --candidates explain_sonnet46.jsonl \\
        --out reasoning_results.jsonl

    python reasoning_judge.py --id j042 \\
        --data ../data/jokes.jsonl --candidates explain_sonnet46.jsonl

    python reasoning_judge.py --data ../data/jokes.jsonl \\
        --candidates explain_sonnet46.jsonl --breakdown
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import pathlib
import random
import sys
import time
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed

import anthropic

JUDGE_DIR  = pathlib.Path(__file__).parent
CACHE_DIR  = JUDGE_DIR / "reasoning_judge_cache"
BOOTSTRAP_N    = 2_000
BOOTSTRAP_SEED = 0

_MODEL = "claude-sonnet-5-6"

_SYSTEM = """\
You evaluate whether a candidate's reasoning about a joke shows equivalent comprehension to a reference explanation.

You are not checking whether the candidate used the same words or the same structural format.
You are checking whether the candidate understood WHY the joke works (or fails) at the same depth.

Scoring:
  2 — equivalent: candidate identifies the same mechanism, same depth of insight.
      Different wording is fine. Missing a craft observation is fine.
      The core understanding of what makes this joke land (or not) is the same.

  1 — partial: candidate gets the right general area but misses something material.
      E.g. identifies the right pivot word but misreads what the first frame was.
      Or correctly identifies the joke fails but for the wrong reason.
      Or understands the mechanism but misses a key element that determines quality.

  0 — miss: candidate gets the mechanism wrong, identifies the wrong pivot, constructs
      a different first frame, or offers only surface description ("it's a pun") with no
      real insight into why it works.

The reference annotation may be split into fields (belief/pivot/verdict/craft) —
treat them together as a single holistic explanation, not as separate criteria.
The candidate may present their reasoning in any format.

Respond with ONLY a JSON object:
{"score": 0/1/2, "reason": "one short phrase explaining your judgment"}

reason ≤ 10 words. Examples: "same mechanism", "right pivot wrong first frame",
"surface only", "misidentifies setup belief", "equivalent at sufficient depth"
"""


def _fmt_annotation(d: dict) -> str:
    parts = []
    for k in ("belief", "pivot", "verdict", "craft"):
        v = (d.get(k) or "").strip()
        if v:
            parts.append(f"{k}: {v}")
    return "\n".join(parts) if parts else "(empty)"


def _fmt_candidate(c: dict) -> str:
    """Accept any format — structured fields or free text."""
    if any(c.get(k, "").strip() for k in ("belief", "pivot", "verdict")):
        return _fmt_annotation(c)
    # Free-text reasoning field
    for field in ("reasoning", "explanation", "text"):
        if c.get(field, "").strip():
            return c[field].strip()
    return "(empty)"


def _user_msg(joke_text: str, truth: dict, candidate: dict) -> str:
    return (
        f"Joke:\n{joke_text}\n\n"
        f"Reference explanation:\n{_fmt_annotation(truth)}\n\n"
        f"Candidate reasoning:\n{_fmt_candidate(candidate)}"
    )


def _cache_path(msg: str) -> pathlib.Path:
    key = hashlib.sha256(f"{_MODEL}\x00{_SYSTEM}\x00{msg}".encode()).hexdigest()[:16]
    return CACHE_DIR / f"{key}.json"


def _load_cache(msg: str) -> dict | None:
    p = _cache_path(msg)
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            pass
    return None


def _save_cache(msg: str, result: dict) -> None:
    CACHE_DIR.mkdir(exist_ok=True)
    _cache_path(msg).write_text(
        json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8"
    )


def judge_one(
    client: anthropic.Anthropic,
    joke_id: str,
    joke_text: str,
    truth: dict,
    candidate: dict,
) -> dict:
    msg = _user_msg(joke_text, truth, candidate)
    cached = _load_cache(msg)
    if cached:
        return {**cached, "_cached": True}

    resp = client.messages.create(
        model=_MODEL,
        max_tokens=120,
        system=[{"type": "text", "text": _SYSTEM, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": msg}],
        timeout=30,
    )
    text_block = next((b for b in resp.content if hasattr(b, "text")), None)
    if text_block is None:
        return {"id": joke_id, "_parse_error": "no text block"}
    raw = text_block.text.strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1].lstrip("json").strip()
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return {"id": joke_id, "_parse_error": raw}

    score = int(parsed.get("score", 0))
    if score not in (0, 1, 2):
        score = 0

    result = {
        "id":     joke_id,
        "score":  score,
        "reason": parsed.get("reason", ""),
        "usage": {
            "input_tokens":                resp.usage.input_tokens,
            "output_tokens":               resp.usage.output_tokens,
            "cache_read_input_tokens":     getattr(resp.usage, "cache_read_input_tokens", 0),
            "cache_creation_input_tokens": getattr(resp.usage, "cache_creation_input_tokens", 0),
        },
    }
    _save_cache(msg, result)
    return result


# ---------------------------------------------------------------------------
# Bootstrap CI on mean score and % full-comprehension
# ---------------------------------------------------------------------------

def _bootstrap_ci(
    values: list[float],
    n: int = BOOTSTRAP_N,
    seed: int = BOOTSTRAP_SEED,
    alpha: float = 0.05,
) -> tuple[float, float]:
    rng = random.Random(seed)
    k = len(values)
    if k < 2:
        return float("nan"), float("nan")
    samples = sorted(sum(rng.choices(values, k=k)) / k for _ in range(n))
    return samples[int(n * alpha / 2)], samples[int(n * (1 - alpha / 2))]


def _print_stats(label: str, rows: list[dict], ci: bool) -> None:
    if not rows:
        print(f"  {label}: no data")
        return
    n = len(rows)
    scores = [r["score"] for r in rows]
    mean   = sum(scores) / n
    full   = sum(1 for s in scores if s == 2) / n
    partial = sum(1 for s in scores if s == 1) / n
    miss   = sum(1 for s in scores if s == 0) / n
    dist   = f"full={full:.0%}  partial={partial:.0%}  miss={miss:.0%}"

    if ci:
        mean_ci = _bootstrap_ci([float(s) / 2 for s in scores])  # normalised to [0,1]
        full_ci = _bootstrap_ci([1.0 if s == 2 else 0.0 for s in scores])
        print(f"  {label} (n={n})")
        print(f"    mean score : {mean:.3f}/2.0  CI [{mean_ci[0]*2:.3f}, {mean_ci[1]*2:.3f}]")
        print(f"    full (=2)  : {full:.3f}      CI [{full_ci[0]:.3f}, {full_ci[1]:.3f}]")
        print(f"    dist       : {dist}")
    else:
        print(f"  {label} (n={n}): mean={mean:.3f}/2.0  {dist}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    ap = argparse.ArgumentParser(description="Holistic reasoning comprehension judge.")
    ap.add_argument("--data",       type=pathlib.Path, required=True)
    ap.add_argument("--candidates", type=pathlib.Path, required=True,
                    help="JSONL from explain.py or any file with {id, ...reasoning...}")
    ap.add_argument("--out",        type=pathlib.Path, default=None)
    ap.add_argument("--id",         type=str, default=None)
    ap.add_argument("--breakdown",  action="store_true")
    ap.add_argument("--no-ci",      action="store_true")
    ap.add_argument("--workers",    type=int, default=6)
    ap.add_argument("--dry-run",    action="store_true")
    args = ap.parse_args()

    # Load ground truth
    truth_map: dict[str, dict] = {}
    for line in args.data.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        j = json.loads(line)
        d = j.get("reasoning_draft") or {}
        if any(d.get(k, "").strip() for k in ("belief", "pivot", "verdict")):
            truth_map[j["id"]] = {"joke": j, "annotation": d}

    # Load candidates
    cand_map: dict[str, dict] = {}
    for line in args.candidates.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        c = json.loads(line)
        cand_map[c["id"]] = c

    eval_ids = set(truth_map) & set(cand_map)
    if args.id:
        if args.id not in eval_ids:
            print(f"ID {args.id!r} not in both ground truth and candidates.", file=sys.stderr)
            sys.exit(1)
        eval_ids = {args.id}

    n = len(eval_ids)
    # ~150 input (cached after first) + 40 output tokens per joke
    est = n * (40 * 15) / 1_000_000
    print(f"Reasoning judge | jokes={n} | model={_MODEL} | est cost~${est:.2f} (input cached)")

    if args.dry_run:
        print("(dry run)")
        return

    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

    results: list[dict] = []
    total_in = total_out = total_cr = cache_hits = errors = 0
    _lock = threading.Lock()
    counter = 0

    targets = [
        (jid, truth_map[jid]["joke"]["text"], truth_map[jid]["annotation"], cand_map[jid])
        for jid in sorted(eval_ids)
    ]

    _LABEL = {2: "✓✓", 1: "~~ ", 0: "✗✗ "}

    def handle(item: tuple) -> None:
        nonlocal total_in, total_out, total_cr, cache_hits, errors, counter
        jid, text, truth, cand = item
        try:
            r = judge_one(client, jid, text, truth, cand)
            with _lock:
                counter += 1
                if "_parse_error" in r:
                    errors += 1
                    print(f"[{counter:4}/{n}] {jid}  PARSE ERROR")
                    return
                results.append(r)
                lbl = _LABEL.get(r["score"], "?")
                cached_tag = " (cached)" if r.get("_cached") else ""
                print(f"[{counter:4}/{n}] {jid}  {lbl} {r['score']}/2  {r['reason']}{cached_tag}")
                if r.get("_cached"):
                    cache_hits += 1
                else:
                    u = r.get("usage", {})
                    total_in  += u.get("input_tokens", 0)
                    total_out += u.get("output_tokens", 0)
                    total_cr  += u.get("cache_read_input_tokens", 0)
        except Exception as e:
            with _lock:
                errors += 1
                counter += 1
                print(f"[{counter:4}/{n}] {jid}  ERROR: {e}", file=sys.stderr)

    if args.workers <= 1:
        for item in targets:
            handle(item)
            time.sleep(0.1)
    else:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futs = {pool.submit(lambda i=item: judge_one(client, *i), item): item for item in targets}
            for fut in as_completed(futs):
                item = futs[fut]
                jid = item[0]
                try:
                    r = fut.result()
                    r_with_id = {"id": jid, **r} if "id" not in r else r
                    with _lock:
                        counter += 1
                        if "_parse_error" in r_with_id:
                            errors += 1
                            print(f"[{counter:4}/{n}] {jid}  PARSE ERROR")
                            return
                        results.append(r_with_id)
                        lbl = _LABEL.get(r_with_id["score"], "?")
                        cached_tag = " (cached)" if r_with_id.get("_cached") else ""
                        print(f"[{counter:4}/{n}] {jid}  {lbl} {r_with_id['score']}/2  {r_with_id['reason']}{cached_tag}")
                        if r_with_id.get("_cached"):
                            cache_hits += 1
                        else:
                            u = r_with_id.get("usage", {})
                            total_in  += u.get("input_tokens", 0)
                            total_out += u.get("output_tokens", 0)
                            total_cr  += u.get("cache_read_input_tokens", 0)
                except Exception as e:
                    with _lock:
                        errors += 1
                        counter += 1
                        print(f"[{counter:4}/{n}] {jid}  ERROR: {e}", file=sys.stderr)

    if args.out and results:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as f:
            for r in results:
                out = {k: v for k, v in r.items() if k not in ("usage", "_cached")}
                f.write(json.dumps(out, ensure_ascii=False) + "\n")
        print(f"\nResults → {args.out}")

    do_ci = not args.no_ci
    print(f"\n--- Reasoning comprehension (n={len(results)}, errors={errors}) ---")
    _print_stats("ALL", results, do_ci)

    if args.breakdown and results:
        joke_meta = {jid: truth_map[jid]["joke"] for jid in truth_map}
        for gen_flag in (False, True):
            label = "generated" if gen_flag else "found"
            subset = [r for r in results
                      if bool(joke_meta.get(r["id"], {}).get("is_generated", False)) == gen_flag]
            print()
            _print_stats(label, subset, do_ci)

    cost = (total_in * 3 + total_out * 15 + total_cr * 0.3) / 1_000_000
    print(f"\nActual cost: ${cost:.3f}")


if __name__ == "__main__":
    main()
