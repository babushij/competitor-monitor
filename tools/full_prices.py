import json,re,datetime
from playwright.sync_api import sync_playwright
m=json.load(open("docs/data/mine.json")); out=[]
num=lambda s:int(s.replace(",","")) if s else None
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page(user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36")
    for vin,c in m.items():
        r={"stock":c.get("stock"),"vin":vin,"year":c.get("year"),"make":c.get("make"),"model":c.get("model"),"miles":c.get("miles"),"url":c.get("url")}
        try:
            pg.goto(c["url"],wait_until="domcontentloaded",timeout=60000); pg.wait_for_timeout(2500)
            t=pg.inner_text("body")
            v=re.search(r"Vehicle Price\s*\$([\d,]+)(?:\s*\$([\d,]+))?",t)
            top=re.search(r"\nPrice\s*\n\s*\$([\d,]+)",t)
            st=re.search(r"(?i)stock\s*(?:#|no\.?|number)?\s*[:#]?\s*([A-Z0-9-]{3,})",t)
            if v and v.group(2): r["vehicle_price"],r["special_price"]=num(v.group(1)),num(v.group(2))
            elif v: r["vehicle_price"]=num(v.group(1))
            if top: r["shown_price"]=num(top.group(1))
            if st and not r["stock"]: r["stock"]=st.group(1).upper()
        except Exception as e: r["error"]=str(e)[:100]
        out.append(r); print(r.get("stock"),r.get("vehicle_price"),r.get("special_price"),r.get("shown_price"),flush=True)
    b.close()
json.dump({"run":datetime.date.today().isoformat(),"cars":out},open("cg/full_prices.json","w"),indent=1)
