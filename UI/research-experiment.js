/* Data-driven synthetic replay. Never used as an owner-view recommendation. */
(function () {
  "use strict";
  const get = (id) => document.getElementById(id);
  const format = (n) => Math.round(n).toLocaleString("en-GB");
  const euro = (n) => n == null ? "Not applicable" : "€" + format(n);
  const names = {A160: "A160", NH_POBLENOU: "NH Poblenou", ITAEB: "Institut ITAEB", CDG95_97: "Municipal housing"};
  const required = ["generated_kwh", "host_only_used_kwh", "fixed_share_used_kwh", "change_in_used_kwh", "host_only_npv_eur"];
  fetch("data/research_experiment.json")
    .then((response) => { if (!response.ok) throw new Error("Unavailable"); return response.json(); })
    .then((data) => {
      if (data.case_id !== "a160_repeated_year_integration_demo" || data.research_only !== true || data.hypothetical !== true || data.not_a_recommendation !== true || data.energy_sharing_eligible !== false || !Array.isArray(data.scenarios) || !Number.isFinite(data.analysis_years) || !Number.isFinite(data.capacity_kwp) || !Number.isFinite(data.guest_discount)) throw new Error("Invalid research data");
      const byName = new Map(data.scenarios.map((row) => [row.scenario, row]));
      if (!["low", "base", "high"].every((name) => { const r = byName.get(name); return r && Array.isArray(r.participants) && required.every((key) => Number.isFinite(r[key])) && (r.fixed_share_npv_eur == null || Number.isFinite(r.fixed_share_npv_eur)); })) throw new Error("Incomplete research data");
      const group = get("experiment-options");
      function show(name) {
        const row = byName.get(name);
        group.querySelectorAll("button").forEach((button) => button.setAttribute("aria-pressed", String(button.dataset.scenario === name)));
        const guests = row.participants.slice(1).map((id) => names[id] || id);
        get("experiment-participants").textContent = guests.length ? "Planning-period group: A160 + " + guests.join(", ") + ". Participation is hypothetical." : "Planning-period group: A160 only. No partner was selected.";
        get("experiment-host").textContent = format(row.host_only_used_kwh);
        get("experiment-sharing").textContent = format(row.fixed_share_used_kwh);
        get("experiment-change").textContent = (row.change_in_used_kwh > .5 ? "+" : "") + format(row.change_in_used_kwh);
        get("experiment-host-npv").textContent = euro(row.host_only_npv_eur);
        get("experiment-sharing-npv").textContent = euro(row.fixed_share_npv_eur);
        get("experiment-assumptions").textContent = "These illustrative " + data.analysis_years + "-year net present values repeat one year's simulated cash flow. They assume " + data.capacity_kwp.toLocaleString("en-GB") + " kWp of proposed PV and a " + Math.round(data.guest_discount * 100) + "% guest discount. Prices, payments and costs are assumptions, not actual A160 bills or verified returns.";
        get("experiment-sensitivity").textContent = row.sensitivity_count + " one-at-a-time cost variants were tested. They are scenarios, not probabilities.";
        get("experiment-status").textContent = "Showing the " + name + " synthetic demand scenario.";
      }
      ["low", "base", "high"].forEach((name) => {
        const button = document.createElement("button"); button.type = "button"; button.dataset.scenario = name;
        button.textContent = name[0].toUpperCase() + name.slice(1) + " demand"; button.addEventListener("click", () => show(name)); group.appendChild(button);
      });
      get("experiment-results").hidden = false;
      show("base");
    })
    .catch(() => { get("experiment-status").textContent = "Research results are unavailable. Regenerate the experiment summary to view them."; });
}());
