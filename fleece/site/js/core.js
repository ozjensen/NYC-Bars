// FLEECED game rules. Pure functions only: no DOM, no storage, no network.
// The same rules exist in pipeline/scoring.py; tests/test_scoring_parity.py keeps them in step.

export const DEFAULT_CONFIG = {
  calls: ['Do it', 'Lean yes', 'Lean no', 'Walk away'],
  call_points: [7, 4, 1, 0],
  factor_points: 3,
  result_weight: 0,
  shot_clock_seconds: 0,
  questions_per_day: 10,
  scored_per_day: 5,
  lock_call: true,
  titles: [
    { min: 90, title: 'Executive of the Year' },
    { min: 78, title: 'GM' },
    { min: 66, title: 'Assistant GM' },
    { min: 54, title: 'Scout' },
    { min: 40, title: 'Intern' },
    { min: 0, title: 'Fired' },
  ],
  timezone: 'America/New_York',
};

// ---------------------------------------------------------------- scoring
// call and verdict are 0..3 (Do it, Lean yes, Lean no, Walk away); call may be null (no answer).
export function callPoints(call, verdict, cfg = DEFAULT_CONFIG) {
  if (call === null || call === undefined) return 0;
  return cfg.call_points[Math.abs(call - verdict)];
}

export function factorPoints(factor, keyFactors, cfg = DEFAULT_CONFIG) {
  return factor && keyFactors.includes(factor) ? cfg.factor_points : 0;
}

export const isYes = (callOrVerdict) => callOrVerdict <= 1;

// Did the real-world result go the way of the player's call?  resultSign: +1 the move
// worked out for the club making it, -1 it did not, 0 too close to call (counts for nobody).
export function resultWentMyWay(call, resultSign) {
  if (call === null || call === undefined || resultSign === 0) return false;
  return isYes(call) ? resultSign > 0 : resultSign < 0;
}

// One of the four reveal tags.
export function outcomeTag(call, verdict, resultSign) {
  if (call === null || call === undefined) return 'no_call';
  const good = isYes(call) === isYes(verdict);
  if (resultSign === 0) return good ? 'good_push' : 'bad_push';
  const lucky = resultWentMyWay(call, resultSign);
  if (good && lucky) return 'good_worked';
  if (good && !lucky) return 'good_bad_beat';
  if (!good && lucky) return 'bad_got_away';
  return 'bad_burned';
}

export const TAG_TEXT = {
  good_worked: 'Good call that worked',
  good_bad_beat: 'Good call, bad beat',
  bad_got_away: 'Bad call that got away with it',
  bad_burned: 'Bad call that burned',
  good_push: 'Good call, result a wash',
  bad_push: 'Bad call, result a wash',
  no_call: 'No call made',
};

// Points for one question, out of 10. Process only unless result_weight is raised.
export function questionScore(call, factor, answer, cfg = DEFAULT_CONFIG) {
  const max = cfg.call_points[0] + cfg.factor_points;
  const process = callPoints(call, answer.verdict, cfg) + factorPoints(factor, answer.key, cfg);
  const w = cfg.result_weight || 0;
  if (!w) return process;
  const result = resultWentMyWay(call, answer.result) ? max : 0;
  return Math.round(((1 - w) * process + w * result) * 10) / 10;
}

export function dayScore(points, cfg = DEFAULT_CONFIG) {
  const max = (cfg.call_points[0] + cfg.factor_points) * points.length;
  const total = points.reduce((a, b) => a + b, 0);
  return max ? Math.round((total / max) * 100) : 0;
}

export function gmTitle(score, cfg = DEFAULT_CONFIG) {
  for (const t of cfg.titles) if (score >= t.min) return t.title;
  return cfg.titles[cfg.titles.length - 1].title;
}

// A question's points on the day's 100 scale: with five scored, 7/4/1/0 + 3 shows as 14/8/2/0 + 6.
export function displayPoints(points, nScored, cfg = DEFAULT_CONFIG) {
  const top = cfg.call_points[0] + cfg.factor_points;
  if (!nScored) return 0;
  return Math.round(points * 100 / (top * nScored) * 10) / 10;
}

// ---------------------------------------------------------------- share string
// The share square says how close the CALL was, nothing else.
export function square(callPts, cfg = DEFAULT_CONFIG) {
  const cp = cfg.call_points;
  if (callPts >= cp[0]) return '🟩';
  if (callPts >= cp[1]) return '🟨';
  if (callPts >= cp[2] && callPts > 0) return '🟧';
  return '🟥';
}

// The scored question (1-based) the player did worst on; the later one on a tie.
export function toughest(callPts, factorHits) {
  let best = null;
  let k = 0;
  for (let i = 0; i < callPts.length; i++) {
    const v = callPts[i] + (factorHits[i] ? 1 : 0) * 0.5;
    if (best === null || v <= best) { best = v; k = i + 1; }
  }
  return k;
}

export function shareString({ dayNumber, score, title, callPts, factorHits, badBeats, url, today = true }, cfg = DEFAULT_CONFIG) {
  const row = callPts.map((p) => square(p, cfg)).join('');
  const lines = [`FLEECED #${dayNumber}  ${score}/100`, title, row,
    `Reasons: ${factorHits.filter(Boolean).length}/${factorHits.length}`,
    ...(badBeats > 0 ? [`Bad beats: ${badBeats}`] : []),
    `Toughest: #${toughest(callPts, factorHits)}`];
  if (url) lines.push(today ? url : `${url}?day=${dayNumber}`);
  return lines.join('\n');
}

// ---------------------------------------------------------------- dates (new set at midnight Eastern)
export function easternDate(now = new Date(), tz = DEFAULT_CONFIG.timezone) {
  const parts = new Intl.DateTimeFormat('en-CA', { timeZone: tz, year: 'numeric', month: '2-digit', day: '2-digit' }).formatToParts(now);
  const get = (t) => parts.find((p) => p.type === t).value;
  return `${get('year')}-${get('month')}-${get('day')}`;
}

export function daysBetween(a, b) {
  const [ay, am, ad] = a.split('-').map(Number);
  const [by, bm, bd] = b.split('-').map(Number);
  return Math.round((Date.UTC(by, bm - 1, bd) - Date.UTC(ay, am - 1, ad)) / 86400000);
}

export function addDays(date, n) {
  const [y, m, d] = date.split('-').map(Number);
  const t = new Date(Date.UTC(y, m - 1, d + n));
  return t.toISOString().slice(0, 10);
}

// Milliseconds until the Eastern calendar date changes.
export function msUntilNextEasternDay(now = new Date(), tz = DEFAULT_CONFIG.timezone) {
  const today = easternDate(now, tz);
  let lo = now.getTime();
  let hi = lo + 26 * 3600 * 1000;
  while (hi - lo > 500) {
    const mid = Math.floor((lo + hi) / 2);
    if (easternDate(new Date(mid), tz) === today) lo = mid; else hi = mid;
  }
  return hi - now.getTime();
}

// ---------------------------------------------------------------- answer obfuscation
// Light obfuscation only: keeps answers out of a casual "view source", nothing more.
function keyBytes(seed) {
  let h = 2166136261;
  for (let i = 0; i < seed.length; i++) { h ^= seed.charCodeAt(i); h = Math.imul(h, 16777619); }
  const out = new Uint8Array(64);
  for (let i = 0; i < 64; i++) {
    h ^= h << 13; h ^= h >>> 17; h ^= h << 5;
    out[i] = h & 255;
  }
  return out;
}

export function unseal(blob, seed) {
  const bin = typeof atob === 'function' ? atob(blob) : Buffer.from(blob, 'base64').toString('binary');
  const key = keyBytes(seed);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i) ^ key[i % key.length];
  return JSON.parse(new TextDecoder().decode(bytes));
}

export function seal(obj, seed) {
  const bytes = new TextEncoder().encode(JSON.stringify(obj));
  const key = keyBytes(seed);
  let bin = '';
  for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i] ^ key[i % key.length]);
  return typeof btoa === 'function' ? btoa(bin) : Buffer.from(bin, 'binary').toString('base64');
}

// ---------------------------------------------------------------- lifetime stats and streaks
export function emptyStats() {
  return { played: 0, totalScore: 0, best: 0, streak: 0, maxStreak: 0, lastDay: null, luck: 0, luckOf: 0, titles: {}, history: {} };
}

// Record a finished day. `date` is the Eastern date string of the set that was played.
export function recordDay(stats, { date, score, title, luck, luckOf }) {
  const s = JSON.parse(JSON.stringify(stats || emptyStats()));
  if (s.history[date]) return s; // a day counts once
  const consecutive = s.lastDay && daysBetween(s.lastDay, date) === 1;
  s.streak = consecutive ? s.streak + 1 : 1;
  s.maxStreak = Math.max(s.maxStreak, s.streak);
  s.lastDay = date;
  s.played += 1;
  s.totalScore += score;
  s.best = Math.max(s.best, score);
  s.luck += luck;
  s.luckOf += luckOf;
  s.titles[title] = (s.titles[title] || 0) + 1;
  s.history[date] = { score, title, luck, luckOf };
  return s;
}

// The streak shown on screen: it is only alive if the last finished day was today or yesterday.
export function liveStreak(stats, today) {
  if (!stats || !stats.lastDay) return 0;
  return daysBetween(stats.lastDay, today) <= 1 ? stats.streak : 0;
}
