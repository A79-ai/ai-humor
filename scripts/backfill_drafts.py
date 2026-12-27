#!/usr/bin/env python3
"""
Backfill reasoning_draft for jokes that have reasoning but no structured draft.

Treats existing reasoning as a clue — may be partial analysis, a single pivot note,
or session/pipeline noise. Uses high-quality existing drafts as kshot examples to
calibrate what good output looks like. Leaves fields empty when nothing fits.

Usage:
    python3 jokes/scripts/backfill_drafts.py
    python3 jokes/scripts/backfill_drafts.py --id j619      # single joke
    python3 jokes/scripts/backfill_drafts.py --dry-run      # count only
    python3 jokes/scripts/backfill_drafts.py --overwrite    # redo existing drafts too
    python3 jokes/scripts/backfill_drafts.py --no-reasoning # include jokes with no reasoning too
"""
import argparse
import json
import os
import pathlib
import random
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
_PROJECT_ROOT = ROOT.parent

_dotenv = _PROJECT_ROOT / ".env"
if _dotenv.exists():
    for _line in _dotenv.read_text().splitlines():
        _line = _line.strip()
        if _line and not _line.startswith("#") and "=" in _line:
            _k, _, _v = _line.partition("=")
            os.environ.setdefault(_k.strip(), _v.strip().strip('"').strip("'"))

import anthropic

DATA = ROOT / "data" / "jokes.jsonl"
_client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

_SYSTEM_HEADER = """\
You annotate jokes for a humor dataset. Produce five fields as a JSON object.

belief  – What the setup installs as the reader's confident prediction. One sentence.
pivot   – Which word, image, or fact overturns that prediction, and to what reading. One sentence or short phrase.
verdict – Why the flip works, or exactly what breaks it. One honest sentence.
craft   – A specific structural note about delivery or construction, if one exists. One short clause.
hint    – Quality of the existing notes as a clue: "solid" (real reasoning I used as the core), "partial" (a clue I incorporated), "none" (noise, pipeline output, or empty — generated fresh).

Style rules:
- 15 words max per field (except hint, which is one of the three values above).
- Leave a field as "" when nothing in the joke warrants it. Do not force-fit. craft is frequently empty.
- No praise words (clever, earned, brilliant, satisfying, subverts).
- No LLM filler (plants, resonates, hinges on, plays on, escalation, menace, undercuts).
- No em-dashes. Short sentences. Direct and blunt.
- Low rating → verdict explains what fails, not what almost works.

You are given the joke text plus "Existing notes" — prior partial analysis from a session.
Existing notes can be:
  - Solid partial analysis (prose reasoning, maybe missing structure): use it as the core → hint="solid"
  - A single clue ("'Then' marks the pivot", "idiom/literal split"): incorporate that clue → hint="partial"
  - Gate-failure or pipeline output ("GATE 1 FAILURE", "isGap", "User confirmed"): ignore it, generate fresh → hint="none"
  - Session noise ("User confirmed the analysis"): ignore it, generate fresh → hint="none"
  - Empty or absent: generate fresh from the joke alone → hint="none"

Respond with ONLY a JSON object: {"belief": "...", "pivot": "...", "verdict": "...", "craft": "...", "hint": "none"}

---
Examples:
"""

_EXAMPLE_TEMPLATE = """\
Joke ({id}, rating={rating}, {src}):
> {text}

Existing notes:
{reasoning}

Output:
{draft}

---
"""


def _combine_draft(d: dict) -> str:
    return " ".join(v for k in ("belief", "pivot", "verdict", "craft") if (v := d.get(k, "").strip()))


def _select_kshot(jokes: list[dict], n: int = 10, seed: int = 7) -> list[dict]:
    """Pick n diverse examples, prioritising ones the user actually edited."""
    rng = random.Random(seed)
    good = [
        j for j in jokes
        if j.get("reasoning_draft")
        and j.get("reasoning", "").strip()
        and len(j["reasoning"].split()) > 8
        and all(j["reasoning_draft"].get(k) for k in ("belief", "pivot", "verdict"))
    ]
    if not good:
        return []

    # Separate user-edited (reasoning differs from draft concat) from untouched batch output
    user_edited = [j for j in good if j["reasoning"].strip() != _combine_draft(j["reasoning_draft"])]
    edited_ids  = {j["id"] for j in user_edited}
    batch_only  = [j for j in good if j["id"] not in edited_ids]

    def _pick_diverse(pool: list, count: int) -> list:
        buckets = {
            "high": [j for j in pool if j.get("rating", 0) >= 3.5],
            "mid":  [j for j in pool if 2.75 <= j.get("rating", 0) < 3.5],
            "low":  [j for j in pool if j.get("rating", 0) < 2.75],
        }
        out = []
        per_bucket = max(1, count // 3)
        for pool_ in buckets.values():
            out.extend(rng.sample(pool_, min(per_bucket, len(pool_))))
        remaining = [j for j in pool if j not in out]
        while len(out) < count and remaining:
            pick = rng.choice(remaining)
            out.append(pick)
            remaining.remove(pick)
        return out[:count]

    # Fill mostly from user-edited, top up from batch if needed
    picks = _pick_diverse(user_edited, min(n, len(user_edited)))
    if len(picks) < n:
        picks += _pick_diverse([j for j in batch_only if j not in picks], n - len(picks))

    # Ensure at least one empty-craft example
    if not any(not j["reasoning_draft"].get("craft", "").strip() for j in picks):
        no_craft = [j for j in good if not j["reasoning_draft"].get("craft", "").strip() and j not in picks]
        if no_craft:
            picks[-1] = rng.choice(no_craft)

    return picks[:n]


def _build_system(kshot: list[dict]) -> str:
    parts = [_SYSTEM_HEADER]
    for j in kshot:
        d = j["reasoning_draft"]
        draft_obj = {k: d.get(k, "") for k in ("belief", "pivot", "verdict", "craft")}
        parts.append(_EXAMPLE_TEMPLATE.format(
            id=j["id"],
            rating=j.get("rating", "?"),
            src="generated" if j.get("is_generated") else "found",
            text=j["text"],
            reasoning=j["reasoning"].strip(),
            draft=json.dumps(draft_obj),
        ))
    return "".join(parts)


def annotate(joke: dict, system: str) -> dict:
    notes = joke.get("reasoning", "").strip() or "(none)"
    prompt = (
        f"Joke ({joke['id']}, rating={joke.get('rating', '?')}, "
        f"{'generated' if joke.get('is_generated') else 'found'}):\n"
        f"> {joke['text']}\n\n"
        f"Existing notes:\n{notes}"
    )
    msg = _client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=400,
        system=system,
        messages=[{"role": "user", "content": prompt}],
        timeout=30,
    )
    raw = msg.content[0].text.strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1].lstrip("json").strip()
    result = json.loads(raw)
    draft = {k: result.get(k, "") for k in ("belief", "pivot", "verdict", "craft")}
    hint = result.get("hint", "none")
    if hint not in ("solid", "partial", "none"):
        hint = "none"
    return draft, hint


def load_jokes() -> list[dict]:
    return [json.loads(l) for l in open(DATA, encoding="utf-8") if l.strip()]


def _write_jokes(jokes: list) -> None:
    tmp = DATA.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        for j in jokes:
            f.write(json.dumps(j, ensure_ascii=False) + "\n")
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(DATA)


def patch_joke(joke_id: str, fields: dict) -> None:
    """Fresh read → apply fields to one joke → atomic write. Safe against concurrent edits."""
    jokes = load_jokes()
    for j in jokes:
        if j["id"] == joke_id:
            j.update(fields)
            break
    _write_jokes(jokes)


def needs_work(j: dict, overwrite: bool, include_no_reasoning: bool) -> bool:
    has_reasoning = bool(j.get("reasoning", "").strip())
    if not has_reasoning and not include_no_reasoning:
        return False
    if overwrite:
        return True
    return not j.get("reasoning_draft")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--id", help="Process a single joke ID only")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--overwrite", action="store_true", help="Redo existing drafts too")
    ap.add_argument("--no-reasoning", action="store_true",
                    help="Also include jokes with no existing reasoning")
    ap.add_argument("--limit", type=int, default=0,
                    help="Stop after N jokes (for sampling runs)")
    args = ap.parse_args()

    jokes = load_jokes()

    if args.id:
        match = next((j for j in jokes if j["id"] == args.id), None)
        if not match:
            print(f"ID {args.id!r} not found", file=sys.stderr)
            sys.exit(1)
        targets = [match]
    else:
        targets = [j for j in jokes if needs_work(j, args.overwrite, args.no_reasoning)]

    if args.limit and args.limit < len(targets):
        targets = targets[:args.limit]

    kshot = _select_kshot(jokes)
    system = _build_system(kshot)

    user_edited_count = sum(
        1 for j in kshot
        if j.get("reasoning_draft") and j.get("reasoning", "").strip()
        and j["reasoning"].strip() != _combine_draft(j["reasoning_draft"])
    )
    print(f"{len(targets)} jokes to annotate  |  {len(kshot)} kshot examples ({user_edited_count} user-edited)")
    if args.dry_run or not targets:
        if args.dry_run:
            print("(dry run — no changes)")
        return

    errors = 0
    for i, j in enumerate(targets, 1):
        notes_preview = (j.get("reasoning") or "(none)")[:60].replace("\n", " ")
        print(f"[{i}/{len(targets)}] {j['id']}  notes={notes_preview!r}", end=" ", flush=True)
        try:
            draft, hint = annotate(j, system)
            patch_joke(j["id"], {"reasoning_draft": draft, "reviewed": False, "hint_quality": hint})
            filled = sum(1 for v in draft.values() if v)
            print(f"→ {filled}/4 fields  hint={hint}")
        except Exception as e:
            print(f"→ ERROR: {e}")
            errors += 1
        if i < len(targets):
            time.sleep(0.3)

    final = load_jokes()
    done = sum(1 for j in final if j.get("reasoning_draft"))
    hint_counts = {}
    for j in final:
        hq = j.get("hint_quality")
        if hq:
            hint_counts[hq] = hint_counts.get(hq, 0) + 1
    fresh = hint_counts.get("none", 0)
    partial_c = hint_counts.get("partial", 0)
    solid = hint_counts.get("solid", 0)
    print(f"\nDone. {done}/{len(final)} jokes now have reasoning_draft. {errors} errors.")
    print(f"hint_quality breakdown → solid:{solid}  partial:{partial_c}  none(needs review):{fresh}")


if __name__ == "__main__":
    main()
