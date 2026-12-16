"""Research view visual structure and existing data-driven controls."""
import functools
import http.server
import json
import threading
from pathlib import Path
from playwright.sync_api import expect, sync_playwright

WEB = Path(__file__).resolve().parents[1]
# 8 Dec 2026: the sharing result each ROI route must match (kWh used by the buildings), tolerance 1 %
ROI_REFERENCE = {"legal": ("agreed", "used_kwh"), "legal_fee0": ("agreed", "used_kwh"),
                 "legal_hourly": ("agreed_hourly", "used_kwh"),
                 "wired": ("sharing.typical.without", "used_by_buildings_kwh")}


def roi_allocation_pairs(data):
    """[(route, ROI kWh, sharing kWh, ok)] worked out here from the raw fields, not from step 09's check."""
    out = []
    for route, r in (data.get("roi") or {}).items():
        path, key = ROI_REFERENCE.get(route, ("", ""))
        ref = data
        for p in path.split("."):
            ref = ref.get(p) if isinstance(ref, dict) else None
        want = ref.get(key) if isinstance(ref, dict) else None
        got = (r.get("sharing_kwh") or {}).get("used_by_buildings_kwh")
        ok = got is not None and bool(want) and abs(got - want) / want <= 0.01
        print(f"ROI allocation {route}: ROI uses {got} kWh, {path}.{key} = {want} kWh -> {'OK' if ok else 'MISMATCH'}")
        out.append((route, got, want, ok))
    return out


def check_ai_city(page, width):
    """16 Dec 2026: the "City Wide Model Research" section, drawn from data/ai_research.json."""
    expect(page.locator('#ai-city-body')).to_be_visible()
    ids = page.evaluate("[...document.querySelectorAll('main section[id]')].map(s => s.id)")
    assert ids[ids.index('ai-city') - 1] == 'ai-models' and ids[ids.index('ai-city') + 1] == 'sources', ids
    assert page.locator('#ai-city .card h3').all_inner_texts()[:3] == [
        'What is the model?', 'What is a gradient-boosted model?', 'System architecture: where the AI sits']
    rail = page.locator('#steps li a')
    expect(rail).to_have_count(9)
    expect(rail.nth(7)).to_have_text('7City Wide Model Research')
    expect(page.locator('#sources .eyebrow').first).to_have_text('8 - Sources')
    for value in ('21-29 min → 1.5 s', '24 buildings · 1,494 runs', '26,500', '93%', '3,949'):
        expect(page.locator('#ai-city-stats .stat .value', has_text=value)).to_have_count(1)
    assert page.evaluate("[...document.querySelectorAll('#ai-city [data-ai]')].every(n => n.textContent)")
    # accuracy toggle
    expect(page.locator('#ac-bars .benchmark-row')).to_have_count(5)
    bars = page.locator('#ac-bars').inner_text()
    page.locator('#ac-check button').nth(1).click()
    assert page.locator('#ac-bars').inner_text() != bars
    expect(page.locator('#ac-per-building .ac-brow:not(.ac-bhead)')).to_have_count(24)
    expect(page.locator('#ac-per-building .ac-brow.weak')).to_have_count(3)
    # learning curve: 5 lines, and the toggle redraws them
    lines = "[...document.querySelectorAll('#ac-curve path.ac-line')].map(p => p.getAttribute('d'))"
    base = page.evaluate(lines)
    page.get_by_role('button', name='With 3 sharing inputs').click()
    sharing = page.evaluate(lines)
    assert len(base) == len(sharing) == 5 and all(a != b for a, b in zip(base, sharing))
    page.locator('#ac-imp-seg button').nth(2).click()
    expect(page.locator('#ac-imp .benchmark-label').first).to_have_text("neighbours' yearly demand")
    for value in ('74.0%', '80.6%', '40.8%', '79.7%', '58.3%', '79.6%', '53.4%', '79.8%'):
        expect(page.locator('#ac-cover b', has_text=value)).to_have_count(1)
    expect(page.locator('#ac-ab .ac-split .ac-a')).to_have_text('1,716')
    expect(page.locator('#ac-ab .ac-split .ac-b')).to_have_text('2,233')
    expect(page.locator('#ac-check-table td', has_text='none (no neighbours)')).to_have_count(2)
    expect(page.get_by_role('link', name='Open the AI beta map')).to_have_attribute('href', 'ai-beta.html')
    page.locator('#steps a[href="#ai-city"]').click()
    expect(page.locator('#steps a[href="#ai-city"]')).to_have_class('on')
    for summary in page.locator('#ai-city details summary').all():
        summary.click()
    assert page.evaluate('document.documentElement.scrollWidth') <= width


def main():
    data = json.loads((WEB / "data" / "site_data.json").read_text(encoding="utf-8"))
    pairs = roi_allocation_pairs(data)
    checked = bool(data.get("roi_allocation_verified")) and bool(pairs) and all(p[3] for p in pairs)
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(WEB))
    # the research card loads 10 files at once: Python's default queue of 5 refuses some on Windows
    server = type('Server', (http.server.ThreadingHTTPServer,), {'request_queue_size': 64})(('127.0.0.1', 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(channel='chrome', headless=True)
            for viewport in ({'width': 1440, 'height': 900}, {'width': 390, 'height': 844}):
                page = browser.new_page(viewport=viewport)
                errors = []
                page.on('pageerror', lambda error: errors.append(str(error)))
                # the aborted external requests below log their own console error: only the page's own count
                page.on('console', lambda m: errors.append(m.text) if m.type == 'error' and 'ERR_FAILED' not in m.text else None)
                # External fonts and map tiles are optional to the research content.
                page.route('https://**/*', lambda route: route.abort())
                page.goto(f'http://127.0.0.1:{server.server_port}/research.html', wait_until='domcontentloaded')
                expect(page.get_by_role('heading', name='Is this roof a good solar investment?')).to_be_visible()
                expect(page.locator('#hero-stats .stat').first).to_be_visible()
                expect(page.get_by_role('link', name='Owner view')).to_have_attribute('href', './')
                page.locator('#steps a[href="#roof"]').click()
                expect(page.locator('#roof h2')).to_be_visible()
                expect(page.locator('#layoutpick button').first).to_be_visible()
                page.locator('#steps a[href="#surplus"]').click()
                expect(page.locator('#production-daypick button')).to_have_count(3)
                expect(page.locator('#production-demand-chart svg')).to_be_visible()
                page.locator('#synthetic-replay').scroll_into_view_if_needed()   # no longer in the step list
                expect(page.get_by_text('Repeated-year demonstration · not a real-world prediction')).to_be_visible()
                expect(page.locator('#experiment-options button')).to_have_count(3)
                expect(page.locator('#experiment-status')).to_have_text('Showing the base synthetic demand scenario.')
                base_value = page.locator('#experiment-host').inner_text()
                page.get_by_role('button', name='Low demand', exact=True).click()
                expect(page.locator('#experiment-status')).to_have_text('Showing the low synthetic demand scenario.')
                assert page.locator('#experiment-host').inner_text() != base_value
                page.get_by_text('Explore the hypothetical financial comparison').click()
                expect(page.locator('#experiment-host-npv')).to_be_visible()
                page.locator('#roi').scroll_into_view_if_needed()
                if checked:   # 8 Dec 2026: the caution goes once the ROI kWh match the sharing results
                    expect(page.locator('#roi .research-caution')).to_have_text(
                        f"Allocation checked against the sharing results on {data['meta']['generated']}.")
                else:
                    expect(page.get_by_text('Historical model output · review required')).to_be_visible()
                expect(page.locator('#roi-card')).to_be_visible()   # shown directly since the 3 Dec UI update
                assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
                assert not errors, errors
                page.locator('#steps a[href="#ai-models"]').click()
                expect(page.locator('#ai-models')).to_be_visible()
                expect(page.get_by_role('heading', name='Hourly building demand')).to_be_visible()
                expect(page.get_by_text('They were not trained on meters from these buildings.', exact=False)).to_be_visible()   # 13 Dec 2026
                check_ai_city(page, viewport['width'])
                assert not errors, errors
                assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
                page.close()
            page = browser.new_page()
            page.route('https://**/*', lambda route: route.abort())
            page.route('**/data/research_experiment.json', lambda route: route.abort())
            page.goto(f'http://127.0.0.1:{server.server_port}/research.html', wait_until='domcontentloaded')
            expect(page.locator('#experiment-status')).to_contain_text('Research results are unavailable')
            assert page.locator('#experiment-results').is_hidden()
            page.close()
            page = browser.new_page()
            page.route('https://**/*', lambda route: route.abort())
            page.route('**/data/ai_research.json', lambda route: route.abort())
            page.goto(f'http://127.0.0.1:{server.server_port}/research.html', wait_until='domcontentloaded')
            expect(page.locator('#ai-city-status')).to_have_text('The AI research data is unavailable.')
            assert page.locator('#ai-city-body').is_hidden()
            page.close()
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
    print('Research view: desktop and mobile passed')
    bad = [p[0] for p in pairs if not p[3]]
    if bad:   # the banner is right to stay, but the ROI and sharing kWh must agree (8 Dec 2026)
        raise SystemExit(f'ROI allocation check failed for {bad}: the review-required caution stays')


if __name__ == '__main__':
    main()
