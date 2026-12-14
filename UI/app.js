/* Rooftops (Re)Powered website. Reads data/site_data.json (written by
   pipeline/step09_publish_report/export_site_data.py) and draws every section.
   No modelling happens here except the guest-discount slider, which uses the same
   formula as step 08 (owner_total_at_discount). Charts are plain SVG. */
(function () {
  "use strict";
  const NS = "http://www.w3.org/2000/svg";
  const $ = (id) => document.getElementById(id);
  const fmt = (v, d = 0) => (v == null || Number.isNaN(v) ? "–" : Number(v).toLocaleString("en-GB", { minimumFractionDigits: d, maximumFractionDigits: d }));
  const pct = (v) => fmt(v * 100) + "%";
  const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

  function el(tag, attrs = {}, parent) {
    const svg = ["svg", "g", "line", "rect", "path", "text", "circle", "polyline", "image", "defs", "pattern", "clipPath"].includes(tag);
    const e = svg ? document.createElementNS(NS, tag) : document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (k === "text") e.textContent = v;
      else if (k === "style") e.setAttribute("style", v);
      else e.setAttribute(k, v);
    }
    if (parent) parent.appendChild(e);
    return e;
  }

  function chip(f) {
    const c = el("span", { class: "chip", "data-kind": f.kind, title: f.note || "" });
    c.textContent = f.kind + " · " + f.src;
    return c;
  }

  // ---- tooltip -------------------------------------------------------------
  const tip = $("tip");
  function showTip(evt, title, rows) {
    tip.replaceChildren();
    el("div", { class: "t", text: title }, tip);
    for (const r of rows) {
      const row = el("div", { class: "r" }, tip);
      if (r.color) el("i", { style: "background:" + r.color }, row);
      el("b", { text: r.value }, row);
      el("span", { text: r.label }, row);
    }
    tip.hidden = false;
    const x = Math.min(evt.clientX + 14, window.innerWidth - tip.offsetWidth - 8);
    const y = Math.min(evt.clientY + 14, window.innerHeight - tip.offsetHeight - 8);
    tip.style.left = x + "px";
    tip.style.top = y + "px";
  }
  const hideTip = () => { tip.hidden = true; };

  // ---- chart helpers ---------------------------------------------------------
  // 14 Dec 2026 (phone): with fit, a chart shown narrower than 500 px gets a viewBox as wide as it is shown, so its
  // 11 px text stays 11 px (a 720-wide viewBox shrunk to 350 px made 5-8 px text). Charts whose code reads the width from
  // the frame (f.w, f.iw) only.
  const shownNarrow = (host) => { const w = host.getBoundingClientRect().width; return w && w < 500 && matchMedia("(max-width: 500px)").matches ? Math.floor(w) : 0; };   // phone screens only: desktop charts keep their size
  function frame(host, w, h, m, fit = false) {
    if (fit && shownNarrow(host)) w = shownNarrow(host);
    host.replaceChildren();
    const svg = el("svg", { class: "chart", viewBox: `0 0 ${w} ${h}`, role: "img" }, host);
    return { svg, w, h, m, iw: w - m.l - m.r, ih: h - m.t - m.b };
  }
  function niceMax(v) {
    if (v <= 0) return 1;
    const p = Math.pow(10, Math.floor(Math.log10(v)));
    for (const s of [1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10]) if (s * p >= v) return s * p;
    return 10 * p;
  }
  function yAxis(f, max, ticks, fmtTick, label) {
    // pick a tick count that gives round steps (e.g. 15 -> 3 ticks of 5)
    const round = (x) => { const p = Math.pow(10, Math.floor(Math.log10(x))); return [1, 2, 2.5, 5, 10].some((m) => Math.abs(x / p - m) < 1e-9); };
    ticks = [ticks, 5, 4, 3, 6, 2].find((t) => round(max / t)) || ticks;
    const g = el("g", { class: "grid" }, f.svg);
    for (let i = 0; i <= ticks; i++) {
      const v = (max / ticks) * i;
      const y = f.m.t + f.ih - (v / max) * f.ih;
      el("line", { x1: f.m.l, x2: f.m.l + f.iw, y1: y, y2: y }, g);
      el("text", { x: f.m.l - 6, y: y + 4, "text-anchor": "end", text: fmtTick(v) }, f.svg);
    }
    if (label) el("text", { x: f.m.l, y: f.m.t - 10, text: label }, f.svg);
  }
  function hourAxis(f, n) {
    const step = n > 24 || f.w < 500 ? 6 : 3;   // 14 Dec 2026 (phone): every 6 hours on narrow charts
    for (let h = 0; h <= n; h += step) {
      const x = f.m.l + (h / n) * f.iw;
      el("text", { x, y: f.h - 8, "text-anchor": "middle", text: String(h % 24).padStart(2, "0") + ":00" }, f.svg);
    }
  }
  function linePath(vals, f, max, n) {
    return vals.map((v, i) => `${i ? "L" : "M"}${(f.m.l + ((i + 0.5) / n) * f.iw).toFixed(1)},${(f.m.t + f.ih - (v / max) * f.ih).toFixed(1)}`).join("");
  }
  function legend(host, items) {
    host.replaceChildren();
    for (const it of items) {
      const s = el("span", {}, host);
      el("i", { class: it.line ? "line" : "", style: "background:" + it.color }, s);
      s.appendChild(document.createTextNode(it.label));
    }
  }
  function comparisonBars(host, rows, maxValue, suffix = "") {
    host.replaceChildren();
    for (const row of rows) {
      const line = el("div", { class: "comparison-row" }, host);
      el("span", { class: "comparison-label", text: row.label }, line);
      const track = el("span", { class: "comparison-track" }, line);
      const bar = el("i", { class: `comparison-bar ${row.kind || "model"}` }, track);
      const value = Number.isFinite(row.value) ? row.value : 0;
      bar.style.width = `${Math.max(0, Math.min(100, value / Math.max(1, maxValue) * 100))}%`;
      el("b", { class: "comparison-value", text: `${fmt(row.value)}${suffix}` }, line);
    }
  }
  // crosshair hover for hourly line/area charts
  function crosshair(f, n, title, rowsAt) {
    const hair = el("line", { y1: f.m.t, y2: f.m.t + f.ih, stroke: css("--ink-3"), "stroke-width": 1, opacity: 0 }, f.svg);
    const hit = el("rect", { x: f.m.l, y: f.m.t, width: f.iw, height: f.ih, fill: "transparent" }, f.svg);
    const move = (evt) => {
      const r = f.svg.getBoundingClientRect();
      const x = ((evt.clientX - r.left) / r.width) * f.w;
      const i = Math.max(0, Math.min(n - 1, Math.floor(((x - f.m.l) / f.iw) * n)));
      const cx = f.m.l + ((i + 0.5) / n) * f.iw;
      hair.setAttribute("x1", cx); hair.setAttribute("x2", cx); hair.setAttribute("opacity", 0.6);
      showTip(evt, title(i), rowsAt(i));
    };
    hit.addEventListener("pointermove", move);
    hit.addEventListener("pointerleave", () => { hideTip(); hair.setAttribute("opacity", 0); });
  }

  // ---- sections ---------------------------------------------------------------
  function overview(D) {
    const F = D.facts;
    // every warning says what is wrong AND what we need to look at or change
    const wbox = $("warnings");
    // 12 Dec 2026: chip "Limitation" (a known limit of the data) or "Check" (the team must confirm something); the
    // boxes come from Pipeline/examples/cep9_site_text.json via step 09. review: true marks a box still to confirm.
    // the boxes still to review sit together in one drop-down, so the limitations stay readable above them
    const toReview = (D.warnings || []).filter((w) => w.review);
    let reviewBox = null;
    if (toReview.length) {
      reviewBox = el("details", { class: "review-list" });
      el("summary", { text: `${toReview.length} CHECK boxes for the team to review (added ${toReview[0].date || ""})`.replace(" ()", "") }, reviewBox);
    }
    // 13 Dec 2026: every "Limitation" (not under review) in ONE box, a list with its "next" in a smaller line under it
    const limits = (D.warnings || []).filter((w) => w.chip === "Limitation" && !w.review);
    if (limits.length) {
      const box = el("div", { class: "banner banner-limitation limitations-box" }, wbox);
      el("b", { text: "Limitations" }, box);
      const ul = el("ul", {}, box);
      for (const w of limits) {
        const li = el("li", {}, ul);
        li.appendChild(document.createTextNode(w.text));
        const next = (w.next || "").replace(/^Limitation:\s*/, "");
        if (next) el("small", { text: next.charAt(0).toUpperCase() + next.slice(1) }, li);
      }
    }
    for (const w of D.warnings || []) {
      if (limits.includes(w)) continue;
      const kind = (w.chip || "Check").toLowerCase();
      const b = el("div", { class: "banner banner-" + kind, "data-review": w.review ? "true" : "false" }, w.review ? reviewBox : wbox);
      el("b", { text: w.chip || "Check" }, b);
      const t = el("span", {}, b);
      t.appendChild(document.createTextNode(w.text + " "));
      // a "next" that already starts with its own label ("Limitation: ...") is shown as it is
      if (w.where) {
        const d = el("details", { class: "banner-where" }, t);
        el("summary", { text: "Where each value comes from" }, d);
        el("p", { text: w.where }, d);
      }
      if (w.next) el("em", { class: "next", text: /^[A-Z][a-z]+:/.test(w.next) ? w.next : "Next: " + w.next }, t);
      if (w.review && w.date) el("small", { class: "banner-date", text: "Added for review " + w.date }, t);
    }
    if (reviewBox) wbox.appendChild(reviewBox);
    const stats = [
      ["Solar generated each year", F.solar_kwh, fmt(F.solar_kwh.v), "kWh"],
      ["Used by the host alone", F.host_self_share, pct(F.host_self_share.v), ""],
      ["Used with neighbours", F.shared_used_share, pct(F.shared_used_share.v), ""],
      ["Usable roof for panels", F.usable_m2, fmt(F.usable_m2.v), "m²"],
    ];
    const host = $("hero-stats");
    for (const [label, f, value, unit] of stats) {
      const s = el("div", { class: "stat" }, host);
      el("span", { class: "label", text: label }, s);
      const v = el("span", { class: "value", text: value }, s);
      if (unit) el("small", { text: unit }, v);
      s.appendChild(chip(f));
    }
  }

  function norm(t) { return String(t || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^a-z0-9 ]/g, " ").replace(/\s+/g, " ").trim(); }
  // an address reduced to its street words and numbers, to tell whether two spellings are the same address
  const ADDR_SKIP = new Set(["cl", "carrer", "c", "cm", "cami", "pl", "placa", "av", "avinguda", "de", "del", "dels", "la", "les", "el", "d", "barcelona"]);
  function addrKey(t) { return norm(t).split(" ").filter((w) => w && !ADDR_SKIP.has(w)).join(" "); }
  const USE = { "4_3_publicServices": "Public services", "4_1_office": "Office", "1_residential": "Residential", "3_industrial": "Industrial", "4_2_retail": "Retail" };

  // 12 Dec 2026: the two project names used everywhere on this page (the Research tab is the research, not one building)
  const PROJECT = { cep9: "Institut Quatre Cantons (CEP9)", a160: "A160 (Almogàvers 160)" };
  const NOT_ANALYSED = "not analysed for this building";
  // a polygon's area in m² from lon/lat rings (local flat projection; good to well under 1% at this size)
  function ringArea(ring) {
    const lat0 = ring.reduce((a, q) => a + q[1], 0) / ring.length, kx = 111320 * Math.cos((lat0 * Math.PI) / 180), ky = 110540;
    let a = 0;
    for (let i = 0; i < ring.length; i++) { const p = ring[i], q = ring[(i + 1) % ring.length]; a += p[0] * kx * q[1] * ky - q[0] * kx * p[1] * ky; }
    return Math.abs(a) / 2;
  }
  function outlineArea(fc) {
    let a = 0;
    for (const f of (fc && fc.features) || []) {
      const polys = f.geometry.type === "Polygon" ? [f.geometry.coordinates] : f.geometry.type === "MultiPolygon" ? f.geometry.coordinates : [];
      for (const p of polys) a += ringArea(p[0]) - p.slice(1).reduce((t, h) => t + ringArea(h), 0);
    }
    return a || null;
  }

  // Step 1 (12 Dec 2026): every property we studied, from data/buildings.json: the worked examples first, then the
  // screening buildings. CEP9 and A160 have a step 01 record in site_data.json; the others show what their
  // <id>_owner.json / <id>_case.json hold, and "—" with "not analysed for this building" for the rest.
  function property(D) {
    const S = D.step01 || { properties: [], gaps: [] };
    // step 01 records by building id (buildings.json): every worked example has one; screening buildings use their owner.json
    const recs = Object.fromEntries(S.properties.filter((r) => r.id).map((r) => [r.id, r]));
    const dl = $("known-props"), kb = $("known-buttons"), msg = $("search-msg"), card = $("prop-card");
    const ORDER = ["cep9", "esc_pereiv", "esc_bogatell", "p180", "a160", "cem_bogatell", "cem_marbella", "incubadora_165"];
    let list = [];
    const nameOf = (b) => PROJECT[b.id] || b.name;
    fetch("data/buildings.json").then((r) => r.json()).then((B) => {
      list = B.buildings.slice().sort((a, b) => (b.showcase - a.showcase) || ((ORDER.indexOf(a.id) + 99) % 99 - (ORDER.indexOf(b.id) + 99) % 99));
      kb.replaceChildren();
      kb.className = "bcards";
      for (const b of list) {
        el("option", { value: nameOf(b) }, dl);
        const c = el("button", { type: "button", class: "bcard", "data-id": b.id, "aria-pressed": "false" }, kb);
        el("b", { text: nameOf(b) }, c);
        el("span", { class: "bcard-tag" + (b.showcase ? " worked" : ""), text: b.showcase ? "Worked example" : "Screening only" }, c);
        el("small", { text: b.address }, c);
        c.addEventListener("click", () => { $("addr").value = nameOf(b); pick(b); });
      }
      pick(list.find((b) => b.id === "cep9") || list[0]);
    }).catch(() => { msg.textContent = "The list of studied buildings (data/buildings.json) could not be loaded."; });

    function field(dlist, k, v, src) {
      const box = el("div", {}, dlist);
      el("dt", { text: k }, box);
      const dd = el("dd", {}, box);
      const none = v == null || v === "";
      dd.appendChild(document.createTextNode(none ? "—" : v));
      if (none) el("small", { text: NOT_ANALYSED }, dd);
      else if (src) el("small", { text: src }, dd);
    }
    function pick(b) {
      for (const c of kb.children) c.setAttribute("aria-pressed", String(c.dataset.id === b.id));
      card.hidden = false;
      $("prop-title").textContent = nameOf(b) + " · " + (b.showcase ? "worked example" : "screening only");
      const f = $("prop-facts"), fd = $("prop-detail-facts"), w = $("prop-warn");
      f.replaceChildren(); fd.replaceChildren(); w.replaceChildren();
      if (recs[b.id]) { $("prop-chip").dataset.kind = "measured"; $("prop-chip").textContent = "measured · Catastro, ICGC"; showStep01(recs[b.id], b); return; }
      $("prop-chip").dataset.kind = "modelled";
      $("prop-chip").textContent = "modelled · " + b.id + "_owner.json";
      const files = [fetch(`data/${b.id}_owner.json`).then((r) => (r.ok ? r.json() : null)).catch(() => null),
        fetch(`data/${b.id}_case.json`).then((r) => (r.ok ? r.json() : null)).catch(() => null)];
      Promise.all(files).then(([o, k]) => {
        if (kb.querySelector('[aria-pressed="true"]')?.dataset.id !== b.id) return;   // another building was picked meanwhile
        const area = o ? outlineArea(o.outline) : null;
        const src = o && o.roof_source === "pvgis_only" ? "PVGIS only (no LiDAR scan for this roof)" : o ? "ICGC LiDAR roof scan, building outline, PVGIS" : null;
        field(f, "Address", b.address, "data/buildings.json");
        field(f, "Address in Catastro", null);
        field(f, "Building type", b.kind, "data/buildings.json");
        field(f, "Building height", null);
        field(f, "Roof area", area ? "about " + fmt(area, 0) + " m²" : null, `the building outline in ${b.id}_owner.json`);
        field(f, "Usable roof for panels", o && o.usable_m2 != null ? fmt(o.usable_m2, 0) + " m²" : null, "step 02, " + b.id + "_owner.json");
        field(f, "Roof shape", null);
        field(f, "Sources", src, k ? `${b.id}_owner.json, ${b.id}_case.json` : `${b.id}_owner.json`);
        if (o && o.note) el("p", { class: "small", text: o.note }, w);
        if (b.pending) el("p", { class: "small", text: "Pending: " + b.pending }, w);
      });
    }
    function showStep01(r, b) {
      const f = $("prop-facts"), fd = $("prop-detail-facts"), w = $("prop-warn");
      const rf = r.roof || {};
      const typed = r.typed_address || (/^\s*-?\d+(\.\d+)?\s*,\s*-?\d+(\.\d+)?\s*$/.test(r.query || "") ? null : r.query);
      // both addresses on the card (Data gaps: resolved 8 Dec 2026)
      field(f, "Address", typed || b.address, r.typed_address_source || "your search");
      field(f, "Address in Catastro", r.catastro_address, "Catastro: same plot, the address Catastro lists");
      field(fd, "Cadastral reference", r.refcat, "Catastro");
      field(fd, "Coordinates", r.lat != null ? `${r.lat.toFixed(5)}, ${r.lon.toFixed(5)}` : null, r.geocoder ? "geocoder: " + r.geocoder : "");
      field(fd, "Year built", r.year_built, "Catastro");
      field(f, "Building type", USE[r.current_use] || r.current_use, "Catastro");
      field(fd, "Dwellings", r.dwellings, "Catastro");
      field(f, "Building height", r.building_height_m != null ? fmt(r.building_height_m, 1) + " m" : null, r.height_source ? "from " + r.height_source.replace("lidar", "LiDAR") : "");
      field(f, "Roof area", r.footprint_area_m2 != null ? fmt(r.footprint_area_m2, 0) + " m²" : null, r.footprint_source === "lidar" ? "traced from LiDAR (no building in Catastro)" : "Catastro");
      field(fd, "LiDAR sheets", (r.lidar_tiles || []).map((t) => (t.match(/1km(\d+)/) || [, t])[1]).join(", "), "ICGC Territorial LiDAR");
      // 12 Dec 2026: roof_check = the flat-roof check passed in a later run (A160's worked example): its numbers, not "sloped"
      const cells = rf.flat_share != null ? `${pct(rf.flat_share)} of cells under 5°, median slope ${fmt(rf.median_slope_deg, 1)}°` : "";
      field(f, "Roof shape", r.roof_check ? `${cells}: ${r.roof_check}` : r.flat_roof == null ? null : (r.flat_roof ? "flat" : "sloped") + (cells ? ": " + cells : ""), "modelled from LiDAR");
      field(f, "Sources", "Catastro INSPIRE, ICGC LiDAR" + (r.heritage_source ? ", Open Data BCN heritage catalogue" : ""), "step 01 record in site_data.json");
      field(fd, "Roof height range", rf.roof_height_min != null ? `${fmt(rf.roof_height_min, 1)} to ${fmt(rf.roof_height_max, 1)} m` : null, "LiDAR");
      field(fd, "Heritage protected", r.heritage_protected == null ? (r.heritage_level ? `no, but ${r.heritage_level}` : null)
        : (r.heritage_protected ? `yes${r.heritage_level ? ": level " + r.heritage_level : ""}` : (r.heritage_level ? `no, but inside ${r.heritage_level}` : "no, not in the catalogue")),
        r.heritage_source ? "Open Data BCN heritage catalogue (CC BY 4.0)" : "");
      const others = (r.plot_buildings || []).filter((x) => !x.picked);
      if (others.length) field(fd, "Other buildings on this plot", others.map((x) =>
        `${x.id}: ${x.area_m2 != null ? fmt(x.area_m2, 0) + " m²" : "no outline"}${x.height_m != null ? `, ${fmt(x.height_m, 1)} m high` : ""}`).join("; "), "Catastro");
      for (const t of r.warnings || []) {
        const bx = el("div", { class: "banner" }, w);
        el("b", { text: "Check" }, bx);
        const sp = el("span", {}, bx);
        sp.appendChild(document.createTextNode(t + " "));
        el("em", { class: "next", text: "Check the roof constraints and layout notes before relying on this estimate." }, sp);
      }
      if (r.about) el("p", { class: "small", text: r.about }, w);
    }
    // the search box filters the list by name or address; Look up opens the first building left
    const matches = (b, q) => q.split(" ").filter(Boolean).every((wd) => norm(nameOf(b) + " " + b.name + " " + b.address).includes(wd));
    $("addr").addEventListener("input", () => {
      const q = norm($("addr").value);
      let n = 0;
      for (const c of kb.children) { const b = list.find((x) => x.id === c.dataset.id); const ok = !q || matches(b, q); c.hidden = !ok; n += ok; }
      msg.textContent = q && !n ? "No studied building matches. The list shows every building we studied." : "";
    });
    $("search").addEventListener("submit", (e) => {
      e.preventDefault();
      const q = norm($("addr").value);
      if (!q) { msg.textContent = "Type a name or an address, or choose a building below."; return; }
      const hit = list.find((b) => matches(b, q));
      if (hit) { msg.textContent = ""; pick(hit); return; }
      card.hidden = true;
      msg.textContent = "No studied building matches. This page shows only the 14 buildings we studied; searching does not start a new assessment.";
    });
    gapsTable(S.gaps);
  }

  // 12 Dec 2026: "Still open" gaps in a table; "Resolved" ones in their own closed drop-down, one line each
  // (step01_select_host/known_gaps.json, field state)
  function gapsTable(gaps) {
    const open = gaps.filter((x) => x.state !== "resolved"), done = gaps.filter((x) => x.state === "resolved");
    const g = $("gaps-table");
    const hr = el("tr", {}, el("thead", {}, g));
    for (const h of ["Still open", "Where it stands", "What to do next"]) el("th", { text: h }, hr);
    const tb = el("tbody", {}, g);
    for (const x of open) {
      const r = el("tr", {}, tb);
      el("td", { text: x.gap }, r); el("td", { text: x.status }, r); el("td", { text: x.next }, r);
    }
    const ul = $("gaps-resolved");
    if (!ul) return;
    ul.replaceChildren();
    for (const x of done) { const li = el("li", {}, ul); el("b", { text: x.gap + ": " }, li); li.appendChild(document.createTextNode(x.status.replace(/^Resolved[^:]*:\s*/, ""))); }
    $("gaps-resolved-count").textContent = String(done.length);
  }

  // 12 Dec 2026: the owner tabs' map colours (owner.js; 13 Dec 2026 Daria's palette): host red #e3888b (14 Dec 2026: "Sage steps", darkest = first partner); a partner's colour = ARC_COLORS by its place
  // in the case's neighbour list (CEP9: Can Felipa, Maria Espinalt, the fire station, as in cep9_sharing.geojson; the
  // 30 homes, never on a map, take the next colour); a neighbour that is not a partner #c4c6c8. The same member colours
  // are used in this page's Sharing charts.
  const HOST_MAP = "#e3888b", NOT_PARTNER = "#c4c6c8";
  const MEMBER = {
    can_felipa: { color: "#5d8a73", name: "Can Felipa (social services)" },
    maria_espinalt: { color: "#76a08a", name: "Institut Maria Espinalt" },
    bombers_llevant: { color: "#91b6a2", name: "Llevant fire station" },
    homes_30: { color: "#adcbbb", name: "30 homes" },
  };
  function icgcMap(id, opts = {}) {
    const map = L.map(id, { scrollWheelZoom: false, ...opts });
    L.tileLayer("https://geoserveis.icgc.cat/servei/catalunya/mapa-base/wmts/topografic-gris/MON3857NW/{z}/{x}/{y}.png", {
      maxZoom: 20, maxNativeZoom: 19,
      attribution: 'Base map &copy; <a href="https://www.icgc.cat/">Institut Cartogràfic i Geològic de Catalunya</a> (CC BY 4.0)',
    }).addTo(map);
    const dark = matchMedia("(prefers-color-scheme: dark)").matches && document.documentElement.dataset.theme !== "light"
      || document.documentElement.dataset.theme === "dark";
    if (dark) $(id).classList.add("dark-tiles");
    return map;
  }
  function mapLegend(host, rows) {
    host.replaceChildren();
    for (const [cls, k, t] of rows) {
      const s = el("span", {}, host);
      const i = el("i", { class: cls }, s);
      i.style.setProperty("--k", k); if (k) i.style.background = k;
      s.appendChild(document.createTextNode(t));
    }
  }

  // Step 1: where the host and participant buildings are, on a street map. CEP9 only (14 Dec 2026: A160 was not used
  // for validation, so it is no longer drawn here).
  function siteMap(D) {
    const c = ((D.step01 && D.step01.cases) || []).find((x) => x.case === "cep9");
    if (!c || !window.L) return;
    $("s1-map-card").hidden = false;
    const map = icgcMap("s1-map");
    const layer = L.layerGroup().addTo(map);
    const short = (n) => n.replace(/\s*\(.*\)\s*/, "").replace(/^Oficines /, "");
    const colorOf = (c, p) => (p.role === "host" ? HOST_MAP : c.case === "cep9" && MEMBER[p.id] ? MEMBER[p.id].color : NOT_PARTNER);
    const ring = L.circle([c.host.lat, c.host.lon], { radius: 100, color: css("--ink-3"), weight: 1.5, dashArray: "4 4", fill: false, interactive: false }).addTo(layer);
    for (const f of c.map.features) {
      const p = f.properties, col = colorOf(c, p);
      const traced = p.footprint_source === "lidar";
      const name = p.role === "host" ? PROJECT[c.case] : p.name;
      const tip = `${name}<br>${p.refcat || "no cadastral ref"} · footprint: ${traced ? "LiDAR trace" : p.footprint_source}`;
      const shape = f.geometry.type === "Point"
        ? L.circleMarker([p.lat, p.lon], { radius: 7, color: col, weight: 2, fillOpacity: 0.5 })
        : L.geoJSON(f, { style: { color: col, weight: 2, fillColor: col, fillOpacity: 0.35, dashArray: traced ? "5 4" : null } });
      shape.bindPopup(tip).addTo(layer);
      const at = f.geometry.type === "Point" ? [p.lat, p.lon] : shape.getBounds().getCenter();
      L.marker(at, { opacity: 0, interactive: false, keyboard: false })
        .bindTooltip(p.role === "host" ? PROJECT[c.case] : short(p.name), { permanent: true, direction: "top", className: "map-label", offset: [0, -4] }).addTo(layer);
    }
    const bounds = L.featureGroup(layer.getLayers().filter((l) => l !== ring)).getBounds()
      .extend(L.latLng(c.host.lat, c.host.lon).toBounds(220));
    map.fitBounds(bounds, { padding: [24, 24] });
    const rows = [["", HOST_MAP, PROJECT[c.case] + " (host)"]];
    for (const f of c.map.features) { const m = MEMBER[f.properties.id]; if (m) rows.push(["", m.color, m.name + " (member)"]); }
    rows.push(["dash", "", "dashed outline: footprint traced from LiDAR (no building in Catastro)"], ["ring", "", "100 m: the tool's default reach"]);
    mapLegend($("s1-map-legend"), rows);
    $("s1-map-note").textContent = PROJECT[c.case] + ". " + (c.group_note ? c.group_note + ". " : "") + "Click a building for its cadastral reference." +
      (c.unlocated.length ? ` Not on the map (location private or unknown): ${c.unlocated.join(", ")}.` : "");
    const t = $("s1-case-table");
    t.replaceChildren();
    const hr = el("tr", {}, el("thead", {}, t));
    for (const h of ["Participant", "Role", "Address", "Cadastral ref", "Distance", "Footprint"]) el("th", { text: h }, hr);
    const tb = el("tbody", {}, t);
    for (const p of c.participants) {
      const r = el("tr", {}, tb);
      const name = /\(host/.test(p.name) || p.role === "host" ? PROJECT[c.case] + " (host)" : p.name;
      for (const v of [name, p.role, p.address || "unknown", p.refcat || "unknown",
        p.distance_m != null ? fmt(p.distance_m, 0) + " m" : "–", p.footprint_m2 != null ? fmt(p.footprint_m2, 0) + " m²" : "–"]) el("td", { text: v }, r);
    }
  }

  // 12 Dec 2026 part 2: "How is energy shared with neighbours": CEP9's real community, the same 5 members every time.
  // Actual = CEP9's fixed split (D.agreed, roi.legal_fee0); Modelled = own cables (D.sharing.typical.without, roi.wired)
  // and hourly coefficients (D.agreed_hourly, roi.legal_hourly). Colours as on the Sharing tab. D.match stays in the data
  // file (step 07 candidate groups) but is no longer shown.
  const ROUTE = { legal_hourly: "Legal, hourly coefficients", legal: "Legal, fixed", legal_fee0: "Legal, fixed", wired: "Own cables" };   // owner.js CONN
  const SHARE_COL = { host: "#438766", shared: "#df8055", grid: "#9aa49d" };
  const MEMBER_ORDER = ["host", "maria_espinalt", "can_felipa", "bombers_llevant", "homes_30"];
  function match(D) {
    const W = D.sharing && D.sharing.typical && D.sharing.typical.without;
    // Owner earns: one source, roi.<run> option B year 1 (own use + sales to members + grid income), as the Investment tab
    // (owner.js moneySoFar) adds it up; the sharing summary's owner_total_eur is not used here
    const yr1 = (run) => { const o = D.roi && D.roi[run] && D.roi[run].options && D.roi[run].options.B, y = o && o.year1;
      return y && y.own_use_eur != null ? (y.own_use_eur || 0) + (y.guest_sales_eur || 0) + (y.grid_income_eur || 0) : null; };
    const MODES = [
      D.agreed && { key: "actual", label: "Actual · fixed shares", kind: "reported", run: "legal_fee0", G: D.agreed.generated_kwh, used: D.agreed.used_kwh, grid: D.agreed.to_grid_kwh,
        per: (id) => { const x = (D.agreed.per_building || {})[id]; return x && { used: x.used_kwh, grid: x.to_grid_kwh, share: x.share }; },
        what: `CEP9's real fixed shares, the same every hour [CEP9, email from the CEP9 chair, 27 Nov 2026]. The kWh each member uses under them are modelled (step 08 agreed_shares, building use estimated).` },
      W && { key: "wired", label: "Modelled · own cables", kind: "modelled", run: "wired", G: W.generated_kwh, used: W.used_by_buildings_kwh, grid: W.wasted_kwh,
        per: (id) => { const x = (W.per_building || {})[id]; return x && { used: (x.from_roof_kwh || 0) + (x.from_battery_kwh || 0), grid: null }; },
        what: `Same 5 members joined by their own cables; the split follows use every hour (${(D.roi.wired || {}).sharing_allocation_method || "dynamic_wired_dispatch"}).` +
          (D.roi.wired && D.roi.wired.cable_m != null ? ` Cable length ${fmt(D.roi.wired.cable_m)} m: ${D.roi.wired.cable_m_source}.` : "") },
      D.agreed_hourly && { key: "hourly", label: "Modelled · hourly coefficients", kind: "modelled", run: "legal_hourly", G: D.agreed_hourly.generated_kwh, used: D.agreed_hourly.used_kwh, grid: D.agreed_hourly.to_grid_kwh,
        per: (id) => { const x = (D.agreed_hourly.per_building || {})[id]; return x && { used: x.used_kwh, grid: x.excess_kwh, share: x.share }; },
        what: `Same 5 members with hourly coefficients set in advance (${D.agreed_hourly.allocation_method}, allowed by RD 244/2019 + Orden TED/1247/2021). ${D.agreed_hourly.shares_source || ""}` },
    ].filter(Boolean);
    if (!MODES.length) return;
    $("match-card").hidden = false;
    let mode = MODES[0];
    const seg = $("matchmode");
    seg.replaceChildren();
    for (const m of MODES) {
      const b = el("button", { type: "button", "aria-pressed": String(m === mode) }, seg);
      b.appendChild(document.createTextNode(m.label + " "));
      el("span", { class: "chip", "data-kind": m.kind, text: m.kind }, b);
      b.addEventListener("click", () => { mode = m; for (const x of seg.children) x.setAttribute("aria-pressed", String(x === b)); draw(); });
    }
    const nm = (id) => (id === "host" ? PROJECT.cep9 + " (host)" : (MEMBER[id] || {}).name || id);
    function draw() {
      const m = mode, G = m.G, host = m.per("host"), hostUsed = host ? host.used : null;
      $("match-what").textContent = m.what;
      const st = $("match-stats");
      st.replaceChildren();
      const owner = yr1(m.run);
      const src = { kind: "modelled", src: m.run === "legal_fee0" ? "agreed, roi.legal_fee0" : m.run === "wired" ? "sharing, roi.wired" : "agreed_hourly, roi.legal_hourly" };
      for (const [l, v, u, col] of [["Solar used by the host", hostUsed, `kWh · ${hostUsed != null ? pct(hostUsed / G) : "—"} of production`, SHARE_COL.host],
        ["Shared nearby", hostUsed != null ? m.used - hostUsed : null, `kWh · ${hostUsed != null ? pct((m.used - hostUsed) / G) : "—"} of production`, SHARE_COL.shared],
        ["Still to the grid", m.grid, `kWh · ${pct(m.grid / G)} of production`, SHARE_COL.grid]]) {
        const s2 = el("div", { class: "stat" }, st);
        s2.style.borderTopColor = col;
        el("span", { class: "label", text: l }, s2);
        const vv = el("span", { class: "value", text: v != null ? fmt(v) : "—" }, s2);
        el("small", { text: " " + (v != null ? u : "not modelled") }, vv);
        s2.appendChild(chip(src));
      }
      const s3 = el("div", { class: "stat" }, st);
      el("span", { class: "label", text: "Owner earns" }, s3);
      // Actual: CEP9 members get their share for free, so the big figure leaves out the sales to members
      const sales = ((((D.roi[m.run] || {}).options || {}).B || {}).year1 || {}).guest_sales_eur;
      const free = m.key === "actual" && owner != null && sales != null;
      const v3 = el("span", { class: "value", text: owner != null ? "€" + fmt(free ? owner - sales : owner) : "—" }, s3);
      el("small", { text: owner != null ? " a year (option B, year 1)" : " not modelled" }, v3);
      if (free) el("small", { class: "stat-alt", text: `€${fmt(owner)} if members paid for their share` }, s3);
      s3.appendChild(chip({ kind: "modelled", src: "roi." + m.run, note: free ? "options.B year 1 minus year1.guest_sales_eur" : "options.B year 1" }));
      if (free) { const fn = el("p", { class: "small stat-note" }, s3); fn.appendChild(chip({ kind: "reported", src: "CEP9" })); fn.append(" CEP9 members get their share for free (CEP9 chair, email 27 Nov 2026)."); }
      // CEP9's fixed shares (Actual only)
      const sh = $("match-shares");
      sh.replaceChildren();
      if (m.key === "actual") {
        const wrap = el("div", { class: "table-wrap" }, sh), t = el("table", { class: "shares-table" }, wrap);
        const hr = el("tr", {}, el("thead", {}, t));
        el("th", { text: "Member" }, hr); const th = el("th", { class: "n" }, hr); th.append("Fixed share, every hour "); el("span", { class: "chip", "data-kind": "reported", text: "reported" }, th);
        const tb = el("tbody", {}, t);
        for (const id of MEMBER_ORDER) { const x = m.per(id); if (!x) continue; const r = el("tr", {}, tb); el("td", { text: nm(id) + (id === "homes_30" && D.agreed.per_building.homes_30.dwellings ? ` (${fmt(100 * x.share / D.agreed.per_building.homes_30.dwellings, 0)}% each)` : "") }, r); el("td", { class: "n", text: fmt(100 * x.share, 0) + "%" }, r); }
      }
      // one stacked bar per member: the kWh it uses, and what its share sends to the grid
      const rows = MEMBER_ORDER.map((id) => ({ id, x: m.per(id) })).filter((r) => r.x);
      const max = Math.max(1, ...rows.map((r) => r.x.used + (r.x.grid || 0)));
      const box = $("match-comparison");
      box.replaceChildren();
      for (const { id, x } of rows) {
        const line = el("div", { class: "comparison-row stacked" }, box);
        el("span", { class: "comparison-label", text: nm(id) }, line);
        const track = el("span", { class: "comparison-track" }, line);
        const used = el("i", { class: "comparison-bar", title: `${id === "host" ? "Solar used by the host" : "Shared nearby"}: ${fmt(x.used)} kWh` }, track);
        used.style.width = (x.used / max * 100) + "%"; used.style.background = id === "host" ? SHARE_COL.host : SHARE_COL.shared;
        if (x.grid) { const g = el("i", { class: "comparison-bar", title: `Still to the grid: ${fmt(x.grid)} kWh` }, track); g.style.width = (x.grid / max * 100) + "%"; g.style.background = SHARE_COL.grid; }
        el("b", { class: "comparison-value", text: `${fmt(x.used)} kWh used` + (x.grid == null ? " · to grid — (not modelled)" : x.grid ? ` · ${fmt(x.grid)} to grid` : "") }, line);
      }
      legend($("match-legend"), [{ label: "Solar used by the host", color: SHARE_COL.host }, { label: "Shared nearby", color: SHARE_COL.shared }, { label: "Still to the grid", color: SHARE_COL.grid }]);
      $("match-note").textContent = "Building use is an estimate, not meter data.";
    }
    draw();
  }

  function roof(D) {
    const F = D.facts;
    const addr = D.roof.address || D.meta.address, usable = D.roof.usable_m2 != null ? D.roof.usable_m2 : F.usable_m2.v;
    $("roof-lede").textContent = addr + ": " + fmt(usable) + " square metres of usable roof. Compare panel layouts and estimated yearly solar output.";
    if (D.roof.below_note) $("roof-lede").textContent += " " + D.roof.below_note;
    if (D.compare && D.compare.file) {
      $("compare-card").hidden = false;
      $("compare-img").src = /^(data:|https?:)/.test(D.compare.file) ? D.compare.file : "data/" + D.compare.file;
      $("compare-caption").textContent = D.compare.caption;
    }
    const V = D.roof.variants && D.roof.variants.length ? D.roof.variants : [{
      option: "max", name: "Fill the roof", panel_wp: 420, rule: "every panel that fits and loses at most 40% of its sun to shade",
      panels: F.panels.v, kwp: F.kwp.v, yearly_kwh: F.solar_kwh.v, kwh_per_kwp: F.kwh_per_kwp.v,
      mean_shade_loss: D.roof.mean_shade_loss, monthly_kwh: D.roof.monthly_kwh,
      panel_list: D.roof.panels.map((p) => ({ x: p.x, y: p.y, k: p.kwh })) }];
    const chosen = D.roof.chosen || { panel_wp: 420, option: "max" };
    // one tab per layout: Actual first, then each panel size with "fill the roof" before "neat blocks"
    const keyOf = (v) => (v.actual ? "actual" : v.panel_wp + "_" + v.option);
    const order = { max: 0, neat: 1 };
    const tabs = [...V].sort((a, b) => (a.actual ? -1 : b.actual ? 1 : a.panel_wp - b.panel_wp || order[a.option] - order[b.option]));
    const state = { key: chosen.option === "actual" ? "actual" : chosen.panel_wp + "_" + chosen.option };
    if (!tabs.some((v) => keyOf(v) === state.key)) state.key = keyOf(tabs[0]);
    const pick = () => tabs.find((v) => keyOf(v) === state.key) || tabs[0];
    const actualV = tabs.find((v) => v.actual);
    const tabHost = $("layoutpick");
    tabHost.replaceChildren();
    // 12 Dec 2026: names from option-labels.js, as on the Roof potential tab
    const OL = window.OptionLabels;
    const nameOf = (v) => (v.actual ? OL.layout("as_installed") : OL.layout(v.panel_wp + "_" + v.option + (v.south ? "_south" : "")));
    for (const v of tabs) {
      const b = el("button", { type: "button", "aria-pressed": String(keyOf(v) === state.key), text: nameOf(v) }, tabHost);
      b.addEventListener("click", () => {
        state.key = keyOf(v);
        for (const x of tabHost.children) x.setAttribute("aria-pressed", String(x === b));
        draw();
      });
    }
    // Panel orientation (12 Dec 2026), the Roof potential tab's switch: South layouts from data/cep9_owner.json, the same
    // file the owner tabs read. South is shown only to compare; Sharing and Investment always use East-West.
    state.orient = "ew";
    let owner = null, ownerLoad = null;
    const orientHost = $("orientpick");
    for (const [k, label] of [["ew", OL.ORIENT.ew], ["south", OL.ORIENT.south]]) {
      const b = el("button", { type: "button", "aria-pressed": String(k === state.orient), "data-v": k, text: label }, orientHost);
      b.addEventListener("click", () => {
        state.orient = k;
        for (const x of orientHost.children) x.setAttribute("aria-pressed", String(x === b));
        if (k === "south" && !owner) {
          ownerLoad = ownerLoad || fetch("data/cep9_owner.json").then((r) => r.json()).then((o) => { owner = o; addSouthRows(); });
          ownerLoad.then(draw).catch(() => { $("layout-rule").textContent = "The South layouts (data/cep9_owner.json) could not be loaded."; });
        } else draw();
      });
    }
    const southOf = (v) => {
      const L = owner && owner.layouts[`${v.panel_wp}_${v.option}_south`];
      return L ? { ...L, south: true, key: `${v.panel_wp}_${v.option}_south` } : null;
    };
    validation(tabs);

    // table of every layout
    const t = $("layout-table");
    t.replaceChildren();
    const hr = el("tr", {}, el("thead", {}, t));
    for (const h of ["Layout", "Panel", "Panels", "kWp", "kWh a year", "kWh per kWp"]) el("th", { text: h, class: ["Layout", "Panel"].includes(h) ? "" : "n" }, hr);
    const tb = el("tbody", {}, t);
    const rows = V.map((v) => {
      const r = el("tr", {}, tb);
      el("td", { text: nameOf(v) + (v.actual ? "" : " · " + OL.ORIENT.ew) }, r);
      el("td", { text: v.panel_wp + " W" }, r);
      el("td", { class: "n", text: fmt(v.panels) }, r);
      el("td", { class: "n", text: fmt(v.kwp, v.actual ? 2 : 1) }, r);
      el("td", { class: "n", text: fmt(v.yearly_kwh) }, r);
      el("td", { class: "n", text: fmt(v.kwh_per_kwp) }, r);
      return [v, r];
    });
    // 12 Dec 2026: the money and sharing sections use the real plant (East-West rerun of 8 Dec 2026, roi_summary.json)
    const roiRun = D.roi && (D.roi[D.default_conn] || Object.values(D.roi)[0]);
    $("layout-used").textContent = `Sharing and Investment on this page use the real plant: ${actualV ? fmt(actualV.panels) + " panels in blocks B, C and D, " : ""}${OL.layout("as_installed")}, ${OL.ORIENT.ew}` +
      (roiRun ? `, ${fmt(roiRun.kwp, 2)} kWp.` : ".") + " The other layouts are what-ifs on the same roof, treated as empty.";
    function addSouthRows() {
      for (const v of V.filter((x) => !x.actual)) {
        const sv = southOf(v);
        if (!sv) continue;
        const r = el("tr", {}, tb);
        el("td", { text: OL.layout(sv.key) }, r);
        el("td", { text: sv.panel_wp + " W" }, r);
        el("td", { class: "n", text: fmt(sv.panels) }, r);
        el("td", { class: "n", text: fmt(sv.kwp, 1) }, r);
        el("td", { class: "n", text: fmt(sv.yearly_kwh) }, r);
        el("td", { class: "n", text: fmt(sv.kwh_per_kwp) }, r);
        rows.push([sv.key, r]);
      }
    }

    function draw() {
      const v0 = pick();
      if (!v0) return;
      const v = state.orient === "south" && !v0.actual && southOf(v0) ? southOf(v0) : v0;
      for (const [rv, r] of rows) r.classList.toggle("pick", rv === v || rv === v.key);
      $("south-note").hidden = state.orient !== "south";
      $("monthly-chip").dataset.kind = v.actual ? "reported" : "modelled";
      $("monthly-chip").textContent = v.actual ? "reported total · our monthly shape" : "modelled · step 03";
      $("layout-rule").textContent = v.actual
        ? "Published CEP9 installation data. Compare the modelled roof layout with the panels reported on the real roof."
        : nameOf(v) + (v.south ? ` (rows facing south, tilted ${fmt(v.tilt_deg)}°)` : ` (${OL.ORIENT.ew} pairs)`) + ": " + v.rule + (v.blocks ? ". " + v.blocks + " blocks." : "");
      const st = $("layout-stats");
      st.replaceChildren();
      for (const [label, val, unit] of [["Panels", fmt(v.panels), ""], ["Peak power", fmt(v.kwp, v.actual ? 2 : 1), "kWp"],
        ["Solar a year", fmt(v.yearly_kwh), "kWh"], ["Per kWp", fmt(v.kwh_per_kwp), "kWh/kWp"]]) {
        const s = el("div", { class: "stat" }, st);
        el("span", { class: "label", text: label }, s);
        const vv = el("span", { class: "value", text: val }, s);
        if (unit) el("small", { text: unit }, vv);
        s.appendChild(v.actual
          ? chip(label === "Per kWp" ? { kind: "reported", src: "our division", note: "reported kWh ÷ reported kWp" } : { kind: "reported", src: v.source, note: v.source_url || "" })
          : chip({ kind: "modelled", src: "step 03", note: "ICGC LiDAR + PVGIS typical year" }));
      }
      // monthly bars
      // one y-axis for every layout, so switching layouts compares like with like
      const m = v.monthly_kwh || D.roof.monthly_kwh;
      const f = frame($("monthly"), 560, 240, { l: 48, r: 8, t: 22, b: 26 }, true);
      const southM = owner ? Object.values(owner.layouts).filter((x) => x.orientation === "south").map((x) => x.monthly_kwh) : [];
      const max = niceMax(Math.max(...V.flatMap((x) => x.monthly_kwh || m), ...southM.flat()));
      const full = v.south ? (southOf({ panel_wp: v.panel_wp, option: "max" }) || {}).monthly_kwh
        : (V.find((x) => x.option === "max" && x.panel_wp === v.panel_wp) || {}).monthly_kwh;
      yAxis(f, max, 4, (x) => fmt(x), "kWh");
      const bw = f.iw / 12;
      const defs = el("defs", {}, f.svg);
      if (v.actual) {
        const pat = el("pattern", { id: "hatch", width: 6, height: 6, patternUnits: "userSpaceOnUse", patternTransform: "rotate(45)" }, defs);
        el("rect", { width: 6, height: 6, fill: css("--solar-soft") }, pat);
        el("line", { x1: 0, y1: 0, x2: 0, y2: 6, stroke: css("--solar"), "stroke-width": 2.5 }, pat);
      }
      // the real system's months, laid over every other layout so they can be compared tab by tab
      const real = !v.actual && actualV && actualV.monthly_kwh ? actualV.monthly_kwh : null;
      if (real) {
        const pat = el("pattern", { id: "hatch-actual", width: 5, height: 5, patternUnits: "userSpaceOnUse", patternTransform: "rotate(-45)" }, defs);
        el("line", { x1: 0, y1: 0, x2: 0, y2: 5, stroke: css("--actual"), "stroke-width": 1.6 }, pat);
      }
      $("monthly-note").textContent = v.actual
        ? "Hatched: the reported yearly total spread over the months with our model's shape (CEP9 publishes no monthly figures). Same scale as the other layouts."
        : "Same scale for every layout. The dashed outline is \"Fill the roof\" with the same panels." +
          (real ? ` Pink hatched bars: the real system (${fmt(actualV.yearly_kwh)} kWh a year reported, spread over the months with our model's shape), shown on every layout for comparison.` : "");
      m.forEach((val, i) => {
        const h = (val / max) * f.ih;
        const x = f.m.l + i * bw + 3;
        if (full && v.option !== "max" && !v.actual) {   // faint outline: what filling the roof would give
          const fh = (full[i] / max) * f.ih;
          el("rect", { x, y: f.m.t + f.ih - fh, width: bw - 6, height: fh, rx: 3, fill: "none", stroke: css("--solar"), "stroke-dasharray": "3 3", "stroke-width": 1 }, f.svg);
        }
        const r = el("rect", { x, y: f.m.t + f.ih - h, width: bw - 6, height: h, rx: 3, fill: v.actual ? "url(#hatch)" : css("--solar"), stroke: v.actual ? css("--solar") : "none", tabindex: 0 }, f.svg);
        el("text", { x: x + (bw - 6) / 2, y: f.h - 8, "text-anchor": "middle", text: MONTHS[i] }, f.svg);
        if (real) {
          const ah = (real[i] / max) * f.ih;
          el("rect", { x: x + 0.75, y: f.m.t + f.ih - ah, width: bw - 7.5, height: ah, rx: 3, fill: "url(#hatch-actual)", stroke: css("--actual"), "stroke-width": 1.5, "pointer-events": "none" }, f.svg);
        }
        const show = (evt) => showTip(evt, MONTHS[i], [{ value: fmt(val) + " kWh", label: v.actual ? "reported total, our monthly shape" : "solar, this layout", color: css("--solar") },
          ...(real ? [{ value: fmt(real[i]) + " kWh", label: "real system (reported, our shape)", color: css("--actual") }] : [])]);
        r.addEventListener("pointermove", show); r.addEventListener("focus", (e) => show({ clientX: e.target.getBoundingClientRect().x, clientY: e.target.getBoundingClientRect().y }));
        r.addEventListener("pointerleave", hideTip); r.addEventListener("blur", hideTip);
      });
      if ($("block-a-note")) $("block-a-note").hidden = true;   // shown again by the real-panels plan when block A is drawn
      $("panels-key").textContent = v.actual ? "outlined = real panel blocks" : (actualV && actualV.traced ? "pink outlines = the real panel blocks (photo count); " : "") +
        (actualV && actualV.obstacles && actualV.obstacles.length ? "blue dashed = skylights; " : "") + "darker = produces more; cream = usable roof; only placed panels are drawn";
      $("how-card").hidden = !!v.actual;
      if (v.actual) { drawActual(v); return; }
      if (v.south) { drawSouth(v); return; }
      // panel drawing: same frame for every layout, same colours for every layout of one panel model
      const all = V.flatMap((x) => x.panel_list);
      const outlines = D.roof.outlines || [], usableA = D.roof.usable_areas || [], reservedA = D.roof.reserved_areas || [];
      const pts = [...all.flatMap((p) => p.c || [[p.x, p.y]]), ...V.flatMap((x) => (x.left_out || []).flatMap((p) => p.c)),
        ...outlines.flatMap((o) => o.c)];
      const xs = pts.map((q) => q[0]), ys = pts.map((q) => q[1]);
      const ks = V.filter((x) => x.panel_wp === v.panel_wp).flatMap((x) => x.panel_list.map((p) => p.k));
      const x0 = Math.min(...xs) - 2, x1 = Math.max(...xs) + 2, y0 = Math.min(...ys) - 2, y1 = Math.max(...ys) + 2;
      const scale = 300 / Math.max(x1 - x0, y1 - y0);
      const w = (x1 - x0) * scale, hh = (y1 - y0) * scale;
      const g = frame($("panels"), w + 20, hh + 20, { l: 10, r: 10, t: 10, b: 10 });
      const kmin = Math.min(...ks), kmax = Math.max(...ks);
      const seq = ["--seq-2", "--seq-3", "--seq-4", "--seq-5"].map(css);
      const X = (x) => 10 + (x - x0) * scale, Y = (y) => 10 + (y1 - y) * scale;
      // the buildings under the panels: roof outline, usable roof (step 02), areas kept free
      const ring = (c) => "M" + c.map((q) => X(q[0]).toFixed(1) + "," + Y(q[1]).toFixed(1)).join("L") + "Z";
      for (const o of outlines) el("path", { d: ring(o.c), fill: css("--paper-2"), stroke: css("--ink-3"), "stroke-width": 1.2, "stroke-linejoin": "round" }, g.svg);
      for (const u of usableA) el("path", { d: ring(u.c), fill: css("--solar-soft"), stroke: "none" }, g.svg);
      for (const r of reservedA) {
        const rp = el("path", { d: ring(r.c), fill: "none", stroke: css("--ink-3"), "stroke-width": 1, "stroke-dasharray": "4 3" }, g.svg);
        rp.addEventListener("pointermove", (evt) => showTip(evt, "Left out", [{ value: r.name || "reserved", label: "kept free (assumption)" }]));
        rp.addEventListener("pointerleave", hideTip);
      }
      for (const o of outlines) {
        const c = o.c.reduce((a, q) => [a[0] + q[0] / o.c.length, a[1] + q[1] / o.c.length], [0, 0]);
        const t = el("text", { x: X(c[0]), y: Y(Math.max(...o.c.map((q) => q[1]))) - 4, "text-anchor": "middle", class: "roof-label", text: o.name }, g.svg);
      }
      // panels this layout drops, with the reason, drawn first so the kept ones sit on top
      for (const p of v.left_out || []) {
        const weak = p.why === "weak";
        const r = el("path", { d: "M" + p.c.map((q) => X(q[0]).toFixed(1) + "," + Y(q[1]).toFixed(1)).join("L") + "Z", fill: weak ? css("--off-weak") : css("--off-loose"), stroke: css("--panel"), "stroke-width": 0.6 }, g.svg);
        r.addEventListener("pointermove", (evt) => showTip(evt, "Left out", [{ value: weak ? "weak" : "loose", label: weak ? "below this layout's cut-off" : "good, but in no big enough block" }]));
        r.addEventListener("pointerleave", hideTip);
      }
      for (const p of v.panel_list) {
        const tt = kmax > kmin ? (p.k - kmin) / (kmax - kmin) : 1;
        const c = seq[Math.min(3, Math.floor(tt * 4))];
        let r;
        if (p.c) r = el("path", { d: "M" + p.c.map((q) => X(q[0]).toFixed(1) + "," + Y(q[1]).toFixed(1)).join("L") + "Z", fill: c, stroke: css("--panel"), "stroke-width": 0.6 }, g.svg);
        else r = el("rect", { x: X(p.x) - scale / 2, y: Y(p.y) - scale / 2, width: scale, height: scale, rx: 2, fill: c }, g.svg);
        r.addEventListener("pointermove", (evt) => showTip(evt, "Panel", [{ value: fmt(p.k) + " kWh/yr", label: "" }]));
        r.addEventListener("pointerleave", hideTip);
      }
      // where the real panels are (step 02 on the photo), outlined on top for comparison
      for (const t of (actualV && actualV.traced) || []) {
        if (t.in_use === false) continue;   // CEP9 block A: not part of the 108-panel plant (4 Dec 2026)
        el("path", { d: ring(t.c), fill: "none", stroke: css("--panel"), "stroke-width": 3, "stroke-linejoin": "round", "pointer-events": "none" }, g.svg);
        el("path", { d: ring(t.c), fill: "none", stroke: css("--actual"), "stroke-width": 1.4, "stroke-linejoin": "round", "pointer-events": "none" }, g.svg);
      }
      drawObstacles(actualV && actualV.obstacles, g.svg, X, Y, null);
      drawFunnel(v);
      const vk = v.panel_list.map((p) => p.k);
      $("panel-note").textContent = v.panels ? `${fmt(Math.min(...vk))} to ${fmt(Math.max(...vk))} kWh a year per panel. Tilt ${fmt(D.roof.tilt_deg)}°, mean shade loss ${pct(v.mean_shade_loss)}.` : "No block on this roof is big enough for this layout. Next: try the other panel size, or check whether the block rules in options.py are too strict for this roof.";
    }
    function validation(tabs) {
      const act = tabs.find((v) => v.actual);
      const roofs = D.roof.roofs && D.roof.roofs.length
        ? D.roof.roofs
        : (act && act.by_roof ? act.by_roof.map((x) => x.roof) : []);
      if (!act || !act.by_roof || !roofs.length) return;
      $("validation-card").hidden = false;
      const lay = tabs.filter((v) => !v.actual);
      const name = (r) => (act.by_roof.find((b) => b.roof.toLowerCase().includes(r)) || { roof: r }).roof;
      const actualOn = (r) => (act.by_roof.find((b) => b.roof.toLowerCase().includes(r)) || {}).panels;
      const t = $("validation-table");
      t.replaceChildren();
      const hr = el("tr", {}, el("thead", {}, t));
      el("th", { text: "Roof" }, hr);
      el("th", { text: "Actual", class: "n" }, hr);
      for (const v of lay) el("th", { text: `${v.panel_wp} W ${v.name.toLowerCase()}`, class: "n" }, hr);
      const tb = el("tbody", {}, t);
      const near = (a, b) => (a && b ? Math.abs(b / a - 1) <= 0.1 : false);
      for (const r of roofs) {
        const tr = el("tr", {}, tb);
        el("td", { text: name(r) + " · panels" }, tr);
        const a = actualOn(r);
        el("td", { class: "n", text: fmt(a) }, tr);
        for (const v of lay) {
          const n = ((v.roofs || []).find((x) => x.roof === r) || {}).panels ?? (roofs.length === 1 ? v.panels : null);
          el("td", { class: "n" + (near(a, n) ? " close" : ""), text: fmt(n) }, tr);
        }
      }
      const chartRows = [];
      for (const r of roofs) {
        const roofName = name(r), actual = actualOn(r);
        chartRows.push({ label: `${roofName} · installed`, value: actual, kind: "measured" });
        for (const v of lay) {
          const count = ((v.roofs || []).find((x) => x.roof === r) || {}).panels ?? (roofs.length === 1 ? v.panels : null);
          chartRows.push({ label: `${roofName} · ${v.panel_wp} W ${v.name}`, value: count, kind: "model" });
        }
      }
      comparisonBars($("validation-chart"), chartRows, Math.max(...chartRows.map((x) => x.value || 0)), " panels");
      const scope = roofs.length === 1 ? "Study roof" : `${roofs.length} roofs combined`;
      for (const [label, k, d] of [[`${scope} · panels`, "panels", 0], [`${scope} · kWp`, "kwp", 1], [`${scope} · kWh a year`, "yearly_kwh", 0]]) {
        const tr = el("tr", {}, tb);
        el("td", { text: label }, tr);
        el("td", { class: "n", text: fmt(act[k], k === "kwp" ? 2 : d) }, tr);
        for (const v of lay) el("td", { class: "n" + (near(act[k], v[k]) ? " close" : ""), text: fmt(v[k], d) }, tr);
      }
      const n540 = lay.find((v) => v.panel_wp === act.panel_wp && v.option === "neat");
      $("validation-note").textContent = `${scope} is treated as empty for the modelled layout, then compared with the CEP9 installation recorded for that roof. The target is the Commercial Standard, neat blocks layout (540 W panels, like the real ones).` +
        (n540 ? ` Today it gives ${fmt(n540.panels)} panels against ${fmt(act.panels)} real ones (${n540.panels >= act.panels ? "+" : ""}${pct(n540.panels / act.panels - 1)}) and ${fmt(n540.yearly_kwh)} kWh against ${fmt(act.yearly_kwh)} reported (${n540.yearly_kwh >= act.yearly_kwh ? "+" : ""}${pct(n540.yearly_kwh / act.yearly_kwh - 1)}).` : "") +
        " Bold green: within 10% of the real value.";
      const det = act.detected;
      $("validation-detected").textContent = `Real panel counts by roof: ${act.by_roof_source}.` +
        (det ? ` For comparison, step 02 finds ${Object.entries(det).map(([r, x]) => `${fmt(x.existing_panels_m2)} m² of panel rectangles on the ${({ yellow: "Institut", red: "Escola Pere IV" })[r] || r} roof (about ${fmt(x.existing_panels_estimate)} panels of ${act.panel_wp} W)`).join(" and ")}. The project documents put all 108 real panels on the Institut roof; the light-blue rows on the red roof may be another installation.` : "") +
        (act.check_notes && act.check_notes.length ? " " + act.check_notes.map((t) => t[0].toUpperCase() + t.slice(1) + ".").join(" ") : "");
    }

    function drawFunnel(v) {
      const host = $("funnel"), lg = $("funnel-legend");
      host.replaceChildren(); lg.replaceChildren();
      const fn = v.funnel;
      if (!fn) {
        host.textContent = "The step-by-step numbers for this layout are not in the data yet. Next: rerun step 03 (shade_yield) and step 09 so every layout carries its panel counts and the reasons panels were dropped.";
        host.className = "note";
        return;
      }
      host.className = "";
      const rows = [["Fit on the roof", fn.fit, "--solar"], ["Dropped: too shaded", -fn.shaded_out, "--grid-ink"],
        ["Dropped: weak (below cut-off)", -fn.weak, "--off-weak"], ["Dropped: loose (in no big enough block)", -fn.loose, "--off-loose"], ["Kept", fn.kept, "--st-3"]];
      const max = Math.max(1, fn.fit);
      for (const [label, n, col] of rows) {
        const r = el("div", { class: "frow" }, host);
        el("span", { class: "flabel", text: label }, r);
        const bar = el("span", { class: "fbar" }, r);
        const i = el("i", {}, bar);
        i.style.width = (Math.abs(n) / max * 100) + "%"; i.style.background = css(col);
        el("b", { class: "num", text: (n > 0 ? "" : n < 0 ? "−" : "") + fmt(Math.abs(n)) }, r);
      }
      for (const [col, t] of [["--off-weak", "weak: below the cut-off"], ["--off-loose", "loose: good, but in no big enough block"]]) {
        const sp = el("span", {}, lg);
        const sw = el("i", {}, sp); sw.style.background = css(col);
        sp.appendChild(document.createTextNode(t));
      }
    }

    // hand-checked skylights (step 02 manual_rectangles.geojson): dashed blue, never panels
    function drawObstacles(list, svg, X, Y, halo) {
      for (const o of list || []) {
        const d = "M" + o.c.map((q) => X(q[0]).toFixed(1) + "," + Y(q[1]).toFixed(1)).join("L") + "Z";
        if (halo) el("path", { d, fill: "none", stroke: halo, "stroke-width": 3.5, "stroke-linejoin": "round", "pointer-events": "none" }, svg);
        const r = el("path", { d, fill: "rgb(30 143 204 / 0.15)", stroke: css("--skylight"), "stroke-width": 1.6, "stroke-dasharray": "4 2.5", "stroke-linejoin": "round", tabindex: 0 }, svg);
        r.addEventListener("pointermove", (evt) => showTip(evt, "Skylight · no panels", [{ value: fmt(o.area_m2) + " m²", label: o.what || o.name }]));
        r.addEventListener("pointerleave", hideTip);
      }
    }

    // a South layout (12 Dec 2026) from cep9_owner.json: lon/lat outline, usable roof, panels and the real plant's blocks,
    // drawn on a local flat projection; darker = more kWh, on the same colour steps as the East-West plans
    function drawSouth(v) {
      const feats = v.geojson.features, rings = (fc) => ((fc && fc.features) || []).flatMap((f) => f.geometry.type === "Polygon" ? [f.geometry.coordinates[0]] : f.geometry.coordinates.map((p) => p[0]));
      const outl = rings(owner.outline), use = rings(owner.usable), real = ((owner.real && owner.real.outline && owner.real.outline.features) || []).filter((f) => f.properties.in_use !== false).map((f) => f.geometry.coordinates[0]);
      const all = [...outl, ...feats.map((f) => f.geometry.coordinates[0])].flat();
      const lat0 = all.reduce((a, q) => a + q[1], 0) / all.length, kx = 111320 * Math.cos((lat0 * Math.PI) / 180), ky = 110540;
      const xs = all.map((q) => q[0] * kx), ys = all.map((q) => q[1] * ky);
      const x0 = Math.min(...xs) - 2, x1 = Math.max(...xs) + 2, y0 = Math.min(...ys) - 2, y1 = Math.max(...ys) + 2;
      const scale = 300 / Math.max(x1 - x0, y1 - y0);
      const g = frame($("panels"), (x1 - x0) * scale + 20, (y1 - y0) * scale + 20, { l: 10, r: 10, t: 10, b: 10 });
      g.svg.setAttribute("aria-label", `Panel plan, ${nameOf(v)}, Institut Quatre Cantons (CEP9)`);
      const P = (q) => (10 + (q[0] * kx - x0) * scale).toFixed(1) + "," + (10 + (y1 - q[1] * ky) * scale).toFixed(1);
      const d = (r) => "M" + r.map(P).join("L") + "Z";
      for (const r of outl) el("path", { d: d(r), fill: css("--paper-2"), stroke: css("--ink-3"), "stroke-width": 1.2 }, g.svg);
      for (const r of use) el("path", { d: d(r), fill: css("--solar-soft"), stroke: "none" }, g.svg);
      const ks = Object.values(owner.layouts).filter((x) => x.orientation === "south" && x.panel_wp === v.panel_wp).flatMap((x) => x.geojson.features.map((f) => f.properties.kwh));
      const kmin = Math.min(...ks), kmax = Math.max(...ks), seq = ["--seq-2", "--seq-3", "--seq-4", "--seq-5"].map(css);
      for (const f of feats) {
        const k = f.properties.kwh, tt = kmax > kmin ? (k - kmin) / (kmax - kmin) : 1;
        const r = el("path", { d: d(f.geometry.coordinates[0]), fill: seq[Math.min(3, Math.floor(tt * 4))], stroke: css("--panel"), "stroke-width": 0.6 }, g.svg);
        r.addEventListener("pointermove", (evt) => showTip(evt, "Panel", [{ value: fmt(k) + " kWh/yr", label: "" }]));
        r.addEventListener("pointerleave", hideTip);
      }
      for (const r of real) {
        el("path", { d: d(r), fill: "none", stroke: css("--panel"), "stroke-width": 3, "pointer-events": "none" }, g.svg);
        el("path", { d: d(r), fill: "none", stroke: css("--actual"), "stroke-width": 1.4, "pointer-events": "none" }, g.svg);
      }
      const vk = feats.map((f) => f.properties.kwh);
      $("panel-note").textContent = `${fmt(Math.min(...vk))} to ${fmt(Math.max(...vk))} kWh a year per panel. Rows facing south (azimuth ${fmt(owner.south.azimuth_deg)}°), tilted ${fmt(v.tilt_deg)}°, mean shade loss ${pct(v.mean_shade_loss)}. ${owner.south.note}`;
      const host = $("funnel");
      host.className = "note"; host.textContent = "The step-by-step panel counts (fit, shaded, weak, loose) are worked out for the East-West layouts only.";
      $("funnel-legend").replaceChildren();
    }

    function drawActual(v) {
      const host = $("panels");
      const ph = v.photo, b = ph ? ph.bounds_25831 : null;
      const pts = v.traced.flatMap((t) => t.c);
      const [x0, y0, x1, y1] = b || [Math.min(...pts.map((q) => q[0])) - 5, Math.min(...pts.map((q) => q[1])) - 5,
        Math.max(...pts.map((q) => q[0])) + 5, Math.max(...pts.map((q) => q[1])) + 5];
      const scale = 300 / Math.max(x1 - x0, y1 - y0);
      const g = frame(host, (x1 - x0) * scale, (y1 - y0) * scale, { l: 0, r: 0, t: 0, b: 0 });
      g.svg.setAttribute("aria-label", "Roof photo with the real panel blocks outlined");
      if (ph) el("image", { href: /^(data:|https?:)/.test(ph.file) ? ph.file : "data/" + ph.file, x: 0, y: 0, width: (x1 - x0) * scale, height: (y1 - y0) * scale, preserveAspectRatio: "none" }, g.svg);
      const X = (x) => (x - x0) * scale, Y = (y) => (y1 - y) * scale;
      for (const t of v.traced) {
        const d = "M" + t.c.map((q) => X(q[0]).toFixed(1) + "," + Y(q[1]).toFixed(1)).join("L") + "Z";
        el("path", { d, fill: "none", stroke: "#fff", "stroke-width": 4, "stroke-linejoin": "round" }, g.svg);
        // blocks marked in_use false (CEP9 block A) are greyed out: real panels, assumed to be a separate system, not in CEP9's 108
        const off = t.in_use === false;
        const r = el("path", { d, fill: off ? "rgb(140 140 140 / 0.30)" : "rgb(224 122 95 / 0.18)", stroke: off ? "#8c8c8c" : css("--actual"), "stroke-width": 2, "stroke-dasharray": off ? "4 3" : null, "stroke-linejoin": "round", tabindex: 0 }, g.svg);
        r.addEventListener("pointermove", (evt) => off
          ? showTip(evt, "Separate system, not in CEP9 108 panels", [{ value: "Block " + (t.block || "A"), label: t.note || "" }])
          : showTip(evt, "Real panel block", [{ value: fmt(t.area_m2) + " m²", label: t.name }]));
        r.addEventListener("pointerleave", hideTip);
      }
      drawObstacles(v.obstacles, g.svg, X, Y, "#fff");
      const used = v.traced.filter((t) => t.in_use !== false), off = v.traced.length - used.length;
      const area = used.reduce((a, t) => a + t.area_m2, 0);
      const diff = v.model_kwh_per_kwp ? (v.model_kwh_per_kwp / v.kwh_per_kwp - 1) : null;
      const ob = v.obstacles || [];
      if ($("block-a-note")) $("block-a-note").hidden = !off;
      $("panels-key").textContent = "pink = real panel blocks" + (off ? "; grey = real panels, assumed to be a separate system: not part of CEP9's 108 panels and not counted in any figure here" : "") + (ob.length ? "; blue dashed = skylights (no panels)" : "");
      $("panel-note").textContent = `Outlined: ${used.length} panel rectangles (${fmt(area)} m²) found by ${v.traced_by}. Not yet checked against an installer plan. ` +
        (ob.length ? `Blue dashed: ${ob.length} skylights (${fmt(ob.reduce((a, o) => a + o.area_m2, 0))} m²), checked by eye on the photo; no panels go there in any layout. ` : "") +
        (v.model_kwh_per_kwp ? `On these spots our model gives ${fmt(v.model_kwh_per_kwp)} kWh per kWp, against ${fmt(v.kwh_per_kwp)} reported (${diff >= 0 ? "+" : ""}${pct(diff)}), from the ${v.model_panels_on_blocks} model panels inside the blocks.` : "") +
        (ph ? ` Photo: ${ph.source}.` : "");
    }

    draw();
  }

  // CEP9's hourly file, the one the owner tabs read (data/hourly/cep9.json): loaded once for the day charts below
  let cep9Hourly = null;
  const hourlyCep9 = () => (cep9Hourly = cep9Hourly || fetch("data/hourly/cep9.json").then((r) => { if (!r.ok) throw new Error("hourly/cep9.json"); return r.json(); }));
  const failNote = (id) => () => { const n = $(id); if (n) n.textContent = "The hourly data (data/hourly/cep9.json) could not be loaded."; };

  // 12 Dec 2026: the Energy to spare tab's day chart (hourly-charts.js), always Institut Quatre Cantons (CEP9), the real
  // plant: Production, Host consumption and the shaded Spare solar, on its three days (open weekday, closed weekend
  // day, August weekday)
  function hourlyComparison() {
    if (!window.HourlyCharts) return;
    hourlyCep9().then((H) => {
      const scen = H.scenarios.includes("base") ? "base" : H.scenarios[0];
      HourlyCharts.drawDay({ section: "production-card", options: "production-daypick", chart: "production-demand-chart",
        legend: "production-demand-legend", note: "production-demand-note" }, "research-cep9", HourlyCharts.spareDaySource(H, scen, H.layout));
    }).catch(failNote("production-demand-note"));
  }

  function surplus(D) {
    const F = D.facts;
    const kind = D.meta.host_kind || "building", hl = D.meta.host_label || "The host";
    $("surplus-lede").textContent = `${hl} (a ${kind} using about ${fmt(F.host_use_kwh.v)} kWh a year) uses ${pct(F.host_self_share.v)} of the solar itself. The other ${fmt(F.surplus_kwh.v)} kWh a year is spare, and ${fmt(F.surplus_weekend_kwh.v)} kWh of it comes at weekends, when the ${kind} is closed.`;
    const SP = D.host.spare;
    if (!SP) return;
    // every view uses the same kWh colour steps (COLOUR_KWH in step09_publish_report/site_views.py), so they compare
    const cuts = SP.colour_kwh;                                     // e.g. [0, 10, 20, 30]
    const steps = ["--seq-0", "--seq-2", "--seq-3", "--seq-4", "--seq-5"].map(css);
    const colorOf = (v) => (v < 0.05 ? steps[0] : steps[1 + Math.min(cuts.length - 1, cuts.slice(1).filter((c) => v >= c).length)]);
    const keys = Object.keys(SP.views);
    let view = keys[0];
    const seg = $("spare-view");
    seg.replaceChildren();
    for (const k of keys) {
      const b = el("button", { type: "button", "aria-pressed": String(k === view), "data-v": k, text: SP.views[k].label }, seg);
      b.addEventListener("click", () => { view = k; for (const x of seg.children) x.setAttribute("aria-pressed", String(x === b)); draw(); });
    }
    const days = SP.days;
    const nd = days.length;
    const m = { l: 48, t: 22, b: 44 }, ch = 7, H = m.t + 24 * ch + m.b;
    let W = 730;

    function draw() {
      const V = SP.views[view];
      W = shownNarrow($("heatmap")) || 730;      // 14 Dec 2026 (phone): true-pixel text, as frame(..., true)
      const f = frame($("heatmap"), W, H, { l: m.l, r: 6, t: m.t, b: m.b });
      const cw = (W - m.l - 6) / nd;
      const top = m.t, bottom = m.t + 24 * ch;
      // school holidays: a labelled band above the grid and thin lines down it
      for (const hday of SP.holidays) {
        const i0 = days.findIndex((d) => d.date === hday.from), i1 = days.findIndex((d) => d.date === hday.to);
        if (i0 < 0 || i1 < 0) continue;
        const x0 = m.l + i0 * cw, x1 = m.l + (i1 + 1) * cw;
        el("rect", { x: x0, y: 4, width: x1 - x0, height: 12, fill: css("--accent-soft"), stroke: css("--accent"), "stroke-width": 0.6 }, f.svg);
        if (x1 - x0 > 40) el("text", { x: (x0 + x1) / 2, y: 13.5, "text-anchor": "middle", text: hday.name }, f.svg);
        for (const x of [x0, x1]) el("line", { x1: x, x2: x, y1: 16, y2: bottom, stroke: css("--accent"), "stroke-width": 0.8, "stroke-dasharray": "2 2" }, f.svg);
      }
      const g = el("g", {}, f.svg);
      V.grid.forEach((day, d) => day.forEach((v, h) => {
        el("rect", { x: m.l + d * cw, y: top + h * ch, width: cw + 0.3, height: ch + 0.3, fill: colorOf(v) }, g);
      }));
      // weekends: a row of marks under the grid
      days.forEach((d, i) => { if (d.weekend) el("rect", { x: m.l + i * cw, y: bottom + 3, width: Math.max(cw, 1.2), height: 5, fill: css("--ink-3") }, f.svg); });
      // hour labels centred on their row (row h = h:00 to h+1:00, local time)
      for (let h = 0; h < 24; h += (W < 500 ? 6 : 3)) el("text", { x: m.l - 6, y: top + (h + 0.5) * ch + 4, "text-anchor": "end", text: String(h).padStart(2, "0") + ":00" }, f.svg);
      days.forEach((d, i) => { if (d.date.endsWith("-01")) el("text", { x: m.l + i * cw + 2, y: H - 14, text: MONTHS[+d.date.slice(5, 7) - 1] }, f.svg); });
      const hit = el("rect", { x: m.l, y: top, width: nd * cw, height: 24 * ch, fill: "transparent" }, f.svg);
      hit.addEventListener("pointermove", (evt) => {
        const r = f.svg.getBoundingClientRect();
        const d = Math.max(0, Math.min(nd - 1, Math.floor((((evt.clientX - r.left) / r.width) * W - m.l) / cw)));
        const h = Math.max(0, Math.min(23, Math.floor((((evt.clientY - r.top) / r.height) * H - top) / ch)));
        const day = days[d];
        const type = day.weekend ? " (weekend)" : day.holiday ? ` (${day.holiday} holidays)` : " (weekday)";
        const hh = (x) => String(x).padStart(2, "0") + ":00";
        showTip(evt, `${day.day}${type} · ${hh(h)}-${hh((h + 1) % 24)}`, [{ value: fmt(V.grid[d][h], 1) + " kWh", label: V.label.toLowerCase() }]);
      });
      hit.addEventListener("pointerleave", hideTip);
      const lg = $("heat-legend");
      lg.replaceChildren();
      const names = ["0", `under ${cuts[1]}`, ...cuts.slice(1, -1).map((c, i) => `${c}-${cuts[i + 2]}`), `${cuts[cuts.length - 1]}+ kWh`];
      steps.forEach((c, i) => { const s = el("span", {}, lg); el("i", { style: "background:" + c }, s); s.appendChild(document.createTextNode(names[i])); });
      const we = el("span", {}, lg); el("i", { style: "background:" + css("--ink-3") + ";height:5px" }, we); we.appendChild(document.createTextNode("Sat/Sun (row under the grid)"));
      const ho = el("span", {}, lg); el("i", { style: "background:" + css("--accent-soft") + ";border:1px solid " + css("--accent") }, ho); ho.appendChild(document.createTextNode("school holidays"));
      el("span", { class: "small", text: `kWh in one hour, same colours in every view. ${SP.time_note}` }, lg);
      $("heat-sentence").textContent = V.sentence;
      $("heat-total").textContent = V.label + ": " + fmt(V.total_kwh) + " kWh a year, or " + pct(V.share_of_solar) + " of the roof solar.";
    }
    draw();
  }

  // 12 Dec 2026: Institut Quatre Cantons (CEP9): solar and members' use across a day, from data/hourly/cep9.json (the
  // owner tabs' file), on its three days. Solar = Production #d5a532 (filled); the host = Host consumption #438766, dashed,
  // drawn on top (Institut Maria Espinalt uses the same 2018 school average, so the two lines overlap); each member in
  // its map colour (MEMBER).
  const HOST_LINE = "#438766", SOLAR = "#d5a532";
  function neighbours(D) {
    $("nb-eyebrow").textContent = "4 - How is energy shared with neighbours · Institut Quatre Cantons (CEP9)";
    $("nb-lede").textContent = "Compare the members' hourly use with the solar of the real plant. Demand is estimated, not metered; the members are CEP9's real members.";
    const B = D.buildings;
    const labelOf = (b) => (b.id === "host" ? PROJECT.cep9 + " (host)" : (MEMBER[b.id] || {}).name || b.label);
    const colorOf = (b) => (b.id === "host" ? HOST_LINE : (MEMBER[b.id] || {}).color || css("--ink-3"));
    let day = "open_weekday";
    function draw(H) {
      const d = H.days[day], scen = H.scenarios.includes("base") ? "base" : H.scenarios[0];
      const solar = d.production_kwh, host = d.demand_kwh[scen];
      const members = B.filter((b) => b.id !== "host" && d.partner_demand_kwh && d.partner_demand_kwh[b.id]);
      const f = frame($("profiles"), 720, 280, { l: 44, r: 10, t: 24, b: 26 }, true);
      f.svg.setAttribute("aria-label", `${PROJECT.cep9}: solar and members' use, ${d.label}`);
      const all = [solar, host, ...members.map((b) => d.partner_demand_kwh[b.id])];
      const max = niceMax(Math.max(...all.flat()));
      yAxis(f, max, 4, (v) => fmt(v, max < 5 ? 1 : 0), "kWh per hour");
      hourAxis(f, 24);
      const area = linePath(solar, f, max, 24) + `L${f.m.l + (23.5 / 24) * f.iw},${f.m.t + f.ih}L${f.m.l + (0.5 / 24) * f.iw},${f.m.t + f.ih}Z`;
      el("path", { d: area, fill: SOLAR, "fill-opacity": 0.22, stroke: SOLAR, "stroke-width": 2 }, f.svg);
      for (const b of members) el("path", { d: linePath(d.partner_demand_kwh[b.id], f, max, 24), fill: "none", stroke: colorOf(b), "stroke-width": 2 }, f.svg);
      el("path", { d: linePath(host, f, max, 24), fill: "none", stroke: HOST_LINE, "stroke-width": 2.5, "stroke-dasharray": "6 4" }, f.svg);
      crosshair(f, 24, (i) => String(i).padStart(2, "0") + ":00 · " + d.label,
        (i) => [{ value: fmt(solar[i], 1) + " kWh", label: "Production", color: SOLAR }, { value: fmt(host[i], 1) + " kWh", label: labelOf({ id: "host" }), color: HOST_LINE },
          ...members.map((b) => ({ value: fmt(d.partner_demand_kwh[b.id][i], 1) + " kWh", label: labelOf(b), color: colorOf(b) }))]);
      const lg = $("profiles-legend");
      legend(lg, [{ label: "Production (solar)", color: SOLAR }, { label: labelOf({ id: "host" }) + ", dashed", color: HOST_LINE, line: true },
        ...members.map((b) => ({ label: labelOf(b), color: colorOf(b), line: true }))]);
      const same = members.find((b) => b.id === "maria_espinalt");
      if (same) el("span", { class: "small", text: "Institut Quatre Cantons and Institut Maria Espinalt use the same school average, so their lines overlap." }, lg);
      $("profiles-note").textContent = `${d.day}. Production = the real plant's modelled hourly solar (data/hourly/cep9.json). Each building's use is estimated, not metered (${H.demand_source}).`;
    }
    const seg = $("memberday");
    hourlyCep9().then((H) => {
      seg.replaceChildren();
      for (const k of Object.keys(H.days)) {
        const b = el("button", { type: "button", "aria-pressed": String(k === day), "data-v": k, text: H.days[k].label }, seg);
        b.addEventListener("click", () => { day = k; for (const x of seg.children) x.setAttribute("aria-pressed", String(x === b)); draw(H); });
      }
      draw(H);
    }).catch(failNote("profiles-note"));
    // list
    const colors = B.map(colorOf);
    const list = $("blist");
    B.forEach((b, i) => {
      const r = el("div", { class: "brow" }, list);
      el("span", { class: "dot", style: "background:" + (b.id === "host" ? HOST_MAP : colors[i]) }, r);
      const t = el("div", {}, r);
      el("div", { text: labelOf(b) }, t);
      el("div", { class: "meta", text: (b.id === "host" ? "Host · " : (b.distance_label === "location private" ? "location private · " : b.distance_label + " away · ")) + (b.kind_label || b.kind) + " · " + (b.source.startsWith("proxy") ? "estimated use" : b.source) }, t);
      // 12 Dec 2026: the type the site shows (kind_label), with the day-shape assumption in grey when it differs
      if (b.kind_note) el("small", { class: "kind-note", text: b.kind_note }, t);
      el("div", { class: "num", text: fmt(b.yearly_kwh) + " kWh/yr" }, r);
    });
    reachMap();
  }

  // 12 Dec 2026: "Within reach" is a street map like Step 1's (ICGC base map): the Institut's outline and the real
  // outlines of Can Felipa, the Llevant fire station and Institut Maria Espinalt (data/cep9_sharing.geojson), in the
  // owner tabs' map colours, the tool's default 100 m reach, labels pushed away from the group's centre so they do not
  // overlap. The 30 homes have no marker: their locations are private.
  function reachMap() {
    const note = $("map-note");
    note.textContent = "The 30 homes' locations are private. CEP9 itself shares up to 2 km.";
    if (!window.L) { $("reach-map").textContent = "The street map could not load (Leaflet unavailable)."; return; }
    fetch("data/cep9_sharing.geojson").then((r) => r.json()).then((G) => {
      const map = icgcMap("reach-map", { zoomSnap: 0.25 });
      map.fitBounds(L.geoJSON(G).getBounds(), { paddingTopLeft: [110, 50], paddingBottomRight: [70, 50] });    // a view first: Leaflet draws shapes only on a map with one
      const layer = L.featureGroup().addTo(map);
      const shapes = G.features.map((f) => {
        const p = f.properties, host = p.role === "host";
        const col = host ? HOST_MAP : (MEMBER[p.id] || {}).color || NOT_PARTNER;
        const traced = p.footprint_source === "lidar";
        const name = host ? PROJECT.cep9 : (MEMBER[p.id] || {}).name || p.name;
        const g = L.geoJSON(f, { style: { color: col, weight: 2, fillColor: col, fillOpacity: 0.4, dashArray: traced ? "5 4" : null } })
          .bindPopup(`${name}<br>${p.refcat || "no cadastral ref"} · footprint: ${traced ? "LiDAR trace" : p.footprint_source}`).addTo(layer);
        return { g, name, host, col };
      });
      const centre = layer.getBounds().getCenter();
      for (const s of shapes) {
        const c = s.g.getBounds().getCenter(), dx = c.lng - centre.lng, dy = c.lat - centre.lat;
        // the host label goes left (Can Felipa, 10 m away, sits just south-east of it, its label below); the others
        // above or below, away from the group's centre, so no label runs off the map's sides
        const dir = s.host ? "left" : dy < 0 ? "bottom" : "top";
        L.marker(c, { opacity: 0, interactive: false, keyboard: false })
          .bindTooltip(s.name, { permanent: true, direction: dir, className: "map-label", offset: { left: [-6, 0], right: [6, 0], top: [0, -6], bottom: [0, 6] }[dir] }).addTo(map);
      }
      const h = shapes.find((s) => s.host);
      if (h) L.circle(h.g.getBounds().getCenter(), { radius: 100, color: css("--ink-3"), weight: 1.5, dashArray: "4 4", fill: false, interactive: false }).addTo(map);
      mapLegend($("reach-legend"), [["", HOST_MAP, PROJECT.cep9 + " (host)"],
        ...shapes.filter((s) => !s.host).map((s) => ["", s.col, s.name]), ["ring", "", "100 m: the tool's default reach"]]);
    }).catch((err) => { console.error("reachMap", err); $("reach-map").textContent = "data/cep9_sharing.geojson could not be loaded."; });
  }

  function prices(D) {
    const P = D.prices.by_local_hour, F = D.facts;
    const years = ["2023", "2024", "2025"].filter((y) => P[y]);
    const cols = { "2023": css("--s1"), "2024": css("--s2"), "2025": css("--s3") };
    const f = frame($("pricechart"), 560, 260, { l: 44, r: 10, t: 24, b: 26 }, true);
    const max = niceMax(Math.max(...years.flatMap((y) => P[y])));
    yAxis(f, max, 4, (v) => fmt(v, 2), "€/kWh");
    hourAxis(f, 24);
    years.forEach((y) => el("path", { d: linePath(P[y], f, max, 24), fill: "none", stroke: cols[y], "stroke-width": 2 }, f.svg));
    crosshair(f, 24, (i) => String(i).padStart(2, "0") + ":00 local", (i) => years.map((y) => ({ value: "€" + fmt(P[y][i], 3), label: y + " average", color: cols[y] })));
    legend($("price-legend"), years.map((y) => ({ label: y + " average", color: cols[y], line: true })));
    const t = P.typical;
    const lo = t.indexOf(Math.min(...t)), hi = t.indexOf(Math.max(...t));
    $("prices-lede").textContent = `On an average day the regulated price is lowest around ${String(lo).padStart(2, "0")}:00 (€${fmt(t[lo], 3)}/kWh) and highest around ${String(hi).padStart(2, "0")}:00 (€${fmt(t[hi], 3)}/kWh). In 2025 the evening was dearer than midday on ${F.evening_days.v} of 365 days. That gap is what a battery can earn from.`;
    const horizons = Object.entries(D.prices.model.horizons);
    const series = [
      {key:"model",label:"Gradient boosting",color:css("--s1")},
      {key:"same_hour_last_week",label:"Same hour last week",color:css("--s2")},
      {key:"typical_year",label:"Typical year",color:css("--s3")},
    ];
    const forecastMax = niceMax(Math.max(...horizons.flatMap(([,r]) => series.map(s => r[s.key].mae))));
    const forecastFrame = frame($("forecast-chart"), 620, 270, {l:58,r:16,t:30,b:32}, true);
    forecastFrame.svg.setAttribute("aria-label", "Mean absolute price error for model and two baselines across two to seven days ahead");
    yAxis(forecastFrame, forecastMax, 4, v => fmt(v, 3), "MAE · €/kWh");
    for (let i=0;i<horizons.length;i++) {
      const x=forecastFrame.m.l+((i+0.5)/horizons.length)*forecastFrame.iw;
      el("text",{x,y:forecastFrame.h-8,"text-anchor":"middle",text:horizons[i][0].replace("_days","d")},forecastFrame.svg);
    }
    for (const s of series) {
      const values=horizons.map(([,r])=>r[s.key].mae);
      el("path",{d:linePath(values,forecastFrame,forecastMax,horizons.length),fill:"none",stroke:s.color,"stroke-width":s.key==="model"?3:2},forecastFrame.svg);
      values.forEach((value,i)=>{
        const x=forecastFrame.m.l+((i+0.5)/horizons.length)*forecastFrame.iw;
        const y=forecastFrame.m.t+forecastFrame.ih-(value/forecastMax)*forecastFrame.ih;
        const dot=el("circle",{cx:x,cy:y,r:4,fill:s.color,stroke:"#fff","stroke-width":1.5},forecastFrame.svg);
        dot.addEventListener("pointermove",evt=>showTip(evt,`${i+2} days ahead`,series.map(item=>({
          value:fmt(horizons[i][1][item.key].mae,4),label:item.label,color:item.color
        }))));
        dot.addEventListener("pointerleave",hideTip);
      });
    }
    legend($("forecast-legend"),series.map(s=>({label:s.label,color:s.color,line:true})));
  }

  function demandBenchmark() {
    const host = $("demand-shape-benchmark");
    if (!host) return;
    const methods = [
      {label:"6-hour blocks",value:19.5},
      {label:"Schedule engine",value:21.4},
      {label:"GoiEner type average",value:18.5,active:true},
      {label:"Gradient boosting",value:18.4},
      {label:"Boosting + bill",value:18.4},
    ];
    const scale = 25;
    for (const method of methods) {
      const row = el("div",{class:"benchmark-row"},host);
      const label=el("span",{class:"benchmark-label",text:method.label},row);
      if (method.active) label.setAttribute("aria-label",`${method.label}, active method`);
      const track=el("div",{class:"benchmark-track"},row);
      const bar=el("i",{class:method.active?"active":""},track);
      bar.style.width=`${method.value/scale*100}%`;
      const score=el("strong",{class:"benchmark-score",text:`${method.value.toFixed(1)}%`},row);
      if(method.active) score.title="Active baseline selected for simplicity and interpretability";
    }
  }

  function drawSensitivityChart(rows, labelFor, formatMoney) {
    const host=$("roi-sensitivity-chart");
    if(!host) return;
    host.replaceChildren();
    const max=Math.max(1,...rows.flatMap(s=>[Math.abs(s.margin_low||0),Math.abs(s.margin_high||0)]));
    for(const s of rows){
      const row=el("div",{class:`sensitivity-row${s.flips?" flips":""}`},host);
      const label=el("span",{class:"sensitivity-label",text:labelFor(s.key)},row);
      if(s.flips) label.title="The leading investment option changes between the low and high input";
      const track=el("div",{class:"sensitivity-track"},row);
      el("i",{class:"sensitivity-zero"},track);
      const low=Number(s.margin_low||0), high=Number(s.margin_high||0);
      const left=Math.min(50+(low/max)*48,50+(high/max)*48);
      const width=Math.max(1,Math.abs((high-low)/max*48));
      const range=el("i",{class:`sensitivity-range ${low<0||high<0?"negative":"positive"}`},track);
      range.style.left=`${left}%`; range.style.width=`${Math.min(width,96)}%`;
      range.title=`Lead at low input: ${formatMoney(low)} · at high input: ${formatMoney(high)}`;
      el("span",{class:"sensitivity-values",text:`${formatMoney(low)} → ${formatMoney(high)}`},row);
    }
  }

  function money(D) {
    const M = D.money;
    const sel = $("pyear");
    const years = Object.keys(M.slider).sort((a, b) => (a === "typical" ? -1 : b === "typical" ? 1 : a.localeCompare(b)));
    for (const y of years) el("option", { value: y, text: y === "typical" ? "Typical (2023-25 average)" : y }, sel);
    sel.value = years[0];
    const slider = $("discount");
    slider.value = Math.round(M.default_discount * 100);
    // 12 Dec 2026 (Breno): option C (battery) stays on this page, as on the Investment tab
    const scen = D.battery.chosen_with_guests > 0 ? "with_battery" : "without_battery";
    const capex = M.capex[scen === "with_battery" ? "direct_with_battery" : "direct_no_battery"];
    const om = M.om[scen === "with_battery" ? "direct_with_battery" : "direct_no_battery"];
    function draw() {
      const d = slider.value / 100;
      $("discount-out").textContent = slider.value + "%";
      const b = M.slider[sel.value][scen];
      // same formula as step 08 owner_total_at_discount()
      const owner = b.host_saving + (1 - d) * b.guests_value + b.export;
      const guests = d * b.guests_value;
      const net = owner - om;
      const host = $("money-stats");
      host.replaceChildren();
      const items = [
        ["Owner's value a year", "€" + fmt(owner), "modelled", "host savings + sales + export"],
        ["Neighbours save a year", "€" + fmt(guests), "modelled", "all guests together"],
        ["Panels installed", "€" + fmt(capex), "assumption", (D.facts.pv_capex && D.facts.pv_capex.note) || "published market average, not a quote"],
        ["Simple payback", net > 0 ? fmt(capex / net, 1) + " years" : "never", "modelled", "after €" + fmt(om) + " upkeep a year"],
      ];
      for (const [label, value, kind, src] of items) {
        const s = el("div", { class: "stat" }, host);
        el("span", { class: "label", text: label }, s);
        el("span", { class: "value", text: value }, s);
        s.appendChild(chip({ kind, src }));
      }
      $("money-note").textContent = `Host savings €${fmt(b.host_saving)}, sales to guests €${fmt((1 - d) * b.guests_value)}, export €${fmt(b.export)}. Grid prices are the real hourly PVPC of the chosen year; export earns the wholesale price (assumption). ${scen === "with_battery" ? "Includes the battery." : "No battery, as the agent chose."}`;
    }
    slider.addEventListener("input", draw);
    sel.addEventListener("change", draw);
    draw();
  }

  function agreed(D) {
    const A = D.agreed;
    if (!A) return;
    $("agreed-card").hidden = false;
    const ours = D.sharing.typical.without.per_building || {};
    $("agreed-intro").textContent = `Our tool: every hour the agent sends the solar where it is needed, and guests pay the grid price minus ${pct(D.money.default_discount)}. CEP9: each member gets a fixed share of every hour's output, for free, the same every hour, weekends and holidays included${A.per_building.host ? `; the Institut keeps ${pct(A.per_building.host.share)}` : ""}. A share a member can't use that hour goes to the grid. Typical-year PVPC, without taxes.`;
    const t = $("agreed-table");
    t.replaceChildren();
    const hr = el("tr", {}, el("thead", {}, t));
    for (const h of ["Building", "Our tool: kWh from roof", "Our tool: saves €/yr", "CEP9: share", "CEP9: kWh used", "CEP9: saves €/yr"]) el("th", { text: h, class: h === "Building" ? "" : "n" }, hr);
    const tb = el("tbody", {}, t);
    const label = (id) => (id === "host" ? PROJECT.cep9 + " (host)" : (MEMBER[id] || {}).name || (D.buildings.find((b) => b.id === id) || { label: id }).label);
    for (const [id, r] of Object.entries(A.per_building)) {
      const o = ours[id] || {};
      const tr = el("tr", {}, tb);
      el("td", { text: label(id) + (r.dwellings ? ` (per home: ${fmt(r.per_dwelling_used_kwh)} kWh, €${fmt(r.per_dwelling_saving_eur)}; €${fmt(r.per_dwelling_saving_with_taxes_eur)} with taxes)` : "") }, tr);
      el("td", { class: "n", text: fmt(o.from_roof_kwh) }, tr);
      el("td", { class: "n", text: fmt(o.saving_eur) }, tr);
      el("td", { class: "n", text: pct(r.share) }, tr);
      el("td", { class: "n", text: fmt(r.used_kwh) }, tr);
      el("td", { class: "n", text: fmt(r.saving_eur) }, tr);
    }
    const tot = D.sharing.typical.without;
    comparisonBars($("agreed-chart"), [
      { label: "Hourly matching (modelled)", value: tot.used_share * 100, kind: "model" },
      { label: "CEP9 fixed shares", value: A.used_share * 100, kind: "measured" },
    ], 100, "% of solar used");
    $("agreed-note").textContent = `Solar used: our tool ${pct(tot.used_share)}, CEP9 terms ${pct(A.used_share)} (${fmt(A.to_grid_kwh)} kWh a year goes to the grid because a share isn't always needed). ` + (D.compare_note || "");
  }

  // 8 Dec 2026: the "review required" caution stays only while the ROI allocation is unverified or the kWh each
  // ROI route was paid for differ from the sharing results shown (site_data.roi_sharing_check, step 09).
  function roiCaution(D) {
    const box = document.querySelector("#roi .research-caution");
    if (!box) return;
    const check = D.roi_sharing_check || {};
    const routes = Object.keys(D.roi || {});
    const bad = routes.filter((k) => !(check[k] && check[k].ok));
    if (D.roi_allocation_verified && routes.length && !bad.length) {
      box.classList.add("research-checked");
      box.replaceChildren(el("p", { text: `Allocation checked against the sharing results on ${D.meta.generated}.` }));
      return;
    }
    for (const k of bad) {
      const c = check[k] || {};
      console.warn(`ROI allocation check: ${k} uses ${c.roi_kwh ?? "unknown"} kWh, sharing results show ${c.sharing_kwh ?? "unknown"} kWh (${c.sharing_field ?? "no reference"})`);
    }
  }

  // ---- step 08: 25-year return (roi.py) -----------------------------------------
  // The only maths here: re-discounting the yearly cash in and out that roi.py wrote, when the
  // discount-rate slider moves. Same formula as roi.py: running total = -capex + sum (in - out) / (1 + r)^t.
  function roi(D) {
    const R = D.roi || {};
    roiCaution(D);
    // legal_fee0 = legal since 4 Dec 2026 (no manager fee): one row, never both (8 Dec 2026)
    const keys = ["legal", "legal_fee0", "wired"].filter((k) => R[k] && !(k === "legal" && R.legal_fee0)).concat(Object.keys(R).filter((k) => !["legal", "legal_fee0", "wired"].includes(k)));
    if (!keys.length) {
      $("roi-card").replaceChildren(el("p", { class: "note", text: "No step 08 results in site_data.json yet. Run step08_compare_investment.roi, then step 09." }));
      $("roi-sens-card").hidden = true;
      return;
    }
    // 12 Dec 2026 (Breno): every option of the Investment tab, with its names (owner.js NAMES)
    const NAMES = { A: "A · Sell the surplus to the grid", B: "B · Share with neighbours", C: "C · Add a battery", "B+C": "B+C · Neighbours and a battery", REF: "CEP9 real terms" };
    const COLOR = { A: "--ink-3", B: "--s1", C: "--s2", "B+C": "--s3", REF: "--s7" };
    const LABEL = {
      panel_capex_eur_per_kwp: "Panel price, €/kWp", panel_degradation_per_yr: "Panel ageing a year", grid_compensation_eur_per_kwh: "Grid compensation, €/kWh",
      trench_and_repave_eur_per_m: "Trench and repaving, €/m", legal_manager_eur_per_member_yr: "Manager fee, € per member a year",
      battery_installed_eur_per_kwh: "Battery price, €/kWh installed", discount_rate: "Discount rate", price_escalation_per_yr: "Price change a year",
    };
    const runLabel = (k) => {
      const r = R[k];
      if (r.connection === "wired") return ROUTE.wired;
      const fee = r.costs.legal_manager_eur_per_member_yr.value;
      return `${ROUTE[k] || ROUTE.legal}, manager fee €${fmt(fee)} per member a year` + (fee === 0 && k !== "legal_hourly" ? " (CEP9's real case)" : k === "legal_hourly" ? " (what if)" : "");
    };
    const sel = $("roi-run");
    for (const k of keys) el("option", { value: k, text: runLabel(k) }, sel);
    sel.value = keys[0];
    const rate = $("roi-rate");
    const baseRate = R[keys[0]].costs.discount_rate.value;
    rate.value = baseRate * 100;
    const money = (v) => (v < 0 ? "−€" : "€") + fmt(Math.abs(v));

    function series(o, r) {
      const cum = [-o.capex_eur];
      o.cash_in.forEach((cin, i) => cum.push(cum[i] + (cin - o.cash_out[i]) / Math.pow(1 + r, i + 1)));
      const npv = cum[cum.length - 1];
      let pb = null;
      if (npv >= 0) { let last = -1; cum.forEach((v, i) => { if (v < 0) last = i; }); pb = last + 1; }
      return { cum, npv, pb };
    }

    function draw() {
      const run = R[sel.value];
      const r = rate.value / 100;
      $("roi-rate-out").textContent = fmt(rate.value, 1) + "%";
      const opts = Object.entries(run.options).filter(([k]) => NAMES[k]);
      const S = Object.fromEntries(opts.map(([k, o]) => [k, series(o, r)]));
      const choices = opts.filter(([k, o]) => !o.reference);
      const best = choices.reduce((a, b) => (S[b[0]].npv > S[a[0]].npv ? b : a))[0];
      const atBase = Math.abs(r - baseRate) < 1e-9;
      $("roi-sentence").textContent = atBase ? run.recommendation
        : `At ${fmt(rate.value, 1)}% a year the best option is ${NAMES[best]} (NPV ${money(S[best].npv)}). At the pipeline's ${fmt(baseRate * 100)}%: ${run.recommendation}`;

      // chart: one line per option, year 0..N, zero line, discounted-payback circles
      const n = S.A.cum.length - 1;
      const all = Object.values(S).flatMap((s) => s.cum);
      const lo = Math.min(0, ...all), hi = Math.max(0, ...all);
      const span = niceMax(hi - lo), step = span / 5;
      const yMin = Math.floor(lo / step) * step, yMax = Math.ceil(hi / step) * step;
      const f = frame($("roi-chart"), 720, 300, { l: 64, r: 14, t: 22, b: 28 }, true);
      const X = (t) => f.m.l + (t / n) * f.iw, Y = (v) => f.m.t + f.ih - ((v - yMin) / (yMax - yMin)) * f.ih;
      const g = el("g", { class: "grid" }, f.svg);
      for (let v = yMin; v <= yMax + 1e-6; v += step) {
        el("line", { x1: f.m.l, x2: f.m.l + f.iw, y1: Y(v), y2: Y(v) }, g);
        el("text", { x: f.m.l - 6, y: Y(v) + 4, "text-anchor": "end", text: (v < 0 ? "−" : "") + "€" + fmt(Math.abs(v) / 1000) + "k" }, f.svg);
      }
      for (let t = 0; t <= n; t += 5) el("text", { x: X(t), y: f.h - 8, "text-anchor": "middle", text: "year " + t }, f.svg);
      el("line", { x1: f.m.l, x2: f.m.l + f.iw, y1: Y(0), y2: Y(0), stroke: css("--ink"), "stroke-width": 1.4 }, f.svg);
      for (const [k, o] of opts) {
        const s = S[k];
        el("path", { d: s.cum.map((v, t) => `${t ? "L" : "M"}${X(t).toFixed(1)},${Y(v).toFixed(1)}`).join(""), fill: "none", stroke: css(COLOR[k] || "--ink-3"),
          "stroke-width": k === best ? 3.5 : 1.8, "stroke-dasharray": o.reference ? "6 4" : "none", "stroke-linejoin": "round" }, f.svg);
        if (s.pb != null) el("circle", { cx: X(s.pb), cy: Y(s.cum[s.pb]), r: 5, fill: css("--panel"), stroke: css(COLOR[k]), "stroke-width": 2.5 }, f.svg);
      }
      const hair = el("line", { y1: f.m.t, y2: f.m.t + f.ih, stroke: css("--ink-3"), "stroke-width": 1, opacity: 0 }, f.svg);
      const hit = el("rect", { x: f.m.l, y: f.m.t, width: f.iw, height: f.ih, fill: "transparent" }, f.svg);
      hit.addEventListener("pointermove", (evt) => {
        const b = f.svg.getBoundingClientRect();
        const t = Math.max(0, Math.min(n, Math.round((((evt.clientX - b.left) / b.width) * f.w - f.m.l) / f.iw * n)));
        hair.setAttribute("x1", X(t)); hair.setAttribute("x2", X(t)); hair.setAttribute("opacity", 0.6);
        showTip(evt, "Year " + t, opts.map(([k]) => ({ value: money(S[k].cum[t]), label: NAMES[k], color: css(COLOR[k]) })));
      });
      hit.addEventListener("pointerleave", () => { hideTip(); hair.setAttribute("opacity", 0); });
      legend($("roi-legend"), opts.map(([k, o]) => ({ color: css(COLOR[k]), line: true,
        label: `${NAMES[k]}${o.battery_kwh ? " " + fmt(o.battery_kwh) + " kWh" : ""}: NPV ${money(S[k].npv)}${S[k].pb != null ? ", pays back in year " + S[k].pb : ", never pays back"}` })));
      $("roi-chart-note").textContent = `Each line starts below zero at the cost on day one and climbs as the yearly money comes in, discounted at ${fmt(rate.value, 1)}% a year. Where a line crosses zero the option has paid back (circle). The end of each line, year ${n}, is its NPV. Dips are replacements: the inverter in year 13, a battery every few years. Thick line: the best option at this rate. Dashed: CEP9's real terms, for comparison only.`;

      // table
      const t = $("roi-table");
      t.replaceChildren();
      const hr = el("tr", {}, el("thead", {}, t));
      for (const h of ["Option", "Cost on day one", "Own use, year 1", "Guests pay, year 1", "Grid, year 1", "Lost to the cap", "NPV", "ROI over 25 y*", "Simple payback", "Discounted payback"])
        el("th", { text: h, class: h === "Option" ? "" : "n" }, hr);
      const tb = el("tbody", {}, t);
      for (const [k, o] of opts) {
        const tr = el("tr", { class: k === best ? "pick" : "" }, tb);
        el("td", { text: NAMES[k] + (o.battery_kwh ? ` (${fmt(o.battery_kwh)} kWh)` : "") }, tr);
        for (const v of [money(o.capex_eur), money(o.year1.own_use_eur), money(o.year1.guest_sales_eur), money(o.year1.grid_income_eur), money(o.grid_lost_to_cap_eur),
          money(S[k].npv), pct(o.roi_lifetime), o.simple_payback_y ? fmt(o.simple_payback_y, 1) + " y" : "never", S[k].pb != null ? "year " + S[k].pb : "never"])
          el("td", { class: "n", text: v }, tr);
      }
      const be = run.break_even;
      const cp = (run.options.B || {}).connection_parts || {};
      $("roi-breakeven").textContent = `*ROI over 25 years is not discounted; NPV and the discounted payback are. ` +
        `Lost to the cap: up to 100 kW, exports earn €${fmt(run.costs.grid_compensation_eur_per_kwh.value, 2)} per kWh, but never more in a month than the host's own grid bill; the rest is lost. ` +
        (be.battery_eur_per_kwh == null ? "A battery doesn't pay even if free. " : `A battery pays only below €${fmt(be.battery_eur_per_kwh)} per kWh installed (today €${fmt(run.costs.battery_installed_eur_per_kwh.value)}). `) +
        (be.max_cable_m == null ? "" : be.max_cable_m <= 0 ? "Wires never beat selling to the grid. " : `Wires pay only with less than ${fmt(be.max_cable_m)} m of cable in total`) +
        (run.connection === "wired" ? ` (this run assumes ${fmt(run.cable_m)} m: ${run.cable_m_source}; ${fmt(cp.guest_buildings)} connection kits, one per building).` : ".") +
        (run.connection === "legal" && cp.members ? ` Legal route: a net meter (€${fmt(cp.net_meter_eur)}) and a manager fee for ${fmt(cp.members)} members (each home is a member): €${fmt(cp.manager_eur_per_year)} a year.` : "");

      // sensitivity table
      const st = $("roi-sens");
      st.replaceChildren();
      const sh = el("tr", {}, el("thead", {}, st));
      for (const h of ["Cost", "Low → high", `Lead of ${run.recommended} at low`, "at high", "Best at low / high"]) el("th", { text: h, class: h === "Cost" ? "" : "n" }, sh);
      const sb = el("tbody", {}, st);
      const sens = run.sensitivity;
      for (const s of sens) {
        const tr = el("tr", { class: s.flips ? "pick" : "" }, sb);
        el("td", { text: (LABEL[s.key] || s.key) + (s.flips ? " · changes the answer" : "") }, tr);
        const unit = (run.costs[s.key] || {}).unit;
        const fv = (v) => (unit === "fraction" ? fmt(v * 100, 1) + "%" : "€" + fmt(v, Math.abs(v) < 1 ? 2 : 0));
        for (const v of [`${fv(s.low)} → ${fv(s.high)}`, money(s.margin_low), money(s.margin_high), `${s.recommended_low} / ${s.recommended_high}`]) el("td", { class: "n", text: v }, tr);
      }
      drawSensitivityChart(sens, key => LABEL[key] || key, money);
      $("roi-warnings").textContent = "Notes: " + run.warnings.join(" ");
    }
    sel.addEventListener("change", draw);
    rate.addEventListener("input", draw);
    draw();
  }

  // ---- Sources (12 Dec 2026) ----------------------------------------------------------------------------------
  // The rows still come from Project Notes/references/SOURCES.md (site_data.json sources, via step 09); this page only
  // regroups them: 12 key sources on top, then one closed drop-down per topic. Each source: its name as the link, the
  // organisation and date in grey (else the link's site and "n.d."), one short sentence of what it backs up, the rest
  // under "More about this source".
  const KEY_SOURCES = [
    { name: "CEP9 Poblenou energy community presentation", org: "CEP9 / elpoblenou.cat", date: "Oct 2024", url: "https://elpoblenou.cat/wp-content/uploads/2024/10/presentacio-CEP9_v2.pptx.pdf",
      backs: "The real plant: 108 panels, 58.32 kWp, about 73,750 kWh a year, and its members.", match: /^CEP9 Poblenou energy community presentation/ },
    { name: "CEP9, email from César Ochoa (chair of CEP9)", org: "CEP9", date: "27 Nov 2026 · private, not published", url: null,
      backs: "CEP9's fixed split (30/13/13/14/30) and where the panel blocks are.", match: /^\[CEP9, 27 Nov 2026\]/ },
    { name: "RD 244/2019 shared self-consumption, consolidated text", org: "BOE", date: "consolidated text", url: "https://www.boe.es/buscar/act.php?id=BOE-A-2019-5089",
      backs: "The legal route: collective self-consumption with agreed shares.", match: /^RD 244\/2019, consolidated text/ },
    { name: "Orden TED/1247/2021 (hourly coefficients)", org: "BOE", date: "16 Nov 2021", url: "https://www.boe.es/boe/dias/2021/11/16/pdfs/BOE-A-2021-18706.pdf",
      backs: "Shares that change hour by hour are allowed.", match: /^Hourly coefficients are legal/, keepRow: true },
    { name: "Guía profesional de tramitación del autoconsumo colectivo v2.1", org: "IDAE", date: "Jul 2024", url: null,
      backs: "Collective self-consumption needs a net generation meter.", match: /^\[IDAE Guía Autoconsumo Colectivo\]/ },
    { name: "PVGIS non-interactive API", org: "European Commission, Joint Research Centre", date: "n.d.", url: "https://joint-research-centre.ec.europa.eu/photovoltaic-geographical-information-system-pvgis/getting-started-pvgis/api-non-interactive-service_en",
      backs: "Hour-by-hour solar for a typical year.", match: /^PVGIS non-interactive API/ },
    { name: "Territorial LiDAR, 3rd coverage 2021-2023", org: "Institut Cartogràfic i Geològic de Catalunya", date: "2021-2023",
      url: "https://www.icgc.cat/en/Geoinformation-and-Maps/Data-and-products/Digital-twins-Elevations/Territorial-LiDAR",
      backs: "Roof shape, obstacles and shade from nearby buildings.", match: /^Territorial LiDAR, 3rd coverage 2021-2023, Institut Cartogr/ },
    { name: "Catastro INSPIRE Buildings WFS", org: "Dirección General del Catastro", date: "n.d.", url: "https://ovc.catastro.meh.es/INSPIRE/wfsBU.aspx",
      backs: "Building outlines, building parts and floors.", match: /^Catastro Consulta_DNPRC/ },
    { name: "Consums Energètics Edificis 2008-2018", org: "Ajuntament de Barcelona", date: "Feb 2020", url: null,
      backs: "2018 electricity use by type of municipal building (the members' yearly use).", match: /^\[Consums Energètics Edificis 2008-2018\]/ },
    { name: "EMAS VOPI4 Declaración ambiental 2024, p. 75", org: "Generalitat de Catalunya", date: "2024", url: "https://www.gencat.cat/mediamb/declaracions_ambientals/ES-CAT-000320.pdf",
      backs: "Office electricity per m² (79 / 97 / 115 kWh/m², low / base / high).", match: /^\[EMAS VOPI4 offices\]/ },
    { name: "GoiEner smart meter data", org: "Scientific Data", date: "2024", url: "https://www.nature.com/articles/s41597-023-02846-0",
      backs: "Hourly demand shapes by building type.", match: /^GoiEner smart meters data, Scientific Data/ },
    { name: "REE REData API (PVPC prices 2023-2025)", org: "Red Eléctrica", date: "2023-2025 data", url: "https://www.ree.es/es/apidatos",
      backs: "Hourly regulated (PVPC) prices for 2023, 2024 and 2025.", match: /^\[REE\]/ },
  ];
  // not behind any number on the site (12 Dec 2026); kept in SOURCES.md
  const DROP_SOURCES = [/^\[Forbes España\]/, /^Merca2/, /^\[Modo Energy\]/, /^OMIEData/, /^Hugging Face: hsilvosa/, /^Acciona: SelvaMar/,
    /^Aretian/, /^Madrid open data/, /^\(Legacy placement\)/, /^CEP9 plant size: our 85-panel/];
  const SOURCE_GROUPS = [
    ["laws", "Energy sharing laws and rules"], ["prices", "Electricity prices and tariffs"], ["demand", "Building demand and demand scenarios"],
    ["roofs", "Roofs, buildings and solar"], ["costs", "Costs and investment"], ["battery", "Battery options (kept for reference)"],
    ["context", "CEP9 and Barcelona context"], ["assumptions", "Our assumptions"]];
  function sourceGroup(title, name) {
    if (/^Electricity prices|^Prices we computed/.test(title)) return "prices";
    if (/^Batteries/.test(title)) return "battery";
    if (/^Law/.test(title)) return "laws";
    if (/^Demand datasets/.test(title)) return "demand";
    if (/^Assumptions/.test(title)) return /^(Legal route|Hourly coefficients are legal|No member cap on the legal route|No B\+C)/.test(name) ? "laws" : "assumptions";
    if (/^Costs/.test(title)) return /compensación\]/.test(name) ? "laws" : "costs";
    if (/^Surplus/.test(title)) return /^\[Breno photo check/.test(name) ? "roofs" : /^Madrigal/.test(name) ? "laws" : "context";
    if (/^Datasets we could use/.test(title)) return /heritage/i.test(name) ? "roofs" : /^Reonic/.test(name) ? "battery" : /^(APPA|NREL)/.test(name) ? "costs" : "demand";
    if (/^Test sites/.test(title)) return /^(Open Data BCN: electricity|Building Data Genome)/.test(name) ? "demand" : "context";
    if (/^Schools and sports/.test(title)) return /^(\[ICAEN|Pools)/.test(name) ? "demand" : "roofs";
    return "context";
  }
  const MONTH_RE = /\b(?:\d{1,2} )?(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]* (?:19|20)\d{2}\b|\b(?:19|20)\d{2}(?:-(?:19|20)\d{2})?\b/;
  const noUrls = (t) => t.replace(/https?:\/\/\S+/g, "").replace(/\s{2,}/g, " ").trim();
  const siteOf = (u) => { try { return new URL(u).hostname.replace(/^www\./, ""); } catch (e) { return ""; } };
  function firstSentence(t) {
    const m = /^(.{20,}?[.;])\s+(?=[A-Z(])/.exec(t);
    return m ? [m[1], t.slice(m[0].length)] : [t, ""];
  }
  function parseSource(title, header, row) {
    const box = document.createElement("div");
    box.innerHTML = row[0];
    const link = box.querySelector("a[href]");
    const full = box.textContent.trim();
    // a link whose text is only an identifier (doi:..., a URL): the name is the rest of the cell (authors and title)
    const idLink = link && /^(doi:|https?:)/i.test(link.textContent.trim());
    let name = noUrls((link && !idLink ? link.textContent : full.replace(idLink ? link.textContent : "", "")).replace(/^\[[^\]]+\]\s*/, "").replace(/\*/g, "")).replace(/[\s.,]+$/, "");
    const three = header.length >= 3;
    const assumption = /^Assumption/.test(header[0]);
    const cell = (i) => { const d = document.createElement("div"); d.innerHTML = row[i] || ""; return d; };
    const body = cell(1);
    for (const a of body.querySelectorAll("a[href]")) if (/^https?:/.test(a.textContent.trim())) a.textContent = siteOf(a.href) || "link";
    const [backs, rest] = firstSentence(noUrls(body.textContent.trim()));
    let meta;
    if (assumption) meta = "ASSUMPTION · " + noUrls(cell(2).textContent.trim());
    else if (three) meta = "computed by us · " + noUrls(cell(2).textContent.trim());
    else {
      const org = idLink ? name.split("(")[0].trim().replace(/,$/, "") : /^[^:]{3,60}:/.test(name) ? name.split(":")[0]
        : siteOf(link && link.href) || (/^(Breno|Our own|Same five)/.test(name) ? "Rooftops (Re)Powered team" : "no link");
      meta = `${org} · ${(MONTH_RE.exec(full) || ["n.d."])[0]}`;
    }
    return { name, url: link ? link.href : null, meta, backs, rest: rest ? body.innerHTML : "", assumption, raw: full };
  }
  function sourceItem(parent, x) {
    const it = el("div", { class: "src" + (x.assumption ? " src-assumption" : "") }, parent);
    const head = el("div", { class: "src-name" }, it);
    if (x.assumption) el("span", { class: "chip", "data-kind": "assumption", text: "assumption" }, head);
    if (x.url) el("a", { href: x.url, target: "_blank", rel: "noopener noreferrer", text: x.name }, head);
    else el("b", { text: x.name }, head);
    el("small", { class: "src-meta", text: x.meta }, it);
    el("p", { class: "src-backs", text: x.backs }, it);
    if (x.rest || x.more) {
      const d = el("details", { class: "model-details" }, it);
      el("summary", { text: "More about this source" }, d);
      const m = el("div", { class: "small" }, d);
      m.innerHTML = x.rest || x.more;     // from our own SOURCES.md, escaped by the export
    }
  }
  function sources(D) {
    const host = $("sources-body");
    host.replaceChildren();
    const rows = [];
    for (const s of D.sources) for (const r of s.rows) rows.push(parseSource(s.title.replace(/`/g, ""), s.header, r));
    const used = new Set();
    el("h3", { text: "Key sources" }, host);
    const top = el("div", { class: "src-list src-key" }, host);
    for (const k of KEY_SOURCES) {
      const hit = k.match ? rows.find((r) => k.match.test(r.raw)) : null;
      if (hit && !k.keepRow) used.add(hit);
      sourceItem(top, { name: k.name, url: k.url || (hit && hit.url), meta: `${k.org} · ${k.date}`, backs: k.backs,
        more: hit ? `<p>${hit.backs}</p>${hit.rest || ""}` : "" });
    }
    const groups = Object.fromEntries(SOURCE_GROUPS.map(([g]) => [g, []]));
    let i = 0;
    for (const s of D.sources) for (const r of s.rows) {
      const x = rows[i++];
      if (used.has(x) || DROP_SOURCES.some((re) => re.test(x.raw))) continue;
      groups[sourceGroup(s.title, x.raw)].push(x);
    }
    for (const [g, label] of SOURCE_GROUPS) {
      if (!groups[g].length) continue;
      const d = el("details", { class: "src-group" }, host);
      el("summary", { text: `${label} (${groups[g].length})` }, d);
      const list = el("div", { class: "src-list" }, d);
      for (const x of groups[g]) sourceItem(list, x);
    }
  }

  // highlight the step in view. 12 Dec 2026: a section with data-rail="<id>" lights its parent menu item (Sharing
  // options = #neighbours + #synthetic-replay; Investment = #prices + #money + #roi)
  function trackSteps() {
    const links = [...document.querySelectorAll("#steps a")];
    // 14 Dec 2026 (phone): when the rail is one sideways-scrolling row, keep the lit step in view (scrolls the row only,
    // never the page)
    const showStep = (a) => {
      if (!a) return;
      let row = a.parentElement;
      while (row && row !== document.body && row.scrollWidth <= row.clientWidth + 1) row = row.parentElement;
      if (!row || row === document.body) return;
      const r = a.getBoundingClientRect(), q = row.getBoundingClientRect();
      if (r.left < q.left + 8) row.scrollBy({ left: r.left - q.left - 16, behavior: "smooth" });
      else if (r.right > q.right - 8) row.scrollBy({ left: r.right - q.right + 32, behavior: "smooth" });
    };
    const io = new IntersectionObserver((entries) => {
      for (const e of entries) if (e.isIntersecting) {
        const key = e.target.dataset.rail || e.target.id;
        for (const a of links) a.classList.toggle("on", a.getAttribute("href") === "#" + key);
        showStep(links.find((a) => a.classList.contains("on")));
      }
    }, { rootMargin: "-40% 0px -55% 0px" });
    document.querySelectorAll("main section[id]").forEach((s) => io.observe(s));
  }

  // 12 Dec 2026: every CEP9 section opens with CEP9's own figures (chip "reported", from site_data.json reported, written
  // by step 09 from examples/cep9_site_text.json) and our modelled figure beside them (read from the data), with the
  // difference. Hourly use, solar per member and money per building are not in CEP9's sources: modelled only.
  function reported(D) {
    const R = D.reported;
    if (!R) return;
    const A = D.agreed || {}, per = A.per_building || {}, h = per.homes_30 || {};
    const real = (D.roof.variants || []).find((v) => v.actual) || {};
    const kwh = D.facts.solar_kwh.v;
    const signed = (x, d = 1) => (x > 0 ? "+" : x < 0 ? "−" : "") + fmt(Math.abs(x), d);
    const range = (v, [lo, hi], f) => v >= lo && v <= hi ? "within the reported range"
      : `${f(Math.abs(v < lo ? lo - v : v - hi))} ${v < lo ? "below" : "above"} the reported range`;
    const kwhF = (x) => fmt(x) + " kWh", eurF = (x) => "€" + fmt(x);
    const SHARE_NAME = { host: "Institut Quatre Cantons", maria_espinalt: "Institut Maria Espinalt", can_felipa: "Can Felipa",
      bombers_llevant: "Llevant fire station", homes_30: "30 homes" };
    const model = {
      plant: (r) => [`${fmt(kwh)} kWh a year: East-West, the real ${fmt(real.panels || 108)} panels in blocks B, C and D (${fmt(real.kwp || 58.32, 2)} kWp)`,
        `${signed(((kwh - r.kwh) / r.kwh) * 100)}% vs. reported`],
      split: (r) => {
        const same = Object.entries(r.shares).every(([k, v]) => per[k] && Math.abs(per[k].share - v) < 1e-6);
        return [Object.keys(r.shares).map((k) => `${SHARE_NAME[k] || k} ${per[k] ? pct(per[k].share) : "—"}`).join(", ") + " (Legal, fixed route)",
          same ? "same split" : "differs: see the table in Two ways to share"];
      },
      roof: () => [`the ${fmt(real.panels || 108)} panels drawn on blocks B, C and D of the Institut Quatre Cantons roof; Escola Pere IV not included`, "same"],
      homes: (r) => h.per_dwelling_used_kwh == null ? ["—", "not analysed"] : [
        `${fmt(h.per_dwelling_used_kwh)} kWh, €${fmt(h.per_dwelling_saving_eur)} (€${fmt(h.per_dwelling_saving_with_taxes_eur)} with taxes)`,
        `kWh: ${range(h.per_dwelling_used_kwh, r.kwh, kwhF)}. Savings: ${range(h.per_dwelling_saving_eur, r.eur, eurF)} (with taxes: ${range(h.per_dwelling_saving_with_taxes_eur, r.eur, eurF)})`],
      surplus: () => [`${fmt((A.to_grid_kwh / A.generated_kwh) * 100, 1)}% to the grid (${fmt(A.to_grid_kwh)} kWh a year) under CEP9's fixed split`,
        "no reported figure to compare"],
    };
    for (const slot of document.querySelectorAll(".reported-slot")) {
      const ids = (R.sections || {})[slot.dataset.section] || [];
      if (!ids.length) continue;
      slot.replaceChildren();
      const card = el("div", { class: "card reported-card" }, slot);
      const head = el("div", { class: "card-head" }, card);
      const hd = el("div", {}, head);
      el("span", { class: "eyebrow", text: "Institut Quatre Cantons (CEP9)" }, hd);
      el("h3", { text: "What CEP9 reports, and our model beside it" }, hd);
      const wrap = el("div", { class: "table-wrap" }, card);
      const t = el("table", { class: "reported-table" }, wrap);
      const hr = el("tr", {}, el("thead", {}, t));
      for (const x of ["", "Reported", "Modelled", "Difference"]) el("th", { text: x }, hr);
      const tb = el("tbody", {}, t);
      for (const id of ids) {
        const r = R.rows.find((x) => x.id === id);
        if (!r) continue;
        const [m, diff] = model[id] ? model[id](r) : ["—", ""];
        const tr = el("tr", {}, tb);
        el("th", { text: r.label, scope: "row" }, tr);
        const c1 = el("td", {}, tr);
        el("span", { class: "rep-v", text: r.reported }, c1);
        c1.appendChild(chip({ kind: "reported", src: r.source }));
        const c2 = el("td", {}, tr);
        el("span", { class: "rep-v", text: m }, c2);
        c2.appendChild(chip({ kind: "modelled", src: "our pipeline" }));
        el("td", { class: "rep-diff", text: diff }, tr);
      }
      el("p", { class: "small", text: R.not_reported }, card);
    }
  }

  function start(D) {
    // the project names in the page text come from PROJECT, so they match every chart
    document.querySelectorAll("[data-project]").forEach((n) => { if (PROJECT[n.dataset.project]) n.textContent = PROJECT[n.dataset.project]; });
    const sectionIds = {property:"search",siteMap:"s1-map-card",roof:"layoutpick",surplus:"heatmap",hourlyComparison:"production-demand-chart",neighbours:"profiles",match:"match-card",prices:"pricechart",demandBenchmark:"demand-shape-benchmark",money:"money-stats",agreed:"agreed-chart",roi:"roi-chart",sources:"sources-body"};
    for (const fn of [overview, reported, property, siteMap, roof, surplus, hourlyComparison, neighbours, match, prices, demandBenchmark, money, agreed, roi, sources]) {
      try { fn(D); } catch (err) {
        console.error(fn.name, err);
        const target = $(sectionIds[fn.name]);
        const section = fn.name === "overview" ? $("overview") : target && target.closest("section");
        if (section) {
          const notice = el("p", { class: "banner", role: "status", text: "This comparison could not be displayed. Check that the matching result data is available, then reload the research page." });
          section.prepend(notice);
        }
      }
    }
    trackSteps();
    // the charts above change the page's height: go to the asked-for section again once they are drawn
    // 13 Dec 2026: some (the building comparisons) arrive later with their own data and pushed #roi about 2,000 px
    // down after the jump, so for 6 s the section is put back in view each time the page's height changes, until the
    // reader scrolls themselves (the owner view's evidence links now open this page directly)
    const asked = location.hash && document.getElementById(location.hash.slice(1));
    if (asked) {
      requestAnimationFrame(() => asked.scrollIntoView());
      const keep = new ResizeObserver(() => asked.scrollIntoView());
      const stop = () => { keep.disconnect(); ["wheel", "touchstart", "keydown", "mousedown"].forEach((t) => removeEventListener(t, stop)); };
      keep.observe(document.body);
      ["wheel", "touchstart", "keydown", "mousedown"].forEach((t) => addEventListener(t, stop, { passive: true }));
      setTimeout(stop, 6000);
    }
  }

  if (window.SITE_DATA) start(window.SITE_DATA);
  else fetch("data/site_data.json").then((r) => r.json()).then(start).catch((e) => {
    document.querySelector(".wrap").prepend(Object.assign(document.createElement("p"), { className: "banner", textContent: "Could not load data/site_data.json. Run python -m step09_publish_report.export_site_data from the pipeline folder." }));
    console.error(e);
  });
})();
