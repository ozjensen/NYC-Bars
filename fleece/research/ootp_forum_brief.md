# What the Out of the Park Baseball community can teach our trade questions

> **Where this came from (written 13 December 2026).** The owner asked for the OOTP forums to be
> studied for ideas on how trades should be judged, how a club's needs should be shown, and how the
> reasons for a trade should be worded.
>
> * **The forum itself could not be read by an automated tool.** After the forum's address was
>   allowed on this project's network, it answered every request with a "checking your browser"
>   wall (HTTP 403). That wall is the site saying "no robots", so it was left alone. The forum
>   material below therefore rests on **search-engine summaries of about fifty threads**. The short
>   quotes are as the search tool relayed them and have not been checked against the page. Every
>   point carries its thread address so a person can open it.
> * **The official OOTP 24 manual could be read** (116 pages saved). What it says about team needs
>   and positional strength is quoted in the section "Checked against the official manual" straight
>   after this note. Those quotes are exact.
> * Anything labelled **Inference** is our own reasoning, not something a source said.
> * Nothing in this file is shown to players. It is design input only. OOTP is a trademark of Out of
>   the Park Developments; FLEECED copies none of its text, screens or data.

## Checked against the official manual

Read directly from manuals.ootpdevelopments.com (OOTP 24), 13 December 2026.

* **Need comes first.** The Strength Overview page opens: "Most trades in the real world are a
  matter of relative need. GMs trade players to fill a need, or to deal from strength to obtain
  something for the future."
* **How strength is shown.** The same page describes a report "in which all teams in your league
  are ranked by position": for each position and pitching role "a ranking from 1 to X of which
  teams are the strongest in the league at that position", with each club's top player there, its
  top prospect there, a rank for the major-league club alone, a rank for players 25 and under, and
  an overall rank for the whole organisation.
* **How it is meant to be used.** "If you have lots of good middle infield prospects in your
  organization, run this report and look for teams with poor rankings at second base and shortstop.
  Those are great potential trading partners!"
* **The reasons the manual itself gives for trading** (Research Trades page): "You need to get
  stronger at a certain position. You need to dump salary. You know of a team with a strong need,
  and you have depth at that position."
* **Veterans against prospects is a dial, not a truth.** The trade settings include a "Trading
  Preference" that runs from "Favor Veterans" to "Favor Prospects", and individual computer GMs
  have their own leanings on top.
* **Contracts travel whole.** "Upon completion of a trade, each team takes on the full remainder of
  the current contract for each player."
* **After the deadline** trades are "typically for very weak players who other teams would not want
  to claim off waivers, or for players whose salaries are prohibitive."
* The manual lists a "Team Needs" screen beside "Strength Overview" in the trade menu, but the page
  describing it was not among those that could be found, so its layout is known only from forum
  descriptions (below).

What we take from the manual: a per-position league rank is the accepted, readable way to show a
club's strengths and weaknesses, and "fill a need" / "deal from strength" / "dump salary" are the
plain-language motives players of this genre already think in.

---

# The forum brief

*(As returned by the research team. Its first section was written before the manual became
readable; the note above supersedes what it says about the manual.)*

## Read first: how solid the evidence is

- **No researcher opened a single page.** All 48 listed fetch attempts failed on DNS, because the forum, manual, wiki and Operation Sports hosts are outside this session's allowed network. Everything below rests on search-result snippets; the short quotes are as the search tool relayed them and are unverified against the page.
- **A URL followed by `*`** means the researcher could not pin the quote to that exact thread or post.
- **Thin or missing material:**
  - Manual wording for Team Needs, Trading Block, Front Office, Depth Chart and Owner Goals: searches returned index pages only, so we have one-sentence summaries.
  - The legend of the trade-screen need colours was not found; two descriptions differ (red/green versus blue-green-yellow-red).
  - No full list of the AI's reply strings, and no agreed default evaluation weights (posters disagree, so quote none).
  - Job security: nothing beyond owner goals.
  - In-game personality sentences: the search was refused (budget exhausted).
  - The OOTP 27 trade-engine rebuild is known only through Operation Sports, which is not the official forum.
- **Version-dependent contradictions:** the community is split on whether prospects and relievers are over- or undervalued. Treat those as open, not settled.
- Anything labelled **Inference** is mine, not a source's.

---

## 1. What a credible trade evaluation considers

The ranking is my inference from how often and how forcefully each factor appears; no source ranks them. One researcher's synthesis (also an inference) is that the community asks three questions before comparing talent: where is my club on the win curve, does this fill a real hole or come from a real surplus on the healthy roster, and how many cheap controlled years go each way (https://forums.ootpdevelopments.com/showthread.php?t=274623).

**1. Roster need, depth and surplus. Our game: MISSING.**
- The first answer to "what do you consider before trading" is fit: "For me it depends on what my needs are and how I want my team to look." The same thread says to look at what the other team needs. https://forums.ootpdevelopments.com/showthread.php?t=228219
- Value should be "based on expected surplus values of the players and roster needs"; a club with spare third basemen is the natural partner for one that needs one. https://forums.ootpdevelopments.com/showthread.php?t=274623
- It is the most repeated complaint about OOTP's own logic. Does it check whether the club already has a good player there? It fails "Much too often"; another reply says the logic exists but is noisy. https://forums.ootpdevelopments.com/showthread.php?t=292425
- A team does not need four high-value first basemen and should not trade its one decent starter for a bat. https://forums.ootpdevelopments.com/showthread.php?p=5129352 *
- The AI trades for players it would not claim on waivers, then waives players it just acquired. https://forums.ootpdevelopments.com/showthread.php?t=237539
- A one-line rule from a poster: "The AI should use the "team needs" list, and only be willing to trade if the deal fills a need." https://forums.ootpdevelopments.com/showthread.php?p=4071793
- Sub-rules:
  - Do not open a new hole to fill one. https://forums.ootpdevelopments.com/showthread.php?t=201366 and https://forums.ootpdevelopments.com/showthread.php?p=268071
  - Judge need against the healthy roster: "Teams should remember who they have on the DL." https://forums.ootpdevelopments.com/showthread.php?t=255157
  - Depth is worth what it changes in the lineup; a backup is worth far less than a starter. https://forums.ootpdevelopments.com/showthread.php?p=5122606 *
  - The partner's hole sets the price: one poster found the seven clubs that "needed a 1B" and got three of one club's top four prospects. https://forums.ootpdevelopments.com/showthread.php?p=90379
- Not the official forum: the OOTP 27 rebuild pairs clubs by who they would shop, who they need, and strengths and weaknesses; a developer test sim reportedly reproduced real deadline deals. https://www.operationsports.com/ootp-27s-new-trade-ai-already-looks-like-a-massive-upgrade/

**2. Competitive stance: buyer, seller or on the fence. Our game: PARTLY (has record and playoff odds; lacks stance changing what you should want, and has no "on the fence").**
- Contenders want established talent now and rebuilders accept future value, which is why one deal can be fair to both. Rebuilders "look to trade every player that isn't under control longer than 12 months out." https://forums.ootpdevelopments.com/showthread.php?t=274623
- "It should be up to the other clubs to favor a veteran when they are in a Win Now state, or favor prospects in a Rebuilding state." https://forums.ootpdevelopments.com/showthread.php?t=265877
- Prospects should "almost never" go for marginal upgrades "except when in the thick of pennant races." https://forums.ootpdevelopments.com/showthread.php?t=255157
- Counter-evidence that it feels wrong when ignored: clubs 25 games out buying expensive veterans. https://forums.ootpdevelopments.com/showthread.php?p=4717954
- Buyer / seller / on-the-fence classification (not the official forum). https://www.operationsports.com/out-of-the-park-baseball-27-is-overhauling-trade-ai-to-deliver-more-realistic-deadline-deals/

**3. Years of control and contract surplus. Our game: HAS the core; lacks the rental discount, the arbitration clock and walk-year logic.**
- Control is the first question asked: "It makes less sense to spend the asset we have six seasons of control over if we're only getting something back for a limited window." https://forums.ootpdevelopments.com/showthread.php?p=4937258
- Pending free agents are worth less than owners think; such a deal is a salary dump or a prospect grab. https://forums.ootpdevelopments.com/showthread.php?p=4668109
- "A short term rental free agent should not have 100% value but some reduced amount in a trade." https://forums.ootpdevelopments.com/showthread.php?p=5250691
- Arbitration clock: "Trade any player that will be up for arbitration soon." https://forums.ootpdevelopments.com/showthread.php?t=209357 *
- Contract screens both ways: some players are "too good value to be tradeable for anything I want to give up." https://forums.ootpdevelopments.com/showthread.php?t=228219
- Developers are still tuning how expiring contracts and salary retention are valued. https://forums.ootpdevelopments.com/showthread.php?t=370150

**4. Talent as a scout sees it, and how wrong the scout may be. Our game: PARTLY (regresses thin track records; lacks "the other club sees him differently").**
- Official: value is a weighted blend of perceived ratings and the last three seasons of stats. https://manuals.ootpdevelopments.com/index.php?man=ootp24&page=ai_options
- The biggest factor in a refusal is that the other club's scout sees the player differently (developer; attribution inferred). https://forums.ootpdevelopments.com/showthread.php?t=301102 *
- The error to avoid: pricing a prospect at "the absolute best the prospect could reasonably develop into." https://forums.ootpdevelopments.com/showthread.php?t=301798
- Recent form versus underlying talent: contenders might weight current-season stats more near the deadline. https://forums.ootpdevelopments.com/showthread.php?p=5035082

**5. Age and decline, by role. Our game: HAS an age curve; lacks role-specific cliffs.**
- "Anything past 30-32 for a batter is sketchy"; about 30-32 for starters and 33-35 for relievers. https://forums.ootpdevelopments.com/showthread.php?t=228219
- A 25-year-old for a couple of prospects is believable; a 35-year-old star with a hefty salary for star prospects is not. https://forums.ootpdevelopments.com/showthread.php?p=3885057 *
- Dissent: flipping everyone at peak shortens your own window. https://forums.ootpdevelopments.com/showthread.php?t=291577 *

**6. Payroll room and bad contracts. Our game: PARTLY (has salary; lacks budget pressure, negative value and retained money).**
- An overpaid player has negative value; to move him you "have to include a couple good prospects if you don't want to eat contract", or swap bad contract for bad contract. https://forums.ootpdevelopments.com/showthread.php?t=301860
- A named reason a club says no: he "can't add that much salary." https://forums.ootpdevelopments.com/showthread.php?p=4848683
- Standings, budget, owner goals and the club's own scout are the listed inputs. https://forums.ootpdevelopments.com/showthread.php?t=280020

**7. Position and role value. Our game: MISSING.**
- Up-the-middle players are scarce; "you probably have ten 1B who can hit 35 HR." https://forums.ootpdevelopments.com/showthread.php?t=279732 *
- Defensive ratings "matter a ton, especially for catchers" (developer). https://forums.ootpdevelopments.com/showthread.php?t=252162
- Relievers: only an established closer brings a real return. https://forums.ootpdevelopments.com/showthread.php?t=265160
- Buying a reliever who is going well is "buying at the top of the market." https://forums.ootpdevelopments.com/showthread.php?t=267526

**8. Risk discounts: distance, pitcher attrition, injury. Our game: PARTLY (one generic "risk").**
- "Prospects are a crapshoot." https://forums.ootpdevelopments.com/showthread.php?t=274623
- One member would deal mainly because the piece going out is a low-minors pitcher and the return is a position player. https://forums.ootpdevelopments.com/showthread.php?p=4937258
- "Never depend on an injury-prone player." https://forums.ootpdevelopments.com/showthread.php?p=4053663 *

**9. Roster mechanics: options, 40-man, Rule 5, logjams. Our game: MISSING.**
- Blocked players stay in Triple-A "until they're out of options and/or I need 40-man roster space", then go for whatever is available. https://forums.ootpdevelopments.com/showthread.php?t=281262
- Why would anyone pay for "a AAAA player with no options"? https://forums.ootpdevelopments.com/showthread.php?t=357136 *
- Trade those not in your plans and "let the other teams deal with the rule 5 issues." https://forums.ootpdevelopments.com/showthread.php?p=3611852 *
- "Don't be a prospect hugger!" A "black hole of a position" elsewhere is what the surplus is for. https://forums.ootpdevelopments.com/showthread.php?t=269132

**10. Package shape: consolidation versus quantity. Our game: MISSING.**
- Two 3.5-star prospects for one 5-star, because those are "the special players at the end of the bell curve." https://forums.ootpdevelopments.com/showthread.php?t=288708
- The reverse failure: near-zero-value players stacked until they buy a star. https://forums.ootpdevelopments.com/showthread.php?t=201366

**11. Fairness from both sides. Our game: MISSING.**
- The reverse test: a trade that would be refused with the sides swapped should not be accepted. https://forums.ootpdevelopments.com/showthread.php?t=255157

**12. Soft and hidden factors: owner goals, GM temperament, clubhouse. Our game: MISSING, and lowest priority.**
- Some odd-looking deals trace to factors the user cannot see. https://forums.ootpdevelopments.com/showthread.php?t=280020
- Official: individual GM preferences and a trade reputation sit on top of the global settings. https://manuals.ootpdevelopments.com/index.php?man=ootp24&page=AI_Settings

---

## 2. Team needs, strengths and weaknesses

### How OOTP shows them

- **Positional flags.** Each club carries "weakness" / "slight weakness" flags by position, and the AI shops to fix them. https://forums.ootpdevelopments.com/showthread.php?t=201366
- **Colour-coded chart on the trade screen.** Selecting the other club lists its weaknesses; users describe "red is a need, green means good at the position", with S and P marking starters and prospects. One veteran warns the indicator "can get confused more easily than you".
  - https://forums.ootpdevelopments.com/showthread.php?t=291889
  - https://forums.ootpdevelopments.com/showthread.php?t=291710
  - https://forums.ootpdevelopments.com/showthread.php?p=4217789
  - https://forums.ootpdevelopments.com/showthread.php?p=4071793
- **Position overview chart** on the "Meet the Team" tab, plus a league report, "Positional Strength by Position", with every club side by side. https://forums.ootpdevelopments.com/showthread.php?p=4201002
- **Positional Strength Overview report** (seen on a community league site, not the official forum): one row per position from Catchers to Closers; columns for top player, team ranking, top prospect, organizational ranking and overall ranking; values are ordinals such as "18th". https://statsplus.net/fod/reports/news/html/teams/team_11_positional_strength_overview.html
- **Team Needs screen.** The user declares needs so other clubs know them; a need can be a type (for example, no older than 23 with good potential), not only a position.
  - https://manuals.ootpdevelopments.com/index.php?man=ootp19&page=team_needs
  - https://forums.ootpdevelopments.com/showthread.php?t=291710
- **Stance label.** Neutral / Win Now / Rebuilding / Build a Dynasty; in OOTP 27, buyer / seller / on the fence (the second is not from the official forum).
  - https://forums.ootpdevelopments.com/showthread.php?p=4188771
  - https://www.operationsports.com/out-of-the-park-baseball-27-is-overhauling-trade-ai-to-deliver-more-realistic-deadline-deals/
- **Owner goals worded as needs:** "Upgrade 2nd base", "Acquire a Power Hitter". https://forums.ootpdevelopments.com/showthread.php?t=277759
- **Rank against the league.** Players read strengths off how the club ranks in team stats. https://forums.ootpdevelopments.com/showthread.php?p=4201002
- **Community write-up form** (not the official forum): "Strengths: Rotation, Lineup. Weaknesses: Bullpen Depth". https://statsplus.net/cba/home/?p=602
- **Needs are recomputed after every move:** a club that needed a second baseman trades for one and now needs an outfielder and a third baseman. https://forums.ootpdevelopments.com/showthread.php?p=268071
- **A gap players notice:** a thread asks for "a quick synopsis of my team's needs" and gets no real answer. https://forums.ootpdevelopments.com/showthread.php?p=4209341

### Three proposals for a phone-sized question (all Inference, each built on the sources named)

**A. The position strip.**
- One row of eleven chips: C 1B 2B 3B SS LF CF RF DH SP RP.
- Each chip is marked hole, fine or strength; the positions this deal touches are outlined.
- A small pip marks a position where a near-ready prospect is waiting.
- After the answer, the strip redraws to show the roster after the deal, so a newly opened hole is visible.
- Built on the red/green trade-screen chart with S and P marks (https://forums.ootpdevelopments.com/showthread.php?t=291710) and the before-and-after lesson (https://forums.ootpdevelopments.com/showthread.php?p=268071).
- Use a shape or letter as well as colour, since colour alone fails some readers.
- Data: production by position for the club before the deal, ranked against the league; the top prospect's position and level.

**B. The one-line club sheet.**
- A stance tag plus two facts in the preview-writer's form, each backed by a rank.
- Illustrative: "Buyer, 3 games up. Strong: rotation (4th). Weak: bullpen (27th), catcher (26th)."
- Built on the "Strengths / Weaknesses" write-up form (https://statsplus.net/cba/home/?p=602), the ordinal report (https://statsplus.net/fod/reports/news/html/teams/team_11_positional_strength_overview.html) and the demand that a motive be tied to a checkable fact such as a team ranked 28th in home runs (https://forums.ootpdevelopments.com/showthread.php?t=225909).
- Optional extra line in the owner's voice, "Owner wants: upgrade second base" (https://forums.ootpdevelopments.com/showthread.php?t=277759).
- Data: league ranks for lineup, rotation, bullpen and defence, plus position ranks; standings on the deal date.

**C. The depth card for the positions in the deal only.**
- For each position the trade touches, three anonymous lines: who starts now, who is next, who is on the injured list and when he returns.
- Then one line for after the deal: "after: he starts, the incumbent goes to the bench."
- Built on the request that logic compare the depth chart and lineup before and after (https://forums.ootpdevelopments.com/showthread.php?p=5126554 *), the injured-list rule (https://forums.ootpdevelopments.com/showthread.php?t=255157) and blocked prospects (https://forums.ootpdevelopments.com/showthread.php?t=281262).
- Data: depth chart and injured list on the deal date; the next prospect at the position.

**Caution (Inference).** In a blind game, exact ranks plus a season could identify the club; coarse bands ("bottom five") may be safer than exact ordinals.

---

## 3. A menu of reasons

- Direction: F = for the deal, A = against, E = either.
- "Needs" is the data the reason requires.
- Sentences are mine, in forum vocabulary; the source is the thread the idea rests on.

### Timing and window
1. "We're in it. This is the year to spend prospects." (F) Needs: standings and playoff odds on the deal date. https://forums.ootpdevelopments.com/showthread.php?t=260895 *
2. "We're not winning with him anyway." (F for selling) Needs: playoff odds, his remaining control. https://forums.ootpdevelopments.com/showthread.php?p=4649501
3. "He won't be here when we're good." (F for selling) Needs: his age and control against a projected contention year. https://forums.ootpdevelopments.com/showthread.php?t=315325 *
4. "We're on the fence. I won't pay a buyer's price from the bubble." (A) Needs: playoff odds in a middle band. https://www.operationsports.com/out-of-the-park-baseball-27-is-overhauling-trade-ai-to-deliver-more-realistic-deadline-deals/ (not the official forum)
5. "It's a marginal upgrade, and we aren't in a race." (A) Needs: incoming player against the incumbent; playoff odds. https://forums.ootpdevelopments.com/showthread.php?t=255157
6. "In a pennant race, what he's doing right now counts for more." (F) Needs: current-season line against his baseline; deal date. https://forums.ootpdevelopments.com/showthread.php?p=5035082
7. "It's too early to know what we are." (A) Needs: games played at the deal date. https://forums.ootpdevelopments.com/showthread.php?p=5250691
8. "Sell, but not everything at once; bad is fine, historically bad is not." (A) Needs: how many regulars are already gone. https://forums.ootpdevelopments.com/showthread.php?t=337646

### Need and surplus
9. "He fills our biggest hole." (F) Needs: our rank at his position. https://forums.ootpdevelopments.com/showthread.php?t=228219
10. "We already have a good one there." (A) Needs: the incumbent's quality. https://forums.ootpdevelopments.com/showthread.php?t=292425
11. "We're dealing from surplus; we have three of these." (F) Needs: depth count at the position, upper minors included. https://forums.ootpdevelopments.com/showthread.php?t=269132
12. "This fills one hole and opens another." (A) Needs: depth behind the player going out. https://forums.ootpdevelopments.com/showthread.php?p=268071
13. "Our regular is back from the injured list in a month; this guy ends up on the bench." (A) Needs: injured list and return dates. https://forums.ootpdevelopments.com/showthread.php?t=255157
14. "He's blocked here. Use him to get something we can play." (F) Needs: the incumbent's control; the prospect's level. https://forums.ootpdevelopments.com/showthread.php?t=218175 *
15. "They need exactly this, and a club with a hole pays more." (F for selling) Needs: the partner's need at the position. https://forums.ootpdevelopments.com/showthread.php?p=90379
16. "He'd be a backup here. Depth is only worth what it changes in the lineup." (A) Needs: his projected role after the deal. https://forums.ootpdevelopments.com/showthread.php?p=5122606 *
17. "You don't trade your one decent starter for a bat." (A) Needs: rotation depth. https://forums.ootpdevelopments.com/showthread.php?p=5129352 *
18. "Flip the veteran at peak value and give the kid the job." (F) Needs: a ready prospect at the same position. https://forums.ootpdevelopments.com/showthread.php?t=281262

### Talent and upside
19. "The star is the prize. I'll give two good ones for one great one." (F) Needs: quality tier of each piece. https://forums.ootpdevelopments.com/showthread.php?t=288708
20. "That's quantity for quality: three who don't start for one who does." (A) Needs: the role of each piece coming back. https://forums.ootpdevelopments.com/showthread.php?t=242485 *
21. "Don't price the kid at his ceiling." (A) Needs: prospect rank, level, and historical hit rates for that tier. https://forums.ootpdevelopments.com/showthread.php?t=301798
22. "Career year. Sell high." (F for selling) Needs: this season against a three-year baseline. https://forums.ootpdevelopments.com/showthread.php?p=5035082
23. "Down year, same talent. Buy low." (F) Needs: the same baseline; health. https://forums.ootpdevelopments.com/showthread.php?p=5035082
24. "An up-the-middle glove is hard to find." (F) Needs: position and defensive value. https://forums.ootpdevelopments.com/showthread.php?t=279732 *
25. "A bat-only corner guy is the easiest thing in the game to replace." (A) Needs: position, defensive value, replacement cost. https://forums.ootpdevelopments.com/showthread.php?t=279732 *
26. "The other club knows him better than my scout does." (A) Needs: a confidence level on the scouting line. https://forums.ootpdevelopments.com/showthread.php?t=301102 *

### Age and decline
27. "Hitters past 30 to 32 are sketchy." (A) Needs: age, position. https://forums.ootpdevelopments.com/showthread.php?t=228219
28. "Move him a year early, before he falls apart and loses value." (F for selling) Needs: age; a trend line. https://forums.ootpdevelopments.com/showthread.php?t=315325 *
29. "One or two good years left and a big salary is not worth star prospects." (A) Needs: age, salary, the prospects' rank. https://forums.ootpdevelopments.com/showthread.php?p=3885057 *
30. "He's 25. That's the age you pay for." (F) Needs: age; years of control. https://forums.ootpdevelopments.com/showthread.php?p=3885057 *
31. "Selling everyone at 30 shortens our own window." (A against selling) Needs: age; our stance. https://forums.ootpdevelopments.com/showthread.php?t=291577 *

### Money and control
32. "I'm not spending six years of control on a short window." (A) Needs: control years on both sides. https://forums.ootpdevelopments.com/showthread.php?p=4937258
33. "He's a rental. Pay rental prices." (E) Needs: contract end date; the price asked. https://forums.ootpdevelopments.com/showthread.php?p=4668109
34. "He walks for nothing this fall. Get something now." (F for selling) Needs: contract end; our odds. https://note.com/shibakarejizou/n/n467f4e93ac2a?hl=en (not the official forum)
35. "He won't sign an extension, so his value is never going to be higher." (F for selling) Needs: extension status, which is rarely knowable for historical deals. https://forums.ootpdevelopments.com/showthread.php?p=4288102
36. "Arbitration is about to make him expensive." (F for selling) Needs: service time; projected raise. https://forums.ootpdevelopments.com/showthread.php?t=209357 *
37. "Cheap, controlled and producing. That's who you keep." (A against selling) Needs: salary against production; control. https://forums.ootpdevelopments.com/showthread.php?t=228219
38. "This is a salary dump. We're buying a prospect with payroll room." (F) Needs: money owed; our budget room. https://forums.ootpdevelopments.com/showthread.php?t=301860
39. "That contract is under water. Nobody takes it unless we eat money or attach a prospect." (E) Needs: money owed against expected production; cash retained. https://forums.ootpdevelopments.com/showthread.php?t=301860
40. "We can't add that much salary." (A) Needs: payroll against budget. https://forums.ootpdevelopments.com/showthread.php?p=4848683
41. "Don't take on the problem the other club is dumping." (A) Needs: why the other club is selling. https://note.com/shibakarejizou/n/n467f4e93ac2a?hl=en (not the official forum)

### Risk
42. "Prospects are a crapshoot." (E) Needs: prospect tier and hit rates. https://forums.ootpdevelopments.com/showthread.php?t=274623
43. "A pitcher in the low minors is a long way from helping anyone." (E) Needs: level; pitcher or hitter. https://forums.ootpdevelopments.com/showthread.php?p=4937258
44. "Never depend on an injury-prone player." (A) Needs: injury history; backup at the position. https://forums.ootpdevelopments.com/showthread.php?p=4053663 *
45. "Buying a hot reliever is buying at the top of the market." (A) Needs: role; a multi-year line. https://forums.ootpdevelopments.com/showthread.php?t=267526
46. "Only an established closer is worth a real return." (E) Needs: role and track-record length. https://forums.ootpdevelopments.com/showthread.php?t=265160
47. "Would I take the other side of this deal?" (E) Needs: nothing new; both sides shown evenly. https://forums.ootpdevelopments.com/showthread.php?t=255157

### Roster mechanics
48. "He's out of options. We lose him on waivers anyway." (F for selling) Needs: option status. https://forums.ootpdevelopments.com/showthread.php?t=281262
49. "We need the 40-man spot." (F) Needs: 40-man count. https://forums.ootpdevelopments.com/showthread.php?p=3631795
50. "Move him before the Rule 5 draft takes him for nothing." (F) Needs: Rule 5 eligibility; 40-man count. https://forums.ootpdevelopments.com/showthread.php?p=3611852 *
51. "A Quad-A player with no options has no value." (A) Needs: option status; major-league record. https://forums.ootpdevelopments.com/showthread.php?t=357136 *
52. "There's a logjam, and somebody has to go." (F) Needs: players per position against available at-bats. https://forums.ootpdevelopments.com/showthread.php?t=365905
53. "He expects to start. Here he'd platoon." (A) Needs: role before and after; flavour only. https://manuals.ootpdevelopments.com/index.php?man=ootp24&page=player_morale

### Using the menu (Inference)
- Show four or five reasons per question, chosen by which facts are live in that deal, with one tempting but wrong one (for example "his age" when the deal is about a hole).
- Every reason offered should point at a fact visible on the screen.
- Free-agent signings can use reasons 5, 9, 10, 13, 16, 27, 29, 40, 44 and 45.
- Rule 5 questions can use 43, 49, 50 and 51.

---

## 4. Wording

### Player descriptions

- **Role label plus the one thing that decides it.** A fan-shared report placed a pitcher between back-end starter and long relief and named the swing factors as "the separators between back-end starter and long-relief outcomes." https://forums.ootpdevelopments.com/showthread.php?p=5229483 *
- **Short labels fans asked for:** "plus power", "middle of the lineup bat". https://forums.ootpdevelopments.com/showthread.php?t=229378
- **The verdict must name the tool that carries the value.** A summary driven by overall rating called a glove-and-speed player an outstanding hitter. https://forums.ootpdevelopments.com/showthread.php?p=4416856 *
- **One vivid line beats three flat ones:** "He swings at everything including pickoffs." https://forums.ootpdevelopments.com/showthread.php?t=266331
- **Say how sure the scout is.** Official: scouts are "much more likely to be inaccurate when determining potential for younger players." https://manuals.ootpdevelopments.com/index.php?man=ootp13&page=helpx_scouting
- **Risk vocabulary:** higher ceiling and lower floor; a raw high schooler is "basically a lottery ticket." https://forums.ootpdevelopments.com/showthread.php?t=307385 *
- **Scale words:** 20 poor, 30 bad, 40 below average, 50 average, 60 good, 70 great, 80 elite. https://forums.ootpdevelopments.com/showthread.php?t=312693 *
  - Developers add: "We've never really treated 50 as the true MLB level average in OOTP." https://forums.ootpdevelopments.com/showthread.php?t=330539
- **Durability ladder:** Ironman, Durable, Normal, Fragile, Wrecked; users complain the label says little about games actually missed. https://forums.ootpdevelopments.com/showthread.php?p=4766119
- **Clubhouse tags** exist (Captain, Sparkplug, Prankster). https://forums.ootpdevelopments.com/showthread.php?p=4727220
  - Inference: our cards describe real people, so invented personality tags would be fabrication; skip them unless sourced.
- **A recipe used on the forum:** write as a scouting director, describe ratings in prose, back each claim with a stat, then human-edit. https://forums.ootpdevelopments.com/showthread.php?p=5017697
- **Illustrative card line (mine):** "Glove-first shortstop, 26. The defence carries him; the bat is below average. Four cheap years left."

### Explaining the logic of a deal

- **Tie the motive to a checkable fact.** The stock story is a club "looking to bolster their lineup with power"; the poster's fix is a team ranked 28th in home runs getting a bat. https://forums.ootpdevelopments.com/showthread.php?t=225909
- **Write from each club's needs:** "Why can't BNN reporters produce stories based on teams needs?" https://forums.ootpdevelopments.com/showthread.php?t=305630
- **Plain need statements users wish the game printed:** "actively looking for a SP", "looking for a speedy CF". https://forums.ootpdevelopments.com/showthread.php?t=291710
- **Hedged assistant-GM voice:** "While this may not improve us much..." https://forums.ootpdevelopments.com/showthread.php?t=280145 *
- **A verdict ladder in the other GM's voice:** "a very bad deal for us", negotiations "way off", "we'd have a deal". https://forums.ootpdevelopments.com/showthread.php?p=4966279
- **Build explanations from conditional variants.** OOTP news text uses triggers, conditions and required data, with several variants picked at random. https://forums.ootpdevelopments.com/showthread.php?t=219620
  - Inference: a sentence should appear only when its fact exists for that deal.
- **Plain reveal line, with no motive:** "traded 20-year old minor league RF ... getting 25-year old minor league 1B ... in return". https://forums.ootpdevelopments.com/showthread.php?t=308918&page=31 *
- **Proposed skeleton (Inference):** stance fact, then need or surplus fact, then the price in control and money, then the risk discount, then the verdict, with each clause pointing at a number on the card.
- **Illustrative explanation (mine):** "You were three games up with a bottom-five bullpen. The price was a Double-A arm years away, for two months of a closer. A rental price for a real hole in a race is defensible. 'His age' missed it; the hole was the reason."

---

## 5. Pitfalls

- **Ignoring need.** Acquiring at a position already stocked and paid for. https://forums.ootpdevelopments.com/showthread.php?t=338787 *
- **Over-weighting need.** One poster sees "somewhat too much emphasis on need as opposed to value"; another says the AI "has no plan or idea of what it is trying to accomplish" beyond positional weaknesses. Need should adjust the verdict, not replace value.
  - https://forums.ootpdevelopments.com/showthread.php?p=5126554 *
  - https://forums.ootpdevelopments.com/showthread.php?p=5216222 *
- **Fixing one hole by opening another.** https://forums.ootpdevelopments.com/showthread.php?p=268071
- **Quantity for quality.** Adding minor leaguers flips a refusal to acceptance; "if you can do this it is a bug in the AI." https://forums.ootpdevelopments.com/showthread.php?p=2147683
- **Asymmetry.** The AI offered a two-for-one it would refuse if proposed to it. https://forums.ootpdevelopments.com/showthread.php?t=352487
- **Rentals at full price,** and sellers attaching a top-100 prospect to a veteran rental. https://forums.ootpdevelopments.com/showthread.php?t=365431
- **A stance label that does not track reality:** "win now" clubs with bad records, a "rebuilding" club winning 90. https://forums.ootpdevelopments.com/showthread.php?t=255016 *
- **Prospects for bench players and relievers,** with a sense that the future is not considered at all. https://forums.ootpdevelopments.com/showthread.php?t=345497
- **Forgetting who is injured.** https://forums.ootpdevelopments.com/showthread.php?t=255157
- **Fixed values that ignore context:** "hard coded concepts of value" that do not respond to demand at a position. https://forums.ootpdevelopments.com/showthread.php?t=274377 *
- **Hidden factors.** Deals look arbitrary when the grader uses facts the player cannot see. https://forums.ootpdevelopments.com/showthread.php?t=280020
  - Inference: grade only on what the card shows.
- **Verdict contradicts detail.** "Above average hitter", then below-average contact on the next line; a developer confirmed mismatched lines after a rewrite.
  - https://forums.ootpdevelopments.com/showthread.php?t=254114
  - https://forums.ootpdevelopments.com/showthread.php?t=297558
- **Treating a scouting line as truth** (not the official forum): "trading a real prospect for a mirage." https://earlyguides.com/out-of-the-park-baseball-26/tips
- **Stock labels overused:** everyone is "some version of organisational depth." https://forums.ootpdevelopments.com/showthread.php?t=283450 *
- **Bad-contract arithmetic.** Players read as negative value even with 100% of salary retained. https://forums.ootpdevelopments.com/showthread.php?p=4660187
- **Hard-coding contested claims.** The community is split by version on prospects and relievers; one staff-adjacent view is that draft picks ran too high.
  - https://forums.ootpdevelopments.com/showthread.php?t=356006
  - https://forums.ootpdevelopments.com/showthread.php?t=265160
  - https://forums.ootpdevelopments.com/showthread.php?t=246704
- **Our own exposure (Inference).** If one reason is right most days, players learn to pick it without reading, which is our version of the stacking exploit. Rotate which factor is decisive.

---

## 6. Other ideas worth stealing

### Decision types
- **Choose the return.** Shop a Player offers a single player, a multi-player package or a prospect package; the question becomes "which return fits this club?" https://manuals.ootpdevelopments.com/index.php?man=ootp23&page=shop_player
- **Make this work.** "What would it take to make this trade work?" The player picks the one addition that balances a deal. https://manuals.ootpdevelopments.com/index.php?man=ootp19&page=negotiating_trades
- **Buy, sell or hold** at the deadline (not the official forum). https://www.operationsports.com/out-of-the-park-baseball-27-is-overhauling-trade-ai-to-deliver-more-realistic-deadline-deals/
- **Two walk-year stars, keep one.** https://forums.ootpdevelopments.com/showthread.php?p=5224550 *
- **Eat money or attach a prospect** to move a bad contract. https://forums.ootpdevelopments.com/showthread.php?t=301860
- **Tag three players** as Untouchable, Available or On the Block. https://manuals.ootpdevelopments.com/index.php?man=ootp23&page=player_trade_status_1
- **Swap chairs.** After answering, ask "you are the other GM now; still do it?" https://forums.ootpdevelopments.com/showthread.php?t=255157
- **Sign to flip.** Cheap short free-agent deals "that you can flip at the deadline." https://forums.ootpdevelopments.com/showthread.php?t=337646
- **Decide what you are shopping for first** (not the official forum; third-party mirror of an r/OOTP guide). https://redlib.ssps.io/r/OOTP/comments/5lzcfz/ootp_user_guide

### Feedback loops
- **A GM profile.** OOTP's Favor Veterans (-5) to Favor Prospects (+5) scale could describe the player's own tendency after a few weeks (Inference from https://manuals.ootpdevelopments.com/index.php?man=ootp24&page=AI_Settings).
- **Reputation.** OOTP adjusts offers by your trade history; ours could be a streak-style standing with the league (Inference, same page).
- **Hard mode.** OOTP's removes the other GM's feedback; ours could hide the position strip or the hints (Inference, same page).
- **A model number as a check, not the verdict.** A fan-built surplus-value calculator is "not meant to be a golden hammer." https://forums.ootpdevelopments.com/showthread.php?t=329246

### Job security
- **Thin.** The only material is owner goals ("Win the championship", "Acquire an All Star", trim payroll), which follow the owner's profit-versus-winning leaning and which many players switch off as window dressing. https://forums.ootpdevelopments.com/showthread.php?p=4989495 *
- Nothing was found on how OOTP fires a GM.
- Inference: a daily owner note that changes the right answer ("trim payroll" today) is better supported than a firing meter.

### Scouting uncertainty
- **Two scouts who disagree.** A scout who favours power grades a power prospect higher; one who favours speed, lower. https://manuals.ootpdevelopments.com/index.php?man=ootp20&page=helpx_scouting
- **Wider error for the young and for other clubs' players.** Accuracy depends on age, times scouted and whether he is in your organisation. https://manuals.ootpdevelopments.com/index.php?man=ootp21&page=scouting_players
- **Breakout hunters.** "A scout who favors tools may not be as precise at projecting most players, but are more likely to find a potential breakout star." https://forums.ootpdevelopments.com/showthread.php?t=363170
- **Explaining real deals that looked odd:** the other club may have rated your 68 as an 80. https://forums.ootpdevelopments.com/showthread.php?t=301102 *

---

## If we only build three things (Inference)

1. Show need and surplus on every trade question (proposal A or B) and let it move the grade, bounded so it adjusts value and never replaces it.
2. Replace the five reasons with a per-deal selection from the menu above, each tied to a fact on the card.
3. Rewrite explanations to the skeleton in section 4, so every sentence cites a number the player was shown.
