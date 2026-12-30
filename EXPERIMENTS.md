# Jokes

A ladder of experiments on whether an LLM can be made funnier by giving it
thinking traces, a judge to prune against, and an index of ideas it would not
have reached on its own.

Jokes are the test task because they are short, cheap to generate, and easy to
score. The pipeline is the point; the blog task below reruns the same ladder on
longer-form output.

## Fixed pieces

Built once, then frozen. Nothing below is allowed to drift between experiments.

- **Judge / discriminator** — joke scorer built from the rated jokes JSONL plus
  the rubric. Model, prompt, and rubric are fixed. Exposed as a stateless
  CLI/API call (joke in, score out) so it stays consistent across runs, unlike
  a long chat.
- **Baseline** — a weaker base LLM produces jokes with no help; scored by the
  judge. Every experiment is measured against this number.

## Experiments

1. **Discriminator validation** — show the frozen judge does a good job on its own, before anything else is measured against it.
2. **K-shot traces** — put example thinking traces (e.g. the "dying alone" → suicide bomber path) in the prompt; show scores rise over baseline.
3. **Generate and prune, no traces** — base LLM generates ~10 candidates, judge picks the best. No path, just search plus selection.
4. **Traces plus generate and prune** — show traces, ask the LLM to reason the same way (start from an expression like "cold feet", find the complementary idea itself, combine, build the joke), then prune with the judge.
5. **Idea index retrieval** — same as 4, plus a retrieve tool over a repository of ideas (10–100 to start) the LLM cannot think of on its own. Traces stay constant; retrieved ideas are added to the prompt.
6. **Diverse index** — swap the jokes-only index for a cross-domain one (essays, films, science). Show jokes get better with the broader index. ~2,000 entries at ~200 tokens each still fits in context.
7. **Memory tagging** — independent of the creativity pipeline: prompt an LLM on a call transcript (or a post like the "breathing the same air" example) to pull out the interesting segments, explain why each is interesting, and generate tags. Tags plus context become metadata on the stored segment. This is the "intelligent memory" claim.

## Benchmark findings

Results from running the JokeBench judge across models. Reference AUC (the judge scoring itself, using claude-sonnet-4-6) is **0.842**.

| Model | Effort | AUC | Spearman r | Acc@2.5 |
|---|---|---|---|---|
| claude-sonnet-4-6 | default | 0.842 | — | — |
| claude-sonnet-5-5 | default | 0.696 | 0.407 | 0.525 |
| claude-sonnet-5-5 | low | 0.699 | 0.338 | 0.510 |
| claude-haiku-5-5 | default | 0.627 | 0.040 | 0.600 |

**Key finding — Sonnet 5.5 scores ~15 AUC points below Sonnet 4.6.** Diagnosis: score compression. Sonnet 5.5 predictions max at 3.5; human scores reach 5.0. 88 false negatives vs 6 false positives on the 100-joke measurement set. Effort level makes no meaningful difference (0.696 vs 0.699) — switching to `effort: low` helps the worst false negatives but creates equivalent new errors elsewhere, netting to zero on the full measurement set.

The rubric was developed across 11 prompt-engineering rounds with Sonnet 4.6 as the judge, so it is implicitly calibrated to 4.6's reasoning style. We also tested adding scored calibration examples (see `judge/kshot_examples_calibrated.md`) to anchor the high end of the scale; that variant raised 5.5-low to 0.742 but dropped the 4.6 reference to 0.820, trading headroom on 5.5 for degraded self-consistency on 4.6.

## Follow-ons

- **Blog pipeline** — rerun the same ladder on a blog task (baseline blog from five news articles on a given date, then judge, then traces, then index), once the joke pipeline works end to end.
- **Fine-tuning** on a few thousand traces. Deferred until there is training infrastructure.
- A toy Poisson-distribution proof of the generator/evaluator loop was floated as a first theoretical check and set aside in favour of the concrete pipeline.

## Layout

```
jokes/
  README.md      this file
  data/          raw data, checked in — see data/README.md
```
