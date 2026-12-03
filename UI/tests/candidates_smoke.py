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
                # 2 development cases + 8 offices + 5 schools and sports centres (3 Dec 2026)
                expect(page.locator('#building-list button')).to_have_count(15)
                page.get_by_label('START WITH A BUILDING').fill('Pere IV')
                page.locator('[data-id="esc_pereiv"]').click()
                expect(page.locator('#kwp-foot')).to_contain_text('panels')
                page.get_by_role('button', name='Change building').click()
                # A100: stopped at step 02 (no roof in the LiDAR): candidate pin with its reason
                page.get_by_label('START WITH A BUILDING').fill('Almog')
                page.locator('[data-id="a100"]').click()
                expect(page.get_by_text('Roof potential is not yet available')).to_be_visible()
                expect(page.locator('#candidate-scale')).to_contain_text('Pending: no usable roof')
                assert page.locator('#roof-ready').is_hidden()
                page.get_by_role('tab', name='Investment').click()
                expect(page.locator('#invest-reason')).to_contain_text('Pending:')
                page.get_by_role('tab', name='Roof potential').click()
                # Incubadora: roof done, demand pending (no office floor in Catastro): the other tabs give the reason
                page.get_by_role('button', name='Change building').click()
                page.get_by_label('START WITH A BUILDING').fill('Incubadora')
                page.locator('[data-id="incubadora_165"]').click()
                expect(page.locator('#kwp-foot')).to_contain_text('panels')
                page.get_by_role('tab', name='Sharing').click()
                expect(page.locator('#sharing-reason')).to_contain_text('Catastro lists no office floor area')
                page.get_by_role('tab', name='Roof potential').click()
                # SA65: full building with no surplus: one line on the Sharing tab, A vs C on the Investment tab
                page.get_by_role('button', name='Change building').click()
                page.get_by_label('START WITH A BUILDING').fill('Sancho')
                page.locator('[data-id="sa65"]').click()
                expect(page.locator('#roof-note')).to_contain_text('Study assumption: the roof is treated as empty')
                page.get_by_role('tab', name='Sharing').click()
                expect(page.locator('#sharing-none-text')).to_contain_text('nothing is left to share')
                page.get_by_role('tab', name='Investment').click()
                expect(page.locator('#options')).to_contain_text('Add a battery')
                page.get_by_role('tab', name='Roof potential').click()
                # ATRIUM: four towers added into one roof result
                page.get_by_role('button', name='Change building').click()
                page.get_by_label('START WITH A BUILDING').fill('ATRIUM')
                page.locator('[data-id="atrium_22"]').click()
                expect(page.locator('#kwp-foot')).to_contain_text('panels')
                expect(page.locator('#roof-note')).to_contain_text('Terraces (not used)')
                # P180: full building, no duplicate pin, roof treated as empty (no switch)
                page.get_by_role('button', name='Change building').click()
                page.get_by_label('START WITH A BUILDING').fill('Pallars 180')
                expect(page.locator('[data-id="p180"]')).to_have_count(1)
                page.locator('[data-id="p180"]').click()
                expect(page.locator('#kwp-foot')).to_contain_text('180')
                assert page.locator('#roof-state-box').is_hidden()
                expect(page.get_by_text('screening estimate: synthetic demand, hypothetical panels, not measured').first).to_be_attached()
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
                expect(page.locator('#seg-conn button[aria-pressed="true"]')).to_have_text('Legal, no fee')   # CEP9 pays no fee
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
