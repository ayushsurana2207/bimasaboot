"""Check every screen at many sizes using the samples: python tests/screens.py <base url> <output folder>"""
import sys
from concurrent.futures import ThreadPoolExecutor
from playwright.sync_api import sync_playwright
base, out = sys.argv[1:3]
SIZES = [(320, 568), (390, 844), (844, 390), (768, 1024), (1024, 768), (1440, 900), (1920, 1080)]
FIND = """() => { const W = innerWidth, bad = [];
 if (document.documentElement.scrollWidth > W) bad.push('page scrolls sideways');
 for (const e of document.querySelectorAll('h1,h2,p,button,label,b,.amt,.proof,.card,.opt')) { const r = e.getBoundingClientRect();
  if (r.width && (r.left < -1 || r.right > W + 1)) bad.push('off screen: ' + e.textContent.slice(0, 30));
  if (e.scrollWidth > e.clientWidth + 2 && e.clientWidth) bad.push('clipped: ' + e.textContent.slice(0, 30)); }
 for (const e of document.querySelectorAll('button:not(.crop)')) { const r = e.getBoundingClientRect(); if (r.width && r.height < 44) bad.push('small button: ' + e.textContent); }
 return bad; }"""
def run(job):
    (w, h), kind = job; found = []
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_page(viewport={"width": w, "height": h}, reduced_motion="reduce")
        pg.on("pageerror", lambda e: found.append(("js", str(e))))
        def look(name):
            pg.evaluate("document.fonts.ready"); pg.wait_for_timeout(250)
            found.extend((name, x) for x in pg.evaluate(FIND)); pg.screenshot(path=f"{out}/{w}_{kind}_{name}.png", full_page=w > 800 or name in ("result", "home"))
        pg.goto(base); pg.locator("#eg").select_option({"Cataract": "cataract", "Knee": "knee", "Delivery": "maternity"}[kind]); look("home")
        pg.get_by_role("button", name="Family Health Optima").click()
        if kind != "Delivery":
            pg.get_by_role("button", name="24 months or more").click(); pg.get_by_role("button", name="₹5 lakh", exact=True).click(); pg.get_by_role("button", name="Yes, or not sure").click(); look("details")
            pg.get_by_role("button", name="Show my answer").click()
        if kind == "Knee": pg.locator("#rent").fill("10000")
        pg.wait_for_selector("#compare table"); assert "not your policy" in pg.locator(".from").inner_text(); look("result")
        pg.get_by_role("button", name="Explain it").click(); pg.get_by_role("button", name="தமிழ்").click(); pg.wait_for_function("document.getElementById('msg').textContent.length > 40"); look("share"); b.close()
    return job, found
with ThreadPoolExecutor(4) as ex:
    results = list(ex.map(run, [(z, "Cataract") for z in SIZES] + [(z, k) for k in ("Knee", "Delivery") for z in ((320, 568), (390, 844), (1440, 900))]))
for size, found in results: print(size, found or "ok")
sys.exit(any(f for _, f in results))
