"""Kernel classifier — Step 3.

WHAT THIS IS FOR

Three generation batches converged on a point mass at 2.75: 44 of 50 in V3 at
exactly that value. The reason is not that construction is weak. Construction
is now reliable - gates pass, orphan clues are caught, revision-shapes are
capped. The reason is that the pipeline spends the SAME reliable craft on
strong and weak kernels alike, so good kernels never reach their upside and
weak ones never fall through the floor.

This classifier predicts a CEILING - the best a kernel could support if
executed perfectly - so weak kernels are rejected before construction is
spent on them. It deliberately does not predict a rating. A kernel does not
have a rating; a joke does.

THE TWO AXES, AND HOW THEY WERE FOUND

Both come from the 190 hand-traced corpus kernels, cross-checked against
kernel descriptions written by a different model.

**Axis 1 - MENTAL EVENT vs LEXICAL FACT.** Strong kernels describe something
happening in a head: a reader supplying the wrong object, a character
misreading an instruction. Weak kernels describe a property of the language:
two words sharing a sense, an idiom containing a name.

    "the verb 'tried' is left without a stated object, and the reader
     supplies the wrong one three times running"           -> 5.0
    "two independently real names share a concept"          -> 2.75

Measured across the corpus, monotonic by band:

    rated 2.5-2.75   3% of kernels name a mental event
    rated 3.0-3.25  15%
    rated 3.5+      22%

    mean rating, mental-event kernels : 3.526
    mean rating, fact-only kernels    : 2.948

CONFOUND, STATED PLAINLY: the corpus kernel descriptions were written by the
same assistant that later measured this, so some of the effect may be prose
style rather than joke property. The same direction appeared in kernels
written by a different model (2.679 vs 2.538 on a compressed range), which
argues the effect is real but probably smaller than 0.58.

**Axis 2 - PAYLOAD: is someone REVEALED TO BE something?** This came from a
direct rater comparison. Two jokes with identical structure - a person acts,
and the action corrects a belief - were judged very differently:

    "My doctor said I should tell my family the news. My brother asked
     whether he could have my parking spot."     -> a real joke
    "My daughter asked what taxes are... She took a bite of my dessert."
                                                 -> "wasn't a joke"

Both have an actor. The first reveals a brother pricing a death; the second
reveals that a child is quick. Structure cannot supply that difference, and
neither can delivery - it is a property of the kernel, decided before a word
is written. This is the "worth arriving at" axis every check in the rubric
explicitly fails to measure.

WHY THIS IS A CEILING AND NOT A SCORE

A strong kernel executed badly is a bad joke. A weak kernel executed
perfectly is a 2.75. So the classifier bounds the upside and says nothing
about the downside; that is the judge's job.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


# --------------------------------------------------------------- assessment

@dataclass
class KernelAssessment:
    kernel: str
    mental_event: bool          # axis 1
    who_is_wrong: str | None    # "reader" | "character" | None
    payload_target: str | None  # what someone is revealed to BE, or None
    payload_charge: int         # 0-3, axis 2
    second_reading_recoverable: bool
    stakes: int                 # 0-3
    ceiling: float = 0.0
    band: str = ""
    reasons: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        d = dict(self.__dict__)
        d["ceiling"] = self.ceiling
        return d


def assess(kernel: str, mental_event: bool, who_is_wrong: str | None,
           payload_target: str | None, payload_charge: int,
           second_reading_recoverable: bool, stakes: int) -> KernelAssessment:
    """Predict the best rating this kernel could support if built perfectly.

    THRESHOLDS ARE FITTED TO OBSERVED CORPUS RATINGS, after a first version
    failed validation. That first version capped lexical-fact kernels at
    2.75 on the strength of a band-level skew (3% of 2.5-2.75 jokes named a
    mental event, rising to 22% at 3.5+). Checked against actual ratings, it
    was violated 8 times in 20, including:

        j001 "dying alone"   rated 5.0, ceiling said 3.0
        j132 red flags       rated 4.0, ceiling said 2.75
        j131 colander        rated 3.5, ceiling said 2.75

    all three pure lexical-fact kernels. A distributional skew is not a
    bound, and treating it as one was the error.

    What survived validation is PAYLOAD, and by a wider margin than the
    mental-event axis ever showed:

        mean rating, payload_charge >= 2 : 4.19   (n=8)
        mean rating, payload_charge == 0 : 2.83   (n=10)
        mean rating, mental-event kernel : 3.70   (n=10)
        mean rating, lexical-fact kernel : 3.17   (n=10)

    So the ceiling is driven by payload. `mental_event` is retained as a
    reported feature because it correlates and is worth tracking, but it no
    longer gates anything.

    HONEST LIMITATION: because corpus jokes are FOUND - selected by humans
    over years - even payload-0 kernels reach 3.5 there. Those are survivors
    of heavy selection. So this ceiling is permissive by construction and
    will not reject much at a 3.0 target. It discriminates usefully at 4.0+.
    Read it as "this kernel cannot exceed X", never as "this kernel will
    reach X".
    """
    reasons: list[str] = []

    if not second_reading_recoverable:
        return KernelAssessment(
            kernel, mental_event, who_is_wrong, payload_target, payload_charge,
            False, stakes, 2.0, "unrecoverable",
            ["The second reading must be invented by the reader rather than "
             "recovered from the text. No construction fixes this."])

    # Fitted to observed ratings; generous by design, since a ceiling that
    # under-predicts is worse than one that over-predicts.
    CEILING_BY_PAYLOAD = {0: 3.5, 1: 4.0, 2: 5.0, 3: 5.0}
    ceiling = CEILING_BY_PAYLOAD.get(max(0, min(3, payload_charge)), 3.5)

    if payload_charge == 0:
        band = "no_payload"
        reasons.append(
            "Nobody is revealed to BE anything - two things merely turn out to "
            "be compatible. Corpus mean for this class is 2.83. It can reach "
            "3.5 on precision alone, but only with exceptional execution; this "
            "is the class a rater described as 'not a joke, but the kernel "
            "could have been one.'")
    else:
        band = "payload_present"
        reasons.append(
            f"Payload: someone is revealed to be {payload_target or 'something'} "
            f"(charge {payload_charge}). Corpus mean for charge>=2 is 4.19 - "
            f"this is the axis that separates the bands.")

    if mental_event:
        reasons.append(
            f"Mental event present ({who_is_wrong or 'unspecified'} holds a "
            f"wrong belief). Correlates with higher ratings (3.70 vs 3.17) but "
            f"does NOT bound the ceiling - j001 and j132 are lexical-fact "
            f"kernels rated 5.0 and 4.0.")
    else:
        reasons.append(
            "No mental event - the kernel is a property of language. This "
            "lowers the odds but does not cap: the corpus's highest-rated "
            "joke is of exactly this type.")

    if stakes >= 2 and payload_charge >= 1:
        reasons.append("Real stakes present, consistent with the top band.")

    return KernelAssessment(kernel, mental_event, who_is_wrong, payload_target,
                            payload_charge, True, stakes, ceiling, band, reasons)


# ------------------------------------------------------------------ prompt

CLASSIFY_PROMPT = """You are assessing a joke KERNEL - the convergence a joke \
would be built on - BEFORE any joke exists. Predict what the best possible \
joke built on it could reach. Do not assess writing; there is no writing yet.

Answer each question independently. Being harsh is useful: most kernels are \
weak, and rejecting them cheaply is the point.

{{
 "mental_event": <bool>,
 "mental_event_evidence": "<who holds a wrong belief, and what it is. If the \
kernel is only a fact about words - two senses coexisting, an idiom \
containing a name - this is FALSE, however neat the fact>",

 "who_is_wrong": "<reader|character|null>",

 "second_reading_recoverable": <bool>,
 "recoverability_evidence": "<what in the kernel would let a reader RECOVER \
the second reading rather than having to invent it>",

 "payload_target": "<what someone is revealed to BE, in a few words, or null>",
 "payload_charge": <0-3>,
 "payload_evidence": "<why this reveal is or isn't worth arriving at>",

 "stakes": <0-3>
}}

GUIDANCE ON payload_charge, which is the axis most often over-scored:
 0 = nobody is revealed to be anything. Two things merely turn out to be
     compatible. A clever child, a coincidence, a neat fact.
 1 = mild characterisation. Someone is a bit lazy, a bit vain.
 2 = a real trait exposed that the person would not want exposed.
 3 = something genuinely damning, taboo, or humanly recognisable at cost.

Worked contrast, both structurally identical, both with an actor:
 "a brother asks how soon he gets the dying man's parking spot"
     -> payload_charge 3: he is revealed to be pricing a death.
 "a child hears a definition of taxes and takes a bite of the parent's
  dessert"
     -> payload_charge 0: she is revealed to be quick. That is charming,
        not damning, and no construction will make it more.

KERNEL:
{kernel}

Respond with ONLY the JSON."""


def classify_prompt(kernel: str) -> str:
    return CLASSIFY_PROMPT.format(kernel=kernel)


def from_response(kernel: str, r: dict[str, Any]) -> KernelAssessment:
    return assess(
        kernel,
        mental_event=bool(r.get("mental_event")),
        who_is_wrong=r.get("who_is_wrong"),
        payload_target=r.get("payload_target"),
        payload_charge=int(r.get("payload_charge", 0) or 0),
        second_reading_recoverable=bool(r.get("second_reading_recoverable", True)),
        stakes=int(r.get("stakes", 0) or 0),
    )


# ------------------------------------------------------------------ gating

def passes(assessment: KernelAssessment, target: float = 3.0) -> bool:
    """Whether a kernel is worth spending construction on, for a given target.

    NOTE ON USEFUL RANGE: at target 3.0 this rejects almost nothing, because
    corpus evidence shows payload-0 kernels reaching 3.5. It becomes
    discriminating at 4.0 and above. If the working target is 3.0, use
    `expected_value` below instead - the ceiling is the wrong instrument for
    that job.
    """
    return assessment.ceiling >= target


# Corpus means by payload charge. These are EXPECTED values, not ceilings,
# and they are what actually discriminates at a 3.0 target.
EXPECTED_BY_PAYLOAD = {0: 2.83, 1: 3.50, 2: 4.19, 3: 4.19}


def expected_value(assessment: KernelAssessment) -> float:
    """Mean observed rating for kernels of this class.

    Unlike the ceiling this is not generous - it is what a kernel of this
    kind actually tends to produce, and at a 3.0 target it separates classes
    the ceiling cannot. A payload-0 kernel CAN reach 3.5; it typically
    reaches 2.83, which is precisely where three generated batches landed.
    """
    if not assessment.second_reading_recoverable:
        return 2.0
    return EXPECTED_BY_PAYLOAD.get(max(0, min(3, assessment.payload_charge)), 2.83)


def explain_rejection(assessment: KernelAssessment, target: float = 3.0) -> str:
    if passes(assessment, target):
        return ""
    fixes = []
    if not assessment.second_reading_recoverable:
        fixes.append("plant something that lets the reader recover the second "
                     "reading instead of inventing it")
    if not assessment.mental_event:
        fixes.append("find a version where someone HOLDS a wrong belief, "
                     "rather than two senses merely coexisting")
    if assessment.payload_charge == 0:
        fixes.append("find a version where the correction reveals someone to "
                     "BE something they would rather not be")
    return (f"Ceiling {assessment.ceiling} < target {target}. "
            + ("To reach the target: " + "; ".join(fixes) + "." if fixes else ""))
