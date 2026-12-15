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

function show(...nodes) {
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
  const i = S.progress.answers.length;
  if (i < S.nScored) return question(i);
  if (!S.progress.done) return finish();
  if (S.progress.extras && i < total()) return question(i);
  return finish();
}

function question(i) {
  const q = S.day.questions[i];
  let call = null;

  const reasonButtons = q.reasons.map((r, k) => h('button', {
    class: 'chip reason', type: 'button', dataset: { factor: r.f, k: k + 1 }, onclick: () => commit(r.f),
  }, h('span', { class: 'reason-key', 'aria-hidden': 'true' }, String(k + 1)), h('span', { class: 'reason-text' }, r.text)));
  const reasonBlock = h('section', { class: 'reasons', hidden: true, 'aria-label': q.heading },
    h('h3', { class: 'prompt' }, q.heading),
    h('div', { class: 'reason-list', role: 'group', 'aria-label': q.heading }, reasonButtons));

  const callButtons = S.cfg.calls.map((label, c) => h('button', {
    class: `call call-${c}`, type: 'button', 'aria-pressed': 'false', dataset: { call: c },
    onclick: () => choose(c),
  }, label));
  const locks = S.cfg.lock_call !== false;
  const callGroup = h('div', { class: 'calls', role: 'group', 'aria-label': 'Your call' }, callButtons);
  const lockNote = h('p', { class: 'sr-only', role: 'status' }, '');
  const lockedMark = h('span', { class: 'locked-mark', hidden: true }, 'Locked');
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

  // With lock_call on (site/config.json), the first tap sets the call for good: the other three buttons are
  // disabled, the call is saved at once (so a reload cannot reopen it) and only then do the reasons appear.
  function choose(c, restoring = false) {
    if (locks && call !== null) return;
    if (!restoring && followSaved()) return;
    call = c;
    callButtons.forEach((b, k) => b.setAttribute('aria-pressed', String(k === c)));
    if (locks) {
      callButtons.forEach((b, k) => { if (k !== c) b.disabled = true; });
      callGroup.classList.add('is-locked');
      callGroup.setAttribute('aria-label', `Your call: ${S.cfg.calls[c]}, locked`);
      lockNote.textContent = `Call locked: ${S.cfg.calls[c]}.`;
      lockedMark.hidden = false;
      if (!restoring) {
        S.progress.pending = { i, call: c };
        store.saveDay(S.dayNo, S.progress);
      }
    }
    reasonBlock.hidden = false;
    if (!restoring) reasonBlock.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  }

  function commit(factor) {
    if (call === null) return;
    if (followSaved()) return;
    S.progress.answers[i] = { call, factor };
    delete S.progress.pending;
    store.saveDay(S.dayNo, S.progress);
    reveal(i, false);
  }

  show(h('section', { class: `screen screen-question kind-${q.kind}`, dataset: { kind: q.kind, n: i + 1, scored: isScored(i) ? 'yes' : 'no' } },
    head(i),
    sumRow(q.sum),
    clubPanel(q.club),
    h('h2', { class: 'ask' }, q.ask),
    decision(q, null),
    h('section', { class: 'call-block' },
      h('h3', { class: 'prompt' }, 'Your call', lockedMark),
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

const COACH = ['Do it = clearly worth it. Lean yes = a small win.',
  'The reason that counts is the one that would flip the answer if you took it away.'];

// P8: once, after a player's first reveal, a two-line coach mark (its own short screen, so the reveal
// itself stays short).
function coachThen(go) {
  if (store.seenCoach() || store.stats().played > 0) return go();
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
  });

  show(h('section', { class: `screen screen-reveal kind-${q.kind}`, dataset: { kind: q.kind, n: i + 1, tag: g.tag } },
    head(i), top, memo,
    h('div', { class: 'next-bar' }, h('button', { class: 'btn btn-primary', 'data-focus': true, onclick: onNext }, nextLabel))));
  keys(null, onNext);
}

const NUMW = ['no', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten'];
const plural = (n, w) => `${NUMW[n] || n} ${w}${n === 1 ? '' : 's'}`;

async function teaser() {
  if (S.dayNo + 1 > S.count) return '';
  try {
    const d = await getJSON(`days/${pad4(S.dayNo + 1)}.json`);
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

function finish() {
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
    onclick: () => { S.progress.extras = true; store.saveDay(S.dayNo, S.progress); question(Math.max(S.progress.answers.length, S.nScored)); },
  }, extrasDone ? 'Extra innings: all played' : `Extra innings: ${extrasLeft} more, not counted`) : null;
  const extraLine = extraScore !== null ? h('p', { class: 'extra-score' },
    `Extra innings: ${extraScore} / 100 on ${extrasPlayed} of ${nExtra}. Not counted.`) : null;

  const tiles = [['Streak', core.liveStreak(stats, S.today)], ['Best streak', stats.maxStreak], ['Played', stats.played],
    ['Average', stats.played ? Math.round(stats.totalScore / stats.played) : 0], ['Best', stats.best]].filter(([, v]) => v > 0);
  const last = S.dayNo >= S.count && S.counts;

  show(h('section', { class: 'screen screen-end', dataset: { title, score } },
    h('p', { class: 'eyebrow' }, `FLEECED No. ${S.dayNo}`),
    h('p', { class: 'score' }, h('span', { class: 'score-n' }, String(score)), h('span', { class: 'score-of' }, ' / 100')),
    h('h1', { class: 'title' }, title),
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
  set('about-need-key', ab.need_key);
  set('about-need-hinge', ab.need_hinge);
  set('about-scored', ab.scored);
  const cp = S.cfg.call_points.map((p) => core.displayPoints(p, S.nScored, S.cfg));
  const fp = core.displayPoints(S.cfg.factor_points, S.nScored, S.cfg);
  set('about-call', `For the call: ${cp[0]} points if it matches, ${cp[1]} if you are one step off, ${cp[2]} if two off, ${cp[3]} if three off.`);
  set('about-reason', `${fp} more for picking the fact that decides it (two are accepted when they are close).`);
  if (S.cfg.lock_call === false) set('about-lock', '');
  set('about-total', `${S.nScored === 5 ? 'Five' : S.nScored} questions, 100 points. Results never count: a good call that lost is still a good call.`);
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
