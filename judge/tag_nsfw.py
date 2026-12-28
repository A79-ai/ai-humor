"""Batch-classify jokes as NSFW using claude-haiku-5-5 at low effort.

Adds an `nsfw` boolean field (and optional `nsfw_reason`) to each record in
jokes.jsonl. Skips records that already have the field. Safe to re-run.

Usage:
    python3 judge/tag_nsfw.py                   # classifies all untagged jokes
    python3 judge/tag_nsfw.py --dry-run         # prints decisions without writing
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import anthropic

ROOT = Path(__file__).parent.parent
JOKES_FILE = ROOT / "data" / "jokes.jsonl"
MODEL = "claude-haiku-5-5"
WORKERS = 12

SYSTEM = """\
You are a content classifier. Decide whether a joke contains NSFW content that
would require an adult content warning on a research website.

NSFW means any of:
- Sexual content or innuendo (mild counts — "boobs", "masturbat*", "condom")
- Explicit language (fuck, shit, cunt, etc.)
- Graphic violence, gore, or torture
- Content sexualising minors
- Detailed drug use beyond passing mention

NOT nsfw:
- Dark humour (death, suicide as punchline) where nothing is graphic
- Alcohol mentioned in passing
- Mild profanity like "ass" in a non-sexual context
- Religious or racial humour (offensive, but not adult-gated)

Respond with ONLY a JSON object:
{"nsfw": true, "reason": "one short phrase"}
or
{"nsfw": false}
"""


def classify(client: anthropic.Anthropic, joke: dict) -> tuple[str, bool, str]:
    text = joke["text"]
    response = client.messages.create(
        model=MODEL,
        max_tokens=1024,
        output_config={"effort": "low"},
        system=SYSTEM,
        messages=[{"role": "user", "content": f'> {text}'}],
    )
    text_block = next((b for b in response.content if hasattr(b, "text")), None)
    if text_block is None:
        raise ValueError(f"No text block in response for {joke['id']}")
    raw = text_block.text.strip()
    if raw.startswith("```"):
        parts = raw.split("```")
        raw = parts[1].lstrip("json").strip() if len(parts) > 1 else raw
    start = raw.find("{")
    if start == -1:
        raise ValueError(f"No JSON object found in response: {raw[:80]}")
    parsed, _ = json.JSONDecoder().raw_decode(raw, start)
    return joke["id"], bool(parsed["nsfw"]), parsed.get("reason", "")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--api-key")
    args = ap.parse_args()

    api_key = args.api_key or os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        sys.exit("Set ANTHROPIC_API_KEY")

    jokes = [json.loads(l) for l in JOKES_FILE.read_text().splitlines() if l.strip()]
    untagged = [j for j in jokes if "nsfw" not in j]
    print(f"{len(jokes)} jokes total, {len(untagged)} untagged")

    if not untagged:
        print("Nothing to do.")
        return

    client = anthropic.Anthropic(api_key=api_key)
    results: dict[str, tuple[bool, str]] = {}
    lock = threading.Lock()
    done = [0]

    def tag_one(joke):
        jid, nsfw, reason = classify(client, joke)
        with lock:
            results[jid] = (nsfw, reason)
            done[0] += 1
            flag = "NSFW" if nsfw else "ok  "
            print(f"  [{done[0]:3}/{len(untagged)}] {flag}  {joke['text'][:60]}")
        return jid

    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futures = {pool.submit(tag_one, j): j for j in untagged}
        for fut in as_completed(futures):
            try:
                fut.result()
            except Exception as e:
                j = futures[fut]
                print(f"  ERROR {j['id']}: {e}", file=sys.stderr)

    nsfw_count = sum(1 for nsfw, _ in results.values() if nsfw)
    print(f"\n{nsfw_count} NSFW / {len(results)} classified")

    if args.dry_run:
        print("Dry run — not writing.")
        return

    # Merge results back into jokes list
    by_id = {j["id"]: j for j in jokes}
    for jid, (nsfw, reason) in results.items():
        by_id[jid]["nsfw"] = nsfw
        if reason:
            by_id[jid]["nsfw_reason"] = reason

    JOKES_FILE.write_text(
        "\n".join(json.dumps(j, ensure_ascii=False) for j in jokes) + "\n",
        encoding="utf-8",
    )
    print(f"Written to {JOKES_FILE}")


if __name__ == "__main__":
    main()
