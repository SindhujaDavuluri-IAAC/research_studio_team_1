/* One focused workspace. Case-study findings come from the read-only local API. */
(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const tabs = [...document.querySelectorAll('[data-topic]')];
  function showTopic(name, focus = false) {
    tabs.forEach(tab => {
      const selected = tab.dataset.topic === name;
      tab.setAttribute('aria-selected', String(selected));
      tab.tabIndex = selected ? 0 : -1;
      $(`topic-${tab.dataset.topic}`).hidden = !selected;
      if (selected && focus) tab.focus();
    });
  }
  tabs.forEach((tab, index) => {
    tab.addEventListener('click', () => showTopic(tab.dataset.topic));
    tab.addEventListener('keydown', event => {
      if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
      event.preventDefault();
      const next = event.key === 'Home' ? 0 : event.key === 'End' ? tabs.length - 1 :
        (index + (event.key === 'ArrowRight' ? 1 : -1) + tabs.length) % tabs.length;
      showTopic(tabs[next].dataset.topic, true);
    });
  });
  const toggle = document.querySelector('.address-toggle');
  toggle.addEventListener('click', () => {
    const expanded = toggle.getAttribute('aria-expanded') !== 'true';
    toggle.setAttribute('aria-expanded', String(expanded));
    $('address-panel').hidden = !expanded;
    if (expanded) $('address').focus();
  });
  $('address-form').addEventListener('submit', event => {
    event.preventDefault();
    const value = $('address').value.trim();
    if (!value) return;
    const url = new URL('https://www.openstreetmap.org/search');
    url.searchParams.set('query', `${value}, Barcelona, Spain`);
    window.open(url.toString(), '_blank', 'noopener,noreferrer');
  });
  function drawMap(result) {
    const svg = $('roof-map-focus');
    svg.setAttribute('viewBox', window.matchMedia('(max-width: 600px)').matches ? '120 30 520 410' : '0 0 760 470');
    const footprint = result.layers?.footprint?.features || [];
    const panels = result.layers?.panels?.features || [];
    const points = [];
    function collect(c) { if (typeof c[0] === 'number') points.push(c); else c.forEach(collect); }
    footprint.forEach(f => collect(f.geometry.coordinates));
    if (!points.length) throw Error('No footprint');
    const latitude = points.reduce((s,p)=>s+p[1],0)/points.length;
    const factor = Math.cos(latitude*Math.PI/180);
    const xs=points.map(p=>p[0]*factor), ys=points.map(p=>p[1]);
    const minX=Math.min(...xs), maxX=Math.max(...xs), minY=Math.min(...ys), maxY=Math.max(...ys);
    const scale=Math.min(570/(maxX-minX),350/(maxY-minY));
    const offsetX=380-(minX+maxX)/2*scale, offsetY=235+(minY+maxY)/2*scale;
    function project(point){return `${(point[0]*factor*scale+offsetX).toFixed(2)},${(offsetY-point[1]*scale).toFixed(2)}`;}
    function rings(geometry) {return geometry.type==='Polygon' ? geometry.coordinates : geometry.type==='MultiPolygon' ? geometry.coordinates.flat() : [];}
    svg.replaceChildren();
    const ns='http://www.w3.org/2000/svg';
    function layer(features, fill, stroke, width) {
      features.forEach(feature => {
        const path=document.createElementNS(ns,'path');
        path.setAttribute('d',rings(feature.geometry).map(r=>`M${r.map(project).join(' L')} Z`).join(' '));
        path.setAttribute('fill',fill);path.setAttribute('stroke',stroke);path.setAttribute('stroke-width',width);
        path.setAttribute('fill-rule','evenodd');svg.append(path);
      });
    }
    layer(footprint,'#cad9cc','#5b7968','1.6');
    layer(panels,'#456f76','#e4f0e9','0.7');
  }
  let latest = 0;
  async function loadRoof() {
    const request = ++latest, assessment=$('assessment').value, scenario=$('scenario').value;
    $('capacity').textContent='—';$('panel-count').textContent='—';
    $('capacity-description').textContent='Loading the A160 example.';
    try {
      const [scenarioResponse,mapResponse]=await Promise.all([
        fetch('/api/roof/A160/scenarios'),
        fetch(`/api/roof/A160/map?assessment=${encodeURIComponent(assessment)}&scenario=${encodeURIComponent(scenario)}`)
      ]);
      if (!scenarioResponse.ok || !mapResponse.ok) throw Error('Source unavailable');
      const [data,map]=await Promise.all([scenarioResponse.json(),mapResponse.json()]);
      if (request!==latest) return;
      const row=data.assessments?.[assessment]?.scenarios?.find(item=>item.scenario===scenario);
      if (!row || map.state!=='available') throw Error('Source unavailable');
      drawMap(map);
      $('capacity').textContent=Number(row.estimated_kwp).toFixed(2);
      $('panel-count').textContent=String(row.panel_count);
      $('capacity-description').textContent=assessment==='retrospective'
        ? 'Hypothetical retrospective roof potential in the A160 example.'
        : 'Hypothetical additional capacity after existing panels are excluded.';
      $('roof-note').textContent=assessment==='retrospective'
        ? 'This is a hypothetical layout, not the existing installation. kWp is rated peak power.'
        : 'This is a preliminary additional layout; roof access and structure need review.';
    } catch (error) {
      if (request!==latest) return;
      $('roof-map-focus').replaceChildren();$('capacity-description').textContent='Roof evidence is unavailable. Please try again later.';
    }
  }
  $('assessment').addEventListener('change',loadRoof);
  $('scenario').addEventListener('change',loadRoof);
  loadRoof();
})();
