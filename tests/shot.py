"""Headless render check: serves CDN scripts from a local copy, captures console errors + screenshots."""
import asyncio, sys, os
from playwright.async_api import async_playwright
NM = "/tmp/claude-0/-home-claude/1bf7bc14-5276-52b4-9e41-ab29eb6e48f1/scratchpad/npm/node_modules/three"
PAGE = "/home/claude/mission/app/index.html"
SKEL = "<!doctype html><html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1,viewport-fit=cover'></head><body>{}</body></html>"
async def main(out, width, scheme, mission, click_rows):
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--use-gl=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist"])
        pg = await b.new_page(viewport={"width": width, "height": 1400}, color_scheme=scheme)
        errs = []
        pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
        pg.on("pageerror", lambda e: errs.append(str(e)))
        async def route(r):
            u = r.request.url
            if "three.min.js" in u: await r.fulfill(path=NM + "/build/three.min.js", content_type="text/javascript")
            elif "OrbitControls.js" in u: await r.fulfill(path=NM + "/examples/js/controls/OrbitControls.js", content_type="text/javascript")
            elif u.startswith("http://local/"): await r.fulfill(body=SKEL.format(open(PAGE).read()), content_type="text/html")
            else: await r.abort()
        await pg.route("**/*", route)
        await pg.goto("http://local/")
        if mission != "recon":
            await pg.click(f"text={ {'transport':'수송','relay':'통신중계'}[mission] }")
        await pg.wait_for_function("document.querySelector('#stat').textContent.startsWith('완료')", timeout=120000)
        await pg.wait_for_timeout(2500)
        if click_rows:
            await pg.click("#play"); await pg.wait_for_timeout(9000)
        await pg.screenshot(path=out, full_page=True)
        print("errors:", errs[:5])
        print("stat:", await pg.text_content("#stat"))
        print("top rows:", (await pg.eval_on_selector_all(".row .cfg", "els=>els.slice(0,3).map(e=>e.textContent)")))
        await b.close()
asyncio.run(main(sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4], sys.argv[5] == "1"))
