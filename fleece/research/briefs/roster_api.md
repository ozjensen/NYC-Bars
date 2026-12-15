# Depth charts (pipeline/roster.py): what the grade stage needs to know

## THE LEAD'S RULINGS ON THE FIXER'S OPEN POINTS (15 December; these are decided)
- off_position = 0.96 (refitted) is ACCEPTED. Do not change it.
- The layer's own calendar (roster.season_point) and its dated starting lineups (who started the club's games before
  the date, from the daily game logs) are ACCEPTED. They read only games dated before the decision day.
- The grade keeps seasons.py and projection.py as they are. In-season decisions of 1994, and of 1981 before play
  resumed, are kept out by the pool rule in your brief. Do not switch the grade to roster.mover_projection().
- squeeze (lineup 0.70, pitchers 0) and in_season_share (0.50) are read from constants.json. Use what marginal()
  returns; never apply a second discount.
- Names: print a chart name only if its "printable" field is true. In season, never name the pitcher a newcomer
  "displaces" (those names follow projection order and are soft); say which place in the rotation he takes.
- A flag with held set (a weakness withheld because the club has a better man of its own for the spot, a strength
  withheld because the man is out of position, a debutant holding the spot) is NOT a strength or weakness for any
  purpose. A flag with soft=True (every in-season flag) may be shown, quietly, and may be used in a reason only
  together with the rank it rests on.
- What the layer found about SIZE: roster fit moves a trade side by more than half a win about one time in ten,
  and the measured squeeze for hitters does not exclude zero. So in most questions "need" will not be the hinge,
  and that is the honest answer. It matters most when a club deals from a strength (Simmons, December 1980: -1.02
  wins the old way, about -0.2 through the chart) or fills its worst spot. Report how often need is the key input
  and how often it is in the top two; the day builder will want at least one such question a day where one exists.
- After any `python -m pipeline.fit`, run `python -m pipeline.roster_fit` (the roster constants live in the same
  file). Say so in the rebuild notes you write.

## THE FIXER'S FINAL REPORT (15 December)

## summary

Every blocker and major defect from the review has been handled, and so have all the cheap minor ones. The work was done in two sittings. An earlier fixer was cut off after finishing the code, the tests, the study and the refit; its record is /tmp/claude-0/s/458394714326/scratchpad/roster/fix/PROGRESS.md. In this sitting I checked that nothing upstream had changed since that refit (no newer projection.py, players.py, seasons.py or sources.py; constants.json unchanged). I then reran the full suite: tests/test_roster.py, 72 passed in 160 s (/tmp/claude-0/s/458394714326/scratchpad/roster/fix/pytest_final3.out). No git command was run, and no forbidden file was edited.

**Order of the last run:** python research/roster.py --save, then python -m pipeline.roster_fit (constants.json came out byte-identical after the refit), then pytest.
- In that run one test failed. It had hard-coded a blend gap written when the squeeze was 1.0. The test was fixed (roster.py was not touched) and the suite now passes in full.
- The reviewer's named cases were rerun: as tests (test_the_reviews_flag_cases and others), as a table in section 0 of research/roster.md, and through the reviewer's own face.py (/tmp/claude-0/s/458394714326/scratchpad/roster/fix/face_rerun.log).

**The earlier fixer went beyond the lead's list in three ways. I kept all three; each is tested and each is your call:**
1. **Its own calendar.** roster.season_point() is built only from games played before the date, so it cannot know about a strike that has not happened yet.
2. **Dated starting lineups.** In season the chart reads the starting lineups of games played before the date, from the Retrosheet game logs, which are daily. This is how Mays (1974), Sid Fernandez (1998) and Hundley (1998) come out "idle". It reads who started, never how well anyone played.
3. **A refitted off-position discount: 0.96, not 0.85.** This is a departure from decision 3(c), which said to keep 0.85. The reason: with the new stay-at-home margin in place, 0.96 is the discount that reproduces itself in the data (section 3e). With 0.85 assumed, the men dealt off position delivered 0.988 of a man at his own position. Moves up the defensive spectrum to a position the man has not played are forbidden, as decided. If you want 0.85, change constants.json and rerun the study and the fit (about 10 minutes).

Files: /home/user/NYC-Bars/fleece/pipeline/roster.py, /home/user/NYC-Bars/fleece/pipeline/roster_fit.py, /home/user/NYC-Bars/fleece/pipeline/constants.json (keys roster and _roster_report only), /home/user/NYC-Bars/fleece/tests/test_roster.py, /home/user/NYC-Bars/fleece/research/roster.py, /home/user/NYC-Bars/fleece/research/roster.md. Backups of earlier versions are under /tmp/claude-0/s/458394714326/scratchpad/roster/fix/.

## defects_handled

[
 "BLOCKER, strike calendar (decision 1). Not fixed in seasons.py or projection.py, as decided. The module docstring and research/roster.md (sections 0, 7a and 8) say plainly that the grade's own in-season numbers for 1981 before play resumed, and for all of in-season 1994, know about the strike, and that the pool stage keeps those decisions out. Every fitted constant comes from Opening Day charts and winter moves, 1969-2019; the report says so. Extra beyond the decision: roster.season_point() estimates games still to come from earlier seasons, so the chart's own calendar cannot know a strike. On 20 July 1994 it puts 42.1% of the season still to come; the pipeline's calendar says 16.9%. roster.mover_projection() offers the grade a mover's projection on this calendar. Tests: test_a_strike_that_had_not_happened_is_unknown, test_the_calendar_reads_no_game_on_or_after_the_date, test_a_season_is_never_called_over_while_games_remain, test_strike_season_charts_survive_a_wrecked_future, test_the_time_machine_can_see_a_calendar_that_peeks.",
 "MAJOR, this-season debutants (decision 2). On an in-season chart a man with no big-league game before the season holds no place and adds nothing. He is listed in DepthChart.debutants with the flag 'debuted this season' and printable False. He is never first string and never named as displaced or next up. A flag at a position where he has been starting is withheld (HELD_DEBUTANT). No season-total row of the season in progress is read for anyone except a mover's own finished stint. The docstring is corrected. The time machine now scrambles those rows and gets 0 changes (test_a_debutants_role_is_never_read_from_his_season_row, test_a_debutant_holds_no_place_..., test_mid_season_charts_survive_a_wrecked_future). Example: Seattle, 1 July 2001. Ichiro is a debutant on no card; right field's flag is withheld.",
 "MAJOR, flags and names (decision 3). (a) A man stays at the position he played most last season unless moving him gains more than home_margin = 0.75 wins. This margin is fitted: it is the best out of sample among 0 to 2.0. With it, 7.4% of first-string men are off their own position, against 18.9% with no margin (section 2e). (b) WEAKNESS is shown only if the club's best man for that position, wherever the deal put him, would also be in the bottom quarter; otherwise it is withheld as 'better man of his own'. STRENGTH is shown only if the man holding the position has it as his main position, played 20 games there last season, or has been starting there; otherwise it is withheld as 'not his usual position'. Standing.held gives the reason. (c) Pair-specific discounts are not supported by the data: the groups of off-position men are in the dozens and differ by less than their error bars (section 2f). So there is one discount, refitted to 0.96 (see the summary for this departure from 0.85), and the SPECTRUM table forbids moves up the spectrum to positions the man has not played. Reviewer's cases, all in test_the_reviews_flag_cases. Cubs, 1 July 1969: Williams in RF; LF (Willie Smith) has no weakness flag (withheld). Blue Jays, 27 Aug 1992: Olerud at 1B, rank 6 of 14, no flag. Braves, 18 July 1993: Justice in RF; 1B is held by Bream, rank 10 of 14, not a strength; McGriff takes 1B from Bream and 1B moves from rank 10 to 5.",
 "MAJOR, idle and retired men (decision 4). The real-time floor is set from the data (section 1g): 50 plate appearances or 20 innings last season; for men of 40 and over, 200 plate appearances or 60 innings. Below the floor a hitter counts with the end of the bench and a starter queues behind every starter above it. Every flag of an in-season chart carries soft=True. Every name a story can print carries printable (in the move, acquired on a dated move, or real time last season) with printable_why. In season the dated lineups also mark as idle a man who has been with the club through its last 20 games without a start. Cases: Mets, 1 July 1974: CF is Don Hahn and Mays is idle on the bench. Houston, 31 July 1998: Johnson displaces Sean Bergman; Fernandez is idle with printable False. Tests: test_out_of_season_a_man_without_real_time_last_season_holds_no_regular_place, test_real_time_last_season_is_the_floor_and_it_is_higher_from_forty, test_a_man_who_has_stopped_playing_is_idle_on_no_card_and_never_named, test_flags_in_season_are_soft_and_names_say_whether_they_can_be_printed. Hundley and Piazza: the report says plainly that no file shows an injury. Because of the dated lineups it does come out right in this case: Hundley had no start in the Mets' last 20 games, so Castillo is the catcher (rank 13 of 16, flag withheld) and Piazza is not docked (old way 3.93, blend 3.90; rank 13 to 2). It would not come out right in the first weeks of an absence, or on a winter chart.",
 "MAJOR, size of the effect (decision 5). The lineup squeeze is the reading that counts both men wherever they played, rounded to 0.05, on the current chart: -0.72 \u00b1 0.93 (95% interval -2.53 to +0.91), so squeeze is 0.70. The reviewer found about -0.65 on the old chart. The report gives the honest range: from 0.29 of the chart's cost (the newcomer's own line, -0.29 \u00b1 0.67) to all of it (the pair for the club, -1.66 \u00b1 0.90). It states that none of the three intervals excludes zero, so the sign is suggested, not established. Pitchers: 'cannot be tested with this design, so pitchers are counted the old way'; rotation and bullpen squeeze stay 0. The optional in-season test was run (section 7e): newcomer's own line with the new club, 478 hitters, -1.39 \u00b1 0.61 (95% interval -2.51 to +0.27). It contains both 0 and -1, so it gives no reason to move away from roster.in_season_share = 0.5, which is reported as a judgment call. Tests: test_in_season_the_fit_is_scaled_by_one_stated_share, test_the_blend_follows_the_fitted_shares.",
 "MAJOR, bare ids (decision 6). In season, a bare id or a Piece without the other club raises ValueError, and the message says what to give. Piece.moving now defaults to None, which means moving: both clubs are needed in season. moving=False must be said explicitly for a what-if and is read from completed seasons only. Henderson, 21 June 1989: with both clubs, 2.99 / 4.58 / 3.92; with moving=False, 2.80 / 4.29 / 3.67. Tests: test_in_season_a_bare_id_is_an_error_and_a_what_if_must_say_so, test_in_season_a_mover_without_both_clubs_is_an_error.",
 "MINOR, unknown club code (decision 7). It raises (test_a_code_that_is_not_a_club_is_an_error).",
 "MINOR, empty expansion clubs (decision 7). A club with fewer than 15 men is not ranked (MIN_MEMBERS_RANKED; HELD_THIN). American League, 20 Oct 1976: 12 clubs ranked; SEA and TOR left out (test_an_expansion_club_with_no_players_is_not_ranked).",
 "MINOR, same-day moves (decision 7). marginal(..., also=[...]) applies the club's earlier moves of the day first. also= takes rows of same_day() or ('in' | 'out', player); earlier_add= and earlier_remove= are the same idea split. same_day(team, date) lists the day's moves. Tests: test_also_applies_the_clubs_other_moves_of_the_day, test_the_clubs_earlier_moves_of_the_same_day_can_be_applied, test_same_day_lists_the_clubs_other_moves_of_the_day.",
 "MINOR, blend outside the range of the other two totals (decision 8). Marginal.units gives, for each unit, the old number, the chart number, the blend and the fit, season by season. Marginal.blend_by_unit is added too. The docstrings and the report say to quote units, never the three totals side by side (test_the_units_breakdown_is_the_thing_to_quote, test_the_blend_is_quoted_unit_by_unit).",
 "MINOR, 'the layer will seldom move a verdict'. This is a note for the next stage, not a defect. It is restated under open issues."
]

## api

Module pipeline/roster.py. It imports only metric, players, projection, seasons and sources. It must never import roster_fit, outcomes or realized.

```
roster.season_point(date: pd.Timestamp) -> Cal
    Cal(season, in_season, frac_left, last_season, played, to_come, scale, opened); property frac_played.
    The calendar from games played before the date only (it does not know a strike in advance).
roster.members(team: str, date: pd.Timestamp) -> list[Member]
    Member(pid, name, how, since, last_played)   # last_played = 0 for a debutant this season
roster.where(pid: str, date: pd.Timestamp) -> str | None          # franchise holding him that morning
roster.chart(team: str, date: pd.Timestamp, consts: dict | None = None) -> DepthChart   # raises on an unknown club code
roster.league(team_or_league: str, date: pd.Timestamp, consts: dict | None = None) -> dict[str, DepthChart]
roster.marginal(team: str, date: pd.Timestamp, add=(), remove=(), consts: dict | None = None,
                earlier_add=(), earlier_remove=(), also=()) -> Marginal
roster.mover_projection(pid: str, date: pd.Timestamp, from_team: str | None, to_team: str | None,
                        consts: dict | None = None) -> list | None    # a mover's projection on this module's calendar
roster.same_day(team: str, date: pd.Timestamp) -> list
    [{pid, name, type, how, from_team, to_team, time, tid, way}]   # never used by a chart; pass as also=
roster.share_at(rc: dict, h: int, in_season: bool = False) -> dict    # squeeze x fade (x in_season_share), by unit
roster.fade_at(rc: dict, h: int) -> dict
roster.franchise(team) ; roster.code_in(fr, season) ; roster.league_of(team, season) ; roster.league_clubs(lg, season)
roster.has_dh(lg, season) ; roster.cache_clear()
@dataclass Piece(pid=None, from_team=None, to_team=None, proj=None, kind=None, pos=None, name=None,
                 control=PROJ_SEASONS (5), moving=None)
```

**What add, remove and also accept**
- A Lahman id, a moves.Asset, a Piece, or a dict of Piece fields.
- A moves.Asset of kind 'ptbnl' is never looked up; it goes to .skipped.
- In season, a mover needs both clubs. marginal() fills in its own club, so give from_team for a man added and to_team for a man removed. A bare id raises ValueError.
- A what-if about a man who did not move (or a free agent signed in season): Piece(pid=..., moving=False). He is read from completed seasons only.
- A prospect: Piece(pid=None, name=..., proj=[w0, w1, w2], kind='H'|'SP'|'RP', pos='SS').
- Years of control: control=n.
- also: rows of same_day() or ('in' | 'out', player), applied before the move.

**DepthChart** (cached and shared: do not mutate)
- Fields: team, franchise, date, season, in_season, frac_left, league, dh, entries, cards, slots, units, games_played, window (0 means lineups were not read), unplaced, debut_recent, alt.
- Slots: C, 1B, 2B, 3B, SS, LF, CF, RF, DH (where the league has one), SP1-SP5, RP. Units: lineup, bench, rotation, bullpen, club.
- .slots[slot] and .units[unit] give Standing(value, rank, of, flag, held, soft).
  - flag: 'strength', 'weakness' or ''.
  - held: the reason a flag was withheld: 'better man of his own', 'not his usual position', 'no record', 'thin roster' or 'a debutant is starting there'.
  - soft: True for every flag of an in-season chart, and for DH, RP, bullpen and bench (SOFT_FLAGS) at any time.
- .strengths, .weaknesses: withheld flags left out.
- .solid_strengths, .solid_weaknesses: soft flags left out too, so they are empty in season.
- .held -> {slot: reason}.
- .debutants -> [{pid, name, flag: 'debuted this season', how, since, starts, printable: False}].
- .men(slot, h=0) -> [(Entry, credited projection)], first string first.
- .card and .cards[h] -> Deployment (with .place(pid)).
- .slot_names.

**Entry**
- Fields: pid, name, kind (H / SP / RP), pos, age, proj, elig, reach, recent (dated starts), idle, rookie, absent, real (real playing time last season), acquired.
- Properties: printable, printable_why.

**Marginal** (every list runs by season h = 0, 1, 2: this season, or the rest of it in season; next; the one after)
- .team, .date, .seasons.
- .old: the old way. .chart: through the chart. .blend: the number to use. .fit = blend - old.
- .by_unit, .old_by_unit, .blend_by_unit: each keyed lineup / rotation / bullpen.
- .share, .fade, .in_season_share (1.0 out of season).
- .units -> {unit: {old, chart, blend, fit, moved, between, seasons: [{season, old, chart, blend, share}]}}. Quote this; never put total_old, total_chart and total_blend side by side.
- .added[i] = {pid, name, pos, age, proj, slot, string, regular, displaces, displaced_to, printable}.
- .removed[i] = {pid, name, pos, age, proj, slot, string, regular, next_up, next_up_from, idle, printable}.
- displaces and next_up = {pid, name, pos, age, proj, recent, idle, rookie, printable, printable_why}. Print a name only if printable is True.
- .skipped, .notes, .before, .after (each ranked against the league that morning), .total_old, .total_chart, .total_blend.

**Stated rule constants** (module level)
- MAX_GAP=1; MIN_MEMBERS_RANKED=15.
- ELIG_SEASONS=3, ELIG_MIN_GAMES=15, ELIG_MIN_SHARE=0.10, HOME_MIN_GAMES=20.
- REAL_PA=50, REAL_OUTS=60, OLD_AGE=40, OLD_REAL_PA=200, OLD_REAL_OUTS=180.
- SPECTRUM (moves down the spectrum only).
- WINDOW=20, MIN_GAMES=10, HOME_STARTS=10, ELIG_STARTS=5, SWING_STARTS=2.
- FLAG_SHARE=0.25, ROTATION_SLOTS=5, BULLPEN_SLOTS=7.
- DEBUTANTS_HOLD_PLACES=False.

**Module pipeline/roster_fit.py**
- fit(first=1969, last=2019, verbose=True, keep=None) -> {'roster': ..., '_roster_report': ...}; save(update).
- Run with python -m pipeline.roster_fit after any python -m pipeline.fit.

**Study:** python research/roster.py [--save] rewrites research/roster.md (about 6 minutes). Section 11 of that report repeats this API.

## constants

pipeline/constants.json, key roster, fitted on Opening Day charts 1969-2019 (1,408 club-seasons). Nothing comes from in-season 1981 or 1994.

| constant | value |
|---|---|
| lineup weights (first, second, third string; rest) | 1.00, 0.88, 0.61; 0.36 |
| rotation, places 1 to 10; rest | 1.00, 0.99, 0.97, 0.97, 0.90, 0.87, 0.68, 0.68, 0.41, 0.24; 0.05 |
| bullpen, places 1 to 10; rest | 1.00, 1.00, 1.00, 0.89, 0.89, 0.89, 0.89, 0.64, 0.64, 0.64; 0.63 |
| off_position | 0.96 (refitted; see the summary) |
| home_margin | 0.75 wins (fitted) |
| fade, lineup (this season, next, two on) | 1.00, 0.80, 0.63 |
| fade, rotation | 1.00, 0.73, 0.62 |
| fade, bullpen | 1.00, 0.55, 0.44 |
| squeeze | lineup 0.70; rotation 0; bullpen 0 |
| in_season_share | 0.50 (stated, not fitted) |

**Out-of-sample accuracy** (spread explained between clubs, odd and even seasons swapped)

| target | sum of projections | depth chart |
|---|---|---|
| any single position | 18.1% | 23.4% (typical miss 1.84 wins against 1.90) |
| lineup | 35.0% | 35.9% |
| rotation | 20.0% | 21.9% |
| bullpen | 2.8% | 2.9% |
| whole club | 37.2% | 38.6% |
| any position, next season | 9.6% | 12.9% |
| any position, two seasons on | 5.3% | 6.7% |

The chart is ahead at 9 of 9 positions.

**Membership** is unchanged: recall 99.8% in winter, spring and mid-season. Ghosts are 9.1%, 7.4% and 5.5% of projected wins.

## study_answers

[
 "1. Deployment weights. A position is worth its first-string man. The bench is a unit of its own, weighted by what such men delivered per win projected: second string 0.88, third 0.61, the rest 0.36. Starters and relievers are weighted by place in the queue. A man keeps his own position unless a move gains 0.75 wins. A man at a position he has not played keeps 0.96 of his projection, and only moves down the defensive spectrum are allowed. A man below the real-time floor (50 plate appearances or 20 innings last season; 200 or 60 from age 40) holds no regular place.",
 "2. Persistence. Of a lineup's edge at a position, 80% is still there next season (95% interval 0.75 to 0.84) and 63% the season after. For a rotation it is 73% and 62%. For a bullpen it is 55% and 44%, with a very wide interval (0.23 to 0.88), so a bullpen's shape barely lasts.",
 "3. Does it help? For saying where a club is strong or weak, yes: out of sample the chart explains 23.4% of the spread at a position, against 18.1% for adding up projections. For club totals it adds almost nothing, and for bullpens nothing predicts. Roster fit for hitters points the way the chart says but is not pinned down. Counting both men wherever they played, the figure is -0.72 \u00b1 0.93 per win of predicted cost on 1,351 winter acquisitions (95% interval -2.53 to +0.91). The honest range runs from about 0.29 to all of the chart's cost, and zero cannot be ruled out. The predicted cost averages only 0.10 wins on a 1.92-win hitter; on the old chart it was 0.22. Squeeze is 0.70. For pitchers the cost cannot be tested with this design, so pitchers are counted the old way. That is not a finding that crowding pitchers costs nothing.",
 "4. In season. Membership is as good on 1 July as in winter. In season the chart reads who has been starting from the dated lineups of games already played, never how well anyone played. Debutants and idle men hold no place, and every flag is soft. The newcomer-only test in season (478 hitters) gives -1.39 \u00b1 0.61, with an interval containing both 0 and -1. The incumbent's half cannot be measured inside a season. So shares for in-season moves are multiplied by in_season_share = 0.5, a stated judgment call."
]

## open_issues

[
 "DEVIATION FOR THE LEAD: off_position is 0.96 (the discount that reproduces itself once the stay-at-home margin is in place; section 3e), not the 0.85 that decision 3(c) said to keep. Moves up the spectrum are forbidden as decided. Going back to 0.85 means editing one number, then rerunning the study and roster_fit.",
 "SCOPE ADDED BY THE EARLIER FIXER, kept and tested: its own calendar (season_point and mover_projection), dated starting lineups for the season in progress (the time machine includes a test that a peeking lineup count is caught), home_margin, same_day and earlier_add / earlier_remove. Every input is dated before the date.",
 "The grade itself still has the strike fault through seasons.py and projection.py. The pool stage must keep in-season 1981 (before play resumed) and in-season 1994 decisions out. roster.mover_projection() is the honest-calendar alternative for the wiring stage.",
 "Injuries cannot be seen. The dated lineups show a man has stopped starting only after 20 games, so a regular hurt last week is still first string. On winter charts injuries are invisible. Hundley and Piazza come out right only because Hundley had missed 20 games.",
 "In season, the 'displaced' name in the rotation follows projection order among the men who have been starting lately. For example, Cone on 27 Aug 1992 'displaces Jack Morris'. These are soft names; the wiring stage should word them gently.",
 "Relievers do not start games, so in season the bullpen queue is still the winter one; idle relievers cannot be detected.",
 "The squeeze for hitters is suggested, not established (none of the three readings excludes zero). Squeeze 0.70 and in_season_share 0.50 can be changed in constants.json without touching the module.",
 "For the next stage: the layer moves a trade's value by little (the reviewer measured blend minus old within -0.51 to +0.46 for 90% of sides). Need should show mainly on the screen (ranks, who steps in, withheld or soft flags), and prospects should be supplied through Piece(proj=...) before judging the layer's effect on grades.",
 "tests/test_roster.py takes about 160 s in full because the time machine rebuilds the data world several times. The quick set runs with -k \"not wrecked and not time_machine\".",
 "Run python -m pipeline.roster_fit after any python -m pipeline.fit. CLAUDE.md and README do not yet say so (they were not mine to edit).",
 "Another job (prospects) also writes constants.json. The roster and _roster_report keys were checked intact after its write on 14 Dec at 14:46."
]

## not_fixed

[
 "Strike calendar in seasons.py, projection.py and grade.py: by decision, not this stage's to fix. Documented, and the pool stage is to exclude those decisions.",
 "Pair-specific off-position discounts: the data cannot tell the kinds of move apart (groups of 46 to 156 men, rates within their error bars; section 2f), so one discount is used.",
 "Injuries, retirements before the fact and minor-league assignments: no dated source exists for them."
]
