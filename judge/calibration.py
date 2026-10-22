"""Calibration harness for the joke judge.

Build and run this BEFORE the judge exists. Everything here is pure Python and
needs no API calls, so the baselines can be verified up front — which is the
point. If the harness is written after the judge, metric selection happens
after seeing results.

Usage:
    python calibration.py --data jokes.jsonl              # baselines only
    python calibration.py --data jokes.jsonl --scores s.jsonl   # judge report

The judge's scores file is JSONL: {"id": "j123", "score": 2.87}
Scores must be CONTINUOUS. Rounding to quarter-points creates enormous ties
(87 corpus jokes sit at exactly 2.75) and ties destroy AUC.
"""

from __future__ import annotations

import argparse
import json
import re
import math
import random
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable


# ---------------------------------------------------------------- metrics

def auc(scores: list[float], labels: list[bool]) -> float | None:
    """Probability a random positive outranks a random negative. Ties = 0.5."""
    pos = [s for s, l in zip(scores, labels) if l]
    neg = [s for s, l in zip(scores, labels) if not l]
    if len(pos) < 3 or len(neg) < 3:
        return None
    wins = sum(1.0 if p > n else 0.5 if p == n else 0.0 for p in pos for n in neg)
    return wins / (len(pos) * len(neg))


def auc_ci(a: float, npos: int, nneg: int, z: float = 1.96) -> tuple[float, float]:
    """Hanley-McNeil confidence interval. Report this or the number is naked."""
    q1 = a / (2 - a)
    q2 = 2 * a * a / (1 + a)
    var = (a * (1 - a) + (npos - 1) * (q1 - a * a) + (nneg - 1) * (q2 - a * a)) / (npos * nneg)
    se = math.sqrt(max(var, 0.0))
    return (max(0.0, a - z * se), min(1.0, a + z * se))


def c_index(scores: list[float], ratings: list[float]) -> float | None:
    """AUC generalised to ordinal labels. Uses all rating levels, not a
    threshold. Pairs tied on RATING are skipped (uninformative); pairs tied on
    SCORE count half, same as AUC."""
    n = len(scores)
    conc = disc = tie = 0
    for i in range(n):
        for j in range(i + 1, n):
            if ratings[i] == ratings[j]:
                continue
            hi, lo = (i, j) if ratings[i] > ratings[j] else (j, i)
            if scores[hi] > scores[lo]:
                conc += 1
            elif scores[hi] < scores[lo]:
                disc += 1
            else:
                tie += 1
    total = conc + disc + tie
    return (conc + 0.5 * tie) / total if total else None


def signed_error(scores: list[float], ratings: list[float]) -> tuple[int, int, int]:
    """(over, under, exact). The 2.4:1 over-prediction bias that ran this whole
    project was invisible in MAE and is the most actionable single number."""
    over = sum(1 for s, r in zip(scores, ratings) if s > r + 1e-9)
    under = sum(1 for s, r in zip(scores, ratings) if s < r - 1e-9)
    return over, under, len(scores) - over - under


# ------------------------------------------------------------- baselines

def b_wordcount(r: dict) -> float:
    return float(len(r["text"].split()))


def b_wordcount_inverted(r: dict) -> float:
    return -float(len(r["text"].split()))


def b_constant(r: dict) -> float:
    return 0.0


def make_random(seed: int = 0) -> Callable[[dict], float]:
    rng = random.Random(seed)
    return lambda r: rng.random()


BASELINES: dict[str, Callable[[dict], float]] = {
    "word count": b_wordcount,
    "word count (inverted)": b_wordcount_inverted,
    "random": make_random(0),
}


# ------------------------------------------------------------------ data

@dataclass
class Corpus:
    records: list[dict]

    @classmethod
    def load(cls, path: Path) -> "Corpus":
        recs = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
        return cls(recs)

    def rated(self) -> list[dict]:
        return [r for r in self.records if r.get("rating") is not None]

    def found(self) -> list[dict]:
        return [r for r in self.rated() if not r.get("is_generated")]

    def generated(self) -> list[dict]:
        return [r for r in self.rated() if r.get("is_generated")]

    def eval_pool(self, pop: str = "found") -> list[dict]:
        """Everything scoreable. EXCLUDES records that appear in the judge's
        prompt — scoring on those measures memorisation."""
        base = self.found() if pop == "found" else self.generated()
        return [r for r in base if not r.get("in_judge_prompt")]

    def tier(self, r: dict) -> str:
        """Rating provenance. The expert rated with the model's prediction
        visible and does not correct small deltas without a reason, so:
          A  never blind-rated        cleanest
          B  expert overrode          clean, he had a reason
          C  rating == prediction     ORDER usable, MAGNITUDE not
        AUC reads only order, so C is usable here where it would be unusable
        for MAE."""
        p = r.get("predicted_rating")
        if p is None:
            return "A"
        return "B" if abs(r["rating"] - p) > 1e-9 else "C"


# ------------------------------------------------- leakage check (one-off)

def twin_check(records: list[dict], threshold: float = 0.45) -> list[tuple]:
    """Does any record in the judge's prompt have a near-duplicate in the eval
    pool? If so, scoring it measures recall rather than judgement.

    RUN ONCE, not every run. On the corpus as of this writing the answer was
    NONE across 33 prompt records and 815 eval records, so no clustering
    system is needed. Re-run only if the prompt or the corpus changes
    substantially.
    """
    def toks(s: str) -> set[str]:
        return set(re.findall(r"[a-z]{4,}", s.lower()))

    prompt = [r for r in records if r.get("in_judge_prompt")]
    pool = [r for r in records if r.get("rating") is not None and not r.get("in_judge_prompt")]
    hits = []
    for a in prompt:
        ta = toks(a["text"])
        for b in pool:
            tb = toks(b["text"])
            if not ta or not tb:
                continue
            j = len(ta & tb) / len(ta | tb)
            if j >= threshold:
                hits.append((round(j, 2), a["id"], b["id"]))
    return sorted(hits, reverse=True)


# --------------------------------------------------------------- reporting

@dataclass
class Cell:
    name: str
    n_pos: int
    n_neg: int
    value: float | None
    baseline: float | None = None
    ci: tuple[float, float] | None = None

    def line(self) -> str:
        if self.value is None:
            return f"  {self.name:<38} n too small ({self.n_pos}+/{self.n_neg}-)"
        ci = f"  [{self.ci[0]:.3f}, {self.ci[1]:.3f}]" if self.ci else ""
        b = ""
        if self.baseline is not None:
            delta = self.value - self.baseline
            flag = "  ** BELOW BASELINE **" if delta < 0 else ""
            b = f"   baseline {self.baseline:.3f}  ({delta:+.3f}){flag}"
        return (f"  {self.name:<38} {self.value:.3f}{ci}"
                f"   n={self.n_pos}+/{self.n_neg}-{b}")


def evaluate(pool: list[dict], score_of: Callable[[dict], float],
             thresholds: Iterable[float], label: str,
             baseline_of: Callable[[dict], float] | None = None) -> list[Cell]:
    cells = []
    scores = [score_of(r) for r in pool]
    ratings = [r["rating"] for r in pool]
    for t in thresholds:
        labels = [r["rating"] >= t for r in pool]
        npos, nneg = sum(labels), len(labels) - sum(labels)
        a = auc(scores, labels)
        base = None
        if baseline_of is not None:
            base = auc([baseline_of(r) for r in pool], labels)
        ci = auc_ci(a, npos, nneg) if a is not None and npos and nneg else None
        cells.append(Cell(f"{label} AUC@{t}", npos, nneg, a, base, ci))
    c = c_index(scores, ratings)
    cbase = c_index([baseline_of(r) for r in pool], ratings) if baseline_of else None
    cells.append(Cell(f"{label} c-index", len(pool), 0, c, cbase))
    return cells


def provenance_probe(found: list[dict], gen: list[dict],
                     score_of: Callable[[dict], float],
                     tol_words: int = 5, tol_rating: float = 0.01) -> Cell:
    """Can the judge separate found from generated when length and rating are
    held constant? Expected 0.50.

    Above that means the calibration set is teaching provenance — probably via
    length, since word count alone separates the populations at AUC 0.717 — and
    every pooled metric in the report should be discarded.
    """
    pairs = []
    gen_by = defaultdict(list)
    for g in gen:
        gen_by[g["rating"]].append(g)
    for f in found:
        for g in gen_by.get(f["rating"], []):
            if abs(len(f["text"].split()) - len(g["text"].split())) <= tol_words:
                pairs.append((f, g))
                break
    if len(pairs) < 5:
        return Cell("provenance probe (matched)", len(pairs), 0, None)
    s = [score_of(f) for f, _ in pairs] + [score_of(g) for _, g in pairs]
    lab = [True] * len(pairs) + [False] * len(pairs)
    a = auc(s, lab)
    return Cell("provenance probe (matched)", len(pairs), len(pairs), a, 0.500)


# -------------------------------------------------------------------- main

def report(corpus: Corpus, scores: dict[str, float] | None) -> None:
    found = corpus.eval_pool("found")
    gen = corpus.eval_pool("generated")
    in_prompt = [r for r in corpus.rated() if r.get("in_judge_prompt")]

    print("=" * 74)
    print("  CALIBRATION REPORT")
    print("=" * 74)
    print(f"  corpus {len(corpus.records)} | rated {len(corpus.rated())}")
    print(f"  excluded from eval (in judge prompt): {len(in_prompt)}")
    print(f"  eval pools: found {len(found)}, generated {len(gen)}")
    tiers = Counter(corpus.tier(r) for r in corpus.found())
    print(f"  found by rating provenance: A={tiers['A']} B={tiers['B']} C={tiers['C']}")
    print()

    print("  BASELINES — these are what the judge must beat")
    print("  " + "-" * 70)
    print("  NOTE: word count is NOT a valid baseline for found jokes (survivor bias:")
    print("  unfunny long jokes don't get retold, so length correlates with quality")
    print("  in the found corpus by selection, not causation). Found baseline = random.")
    for name, fn in BASELINES.items():
        # Word count baseline only valid for generated jokes (no survivor selection)
        for pool, plabel, ths in ((gen, "generated", (2.5, 2.75)),):
            for t in ths:
                lab = [r["rating"] >= t for r in pool]
                a = auc([fn(r) for r in pool], lab)
                if a is not None:
                    print(f"    {name:<24} {plabel:<10} AUC@{t:<5} {a:.3f}")
    # Random baseline for found jokes (the only fair comparison)
    rng_fn = make_random(0)
    for t in (3.0, 3.25):
        lab = [r["rating"] >= t for r in found]
        a = auc([rng_fn(r) for r in found], lab)
        if a is not None:
            print(f"    {'random':<24} {'found':<10} AUC@{t:<5} {a:.3f}  (word count invalid — survivor bias)")
    allr = found + gen
    plab = [not r.get("is_generated") for r in allr]
    print(f"    {'word count':<24} {'PROVENANCE DETECTOR':<10} {auc([b_wordcount(r) for r in allr], plab):.3f}")
    print()

    if scores is None:
        print("  No judge scores supplied. Baselines only.")
        print("  Run again with --scores once the judge exists.")
        print("=" * 74)
        return

    missing = [r["id"] for r in found + gen if r["id"] not in scores]
    if missing:
        print(f"  WARNING: {len(missing)} eval records have no score "
              f"(e.g. {missing[:5]}). They are excluded, which biases the result.")
        print()
    found = [r for r in found if r["id"] in scores]
    gen = [r for r in gen if r["id"] in scores]
    sc = lambda r: scores[r["id"]]

    uniq = len(set(scores.values()))
    if uniq < len(scores) * 0.5:
        print(f"  WARNING: only {uniq} distinct scores for {len(scores)} jokes. "
              f"Heavy ties deflate AUC — is the judge rounding?")
        print()

    print("  *** HEADLINE — GENERATED JOKES (the production distribution) ***")
    print("  " + "-" * 70)
    for c in evaluate(gen, sc, (2.5, 2.75), "generated", b_wordcount_inverted):
        print(c.line())
    print()

    print("  FOUND JOKES (calibration material, not the target)")
    print("  " + "-" * 70)
    print("  (baseline = random; word count invalid due to survivor bias)")
    for c in evaluate(found, sc, (3.0, 3.25, 3.5), "found", make_random(0)):
        print(c.line())
    print()

    print("  CONTAMINATION CHECKS")
    print("  " + "-" * 70)
    clean = [r for r in found if corpus.tier(r) in ("A", "B")]
    for c in evaluate(clean, sc, (3.0,), "found tier A+B only", make_random(0)):
        print(c.line())
    print(provenance_probe(found, gen, sc).line())
    print()

    print("  DIRECTIONAL BIAS  (invisible in AUC, report it anyway)")
    print("  " + "-" * 70)
    for pool, plabel in ((found, "found"), (gen, "generated")):
        o, u, e = signed_error([sc(r) for r in pool], [r["rating"] for r in pool])
        ratio = f"{o/u:.1f}:1" if u else "inf"
        print(f"    {plabel:<12} over={o:<5} under={u:<5} exact={e:<5} ratio={ratio}")
    print()
    print("=" * 74)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--scores", type=Path, default=None)
    a = ap.parse_args()
    corpus = Corpus.load(a.data)
    scores = None
    if a.scores:
        scores = {}
        for line in a.scores.read_text(encoding="utf-8").splitlines():
            if line.strip():
                d = json.loads(line)
                scores[d["id"]] = float(d["score"])
    report(corpus, scores)


if __name__ == "__main__":
    main()
