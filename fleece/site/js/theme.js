// Picks the look. The default look is css/theme.css. While visual directions are being compared,
// adding ?theme=cardboard or ?theme=nightgame to the address (or #cardboard / #nightgame, for hosts
// that drop the part after the question mark) swaps in css/theme-<name>.css and remembers the choice
// on this device; ?theme=default or #default goes back. Plain script (not a module) so it runs
// before the page paints.
(function () {
  var KNOWN = ['cardboard', 'nightgame'];
  var KEY = 'fleeced:v1:theme';
  var want = null;
  try {
    want = new URLSearchParams(location.search).get('theme');
    var hash = (location.hash || '').replace('#', '');
    if (!want && (KNOWN.indexOf(hash) !== -1 || hash === 'default')) want = hash;
    if (want) localStorage.setItem(KEY, want); else want = localStorage.getItem(KEY);
  } catch (err) { /* private mode: fall through to the default look */ }
  if (KNOWN.indexOf(want) === -1) return;
  document.documentElement.setAttribute('data-theme', want);
  var link = document.getElementById('theme-css');
  if (link) link.setAttribute('href', 'css/theme-' + want + '.css');
})();
