// FLEECED: the game loop. Loads today's set, walks through Today's five (two taps each: the call, then
// what decides it), reveals the sharp call and what really happened, then the day's score. Extra innings
// (the rest of the set) are optional and never count.
// Rules live in core.js (pure functions, mirrored and tested in the pipeline); this file is screens only.
import * as core from './core.js';
import { store } from './store.js';
import { h, decision, clubPanel, pips, sumRow, revealView, KIND_LABEL } from './view.js';

const root = document.getElementById('app');
const S = { cfg: null, count: 0, liveDay: 0, dayNo: 0, today: '', day: null, answers: [], progress: null, counts: false, nScored: 5 };
const COLOUR = { '🟩': 'green', '🟨': 'yellow', '🟧': 'orange', '🟥': 'red' };

async function getJSON(path) {
  const res = await fetch(path, { cache: 'no-cache' });
  if (!res.ok) throw new Error(`${path}: ${res.status}`);
  return res.json();
}

const pad4 = (n) => String(n).padStart(4, '0');
const sealSeed = (day, n) => `fleeced/${day}/${n}`;
const total = () => S.day.questions.length;
const isScored = (i) => i < S.nScored;
const questionMax = () => core.displayPoints(S.cfg.call_points[0] + S.cfg.factor_points, S.nScored, S.cfg);
const questionMaxFor = (n) => core.displayPoints(S.cfg.call_points[0] + S.cfg.factor_points, Math.max(n, 1), S.cfg);
// Settings of the mis-tap guards (site/config.json). A missing or broken value means "off", so an older config
// behaves exactly as before: lock_grace_ms 0 locks a call at the tap; reason_delay_ms 0 takes a reason at once.
const ms = (v) => (Number.isFinite(Number(v)) && Number(v) > 0 ? Number(v) : 0);
const locking = () => S.cfg.lock_call !== false;
const graceMs = () => (locking() ? ms(S.cfg.lock_grace_ms) : 0);
const reasonDelayMs = () => ms(S.cfg.reason_delay_ms);
const coachDays = () => (Number.isInteger(S.cfg.coach_days) && S.cfg.coach_days >= 0 ? S.cfg.coach_days : 3);

// The grace (lock_grace_ms): a tapped call waits this long before it locks. Only one runs at a time; any redraw
// of the page, and leaving the page, ends it without locking anything (nothing was saved, so no call was made).
let graceTimer = null;
function endGrace() {
  if (graceTimer !== null) window.clearTimeout(graceTimer);
  graceTimer = null;
}

// Take the saved copy of the day when it is ahead of this page's own (another tab, or this page before the
// browser's Back button, may have moved on). Every place that saves the whole day calls this first.
function sync() {
  const s = latest();
  if (s) S.progress = s;
}

function show(...nodes) {
  endGrace();
  root.replaceChildren(...nodes);
  const first = nodes[0];
  const kind = first && first.className ? (first.className.match(/screen-(\w+)/) || [])[1] : '';
  document.body.dataset.screen = kind || '';
  window.scrollTo(0, 0);
  const focus = root.querySelector('[data-focus]');
  if (focus) focus.focus({ preventScroll: true });
}

function setHeader() {
  const dayEl = document.getElementById('day-no');
  const streakEl = document.getElementById('streak');
  if (dayEl) dayEl.textContent = S.dayNo ? `No. ${S.dayNo}${S.counts ? '' : ' · practice'}` : '';
  if (streakEl) {
    const n = core.liveStreak(store.stats(), S.today);
    streakEl.textContent = n > 0 ? `${n}-day streak` : '';
  }
}

// ---------------------------------------------------------------- scoring one answered question
function graded(i) {
  const q = S.day.questions[i];
  const a = S.progress.answers[i];
  const ans = S.answers[i];
  const callPts = core.callPoints(a.call, ans.verdict, S.cfg);
  const factorPts = core.factorPoints(a.factor, ans.key, S.cfg);
  const points = core.questionScore(a.call, a.factor, ans, S.cfg);
  return {
    q, a, ans, callPts, factorPts, points,
    shown: isScored(i) ? core.displayPoints(points, S.nScored, S.cfg) : null,
    square: COLOUR[core.square(callPts, S.cfg)],
    tag: core.outcomeTag(a.call, ans.verdict, ans.result),
    lucky: core.resultWentMyWay(a.call, ans.result),
  };
}

function squares(from, to) {
  const out = [];
  for (let i = from; i < to; i++) out.push(i < S.progress.answers.length ? graded(i).square : null);
  return out;
}

function head(i) {
  const q = S.day.questions[i];
  const scored = isScored(i);
  const from = scored ? 0 : S.nScored;
  const to = scored ? S.nScored : total();
  return h('header', { class: 'q-head' },
    h('span', { class: `q-section ${scored ? 'section-scored' : 'section-extra'}` }, q.section || (scored ? 'Today’s five' : 'Extra innings')),
    h('span', { class: 'q-count' }, `${i - from + 1} / ${to - from}`),
    h('span', { class: 'q-kind' }, KIND_LABEL[q.kind]),
    q.label ? h('span', { class: 'q-label' }, q.label) : null,
    pips(to - from, squares(from, to), i - from));
}

// ---------------------------------------------------------------- screens
function intro() {
  show(h('section', { class: 'screen screen-intro' },
    h('p', { class: 'eyebrow' }, 'The daily GM test'),
    h('h1', { class: 'intro-title' }, 'Five real decisions. No names. No hindsight.'),
    h('ol', { class: 'how' },
      h('li', null, h('strong', null, 'Read the cards.'), ' Every deal here really happened. You see only what the front office knew that day.'),
      h('li', null, h('strong', null, 'Make the call.'), S.cfg.lock_call !== false
        ? ' Do it, lean yes, lean no, or walk away. It locks when you tap. Then pick the fact that decides it.'
        : ' Do it, lean yes, lean no, or walk away. Then pick the fact that decides it.'),
      h('li', null, h('strong', null, 'Get graded on the thinking.'), ' The real names come after. Good calls sometimes lose. That is baseball.')),
    h('button', { class: 'btn btn-primary', 'data-focus': true, onclick: () => { store.setSeenIntro(); next(); } }, 'Start today’s five')));
}

function next() {
  sync();
  const i = S.progress.answers.length;
  if (i < S.nScored) return question(i);
  if (!S.progress.done) return finish();
  if (S.progress.extras && i < total()) return question(i);
  return finish();
}

function question(i) {
  const q = S.day.questions[i];
  let call = null;         // the locked call
  let trying = null;       // during the grace: the call tapped, not locked yet
  let readyAt = 0;         // reasons take no tap or key before this time (reason_delay_ms)

  const reasonButtons = q.reasons.map((r, k) => h('button', {
    class: 'chip reason', type: 'button', dataset: { factor: r.f, k: k + 1 }, onclick: () => commit(r.f),
  }, h('span', { class: 'reason-key', 'aria-hidden': 'true' }, String(k + 1)), h('span', { class: 'reason-text' }, r.text)));
  // fan 3: say what the second tap asks, over the reasons; for a player's first days, the rule under them too
  const firstDays = (store.stats().played || 0) < coachDays();
  const reasonBlock = h('section', { class: 'reasons', hidden: true, 'aria-label': q.heading },
    h('h3', { class: 'prompt' }, q.heading),
    h('p', { class: 'reasons-ask' }, REASON_ASK),
    h('div', { class: 'reason-list', role: 'group', 'aria-label': q.heading }, reasonButtons),
    firstDays ? h('p', { class: 'reasons-coach' }, REASON_RULE) : null);

  const callButtons = S.cfg.calls.map((label, c) => h('button', {
    class: `call call-${c}`, type: 'button', 'aria-pressed': 'false', dataset: { call: c },
    onclick: () => choose(c),
  }, label));
  const locks = locking();
  const callGroup = h('div', { class: 'calls', role: 'group', 'aria-label': 'Your call' }, callButtons);
  const lockNote = h('p', { class: 'sr-only', role: 'status' }, '');
  const lockedMark = h('span', { class: 'locked-mark', hidden: true }, 'Locked');
  // lock 5: before the tap, the question screen says the call locks (wording true with or without the grace)
  const lockHint = locks ? h('p', { class: 'lock-hint' }, lockHintText()) : null;
  S.at = { screen: 'question', i, call: () => call };

  // Another tab (or window) on the same day may already have locked or answered this question. Before taking a
  // new call or answer, read the saved progress again; if it already holds one for this question, follow it and
  // redraw. Returns true when it did.
  function followSaved() {
    if (!locks) return false;
    const saved = latest();
    if (!saved) return false;
    if (saved.answers[i]) { S.progress = saved; reveal(i, false); return true; }
    const p = saved.pending;
    if (p && p.i === i && p.call !== call) { S.progress = saved; question(i); return true; }
    return false;
  }

  // A tap on a call. With lock_call on (site/config.json) the call locks for good; with lock_grace_ms above 0 it
  // first waits that long, lit and marked "Locking...", with the reasons still hidden and nothing saved, and a tap
  // on another call (or another number key) switches to it and starts the wait again.
  function choose(c, restoring = false) {
    if (locks && call !== null) return;
    if (!restoring && followSaved()) return;
    const g = graceMs();
    if (locks && !restoring && g > 0) { tryCall(c, g); return; }
    lockCall(c, restoring);
  }

  function tryCall(c, g) {
    if (trying === c) return;                 // the same call again: the wait runs on
    endGrace();
    trying = c;
    callButtons.forEach((b, k) => {
      b.setAttribute('aria-pressed', String(k === c));
      b.classList.toggle('is-trying', k === c);
      const old = b.querySelector('.grace-bar');
      if (old) old.remove();
    });
    const bar = h('span', { class: 'grace-bar', 'aria-hidden': 'true' });
    bar.style.setProperty('--grace', `${g}ms`);
    callButtons[c].append(bar);
    callGroup.classList.add('is-trying');
    if (lockHint) { lockHint.textContent = 'Locking... tap another to change'; lockHint.classList.add('is-trying'); }
    lockNote.textContent = `${S.cfg.calls[c]}: locking. Tap another call to change.`;
    graceTimer = window.setTimeout(() => {
      graceTimer = null;
      if (followSaved()) return;              // another tab locked or answered it during the wait
      lockCall(c, false);
    }, g);
  }

  // The lock itself (unchanged from pass 4): the other three buttons are disabled, the call is saved at once (so
  // a reload cannot reopen it) and only then do the reasons appear.
  function lockCall(c, restoring) {
    trying = null;
    call = c;
    callButtons.forEach((b, k) => {
      b.setAttribute('aria-pressed', String(k === c));
      b.classList.remove('is-trying');
      const bar = b.querySelector('.grace-bar');
      if (bar) bar.remove();
    });
    callGroup.classList.remove('is-trying');
    if (locks) {
      callButtons.forEach((b, k) => { if (k !== c) b.disabled = true; });
      callGroup.classList.add('is-locked');
      callGroup.setAttribute('aria-label', `Your call: ${S.cfg.calls[c]}, locked`);
      lockNote.textContent = `Call locked: ${S.cfg.calls[c]}.`;
      lockedMark.hidden = false;
      if (lockHint) lockHint.hidden = true;
      if (!restoring) {
        S.progress.pending = { i, call: c };
        store.saveDay(S.dayNo, S.progress);
      }
    }
    reasonBlock.hidden = false;
    if (restoring) return;
    // reason_delay_ms: the reasons take no tap or key for a moment after they appear, so a second tap meant for
    // the calls cannot land on a reason
    const wait = reasonDelayMs();
    if (wait > 0) {
      readyAt = performance.now() + wait;
      reasonBlock.classList.add('is-arming');
      window.setTimeout(() => reasonBlock.classList.remove('is-arming'), wait);
    }
    // lock 2: nothing moves under the finger at the tap. With the grace on, the reasons appear a second after the
    // tap; only then, and only when they are out of sight, does the page bring them up, never so far that the
    // calls leave the screen.
    if (graceMs() > 0) {
      const r = reasonBlock.getBoundingClientRect();
      const top = callGroup.getBoundingClientRect().top;
      const by = Math.min(r.bottom - window.innerHeight + 12, top - 12);
      if (r.top > window.innerHeight - 80 && by > 0) window.scrollBy({ top: by, behavior: 'smooth' });
    }
  }

  function commit(factor) {
    if (call === null) return;
    if (performance.now() < readyAt) return;
    if (followSaved()) return;
    S.progress.answers[i] = { call, factor };
    delete S.progress.pending;
    store.saveDay(S.dayNo, S.progress);
    reveal(i, false);
  }

  show(h('section', { class: `screen screen-question kind-${q.kind}`, dataset: { kind: q.kind, n: i + 1, scored: isScored(i) ? 'yes' : 'no' } },
    head(i),
    sumRow(q.sum),
    clubPanel(q.club, { fold: true }),
    h('h2', { class: 'ask' }, q.ask),
    decision(q, null),
    h('section', { class: 'call-block' },
      h('h3', { class: 'prompt' }, 'Your call', lockedMark),
      lockHint,
      callGroup, lockNote),
    reasonBlock));
  const pend = S.progress.pending;
  if (locks && pend && pend.i === i && Number.isInteger(pend.call) && pend.call >= 0 && pend.call < callButtons.length) {
    choose(pend.call, true);       // a call already tapped (before a reload) stays locked
  }
  keys((n) => {
    if (reasonBlock.hidden) { if (n <= S.cfg.calls.length) choose(n - 1); } else if (n <= q.reasons.length) commit(q.reasons[n - 1].f);
  });
}

// The day's progress as saved now (another tab may have written it), or null when it cannot be read or is
// behind what this page already holds (private mode, storage full: then this page's own copy stands).
function latest() {
  const saved = store.day(S.dayNo);
  if (!saved || !Array.isArray(saved.answers) || saved.answers.length > total()) return null;
  if (saved.answers.length < S.progress.answers.length) return null;
  return saved;
}

// A second tab that changes this day's progress redraws the question shown here, so a call locked in one tab
// is locked in every tab.
window.addEventListener('storage', (e) => {
  if (!S.day || !S.at || S.at.screen !== 'question' || S.cfg.lock_call === false) return;
  if (e.key !== null && e.key !== store.dayKey(S.dayNo)) return;
  const saved = latest();
  if (!saved) return;
  const { i } = S.at;
  if (saved.answers[i]) { S.progress = saved; reveal(i, false); return; }
  const p = saved.pending;
  if (p && p.i === i && p.call !== S.at.call()) { S.progress = saved; question(i); }
});

// Leaving the page ends a grace without locking (nothing was saved, so no call was made). A page the browser
// brings back from its cache (the Back button) redraws from what is saved now: the question (locked or not, or
// its reveal if another tab answered it) or the end screen, never its old copy.
window.addEventListener('pagehide', () => {
  if (graceTimer === null || !S.at || S.at.screen !== 'question') return;
  endGrace();
  S.resume = true;
});
window.addEventListener('pageshow', (e) => {
  if (!S.day || !S.at || !(e.persisted || S.resume)) return;
  S.resume = false;
  sync();
  if (S.at.screen === 'question') {
    const { i } = S.at;
    if (S.progress.answers[i]) reveal(i, false); else question(i);
  } else if (S.at.screen === 'end') finish();
});

// truth 9: the reason that counts moves the call the most (it does not always flip it from yes to no)
const REASON_RULE = 'The reason that counts is the one that moves the call the most if you take it away.';
// fan 3: what the second tap asks, said over the four reasons
const REASON_ASK = 'Which of these moves the call the most? It can be the thing holding it back.';
const COACH = ['Do it = clearly worth it. Lean yes = a small win.', REASON_RULE];

// Under "Your call", before the tap (lock 5): four words when the call locks at once, and still true with the grace.
function lockHintText() {
  const g = graceMs();
  if (!g) return 'One tap. It locks.';
  const secs = g <= 1500 ? 'a second' : `${Math.round(g / 1000)} seconds`;
  return `It locks ${secs} after you tap.`;
}

// P8: once, after a player's first reveal, a two-line coach mark (its own short screen, so the reveal
// itself stays short). Kept in memory too, so a browser that cannot save it shows it once a visit (lock 9b).
let coachShown = false;
function coachThen(go) {
  if (coachShown || store.seenCoach() || store.stats().played > 0) return go();
  coachShown = true;
  store.setSeenCoach();
  show(h('section', { class: 'screen screen-coach' },
    h('aside', { class: 'coach', role: 'note' }, COACH.map((t) => h('p', null, t)),
      h('button', { class: 'btn btn-primary', 'data-focus': true, type: 'button', onclick: go }, 'Got it'))));
  keys(null, go);
}

function reveal(i, review) {
  S.at = { screen: 'reveal', i };
  const g = graded(i);
  const { q, a, ans } = g;
  const scored = isScored(i);
  const lastScored = i + 1 === S.nScored;
  const lastAll = i + 1 >= total();
  let nextLabel = 'Next decision';
  let onNext = () => next();
  if (review) { nextLabel = 'Back to results'; onNext = () => finish(); } else if (lastScored || lastAll) { nextLabel = 'See my score'; onNext = () => finish(); }
  if (!review) { const go = onNext; onNext = () => coachThen(go); }

  const extraMax = questionMaxFor(total() - S.nScored);
  const pointsText = scored ? `${g.shown} / ${questionMax()}`
    : `${core.displayPoints(g.points, total() - S.nScored, S.cfg)} / ${extraMax} · not counted`;
  const { top, memo } = revealView(q, ans, {
    calls: S.cfg.calls, call: a.call, factorHit: g.factorPts > 0, points: g.points, pointsText,
    tag: g.tag, tagText: core.TAG_TEXT[g.tag], square: g.square,
    picked: (q.reasons.find((r) => r.f === a.factor) || {}).text, scored,
    pullText: pullText(ans), barText: barText(q.kind),
  });

  show(h('section', { class: `screen screen-reveal kind-${q.kind}`, dataset: { kind: q.kind, n: i + 1, tag: g.tag } },
    head(i), top, memo,
    h('div', { class: 'next-bar' }, h('button', { class: 'btn btn-primary', 'data-focus': true, onclick: onNext }, nextLabel))));
  keys(null, onNext);
}

// fan 3: when the biggest mover pulls the other way from the sharp call (the sealed field key_pulls, "yes" or
// "no", written by the pipeline), the score line says so. Nothing when the field is missing.
function pullText(ans) {
  const k = ans && ans.key_pulls;
  if (k !== 'yes' && k !== 'no') return '';
  const yesCall = core.isYes(ans.verdict);
  if ((k === 'yes') === yesCall) return '';
  return `The biggest mover here pulled toward ${k}.`;
}

// fan 7: where a Lean ends, from the day index "bars" (pipeline/constants.json "verdict", written by the day
// builder): abs in wins, rel a share of the deal's size. Shown to one decimal; nothing when the field is missing.
const bar = (kind) => {
  const b = S.index && S.index.bars && S.index.bars[kind];
  return b && Number.isFinite(b.abs) && Number.isFinite(b.rel) ? b : null;
};
const one = (x) => x.toFixed(1);
const pct = (x) => `${Math.round(x * 100)}%`;
function barText(kind) {
  const b = bar(kind);
  if (!b) return '';
  const size = { trade: 'of every man’s worth added up, plus and minus alike', fa: 'of his pay over the whole deal, in wins' }[kind];
  return b.rel > 0 && size
    ? `Do it or Walk away needs a net of at least ${one(b.abs)} wins here, or ${pct(b.rel)} ${size} when that is more.`
    : `Do it or Walk away needs a net of at least ${one(b.abs)} wins here.`;
}

const NUMW = ['no', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten'];
const plural = (n, w) => `${NUMW[n] || n} ${w}${n === 1 ? '' : 's'}`;

async function teaser() {
  const tomorrow = S.liveDay + 1;         // tomorrow's set is the day after today's, whichever set was just played
  if (tomorrow < 1 || tomorrow > S.count) return '';
  try {
    const d = await getJSON(`days/${pad4(tomorrow)}.json`);
    // built only from tomorrow's public half: the kinds of move, and which trades come in July or August mid-season
    const scored = d.questions.filter((q) => q.scored);
    const deadline = scored.filter((q) => q.kind === 'trade' && q.club && q.club.in_season && ['July', 'August'].includes(q.club.month)).length;
    const t = scored.filter((q) => q.kind === 'trade').length - deadline;
    const f = scored.filter((q) => q.kind === 'fa').length;
    const bits = [];
    if (deadline) bits.push(plural(deadline, 'deadline deal'));
    if (t) bits.push(plural(t, deadline ? 'other trade' : 'trade'));
    if (f) bits.push(plural(f, 'signing'));
    const last = bits.pop();
    return `Tomorrow: ${bits.length ? `${bits.join(', ')} and ${last}` : last}.`;
  } catch (err) {
    return '';
  }
}

// fan 11: the next title up the ladder (site/config.json "titles") and how many points short of it
function nextRung(score) {
  const up = S.cfg.titles.filter((t) => t.min > score).sort((a, b) => a.min - b.min)[0];
  if (!up) return '';
  const n = up.min - score;
  return `${n} more point${n === 1 ? '' : 's'} for ${up.title}`;
}

function finish() {
  sync();                                   // lock 1: never save this page's old copy over a newer one
  S.at = { screen: 'end' };
  const scoredIdx = [...Array(S.nScored).keys()];
  const all = scoredIdx.map((i) => graded(i));
  const points = all.map((g) => g.points);
  const score = core.dayScore(points, S.cfg);
  const title = core.gmTitle(score, S.cfg);
  const luck = all.filter((g) => g.lucky).length;
  const luckOf = all.filter((g) => g.ans.result !== 0).length;
  if (!S.progress.done) {
    S.progress.done = true;
    store.saveDay(S.dayNo, S.progress);
    if (S.counts) store.saveStats(core.recordDay(store.stats(), { date: S.today, score, title, luck, luckOf }));
  }
  setHeader();
  const stats = store.stats();
  const callPts = all.map((g) => g.callPts);
  const factorHits = all.map((g) => g.factorPts > 0);
  const badBeats = all.filter((g) => g.tag === 'good_bad_beat').length;
  const url = S.cfg.site_url || location.origin + location.pathname;
  const shareText = core.shareString({ dayNumber: S.dayNo, score, title, callPts, factorHits, badBeats, url, today: S.counts }, S.cfg);
  const status = h('p', { class: 'share-status', role: 'status' }, '');
  const countdown = h('span', { class: 'countdown' }, '');
  const tease = h('p', { class: 'teaser' }, '');

  async function share() {
    try {
      if (navigator.share && /Mobi|Android/i.test(navigator.userAgent)) await navigator.share({ text: shareText });
      else { await navigator.clipboard.writeText(shareText); status.textContent = 'Copied. Paste it anywhere.'; }
    } catch (err) {
      status.textContent = shareText; // last resort: show it so it can be copied by hand
    }
  }

  const nExtra = total() - S.nScored;
  const extrasPlayed = Math.max(0, S.progress.answers.length - S.nScored);
  const extraScore = extrasPlayed ? core.dayScore([...Array(extrasPlayed).keys()].map((k) => graded(S.nScored + k).points)
    .concat(Array(nExtra - extrasPlayed).fill(0)), S.cfg) : null;
  const extrasLeft = total() - Math.max(S.progress.answers.length, S.nScored);
  const extrasDone = total() > S.nScored && extrasLeft <= 0;
  const extraBtn = total() > S.nScored ? h('button', {
    class: `btn btn-extra${extrasDone ? ' is-done' : ''}`, type: 'button', disabled: extrasDone,
    onclick: () => { sync(); S.progress.extras = true; store.saveDay(S.dayNo, S.progress); next(); },
  }, extrasDone ? 'Extra innings: all played' : [h('span', { class: 'extra-label' }, `Extra innings: ${extrasLeft} more`),
    h('span', { class: 'extra-sub' }, 'not counted')]) : null;
  const extraLine = extraScore !== null ? h('p', { class: 'extra-score' },
    `Extra innings: ${extraScore} / 100 on ${extrasPlayed} of ${nExtra}. Not counted.`) : null;

  const tiles = [['Streak', core.liveStreak(stats, S.today)], ['Best streak', stats.maxStreak], ['Played', stats.played],
    ['Average', stats.played ? Math.round(stats.totalScore / stats.played) : 0], ['Best', stats.best]].filter(([, v]) => v > 0);
  const last = S.dayNo >= S.count && S.counts;

  show(h('section', { class: 'screen screen-end', dataset: { title, score } },
    h('p', { class: 'eyebrow' }, `FLEECED No. ${S.dayNo}`),
    h('p', { class: 'score' }, h('span', { class: 'score-n' }, String(score)), h('span', { class: 'score-of' }, ' / 100')),
    h('h1', { class: 'title' }, title),
    nextRung(score) ? h('p', { class: 'next-rung' }, nextRung(score)) : null,
    stats.played >= 3 ? h('p', { class: 'career-line' },
      `Career: ${core.gmTitle(Math.round(stats.totalScore / stats.played), S.cfg)}, ${stats.played} days`) : null,
    h('ol', { class: 'squares', 'aria-label': 'Your calls' }, all.map((g) => h('li', { class: `sq sq-${g.square}` }))),
    h('button', { class: 'btn btn-primary', 'data-focus': true, onclick: share }, 'Share my score'),
    status,
    h('p', { class: 'next-set' }, last ? 'That was the last set we have. More are on the way.' : 'Next set in ', last ? null : countdown),
    tease,
    h('section', { class: 'recap' }, h('h2', { class: 'eyebrow' }, 'Today’s five'),
      h('ol', { class: 'recap-list' }, all.map((g, i) => h('li', null, h('button', {
        class: `recap-item sq-${g.square}`, type: 'button', onclick: () => reveal(i, true),
      }, h('span', { class: 'recap-points' }, String(g.shown)),
      h('span', { class: 'recap-body' }, h('span', { class: 'recap-head' }, g.ans.short || g.ans.headline),
        h('span', { class: `recap-tag tag-${g.tag}` }, core.TAG_TEXT[g.tag]))))))),
    extraBtn,
    extraLine,
    tiles.length ? h('dl', { class: 'stats-row' }, tiles.map(([k, v]) => h('div', null, h('dt', null, k), h('dd', null, String(v))))) : null,
    S.counts ? null : h('p', { class: 'practice' }, 'Practice: not counted'),
    null));
  keys(null, null);
  if (!last) {
    const tick = () => {
      if (!countdown.isConnected) return;
      const ms = core.msUntilNextEasternDay(new Date(), S.cfg.timezone);
      if (core.easternDate(new Date(), S.cfg.timezone) !== S.today) { countdown.textContent = 'now. Reload for the new set.'; return; }
      const s = Math.floor(ms / 1000);
      countdown.textContent = `${String(Math.floor(s / 3600)).padStart(2, '0')}:${String(Math.floor((s % 3600) / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`;
      window.setTimeout(tick, 1000);
    };
    tick();
    teaser().then((t) => { tease.textContent = t; });
  }
}

function notice(title, body, action) {
  show(h('section', { class: 'screen screen-notice' }, h('h1', null, title), h('p', null, body), action || null));
}

// number keys answer (1-4 for the call, then 1-4 for the reason), Enter moves on
let keyHandler = null;
function keys(onNumber, onEnter) {
  if (keyHandler) document.removeEventListener('keydown', keyHandler);
  keyHandler = (e) => {
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    if (e.repeat) return;                                   // lock 3: a held key answers once, never twice
    if (about && about.open) return;                        // lock 4: nothing behind the How it works sheet
    if (onNumber && /^[1-9]$/.test(e.key)) onNumber(Number(e.key));
    else if (onEnter && e.key === 'Enter' && document.activeElement.tagName !== 'BUTTON' && document.activeElement.tagName !== 'SUMMARY') onEnter();
  };
  document.addEventListener('keydown', keyHandler);
}

// ---------------------------------------------------------------- How it works: figures from the data
function fillAbout(index) {
  const set = (id, text) => { const el = document.getElementById(id); if (el && text !== undefined && text !== null) el.textContent = String(text); };
  if (index.money) set('today-note', ` (${index.money.season}: about $${(index.money.per_win / 1e6).toFixed(1)} million a win)`);
  const ab = index.about || {};
  set('about-second', ab.second_string);
  set('about-crowd', ab.crowd_cost !== undefined ? ab.crowd_cost.toFixed(2) : undefined);
  set('about-share', ab.in_season_share);
  // fan 14: the need sentence keeps only the count of scored questions whose key is the club's need, read from the
  // day index (the "17" changes of call is gone: nothing re-derived it)
  if (Number.isInteger(ab.need_key) && Number.isInteger(ab.scored)) {
    set('about-need', ` In these sets your club’s needs are the reason that counts in ${ab.need_key} of ${ab.scored} scored questions.`);
  }
  const words = ['no', 'One', 'Two', 'Three', 'Four', 'Five', 'Six', 'Seven', 'Eight', 'Nine', 'Ten'];
  const nWord = words[S.nScored] || String(S.nScored);
  const cp = S.cfg.call_points.map((p) => core.displayPoints(p, S.nScored, S.cfg));
  const fp = core.displayPoints(S.cfg.factor_points, S.nScored, S.cfg);
  set('about-call', `For the call: ${cp[0]} points if it matches, ${cp[1]} if you are one step off, ${cp[2]} if two off, ${cp[3]} if three off.`);
  set('about-reason', `${fp} more for picking the fact that decides it (two are accepted when they are close).`);
  set('about-total', `${nWord} questions, 100 points. Results never count: a good call that lost is still a good call.`);
  const extra = (S.cfg.questions_per_day || 0) - S.nScored;
  set('about-day', `${nWord} real front-office decisions a day, shown blind: no names, no clubs, no years. You are graded on the thinking; results never count.${extra > 0 ? ` ${words[extra] || extra} more, the Extra innings, are just for fun.` : ''}`);
  // the first screen: the lock, the reason rule, where a Lean ends, the points and the ladder
  if (S.cfg.lock_call === false) set('about-lock', '');
  else {
    const g = graceMs();
    set('about-lock', g ? ` It locks ${g <= 1500 ? 'a second' : `${Math.round(g / 1000)} seconds`} after you tap (tap another call before then to change it).` : ' It locks when you tap.');
  }
  set('about-rule', REASON_RULE);
  const tb = bar('trade'); const fb = bar('fa');
  if (tb && fb) {
    set('about-bars', `Do it or Walk away means a clear gap: a net of ${one(fb.abs)} wins or more on a signing, ${one(tb.abs)} on a trade, and more on a big deal. Anything closer is a Lean.`);
    set('about-bars-more', `On a big deal the bar for Do it or Walk away rises: to ${pct(fb.rel)} of a signing’s pay over the whole deal (in wins), and to ${pct(tb.rel)} of every man’s worth in a trade added up, plus and minus alike, when that is more.`);
  }
  set('about-points', `Points: ${cp[0]} for the sharp call, ${cp[1]} one step off, ${cp[2]} two off, ${cp[3]} three off; ${fp} more for the reason.`);
  const ladder = [...S.cfg.titles].filter((t) => t.min > 0).sort((x, y) => y.min - x.min);
  if (ladder.length) set('about-ladder', `Titles: ${ladder.map((t) => `${t.title} ${t.min}`).join(', ')}.`);
}

// ---------------------------------------------------------------- start
async function boot() {
  let cfg;
  try {
    cfg = await getJSON('config.json');
  } catch (err) {
    cfg = {};
  }
  S.cfg = { ...core.DEFAULT_CONFIG, ...cfg };
  const index = await getJSON('days/index.json');
  S.index = index;
  S.count = index.days;
  S.today = core.easternDate(new Date(), S.cfg.timezone);
  S.liveDay = S.cfg.launch_date ? core.daysBetween(S.cfg.launch_date, S.today) + 1 : 1;
  // ?day=12 (or #day-12, for hosts that drop the part after the question mark) plays a set as practice
  const hashDay = (location.hash.match(/^#day-(\d+)$/) || [])[1];
  const asked = Number(new URLSearchParams(location.search).get('day') || hashDay);
  if (asked >= 1 && asked <= S.count) S.dayNo = asked;
  else if (S.liveDay < 1) {
    S.nScored = S.cfg.scored_per_day || 5;
    fillAbout(index);
    setHeader();
    return notice('Opening Day is coming.', `The first set drops on ${S.cfg.launch_date}. Until then you can warm up.`,
      h('a', { class: 'btn btn-primary', href: '?day=1' }, 'Play a practice set'));
  } else S.dayNo = Math.min(S.liveDay, S.count);
  S.counts = S.dayNo === S.liveDay;      // only today's set counts toward the streak and lifetime numbers
  S.day = await getJSON(`days/${pad4(S.dayNo)}.json`);
  S.nScored = S.day.scored || S.cfg.scored_per_day || S.day.questions.length;
  fillAbout(index);
  S.answers = S.day.questions.map((q) => core.unseal(q.sealed, sealSeed(S.day.day, q.n)));
  S.progress = store.day(S.dayNo);
  if (!Array.isArray(S.progress.answers) || S.progress.answers.length > total()) S.progress = { answers: [], done: false, extras: false };
  setHeader();
  if (S.liveDay > S.count && !asked) {
    return notice('You are all caught up.', `All ${S.count} sets are out. New ones are on the way.`,
      h('a', { class: 'btn btn-primary', href: `?day=${S.count}` }, 'Replay the latest set'));
  }
  if (S.progress.done) return S.progress.extras && S.progress.answers.length < total() ? next() : finish();
  if (!store.seenIntro() && S.progress.answers.length === 0) return intro();
  return next();
}

// The "How it works" sheet (wired here rather than inline so the site can ship a strict content policy).
const about = document.getElementById('about');
for (const id of ['about-open', 'about-open-2']) {
  const btn = document.getElementById(id);
  if (btn && about) btn.addEventListener('click', () => about.showModal());
}

boot().catch((err) => {
  console.error(err);
  notice('Something went wrong.', 'Today’s set would not load. Check your connection and reload.');
});
