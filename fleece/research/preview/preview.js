// PREVIEW ONLY: a small bar at the foot of the page to switch between the two looks and to open another
// set. Not part of the game and not in the site that ships.
(function () {
  var LOOKS = [['nightgame', 'Night game'], ['cardboard', 'Cardboard']];
  function setLook(name) {
    document.documentElement.setAttribute('data-theme', name);
    var link = document.getElementById('theme-css');
    if (link) link.setAttribute('href', 'css/theme-' + name + '.css');
    try { window.localStorage.setItem('fleeced_preview_look', name); } catch (err) { /* fine */ }
    paint();
  }
  function openSet(n) {
    if (!(n >= 1)) return;
    location.hash = '#day-' + n;
    location.reload();
  }
  var bar = document.createElement('div');
  bar.setAttribute('style', 'margin:0;padding:14px 16px 18px;background:#1b1b1b;color:#f3f1ea;font:14px/1.4 system-ui,sans-serif;border-top:3px solid #f3f1ea');
  function btn(label, on, pressed) {
    var b = document.createElement('button');
    b.type = 'button';
    b.textContent = label;
    b.setAttribute('style', 'min-height:44px;padding:0 14px;margin:6px 8px 0 0;border:2px solid #f3f1ea;border-radius:4px;font:600 14px system-ui,sans-serif;cursor:pointer;background:' + (pressed ? '#f3f1ea' : 'transparent') + ';color:' + (pressed ? '#1b1b1b' : '#f3f1ea'));
    if (pressed !== undefined) b.setAttribute('aria-pressed', pressed ? 'true' : 'false');
    b.addEventListener('click', on);
    return b;
  }
  function paint() {
    var now = document.documentElement.getAttribute('data-theme');
    bar.textContent = '';
    var t = document.createElement('div');
    t.textContent = 'Preview controls (not part of the game)';
    t.setAttribute('style', 'font-weight:700;letter-spacing:.04em;text-transform:uppercase;font-size:12px;opacity:.8');
    bar.appendChild(t);
    var row = document.createElement('div');
    var l = document.createElement('span'); l.textContent = 'Look: '; row.appendChild(l);
    LOOKS.forEach(function (p) { row.appendChild(btn(p[1], function () { setLook(p[0]); }, now === p[0])); });
    bar.appendChild(row);
    var row2 = document.createElement('div');
    var cur = Number(((document.getElementById('day-no') || {}).textContent || '').replace(/[^0-9]/g, '')) || 1;
    var l2 = document.createElement('span'); l2.textContent = 'Practice sets: '; row2.appendChild(l2);
    row2.appendChild(btn('Earlier set', function () { openSet(cur - 1); }));
    row2.appendChild(btn('Later set', function () { openSet(cur + 1); }));
    row2.appendChild(btn('Today', function () { location.hash = ''; location.reload(); }));
    bar.appendChild(row2);
  }
  function start() { document.body.appendChild(bar); paint(); window.setTimeout(paint, 1500); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();
