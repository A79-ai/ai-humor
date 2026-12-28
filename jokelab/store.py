"""Append-only JSONL store for the joke corpus.

JSONL rather than a database: greppable, diffable, git-friendly, and trivially
recoverable if anything goes wrong. At the scale this runs at (tens of
thousands of records) it stays fast enough that a database would be
premature.
"""

from __future__ import annotations

import json
import os
import tempfile
from datetime import date
from pathlib import Path
from typing import Any, Iterator


# Field set for a joke record. Mirrors schema.md, plus pipeline fields.
FIELDS = (
    "id",
    "text",
    "source",           # reddit | mikeandjoelle | docktok | yeahmadtv | user | folklore
    "source_url",
    "source_id",        # native id at the source, for idempotent re-fetching
    "date_logged",
    "is_generated",
    "rating",               # the user's real verdict (None until reviewed)
    "reasoning",            # the user's reasoning (only written on disagreement)
    "predicted_rating",
    "predicted_reasoning",
    "predicted_channel",
    "predicted_confidence",
    "predicted_screen",
    "tags",
    "notes",
    "cluster_id",       # dedup cluster; variants of one joke share this
    "status",           # new | judged | discarded | reviewed
)


def _now() -> str:
    return date.today().isoformat()


class Store:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self.path.touch()

    # ---- reading -------------------------------------------------------

    def __iter__(self) -> Iterator[dict[str, Any]]:
        with self.path.open(encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    yield json.loads(line)

    def all(self) -> list[dict[str, Any]]:
        return list(self)

    def by_status(self, *statuses: str) -> list[dict[str, Any]]:
        want = set(statuses)
        return [r for r in self if r.get("status") in want]

    def source_ids(self) -> set[str]:
        """Native source ids already ingested, so re-fetching is idempotent."""
        return {r["source_id"] for r in self if r.get("source_id")}

    def next_id(self) -> str:
        n = 0
        for r in self:
            rid = r.get("id", "")
            if rid.startswith("j") and rid[1:].isdigit():
                n = max(n, int(rid[1:]))
        return f"j{n + 1:03d}"

    # ---- writing -------------------------------------------------------

    def append(self, records: list[dict[str, Any]]) -> int:
        if not records:
            return 0
        with self.path.open("a", encoding="utf-8") as fh:
            for r in records:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        return len(records)

    def rewrite(self, records: list[dict[str, Any]]) -> None:
        """Atomic full rewrite, for in-place updates.

        Writes to a temp file in the same directory then renames, so an
        interrupted run can never leave a truncated corpus.
        """
        fd, tmp = tempfile.mkstemp(dir=str(self.path.parent), suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                for r in records:
                    fh.write(json.dumps(r, ensure_ascii=False) + "\n")
            os.replace(tmp, self.path)
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise

    def update(self, updates: dict[str, dict[str, Any]]) -> int:
        """Apply {id: {field: value}} to matching records."""
        if not updates:
            return 0
        records = self.all()
        n = 0
        for r in records:
            patch = updates.get(r.get("id"))
            if patch:
                r.update(patch)
                n += 1
        self.rewrite(records)
        return n

    # ---- stats ---------------------------------------------------------

    def stats(self) -> dict[str, Any]:
        recs = self.all()
        rated = [r for r in recs if r.get("rating") is not None]
        both = [r for r in rated if r.get("predicted_rating") is not None]
        errs = [abs(r["rating"] - r["predicted_rating"]) for r in both]

        high = [r for r in both if r["predicted_rating"] >= 4]
        endorsed = [r for r in high if r["rating"] >= 4]
        low = [r for r in both if r["predicted_rating"] <= 3]
        false_neg = [r for r in low if r["rating"] >= 4]

        by_status: dict[str, int] = {}
        for r in recs:
            by_status[r.get("status", "?")] = by_status.get(r.get("status", "?"), 0) + 1

        return {
            "total": len(recs),
            "by_status": by_status,
            "rated": len(rated),
            "calibration_pairs": len(both),
            "mae": round(sum(errs) / len(errs), 3) if errs else None,
            "within_half": sum(1 for e in errs if e <= 0.5),
            "exact": sum(1 for e in errs if e == 0),
            "precision_at_4": f"{len(endorsed)}/{len(high)}" if high else "-",
            "false_negatives": f"{len(false_neg)}/{len(low)}" if low else "-",
            "over": sum(1 for r in both if r["predicted_rating"] > r["rating"]),
            "under": sum(1 for r in both if r["predicted_rating"] < r["rating"]),
        }


def new_record(**kw: Any) -> dict[str, Any]:
    """Build a record with every field present, so the JSONL stays uniform."""
    rec = {f: None for f in FIELDS}
    rec.update(
        {
            "date_logged": _now(),
            "is_generated": False,
            "tags": [],
            "status": "new",
        }
    )
    rec.update(kw)
    return rec
