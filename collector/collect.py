#!/usr/bin/env python3
"""Collect discounted products from Pakistani online stores. Standard library only.

Shopify stores publish /products.json with `price` and `compare_at_price`;
Daraz category pages answer with JSON. robots.txt is honoured for every request.
"""
import argparse, datetime as dt, json, re, sys, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote, urlsplit

HERE = Path(__file__).resolve().parent
AGENT = "SastaBot/1.0"
KEEP_DAYS = 3        # if a store fails, keep its last good deals this long
MISTAKE = 95         # "Rs 99,999,999, now Rs 200" is a placeholder price, not a sale
MAX_PAGES = 100      # Shopify refuses anything past page*limit = 25,000
KINDS = [
    ("Jootay", r"shoe|sneaker|sandal|heel|slipper|footwear|loafer|khussa|pump|chappal|boot"),
    ("Beauty", r"makeup|lipstick|serum|cream|perfume|fragrance|skin|shampoo|cosmetic|lotion|beauty"),
    ("Electronics", r"phone|laptop|earbud|headphone|charger|power bank|smart ?watch|\btv\b|led tv|camera|speaker"),
    ("Bags aur accessories", r"\bbag|handbag|wallet|clutch|jewel|earring|necklace|belt|watch|sunglass"),
    ("Ghar", r"bed ?sheet|bedding|towel|cushion|curtain|kitchen|cookware|furniture|home|duvet|comforter"),
    ("Kapray", r"shirt|suit|kurta|trouser|jean|dress|jacket|sweater|hoodie|coat|shawl|lawn|khaddar|unstitched|stitched|polo|cloth"),
]


class Blocked(Exception):
    pass


def robots(text):
    """Rules of the `User-agent: *` groups as (allowed, pattern). Handles * and $, which urllib.robotparser ignores."""
    rules, agents, open_group = [], set(), False
    for line in text.splitlines():
        key, _, value = line.split("#")[0].partition(":")
        key, value = key.strip().lower(), value.strip()
        if key == "user-agent":
            agents = (agents if open_group else set()) | {value.lower()}
            open_group = True
        elif key in ("allow", "disallow"):
            open_group = False
            if "*" in agents and value:
                rules.append((key == "allow", value))
    return rules


class Web:
    def __init__(self, scheme="https", pause=0.6):
        self.scheme, self.pause, self.rules = scheme, pause, {}

    def raw(self, url):
        req = urllib.request.Request(url, headers={"User-Agent": f"Mozilla/5.0 (compatible; {AGENT})", "Accept": "application/json,text/plain,*/*"})
        for attempt in range(3):
            try:
                with urllib.request.urlopen(req, timeout=30) as r:
                    return r.read().decode("utf-8", "replace")
            except urllib.error.HTTPError as e:
                if e.code not in (429, 500, 502, 503, 504) or attempt == 2:
                    raise
                wait = e.headers.get("Retry-After", "")
                time.sleep(min(int(wait), 60) if wait.isdigit() else 3 * (attempt + 1))

    def allowed(self, url):
        parts = urlsplit(url)
        if parts.netloc not in self.rules:
            try:
                text = self.raw(f"{self.scheme}://{parts.netloc}/robots.txt")
            except urllib.error.HTTPError as e:
                if e.code in (401, 403) or e.code >= 500:
                    raise
                text = ""        # no robots.txt: nothing is forbidden
            self.rules[parts.netloc] = robots(text)
        path = parts.path + ("?" + parts.query if parts.query else "")
        hits = [(len(p), ok) for ok, p in self.rules[parts.netloc] if re.match(".*".join(map(re.escape, p.rstrip("$").split("*"))) + ("$" if p.endswith("$") else ""), path)]
        return max(hits)[1] if hits else True

    def json(self, url):
        if not self.allowed(url):
            raise Blocked("robots.txt ijazat nahi deta")
        body = self.raw(url)
        time.sleep(self.pause)
        return json.loads(body)


def number(v):
    try:
        return float(re.sub(r"[^\d.]", "", str(v or "")) or 0)
    except ValueError:
        return 0.0


def kind(text, default):
    for name, pattern in KINDS:
        if re.search(pattern, text, re.I):
            return name
    return default


def deal(store, pid, title, typ, now, was, url, img="", sizes=(), extra=""):
    if not (0 < now < was):
        return None
    off = int((1 - now / was) * 100)
    if not 1 <= off < MISTAKE:
        return None
    if re.search(r"loose fabric", title, re.I):
        extra = "Khula kapra: qeemat choti unit ki ho sakti hai"
    return {"id": f"{store}:{pid}", "store": store, "title": title.strip()[:140], "cat": typ, "now": round(now), "was": round(was),
            "off": off, "url": url, "img": img, "sizes": list(sizes)[:12], "info": extra}


def shopify(web, name, domain, cat):
    out, seen, truncated = {}, 0, False
    for page in range(1, MAX_PAGES + 1):
        items = web.json(f"{web.scheme}://{domain}/products.json?limit=250&page={page}").get("products", [])
        if not items:        # a short page is not always the last one, an empty page is
            break
        seen += len(items)
        for p in items:
            variants = [v for v in p.get("variants", []) if v.get("available", True) and 0 < number(v.get("price")) < number(v.get("compare_at_price"))]
            if not variants:
                continue
            best = min(variants, key=lambda v: number(v["price"]) / number(v["compare_at_price"]))
            img = ((p.get("images") or [{}])[0]).get("src", "")
            sizes = dict.fromkeys(v.get("title", "") for v in variants if v.get("title") != "Default Title")
            d = deal(name, p["id"], p["title"], kind(f"{p.get('product_type', '')} {p['title']}", cat), number(best["price"]), number(best["compare_at_price"]),
                     f"https://{domain}/products/{p['handle']}", img, sizes)
            if d:
                out[d["id"]] = d
    else:
        truncated = True
    if not seen:
        raise ValueError("product list khaali hai")
    return list(out.values()), seen, truncated


DARAZ_KINDS = [
    ("Jootay", "shoes"), ("Beauty", "hair-care|fragrances|personal-care"),
    ("Electronics", "phone|tablet|laptop|monitor|headset|earbud|audio|speaker|smart-watch|gaming|networking|television"),
    ("Ghar", "refrigerator|washing|conditioner|microwave|fans|heaters|appliance|vacuum|generator|cookware|bakeware|furniture|lighting|bath"),
    ("Kapray", "clothing|jackets|jeans"), ("Bags aur accessories", "watches|bags|luggage|sunglasses|jewellery"),
]


def daraz(web, categories, pages=5, domain="www.daraz.pk"):
    """Read category pages. Daraz's robots.txt forbids /catalog/ (search), so search is never used."""
    def one(slug):
        found, seen = [], set()
        typ = next((k for k, pat in DARAZ_KINDS if re.search(pat, slug)), "Doosri cheezein")
        for page in range(1, pages + 1):
            try:
                for _ in range(2):   # Daraz sometimes answers page 2 with page 1 again; ask once more
                    items = web.json(f"{web.scheme}://{domain}/{slug}/?ajax=true&page={page}").get("mods", {}).get("listItems") or []
                    if not items or any(p.get("itemId") not in seen for p in items):
                        break
            except (OSError, ValueError) as e:   # one category failing must not lose the others
                return found, seen, e
            seen |= {p.get("itemId") for p in items}
            for p in items:
                url = p.get("itemUrl", "")
                url = "https:" + url if url.startswith("//") else url
                rating = number(p.get("ratingScore"))
                info = [f"{rating:.1f}/5 rating" if rating else "", f"{p['review']} reviews" if p.get("review") else "", p.get("sellerName", "")]
                d = deal("Daraz", p.get("itemId") or p.get("nid"), p.get("name", ""), typ, number(p.get("price")), number(p.get("originalPrice")),
                         url, p.get("image", ""), (), ", ".join(x for x in info if x))
                if d and p.get("inStock", True) and url.startswith("https://"):
                    found.append(d)
            if len(items) < 40:
                break
        return found, seen, None

    if not web.allowed(f"{web.scheme}://{domain}/{categories[0]}/?ajax=true&page=1"):
        raise Blocked("robots.txt ijazat nahi deta")
    with ThreadPoolExecutor(4) as pool:
        parts = list(pool.map(one, categories))
    errors = [e for *_, e in parts if e]
    seen = len(set().union(*(s for _, s, _ in parts)))
    if not seen:
        raise errors[0] if errors else ValueError("koi product nahi mila")
    print(f"Daraz: {len(categories) - len(errors)}/{len(categories)} categories theek")
    return list({d["id"]: d for ds, *_ in parts for d in ds}.values()), seen, True


def load(path, default):
    return json.loads(path.read_text()) if path.exists() else default


def reason(e):
    if isinstance(e, Blocked):
        return str(e)
    if isinstance(e, urllib.error.HTTPError):
        return "Yeh public product list nahi deta" if e.code == 404 else f"Store ne mana kiya (HTTP {e.code})"
    if isinstance(e, json.JSONDecodeError):
        return "Yeh public product list nahi deta"
    if isinstance(e, (urllib.error.URLError, TimeoutError, ConnectionError)):
        return "Website tak pohanch nahi hui"
    return f"Masla: {e}"[:120]


def run(cfg, data, web, now=None, merge=False):
    now = now or dt.datetime.now(dt.timezone.utc)
    today = now.date().isoformat()
    old_deals = load(data / "deals.json", [])
    old_meta = {s["name"]: s for s in load(data / "meta.json", {}).get("stores", [])}
    history = load(data / "history.json", {})

    jobs = [(n, d, lambda n=n, d=d, c=c: shopify(web, n, d, c)) for n, d, c in cfg["shopify"]]
    if cfg.get("daraz_categories"):
        jobs.append(("Daraz", "www.daraz.pk", lambda: daraz(web, cfg["daraz_categories"], cfg.get("daraz_pages", 5))))

    def one(job):
        name, domain, fn = job
        try:
            deals, seen, partial = fn()
            return {"name": name, "url": f"https://{domain}", "ok": True, "products": seen, "deals": len(deals), "partial": partial, "checked": now.isoformat(timespec="minutes"), "error": ""}, deals
        except Exception as e:      # one broken store must not stop the others
            last = old_meta.get(name, {}).get("checked", "")
            fresh = last and now - dt.datetime.fromisoformat(last) <= dt.timedelta(days=KEEP_DAYS)
            kept = [d for d in old_deals if d["store"] == name] if fresh else []
            return {"name": name, "url": f"https://{domain}", "ok": False, "products": 0, "deals": len(kept), "partial": False, "checked": last, "error": reason(e)}, kept

    with ThreadPoolExecutor(6) as pool:
        results = list(pool.map(one, jobs))

    done = {s["name"] for s, _ in results}
    if merge:       # --only: leave every other store as it was
        results += [(s, [d for d in old_deals if d["store"] == n]) for n, s in old_meta.items() if n not in done]
    deals = [d for _, ds in results for d in ds if d["off"] < MISTAKE]
    current = {}
    for d in deals:
        first, low, last = history.get(d["id"], [today, d["now"], d["now"]])
        d["since"] = first
        d["lowest"] = d["now"] <= low and first < today
        d["dropped"] = max(0, last - d["now"])
        current[d["id"]] = [first, min(low, d["now"]), d["now"]]
    deals.sort(key=lambda d: (-d["off"], -(d["was"] - d["now"]), d["id"]))
    stores = [s for s, _ in results]
    if not any(s["ok"] for s in stores if s["name"] in done):
        for s in stores:
            print(f"{s['name']:20} FAIL {s['error']}")
        sys.exit("Koi store nahi khula; purana data waisa hi chhor diya.")

    data.mkdir(parents=True, exist_ok=True)
    write = lambda n, t: (data / n).write_text(t, encoding="utf-8")
    lines = lambda xs: "[\n" + ",\n".join(json.dumps(x, ensure_ascii=False, separators=(",", ":")) for x in xs) + "\n]\n"
    slim = [{k: v for k, v in d.items() if v} for d in deals]
    write("deals.json", lines(slim))
    write("top.json", lines(slim[:300]))      # shown at once while the full list loads
    write("meta.json", json.dumps({"updated": now.isoformat(timespec="minutes"), "stores": stores}, ensure_ascii=False, indent=1))
    write("history.json", json.dumps({**history, **current}, separators=(",", ":")))
    for s in stores:
        print(f"{s['name']:20} {'OK  ' if s['ok'] else 'FAIL'} products={s['products']} deals={s['deals']} {s['error']}")
    return deals, stores


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--data", type=Path, default=HERE.parent / "site" / "data")
    a.add_argument("--only", help="comma separated store names")
    a = a.parse_args()
    cfg = json.loads((HERE / "stores.json").read_text())
    if a.only:
        want = {x.strip().lower() for x in a.only.split(",")}
        cfg["shopify"] = [s for s in cfg["shopify"] if s[0].lower() in want]
        if "daraz" not in want:
            cfg["daraz_categories"] = []
    run(cfg, a.data, Web(), merge=bool(a.only))
