#!/usr/bin/env python3
"""Collect discounted products from Pakistani online stores. Standard library only.

Shopify stores publish /products.json with `price` and `compare_at_price`;
Daraz category pages answer with JSON. robots.txt is honoured for every request.
"""
import argparse, datetime as dt, html, json, re, sys, threading, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit

import classify

HERE = Path(__file__).resolve().parent
AGENT = "SastaBot/1.0"
KEEP_DAYS = 3        # if a store fails, keep its last good deals this long
MISTAKE = 85         # a bigger "discount" than this is nearly always a wrong price or an invented old price
MAX_PAGES = 100      # Shopify refuses anything past page*limit = 25,000
MULTI_BRAND = {"Bagallery", "Highfy"}     # stores whose `vendor` field is a real brand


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
    """Fetches politely: at most one request per `pause` seconds, however many threads use it."""
    def __init__(self, scheme="https", pause=1.0, cooldown=90):
        self.scheme, self.pause, self.cooldown, self.rules = scheme, pause, cooldown, {}
        self.lock, self.next, self.refused = threading.Lock(), 0.0, 0

    def turn(self):
        with self.lock:
            wait = self.next - time.monotonic()
            self.next = max(self.next, time.monotonic()) + self.pause
        if wait > 0:
            time.sleep(wait)

    def raw(self, url):
        req = urllib.request.Request(url, headers={"User-Agent": f"Mozilla/5.0 (compatible; {AGENT})", "Accept": "application/json,text/plain,*/*"})
        for attempt in range(3):
            if self.refused >= 3:       # several refusals in a row: we are not welcome now, stop asking
                raise Blocked("Not asked this time, because other stores had just refused us. Trying again later")
            self.turn()
            try:
                with urllib.request.urlopen(req, timeout=30) as r:
                    body = r.read().decode("utf-8", "replace")
                self.refused = 0
                return body
            except urllib.error.HTTPError as e:
                if e.code in (403, 430):    # Shopify's way of saying "too fast"
                    self.refused += 1
                    if (e.headers or {}).get("cf-mitigated") == "challenge":    # a bot check: never try to get around it
                        raise Blocked("The store is checking for bots, so we did not read it")
                    if attempt == 0 and self.refused < 3:
                        with self.lock:
                            self.next = time.monotonic() + self.cooldown
                        continue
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

    def text(self, url):
        if not self.allowed(url):
            raise Blocked("The store does not allow bots here")
        return self.raw(url)

    def json(self, url):
        return json.loads(self.text(url))


def number(v):
    try:
        return float(re.sub(r"[^\d.]", "", str(v or "")) or 0)
    except ValueError:
        return 0.0


SMALL = {"Socks", "Shoe care", "Caps and hats", "Shawls and scarves", "Sleepwear and innerwear", "Jewellery", "Wallets and belts"}
PART = re.compile(r"strap|chain|hanger|holder|organi[sz]er|flyer|zip ?lock|packing|cover|insole|heel (pad|cushion|protector|liner)|lace|keychain|pouch|patch|button|pack of|\bbelt\b|\btie\b|gloves?|mask|\bcap\b|sleeves?", re.I)


def believable(d):
    """False for prices no real product has: a Rs 6 handbag, or fabric priced by the inch.

    Sellers put such prices in to be seen first, so only cheap things (socks, spare parts) may be cheap."""
    if d["off"] >= MISTAKE or re.search("loose fabric", d["title"], re.I):
        return False
    floor = 30
    if d["type"] not in SMALL and not PART.search(d["title"]):
        floor = {"Clothing": 120, "Shoes": 150}.get(d["cat"], floor)
        floor = {"Bags": 200, "Watches": 150}.get(d["type"], floor)
    return d["now"] >= floor


def deal(store, pid, title, now, was, url, **more):
    if not 0 < now < was:
        return None
    off = int((1 - now / was) * 100)
    if not 1 <= off < MISTAKE:
        return None
    return {"id": f"{store}:{pid}", "store": store, "title": title.strip()[:140], "now": round(now), "was": round(was), "off": off, "url": url, **more}


def shopify(web, name, domain, cat, sex=""):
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
            tags = p.get("tags") or []
            tags = " , ".join(tags) if isinstance(tags, list) else tags
            ptype, vendor = p.get("product_type") or "", p.get("vendor") or ""
            kind, typ = classify.product(ptype, p["title"], cat, tags)
            sizes, shades = classify.options(p, variants)
            d = deal(name, p["id"], p["title"], number(best["price"]), number(best["compare_at_price"]), f"https://{domain}/products/{p['handle']}",
                     img=img, cat=kind, type=typ, sizes=sizes[:20],
                     sex=classify.audience(p["title"], f"{ptype} , {vendor}", tags, re.sub("-bra$", "", p["handle"]) if cat == "Shoes" else p["handle"], default=sex if kind in ("Clothing", "Shoes", "Bags and accessories") else ""),
                     colours=[] if kind == "Beauty" else classify.colours(" , ".join([p["title"], *shades])),
                     brand=vendor if name in MULTI_BRAND else "")
            if d:
                out[d["id"]] = d
    else:
        truncated = True
    if not seen:
        raise ValueError("product list is empty")
    return list(out.values()), seen, truncated


VARIANT = re.compile(r'"selectedVariant":(\{"id":"gid.*?"product":\{"handle":"[^"]+","title":"(?:[^"\\]|\\.)*"\}\})')


def pages(web, name, domain, cat):
    """A Shopify store without /products.json (Cougar): read the category pages its home page links to.

    Each page shows 20 products and holds the sizes in stock with new and old price."""
    base = f"{web.scheme}://{domain}"
    links = sorted(set(re.findall(r'href="/collections/((?:men|women|boys|girls|toddler|junior)-[a-z0-9-]+|[a-z-]*sale)"', web.text(base + "/"))))
    found, errors = {}, []
    for link in links:
        try:
            page = web.text(f"{base}/collections/{link}")
        except Blocked:
            raise
        except OSError as e:
            errors.append(e)
            continue
        page = html.unescape(html.unescape(page))
        for m in VARIANT.finditer(page):
            try:
                v = json.loads(m[1])
            except ValueError:
                continue
            p = found.setdefault(v["product"]["handle"], {"title": v["product"]["title"], "variants": {}, "links": [], "img": ""})
            p["variants"][v["id"]] = v
            if link not in p["links"]:
                p["links"].append(link)
        for h, img in re.findall(r'href="/products/([^"?]+)"[^>]*><img[^>]*?\ssrc="(https://cdn\.shopify\.com/[^"]+)"', page):
            if h in found and not found[h]["img"]:
                found[h]["img"] = re.sub(r"&(width|height|crop)=[^&]*", "", img)
    if not found:
        raise errors[0] if errors else ValueError("product list is empty")
    out = []
    for handle, p in found.items():
        amount = lambda v, k: number((v.get(k) or {}).get("amount"))
        good = [v for v in p["variants"].values() if v.get("availableForSale") and 0 < amount(v, "price") < amount(v, "compareAtPrice")]
        if not good:
            continue
        best = min(good, key=lambda v: amount(v, "price") / amount(v, "compareAtPrice"))
        pick = lambda key: list(dict.fromkeys(o["value"] for v in good for o in v["selectedOptions"] if o["name"].upper().startswith(key)))
        words = " , ".join(p["links"])
        kind, typ = classify.product("", p["title"], cat, words)
        sex = classify.audience(" , ".join(pick("GENDER"))) or classify.audience(p["title"], words)
        out.append(deal(name, handle, p["title"], amount(best, "price"), amount(best, "compareAtPrice"), f"https://{domain}/products/{handle}",
                        img=p["img"], cat=kind, type=typ, sizes=list(dict.fromkeys(filter(None, map(classify.size, pick("SIZE")))))[:20], sex=sex,
                        colours=[] if kind == "Beauty" else classify.colours(" , ".join([p["title"], *pick("COLO")])), brand=""))
    return [d for d in out if d], len(found), True


DARAZ_KINDS = [
    ("Shoes", "shoes"), ("Beauty", "hair-care|fragrances|^personal-care"),
    ("Electronics", "phone|tablet|laptop|monitor|headset|earbud|audio|speaker|smart-watch|gaming|networking|television|refrigerator|washing|conditioner|microwave|fans|heaters|appliance|vacuum|generator"),
    ("Home", "cookware|bakeware|furniture|lighting|bath"),
    ("Clothing", "clothing|jackets|jeans"), ("Bags and accessories", "watches|bags|luggage|sunglasses|jewellery"),
]


def daraz(web, categories, pages=5, domain="www.daraz.pk", old=(), read=None, now=None):
    """Read category pages. Daraz's robots.txt forbids /catalog/ (search), so search is never used.

    Daraz may stop answering part way. So the categories read longest ago go first, we stop when it
    refuses, and deals from categories not read this time stay for KEEP_DAYS with their own date.
    `read` maps category -> when it was last read, and is updated here."""
    read = {} if read is None else read
    now = now or dt.datetime.now(dt.timezone.utc)
    stamp = now.isoformat(timespec="minutes")
    categories = sorted(categories, key=lambda c: read.get(c, ""))
    refused = []
    def one(slug):
        found, seen = [], set()
        kind = next((k for k, pat in DARAZ_KINDS if re.search(pat, slug)), "Other")
        for page in range(1, pages + 1):
            if len(refused) >= 3:
                return found, seen, Blocked("Daraz stopped answering")
            try:
                for _ in range(2):   # Daraz sometimes answers page 2 with page 1 again; ask once more
                    items = web.json(f"{web.scheme}://{domain}/{slug}/?ajax=true&page={page}").get("mods", {}).get("listItems") or []
                    if not items or any(p.get("itemId") not in seen for p in items):
                        break
            except (OSError, ValueError) as e:   # one category failing must not lose the others
                refused.append(e)
                return found, seen, e
            seen |= {p.get("itemId") for p in items}
            for p in items:
                url = p.get("itemUrl", "")
                url = "https:" + url if url.startswith("//") else url
                rating, title = number(p.get("ratingScore")), p.get("name", "")
                baby = "kids" if re.search("toys|baby|diapers", slug) else ""
                d = deal("Daraz", p.get("itemId") or p.get("nid"), title, number(p.get("price")), number(p.get("originalPrice")), url,
                         img=p.get("image", ""), cat=kind, type=classify.product(slug, title, kind)[1], sizes=[],
                         sex=classify.audience(title, slug, baby), colours=[] if kind == "Beauty" else classify.colours(title),
                         brand="" if p.get("brandName", "No Brand") in ("No Brand", "") else p["brandName"], rate=round(rating, 1),
                         info=", ".join(x for x in (f"{p['review']} reviews" if p.get("review") else "", p.get("sellerName", "")) if x))
                if d:
                    d["src"], d["at"] = slug, stamp
                if d and p.get("inStock", True) and url.startswith("https://"):
                    found.append(d)
            if len(items) < 40:
                break
        return found, seen, None

    if not web.allowed(f"{web.scheme}://{domain}/{categories[0]}/?ajax=true&page=1"):
        raise Blocked("The store does not allow bots here")
    with ThreadPoolExecutor(4) as pool:
        parts = list(pool.map(one, categories))
    errors = [e for *_, e in parts if e]
    seen = len(set().union(*(s for _, s, _ in parts)))
    if not seen:
        raise errors[0] if errors else ValueError("no products found")
    done = {c for c, (*_, e) in zip(categories, parts) if not e}
    read.update({c: stamp for c in done})
    print(f"Daraz: {len(done)}/{len(categories)} categories OK {refused[0]!r}"[:200] if refused else f"Daraz: {len(done)}/{len(categories)} categories OK")
    limit = (now - dt.timedelta(days=KEEP_DAYS)).isoformat(timespec="minutes")
    deals = {d["id"]: d for d in old if d.get("src") not in done and d.get("at", "") >= limit}
    deals.update({d["id"]: d for ds, *_ in parts for d in ds})
    return list(deals.values()), seen, True


def load(path, default):
    return json.loads(path.read_text()) if path.exists() else default


def reason(e):
    if isinstance(e, Blocked):
        return str(e)
    if isinstance(e, urllib.error.HTTPError):
        return "This store has no public product list" if e.code == 404 else f"The store refused (HTTP {e.code})"
    if isinstance(e, json.JSONDecodeError):
        return "This store has no public product list"
    if isinstance(e, (urllib.error.URLError, TimeoutError, ConnectionError)):
        return "Could not reach the website"
    return f"Problem: {e}"[:120]


def run(cfg, data, web, now=None, merge=False, daraz_web=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    today = now.date().isoformat()
    old_deals = load(data / "deals.json", [])
    old_meta = {s["name"]: s for s in load(data / "meta.json", {}).get("stores", [])}
    history = load(data / "history.json", {})

    read = dict(old_meta.get("Daraz", {}).get("read", {}))
    jobs = [(s[0], s[1], lambda s=s: shopify(web, *s)) for s in cfg["shopify"]]
    jobs += [(s[0], s[1], lambda s=s: pages(web, *s)) for s in cfg.get("pages", [])]
    if cfg.get("daraz_categories"):
        jobs.append(("Daraz", "www.daraz.pk", lambda: daraz(daraz_web or web, cfg["daraz_categories"], cfg.get("daraz_pages", 5),
                     old=[d for d in old_deals if d["store"] == "Daraz"], read=read, now=now)))

    order = [j[0] for j in jobs]
    # Longest unread store first. Stores we could never read go last: three refusals in a row end the round,
    # and theirs must not cost us the stores that do answer.
    jobs.sort(key=lambda j: (not old_meta.get(j[0], {}).get("checked"), old_meta.get(j[0], {}).get("checked", "")))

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
        results = sorted(pool.map(one, jobs), key=lambda r: order.index(r[0]["name"]))

    results += [({"name": n, "url": f"https://{d}", "ok": False, "products": 0, "deals": 0, "partial": False, "checked": "", "error": why}, [])
                for n, d, why in cfg.get("unread", [])]     # known to be unreadable: listed with a link, never asked
    done = {s["name"] for s, _ in results}
    if merge:       # --only: leave every other store as it was
        results += [(s, [d for d in old_deals if d["store"] == n]) for n, s in old_meta.items() if n not in done]
    deals = [d for _, ds in results for d in ds if believable(d)]
    current = {}
    for d in deals:
        if not d.get("sex"):
            d["sex"] = classify.code_audience(d["store"], d["url"])
        first, low, last = history.get(d["id"], [today, d["now"], d["now"]])
        d["since"] = first
        d["lowest"] = d["now"] <= low and first < today
        d["dropped"] = max(0, last - d["now"])
        current[d["id"]] = [first, min(low, d["now"]), d["now"]]
    deals.sort(key=lambda d: (-d["off"], -(d["was"] - d["now"]), d["id"]))
    stores = [s for s, _ in results]
    for s in stores:
        s["deals"] = sum(d["store"] == s["name"] for d in deals)
    for s in stores:
        if s["name"] == "Daraz":
            s["read"] = read
            s["oldest"] = min((d["at"] for d in deals if d.get("at")), default=s["checked"])
    if not any(s["ok"] for s in stores if s["name"] in done):
        for s in stores:
            print(f"{s['name']:20} FAIL {s['error']}")
        sys.exit("No store could be read; the old data is unchanged.")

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
        cfg["pages"] = [s for s in cfg.get("pages", []) if s[0].lower() in want]
        cfg["unread"] = []
        if "daraz" not in want:
            cfg["daraz_categories"] = []
    run(cfg, a.data, Web(), merge=bool(a.only), daraz_web=Web(pause=0.5))
