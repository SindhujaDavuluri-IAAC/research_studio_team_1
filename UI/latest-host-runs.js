/* Research comparison for the five latest LiDAR-screened public-building runs.
   Reads generated website exports; no result values are duplicated here. */
(function () {
  "use strict";
  const ids = ["cem_marbella", "cem_bogatell", "esc_bogatell", "esc_pereiv", "esc_marbella"];
  const names = {
    cem_marbella: "CEM La Mar Bella",
    cem_bogatell: "CEM Bogatell",
    esc_bogatell: "Escola Bogatell",
    esc_pereiv: "Escola Pere IV",
    esc_marbella: "Escola La Mar Bella"
  };
  const $ = (id) => document.getElementById(id);
  const fmt = (n) => Math.round(n).toLocaleString("en-GB");
  const euro = (n) => n == null || !Number.isFinite(Number(n)) ? "Not available" : `${Number(n) < 0 ? "−" : ""}€${fmt(Math.abs(Number(n)))}`;
  const el = (tag, cls, text) => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = text;
    return node;
  };

  async function load() {
    // 12 Dec 2026: the building names of the other tabs (data/buildings.json)
    const B = await fetch("data/buildings.json").then((r) => r.json()).catch(() => null);
    for (const b of (B && B.buildings) || []) if (names[b.id]) names[b.id] = b.name;
    const rows = await Promise.all(ids.map(async (id) => {
      const [owner, model] = await Promise.all([
        fetch(`data/${id}_owner.json`).then((r) => { if (!r.ok) throw new Error(id); return r.json(); }),
        fetch(`data/${id}_case.json`).then((r) => { if (!r.ok) throw new Error(id); return r.json(); })
      ]);
      return { id, owner, model };
    }));
    return rows;
  }

  function getScenario(row, layout, demand) {
    const item = row.model.layouts[layout];
    if (!item || item.fits === false) return { fit: false };
    const scenario = item.main ? row.model.scenarios[demand] : item.scenarios && item.scenarios[demand];
    return { fit: true, item, scenario };
  }

  function drawChart(target, rows, valueFn, valueLabel, mode) {
    target.replaceChildren();
    const values = rows.map(valueFn).filter((v) => Number.isFinite(v));
    const max = Math.max(1, ...values.map((v) => Math.abs(v)));
    const zeroPct = mode === "signed" ? 50 : 0;
    rows.forEach((row) => {
      const value = valueFn(row);
      const line = el("div", `latest-host-row${Number.isFinite(value) && value > 0 ? " positive" : ""}`);
      const label = el("span", "latest-host-label", names[row.id]);
      const track = el("span", `latest-host-track${mode === "signed" ? " signed" : ""}`);
      if (mode === "signed") {
        const zero = el("i", "latest-host-zero");
        track.appendChild(zero);
        if (Number.isFinite(value)) {
          const bar = el("i", `latest-host-bar ${value >= 0 ? "gain" : "loss"}`);
          const width = Math.min(50, Math.abs(value) / max * 48);
          bar.style.width = `${width}%`;
          bar.style.left = `${value >= 0 ? zeroPct : zeroPct - width}%`;
          track.appendChild(bar);
        }
      } else if (Number.isFinite(value) && value > 0) {
        const bar = el("i", "latest-host-bar generation");
        bar.style.width = `${Math.max(1, value / max * 100)}%`;
        track.appendChild(bar);
      }
      const metricText = mode === "generation" && row.selected && !row.selected.fit
        ? "No fit" : Number.isFinite(value) ? valueLabel(value, row) : "Not available";
      const metric = el("span", "latest-host-value", metricText);
      line.append(label, track, metric);
      target.appendChild(line);
    });
  }

  function render(rows) {
    const layout = $("host-layout").value;
    const demand = $("host-demand").value;
    const option = $("host-option").value;
    const route = $("host-route").value;
    const prepared = rows.map((row) => {
      const selected = getScenario(row, layout, demand);
      const roof = row.owner.layouts[layout];
      const optionData = selected.scenario && selected.scenario.roi && selected.scenario.roi[route] && selected.scenario.roi[route].options && selected.scenario.roi[route].options[option];
      return { ...row, selected, roof, npv: optionData && optionData.npv_eur };
    });
    const positive = prepared.filter((r) => Number.isFinite(r.npv) && r.npv > 0).length;
    const optionName = $("host-option").selectedOptions[0] ? $("host-option").selectedOptions[0].textContent : option;
    $("host-run-summary").textContent = `${positive} of 5 cases show a positive modelled NPV for ${optionName}. Solar output is independent of demand scenario; demand changes self-use, sharing and financial results.`;
    drawChart($("host-generation-chart"), prepared, (r) => r.selected.fit && r.roof ? r.roof.yearly_kwh : null,
      (v, row) => row.selected.fit ? `${fmt(v)} kWh` : "No fit", "generation");
    drawChart($("host-npv-chart"), prepared, (r) => Number.isFinite(r.npv) ? r.npv : null,
      (v) => euro(v), "signed");
    const chosen = prepared.find((r) => r.id === "esc_pereiv");
    const point = chosen && chosen.selected.scenario && chosen.selected.scenario.facts && chosen.selected.scenario.facts.surplus_kwh;
    const existing = $("host-run-summary");
    if (point && Number.isFinite(point.v)) existing.textContent += ` Escola Pere IV has ${fmt(point.v)} kWh/year of modelled spare solar in the selected scenario.`;
  }

  function start(rows) {
    ["host-layout", "host-demand", "host-option", "host-route"].forEach((id) => $(id).addEventListener("change", () => render(rows)));
    render(rows);
  }

  const root = $("latest-host-runs");
  if (!root) return;
  load().then(start).catch(() => {
    $("host-run-summary").textContent = "Latest comparison data is unavailable. Use the owner view for current building results.";
  });
}());
