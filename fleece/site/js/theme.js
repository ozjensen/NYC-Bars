// Picks the look. FLEECED opens in the Nightgame look (css/theme-nightgame.css) unless the address says
// otherwise: ?theme=cardboard or #cardboard for Cardboard, ?theme=default or #default (also ?theme=plain /
// #plain) for the plain look in css/theme.css. Only the address decides, so a shared link always opens
// the way it was sent. Plain script (not a module) so it runs before the page paints.
(function () {
  var KNOWN = ['cardboard', 'nightgame'];
  var PLAIN = ['default', 'plain'];
  var want = null;
  try {
    want = new URLSearchParams(location.search).get('theme');
    var hash = (location.hash || '').replace('#', '');
    if (!want && (KNOWN.indexOf(hash) !== -1 || PLAIN.indexOf(hash) !== -1)) want = hash;
  } catch (err) { /* very old browser: use the default below */ }
  if (PLAIN.indexOf(want) !== -1) return;
  if (KNOWN.indexOf(want) === -1) want = 'nightgame';
  document.documentElement.setAttribute('data-theme', want);
  var link = document.getElementById('theme-css');
  if (link) link.setAttribute('href', 'css/theme-' + want + '.css');
})();
