"""Exercise web2 on desktop and mobile, including an offline map fallback."""
import threading
from playwright.sync_api import expect, sync_playwright
from ui.server import make_server


def main():
    server = make_server(0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel='chrome', headless=True)
            for viewport in ({'width': 1440, 'height': 900}, {'width': 390, 'height': 844}):
                page = browser.new_page(viewport=viewport)
                errors = []
                page.on('pageerror', lambda error: errors.append(str(error)))
                # External map resources may be unavailable; the owner journey
                # and data must still work without inventing a map.
                page.route('https://**/*', lambda route: route.abort())
                page.goto(f'http://127.0.0.1:{server.server_port}/web2', wait_until='domcontentloaded')
                assert page.get_by_role('heading', name='What could your roof make possible?').is_visible()
                expect(page.locator('#map-fallback')).to_be_visible(timeout=10000)
                page.get_by_label('START WITH YOUR BUILDING').fill('unknown address')
                assert page.locator('#no-results').is_visible() and page.locator('#select-a160').is_hidden()
                page.get_by_label('START WITH YOUR BUILDING').fill('almogavers')
                page.locator('#select-a160').click()
                expect(page.locator('#capacity')).to_have_text('1.26')
                assert page.locator('#panels').inner_text() == '3'
                assert 'excludes existing' in page.locator('#capacity-foot').inner_text()
                page.get_by_role('tab', name='Sharing').click()
                assert page.get_by_text('Sharing analysis is in progress').is_visible()
                expect(page.locator('#neighbour-list')).to_contain_text('ITAEB')
                expect(page.locator('#neighbour-list')).to_contain_text('Municipal housing')
                expect(page.locator('#neighbour-list')).to_contain_text('NH Barcelona Diagonal Poblenou')
                assert page.get_by_text('These are research candidates', exact=False).is_visible()
                page.get_by_role('tab', name='Sharing').press('ArrowRight')
                assert page.get_by_text('Investment estimate coming later').is_visible()
                page.get_by_text('What could I explore next?').click()
                assert page.get_by_role('link', name='Explore PVGIS solar tools').is_visible()
                page.get_by_role('button', name='Change building').click()
                assert page.locator('#welcome').is_visible()
                assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
                assert not errors, errors
                page.close()
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
    print('Web2 owner journey: desktop and mobile passed')


if __name__ == '__main__':
    main()
