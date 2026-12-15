// Renders every question and every reveal of the day files in a real browser and measures them against the
// playability budgets (research/briefs/wf_words_v2.js, P1 and P2). It builds each screen with the game's own
// view.js, the way app.js does, in a plain (not mobile-emulated) window, so a page that runs wider than the
// phone shows up exactly as it would on a narrow desktop window. Usage:
//   node tests/e2e/render_check.cjs [--days all|1,2,3] [--widths 360,390,430] [--looks plain,cardboard,nightgame]
//                                   [--out file.json]
// Exits 1 when any budget is broken; prints the measured distribution of each budget either way.
//
// Budgets (P1, P2 and the 15 December review):
//   question screen: page no wider than the window; no element past the window's edge; no table or text cut
//     off or scrolling sideways; the club panel not collapsed; at most 120 words of prose outside stat cells
//     for a deal of up to two men, 12 more for each further man, never above 168 (stat tables, the strip's cells
//     and screen-reader-only text do not count); at most 4 player cards open; the GET / GIVE row above the call
//     buttons; every reason on at most two lines at 390 and 430 wide, three at 360.
//   reveal: at most 95 words before any tap, 5 more for each man past two, never above 115; at most 160 words
//     behind "Read the memo", not counting the per-man table; the table at most 8 men, each row on its two
//     lines (name line, detail line) at 390 and 430 wide; nothing past the edge.
const { chromium } = require('playwright');
const http = require('http');
const fs = require('fs');
const path = require('path');

const SITE = path.resolve(__dirname, '..', '..', 'site');
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.woff2': 'font/woff2', '.svg': 'image/svg+xml', '.png': 'image/png', '.ico': 'image/x-icon', '.webmanifest': 'application/manifest+json' };
// the reading limits (pipeline/words.py LIMITS; tests/test_words.py checks the copies agree)
const LIMITS = { prose: [120, 12, 168], reveal: [95, 5, 115], memo: 160, tableMen: 8, reasonLines: { 360: 3, 390: 2, 430: 2 } };
const BUDGET = { ...LIMITS, cards: 4, clubMin: 60 };

const arg = (name, dflt) => { const i = process.argv.indexOf(`--${name}`); return i > 0 ? process.argv[i + 1] : dflt; };
const widths = arg('widths', '360,390,430').split(',').map(Number);
const looks = arg('looks', 'plain,cardboard,nightgame').split(',');
const out = arg('out', null);
const daysArg = arg('days', 'all');

function contentPolicy() {
  const toml = fs.readFileSync(path.resolve(SITE, '..', 'netlify.toml'), 'utf8');
  return toml.match(/Content-Security-Policy\s*=\s*"([^"]+)"/)[1];
}
function serve() {
  const csp = contentPolicy();
  return new Promise((resolve) => {
    const server = http.createServer((req, res) => {
      const url = decodeURIComponent(req.url.split('?')[0]);
      const file = path.join(SITE, url === '/' ? 'index.html' : url);
      if (!file.startsWith(SITE) || !fs.existsSync(file) || fs.statSync(file).isDirectory()) { res.writeHead(404); return res.end('not found'); }
      res.writeHead(200, { 'content-type': TYPES[path.extname(file)] || 'application/octet-stream', 'content-security-policy': csp, 'x-content-type-options': 'nosniff' });
      res.end(fs.readFileSync(file));
    });
    server.listen(0, '127.0.0.1', () => resolve(server));
  });
}

// Runs inside the page: builds every screen of the given days and measures it.
async function measureInPage({ days, budget }) {
  const view = await import('/js/view.js');
  const core = await import('/js/core.js');
  const cfg = { ...core.DEFAULT_CONFIG, ...(await (await fetch('config.json')).json()) };
  const { h } = view;
  const W = (s) => (s.match(/[A-Za-z0-9$%½.,'’-]+/g) || []).filter((w) => /[A-Za-z0-9]/.test(w)).length;
  const app = document.getElementById('app');
  const iw = window.innerWidth;
  // inside a closed <details> (other than its summary) an element still reports boxes in Chromium, but is not seen
  const folded = (e) => { for (let p = e; p; p = p.parentElement) { const d = p.parentElement; if (d && d.tagName === 'DETAILS' && !d.open && p.tagName !== 'SUMMARY') return true; } return false; };
  const shown = (e) => e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden' && !folded(e);
  const desc = (e) => `${e.tagName.toLowerCase()}${e.className && typeof e.className === 'string' ? '.' + e.className.trim().split(/\s+/).join('.') : ''}`;
  // words a reader sees: the screen's rendered text less stat tables, the strip's cells and screen-reader text
  const proseWords = (root) => {
    const skip = [...root.querySelectorAll('table, .strip-cells, .sr-only')].filter(shown);
    let n = W(root.innerText);
    for (const e of skip) if (!skip.some((o) => o !== e && o.contains(e))) n -= W(e.innerText);
    return n;
  };
  const edges = (root) => {
    const wide = []; const cut = [];
    for (const e of root.querySelectorAll('*')) {
      if (!shown(e) || e.closest('.sr-only')) continue;
      const r = e.getBoundingClientRect();
      if (r.width > 0 && (r.right > iw + 0.5 || r.left < -0.5)) wide.push(`${desc(e)} ${Math.round(r.left)}..${Math.round(r.right)}`);
      const cs = getComputedStyle(e); const ox = cs.overflowX;
      const grace = ox === 'clip' ? (parseFloat(cs.overflowClipMargin) || 0) * 2 : 0;   // drawn past the edge on purpose
      if (e.clientWidth > 0 && e.scrollWidth > e.clientWidth + 1 + grace && ox !== 'visible') cut.push(`${desc(e)} ${e.scrollWidth}>${e.clientWidth} (${ox})`);
    }
    return { over: document.documentElement.scrollWidth - iw, wide: wide.slice(0, 4), cut: cut.slice(0, 4) };
  };
  // contrast of a text element against the first solid background behind it (WCAG formula; 4.5 to 1 for body text)
  const rgb = (c) => { const m = c.match(/rgba?\(([^)]+)\)/); if (!m) return null; const v = m[1].split(/[ ,/]+/).filter(Boolean).map(Number); return { r: v[0], g: v[1], b: v[2], a: v.length > 3 ? v[3] : 1 }; };
  const lum = (c) => { const f = (x) => { x /= 255; return x <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4; }; return 0.2126 * f(c.r) + 0.7152 * f(c.g) + 0.0722 * f(c.b); };
  const contrast = (el) => {
    const fg = rgb(getComputedStyle(el).color);
    let bg = null;
    for (let p = el; p; p = p.parentElement) { const c = rgb(getComputedStyle(p).backgroundColor); if (c && c.a > 0.5) { bg = c; break; } }
    if (!bg) bg = rgb(getComputedStyle(document.body).backgroundColor) || { r: 255, g: 255, b: 255 };
    const a = lum(fg), b = lum(bg);
    return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
  };
  // lines of a box whose pieces differ in size (the table's name line): pieces that overlap in height share a line
  const rowsOf = (el) => {
    const rg = document.createRange(); rg.selectNodeContents(el);
    const rs = [...rg.getClientRects()].filter((x) => x.width > 1).sort((x, y) => x.top - y.top);
    let n = 0; let bottom = -Infinity;
    for (const r of rs) { if (r.top >= bottom - 2) { n += 1; bottom = r.bottom; } else bottom = Math.max(bottom, r.bottom); }
    return n;
  };
  const scaled = (b, men) => Math.min(b[2], b[0] + b[1] * Math.max(0, men - 2));
  const menIn = (q) => (q.kind === 'trade' ? q.get.length + q.give.length : 1);
  const lines = (el) => { const rg = document.createRange(); rg.selectNodeContents(el); return new Set([...rg.getClientRects()].filter((x) => x.width > 1).map((x) => Math.round(x.top))).size; };

  const res = [];
  for (const d of days) {
    const day = await (await fetch(`days/${String(d).padStart(4, '0')}.json`)).json();
    const nScored = day.scored;
    const nAll = day.questions.length;
    for (const [i, q] of day.questions.entries()) {
      const scored = i < nScored;
      const from = scored ? 0 : nScored; const to = scored ? nScored : nAll;
      const head = h('header', { class: 'q-head' },
        h('span', { class: 'q-section' }, q.section || (scored ? 'Today’s five' : 'Extra innings')),
        h('span', { class: 'q-count' }, `${i - from + 1} / ${to - from}`),
        h('span', { class: 'q-kind' }, view.KIND_LABEL[q.kind]),
        q.label ? h('span', { class: 'q-label' }, q.label) : null,
        view.pips(to - from, [], i - from));
      const callButtons = cfg.calls.map((label, c) => h('button', { class: `call call-${c}`, type: 'button', dataset: { call: c } }, label));
      const reasonBlock = h('section', { class: 'reasons', hidden: true },
        h('h3', { class: 'prompt' }, q.heading),
        h('div', { class: 'reason-list' }, q.reasons.map((r, k) => h('button', { class: 'chip reason', type: 'button' },
          h('span', { class: 'reason-key' }, String(k + 1)), h('span', { class: 'reason-text' }, r.text)))));
      const sec = h('section', { class: `screen screen-question kind-${q.kind}`, dataset: { kind: q.kind, n: i + 1 } },
        head, view.sumRow(q.sum), view.clubPanel(q.club), h('h2', { class: 'ask' }, q.ask), view.decision(q, null),
        h('section', { class: 'call-block' }, h('h3', { class: 'prompt' }, 'Your call'), h('div', { class: 'calls' }, callButtons)),
        reasonBlock);
      app.replaceChildren(sec);
      window.scrollTo(0, 0);
      const R = { d, n: q.n, kind: q.kind, scored: q.scored, men: menIn(q), fails: [] };
      const proseMax = scaled(budget.prose, R.men); const revealMax = scaled(budget.reveal, R.men);
      const reasonMax = budget.reasonLines[iw] || (iw < 390 ? budget.reasonLines[360] : budget.reasonLines[390]);
      R.prose = proseWords(sec);
      R.parts = {};
      for (const [k, sel] of [['head', '.q-head'], ['sum', '.sum'], ['club', '.club'], ['ask', '.ask'], ['cards', '.card'], ['terms', '.terms'], ['eyebrows', '.side > .eyebrow'], ['more', '.more-cards > summary'], ['calls', '.call-block']]) {
        R.parts[k] = [...sec.querySelectorAll(sel)].filter(shown).reduce((n, e) => n + proseWords(e), 0);
      }
      R.cards = [...sec.querySelectorAll('.card')].filter(shown).length;
      const club = sec.querySelector('.club'); R.clubH = club ? Math.round(club.getBoundingClientRect().height) : null;
      const sum = sec.querySelector('.sum'); const calls = sec.querySelector('.calls');
      R.sumAbove = !!sum && sum.getBoundingClientRect().bottom <= calls.getBoundingClientRect().top;
      Object.assign(R, edges(sec));
      // every scouting record opened, to catch tables cut off inside it
      sec.querySelectorAll('details').forEach((x) => { x.open = true; });
      const opened = edges(sec);
      R.cutOpen = opened.cut; R.wideOpen = opened.wide; R.overOpen = opened.over;
      sec.querySelectorAll('details').forEach((x) => { x.open = false; });
      reasonBlock.hidden = false;
      R.reasonLines = [...reasonBlock.querySelectorAll('.reason-text')].map(lines);
      R.reasonTexts = q.reasons.map((r) => r.text);
      R.reasonContrast = Math.min(...[...reasonBlock.querySelectorAll('.reason-text')].map(contrast));
      if (R.reasonContrast < 4.5) R.fails.push(`reason text contrast ${R.reasonContrast.toFixed(2)} to 1 (under 4.5)`);
      R.proseWithReasons = proseWords(sec);
      if (R.over > 0) R.fails.push(`page ${R.over}px wider than the window`);
      if (R.wide.length) R.fails.push(`past the edge: ${R.wide[0]}`);
      if (R.cut.length) R.fails.push(`cut off: ${R.cut[0]}`);
      if (R.overOpen > 0 || R.wideOpen.length || R.cutOpen.length) R.fails.push(`record opened: ${[...R.wideOpen, ...R.cutOpen][0] || R.overOpen + 'px over'}`);
      if (R.clubH !== null && R.clubH < budget.clubMin) R.fails.push(`club panel ${R.clubH}px high`);
      if (R.prose > proseMax) R.fails.push(`${R.prose} words of prose (limit ${proseMax})`);
      if (R.cards > budget.cards) R.fails.push(`${R.cards} cards open`);
      if (!R.sumAbove) R.fails.push('GET / GIVE row not above the calls');
      if (R.reasonLines.some((x) => x > reasonMax)) R.fails.push(`reason on ${Math.max(...R.reasonLines)} lines: ${R.reasonTexts[R.reasonLines.findIndex((x) => x > reasonMax)]}`);
      // a two-line reason still has a tap target of at least 44 px, its number on the first line
      for (const b of reasonBlock.querySelectorAll('.reason')) {
        const bh = b.getBoundingClientRect().height;
        if (bh < 44) R.fails.push(`reason button ${Math.round(bh)}px high`);
        const k = b.querySelector('.reason-key'); const t = b.querySelector('.reason-text');
        if (k && shown(k) && t && lines(t) > 1) {
          const kt = k.getBoundingClientRect().top; const first = Math.min(...[...(() => { const rg = document.createRange(); rg.selectNodeContents(t); return rg.getClientRects(); })()].map((x) => x.top));
          if (kt > first + 12) R.fails.push('reason number not on the first line');
        }
      }

      // the reveal, worst case for length: a wrong call and a missed reason (adds the "You picked" line)
      const ans = core.unseal(q.sealed, `fleeced/${day.day}/${q.n}`);
      const call = (ans.verdict + 2) % 4;
      const miss = q.reasons.find((r) => !ans.key.includes(r.f));
      const tagText = Object.values(core.TAG_TEXT).reduce((a, b) => (b.length > a.length ? b : a));
      const { top, memo } = view.revealView(q, ans, {
        calls: cfg.calls, call, factorHit: false, points: 1, pointsText: scored ? '1 / 20' : '1 / 20 · not counted',
        tag: 'bad_call', tagText, square: 'miss', picked: miss ? miss.text : null, scored,
      });
      const rsec = h('section', { class: `screen screen-reveal kind-${q.kind}` }, head.cloneNode(true), top, memo,
        h('div', { class: 'next-bar' }, h('button', { class: 'btn btn-primary' }, 'Next decision')));
      app.replaceChildren(rsec);
      window.scrollTo(0, 0);
      R.reveal = proseWords(rsec);
      const hb = rsec.querySelector('.headline').getBoundingClientRect();
      R.headlineBottom = Math.round(hb.bottom);
      // the outcome stamp (longest wording): one box, never broken over two lines, never across the date (pass 4
      // check: in Cardboard it broke in two and its border ran through the date)
      const stamp = rsec.querySelector('.tag');
      const dateEl = rsec.querySelector('.headline-meta .date');
      if (stamp) {
        if (stamp.getClientRects().length > 1) R.fails.push('the outcome stamp breaks into pieces');
        if (dateEl) {
          const a = stamp.getBoundingClientRect(); const b = dateEl.getBoundingClientRect();
          const ov = Math.min(a.right, b.right) - Math.max(a.left, b.left) > 1 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 1;
          if (ov) R.fails.push('the outcome stamp overlaps the date');
        }
      }
      const re = edges(rsec);
      memo.open = true;
      const memoAll = proseWords(memo); const memoSummary = W(memo.querySelector('summary').innerText);
      const lgEl = memo.querySelector('.ledger');
      R.memo = memoAll - memoSummary - (lgEl ? proseWords(lgEl) : 0);
      const me = edges(rsec);
      if (R.reveal > revealMax) R.fails.push(`reveal ${R.reveal} words before a tap (limit ${revealMax})`);
      if (R.memo > budget.memo) R.fails.push(`memo ${R.memo} words`);
      if (R.headlineBottom > 844) R.fails.push(`headline ends at ${R.headlineBottom}px`);
      // the ledger (pass 3): drawn for every trade and signing, one row per man, the worth on the name line
      if (q.kind !== 'rule5') {
        const lg = memo.querySelector('.ledger');
        const rows = lg ? lg.querySelectorAll('.lg-row').length : 0;
        if (!lg || !ans.ledger || rows !== ans.ledger.rows.length) R.fails.push(`ledger missing or short (${rows} rows)`);
        else {
          if (rows > budget.tableMen) R.fails.push(`table of ${rows} men (limit ${budget.tableMen})`);
          if (iw >= 390) {
            for (const li of lg.querySelectorAll('.lg-row')) {
              for (const part of li.querySelectorAll('.lg-line, .lg-detail')) if (rowsOf(part) > 1) R.fails.push(`table row runs past its two lines: ${part.innerText.slice(0, 50)}`);
            }
          }
          for (const li of lg.querySelectorAll('.lg-row, .lg-foot')) {
            const line = li.querySelector('.lg-line'); const w = li.querySelector('.lg-worth');
            if (!w || !line || w.getBoundingClientRect().right > line.getBoundingClientRect().right + 1) R.fails.push('ledger worth spills past its line');
          }
        }
      }
      for (const [where, e] of [['reveal', re], ['memo', me]]) {
        if (e.over > 0) R.fails.push(`${where} ${e.over}px wider than the window`);
        if (e.wide.length) R.fails.push(`${where} past the edge: ${e.wide[0]}`);
        if (e.cut.length) R.fails.push(`${where} cut off: ${e.cut[0]}`);
      }
      delete R.reasonTexts;
      res.push(R);
    }
  }
  return res;
}

function dist(v) {
  if (!v.length) return 'n=0';
  const s = [...v].sort((a, b) => a - b);
  const q = (p) => s[Math.min(s.length - 1, Math.floor(p * s.length))];
  return `n=${s.length} min ${s[0]} median ${q(0.5)} p90 ${q(0.9)} max ${s[s.length - 1]}`;
}

(async () => {
  const index = JSON.parse(fs.readFileSync(path.join(SITE, 'days', 'index.json'), 'utf8'));
  const days = daysArg === 'all' ? [...Array(index.days).keys()].map((k) => k + 1) : daysArg.split(',').map(Number);
  const server = await serve();
  const base = `http://127.0.0.1:${server.address().port}/`;
  const browser = await chromium.launch();
  const all = {};
  let failed = 0;
  for (const look of looks) {
    for (const w of widths) {
      const ctx = await browser.newContext({ viewport: { width: w, height: 844 } });
      await ctx.addInitScript(() => { try { localStorage.setItem('fleeced:v1:intro', 'true'); } catch (e) { /* private mode */ } });
      const page = await ctx.newPage();
      const errors = [];
      page.on('pageerror', (e) => errors.push(String(e)));
      page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
      await page.goto(`${base}?day=1&theme=${look === 'plain' ? 'default' : look}`);
      await page.waitForSelector('.screen');
      await page.evaluate(() => document.fonts.ready);
      const rows = await page.evaluate(measureInPage, { days, budget: BUDGET });
      await ctx.close();
      const key = `${look}-${w}`;
      all[key] = { errors, rows };
      const bad = rows.filter((r) => r.fails.length);
      failed += bad.length + errors.length;
      const S = rows.filter((r) => r.scored);
      console.log(`== ${key}: ${rows.length} questions, ${bad.length} with a broken budget, ${errors.length} page errors`);
      console.log(`   question prose (scored) ${dist(S.map((r) => r.prose))} | extras ${dist(rows.filter((r) => !r.scored).map((r) => r.prose))}`);
      console.log(`   with the reasons open ${dist(rows.map((r) => r.proseWithReasons))} | cards open ${dist(rows.map((r) => r.cards))} | club panel px ${dist(rows.map((r) => r.clubH || 0))}`);
      console.log(`   reason text contrast (to 1) ${dist(rows.map((r) => Math.round(r.reasonContrast * 10) / 10))}`);
      const rl = rows.flatMap((r) => r.reasonLines);
      console.log(`   reasons on one line ${rl.filter((x) => x <= 1).length}, two ${rl.filter((x) => x === 2).length}, more ${rl.filter((x) => x > 2).length} of ${rl.length} | reveal before a tap ${dist(rows.map((r) => r.reveal))} | memo ${dist(rows.map((r) => r.memo))} | headline bottom ${dist(rows.map((r) => r.headlineBottom))}`);
      for (const r of bad.slice(0, 6)) console.log(`   FAIL day ${r.d} q${r.n} ${r.kind}: ${r.fails.join('; ')}`);
      for (const e of errors.slice(0, 3)) console.log(`   PAGE ERROR ${e}`);
    }
  }
  await browser.close();
  server.close();
  if (out) fs.writeFileSync(out, JSON.stringify(all));
  console.log(failed ? `RENDER CHECK FAILED: ${failed} problems` : 'RENDER CHECK PASSED');
  process.exit(failed ? 1 : 0);
})().catch((e) => { console.error(String(e.stack || e)); process.exit(2); });
