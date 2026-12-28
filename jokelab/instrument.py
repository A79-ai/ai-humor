"""Call instrumentation.

WHY THIS EXISTS

A previous run of `jl rank --replay` ran for TEN HOURS producing no output, no
error, and no way to tell "working" from "hung". Two separate causes:

  1. No timeout on the client, so one stalled connection blocked a fully
     sequential loop forever. (Fixed in cli.get_client.)
  2. No visibility. The loop printed nothing per item, so a slow run and a
     dead run looked identical from the outside.

This module fixes (2) properly rather than by scattering print statements.
Every API call is timed and recorded; the console shows live progress with an
ETA and rolling latency; and a structured JSONL log lets you answer "where
did it get slow" after the fact instead of guessing.

DESIGN NOTE. The single most useful field turned out to be per-call duration
tagged by STAGE. A run that is slow because the tournament is doing 40
pairwise comparisons is healthy; a run that is slow because one gate call is
taking 90 seconds and retrying is not. Those look identical on a progress bar
and completely different in the log.
"""

from __future__ import annotations

import json
import statistics
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable


# Outcome taxonomy. Distinguishing these matters: "unparseable" means the
# model answered and we could not read it (a prompt problem), while "timeout"
# means it never answered (an infrastructure problem). Collapsing them into
# "failed" hides which one you have.
OK = "ok"
UNPARSEABLE = "unparseable"      # responded, JSON could not be extracted
TIMEOUT = "timeout"              # no response within the client timeout
RATE_LIMIT = "rate_limit"
API_ERROR = "api_error"          # everything else the SDK raised
EMPTY = "empty"                  # responded with no text blocks


@dataclass
class CallRecord:
    stage: str
    item_id: str
    seconds: float
    outcome: str
    attempt: int = 1
    error: str | None = None
    chars_out: int = 0

    def as_dict(self) -> dict[str, Any]:
        return {"ts": round(time.time(), 3), **self.__dict__}


def classify_error(exc: Exception) -> str:
    """Map an SDK exception onto the taxonomy above.

    Matches on class name rather than importing SDK exception types, so this
    works for both the Anthropic and OpenAI clients without either being a
    hard dependency.
    """
    name = exc.__class__.__name__.lower()
    text = str(exc).lower()
    if "timeout" in name or "timeout" in text or "timed out" in text:
        return TIMEOUT
    if "ratelimit" in name or "rate_limit" in text or "429" in text:
        return RATE_LIMIT
    return API_ERROR


@dataclass
class RunLogger:
    """Times every call, prints live progress, writes a structured log."""
    log_path: Path
    total_items: int = 0
    label: str = "run"
    slow_call_seconds: float = 20.0   # warn above this
    records: list[CallRecord] = field(default_factory=list)
    _started: float = field(default_factory=time.time)
    _items_done: int = 0
    _fh: Any = None

    def __post_init__(self) -> None:
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self._fh = self.log_path.open("a", encoding="utf-8")
        self._emit({"event": "run_start", "label": self.label,
                    "total_items": self.total_items,
                    "ts": round(self._started, 3)})
        print(f"  log -> {self.log_path}")

    # ---------------------------------------------------------- internals

    def _emit(self, obj: dict[str, Any]) -> None:
        self._fh.write(json.dumps(obj, ensure_ascii=False) + "\n")
        self._fh.flush()   # flush every line: a hung run must still have a log

    def _recent(self, n: int = 20) -> list[float]:
        return [r.seconds for r in self.records[-n:] if r.outcome == OK]

    # ------------------------------------------------------------- public

    def call(self, fn: Callable[[], Any], stage: str, item_id: str,
             attempts: int = 3) -> tuple[Any, CallRecord]:
        """Run one API call with timing, retries and structured logging.

        Returns (result_or_None, record). The caller decides what a None
        means for its own stage - this does not raise.
        """
        last: CallRecord | None = None
        for attempt in range(1, attempts + 1):
            t0 = time.time()
            try:
                out = fn()
                dt = time.time() - t0
                text = out if isinstance(out, str) else ""
                rec = CallRecord(stage, item_id, round(dt, 2),
                                 OK if text.strip() else EMPTY,
                                 attempt, None, len(text))
                self.records.append(rec)
                self._emit(rec.as_dict())
                if dt >= self.slow_call_seconds:
                    print(f"        SLOW  {stage} {item_id} took {dt:.1f}s")
                if rec.outcome == EMPTY:
                    print(f"        empty response: {stage} {item_id}")
                return out, rec
            except Exception as exc:  # noqa: BLE001
                dt = time.time() - t0
                kind = classify_error(exc)
                rec = CallRecord(stage, item_id, round(dt, 2), kind, attempt,
                                 f"{exc.__class__.__name__}: {exc}"[:300])
                self.records.append(rec)
                self._emit(rec.as_dict())
                last = rec
                print(f"        {kind.upper()} on {stage} {item_id} "
                      f"after {dt:.1f}s (attempt {attempt}/{attempts})")
                if attempt < attempts:
                    back = 2 ** attempt
                    print(f"        retrying in {back}s…")
                    time.sleep(back)
        return None, last  # type: ignore[return-value]

    def item_done(self, item_id: str, note: str = "") -> None:
        """Mark one unit of work complete and print progress with an ETA."""
        self._items_done += 1
        elapsed = time.time() - self._started
        rate = self._items_done / elapsed if elapsed > 0 else 0
        remaining = self.total_items - self._items_done
        eta = remaining / rate if rate > 0 else 0
        recent = self._recent()
        med = statistics.median(recent) if recent else 0.0
        print(f"  [{self._items_done}/{self.total_items}] {item_id}"
              f"{'  ' + note if note else ''}"
              f"   | {elapsed/60:.1f}m elapsed, ETA {eta/60:.1f}m"
              f", median call {med:.1f}s")
        self._emit({"event": "item_done", "item_id": item_id,
                    "done": self._items_done, "total": self.total_items,
                    "elapsed_s": round(elapsed, 1), "eta_s": round(eta, 1)})

    def summary(self) -> dict[str, Any]:
        oks = [r.seconds for r in self.records if r.outcome == OK]
        by_outcome: dict[str, int] = {}
        for r in self.records:
            by_outcome[r.outcome] = by_outcome.get(r.outcome, 0) + 1
        by_stage: dict[str, dict[str, Any]] = {}
        for r in self.records:
            s = by_stage.setdefault(r.stage, {"n": 0, "secs": []})
            s["n"] += 1
            if r.outcome == OK:
                s["secs"].append(r.seconds)

        def pct(v: list[float], p: float) -> float:
            if not v:
                return 0.0
            v = sorted(v)
            return round(v[min(len(v) - 1, int(len(v) * p))], 2)

        out = {
            "elapsed_min": round((time.time() - self._started) / 60, 1),
            "calls": len(self.records),
            "items_done": self._items_done,
            "by_outcome": by_outcome,
            "latency_s": {
                "median": round(statistics.median(oks), 2) if oks else 0,
                "p90": pct(oks, 0.90), "p99": pct(oks, 0.99),
                "max": round(max(oks), 2) if oks else 0,
            },
            "by_stage": {
                k: {"calls": v["n"],
                    "median_s": round(statistics.median(v["secs"]), 2) if v["secs"] else 0,
                    "max_s": round(max(v["secs"]), 2) if v["secs"] else 0}
                for k, v in by_stage.items()
            },
            "slowest_calls": [
                {"stage": r.stage, "item": r.item_id, "s": r.seconds}
                for r in sorted(self.records, key=lambda r: -r.seconds)[:5]
            ],
        }
        self._emit({"event": "run_end", **out})
        return out

    def print_summary(self) -> None:
        s = self.summary()
        print(f"\n  {'='*56}")
        print(f"  RUN SUMMARY  ({s['elapsed_min']} min, {s['calls']} calls, "
              f"{s['items_done']} items)")
        print(f"  latency  median {s['latency_s']['median']}s  "
              f"p90 {s['latency_s']['p90']}s  p99 {s['latency_s']['p99']}s  "
              f"max {s['latency_s']['max']}s")
        print(f"  outcomes {s['by_outcome']}")
        print("  by stage:")
        for k, v in s["by_stage"].items():
            print(f"      {k:<22} {v['calls']:>4} calls  "
                  f"median {v['median_s']:>6}s  max {v['max_s']:>7}s")
        if s["slowest_calls"]:
            print("  slowest calls:")
            for c in s["slowest_calls"]:
                print(f"      {c['s']:>7}s  {c['stage']} {c['item']}")
        bad = {k: v for k, v in s["by_outcome"].items() if k != OK}
        if bad:
            print(f"\n  NOTE {sum(bad.values())} non-OK outcomes: {bad}")
            if TIMEOUT in bad:
                print("       timeouts present - raise --timeout or check the network")
            if UNPARSEABLE in bad:
                print("       unparseable responses are a PROMPT problem, not a "
                      "network one - inspect the raw text in the log")
        print(f"  {'='*56}\n")

    def close(self) -> None:
        if self._fh:
            self._fh.close()


class Checkpoint:
    """Append-only result store so a hang loses at most one item.

    The ten-hour hang lost everything because results were accumulated in
    memory and written once at the end. Nothing about better logging fixes
    that; the write has to happen per item.
    """

    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.done: set[str] = set()
        if path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                try:
                    self.done.add(json.loads(line)["id"])
                except (json.JSONDecodeError, KeyError):
                    continue

    def has(self, item_id: str) -> bool:
        return item_id in self.done

    def write(self, row: dict[str, Any]) -> None:
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            fh.flush()
        self.done.add(row.get("id", ""))

    def rows(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        return [json.loads(l) for l in
                self.path.read_text(encoding="utf-8").splitlines() if l.strip()]
