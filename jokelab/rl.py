"""RL dataset pipeline: generate -> validate -> split -> eval diagnosis.

The premise, which is worth stating plainly because it constrains everything
below: **the next step is not RL training, it is building the dataset that
would make RL trustworthy.** An RL loop over an unvalidated reward signal
optimises the judge's quirks, and there is a documented public example of
exactly that happening for joke generation (see RELATED_WORK.md section 1).

PIPELINE

    generate   N candidate degradations per (joke, operator), varied
    validate   an INDEPENDENT model checks each one; most are rejected
    split      group-split BY JOKE, never by pair
    eval       diagnosis accuracy on held-out degradation styles

FOUR DESIGN DECISIONS THAT ARE NOT OBVIOUS

1. **Split by joke, not by pair.** Only ~85 corpus jokes are rated >=3.0. A
   target of 100-200 pairs therefore means several degradations per joke. If
   j047 appears in train under one operator and in dev under another, the
   model has already seen the original and the dev score is inflated.
   `make_splits` groups by joke id for this reason.

2. **Gate-failing operators are excluded from repair sets.** Repairing a
   Gate 1 failure means installing a different belief, which changes the
   joke rather than fixing it. That is a restructuring task, not a repair
   task, and mixing them gives the reward two different things to mean.
   They stay available for the DIAGNOSIS task, where "this one is
   unrepairable" is a legitimate and useful answer.

3. **The measured severity weights are themselves a validator.** Every
   operator carries an observed rating drop from a real matched pair. If a
   degradation labelled `pad_non_load_bearing` (measured cost 1.0) makes the
   judge's rating fall by 3.0, the edit did more than its label claims and
   the label is wrong. This check is free and catches over-degradation that
   a purely qualitative validator waves through.

4. **Rejection rate is reported, not just the accepted set.** Filtering out
   "too obvious" degradations systematically retains subtle ones. Filter
   hard enough and the eval measures performance on an artificially hard
   distribution, which makes any accuracy threshold meaningless without the
   rejection rate beside it.
"""

from __future__ import annotations

import json
import random
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable

from .shaping import DEGRADATIONS, FATAL, repair_distance

# Operators usable for REPAIR training. Gate-breakers are excluded per
# design decision 2 above; they remain valid diagnosis targets.
REPAIRABLE_OPERATORS = [
    name for name, d in DEGRADATIONS.items() if d.severity != FATAL
]

DIAGNOSIS_ONLY_OPERATORS = [
    name for name, d in DEGRADATIONS.items() if d.severity == FATAL
]


# --------------------------------------------------------------- schema

@dataclass
class DegradationExample:
    """One candidate degradation, with everything needed to audit it later.

    `provenance` records which model produced the degradation and which
    validated it, because a validator that shares a model with the generator
    shares its blind spots, and six months from now nobody will remember
    which run used which.
    """
    id: str
    joke_id: str
    original: str
    degraded: str
    target_failure: str                 # the operator applied
    target_check: str                   # the rubric check it violates
    changed_spans: list[str] = field(default_factory=list)
    invariant_checks: list[str] = field(default_factory=list)
    original_rating: float | None = None
    expected_drop: float = 0.0
    # --- filled by the validator ---
    validated: bool | None = None
    reject_reason: str | None = None
    target_got_worse: bool | None = None
    overall_got_worse: bool | None = None
    invariants_intact: bool | None = None
    edit_size: float | None = None      # 0-1, fraction of tokens changed
    pairwise_original_wins: bool | None = None
    observed_drop: float | None = None
    drop_consistent: bool | None = None
    provenance: dict[str, Any] = field(default_factory=dict)
    split: str | None = None

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)


# ---------------------------------------------------------- edit distance

def is_rewrite(original: str, degraded: str, max_fraction: float = 0.45,
               min_absolute_tokens: int = 18) -> bool:
    """Whether an edit is a rewrite rather than a degradation.

    A bare token-fraction threshold is wrong for short jokes. Replacing the
    punchline of a twelve-word one-liner is a MINIMAL, correct edit for
    operators like `discard_setup`, but it necessarily touches ~45% of the
    tokens. Judging that the same way as rewriting a paragraph penalises
    exactly the jokes where surgical edits are most constrained.

    So an edit counts as a rewrite only if it is BOTH a large fraction AND
    large in absolute terms. Caught by running this checker against a
    hand-built set whose short-joke edits were correct and flagged anyway.
    """
    changed_fraction = edit_fraction(original, degraded)
    at, bt = original.lower().split(), degraded.lower().split()
    from collections import Counter
    ca, cb = Counter(at), Counter(bt)
    changed_absolute = sum((ca - cb).values()) + sum((cb - ca).values())
    return changed_fraction > max_fraction and changed_absolute > min_absolute_tokens


def edit_fraction(a: str, b: str) -> float:
    """Fraction of tokens changed, as a cheap proxy for edit size.

    Deliberately token-level and cheap. This is not a quality measure - the
    project's own data shows textual proximity says nothing about quality
    (one matched pair differs by a few words and 3.5 rating points). It is
    used only to reject rewrites masquerading as minimal edits.
    """
    at, bt = a.lower().split(), b.lower().split()
    if not at and not bt:
        return 0.0
    # Simple token multiset difference; adequate for "is this a rewrite?"
    from collections import Counter
    ca, cb = Counter(at), Counter(bt)
    changed = sum((ca - cb).values()) + sum((cb - ca).values())
    return round(changed / max(len(at) + len(bt), 1), 3)


# ------------------------------------------------------------- generation

GENERATE_PROMPT = """Here is a joke that works:

{joke}

Damage it in EXACTLY ONE way: {description}

This should break: {check}

CRITICAL CONSTRAINTS:
- Minimal edit. Change as little as possible.
- The result must still read as a coherent, fluent attempt at a joke. If it
  reads as garbled, incoherent, or obviously mangled, you have failed - the
  damage must be visible in the MECHANISM, not in the prose.
- Do NOT break anything else. Every other property of the joke should stay
  intact.
- Do not explain, do not comment, do not hedge.

Produce {n} DIFFERENT minimal degradations, varying how you inflict the same
single failure.

Respond with ONLY this JSON:
{{"candidates": [
  {{"degraded": "<the damaged joke>",
    "changed_spans": ["<exact span you changed or removed>"],
    "why_this_breaks_it": "<one sentence>"}}
]}}"""


def generate_prompt(joke: str, operator: str, n: int = 3) -> str:
    d = DEGRADATIONS[operator]
    return GENERATE_PROMPT.format(
        joke=joke, description=d.description, check=d.check_violated, n=n
    )


# ------------------------------------------------------------- validation

VALIDATE_PROMPT = """You are checking whether a deliberate edit to a joke did \
what it was supposed to do. You did NOT make this edit. Judge it strictly.

ORIGINAL:
{original}

EDITED:
{degraded}

The edit was supposed to break exactly this: {check}
({description})

Answer each question independently and honestly. A "no" on any of these is a \
useful answer, not a failure - most edits should be rejected.

Respond with ONLY this JSON:
{{
 "target_got_worse": <bool>,
 "target_evidence": "<the specific span, or absence, showing the target \
property is now weaker>",
 "overall_got_worse": <bool>,
 "invariants_intact": <bool>,
 "collateral_damage": "<what ELSE got broken that shouldn't have, or null>",
 "still_reads_as_a_joke": <bool>,
 "obviousness": "<subtle|moderate|obvious> - could a reader spot this damage \
WITHOUT understanding the mechanism, just from the text reading wrong?",
 "which_is_funnier": "<original|edited|tie>",
 "reject_reason": "<why this should be rejected, or null if it should be kept>"
}}

Note on `obviousness`: an edit that reads as obviously mangled teaches a \
model to spot artifacts rather than to understand joke mechanics. Mark those \
"obvious" so they can be filtered."""


def validate_prompt(original: str, degraded: str, operator: str) -> str:
    d = DEGRADATIONS[operator]
    return VALIDATE_PROMPT.format(
        original=original, degraded=degraded,
        check=d.check_violated, description=d.description,
    )


def apply_validation(ex: DegradationExample, v: dict[str, Any],
                     max_edit_fraction: float = 0.45,
                     allow_obvious: bool = False) -> DegradationExample:
    """Turn a validator response into an accept/reject decision.

    All criteria must hold. The order below is roughly cheapest-signal-first
    so the reject_reason names the most fundamental problem rather than an
    incidental one.
    """
    ex.target_got_worse = bool(v.get("target_got_worse"))
    ex.overall_got_worse = bool(v.get("overall_got_worse"))
    ex.invariants_intact = bool(v.get("invariants_intact"))
    ex.pairwise_original_wins = v.get("which_is_funnier") == "original"
    ex.edit_size = edit_fraction(ex.original, ex.degraded)

    reasons: list[str] = []
    if not v.get("still_reads_as_a_joke", True):
        reasons.append("no longer reads as a joke")
    if not ex.target_got_worse:
        reasons.append("target property did not actually get worse")
    if not ex.overall_got_worse:
        reasons.append("joke did not get worse overall")
    if not ex.invariants_intact:
        cd = v.get("collateral_damage")
        reasons.append(f"collateral damage: {cd}" if cd else "invariants broken")
    if not ex.pairwise_original_wins:
        reasons.append("original did not win the pairwise comparison")
    # Use the length-aware check, not the bare fraction. `is_rewrite` exists
    # precisely because a fixed token-fraction threshold penalises short jokes,
    # where swapping a punchline necessarily touches ~45% of the tokens - and
    # apply_validation was ignoring it and rejecting on the fraction alone.
    if is_rewrite(ex.original, ex.degraded, max_fraction=max_edit_fraction):
        reasons.append(f"edit too large ({ex.edit_size} of tokens changed, and "
                       f"large in absolute terms) - this is a rewrite, not a "
                       f"degradation")
    if not allow_obvious and v.get("obviousness") == "obvious":
        reasons.append("damage is obvious from the text alone - would teach "
                       "artifact-spotting rather than joke mechanics")

    # Free structural check: does the observed drop match the operator's
    # measured cost? A wildly larger drop means the edit did more than its
    # label claims, which makes the label wrong even if everything else
    # looked fine.
    if ex.observed_drop is not None:
        expected = ex.expected_drop
        ex.drop_consistent = abs(ex.observed_drop - expected) <= max(1.0, expected)
        if not ex.drop_consistent:
            reasons.append(
                f"observed drop {ex.observed_drop} inconsistent with the "
                f"operator's measured cost {expected}"
            )

    ex.validated = not reasons
    ex.reject_reason = "; ".join(reasons) or None
    if v.get("reject_reason") and ex.validated:
        # The validator asked for rejection for a reason our checks missed.
        ex.validated = False
        ex.reject_reason = f"validator: {v['reject_reason']}"
    return ex


# ----------------------------------------------------------------- splits

def make_splits(examples: list[DegradationExample],
                hidden_eval_joke_ids: set[str],
                dev_fraction: float = 0.25,
                seed: int = 0) -> dict[str, int]:
    """Assign splits, grouping BY JOKE so no original crosses a boundary.

    `hidden_eval_joke_ids` are the naturally-occurring human-rated contrast
    pairs. They are the only examples with human labels on both sides, which
    makes them the one honest measure of whether any of this works - so they
    are quarantined from everything else, including from the judge's own
    calibration prompt (see `leaked_into_calibration`).
    """
    rng = random.Random(seed)
    by_joke: dict[str, list[DegradationExample]] = {}
    for ex in examples:
        by_joke.setdefault(ex.joke_id, []).append(ex)

    jokes = sorted(by_joke)
    held = [j for j in jokes if j in hidden_eval_joke_ids]
    rest = [j for j in jokes if j not in hidden_eval_joke_ids]
    rng.shuffle(rest)

    n_dev = max(1, int(len(rest) * dev_fraction)) if rest else 0
    dev_jokes = set(rest[:n_dev])

    counts = {"train": 0, "dev": 0, "hidden_eval": 0}
    for joke_id, group in by_joke.items():
        if joke_id in held:
            split = "hidden_eval"
        elif joke_id in dev_jokes:
            split = "dev"
        else:
            split = "train"
        for ex in group:
            ex.split = split
        counts[split] += len(group)
    return counts


def leaked_into_calibration(calibration_ids: Iterable[str],
                            hidden_eval_joke_ids: set[str]) -> list[str]:
    """Ids appearing in BOTH the judge's prompt prefix and the hidden eval.

    This is a real, verified leak in this codebase, not a hypothetical: the
    default calibration selection pulls the highest-signal disagreements,
    and the contrast pairs are among the highest-signal disagreements, so
    they get selected - with their human ratings attached. Any hidden-eval
    number computed without excluding them is measuring recall of the
    prompt.
    """
    return sorted(set(calibration_ids) & hidden_eval_joke_ids)


# ------------------------------------------------------- diagnosis eval

def eval_diagnosis(predictions: list[dict[str, Any]]) -> dict[str, Any]:
    """Score diagnosis, broken out by the cuts that actually matter.

    Overall accuracy hides the thing you need to know. Accuracy on
    `mark_the_pivot` (a fixed marker string) says nothing about whether the
    model understands pivots; accuracy on unseen operators says whether any
    of this generalises. Both are reported separately.
    """
    if not predictions:
        return {"error": "no predictions"}

    def correct(p: dict[str, Any]) -> bool:
        pred = p.get("predicted") or []
        return bool(pred) and pred[0] == p.get("actual")

    total = len(predictions)
    n_correct = sum(1 for p in predictions if correct(p))

    by_op: dict[str, list[bool]] = {}
    for p in predictions:
        by_op.setdefault(p.get("actual", "?"), []).append(correct(p))

    by_severity: dict[str, list[bool]] = {}
    for p in predictions:
        sev = DEGRADATIONS[p["actual"]].severity if p.get("actual") in DEGRADATIONS else "?"
        by_severity.setdefault(sev, []).append(correct(p))

    unseen = [p for p in predictions if p.get("operator_held_out")]
    with_evidence = [p for p in predictions if p.get("evidence")]

    return {
        "n": total,
        "top1_accuracy": round(n_correct / total, 3),
        "by_operator": {
            k: {"n": len(v), "acc": round(sum(v) / len(v), 3)}
            for k, v in sorted(by_op.items())
        },
        "by_severity": {
            k: {"n": len(v), "acc": round(sum(v) / len(v), 3)}
            for k, v in sorted(by_severity.items())
        },
        "unseen_operator_accuracy": (
            round(sum(1 for p in unseen if correct(p)) / len(unseen), 3)
            if unseen else None
        ),
        "n_unseen": len(unseen),
        "evidence_supplied_rate": round(len(with_evidence) / total, 3),
        "note": (
            "top1_accuracy on operators the model has seen is the WEAK "
            "number. unseen_operator_accuracy is the one that says whether "
            "diagnosis generalises rather than memorising degradation "
            "styles. A high overall score with a low unseen score means the "
            "model learned this generator's habits."
        ),
    }


# ---------------------------------------------------------------- io

def write_examples(examples: list[DegradationExample], path: Path) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        for ex in examples:
            fh.write(ex.to_json() + "\n")
    return len(examples)


def read_examples(path: Path) -> list[DegradationExample]:
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            out.append(DegradationExample(**json.loads(line)))
    return out


def acceptance_report(examples: list[DegradationExample]) -> dict[str, Any]:
    """Acceptance rate and WHY things were rejected.

    The rejection breakdown is the point. If most rejections are "damage is
    obvious", the generator is too crude. If most are "target did not get
    worse", the operator definitions are not landing. Those need different
    fixes, and an aggregate acceptance rate tells you neither.
    """
    total = len(examples)
    if not total:
        return {"error": "no examples"}
    accepted = [e for e in examples if e.validated]
    rejected = [e for e in examples if e.validated is False]
    unvalidated = [e for e in examples if e.validated is None]

    reasons: dict[str, int] = {}
    for e in rejected:
        for r in (e.reject_reason or "unknown").split("; "):
            key = r.split(" (")[0].split(":")[0].strip()
            reasons[key] = reasons.get(key, 0) + 1

    accepted_ops: dict[str, int] = {}
    for e in accepted:
        accepted_ops[e.target_failure] = accepted_ops.get(e.target_failure, 0) + 1

    return {
        "total_candidates": total,
        "accepted": len(accepted),
        "rejected": len(rejected),
        "unvalidated": len(unvalidated),
        "acceptance_rate": round(len(accepted) / total, 3),
        "rejection_reasons": dict(sorted(reasons.items(), key=lambda kv: -kv[1])),
        "accepted_by_operator": dict(sorted(accepted_ops.items())),
        "distinct_jokes_accepted": len({e.joke_id for e in accepted}),
        "mean_edit_size": (
            round(sum(e.edit_size for e in accepted if e.edit_size is not None)
                  / max(1, sum(1 for e in accepted if e.edit_size is not None)), 3)
        ),
        "warning": (
            "A low acceptance rate is not automatically good. Filtering out "
            "'obvious' degradations systematically retains subtle ones, so a "
            "harsh filter produces an artificially hard eval distribution. "
            "Report this rate alongside any diagnosis accuracy number."
        ),
    }

# --------------------------------------------------- lane compatibility

# Which kernel moves an operator can meaningfully damage.
#
# THIS EXISTS BECAUSE OF A REAL FAILURE. A generated dataset applied
# `drift_punchline_to_adjacent_theme` to 52 convergence-lane jokes. That
# operator was derived from j205 - a belief-correction joke whose replacement
# punchline was still a punchline, merely aimed at an adjacent theme. A
# convergence joke has no adjacent theme to drift toward: there is the
# convergence or there is nothing. Applying it produced results like
#
#   ORIG: Which Indian city has the tallest girls? SheLong (Shillong).
#   DEGR: Which Indian city has the tallest girls? Probably whichever has
#         the best basketball program.
#
# which is not a drifted punchline but a DELETED MECHANISM - a much larger,
# differently-labelled edit. The label would then be wrong for every one of
# those rows, and no amount of validator strictness catches a wrong label
# that the validator is also told to assume.
CONVERGENCE_MOVES = frozenset({
    "homophone", "polysemy", "artifact_first", "morpheme_truncation",
    "idiom_literalisation", "grammatical_ambiguity",
})
SCENE_MOVES = frozenset({
    "situational_ambiguity", "borrowed_script", "frame_narrowing",
    "reaction_correction", "callback_recontextualization",
})

OPERATOR_LANES: dict[str, frozenset[str]] = {
    # needs a payload with somewhere to drift TO - scene lanes only
    "drift_punchline_to_adjacent_theme": SCENE_MOVES,
    # needs a rival reading to swap toward - scene lanes only
    "make_compatible_not_diagnostic": SCENE_MOVES,
    # needs two or more pre-reveal details. NOT scene-only: convergence jokes
    # can also carry distributed support (j287 plants muslin AND beeswax AND
    # honey, all pointing at beekeeping; j084 plants country-names AND the
    # preschool). Restricting this to scene lanes was wrong, and was caught by
    # running the checker against a hand-built set that was correct.
    "remove_distributed_support": CONVERGENCE_MOVES | SCENE_MOVES,
    # needs at least two characters with orientations
    "break_character_contrast": SCENE_MOVES,
    # needs a semantic bridge to replace with a lexical one - convergence only
    "swap_to_coincidental_convergence": CONVERGENCE_MOVES,
    # needs a two-part convergence to half-plant - convergence only
    "unplant_idiom_half": CONVERGENCE_MOVES,
    # lane-agnostic
    "narrate_resolution": CONVERGENCE_MOVES | SCENE_MOVES,
    "destroy_dominant_reading": CONVERGENCE_MOVES | SCENE_MOVES,
    "discard_setup": CONVERGENCE_MOVES | SCENE_MOVES,
    "pad_non_load_bearing": CONVERGENCE_MOVES | SCENE_MOVES,
    "mark_the_pivot": CONVERGENCE_MOVES | SCENE_MOVES,
}


def operator_applies_to(operator: str, kernel_move: str | None) -> bool:
    """Whether an operator can meaningfully damage a joke of this kernel type.

    Returns True when the kernel move is unknown, so this never blocks a
    joke merely for lacking an origin trace - it only rejects positive
    mismatches.
    """
    if kernel_move is None or operator not in OPERATOR_LANES:
        return True
    return kernel_move in OPERATOR_LANES[operator]


def audit_lane_fit(examples: list[dict], kernel_moves: dict[str, str]
                   ) -> dict[str, Any]:
    """Report operator/lane mismatches across a candidate set."""
    bad: list[dict[str, Any]] = []
    for e in examples:
        km = kernel_moves.get(e.get("joke_id"))
        op = e.get("operator")
        if not operator_applies_to(op, km):
            bad.append({"joke_id": e.get("joke_id"), "operator": op,
                        "kernel_move": km})
    by_op: dict[str, int] = {}
    for b in bad:
        by_op[b["operator"]] = by_op.get(b["operator"], 0) + 1
    return {
        "total": len(examples),
        "mismatched": len(bad),
        "mismatch_rate": round(len(bad) / max(1, len(examples)), 3),
        "by_operator": dict(sorted(by_op.items(), key=lambda kv: -kv[1])),
        "examples": bad[:10],
    }


def surface_uniformity(examples: list[dict]) -> dict[str, Any]:
    """Detect operators whose degradations share one surface signature.

    An operator applied the same way every time teaches the model to match
    that surface form, not to understand the mechanism. Observed: a set
    where 60/60 `narrate_resolution` rows were the original text plus one
    appended explanatory sentence - a signature detectable without reading
    the joke at all.
    """
    from collections import defaultdict
    by_op = defaultdict(list)
    for e in examples:
        by_op[e.get("operator")].append(e)

    out = {}
    for op, group in by_op.items():
        appends = sum(
            1 for e in group
            if e.get("degraded", "").startswith(e.get("original", "").rstrip(". "))
        )
        rate = appends / len(group)
        out[op] = {
            "n": len(group),
            "pure_append_rate": round(rate, 3),
            "risk": ("HIGH - one surface signature, teaches artifact-spotting"
                     if rate > 0.8 else
                     "moderate" if rate > 0.5 else "ok"),
        }
    return out

# ------------------------------------------------- repair type taxonomy

# "Repair" is not one task. Sorting the operators by what a repair actually
# REQUIRES splits them into three groups of very different difficulty, and
# the split predicts something specific about where a model will fail.
#
# This matters for reward design: scoring all repairs on one scale averages
# three different capabilities, and a model that is excellent at one and
# hopeless at another looks mediocre at everything.

SUBTRACTIVE = "subtractive"       # delete the inserted damage
RECONSTRUCTIVE = "reconstructive"  # restore something removed, recoverable from what remains
GENERATIVE = "generative"          # invent a new payoff - this is joke writing

REPAIR_TYPE: dict[str, str] = {
    # Pure deletion. The damage is additive, so the repair is subtraction.
    # A model needs only to LOCATE the inserted material.
    "pad_non_load_bearing": SUBTRACTIVE,
    "mark_the_pivot": SUBTRACTIVE,
    "narrate_resolution": SUBTRACTIVE,
    "destroy_dominant_reading": SUBTRACTIVE,

    # Something was removed, but what was removed is usually RECOVERABLE from
    # the surviving text - typically from the punchline, which still names the
    # convergence the setup no longer supports. Restoring "Popeye" to a joke
    # ending "he sticks it in Olive Oyl" does not require inventing anything;
    # the reference supplies the answer.
    "unplant_idiom_half": RECONSTRUCTIVE,
    "remove_distributed_support": RECONSTRUCTIVE,
    "break_character_contrast": RECONSTRUCTIVE,
    "swap_to_coincidental_convergence": RECONSTRUCTIVE,

    # The payoff itself was replaced. Nothing in the surviving text points at
    # what the right payoff would be, so the model must INVENT a working
    # convergence. This is not repair; it is the generation task that has
    # failed in this project across four approaches and 73 candidates.
    "discard_setup": GENERATIVE,
    "drift_punchline_to_adjacent_theme": GENERATIVE,
    "make_compatible_not_diagnostic": GENERATIVE,
}


def repair_type(operator: str) -> str | None:
    return REPAIR_TYPE.get(operator)


# THE PREDICTION THIS MAKES, stated before any run so it cannot be fitted
# afterwards:
#
#   subtractive repair  >>  reconstructive repair  >>  generative repair
#
# and specifically, generative repair should be close to the project's
# measured generation baseline - roughly one usable output in twenty - rather
# than close to its diagnosis performance.
#
# If that ordering holds, "repair" should be rewarded as three separate
# channels rather than one, and an RL loop should be built on the two that
# work rather than averaged across all three.
#
# If generative repair instead performs near subtractive repair, that is a
# genuinely surprising result and the strongest evidence yet that constrained
# generation - given a broken joke and a named defect - is a fundamentally
# easier task than open generation. That would be the single most useful
# thing this whole pipeline could discover, because it would mean the
# generation problem was never a capability ceiling but a framing problem.


def summarise_repair_types(examples: list[dict]) -> dict[str, Any]:
    """Group a candidate set by what repairing it actually demands."""
    from collections import Counter
    c = Counter(repair_type(e.get("operator")) for e in examples)
    total = sum(c.values()) or 1
    return {
        "counts": {k: v for k, v in c.most_common() if k},
        "shares": {k: round(v / total, 3) for k, v in c.most_common() if k},
        "note": ("Report repair accuracy BROKEN OUT by these three types. A "
                 "single averaged repair score mixes deletion, recovery and "
                 "invention, which are different capabilities - and the "
                 "project's own measured split (diagnoses well, generates "
                 "poorly) predicts they will not move together."),
    }

def eval_repair(results: list[dict[str, Any]]) -> dict[str, Any]:
    """Score repair attempts, BROKEN OUT by repair type.

    `results` rows expect:
        operator, target_restored (bool), beats_degraded (bool),
        edit_fraction (float), blind (bool)

    Repairs are NOT scored against exact match with the original. Degradation
    is not information-preserving - delete the diagnostic clue and the
    information about what it was is gone - so several different repairs can
    be correct. `target_restored` is the judge's call on whether the broken
    check works again, not a string comparison.

    The blind/told split is the diagnostic one: told-what-broke measures
    repair alone, blind measures diagnose-then-repair. A large gap means
    failures are diagnostic; a small gap with low absolute scores means they
    are generative.
    """
    if not results:
        return {"error": "no results"}

    def bucket(rows):
        if not rows:
            return None
        return {
            "n": len(rows),
            "target_restored": round(sum(1 for r in rows if r.get("target_restored")) / len(rows), 3),
            "beats_degraded": round(sum(1 for r in rows if r.get("beats_degraded")) / len(rows), 3),
            "mean_edit": round(sum(r.get("edit_fraction", 0) for r in rows) / len(rows), 3),
        }

    by_type = {}
    for rt in (SUBTRACTIVE, RECONSTRUCTIVE, GENERATIVE):
        rows = [r for r in results if repair_type(r.get("operator")) == rt]
        b = bucket(rows)
        if b:
            by_type[rt] = b

    blind = bucket([r for r in results if r.get("blind")])
    told = bucket([r for r in results if not r.get("blind")])

    order_holds = None
    if all(k in by_type for k in (SUBTRACTIVE, RECONSTRUCTIVE, GENERATIVE)):
        s, r_, g = (by_type[k]["target_restored"]
                    for k in (SUBTRACTIVE, RECONSTRUCTIVE, GENERATIVE))
        order_holds = s >= r_ >= g

    return {
        "n": len(results),
        "overall": bucket(results),
        "by_repair_type": by_type,
        "blind": blind,
        "told_what_broke": told,
        "predicted_order_subtractive_gte_reconstructive_gte_generative": order_holds,
        "note": (
            "If the predicted order holds, reward repair as three channels, "
            "not one. If generative repair scores near subtractive, that is "
            "the surprising result and the most valuable finding available "
            "here - it would mean constrained generation is a fundamentally "
            "easier task than open generation, and that the project's "
            "generation problem was a framing problem rather than a ceiling."
        ),
    }
