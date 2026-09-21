# Raw data

Checked in, not generated. These files are the inputs the frozen judge is built
from, so they change only deliberately.

## Files

| File | Status | What it is |
|---|---|---|
| `rated_jokes.jsonl` | **missing — to add** | The rated jokes set. One joke per line with its human rating; the judge's few-shot anchors and its validation set (experiment 1) both come from here. |
| `rubric.md` | **missing — to add** | The scoring rubric the judge prompt embeds. Frozen once the judge is frozen. |

## Expected shape of `rated_jokes.jsonl`

One JSON object per line:

```json
{"id": "j0001", "joke": "<the joke text>", "rating": 7, "source": "<where it came from>", "notes": "<optional: why it rates that way>"}
```

`rating` is on whatever scale the rubric defines — keep it identical in the
rubric, the judge prompt, and this file.

If the real file uses different field names, change this note rather than
rewriting the data.
