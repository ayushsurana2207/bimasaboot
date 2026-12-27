"""Back, Forward and refresh: python tests/history.py <base url>"""
import sys
from playwright.sync_api import expect, sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(reduced_motion="reduce"); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    h1 = lambda t: expect(pg.locator("h1")).to_contain_text(t)
    HOME, DETAILS, RESULT, SHARE = "Know what", "different details", "Covered, up to a limit", "Send it"
    pg.goto("about:blank"); pg.goto(sys.argv[1]); h1(HOME)
    pg.locator("#eg").select_option("cataract"); pg.get_by_role("button", name="Aditya Birla").click(); h1(DETAILS)
    pg.get_by_role("button", name="24 months or more").click(); pg.get_by_role("button", name="₹5 lakh", exact=True).click()
    pg.get_by_role("button", name="Show my answer").click(); h1(RESULT)
    pg.get_by_role("button", name="Explain it").click(); h1(SHARE)
    pg.go_back(); h1(RESULT); pg.go_back(); h1(DETAILS)
    assert pg.get_by_role("button", name="₹5 lakh", exact=True).get_attribute("aria-pressed") == "true"
    pg.go_back(); h1(HOME); pg.go_forward(); h1(DETAILS); pg.go_forward(); h1(RESULT)
    expect(pg.locator("#bill")).to_contain_text("38,000")
    pg.reload(); h1(RESULT); expect(pg.locator("#bill")).to_contain_text("38,000")
    pg.get_by_role("button", name="Back").click(); h1(DETAILS); pg.get_by_role("button", name="Back").click(); h1(HOME)
    pg.go_back(); assert pg.url == "about:blank", pg.url
    # leaving mid-read, a failed read, and a deep link with nothing loaded all land on home
    pg.goto(sys.argv[1]); pg.route("**/samples/sbi.json", lambda r: r.abort())
    pg.get_by_role("button", name="SBI General").click(); h1(HOME); expect(pg.locator(".err:not([hidden])")).to_be_visible()
    pg.evaluate("sessionStorage.clear()"); pg.goto("about:blank"); pg.goto(sys.argv[1] + "/#result"); h1(HOME)
    print("history ok", errs); b.close(); sys.exit(bool(errs))
