---
license: cc-by-4.0
task_categories:
  - text-classification
language:
  - en
tags:
  - humor
  - jokes
  - computational-humor
  - benchmark
  - llm-judge
pretty_name: FrameShift
size_categories:
  - n<1K
---

# FrameShift

A corpus of 914 English jokes with human ratings, an empirically derived
rubric, and a validated LLM judge for computational humor research.

**Content notice:** The corpus contains adult humor — sexual jokes, crude
language, and dark themes. The `nsfw` field flags the strongest material
(97 of 914 jokes). Filter with `nsfw == False` for the safe subset.

---

## Dataset summary

Humor research has long suffered from two problems: rating corpora are small,
and automated judges are trained on agreement with other automated systems
rather than on a theory of why something is funny. FrameShift addresses both.

The corpus was built from internet joke sources and an LLM generation pipeline,
then rated by a single expert rater using the FrameShift rubric — a 775-line
theory of joke structure grounded in belief installation, frame correction, and
reader cost. The LLM judge achieves AUC 0.842 on a held-out 200-joke eval set,
against a random baseline of ~0.53.

---

## Corpus statistics

| Property | Value |
|---|---|
| Total jokes | 914 |
| Rated | 849 |
| Found (internet sources) | 508 |
| Generated (LLM) | 406 |
| Unrated | 65 |
| NSFW | 97 |
| Rating scale | 1.0 – 5.0 |
| Rating mean | 2.74 |
| Rating stdev | 0.53 |
| Eval set (frozen) | 200 jokes |

---

## Fields

| Field | Type | Description |
|---|---|---|
| `id` | string | Unique ID (`jNNN`) |
| `text` | string | Joke text |
| `source` | string | `reddit`, `found`, or `generated` |
| `is_generated` | bool | True if LLM-generated |
| `rating` | float \| null | Human rating 1.0–5.0 (null if unrated) |
| `reasoning` | string \| null | Rater's reasoning for the score |
| `nsfw` | bool | True if joke contains adult content |
| `nsfw_reason` | string \| null | Short description of NSFW content |
| `tags` | list[string] | Structural and diagnostic tags |
| `in_judge_prompt` | bool | True if the joke appears in the judge's k-shot examples |
| `predicted_rating` | float \| null | Judge's predicted score |
| `predicted_reasoning` | string \| null | Judge's diagnosis |

---

## Splits

There is one split (`train`) containing all 914 jokes. The 200-joke benchmark
eval set is identified by `data/eval_ids.json` in the
[FrameShift GitHub repo](https://github.com/a79ai/frameshift). It is
frozen — do not add eval jokes to training data.

---

## How to use

```python
from datasets import load_dataset

ds = load_dataset("amitp/frameshift")

# Safe subset only
safe = ds["train"].filter(lambda x: not x["nsfw"])

# Rated jokes with human scores
rated = ds["train"].filter(lambda x: x["rating"] is not None)

# Found jokes rated above 3.0
high_found = ds["train"].filter(
    lambda x: not x["is_generated"] and x["rating"] and x["rating"] >= 3.0
)
```

---

## Benchmarking

FrameShift includes a frozen 200-joke eval set and a benchmark runner. Any
model that can follow structured JSON instructions can be tested:

```bash
git clone https://github.com/a79ai/frameshift
cd frameshift
export ANTHROPIC_API_KEY=...
python3 benchmark/run_model.py --model claude-sonnet-4-6
```

For non-Anthropic models, see `CONTRIBUTING.md` — the adapter pattern covers
OpenRouter, Together AI, Groq, Ollama, and any OpenAI-compatible endpoint.

### Current leaderboard (AUC at threshold 2.5)

| Model | AUC |
|---|---|
| claude-sonnet-4-6 (reference) | **0.842** |
| claude-sonnet-5-5 | 0.696 |
| claude-haiku-5-5 | 0.627 |

---

## The rubric in brief

A joke installs a belief then corrects it. Gate 1 checks whether one dominant
innocent reading was installed before the punchline. Gate 2 checks whether the
resolution is inferred rather than narrated. The cost gate separates 2.5 from
4.0: a correction that costs the reader nothing scores at most 2.75; a
correction that implicates them, violates a norm, or exposes a truth scores
higher. The full rubric with worked corpus examples is in
`judge/rubric_merged.md`.

---

## Citation

```bibtex
@misc{frameshift2026,
  author    = {Amit Prakash},
  title     = {FrameShift: A Corpus, Rubric, and Validated Judge for Computational Humor Research},
  year      = {2026},
  url       = {https://github.com/a79ai/frameshift},
}
```

---

## License

Dataset annotations, ratings, rubric, and k-shot examples: **CC BY 4.0**.
Code: **MIT**.

Joke texts are sourced from internet search results and oral tradition;
individual authors are unknown. If you are the author of a joke in this corpus
and wish it removed, open an issue in the GitHub repo.
