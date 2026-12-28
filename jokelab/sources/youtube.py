"""YouTube channel ingestion.

yt-dlp lists recent uploads (flat, no download), then transcripts are pulled
per video. Auto-captions on comedy delivery are messy — missing punctuation,
mangled homophones, no paragraph breaks — and for this project the exact
wording of a punchline matters enormously. So `clean_transcripts` runs an LLM
pass to recover clean joke text, which is worth the cost here.

Note: youtube-transcript-api changed to an instance API in 1.x
(YouTubeTranscriptApi().fetch(video_id)), unlike most tutorials online which
show the old static method.
"""

from __future__ import annotations

from typing import Any

CHANNEL_SLUGS = {
    "mikeandjoelle": "mikeandjoelle",
    "docktok": "docktok",
    "yeahmadtv": "yeahmadtv",
}


def _source_name(channel_url: str) -> str:
    handle = channel_url.rstrip("/").split("/")[-1].lstrip("@").lower()
    return CHANNEL_SLUGS.get(handle, handle)


def list_videos(channel_url: str, limit: int = 25) -> list[dict[str, Any]]:
    """Recent uploads for a channel, newest first. Metadata only."""
    import yt_dlp

    url = channel_url.rstrip("/")
    if not url.endswith(("/videos", "/shorts")):
        url = url + "/videos"

    opts = {
        "quiet": True,
        "no_warnings": True,
        "extract_flat": True,        # don't resolve each video, just list
        "playlistend": limit,
        "skip_download": True,
    }
    out: list[dict[str, Any]] = []
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)
        for entry in (info or {}).get("entries", [])[:limit]:
            if not entry:
                continue
            vid = entry.get("id")
            if not vid:
                continue
            out.append(
                {
                    "video_id": vid,
                    "title": entry.get("title") or "",
                    "url": f"https://www.youtube.com/watch?v={vid}",
                    "duration": entry.get("duration"),
                }
            )
    return out


def get_transcript(video_id: str, max_chars: int = 4000) -> str | None:
    """Plain-text transcript, preferring manual captions over auto-generated."""
    try:
        from youtube_transcript_api import YouTubeTranscriptApi
    except ImportError:
        return None

    try:
        api = YouTubeTranscriptApi()
        try:
            # Prefer human-written captions when the channel provides them.
            listing = api.list(video_id)
            transcript = None
            for t in listing:
                if not t.is_generated and t.language_code.startswith("en"):
                    transcript = t
                    break
            if transcript is None:
                for t in listing:
                    if t.language_code.startswith("en"):
                        transcript = t
                        break
            if transcript is None:
                return None
            fetched = transcript.fetch()
        except Exception:
            fetched = api.fetch(video_id, languages=("en",))

        parts = []
        for snip in fetched:
            text = getattr(snip, "text", None)
            if text is None and isinstance(snip, dict):
                text = snip.get("text", "")
            if text:
                parts.append(text.strip())
        raw = " ".join(parts).strip()
        return raw[:max_chars] if raw else None
    except Exception:
        return None


CLEAN_PROMPT = """Below is a raw auto-generated YouTube caption track from a \
short comedy video. It has no punctuation, may mis-transcribe words, and may \
include intro/outro chatter or sponsor reads.

Recover the joke as clean written text. Rules:
- Output ONLY the joke itself, nothing else. No preamble, no commentary.
- Preserve the exact wording of the punchline as closely as the transcript \
allows - the specific words matter.
- Add punctuation and paragraph breaks so it reads properly.
- Strip greetings, channel plugs, "like and subscribe", and sponsor content.
- If the transcript contains no self-contained joke, output exactly: NO_JOKE

Transcript:
---
{transcript}
---"""


def clean_transcript(raw: str, client, model: str) -> str | None:
    """LLM pass to turn a caption dump into clean joke text."""
    try:
        resp = client.messages.create(
            model=model,
            max_tokens=1000,
            messages=[{"role": "user", "content": CLEAN_PROMPT.format(transcript=raw)}],
        )
        text = "".join(b.text for b in resp.content if b.type == "text").strip()
        if not text or text.strip().upper().startswith("NO_JOKE"):
            return None
        return text
    except Exception as exc:  # noqa: BLE001
        print(f"  [youtube] clean failed: {exc}")
        return None


def fetch(cfg: dict[str, Any], seen: set[str], client=None,
          model: str = "claude-sonnet-4-6") -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    per_channel = int(cfg.get("per_channel", 25))
    max_chars = int(cfg.get("max_transcript_chars", 4000))
    do_clean = bool(cfg.get("clean_transcripts", True)) and client is not None

    for channel in cfg.get("channels", []):
        source = _source_name(channel)
        try:
            videos = list_videos(channel, per_channel)
        except Exception as exc:  # noqa: BLE001
            print(f"  [youtube] {source}: listing failed ({exc})")
            continue

        fresh = [v for v in videos if f"yt:{v['video_id']}" not in seen]
        print(f"  [youtube] {source}: {len(videos)} listed, {len(fresh)} new")

        for v in fresh:
            raw = get_transcript(v["video_id"], max_chars)
            if not raw:
                continue
            text = clean_transcript(raw, client, model) if do_clean else raw
            if not text:
                continue
            out.append(
                {
                    "text": text,
                    "source": source,
                    "source_id": f"yt:{v['video_id']}",
                    "source_url": v["url"],
                    "score": None,
                }
            )
    return out
