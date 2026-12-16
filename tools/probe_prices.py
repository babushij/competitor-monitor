import json,re
from playwright.sync_api import sync_playwright
m=json.load(open("docs/data/mine.json")); urls=[c["url"] for c in list(m.values())[:4]]
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page(user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36")
    for u in urls:
        pg.goto(u,wait_until="domcontentloaded",timeout=60000); pg.wait_for_timeout(4000)
        t=pg.inner_text("body")
        print("====",u)
        for ln in t.split("\n"):
            if re.search(r"\$|price|retail|internet|msrp|sale|save|discount",ln,re.I) and len(ln)<160: print("  ",ln.strip())
        html=pg.content()
        for mm in re.finditer(r'.{0,120}(?:[Pp]rice|[Rr]etail).{0,160}',html):
            s=mm.group(0)
            if "$" in s or "price" in s.lower(): print("   H:",re.sub(r"\s+"," ",s)[:280])
            
    b.close()
