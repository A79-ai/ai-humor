#!/usr/bin/env python3
"""
Expand compressed joke texts using DuckDuckGo + Claude.

Writes jokes/data/expansions.json — a dict of {joke_id: {status, text}}.
Run this offline; the editor reads the file at startup.

Usage:
    python3 jokes/scripts/expand_compressed.py
    python3 jokes/scripts/expand_compressed.py --id j634   # single joke
    python3 jokes/scripts/expand_compressed.py --retry     # redo not_found entries
"""
import argparse
import json
import os
import pathlib
import re
import sys
import time
import urllib.parse

REPO = pathlib.Path(__file__).resolve().parent.parent.parent
DATA = REPO / "jokes" / "data" / "jokes.jsonl"
OUT  = REPO / "jokes" / "data" / "expansions.json"

dotenv = REPO / ".env"
if dotenv.exists():
    for line in dotenv.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, _, v = line.partition("=")
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))

import anthropic
import requests as _req

_client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

NARRATIVE_RE = re.compile(
    r'\b(walks?\s+into|walking|stumbled?|found?\s+a|went\s+to|sitting\s+at|'
    r'tells?\s+his|asks?\s+his|arrives?\s+at)\b', re.I
)

def is_compressed(j: dict) -> bool:
    if j.get("is_generated"):
        return False
    if j.get("compressed"):
        return True
    words = len(j["text"].split())
    return 15 < words < 65 and bool(NARRATIVE_RE.search(j["text"]))


def expand(joke: dict) -> str | None:
    """Ask Claude if it knows the full joke from memory; fall back to web search."""
    text = joke["text"]

    # Stage 1: Claude from memory
    prompt = (
        f"This appears to be a compressed or paraphrased version of a longer joke:\n\n"
        f"\"{text}\"\n\n"
        f"If you recognise this joke and know the full, original wording, write it out in full. "
        f"Include all the setup, any back-and-forth, and the punchline exactly as the joke is told. "
        f"Return ONLY the joke text — no commentary, no attribution, no surrounding quotes. "
        f"If you don't recognise it or can't expand it confidently, reply with exactly: NOT_FOUND"
    )
    msg = _client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=800,
        messages=[{"role": "user", "content": prompt}],
        timeout=30,
    )
    result = msg.content[0].text.strip()
    if result != "NOT_FOUND" and len(result) > len(text):
        return result

    # Stage 2: web search fallback (Google CSE if keys present, else DuckDuckGo)
    query = text[:70].strip() + " joke"
    snippets = _google_snippets(query) or _ddg_snippets(query)

    if not snippets:
        return None

    snippet_block = "\n\n".join(f"[{i+1}] {s}" for i, s in enumerate(snippets))
    prompt2 = (
        f"I have a compressed/shortened version of a joke:\n\n"
        f"\"{text}\"\n\n"
        f"Here are web search snippets that may contain the full version:\n\n"
        f"{snippet_block}\n\n"
        f"Extract the FULL, complete joke text from these snippets. "
        f"Return ONLY the joke text itself — no commentary, no attribution, no quotes. "
        f"If you cannot find a clearly fuller version, reply with exactly: NOT_FOUND"
    )
    msg2 = _client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=800,
        messages=[{"role": "user", "content": prompt2}],
        timeout=30,
    )
    result2 = msg2.content[0].text.strip()
    if result2 == "NOT_FOUND" or len(result2) <= len(text):
        return None
    return result2


def _google_snippets(query: str) -> list[str]:
    """Google Custom Search JSON API — requires GOOGLE_API_KEY + GOOGLE_CSE_ID."""
    key = os.environ.get("GOOGLE_API_KEY")
    cx  = os.environ.get("GOOGLE_CSE_ID")
    if not key or not cx:
        return []
    try:
        r = _req.get(
            "https://www.googleapis.com/customsearch/v1",
            params={"key": key, "cx": cx, "q": query, "num": 5},
            timeout=12,
        )
        r.raise_for_status()
        items = r.json().get("items", [])
        return [item.get("snippet", "") for item in items if item.get("snippet")]
    except Exception as e:
        print(f"    google error: {e}")
        return []


def _ddg_snippets(query: str) -> list[str]:
    """DuckDuckGo HTML fallback."""
    try:
        hdrs = {"User-Agent": "Mozilla/5.0 (compatible; joke-expander/1.0)"}
        r = _req.get(
            "https://html.duckduckgo.com/html/",
            params={"q": query},
            headers=hdrs,
            timeout=12,
        )
        snippets = re.findall(r'<a class="result__snippet"[^>]*>(.*?)</a>', r.text, re.S)
        return [re.sub(r'<[^>]+>', '', s).strip() for s in snippets[:6]]
    except Exception as e:
        print(f"    ddg error: {e}")
        return []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--id", help="Process a single joke ID only")
    ap.add_argument("--retry", action="store_true", help="Retry not_found entries")
    args = ap.parse_args()

    jokes = [json.loads(l) for l in open(DATA, encoding="utf-8") if l.strip()]

    # Load existing expansions
    if OUT.exists():
        expansions = json.loads(OUT.read_text(encoding="utf-8"))
    else:
        expansions = {}

    if args.id:
        targets = [j for j in jokes if j["id"] == args.id]
    else:
        targets = [j for j in jokes if is_compressed(j)]
        if args.retry:
            # Redo not_found, skip done
            targets = [j for j in targets if expansions.get(j["id"], {}).get("status") != "done"]
        else:
            # Skip anything already processed
            targets = [j for j in targets if j["id"] not in expansions]

    print(f"{len(targets)} jokes to expand\n")

    for i, j in enumerate(targets, 1):
        print(f"[{i}/{len(targets)}] {j['id']} ({len(j['text'].split())}w) — {j['text'][:55]!r}")
        result = expand(j)
        if result:
            expansions[j["id"]] = {"status": "done", "text": result}
            print(f"  → found ({len(result.split())}w)")
        else:
            expansions[j["id"]] = {"status": "not_found", "text": ""}
            print(f"  → not found")

        OUT.write_text(json.dumps(expansions, indent=2, ensure_ascii=False), encoding="utf-8")
        if i < len(targets):
            time.sleep(0.5)

    done = sum(1 for v in expansions.values() if v["status"] == "done")
    total = len([j for j in jokes if is_compressed(j)])
    print(f"\nDone. {done}/{total} compressed jokes have full text. Written to {OUT}")


if __name__ == "__main__":
    main()
