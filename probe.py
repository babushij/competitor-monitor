import re
from playwright.sync_api import sync_playwright
UA="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
tests=[("CG search","https://www.cargurus.com/search?zip=45014&distance=100&entityId=d639&startYear=2020&endYear=2022&minMileage=114900&maxMileage=134900&sortType=DEAL_SCORE&sortDir=ASC"),
 ("CG api","https://www.cargurus.com/api/vehicle-discovery-service/v2/search/suggestions?query=2021+Chevrolet+Tahoe+LT&countryCode=UNITED_STATES&locale=en_US&newOrUsed=USED&origin=SRP&devicePlatform=DESKTOP"),
 ("CARS search","https://www.cars.com/shopping/results/?stock_type=used&makes[]=toyota&models[]=toyota-4runner&year_min=2019&year_max=2021&maximum_distance=100&zip=45014&sort=best_deal&page_size=20")]
with sync_playwright() as p:
    b=p.chromium.launch(args=["--disable-blink-features=AutomationControlled"])
    ctx=b.new_context(user_agent=UA,viewport={"width":1366,"height":900},locale="en-US")
    pg=ctx.new_page()
    for name,u in tests:
        try:
            r=pg.goto(u,wait_until="domcontentloaded",timeout=90000); pg.wait_for_timeout(9000)
            h=pg.content(); t=pg.inner_text("body")
            print("P",name,r.status if r else None,pg.title()[:70],len(h),"challenge",bool(re.search(r"(?i)verify you are human|just a moment|press & hold|captcha|access denied",h)),
                  "VINS",len(set(re.findall(r"\b[A-HJ-NPR-Z0-9]{17}\b",h))),"deal",len(re.findall(r"(?i)great deal|good deal|fair deal",t)))
            print("P TEXT",t[:250].replace("\n"," | "))
        except Exception as e: print("P ERR",name,str(e)[:200])
    for name,u in tests:
        try:
            rr=ctx.request.get(u,timeout=60000); print("P REQ",name,rr.status,len(rr.text()),rr.text()[:120].replace("\n"," "))
        except Exception as e: print("P REQERR",name,str(e)[:150])
