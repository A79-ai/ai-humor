"""K-shot examples for every call in jev_classifiers.py.

Verbatim rule
    No corpus text is stored in this file. load(corpus_path) reads every corpus
    example verbatim from jokes.jsonl, and raises if a record is missing or a split
    point is not found in the real text. Never paste joke text in here by hand:
    retellings change the joke, and the label then belongs to a different text.

Sources and leakage
    Corpus examples are the sixteen already in kshot_examples.md, plus j094 and
    j296, all already in the judge prompt. Before the first run, confirm each
    carries in_judge_prompt=true. Non-corpus examples keep their text inline.

Provenance of each gold label
    rater      taken from the expert's diagnosis in kshot_examples.md, the rubric,
               or rating_notes.md
    user       stated by the rater in conversation
    assistant  assigned by the assistant; review before use

Rules carried over from kshot_examples.md
    - Every option of every classifier should appear at least once, or the model
      will never use it. GAPS lists the options that still have no example.
    - Every example must be checkable against the text.

examples(question_id) returns that question's examples in the request's own state shape,
ready for jev_classifiers.build_requests(..., examples_fn=examples).
"""

# ---------------------------------------------------------------------------
# Example jokes
# ---------------------------------------------------------------------------

JOKES = {
    "F1": {
        "corpus_id": "j003", "rating": 5.0,
    },
    "F2": {
        "corpus_id": "j018", "rating": 5.0,
    },
    "F3": {
        "corpus_id": "j591", "rating": 3.5,
    },
    "F4": {
        "corpus_id": "j593", "rating": 3.0,
    },
    "F5": {
        "corpus_id": "j734", "rating": 3.25,
    },
    "F6": {
        "corpus_id": "j715", "rating": 2.75,
    },
    "F7": {
        # Rated 3.25 in the corpus; corrected by the rater to 2.75.
        "corpus_id": "j745", "rating": 2.75,
    },
    "F8": {
        "corpus_id": "j655", "rating": 2.5,
    },
    "G1": {
        "corpus_id": "j511", "rating": 3.0,
    },
    "G2": {
        "corpus_id": "j083", "rating": 3.0,
    },
    "G3": {
        "corpus_id": "j480", "rating": 2.75,
    },
    "G4": {
        "corpus_id": "j464", "rating": 2.75,
    },
    "G5": {
        "corpus_id": "j486", "rating": 2.75,
    },
    "G6": {
        "corpus_id": "j424", "rating": 2.5,
    },
    "G7": {
        "corpus_id": "j571", "rating": 2.0,
    },
    "G8": {
        "corpus_id": "j517", "rating": 2.0,
    },
    # Quoted in the rubric. Corpus id unknown: find it, then switch to
    # corpus_id so the text loads verbatim.
    "R1": {
        "corpus_id": None, "rating": 3.0, "needs_corpus_id": True,
        "text": (
            "I told my wife, \"I bet you wish you still had legs like that.\" I "
            "could still hear her sobbing as I wheeled her up the ramp."
        ),
    },
    # Quoted in the judge prompt.
    "P1": {
        "corpus_id": None, "source": "judge prompt dark_fiction example", "rating": None,
        "text": (
            "My mother visited the same place every week for twenty years. She "
            "never told us it was a grave."
        ),
    },
    "P2": {"corpus_id": "j094", "rating": 2.5},
    "P3": {
        "corpus_id": None, "source": "judge prompt wry_observation example", "rating": None,
        "text": (
            "Two young fish pass an older fish who asks, \"How's the water?\" One "
            "young fish later asks the other, \"What the hell is water?\""
        ),
    },
    "P4": {"corpus_id": "j296", "rating": 2.75},
    # Outside the corpus. Wording of X3 and X4 is the assistant's.
    "X1": {
        "corpus_id": None, "rating": None,
        "text": (
            "Why did Jay love walking his pet zebra? Because then he could cross "
            "the street wherever he wanted."
        ),
    },
    "X2": {
        "corpus_id": None, "rating": None,
        "text": (
            "Why do penguins have to wear socks to their wedding? To avoid "
            "getting cold feet."
        ),
    },
    "X3": {
        "corpus_id": None, "rating": None,
        "text": (
            "Why did the orchestra conductor survive the electric chair? He was "
            "a bad conductor."
        ),
    },
    "X4": {
        "corpus_id": None, "rating": None,
        "text": (
            "Why did the teenager survive the lightning strike? He was grounded."
        ),
    },
    "X5": {
        "corpus_id": None, "rating": None,
        "text": (
            "Why did the suicide bomber choose to blow up a nunnery? Just in case "
            "heaven was running low on virgins."
        ),
    },
    "X6": {
        "corpus_id": None, "rating": None,
        "text": (
            "A chef famous for a secret recipe is asked on camera what's in it. "
            "His hand slips, the pan tips, and a pile of beans slides across the "
            "counter."
        ),
    },
}

# ---------------------------------------------------------------------------
# Haiku: split. punch_start is the first words of the punch; load() checks it
# appears exactly once in the verbatim text, and derives setup and punch from it.
# ---------------------------------------------------------------------------

SPLIT_EXAMPLES = [
    {"joke": "G1", "punch_start": "Apparently Charity",
     "note": "Last sentence."},
    {"joke": "F5", "punch_start": "but she couldn't",
     "note": "Only the last clause. The start of the sentence still reads the old way."},
    {"joke": "X1", "punch_start": "Because then",
     "note": "Riddle: the answer is the punch."},
    {"joke": "F2", "punch_start": "My name is Tucker",
     "note": "The punch can be an unfinished line the listener completes."},
]

# ---------------------------------------------------------------------------
# Haiku: decoys. Setups are derived from the verbatim text at load time.
# ---------------------------------------------------------------------------

DECOY_EXAMPLES = [
    {"joke": "G1", "punch_start": "Apparently Charity",
     "endings": [
         "She had always called him the most generous man she knew.",
         "She had been counting on the house.",
         "She had helped him choose the charities herself.",
         "It turned out she had already spent her share.",
     ]},
    {"joke": "X1", "punch_start": "Because then",
     "endings": [
         "Because everyone in town stopped to stare at him.",
         "Because the zebra loved it even more than he did.",
         "Because it was the only exercise he ever got.",
         "Because no one else in the neighbourhood had one.",
     ]},
]

# ---------------------------------------------------------------------------
# Jev: setup group. Decoys sit under their letters; load() puts the verbatim
# punch under real_letter. real_letter is bookkeeping, never shown to the model.
# Decoys were written against the retold versions of F6 and F7: re-read them
# against the verbatim setups after load() and rewrite any that no longer fit.
# ---------------------------------------------------------------------------

SETUP_EXAMPLES = [
    {"joke": "G1", "punch_start": "Apparently Charity", "real_letter": "B",
     "decoys": {
         "A": "She had been counting on the house.",
         "C": "She had helped him choose the charities herself.",
         "D": "She had always called him the most generous man she knew.",
         "E": "It turned out she had already spent her share.",
     },
     "gold": {"expected_ending": ("D", "rater: belief is that the aunt is grieving"),
              "fits_all_details": ("B", "rater: 'charity' and the tears are both reassigned"),
              "several_readings": ("no", "rater"),
              "already_suspicious": ("no", "rater")}},
    {"joke": "F6", "punch_start": "'Oh,' she said", "real_letter": "D",
     "decoys": {
         "A": "A boy swam out from under it, laughing.",
         "B": "He realised it was caught in an eddy.",
         "C": "Then a fish surfaced underneath it.",
         "E": "Someone on the porch said the wind always does that on the river.",
     },
     "gold": {"expected_ending": ("B", "assistant"),
              "fits_all_details": ("D", "assistant: the back-and-forth is mowing"),
              "several_readings": ("no", "rater: curious, not torn"),
              "already_suspicious": ("no", "rater")}},
    {"joke": "G4", "punch_start": "The furnace", "real_letter": "C",
     "decoys": {
         "A": "The inspector agreed with him.",
         "B": "We bought the house that same week.",
         "D": "The carpet down there was brand new.",
         "E": "He said it with a straight face.",
     },
     "gold": {"expected_ending": ("C", "rater: confirmation, not correction"),
              "fits_all_details": ("C", "assistant"),
              "several_readings": ("no", "rater"),
              "already_suspicious": ("yes", "rater: 'said' frames the claim as doubtful")}},
    {"joke": "F7", "punch_start": "The man replies", "real_letter": "C",
     "decoys": {
         "A": "The man says, \"Don't worry, we're nearly at the campsite.\"",
         "B": "The man takes his hand and keeps walking.",
         "D": "The man says nothing.",
         "E": "The man hands him a flashlight.",
     },
     "gold": {"expected_ending": ("C", "rater: obvious twist"),
              "fits_all_details": ("C", "assistant"),
              "several_readings": ("no", "assistant"),
              "already_suspicious": ("yes", "rater: ominous from the first clause")}},
    {"joke": "X1", "punch_start": "Because then", "real_letter": "D",
     "decoys": {
         "A": "Because the zebra loved it even more than he did.",
         "B": "Because everyone in town stopped to stare at him.",
         "C": "Because it was the only exercise he ever got.",
         "E": "Because no one else in the neighbourhood had one.",
     },
     "gold": {"expected_ending": ("B", "assistant"),
              "fits_all_details": ("D", "assistant"),
              "several_readings": ("no", "assistant"),
              "already_suspicious": ("no", "assistant")}},
]

DECOY_MATCH_EXAMPLES = [
    {"decoy": "Two weeks after we moved in, the basement flooded.",
     "real": "The furnace was sitting on cinder blocks.",
     "gold": ("yes", "assistant: both say it floods")},
    {"decoy": "She had been counting on the house.",
     "real": "Apparently Charity is 27 and lives in Scottsdale.",
     "gold": ("no", "assistant")},
]

# ---------------------------------------------------------------------------
# Jev: full-text classifiers. (joke key, gold label, provenance)
# ---------------------------------------------------------------------------

KSHOT = {
    # structure
    "lane": [
        ("F3", "belief_correction", "rater"),
        ("G1", "belief_correction", "rater"),
        ("F5", "convergence", "rater"),
        ("F6", "puzzle", "assistant: relabelled under the new lane set"),
        ("X1", "puzzle", "user"),
        ("X3", "puzzle", "user"),
        ("P4", "conceit", "judge prompt calls it a label-activation conceit"),
        ("P3", "wry", "judge prompt"),
    ],
    "setup_grant": [
        ("F3", 0, "assistant"),
        ("G1", 0, "assistant"),
        ("X1", 1, "user: implausible setup is allowed"),
        ("F6", 1, "assistant"),
        ("P2", 2, "rater: incoherent premise"),
    ],
    "needs_new_coincidence": [
        ("G1", "no", "assistant"),
        ("X1", "no", "assistant: one premise, the punch follows from it"),
        ("X5", "no", "assistant: follows from his own beliefs"),
        ("F6", "no", "assistant: the punch is the puzzle's answer, which does not count"),
        ("X6", "yes", "assistant: the hand slips at the exact moment"),
    ],
    "needs_several_coincidences": [
        ("G1", "no", "assistant"),
        ("X6", "no", "assistant: one grant, not several"),
    ],
    "correction_named": [
        ("F4", "yes", "rater: names the corrected frame"),
        ("G8", "yes", "rater"),
        ("F3", "no", "rater: a job title, reader rebuilds the scene"),
        ("G1", "no", "rater"),
    ],
    "punch_introduces_context": [
        ("F3", "no", "rater: one fact recasts the scene"),
        ("G1", "no", "rater"),
        ("G6", "yes", "rater: punch never establishes what Northstar is"),
    ],
    "forced_scene": [
        ("P2", "yes", "rater"),
        ("X6", "yes", "assistant"),
        ("F3", "no", "rater: natural scene"),
        ("G3", "no", "assistant"),
    ],
    "distance_to_click": [
        ("F4", "instant", "rater"),
        ("G3", "instant", "rater"),
        ("F5", "a_beat", "rater"),
        ("G1", "a_beat", "rater"),
        ("F2", "real_work", "rater"),
        ("F3", "real_work", "rater"),
        ("G5", "does_not_resolve", "rater"),
        ("G6", "does_not_resolve", "rater"),
    ],
    # payoff
    "pivot": [
        ("F7", "escalation", "assistant: walk in the woods to murder"),
        ("G2", "escalation", "assistant: reconciliation to obsession"),
        ("F4", "deescalation", "assistant: God to the rink manager"),
        ("F3", "deescalation", "assistant: a funeral to a septic tank"),
        ("G5", "none", "rater: second frame not established"),
    ],
    "cost": [
        ("F1", "implicated", "rater"),
        ("F2", "implicated", "rater"),
        ("F3", "norm_violated", "rater"),
        ("F5", "norm_violated", "rater"),
        ("G1", "norm_violated", "rater"),
        ("F4", "none", "rater"),
        ("G3", "none", "rater"),
        ("G4", "none", "rater: a suspicion confirmed"),
    ],
    "fall_from_grace": [
        ("F5", "yes", "rater"),
        ("G1", "yes", "rater"),
        ("G2", "yes", "rater"),
        ("X5", "yes", "user"),
        ("F3", "no", "rater"),
        ("F8", "no", "rater: taught, not demoted"),
        ("G3", "no", "rater"),
    ],
    "punch_direction": [
        ("F5", "warranted", "rater"),
        ("X5", "warranted", "user: laughs at the bomber's vanity"),
        ("F1", "the_listener", "rater: the reader is implicated"),
        ("F2", "the_listener", "rater"),
        ("R1", "innocent_or_weaker", "rater: loses half a point for it"),
        ("G3", "no_target", "rater: nobody exposed"),
    ],
    "animus": [
        ("X5", "no", "user"),
        ("F5", "no", "assistant"),
        ("G1", "no", "assistant"),
    ],
    "parable": [
        ("F8", "yes", "rater: 'sounds like preaching'"),
        ("G1", "no", "rater"),
        ("F3", "no", "assistant"),
    ],
    "dark_register": [
        ("P1", "yes", "judge prompt"),
        ("X5", "no", "user: comic from the first line"),
        ("F7", "no", "assistant: ominous, not tender"),
        ("G1", "no", "assistant"),
    ],
    # form
    "template_shape": [
        ("G4", "yes", "rater"),
        ("G8", "yes", "rater"),
        ("G1", "no", "rater"),
        ("F3", "no", "rater"),
    ],
    "instance_recognized": [
        ("F1", "yes", "assistant: widely told"),
        ("F4", "yes", "assistant"),
        ("G1", "no", "generated for the corpus"),
        ("G2", "no", "generated for the corpus"),
    ],
    "image": [
        ("X1", "funny_image", "user"),
        ("X2", "funny_image", "user"),
        ("G5", "broken_image", "rater: 'not even sure what this means'"),
        ("G8", "no_image", "assistant"),
        ("G3", "no_image", "assistant"),
    ],
    "double_duty": [
        ("X3", "yes", "assistant: 'bad' is both the insult and the physics"),
        ("G3", "no", "assistant"),
        ("F4", "no", "assistant"),
    ],
    "sense_fits_character": [
        ("X3", "yes", "user: conductor as musician"),
        ("X1", "yes", "user: the pet zebra itself"),
        ("X2", "yes", "user: wedding nerves"),
        ("X4", "yes", "assistant: a grounded teenager"),
    ],
    "sense_causes_oddity": [
        ("X3", "yes", "user: poor conductors survive the current"),
        ("X1", "yes", "user: a zebra makes a crossing"),
        ("X2", "yes", "user: literally cold feet need socks"),
        ("X4", "no", "assistant: grounding does not protect you from lightning"),
    ],
    "direct_score": [
        (key, JOKES[key]["rating"], "rater")
        for key in ["F1", "F3", "F4", "F5", "F6", "F7", "F8",
                    "G1", "G3", "G5", "G6", "G7", "G8", "R1"]
    ],
}

# Options with no example yet. Fill these from the corpus before the first run.
GAPS = {
    "lane": ["callback (take one from the corpus callback lane)"],
    "setup_grant": ["level 3, more than one impossibility"],
    "needs_several_coincidences": ["yes"],
    "pivot": ["lateral (j122, the seance and the medium's wife)"],
    "cost": ["truth_exposed"],
    "animus": ["yes (the crude and ingenious instances behind the animus finding)"],
    "forced_scene": ["yes from rater-diagnosed text: j864 horse thief, j867 policeman"],
}

# ---------------------------------------------------------------------------

import json
from pathlib import Path

CORPUS_DEFAULT = Path(__file__).resolve().parent.parent / "data" / "jokes.jsonl"
_loaded = False


def _split(text: str, punch_start: str, where: str) -> tuple[str, str]:
    n = text.count(punch_start)
    if n != 1:
        raise ValueError(f"{where}: punch_start {punch_start!r} found {n} times "
                         f"in the verbatim text; fix punch_start")
    i = text.index(punch_start)
    return text[:i].rstrip(), text[i:].strip()


def load(corpus_path: Path | str = CORPUS_DEFAULT) -> None:
    """Fill every corpus example with its verbatim text and derive all splits.

    Raises on a missing record, a missing text, or a split point that is not
    found exactly once. Nothing is rendered until this has run.
    """
    global _loaded
    records = {}
    for line in Path(corpus_path).read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            records[r["id"]] = r
    for key, j in JOKES.items():
        cid = j.get("corpus_id")
        if cid:
            if cid not in records or not records[cid].get("text"):
                raise KeyError(f"{key}: corpus record {cid} missing or has no text")
            j["text"] = records[cid]["text"]
            rated = records[cid].get("rating")
            if rated is not None and j["rating"] is not None and float(rated) != j["rating"]:
                print(f"note {key} ({cid}): corpus rating {rated}, this file {j['rating']}")
        elif j.get("needs_corpus_id"):
            print(f"warning {key}: corpus id unknown, text is a quotation and may "
                  f"not be verbatim; excluded from render")
        if not j.get("text") and not j.get("needs_corpus_id"):
            raise ValueError(f"{key}: no text")
    for ex in SPLIT_EXAMPLES + DECOY_EXAMPLES:
        ex["setup"], ex["punch"] = _split(JOKES[ex["joke"]]["text"], ex["punch_start"], ex["joke"])
    for ex in SETUP_EXAMPLES:
        setup, punch = _split(JOKES[ex["joke"]]["text"], ex["punch_start"], ex["joke"])
        ex["setup"] = setup
        endings = dict(ex["decoys"])
        endings[ex["real_letter"]] = punch
        ex["endings"] = dict(sorted(endings.items()))
    _loaded = True


def _usable(key: str) -> bool:
    return bool(JOKES[key].get("text")) and not JOKES[key].get("needs_corpus_id")


_SETUP_QIDS = ("expected_ending", "fits_all_details")
_OPENING_QIDS = ("several_readings", "already_suspicious")


def _answer(qid: str, label):
    """Convert a stored label to the form the question's type uses."""
    import jev_classifiers as jc
    q = jc.Q[qid]
    if q["type"] == "noul":
        return {"yes": "true", "no": "false"}[label]
    if q["type"] == "score":
        return q["criteria"][label] if qid != "direct_score" else _nearest_level(label)
    return label


def _nearest_level(rating: float) -> str:
    import jev_classifiers as jc
    vals = jc.RATING_VALUES
    i = min(range(len(vals)), key=lambda j: abs(vals[j] - rating))
    return jc.Q["direct_score"]["criteria"][i]


def examples(qid: str) -> list | None:
    """Examples for one Jev question, as the instructions.examples list.

    Pass this as examples_fn to jev_classifiers.build_requests. Each example
    carries the same state shape as the real request, so the model sees what
    it will be asked about.
    """
    if not _loaded:
        raise RuntimeError("call load(corpus_path) first: examples must be verbatim")
    if qid in _SETUP_QIDS:
        return [{"state": {"opening": ex["setup"], "endings": ex["endings"]},
                 "answer": ex["gold"][qid][0]} for ex in SETUP_EXAMPLES]
    if qid in _OPENING_QIDS:
        return [{"state": {"opening": ex["setup"]},
                 "answer": _answer(qid, ex["gold"][qid][0])} for ex in SETUP_EXAMPLES]
    if qid.startswith("decoy_matches_"):
        k = qid[-1]
        return [{"state": {"real_ending": ex["real"], "candidates": {k: ex["decoy"]}},
                 "answer": _answer(qid, ex["gold"][0])} for ex in DECOY_MATCH_EXAMPLES]
    if qid not in KSHOT:
        return None
    return [{"state": {"joke": JOKES[key]["text"]}, "answer": _answer(qid, label)}
            for key, label, _ in KSHOT[qid] if _usable(key)]


if __name__ == "__main__":
    import sys
    import jev_classifiers as jc
    if len(sys.argv) > 1:
        load(sys.argv[1])
        print("loaded verbatim texts from", sys.argv[1])
    special = set(_SETUP_QIDS) | set(_OPENING_QIDS)
    missing = [q for q in jc.Q if q not in KSHOT and q not in special
               and not q.startswith("decoy_matches_")]
    print("questions without examples:", missing or "none")
    for qid, labels in KSHOT.items():
        if qid not in jc.Q:
            print(f"stale KSHOT key: {qid}")
            continue
        q = jc.Q[qid]
        if q["type"] == "choice":
            seen = {lab for _, lab, _ in labels}
            unseen = [o for o in q["criteria"] if o not in seen]
            if unseen:
                print(f"{qid}: no example for {unseen}")
        elif q["type"] == "noul":
            seen = {lab for _, lab, _ in labels}
            if seen != {"yes", "no"}:
                print(f"{qid}: examples only for {sorted(seen)}")
    review = sum(1 for v in KSHOT.values() for _, _, p in v if p.startswith("assistant"))
    total = sum(len(v) for v in KSHOT.values())
    print(f"assistant-labelled examples to review: {review} of {total}")
