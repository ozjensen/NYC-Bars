// Everything FLEECED remembers lives in this browser's localStorage. No accounts, no server.
import { emptyStats } from './core.js';

const PREFIX = 'fleeced:v1:';

function read(key, fallback) {
  try {
    const raw = window.localStorage.getItem(PREFIX + key);
    return raw === null ? fallback : JSON.parse(raw);
  } catch (err) {
    return fallback; // private mode or a corrupted entry: carry on without it
  }
}

function write(key, value) {
  try {
    window.localStorage.setItem(PREFIX + key, JSON.stringify(value));
    return true;
  } catch (err) {
    return false;
  }
}

export const store = {
  stats: () => read('stats', emptyStats()),
  saveStats: (s) => write('stats', s),
  // progress through one day: { answers: [{ call, factor }], done: bool, extras: bool, pending?: { i, call } }
  // (pending: a call tapped and locked whose reason is not picked yet; app.js restores it after a reload)
  // (sets of version 2 onwards: Today's five plus Extra innings; older progress is not carried over)
  dayKey: (n) => `${PREFIX}day2:${n}`,
  day: (n) => read(`day2:${n}`, { answers: [], done: false, extras: false }),
  saveDay: (n, progress) => write(`day2:${n}`, progress),
  seenIntro: () => read('intro', false),
  setSeenIntro: () => write('intro', true),
  seenCoach: () => read('coach', false),
  setSeenCoach: () => write('coach', true),
};
