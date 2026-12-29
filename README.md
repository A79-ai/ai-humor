# FrameShift

I've been collecting and telling jokes since I was six. When I wanted an AI side project in a less crowded area, humor felt like the right one. It's genuinely hard, and unlike most creative tasks, a joke tells you in three seconds whether it worked.

This repo has what came out of that project: 904 jokes I rated and annotated by hand, a judge that scores jokes on a 1–5 scale, and a benchmark for testing how well models can tell what's funny.

The short version of what I ran into: once you teach a model the structure of a joke, it can produce jokes that pass every structural check and still aren't funny. Getting a judge to tell the difference took about five months of iteration.

The full story is in the [blog post](https://BLOG_URL_HERE).

---

## Quick start

```bash
git clone https://github.com/A79-ai/joke-bench.git
cd joke-bench
pip install -e .
export ANTHROPIC_API_KEY=sk-ant-...

python3 judge/score.py "Why did the scarecrow win an award? Outstanding in his field."
```

Output:
```json
{
  "id": "cli",
  "score": 2.63,
  "diagnosis": {
    "comic_register": "joke",
    "lane": "belief_correction",
    "gate1_pass": true,
    "gate2_inferred": true,
    "cost_to_reader": "none",
    "distance_to_resolution": "instant",
    "template_familiar": true,
    ...
  }
}
```

Or read from stdin:
```bash
echo "My wife told me I had to stop acting like a flamingo. I had to put my foot down." | python3 judge/score.py -
```

---

## What's in here

| Artifact | Location | What it is |
|---|---|---|
| Corpus | `data/jokes.jsonl` | 904 jokes rated and annotated by hand |
| NSFW corpus | `data/jokes_nsfw.jsonl.gpg` | 97 adult jokes from the corpus with encrypted text; passphrase hidden in the repo |
| Measurement set | `data/measurement_set_ids.txt` | 100 frozen joke IDs, stratified by rating and origin; the benchmark eval set |
| Rubric | `judge/rubric_merged.md` | The rubric the judge uses, with worked examples from the corpus |
| k-shot examples | `judge/kshot_examples.md` | 16 annotated jokes included in the judge prompt |
| Judge | `judge/judge.py` | Model-agnostic scorer with file caching and prompt caching |
| Score CLI | `judge/score.py` | Score a single joke from the command line |
| Benchmark runner | `benchmark/run_model.py` | Run any model on the measurement set; outputs AUC, Spearman r, and accuracy |

---

## Corpus format

Each line of `data/jokes.jsonl` is a JSON object:

```json
{
  "id": "j001",
  "text": "What do suicide bombers fear most? Dying alone.",
  "is_generated": false,
  "rating": 5.0,
  "reasoning": {
    "belief": "The reader hears 'dying alone' as a fear of a lonely death, with no loved ones present.",
    "pivot": "'Dying alone' — the idiom's emotional reading (lonely death) versus its literal reading (dying without also killing others).",
    "verdict": "Single dominant prediction, hard invert. The subject forces the literal reading; the reader supplies the connection unassisted.",
    "craft": "Bare riddle form — no scene, no characters. When the subject alone forces the second reading, construction is subtraction."
  }
}
```

**Fields:**
- `id` — unique identifier (e.g. `j001`)
- `text` — joke text. NSFW jokes show a placeholder; full text is in `data/jokes_nsfw.jsonl.gpg`
- `is_generated` — `false` = found or collected (internet, oral tradition); `true` = AI-generated, with varying levels of human input (in some cases I supplied a pivot phrase or setup, the model supplied the rest; in others the model wrote the whole thing)
- `rating` — 1.0–5.0 on a single-rater scale. 3.0 is the threshold for a joke that works; most of the corpus sits between 2.0 and 4.0
- `nsfw` *(NSFW corpus only)*: `true`; text in the public file is replaced with a placeholder
- `reasoning` — structured annotation:
  - `belief`: what the reader holds as true at the end of the setup
  - `pivot`: the word, phrase, or situation that carries two readings
  - `verdict`: why it succeeds or fails as a joke
  - `craft` *(optional)*: additional observation about construction; present only where it adds something specific

---

## How the judge works

My first attempt was plain k-shot prompting: hand the model examples of jokes with my ratings and explanations, then ask it to score new ones. It rated jokes too high about 2.4 times as often as too low.

So I wrote a rubric based on how I think jokes actually work. Most jokes are two stories stitched together. The setup leaves the reader holding one specific belief, and the punchline flips it to another. Giving the model that rubric moved Sonnet's Spearman correlation against my ratings from 0.25 to 0.44 on a held-out set.

Then I tried using the rubric in a generation loop: generate variations, score them, keep the winners, repeat. Every joke that came out passed the rubric, and every unassisted one fell flat. Because I had built the rubric only from jokes that worked, it had no way to spot something that checked every box and was still empty.

What finally helped was forcing the judge to simulate a cold reader. Before scoring anything, it stops at the end of the setup and writes out what an audience member actually believes at that moment. That catches a huge share of bad generated jokes, especially the ones where the setup never really establishes a belief or gives away the punchline too early.

After 11 rounds of iterating on specific failure modes, Sonnet 4.6 with the full rubric reached 0.842 AUC on the development set. In the current rubric, every joke goes through three main checks:

- **Gate 1 (setup belief):** Does the setup leave the reader holding one clear, innocent belief? If the reader is already suspicious, or the setup is too vague, there's nothing to flip. Failures cap at 1.5.
- **Gate 2 (inferred resolution):** Does the reader get to close the gap themselves? If the punchline explains the joke instead of letting it land, the payoff is gone. Failures cap at 2.25.
- **Cost to the reader:** A clean correction on its own usually tops out around 2.5–2.75. To clear 3.0, the flip has to sting a little or leave something behind: you realized you built the wrong picture in your head, a social norm got poked and left standing, or someone's pedestal just gave way.

The full rubric with worked examples at every rating band is in `judge/rubric_merged.md`, and the iteration history is in `EXPERIMENTS.md`.

---

## Why generated jokes keep failing

Even with the rubric, models tend to break in the same few ways when they try to write jokes:

- **They lose track of who knows what.** A lot of jokes depend on one character not knowing something another character knows. Models can set that up in the first sentence and forget it by the second, because they're tracking phrasing rather than what each person in the scene actually knows.
- **They don't sanity-check the story.** Once a model lands on something that sounds clever, it stops checking whether the scene makes sense. Obvious plot holes go right past it until you point them out.
- **They can't picture the scene.** Some jokes work partly because of the image they paint: something absurd or endearing before the pivot even lands. Models can mimic the linguistic structure of this, but they don't have a real sense of which images are charming and which are just odd. The inverse matters too: setups that fall apart the moment you try to picture them. I saw one where a police officer administering a sobriety test is mistaken for a dance instructor. If you actually imagine it, the scene is too implausible to hold as a sincere belief, so the punchline has nothing to correct. The model generated it and scored it well.
- **They know the rules but can't feel them.** A lot of what makes something funny is subtle: the register a punchline needs to land in, the right distance between setup and correction, whether a word choice adds lightness or kills it. Models know all of this in theory and when you explain a flaw they get it right away. Getting it right while writing, without being told, is the part they haven't cracked.

---

## Leaderboard

Evaluated on the 100-joke measurement set (`data/measurement_set_ids.txt`), using 3.0 as the bar for a joke that actually works. The measurement set is frozen; the IDs won't change, so results stay comparable over time. The judge works with any model that can reliably return structured JSON.

| Model | Spearman r | Acc@3.0 |
|---|---|---|
| GPT-6.3 Astra | **0.745** | **91%** |
| GPT-6.2 Sol | 0.623 | 84% |
| Opus 5.5 | 0.552 | 78% |
| GPT-6 Luna | 0.545 | 80% |
| Sonnet 4.6 | 0.385 | 73% |
| Haiku 5.5 | 0.118 | 70% |
| *Majority baseline* | — | 71% |
| *your model* | | |

To add a result:

```bash
python3 benchmark/run_model.py --model <model-id>
# results saved to benchmark/results/<model>_<timestamp>.json
```

Open a PR with your result file and a new row in the table. Contributions to the corpus (new jokes with ratings and annotations) are also welcome. See `CONTRIBUTING.md` for both protocols.

---

## Cite & license

```bibtex
@misc{frameshift2026,
  author    = {Amit Prakash},
  title     = {FrameShift: A Corpus, Rubric, and Validated Judge for Computational Humor Research},
  year      = {2026},
  url       = {https://github.com/A79-ai/joke-bench},
}
```

Code is MIT. Corpus annotations, ratings, rubric, and k-shot examples are CC BY 4.0. See `LICENSE`.

Found joke texts (`is_generated: false`) in `data/jokes.jsonl` come from internet search results and oral tradition; individual authors are unknown.

---

## The restricted section

Some of the funniest jokes in the corpus are adult humor. I didn't want to put them behind a request form (that just slows people down), and I didn't want them sitting out in plain sight either.

So 97 jokes tagged `nsfw: true` have their text replaced with a placeholder in the public file, while the full records live in `data/jokes_nsfw.jsonl.gpg`. The decryption key isn't private, just hidden somewhere in the repo as a small puzzle. If you (or an agent) read through the codebase carefully, you'll find it.

All ratings, tags, and annotations for those jokes stay visible in the public corpus, so nothing about the benchmark is hidden. None of the 97 NSFW jokes appear in the measurement set, so `benchmark/run_model.py` works out of the box without decrypting.
