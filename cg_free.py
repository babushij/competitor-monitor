# Free CarGurus position check: runs on GitHub, no Firecrawl credits.
import json, os, re, time, urllib.parse
from playwright.sync_api import sync_playwright
UA="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
B="https://www.cargurus.com"; ZIP="45014"; RAD=100
DRV={"4WD","AWD","FWD","RWD","2WD","4X4","4X2","4MATIC","XDRIVE","QUATTRO","SH-AWD"}
def norm(t): return " ".join(w for w in re.sub(r"[^A-Z0-9 .\-/]"," ",(t or "").upper()).split() if w not in DRV)
mine=json.load(open("docs/data/mine.json"))
A=[c for c in mine.values() if (c.get("stock") or "").upper().startswith("A")]
if os.environ.get("LIMIT"): A=A[:int(os.environ["LIMIT"])]
ONLY=[x.strip().upper() for x in os.environ.get("STOCKS","").split(",") if x.strip()]
if ONLY: A=[c for c in A if c["stock"].upper() in ONLY]
DBG=bool(ONLY)
os.makedirs("cg",exist_ok=True)
cache=json.load(open("cg/free_models.json")) if os.path.exists("cg/free_models.json") else {}
def getjson(pg,url):
    for t in range(3):
        try:
            pg.goto(url,wait_until="domcontentloaded",timeout=60000); pg.wait_for_timeout(1200)
            return json.loads(pg.inner_text("body"))
        except Exception as e:
            err=e; time.sleep(5*(t+1))
    raise err
def model_id(pg,c):
    q="v3|"+f'{c["make"]} {c["model"]}'
    if q in cache: return cache[q]
    d=getjson(pg,B+"/api/vehicle-discovery-service/v2/search/suggestions?"+urllib.parse.urlencode({"query":f'{c["year"]} {q}',"countryCode":"UNITED_STATES","locale":"en_US","newOrUsed":"USED","origin":"SRP","devicePlatform":"DESKTOP"}))
    # pick the model whose name best matches ours (so "RAV4 Hybrid" beats "RAV4"), never one with extra words we don't have
    mkf=c["make"].lower(); mk=mkf.split()[0]; words=set(re.sub(r"[^a-z0-9 ]"," ",c["model"].lower().replace("-","")).split())
    cands={}; first=None; base=(re.sub(r"[^a-z0-9 ]"," ",c["model"].lower().replace("-","")).split() or [""])[0]
    for s in (d.get("data") or {}).get("results",[]):
        f=s.get("filterCriteria") or {}; e=f.get("entityId") or ""; lab=(s.get("label") or "").lower()
        if DBG: print("  sugg",c["stock"],e,lab,flush=True)
        if not e.startswith("d") or mk not in lab: continue
        if first is None: first=e
        lw=[w for w in re.sub(r"[^a-z0-9 ]"," ",lab.replace(mkf,"").replace("-","")).split() if w not in (mk,str(c["year"]))]
        extra=[w for w in lw if w not in words]; hit=sum(1 for w in lw if w in words)
        sc=(base in lw,hit-2*len(extra),-len(lw))
        if e not in cands or sc>cands[e][0]: cands[e]=(sc,lab)
    ranked=[e for e,v in sorted(cands.items(),key=lambda kv:kv[1][0],reverse=True) if v[0][0] or v[0][1]>0][:3] or ([first] if first else [])
    if DBG: print("  chose",c["stock"],[(e,cands[e]) for e in ranked],flush=True)
    cache[q]=ranked; return ranked
def run(pg,c):
    out={"stock":c["stock"],"car":f'{c["year"]} {c["make"]} {c["model"]}',"vin":c["vin"],"miles":c.get("miles"),"my_price":c.get("price")}
    ents=model_id(pg,c)
    if isinstance(ents,str): ents=[ents]
    if not ents: out["note"]="model not found on CarGurus"; return out
    for k,ent in enumerate(ents):   # try next-best model match if our car isn't in this one
        out2=search(pg,c,dict(out),ent)
        if out2.get("position") or k==len(ents)-1: return out2
def search(pg,c,out,ent):
    y=int(c["year"]); mi=c.get("miles") or 0
    p={"zip":ZIP,"distance":RAD,"entitySelectingHelper.selectedEntity":ent,"startYear":y-1,"endYear":y+1,"sortType":"DEAL_SCORE","sortDir":"ASC",
       "inventorySearchWidgetType":"AUTO","shopByTypes":"NEAR_BY","maxResults":24}
    if mi: p.update(minMileage=max(0,mi-10000),maxMileage=mi+10000)
    def fetch(p):
      L=[]; off=0
      while off<500:
        d=getjson(pg,B+"/Cars/searchResults.action?"+urllib.parse.urlencode({**p,"offset":off}))
        if not d: break
        L+=[x for x in d if x.get("inclusionType","DEFAULT")=="DEFAULT"]
        if len(d)<18: break
        off+=len(d); time.sleep(1)
      return L
    isme=lambda x:(x.get("vin") or "").upper()==c["vin"].upper()
    L=fetch(p); me=next((x for x in L if isme(x)),None)
    if not me and mi:   # CarGurus may show different miles: search without the miles filter, then apply +-10k around its miles
        q2={k:v for k,v in p.items() if k not in ("minMileage","maxMileage")}
        L2=fetch(q2); me=next((x for x in L2 if isme(x)),None)
        if DBG: print("  fallback",c["stock"],len(L),"->",len(L2),"found" if me else "not found",flush=True)
        if me:
            m0=me.get("mileage") or mi; L=[x for x in L2 if abs((x.get("mileage") or 0)-m0)<=10000]
    key=norm(me.get("trimName")) if me else ""
    M=[x for x in L if norm(x.get("trimName"))==key] if key else L
    out.update(trim_used=key or "(any)",matches=len(M),competitors=len(M)-(1 if me else 0))
    if not M: out["note"]="no matching cars"; return out
    top=M[0]
    out["top3"]=[{"dealer":x.get("serviceProviderName"),"city":x.get("sellerCity"),"year":x.get("carYear"),"trim":x.get("trimName"),"miles":x.get("mileage"),
                  "price":x.get("price"),"market":x.get("expectedPrice"),"rating":x.get("dealRating"),"url":f'{B}/details/{x.get("id")}',
                  "mine":(x.get("vin") or "").upper()==c["vin"].upper()} for x in M[:3]]
    out.update(top_dealer=top.get("serviceProviderName"),top_city=top.get("sellerCity"),top_price=top.get("price"),top_market=top.get("expectedPrice"),
               top_rating=top.get("dealRating"),top_url=f'{B}/details/{top.get("id")}',top_miles=top.get("mileage"))
    if top.get("price") and top.get("expectedPrice"): out["top_below"]=round(top["expectedPrice"]-top["price"])
    if not me: out["note"]="your car not found on CarGurus in this search"; return out
    out.update(position=M.index(me)+1,cg_price=me.get("price"),my_market=me.get("expectedPrice"),my_rating=me.get("dealRating"),my_url=f'{B}/details/{me.get("id")}',days=me.get("daysOnMarket"))
    if me.get("price") and me.get("expectedPrice"):
        out["my_below"]=round(me["expectedPrice"]-me["price"])
        if out.get("top_below") is not None and out["position"]>1:
            out["price_to_match_1"]=me["expectedPrice"]-out["top_below"]; out["drop_needed"]=round(me["price"]-out["price_to_match_1"])
    return out
R=[]
with sync_playwright() as pw:
    pg=pw.chromium.launch(args=["--disable-blink-features=AutomationControlled"]).new_context(user_agent=UA,locale="en-US").new_page()
    for i,c in enumerate(A,1):
        try: R.append(run(pg,c))
        except Exception as e: R.append({"stock":c["stock"],"car":f'{c["year"]} {c["make"]} {c["model"]}',"note":"error: "+str(e)[:120]})
        if i%20==0: print("progress",i,len(A),flush=True); json.dump(cache,open("cg/free_models.json","w"),indent=1)
        time.sleep(1.5)
json.dump(cache,open("cg/free_models.json","w"),indent=1)
import datetime
if ONLY and os.path.exists("docs/data/cg.json"):
    old=json.load(open("docs/data/cg.json")); new={r["stock"]:r for r in R}
    R=[new.pop(r["stock"],r) for r in old["cars"]]+list(new.values()); run=old.get("run")
else: run=datetime.date.today().isoformat()
json.dump(R,open("cg/results.json","w"),indent=1)
os.makedirs("docs/data",exist_ok=True)
json.dump({"run":run,"cars":R},open("docs/data/cg.json","w"))
print("done",len(R),"positioned",sum(1 for r in R if r.get("position")),"notes",sum(1 for r in R if r.get("note")))
