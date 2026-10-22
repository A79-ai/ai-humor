"""Joke-judge classifiers on the TypeSafe Jev System One API.

Wire format follows typesafe-jev-api-guide.md (jev-1.13.0, 22 October 2026):
POST https://api.typesafe.ai/v1/systemone with {model, state, questions}.
Question types are choice, score and noul. Question ids are not visible to the
model, so every instruction names the state field it reads.

Calls per joke (four Jev requests, three Haiku requests)
    Haiku  SPLIT_PROMPT       full text            -> setup, punch
    Haiku  DECOY_PROMPT       setup only           -> four expected endings
    Haiku  NORMALIZE_PROMPT   all five endings      -> same plain style, for the
                                                       expectation question only
    Jev    OPENING            state: opening only
    Jev    ENDINGS            state: opening + five shuffled, normalised endings
    Jev    DECOY_MATCH        state: real ending + four decoys
    Jev    FULL               state: whole joke, verbatim
    Python features()         answers -> feature dict

Why the opening-only call exists: several_readings and already_suspicious ask
about the listener's state before the end. If the endings were in the state,
the real punch would be in view, which is the curse of knowledge again.

Questions in one request are evaluated independently (guide section 5.3), so
batching a whole group into one call is safe. Still check field correlations on
the corpus as a sanity test.

Counting: the guide recommends keeping counting in code, so "how many new
coincidences" is asked as two nouls (at least one / more than one).

Scores are zero-indexed level positions (guide section 2). direct_score maps
levels to rating values in RATING_VALUES; never read .score as a rating.

`labels` names where validation labels exist; "hand" means label about 50 jokes
first. Examples for each question come from jev_kshot.examples(question_id).
"""

from __future__ import annotations

import random

MODEL = "jev-1.13.0"   # pin; record response["model"] with every result

# ---------------------------------------------------------------------------
# Haiku prompts (text generation, which Jev cannot do)
# ---------------------------------------------------------------------------

SPLIT_PROMPT = """\
Split this joke into setup and punchline.

The punchline is the shortest final stretch of text whose arrival changes how
the earlier text reads. Usually it is the last sentence or the last line of
dialogue. Sometimes it is only the last few words.

Return JSON only: {{"setup": "...", "punch": "..."}}
setup + punch must reproduce the original text exactly, character for character.
Do not correct, shorten or repunctuate anything.

Joke:
{text}
"""

DECOY_PROMPT = """\
Below is the opening of a joke. You will not see how it ends.

Write four endings that an ordinary listener, hearing this for the first time,
would most likely expect. Follow the form the opening promises: if it asks a
question, give answers a listener would guess; if it tells a story, give the
turn a listener would guess comes next.

Rules:
- Each ending should be the kind of thing a listener predicts, not a clever twist.
- Spread the four across the different readings a listener might hold.
- Match the length and tone of a typical ending to an opening like this one.

Return JSON only: {{"endings": ["...", "...", "...", "..."]}}

Opening:
{setup}
"""

NORMALIZE_PROMPT = """\
Rewrite each of these five endings in the same plain, neutral style and at
similar length, so that none stands out by its wording. Keep exactly what each
one says happened. Do not add, remove or soften any fact, and do not make any of
them funnier or flatter than it is.

Return JSON only: {{"A": "...", "B": "...", "C": "...", "D": "...", "E": "..."}}

{endings}
"""
# NORMALIZE output feeds expected_ending only. Every other question sees the
# verbatim punch.

# ---------------------------------------------------------------------------
# Question definitions. "state" names which request the question belongs to.
# ---------------------------------------------------------------------------

Q: dict[str, dict] = {}


def _q(qid, state, qtype, instructions, criteria=None, feature="", labels="hand"):
    Q[qid] = {"state": state, "type": qtype, "instructions": instructions,
              "criteria": criteria, "feature": feature, "labels": labels}


# --- OPENING: state = {"opening": str} -------------------------------------

_q("several_readings", "opening", "noul",
   "Read opening, the start of a joke. At the end of opening, are two or more "
   "quite different interpretations of the situation about equally likely to a "
   "first-time listener?",
   {"true": "Two or more readings are about equally likely.",
    "false": "One reading clearly dominates."},
   "P(yes). Gate 1 failure: no dominant reading.",
   "rating notes: too_many_readings")

_q("already_suspicious", "opening", "noul",
   "Read opening, the start of a joke. Does opening itself signal that something "
   "is off, ominous or being hidden, so that a first-time listener is on guard "
   "before any ending arrives?",
   {"true": "The listener is already suspicious.",
    "false": "The listener has no reason for suspicion yet."},
   "P(yes). Gate 1 failure: the reader arrives at the reveal early.",
   "rating notes: already_suspicious")

# --- ENDINGS: state = {"opening": str, "endings": {"A".."E": str}} ----------

_ENDING_CRITERIA = {k: f"endings.{k}" for k in "ABCDE"}

_q("expected_ending", "endings", "choice",
   "Read opening, the start of a joke, and the five candidate endings in "
   "endings. A listener has just heard opening for the first time and has not "
   "heard any of the endings. Which ending were they most expecting?",
   _ENDING_CRITERIA,
   "P(real letter) plus P of every decoy that decoy_matches says is the same. "
   "High means telegraphed.",
   "corpus tags: telegraphed, well_worn_template")

_q("fits_all_details", "endings", "choice",
   "Read opening and the five candidate endings in endings. After which ending "
   "does every detail in opening have a reason to be there? Pick the ending that "
   "leaves the fewest details of opening unexplained or irrelevant.",
   _ENDING_CRITERIA,
   "P(real letter). High means the ending pulls the setup together.")

# --- DECOY_MATCH: state = {"real_ending": str, "candidates": {"A".."D": str}} -

for _k in "ABCD":
    _q(f"decoy_matches_{_k}", "decoy_match", "noul",
       f"Compare candidates.{_k} with real_ending. Do they tell the listener "
       f"essentially the same thing about what happened, even if the wording "
       f"differs?",
       {"true": "Same content.", "false": "Different content."},
       "Used inside features() to merge probabilities.")

# --- FULL: state = {"joke": str} ------------------------------------------------

_q("lane", "full", "choice",
   "Read joke. Which kind of joke is it?",
   {"belief_correction": "The setup leads the listener to a confident belief "
                         "about what is going on, and the ending shows it was wrong.",
    "puzzle": "The setup poses something odd or asks a question, and the ending "
              "explains it, often through a second meaning of a word.",
    "convergence": "No oddity is posed; words already present turn out to carry "
                   "a second meaning at the end.",
    "callback": "Later material changes the meaning of earlier material that "
                "seemed finished.",
    "conceit": "One absurd premise is held and played out.",
    "wry": "A sardonic remark or observation; no belief is overturned.",
    "other": "None of these describes it."},
   "probability vector; routes caps and per-lane fitting",
   "corpus lane field")

_q("setup_grant", "full", "score",
   "Read joke, but judge only the part before its ending. How much must a "
   "listener accept for that part to stand?",
   ["Nothing: it could happen as told.",
    "One strange fact is given and everything else follows from it.",
    "People act in ways that are hard to believe.",
    "More than one thing that could not happen."],
   "level probabilities. A cost, not a gate.")

_COINCIDENCE_BASE = (
    "Read joke. Treat everything before the ending as given, however strange, "
    "including any character's beliefs and motives the joke states. If the "
    "joke poses a puzzle or question, the explanation the ending gives is the "
    "answer and does not count. Beyond that, ")

_q("needs_new_coincidence", "full", "noul",
   _COINCIDENCE_BASE + "does the ending need at least one further lucky "
   "coincidence, unexplained action, or fact the earlier text does not imply?",
   {"true": "At least one extra grant is needed.",
    "false": "The ending follows from what came before."},
   "P(yes). Close to fatal.")

_q("needs_several_coincidences", "full", "noul",
   _COINCIDENCE_BASE + "does the ending need more than one such further "
   "coincidence, unexplained action, or unimplied fact?",
   {"true": "Two or more extra grants.", "false": "One or none."},
   "P(yes)")

_q("correction_named", "full", "noul",
   "Read joke. Does its ending state the explanation outright, instead of "
   "giving one fact from which the listener works out the rest?",
   {"true": "The explanation is stated, e.g. 'It turned out the noise was the "
             "neighbour's drill.'",
    "false": "The listener infers it, e.g. 'My neighbour is a dentist who works "
              "from home.'"},
   "P(yes). Gate 2 failure.",
   "rating notes: gate 2 decisions")

_q("punch_introduces_context", "full", "noul",
   "Read joke. Does its ending tell the listener for the first time who a "
   "character is, where the scene is, or what is happening, in a way the earlier "
   "text never set up? A single fact that recasts the scene does not count; "
   "establishing the scene does.",
   {"true": "The ending establishes the scene.",
    "false": "The scene was already established."},
   "P(yes). Gate 1 failure: information load.",
   "rating notes: information load")

_q("forced_scene", "full", "noul",
   "Read joke. Does any character do something a real person would have no "
   "reason to do, other than to put the scene where the ending needs it?",
   {"true": "Someone acts only to serve the ending.",
    "false": "Everyone acts for reasons of their own."},
   "P(yes). A cost.",
   "corpus tag: forced_scene")

_q("distance_to_click", "full", "choice",
   "Read joke. Once its ending arrives, how much does the listener have to work "
   "out before it makes sense?",
   {"instant": "Nothing to work out.",
    "a_beat": "One quick step.",
    "real_work": "Several steps, or a scene to rebuild.",
    "does_not_resolve": "It never quite makes sense."},
   "probability vector. Work before it resolves is a positive.",
   "corpus tag: distance_to_click")

_q("pivot", "full", "choice",
   "Read joke. Compared with what its setup led the listener to believe, what "
   "does the ending do to the size of the situation?",
   {"escalation": "It turns out much worse or more serious.",
    "deescalation": "Something grand or alarming turns out small or mundane.",
    "lateral": "Different details, same size.",
    "none": "Nothing the listener believed changes."},
   "probability vector",
   "rating notes: escalation, lateral substitution")

_q("cost", "full", "choice",
   "Read joke. Which best describes what its ending costs the listener?",
   {"implicated": "The listener built the wrong reading themselves, from little "
                  "or nothing on the page, and is left holding it.",
    "norm_violated": "The ending leaves a breach of decency, dignity or "
                     "proportion standing.",
    "truth_exposed": "It exposes something true about the world that outlasts "
                     "the joke.",
    "none": "The listener was wrong but loses nothing; often relief."},
   "probability vector",
   "corpus cost field")

_q("fall_from_grace", "full", "noul",
   "Read joke. Does a character publicly claim some standing (piety, authority, "
   "expertise, virtue, dignity, devotion to a cause), and does the ending take "
   "that standing from them by showing something smaller or baser underneath?",
   {"true": "A claimed standing is lost.", "false": "No standing is lost."},
   "P(yes)",
   "corpus tag: fall_from_grace")

_q("punch_direction", "full", "choice",
   "Read joke. Who does it laugh at?",
   {"warranted": "Someone with power, or who brought it on themselves.",
    "the_listener": "The listener's own assumption.",
    "innocent_or_weaker": "Someone who did nothing, or has less power than the "
                          "teller.",
    "no_target": "Nobody."},
   "probability vector")

_q("animus", "full", "noul",
   "Read joke. Is its main payoff the expression of dislike or contempt for a "
   "person or group, more than the overturning of something the listener "
   "believed?",
   {"true": "Contempt is the payload.", "false": "A belief is overturned."},
   "P(yes)",
   "corpus tag: payload_is_animus")

_q("parable", "full", "noul",
   "Read joke. Does its ending hand the listener a lesson or a piece of wisdom, "
   "so that they gain an insight, without anyone being exposed or caught?",
   {"true": "A lesson is taught.", "false": "Someone is exposed or caught."},
   "P(yes)",
   "corpus tag: parable")

_q("dark_register", "full", "noul",
   "Read joke. Is its setup tender or emotional in tone (love, care, grief, "
   "family devotion), and is the ending genuinely disturbing, so that it reads as "
   "a dark short story more than a joke? A setup that is comic from the first "
   "line does not count, whatever the subject.",
   {"true": "Reads as dark fiction.", "false": "Reads as a joke."},
   "P(yes). Cap.",
   "rating notes: dark_fiction")

_q("template_shape", "full", "noul",
   "Read joke. Is its shape a common one, so that someone who has heard many "
   "jokes would know from the opening roughly how it will turn, even if they had "
   "never heard this particular joke?",
   {"true": "Familiar shape.", "false": "Unfamiliar shape."},
   "P(yes). Caps.",
   "corpus tag: well_worn_template")

_q("instance_recognized", "full", "noul",
   "Read joke. Is it a widely told joke whose ending is already well known?",
   {"true": "Widely told.", "false": "Not widely told."},
   "P(yes). Does not cap; used to discount expected_ending.",
   "corpus tag: familiarity_did_not_cap")

_q("image", "full", "choice",
   "Read joke and picture the moment its ending lands.",
   {"funny_image": "There is one clear picture, and the picture itself is funny "
                   "(a man strolling across the road with a zebra).",
    "broken_image": "The scene is hard to picture or contradicts itself.",
    "no_image": "The joke lives in the words, with nothing to picture."},
   "probability vector. A positive, never a gate.")

_q("double_duty", "full", "noul",
   "Read joke. Does one word or phrase in its ending do two separate jobs at "
   "once, both of which the joke needs? For example, a word that is both an "
   "insult to a character and the literal cause of what happened.",
   {"true": "One word does two jobs.", "false": "No word does two jobs."},
   "P(yes)")

_q("sense_fits_character", "full", "noul",
   "Read joke. If its ending turns on a word with two meanings: does one "
   "meaning describe the character or situation naturally, the way anyone would "
   "describe them without a joke in mind? Answer false if no word has two "
   "meanings.",
   {"true": "One meaning fits naturally.", "false": "No natural fit, or no "
                                                     "double meaning."},
   "P(yes). Read only when lane = puzzle.")

_q("sense_causes_oddity", "full", "noul",
   "Read joke. If its ending turns on a word with two meanings: does the other "
   "meaning directly cause the odd fact in the setup, so that the odd fact "
   "follows from it, and is not merely consistent with it? Answer false if no "
   "word has two meanings.",
   {"true": "The second meaning causes the odd fact.",
    "false": "It does not, or there is no double meaning."},
   "P(yes). Read only when lane = puzzle.")

RATING_VALUES = [1.0, 2.0, 2.75, 3.25, 4.0, 5.0]
_q("direct_score", "full", "score",
   "Read joke. How funny is it to an ordinary adult hearing it for the first "
   "time?",
   ["Not a joke, or broken.",
    "A joke's shape, with something specific wrong.",
    "Clean and small; nothing at stake. Most jokes sit here.",
    "Someone is genuinely revealed or exposed.",
    "The ending costs the listener something.",
    "The listener built the wrong scene themselves and is left holding it."],
   "Expected rating = sum(RATING_VALUES[i] * p_i). Baseline to beat.",
   "rating")

# ---------------------------------------------------------------------------
# Request building
# ---------------------------------------------------------------------------

STATES = ("opening", "endings", "decoy_match", "full")


def _wire(qid: str, examples: list | None) -> dict:
    q = Q[qid]
    instructions = q["instructions"]
    if examples:
        instructions = {"task": instructions, "examples": examples}
    body = {"type": q["type"], "instructions": instructions}
    if q["criteria"] is not None:
        body["criteria"] = q["criteria"]
    return body


def questions_for(state_name: str, examples_fn=None) -> dict:
    """Wire-format questions for one request. examples_fn(qid) -> list or None."""
    return {qid: _wire(qid, examples_fn(qid) if examples_fn else None)
            for qid, q in Q.items() if q["state"] == state_name}


def shuffle_endings(punch_normalised: str, decoys_normalised: list[str],
                    rng: random.Random) -> tuple[dict, str]:
    """Return ({"A".."E": ending}, real_letter). Store real_letter; never send it."""
    items = [(True, punch_normalised)] + [(False, d) for d in decoys_normalised]
    rng.shuffle(items)
    endings, real = {}, None
    for letter, (is_real, text) in zip("ABCDE", items):
        endings[letter] = text
        if is_real:
            real = letter
    return endings, real


def build_requests(joke_text: str, setup: str, punch: str,
                   decoys: list[str], endings_normalised: dict, real_letter: str,
                   examples_fn=None) -> dict:
    """The four Jev request bodies for one joke.

    decoys: the four raw Haiku decoys (A-D order) for the match check.
    endings_normalised: shuffled, style-matched endings for the ENDINGS call.
    """
    return {
        "opening": {"model": MODEL, "state": {"opening": setup},
                    "questions": questions_for("opening", examples_fn)},
        "endings": {"model": MODEL,
                    "state": {"opening": setup, "endings": endings_normalised},
                    "questions": questions_for("endings", examples_fn)},
        "decoy_match": {"model": MODEL,
                        "state": {"real_ending": punch,
                                  "candidates": dict(zip("ABCD", decoys))},
                        "questions": questions_for("decoy_match", examples_fn)},
        "full": {"model": MODEL, "state": {"joke": joke_text},
                 "questions": questions_for("full", examples_fn)},
    }

# ---------------------------------------------------------------------------
# Feature extraction
# ---------------------------------------------------------------------------

def features(responses: dict, real_letter: str, decoy_letters: dict) -> dict:
    """Flatten four Jev responses into one feature dict.

    decoy_letters maps the raw decoy key ("A".."D" in the decoy_match call) to
    the letter that decoy received in the shuffled ENDINGS call.
    Missing answers become None; never substitute a default.
    """
    f: dict = {}
    for name, resp in responses.items():
        for qid, a in resp.get("answers", {}).items():
            t = a.get("type")
            if t == "noul":
                f[qid] = a.get("noul")
            elif t == "choice":
                for opt, p in a.get("probabilities", {}).items():
                    f[f"{qid}.{opt}"] = p
                f[f"{qid}.confidence"] = a.get("confidence")
            elif t == "score":
                probs = {int(k): v for k, v in a.get("probabilities", {}).items()}
                for i, p in probs.items():
                    f[f"{qid}.level{i}"] = p
                f[f"{qid}.mean_level"] = a.get("score")
                f[f"{qid}.confidence"] = a.get("confidence")
                if qid == "direct_score" and probs:
                    f["direct_score.rating"] = sum(RATING_VALUES[i] * p
                                                   for i, p in probs.items())
        f[f"_model.{name}"] = resp.get("model")

    def p_end(qid, letter):
        return f.get(f"{qid}.{letter}")

    same = [decoy_letters[k] for k in "ABCD"
            if (f.get(f"decoy_matches_{k}") or 0) > 0.5]
    if p_end("expected_ending", real_letter) is not None:
        f["telegraphed"] = (p_end("expected_ending", real_letter)
                            + sum(p_end("expected_ending", l) or 0 for l in same))
    f["resolution"] = p_end("fits_all_details", real_letter)
    for qid in ("expected_ending", "fits_all_details"):
        for l in "ABCDE":
            f.pop(f"{qid}.{l}", None)
    return f

# ---------------------------------------------------------------------------
# Local checks against the documented wire limits
# ---------------------------------------------------------------------------

def validate() -> None:
    for qid, q in Q.items():
        assert q["state"] in STATES, qid
        assert q["instructions"], qid
        if q["type"] == "choice":
            assert isinstance(q["criteria"], dict) and 2 <= len(q["criteria"]) <= 255, qid
        elif q["type"] == "score":
            assert isinstance(q["criteria"], list) and 2 <= len(q["criteria"]) <= 10, qid
        elif q["type"] == "noul":
            assert q["criteria"] is None or set(q["criteria"]) == {"true", "false"}, qid
        else:
            raise AssertionError(f"{qid}: unknown type {q['type']}")
    assert len(RATING_VALUES) == len(Q["direct_score"]["criteria"])


if __name__ == "__main__":
    validate()
    for s in STATES:
        print(s, len(questions_for(s)), "questions")
    print("all", len(Q), "questions valid against the documented limits")
