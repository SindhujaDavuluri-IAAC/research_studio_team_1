"""Capture the current owner and research views for Google Stitch upload."""
from __future__ import annotations

import functools
import http.server
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright


WEB = Path(__file__).resolve().parents[1]
OUT = Path(__file__).resolve().parent / "stitch-export"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(WEB))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="chrome", headless=True)
            page = browser.new_page(viewport={"width": 1440, "height": 1000}, device_scale_factor=1)
            page.route("https://**/*", lambda route: route.abort())
            base = f"http://127.0.0.1:{server.server_port}"

            page.goto(base, wait_until="domcontentloaded")
            page.get_by_label("START WITH A BUILDING").fill("A160")
            page.locator('[data-id="a160"]').click()
            page.wait_for_function("document.querySelector('#kwp-foot').textContent.trim().length > 0")
            page.screenshot(path=str(OUT / "owner-roof.png"))
            page.get_by_role("tab", name="Sharing").click()
            page.screenshot(path=str(OUT / "owner-sharing.png"))
            page.get_by_role("tab", name="Investment").click()
            page.screenshot(path=str(OUT / "owner-investment.png"))

            page.goto(f"{base}/research.html", wait_until="domcontentloaded")
            page.locator("#steps a[href='#surplus']").click()
            page.locator("#production-demand-chart svg").wait_for()
            page.locator("#production-demand-chart").locator("xpath=..").screenshot(path=str(OUT / "research-production-demand.png"))
            page.locator("#steps a[href='#ai-models']").click()
            page.locator("#ai-models").screenshot(path=str(OUT / "research-ai-models.png"))
            browser.close()
    finally:
        server.shutdown()
        server.server_close()

    print(f"Stitch-ready screenshots saved to {OUT}")


if __name__ == "__main__":
    main()
