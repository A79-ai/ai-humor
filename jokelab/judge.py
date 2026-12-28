"""The judging pass.

Design notes worth keeping in view:

* The rubric plus calibration examples is a large, FIXED prefix. It is sent
  with cache_control so repeat calls reuse it - much cheaper and faster than
  resending ~20k tokens per joke.

* Calibration examples are weighted toward DISAGREEMENTS. Jokes where the
  judge was wrong and the reason was recorded carry far more signal than
  agreements, and there is limited room in the prefix.

* The judge is used as a DISCARD filter, not a SELECT filter. Measured
  behaviour: precision at the 4+ threshold was 1/5, false negatives 0/5.
  It reliably recognises bad jokes and unreliably confirms good ones, so the
  pipeline trusts its floor and ignores its ceiling.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

SCHEMA_INSTRUCTION = """Apply the rubric's diagnostic checks, including the \
channel-ceiling model and the gate for any rating of 4+.

Respond with ONLY valid JSON - no markdown fences, no preamble - in exactly \
this shape:
{"rating": <number 1-5, half points allowed>,
 "reasoning": "<2-4 sentences citing the specific checks and tags that applied>",
 "tags": ["<tags from the controlled vocabulary>"],
 "channel": "<live emotional channel beyond mechanism, or 'none'>",
 "confidence": "<high|low - low whenever considerations compete>",
 "screen": "<keep|discard|garbled - 'garbled' when the text looks mis-transcribed or truncated rather than bad; do NOT rate those, they pollute calibration>"}

Before rating, check whether an odd or misspelled word IS the pun. In this
domain a strange word is more often intentional than a typo - silently
repairing it can destroy the joke.

THE PREDICTABILITY CAP (check 17): if the ending is identifiable from the
joke's structure, cap at 3 regardless of how elegant the reveal is.
Cleverness of execution raises the floor, it does not break the ceiling.
Guessability is a TEXTUAL observation you can make reliably - only its
magnitude is inaccessible to you. If you notice a structure is guessable,
apply that observation at FULL weight rather than discounting it because you
cannot feel its force. Every miss in this direction has gone the same way.

CONFIRM EACH MEANING (check 18): before crediting a joke with N meanings,
verify each is independently TRUE of the situation, not merely evoked by the
word. Adjacency to a sense is not instantiation of it.

PLANTING BEATS POLISH: the setup must make both readings available before
the punchline needs them. A tidier scene with an unplanted pivot rates BELOW
a clumsier scene that installed the machinery - the reader cannot entertain
a reading the text never offered, and an unplanted payoff lands as arbitrary
rather than revelatory.

READING CHARACTER INTENTION: check whether a character is misunderstanding
or acting deliberately. You lean toward the more innocent reading, and that
has twice been wrong in a way that changed the joke's target and made it
worse.

DISTANCE IS NOT ENOUGH: at the 2.5-3 boundary, inferential distance is
necessary but not sufficient - the payload has to be worth reaching. A
two-step inference arriving at a generic observation lands at 2.75, not 3.

SHARED EVIDENCE (check 19): the same words or behaviour must genuinely
support BOTH causal stories. Extreme crying is consistent with grief AND with
relief, so the cause can be reassigned. Naming an acceptable state in one
sentence and introducing a forbidden one in the next shares no evidence
between them - that is a revelation, not a repair, and it is not a joke.
Name the visible evidence; if the surface model and the hidden model do not
both explain THAT SAME evidence, there is no reassignment available.

PROVENANCE AND THE FLOOR RULE: the floor rule (working mechanism + plausible
costless premise -> 2.5) was calibrated on jokes that CIRCULATE - material
that got told and retold because it landed. It assumes a base rate it does
not verify. Applied to freshly generated candidates it awards 2.5 for
structural competence alone, which measured roughly a full point of
inflation across 40 machine-generated candidates.

For any candidate that has not demonstrably made someone laugh, structural
competence establishes ELIGIBILITY, NOT A SCORE. Ask: would a reader NOD or
LAUGH? Recognition of a well-observed social wince is a nod. A candidate that
passes every structural check and produces no snap is a 1.5, not a 2.5.

PAYLOAD TYPE (check 20): ask what the reveal resolves TO, not what it
revises. The strongest predictor across 42 generated candidates: those
resolving to "the narrator is secretly guilty, petty or self-serving" all
failed, while those resolving to an ABSURD IMAGE landed. Mild contempt for a
narrator is a weak channel - superiority at low wattage, no taboo release, no
transgression. This is a DIFFERENT axis from what the reader must revise: two
jokes can revise different things and still be duplicates if both resolve to
"this person is worse than you thought."

MARKED PIVOTS (check 21): reveals signalled by "then", "but", "later", "it
turned out" tell the reader a correcting fact is arriving. Its content is
unknown; its function is not - and a reader watching for the turn cannot hold
the surface belief confidently. Test: delete the marker. If the sentence no
longer signals a turn, the marker was doing it.

REINTERPRETED NOT DISCARDED (check 22): a reveal that makes the setup
IRRELEVANT is arbitrary; one that makes it MEAN SOMETHING ELSE is a joke.
"Bad conductor" is simultaneously true under both readings - murderer AND
non-conductive - so the reveal reconciles the setup. A punchline sharing only
a job title with its setup discards it instead. Counter-intuitive corollary:
elaborate setups make discarding WORSE, not better - the more the reader
invests in the setup, the more is wasted when none of it means anything under
the second reading.

SETUP MUST DO ITS OWN JOB (check 23): an insult must insult, a compliment
must compliment, a question must be one someone would actually ask. If a
setup line exists only to make a word available, it is scaffolding wearing a
costume. Test: strip the pun - does the line still work as the thing it
claims to be? This is about FUNCTION, not specificity, so the vagueness rule
does not catch it.

CHECKS ARE ADDITIVE, NEVER SUBSTITUTIVE. Every check above remains in force
when applying a later one. Five generation rounds each fixed the newest named
defect while silently dropping an earlier requirement - emotional pull was
added and belief-correction lost, then absurd payloads were added and
belief-correction lost again. When a candidate satisfies a recent check,
verify the older ones still hold before scoring.

LANES: these checks assume BELIEF CORRECTION - a surface model, a correcting
fact, a repair. A SUSTAINED CONCEIT (a single incongruous premise extended
with internal consistency, where the pleasure is in the extension rather than
in any correction) is a different family and these checks do not apply to it.
If a candidate is a conceit, say so and flag that the rating is out-of-lane
rather than scoring it as a failed belief-correction joke.

SPECIFICITY FLOOR (check 24): shared evidence is not the same as VAGUE
evidence. Keep the HINGE vague and the SCENE specific. Too specific toward
the hidden model forecasts it; too vague and the reader must INVENT the
second model after the reveal rather than recover it.

CHECKSUM NOT MISSING CHAPTER (check 25): the reveal selects among structures
already installed; it never supplies absent structure. Small reveals are
fine - small reveals doing all the work are not. "The rest is in the freezer"
chooses between two complete parses the setup already built; a buzzing
boutonniere must carry an entire hidden world into existence alone.

CLOSED-WORLD CORRECTION (check 26): every essential entity in the corrected
model should already be on stage. A new noun may appear in the punchline; it
may not import the hidden world by itself. Unseen wasps, unmentioned
role-reversals and unlocated past events are disqualifying.

DISTRIBUTED SUPPORT (check 27): at least two pre-reveal details must change
meaning under the corrected model, each materially constraining the answer.
Test: remove either one - confidence in the corrected reading should fall. If
removing everything but the final clue leaves the same decoding task, the
setup was decorative and the clue was an answer key.

DIAGNOSTIC NOT COMPATIBLE (check 28): ask not whether the clue FITS the
intended answer but whether it SELECTS that answer over its best rival.
Supply the strongest alternative explanation yourself; if the rival explains
the text about as well, the reveal is merely compatible.

DUAL COHERENCE INCLUDES EVENT ORDER: both models must explain why each person
acts, who knows what, the sequence of reactions, and why nobody exposes the
hidden model early. A pile of individually compatible details is not yet a
coherent alternate scene.

CHECK WEIGHTING - TWO CHECKS ARE FATAL, THE REST ARE COSTLY. Evaluate these
two FIRST and independently:
  (1) is there a single dominant surface reading to break?
  (2) is the resolution inferred rather than narrated?
Failing EITHER caps the rating at 1.5 regardless of how many other checks
pass. Verified against 11 failed candidates: one passed nine checks, failed
only "inferred not narrated", and was still rated 1.5 by the human. Do not
average check results - the eligibility checks gate, the quality checks
adjust within a band.

MAGNITUDE IS NOT MEASURED BY ANY CHECK. Every check here constrains VALIDITY:
whether a joke is correctly built. None constrains whether the payoff is
worth arriving at, and several - closed world, natural scene, plausible
premise - actively reward restraint. A technically flawless, entirely tame
joke passes everything. When a candidate passes the checks, ask separately:
state the corrected model in one flat sentence - would anyone repeat it? If
not, it is a 2 to 2.5 however clean the construction."""


def load_rubric(path: str | Path) -> str:
    return Path(path).read_text(encoding="utf-8")


# Jokes reserved as held-out evaluation data. These are the naturally
# occurring human-rated contrast pairs - the only examples with a human label
# on BOTH sides - which makes them the one honest measure of whether the
# judge works. They must never appear in the prompt prefix.
#
# This exclusion is not hypothetical hygiene. Before it existed, five of them
# (j028, j042, j047, j104, j184) were being selected into the calibration
# prefix WITH their human ratings attached, because the selector prioritises
# high-signal disagreements and the contrast pairs ARE the highest-signal
# disagreements. Any hidden-eval number computed then was measuring recall of
# the prompt rather than judgement.
HELD_OUT_EVAL_IDS: frozenset[str] = frozenset({
    "j003", "j119", "j047", "j116", "j028", "j027", "j042", "j104",
    "j076", "j075", "j205", "j212", "j221", "j158", "j184", "j173",
    "j174", "j254", "j251", "j252", "j078", "j079",
})


def select_calibration(records: list[dict[str, Any]], max_examples: int = 40,
                       exclude_ids: frozenset[str] | None = None
                       ) -> list[dict[str, Any]]:
    """Pick the highest-signal rated examples for the prompt prefix.

    Priority order:
      1. Disagreements with recorded reasoning (the actual teaching signal)
      2. Other disagreements
      3. A spread of agreements across rating bands, for anchoring

    Held-out evaluation jokes are excluded by default; pass
    `exclude_ids=frozenset()` to opt out, which you should only do if you
    are not going to report an eval number afterwards.
    """
    excluded = HELD_OUT_EVAL_IDS if exclude_ids is None else exclude_ids
    rated = [r for r in records
             if r.get("rating") is not None and r.get("id") not in excluded]

    def gap(r: dict[str, Any]) -> float:
        p = r.get("predicted_rating")
        return abs(r["rating"] - p) if p is not None else 0.0

    disagree_reasoned = [
        r for r in rated if gap(r) >= 0.5 and r.get("reasoning")
    ]
    disagree_plain = [
        r for r in rated if gap(r) >= 0.5 and not r.get("reasoning")
    ]
    agree = [r for r in rated if gap(r) < 0.5]

    disagree_reasoned.sort(key=gap, reverse=True)
    disagree_plain.sort(key=gap, reverse=True)

    picked = disagree_reasoned[: max_examples * 2 // 3]
    picked += disagree_plain[: max(0, (max_examples - len(picked)) // 2)]

    # Fill the remainder with a spread across rating bands.
    remaining = max_examples - len(picked)
    if remaining > 0 and agree:
        bands: dict[int, list[dict[str, Any]]] = {}
        for r in agree:
            bands.setdefault(int(r["rating"]), []).append(r)
        per_band = max(1, remaining // max(1, len(bands)))
        for band in sorted(bands):
            picked += bands[band][:per_band]
        picked = picked[:max_examples]

    return picked


def format_examples(records: list[dict[str, Any]]) -> str:
    lines = []
    for r in records:
        pred = r.get("predicted_rating")
        head = f'- "{r["text"]}"\n  USER RATING: {r["rating"]}/5'
        if pred is not None and abs(r["rating"] - pred) >= 0.5:
            head += f"  (judge predicted {pred} - MISS of {abs(r['rating']-pred)})"
        if r.get("tags"):
            head += f"\n  tags: {', '.join(r['tags'])}"
        if r.get("reasoning"):
            head += f"\n  USER REASONING: {r['reasoning']}"
        lines.append(head)
    return "\n".join(lines)


def build_prefix(rubric: str, calibration: list[dict[str, Any]]) -> str:
    return f"""{rubric}

=== CALIBRATION EXAMPLES ===
These are this specific person's real verdicts. Calibrate to THEM, not to
generic consensus. Entries marked MISS are cases where the judge was wrong;
those carry the most information about where its instincts diverge.

{format_examples(calibration)}
"""


def _parse(text: str) -> dict[str, Any] | None:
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


def judge_one(client, model: str, prefix: str, joke: str,
              use_cache: bool = True) -> dict[str, Any] | None:
    system: Any
    if use_cache:
        system = [{
            "type": "text",
            "text": prefix,
            "cache_control": {"type": "ephemeral"},
        }]
    else:
        system = prefix

    try:
        resp = client.messages.create(
            model=model,
            max_tokens=1000,
            system=system,
            messages=[{
                "role": "user",
                "content": f'JOKE TO JUDGE:\n"{joke}"\n\n{SCHEMA_INSTRUCTION}',
            }],
        )
    except Exception as exc:  # noqa: BLE001
        print(f"  [judge] API error: {exc}")
        return None

    text = "".join(b.text for b in resp.content if b.type == "text")
    parsed = _parse(text)
    if not parsed or "rating" not in parsed:
        return None

    try:
        parsed["rating"] = float(parsed["rating"])
    except (TypeError, ValueError):
        return None
    if not 1 <= parsed["rating"] <= 5:
        return None
    return parsed
