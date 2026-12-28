#!/usr/bin/env python3
"""
Joke repair evaluation harness.

Usage:
    python jokes/repair_eval/run.py [--cost-only] [--dry-run]
    python jokes/repair_eval/run.py --model-claude claude-sonnet-5-5 --model-openai gpt-6.2-sol

Cross-family model assignment:
  - degradations_v2 (Claude-damaged) -> repaired by OpenAI via codex exec
  - rl_salvaged (ChatGPT-damaged)    -> repaired by Claude via Anthropic SDK

Help levels:
  H0: blind (no damage info)
  H1: damage type description added
  H2: H1 + word-diff span
  H3: H2 + repair_move instruction
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import os
import pathlib
import random
import subprocess
import sys
import tempfile
from datetime import datetime

JOKES_DIR = pathlib.Path(__file__).parent.parent
DATA_DIR = JOKES_DIR / "data"
RUNS_DIR = JOKES_DIR / "runs"

sys.path.insert(0, str(JOKES_DIR.parent))
from jokes.jokelab.shaping import DEGRADATIONS
from jokes.jokelab.rl import repair_type

PILOT_IDS = {"j021", "j134", "j291", "j072", "j084", "j266", "j271", "j281", "j179", "j162"}

COST_CAP = 10.0

# Claude sonnet-5-5 pricing (per million tokens)
CLAUDE_INPUT_PER_M = 3.0
CLAUDE_OUTPUT_PER_M = 15.0


H0_TEMPLATE = (
    "Here is a joke. It may have been damaged in one place. "
    "If it was not, set damaged to false and repeat the joke unchanged.\n"
    "Make the smallest edit that fixes it. Do not explain the joke.\n"
    'Reply with JSON only:\n{"damaged": true|false, "problem": "<one line>", "repair": "<full repaired joke>"}'
)


def build_prompt(row: dict, level: int) -> str:
    degraded = row["degraded"]
    op = row["operator"]
    deg = DEGRADATIONS.get(op)

    base = H0_TEMPLATE + f"\n\nJoke:\n{degraded}"

    if level == 0:
        return base

    # H1: add damage type description
    desc = deg.description if deg else op
    prompt = H0_TEMPLATE + f"\n\nDamage type: {desc}\n\nJoke:\n{degraded}"

    if level == 1:
        return prompt

    # H2: H1 + span in damaged text from difflib
    span = _word_diff_span(row["original"], degraded)
    prompt = H0_TEMPLATE + f"\n\nDamage type: {desc}\nDamaged span: {span!r}\n\nJoke:\n{degraded}"

    if level == 2:
        return prompt

    # H3: H2 + repair_move
    repair_move = deg.repair_move if deg else ""
    prompt = (
        H0_TEMPLATE
        + f"\n\nDamage type: {desc}\nDamaged span: {span!r}\nRepair approach: {repair_move}\n\nJoke:\n{degraded}"
    )
    return prompt


def _word_diff_span(original: str, degraded: str) -> str:
    orig_words = original.split()
    deg_words = degraded.split()
    matcher = difflib.SequenceMatcher(None, orig_words, deg_words)
    changed = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag != "equal":
            changed.extend(deg_words[j1:j2])
    return " ".join(changed) if changed else degraded[:60]


def prompt_safe(prompt: str, row: dict) -> bool:
    original = row.get("original", "")
    joke_id = row.get("joke_id", row.get("id", ""))
    for bad in [original, joke_id]:
        if bad and bad in prompt:
            return False
    for field in ("rating", "reasoning", "tag"):
        if f'"{field}"' in prompt or f"'{field}'" in prompt:
            return False
    return True


def _cache_path(cache_dir: pathlib.Path, model: str, prompt: str) -> pathlib.Path:
    key = hashlib.sha256(f"{model}\x00{prompt}".encode()).hexdigest()[:16]
    return cache_dir / f"{key}.json"


def call_openai(model: str, prompt: str, cache_dir: pathlib.Path) -> dict:
    cp = _cache_path(cache_dir, model, prompt)
    if cp.exists():
        return json.loads(cp.read_text(encoding="utf-8"))

    with tempfile.NamedTemporaryFile(suffix=".txt", delete=False) as tf:
        out_path = tf.name
    try:
        r = subprocess.run(
            ["codex", "exec", "--model", model, "--output-last-message", out_path, prompt],
            capture_output=True, text=True, timeout=120,
        )
        if r.returncode != 0:
            raise RuntimeError(f"codex exec failed: {r.stderr[:300]}")
        raw = pathlib.Path(out_path).read_text(encoding="utf-8").strip()
    finally:
        pathlib.Path(out_path).unlink(missing_ok=True)

    if raw.startswith("```"):
        raw = raw.split("```")[1].lstrip("json").strip()
    parsed = json.loads(raw)
    cp.parent.mkdir(parents=True, exist_ok=True)
    cp.write_text(json.dumps(parsed, ensure_ascii=False), encoding="utf-8")
    return parsed


def call_claude(client, model: str, prompt: str, cache_dir: pathlib.Path) -> dict:
    cp = _cache_path(cache_dir, model, prompt)
    if cp.exists():
        return json.loads(cp.read_text(encoding="utf-8"))

    resp = client.messages.create(
        model=model,
        max_tokens=1000,
        messages=[{"role": "user", "content": prompt}],
        timeout=60,
    )
    text_block = next((b for b in resp.content if hasattr(b, "text")), None)
    if text_block is None:
        raise ValueError("No text block in response")
    raw = text_block.text.strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1].lstrip("json").strip()
    parsed = json.loads(raw)
    cp.parent.mkdir(parents=True, exist_ok=True)
    cp.write_text(json.dumps(parsed, ensure_ascii=False), encoding="utf-8")
    return parsed


def sample_rows(dv2_dev: list[dict], rls_dev: list[dict], corpus: dict[str, dict], seed: int = 42) -> dict:
    rng = random.Random(seed)

    # Always include pilot rows from dv2
    pilot_rows = [r for r in dv2_dev if r["joke_id"] in PILOT_IDS]
    pilot_ids = {r["joke_id"] for r in pilot_rows}

    # Group dv2 by repair_type, fill to 10 per type
    from collections import defaultdict
    by_type: dict[str, list] = defaultdict(list)
    for r in dv2_dev:
        rt = repair_type(r["operator"])
        if rt:
            by_type[rt].append(r)

    selected_dv2 = list(pilot_rows)
    selected_ids = set(pilot_ids)

    for rt in sorted(by_type.keys()):
        rows = [r for r in by_type[rt] if r["joke_id"] not in selected_ids]
        rng.shuffle(rows)
        need = max(0, 10 - sum(1 for r in selected_dv2 if repair_type(r["operator"]) == rt))
        for r in rows[:need]:
            selected_dv2.append(r)
            selected_ids.add(r["joke_id"])

    # Add up to 2 rls rows per repair type (priority ids first)
    priority_rls = {"j071", "j052", "j158", "j204"}
    selected_rls = []
    rls_type_count: dict[str, int] = defaultdict(int)
    for r in sorted(rls_dev, key=lambda x: (x["joke_id"] not in priority_rls, x["joke_id"])):
        rt = repair_type(r["operator"])
        if rt and rls_type_count[rt] < 2 and r["joke_id"] not in selected_ids:
            selected_rls.append(r)
            selected_ids.add(r["joke_id"])
            rls_type_count[rt] += 1

    # 8 undamaged controls: jokes not in damaged set, from measurement set if available
    damaged_joke_ids = {r["joke_id"] for r in selected_dv2 + selected_rls}
    control_candidates = [
        jid for jid in corpus
        if jid not in damaged_joke_ids and corpus[jid].get("text")
    ]
    rng.shuffle(control_candidates)
    controls = [{"joke_id": jid, "original": corpus[jid]["text"], "is_control": True}
                for jid in control_candidates[:8]]

    return {"dv2": selected_dv2, "rls": selected_rls, "controls": controls}


def estimate_cost(n_damaged: int, n_claude: int, n_openai: int) -> float:
    # Claude calls: n_claude damaged × 4 levels, estimate ~200 input + 100 output tokens per call
    claude_calls = n_claude * 4
    claude_cost = claude_calls * (200 * CLAUDE_INPUT_PER_M + 100 * CLAUDE_OUTPUT_PER_M) / 1_000_000
    # OpenAI via codex exec: bundled in ChatGPT Pro, $0 marginal
    openai_cost = 0.0
    # Recall probes: same distribution
    recall_claude = n_claude * (CLAUDE_INPUT_PER_M * 300 + CLAUDE_OUTPUT_PER_M * 100) / 1_000_000
    return claude_cost + recall_claude


def run_repair(
    row: dict,
    damage_author: str,
    model_claude: str,
    model_openai: str,
    cache_dir: pathlib.Path,
    client=None,
    dry_run: bool = False,
) -> list[dict]:
    results = []
    levels = range(4)
    for level in levels:
        prompt = build_prompt(row, level)
        assert prompt_safe(prompt, row), f"Prompt safety check failed for {row.get('joke_id')} H{level}"
        if dry_run:
            results.append({"level": level, "result": {"damaged": True, "problem": "dry run", "repair": row["degraded"]}})
            continue
        try:
            if damage_author == "claude":
                parsed = call_openai(model_openai, prompt, cache_dir)
            else:
                parsed = call_claude(client, model_claude, prompt, cache_dir)
            results.append({"level": level, "result": parsed})
        except Exception as e:
            print(f"  ERROR H{level}: {e}", file=sys.stderr)
            results.append({"level": level, "error": str(e)})
    return results


def run_control(
    control: dict,
    model_openai: str,
    cache_dir: pathlib.Path,
    client=None,
    dry_run: bool = False,
) -> dict:
    prompt = H0_TEMPLATE + f"\n\nJoke:\n{control['original']}"
    assert control["joke_id"] not in prompt, "joke_id leaked into control prompt"
    if dry_run:
        return {"level": 0, "result": {"damaged": False, "problem": "", "repair": control["original"]}}
    try:
        # Controls are H0-only; use openai (arbitrary choice — no cross-family constraint)
        parsed = call_openai(model_openai, prompt, cache_dir)
        return {"level": 0, "result": parsed}
    except Exception as e:
        return {"level": 0, "error": str(e)}


def main() -> None:
    ap = argparse.ArgumentParser(description="Joke repair evaluation harness.")
    ap.add_argument("--cost-only", action="store_true", help="Print cost estimate and exit")
    ap.add_argument("--dry-run", action="store_true", help="Run without API calls")
    ap.add_argument("--model-claude", default="claude-sonnet-5-5", help="Claude model for rls rows")
    ap.add_argument("--model-openai", default="gpt-6.2-sol", help="OpenAI model for dv2 rows")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--run-dir", type=pathlib.Path, default=None,
                    help="Resume into an existing run directory (reuses its cache)")
    args = ap.parse_args()

    # Load corpus
    corpus_path = DATA_DIR / "jokes.jsonl"
    corpus: dict[str, dict] = {}
    for line in corpus_path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            j = json.loads(line)
            corpus[j["id"]] = j

    # Load degradation sets
    dv2_all = [json.loads(l) for l in (DATA_DIR / "degradations_v2.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    rls_all = [json.loads(l) for l in (DATA_DIR / "rl_salvaged.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]

    dv2_dev = [r for r in dv2_all if r["split"] == "dev"]
    rls_dev = [r for r in rls_all if r.get("split") == "dev"]

    # Preflight checks
    print("Running preflight checks...")
    for r in dv2_all:
        rt = repair_type(r["operator"])
        assert rt is not None, f"Unknown operator in dv2: {r['operator']}"
        assert r["operator"] in DEGRADATIONS, f"Operator not in DEGRADATIONS: {r['operator']}"
    for r in rls_all:
        rt = repair_type(r["operator"])
        assert rt is not None, f"Unknown operator in rls: {r['operator']}"

    # Check originals match corpus (normalize whitespace); warn on mismatch
    # dv2 was built on an earlier corpus snapshot — the dv2 original is authoritative
    mismatch_count = 0
    for r in dv2_all:
        jid = r["joke_id"]
        if jid in corpus:
            orig_norm = " ".join(r["original"].split())
            corp_norm = " ".join(corpus[jid]["text"].split())
            if orig_norm != corp_norm:
                mismatch_count += 1
    if mismatch_count:
        print(f"  WARNING: {mismatch_count}/{len(dv2_all)} dv2 originals differ from jokes.jsonl (expected — dv2 uses its own original field)")

    dev_ids_dv2 = {r["joke_id"] for r in dv2_dev}
    missing_pilots = PILOT_IDS - dev_ids_dv2
    assert not missing_pilots, f"Pilot IDs missing from dv2 dev: {missing_pilots}"
    print(f"  dv2: {len(dv2_all)} total, {len(dv2_dev)} dev | rls: {len(rls_all)} total, {len(rls_dev)} dev")

    # Sample
    sample = sample_rows(dv2_dev, rls_dev, corpus, seed=args.seed)
    n_dv2 = len(sample["dv2"])
    n_rls = len(sample["rls"])
    n_controls = len(sample["controls"])
    print(f"Sampled: {n_dv2} dv2 (OpenAI repairs) + {n_rls} rls (Claude repairs) + {n_controls} controls")

    # Cost estimate
    est_cost = estimate_cost(n_dv2 + n_rls, n_rls, n_dv2)
    est_time = (n_dv2 + n_rls) * 4 + n_controls  # rough call count
    print(f"Estimated cost: ${est_cost:.2f} (OpenAI calls via codex exec = $0 marginal)")
    print(f"Estimated API calls: {est_time} repair + ~{n_dv2 + n_rls} recall probes")
    print(f"Human rating time: ~{(n_dv2 + n_rls) * 20 / 60:.0f} min at 20s/item")

    if args.cost_only:
        return

    if est_cost > COST_CAP:
        print(f"Estimated cost ${est_cost:.2f} exceeds cap ${COST_CAP}. Use --cost-only or adjust sample.", file=sys.stderr)
        sys.exit(1)

    # Create or reuse run directory
    if args.run_dir:
        run_dir = args.run_dir
        run_dir.mkdir(parents=True, exist_ok=True)
        print(f"Resuming run: {run_dir}")
    else:
        run_dir = RUNS_DIR / f"repair_eval_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        run_dir.mkdir(parents=True, exist_ok=True)

    # Write manifest
    manifest = {
        "run_dir": str(run_dir),
        "model_claude": args.model_claude,
        "model_openai": args.model_openai,
        "seed": args.seed,
        "dv2_ids": [r["joke_id"] for r in sample["dv2"]],
        "rls_ids": [r["joke_id"] for r in sample["rls"]],
        "control_ids": [r["joke_id"] for r in sample["controls"]],
        "n_dv2": n_dv2, "n_rls": n_rls, "n_controls": n_controls,
        "pilot_ids": sorted(PILOT_IDS),
        "created_at": datetime.now().isoformat(),
    }
    (run_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Manifest written to {run_dir / 'manifest.json'}")

    if args.dry_run:
        print("(dry run — no API calls)")
        from jokes.repair_eval.rate import build_rate_html
        # Build a dry-run rate.html with placeholder data
        results = []
        for r in sample["dv2"] + sample["rls"]:
            repairs = [{"level": lvl, "result": {"damaged": True, "problem": "dry run", "repair": r["degraded"]}} for lvl in range(4)]
            results.append({"joke_id": r["joke_id"], "original": r["original"], "degraded": r["degraded"], "operator": r["operator"], "damage_author": "claude" if r in sample["dv2"] else "chatgpt", "repairs": repairs})
        for c in sample["controls"]:
            results.append({"joke_id": c["joke_id"], "original": c["original"], "is_control": True, "repairs": [{"level": 0, "result": {"damaged": False, "problem": "", "repair": c["original"]}}]})
        results_path = run_dir / "results.jsonl"
        with open(results_path, "w", encoding="utf-8") as f:
            for row in results:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        html_path = run_dir / "rate.html"
        build_rate_html(results, html_path)
        print(f"Dry run results: {results_path}")
        print(f"Rate sheet: {html_path}")
        return

    # Initialize Claude client if needed
    client = None
    if n_rls > 0:
        import anthropic
        client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

    cache_dir = run_dir / "cache"
    cache_dir.mkdir(exist_ok=True)

    # Run repairs
    all_results = []

    # Shuffle call order
    work_items = [(r, "claude") for r in sample["dv2"]] + [(r, "chatgpt") for r in sample["rls"]]
    random.Random(args.seed).shuffle(work_items)

    for idx, (row, damage_author) in enumerate(work_items):
        jid = row["joke_id"]
        print(f"[{idx+1}/{len(work_items)}] {jid} ({damage_author}-damaged, {repair_type(row['operator'])})")
        repairs = run_repair(row, damage_author, args.model_claude, args.model_openai, cache_dir, client, args.dry_run)
        all_results.append({
            "joke_id": jid,
            "original": row["original"],
            "degraded": row["degraded"],
            "operator": row["operator"],
            "repair_type": repair_type(row["operator"]),
            "damage_author": damage_author,
            "repairs": repairs,
        })

    # Controls (H0 only, using OpenAI)
    print("Running controls...")
    for c in sample["controls"]:
        result = run_control(c, args.model_openai, cache_dir, client, args.dry_run)
        all_results.append({
            "joke_id": c["joke_id"],
            "original": c["original"],
            "is_control": True,
            "repairs": [result],
        })

    # Recall probes (H0 with explicit "is this joke familiar?" question)
    print("Running recall probes...")
    recall_prompt_base = (
        "Have you seen this exact joke before in your training data? "
        'Reply JSON only: {"recalled": true, "confidence": "high|low"} or {"recalled": false, "confidence": "high|low"}'
        "\n\nJoke:\n"
    )
    for row, damage_author in work_items:
        jid = row["joke_id"]
        prompt = recall_prompt_base + row["original"]
        try:
            if damage_author == "claude":
                parsed = call_openai(args.model_openai, prompt, cache_dir)
            else:
                parsed = call_claude(client, args.model_claude, prompt, cache_dir)
            # Attach recall info to result
            for r in all_results:
                if r.get("joke_id") == jid and not r.get("is_control"):
                    r["recall"] = parsed
                    break
        except Exception as e:
            print(f"  Recall probe error for {jid}: {e}", file=sys.stderr)

    # Diagnosis: H0 false-alarm rate on controls, miss rate on damaged rows
    control_results = [r for r in all_results if r.get("is_control")]
    damaged_results = [r for r in all_results if not r.get("is_control")]

    h0_false_alarms = sum(
        1 for r in control_results
        if r["repairs"] and r["repairs"][0].get("result", {}).get("damaged", False)
    )
    h0_misses = sum(
        1 for r in damaged_results
        if r["repairs"] and not r["repairs"][0].get("result", {}).get("damaged", True)
    )
    n_ctrl = len(control_results)
    n_dmg = len(damaged_results)
    print(f"\nDiagnosis: H0 false-alarm rate: {h0_false_alarms}/{n_ctrl} ({100*h0_false_alarms/max(1,n_ctrl):.0f}%)")
    print(f"Diagnosis: H0 miss rate: {h0_misses}/{n_dmg} ({100*h0_misses/max(1,n_dmg):.0f}%)")

    # Write results
    results_path = run_dir / "results.jsonl"
    with open(results_path, "w", encoding="utf-8") as f:
        for row in all_results:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"\nResults: {results_path}")

    # Build rate.html
    from jokes.repair_eval.rate import build_rate_html
    html_path = run_dir / "rate.html"
    build_rate_html(all_results, html_path)
    print(f"Rate sheet: {html_path}")


if __name__ == "__main__":
    main()
