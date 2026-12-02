"""Browser checks for the decision template; run with the UI test venv."""
import threading
from playwright.sync_api import sync_playwright
from ui.server import make_server


def main():
    server = make_server(0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(channel='chrome', headless=True)
            for viewport in ({'width': 1440, 'height': 900}, {'width': 390, 'height': 844}):
                page = browser.new_page(viewport=viewport)
                errors = []
                page.on('pageerror', lambda error: errors.append(str(error)))
                page.goto(f'http://127.0.0.1:{server.server_port}/research', wait_until='networkidle')
                assert page.locator('.nav-btn').count() == 7
                assert page.locator('.nav-btn[data-view="solar"], .nav-btn[data-view="impact"], .nav-btn[data-view="evidence"]').count() == 0
                assert page.get_by_role('heading', name='Could your roof do more?').is_visible()
                assert not page.locator('#overview-retro').is_visible()
                slider = page.get_by_label('Explore the time of day')
                slider.fill('18')
                assert page.locator('#day-hour').inner_text() == '18:00'
                assert 'not a solar or demand forecast' in page.locator('.day-caption').inner_text()
                page.get_by_role('button', name='Play the day').click()
                assert page.get_by_role('button', name='Pause').get_attribute('aria-pressed') == 'true'
                page.get_by_role('button', name='Pause').click()
                page.get_by_role('button', name="Let's explore").click()
                assert page.locator('#view-property').is_visible()
                assert page.get_by_label('Solar journey: step 1 of 6').is_visible()
                page.locator('[data-case="cep9"]').click()
                assert 'under review' in page.locator('#case-message').inner_text()
                page.locator('#view-property .owner-next button').last.click()
                assert page.locator('#view-roof').is_visible()
                assert page.locator('#view-roof').get_by_label('Go to Solar potential').get_attribute('aria-current') == 'step'
                page.locator('#solar-details > summary').click()
                assert page.locator('#view-solar').is_visible()
                page.locator('[data-view="investment"]').click()
                assert page.locator('#view-investment .option-card').count() == 4
                page.locator('[data-view="decision"]').click()
                page.locator('#impact-details > summary').click()
                assert page.locator('#view-impact').is_visible()
                page.locator('#view-decision [data-owner-sources]').first.click()
                assert page.locator('#view-evidence').is_visible()
                page.get_by_text('Support neighbours').click()
                assert page.get_by_text('Support neighbours').locator('input').is_checked()
                page.locator('[data-view="demand"]').click()
                assert page.get_by_text('Hourly comparison pending').is_visible()
                assert not page.locator('#view-demand').get_by_text('Building rhythm explorer').is_visible()
                page.get_by_text('Curious about the research behind demand?').click()
                assert page.locator('#view-demand').get_by_text('Building rhythm explorer').is_visible()
                page.get_by_role('button', name='Just my building').click()
                assert page.locator('#view-investment').is_visible()
                assert not errors, errors
                page.close()
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
    print('Decision template: desktop and mobile passed')


if __name__ == '__main__':
    main()
