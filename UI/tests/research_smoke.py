"""Research view visual structure and existing data-driven controls."""
import functools
import http.server
import threading
from pathlib import Path
from playwright.sync_api import expect, sync_playwright

WEB = Path(__file__).resolve().parents[1]


def main():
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
                expect(page.get_by_text('Historical model output · review required')).to_be_visible()
                expect(page.locator('#roi-card')).to_be_visible()   # shown directly since the 3 Dec UI update
                assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
                assert not errors, errors
                page.locator('#steps a[href="#ai-models"]').click()
                expect(page.locator('#ai-models')).to_be_visible()
                expect(page.get_by_role('heading', name='Hourly building demand')).to_be_visible()
                expect(page.get_by_text('There is no neural network in the current pipeline.', exact=False)).to_be_visible()
                assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
                page.close()
            page = browser.new_page()
            page.route('https://**/*', lambda route: route.abort())
            page.route('**/data/research_experiment.json', lambda route: route.abort())
            page.goto(f'http://127.0.0.1:{server.server_port}/research.html', wait_until='domcontentloaded')
            expect(page.locator('#experiment-status')).to_contain_text('Research results are unavailable')
            assert page.locator('#experiment-results').is_hidden()
            page.close()
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
    print('Research view: desktop and mobile passed')


if __name__ == '__main__':
    main()
