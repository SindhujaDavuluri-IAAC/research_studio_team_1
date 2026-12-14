// Phone layout check (14 Dec 2026, UI/ux-phone-14dec-log.md).
// Opens every page at iPhone 13 size (390 x 844) and at 360 x 740, waits 5 s, then checks:
//   (a) the page does not scroll sideways,
//   (b) no two visible leaf text elements overlap by more than 3 px in both directions,
//   (c) no chart (svg) text is drawn under 9 px tall.
// Run from UI/ with a local server on port 8000 (py -m http.server 8000):
//   npx playwright test tests/phone-overlap.spec.js --trace off
// Screenshots go to tests/phone-shots/ (git-ignored).
const { test, expect, devices } = require('@playwright/test');

const BASE = process.env.PHONE_BASE || 'http://localhost:8000/';
const PAGES = [
  ['index', 'index.html'],
  ['cep9_roof', 'index.html?building=cep9&tab=roof'],
  ['cep9_spare', 'index.html?building=cep9&tab=spare'],
  ['cep9_sharing', 'index.html?building=cep9&tab=sharing'],
  ['cep9_investment', 'index.html?building=cep9&tab=investment'],
  ['a160_investment', 'index.html?building=a160&tab=investment'],
  ['research', 'research.html'],
  ['ai-beta', 'ai-beta.html'],
];
const SIZES = [
  ['390', { ...devices['iPhone 13'] }],
  ['360', { ...devices['iPhone 13'], viewport: { width: 360, height: 740 } }],
];

const CHECKS = () => {
    const hiddenBy = (e) => { for (let a = e; a; a = a.parentElement) {
        if (a.getAttribute && a.getAttribute('aria-hidden') === 'true') return true;
        if (a.tagName === 'DETAILS' && !a.open && !(e.closest('summary') && e.closest('summary').parentElement === a)) return true;
        const cs = getComputedStyle(a); if (cs.display === 'none' || cs.visibility === 'hidden' || +cs.opacity === 0) return true; }
      return false; };
    // a text box clipped by every overflow-clipping ancestor (null if nothing is left)
    const clip = (e, r) => { let L = r.left, T = r.top, R = r.right, B = r.bottom;
      for (let a = e; a && a !== document.documentElement; a = a.parentElement) { const cs = getComputedStyle(a);
        if (cs.overflowX !== 'visible' || cs.overflowY !== 'visible') { const q = a.getBoundingClientRect();
          if (cs.overflowX !== 'visible') { L = Math.max(L, q.left); R = Math.min(R, q.right); }
          if (cs.overflowY !== 'visible') { T = Math.max(T, q.top); B = Math.min(B, q.bottom); } }
        if (cs.position === 'fixed') break; }
      return R - L > 0.5 && B - T > 0.5 ? { left: L, top: T, right: R, bottom: B } : null; };
    const leaves = [];
    for (const e of document.querySelectorAll('body *')) {
      if ((e.closest('svg') && e.tagName.toLowerCase() !== 'text' && e.tagName.toLowerCase() !== 'tspan') || ['SCRIPT', 'STYLE', 'NOSCRIPT', 'OPTION', 'DATALIST'].includes(e.tagName)) continue;
      if (![...e.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim())) continue;
      if (hiddenBy(e)) continue;
      const rects = [];
      for (const n of e.childNodes) if (n.nodeType === 3 && n.textContent.trim()) { const rg = document.createRange(); rg.selectNodeContents(n);
        for (const r of rg.getClientRects()) if (r.width && r.height) { const c = clip(e, r); if (c) rects.push(c); } }
      if (!rects.length) continue;
      leaves.push({ e, rects, label: (e.id ? '#' + e.id : e.tagName.toLowerCase() + (typeof e.className === 'string' && e.className ? '.' + e.className.split(' ')[0] : '')) + ' "' + e.textContent.trim().slice(0, 28) + '"' });
    }
    const overlaps = [];
    for (let i = 0; i < leaves.length; i++) for (let j = i + 1; j < leaves.length; j++) {
      const A = leaves[i], B = leaves[j];
      if (A.e.contains(B.e) || B.e.contains(A.e)) continue;
      let hit = null;
      for (const a of A.rects) for (const c of B.rects) {
        const ox = Math.min(a.right, c.right) - Math.max(a.left, c.left), oy = Math.min(a.bottom, c.bottom) - Math.max(a.top, c.top);
        if (ox > 3 && oy > 3) hit = [Math.round(ox), Math.round(oy), Math.round(a.top + scrollY)];
      }
      if (hit) overlaps.push(A.label + ' x ' + B.label + ' ' + hit.join('/'));
    }
    const tiny = [];
    for (const t of document.querySelectorAll('svg text')) { if (hiddenBy(t) || !t.textContent.trim()) continue; const r = t.getBoundingClientRect();
      if (r.width && r.height && r.height < 9) tiny.push((t.closest('svg').id || t.closest('svg').getAttribute('class') || 'svg') + ' "' + t.textContent.trim().slice(0, 12) + '" ' + r.height.toFixed(1) + 'px'); }
    return { scrollW: document.documentElement.scrollWidth, innerW: innerWidth, overlaps, tiny };
  };

for (const [sizeName, device] of SIZES) {
  test.describe(`phone ${sizeName} px`, () => {
    const { defaultBrowserType, ...opts } = device; test.use(opts);
    for (const [name, path] of PAGES) {
      test(`${name} at ${sizeName} px`, async ({ page }) => {
        await page.goto(BASE + path);
        await page.waitForTimeout(5000);
        await page.screenshot({ path: `tests/phone-shots/${name}_${sizeName}.png`, fullPage: true });
        const r = await page.evaluate(CHECKS);
        expect(r.scrollW, 'page scrolls sideways').toBeLessThanOrEqual(r.innerW);
        expect(r.overlaps, 'overlapping text').toEqual([]);
        expect(r.tiny, 'chart text under 9 px').toEqual([]);
      });
    }
  });
}
