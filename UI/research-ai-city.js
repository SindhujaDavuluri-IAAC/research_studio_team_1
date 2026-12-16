// 16 Dec 2026: the Research page's "City Wide Model Research" section. Every number comes from data/ai_research.json
// (Pipeline/surrogate/research_export.py); the page's text holds empty [data-ai] slots that are filled here.
(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const section = $("ai-city");
  if (!section) return;
  const NS = "http://www.w3.org/2000/svg";
  const REQUIRED = ["made", "trained_on", "times", "runs", "features", "within_10pct_rule", "lobo", "group_kfold", "option_accuracy",
    "per_building", "learning_curve", "importance", "quantile_coverage", "city", "bulk_check", "local_vs_live",
    "roof_size_error_pct", "two_buildings", "keep_rule"];
  const TARGET = { self_use_share: "Self-use", surplus_kwh: "Surplus", shared_kwh: "Shared kWh", grid_kwh: "Grid kWh", npv_a: "NPV A",
    npv_b: "NPV B", payback_a: "Payback A", payback_b: "Payback B", recommended: "Best option" };
  const INPUT = { demand_ratio: "building demand ÷ solar output", guest_demand_kwh: "neighbours' yearly demand", kwp: "system size (kWp)",
    kind: "building type", weekend: "closed at weekends", route: "sharing route", floor_m2: "floor area", kwh_per_kwp: "yield per kWp",
    guests_office: "neighbours: offices", guests_shop: "neighbours: shops", guests_school: "neighbours: schools",
    guests_home: "neighbours: homes", guests_other: "neighbours: other" };
  const USE = { "3_industrial": "industrial", "4_1_office": "office", "4_2_retail": "retail", "4_3_publicServices": "public services" };

  const int = (n) => Math.round(n).toLocaleString("en-GB");
  const euro = (n) => (n < 0 ? "−€" : "€") + int(Math.abs(n));
  const pct = (share, digits = 0) => (share * 100).toFixed(digits);
  const signed = (n) => (n < 0 ? "−" : "+") + Math.abs(n).toFixed(1);

  function el(tag, attrs, parent) {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) k === "text" ? node.textContent = v : node.setAttribute(k, v);
    if (parent) parent.appendChild(node);
    return node;
  }
  function svgEl(tag, attrs, parent) {
    const node = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs || {})) k === "text" ? node.textContent = v : node.setAttribute(k, v);
    parent.appendChild(node);
    return node;
  }
  // a row of buttons, one pressed; show(key) runs now for the first one and then on every click
  function segment(host, options, show) {
    options.forEach(([key, label], i) => {
      const button = el("button", { type: "button", "data-key": key, "aria-pressed": String(i === 0), text: label }, host);
      button.addEventListener("click", () => {
        host.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b === button)));
        show(key);
      });
    });
    show(options[0][0]);
  }
  function bar(host, label, share, value) {
    const row = el("div", { class: "benchmark-row", title: `${label}: ${value}` }, host);
    el("span", { class: "benchmark-label", text: label }, row);
    el("i", { class: "ac-fill", style: `width:${share * 100}%` }, el("div", { class: "benchmark-track" }, row));
    el("strong", { class: "benchmark-score", text: value }, row);
  }
  function table(node, head, rows) {
    const tr = el("tr", {}, el("thead", {}, node));
    head.forEach((h) => el("th", { scope: "col", text: h }, tr));
    const body = el("tbody", {}, node);
    rows.forEach((row) => {
      const line = el("tr", {}, body);
      row.forEach((cell, i) => el(i ? "td" : "th", i ? { text: cell } : { scope: "row", text: cell }, line));
    });
  }

  function fillNumbers(D) {
    const T = D.trained_on, t = D.times, r = D.runs;
    const regressors = Object.keys(D.lobo).length;
    const numbers = {
      min: t.pipeline_minutes.join("-"), sec: t.estimate_seconds, secOffline: t.estimate_seconds_offline, varSec: t.variant_seconds,
      runs: int(T.real_runs), variants: int(T.variants), buildings: T.real_buildings, others: T.real_buildings - 1,
      rows: int(Math.round((T.real_runs + T.variants) / 1000) * 1000), regressors, models: regressors + 1,
      estimated: int(D.city.funnel.estimated), runsMax: r.max, runsMain: r.main_max, layouts: r.layouts, demands: r.demand_cases,
      schedules: r.schedules, routes: r.routes, southRuns: r.south_runs_each, southRoofs: r.south_roofs,
      maxDrop: D.keep_rule.max_drop_points, alwaysB: pct(D.option_accuracy.always_B_baseline),
      cover: pct(D.quantile_coverage.target), errArea: Math.round(D.roof_size_error_pct.usable_area),
      errKwp: Math.round(D.roof_size_error_pct.kwp_per_m2),
    };
    section.querySelectorAll("[data-ai]").forEach((node) => {
      if (!(node.dataset.ai in numbers)) throw new Error("No number for " + node.dataset.ai);
      node.textContent = numbers[node.dataset.ai];
    });
    for (const [value, label] of [
      [`${numbers.min} min → ${numbers.sec} s`, "per estimate: full pipeline → AI"],
      [`${numbers.buildings} buildings · ${numbers.runs} runs`, "real pipeline runs"],
      [numbers.variants, "simulated variants"],
      [pct(D.option_accuracy.lobo) + "%", "picks the right option (A keep or B share)"],
      [numbers.estimated, "Barcelona roofs estimated"]]) {
      const stat = el("div", { class: "stat" }, $("ai-city-stats"));
      el("span", { class: "label", text: label }, stat);
      el("span", { class: "value", text: value }, stat);
    }
    $("ac-features").textContent = "Inputs: " + D.features.map((f) => INPUT[f] || f).join(", ") + ".";
  }

  // three small trees, "+" between them, and the error left after each; an illustration, so its widths are not data
  function trees() {
    const steps = [["Tree 1", "first guess", 100], ["Tree 2", "fixes what is left", 45], ["Tree 3", "fixes what is still left", 20]];
    const host = $("ac-trees");
    steps.forEach(([name, what, left], i) => {
      const box = el("div", { class: "ac-tree" }, host);
      const svg = svgEl("svg", { viewBox: "0 0 120 74", "aria-hidden": "true" }, box);
      for (const d of ["M60 12L32 38", "M60 12L88 38", "M32 38L16 62", "M32 38L46 62", "M88 38L74 62", "M88 38L104 62"]) svgEl("path", { d }, svg);
      for (const [x, y] of [[60, 12], [32, 38], [88, 38]]) svgEl("circle", { cx: x, cy: y, r: 6 }, svg);
      [16, 46, 74, 104].forEach((x, j) => svgEl("rect", { x: x - 7, y: 56, width: 14, height: 12, rx: 3, class: j === i ? "on" : "" }, svg));
      el("b", { text: `${name}: ${what}` }, box);
      el("i", { class: "ac-left", style: `width:${left}%` }, el("div", { class: "ac-left-track" }, box));
      el("small", { text: "error left" }, box);
      el("span", { class: "ac-plus", "aria-hidden": "true", text: i < 2 ? "+" : "= estimate" }, host);
    });
  }

  function accuracy(D) {
    const checks = {
      lobo: [D.lobo, "each building hidden from training in turn.", D.option_accuracy.lobo],
      folds: [D.group_kfold, `buildings split into ${D.group_kfold.folds} groups, each group hidden in turn.`, D.option_accuracy.group_kfold],
    };
    segment($("ac-check"), [["lobo", "Leave one building out"], ["folds", `${D.group_kfold.folds}-fold by building`]], (key) => {
      const [scores, how, option] = checks[key], host = $("ac-bars");
      host.replaceChildren();
      for (const t of ["self_use_share", "surplus_kwh", "payback_b", "npv_a", "npv_b"])
        bar(host, TARGET[t], scores[t].within_10pct, pct(scores[t].within_10pct, 1) + "%");
      // whole % for the headline check, one decimal for the other (92.5 would round to the same 93)
      $("ac-option").textContent = pct(option, key === "lobo" ? 0 : 1) + "%";
      $("ac-bars-cap").textContent = `% of estimates within 10% of the full pipeline, ${how}`;
    });
    const mae = (t, v) => t === "self_use_share" ? v.toFixed(3) : t.startsWith("npv") ? euro(v) : t.startsWith("payback") ? v.toFixed(2) + " years" : int(v) + " kWh";
    const rows = Object.keys(D.lobo).map((t) => [TARGET[t], ...[D.lobo, D.group_kfold].flatMap((s) => [mae(t, s[t].mae), pct(s[t].within_10pct, 1) + "%"])]);
    rows.push(["Best option (% right)", "–", pct(D.option_accuracy.lobo, 1) + "%", "–", pct(D.option_accuracy.group_kfold, 1) + "%"]);
    table($("ac-table"), ["Estimate", "Leave one out: mean error", "within 10%", `${D.group_kfold.folds}-fold: mean error`, "within 10%"], rows);
    $("ac-rule").textContent = "How \"within 10%\" is counted: " + D.within_10pct_rule + ".";
  }

  function perBuilding(D) {
    const host = $("ac-per-building");
    const head = el("div", { class: "ac-brow ac-bhead", "aria-hidden": "true" }, host);
    ["Building", "Option right", "NPV A within 10%"].forEach((text) => el("span", { text }, head));
    for (const b of D.per_building) {
      const weak = b.option_accuracy < 0.85;
      const row = el("div", { class: "ac-brow" + (weak ? " weak" : ""), title: `${b.name}: option right ${pct(b.option_accuracy)}%, NPV A within 10% ${pct(b.npv_a_within_10pct)}% (${b.n} real runs)` }, host);
      el("span", { class: "ac-bname", text: b.name }, row);
      for (const [share, kind, label] of [[b.option_accuracy, weak ? "gold" : "", "Option right"], [b.npv_a_within_10pct, "soft", "NPV A within 10%"]]) {
        const cell = el("span", { class: "ac-bcell" }, row);
        el("small", { text: label }, cell);
        el("i", { class: "ac-fill " + kind, style: `width:${share * 100}%` }, el("span", { class: "benchmark-track" }, cell));
        el("b", { text: pct(share) + "%" }, cell);
      }
    }
  }

  // colour + dash + marker per result, the same in both views
  const LINES = [
    { key: "option_accuracy", name: "Best option", color: "var(--st-1)", dash: "", mark: "circle" },
    { key: "surplus_kwh_within_10pct", name: "Surplus", color: "var(--st-2)", dash: "7 4", mark: "square" },
    { key: "payback_b_within_10pct", name: "Payback B", color: "var(--st-6)", dash: "2 4", mark: "triangle" },
    { key: "npv_a_within_10pct", name: "NPV A", color: "var(--solar)", dash: "", mark: "diamond" },
    { key: "npv_b_within_10pct", name: "NPV B", color: "var(--st-3)", dash: "10 3 2 3", mark: "circle" },
  ];
  function marker(line, x, y, parent) {
    const shape = { square: "M-4 -4H4V4H-4z", triangle: "M0 -5L5 4H-5z", diamond: "M0 -5.5L5.5 0L0 5.5L-5.5 0z", circle: "M-4 0a4 4 0 1 0 8 0a4 4 0 1 0 -8 0" }[line.mark];
    svgEl("path", { d: shape, transform: `translate(${x} ${y})`, class: "ac-mark", style: `fill:${line.color}` }, parent);
  }
  function learningCurve(D) {
    const host = $("ac-curve");
    let extra = false, drawn = 0;
    const rowsFor = (flag) => D.learning_curve.filter((r) => r.extra_features === flag).sort((a, b) => a.variants - b.variants);
    function draw() {
      const rows = rowsFor(extra), first = rows[0], last = rows[rows.length - 1];
      const W = Math.max(260, Math.round(host.clientWidth)), phone = W < 500, H = phone ? 300 : 340;
      const m = { l: 34, r: phone ? 46 : 130, t: 12, b: 42 }, w = W - m.l - m.r, h = H - m.t - m.b;
      const x = (i) => m.l + w * i / (rows.length - 1), y = (v) => m.t + h * (100 - v) / 70;
      drawn = host.clientWidth;
      host.replaceChildren();
      const svg = svgEl("svg", { width: W, height: H, viewBox: `0 0 ${W} ${H}`, role: "img",
        "aria-label": "Learning curve: accuracy on hidden buildings as the number of simulated variants grows from "
          + `${first.variants} to ${int(last.variants)}, one line per result. ` + LINES.map((l) => `${l.name} ${first[l.key]}% to ${last[l.key]}%`).join(", ") + "." }, host);
      for (let v = 30; v <= 100; v += 10) {
        svgEl("line", { x1: m.l, x2: m.l + w, y1: y(v), y2: y(v), class: "profile-gridline" }, svg);
        svgEl("text", { x: m.l - 6, y: y(v) + 3.5, "text-anchor": "end", class: "ac-axis", text: v }, svg);
      }
      rows.forEach((r, i) => svgEl("text", { x: x(i), y: m.t + h + 17, "text-anchor": "middle", class: "ac-axis",
        text: phone && r.variants >= 1000 ? r.variants / 1000 + "k" : int(r.variants) }, svg));
      svgEl("text", { x: m.l + w / 2, y: H - 5, "text-anchor": "middle", class: "ac-axis", text: "Simulated variants (steps not to scale)" }, svg);
      const guide = svgEl("line", { y1: m.t, y2: m.t + h, class: "ac-guide", visibility: "hidden" }, svg);
      let labelY = -Infinity;
      for (const line of [...LINES].sort((a, b) => last[b.key] - last[a.key])) {
        svgEl("path", { class: "ac-line", "data-series": line.key, style: `stroke:${line.color}`, "stroke-dasharray": line.dash || "none",
          d: rows.map((r, i) => (i ? "L" : "M") + x(i).toFixed(1) + " " + y(r[line.key]).toFixed(1)).join("") }, svg);
        rows.forEach((r, i) => marker(line, x(i).toFixed(1), y(r[line.key]).toFixed(1), svg));
        labelY = Math.max(labelY + 14, y(last[line.key]) + 4);
        svgEl("text", { x: m.l + w + 10, y: labelY, class: "ac-end", text: (phone ? "" : line.name + " ") + last[line.key].toFixed(phone ? 0 : 1) + "%" }, svg);
      }
      const tip = $("tip");
      const hover = svgEl("rect", { x: m.l - 10, y: m.t, width: w + 20, height: h, fill: "transparent" }, svg);
      hover.addEventListener("pointermove", (e) => {
        const i = Math.max(0, Math.min(rows.length - 1, Math.round((e.clientX - svg.getBoundingClientRect().left - m.l) / w * (rows.length - 1))));
        guide.setAttribute("x1", x(i)); guide.setAttribute("x2", x(i)); guide.setAttribute("visibility", "visible");
        tip.replaceChildren();
        el("div", { class: "t", text: int(rows[i].variants) + " variants" }, tip);
        for (const line of LINES) {
          const r = el("div", { class: "r" }, tip);
          el("i", { style: `background:${line.color}` }, r);
          el("span", { text: line.name }, r);
          el("b", { text: rows[i][line.key].toFixed(1) + "%" }, r);
        }
        tip.hidden = false;
        tip.style.left = Math.max(8, Math.min(e.clientX + 14, window.innerWidth - tip.offsetWidth - 8)) + "px";
        tip.style.top = Math.max(8, Math.min(e.clientY + 14, window.innerHeight - tip.offsetHeight - 8)) + "px";
      });
      hover.addEventListener("pointerleave", () => { tip.hidden = true; guide.setAttribute("visibility", "hidden"); });
    }
    for (const line of LINES) {
      const item = el("span", {}, $("ac-curve-legend"));
      const key = svgEl("svg", { width: 30, height: 12, "aria-hidden": "true" }, item);
      svgEl("path", { d: "M0 6H30", class: "ac-line", style: `stroke:${line.color}`, "stroke-dasharray": line.dash || "none" }, key);
      marker(line, 15, 6, key);
      item.append(line.name);
    }
    segment($("ac-curve-seg"), [["base", "Base inputs"], ["sharing", "With 3 sharing inputs"]], (key) => { extra = key === "sharing"; draw(); });
    if (window.ResizeObserver) new ResizeObserver(() => { if (Math.abs(host.clientWidth - drawn) > 1) draw(); }).observe(host);
    const base = rowsFor(false), a = base[0], z = base[base.length - 1];
    $("ac-curve-text").textContent = `More variants still help the money estimates: NPV A ${Math.round(a.npv_a_within_10pct)}% → ${Math.round(z.npv_a_within_10pct)}% and `
      + `NPV B ${Math.round(a.npv_b_within_10pct)}% → ${z.npv_b_within_10pct}% from 0 to ${int(z.variants)} variants. The option is right about ${Math.round(z.option_accuracy)}% of the time from `
      + `${int(base[1].variants)} variants on. The 3 extra sharing inputs make little difference, so the final models leave them out.`;
    table($("ac-curve-table"), ["Variants", "Inputs", ...LINES.map((l) => l.name)], D.learning_curve.map((r) =>
      [int(r.variants), r.extra_features ? "with sharing" : "base", ...LINES.map((l) => r[l.key].toFixed(1) + "%")]));
  }

  function keepRule(D) {
    const K = D.keep_rule, f = K.first_13, s = K.new_schools, name = (c) => c === "recommended" ? "Option" : TARGET[c];
    const label = (when, r) => `${when} (${r.buildings} buildings, ${int(r.variants)} variants)`;
    table($("ac-keep-first"), ["", ...K.columns.map(name)], [[label("Before", f.before), ...f.before.within_10pct], [label("After", f.after), ...f.after.within_10pct]]);
    const cols = Object.keys(s.before);
    table($("ac-keep-schools"), ["", ...cols.map(name)], [["Before", ...cols.map((c) => s.before[c])], ["After", ...cols.map((c) => s.after[c])]]);
    const list = (names) => names.slice(0, -1).join(", ") + " and " + names[names.length - 1];
    $("ac-keep-text").textContent = `Two tiny roofs (${list(K.rejected.buildings)}, ${K.rejected.panels_each} panels each) made it worse (NPV A ${signed(K.rejected.npv_a_points)}, `
      + `NPV B ${signed(K.rejected.npv_b_points)} points), so they were rejected. Four good roofs (${list(K.kept.buildings)}) raised the option accuracy by ${K.kept.option_points} points `
      + `with no score down more than ${K.max_drop_points}, so they were kept.`;
  }

  function drivers(D) {
    const I = D.importance, top = I.recommended;
    segment($("ac-imp-seg"), ["surplus_kwh", "npv_b", "recommended"].map((t) => [t, TARGET[t]]), (t) => {
      const host = $("ac-imp"), max = I[t][0].value;
      host.replaceChildren();
      for (const i of I[t]) bar(host, INPUT[i.feature] || i.feature, i.value / max, i.value.toFixed(3));
    });
    $("ac-imp-text").textContent = "Demand compared with production matters most for every number; the neighbours' demand comes second for everything about sharing. "
      + `For the A/B option it is the other way round: the neighbours' demand comes first (${top[0].value.toFixed(3)} against ${top[1].value.toFixed(3)}).`;
  }

  function ranges(D) {
    const Q = D.quantile_coverage, targets = ["surplus_kwh", "npv_a", "npv_b", "payback_b"], host = $("ac-cover");
    for (const t of targets) {
      const row = el("div", { class: "ac-cover-row" }, host);
      el("span", { class: "benchmark-label", text: TARGET[t] }, row);
      const pair = el("div", { class: "ac-pair" }, row);
      for (const key of ["raw", "calibrated"]) {
        const line = el("div", { class: "ac-pair-line", title: `${TARGET[t]}, ${key === "raw" ? "raw" : "widened"} range: ${pct(Q[t][key], 1)}%` }, pair);
        el("i", { class: "ac-fill" + (key === "raw" ? " raw" : ""), style: `width:${Q[t][key] * 100}%` }, el("div", { class: "benchmark-track" }, line));
        el("b", { text: pct(Q[t][key], 1) + "%" }, line);
      }
      el("i", { class: "ac-target", style: `--at:${Q.target}` }, pair);
    }
    const span = (key) => { const v = targets.map((t) => Math.round(Q[t][key] * 100)); return `${Math.min(...v)}-${Math.max(...v)}%`; };
    $("ac-cover-text").textContent = `On their own the 10-90 ranges held only ${span("raw")} of real runs on an unseen building. Each range is widened by a margin learnt with each building left out `
      + `(conformalised quantile regression), so it now holds ${span("calibrated")}.`;
  }

  function city(D) {
    const C = D.city, F = C.funnel;
    for (const [n, label] of [[F.plots_with_buildings, "plots with buildings"], [F.footprint_400, `with a footprint of ${int(C.min_footprint_m2)} m² or more`],
      [F.kept, "non-residential"], [F.estimated, "estimated"]]) {
      const step = el("div", { class: "ac-step" }, $("ac-funnel"));
      el("span", {}, step).append(el("b", { text: int(n) }), " " + label);
      el("i", { class: "ac-fill", style: `width:${n / F.plots_with_buildings * 100}%` }, step);
    }
    $("ac-funnel-note").textContent = `Left out of the large plots: ${int(F.residential_or_agri)} residential or agricultural, ${F.no_use} with no recorded use and ${F.studied} already studied.`;

    const split = (host, A, B, total, text) => {
      const track = el("div", { class: "ac-split" }, host);
      for (const [key, n] of [["a", A], ["b", B]]) if (n) el("i", { class: "ac-" + key, style: `width:${n / total * 100}%`, title: `${key.toUpperCase()}: ${int(n)} roofs`, text: text ? int(n) : "" }, track);
    };
    const ab = $("ac-ab");
    split(ab, C.A, C.B, C.A + C.B, true);
    const keys = el("div", { class: "ac-legend" }, ab);
    for (const [key, text] of [["a", `A: keep their energy, ${pct(C.A / (C.A + C.B))}%`], ["b", `B: share it, ${pct(C.B / (C.A + C.B))}%`]]) {
      const item = el("span", {}, keys);
      el("i", { class: "ac-" + key }, item);
      item.append(text);
    }
    $("ac-use").textContent = "By use: " + Object.entries(C.by_use).map(([k, n]) => `${USE[k] || k} ${int(n)}`).join(", ") + ` (the ${int(F.kept)} non-residential plots).`;

    const list = Object.entries(C.by_district).sort((a, b) => (a[0] === "(none)") - (b[0] === "(none)") || b[1].hosts - a[1].hosts);
    const max = Math.max(...list.map(([, d]) => d.hosts));
    for (const [name, d] of list) {
      const home = name === C.trained_district;
      const row = el("div", { class: "ac-drow" + (home ? " home" : "") }, $("ac-districts"));
      const label = el("span", { class: "benchmark-label" }, row);
      el("b", { text: name === "(none)" ? "No district found" : name }, label);
      el("small", { text: home ? "trained here" : "extrapolated" }, label);
      split(row, d.A, d.B, max, false);
      el("span", { class: "ac-dnum", text: `${int(d.hosts)} (A ${int(d.A)} · B ${int(d.B)})` }, row);
    }
  }

  function checks(D) {
    const b = D.bulk_check, l = D.local_vs_live;
    table($("ac-bulk"), [`Bulk file against Consulta_DNPRC, ${b.compared} buildings`, "Result"], [
      ["Same building type", b.kind_match_pct + "%"],
      ["Median floor-area difference", `${b.floor_diff_pct_median}% (worst 10%: over ${Math.round(b.floor_diff_pct_p90)}%, because the bulk area counts every use in the building)`],
      ["Same option", b.option_match_pct + "%"], ["Same option, studied buildings", b.studied_option_match]]);
    $("ac-local").textContent = `On ${l.compared} Poblenou roofs searched both ways, the local copy gave the same option for ${l.same_option === l.compared ? "all " : ""}${l.same_option}.`;

    const none = "none (no neighbours)", years = (v) => v.toFixed(1), both = D.two_buildings.flatMap((x) => [x.estimate, x.pipeline]);
    const line = (label, key, f) => [label, ...both.map((v) => v[key] == null ? none : f(v[key]))];
    table($("ac-check-table"), ["", ...D.two_buildings.flatMap((x) => [x.name + ": AI", x.name + ": pipeline"])], [
      line("System size (kWp)", "kwp", (v) => v.toFixed(1)), line("Self-use", "self_use_share", (v) => pct(v, 1) + "%"), line("Surplus kWh", "surplus_kwh", int),
      line("NPV A", "npv_a", euro), line("NPV B", "npv_b", euro), line("Payback A (years)", "payback_a", years), line("Payback B (years)", "payback_b", years),
      line("Best option", "recommended", String)]);
  }

  fetch("data/ai_research.json")
    .then((r) => { if (!r.ok) throw new Error("Unavailable"); return r.json(); })
    .then((D) => {
      const missing = REQUIRED.filter((k) => D[k] == null);
      if (missing.length) throw new Error("Missing " + missing.join(", "));
      $("ai-city-body").hidden = false;      // shown first: the curve is drawn at its real width
      fillNumbers(D);
      trees();
      for (const draw of [accuracy, perBuilding, learningCurve, keepRule, drivers, ranges, city, checks]) draw(D);
    })
    .catch(() => {
      $("ai-city-body").hidden = true;
      section.querySelector(".lede").hidden = true;   // its numbers come from the file too
      $("ai-city-status").textContent = "The AI research data is unavailable.";
      $("ai-city-status").hidden = false;
    });
})();
