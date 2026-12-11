// One icon per building type, used everywhere (10 Dec 2026, round 2): the home map and its key, the building list, the
// Sharing tab's cards and the "Partners found" panel on the map. Filled glyphs in the text colour (currentColor) on a
// 24 x 24 grid. Loaded before owner.js.
(function () {
  const TYPES = {
    school: ['School', 'M12 2.8.6 9 12 15.200l9.200-5v7h2.200V9z M4.800 14v4.300c0 1.600 3.200 3.200 7.200 3.200s7.200-1.600 7.200-3.200V14L12 17.900z'],
    office: ['Office', 'M4.500 1.500h15v21h-15z M7.600 4.700v3h3.100v-3z M13.300 4.700v3h3.100v-3z M7.600 10.200v3h3.100v-3z M13.300 10.200v3h3.100v-3z M10 16.300v6.200h4v-6.200z'],
    housing: ['Housing', 'M12 2 .8 12.200h3.400v9.800h15.600v-9.800h3.400z M9.800 14.500h4.400v7.500H9.800z'],
    fire: ['Fire station', 'M12.700.8c.6 4.700 7 7.300 7 14.200a7.700 7.700 0 0 1-15.400 0c0-3.300 1.800-5.400 3.100-7.100.5 2 1.400 3 2.600 3.500C9.900 7.500 10.300 3.900 12.700.8z'],
    other: ['Other', 'M12 1a8 8 0 0 0-8 8c0 5.800 8 14 8 14s8-8.200 8-14a8 8 0 0 0-8-8z M12 5.800a3.200 3.200 0 1 0 0 6.400 3.200 3.200 0 0 0 0-6.400z'],
  };
  // a building's type from its kind, use type or name; any other type is "other"
  const of = kind => /fire|bombers/i.test(kind) ? 'fire' : /school|escola|institut/i.test(kind) ? 'school' : /office/i.test(kind) ? 'office'
    : /housing|homes?\b|residential/i.test(kind) ? 'housing' : 'other';
  const svg = key => `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="currentColor" fill-rule="evenodd" aria-hidden="true"><path d="${TYPES[key][1]}"/></svg>`;
  window.TypeIcons = {TYPES, of, svg};
})();
