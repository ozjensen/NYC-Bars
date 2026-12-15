// PREVIEW COPY. Picks the look. In the preview the look is chosen with the switch at the foot of the page
// (js/preview.js) and remembered in this browser; the address still wins when it names a look.
(function () {
  var KNOWN = ['cardboard', 'nightgame'];
  var want = null;
  try {
    want = new URLSearchParams(location.search).get('theme');
    var hash = (location.hash || '').replace('#', '');
    if (!want && KNOWN.indexOf(hash) !== -1) want = hash;
  } catch (err) { /* use the default below */ }
  try { if (!want) want = window.localStorage.getItem('fleeced_preview_look'); } catch (err) { /* no storage here */ }
  if (KNOWN.indexOf(want) === -1) want = 'nightgame';
  document.documentElement.setAttribute('data-theme', want);
  var link = document.getElementById('theme-css');
  if (link) link.setAttribute('href', 'css/theme-' + want + '.css');
})();
