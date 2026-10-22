# Joke Rating Notes — Decisions and Principles

Running log of rating decisions and the reasoning behind them. Use this to avoid re-litigating
settled questions. Add new decisions as they come up.

---

## Core Principles

### Gate 1 — Audience Belief
"What does the audience believe before the punchline starts, then what got knocked down?"
- Simulate being an audience member who has heard ONLY the setup
- The belief must be AUDIENCE-HELD, not what any character believes
- Must be SPECIFIC ("he is cheating") not vague ("something is going on")
- Must be CONFIDENT — the dominant reading, not one of several equally plausible ones
- Must be INNOCENT — no unease, no suspicion already installed
- Punchline must deliver AT MOST ONE recontextualizing fact; audience supplies the rest
- If punchline reveals WHO/WHERE/WHAT, setup failed to establish the frame → gate 1 fails

### Gate 2 — Inferred, Not Named
- Punchline must imply the correction; reader must reconstruct it themselves
- If punchline NAMES the mechanism ("it was paintball", "premium subscribers") → gate 2 fails
- Stated reason ("because X", "since Y", "it turned out to be Z") → gate 2 fails

### Escalation / De-escalation (what makes a correction land)
- ESCALATION works: reader believed something ordinary; correction reveals something worse
  - e.g. relationship flaws → criminal trespass (j102)
- DE-ESCALATION works: reader believed something prestigious/catastrophic; correction reveals something mundane
  - e.g. executive peer → car service driver (j093)
- LATERAL SUBSTITUTION does not work: same magnitude, different peripheral person
  - e.g. husband slept with your sister → medium's wife says "I do" — same transgression, different stranger
  - "whether it's wife's sister or medium's wife's sister, doesn't really change the stakes"

### Register
- Dark register (tender/emotional setup + disturbing/criminal reveal) = dark_fiction, not joke
- Subject can be dark (crime, infidelity) but register must stay comic from the start

### Clarity of Frame
- Good joke establishes first frame confidently, breaks it with a clear second frame
- Vague/ambiguous first OR second frame = not funny
- "A good joke establishes first frame confidently, then breaks it by establishing a clear second frame, not leaving it vague"

### Deliberate Announcement vs. Inadvertent Exposure
- Humor comes from CATCHING someone, not from them confessing
- If narrator announces their bad behavior or feelings out loud → not funny
  - e.g. shouting "Amen" when fire alarm goes off at son's play = heartless announcement, not inadvertent exposure
  - "If they were embarrassed about feeling that way, but the fact came out unintended, that would be very funny"

### Incoherent Premise
- If setup describes behavior that contradicts the belief it requires the reader to hold, no belief is installed
  - e.g. "heard friends whispering so I burst in yelling Surprise!" — if you think it's a surprise party, you don't burst in

### Characters Must Be Established
- Characters introduced in the punchline don't count — Martin appearing only in punchline = punchline doing too much work

### Telegraphing
- If reader can see the landing before the punchline word arrives, misdirection already failed
- "Not a small detail that reframes it, it's almost two sentences of details" → too telegraphed
- Cap telegraphed jokes at 2.5–2.75

### Scene Coherence / Visualizability
- The confusion being exploited must be physically/situationally plausible
- "Hard to visualize it as a confusion between a cop doing a sobriety test and someone being taught to dance — they look very different"

### Absurdism ≠ Humor
- Absurd facts alone (demon packing a suitcase, dog holding leash) do not make a joke
- Needs a genuine belief correction, not just an unexpected surreal image

---

## Specific Joke Decisions

### Generated Jokes (is_generated=true)

| ID | Rating | Reason |
|----|--------|--------|
| j081 | 2.5 | Fraud hearing, "two point three" — partial mechanism but Martin not established in setup |
| j085 | 1.5 | Martin knows he was skipped, so he's just announcing it — not being caught |
| j086 | 1.5 | Florist names "apology" directly = gate 2 fail |
| j087 | 1.5 | Date on photo reveals mal-intent before punchline; reader sees the sabotage coming, nothing recontextualized |
| j088 | 1.5 | Audience doesn't know what to believe before punchline |
| j089 | 2.5 | Some humor but ending telegraphed, not inferred |
| j090 | 3.0 | Teacher/homework "that's what I was afraid of" — clean frame correction |
| j091 | 2.5 | Disciplinary hearing/typo — partial mechanism but Martin not in setup |
| j093 | 2.5 | CEO text "bring the car around" — text is private, so reveal unclear how it reframes the scene |
| j094 | 2.5 | Incoherent premise: if you think it's a surprise party, you don't burst in yelling Surprise |
| j095 | 2.75 | Genie/"miss" wordplay — clean pun but not strong enough for 3+ |
| j096 | 1.5 | Unclear intentions: why hand back key then announce you made a copy? Vague setup |
| j097 | 2.5 | Uncle's funeral — no dominant belief about devoted/loving niece vs. inheritance-motivated |
| j098 | 2.75 | Marriage counselor/sex as weapon — works |
| j099 | 2.5 | Amen at fire alarm — parent announcing heartlessness out loud, not being caught inadvertently |
| j100 | 1.5 | Claire/irreplaceable — boss sabotaging her is visible, not funny |
| j101 | 1.5 | Unclear: "which one?" is vague — multiple cars damaged but frame never confidently established |
| j102 | 3.0 | Three exes/trespass — genuine escalation from relationship flaw to criminal |
| j106 | 1.5 | Unclear: who is fiancée speaking to and why? First and second frame both vague |
| j108 | 2.5 | Pinocchio/"I do" — too obvious, reader expects the nose before punchline arrives |
| j109 | ~2.8 | Appendix/manuscript — convergence pun, correctly scored by judge |
| j110 | 1.5 | Exorcism/alternate weekends — just absurd, no belief correction |
| j112 | 1.5 | Anesthetist fainting at count=6 — no reason established; random coincidence, not funny convergence |
| j113 | 3.0 | Priest/"not in public" — strong implication (mother confirms affair with priest) |
| j114 | 2.5 | Plastic surgeon/custody — too much unexplained absurdity |
| j115 | 2.5 | Aquarium/octopus SOS — mildly amusing but not a strong mechanism |
| j117 | 1.5 | Dog holding leash — unclear what is happening; multiple interpretations, none confident |
| j118 | 2.5 | Grandpa/paintball shell — names mechanism directly, too much explanation |
| j119 | 1.5 | Accident + tow truck — multiple info dumps, information load failure |
| j121 | 1.5 | Wedding choking — "masked man" / setup installs dual possibility, gate 1 fails |
| j122 | 2.25 | Seance/wife's sister — lateral substitution, same magnitude different stranger |
| j123 | 2.5 | DUI/dance — confusion between sobriety test and dance lesson implausible to visualize |
| j125 | 2.25 | Coffin/insurance — almost two sentences of reveal details, too telegraphed |
| j126 | 2.5 | Confessional/premium subscribers — names streaming mechanism immediately |
| j127 | 2.75 | Spelling test — joke-shaped but not that funny |
| j128 | 2.5 | Driving test/police — "now lose them" telegraphs the punchline |
| j129 | 2.5 | Horror audition/real attacker — "masked man" installs dual possibility (real threat vs. actor) from start |
| j130 | 2.5 | Dog obedience/trainer housebroken — just absurd inversion, not a belief correction |

### Found Jokes (is_generated=false) — notable corrections

| ID | Rating | Reason |
|----|--------|--------|
| j010 | 4.0 | (was 5.0) "staggering" pun — excellent but not perfect |
| j021 | 4.0 | (was 5.0) "Chini Kam" cultural pun |
| j066 | 3.0 | (was 2.5) "cause a stink" — ordinary wordplay but valid punchline; promoted |
| j131 | 3.25 | (was 3.5) "co-lander/colander" — surprising convergence (longer chain, unexpected endpoint), but docked slightly; setup is a riddle question so no gate 1 frame to break, relies purely on convergence quality |
| j265 | 3.0 | (was 2.5) "cats can MRI → CAT scan" — genuine surprising convergence, second reading non-obvious |
| j271 | 3.0 | (was 2.5) "Ray/no matter how annoying" — clean punchline, valid correction |

### Run 11 decisions

| ID | Human | Old score | New score | Reason |
|----|-------|-----------|-----------|--------|
| j016 | 4.75 | 3.07 | 4.73 | Metaphorical misinterpretation = implicated: reader sexualized literal botanical text; full text added to prompt |
| j020 | 4.0 | 2.83 | 3.57 | Cultural pun guidance added: evaluate from informed reader's perspective; Raavan/Dodge Ram is non-obvious convergence |
| j021 | 4.0 | 2.87 | 3.57 | Same cultural pun fix; Chini Kam example was in prompt but lacked scoring guidance |
| j022 | 4.0 | 2.93 | 3.72 | Multi-word idiomatic convergence: "tit for Tat" = three simultaneous readings (idiom + anatomy + name) |
| j717 | 3.5 | 2.47 | 3.86 | Gate 2 fix: "My Rolex!" names the object, reader infers arm was there + materialism; full text in prompt |
| j035 | 3.5 | — | 3.62 | Gate 2 fix: book title "How to Interpret Your Dreams" is correcting FACT, not mechanism; full text in prompt |
| j188 | 2.5 | 1.13 | 2.37 | Riddle-primes-gross rule exception: "deodorant" is not gross/disturbing; ironic reversal of normal product |
| j296 | 2.75 | 1.83 | ~2.6 | King-sized bed = convergence (label activation), not wry_observation; added to MISCLASSIFICATION TRAP |
| j041 | 3.5 | 2.57 | ~3.0 | Narrative+pun is NOT worn riddle template; "face rings a bell" = genuine convergence |
| j530 | 2.0 | 3.47 | 2.17 | Trivial de-escalation: hotel towel theft barely contradicts "leave with nothing" aspiration; added principle |
| j595 | 2.5 | 3.87 | 2.53 | Circular-logic/meta-humor = wry_observation, not belief correction; Cracow/Lemberg example added |
| j597 | 2.5 | 3.62 | 2.73 | "Caught in forbidden act + ridiculous alibi" = worn template (rabbi/pork) |
| j643 | 3.25 | 4.37 | 2.62 | "Man prefers X to sex" = worn template; reader follows woman's explicit priming = norm_violated not implicated |
| j845 | 3.0 | 3.87 | 3.87 | Shallow implicated (one-step assumption) = 3.5–4.0; closer to 3.5; still slightly over human's 3.0 |

### Phase 3 rating correction

| ID | Old rating | New rating | Reason |
|----|-----------|-----------|--------|
| j745 | 3.25 | **2.75** | Gate 1 failure (already_suspicious): "a guy walks with a young boy into the woods" installs no innocent belief — the reader arrives expecting something bad, so the reveal confirms rather than corrects. Already-suspicious gate failures score 2.5–2.75 at most. 3.25 was overpredicted (assistant error pattern: four consecutive dark-setup jokes scored too high because darkness reads as payload without checking whether a belief was installed). Updated in corpus, rubric Gate 1(b) label, and kshot F7 header. |

### Convergence quality boundary (established run 7–8)

**Surprising convergence** (warrants 3.0+):
- Setup installs a strong first reading before second reading arrives
- Second reading is NOT visible before the final word
- Chain is longer: co-pilot + landing → co-lander → colander (j131), CAT scan (j265)
- Endpoint is unexpected — reader couldn't predict it from the setup subject

**Ordinary wordplay** (cap 2.5–2.75):
- Second reading is predictable from setup subject before punchline word arrives
- Single hop, no chain
- e.g. "you planet" (j068) — planets are the setup subject, "plan it" was predictable
- "cause a stink" (j066) — borderline; promoted to 3.0 because the literal/figurative flip still surprises

**Scoring drift note**: 2.5 was originally "decent joke, some issue" but drifted to mean "below-decent / structural problem." In practice, 2.5 now = failed gate or worn template; a real joke with a minor flaw should be 2.75–3.0.

---

## Rubric Gaps Identified (prompt improvements made)

These are systematic failures in the judge that prompted prompt changes:

1. **Dark register not caught** (runs 1-2): Literary vignettes with crime reveal scoring 3.5+ → added dark_fiction cap
2. **Named suspicion** (run 3): "I hid to catch..." setup = no innocent belief installed
3. **Information load test** (run 3): Punchline reveals WHO/WHERE/WHAT = setup failed
4. **Dominant reading** (run 3): Two equally plausible readings = gate 1 fails
5. **Gate 2 naming** (run 3): "Grandma peeled a blue paintball shell" = names mechanism, not inferred
6. **Lateral substitution** (run 4): Same magnitude, different peripheral person = no cost
7. **Telegraphed cap** (run 4): Can see landing before punchline word = cap 2.5-2.75
8. **Escalation/de-escalation explicit** (run 5): Stakes must change (up or down); swapping equivalents doesn't count
9. **Incoherent premise** (run 5): Setup behavior contradicts belief it requires reader to hold
10. **Deliberate announcement** (run 5): Narrator announcing bad behavior ≠ being caught = no cost
11. **Guilty-narrator worn template** (run 5): Bad behavior revealed without genuine escalation = template, cap 2.5

---

## AUC Progress

| Run | Prompt change | Generated AUC@2.5 | Over/under |
|-----|--------------|-------------------|-----------|
| 1 | baseline | 0.274 | — |
| 2 | dark_fiction, named_suspicion | 0.384 | — |
| 3 | dominant reading, info load, gate2 naming | 0.411 | — |
| 4 | lateral substitution, telegraphed cap | 0.436 | 2.2:1 |
| 5 | escalation/de-escalation, incoherent premise, deliberate announcement, guilty-narrator template | 0.462 | 1.4:1 |
| 5 + rating corrections | — | 0.529 | 1.7:1 |
| 6 | absurdism gate, vague second frame, hard caps, norm_violated tightening | 0.541 | 1.6:1 |
| 6 + rating corrections (j010→4.0, j021→4.0) | — | 0.541 | 1.6:1 |
| 7 | absurd premise ≠ absurd punchline, register shift ≠ frame correction, literary vignette gate2 examples | **0.587** | **1.3:1** |
| 8 | convergence carve-out (riddle/question format not auto-fail if genuine surprise pun) | 0.584 | 1.6:1 |
| 8 + rating corrections (j265→3.0, j131→3.25, j066→3.0, j271→3.0) | — | 0.584 | 1.6:1 |
| 8 + mass rating corrections (~40 generated jokes 1.5–2.0 → 2.5; blanket-1.5 bias corrected) | — | 0.807 | 1.5:1 |
| 9 | wry_observation vs joke clarified for institutional irony; already_suspicious tightened; "he said" exception for convergence; wry_observation misclassification examples added | **0.841** | **1.6:1** |
| 9 + rating corrections (j487/j489/j494/j510→2.25; j332/j379/j389/j390/j396/j470→2.5; j094/j130/j217→1.5; j814→2.5) | — | **0.841** | 1.6:1 |
| 10 | unexplained character motivation → gate 1 fail; dark_fiction examples j566/j569 added | **0.837** | **1.5:1** |
| 10 + rating corrections (j081/j128→2.0; j566/j569 already 2.5) | — | **0.837** | 1.5:1 |
| 11 (sample-only) | gate2 CORRECT examples (j016/j717/j035 full text); cultural pun scoring (j020/j021); multi-word idiom convergence (j022/j010 4.0 anchor); narrative-+pun ≠ worn riddle (j041); riddle-primes exception (j188); king-sized bed = convergence not wry (j296); templates: caught-forbidden-alibi, man-prefers-X-to-sex; trivial de-escalation cap; circular-logic → wry_observation; metaphorical misinterpretation = implicated; depth-of-implicated calibration; long-setup tension principle | **0.842** (sample-only; full corpus not re-scored) | **1.5:1** |
| Random baseline | — | ~0.525–0.555 | — |

## Additional principles (runs 6–7)

- **Absurd premise ≠ absurd punchline**: if setup establishes absurd world, punchline must correct a belief WITHIN that world. "More absurdity in an absurd world" is not a joke. Test: accept the absurd premise as normal — does the punchline still correct something? (j110, j117, j130, j115)
- **Register shift ≠ frame correction**: tonal shift (tender→dark) is not a mechanism. Must correct a specific factual belief.
- **Literary vignette gate2**: final line "Mom did that", "believe me I tried", "since the sentencing" = directly stating the mechanism = gate2=False
- **j010**: 5.0 → 4.0 (still an excellent pun on "staggering")
- **j021**: 5.0 → 4.0 (Chini Kam cultural pun)
- **j568**: "I've never been unfaithful... believe me I tried" — direct statement, gate2=False → low
- **j569**: "Mom did that" — names mechanism directly → gate2=False → low
- **j563**: no belief installed about who crying woman is; even if mistress, motive unclear post-death
- **j574**: "beginning to think he might" — incomplete second frame, gate 1 or vague frame failure
- **j580**: criminal context added by punchline, nothing corrected
- **j530**: hotel towels don't correct belief about father's aspiration
