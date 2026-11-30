import re
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    pg=p.chromium.launch().new_context(ignore_https_errors=True,user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",viewport={"width":1366,"height":900}).new_page()
    pg.goto("https://www.autoconnectionoh.com/cars-for-sale",wait_until="domcontentloaded",timeout=90000); pg.wait_for_timeout(8000)
    links=sorted(set(l for l in pg.eval_on_selector_all("a[href]","els=>els.map(e=>e.href)") if "/Inventory/Details/" in l or "/details/" in l.lower()))
    print("AC LINKS",len(links),links[:3])
    for u in links[:4]:
        r=pg.goto(u,wait_until="domcontentloaded",timeout=60000); pg.wait_for_timeout(4000)
        t=pg.inner_text("body"); h=pg.content()
        st=re.findall(r"(?i)stock\s*(?:#|no\.?|number)?\s*[:#]?\s*([A-Z0-9-]{3,})",t)
        print("AC DET",pg.title()[:70],"STOCK",st[:3],"HTMLSTOCK",re.findall(r'(?i)"stock(?:Number|No)?"\s*:\s*"([^"]+)"',h)[:2])
