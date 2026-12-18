"""Daily ad engine run (DRY RUN: posts nothing, connects nothing).
1) refresh own inventory (scraper.scrape_mine)  2) snapshot + price history + price-drop queue
3) check today's picks on the website (listed, photos, price)  4) write ads/preview.md with today's 5 and the next 6 days."""
import json, os, re, sys, time, copy, datetime, pathlib, shutil, tempfile
from zoneinfo import ZoneInfo
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "ads"))
import scraper                      # reuse the competitor monitor's site reader
from engine import Engine, caption, PER_DAY, MIN_PHOTOS
from playwright.sync_api import sync_playwright

FEE = 396                           # doc fee, confirmed by Ilya Dec 13; the site's "Price" = special price + fee
PRICE_NOTE = "Special price is for cash or your own financing. Financing with us is at the regular price. Both prices include the $396 doc fee. Plus tax, title and registration."
DRY_RUN = True
TODAY = datetime.datetime.now(ZoneInfo("America/New_York")).date()
STATE = ROOT / "ads" / "state"
FEATURES = [("apple carplay", "Apple CarPlay"), ("android auto", "Android Auto"), ("third row", "Third-row seating"),
    ("leather seats", "Leather seats"), ("leather-trimmed seats", "Leather seats"), ("leather upholstery", "Leather seats"), ("heated front seat", "Heated seats"), ("heated driver seat", "Heated seats"), ("navigation", "Navigation"),
    ("moonroof", "Sunroof"), ("sunroof", "Sunroof"), ("remote start", "Remote start"), ("adaptive cruise", "Adaptive cruise"),
    ("blind spot", "Blind-spot monitoring"), ("four wheel drive", "4WD"), ("all wheel drive", "AWD"), ("backup camera", "Backup camera"), ("rearview camera", "Backup camera"), ("bluetooth", "Bluetooth"),
    ("towing package", "Towing package"), ("trailer hitch", "Trailer hitch")]

def check(page, c):
    """Open the car's page: still listed? gallery photo count, advertised price, highlights."""
    try:
        page.goto(c["url"], wait_until="domcontentloaded", timeout=60000); page.wait_for_timeout(3000)
        t = page.inner_text("body")
    except Exception as e:
        print("  detail failed", c.get("stock"), e); return {"listed": False, "photos": 0}
    listed = "/Inventory/Details/" in page.url and c["vin"] in t
    photos = max([int(x) for x in re.findall(r"(\d+)\s+Photos", t)] or [0])
    m = re.search(r"(?<!Vehicle )\bPrice\s*\$\s*([\d,]+)", t)
    shown = int(m.group(1).replace(",", "")) if m else None
    ad = c["price"] + FEE
    if shown and shown != ad: print(f"  note {c['stock']}: site Price ${shown:,} vs expected ${ad:,}; using site Price")
    r = re.search(r"Vehicle Price\s*\$\s*([\d,]+)\s*\$\s*([\d,]+)", t)   # "Vehicle Price $29,999 $25,994" = regular, special
    regular = int(r.group(1).replace(",", "")) if r else None
    if regular and shown and regular <= shown - FEE: regular = None          # only a real regular price above the special
    try:
        photo = page.evaluate("""() => { const m = document.querySelector('meta[property="og:image"]'); if (m && m.content) return m.content;
            const i = [...document.images].map(x => x.currentSrc || x.src).find(s => /carsforsale\\.com/.test(s) && /\\.(jpe?g|png|webp)/i.test(s)); return i || ""; }""")
    except Exception: photo = ""
    low, feats = t.lower(), []
    for k, name in FEATURES:
        if k in low and name not in feats: feats.append(name)
    return {"listed": listed, "photos": photos, "ad_price": shown or ad, "regular": regular, "photo": photo, "fee": FEE, "features": feats[:5], "price_note": PRICE_NOTE}

def main():
    prev = ROOT / "ads" / "preview.md"
    if os.environ.get("GITHUB_EVENT_NAME") == "schedule" and prev.exists() and TODAY.strftime('%a %b %-d, %Y') in prev.read_text().splitlines()[0]:
        print("Today's run already done; nothing to do"); return   # backup schedule slots skip once a run succeeded
    e = Engine(STATE)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_context(user_agent=scraper.UA, viewport={"width": 1366, "height": 900}, ignore_https_errors=True).new_page()
        for attempt in range(1, 4):            # the site sometimes loads no cards; try 3 times, 5 minutes apart
            scraper.scrape_mine(page)
            mine = json.loads((ROOT / "docs/data/mine.json").read_text())
            fresh = [c for c in mine.values() if c.get("last_seen") == scraper.TODAY]
            if len(fresh) >= 0.5 * len(mine): break
            print(f"Inventory read failed (try {attempt} of 3)")
            if attempt < 3: time.sleep(300)
        else:
            browser.close()
            sys.exit("Inventory read failed 3 times; keeping yesterday's state, no picks")   # red run, so it gets noticed
        e.ingest({v: c for v, c in mine.items() if c.get("last_seen") == scraper.TODAY}, TODAY.isoformat())
        # today's picks, each checked on the website first
        details, picks = {}, []
        for kind, v in e.candidates():
            c = e.inv[v]
            if not c.get("price"): continue
            details[v] = check(page, c)
            ok, why = e.eligible(v, details)
            print(f"  {c['stock']} {e.ymm(c)}: {why}")
            if ok: picks.append((kind, v))
            if len(picks) == PER_DAY: break
        browser.close()
    e.save()                                   # inventory, history, drops, queue (dry run: no post log)
    # lineup for the next 6 days, simulated on a copy (unchecked cars get checked the morning they post)
    tmp = tempfile.mkdtemp(); shutil.copytree(STATE, tmp, dirs_exist_ok=True); sim = Engine(tmp)
    sim.record(TODAY.isoformat(), picks, details)
    est = {v: {"listed": True, "photos": 99, "fee": FEE, "ad_price": c["price"] + FEE} for v, c in sim.inv.items() if c.get("price")}
    lines = [f"# Ad engine dry run: {TODAY.strftime('%a %b %-d, %Y')}", "",
             f"Nothing is posted yet. {PER_DAY} A-stock cars a day, every day: price drops first (oldest first), then a rotation of the rest.",
             f"Inventory {len(e.inv)} cars, {sum(1 for c in e.inv.values() if c.get('stock','').startswith('A'))} A-stock. Price drops waiting: {len(e.queue)}.", "",
             "## Today's posts", ""]
    for kind, v in picks:
        q = next((q for q in e.queue if q["vin"] == v), None)
        lines += ["```", caption(e.inv[v], details[v], q), "```", ""]
    lines += ["## Lined up next (photos, sold status and price checked the morning they post)", ""]
    lineup = []
    for n in range(1, 7):
        d = (TODAY + datetime.timedelta(days=n)).isoformat(); day = {"date": d, "cars": []}; lineup.append(day)
        nxt, _ = sim.pick(d, est)
        lines.append(f"**{(TODAY + datetime.timedelta(days=n)).strftime('%a %b %-d')}**")
        for kind, v in nxt:
            c = sim.inv[v]; q = next((q for q in sim.queue if q["vin"] == v), None)
            tag = f"price drop -${q['reduced']:,}" if q else "rotation"
            lines.append(f"- {c['stock']} {sim.ymm(c)}, ${est[v]['ad_price']:,}, {tag}")
            day["cars"].append({"stock": c["stock"], "ymm": sim.ymm(c), "special": est[v]["ad_price"], "kind": "price drop" if q else "rotation", "url": c.get("url", "")})
        lines.append(""); sim.record(d, nxt, est)
    lines += ["## Price-drop history (last 30)", ""] + [f"- {d['date']}: {d['stock']} {d['ymm']} ${d['previous']+FEE:,} -> ${d['new']+FEE:,}" for d in e.drops[-30:][::-1]]
    (ROOT / "ads/preview.md").write_text("\n".join(lines) + "\n")
    today = []
    for kind, v in picks:
        c, d = e.inv[v], details[v]; q = next((q for q in e.queue if q["vin"] == v), None)
        today.append({"stock": c["stock"], "ymm": e.ymm(c), "miles": c.get("miles"), "url": c.get("url", ""), "photo": d.get("photo", ""),
                      "photos": d["photos"], "special": d["ad_price"], "regular": (d["regular"] + FEE) if d.get("regular") else None,
                      "kind": "price drop" if q else "rotation", "caption": caption(c, d, q)})
    (ROOT / "docs/data/ads.json").write_text(json.dumps({"date": TODAY.isoformat(), "dry_run": DRY_RUN, "per_day": PER_DAY,
        "inventory": len(e.inv), "a_stock": sum(1 for c in e.inv.values() if c.get("stock", "").startswith("A")),
        "drops_waiting": len(e.queue), "today": today, "lineup": lineup}, indent=1))
    print("\n".join(lines[:40]))

if __name__ == "__main__":
    main()
