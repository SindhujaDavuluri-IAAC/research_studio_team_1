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
  const state = {option: 'neat', wp: 540, conn: 'legal', showReal: true, scenario: null, roof: 'free'};
  // roof_source 'pvgis_only' (step02 roof_source.py): no LiDAR tile yet, so every number gets an asterisk and the note
  const PVGIS_NOTE = '*Uses only PVGIS data: no LiDAR roof scan yet, so roof obstacles and shade from nearby buildings are not included. Panel count and kWh may be too high. On our two LiDAR-checked roofs, PVGIS only gave 90% (CEP9) and 49% (A160) more kWh.';
  const pvgisOnly = () => !!((current && current.owner && current.owner.roof_source === 'pvgis_only') ||
    (siteData && siteData.roof_source === 'pvgis_only'));
  const star = () => pvgisOnly() ? '*' : '';
  function setPvgis(id) {
    const on = pvgisOnly();
    $(id).hidden = !on;
    $(id).textContent = on ? ((current.owner && current.owner.roof_source_note) || (siteData && siteData.roof_source_note) || PVGIS_NOTE) : '';
  }
  const SCEN = {low: 'Low', base: 'Base', high: 'High'};
  // the case data for the chosen demand scenario (a case without scenarios is used as it is)
  // a case run for several layouts (run_all_properties --layouts, 3 Dec 2026): the Roof tab's layout picks the
  // Sharing and Investment numbers; the case's own (main) layout is the top-level block
  const layoutKey = () => `${state.wp}_${state.option}`;
  const layoutEntry = () => siteData && siteData.layouts ? siteData.layouts[layoutKey()] : null;
  const layoutFits = () => !(layoutEntry() && layoutEntry().fits === false);
  function layoutCase() {
    const L = layoutEntry();
    return L && L.fits && !L.main && L.scenarios ? {...siteData, buildings: L.buildings, scenarios: L.scenarios} : siteData;
  }
  const view = () => { const C = layoutCase(); return C && C.scenarios ? {...C, ...C.scenarios[state.scenario]} : C; };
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
      $('candidate-scale').textContent = b.pending ? `Pending: ${b.pending}` : (b.scale || 'Building scale is awaiting review.');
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
      // sharing links: the case's members with a position (step 09 update_roi); A160 keeps its hand-checked file
      const neighbours = b.id === 'a160' ? await loadJSON('data/a160_neighbours.geojson').catch(() => null) : caseNeighbours(details);
      if (!current || current.b.id !== b.id) return;
      current.owner = owner;
      siteData = details;
      neighbourGeoJSON = neighbours;
      state.scenario = details && details.scenarios ? (details.default_scenario || Object.keys(details.scenarios)[0]) : null;
      state.conn = (details && details.default_conn) || 'legal';   // CEP9 pays no manager fee: legal_fee0
      state.roof = 'free';
      state.option = owner.main_option || 'neat';   // 'max' where no neat block fits (run_all_properties.py)
      state.wp = 540;                                // every building opens on 540 W (the main layout)
      $('seg-wp').querySelectorAll('button').forEach(x => x.setAttribute('aria-pressed', String(Number(x.dataset.wp) === 540)));
      $('seg-option').querySelectorAll('button').forEach(x => x.setAttribute('aria-pressed', String(x.dataset.option === state.option)));
      $('seg-roof').querySelectorAll('button').forEach(x => x.setAttribute('aria-pressed', String(x.dataset.roof === 'free')));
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
  function layoutChanged() {
    renderRoof(); drawMap();
    if (!current || !current.owner) return;
    if (current.b.id !== 'a160') neighbourGeoJSON = caseNeighbours(layoutCase());
    renderSharing(); renderInvestment();
  }
  segment('seg-option', 'option', v => { state.option = v; layoutChanged(); });
  segment('seg-wp', 'wp', v => { state.wp = Number(v); layoutChanged(); });
  segment('seg-roof', 'roof', v => { state.roof = v; renderRoof(); drawMap(); });
  $('show-real').addEventListener('change', e => { state.showReal = e.target.checked; drawMap(); });

  function layout() {
    const o = current && current.owner;
    const L = o && (state.roof === 'empty' && o.layouts_empty ? o.layouts_empty : o.layouts);
    return L ? L[`${state.wp}_${state.option}`] : null;
  }
  function renderRoof() {
    const v = layout();
    const o = current.owner;
    if (!v) { $('kwp-foot').textContent = 'This layout has not been run for this building'; return; }
    if (!v.panels) {
      $('metric-label').textContent = `PEAK POWER · ${v.name.toUpperCase()} · ${v.panel_wp} W`;
      $('kwp').textContent = '—';
      $('kwp-foot').textContent = 'Does not fit: no block of this layout fits on this roof';
      $('f-kwh').textContent = '—'; $('f-kwhkwp').textContent = '—'; $('f-blocks').textContent = '0';
      $('months').replaceChildren();
      return;
    }
    $('metric-label').textContent = `PEAK POWER · ${v.name.toUpperCase()} · ${v.panel_wp} W`;
    const S = star();
    $('kwp').textContent = fmt(v.kwp, 1) + S;
    if (v.panels) $('kwp-foot').textContent = `${fmt(v.panels)}${S} panels in ${v.blocks} ${v.blocks === 1 ? 'block' : 'blocks'} · modelled, step 03`;
    $('f-kwh').textContent = `${fmt(v.yearly_kwh)}${S} kWh`;
    $('f-kwhkwp').textContent = `${fmt(v.kwh_per_kwp)}${S} kWh/kWp`;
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
    setPvgis('roof-pvgis');
    const hasEmpty = !!o.layouts_empty;
    $('roof-state-box').hidden = !hasEmpty;
    $('roof-empty-note').hidden = !(hasEmpty && state.roof === 'empty');
    const usable = hasEmpty && state.roof === 'empty' ? o.usable_empty_m2 : o.usable_m2;
    const where = pvgisOnly() ? 'the Catastro footprint minus a 0.5 m edge strip (no LiDAR roof scan yet)' : 'read from ICGC LiDAR';
    $('roof-copy').textContent = pvgisOnly()
      ? 'Tidy blocks of East-West panel pairs, laid on the Catastro footprint treated as one flat roof (no LiDAR scan yet). Pick a layout and a panel size; the map shows every panel.'
      : 'Tidy blocks of East-West panel pairs, laid on the flat roof read from ICGC LiDAR. Pick a layout and a panel size; the map shows every panel.';
    $('roof-method').textContent = pvgisOnly()
      ? 'Panels are 10° East-West pairs, back to back, 0.40 m between pairs, on one shared grid along the building\'s long axis. Sunlight comes from a PVGIS typical year with PVGIS\'s terrain horizon only: no shade from nearby buildings, and no plant rooms or skylights on the roof. Structural, electrical and access checks are still needed.'
      : 'Panels are 10° East-West pairs, back to back, 0.40 m between pairs, on one shared grid along the building\'s long axis. Sunlight comes from a PVGIS typical year with shade from the LiDAR surface. Structural, electrical and access checks are still needed.';
    const ex = o.existing_pv;
    const exText = ex ? (ex.checked ? ` Panels already on the roof: about ${fmt(ex.panels)} (${fmt(ex.m2)} m², found on the aerial photo${pvgisOnly() ? ', not checked with LiDAR' : ''}); they are not ours and their output is never added.` : ' Existing panels not checked.') : '';
    const terr = o.terraces_m2 ? ` Terraces (not used): ${fmt(o.terraces_m2)} m², lower roofs more than ${fmt(o.terrace_drop_m || 7)} m below the main roof.` : '';
    const empty = o.roof_assumption ? ` ${o.roof_assumption}` : '';
    $('roof-note').textContent = `${o.note || ''} Usable roof ${fmt(usable)}${star()} m², ${where}.${terr}${exText}${empty}`.trim();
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

  // a building that stopped at a step (run_all_properties.py): its reason, on every tab that has no result
  function pendingReason(id) {
    const r = current && current.b.pending;
    $(id).hidden = !r;
    $(id).textContent = r ? `Pending: ${r}` : '';
  }

  // ---------- sharing tab ----------
  const NOFIT = 'Does not fit: no block of this layout fits on this roof, so there is nothing to share or invest in. Pick another layout on the Roof tab.';
  function renderSharing() {
    const V = view();
    const full = !!(current.b.full && V && V.agreed) && layoutFits();
    // no surplus: one line saying why, instead of an empty sharing study (team rule, 3 Dec 2026)
    const none = full && V.facts && V.facts.surplus_kwh && V.facts.surplus_kwh.v === 0;
    $('sharing-full').hidden = !full || none;
    $('sharing-none').hidden = !none;
    $('sharing-pending').hidden = full;
    pendingReason('sharing-reason');
    if (current.b.full && !layoutFits()) { $('sharing-reason').hidden = false; $('sharing-reason').textContent = NOFIT; }
    if (none) {
      const cover = V.agreed.generated_kwh / V.facts.host_use_kwh.v;
      $('sharing-none-text').textContent = `The panels cover ${cover < 0.01 ? (cover * 100).toFixed(1) : Math.round(cover * 100)}%${star()} of this building's use, so nothing is left to share: the building uses every kWh itself.`;
      return;
    }
    if (!full) { renderCandidates(); return; }
    const F = V.facts, A = V.agreed, T = text(), vars = textVars();
    $('sharing-copy').textContent = fill(T.sharing_copy, vars);
    setHypo('s-hypo');
    setPvgis('s-pvgis');
    const S = star();
    $('s-used').textContent = Math.round(A.used_share * 100) + S;
    $('s-foot').textContent = `of ${fmt(A.generated_kwh)} kWh a year, under the ${T.shares_label || 'fixed shares'} · ${fmt(A.to_grid_kwh)} kWh still go to the grid`;
    $('s-host').textContent = pct(F.host_self_share.v) + S;
    $('s-spare').textContent = `${fmt(F.surplus_kwh.v)}${S} kWh`;
    $('s-weekend').textContent = `${fmt(F.surplus_weekend_kwh.v)}${S} kWh`;
    $('s-case').textContent = T.case_heading || `THE ${current.b.name.toUpperCase()} COMMUNITY`;
    $('s-members-note').textContent = fill(T.members_note, vars);
    const G = V.guests;
    $('s-guests').hidden = !G;
    $('s-fixed-why').hidden = !(G && G.sharing > 0);
    if (G) $('s-guests').textContent = !G.found_100m
      ? `No buildings within 100 m to share with: all ${fmt(G.surplus_kwh)}${S} kWh of spare solar goes to the grid.`
      : !G.sharing
      ? `${fmt(G.found_100m)} buildings found within 100 m; none is added on the legal route: without them less than 5%` +
        ` of the solar goes to the grid (ASSUMPTION), or they could not use the spare solar. ${fmt(G.left_kwh)}${S} kWh goes to the grid.`
      : `${fmt(G.found_100m)} buildings found within 100 m; ${fmt(G.sharing)} share the solar. Of the ${fmt(G.surplus_kwh)}${S} kWh` +
        ` of spare solar, ${pct(G.kept_share)} is now used nearby; ${fmt(G.left_kwh)}${S} kWh is left over and goes to the grid.`;
    const list = $('member-list');
    list.replaceChildren();
    const icons = {school: '▤', sports: '▤', office: '▥', hotel: '▥', home: '⌂', shop: '▧'};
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
      el('strong', {text: eur(m.saving_with_taxes_eur) + S}, r);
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
    const full = !!(current.b.full && V && V.roi && V.roi_allocation_verified === true) && layoutFits();
    $('invest-full').hidden = !full;
    $('invest-pending').hidden = full;
    pendingReason('invest-reason');
    if (current.b.full && !layoutFits()) { $('invest-reason').hidden = false; $('invest-reason').textContent = NOFIT; }
    if (!full) return;
    setHypo('i-hypo');
    setPvgis('i-pvgis');
    const S = star();
    const seg = $('seg-conn');
    if (!seg.childElementCount) {
      for (const k of Object.keys(CONN).filter(k => V.roi[k])) {
        // municipal buildings open on "legal, no fee" (CEP9 precedent): the EUR 25 fee is then the ASSUMPTION
        const label = k === 'legal' && siteData.default_conn === 'legal_fee0' ? `${CONN[k]} (ASSUMPTION)` : CONN[k];
        const b = el('button', {type: 'button', 'data-conn': k, 'aria-pressed': String(k === state.conn), text: label}, seg);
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
    $('i-npv').textContent = fmt(rec.npv_eur) + S;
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
      const v = el('b', {class: 'value', text: eur(o.npv_eur) + S}, row);
      el('small', {text: o.simple_payback_y && o.simple_payback_y < 25 ? `payback ${fmt(o.simple_payback_y, 1)} y` : 'no payback in 25 y'}, v);
    });
    if (R.not_useful && R.not_useful.C && !R.options.C) {
      const row = el('div', {}, box);
      el('span', {text: String(optionEntries.length + 1).padStart(2, '0')}, row);
      const c = el('div', {}, row);
      el('strong', {text: NAMES.C[0]}, c);
      el('small', {text: NAMES.C[1]}, c);
      el('b', {class: 'value', text: 'not useful'}, row).append(el('small', {text: 'no surplus to store'}));
    }
    renderLayoutCompare();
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

  // one row per layout: what it makes, how much the building uses itself, and A / B / C money on the chosen route
  // and scenario. Nothing here is marked recommended: the owner picks the layout (3 Dec 2026).
  function renderLayoutCompare() {
    const box = $('layout-compare');
    const o = current.owner;
    box.hidden = !(siteData && siteData.layouts && o && o.layouts);
    if (box.hidden) return;
    $('lc-note').textContent = `${SCEN[state.scenario] || state.scenario} scenario · ${CONN[state.conn] || state.conn}`;
    const body = $('lc-body');
    body.replaceChildren();
    const S = star();
    for (const key of siteData.layout_order || Object.keys(siteData.layouts)) {
      const L = siteData.layouts[key], R = o.layouts[key];
      const tr = el('tr', {class: key === layoutKey() ? 'shown' : ''}, body);
      const name = el('td', {text: R ? R.name : key}, tr);
      if (R) el('small', {text: `${R.panel_wp} W panels`}, name);
      if (!L || !L.fits || !R || !R.panels) { el('td', {class: 'nofit', colspan: '5', text: 'does not fit on this roof'}, tr); continue; }
      const blk = (L.main ? siteData.scenarios : L.scenarios)[state.scenario];
      const roi = blk.roi[state.conn] || blk.roi[Object.keys(blk.roi)[0]];
      const out = el('td', {text: `${fmt(R.panels)}${S} panels`}, tr);
      el('small', {text: `${fmt(R.kwp, 1)}${S} kWp · ${fmt(R.yearly_kwh)}${S} kWh a year`}, out);
      const use = el('td', {text: `${pct(blk.facts.host_self_share.v)}${S} on site`}, tr);
      el('small', {text: `${fmt(blk.facts.surplus_kwh.v)}${S} kWh surplus`}, use);
      for (const k of ['A', 'B', 'C']) {
        const x = roi.options[k];
        if (!x) {
          el('td', {class: 'nofit wrap', text: k === 'C' && roi.not_useful && roi.not_useful.C ? 'not useful: no surplus to store' : k === 'B' ? 'no guests' : '—'}, tr);
          continue;
        }
        const td = el('td', {class: x.npv_eur < 0 ? 'neg' : '', text: eur(x.npv_eur) + S}, tr);
        el('small', {text: x.simple_payback_y && x.simple_payback_y < 25 ? `${fmt(x.simple_payback_y, 1)} y` : 'no payback'}, td);
      }
    }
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
    if (detailView && neighbourGeoJSON && neighbourGeoJSON.features.length) {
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
  // the members of a case file (other than the host) that have a position, as GeoJSON points
  function caseNeighbours(details) {
    const feats = ((details && details.buildings) || []).filter(m => m.id !== 'host' && Number.isFinite(m.lon) && Number.isFinite(m.lat))
      .map(m => ({type: 'Feature', geometry: {type: 'Point', coordinates: [m.lon, m.lat]},
        properties: {building_id: m.id, name: m.label}}));
    return feats.length ? {type: 'FeatureCollection', features: feats} : null;
  }
  function drawSharingMap() {
    if (!mapReady || !current || !neighbourGeoJSON || !neighbourGeoJSON.features.length) {
      $('legend-sharing').hidden = true;
      return;
    }
    sharingGraphics.removeAll();
    const host = [current.b.lon, current.b.lat];
    sharingGraphics.add(new Graphic({geometry: new Point({longitude:host[0], latitude:host[1]}),
      symbol: {type:'simple-marker', style:'circle', color:'#163f35', size:14, outline:{color:'#fff',width:2}},
      attributes:{buildingId:current.b.id,name:`${current.b.name} · host`}, popupTemplate:{title:'{name}',content:'Host building for the synthetic sharing scenario.'}}));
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
    // panels already on the roof (CEP9 compare case only; every other roof is treated as empty)
    const ex = o.existing_pv && o.existing_pv.outline;
    if (ex && state.roof !== 'empty') ownerGraphics.addMany(polygonGraphics(ex, () => ({type:'simple-fill',
      color:[91,75,196,30],outline:{color:'#5b4bc4',width:2.5}})));
    $('legend-existing').hidden = !(ex && ex.features.length);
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
