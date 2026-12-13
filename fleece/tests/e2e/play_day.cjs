// Plays one full day in a phone-sized browser, the way a person would, and checks the game against the
// rules computed independently from the day file. Usage:
//   node tests/e2e/play_day.cjs [day] [strategy] [screenshot-dir] [theme]
// strategy: perfect | lazy | mixed (default mixed). theme: a look to test (default: the standard one).
// Starts its own local server on the site/ folder.
const { chromium } = require('playwright');
const http = require('http');
const fs = require('fs');
const path = require('path');

const SITE = path.resolve(__dirname, '..', '..', 'site');
const day = Number(process.argv[2] || 1);
const strategy = process.argv[3] || 'mixed';
const shots = process.argv[4] && process.argv[4] !== '-' ? process.argv[4] : null;
const theme = process.argv[5] || null;
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.woff2': 'font/woff2', '.svg': 'image/svg+xml', '.png': 'image/png', '.ico': 'image/x-icon', '.webmanifest': 'application/manifest+json' };

// The local server sends the same content policy Netlify will (read from netlify.toml), so anything the
// live site would block (an inline script, an outside font) fails here first.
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

(async () => {
  const core = await import('file://' + path.join(SITE, 'js', 'core.js').replace(/\.js$/, '.js') + '?x=1').catch(async () => {
    const tmp = path.join(require('os').tmpdir(), `core-${process.pid}.mjs`);
    fs.copyFileSync(path.join(SITE, 'js', 'core.js'), tmp);
    return import('file://' + tmp);
  });
  const cfg = { ...core.DEFAULT_CONFIG, ...JSON.parse(fs.readFileSync(path.join(SITE, 'config.json'), 'utf8')) };
  const data = JSON.parse(fs.readFileSync(path.join(SITE, 'days', String(day).padStart(4, '0') + '.json'), 'utf8'));
  const answers = data.questions.map((q) => core.unseal(q.sealed, `fleeced/${data.day}/${q.n}`));

  const server = await serve();
  const base = `http://127.0.0.1:${server.address().port}/`;
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: shots ? 2 : 1, isMobile: true, hasTouch: true });
  const page = await ctx.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
  const txt = (sel) => page.$eval(sel, (el) => el.textContent);
  const snap = async (name, full = true) => { if (shots) { fs.mkdirSync(shots, { recursive: true }); await page.screenshot({ path: path.join(shots, name + '.png'), fullPage: full }); } };

  await page.goto(`${base}?day=${day}${theme ? '&theme=' + theme : ''}`);
  if (theme) assert(await page.evaluate((t) => document.documentElement.dataset.theme === t && document.getElementById('theme-css').getAttribute('href').includes(t), theme), `the ${theme} look did not load`);
  await page.waitForSelector('.screen');
  if (await page.$('.screen-intro')) { await snap('00-intro'); await page.click('.screen-intro .btn'); }

  const picked = [];
  const seenKind = {};
  for (let i = 0; i < data.questions.length; i++) {
    const q = data.questions[i];
    const a = answers[i];
    await page.waitForSelector('.screen-question');
    // BLIND CHECK in the real page: before answering, no name, club or year is on screen
    // (read as rendered, so table cells stay apart; compared without regard to capitals, since a look may print in capitals)
    const text = await page.innerText('#app');
    const low = text.toLowerCase();
    const names = [...(a.get || []), ...(a.give || []), ...(a.player ? [a.player] : [])].map((p) => p.name).filter((n) => n && n !== 'PTBNL');
    for (const n of names) assert(!low.includes(n.toLowerCase()), `q${q.n}: the name ${n} is on screen before the answer`);
    assert(!low.includes(a.me.toLowerCase()), `q${q.n}: the club ${a.me} is on screen before the answer`);
    assert(!/\b(19|20)\d\d\b/.test(text), `q${q.n}: a year is on screen before the answer`);
    assert((await page.$$('.call')).length === 4, 'four call buttons');
    assert(await page.$eval('.chips', (el) => el.hidden), 'chips are hidden until a call is made');
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    assert(overflow <= 0, `q${q.n}: the page is ${overflow}px wider than the phone screen`);

    let call, factor;
    if (strategy === 'perfect') { call = a.verdict; factor = a.key[0]; }
    else if (strategy === 'lazy') { call = 1; factor = q.chips[0]; }
    else { call = (a.verdict + [0, 1, 0, 2, 0, 3, 1, 0, 2, 0][i]) % 4; factor = i % 3 === 0 ? q.chips.find((c) => !a.key.includes(c)) || q.chips[0] : a.key[0]; }
    if (i === 0) await snap('01-question-top', false);
    if (i === 0) await snap('01-question-full');
    if (q.kind !== 'trade' && !seenKind[q.kind]) { seenKind[q.kind] = true; await snap(`01-question-${q.kind}-full`); }
    // changing your mind before the second tap is allowed
    await page.click(`.call[data-call="${(call + 1) % 4}"]`);
    await page.click(`.call[data-call="${call}"]`);
    assert(await page.$eval(`.call[data-call="${call}"]`, (el) => el.getAttribute('aria-pressed') === 'true'), 'chosen call is marked');
    assert((await page.$$('.call[aria-pressed="true"]')).length === 1, 'only one call is marked');
    const chips = await page.$$eval('.chip', (els) => els.map((e) => e.dataset.factor));
    assert(JSON.stringify(chips) === JSON.stringify(q.chips), 'chips match the day file');
    if (i === 0) await snap('02-call-made', false);
    await page.click(`.chip[data-factor="${factor}"]`);
    await page.waitForSelector('.screen-reveal');
    picked.push({ call, factor });

    const want = core.questionScore(call, factor, a, cfg);
    const shown = Number(await txt('.points-n'));
    assert(shown === want, `q${q.n}: page shows ${shown} points, rules say ${want}`);
    const reveal = await txt('#app');
    assert(reveal.includes(a.headline), `q${q.n}: headline with real names is shown`);
    for (const n of names) assert(reveal.includes(n), `q${q.n}: ${n} is named in the reveal`);
    assert(reveal.includes(cfg.calls[a.verdict]), 'the sharp call is shown');
    assert(reveal.includes(core.TAG_TEXT[core.outcomeTag(call, a.verdict, a.result)]), 'the outcome tag is shown');
    if (i < 3 || i === data.questions.length - 1) await snap(`03-reveal-q${q.n}`);
    if (i === 4) {      // reload mid-game: progress must survive and nothing may be re-asked
      await page.reload();
      await page.waitForSelector('.screen-question');
      const count = await txt('.q-count');
      assert(count.startsWith(`${i + 2} /`), `after a reload the game resumes at question ${i + 2}, saw "${count}"`);
      continue;
    }
    await page.click('.next-bar .btn');
  }

  await page.waitForSelector('.screen-end');
  const points = picked.map((p, i) => core.questionScore(p.call, p.factor, answers[i], cfg));
  const score = core.dayScore(points, cfg);
  const title = core.gmTitle(score, cfg);
  assert(Number(await txt('.score-n')) === score, `end screen score should be ${score}`);
  assert((await txt('.title')) === title, `title should be ${title}`);
  assert((await page.$$('.squares .sq')).length === 10, 'ten squares');
  const luck = picked.filter((p, i) => core.resultWentMyWay(p.call, answers[i].result)).length;
  const luckOf = answers.filter((a) => a.result !== 0).length;
  assert((await txt('.luck')).includes(`${luck} of ${luckOf}`), `luck line should read ${luck} of ${luckOf}`);
  await ctx.grantPermissions(['clipboard-read', 'clipboard-write']);
  await page.click('.screen-end .btn-primary');
  await page.waitForFunction(() => document.querySelector('.share-status').textContent.length > 0);
  const status = await txt('.share-status');
  let shared = status;
  try { shared = await page.evaluate(() => navigator.clipboard.readText()); } catch (e) { /* clipboard not readable here: the page then prints the text */ }
  const expectShare = core.shareString({ dayNumber: day, score, title, points, luck, luckOf, url: base + '' }, cfg).split('\n').slice(0, 4).join('\n');
  assert(shared.includes(expectShare), `share text is wrong:\n${shared}\nexpected:\n${expectShare}`);
  for (const a of answers) for (const p of [...(a.get || []), ...(a.give || []), ...(a.player ? [a.player] : [])]) assert(!expectShare.includes(p.name), 'share string has no spoilers');
  await snap('04-end');
  // a finished day stays finished after a reload
  await page.reload();
  await page.waitForSelector('.screen-end');
  assert(Number(await txt('.score-n')) === score, 'score survives a reload');
  // the about dialog carries the Retrosheet notice
  await page.click('#about-open');
  const about = await txt('#about');
  assert(about.includes('obtained free of charge from and is copyrighted by Retrosheet'), 'Retrosheet notice in the dialog');
  await snap('05-about', false);
  assert((await txt('footer')).includes('copyrighted by Retrosheet'), 'Retrosheet notice in the footer');
  assert(errors.length === 0, 'browser errors: ' + errors.join(' | '));

  console.log(JSON.stringify({ day, strategy, theme: theme || 'default', score, title, points, luck, luckOf, errors: errors.length }));
  await browser.close();
  server.close();
})().catch((err) => { console.error(String(err.stack || err)); process.exit(1); });
