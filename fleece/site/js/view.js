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

const fmtWar = (x) => (x === null || x === undefined ? '–' : (Object.is(x, -0) ? 0 : x).toFixed(1));

// ---------------------------------------------------------------- scouting cards
function statTable(card) {
  const head = h('tr', null, h('th', { scope: 'col', class: 'when' }, ''), h('th', { scope: 'col' }, card.pt_label),
    h('th', { scope: 'col' }, card.rate_label), h('th', { scope: 'col' }, 'WAR'));
  const rows = card.lines.map((ln) => {
    const label = h('th', { scope: 'row', class: 'when' }, ln.label + (ln.prorated ? ' *' : ''));
    if (!ln.played) return h('tr', { class: 'idle' }, label, h('td', { colspan: 3 }, ln.partial ? 'no big-league games yet' : 'not in the majors'));
    return h('tr', { class: ln.partial ? 'partial' : null }, label, h('td', null, ln.pt),
      h('td', null, ln.rate === null || ln.rate === undefined ? '–' : String(ln.rate)),
      h('td', { class: 'war', dataset: { sign: ln.war < 0 ? 'neg' : ln.war > 0 ? 'pos' : 'zero' } }, fmtWar(ln.war)));
  });
  return h('table', { class: 'stats' }, h('thead', null, head), h('tbody', null, rows));
}

export function playerCard(card, reveal) {
  // reveal: { name, text } once the answer is in
  const el = h('article', { class: `card card-${card.type}${reveal ? ' is-revealed' : ''}`, dataset: { role: card.role ? card.role.toLowerCase() : card.type } });
  if (reveal) el.append(h('p', { class: 'card-name' }, reveal.name));
  if (card.type === 'minor' || card.type === 'ptbnl') {
    el.append(h('h4', { class: 'card-title' }, card.title), h('p', { class: 'card-note' }, card.note));
  } else {
    el.append(h('h4', { class: 'card-title' },
      h('span', { class: 'pos' }, card.pos), h('span', { class: 'age' }, `Age ${card.age}`),
      h('span', { class: 'role' }, card.role)));
    if (card.lines && card.lines.length) {
      el.append(statTable(card));
      if (card.lines.some((l) => l.prorated)) el.append(h('p', { class: 'fine' }, '* shortened season, shown at a 162-game pace'));
    }
    if (card.note) el.append(h('p', { class: 'card-note' }, card.note));
    if (card.type === 'mlb') {
      const facts = [`Career WAR ${fmtWar(card.career_war)}`, `${card.seasons} season${card.seasons === 1 ? '' : 's'} in the majors`];
      el.append(h('p', { class: 'career' }, facts.join(' · ')));
      if (card.honours && card.honours.length) el.append(h('p', { class: 'honours' }, card.honours.join(' · ')));
    }
    if (card.pedigree) el.append(h('p', { class: 'pedigree' }, card.pedigree));
    if (card.control) el.append(h('p', { class: 'control' }, card.control));
    if (card.money) el.append(h('p', { class: 'money' }, card.money));
  }
  if (reveal) el.append(h('p', { class: 'card-after' }, reveal.text));
  return el;
}

export function clubPanel(club) {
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
    club.payroll ? h('p', { class: 'club-payroll' }, club.payroll) : null);
}

function side(title, cards, reveals, cls) {
  return h('section', { class: `side ${cls}` }, h('h3', { class: 'eyebrow' }, title),
    cards.map((c, i) => playerCard(c, reveals ? reveals[i] : null)));
}

// The decision itself: cards for a trade, a signing or a Rule 5 pick. `ans` is null until revealed.
export function decision(q, ans) {
  if (q.kind === 'trade') {
    return h('div', { class: 'deal deal-trade' },
      side('You get', q.get, ans && ans.get, 'gets'),
      side('You give up', q.give, ans && ans.give, 'gives'));
  }
  if (q.kind === 'fa') {
    return h('div', { class: 'deal deal-fa' },
      side('The free agent', [q.player], ans && [ans.player], 'gets'),
      h('section', { class: 'terms' }, h('h3', { class: 'eyebrow' }, 'The contract'),
        h('dl', { class: 'terms-facts' },
          h('div', null, h('dt', null, 'Length'), h('dd', null, `${q.contract.years} year${q.contract.years === 1 ? '' : 's'}`)),
          h('div', null, h('dt', null, 'Paid like'), h('dd', null, `a ${q.contract.paid_wins.toFixed(1)}-win player`)),
          h('div', null, h('dt', null, 'Payroll'), h('dd', null, `${q.contract.payroll_share}% of last season’s`))),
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

// The four calls as a scale, marking the sharp call and the player's own.
export function callScale(calls, sharp, yours) {
  return h('ol', { class: 'scale', 'aria-hidden': 'true' }, calls.map((label, c) => h('li', {
    class: `scale-step scale-${c}${c === sharp ? ' is-sharp' : ''}${c === yours ? ' is-yours' : ''}`,
  }, h('span', { class: 'scale-label' }, label),
  c === sharp ? h('span', { class: 'scale-mark mark-sharp' }, 'Sharp') : null,
  c === yours ? h('span', { class: 'scale-mark mark-yours' }, 'You') : null)));
}
