#!/usr/bin/env python3
"""Joke judge — scores jokes 1.0–5.0 using Claude Sonnet with the merged rubric.

Usage:
    # Baselines only (no API calls)
    python judge.py --data ../data/jokes.jsonl --dry-run

    # Test on 5 jokes
    python judge.py --data ../data/jokes.jsonl --limit 5 --api-key sk-ant-...

    # Score everything
    python judge.py --data ../data/jokes.jsonl --api-key sk-ant-...

    # Feed results to calibration harness
    python calibration.py --data ../data/jokes.jsonl --scores scores.jsonl
"""

from __future__ import annotations

import json
import hashlib
import argparse
import sys
import time
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import anthropic

JUDGE_DIR = Path(__file__).parent
CACHE_DIR = JUDGE_DIR / "cache"

# ---------------------------------------------------------------------------
# Prompt construction
# ---------------------------------------------------------------------------

def _load(name: str) -> str:
    return (JUDGE_DIR / name).read_text(encoding="utf-8")


SYSTEM_PROMPT = """\
{rubric}

---

{kshot}

---

## COMIC REGISTER — check FIRST, before gates

Ask: would this text work equally well as a dark short story in a literary magazine?

- `joke`: Has comedic distance. Stakes are appropriate for comedy. A reader laughs, not recoils.
- `dark_fiction`: Reads as a literary vignette with a dark twist. Emotional weight overwhelms any comic mechanism. No absurdity, wordplay, or incongruity softens the darkness.
- `wry_observation`: Sardonic observation or clever one-liner WITHOUT a specific setup→punchline belief correction. The reader is never placed in a confident first frame that the punchline overturns. General cynicism, mood pieces, editorial asides.

NOTE ON INSTITUTIONAL IRONY: a joke where an institution makes a SPECIFIC claim (policy, promise, label, slogan) and the punchline reveals a SPECIFIC action that directly contradicts that claim is a BELIEF CORRECTION (`joke`), not `wry_observation`. The audience holds the belief that the institution means what it says; the contradicting fact overturns it.
  - "The company says it supports work-life balance. They gave me two phones so I can hold one in each hand." → `joke` (belief: policy is genuine → action: doubles the workload)
  - "Our office replaced the suggestion box with a shredder. Management says feedback is finally being processed." → `joke` ("processed" = acted upon → reveals "shredded"; wordplay + belief correction)
  - "My boss banned work email after 6. At 5:59, Outlook sounds like a casino." → `joke` (belief: policy enforced → reveals the loophole undermines it completely)
  Classify as `wry_observation` only when NO specific claim or belief is set up to be overturned — just general editorializing or sardonic mood.

MISCLASSIFICATION TRAP — these look like wry observations but are `joke`:
- "I like escalators because they can never break — they only become stairs." → `joke`. Belief: escalators can malfunction and become useless. Correction: they become stairs, which are still functional. A specific belief about failure is overturned.
- "The school announced a 100% graduation rate. In May, the Alternative Learning Center welcomed seventeen new seniors." → `joke`. Specific institutional claim (100% graduation) overturned by a specific contradicting fact (students redirected, not graduated).
- "The hiring manager said they hire for culture fit. I asked what that meant. He looked around the room and said, 'You can kind of see it.'" → `joke`. Belief that "culture fit" has a principled definition; corrected by the manager revealing it's just pattern-matching to incumbents.

TRUE wry_observation (no specific belief to overturn):
- "Two young fish pass an older fish who asks 'How's the water?' One fish later asks, 'What the hell is water?'" → philosophical observation about awareness, no setup belief corrected.
- General cynicism about institutions without a specific claim being set up and overturned.

**`comic_register = dark_fiction` → score CAPS at 2.0, regardless of mechanism quality.**

Automatic dark_fiction flags — if BOTH of these are true:
1. Setup is written in a tender/emotional register (devotion, long relationships, care, loyalty)
2. Reveal is genuinely disturbing or morally heavy (crime, betrayal, death caused by the beloved figure)

Examples:
- "My aunt held the family together after he died... Her lawyer later argued she caused it." → dark_fiction
- "She loved him for thirty years, and in the end she let him go... So did the hospice team." → dark_fiction
- "My mother visited the same place every week for twenty years... She never told us it was a grave." → dark_fiction
- "I gave the eulogy. 'He never once raised a hand to any of us.' My siblings nodded. 'He didn't need to. Mom did that.'" → dark_fiction (tender tribute to father + reveal of maternal abuse; disturbing and morally heavy)
- "The doctor said Mother could outlive most of us. My brother looked at my sister. 'All of us?'" → dark_fiction (warm prognosis + siblings implying they hope she dies; emotionally disturbing reveal)
- vs. "The anesthetist told me to count from ten. I made it to seven. He made it to six." → joke (absurdist, light stakes, no emotional weight)

Jokes about darker subjects (crime, infidelity, violence) CAN be `joke` if the tone is comic from the start — dark subject ≠ dark_fiction. It is the register, not the subject.

## Output instructions

For each joke, run in order: (1) comic register, (2) gate 1, (3) gate 2, (4) scoring.

**GATE 1 CHECK — do this literally:**
Simulate being an audience member who has heard ONLY the setup. Ask:
"What specific fact do I believe to be true right now about this situation?"

This belief must satisfy ALL four conditions:
1. SPECIFIC — "he is cheating on me" not "something is going on"
2. CONFIDENT — the dominant reading, not tentative or waiting-to-see
3. INNOCENT — no unease, no suspicion, no alarm
4. AUDIENCE-HELD — what the AUDIENCE believes, not what any character believes

If the audience is in a neutral "waiting to see what happens" state, gate 1 fails (no_belief_installed).

DOMINANT READING TEST: if two or more equally plausible interpretations exist, no single confident belief was installed. Gate 1 fails.

CONCRETE EXAMPLE OF DUAL READING (gate 1 FAILS):
"At the wedding reception, Marcus wrapped his arms around Lena from behind and lifted her off the
floor while she gasped and kicked. The DJ yelled, 'Give them some room!' A piece of steak landed
in the punch bowl."
From the first sentence, the reader holds TWO equally plausible readings simultaneously: romantic
embrace OR physical assault. "Gasped and kicked" is consistent with both. No innocent belief was
confidently installed — the setup plants both readings at once. Gate 1 fails (too_many_readings).


INFORMATION LOAD TEST: after reading the punchline, ask what new situational information it introduces:
- Does it reveal WHERE the scene is taking place? → setup failed to establish the frame
- Does it reveal WHO a character is or what their role is? → setup failed to establish them
- Does it reveal WHAT the underlying situation is? → setup should have done this
- Does it deliver multiple facts at once to explain the situation?

If the punchline must carry most of the situational context, the setup never installed a belief. Gate 1 fails.
The punchline should deliver AT MOST ONE recontextualizing fact; the audience supplies the rest.

UNEXPLAINED CHARACTER MOTIVATION: for "inadvertent self-revelation" jokes, the character's punchline action must be causally grounded in the setup. If the ONLY explanation for the action is a character trait never established (a compulsion to correct, uncontrollable hubris, criminal identity), the mechanism is ungrounded — the reader must accept a new unjustified fact to make the joke work. This is a gate 1 failure.
- "At the fraud hearing, Martin leaned toward the microphone: 'Two point three.'" — WHY does Martin correct the amount? The compulsion to correct is a character trait dropped only in the punchline. Nothing in the setup established Martin as compulsively honest, reckless, or arrogant. The mechanism requires an unexplained motivation. Gate 1 fails.
- "During my driving test the examiner praised my mirror checks... 'Now lose them.'" — WHY is the examiner a criminal? Nothing in a normal driving test context establishes this. The punchline introduces WHO the examiner secretly is — a pure information load failure.
- CONTRAST (VALID): "I swore I'd never seen the complaint. Then I corrected a typo." — the action (editing) requires no special trait; any author would reflexively notice their own writing errors. The action is causally grounded in ordinary human behavior.

For convergence/pun jokes: the FIRST reading the reader lands on must be innocent and confident.
If the subject or context immediately primes the "literal" reading, no innocent reading was installed
(e.g. "arsonist's worst nightmare... getting burned" — the literal fire reading loads first, so no misdirection).

RANDOM COINCIDENCE vs. CONVERGENCE: a convergence requires BOTH readings to be established by the setup.
If the setup establishes only one context and the punchline introduces an unexpected fact from a
completely different domain, it is a random coincidence, not convergence. No belief about the second
domain was installed, so no frame correction occurs. Gate 1 fails (gate1_failure="no_belief_installed").

CONCRETE EXAMPLE OF RANDOM COINCIDENCE (gate 1 FAILS):
"Before surgery the anesthetist told me to count backwards from ten. I made it to seven. He made it to six."
The setup installs: counting backwards is a normal pre-surgery ritual. The punchline introduces the
anesthetist fainting — but nothing in the setup established any reason the anesthetist might faint,
or any dual reading where "the count" applies to both patient and doctor. The anesthetist fainting
at count 6 is a random unconnected fact. Gate 1 fails — no belief about the anesthetist was installed.


ABSURD PREMISE vs. ABSURD PUNCHLINE: some jokes establish an absurd world in the setup (a demon
being exorcised, a man with a screw instead of a penis, a dog sent to obedience school). This is a
valid artistic choice — but if you accept the absurd premise as the normal state of that world, the
punchline must STILL deliver a genuine frame correction WITHIN that world. The absurdity cannot be
both the premise AND the punchline.

Test: mentally accept the absurd premise as completely normal. Given that world, does the punchline
correct a specific belief the audience held about that world?
  PASS: setup "man has a screw instead of a penis" → punchline "he unscrewed it and his ass fell off"
    — even within the absurd world, the audience did not expect the screw and ass to be connected.
    A belief within the absurd world is overturned.
  FAIL: setup "priest orders demon to leave my son" → punchline "demon asks for alternate weekends"
    — within the exorcism world, demonic behavior is the given. The audience has no belief about
    what specific thing the demon will do. The punchline is just more absurdity in an absurd world.
  FAIL: setup "dog sent to obedience school for biting trainer" → punchline "trainer was housebroken"
    — the role-reversal IS the absurdity. Within the absurd world, no prior belief is corrected.
  FAIL: setup "octopus taps back on aquarium glass" → no belief within that world is overturned;
    the octopus doing something is the entire premise.

If the punchline is just "more unexpected things happen in this unexpected world," gate 1 fails
(gate1_failure="no_belief_installed"). The test is not "is this surprising?" but "does this
correct a belief the audience formed within the world the setup established?"

EXCEPTION — ABSURD SETUP FOR WORDPLAY: if the absurd setup serves as context for a genuine
linguistic convergence in the punchline (a pun or double meaning the reader didn't see coming),
the setup is not the joke — it is the frame for the wordplay. Evaluate as a convergence joke.
Example: "China showed Bollywood movies for population control. Which movie? Chini Kam." — the
absurd premise (China/Bollywood/population control) is context; "Chini Kam" is the convergence
("Less Sugar" as a movie title + "Less Chinese" as population control). The absurdity is not the
joke; the linguistic double meaning is. Evaluate on convergence quality.

VAGUE SECOND FRAME: a joke requires a confident first frame AND a confident second frame. If the
punchline is ambiguous — multiple equally valid interpretations of what it means — no clear correction
has occurred. Example: "which one?" after a driving test failure could mean multiple tests or multiple
cars damaged; neither reading is established. If the second frame is vague, score 1.0–1.5 even if
gate 1 technically passed. Both frames must be clear.

**GATE 2 CHECK — do this literally:**
Quote the exact words that deliver the corrected frame.
gate2_inferred = false if ANY of these appear:
  - The text says "X explains/says/tells that..." and gives a reason
  - The text uses "because", "since", "so that", "in order to" to state the motive
  - The corrected frame is named directly rather than implied by a fact
  - The punchline NAMES the mechanism explicitly ("it was paintball", "it turned out to be X") — naming ≠ inferring
The reader must rebuild the frame THEMSELVES from a dropped fact, not be handed an explanation.
CORRECT (gate2=true): "I've been installing septic tanks for twenty years." — job title, reader infers the rest.
WRONG (gate2=false): "He explains he broke it because he'd locked his keys inside." — narrated reason.
WRONG (gate2=false): "Grandma peeled a blue paintball shell off his hearing aid." — names the mechanism directly.
WRONG (gate2=false): "Believe me — I tried." — directly states the narrator's intent. Nothing is inferred.
WRONG (gate2=false): "Mom did that." — directly names who did it. The correction is handed to the reader, not reconstructed.
WRONG (gate2=false): "We haven't spoken since the sentencing." — the word "sentencing" names the criminal outcome directly.

Literary vignettes (multi-sentence setups with a dark final line) are especially prone to gate2=false.
The dark final line feels like a twist but often just STATES the dark fact rather than implying it.

Respond with ONLY a single JSON object (no markdown fences, no preamble):

{{
  "diagnosis": {{
    "comic_register": "joke | dark_fiction | wry_observation",
    "lane": "belief_correction | convergence | conceit | callback",
    "gate1_belief": "...",
    "gate1_pass": true,
    "gate1_failure": "none | no_belief_installed | already_suspicious | named_suspicion | too_many_readings | assumption_not_planted",
    "gate2_inferred": true,
    "reassigned_element": "quote from the text, or NONE",
    "frame_a": "...",
    "frame_b": "... or NOT_ESTABLISHED",
    "frame_b_evidence": "quote from the text, or NOT_ESTABLISHED",
    "who_is_exposed": "the reader | character name | NOBODY",
    "as_what": "...",
    "exposure_evidence": "...",
    "is_a_fall": false,
    "fall_evidence": "... or NO_STANDING_TO_LOSE",
    "cost_to_reader": "implicated | norm_violated | truth_exposed | none",
    "cost_evidence": "...",
    "distance_to_resolution": "instant | a_beat | real_work | does_not_resolve",
    "telegraphed": false,
    "template_familiar": false,
    "punch_direction_warranted": true,
    "uncertain_about": "... or nothing"
  }},
  "score": 2.83
}}

## Scoring rules

The score is a precise measurement, like a length in millimeters. Two different jokes are never
exactly the same length. Before writing the score, ask: "What specifically makes this joke
0.04 worse than a 2.75 joke — not 0.00 worse, not 0.10 worse, but specifically 0.04?" If you
cannot answer that question, you are rounding.

Anchor bands — use as RANGES to interpolate within, never as magnets to hover near:
  1.0–1.5    a gate failed, or frame_b is NOT_ESTABLISHED, or resolve does not happen
  1.5–2.0    comic_register = dark_fiction (mechanism may work but this is not a joke)
  2.0–2.25   gate passes but something specific is broken (stated not inferred, etc.)
  2.5–2.75   clean mechanism, nobody exposed or implicated  ← THE MODAL JOKE
  3.0–3.25   someone is genuinely revealed (not just a scene change); OR a convergence/pun where
             the second reading is non-obvious and arrives as a genuine surprise — the reader could
             not have predicted it before the final word
  3.5–4.0    the correction costs the reader something; OR an exceptional convergence where the
             two readings reframe each other completely and the reader feels genuine delight at
             not having seen it (e.g. "co-lander/colander", "staggering" drunk vs. idiom)
  4.5–5.0    reader is the one who built the wrong scene and is left holding it

## WORN TEMPLATES — detect before scoring

These shapes are so familiar the reader predicts the reveal. Mark template_familiar=true:
- Relationship/affair language that turns out to describe a car, pet, or object
- "Innocent explanation for suspicious-looking act" (locked out → broke the window; wrong address → delivery; etc.)
- Ironic institutional hypocrisy — GENERIC framing where an institution is "caught being hypocritical in general," without a specific claim being set up and overturned. Example: "corporations say they care but they don't." A SPECIFIC, crisp single-fact contradiction (exact institutional wording recontextualized by one precise action) is NOT this template — it is a clean belief correction scoring 2.5–2.75.
- "Last text / final words / dying message" with a mundane punchline
- Hell/afterlife with a twist on torment
- Three-unit pattern where the third breaks the rule in the opposite direction
- Seeker/guru parable where the teacher corrects a single last attachment
- Any riddle of the form "what does X fear most / what do you call X" where the punchline is a pun on the subject's defining trait
- Fourth-wall / meta jokes where the reader is directly addressed and told they have been fooled ("you are the gullible one", "you just got pranked") — the trick is visible before execution and the form is exhausted
- Gross-out punchlines where the shocking image is the entire payload with no frame correction (the disgust IS the joke)
- Touching family vignette (aunt/mother/grandmother who held things together, visited regularly, devoted themselves) followed by dark reveal (crime, causing a death, betrayal) → also mark comic_register=dark_fiction
- Narrator's bad behavior revealed as punchline WITHOUT genuine escalation: setup is a neutral or sympathetic context; punchline simply discloses that narrator did something bad (trespassed, stalked, sabotaged, cheated). Reader learns a new bad fact — no prior innocent belief about severity is corrected. template_familiar=true, cost_to_reader="none", cap at 2.5. EXCEPTION: if the disclosure is a genuine escalation from setup belief (ordinary complaint → criminal trespass), escalation mechanism still applies and can score above 2.5.

If template_familiar=true, also apply:
- cost_to_reader CANNOT be "implicated" — a reader following a familiar script is not exposed
- Score should not exceed 2.75 without a very specific reason why this instance transcends the template

## STRICT GATE 1 CHECKLIST

Before passing Gate 1, verify ALL three:
1. The belief is SPECIFIC — not "something bad happened" but "he cheated on me" or "the grandfather died"
2. The belief is CONFIDENT — not a vague impression or one of several equally-valid completions
3. The belief is INNOCENT — no unease, no suspicion that something is being withheld

Automatic gate 1 failures:
- Setup ends with a question ("What does X fear most?") → puzzle, not a belief.
  EXCEPTION: if the answer/punchline delivers a genuine linguistic convergence — a second reading
  the reader could not have predicted from the question alone — treat it as a convergence joke and
  evaluate on convergence quality, not gate 1. The convergence must be non-obvious: the reader
  should not see the second meaning before reaching the punchline word.
  WORN RIDDLE (gate 1 fails): "What does an arsonist fear most? Getting burned." — pun on the
  subject's defining trait, visible before the punchline arrives.
  GENUINE CONVERGENCE (evaluate as convergence): "When a plane lands, does the copilot become a
  colander?" — "co-lander" → "colander" is a non-obvious reinterpretation the reader discovers
  at the end. "Dogs can't operate MRI machines. But cats can." — CAT scan; the second reading
  arrives as a surprise. Evaluate these on how crisp and unexpected the convergence is.
- Setup contains "he said" / "she told me" → reader is already skeptical of the claim.
  EXCEPTION: convergence/pun jokes do not rely on the reader BELIEVING the claim — they rely on the first reading loading before the second arrives. A reported statement that establishes a plausible first reading ("My eye doctor says I have a bright future") is valid for convergence; the failure only applies to belief-correction lane jokes where the reader must innocently believe the claim is true.

`already_suspicious` (gate1_failure) requires the SETUP ITSELF to plant seeds of doubt — a signal within the text that something is wrong BEFORE the punchline arrives. It does NOT apply merely because the claim comes from an institution (boss, company, instructor) that readers might distrust in general. An employee hearing their boss promise no layoffs holds that promise innocently until contradicted. A student trusting their ski instructor's assessment of the slope holds that assessment as fact until evidence contradicts it. `already_suspicious` = setup text contains a specific cue of doubt (a wink, a hedge, a visible contradiction, a known liar established in context). General institutional skepticism is not `already_suspicious`.
- Subject's context makes the "wrong" reading the FIRST thing the reader thinks of
  (e.g. "arsonist… getting burned" → reader thinks fire first, idiom second)
- Multiple equally valid completions exist (last text: beer vs criminal evidence vs keepsakes → too_many_readings)
- Setup explicitly names the narrator's surveillance/catching intent: "I hid under the bed to catch my wife with someone else", "I left my phone recording to catch coworkers talking about me", "I followed her to see if". The reader is told the narrator's suspicion directly — no innocent belief is ever installed. Mark gate1_failure="named_suspicion".
- Setup is a reported statement ("X told me Y", "my therapist said I needed to...") without placing the audience in a specific current scene or situation. The punchline then reveals WHERE this is happening or WHAT is happening now — which means the punchline is establishing the situation, not reframing a prior belief.
- The belief required is not the DOMINANT reading — if detached/cynical and devoted/loving interpretations of a relationship are equally common in real life, no single confident belief is installed (e.g. "my wealthy uncle's funeral... what did he mean to me" — inheritance-motivated and genuinely loving readings are equally plausible).
- INCOHERENT PREMISE: the setup describes narrator behavior that a reasonable person would not do in that situation, making the scene unbelievable. If the reader cannot simulate a coherent version of events that explains the narrator's action, no confident belief is installed. Example: "I heard friends whispering next door, so I burst in yelling 'Surprise!'" — if you believe they are planning a surprise party, you do not burst in yelling Surprise; if you burst in, you cannot hold that belief. The action contradicts the belief the setup requires. Gate 1 fails (gate1_failure="no_belief_installed").

## STRICT COST GATE

Implicated (cost_to_reader="implicated") requires ALL three:
1. Nothing on the page is explicit — the reader built the scene themselves
2. The reader's construction was WRONG, not just incomplete
3. The reader SUPPLIED the wrong element, the text did not suggest it

If the setup contains familiar phrases that PRIME a reading (affair/car template primes affair),
the reader followed a cultural script, not their own imagination → cost is none or norm_violated, not implicated.

DELIBERATE ANNOUNCEMENT vs. INADVERTENT EXPOSURE: humor comes from CATCHING someone, not from them
confessing. If the narrator or character deliberately announces their bad intent or feeling out loud,
there is no exposure — they are simply revealing themselves as callous. The reader is not catching
anyone; the character is announcing. Score as cost_to_reader="none".

CONCRETE EXAMPLE OF DELIBERATE ANNOUNCEMENT (cost = none):
"The company laid off half the staff. Survivors hugged; Martin was inconsolable. 'Why are you taking
this harder than the people who were fired?' 'They skipped my name.'"
Martin KNOWS his name was skipped. He is telling us this directly. He is not being caught —
he is confessing his disappointment at not being fired. Nothing is recontextualized. Score: 1.0–1.5.


REGISTER SHIFT ≠ FRAME CORRECTION: a tonal or emotional shift (tender setup → dark reveal; warm
setup → confession of wrongdoing) is not itself a frame correction. The reader must have held a
specific FACTUAL belief about the situation that the punchline overturns. A punchline that simply
re-labels the scene in a darker register — without correcting a specific belief — is not misdirection.
Ask: "What specific fact did the reader believe was true, and what specific fact does the punchline
reveal instead?" If you cannot fill in both blanks with precision, no frame correction occurred.

NORM VIOLATED requires ALL of: (1) the setup established a context where the reader expected a norm
to be upheld, AND (2) the punchline reveals it wasn't. If the setup never primed a norm-upholding
expectation, norm_violated does not apply — use "none" instead.
- A pun or wordplay joke: cost_to_reader="none" (no norm was at stake)
- A role-reversal absurdist image: cost_to_reader="none" (reader had no norm investment)
- A clever de-escalation of status: cost_to_reader="none" unless the reader believed in the status
Only assign norm_violated when the setup actively led the reader to expect professional, familial,
or social propriety — and the punchline reveals its absence.

CHARGED vs. RANDOM MISDIRECTION:

For a correction to land, it must CHANGE THE MAGNITUDE of the situation in one of two ways:
  ESCALATION: reader believed something ordinary or acceptable; correction reveals something worse.
    Example: exes explain why they left → selfish, controlling → "how did you get into her house?"
    — escalates from relationship flaw to criminal trespass. Magnitude goes up.
  DE-ESCALATION: reader believed something catastrophic or prestigious; correction reveals something mundane.
    Example: "I work directly for the CEO of a Fortune 500 company" → he texts "bring the car around"
    — executive peer deflated to car service. Magnitude goes down.

LATERAL SUBSTITUTION — same severity, different peripheral person — delivers no cost.
Example: "late husband slept with your sister" → "I don't have a sister" → medium's wife says "I do"
— rotates who the stranger is, same magnitude, nobody central is exposed.
Score as cost_to_reader="none" and cap at 2.25–2.5 regardless of mechanism quality.

The correction must CHANGE THE STAKES (up or down). Swapping equivalent facts about peripheral
figures is not a correction — it is a substitution.

HARD CAPS — these override the anchor bands with no exceptions:
- gate1_pass=false → 1.0–1.5
- gate2_inferred=false → 2.0–2.25 (a stated explanation cannot score higher than a working mechanism)
- comic_register=dark_fiction → 1.5–2.0
- template_familiar=true → 2.75 maximum (requires specific articulation of why this instance transcends the template — "the mechanism is clean" is not sufficient)

SCORE BY COMPARISON TO ANCHORS — not by formula.

Calibration anchors:
  5.00 — sperm sample jar (reader built the scene themselves, fully implicated)
  3.50 — bagpiper/septic tanks (norm violated, reveal inferred from job title)
  3.00 — grandfather left everything to Charity (fall from grace, reveal named)
  2.75 — son asked why I need coffee / impasta pun (clean, nobody exposed)
  2.00 — teenager/secret boyfriend → church (every gate passes, zero cost)
  1.50 — boutonnière buzzing (gate 1 fails, orphan clue)

Procedure:
1. Decide which two anchors this joke falls between.
2. Locate it PRECISELY within that interval — at a specific interior point, not near an end.
3. Write a score using BOTH decimal places meaningfully: 2.63 means "about 52% of the way
   from 2.5 to 2.75 AND specifically weaker in the second decimal than 2.65 would be."

Anti-clustering rule: if you are about to write a score ending in .x1, .x4, or .x8, or a
number with a repeated digit (3.14, 3.41, 2.41), stop and re-examine. These are known
clustering artifacts. Use the full decimal space: .03, .07, .13, .17, .23, .27, .33, .37,
.43, .47, .53, .57, .62, .66, .72, .76, .82, .86, .92, .96.

Scores of 1.0–1.5 are common and should be used freely when gates fail.
86% of jokes fall between 2.5 and 3.5; outside that band needs a clear reason.

CRITICAL BIAS TO CORRECT: models over-predict at 2.4:1 vs under-prediction.
- Gate fails → 1.0–1.5, not 2.x
- comic_register = dark_fiction → 1.5–2.0, not 3.x
- gate2_inferred=false → 2.0–2.25 band (stated reveal, not inferred)
- "clean but small" is 2.5–2.75, NOT 3.x
- Wry line / clever device / funny prose without frame shift → 2.5 at most
- telegraphed=true → cap at 2.5–2.75 regardless of cost (if you can see the landing before the punchline word arrives, the misdirection already failed)
- Punchline carries most situational info → gate 1 fails → 1.0–1.5, not 2.x
- Guilty-narrator reveal WITHOUT escalation → worn template → cost_to_reader="none" → cap at 2.5
- Incoherent premise (setup behavior contradicts the belief it requires the reader to hold) → gate 1 fails → 1.0–1.5
- Deliberate announcement of bad behavior → not comedic exposure → cost_to_reader="none"

OUTPUT FORMAT REMINDER: Your entire response must be a single JSON object. Start with {{ and end with }}. No prose, no reasoning, no preamble. If you find yourself writing a sentence, stop and output JSON instead.
""".format(rubric=_load("rubric_merged.md"), kshot=_load("kshot_examples.md"))


# ---------------------------------------------------------------------------
# File cache
# ---------------------------------------------------------------------------

def _cache_path(joke_id: str) -> Path:
    # Key by joke_id only — IDs are stable and unique
    safe = joke_id.replace("/", "_")
    return CACHE_DIR / f"{safe}.json"


def load_cache(joke_id: str) -> dict | None:
    p = _cache_path(joke_id)
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            pass
    return None


def save_cache(joke_id: str, result: dict) -> None:
    CACHE_DIR.mkdir(exist_ok=True)
    _cache_path(joke_id).write_text(
        json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8"
    )


# ---------------------------------------------------------------------------
# API call
# ---------------------------------------------------------------------------

def call_api(client: anthropic.Anthropic, joke_id: str, text: str) -> dict:
    """Call Claude, parse JSON response, cache and return result dict."""
    cached = load_cache(joke_id)
    if cached:
        return cached

    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=1200,
        system=[
            {
                "type": "text",
                "text": SYSTEM_PROMPT,
                "cache_control": {"type": "ephemeral"},
            }
        ],
        messages=[
            {
                "role": "user",
                "content": f"Rate this joke. Respond with ONLY the JSON object — no prose:\n\n> {text}",
            }
        ],
    )

    raw = response.content[0].text.strip()
    # Strip accidental markdown fences
    if raw.startswith("```"):
        parts = raw.split("```")
        raw = parts[1].lstrip("json").strip() if len(parts) > 1 else raw

    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as e:
        # Store error so we don't re-call; mark for manual review
        parsed = {"_parse_error": str(e), "_raw": raw}

    usage = response.usage
    result = {
        "id": joke_id,
        "score": float(parsed.get("score", 2.5)) if "_parse_error" not in parsed else None,
        "diagnosis": parsed.get("diagnosis"),
        "_parse_error": parsed.get("_parse_error"),
        "_raw": parsed.get("_raw"),
        "usage": {
            "input_tokens": usage.input_tokens,
            "output_tokens": usage.output_tokens,
            "cache_read_input_tokens": getattr(usage, "cache_read_input_tokens", 0),
            "cache_creation_input_tokens": getattr(usage, "cache_creation_input_tokens", 0),
        },
    }
    save_cache(joke_id, result)
    return result


# ---------------------------------------------------------------------------
# Cost estimation
# ---------------------------------------------------------------------------

# claude-sonnet-4-6 pricing ($/M tokens)
_PRICE = {
    "input": 3.00,
    "output": 15.00,
    "cache_read": 0.30,
    "cache_write": 3.75,
}


def estimate_cost(usage: dict) -> float:
    return (
        usage.get("input_tokens", 0) * _PRICE["input"]
        + usage.get("output_tokens", 0) * _PRICE["output"]
        + usage.get("cache_read_input_tokens", 0) * _PRICE["cache_read"]
        + usage.get("cache_creation_input_tokens", 0) * _PRICE["cache_write"]
    ) / 1_000_000


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    ap = argparse.ArgumentParser(description="Score jokes with Claude Sonnet")
    ap.add_argument("--data", type=Path, required=True, help="Path to jokes.jsonl")
    ap.add_argument("--out", type=Path, default=JUDGE_DIR / "scores.jsonl",
                    help="Output JSONL path (default: judge/scores.jsonl)")
    ap.add_argument("--limit", type=int, default=None,
                    help="Score only N jokes (for cost testing)")
    ap.add_argument("--api-key", type=str, default=None,
                    help="Anthropic API key (or set ANTHROPIC_API_KEY env var)")
    ap.add_argument("--workers", type=int, default=8,
                    help="Parallel API workers (default: 8). Cost note: each worker may write "
                         "to the prompt cache on first call (~$0.065 each); 8 workers adds at most ~$0.50.")
    ap.add_argument("--dry-run", action="store_true",
                    help="Print what would be scored without calling the API")
    args = ap.parse_args()

    # Load corpus
    records = [
        json.loads(l)
        for l in args.data.read_text(encoding="utf-8").splitlines()
        if l.strip()
    ]

    excluded = [r for r in records if r.get("in_judge_prompt")]
    to_score = [r for r in records if not r.get("in_judge_prompt")]

    print(f"Corpus: {len(records)} total | {len(excluded)} excluded (in judge prompt) | {len(to_score)} to score")

    if args.limit:
        to_score = to_score[: args.limit]
        print(f"Limited to {args.limit} jokes for this run")

    if args.dry_run:
        cached = sum(1 for r in to_score if load_cache(r["id"]) is not None)
        need_api = len(to_score) - cached
        est = need_api * 0.012
        print(f"  {cached} already cached, {need_api} need API calls (~${est:.2f} estimated)")
        return

    # Set up client
    import os
    api_key = args.api_key or os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print("ERROR: provide --api-key or set ANTHROPIC_API_KEY", file=sys.stderr)
        sys.exit(1)

    client = anthropic.Anthropic(api_key=api_key)

    # Score jokes — parallel or sequential
    total_cost = 0.0
    api_calls = 0
    cache_hits = 0
    errors = 0
    counter = 0
    total = len(to_score)
    _lock = threading.Lock()
    scored_map: dict[str, float] = {}  # id → score, insertion-ordered via dict

    def score_one(r: dict) -> tuple[str, float | None, dict | None, bool]:
        """Returns (joke_id, score, usage, was_cached)."""
        joke_id = r["id"]
        text = r["text"]
        cached = load_cache(joke_id)
        if cached:
            return joke_id, cached.get("score"), None, True
        result = call_api(client, joke_id, text)
        return joke_id, result.get("score"), result.get("usage"), False

    def handle_result(joke_id: str, score: float | None, usage: dict | None, was_cached: bool) -> None:
        nonlocal total_cost, api_calls, cache_hits, errors, counter
        with _lock:
            counter += 1
            idx = counter
            if was_cached:
                cache_hits += 1
                if score is not None:
                    scored_map[joke_id] = score
                    print(f"[{idx:4}/{total}] {joke_id}  (cached)  {score:.2f}")
                else:
                    print(f"[{idx:4}/{total}] {joke_id}  (cached, no score)")
            elif score is None:
                errors += 1
                print(f"[{idx:4}/{total}] {joke_id}  ERROR")
            else:
                api_calls += 1
                cost = estimate_cost(usage or {})
                total_cost += cost
                u = usage or {}
                inp = u.get("input_tokens", 0)
                out = u.get("output_tokens", 0)
                cr = u.get("cache_read_input_tokens", 0)
                cw = u.get("cache_creation_input_tokens", 0)
                scored_map[joke_id] = score
                print(f"[{idx:4}/{total}] {joke_id}  {score:.2f}  "
                      f"[in={inp} out={out} cr={cr} cw={cw} ${cost:.4f}]")

    workers = min(args.workers, total)
    if workers <= 1:
        for r in to_score:
            handle_result(*score_one(r))
    else:
        print(f"Scoring with {workers} parallel workers...")
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {pool.submit(score_one, r): r for r in to_score}
            for fut in as_completed(futures):
                try:
                    handle_result(*fut.result())
                except Exception as e:
                    joke_id = futures[fut]["id"]
                    with _lock:
                        errors += 1
                        print(f"  ERROR {joke_id}: {e}", file=sys.stderr)

    # Preserve original corpus order in output
    id_order = [r["id"] for r in to_score]
    scored = [{"id": jid, "score": scored_map[jid]} for jid in id_order if jid in scored_map]

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        for s in scored:
            f.write(json.dumps(s) + "\n")

    print()
    print(f"Done: {len(scored)} scores written to {args.out}")
    print(f"  Cache hits: {cache_hits} | API calls: {api_calls} | Errors: {errors}")
    if api_calls:
        print(f"  Estimated API cost this run: ${total_cost:.4f}")
        avg = total_cost / api_calls
        remaining = total - len(scored) - errors
        if remaining > 0:
            print(f"  Projected cost for remaining {remaining} jokes: ${remaining * avg:.2f}")


if __name__ == "__main__":
    main()
