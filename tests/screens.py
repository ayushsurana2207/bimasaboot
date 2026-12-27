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
 for (const e of document.querySelectorAll('button')) { const r = e.getBoundingClientRect(); if (r.width && r.height < 44) bad.push('small button: ' + e.textContent); }
 return bad; }"""
def run(size):
    w, h = size; found = []
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_page(viewport={"width": w, "height": h}, reduced_motion="reduce")
        pg.on("pageerror", lambda e: found.append(("js", str(e))))
        def look(name):
            pg.evaluate("document.fonts.ready"); pg.wait_for_timeout(250)
            found.extend((name, x) for x in pg.evaluate(FIND)); pg.screenshot(path=f"{out}/{w}_{name}.png")
        pg.goto(base); look("home")
        pg.get_by_role("button", name="Family Health Optima").click(); pg.get_by_role("button", name="Check my cover").click()
        pg.get_by_role("button", name="24 months or more").click(); pg.get_by_role("button", name="₹5 lakh", exact=True).click(); pg.get_by_role("button", name="Yes, or not sure").click(); look("details")
        pg.get_by_role("button", name="Show my answer").click(); pg.locator("#quote").fill("120000"); look("result")
        pg.get_by_role("button", name="Explain it").click(); pg.get_by_role("button", name="தமிழ்").click(); pg.wait_for_function("document.getElementById('msg').textContent.includes('கண்புரை')"); look("share"); b.close()
    return size, found
with ThreadPoolExecutor(4) as ex:
    results = list(ex.map(run, SIZES))
for size, found in results: print(size, found or "ok")
sys.exit(any(f for _, f in results))
