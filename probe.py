import json
from playwright.sync_api import sync_playwright
UA="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
base="https://www.cargurus.com"
u="/Cars/searchResults.action?zip=45014&distance=100&entitySelectingHelper.selectedEntity=d639&startYear=2020&endYear=2022&minMileage=114900&maxMileage=134900&sortType=DEAL_SCORE&sortDir=ASC&offset=0&maxResults=24&inventorySearchWidgetType=AUTO&shopByTypes=NEAR_BY"
with sync_playwright() as p:
    b=p.chromium.launch(args=["--disable-blink-features=AutomationControlled"])
    pg=b.new_context(user_agent=UA,locale="en-US").new_page()
    pg.goto(base+"/api/vehicle-discovery-service/v2/search/suggestions?query=tahoe&countryCode=UNITED_STATES&locale=en_US&newOrUsed=USED&origin=SRP&devicePlatform=DESKTOP",timeout=60000); pg.wait_for_timeout(2000)
    pg.goto(base+u,timeout=60000); pg.wait_for_timeout(3000)
    d=json.loads(pg.inner_text("body"))
    print("P N",len(d))
    print("P KEYS",sorted(d[0].keys()))
    for x in d:
        print("P ROW",x.get("vin"),x.get("carYear"),x.get("trimName"),x.get("mileage"),x.get("price"),x.get("expectedPrice"),x.get("dealRating"),x.get("sellerCity"),x.get("serviceProviderName"),x.get("inclusionType"),x.get("priority"),x.get("isFeatured"),x.get("sponsored"))
    pg.goto(base+u.replace("offset=0","offset=24"),timeout=60000); pg.wait_for_timeout(2000)
    print("P PAGE2",pg.inner_text("body")[:100])
