#!/usr/bin/env python3
"""
Standalone assertions for the joke repair eval harness.

Run with: python3 jokes/tests/test_repair_eval.py
"""
import json
import pathlib
import random
import sys

REPO = pathlib.Path(__file__).parent.parent.parent
JOKES_DIR = REPO / "jokes"
DATA_DIR = JOKES_DIR / "data"

sys.path.insert(0, str(REPO))
from jokes.jokelab.shaping import DEGRADATIONS
from jokes.jokelab.rl import repair_type
from jokes.repair_eval.run import (
    build_prompt, prompt_safe, sample_rows, H0_TEMPLATE, PILOT_IDS
)


def load_jsonl(path: pathlib.Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def test_operators_map_to_repair_type() -> None:
    dv2 = load_jsonl(DATA_DIR / "degradations_v2.jsonl")
    rls = load_jsonl(DATA_DIR / "rl_salvaged.jsonl")
    for row in dv2:
        rt = repair_type(row["operator"])
        assert rt is not None, f"dv2 operator has no repair_type: {row['operator']}"
    for row in rls:
        rt = repair_type(row["operator"])
        assert rt is not None, f"rls operator has no repair_type: {row['operator']}"


def test_originals_present_and_nonempty() -> None:
    # dv2 was built on an earlier corpus snapshot; the dv2 `original` field
    # is authoritative for repair — we don't require it to match jokes.jsonl
    dv2 = load_jsonl(DATA_DIR / "degradations_v2.jsonl")
    rls = load_jsonl(DATA_DIR / "rl_salvaged.jsonl")
    for row in dv2:
        orig = row.get("original", "")
        assert orig and len(orig.split()) >= 3, f"Missing/short original for dv2 {row['joke_id']}"
    for row in rls:
        orig = row.get("original", "")
        assert orig and len(orig.split()) >= 3, f"Missing/short original for rls {row['joke_id']}"


def test_pilot_ids_in_dev() -> None:
    dv2 = load_jsonl(DATA_DIR / "degradations_v2.jsonl")
    dev_ids = {r["joke_id"] for r in dv2 if r["split"] == "dev"}
    for pid in PILOT_IDS:
        assert pid in dev_ids, f"Pilot ID {pid} not in dv2 dev split"


def test_prompt_safe_false_when_original_in_prompt() -> None:
    row = {"joke_id": "j001", "original": "Why did the chicken cross the road? To get to the other side."}
    prompt = H0_TEMPLATE + f"\n\nJoke:\n{row['original']}"
    assert not prompt_safe(prompt, row), "Expected prompt_safe=False when original text is in prompt"


def test_prompt_safe_true_when_original_not_in_prompt() -> None:
    row = {"joke_id": "j001", "original": "Why did the chicken cross the road? To get to the other side."}
    prompt = H0_TEMPLATE + "\n\nJoke:\nSome completely different text that doesn't match."
    assert prompt_safe(prompt, row), "Expected prompt_safe=True when original text is absent"


def test_h0_template_no_joke_id_placeholder() -> None:
    placeholders = ["{joke_id}", "{id}", "joke_id", "j001"]
    for p in placeholders:
        assert p not in H0_TEMPLATE, f"H0 template should not contain '{p}'"


def test_sampling_is_deterministic() -> None:
    dv2 = load_jsonl(DATA_DIR / "degradations_v2.jsonl")
    rls = load_jsonl(DATA_DIR / "rl_salvaged.jsonl")

    corpus: dict[str, dict] = {}
    for line in (DATA_DIR / "jokes.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip():
            j = json.loads(line)
            corpus[j["id"]] = j

    dv2_dev = [r for r in dv2 if r["split"] == "dev"]
    rls_dev = [r for r in rls if r.get("split") == "dev"]

    s1 = sample_rows(dv2_dev, rls_dev, corpus, seed=42)
    s2 = sample_rows(dv2_dev, rls_dev, corpus, seed=42)

    ids1 = [r["joke_id"] for r in s1["dv2"]]
    ids2 = [r["joke_id"] for r in s2["dv2"]]
    assert ids1 == ids2, "sample_rows with same seed should return same rows"


def test_build_prompt_no_original_leak() -> None:
    dv2 = load_jsonl(DATA_DIR / "degradations_v2.jsonl")
    dev_dv2 = [r for r in dv2 if r["split"] == "dev"]
    for row in dev_dv2[:5]:
        for level in range(4):
            prompt = build_prompt(row, level)
            orig = row["original"]
            assert orig not in prompt, f"Original leaked into H{level} prompt for {row['joke_id']}"


if __name__ == "__main__":
    tests = [
        test_operators_map_to_repair_type,
        test_originals_present_and_nonempty,
        test_pilot_ids_in_dev,
        test_prompt_safe_false_when_original_in_prompt,
        test_prompt_safe_true_when_original_not_in_prompt,
        test_h0_template_no_joke_id_placeholder,
        test_sampling_is_deterministic,
        test_build_prompt_no_original_leak,
    ]
    for t in tests:
        name = t.__name__
        try:
            t()
            print(f"  OK  {name}")
        except AssertionError as e:
            print(f"FAIL  {name}: {e}", file=sys.stderr)
            sys.exit(1)
        except Exception as e:
            print(f"ERR   {name}: {e}", file=sys.stderr)
            sys.exit(1)

    print("\nAll assertions passed.")
