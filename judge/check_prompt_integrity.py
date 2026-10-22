#!/usr/bin/env python3
"""Verify every in_judge_prompt joke appears verbatim in the judge prompt files.

Checks:
  1. Each in_judge_prompt corpus record appears verbatim in rubric_merged.md,
     kshot_examples.md, or the judge.py SYSTEM_PROMPT template section.
  2. Each kshot section header rating matches the corpus rating.
  3. Each kshot composition-table word count matches the actual corpus text.

Exits nonzero if any check fails. Uses plain asserts; no test framework.

Usage:
    python3 judge/check_prompt_integrity.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parent

# ---------------------------------------------------------------------------
# Load sources
# ---------------------------------------------------------------------------

def load_corpus() -> dict[str, dict]:
    records: dict[str, dict] = {}
    with open(ROOT / "data" / "jokes.jsonl", encoding="utf-8") as fh:
        for line in fh:
            r = json.loads(line)
            records[r["id"]] = r
    return records


def load_judge_template() -> str:
    """Extract the SYSTEM_PROMPT template body from judge.py and resolve Python
    escape sequences so the result matches the runtime string value."""
    src = (HERE / "judge.py").read_text(encoding="utf-8")
    # The template is the content of SYSTEM_PROMPT between the opening """\
    # and the closing """.format(  We capture everything between them.
    m = re.search(r'SYSTEM_PROMPT\s*=\s*"""\\\n(.*?)"""\s*\.format\(', src, re.DOTALL)
    assert m, "Could not locate SYSTEM_PROMPT template in judge.py"
    raw = m.group(1)
    # Resolve the escape sequences Python would process at parse time.
    # Order matters: handle \\ first so we don't double-process it.
    resolved = raw.replace("\\\\", "\x00BACKSLASH\x00")
    resolved = resolved.replace("\\n", "\n")
    resolved = resolved.replace('\\"', '"')
    resolved = resolved.replace("\x00BACKSLASH\x00", "\\")
    return resolved


# ---------------------------------------------------------------------------
# Blockquote normalization
# ---------------------------------------------------------------------------

def normalize_paragraphs(text: str) -> str:
    """Join soft-wrapped lines within markdown paragraphs.

    Consecutive non-blank lines that are NOT blockquote lines are joined with a
    single space.  Blank lines (paragraph separators) are preserved.  Blockquote
    lines are left unchanged (handled by :func:`normalize_blockquotes`).

    This collapses line-wrapping in plain and italic paragraphs such as::

        **2.75** — *My apartment bans pets over 25 pounds. The lease now lists my dog
        as two roommates.*

    into a single searchable string.
    """
    lines = text.split("\n")
    output: list[str] = []
    pending: list[str] = []

    def flush() -> None:
        if pending:
            output.append(" ".join(pending))
            pending.clear()

    for line in lines:
        if not line.strip():
            flush()
            output.append(line)
        elif line.startswith("> ") or line == ">":
            flush()
            output.append(line)
        else:
            pending.append(line)
    flush()
    return "\n".join(output)


def normalize_blockquotes(text: str) -> str:
    """Return a version of *text* where markdown blockquote formatting is
    collapsed into plain text.

    Adjacent ``> ``-prefixed lines (no blank ``>`` separator) are considered
    soft-wrapped and are joined with a single space.  Blank ``>`` lines are
    treated as paragraph separators and become ``\\n\\n``.
    """
    lines = text.split("\n")
    output: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("> ") or line == ">":
            # Collect a contiguous blockquote run
            bq_lines: list[str] = []
            while i < len(lines) and (lines[i].startswith("> ") or lines[i] == ">"):
                if lines[i] == ">":
                    bq_lines.append("")          # paragraph separator
                else:
                    bq_lines.append(lines[i][2:])  # strip leading '> '
                i += 1
            # Group into paragraphs (split on blank entries)
            paragraphs: list[str] = []
            current: list[str] = []
            for bl in bq_lines:
                if bl == "":
                    if current:
                        paragraphs.append(" ".join(current))
                        current = []
                else:
                    current.append(bl)
            if current:
                paragraphs.append(" ".join(current))
            output.append("\n\n".join(paragraphs))
        else:
            output.append(line)
            i += 1
    return "\n".join(output)


# ---------------------------------------------------------------------------
# Verbatim presence check
# ---------------------------------------------------------------------------

def appears_verbatim(corpus_text: str, rubric: str, kshot: str, template: str) -> bool:
    """Return True if *corpus_text* appears verbatim in any of the three sources.

    Tries four strategies in order:
      1. Direct substring in rubric or kshot (handles unwrapped blockquotes).
      2. Normalized-blockquote version of rubric and kshot.
      3. Direct substring in the resolved judge.py template.
      4. Python-escape-sequence form searched in the raw judge.py source
         (fallback for edge cases where the template extraction might miss).
    """
    # 1. Direct in rubric / kshot
    if corpus_text in rubric or corpus_text in kshot:
        return True

    # 2. Normalized blockquotes
    if corpus_text in normalize_blockquotes(rubric):
        return True
    if corpus_text in normalize_blockquotes(kshot):
        return True

    # 3. Resolved template (handles \n / \" escape sequences in judge.py)
    if corpus_text in template:
        return True

    # 4. Paragraph-level normalization (collapses soft-wrapped non-blockquote lines)
    if corpus_text in normalize_paragraphs(rubric):
        return True
    if corpus_text in normalize_paragraphs(kshot):
        return True

    return False


# ---------------------------------------------------------------------------
# Parse kshot headers and composition table
# ---------------------------------------------------------------------------

def parse_kshot_headers(kshot: str) -> list[tuple[str, float]]:
    """Return [(joke_id, stated_rating), ...] from kshot section headers.

    Header format: ``### F1 — `j003` · rated 5.0``
    """
    pairs: list[tuple[str, float]] = []
    for m in re.finditer(
        r"###\s+\w+\d+\s+[—–]\s+`(j\d+)`\s+·\s+rated\s+([\d.]+)", kshot
    ):
        pairs.append((m.group(1), float(m.group(2))))
    return pairs


def parse_kshot_table_wordcounts(kshot: str) -> list[tuple[str, int]]:
    """Return [(joke_id, stated_word_count), ...] from the composition table.

    Table cell format: ``j745 (41w, 3.25)``
    """
    entries: list[tuple[str, int]] = []
    for m in re.finditer(r"`?(j\d+)`?\s*\((\d+)w,", kshot):
        entries.append((m.group(1), int(m.group(2))))
    return entries


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    corpus = load_corpus()
    rubric = (HERE / "rubric_merged.md").read_text(encoding="utf-8")
    kshot  = (HERE / "kshot_examples.md").read_text(encoding="utf-8")
    template = load_judge_template()

    flagged = {jid: r for jid, r in corpus.items() if r.get("in_judge_prompt")}
    print(f"Checking {len(flagged)} in_judge_prompt records...")

    failures: list[str] = []

    # -- 1. Verbatim presence ---------------------------------------------------
    for jid, record in sorted(flagged.items()):
        if not appears_verbatim(record["text"], rubric, kshot, template):
            failures.append(jid)
            print(f"  VERBATIM FAIL: {jid}  [{record['in_judge_prompt']}]")
            print(f"    text[:80]: {record['text'][:80]!r}")

    # -- 2. Kshot header ratings match corpus -----------------------------------
    header_pairs = parse_kshot_headers(kshot)
    print(f"\nChecking {len(header_pairs)} kshot section headers...")
    for jid, stated in header_pairs:
        if jid not in corpus:
            print(f"  WARN: {jid} in kshot header but not in corpus")
            continue
        corpus_rating = corpus[jid].get("rating")
        if corpus_rating is None:
            print(f"  WARN: {jid} has no rating in corpus")
            continue
        if abs(float(corpus_rating) - stated) > 0.001:
            failures.append(f"{jid}:rating")
            print(
                f"  RATING FAIL: {jid}  kshot header says {stated}"
                f" but corpus has {corpus_rating}"
            )

    # -- 3. Kshot table word counts match corpus --------------------------------
    table_entries = parse_kshot_table_wordcounts(kshot)
    print(f"\nChecking {len(table_entries)} kshot table word counts...")
    for jid, stated_wc in table_entries:
        if jid not in corpus:
            print(f"  WARN: {jid} in kshot table but not in corpus")
            continue
        actual_wc = len(corpus[jid]["text"].split())
        if actual_wc != stated_wc:
            failures.append(f"{jid}:wordcount")
            print(
                f"  WORDCOUNT FAIL: {jid}  table says {stated_wc}w"
                f" but corpus has {actual_wc}w"
            )

    # -- Result ----------------------------------------------------------------
    print()
    if not failures:
        print(f"All checks passed ({len(flagged)} verbatim, "
              f"{len(header_pairs)} header ratings, "
              f"{len(table_entries)} word counts).")
    else:
        unique = sorted(set(failures))
        print(f"FAILED: {len(unique)} check(s): {', '.join(unique)}")
        sys.exit(1)


if __name__ == "__main__":
    main()
