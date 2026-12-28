# Corpus

914 jokes, one per line in `jokes.jsonl`. All files here are checked in and change only deliberately — they are the inputs the judge is built from.

## Files

| File | Records | What it is |
|---|---|---|
| `jokes.jsonl` | 914 | The full corpus. 506 found (human-authored), 349 generated (machine-authored), 59 unrated. |
| `jokes_nsfw.jsonl.gpg` | 104 | Adult-only jokes, same schema. Encrypted; decrypt with `gpg --decrypt jokes_nsfw.jsonl.gpg > jokes_nsfw.jsonl`. The passphrase is hidden somewhere in this repo. |

## Field reference

| Field | Type | Notes |
|---|---|---|
| `id` | string | Stable identifier, e.g. `j001`. Never reused. |
| `text` | string | The joke text, verbatim. |
| `source` | string | Where it came from: a site name, `"generated"`, or `"folklore"`. |
| `source_url` | string\|null | URL for found jokes where available. |
| `is_generated` | bool | `true` for machine-authored jokes. |
| `rating` | float\|null | Expert rating, 1.0–5.0. `null` for unrated records. |
| `reasoning` | string\|null | Expert's written rationale for the rating. |
| `predicted_rating` | float\|null | Judge's predicted score before human rating. |
| `predicted_reasoning` | string\|null | Judge's reasoning for the predicted score. |
| `predicted_channel` | string\|null | Judge's lane prediction (`belief_correction`, `convergence`, etc.). |
| `predicted_confidence` | float\|null | Judge's self-reported confidence. |
| `predicted_screen` | string\|null | Judge's pass/fail call before full scoring. |
| `tags` | list | Free-form labels, e.g. `["EXCLUDE_FROM_EVAL_in_judge_prompt"]`. |
| `notes` | string\|null | Miscellaneous notes from the rater. |
| `cluster_id` | string\|null | Cluster membership for near-duplicate detection. |
| `status` | string | `"active"` for records included in evaluation. |
| `origin` | object\|null | Reconstruction of how the joke was built (see below). |
| `in_judge_prompt` | string\|null | Why this record appears in the judge prompt (`"rubric_anchor"`, `"kshot_example"`, etc.). |

## Evaluation exclusions

Records with `in_judge_prompt` set, or with tag `EXCLUDE_FROM_EVAL_in_judge_prompt`, are excluded from all evaluation pools. The calibration harness (`judge/calibration.py`) applies this filter automatically via `eval_pool()`.

## Origin field

~190 records have an `origin` object capturing how the joke was constructed. Fields:

| Field | What it records |
|---|---|
| `kernel` | The core idea or observation the joke starts from |
| `kernel_move` | The first transformation applied to the kernel |
| `found_or_invented` | Whether the kernel was found in the wild or invented |
| `steps` | Sequence of `{phase, move, what_it_did}` construction steps |
| `delivery_jump` | How the final phrasing differs from the kernel |
| `limits` | What couldn't be fixed about the joke |
| `speculative_not_historical` | Whether the reconstruction is inferred or documented |

## Rating scale

| Score | Meaning |
|---|---|
| 1.0–1.5 | A gate failed: no belief was installed, or the resolution was narrated not inferred |
| 2.0–2.25 | Gates pass but something specific is broken (register, telegraphing, etc.) |
| 2.5–2.75 | Clean mechanism, nobody exposed — the modal joke |
| 3.0–3.25 | Someone genuinely revealed |
| 3.5–4.0 | Correction costs the reader something |
| 4.5–5.0 | Reader built the wrong scene themselves |

The full theory is in `judge/rubric_merged.md`.

## Corpus statistics

- 506 found jokes, mean rating 2.96
- 349 generated jokes, mean rating 2.28
- Of 349 generated, only 3 cleared 2.75
- 86% of rated jokes fall between 2.5 and 3.5
