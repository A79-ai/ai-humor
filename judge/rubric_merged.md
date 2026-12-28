# Joke rubric — merged edition

**Read this first if you have no prior context.** This document is
self-contained. Every rule in it was derived from a hand-rated corpus, and
every rule carries a worked example from that corpus so you can see what it
means rather than guessing.

---

## What this is and where it came from

A corpus of **855 jokes** was assembled and rated 1–5 by one expert rater over
several months.

```
506 found jokes (499 rated)   human-authored, collected from the world.  mean 2.96
349 generated jokes (all rated) machine-written across 12 rounds.        mean 2.28
```

Two facts about that corpus shape everything below.

**First: the generated jokes are the most valuable part of the corpus, and not
for the reason you would expect.** Twelve rounds of machine generation
produced **three** jokes above 2.75 out of 349. But most of the failures are
not broken — they pass every structural check and are simply not funny. No
collection of *good* jokes can teach you to spot those, because jokes that
fail this way never get told, written down or collected. This rubric is the
only one that has seen several hundred of them.

**Second: the ratings are ordinal, not interval.** See "How to score" below —
this matters more than it sounds.

---

## Core theory

A joke installs a belief in the reader and then corrects it.

That is the whole mechanism. Everything else in this document is a way of
checking whether it actually happened, because a very large number of things
look exactly like it and are not it.

Three states to keep distinct, because confusing them is the most common
error:

| reader state at the end of the setup | can a punchline correct it? |
|---|---|
| **confident and wrong** | **yes — this is a joke** |
| curious, waiting to be told | no — nothing to correct |
| already suspicious | no — the ending only confirms |

> *A traveling salesman, caught in a torrential rainstorm, stopped overnight at
> a farmhouse. In the morning he looked out on a flood coursing through the
> front yard - fence pieces, chicken coops, branches, and an old straw hat
> floating past. Then he saw the straw hat come BACK, upstream past the house.
> Then down again. Pretty soon it came back upstream. He called the farmer's
> daughter. 'Oh,' she said, after a glance out the window, 'that must be
> Grandpa. He said yesterday that in spite of hell or high water he was going
> to mow the yard today.'* — **2.75**

The rater's verdict: *"No reveal, just announcement."* The hat is a **puzzle**.
The reader holds no belief, so the absurd answer corrects nothing. Compare a
joke where the reader is confidently wrong and finds out.

---

## How to score — ordinal, not interval

**Produce a number, but treat it as a partial ranking.**

- **Ties are meaningful and should be common.** Most jokes sit between 2.5 and
  3.25. If your ratings are spread evenly across 1–5 you are inventing
  precision.
- **Differences under 0.5 are noise.** Two jokes at 2.75 and 3.0 are not
  reliably distinguishable, and the rater himself treats that gap as
  indistinct. Do not build conclusions on quarter-point differences.
- **Differences of 0.75 or more are real.**
- **The bands mean something; the decimals do not.**

```
1.5      broken. A gate failed.
2.0-2.25 structurally present, something specific is wrong
2.5-2.75 clean and small. Nothing is at stake. THIS IS THE MODAL JOKE.
3.0-3.25 clean, and something is actually revealed about someone
3.5-4.0  the correction costs the reader something
5.0      the reader supplied the wrong reading themselves and is implicated
```

For reference, the corpus distribution of **found** jokes:

```
<=2.25   42     |  3.0     128
2.5      72     |  3.25     86
2.75     87     |  3.5      58
                |  4.0+     24
```

86% fall between 2.5 and 3.5. **A rating outside that band is a strong claim
and needs a reason.**

---

## PART 1 — THE TWO GATES

Binary. Fail either and the joke caps at **1.5**. Check these before anything
else and do not proceed if one fails.

### GATE 1 — Is there ONE dominant, innocent, confident reading?

Write out, in a full sentence, what the reader believes at the end of the
setup. If you cannot write it, the gate fails.

The belief must be:

- **confident** — statable as a fact, not an impression
- **specific** — a definite claim, not a vague positive glow
- **innocent** — no unease, no sense that something is being withheld

**Four ways this fails, all observed repeatedly:**

**(a) No belief installed — the setup poses a puzzle.**
See the straw-hat joke above.

**(b) Already suspicious.**
> *A guy walks with a young boy into the woods. The boy turns to him and says,
> 'Hey mister, it's getting really dark and I'm scared.' The man replies, 'How
> do you think I feel? I have to walk back alone.'* — **2.75**

Rater: *"Pretty obvious twist and no initial frame."* A man taking a boy into
the woods is ominous from the first clause. The reader arrives already holding
the correct reading, so the reveal confirms rather than corrects.

**(c) Too many readings, none dominant.**
> *At the fertility clinic the doctor asked if we'd “tried everything.” My wife
> looked at me and said, “Do we have to list names?”* — **2.0**

"Tried everything" at a fertility clinic admits treatments, other partners, or
affairs. Nothing selects between them.

**(d) The correction relies on an assumption the text never planted.**
> *'Once, my father came home and found me in front of a roaring fire. That
> made my father very mad, as we didn't have a fireplace.' - Victor Borge* — **3.0**

Rater: *"To begin with, I didn't assume fireplace."* The intended correction
requires the reader to have supplied a hearth. If they did not, the line
simply reports arson.

### GATE 2 — Is the resolution INFERRED, not narrated?

The text must not state the corrected model. The reader has to do it.

> *A bagpiper is asked to play at a graveside service for an elderly homeless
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
> twenty years.'* — **3.5**

Never says "this was not a funeral." A job title does it, and you rebuild the
whole scene yourself.

> *An ice fisherman cuts a hole in the ice and lowers his line. A loud voice
> says THERE ARE NO FISH UNDER THE ICE THERE. He moves, cuts another hole,
> lowers his line. THERE ARE NO FISH UNDER THE ICE THERE. He moves again,
> cuts a third hole. Even louder: THERE ARE NO FISH UNDER THE ICE THERE
> EITHER. 'Who is that?' he says, looking round. 'Is that God?' 'NO,' says
> the voice. 'THIS IS THE MANAGER OF THE ICE RINK.'* — **3.0**

Same frame distance, half a point lower. The reveal **names** the corrected
frame instead of forcing it. At equal frame distance, **inferred beats stated
by roughly half a point.**

---

## PART 2 — QUALITY CHECKS

Each failure costs. These move a joke within a band, they do not usually kill
it.

**1. Shared evidence.** The same words must support both readings. Not a clue
pointing at a reveal — the *same evidence*, read two ways.

**2. Reinterpreted, not discarded.** After the punchline the setup should mean
something new, not become irrelevant.

**3. Distributed support.** Two or more pre-reveal details should change
meaning, not one.

> *A guy tells his buddy he is dating an unusual Turkish woman - her mother was
> Tunisian, father Canadian, one grandparent Albanian, half-brother Danish.
> Buddy says break up with her, too many red flags. But she does have some
> Swiss lineage, which is a big plus.* — **4.0**

Four independent details, each checkable, all reassigning at once.

**4. Diagnostic, not merely compatible.** The clue must SELECT the second
reading, not merely be consistent with it.

> *During the first dance the groom spun wildly, slapped his chest, and tore
> off his jacket while the bride screamed. The guests cheered. His boutonniere
> was still buzzing.* — **1.5**

A buzzing boutonniere is an orphan clue: nothing earlier supports it, and it
is imported solely to explain the ending.

**5. The setup does its own job.** Strip the reveal. Does the scene read as
something a person would recount for its own reasons? If the setup exists only
to make the punchline possible, it shows.

**6. Natural scene.** Would anyone actually do this? A scene that requires a
character to behave in a way no one behaves cannot be inhabited.

**7. Dual coherence — EVERY person on stage.** The corrected reading must
explain why **each** character acts as they do, not just the narrator.

> *The school wanted my parents in on Friday to "celebrate his progress." The
> principal brought cake. The vice principal brought the incident report.*

Under the corrected reading — a disciplinary meeting — **nobody had a reason
to bring cake**. One character's behaviour is unexplained and the joke dies.

Use an action-level check, not a person-level one. A character can have a
perfectly good overall motive and still perform one unmotivated act:

| actor | action | immediate goal | why now | where did any object come from | natural under frame B? |
|---|---|---|---|---|---|

**8. No marked pivots.** "But then…", "Little did he know…" — signposting the
turn costs.

**9. Punch direction.** Is the target warranted, and do they have less power
than the teller?

> *So the wife and I were in town shopping, and as we came out of a store
> three girls in their late teens walked by. One, a tall blonde, had really
> fantastic long tanned legs. I gently nudged my wife and said, 'I bet you
> wish you still had legs like that.' She got really upset with me. In fact I
> could still hear her sobbing as I wheeled her up the ramp into the next
> store.* — **3.0**

The mechanism is exact and the reassignment is clean. It loses half a point
because the laugh is at the expense of a disabled person who did nothing. This
check gets skipped the moment a mechanism reads as clean. Run it anyway.

**10. Economy.** Every element should be load-bearing. But see Part 7 —
padding and *pattern-establishing material* are not the same thing, and
cutting the second is the most common bad edit.

---

## PART 3 — MAGNITUDE

Scored 0–3 each, once the gates pass. Magnitude scales validity; it does not
substitute for it.

- **Valence flip** — how far, and in what direction, the reading moves
- **Stakes** — real consequence vs inconvenience
- **Agent change** — does the acting party turn out to be someone else
- **Domain distance** — how far apart the two frames are

**Validity and magnitude are multiplicative.** Enormous frame distance does
not rescue a joke that never installed a belief.

---

## PART 3.5 — THE COST GATE

**This is the part that separates 2.5 from 3.5, and it is the only part of
this document derived from failures rather than successes.**

Every check above asks whether the reader's **reading** changed. None asks
whether the change was **worth anything to them**.

Worked example of why that matters — this joke passes literally every check
above and is rated 2.0:

> *Her teenage daughter had been meeting someone in secret — slipping out on
> Sunday mornings, going to the same place each week, deflecting questions.
> She'd been going to church.*

Gate 1 passes (secret boyfriend, confidently held). Gate 2 passes. Shared
evidence, distributed support, diagnostic clue, natural scene, dual coherence,
genuine frame replacement (romance → religion). **Everything passes. It is not
a joke.**

### The gate

> **Does the correction COST the reader anything?**

Three ways to pay:

**1. The reader is implicated.** They supplied the wrong reading themselves,
and it was not flattering.

> *An 85-year-old man is asked for a sperm sample. He returns the jar empty
> the next day — he, his wife, and their neighbor Arleen all tried and failed.
> 'You asked your neighbor?!' 'Yep, none of us could get the jar open.'* — **5.0**

Nothing on the page is explicit. You built the scene, and the reveal leaves
you holding that you built it.

**2. A norm, dignity or proportion is violated.**

> *My wife got so mad at me for a little flirting with her sister that she has
> been giving me the cold shoulder for the last 2 days. Rest of her sister is
> still in the freezer.* — **4.0**

The correction does not resolve the situation. It leaves you holding a
dismemberment that the narrator considers a footnote.

**3. Something true is exposed** — a claim about the world that survives the
joke.

### What zero cost looks like

The correction **cancels an alarm** and nothing follows:

| | correction | cost |
|---|---|---|
| secret boyfriend → church | you were wrong about a teenager | none |
| suspicious partner → intelligence work | he has a clearance | none |
| stalker ex → debt collector | it was a collections agency | none |

Each is a genuine two-frame replacement. Each produces **relief** rather than
a click.

### Cost is NOT darkness

A generation round that maximised death, taboo and shame produced thirteen
jokes averaging **1.71**, which the rater described as *"sad stories."*
Grimness is not cost. The sperm-jar joke costs the reader a great deal and
contains nothing worse than a jar.

### Cost is NOT magnitude

Magnitude measures the distance between frames. Cost measures what the reader
gives up when the first frame is taken away. Romance → religion is a real
distance and costs nothing.

### The parable failure

A specific and easily-missed way to score zero. The joke is structurally
sound, the frame genuinely replaces, and **nobody is exposed — someone is
taught.**

> *A guru tells a seeker he must give up all attachment. The seeker gives away
> his house, his savings, his car, and returns after a year with nothing. The
> guru says, 'Good. Now give up the thing you're most attached to.' The seeker
> says, 'I already gave up everything.' The guru says, 'Not the story about
> it.'* — **2.5**

Rater: *"Sounds like preaching."* **Parable and joke share a shape and differ
in what they do to the listener.** A joke makes the reader an accomplice; a
parable makes them a student. If the reader RECEIVES something rather than
GIVING SOMETHING UP, cost is zero however elegant the structure.

Folklore and oral-tradition sources are full of this shape.

---

## PART 4 — LANES

| lane | what it is | ceiling |
|---|---|---|
| **belief correction** | a scene installs a belief, an event corrects it | 5.0 |
| **convergence** | two readings of the same words | see below |
| **conceit** | a sustained absurd premise | not scored here |
| **callback** | later material recontextualises earlier | ~2.75 |

### The convergence ceiling is NOT 2.75

It was written that way and it is wrong. **21 of 94 convergence-lane jokes in
the corpus exceed it.** The ceiling describes **puns with low magnitude**, not
puns.

> *What do you call a fake noodle? An impasta.* — **2.5.** Exact, economical,
> nobody in it.

> *Three nuns were sitting on a bench when a man ran past completely naked.
> The first nun had a stroke. The second nun also had a stroke. The third nun
> almost had a stroke, but she couldn't quite reach.* — **3.25.** Also a pun.

The difference is not structural. See Part 5.

---

## PART 5 — THREE PROMOTED FINDINGS

Each has three or more corpus instances. These are the most predictive things
in the document.

### 5.1 FALL FROM GRACE — six instances, mean 3.42

**The strongest predictor of a joke clearing 3.25.**

Three requirements, and the third is the one that gets missed:

1. the figurative reading is **a position the character holds**
2. the literal reading **costs them it**
3. **direction matters — only downward**

The rater's formulation:

> *"Not just character reversal, but a fall from grace. Extreme introvert to
> extrovert will not be as funny as pious to promiscuous, or boastful to
> shameful."*

Introvert → extrovert is a large character change and costs nothing, because
neither pole outranks the other. Pious → promiscuous is a **fall**: the first
reading is a claim to standing and the second removes it.

**Evidence from the corpus's shape:** it is full of pious→carnal and
essentially empty of the reverse. Nobody tells a joke where a libertine turns
out to be devout, though the frame distance is identical. There is no fall in
it.

Worked instances:

> *Three nuns were sitting on a bench when a man ran past completely naked.
> The first nun had a stroke. The second nun also had a stroke. The third nun
> almost had a stroke, but she couldn't quite reach.* — **3.25.** Reading 1: a
> woman so chaste that the sight of a naked man is a physical assault on her
> system. Reading 2: a woman who wants it.

> *My girlfriend dumped me, so I stole her wheelchair. Guess who came crawling
> back?* — **3.5.** The idiom encodes that the returner has **lost power** and
> is contrite. Literally she is on the ground and angrier than when she left.

> *Two nuns are cycling around the backstreets of Rome. One says, 'You know,
> I've never come this way before.' The other replies, 'Must be the
> cobblestones.'* — **3.5.**

The axis need not be moral. It works on **intellect**:

> *Sherlock Holmes and Dr. Watson pitched their tent under the stars and went
> to sleep. In the middle of the night Holmes woke Watson and said, 'Watson,
> look up and tell me what you see.' Watson replied, 'I see millions and
> millions of stars.' 'And what do you deduce from that?' 'Well, if there are
> millions of stars, and a few have planets, it's quite likely there are
> planets like Earth out there. And if there are, there might be life, perhaps
> like our own. What do you see, Holmes?' 'Watson, I see that somebody stole
> our tent.'* — **3.5**

**This corrects a common misreading of the "sacred/authority" signal.** Jokes
involving priests and nuns do score above average (3.25 vs 2.93) — but not
because religion is funny. **A habit is a public claim to standing**, so it
gives the character the furthest available distance to fall. The instruction
is *find someone whose stated identity is a claim to standing, then make the
literal reading take it away* — **not** *set it in a church*.

### 5.2 DISTANCE TO CLICK IS A VALUE, NOT A COST

Three instances, **all under-predicted** before correction.

| joke | first guess | rater | rater's reason |
|---|---|---|---|
| *When is a door not a door? When it is a jar.* | 2.25 | **2.75** | *"it takes you a bit to get it, and funny"* |
| *Why did the scarecrow win an award? Because he was outstanding in his field!* | 2.50 | **2.75** | *"requires a little more work to understand it"* |
| *Two nuns cycling… "Must be the cobblestones."* | 3.25 | **3.50** | *"took me a second to work out"* |

Two things that are constantly conflated:

- **Distance to click** — work before it resolves. **POSITIVE.**
- **Telegraphing** — reader arrives before the text does. **NEGATIVE.**

A stock pun that still requires unpacking has short distance-to-*recognition*
but real distance-to-*resolution*. "Instant resolution" appears as a criticism
on several corpus entries where it is measuring the wrong thing.

### 5.3 TEMPLATE FAMILIARITY CAPS; INSTANCE FAMILIARITY DOES NOT

They run in opposite directions.

| | what the reader has | effect |
|---|---|---|
| **instance** | met this exact joke before | **does not cap** |
| **template** | met this SHAPE in other dressings | **caps** |

> *A guy in hell picks the room where people stand in excrement drinking
> coffee. Then: "Break's over. Back on your heads!"* — **3.0**

Rater: *"Variant of many similar jokes, predictable. Recruiting vs work,
internship vs full job. Very well worn."*

He may never have seen this exact wording. The **shape** is exhausted.

Meanwhile two heavily-circulated jokes the rater had definitely met before
still scored at their full value, because with an instance you **remember**
the ending and with a template you **predict** it. Only the second is a
defect.

**Practical consequence: circulation is the wrong proxy for staleness.**

---

## PART 6 — FAILURE TAXONOMY

Named failure modes, all drawn from things that passed the structural checks
and were not funny.

**No frame shift** — a character delivers a good line and nothing the reader
believed is corrected. **The single most common error.** Twelve tagged corpus
instances, mean 2.67.

> *Two Hollywood stars ran into each other at the door of their psychiatrist's office. 'Hello there,' said one. 'Are you coming or going?' 'If I knew that,' said the other, 'I wouldn't be here.'* — **2.75**

Clever. Nothing reassigns.

**The text hands over the answer and then delays.** Distinct from
telegraphing.

> *A duck walks into a pub and orders a pint and a ham sandwich. The bartender
> says, 'Hang on! You're a duck.' 'I see your eyes are working.' 'And you can
> talk!' 'I see your ears work too. Now can I have my beer?' They chat - the
> duck is a plasterer on the building site across the road. This goes on for
> two weeks. Then the circus comes to town, and the ringmaster leaves his
> card. Next day the bartender says, 'I can line you up with a job, great
> money.' 'Where?' 'The circus.' 'The circus?' 'That's right.' 'With the big
> TENT?' 'Yeah!' 'With animals in CAGES and performers in CARAVANS?' 'Of
> course.' 'And the tent has CANVAS sides and a big canvas roof?' 'That's
> right!' The duck shakes his head in amazement: 'What would they want with a
> plasterer?'* — **3.0**

Rater: *"No frame shift."* The setup states he is a plasterer in its second
paragraph. The escalating questions feel like buildup and are distance from a
fact the reader already holds.

**Payload is animus** — the joke expresses dislike rather than correcting a
belief.

> *Piers Morgan fell into the Thames and was drowning. I can't swim, but I saw
> a sign saying 'In an emergency contact the Emergency Services.' Took me an
> hour to find a shop that sold envelopes and stamps.* — **2.0**

The mechanism was explained to the rater in full and his verdict did not move:
*"Just someone bitter about Piers, but it's not a joke."*

Craft carries this a long way without fixing it:

> *A farmer is pulled over by a state trooper who lectures him and throws his
> weight around. As he writes the ticket he keeps swatting at flies. The
> farmer says, 'Having trouble with circle flies?' 'Never heard of them.'
> 'They're called that because they're always found circling the back end of a
> horse.' 'Hey - are you calling me a horse's ass?' 'Oh no, officer, I have
> far too much respect for law enforcement.' Pause. 'Hard to fool them flies,
> though.'* — **3.25**

Ingenious, unanswerable, and **the setup characterises the trooper as
insufferable before the punchline**, so the punchline can only confirm. Same
category as the Piers Morgan joke, 1.25 points better executed.

**Undetermined stance** — two readings of a character's motive, both
available, neither selected.

> *A city man passes a farm and sees the farmer holding a pig up so it can eat
> apples from the tree. 'What in the world are you doing?' 'Holdin' up mah
> pig so he can eat apples.' 'Why not shake the tree and let him eat off the
> ground? Wouldn't that save time?' The farmer says: 'What's time to a pig?'*
> — **2.75**

Rater: *"Farmer is being a smart alec or oblivious, not sure but not that
funny."*

**The character is being wry** — the wit belongs to someone on stage rather
than to the reader. A person being dry is not a reveal.

**Funny line, no reveal** — enjoyable prose with no mechanism. Not a failed
joke; a different artifact that happens to occupy the same length and shape.
No amount of polish converts one into the other.

**The cheap universal check:**

> **Write down what the reader believes at the end of the setup. If it matches
> what the punchline says, there is no joke.**

---

## PART 6.5 — DO NOT INVENT THE SECOND READING

**The most common error made by a model applying this rubric**, measured
directly: asked *"what is the second frame?"*, a model will produce one
whether or not the text supports it.

Three generated jokes, diagnosed by a model and corrected by the rater:

> *The budget airline says legroom has improved. My knees now have separate
> seat numbers.* — model: "frame B is absurd cramping." Rater: *"Not even sure
> what this means. Did the person buy the seat in the next row? Were the
> chairs removed? Doesn't make sense."* **There is no coherent second
> reading.**

> *My boss said the reorganization is nothing to worry about. His Zoom background already says “Northstar Consulting.”* — model: "frame B is he has
> already left." Rater: *"No idea what's going on. Do they work for Northstar
> or somewhere else?"*

> *The realtor said the basement had never flooded. The furnace was sitting on
> cinder blocks.* — model: "the realtor is exposed as lying." Rater: *"The
> realtor has already set the frame that he may be lying. The punchline just
> confirms it in an odd way. No surprise, no correction, no fall."*

The first two are **confabulation**. The third is confirmation mistaken for
correction.

**The rule: every mechanism you assert must be quotable from the text.**

- If you cannot quote the words that establish the second frame, **there is no
  second frame.** Say so.
- If the setup already characterised someone the way the punchline does, they
  are not exposed — **the suspicion is confirmed, which is not a correction.**
- If the first reading granted the character no standing, there is **no fall
  to have.**

A reading you had to construct on the joke's behalf is not in the joke.

---

## PART 7 — POLISH: WHAT ACTUALLY MOVES A JOKE

**Roughly 25 deliberate polish attempts in this project produced ZERO
crossings above 3.0.** Read this before attempting a twenty-sixth.

### First: is polish the right tool?

**You cannot tell how good a kernel is until it is fully polished.** A weak
kernel that cannot be lifted and a strong kernel that is underbuilt look
identical from inside — both present as "an okay joke with something fixable."

Before editing, ask what the second frame **tells** the reader. If the answer
is "nothing, it just corrects a misapprehension," no edit reaches it.

### The three moves with evidence

**1. ADD A BEAT THE MECHANISM NEEDS.** Counterintuitive, and the only move
with a documented crossing. The corpus contains exactly two same-joke upgrades
and **both added material**:

> *Two guys at a bar. First guy: 'My wife screams at me, nags about chores and money, ruins my evening every night.' Second guy: 'I never have that problem — I just yell "who's ready for a blow job?!" when I walk in. She pretends to be asleep and never bothers me the rest of the night.'* — **2.5**
>
> *Three married guys at a bar. Two describe increasingly careful stealth routines coming home late that still fail (caught by sound, then by smell). The third does the opposite — loud entrance, marches upstairs, yells 'who's ready for a blow job?!' — same result: 'she pretends to be asleep and never bothers me for the rest of the night.'* — **3.5**

Identical punchline. The added pattern makes the third man's approach a
**break** rather than a comparison.

> *Czech tourists on safari; one falls in a crocodile-infested river. The park administrator points: 'Your friend was eaten by the third one from the left.' 'How do you know?' 'The Czech is in the male!'* — **2.5**
>
> *Two Czech hunters; a grizzly eats one. The ranger rounds up two bears and asks which ate him - the male on the left or the female on the right. The hunter points left. The ranger shoots the right one: 'I never believe anyone that tells me the Czech is in the male.'* — **3.0**

Same pun. The second bear gives "male" something to be distinguished FROM.

**2. MOVE THE REVEAL INTO A CHARACTER'S MOUTH.** Do not show the reader an
object; have someone say the revealing thing for their own reasons.

Confirmed at four instances — a character asks or says the thing the reader is
thinking, so the reveal arrives as an **answer** rather than an
**announcement**.

**3. CHANGE ONE WORD TO REMOVE A COMPETING READING.**

- *"asked whether he could have my parking spot"* → *"asked **how soon** he
  could have my parking spot."* "How soon" presumes the death.
- *"pointed at the hotel across the street"* → *"pointed **past** the hotel."*

### What does NOT work

- **Hedges that explain the joke.** *"which worries me"*, *"apparently"*. Each
  is a Gate 2 failure; every one improves on deletion.
- **Making it cryptic.** Correcting "too declared" by going to "too hidden" is
  a different and worse failure. The target is neither: **state the fact
  plainly, but as a fact INSIDE the scene rather than as a summary OF it.**
- **Adding a second person who also misunderstands.** A joke needs exactly ONE
  person to have misheard. One man taking a phrase literally is a character;
  two is a world where words have stopped working.
- **Tightening a joke whose kernel is thin.** Five versions of a cop
  misunderstanding "copy that" went from ~2.0 to 2.75 and stopped. Every edit
  fixed a real defect. The kernel reveals him to be literal-minded, and no
  craft converts that into a payload.

**Polish rescues DELIVERY. It never rescues PAYLOAD.**

---

## CALIBRATION ANCHORS

Use these to place a new joke by comparison.

**5.0** — *An 85-year-old man is asked for a sperm sample. He returns the jar empty the next day — he, his wife, and their neighbor Arleen all tried and failed. 'You asked your neighbor?!' 'Yep, none of us could get the jar open.'*

**5.0** — *A lady doctor was examining a rash on my testicles and said, 'You have got to stop masturbating.' I said, 'Why?' She said, 'Because I am examining you.'*

**5.0** — *What do suicide bombers fear most? Dying alone.*

**3.5** — *A bagpiper is asked to play at a graveside service for an elderly homeless man with no family or friends, at a graveyard beside a small village church. He gets lost, and being proud, does not ask directions. He arrives two hours late to find the priest and funeral director gone and no hearse. Only the gravediggers are left, sitting in the grass eating lunch. He apologises, looks down into the grave at the vault lid already in place, sighs, and starts to play. The workers put down their lunches and gather round. He plays Amazing Grace with everything he has for this poor man with nobody, and the workers begin to weep. They wept, the piper wept, they all wept together. As he reaches his car he hears one of them say, in a shaky voice: 'I've never seen anything like that before... and I've been installing septic tanks for twenty years.'*

**3.0** — *At the reading of my grandfather's will, the lawyer said, “He left everything to charity.” My aunt burst into tears. Apparently Charity is 27 and lives in Scottsdale.*

**2.75** — *My apartment bans pets over 25 pounds. The lease now lists my dog
as two roommates.*

**2.5** — *What do you call a fake noodle? An impasta.*

**2.0** — *Her teenage daughter had been meeting someone in secret. She'd been
going to church.*

**1.5** — *During the first dance the groom spun wildly, slapped his chest, and tore off his jacket while the bride screamed. The guests cheered. His boutonniere was still buzzing.*

### Anchors from the generated corpus

Included deliberately. The found anchors above are longer and better-rated,
and an all-found anchor set teaches *"long, therefore good"* without anyone
writing it down. **Length is not the variable.**

**3.0** — *At the reading of my grandfather's will, the lawyer said, “He left everything to charity.” My aunt burst into tears. Apparently Charity is 27 and lives in Scottsdale.* — 28 words. The best of 349 generated jokes.

**2.75** — *My son asked why I need coffee to be patient. Halfway through my
answer, he asked again.* — clean mechanism, real reassignment, **nobody
exposed**. The modal generated joke.

**2.75** — *The budget airline says legroom has improved. My knees now have
separate seat numbers.* — 14 words.

**2.0** — *Our psychological-safety workshop requires cameras on and
participation tracked. I feel safer already.* — 13 words. One word shorter
than the joke above it and three quarters of a point lower.

**2.0** —

> After the operation, my cardiologist said: 'You have the heart of a
> thirty-year-old. Strong. Perfect rhythm. Whoever he was, he took care of
> himself.'
>
> We thought it was a touching way to put it.
>
> A month later, the donor's family called.

gate 1 destroyed inside the setup.

---

## KNOWN LIMITATIONS OF THIS DOCUMENT

**1. It cannot model the reader's sequence through the text.** Both senses of
an ambiguity arrive to a model simultaneously, so guessability, distance to
click and telegraphing cost are all partly invisible. This is why the three
distance-to-click cases were all under-rated. Adding rubric text does not fix
it.

**2. Parts 1–3 were derived entirely from jokes that work**, so they cannot
identify a candidate that has every listed property and is still not a joke.
Part 3.5 is the first section written from the failure side and is the reason
it exists.

**3. Three measured biases to correct for.** An assistant applying this rubric
over-predicted 105 times against 43 under-predictions — 2.4:1, stable across
hundreds of calls. The three forms:

- **well-delivered lines with no mechanism**
- **elegant insults** — the reader already knew the target was insufferable
- **clever devices** — the reader admires a trick rather than discovering they
  were wrong

The shared tell: **the pleasure is "what a good trick" rather than "I was
wrong about something."** There is also an opposite lean — **short jokes get
docked by reflex**, as if brevity implied shallowness. It does not; the
corpus's shortest 5.0 is nine words.

**4. The ratings this was built on are partly anchored.** The rater saw a
model's prediction before scoring, and does not correct small deltas without a
reason. Treat sub-0.5 differences as noise. **The corrections are the signal.**

---
