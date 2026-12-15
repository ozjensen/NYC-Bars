// Screen builders. Every piece of text goes in with textContent, never innerHTML,
// so nothing in a data file can ever run as code.

export function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  if (attrs) {
    for (const [k, v] of Object.entries(attrs)) {
      if (v === null || v === undefined || v === false) continue;
      if (k === 'class') el.className = v;
      else if (k === 'text') el.textContent = v;
      else if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
      else if (k === 'dataset') Object.assign(el.dataset, v);
      else el.setAttribute(k, v === true ? '' : v);
    }
  }
  for (const kid of kids.flat()) {
    if (kid === null || kid === undefined || kid === false) continue;
    el.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
  }
  return el;
}

export const fmtWar = (x) => (x === null || x === undefined ? '–' : (Object.is(x, -0) ? 0 : x).toFixed(1));
const sign = (x) => (x < 0 ? 'neg' : x > 0 ? 'pos' : 'zero');

// ---------------------------------------------------------------- the club strip (bands only, never ranks)
const BAND_LETTER = { strong: 'S', fine: 'F', weak: 'W' };
const POS_NAME = {
  C: 'catcher', '1B': 'first base', '2B': 'second base', '3B': 'third base', SS: 'shortstop', LF: 'left field',
  CF: 'centre field', RF: 'right field', DH: 'designated hitter', SP: 'rotation', RP: 'bullpen',
};

// The positions this move touches, from the cells (the outlined ones), for the folded strip's one line.
function touchedLine(s) {
  const t = s.cells.filter((c) => c.touched).map((c) => c.pos);
  return t.length ? ` Touches ${t.join(', ')}.` : '';
}

export function strip(s, label, fold = false) {
  if (!s) return null;
  if (fold) {
    // fan 12: on the question screen the strip folds to one line (its own summary, from the day file) until tapped
    return h('details', { class: 'strip-fold' },
      h('summary', { class: 'strip-sum' }, h('span', { class: 'strip-sum-text' }, `${s.line}${touchedLine(s)}`),
        h('span', { class: 'strip-sum-more', 'aria-hidden': 'true' }, 'By position')),
      strip(s, label, false));
  }
  return h('figure', { class: 'strip' },
    h('ol', { class: 'strip-cells', 'aria-label': label || 'Your club by position' }, s.cells.map((c) => h('li', {
      class: `cell band-${c.band}${c.touched ? ' is-touched' : ''}`,
      dataset: { band: c.band, pos: c.pos },
      'aria-label': `${POS_NAME[c.pos] || c.pos}: ${c.band}${c.touched ? ', touched by this move' : ''}`,
    }, h('span', { class: 'cell-pos', 'aria-hidden': 'true' }, c.pos),
    h('span', { class: 'cell-band', 'aria-hidden': 'true' }, BAND_LETTER[c.band] || '?')))),
    h('figcaption', { class: 'strip-text' },
      h('span', { class: 'strip-line sr-only' }, s.line),
      s.caption ? h('span', { class: 'strip-caption' }, s.caption) : null,
      s.note ? h('span', { class: 'strip-note' }, s.note) : null));
}

export function clubPanel(club, opts = {}) {
  const wl = club.record && Number.isFinite(club.w) && Number.isFinite(club.l)
    ? h('span', { class: 'club-wl', 'aria-label': `${club.w} wins, ${club.l} losses` },
      h('span', { class: 'wl-w', 'aria-hidden': 'true' }, String(club.w)), h('span', { class: 'wl-sep', 'aria-hidden': 'true' }, '-'), h('span', { class: 'wl-l', 'aria-hidden': 'true' }, String(club.l)))
    : h('span', { class: 'club-wl' }, club.record || '');
  const body = club.record
    ? [h('p', { class: 'club-record' }, h('span', { class: 'club-when' }, club.when), wl),
      h('p', { class: 'club-detail' }, club.detail)]
    : [h('p', { class: 'club-detail' }, club.line)];
  return h('section', { class: `club ${club.in_season ? 'club-in' : 'club-off'}`, 'aria-label': 'Your club',
    dataset: { place: club.place || '', of: club.of || '', left: club.left === undefined ? '' : club.left } },
  h('h3', { class: 'eyebrow' }, `Your club · ${club.month}`),
  body,
  club.payroll ? h('p', { class: 'club-payroll' }, club.payroll) : null,
  strip(club.strip, null, !!opts.fold),
  club.note ? h('p', { class: 'club-note' }, club.note) : null);
}

// ---------------------------------------------------------------- cards
function statTable(card) {
  const head = h('tr', null, h('th', { scope: 'col', class: 'when' }, ''), h('th', { scope: 'col', class: 'war' }, 'WAR'),
    h('th', { scope: 'col' }, card.pt_label), h('th', { scope: 'col' }, card.rate_label));
  const rows = card.lines.map((ln) => {
    const label = h('th', { scope: 'row', class: 'when' }, ln.label + (ln.prorated ? ' *' : ''));
    if (!ln.played) return h('tr', { class: 'idle' }, label, h('td', { colspan: 3 }, ln.partial ? 'no big-league games yet' : 'not in the majors'));
    return h('tr', { class: `${ln.partial ? 'partial' : ''}${ln.coffee ? ' coffee' : ''}`.trim() || null },
      label,
      h('td', { class: 'war', dataset: { sign: sign(ln.war) } }, fmtWar(ln.war)),
      ln.coffee ? h('td', { class: 'coffee-note', colspan: 2 }, 'a cup of coffee') : h('td', null, ln.pt),
      ln.coffee ? null : h('td', null, ln.rate === null || ln.rate === undefined ? '–' : String(ln.rate)));
  });
  return h('table', { class: 'stats' }, h('thead', null, head), h('tbody', null, rows));
}

function prospectTable(card) {
  const pit = card.pt_label === 'IP';
  const SHORT = { 'This season so far': 'Now', 'Last season': 'Last', '2 seasons ago': '2 ago', '3 seasons ago': '3 ago' };
  const head = h('tr', null, h('th', { scope: 'col', class: 'when' }, ''), h('th', { scope: 'col', class: 'lvl' }, 'Lvl'),
    h('th', { scope: 'col' }, card.pt_label), h('th', { scope: 'col' }, card.idx_label),
    h('th', { scope: 'col' }, pit ? 'K%' : 'SO%'), h('th', { scope: 'col' }, 'BB%'));
  const rows = card.lines.map((ln) => {
    const label = h('th', { scope: 'row', class: 'when', title: ln.label }, SHORT[ln.label] || ln.label);
    if (ln.missing) return h('tr', { class: 'idle' }, label, h('td', { colspan: 5 }, ln.missing));
    const v = (x) => (x === null || x === undefined ? '–' : String(x));
    return h('tr', null, label, h('td', { class: 'lvl' }, v(ln.lvl)), h('td', null, v(ln.pt)),
      h('td', { class: 'idx' }, v(ln.idx)), h('td', null, v(ln.so)), h('td', null, v(ln.bb)));
  });
  return h('table', { class: 'stats stats-minor' }, h('thead', null, head), h('tbody', null, rows));
}

function cardHead(card) {
  // a big leaguer's position already says his role (SP, CF); a minor leaguer's (RHP, Hitter) needs it spelled out
  return h('h4', { class: 'card-title' },
    h('span', { class: 'pos' }, card.pos), card.age !== null && card.age !== undefined ? h('span', { class: 'age' }, `Age ${card.age}`) : null,
    card.type === 'mlb' ? null : h('span', { class: 'role' }, card.role));
}

function mlbCard(el, card) {
  el.append(cardHead(card));
  const tags = [card.control, card.pay].filter(Boolean);
  if (tags.length) el.append(h('p', { class: 'tags' }, tags.map((t, i) => h('span', { class: `tag-chip ${i === 0 && card.control ? 'tag-control' : 'tag-pay'}` }, t))));
  if (card.fit) el.append(h('p', { class: 'fit' }, card.fit));
  if (card.lines && card.lines.length) {
    el.append(statTable(card));
    if (card.lines.some((l) => l.prorated)) el.append(h('p', { class: 'fine' }, '* shortened season, shown at a 162-game pace'));
  }
  const facts = [`Career ${fmtWar(card.career_war)} WAR`, `${card.seasons} season${card.seasons === 1 ? '' : 's'}`];
  el.append(h('p', { class: 'career' }, facts.join(' · ')));
  if (card.honours && card.honours.length) el.append(h('p', { class: 'honours' }, card.honours.join(' · ')));
}

function prospectCard(el, card) {
  el.append(cardHead(card));
  el.append(h('p', { class: 'prospect-head' }, card.head));
  el.append(h('p', { class: 'scout' }, h('span', { class: 'scout-label' }, 'Scout: '),
    h('span', { class: `scout-band band-${(card.scout || '').toLowerCase().replace(/[^a-z]+/g, '-')}` }, card.scout)));
  const more = h('details', { class: 'record' }, h('summary', null, 'Scouting record'),
    h('p', { class: 'pedigree' }, card.pedigree),
    card.standing ? h('p', { class: 'standing' }, card.standing) : null,
    card.note ? h('p', { class: 'card-note' }, card.note) : null,
    card.lines && card.lines.length ? prospectTable(card) : null,
    card.lines && card.lines.length ? h('p', { class: 'fine' }, 'Now = this season so far; Last = last season. Lvl = level.') : null,
    card.idx_note ? h('p', { class: 'fine' }, card.idx_note) : null);
  el.append(more);
}

export function playerCard(card, reveal) {
  // reveal: { name, text, odds } once the answer is in
  const el = h('article', { class: `card card-${card.type}${reveal ? ' is-revealed' : ''}`, dataset: { role: card.role ? card.role.toLowerCase() : card.type } });
  if (reveal) el.append(h('p', { class: 'card-name' }, reveal.name));
  if (card.type === 'ptbnl' || card.type === 'minor') {
    el.append(h('h4', { class: 'card-title' }, card.title || 'Player to be named'), h('p', { class: 'card-note' }, card.note || ''));
  } else if (card.type === 'prospect') prospectCard(el, card);
  else mlbCard(el, card);
  if (reveal) {
    el.append(h('p', { class: 'card-after' }, reveal.text));
    if (reveal.odds) el.append(h('p', { class: 'card-odds' }, reveal.odds));
  }
  return el;
}

// At most four player cards show on a question screen (playtest P2); a bigger extra-innings deal folds the
// rest of a side behind one tap. `keep` is how many of this side stay open.
function side(title, cards, reveals, cls, keep = cards.length) {
  const shown = cards.slice(0, keep).map((c, i) => playerCard(c, reveals ? reveals[i] : null));
  const rest = cards.slice(keep);
  const more = rest.length ? h('details', { class: 'more-cards' },
    h('summary', null, `${keep ? `${rest.length} more` : `Show the ${rest.length}`} player${rest.length === 1 ? '' : 's'}`),
    rest.map((c, i) => playerCard(c, reveals ? reveals[keep + i] : null))) : null;
  return h('section', { class: `side ${cls}` }, h('h3', { class: 'eyebrow' }, title), shown, more);
}

const MAX_OPEN_CARDS = 4;
function keepCounts(nGet, nGive) {
  if (nGet + nGive <= MAX_OPEN_CARDS) return [nGet, nGive];
  const give = Math.min(nGive, Math.max(1, MAX_OPEN_CARDS - Math.min(nGet, 2)));
  return [Math.min(nGet, MAX_OPEN_CARDS - give), give];
}

// The GET / GIVE row: the whole deal in one glance.
export function sumRow(sum) {
  if (!sum) return null;
  const col = (label, items, cls) => h('div', { class: `sum-col ${cls}` }, h('span', { class: 'sum-label' }, label),
    h('ul', { class: 'sum-items' }, items.map((t) => h('li', null, t))));
  return h('section', { class: 'sum', 'aria-label': 'The deal at a glance (WAR is last year’s)' },
    col('Get', sum.get || [], 'sum-get'), col('Give', sum.give || [], 'sum-give'));
}

// The decision itself: cards for a trade, a signing or a Rule 5 pick. `ans` is null until revealed.
export function decision(q, ans) {
  if (q.kind === 'trade') {
    const [kg, kv] = q.open || keepCounts(q.get.length, q.give.length);   // q.open: the pipeline folded more to fit P2
    return h('div', { class: 'deal deal-trade' },
      side('You get', q.get, ans && ans.get, 'gets', kg),
      side('You give up', q.give, ans && ans.give, 'gives', kv));
  }
  if (q.kind === 'fa') {
    return h('div', { class: 'deal deal-fa' },
      side('The free agent', [q.player], ans && [ans.player], 'gets'),
      h('section', { class: 'terms' }, h('h3', { class: 'eyebrow' }, 'The contract'),
        h('dl', { class: 'terms-facts' },
          h('div', null, h('dt', null, 'Length'), h('dd', null, `${q.contract.years} year${q.contract.years === 1 ? '' : 's'}`)),
          h('div', null, h('dt', null, 'Ages'), h('dd', null, q.contract.ages)),
          h('div', null, h('dt', null, 'Payroll'), h('dd', null, `${q.contract.payroll_share}%`))),
        h('p', { class: 'terms-line' }, q.contract.text)));
  }
  return h('div', { class: 'deal deal-rule5' },
    side('The player', [q.player], ans && [ans.player], 'gets'),
    h('section', { class: 'terms' }, h('h3', { class: 'eyebrow' }, 'The rule'), h('p', { class: 'terms-line' }, q.rule)));
}

export const KIND_LABEL = { trade: 'Trade', fa: 'Free agent', rule5: 'Rule 5 draft' };

export function pips(total, squares, current) {
  const row = h('ol', { class: 'pips', 'aria-label': `Question ${Math.min(current + 1, total)} of ${total}` });
  for (let i = 0; i < total; i++) {
    row.append(h('li', { class: `pip ${squares[i] ? 'pip-' + squares[i] : ''} ${i === current ? 'pip-now' : ''}` }));
  }
  return row;
}

// The memo: the case for, the case against, the arithmetic. Shown behind "Read the memo".
export function memoBody(m, ans) {
  const bullets = (title, list, cls) => (list && list.length
    ? h('section', { class: `memo-side ${cls}` }, h('h4', { class: 'eyebrow' }, title),
      h('ul', { class: 'memo-list' }, list.map((b) => h('li', null, h('span', { class: 'memo-text' }, b.text),
        b.tag ? ' ' : null, b.tag ? h('span', { class: 'effect', dataset: { sign: b.sign || 'pos' } }, b.tag) : null))))
    : null);
  return [
    bullets('For', m.for, 'memo-for'),
    bullets('Against', m.against, 'memo-against'),
    m.fair ? h('p', { class: 'memo-fair' }, m.fair) : null,
    m.why_young ? h('p', { class: 'memo-young' }, m.why_young) : null,
    m.math && m.math.length ? h('section', { class: 'memo-math' }, h('h4', { class: 'eyebrow' }, 'The arithmetic'),
      h('ul', null, m.math.map((t) => h('li', null, t)))) : null,
    ans.stance ? h('p', { class: 'memo-stance' }, h('span', { class: 'eyebrow' }, 'Your club that day '), ans.stance) : null,
    m.club_after ? h('section', { class: 'memo-after' }, h('h4', { class: 'eyebrow' }, 'Your club after the move'),
      strip(m.club_after, 'Your club after the move')) : null,
  ];
}

// What happened to each man: one named line (his name, a one-line card, what he did next, his odds).
function menLines(ans) {
  const men = ans.kind === 'trade'
    ? [...(ans.get || []).map((x) => ['in', x]), ...(ans.give || []).map((x) => ['out', x])]
    : (ans.player ? [['in', ans.player]] : []);
  return h('ul', { class: 'men' }, men.map(([way, x]) => h('li', { class: `man man-${way}` },
    h('span', { class: 'man-name' }, x.name), ' ',
    x.card ? h('span', { class: 'man-card' }, `(${x.card})`) : null, ' ',
    h('span', { class: 'man-after' }, x.text),
    x.odds ? h('span', { class: 'man-odds' }, ` ${x.odds}`) : null)));
}

// The ledger (pass 3): man by man, what he is worth to a typical club after pay, then the roster fit, the
// club's place in the race and the net. Two lines a man (pass 4: each on one line at 390 px); the numbers add up.
const LEDGER_HEADING = 'Wins after pay, man by man';
function ledgerView(L, barText) {
  const row = (r) => h('li', { class: `lg-row lg-${r.side}` },
    h('p', { class: 'lg-line' }, h('span', { class: 'lg-name' }, r.name), ' ', h('span', { class: 'lg-label' }, r.label),
      ' ', h('span', { class: 'lg-worth', dataset: { sign: r.w < 0 ? 'neg' : 'pos' } }, r.worth)),
    h('p', { class: 'lg-detail' }, r.detail));
  const foot = (r) => h('li', { class: `lg-foot lg-${r.k}` },
    h('p', { class: 'lg-line' }, h('span', { class: 'lg-name' }, r.label), ' ',
      h('span', { class: 'lg-worth', dataset: { sign: r.w < 0 ? 'neg' : 'pos' } }, r.worth)));
  // trades: "You get" over the men coming in, "You give up" over the men leaving
  const heads = L.heads || {};
  const items = [];
  let side = null;
  for (const r of L.rows) {
    if (r.side !== side && heads[r.side]) items.push(h('li', { class: `lg-head lg-head-${r.side}` }, heads[r.side]));
    side = r.side;
    items.push(row(r));
  }
  return h('section', { class: 'ledger' }, h('h4', { class: 'eyebrow', title: L.caption || null }, LEDGER_HEADING),
    h('ul', { class: 'lg-list' }, items, L.foot.map(foot)),
    L.note ? h('p', { class: 'lg-note' }, L.note) : null,
    barText ? h('p', { class: 'lg-note lg-bar' }, barText) : null);
}

// The reveal (playtest P1): the call line, the real names, the summary and the what-if, then the memo
// folded under one tap. info: { calls, call, factorHit, points, tag, tagText, square, picked, scored }.
export function revealView(q, ans, info) {
  const m = ans.memo || {};
  // lock 9d: the points keep the first row's right end; the three calls wrap on the left if they must
  const callLine = h('p', { class: `call-line grade-${info.square}`, dataset: { points: info.points, sharp: ans.verdict, yours: info.call, factor: info.factorHit ? 'hit' : 'miss' } },
    h('span', { class: 'cl-calls' },
      h('span', { class: 'cl-you' }, `You: ${info.calls[info.call]}`), ' ',
      h('span', { class: 'cl-sharp' }, `Sharp: ${info.calls[ans.verdict]}`), ' ',
      h('span', { class: `cl-reason ${info.factorHit ? 'hit' : 'miss'}` }, info.factorHit ? 'Reason ✓' : 'Reason ✗')),
    ' ',
    h('span', { class: 'cl-points' }, info.pointsText),
    info.pullText ? h('span', { class: 'cl-pull' }, info.pullText) : null);
  const top = h('section', { class: 'reveal-top' },
    callLine,
    h('div', { class: 'crowd', hidden: true, dataset: { slot: 'crowd' } }),
    h('h2', { class: 'headline' }, ans.headline),
    h('p', { class: 'headline-meta' }, h('span', { class: 'date' }, ans.date_text), ' ',
      h('span', { class: `tag tag-${info.tag}` }, info.tagText)),
    ans.label ? h('p', { class: 'twist' }, ans.label) : null,
    h('p', { class: 'summary' }, m.summary),
    h('p', { class: 'hinge' }, m.hinge));
  const keyTexts = q.reasons.filter((r) => ans.key.includes(r.f)).map((r) => r.text);
  const memo = h('details', { class: 'memo' }, h('summary', null, 'Read the memo'),
    h('p', { class: 'memo-verdict' }, h('span', { class: 'eyebrow' }, 'Sharp call '), m.verdict),
    h('section', { class: 'memo-key' }, h('h4', { class: 'eyebrow' }, 'What decides it'),
      h('ul', null, keyTexts.map((t) => h('li', { class: 'key-reason' }, t))),
      info.picked && !info.factorHit ? h('p', { class: 'memo-picked' }, `You picked: ${info.picked}`) : null),
    memoBody(m, ans),
    ans.ledger ? ledgerView(ans.ledger, info.barText) : null,
    h('section', { class: 'happened' }, h('h4', { class: 'eyebrow' }, 'What actually happened'),
      h('p', { class: 'result-text' }, ans.result_text),
      ans.club_after ? h('p', { class: 'club-after' }, ans.club_after) : null,
      ans.ledger ? null : menLines(ans)));
  return { top, memo };
}
