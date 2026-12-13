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
  // progress through one day: { answers: [{ call, factor }], done: bool }
  day: (n) => read(`day:${n}`, { answers: [], done: false }),
  saveDay: (n, progress) => write(`day:${n}`, progress),
  seenIntro: () => read('intro', false),
  setSeenIntro: () => write('intro', true),
  theme: () => read('theme', null),
  setTheme: (t) => write('theme', t),
};
