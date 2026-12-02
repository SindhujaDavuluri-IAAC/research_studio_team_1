/* Local read-only owner interface. A160 is the only connected study. */
(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const tabs = [...document.querySelectorAll('[data-view]')];
  const a160 = [2.1932134113514765, 41.399077786613745];
  const centre = [2.1734, 41.3925];
  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  let map = null, marker = null, selected = false, roofGeo = null;

  function showView(name, focus = false) {
    tabs.forEach(tab => {
      const active = tab.dataset.view === name;
      tab.setAttribute('aria-selected', String(active));
      tab.tabIndex = active ? 0 : -1;
      $(`view-${tab.dataset.view}`).hidden = !active;
      if (active && focus) tab.focus();
    });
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
  $('office-search').addEventListener('input', event => {
    const text = event.target.value.trim().normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
    const match = !text || 'a160 carrer dels almogavers 160 barcelona office'.includes(text);
    $('select-a160').hidden = !match;
    $('no-results').hidden = match;
  });
  function setSelected(value) {
    selected = value;
    $('welcome').hidden = value;
    $('study').hidden = !value;
    $('map-caption').textContent = value ? 'A160 · POBLENOU' : 'EXPLORE THE CITY';
    if (marker) marker.getElement().hidden = !value;
    if (map) map.flyTo({center: value ? a160 : centre, zoom: value ? 17.1 : 13.3,
      pitch: value ? 55 : 45, bearing: value ? -18 : -10, duration: reducedMotion ? 0 : 1600});
    if (value) {
      showView('roof');
      loadRoof();
      loadNeighbours();
      $('change-building').focus({preventScroll:true});
    } else {
      $('office-search').focus({preventScroll:true});
    }
  }
  $('select-a160').addEventListener('click', () => setSelected(true));
  $('change-building').addEventListener('click', () => setSelected(false));
  $('recenter').addEventListener('click', () => {
    if (map) map.flyTo({center:selected ? a160 : centre, zoom:selected ? 17.1 : 13.3, duration:reducedMotion ? 0 : 1000});
  });

  function addRoofLayers() {
    if (!map || !map.isStyleLoaded() || !roofGeo || map.getSource('a160-study')) return;
    map.addSource('a160-study', {type:'geojson', data:roofGeo});
    map.addLayer({id:'a160-footprint', type:'line', source:'a160-study', paint:{'line-color':'#edb84c','line-width':3}});
  }
  async function loadRoof() {
    $('capacity').textContent = '—';
    $('panels').textContent = '—';
    try {
      const [dataResponse, mapResponse] = await Promise.all([
        fetch('/api/roof/A160/scenarios'),
        fetch('/api/roof/A160/map?assessment=additional&scenario=base')
      ]);
      if (!dataResponse.ok || !mapResponse.ok) throw new Error('Data unavailable');
      const [data, geometry] = await Promise.all([dataResponse.json(), mapResponse.json()]);
      const roof = data.assessments?.additional?.scenarios?.find(row => row.scenario === 'base');
      if (!roof || !Number.isFinite(roof.estimated_kwp) || !Number.isInteger(roof.panel_count)) throw new Error('No reviewed scenario');
      $('capacity').textContent = roof.estimated_kwp.toLocaleString('en-GB', {maximumFractionDigits:2});
      $('panels').textContent = String(roof.panel_count);
      $('capacity-foot').textContent = 'Hypothetical · excludes existing panels';
      if (geometry.state === 'available' && geometry.layers?.footprint) {
        roofGeo = geometry.layers.footprint;
        addRoofLayers();
      }
    } catch (error) {
      $('capacity-foot').textContent = 'Rooftop study is unavailable';
    }
  }
  async function loadNeighbours() {
    const list = $('neighbour-list');
    try {
      const response = await fetch('/api/case-study/buildings');
      if (!response.ok) throw new Error('Unavailable');
      const data = await response.json();
      if (data.state !== 'available' || !Array.isArray(data.buildings)) throw new Error('Unavailable');
      const candidates = data.buildings.filter(building => !building.is_host);
      if (!candidates.length) throw new Error('Unavailable');
      list.replaceChildren();
      const icons = {Education:'▤', Residential:'⌂', Hospitality:'▥'};
      candidates.forEach(building => {
        const row = document.createElement('div'); row.className = 'neighbour-row';
        const icon = document.createElement('span'); icon.className = 'neighbour-icon';
        icon.textContent = icons[building.building_use] || '▧'; icon.setAttribute('aria-hidden', 'true');
        const content = document.createElement('div');
        const title = document.createElement('strong'); title.textContent = building.building_name;
        const subtitle = document.createElement('small');
        subtitle.textContent = `${building.building_use} · ${building.address}`;
        content.append(title, subtitle); row.append(icon, content); list.append(row);
      });
    } catch (error) {
      list.textContent = 'Case-study building details are currently unavailable.';
    }
  }
  function initMap() {
    if (!window.maplibregl) { $('map-fallback').hidden = false; return; }
    try {
      map = new maplibregl.Map({container:'map', style:'https://tiles.openfreemap.org/styles/bright',
        center:selected ? a160 : centre, zoom:selected ? 17.1 : 13.3,
        pitch:selected ? 55 : 45, bearing:selected ? -18 : -10, attributionControl:true});
      map.on('load', () => {
        try {
          const label = map.getStyle().layers.find(layer => layer.type === 'symbol' && layer.layout?.['text-field']);
          map.addSource('osm-buildings', {type:'vector', url:'https://tiles.openfreemap.org/planet'});
          map.addLayer({id:'osm-buildings-3d',source:'osm-buildings','source-layer':'building',type:'fill-extrusion',minzoom:15,
            filter:['!=',['get','hide_3d'],true],paint:{'fill-extrusion-color':'#d9e2d9',
              'fill-extrusion-height':['coalesce',['get','render_height'],0],
              'fill-extrusion-base':['coalesce',['get','render_min_height'],0], 'fill-extrusion-opacity':0.9}}, label?.id);
          addRoofLayers();
        } catch (error) { /* Map remains usable if 3D geometry is unavailable. */ }
      });
      const pin = document.createElement('button');
      pin.className = 'map-pin'; pin.type = 'button'; pin.hidden = true;
      pin.setAttribute('aria-label','A160 research example');
      pin.addEventListener('click', () => setSelected(true));
      marker = new maplibregl.Marker({element:pin}).setLngLat(a160).addTo(map);
      pin.hidden = !selected;
      window.setTimeout(() => { if (!map.loaded()) $('map-fallback').hidden = false; }, 12000);
      map.on('load', () => { $('map-fallback').hidden = true; });
    } catch (error) { $('map-fallback').hidden = false; }
  }
  if (window.maplibregl) initMap();
  else {
    const script = $('maplibre-script');
    script.addEventListener('load', initMap, {once:true});
    script.addEventListener('error', () => { $('map-fallback').hidden = false; }, {once:true});
    window.setTimeout(() => { if (!window.maplibregl) $('map-fallback').hidden = false; }, 8000);
  }
})();
