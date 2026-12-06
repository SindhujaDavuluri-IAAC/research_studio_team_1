// Sharing tab charts of the worked examples (6 Dec 2026). One set of chart functions for every building:
// HourlyCharts.render(building, {scenario, days}) with the building's entry from data/buildings.json.
//  1. "Production vs consumption" (#sharing-profile in index.html): one representative day, three solid lines
//     (Production, Host consumption = the host's whole hourly demand from step 05, Shared nearby = step 7's
//     default route) and shades only where production is above host consumption ("Spare solar"). CEP9 draws them
//     from its site_data.json days (use_host = its school proxy demand); the other worked examples from
//     data/hourly/<id>.json (step 09 export_hourly.py: demand_kwh, hourly_shared_kwh). A building whose step 7
//     result is not rerun shows Production and Host consumption and says why Shared nearby is missing.
//  2. "Spare solar, every hour of the year": a green button in the Sharing tab opens the 8,760-hour chart large in
//     the bottom two thirds of the map column (map shrinks to the top third); the button again or x closes it.
// Data files are loaded only when the Sharing tab is drawn. Only the main layout is charted; the other 3 are locked.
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
  const LAYOUT_LABEL = {as_installed: 'As installed', '540_neat': '540 W neat', '540_max': '540 W max', '420_neat': '420 W neat', '420_max': '420 W max'};
  const SCEN_LABEL = {low: 'Low', base: 'Base', high: 'High'};
  const SCHEDULE_LABEL = {closed_weekends: 'Closed at weekends', typical: 'Typical'};
  const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  const WEEKDAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
  const CEP9_DAYS = {summer_weekday: 'Summer weekday', winter_weekday: 'Winter weekday'};
  // the CEP9 chart's colours for solar, solar used by the host and solar shared nearby
  const LINES = {production: {label: 'Production', color: '#d5a532'}, host: {label: 'Host consumption', color: '#438766'},
    shared: {label: 'Shared nearby', color: '#df8055'}};
  // research page heatmap colours (styles.css --seq-0, --seq-2 ... --seq-5)
  const STEPS = ['#f1eee6', '#a3b89e', '#6d8b74', '#3f6656', '#1f3a33'];
  const NOT_RUN_SCEN = 'Not run yet: only the base demand scenario exists for this case';
  const cache = {};
  const st = {b: null, opts: {}, open: false, day: {}, scen: {}};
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

  // ---------- 1. production vs consumption, one day, solid lines ----------
  function dayChart(host, series, aria) {
    const W = 520, H = 210, L = 42, R = 12, T = 12, B = 30, plotW = W - L - R, plotH = H - T - B;
    const n = series[0].vals.length;
    const peak = Math.max(1, ...series.flatMap(s => s.vals));
    const step = Math.max(1, Math.ceil(peak / 4 / 10) * 10), yMax = step * 4;
    const x = i => L + (i / (n - 1)) * plotW, y = v => T + plotH - (v / yMax) * plotH;
    const svg = svgEl('svg', {viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': aria});
    for (let i = 0; i <= 4; i++) {
      const v = step * i;
      svgEl('line', {x1: L, x2: W - R, y1: y(v), y2: y(v), class: 'profile-gridline'}, svg);
      svgEl('text', {x: L - 7, y: y(v) + 3, 'text-anchor': 'end', class: 'profile-axis-label'}, svg).textContent = fmt(v);
    }
    [0, 6, 12, 18, 23].forEach(h => { svgEl('text', {x: x(h), y: H - 8, 'text-anchor': 'middle', class: 'profile-axis-label'}, svg).textContent = String(h).padStart(2, '0'); });
    const pts = vals => vals.map((v, i) => `${x(i)},${y(v)}`).join(' ');
    // "Spare solar": shaded only between production (series[0]) and host consumption (series[1]) where production is
    // higher; the lines are straight between hours, so each crossing is placed where the two straight lines meet
    const P = series[0].vals, C = series[1].vals, up = [], low = [];
    for (let i = 0; i < n; i++) {
      up.push([i, P[i]]); low.push([i, Math.min(P[i], C[i])]);
      const a = P[i] - C[i], b2 = i + 1 < n ? P[i + 1] - C[i + 1] : a;
      if ((a > 0 && b2 < 0) || (a < 0 && b2 > 0)) {
        const t = a / (a - b2), v = P[i] + t * (P[i + 1] - P[i]);
        up.push([i + t, v]); low.push([i + t, v]);
      }
    }
    if (P.some((p, i) => p > C[i])) {
      const xy = ([i, v]) => `${L + (i / (n - 1)) * plotW},${y(v)}`;
      svgEl('polygon', {points: up.map(xy).concat(low.reverse().map(xy)).join(' '), class: 'profile-spare-area', 'data-series': 'spare'}, svg);
    }
    for (const s of series) {
      svgEl('polyline', {points: pts(s.vals), fill: 'none', stroke: s.color, 'stroke-width': s === series[0] ? 3 : 2, 'stroke-linecap': 'round', 'stroke-linejoin': 'round'}, svg);
      s.vals.forEach((v, i) => {
        const dot = svgEl('circle', {cx: x(i), cy: y(v), r: 2, fill: s.color}, svg);
        svgEl('title', {}, dot).textContent = `${String(i).padStart(2, '0')}:00 · ${s.label}: ${fmt(v, 1)} kWh`;
      });
    }
    host.replaceChildren(svg);
  }

  // the day's series: CEP9 from site_data.json days, the others from the hourly file
  function daySource(b, opts, D) {
    const days = opts.days;
    const cep9 = days ? Object.keys(CEP9_DAYS).filter(k => Array.isArray(days[k]?.solar) && days[k].solar.length === 24) : [];
    if (cep9.length) {
      return {keys: cep9, label: k => CEP9_DAYS[k], note: "Host consumption = CEP9's school proxy demand profile (modelled, not metered); shared nearby = its real fixed split.", get: k => [
        {...LINES.production, vals: days[k].solar.map(Number)},
        {...LINES.host, vals: (days[k].use_host || []).map(Number)},
        {...LINES.shared, vals: (days[k].to_guests || []).map(Number)}].filter(s => s.vals.length === 24)};
    }
    if (!D) return null;
    const scen = D.scenarios.includes(opts.scenario) ? opts.scenario : (D.scenarios.includes('base') ? 'base' : D.scenarios[0]);
    const sharing = Array.isArray(D.days[Object.keys(D.days)[0]]?.shared_kwh?.[scen]);
    const n = (D.sharing_partners || {})[scen];
    return {keys: Object.keys(D.days), label: k => D.days[k].label, sub: k => D.days[k].day,
      // step 7's default route and partners (export_hourly.py hourly_shared_kwh); none: "Sharing not rerun yet"
      note: sharing
        ? `${D.sharing_route} with ${n} partner${n === 1 ? '' : 's'} (step 7), ${SCEN_LABEL[scen].toLowerCase()} demand scenario; ${D.label}.`
        : `${(D.sharing_note || {})[scen] || 'Sharing not rerun yet.'} Shared nearby is not drawn; host consumption = the building's hourly demand (step 05, ${SCEN_LABEL[scen].toLowerCase()} demand scenario, ${D.label}).`,
      gap: !sharing,
      get: k => {
        const d = D.days[k];
        // host consumption = step 05's hourly host demand for this scenario and schedule, night hours included
        const lines = [{...LINES.production, vals: d.production_kwh}, {...LINES.host, vals: d.demand_kwh[scen]}];
        return sharing ? lines.concat({...LINES.shared, vals: d.shared_kwh[scen]}) : lines;
      }};
  }

  function renderDay(b, opts, D) {
    const section = $('sharing-profile'), opt = $('profile-day-options');
    if (!section || !opt) return;
    const src = daySource(b, opts, D);
    if (!src) { section.hidden = true; return; }
    section.hidden = false;
    const active = src.keys.includes(st.day[b.id]) ? st.day[b.id] : src.keys[0];
    st.day[b.id] = active;
    opt.replaceChildren();
    for (const k of src.keys) {
      const btn = el('button', {type: 'button', text: src.label(k), 'aria-pressed': String(k === active)}, opt);
      btn.addEventListener('click', () => { st.day[b.id] = k; renderDay(b, opts, D); });
    }
    const series = src.get(active);
    dayChart($('sharing-profile-chart'), series,
      `${src.label(active)} hourly comparison. ${series.map(s => s.label).join(', ').replace(/, ([^,]*)$/, ' and $1')}.`);
    const lg = $('sharing-profile-legend');
    lg.replaceChildren();
    for (const s of series) { const e = el('span', {}, lg), i = el('i', {}, e); i.style.setProperty('--series-color', s.color); el('span', {text: s.label}, e); }
    { const e = el('span', {class: 'profile-legend-spare'}, lg); el('i', {class: 'swatch'}, e); el('span', {text: 'Spare solar'}, e); }
    let gap = $('sharing-profile-gap');
    if (!gap) gap = el('p', {id: 'sharing-profile-gap', class: 'profile-note'});
    lg.after(gap);
    gap.hidden = !src.note;
    gap.dataset.sharing = src.gap ? 'not-rerun' : 'shown';
    gap.textContent = src.note ? `${src.sub ? src.sub(active) + '. ' : ''}${src.note}` : '';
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
    const W = 900, m = {l: 46, r: 8, t: 8, b: 26}, ch = 12, cw = (W - m.l - m.r) / 365, H = m.t + 24 * ch + m.b;
    const svg = svgEl('svg', {viewBox: `0 0 ${W} ${H}`, role: 'img', preserveAspectRatio: 'xMidYMid meet',
      'aria-label': `Spare solar every hour of ${D.calendar_year}, ${SCEN_LABEL[scen].toLowerCase()} demand: day of the year across, hour of the day down.`});
    const g = svgEl('g', {}, svg);
    grid.forEach((day, d) => day.forEach((v, h) => {
      svgEl('rect', {x: m.l + d * cw, y: m.t + h * ch, width: cw + 0.3, height: ch + 0.3, fill: colorOf(v)}, g);
    }));
    for (let h = 0; h < 24; h += 3) svgEl('text', {x: m.l - 6, y: m.t + (h + 0.5) * ch + 4, 'text-anchor': 'end', class: 'spare-axis-label'}, svg).textContent = String(h).padStart(2, '0') + ':00';
    for (let mo = 0; mo < 12; mo++) {
      const d = Math.round((Date.UTC(D.calendar_year, mo, 1) - Date.UTC(D.calendar_year, 0, 1)) / 864e5);
      svgEl('text', {x: m.l + d * cw + 2, y: H - 8, class: 'spare-axis-label'}, svg).textContent = MONTHS[mo];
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

  // the large chart under the map
  function stage() {
    let s = $('spare-stage');
    if (!s) {
      s = el('section', {id: 'spare-stage', class: 'spare-stage', 'aria-label': 'Spare solar, every hour of the year'});
      s.hidden = true;
      (document.querySelector('.map-stage') || document.body).append(s);
    }
    return s;
  }

  function resizeMap() {
    // the ArcGIS SceneView follows its container's size; a resize event also nudges anything listening to the window
    requestAnimationFrame(() => requestAnimationFrame(() => window.dispatchEvent(new Event('resize'))));
  }

  function setOpen(open) {
    st.open = open;
    document.body.classList.toggle('spare-open', open);
    stage().hidden = !open;
    const btn = $('spare-toggle');
    if (btn) { btn.setAttribute('aria-expanded', String(open)); btn.textContent = open ? 'Close: spare solar, every hour of the year' : 'Spare solar, every hour of the year'; }
    if (open) drawStage();
    // phone width: the chart sits under the map, above the tabs, so bring it into view
    if (open && window.matchMedia('(max-width: 900px)').matches) stage().scrollIntoView({block: 'start', behavior: 'smooth'});
    resizeMap();
  }

  function stageHead(s, b) {
    const head = el('div', {class: 'spare-stage-head'}, s);
    const t = el('div', {}, head);
    el('span', {class: 'tag', text: 'FULL YEAR · 8,760 HOURS'}, t);
    el('h2', {text: 'Spare solar, every hour of the year'}, t);
    if (b) el('p', {class: 'spare-stage-building', text: b.name}, t);
    const x = el('button', {type: 'button', class: 'spare-close', id: 'spare-close', 'aria-label': 'Close the spare solar chart', text: '×'}, head);
    x.addEventListener('click', () => setOpen(false));
  }

  function drawStage() {
    const s = stage(), b = st.b, mine = ++stageToken;
    s.replaceChildren();
    s.dataset.building = b ? b.id : '';
    stageHead(s, b);
    if (!b || !b.hourly) {
      el('p', {class: 'hypo-note', id: 'spare-not-run', text: (b && b.hourly_missing) || 'Not run yet: no hourly results for this building.'}, s);
      return;
    }
    load(`data/${b.hourly}`).then(D => { if (mine === stageToken) drawStageChart(s, b, D); })
      .catch(() => { if (mine === stageToken) el('p', {class: 'hypo-note', id: 'spare-not-run', text: 'Not run yet: the hourly results could not be loaded.'}, s); });
  }

  function drawStageChart(s, b, D) {
    const scen = D.scenarios.includes(st.scen[b.id]) ? st.scen[b.id] : (D.scenarios.includes('base') ? 'base' : D.scenarios[0]);
    st.scen[b.id] = scen;
    el('p', {class: 'hourly-badge', text: `${D.case_label} · ${D.label}`}, s);
    const sc = el('div', {class: 'control hourly-control', id: 'spare-scenario'}, s);
    el('span', {text: 'DEMAND SCENARIO'}, sc);
    seg(sc, 'Demand scenario for the full-year chart', ['low', 'base', 'high'].map(k => ({key: k, label: SCEN_LABEL[k], locked: !D.scenarios.includes(k), note: NOT_RUN_SCEN})),
      scen, k => { st.scen[b.id] = k; drawStage(); });
    const T = D.totals[scen];
    const tot = el('div', {class: 'facts hourly-totals', id: 'spare-totals'}, s);
    const f1 = el('div', {}, tot); el('span', {text: 'Spare solar a year'}, f1); el('strong', {text: `${fmt(T.spare_kwh)} kWh`}, f1);
    const f2 = el('div', {}, tot); el('span', {text: 'Share of the solar that is spare'}, f2); el('strong', {text: `${fmt(T.share_of_solar * 100, 1)}%`}, f2);
    const f3 = el('div', {}, tot); el('span', {text: 'Solar produced a year'}, f3); el('strong', {text: `${fmt(D.production_kwh_year)} kWh`}, f3);
    const heatHost = el('div', {class: 'spare-heatmap', id: 'spare-heatmap'}, s);
    const readout = el('p', {class: 'profile-note hourly-readout', text: 'Point at the chart to read one hour.'}, s);
    heatmap(heatHost, readout, D, scen);
    heatLegend(el('div', {class: 'profile-legend hourly-heat-legend'}, s), D.colour_kwh);
    el('p', {class: 'smallprint', text: `Spare = solar minus the host's own use, where above 0, each hour (${SCEN_LABEL[scen].toLowerCase()} demand). ` +
      `${LAYOUT_LABEL[D.layout] || D.layout} layout, ${(SCHEDULE_LABEL[D.schedule] || D.schedule).toLowerCase()} schedule, ${D.calendar_year} calendar, Barcelona clock time. ` +
      `${D.case_label}: ${D.label}; not measured flows.`}, s);
  }

  // the Sharing tab block: layout tabs and the green button
  function box() {
    let bx = $('hourly-charts');
    if (!bx) bx = el('section', {id: 'hourly-charts', class: 'hourly-charts', 'aria-label': 'Spare solar every hour of the year'});
    const full = $('sharing-full');
    const anchor = full && !full.hidden ? $('sharing-profile') : document.querySelector('#view-sharing .topic-header');
    if (anchor && bx.previousElementSibling !== anchor) anchor.after(bx);
    return bx;
  }

  function drawBox(b, D) {
    const bx = box();
    bx.replaceChildren();
    bx.hidden = false;
    bx.dataset.building = b.id;
    const head = el('div', {class: 'profile-heading'}, bx);
    const t = el('div', {}, head);
    el('span', {class: 'tag', text: 'FULL YEAR · 8,760 HOURS'}, t);
    if (!D) {
      el('p', {class: 'hypo-note', id: 'hourly-not-run', text: b.hourly_missing || 'Not run yet: no hourly results for this building.'}, bx);
    } else {
      el('p', {class: 'hourly-badge', id: 'hourly-label', text: `${D.case_label} · ${D.label}`}, bx);
      const lay = el('div', {class: 'control hourly-control', id: 'hourly-layouts'}, bx);
      el('span', {text: 'LAYOUT'}, lay);
      const layouts = (D.layout === 'as_installed' ? ['as_installed', ...D.layout_order] : D.layout_order)
        .map(k => ({key: k, label: LAYOUT_LABEL[k] || k, locked: !D.layouts_charted.includes(k)}));
      seg(lay, 'Layout for the hourly charts', layouts, D.layout, () => {}, 'Not charted yet: only one layout is shown for now');
      el('small', {class: 'range-note', text: 'Other layouts not charted yet.'}, lay);
    }
    const btn = el('button', {type: 'button', id: 'spare-toggle', class: 'spare-toggle', 'aria-controls': 'spare-stage', 'aria-expanded': String(st.open),
      text: st.open ? 'Close: spare solar, every hour of the year' : 'Spare solar, every hour of the year'}, bx);
    btn.addEventListener('click', () => setOpen(!st.open));
  }

  function render(b, opts = {}) {
    const mine = ++token;
    st.b = b; st.opts = opts;
    if (st.open) drawStage();          // the large chart follows the selected building
    const bx = $('hourly-charts');
    if (!b || !b.showcase) { if (bx) bx.hidden = true; renderDay(b || {id: ''}, opts, null); return; }
    if (!b.hourly) { drawBox(b, null); renderDay(b, opts, null); return; }
    load(`data/${b.hourly}`).then(D => { if (mine === token) { drawBox(b, D); renderDay(b, opts, D); } })
      .catch(() => { if (mine === token) { drawBox(b, null); renderDay(b, opts, null); } });
  }

  window.HourlyCharts = {render, localGrid, close: () => setOpen(false)};
})();
