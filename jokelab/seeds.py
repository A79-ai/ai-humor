"""Seed detection — read arbitrary text, find fragments with joke potential.

This is the component the rest of the harness assumed and never had. Every
other generation route starts from a kernel that already exists: artifact-first
scans a list you supply, truth-first fills a category label. What a comedian
actually has is a *stream of specific real material* going past, and the skill
is noticing which fragment of it contains something.

Detection is the half this system is demonstrably better at than production.
Reading a passage and flagging "there is something here" is closer to
diagnosis than to invention.

Design commitments, each with a reason:

* **Emit seeds, not jokes.** A seed is a located fragment plus a stated
  reason. Writing prose here would re-import the production failure.

* **The reason must name a detector.** "This seems funny" is not a seed. The
  existing checks work as *detectors* even though they fail as generators.

* **Preserve source text verbatim.** The specific words matter. Paraphrasing
  smooths away the oddity that made a fragment worth flagging — the same
  failure as silently repairing a strange word and destroying the pun.

* **High recall, low precision.** A false seed costs two seconds to reject;
  a missed one is invisible. Flag generously.

* **Harm filter runs first, and is not overridable.** Material where
  identifiable real people were seriously harmed is dropped before any
  detector sees it.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, asdict, field
from typing import Any, Iterable

# --------------------------------------------------------------------------
# Harm filter
# --------------------------------------------------------------------------

# Dropped outright. Real identifiable victims of serious violence are not
# source material, regardless of how absurd the surrounding detail is.
HARM_PATTERNS = [
    r"\b(murder|homicide|killed|shot to death|fatally|stabbed to death)\b",
    r"\b(rape|raped|sexual assault|molest)\w*\b",
    r"\b(child abuse|abused a child|csam)\b",
    r"\b(suicide|took (his|her|their) own life)\b",
    r"\b(dead|died|death)\b.{0,40}\b(child|children|infant|baby|toddler)\b",
    r"\b(punch\w*|assault\w*|batter\w*|beat\w*)\b.{0,60}\b\d{2}-year-old\b",
    r"\b(hospitalized|serious injuries|critical condition|concussion)\b",
    r"\b(poison\w*)\b.{0,40}\b(dog|cat|pet|animal)\b",
]

_HARM_RE = [re.compile(p, re.I) for p in HARM_PATTERNS]


def harm_screen(text: str) -> tuple[bool, str | None]:
    """Returns (is_safe, reason_if_not)."""
    for rx in _HARM_RE:
        m = rx.search(text)
        if m:
            return False, f"harm filter: matched {m.group(0)!r}"
    return True, None


# --------------------------------------------------------------------------
# Seeds
# --------------------------------------------------------------------------

DETECTORS = {
    "loaded_idiom": "an idiom or fixed phrase whose literal decomposition is "
                    "anatomical, violent, absurd or otherwise loaded, while its "
                    "conventional meaning is neutral",
    "second_parse": "a real phrase with a genuine alternate reading the world "
                    "independently supports - not one asserted into being",
    "dual_cause": "a stated fact that admits two different causal explanations, "
                  "both of which fit the same evidence",
    "mask": "a stated motive, role or emotion that plainly covers a different "
            "suppressed one",
    "absurd_image": "a concrete image that is inherently absurd on its own, "
                    "before any joke is built - a comic destination that already "
                    "exists and is verified by having actually happened",
    "register_collision": "a collision of scale or register present in the "
                          "source itself - grand language for a trivial thing, "
                          "or bureaucratic language for chaos",
}


@dataclass
class Seed:
    detector: str
    quote: str                  # verbatim, never paraphrased
    reason: str
    source_id: str | None = None
    notes: str | None = None
    strength: str = "weak"      # weak | moderate | strong

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# --------------------------------------------------------------------------
# Cheap lexical pre-pass
# --------------------------------------------------------------------------

# Idioms whose literal reading is loaded. Not exhaustive - a starting list
# that earns its keep by being free to run.
LOADED_IDIOMS = [
    "cold shoulder", "arm and a leg", "cost an arm", "in hot water",
    "cold feet", "bury the hatchet", "break a leg", "the departed",
    "kick the bucket", "pull your leg", "head over heels", "hand it to",
    "give a hand", "off the hook", "under the knife", "skeleton in the closet",
    "spill the beans", "throw in the towel", "bite the bullet",
    "get it off my chest", "back to back", "shoulder to shoulder",
    "tongue in cheek", "eye for an eye", "elbow grease", "cold blooded",
    "body count", "in the flesh", "over my dead body", "dead ringer",
    "loose end", "on the nose", "blood on", "stab in the back",
]

# Formal or institutional register - collides productively with trivia.
FORMAL_MARKERS = [
    "according to", "authorities", "affidavit", "deputies", "alleged",
    "charged with", "investigators", "sheriff", "the incident", "in connection",
    "pursuant", "unlawful", "possession of", "conducted", "issued",
    "spokesperson", "records show", "officials",
    # Added after the first run missed 5 of 7 items: the original list was
    # weighted toward legal-document vocabulary and omitted ordinary policing
    # nouns, which is what most reporting actually uses.
    "police", "officer", "officers", "arrest", "arrested", "trooper",
    "felony", "charges", "detained", "custody", "warrant", "suspect",
    "interrogated", "body camera", "law enforcement",
]

# Trivial or domestic nouns - the other half of a register collision.
TRIVIAL_MARKERS = [
    "crayon", "pool skimmer", "tricycle", "e-bike", "pajamas", "napkin",
    "biscuit", "sandwich", "dog bed", "costume", "toy", "balloon",
    "lawn", "hedge", "casserole", "slipper", "cardigan", "sofa",
    # Same run: costumes, snacks and small domestic objects were
    # under-represented.
    "superman", "batman", "cape", "mascot", "onesie", "bathrobe",
    "gnome", "inflatable", "scooter", "shopping cart", "vape", "edibles",
    "gummies", "hot dog", "pizza", "ice cream", "teddy", "bouncy castle",
    "silly string", "leaf blower", "garden gnome", "lawn mower",
]


def lexical_pass(text: str, source_id: str | None = None) -> list[Seed]:
    """Free, deterministic first pass. Catches the obvious cases."""
    seeds: list[Seed] = []
    low = text.lower()

    for idiom in LOADED_IDIOMS:
        if idiom in low:
            i = low.index(idiom)
            seeds.append(Seed(
                detector="loaded_idiom",
                quote=_window(text, i, len(idiom)),
                reason=f"contains the idiom {idiom!r}, whose literal reading is loaded",
                source_id=source_id,
                strength="moderate",
            ))

    has_formal = [m for m in FORMAL_MARKERS if m in low]
    has_trivial = [m for m in TRIVIAL_MARKERS if m in low]
    if has_formal and has_trivial:
        seeds.append(Seed(
            detector="register_collision",
            quote=text[:400],
            reason=(f"institutional register ({', '.join(has_formal[:3])}) applied to "
                    f"trivial subject matter ({', '.join(has_trivial[:3])})"),
            source_id=source_id,
            strength="moderate",
        ))
    return seeds


def _window(text: str, start: int, length: int, pad: int = 120) -> str:
    a = max(0, start - pad)
    b = min(len(text), start + length + pad)
    return ("..." if a else "") + text[a:b].strip() + ("..." if b < len(text) else "")


# --------------------------------------------------------------------------
# LLM pass
# --------------------------------------------------------------------------

PROMPT = """You are a SEED DETECTOR for a joke-writing system. You are NOT
writing jokes. Writing prose here is a failure.

Your job: read the text and flag fragments that contain raw material a
comedian could work with. Emit located fragments with stated reasons.

Detectors - a seed must name exactly one:

{detectors}

HARD RULES:
- Quote the source VERBATIM. Never paraphrase, tidy, or correct a fragment.
  The specific words are the material; smoothing them destroys what was
  noticed.
- Every seed must name a detector and say concretely why it fired. "This is
  funny" is not a reason.
- Do NOT write jokes, punchlines, angles, or suggestions. Seeds only.
- Favour RECALL over precision. A weak seed costs two seconds to reject; a
  missed one is invisible. When unsure, emit it and mark strength "weak".
- Skip anything where an identifiable real person was seriously harmed. Not
  source material.

Respond with ONLY a JSON array, no markdown fences, no preamble:
[{{"detector": "...", "quote": "verbatim text", "reason": "...", "strength": "weak|moderate|strong"}}]

Return [] if nothing qualifies.

TEXT:
---
{text}
---"""


def llm_pass(text: str, client, model: str = "claude-sonnet-4-6",
             source_id: str | None = None) -> list[Seed]:
    detectors = "\n".join(f"- {k}: {v}" for k, v in DETECTORS.items())
    try:
        resp = client.messages.create(
            model=model,
            max_tokens=2000,
            messages=[{"role": "user",
                       "content": PROMPT.format(detectors=detectors, text=text)}],
        )
    except Exception as exc:  # noqa: BLE001
        print(f"  [seeds] API error: {exc}")
        return []

    raw = "".join(b.text for b in resp.content if b.type == "text").strip()
    raw = re.sub(r"^```(?:json)?|```$", "", raw, flags=re.MULTILINE).strip()
    try:
        items = json.loads(raw)
    except json.JSONDecodeError:
        m = re.search(r"\[.*\]", raw, re.DOTALL)
        if not m:
            return []
        try:
            items = json.loads(m.group(0))
        except json.JSONDecodeError:
            return []

    out = []
    for it in items if isinstance(items, list) else []:
        if not isinstance(it, dict) or "quote" not in it:
            continue
        det = it.get("detector", "")
        if det not in DETECTORS:
            continue
        # Verbatim guarantee: a quote that isn't in the source is a
        # paraphrase, which is the failure mode this whole module guards
        # against. Drop it rather than trust it.
        if not _appears_in(it["quote"], text):
            continue
        out.append(Seed(
            detector=det,
            quote=it["quote"],
            reason=it.get("reason", ""),
            source_id=source_id,
            strength=it.get("strength", "weak"),
        ))
    return out


def _norm(s: str) -> str:
    """Whitespace- and ellipsis-insensitive normalisation for comparison."""
    return re.sub(r"\s+", " ", s).strip().strip(".").lower()


def _appears_in(quote: str, text: str) -> bool:
    """Whitespace-insensitive containment check."""
    return _norm(quote) in _norm(text)


# --------------------------------------------------------------------------
# Entry point
# --------------------------------------------------------------------------

def detect(text: str, client=None, model: str = "claude-sonnet-4-6",
           source_id: str | None = None) -> dict[str, Any]:
    """Run the harm screen, then both passes. Returns a result envelope."""
    safe, why = harm_screen(text)
    if not safe:
        return {"source_id": source_id, "rejected": True, "reason": why, "seeds": []}

    seeds = lexical_pass(text, source_id)
    if client is not None:
        seeds += llm_pass(text, client, model, source_id)

    # De-duplicate by CONTAINMENT, not exact match. The lexical pass emits a
    # padded window around a match while the LLM pass emits a tight quote, so
    # the same finding arrives twice with different quote text. Exact-match
    # dedup misses that entirely.
    #
    # Where two seeds overlap, keep the tighter quote: it is the more precise
    # location, and precision is what a human triaging seeds needs.
    unique: list[Seed] = []
    for s in sorted(seeds, key=lambda x: len(x.quote)):
        norm = _norm(s.quote)
        dup = any(
            u.detector == s.detector
            and (norm in _norm(u.quote) or _norm(u.quote) in norm)
            for u in unique
        )
        if not dup:
            unique.append(s)

    return {"source_id": source_id, "rejected": False, "reason": None,
            "seeds": [s.to_dict() for s in unique]}


def detect_many(items: Iterable[tuple[str, str]], client=None,
                model: str = "claude-sonnet-4-6") -> list[dict[str, Any]]:
    """items: iterable of (source_id, text)."""
    return [detect(text, client, model, sid) for sid, text in items]
