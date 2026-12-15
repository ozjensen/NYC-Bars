// Plays one full day in a phone-sized browser (390 x 844), the way a person would: Today's five, the
// end screen, a reopened reveal, then every Extra inning. Checks the game against the rules computed
// independently from the day file. Usage:
//   node tests/e2e/play_day.cjs [day] [strategy] [screenshot-dir] [look]
// strategy: perfect | lazy | mixed (default mixed). look: plain | cardboard | nightgame (default: whatever
// the site opens in, which is nightgame). Starts its own local server on the site/ folder.
const { chromium } = require('playwright');
const http = require('http');
const fs = require('fs');
const path = require('path');

const SITE = path.resolve(__dirname, '..', '..', 'site');
const day = Number(process.argv[2] || 1);
const strategy = process.argv[3] || 'mixed';
const shots = process.argv[4] && process.argv[4] !== '-' ? process.argv[4] : null;
const look = process.argv[5] || null;
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.woff2': 'font/woff2', '.svg': 'image/svg+xml', '.png': 'image/png', '.ico': 'image/x-icon', '.webmanifest': 'application/manifest+json' };

function contentPolicy() {
  const toml = fs.readFileSync(path.resolve(SITE, '..', 'netlify.toml'), 'utf8');
  const m = toml.match(/Content-Security-Policy\s*=\s*"([^"]+)"/);
  if (!m) throw new Error('netlify.toml has no Content-Security-Policy line');
  return m[1];
}

function serve() {
  const csp = contentPolicy();
  return new Promise((resolve) => {
    const server = http.createServer((req, res) => {
      const url = decodeURIComponent(req.url.split('?')[0]);
      const file = path.join(SITE, url === '/' ? 'index.html' : url);
      if (!file.startsWith(SITE) || !fs.existsSync(file)) { res.writeHead(404); return res.end('not found'); }
      res.writeHead(200, { 'content-type': TYPES[path.extname(file)] || 'application/octet-stream', 'content-security-policy': csp, 'x-content-type-options': 'nosniff' });
      res.end(fs.readFileSync(file));
    });
    server.listen(0, '127.0.0.1', () => resolve(server));
  });
}

function assert(cond, msg) { if (!cond) { throw new Error('CHECK FAILED: ' + msg); } }
const words = (s) => (s.match(/[A-Za-z0-9$%½.,'’-]+/g) || []).filter((w) => /[A-Za-z0-9]/.test(w)).length;
// the reading limits (pipeline/words.py LIMITS; tests/test_words.py checks the two copies agree)
const LIMITS = { prose: [120, 12, 168], reveal: [95, 5, 115], memo: 160, tableMen: 8, reasonLines: { 360: 3, 390: 2, 430: 2 } };
const scaled = (b, men) => Math.min(b[2], b[0] + b[1] * Math.max(0, men - 2));
const menIn = (q) => (q.kind === 'trade' ? q.get.length + q.give.length : 1);
const COACH = ['Do it = clearly worth it. Lean yes = a small win.',
  'The reason that counts is the one that would flip the answer if you took it away.'];

(async () => {
  const tmp = path.join(require('os').tmpdir(), `core-${process.pid}.mjs`);
  fs.copyFileSync(path.join(SITE, 'js', 'core.js'), tmp);
  const core = await import('file://' + tmp);
  const cfg = { ...core.DEFAULT_CONFIG, ...JSON.parse(fs.readFileSync(path.join(SITE, 'config.json'), 'utf8')) };
  const data = JSON.parse(fs.readFileSync(path.join(SITE, 'days', String(day).padStart(4, '0') + '.json'), 'utf8'));
  const answers = data.questions.map((q) => core.unseal(q.sealed, `fleeced/${data.day}/${q.n}`));
  const nScored = data.scored;

  const server = await serve();
  const base = `http://127.0.0.1:${server.address().port}/`;
  const browser = await chromium.launch();
  // not isMobile: mobile emulation shrinks an over-wide page to fit and hid a Nightgame overflow (15 December review)
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: shots ? 2 : 1, isMobile: false, hasTouch: true });
  const page = await ctx.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
  const txt = (sel) => page.$eval(sel, (el) => el.textContent);
  const tag = look ? `${look}-` : '';
  const snap = async (name, full = true) => { if (shots) { fs.mkdirSync(shots, { recursive: true }); await page.screenshot({ path: path.join(shots, `${tag}${name}.png`), fullPage: full }); } };
  const noOverflow = async (where) => {
    for (const w of [360, 390, 430]) {
      await page.setViewportSize({ width: w, height: 844 });
      const over = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
      assert(over <= 0, `${where}: the page is ${over}px wider than a ${w}px phone`);
    }
    await page.setViewportSize({ width: 390, height: 844 });
  };

  const q = look === 'plain' ? '&theme=default' : look ? `&theme=${look}` : '';
  await page.goto(`${base}?day=${day}${q}`);
  const want = look === 'plain' ? null : (look || 'nightgame');
  assert(await page.evaluate((t) => (t ? document.documentElement.dataset.theme === t && document.getElementById('theme-css').getAttribute('href').includes(t)
    : !document.documentElement.dataset.theme && document.getElementById('theme-css').getAttribute('href') === 'css/theme.css'), want), `the ${want || 'plain'} look did not load`);
  await page.waitForSelector('.screen');
  if (await page.$('.screen-intro')) { await snap('00-intro'); await page.click('.screen-intro .btn'); }

  const picked = [];
  const shotKind = {};
  async function playOne(i) {
    const qd = data.questions[i];
    const a = answers[i];
    await page.waitForSelector(`.screen-question[data-n="${i + 1}"]`);
    // BLIND: before answering, no name, club or year is on screen
    const text = await page.innerText('#app');
    const low = text.toLowerCase();
    const names = [...(a.get || []), ...(a.give || []), ...(a.player ? [a.player] : [])].map((p) => p.name).filter((n) => n && n !== 'PTBNL');
    for (const n of names) assert(!low.includes(n.toLowerCase()), `q${qd.n}: the name ${n} is on screen before the answer`);
    assert(!low.includes(a.me.toLowerCase()), `q${qd.n}: the club ${a.me} is on screen before the answer`);
    assert(!/\b(19|20)\d\d\b/.test(text), `q${qd.n}: a year is on screen before the answer`);
    assert(!/\b(buyer|seller)\b/i.test(text), `q${qd.n}: the club's stance shows before the answer`);
    assert((await page.$$('.call')).length === 4, 'four call buttons');
    assert(await page.$eval('.reasons', (el) => el.hidden), 'reasons are hidden until a call is made');
    // the strip: a band per cell shown as a letter too, cells at least 28px wide
    const cells = await page.$$eval('.strip .cell', (els) => els.map((e) => ({ w: e.getBoundingClientRect().width, band: e.dataset.band, letter: e.querySelector('.cell-band').textContent })));
    if (qd.club.strip) {
      assert(cells.length === qd.club.strip.cells.length, 'every strip cell is drawn');
      for (const c of cells) {
        assert(c.w >= 28, `q${qd.n}: a strip cell is ${c.w}px wide`);
        assert({ strong: 'S', fine: 'F', weak: 'W' }[c.band] === c.letter, 'a band shows its letter');
      }
    }
    await noOverflow(`q${qd.n}`);
    // P2: the GET / GIVE row comes first, above the club panel and the calls; at most four cards open
    const qorder = await page.$$eval('.screen-question > *', (els) => els.map((e) => e.className.split(' ')[0]));
    assert(qorder.indexOf('sum') === 1 && qorder.indexOf('sum') < qorder.indexOf('call-block'), `GET/GIVE row at the top: ${qorder.join(', ')}`);
    const openCards = await page.$$eval('.screen-question .card', (els) => els.filter((e) => !e.closest('details:not([open])')).length);
    assert(openCards <= 4, `q${qd.n}: ${openCards} cards open`);

    let call; let factor;
    const fs_ = qd.reasons.map((r) => r.f);
    if (strategy === 'perfect') { call = a.verdict; factor = a.key[0]; } else if (strategy === 'lazy') { call = 1; factor = fs_[0]; } else { call = (a.verdict + [0, 1, 0, 2, 0, 3, 1, 0, 2, 0][i]) % 4; factor = i % 3 === 0 ? fs_.find((c) => !a.key.includes(c)) || fs_[0] : a.key[0]; }
    const kindShot = qd.kind;
    if (!shotKind[kindShot]) { await snap(`01-question-${kindShot}`); }
    const locked = cfg.lock_call !== false;
    // keys 1-4 make the call; with lock_call off, changing your mind before the second tap is allowed
    if (!locked) await page.keyboard.press(String(((call + 1) % 4) + 1));
    await page.click(`.call[data-call="${call}"]`);
    assert(await page.$eval(`.call[data-call="${call}"]`, (el) => el.getAttribute('aria-pressed') === 'true'), 'chosen call is marked');
    assert((await page.$$('.call[aria-pressed="true"]')).length === 1, 'only one call is marked');
    if (locked) {
      // the call locks on the first tap: the other three are disabled and a tap on one changes nothing
      const lockState = () => page.$$eval('.call', (els) => els.map((e) => ({ c: Number(e.dataset.call), on: e.getAttribute('aria-pressed') === 'true', off: e.disabled, tab: e.tabIndex, op: Number(getComputedStyle(e).opacity) })));
      let st = await lockState();
      assert(st.filter((b) => b.off).length === 3 && !st[call].off, `q${qd.n}: the three calls not chosen are disabled`);
      assert(st.filter((b) => b.off).every((b) => b.op < 0.7), `q${qd.n}: the disabled calls are dimmed`);
      if (i === 0) {
        const other = (call + 2) % 4;
        await page.$eval(`.call[data-call="${other}"]`, (el) => el.click());
        await page.click(`.call[data-call="${other}"]`, { force: true });
        st = await lockState();
        assert(st[call].on && !st[other].on, `q${qd.n}: a tap on another call changed a locked call`);
        assert((await page.$eval('.calls', (el) => el.getAttribute('aria-label'))).includes('locked'), 'the call group says the call is locked');
        // a reload keeps the call locked and the reasons showing
        await page.reload();
        await page.waitForSelector(`.screen-question[data-n="${i + 1}"]`);
        st = await lockState();
        assert(st[call].on && st.filter((b) => b.off).length === 3, `q${qd.n}: after a reload the call is still locked`);
        assert(!(await page.$eval('.reasons', (el) => el.hidden)), `q${qd.n}: after a reload the reasons still show`);
        await snap('01b-call-locked', false);
      }
    }
    const shown = await page.$$eval('.reason', (els) => els.map((e) => ({ f: e.dataset.factor, t: e.querySelector('.reason-text').textContent, w: e.getBoundingClientRect().width })));
    assert(JSON.stringify(shown.map((r) => r.f)) === JSON.stringify(fs_), 'reasons match the day file');
    assert(shown.every((r, k) => r.t === qd.reasons[k].text), 'reason wording matches the day file');
    const layout = await page.evaluate(() => {
      const r = document.querySelector('.reasons');
      const deal = document.querySelector('.deal');
      const calls = document.querySelector('.calls');
      let el = r; let sticky = false;
      while (el) { const p = getComputedStyle(el).position; if (p === 'sticky' || p === 'fixed') sticky = true; el = el.parentElement; }
      return { below: r.getBoundingClientRect().top >= deal.getBoundingClientRect().bottom - 1, afterCalls: r.getBoundingClientRect().top >= calls.getBoundingClientRect().bottom - 1, sticky, width: r.getBoundingClientRect().width };
    });
    assert(layout.below && layout.afterCalls && !layout.sticky, 'reasons sit inline under the cards and the calls, not in a dock');
    assert(shown.every((r) => r.w >= layout.width - 2), 'reasons are full-width buttons');
    if (!shotKind[kindShot]) { shotKind[kindShot] = true; await snap(`02-reasons-open-${kindShot}`, false); }
    // keys 1-4 then pick the reason
    await page.keyboard.press(String(fs_.indexOf(factor) + 1));
    await page.waitForSelector('.screen-reveal');
    picked.push({ call, factor });

    // P1: the call line, the headline inside the first screen and clear of the Next bar, summary and hinge,
    // the memo closed
    const pts = core.questionScore(call, factor, a, cfg);
    const linePts = await txt('.cl-points');
    if (i < nScored) assert(linePts === `${core.displayPoints(pts, nScored, cfg)} / ${core.displayPoints(10, nScored, cfg)}`, `q${qd.n}: shows "${linePts}"`);
    else assert(linePts.endsWith('· not counted'), `extras say not counted, saw "${linePts}"`);
    const geo = await page.evaluate(() => {
      const hl = document.querySelector('.screen-reveal .headline').getBoundingClientRect();
      const bar = document.querySelector('.next-bar').getBoundingClientRect();
      return { top: hl.top, bottom: hl.bottom, bar: bar.top };
    });
    assert(geo.bottom <= 844 && geo.bottom <= geo.bar, `q${qd.n}: the headline ends at ${geo.bottom}px; the Next bar starts at ${geo.bar}px`);
    assert(await page.$eval('details.memo', (el) => !el.open), 'the memo is closed by default');
    const revealText = await page.innerText('.reveal-top');
    const rl = revealText.toLowerCase();       // a look may print some parts in capitals
    const revMax = scaled(LIMITS.reveal, menIn(qd));
    assert(words(revealText) <= revMax, `q${qd.n}: ${words(revealText)} words on the reveal before any tap (at most ${revMax})`);
    assert(rl.includes(`you: ${cfg.calls[call].toLowerCase()}`), `q${qd.n}: the call shown is the one tapped`);
    assert(rl.includes(a.headline.toLowerCase()), `q${qd.n}: headline with real names is shown`);
    assert(rl.includes(a.memo.summary.toLowerCase()) && rl.includes(a.memo.hinge.toLowerCase()), 'summary and hinge are shown');
    assert(rl.includes(core.TAG_TEXT[core.outcomeTag(call, a.verdict, a.result)].toLowerCase()), 'the outcome tag is shown');
    assert(rl.includes(cfg.calls[a.verdict].toLowerCase()), 'the sharp call is shown');
    assert(!(await page.$('.coach')), 'the coach mark is not on the reveal itself');
    if (i === 0) await snap('03-reveal-first', false);
    await page.click('details.memo summary');
    const memoText = await page.innerText('details.memo');
    for (const n of names) assert(memoText.toLowerCase().includes(n.toLowerCase()), `q${qd.n}: ${n} is named in the memo`);
    // prose only, as tests/e2e/render_check.cjs counts it: not the strip's cells nor its screen-reader line
    // the per-man table (the ledger) is a table: not counted as memo prose (pass 4)
    const skipText = await page.$$eval('details.memo .strip-cells, details.memo .sr-only, details.memo table, details.memo .ledger', (els) => els.map((e) => e.innerText).join(' '));
    const memoWords = words(memoText) - words(skipText) - words('Read the memo');
    assert(memoWords <= LIMITS.memo, `q${qd.n}: ${memoWords} words in the memo`);
    assert((await page.$$('details.memo .card')).length === 0, 'the full cards are not repeated in the reveal');
    if (qd.kind !== 'rule5') {   // the ledger: one row per man, and its lines add up to its net
      const rows = await page.$$eval('details.memo .ledger .lg-row', (els) => els.length);
      assert(a.ledger && rows === a.ledger.rows.length, `q${qd.n}: the ledger shows every man (${rows})`);
      const shown = await page.$$eval('details.memo .ledger .lg-worth', (els) => els.map((e) => parseFloat(e.textContent)));
      const net = shown.pop();
      assert(Math.abs(Math.round(shown.reduce((x, y) => x + y, 0) * 10) / 10 - net) < 1e-9, `q${qd.n}: the ledger adds up`);
    }
    if (!shotKind['memo-' + qd.kind]) { shotKind['memo-' + qd.kind] = true; await snap(`03-reveal-memo-open-${qd.kind}`); }
    await noOverflow(`q${qd.n} memo open`);
    await page.click('details.memo summary');
    if (i === 2) {      // reload mid-game: progress must survive and nothing may be re-asked
      await page.reload();
      await page.waitForSelector('.screen-question');
      const count = await txt('.q-count');
      assert(count.startsWith(`${i + 2} /`), `after a reload the game resumes at question ${i + 2}, saw "${count}"`);
      return;
    }
    await page.click('.next-bar .btn');
    // P8: once, after a player's first reveal, the coach mark on its own short screen
    if (i === 0) {
      await page.waitForSelector('.screen-coach');
      const coach = await page.$$eval('.coach p', (els) => els.map((e) => e.textContent));
      assert(JSON.stringify(coach) === JSON.stringify(COACH), `the coach mark says the P8 lines, saw ${JSON.stringify(coach)}`);
      await snap('03b-coach', false);
      await page.click('.screen-coach .btn');
    } else assert(!(await page.$('.screen-coach')), 'the coach mark shows only once');
  }

  for (let i = 0; i < nScored; i++) await playOne(i);

  await page.waitForSelector('.screen-end');
  const points = picked.map((p, i) => core.questionScore(p.call, p.factor, answers[i], cfg));
  const score = core.dayScore(points, cfg);
  const title = core.gmTitle(score, cfg);
  assert(Number(await txt('.score-n')) === score, `end screen score should be ${score}`);
  assert((await txt('.title')) === title, `title should be ${title}`);
  assert((await page.$$('.squares .sq')).length === nScored, `${nScored} squares`);
  // P10: the order of the end screen
  const order = await page.$$eval('.screen-end > *', (els) => els.map((e) => e.className || e.tagName));
  const at = (c) => order.findIndex((x) => x.split(' ').includes(c));
  // the set the calendar serves today counts and carries no practice label; any other day is practice
  const practice = (await txt('#day-no')).includes('practice');
  assert(at('score') < at('btn-primary') && at('btn-primary') < at('recap') && at('recap') < at('btn-extra') && (!practice || at('btn-extra') < at('practice')), `end screen order: ${order.join(', ')}`);
  assert(at('luck') === -1, 'no luck line');
  const tiles = await page.$$eval('.stats-row dd', (els) => els.map((e) => e.textContent));
  assert(tiles.every((t) => t !== '0'), 'zero tiles are hidden');
  if (practice) assert((await txt('.practice')) === 'Practice: not counted', 'a practice set says so');
  else assert(!(await page.$('.practice')), 'the live set is not marked practice');
  const rows = await page.$$('.recap-item');
  assert(rows.length === nScored, 'one row per scored question');
  await ctx.grantPermissions(['clipboard-read', 'clipboard-write']);
  await page.click('.screen-end .btn-primary');
  await page.waitForFunction(() => document.querySelector('.share-status').textContent.length > 0);
  let shared = await txt('.share-status');
  try { shared = await page.evaluate(() => navigator.clipboard.readText()); } catch (e) { /* the page prints the text instead */ }
  const callPts = picked.map((p, i) => core.callPoints(p.call, answers[i].verdict, cfg));
  const hits = picked.map((p, i) => core.factorPoints(p.factor, answers[i].key, cfg) > 0);
  const badBeats = picked.filter((p, i) => core.outcomeTag(p.call, answers[i].verdict, answers[i].result) === 'good_bad_beat').length;
  const expectShare = core.shareString({ dayNumber: day, score, title, callPts, factorHits: hits, badBeats, url: base, today: !practice }, cfg);
  assert(shared.trim() === expectShare, `share text is wrong:\n${shared}\nexpected:\n${expectShare}`);
  assert(!/Luck/.test(shared) && shared.includes(`?day=${day}`) === practice, 'share: no luck line, and the day in the link only for a practice set');
  for (const a of answers) for (const p of [...(a.get || []), ...(a.give || []), ...(a.player ? [a.player] : [])]) assert(!shared.includes(p.name), 'share string has no spoilers');
  await snap('04-end');
  await noOverflow('end screen');
  // tap a row to reopen its reveal, then back
  await page.click('.recap-item');
  await page.waitForSelector('.screen-reveal');
  assert((await txt('.next-bar .btn')) === 'Back to results', 'a reopened reveal leads back to the results');
  await page.click('.next-bar .btn');
  await page.waitForSelector('.screen-end');

  // Extra innings: not scored, the score does not move
  if (data.questions.length > nScored) {
    await page.click('.btn-extra');
    for (let i = nScored; i < data.questions.length; i++) {
      await playOne(i);
    }
    await page.waitForSelector('.screen-end');
    assert(Number(await txt('.score-n')) === score, 'Extra innings never change the score');
    assert(await page.$eval('.btn-extra', (el) => el.disabled), 'Extra innings: all played');
  }
  // a finished day stays finished after a reload
  await page.reload();
  await page.waitForSelector('.screen-end');
  assert(Number(await txt('.score-n')) === score, 'score survives a reload');
  await page.click('#about-open');
  const about = await txt('#about');
  assert(about.includes('obtained free of charge from and is copyrighted by Retrosheet'), 'Retrosheet notice in the dialog');
  assert(about.includes('Chadwick Baseball Bureau'), 'Chadwick credit in the dialog');
  assert(!/most%|a little wins|half%/.test(about), 'How it works figures are filled from the data');
  await snap('05-about', false);
  const foot = await txt('footer');
  assert(foot.includes('The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".'), 'Retrosheet notice in the footer, word for word');
  assert(foot.includes('Chadwick Baseball Bureau'), 'Chadwick credit in the footer');
  assert(errors.length === 0, 'browser errors: ' + errors.join(' | '));

  // with lock_call false in the config (served patched here) the call can still be changed before the reason
  let unlockedOk = null;
  if (cfg.lock_call !== false) {
    const ctx2 = await browser.newContext({ viewport: { width: 390, height: 844 }, hasTouch: true });
    await ctx2.route('**/config.json', (route) => route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ ...JSON.parse(fs.readFileSync(path.join(SITE, 'config.json'), 'utf8')), lock_call: false }) }));
    const p2 = await ctx2.newPage();
    await p2.goto(`${base}?day=${day}${q}`);
    await p2.waitForSelector('.screen');
    if (await p2.$('.screen-intro')) await p2.click('.screen-intro .btn');
    await p2.waitForSelector('.screen-question[data-n="1"]');
    await p2.click('.call[data-call="0"]');
    assert((await p2.$$eval('.call', (els) => els.filter((e) => e.disabled).length)) === 0, 'with lock_call false no call is disabled');
    await p2.click('.call[data-call="3"]');
    const on = await p2.$$eval('.call', (els) => els.filter((e) => e.getAttribute('aria-pressed') === 'true').map((e) => Number(e.dataset.call)));
    assert(JSON.stringify(on) === '[3]', `with lock_call false the call can be changed, saw ${JSON.stringify(on)}`);
    assert(!(await p2.$eval('#about-lock', (el) => el.textContent)), 'with lock_call false How it works does not say the call locks');
    unlockedOk = true;
    await ctx2.close();
  }

  // two tabs open on the same question BEFORE the first tap: a call tapped in one cannot be changed from the
  // other, whether the other tab hears the change (the storage event) or not (the event blocked here)
  let twoTabsOk = null;
  if (cfg.lock_call !== false) {
    const ctx3 = await browser.newContext({ viewport: { width: 390, height: 844 }, hasTouch: true });
    const open = async (deaf) => {
      const p = await ctx3.newPage();
      p.on('pageerror', (e) => errors.push(String(e)));
      if (deaf) await p.addInitScript(() => window.addEventListener('storage', (e) => e.stopImmediatePropagation(), true));
      await p.goto(`${base}?day=${day}${q}`);
      await p.waitForSelector('.screen');
      if (await p.$('.screen-intro')) await p.click('.screen-intro .btn');
      await p.waitForSelector('.screen-question[data-n="1"]');
      return p;
    };
    const pressed = (p) => p.$$eval('.call', (els) => els.filter((e) => e.getAttribute('aria-pressed') === 'true').map((e) => Number(e.dataset.call)));
    const saved = (p) => p.evaluate((d) => JSON.parse(localStorage.getItem(`fleeced:v1:day2:${d}`) || 'null'), day);
    const tabA = await open(false);
    const tabB = await open(false);
    const tabC = await open(true);
    await tabA.click('.call[data-call="0"]');
    await tabA.waitForSelector('.reasons:not([hidden])');
    // tab B hears the change and redraws with the call locked
    await tabB.waitForFunction(() => document.querySelector('.call[data-call="0"]').getAttribute('aria-pressed') === 'true');
    assert(JSON.stringify(await pressed(tabB)) === '[0]', 'a second tab shows the call locked in the first');
    await tabB.click('.call[data-call="3"]', { force: true });
    assert(JSON.stringify(await pressed(tabB)) === '[0]', 'a second tab cannot change a call locked in the first');
    // tab C never hears it: its first tap re-reads the saved call and follows it
    await tabC.click('.call[data-call="3"]');
    assert(JSON.stringify(await pressed(tabC)) === '[0]', `a stale tab cannot make a different call, saw ${JSON.stringify(await pressed(tabC))}`);
    assert((await saved(tabC)).pending.call === 0, 'the saved call is still the first tab\'s');
    // commit the reason from the stale tab: the answer saved is the locked call
    await tabC.click('.reason >> nth=0');
    await tabC.waitForSelector('.screen-reveal');
    const st = await saved(tabC);
    assert(st.answers[0] && st.answers[0].call === 0 && !st.pending, `the answer saved from another tab keeps the locked call: ${JSON.stringify(st)}`);
    // tab A, still on the question, hears the answer and moves to the reveal; a late tap there changes nothing
    await tabA.waitForSelector('.screen-reveal');
    assert((await saved(tabA)).answers[0].call === 0, 'the answer stays the locked call');
    twoTabsOk = true;
    await ctx3.close();
  }
  assert(errors.length === 0, 'browser errors: ' + errors.join(' | '));

  console.log(JSON.stringify({ day, strategy, look: look || 'nightgame (default)', score, title, points, errors: errors.length, lockedCallChecked: cfg.lock_call !== false, unlockedOk, twoTabsOk }));
  await browser.close();
  server.close();
})().catch((err) => { console.error(String(err.stack || err)); process.exit(1); });
