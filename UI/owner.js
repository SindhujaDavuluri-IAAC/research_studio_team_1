/* Owner view (2 Dec 2026). Journey, tabs, search and map behaviour follow Sindhuja Davuluri's web2 interface
   (rooftops_repowered_v2, ui/web2/app.js); the content is the Breno pipeline's: data/buildings.json lists the
   studied buildings, data/<id>_owner.json holds each roof study in lon/lat (step09 export_owner_data.py), and
   data/site_data.json (CEP9) or data/<id>_case.json (A160, one block per demand scenario) holds the sharing and
   investment (step09 update_roi.py), with the case's own wording in "text". Read-only: nothing is computed here. */
(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const centre = [2.1734, 41.3925];
  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const fmt = (x, d = 0) => (x == null || Number.isNaN(x)) ? '—' : Number(x).toLocaleString('en-GB', {maximumFractionDigits: d, minimumFractionDigits: d});
  const pct = x => x == null ? '—' : `${Math.round(x * 100)}%`;
  const eur = x => x == null ? '—' : `${x < 0 ? '−' : ''}€${fmt(Math.abs(x))}`;
  const el = (tag, attrs = {}, parent) => {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (k === 'text') e.textContent = v; else if (k === 'class') e.className = v; else e.setAttribute(k, v);
    }
    if (parent) parent.append(e);
    return e;
  };

  let map = null, sceneView = null, bcnBuildings = null, ownerGraphics = null, sharingGraphics = null, buildingMarkers = null;
  let mapReady = false, buildings = [], current = null, siteData = null, neighbourGeoJSON = null;
  const cache = {};
  const state = {option: 'neat', wp: 540, conn: 'legal', showReal: true, scenario: null};
  const SCEN = {low: 'Low', base: 'Base', high: 'High'};
  // the case data for the chosen demand scenario (a case without scenarios is used as it is)
  const view = () => siteData && siteData.scenarios ? {...siteData, ...siteData.scenarios[state.scenario]} : siteData;
  const text = () => (siteData && siteData.text) || {};
  // fill {members}, {kwp}, ... in a sentence from the case's text block
  const fill = (s, vars) => (s || '').replace(/\{(\w+)\}/g, (m, k) => vars[k] != null ? vars[k] : m);
  function textVars() {
    const V = view();
    if (!V) return {};
    const A = V.agreed || {}, g = A.guest_price_share_of_grid;
    return {members: A.per_building ? Object.keys(A.per_building).length : '—',
      kwp: V.facts && V.facts.kwp ? fmt(V.facts.kwp.v, 2) : '—',
      shared_used_share: V.facts && V.facts.shared_used_share ? pct(V.facts.shared_used_share.v) : '—',
      scenario: state.scenario || '', guest_terms: g == null ? '' : g === 0 ? 'The energy is given for free.'
        : `Guests pay ${pct(g)} of the grid price for the solar they use.`};
  }
  function setHypo(id) {
    const label = siteData ? fill(text().kwp_label, textVars()) : '';
    $(id).hidden = !label;
    $(id).textContent = label;
  }
  function setScenario(k) {
    if (!siteData || !siteData.scenarios || !siteData.scenarios[k]) return;
    state.scenario = k;
    document.querySelectorAll('[data-scen-seg] button').forEach(x => x.setAttribute('aria-pressed', String(x.dataset.scen === k)));
    renderSharing(); renderInvestment();
  }
  function scenarioSwitch() {
    const has = !!(siteData && siteData.scenarios);
    for (const id of ['scen-box-s', 'scen-box-i']) $(id).hidden = !has;
    document.querySelectorAll('[data-scen-seg]').forEach(seg => {
      seg.replaceChildren();
      if (!has) return;
      for (const k of siteData.scenario_order || Object.keys(siteData.scenarios)) {
        const b = el('button', {type: 'button', 'data-scen': k, 'aria-pressed': String(k === state.scenario),
          text: (SCEN[k] || k) + (k === siteData.default_scenario ? ' (default)' : '')}, seg);
        b.addEventListener('click', () => setScenario(k));
      }
    });
    for (const id of ['scen-box-s', 'scen-box-i']) {
      const box = $(id).querySelector('.control') || $(id);
      const s = box.querySelector('.scen-note') || el('small', {class: 'scen-note'}, box);
      s.textContent = has ? (text().scenario_note || '') : '';
    }
  }

  // ---------- tabs (keyboard as in web2) ----------
  const tabs = [...document.querySelectorAll('[data-view]')];
  function showView(name, focus = false) {
    tabs.forEach(tab => {
      const active = tab.dataset.view === name;
      tab.setAttribute('aria-selected', String(active));
      tab.tabIndex = active ? 0 : -1;
      $(`view-${tab.dataset.view}`).hidden = !active;
      if (active && focus) tab.focus();
    });
    syncMapView(name);
  }
  tabs.forEach((tab, index) => {
    tab.addEventListener('click', () => showView(tab.dataset.view));
    tab.addEventListener('keydown', event => {
      if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
      event.preventDefault();
      const i = event.key === 'Home' ? 0 : event.key === 'End' ? tabs.length - 1 :
        (index + (event.key === 'ArrowRight' ? 1 : -1) + tabs.length) % tabs.length;
      showView(tabs[i].dataset.view, true);
    });
  });

  // ---------- building list and search ----------
  const norm = s => s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
  function renderList() {
    const list = $('building-list');
    list.replaceChildren();
    for (const b of buildings) {
      const btn = el('button', {type: 'button', class: 'building-option', 'data-id': b.id}, list);
      el('span', {class: 'building-icon', text: b.kind.toLowerCase().includes('school') ? '▤' : '⌂', 'aria-hidden': 'true'}, btn);
      const t = el('span', {}, btn);
      el('strong', {text: b.name}, t);
      el('small', {text: `${b.address} · ${b.kind}`}, t);
      el('span', {class: 'option-icon', text: '↗', 'aria-hidden': 'true'}, btn);
      btn.addEventListener('click', () => select(b.id));
    }
  }
  $('building-search').addEventListener('input', event => {
    const q = norm(event.target.value.trim());
    let shown = 0;
    document.querySelectorAll('#building-list .building-option').forEach(btn => {
      const b = buildings.find(x => x.id === btn.dataset.id);
      const hit = !q || norm(`${b.name} ${b.address} ${b.kind} ${b.id}`).includes(q);
      btn.hidden = !hit;
      shown += hit;
    });
    $('no-results').hidden = shown > 0;
  });

  // ---------- selecting a building ----------
  async function loadJSON(path) {
    if (!cache[path]) cache[path] = fetch(path).then(r => { if (!r.ok) throw new Error(path); return r.json(); });
    return cache[path];
  }
  async function select(id) {
    const b = buildings.find(x => x.id === id);
    if (!b) return;
    current = {b, owner: null};
    $('welcome').hidden = true;
    $('study').hidden = false;
    $('case-name').firstChild.textContent = b.name;
    $('case-address').textContent = b.address;
    $('case-kind').textContent = b.kind.toUpperCase();
    $('map-caption').textContent = `${b.name.toUpperCase()} · ${b.address.split(',').slice(-1)[0].trim().toUpperCase()}`;
    showView('roof');
    $('change-building').focus({preventScroll: true});
    $('roof-pending').hidden = !!b.map;
    $('roof-ready').hidden = !b.map;
    siteData = null;
    neighbourGeoJSON = null;
    if (!b.map) {
      clearMap();
      $('map-legend').hidden = true;
      $('candidate-scale').textContent = b.scale || 'Building scale is awaiting review.';
      $('candidate-priority').textContent = b.priority || 'Screening status awaiting review.';
      $('candidate-location').textContent = Number.isFinite(b.lat) && Number.isFinite(b.lon)
        ? `Map position is an approximate ${b.coordinate_provider === 'ICGC' ? 'ICGC' : 'OpenStreetMap'} address match, not a verified parcel.`
        : 'An address-level map location has not been verified yet.';
      if (!Number.isFinite(b.lat) || !Number.isFinite(b.lon)) $('map-caption').textContent = `${b.name.toUpperCase()} · LOCATION TO CONFIRM`;
      $('candidate-source').hidden = !b.source_url;
      if (b.source_url) $('candidate-source').href = b.source_url;
      renderSharing(); renderInvestment(); flyTo(b);
      return;
    }
    try {
      const owner = await loadJSON(`data/${b.map}`);
      const details = b.full ? await loadJSON(`data/${b.full}`) : null;
      const neighbours = b.id === 'a160' ? await loadJSON('data/a160_neighbours.geojson').catch(() => null) : null;
      if (!current || current.b.id !== b.id) return;
      current.owner = owner;
      siteData = details;
      neighbourGeoJSON = neighbours;
      state.scenario = details && details.scenarios ? (details.default_scenario || Object.keys(details.scenarios)[0]) : null;
      state.conn = 'legal';
      $('seg-conn').replaceChildren();     // each case lists its own routes
    } catch (e) {
      if (!current || current.b.id !== b.id) return;
      $('kwp-foot').textContent = 'The rooftop study could not be loaded';
      return;
    }
    scenarioSwitch();
    renderRoof();
    renderSharing();
    renderInvestment();
    flyTo(b);
    drawMap();
  }
  $('change-building').addEventListener('click', () => {
    current = null;
    $('welcome').hidden = false;
    $('study').hidden = true;
    $('map-caption').textContent = 'EXPLORE THE CITY';
    $('map-legend').hidden = true;
    clearMap();
    if (sceneView) sceneView.goTo({center: centre, zoom: 13.3, tilt: 50, heading: 350}, {duration: reducedMotion ? 0 : 1600}).catch(() => {});
    $('building-search').focus({preventScroll: true});
  });

  // ---------- roof tab ----------
  function segment(groupId, key, onPick) {
    const group = $(groupId);
    group.querySelectorAll('button').forEach(btn => btn.addEventListener('click', () => {
      group.querySelectorAll('button').forEach(x => x.setAttribute('aria-pressed', String(x === btn)));
      onPick(btn.dataset[key]);
    }));
  }
  segment('seg-option', 'option', v => { state.option = v; renderRoof(); drawMap(); });
  segment('seg-wp', 'wp', v => { state.wp = Number(v); renderRoof(); drawMap(); });
  $('show-real').addEventListener('change', e => { state.showReal = e.target.checked; drawMap(); });

  function layout() {
    const L = current && current.owner && current.owner.layouts;
    return L ? L[`${state.wp}_${state.option}`] : null;
  }
  function renderRoof() {
    const v = layout();
    const o = current.owner;
    if (!v) { $('kwp-foot').textContent = 'This layout has not been run for this building'; return; }
    $('metric-label').textContent = `PEAK POWER · ${v.name.toUpperCase()} · ${v.panel_wp} W`;
    $('kwp').textContent = fmt(v.kwp, 1);
    $('kwp-foot').textContent = `${fmt(v.panels)} panels in ${v.blocks} ${v.blocks === 1 ? 'block' : 'blocks'} · modelled, step 03`;
    $('f-kwh').textContent = `${fmt(v.yearly_kwh)} kWh`;
    $('f-kwhkwp').textContent = `${fmt(v.kwh_per_kwp)} kWh/kWp`;
    $('f-blocks').textContent = String(v.blocks);
    const months = $('months');
    months.replaceChildren();
    const max = Math.max(...Object.values(o.layouts).flatMap(x => x.monthly_kwh || [0]));
    (v.monthly_kwh || []).forEach((m, i) => {
      const bar = el('i', {title: `${['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][i]}: ${fmt(m)} kWh`}, months);
      bar.style.height = `${Math.max(2, (m / max) * 100)}%`;
    });
    $('roof-rule').textContent = `${v.name}: ${v.rule}.`;
    setHypo('roof-hypo');
    $('roof-note').textContent = `${o.note || ''} Usable roof ${fmt(o.usable_m2)} m², read from ICGC LiDAR.`.trim();
    const real = o.real;
    $('real-box').hidden = !real;
    $('legend-real').hidden = !real;
    if (real) {
      const tb = $('real-table');
      tb.replaceChildren();
      for (const [label, p, k, e] of [
        [`Our layout (${v.name.toLowerCase()}, ${v.panel_wp} W)`, v.panels, v.kwp, v.yearly_kwh],
        [`Real plant (${real.source})`, real.panels, real.kwp, real.yearly_kwh]]) {
        const tr = el('tr', {}, tb);
        el('td', {}, tr).append(el('strong', {text: label}));
        el('td', {text: fmt(p)}, tr); el('td', {text: fmt(k, 1)}, tr); el('td', {text: fmt(e)}, tr);
      }
    }
  }

  // ---------- sharing tab ----------
  function renderSharing() {
    const V = view();
    const full = !!(current.b.full && V && V.agreed);
    $('sharing-full').hidden = !full;
    $('sharing-pending').hidden = full;
    if (!full) { renderCandidates(); return; }
    const F = V.facts, A = V.agreed, T = text(), vars = textVars();
    $('sharing-copy').textContent = fill(T.sharing_copy, vars);
    setHypo('s-hypo');
    $('s-used').textContent = Math.round(A.used_share * 100);
    $('s-foot').textContent = `of ${fmt(A.generated_kwh)} kWh a year, under the ${T.shares_label || 'fixed shares'} · ${fmt(A.to_grid_kwh)} kWh still go to the grid`;
    $('s-host').textContent = pct(F.host_self_share.v);
    $('s-spare').textContent = `${fmt(F.surplus_kwh.v)} kWh`;
    $('s-weekend').textContent = `${fmt(F.surplus_weekend_kwh.v)} kWh`;
    $('s-case').textContent = T.case_heading || `THE ${current.b.name.toUpperCase()} COMMUNITY`;
    $('s-members-note').textContent = fill(T.members_note, vars);
    const list = $('member-list');
    list.replaceChildren();
    const icons = {school: '▤', office: '▥', hotel: '▥', home: '⌂', shop: '▧'};
    const sharePct = s => s > 0 && s < 0.01 ? `${(s * 100).toFixed(1)}%` : pct(s);   // 0.4%, not 0%
    const maxShare = Math.max(...Object.values(A.per_building).map(m => m.share));
    const rows = Object.entries(A.per_building).sort((a, b) => (b[0] === 'host') - (a[0] === 'host') || b[1].share - a[1].share);
    const hostUsed = A.per_building.host ? A.per_building.host.used_kwh : 0;
    const guestUsed = rows.filter(([id]) => id !== 'host').reduce((sum, [, m]) => sum + (m.used_kwh || 0), 0);
    const solarTotal = A.generated_kwh || (hostUsed + guestUsed + (A.to_grid_kwh || 0));
    const flow = $('sharing-flow');
    flow.replaceChildren();
    el('div', {class: 'sharing-flow-title', text: 'WHERE THE SOLAR GOES'}, flow);
    const track = el('div', {class: 'sharing-flow-track', role: 'presentation'}, flow);
    for (const [label, value, cls] of [['Used here', hostUsed, 'host'], ['Used nearby', guestUsed, 'guests'], ['Sent to grid', A.to_grid_kwh || 0, 'grid']]) {
      const segment = el('div', {class: `sharing-flow-segment ${cls}`, title: `${label}: ${fmt(value)} kWh/year`}, track);
      segment.style.width = `${solarTotal > 0 ? Math.max(0, value / solarTotal * 100) : 0}%`;
    }
    const flowLegend = el('div', {class: 'sharing-flow-legend'}, flow);
    for (const [label, value, cls] of [['Used here', hostUsed, 'host'], ['Used nearby', guestUsed, 'guests'], ['Grid export', A.to_grid_kwh || 0, 'grid']]) {
      const item = el('span', {}, flowLegend);
      el('i', {class: cls}, item);
      el('span', {text: `${label} · ${fmt(value)} kWh`}, item);
    }
    for (const [id, m] of rows) {
      const info = V.buildings.find(x => x.id === id) || {label: id};
      const row = el('div', {class: 'neighbour-row'}, list);
      el('span', {class: 'neighbour-icon', text: icons[info.kind] || '▧', 'aria-hidden': 'true'}, row);
      const c = el('div', {}, row);
      el('strong', {text: info.label}, c);
      const dist = id === 'host' ? 'host' : (info.distance_label || 'location private');
      el('small', {text: `${sharePct(m.share)} share · ${fmt(m.used_kwh)} kWh used a year · ${dist}`}, c);
      const bar = el('div', {class: 'share-bar'}, c);
      el('i', {}, bar).style.width = `${(m.share / maxShare) * 100}%`;   // relative to the largest share
      const r = el('div', {class: 'n-right'}, row);
      el('strong', {text: eur(m.saving_with_taxes_eur)}, r);
      el('small', {text: m.dwellings ? `a year · ${eur(m.per_dwelling_saving_with_taxes_eur)} per home` : 'a year'}, r);
    }
    $('s-small').textContent = fill(T.small_print, vars);
  }

  // candidate neighbours of a building whose sharing study is not run yet (A160), as in web2's case-study list,
  // each with whether our demand model covers it (step05 baseline_profiles.demand_model_fit)
  const FIT = {ready: ['Hourly profile available', '#2f7a52'], check: ['Profile mapping needs review', '#b07d1f'],
    not_covered: ['Profile unavailable', '#b0442f']};
  function renderCandidates() {
    const o = current.owner, n = (o && o.neighbours) || [];
    $('cand-box').hidden = $('cand-model').hidden = $('cand-small').hidden = !n.length;
    if (!n.length) return;
    $('cand-case').textContent = `THE ${current.b.name.toUpperCase()} CASE STUDY`;
    $('cand-note').textContent = n.length + " nearby buildings are included in this research scenario. They are potential users, not confirmed participants.";
    const icons = {Education: '▤', Residential: '⌂', Hospitality: '▥', Office: '▥'};
    const list = $('cand-list');
    list.replaceChildren();
    for (const x of n) {
      const row = el('div', {class: 'neighbour-row'}, list);
      el('span', {class: 'neighbour-icon', text: icons[x.building_use] || '▧', 'aria-hidden': 'true'}, row);
      const c = el('div', {}, row);
      el('strong', {text: x.name.replace(/\s*\(.*\)$/, '')}, c);
      el('small', {text: `${x.building_use} · ${x.address}`}, c);
      if (x.scale || x.priority) el('small', {class: 'candidate-meta', text: [x.scale, x.priority].filter(Boolean).join(' · ')}, c);
      const r = el('div', {class: 'n-right'}, row);
      el('strong', {text: `${fmt(x.distance_m)} m`}, r);
      const tag = el('small', {text: FIT[x.fit.status][0]}, r);
      tag.style.color = FIT[x.fit.status][1];
    }
    const box = $('cand-fit');
    box.replaceChildren();
    const all = (o.host_fit ? [{name: `${current.b.name} (host)`, fit: o.host_fit}] : []).concat(n);
    for (const x of all) {
      const p = el('p', {}, box);
      el('strong', {text: `${x.name.replace(/\s*\(.*\)$/, '')}${x === all[0] && o.host_fit ? ' (host)' : ''}: ${FIT[x.fit.status][0].replace('Demand model: ', '').replace('Demand model ', '')}. `}, p);
      p.append(document.createTextNode(x.fit.note));
    }
    el('p', {text: 'The demand model is trained on GoiEner smart meters (mostly Basque Country, not Barcelona): it gives each building type its hourly shape; the yearly level still comes from floor area, not a meter.'}, box);
  }

  // ---------- investment tab ----------
  const NAMES = {A: ['Sell the surplus to the grid', 'Own use, exports compensated'], B: ['Share with neighbours', 'Guests pay for what they use'],
    C: ['Add a battery', 'Store the surplus for the evening'], 'B+C': ['Neighbours and a battery', 'Both together'],
    REF: ['CEP9\'s real terms', 'Power given to members for free']};
  const CONN = {legal: 'Legal, €25 fee', legal_fee0: 'Legal, no fee', wired: 'Own cables'};
  function renderInvestment() {
    // Historical ROI files can mix fixed coefficients and flexible wired
    // dispatch. Do not show their recommendation until the energy-flow
    // compatibility has been independently reviewed and explicitly marked.
    const V = view();
    const full = !!(current.b.full && V && V.roi && V.roi_allocation_verified === true);
    $('invest-full').hidden = !full;
    $('invest-pending').hidden = full;
    if (!full) return;
    setHypo('i-hypo');
    const seg = $('seg-conn');
    if (!seg.childElementCount) {
      for (const k of Object.keys(CONN).filter(k => V.roi[k])) {
        const b = el('button', {type: 'button', 'data-conn': k, 'aria-pressed': String(k === state.conn), text: CONN[k]}, seg);
        b.addEventListener('click', () => {
          seg.querySelectorAll('button').forEach(x => x.setAttribute('aria-pressed', String(x === b)));
          state.conn = k; renderInvestment();
        });
      }
    }
    const R = V.roi[state.conn] || V.roi[Object.keys(V.roi)[0]];
    const rec = R.options[R.recommended];
    $('i-rate').textContent = pct(R.costs.discount_rate.value);
    $('i-label').textContent = `RECOMMENDED · ${NAMES[R.recommended][0].toUpperCase()}`;
    $('i-npv').textContent = fmt(rec.npv_eur);
    $('i-foot').textContent = `Net present value · pays back in ${fmt(rec.simple_payback_y, 1)} years · invest ${eur(rec.capex_eur)}`;
    const box = $('options');
    box.replaceChildren();
    const chart = document.querySelector('.investment-chart');
    chart.querySelectorAll('.investment-chart-row').forEach(row => row.remove());
    const optionEntries = Object.entries(R.options);
    const scale = Math.max(1, ...optionEntries.map(([, o]) => Math.abs(o.npv_eur || 0)));
    const optionLabels = {A: 'Sell to grid', B: 'Share with neighbours', C: 'Add a battery', 'B+C': 'Share + battery', REF: 'CEP9 terms'};
    optionEntries.forEach(([k, o], i) => {
      const chartRow = el('div', {class: 'investment-chart-row'}, chart);
      el('span', {text: optionLabels[k] || k}, chartRow);
      const track = el('div', {class: 'npv-track'}, chartRow);
      el('i', {class: 'npv-zero'}, track);
      const bar = el('i', {class: `npv-bar ${o.npv_eur < 0 ? 'negative' : 'positive'}`}, track);
      bar.style.width = `${Math.max(1, Math.abs(o.npv_eur || 0) / scale * 48)}%`;
      bar.style.left = o.npv_eur < 0 ? `${50 - Math.abs(o.npv_eur || 0) / scale * 48}%` : '50%';
      bar.setAttribute('aria-label', `${optionLabels[k] || k}: ${eur(o.npv_eur)}`);
      const row = el('div', {class: k === R.recommended ? 'recommended' : ''}, box);
      el('span', {text: String(i + 1).padStart(2, '0')}, row);
      const c = el('div', {}, row);
      el('strong', {text: NAMES[k] ? NAMES[k][0] : k}, c);
      el('small', {text: NAMES[k] ? NAMES[k][1] : ''}, c);
      const v = el('b', {class: 'value', text: eur(o.npv_eur)}, row);
      el('small', {text: o.simple_payback_y && o.simple_payback_y < 25 ? `payback ${fmt(o.simple_payback_y, 1)} y` : 'no payback in 25 y'}, v);
    });
    $('i-why').textContent = R.recommendation;
    $('i-capex').textContent = `Panels cost ${eur(R.costs.panel_capex_eur_per_kwp.value)} per kWp (${R.costs.panel_capex_eur_per_kwp.status === 'ASSUMPTION' ? 'assumption' : 'sourced'}); ${R.roi_note}`;
    const T = text(), unused = 'a neighbour\'s unused share goes to the grid on its own bill. ';
    const split = R.sharing_allocation_method === 'verified_fixed_coefficients'
      ? `Legal route: neighbours get fixed shares every hour (${R.sharing_shares_source}); ${unused}`
      : R.sharing_allocation_method === 'assumed_fixed_coefficients'
        ? `Legal route: neighbours get fixed shares every hour, the ${T.shares_label || 'assumed shares'}: an ASSUMPTION, not an agreement; ${unused}`
        : 'Own cables: the split between host and neighbours can change every hour. ';
    $('i-small').textContent = `${split}${R.warnings.join(' ')} ${fill(T.invest_note, textVars())}`.trim();
  }

  // ---------- map ----------
  function flyTo(b) {
    if (!sceneView) return;
    if (!Number.isFinite(b.lat) || !Number.isFinite(b.lon)) {
      sceneView.goTo({center:centre, zoom:13.3, tilt:50, heading:350}, {duration:reducedMotion ? 0 : 1000}).catch(() => {});
      return;
    }
    if (!b.map) {
      sceneView.goTo({center:[b.lon, b.lat], zoom:17, tilt:58, heading:342}, {duration:reducedMotion ? 0 : 1500}).catch(() => {});
      return;
    }
    const az = current && current.owner ? current.owner.azimuth_deg : 180;
    const activeTab = document.querySelector('[data-view][aria-selected="true"]')?.dataset.view;
    const detailView = activeTab === 'sharing' || activeTab === 'investment';
    if (detailView && b.id === 'a160' && neighbourGeoJSON && neighbourGeoJSON.features.length) {
      const coords = [[b.lon, b.lat], ...neighbourGeoJSON.features.map(f => f.geometry.coordinates)];
      const centerPoint = coords.reduce((out, point) => [out[0] + point[0] / coords.length, out[1] + point[1] / coords.length], [0, 0]);
      sceneView.goTo({center:centerPoint, zoom:16.5, tilt:54, heading:350}, {duration:reducedMotion ? 0 : 1400}).catch(() => {});
      return;
    }
    sceneView.goTo({center:[b.lon, b.lat], zoom:18.2, tilt:64, heading:((az + 180) % 360 + 360) % 360},
      {duration:reducedMotion ? 0 : 1600}).catch(() => {});
  }
  function syncMapView(name) {
    if (!sceneView || !current) return;
    if (name === 'sharing' || name === 'investment') {
      drawSharingMap();
      flyTo(current.b);
    } else {
      clearSharingMap();
      flyTo(current.b);
    }
  }
  function clearMap() {
    if (!mapReady) return;
    ownerGraphics?.removeAll();
    clearSharingMap();
  }
  function clearSharingMap() {
    if (!mapReady) return;
    sharingGraphics?.removeAll();
    $('legend-sharing').hidden = true;
  }
  function drawSharingMap() {
    if (!mapReady || !current || current.b.id !== 'a160' || !neighbourGeoJSON) {
      $('legend-sharing').hidden = true;
      return;
    }
    sharingGraphics.removeAll();
    const host = [current.b.lon, current.b.lat];
    sharingGraphics.add(new Graphic({geometry: new Point({longitude:host[0], latitude:host[1]}),
      symbol: {type:'simple-marker', style:'circle', color:'#163f35', size:14, outline:{color:'#fff',width:2}},
      attributes:{buildingId:'a160',name:`${current.b.name} · host`}, popupTemplate:{title:'{name}',content:'Host building for the synthetic sharing scenario.'}}));
    for (const feature of neighbourGeoJSON.features) {
      const [lon,lat] = feature.geometry.coordinates;
      const name = feature.properties.name;
      sharingGraphics.add(new Graphic({geometry:new Polyline({paths:[[[host[0],host[1]],[lon,lat]]],spatialReference:{wkid:4326}}),
        symbol:{type:'simple-line',color:'#d49c36',width:2,style:'dash'}}));
      sharingGraphics.add(new Graphic({geometry:new Point({longitude:lon,latitude:lat}),
        symbol:{type:'simple-marker',style:'circle',color:'#d49c36',size:11,outline:{color:'#fff',width:2}},
        attributes:{buildingId:feature.properties.building_id,name},
        popupTemplate:{title:'{name}',content:'Proposed research candidate. Position and participation are not verified.'}}));
      sharingGraphics.add(new Graphic({geometry:new Point({longitude:lon,latitude:lat}),
        symbol:{type:'text',text:name,color:'#173e34',haloColor:'#fff',haloSize:1.5,font:{size:10,weight:'bold'},yoffset:12}}));
    }
    $('legend-sharing').hidden = false;
  }
  async function roofHeight(b) {
    if (!bcnBuildings) return 24;
    try {
      const query = bcnBuildings.createQuery();
      query.geometry = new Point({longitude:b.lon,latitude:b.lat});
      query.spatialRelationship = 'intersects';
      query.outFields = ['bldgheight'];
      query.returnGeometry = false;
      const result = await Promise.race([bcnBuildings.queryFeatures(query), new Promise((_, reject) => setTimeout(() => reject(new Error('height query timeout')), 3500))]);
      const heights = result.features.map(x => Number(x.attributes.bldgheight)).filter(Number.isFinite);
      if (heights.length) return Math.max(...heights);
    } catch (e) { /* roof overlays use the documented fallback elevation below */ }
    return 24;
  }
  async function drawMap() {
    if (!mapReady || !current || !current.owner) return;
    const selected = current, o = selected.owner, v = layout();
    const height = await roofHeight(selected.b);
    if (!current || current.b.id !== selected.b.id) return;
    ownerGraphics.removeAll();
    ownerGraphics.elevationInfo = {mode:'relative-to-ground',offset:height + 1};
    const polygonGraphics = (collection, symbolForFeature) => (collection?.features || []).map(feature => {
      const geometry = feature.geometry;
      if (!geometry || geometry.type !== 'Polygon') return null;
      return new Graphic({geometry:new Polygon({rings:geometry.coordinates,spatialReference:{wkid:4326}}),symbol:symbolForFeature(feature)});
    }).filter(Boolean);
    ownerGraphics.addMany(polygonGraphics(o.outline, () => ({type:'simple-fill',color:[0,0,0,0],outline:{color:'#edb84c',width:2.5}})));
    ownerGraphics.addMany(polygonGraphics(v?.geojson, feature => ({type:'simple-fill',
      color:feature.properties?.half === 0 ? [240,138,36,235] : [246,195,68,235],outline:{color:'#fff',width:0.6}})));
    if (o.real && state.showReal) ownerGraphics.addMany(polygonGraphics(o.real.outline, () => ({type:'simple-fill',
      color:[47,111,224,45],outline:{color:'#2f6fe0',width:2,style:'dash'}})));
    $('map-legend').hidden = false;
  }
  $('recenter').addEventListener('click', () => {
    if (!sceneView) return;
    if (current) flyTo(current.b); else sceneView.goTo({center:centre,zoom:13.3,tilt:50,heading:350},{duration:reducedMotion ? 0 : 1000}).catch(() => {});
  });
  function initMap() {
    const showMapFallback = message => {
      const fallback = $('map-fallback');
      fallback.querySelector('span').textContent = message;
      fallback.hidden = false;
    };
    if (!window.require) { showMapFallback('The map service could not start. You can still explore the studied buildings on the right.'); return; }
    try {
      window.require(['esri/Map','esri/Basemap','esri/views/SceneView','esri/layers/SceneLayer','esri/layers/GraphicsLayer','esri/layers/WebTileLayer','esri/Graphic',
        'esri/geometry/Point','esri/geometry/Polyline','esri/geometry/Polygon'],
        (EsriMap,Basemap,SceneView,SceneLayer,GraphicsLayer,WebTileLayer,Graphic,Point,Polyline,Polygon) => {
          window.Graphic = Graphic; window.Point = Point; window.Polyline = Polyline; window.Polygon = Polygon;
          const streets = new WebTileLayer({
            urlTemplate:'https://tile.openstreetmap.org/{level}/{col}/{row}.png',
            copyright:'Map data © OpenStreetMap contributors',
            title:'OpenStreetMap streets',
          });
          map = new EsriMap({basemap:new Basemap({baseLayers:[streets],title:'Barcelona streets'}),ground:'world-elevation'});
          bcnBuildings = new SceneLayer({url:'https://geo.bcn.cat/agisserver/rest/services/Hosted/BCN_3DtoFeat/SceneServer/layers/0',
            title:'Barcelona municipal 3D buildings',popupEnabled:false,outFields:['bldgheight']});
          ownerGraphics = new GraphicsLayer({title:'Roof and PV overlays',elevationInfo:{mode:'relative-to-ground',offset:25}});
          sharingGraphics = new GraphicsLayer({title:'Proposed sharing scenario',elevationInfo:{mode:'on-the-ground'}});
          buildingMarkers = new GraphicsLayer({title:'Studied buildings and candidates',elevationInfo:{mode:'on-the-ground'}});
          map.addMany([bcnBuildings,ownerGraphics,sharingGraphics,buildingMarkers]);
          bcnBuildings.when().catch(error => {
            console.error('Barcelona 3D building layer could not load', error);
            showMapFallback('Barcelona’s 3D buildings could not load. The street map and building list remain available.');
          });
          sceneView = new SceneView({container:'map',map,center:centre,zoom:13.3,qualityProfile:'medium',
            camera:{position:{longitude:centre[0],latitude:centre[1],z:1800},tilt:52,heading:350},
            environment:{starsEnabled:false,atmosphereEnabled:false,background:{type:'color',color:'#e4eee6'}}});
          sceneView.when(() => {
            $('map-fallback').hidden = true;
            mapReady = true;
            for (const b of buildings) {
              if (!Number.isFinite(b.lat) || !Number.isFinite(b.lon)) continue;
              buildingMarkers.add(new Graphic({geometry:new Point({longitude:b.lon,latitude:b.lat}),
                symbol:{type:'simple-marker',style:'circle',color:b.map?'#d59c37':'#4a8d75',size:b.map?13:10,outline:{color:'#fff',width:2}},
                attributes:{buildingId:b.id,name:b.name},popupTemplate:{title:'{name}',content:b.map?'Studied rooftop':'Screening candidate; roof analysis not yet available.'}}));
            }
            sceneView.on('click', event => sceneView.hitTest(event).then(({results}) => {
              const hit = results.find(item => item.graphic?.attributes?.buildingId && buildings.some(b => b.id === item.graphic.attributes.buildingId));
              if (hit) select(hit.graphic.attributes.buildingId);
            }));
            if (current) {
              flyTo(current.b);
              drawMap();
              const activeTab = document.querySelector('[data-view][aria-selected="true"]')?.dataset.view;
              if (activeTab === 'sharing' || activeTab === 'investment') drawSharingMap();
            }
          }).catch(error => {
            console.error('Barcelona map view could not start', error);
            showMapFallback('The map could not start. You can still explore the studied buildings on the right.');
          });
        }, error => {
          console.error('ArcGIS map modules could not load', error);
          showMapFallback('The map service could not start. You can still explore the studied buildings on the right.');
        });
    } catch (e) {
      console.error('ArcGIS map initialization failed', e);
      showMapFallback('The map service could not start. You can still explore the studied buildings on the right.');
    }
  }

  // ---------- start ----------
  Promise.all([loadJSON('data/buildings.json'), loadJSON('data/candidate_offices.json').catch(() => ({buildings:[]}))]).then(([d, candidates]) => {
    const studied = new Set(d.buildings.map(b => b.id));
    buildings = d.buildings.concat(candidates.buildings.filter(b => !studied.has(b.id)));
    renderList();
    if (window.require) initMap();
    else {
      const s = $('arcgis-script');
      s.addEventListener('load', initMap, {once: true});
      s.addEventListener('error', () => { $('map-fallback').hidden = false; $('map-fallback').querySelector('span').textContent = 'The map service could not start. You can still explore the studied buildings on the right.'; }, {once: true});
      window.setTimeout(() => { if (!window.require) { $('map-fallback').hidden = false; $('map-fallback').querySelector('span').textContent = 'The map service could not start. You can still explore the studied buildings on the right.'; } }, 8000);
    }
    // deep links: ?building=cep9&tab=sharing (and &scenario=low for a case with demand scenarios)
    const params = new URLSearchParams(location.search);
    const wanted = params.get('building');
    if (wanted) select(wanted).then(() => {
      if (params.get('scenario')) setScenario(params.get('scenario'));
      if (['roof', 'sharing', 'investment'].includes(params.get('tab'))) showView(params.get('tab'));
    });
  }).catch(() => {
    $('building-list').textContent = 'The list of studied buildings could not be loaded. Open the page through a web server (see README).';
  });
})();
