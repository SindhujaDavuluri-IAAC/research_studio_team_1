// Sharing tab: hourly production vs consumption and the 8,760-hour spare solar of every worked example (6 Dec 2026).
// One set of chart functions for every building: HourlyCharts.render(building) with the building's entry from
// data/buildings.json. The data (data/hourly/<id>.json, step 09 export_hourly.py) is loaded only when the Sharing
// tab is drawn. Same look as the CEP9 day chart (owner.js renderSharingProfile) and the research page heatmap
// (app.js surplus). Only the main layout is charted for now; the other 3 layouts are shown locked.
(function () {
  const NS = 'http://www.w3.org/2000/svg';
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
  const DAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
  // research page heatmap colours (styles.css --seq-0, --seq-2 ... --seq-5)
  const STEPS = ['#f1eee6', '#a3b89e', '#6d8b74', '#3f6656', '#1f3a33'];
  const cache = {};
  const state = {};          // per building: {day, demand, scenario}
  let token = 0;

  function load(path) {
    if (!cache[path]) cache[path] = fetch(path).then(r => { if (!r.ok) throw new Error(path); return r.json(); });
    return cache[path];
  }

  function box() {
    let b = document.getElementById('hourly-charts');
    if (!b) b = el('section', {id: 'hourly-charts', class: 'hourly-charts', 'aria-label': 'Hourly production and spare solar'});
    // inside the sharing results when they are shown, otherwise under the tab heading
    const full = document.getElementById('sharing-full');
    const anchor = full && !full.hidden ? document.getElementById('sharing-profile') : document.querySelector('#view-sharing .topic-header');
    if (anchor && b.previousElementSibling !== anchor) anchor.after(b);
    return b;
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

  // ---------- production vs consumption, one representative day ----------
  function dayChart(host, day, D, pick) {
    const W = 520, H = 210, L = 42, R = 12, T = 12, B = 30, plotW = W - L - R, plotH = H - T - B;
    const solar = day.production_kwh;
    const lines = D.scenarios.includes('high') ? [
      {key: 'high', label: 'Host use, high demand', color: '#183f35', dash: '6 4'},
      {key: 'low', label: 'Host use, low demand', color: '#438766', dash: '2 3'},
    ] : [{key: 'base', label: 'Host use (base, the only scenario run)', color: '#183f35', dash: '6 4'}];
    const peak = Math.max(1, ...solar, ...lines.flatMap(l => day.demand_kwh[l.key]));
    const step = Math.max(1, Math.ceil(peak / 4 / 10) * 10), yMax = step * 4;
    const x = i => L + (i / 23) * plotW, y = v => T + plotH - (Math.min(v, yMax) / yMax) * plotH;
    const svg = svgEl('svg', {viewBox: `0 0 ${W} ${H}`, role: 'img',
      'aria-label': `${day.label}, ${day.day}: solar production and host electricity use each hour, spare solar shaded (${pick} demand).`});
    for (let i = 0; i <= 4; i++) {
      const v = step * i;
      svgEl('line', {x1: L, x2: W - R, y1: y(v), y2: y(v), class: 'profile-gridline'}, svg);
      svgEl('text', {x: L - 7, y: y(v) + 3, 'text-anchor': 'end', class: 'profile-axis-label'}, svg).textContent = fmt(v);
    }
    [0, 6, 12, 18, 23].forEach(h => { svgEl('text', {x: x(h), y: H - 8, 'text-anchor': 'middle', class: 'profile-axis-label'}, svg).textContent = String(h).padStart(2, '0'); });
    const pts = vals => vals.map((v, i) => `${x(i)},${y(v)}`).join(' ');
    svgEl('polygon', {points: `${L},${y(0)} ${pts(solar)} ${x(23)},${y(0)}`, class: 'profile-solar-area'}, svg);
    // spare solar: between the solar line and the chosen demand, where solar is above it
    const dem = day.demand_kwh[pick];
    const low = solar.map((s, i) => Math.min(s, dem[i]));
    const back = low.map((_, i) => `${x(23 - i)},${y(low[23 - i])}`).join(' ');
    svgEl('polygon', {points: `${pts(solar)} ${back}`, class: 'hourly-spare-area'}, svg);
    const series = [{label: 'Solar production', color: '#d5a532', vals: solar, width: 3}, ...lines.map(l => ({...l, vals: day.demand_kwh[l.key], width: l.key === pick ? 2.5 : 1.5}))];
    for (const s of series) {
      svgEl('polyline', {points: pts(s.vals), fill: 'none', stroke: s.color, 'stroke-width': s.width, 'stroke-linecap': 'round', 'stroke-linejoin': 'round', ...(s.dash ? {'stroke-dasharray': s.dash} : {})}, svg);
      s.vals.forEach((v, i) => {
        const dot = svgEl('circle', {cx: x(i), cy: y(v), r: 2, fill: s.color}, svg);
        svgEl('title', {}, dot).textContent = `${String(i).padStart(2, '0')}:00 · ${s.label}: ${fmt(v, 1)} kWh`;
      });
    }
    host.replaceChildren(svg);
    return series;
  }

  // ---------- spare solar, 365 days x 24 Barcelona clock hours ----------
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
    const W = 520, m = {l: 40, r: 6, t: 6, b: 24}, ch = 6, cw = (W - m.l - m.r) / 365, H = m.t + 24 * ch + m.b;
    const svg = svgEl('svg', {viewBox: `0 0 ${W} ${H}`, role: 'img',
      'aria-label': `Spare solar every hour of ${D.calendar_year}, ${SCEN_LABEL[scen].toLowerCase()} demand: day of the year across, hour of the day down.`});
    const g = svgEl('g', {}, svg);
    grid.forEach((day, d) => day.forEach((v, h) => {
      svgEl('rect', {x: m.l + d * cw, y: m.t + h * ch, width: cw + 0.3, height: ch + 0.3, fill: colorOf(v)}, g);
    }));
    for (let h = 0; h < 24; h += 6) svgEl('text', {x: m.l - 6, y: m.t + (h + 0.5) * ch + 3, 'text-anchor': 'end', class: 'profile-axis-label'}, svg).textContent = String(h).padStart(2, '0') + ':00';
    for (let mo = 0; mo < 12; mo++) {
      const d = Math.round((Date.UTC(D.calendar_year, mo, 1) - Date.UTC(D.calendar_year, 0, 1)) / 864e5);
      svgEl('text', {x: m.l + d * cw + 2, y: H - 8, class: 'profile-axis-label'}, svg).textContent = MONTHS[mo];
    }
    const hit = svgEl('rect', {x: m.l, y: m.t, width: 365 * cw, height: 24 * ch, fill: 'transparent'}, svg);
    const hh = h => String(h).padStart(2, '0') + ':00';
    const show = evt => {
      const r = svg.getBoundingClientRect();
      const d = Math.max(0, Math.min(364, Math.floor((((evt.clientX - r.left) / r.width) * W - m.l) / cw)));
      const h = Math.max(0, Math.min(23, Math.floor((((evt.clientY - r.top) / r.height) * H - m.t) / ch)));
      const t = new Date(Date.UTC(D.calendar_year, 0, 1 + d));
      readout.textContent = `${DAYS[t.getUTCDay()]} ${t.getUTCDate()} ${MONTHS[t.getUTCMonth()]}, ${hh(h)}-${hh((h + 1) % 24)}: ${fmt(grid[d][h], 1)} kWh spare`;
    };
    hit.addEventListener('pointermove', show);
    hit.addEventListener('pointerleave', () => { readout.textContent = 'Point at the chart to read one hour.'; });
    host.replaceChildren(svg);
    return grid;
  }

  function heatLegend(host, cuts) {
    host.replaceChildren();
    const names = ['0', `under ${cuts[1]}`, ...cuts.slice(1, -1).map((c, i) => `${c}-${cuts[i + 2]}`), `${cuts[cuts.length - 1]}+ kWh`];
    STEPS.forEach((c, i) => { const s = el('span', {}, host); el('i', {class: 'swatch'}, s).style.background = c; s.append(document.createTextNode(names[i])); });
    el('span', {class: 'hourly-legend-note', text: 'kWh of spare solar in one hour'}, host);
  }

  function draw(b, D) {
    const root = box();
    const st = state[b.id] || (state[b.id] = {day: Object.keys(D.days)[0], demand: D.scenarios.includes('high') ? 'high' : 'base',
      scenario: D.scenarios.includes('base') ? 'base' : D.scenarios[0]});
    root.replaceChildren();
    root.hidden = false;
    root.dataset.building = b.id;
    const head = el('div', {class: 'profile-heading'}, root);
    const t = el('div', {}, head);
    el('span', {class: 'tag', text: 'HOURLY PRODUCTION AND USE'}, t);
    el('h3', {id: 'hourly-title', text: 'Production vs consumption'}, t);
    el('span', {class: 'profile-unit', text: 'kWh each hour'}, head);
    el('p', {class: 'hourly-badge', id: 'hourly-label', text: `${D.case_label} · ${D.label}`}, root);
    // layout tabs: only the main layout is charted for now (6 Dec 2026)
    const lay = el('div', {class: 'control hourly-control', id: 'hourly-layouts'}, root);
    el('span', {text: 'LAYOUT'}, lay);
    const layouts = (D.layout === 'as_installed' ? ['as_installed', ...D.layout_order] : D.layout_order)
      .map(k => ({key: k, label: LAYOUT_LABEL[k] || k, locked: !D.layouts_charted.includes(k)}));
    seg(lay, 'Layout for the hourly charts', layouts, D.layout, () => {}, 'Not charted yet: only one layout is shown for now');
    el('small', {class: 'range-note', text: 'Other layouts not charted yet.'}, lay);
    el('p', {class: 'profile-note', text: `${SCHEDULE_LABEL[D.schedule] || D.schedule} schedule, ${D.calendar_year} calendar. Times are Barcelona clock time (stored as UTC hours).`}, root);

    // ---- day chart ----
    const days = el('div', {class: 'profile-day-options hourly-wrap', role: 'group', 'aria-label': 'Choose a representative day', id: 'hourly-day-options'}, root);
    for (const [k, d] of Object.entries(D.days)) {
      const btn = el('button', {type: 'button', 'aria-pressed': String(k === st.day), text: d.label}, days);
      btn.addEventListener('click', () => { st.day = k; draw(b, D); });
    }
    const dem = el('div', {class: 'control hourly-control', id: 'hourly-demand'}, root);
    el('span', {text: 'SPARE SOLAR SHADED FOR'}, dem);
    seg(dem, 'Host demand', D.scenarios.includes('high')
      ? [{key: 'high', label: 'High host demand'}, {key: 'low', label: 'Low host demand'}]
      : [{key: 'base', label: 'Base host demand'}, {key: 'high', label: 'High', locked: true}, {key: 'low', label: 'Low', locked: true}],
      st.demand, k => { st.demand = k; draw(b, D); }, 'Not run yet: only the base demand scenario exists for this case');
    const day = D.days[st.day];
    el('p', {class: 'profile-note', text: `${day.day}.`}, root);
    const dayHost = el('div', {class: 'profile-chart', id: 'hourly-day-chart'}, root);
    const series = dayChart(dayHost, day, D, st.demand);
    const lg = el('div', {class: 'profile-legend', id: 'hourly-day-legend'}, root);
    for (const s of series) { const e = el('span', {}, lg), i = el('i', {}, e); i.style.setProperty('--series-color', s.color); i.classList.toggle('dashed', !!s.dash); el('span', {text: s.label}, e); }
    const sp = el('span', {}, lg); el('i', {class: 'swatch spare'}, sp); el('span', {text: 'Spare solar'}, sp);

    // ---- full year ----
    const yh = el('div', {class: 'profile-heading hourly-year-head'}, root);
    const yt = el('div', {}, yh);
    el('span', {class: 'tag', text: 'FULL YEAR · 8,760 HOURS'}, yt);
    el('h3', {text: 'Spare solar, every hour of the year'}, yt);
    const sc = el('div', {class: 'control hourly-control', id: 'hourly-scenario'}, root);
    el('span', {text: 'DEMAND SCENARIO'}, sc);
    seg(sc, 'Demand scenario for the full-year chart', ['low', 'base', 'high'].map(k => ({key: k, label: SCEN_LABEL[k], locked: !D.scenarios.includes(k),
      note: 'Not run yet: only the base demand scenario exists for this case'})), st.scenario, k => { st.scenario = k; draw(b, D); });
    const heatHost = el('div', {class: 'profile-chart hourly-heatmap', id: 'hourly-heatmap'}, root);
    const readout = el('p', {class: 'profile-note hourly-readout', text: 'Point at the chart to read one hour.'}, root);
    heatmap(heatHost, readout, D, st.scenario);
    heatLegend(el('div', {class: 'profile-legend hourly-heat-legend'}, root), D.colour_kwh);
    const T = D.totals[st.scenario];
    const tot = el('div', {class: 'facts hourly-totals', id: 'hourly-totals'}, root);
    const f1 = el('div', {}, tot); el('span', {text: 'Spare solar a year'}, f1); el('strong', {text: `${fmt(T.spare_kwh)} kWh`}, f1);
    const f2 = el('div', {}, tot); el('span', {text: 'Share of the solar that is spare'}, f2); el('strong', {text: `${fmt(T.share_of_solar * 100, 1)}%`}, f2);
    const f3 = el('div', {}, tot); el('span', {text: 'Solar produced a year'}, f3); el('strong', {text: `${fmt(D.production_kwh_year)} kWh`}, f3);
    el('p', {class: 'smallprint', text: `Spare = solar minus the host's own use, where above 0, each hour (${SCEN_LABEL[st.scenario].toLowerCase()} demand). ${D.case_label}: ${D.label}; not measured flows.`}, root);
  }

  function notRun(b, reason) {
    const root = box();
    root.hidden = false;
    root.dataset.building = b.id;
    root.replaceChildren();
    const head = el('div', {class: 'profile-heading'}, root);
    const t = el('div', {}, head);
    el('span', {class: 'tag', text: 'HOURLY PRODUCTION AND USE'}, t);
    el('h3', {text: 'Production vs consumption'}, t);
    el('p', {class: 'hypo-note', id: 'hourly-not-run', text: reason || 'Not run yet.'}, root);
  }

  function render(b) {
    const mine = ++token;
    const existing = document.getElementById('hourly-charts');
    if (!b || !b.showcase) { if (existing) existing.hidden = true; return; }
    if (!b.hourly) { notRun(b, b.hourly_missing || 'Not run yet: no hourly results for this building.'); return; }
    load(`data/${b.hourly}`).then(D => { if (mine === token) draw(b, D); })
      .catch(() => { if (mine === token) notRun(b, 'Not run yet: the hourly results could not be loaded.'); });
  }

  window.HourlyCharts = {render, localGrid};
})();
