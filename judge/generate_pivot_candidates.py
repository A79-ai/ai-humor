"""Generate pivot phrase candidates using Claude.

Asks Claude to list English idioms/polysemous phrases and find natural dual
subjects for each — the criterion from the cold feet analysis:
  - figurative reading is about human behavior, emotion, or weakness
  - literal reading applies naturally to some specific subject class
  - the subject's literal trait EXPLAINS the figurative behavior without strain

Writes data/pivot_candidates.jsonl — candidates for human review before
promotion to pivot_phrases.jsonl.

Usage:
    python generate_pivot_candidates.py --api-key sk-ant-...
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).parent
DATA = HERE.parent / "data"

sys.path.insert(0, str(HERE))
import judge as _judge

PROMPT = """\
I'm building a collection of "pivot phrases" for a computational humor benchmark.

A pivot phrase is a word or short phrase with two distinct readings — one figurative \
(the conventional meaning) and one literal — where both readings can be simultaneously \
true for some specific subject class.

The gold standard example:
  Phrase: "cold feet"
  Figurative: hesitation/anxiety before a commitment (especially marriage)
  Literal: feet that are physically cold
  Best subject: penguins — they literally have cold feet AND can plausibly hesitate \
at a wedding
  Resulting joke: "Why do penguins have such long engagements? Cold feet."
  Quality: HIGH — the literal trait naturally explains the figurative behavior

What makes a pivot phrase HIGH quality:
- The subject class has the literal property AS A NATURAL FACT, not a stretch
- The figurative behavior is something the subject class WOULD plausibly display
- The literal fact EXPLAINS the figurative behavior — it's not just a coincidence
- The two readings are semantically far enough apart to surprise

What makes a pivot phrase LOW quality:
- The dual reading exists but no natural subject class earns both
- The literal reading is too obvious (a carpenter "hitting the nail on the head")
- The subject is forced or requires explanation

Generate 120 English idioms or polysemous phrases. For each:
1. State the phrase
2. State the figurative reading
3. State the literal reading
4. Propose the best dual subject (the one where both readings apply most naturally)
5. Write the simplest possible joke using it (setup → punchline)
6. Rate the quality: HIGH / MEDIUM / LOW

Include adult-register idioms (double entendres, euphemisms for sex or death are fine) \
but nothing gross or crude.

Format as a JSON array:
[
  {
    "phrase": "cold feet",
    "figurative": "hesitation before a commitment",
    "literal": "feet that are physically cold",
    "subject": "penguins",
    "joke": "Why do penguins have such long engagements? Cold feet.",
    "quality": "HIGH",
    "notes": "penguins literally have cold feet; a penguin wedding makes the figurative hesitation natural"
  },
  ...
]

Respond with ONLY the JSON array. No prose before or after."""


def main() -> None:
    ap = argparse.ArgumentParser(description="Generate pivot phrase candidates")
    ap.add_argument("--api-key", help="Anthropic API key")
    ap.add_argument("--out", type=Path, default=DATA / "pivot_candidates.jsonl")
    args = ap.parse_args()

    api_key = args.api_key or os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        sys.exit("ERROR: provide --api-key or set ANTHROPIC_API_KEY")

    client = _judge.anthropic.Anthropic(api_key=api_key)

    print("Generating pivot phrase candidates...")
    response = client.messages.create(
        model="claude-sonnet-5-6",
        max_tokens=8000,
        messages=[{"role": "user", "content": PROMPT}],
    )

    raw = response.content[0].text.strip()
    if raw.startswith("```"):
        parts = raw.split("```")
        raw = parts[1].lstrip("json").strip() if len(parts) > 1 else raw

    try:
        candidates = json.loads(raw)
    except json.JSONDecodeError as e:
        print(f"Parse error: {e}")
        print("Raw response saved to pivot_candidates_raw.txt")
        (DATA / "pivot_candidates_raw.txt").write_text(raw)
        sys.exit(1)

    # Merge with existing corpus pivot phrases
    existing_phrases = set()
    if (DATA / "pivot_phrases.jsonl").exists():
        with open(DATA / "pivot_phrases.jsonl") as f:
            for line in f:
                p = json.loads(line)
                if p.get("phrase"):
                    existing_phrases.add(p["phrase"].lower())

    new_candidates = []
    skipped = 0
    for c in candidates:
        phrase = c.get("phrase", "").strip()
        if phrase.lower() in existing_phrases:
            skipped += 1
            continue
        new_candidates.append({
            "phrase": phrase,
            "move": "idiom_literalisation",
            "figurative": c.get("figurative", ""),
            "literal": c.get("literal", ""),
            "subject": c.get("subject", ""),
            "joke": c.get("joke", ""),
            "quality": c.get("quality", "MEDIUM").upper(),
            "notes": c.get("notes", ""),
            "source": "generated",
            "example_joke_id": None,
            "example_score": None,
            "example_text": c.get("joke", ""),
            "reading_summary": f"Figurative: {c.get('figurative','')}. Literal: {c.get('literal','')}.",
        })

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        for c in new_candidates:
            f.write(json.dumps(c) + "\n")

    print(f"Generated {len(candidates)} candidates")
    print(f"  Skipped {skipped} already in corpus")
    print(f"  Wrote {len(new_candidates)} new candidates to {args.out}")

    for quality in ("HIGH", "MEDIUM", "LOW"):
        n = sum(1 for c in new_candidates if c["quality"] == quality)
        print(f"  {quality}: {n}")

    print("\nHIGH quality candidates:")
    for c in new_candidates:
        if c["quality"] == "HIGH":
            print('  "{}" → {}: {}'.format(c["phrase"], c["subject"], c["joke"]))


if __name__ == "__main__":
    main()
