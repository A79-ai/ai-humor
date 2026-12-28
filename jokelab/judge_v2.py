"""Judge v2 — fine-grained discrimination in the 3.0-4.5 band.

WHY THIS EXISTS

judge.py (v1) asks one model call to produce one holistic 1-5 number. Measured
behaviour (README.md, harness.md, rubric_for_generation.md appendix):

    * floor detection: 0 false negatives across 28+ blind calls. Reliable.
    * ceiling / mid-band: precision at 4+ is 1/5 to 1/7. Not reliable.

The rubric this project already wrote (rubric_for_generation.md, Part 3) says
*why*: validity and magnitude are multiplicative, magnitude decomposes into
four sub-dimensions with very different predictive weight (valence flip and
stakes change r~=0.73; agent change r~=0.43; domain distance r~=0.47), and
"do not average" is stated explicitly. A single holistic call is exactly the
averaging move the rubric warns against — it asks a model to silently run a
piecewise, weighted, gated computation in its head and hand back one number.
Nothing forces the piecewise structure to actually happen.

v2 does not add rubric text. It moves the arithmetic out of the model and
into code, and replaces "guess a number" with "compare two things" for the
step that research and this project's own notes (harness.md, "the route runs
through preference data, not more rubric text") agree LLM judges are
actually good at.

THREE CHANGES

1. LANE CLASSIFICATION FIRST. Magnitude scoring only means something for
   belief-correction / scene jokes. One-line convergence jokes (j001 "dying
   alone", j021 "Chini Kam") rate 5 with near-zero scene magnitude — the
   rubric says so explicitly (Part 3 caveat) — and a magnitude-blind scorer
   would punish them. Route by lane before scoring.

2. DECOMPOSED, NOT HOLISTIC. The model reports sub-scores (quality-check
   tally, four magnitude dimensions, or hinge precision for convergence
   jokes) as separate small judgments. `score_from_components()` below does
   the weighted, piecewise, gated arithmetic deterministically, encoding the
   rubric's own scoring-summary table instead of trusting a model to.

3. PAIRWISE TOURNAMENT FOR FINAL PLACEMENT. The deterministic score gives a
   band (roughly quarter-point resolution). Ranking a batch against itself,
   plus a small set of FIXED ANCHOR JOKES with known human ratings mixed into
   every tournament, gives the fine placement within a band. Comparative
   judgment is the well-established strength; absolute judgment on a 9-point
   scale is the well-established weakness. Bradley-Terry turns win/loss
   counts into a continuous strength, and the anchors turn strength into a
   calibrated rating.

WHAT THIS DOES NOT DO

It does not replace v1's gate check, which is proven reliable — see
`GATE_INSTRUCTION` below, lifted essentially unchanged. It does not require a
fine-tuned model or preference dataset; that remains the longer-term path
noted in harness.md. This is the cheap, buildable-now step: force the
decomposition the rubric already specifies, and use comparison instead of
absolute scoring where comparison is known to work better.
"""

from __future__ import annotations

import itertools
import json
import re
from dataclasses import dataclass, field
from typing import Any, Iterable

# --------------------------------------------------------------------------
# Prompts
# --------------------------------------------------------------------------

GATE_INSTRUCTION = """Evaluate exactly two gates, independently, before \
anything else.

GATE 1 - single dominant surface reading: does the setup install ONE \
ordinary belief a reader commits to without examining it? Fails if several \
readings are live at once, if the absurdity is visible in sentence one, or \
if the setup is a scene with no specific expectation.

GATE 2 - resolution inferred, not narrated: does the reader perform the \
repair, or does the text perform it for them? Fails if a character explains \
the true situation, the punchline names the motive/mechanism, or the final \
clause tells you how to read the preceding one.

Respond with ONLY this JSON:
{"gate1_pass": <bool>, "gate2_pass": <bool>, "gate_reasoning": "<1-2 sentences>"}"""


LANE_INSTRUCTION = """Classify this candidate into exactly one lane:

"belief_correction" - a surface model, a correcting fact, a repair. Most \
scene-based jokes.
"convergence" - a single word, idiom, or short phrase carries two true \
meanings at once; the pleasure is precision, not a scene ("dying alone", \
"Chini Kam", "bad conductor"). No scene to reinterpret.
"conceit" - one incongruous premise extended with internal consistency; the \
pleasure is the extension, not a correction.
"callback_recontextualization" - two or more fixed phrases are collected \
verbatim from different contexts, then repeated verbatim in a new, \
mismatched context. Nothing changes MEANING the way a belief-correction \
reveal does - the phrases stay the same, only the surrounding context \
changes. This is usually a weak construction (confirmed finding, not a \
guess: this lane rarely scores above 2.0, occasionally reaches ~2.75 with \
unusually strong execution, essentially never higher) - classify honestly \
into this lane even though it will cap the score, rather than stretching it \
into belief_correction to avoid the cap.

Respond with ONLY this JSON:
{"lane": "<belief_correction|convergence|conceit|callback_recontextualization>", "lane_reasoning": "<1 sentence>"}"""


QUALITY_CHECKS = (
    # (key, weight, description) - weight 2 = one of the four checks the
    # rubric's own appendix repeatedly names as the actual discriminator on
    # near-miss corpus items (j116, j119, j054).
    ("shared_evidence", 2, "same words/behaviour genuinely support both stories"),
    ("reinterpreted_not_discarded", 2, "reveal makes setup mean something else, not irrelevant"),
    ("checksum_not_missing_chapter", 1, "reveal selects among installed structure, doesn't import new"),
    ("closed_world", 1, "every essential entity in the corrected model is already on stage"),
    ("distributed_support", 2, "at least two pre-reveal details change meaning"),
    ("diagnostic_not_compatible", 2, "clue selects the answer over its best rival, not merely fits"),
    ("setup_does_its_own_job", 1, "insult insults, compliment compliments, question is askable"),
    ("natural_scene", 1, "reads as something a person would recount for its own reasons"),
    ("dual_coherence_event_order", 1, "both models explain who-acts-when and why nobody exposes early"),
    ("specificity_corridor", 1, "hinge vague, scene specific - not forecast, not invented"),
    ("no_marked_pivots", 1, "no 'then/but/later/it turned out' announcing a turn"),
    ("punch_direction_warranted", 1, "target has less power than teller and earned it"),
)
_QUALITY_WEIGHT_TOTAL = sum(w for _, w, _ in QUALITY_CHECKS)

MAGNITUDE_DIMENSIONS = (
    # (key, weight) - weight is the correlation coefficient from
    # rubric_for_generation.md Part 3, used directly rather than re-derived.
    ("valence_flip", 0.73),
    ("stakes_change", 0.73),
    ("agent_change", 0.43),
    ("domain_distance", 0.47),
)
_MAG_WEIGHT_TOTAL = sum(w for _, w in MAGNITUDE_DIMENSIONS)


def _quality_json_fields() -> str:
    return ",\n ".join(f'"{k}": <true|false>' for k, _, _ in QUALITY_CHECKS)


def _magnitude_json_fields() -> str:
    return ",\n ".join(f'"{k}": <0-3>' for k, _ in MAGNITUDE_DIMENSIONS)


SCENE_SCORING_INSTRUCTION = f"""Score this belief-correction candidate on \
two SEPARATE groups. Do not combine them yourself - report each sub-score \
independently and honestly, even if that feels like it's fighting itself.

GROUP A - quality checks (true = clean pass, false = fails or is marginal):
{{
 {_quality_json_fields()}
}}

GROUP B - magnitude (0 = no change, 3 = maximum change), measuring the gap \
between the surface model and the corrected model:
{{
 {_magnitude_json_fields()}
}}
valence_flip: does the emotional register invert (tender->grotesque, \
devotion->resentment)?
stakes_change: does what is at risk change (trivial->trivial vs \
mundane->death/taboo)?
agent_change: does who-did-what change (witness->perpetrator)?
domain_distance: how far apart are the two frames?

Also answer the COST questions. Every other check asks whether the reader's \
READING changed; these ask whether the change is worth anything to them, \
which is what separates a clean joke from a funny one.

 "cost_reader_implicated": <bool> - did the reader BUILD the wrong frame \
themselves, and would they rather they had not?
 "cost_norm_violated": <bool> - does the corrected frame violate a norm, a \
dignity, or a proportion?
 "cost_true_claim": <bool> - is the corrected frame a claim about the world \
that outlives the joke?
 "cost_evidence": "<one sentence: what does the reader GIVE UP when the first \
frame is taken away? If nothing, say so plainly>"

If all three are false the candidate caps at 2.75 however clean it is. Note \
that cost is NOT darkness and NOT frame distance - "meeting someone in \
secret" resolving to "church" is a genuine frame replacement that costs the \
reader nothing.

Also answer: "would_anyone_repeat_it": <bool> - state the corrected model in \
one flat sentence privately, then answer whether a reader would actually \
repeat that line.

Respond with ONLY this JSON (flatten both groups plus the repeat check into \
one object, plus "notes"):
{{{_quality_json_fields()},
 {_magnitude_json_fields()},
 "cost_reader_implicated": <true|false>,
 "cost_norm_violated": <true|false>,
 "cost_true_claim": <true|false>,
 "cost_evidence": "<one sentence, or 'nothing' if the correction costs the reader nothing>",
 "would_anyone_repeat_it": <bool>,
 "notes": "<1-3 sentences, cite specific spans>"}}"""


CONVERGENCE_SCORING_INSTRUCTION = """Score this convergence/wordplay \
candidate (no scene to reinterpret - magnitude does not apply, per the \
rubric's own caveat).

"hinge_precision": 0-3 - is the convergence exact (both meanings fully, \
independently true) or approximate (one meaning merely evoked/adjacent)? \
Adjacency to a sense is not instantiation of it (check 18/28).
"economy": 0-3 - how little material is needed to carry both meanings? A \
single word (0 waste) scores higher than a sentence of scaffolding around \
one pun.
"resolution_effort": 0-3 - a BONUS, not a penalty. How much work does a \
reader do to see both interpretations land symmetrically? 0 = the second \
reading is instant and obvious the moment the hinge word appears. 3 = the \
reader has to actively hold both readings in mind and verify they fit before \
the payoff clicks (e.g. a setup detail like a percentage or a number that \
itself takes a beat to parse before the pun resolves). This is INDEPENDENT \
of staleness - a familiar hinge can still cost real recognition effort, and \
an unfamiliar one can resolve instantly. Do not let staleness lower this.
"staleness": 0-3 (0 = fresh, 3 = this exact convergence is extremely well \
worn) - staleness is a PENALTY, weight it negatively in your notes.
"would_anyone_repeat_it": <bool>

Respond with ONLY this JSON:
{"hinge_precision": <0-3>, "economy": <0-3>, "resolution_effort": <0-3>,
 "staleness": <0-3>, "would_anyone_repeat_it": <bool>, "notes": "<1-2 sentences>"}"""


CALLBACK_SCORING_INSTRUCTION = """Score this callback/recontextualization \
candidate (fixed phrases collected verbatim, then repeated verbatim in a \
mismatched context - nothing changes MEANING, only surrounding context \
changes). Confirmed finding: this lane is usually weak. Score honestly \
even if that means low.

"convergence_quality": 0-3 - when the phrase lands in its new context, \
does it feel like a genuine, apt payoff (the mismatch is specifically \
funny) or merely coincidental (any stock phrase would have worked about as \
well)?
"structural_earn": 0-3 - is there any reason given for why the character \
would repeat these phrases unselfconsciously (fatigue, trance, tic, being \
overheard under stress)? 0 = no justification, it just happens for the \
joke's convenience.
"would_anyone_repeat_it": <bool>

Respond with ONLY this JSON:
{"convergence_quality": <0-3>, "structural_earn": <0-3>,
 "would_anyone_repeat_it": <bool>, "notes": "<1-2 sentences>"}"""


PAIRWISE_INSTRUCTION = """Compare candidate A and candidate B. Do not \
assign either an absolute number. Decide which is funnier and by how much, \
using the rubric's checks and magnitude framework as your reasoning tools, \
not as a score to average.

Respond with ONLY this JSON:
{"winner": "<A|B|tie>",
 "margin": "<slight|clear|decisive>",
 "reasoning": "<2-3 sentences: what specifically separates them>"}"""


# --------------------------------------------------------------------------
# Deterministic scoring (no model call - this is the part v1 left implicit)
# --------------------------------------------------------------------------

@dataclass
class SceneScore:
    quality_score: float          # 0-1, weighted fraction of checks passed
    magnitude_score: float        # 0-1, weighted mean of the four dimensions
    would_repeat: bool
    base_rating: float            # deterministic placement, before tournament
    band: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "quality_score": round(self.quality_score, 3),
            "magnitude_score": round(self.magnitude_score, 3),
            "would_repeat": self.would_repeat,
            "base_rating": self.base_rating,
            "band": self.band,
        }


class InvalidResponse(ValueError):
    """A model response that parsed as JSON but is not a usable score.

    Distinct from an unparseable response: both are model-format failures and
    NEITHER should become a rating. Previously `bool(components.get(k))` made
    the JSON string "false" truthy, so a response with every field set to
    "false" scored 5.0 - model-format failure silently entering the corpus as
    joke quality.
    """


_TRUE = {True, 1, "true", "True", "TRUE", "yes", "y", "1"}
_FALSE = {False, 0, "false", "False", "FALSE", "no", "n", "0", None, ""}


def as_bool(components: dict[str, Any], key: str, required: bool = False) -> bool:
    v = components.get(key, None)
    if isinstance(v, str):
        v = v.strip()
    if v in _TRUE:
        return True
    if v in _FALSE:
        if required and key not in components:
            raise InvalidResponse(f"missing required boolean field {key!r}")
        return False
    raise InvalidResponse(f"field {key!r} is not a boolean: {v!r}")


def as_score(components: dict[str, Any], key: str, lo: float = 0.0,
             hi: float = 3.0) -> float:
    v = components.get(key, 0)
    if isinstance(v, bool):
        raise InvalidResponse(f"field {key!r} is a boolean, expected a number")
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise InvalidResponse(f"field {key!r} is not numeric: {v!r}")
    if not (lo <= f <= hi):
        raise InvalidResponse(f"field {key!r} out of range [{lo},{hi}]: {f}")
    return f


def score_from_components(gate1: bool, gate2: bool, lane: str,
                           components: dict[str, Any]) -> SceneScore | dict[str, Any]:
    """Turn a model's decomposed sub-judgments into a deterministic rating.

    Encodes rubric_for_generation.md's scoring-summary table directly:

        Gate1 or Gate2 fails                          -> 1.5, stop
        Gates pass, many quality failures              -> 2.0-2.5
        Gates pass, quality clean, low magnitude        -> 2.5-3.0
        Gates pass, quality clean, high magnitude       -> 3.5-5.0

    This is the piecewise, gated, weighted computation v1 asked a single
    model call to perform silently and inconsistently. Here it's code, so it
    is at minimum consistent call to call - the tournament step (below) is
    what supplies the discrimination a fixed formula alone cannot.
    """
    if not (gate1 and gate2):
        return SceneScore(0.0, 0.0, False, 1.5, "gate_fail")

    if lane == "convergence":
        hp = float(components.get("hinge_precision", 0))
        ec = float(components.get("economy", 0))
        re_ = float(components.get("resolution_effort", 0))
        stale = float(components.get("staleness", 0))
        repeat = bool(components.get("would_anyone_repeat_it", False))
        # precision and economy set the floor; resolution_effort is a BONUS
        # on top (found via j136 - a user correction on a candidate this
        # formula originally under-rated for being an "instant" pun when the
        # actual recognition cost was real). staleness only pulls down, and
        # is deliberately independent of resolution_effort - a well-worn
        # hinge can still cost real effort, and a fresh one can resolve
        # instantly; conflating the two was the original miss.
        raw = (hp + ec) / 6.0            # 0-1
        base = 2.5 + raw * 2.0           # 2.5-4.5 from precision/economy alone
        base += re_ * 0.25               # up to +0.75 for genuine resolution work
        base -= stale * 0.3              # staleness penalty
        if not repeat:
            base = min(base, 3.0)
        base = max(1.5, min(5.0, base))
        return {
            "lane": "convergence",
            "hinge_precision": hp, "economy": ec,
            "resolution_effort": re_, "staleness": stale,
            "would_repeat": repeat,
            "base_rating": round(base * 4) / 4,   # snap to quarter points
            "band": "convergence",
        }

    if lane == "callback_recontextualization":
        cq = float(components.get("convergence_quality", 0))
        se = float(components.get("structural_earn", 0))
        repeat = bool(components.get("would_anyone_repeat_it", False))
        # Confirmed finding (not a guess - stated from direct pattern
        # experience across many instances of this lane): usually caps
        # around 2.0, rarely reaches ~2.75 with unusually strong execution.
        # HARD ceiling below, not just a soft weighting - this lane does not
        # get to compete on the same scale as belief_correction/convergence.
        base = 1.5 + cq * 0.25 + se * 0.25       # 1.5 - 3.0 uncapped
        base = min(base, 2.75)                    # hard ceiling
        if not repeat:
            base = min(base, 2.0)
        base = max(1.5, base)
        return {
            "lane": "callback_recontextualization",
            "convergence_quality": cq, "structural_earn": se,
            "would_repeat": repeat,
            "base_rating": round(base * 4) / 4,
            "band": "callback_recontextualization",
        }

    if lane == "conceit":
        # Out of lane for this rubric entirely - flag rather than score.
        return {
            "lane": "conceit",
            "base_rating": None,
            "band": "out_of_lane",
            "notes": "Sustained conceit - rubric_for_generation.md Part 4 "
                     "does not score this family. Needs a separate conceit "
                     "rubric (frame stays closed vs collides with something "
                     "external, per the one finding that does transfer).",
        }

    # -- belief_correction / scene lane --
    q_hits = sum(w for k, w, _ in QUALITY_CHECKS if as_bool(components, k))
    quality_score = q_hits / _QUALITY_WEIGHT_TOTAL

    m_sum = sum(w * as_score(components, k) for k, w in MAGNITUDE_DIMENSIONS)
    magnitude_score = (m_sum / _MAG_WEIGHT_TOTAL) / 3.0   # normalize 0-3 -> 0-1

    repeat = as_bool(components, "would_anyone_repeat_it")

    if quality_score < 0.6:
        base = 2.0 + 0.5 * (quality_score / 0.6)
        band = "quality_fails"
    elif magnitude_score < 0.5:
        base = 2.5 + 0.5 * (magnitude_score / 0.5)
        band = "clean_low_magnitude"
    else:
        headroom = (magnitude_score - 0.5) / 0.5           # 0-1
        quality_bonus = max(0.0, (quality_score - 0.6) / 0.4)  # 0-1
        base = 3.5 + 1.5 * headroom * (0.5 + 0.5 * quality_bonus)
        band = "clean_high_magnitude"

    if not repeat and base > 3.0:
        base = 3.0  # "would anyone repeat it" is a hard cap, not a nudge
        band += "+no_repeat_cap"

    # COST GATE - rubric Part 3.5.
    #
    # Every check above measures whether the reader's READING changed. None
    # measures whether the change is worth anything to them, and that turns
    # out to be the discriminator in exactly the band where this rubric goes
    # flat: 44 corpus jokes sit at 2.75 and 43 at 3.0, and no other recorded
    # feature separates them - the same limits appear on both sides.
    #
    # Generated candidates repeatedly pass every gate, every quality check and
    # the two-frame test and still cap at 2.75, because the correction merely
    # cancels an alarm ("her stalker ex" -> a debt collector; "meeting someone
    # in secret" -> church). The reader loses nothing when the first frame is
    # taken away, which produces relief rather than a click.
    #
    # NOT the same as darkness: a round that maximised death/taboo/shame
    # averaged 1.7 and was described as "sad stories".
    # NOT the same as magnitude: romance -> religion is real frame distance
    # and costs the reader nothing.
    paid = any((as_bool(components, "cost_reader_implicated"),
                as_bool(components, "cost_norm_violated"),
                as_bool(components, "cost_true_claim")))
    if not paid and base > 2.75:
        base = 2.75
        band += "+no_cost_cap"

    base = max(1.5, min(5.0, base))
    return SceneScore(quality_score, magnitude_score, repeat,
                       round(base * 4) / 4, band)


# --------------------------------------------------------------------------
# Pairwise tournament + Bradley-Terry
# --------------------------------------------------------------------------

@dataclass
class Candidate:
    id: str
    text: str
    is_anchor: bool = False
    anchor_rating: float | None = None


@dataclass
class PairResult:
    a: str
    b: str
    winner: str        # a's id, b's id, or "tie"
    margin: str = "clear"


def build_pairs(candidates: list[Candidate], mode: str = "round_robin",
                 max_pairs: int | None = None) -> list[tuple[Candidate, Candidate]]:
    """round_robin for small batches; for larger batches, cap total pairs by
    guaranteeing every candidate appears in at least a few comparisons rather
    than doing full O(n^2).

    Deduplicates by id first. Without this, a candidate that is also an
    anchor gets compared against ITSELF - a real defect found on the first
    live run, where the model was asked to judge j001 against j001.
    """
    seen: dict[str, Candidate] = {}
    for c in candidates:
        if c.id not in seen or c.is_anchor:   # prefer the anchor record
            seen[c.id] = c
    candidates = list(seen.values())
    all_pairs = list(itertools.combinations(candidates, 2))
    # An explicit budget wins over the mode. Previously `mode="round_robin"`
    # (the default) short-circuited before the cap was consulted, so
    # --max-pairs was a silent no-op: a 30-joke replay generated 595
    # comparisons instead of the requested 40, making the tournament ~87%
    # of the run's cost and turning a 10-minute job into a 45-minute one.
    if max_pairs is None or len(all_pairs) <= max_pairs:
        return all_pairs
    # Keep pairs that touch an anchor first - those are what calibrate the
    # scale - then spend any remaining budget on candidate-vs-candidate
    # comparisons, sampled evenly so nobody is starved.
    anchored = [p for p in all_pairs if p[0].is_anchor or p[1].is_anchor]
    rest = [p for p in all_pairs if not (p[0].is_anchor or p[1].is_anchor)]

    if len(anchored) > max_pairs:
        # The budget cannot even cover anchor coverage. Sample anchor pairs
        # evenly rather than silently blowing through the budget, but say so:
        # thinner anchor coverage means a weaker calibration fit, which is
        # exactly what produced the degenerate flat-scale result on the first
        # live run.
        step = max(1, len(anchored) // max_pairs)
        kept = anchored[::step][:max_pairs]
        print(f"  NOTE --max-pairs {max_pairs} is below the {len(anchored)} "
              f"anchor-touching pairs; sampling {len(kept)} of them. "
              f"Calibration will be weaker. Raise the budget or use fewer "
              f"anchors for a tighter fit.")
        return kept

    budget = max(0, max_pairs - len(anchored))
    if not rest or budget == 0:
        return anchored
    step = max(1, len(rest) // budget)
    return anchored + rest[::step][:budget]


def bradley_terry(pair_results: Iterable[PairResult], ids: list[str],
                   iterations: int = 200, eps: float = 1e-9) -> dict[str, float]:
    """Minorize-maximize Bradley-Terry fit. Pure Python, no numpy dependency.

    Ties are split into half a win for each side (standard treatment).
    Returns a strength dict, mean-normalized to 0 for stability - these are
    log-strengths on an arbitrary scale until run through calibrate_scale().
    """
    # Deduplicate. A caller that mixes candidates and anchors can pass the
    # same id twice; the inner loop below sums over `ids`, so a duplicate
    # double-counts that opponent in every denominator, shrinking all
    # strengths toward each other until the calibration slope goes flat.
    # Found by the first live run: five candidates all came back at exactly
    # 3.75 despite win rates spanning 0.31 to 0.94.
    ids = list(dict.fromkeys(ids))
    wins: dict[str, float] = {i: 0.0 for i in ids}
    games: dict[tuple[str, str], float] = {}

    for r in pair_results:
        if r.winner == "tie":
            wins[r.a] += 0.5
            wins[r.b] += 0.5
        elif r.winner == r.a:
            wins[r.a] += 1.0
        else:
            wins[r.b] += 1.0
        key = tuple(sorted((r.a, r.b)))
        games[key] = games.get(key, 0.0) + 1.0

    strength = {i: 1.0 for i in ids}
    for _ in range(iterations):
        new_strength = {}
        for i in ids:
            numerator = wins[i]
            denominator = 0.0
            for j in ids:
                if j == i:
                    continue
                key = tuple(sorted((i, j)))
                n_ij = games.get(key, 0.0)
                if n_ij:
                    denominator += n_ij / (strength[i] + strength[j])
            new_strength[i] = numerator / denominator if denominator > eps else strength[i]
        # renormalize (BT is scale-invariant; anchor at geometric mean = 1)
        gm = 1.0
        vals = [v for v in new_strength.values() if v > 0]
        if vals:
            prod = 1.0
            for v in vals:
                prod *= v
            gm = prod ** (1.0 / len(vals))
        strength = {i: (v / gm if gm > eps else v) for i, v in new_strength.items()}

    import math
    return {i: math.log(max(strength[i], eps)) for i in ids}


def calibrate_scale(log_strengths: dict[str, float],
                     anchors: list[Candidate]) -> dict[str, float]:
    """Map log-strength onto the 1-5 human scale via least-squares against
    anchor jokes with known ratings. Falls back to a fixed slope if fewer
    than two anchors are present (can't fit a line through one point)."""
    anchor_pts = [(log_strengths[a.id], a.anchor_rating)
                  for a in anchors if a.id in log_strengths and a.anchor_rating is not None]

    if len(anchor_pts) >= 2:
        xs = [p[0] for p in anchor_pts]
        ys = [p[1] for p in anchor_pts]
        n = len(xs)
        mean_x = sum(xs) / n
        mean_y = sum(ys) / n
        cov = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys))
        var = sum((x - mean_x) ** 2 for x in xs)
        slope = cov / var if var > 1e-9 else 0.4
        intercept = mean_y - slope * mean_x
        if abs(slope) < 1e-6:
            print("  WARNING: anchor calibration is degenerate (slope ~ 0). "
                  "Every candidate will receive the same rating. Usually means "
                  "the anchors' Bradley-Terry strengths did not separate - "
                  "check for too few pairwise comparisons touching anchors.")
    elif len(anchor_pts) == 1:
        slope, (x0, y0) = 0.4, anchor_pts[0]
        intercept = y0 - slope * x0
    else:
        slope, intercept = 0.4, 3.0  # no anchors: center the batch at 3.0

    return {i: max(1.0, min(5.0, round((slope * s + intercept) * 4) / 4))
            for i, s in log_strengths.items()}


def run_tournament(pair_results: list[PairResult], candidates: list[Candidate],
                    min_games: int = 1) -> dict[str, dict[str, Any]]:
    """End-to-end: pairwise results -> Bradley-Terry -> anchor-calibrated
    1-5 ratings, plus win-rate as a transparency check on the fit."""
    seen: dict[str, Candidate] = {}
    for c in candidates:
        if c.id not in seen or c.is_anchor:
            seen[c.id] = c
    candidates = list(seen.values())
    ids = [c.id for c in candidates]
    anchors = [c for c in candidates if c.is_anchor]

    # Count comparisons per candidate. A candidate with no games has no
    # evidence, and Bradley-Terry will still hand it the prior - producing a
    # calibrated number unsupported by any comparison. Measured: 20 candidates
    # plus 5 anchors at a 40-pair budget left FOUR candidates with zero games,
    # all four of which received ratings.
    # game_count below is the authoritative per-candidate comparison count.
    log_strengths = bradley_terry(pair_results, ids)
    calibrated = calibrate_scale(log_strengths, anchors)

    win_count: dict[str, float] = {i: 0.0 for i in ids}
    game_count: dict[str, int] = {i: 0 for i in ids}
    for r in pair_results:
        game_count[r.a] += 1
        game_count[r.b] += 1
        if r.winner == "tie":
            win_count[r.a] += 0.5
            win_count[r.b] += 0.5
        else:
            win_count[r.winner] += 1.0

    # A candidate with no comparisons has no evidence. Bradley-Terry still
    # returns the prior for it, and calibration turns that prior into a number
    # that looks like a measurement. Report `unranked` instead.
    return {
        i: {
            "rating": calibrated[i] if game_count[i] >= min_games else None,
            "unranked": game_count[i] < min_games,
            "log_strength": round(log_strengths[i], 3),
            "win_rate": round(win_count[i] / game_count[i], 3) if game_count[i] else None,
            "games": game_count[i],
        }
        for i in ids
    }


# --------------------------------------------------------------------------
# JSON parsing (shared shape with v1's forgiving parser)
# --------------------------------------------------------------------------

def parse_json_response(text: str) -> dict[str, Any] | None:
    cleaned = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.MULTILINE).strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError:
                return None
    return None


# --------------------------------------------------------------------------
# Orchestration - the pieces above wired to real API calls
# --------------------------------------------------------------------------

def judge_one_v2(client, model: str, rubric_prefix: str, joke: str,
                 logger=None, item_id: str = "?") -> dict[str, Any] | None:
    """Full decomposed pipeline for one candidate: gate -> lane -> components
    -> deterministic score. Three model calls instead of one - the cost this
    design pays for decomposition. Use judge_one() (v1) for cheap floor
    screening at fetch-time; reserve this for the survivors."""
    gate = _call(client, model, rubric_prefix, joke, GATE_INSTRUCTION,
                 logger, "gate", item_id)
    if gate is None:
        return None
    if not (gate.get("gate1_pass") and gate.get("gate2_pass")):
        return {
            "rating": 1.5, "band": "gate_fail",
            "gate_reasoning": gate.get("gate_reasoning"),
        }

    lane_r = _call(client, model, rubric_prefix, joke, LANE_INSTRUCTION,
                   logger, "lane", item_id)
    if lane_r is None:
        return None
    lane = lane_r.get("lane", "belief_correction")

    instr = (SCENE_SCORING_INSTRUCTION if lane == "belief_correction"
             else CONVERGENCE_SCORING_INSTRUCTION if lane == "convergence"
             else CALLBACK_SCORING_INSTRUCTION if lane == "callback_recontextualization"
             else None)
    components: dict[str, Any] = {}
    if instr is not None:
        components = _call(client, model, rubric_prefix, joke, instr,
                           logger, "score", item_id)
        if components is None:
            # A failed or unparseable call must NOT become a score. Previously
            # this was `or {}`, which turned an infrastructure failure into an
            # apparently valid low rating - contaminating data and making model
            # reliability look like joke quality.
            return None

    scored = score_from_components(True, True, lane, components)
    result = scored.as_dict() if isinstance(scored, SceneScore) else scored
    result["lane"] = lane
    result["gate_reasoning"] = gate.get("gate_reasoning")
    result["lane_reasoning"] = lane_r.get("lane_reasoning")
    result["notes"] = components.get("notes")
    result["rating"] = result.pop("base_rating", None)
    return result


def _raw_call(client, model: str, prefix: str, joke: str, instruction: str) -> str:
    """One API call, returning raw text. Raises on failure so the caller's
    instrumentation can time and classify it."""
    resp = client.messages.create(
        model=model,
        max_tokens=600,
        system=[{"type": "text", "text": prefix,
                 "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user",
                   "content": f'CANDIDATE:\n"{joke}"\n\n{instruction}'}],
    )
    return "".join(b.text for b in resp.content
                   if getattr(b, "type", None) == "text")


def _call(client, model: str, prefix: str, joke: str, instruction: str,
          logger=None, stage: str = "call", item_id: str = "?") -> dict[str, Any] | None:
    """Timed, logged, retried API call returning parsed JSON.

    When `logger` is supplied every attempt is recorded with its duration and
    outcome, so a slow run can be distinguished from a hung one and an
    unparseable response (a prompt problem) can be distinguished from a
    timeout (an infrastructure problem).
    """
    if logger is None:
        try:
            return parse_json_response(
                _raw_call(client, model, prefix, joke, instruction))
        except Exception as exc:  # noqa: BLE001
            print(f"  [judge_v2] API error: {exc}")
            return None

    text, rec = logger.call(
        lambda: _raw_call(client, model, prefix, joke, instruction),
        stage=stage, item_id=item_id)
    if text is None:
        return None
    parsed = parse_json_response(text)
    if parsed is None:
        from .instrument import CallRecord, UNPARSEABLE
        bad = CallRecord(stage, item_id, rec.seconds, UNPARSEABLE, rec.attempt,
                         f"raw[:200]={text[:200]!r}", len(text))
        logger.records.append(bad)
        logger._emit(bad.as_dict())
    return parsed


def compare_pair(client, model: str, prefix: str, a: Candidate, b: Candidate,
                 logger=None) -> PairResult | None:
    prompt = f'CANDIDATE A:\n"{a.text}"\n\nCANDIDATE B:\n"{b.text}"\n\n{PAIRWISE_INSTRUCTION}'

    def _go() -> str:
        resp = client.messages.create(
            model=model, max_tokens=400,
            system=[{"type": "text", "text": prefix,
                     "cache_control": {"type": "ephemeral"}}],
            messages=[{"role": "user", "content": prompt}])
        return "".join(bl.text for bl in resp.content
                       if getattr(bl, "type", None) == "text")

    if logger is not None:
        text, _ = logger.call(_go, stage="pairwise", item_id=f"{a.id}v{b.id}")
        if text is None:
            return None
    else:
        try:
            text = _go()
        except Exception as exc:  # noqa: BLE001
            print(f"  [judge_v2] API error: {exc}")
            return None
    parsed = parse_json_response(text)
    if not parsed or parsed.get("winner") not in ("A", "B", "tie"):
        return None
    winner = {"A": a.id, "B": b.id, "tie": "tie"}[parsed["winner"]]
    return PairResult(a=a.id, b=b.id, winner=winner, margin=parsed.get("margin", "clear"))


def run_full_tournament(client, model: str, prefix: str, candidates: list[Candidate],
                         max_pairs: int | None = 40, logger=None
                         ) -> dict[str, dict[str, Any]]:
    pairs = build_pairs(candidates, max_pairs=max_pairs)
    print(f"  tournament: {len(pairs)} pairwise comparisons")
    results = []
    for i, (a, b) in enumerate(pairs, 1):
        r = compare_pair(client, model, prefix, a, b, logger)
        if r is not None:
            results.append(r)
        if logger is not None:
            logger.item_done(f"pair {a.id}v{b.id}")
        elif i % 5 == 0 or i == len(pairs):
            print(f"  tournament {i}/{len(pairs)} comparisons…")
    return run_tournament(results, candidates)
