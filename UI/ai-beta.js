// AI estimate (beta) page: one pin per roof in data/ai_estimates.json (coloured by the best option), the studied
// buildings as grey pins that open their page in index.html, a card per pin and the "How accurate is it?" panel.
(function () {
  'use strict';
  const $ = id => document.getElementById(id);
  // as --ai-a / --ai-b / --ai-studied in ai-beta.css. Checked in OKLab, normal and simulated colour-blind vision: every pair
  // at least 18 apart; studied pins are also squares with a dark outline, so they never rely on colour alone
  const COLOR = {A: '#d59c37', B: '#1b493b', studied: '#d3d9d5'};
  const OPTION_NAME = {A: 'A · Sell the surplus', B: 'B · Share with neighbours'};
  const KIND = {office: 'Office', school: 'School', sports: 'Sports centre'};
  const nf = new Intl.NumberFormat('en-GB');
  let data = null, studied = [], view = null, graphicsLayer = null;

  const num = v => v == null ? '—' : nf.format(Math.round(v));
  const kwh = v => v == null ? '—' : (Math.abs(v) >= 10000 ? `${nf.format(Math.round(v / 1000))} MWh` : `${nf.format(Math.round(v))} kWh`);
  const eur = v => v == null ? '—' : `${v < 0 ? '−' : ''}€${nf.format(Math.abs(Math.round(v)))}`;
  const pct = v => v == null ? '—' : `${Math.round(v * 100)}%`;
  const range = (r, f) => `range ${f(r.low)} – ${f(r.high)}`;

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

  // how the neighbours were found: a search within 100 m, or the median of the studied buildings' searches
  const NEIGHBOURS_ESTIMATED = 'Neighbours estimated, not searched';
  const NEIGHBOURS_LOCAL = 'Neighbours found from Catastro bulk data';
  const guestsText = b => b.guests === 'estimated' ? NEIGHBOURS_ESTIMATED
    : b.guests === 'searched_local' ? `${NEIGHBOURS_LOCAL}: ${b.guest_count} possible partners within 100 m`
    : `${b.guests} possible partners within 100 m`;

  function show(b) {
    $('ai-card').hidden = false;
    $('ai-name').textContent = b.name;
    $('ai-sub').textContent = `Estimated as ${(KIND[b.kind] || b.kind).toLowerCase()} · Catastro use: ${b.catastro_use} · roof footprint ${num(b.footprint_m2)} m² · ${guestsText(b)} · Catastro ${b.id}`;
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

  const roofs = n => `${n} roof${n === 1 ? '' : 's'}`;

  function fill(d) {
    data = d;
    const t = d.trained_on, n = d.buildings.length;
    const nA = d.buildings.filter(b => b.recommended === 'A').length;
    const nEst = d.buildings.filter(b => b.guests === 'estimated').length;
    const nLocal = d.buildings.filter(b => b.guests === 'searched_local').length;
    $('ai-summary').textContent = `${n} roofs of at least 400 m² with a non-residential main use. Best option: A for ${nA}, B for ${n - nA}. Grey squares are the buildings we studied in full.`
      + (nLocal ? ` For ${roofs(nLocal)} the neighbours were found from Catastro's bulk data.` : '')
      + (nEst ? ` For ${roofs(nEst)} the neighbours were estimated, not searched (Catastro limited our requests); ${nEst === 1 ? 'it is' : 'they are'} taken as offices.` : '');
    $('ai-footer').textContent = `Trained on ${nf.format(t.real_runs)} runs of ${t.real_buildings} studied buildings and ${nf.format(t.variants)} simulated variants. Instant estimate, not a study. Run the full study to confirm.`;
    $('ai-version').textContent = `MODEL ${d.model_version} · ${d.made}`;
    const sel = $('ai-select');
    for (const b of d.buildings) {
      const o = document.createElement('option');
      o.value = b.id; o.textContent = `${b.name} · ${num(b.footprint_m2)} m² · ${b.recommended}`;
      sel.appendChild(o);
    }
    sel.addEventListener('change', () => {
      const b = d.buildings.find(x => x.id === sel.value);
      if (b) { show(b); if (view) view.goTo({center: [b.lon, b.lat], zoom: 17}, {duration: 600}).catch(() => {}); }
    });
    if (d.accuracy) accuracy(d.accuracy);
    if (d.catastro_download) $('ai-source').textContent = `Building data: Dirección General del Catastro, INSPIRE download service (ATOM), downloaded ${d.catastro_download}.`;
  }

  function initMap() {
    window.require(['esri/Map', 'esri/Basemap', 'esri/views/MapView', 'esri/layers/VectorTileLayer', 'esri/layers/GraphicsLayer', 'esri/Graphic'],
      (EsriMap, Basemap, MapView, VectorTileLayer, GraphicsLayer, Graphic) => {
        // the same ground and street names as the studied-buildings map (Esri Light Gray Canvas Base and Reference)
        const ground = new VectorTileLayer({portalItem: {id: '291da5eab3a0412593b66d384379f89f'}});
        const names = new VectorTileLayer({portalItem: {id: '1768e8369a214dfab4e2167d5c5f2454'}});
        const map = new EsriMap({basemap: new Basemap({baseLayers: [ground], referenceLayers: [names]})});
        graphicsLayer = new GraphicsLayer();
        map.add(graphicsLayer);
        view = new MapView({container: 'map', map, center: [2.2, 41.402], zoom: 15, constraints: {snapToZoom: false},
                            popupEnabled: false});
        view.ui.move('zoom', 'top-right');      // the top-left corner holds the page caption
        const pin = (b, color, size, kind) => new Graphic({
          geometry: {type: 'point', longitude: b.lon, latitude: b.lat},
          symbol: kind === 'studied'
            ? {type: 'simple-marker', style: 'square', color, size, outline: {color: '#4f6158', width: 2}}
            : {type: 'simple-marker', style: 'circle', color, size, outline: {color: '#ffffff', width: 1.5}},
          attributes: {id: b.id, kind}});
        // bigger roofs get slightly bigger pins (8-16 px)
        const maxFp = Math.max(...data.buildings.map(b => b.footprint_m2), 1);
        for (const b of data.buildings) {
          graphicsLayer.add(pin(b, COLOR[b.recommended] || COLOR.A, 8 + 8 * Math.sqrt(b.footprint_m2 / maxFp), 'ai'));
        }
        for (const s of studied) graphicsLayer.add(pin(s, COLOR.studied, 13, 'studied'));
        view.on('click', ev => view.hitTest(ev, {include: graphicsLayer}).then(res => {
          const g = res.results.find(r => r.graphic && r.graphic.attributes);
          if (!g) return;
          const {id, kind} = g.graphic.attributes;
          if (kind === 'studied') { location.href = `index.html?building=${encodeURIComponent(id)}`; return; }
          const b = data.buildings.find(x => x.id === id);
          if (b) show(b);
        }));
        view.on('pointer-move', ev => view.hitTest(ev, {include: graphicsLayer}).then(res => {
          view.container.style.cursor = res.results.length ? 'pointer' : '';
        }));
      });
  }

  function fail(msg) { $('map-fallback').hidden = false; $('map-fallback').querySelector('span').textContent = msg; }

  Promise.all([fetch('data/ai_estimates.json').then(r => { if (!r.ok) throw new Error('ai_estimates'); return r.json(); }),
               fetch('data/buildings.json').then(r => r.ok ? r.json() : {buildings: []}).catch(() => ({buildings: []}))])
    .then(([d, s]) => {
      studied = s.buildings.filter(b => b.lat != null && b.lon != null);
      fill(d);
      if (window.require) initMap();
      else {
        $('arcgis-script').addEventListener('load', initMap, {once: true});
        window.setTimeout(() => { if (!window.require) fail('The map service could not start. You can still pick a building from the list.'); }, 8000);
      }
    })
    .catch(() => { $('ai-summary').textContent = 'The AI estimates could not be loaded. Open the page through a web server (see README).'; });
})();
