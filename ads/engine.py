"""Automotive Connection ad engine: daily snapshot -> price history -> price-drop queue -> 3 picks -> captions.
Dry-run only: it publishes nothing. Input snapshots are the competitor monitor's mine.json (VIN -> car)."""
import json, pathlib, datetime

PER_DAY = 5
POST_DAYS = {0,1,2,3,4,5,6}   # every day (Ilya, Dec 13)
MIN_PHOTOS = 4

class Engine:
    def __init__(self, state_dir):
        self.dir = pathlib.Path(state_dir); self.dir.mkdir(parents=True, exist_ok=True)
        L = lambda n, d: json.loads((self.dir / n).read_text()) if (self.dir / n).exists() else d
        self.inv = L("inventory.json", {})          # current active cars
        self.hist = L("price_history.json", {})     # vin -> [{date, price}]
        self.drops = L("price_drops.json", [])      # every drop ever seen (permanent record)
        self.queue = L("drop_queue.json", [])       # unposted drops, oldest first
        self.log = L("post_log.json", [])           # every post made (or planned in dry run)
        self.cycle = L("rotation.json", [])         # VINs already posted in the current rotation
        self.events = []

    def save(self):
        for n, v in [("inventory.json", self.inv), ("price_history.json", self.hist), ("price_drops.json", self.drops),
                     ("drop_queue.json", self.queue), ("post_log.json", self.log), ("rotation.json", self.cycle)]:
            (self.dir / n).write_text(json.dumps(v, indent=1))

    # ---- step 1: daily snapshot ----
    def ingest(self, snap, date):
        if self.inv and len(snap) < 0.5 * len(self.inv):
            self.events.append(f"{date}: snapshot has only {len(snap)} cars, skipped as a bad read"); return
        gone = [v for v in self.inv if v not in snap]
        for v in gone:                                   # sold or removed: out of inventory, queue and rotation now
            self.events.append(f"{date}: {self.inv[v].get('stock')} {self.ymm(self.inv[v])} left inventory, removed")
            self.queue = [q for q in self.queue if q["vin"] != v]
            if v in self.cycle: self.cycle.remove(v)
        new_inv = {}
        for v, c in snap.items():
            price = c.get("price")
            h = self.hist.setdefault(v, [])
            last = h[-1]["price"] if h else None
            if price and price != last:
                h.append({"date": date, "price": price})
                if last and price < last:
                    d = {"date": date, "vin": v, "stock": c.get("stock", ""), "ymm": self.ymm(c),
                         "previous": last, "new": price, "reduced": last - price}
                    self.drops.append(d)
                    q = next((q for q in self.queue if q["vin"] == v), None)
                    if not d["stock"].upper().startswith("A"): pass   # recorded, but only A-stock is advertised
                    elif q:                                 # dropped again before posting: keep its place, update savings
                        q.update(new=price, reduced=q["previous"] - price, last_drop=date)
                    else:
                        self.queue.append({**d, "last_drop": date})
                elif last and price > last:               # price went up: savings no longer true
                    self.queue = [q for q in self.queue if q["vin"] != v]
                    self.events.append(f"{date}: {c.get('stock')} price raised {last}->{price}, taken off drop queue")
            new_inv[v] = c
        self.inv = new_inv
        self.queue.sort(key=lambda q: (q["date"], q["stock"]))

    @staticmethod
    def ymm(c): return f"{c.get('year','')} {c.get('make','')} {c.get('model','')}".strip()

    def eligible(self, v, details):
        c = self.inv.get(v)
        if not c or not c.get("stock", "").upper().startswith("A") or not c.get("price"): return False, "not A-stock/active/priced"
        d = details.get(v)
        if d is None: return None, "needs detail check"
        if d.get("sold") or not d.get("listed", True): return False, "sold or not listed"
        if d.get("photos", 0) < MIN_PHOTOS: return False, f"only {d.get('photos',0)} photos"
        return True, "ok"

    # ---- step 4: pick today's 3 ----
    def candidates(self):
        """Ordered list: drop queue oldest first, then fair rotation (never posted this cycle, oldest on lot first)."""
        out = [("price_drop", q["vin"]) for q in self.queue if q["vin"] in self.inv]
        posted_at = {}
        for p in self.log: posted_at[p["vin"]] = p["date"]
        rest = [v for v, c in self.inv.items() if c.get("stock", "").upper().startswith("A") and v not in self.cycle]
        rest.sort(key=lambda v: (posted_at.get(v, ""), self.inv[v].get("first_seen", ""), self.inv[v].get("stock", "")))
        out += [("rotation", v) for v in rest if v not in {x for _, x in out}]
        return out

    def pick(self, date, details):
        if datetime.date.fromisoformat(date).weekday() not in POST_DAYS: return [], [("-", "Sunday, no posts")]
        if any(p["date"] == date for p in self.log): return [], []   # never post twice in a day
        picks, skipped = [], []
        for kind, v in self.candidates():
            ok, why = self.eligible(v, details)
            if ok: picks.append((kind, v))
            elif ok is None: skipped.append((v, why)); break         # stop: need detail data before going further
            else: skipped.append((v, why))
            if len(picks) == PER_DAY: break
        return picks, skipped

    def record(self, date, picks, details):
        for kind, v in picks:
            c = self.inv[v]
            self.log.append({"date": date, "vin": v, "stock": c["stock"], "kind": kind, "price": details[v]["ad_price"]})
            self.queue = [q for q in self.queue if q["vin"] != v]
            self.cycle.append(v)
        rot = [v for v, c in self.inv.items() if c.get("stock", "").upper().startswith("A")]
        if rot and all(v in self.cycle for v in rot): self.cycle = []          # rotation finished, start over

def caption(c, d, drop, phone="(513) 960-7041"):
    """Post text. Prices as on the car's page plus the doc fee: regular (financing with us) and special (cash or own financing)."""
    ymm = Engine.ymm(c); fee = d.get("fee", 0)
    special = d["ad_price"]; regular = d.get("regular")
    lines = [f"SPECIAL PRICE: {ymm}" if regular else ymm]
    lines.append(f"Regular price ${regular + fee:,}. Special price ${special:,}." if regular else f"Special price ${special:,}.")
    lines.append(f"{c['miles']:,} miles | Stock #{c['stock']}")
    if d.get("features"): lines.append("Highlights: " + ", ".join(d["features"][:5]) + ".")
    lines.append(f"Come see it and take a test drive at Automotive Connection in Fairfield, OH. Call or text {phone}.")
    lines.append(f"Full details and all {d['photos']} photos: {c['url']}")
    lines.append(d.get("price_note", "Price includes dealer fees. Plus tax, title and registration."))
    tags = ["#AutomotiveConnection", "#FairfieldOH", "#CincinnatiCars", "#UsedCars", f"#{c['make'].replace(' ','').replace('-','')}"]
    lines.append(" ".join(tags))
    return "\n".join(lines)
