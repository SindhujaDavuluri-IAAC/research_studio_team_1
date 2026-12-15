// "Compare the layouts" over the map (15 Dec 2026, owner.js expandLayouts).
// Investment tab: Expand moves the chart into the pop-out with the "Partners found" switches beside it; a switch
// redraws the chart at once; closing puts both back.
// Run from UI/ with a local server on port 8000 (py -m http.server 8000):
//   npx playwright test tests/layout-expand.spec.js --trace off
const { test, expect, devices } = require('@playwright/test');

const BASE = process.env.LAYOUT_BASE || 'http://localhost:8000/';
const BUILDING = 'esc_pereiv';                     // Escola Pere IV: 5 partners that can be switched on and off
const phone = (() => { const { defaultBrowserType, ...o } = devices['iPhone 13']; return o; })();

const chart = page => page.evaluate(() => document.querySelector('#lc-chart svg').outerHTML);
const inPanel = page => page.evaluate(() => !!document.querySelector('#view-investment #layout-compare') && !document.getElementById('lc-placeholder'));

for (const [label, opts] of [['desktop', { viewport: { width: 1440, height: 900 } }], ['phone', phone]]) {
  test.describe(`layout chart pop-out, ${label}`, () => {
    test.use(opts);
    test('opens, follows the partner switches and closes', async ({ page }) => {
      test.setTimeout(120000);
      const errors = [];
      page.on('pageerror', e => errors.push(String(e)));
      await page.goto(`${BASE}index.html?building=${BUILDING}&tab=investment`);
      await page.waitForSelector('#lc-chart svg', { timeout: 60000 });
      const width = await page.evaluate(() => document.getElementById('lc-chart').clientWidth);

      await page.click('#lc-expand');
      await expect(page.locator('#lc-pop')).toBeVisible();
      await expect(page.locator('#lc-pop-close')).toBeFocused();
      await expect(page.locator('#lc-pop-chart #lc-chart svg')).toBeVisible();
      await expect(page.locator('#lc-pop-partners [data-partner-toggle]').first()).toBeVisible();

      const before = await chart(page);
      const id = await page.getAttribute('#lc-pop-partners [data-partner-toggle]:not([disabled])', 'data-partner-toggle');
      await page.evaluate(x => window.OwnerPartners.toggle(x), id);
      expect(await chart(page)).not.toBe(before);
      await expect(page.locator('#lc-pop')).toBeVisible();
      await page.evaluate(x => window.OwnerPartners.toggle(x), id);
      expect(await chart(page)).toBe(before);

      await page.click('#lc-pop-close');
      await expect(page.locator('#lc-pop')).toBeHidden();
      await expect(page.locator('#lc-expand')).toBeFocused();
      expect(await inPanel(page)).toBe(true);
      expect(await page.evaluate(() => document.getElementById('lc-chart').clientWidth)).toBe(width);

      await page.click('#lc-expand');
      await page.keyboard.press('Escape');
      expect(await inPanel(page)).toBe(true);
      expect(errors).toEqual([]);
    });
  });
}
