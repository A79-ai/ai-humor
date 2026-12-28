"""Test Sonnet 5.5 at effort=low on the 10 worst false negatives.

Bypasses cache via temperature=1 so low-effort calls actually run.
"""
import json, os, sys
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "judge"))
import judge as _judge
import anthropic as _anthropic

DIAG_JOKES = ROOT / "data" / "diag_false_negatives.jsonl"

jokes = [json.loads(l) for l in open(DIAG_JOKES)]

api_key = os.environ.get("ANTHROPIC_API_KEY")
if not api_key:
    sys.exit("Set ANTHROPIC_API_KEY")

_judge._MODEL = "claude-sonnet-5-5"

_orig_single = _judge._single_api_call

def _low_effort_call(client, joke_id, user_msg, temperature):
    parts = _judge._MODEL.split("-")
    major = next((int(p) for p in parts if p.isdigit()), 0)
    max_tokens = 4000 if major >= 5 else 1200
    kwargs = {"model": _judge._MODEL, "max_tokens": max_tokens,
              "output_config": {"effort": "low"}}
    if major < 5:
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
        parts2 = raw.split("```")
        raw = parts2[1].lstrip("json").strip() if len(parts2) > 1 else raw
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

_judge._single_api_call = _low_effort_call

client = _anthropic.Anthropic(api_key=api_key)

print(f"{'Human':>6}  {'5.5 high':>8}  {'5.5 low':>7}  {'Δ':>5}  Joke")
print("-" * 85)

for j in jokes:
    user_msg = f"Rate this joke. Respond with ONLY the JSON object — no prose:\n\n> {j['text']}"
    result = _low_effort_call(client, j["id"], user_msg, 0)
    low = result.get("score")
    high = j["sonnet55_pred"]
    delta = (low - high) if low is not None else float("nan")
    low_str = f"{low:.2f}" if low is not None else "ERR"
    sign = "▲" if delta > 0.1 else ("▼" if delta < -0.1 else " ")
    print(f'{j["human_rating"]:>6.2f}  {high:>8.2f}  {low_str:>7}  {sign}{abs(delta):>4.2f}  {j["text"][:50]}')
