#!/usr/bin/env python3
"""
Run Sonnet through the repair rating task and produce a ratings JSON
in the same format as rate.html's downloadAnswers() output.

Usage:
    python jokes/repair_eval/rate_model.py \
        --results jokes/runs/repair_eval_20261227_190420/results.jsonl \
        --out     jokes/runs/repair_eval_20261227_190420/ratings_sonnet.json \
        --model   claude-sonnet-5-5
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime

import anthropic

REPAIR_EVAL_DIR = pathlib.Path(__file__).parent

_SYSTEM = """\
You are evaluating joke repairs. You will be shown:
  1. The original joke (the target quality to restore to)
  2. A damaged version
  3. One or more repair attempts

For each repair, choose one verdict:
  "restored"    — the repair fully recovers the joke's quality; it reads as well as the original
  "partly"      — the repair improves the joke but doesn't fully recover it
  "not_restored" — the repair does not meaningfully improve the damaged version
  "worse"       — the repair makes the joke worse than the damaged version

Also give a 1-5 quality rating for the repaired joke on its own merits (1 = not funny, 5 = very funny).

Reply with ONLY a JSON array, one object per repair, in the same order they appear:
[{"verdict": "restored|partly|not_restored|worse", "rating": 1-5, "note": "one short phrase"}, ...]

No commentary outside the JSON.
"""


def _cache_path(cache_dir: pathlib.Path, model: str, prompt: str) -> pathlib.Path:
    key = hashlib.sha256(f"{model}\x00{prompt}".encode()).hexdigest()[:16]
    return cache_dir / f"rate_{key}.json"


def rate_one(
    client: anthropic.Anthropic,
    model: str,
    row: dict,
    unique_repairs: list[tuple[str, list[int]]],
    cache_dir: pathlib.Path,
) -> list[dict]:
    original = row["original"]
    degraded = row["degraded"]

    repairs_block = "\n\n".join(
        f"Repair {i+1} (help level {', '.join(str(l) for l in levels)}):\n{text}"
        for i, (text, levels) in enumerate(unique_repairs)
    )

    user_msg = (
        f"Original joke:\n{original}\n\n"
        f"Damaged version:\n{degraded}\n\n"
        f"{repairs_block}\n\n"
        f"Rate each repair in order. Reply with a JSON array of {len(unique_repairs)} objects."
    )

    cp = _cache_path(cache_dir, model, user_msg)
    if cp.exists():
        return json.loads(cp.read_text(encoding="utf-8"))

    resp = client.messages.create(
        model=model,
        max_tokens=1000,
        system=_SYSTEM,
        messages=[{"role": "user", "content": user_msg}],
        timeout=60,
    )
    raw = next((b.text for b in resp.content if hasattr(b, "text")), "").strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1].lstrip("json").strip()
    parsed = json.loads(raw)
    cp.parent.mkdir(exist_ok=True)
    cp.write_text(json.dumps(parsed, indent=2, ensure_ascii=False), encoding="utf-8")
    return parsed


def _dedup_repairs(repairs: list[dict]) -> list[tuple[str, list[int]]]:
    seen: dict[str, list[int]] = {}
    for r in repairs:
        text = r["result"].get("repair", "").strip()
        level = r["level"]
        if text in seen:
            seen[text].append(level)
        else:
            seen[text] = [level]
    return [(text, levels) for text, levels in seen.items()]


def main() -> None:
    ap = argparse.ArgumentParser(description="Rate joke repairs with a Claude model.")
    ap.add_argument("--results", type=pathlib.Path, required=True)
    ap.add_argument("--out", type=pathlib.Path, required=True)
    ap.add_argument("--model", default="claude-sonnet-5-5")
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()

    rows = [json.loads(l) for l in args.results.read_text(encoding="utf-8").splitlines() if l.strip()]
    damaged_rows = [r for r in rows if not r.get("is_control")]

    cache_dir = args.results.parent / "cache"
    cache_dir.mkdir(exist_ok=True)

    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

    answers = []
    _lock = threading.Lock()
    n = len(damaged_rows)
    counter = 0

    def handle(row: dict) -> dict | None:
        nonlocal counter
        jid = row["joke_id"]
        unique = _dedup_repairs(row["repairs"])
        if not unique:
            return None
        try:
            verdicts = rate_one(client, args.model, row, unique, cache_dir)
        except Exception as e:
            print(f"  ERROR {jid}: {e}", file=sys.stderr)
            return None

        repair_verdicts = []
        for i, (text, levels) in enumerate(unique):
            v = verdicts[i] if i < len(verdicts) else {}
            repair_verdicts.append({
                "repair_text": text,
                "levels": levels,
                "verdict": v.get("verdict"),
                "rating": v.get("rating"),
                "note": v.get("note", ""),
            })

        answer = {
            "joke_id": jid,
            "operator": row.get("operator"),
            "repair_type": row.get("repair_type"),
            "damage_author": row.get("damage_author"),
            "not_worse": False,
            "repair_verdicts": repair_verdicts,
            "is_cheetah": False,
            "is_nat_pair": False,
            "is_j254": False,
        }
        with _lock:
            nonlocal counter
            counter += 1
            verdict_summary = " | ".join(
                f"H{'/'.join(str(l) for l in rv['levels'])}: {rv['verdict']}"
                for rv in repair_verdicts
            )
            print(f"[{counter:3}/{n}] {jid}  {verdict_summary}")
        return answer

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futs = {pool.submit(handle, row): row for row in damaged_rows}
        for fut in as_completed(futs):
            result = fut.result()
            if result:
                with _lock:
                    answers.append(result)

    # Sort answers back to original row order
    order = {r["joke_id"]: i for i, r in enumerate(damaged_rows)}
    answers.sort(key=lambda a: order.get(a["joke_id"], 999))

    payload = {
        "answers": answers,
        "controls": [],
        "exported_at": datetime.now().isoformat(),
        "rater": args.model,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nDone. {len(answers)} cards rated → {args.out}")


if __name__ == "__main__":
    main()
