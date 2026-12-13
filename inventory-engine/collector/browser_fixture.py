"""Offline browser rendering for synthetic or locally supplied HTML only."""
from playwright.sync_api import sync_playwright
def render_fixture(html):
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        try:
            context=browser.new_context(service_workers="block")
            context.route("**/*",lambda route:route.abort())
            page=context.new_page()
            page.set_content(html,wait_until="domcontentloaded")
            return page.content()
        finally: browser.close()
if __name__=="__main__":
    html=render_fixture("<div id='inventory'></div><script>document.querySelector('#inventory').textContent='vehicle fixture';</script>")
    assert "vehicle fixture</div>" in html
    print("PASS offline JavaScript rendering")
