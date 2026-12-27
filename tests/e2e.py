"""Drive the running app at phone size: python tests/e2e.py <base url> <pdf to upload>"""
import sys, time
from playwright.sync_api import sync_playwright
base, pdf = sys.argv[1:3]
with sync_playwright() as p:
    b = p.chromium.launch(); c = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=1)
    pg = c.new_page(); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("console", lambda m: m.type == "error" and errs.append(m.text))
    shot = lambda n: (pg.wait_for_timeout(1700), pg.screenshot(path=f"data/s_{n}.png", full_page=True))
    pg.goto(base); shot("home")
    pg.get_by_role("button", name="Knee").click(); print("chip:", pg.locator("#ask").input_value()); pg.get_by_role("button", name="Check my policy").click(); print("no policy:", pg.locator(".err:not([hidden])").inner_text())
    pg.locator("#eg").select_option("cataract"); pg.get_by_role("button", name="Family Health Optima").click()
    pg.wait_for_timeout(700); pg.screenshot(path="data/s_read.png")
    pg.get_by_role("button", name="24 months or more").click(timeout=9000)
    pg.get_by_role("button", name="₹5 lakh", exact=True).click(); pg.get_by_role("button", name="Yes, or not sure").click(); shot("details")
    pg.get_by_role("button", name="Show my answer").click(); shot("result")
    print("star:", pg.locator("#verdict").inner_text(), "|", pg.locator("#bill").inner_text().replace("\n", " "))
    pg.locator("#quote").fill("90000"); print("90k:", pg.locator("#bill").inner_text().replace("\n", " "))
    pg.get_by_role("button", name="Explain it").click(); pg.wait_for_function("document.getElementById('msg').textContent"); t = time.time()
    pg.get_by_role("button", name="Play voice note").click()
    pg.wait_for_function("document.getElementById('voice-note').textContent.startsWith('Amounts') || !document.querySelector('.err').hidden", timeout=40000)
    print("voice:", round(time.time() - t, 1), "s", pg.locator("#voice-note").inner_text(), pg.locator(".err").first.text_content()); shot("share")
    # live upload, spoken-style question
    pg.goto(base); pg.locator("#ask").fill("Papa ka ghutna badalna hai, hospital ne dhai lakh bola"); pg.locator("#file").set_input_files(pdf); t = time.time()
    pg.get_by_role("button", name="Check my policy").click()
    pg.wait_for_function("document.querySelector('h1').textContent.startsWith('A few') || (document.querySelector('.err') && !document.querySelector('.err').hidden)", timeout=110000)
    print("upload:", round(time.time() - t, 1), "s", pg.locator("h1").inner_text(), pg.locator(".err").first.text_content()); shot("upload")
    if pg.get_by_role("button", name="Less than").count():
        pg.get_by_role("button", name="Less than").click()
    if pg.locator("[data-set=sum]").count():
        pg.locator("[data-set=sum]").nth(1).click()
        if pg.get_by_role("button", name="No", exact=True).count(): pg.get_by_role("button", name="No", exact=True).click()
        pg.get_by_role("button", name="Show my answer").click(); shot("upload_result"); print("label:", pg.locator(".from").inner_text()); print("upload:", pg.locator("#verdict").inner_text(), pg.locator("#why").inner_text(), "| quote", pg.locator("#quote").count() and pg.locator("#quote").input_value(), "|", pg.locator("#compare").inner_text().replace("\n", " "))
    print("overflow:", pg.evaluate("document.documentElement.scrollWidth"), "errors:", errs); b.close()
