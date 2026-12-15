/* Owner view (2 Dec 2026). Journey, tabs, search and map behaviour follow Sindhuja Davuluri's web2 interface
   (rooftops_repowered_v2, ui/web2/app.js); the content is the Breno pipeline's: data/buildings.json lists the
   studied buildings, data/<id>_owner.json holds each roof study in lon/lat (step09 export_owner_data.py), and
   data/site_data.json (CEP9) or data/<id>_case.json (A160, one block per demand scenario) holds the sharing and
   investment (step09 update_roi.py), with the case's own wording in "text". Read-only: nothing is computed here. */
(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  // Open on the Poblenou study cluster (CEP9, A160 and the screened candidates),
  // so the user sees the project area immediately instead of starting city-wide.
  const centre = [2.2, 41.404];
  const homeCamera = {center:centre,zoom:16.2,tilt:58,heading:350};
  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const fmt = (x, d = 0) => (x == null || Number.isNaN(x)) ? '—' : Number(x).toLocaleString('en-GB', {maximumFractionDigits: d, minimumFractionDigits: d});
  const pct = x => x == null ? '—' : `${Math.round(x * 100)}%`;
  const eur = x => x == null ? '—' : `${x < 0 ? '−' : ''}€${fmt(Math.abs(x))}`;
  // payback = discounted, at the NPV's rate (roi.py)
  const paybackYears = o => o.npv_eur > 0 ? (o.discounted_payback_years != null ? o.discounted_payback_years : o.discounted_payback_y) : null;
  const paybackText = (o, n = 25) => { const y = paybackYears(o); return y != null ? `Pays back in ${fmt(y, 1)} years` : `Doesn't pay back in ${n} years`; };
  const el = (tag, attrs = {}, parent) => {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (k === 'text') e.textContent = v; else if (k === 'class') e.className = v; else e.setAttribute(k, v);
    }
    if (parent) parent.append(e);
    return e;
  };

  let map = null, sceneView = null, bcnBuildings = null, osmBuildings = null, orthophotoLayer = null, ownerGraphics = null, sharingGraphics = null, sharingFootprints = null, sharingLabels = null, investmentArcs = null, buildingMarkers = null;
  let sharingSceneLayerView = null, sharingHighlightHandles = [], sharingRenderToken = 0;
  let investTargets = null, investTargetsFor = null;
  let partnerColorById = new Map();   // 12 Dec 2026: partner id -> its building's and arc's colour on the map (drawSharingMap)
  const HOST_RED = '#a7192b';         // the host's marker on the Sharing and Investment maps   // 12 Dec 2026: host and partner outlines the Investment camera fits (drawSharingMap)
  let sharingPartnerColors = new Map();   // neighbour feature -> its link's colour, 'removed' or null (drawSharingMap)
  // Sharing tab radar (sharing-radar.js, 6 Dec 2026): the tab the map last showed, the camera to restore, the 3D links
  let mapTab = null, radarTargets = null;
  // 14 Dec 2026: every tab or building change takes a new token; a camera move that waited (map shown, radar scan) and
  // finds the token changed does not move, so an old move never lands on the new tab
  let cameraToken = 0;
  // roof overlays per building section (7 Dec 2026): the sections of each building, the overlay's elevation mode,
  // and the building whose roof switched the visible 3D layer to Barcelona's
  let geometryEngine = null, reactiveUtils = null, MultipointClass = null, roofSectionCache = {}, ownerElevation = {mode:'relative-to-ground',offset:25}, autoSourceFor = null, autoSwitched = false;
  let homeDotLayer = null, homeDotNodes = [];
  let mapReady = false, buildings = [], current = null, siteData = null, neighbourGeoJSON = null;
  const cache = {};
  const state = {option: 'neat', wp: 540, orient: 'ew', conn: 'legal', showReal: true, scenario: null, roof: 'free', citySource: 'bcn', roofPhoto: false,
    removedPartners: new Set()};   // top partners the owner clicked off the Sharing map (per building, 7 Dec 2026)
  // roof_source 'pvgis_only' (step02 roof_source.py): no LiDAR tile yet, so every number gets an asterisk and the note
  const PVGIS_NOTE = '*Uses only PVGIS data: no LiDAR roof scan yet, so roof obstacles and shade from nearby buildings are not included. Panel count and kWh may be too high. On our two LiDAR-checked roofs, PVGIS only gave 90% (CEP9) and 49% (A160) more kWh.';
  const pvgisOnly = () => !!((current && current.owner && current.owner.roof_source === 'pvgis_only') ||
    (siteData && siteData.roof_source === 'pvgis_only'));
  const star = () => pvgisOnly() ? '*' : '';
  function setPvgis(id) {
    const on = pvgisOnly();
    $(id).hidden = !on;
    $(id).textContent = on ? ((current.owner && current.owner.roof_source_note) || (siteData && siteData.roof_source_note) || PVGIS_NOTE) : '';
  }
  // the option names, as on the buttons (option-labels.js): one helper for every tab
  const OL = window.OptionLabels, SCEN = OL.SCENARIO;
  // the case data for the chosen demand scenario (a case without scenarios is used as it is)
  // a case run for several layouts (run_all_properties --layouts, 3 Dec 2026): the Roof tab's layout picks the
  // Sharing and Investment numbers; the case's own (main) layout is the top-level block
  // Panel orientation (7 Dec 2026): 'ew' (East-West pairs, 10 deg) or 'south' (rows at the best tilt, worked examples
  // only: owner.south and layouts "<W>_<option>_south"). The owner's pick is kept across buildings, panel types and
  // layouts; a building without South results (screening) shows East-West and the South button is locked
  const southData = () => (current && current.owner && current.owner.south) || null;
  const orient = () => state.orient === 'south' && southData() ? 'south' : 'ew';
  const southTilt = () => { const S = southData(); return S && S.tilt_by_wp ? S.tilt_by_wp[String(state.wp)] : null; };
  const layoutKey = () => `${state.wp}_${state.option}${orient() === 'south' ? '_south' : ''}`;
  // South's sharing and investment (8 Dec 2026) are run on the hourly-coefficient route and the "closed at weekends"
  // schedule only: with South picked, those are forced and the others locked ("East-West only"); the owner's own
  // East-West route and schedule come back with East-West. CEP9's South is a roof what-if with no sharing run.
  const SOUTH_CONN = 'legal_hourly', SOUTH_SCHEDULE = 'closed_weekends', EW_ONLY = 'East-West only';
  // 8 Dec 2026 (follow-up): Sharing and Investment read the East-West results (moneyKey); South is a what-if on Roof
  // potential and Energy to spare only, to show East-West is the preferred layout. The shared orientation state is
  // kept, so the roof tabs still show the owner's pick.
  // 13 Dec 2026 (Breno): a building flagged "south_money" (UI/data/buildings.json, from examples/properties.json; CEM
  // Bogatell) also shows South on Sharing and Investment: moneyKey reads its "_south" layouts, and the South route
  // forcing below applies again (hourly route, closed at weekends). Every other building keeps the 8 Dec rule.
  const southMoney = () => !!(current && current.b && current.b.south_money);
  // South sharing and money are shown: South picked, a south_money building, and the case has South layouts with results
  const southSharing = () => orient() === 'south' && southMoney() && !!(siteData && siteData.layouts &&
    Object.entries(siteData.layouts).some(([k, e]) => k.endsWith('_south') && e && e.scenarios));
  const moneyKey = () => `${state.wp}_${state.option}${southSharing() ? '_south' : ''}`;
  const EW_ONLY_NOTE = 'East-West only: South is a what-if on Roof potential and Energy to spare';
  const EW_MONEY_NOTE = 'Sharing and money use East-West, the preferred layout. South is a what-if on the roof tabs only.';
  const SOUTH_MONEY_NOTE = 'South: hourly shares, closed at weekends (the only route run for South).';
  // removing partners on South (13 Dec 2026): only where the South layout has partner subsets; else shown, not clickable
  const SOUTH_NO_SUBSETS = 'Removing partners is East-West only';
  function southRoute() {
    if (southSharing()) {
      if (!state.ewRoute) state.ewRoute = {conn: state.conn, schedule: state.schedule};
      state.conn = SOUTH_CONN;
      if (siteData.schedules && siteData.schedules[SOUTH_SCHEDULE]) state.schedule = SOUTH_SCHEDULE;
    } else if (state.ewRoute) {
      if (siteData && siteData.scenarios) { state.conn = state.ewRoute.conn; state.schedule = state.ewRoute.schedule; }
      state.ewRoute = null;
    }
    routeLocks();
  }
  function routeLocks() {
    const on = southSharing();
    const lock = (b, locked, pressed) => {
      b.classList.toggle('locked', locked);
      b.disabled = locked;
      b.setAttribute('aria-disabled', String(locked));
      b.setAttribute('aria-pressed', String(pressed));
      let sub = b.querySelector('.seg-sub');
      if (locked && !sub) sub = el('span', {class: 'seg-sub', text: EW_ONLY}, b);
      if (!locked && sub) sub.remove();
      if (locked) b.title = 'South is worked out on the hourly-coefficient route, closed at weekends'; else b.removeAttribute('title');
    };
    document.querySelectorAll('#seg-conn button').forEach(b => lock(b, on && b.dataset.conn !== SOUTH_CONN, b.dataset.conn === state.conn));
    document.querySelectorAll('[data-sched-seg] button').forEach(b => lock(b, on && b.dataset.sched !== SOUTH_SCHEDULE, b.dataset.sched === state.schedule));
  }
  const layoutEntry = () => siteData && siteData.layouts ? siteData.layouts[moneyKey()] : null;
  const layoutFits = () => !(layoutEntry() && layoutEntry().fits === false);
  // the East-West layout has its own sharing and money results (follow-up, 8 Dec 2026): a case with a layouts block
  // that does not list the layout, or lists it as not run, has none, and nothing falls back to the main layout's money
  const NOT_RUN_LAYOUT = 'Not run yet: no sharing or money results for this layout. Pick another layout above.';
  function layoutRun() {
    const C = scheduleCase(), L = C && C.layouts;
    if (!L || !Object.keys(L).length) return true;
    const e = L[moneyKey()];
    return !!(e && (e.fits === false || (!e.not_run && (e.main || e.scenarios))));
  }
  // owner schedule (4 Dec 2026): the top level is the default schedule; siteData.schedules[k] holds the others
  function scheduleCase() {
    const S = siteData && siteData.schedules && state.schedule ? siteData.schedules[state.schedule] : null;
    return S && S.scenarios ? {...siteData, buildings: S.buildings, scenarios: S.scenarios, layouts: S.layouts || siteData.layouts} : siteData;
  }
  function layoutCase() {
    const C = scheduleCase();
    const L = C && C.layouts ? C.layouts[moneyKey()] : null;
    return L && L.fits && !L.main && L.scenarios ? {...C, buildings: L.buildings, scenarios: L.scenarios} : C;
  }
  // the hourly-coefficient route shows its own sharing result (agreed_hourly) in every tab
  const routeView = () => {
    const C = layoutCase();
    const V = C && C.scenarios ? {...C, ...C.scenarios[state.scenario]} : C;
    return V && state.conn === 'legal_hourly' && V.agreed_hourly ? {...V, agreed: V.agreed_hourly, guests: V.guests_hourly || V.guests} : V;
  };
  // ---- removing partners (7 Dec 2026): the owner clicks a top partner (an arrow on the Sharing map) to drop it. The
  // results for the partners left come from the pipeline (step 07 --partner-subsets: every subset of the top partners,
  // on both legal routes; step 08: roi[route].subsets), looked up by the sorted ids of the partners left. Nothing is
  // worked out here. A removed partner is not replaced. CEP9's members are its real agreement: not clickable.
  const CEP9_FIXED = 'Real CEP9 agreement, members fixed.';
  const NO_REPLACE = 'Removed partners are not replaced; the search only ranks the top 5 (ASSUMPTION).';
  const HOURLY_DILUTION = "With hourly coefficients, a member that can't use all of its share can lower the total slightly; removing it can raise shared kWh a little.";
  const MORE_PARTNERS_NOTE = 'More than 5 partners available on request as a service';
  const NOT_RUN_SUBSET = 'Not run yet: rerun sharing for this building to see results without this partner.';
  const WIRED_NOTE = 'Own cables: results without removed partners are not worked out.';
  const SHARE_NOT_RUN = 'Sharing with only these partners has no money results yet, so it is left out below.';
  // 8 Dec 2026: savings on the Sharing tab are shown with taxes (saving_with_taxes_eur). The subsets carry the guests'
  // saving without taxes only, so it is scaled with step 07's TAX_FACTOR (agreed_shares.py: electricity tax 5.11%,
  // then VAT 21%; ASSUMPTION) until a rerun writes guests_saving_with_taxes_eur
  const TAX_FACTOR = 1.0511 * 1.21;
  const withTaxes = (y, key) => y[key + '_with_taxes_eur'] != null ? y[key + '_with_taxes_eur'] : y[key + '_eur'] != null ? Math.round(y[key + '_eur'] * TAX_FACTOR) : null;
  // the choice list (7 Dec 2026): the top 5 partners the owner can pick, from a scenario block or a view; [] without the
  // top-5 search. On the hourly route all of them are in the community until the owner switches one off (10 Dec 2026,
  // round 2); the data's default_n (where the 250 kWh rule stopped) now only says what the published block was run with.
  const choiceCommunity = V => V && ((V.agreed_hourly && V.agreed_hourly.community) || (V.agreed && V.agreed.community));
  function topPartners(V) {
    const C = choiceCommunity(V);
    if (!C || C.min_gain_kwh == null || !Array.isArray(C.ranking)) return [];
    return C.ranking.map(r => r.building_id);
  }
  const clickablePartners = () => !!(current && current.b.id !== 'cep9' && siteData && siteData.scenarios) && !southNoSubsets();
  function southNoSubsets() {
    if (!southSharing()) return false;
    const L = siteData.layouts[moneyKey()], V = L && L.scenarios && (L.scenarios[state.scenario] || Object.values(L.scenarios)[0]);
    const A = V && (V.agreed_hourly || V.agreed);
    return !(A && A.partner_subsets && A.partner_subsets.subsets);
  }
  const onHourlyRoute = V => !!(state.conn === 'legal_hourly' && V && V.agreed_hourly && V.agreed_hourly.community);
  // the partners in play, which is also the default community: every listed partner on the hourly route; on the fixed
  // route, those that are members of its own (grown) community, which keeps its other members
  function partnersInPlay(V) {
    const top = topPartners(V);
    if (onHourlyRoute(V)) return top.slice(0, choiceCommunity(V).communities.length);
    const members = V && V.agreed && V.agreed.per_building;
    return members ? top.filter(i => i in members) : top;
  }
  // the partners the route's published block was run with (its agreed and roi blocks): on the hourly route the first
  // default_n, which can be fewer than the default community; on the fixed route its own members
  function publishedPartners(V) {
    const C = choiceCommunity(V);
    return onHourlyRoute(V) ? topPartners(V).slice(0, (C && C.default_n) || 0) : partnersInPlay(V);
  }
  const subsetKey = ids => [...ids].sort().join('|');
  // {top, shown, kept, key, removed, changed, published}: changed = the owner switched a partner off; published = the
  // partners left are those of the published block, so no precomputed subset is needed
  function partnerChoice(V) {
    const top = topPartners(V), shown = partnersInPlay(V);
    const kept = shown.filter(i => !state.removedPartners.has(i)), key = subsetKey(kept);
    const removed = shown.filter(i => state.removedPartners.has(i));
    return {top, shown, kept, key, removed, changed: removed.length > 0, published: key === subsetKey(publishedPartners(V))};
  }
  // a route's money with the partners left (step 08 roi[route].subsets[key]). The subsets carry year-1 money only, so an
  // option they leave unchanged (selling and the battery do not depend on the partners) keeps its published yearly
  // flows. On the fixed route a community that this route shares nothing with has no "share" result:
  // shareNotRun says so, and the option rows and the layout chart show it.
  function subsetMoney(R, rs, P) {
    const options = {};
    for (const [k, o] of Object.entries(rs.options)) options[k] = R.options[k] && R.options[k].npv_eur === o.npv_eur ? R.options[k] : o;
    const n = P.kept.length;
    return {...R, options, recommended: rs.recommended, subset: rs, shareNotRun: n > 0 && !rs.options.B && !!R.options.B,
      recommendation: String(rs.recommendation).replace(/share with .*? through/, `share with ${n} neighbour${n === 1 ? '' : 's'} through`)};
  }
  // a route's sharing block and ROI with the partners left; .missing names what has no precomputed result
  function withPartners(V) {
    if (!V || !V.agreed || !clickablePartners()) return V;
    const P = partnerChoice(V);
    const out = {...V, partnerChoice: P, partnerMissing: []};
    if (P.published) return out;
    const sub = V.agreed.partner_subsets && V.agreed.partner_subsets.subsets && V.agreed.partner_subsets.subsets[P.key];
    // a published subset (7 Dec 2026, slimmed): totals, n, and per_building rows for the host and the listed partners only
    if (sub) out.agreed = {...V.agreed, per_building: sub.per_building, used_kwh: sub.shared_kwh + sub.host_used_kwh,
      to_grid_kwh: sub.to_grid_kwh, used_share: sub.used_share, members_n: sub.n + 1, subset: sub};
    else out.partnerMissing.push('sharing');
    const R = V.roi && V.roi[state.conn], rs = R && R.subsets && R.subsets[P.key];
    if (rs) out.roi = {...V.roi, [state.conn]: subsetMoney(R, rs, P)};
    else if (R) out.partnerMissing.push('investment');
    return out;
  }
  const view = () => withPartners(routeView());
  const text = () => (siteData && siteData.text) || {};
  // fill {members}, {kwp}, ... in a sentence from the case's text block
  const fill = (s, vars) => (s || '').replace(/\{(\w+)\}/g, (m, k) => vars[k] != null ? vars[k] : m);
  function textVars() {
    const V = view();
    if (!V) return {};
    const A = V.agreed || {}, g = A.guest_price_share_of_grid;
    return {members: A.members_n != null ? A.members_n : A.per_building ? Object.keys(A.per_building).length : '—',
      kwp: V.facts && V.facts.kwp ? fmt(V.facts.kwp.v, 2) : '—',
      shared_used_share: V.facts && V.facts.shared_used_share ? pct(V.facts.shared_used_share.v) : '—',
      scenario: state.scenario ? OL.scenario(state.scenario) : '', guest_terms: g == null ? '' : g === 0 ? 'The energy is given for free.'
        : `Guests pay ${pct(g)} of the grid price for the solar they use.`};
  }
  function setHypo(id) {
    const label = siteData ? fill(text().kwp_label, textVars()) : '';
    $(id).hidden = !label;
    $(id).textContent = label;
  }
  function setScenario(k) {
    if (!siteData || !siteData.scenarios || !siteData.scenarios[k]) return;
    state.scenario = k;
    document.querySelectorAll('[data-scen-seg] button').forEach(x => x.setAttribute('aria-pressed', String(x.dataset.scen === k)));
    renderSharing(); renderInvestment();
  }
  // ranked neighbours (hourly route, 4 Dec 2026): direct hourly absorption, not a prediction model
  // Neighbour range (team decision, 4 Dec 2026): only 100 m is searched; wider ranges are locked, a service on request
  // 9 Dec 2026 (Daria's choice): the page's words say 150 m, as the dashed ring on the map. Words only: the neighbours
  // are still searched within 100 m measured edge to edge (step07), and the data files still say 100 m; shownRange
  // rewrites "within / beyond 100 m" in the data's sentences when they are shown.
  const SHOWN_RANGE_M = 150;
  const shownRange = s => s == null ? s : String(s).replace(/\b(within|beyond) 100 m\b/g, `$1 ${SHOWN_RANGE_M} m`);
  const WIDER_RANGE_NOTE = 'Wider ranges available on request as a service (Spanish rules allow up to 5 km for solar up to 5 MW, RDL 7/2026)';
  function rangeControl() {
    if ($('s-range')) return;
    const anchor = document.querySelector('#view-sharing .neighbour-heading');
    if (!anchor) return;
    const box = el('div', {id: 's-range', class: 'control range-control'});
    el('span', {text: 'NEIGHBOUR RANGE'}, box);
    const seg = el('div', {class: 'seg', role: 'group', 'aria-label': 'Neighbour range'}, box);
    el('button', {type: 'button', 'aria-pressed': 'true', text: `${SHOWN_RANGE_M} m`}, seg);
    for (const r of ['500 m', '1 km', '2 km']) {
      el('button', {type: 'button', class: 'locked', disabled: '', 'aria-disabled': 'true', 'aria-pressed': 'false',
        title: WIDER_RANGE_NOTE, 'aria-label': `${r} (locked): ${WIDER_RANGE_NOTE}`, text: '\u{1F512} ' + r}, seg);
    }
    el('small', {class: 'range-note', text: WIDER_RANGE_NOTE}, box);
    anchor.after(box);
  }
  // 10 Dec 2026: the partners are the cards of renderPartnerCards (a switch each); this block says how many are on and
  // what the community does with the solar. How they are picked is in the drop-down under the summary (#s-why).
  function renderCommunity(A, S) {
    const box = $('s-community');
    const C = A && A.community, has = !!(C && C.ranking && C.ranking.length);
    box.hidden = !has;
    box.replaceChildren();
    const RV = routeView(), hourly = onHourlyRoute(RV), greedy = has && C.min_gain_kwh != null, clickable = greedy && clickablePartners();
    $('s-partners-how').hidden = !has;
    for (const [id, words] of [['partners-no-replace', NO_REPLACE], ['partners-hourly-note', HOURLY_DILUTION]]) { $(id).hidden = !clickable; $(id).textContent = words; }
    whyDetails();
    if (!has) return;
    const comms = C.communities, found = `${fmt(C.found != null ? C.found : C.candidates)} found within ${SHOWN_RANGE_M} m · top ${comms.length} listed. `;
    // greedy: the top-5 partner search (6 Dec 2026, fixed_shares.py; min_gain_kwh marks it). Data from the earlier rule
    // (ranked alone, default N where the next adds < 5%) may remain on layouts not rerun: keep its own wording.
    $('s-partners-how').textContent = (!greedy
      ? 'Ranked by the kWh each building takes alone with the host (closer first on ties), on hourly coefficients. '
      : hourly ? `${found}By default all listed partners are in the community; switch any off to see the effect. Partners are listed by the solar they add (ASSUMPTION). `
      : `${found}Partners are listed by the solar they add (ASSUMPTION). On fixed shares the community keeps its own members; switch off any listed here to see the effect. `) +
      (greedy ? 'The investment tab uses the partners switched on here. Every combination of the listed partners was worked out. ' : '') +
      'A direct hourly calculation on synthetic demand, not a prediction model. Savings are euros a year, incl. taxes (electricity tax and VAT).';
    el('div', {class: 'sharing-flow-title', text: greedy ? 'PARTNERS PICKED BY THE SOLAR THEY ADD' : 'NEIGHBOURS RANKED BY THE SOLAR THEY CAN TAKE'}, box);
    const P = partnerChoice(RV), subs = A.partner_subsets && A.partner_subsets.subsets, sub = subs ? subs[P.key] : null;
    const count = el('p', {class: 'community-n', text: `${P.kept.length} of ${P.top.length || comms.length} partners on${P.changed ? ` · ${P.removed.length} removed by you` : ' (default)'}`}, box);
    if (clickable && P.changed) {
      const reset = el('button', {type: 'button', id: 'partners-reset', class: 'link-button', text: 'Reset partners'}, count);
      reset.addEventListener('click', resetPartners);
    }
    const x = sub || (P.changed || !hourly ? null : comms[comms.length - 1]);
    const line = y => `Shared: ${fmt(y.shared_kwh)}${S} kWh a year · the building uses ${fmt(y.host_used_kwh)}${S} kWh · to the grid ${fmt(y.to_grid_kwh)}${S} kWh` +
      (withTaxes(y, 'guests_saving') != null ? ` · guests save ${eur(withTaxes(y, 'guests_saving'))} a year` : '') + ' (modelled).';
    const sum = el('p', {class: 'scen-note'}, box);
    sum.textContent = !P.kept.length && sub
      ? `No partners: the host uses its own solar and the rest goes to the grid. The building uses ${fmt(sub.host_used_kwh)}${S} kWh · to the grid ${fmt(sub.to_grid_kwh)}${S} kWh a year (modelled).`
      : x ? line(x) : NOT_RUN_SUBSET;
    sum.dataset.subset = sub ? P.key : (P.changed ? 'missing' : 'default');
  }
  // the drop-down under the summary shows only where one of its texts does
  function whyDetails() { $('s-why').hidden = $('s-fixed-why').hidden && $('s-partners-how').hidden; }
  function resetPartners() { state.removedPartners.clear(); partnersChanged(); }

  // ---- the host's and the partners' cards (10 Dec 2026, was a numbered list with Remove links plus these rows) ----
  // One card per listed partner (the top 5), on or off: the switch does what Remove / Add back did (togglePartner), and
  // nothing is worked out here. A card that is off shows what that partner would use and save if switched on (its row
  // in the precomputed subset with it added). CEP9's members are its real agreement: no switch. Everything else that
  // was written in the list is the card's tooltip.
  const MAX_CARDS = 5;
  const PLOT_ID = /\d{7}[A-Z]{2}\d{4}[A-Z]/;
  // the partners the cards and the map's "Partners found" panel show: the listed ones (else the route's members, as
  // CEP9's), at most MAX_CARDS, each with its type, distance and icon; on = in the community; toggle = it has a switch,
  // locked when it is outside the fixed route's community and cannot join it
  function partnerList(V) {
    const RV = routeView(), A = V.agreed, C = A.community;
    const clickable = !!(C && C.min_gain_kwh != null && clickablePartners());
    const listed = clickable ? topPartners(RV) : [], P = clickable ? partnerChoice(RV) : null;
    const members = Object.entries(A.per_building).filter(([id]) => id !== 'host').sort((a, b) => b[1].share - a[1].share).map(([id]) => id);
    const ranking = new Map((C && C.ranking || []).map(r => [r.building_id, r]));
    const items = new Map((listed.length ? listed : members).slice(0, MAX_CARDS).map(id => {
      const r = ranking.get(id) || {}, info = V.buildings.find(x => x.id === id) || {};
      const label = info.label || id, name = label.replace(/\s*·\s*plot\s.*$/i, ''), use = r.use_type || info.kind || '';
      return [id, {id, r, word: typologyWord(r.use_type) || typologyWord(name) || typologyWord(info.kind) || 'Building',
        type: r.use_type ? typologyWord(r.use_type) || 'Building' : PLOT_ID.test(name) ? 'Building' : name,
        dist: r.distance_m != null ? `${fmt(r.distance_m)} m` : info.distance_label || 'location private',
        icon: ICONS.of(`${use} ${PLOT_ID.test(name) ? '' : name}`),
        on: !clickable || P.kept.includes(id), toggle: listed.includes(id), locked: !(P && P.shown.includes(id)),
        note: info.kind_note || r.kind_note || ''}];   // 12 Dec 2026: e.g. the fire station's "day shape: shop (ASSUMPTION)"
    }));
    return {RV, C, P, clickable, listed, members, items};
  }
  function renderPartnerCards(V, A, S) {
    const list = $('member-list');
    list.replaceChildren();
    const {RV, C, P, clickable, listed, members: rows, items} = partnerList(V), per = A.per_building;
    const subs = A.partner_subsets && A.partner_subsets.subsets;
    const ids = [...items.keys()];
    const on = id => items.get(id).on;
    const data = id => {
      if (on(id) && per[id]) return per[id];
      const s = subs && P && subs[subsetKey([...new Set([...P.kept, id])])];
      return s && s.per_building ? s.per_building[id] : (RV.agreed.per_building || {})[id];
    };
    const sharePct = s => s > 0 && s < 0.01 ? `${(s * 100).toFixed(1)}%` : pct(s);   // 0.4%, not 0%
    const maxShare = Math.max(1e-9, (per.host || {}).share || 0, ...ids.map(id => (data(id) || {}).share || 0));
    for (const id of ['host', ...ids]) {
      const isHost = id === 'host', m = isHost ? per.host : data(id), {r = {}, type, dist, icon, locked, note} = items.get(id) || {};
      if (isHost && !m) continue;
      const label = (V.buildings.find(x => x.id === id) || {}).label || id;
      const row = el('div', {class: `neighbour-row${isHost ? ' is-host' : ''}${isHost || on(id) ? '' : ' off'}`, 'data-partner': id}, list);
      el('span', {class: 'neighbour-icon', 'aria-hidden': 'true'}, row).innerHTML = ICONS.svg(isHost ? ICONS.of(current.b.kind) : icon);
      const c = el('div', {}, row);
      const saves = m && eur(withTaxes(m, 'saving')) + S;
      if (isHost) {
        el('strong', {text: label}, c);
        el('small', {text: `${sharePct(m.share)} of the solar on average · ${fmt(m.used_kwh)}${S} kWh of solar used a year · host`}, c);
      } else {
        el('strong', {class: 'partner-text', text: `${type} · ${dist} · ${m ? `${fmt(m.used_kwh)}${S} kWh of solar used a year · saves ${saves} a year` : "not in this route's community"}`}, c);
        const plot = PLOT_ID.exec(id);
        if (plot) el('small', {class: 'plot-id', text: `Plot ${plot[0]}`}, c);
        if (note) el('small', {class: 'kind-note', text: note}, c);
        row.title = southNoSubsets() ? SOUTH_NO_SUBSETS : partnerDetail(r, m, C, on(id), S);
      }
      const bar = el('div', {class: 'share-bar', role: 'img'}, c);
      bar.setAttribute('aria-label', m ? `${isHost ? label : type}: ${sharePct(m.share)} of the solar on average, ${fmt(m.used_kwh)} kilowatt hours of solar used a year; estimated saving ${eur(withTaxes(m, 'saving'))} a year incl. taxes` : `${type}: no share`);
      el('i', {}, bar).style.width = `${m ? m.share / maxShare * 100 : 0}%`;   // relative to the largest share
      if (isHost) {
        const right = el('div', {class: 'n-right'}, row);
        el('strong', {text: saves}, right);
        el('small', {text: 'a year'}, right);
      } else if (listed.includes(id)) {
        // a partner outside the fixed route's community cannot join it
        const t = el('button', {type: 'button', class: 'switch', role: 'switch', 'data-partner-toggle': id, 'aria-checked': String(on(id)),
          'aria-label': `${type}, ${dist}: in the community`}, row);
        t.disabled = locked;
        t.addEventListener('click', () => {
          togglePartner(id);
          const again = document.querySelector(`#member-list [data-partner-toggle="${id}"]`);
          if (again) again.focus({preventScroll: true});
        });
      }
    }
    // the rest of the route's community: not on a card, counted in the totals
    const others = (A.members_n != null ? A.members_n : rows.length + 1) - 1 - (listed.length ? P.kept.length : ids.length);
    if (others > 0)
      el('p', {class: 'smallprint member-others', text: `${fmt(others)} other member${others === 1 ? '' : 's'} of this route's community: counted in the totals above, not listed (at most ${MAX_CARDS} partners are shown).`}, list);
    if (clickable) {
      const seg = el('div', {class: 'seg', role: 'group', 'aria-label': 'More partners'}, el('div', {class: 'range-control partner-more'}, list));
      el('button', {type: 'button', class: 'locked', disabled: '', 'aria-disabled': 'true', 'aria-pressed': 'false', id: 'partners-more',
        title: MORE_PARTNERS_NOTE, 'aria-label': `More than 5 partners (locked): ${MORE_PARTNERS_NOTE}`, text: '🔒 More than 5 partners: service on request'}, seg);
    }
    colourMapPartners();     // 13 Dec 2026: the cards' titles in their building's map colour
  }
  // ---- "Partners found" on the map, bottom left (10 Dec 2026, round 2): the same partners, the same switches ----
  // Sharing: it waits for the radar's scan to end (radarDone), then the rows come in one by one; Investment: at once.
  // A phone's map is too low for it: there it stands in the Investment tab, and Sharing has the cards.
  let lcExpanded = false;     // "Compare the layouts" is open over the map (expandLayouts); the switches then sit beside it
  const PHONE_MAP = window.matchMedia('(max-width: 900px)');
  PHONE_MAP.addEventListener('change', () => renderMapPartners());
  let radarDone = false;
  function renderMapPartners(animate = false) {
    const box = $('map-partners'), dock = lcExpanded ? $('lc-pop-partners') : PHONE_MAP.matches ? $('i-partners-slot') : $('map-dock');
    if (box.parentElement !== dock) dock.prepend(box);
    const tab = document.body.dataset.mapView;
    let V = null; try { V = current && current.b.full && siteData ? view() : null; } catch (e) { V = null; }
    const due = tab === 'investment' ? !$('invest-full').hidden : tab === 'sharing' && radarDone && !PHONE_MAP.matches;
    const items = due && V && V.agreed && V.agreed.per_building && layoutFits() && layoutRun() ? [...partnerList(V).items.values()] : [];
    box.hidden = !items.length;
    if (box.hidden) { box.dataset.rows = ''; hoverPartner(null); return; }
    const wired = state.conn === 'wired' && items.some(x => x.toggle);
    const rows = JSON.stringify([current.b.id, wired, items.map(x => [x.id, x.word, x.dist, x.toggle, x.locked])]);
    box.classList.toggle('reveal', animate);
    // the same rows: only the switches change, so the one just used keeps the keyboard's focus and slides
    if (box.dataset.rows !== rows || animate) {
      box.dataset.rows = rows;
      box.replaceChildren();
      el('h3', {id: 'map-partners-title', text: 'Partners found'}, box);
      const add = (id, icon, words) => {
        const row = el('div', {class: 'map-partner', 'data-partner': id}, box);
        row.style.setProperty('--i', box.childElementCount - 1);
        row.insertAdjacentHTML('afterbegin', ICONS.svg(icon));
        el('span', {text: words}, row);
        row.addEventListener('mouseenter', () => hoverPartner(id));
        row.addEventListener('mouseleave', () => hoverPartner(null));
        return row;
      };
      add('host', ICONS.of(current.b.kind), 'Host').classList.add('is-host');
      for (const x of items) {
        const row = add(x.id, x.icon, `${x.word} · ${x.dist}`);
        if (x.note) el('small', {class: 'kind-note', text: x.note}, row.querySelector('span'));
        if (southNoSubsets()) row.title = SOUTH_NO_SUBSETS;
        if (!x.toggle || wired) continue;
        const t = el('button', {type: 'button', class: 'switch small', role: 'switch', 'data-partner-toggle': x.id, 'aria-label': `${x.word}, ${x.dist}: in the community`}, row);
        t.disabled = x.locked;
        t.addEventListener('click', () => togglePartner(x.id));
      }
      if (wired) el('p', {class: 'map-partners-note', title: WIRED_NOTE, text: 'Own cables: not worked out by partner.'}, box);
    }
    for (const x of items) {
      const row = box.querySelector(`[data-partner="${x.id}"]`), t = row.querySelector('[role=switch]');
      row.classList.toggle('off', !x.on);
      if (t) t.setAttribute('aria-checked', String(x.on));
    }
    colourMapPartners();
  }
  // 12 Dec 2026: each "Partners found" row in its building's map colour (icon and the switch when on, ARC_COLORS in the
  // same order as the map), the host in the host's red; a switched-off row is grey (.off in owner.css)
  // 13 Dec 2026 (Daria): the cards in the panel (#member-list) too: a chosen building's title in its map colour, a little
  // darker so yellow and green read (LABEL_TEXT_SHADE, as the map labels); the host in its red. Off cards stay grey.
  function colourMapPartners() {
    const box = $('map-partners');
    if (box) for (const row of box.querySelectorAll('.map-partner')) {
      const id = row.dataset.partner, c = id === 'host' ? HOST_RED : partnerColorById.get(id);
      if (c) row.style.setProperty('--pc', c); else row.style.removeProperty('--pc');
    }
    const list = $('member-list');
    if (list) for (const row of list.querySelectorAll('.neighbour-row')) {
      const id = row.dataset.partner, c = id === 'host' ? HOST_PAINT : partnerColorById.get(id);
      row.classList.toggle('pc', !!c);
      if (c) row.style.setProperty('--pc-ink', shade(c, LABEL_TEXT_SHADE)); else row.style.removeProperty('--pc-ink');
    }
  }

  // a partner card's tooltip: its yearly use, what adding it changes, and its solar on open and closed days
  function partnerDetail(r, m, C, isOn, S) {
    const out = [];
    if (!isOn) out.push('Off: the numbers are what it would use and save if switched on.');
    if (r.demand_kwh != null) out.push(`Uses ${fmt(r.demand_kwh)}${S} kWh of electricity a year.`);
    if (r.added_kwh != null) {
      const comms = C.communities || [];
      // the solar it uses in the community it joined (the top `rank`): joined_used_kwh when the run wrote it
      const joined = r.joined_used_kwh != null ? r.joined_used_kwh : r.rank === 1 && comms[0] ? comms[0].shared_kwh : r.used_kwh;
      out.push((r.added_kwh > 0 ? `Adding it raises solar used by ${fmt(r.added_kwh)}${S} kWh a year` : 'Adding it adds no solar used') +
        (r.added_kwh > 0 && joined != null && r.added_kwh < joined ? ' (lower: with shares fixed for each hour, the host sometimes gets less than it needs)' : '') + '.');
    }
    if (m) {
      const d = m.used_kwh_by_day_type;
      out.push(`${pct(m.share)} of the solar on average.`);
      if (d) out.push(`${fmt(d.open || 0)} kWh of solar on open days, ${fmt(d.closed || 0)} on closed days.`);
      if (m.own_use_covered_share != null) out.push(`Covers ${pct(m.own_use_covered_share)} of its own use.`);
      if (m.dwellings && m.per_dwelling_saving_with_taxes_eur != null) out.push(`${eur(m.per_dwelling_saving_with_taxes_eur)} a year per home (${fmt(m.dwellings)} homes).`);
      out.push('Savings incl. taxes.');
    }
    return out.join(' ');
  }
  // a click on the map, its "Partners found" panel or a card: drop the partner, or add it back; every tab redraws from
  // the precomputed subsets
  function togglePartner(id) {
    if (!clickablePartners() || !partnersInPlay(routeView()).includes(id)) return;
    if (state.removedPartners.has(id)) state.removedPartners.delete(id); else state.removedPartners.add(id);
    partnersChanged();
  }
  // for the browser tests: the same toggle, and where a partner's marker is on screen (to click it on the map)
  window.OwnerPartners = {toggle: id => togglePartner(id), reset: () => resetPartners(),
    removed: () => [...state.removedPartners],
    // z: a height in metres (true: where its type label hangs). 13 Dec 2026: on the tilted close view the ground point
    // can be behind another building, so the tests try a few heights
    screenOf: (id, z = 0) => {
      const f = (neighbourGeoJSON?.features || []).find(x => x.properties?.building_id === id);
      const at = f && sceneView ? sceneView.toScreen(new Point({longitude: sharingFeaturePoint(f)[0], latitude: sharingFeaturePoint(f)[1],
        z: z === true ? SHARING_LABEL_LIFT_M : Number(z) || 0})) : null;
      return at ? {x: at.x, y: at.y} : null;
    },
    // 13 Dec 2026: the camera's tilt and where the host is on screen (the Sharing close view after the scan)
    tilt: () => sceneView ? sceneView.camera.tilt : null,
    hostOnScreen: () => {
      const at = current && sceneView ? sceneView.toScreen(new Point({longitude: current.b.lon, latitude: current.b.lat})) : null;
      return at ? {x: at.x, y: at.y} : null;
    }};
  function partnersChanged() {
    renderSharing(); renderInvestment();
    if (mapTab === 'sharing' || mapTab === 'investment') drawSharingMap();
    window.SharingRadar && window.SharingRadar.mark && window.SharingRadar.mark([...state.removedPartners]);
  }
  function setSchedule(k) {
    state.schedule = k;
    document.querySelectorAll('[data-sched-seg] button').forEach(x => x.setAttribute('aria-pressed', String(x.dataset.sched === k)));
    renderSharing(); renderInvestment();
  }
  // "Typical (synthetic shape as is)" / "Closed at weekends" (step05 owner_schedule.py), next to the demand scenario
  function scheduleSwitch() {
    const has = !!(siteData && siteData.schedules);
    for (const id of ['scen-box-s', 'scen-box-i']) {
      const anchor = $(id);
      let box = anchor.parentNode.querySelector(`[data-sched-for="${id}"]`);
      if (!box) {
        box = el('div', {class: 'control', 'data-sched-for': id});
        el('span', {text: 'OPENING SCHEDULE'}, box);
        el('div', {class: 'seg', role: 'group', 'aria-label': 'Opening schedule', 'data-sched-seg': ''}, box);
        anchor.after(box);
      }
      box.hidden = !has;
      const seg = box.querySelector('[data-sched-seg]');
      seg.replaceChildren();
      if (!has) continue;
      for (const k of siteData.schedule_order || Object.keys(siteData.schedules)) {
        const b = el('button', {type: 'button', 'data-sched': k, 'aria-pressed': String(k === state.schedule),
          text: siteData.schedules[k].label + (k === siteData.default_schedule ? ' (default)' : '')}, seg);
        b.addEventListener('click', () => setSchedule(k));
      }
    }
    routeLocks();
  }
  function scenarioSwitch() {
    scheduleSwitch();
    const has = !!(siteData && siteData.scenarios);
    for (const id of ['scen-box-s', 'scen-box-i']) $(id).hidden = !has;
    document.querySelectorAll('[data-scen-seg]').forEach(seg => {
      seg.replaceChildren();
      if (!has) return;
      for (const k of siteData.scenario_order || Object.keys(siteData.scenarios)) {
        const b = el('button', {type: 'button', 'data-scen': k, 'aria-pressed': String(k === state.scenario),
          text: (SCEN[k] || k) + (k === siteData.default_scenario ? ' (default)' : '')}, seg);
        b.addEventListener('click', () => setScenario(k));
      }
    });
  }

  // ---------- tabs (keyboard as in web2) ----------
  const tabs = [...document.querySelectorAll('[data-view]')];
  // 13 Dec 2026: the Research tab is gone; every research link (the header's "Project research" and the evidence
  // links in the Roof, Sharing and Investment tabs) opens research.html#<anchor> as a normal page.
  function showView(name, focus = false) {
    document.body.dataset.mapView = name;
    if (name !== 'investment') shrinkLayouts(false);
    tabs.forEach(tab => {
      const active = tab.dataset.view === name;
      tab.setAttribute('aria-selected', String(active));
      tab.tabIndex = active ? 0 : -1;
      $(`view-${tab.dataset.view}`).hidden = !active;
      if (active && focus) tab.focus();
      // 14 Dec 2026 (phone): the tab row scrolls sideways there; bring the chosen tab into view
      if (active && tab.parentElement.scrollWidth > tab.parentElement.clientWidth + 1) tab.scrollIntoView({inline: 'nearest', block: 'nearest'});
    });
    $('map-investment').hidden = name !== 'investment';
    $('roof-imagery-control').hidden = name !== 'roof' || !current?.owner?.outline;
    if (name !== 'roof' && state.roofPhoto) setRoofPhoto(false, false);
    $('map-source-control').hidden = name === 'sharing' || name === 'investment' || state.roofPhoto;
    if (name === 'investment') renderInvestmentMap();
    // Energy to spare (7 Dec 2026): a scrolling panel with the panel plan and the charts takes the map's place (the 3D
    // map is only hidden); leaving the tab brings the map back and syncMapView frames it again
    if (window.HourlyCharts) { window.HourlyCharts.show(name === 'spare'); if (name === 'spare') renderSpareTab(); }
    syncMapView(name);
    renderMapPartners();
  }
  // the Energy to spare tab: the map's layout (state.wp / state.option, as the Roof tab) picks the numbers; a layout
  // picked there moves the Roof tab and the map panels with it, so the two tabs stay in step
  function renderSpareTab() {
    if (!window.HourlyCharts || !current) return;
    window.HourlyCharts.renderSpare(current.b, {layout: layoutKey(), plan: drawPlan, onLayout: pickLayout,
      // Panel orientation (8 Dec 2026): the Roof tab's switch and state; South where the hourly file has it
      orient: (parent, info) => orientPicker(parent, {id: 'spare-orient', on: info.south ? 'south' : 'ew',
        southNote: !southData() ? SOUTH_LOCKED : !info.southReady ? 'Not run yet' : null,
        onPick: k => { state.orient = k; renderOrient(); layoutChanged(); renderSpareTab(); }})});
  }
  // the Roof tab's Panel orientation switch on another tab (8 Dec 2026): {id, on: 'ew' | 'south', southNote: why South
  // is locked (null: open), onPick(k)}. Sharing and Investment: East-West only, South "Coming soon" (display only).
  const COMING_SOON = 'Coming soon';
  function orientPicker(parent, o) {
    const box = el('div', {class: o.plain ? 'control' : 'control hourly-control', id: o.id, 'data-picker': 'orient'}, parent);
    el('span', {text: 'PANEL ORIENTATION'}, box);
    const seg = el('div', {class: o.plain ? 'seg orient-seg' : 'seg hourly-seg orient-seg', role: 'group', 'aria-label': 'Panel orientation'}, box);
    const t = southTilt();
    for (const [k, main, sub] of [['ew', OL.ORIENT.ew, '10°'], ['south', OL.ORIENT.south, t != null ? `best tilt: ${t}°${southData() && southData().what_if ? ' · what-if' : ''}` : 'best tilt']]) {
      const b = el('button', {type: 'button', 'data-orient': k, 'aria-pressed': String(k === o.on)}, seg);
      el('span', {class: 'seg-main', text: main}, b);
      const s = el('span', {class: 'seg-sub', text: sub}, b);
      if (k === 'south' && o.southNote) {
        b.classList.add('locked'); b.disabled = true; b.setAttribute('aria-disabled', 'true'); b.title = o.southNote;
        b.setAttribute('aria-label', `South (locked): ${o.southNote}`);
        b.querySelector('.seg-main').prepend('🔒 ');
        if (o.southNote === COMING_SOON) s.textContent = COMING_SOON;
        if (o.southNote === EW_ONLY_NOTE) s.textContent = 'what-if on the roof tabs';
      } else if (o.onPick) b.addEventListener('click', () => { if (k !== o.on) o.onPick(k); });
    }
    return box;
  }
  $('lc-toggle').addEventListener('click', () => { lcTable = !lcTable; showLayoutView(); });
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

  // ---------- building list and search ----------
  const norm = s => s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
  function renderList() {
    const list = $('building-list');
    list.replaceChildren();
    // worked examples first (7 Dec 2026); a stable sort of a copy, so `buildings` itself keeps its order
    const ordered = [...buildings].sort((a, b) => (b.showcase ? 1 : 0) - (a.showcase ? 1 : 0));
    for (const b of ordered) {
      // 14 Dec 2026 (Daria): a screening-only building's icon in the map's gold, as its marker on the home map
      const btn = el('button', {type: 'button', class: `building-option${b.showcase ? '' : ' screening'}`, 'data-id': b.id}, list);
      el('span', {class: 'building-icon', 'aria-hidden': 'true'}, btn).innerHTML = window.TypeIcons.svg(window.TypeIcons.of(b.kind));
      const t = el('span', {}, btn);
      el('strong', {text: b.name}, t);
      el('small', {text: `${b.address} · ${b.kind}`}, t);
      // worked example or screening only (step 09 showcase.py, 4 Dec 2026); older data without the field shows nothing
      if (b.example_label) el('small', {class: `example-label${b.showcase ? ' showcase' : ''}`, text: b.example_label}, t);
      el('span', {class: 'option-icon', text: '↗', 'aria-hidden': 'true'}, btn);
      btn.addEventListener('click', () => select(b.id));
    }
    list.scrollTop = 0;
  }
  // the home map's markers (10 Dec 2026): the icon of the building's type (type-icons.js), green for a full study and
  // yellow for screening only. The key: the icons in both colours, then what each one means.
  const ICONS = window.TypeIcons, KEY_ICONS = ['school', 'office', 'housing', 'fire'];
  document.querySelectorAll('[data-status-key]').forEach(k => { const g = el('i', {}); g.innerHTML = KEY_ICONS.map(ICONS.svg).join(''); k.prepend(g); });
  for (const key of Object.keys(ICONS.TYPES)) el('span', {text: ICONS.TYPES[key][0]}, $('home-legend-types')).insertAdjacentHTML('afterbegin', ICONS.svg(key));
  const mapDrawn = () => document.querySelector('.map-stage').classList.remove('loading');
  function updateHomeDots() {
    $('home-legend').hidden = !!current;      // the key to the start page's dots
    if (!homeDotLayer || !sceneView) return;
    const show = !current;
    homeDotLayer.hidden = !show;
    if (buildingMarkers) buildingMarkers.visible = !show && !state.roofPhoto;     // the 3D dots: not under the icons
    if (!show) return;
    const mapWidth=$('map').clientWidth, mapHeight=$('map').clientHeight;
    homeDotNodes.forEach(({building, node}) => {
      const screen = sceneView.toScreen(new window.Point({longitude:building.lon,latitude:building.lat}));
      const visible = screen && Number.isFinite(screen.x) && Number.isFinite(screen.y) && screen.x >= 0 && screen.y >= 0 && screen.x <= mapWidth && screen.y <= mapHeight;
      node.hidden = !visible;
      if (visible) { node.style.left = `${screen.x}px`; node.style.top = `${screen.y}px`; }
    });
  }
  // the building whose marker is under a point of the map (the nearest one, at most 16 px away)
  function homeDotAt(x, y) {
    let best = null, reach = 16;
    for (const {building, node} of homeDotNodes) {
      if (node.hidden) continue;
      const d = Math.hypot(parseFloat(node.style.left) - x, parseFloat(node.style.top) - y);
      if (d <= reach) { best = building.id; reach = d; }
    }
    return best;
  }
  function goHome() {
    if (sceneView) sceneView.goTo({...homeCamera,center:[...centre]}, {duration:reducedMotion ? 0 : 1400}).catch(() => {});
  }
  function makeHomeDots() {
    homeDotLayer?.remove();
    homeDotNodes = [];
    homeDotLayer = document.createElement('div');
    homeDotLayer.className = 'home-dot-layer';
    homeDotLayer.setAttribute('aria-hidden', 'true');
    for (const building of buildings.filter(b => Number.isFinite(b.lat) && Number.isFinite(b.lon))) {
      const node = document.createElement('span');
      node.className = `home-dot${building.showcase ? ' showcase' : ''}`;
      node.dataset.type = ICONS.of(building.kind || '');
      node.innerHTML = ICONS.svg(node.dataset.type);
      node.title = building.example_label ? `${building.name} · ${building.example_label}` : building.name;
      homeDotLayer.append(node);
      homeDotNodes.push({building,node});
    }
    $('map').append(homeDotLayer);
    updateHomeDots();
  }
  $('building-search').addEventListener('input', event => {
    const q = norm(event.target.value.trim());
    let shown = 0;
    document.querySelectorAll('#building-list .building-option').forEach(btn => {
      const b = buildings.find(x => x.id === btn.dataset.id);
      const hit = !q || norm(`${b.name} ${b.address} ${b.kind} ${b.id}`).includes(q);
      btn.hidden = !hit;
      shown += hit;
    });
    $('no-results').hidden = shown > 0;
  });

  // ---------- selecting a building ----------
  async function loadJSON(path) {
    if (!cache[path]) cache[path] = fetch(path).then(r => { if (!r.ok) throw new Error(path); return r.json(); });
    return cache[path];
  }
  // the browser's Back button closes a building as "Change building" does (10 Dec 2026): opening one from the home map
  // adds one history entry, and coming back to the entry before it goes home (Forward opens the building again)
  let shownHash = location.hash;
  function recordBuilding(id) {
    const s = history.state || {};
    if (current || s.atHome) history.replaceState({building: id}, ''); else if (s.building !== id) history.pushState({building: id}, '');
  }
  window.addEventListener('popstate', event => {
    if (location.hash !== shownHash) { shownHash = location.hash; return; }     // a #link on the page, not a building
    const id = event.state && event.state.building;
    if (id) { if (!current || current.b.id !== id) select(id, false); } else if (current) closeBuilding();
  });
  async function select(id, record = true) {
    const b = buildings.find(x => x.id === id);
    if (!b) return;
    cameraToken++;
    if (record) recordBuilding(id);
    current = {b, owner: null};
    if (mapReady) mapDrawn();
    if (autoSwitched) state.citySource = 'osm';   // the next roof decides again (drawMap)
    autoSourceFor = null; autoSwitched = false;
    state.roofPhoto = false;
    orthophotoLayer && (orthophotoLayer.visible = false);
    $('roof-view-3d').setAttribute('aria-pressed', 'true');
    $('roof-view-photo').setAttribute('aria-pressed', 'false');
    updateHomeDots();
    $('welcome').hidden = true;
    $('study').hidden = false;
    $('case-name').firstChild.textContent = b.name;
    $('case-address').textContent = b.address;
    $('case-kind').textContent = b.kind.toUpperCase();
    $('case-example').hidden = !b.example_label;
    $('case-example').textContent = b.example_label || '';
    $('case-example').classList.toggle('showcase', !!b.showcase);
    $('map-caption').textContent = `${b.name.toUpperCase()} · ${b.address.split(',').slice(-1)[0].trim().toUpperCase()}`;
    showView('roof');
    $('change-building').focus({preventScroll: true});
    $('roof-pending').hidden = !!b.map;
    $('roof-ready').hidden = !b.map;
    $('roof-imagery-control').hidden = true;
    siteData = null;
    neighbourGeoJSON = null;
    if (!b.map) {
      clearMap();
      $('map-legend').hidden = true;
      $('candidate-scale').textContent = b.pending ? `Pending: ${b.pending}` : (b.scale || 'Building scale is awaiting review.');
      $('candidate-priority').textContent = b.priority || 'Screening status awaiting review.';
      $('candidate-location').textContent = Number.isFinite(b.lat) && Number.isFinite(b.lon)
        ? `Map position is an approximate ${b.coordinate_provider === 'ICGC' ? 'ICGC' : 'OpenStreetMap'} address match, not a verified parcel.`
        : 'An address-level map location has not been verified yet.';
      if (!Number.isFinite(b.lat) || !Number.isFinite(b.lon)) $('map-caption').textContent = `${b.name.toUpperCase()} · LOCATION TO CONFIRM`;
      $('candidate-source').hidden = !b.source_url;
      if (b.source_url) $('candidate-source').href = b.source_url;
      renderSharing(); renderInvestment(); flyTo(b);
      return;
    }
    try {
      const owner = await loadJSON(`data/${b.map}`);
      const details = b.full ? await loadJSON(`data/${b.full}`) : null;
      // sharing links: the case's members with a position (step 09 update_roi). A160 too (10 Dec 2026): its older
      // hand-checked file holds none of the five partners found since, so no link was drawn
      const neighbours = b.id === 'cep9' ? await loadJSON('data/cep9_sharing.geojson').catch(() => caseNeighbours(details, details)) : caseNeighbours(details, details);
      if (!current || current.b.id !== b.id) return;
      current.owner = owner;
      siteData = details;
      neighbourGeoJSON = neighbours;
      state.scenario = details && details.scenarios ? (details.default_scenario || Object.keys(details.scenarios)[0]) : null;
      state.conn = (details && details.default_conn) || 'legal';   // CEP9 pays no manager fee: legal_fee0
      // 8 Dec 2026: a case file with both legal and legal_fee0 (equal since the fee is 0) shows one "Legal, fixed"
      // button, the legal_fee0 one, so it opens on that one
      const roi0 = details && details.scenarios && state.scenario && details.scenarios[state.scenario] ? details.scenarios[state.scenario].roi : null;
      if (state.conn === 'legal' && roi0 && roi0.legal_fee0) state.conn = 'legal_fee0';
      state.schedule = details && details.schedules ? (details.default_schedule || Object.keys(details.schedules)[0]) : null;
      state.removedPartners = new Set();   // the owner's removed partners are per building
      state.roof = 'free';
      state.ewRoute = null;                          // the saved East-West route and schedule are per building
      state.option = owner.main_option || 'neat';   // 'max' where no neat block fits (run_all_properties.py)
      state.wp = 540;                                // every building opens on 540 W (the main layout)
      $('seg-wp').querySelectorAll('button').forEach(x => x.setAttribute('aria-pressed', String(Number(x.dataset.wp) === 540)));
      $('seg-option').querySelectorAll('button').forEach(x => x.setAttribute('aria-pressed', String(x.dataset.option === state.option)));
      $('seg-roof').querySelectorAll('button').forEach(x => x.setAttribute('aria-pressed', String(x.dataset.roof === 'free')));
      $('seg-conn').replaceChildren();     // each case lists its own routes
    } catch (e) {
      if (!current || current.b.id !== b.id) return;
      $('kwp-foot').textContent = 'The rooftop study could not be loaded';
      return;
    }
    scenarioSwitch();
    renderRoof();
    renderSharing();
    renderInvestment();
    flyTo(b);
    drawMap();
    // the Sharing tab was opened before this building's data arrived: the radar waited for it (see startRadar)
    if (radarWaiting && mapTab === 'sharing' && current && current.b.id === b.id) { const r = radarWaiting; radarWaiting = null; startRadar(r); }
  }
  $('change-building').addEventListener('click', () => {
    closeBuilding();
    history.replaceState({atHome: true}, '');
  });
  function closeBuilding() {
    showView('roof');          // close the open tab first: the Research page, the charts panel, the radar, the money card
    if (sceneView && sceneView.popup && sceneView.popup.visible) sceneView.popup.visible = false;      // it would cover the icons
    current = null;
    updateHomeDots();
    $('welcome').hidden = false;
    $('study').hidden = true;
    $('map-caption').textContent = 'EXPLORE THE CITY';
    $('map-legend').hidden = true;
    window.HourlyCharts && window.HourlyCharts.close();
    // a roof that switched the city to Barcelona's 3D buildings hands it back to the default on the way home
    if (autoSwitched) state.citySource = 'osm';
    autoSourceFor = null; autoSwitched = false;
    clearMap();
    goHome();
    $('building-search').focus({preventScroll: true});
  }

  // ---------- roof tab ----------
  function segment(groupId, key, onPick) {
    const group = $(groupId);
    group.querySelectorAll('button').forEach(btn => btn.addEventListener('click', () => {
      group.querySelectorAll('button').forEach(x => x.setAttribute('aria-pressed', String(x === btn)));
      onPick(btn.dataset[key]);
    }));
  }
  // a layout picked on another tab (Energy to spare, Sharing: HourlyCharts.layoutPicker, 8 Dec 2026) moves the Roof
  // tab's switches and the map with it: one state (state.wp / state.option) for every tab
  function pickLayout(key) {
    const m = /^(540|420)_(neat|max)(_south)?$/.exec(key);
    if (!m || key === layoutKey()) return;
    state.wp = Number(m[1]); state.option = m[2];
    if (southData()) state.orient = m[3] ? 'south' : 'ew';
    renderOrient();
    $('seg-wp').querySelectorAll('button').forEach(x => x.setAttribute('aria-pressed', String(Number(x.dataset.wp) === state.wp)));
    $('seg-option').querySelectorAll('button').forEach(x => x.setAttribute('aria-pressed', String(x.dataset.option === state.option)));
    layoutChanged();
  }
  // the Sharing tab's Panel type + Layout switches: a layout is open when the pipeline ran its sharing (the schedule's
  // layouts block: fits, not "not_run", the main layout or its own scenarios). CEP9's sharing is the real plant's
  // agreement: "As installed" only, the modelled layouts locked. Buildings without a layouts block: the main layout.
  const NO_SHARING_RUN = 'Not run yet: no sharing results for this layout.';
  function sharingLayouts(tab = 'sharing') {
    const slot = $(`${tab}-layouts-slot`);
    slot.replaceChildren();
    if (!window.HourlyCharts || !current || !current.owner || !siteData) return;
    const real = current.b.id === 'cep9' || (siteData.scenarios == null && current.owner.real && !siteData.layouts);
    const C = scheduleCase(), L = C && C.layouts;
    const main = `540_${current.owner.main_option || 'neat'}`;
    const ready = k => real ? k === 'as_installed'
      : L ? !!(L[k] && L[k].fits !== false && !L[k].not_run && (L[k].main || L[k].scenarios))
      : k === main;
    // East-West layouts only (follow-up, 8 Dec 2026); a pick keeps the roof tabs' orientation
    // Investment (follow-up, 8 Dec 2026): the same switches; a layout without money results is locked, "Not run yet"
    // 13 Dec 2026: with South shown (south_money building), the switches read and pick the "_south" layouts
    const sfx = southSharing() ? '_south' : '';
    const wrap = window.HourlyCharts.layoutPicker(slot, {id: `${tab}-layouts`, key: real ? 'as_installed' : moneyKey(), last: moneyKey(),
      sfx, asInstalled: real, ready, lockNote: tab === 'sharing' ? NO_SHARING_RUN : COST_NOT_RUN,
      onPick: k => pickLayout(sfx ? k : k + (orient() === 'south' ? '_south' : ''))});
    ewNote(wrap, `${tab === 'sharing' ? 'sharing' : 'invest'}-ew-note`);
    // the orientation switch: open for a south_money building with South results (the roof tabs' pick, both ways);
    // every other building: East-West only, South "what-if on the roof tabs"
    const open = southMoney() && southData() && Object.keys(siteData.layouts || {}).some(k => k.endsWith('_south'));
    orientPicker(wrap, {id: `${tab === 'sharing' ? 'sharing' : 'invest'}-orient`, on: open ? orient() : 'ew',
      southNote: open ? null : EW_ONLY_NOTE,
      onPick: open ? k => { state.orient = k; renderOrient(); layoutChanged(); } : null});
  }
  // the one-line note above the orientation switch on Sharing / Investment when South is the roof tabs' pick; a
  // south_money building (13 Dec 2026) has no East-West note: with South shown it says which route South was run on
  function ewNote(parent, id) {
    const sm = southMoney();
    const p = el('p', {class: 'scen-note ew-note', id, text: sm ? SOUTH_MONEY_NOTE : EW_MONEY_NOTE}, parent);
    p.hidden = sm ? !southSharing() : orient() !== 'south';
    return p;
  }
  function layoutChanged() {
    renderRoof(); drawMap();
    if (!current || !current.owner) return;
    neighbourGeoJSON = layoutRun() ? caseNeighbours(layoutCase()) : null;
    renderSharing(); renderInvestment();
  }
  segment('seg-option', 'option', v => { state.option = v; layoutChanged(); });
  segment('seg-wp', 'wp', v => { state.wp = Number(v); layoutChanged(); });
  // Panel orientation: a locked South button (no South results here) does nothing
  $('seg-orient').querySelectorAll('button').forEach(btn => btn.addEventListener('click', () => {
    if (btn.disabled || btn.classList.contains('locked')) return;
    state.orient = btn.dataset.orient;
    renderOrient();
    layoutChanged();
  }));
  const SOUTH_LOCKED = 'South is worked out for the worked examples only';
  function renderOrient() {
    const box = $('seg-orient');
    if (!box) return;
    const S = southData(), on = orient();
    box.querySelectorAll('button').forEach(x => x.setAttribute('aria-pressed', String(x.dataset.orient === on)));
    const south = box.querySelector('[data-orient="south"]'), sub = south.querySelector('.seg-sub');
    south.classList.toggle('locked', !S);
    south.disabled = !S;
    south.setAttribute('aria-disabled', String(!S));
    if (S) south.removeAttribute('title'); else south.title = SOUTH_LOCKED;
    const t = southTilt();
    sub.textContent = !S ? 'worked examples only' : `best tilt: ${t != null ? t : '—'}°${S.what_if ? ' · what-if' : ''}`;
    southRoute();
  }
  segment('seg-roof', 'roof', v => { state.roof = v; renderRoof(); drawMap(); });
  $('show-real').addEventListener('change', e => {
    state.showReal = e.target.checked;
    drawMap();
    const v = layout();
    if (v && v.panels) drawMonths(v);
  });

  // 9 Dec 2026 (Breno): the two halves of an East-West pair are named by the way they point (east / west), not
  // "sunnier side" / "other way". Half 0 faces the owner file's azimuth_deg (step 02 lay_out_ew: of the two directions
  // square to the roof's long axis, the one closer to south), half 1 the opposite way. Barcelona's grid gives about
  // 135 deg (SE) or 220 deg (SW), so one half points east and the other west; the compass point is added in brackets.
  // A South layout has one direction only.
  const COMPASS8 = ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'];
  function panelHalfLabels(o, v) {
    if (v && v.orientation === 'south') return [`Panel row facing south, tilted ${v.tilt_deg}°`, null];
    const az = o && Number.isFinite(o.azimuth_deg) ? o.azimuth_deg : 180;
    const name = a => {
      a = ((a % 360) + 360) % 360;
      const c = COMPASS8[Math.round(a / 45) % 8];
      return c === 'N' ? 'north' : c === 'S' ? 'south' : `${a < 180 ? 'east' : 'west'} (${c})`;
    };
    return [`Panel half facing ${name(az)}`, `Panel half facing ${name(az + 180)}`];
  }
  function layout() {
    const o = current && current.owner;
    const L = o && (state.roof === 'empty' && o.layouts_empty ? o.layouts_empty : o.layouts);
    return L ? L[layoutKey()] : null;
  }
  // the real plant's months (CEP9): the same values the Research tab draws, its "actual" layout in site_data.json
  const realMonths = () => {
    const a = current && current.owner && current.owner.real && siteData && siteData.roof && (siteData.roof.variants || []).find(x => x.actual);
    return a && Array.isArray(a.monthly_kwh) && a.monthly_kwh.length === 12 ? a.monthly_kwh : null;
  };
  // the drop-down with a case's own words on how it was worked out: CEP9 is measured, the others are screening estimates
  const screeningTitle = () => current && current.b.id === 'cep9' ? 'How is this case study measured?' : 'How is the screening estimate made?';
  const MONTH_DAYS = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];   // 2025
  const MONTH_NAMES = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
  function drawMonths(v) {
    const months = $('months');
    months.replaceChildren();
    const o = current.owner;
    const real = state.showReal ? realMonths() : null;
    months.classList.toggle('grouped', !!real);
    $('months-legend').hidden = !real;
    const max = Math.max(...Object.values(o.layouts).flatMap(x => x.monthly_kwh || [0]), ...(real || [0]));
    (v.monthly_kwh || []).forEach((m, i) => {
      const box = el('span', {class: 'month-group'}, months);
      const bar = el('i', {title: `${MONTH_NAMES[i]}: ${fmt(m)} kWh, our layout`}, box);
      bar.style.height = `${Math.max(2, (m / max) * 100)}%`;
      if (real) {
        const rb = el('i', {class: 'real', title: `${MONTH_NAMES[i]}: ${fmt(real[i])} kWh, real plant (reported yearly total, our monthly shape)`}, box);
        rb.style.height = `${Math.max(2, (real[i] / max) * 100)}%`;
      }
      // the month's average day, just above the taller bar (10 Dec 2026); fitMonthDays writes it
      const day = el('span', {class: 'month-day', 'data-kwh': fmt(m / MONTH_DAYS[i]), title: `${MONTH_NAMES[i]}: an average day makes ${fmt(m / MONTH_DAYS[i])} kWh`}, box);
      day.style.bottom = `${Math.max(2, (Math.max(m, real ? real[i] : 0) / max) * 100)}%`;
    });
    monthsWidth = -1;
    fitMonthDays();
  }
  // the 12 labels on one line at 11 px: "159 kWh", or "159kWh" a little smaller where that is what fits the month's
  // width; on a narrow panel the unit goes under the number, so no two labels overlap
  let monthsWidth = -1, monthsWatched = false;
  function fitMonthDays() {
    const months = $('months'), labels = [...months.querySelectorAll('.month-day')], width = months.clientWidth;
    if (!monthsWatched && window.ResizeObserver) {
      monthsWatched = true;
      new ResizeObserver(fitMonthDays).observe(months);
      if (document.fonts && document.fonts.ready) document.fonts.ready.then(() => { monthsWidth = -1; fitMonthDays(); });
    }
    if (!labels.length || !width || width === monthsWidth) return;      // the tab is hidden: the observer calls again
    monthsWidth = width;
    const room = width / 12 - 2;
    const fits = ([gap, px]) => labels.every(l => textWidth(gap === '\n' ? l.dataset.kwh : `${l.dataset.kwh}${gap}kWh`, px) <= room);
    // 14 Dec 2026 (phone, 500 px or less): the number only at 9 px, the unit said once under the axis (#months-unit);
    // where even the numbers would touch (about 360 px), every other month and the highest month only
    const phone = window.matchMedia('(max-width: 500px)').matches;
    months.classList.toggle('numbers-only', phone);
    if (phone) {
      months.classList.remove('two-lines');
      const crowded = labels.some(l => textWidth(l.dataset.kwh, 9) > room);
      const top = labels.reduce((b, l) => (parseFloat(l.dataset.kwh.replace(/[^0-9.]/g, '')) > parseFloat(b.dataset.kwh.replace(/[^0-9.]/g, '')) ? l : b), labels[0]);
      labels.forEach((l, i) => { l.textContent = l.dataset.kwh; l.style.fontSize = '9px'; l.hidden = crowded && i % 2 === 1 && l !== top; });
      return;
    }
    labels.forEach(l => { l.hidden = false; });
    const [gap, size] = [[' ', 11], ['', 11], ['', 10.5], ['', 10], ['', 9.5], ['\n', 11], ['\n', 10], ['\n', 9]].find(fits) || ['\n', 8];
    months.classList.toggle('two-lines', gap === '\n');
    for (const l of labels) { l.textContent = `${l.dataset.kwh}${gap}kWh`; l.style.fontSize = `${size}px`; }
  }
  // ---------- estimated costs (8 Dec 2026) ----------
  // The upfront cost and the yearly maintenance the Investment tab already uses (step 08 roi.py): option A, the panels
  // alone (capex_eur, year1.upkeep_eur), of the layout, panel type and orientation picked, on the route shown. Nothing
  // is worked out here. A layout without money results (not in the case's layouts block, or not run) is "Not run yet";
  // CEP9's money results are its real plant's: shown as installed on Investment, Not run yet for the modelled layouts.
  const COST_NOT_RUN = 'Not run yet';
  function panelCosts(tab) {
    if (!siteData || !current || !current.owner) return null;
    const C = scheduleCase(), L = C && C.layouts;
    const key = tab === 'roof' ? layoutKey() : moneyKey();     // Investment: East-West, or South for a south_money building (13 Dec 2026)
    let asInstalled = false, V = null;
    if (L && Object.keys(L).length) {
      const e = L[key];
      if (!(e && e.fits !== false && !e.not_run && (e.main || e.scenarios))) return null;
      const blk = (e.main ? C.scenarios : e.scenarios) || {};
      V = blk[state.scenario] || blk[Object.keys(blk)[0]];
    } else if (current.owner.real) {
      if (tab !== 'investment') return null;
      asInstalled = true;
      V = routeView();
    } else V = routeView();
    const R = V && V.roi && (V.roi[state.conn] || V.roi[Object.keys(V.roi)[0]]);
    const A = R && R.options && R.options.A;
    return A && A.capex_eur != null && A.year1 && A.year1.upkeep_eur != null ? {capex: A.capex_eur, upkeep: A.year1.upkeep_eur, asInstalled} : null;
  }
  function renderCosts() {
    for (const [p, tab] of [['rc', 'roof'], ['ic', 'investment']]) {
      const c = panelCosts(tab), S = star();
      for (const [k, v] of [['capex', c && `${eur(c.capex)}${S}`], ['upkeep', c && `${eur(c.upkeep)}${S} a year`]]) {
        const e = $(`${p}-${k}`);
        e.textContent = v || COST_NOT_RUN;
        e.classList.toggle('not-run', !v);
        if (v) e.removeAttribute('title'); else e.title = COST_NOT_RUN;
      }
      $(`${p}-costs`).dataset.layout = c ? (c.asInstalled ? 'as_installed' : tab === 'roof' ? layoutKey() : moneyKey()) : 'not-run';
      $(`${p}-cost-note`).textContent = `*Battery and sharing cables not included in this estimate.${c && c.asInstalled ? ` CEP9: the real plant as installed (${fmt(current.owner.real.panels)} panels).` : ''}`;
    }
  }
  // ---------- the green box (10 Dec 2026): panels and solar a year, then the nameplate, blocks and average day ----------
  const RATED_TIP = 'Nameplate power: panels × watts each, measured under lab test conditions (1,000 W/m² sun, 25 °C). ' +
    'On a real roof, output peaks at about 75–85% of this, around noon on clear days in spring and summer.';
  function roofFoot(foot, kwp, blocks, kwh, id) {
    foot.replaceChildren();
    el('span', {class: 'metric-tip', title: RATED_TIP, tabindex: '0', text: 'Rated for'}, foot);
    foot.append(' ');
    el('span', {...(id ? {id} : {}), text: `${kwp} kWp`}, foot);
    foot.append(` · ${blocks} ${blocks === 1 ? 'block' : 'blocks'} · ${fmt(kwh / 365)}${star()} kWh on an average day`);
  }
  function roofEmpty(message) {
    $('m-panels').textContent = $('f-kwh').textContent = '—';
    $('kwp-foot').textContent = message;
    $('months').replaceChildren();
  }
  // CEP9, the actual case: the plant's reported figures, in the same form
  function roofReal(real) {
    $('metric-real').hidden = !real;
    if (!real) return;
    $('metric-real-label').textContent = `REAL PLANT · AS REPORTED · ${fmt(real.kwp / real.panels * 1000)} W`;
    $('m-real-panels').textContent = fmt(real.panels);
    $('m-real-kwh').textContent = `~${fmt(real.yearly_kwh)}`;
    roofFoot($('m-real-foot'), fmt(real.kwp, 2), real.blocks, real.yearly_kwh);
  }
  function renderRoof() {
    renderOrient();
    renderCosts();
    const v = layout();
    const o = current.owner;
    $('roof-imagery-control').hidden = !o?.outline || document.querySelector('[data-view][aria-selected="true"]')?.dataset.view !== 'roof';
    roofReal(o && o.real);
    if (!v) { roofEmpty('This layout has not been run for this building'); return; }
    if (!v.panels) {
      $('metric-label').textContent = `SOLAR POTENTIAL · ${v.name.toUpperCase()} · ${v.panel_wp} W`;
      roofEmpty('Does not fit: no block of this layout fits on this roof');
      return;
    }
    const south = orient() === 'south';
    $('metric-label').textContent = `SOLAR POTENTIAL · ${v.name.toUpperCase()} · ${v.panel_wp} W${south ? ` · SOUTH ${v.tilt_deg}°${southData().what_if ? ' · WHAT-IF' : ''}` : ''}`;
    const S = star();
    $('m-panels').textContent = fmt(v.panels) + S;
    $('f-kwh').textContent = fmt(v.yearly_kwh) + S;
    roofFoot($('kwp-foot'), fmt(v.kwp, 1) + S, v.blocks, v.yearly_kwh, 'kwp');
    drawMonths(v);
    $('roof-rule').textContent = `${v.name}: ${v.rule}.`;
    setHypo('roof-hypo');
    $('roof-screening-title').textContent = screeningTitle();
    setPvgis('roof-pvgis');
    const hasEmpty = !!o.layouts_empty;
    $('roof-state-box').hidden = !hasEmpty;
    $('roof-empty-note').hidden = !(hasEmpty && state.roof === 'empty');
    const usable = hasEmpty && state.roof === 'empty' ? o.usable_empty_m2 : o.usable_m2;
    const where = pvgisOnly() ? 'the Catastro footprint minus a 0.5 m edge strip (no LiDAR roof scan yet)' : 'read from ICGC LiDAR';
    $('roof-copy').textContent = south
      ? `Tidy rows of panels facing the building's southern side, tilted ${v.tilt_deg}°, spaced so they don't shade each other. The tool tried tilts from 10° to 35° and kept the one that gives the most energy. Pick a layout and a panel size; the map shows every panel.`
      : pvgisOnly()
      ? 'Tidy blocks of East-West panel pairs, laid on the Catastro footprint treated as one flat roof (no LiDAR scan yet). Pick a layout and a panel size; the map shows every panel.'
      : 'Tidy blocks of East-West panel pairs, laid on the flat roof read from ICGC LiDAR. Pick a layout and a panel size; the map shows every panel.';
    $('roof-method').textContent = south
      ? `Panels are ${v.tilt_deg}° rows facing ${fmt(southData().azimuth_deg)}° (square to the building; of the two southern directions, the one that makes more energy), spaced so the 21 December noon sun (25° high) clears the row in front. Tilts tried: ${(southData().tilts_tried || []).join(', ')}°; the one with the most yearly kWh is kept (ties within 0.5% go to the lower tilt). Sunlight comes from a PVGIS typical year with shade from the LiDAR surface. Structural, electrical and access checks are still needed.`
      : pvgisOnly()
      ? 'Panels are 10° East-West pairs, back to back, 0.40 m between pairs, on one shared grid along the building\'s long axis. Sunlight comes from a PVGIS typical year with PVGIS\'s terrain horizon only: no shade from nearby buildings, and no plant rooms or skylights on the roof. Structural, electrical and access checks are still needed.'
      : 'Panels are 10° East-West pairs, back to back, 0.40 m between pairs, on one shared grid along the building\'s long axis. Sunlight comes from a PVGIS typical year with shade from the LiDAR surface. Structural, electrical and access checks are still needed.';
    const ex = o.existing_pv;
    const exText = ex ? (ex.checked ? ` Panels already on the roof: about ${fmt(ex.panels)} (${fmt(ex.m2)} m², found on the aerial photo${pvgisOnly() ? ', not checked with LiDAR' : ''}); they are not ours and their output is never added.` : ' Existing panels not checked.') : '';
    const terr = o.terraces_m2 ? ` Terraces (not used): ${fmt(o.terraces_m2)} m², lower roofs more than ${fmt(o.terrace_drop_m || 7)} m below the main roof.` : '';
    const empty = (o.roof_assumption ? ` ${o.roof_assumption}` : '') + (south && southData().what_if ? ` ${southData().note || 'What-if: the real plant is East-West.'}` : '');
    $('roof-note').textContent = `${shownRange(o.note) || ''} Usable roof ${fmt(usable)}${star()} m², ${where}.${terr}${exText}${empty}`.trim();
    const real = o.real;
    $('real-box').hidden = !real;
    $('legend-real').hidden = !real;
    if (real) {
      const tb = $('real-table');
      tb.replaceChildren();
      for (const [label, p, k, e, key] of [
        [`Our layout (${v.name}, ${v.panel_wp} W)`, v.panels, v.kwp, v.yearly_kwh, 'ours'],
        [`Real plant (${real.source})`, real.panels, real.kwp, real.yearly_kwh, 'real']]) {
        const tr = el('tr', {}, tb);
        const td = el('td', {}, tr);
        el('i', {class: `bar-key ${key}`, 'aria-hidden': 'true'}, td);   // the colour of this row's bars in the chart
        td.append(el('strong', {text: label}));
        el('td', {text: fmt(p)}, tr); el('td', {text: fmt(k, 1)}, tr); el('td', {text: fmt(e)}, tr);
      }
    }
  }

  // a building that stopped at a step (run_all_properties.py): its reason, on every tab that has no result
  function pendingReason(id) {
    const r = current && current.b.pending;
    $(id).hidden = !r;
    $(id).textContent = r ? `Pending: ${r}` : '';
  }

  // ---------- sharing tab ----------
  // the partners the Sharing tab shows (7 Dec 2026): the listed partners switched on, on a route that has a community,
  // else every member of the route's sharing result; their hourly demand is summed for the day chart's purple line
  function sharingPartners(V) {
    const A = V && V.agreed;
    if (!A) return null;
    const C = A.community, route = CONN[state.conn] || null;
    const removed = clickablePartners() ? state.removedPartners : new Set();
    if (C && C.communities && C.communities.length && state.conn === 'legal_hourly') {
      const P = partnerChoice(routeView());
      return {ids: P.kept, route, removed: P.removed.length};
    }
    const ids = Object.keys(A.per_building || {}).filter(k => k !== 'host');
    return {ids: ids.filter(i => !removed.has(i)), route, removed: [...removed].filter(i => topPartners(V).includes(i)).length};
  }
  // the day chart (Production vs consumption, with the partners' consumption): redrawn by the partner switches and the route
  function drawSharingDay() {
    let v = null; try { v = current && current.b.full ? view() : null; } catch (e) { v = null; }
    window.HourlyCharts && window.HourlyCharts.render(current && current.b, {scenario: state.scenario, days: v && v.days, partners: sharingPartners(v),
      layout: current && current.owner && !(current.owner.real && current.b.id === 'cep9') ? moneyKey() : null});
  }
  const NOFIT = 'Does not fit: no block of this layout fits on this roof, so there is nothing to share or invest in. Pick another layout on the Roof tab.';
  // "28 buildings found within 150 m; N share the solar ...": also redrawn when a partner is switched (8 Dec 2026)
  function guestsLine(V = view()) {
    const A = V && V.agreed, S = star();
    if (!A) return;
    let G = V.guests;
    // 7 Dec 2026: with the listed partners or some of them removed, the line counts the partners left (precomputed subset)
    const PS = A.subset;
    if (G && PS && G.found_100m) {
      // as the default line: the spare solar taken up = the surplus minus what still goes to the grid (hourly
      // coefficients also move some of the host's own use to the guests, so the guests' gross kWh would overstate it)
      const left = Math.max(0, PS.to_grid_kwh || 0), taken = Math.max(0, G.surplus_kwh - left);
      G = {...G, sharing: PS.n, taken_kwh: taken, left_kwh: left, kept_share: G.surplus_kwh ? taken / G.surplus_kwh : 0};
    }
    $('s-guests').hidden = !G;
    $('s-fixed-why').hidden = !(G && G.sharing > 0);
    whyDetails();
    const nobody = !!(V.partnerChoice && V.partnerChoice.changed && !V.partnerChoice.kept.length);
    if (G) $('s-guests').textContent = ((PS && !PS.n) || nobody) && G.found_100m
      ? 'No partners: the host uses its own solar and the rest goes to the grid.'
      : !G.found_100m
      ? `No buildings within ${SHOWN_RANGE_M} m to share with: all ${fmt(G.surplus_kwh)}${S} kWh of spare solar goes to the grid.`
      : !G.sharing && A.community
      ? (A.community.min_gain_kwh != null
        ? `${fmt(G.found_100m)} buildings found within ${SHOWN_RANGE_M} m; on the hourly route none of them would add ${fmt(A.community.min_gain_kwh)} kWh a year or more of solar used (ASSUMPTION), so none is added. ${fmt(G.left_kwh)}${S} kWh goes to the grid.`
        : `${fmt(G.found_100m)} buildings found within ${SHOWN_RANGE_M} m; on the hourly route none of them can take spare solar. ${fmt(G.left_kwh)}${S} kWh goes to the grid.`)
      : !G.sharing
      ? `${fmt(G.found_100m)} buildings found within ${SHOWN_RANGE_M} m; none is added on the legal route: without them less than 5%` +
        ` of the solar goes to the grid (ASSUMPTION), or they could not use the spare solar. ${fmt(G.left_kwh)}${S} kWh goes to the grid.`
      : `${fmt(G.found_100m)} buildings found within ${SHOWN_RANGE_M} m; ${fmt(G.sharing)} share the solar. Of the ${fmt(G.surplus_kwh)}${S} kWh` +
        ` of spare solar, ${pct(G.kept_share)} is now used nearby; ${fmt(G.left_kwh)}${S} kWh is left over and goes to the grid.` +
        hostShortfall(A, G, PS, S);
  }
  // 8 Dec 2026, hourly route: when the host uses less of its own solar than alone (the hourly table is fixed in advance,
  // so in some hours the guests' shares take solar the host would have used), one sentence after the headline:
  // partners' solar used, the host's shortfall (its stand-alone self-use = output - spare solar, minus what it uses in
  // the community) and the rise in solar used (spare solar - what still goes to the grid, as the headline's share).
  // With the owner's choice of partners, the precomputed subset's numbers. Pere IV base: 71,155 / 8,744 / 62,411.
  function hostShortfall(A, G, PS, S) {
    if (!onHourlyRoute(routeView()) || !A.per_building || !A.per_building.host || A.generated_kwh == null) return '';
    const guestsUsed = PS ? PS.shared_kwh : (A.used_kwh != null ? A.used_kwh - A.per_building.host.used_kwh : null);
    const hostUsed = PS ? PS.host_used_kwh : A.per_building.host.used_kwh;
    const toGrid = PS ? Math.max(0, PS.to_grid_kwh || 0) : G.left_kwh;
    if (guestsUsed == null || hostUsed == null || toGrid == null) return '';
    const alone = A.generated_kwh - G.surplus_kwh, shortfall = Math.round(alone - hostUsed), rise = Math.max(0, G.surplus_kwh - toGrid);
    if (shortfall < 1) return '';
    return ` Partners use ${fmt(guestsUsed)}${S} kWh; the host uses ${fmt(shortfall)}${S} kWh less of its own solar than alone,` +
      ` because the hourly table is fixed in advance, so solar used rises by ${fmt(rise)}${S} kWh.`;
  }
  function renderSharing() {
    // hourly charts of the worked examples (hourly-charts.js, 6 Dec 2026), drawn once this tab's sections are set
    // the day chart (Production vs consumption) and the 8,760-hour spare chart, for every worked example
    queueMicrotask(drawSharingDay);
    sharingLayouts();
    $('sharing-profile').hidden = true;
    const V = view();
    const full = !!(current.b.full && V && V.agreed) && layoutFits() && layoutRun();
    // no surplus: one line saying why, instead of an empty sharing study (team rule, 3 Dec 2026)
    const none = full && V.facts && V.facts.surplus_kwh && V.facts.surplus_kwh.v === 0;
    $('sharing-full').hidden = !full || none;
    $('sharing-none').hidden = !none;
    $('sharing-pending').hidden = full;
    pendingReason('sharing-reason');
    if (current.b.full && !layoutFits()) { $('sharing-reason').hidden = false; $('sharing-reason').textContent = NOFIT; }
    else if (current.b.full && !layoutRun()) { $('sharing-reason').hidden = false; $('sharing-reason').textContent = NOT_RUN_LAYOUT; }
    if (none) {
      const cover = V.agreed.generated_kwh / V.facts.host_use_kwh.v;
      $('sharing-none-text').textContent = `The panels cover ${cover < 0.01 ? (cover * 100).toFixed(1) : Math.round(cover * 100)}%${star()} of this building's use, so nothing is left to share: the building uses every kWh itself.`;
      return;
    }
    if (!full) { renderCandidates(); return; }
    const F = V.facts, A = V.agreed, T = text(), vars = textVars();
    $('sharing-copy').textContent = fill(T.sharing_copy, vars);
    $('sharing-screening-title').textContent = screeningTitle();
    setHypo('s-hypo');
    setPvgis('s-pvgis');
    const S = star();
    $('s-used').textContent = Math.round(A.used_share * 100) + S;
    $('s-foot').textContent = `of ${fmt(A.generated_kwh)} kWh a year, under the ${T.shares_label || 'fixed shares'} · ${fmt(A.to_grid_kwh)} kWh still go to the grid`;
    $('s-host').textContent = pct(F.host_self_share.v) + S;
    $('s-spare').textContent = `${fmt(F.surplus_kwh.v)}${S} kWh`;
    $('s-weekend').textContent = `${fmt(F.surplus_weekend_kwh.v)}${S} kWh`;
    $('s-case').textContent = T.case_heading || `THE ${current.b.name.toUpperCase()} COMMUNITY`;
    $('s-members-note').textContent = shownRange(fill(T.members_note, vars));
    guestsLine(V);
    rangeControl();
    renderCommunity(A, S);
    const rows = Object.entries(A.per_building);
    const hostUsed = A.per_building.host ? A.per_building.host.used_kwh : 0;
    const guestUsed = A.used_kwh != null ? A.used_kwh - hostUsed : rows.filter(([id]) => id !== 'host').reduce((sum, [, m]) => sum + (m.used_kwh || 0), 0);
    const solarTotal = A.generated_kwh || (hostUsed + guestUsed + (A.to_grid_kwh || 0));
    const flow = $('sharing-flow');
    flow.replaceChildren();
    el('div', {class: 'sharing-flow-title', text: 'WHERE THE SOLAR GOES'}, flow);
    const track = el('div', {class: 'sharing-flow-track', role: 'presentation'}, flow);
    for (const [label, value, cls] of [['Used here', hostUsed, 'host'], ['Used nearby', guestUsed, 'guests'], ['Sent to grid', A.to_grid_kwh || 0, 'grid']]) {
      const segment = el('div', {class: `sharing-flow-segment ${cls}`, title: `${label}: ${fmt(value)} kWh/year`}, track);
      segment.style.width = `${solarTotal > 0 ? Math.max(0, value / solarTotal * 100) : 0}%`;
    }
    const flowLegend = el('div', {class: 'sharing-flow-legend'}, flow);
    for (const [label, value, cls] of [['Used here', hostUsed, 'host'], ['Used nearby', guestUsed, 'guests'], ['Grid export', A.to_grid_kwh || 0, 'grid']]) {
      const item = el('span', {}, flowLegend);
      el('i', {class: cls}, item);
      el('span', {text: `${label} · ${fmt(value)} kWh`}, item);
    }
    renderPartnerCards(V, A, S);
    $('s-small').textContent = fill(T.small_print, vars);
  }

  // candidate neighbours of a building whose sharing study is not run yet (A160), as in web2's case-study list,
  // each with whether our demand model covers it (step05 baseline_profiles.demand_model_fit)
  const FIT = {ready: ['Hourly profile available', '#2f7a52'], check: ['Profile mapping needs review', '#b07d1f'],
    not_covered: ['Profile unavailable', '#b0442f']};
  function renderCandidates() {
    const o = current.owner, n = (o && o.neighbours) || [];
    $('cand-box').hidden = $('cand-model').hidden = $('cand-small').hidden = !n.length;
    if (!n.length) return;
    $('cand-case').textContent = `THE ${current.b.name.toUpperCase()} CASE STUDY`;
    $('cand-note').textContent = n.length + " nearby buildings are included in this research scenario. They are potential users, not confirmed participants.";
    const list = $('cand-list');
    list.replaceChildren();
    for (const x of n) {
      const row = el('div', {class: 'neighbour-row'}, list);
      el('span', {class: 'neighbour-icon', 'aria-hidden': 'true'}, row).innerHTML = ICONS.svg(ICONS.of(x.building_use === 'Education' ? 'school' : x.building_use || ''));
      const c = el('div', {}, row);
      el('strong', {text: x.name.replace(/\s*\(.*\)$/, '')}, c);
      el('small', {text: `${x.building_use} · ${x.address}`}, c);
      if (x.scale || x.priority) el('small', {class: 'candidate-meta', text: [x.scale, x.priority].filter(Boolean).join(' · ')}, c);
      const r = el('div', {class: 'n-right'}, row);
      el('strong', {text: `${fmt(x.distance_m)} m`}, r);
      const tag = el('small', {text: FIT[x.fit.status][0]}, r);
      tag.style.color = FIT[x.fit.status][1];
    }
    const box = $('cand-fit');
    box.replaceChildren();
    const all = (o.host_fit ? [{name: `${current.b.name} (host)`, fit: o.host_fit}] : []).concat(n);
    for (const x of all) {
      const p = el('p', {}, box);
      el('strong', {text: `${x.name.replace(/\s*\(.*\)$/, '')}${x === all[0] && o.host_fit ? ' (host)' : ''}: ${FIT[x.fit.status][0].replace('Demand model: ', '').replace('Demand model ', '')}. `}, p);
      p.append(document.createTextNode(x.fit.note));
    }
    el('p', {text: 'The demand model is trained on GoiEner smart meters (mostly Basque Country, not Barcelona): it gives each building type its hourly shape; the yearly level still comes from floor area, not a meter.'}, box);
  }

  // ---------- investment tab ----------
  const NAMES = {A: ['Sell the surplus to the grid', 'Own use, exports compensated'], B: ['Share with neighbours', 'Guests pay for what they use'],
    C: ['Add a battery', 'Store the surplus for the evening'], 'B+C': ['Neighbours and a battery', 'Both together'],
    REF: ['CEP9\'s real terms', 'Power given to members for free']};
  // 4 Dec 2026: no manager fee (an owner may charge one; the tool doesn't assume it): legal = legal_fee0 = fixed shares
  const CONN = {legal_hourly: 'Legal, hourly coefficients', legal: 'Legal, fixed', legal_fee0: 'Legal, fixed', wired: 'Own cables'};
  function renderInvestment() {
    renderInvestmentTab();
    renderMapPartners();     // after the tab: it shows on Investment only when the tab has its numbers
  }
  function renderInvestmentTab() {
    // Historical ROI files can mix fixed coefficients and flexible wired
    // dispatch. Do not show their recommendation until the energy-flow
    // compatibility has been independently reviewed and explicitly marked.
    const V = view();
    sharingLayouts('invest');
    const full = !!(current.b.full && V && V.roi && V.roi_allocation_verified === true) && layoutFits() && layoutRun();
    $('invest-full').hidden = !full;
    $('invest-pending').hidden = full;
    pendingReason('invest-reason');
    if (current.b.full && !layoutFits()) { $('invest-reason').hidden = false; $('invest-reason').textContent = NOFIT; }
    else if (current.b.full && !layoutRun()) { $('invest-reason').hidden = false; $('invest-reason').textContent = NOT_RUN_LAYOUT; }
    if (!full) { shrinkLayouts(false); $('money-so-far').hidden = true; renderInvestmentMap(); return; }
    setHypo('i-hypo');
    setPvgis('i-pvgis');
    const S = star();
    const seg = $('seg-conn');
    if (!seg.childElementCount) {
      // the routes of the building's main (East-West) layout: a South view has only the hourly route
      const mainRoi = (siteData.scenarios && siteData.scenarios[state.scenario] && siteData.scenarios[state.scenario].roi) || V.roi;
      for (const k of Object.keys(CONN).filter(k => mainRoi[k])) {
        // CEP9 keeps its real fixed shares as the default; hourly coefficients are a "What if" there
        if (k === 'legal' && V.roi.legal_fee0) continue;     // an older file with both: one "Legal, fixed" button
        const label = k === 'legal_hourly' && siteData.default_conn && siteData.default_conn !== 'legal_hourly' ? `What if: ${CONN[k]}` : CONN[k];
        const b = el('button', {type: 'button', 'data-conn': k, 'aria-pressed': String(k === state.conn), text: label}, seg);
        b.addEventListener('click', () => {
          seg.querySelectorAll('button').forEach(x => x.setAttribute('aria-pressed', String(x === b)));
          state.conn = k; renderSharing(); renderInvestment();
          if (mapTab === 'sharing' || mapTab === 'investment') drawSharingMap();   // the route's own partners and links
        });
      }
    }
    routeLocks();
    renderCosts();
    const R = V.roi[state.conn] || V.roi[Object.keys(V.roi)[0]];
    const rec = R.options[R.recommended];
    // hourly coefficients: say what they are and offer the proposed table (4 Dec 2026)
    let cn = $('conn-note');
    if (!cn) { cn = el('p', {id: 'conn-note', class: 'scen-note'}); seg.closest('.controls').after(cn); }
    const H = state.conn === 'legal_hourly' && V.agreed && V.agreed.coefficients ? V.agreed : null;
    cn.hidden = !H;
    cn.replaceChildren();
    if (H) {
      cn.append(document.createTextNode((R.sharing_allocation_label || H.coefficients.label) + '. One coefficient per member for each hour, on open and closed days; each hour adds up to 1. '));
      if (H.csv) el('a', {href: H.csv, download: '', text: 'Download the table (CSV)'}, cn);
      cn.append(document.createTextNode(' The distributor needs a .txt file (CUPS;hour 1-8760;coefficient) that this tool does not write.'));
    }
    $('i-label').textContent = `RECOMMENDED · ${NAMES[R.recommended][0].toUpperCase()}`;
    $('i-npv').textContent = fmt(rec.npv_eur) + S;
    const years = R.costs.analysis_years ? R.costs.analysis_years.value : 25;
    $('i-foot').textContent = `Net present value · ${paybackText(rec, years)} · invest ${eur(rec.capex_eur)}`;
    // the partners removed on the Sharing map (7 Dec 2026): which result this is, or why it is still the default one
    let pn = $('i-partners');
    if (!pn) { pn = el('p', {id: 'i-partners', class: 'scen-note'}); $('i-foot').closest('.metric-card').after(pn); }
    const PC = V.partnerChoice;
    pn.hidden = !(PC && PC.changed);
    if (!pn.hidden) {
      const who = !PC.kept.length ? 'No partners: the host uses its own solar and the rest goes to the grid.'
        : `Partners: ${PC.kept.length} of the top ${PC.top.length} (${PC.removed.length} removed by you).`;
      pn.textContent = V.partnerMissing.includes('investment')
        ? `${who} ${state.conn === 'wired' ? `${WIRED_NOTE} These numbers are for all partners.` : NOT_RUN_SUBSET}`
        : `${who} ${R.shareNotRun ? SHARE_NOT_RUN : 'Results for these partners (precomputed).'} ${NO_REPLACE}`;
      pn.dataset.subset = V.partnerMissing.includes('investment') ? 'missing' : PC.key;
    }
    const chart = document.querySelector('.investment-chart');
    chart.querySelectorAll('.investment-chart-row').forEach(row => row.remove());
    const optionEntries = Object.entries(R.options);
    const scale = Math.max(1, ...optionEntries.map(([, o]) => Math.abs(o.npv_eur || 0)));
    const optionLabels = {A: 'Sell to grid', B: 'Share with neighbours', C: 'Add a battery', 'B+C': 'Share + battery', REF: 'CEP9 terms'};
    optionEntries.forEach(([k, o]) => {
      const chartRow = el('div', {class: 'investment-chart-row'}, chart);
      el('span', {text: optionLabels[k] || k}, chartRow);
      const track = el('div', {class: 'npv-track'}, chartRow);
      el('i', {class: 'npv-zero'}, track);
      const bar = el('i', {class: `npv-bar ${o.npv_eur < 0 ? 'negative' : 'positive'}`}, track);
      bar.style.width = `${Math.max(1, Math.abs(o.npv_eur || 0) / scale * 48)}%`;
      bar.style.left = o.npv_eur < 0 ? `${50 - Math.abs(o.npv_eur || 0) / scale * 48}%` : '50%';
      bar.setAttribute('aria-label', `${optionLabels[k] || k}: ${eur(o.npv_eur)}`);
    });
    // a battery with nothing to store has no result: said here (10 Dec 2026, was in the option rows)
    if (R.not_useful && R.not_useful.C && !R.options.C) {
      const chartRow = el('div', {class: 'investment-chart-row'}, chart);
      el('span', {text: optionLabels.C}, chartRow);
      el('span', {text: 'Not useful: no surplus to store'}, chartRow);
    }
    if (R.shareNotRun) {      // the switches left a community step 08 has no money for: not the same as "no guests"
      const chartRow = el('div', {class: 'investment-chart-row'}, chart);
      el('span', {text: optionLabels.B}, chartRow);
      el('span', {text: 'Not worked out for these partners'}, chartRow);
    }
    moneySoFar(R, R.recommended);
    renderLayoutCompare();
    $('i-why').textContent = R.recommendation;
    $('i-capex').textContent = `Panels cost ${eur(R.costs.panel_capex_eur_per_kwp.value)} per kWp (${R.costs.panel_capex_eur_per_kwp.status === 'ASSUMPTION' ? 'assumption' : 'sourced'}); ${R.roi_note}`;
    const T = text(), unused = 'a neighbour\'s unused share goes to the grid on its own bill. ';
    const split = R.sharing_allocation_method === 'verified_fixed_coefficients'
      ? `Legal route: neighbours get fixed shares every hour (${R.sharing_shares_source}); ${unused}`
      : R.sharing_allocation_method === 'assumed_fixed_coefficients'
        ? `Legal route: neighbours get fixed shares every hour, ${T.shares_label || 'shares set by the host-first rule'} (not yet a signed agreement); ${unused}`
        : R.sharing_allocation_method === 'hourly_coefficients'
          ? `Legal route: ${R.sharing_allocation_label || 'hourly coefficients set in advance'}; ${unused}`
          : 'Own cables: the split between host and neighbours can change every hour. ';
    const fee = R.connection === 'legal' ? "An owner may charge members a fee; the tool doesn't assume one. " : '';
    $('i-small').textContent = `${split}${fee}${R.warnings.join(' ')} ${fill(T.invest_note, {...textVars(), scenario: SCEN[state.scenario] || ''})}`.trim();
    renderInvestmentMap();
  }

  // ---------- when the panels pay back: "if you install today" (10 Dec 2026); CEP9: money made so far (8 Dec 2026) ----------
  // Cumulative net cash by year for the option shown as recommended, on the tab's route, scenario, layout and partners:
  // year 0 = minus the upfront cost, then each year's cash in minus cash out (step 08 roi.py's yearly flows, the same
  // run as the option values; not discounted). Every building starts today (INSTALL_YEAR) and runs the 25 years, except
  // CEP9's real plant: its history from CEP9_START, 2021, when its panels went in (ASSUMPTION; CEP9's tender is 2021),
  // with a line at CEP9_TODAY. The flows use the pipeline's one price year for every year. A partner subset has year-1
  // money only: its line is straight (the same net gain each year).
  const INSTALL_YEAR = 2026;
  const CEP9_START = 2021, CEP9_TODAY = 2026;    // the real plant only
  function moneySoFar(R, opt) {
    const box = $('money-so-far');
    const o = R && R.options && R.options[opt];
    box.hidden = !(o && o.capex_eur != null && current);
    if (box.hidden) return;
    const y1 = o.year1 || {}, years = R.costs && R.costs.analysis_years ? R.costs.analysis_years.value : 25;
    const flows = Array.isArray(o.cash_in) && Array.isArray(o.cash_out) && o.cash_in.length ? o.cash_in.map((x, i) => x - o.cash_out[i]) : null;
    const net1 = (y1.own_use_eur || 0) + (y1.guest_sales_eur || 0) + (y1.grid_income_eur || 0) - (y1.upkeep_eur || 0);
    const straight = !flows;
    const net = flows || (y1.own_use_eur != null ? Array.from({length: years}, () => net1) : null);
    const actual = current.b.id === 'cep9', S = star(), start = actual ? CEP9_START : INSTALL_YEAR;
    $('money-so-far-tag').textContent = actual ? 'ACTUAL CASE STUDY' : 'MODELLED';
    $('money-so-far-title').textContent = actual ? 'Money the owner has made so far' : 'If you install today: when you break even';
    const chart = $('money-so-far-chart');
    chart.replaceChildren();
    if (!net) { $('money-so-far-lede').textContent = 'Not run yet: no yearly money results for this option.'; $('money-so-far-note').textContent = ''; box.dataset.state = 'not-run'; return; }
    const cum = [-o.capex_eur];
    net.forEach((v, i) => cum.push(cum[i] + v));
    const n = cum.length - 1, today = CEP9_TODAY - start, even = cum.findIndex(v => v >= 0);
    box.dataset.state = straight ? 'straight' : 'yearly';
    box.dataset.breakEven = String(even);
    // 14 Dec 2026 (phone): narrower than 500 px, the viewBox is the width shown, so the 10-11 px text stays true pixels;
    // drawn again when the width crosses 500 px (or when it first shows, if drawn while the tab was hidden)
    const shownW = chart.getBoundingClientRect().width;
    const W = shownW && shownW < 500 && matchMedia("(max-width: 500px)").matches ? Math.floor(shownW) : 560, H = 210, L = 58, Rm = 14, T = 16, B = 30, pw = W - L - Rm, ph = H - T - B;
    chart._msNarrow = W < 500;
    if (!chart._msWatch && window.ResizeObserver) {
      let t;
      chart._msWatch = new ResizeObserver(() => { clearTimeout(t); t = setTimeout(() => {
        const w = chart.getBoundingClientRect().width;
        if (w && (w < 500 && matchMedia("(max-width: 500px)").matches) !== chart._msNarrow && chart._msRedraw) chart._msRedraw();
      }, 200); });
      chart._msWatch.observe(chart);
    }
    chart._msRedraw = () => moneySoFar(R, opt);
    const lo = Math.min(0, ...cum), hi = Math.max(0, ...cum), step = niceStep(hi - lo || 1);
    const y0 = Math.floor(lo / step) * step, y1v = Math.ceil(hi / step) * step;
    const X = t => L + t / n * pw, Y = v => T + ph - (v - y0) / (y1v - y0 || 1) * ph;
    const svg = svgNode('svg', {viewBox: `0 0 ${W} ${H}`, role: 'img', id: 'money-so-far-svg',
      'aria-label': `Cumulative net cash from ${start} to ${start + n}: ${even >= 0 ? `breaks even in year ${even}` : `does not break even in ${n} years`}${actual ? `; ${eur(cum[Math.min(today, n)])} by ${CEP9_TODAY}` : ''}.`}, chart);
    if (actual) svgNode('rect', {x: L, y: T, width: X(Math.min(today, n)) - L, height: ph, class: 'ms-past'}, svg);
    for (let v = y0; v <= y1v + 1e-6; v += step) {
      svgNode('line', {x1: L, x2: W - Rm, y1: Y(v), y2: Y(v), class: 'profile-gridline'}, svg);
      svgNode('text', {x: L - 6, y: Y(v) + 3, 'text-anchor': 'end', class: 'ms-axis'}, svg).textContent = kEur(v).replace('+', '');
    }
    for (let t = 0; t <= n; t += 5) svgNode('text', {x: X(t), y: H - 10, 'text-anchor': 'middle', class: 'ms-axis'}, svg).textContent = String(start + t);
    svgNode('line', {x1: L, x2: W - Rm, y1: Y(0), y2: Y(0), class: 'ms-zero'}, svg);
    svgNode('polyline', {points: cum.map((v, t) => `${X(t).toFixed(1)},${Y(v).toFixed(1)}`).join(' '), class: 'ms-line'}, svg);
    cum.forEach((v, t) => svgNode('circle', {cx: X(t), cy: Y(v), r: 6, fill: 'transparent'}, svg)
      .append(Object.assign(svgNode('title', {}), {textContent: `${start + t} (year ${t}): ${eur(v)}${S}`})));
    if (actual && today <= n) {
      svgNode('line', {x1: X(today), x2: X(today), y1: T, y2: T + ph, class: 'ms-today', 'data-year': CEP9_TODAY}, svg);
      svgNode('text', {x: X(today) + 4, y: T + 10, class: 'ms-axis'}, svg).textContent = `Today (${CEP9_TODAY})`;
    }
    if (even >= 0) {
      svgNode('circle', {cx: X(even), cy: Y(cum[even]), r: 6.5, class: 'ms-even'}, svg);
      // 14 Dec 2026 (Daria): the break-even label is the chart's key fact, so larger (owner.css .ms-label, 16 px with a
      // white halo over the line); under the point, or above it when the point is near the bottom of the chart
      const right = X(even) < W - 250, below = Y(cum[even]) + 26 < T + ph;
      svgNode('text', {x: X(even) + (right ? 10 : -10), y: Y(cum[even]) + (below ? 26 : -14), 'text-anchor': right ? 'start' : 'end', class: 'ms-label', id: 'money-so-far-even'}, svg)
        .textContent = `Breaks even in year ${even} (${start + even})`;
    }
    const opt2 = NAMES[opt] ? NAMES[opt][0].toLowerCase() : opt;
    const nowV = cum[Math.min(today, n)];
    const evenText = even >= 0 ? `Breaks even in year ${even} (${start + even}).` : `Does not break even within ${n} years.`;
    $('money-so-far-lede').textContent = `${actual ? 'The real plant' : 'This roof'}, ${opt2}: ${eur(o.capex_eur)}${S} on day one, then each year's net gain. ` +
      (actual ? `By ${CEP9_TODAY}: ${eur(nowV)}${S}${nowV < 0 ? ' (not paid back yet)' : ''}. ` : '') + evenText;
    const flowText = straight ? 'Straight line: this choice of partners has year-1 money only, so each year adds the same net gain.'
      : 'Yearly cash in and out: panels slowly lose output; the dip in year 13 is the inverter.';
    $('money-so-far-note').textContent = actual
      ? `Actual case study: the real plant (${fmt(current.owner && current.owner.real ? current.owner.real.panels : null)} panels, from ${CEP9_START}); its money is modelled from the published figures, not its bills. ` +
        `Cash, not discounted (the option values above are discounted). ${flowText} Uses the tool's current price set for every year since ${CEP9_START}, not actual past prices. ` +
        'Follows the route, demand scenario, layout and partners picked above.'
      : `Modelled: this roof's production and money with the tool's current price set, starting today. Cash, not discounted (the option values above are discounted at ${pct(R.costs && R.costs.discount_rate ? R.costs.discount_rate.value : 0.05)} a year). ` +
        `${flowText} Follows the route, demand scenario, layout and partners picked above.`;
  }
  function renderInvestmentMap() {
    const box = $('map-investment-rows');
    if (!box) return;
    box.replaceChildren();
    const V = view(), full = !!(current && current.b.full && V && V.roi && V.roi_allocation_verified === true) && layoutFits() && layoutRun();
    $('map-investment').hidden = document.querySelector('[data-view][aria-selected="true"]')?.dataset.view !== 'investment' || !full;
    if (!full) return;
    const R = V.roi[state.conn] || V.roi[Object.keys(V.roi)[0]];
    const labels = {A:'Grid', B:'Neighbours', C:'Battery', 'B+C':'Share + battery', REF:'CEP9 terms'};
    const entries = Object.entries(R.options || {});
    const scale = Math.max(1, ...entries.map(([, x]) => Math.abs(x.npv_eur || 0)));
    for (const [key, option] of entries) {
      const row = el('div', {class:`map-investment-row ${option.npv_eur < 0 ? 'negative' : 'positive'}${key === R.recommended ? ' recommended' : ''}`}, box);
      el('span', {text:labels[key] || key}, row);
      const track = el('span', {class:'map-investment-track', 'aria-hidden':'true'}, row);
      const bar = el('i', {}, track);
      bar.style.width = `${Math.max(3, Math.abs(option.npv_eur || 0) / scale * 100)}%`;
      el('b', {text:eur(option.npv_eur)}, row);
    }
  }

  // one row per layout: what it makes, how much the building uses itself, and A / B / C money on the chosen route
  // and scenario. Nothing here is marked recommended: the owner picks the layout (3 Dec 2026).
  // the numbers behind both the layout chart and the table: one entry per layout in layout_order, with the route's
  // money (the Sharing tab's partner subset swapped in) or fits: false. Same lookup the table always used.
  const LC_PANEL = OL.PANEL, LC_FILL = OL.OPTION;
  const LC_OPTIONS = [['A', 'A · Sell'], ['B', 'B · Share'], ['C', 'C · Battery']];
  const lcMissing = (roi, k) => k === 'C' && roi.not_useful && roi.not_useful.C ? 'not useful: no surplus to store' : k === 'B' ? (roi.shareNotRun ? 'not worked out for these partners' : 'no guests') : '—';
  function layoutMoney() {
    const o = current.owner;
    // East-West layouts only (follow-up, 8 Dec 2026); the South ones with South shown (south_money, 13 Dec 2026)
    const order = southSharing() ? (siteData.layout_order_south || Object.keys(siteData.layouts).filter(k => k.endsWith('_south')))
      : siteData.layout_order;
    return (order || Object.keys(siteData.layouts)).map(key => {
      const L = siteData.layouts[key], R = o.layouts[key];
      const fill = LC_FILL[String(key).split('_')[1]];
      const label = R && LC_PANEL[R.panel_wp] && fill ? `${LC_PANEL[R.panel_wp]} · ${fill}` : (R ? R.name : key);
      const row = {key, L, R, label, shown: key === moneyKey(), fits: !!(L && L.fits && R && R.panels && (L.main || L.scenarios) && !L.not_run)};
      row.edge = L && L.fits === false || (R && !R.panels) ? 'does not fit on this roof' : 'Not run yet';
      if (!row.fits) return row;
      row.blk = (L.main ? siteData.scenarios : L.scenarios)[state.scenario];
      let roi = row.blk.roi[state.conn] || row.blk.roi[Object.keys(row.blk.roi)[0]];
      const PC = clickablePartners() ? partnerChoice(row.blk) : null;     // the partners left on the Sharing tab, this layout's own top 5
      if (PC && !PC.published && roi.subsets && roi.subsets[PC.key]) roi = subsetMoney(roi, roi.subsets[PC.key], PC);
      row.roi = roi;
      return row;
    });
  }

  function renderLayoutCompare() {
    const box = $('layout-compare');
    const o = current.owner;
    box.hidden = !(siteData && siteData.layouts && o && o.layouts);
    if (box.hidden) { shrinkLayouts(false); return; }
    $('lc-note').textContent = `${OL.scenario(state.scenario)} · ${CONN[state.conn] || state.conn}`;
    const body = $('lc-body');
    body.replaceChildren();
    const S = star();
    const rows = layoutMoney();
    for (const {key, R, shown, fits, blk, roi, edge} of rows) {
      const tr = el('tr', {class: shown ? 'shown' : ''}, body);
      const name = el('td', {text: R ? R.name : key}, tr);
      if (R) el('small', {text: `${R.panel_wp} W panels`}, name);
      if (!fits) { el('td', {class: 'nofit', colspan: '5', text: edge}, tr); continue; }
      const out = el('td', {text: `${fmt(R.panels)}${S} panels`}, tr);
      el('small', {text: `${fmt(R.kwp, 1)}${S} kWp · ${fmt(R.yearly_kwh)}${S} kWh a year`}, out);
      const use = el('td', {text: `${pct(blk.facts.host_self_share.v)}${S} on site`}, tr);
      el('small', {text: `${fmt(blk.facts.surplus_kwh.v)}${S} kWh surplus`}, use);
      for (const k of ['A', 'B', 'C']) {
        const x = roi.options[k];
        if (!x) {
          el('td', {class: 'nofit wrap', text: lcMissing(roi, k)}, tr);
          continue;
        }
        const td = el('td', {class: x.npv_eur < 0 ? 'neg' : '', text: eur(x.npv_eur) + S}, tr);
        const y = paybackYears(x);
        el('small', {text: y != null ? `pays back in ${fmt(y, 1)} y` : "doesn't pay back"}, td);
      }
    }
    lcRows = rows;
    lcDrawnWidth = -1;
    showLayoutView();
  }

  // ---------- layout chart (7 Dec 2026): gain / loss bars grouped by layout, one shared x-scale ----------
  const LC_GREEN = '#2e7d4f', LC_RED = '#c0392b', LC_INK = '#173b35', LC_MUTED = '#7b8580', LC_BAND = '#efefeb';
  let lcRows = null, lcDrawnWidth = -1, lcTable = false, lcObserver = null, lcCanvas = null;
  function showLayoutView() {
    $('lc-chart').hidden = lcTable;
    $('lc-table').hidden = !lcTable;
    $('lc-toggle').textContent = lcTable ? 'Show as chart' : 'Show as table';
    $('lc-toggle').setAttribute('aria-pressed', String(lcTable));
    if (!lcObserver && window.ResizeObserver) {
      lcObserver = new ResizeObserver(() => { if (lcRows && $('lc-chart').clientWidth !== lcDrawnWidth) drawLayoutChart(); });
      lcObserver.observe($('lc-chart'));
      // text widths come from a canvas: measure again once the web font has loaded
      if (document.fonts && document.fonts.ready) document.fonts.ready.then(() => { lcDrawnWidth = -1; if (lcRows) drawLayoutChart(); });
    }
    drawLayoutChart();
  }
  // 15 Dec 2026: the same element (chart, table, button, note) moves into a pop-out over the map and back, so there is
  // one set of ids and renderLayoutCompare() draws it wherever it is. A placeholder keeps its place in the tab.
  function redrawLayouts() { renderMapPartners(); lcDrawnWidth = -1; drawLayoutChart(); }
  function markExpanded() {
    $('lc-pop').hidden = !lcExpanded;
    $('lc-expand').setAttribute('aria-expanded', String(lcExpanded));
    $('lc-expand').textContent = lcExpanded ? 'Shrink ⤡' : 'Expand ⤢';
  }
  function expandLayouts() {
    if (lcExpanded) return;
    const box = $('layout-compare');
    const hold = el('p', {id: 'lc-placeholder', class: 'lc-placeholder', text: 'Shown larger on the map · '});
    el('button', {type: 'button', class: 'link-button', text: 'Close'}, hold).addEventListener('click', () => shrinkLayouts());
    box.before(hold);
    lcExpanded = true;
    markExpanded();
    $('lc-pop-chart').append(box);
    redrawLayouts();
    $('lc-pop').scrollTop = 0;
    $('lc-pop-close').focus({preventScroll: true});
  }
  // focus: false when a tab or building change closes it, so the focus stays where the user just went
  function shrinkLayouts(focus = true) {
    if (!lcExpanded) return;
    lcExpanded = false;
    $('lc-placeholder').replaceWith($('layout-compare'));
    markExpanded();
    redrawLayouts();
    if (focus) $('lc-expand').focus();
  }
  $('lc-expand').addEventListener('click', () => (lcExpanded ? shrinkLayouts() : expandLayouts()));
  $('lc-pop-close').addEventListener('click', () => shrinkLayouts());
  document.addEventListener('keydown', e => { if (e.key === 'Escape') shrinkLayouts(); });
  function textWidth(s, size, bold) {
    lcCanvas = lcCanvas || document.createElement('canvas');
    const c = lcCanvas.getContext('2d');
    c.font = `${bold ? 700 : 400} ${size}px 'DM Sans', system-ui, sans-serif`;
    return c.measureText(s).width;
  }
  const kEur = v => { const k = Math.round(v / 1000); return k === 0 ? '€0k' : `${k < 0 ? '−' : '+'}€${fmt(Math.abs(k))}k`; };
  function niceStep(span) {
    const raw = span / 4, mag = Math.pow(10, Math.floor(Math.log10(raw)));
    return [1, 2, 2.5, 5, 10].map(m => m * mag).find(s => s >= raw) || 10 * mag;
  }
  // 7 Dec 2026 (v2): grouped by layout, 3 bars each (sell, share, battery); short muted labels outside the bar ends
  const LC_WORD = {A: 'sell', B: 'share', C: 'battery'};
  const LC_GAP = '  ';
  const lcEdgeWord = (roi, k) => k === 'C' && roi.not_useful && roi.not_useful.C ? 'not useful' : k === 'B' ? (roi.shareNotRun ? 'not worked out' : 'no guests') : '—';
  function drawLayoutChart() {
    const host = $('lc-chart');
    if (!host || !lcRows || host.hidden) return;
    const W = host.clientWidth;
    lcDrawnWidth = W;
    host.replaceChildren();
    if (!W) return;                          // the tab is hidden: the resize observer draws it when it shows
    const S = star(), narrow = W < 520;
    el('p', {class: 'lc-chart-title', text: 'Total return over 25 years'}, host);

    // every bar's label: the option word and the short amount (or the edge-case words), outside the bar end
    const label = (r, o) => {
      const x = r.roi.options[o];
      return x ? `${LC_WORD[o]}${LC_GAP}${kEur(x.npv_eur)}${S}` : `${LC_WORD[o]}${LC_GAP}${lcEdgeWord(r.roi, o)}`;
    };
    const vals = [];
    for (const r of lcRows) if (r.fits) for (const [k] of LC_OPTIONS) if (r.roi.options[k]) vals.push(r.roi.options[k].npv_eur);
    const lo = Math.min(0, ...vals), hi = Math.max(0, ...vals);
    const FS = narrow ? 10 : 11, pad = 6;
    // this chart only: "Commercial 540 W", without "Standard" (10 Dec 2026)
    const panelOf = r => ((r.R && LC_PANEL[r.R.panel_wp]) || (r.R ? r.R.name : r.key)).replace(/ Standard$/, '');
    const wattOf = r => r.R && r.R.panel_wp ? ` ${r.R.panel_wp} W` : '';
    const fillOf = r => LC_FILL[String(r.key).split('_')[1]] || '';
    let labelW = 0;
    if (!narrow) for (const r of lcRows) labelW = Math.max(labelW, textWidth(panelOf(r), FS + 1, true) + textWidth(wattOf(r), FS + 1), textWidth(fillOf(r), FS + 1, true));
    labelW = narrow ? 0 : Math.min(Math.ceil(labelW) + 4, Math.round(W * 0.42));
    const xa = labelW + (narrow ? 8 : 14), xb = W - 4;
    // one shared scale, widened until every label fits: those at or right of zero after their end, the rest before it
    const items = [];
    for (const r of lcRows) if (r.fits) for (const [o] of LC_OPTIONS) {
      const x = r.roi.options[o];
      items.push({v: x ? x.npv_eur : 0, w: textWidth(label(r, o), FS)});
    }
    // the zero line stands as near the middle of the card as the labels allow (10 Dec 2026): of the places between 42%
    // and 58% of the width, the one with the largest scale that keeps every bar and label inside; the middle on a tie
    const fit = at => {
      let s = Infinity;
      for (const it of items) {
        const room = (it.v < 0 ? at - xa : xb - at) - it.w - pad;
        if (it.v !== 0) s = Math.min(s, Math.max(room, 4) / Math.abs(it.v));
      }
      return s;
    };
    let z = W / 2, k = fit(z);
    for (let d = 1; d <= W * 0.08; d++) for (const at of [W / 2 + d, W / 2 - d]) if (fit(at) > k * 1.001) { z = at; k = fit(at); }
    if (!Number.isFinite(k)) k = (xb - z) / Math.max(hi - lo, 1);
    const X = v => z + v * k;

    const rowH = 20, barH = 13, headH = narrow ? 32 : 0, groupPad = 6, gap = 6;
    const groupH = headH + LC_OPTIONS.length * rowH + 2 * groupPad;
    const groupsH = lcRows.length * groupH + (lcRows.length - 1) * gap;
    const H = groupsH + 26 + 30;
    const svg = svgNode('svg', {width: W, height: H, viewBox: `0 0 ${W} ${H}`, role: 'img', class: 'lc-svg', 'data-min': lo, 'data-max': hi,
      'aria-label': 'Total return over 25 years (net present value) for each layout: sell, share and battery bars. Green bars gain, red bars lose. Show as table gives the exact numbers.'}, host);
    const tip = el('div', {class: 'lc-tip', role: 'tooltip', id: 'lc-tip'}, host);
    tip.hidden = true;
    const text = (x, y, s, attrs = {}, parent = svg) => { const t = svgNode('text', {x, y, 'font-size': FS, fill: LC_MUTED, ...attrs}, parent); t.textContent = s; return t; };

    lcRows.forEach((r, gi) => {
      const top = gi * (groupH + gap);
      const grp = svgNode('g', {class: 'lc-group', 'data-layout': r.key}, svg);
      if (r.shown) svgNode('rect', {x: 0, y: top, width: W, height: groupH, fill: LC_BAND, class: 'lc-shown'}, grp);
      // the layout's name: right-aligned beside its bars, or above them on a narrow screen; the wattage muted
      const weight = r.shown ? 700 : 600;
      const name = (x, y, anchor) => {
        const t = svgNode('text', {x, y, 'font-size': FS + 1, fill: LC_INK, 'text-anchor': anchor, class: 'lc-glabel'}, grp);
        const a = svgNode('tspan', {'font-weight': weight}, t); a.textContent = panelOf(r);
        const b = svgNode('tspan', {fill: LC_MUTED, 'font-weight': 400}, t); b.textContent = wattOf(r);
        const t2 = svgNode('text', {x, y: y + FS + 4, 'font-size': FS + 1, fill: LC_INK, 'text-anchor': anchor, 'font-weight': weight, class: 'lc-glabel'}, grp);
        t2.textContent = fillOf(r);
      };
      const barsTop = top + groupPad + headH;
      if (narrow) name(6, top + groupPad + FS + 1, 'start');
      else name(labelW, barsTop + (LC_OPTIONS.length * rowH) / 2 - 2, 'end');
      if (!r.fits) {
        text(narrow ? 6 : xa, barsTop + rowH * 1.5 + 4, r.edge === 'Not run yet' ? '🔒 Not run yet' : r.edge, {class: 'lc-edge', 'data-edge': r.edge}, grp);
        return;
      }
      LC_OPTIONS.forEach(([o, title], ri) => {
        const y0 = barsTop + ri * rowH, by = y0 + (rowH - barH) / 2, mid = y0 + rowH / 2 + 4;
        const g = svgNode('g', {class: 'lc-row', 'data-layout': r.key, 'data-option': o}, grp);
        const x = r.roi.options[o];
        if (!x) {
          const note = label(r, o);
          text(z + pad, mid, note, {class: 'lc-edge', 'data-edge': lcMissing(r.roi, o)}, g);
          return;
        }
        const v = x.npv_eur, x1 = X(v), w = Math.abs(x1 - z);
        if (v !== 0) svgNode('rect', {x: Math.min(z, x1), y: by, width: Math.max(w, 0.5), height: barH, fill: v < 0 ? LC_RED : LC_GREEN, class: 'lc-bar', 'data-npv': v}, g);
        if (v < 0) text(x1 - pad, mid, label(r, o), {'text-anchor': 'end', class: 'lc-value'}, g);
        else text(x1 + pad, mid, label(r, o), {class: 'lc-value'}, g);
        // hover or keyboard focus on the row shows the exact numbers (payback only here)
        const y = paybackYears(x);
        const tipText = `${title} · ${r.label}: NPV ${eur(v)}${S} over 25 years · ${y != null ? `pays back in ${fmt(y, 1)} years` : 'no payback within 25 years'} · ${fmt(r.R.panels)}${S} panels · ${fmt(r.R.kwp, 1)}${S} kWp · ${fmt(r.R.yearly_kwh)}${S} kWh a year`;
        const hit = svgNode('rect', {x: 0, y: y0, width: W, height: rowH, fill: 'transparent', tabindex: 0, class: 'lc-hit', 'aria-label': tipText}, g);
        const show = () => {
          tip.textContent = tipText;
          tip.hidden = false;
          const tw = Math.min(260, W - 8);
          tip.style.width = `${tw}px`;
          tip.style.left = `${Math.max(4, Math.min(W - tw - 4, (v < 0 ? x1 : z) - 20))}px`;
          tip.style.top = `${host.querySelector('.lc-svg').offsetTop + y0 + rowH + 2}px`;
        };
        const hide = () => { tip.hidden = true; };
        hit.addEventListener('mouseenter', show); hit.addEventListener('focus', show);
        hit.addEventListener('mouseleave', hide); hit.addEventListener('blur', hide);
      });
    });

    // the zero line through all groups; the two sides named just above the €k axis (two rows if they do not fit)
    if (!narrow) svgNode('line', {x1: z, x2: z, y1: 0, y2: groupsH + 4, stroke: LC_INK, 'stroke-width': 1}, svg);
    else lcRows.forEach((r, gi) => {        // narrow: only beside the bars, not through the names above them
      const t0 = gi * (groupH + gap) + groupPad + headH - 2;
      svgNode('line', {x1: z, x2: z, y1: t0, y2: gi === lcRows.length - 1 ? groupsH + 4 : t0 + LC_OPTIONS.length * rowH + 4, stroke: LC_INK, 'stroke-width': 1}, svg);
    });
    const spaced = s => textWidth(s, 9.5, true) + s.length * 0.38 + 2;      // with the .04em letter-spacing
    const negW = spaced('◀ NEGATIVE RETURN'), posW = spaced('POSITIVE RETURN ▶');
    const oneRow = z - pad - negW >= 0 && z + pad + posW <= W;
    const sideY = groupsH + 16;
    const side = (s, x, y, anchor, colour) => text(x, y, s, {'text-anchor': anchor, 'font-size': 9.5, 'font-weight': 700, fill: colour, 'letter-spacing': '.04em', class: 'lc-side'});
    if (oneRow) {
      side('◀ NEGATIVE RETURN', z - pad, sideY, 'end', LC_RED);
      side('POSITIVE RETURN ▶', z + pad, sideY, 'start', LC_GREEN);
    } else {
      side('◀ NEGATIVE RETURN', Math.max(negW + 2, Math.min(W - 2, z - pad)), sideY - 11, 'end', LC_RED);
      side('POSITIVE RETURN ▶', Math.min(W - posW - 2, Math.max(2, z + pad)), sideY, 'start', LC_GREEN);
    }
    const axisY = sideY + 8;
    svgNode('line', {x1: X(lo), x2: X(hi), y1: axisY, y2: axisY, stroke: '#b9c2bc', 'stroke-width': 1}, svg);
    if (hi > lo) {
      const step = niceStep(hi - lo);
      for (let t = Math.ceil(lo / step) * step; t <= hi + 1e-6; t += step) {
        svgNode('line', {x1: X(t), x2: X(t), y1: axisY, y2: axisY + 4, stroke: '#b9c2bc'}, svg);
        text(X(t), axisY + 15, Math.abs(t) < 1e-6 ? '0' : kEur(t), {'text-anchor': 'middle', 'font-size': 9.5, class: 'lc-tick'});
      }
    }
  }

  // ---------- map ----------
  function flyTo(b) {
    if (!sceneView) return;
    if (!Number.isFinite(b.lat) || !Number.isFinite(b.lon)) {
      goHome();
      return;
    }
    const tabNow = document.querySelector('[data-view][aria-selected="true"]')?.dataset.view;
    if (tabNow === 'sharing') return radarCamera(b);
    // 12 Dec 2026: Energy to spare hides the 3D map; a camera move on a hidden view left a broken camera (zoom 9 at
    // 300 m, then zoom 25 at 8 m on the next tab), so it waits for the next tab, which moves the camera itself
    if (tabNow === 'spare') return;
    if (!b.map) {
      sceneView.goTo({center:[b.lon, b.lat], zoom:17, tilt:58, heading:342}, {duration:reducedMotion ? 0 : 1500}).catch(() => {});
      return;
    }
    if (state.roofPhoto) {
      sceneView.goTo({center:[b.lon,b.lat],zoom:20.1,tilt:0,heading:0}, {duration:reducedMotion ? 0 : 1000}).catch(() => {});
      return;
    }
    const az = current && current.owner ? current.owner.azimuth_deg : 180;
    const activeTab = document.querySelector('[data-view][aria-selected="true"]')?.dataset.view;
    const detailView = activeTab === 'sharing' || activeTab === 'investment';
    if (activeTab === 'investment') return investmentCamera(b);
    if (detailView && neighbourGeoJSON && neighbourGeoJSON.features.length) {
      sceneView.goTo({center:[b.lon,b.lat], zoom:16.2, tilt:54, heading:350}, {duration:reducedMotion ? 0 : 1400}).catch(() => {});
      return;
    }
    sceneView.goTo({center:[b.lon, b.lat], zoom:19.2, tilt:64, heading:((az + 180) % 360 + 360) % 360},
      {duration:reducedMotion ? 0 : 1600}).catch(() => {});
  }
  function syncMapView(name) {
    const was = mapTab;
    cameraToken++;
    if (!sceneView || !current) return;
    mapTab = name;
    applyCitySource();
    $('map-source-control').hidden = name === 'sharing' || name === 'investment' || state.roofPhoto;
    if (name === 'sharing') {
      // the radar: top-down on the host
      startRadar(flyTo(current.b));
      drawSharingMap();
      return;
    }
    stopRadar();
    if (name === 'investment') {
      // 14 Dec 2026: one camera move: drawSharingMap frames a new building's partners itself, otherwise flyTo does
      if (!drawSharingMap()) flyTo(current.b);
    } else {
      clearSharingMap();
      paintSelectedRoof();   // 14 Dec 2026: back to the light green building
      // 14 Dec 2026: leaving Sharing flies to this tab's own view, like every other tab change (it used to put back the
      // camera from before Sharing, which was the Investment view when Sharing was entered from Investment)
      flyTo(current.b);
    }
  }
  // 12 Dec 2026: the Investment camera, close on the host and its partners like the Sharing radar but tilted: fitted to
  // the extent of the host outline, the partner outlines and the 150 m ring, with a small margin (the fixed zoom 16.2
  // put the camera 1.4 km up and showed the whole district). It waits until the map is shown and has its size.
  const INVEST_RING_M = 150, INVEST_TILT = 55, INVEST_HEADING = 350, INVEST_MARGIN = 1.2;
  function whenMapShown() {
    if (!reactiveUtils) return Promise.resolve();
    return reactiveUtils.whenOnce(() => sceneView.ready && !sceneView.suspended && sceneView.width > 0 && sceneView.height > 0)
      .then(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))));
  }
  // 13 Dec 2026: the extent that frames a building and its partners on a tilted map (Investment, and Sharing after the
  // scan): the union of parts' extents (geometries in lon/lat), at least minBoxM x minBoxM around the host, x margin.
  // Panels lie over the map: those over its top (the far side at heading 350) and bottom make the box reach further
  // north and south by the share of the map they cover, so the host and its partners sit between them. Call it once the
  // map is shown (the panels are measured).
  function partnerFrameExtent(b, parts, {topEls = [], bottomEls = [], minBoxM = 0, margin = 1.2} = {}) {
    if (minBoxM > 0) {
      const half = minBoxM / 2, dLat = half / 110574, dLon = half / (111320 * Math.cos(b.lat * Math.PI / 180));
      parts = [...parts, new Polygon({rings:[[[b.lon - dLon, b.lat - dLat], [b.lon + dLon, b.lat - dLat], [b.lon + dLon, b.lat + dLat],
        [b.lon - dLon, b.lat + dLat], [b.lon - dLon, b.lat - dLat]]], spatialReference:{wkid:4326}})];
    }
    let ext = null;
    for (const g of parts.filter(Boolean)) ext = ext ? ext.union(g.extent) : g.extent.clone();
    if (!ext) return null;
    const target = ext.expand(margin);
    const map = $('map'), mapBox = map && map.getBoundingClientRect(), h = mapBox ? Math.max(1, mapBox.height) : 1;
    if (!mapBox) return target;
    // 14 Dec 2026: only a panel inside the map stage that lies over the map counts; on phones the cards sit under the
    // map (#map-under-slot) and pushed the frame ~600 m north
    const shown = e => {
      if (!e || e.hidden || !e.offsetParent || !e.closest('.map-stage')) return null;
      const r = e.getBoundingClientRect();
      return r.top < mapBox.bottom && r.bottom > mapBox.top ? r : null;
    };
    const first = els => els.map(e => shown(typeof e === 'string' ? $(e) : e)).find(Boolean);
    const card = first(topEls), dock = first(bottomEls);
    const top = card ? Math.max(0, Math.min(0.45, (card.bottom - mapBox.top) / h)) : 0;
    const bottom = dock ? Math.max(0, Math.min(0.4, (mapBox.bottom - dock.top) / h)) : 0;
    const dy = target.ymax - target.ymin;
    target.ymax += dy * top * 0.7;
    target.ymin -= dy * bottom * 0.5;
    return target;
  }
  function investmentCamera(b, ms = 1400) {
    if (!sceneView || !Number.isFinite(b.lon) || !Number.isFinite(b.lat)) return Promise.resolve();
    const host = new Point({longitude:b.lon, latitude:b.lat, spatialReference:{wkid:4326}});
    const ring = geometryEngine ? geometryEngine.geodesicBuffer(host, INVEST_RING_M, 'meters') : null;
    // only this building's outlines: right after a change of building they may still be the previous one's
    const parts = [ring, ...(investTargetsFor === b.id && investTargets || [])].filter(Boolean);
    const token = cameraToken;
    return whenMapShown().then(() => {
      if (token !== cameraToken) return;
      // 13 Dec 2026: the options card covers the top of the map and the partner list and legend its bottom (A160's
      // partners 1 and 2 were under the card)
      const target = partnerFrameExtent(b, parts, {topEls: ['map-investment'], bottomEls: ['map-partners', 'map-legend'], margin: INVEST_MARGIN}) || host;
      if (mapTab !== 'investment' && document.querySelector('[data-view][aria-selected="true"]')?.dataset.view !== 'investment') return;
      return sceneView.goTo({target, tilt:INVEST_TILT, heading:INVEST_HEADING}, {duration:reducedMotion ? 0 : ms});
    }).catch(() => {});
  }
  // 13 Dec 2026: after the radar scan the Sharing map moves in, tilted like Investment, on the host and its partners in
  // play (removed ones included, so a click never moves the camera; CEP9: its drawn members; no partners: the host),
  // at least a 220 m box, x 1.3, between the radar panel at the top and the partner list and legend at the bottom
  const SHARING_CLOSE_BOX_M = 220, SHARING_CLOSE_TILT = 50, SHARING_CLOSE_HEADING = 350;
  function sharingCloseCamera(b, ms = 1600) {
    if (!sceneView || !Number.isFinite(b.lon) || !Number.isFinite(b.lat)) return Promise.resolve();
    const feats = (neighbourGeoJSON?.features || []).filter(f => sharingFeaturePoint(f) && f.properties?.role !== 'host');
    let RV = null; try { RV = siteData && siteData.scenarios && layoutRun() ? routeView() : null; } catch (e) { RV = null; }
    const chosen = investPartnerFeatures(RV, feats, true);
    const hostFeature = (neighbourGeoJSON?.features || []).find(f => f.properties?.role === 'host');
    const parts = [hostFeature && sharingFeaturePolygon(hostFeature), ...chosen.map(sharingFeaturePolygon),
      chosen.length && MultipointClass ? new MultipointClass({points: chosen.map(sharingFeaturePoint), spatialReference: {wkid: 4326}}) : null];
    const token = cameraToken;
    return whenMapShown().then(() => {
      if (token !== cameraToken) return;
      const target = partnerFrameExtent(b, parts, {topEls: [document.querySelector('#radar-overlay .radar-panel')],
        bottomEls: ['map-partners', 'map-legend'], minBoxM: SHARING_CLOSE_BOX_M, margin: 1.3});
      if (!target || mapTab !== 'sharing' || current?.b !== b) return;
      return sceneView.goTo({target, tilt:SHARING_CLOSE_TILT, heading:SHARING_CLOSE_HEADING}, {duration:reducedMotion ? 0 : ms});
    }).catch(() => {});
  }
  // ---------- Sharing tab radar ----------
  // top-down (tilt 0, north up) on the host, framed so the 150 m ring fits the map panel with room for its label
  // (13 Dec 2026: was the 500 m ring at 560 m, which looked far out; 500 m is now a locked chip like 1 km and 2 km)
  const RADAR_FIT_M = 185;    // 150 m ring plus room for its label
  function radarCamera(b, ms = 1300) {
    if (!sceneView || !Number.isFinite(b.lon) || !Number.isFinite(b.lat)) return Promise.resolve();
    const host = new Point({longitude:b.lon, latitude:b.lat, spatialReference:{wkid:4326}});
    const px = () => Math.max(120, Math.min(sceneView.width, sceneView.height) / 2);
    // map scale = metres per pixel x 96 px per inch / 0.0254 m per inch; then measured on screen and corrected once
    const scale = RADAR_FIT_M / px() * 96 / 0.0254;
    const token = cameraToken;
    return sceneView.goTo({target:host, tilt:0, heading:0, scale}, {duration:reducedMotion ? 0 : ms}).then(() => {
      if (token !== cameraToken) return;
      const c = sceneView.toScreen(host), e = sceneView.toScreen(new Point({longitude:b.lon, latitude:b.lat + RADAR_FIT_M / 110574, spatialReference:{wkid:4326}}));
      const got = c && e ? Math.hypot(e.x - c.x, e.y - c.y) : 0;
      if (got > 0 && Math.abs(got / px() - 1) > 0.04) return sceneView.goTo({target:host, tilt:0, heading:0, scale:sceneView.scale * got / px()}, {duration:0});
    }).catch(() => {});
  }
  // what the radar reveals: only what the pipeline already chose (case data), never searched here
  function radarData() {
    const b = current.b, out = {partners: [], others: [], eligible: 0, unpositioned: 0, endText: '', status: ''};
    const pos = x => Number.isFinite(x.lon) && Number.isFinite(x.lat);
    let V = null;
    try { V = siteData ? view() : null; } catch (e) { V = null; }
    if (siteData && Array.isArray(siteData.candidates) && !siteData.scenarios) {
      // CEP9, the actual case study: its candidate list and the members of its real fixed split
      const C = siteData.candidates, near = C.filter(x => Number(x.distance_m) <= 100);
      const joined = C.filter(x => x.joined === true || x.joined === 'yes');
      const drawable = x => pos(x) && x.location_private !== 'yes';
      out.partners = joined.filter(drawable).map(x => ({lon: x.lon, lat: x.lat, name: x.name, note: CEP9_FIXED}));
      out.others = near.filter(x => !joined.includes(x) && drawable(x)).map(x => ({lon: x.lon, lat: x.lat, name: x.name}));
      out.eligible = near.length;
      out.unpositioned = near.filter(x => !drawable(x)).length;
      out.endText = `${fmt(out.eligible)} eligible neighbour${out.eligible === 1 ? '' : 's'} within ${SHOWN_RANGE_M} m · ${joined.length} members in the real community`;
      const far = joined.filter(x => Number(x.distance_m) > 100).length, hidden = joined.filter(x => !drawable(x)).length;
      out.status = [far ? `${far} member${far === 1 ? '' : 's'} beyond ${SHOWN_RANGE_M} m (the real agreement)` : '',
        hidden ? `${hidden} at a private location, not drawn` : ''].filter(Boolean).join(' · ');
      return out;
    }
    if (!V || !V.agreed || !layoutRun()) {
      out.endText = 'Not run yet';
      out.status = 'Not run yet: no sharing results for this building.';
      return out;
    }
    const G = V.guests || {}, A = V.agreed_hourly || V.agreed, C = A && A.community;
    const near = placedBuildings(V, siteData).filter(x => x.id !== 'host' && pos(x) && !(Number(x.distance_m) > 100));
    out.eligible = G.found_100m != null ? G.found_100m : near.length;
    const greedy = C && C.min_gain_kwh != null && Array.isArray(C.ranking);
    const top = greedy ? partnersInPlay(routeView()) : [];       // the partners in play
    out.partners = near.filter(x => top.includes(x.id)).map(x => ({id: x.id, lon: x.lon, lat: x.lat, name: x.label}));
    out.removed = clickablePartners() ? top.filter(i => state.removedPartners.has(i)) : [];
    out.others = near.filter(x => !top.includes(x.id)).map(x => ({lon: x.lon, lat: x.lat, name: x.label}));
    out.unpositioned = Math.max(0, out.eligible - near.length);
    const N = `${fmt(out.eligible)} eligible neighbour${out.eligible === 1 ? '' : 's'} within ${SHOWN_RANGE_M} m`;
    out.endText = greedy ? `${N} · top ${top.length} selected` : `${N} · top partners: Not run yet`;
    const missing = top.length - out.partners.length;
    out.status = [greedy ? '' : 'Not run yet: sharing not rerun with the top-5 partner rule.',
      out.unpositioned ? `${fmt(out.unpositioned)} not drawn: no position in the published data${missing > 0 ? ` (${missing === top.length && missing === 1 ? 'the top partner' : missing + ' top partner' + (missing === 1 ? '' : 's')} included)` : ''}.` : ''].filter(Boolean).join(' ');
    return out;
  }
  const sharingOverlayLayers = () => [sharingGraphics, sharingLabels, sharingFootprints, investmentArcs].filter(Boolean);
  function fadeSharingLayers(to, ms) {
    const layers = sharingOverlayLayers();
    if (!ms) { layers.forEach(l => { l.opacity = to; }); return; }
    const from = layers.length ? layers[0].opacity : 0, t0 = performance.now();
    const step = now => { const k = Math.min(1, (now - t0) / ms); layers.forEach(l => { l.opacity = from + (to - from) * k; }); if (k < 1) requestAnimationFrame(step); };
    requestAnimationFrame(step);
  }
  let radarWaiting = null;
  function startRadar(ready) {
    if (!window.SharingRadar || !mapReady || !current || !Number.isFinite(current.b.lon) || !Number.isFinite(current.b.lat)) return;
    // a worked example whose case file is still loading (7 Dec 2026: big files) would read "Not run yet": wait for it
    if (current.b.full && !siteData) { radarWaiting = ready || Promise.resolve(); return; }
    radarWaiting = null;
    const token = cameraToken;
    window.SharingRadar.show({...radarData(), view: sceneView, Point, container: $('map'), ready,
      buildingId: current.b.id, hostName: current.b.name, host: [current.b.lon, current.b.lat], lockNote: WIDER_RANGE_NOTE, reducedMotion,
      // during the scan the 3D links, arrows, labels and guest highlights wait; the host stays highlighted
      onStart: () => { radarDone = false; renderMapPartners(); fadeSharingLayers(0, 0); },
      onEnd: (animate, left) => {
        radarDone = true;
        renderMapPartners(animate && !reducedMotion);
        // more than 8 neighbours: their 3D name labels pile up over the rings, so the radar dots' tooltips carry the names
        if (sharingLabels) sharingLabels.visible = !(radarTargets && radarTargets.neighbours.length > 8);
        fadeSharingLayers(1, animate && !reducedMotion ? 600 : 0);
        if (radarTargets && mapTab === 'sharing') highlightSharingBuildings(radarTargets.host, radarTargets.neighbours);
        // 13 Dec 2026: then the camera moves in on the host and its partners (switching back or reduced motion: at once)
        if (mapTab === 'sharing' && !left && token === cameraToken) sharingCloseCamera(current.b, animate && !reducedMotion ? 1600 : 0);
      },
      // "Scan again": back to the top-down 150 m frame first; the beam starts when the camera has arrived
      beforeReplay: () => radarCamera(current.b, 900)});
  }
  // the map changes size (spare-solar chart opened or closed, window resized): frame the 150 m ring again, or after
  // the scan the close view
  let radarFitTimer = 0;
  window.addEventListener('resize', () => {
    clearTimeout(radarFitTimer);
    radarFitTimer = setTimeout(() => {
      if (mapTab !== 'sharing' || !current || !document.getElementById('radar-overlay')) return;
      if (radarDone) sharingCloseCamera(current.b, 500); else radarCamera(current.b, 500);    // 13 Dec 2026: after the scan, the close view
    }, 250);
  });
  function stopRadar() {
    radarWaiting = null;
    window.SharingRadar && window.SharingRadar.hide();
    radarDone = false;
    if (sharingLabels) sharingLabels.visible = true;
    fadeSharingLayers(1, 0);
  }
  // 9 Dec 2026 (Daria, her reference picture): the 3D city read clearly. Before, the buildings were white meshes with
  // no edges on a light raster street picture, so the city looked pale and the buildings ran into each other. Now:
  // near-white buildings with dark edges and the sun's shadows (SceneView, directShadowsEnabled), on white blocks and
  // grey roads (styleGround) with the street names on top.
  // 13 Dec 2026 (Daria): back to the Light Gray Canvas look, grey blocks and white streets, with every colour on the
  // ground (parks, special areas, water...) turned into a grey of the same lightness (greyStyle). GROUND_COLOR: the
  // ground before its tiles load; styleGround sets it to the grey of the land once the style is read.
  let GROUND_COLOR = '#ece7de';   // LOOK.block
  // the thin light grey line of every building (13 Dec 2026, Daria: much thinner, 0.7 -> 0.25 pt, same grey)
  // 13 Dec 2026 (Daria): the "architecture model" look: warm white buildings on a light sand ground, warm grey lines,
  // a late-afternoon sun with soft shadows. LOOK holds every colour of it, so it can be tuned in one place.
  const LOOK = {
    building: '#fbfaf7',                 // warm white, a little brighter than the ground
    edge: [96, 88, 78, 0.42],            // warm grey building lines
    street: '#fbf9f5',                   // streets (the base map's background)
    block: '#ece7de',                    // the blocks (Zona Urbana), industrial and equipment areas
    green: '#eae7dc',                    // parks, forest, beach
    water: '#efede8',                    // sea, rivers
    pedestrian: '#f6f3ee',
    rail: '#e3ded4',
    reference: '#e7e2d8',
    outline: '#e2dcd2',                  // area outlines
    boundary: 'rgba(190,180,165,0.3)',   // city, district, neighbourhood boundaries
    label: '#5f5a52', halo: '#fbf9f5',   // place and street names
    sky: '#f2efe9',                      // behind the map
    sunDate: '2026-04-21T14:30:00+02:00' // Barcelona, early afternoon in spring: bright, with soft shadows (17:40 was too dark)
  };
  const CITY_EDGES = () => ({type:'solid',color:LOOK.edge,size:0.25});
  const citySymbol = () => ({type:'mesh-3d',symbolLayers:[{type:'fill',
    material:{color:LOOK.building,colorMixMode:'replace'},edges:CITY_EDGES()}]});
  const cityRenderer = () => ({type:'simple',symbol:citySymbol()});
  // 13 Dec 2026 (Daria, the first site's look): the host and partner buildings are painted in their colour, solid, with
  // no dark outline; they keep the city's thin light grey edges like every other building. The colour is the building's
  // own material, so the sun's light keeps the faces in shade darker (a highlight was a flat see-through layer with a
  // dark halo around it). paintedGroups: [{name, ids}], name as the old
  // highlight groups ('sharing-host', 'partner-<i>', 'default'); the first group that has a building keeps it.
  // 13 Dec 2026 (Daria): a chosen building's line is black and a little thicker than the city's (0.25 pt)
  const PAINT_EDGES = () => ({type:'solid',color:[17,17,17,0.95],size:0.4});
  const paintSymbol = color => ({type:'mesh-3d',symbolLayers:[{type:'fill',material:{color,colorMixMode:'replace'},edges:PAINT_EDGES()}]});
  const paintColor = name => name === 'selected' ? SELECTED_PAINT : name === 'sharing-host' ? HOST_PAINT : name === 'default' ? GUEST_PAINT
    : /^partner-\d+$/.test(name) ? ARC_COLORS[Number(name.slice(8))] : null;
  let paintedGroups = [], paintedOn = false;
  function applyPaint() {
    if (!bcnBuildings) return;
    const seen = new Set(), infos = [];
    for (const {name, ids} of paintedGroups) {
      const color = paintColor(name);
      if (!color) continue;
      for (const id of ids) if (!seen.has(id)) { seen.add(id); infos.push({value:id, symbol:paintSymbol(color)}); }
    }
    if (!infos.length && !paintedOn) return;        // already the plain grey city
    paintedOn = infos.length > 0;
    bcnBuildings.renderer = paintedOn
      ? {type:'unique-value', field:bcnBuildings.objectIdField || 'OBJECTID', defaultSymbol:citySymbol(), uniqueValueInfos:infos}
      : cityRenderer();
    $('map').dataset.painted = paintedGroups.map(g => `${g.name}:${g.ids.length}`).join('|');
    setRoofOutlineColor(paintedGroups.some(g => g.name === 'sharing-host' && g.ids.length) ? ROOF_OUTLINE_RED : ROOF_OUTLINE_GOLD);
  }
  // 13 Dec 2026 (Daria): the gold line around the roof sections under the panels turns red while the host is painted red
  // (Sharing and Investment maps), so the panels sit on a red roof; gold again on the other tabs (grey building)
  // the roof's outline: gold; dark red on the red host (Sharing, Investment). 14 Dec 2026: green for a moment, then gold again
  const ROOF_OUTLINE_GOLD = '#edb84c', ROOF_OUTLINE_RED = '#b04a4e';   // 14 Dec 2026: a softer dark red on the light red host
  let roofOutlineColor = ROOF_OUTLINE_GOLD;
  const roofOutlineSymbol = () => ({type:'simple-fill',color:[0,0,0,0],outline:{color:roofOutlineColor,width:2.5}});
  function setRoofOutlineColor(color) {
    if (color === roofOutlineColor) return;
    roofOutlineColor = color;
    if (ownerGraphics) ownerGraphics.graphics.forEach(g => { if (g.attributes && g.attributes.roofOutline) g.symbol = roofOutlineSymbol(); });
  }
  // 14 Dec 2026 (Daria): the home map's red studied buildings (13 Dec) were taken out again
  // 14 Dec 2026 (Daria): on the Roof potential and Energy to spare tabs the selected building is painted a very light
  // green, close to the panel's light greens; its parts are the Barcelona 3D parts under its roof sections (roofSections)
  const SELECTED_PAINT = '#778377';   // Daria's sage green (14 Dec 2026; the very light #d5e7d3 did not read well)
  async function paintSelectedRoof() {
    if (!current || !current.owner || !current.owner.outline || mapTab === 'sharing' || mapTab === 'investment') return;
    const b = current.b;
    const roof = await roofSections(b, current.owner.outline).catch(() => null);
    if (!current || current.b !== b || mapTab === 'sharing' || mapTab === 'investment') return;
    const ids = roof && roof.source === 'bcn' ? [...new Set(roof.sections.map(s => s.oid).filter(Number.isFinite))] : [];
    paintedGroups = ids.length ? [{name:'selected', ids}] : [];
    applyPaint();
  }
  // a painted building's own footprint on the ground (its outline) is hidden: the building shows it
  const paintKey = point => point ? `${Number(point[0]).toFixed(6)},${Number(point[1]).toFixed(6)}` : '';
  function hideFootprintAt(point) {
    const key = paintKey(point);
    if (key && sharingFootprints) sharingFootprints.graphics.forEach(g => { if (g.attributes && g.attributes.paintKey === key) g.visible = false; });
  }
  // a colour as a grey of the same lightness (its luminance), alpha kept; anything that is not a colour comes back as it is
  function greyColor(s) {
    if (typeof s !== 'string') return s;
    let r, g, b, a = 1, m;
    const t = s.trim();
    if ((m = /^#([0-9a-f]{3,8})$/i.exec(t))) {
      let h = m[1];
      if (h.length === 3 || h.length === 4) h = [...h].map(c => c + c).join('');
      if (h.length !== 6 && h.length !== 8) return s;
      [r, g, b] = [0, 2, 4].map(i => parseInt(h.slice(i, i + 2), 16));
      if (h.length === 8) a = parseInt(h.slice(6, 8), 16) / 255;
    } else if ((m = /^rgba?\(([^)]+)\)$/i.exec(t))) {
      // "rgb(1,2,3)", "rgba(1,2,3,0.5)" and the newer "rgb(1 2 3 / 50%)"
      const parts = m[1].split(/[\s,\/]+/).filter(Boolean);
      const v = parts.map((x, i) => x.endsWith('%') ? parseFloat(x) * (i < 3 ? 2.55 : 0.01) : parseFloat(x));
      [r, g, b] = v; if (v.length > 3) a = v[3];
    } else if ((m = /^hsla?\(([^)]+)\)$/i.exec(t))) {
      const parts = m[1].split(/[\s,\/]+/).filter(Boolean);
      const v = parts.map((x, i) => i === 3 && x.endsWith('%') ? parseFloat(x) / 100 : parseFloat(x));
      const h = v[0] / 360, sat = v[1] / 100, l = v[2] / 100;
      const q = l < 0.5 ? l * (1 + sat) : l + sat - l * sat, p2 = 2 * l - q;
      const hue = x => { x = (x + 1) % 1; return x < 1 / 6 ? p2 + (q - p2) * 6 * x : x < 1 / 2 ? q : x < 2 / 3 ? p2 + (q - p2) * (2 / 3 - x) * 6 : p2; };
      [r, g, b] = [hue(h + 1 / 3), hue(h), hue(h - 1 / 3)].map(x => x * 255);
      if (v.length > 3) a = v[3];
    } else if (NAMED_COLOURS[t.toLowerCase()]) {
      return greyColor(NAMED_COLOURS[t.toLowerCase()]);
    } else return s;
    if (![r, g, b, a].every(Number.isFinite)) return s;
    const lin = c => { c /= 255; return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; };
    const Y = 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b);
    const v = Math.round(255 * (Y <= 0.0031308 ? 12.92 * Y : 1.055 * Y ** (1 / 2.4) - 0.055));
    return a < 1 ? `rgba(${v},${v},${v},${+a.toFixed(3)})` : `rgb(${v},${v},${v})`;
  }
  // every colour in a style value: plain, zoom stops ({stops:[[z, colour]]}) or an expression array
  const greyValue = v => typeof v === 'string' ? greyColor(v) : Array.isArray(v) ? v.map(greyValue)
    : v && typeof v === 'object' ? Object.fromEntries(Object.entries(v).map(([k, x]) => [k, greyValue(x)])) : v;
  const NAMED_COLOURS = {white:'#ffffff', black:'#000000', green:'#008000', lightgreen:'#90ee90', purple:'#800080', orange:'#ffa500',
    tan:'#d2b48c', beige:'#f5f5dc', wheat:'#f5deb3', lavender:'#e6e6fa', blue:'#0000ff', red:'#ff0000', yellow:'#ffff00'};
  const COLOUR_PAINT = ['background-color', 'fill-color', 'fill-outline-color', 'line-color', 'text-color', 'text-halo-color', 'icon-color', 'icon-halo-color', 'fill-extrusion-color', 'circle-color', 'circle-stroke-color'];
  // a colour (not a grey) still left somewhere in a style value
  // a colour that is not a grey: its red, green and blue differ (read as an rgb grey would read them)
  const stillColoured = v => typeof v === 'string' ? (() => {
      const s = v.trim().replace(/^#([0-9a-f])([0-9a-f])([0-9a-f])([0-9a-f])?$/i, (_, r, g, b, a) => `#${r}${r}${g}${g}${b}${b}${a ? a + a : ''}`);
      const hex = /^#([0-9a-f]{6})/i.exec(s), rgb = /^rgba?\(([^)]+)\)/i.exec(s);
      const c = hex ? [0, 2, 4].map(i => parseInt(hex[1].slice(i, i + 2), 16))
        : rgb ? rgb[1].split(/[\s,\/]+/).filter(Boolean).slice(0, 3).map(parseFloat)
        : greyColor(s) !== s ? null : [];                 // hsl or a colour name: coloured unless it is not a colour at all
      if (c === null) return true;
      return c.length === 3 && Math.max(...c) - Math.min(...c) > 3;
    })()
    : Array.isArray(v) ? v.some(stillColoured) : v && typeof v === 'object' ? Object.values(v).some(stillColoured) : false;
  // 13 Dec 2026: every layer on its own (one that cannot be changed does not stop the others); a patterned fill loses its
  // pattern and becomes a plain grey; #map[data-ground-grey] counts the layers changed, the console lists any left
  function greyStyle(layer) {
    const style = layer.currentStyleInfo && layer.currentStyleInfo.style;
    let changed = 0, failed = [];
    for (const l of style ? style.layers : []) {
      if (!l.paint) continue;
      const paint = {...l.paint};
      let touched = false;
      for (const k of COLOUR_PAINT) if (k in paint) { paint[k] = greyValue(paint[k]); touched = true; }
      if ('fill-pattern' in paint) { delete paint['fill-pattern']; if (!('fill-color' in paint)) paint['fill-color'] = '#dcdcdc'; touched = true; }
      if ('background-pattern' in paint) { delete paint['background-pattern']; if (!('background-color' in paint)) paint['background-color'] = '#e2e2e2'; touched = true; }
      if (!touched) continue;
      try { layer.setPaintProperties(l.id, paint); changed++; } catch (e) { failed.push(l.id); }
      if (COLOUR_PAINT.some(k => stillColoured(paint[k]))) failed.push(l.id + ' (colour not read)');
    }
    if ($('map')) $('map').dataset.groundGrey = `${changed} layers in grey`;
    if (failed.length) console.warn('Ground: layers not fully grey', layer.title, failed);
    return style;
  }
  // 13 Dec 2026 (Daria): a vector base map drawn in greys from the start: its style JSON is read, every colour in it is
  // turned into a grey of the same lightness, patterned fills become plain grey, and the layer is made from that style.
  // Relative links in the style (tiles, sprite, fonts) are made full links first, as the layer no longer knows the URL.
  const dataColour = v => Array.isArray(v) ? v.some(x => x === 'get' || dataColour(x)) : !!(v && typeof v === 'object' && 'property' in v);
  // 13 Dec 2026 (Daria): the greys of the city's map (Situacio_VTPK), by kind of area: blocks grey, streets white (the
  // background), parks and water a little lighter, railways a little darker; area outlines a soft grey; city, district
  // and neighbourhood boundaries a faint see-through grey
  function zoneGrey(id, key) {
    // 13 Dec 2026 (Daria): warm light tones of the architecture-model look (LOOK); before, very light greys
    if (key !== 'fill-color') return /Límit/.test(id) ? LOOK.boundary : LOOK.outline;
    if (/Mar Mediterr|fluvial/.test(id)) return LOOK.water;
    if (/ferrovi/.test(id)) return LOOK.rail;
    if (/vianants/.test(id)) return LOOK.pedestrian;
    if (/verd|Platja/.test(id)) return LOOK.green;
    if (/Edifici de refer/.test(id)) return LOOK.reference;
    return LOOK.block;     // Zona Urbana (the blocks), industrial, equipment and the rest
  }
  async function greyVectorLayer(VectorTileLayer, url, title) {
    const res = await fetch(url);
    if (!res.ok) throw new Error(`base map style ${res.status}`);
    const style = await res.json();
    const full = s => typeof s !== 'string' || /^(https?:)?\/\//.test(s) ? s
      : new URL(s.replace(/\{/g, '%7B').replace(/\}/g, '%7D'), url).href.replace(/%7B/gi, '{').replace(/%7D/gi, '}');
    for (const src of Object.values(style.sources || {})) {
      if (src.url) src.url = full(src.url);
      if (Array.isArray(src.tiles)) src.tiles = src.tiles.map(full);
    }
    if (typeof style.sprite === 'string') style.sprite = full(style.sprite);
    if (style.glyphs) style.glyphs = full(style.glyphs);
    let greyed = 0;
    for (const l of style.layers || []) {
      if (/^(Building|Road tunnel|Railroad)/.test(l.id)) l.layout = {...(l.layout || {}), visibility: 'none'};
      const p = l.paint;
      if (!p) continue;
      // a colour read from each area's own data (the city's map: {"property":"Color:1","type":"identity"}) cannot be
      // greyed in the style, so the whole value becomes a fixed grey for that kind of area (zoneGrey)
      for (const k of COLOUR_PAINT) if (k in p) { p[k] = dataColour(p[k]) ? zoneGrey(l.id, k) : greyValue(p[k]); greyed++; }
      if ('fill-pattern' in p) { delete p['fill-pattern']; if (!('fill-color' in p)) p['fill-color'] = '#dcdcdc'; greyed++; }
      if ('background-pattern' in p) { delete p['background-pattern']; if (!('background-color' in p)) p['background-color'] = '#e2e2e2'; greyed++; }
      if ('fill-extrusion-pattern' in p) { delete p['fill-extrusion-pattern']; greyed++; }
      if (l.type === 'background') p['background-color'] = LOOK.street;
      if (l.type === 'symbol') { if ('text-color' in p) p['text-color'] = LOOK.label; if ('text-halo-color' in p) p['text-halo-color'] = LOOK.halo; }
    }
    const left = (style.layers || []).filter(l => l.paint && COLOUR_PAINT.some(k => stillColoured(l.paint[k]))).map(l => l.id);
    if (left.length) console.warn('Ground: colours not read, left as they are', left);
    const land = (style.layers || []).find(l => l.id === 'Land' || /Zona Urbana\/1$/.test(l.id)) || (style.layers || []).find(l => l.type === 'background');
    const landColour = land && land.paint && (land.paint['fill-color'] || land.paint['background-color']);
    if (typeof landColour === 'string' && map && map.ground) { GROUND_COLOR = landColour; map.ground.surfaceColor = landColour; }
    $('map').dataset.ground = title;
    $('map').dataset.groundGrey = `${greyed} colours in grey`;
    return new VectorTileLayer({style, title});
  }
  // 13 Dec 2026 (Daria): the ground base map (Barcelona City Council's, else Esri's Light Gray Canvas Base) drawn as it
  // is, grey blocks and white streets, with every colour turned into grey; Esri's flat building footprints, tunnels and
  // railways hidden (the 3D city is above). Before (9 Dec): Esri's, recoloured to white blocks and grey roads.
  const BCN_BASEMAP_STYLE = 'https://geo.bcn.cat/agisportal/sharing/rest/content/items/31ee4f5c2b52411b8d1a43b9c56ec808/resources/styles/root.json';
  function styleGround(layer) {
    const style = greyStyle(layer);
    for (const l of style ? style.layers : []) if (/^(Building|Road tunnel|Railroad)/.test(l.id)) layer.setStyleLayerVisibility(l.id, 'none');
    // the ground under the tiles: the land's grey (Esri), else the style's background
    const land = style && (style.layers.find(l => l.id === 'Land') || style.layers.find(l => l.type === 'background'));
    const landColour = land && land.paint && greyValue(land.paint['fill-color'] || land.paint['background-color']);
    if (typeof landColour === 'string' && map && map.ground) { GROUND_COLOR = landColour; map.ground.surfaceColor = landColour; }
    $('map').dataset.ground = layer.title || '';
  }
  // the road names of the street-names layer: 3 px larger, dark grey on a light halo (the other labels as they are)
  const STREET_LABEL = /^Road\/label\/(Pedestrian|Local|Minor|Major|Highway|Freeway)/;
  function styleStreetNames(layer) {
    const style = greyStyle(layer);     // 13 Dec 2026: the other labels (parks, places) in greys too
    (style ? style.layers : []).filter(l => STREET_LABEL.test(l.id)).forEach(l => {
      const size = l.layout && l.layout['text-size'];
      if (typeof size === 'number') layer.setLayoutProperties(l.id, {...l.layout, 'text-size': size + 3});
      layer.setPaintProperties(l.id, {...l.paint, 'text-color':'#4a4a4a', 'text-halo-color':'#f4f4f4', 'text-halo-width':1.5});
    });
  }
  function applyCitySource() {
    if (!bcnBuildings || !osmBuildings) return;
    const sharing = ['sharing','investment'].includes(document.querySelector('[data-view][aria-selected="true"]')?.dataset.view);
    // Sharing highlights and roof-height queries still use the queryable municipal layer.
    const source = sharing ? 'bcn' : state.citySource;
    bcnBuildings.visible = !state.roofPhoto && source === 'bcn';
    osmBuildings.visible = !state.roofPhoto && source === 'osm';
    document.querySelectorAll('[data-city-source]').forEach(button => button.setAttribute('aria-pressed', String(button.dataset.citySource === state.citySource)));
    const attribution = $('map-source-attribution');
    if (attribution) attribution.textContent = sharing ? 'Sharing overlays · Barcelona cadastral / municipal reference' : state.citySource === 'osm'
      ? '3D buildings: OpenStreetMap · Esri hosted scene · © OpenStreetMap contributors'
      : '3D buildings: Ajuntament de Barcelona · CC BY 4.0';
  }
  function setRoofPhoto(enabled, moveCamera = true) {
    state.roofPhoto = !!enabled;
    if (orthophotoLayer) orthophotoLayer.visible = state.roofPhoto;
    if (bcnBuildings) bcnBuildings.visible = !state.roofPhoto && state.citySource === 'bcn';
    if (osmBuildings) osmBuildings.visible = !state.roofPhoto && state.citySource === 'osm';
    if (buildingMarkers) buildingMarkers.visible = !!current && !state.roofPhoto;
    // back in 3D the overlay keeps the elevation its last drawMap chose (z per section, or the old single offset)
    ownerGraphics && (ownerGraphics.elevationInfo = state.roofPhoto ? {mode:'on-the-ground'} : ownerElevation);
    $('roof-view-3d').setAttribute('aria-pressed', String(!state.roofPhoto));
    $('roof-view-photo').setAttribute('aria-pressed', String(state.roofPhoto));
    $('map-source-control').hidden = state.roofPhoto || ['sharing','investment'].includes(document.querySelector('[data-view][aria-selected="true"]')?.dataset.view);
    if (current?.b && moveCamera) flyTo(current.b);
    applyCitySource();
  }
  document.querySelectorAll('[data-city-source]').forEach(button => button.addEventListener('click', () => {
    state.citySource = button.dataset.citySource;
    autoSwitched = false;   // the user's pick stands for this building
    applyCitySource();
  }));
  $('roof-view-3d').addEventListener('click', () => setRoofPhoto(false));
  $('roof-view-photo').addEventListener('click', () => setRoofPhoto(true));
  function clearMap() {
    if (!mapReady) return;
    ownerGraphics?.removeAll();
    setRoofPhoto(false, false);
    clearSharingMap();
  }
  function clearSharingMap() {
    if (!mapReady) return;
    sharingGraphics?.removeAll();
    window.SharingRadar && window.SharingRadar.hideRange();
    sharingFootprints?.removeAll();
    sharingLabels?.removeAll();
    investmentArcs?.removeAll();
    arcToken++;          // an arc draw still waiting for roof heights is dropped
    labelToken++;        // and so is a label placement (placeLabels)
    sharingPartnerColors = new Map();
    clearSharingHighlights();
    $('legend-sharing').hidden = true;
  }
  function clearSharingHighlights() {
    sharingRenderToken++;
    sharingHighlightHandles.forEach(handle => handle.remove());
    sharingHighlightHandles = [];
    paintedGroups = [];
    applyPaint();
  }
  // a case block's buildings, plus those placed elsewhere in its file when it has a list of partners: a layout whose
  // fixed-share community is the host alone (P180's main one) lists no neighbour itself, the larger layouts do
  function placedBuildings(C, file) {
    const own = (C && C.buildings) || [];
    if (!Object.values((C && C.scenarios) || {}).some(V => topPartners(V).length)) return own;
    const cases = [file, ...Object.values(file.schedules || {})].filter(Boolean), all = new Map();
    for (const x of cases) for (const block of [x, ...Object.values(x.layouts || {})])
      for (const m of block.buildings || []) if (m.id !== 'host' && Number.isFinite(m.lon) && Number.isFinite(m.lat)) all.set(m.id, m);
    return [...own, ...[...all.values()].filter(m => !own.some(x => x.id === m.id))];
  }
  // the members of a case file (other than the host) that have a position, as GeoJSON points
  function caseNeighbours(details, file = siteData || details) {
    const feats = placedBuildings(details, file).filter(m => m.id !== 'host' && Number.isFinite(m.lon) && Number.isFinite(m.lat))
      .map(m => ({type: 'Feature', geometry: {type: 'Point', coordinates: [m.lon, m.lat]},
        properties: {building_id: m.id, name: m.label, ...(m.use_type ? {use_type: m.use_type} : {})}}));
    return feats.length ? {type: 'FeatureCollection', features: feats} : null;
  }
  // 7 Dec 2026: what users see of a partner is its building type only, never a plot number or cadastral code.
  // First match wins, so the specific types (fire station, civic centre, school) come before the generic ones.
  const TYPOLOGY_WORDS = [
    [/bombers|fire station/i, 'Fire station'],
    [/civic cent|can felipa/i, 'Civic centre'],
    [/school|escola|institut|educat/i, 'School'],
    [/sport|poliesportiu/i, 'Sports centre'],
    [/office/i, 'Office'],
    [/shop|retail|commerc/i, 'Commercial'],
    [/home|residential|housing|dwelling/i, 'Housing'],
    [/industr|warehouse/i, 'Industrial'],
  ];
  function typologyWord(text) {
    const hit = text ? TYPOLOGY_WORDS.find(([re]) => re.test(String(text))) : null;
    return hit ? hit[1] : null;
  }
  // 14 Dec 2026 (Daria, "Sage steps"): one sage-green family, darkest = the best partner (by rank), in tune with the
  // panel's greens; the host keeps its light red. (Before, same day: the presentation palette #d4a07d #a1a599 #9cbbc4
  // #e5c49b #d4beb5; "Blue steps" #3f7cc0 ... #bfd7f0; the softer rainbow #8fb9d8 #8fcfba #b5d69c #f3d88b #f2b483.)
  const ARC_COLORS = ['#5d8a73', '#76a08a', '#91b6a2', '#adcbbb', '#c9e0d3'];
  const HOST_PAINT = '#e3888b', GUEST_PAINT = '#c9cccf';   // GUEST_PAINT: a listed guest with no link colour (a cool light grey, unlike the warm partners)
  const LABEL_TEXT_SHADE = 0.58;   // a label's text is its building's colour darker, so the light colours read on white
  const ARC_LINE_SHADE = 0.76;     // the links a little deeper than the buildings, so the thin lines show on the light map
  // one coloured 3D arc from the host to a partner, with its arrow head (Investment and, from 8 Dec 2026, Sharing maps).
  // 8 Dec 2026 (UI/UX round): the arc starts on the host's roof and ends ARC_END_LIFT_M above the partner's roof, so the
  // arrow head is visible from above instead of ending inside the partner building; the arch stays on top:
  // z(t) = zStart + (zEnd - zStart) * t + h * sin(pi * t), metres above the ground (the layer is relative-to-ground).
  // Heights: {start, end} roof heights from arcRoofHeight (the callers pass them in). Thinner: the arc is 2 px and the
  // arrow-head layer 2.5 px (a line marker has no size of its own and scales with its layer's width, so the head's
  // layer stays a little wider than the arc to keep the head readable).
  const ARC_END_LIFT_M = 3, ARC_FALLBACK_ROOF_M = 15;
  function partnerArc(host, lon, lat, color, attributes, heights = {}) {
    const kx = 111320 * Math.cos(host[1] * Math.PI / 180), ky = 110574;
    const dist = Math.hypot((lon - host[0]) * kx, (lat - host[1]) * ky), h = Math.max(25, 0.35 * dist);
    const zStart = Number.isFinite(heights.start) ? heights.start : ARC_FALLBACK_ROOF_M;
    const zEnd = (Number.isFinite(heights.end) ? heights.end : ARC_FALLBACK_ROOF_M) + ARC_END_LIFT_M;
    const path = Array.from({length: 32}, (_, j) => { const t = j / 31;
      return [host[0] + (lon - host[0]) * t, host[1] + (lat - host[1]) * t, zStart + (zEnd - zStart) * t + h * Math.sin(Math.PI * t)]; });
    return new Graphic({geometry:new Polyline({paths:[path],hasZ:true,spatialReference:{wkid:4326}}),
      symbol:{type:'line-3d',symbolLayers:[{type:'line',size:2,material:{color:shade(color, ARC_LINE_SHADE)},cap:'round'},
        {type:'line',size:2.5,material:{color:shade(color, ARC_LINE_SHADE)},cap:'round',marker:{type:'style',style:'arrow',placement:'end',color:shade(color, ARC_LINE_SHADE)}}]},
      attributes:{...attributes, zStart, zEnd}});
  }
  // Roof height in metres above the ground of the building at a partner (or the host), as the Sharing and Investment
  // maps draw it: those tabs always show Barcelona's municipal 3D layer, whose meshes are extruded by bldgheight. The
  // parts are found as the sharing highlight finds them (the cadastral footprint, else within 18 m of the point); a
  // footprint keeps the parts that really overlap it (slivers under ROOF_SLIVER_M2 left out, as for roof sections),
  // a point takes the part under it, else the nearest one. The tallest of those parts is the roof the head must clear.
  // The host without a Barcelona building (A160) uses the OpenStreetMap height its Roof tab is drawn with, if loaded.
  // Unknown: null (partnerArc then uses ARC_FALLBACK_ROOF_M and drawArcs logs the building). Cached per position.
  // 9 Dec 2026: the same query also says where the building's label stands (labelAt: a point on its largest part)
  const arcRoofCache = new Map();
  function roofInfo(point, footprint, hostId) {
    const key = `${point[0].toFixed(6)},${point[1].toFixed(6)}`;
    if (!arcRoofCache.has(key)) arcRoofCache.set(key, queryArcRoofHeight(point, footprint, hostId).then(info => {
      if (info.height == null) arcRoofCache.delete(key);       // tried again on the next draw
      return info;
    }));
    return arcRoofCache.get(key);
  }
  const arcRoofHeight = (point, footprint, hostId) => roofInfo(point, footprint, hostId).then(info => info.height);
  async function queryArcRoofHeight(point, footprint, hostId) {
    let height = null, labelAt = null;
    if (bcnBuildings && geometryEngine) {
      try {
        const query = bcnBuildings.createQuery();
        const at = new Point({longitude:point[0], latitude:point[1], spatialReference:{wkid:4326}});
        query.geometry = footprint || at;
        if (!footprint) { query.distance = 18; query.units = 'meters'; }
        query.spatialRelationship = 'intersects';
        query.outFields = ['bldgheight'];
        query.returnGeometry = true;
        query.outSpatialReference = {wkid:4326};
        const result = await withTimeout(bcnBuildings.queryFeatures(query), 3500, 'arc roof height query');
        const parts = result.features.filter(f => Number.isFinite(Number(f.attributes.bldgheight)) && f.geometry);
        let use = [];
        if (footprint) use = parts.filter(f => { const c = geometryEngine.intersect(f.geometry, footprint);
          return c && geometryEngine.geodesicArea(c, 'square-meters') >= ROOF_SLIVER_M2; });
        else {
          use = parts.filter(f => geometryEngine.contains(f.geometry, at));
          if (!use.length && parts.length) use = [parts.reduce((a, f) => geometryEngine.distance(f.geometry, at) < geometryEngine.distance(a.geometry, at) ? f : a)];
        }
        if (use.length) {
          height = Math.max(...use.map(f => Number(f.attributes.bldgheight)));
          const area = f => geometryEngine.geodesicArea(f.geometry, 'square-meters');
          const largest = use.reduce((a, f) => area(f) > area(a) ? f : a);
          // its centroid, or the nearest point of its outline when the centroid falls outside (an L or U shape)
          const c = largest.geometry.centroid;
          const inside = c && (geometryEngine.contains(largest.geometry, c) ? c : geometryEngine.nearestCoordinate(largest.geometry, c).coordinate);
          if (inside && Number.isFinite(inside.longitude)) labelAt = [inside.longitude, inside.latitude];
        }
      } catch (error) {
        console.warn('Arc roof height: the Barcelona 3D query failed', error);
      }
    }
    if (height == null && hostId && roofSectionCache[hostId]) {
      const roof = await roofSectionCache[hostId].catch(() => null);
      if (roof && roof.source === 'osm' && roof.sections.length) height = Math.max(...roof.sections.map(s => s.height ?? s.roofZ));
    }
    return {height, labelAt};
  }
  // Draws the arcs once the roof heights are known (cached after the first time). arcs: [{lon, lat, color, attributes,
  // footprint, name}]. A newer draw or a cleared map (arcToken) drops an older one. #map data-arc-fallback lists the
  // buildings that used ARC_FALLBACK_ROOF_M (also logged to the console); data-arc-z the start and end heights per arc.
  let arcToken = 0;
  async function drawArcs(host, hostFootprint, arcs) {
    const token = ++arcToken;
    const hostId = current && current.b.id;
    const hostHeight = await arcRoofHeight(host, hostFootprint, hostId);
    const ends = await Promise.all(arcs.map(a => arcRoofHeight([a.lon, a.lat], a.footprint, null)));
    if (token !== arcToken || !investmentArcs) return;
    investmentArcs.removeAll();
    const fallback = [];
    if (hostHeight == null) fallback.push(`host ${current ? current.b.name : ''}`.trim());
    arcs.forEach((a, i) => { if (ends[i] == null) fallback.push(a.name); });
    investmentArcs.addMany(arcs.map((a, i) => partnerArc(host, a.lon, a.lat, a.color, a.attributes, {start: hostHeight, end: ends[i]})));
    if (fallback.length) console.warn(`Arc roof height unknown, ${ARC_FALLBACK_ROOF_M} m used for: ${fallback.join('; ')}`);
    $('map').dataset.arcFallback = fallback.join('|');
    $('map').dataset.arcZ = investmentArcs.graphics.toArray().map(g => `${g.attributes.arc}:${g.attributes.zStart.toFixed(1)}>${g.attributes.zEnd.toFixed(1)}`).join('|');
  }
  // 9 Dec 2026 (Daria): the labels on the buildings. Before, every label floated 135 m above the ground, away from its
  // building in the tilted Investment view.
  // - Investment map (tilted): a tag on a short leader line standing on the building's roof. Its foot is on the
  //   building's largest Barcelona 3D part (roofInfo: the part found as the arcs find it), else the middle of its
  //   footprint, else its point; the layer is relative-to-scene, so the foot is on the mesh's roof whatever the ground
  //   height (a foot inside a mesh hides the label, as happened with bldgheight + relative-to-ground).
  // - Sharing map (seen from straight above, the radar draws a dot on each building's point): the name just under its
  //   dot, the foot SHARING_LABEL_LIFT_M above the roofs so no building hides it (a centred name was cut by the dot).
  // labels: [{point, footprint, symbol: {text, color, haloColor, haloSize, font}, attributes, host}].
  const LABEL_LIFT_M = 2, SHARING_LABEL_LIFT_M = 62, RANK_INK = '#1f2421';
  // 13 Dec 2026 (Daria): the labels on the buildings grow when you zoom in and shrink when you zoom out, so they do not
  // hide the buildings. Size factor = (LABEL_REF_SCALE / view scale)^0.6, kept between 0.45 and 1.7; 1 = the old size,
  // at about the 150 m ring frame. labelBase: each label's symbol at factor 1.
  const LABEL_REF_SCALE = 2000, LABEL_MIN = 0.45, LABEL_MAX = 1.7;
  const labelBase = new WeakMap();
  let labelFactor = null, labelFrame = 0;
  function scaleLabels() {
    labelFrame = 0;
    if (!sharingLabels || !sceneView || !Number.isFinite(sceneView.scale) || sceneView.scale <= 0) return;
    const f = Math.min(LABEL_MAX, Math.max(LABEL_MIN, Math.pow(LABEL_REF_SCALE / sceneView.scale, 0.6)));
    if (labelFactor !== null && Math.abs(f - labelFactor) < 0.04) return;
    labelFactor = f;
    sharingLabels.graphics.forEach(g => {
      const base = labelBase.get(g);
      if (!base) return;
      const s = base.clone();
      s.symbolLayers.forEach(l => { if (Number.isFinite(l.size)) l.size = l.size * f; });
      if (s.verticalOffset && Number.isFinite(s.verticalOffset.screenLength)) s.verticalOffset.screenLength *= f;
      g.symbol = s;
    });
    $('map').dataset.labelScale = f.toFixed(2);
  }
  function scheduleLabelScale() { if (!labelFrame) labelFrame = requestAnimationFrame(scaleLabels); }
  // 13 Dec 2026 (Daria): on a computer screen the info panel floats over the map's right side (owner.css); the strip it
  // covers is the SceneView's right padding, so goTo and the camera centre on the part of the map that can be seen.
  // Phone layout (panel under the map): no padding.
  function syncViewPadding() {
    if (!sceneView) return;
    const panel = document.querySelector('.workspace > .panel'), stage = document.querySelector('.map-stage');
    let right = 0;
    if (panel && stage && matchMedia('(min-width: 901px)').matches && !document.body.classList.contains('panels-hidden')) {
      const p = panel.getBoundingClientRect(), s = stage.getBoundingClientRect();
      if (p.width > 0) right = Math.max(0, Math.round(s.right - p.left));
    }
    const now = sceneView.padding || {};
    if (now.right !== right) sceneView.padding = {top:0, left:0, bottom:0, right};
    $('map').dataset.padRight = String(right);
  }
  let labelToken = 0;
  async function placeLabels(labels, sharingTab) {
    const token = ++labelToken;
    const hostId = current && current.b.id;
    const infos = sharingTab ? labels.map(() => ({})) : await Promise.all(labels.map(l => roofInfo(l.point, l.footprint, l.host ? hostId : null)));
    if (token !== labelToken || !sharingLabels) return;
    sharingLabels.removeAll();
    const placed = labels.map((l, i) => {
      const c = l.footprint && l.footprint.centroid, s = l.symbol;
      const text = {type:'text', material:{color:s.color}, halo:{color:s.haloColor, size:s.haloSize}, font:{weight:'bold'}, size:(s.font && s.font.size || 10) + 1};
      if (sharingTab) return new Graphic({geometry:new Point({longitude:l.point[0], latitude:l.point[1], z:SHARING_LABEL_LIFT_M}),
        attributes:{...l.attributes, label:s.text},
        symbol:{type:'point-3d', symbolLayers:[{...text, text:'\n' + s.text, verticalAlignment:'top'}]}});   // a blank first line: under the dot
      const [lon, lat] = infos[i].labelAt || (c && Number.isFinite(c.longitude) ? [c.longitude, c.latitude] : l.point);
      // a partner with a rank (l.rank): its number in a white circle, its type word under it (Daria's reference picture)
      const layers = l.rank ? [
        {type:'icon', resource:{primitive:'circle'}, material:{color:'white'}, outline:{color:RANK_INK, size:1.5}, size:21},
        {type:'text', text:String(l.rank), material:{color:RANK_INK}, font:{weight:'bold'}, size:11},
        {...text, text:'\n' + s.text, verticalAlignment:'top'}] : [{...text, text:s.text, verticalAlignment:'bottom'}];
      return new Graphic({geometry:new Point({longitude:lon, latitude:lat, z:LABEL_LIFT_M}), attributes:{...l.attributes, label:s.text, rank:l.rank || null},
        symbol:{type:'point-3d', symbolLayers:layers,
          verticalOffset:{screenLength:l.rank ? 30 : 26, maxWorldLength:80, minWorldLength:3},
          callout:{type:'line', size:1.5, color:l.rank ? RANK_INK : s.color, border:{color:[255,255,255,0.9]}}}});
    });
    sharingLabels.addMany(placed);
    placed.forEach(g => labelBase.set(g, g.symbol.clone()));
    labelFactor = null; scaleLabels();                  // 13 Dec 2026: sized to the current zoom
    $('map').dataset.labelAt = placed.map(g => `${g.attributes.rank ? g.attributes.rank + ' ' : ''}${g.attributes.label}:${g.geometry.longitude.toFixed(5)},${g.geometry.latitude.toFixed(5)}`).join('|');
  }
  // a partner's colour: [r, g, b, alpha] from ARC_COLORS' hex, for the footprint fill; shade: the same colour darker
  const rgba = (hex, a) => [parseInt(hex.slice(1, 3), 16), parseInt(hex.slice(3, 5), 16), parseInt(hex.slice(5, 7), 16), a];
  const shade = (hex, k) => '#' + [1, 3, 5].map(i => Math.round(parseInt(hex.slice(i, i + 2), 16) * k).toString(16).padStart(2, '0')).join('');
  function typologyLabel(feature) {
    const p = (feature && feature.properties) || {};
    const name = String(p.name || '');
    return typologyWord(p.use_type) || typologyWord(name.split(' · ')[0]) || typologyWord(name) || 'Building';
  }
  // a real name (e.g. "Parc de Bombers de Llevant") may be shown; a generated one with a plot number or code may not
  const CADASTRAL_CODE = /\b\d{7}[A-Z]{2}\d{4}[A-Z]\b|\bplot\b/i;
  function readableName(name) { return name && !CADASTRAL_CODE.test(name) ? name : ''; }
  function sharingFeaturePoint(feature) {
    if (feature.geometry?.type === 'Point') return feature.geometry.coordinates;
    const {lon, lat} = feature.properties || {};
    return Number.isFinite(lon) && Number.isFinite(lat) ? [lon, lat] : null;
  }
  // the clickable partner whose Barcelona 3D building has this part (object id), or null
  async function partnerOfBuilding(oid) {
    if (!clickablePartners() || !bcnBuildings) return null;
    let RV = null; try { RV = routeView(); } catch (e) { return null; }
    const top = partnersInPlay(RV);
    for (const f of (neighbourGeoJSON?.features || [])) {
      const id = f.properties?.building_id, pt = sharingFeaturePoint(f);
      if (!top.includes(id) || !pt) continue;
      try { if ((await buildingObjectIds(pt, sharingFeaturePolygon(f))).includes(oid)) return id; } catch (e) { /* no 3D layer: the marker fallback */ }
    }
    return null;
  }
  // the clickable partner at (lon, lat) on the Sharing map: inside its footprint, else the nearest marker within 30 m
  function partnerAt(lon, lat) {
    if (!Number.isFinite(lon) || !Number.isFinite(lat)) return null;
    const inside = sharingFootprints && sharingFootprints.graphics.find(g => g.attributes?.partnerId && lonLatInPolygon(lon, lat, g.geometry));
    if (inside) return inside.attributes.partnerId;
    let best = null, bestM = 30;
    for (const g of (sharingGraphics ? sharingGraphics.graphics.toArray() : [])) {
      const id = g.attributes?.partnerId, p = g.geometry;
      if (!id || !p || p.type !== 'point') continue;
      const m = Math.hypot((p.longitude - lon) * 111320 * Math.cos(lat * Math.PI / 180), (p.latitude - lat) * 110574);
      if (m < bestM) { best = id; bestM = m; }
    }
    return best;
  }
  // is (lon, lat) inside a lon/lat polygon (even-odd rule over its rings)
  function lonLatInPolygon(lon, lat, polygon) {
    if (!polygon || !polygon.rings || !Number.isFinite(lon) || !Number.isFinite(lat)) return false;
    let inside = false;
    for (const ring of polygon.rings) for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
      const [xi, yi] = ring[i], [xj, yj] = ring[j];
      if ((yi > lat) !== (yj > lat) && lon < (xj - xi) * (lat - yi) / (yj - yi) + xi) inside = !inside;
    }
    return inside;
  }
  function sharingFeaturePolygon(feature) {
    const rings = feature.geometry?.type === 'Polygon' ? feature.geometry.coordinates : null;
    return rings?.length ? new Polygon({rings,spatialReference:{wkid:4326}}) : null;
  }
  function drawSharingMap() {
    if (!mapReady || !current || !Number.isFinite(current.b.lon) || !Number.isFinite(current.b.lat)) {
      $('legend-sharing').hidden = true;
      return;
    }
    sharingGraphics.removeAll();
    sharingFootprints.removeAll();
    sharingLabels.removeAll();
    investmentArcs.removeAll();
    clearSharingHighlights();
    const host = [current.b.lon, current.b.lat];
    const invest = mapTab === 'investment';
    // the 150 m range circle: the radar's on Sharing, the same drawing alone on Investment (10 Dec 2026)
    if (invest) window.SharingRadar && window.SharingRadar.range({view: sceneView, Point, container: $('map'), host});
    else window.SharingRadar && window.SharingRadar.hideRange();
    const hostFeature = (neighbourGeoJSON?.features || []).find(feature => feature.properties?.role === 'host');
    const hostPolygon = hostFeature && sharingFeaturePolygon(hostFeature);
    if (hostPolygon) sharingFootprints.add(new Graphic({geometry:hostPolygon,
      symbol:{type:'simple-fill',color:[176,24,39,0.42],outline:{color:'#7e1020',width:3}},
      attributes:{name:current.b.name,refcat:hostFeature.properties.refcat,source:hostFeature.properties.footprint_source,paintKey:paintKey(host)},
      popupTemplate:{title:'{name}',content:'Host footprint · {source} geometry.'}}));
    sharingGraphics.add(new Graphic({geometry: new Point({longitude:host[0], latitude:host[1]}),
      symbol: {type:'simple-marker', style:'circle', color:'#a7192b', size:18, outline:{color:'#fff',width:2.5}},
      attributes:{buildingId:current.b.id,name:`${current.b.name} · host`}, popupTemplate:{title:'{name}',content:'Host building for the synthetic sharing scenario.'}}));
    const labels = [{point:host, footprint:hostPolygon, host:true,    // placed on the roofs by placeLabels (9 Dec 2026)
      symbol:{type:'text',text:current.b.name.replace(/^Institut /, ''),color:'#70101d',haloColor:'#fff',haloSize:2,font:{size:10,weight:'bold'}},
      attributes:{name:current.b.name}}];
    const neighbourFeatures = (neighbourGeoJSON?.features || []).filter(feature => sharingFeaturePoint(feature) && feature.properties?.role !== 'host');
    // 7 Dec 2026: the top partners (hourly route's search) can be clicked off and on; on the hourly route only they get a
    // link and an arrow, on the fixed route every member of its own community does. CEP9: the real members, not clickable.
    let RV = null; try { RV = siteData && siteData.scenarios && layoutRun() ? routeView() : null; } catch (e) { RV = null; }
    const top = clickablePartners() ? partnersInPlay(RV) : [];      // clickable: the partners in play
    const listed = clickablePartners() ? topPartners(RV) : [];
    const hourlyRoute = onHourlyRoute(RV);
    // 7 Dec 2026, max 5 partners: where partners can be clicked the map shows only the listed ones (both routes); the
    // fixed route's other members count in its totals only. CEP9 keeps its real members.
    const shownFeatures = listed.length ? neighbourFeatures.filter(f => listed.includes(f.properties.building_id)) : neighbourFeatures;
    const members = RV && RV.agreed && RV.agreed.per_building ? Object.keys(RV.agreed.per_building).filter(k => k !== 'host') : null;
    const cep9 = current.b.id === 'cep9';
    const labelTexts = [], arcIds = [], arcs = [];    // arcs: drawn by drawArcs once the roof heights are known
    // one colour per partner on both maps: its rank in the top partners, else its place in the case's neighbour list
    const arcColor = (ranked, id, feature) => { const r = ranked.indexOf(id); return ARC_COLORS[(r >= 0 ? r : Math.max(0, neighbourFeatures.indexOf(feature))) % ARC_COLORS.length]; };
    // 7 Dec 2026, Investment map: a coloured 3D arc from the host to each partner in play (first 5, ranking order),
    // labelled with its building type in the same colour. No straight links, triangles or other labels on this tab.
    const featId = f => f.properties.building_id ?? f.properties.id;    // CEP9's GeoJSON uses `id`
    const ranked = topPartners(RV);
    const investChosen = invest ? investPartnerFeatures(RV, neighbourFeatures) : [];
    // 12 Dec 2026: the Investment camera fits the host outline, the partners' outlines and the 150 m ring (investmentCamera);
    // 13 Dec 2026: and the partners' points, for a partner with no outline (CEP9's school, 258 m away)
    investTargets = invest ? [hostPolygon, ...investChosen.map(sharingFeaturePolygon),
      ...(MultipointClass && investChosen.length ? [new MultipointClass({points: investChosen.map(sharingFeaturePoint), spatialReference: {wkid: 4326}})] : [])].filter(Boolean) : null;
    const refit = invest && investTargetsFor !== current.b.id;   // a new building on Investment: frame its own partners
    investTargetsFor = invest ? current.b.id : null;
    if (refit) investmentCamera(current.b);
    // 9 Dec 2026 (Daria): a partner with a link has its building (3D highlight and footprint) in the link's colour;
    // a removed one is not highlighted (grey dashed footprint only)
    sharingPartnerColors = new Map();
    partnerColorById = new Map();
    for (const feature of shownFeatures) {
      const [lon,lat] = sharingFeaturePoint(feature);
      const id = feature.properties.building_id;
      const name = feature.properties.name || id || 'Participant building';
      const typology = typologyLabel(feature), realName = readableName(feature.properties.name);
      const namePrefix = realName ? `${realName} · ` : '';
      const clickable = top.includes(id), removed = clickable && state.removedPartners.has(id);
      // hourly route: an arrow only to the partners in play; fixed route: to every member of its own community
      const linked = !removed && (clickable || (!(hourlyRoute && listed.length) && (!listed.length || !members || members.includes(id))));
      const partner = clickable ? {partnerId:id} : {};
      const cadastralPolygon = sharingFeaturePolygon(feature);
      const fixedText = cep9 ? ` ${CEP9_FIXED}` : '';
      const catastro = feature.properties.footprint_source === 'catastro';
      const coloured = !removed && (invest ? investChosen.includes(feature) : linked);
      const color = invest ? arcColor(ranked, featId(feature), feature) : arcColor(listed, id, feature);
      sharingPartnerColors.set(feature, removed ? 'removed' : coloured ? color : null);
      partnerColorById.set(featId(feature), color);    // 12 Dec 2026: the "Partners found" row takes its building's colour
      if (cadastralPolygon) sharingFootprints.add(new Graphic({geometry:cadastralPolygon,
        symbol:removed ? {type:'simple-fill',color:[150,150,150,0.18],outline:{color:'#8a8a8a',width:2,style:'dash'}}
          : coloured ? {type:'simple-fill',color:rgba(color, 0.3),outline:{color,width:2.5,style:catastro ? 'solid' : 'dash'}}
          : {type:'simple-fill',color:catastro ? [229,87,96,0.34] : [232,135,111,0.3],
          outline:{color:catastro ? '#c52b3c' : '#a85243',width:2.5,style:catastro ? 'solid' : 'dash'}},
        attributes:{name,typology,refcat:feature.properties.refcat,source:feature.properties.footprint_source,paintKey:paintKey(sharingFeaturePoint(feature)),...partner},
        ...(clickable ? {} : {popupTemplate:{title:'{typology}',content:`${namePrefix}Participant footprint · {source} geometry. Sharing is a proposed scenario, not confirmed consent.${fixedText}`}})}));
      if (invest) continue;     // the Investment map: footprints only here; arcs and labels for the shown partners below
      // 8 Dec 2026: the Investment map's coloured 3D arc and type word (colour by rank), in place of the straight link
      if (linked) {
        const arcId = id ?? feature.properties.id ?? `n${neighbourFeatures.indexOf(feature)}`;   // CEP9's GeoJSON uses `id`
        arcs.push({lon, lat, color, attributes:{arc:arcId,link:arcId,...partner}, footprint:cadastralPolygon, name:`${typology} (${arcId})`});
        arcIds.push(arcId);
      }
      sharingGraphics.add(new Graphic({geometry:new Point({longitude:lon,latitude:lat}),
        symbol:removed ? {type:'simple-marker',style:'circle',color:'#a3a3a3',size:12,outline:{color:'#6f6f6f',width:2,style:'dash'}}
          : {type:'simple-marker',style:'circle',color:linked ? color : '#c9b8a8',size:linked ? 12 : 9,outline:{color:'#fff',width:2}},
        attributes:{buildingId:id,name,typology,...partner,...(removed ? {removed:true} : {})},
        ...(clickable ? {} : {popupTemplate:{title:'{typology}',content:namePrefix + (cep9 ? CEP9_FIXED : 'Potential participant in the modelled sharing scenario. Position, eligibility and participation are not verified.')}})}));
      labelTexts.push(removed ? `${typology} · removed` : typology);
      labels.push({point:[lon, lat], footprint:cadastralPolygon,
        symbol:{type:'text',text:labelTexts[labelTexts.length - 1],color:removed ? '#666' : linked ? shade(color, LABEL_TEXT_SHADE) : '#8b2631',haloColor:'#fff',haloSize:2,font:{size:10,weight:'bold'}},
        attributes:{name,typology,refcat:feature.properties.refcat || '',...partner}});
    }
    if (invest) {
      investChosen.forEach((feature, i) => {
        const id = featId(feature) ?? `n${i}`;
        const [lon, lat] = sharingFeaturePoint(feature);
        const color = arcColor(ranked, id, feature);
        sharingPartnerColors.set(feature, color);
        partnerColorById.set(id, color);
        const footprint = sharingFeaturePolygon(feature);
        arcs.push({lon, lat, color, attributes:{arc:id}, footprint, name:`${typologyLabel(feature)} (${id})`});
        const word = typologyLabel(feature);
        labelTexts.push(word);
        const rank = ranked.indexOf(id) + 1 || i + 1;     // its place in the partner list (CEP9: its order)
        labels.push({point:[lon, lat], footprint, rank,
          symbol:{type:'text',text:word,color:shade(color, LABEL_TEXT_SHADE),haloColor:'#fff',haloSize:2,font:{size:10,weight:'bold'}},
          attributes:{name:feature.properties.name || id,typology:word,arc:id}});
        arcIds.push(id);
      });
    }
    drawArcs(host, hostPolygon, arcs);
    placeLabels(labels, !invest);
    $('map').dataset.arcs = arcIds.join('|');
    // for the browser tests and screen readers: which partners can be clicked and which are removed
    $('map').dataset.partners = top.join('|');
    $('map').dataset.partnerLabels = labelTexts.join('|');
    $('map').dataset.removed = top.filter(i => state.removedPartners.has(i)).join('|');
    $('legend-sharing').hidden = false;
    $('legend-sharing').classList.toggle('investment', invest);     // no range ring or straight links drawn there
    // while the radar scans, only the host is highlighted; the guests follow when the scan ends
    radarTargets = {host, neighbours: shownFeatures};
    colourMapPartners();
    highlightSharingBuildings(host, window.SharingRadar && window.SharingRadar.scanning() ? [] : shownFeatures);
    return refit;     // 14 Dec 2026: true when it moved the camera itself (syncMapView then doesn't)
  }
  // the Investment map's partners: the partners in play still kept (first 5, ranking order); CEP9 (not clickable): its
  // real members with a position; a worked example with no partners left: none. Also framed by flyTo (13 Dec 2026)
  function investPartnerFeatures(RV, neighbourFeatures, keepRemoved = false) {
    const featId = f => f.properties.building_id ?? f.properties.id;    // CEP9's GeoJSON uses `id`
    const byId = new Map(neighbourFeatures.map(f => [featId(f), f]));
    const members = RV && RV.agreed && RV.agreed.per_building ? Object.keys(RV.agreed.per_building).filter(k => k !== 'host') : null;
    let ids = clickablePartners() ? partnersInPlay(RV).filter(i => keepRemoved || !state.removedPartners.has(i)) : [];
    if (!clickablePartners() && members) ids = members;
    let chosen = ids.filter(i => byId.has(i)).map(i => byId.get(i));
    if (!chosen.length && !clickablePartners()) chosen = neighbourFeatures;
    return chosen.slice(0, 5);
  }
  async function highlightSharingBuildings(host, neighbours) {
    const token = ++sharingRenderToken;
    sharingHighlightHandles.forEach(handle => handle.remove());
    sharingHighlightHandles = [];
    const groups = [];
    try {
      sharingSceneLayerView = sharingSceneLayerView || await sceneView.whenLayerView(bcnBuildings);
      const hostFeature = (neighbourGeoJSON?.features || []).find(feature => feature.properties?.role === 'host');
      // 9 Dec 2026 (Daria): a partner in its link's colour (partner-<i>), a removed one not at all, the others pink
      const group = feature => { const c = sharingPartnerColors.get(feature);
        return c === 'removed' ? null : c && ARC_COLORS.includes(c) ? `partner-${ARC_COLORS.indexOf(c)}` : 'default'; };
      const targets = [{point:host, footprint:hostFeature && sharingFeaturePolygon(hostFeature), name:'sharing-host'},
        ...neighbours.filter(group).map(feature => ({point:sharingFeaturePoint(feature), footprint:sharingFeaturePolygon(feature), name:group(feature)}))];
      for (const target of targets) {
        const ids = await buildingObjectIds(target.point, target.footprint);
        if (token !== sharingRenderToken) return;
        if (ids.length) {
          groups.push({name:target.name, ids});
          // 13 Dec 2026: painted (applyPaint), not highlighted; hide/show are kept for hoverPartner, which draws the
          // hovered row's yellow highlight over the painted building
          sharingHighlightHandles.push({ids, remove() {}, hide() {}, show() {}});
          hideFootprintAt(target.point);
        }
      }
      paintedGroups = groups;
      applyPaint();
    } catch (error) {
      // Markers and proposed links remain as a fallback if the municipal scene layer cannot be queried.
      console.warn('Could not highlight sharing buildings in the 3D layer', error);
      if (token === sharingRenderToken) { paintedGroups = groups; applyPaint(); }   // the buildings found before the error
    }
  }
  // the Barcelona 3D parts of the building at a point (its footprint when known, else within 18 m); kept per position
  const objectIdCache = new Map();
  function buildingObjectIds(point, footprint) {
    const key = `${point[0].toFixed(6)},${point[1].toFixed(6)}`;
    if (!objectIdCache.has(key)) {
      const objectIdField = bcnBuildings.objectIdField || 'OBJECTID', query = bcnBuildings.createQuery();
      query.geometry = footprint || new Point({longitude:point[0], latitude:point[1]});
      if (!footprint) { query.distance = 18; query.units = 'meters'; }
      query.spatialRelationship = 'intersects';
      query.outFields = [objectIdField];
      query.returnGeometry = false;
      objectIdCache.set(key, bcnBuildings.queryFeatures(query).then(result => [...new Set(result.features.map(feature => feature.attributes[objectIdField]).filter(Number.isFinite))])
        .catch(error => { objectIdCache.delete(key); throw error; }));
    }
    return objectIdCache.get(key);
  }
  // pointing at a row of the map's "Partners found" panel lights up that building, on or off (a partner whose position
  // is not in the published data, as P180's, has nothing to light up)
  // the map keeps the first highlight of a building, so the partner's own colour steps aside meanwhile
  function buildingHighlight(ids, name) {
    let handle = sharingSceneLayerView.highlight(ids, {name});
    const off = () => { if (handle) handle.remove(); handle = null; };
    return {ids, remove: off, hide: off, show: () => { if (!handle) handle = sharingSceneLayerView.highlight(ids, {name}); }};
  }
  let hoverHandle = null, hoverCovers = null, hoverToken = 0;
  async function hoverPartner(id) {
    const token = ++hoverToken;
    if (hoverHandle) { hoverHandle.remove(); hoverHandle = null; }
    if (hoverCovers && sharingHighlightHandles.includes(hoverCovers)) hoverCovers.show();
    hoverCovers = null;
    if (!id || !current || !mapReady || !bcnBuildings) return;
    const features = neighbourGeoJSON?.features || [];
    const feature = features.find(f => id === 'host' ? f.properties?.role === 'host' : (f.properties?.building_id ?? f.properties?.id) === id);
    const point = id === 'host' ? [current.b.lon, current.b.lat] : feature && sharingFeaturePoint(feature);
    if (!point || !Number.isFinite(point[0])) return;
    try {
      sharingSceneLayerView = sharingSceneLayerView || await sceneView.whenLayerView(bcnBuildings);
      const ids = await buildingObjectIds(point, feature ? sharingFeaturePolygon(feature) : null);
      if (token !== hoverToken || !ids.length) return;
      hoverCovers = sharingHighlightHandles.find(h => h.ids.join() === ids.join()) || null;
      if (hoverCovers) hoverCovers.hide();
      hoverHandle = buildingHighlight(ids, 'temporary');
    } catch (error) {
      console.warn('Could not highlight the building', error);
    }
  }
  // ---------- roof sections (7 Dec 2026) ----------
  // Each section of the building under the owner outline gets its own roof height, so the outline and the panels sit
  // on the roof the user sees. Barcelona's 3D layer (BCN_3DtoFeat) can be queried by footprint; its mesh roof is at
  // baseelev + bldgheight metres above sea level (bldgheight is above the base; checked with hit tests on CEP9,
  // Escola Pere IV, Escola Bogatell and P180, 7 Dec 2026), so those sections are drawn in absolute height.
  // OpenStreetMap's 3D layer has no feature layer to query and one height per whole building, so it is only used
  // where Barcelona's layer has no building under the outline (A160): its height above ground, for the whole outline.
  // If the query fails, null: drawMap falls back to the old single-height overlay.
  // Since 12 Dec 2026 every building with an owner outline is drawn per section, worked examples and screening alike
  // (before, only the worked examples were and the screening roofs floated on the old single-height overlay).
  // osm (13 Dec 2026): extra lift for an OpenStreetMap section when its mesh roof cannot be hit-tested. ASSUMPTION: the
  // gap measured at ONE PARC (mesh 18.91 m above sea level, lowest ground + OSM height 18.40 m: 0.51 m, rounded up)
  const ROOF_LIFT = {outline: 0.15, panel: 0.30, osm: 0.6};   // m above the roof, only to avoid z-fighting with the mesh
  const OSM_MESH_CHECK_M = 1.5;  // a mesh hit further than this from lowest ground + OSM height is another building
  const ROOF_SLIVER_M2 = 5, FALLBACK_ROOF_M = 24;
  const withTimeout = (promise, ms, what) => Promise.race([promise,
    new Promise((_, reject) => setTimeout(() => reject(new Error(`${what} timeout`)), ms))]);
  function outlinePolygon(outline) {
    const parts = (outline?.features || []).filter(feature => feature.geometry?.type === 'Polygon')
      .map(feature => new Polygon({rings:feature.geometry.coordinates,spatialReference:{wkid:4326}}));
    if (!parts.length) return null;
    return parts.length === 1 ? parts[0] : geometryEngine.union(parts);
  }
  function roofSections(b, outline) {
    // one query per building; a failed or empty one is tried again on the next draw
    if (!roofSectionCache[b.id]) roofSectionCache[b.id] = queryRoofSections(outline).then(result => {
      if (!result) delete roofSectionCache[b.id];
      return result;
    });
    return roofSectionCache[b.id];
  }
  async function queryRoofSections(outline) {
    if (!bcnBuildings || !geometryEngine) return null;
    const area = outlinePolygon(outline);
    if (!area) return null;
    try {
      const query = bcnBuildings.createQuery();
      query.geometry = area;
      query.spatialRelationship = 'intersects';
      const oidField = bcnBuildings.objectIdField || 'OBJECTID';
      query.outFields = ['bldgheight','baseelev', oidField];
      query.returnGeometry = true;
      query.outSpatialReference = {wkid:4326};
      const result = await withTimeout(bcnBuildings.queryFeatures(query), 3500, 'roof section query');
      const sections = result.features.map(feature => {
        const height = Number(feature.attributes.bldgheight), base = Number(feature.attributes.baseelev);
        const clipped = feature.geometry && geometryEngine.intersect(feature.geometry, area);
        if (!clipped || !Number.isFinite(height) || !Number.isFinite(base)) return null;
        if (geometryEngine.geodesicArea(clipped, 'square-meters') < ROOF_SLIVER_M2) return null;
        return {polygon: clipped, roofZ: base + height, oid: feature.attributes[oidField]};   // oid: to paint the building
      }).filter(Boolean);
      if (sections.length) return {source:'bcn', sections, elevation:{mode:'absolute-height'}};
    } catch (error) {
      console.warn('Roof sections: the Barcelona 3D query failed; showing the single-height overlay', error);
      return null;
    }
    const osmHeight = await osmRoofHeight(area).catch(() => null);
    if (Number.isFinite(osmHeight)) {
      // 8 Dec 2026 (UI/UX round, task 4): OpenStreetMap's roof is flat, at one height above sea level (19.43 m at A160),
      // but drawn relative to the ground the panels followed the terrain under them (4.2-4.7 m at A160): with the
      // 0.30 m lift the panels over the lowest ground cleared the roof by about 9 cm, and while finer terrain was still
      // loading some dipped under it (2-7 panels hidden on 4 of A160's 8 layouts, seen from straight above). So the
      // section is drawn in absolute height, flat like the roof: the lowest ground under the outline + the OSM height
      // (19.40 m at A160, against the 19.43 m measured on the mesh). `height` keeps the height above the ground.
      // 13 Dec 2026: at ONE PARC that roof (18.40 m) is 0.51 m under OpenStreetMap's drawn mesh (18.91 m), so the panels
      // were hidden. The mesh roof is hit-tested at the outline's centre and the higher of the two is used (A160: mesh
      // 19.35 m, lowest ground + OSM height 19.40 m, kept); if the hit test cannot be read, ROOF_LIFT.osm is added.
      const base = await outlineGround(area).catch(() => null);
      if (Number.isFinite(base)) {
        const z = base + osmHeight, mesh = await osmMeshZ(area).catch(() => null);
        const ok = Number.isFinite(mesh) && Math.abs(mesh - z) <= OSM_MESH_CHECK_M;
        return {source:'osm', sections:[{polygon:area, roofZ:ok ? Math.max(z, mesh) : z + ROOF_LIFT.osm, height:osmHeight,
          mesh: ok ? mesh : null}], elevation:{mode:'absolute-height'}};
      }
      return {source:'osm', sections:[{polygon:area, roofZ:osmHeight + ROOF_LIFT.osm, height:osmHeight}], elevation:{mode:'relative-to-ground'}};
    }
    console.warn('Roof sections: no building geometry under this outline; showing the single-height overlay');
    return null;
  }
  // the lowest ground (m above sea level) under an outline's corners, from the map's elevation service at full detail
  // (a Multipoint: the 4.33 elevation query fails on polygons); null if it cannot be read
  async function outlineGround(area) {
    if (!map || !map.ground || !MultipointClass) return null;
    const points = area.rings.flat().map(([x, y]) => [x, y]);
    const result = await withTimeout(map.ground.queryElevation(new MultipointClass({points, spatialReference:area.spatialReference})), 5000, 'ground query');
    const zs = result.geometry.points.map(p => p[2]).filter(Number.isFinite);
    return zs.length ? Math.min(...zs) : null;
  }
  async function osmRoofHeight(area) {
    if (!osmBuildings || !osmBuildings.visible || !reactiveUtils) return null;
    const layerView = await withTimeout(sceneView.whenLayerView(osmBuildings), 4000, 'OpenStreetMap layer view');
    // its features are only in the browser once the camera has reached the building and the tiles have loaded
    await new Promise(resolve => setTimeout(resolve, 300));
    await withTimeout(reactiveUtils.whenOnce(() => sceneView.stationary && !layerView.updating), 12000, 'OpenStreetMap load');
    // its queries match on each mesh's extent, so the building is the smallest extent holding the outline's centre
    const query = layerView.createQuery();
    query.geometry = area;
    query.spatialRelationship = 'intersects';
    query.outFields = ['height'];
    query.returnGeometry = true;
    const result = await layerView.queryFeatures(query);
    const centre = area.centroid;
    const hits = result.features.filter(feature => Number(feature.attributes.height) > 0 && feature.geometry?.extent?.contains(centre))
      .sort((a, b) => a.geometry.extent.width * a.geometry.extent.height - b.geometry.extent.width * b.geometry.extent.height);
    return hits.length ? Number(hits[0].attributes.height) : null;
  }
  // the height above sea level of OpenStreetMap's drawn roof at an outline's centre (13 Dec 2026): a hit test on the OSM
  // layer only, at the centre's place on screen; null when it is off screen or nothing is hit
  async function osmMeshZ(area) {
    if (!sceneView || !osmBuildings || !osmBuildings.visible) return null;
    const screen = sceneView.toScreen(area.centroid);
    if (!screen || screen.x < 0 || screen.y < 0 || screen.x > sceneView.width || screen.y > sceneView.height) return null;
    const hit = await withTimeout(sceneView.hitTest(screen, {include: [osmBuildings]}), 3000, 'OpenStreetMap roof hit test');
    const r = hit.results.find(x => x.mapPoint && Number.isFinite(x.mapPoint.z));
    return r ? r.mapPoint.z : null;
  }
  // the old single height: the tallest Barcelona 3D part at the building's point (24 m if none)
  async function roofHeight(b) {
    if (!bcnBuildings) return FALLBACK_ROOF_M;
    try {
      const query = bcnBuildings.createQuery();
      query.geometry = new Point({longitude:b.lon,latitude:b.lat});
      query.spatialRelationship = 'intersects';
      query.outFields = ['bldgheight'];
      query.returnGeometry = false;
      const result = await withTimeout(bcnBuildings.queryFeatures(query), 3500, 'height query');
      const heights = result.features.map(x => Number(x.attributes.bldgheight)).filter(Number.isFinite);
      if (heights.length) return Math.max(...heights);
    } catch (e) { /* roof overlays use the documented fallback elevation below */ }
    return FALLBACK_ROOF_M;
  }
  // the real CEP9 plant on the map (8 Dec 2026): the colour of its monthly bars and table key (owner.css --real-plant),
  // a light fill and north-east hatch lines (the bars' -45deg stripes), REAL_HATCH_M apart on the roof
  const REAL_HATCH_M = 0.6;
  function realPlantRGB() {
    const hex = getComputedStyle(document.documentElement).getPropertyValue('--real-plant').trim() || '#d81b60';
    return [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16));
  }
  // hatch lines clipped to one block polygon: lines X - Y = c in local metres (45 deg), c every gap x sqrt 2
  function hatchPaths(rings, gap = REAL_HATCH_M) {
    const poly = new Polygon({rings, spatialReference:{wkid:4326}}), e = poly.extent;
    const my = 110574, mx = 111320 * Math.cos((e.ymin + e.ymax) / 2 * Math.PI / 180);
    const w = (e.xmax - e.xmin) * mx, h = (e.ymax - e.ymin) * my, paths = [];
    const at = (X, Y) => [e.xmin + X / mx, e.ymin + Y / my];
    for (let c = -h; c <= w; c += gap * Math.SQRT2) paths.push([at(c - 1, -1), at(c + h + 1, h + 1)]);
    const cut = paths.length ? geometryEngine.intersect(new Polyline({paths, spatialReference:{wkid:4326}}), poly) : null;
    return cut && cut.paths ? cut.paths : [];
  }
  const siteColour = name => getComputedStyle(document.documentElement).getPropertyValue(name).trim() || (name === '--site-green' ? '#173e34' : '#d6ad5c');
  async function drawMap() {
    if (!mapReady || !current || !current.owner) return;
    const selected = current, o = selected.owner, v = layout();
    const roof = o.outline ? await roofSections(selected.b, o.outline) : null;
    console.info(`Roof sections: ${selected.b.id} drawn from ${roof ? roof.source : 'the fallback (single-height overlay)'}` +
      (roof ? ` (roof z ${roof.sections.map(s => s.roofZ.toFixed(2) + (s.mesh != null ? ` (mesh ${s.mesh.toFixed(2)})` : '')).join(', ')} m, ${roof.elevation.mode})` : ''));
    const height = roof ? null : await roofHeight(selected.b);
    if (!current || current.b.id !== selected.b.id) return;
    paintSelectedRoof();     // 14 Dec 2026: the building in light green (not on Sharing / Investment)
    ownerGraphics.removeAll();
    // z is written into each polygon (roof height + a small lift); without sections, the old single offset
    ownerElevation = roof ? roof.elevation : {mode:'relative-to-ground',offset:height + 4};
    ownerGraphics.elevationInfo = state.roofPhoto ? {mode:'on-the-ground'} : ownerElevation;
    // the panels sit on Barcelona's roofs, so Barcelona's 3D buildings are shown (once per selection; the toggle still works)
    if (roof?.source === 'bcn' && autoSourceFor !== selected.b.id) {
      autoSourceFor = selected.b.id;
      if (state.citySource !== 'bcn') { state.citySource = 'bcn'; autoSwitched = true; applyCitySource(); }
    }
    const sections = roof ? roof.sections : [];
    // the section under a polygon's centroid (the highest, if sections overlap); else the nearest section
    const sectionFor = polygon => {
      const c = polygon.centroid;
      const under = sections.filter(s => geometryEngine.contains(s.polygon, c));
      if (under.length) return under.reduce((a, s) => s.roofZ > a.roofZ ? s : a);
      return sections.reduce((a, s) => geometryEngine.distance(s.polygon, c) < geometryEngine.distance(a.polygon, c) ? s : a);
    };
    const withZ = (rings, z) => new Polygon({rings:rings.map(ring => ring.map(([x, y]) => [x, y, z])),hasZ:true,spatialReference:{wkid:4326}});
    const polygonGraphics = (collection, symbolForFeature, extra, lift = ROOF_LIFT.panel) => (collection?.features || []).map(feature => {
      const geometry = feature.geometry;
      if (!geometry || geometry.type !== 'Polygon') return null;
      const flat = new Polygon({rings:geometry.coordinates,spatialReference:{wkid:4326}});
      return new Graphic({geometry:sections.length ? withZ(geometry.coordinates, sectionFor(flat).roofZ + lift) : flat,
        symbol:symbolForFeature(feature),...(extra ? extra(feature) : {})});
    }).filter(Boolean);
    const outlineSymbol = roofOutlineSymbol();    // gold; red while the host is painted red (13 Dec 2026, applyPaint)
    if (sections.length) ownerGraphics.addMany(sections.map(s => new Graphic({geometry:withZ(s.polygon.rings, s.roofZ + ROOF_LIFT.outline),
      symbol:outlineSymbol,attributes:{roofZ:s.roofZ,roofOutline:true}})));
    else ownerGraphics.addMany(polygonGraphics(o.outline, () => outlineSymbol, () => ({attributes:{roofOutline:true}})));
    ownerGraphics.addMany(polygonGraphics(v?.geojson, feature => ({type:'simple-fill',
      color:feature.properties?.half === 0 ? [244,112,32,1] : [255,202,45,1],outline:{color:'#111111',width:0.5}})));   // 14 Dec 2026 (Daria): a very thin black line (was thick dark green)
    // real blocks with in_use false (CEP9 block A, 4 Dec 2026) are greyed out: real panels, assumed to be a separate system, not in CEP9's 108
    const pink = realPlantRGB();
    if (o.real && state.showReal) ownerGraphics.addMany(polygonGraphics(o.real.outline, feature => feature.properties?.in_use === false
      ? {type:'simple-fill',color:[140,140,140,70],outline:{color:'#8c8c8c',width:2,style:'dash'}}
      : {type:'simple-fill',color:[...pink,0.18],outline:{color:[...pink,1],width:2}},
      feature => feature.properties?.in_use === false
        ? {attributes:{name:'Separate system, not in CEP9 108 panels'},popupTemplate:{title:'{name}',content:feature.properties.note || ''}}
        : {attributes:{name:'Real panel block'},popupTemplate:{title:'{name}',content:'Part of the 108-panel installation reported by CEP9.'}}));
    // the hatch on the blocks in use, at the height of the block it is on
    if (o.real && state.showReal) for (const feature of (o.real.outline?.features || [])) {
      if (feature.geometry?.type !== 'Polygon' || feature.properties?.in_use === false) continue;
      const z = sections.length ? sectionFor(new Polygon({rings:feature.geometry.coordinates,spatialReference:{wkid:4326}})).roofZ + ROOF_LIFT.panel + 0.05 : null;
      const paths = hatchPaths(feature.geometry.coordinates).map(p => z == null ? p : p.map(([x, y]) => [x, y, z]));
      if (paths.length) ownerGraphics.add(new Graphic({geometry:new Polyline({paths,hasZ:z != null,spatialReference:{wkid:4326}}),
        symbol:{type:'simple-line',color:[...pink,1],width:1.2},attributes:{realHatch:true}}));
    }
    // panels already on the roof (CEP9 compare case only; every other roof is treated as empty)
    const ex = o.existing_pv && o.existing_pv.outline;
    if (ex && state.roof !== 'empty') ownerGraphics.addMany(polygonGraphics(ex, () => ({type:'simple-fill',
      color:[91,75,196,30],outline:{color:'#5b4bc4',width:2.5}})));
    $('legend-existing').hidden = !(ex && ex.features.length);
    const [half0, half1] = panelHalfLabels(o, v);       // 9 Dec 2026: east / west, or the South row
    $('legend-half0').lastChild.textContent = half0;
    $('legend-half1').hidden = !half1;
    if (half1) $('legend-half1').lastChild.textContent = half1;
    $('map-legend').hidden = false;
  }
  // ---------- Energy to spare: the panel-layout plan (7 Dec 2026) ----------
  // A flat, north-up plan of the roof for the tab's layout, from the same data as the 3D map (drawMap): roof sections
  // (else the outline) in gold, our panels as orange / yellow halves with dark green edges, CEP9's real blocks in blue
  // and its block not in use in grey. Underneath, one static GetMap image of the ICGC orthophoto (the map's roof-photo
  // source) for the roof's box + 10 m; if it fails, a plain background. SVG units are metres, north up (a local
  // equirectangular projection: at roof scale the WMS image in EPSG:4326 lines up with it exactly).
  const PLAN_MARGIN_M = 10, PLAN_SCALE_M = 10, M_PER_DEG_LAT = 111320;
  const ORTHO_WMS = 'https://geoserveis.icgc.cat/servei/catalunya/orto-territorial/wms';
  const NS_SVG = 'http://www.w3.org/2000/svg';
  let planToken = 0;
  const svgNode = (tag, attrs, parent) => {
    const e = document.createElementNS(NS_SVG, tag);
    for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
    if (parent) parent.append(e);
    return e;
  };
  async function drawPlan(key) {
    const host = $('spare-plan');
    if (!host) return;
    const mine = ++planToken, sel = current, o = sel && sel.owner;
    host.replaceChildren();
    host.dataset.layout = key || '';
    const head = el('div', {class: 'profile-heading'}, host), ht = el('div', {}, head);
    el('span', {class: 'tag', text: 'PANEL PLAN · NORTH UP'}, ht);
    el('h3', {id: 'spare-plan-title', text: `Panel placement · ${key ? OL.layout(key) : 'no layout'}${o && o.real && key !== 'as_installed' ? ' (what-if)' : ''}`}, ht);
    if (sel) el('span', {class: 'profile-unit', text: sel.b.name}, head);
    if (!o || !o.outline) {
      el('p', {class: 'hypo-note', id: 'spare-plan-none', text: 'No roof layout for this building yet: the rooftop study has not been run.'}, host);
      return;
    }
    // what is drawn: as installed = the real blocks only; a modelled layout = our panels, and the real plant always
    // stays on the plan (pink hatch, 8 Dec 2026) to compare with
    const L = state.roof === 'empty' && o.layouts_empty ? o.layouts_empty : o.layouts;
    const v = key === 'as_installed' ? null : L && L[key];
    const real = o.real, showReal = !!real;
    const facts = el('p', {class: 'spare-plan-facts', id: 'spare-plan-facts'}, host);
    if (key === 'as_installed' && real) facts.textContent = `${fmt(real.panels)} panels · ${fmt(real.kwp, 2)} kWp · ${real.blocks} blocks in use · real plant (${real.source})`;
    else if (v && v.panels) facts.textContent = `${fmt(v.panels)} panels · ${fmt(v.kwp, 1)} kWp · ${v.blocks} ${v.blocks === 1 ? 'block' : 'blocks'}`;
    else facts.textContent = v ? 'Does not fit: no block of this layout fits on this roof.' : 'This layout has not been run for this building.';
    // the roof sections the map uses, when the Barcelona 3D query has them (else the outline)
    let rings = null;
    if (o.outline && mapReady && bcnBuildings && geometryEngine) {
      const roof = await roofSections(sel.b, o.outline).catch(() => null);
      if (mine !== planToken) return;
      if (roof && roof.sections.length) rings = roof.sections.map(sec => sec.polygon.rings);
    }
    const polys = fc => (fc?.features || []).filter(f => f.geometry?.type === 'Polygon');
    const outlineRings = rings || polys(o.outline).map(f => f.geometry.coordinates);
    const panels = v && v.panels ? polys(v.geojson) : [];
    const blocks = showReal ? polys(real.outline) : [];
    const ex = state.roof !== 'empty' && o.existing_pv ? polys(o.existing_pv.outline) : [];
    // the box: the roof and everything drawn on it, + 10 m each side
    const pts = [...outlineRings.flat(2), ...[...panels, ...blocks, ...ex].flatMap(f => f.geometry.coordinates.flat())];
    const lons = pts.map(p => p[0]), lats = pts.map(p => p[1]);
    const lat0 = (Math.min(...lats) + Math.max(...lats)) / 2, mLon = M_PER_DEG_LAT * Math.cos(lat0 * Math.PI / 180);
    let west = Math.min(...lons) - PLAN_MARGIN_M / mLon, east = Math.max(...lons) + PLAN_MARGIN_M / mLon;
    let south = Math.min(...lats) - PLAN_MARGIN_M / M_PER_DEG_LAT, north = Math.max(...lats) + PLAN_MARGIN_M / M_PER_DEG_LAT;
    // 14 Dec 2026 (Daria): the aerial photo fills the column's whole width, about 70% of the screen high. The box around
    // the roof grows to the figure's shape (wider; taller on a phone), so more of the street shows and the roof stays centred
    const boxW = host.clientWidth || Math.round(window.innerWidth * 0.6), boxH = Math.max(320, Math.round(window.innerHeight * 0.7));
    const want = boxW / boxH, w0 = (east - west) * mLon, h0 = (north - south) * M_PER_DEG_LAT;
    if (w0 / h0 < want) { const add = (want * h0 - w0) / 2 / mLon; west -= add; east += add; }
    else { const add = (w0 / want - h0) / 2 / M_PER_DEG_LAT; south -= add; north += add; }
    const W = (east - west) * mLon, H = (north - south) * M_PER_DEG_LAT;
    const xy = ([lon, lat]) => `${((lon - west) * mLon).toFixed(2)},${((north - lat) * M_PER_DEG_LAT).toFixed(2)}`;
    const path = polygonRings => polygonRings.map(r => `M${r.map(xy).join('L')}Z`).join('');
    const fig = el('div', {class: 'spare-plan-figure'}, host);
    // the figure has the plan's own proportions, so the overlays line up with it; full width (14 Dec 2026)
    fig.style.aspectRatio = `${W.toFixed(2)} / ${H.toFixed(2)}`;
    fig.style.width = '100%';
    const svg = svgNode('svg', {viewBox: `0 0 ${W.toFixed(2)} ${H.toFixed(2)}`, role: 'img', id: 'spare-plan-svg',
      'aria-label': `Plan of the roof, north up: ${facts.textContent}`}, fig);
    svgNode('rect', {x: 0, y: 0, width: W.toFixed(2), height: H.toFixed(2), class: 'plan-bg'}, svg);
    // the real plant's hatch (owner.css .plan-real .on), the bars' stripes in plan metres
    const pat = svgNode('pattern', {id: 'plan-real-hatch', patternUnits: 'userSpaceOnUse', width: REAL_HATCH_M, height: REAL_HATCH_M, patternTransform: 'rotate(45)'}, svgNode('defs', {}, svg));
    svgNode('rect', {width: REAL_HATCH_M, height: REAL_HATCH_M, class: 'plan-real-hatch-bg'}, pat);
    svgNode('line', {x1: 0, y1: 0, x2: 0, y2: REAL_HATCH_M, class: 'plan-real-hatch-line', 'stroke-width': REAL_HATCH_M / 3}, pat);
    // the photo as sharp as the screen shows it (at most 2000 px a side, which the ICGC service accepts)
    let px = Math.min(2000, Math.max(800, Math.round(boxW * (window.devicePixelRatio || 1))));
    if (px * H / W > 2000) px = Math.floor(2000 * W / H);
    const url = `${ORTHO_WMS}?SERVICE=WMS&VERSION=1.1.1&REQUEST=GetMap&LAYERS=ortofoto_color_vigent&STYLES=&SRS=EPSG:4326` +
      `&BBOX=${west.toFixed(7)},${south.toFixed(7)},${east.toFixed(7)},${north.toFixed(7)}&WIDTH=${px}&HEIGHT=${Math.round(px * H / W)}&FORMAT=image/jpeg`;
    const img = svgNode('image', {href: url, x: 0, y: 0, width: W.toFixed(2), height: H.toFixed(2), preserveAspectRatio: 'none', class: 'plan-photo'}, svg);
    const credit = el('p', {class: 'smallprint spare-plan-source', id: 'spare-plan-source'}, host);
    const creditText = photo => `${photo ? 'Aerial photo: ICGC current territorial orthophoto (ortofoto_color_vigent). ' : 'The aerial photo could not load: plan only. '}` +
      `Roof outline and panels: the same layout as the 3D map${key === 'as_installed' ? '; as installed = the real blocks traced on the photo' : ''}.`;
    credit.textContent = creditText(true);
    img.addEventListener('error', () => { img.remove(); fig.classList.add('no-photo'); credit.textContent = creditText(false); }, {once: true});
    const g = (cls) => svgNode('g', {class: cls}, svg);
    const gOut = g('plan-outline'), gPanels = g('plan-panels'), gReal = g('plan-real'), gEx = g('plan-existing');   // drawMap's order
    outlineRings.forEach(r => svgNode('path', {d: path(r)}, gOut));
    ex.forEach(f => svgNode('path', {d: path(f.geometry.coordinates)}, gEx));
    blocks.forEach(f => svgNode('path', {d: path(f.geometry.coordinates), class: f.properties?.in_use === false ? 'off' : 'on'}, gReal)
      .append(Object.assign(svgNode('title', {}), {textContent: f.properties?.in_use === false ? 'Separate system, not in CEP9 108 panels' : 'Real panel block'})));
    panels.forEach(f => svgNode('path', {d: path(f.geometry.coordinates), class: f.properties?.half === 0 ? 'sun' : 'other'}, gPanels));
    svg.dataset.panelShapes = String(panels.length);
    svg.dataset.realBlocks = String(blocks.length);
    // north arrow and a 10 m scale bar (HTML over the plan, sized as a share of its width)
    el('div', {class: 'plan-north', 'aria-hidden': 'true'}, fig).innerHTML = '<span>N</span><i></i>';
    const bar = el('div', {class: 'plan-scale', 'aria-hidden': 'true'}, fig);
    bar.style.width = `${(PLAN_SCALE_M / W * 100).toFixed(2)}%`;
    el('i', {}, bar);
    el('span', {text: `${PLAN_SCALE_M} m`}, bar);
    const lg = el('div', {class: 'profile-legend spare-plan-legend'}, host);
    const key2 = (cls, text) => { const s2 = el('span', {}, lg); el('i', {class: `plan-key ${cls}`}, s2); s2.append(document.createTextNode(text)); };
    if (panels.length) { const [half0, half1] = panelHalfLabels(o, v); key2('sun', half0); if (half1) key2('other', half1); }
    if (blocks.some(f => f.properties?.in_use !== false)) key2('on', 'Real plant (CEP9)');
    if (blocks.some(f => f.properties?.in_use === false)) key2('off', 'Separate system, not in CEP9 108 panels');
    if (ex.length) key2('existing', 'Panels already on the roof (not ours)');
    key2('outline', rings ? 'Roof sections' : 'Building outline');
  }
  // 13 Dec 2026 (Daria): one button hides / shows every panel on the map (partners, legend, scan card, range chips,
  // options card) and, on a computer screen, the floating info card on the right, so the 3D buildings can be seen
  // clearly. Key H does the same. The choice is kept for the next visit.
  function setPanelsHidden(hide) {
    document.body.classList.toggle('panels-hidden', hide);
    if (typeof syncViewPadding === 'function') syncViewPadding();     // the map takes the card's place
    const btn = $('panels-toggle');
    if (btn) {
      const label = hide ? 'Show the panels and the info card' : 'Hide the panels and the info card';
      btn.setAttribute('aria-pressed', String(hide));
      btn.setAttribute('aria-label', label);
      btn.title = label + ' (H)';
    }
    try { localStorage.setItem('rooftops-panels-hidden', hide ? '1' : '0'); } catch (e) { /* storage off: fine */ }
  }
  if ($('panels-toggle')) {
    let saved = false;
    try { saved = localStorage.getItem('rooftops-panels-hidden') === '1'; } catch (e) { saved = false; }
    setPanelsHidden(saved);
    $('panels-toggle').addEventListener('click', () => setPanelsHidden(!document.body.classList.contains('panels-hidden')));
    document.addEventListener('keydown', e => {
      if ((e.key === 'h' || e.key === 'H') && !e.ctrlKey && !e.metaKey && !e.altKey &&
          !/^(INPUT|TEXTAREA|SELECT)$/.test((e.target && e.target.tagName) || '') && !(e.target && e.target.isContentEditable))
        setPanelsHidden(!document.body.classList.contains('panels-hidden'));
    });
  }
  $('recenter').addEventListener('click', () => {
    if (!sceneView) return;
    if (current) flyTo(current.b); else goHome();
  });
  function initMap() {
    const showMapFallback = message => {
      const fallback = $('map-fallback');
      fallback.querySelector('span').textContent = message;
      fallback.hidden = false;
    };
    if (!window.require) { showMapFallback('The map service could not start. You can still explore the studied buildings on the right.'); return; }
    try {
      window.require(['esri/Map','esri/Basemap','esri/views/SceneView','esri/layers/SceneLayer','esri/layers/GraphicsLayer','esri/layers/VectorTileLayer','esri/layers/WMSLayer','esri/Graphic',
        'esri/geometry/Point','esri/geometry/Polyline','esri/geometry/Polygon','esri/geometry/geometryEngine','esri/core/reactiveUtils','esri/geometry/Multipoint'],
        (EsriMap,Basemap,SceneView,SceneLayer,GraphicsLayer,VectorTileLayer,WMSLayer,Graphic,Point,Polyline,Polygon,GeometryEngine,ReactiveUtils,Multipoint) => {
          geometryEngine = GeometryEngine; reactiveUtils = ReactiveUtils; MultipointClass = Multipoint;
          window.Graphic = Graphic; window.Point = Point; window.Polyline = Polyline; window.Polygon = Polygon;
          // 9 Dec 2026 (Daria): no raster street picture under the city any more (it looked pixelated, above all in the
          // tilted 3D view). The ground is drawn from vector tiles, sharp at every zoom.
          // 13 Dec 2026 (Daria): the ground is Barcelona City Council's own base map again, as on the first site (Old
          // Preview/website, config.js BASEMAP_STYLE): its blocks have the Eixample's cut corners (xamfrans) and it has
          // its own street names. Every colour in it is turned into grey (styleGround). If it does not load, the
          // Esri Light Gray Canvas ground with Esri's street names takes its place, also in greys.
          const esriGround = () => {
            const g = new VectorTileLayer({portalItem:{id:'291da5eab3a0412593b66d384379f89f'},title:'Ground (fallback): Esri Light Gray Canvas Base, in greys'});
            g.when(() => styleGround(g)).catch(error => console.warn('Ground layer could not load', error));
            const names = new VectorTileLayer({portalItem:{id:'1768e8369a214dfab4e2167d5c5f2454'},title:'Street names · Esri Light Gray Reference'});
            names.when(() => styleStreetNames(names)).catch(error => console.warn('Street names could not load', error));
            return new Basemap({baseLayers:[g],referenceLayers:[names],title:'Esri light grey, in greys'});
          };
          // 13 Dec 2026: the city's style is read first and drawn already in greys (greyStyleJson), so no colour is ever
          // shown (changing the colours after it loaded left its parks and areas in colour)
          map = new EsriMap({basemap:new Basemap({baseLayers:[],title:'Barcelona City Council base map, in greys'}),ground:'world-elevation'});
          map.ground.surfaceColor = GROUND_COLOR;
          greyVectorLayer(VectorTileLayer, BCN_BASEMAP_STYLE, 'Ground: Barcelona City Council base map, in greys')
            .then(layer => { map.basemap.baseLayers.add(layer); return layer.load(); })
            .catch(async error => {
              console.warn('Barcelona base map did not load; using Esri light grey', error);
              const item = id => `https://www.arcgis.com/sharing/rest/content/items/${id}/resources/styles/root.json`;
              try {     // Esri's ground and street names, also greyed before they are drawn
                const g = await greyVectorLayer(VectorTileLayer, item('291da5eab3a0412593b66d384379f89f'), 'Ground (fallback): Esri Light Gray Canvas Base, in greys');
                const names = await greyVectorLayer(VectorTileLayer, item('1768e8369a214dfab4e2167d5c5f2454'), 'Street names · Esri Light Gray Reference, in greys');
                names.when(() => styleStreetNames(names)).catch(() => {});
                map.basemap = new Basemap({baseLayers:[g],referenceLayers:[names],title:'Esri light grey, in greys'});
              } catch (error2) {
                map.basemap = esriGround();     // last resort: Esri's layers greyed after they load
              }
            });
          bcnBuildings = new SceneLayer({url:'https://geo.bcn.cat/agisserver/rest/services/Hosted/BCN_3DtoFeat/SceneServer/layers/0',
            title:'Barcelona municipal 3D buildings · query and height reference',popupEnabled:false,outFields:['bldgheight'],visible:false,
            renderer:cityRenderer()});
          osmBuildings = new SceneLayer({url:'https://basemaps3d.arcgis.com/arcgis/rest/services/OpenStreetMap3D_Buildings_v1/SceneServer/layers/0',
            title:'OpenStreetMap 3D buildings · Esri hosted scene',popupEnabled:false,outFields:['height'],visible:true});
          orthophotoLayer = new WMSLayer({url:'https://geoserveis.icgc.cat/servei/catalunya/orto-territorial/wms',
            title:'ICGC current territorial orthophoto · flat reference',sublayers:[{name:'ortofoto_color_vigent'}],visible:false});
          ownerGraphics = new GraphicsLayer({title:'Roof and PV overlays',elevationInfo:{mode:'relative-to-ground',offset:25}});
          sharingFootprints = new GraphicsLayer({title:'Cadastral participant footprints',elevationInfo:{mode:'relative-to-ground',offset:3}});
          sharingGraphics = new GraphicsLayer({title:'Proposed sharing links',elevationInfo:{mode:'relative-to-ground',offset:58}});
          // 9 Dec 2026: labels sit on the 3D buildings themselves (relative-to-scene: on the roof under them, placeLabels)
          sharingLabels = new GraphicsLayer({title:'Cadastral participant labels',elevationInfo:{mode:'relative-to-scene'}});
          investmentArcs = new GraphicsLayer({title:'Investment map partner arcs',elevationInfo:{mode:'relative-to-ground'}});
          buildingMarkers = new GraphicsLayer({title:'Studied buildings and candidates',elevationInfo:{mode:'on-the-ground'}});
          map.addMany([orthophotoLayer,bcnBuildings,osmBuildings,buildingMarkers,ownerGraphics,sharingFootprints,sharingGraphics,investmentArcs,sharingLabels]);
          bcnBuildings.when().catch(error => {
            console.error('Barcelona 3D building layer could not load', error);
            showMapFallback('Barcelona’s 3D buildings could not load. The street map and building list remain available.');
          });
          osmBuildings.when().catch(error => {
            console.error('OpenStreetMap 3D building layer could not load', error);
            showMapFallback('The OpenStreetMap 3D scene is unavailable. Switch to Barcelona buildings using the map control.');
          });
          orthophotoLayer.when().catch(error => console.error('ICGC orthophoto could not load', error));
          sceneView = new SceneView({container:'map',map,qualityProfile:'medium',
            camera:homeCamera,
            environment:{starsEnabled:false,atmosphereEnabled:false,background:{type:'color',color:LOOK.sky}}});
          // 14 Dec 2026: the map camera test (tests/map-camera.spec.js) reads the view; only with ?debug=camera
          if (new URLSearchParams(location.search).get('debug') === 'camera') window.__ownerView = sceneView;
          // 9 Dec 2026 (Daria): soft sun shadows under the grey buildings, so the 3D city is not so pale (default sun date)
          sceneView.environment.lighting.directShadowsEnabled = true;
          // 13 Dec 2026 (Daria): a late-afternoon sun (LOOK.sunDate) for soft, longer shadows that give the city depth
          try { sceneView.environment.lighting.date = new Date(LOOK.sunDate); } catch (e) { /* default sun */ }
          // the OpenStreetMap layer drew nothing (only its shadows) with the grey renderer given in its constructor while
          // hidden (ArcGIS 4.33, seen 9 Dec 2026); given once the layer is first shown, it draws
          sceneView.whenLayerView(osmBuildings).then(view => ReactiveUtils.whenOnce(() => !view.suspended))
            .then(() => { osmBuildings.renderer = cityRenderer(); }).catch(error => console.warn('OpenStreetMap buildings: grey renderer not set', error));
          // ArcGIS draws the first 8 groups only, its own 'default' and 'temporary' included (seen on 4.33), so those two
          // carry the guests' pink and the hovered row's yellow: with 7 groups added, the fifth partner was never drawn
          sceneView.highlights = [
            {name:'temporary',color:'#f5ca71',haloColor:'#173e34',haloOpacity:1,fillOpacity:0.85},    // a hovered row of "Partners found"
            {name:'sharing-host',color:HOST_PAINT,haloColor:'#5e0f19',haloOpacity:1,fillOpacity:0.72},
            // 9 Dec 2026 (Daria): a partner's building in the colour of its link, outlined in a darker shade of it (one
            // group per ARC_COLORS entry)
            ...ARC_COLORS.map((color, i) => ({name:`partner-${i}`,color,haloColor:shade(color, 0.55),haloOpacity:1,fillOpacity:0.7})),
            {name:'default',color:GUEST_PAINT,haloOpacity:0.98,fillOpacity:0.5},
          ];
          sceneView.when(() => {
            $('map-fallback').hidden = true;
            mapReady = true;
            // the logo stays until the home view's city is drawn (at most 8 s more); a building opened meanwhile ends it
            if (current) mapDrawn();
            else withTimeout(new Promise(r => setTimeout(r, 600)).then(() => ReactiveUtils.whenOnce(() => !sceneView.updating)), 8000, 'first view').catch(() => {}).then(mapDrawn);
            applyCitySource();
            for (const b of buildings) {
              if (!Number.isFinite(b.lat) || !Number.isFinite(b.lon)) continue;
              buildingMarkers.add(new Graphic({geometry:new Point({longitude:b.lon,latitude:b.lat}),
                // 8 Dec 2026: the worked examples (showcase) in the site's dark green, the rest in its gold (owner.css)
                symbol:{type:'simple-marker',style:'circle',color:siteColour(b.showcase ? '--site-green' : '--site-gold'),size:b.map?13:10,outline:{color:'#fff',width:2}},
                attributes:{buildingId:b.id,name:b.name},popupTemplate:{title:'{name}',content:b.showcase?'Full study (worked example)':b.map?'Screening only: rooftop estimate':'Screening candidate; roof analysis not yet available.'}}));
            }
            makeHomeDots();
            sceneView.watch('camera', updateHomeDots);
            sceneView.watch('stationary', updateHomeDots);
            sceneView.watch('size', updateHomeDots);
            sceneView.watch('scale', scheduleLabelScale);     // 13 Dec 2026: labels sized by the zoom
            // 13 Dec 2026 (Daria): the hide / show button sits in the map's own controls, top left, under the compass
            if ($('panels-toggle')) { sceneView.ui.add($('panels-toggle'), 'top-left'); $('panels-toggle').classList.add('in-esri-ui'); }
            // 13 Dec 2026: the floating info panel covers the right of the map; the view keeps that strip as padding
            syncViewPadding();
            window.addEventListener('resize', syncViewPadding);
            if (window.ResizeObserver && document.querySelector('.panel')) new ResizeObserver(syncViewPadding).observe(document.querySelector('.panel'));
            sceneView.on('click', event => {
              // home map: a click on an icon opens its building (10 Dec 2026; the 3D dots lie behind the buildings)
              const dot = current ? null : homeDotAt(event.x, event.y);
              if (dot) { event.stopPropagation(); select(dot); return; }     // no info popup over the map
              sceneView.hitTest(event).then(({results}) => {
                // a top partner on the Sharing map: drop it or add it back (7 Dec 2026)
                const partner = results.find(item => item.graphic?.attributes?.partnerId);
                if (partner && mapTab === 'sharing') { togglePartner(partner.graphic.attributes.partnerId); return; }   // Sharing tab only
                const hit = results.find(item => item.graphic?.attributes?.buildingId && buildings.some(b => b.id === item.graphic.attributes.buildingId));
                if (hit) { select(hit.graphic.attributes.buildingId); return; }
                // 13 Dec 2026: a click on a partner's 3D building also toggles it: any Barcelona 3D part of it (the parts its
                // highlight uses), else inside its footprint or within 30 m of its marker. On the close, tilted view a click
                // lands on a roof or wall away from the marker, and a removed partner has no link left to click
                if (mapTab !== 'sharing') return;
                const at = (results[0] && results[0].mapPoint) || event.mapPoint;
                const bcnHit = results.find(r => r.graphic && r.graphic.layer === bcnBuildings);
                const attrs = bcnHit && bcnHit.graphic.attributes || {};
                const oid = attrs[bcnBuildings.objectIdField] ?? attrs.objectid ?? attrs.OBJECTID;
                (Number.isFinite(oid) ? partnerOfBuilding(oid) : Promise.resolve(null)).then(id => {
                  const owner = id || (at ? partnerAt(at.longitude, at.latitude) : null);
                  if (owner && mapTab === 'sharing') togglePartner(owner);
                });
              });
            });
            if (current) {
              flyTo(current.b);
              drawMap();
              const activeTab = document.querySelector('[data-view][aria-selected="true"]')?.dataset.view;
              if (activeTab === 'sharing') { mapTab = 'sharing'; startRadar(radarCamera(current.b)); }
              if (activeTab === 'investment') mapTab = 'investment';
              if (activeTab === 'sharing' || activeTab === 'investment') drawSharingMap();
            } else goHome();
          }).catch(error => {
            console.error('Barcelona map view could not start', error);
            showMapFallback('The map could not start. You can still explore the studied buildings on the right.');
          });
        }, error => {
          console.error('ArcGIS map modules could not load', error);
          showMapFallback('The map service could not start. You can still explore the studied buildings on the right.');
        });
    } catch (e) {
      console.error('ArcGIS map initialization failed', e);
      showMapFallback('The map service could not start. You can still explore the studied buildings on the right.');
    }
  }

  // ---------- start ----------
  // ?tab=research&at=roi (ai-models.html and old links): the Research tab is gone (13 Dec 2026), so go to the page
  const startParams = new URLSearchParams(location.search);
  if (startParams.get('tab') === 'research') {
    location.replace('research.html' + (startParams.get('at') ? '#' + startParams.get('at') : ''));
    return;
  }
  Promise.all([loadJSON('data/buildings.json'), loadJSON('data/candidate_offices.json').catch(() => ({buildings:[]}))]).then(([d, candidates]) => {
    const studied = new Set(d.buildings.map(b => b.id));
    buildings = d.buildings.concat(candidates.buildings.filter(b => !studied.has(b.id)));
    renderList();
    if (window.require) initMap();
    else {
      const s = $('arcgis-script');
      s.addEventListener('load', initMap, {once: true});
      s.addEventListener('error', () => { $('map-fallback').hidden = false; $('map-fallback').querySelector('span').textContent = 'The map service could not start. You can still explore the studied buildings on the right.'; }, {once: true});
      window.setTimeout(() => { if (!window.require) { $('map-fallback').hidden = false; $('map-fallback').querySelector('span').textContent = 'The map service could not start. You can still explore the studied buildings on the right.'; } }, 8000);
    }
    // deep links: ?building=cep9&tab=sharing (and &scenario=low for a case with demand scenarios)
    const params = new URLSearchParams(location.search);
    const wanted = params.get('building');
    if (wanted) select(wanted).then(() => {
      if (params.get('scenario')) setScenario(params.get('scenario'));
      if (['roof', 'spare', 'sharing', 'investment'].includes(params.get('tab'))) showView(params.get('tab'));
    });
  }).catch(() => {
    $('building-list').textContent = 'The list of studied buildings could not be loaded. Open the page through a web server (see README).';
  });
})();

// 14 Dec 2026 (phone, width 500 px or less): the map is only about 265 px tall there, so the cards that float on it
// (the neighbour scan's panel, "Where could the value go?" and the map's legend / partners dock) are moved into
// #map-under-slot, right under the map, and moved back when the screen is wider. Same idea as #spare-stage-slot.
(function () {
  const PHONE = window.matchMedia('(max-width: 500px)');
  const slot = document.getElementById('map-under-slot');
  const stage = document.querySelector('.map-stage');
  if (!slot || !stage) return;
  const homes = new Map();      // moved node -> the comment left where it was
  function park(node) {
    if (!node || node.parentElement === slot) return;
    const mark = document.createComment('phone: ' + (node.id || node.className));
    node.before(mark);
    homes.set(node, mark);
    slot.append(node);
  }
  function unpark(node, mark) {
    if (mark.isConnected) mark.replaceWith(node); else node.remove();     // its overlay is gone: so is it
    homes.delete(node);
  }
  function arrange() {
    if (PHONE.matches) {
      park(document.getElementById('map-dock'));
      park(document.getElementById('map-investment'));
      stage.querySelectorAll('.radar-overlay .radar-panel').forEach(park);
      for (const [node, mark] of [...homes]) if (!mark.isConnected) { node.remove(); homes.delete(node); }
    } else {
      for (const [node, mark] of [...homes]) unpark(node, mark);
    }
  }
  PHONE.addEventListener('change', arrange);
  new MutationObserver(arrange).observe(stage, {childList: true, subtree: true});
  arrange();
})();
