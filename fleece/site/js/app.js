// FLEECED: the game loop. Loads today's set, walks through ten decisions (two taps each),
// reveals the process grade and what really happened, then the day's score.
// Rules live in core.js (pure functions, mirrored and tested in the pipeline); this file is screens only.
import * as core from './core.js';
import { store } from './store.js';
import { h, decision, clubPanel, pips, callScale, KIND_LABEL } from './view.js';

const root = document.getElementById('app');
const S = { cfg: null, count: 0, liveDay: 0, dayNo: 0, today: '', day: null, answers: [], progress: null, counts: false };

async function getJSON(path) {
  const res = await fetch(path, { cache: 'no-cache' });
  if (!res.ok) throw new Error(`${path}: ${res.status}`);
  return res.json();
}

const pad4 = (n) => String(n).padStart(4, '0');
const sealSeed = (day, n) => `fleeced/${day}/${n}`;
const maxPoints = () => S.cfg.call_points[0] + S.cfg.factor_points;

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
    square: { '🟩': 'green', '🟨': 'yellow', '🟧': 'orange', '🟥': 'red' }[core.square(points, S.cfg)],
    tag: core.outcomeTag(a.call, ans.verdict, ans.result),
    lucky: core.resultWentMyWay(a.call, ans.result),
  };
}

function squaresSoFar() {
  return S.progress.answers.map((_, i) => graded(i).square);
}

// ---------------------------------------------------------------- screens
function intro() {
  show(h('section', { class: 'screen screen-intro' },
    h('p', { class: 'eyebrow' }, 'The daily GM test'),
    h('h1', { class: 'intro-title' }, 'Ten real decisions. No names. No hindsight.'),
    h('ol', { class: 'how' },
      h('li', null, h('strong', null, 'Read the cards.'), ' Every deal here really happened. You see only what the front office knew that day.'),
      h('li', null, h('strong', null, 'Make the call.'), ' Do it, lean yes, lean no, or walk away. Then tap the one thing that matters most.'),
      h('li', null, h('strong', null, 'Get graded on the thinking.'), ' The result is revealed after, with real names. Good calls sometimes lose. That is baseball.')),
    h('button', { class: 'btn btn-primary', 'data-focus': true, onclick: () => { store.setSeenIntro(); question(); } }, 'Start today’s ten')));
}

function question() {
  const i = S.progress.answers.length;
  if (i >= S.day.questions.length) return finish();
  const q = S.day.questions[i];
  let call = null;

  const chipRow = h('div', { class: 'chips', hidden: true },
    h('p', { class: 'prompt' }, 'What matters most here?'),
    h('div', { class: 'chip-row', role: 'group', 'aria-label': 'The factor that matters most' },
      q.chips.map((f) => h('button', { class: 'chip', type: 'button', dataset: { factor: f }, onclick: () => commit(f) }, S.cfg.factors[f] || f))));

  const callButtons = S.cfg.calls.map((label, c) => h('button', {
    class: `call call-${c}`, type: 'button', 'aria-pressed': 'false', dataset: { call: c },
    onclick: () => choose(c),
  }, label));

  function choose(c) {
    call = c;
    callButtons.forEach((b, k) => b.setAttribute('aria-pressed', String(k === c)));
    chipRow.hidden = false;
    bar.classList.add('has-call');
    chipRow.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  }

  function commit(factor) {
    if (call === null) return;
    S.progress.answers.push({ call, factor });
    store.saveDay(S.dayNo, S.progress);
    reveal(i);
  }

  const bar = h('div', { class: 'answer-bar' },
    h('p', { class: 'prompt' }, 'Your call'),
    h('div', { class: 'calls', role: 'group', 'aria-label': 'Your call' }, callButtons),
    chipRow);

  show(h('section', { class: `screen screen-question kind-${q.kind}`, dataset: { kind: q.kind, n: i + 1 } },
    h('header', { class: 'q-head' },
      h('span', { class: 'q-count' }, `${i + 1} / ${S.day.questions.length}`),
      h('span', { class: 'q-kind' }, KIND_LABEL[q.kind]),
      pips(S.day.questions.length, squaresSoFar(), i)),
    clubPanel(q.club),
    h('h2', { class: 'ask' }, q.ask),
    decision(q, null),
    bar));
  keys((n) => {
    if (call === null || chipRow.hidden) { if (n <= S.cfg.calls.length) choose(n - 1); } else if (n <= q.chips.length) commit(q.chips[n - 1]);
  });
}

function reveal(i) {
  const g = graded(i);
  const { q, a, ans } = g;
  const last = i + 1 >= S.day.questions.length;
  const steps = Math.abs(a.call - ans.verdict);
  const keyNames = ans.key.map((k) => S.cfg.factors[k] || k);
  const nextLabel = last ? 'See my score' : 'Next decision';

  const gradeBlock = h('section', { class: `grade grade-${g.square}`, dataset: { points: g.points, sharp: ans.verdict, yours: a.call, steps, factor: g.factorPts ? 'hit' : 'miss' } },
    h('p', { class: 'eyebrow' }, 'The process grade'),
    h('p', { class: 'points' }, h('span', { class: 'points-n' }, String(g.points)), h('span', { class: 'points-of' }, ` / ${maxPoints()}`)),
    callScale(S.cfg.calls, ans.verdict, a.call),
    h('dl', { class: 'grade-lines' },
      h('div', { class: steps === 0 ? 'hit' : 'miss' },
        h('dt', null, 'Sharp call'), h('dd', null, S.cfg.calls[ans.verdict]),
        h('dd', { class: 'yours' }, steps === 0 ? `You nailed it · +${g.callPts}` : `You said ${S.cfg.calls[a.call]} · ${steps} step${steps === 1 ? '' : 's'} off · +${g.callPts}`)),
      h('div', { class: g.factorPts ? 'hit' : 'miss' },
        h('dt', null, 'What mattered most'), h('dd', null, keyNames.join(' or ')),
        h('dd', { class: 'yours' }, g.factorPts ? `You picked it · +${g.factorPts}` : `You picked ${S.cfg.factors[a.factor] || a.factor} · +0`))),
    h('p', { class: 'verdict-line' }, ans.verdict_line),
    h('ul', { class: 'why' }, ans.why.map((w) => h('li', { class: w.key ? 'why-key' : null }, w.text))));

  const happened = h('section', { class: `happened result-${ans.result > 0 ? 'won' : ans.result < 0 ? 'lost' : 'wash'}`, dataset: { tag: g.tag } },
    h('p', { class: 'eyebrow' }, 'What actually happened'),
    h('p', { class: `tag tag-${g.tag}` }, core.TAG_TEXT[g.tag]),
    h('p', { class: 'headline' }, ans.headline),
    h('p', { class: 'result-text' }, ans.result_text),
    ans.club_after ? h('p', { class: 'club-after' }, ans.club_after) : null,
    decision(q, ans));

  show(h('section', { class: `screen screen-reveal kind-${q.kind}`, dataset: { kind: q.kind, n: i + 1 } },
    h('header', { class: 'q-head' },
      h('span', { class: 'q-count' }, `${i + 1} / ${S.day.questions.length}`),
      h('span', { class: 'q-kind' }, KIND_LABEL[q.kind]),
      pips(S.day.questions.length, squaresSoFar(), -1)),
    gradeBlock, happened,
    h('div', { class: 'next-bar' }, h('button', { class: 'btn btn-primary', 'data-focus': true, onclick: () => (last ? finish() : question()) }, nextLabel))));
  keys(null, () => (last ? finish() : question()));
}

function finish() {
  const all = S.progress.answers.map((_, i) => graded(i));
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
  const shareText = core.shareString({ dayNumber: S.dayNo, score, title, points, luck, luckOf, url: S.cfg.site_url || location.origin + location.pathname }, S.cfg);
  const status = h('p', { class: 'share-status', role: 'status' }, '');
  const countdown = h('span', { class: 'countdown' }, '');

  async function share() {
    try {
      if (navigator.share && /Mobi|Android/i.test(navigator.userAgent)) await navigator.share({ text: shareText });
      else { await navigator.clipboard.writeText(shareText); status.textContent = 'Copied. Paste it anywhere.'; }
    } catch (err) {
      status.textContent = shareText; // last resort: show it so it can be copied by hand
    }
  }

  const avg = stats.played ? Math.round(stats.totalScore / stats.played) : 0;
  show(h('section', { class: 'screen screen-end', dataset: { title, score } },
    h('p', { class: 'eyebrow' }, `FLEECED No. ${S.dayNo}${S.counts ? '' : ' · practice'}`),
    h('p', { class: 'score' }, h('span', { class: 'score-n' }, String(score)), h('span', { class: 'score-of' }, ' / 100')),
    h('h1', { class: 'title' }, title),
    h('ol', { class: 'squares', 'aria-label': 'Your ten answers' }, all.map((g) => h('li', { class: `sq sq-${g.square}` }))),
    h('p', { class: 'luck' }, luckOf ? `Luck: ${luck} of ${luckOf} results broke your way.` : 'Luck: every result was a wash.',
      h('span', { class: 'luck-note' }, ' Results never count toward the score.')),
    h('button', { class: 'btn btn-primary', 'data-focus': true, onclick: share }, 'Share my score'),
    status,
    h('dl', { class: 'stats-row' },
      h('div', null, h('dt', null, 'Streak'), h('dd', null, String(core.liveStreak(stats, S.today)))),
      h('div', null, h('dt', null, 'Best streak'), h('dd', null, String(stats.maxStreak))),
      h('div', null, h('dt', null, 'Played'), h('dd', null, String(stats.played))),
      h('div', null, h('dt', null, 'Average'), h('dd', null, String(avg))),
      h('div', null, h('dt', null, 'Best'), h('dd', null, String(stats.best)))),
    h('section', { class: 'recap' }, h('h2', { class: 'eyebrow' }, 'Today’s ten'),
      h('ol', { class: 'recap-list' }, all.map((g) => h('li', { class: `recap-item sq-${g.square}` },
        h('span', { class: 'recap-points' }, `${g.points}`),
        h('span', { class: 'recap-body' }, h('span', { class: 'recap-tag' }, core.TAG_TEXT[g.tag]), h('span', { class: 'recap-head' }, g.ans.headline)))))),
    h('p', { class: 'next-set' }, S.dayNo >= S.count && S.counts ? 'That was the last set we have. More are on the way.' : 'Next set in ', countdown)));
  keys(null, null);
  const tick = () => {
    const ms = core.msUntilNextEasternDay(new Date(), S.cfg.timezone);
    if (core.easternDate(new Date(), S.cfg.timezone) !== S.today) { countdown.textContent = 'now. Reload for the new set.'; return; }
    const s = Math.floor(ms / 1000);
    countdown.textContent = `${String(Math.floor(s / 3600)).padStart(2, '0')}:${String(Math.floor((s % 3600) / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`;
    window.setTimeout(tick, 1000);
  };
  if (!(S.dayNo >= S.count && S.counts)) tick();
}

function notice(title, body, action) {
  show(h('section', { class: 'screen screen-notice' }, h('h1', null, title), h('p', null, body), action || null));
}

// number keys answer, Enter moves on
let keyHandler = null;
function keys(onNumber, onEnter) {
  if (keyHandler) document.removeEventListener('keydown', keyHandler);
  keyHandler = (e) => {
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    if (onNumber && /^[1-9]$/.test(e.key)) onNumber(Number(e.key));
    else if (onEnter && e.key === 'Enter' && document.activeElement.tagName !== 'BUTTON') onEnter();
  };
  document.addEventListener('keydown', keyHandler);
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
  // "today's money" is defined in How it works; the season and rate come with the day files
  const todayNote = document.getElementById('today-note');
  if (todayNote && index.money) {
    todayNote.textContent = ` (${index.money.season}: about $${(index.money.per_win / 1e6).toFixed(1)} million a win)`;
  }
  S.today = core.easternDate(new Date(), S.cfg.timezone);
  S.liveDay = S.cfg.launch_date ? core.daysBetween(S.cfg.launch_date, S.today) + 1 : 1;
  // ?day=12 (or #day-12, for hosts that drop the part after the question mark) plays a set as practice
  const hashDay = (location.hash.match(/^#day-(\d+)$/) || [])[1];
  const asked = Number(new URLSearchParams(location.search).get('day') || hashDay);
  if (asked >= 1 && asked <= S.count) S.dayNo = asked;
  else if (S.liveDay < 1) {
    setHeader();
    return notice('Opening Day is coming.', `The first set drops on ${S.cfg.launch_date}. Until then you can warm up.`,
      h('a', { class: 'btn btn-primary', href: '?day=1' }, 'Play a practice set'));
  } else S.dayNo = Math.min(S.liveDay, S.count);
  S.counts = S.dayNo === S.liveDay;      // only today's set counts toward the streak and lifetime numbers
  S.day = await getJSON(`days/${pad4(S.dayNo)}.json`);
  S.answers = S.day.questions.map((q) => core.unseal(q.sealed, sealSeed(S.day.day, q.n)));
  S.progress = store.day(S.dayNo);
  if (S.progress.answers.length > S.day.questions.length) S.progress = { answers: [], done: false };
  setHeader();
  if (S.liveDay > S.count && !asked) {
    return notice('You are all caught up.', `All ${S.count} sets are out. New ones are on the way.`,
      h('a', { class: 'btn btn-primary', href: `?day=${S.count}` }, 'Replay the latest set'));
  }
  if (S.progress.done || S.progress.answers.length >= S.day.questions.length) return finish();
  if (!store.seenIntro() && S.progress.answers.length === 0) return intro();
  return question();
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
