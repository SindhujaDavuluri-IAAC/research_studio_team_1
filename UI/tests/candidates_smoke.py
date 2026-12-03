"""Owner interface checks for studied roofs and unassessed candidates."""
import functools
import http.server
import threading
from pathlib import Path
from playwright.sync_api import expect, sync_playwright

WEB = Path(__file__).resolve().parents[1]


def main():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(WEB))
    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(channel='chrome', headless=True)
            for viewport in ({'width': 1440, 'height': 900}, {'width': 390, 'height': 844}):
                page = browser.new_page(viewport=viewport)
                errors = []
                page.on('pageerror', lambda error: errors.append(str(error)))
                page.route('https://**/*', lambda route: route.abort())
                page.goto(f'http://127.0.0.1:{server.server_port}/', wait_until='domcontentloaded')
                expect(page.locator('#building-list button')).to_have_count(10)
                page.get_by_label('START WITH A BUILDING').fill('Sancho')
                page.locator('[data-id="sa65"]').click()
                expect(page.get_by_text('Roof potential is not yet available')).to_be_visible()
                expect(page.get_by_text('Map position is an approximate')).to_be_visible()
                assert page.locator('#roof-ready').is_hidden()
                page.get_by_role('tab', name='Investment').click()
                expect(page.get_by_text('Investment not worked out for this building yet')).to_be_visible()
                page.get_by_role('button', name='Change building').click()
                page.get_by_label('START WITH A BUILDING').fill('ATRIUM')
                page.locator('[data-id="atrium_22"]').click()
                expect(page.get_by_text('Four office buildings · 31,337 m²')).to_be_visible()
                page.get_by_role('button', name='Change building').click()
                page.get_by_label('START WITH A BUILDING').fill('Pallars 180')
                expect(page.locator('[data-id="p180"]')).to_have_count(1)   # full building, no duplicate candidate pin
                page.locator('[data-id="p180"]').click()
                expect(page.locator('#kwp-foot')).to_contain_text('panels')
                assert page.locator('#roof-pending').is_hidden()
                expect(page.get_by_text('screening estimate: synthetic demand, hypothetical panels, not measured').first).to_be_attached()
                page.locator('#seg-roof button[data-roof="empty"]').click()
                expect(page.locator('#roof-empty-note')).to_be_visible()
                page.locator('#seg-roof button[data-roof="free"]').click()
                page.get_by_role('tab', name='Investment').click()
                expect(page.locator('#invest-full')).to_be_visible()
                expect(page.locator('#i-npv')).not_to_have_text('—')
                page.get_by_role('tab', name='Roof potential').click()
                page.get_by_role('button', name='Change building').click()
                page.get_by_label('START WITH A BUILDING').fill('A160')
                page.locator('[data-id="a160"]').click()
                expect(page.locator('#kwp-foot')).to_contain_text('panels')
                assert page.locator('#roof-pending').is_hidden()
                page.get_by_role('button', name='Change building').click()
                page.get_by_label('START WITH A BUILDING').fill('Quatre Cantons')
                page.locator('[data-id="cep9"]').click()
                page.get_by_role('tab', name='Investment').click()
                expect(page.locator('#invest-full')).to_be_visible()
                expect(page.locator('#i-npv')).not_to_have_text('—')
                assert not errors, errors
                assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
                page.close()
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
    print('Candidate selection: desktop and mobile passed')


if __name__ == '__main__':
    main()
