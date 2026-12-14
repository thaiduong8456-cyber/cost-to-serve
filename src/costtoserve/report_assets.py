"""CSS and JS for the report, kept out of the assembly code.

Colour roles are CSS custom properties so light and dark swap in one place and
the chart bodies are written against roles, never raw hex. The dark steps are a
selected set against the dark surface, declared under both the OS media query
and the explicit theme scope so the viewer's toggle wins either way.
"""

CSS = """
:root {
  --surface-1: #ffffff;
  --plane: #f9f9f9;
  --text-primary: #191919;
  --text-secondary: #666666;
  --grid: #e7e7e7;
  --baseline: #c2c2c2;
  --border: rgba(11,11,11,0.10);
  --series-1: #257de0;
  --series-neg: #ec4647;
  --series-1-wash: rgba(37,125,224,0.10);
  color-scheme: light;
}
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) {
    --surface-1: #191919;
    --plane: #0b0b0b;
    --text-primary: #efefef;
    --text-secondary: #9c9c9c;
    --grid: #303030;
    --baseline: #474747;
    --border: rgba(255,255,255,0.10);
    --series-1: #338ced;
    --series-neg: #eb6263;
    --series-1-wash: rgba(51,140,237,0.10);
    color-scheme: dark;
  }
}
:root[data-theme="dark"] {
  --surface-1: #191919;
  --plane: #0b0b0b;
  --text-primary: #efefef;
  --text-secondary: #9c9c9c;
  --grid: #303030;
  --baseline: #474747;
  --border: rgba(255,255,255,0.10);
  --series-1: #338ced;
  --series-neg: #eb6263;
  --series-1-wash: rgba(51,140,237,0.10);
  color-scheme: dark;
}

* { box-sizing: border-box; }
body {
  margin: 0;
  background: var(--plane);
  color: var(--text-primary);
  font-family: system-ui, -apple-system, "Segoe UI", sans-serif;
  font-size: 15px;
  line-height: 1.55;
}
.page { max-width: 1120px; margin: 0 auto; padding: 32px 24px 72px; }

header.masthead { display: flex; justify-content: space-between; align-items: flex-start;
  gap: 24px; padding-bottom: 24px; border-bottom: 1px solid var(--border); }
.eyebrow { font-size: 12px; letter-spacing: 0.08em; text-transform: uppercase;
  color: var(--text-secondary); margin: 0 0 6px; }
h1 { font-size: 27px; font-weight: 650; margin: 0 0 6px; letter-spacing: -0.01em; }
.subtitle { color: var(--text-secondary); margin: 0; max-width: 62ch; }

button.ghost { background: var(--surface-1); color: var(--text-secondary);
  border: 1px solid var(--border); border-radius: 8px; padding: 7px 13px;
  font: inherit; font-size: 13px; cursor: pointer; white-space: nowrap; }
button.ghost:hover { color: var(--text-primary); }
button.ghost:focus-visible { outline: 2px solid var(--series-1); outline-offset: 2px; }

.hero { margin: 36px 0 28px; }
.hero .figure { font-size: 64px; font-weight: 650; letter-spacing: -0.03em;
  line-height: 1.02; }
.hero .finding { font-size: 19px; max-width: 70ch; margin: 10px 0 0;
  color: var(--text-primary); }
.hero .caveat { color: var(--text-secondary); font-size: 14px; margin: 10px 0 0;
  max-width: 76ch; }

.tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(188px, 1fr));
  gap: 14px; margin: 26px 0 8px; }
.tile { background: var(--surface-1); border: 1px solid var(--border);
  border-radius: 12px; padding: 15px 17px; }
.tile .label { color: var(--text-secondary); font-size: 13px; margin-bottom: 7px; }
.tile .value { font-size: 27px; font-weight: 620; letter-spacing: -0.02em; }
.tile .note { color: var(--text-secondary); font-size: 12.5px; margin-top: 5px; }

.card { background: var(--surface-1); border: 1px solid var(--border);
  border-radius: 14px; padding: 22px 24px 20px; margin: 22px 0; }
.card-head { display: flex; justify-content: space-between; align-items: baseline;
  gap: 18px; margin-bottom: 4px; }
.card h2 { font-size: 17px; font-weight: 620; margin: 0; }
.card .note { color: var(--text-secondary); font-size: 14px; margin: 6px 0 16px;
  max-width: 82ch; }
.card .readout { font-size: 14px; margin: 14px 0 0; padding-top: 14px;
  border-top: 1px solid var(--border); max-width: 86ch; }

.key { display: flex; gap: 18px; flex-wrap: wrap; margin: 0 0 12px;
  color: var(--text-secondary); font-size: 13px; }
.key span { display: inline-flex; align-items: center; gap: 7px; }
.key i { width: 11px; height: 11px; border-radius: 3px; display: inline-block; }
.key i.pos { background: var(--series-1); }
.key i.neg { background: var(--series-neg); }

svg.chart { width: 100%; height: auto; display: block; overflow: visible; }
.grid { stroke: var(--grid); stroke-width: 1; }
.baseline { stroke: var(--baseline); stroke-width: 1; }
.connector { stroke: var(--baseline); stroke-width: 1; }
.reference { stroke: var(--text-secondary); stroke-width: 1.5;
  stroke-dasharray: 6 4; }
/* Text set over marks carries a surface halo -- the type equivalent of the
   2px surface ring on a dot. It keeps a label legible where a line or fill
   runs underneath without drawing a box around it. */
.reference-label, .point-label, .value-label {
  paint-order: stroke; stroke: var(--surface-1); stroke-width: 3.5px;
  stroke-linejoin: round;
}
.reference-label { fill: var(--text-secondary); font-size: 12px; }
.tick { fill: var(--text-secondary); font-size: 12px; font-variant-numeric: tabular-nums; }
.axis-title { fill: var(--text-secondary); font-size: 12.5px; }
.row-label { fill: var(--text-primary); font-size: 13px; }
.row-label.strong { font-weight: 560; }
.row-sublabel { fill: var(--text-secondary); font-size: 11.5px;
  font-variant-numeric: tabular-nums; }
.value-label, .point-label { fill: var(--text-primary); font-size: 12.5px;
  font-weight: 560; font-variant-numeric: tabular-nums; }
.series-line { fill: none; stroke: var(--series-1); stroke-width: 2;
  stroke-linejoin: round; stroke-linecap: round; }
.area { fill: var(--series-1-wash); stroke: none; }
.marker { fill: var(--series-1); stroke: var(--surface-1); stroke-width: 2; }
.bar.pos, .bar.subtotal { fill: var(--series-1); }
.bar.neg { fill: var(--series-neg); }
.bar { outline: none; }
.bar:hover, .bar:focus-visible { filter: brightness(1.08); }
.bar:focus-visible { stroke: var(--text-primary); stroke-width: 2; }
.hover-surface { fill: transparent; }
.crosshair { stroke: var(--baseline); stroke-width: 1; }
.crosshair-dot { fill: var(--series-1); stroke: var(--surface-1); stroke-width: 2; }

.table-wrap { overflow-x: auto; margin-top: 4px; }
table { border-collapse: collapse; width: 100%; font-size: 13.5px; }
caption { text-align: left; color: var(--text-secondary); font-size: 13px;
  padding-bottom: 9px; }
th, td { text-align: left; padding: 7px 12px 7px 0; border-bottom: 1px solid var(--border); }
th { color: var(--text-secondary); font-weight: 560; font-size: 12.5px;
  white-space: nowrap; }
td.num, th.num { text-align: right; font-variant-numeric: tabular-nums; }
tbody tr:hover { background: var(--plane); }
.table-view[hidden] { display: none; }

footer { margin-top: 44px; padding-top: 22px; border-top: 1px solid var(--border);
  color: var(--text-secondary); font-size: 13.5px; }
footer code { background: var(--plane); border: 1px solid var(--border);
  border-radius: 5px; padding: 1px 6px; font-size: 12.5px; }
footer ol { padding-left: 20px; } footer li { margin-bottom: 6px; }

#tooltip { position: fixed; z-index: 50; pointer-events: none; opacity: 0;
  transition: opacity .09s ease; background: var(--surface-1);
  border: 1px solid var(--border); border-radius: 9px; padding: 9px 12px;
  box-shadow: 0 6px 22px rgba(0,0,0,0.16); font-size: 12.5px; max-width: 320px;
  color: var(--text-primary); }
#tooltip .tt-line:first-child { font-weight: 600; }
#tooltip .tt-line { font-variant-numeric: tabular-nums; }
#tooltip.show { opacity: 1; }

@media print {
  body { background: #fff; }
  .card, .tile { break-inside: avoid; }
  button.ghost { display: none; }
  .table-view { display: block !important; }
}
"""

JS = """
(function () {
  var root = document.documentElement;
  var stored = null;
  try { stored = localStorage.getItem('cts-theme'); } catch (e) {}
  if (stored) root.setAttribute('data-theme', stored);

  var toggle = document.getElementById('theme-toggle');
  if (toggle) toggle.addEventListener('click', function () {
    var dark = root.getAttribute('data-theme') === 'dark' ||
      (!root.getAttribute('data-theme') &&
        window.matchMedia('(prefers-color-scheme: dark)').matches);
    var next = dark ? 'light' : 'dark';
    root.setAttribute('data-theme', next);
    try { localStorage.setItem('cts-theme', next); } catch (e) {}
  });

  // Table views: every chart has a WCAG-clean twin, never hidden behind hover.
  document.querySelectorAll('[data-toggles]').forEach(function (btn) {
    btn.addEventListener('click', function () {
      var target = document.getElementById(btn.getAttribute('data-toggles'));
      var showing = !target.hasAttribute('hidden');
      if (showing) { target.setAttribute('hidden', ''); btn.textContent = 'Table view'; }
      else { target.removeAttribute('hidden'); btn.textContent = 'Hide table'; }
      btn.setAttribute('aria-expanded', String(!showing));
    });
  });

  // Shared tooltip. Values also live in the table view, so this only enhances.
  var tip = document.getElementById('tooltip');
  function showTip(text, x, y) {
    tip.textContent = '';
    text.split('\\n').forEach(function (line) {
      var el = document.createElement('div');
      el.className = 'tt-line';
      el.textContent = line;
      tip.appendChild(el);
    });
    tip.classList.add('show');
    var box = tip.getBoundingClientRect();
    var left = Math.min(Math.max(8, x + 14), window.innerWidth - box.width - 8);
    var top = y - box.height - 14;
    if (top < 8) top = y + 18;
    tip.style.left = left + 'px';
    tip.style.top = top + 'px';
  }
  function hideTip() { tip.classList.remove('show'); }

  document.querySelectorAll('[data-tip]').forEach(function (mark) {
    function at(e) {
      var r = mark.getBoundingClientRect();
      showTip(mark.getAttribute('data-tip'),
        e && e.clientX != null ? e.clientX : r.left + r.width / 2,
        e && e.clientY != null ? e.clientY : r.top);
    }
    mark.addEventListener('mouseenter', at);
    mark.addEventListener('mousemove', at);
    mark.addEventListener('focus', function () { at(null); });
    mark.addEventListener('mouseleave', hideTip);
    mark.addEventListener('blur', hideTip);
  });

  // Crosshair for the whale curve: nearest point by x, keyboard-reachable.
  document.querySelectorAll('.hover-surface[data-chart]').forEach(function (surface) {
    var id = surface.getAttribute('data-chart');
    var node = document.getElementById(id + '-data');
    if (!node) return;
    var points = JSON.parse(node.textContent);
    var svg = surface.ownerSVGElement;
    var line = svg.querySelector('.crosshair');
    var dot = svg.querySelector('.crosshair-dot');

    function toSvg(clientX, clientY) {
      var pt = svg.createSVGPoint();
      pt.x = clientX; pt.y = clientY;
      return pt.matrixTransform(svg.getScreenCTM().inverse());
    }
    surface.addEventListener('mousemove', function (e) {
      var local = toSvg(e.clientX, e.clientY);
      var best = points[0], bestD = Infinity;
      for (var i = 0; i < points.length; i++) {
        var d = Math.abs(points[i].x - local.x);
        if (d < bestD) { bestD = d; best = points[i]; }
      }
      line.setAttribute('x1', best.x); line.setAttribute('x2', best.x);
      line.style.display = ''; dot.style.display = '';
      dot.setAttribute('cx', best.x); dot.setAttribute('cy', best.y);
      showTip('#' + best.rank + ' ' + best.name +
        '\\nCumulative ' + best.cum + ' (' + best.cumpct + ')' +
        '\\nThis customer ' + best.own, e.clientX, e.clientY);
    });
    surface.addEventListener('mouseleave', function () {
      line.style.display = 'none'; dot.style.display = 'none'; hideTip();
    });
  });
})();
"""
