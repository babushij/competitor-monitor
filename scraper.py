import csv, io, json, re, datetime, pathlib
from playwright.sync_api import sync_playwright

DATA = pathlib.Path("docs/data"); DATA.mkdir(parents=True, exist_ok=True)
TODAY = datetime.date.today().isoformat()
VIN_RE = re.compile(r"\b[A-HJ-NPR-Z0-9]{17}\b")

DEALERS = {
    "gtx": {"name": "GTX Auto Group",
            "url": "https://usedcarscincinnati.com/Inventory/All",
            "card": "li:has(a[href*='Details?stock='])"},
    # Oaks: blocked by Cloudflare from GitHub (own site and CarGurus) - parked
    "cincyautomall": {"name": "Cincy AutoMall",
             "url": "https://cincyautomall.com/inventory",
             "dcs": True},    "becks": {"name": "Beck's Auto Group",
             "url": "https://www.becksautogroup.com/inventory",
             "cfs": True},    "premier": {"name": "Premier Automotive",
             "url": "https://www.premier-autoinc.com/inventory",
             "cfs": True},
    "nw": {"name": "NW Automotive",
             "url": "https://nag-cars.com/inventory",
             "vinlink": "/cars/"},
    "iao": {"name": "International Auto Outlet",
             "url": "https://www.internationalautooutlet.com/used-cars-cincinnati-ohio",
             "am": True},
    "cag": {"name": "Cincinnati Auto Group", "no_verify": True,
             "url": "https://www.cag513.com/cars-for-sale",
             "linkcards": "/Inventory/Details/"},
}

LINK_JS = """(pat) => {
  const vre = /\\b[A-HJ-NPR-Z0-9]{17}\\b/g, out = {};
  for (const a of document.querySelectorAll('a[href*="' + pat + '"]')) {
    const id = a.getAttribute('href').split(pat)[1].split(/[?#/]/)[0];
    if (!id || out[id]) continue;
    let c = a;
    while (c.parentElement) {
      const ids = new Set([...c.parentElement.querySelectorAll('a[href*="' + pat + '"]')].map(x => x.getAttribute('href').split(pat)[1].split(/[?#/]/)[0]));
      if (ids.size > 1) break;
      c = c.parentElement;
    }
    const v = [...new Set(c.outerHTML.match(vre) || [])];
    const pic = [...c.querySelectorAll('img')].flatMap(i => [i.getAttribute('data-src'), i.getAttribute('src')])
      .find(s => /^https:\\/\\/[a-z0-9.-]+\\.carsforsale\\.com\\/.+\\.(jpe?g|png|webp)/i.test(s || '')) || '';
    out[id] = {id, href: a.href, vins: v, pic, text: (c.innerText || '').replace(/\\s+/g, ' ').trim()};
  }
  return Object.values(out);
}"""

def scrape_linkcards(page, d, key):
    sf = DATA / f"{key}_state.json"
    old = json.loads(sf.read_text()) if sf.exists() else {}
    lid2vin = {v.get("lid"): k for k, v in old.items() if v.get("lid")}
    looked = 0
    page.goto(d["url"], wait_until="domcontentloaded", timeout=120000)
    wait_cards(page, f"a[href*='{d['linkcards']}']")
    set_sort(page, "ascendingDateCreated")
    cars, seen = {}, set()
    for n in range(1, 40):
        new = 0
        for r in page.evaluate(LINK_JS, d["linkcards"]):
            if r["id"] in seen: continue
            seen.add(r["id"]); new += 1
            vin = r["vins"][0] if len(r["vins"]) == 1 else lid2vin.get(r["id"])
            if not vin:
                try:
                    v = VIN_RE.search(page.request.get(r["href"], timeout=60000).text()); looked += 1
                    vin = v.group() if v else None
                except Exception as e: print("  detail failed", r["id"], e)
            if not vin: continue
            t = r["text"]
            ym = re.search(r"\b((?:19|20)\d{2})\s+([A-Za-z][A-Za-z\-]+)\s+(.+?)(?=\s+(?:\$|Price|Mileage|Miles|VIN|Stock|\d{1,3},\d{3}\s*(?:mi|Miles))|$)", t, re.I)
            amounts = [int(x.replace(",", "")) for x in re.findall(r"\$\s?([\d,]{4,7})", t)]
            amounts = [x for x in amounts if 1500 <= x < 300000]
            mi = re.search(r"([\d,]{2,9})\s*(?:mi\b|miles\b|Miles\b)", t) or re.search(r"Mileage:?\s*([\d,]+)", t)
            cars[vin] = {"vin": vin, "lid": r["id"], "year": ym.group(1) if ym else "",
                "make": ym.group(2) if ym else "", "model": ym.group(3).strip()[:50] if ym else "",
                "price": min(amounts) if amounts else None,
                "miles": int(mi.group(1).replace(",", "")) if mi else None, "url": r["href"]}
            if key == "mine" and r.get("pic"): cars[vin]["pic"] = r["pic"]
            if len(cars) <= 2: print("  sample text:", t[:250])
        print(f"  {d['name']} page {n}: +{new} (total {len(cars)})")
        if new == 0 and n > 1: break
        nxt = None
        for sel in ["a[rel=next]", "[aria-label*='Next' i]", ".pagination a:has-text('Next')", "a:has-text('Next')", "button:has-text('Next')", ".pagination a:has-text('›')", ".pagination a:has-text('»')"]:
            for el in page.query_selector_all(sel):
                if el.is_visible(): nxt = el; break
            if nxt: break
        if not nxt: break
        try: nxt.click(); page.wait_for_timeout(9000)
        except Exception as e: print("  next failed", e); break
    print(f"  {d['name']}: {looked} VIN lookups")
    return cars

DCS_JS = """() => [...document.querySelectorAll('.i13r_optVin')].map(v => {
  let c = v;
  while (c.parentElement && c.parentElement.querySelectorAll('.i13r_optVin').length === 1) c = c.parentElement;
  const q = s => (c.querySelector(s) || {}).textContent || '';
  const a = c.querySelector('a[href*="/vdp/"]');
  return {vin: ((v.textContent || '').match(/[A-HJ-NPR-Z0-9]{17}/) || [''])[0],
          title: q('.vehicleTitle'), trim: q('.vehicleTrim'), miles: q('.i13r_optMileage'),
          text: c.textContent || '', href: a ? a.href : ''};
})"""

def scrape_dcs(page, d):
    cars = {}
    for n in range(1, 25):
        page.goto(f"{d['url']}?PageSize=100&sortby=old&page={n}", wait_until="domcontentloaded", timeout=120000)
        page.wait_for_timeout(8000)
        new = 0
        for r in page.evaluate(DCS_JS):
            if not r["vin"] or r["vin"] in cars: continue
            t = " ".join(r["title"].split()).split(" ", 2)
            amounts = [int(x.replace(",", "")) for x in re.findall(r"\$\s?([\d,]{4,7})", r["text"])]
            amounts = [x for x in amounts if 1500 <= x < 300000]
            mi = re.search(r"([\d,]+)", r["miles"])
            cars[r["vin"]] = {"vin": r["vin"], "year": t[0] if t else "",
                "make": t[1] if len(t) > 1 else "",
                "model": ((t[2] if len(t) > 2 else "") + " " + " ".join(r["trim"].split())).strip(),
                "price": min(amounts) if amounts else None,
                "miles": int(mi.group(1).replace(",", "")) if mi else None, "url": r["href"]}
            new += 1
        print(f"  {d['name']} page {n}: +{new} (total {len(cars)})")
        if new == 0: break
    return cars

CARD_JS = """() => {
 const re=/\\b[A-HJ-NPR-Z0-9]{17}\\b/g, out=[];
 for (const el of document.querySelectorAll('body *')) {
   const t=el.innerText||''; const m=t.match(re);
   if(!m||new Set(m).size!==1) continue;
   const p=el.parentElement; const pm=p&&(p.innerText||'').match(re);
   if(pm&&new Set(pm).size===1) continue;
   const a=el.querySelector('a[href]'); out.push([t, a?a.href:'']);
 }
 return out;}"""

def parse_generic(text, href):
    vin = VIN_RE.search(text)
    if not vin: return None
    ym = re.search(r"\b((?:19|20)\d{2})\s+([A-Za-z\-]+)\s+([^\n$]+)", text)
    price = re.search(r"\$\s?([\d,]{4,})", text)
    miles = re.search(r"([\d,]+)\s*(?:mi\b|miles|Miles|MI\b)", text)
    return {"vin": vin.group(), "year": ym.group(1) if ym else "",
            "make": ym.group(2) if ym else "", "model": ym.group(3).strip()[:40] if ym else "",
            "price": int(price.group(1).replace(",", "")) if price else None,
            "miles": int(miles.group(1).replace(",", "")) if miles else None, "url": href}

def scrape_generic(page, d):
    page.goto(d["url"], wait_until="networkidle", timeout=120000)
    page.wait_for_timeout(5000)
    cars = {}
    for _ in range(40):
        before = len(cars)
        for t, href in page.evaluate(CARD_JS):
            c = parse_generic(t, href)
            if c: cars[c["vin"]] = c
        print(f"  {d['name']}: {len(cars)} so far")
        nxt = page.query_selector("a[rel=next], a[aria-label*='Next' i], a:has-text('Next'), button:has-text('Next'), a:has-text('›'), a:has-text('»')")
        if not nxt or len(cars) == before: break
        try:
            nxt.click(); page.wait_for_load_state("networkidle", timeout=60000); page.wait_for_timeout(3000)
        except Exception as e:
            print("  next failed", e); break
    if not cars: print(page.content()[:3000])
    return cars

def parse_card(text, href):
    vin = VIN_RE.search(text)
    if not vin: return None
    ym = re.search(r"(\d{4}) ([A-Z][A-Z\- ]+)\n+(.+)", text)
    price = re.search(r"Internet Price\s*\$([\d,]+)", text)
    miles = re.search(r"([\d,]+) Miles", text)
    return {"vin": vin.group(), "year": ym.group(1) if ym else "",
            "make": ym.group(2).strip() if ym else "",
            "model": ym.group(3).strip(" -") if ym else "",
            "price": int(price.group(1).replace(",", "")) if price else None,
            "miles": int(miles.group(1).replace(",", "")) if miles else None,
            "url": href}

CFS_JS = """() => [...document.querySelectorAll('li.vehicle-snapshot')].map(c => {
  const a = c.querySelector('a[href*="/details/"]');
  const vals = [...c.querySelectorAll('.vehicle-snapshot__main-info-item')].map(x => x.textContent.replace(/\\s+/g,' ').trim());
  return {href: a ? a.getAttribute('href') : '', title: ((c.querySelector('.vehicle-snapshot__title')||{}).textContent||'').trim(),
          info: vals.join(' | ')};
})"""

def wait_cards(page, sel):
    # these sites now fill in their car list a few seconds after load: wait for the cards, not a fixed time
    try: page.wait_for_selector(sel, timeout=45000)
    except Exception as e: print("  cards never appeared:", sel)
    page.wait_for_timeout(3000)

def set_sort(page, value):
    for sel in page.query_selector_all("select"):
        try:
            vals = sel.eval_on_selector_all("option", "os => os.map(o => o.value)") if False else sel.evaluate("e => [...e.options].map(o => o.value)")
            if value in vals:
                sel.select_option(value); page.wait_for_timeout(6000)
                print(f"  sorted by {value}"); return True
        except Exception as e: print("  sort failed", e)
    print(f"  sort option {value} not found"); return False

def scrape_cfs(page, d, key):
    base = re.match(r"https?://[^/]+", d["url"]).group()
    sf = DATA / f"{key}_state.json"
    old = json.loads(sf.read_text()) if sf.exists() else {}
    lid2vin = {v.get("lid"): k for k, v in old.items() if v.get("lid")}
    page.goto(d["url"], wait_until="domcontentloaded", timeout=120000)
    wait_cards(page, ".vehicle-snapshot")
    set_sort(page, "YearOldest")
    rows = {}
    for n in range(1, 40):
        new = 0
        for r in page.evaluate(CFS_JS):
            m = re.search(r"/(\d+)/?$", r["href"] or "")
            if m and m.group(1) not in rows: rows[m.group(1)] = r; new += 1
        print(f"  {d['name']} page {n}: +{new} (total {len(rows)})")
        if new == 0 and n > 1: break
        nxt = None
        for sel in ["a[rel=next]", "[aria-label*='Next' i]", ".pagination a:has-text('Next')", "a:has-text('Next')", "button:has-text('Next')", ".pagination a:has-text('›')", ".pagination a:has-text('»')"]:
            for el in page.query_selector_all(sel):
                if el.is_visible(): nxt = el; break
            if nxt: break
        if not nxt: break
        try: nxt.click(); page.wait_for_timeout(9000)
        except Exception as e: print("  next failed", e); break
    cars, looked = {}, 0
    for lid, r in rows.items():
        vin = lid2vin.get(lid)
        if not vin:
            try:
                html = page.request.get(base + r["href"], timeout=60000).text()
                v = VIN_RE.search(html); vin = v.group() if v else None; looked += 1
            except Exception as e: print("  detail failed", lid, e)
        if not vin: continue
        t = r["title"].split(" ", 2)
        pr = re.search(r"Price \$([\d,]+)", r["info"]); mi = re.search(r"Mileage ([\d,]+)", r["info"])
        cars[vin] = {"vin": vin, "lid": lid, "year": t[0] if t else "", "make": t[1] if len(t) > 1 else "",
                     "model": t[2] if len(t) > 2 else "",
                     "price": int(pr.group(1).replace(",", "")) if pr else None,
                     "miles": int(mi.group(1).replace(",", "")) if mi else None, "url": base + r["href"]}
    print(f"  {d['name']}: {looked} VIN lookups")
    return cars

def parse_card_text(t):
    ym = re.search(r"\b((?:19|20)\d{2})\s+([A-Za-z][A-Za-z\-]+)\s+(.+?)(?=\s+(?:\$|Price|Mileage|Miles|VIN|Stock|Color|\d{1,3},\d{3}\s*(?:mi|Miles))|$)", t, re.I)
    amounts = [int(x.replace(",", "")) for x in re.findall(r"\$\s?([\d,]{4,7})", t)]
    amounts = [x for x in amounts if 1500 <= x < 300000]
    mi = re.search(r"Mileage:?\s*([\d,]+)", t, re.I) or re.search(r"([\d,]{2,9})\s*(?:mi\b|miles\b)", t, re.I)
    return {"year": ym.group(1) if ym else "", "make": ym.group(2) if ym else "",
            "model": ym.group(3).strip()[:50] if ym else "",
            "price": min(amounts) if amounts else None,
            "miles": int(mi.group(1).replace(",", "")) if mi else None}

def scrape_dcs2(page, d):
    cars, seen = {}, set()
    for n in range(1, 25):
        page.goto(f"{d['url']}?PageSize=100&sortby=old&page={n}", wait_until="domcontentloaded", timeout=120000)
        page.wait_for_timeout(8000)
        new = 0
        for r in page.evaluate(LINK_JS, d["dcs2"]):
            if r["id"] in seen: continue
            seen.add(r["id"]); new += 1
            if len(r["vins"]) != 1: continue
            cars[r["vins"][0]] = {"vin": r["vins"][0], **parse_card_text(r["text"]), "url": r["href"]}
            if len(cars) <= 2: print("  sample text:", r["text"][:250])
        print(f"  {d['name']} page {n}: +{new} (total {len(cars)})")
        if new == 0: break
    return cars

AM_JS = r"""() => {
  const out = [];
  for (const v of document.querySelectorAll("span.vin")) {
    let el = v;
    while (el.parentElement && el.parentElement.querySelectorAll("span.vin").length === 1) el = el.parentElement;
    let href = "";
    for (const a of el.querySelectorAll("a[href*='vehicle-details']")) { href = a.href; break; }
    const mi = el.querySelector("span.mileage");
    out.push({vin: v.innerText.trim(), text: el.innerText.replace(/\s+/g, " ").slice(0, 800),
              miles: mi ? mi.innerText : "", href});
  }
  return out;
}"""

def scrape_am(page, d):
    cars = {}
    for n in range(1, 40):
        page.goto(f"{d['url']}?page={n}", wait_until="domcontentloaded", timeout=120000)
        page.wait_for_timeout(6000)
        new = 0
        for r in page.evaluate(AM_JS):
            v = r["vin"].upper()
            if len(v) != 17 or v in cars: continue
            c = parse_card_text(r["text"].split(" View Photos")[0] + " " + r["text"])
            c["model"] = re.sub(r"\s+View.*$", "", c["model"]).strip()
            m = re.search(r"([\d,]+)", r["miles"] or "")
            if m: c["miles"] = int(m.group(1).replace(",", ""))
            cars[v] = {"vin": v, **c, "url": r["href"]}
            new += 1
            if len(cars) <= 2: print("  sample:", r["text"][:200])
        print(f"  {d['name']} page {n}: +{new} (total {len(cars)})")
        if new == 0: break
    return cars

VINLINK_JS = r"""(pat) => {
  const vre = /([A-HJ-NPR-Z0-9]{17})\/?$/i, out = {};
  for (const a of document.querySelectorAll("a[href*='" + pat + "']")) {
    const m = a.getAttribute("href").match(vre); if (!m) continue;
    const vin = m[1].toUpperCase(); if (out[vin]) continue;
    let el = a;
    while (el.parentElement) {
      const vins = new Set([...el.parentElement.querySelectorAll("a[href*='" + pat + "']")]
        .map(x => (x.getAttribute("href").match(vre) || [])[1]).filter(Boolean).map(x => x.toUpperCase()));
      if (vins.size > 1) break;
      el = el.parentElement;
    }
    out[vin] = {vin, href: a.href, text: el.innerText.replace(/\s+/g, " ").slice(0, 800)};
  }
  return Object.values(out);
}"""

def scrape_vinlink(page, d):
    cars = {}
    page.goto(d["url"], wait_until="load", timeout=120000); page.wait_for_timeout(10000)
    for n in range(1, 40):
        new = 0
        for r in page.evaluate(VINLINK_JS, d["vinlink"]):
            if r["vin"] in cars: continue
            cars[r["vin"]] = {"vin": r["vin"], **parse_card_text(r["text"]), "url": r["href"]}
            new += 1
            if len(cars) <= 2: print("  sample:", r["text"][:200])
        print(f"  {d['name']} page {n}: +{new} (total {len(cars)})")
        if new == 0 and n > 1: break
        nxt = page.locator("a:has-text('Next'), button:has-text('Next')").first
        try:
            if nxt.count() == 0 or nxt.is_disabled(): break
            nxt.click(); page.wait_for_timeout(6000)
        except Exception as e:
            print("  next failed", e); break
    return cars

def scrape(page, d, key=None):
    if d.get("vinlink"): return scrape_vinlink(page, d)
    if d.get("am"): return scrape_am(page, d)
    if d.get("dcs2"): return scrape_dcs2(page, d)
    if d.get("cfs"): return scrape_cfs(page, d, key)
    if d.get("linkcards"): return scrape_linkcards(page, d, key)
    if d.get("dcs"): return scrape_dcs(page, d)
    if d.get("generic"): return scrape_generic(page, d)
    page.goto(d["url"], wait_until="networkidle", timeout=120000)
    page.wait_for_timeout(5000)
    cars = {}
    for card in page.query_selector_all(d["card"]):
        a = card.query_selector("a[href*='Details?stock=']")
        car = parse_card(card.inner_text(), a.get_attribute("href") if a else "")
        if car: cars[car["vin"]] = car
    return cars

def update(key, name, cars):
    sf = DATA / f"{key}_state.json"; soldf = DATA / "sold.json"
    state = json.loads(sf.read_text()) if sf.exists() else {}
    sold = json.loads(soldf.read_text()) if soldf.exists() else []
    if len(cars) < 0.5 * max(len(state), 1):   # safety: bad scrape, don't mark mass sold
        print(f"{name}: only {len(cars)} cars, skipping"); return
    # a car that shows up again was never sold - pull it back off the sold list
    back = [s for s in sold if s.get("dealer") == name and s["vin"] in cars]
    if back:
        print(f"{name}: {len(back)} reappeared, removed from sold")
        sold = [s for s in sold if not (s.get("dealer") == name and s["vin"] in cars)]
    dropf = DATA / "price_drops.json"
    drops = json.loads(dropf.read_text()) if dropf.exists() else []
    for vin, c in cars.items():
        prev = state.get(vin, {"first_seen": TODAY})
        keep = {k: prev[k] for k in ("first_price", "drops") if k in prev}
        old_p, new_p = prev.get("price"), c.get("price")
        if "first_price" not in keep and (new_p or old_p): keep["first_price"] = old_p or new_p
        if old_p and new_p and new_p < old_p and vin in state:
            keep["drops"] = keep.get("drops", 0) + 1
            drops.append({"date": TODAY, "dealer": name, "vin": vin, "year": c.get("year"), "make": c.get("make"),
                          "model": c.get("model"), "old": old_p, "new": new_p, "url": c.get("url")})
        state[vin] = {**c, **keep, "first_seen": prev["first_seen"], "last_seen": TODAY, "misses": 0}
    dropf.write_text(json.dumps(drops, indent=1))
    for vin in [v for v in state if v not in cars]:
        c = state[vin]
        c["misses"] = c.get("misses", 0) + 1
        if c["misses"] < 2:      # must be missing on 2 runs in a row before we call it sold
            continue
        state.pop(vin)
        c.pop("misses", None)
        days = (datetime.date.fromisoformat(c["last_seen"]) - datetime.date.fromisoformat(c["first_seen"])).days
        sold.append({**c, "dealer": name, "sold_detected": TODAY, "days_listed": days})
    sf.write_text(json.dumps(state, indent=1))
    soldf.write_text(json.dumps(sold, indent=1))
    print(f"{name}: {len(cars)} active")

def still_listed(page, c):
    try:
        if not str(c.get("url","")).startswith("http"): return None
        r = page.goto(c["url"], wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(3000)
        if r is None or r.status >= 400: return False
        return c["vin"].upper() in page.content().upper()
    except Exception as e:
        print("  check error", c["vin"], e); return None

def verify_sold(page):
    soldf = DATA / "sold.json"
    sold = json.loads(soldf.read_text()) if soldf.exists() else []
    keymap = {d["name"]: k for k, d in DEALERS.items()}
    keep, back = [], 0
    for c in sold:
        if DEALERS.get(keymap.get(c["dealer"]), {}).get("no_verify"):
            c["verified"] = True                     # this site keeps sold-car pages up, page check is useless
        if c.get("verified") or not c.get("url"):
            keep.append(c); continue
        alive = still_listed(page, c)
        if alive is None: keep.append(c); continue      # couldn't check, try next run
        if alive:
            back += 1
            k = keymap.get(c["dealer"])
            if k:
                sf = DATA / f"{k}_state.json"
                st = json.loads(sf.read_text()) if sf.exists() else {}
                car = {x: v for x, v in c.items() if x not in ("dealer", "sold_detected", "days_listed")}
                car["misses"] = 0
                st[c["vin"]] = car
                sf.write_text(json.dumps(st, indent=1))
            print("  still listed, not sold:", c["dealer"], c["year"], c["make"], c["model"])
        else:
            c["verified"] = True; keep.append(c)
    soldf.write_text(json.dumps(keep, indent=1))
    print(f"Verify: {back} were still listed and removed, {len(keep)} sold confirmed")

def feed_pics(page):
    """First gallery photo per VIN from our Marketplace feed (AC Recon shows it). Never stops the inventory read."""
    try:
        r = page.request.get("https://ac-marketplace-feed.babushij.workers.dev/feed.csv", timeout=60000)
        rows = csv.DictReader(io.StringIO(r.text())) if r.ok else []
        return {x["vin"]: x["image[0].url"] for x in rows if x.get("vin") and x.get("image[0].url")}
    except Exception as e:
        print("  feed photos not read:", e); return {}

def scrape_mine(page):
    mf = DATA / "mine.json"
    old = json.loads(mf.read_text()) if mf.exists() else {}
    cache = {c["url"]: c.get("stock", "") for c in old.values() if c.get("url")}
    cars = scrape(page, {"name": "Automotive Connection", "url": "https://www.autoconnectionoh.com/cars-for-sale",
                         "linkcards": "/Inventory/Details/"}, "mine")
    out, pics = {}, feed_pics(page)
    for vin, c in cars.items():
        st = cache.get(c.get("url"))
        if st is None:
            try:
                page.goto(c["url"], wait_until="domcontentloaded", timeout=60000); page.wait_for_timeout(2500)
                m = re.search(r"(?i)stock\s*(?:#|no\.?|number)?\s*[:#]?\s*([A-Z0-9-]{3,})", page.inner_text("body"))
                st = m.group(1).upper() if m else ""
            except Exception as e:
                print("  stock lookup failed", vin, e); st = ""
        prev = old.get(vin, {})
        out[vin] = {**c, "pic": pics.get(vin) or c.get("pic") or prev.get("pic", ""), "stock": st, "first_seen": prev.get("first_seen", TODAY), "last_seen": TODAY}
    if len(out) < 0.5 * max(len(old), 1):
        print(f"Mine: only {len(out)} cars, keeping previous list"); return
    mf.write_text(json.dumps(out, indent=1))
    print(f"Mine: {len(out)} cars, {sum(1 for c in out.values() if c['stock'].startswith('A'))} A-stock, {sum(1 for c in out.values() if c['pic'])} with a photo")

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
if __name__ == "__main__":   # lets ads/run.py reuse the parsers without running every scrape
  with sync_playwright() as p:
      browser = p.chromium.launch()
      def fresh():
          return browser.new_context(user_agent=UA, viewport={"width":1366,"height":900}, ignore_https_errors=True).new_page()
      for key, d in DEALERS.items():
          page = fresh()           # own tab per dealer so one site's error can't break the next
          try: update(key, d["name"], scrape(page, d, key))
          except Exception as e: print(f"{d['name']} FAILED: {e}")
          finally: page.context.close()
      page = fresh()
      try: scrape_mine(page)
      except Exception as e: print("mine FAILED", e)
      finally: page.context.close()
      page = fresh()
      try: verify_sold(page)
      except Exception as e: print("verify FAILED", e)
