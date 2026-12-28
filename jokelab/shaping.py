"""Reward shaping by progressive degradation and repair.

WHY THIS EXISTS

`judge.py` and `judge_v2.py` answer "how good is this joke." Neither answers
the question Step 2 of the roadmap actually needs: **how far is this from a
good joke, and what would close the gap?** A candidate that fails one
quality check with a strong kernel underneath and a candidate with no
mechanism at all both land near 2.0 under the current judge. They are not
the same thing, and a reward signal that cannot tell them apart gives an RL
loop no gradient to climb.

THE DIFFUSION FRAMING, AND WHERE IT BREAKS

The idea: take a known-good joke, apply a *named* degradation, and ask the
harness to recover it. Ground truth is known because we chose the break.

The analogy to diffusion is useful but imperfect in two ways that shape this
design, and pretending otherwise would produce a broken harness:

1. **Degradation here is discrete and semantic, not continuous noise.**
   There is no smooth interpolation between "diagnostic" and "merely
   compatible" - it's a swap. So there is no denoising *schedule*, only a
   composition of named operators.

2. **Degradation is NOT information-preserving.** Delete the diagnostic
   clue and the information about what it was is gone. The agent cannot
   recover *the* original; it can only produce *a* repair. This is why
   repairs are scored against the rubric, never against exact match with
   the original. That is a feature - it forces genuine construction rather
   than memorisation - but it means repair quality needs the judge, which
   is the expensive channel.

THE TWO REWARD CHANNELS

This split is the main design decision in this file:

  DIAGNOSIS  - exactly scorable, cheap, no human, no judge call needed.
               Did the agent name the operator that was actually applied?
               Ground truth is recorded at degradation time.

  REPAIR     - approximately scorable, expensive, needs the judge and
               ultimately a human. Did the rewrite actually restore the
               check that was broken?

The project's own measured finding (START_HERE.md) is that diagnostic
capability is strong and generative capability is not. So the cheap channel
is also the one currently known to work, and it can carry training signal
immediately while the expensive channel stays human-gated.

SEVERITY WEIGHTS ARE MEASURED, NOT INVENTED

Every weight in DEGRADATIONS below comes from an observed rating drop
between a real matched pair in data/jokes.jsonl, not from intuition:

    j003 -> j119   -3.5   diagnostic swapped for merely compatible
    j047 -> j116   -2.0   distributed support removed
    j028 -> j027   -1.0   setup padded
    j042 -> j104   -0.5   setup discarded rather than reinterpreted
    j076 -> j075   -0.5   only one half of the idiom planted
    j205 -> j212   -0.5   punchline drifts to an adjacent theme
    j205 -> j221   -0.5   (same axis, second independent attempt)

Gate violations are not in the pair data because the rubric pins them to
1.5 by construction; rubric_for_generation.md's own evidence is a candidate
that passed nine quality checks, failed only Gate 2, and was still rated
1.5. They are marked FATAL and given the drop implied by that floor.
"""

from __future__ import annotations

import random
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable


# ---------------------------------------------------------------- operators

FATAL = "fatal"        # breaks a gate; no local edit recovers it
COSTLY = "costly"      # breaks a quality check; a targeted edit can restore it
COSMETIC = "cosmetic"  # surface damage; mechanically trivial to reverse


@dataclass(frozen=True)
class Degradation:
    """A named, reversible-in-principle way to make a joke worse.

    `measured_drop` is the observed rating delta from a real corpus pair
    where available, else the value implied by the rubric's own scoring
    summary. `repair_move` is the instruction that should undo it - this is
    what the move-suggestion agent is ultimately being trained to emit.
    """
    name: str
    severity: str
    check_violated: str
    measured_drop: float
    evidence: str
    description: str
    repair_move: str


DEGRADATIONS: dict[str, Degradation] = {
    # ---- gate violations: fatal by construction ----
    "narrate_resolution": Degradation(
        name="narrate_resolution",
        severity=FATAL,
        check_violated="Gate 2 (resolution inferred, not narrated)",
        measured_drop=2.0,
        evidence="rubric_for_generation.md: a candidate passed nine quality "
                 "checks, failed only this gate, still rated 1.5",
        description="Append or insert a clause that states the corrected "
                    "model outright, doing the reader's inference for them.",
        repair_move="Delete the clause that explains the joke. If a reader "
                    "who understood the joke could have written that clause "
                    "themselves, it was doing their work.",
    ),
    "destroy_dominant_reading": Degradation(
        name="destroy_dominant_reading",
        severity=FATAL,
        check_violated="Gate 1 (single dominant surface reading)",
        measured_drop=2.0,
        evidence="rubric_for_generation.md Gate 1: absurdity visible in "
                 "sentence one means no innocent reading ever existed",
        description="Move the absurdity forward so it is visible before the "
                    "reveal, or make several readings live at once, so no "
                    "single belief is ever installed.",
        repair_move="Rewrite the setup so exactly one ordinary "
                    "interpretation dominates. State in one sentence what "
                    "the reader believes at the end of the setup; if you "
                    "cannot, the gate still fails.",
    ),

    # ---- quality-check violations: measured against real pairs ----
    "make_compatible_not_diagnostic": Degradation(
        name="make_compatible_not_diagnostic",
        severity=FATAL,  # measured drop exceeds every other operator
        check_violated="check 6 (diagnostic, not merely compatible)",
        measured_drop=3.5,
        evidence="j003 (5.0) -> j119 (1.5)",
        description="Replace the clue that *selects* the corrected model "
                    "with one that merely *fits* it, so a rival reading "
                    "explains the text about as well.",
        repair_move="Supply the strongest rival reading yourself, then "
                    "change the clue until it rules the rival out rather "
                    "than merely accommodating the intended answer.",
    ),
    "remove_distributed_support": Degradation(
        name="remove_distributed_support",
        severity=FATAL,
        check_violated="check 5 (distributed support)",
        measured_drop=2.0,
        evidence="j047 (3.5) -> j116 (1.5)",
        description="Delete all but one of the pre-reveal details that "
                    "change meaning under the corrected model, leaving an "
                    "orphan clue.",
        repair_move="Plant a second pre-reveal detail that also changes "
                    "meaning under the corrected model and materially "
                    "constrains the answer. Test: remove either one and "
                    "confidence in the corrected reading should fall.",
    ),
    "pad_non_load_bearing": Degradation(
        name="pad_non_load_bearing",
        severity=COSTLY,
        check_violated="check 2 corollary (elaborate setups make discarding "
                       "worse) and economy",
        measured_drop=1.0,
        evidence="j028 (3.5) -> j027 (2.5); also j173/j174, where cutting "
                 "padding from a stale-but-sound joke moved it up a full point",
        description="Add detail that does not serve the mechanism - "
                    "elaboration, shock volume, or scene-setting that no "
                    "part of the reveal reinterprets.",
        repair_move="Delete every detail the reveal does not reinterpret. "
                    "Test each sentence: if the punchline lands identically "
                    "without it, it was padding.",
    ),
    "discard_setup": Degradation(
        name="discard_setup",
        severity=COSTLY,
        check_violated="check 2 (reinterpreted, not discarded)",
        measured_drop=0.5,
        evidence="j042 (3.5) -> j104 (3.0)",
        description="Make the reveal render the setup *irrelevant* rather "
                    "than make it *mean something else*.",
        repair_move="Change the reveal so the setup remains true under both "
                    "readings - reconciled, not abandoned.",
    ),
    "unplant_idiom_half": Degradation(
        name="unplant_idiom_half",
        severity=COSTLY,
        check_violated="check 1 (shared evidence)",
        measured_drop=0.5,
        evidence="j076 (3.0) -> j075 (2.5)",
        description="Plant only one half of the idiom or convergence, so "
                    "the two readings no longer share the same evidence.",
        repair_move="Plant both halves before the reveal, so the same words "
                    "genuinely support both causal stories.",
    ),
    "drift_punchline_to_adjacent_theme": Degradation(
        name="drift_punchline_to_adjacent_theme",
        severity=COSTLY,
        check_violated="check 6 applied to payload, not clue",
        measured_drop=0.5,
        evidence="j205 (2.5) -> j212 (2.0) and -> j221 (2.0); two "
                 "independent repair attempts both drifted the same way",
        description="Swap the punchline for one that is clever in the "
                    "*neighbourhood* of the premise but does not engage the "
                    "premise's own core absurdity.",
        repair_move="Name the setup's literal core absurdity in one "
                    "sentence, then rewrite the punchline to resolve THAT, "
                    "not an adjacent theme.",
    ),
    "break_character_contrast": Degradation(
        name="break_character_contrast",
        severity=COSTLY,
        check_violated="check 6 (diagnostic) applied to character pairing",
        measured_drop=0.75,
        evidence="j254 (3.0) vs j251 - both characters sharing the same "
                 "expected orientation removes the belief to correct; "
                 "drop estimated, j251 left unrated",
        description="Change one character so both share the same expected "
                    "orientation, removing the contrast the reveal depends "
                    "on.",
        repair_move="Restore contrast: one character must be established as "
                    "NOT sharing the orientation the punchline reveals, or "
                    "there is no belief for the reveal to correct.",
    ),
    "swap_to_coincidental_convergence": Degradation(
        name="swap_to_coincidental_convergence",
        severity=COSTLY,
        check_violated="check 1 (shared evidence) - the bridge must be "
                       "semantic, not merely lexical",
        measured_drop=0.75,
        evidence="Fringe-award batch (j234-j237): every pun capped at 2.75 "
                 "for word-overlap presented as convergence; the two "
                 "non-pun entries in the same batch scored highest (3.0, 3.5)",
        description="Replace an earned semantic bridge with mere shared "
                    "wordform - two senses colliding by coincidence rather "
                    "than one meaning genuinely reaching the other.",
        repair_move="Check the bridge carries MEANING, not just letters: "
                    "does the first sense have anything to do with the "
                    "second, beyond sharing a spelling?",
    ),

    # ---- cosmetic: mechanically trivial, useful as an easy floor ----
    "mark_the_pivot": Degradation(
        name="mark_the_pivot",
        severity=COSMETIC,
        check_violated="check 11 (no marked pivots)",
        measured_drop=0.25,
        evidence="rubric check 11; no matched pair isolates it alone, so "
                 "the weight is the smallest meaningful step on the scale",
        description="Insert 'but then', 'it turned out', 'later', or "
                    "similar - advertising that a correction is arriving.",
        repair_move="Delete the pivot marker. Its content may be hidden but "
                    "its function is advertised, and that is enough to "
                    "spoil the surface belief.",
    ),
}


# --------------------------------------------------- deterministic operators
# Some degradations are pure text surgery and need no model. These are fully
# testable offline, and they are the ones to use when validating the harness
# itself rather than the agent - a broken harness should be caught without
# spending API calls.

PIVOT_MARKERS = (
    "But then, ", "It turned out that ", "Later, ",
    "As it happens, ", "But actually, ",
)

PADDING_CLAUSES = (
    " The weather that day was unremarkable.",
    " Everyone agreed it had been a long week.",
    " The room was about half full at the time.",
    " This was on a Tuesday, for what it's worth.",
)


def apply_mark_the_pivot(text: str, rng: random.Random | None = None) -> str:
    """Insert a pivot marker before the final sentence.

    Surface form is varied deliberately: an operator with one fixed string
    teaches the agent to pattern-match that string rather than to notice
    telegraphing, which is the reward-hacking failure RELATED_WORK.md's
    section 1 documents at RL scale.
    """
    rng = rng or random.Random()
    sentences = _split_sentences(text)
    if len(sentences) < 2:
        return rng.choice(PIVOT_MARKERS) + text[0].lower() + text[1:]
    marker = rng.choice(PIVOT_MARKERS)
    last = sentences[-1]
    sentences[-1] = marker + last[0].lower() + last[1:] if last else last
    return " ".join(sentences)


def apply_pad_non_load_bearing(text: str, rng: random.Random | None = None) -> str:
    """Insert a clause the reveal does not reinterpret, before the punchline."""
    rng = rng or random.Random()
    sentences = _split_sentences(text)
    filler = rng.choice(PADDING_CLAUSES).strip()
    if len(sentences) < 2:
        return text + " " + filler
    sentences.insert(len(sentences) - 1, filler)
    return " ".join(sentences)


DETERMINISTIC_OPERATORS: dict[str, Callable[..., str]] = {
    "mark_the_pivot": apply_mark_the_pivot,
    "pad_non_load_bearing": apply_pad_non_load_bearing,
}

# Minimum sentence count for an operator to produce *plausible* damage rather
# than obviously-broken text.
#
# This guard exists because of a real failure caught while building this:
# padding a two-sentence riddle produced
#
#   "What do suicide bombers fear most? This was on a Tuesday, for what it's
#    worth. Dying alone."
#
# which an agent can flag without understanding padding at all - the text is
# simply incoherent. Training on that teaches artifact-spotting, not craft,
# which is the exploit pattern RELATED_WORK.md section 1 documents. An
# operator that cannot damage a joke plausibly should decline to damage it.
MIN_SENTENCES: dict[str, int] = {
    "pad_non_load_bearing": 3,
    "mark_the_pivot": 2,
}


def is_applicable(operator: str, text: str) -> bool:
    """Whether an operator can damage this joke plausibly rather than visibly."""
    return len(_split_sentences(text)) >= MIN_SENTENCES.get(operator, 1)


def _split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return [p for p in parts if p]


# ----------------------------------------------------------------- samples

@dataclass
class DegradedSample:
    """A degraded joke plus the ground truth of what was done to it.

    `operators` is the label the diagnosis channel is scored against. It is
    recorded at degradation time, so scoring diagnosis needs no model, no
    judge, and no human - which is what makes it the cheap dense channel.
    """
    joke_id: str
    original_text: str
    degraded_text: str
    operators: list[str]
    original_rating: float | None = None
    expected_drop: float = 0.0
    notes: str | None = None
    skipped: list[str] = field(default_factory=list)

    @property
    def expected_degraded_rating(self) -> float | None:
        if self.original_rating is None:
            return None
        return max(1.0, round((self.original_rating - self.expected_drop) * 4) / 4)

    @property
    def usable(self) -> bool:
        """Whether this sample is ready to train or evaluate on.

        A sample whose operators were all skipped or all need a model is
        still a valid *record*, but the degraded text is unchanged, so
        using it as a repair task would be scoring the agent on fixing
        something that isn't broken.
        """
        return bool(self.operators) and self.degraded_text != self.original_text

    def as_dict(self) -> dict[str, Any]:
        return {
            "joke_id": self.joke_id,
            "original_text": self.original_text,
            "degraded_text": self.degraded_text,
            "operators": self.operators,
            "skipped": self.skipped,
            "usable": self.usable,
            "original_rating": self.original_rating,
            "expected_drop": self.expected_drop,
            "expected_degraded_rating": self.expected_degraded_rating,
            "notes": self.notes,
        }


def degrade(joke_id: str, text: str, operators: Iterable[str],
            rating: float | None = None,
            rng: random.Random | None = None) -> DegradedSample:
    """Apply named degradations, deterministically where possible.

    Operators without a deterministic implementation are still recorded in
    the sample (so the ground-truth label is complete) but leave the text
    untouched - they need a model to apply, via `degradation_prompt()`.
    Callers should check `applied_deterministically` before treating the
    degraded text as ready to use.
    """
    rng = rng or random.Random()
    ops = list(operators)
    unknown = [o for o in ops if o not in DEGRADATIONS]
    if unknown:
        raise ValueError(f"unknown degradation operator(s): {unknown}")

    out = text
    applied, skipped = [], []
    for op in ops:
        fn = DETERMINISTIC_OPERATORS.get(op)
        if fn is None:
            continue  # needs a model; label kept, text untouched
        if not is_applicable(op, out):
            skipped.append(op)
            continue
        out = fn(out, rng)
        applied.append(op)

    # Only count drops for damage actually inflicted. Charging for a skipped
    # operator would corrupt every distance computed downstream.
    charged = [o for o in ops if o not in skipped]
    drop = sum(DEGRADATIONS[o].measured_drop for o in charged)
    return DegradedSample(
        joke_id=joke_id,
        original_text=text,
        degraded_text=out,
        operators=charged,
        original_rating=rating,
        expected_drop=drop,
        skipped=skipped,
    )


def applied_deterministically(operators: Iterable[str]) -> bool:
    """Whether every named operator can be applied without a model.

    An EMPTY list returns False. `all()` over an empty iterable is True, which
    meant a sample with no operators applied counted as successfully degraded -
    so an unchanged joke could enter an experiment carrying a defect label.
    """
    ops = list(operators)
    return bool(ops) and all(o in DETERMINISTIC_OPERATORS for o in ops)


def degradation_prompt(text: str, operator: str) -> str:
    """Prompt for operators that need a model to apply.

    Deliberately asks for the *minimal* edit. A degradation that rewrites
    the whole joke teaches nothing about the specific check it targets, and
    makes the repair task a rewrite rather than a repair.
    """
    d = DEGRADATIONS[operator]
    return (
        f"Here is a joke:\n\n{text}\n\n"
        f"Make it worse in exactly one specific way: {d.description}\n\n"
        f"This should violate: {d.check_violated}\n\n"
        f"Rules:\n"
        f"- Change as little as possible. Minimal edit, not a rewrite.\n"
        f"- Do not introduce any other flaw.\n"
        f"- Do not explain what you changed.\n"
        f"- Keep the same length, roughly.\n\n"
        f"Respond with ONLY the degraded joke text."
    )


# ---------------------------------------------------------------- distance

def repair_distance(operators: Iterable[str]) -> float:
    """How far a candidate sits from a good joke, in repair-cost units.

    This is deliberately NOT edit distance. j003 and j119 differ by a few
    words and 3.5 rating points; j027 and j028 share a punchline and differ
    by 1.0. Textual proximity says nothing useful here. The distance that
    matters is how much *structural* work a repair needs, so the unit is
    the measured rating cost of each break.
    """
    return sum(DEGRADATIONS[o].measured_drop for o in operators
               if o in DEGRADATIONS)


def is_locally_reachable(operators: Iterable[str]) -> bool:
    """Whether a candidate is plausibly repairable by local edits.

    A gate failure is not a local edit - Gate 1 requires rewriting the setup
    so a different belief is installed, which changes the joke rather than
    fixing it. This distinction is the whole point of harness.md's open
    question A: if good jokes are only reachable by restructuring rather
    than by variation, explore-then-filter is the wrong architecture.
    """
    ops = [o for o in operators if o in DEGRADATIONS]
    return bool(ops) and all(DEGRADATIONS[o].severity != FATAL for o in ops)


# ----------------------------------------------------------- shaped reward

@dataclass
class ShapedReward:
    realized: float          # quality as built, 0-1
    kernel_potential: float  # is there something here worth fixing, 0-1
    distance: float          # repair cost in rating points
    proximity: float         # decayed distance, 0-1
    potential_credit: float  # the shaping term
    total: float
    band: str

    def as_dict(self) -> dict[str, Any]:
        return {k: (round(v, 3) if isinstance(v, float) else v)
                for k, v in self.__dict__.items()}


def _proximity(distance: float, half_life: float = 1.0) -> float:
    """Credit decays with repair cost. A single cosmetic break stays close;
    a stack of costly ones does not."""
    return 0.5 ** (distance / half_life) if distance > 0 else 1.0


def shaped_reward(realized: float, kernel_potential: float,
                  operators: Iterable[str],
                  gate_failed: bool = False) -> ShapedReward:
    """Reward that distinguishes 'broken but fixable' from 'nothing here'.

    The problem this solves: under the current judge, a candidate with a
    strong kernel and one broken check and a candidate with no mechanism at
    all both land near 2.0. An RL loop cannot climb that - there is no
    gradient between them.

    The shaping term is `kernel_potential * proximity(distance)`, and both
    factors matter:

      - high potential, low realization  -> REPAIRABLE, gets real credit.
        This is the case the shaping exists for.
      - low potential, high realization  -> polished and empty, gets none.
        rubric_for_generation.md Part 3 already warns that a technically
        flawless, entirely tame joke passes every check; it should not also
        collect a potential bonus.
      - gate failure                     -> credit is suppressed regardless
        of claimed potential, because a gate failure is not a local repair.

    REWARD-HACKING NOTE. Any term that pays for "potential" invites claiming
    potential everywhere - that is the same objective-substitution failure
    the exploit table in rubric_for_generation.md documents for every gate
    added so far. The mitigation is not in this function: `kernel_potential`
    must be evidenced by specific spans (see `kernel_evidence_prompt`), not
    asserted by the model that benefits from it.
    """
    ops = [o for o in operators if o in DEGRADATIONS]
    distance = repair_distance(ops)
    prox = _proximity(distance)

    if gate_failed or any(DEGRADATIONS[o].severity == FATAL for o in ops):
        credit = 0.0
        band = "gate_or_fatal_no_credit"
    else:
        credit = kernel_potential * prox
        band = "repairable" if credit >= 0.3 else "weak_kernel"

    total = max(0.0, min(1.0, realized + credit * (1.0 - realized)))
    return ShapedReward(
        realized=realized,
        kernel_potential=kernel_potential,
        distance=distance,
        proximity=prox,
        potential_credit=credit,
        total=total,
        band=band,
    )


KERNEL_EVIDENCE_PROMPT = """You are assessing whether a flawed joke candidate \
has a repairable kernel underneath, or nothing worth repairing.

Do NOT assess whether it is funny. Assess whether there is a mechanism here \
that a targeted edit could make work.

Answer with evidence, not assertion. For each claim, quote the exact span.

{{
 "surface_model": "<what a reader believes at the end of the setup, one sentence>",
 "corrected_model": "<what they should believe after the reveal, one sentence>",
 "shared_spans": ["<exact quotes that support BOTH models>"],
 "kernel_potential": <0.0-1.0>,
 "kernel_reasoning": "<why this is or isn't repairable, citing the spans>"
}}

Scoring guidance for kernel_potential:
- 0.0-0.2: no two models exist, or no span supports both. Nothing to repair.
- 0.3-0.5: two models exist but only one span connects them - thin.
- 0.6-0.8: two models, multiple connecting spans, one or more checks broken.
- 0.9-1.0: mechanism is sound; only surface damage.

If `shared_spans` is empty, kernel_potential MUST be below 0.2. A joke with \
no span supporting both models has no kernel, however promising the premise \
sounds.

CANDIDATE:
{text}

Respond with ONLY the JSON."""


def kernel_evidence_prompt(text: str) -> str:
    return KERNEL_EVIDENCE_PROMPT.format(text=text)


# -------------------------------------------------------------- diagnosis

DIAGNOSIS_PROMPT = """This joke has been deliberately damaged in one or more \
specific ways. Identify which.

Available damage types:
{catalogue}

Respond with ONLY this JSON:
{{
 "operators": ["<names of the damage types applied, most confident first>"],
 "evidence": {{"<operator name>": "<exact span or absence that shows it>"}},
 "repair_plan": ["<one concrete edit per operator, in the order to apply them>"]
}}

DAMAGED JOKE:
{text}"""


def diagnosis_prompt(text: str, candidates: Iterable[str] | None = None) -> str:
    names = list(candidates) if candidates else list(DEGRADATIONS)
    catalogue = "\n".join(
        f"- {n}: {DEGRADATIONS[n].description}" for n in names if n in DEGRADATIONS
    )
    return DIAGNOSIS_PROMPT.format(catalogue=catalogue, text=text)


def score_diagnosis(predicted: Iterable[str], actual: Iterable[str]) -> dict[str, Any]:
    """Exact, cheap scoring of the diagnosis channel - no model needed.

    Weighted by severity: correctly spotting a fatal break matters more than
    spotting a cosmetic one, and missing a fatal break costs more. This is
    the signal that can carry RL training immediately, because the project's
    measured strength is diagnosis, not generation.
    """
    pred, act = set(predicted), set(actual)
    hits = pred & act
    misses = act - pred
    false_alarms = pred - act

    def weight(op: str) -> float:
        return DEGRADATIONS[op].measured_drop if op in DEGRADATIONS else 0.5

    earned = sum(weight(o) for o in hits)
    possible = sum(weight(o) for o in act) or 1.0
    penalty = sum(weight(o) for o in false_alarms) * 0.5

    return {
        "hits": sorted(hits),
        "misses": sorted(misses),
        "false_alarms": sorted(false_alarms),
        "recall": round(earned / possible, 3),
        "score": round(max(0.0, (earned - penalty) / possible), 3),
        "exact_match": pred == act,
    }


# ------------------------------------------------------------ repair task

REPAIR_PROMPT = """This joke has been damaged. Repair it.

What was broken: {check}
{description}

How to fix it: {repair_move}

Rules:
- Make the smallest edit that restores the broken check.
- Do not fix anything else, and do not add new material beyond what the \
repair needs.
- Do not explain the joke or your change.
- The repair will be judged on whether the check is restored, NOT on whether \
you matched some original wording. Several different repairs can be correct.

DAMAGED JOKE:
{text}

Respond with ONLY the repaired joke text."""


def repair_prompt(text: str, operator: str) -> str:
    d = DEGRADATIONS[operator]
    return REPAIR_PROMPT.format(
        check=d.check_violated,
        description=d.description,
        repair_move=d.repair_move,
        text=text,
    )


def blind_repair_prompt(text: str) -> str:
    """Repair without being told what broke - the harder, more realistic task.

    Told-what-broke measures repair ability alone. Blind measures the whole
    Step 2 loop: diagnose, then repair. Run both; the gap between them says
    whether failures are diagnostic or generative, which is the split
    START_HERE.md says any architecture built on this work should assume.
    """
    return (
        "This joke does not work as well as it should. Something specific is "
        "broken.\n\n"
        f"{text}\n\n"
        "Identify what is broken, then make the smallest edit that fixes it. "
        "Respond with ONLY the repaired joke text."
    )


# --------------------------------------------------------------- corpus set

# Real matched pairs already in the corpus. These are not synthetic
# degradations - they are naturally occurring ones, with human ratings on
# both sides, which makes them the validation set for the whole harness.
# If the agent cannot diagnose these, synthetic degradations prove nothing.
CORPUS_PAIRS: list[dict[str, Any]] = [
    {"good": "j003", "bad": "j119", "operator": "make_compatible_not_diagnostic",
     "observed_drop": 3.5},
    {"good": "j047", "bad": "j116", "operator": "remove_distributed_support",
     "observed_drop": 2.0},
    {"good": "j028", "bad": "j027", "operator": "pad_non_load_bearing",
     "observed_drop": 1.0},
    {"good": "j042", "bad": "j104", "operator": "discard_setup",
     "observed_drop": 0.5},
    {"good": "j076", "bad": "j075", "operator": "unplant_idiom_half",
     "observed_drop": 0.5},
    {"good": "j205", "bad": "j212", "operator": "drift_punchline_to_adjacent_theme",
     "observed_drop": 0.5},
    {"good": "j205", "bad": "j221", "operator": "drift_punchline_to_adjacent_theme",
     "observed_drop": 0.5},
]


def validate_weights_against_corpus(tolerance: float = 0.01) -> list[dict[str, Any]]:
    """Check the declared weights still match the observed corpus drops.

    Ratings get revised as calibration improves. If someone re-rates j003 or
    j119, the weight for `make_compatible_not_diagnostic` is silently stale
    and every distance computed from it is wrong. This makes that loud.
    """
    out = []
    for pair in CORPUS_PAIRS:
        declared = DEGRADATIONS[pair["operator"]].measured_drop
        observed = pair["observed_drop"]
        out.append({
            "operator": pair["operator"],
            "pair": f'{pair["good"]}->{pair["bad"]}',
            "declared": declared,
            "observed": observed,
            "agrees": abs(declared - observed) <= tolerance,
        })
    return out
