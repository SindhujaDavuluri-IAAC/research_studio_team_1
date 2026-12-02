"""Verify single-workspace interactions and real A160 data on desktop/mobile."""
import threading
from playwright.sync_api import sync_playwright
from ui.server import make_server


def main():
    server = make_server(0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(channel='chrome', headless=True)
            for viewport in ({'width': 1440, 'height': 1000}, {'width': 390, 'height': 844}):
                page = browser.new_page(viewport=viewport)
                errors = []
                page.on('pageerror', lambda error: errors.append(str(error)))
                page.goto(f'http://127.0.0.1:{server.server_port}', wait_until='networkidle')
                assert page.get_by_role('heading', name='What could your roof do?').is_visible()
                assert page.locator('#capacity').inner_text() == '110.88'
                assert page.locator('#roof-map-focus path').count() > 1
                page.locator('#assessment').select_option('additional')
                page.wait_for_function("document.querySelector('#capacity').textContent === '1.26'")
                assert 'additional' in page.locator('#capacity-description').inner_text()
                page.get_by_role('tab', name='Energy use').click()
                assert page.locator('#topic-energy').is_visible() and page.locator('#topic-roof').is_hidden()
                page.get_by_role('tab', name='Energy use').press('ArrowRight')
                assert page.locator('#topic-sharing').is_visible()
                page.get_by_role('tab', name='Investment').click()
                assert page.get_by_text('No recommendation yet.').is_visible()
                page.get_by_role('button', name='Find another address').click()
                assert page.get_by_label('Search a Barcelona address').is_visible()
                assert not errors, errors
                page.close()
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
    print('Single-workspace interface: desktop and mobile passed')


if __name__ == '__main__':
    main()
