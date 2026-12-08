import re
from collections import Counter
from playwright.sync_api import sync_playwright
VIN=re.compile(r"\b[A-HJ-NPR-Z0-9]{17}\b")
with sync_playwright() as p:
    pg=p.chromium.launch().new_context(ignore_https_errors=True,user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",viewport={"width":1366,"height":900}).new_page()
    for u in ["https://www.autoconnectionoh.com/cars-for-sale","https://www.becksautogroup.com/inventory","https://www.premier-autoinc.com/inventory"]:
        try:
            r=pg.goto(u,wait_until="domcontentloaded",timeout=90000); pg.wait_for_timeout(10000)
            h=pg.content(); t=pg.inner_text("body")
            print("P",u,"->",pg.url,r.status if r else None,pg.title()[:60],len(h),"VINS",len(set(VIN.findall(h))),"snap",h.count("vehicle-snapshot"),"det",len(set(re.findall(r'/Inventory/Details/[0-9a-f-]{36}',h))),"cf",h.count("Cloudflare")+h.count("challenge"))
            print("P COUNT",re.findall(r"Showing[^\n]{0,30}|[\d,]+\s+Results",t)[:3])
            print("P TEXT",t[:300].replace("\n"," | "))
            print("P CLS",Counter(re.findall(r'class="([^"]*(?:vehicle|inventory|listing|card)[^"]*)"',h,re.I)).most_common(8))
        except Exception as e: print("P ERR",u,str(e)[:200])
