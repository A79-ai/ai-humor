# Contributing to JokeBench

## Adding a model to the leaderboard

### Anthropic models

```bash
export ANTHROPIC_API_KEY=sk-ant-...
python3 benchmark/run_model.py --model claude-sonnet-4-6
```

For Claude 5.x you can also pass `--effort low|medium|high`.

### Other providers (OpenAI, GPT-4o, Gemini, Llama, etc.)

The benchmark script calls `judge._single_api_call` for every joke. Swap that
function with any implementation that accepts `(client, joke_id, user_msg,
temperature)` and returns the same dict shape, and the rest of the pipeline
(caching, metrics, output) works unchanged.

**OpenRouter** covers hundreds of models with one API key and an
OpenAI-compatible interface:

```python
# benchmark/run_openrouter.py
import sys
sys.path.insert(0, "judge")
import judge as _judge
from openai import OpenAI
import json, os, time
from benchmark.run_model import load_eval_jokes, run_eval, metrics
from datetime import datetime, timezone
from pathlib import Path

MODEL = "openai/gpt-4o"           # any OpenRouter model slug
client = OpenAI(
    base_url="https://openrouter.ai/api/v1",
    api_key=os.environ["OPENROUTER_API_KEY"],
)

def _openai_call(_, joke_id, user_msg, temperature):
    resp = client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": _judge.SYSTEM_PROMPT},
            {"role": "user",   "content": user_msg},
        ],
        temperature=0,
        max_tokens=1200,
    )
    raw = resp.choices[0].message.content.strip()
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as e:
        parsed = {"_parse_error": str(e), "_raw": raw}
    return {
        "id": joke_id,
        "score": float(parsed["score"]) if "score" in parsed and "_parse_error" not in parsed else None,
        "diagnosis": parsed.get("diagnosis"),
        "_parse_error": parsed.get("_parse_error"),
        "usage": {"input": resp.usage.prompt_tokens, "output": resp.usage.completion_tokens},
    }

_judge._MODEL = MODEL
_judge._single_api_call = _openai_call

jokes = load_eval_jokes()
t0 = time.time()
results = run_eval(jokes, None, workers=8, threshold=2.5)
m = metrics(results, 2.5)
print(m)
ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
out = Path(f"benchmark/results/{MODEL.replace('/', '_')}_{ts}.json")
out.write_text(json.dumps({"model": MODEL, "metrics": m, "results": results}, indent=2))
```

The same pattern works for Together AI, Groq, Ollama (local), or any
OpenAI-compatible endpoint — just change `base_url` and the model slug.

### Submitting results

Results are saved to `benchmark/results/<model>_<timestamp>.json`. Open a pull request that:

1. Adds your result file to `benchmark/results/`
2. Adds a row to the leaderboard table in `README.md`

**What counts as a valid submission:**
- Judge prompt unchanged — no modifications to `judge/judge.py`, `judge/rubric_merged.md`, or `judge/kshot_examples.md`
- Full measurement set scored — all 100 IDs in `data/measurement_set_ids.txt`
- Document the provider and any adapter code used

---

## Extending the corpus

Add jokes to `data/jokes.jsonl`. Each record requires:

```json
{
  "id": "jNNN",
  "text": "The joke text.",
  "source": "reddit | found | generated",
  "is_generated": false,
  "rating": null,
  "nsfw": false,
  "tags": []
}
```

Fields used by the benchmark: `id`, `text`, `rating`, `is_generated`, `nsfw`.

After adding jokes:
1. Rate them (see `judge/rubric_merged.md` for the rating scale)
2. Run `python3 judge/tag_nsfw.py` to classify NSFW content
3. Update `data/README.md` with the new counts

Do not modify `data/measurement_set_ids.txt` — the measurement set is frozen so leaderboard numbers stay comparable across runs.

---

## Maintaining the k-shot examples

The 16 worked examples in `judge/kshot_examples.md` are the most load-bearing part of the judge prompt. Changes here invalidate all cached results (the cache key includes the system prompt hash) and can shift AUC by several points.

**Before adding an example:**
- Check the found/generated balance — target 50/50
- Check the escape-hatch count — target ~1/3 of examples fire `NOT_ESTABLISHED` or similar
- Run the full benchmark against `claude-sonnet-4-6` after the change to confirm AUC stays within 0.01 of 0.842

**Before removing an example:**
- Same benchmark check
- Prefer replacing a weak example over removing without replacement

The Maintenance section at the bottom of `kshot_examples.md` tracks current counts and the rules for keeping the set balanced.

---

## Filing issues

Good issues include:
- A joke the judge scores far from human consensus, with the judge's diagnosis attached
- A gate definition that is ambiguous for a specific joke type
- A model result with an unexpected AUC (include the full result JSON)

For rubric questions, quote the specific passage in `judge/rubric_merged.md` you find unclear.
