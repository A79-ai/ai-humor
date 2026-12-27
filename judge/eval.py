#!/usr/bin/env python3
"""
Compute benchmark metrics: compare judge scores to human (Amit's) ratings.

Reads:
  - jokes.jsonl          — ground truth ratings
  - scores.jsonl         — judge output from judge.py
  - measurement_set_ids.txt — which jokes to evaluate on (optional; default: all scored)

Outputs:
  - Spearman rank correlation
  - Mean absolute error (MAE)
  - Accuracy at the funny/not-funny threshold (rating >= 2.5)
  - Breakdown by is_generated
  - 95% bootstrap confidence intervals (5 000 resamples)

Usage:
    python eval.py --data ../data/jokes.jsonl --scores scores.jsonl
    python eval.py --data ../data/jokes.jsonl --scores scores.jsonl \\
                   --measurement-set ../data/measurement_set_ids.txt
    python eval.py --data ../data/jokes.jsonl --scores scores.jsonl --breakdown
"""
from __future__ import annotations

import argparse
import json
import math
import pathlib
import random
import sys
from typing import NamedTuple

JUDGE_DIR = pathlib.Path(__file__).parent
FUNNY_THRESHOLD = 2.5
BOOTSTRAP_N = 5_000
BOOTSTRAP_SEED = 0


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------

def spearman(xs: list[float], ys: list[float]) -> float:
    n = len(xs)
    if n < 2:
        return float("nan")

    def _ranks(vals: list[float]) -> list[float]:
        indexed = sorted(enumerate(vals), key=lambda iv: iv[1])
        ranks = [0.0] * n
        i = 0
        while i < n:
            j = i
            while j < n - 1 and indexed[j + 1][1] == indexed[j][1]:
                j += 1
            avg_rank = (i + j) / 2 + 1
            for k in range(i, j + 1):
                ranks[indexed[k][0]] = avg_rank
            i = j + 1
        return ranks

    rx, ry = _ranks(xs), _ranks(ys)
    mx = sum(rx) / n
    my = sum(ry) / n
    num   = sum((rx[i] - mx) * (ry[i] - my) for i in range(n))
    denom = math.sqrt(
        sum((rx[i] - mx) ** 2 for i in range(n)) *
        sum((ry[i] - my) ** 2 for i in range(n))
    )
    return num / denom if denom else float("nan")


def mae(xs: list[float], ys: list[float]) -> float:
    if not xs:
        return float("nan")
    return sum(abs(x - y) for x, y in zip(xs, ys)) / len(xs)


def accuracy(truths: list[float], preds: list[float], threshold: float = FUNNY_THRESHOLD) -> float:
    if not truths:
        return float("nan")
    correct = sum(
        (t >= threshold) == (p >= threshold)
        for t, p in zip(truths, preds)
    )
    return correct / len(truths)


class Metrics(NamedTuple):
    n:        int
    spearman: float
    mae:      float
    accuracy: float


def compute_metrics(truths: list[float], preds: list[float]) -> Metrics:
    return Metrics(
        n=len(truths),
        spearman=spearman(truths, preds),
        mae=mae(truths, preds),
        accuracy=accuracy(truths, preds),
    )


# ---------------------------------------------------------------------------
# Bootstrap CI
# ---------------------------------------------------------------------------

def bootstrap_ci(
    truths: list[float],
    preds: list[float],
    metric_fn,
    n: int = BOOTSTRAP_N,
    seed: int = BOOTSTRAP_SEED,
    alpha: float = 0.05,
) -> tuple[float, float]:
    """Return (lower, upper) 95% CI for metric_fn via bootstrap resampling."""
    rng = random.Random(seed)
    pairs = list(zip(truths, preds))
    k = len(pairs)
    if k < 2:
        return (float("nan"), float("nan"))

    samples = []
    for _ in range(n):
        boot = [pairs[rng.randrange(k)] for _ in range(k)]
        bt, bp = zip(*boot)
        samples.append(metric_fn(list(bt), list(bp)))

    samples.sort()
    lo = samples[int(n * alpha / 2)]
    hi = samples[int(n * (1 - alpha / 2))]
    return lo, hi


# ---------------------------------------------------------------------------
# Formatting
# ---------------------------------------------------------------------------

def _fmt(val: float) -> str:
    return f"{val:.3f}" if not math.isnan(val) else " n/a"


def _fmt_ci(lo: float, hi: float) -> str:
    if math.isnan(lo) or math.isnan(hi):
        return ""
    return f"[{lo:.3f}, {hi:.3f}]"


def _print_block(label: str, truths: list[float], preds: list[float], bootstrap: bool) -> None:
    if not truths:
        print(f"  {label}: no data")
        return
    m = compute_metrics(truths, preds)
    funny_n    = sum(1 for t in truths if t >= FUNNY_THRESHOLD)
    not_funny  = m.n - funny_n
    print(f"\n  {label}  (n={m.n}, funny={funny_n}, not-funny={not_funny})")
    if bootstrap:
        spear_ci = bootstrap_ci(truths, preds, spearman)
        mae_ci   = bootstrap_ci(truths, preds, mae)
        acc_ci   = bootstrap_ci(truths, preds, accuracy)
        print(f"    Spearman ρ : {_fmt(m.spearman)}  95% CI {_fmt_ci(*spear_ci)}")
        print(f"    MAE        : {_fmt(m.mae)}  95% CI {_fmt_ci(*mae_ci)}")
        print(f"    Accuracy   : {_fmt(m.accuracy)}  95% CI {_fmt_ci(*acc_ci)}")
    else:
        print(f"    Spearman ρ : {_fmt(m.spearman)}")
        print(f"    MAE        : {_fmt(m.mae)}")
        print(f"    Accuracy   : {_fmt(m.accuracy)}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    ap = argparse.ArgumentParser(description="Evaluate judge scores against human ratings.")
    ap.add_argument("--data",            type=pathlib.Path, required=True,
                    help="Ground-truth jokes.jsonl")
    ap.add_argument("--scores",          type=pathlib.Path, required=True,
                    help="Judge scores JSONL (from judge.py)")
    ap.add_argument("--measurement-set", type=pathlib.Path, default=None,
                    help="Text file of joke IDs to evaluate on (one per line). "
                         "Default: all jokes that have both a truth and a predicted score.")
    ap.add_argument("--breakdown",       action="store_true",
                    help="Break results down by is_generated and rating bucket")
    ap.add_argument("--no-ci",           action="store_true",
                    help="Skip bootstrap confidence intervals (faster)")
    args = ap.parse_args()

    # Load ground truth
    truth_map: dict[str, dict] = {}
    for line in args.data.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        j = json.loads(line)
        if j.get("rating") is not None:
            truth_map[j["id"]] = j

    # Load scores
    score_map: dict[str, float] = {}
    for line in args.scores.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        s = json.loads(line)
        if s.get("score") is not None:
            score_map[s["id"]] = float(s["score"])

    # Apply measurement set filter
    if args.measurement_set:
        mset = set(args.measurement_set.read_text(encoding="utf-8").split())
        eval_ids = mset & set(truth_map) & set(score_map)
        scope = f"measurement set ({len(mset)} IDs)"
    else:
        eval_ids = set(truth_map) & set(score_map)
        scope = "all scored jokes"

    if not eval_ids:
        print("ERROR: no jokes found with both truth and predicted score.", file=sys.stderr)
        sys.exit(1)

    # Keep original corpus order
    id_order = [j["id"] for j in [json.loads(l) for l in
                args.data.read_text(encoding="utf-8").splitlines() if l.strip()]
                if j.get("rating") is not None and j["id"] in eval_ids]

    pairs = [(truth_map[jid]["rating"], score_map[jid]) for jid in id_order]
    truths_all, preds_all = zip(*pairs) if pairs else ([], [])
    truths_all, preds_all = list(truths_all), list(preds_all)

    do_ci = not args.no_ci
    print(f"\nEval scope: {scope}")
    print(f"Funny/not threshold: {FUNNY_THRESHOLD}")
    if do_ci:
        print(f"Bootstrap CIs: {BOOTSTRAP_N} resamples, seed={BOOTSTRAP_SEED}")

    _print_block("ALL", truths_all, preds_all, do_ci)

    if args.breakdown:
        # By is_generated
        for gen_flag in (False, True):
            label = "generated" if gen_flag else "found"
            ids   = {jid for jid in id_order
                     if bool(truth_map[jid].get("is_generated", False)) == gen_flag}
            t = [truth_map[jid]["rating"] for jid in id_order if jid in ids]
            p = [score_map[jid]           for jid in id_order if jid in ids]
            _print_block(label, t, p, do_ci)

        # By rating bucket
        buckets = {
            "low  (< 2.0)":  lambda r: r < 2.0,
            "mid  (2.0–3.0)": lambda r: 2.0 <= r < 3.0,
            "high (3.0–4.0)": lambda r: 3.0 <= r < 4.0,
            "top  (≥ 4.0)":  lambda r: r >= 4.0,
        }
        for blabel, pred_fn in buckets.items():
            ids = {jid for jid in id_order if pred_fn(truth_map[jid]["rating"])}
            t = [truth_map[jid]["rating"] for jid in id_order if jid in ids]
            p = [score_map[jid]           for jid in id_order if jid in ids]
            _print_block(blabel, t, p, do_ci)

    print()


if __name__ == "__main__":
    main()
