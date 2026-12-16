# FLEECED: prompt sheet for the next working session

How to use: paste the part under "PROMPT" into a new message once usage is back. Change anything in
"Owner's choices" first. Everything else is background the session can read for itself.

---

## PROMPT

Read `fleece/CLAUDE.md`, `fleece/research/briefs/pass5_brief.md` and this file
(`fleece/research/briefs/NEXT_SESSION_PROMPT.md`) before doing anything.

**I'm not happy with the game as it stands. The biggest problem is the reasons.** Today the second tap
asks me to pick one bare fact ("Shortstop is your weakest spot", "He is a free agent this autumn",
"Your new starter is paid below his market"), and the answer sentence reads like a model talking. That
isn't how a front office talks about a deal. I want every reason, in the choices and in the answer,
to be a **trade-off sentence that weighs what you give against what you get**, the way a GM would
explain the call to an owner. For example:

- "Even though we're giving up two good prospects, the cost-controlled right fielder's surplus value
  is more in line with what we need."
- And the other direction: "The cost-controlled right fielder is a nice piece, but giving up two of
  our better prospects for a corner bat we don't need is too steep."
- For a signing: "He's still a solid starter, but four years at ace money for a 33-year-old buys his
  decline, not his prime."
- And the other direction: "The price looks high, but we're a few wins from the division and he fills
  our weakest spot for the next two seasons."

**What I want built** (do it as a workflow: build, then an independent check, then fixes, then a
re-check):

1. **A new reason engine.** Each sentence has the same shape: *the concession* (the biggest thing
   pulling against the call), *the turn* ("even though", "but", "still"), and *the decider* (the
   thing that wins out), naming the pieces in front-office language: cost-controlled, years of
   control, surplus value (what he's worth over what he's paid), a rental, buying a decline, a
   pennant push, a rebuild, depth vs. a hole, top prospect vs. organisational depth. Every word must
   come from the grade's own numbers (`Grade.parts`, deltas, net, the cards). Nothing about a
   particular move is written by hand, and before the answer there are no names, clubs or years ("the
   cost-controlled right fielder", "two of our better prospects", "the 33-year-old starter").
2. **The second tap becomes "which of these is the right way to think about it?"** Four full
   trade-off sentences: the true one (the real concession plus the real decider), and three that are
   plausible but wrong. A wrong one either weighs the right two things the wrong way, picks a decider
   that barely matters, or argues the other direction. See "Owner's choices" for how they're shown.
3. **The answer and the memo speak the same voice.** The answer line is the true trade-off sentence.
   The memo keeps the numbers (the per-man table) but leads with two or three sentences in that voice,
   one for each side. Drop "take away X and this is a Lean no" wording unless it reads naturally.
4. **Words describe the real size of things.** "Good prospects" only when the prospect rating puts
   them near the top of traded prospects; "surplus value" only when the number says so; "what we
   need" only when the roster or race really moves the value (see choice C).
5. Keep everything that already works: the call locks on tap, blindness, the validator re-deriving
   every sentence, the lazy-play limit, five scored plus five extra.
6. Show me 15 full questions (8 trades, 4 of them big deals, and 7 signings) in the new voice
   **before** rebuilding all the days, and wait for my OK.

**Also finish what pass 5 left, after the reasons are agreed:** the screens fixes (Extra-innings lock
hole, mis-tap grace, end screen, How it works), the remaining contract-length look-ups (367 of 511
still to do: `research/contract_check/`, 200 web searches a turn), rebuild the days, the full checks,
a day played at phone width with screenshots, and update my preview link.

---

## Owner's choices (pick before pasting; the default is marked)

**A. How the four reason choices are shown after you lock your call**
- *(default)* **In your call's direction.** If you said yes, all four sentences argue for yes but
  weigh different things. If the sharp call was no, none of them is right, so you can't score the
  reason points. Simple, and it never hints at the sharp call, but it fits less well with the idea
  that a good reason can earn points on a wrong call.
- **Two each way.** Two sentences argue yes and two argue no, and one of them is right. It tests the
  weighing well, but a player who called yes will mostly ignore the no sentences.
- **Mixed, the reason scored on its own.** Same as "two each way", but you can get the reason right
  even after a wrong call ("you saw the right trade-off, you just weighed it the other way"). This
  rewards thinking the most, and it's my recommendation if you want the game to feel fair.

**B. Vocabulary level.** *(default)* front-office talk that a keen fan knows (surplus value,
cost-controlled, rental, years of control, arbitration), or plainer words for casual fans.

**C. Team need.** Your sample sentence leans on "what we need". In the current grade, need rarely
decides a deal: it's the biggest reason in about 2 of 716 trades, because real clubs trade for need
anyway. Options:
- *(default)* **Raise need to the top of the measured range** (my earlier recommendation), and add
  "another club's desk" signings: the same real free agent at his real price, offered to a club where
  the roster or race decides it, labelled as a what-if.
- **Raise need further.** That's a design decision: the grade would value need more than history
  shows clubs did.
- **Leave need as it is.** The sentences then mention need only where it's real.

**D. Length.** *(default)* a sentence of at most about 30 words, one line of the concession and one of
the decider at phone width.

---

## Why this is doable, and the honest limits

- **Doable with what's already there.** The grade already splits every deal into what each man adds
  or costs and why: talent, need, race, years of control, money, age, risk (`Grade.parts`). A trade-off
  sentence is "the biggest piece against" plus "the biggest piece for" in words. No new data is
  needed.
- **The hard parts:**
  - Making three wrong sentences that sound just as smart, so the right one isn't obvious from its
    wording. The lazy-play check will measure this.
  - Words like "good prospects" and "surplus value" need cut-offs taken from the data, not from taste.
  - Need-based sentences will be rare unless choice C changes the grade.
- **Size of the job:** about the same as one earlier wording pass. The reason engine and its checks
  are one build. The cards, screens and days follow. It's roughly two sessions of usage, plus the
  pass-5 leftovers.

## Where things stand (16 December)

- **Last fully checked build:** pass 4, 122 days. It's on the owner's private preview
  (https://claude.ai/artifact/TQR1JusfB2fqPWHjWhiZ9X). The repo is private `ozjensen/fleece`; Netlify
  isn't connected yet.
- **Pass 5 has started.**
  - Done and committed:
    - Question-pool checks: multi-year signings are used only when a published report confirms the
      length (90 of 144 looked up so far); trades are kept out where the free-agency record
      contradicts the estimated years of control.
    - Brief: `research/briefs/pass5_brief.md`.
    - Project notes: updated.
  - Not done: the usage limit cut off the screens builder and the words builder partway through.
    Their unfinished edits are saved in commit "WIP: pass 5 builders' partial edits". Their progress
    notes are in `/tmp/claude-0/s/458394714326/scratchpad/pass5/` and may have been cleared. If the
    notes are gone, check the diff of that commit against the commit before it.
- **Open owner decisions (not blocking):** licences for the WAR numbers and the MLB stats service,
  team need (choice C), and a paid contract source.
