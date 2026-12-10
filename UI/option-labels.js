// One set of names for the options, exactly as on the buttons (10 Dec 2026). Every text on Roof potential, Energy to
// spare, Sharing and Investment takes its option names from here. Loaded before hourly-charts.js and owner.js.
(function () {
  const PANEL = {540: 'Commercial Standard', 420: 'Residential Standard'};
  const OPTION = {neat: 'Neat blocks', max: 'Fill the roof'};
  const ORIENT = {ew: 'East-West', south: 'South'};
  const SCENARIO = {low: 'Low', base: 'Base', high: 'High'};
  // "420_max" -> "Residential Standard, Fill the roof"; "420_max_south" adds " · South"; "as_installed" -> "As installed"
  function layout(key) {
    if (key === 'as_installed') return 'As installed';
    const m = /^(540|420)_(neat|max)(_south)?$/.exec(key || '');
    return m ? `${PANEL[m[1]]}, ${OPTION[m[2]]}${m[3] ? ` · ${ORIENT.south}` : ''}` : key;
  }
  // "base" -> "Base demand"
  const scenario = k => SCENARIO[k] ? `${SCENARIO[k]} demand` : k;
  window.OptionLabels = {PANEL, OPTION, ORIENT, SCENARIO, layout, scenario};
})();
