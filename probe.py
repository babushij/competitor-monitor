import re
from playwright.sync_api import sync_playwright
VIN=re.compile(r"\b[A-HJ-NPR-Z0-9]{17}\b")
with sync_playwright() as p:
    pg=p.chromium.launch().new_context(ignore_https_errors=True,user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",viewport={"width":1366,"height":900}).new_page()
    for u in ["https://www.autoconnectionoh.com/inventory","https://autoconnectionoh.com/cars-for-sale"]:
        try:
            pg.goto(u,wait_until="domcontentloaded",timeout=90000); pg.wait_for_timeout(9000)
            h=pg.content(); t=pg.inner_text("body")
            print("AC",u,"->",pg.url,"VINS",len(set(VIN.findall(h))),"snap",h.count("vehicle-snapshot"),"cfs",h.lower().count("carsforsale"))
            print("AC COUNT",re.findall(r"[\d,]+\s+(?:vehicles|results|cars)|Showing[^\n]{0,30}",t,re.I)[:4])
            print("AC STOCK",re.findall(r"Stock\s*#?:?\s*([A-Z0-9-]+)",t)[:30])
            i=t.find("Stock"); print("AC TEXT",t[max(0,i-400):i+300].replace("\n"," | "))
        except Exception as e: print("AC ERR",u,str(e)[:200])
