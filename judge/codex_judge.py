#!/usr/bin/env python3
"""
Run the rating task using OpenAI models via the codex CLI.

Usage:
    python codex_judge.py \\
        --data ../data/jokes.jsonl \\
        --measurement-set ../data/measurement_set_ids.txt \\
        --model gpt-6.3-astra \\
        --out scores_gpt_astra.jsonl
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

JUDGE_DIR  = pathlib.Path(__file__).parent
DATA_DIR   = JUDGE_DIR.parent / "data"
CACHE_DIR  = JUDGE_DIR / "codex_judge_cache"

# Load the rubric and k-shot examples from the existing judge.py artifacts
def _load_rubric() -> str:
    rubric_path = JUDGE_DIR / "rubric_merged.md"
    if rubric_path.exists():
        return rubric_path.read_text(encoding="utf-8")
    return ""

def _load_kshot() -> str:
    kshot_path = JUDGE_DIR / "kshot_examples_calibrated.md"
    if kshot_path.exists():
        return kshot_path.read_text(encoding="utf-8")
    return ""

_SYSTEM_TEMPLATE = """\
{rubric}

{kshot}

---
You are a humor rater. Score the joke on a scale from 1.0 to 5.0 in increments of 0.33.
Respond ONLY with a JSON object: {{"score": <number>, "reasoning": "<one sentence>"}}
"""

def _build_prompt(j: dict, system: str) -> str:
    text = j.get("text", "")
    rdraft = j.get("reasoning_draft") or {}
    annotation = ""
    for field in ("belief", "pivot", "verdict", "craft"):
        v = (rdraft.get(field) or "").strip()
        if v:
            annotation += f"{field}: {v}\n"

    user = f"Joke:\n{text}"
    if annotation:
        user += f"\n\nAnnotation:\n{annotation.strip()}"

    return f"{system}\n\n---\n\n{user}\n\nRemember: reply with ONLY valid JSON."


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


def judge_one(j: dict, model: str, system: str) -> dict:
    prompt = _build_prompt(j, system)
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
        raise RuntimeError(f"JSON parse error: {raw[:100]}")

    score = float(parsed.get("score", 0))
    score = max(1.0, min(5.0, score))
    result = {
        "id":        j["id"],
        "score":     score,
        "reasoning": parsed.get("reasoning", ""),
    }
    _save_cache(model, prompt, result)
    return result


def main() -> None:
    ap = argparse.ArgumentParser(description="Score jokes via codex CLI (OpenAI models).")
    ap.add_argument("--data",            type=pathlib.Path, required=True)
    ap.add_argument("--out",             type=pathlib.Path, required=True)
    ap.add_argument("--measurement-set", type=pathlib.Path, default=None)
    ap.add_argument("--model",           type=str, default="gpt-6.2-sol")
    ap.add_argument("--limit",           type=int, default=None)
    ap.add_argument("--workers",         type=int, default=3)
    ap.add_argument("--dry-run",         action="store_true")
    args = ap.parse_args()

    rubric = _load_rubric()
    kshot  = _load_kshot()
    system = _SYSTEM_TEMPLATE.format(rubric=rubric, kshot=kshot)

    all_jokes = [json.loads(l) for l in args.data.read_text(encoding="utf-8").splitlines() if l.strip()]

    # Filter: exclude known NSFW jokes and jokes flagged for prompt
    nsfw_path = DATA_DIR / "jokes_nsfw.jsonl"
    nsfw_ids: set[str] = set()
    if nsfw_path.exists():
        for line in nsfw_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                nsfw_ids.add(json.loads(line)["id"])

    all_jokes = [j for j in all_jokes if j["id"] not in nsfw_ids
                 and not j.get("in_judge_prompt") and j.get("rating") is not None]

    if args.measurement_set:
        mset = set(args.measurement_set.read_text(encoding="utf-8").split())
        targets = [j for j in all_jokes if j["id"] in mset]
    else:
        targets = all_jokes

    if args.limit:
        targets = targets[:args.limit]

    n = len(targets)
    print(f"Rating task | model={args.model} | jokes={n}")

    if args.dry_run:
        print("(dry run)")
        return

    results: dict[str, dict] = {}
    cache_hits = errors = 0
    counter = 0
    _lock = threading.Lock()

    def handle(j: dict) -> None:
        nonlocal cache_hits, errors, counter
        try:
            r = judge_one(j, args.model, system)
            with _lock:
                counter += 1
                results[j["id"]] = r
                if r.get("_cached"):
                    cache_hits += 1
                    print(f"[{counter:4}/{n}] {j['id']}  (cached)")
                else:
                    print(f"[{counter:4}/{n}] {j['id']}  score={r['score']:.2f}")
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

    print(f"\nDone. {len(results)} scores → {args.out}")
    print(f"Cache hits: {cache_hits} | Errors: {errors}")


if __name__ == "__main__":
    main()
