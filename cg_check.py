import json, os, re, time, urllib.request, concurrent.futures as cf
KEY=os.environ["FIRECRAWL_API_KEY"]; ZIP="45014"; RAD=100
def call(provider,cap,opts,tries=3):
    body=json.dumps({"alexandria":{"provider":provider,"capability":cap,"options":opts}}).encode()
    for t in range(tries):
        try:
            req=urllib.request.Request("https://api.firecrawl.dev/v2/scrape",data=body,headers={"Authorization":"Bearer "+KEY,"Content-Type":"application/json"})
            r=json.loads(urllib.request.urlopen(req,timeout=120).read())
            d=r.get("data",r)
            a=d.get("alexandria",d)
            if isinstance(a,list): a=a[0]
            if a.get("error"): raise Exception(str(a["error"])[:200])
            return a.get("data",a)
        except Exception as e:
            err=e; time.sleep(3*(t+1))
    raise err
DRV={"4WD","AWD","FWD","RWD","2WD","4X4","4X2","4MATIC","XDRIVE","QUATTRO","SH-AWD"}
def norm(t): return " ".join(w for w in re.sub(r"[^A-Z0-9 .\-/]"," ",(t or "").upper()).split() if w not in DRV)
mine=json.load(open("docs/data/mine.json")) or json.load(open("cg/mine_dec2.json"))
A=[c for c in mine.values() if (c.get("stock") or "").upper().startswith("A")]
if os.environ.get("LIMIT"): A=A[:int(os.environ["LIMIT"])]
os.makedirs("cg",exist_ok=True)
sug_cache=json.load(open("cg/suggest.json")) if os.path.exists("cg/suggest.json") else {}
def model_id(c):
    q=f'{c["make"]} {c["model"]}'
    if q in sug_cache: return sug_cache[q]
    d=call("cargurus-com","vehicles/suggest_vehicles",{"query":f'{c["year"]} {q}'})
    ent=None; mname=None
    for s in d.get("suggestions",[]):
        if s.get("type") in ("MakeModel","MakeModelTrim") and c["make"].lower().split()[0] in s["label"].lower() and s["entity_id"].startswith("d"):
            ent=s["entity_id"]; lab=s["label"]; tn=s.get("trim_name")
            lab=re.sub(r"^\d{4}\s+","",lab); lab=lab[len(c["make"]):].strip() if lab.lower().startswith(c["make"].lower()) else lab
            if tn and lab.endswith(tn): lab=lab[:-len(tn)].strip()
            mname=lab; break
    sug_cache[q]=[ent,mname]; return sug_cache[q]
def run(c):
    out={"stock":c["stock"],"car":f'{c["year"]} {c["make"]} {c["model"]}',"vin":c["vin"],"miles":c.get("miles"),"my_price":c.get("price")}
    try:
        ent,mname=model_id(c)
        if not ent: out["note"]="model not found on CarGurus"; return out
        y=int(c["year"]); mi=c.get("miles") or 0
        opts={"zip":ZIP,"distance_miles":RAD,"entity_id":ent,"start_year":y-1,"end_year":y+1,"sort_type":"DEAL_SCORE"}
        if mi: opts.update(min_mileage=max(0,mi-10000),max_mileage=mi+10000)
        L=[]; page=1
        while page and page<=5:
            d=call("cargurus-com","vehicles/search_listings",{**opts,"page":page})
            L+= [x for x in d.get("listings",[]) if not x.get("sponsored")]
            page=d.get("next_page")
        me=next((x for x in L if (x.get("vin") or "").upper()==c["vin"].upper()),None)
        ours=norm(c["model"][len(mname):] if mname and c["model"].lower().startswith(mname.lower()) else "")
        key=norm(me["trim"]) if me else ours
        out["trim_used"]=key or "(any)"
        if key: M=[x for x in L if norm(x.get("trim"))==key or norm(x.get("trim")).startswith(key+" ")]
        else: M=L
        if me and me not in M: M=[x for x in L if norm(x.get("trim"))==norm(me["trim"])]
        out["matches"]=len(M)
        if not M: out["note"]="no matching cars"; return out
        top=M[0]
        out.update(top_dealer=top["seller"]["name"],top_city=top["seller"].get("display_location"),top_price=top.get("price"),top_market=top.get("expected_price"),
                   top_rating=top.get("deal_rating"),top_url=top.get("url"),top_miles=top.get("mileage"))
        if top.get("price") and top.get("expected_price"): out["top_below"]=top["expected_price"]-top["price"]
        if not me: out["note"]="your car not found on CarGurus in this search"; return out
        out.update(position=M.index(me)+1,cg_price=me.get("price"),my_market=me.get("expected_price"),my_rating=me.get("deal_rating"),my_url=me.get("url"),days=me.get("days_on_market"))
        if me.get("price") and me.get("expected_price"):
            out["my_below"]=me["expected_price"]-me["price"]
            if out.get("top_below") is not None:
                if out["position"]==1:
                    if len(M)>1 and M[1].get("price") and M[1].get("expected_price"): out["lead_over_2"]=out["my_below"]-(M[1]["expected_price"]-M[1]["price"])
                else:
                    out["price_to_match_1"]=me["expected_price"]-out["top_below"]; out["drop_needed"]=me["price"]-out["price_to_match_1"]
    except Exception as e:
        out["note"]="error: "+str(e)[:150]
    return out
# model ids first (sequential to fill cache), then searches in parallel
for c in A:
    try: model_id(c)
    except Exception as e: print("suggest fail",c["stock"],e)
json.dump(sug_cache,open("cg/suggest.json","w"),indent=1)
with cf.ThreadPoolExecutor(4) as ex: R=list(ex.map(run,A))
json.dump(R,open("cg/results.json","w"),indent=1)
print("done",len(R),"positioned",sum(1 for r in R if r.get("position")),"notes",sum(1 for r in R if r.get("note")))
for r in R[:3]: print(r)
