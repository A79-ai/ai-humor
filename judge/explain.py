#!/usr/bin/env python3
"""
Run a model on the "explain" task: given a joke, produce belief/pivot/verdict.

The model never sees the ground truth annotations or the numeric rating.
Output is a JSONL of {id, belief, pivot, verdict, craft} per joke.

Usage:
    python explain.py --data ../data/jokes.jsonl \\
                      --measurement-set ../data/measurement_set_ids.txt \\
                      --out explain_sonnet46.jsonl

    # Test on 5 jokes
    python explain.py --data ../data/jokes.jsonl --limit 5 --out /tmp/test.jsonl

    # Different model
    python explain.py --data ../data/jokes.jsonl --model claude-opus-5-5 \\
                      --out explain_opus55.jsonl
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import sys
import time
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed

import anthropic

JUDGE_DIR = pathlib.Path(__file__).parent
CACHE_DIR  = JUDGE_DIR / "explain_cache"

_SYSTEM_BASE = """\
You analyze jokes to identify their mechanical structure. You are not grading them — only describing how they work.

For each joke, produce four fields:

belief  – What the reader confidently believes after hearing the setup. One sentence. Must be specific — not "something funny will happen" but the exact claim the reader holds as fact.
pivot   – The specific word, phrase, or fact in the punchline that overturns that belief. One sentence or short phrase.
verdict – Why the flip works, or what specifically breaks it if the joke fails. One honest sentence.
craft   – A structural note about delivery (economy, timing, sentence rhythm), if one exists. One short clause. Leave empty when nothing notable.

Rules:
- 15 words max per field (craft may be shorter or empty).
- No praise words: clever, brilliant, satisfying, earned, subverts.
- No filler: plants, resonates, hinges on, plays on, escalation, menace, undercuts.
- No em-dashes.
- Describe what fails, not what almost works.

Respond with ONLY a JSON object:
{"belief": "...", "pivot": "...", "verdict": "...", "craft": ""}
"""

_EXAMPLE_SEP = "\n---\n"


def _build_system(pool_examples: list[str] | None) -> str:
    if not pool_examples:
        return _SYSTEM_BASE
    # Strip the score line from each example (model shouldn't see the rating)
    cleaned = []
    for ex in pool_examples:
        lines = [l for l in ex.splitlines() if not l.strip().startswith("score:")]
        cleaned.append("\n".join(lines))
    shots = _EXAMPLE_SEP.join(cleaned)
    return _SYSTEM_BASE + f"\n---\nExamples:\n\n{shots}\n---\n"


def _user_msg(j: dict) -> str:
    return f"Joke ({j['id']}):\n{j['text']}"


def _cache_path(model: str, system: str, user_msg: str) -> pathlib.Path:
    key = hashlib.sha256(f"{model}\x00{system}\x00{user_msg}".encode()).hexdigest()[:16]
    return CACHE_DIR / f"{key}.json"


def _load_cache(model: str, system: str, user_msg: str) -> dict | None:
    p = _cache_path(model, system, user_msg)
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            pass
    return None


def _save_cache(model: str, system: str, user_msg: str, result: dict) -> None:
    CACHE_DIR.mkdir(exist_ok=True)
    _cache_path(model, system, user_msg).write_text(
        json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8"
    )


def explain_one(
    client: anthropic.Anthropic,
    j: dict,
    model: str,
    system: str,
) -> dict:
    msg_text = _user_msg(j)
    cached = _load_cache(model, system, msg_text)
    if cached:
        return {**cached, "_cached": True}

    resp = client.messages.create(
        model=model,
        max_tokens=2000,
        system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": msg_text}],
        timeout=60,
    )
    text_block = next((b for b in resp.content if hasattr(b, "text")), None)
    if text_block is None:
        raise ValueError(f"No text block in response for {j['id']}")
    raw = text_block.text.strip()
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
        "usage": {
            "input_tokens":  resp.usage.input_tokens,
            "output_tokens": resp.usage.output_tokens,
        },
    }
    if "_parse_error" not in parsed:
        _save_cache(model, system, msg_text, result)
    return result


def main() -> None:
    ap = argparse.ArgumentParser(description="Generate joke explanations from a model.")
    ap.add_argument("--data",            type=pathlib.Path, required=True)
    ap.add_argument("--out",             type=pathlib.Path, required=True)
    ap.add_argument("--measurement-set", type=pathlib.Path, default=None,
                    help="Restrict to measurement set IDs (recommended)")
    ap.add_argument("--pool-examples",   type=pathlib.Path, default=None,
                    help="pool_selections.json — k-shot examples per joke")
    ap.add_argument("--model",           default="claude-sonnet-5-6")
    ap.add_argument("--limit",           type=int, default=None)
    ap.add_argument("--workers",         type=int, default=6)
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

    # Load pool examples if provided
    pool_sel: dict[str, list[str]] = {}
    if args.pool_examples and args.pool_examples.exists():
        raw_sel = json.loads(args.pool_examples.read_text(encoding="utf-8"))
        pool_sel = {jid: entry["examples"] for jid, entry in raw_sel.items()}

    n = len(targets)
    # With pool examples: ~2500 input + 120 output; without: ~300 + 120
    input_est = 2500 if pool_sel else 300
    est = n * (input_est * 3 + 120 * 15) / 1_000_000
    kshot_note = f" (k={len(next(iter(pool_sel.values())))} pool examples)" if pool_sel else " (zero-shot)"
    print(f"Explain task | model={args.model} | jokes={n} | est cost=${est:.2f}{kshot_note}")

    if args.dry_run:
        print("(dry run)")
        return

    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

    results: dict[str, dict] = {}
    total_in = total_out = cache_hits = errors = 0
    _lock = threading.Lock()
    counter = 0

    def handle(j: dict) -> None:
        nonlocal total_in, total_out, cache_hits, errors, counter
        system = _build_system(pool_sel.get(j["id"]))
        try:
            r = explain_one(client, j, args.model, system)
            with _lock:
                counter += 1
                results[j["id"]] = r
                if r.get("_cached"):
                    cache_hits += 1
                    print(f"[{counter:4}/{n}] {j['id']}  (cached)")
                else:
                    u = r.get("usage", {})
                    total_in  += u.get("input_tokens", 0)
                    total_out += u.get("output_tokens", 0)
                    print(f"[{counter:4}/{n}] {j['id']}  belief={r['belief'][:40]!r}")
        except Exception as e:
            with _lock:
                errors += 1
                counter += 1
                print(f"[{counter:4}/{n}] {j['id']}  ERROR: {e}", file=sys.stderr)

    if args.workers <= 1:
        for j in targets:
            handle(j)
            if not results.get(j["id"], {}).get("_cached"):
                time.sleep(0.2)
    else:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futs = {pool.submit(explain_one, client, j, args.model, _build_system(pool_sel.get(j["id"]))): j for j in targets}
            for fut in as_completed(futs):
                j = futs[fut]
                try:
                    r = fut.result()
                    with _lock:
                        counter += 1
                        results[j["id"]] = r
                        if r.get("_cached"):
                            cache_hits += 1
                            print(f"[{counter:4}/{n}] {j['id']}  (cached)")
                        else:
                            u = r.get("usage", {})
                            total_in  += u.get("input_tokens", 0)
                            total_out += u.get("output_tokens", 0)
                            print(f"[{counter:4}/{n}] {j['id']}  belief={r['belief'][:40]!r}")
                except Exception as e:
                    with _lock:
                        errors += 1
                        counter += 1
                        print(f"[{counter:4}/{n}] {j['id']}  ERROR: {e}", file=sys.stderr)

    # Write in original corpus order
    id_order = [j["id"] for j in targets]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        for jid in id_order:
            if jid in results:
                out = {k: v for k, v in results[jid].items() if k not in ("usage", "_cached")}
                f.write(json.dumps(out, ensure_ascii=False) + "\n")

    cost = (total_in * 3 + total_out * 15) / 1_000_000
    print(f"\nDone. {len(results)} explanations → {args.out}")
    print(f"Cache hits: {cache_hits} | Errors: {errors} | API cost: ${cost:.2f}")


if __name__ == "__main__":
    main()
