// Sharing tab radar (6 Dec 2026). Opening the Sharing tab turns the map top-down on the host and plays a 5-second
// neighbour scan. The neighbours are the ones the pipeline already chose (case data, read in owner.js radarData());
// the scan only animates revealing them, nothing is searched or worked out here.
//   SharingRadar.show(opts)  draws the overlay in #map: rings (100 m active, 500 m locked), locked 1 km / 2 km chips,
//                            the host, then the sweep (first opening per building in a session) or the end state
//   SharingRadar.hide()      removes it (leaving the Sharing tab)
//   SharingRadar.scanning()  true while the beam turns
//   SharingRadar.range(opts) the Investment map (10 Dec 2026): the range circle alone, the same one the scan draws
//   SharingRadar.hideRange() removes it
// Every position is projected with the map's own toScreen() on each frame, so the overlay stays on the map while
// it is panned or zoomed, and fits the smaller map when the spare-solar chart is open.
(function () {
  const NS = 'http://www.w3.org/2000/svg';
  const SCAN_MS = 5000, PULSE_MS = 700, FADE_MS = 600, TRAIL_DEG = 55;
  const GREEN = '#173e34', GLOW = '#7fc8a4', HOST = '#a7192b', GUEST = '#ed7c83', OTHER = '#6d8b74';
  const played = new Set();
  let st = null;

  const svgEl = (tag, attrs, parent) => {
    const e = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs || {})) e.setAttribute(k, v);
    if (parent) parent.append(e);
    return e;
  };
  const el = (tag, attrs, parent) => {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (k === 'text') e.textContent = v; else if (k === 'class') e.className = v; else e.setAttribute(k, v);
    }
    if (parent) parent.append(e);
    return e;
  };
  // a point `m` metres from the host along `deg` (clockwise from north); flat-earth is exact enough within 500 m
  const offset = ([lon, lat], m, deg) => {
    const t = deg * Math.PI / 180;
    return [lon + m * Math.sin(t) / (111320 * Math.cos(lat * Math.PI / 180)), lat + m * Math.cos(t) / 110574];
  };
  const bearing = ([lon0, lat0], [lon, lat]) =>
    (Math.atan2((lon - lon0) * Math.cos(lat0 * Math.PI / 180), lat - lat0) * 180 / Math.PI + 360) % 360;

  // on-screen position of a [lon, lat]; null when it is behind the camera (a tilted view zoomed in close)
  function screen(lonlat, on = st) {
    const cam = on.view.camera, at = cam && cam.position;
    if (at && cam.tilt > 1) {
      const h = cam.heading * Math.PI / 180, t = cam.tilt * Math.PI / 180;
      const x = (lonlat[0] - at.longitude) * 111320 * Math.cos(lonlat[1] * Math.PI / 180), y = (lonlat[1] - at.latitude) * 110574;
      if (x * Math.sin(h) * Math.sin(t) + y * Math.cos(h) * Math.sin(t) + at.z * Math.cos(t) < 1) return null;
    }
    const p = on.view.toScreen(new on.Point({longitude: lonlat[0], latitude: lonlat[1], spatialReference: {wkid: 4326}}));
    return p && Number.isFinite(p.x) && Number.isFinite(p.y) ? [p.x, p.y] : null;
  }
  const path = pts => pts.length ? 'M' + pts.map(p => p.join(',')).join('L') : '';
  // 9 Dec 2026 (Daria): the inner ring is drawn at 150 m and dashed (graphics only: the neighbours are still searched
  // within 100 m edge to edge). From 9 Dec 2026 (Daria's choice) the page's words say 150 m too. Its class stays
  // radar-ring-100 / data-ring 100 for the tests.
  const RING_M = 150;
  const ring = m => { const pts = []; for (let a = 0; a <= 360; a += 7.5) { const s = screen(offset(st.host, m, a)); if (s) pts.push(s); } return pts; };
  // the range circle and its label: one drawing for the Sharing map (in the scan) and the Investment map (range())
  function rangeCircle(parent) {
    const path = svgEl('path', {class: 'radar-ring radar-ring-100', 'data-ring': '100'}, parent);
    const label = svgEl('text', {class: 'radar-ring-label'}, parent);
    label.textContent = `${RING_M} m`;
    return {path, label};
  }
  function drawRange(circle, on) {
    let d = '', gap = true;
    for (let a = 0; a <= 360; a += 7.5) {
      const q = screen(offset(on.host, RING_M, a), on);
      if (q) d += `${gap ? 'M' : 'L'}${q.join(',')}`;
      gap = !q;
    }
    circle.path.setAttribute('d', d);
    const north = screen(offset(on.host, RING_M, 0), on);
    circle.label.style.display = north ? '' : 'none';
    if (north) { circle.label.setAttribute('x', north[0] + 5); circle.label.setAttribute('y', north[1] - 5); }
  }

  function build(opts) {
    const host = opts.container;
    const root = el('div', {id: 'radar-overlay', class: 'radar-overlay', 'data-building': opts.buildingId, 'data-state': 'scanning',
      role: 'group', 'aria-label': `Neighbour scan around the host, ${RING_M} m range`}, host);
    const svg = svgEl('svg', {class: 'radar-svg', 'aria-hidden': 'true'}, root);
    const g = {};
    for (const k of ['rings', 'beam', 'dots', 'host']) g[k] = svgEl('g', {class: `radar-${k}`}, svg);
    // rings: the inner ring (RING_M, dashed, owner.css), 500 m dashed and locked; a wide invisible stroke carries the
    // 500 m tooltip
    const circle = rangeCircle(g.rings);
    const r500 = svgEl('path', {class: 'radar-ring radar-ring-500 locked', 'data-ring': '500'}, g.rings);
    const hit = svgEl('path', {class: 'radar-ring-hit', 'data-ring': '500-hit'}, g.rings);
    svgEl('title', {}, hit).textContent = `500 m (locked): ${opts.lockNote}`;
    const l500 = svgEl('text', {class: 'radar-ring-label locked'}, g.rings); l500.textContent = '\u{1F512} 500 m';
    svgEl('title', {}, l500).textContent = `500 m (locked): ${opts.lockNote}`;
    // the sweep: a soft wedge made of slices that fade towards the trailing edge, and a bright leading edge
    svgEl('defs', {}, svg).innerHTML = `<radialGradient id="radar-glow"><stop offset="0" stop-color="${GLOW}" stop-opacity=".9"/><stop offset="1" stop-color="${GLOW}" stop-opacity=".35"/></radialGradient>`;
    const slices = Array.from({length: 11}, (_, i) => svgEl('path', {class: 'radar-slice', fill: 'url(#radar-glow)', opacity: String((1 - i / 11) * 0.85)}, g.beam));
    const edge = svgEl('path', {class: 'radar-edge', stroke: GLOW}, g.beam);
    // neighbours: top partners in the guest colour, the other eligible buildings within 100 m as small dots
    const dots = opts.partners.map(p => ({...p, kind: 'partner'})).concat(opts.others.map(p => ({...p, kind: 'other'})))
      .map(p => ({...p, deg: bearing(opts.host, [p.lon, p.lat]), at: null,
        pulse: svgEl('circle', {class: 'radar-pulse', fill: 'none', stroke: p.kind === 'partner' ? GUEST : OTHER, opacity: 0}, g.dots),
        dot: svgEl('circle', {class: `radar-dot radar-${p.kind}`, 'data-kind': p.kind, fill: p.kind === 'partner' ? GUEST : OTHER, opacity: 0}, g.dots)}));
    for (const d of dots) {
      d.title = svgEl('title', {}, d.dot);
      d.title.textContent = `${d.name || 'Building'}${d.kind === 'partner' ? ' · top partner' : ` · eligible, within ${RING_M} m`}${d.note ? ` · ${d.note}` : ''}`;
    }
    const hostDot = svgEl('circle', {class: 'radar-host', fill: HOST, r: 8}, g.host);
    svgEl('title', {}, hostDot).textContent = `${opts.hostName || 'Host'} · host`;
    // locked wider ranges: outside the 500 m frame, so chips on the edge (the view is not zoomed out to draw them)
    const chips = el('div', {class: 'radar-chips'}, root);
    for (const r of ['1 km', '2 km']) el('span', {class: 'radar-chip locked', tabindex: '0', 'data-range': r, title: opts.lockNote,
      'aria-label': `${r} (locked): ${opts.lockNote}`, text: `${r} \u{1F512}`}, chips);
    const panel = el('div', {class: 'radar-panel'}, root);
    const count = el('p', {id: 'radar-count', class: 'radar-count', 'aria-live': 'polite'}, panel);
    const status = el('p', {id: 'radar-status', class: 'radar-status'}, panel);
    const again = el('button', {type: 'button', id: 'radar-replay', class: 'radar-replay', text: 'Scan again'}, panel);
    again.hidden = true;
    again.addEventListener('click', () => start(true));
    return {root, circle, r500, hit, l500, slices, edge, dots, hostDot, count, status, again};
  }

  function draw(now) {
    if (!st) return;
    const {ui} = st;
    const c = screen(st.host);
    ui.root.classList.toggle('off-screen', !c);
    if (!c) return;
    const p500 = ring(500);
    drawRange(ui.circle, st);
    ui.r500.setAttribute('d', path(p500) + 'Z');
    ui.hit.setAttribute('d', path(p500) + 'Z');
    const n500 = screen(offset(st.host, 500, 18));
    if (n500) { ui.l500.setAttribute('x', n500[0] + 6); ui.l500.setAttribute('y', n500[1] + 4); }
    ui.hostDot.setAttribute('cx', c[0]); ui.hostDot.setAttribute('cy', c[1]);
    const t = st.t0 == null ? 1 : Math.max(0, Math.min(1, (now - st.t0) / SCAN_MS));
    const angle = t * 360;
    // beam
    if (st.scanning) {
      ui.slices.forEach((s, i) => {
        const a1 = angle - i * TRAIL_DEG / ui.slices.length, a0 = a1 - TRAIL_DEG / ui.slices.length - 0.5;
        const arc = [];
        for (let a = a0; a <= a1 + 1e-9; a += (a1 - a0) / 3) { const q = screen(offset(st.host, 500, a)); if (q) arc.push(q); }
        s.setAttribute('d', arc.length ? `M${c.join(',')}L${arc.map(q => q.join(',')).join('L')}Z` : '');
      });
      const tip = screen(offset(st.host, 500, angle));
      ui.edge.setAttribute('d', tip ? `M${c.join(',')}L${tip.join(',')}` : '');
    }
    // neighbours: revealed once the beam has passed them, with a short pulse
    let shown = 0;
    for (const d of st.ui.dots) {
      if (d.at == null && (!st.scanning || angle >= d.deg)) d.at = st.scanning ? now : -Infinity;
      const q = screen([d.lon, d.lat]);
      const r = d.kind === 'partner' ? 7 : 3.2;
      if (!q || d.at == null) { d.dot.setAttribute('opacity', 0); d.pulse.setAttribute('opacity', 0); continue; }
      shown++;
      const age = now - d.at;
      d.dot.setAttribute('cx', q[0]); d.dot.setAttribute('cy', q[1]); d.dot.setAttribute('r', r);
      d.dot.setAttribute('opacity', Math.min(1, age / 250));
      d.pulse.setAttribute('cx', q[0]); d.pulse.setAttribute('cy', q[1]);
      const k = age / PULSE_MS;
      d.pulse.setAttribute('r', r + 16 * Math.min(1, k));
      d.pulse.setAttribute('opacity', k < 1 ? (1 - k) * 0.9 : 0);
    }
    if (st.scanning) {
      // buildings counted by the pipeline but without a published position are counted as the beam turns
      const n = Math.min(st.opts.eligible, shown + Math.round(st.opts.unpositioned * t));
      ui.count.textContent = `Scanning… ${n.toLocaleString('en-GB')} building${n === 1 ? '' : 's'} found`;
      if (t >= 1) finish(true);
    }
  }

  function loop(now) {
    if (!st) return;
    draw(now);
    st.raf = requestAnimationFrame(loop);
  }

  function finish(animate) {
    st.scanning = false;
    st.ui.root.dataset.state = 'done';
    st.ui.root.classList.toggle('fade', !!animate);
    st.ui.count.textContent = st.opts.endText;
    st.ui.status.textContent = st.opts.status || '';
    st.ui.status.hidden = !st.opts.status;
    st.ui.again.hidden = false;
    played.add(st.opts.buildingId);
    st.opts.onEnd && st.opts.onEnd(animate);
  }

  function start(force) {
    if (!st) return;
    const first = force || !played.has(st.opts.buildingId);
    st.ui.dots.forEach(d => { d.at = null; });
    st.ui.again.hidden = true;
    st.ui.status.hidden = true;
    st.ui.root.classList.remove('fade');
    if (!first || st.opts.reducedMotion) {          // switching back, or reduced motion: the end state at once
      st.t0 = null; st.scanning = false;
      st.ui.root.dataset.state = 'done';
      draw(performance.now());
      finish(false);
      return;
    }
    st.ui.root.dataset.state = 'scanning';
    st.scanning = true;
    played.add(st.opts.buildingId);                // leaving mid-scan still counts as the first opening
    st.opts.onStart && st.opts.onStart();
    st.ui.count.textContent = 'Scanning… 0 buildings found';
    const go = () => { if (st) st.t0 = performance.now(); };
    st.t0 = Infinity;                                // hold the beam at north until the camera has arrived
    Promise.resolve(st.opts.ready).catch(() => {}).then(go);
  }

  function show(opts) {
    hide();
    if (!opts || !opts.view || !opts.Point || !opts.container) return;
    st = {opts, view: opts.view, Point: opts.Point, host: opts.host, scanning: false, t0: null};
    st.ui = build(opts);
    mark(opts.removed || []);
    start(false);
    st.raf = requestAnimationFrame(loop);
  }

  // partners the owner removed (owner.js, 7 Dec 2026): grey, and "removed" in the tooltip
  function mark(ids) {
    if (!st) return;
    for (const d of st.ui.dots) {
      if (d.kind !== 'partner' || !d.id) continue;
      const gone = ids.includes(d.id);
      d.dot.setAttribute('fill', gone ? '#a3a3a3' : GUEST);
      d.dot.classList.toggle('radar-removed', gone);
      d.title.textContent = `${d.name || 'Building'} · top partner${gone ? ' · removed' : ''}`;
    }
  }

  function hide() {
    if (!st) return;
    cancelAnimationFrame(st.raf);
    if (st.scanning) { st.scanning = false; st.opts.onEnd && st.opts.onEnd(false); }   // left mid-scan: put the layers back
    st.ui.root.remove();
    st = null;
  }

  // the Investment map's range circle: {view, Point, container, host: [lon, lat]}. Calling it again for the same host
  // keeps the circle that is there
  let rg = null;
  function range(opts) {
    if (!opts || !opts.view || !opts.Point || !opts.container) return;
    if (rg && rg.host.join() === opts.host.join()) return;
    hideRange();
    const root = el('div', {id: 'range-overlay', class: 'radar-overlay range-overlay'}, opts.container);
    rg = {view: opts.view, Point: opts.Point, host: opts.host, root,
      circle: rangeCircle(svgEl('svg', {class: 'radar-svg', role: 'img', 'aria-label': `${RING_M} m range around the host`}, root))};
    const turn = () => { if (!rg) return; drawRange(rg.circle, rg); rg.raf = requestAnimationFrame(turn); };
    turn();
  }
  function hideRange() {
    if (!rg) return;
    cancelAnimationFrame(rg.raf);
    rg.root.remove();
    rg = null;
  }

  window.SharingRadar = {show, hide, mark, range, hideRange, scanning: () => !!(st && st.scanning), played: id => played.has(id), SCAN_MS};
})();
