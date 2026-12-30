# K-shot calibration set for the judge

Sixteen worked diagnoses. These go in the cached prompt prefix after
`rubric_merged.md`.

**These demonstrate the SCHEMA BEING FILLED, not jokes mapped to ratings.**
The judge's job is diagnosis; the score is derived in Python. An example that
shows a joke and a number teaches the wrong task.

---

## Composition, and why

| property | value | reason |
|---|---|---|
| found / generated | 8 / 8 | found jokes are longer and better-rated. An all-found set teaches "long, therefore good" without anyone writing it down. |
| escape hatches fired | 6 of 16 | a model that never sees `NOT_ESTABLISHED` used will never use it. **This is the most important property of the set.** |
| length-matched, rating differs | j486 (14w, 2.75) vs j517 (13w, 2.0); j734 (39w, 3.25) vs j745 (41w, 2.75) | teaches that length is not the variable |
| rating-similar, length differs | j734 (39w, 3.25) vs j591 (153w, 3.5) | same |
| every rating band 2.0–5.0 | yes | |

**Do not add examples without checking the found/generated balance and the
escape-hatch count.** Both drift the moment someone adds "one more good
example," and both failures are invisible in the output.

---

# FOUND JOKES

---

### F1 — `j003` · rated 5.0

> An 85-year-old man is asked for a sperm sample. He returns the jar empty the
> next day — he, his wife, and their neighbor Arleen all tried and failed.
> 'You asked your neighbor?!' 'Yep, none of us could get the jar open.'

```json
{"lane":"belief_correction",
 "gate1_belief":"Three people have been attempting to extract a semen sample from an 85-year-old man, and the neighbour was recruited into it.",
 "gate1_pass":true, "gate1_failure":"none",
 "gate2_inferred":true,
 "reassigned_element":"\"he, his wife, and their neighbour Arleen all tried and failed\"",
 "frame_a":"sexual", "frame_b":"domestic",
 "frame_b_evidence":"\"none of us could get the jar open\"",
 "who_is_exposed":"the reader", "as_what":"the author of the obscene reading",
 "exposure_evidence":"Nothing on the page is explicit. The scene the reader is holding was entirely supplied by them.",
 "is_a_fall":false, "fall_evidence":"NO_STANDING_TO_LOSE",
 "cost_to_reader":"implicated",
 "cost_evidence":"They must give up a scene they built and were slightly embarrassed to have built.",
 "distance_to_resolution":"a_beat","telegraphed":false,
 "template_familiar":false,"punch_direction_warranted":true,
 "uncertain_about":"nothing"}
```

**Note:** `is_a_fall` is false and it still scores 5.0. A fall is one route to
cost, not the only one.

---

### F2 — `j018` · rated 5.0

> We live near a Naval Base, you see, and every so often the boys come down to take my daughters out.
>
> Well, last Friday night a knock came to the door and a man said: "Good evening. My name is Lance, I've come to see your daughter Nance, I'd like to take her to the dance... any chance?"
>
> I said, "I dunno, I'll ask her!" I said, "Nance! There's a man called Lance, who'd like to take you to the dance... any chance?" She said, "I'll be right down!"
>
> Well, it wasn't very long till the door knocked again and a man said: "Good evening. My name is Joe, I've come to see your daughter Flo, I'd like to take her to the show... do you think she'll go?"
>
> I said, "I dunno, I'll ask her!" I said, "Flo! There's a man called Joe, who'd like to take you to the show... do you wanna go?" She said, "I'll be right down!"
>
> Well, it wasn't very long till the door knocked again, and a man said: "Good evening......... My name is Tucker........."

```json
{"lane":"belief_correction",
 "gate1_belief":"Every suitor announces himself in a rhyme naming himself, the daughter, and the outing.",
 "gate1_pass":true, "gate1_failure":"none",
 "gate2_inferred":true,
 "reassigned_element":"the two completed rhyme schemes, which taught the pattern the reader now completes",
 "frame_a":"courtship", "frame_b":"obscenity",
 "frame_b_evidence":"\"My name is Tucker.........\" — the ellipsis, against a twice-drilled rhyme scheme",
 "who_is_exposed":"the reader", "as_what":"the one who finished the rhyme",
 "exposure_evidence":"The text stops. Nothing obscene appears on the page.",
 "is_a_fall":false, "fall_evidence":"NO_STANDING_TO_LOSE",
 "cost_to_reader":"implicated",
 "cost_evidence":"The reader supplies the obscenity and is left holding that they did.",
 "distance_to_resolution":"real_work","telegraphed":false,
 "template_familiar":false,"punch_direction_warranted":true,
 "uncertain_about":"nothing"}
```

**Note:** the father repeats each rhyme upstairs, so the pattern lands twice
per suitor. That repetition looks like padding and is load-bearing — it is
what makes the reader able to complete the third.

---

### F3 — `j591` · rated 3.5 · **153 words**

> A bagpiper is asked to play at a graveside service for an elderly homeless
> man with no family or friends, at a graveyard beside a small village church.
> He gets lost, and being proud, does not ask directions. He arrives two hours
> late to find the priest and funeral director gone and no hearse. Only the
> gravediggers are left, sitting in the grass eating lunch. He apologises,
> looks down into the grave at the vault lid already in place, sighs, and
> starts to play. The workers put down their lunches and gather round. He plays
> Amazing Grace with everything he has for this poor man with nobody, and the
> workers begin to weep. They wept, the piper wept, they all wept together. As
> he reaches his car he hears one of them say, in a shaky voice: 'I've never
> seen anything like that before... and I've been installing septic tanks for
> twenty years.'

```json
{"lane":"belief_correction",
 "gate1_belief":"He played at a pauper's funeral and moved the gravediggers to tears.",
 "gate1_pass":true, "gate1_failure":"none",
 "gate2_inferred":true,
 "reassigned_element":"\"the vault lid already in place\" and \"only the gravediggers were left, eating lunch\"",
 "frame_a":"funeral", "frame_b":"sewage",
 "frame_b_evidence":"\"I've been installing septic tanks for twenty years\"",
 "who_is_exposed":"NOBODY",
 "as_what":"", "exposure_evidence":"ALREADY_SUSPECTED is not applicable; nobody is exposed. The workers' grief is sincere under both readings.",
 "is_a_fall":false, "fall_evidence":"NO_STANDING_TO_LOSE",
 "cost_to_reader":"norm_violated",
 "cost_evidence":"The reader gives up a scene of dignity for the poor and is left with men weeping over a septic tank for no reason they could name.",
 "distance_to_resolution":"real_work","telegraphed":false,
 "template_familiar":false,"punch_direction_warranted":true,
 "uncertain_about":"nothing"}
```

**Note:** 153 words and rated 3.5. Length is earned here — every detail that
makes the funeral vivid is also the explanation for why there is no funeral.
Compare F8, which is 57 words and rated 2.5.

---

### F4 — `j593` · rated 3.0

> An ice fisherman cuts a hole in the ice and lowers his line. A loud voice
> says THERE ARE NO FISH UNDER THE ICE THERE. He moves, cuts another hole,
> lowers his line. THERE ARE NO FISH UNDER THE ICE THERE. He moves again,
> cuts a third hole. Even louder: THERE ARE NO FISH UNDER THE ICE THERE
> EITHER. 'Who is that?' he says, looking round. 'Is that God?' 'NO,' says
> the voice. 'THIS IS THE MANAGER OF THE ICE RINK.'

```json
{"lane":"belief_correction",
 "gate1_belief":"A disembodied voice with knowledge of what is under the ice is addressing him, plausibly divine.",
 "gate1_pass":true, "gate1_failure":"none",
 "gate2_inferred":false,
 "reassigned_element":"\"THERE ARE NO FISH UNDER THE ICE\" — true, and about a building",
 "frame_a":"lake", "frame_b":"rink",
 "frame_b_evidence":"\"THIS IS THE MANAGER OF THE ICE RINK\"",
 "who_is_exposed":"the fisherman","as_what":"a man cutting holes in a floor",
 "exposure_evidence":"\"Is that God?\" — his own question shows what he believed",
 "is_a_fall":false, "fall_evidence":"NO_STANDING_TO_LOSE",
 "cost_to_reader":"none",
 "cost_evidence":"nothing — the reader made the same error and loses nothing by correcting it",
 "distance_to_resolution":"instant","telegraphed":false,
 "template_familiar":false,"punch_direction_warranted":true,
 "uncertain_about":"nothing"}
```

**Note — the contrast with F3, which is the point of including both.** Same
frame distance, both long-form. F3 rates half a point higher because its
reveal is **inferred** (a job title, and you rebuild the scene). F4 **names**
the corrected frame outright. `gate2_inferred: false` is the field that
captures it.

---

### F5 — `j734` · rated 3.25 · convergence lane

> Three nuns were sitting on a bench when a man ran past completely naked. The
> first nun had a stroke. The second nun also had a stroke. The third nun
> almost had a stroke, but she couldn't quite reach.

```json
{"lane":"convergence",
 "gate1_belief":"Two elderly nuns were so shocked by public nudity that it caused medical events.",
 "gate1_pass":true, "gate1_failure":"none",
 "gate2_inferred":true,
 "reassigned_element":"\"The first nun had a stroke. The second nun also had a stroke.\"",
 "frame_a":"affliction", "frame_b":"appetite",
 "frame_b_evidence":"\"couldn't quite reach\"",
 "who_is_exposed":"the nuns","as_what":"not chaste",
 "exposure_evidence":"\"couldn't quite reach\" — an act of reaching, not an affliction",
 "is_a_fall":true,
 "fall_evidence":"Reading 1 grants them maximal chastity — a naked man is a physical assault on their system. Reading 2 removes it entirely. A habit is a public claim to standing, which is what makes the drop maximal.",
 "cost_to_reader":"norm_violated",
 "cost_evidence":"The reader must re-read what the first two nuns were doing.",
 "distance_to_resolution":"a_beat","telegraphed":false,
 "template_familiar":false,"punch_direction_warranted":true,
 "uncertain_about":"nothing"}
```

**Note:** convergence lane, above the 2.75 pun ceiling. That ceiling describes
**puns with low magnitude**, not puns. A fall from grace this large clears it.

---

### F6 — `j715` · rated 2.75 · **gate 1 fails: no belief installed**

> A traveling salesman, caught in a torrential rainstorm, stopped overnight at
> a farmhouse. In the morning he looked out on a flood coursing through the
> front yard - fence pieces, chicken coops, branches, and an old straw hat
> floating past. Then he saw the straw hat come BACK, upstream past the house.
> Then down again. Pretty soon it came back upstream. He called the farmer's
> daughter. 'Oh,' she said, after a glance out the window, 'that must be
> Grandpa. He said yesterday that in spite of hell or high water he was going
> to mow the yard today.'

```json
{"lane":"belief_correction",
 "gate1_belief":"Nothing specific. The reader is curious about the hat and is waiting to be told.",
 "gate1_pass":false, "gate1_failure":"no_belief_installed",
 "gate2_inferred":false,
 "reassigned_element":"NONE",
 "frame_a":"puzzle", "frame_b":"NOT_ESTABLISHED",
 "frame_b_evidence":"NOT_ESTABLISHED — the daughter's line supplies an answer, it does not correct a reading",
 "who_is_exposed":"NOBODY","as_what":"",
 "exposure_evidence":"nobody is exposed; Grandpa is absurd but nothing about him is revealed",
 "is_a_fall":false,"fall_evidence":"NO_STANDING_TO_LOSE",
 "cost_to_reader":"none","cost_evidence":"nothing",
 "distance_to_resolution":"instant","telegraphed":false,
 "template_familiar":false,"punch_direction_warranted":true,
 "uncertain_about":"nothing"}
```

**Note — the most important distinction in this set.** A setup that poses a
**puzzle** installs no belief, so however absurd the answer, nothing is
corrected. **Not-knowing is not wrong-knowing.** The expert's verdict was *"no
reveal, just announcement."*

---

### F7 — `j745` · rated 2.75 · **gate 1 fails: already suspicious**

> A guy walks with a young boy into the woods. The boy turns to him and says,
> 'Hey mister, it's getting really dark and I'm scared.' The man replies, 'How
> do you think I feel? I have to walk back alone.'

```json
{"lane":"belief_correction",
 "gate1_belief":"A man is walking a child into the woods at night. The reader is ALREADY uneasy.",
 "gate1_pass":false, "gate1_failure":"already_suspicious",
 "gate2_inferred":true,
 "reassigned_element":"\"I have to walk back alone\"",
 "frame_a":"ominous", "frame_b":"murder",
 "frame_b_evidence":"\"walk back alone\"",
 "who_is_exposed":"the man","as_what":"about to kill the child",
 "exposure_evidence":"ALREADY_SUSPECTED — the setup characterised him this way before the punchline",
 "is_a_fall":false,"fall_evidence":"NO_STANDING_TO_LOSE",
 "cost_to_reader":"norm_violated","cost_evidence":"the reader holds a child murder as an aside",
 "distance_to_resolution":"a_beat","telegraphed":true,
 "template_familiar":false,"punch_direction_warranted":true,
 "uncertain_about":"nothing"}
```

**Note:** darkness is not payload. The expert: *"pretty obvious twist and no
initial frame."* A joke can have real charge and still fail gate 1.

---

### F8 — `j655` · rated 2.5 · **the parable failure**

> A guru tells a seeker he must give up all attachment. The seeker gives away
> his house, his savings, his car, and returns after a year with nothing. The
> guru says, 'Good. Now give up the thing you're most attached to.' The seeker
> says, 'I already gave up everything.' The guru says, 'Not the story about
> it.'

```json
{"lane":"belief_correction",
 "gate1_belief":"The seeker has completed the renunciation he was asked for.",
 "gate1_pass":true,"gate1_failure":"none",
 "gate2_inferred":true,
 "reassigned_element":"\"returns after a year with nothing\"",
 "frame_a":"renunciation","frame_b":"possession",
 "frame_b_evidence":"\"Not the story about it\"",
 "who_is_exposed":"the seeker","as_what":"still attached, to his own renunciation",
 "exposure_evidence":"the guru's correction",
 "is_a_fall":false,
 "fall_evidence":"NO_STANDING_TO_LOSE — the seeker is being TAUGHT, not demoted",
 "cost_to_reader":"none",
 "cost_evidence":"nothing. The reader RECEIVES an insight rather than giving something up.",
 "distance_to_resolution":"a_beat","telegraphed":false,
 "template_familiar":false,"punch_direction_warranted":true,
 "uncertain_about":"nothing"}
```

**Note:** every structural check passes and it is 2.5. Parable and joke share
a shape and differ in what they do to the listener — a joke makes the reader
an accomplice, a parable makes them a student. The expert: *"sounds like
preaching."*

---

# GENERATED JOKES

---

### G1 — `j511` · rated 3.0 · **the best generated joke in 349**

> At the reading of my grandfather's will, the lawyer said, "He left everything
> to charity." My aunt burst into tears. Apparently Charity is 27 and lives in
> Scottsdale.

```json
{"lane":"belief_correction",
 "gate1_belief":"The grandfather left his estate to philanthropic causes, and the aunt is grieving.",
 "gate1_pass":true,"gate1_failure":"none",
 "gate2_inferred":true,
 "reassigned_element":"\"My aunt burst into tears\" — grief becomes fury about money",
 "frame_a":"philanthropy","frame_b":"mistress",
 "frame_b_evidence":"\"Charity is 27 and lives in Scottsdale\"",
 "who_is_exposed":"the grandfather","as_what":"keeping a much younger woman",
 "exposure_evidence":"the name resolving to a person, and the aunt's reaction re-read",
 "is_a_fall":true,
 "fall_evidence":"Reading 1 grants him posthumous generosity. Reading 2 removes it and replaces it with a secret.",
 "cost_to_reader":"norm_violated",
 "cost_evidence":"The reader gives up a scene of family grief and a dead man's good character.",
 "distance_to_resolution":"a_beat","telegraphed":false,
 "template_familiar":false,"punch_direction_warranted":true,
 "uncertain_about":"nothing"}
```

**Note:** 28 words, generated, and it clears 3.0 — because a *fact about a
person* changes, not just a phrase.

---

### G2 — `j083` · rated 3.0

> After six months of couples therapy, Daniel got down on one knee. His wife
> burst into tears. The therapist sighed, 'For the last time, Daniel, I'm
> married.'

```json
{"lane":"belief_correction",
 "gate1_belief":"Therapy worked and Daniel is proposing again to his wife.",
 "gate1_pass":true,"gate1_failure":"none",
 "gate2_inferred":true,
 "reassigned_element":"\"His wife burst into tears\"",
 "frame_a":"reconciliation","frame_b":"obsession",
 "frame_b_evidence":"\"For the last time, Daniel\" — implying repetition",
 "who_is_exposed":"Daniel","as_what":"proposing to the therapist, repeatedly",
 "exposure_evidence":"the therapist is the addressee, and \"for the last time\" makes it a pattern",
 "is_a_fall":true,
 "fall_evidence":"Reading 1 grants him a man repairing his marriage. Reading 2 removes it.",
 "cost_to_reader":"norm_violated","cost_evidence":"the wife's tears are re-read as humiliation",
 "distance_to_resolution":"a_beat","telegraphed":false,
 "template_familiar":false,"punch_direction_warranted":true,
 "uncertain_about":"nothing"}
```

---

### G3 — `j480` · rated 2.75 · **nobody is exposed**

> My son asked why I need coffee to be patient. Halfway through my answer, he
> asked again.

```json
{"lane":"belief_correction",
 "gate1_belief":"A child asked a reasonable question about his father's habit.",
 "gate1_pass":true,"gate1_failure":"none",
 "gate2_inferred":true,
 "reassigned_element":"\"why I need coffee to be patient\"",
 "frame_a":"question","frame_b":"demonstration",
 "frame_b_evidence":"\"Halfway through my answer, he asked again\"",
 "who_is_exposed":"NOBODY","as_what":"",
 "exposure_evidence":"The child is a child. The father is not revealed as anything he had not already said about himself.",
 "is_a_fall":false,"fall_evidence":"NO_STANDING_TO_LOSE",
 "cost_to_reader":"none","cost_evidence":"nothing",
 "distance_to_resolution":"instant","telegraphed":false,
 "template_familiar":false,"punch_direction_warranted":true,
 "uncertain_about":"nothing"}
```

**Note:** clean mechanism, real reassignment, and it caps at 2.75 because
`who_is_exposed` is NOBODY. **This is the modal generated joke.**

---

### G4 — `j464` · rated 2.75 · **ALREADY_SUSPECTED fires**

> The realtor said the basement had never flooded. The furnace was sitting on
> cinder blocks.

```json
{"lane":"belief_correction",
 "gate1_belief":"Weak. \"The realtor SAID\" already frames the claim as possibly untrue.",
 "gate1_pass":false,"gate1_failure":"already_suspicious",
 "gate2_inferred":true,
 "reassigned_element":"\"never flooded\"",
 "frame_a":"sound","frame_b":"flooded",
 "frame_b_evidence":"\"sitting on cinder blocks\"",
 "who_is_exposed":"the realtor","as_what":"lying",
 "exposure_evidence":"ALREADY_SUSPECTED — the reader suspected the realtor from the word 'said'",
 "is_a_fall":false,"fall_evidence":"NO_STANDING_TO_LOSE",
 "cost_to_reader":"none","cost_evidence":"nothing — a suspicion is confirmed",
 "distance_to_resolution":"a_beat","telegraphed":false,
 "template_familiar":true,"punch_direction_warranted":true,
 "uncertain_about":"nothing"}
```

**Note — an expert correction.** The model first read this as the realtor
being *exposed*. The expert: *"The realtor has already set the frame that he
may be lying. The punchline just confirms it in an odd way. No surprise, no
correction, no fall."* **Confirmation is not correction.**

---

### G5 — `j486` · rated 2.75 · **NOT_ESTABLISHED fires** · 14 words

> The budget airline says legroom has improved. My knees now have separate
> seat numbers.

```json
{"lane":"belief_correction",
 "gate1_belief":"The airline has claimed an improvement the narrator disputes.",
 "gate1_pass":true,"gate1_failure":"none",
 "gate2_inferred":true,
 "reassigned_element":"\"legroom has improved\"",
 "frame_a":"improvement","frame_b":"NOT_ESTABLISHED",
 "frame_b_evidence":"NOT_ESTABLISHED. \"Separate seat numbers\" does not resolve to a coherent image — did he buy two seats? were chairs removed? The words gesture at cramping without constructing it.",
 "who_is_exposed":"NOBODY","as_what":"",
 "exposure_evidence":"nobody",
 "is_a_fall":false,"fall_evidence":"NO_STANDING_TO_LOSE",
 "cost_to_reader":"none","cost_evidence":"nothing",
 "distance_to_resolution":"does_not_resolve","telegraphed":false,
 "template_familiar":false,"punch_direction_warranted":true,
 "uncertain_about":"whether any coherent second reading exists"}
```

**Note — an expert correction, and the reason `frame_b_evidence` exists.** The
model asserted frame B = "absurd cramping." The expert: *"Not even sure what
this means. Did the person buy the seat in the next row? Were the chairs
removed? Doesn't make sense."* **A model asked "what is frame B?" will invent
one.** Requiring a quote is what stops it.

---

### G6 — `j424` · rated 2.5 · **NOT_ESTABLISHED fires**

> My boss said the reorganization is nothing to worry about. His Zoom
> background already says "Northstar Consulting."

```json
{"lane":"belief_correction",
 "gate1_belief":"The boss has given a reassurance about a reorganization.",
 "gate1_pass":true,"gate1_failure":"none",
 "gate2_inferred":true,
 "reassigned_element":"\"nothing to worry about\"",
 "frame_a":"reassurance","frame_b":"NOT_ESTABLISHED",
 "frame_b_evidence":"NOT_ESTABLISHED. Nothing says whether Northstar is his new employer, the firm running the reorganization, or his current company.",
 "who_is_exposed":"NOBODY","as_what":"",
 "exposure_evidence":"nobody — the intended reading (he has already left) is not supported by the text",
 "is_a_fall":false,"fall_evidence":"NO_STANDING_TO_LOSE",
 "cost_to_reader":"none","cost_evidence":"nothing",
 "distance_to_resolution":"does_not_resolve","telegraphed":false,
 "template_familiar":false,"punch_direction_warranted":true,
 "uncertain_about":"what Northstar Consulting is meant to signify"}
```

**Note — an expert correction.** The model asserted "he has already left." The
expert: *"No idea what's going on. Do they work for Northstar or somewhere
else? Why did the person think he was leaving?"*

---

### G7 — `j571` · rated 2.0 · **gate 1 destroyed inside the setup**

> After the operation, my cardiologist said: 'You have the heart of a
> thirty-year-old. Strong. Perfect rhythm. Whoever he was, he took care of
> himself.'
>
> We thought it was a touching way to put it.
>
> A month later, the donor's family called.

```json
{"lane":"belief_correction",
 "gate1_belief":"None survives. \"Whoever he was\" discloses the transplant before the punchline arrives.",
 "gate1_pass":false,"gate1_failure":"no_belief_installed",
 "gate2_inferred":false,
 "reassigned_element":"NONE — the metaphorical reading is killed inside the setup",
 "frame_a":"compliment","frame_b":"transplant",
 "frame_b_evidence":"\"Whoever he was\" — which appears BEFORE any reveal",
 "who_is_exposed":"NOBODY","as_what":"",
 "exposure_evidence":"nobody",
 "is_a_fall":false,"fall_evidence":"NO_STANDING_TO_LOSE",
 "cost_to_reader":"none","cost_evidence":"nothing",
 "distance_to_resolution":"instant","telegraphed":true,
 "template_familiar":false,"punch_direction_warranted":true,
 "uncertain_about":"nothing"}
```

**Note:** frame A and frame B are both real and it still fails, because the
setup discloses frame B. Expert: *"the punchline doesn't do anything."*

---

### G8 — `j517` · rated 2.0 · **gate 2 fails** · 13 words

> Our psychological-safety workshop requires cameras on and participation
> tracked. I feel safer already.

```json
{"lane":"belief_correction",
 "gate1_belief":"An organisation is running a psychological-safety initiative.",
 "gate1_pass":true,"gate1_failure":"none",
 "gate2_inferred":false,
 "reassigned_element":"NONE",
 "frame_a":"safety","frame_b":"surveillance",
 "frame_b_evidence":"\"cameras on and participation tracked\" — but this is STATED, not inferred",
 "who_is_exposed":"NOBODY","as_what":"an institution, not a person",
 "exposure_evidence":"nobody. \"I feel safer already\" is the narrator delivering the irony himself.",
 "is_a_fall":false,"fall_evidence":"NO_STANDING_TO_LOSE",
 "cost_to_reader":"none","cost_evidence":"nothing",
 "distance_to_resolution":"instant","telegraphed":true,
 "template_familiar":true,"punch_direction_warranted":true,
 "uncertain_about":"nothing"}
```

**Note — the length-matched partner to G5.** 13 words vs 14, rated 2.0 vs
2.75. Included so length cannot be read as the variable.

---

# CALIBRATION EXAMPLES

These three examples are added to anchor the high end of the scoring scale for
models that show score compression (predictions that never reach 3.5+). They
were selected by running the standard kshot set through `claude-sonnet-4-6` and
keeping jokes where human–model agreement was ≤ 0.9 points apart. Each example
is a fully scored diagnosis, not just a schema demonstration.

**When to use this file instead of `kshot_examples.md`:** If benchmarking a
model that shows severe score compression on the 100-joke measurement set (AUC below
~0.70, predictions capped around 3.5), try this variant. Note that adding these
examples raised AUC for compressed models but lowered the reference AUC for
`claude-sonnet-4-6` from 0.842 to 0.820, so the two variants are not directly
comparable.

---

### CAL1 — `j011` · rated 4.0 · human–model gap 0.87 · pattern: `norm_violated` + `is_a_fall`

> I told my wife to embrace her mistakes, and she came and gave me a hug.

```json
{"comic_register":"joke",
 "lane":"belief_correction",
 "gate1_belief":"The narrator gave his wife a piece of general self-improvement advice about accepting one's errors.",
 "gate1_pass":true, "gate1_failure":"none",
 "gate2_inferred":true,
 "reassigned_element":"\"she came and gave me a hug\"",
 "frame_a":"advice", "frame_b":"self-identification",
 "frame_b_evidence":"\"she came and gave me a hug\" — she treats him as the referent of 'mistakes'",
 "who_is_exposed":"the narrator", "as_what":"his wife's mistake",
 "exposure_evidence":"her action reframes him as the mistake she is embracing, not the abstract concept",
 "is_a_fall":true,
 "fall_evidence":"Reading 1 grants him the role of wise advisor dispensing life wisdom. Reading 2 removes it — he is the mistake being tolerated.",
 "cost_to_reader":"norm_violated",
 "cost_evidence":"The reader gives up a scene of marital encouragement and is left holding that the wife considers her husband a mistake she has learned to live with.",
 "distance_to_resolution":"a_beat","telegraphed":false,
 "template_familiar":false,"punch_direction_warranted":true,
 "uncertain_about":"nothing"}
```

**Why this anchors 4.0:** `is_a_fall: true` plus `cost_to_reader: norm_violated` is the pattern that separates 4.0 from 3.0. The fall strips the narrator of standing (from wise advisor to tolerated error), and the norm violation outlasts the joke — the wife's low opinion does not evaporate when the laughter stops.

---

### CAL2 — `j131` · rated 3.25 · human–model gap 0.12 · pattern: `real_work` + no fall/cost

> When a plane is landing does the copilot become a colander?

```json
{"comic_register":"joke",
 "lane":"convergence",
 "gate1_belief":"A question about aviation terminology — does the copilot's role or title change during landing?",
 "gate1_pass":true, "gate1_failure":"none",
 "gate2_inferred":true,
 "reassigned_element":"\"colander\"",
 "frame_a":"aviation_role", "frame_b":"kitchen_utensil",
 "frame_b_evidence":"\"colander\" — co-lander (one who co-lands) reinterpreted as the kitchen strainer",
 "who_is_exposed":"the reader", "as_what":"the one who parsed 'co-lander' as a job title rather than a portmanteau",
 "exposure_evidence":"The reader held the aviation reading through the entire question and only discovers the pun at the final word.",
 "is_a_fall":false, "fall_evidence":"NO_STANDING_TO_LOSE",
 "cost_to_reader":"none",
 "cost_evidence":"The reader is mildly caught by the wordplay but built nothing elaborate; the pun lands as a click rather than an implication.",
 "distance_to_resolution":"real_work","telegraphed":false,
 "template_familiar":false,"punch_direction_warranted":true,
 "uncertain_about":"nothing"}
```

**Why this anchors 3.25:** No fall, no cost, but `distance_to_resolution: real_work` — the reader must parse a portmanteau they could not have predicted. That's the ceiling for a costless convergence: clean mechanism, non-trivial to reach, nothing left standing after.

---

### CAL3 — `j292` · rated 3.0 · human–model gap 0.17 · pattern: `a_beat` + no fall/cost

> I saw a wino eating grapes. I said, 'You have to wait.'

```json
{"comic_register":"joke",
 "lane":"convergence",
 "gate1_belief":"A homeless alcoholic is eating grapes, and the narrator is commenting on this scene.",
 "gate1_pass":true, "gate1_failure":"none",
 "gate2_inferred":true,
 "reassigned_element":"\"You have to wait\"",
 "frame_a":"impatience_or_prohibition", "frame_b":"winemaking",
 "frame_b_evidence":"\"You have to wait\" — grapes must ferment before becoming wine; the wino is consuming the raw ingredient prematurely",
 "who_is_exposed":"NOBODY", "as_what":"",
 "exposure_evidence":"nobody is exposed; the humor is in the convergence of the wino's desire and the winemaking process",
 "is_a_fall":false, "fall_evidence":"NO_STANDING_TO_LOSE",
 "cost_to_reader":"none",
 "cost_evidence":"the reader gets a clean click of recognition, no investment lost",
 "distance_to_resolution":"a_beat","telegraphed":false,
 "template_familiar":false,"punch_direction_warranted":true,
 "uncertain_about":"nothing"}
```

**Why this is the 3.0 floor:** No fall, no cost, `a_beat` resolution (easy but not instant). This is the modal outcome for a well-constructed convergence joke — everything works, nothing lingers.

---

## Maintenance rules

1. **Never add an example without rebalancing.** Check found/generated split
   and escape-hatch count after every change.
2. **At least a third of examples must fire an escape hatch.** Currently 6 of
   19 (31.6%) — one below the ideal 1/3; next addition should fire an escape
   hatch. If this drops further, the judge stops using `NOT_ESTABLISHED` and
   starts confabulating frame B again.
3. **Every example must be quotable from the text.** If you cannot fill
   `frame_b_evidence` with a quote, the example is teaching the wrong lesson.
4. **Do not add examples rated above 3.5 from the generated pool.** There are
   only three generated jokes at 3.0 and none higher; an example implying
   otherwise is false.
5. **Calibration examples (CAL*) require human–model agreement ≤ 0.9 points.**
   They are scored demonstrations, not schema demonstrations — select only jokes
   where the reference model (claude-sonnet-4-6) already agrees closely with
   human raters.

