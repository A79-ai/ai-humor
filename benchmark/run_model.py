"""Run a model against the FrameShift measurement set and report AUC.

The measurement set is 100 jokes frozen in data/measurement_set_ids.txt,
stratified by rating band and generation source. Ground truth ratings are
human-assigned (1–5 scale). A joke is considered 'funny' at threshold 3.0.

The script uses the same system prompt as the FrameShift judge — it measures
whether a model can apply the rubric accurately. Run different models to see
which achieves the best AUC.

Usage:
    python run_model.py --model claude-haiku-5-5 --api-key sk-ant-...
    python run_model.py --model claude-opus-4-5 --out results/opus_run.json
    python run_model.py --simple-baseline --model claude-sonnet-4-6  # no rubric

Outputs:
    results/{model}_{timestamp}.json  — per-joke predictions + aggregate metrics
    Prints: AUC, Spearman r, accuracy@2.5
"""
from __future__ import annotations

import argparse
import getpass
import json
import os
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parent
DATA = ROOT / "data"
JUDGE_DIR = ROOT / "judge"

sys.path.insert(0, str(JUDGE_DIR))
import judge as _judge


_REDACTED = "[Restricted — decrypt data/jokes_nsfw.jsonl.gpg]"


def _load_nsfw_texts(data_dir: Path) -> dict[str, str]:
    """Return {id: text} for NSFW jokes. Tries the decrypted sidecar first,
    then offers interactive GPG decryption, then offers to skip."""
    sidecar = data_dir / "jokes_nsfw.jsonl"
    if sidecar.exists():
        texts = {}
        for line in sidecar.read_text(encoding="utf-8").splitlines():
            if line.strip():
                j = json.loads(line)
                texts[j["id"]] = j["text"]
        return texts

    encrypted = data_dir / "jokes_nsfw.jsonl.gpg"
    if not encrypted.exists():
        return {}

    print(
        "\n16 eval jokes have encrypted text. Options:\n"
        "  [1] Enter passphrase to decrypt (run 'gpg --decrypt' interactively)\n"
        "  [2] Skip NSFW jokes (note: AUC will not be comparable to the leaderboard)\n",
        file=sys.stderr,
    )
    choice = input("Choice [1/2]: ").strip()
    if choice != "1":
        print("Skipping NSFW jokes.", file=sys.stderr)
        return {}

    passphrase = getpass.getpass("GPG passphrase: ")
    try:
        result = subprocess.run(
            ["gpg", "--batch", "--passphrase-fd", "0", "--decrypt", str(encrypted)],
            input=passphrase.encode(),
            capture_output=True,
        )
        if result.returncode != 0:
            print(f"GPG failed: {result.stderr.decode().strip()}", file=sys.stderr)
            print("Skipping NSFW jokes.", file=sys.stderr)
            return {}
        texts = {}
        for line in result.stdout.decode("utf-8").splitlines():
            if line.strip():
                j = json.loads(line)
                texts[j["id"]] = j["text"]
        return texts
    except FileNotFoundError:
        print("gpg not found. Install GPG or place the decrypted jokes_nsfw.jsonl in data/.", file=sys.stderr)
        return {}


def load_jokes(split: str | None = "measurement") -> list[dict]:
    """Load jokes from jokes.jsonl.

    split: "measurement" (default, 100-joke measurement set from measurement_set_ids.txt)
           | "train" | "all" (all jokes with a rating)
    """
    if split == "measurement":
        with open(DATA / "measurement_set_ids.txt", encoding="utf-8") as f:
            allowed = {line.strip() for line in f if line.strip()}
    elif split == "train":
        allowed = None  # will filter by split field below
    else:
        allowed = None

    jokes = {}
    with open(DATA / "jokes.jsonl", encoding="utf-8") as f:
        for line in f:
            j = json.loads(line)
            if j.get("rating") is None:
                continue
            if split == "measurement":
                if j["id"] not in allowed:
                    continue
            elif split == "train":
                if j.get("split") != "train":
                    continue
            jokes[j["id"]] = {"id": j["id"], "text": j["text"], "rating": j["rating"], "split": j.get("split")}

    # Fill in redacted NSFW joke texts
    redacted = [jid for jid, j in jokes.items() if j["text"] == _REDACTED]
    if redacted:
        nsfw_texts = _load_nsfw_texts(DATA)
        for jid in redacted:
            if jid in nsfw_texts:
                jokes[jid]["text"] = nsfw_texts[jid]
            else:
                del jokes[jid]

    return list(jokes.values())


def auc(labels: list[int], scores: list[float]) -> float:
    """Compute AUC via trapezoidal rule (no sklearn needed)."""
    pairs = sorted(zip(scores, labels), reverse=True)
    n_pos = sum(labels)
    n_neg = len(labels) - n_pos
    if n_pos == 0 or n_neg == 0:
        return float("nan")

    tp = fp = 0
    prev_tp = prev_fp = 0
    area = 0.0
    prev_score = None

    for score, label in pairs:
        if score != prev_score and prev_score is not None:
            area += (fp - prev_fp) * (tp + prev_tp) / 2
            prev_tp, prev_fp = tp, fp
        if label:
            tp += 1
        else:
            fp += 1
        prev_score = score

    area += (fp - prev_fp) * (tp + prev_tp) / 2
    return area / (n_pos * n_neg)


def spearman(x: list[float], y: list[float]) -> float:
    """Spearman rank correlation."""
    def rank(vals):
        sorted_vals = sorted(enumerate(vals), key=lambda t: t[1])
        ranks = [0.0] * len(vals)
        i = 0
        while i < len(sorted_vals):
            j = i
            while j < len(sorted_vals) - 1 and sorted_vals[j+1][1] == sorted_vals[j][1]:
                j += 1
            avg_rank = (i + j) / 2.0 + 1
            for k in range(i, j + 1):
                ranks[sorted_vals[k][0]] = avg_rank
            i = j + 1
        return ranks

    rx, ry = rank(x), rank(y)
    n = len(rx)
    mean_rx = sum(rx) / n
    mean_ry = sum(ry) / n
    num = sum((rx[i] - mean_rx) * (ry[i] - mean_ry) for i in range(n))
    den = (sum((v - mean_rx)**2 for v in rx) * sum((v - mean_ry)**2 for v in ry)) ** 0.5
    return num / den if den else 0.0


_SIMPLE_SYSTEM = (
    "You are a joke rater. Rate jokes on a scale from 1.0 to 5.0. "
    "Respond with ONLY a JSON object: {\"score\": <number>}. No other text."
)


def _simple_baseline_call(client, model: str, joke_id: str, text: str) -> dict:
    """Score one joke with a minimal prompt — no rubric, no k-shot."""
    user_msg = f"Rate this joke:\n\n> {text}"
    response = client.messages.create(
        model=model,
        max_tokens=50,
        system=_SIMPLE_SYSTEM,
        messages=[{"role": "user", "content": user_msg}],
    )
    raw = next((b.text for b in response.content if hasattr(b, "text")), "").strip()
    if raw.startswith("```"):
        parts = raw.split("```")
        raw = parts[1].lstrip("json").strip() if len(parts) > 1 else raw
    try:
        parsed = json.loads(raw)
        score = float(parsed["score"])
    except Exception:
        score = None
    return {"id": joke_id, "score": score}


def run_eval(jokes: list[dict], client, workers: int, threshold: float,
             simple_baseline: bool = False, model: str = "") -> list[dict]:
    results = []
    lock = threading.Lock()
    done = [0]

    def score_one(j):
        if simple_baseline:
            result = _simple_baseline_call(client, model, j["id"], j["text"])
            pred_score = result.get("score")
            pred_diag = None
        else:
            result = _judge.call_api(client, j["id"], j["text"])
            pred_score = result.get("score")
            pred_diag = result.get("diagnosis")
        return {
            "id": j["id"],
            "text": j["text"],
            "human_rating": j["rating"],
            "predicted_score": pred_score,
            "predicted_diagnosis": pred_diag,
        }

    with ThreadPoolExecutor(max_workers=min(workers, len(jokes))) as pool:
        futures = {pool.submit(score_one, j): j for j in jokes}
        for fut in as_completed(futures):
            try:
                r = fut.result()
                with lock:
                    results.append(r)
                    done[0] += 1
                    sc = r.get("predicted_score")
                    sc_str = f"{sc:.2f}" if sc else "ERR"
                    human = r["human_rating"]
                    correct = "✓" if (sc is not None and (sc >= threshold) == (human >= threshold)) else "✗"
                    print(f"  [{done[0]:3}/{len(jokes)}] {correct} human={human:.2f} pred={sc_str}  {r['text'][:50]}")
            except Exception as e:
                print(f"  ERROR: {e}", file=sys.stderr)

    return results


def metrics(results: list[dict], threshold: float) -> dict:
    scored = [r for r in results if r.get("predicted_score") is not None]
    if not scored:
        return {}

    human = [r["human_rating"] for r in scored]
    pred = [r["predicted_score"] for r in scored]
    labels = [1 if h >= threshold else 0 for h in human]

    correct = sum(
        1 for h, p in zip(human, pred)
        if (p >= threshold) == (h >= threshold)
    )

    return {
        "n": len(scored),
        "n_errors": len(results) - len(scored),
        "threshold": threshold,
        "auc": round(auc(labels, pred), 4),
        "spearman_r": round(spearman(human, pred), 4),
        "accuracy": round(correct / len(scored), 4),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Benchmark a model on the FrameShift eval set")
    ap.add_argument("--model", default="claude-haiku-5-5",
                    help="Anthropic model ID (default: claude-haiku-5-5)")
    ap.add_argument("--api-key", help="Anthropic API key (or set ANTHROPIC_API_KEY)")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--threshold", type=float, default=3.0,
                    help="Binary classification threshold (default: 3.0)")
    ap.add_argument("--out", type=Path, help="Output file (default: results/{model}_{ts}.json)")
    ap.add_argument("--effort", choices=["low", "medium", "high"],
                    help="Claude 5.x thinking effort (default: model default). Has no effect on 4.x models.")
    ap.add_argument("--simple-baseline", action="store_true",
                    help="Skip the rubric; use a minimal 'rate this joke 1-5' prompt instead.")
    ap.add_argument("--split", choices=["measurement", "train", "all"], default="measurement",
                    help="Which split to evaluate: measurement (default, 100-joke measurement set), train, all.")
    args = ap.parse_args()

    api_key = args.api_key or os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        sys.exit("ERROR: provide --api-key or set ANTHROPIC_API_KEY")

    # Patch judge to use the requested model.
    # When effort is set, append it to _MODEL so the cache key is unique per
    # effort level (cache key = hash(model, system_prompt, user_msg)).
    original_model = _judge._MODEL
    _real_model = args.model
    _judge._MODEL = f"{args.model}~effort={args.effort}" if args.effort else args.model

    # Optionally patch _single_api_call to inject effort for Claude 5.x
    if args.effort:
        _orig_single = _judge._single_api_call
        _effort = args.effort

        def _effort_patched_call(client, joke_id, user_msg, temperature):
            parts = _real_model.split("-")
            major = next((int(p) for p in parts if p.isdigit()), 0)
            max_tokens = 4000 if major >= 5 else 1200
            kwargs: dict = {"model": _real_model, "max_tokens": max_tokens}
            if major >= 5:
                kwargs["output_config"] = {"effort": _effort}
            else:
                kwargs["temperature"] = temperature
            response = client.messages.create(
                **kwargs,
                system=[{"type": "text", "text": _judge.SYSTEM_PROMPT,
                         "cache_control": {"type": "ephemeral"}}],
                messages=[{"role": "user", "content": user_msg}],
            )
            text_block = next((b for b in response.content if hasattr(b, "text")), None)
            if text_block is None:
                raise ValueError(f"No text block for {joke_id}")
            raw = text_block.text.strip()
            if raw.startswith("```"):
                raw_parts = raw.split("```")
                raw = raw_parts[1].lstrip("json").strip() if len(raw_parts) > 1 else raw
            try:
                parsed = json.loads(raw)
            except json.JSONDecodeError as e:
                parsed = {"_parse_error": str(e), "_raw": raw}
            usage = response.usage
            return {
                "id": joke_id,
                "score": float(parsed["score"]) if "_parse_error" not in parsed and "score" in parsed else None,
                "diagnosis": parsed.get("diagnosis"),
                "_parse_error": parsed.get("_parse_error"),
                "_raw": parsed.get("_raw"),
                "usage": {"input": usage.input_tokens, "output": usage.output_tokens},
            }

        _judge._single_api_call = _effort_patched_call

    client = _judge.anthropic.Anthropic(api_key=api_key)

    split_arg = None if args.split == "all" else args.split
    jokes = load_jokes(split=split_arg if split_arg else "measurement")
    split_label = f"{args.split} ({len(jokes)} jokes)"
    print(f"Split:     {split_label}")
    print(f"Model:     {args.model}" + (f" (effort={args.effort})" if args.effort else ""))
    print(f"Threshold: {args.threshold}\n")

    t0 = time.time()
    results = run_eval(jokes, client, workers=args.workers, threshold=args.threshold,
                       simple_baseline=args.simple_baseline, model=args.model)
    elapsed = time.time() - t0

    m = metrics(results, args.threshold)
    mode_label = " (simple-baseline)" if args.simple_baseline else ""
    print(f"\n{'='*50}")
    print(f"Model:       {args.model}{mode_label}")
    print(f"Split:       {args.split} ({len(jokes)} jokes)")
    print(f"AUC:         {m.get('auc', 'n/a')}  (reference: 0.842 on measurement set, claude-sonnet-4-6 + full rubric)")
    print(f"Spearman r:  {m.get('spearman_r', 'n/a')}")
    print(f"Accuracy:    {m.get('accuracy', 'n/a')}  at threshold {args.threshold}")
    print(f"Errors:      {m.get('n_errors', 0)}/{len(jokes)}")
    print(f"Time:        {elapsed:.0f}s")

    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    effort_suffix = f"_{args.effort}" if args.effort else ""
    simple_suffix = "_simple" if args.simple_baseline else ""
    out = args.out or (HERE / "results" / f"{args.model.replace('/', '_')}{effort_suffix}{simple_suffix}_{ts}.json")
    out.parent.mkdir(parents=True, exist_ok=True)

    payload = {
        "model": args.model,
        "effort": args.effort,
        "simple_baseline": args.simple_baseline,
        "split": args.split,
        "timestamp": ts,
        "metrics": m,
        "elapsed_seconds": round(elapsed, 1),
        "results": results,
    }
    out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"\nSaved to {out}")

    _judge._MODEL = original_model


if __name__ == "__main__":
    main()
