# Pass 4 fix progress (fixer, after independent check "unsound")
Started. Plan: fix in order 1 lock two-tab, 2 price sentence, 3 little ceiling, 4 summary ending,
5 race point, 6 lazy cross-kind cues, 7 cardboard stamp, 8 money reason loop; minors cheap ones.
## Done
(nothing yet)
## Next
read app.js choose/commit
- DONE 1 (lock two-tab): app.js followSaved() in choose/commit re-reads store.day; window storage listener redraws;
  store.dayKey; visible "Locked" mark (.locked-mark in base.css) beside "Your call". play_day.cjs: twoTabsOk check
  (tab B hears event, tab C deaf via blocked storage event). Reviewer lock.cjs rerun: 49/49 both looks
  (copy at fixrun/lock.cjs, output fixrun/lock/).
- DONE 7 (cardboard stamp): theme-cardboard.css .tag display:block; width:fit-content (own line under date).
- DONE 2 price_words(paid, face, seasons): short form only when face within past printed seasons, else
  "on his record, in the playing time he can expect, he plays like"; words.record_claims _STANDS check.
- DONE 3 LITTLE_WAR 1.0 + not side's biggest |worth_typical|; words._LITTLE text check (>=1.0 flagged).
- DONE 4 _with_tail(alts): never drops the ending when argues_against(); race story short alt (no odds bracket);
  sum.race (signings) now via _with_tail.
- DONE 5 _story_race: first_season_change() mismatch -> both said.
- DONE 8 _tm_one: second man only when top man's pay not on record.
- DONE minors: "lo" particle; price.plain no "each year" on 1-year; FA headline "1 year at about $X"; "may never
  arrive" only p_reach<0.5 else "is no sure thing"; _pay_point_misleads any bargain; "change the call in";
  "Single-A pitcher" not "A pitcher".
- NEXT 6 lazy.py cross-kind cues; then run days, validate, tests.
- DONE 6 lazy.py: CALL_RULES = every trade part x every signing part (128 rules; old names kept); extra cue
  "control (a prospect as six, a tie says no)"; reason picks cached by yes/no; fit_reason_model cache (days.py
  score_lazy uses it).
- DONE minor: LATER_NOTE under tables where a row's worth is 0.5+ off WAR less pay (reveal.later_gap; validator checks
  note present iff warranted; RESERVE note check now containment).
- tests added at end of tests/test_words.py (price, little, Lo Duca, lazy rules, ending, race).
- RUNNING days -> fixrun/days_fix2.txt
- days_fix2 (128 rules): 123 days, validate OK, deep OK; lazy top 51.4, held-out worst 53.9. Reviewer reason check
  (fixrun/run_reasons.log): only misses are its parser not knowing the new one-year wording; 0 money deviations.
  Reviewer lazy_v4.py rerun (fixrun/lazy_v4.log): one-cue honest top 53.7; two-cue 56.4 (outside the rule set).
- Added cues "more men coming in than leaving" and "pay below every season on his card" (180 rules). RUNNING
  days_fix3. Then: validate, deep, full pytest, play_day x4, shots (fixrun/shots.cjs <day> <look>).
- LAZY_AIM 5.2 -> 180 rules held-out 56.0 FAIL; 5.0 -> 121 days, worst held-out 54.9; trying 4.8 (days_fix5)
- aim 4.8 -> 123 days but held-out first-half split 56.4 FAIL. Added MODEL_HALF column in days.score_lazy (reason model fitted on the other half of each kind's queue), aim back to 5.0; running days_fix6
- days_fix6: 123 days, top 52.1, held-out worst 53.2. validate plain run; deep then pytest chained in bg -> fixrun/validate_deep_final.txt, pytest_final.log
- money key for a bargain now 'X earns his pay (x WAR..., for about p wins), but taking it on still counts'. days_fix7 + validate running (chain).
- days_fix7 (money bargain wording): 123 days, validate OK, deep FAILED once: plain-390 table name line
  "Dom Thompson-Williams CF, 23, High-A" (35 chars) ran past one line. reveal.NAME_LINE_CHARS 38 -> 34.
- RUNNING chain: days_final.txt -> validate_final.txt -> validate_deep_final.txt; then start pytest_final.log,
  then play_day x4 and shots (fixrun/shots.cjs 3/7 x nightgame/cardboard) again on the final days.
- final days built (days_final.txt), validate OK, play_day x4 OK (twoTabsOk true), shots redone (22 files). Waiting: validate_deep_final.txt, pytest_final.log
- deep OK (0 broken, 0 page errors, all 9 look-widths). Reviewer lazy_v4 rerun on final: one-cue top 53.0, two-cue 53.5, 0 above 55 (fixrun/lazy_v4_final.log). Waiting pytest_final.log
- FINAL: pytest 317 passed (25.5 min; the day builder now takes about 9 min a build and the suite builds 3 times). All done; report next.
