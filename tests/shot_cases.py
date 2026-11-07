"""App screenshots for the paper (representative cases). usage: python3 tests/shot_cases.py OUTDIR"""
import asyncio, sys, os
from playwright.async_api import async_playwright
NM = "/tmp/claude-0/-home-claude/1bf7bc14-5276-52b4-9e41-ab29eb6e48f1/scratchpad/npm/node_modules/three"
PAGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app", "index.html")
SKEL = "<!doctype html><html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1,viewport-fit=cover'></head><body>{}</body></html>"
OUT = sys.argv[1]; os.makedirs(OUT, exist_ok=True)

async def page(b, width, scheme="light"):
    pg = await b.new_page(viewport={"width": width, "height": 1400}, color_scheme=scheme, device_scale_factor=2)
    async def route(r):
        u = r.request.url
        if "three.min.js" in u: await r.fulfill(path=NM + "/build/three.min.js", content_type="text/javascript")
        elif "OrbitControls.js" in u: await r.fulfill(path=NM + "/examples/js/controls/OrbitControls.js", content_type="text/javascript")
        elif u.startswith("http://local/"): await r.fulfill(body=SKEL.format(open(PAGE).read()), content_type="text/html")
        else: await r.abort()
    await pg.route("**/*", route); await pg.goto("http://local/")
    return pg

async def done(pg):
    await pg.wait_for_function("document.querySelector('#stat').textContent.startsWith('완료')", timeout=300000); await pg.wait_for_timeout(2000)

async def mission(pg, name):
    await pg.evaluate("n => [...document.querySelectorAll('#missions button')].find(b => b.textContent.includes(n)).click()", name); await pg.wait_for_timeout(500); await done(pg)

async def select_row(pg, text):
    await pg.evaluate("t => { const r = [...document.querySelectorAll('.row')].find(e => e.textContent.includes(t)); r.scrollIntoView({block:'center'}); r.click(); }", text)
    await pg.wait_for_timeout(1500)

async def scrub(pg, minute):
    await pg.evaluate("m => { const s = document.querySelector('#scrub'); s.value = m * 60; s.dispatchEvent(new Event('input', {bubbles:true})); }", minute)
    await pg.wait_for_timeout(1200)

async def panel(pg, i, name):
    el = (await pg.query_selector_all("section.panel"))[i]; await el.screenshot(path=os.path.join(OUT, name)); print(name)

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--use-gl=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist"])
        # 1) recon, whole page, precise run
        pg = await page(b, 1280); await done(pg)
        await pg.evaluate("document.querySelector('#prec-full').click()"); await pg.wait_for_timeout(500); await done(pg)
        await pg.screenshot(path=os.path.join(OUT, "app01_recon_full.png"), full_page=True); print("app01")
        await panel(pg, 1, "app02_recon_ranking.png")
        # 2) recon, recommended config mid-surveillance
        await select_row(pg, "16×5.4″ · LiPo 12.0Ah"); await scrub(pg, 6.5)
        await panel(pg, 0, "app03_recon_recommended_map.png"); await panel(pg, 2, "app04_recon_recommended_stl.png"); await panel(pg, 3, "app05_recon_recommended_soc.png")
        # 3) recon, battery-lightest config, worst flight: misses the deadline
        await select_row(pg, "Li-ion 8.4Ah")
        await pg.evaluate("document.querySelector('button[data-run=worst]').click()"); await pg.wait_for_timeout(1500); await scrub(pg, 4.6)
        await panel(pg, 0, "app06_recon_light_worst_map.png"); await panel(pg, 2, "app07_recon_light_worst_stl.png")
        await panel(pg, 5, "app08_recon_px4_panel.png")
        # 4) transport and relay overviews (mid-flight)
        await mission(pg, "수송"); await scrub(pg, 7.2)
        await pg.screenshot(path=os.path.join(OUT, "app09_transport_full.png"), full_page=True); print("app09")
        await panel(pg, 0, "app10_transport_map.png")
        await mission(pg, "통신중계"); await scrub(pg, 14)
        await panel(pg, 0, "app11_relay_map.png"); await panel(pg, 2, "app12_relay_stl.png")
        await pg.close()
        # 5) phone width
        pg = await page(b, 400); await done(pg)
        await pg.screenshot(path=os.path.join(OUT, "app13_mobile.png"), full_page=True); print("app13")
        await b.close()
asyncio.run(main())
