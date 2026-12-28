"""r/Jokes ingestion.

Two paths:
  * Public JSON endpoint (no credentials). Works fine from a home IP.
    Rate-limited and occasionally 403s from datacenter IPs.
  * PRAW (credentials). More robust; create an app at
    https://www.reddit.com/prefs/apps -> "script" -> free.

Reddit jokes are split across title (setup) and selftext (punchline), so the
two are joined. Posts with no selftext are usually one-liners where the title
carries the whole joke.
"""

from __future__ import annotations

import time
from typing import Any

import requests


BASE = "https://www.reddit.com"


def _clean(title: str, body: str) -> str | None:
    body = (body or "").strip()
    if body in {"[removed]", "[deleted]"}:
        return None
    title = (title or "").strip()
    if not title:
        return None
    if not body:
        return title
    # Reddit convention: title is setup, body is punchline.
    return f"{title}\n\n{body}"


def _keep(text: str, score: int, cfg: dict[str, Any]) -> bool:
    if score < cfg.get("min_score", 0):
        return False
    if len(text) > cfg.get("max_chars", 2500):
        return False
    return True


def fetch_public(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    sub = cfg.get("subreddit", "Jokes")
    listing = cfg.get("listing", "top")
    limit = int(cfg.get("limit", 100))
    ua = cfg.get("user_agent") or "joke-lab/1.0"

    url = f"{BASE}/r/{sub}/{listing}.json"
    params: dict[str, Any] = {"limit": min(limit, 100)}
    if listing == "top":
        params["t"] = cfg.get("period", "day")

    out: list[dict[str, Any]] = []
    after = None
    while len(out) < limit:
        if after:
            params["after"] = after
        resp = requests.get(url, params=params, headers={"User-Agent": ua}, timeout=30)
        resp.raise_for_status()
        payload = resp.json()
        children = payload.get("data", {}).get("children", [])
        if not children:
            break
        for ch in children:
            d = ch.get("data", {})
            if d.get("stickied") or d.get("over_18") and not cfg.get("allow_nsfw", True):
                continue
            text = _clean(d.get("title", ""), d.get("selftext", ""))
            if not text or not _keep(text, d.get("score", 0), cfg):
                continue
            out.append(
                {
                    "text": text,
                    "source": "reddit",
                    "source_id": f"reddit:{d.get('id')}",
                    "source_url": f"{BASE}{d.get('permalink', '')}",
                    "score": d.get("score", 0),
                }
            )
        after = payload.get("data", {}).get("after")
        if not after:
            break
        time.sleep(2)  # be polite
    return out[:limit]


def fetch_praw(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    import praw  # imported lazily so the dependency is optional

    reddit = praw.Reddit(
        client_id=cfg["client_id"],
        client_secret=cfg["client_secret"],
        user_agent=cfg.get("user_agent") or "joke-lab/1.0",
    )
    sub = reddit.subreddit(cfg.get("subreddit", "Jokes"))
    listing = cfg.get("listing", "top")
    limit = int(cfg.get("limit", 100))

    if listing == "top":
        posts = sub.top(time_filter=cfg.get("period", "day"), limit=limit)
    elif listing == "new":
        posts = sub.new(limit=limit)
    else:
        posts = sub.hot(limit=limit)

    out = []
    for p in posts:
        if getattr(p, "stickied", False):
            continue
        text = _clean(p.title, getattr(p, "selftext", ""))
        if not text or not _keep(text, int(getattr(p, "score", 0)), cfg):
            continue
        out.append(
            {
                "text": text,
                "source": "reddit",
                "source_id": f"reddit:{p.id}",
                "source_url": f"{BASE}{p.permalink}",
                "score": int(getattr(p, "score", 0)),
            }
        )
    return out


def fetch(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    if cfg.get("client_id") and cfg.get("client_secret"):
        try:
            return fetch_praw(cfg)
        except Exception as exc:  # noqa: BLE001 - fall back rather than fail the run
            print(f"  [reddit] PRAW failed ({exc}); falling back to public JSON")
    return fetch_public(cfg)
