"""Mine Reddit jokes for pivot phrase candidates.

Pipeline:
  1. Load SocialGrep/one-million-reddit-jokes, take top N by score
  2. Haiku pre-filter (batched): identify idiom_literalisation / polysemy / homophone jokes
  3. Full judge on candidates that pass the pre-filter
  4. Extract pivot phrases from jokes that score >= 2.75

Writes:
  data/reddit_candidates.jsonl  — jokes that passed pre-filter + full judge score
  data/pivot_phrases.jsonl      — updated with new confirmed pivots (score >= 2.75)

Estimated cost for top-5K run:
  Pre-filter (Haiku, ~250 batches of 20): ~$0.50
  Full judge (Sonnet, ~100-200 candidates): ~$3-4
  Total: ~$4-5

Usage:
    python reddit_pivot_pipeline.py --api-key sk-ant-...
    python reddit_pivot_pipeline.py --api-key sk-ant-... --top-n 10000
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

HERE = Path(__file__).parent
DATA = HERE.parent / "data"

sys.path.insert(0, str(HERE))
import judge as _judge

PREFILTER_PROMPT = """\
You are screening jokes to find ones that use idiom_literalisation, polysemy, or homophone mechanisms — \
where a word or phrase has two distinct readings (one figurative/conventional, one literal/alternative) \
and the punchline exploits the gap between them.

Examples of what you're looking for:
- "cold feet" (figurative: wedding anxiety; literal: physically cold feet) → penguin joke
- "red flags" (figurative: warning signs; literal: actual red flags) → nationality joke
- "on thin ice" (figurative: in danger; literal: standing on thin ice) → figure skater joke

For each joke below, respond with a JSON array — one object per joke, in order:
{
  "id": <the id field>,
  "is_pivot": true or false,
  "phrase": "the pivot phrase if is_pivot=true, else null",
  "move": "idiom_literalisation | polysemy | homophone | null"
}

Only mark is_pivot=true if the joke actually uses the dual-reading mechanism as its punchline.
Jokes that are just puns on sounds (without a figurative/literal gap), or jokes with no dual-reading mechanism, should be is_pivot=false.

Jokes to screen:
{jokes_block}

Respond with ONLY the JSON array."""


def make_jokes_block(batch: list[dict]) -> str:
    lines = []
    for j in batch:
        text = j["text"].replace("\n", " ").strip()
        lines.append(f'[{j["id"]}] {text[:200]}')
    return "\n".join(lines)


def prefilter_batch(client, batch: list[dict]) -> list[dict]:
    """Run Haiku pre-filter on a batch of jokes. Returns those that pass."""
    jokes_block = make_jokes_block(batch)
    prompt = PREFILTER_PROMPT.replace("{jokes_block}", jokes_block)

    try:
        response = client.messages.create(
            model="claude-haiku-5-5",
            max_tokens=1000,
            messages=[{"role": "user", "content": prompt}],
        )
        raw = response.content[0].text.strip()
        if raw.startswith("```"):
            parts = raw.split("```")
            raw = parts[1].lstrip("json").strip() if len(parts) > 1 else raw
        results = json.loads(raw)
    except Exception as e:
        print(f"  Pre-filter batch error: {e}", file=sys.stderr)
        return []

    id_to_joke = {j["id"]: j for j in batch}
    candidates = []
    for r in results:
        if r.get("is_pivot") and r.get("phrase"):
            jid = r["id"]
            if jid in id_to_joke:
                joke = dict(id_to_joke[jid])
                joke["pivot_phrase"] = r["phrase"]
                joke["pivot_move"] = r.get("move", "idiom_literalisation")
                candidates.append(joke)
    return candidates


def load_reddit_jokes(top_n: int) -> list[dict]:
    """Load top-N Reddit jokes by score."""
    print(f"Loading dataset (top {top_n} by score)...")
    from datasets import load_dataset
    ds = load_dataset("SocialGrep/one-million-reddit-jokes", split="train")

    # Filter out removed/deleted, format text
    jokes = []
    for row in ds:
        title = (row.get("title") or "").strip()
        body = (row.get("selftext") or "").strip()
        score = row.get("score") or 0

        if not title:
            continue
        if body in ("", "[removed]", "[deleted]", ".", " "):
            text = title
        else:
            text = f"{title}\n{body}"

        if len(text) < 20 or len(text) > 400:
            continue

        jokes.append({
            "id": row.get("id", ""),
            "text": text,
            "score": score,
            "source": "reddit",
            "source_url": f"https://reddit.com/r/Jokes/{row.get('id','')}",
        })

    jokes.sort(key=lambda x: x["score"], reverse=True)
    result = jokes[:top_n]
    print(f"  Loaded {len(result)} jokes (after filtering, sorted by score)")
    return result


def run_pipeline(jokes: list[dict], client, workers: int = 8) -> list[dict]:
    """Pre-filter then full-judge. Returns scored candidates."""
    # --- Pre-filter ---
    batch_size = 20
    batches = [jokes[i:i+batch_size] for i in range(0, len(jokes), batch_size)]
    print(f"\nPre-filter: {len(jokes)} jokes in {len(batches)} batches (Haiku)...")

    all_candidates = []
    lock = threading.Lock()
    done = [0]

    def run_batch(batch):
        result = prefilter_batch(client, batch)
        with lock:
            done[0] += 1
            all_candidates.extend(result)
            if done[0] % 20 == 0 or done[0] == len(batches):
                print(f"  {done[0]}/{len(batches)} batches — {len(all_candidates)} candidates so far")
        return result

    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(run_batch, batches))

    print(f"Pre-filter done: {len(all_candidates)} candidates from {len(jokes)} jokes")

    if not all_candidates:
        print("No candidates found.")
        return []

    # Deduplicate by pivot phrase
    seen_phrases: set[str] = set()
    deduped = []
    for c in all_candidates:
        p = c.get("pivot_phrase", "").lower().strip()
        if p and p not in seen_phrases:
            seen_phrases.add(p)
            deduped.append(c)
        elif not p:
            deduped.append(c)
    print(f"After dedup by phrase: {len(deduped)} candidates")

    # --- Full judge ---
    print(f"\nFull judge: {len(deduped)} candidates (Sonnet)...")
    scored = []

    def judge_one(c):
        result = _judge.call_api(client, c["id"], c["text"])
        return {**c, "judge_score": result.get("score"), "diagnosis": result.get("diagnosis")}

    with ThreadPoolExecutor(max_workers=min(workers, len(deduped))) as pool:
        futures = {pool.submit(judge_one, c): c for c in deduped}
        for i, fut in enumerate(as_completed(futures), 1):
            try:
                r = fut.result()
                scored.append(r)
                sc = r.get("judge_score")
                phrase = r.get("pivot_phrase", "")
                sc_str = f"{sc:.2f}" if sc else "ERR"
                print(f"  [{i:3}/{len(deduped)}] {sc_str} — \"{phrase}\" — {r['text'][:60]}")
            except Exception as e:
                print(f"  ERROR: {e}", file=sys.stderr)

    return scored


def promote_to_pivot_phrases(scored: list[dict], threshold: float = 2.75) -> int:
    """Add confirmed pivot phrases (score >= threshold) to pivot_phrases.jsonl."""
    pivot_path = DATA / "pivot_phrases.jsonl"

    existing: set[str] = set()
    if pivot_path.exists():
        with open(pivot_path) as f:
            for line in f:
                p = json.loads(line)
                if p.get("phrase"):
                    existing.add(p["phrase"].lower().strip())

    promoted = 0
    with open(pivot_path, "a", encoding="utf-8") as f:
        for c in scored:
            sc = c.get("judge_score")
            if sc is None or sc < threshold:
                continue
            phrase = c.get("pivot_phrase", "").strip()
            if not phrase or phrase.lower() in existing:
                continue

            quality = "high" if sc >= 3.25 else "medium" if sc >= 2.75 else "low"
            record = {
                "phrase": phrase,
                "move": c.get("pivot_move", "idiom_literalisation"),
                "reading_summary": "",
                "example_joke_id": c["id"],
                "example_score": sc,
                "example_text": c["text"],
                "quality": quality,
                "source": "reddit",
            }
            f.write(json.dumps(record) + "\n")
            existing.add(phrase.lower())
            promoted += 1

    return promoted


def main() -> None:
    ap = argparse.ArgumentParser(description="Mine Reddit jokes for pivot phrases")
    ap.add_argument("--api-key", help="Anthropic API key")
    ap.add_argument("--top-n", type=int, default=5000, help="Top N jokes by score (default: 5000)")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--threshold", type=float, default=2.75,
                    help="Min judge score to add to pivot_phrases.jsonl (default: 2.75)")
    ap.add_argument("--out", type=Path, default=DATA / "reddit_candidates.jsonl")
    args = ap.parse_args()

    api_key = args.api_key or os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        sys.exit("ERROR: provide --api-key or set ANTHROPIC_API_KEY")

    client = _judge.anthropic.Anthropic(api_key=api_key)

    jokes = load_reddit_jokes(args.top_n)
    scored = run_pipeline(jokes, client, workers=args.workers)

    # Save all scored candidates
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        for c in scored:
            f.write(json.dumps(c, default=str) + "\n")
    print(f"\nWrote {len(scored)} scored candidates to {args.out}")

    # Promote high scorers
    promoted = promote_to_pivot_phrases(scored, threshold=args.threshold)
    print(f"Promoted {promoted} new pivot phrases to data/pivot_phrases.jsonl")

    # Summary
    above = [c for c in scored if (c.get("judge_score") or 0) >= args.threshold]
    print(f"\nResults: {len(above)}/{len(scored)} candidates scored >= {args.threshold}")
    above.sort(key=lambda x: x.get("judge_score", 0), reverse=True)
    for c in above[:15]:
        sc = c.get("judge_score", 0)
        print(f'  {sc:.2f} "{c.get("pivot_phrase","")}": {c["text"][:70]}')


if __name__ == "__main__":
    main()
