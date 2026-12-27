"""Any condition, room buttons and zoom, against the real API: python tests/anything.py <base url> <outdir> <pdf>"""
import sys, time
from playwright.sync_api import expect, sync_playwright
url, out, pdf = sys.argv[1:4]
with sync_playwright() as p:
    b = p.chromium.launch(); errs = []
    def page(w, h):
        pg = b.new_page(viewport={"width": w, "height": h}, reduced_motion="reduce"); pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(url); return pg
    fits = lambda pg: pg.evaluate("document.documentElement.scrollWidth <= innerWidth")
    for (w, h), text, sample, want in [((390, 844), "pathri ka operation", "Aditya Birla", "24-month wait"), ((1440, 900), "LASIK", "Star Health", "exclusion"), ((320, 568), "dengue", "Aditya Birla", "not mentioned")]:
        pg = page(w, h); pg.locator("#eg").select_option("other")
        pg.get_by_role("button", name=sample).click(); expect(pg.locator("#eg-err")).to_be_visible()
        pg.locator("#eg-text").fill(text); t = time.time(); pg.get_by_role("button", name=sample).click()
        pg.wait_for_selector(".condition, .details, .err:not([hidden])", timeout=50000); print(text, "|", pg.locator("h1").inner_text(), f"{time.time() - t:.1f}s")
        assert want in pg.locator("h1").inner_text() and fits(pg); pg.screenshot(path=f"{out}/{w}_any.png", full_page=True)
        if want != "not mentioned":
            pg.locator("[data-zoom]").first.click(); expect(pg.locator("#zoom")).to_be_visible(); pg.screenshot(path=f"{out}/{w}_zoom.png"); pg.get_by_role("button", name="Close").click()
        pg.go_back(); expect(pg.locator("h1")).to_contain_text("Know what")
    pg = page(390, 844); pg.locator("#ask").fill("hello how are you"); pg.set_input_files("#file", pdf); pg.get_by_role("button", name="Check my policy").click()
    pg.wait_for_selector(".err:not([hidden])", timeout=50000); print("hello |", pg.locator(".err:not([hidden])").inner_text())
    pg.locator("#ask").fill("Papa ko piles hai, 70 hazaar"); pg.set_input_files("#file", pdf); pg.get_by_role("button", name="Check my policy").click()
    pg.wait_for_selector(".condition", timeout=50000); print("upload |", pg.locator("h1").inner_text(), "|", pg.locator(".summary .soft").inner_text())
    pg = page(390, 844); pg.get_by_role("button", name="Aditya Birla").click(); pg.get_by_role("button", name="36 months or more").click()
    pg.get_by_role("button", name="₹5 lakh", exact=True).click(); pg.get_by_role("button", name="Show my answer").click()
    pg.locator("[data-rent='10000']").click(); print("rooms |", pg.locator(".rooms").inner_text().replace("\n", " ")); expect(pg.locator("#bill")).to_contain_text("1,31,250")
    assert fits(pg); pg.screenshot(path=f"{out}/390_rooms.png", full_page=True); print("errors", errs); b.close(); sys.exit(bool(errs))
