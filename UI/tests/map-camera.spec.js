// Map camera check (14 Dec 2026, UI/map-camera-tabs-14dec-log.md).
// Opens a building on Roof potential, clicks the tabs in a fixed order and, after each one, checks that the host point
// is inside the visible map (desktop: left of the floating card, phone: the whole map) and that Roof potential is a
// close view (camera under 300 m). Energy to spare hides the 3D map, so there is nothing to check on it.
// Needs ?debug=camera, which makes owner.js expose the view as window.__ownerView.
// Run from UI/ with a local server on port 8000 (py -m http.server 8000):
//   npx playwright test tests/map-camera.spec.js --trace off
const { test, expect, devices } = require('@playwright/test');

const BASE = process.env.CAMERA_BASE || 'http://localhost:8000/';
const BUILDINGS = ['cep9', 'a160'];
const ORDER = ['sharing', 'investment', 'roof', 'investment', 'sharing', 'roof', 'spare', 'investment'];

async function hostPoint(page, id) {
  const res = await page.request.get(BASE + 'data/buildings.json');
  const data = await res.json();
  const list = Array.isArray(data) ? data : data.buildings;
  const b = list.find(x => x.id === id);
  return { lon: b.lon, lat: b.lat };
}

async function settle(page, tab) {
  // the camera has stopped, then 1 s more; up to 20 s
  await page.waitForFunction(() => window.__ownerView && window.__ownerView.stationary, null, { timeout: 20000 });
  await page.waitForTimeout(1000);
  if (tab === 'sharing') {
    // the radar scan, then the close camera after it
    await page.waitForFunction(() => !(window.SharingRadar && window.SharingRadar.scanning()), null, { timeout: 20000 });
    await page.waitForTimeout(500);
    await page.waitForFunction(() => window.__ownerView.stationary, null, { timeout: 20000 });
    await page.waitForTimeout(1000);
  }
}

function where(phone) {
  return ({ lon, lat, phone }) => {
    const v = window.__ownerView;
    const s = v.toScreen(new window.Point({ longitude: lon, latitude: lat, spatialReference: { wkid: 4326 } }));
    const right = phone ? v.width : v.width - ((v.padding && v.padding.right) || 0);
    return { x: s ? s.x : null, y: s ? s.y : null, right, height: v.height, z: v.camera.position.z };
  };
}

for (const [label, opts] of [
  ['desktop', { viewport: { width: 1440, height: 900 } }],
  ['phone', (() => { const { defaultBrowserType, ...o } = devices['iPhone 13']; return o; })()],
]) {
  test.describe(`map camera, ${label}`, () => {
    test.use(opts);
    for (const id of BUILDINGS) {
      test(`${id}: host on the map after every tab change`, async ({ page }) => {
        test.setTimeout(240000);
        const host = await hostPoint(page, id);
        await page.goto(`${BASE}index.html?building=${id}&tab=roof&debug=camera`);
        await page.waitForFunction(() => window.__ownerView && window.__ownerView.ready, null, { timeout: 30000 });
        await settle(page, 'roof');
        for (const tab of ORDER) {
          await page.click(`#tab-${tab}`);
          await settle(page, tab);
          if (tab === 'spare') continue;          // the 3D map is hidden on this tab
          const p = await page.evaluate(where(label === 'phone'), { ...host, phone: label === 'phone' });
          expect(p.x, `${id} ${tab}: host x`).not.toBeNull();
          expect(p.x, `${id} ${tab}: host x`).toBeGreaterThanOrEqual(0);
          expect(p.x, `${id} ${tab}: host x`).toBeLessThanOrEqual(p.right);
          expect(p.y, `${id} ${tab}: host y`).toBeGreaterThanOrEqual(0);
          expect(p.y, `${id} ${tab}: host y`).toBeLessThanOrEqual(p.height);
          if (tab === 'roof') expect(p.z, `${id} roof: camera height`).toBeLessThan(300);
        }
      });
    }
  });
}
