// AI estimate (beta) page: one pin per roof (coloured by the best option), the studied buildings as grey squares that
// open their page in index.html, a card per pin and the "How accurate is it?" panel.
// Two views: Poblenou (data/ai_estimates.json, opens first) and all of Barcelona (data/ai_estimates_bcn.json, loaded
// when the switch is turned on), with a district filter and client-side clustering so thousands of pins stay readable.
(function () {
  'use strict';
  const $ = id => document.getElementById(id);
  // as --ai-a / --ai-b / --ai-studied / --ai-a-sel / --ai-b-sel in ai-beta.css. Checked in OKLab, normal and simulated colour-blind vision: every pair
  // at least 18 apart; studied pins are also squares with a dark outline, so they never rely on colour alone
  const COLOR = {A: '#d59c37', B: '#1b493b', studied: '#d3d9d5', A_SEL: '#9c6a17', B_SEL: '#0a261d'};
  const OPTION_NAME = {A: 'A · Sell the surplus', B: 'B · Share with neighbours'};
  const KIND = {office: 'Office', school: 'School', sports: 'Sports centre'};
  const VIEWS = {
    poblenou: {url: 'data/ai_estimates.json', area: 'POBLENOU', h1: 'in Poblenou.', center: [2.2, 41.402], zoom: 15},
    bcn: {url: 'data/ai_estimates_bcn.json', area: 'ALL DISTRICTS', h1: 'in Barcelona.', center: [2.165, 41.398], zoom: 12},
  };
  const nf = new Intl.NumberFormat('en-GB');
  const sets = {};                       // view name -> {data, byId}
  let current = 'poblenou', studied = [], view = null, studiedLayer = null, selectedLayer = null, selected = null, mods = null;
  const layers = {};                     // view name -> FeatureLayer

  const num = v => v == null ? '—' : nf.format(Math.round(v));
  const kwh = v => v == null ? '—' : (Math.abs(v) >= 10000 ? `${nf.format(Math.round(v / 1000))} MWh` : `${nf.format(Math.round(v))} kWh`);
  const eur = v => v == null ? '—' : `${v < 0 ? '−' : ''}€${nf.format(Math.abs(Math.round(v)))}`;
  const pct = v => v == null ? '—' : `${Math.round(v * 100)}%`;
  const range = (r, f) => `range ${f(r.low)} – ${f(r.high)}`;
  const roofs = n => `${nf.format(n)} roof${n === 1 ? '' : 's'}`;

  function value(label, main, sub) {
    const d = document.createElement('div');
    const dt = document.createElement('dt'); dt.textContent = label;
    const dd = document.createElement('dd');
    if (main instanceof Node) dd.appendChild(main); else { const s = document.createElement('strong'); s.textContent = main; dd.appendChild(s); }
    if (sub) { const small = document.createElement('small'); small.textContent = sub; dd.appendChild(small); }
    d.append(dt, dd);
    return d;
  }

  function optionBadge(o) {
    const s = document.createElement('strong'); s.className = 'ai-opt';
    const dot = document.createElement('i'); dot.className = `ai-dot ai-dot-${o.toLowerCase()}`;
    s.append(dot, document.createTextNode(OPTION_NAME[o] || o));
    return s;
  }

  // a file too big for a range per building keeps one range table per target: value x low_x .. x high_x
  function expandRanges(d) {
    const t = d.range_table;
    if (!t) return;
    for (const b of d.buildings) {
      for (const [k, r] of Object.entries(t)) {
        const v = b[k];
        if (v == null) continue;
        const est = typeof v === 'number' ? v : v.estimate;
        const lo = est * r.low_x, hi = est * r.high_x;
        b[k] = Object.assign(typeof v === 'number' ? {} : v, {estimate: est, low: Math.min(lo, hi), high: Math.max(lo, hi)});
      }
    }
  }

  // how the neighbours were found: a search within 100 m, or the median of the studied buildings' searches
  const NEIGHBOURS_ESTIMATED = 'Neighbours estimated, not searched';
  const NEIGHBOURS_LOCAL = 'Neighbours found from Catastro bulk data';
  const guestsText = b => b.guests === 'estimated' ? NEIGHBOURS_ESTIMATED
    : b.guests === 'searched_local' ? `${NEIGHBOURS_LOCAL}: ${b.guest_count} possible partners within 100 m`
    : `${b.guests} possible partners within 100 m`;

  function notes(b) {
    const ul = $('ai-notes'); ul.textContent = '';
    const add = (text, warn) => { const li = document.createElement('li'); li.textContent = text; if (warn) li.className = 'ai-note-warn'; ul.appendChild(li); };
    if (b.check_size) add('Very large site: estimate may cover several buildings', true);
    if (b.extrapolated) add('Outside the area the model was trained on', true);
    if (b.kind_estimated) add('Building type estimated');
    if (b.host_area === 'bulk_estimate') add('Floor area estimated from Catastro bulk data');
    ul.hidden = !ul.children.length;
  }

  // the street address from Catastro's Addresses download; the plot reference when a plot has none
  const title = b => b.address || b.name;

  // the selected pin: bigger, darker, with a ring. Sizes are in the same unit as the pins (8-16).
  function markSelected(b) {
    selected = b;
    if (!selectedLayer) return;              // map still loading: initMap() marks it
    selectedLayer.removeAll();
    if (!b) return;
    const dark = b.recommended === 'A' ? COLOR.A_SEL : COLOR.B_SEL;
    const at = (size, color, outline) => new mods.Graphic({geometry: {type: 'point', longitude: b.lon, latitude: b.lat},
      symbol: {type: 'simple-marker', style: 'circle', size, color, outline}});
    selectedLayer.addMany([at(32, [0, 0, 0, 0], {color: dark, width: 2}), at(22, dark, {color: '#ffffff', width: 3})]);
  }

  // no building selected: the mark and its card go together
  function clearSelected() { markSelected(null); $('ai-card').hidden = true; }

  function show(b) {
    $('ai-card').hidden = false;
    $('ai-name').textContent = title(b);
    $('ai-ref').textContent = `Catastro ${b.id}`;
    const where = b.barri ? `${b.barri}, ${b.district} · ` : '';
    $('ai-sub').textContent = `${where}Estimated as ${(KIND[b.kind] || b.kind).toLowerCase()} · Catastro use: ${b.catastro_use} · roof footprint ${num(b.footprint_m2)} m² · ${guestsText(b)}`;
    notes(b);
    const dl = $('ai-values'); dl.textContent = '';
    dl.append(
      value('Panels', `${num(b.kwp.estimate)} kWp`, range(b.kwp, v => `${num(v)} kWp`)),
      value('Solar a year', kwh(b.yearly_kwh.estimate), range(b.yearly_kwh, kwh)),
      value('Used in the building', pct(b.self_use_share.estimate), range(b.self_use_share, pct)),
      value('Surplus a year', kwh(b.surplus_kwh.estimate), range(b.surplus_kwh, kwh)),
      value('Best option', optionBadge(b.recommended),
            `AI confidence ${pct((b.option_probability || {})[b.recommended])}`),
      value(`Payback (option ${b.payback_years.option})`, `${b.payback_years.estimate.toFixed(1)} years`,
            range(b.payback_years, v => `${v.toFixed(1)} y`)));
    if (b.recommended === 'B' && b.npv_b_eur) {
      dl.append(value('Option B, 25-year value', `${eur(b.npv_b_eur.low)} – ${eur(b.npv_b_eur.high)}`, 'range only'));
    } else if (b.npv_a_eur) {
      dl.append(value('Option A, 25-year value', eur(b.npv_a_eur.estimate), range(b.npv_a_eur, eur)));
    }
    $('ai-rough').hidden = b.recommended !== 'B';
    $('ai-select').value = b.id;
    markSelected(b);
    if (view && window.innerWidth <= 900) $('ai-card').scrollIntoView({behavior: 'smooth', block: 'start'});
  }

  function accuracy(a) {
    const tb = $('ai-acc-table').querySelector('tbody'); tb.textContent = '';
    for (const [label, v] of a.rows) {
      const tr = document.createElement('tr');
      const th = document.createElement('th'); th.textContent = label;
      const td = document.createElement('td'); td.textContent = pct(v);
      tr.append(th, td); tb.appendChild(tr);
    }
    $('ai-acc-note').textContent = a.note || '';
  }

  // Catastro bulk data vs the per-building request (Consulta_DNPRC), one column per way of reading "public services"
  function bulkCheck(c) {
    const cols = c.summaries;
    const head = $('ai-bulk-table').querySelector('thead'), tb = $('ai-bulk-table').querySelector('tbody');
    const hr = document.createElement('tr');
    hr.appendChild(document.createElement('th'));
    for (const s of cols) {
      const th = document.createElement('th');
      th.textContent = `Public services as ${s.mapping_public_services}${s.mapping_public_services === c.kept ? ' (used)' : ''}`;
      th.style.textAlign = 'right'; hr.appendChild(th);
    }
    head.appendChild(hr);
    const rows = [['Same building type', s => `${s.kind_match_pct}%`],
                  ['Floor area difference, typical', s => `${s.floor_diff_pct_median}%`],
                  ['Floor area difference, worst 10%', s => `over ${Math.round(s.floor_diff_pct_p90)}%`],
                  ['Same best option', s => `${s.option_match_pct}%`]];
    for (const [label, f] of rows) {
      const tr = document.createElement('tr');
      const th = document.createElement('th'); th.textContent = label; tr.appendChild(th);
      for (const s of cols) {
        const td = document.createElement('td'); td.textContent = f(s);
        if (s.mapping_public_services === c.kept) td.className = 'ai-kept';
        tr.appendChild(td);
      }
      tb.appendChild(tr);
    }
    const k = cols.find(s => s.mapping_public_services === c.kept);
    $('ai-bulk-note').textContent = `Compared on ${k.compared} roofs. The typical floor area is the same, but for about one roof in ten the bulk area is several times larger: it counts every use in the building, while the per-building request counts only the use we estimate. The best option still matched in ${k.option_match_pct}% of roofs.`;
    $('ai-bulk').hidden = false;
  }

  // sites over 30,000 m² (check_size: often a whole port terminal or fair, not one roof) are hidden unless asked for
  const showBig = () => $('ai-big').checked;
  const shown = b => showBig() || !b.check_size;
  const bigNote = list => {
    const n = showBig() ? 0 : list.filter(b => b.check_size).length;
    return n ? ` ${nf.format(n)} very large ${n === 1 ? 'site is' : 'sites are'} hidden.` : '';
  };

  function bigToggle() {
    const label = document.createElement('label');
    label.className = 'ai-switch ai-big-switch';
    Object.assign(label.style, {display: 'none', marginTop: '14px', marginBottom: '22px'});   // .ai-switch's display beats the hidden attribute
    const box = document.createElement('input'); box.id = 'ai-big'; box.type = 'checkbox'; box.setAttribute('role', 'switch');
    label.append(box, document.createTextNode(' '), Object.assign(document.createElement('span'), {id: 'ai-big-text'}));
    $('ai-district').closest('.ai-scope').after(label);
    box.addEventListener('change', () => {
      if (!sets[current]) return;
      if (current === 'bcn') { setDistrictFilter(); return; }
      summary(sets[current].data); fillSelect();
      if (layers[current]) layers[current].definitionExpression = filterExpression();
    });
  }
  bigToggle();

  function filterExpression() {
    const dist = current === 'bcn' ? $('ai-district').value : '';
    const parts = [];
    if (dist) parts.push(`district = '${dist.replace(/'/g, "''")}'`);
    if (!showBig()) parts.push('big = 0');
    return parts.length ? parts.join(' AND ') : null;
  }

  function summary(d) {
    const all = d.buildings.filter(shown);
    const n = all.length;
    const nA = all.filter(b => b.recommended === 'A').length;
    const nBig = d.buildings.filter(b => b.check_size).length;
    $('ai-big').closest('label').style.display = nBig ? 'flex' : 'none';
    $('ai-big-text').textContent = `Show very large sites (${nf.format(nBig)})`;
    if (current === 'bcn') {
      const dist = $('ai-district').value;
      const inDist = dist ? d.buildings.filter(b => b.district === dist) : d.buildings;
      const list = inDist.filter(shown);
      const a = list.filter(b => b.recommended === 'A').length;
      const ext = list.filter(b => b.extrapolated).length;
      $('ai-summary').textContent = `${roofs(list.length)} of at least 400 m² with a non-residential main use${dist ? ` in ${dist}` : ' across Barcelona'}. Best option: A for ${nf.format(a)}, B for ${nf.format(list.length - a)}.`
        + (ext ? ` ${ext === list.length ? 'All of them are' : `${nf.format(ext)} are`} outside Sant Martí, where every studied building is, so the model is extrapolating there.` : '')
        + bigNote(inDist)
        + ' No request to Catastro was needed: everything comes from its bulk download.';
      return;
    }
    const nEst = all.filter(b => b.guests === 'estimated').length;
    const nLocal = all.filter(b => b.guests === 'searched_local').length;
    $('ai-summary').textContent = `${n} roofs of at least 400 m² with a non-residential main use. Best option: A for ${nA}, B for ${n - nA}. Grey squares are the buildings we studied in full.`
      + (nLocal ? ` For ${roofs(nLocal)} the neighbours were found from Catastro's bulk data.` : '')
      + (nEst ? ` For ${roofs(nEst)} the neighbours were estimated, not searched; ${nEst === 1 ? 'it is' : 'they are'} taken as offices.` : '')
      + bigNote(d.buildings);
  }

  // case- and accent-free text for the search box ("bolivia" finds "Carrer de Bolívia")
  const fold = s => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();

  function fillSelect() {
    const d = sets[current].data, dist = current === 'bcn' ? $('ai-district').value : '';
    const sel = $('ai-select'), q = fold($('ai-search').value.trim());
    sel.textContent = '';
    const first = document.createElement('option'); first.value = '';
    const frag = document.createDocumentFragment(); frag.appendChild(first);
    let n = 0;
    for (const b of d.buildings) {
      if (dist && b.district !== dist) continue;
      if (!shown(b)) continue;
      if (q && !fold(`${title(b)} ${b.id}`).includes(q)) continue;
      const o = document.createElement('option');
      const where = current === 'bcn' && !dist && b.district ? ` · ${b.district}` : '';
      o.value = b.id; o.textContent = `${title(b)}${where} · ${num(b.footprint_m2)} m² · ${b.recommended}`;
      frag.appendChild(o); n++;
    }
    first.textContent = q ? (n ? `${nf.format(n)} ${n === 1 ? 'match' : 'matches'}…` : 'No building matches') : 'Largest roofs first…';
    sel.appendChild(frag);
    if (selected) {                          // filtered off the map: no mark; still listed: stays picked
      if ((dist && selected.district !== dist) || !shown(selected)) clearSelected();
      else if ([...sel.options].some(o => o.value === selected.id)) sel.value = selected.id;
    }
  }

  function fill(d) {
    const t = d.trained_on;
    summary(d);
    fillSelect();
    $('ai-footer').textContent = `Trained on ${nf.format(t.real_runs)} runs of ${t.real_buildings} studied buildings and ${nf.format(t.variants)} simulated variants. Instant estimate, not a study. Run the full study to confirm.`;
    $('ai-version').textContent = `MODEL ${d.model_version} · ${d.made}`;
    if (d.catastro_download) $('ai-source').textContent = `Building data: Dirección General del Catastro, INSPIRE download service (ATOM), downloaded ${d.catastro_download}.`
      + (current === 'bcn' ? ' Districts and neighbourhoods: Ajuntament de Barcelona, Open Data BCN.' : '');
  }

  function load(name) {
    if (sets[name]) return Promise.resolve(sets[name]);
    return fetch(VIEWS[name].url).then(r => { if (!r.ok) throw new Error(VIEWS[name].url); return r.json(); }).then(d => {
      expandRanges(d);
      sets[name] = {data: d, byId: new Map(d.buildings.map(b => [b.id, b]))};
      return sets[name];
    });
  }

  // ---- map ----
  function makeLayer(name) {
    const {FeatureLayer, Graphic} = mods;
    const d = sets[name].data;
    const maxFp = Math.max(...d.buildings.map(b => b.footprint_m2), 1);
    const source = d.buildings.map((b, i) => new Graphic({
      geometry: {type: 'point', longitude: b.lon, latitude: b.lat},
      attributes: {oid: i + 1, id: b.id, option: b.recommended, fp: b.footprint_m2, district: b.district || '',
                   big: b.check_size ? 1 : 0}}));
    const marker = color => ({type: 'simple-marker', style: 'circle', color, size: 10, outline: {color: '#ffffff', width: 1.5}});
    const layer = new FeatureLayer({
      source, objectIdField: 'oid', geometryType: 'point', spatialReference: {wkid: 4326}, outFields: ['*'],
      fields: [{name: 'oid', type: 'oid'}, {name: 'id', type: 'string'}, {name: 'option', type: 'string'},
               {name: 'fp', type: 'double'}, {name: 'district', type: 'string'}, {name: 'big', type: 'integer'}],
      title: name === 'bcn' ? 'AI estimates, all Barcelona' : 'AI estimates, Poblenou', popupEnabled: false,
      renderer: {type: 'unique-value', field: 'option', defaultSymbol: marker(COLOR.A),
                 uniqueValueInfos: [{value: 'A', label: OPTION_NAME.A, symbol: marker(COLOR.A)},
                                    {value: 'B', label: OPTION_NAME.B, symbol: marker(COLOR.B)}],
                 // bigger roofs get slightly bigger pins (8-16 px); not in the clustered city view, where the cluster
                 // size already carries the count and a size variable would leave clusters without their circle
                 visualVariables: name === 'bcn' ? [] : [{type: 'size', field: 'fp', stops: [{value: 400, size: 8}, {value: maxFp, size: 16}]}]},
    });
    if (name === 'bcn') {
      // clusters take the most common option's colour (unique-value renderer); the label is the number of roofs
      layer.featureReduction = {
        type: 'cluster', clusterRadius: '56px', clusterMinSize: '20px', clusterMaxSize: '46px', popupEnabled: false,
        labelingInfo: [{deconflictionStrategy: 'none', labelPlacement: 'center-center',
                        labelExpressionInfo: {expression: "Text($feature.cluster_count, '#,###')"},
                        symbol: {type: 'text', color: '#173d35', haloColor: '#ffffff', haloSize: 1.5,
                                 font: {family: 'Noto Sans', size: 10, weight: 'bold'}}}]};
    }
    layer.definitionExpression = filterExpression();
    return layer;
  }

  function setDistrictFilter() {
    const layer = layers.bcn, dist = $('ai-district').value;
    if (!sets.bcn) return;
    summary(sets.bcn.data);
    fillSelect();
    if (!layer) return;
    layer.definitionExpression = filterExpression();
    if (!view) return;
    if (!dist) { view.goTo({center: VIEWS.bcn.center, zoom: VIEWS.bcn.zoom}, {duration: 600}).catch(() => {}); return; }
    layer.queryExtent().then(r => { if (r.extent) view.goTo(r.extent.expand(1.2), {duration: 600}).catch(() => {}); }).catch(() => {});
  }

  function switchTo(name) {
    $('ai-all').disabled = true;
    if (name === 'bcn' && !sets.bcn) $('ai-summary').textContent = 'Loading the estimates for all of Barcelona…';
    return load(name).then(s => {
      current = name;
      clearSelected();
      $('ai-caption-area').textContent = VIEWS[name].area;
      $('ai-h1-area').textContent = VIEWS[name].h1;
      $('ai-cluster-note').hidden = name !== 'bcn';
      const ds = $('ai-district');
      ds.disabled = name !== 'bcn';
      if (name === 'bcn' && ds.options.length === 1) {
        for (const k of Object.keys(s.data.by_district || {}).filter(k => k !== '(none)').sort((a, b) => a.localeCompare(b, 'ca'))) {
          const o = document.createElement('option'); o.value = k; o.textContent = `${k} (${nf.format(s.data.by_district[k].hosts)})`; ds.appendChild(o);
        }
      }
      if (name !== 'bcn') ds.value = '';
      fill(s.data);
      if (view && mods) {
        if (!layers[name]) { layers[name] = makeLayer(name); view.map.add(layers[name], view.map.layers.indexOf(studiedLayer)); }
        for (const [k, l] of Object.entries(layers)) l.visible = k === name;
        if (name === 'bcn') setDistrictFilter();
        else view.goTo({center: VIEWS[name].center, zoom: VIEWS[name].zoom}, {duration: 600}).catch(() => {});
      }
    }).catch(() => {
      $('ai-all').checked = current === 'bcn';
      $('ai-summary').textContent = `The ${name === 'bcn' ? 'Barcelona-wide' : 'Poblenou'} estimates could not be loaded.`;
    }).finally(() => { $('ai-all').disabled = false; });
  }

  function initMap() {
    window.require(['esri/Map', 'esri/Basemap', 'esri/views/MapView', 'esri/layers/VectorTileLayer', 'esri/layers/GraphicsLayer',
                    'esri/layers/FeatureLayer', 'esri/Graphic'],
      (EsriMap, Basemap, MapView, VectorTileLayer, GraphicsLayer, FeatureLayer, Graphic) => {
        mods = {FeatureLayer, Graphic};
        // the same ground and street names as the studied-buildings map (Esri Light Gray Canvas Base and Reference)
        const ground = new VectorTileLayer({portalItem: {id: '291da5eab3a0412593b66d384379f89f'}});
        const names = new VectorTileLayer({portalItem: {id: '1768e8369a214dfab4e2167d5c5f2454'}});
        const map = new EsriMap({basemap: new Basemap({baseLayers: [ground], referenceLayers: [names]})});
        studiedLayer = new GraphicsLayer({title: 'Studied buildings'});
        selectedLayer = new GraphicsLayer({title: 'Selected building'});   // stays last: switchTo() adds under studiedLayer
        layers[current] = makeLayer(current);
        map.addMany([layers[current], studiedLayer, selectedLayer]);
        if (selected) markSelected(selected);
        view = new MapView({container: 'map', map, center: VIEWS[current].center, zoom: VIEWS[current].zoom,
                            constraints: {snapToZoom: false}, popupEnabled: false});
        view.ui.move('zoom', 'top-right');      // the top-left corner holds the page caption
        for (const s of studied) {
          studiedLayer.add(new Graphic({geometry: {type: 'point', longitude: s.lon, latitude: s.lat},
            symbol: {type: 'simple-marker', style: 'square', color: COLOR.studied, size: 13, outline: {color: '#4f6158', width: 2}},
            attributes: {id: s.id, kind: 'studied'}}));
        }
        const include = () => [layers[current], studiedLayer];
        view.on('click', ev => view.hitTest(ev, {include: include()}).then(res => {
          const g = res.results.find(r => r.graphic && r.graphic.attributes);
          if (!g) return;
          const gr = g.graphic;
          if (gr.isAggregate) { view.goTo({target: gr.geometry, zoom: view.zoom + 2}, {duration: 500}).catch(() => {}); return; }
          if (gr.attributes.kind === 'studied') { location.href = `index.html?building=${encodeURIComponent(gr.attributes.id)}`; return; }
          const b = sets[current].byId.get(gr.attributes.id);
          if (b) show(b);
        }));
        view.on('pointer-move', ev => view.hitTest(ev, {include: include()}).then(res => {
          view.container.style.cursor = res.results.length ? 'pointer' : '';
        }));
      });
  }

  function fail(msg) { $('map-fallback').hidden = false; $('map-fallback').querySelector('span').textContent = msg; }

  $('ai-select').addEventListener('change', () => {
    const b = sets[current] && sets[current].byId.get($('ai-select').value);
    if (b) { show(b); if (view) view.goTo({center: [b.lon, b.lat], zoom: 17}, {duration: 600}).catch(() => {}); }
    else clearSelected();
  });

  // the learning-curve chart, opened over the map
  function curve(open) {
    $('ai-curve-pop').hidden = !open;
    $('ai-curve-open').setAttribute('aria-expanded', String(open));
    $(open ? 'ai-curve-close' : 'ai-curve-open').focus();
  }
  $('ai-curve-open').addEventListener('click', () => curve($('ai-curve-pop').hidden));
  $('ai-curve-close').addEventListener('click', () => curve(false));
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && !$('ai-curve-pop').hidden) curve(false); });

  $('ai-all').addEventListener('change', () => switchTo($('ai-all').checked ? 'bcn' : 'poblenou'));
  $('ai-district').addEventListener('change', setDistrictFilter);
  $('ai-search').addEventListener('input', () => { if (sets[current]) fillSelect(); });

  fetch('data/ai_bulk_check.json').then(r => r.ok ? r.json() : null).then(c => { if (c) bulkCheck(c); }).catch(() => {});

  Promise.all([load('poblenou'),
               fetch('data/buildings.json').then(r => r.ok ? r.json() : {buildings: []}).catch(() => ({buildings: []}))])
    .then(([s, st]) => {
      studied = st.buildings.filter(b => b.lat != null && b.lon != null);
      fill(s.data);
      if (s.data.accuracy) accuracy(s.data.accuracy);
      if (window.require) initMap();
      else {
        $('arcgis-script').addEventListener('load', initMap, {once: true});
        window.setTimeout(() => { if (!window.require) fail('The map service could not start. You can still pick a building from the list.'); }, 8000);
      }
    })
    .catch(() => { $('ai-summary').textContent = 'The AI estimates could not be loaded. Open the page through a web server (see README).'; });
})();
