#!/usr/bin/env python3
"""
Run the "explain" task using OpenAI models via the codex CLI.

Usage:
    python codex_explain.py \\
        --data ../data/jokes.jsonl \\
        --measurement-set ../data/measurement_set_ids.txt \\
        --pool-examples pool_selections.json \\
        --model gpt-6.3-astra \\
        --out explain_gpt_astra.jsonl

    python codex_explain.py --dry-run --model gpt-6.2-sol ...
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

JUDGE_DIR = pathlib.Path(__file__).parent
CACHE_DIR  = JUDGE_DIR / "codex_explain_cache"

_SYSTEM_BASE = """\
You analyze jokes to identify their mechanical structure. You are not grading them — only describing how they work.

For each joke, identify:
- belief: what the setup installs as the reader's confident expectation
- pivot: the word, phrase, or reveal that overturns that expectation
- verdict: why the flip works (or doesn't) — the mechanical reason it lands or falls flat
- craft: one structural or delivery observation (pacing, compression, wordplay, callback, etc.)

Respond with ONLY a JSON object on one line:
{"belief": "...", "pivot": "...", "verdict": "...", "craft": ""}
"""

_EXAMPLE_SEP = "\n---\n"


def _build_prompt(j: dict, pool_examples: list[str] | None) -> str:
    system = _SYSTEM_BASE
    if pool_examples:
        cleaned = []
        for ex in pool_examples:
            lines = [l for l in ex.splitlines() if not l.strip().startswith("score:")]
            cleaned.append("\n".join(lines))
        shots = _EXAMPLE_SEP.join(cleaned)
        system = system + f"\n---\nExamples:\n\n{shots}\n---\n"

    user = f"Joke ({j['id']}):\n{j['text']}"
    return f"{system}\n\n---\n\n{user}\n\nRemember: reply with ONLY valid JSON on one line."


def _cache_path(model: str, prompt: str) -> pathlib.Path:
    key = hashlib.sha256(f"{model}\x00{prompt}".encode()).hexdigest()[:16]
    return CACHE_DIR / f"{key}.json"


def _load_cache(model: str, prompt: str) -> dict | None:
    p = _cache_path(model, prompt)
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            pass
    return None


def _save_cache(model: str, prompt: str, result: dict) -> None:
    CACHE_DIR.mkdir(exist_ok=True)
    _cache_path(model, prompt).write_text(
        json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8"
    )


def explain_one(j: dict, model: str, pool_examples: list[str] | None) -> dict:
    prompt = _build_prompt(j, pool_examples)
    cached = _load_cache(model, prompt)
    if cached:
        return {**cached, "_cached": True}

    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as tf:
        out_path = tf.name

    try:
        r = subprocess.run(
            ["codex", "exec", "--model", model, "--output-last-message", out_path, prompt],
            capture_output=True, text=True, timeout=120,
        )
        if r.returncode != 0:
            raise RuntimeError(f"codex exec failed: {r.stderr[:200]}")

        raw = pathlib.Path(out_path).read_text(encoding="utf-8").strip()
    finally:
        pathlib.Path(out_path).unlink(missing_ok=True)

    if raw.startswith("```"):
        raw = raw.split("```")[1].lstrip("json").strip()
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        parsed = {"_parse_error": raw}

    result = {
        "id":      j["id"],
        "belief":  parsed.get("belief", ""),
        "pivot":   parsed.get("pivot", ""),
        "verdict": parsed.get("verdict", ""),
        "craft":   parsed.get("craft", ""),
    }
    if "_parse_error" not in parsed:
        _save_cache(model, prompt, result)
    return result


def main() -> None:
    ap = argparse.ArgumentParser(description="Explain jokes via codex CLI (OpenAI models).")
    ap.add_argument("--data",            type=pathlib.Path, required=True)
    ap.add_argument("--out",             type=pathlib.Path, required=True)
    ap.add_argument("--measurement-set", type=pathlib.Path, default=None)
    ap.add_argument("--pool-examples",   type=pathlib.Path, default=None)
    ap.add_argument("--model",           type=str, default="gpt-6.2-sol")
    ap.add_argument("--limit",           type=int, default=None)
    ap.add_argument("--workers",         type=int, default=3)
    ap.add_argument("--dry-run",         action="store_true")
    args = ap.parse_args()

    all_jokes = [json.loads(l) for l in args.data.read_text(encoding="utf-8").splitlines() if l.strip()]

    if args.measurement_set:
        mset = set(args.measurement_set.read_text(encoding="utf-8").split())
        targets = [j for j in all_jokes if j["id"] in mset]
    else:
        targets = all_jokes

    if args.limit:
        targets = targets[:args.limit]

    pool_sel: dict[str, list[str]] = {}
    if args.pool_examples and args.pool_examples.exists():
        raw_sel = json.loads(args.pool_examples.read_text(encoding="utf-8"))
        pool_sel = {jid: entry["examples"] for jid, entry in raw_sel.items()}

    n = len(targets)
    kshot_note = f" (k={len(next(iter(pool_sel.values())))} pool examples)" if pool_sel else " (zero-shot)"
    print(f"Explain task | model={args.model} | jokes={n}{kshot_note}")

    if args.dry_run:
        print("(dry run)")
        return

    results: dict[str, dict] = {}
    cache_hits = errors = 0
    counter = 0
    _lock = threading.Lock()

    def handle(j: dict) -> None:
        nonlocal cache_hits, errors, counter
        examples = pool_sel.get(j["id"])
        try:
            r = explain_one(j, args.model, examples)
            with _lock:
                counter += 1
                results[j["id"]] = r
                if r.get("_cached"):
                    cache_hits += 1
                    print(f"[{counter:4}/{n}] {j['id']}  (cached)")
                else:
                    print(f"[{counter:4}/{n}] {j['id']}  belief={r['belief'][:50]!r}")
        except Exception as e:
            with _lock:
                errors += 1
                counter += 1
                print(f"[{counter:4}/{n}] {j['id']}  ERROR: {e}", file=sys.stderr)

    if args.workers <= 1:
        for j in targets:
            handle(j)
            time.sleep(0.5)
    else:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futs = {pool.submit(handle, j): j for j in targets}
            for fut in as_completed(futs):
                try:
                    fut.result()
                except Exception as e:
                    print(f"Worker error: {e}", file=sys.stderr)

    id_order = [j["id"] for j in targets]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        for jid in id_order:
            if jid in results:
                out = {k: v for k, v in results[jid].items() if k != "_cached"}
                f.write(json.dumps(out, ensure_ascii=False) + "\n")

    print(f"\nDone. {len(results)} explanations → {args.out}")
    print(f"Cache hits: {cache_hits} | Errors: {errors}")


if __name__ == "__main__":
    main()
