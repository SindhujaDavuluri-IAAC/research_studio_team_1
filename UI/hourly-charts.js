// Sharing tab charts of the worked examples (6 Dec 2026). One set of chart functions for every building:
// HourlyCharts.render(building, {scenario, days}) with the building's entry from data/buildings.json.
//  1. "Production vs consumption", one representative day, solid lines (7 Dec 2026):
//     - Energy to spare tab (#spare-day): Production and Host consumption (= the host's whole hourly demand from
//       step 05) of the tab's layout and scenario, shaded "Spare solar" where production is above host consumption.
//     - Sharing tab (#sharing-profile in index.html): the same two lines plus "Sharing partners' consumption" (purple)
//       = the summed demand of the partners chosen (N slider, route: opts.partners, re-summed from the hourly file's
//       days[k].partner_demand_kwh), shaded "Shared nearby" = min(spare, partners) and "Still to the grid" = the rest.
//       With it (9 Dec 2026, Daria): two pies for the day shown in the chart (open weekday, closed weekend day or August
//       weekday), the partners' use and the host's use, each split into "from the panels" and "from the grid".
//       Since 14 Dec 2026 (Sindhu): small in the dark green card above the chart (#s-card), the full breakdown
//       (#sharing-pies) in a pop-up (#sharing-pies-dialog).
//       CEP9 the same, from its members' hourly demand (7 Dec 2026). Without partner data: the two lines and the
//       note that the partners' hourly use is not exported yet. Same three days (open weekday, closed weekend day,
//       August weekday), axes that fit every line and the same note structure on both tabs.
//  2. The spare-solar heatmap, 365 days x 24 Barcelona clock hours (heatmap(), used by 3).
//  3. The "Energy to spare" tab (7 Dec 2026, was a green button in the Sharing tab): HourlyCharts.renderSpare(b,
//     {layout, onLayout, plan}) draws the layout and scenario switches and produced / used by the building / spare /
//     share in the tab, and the panel plan (plan(key), owner.js), the 8,760-hour chart and the day chart in the
//     scrolling left panel (#spare-left) that replaces the 3D map on this tab; HourlyCharts.show(open) shows it.
//     A layout is open only if the file has results for it.
// Data files are loaded only when a tab that uses them is drawn.
(function () {
  const NS = 'http://www.w3.org/2000/svg';
  const $ = id => document.getElementById(id);
  const fmt = (x, d = 0) => (x == null || Number.isNaN(x)) ? '—' : Number(x).toLocaleString('en-GB', {maximumFractionDigits: d, minimumFractionDigits: d});
  const el = (tag, attrs = {}, parent) => {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (k === 'text') e.textContent = v; else if (k === 'class') e.className = v; else e.setAttribute(k, v);
    }
    if (parent) parent.append(e);
    return e;
  };
  const svgEl = (tag, attrs, parent) => {
    const e = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
    if (parent) parent.append(e);
    return e;
  };
  // the option names, as on the buttons (option-labels.js): one helper for every tab
  const OL = window.OptionLabels;
  const PANEL_NAME = OL.PANEL, OPTION_NAME = OL.OPTION, SCEN_LABEL = OL.SCENARIO;
  const LAYOUT_KEY = /^(540|420)_(neat|max)(_south)?$/;
  const SCHEDULE_LABEL = {closed_weekends: 'Closed at weekends', typical: 'Typical'};
  const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  const WEEKDAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
  // the CEP9 chart's colours for solar, solar used by the host and solar shared nearby
  const LINES = {production: {label: 'Production', color: '#d5a532'}, host: {label: 'Host consumption', color: '#438766'},
    shared: {label: 'Shared nearby', color: '#df8055'}, partners: {label: "Sharing partners' consumption", color: '#6b4bc4', key: 'partners'}};
  const NO_PARTNERS = "Partners' hourly use not exported yet.";
  // research page heatmap colours (styles.css --seq-0, --seq-2 ... --seq-5)
  const STEPS = ['#f1eee6', '#a3b89e', '#6d8b74', '#3f6656', '#1f3a33'];
  const NOT_RUN_SCEN = 'Not run yet: no hourly results for this option.';
  // CEP9's modelled layouts next to its real plant (8 Dec 2026): marked as the South option's what-if is
  const WHAT_IF = 'what-if';
  const cache = {};
  const st = {b: null, opts: {}, open: false, day: {}, scen: {}, layout: {}, last: {}};
  let token = 0, stageToken = 0;

  function load(path) {
    if (!cache[path]) cache[path] = fetch(path).then(r => { if (!r.ok) throw new Error(path); return r.json(); });
    return cache[path];
  }

  function seg(parent, label, items, active, onPick, lockNote) {
    const g = el('div', {class: 'seg hourly-seg', role: 'group', 'aria-label': label}, parent);
    for (const it of items) {
      if (it.locked) {
        el('button', {type: 'button', class: 'locked', disabled: '', 'aria-disabled': 'true', 'aria-pressed': 'false',
          title: it.note || lockNote, 'aria-label': `${it.label} (locked): ${it.note || lockNote}`, text: '\u{1F512} ' + it.label}, g);
      } else {
        const b = el('button', {type: 'button', 'aria-pressed': String(it.key === active), 'data-key': it.key, text: it.label}, g);
        b.addEventListener('click', () => onPick(it.key));
      }
    }
    return g;
  }

  // Panel type + Layout toggles (8 Dec 2026), the Roof tab's two switches for the Energy to spare and Sharing tabs.
  // o: {id, key: the layout shown ("540_neat", "420_max_south" ... or "as_installed"), last: the 540 / 420 W layout to
  // show the switches on while "As installed" is picked, sfx: "_south" or "", asInstalled: offer "As installed" first
  // in Layout (CEP9: the panel type is then greyed, the real plant is 540 W), ready(key): the layout has results,
  // onPick(key), lockNote: why a layout without results is locked}. A panel type is open when either of its layouts
  // has results (it keeps the layout option if it can); a layout option when this panel type's one has results.
  function layoutPicker(parent, o) {
    const inst = o.key === 'as_installed';
    const m = LAYOUT_KEY.exec(o.key) || LAYOUT_KEY.exec(o.last || '') || [null, '540', 'neat'];
    const wp = m[1], opt = m[2], sfx = o.sfx || '';
    const key = (w, p) => `${w}_${p}${sfx}`;
    const wrap = el('div', {class: 'layout-picker', id: o.id}, parent);
    const lock = (b, note, icon) => {
      b.classList.add('locked'); b.disabled = true;
      b.setAttribute('aria-disabled', 'true'); b.title = note;
      b.setAttribute('aria-label', `${b.textContent} (locked): ${note}`);
      if (icon) b.prepend('\u{1F512} ');
    };
    const pt = el('div', {class: 'control hourly-control', 'data-picker': 'wp'}, wrap);
    el('span', {text: 'PANEL TYPE'}, pt);
    const g1 = el('div', {class: 'seg hourly-seg panel-type-seg', role: 'group', 'aria-label': 'Panel type'}, pt);
    for (const w of ['540', '420']) {
      const to = [opt, opt === 'neat' ? 'max' : 'neat'].map(p => key(w, p)).find(o.ready);
      const b = el('button', {type: 'button', 'data-wp': w, 'aria-pressed': String(w === wp && !inst)}, g1);
      el('span', {class: 'seg-main', text: PANEL_NAME[w]}, b);
      el('span', {class: 'seg-sub', text: `${w} W`}, b);
      // 8 Dec 2026 (B2): with As installed picked, a panel type opens its what-if layout (the real plant is 540 W)
      if (!to) lock(b, o.lockNote, true);
      else b.addEventListener('click', () => { if (inst || w !== wp) o.onPick(to); });
      if (inst && to) b.title = 'The real plant is 540 W: pick a panel type to see a what-if layout';
      if (o.asInstalled && w !== '540') b.querySelector('.seg-sub').textContent = `${w} W · ${WHAT_IF}`;
    }
    const lc = el('div', {class: 'control hourly-control', 'data-picker': 'option'}, wrap);
    el('span', {text: 'LAYOUT'}, lc);
    const g2 = el('div', {class: 'seg hourly-seg', role: 'group', 'aria-label': 'Layout'}, lc);
    if (o.asInstalled) {
      const b = el('button', {type: 'button', 'data-key': 'as_installed', 'aria-pressed': String(inst), text: 'As installed'}, g2);
      if (o.ready('as_installed')) b.addEventListener('click', () => { if (!inst) o.onPick('as_installed'); });
      else lock(b, o.lockNote, true);
    }
    for (const p of ['neat', 'max']) {
      const k = key(wp, p);
      const b = el('button', {type: 'button', 'data-key': k, 'data-option': p, 'aria-pressed': String(!inst && p === opt)}, g2);
      if (o.asInstalled) { el('span', {class: 'seg-main', text: OPTION_NAME[p]}, b); el('span', {class: 'seg-sub', text: WHAT_IF}, b); }
      else b.textContent = OPTION_NAME[p];
      if (!o.ready(k)) lock(b, o.lockNote, true);
      else b.addEventListener('click', () => { if (k !== o.key) o.onPick(k); });
    }
    return wrap;
  }

  // ---------- 1. production vs consumption, one day, solid lines ----------
  // lines: series[0] production, series[1] host consumption, then (Sharing tab) the partners' consumption.
  // Shading sits on top of host consumption, only where production is above it:
  //   without partners  "Spare solar" = production - host consumption
  //   with partners     "Shared nearby" = min(spare solar, partners' consumption), then "Still to the grid" = the rest
  // The lines are straight between hours, so the shading is worked out at SUB points per hour along those lines.
  // Every line fits (7 Dec 2026): the y-axis tops out at the largest value drawn, rounded up to a clean step (1, 2
  // or 5 x 10^k) with 4-5 gridlines. When the partners' peak is above 3x the larger of production and host peaks
  // (Pere IV's partners: 200 to 1,500 kWh an hour against ~65 kWh of solar), the y-axis is logarithmic (9 Dec 2026,
  // Daria): gridlines at 1, 10, 100, 1,000 kWh (each 10 times the one below) up to a clean top, so the solar, the host
  // and the partners all show their real shape on one scale. Under LOG_FLOOR (1 kWh: night-time solar) a value is
  // drawn on the bottom line. Before: a right-hand axis for the partners (it looked as if they were on the solar's
  // scale), then for a few hours of 9 Dec the purple line cut at the top of a linear scale.
  const SUB = 20, CLEAN = [1, 2, 5], LOG_FLOOR = 1;
  // -> {ticks, max}: a log axis from LOG_FLOOR to the smallest clean value (1, 2 or 5 x 10^k) above peak; gridlines at
  // the powers of 10 and at the top
  function logAxis(peak) {
    let max = LOG_FLOOR;
    while (max < peak) max = [1, 2, 5].map(c => c * 10 ** Math.floor(Math.log10(max) + 1e-9)).find(v => v > max) || 10 ** (Math.floor(Math.log10(max) + 1e-9) + 1);
    const ticks = [];
    for (let v = LOG_FLOOR; v <= max * (1 + 1e-9); v *= 10) ticks.push(v);
    if (ticks[ticks.length - 1] < max) ticks.push(max);
    return {ticks, max};
  }
  // -> {step, n, max}: the smallest clean step that covers peak in at most n gridlines (n free: 4 or 5)
  function niceAxis(peak, n) {
    peak = peak > 0 ? peak : 1;
    for (let e = Math.floor(Math.log10(peak / 5)) - 1; ; e++) {
      for (const c of CLEAN) {
        const step = c * 10 ** e, k = Math.ceil(peak / step - 1e-9);
        if (k <= (n || 5)) { const m = n || Math.max(4, k); return {step, n: m, max: step * m}; }
      }
    }
  }
  const tick = v => fmt(v, Number.isInteger(Math.round(v * 1000) / 1000) ? 0 : 1);
  // 14 Dec 2026 (phone): a chart narrower than 500 px is drawn with a viewBox as wide as it is shown, so the font sizes
  // in the code and CSS are true pixels (a 520-wide viewBox shrunk to 350 px made 6 px text). It is drawn again only when
  // its width crosses 500 px (or it first shows, if it was drawn while its tab was hidden).
  const NARROW_W = 500;
  function chartWidth(host, desktopW) {
    const w = host.getBoundingClientRect().width;
    return w && w < NARROW_W && matchMedia("(max-width: 500px)").matches ? Math.floor(w) : desktopW;   // phone screens only
  }
  function redrawOnCross(host, redraw) {
    host._chartRedraw = redraw;
    host._chartNarrow = chartWidth(host, 0) > 0;
    if (host._chartWatch || !window.ResizeObserver) return;
    let t;
    host._chartWatch = new ResizeObserver(() => {
      clearTimeout(t);
      t = setTimeout(() => {
        const w = host.getBoundingClientRect().width;
        if (w && (chartWidth(host, 0) > 0) !== host._chartNarrow && host.isConnected) host._chartRedraw();
      }, 200);
    });
    host._chartWatch.observe(host);
  }
  function dayChart(host, series, aria, partners) {
    const n = series[0].vals.length;
    const own = Math.max(...series.filter(s => s !== partners).flatMap(s => s.vals));
    const qPeak = partners ? Math.max(...partners.vals) : 0, log = !!partners && qPeak > 3 * Math.max(own, 1e-9);
    const lin = log ? null : niceAxis(Math.max(own, qPeak)), lg = log ? logAxis(qPeak) : null;
    const yTop = log ? lg.max : lin.max, ticks = log ? lg.ticks : Array.from({length: lin.n + 1}, (_, i) => lin.step * i);
    // 9 Dec 2026 (Daria): the left axis has its own title (L 42 -> 54 makes room), in place of "kWh each hour" at the
    // card's top right
    const W = chartWidth(host, 520), H = 210, L = 54, R = 12, T = 12, B = 30, plotW = W - L - R, plotH = H - T - B;
    redrawOnCross(host, () => dayChart(host, series, aria, partners));
    const x = i => L + (i / (n - 1)) * plotW;
    const y = log ? v => T + plotH - Math.log10(Math.max(v, LOG_FLOOR) / LOG_FLOOR) / Math.log10(yTop / LOG_FLOOR) * plotH
      : v => T + plotH - (v / yTop) * plotH;
    const svg = svgEl('svg', {viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': aria, 'data-y-max': yTop, 'data-y-top': T, 'data-y-base': T + plotH,
      'data-scale': log ? 'log' : 'linear'});
    for (const v of ticks) {
      svgEl('line', {x1: L, x2: W - R, y1: y(v), y2: y(v), class: 'profile-gridline'}, svg);
      svgEl('text', {x: L - 7, y: y(v) + 3, 'text-anchor': 'end', class: 'profile-axis-label'}, svg).textContent = tick(v);
    }
    {
      const cy = T + plotH / 2, cx = 9;
      svgEl('text', {x: cx, y: cy, transform: `rotate(-90 ${cx} ${cy})`, 'text-anchor': 'middle', class: 'profile-axis-label profile-axis-title', 'data-axis': 'left'}, svg)
        .textContent = log ? 'kWh each hour (log scale)' : 'kWh each hour';
    }
    [0, 6, 12, 18, 23].forEach(h => { svgEl('text', {x: x(h), y: H - 8, 'text-anchor': 'middle', class: 'profile-axis-label'}, svg).textContent = String(h).padStart(2, '0'); });
    const P = series[0].vals, C = series[1].vals, Q = partners ? partners.vals : null;
    const at = (v, t) => { const i = Math.min(n - 2, Math.floor(t)), f = t - i; return v[i] + f * (v[i + 1] - v[i]); };
    const ts = [], lo = [], mid = [], top = [];
    for (let k = 0; k <= (n - 1) * SUB; k++) {
      const t = k / SUB, p = at(P, t), c = at(C, t);
      ts.push(t); lo.push(Math.min(p, c)); top.push(p);
      mid.push(Q ? Math.min(p, c + Math.min(Math.max(0, p - c), at(Q, t))) : Math.min(p, c));
    }
    // the shaded kWh are all on the left axis (shared nearby is at most the spare solar)
    const band = (a, b, cls, key) => {
      if (!b.some((v, k) => v - a[k] > 1e-9)) return;
      const xy = (t, v) => `${x(t)},${y(v)}`;
      svgEl('polygon', {points: ts.map((t, k) => xy(t, b[k])).concat(ts.map((t, k) => xy(t, a[k])).reverse()).join(' '), class: cls, 'data-series': key}, svg);
    };
    if (Q) { band(lo, mid, 'profile-shared-area', 'shared'); band(mid, top, 'profile-spare-area', 'to-grid'); }
    else band(lo, top, 'profile-spare-area', 'spare');
    // each hour's numbers, for the tooltip-free check: host + shared + still to the grid = production where P > host
    svg.dataset.hours = JSON.stringify(P.map((p, i) => {
      const spare = Math.max(0, p - C[i]), shared = Q ? Math.min(spare, Q[i]) : null;
      return {production: p, host: C[i], partners: Q ? Q[i] : null, spare, shared, to_grid: Q ? spare - shared : spare};
    }));
    const lines = svgEl('g', {}, svg);
    for (const s of series) {
      svgEl('polyline', {points: s.vals.map((v, i) => `${x(i)},${y(v)}`).join(' '), fill: 'none', stroke: s.color, 'stroke-width': s === series[0] ? 3 : 2,
        'stroke-linecap': 'round', 'stroke-linejoin': 'round', 'data-series': s.key || '', 'data-axis': 'left'}, lines);
      s.vals.forEach((v, i) => {
        const dot = svgEl('circle', {cx: x(i), cy: y(v), r: 2, fill: s.color}, lines);
        svgEl('title', {}, dot).textContent = `${String(i).padStart(2, '0')}:00 · ${s.label}: ${fmt(v, 1)} kWh`;
      });
    }
    host.replaceChildren(svg);
    return {log};
  }

  const sum24 = rows => Array.from({length: 24}, (_, h) => Math.round(rows.reduce((t, r) => t + (Number(r[h]) || 0), 0) * 10) / 10);
  const hostNote = (D, scen) => D.case_kind === 'worked_example'
    ? `host consumption = the building's hourly demand (${OL.scenario(scen)}, ${D.label})`
    : `host consumption = the building's hourly demand (school proxy demand profile, ${OL.scenario(scen)}; modelled, not metered)`;
  const prodNote = layout => layout === 'as_installed'
    ? 'Production = the installed panels\' modelled hourly solar.'
    : `Production = the ${OL.layout(layout)} layout's modelled hourly solar.`;
  // one note structure on both tabs (7 Dec 2026): date and day type, then what each line is
  const dayHead = (d) => `${d.day} · ${d.label}.`;

  // the Energy to spare tab's day: production and host consumption of the tab's layout and scenario
  function spareDaySource(D, scen, layout) {
    if (!D || !D.days) return null;
    return {keys: Object.keys(D.days), label: k => D.days[k].label,
      note: k => `${dayHead(D.days[k])} ${prodNote(layout)} ${hostNote(D, scen).replace(/^h/, 'H')}. Spare solar = production above host consumption.`,
      get: k => ({series: [{...LINES.production, vals: D.days[k].production_kwh}, {...LINES.host, vals: D.days[k].demand_kwh[scen]}]})};
  }

  // the Sharing tab's day: production, host consumption and the chosen partners' consumption (opts.partners:
  // {ids, route}), re-summed from the hourly file's days[k].partner_demand_kwh. The same three days for every worked
  // example: CEP9's real members come from its step 7 guest demand file (7 Dec 2026, was site_data.json's
  // summer/winter days).
  function sharingDaySource(b, opts, D) {
    if (!D || !D.days) return null;
    const scen = D.scenarios.includes(opts.scenario) ? opts.scenario : (D.scenarios.includes('base') ? 'base' : D.scenarios[0]);
    const P = opts.partners, ids = P ? P.ids : null;
    const have = k => !!(ids && D.days[k].partner_demand_kwh && ids.every(i => D.days[k].partner_demand_kwh[i]));
    const who = D.case_kind === 'worked_example'
      ? n => (n === 1 ? 'the one partner' : `the ${n} partners`) + ' chosen'
      : n => n === 1 ? 'the one real community member' : `the ${n} real community members`;
    return {keys: Object.keys(D.days), label: k => D.days[k].label,
      noPartners: k => ids && !ids.length ? 'No partners chosen' : have(k) ? 'No partners' : NO_PARTNERS,
      fixedNote: D.case_kind === 'worked_example' ? "the fixed hourly shares, used for the yearly figures, can give less" : "CEP9's real fixed split can give less",
      note: k => {
        const head = `${dayHead(D.days[k])} ${prodNote(D.layout)} ${hostNote(D, scen).replace(/^h/, 'H')}.`;
        if (ids && !ids.length) return `${head} ${P.removed ? 'No partners: the host uses its own solar and the rest goes to the grid.' : 'No sharing partners on this route.'}`;
        if (!have(k)) return `${head} ${NO_PARTNERS}`;
        // P.removed: partners the owner clicked off the Sharing map (owner.js, 7 Dec 2026); they are left out of the sum
        return `${head} Sharing partners' consumption = the summed hourly demand of ${who(ids.length)}${P.removed ? ` (${P.removed} removed by you)` : ''}` +
          `${P.route ? ` (${P.route})` : ''}, modelled${D.case_kind === 'worked_example' ? '' : ' from proxy demand profiles'}. Shared nearby = the smaller of spare solar and the partners' consumption each hour: ` +
          `the most they could take; ${D.case_kind === 'worked_example' ? "the fixed hourly shares, used for the yearly figures," : "CEP9's real fixed split"} can give less.`;
      },
      get: k => {
        const d = D.days[k];
        return {series: [{...LINES.production, vals: d.production_kwh}, {...LINES.host, vals: d.demand_kwh[scen]}],
          partners: have(k) && ids.length ? {...LINES.partners, vals: sum24(ids.map(i => d.partner_demand_kwh[i]))} : null};
      }};
  }

  // ---------- 1b. where each building's energy comes from (Sharing tab, 9 Dec 2026, Daria) ----------
  // Under the day chart, for the day the chart shows (Daria, 9 Dec 2026: August pies only when August is shown), two
  // pies: the sharing partners' use and the host's use, split into "from the panels" and "from the grid". Day totals
  // of the same modelled hours as the chart: the host's use from the panels = the sum of min(production, host use); the
  // partners' = the sum of "Shared nearby" = min(spare solar, partners' use), the most they could take. The rest of
  // each use comes from the grid. Drawn with the chart, so they follow the day buttons and the partners chosen.
  const PIE = {panels: {label: 'From the panels', color: '#d5a532'}, grid: {label: 'From the grid', color: '#9aa49d'}};
  function dayShares(day) {
    const P = day.series[0].vals, C = day.series[1].vals, Q = day.partners ? day.partners.vals : null;
    const host = {use: 0, solar: 0}, partners = Q ? {use: 0, solar: 0} : null;
    P.forEach((p, i) => {
      const c = Number(C[i]) || 0;
      host.use += c; host.solar += Math.min(p, c);
      if (Q) { const q = Number(Q[i]) || 0; partners.use += q; partners.solar += Math.min(Math.max(0, p - c), q); }
    });
    return {host, partners};
  }
  // one pie: the "from the panels" slice clockwise from 12 o'clock, the grid the rest; a 2px card-coloured gap between
  function pie(parent, part, aria, gap = '#f5f8f3') {      // gap: the colour between the slices (the card's)
    const c = 40, R = 37, svg = svgEl('svg', {viewBox: '0 0 80 80', class: 'share-pie', role: 'img', 'aria-label': aria}, parent);
    const f = part && part.use > 0 ? Math.min(1, part.solar / part.use) : null;
    if (f == null) { svgEl('circle', {cx: c, cy: c, r: R - 1, class: 'share-pie-empty'}, svg); return svg; }
    const at = t => [c + R * Math.sin(2 * Math.PI * t), c - R * Math.cos(2 * Math.PI * t)];
    const slice = (a, b, key) => {
      const s = PIE[key], attrs = {fill: s.color, stroke: gap, 'stroke-width': 2, 'stroke-linejoin': 'round', 'data-slice': key};
      const e = b - a >= 1 - 1e-9 ? svgEl('circle', {cx: c, cy: c, r: R, ...attrs}, svg)
        : svgEl('path', {d: `M${c},${c} L${at(a).join(',')} A${R},${R} 0 ${b - a > 0.5 ? 1 : 0} 1 ${at(b).join(',')} Z`, ...attrs}, svg);
      svgEl('title', {}, e).textContent = `${s.label}: ${fmt(100 * (b - a))}%`;
    };
    if (f > 1e-9) slice(0, f, 'panels');
    if (f < 1 - 1e-9) slice(f, 1, 'grid');
    return svg;
  }
  const pct = f => f > 0 && f < 0.005 ? 'under 1' : fmt(100 * f);
  // 14 Dec 2026 (Sindhu, Daria): the pies sit small in the dark green card ("Solar used nearby", ui.card) above the
  // chart, for the day the chart shows; their full breakdown (kWh, legend, how they are worked out) opens in a pop-up
  // (a <dialog>), so the chart comes right after the card. The full box keeps its id (#sharing-pies) and its data.
  function piesDialog(ui) {
    let dlg = $(`${ui.pies}-dialog`);
    if (dlg) return dlg;
    dlg = el('dialog', {id: `${ui.pies}-dialog`, class: 'share-dialog', 'aria-labelledby': `${ui.pies}-title`}, document.body);
    const x = el('button', {type: 'button', class: 'share-dialog-close', 'aria-label': 'Close', text: '×'}, dlg);
    x.addEventListener('click', () => dlg.close());
    dlg.addEventListener('click', e => { if (e.target === dlg) dlg.close(); });     // a click on the dimmed page closes it
    return dlg;
  }
  function clearPies(ui) {
    const card = ui.card && $(ui.card);
    if (card) { card.classList.remove('has-pies'); card.querySelector('.share-mini')?.remove(); }
    const box = $(ui.pies), dlg = $(`${ui.pies}-dialog`);
    if (box) box.replaceChildren();
    if (dlg && dlg.open) dlg.close();
  }
  function miniPies(ui, label, rows) {
    const card = ui.card && $(ui.card);
    if (!card) return;
    let mini = card.querySelector('.share-mini');
    if (!mini) mini = el('div', {class: 'share-mini'}, card);
    card.classList.add('has-pies');
    mini.replaceChildren();
    el('span', {class: 'share-mini-day', text: `${label} · from the panels`}, mini);
    const row = el('div', {class: 'share-mini-row'}, mini);
    for (const [who, name, part] of rows) {
      const f = part && part.use > 0 ? part.solar / part.use : null;
      const fig = el('figure', {class: 'share-mini-fig', 'data-who': who}, row);
      pie(fig, part, f == null ? `${label}: ${name}, no partners` : `${label}: ${name}, ${pct(f)}% from the panels`, '#173e34');
      const cap = el('figcaption', {}, fig);
      el('span', {text: name}, cap);
      el('b', {text: f == null ? '—' : `${pct(f)}%`}, cap);
    }
    const more = el('button', {type: 'button', class: 'share-mini-more', text: 'See the breakdown', 'aria-haspopup': 'dialog'}, mini);
    more.addEventListener('click', () => piesDialog(ui).showModal());
  }
  function drawPies(ui, src, active) {
    const dlg = piesDialog(ui);
    let box = $(ui.pies);
    if (!box) box = el('div', {id: ui.pies, class: 'share-pies'});
    if (box.parentNode !== dlg) dlg.append(box);
    box.replaceChildren();
    const head = el('div', {class: 'profile-heading'}, box), hd = el('div', {}, head);
    el('span', {class: 'tag', text: 'ENERGY SOURCES'}, hd);
    el('h4', {id: `${ui.pies}-title`, text: "Where each building's energy comes from"}, hd);
    const grid = el('div', {class: 'share-pies-grid'}, box);
    for (const k of [active]) {
      const day = src.get(k), sh = dayShares(day);
      miniPies(ui, src.label(k), [['partners', 'Partners', sh.partners], ['host', 'Host', sh.host]]);
      const col = el('div', {class: 'share-day is-active', 'data-day': k}, grid);
      el('strong', {text: src.label(k)}, col);
      const pair = el('div', {class: 'share-pair'}, col);
      for (const [who, name, part] of [['partners', "Partners' use", sh.partners], ['host', "Host's use", sh.host]]) {
        const fig = el('figure', {class: 'share-fig', 'data-who': who}, pair);
        if (part) { fig.dataset.use = String(Math.round(part.use * 10) / 10); fig.dataset.solar = String(Math.round(part.solar * 10) / 10); }
        const f = part && part.use > 0 ? part.solar / part.use : null;
        pie(fig, part, f == null ? `${src.label(k)}: ${name}, no partners` : `${src.label(k)}: ${name}, ${pct(f)}% from the panels, ${pct(1 - f)}% from the grid`);
        const cap = el('figcaption', {}, fig);
        el('span', {class: 'share-who', text: name}, cap);
        if (f == null) { el('span', {class: 'share-kwh', text: src.noPartners ? src.noPartners(k) : 'No partners'}, cap); continue; }
        el('b', {text: `${pct(f)}%`}, cap);
        el('span', {text: 'from the panels'}, cap);
        el('span', {class: 'share-kwh', text: `${fmt(part.solar)} of ${fmt(part.use)} kWh`}, cap);
      }
    }
    const lg = el('div', {class: 'profile-legend share-legend'}, box);
    for (const s of Object.values(PIE)) { const e = el('span', {}, lg), i = el('i', {class: 'swatch'}, e); i.style.background = s.color; el('span', {text: s.label}, e); }
    el('p', {class: 'profile-note', text: `Each pie is the whole modelled day chosen in the hourly chart (Production vs consumption). From the panels: for the host, ` +
      `its own solar up to its use each hour; for the partners, the spare solar up to their use each hour (the most they could take; ` +
      `${src.fixedNote || "fixed hourly shares can give less"}). The rest comes from the grid. The pies change with the partners chosen.`}, box);
  }

  // one "Production vs consumption" card: ui = {section, options, chart, legend, note, pies (element ids)}
  function drawDay(ui, key, src) {
    const section = $(ui.section), opt = $(ui.options);
    if (!section || !opt) return;
    if (!src) { section.hidden = true; if (ui.pies) clearPies(ui); return; }
    section.hidden = false;
    const active = src.keys.includes(st.day[key]) ? st.day[key] : src.keys[0];
    st.day[key] = active;
    opt.replaceChildren();
    for (const k of src.keys) {
      const btn = el('button', {type: 'button', text: src.label(k), 'aria-pressed': String(k === active)}, opt);
      btn.addEventListener('click', () => { st.day[key] = k; drawDay(ui, key, src); });
    }
    const {series, partners} = src.get(active);
    const lines = partners ? series.concat(partners) : series;
    const names = lines.map(s => s.label).concat(partners ? ['Shared nearby', 'Still to the grid'] : []);
    const {log} = dayChart($(ui.chart), lines, `${src.label(active)} hourly comparison. ${names.join(', ').replace(/, ([^,]*)$/, ' and $1')}.`, partners);
    const lg = $(ui.legend);
    lg.replaceChildren();
    for (const s of lines) { const e = el('span', {}, lg), i = el('i', {}, e); i.style.setProperty('--series-color', s.color); el('span', {text: s.label}, e); }
    if (partners) { const e = el('span', {class: 'profile-legend-shared'}, lg); el('i', {class: 'swatch'}, e); el('span', {text: 'Shared nearby'}, e); }
    { const e = el('span', {class: 'profile-legend-spare'}, lg); el('i', {class: 'swatch'}, e); el('span', {text: partners ? 'Still to the grid' : 'Spare solar'}, e); }
    let gap = $(ui.note);
    const how = gap && gap.closest('details');      // the Sharing tab keeps it in the drop-down "How this chart is made"
    if (!gap) gap = el('p', {id: ui.note, class: 'profile-note'});
    lg.after(how || gap);
    const note = src.note(active);
    (how || gap).hidden = !note;
    gap.dataset.partners = partners ? 'shown' : 'not-exported';
    gap.dataset.axis = log ? 'log' : 'single';
    gap.textContent = `${note}${log ? " Log scale: each gridline is 10 times the one below, so the partners' use fits on the same chart as " +
      'the solar; under 1 kWh (night-time solar) is drawn on the bottom line, and the shaded areas are not to scale.' : ''}`;
    if (ui.pies) drawPies(ui, src, active);
  }
  const SHARING_DAY = {section: 'sharing-profile', options: 'profile-day-options', chart: 'sharing-profile-chart', legend: 'sharing-profile-legend', note: 'sharing-profile-gap', pies: 'sharing-pies', card: 's-card'};
  const SPARE_DAY = {section: 'spare-day', options: 'spare-day-options', chart: 'spare-day-chart', legend: 'spare-day-legend', note: 'spare-day-note'};
  // the Sharing tab's layout (8 Dec 2026, its Panel type + Layout switches): that layout's production and the host's
  // demand from the file's layouts block (the same data as Energy to spare); the partners' demand is the main block's
  function renderDay(b, opts, D) {
    const L = D && opts.layout && opts.layout !== D.layout ? layoutData(D, opts.layout) : null;
    const D2 = L && L.days ? {...D, layout: opts.layout, scenarios: L.scenarios,
      days: Object.fromEntries(Object.entries(L.days).map(([k, d]) => [k, {...(D.days[k] || {}), ...d}]))} : D;
    drawDay(SHARING_DAY, `sharing:${b.id}`, sharingDaySource(b, opts, D2));
  }

  // ---------- 2. spare solar, 365 days x 24 Barcelona clock hours ----------
  function localGrid(D, values) {
    const start = Date.parse(D.start_utc), jan1 = Date.UTC(D.calendar_year, 0, 1);
    const grid = Array.from({length: 365}, () => new Array(24).fill(0));
    let run = 0;
    for (let i = 0; i < values.length; i++) {
      while (run + 1 < D.utc_offsets.length && D.utc_offsets[run + 1][0] <= i) run++;
      const t = new Date(start + (i + D.utc_offsets[run][1]) * 3600e3);
      const d = Math.max(0, Math.min(364, Math.floor((Date.UTC(t.getUTCFullYear(), t.getUTCMonth(), t.getUTCDate()) - jan1) / 864e5)));
      grid[d][t.getUTCHours()] += values[i];        // as step09 site_views.to_grid: the total always matches
    }
    return grid;
  }

  function heatmap(host, readout, D, scen) {
    const cuts = D.colour_kwh;
    const colorOf = v => (v < 0.05 ? STEPS[0] : STEPS[1 + Math.min(cuts.length - 1, cuts.slice(1).filter(c => v >= c).length)]);
    const grid = localGrid(D, D.spare_kwh[scen]);
    const W = chartWidth(host, 900), narrow = W < NARROW_W;
    redrawOnCross(host, () => heatmap(host, readout, D, scen));
    const m = {l: narrow ? 26 : 46, r: 8, t: 8, b: 26}, ch = 12, cw = (W - m.l - m.r) / 365, H = m.t + 24 * ch + m.b;
    const svg = svgEl('svg', {viewBox: `0 0 ${W} ${H}`, role: 'img', preserveAspectRatio: 'xMidYMid meet',
      'aria-label': `Spare solar every hour of ${D.calendar_year}, ${OL.scenario(scen)}: day of the year across, hour of the day down.`});
    const g = svgEl('g', {}, svg);
    grid.forEach((day, d) => day.forEach((v, h) => {
      svgEl('rect', {x: m.l + d * cw, y: m.t + h * ch, width: cw + 0.3, height: ch + 0.3, fill: colorOf(v)}, g);
    }));
    // phone: 00 / 06 / 12 / 18 and one letter a month
    for (let h = 0; h < 24; h += narrow ? 6 : 3) svgEl('text', {x: m.l - 6, y: m.t + (h + 0.5) * ch + 4, 'text-anchor': 'end', class: 'spare-axis-label'}, svg).textContent = String(h).padStart(2, '0') + (narrow ? '' : ':00');
    for (let mo = 0; mo < 12; mo++) {
      const d = Math.round((Date.UTC(D.calendar_year, mo, 1) - Date.UTC(D.calendar_year, 0, 1)) / 864e5);
      svgEl('text', {x: m.l + d * cw + 2, y: H - 8, class: 'spare-axis-label'}, svg).textContent = narrow ? MONTHS[mo][0] : MONTHS[mo];
    }
    const hit = svgEl('rect', {x: m.l, y: m.t, width: 365 * cw, height: 24 * ch, fill: 'transparent'}, svg);
    const hh = h => String(h).padStart(2, '0') + ':00';
    hit.addEventListener('pointermove', evt => {
      const r = svg.getBoundingClientRect();
      const d = Math.max(0, Math.min(364, Math.floor((((evt.clientX - r.left) / r.width) * W - m.l) / cw)));
      const h = Math.max(0, Math.min(23, Math.floor((((evt.clientY - r.top) / r.height) * H - m.t) / ch)));
      const t = new Date(Date.UTC(D.calendar_year, 0, 1 + d));
      readout.textContent = `${WEEKDAYS[t.getUTCDay()]} ${t.getUTCDate()} ${MONTHS[t.getUTCMonth()]}, ${hh(h)}-${hh((h + 1) % 24)}: ${fmt(grid[d][h], 1)} kWh spare`;
    });
    hit.addEventListener('pointerleave', () => { readout.textContent = 'Point at the chart to read one hour.'; });
    host.replaceChildren(svg);
  }

  function heatLegend(host, cuts) {
    host.replaceChildren();
    const names = ['0', `under ${cuts[1]}`, ...cuts.slice(1, -1).map((c, i) => `${c}-${cuts[i + 2]}`), `${cuts[cuts.length - 1]}+ kWh`];
    STEPS.forEach((c, i) => { const s = el('span', {}, host); el('i', {class: 'swatch'}, s).style.background = c; s.append(document.createTextNode(names[i])); });
    el('span', {class: 'hourly-legend-note', text: 'kWh of spare solar in one hour'}, host);
  }

  // ---------- 3. the "Energy to spare" tab (7 Dec 2026) ----------
  // The building on its own, before any neighbours. Right panel (#spare-controls, in the tab): layout and demand
  // switches, then solar produced, used by the building itself (produced - spare), spare solar and its share, all from
  // the same hourly file. Left side (#spare-left, in place of the 3D map, which is only hidden): the panel-layout plan
  // (opts.plan, drawn by owner.js from the same roof data as the map), the 8,760-hour chart and the day chart.
  // Phone: #spare-left sits in the tab under the numbers (#spare-stage-slot).
  const PHONE = window.matchMedia('(max-width: 900px)');
  function left() {
    const s = $('spare-left');
    const parent = PHONE.matches ? $('spare-stage-slot') : document.querySelector('.map-stage');
    if (s && parent && s.parentElement !== parent) parent.append(s);
    return s;
  }
  PHONE.addEventListener('change', () => { left(); resizeMap(); });

  function resizeMap() {
    // the ArcGIS SceneView follows its container's size; a resize event also nudges anything listening to the window
    requestAnimationFrame(() => requestAnimationFrame(() => window.dispatchEvent(new Event('resize'))));
  }

  // the tab is open: the left side shows the scrolling panel and the 3D map is hidden (kept, not destroyed)
  function setOpen(open) {
    if (st.open === open) return;
    st.open = open;
    document.body.classList.toggle('spare-view', open);
    const s = left();
    if (s) { s.hidden = !open; if (open) s.scrollTop = 0; }
    resizeMap();
  }

  // the layouts with hourly results in this file: the main one at the top level, any other under layouts[key]
  function layoutData(D, key) {
    if (key === D.layout) return D;
    const L = D.layouts && D.layouts[key];
    return L && L.spare_kwh && L.totals ? {...D, ...L, layout: key} : null;
  }

  function renderSpare(b, opts = {}) {
    const mine = ++stageToken;
    left();
    const ctl = $('spare-controls'), charts = $('spare-charts');
    ctl.replaceChildren(); charts.replaceChildren();
    ctl.dataset.building = charts.dataset.building = b ? b.id : '';
    const head = el('div', {class: 'spare-stage-head'}, charts);
    const t = el('div', {}, head);
    el('span', {class: 'tag', text: 'FULL YEAR · 8,760 HOURS'}, t);
    const title = el('h2', {id: 'spare-title', text: 'Spare solar, every hour of the year'}, t);
    if (b) el('p', {class: 'spare-stage-building', text: b.name}, t);
    if (!b || !b.hourly) {
      if (opts.plan) opts.plan(opts.layout);
      el('p', {class: 'hypo-note', id: 'spare-not-run', text: (b && b.hourly_missing) || 'Not run yet: no hourly results for this building.'}, charts);
      return;
    }
    load(`data/${b.hourly}`).then(D => { if (mine === stageToken) drawSpare(ctl, charts, title, b, D, opts); })
      .catch(() => {
        if (mine !== stageToken) return;
        if (opts.plan) opts.plan(opts.layout);
        el('p', {class: 'hypo-note', id: 'spare-not-run', text: 'Not run yet: the hourly results could not be loaded.'}, charts);
      });
  }

  function drawSpare(ctl, s, title, b, D, opts) {
    // the map's orientation picks the list: South layouts (layout_order_south) when it shows South, East-West otherwise
    const south = /_south$/.test(String(opts.layout || '')) && (D.layout_order_south || []).length;
    const keys = [...(D.layout === 'as_installed' ? ['as_installed'] : []), ...(south ? D.layout_order_south : D.layout_order)];
    const ready = keys.filter(k => layoutData(D, k));
    // the map's layout if it has results; otherwise the file's main layout, and the map follows (opts.onLayout).
    // The real case (CEP9, 7 Dec 2026) opens on "As installed", which the Roof tab has no button for: the tab keeps its
    // own pick, and follows the map once a 540 / 420 W layout is picked (here or on the Roof tab after one was picked here)
    let key = ready.includes(opts.layout) ? opts.layout : D.layout;
    if (D.layout === 'as_installed') {
      const own = ready.includes(st.layout[b.id]) ? st.layout[b.id] : 'as_installed';
      key = own !== 'as_installed' && ready.includes(opts.layout) ? opts.layout : own;
      st.layout[b.id] = key;
    }
    if (key !== opts.layout && opts.onLayout) opts.onLayout(key);
    // the plan at the top of the left panel: always the layout of the numbers
    if (opts.plan) opts.plan(key);
    const L = layoutData(D, key);
    const scen = L.scenarios.includes(st.scen[b.id]) ? st.scen[b.id] : (L.scenarios.includes('base') ? 'base' : L.scenarios[0]);
    st.scen[b.id] = scen;
    const whatIf = D.layout === 'as_installed' && key !== 'as_installed' ? ` (${WHAT_IF})` : '';
    title.textContent = `Spare solar, every hour of the year · ${OL.layout(key)}${whatIf} · ${OL.scenario(scen)}`;
    el('p', {class: 'hourly-badge', id: 'spare-label', text: `${D.case_label} · ${D.label}`}, ctl);
    const names = ready.map(OL.layout);
    const lockNote = `Not run yet: hourly results only exist for the ${names.join(' and ')} layout${names.length > 1 ? 's' : ''}.`;
    // the Roof tab's Panel type and Layout switches (8 Dec 2026), on the map's choice (state shared through onLayout)
    if (LAYOUT_KEY.test(key)) st.last[b.id] = key;
    else if (LAYOUT_KEY.test(opts.layout || '') && !st.last[b.id]) st.last[b.id] = opts.layout;
    const lay = layoutPicker(ctl, {id: 'spare-layouts', key, last: st.last[b.id], sfx: south ? '_south' : '', asInstalled: keys.includes('as_installed'),
      ready: k => ready.includes(k), lockNote,
      onPick: k => { st.layout[b.id] = k; if (opts.onLayout) opts.onLayout(k); renderSpare(b, {...opts, layout: k}); }});
    // the Roof tab's Panel orientation switch (8 Dec 2026, owner.js): South is open where this file has South results
    if (opts.orient) opts.orient(lay, {south: !!south, southReady: (D.layout_order_south || []).some(k => layoutData(D, k))});
    if (ready.length < keys.length) el('small', {class: 'range-note', id: 'spare-layout-note', text: lockNote}, lay);
    const sc = el('div', {class: 'control hourly-control', id: 'spare-scenario'}, ctl);
    el('span', {text: 'DEMAND SCENARIO'}, sc);
    seg(sc, 'Demand scenario for the spare-solar numbers and chart', ['low', 'base', 'high'].map(k => ({key: k, label: SCEN_LABEL[k], locked: !L.scenarios.includes(k), note: 'Not run yet'})),
      scen, k => { st.scen[b.id] = k; renderSpare(b, {...opts, layout: key}); });
    if (['low', 'base', 'high'].some(k => !L.scenarios.includes(k))) {
      el('small', {class: 'range-note', id: 'spare-scenario-note', text: `${NOT_RUN_SCEN}${D.scenarios_missing_note ? ' ' + D.scenarios_missing_note.replace(/^Low and high demand/, `${OL.scenario('low')} and ${OL.scenario('high')}`) : ''}`}, sc);
    }
    // one file, one layout, one scenario: used by the building + spare = produced, exactly
    const P = L.production_kwh_year, S = L.totals[scen].spare_kwh, U = P - S;
    const spareShare = Math.round(S / P * 1000) / 10;
    const tot = el('div', {class: 'spare-totals', id: 'spare-totals'}, el('div', {class: 'metric-card spare-card'}, ctl));
    const fact = (key2, label, value, unit, sub) => {
      const f = el('div', {'data-fact': key2}, tot);
      el('span', {class: 'metric-label', text: label}, f);
      const n = el('strong', {text: value}, f);
      if (unit) { n.append(' '); el('small', {text: unit}, n); }
      el('span', {class: 'metric-foot', text: sub || ''}, f);
    };
    fact('produced', 'Solar produced a year', fmt(P), 'kWh');
    fact('used', 'Used by the building itself', fmt(U), 'kWh', `${fmt(100 - spareShare, 1)}% of the solar`);
    fact('spare', 'Spare solar a year', fmt(S), 'kWh');
    fact('share', 'Share of the solar that is spare', `${fmt(spareShare, 1)}%`);
    const heatHost = el('div', {class: 'spare-heatmap', id: 'spare-heatmap'}, s);
    const readout = el('p', {class: 'profile-note hourly-readout', text: 'Point at the chart to read one hour.'}, s);
    heatmap(heatHost, readout, L, scen);
    heatLegend(el('div', {class: 'profile-legend hourly-heat-legend'}, s), L.colour_kwh);
    const how = el('details', {class: 'details', id: 'spare-how'}, s);
    el('summary', {text: 'How these numbers are worked out'}, how);
    el('p', {text: `Used by the building itself = solar produced minus spare solar. Spare = solar minus the building's own use, where above 0, each hour (${OL.scenario(scen)}). ` +
      `${OL.layout(key)} layout, ${SCHEDULE_LABEL[L.schedule] || L.schedule} schedule, ${L.calendar_year} calendar, Barcelona clock time. ` +
      `${D.case_label}: ${D.label}; not measured flows.` +
      (key !== D.layout && L.source ? ` Solar of the ${OL.layout(key)} layout: modelled (${L.source}); the building's demand as for ${OL.layout(D.layout)}.` : '')}, how);
    // the day chart (moved from the Sharing tab, 7 Dec 2026): production and host consumption, same scenario
    // first, above the 8,760-hour chart (10 Dec 2026)
    const card = el('section', {id: 'spare-day', class: 'profile-comparison', 'aria-labelledby': 'spare-day-title'});
    s.prepend(card);
    const hd = el('div', {class: 'profile-heading'}, card), ht = el('div', {}, hd);
    el('span', {class: 'tag', text: 'HOURLY MATCH'}, ht);
    el('h3', {id: 'spare-day-title', text: 'Production vs consumption'}, ht);
    el('p', {class: 'profile-note', text: 'Modelled average day: compare rooftop solar with building use and the solar left over.'}, card);
    el('div', {id: 'spare-day-options', class: 'profile-day-options', role: 'group', 'aria-label': 'Choose a representative day'}, card);
    el('div', {id: 'spare-day-chart', class: 'profile-chart'}, card);
    el('div', {id: 'spare-day-legend', class: 'profile-legend'}, card);
    drawDay(SPARE_DAY, `spare:${b.id}`, spareDaySource(L, scen, key));
  }

  // the Sharing tab: the day chart with the partners' consumption (the 8,760-hour chart and the plain day chart are in
  // the Energy to spare tab, 7 Dec 2026)
  function render(b, opts = {}) {
    const mine = ++token;
    st.b = b; st.opts = opts;
    if (!b || !b.showcase || !b.hourly) { renderDay(b || {id: ''}, opts, null); return; }
    load(`data/${b.hourly}`).then(D => { if (mine === token) renderDay(b, opts, D); })
      .catch(() => { if (mine === token) renderDay(b, opts, null); });
  }

  // 12 Dec 2026: the day chart's pieces are also used by the Research page (research.html, app.js), so its CEP9 day
  // chart is the Energy to spare tab's chart: drawDay(ui, key, src), spareDaySource(D, scenario, layout), LINES
  window.HourlyCharts = {render, renderSpare, show: setOpen, localGrid, close: () => setOpen(false), layoutPicker,
    drawDay, dayChart, spareDaySource, LINES};
})();
