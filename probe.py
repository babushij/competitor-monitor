import re, json
from playwright.sync_api import sync_playwright
UA="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
base="https://www.cargurus.com"
cands=[
 "/Cars/searchResults.action?zip=45014&distance=100&entitySelectingHelper.selectedEntity=d639&startYear=2020&endYear=2022&minMileage=114900&maxMileage=134900&sortType=DEAL_SCORE&sortDir=ASC&offset=0&maxResults=24&inventorySearchWidgetType=AUTO&shopByTypes=NEAR_BY",
 "/api/vehicle-discovery-service/v2/search?zip=45014&distance=100&entityId=d639&startYear=2020&endYear=2022&minMileage=114900&maxMileage=134900&sortType=DEAL_SCORE&sortDir=ASC&countryCode=UNITED_STATES&locale=en_US",
 "/api/vehicle-discovery-service/v1/listings/search?zip=45014&distance=100&entityId=d639&sortType=DEAL_SCORE",
 "/Cars/inventorylisting/ajaxFetchSubsetInventoryListing.action?zip=45014&distance=100&entitySelectingHelper.selectedEntity=d639&sortType=DEAL_SCORE&sortDir=ASC&offset=0&maxResults=15",
]
with sync_playwright() as p:
    b=p.chromium.launch(args=["--disable-blink-features=AutomationControlled"])
    ctx=b.new_context(user_agent=UA,viewport={"width":1366,"height":900},locale="en-US")
    pg=ctx.new_page()
    pg.goto(base+"/api/vehicle-discovery-service/v2/search/suggestions?query=tahoe&countryCode=UNITED_STATES&locale=en_US&newOrUsed=USED&origin=SRP&devicePlatform=DESKTOP",timeout=60000); pg.wait_for_timeout(3000)
    for u in cands:
        try:
            r=pg.goto(base+u,wait_until="domcontentloaded",timeout=60000); pg.wait_for_timeout(4000)
            t=pg.inner_text("body")
            print("P",r.status if r else None,u[:70],len(t),"vin",len(set(re.findall(r"\b[A-HJ-NPR-Z0-9]{17}\b",t))),"deal" ,t.count("dealRating")+t.count("deal_rating"),"|",t[:160].replace("\n"," "))
        except Exception as e: print("P ERR",u[:60],str(e)[:150])
    # also: from the API origin, call fetch() for the search page html via XHR
    try:
        res=pg.evaluate("""async () => { const r = await fetch('/search?zip=45014&distance=100&entityId=d639&sortType=DEAL_SCORE&sortDir=ASC'); const t = await r.text(); return [r.status, t.length, (t.match(/[A-HJ-NPR-Z0-9]{17}/g)||[]).length, t.slice(0,150)]; }""")
        print("P FETCH",res)
    except Exception as e: print("P FETCHERR",str(e)[:150])
