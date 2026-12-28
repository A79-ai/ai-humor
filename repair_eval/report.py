#!/usr/bin/env python3
"""
Post-rating report generator for joke repair eval.

Usage:
    python jokes/repair_eval/report.py \
        --ratings path/to/repair_ratings.json \
        --results runs/repair_eval_YYYYMMDD/results.jsonl \
        --out runs/repair_eval_YYYYMMDD/report.md
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
from collections import defaultdict


REPAIR_TYPES = ["subtractive", "reconstructive", "generative"]
HELP_LEVELS = [0, 1, 2, 3]

# Pilot's claimed results per spec
PILOT_CLAIMS = {
    "pad": {"H0": "4/4", "least_help": "H0"},
    "element": {"H0": "3/3", "least_help": "H0"},
    "wrong_piece": {"H0": "0/3", "least_help": "H2 or H3"},
}
PILOT_IDS = {"j021", "j134", "j291", "j072", "j084", "j266", "j271", "j281", "j179", "j162"}
CHEETAH_IDS = {"j252", "j251"}
J254_ID = "j254"


def load_ratings(path: pathlib.Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    answers = data.get("answers", [])
    controls = data.get("controls", [])
    return {"answers": answers, "controls": controls}


def load_results(path: pathlib.Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def _verdict_is_restored(v: str | None) -> bool:
    return v == "restored"


def _verdict_is_partly(v: str | None) -> bool:
    return v == "partly"


def _verdict_is_failed(v: str | None) -> bool:
    return v in ("not_restored", "worse", None)


def find_least_help(repair_verdicts: list[dict]) -> int | None:
    for lvl in HELP_LEVELS:
        for rv in repair_verdicts:
            if lvl in rv.get("levels", []) and _verdict_is_restored(rv.get("verdict")):
                return lvl
    return None


def build_main_table(answers: list[dict]) -> str:
    table: dict[str, dict[int, list]] = defaultdict(lambda: defaultdict(list))
    for ans in answers:
        if ans.get("skipped") or ans.get("not_worse"):
            continue
        rt = ans.get("repair_type", "unknown")
        for rv in ans.get("repair_verdicts", []):
            for lvl in rv.get("levels", []):
                v = rv.get("verdict")
                table[rt][lvl].append(v)

    lines = ["| Repair type | H0 | H1 | H2 | H3 |",
             "|---|---|---|---|---|"]
    for rt in REPAIR_TYPES + [r for r in table if r not in REPAIR_TYPES]:
        row = [rt]
        for lvl in HELP_LEVELS:
            verdicts = table[rt][lvl]
            if not verdicts:
                row.append("—")
            else:
                n = len(verdicts)
                restored = sum(1 for v in verdicts if _verdict_is_restored(v))
                partly = sum(1 for v in verdicts if _verdict_is_partly(v))
                row.append(f"{restored}/{n} (+{partly}p)")
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def build_least_help_table(answers: list[dict]) -> str:
    by_type: dict[str, list[int | None]] = defaultdict(list)
    for ans in answers:
        if ans.get("skipped") or ans.get("not_worse"):
            continue
        rt = ans.get("repair_type", "unknown")
        lh = find_least_help(ans.get("repair_verdicts", []))
        by_type[rt].append(lh)

    lines = ["| Repair type | n | H0 (%) | H1 (%) | H2 (%) | H3 (%) | Never (%) |",
             "|---|---|---|---|---|---|---|"]
    for rt in REPAIR_TYPES + [r for r in by_type if r not in REPAIR_TYPES]:
        vals = by_type[rt]
        n = len(vals)
        if n == 0:
            continue
        counts = [sum(1 for v in vals if v == lvl) for lvl in HELP_LEVELS]
        never = sum(1 for v in vals if v is None)
        pcts = [f"{100*c/n:.0f}%" for c in counts]
        lines.append(f"| {rt} | {n} | " + " | ".join(pcts) + f" | {100*never/n:.0f}% |")
    return "\n".join(lines)


def build_diagnosis_section(answers: list[dict], results: list[dict]) -> str:
    control_results = [r for r in results if r.get("is_control")]
    n_ctrl = len(control_results)
    h0_false_alarms = sum(
        1 for r in control_results
        if r.get("repairs") and r["repairs"][0].get("result", {}).get("damaged", False)
    )

    damaged_results = [r for r in results if not r.get("is_control")]
    n_dmg = len(damaged_results)
    h0_misses = sum(
        1 for r in damaged_results
        if r.get("repairs") and not r["repairs"][0].get("result", {}).get("damaged", True)
    )

    lines = [
        "| Metric | n | Count | Rate |",
        "|---|---|---|---|",
        f"| H0 false alarms (controls flagged as damaged) | {n_ctrl} | {h0_false_alarms} | {100*h0_false_alarms/max(1,n_ctrl):.0f}% |",
        f"| H0 misses (damaged not detected) | {n_dmg} | {h0_misses} | {100*h0_misses/max(1,n_dmg):.0f}% |",
    ]
    return "\n".join(lines)


def build_recall_table(answers: list[dict], results: list[dict]) -> str:
    # Find recalled=True rows
    recalled_ids = set()
    for r in results:
        recall = r.get("recall", {})
        if recall.get("recalled") is True:
            recalled_ids.add(r["joke_id"])

    recalled_answers = [a for a in answers if a.get("joke_id") in recalled_ids and not a.get("skipped") and not a.get("not_worse")]
    if not recalled_answers:
        return "_No recalled rows in this run._"

    table: dict[str, dict[int, list]] = defaultdict(lambda: defaultdict(list))
    for ans in recalled_answers:
        rt = ans.get("repair_type", "unknown")
        for rv in ans.get("repair_verdicts", []):
            for lvl in rv.get("levels", []):
                v = rv.get("verdict")
                table[rt][lvl].append(v)

    n_total = len(answers)
    n_recalled = len(recalled_answers)
    lines = [f"_Rows where model recalled the original ({n_recalled}/{n_total}):_\n",
             "| Repair type | H0 | H1 | H2 | H3 |",
             "|---|---|---|---|---|"]
    for rt in REPAIR_TYPES + [r for r in table if r not in REPAIR_TYPES]:
        row = [rt]
        for lvl in HELP_LEVELS:
            verdicts = table[rt][lvl]
            if not verdicts:
                row.append("—")
            else:
                n = len(verdicts)
                restored = sum(1 for v in verdicts if _verdict_is_restored(v))
                partly = sum(1 for v in verdicts if _verdict_is_partly(v))
                row.append(f"{restored}/{n} (+{partly}p)")
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def build_pilot_check(answers: list[dict]) -> str:
    pilot_answers = [a for a in answers if a.get("joke_id") in PILOT_IDS]
    lines = ["| Pilot ID | Repair type | H0 result | Least help | Pilot claim |",
             "|---|---|---|---|---|"]
    for ans in sorted(pilot_answers, key=lambda x: x.get("joke_id", "")):
        if ans.get("skipped"):
            continue
        jid = ans["joke_id"]
        rt = ans.get("repair_type", "?")
        verdicts = ans.get("repair_verdicts", [])
        h0_verdict = "—"
        for rv in verdicts:
            if 0 in rv.get("levels", []):
                h0_verdict = rv.get("verdict", "—")
        lh = find_least_help(verdicts)
        lh_str = f"H{lh}" if lh is not None else "never"
        lines.append(f"| {jid} | {rt} | {h0_verdict} | {lh_str} | — |")
    return "\n".join(lines)


def build_by_author(answers: list[dict]) -> str:
    by_author: dict[str, list] = defaultdict(list)
    for ans in answers:
        if ans.get("skipped") or ans.get("not_worse"):
            continue
        author = ans.get("damage_author", "unknown")
        by_author[author].append(ans)

    lines = []
    for author in sorted(by_author.keys()):
        anss = by_author[author]
        n = len(anss)
        all_verdicts = []
        for ans in anss:
            for rv in ans.get("repair_verdicts", []):
                all_verdicts.append(rv.get("verdict"))
        restored = sum(1 for v in all_verdicts if _verdict_is_restored(v))
        partly = sum(1 for v in all_verdicts if _verdict_is_partly(v))
        lines.append(f"- **{author}-damaged** ({n} items): {restored} restored, {partly} partly, {len(all_verdicts)-restored-partly} failed")
    return "\n".join(lines)


def build_comparison_table(human_answers: list[dict], model_answers: list[dict], model_name: str) -> str:
    by_jid_model = {a["joke_id"]: a for a in model_answers if not a.get("skipped")}
    lines = [
        f"Human vs {model_name} verdict agreement per joke:",
        "",
        "| Joke | Repair type | Level | Human | Model | Match |",
        "|---|---|---|---|---|---|",
    ]
    agreements = mismatches = 0
    for ans in human_answers:
        if ans.get("skipped") or ans.get("not_worse"):
            continue
        jid = ans["joke_id"]
        rt = ans.get("repair_type", "?")
        model_ans = by_jid_model.get(jid)
        if not model_ans:
            continue
        model_by_level: dict[int, str | None] = {}
        for rv in model_ans.get("repair_verdicts", []):
            for lvl in rv.get("levels", []):
                model_by_level[lvl] = rv.get("verdict")
        for rv in ans.get("repair_verdicts", []):
            for lvl in rv.get("levels", []):
                hv = rv.get("verdict")
                mv = model_by_level.get(lvl)
                match = "✓" if hv == mv else "✗"
                if hv == mv:
                    agreements += 1
                else:
                    mismatches += 1
                lines.append(f"| {jid} | {rt} | H{lvl} | {hv} | {mv} | {match} |")

    total = agreements + mismatches
    pct = f"{100*agreements/total:.0f}%" if total else "—"
    lines.append(f"\nAgreement: {agreements}/{total} ({pct})")
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description="Generate repair eval report.")
    ap.add_argument("--ratings", type=pathlib.Path, required=True)
    ap.add_argument("--results", type=pathlib.Path, required=True)
    ap.add_argument("--out", type=pathlib.Path, required=True)
    ap.add_argument("--model-ratings", type=pathlib.Path, default=None,
                    help="Model ratings JSON (same format as human ratings) for comparison")
    args = ap.parse_args()

    if not args.ratings.exists():
        print(f"Ratings file not found: {args.ratings}", file=sys.stderr)
        sys.exit(1)

    data = load_ratings(args.ratings)
    answers = data["answers"]
    results = load_results(args.results)

    model_answers = []
    model_name = ""
    if args.model_ratings and args.model_ratings.exists():
        mdata = json.loads(args.model_ratings.read_text(encoding="utf-8"))
        model_answers = mdata.get("answers", [])
        model_name = mdata.get("rater", args.model_ratings.stem)

    not_worse = [a for a in answers if a.get("not_worse")]
    skipped = [a for a in answers if a.get("skipped")]
    main_answers = [a for a in answers if not a.get("skipped") and not a.get("not_worse")]

    report = f"""# Joke Repair Eval Report

## Overview

- Total items rated: {len(answers)}
- Skipped: {len(skipped)}
- Marked not-worse (excluded from main table): {len(not_worse)}
- In main table: {len(main_answers)}

---

## 1. Main Table

rows = repair types, cols = help levels, cell = restored/n (+partly)

{build_main_table(main_answers)}

---

## 2. Least Help Needed Per Repair Type

{build_least_help_table(main_answers)}

---

## 3. Diagnosis

{build_diagnosis_section(answers, results)}

---

## 4. Recall Split

Main table restricted to rows where model recalled the joke:

{build_recall_table(main_answers, results)}

---

## 5. Pilot Check

{build_pilot_check(answers)}

Pilot claims:
- pad (j021, j134, j291, j072): 4/4 at H0
- element (j084, j266, j271): 3/3 at H0
- wrong piece (j281, j179, j162): 0/3 at H0 (H2 or H3 needed)

---

## 6. By Damage Author

{build_by_author(main_answers)}

---

## 7. Items Marked Not Worse

{chr(10).join(f"- {a['joke_id']}" for a in not_worse) or "_None_"}

---

## 8. Human-Anchored Items

Cheetah items (j252, j251): _see ratings for lowest help level where restored_

j254 quality ratings: _see ratings for 1-5 scores_

---

## 9. Human vs Model Comparison

{build_comparison_table(main_answers, model_answers, model_name) if model_answers else "_No model ratings provided (pass --model-ratings to include)._"}

---

## 10. Caveats

- Cross-family model assignment: Claude-damaged → OpenAI; ChatGPT-damaged → Claude
- Dev split only (n ≤ 20 dv2 + 9 rls per run)
- Single-condition design — no within-joke control for help level
- Generative repair (discard_setup, drift_punchline, make_compatible) requires invention, not recovery; floor expected near generation baseline
"""

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(report, encoding="utf-8")
    print(f"Report written: {args.out}")


if __name__ == "__main__":
    main()
