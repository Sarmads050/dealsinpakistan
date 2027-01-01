import datetime as dt, json, sys, tempfile, threading, unittest, unittest.mock
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "collector"))
import classify, collect

def prod(i, now, was, avail=True):
    return {"id": i, "title": f"Lawn Suit {i}", "handle": f"p{i}", "product_type": "", "images": [], "tags": ["Lawn"], "vendor": "x", "options": [{"name": "Size"}, {"name": "Color"}], "variants": [{"title": "M", "option1": "Medium", "option2": "Navy", "price": now, "compare_at_price": was, "available": avail}]}

class H(BaseHTTPRequestHandler):
    down = False
    hits = 0
    price = "500.00"
    def log_message(self, *a): pass
    def do_GET(self):
        code, body = 200, ""
        if self.path == "/robots.txt": body = "User-agent: *\nDisallow: /*page=9"
        elif "/shoes/" in self.path:
            H.hits += 1      # page 2 first repeats page 1, then answers properly
            n = 0 if H.hits <= 2 else 40
            body = json.dumps({"mods": {"listItems": [{"itemId": str(n + i), "name": "Shoe", "price": "50", "originalPrice": "100", "inStock": True, "itemUrl": f"//www.daraz.pk/products/i{n + i}.html"} for i in range(40)]}})
        elif H.down: code = 404
        elif "page=1" in self.path: body = json.dumps({"products": [prod(1, H.price, "1000.00"), prod(2, "900", None), prod(3, "100", "1000", False)]})
        elif "page=2" in self.path: body = json.dumps({"products": [prod(4, "250", "1000"), prod(5, "1000", "1000"), prod(6, "200", "99999999")]})
        else: body = json.dumps({"products": []})
        self.send_response(code); self.end_headers(); self.wfile.write(body.encode())

class T(unittest.TestCase):
    def test_all(self):
        srv = HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        host = f"127.0.0.1:{srv.server_port}"
        cfg = {"shopify": [["Shop", host, "Clothing", "F"]]}
        with tempfile.TemporaryDirectory() as t:
            t, web, day = Path(t), collect.Web("http", 0, 0), dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)
            deals, stores = collect.run(cfg, t, web, day)
            # sorted by discount; short page does not stop paging; sold out and undiscounted skipped
            self.assertEqual([(d["id"], d["off"]) for d in deals], [("Shop:4", 75), ("Shop:1", 50)])
            self.assertEqual(stores[0]["products"], 6)
            self.assertEqual([deals[0][k] for k in ("sex", "cat", "type", "sizes", "colours")], ["F", "Clothing", "Suits and sets", ["M"], ["Blue"]])
            H.price = "400.00"
            deals, _ = collect.run(cfg, t, web, day + dt.timedelta(days=1))
            d = deals[1]
            self.assertEqual((d["off"], d["dropped"], d["lowest"], d["since"]), (60, 100, True, "2026-01-01"))
            # all stores down: old data stays untouched
            H.down = True
            with self.assertRaises(SystemExit): collect.run(cfg, t, web, day + dt.timedelta(days=2))
            self.assertEqual(len(json.loads((t / "deals.json").read_text())), 2)
        r = collect.robots("User-agent: Bad\nDisallow: /\n\nUser-agent: *\nDisallow: /a\nAllow: /a/b$")
        self.assertEqual(r, [(False, "/a"), (True, "/a/b$")])
        deals, seen, _ = collect.daraz(web, ["shoes"], 2, host)
        self.assertEqual((len(deals), seen, H.hits, deals[0]["cat"]), (80, 80, 3, "Shoes"))
        with self.assertRaises(collect.Blocked): web.json(f"http://{host}/x?a=1&page=9")
        srv.shutdown()

class Slow(unittest.TestCase):
    def test_never_read_stores_go_last(self):
        asked = []
        real, collect.shopify = collect.shopify, lambda web, name, *a: (asked.append(name), ([], 1, False))[1]
        try:
            with tempfile.TemporaryDirectory() as t:
                t = Path(t)
                (t / "meta.json").write_text(json.dumps({"stores": [{"name": "New", "checked": ""}, {"name": "B", "checked": "2026-12-31T11:00+00:00"}, {"name": "A", "checked": "2026-12-30T11:00+00:00"}]}))
                pool, collect.ThreadPoolExecutor = collect.ThreadPoolExecutor, lambda n: pool(1)
                try:
                    _, stores = collect.run({"shopify": [["New", "n", "Shoes"], ["B", "b", "Shoes"], ["A", "a", "Shoes"]], "unread": [["Closed", "c.pk", "No list."]]}, t, None)
                finally:
                    collect.ThreadPoolExecutor = pool
        finally:
            collect.shopify = real
        self.assertEqual(asked, ["A", "B", "New"])
        self.assertEqual((stores[-1]["name"], stores[-1]["error"]), ("Closed", "No list."))

    def test_stops_when_refused(self):
        calls = []
        def refuse(*a, **k):
            calls.append(1)
            raise collect.urllib.error.HTTPError("u", 403, "no", {}, None)
        web = collect.Web(pause=0, cooldown=0)
        with unittest.mock.patch("urllib.request.urlopen", refuse):
            for _ in range(5):
                with self.assertRaises((collect.Blocked, collect.urllib.error.HTTPError)): web.raw("https://x/")
        self.assertEqual(len(calls), 3)

class Partial(unittest.TestCase):
    def test_daraz_stops_and_keeps_old(self):
        now = collect.dt.datetime(2027, 1, 5, tzinfo=collect.dt.timezone.utc)
        calls = []
        class W:
            scheme = "https"
            def allowed(self, url): return True
            def json(self, url):
                calls.append(url)
                if "/new/" in url:
                    return {"mods": {"listItems": [{"itemId": "1", "name": "Mug", "price": "50", "originalPrice": "100", "itemUrl": "//x/1"}]}}
                raise ValueError("captcha")
        old = [{"id": f"Daraz:{i}", "src": s, "at": a} for i, s, a in [("2", "a", "2027-01-04T00:00+00:00"), ("3", "a", "2027-01-01T00:00+00:00"), ("4", "new", "2027-01-04T00:00+00:00")]]
        read = {"a": "2027-01-04", "b": "2027-01-04", "c": "2027-01-04", "d": "2027-01-04"}
        deals, _, _ = collect.daraz(W(), ["a", "b", "c", "d", "new"], old=old, read=read, now=now)
        self.assertEqual(sorted(d["id"] for d in deals), ["Daraz:1", "Daraz:2"])
        self.assertIn("/new/", calls[0] + calls[1] + calls[2] + calls[3])
        self.assertEqual(read["new"], "2027-01-05T00:00+00:00")

class Codes(unittest.TestCase):
    def test_names(self):
        k = collect.classify
        self.assertEqual([k.product("", x, "Clothing")[1] for x in ["BROWN LEATHER JACKET", "Dress Pant Khaki", "Eyebrow pencil", "Maxi dress"]],
                         ["Jackets and coats", "Trousers and shorts", "Makeup", "Dresses"])
        self.assertEqual([k.size(x) for x in ["UK 8 - US 9 - EU 42", "Large", "40/7"]], ["42", "L", "40"])

    def test_codes(self):
        f = lambda s, h: collect.classify.code_audience(s, "https://x/products/" + h)
        self.assertEqual([f("Gul Ahmed", "loose-fit-tees-mn-ts-ss25-030"), f("Gul Ahmed", "sweater-wm-swt-ws26-059"), f("Gul Ahmed", "gift-box"),
                          f("J. Junaid Jamshed", "green-kurta-jjkpa3393"), f("J. Junaid Jamshed", "printed-3pc-jlu264381u"), f("Breakout", "26fmd416-lbu"),
                          f("Bata", "m-1")], ["M", "F", "", "M", "", "M", ""])

class C(unittest.TestCase):
    def test_audience(self):
        a = collect.classify.audience
        self.assertEqual([a("Women's Shirt"), a("Men Polo"), a("Boys Tee", "Men"), a("Watch for Men & Women"), a("Mug"), a("Handbag for Girls and Ladies"), a("Suit", "Mens_SP"), a("Shirt", default="F")], ["F", "M", "K", "MF", "", "F", "M", "F"])
    def test_words(self):
        c = collect.classify
        self.assertEqual(c.product("", "Cream Bootcut Jeans", "Clothing"), ("Clothing", "Jeans"))
        self.assertEqual(c.product("", "Belted Coat", "Clothing"), ("Clothing", "Jackets and coats"))
        self.assertEqual([c.size(x) for x in ("X-Large", "40/7", "small", "EUR 42", "UK 8")], ["XL", "40", "S", "42", "UK 8"])

class Pages(unittest.TestCase):
    def test_cougar(self):
        import html, json
        v = lambda i, size, was: json.dumps({"selectedVariant": {"id": f"gid://shopify/ProductVariant/{i}", "availableForSale": True,
            "selectedOptions": [{"name": "SIZE", "value": size}, {"name": "COLOR", "value": "Black"}, {"name": "GENDER", "value": "Men"}],
            "price": {"amount": "500.0"}, "compareAtPrice": was and {"amount": was}, "product": {"handle": "bomber" if was else "plain", "title": "Bomber Jacket"}}}, separators=(",", ":"))
        page = '<a class="x" href="/products/bomber" data-x="1"><img alt="" src="https://cdn.shopify.com/a.webp?v=1&amp;width=100&amp;crop=center" /></a>' + "".join(f'<input value="{html.escape(x)}"/>' for x in (v(1, "M", "1000.0"), v(2, "L", "1000.0"), v(3, "M", None)))
        class W:
            scheme = "https"
            def text(self, url): return '<a href="/collections/men-jackets">' if url.endswith(".pk/") else page
        deals, seen, _ = collect.pages(W(), "Cougar", "cougar.com.pk", "Clothing")
        self.assertEqual((seen, len(deals)), (2, 1))
        d = deals[0]
        self.assertEqual((d["off"], d["sizes"], d["sex"], d["type"], d["img"]), (50, ["M", "L"], "M", "Jackets and coats", "https://cdn.shopify.com/a.webp?v=1"))

class Believable(unittest.TestCase):
    def test_prices(self):
        f = lambda title, type, cat, now, off=50: collect.believable({"title": title, "type": type, "cat": cat, "now": now, "off": off})
        self.assertEqual([f("Handbag for Girls Tote Bag", "Bags", "Bags and accessories", 6), f("3 Piece Printed Loose Fabric", "Unstitched fabric", "Clothing", 5),
                          f("Tote bag", "Bags", "Bags and accessories", 900, 94), f("Lens case", "Other beauty", "Beauty", 5)], [False] * 4)
        self.assertEqual([f("Ankle Socks", "Socks", "Clothing", 99), f("Bag strap", "Bags", "Bags and accessories", 66), f("Slippers", "Sandals and slippers", "Shoes", 269),
                          f("Handbag", "Bags", "Bags and accessories", 850)], [True] * 4)

class Pack(unittest.TestCase):
    def test_pack(self):
        import pathlib, sys
        sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
        from pack import pack, SIZE
        deals = [{"title": f"T{i}", "now": 100, "was": 200 + i, "off": i % 80, "store": "S", "cat": "Shoes", "type": "Boots", "since": "x",
                  "url": f"u{i}", **({"sizes": ["40", "41"]} if i % 2 else {})} for i in range(SIZE + 30)]
        index, chunks = pack(deals)
        self.assertEqual(([len(c) for c in chunks], index["n"], index["plain"]["off"][0]), ([SIZE, 30], SIZE + 30, 79))
        for i in range(index["n"]):       # each row still has its own link and sizes
            d = deals[int(index["plain"]["title"][i][1:])]
            names, rows = index["coded"]["sizes"]
            self.assertEqual((chunks[i // SIZE][i % SIZE][0], names[rows[i]]), (d["url"], d.get("sizes")))

class Season(unittest.TestCase):
    def test_season(self):
        s = lambda title, typ, url="", kind="Clothing": classify.season(title, kind, typ, url)
        self.assertEqual([s("Men Hoodie", "Sweaters and hoodies"), s("3 Piece Khaddar Suit", "Suits and sets"), s("Cargo Trouser", "Trousers and shorts", "https://x/products/cargo-w26bcf01"),
                          s("Ladies Winter Lawn Shirt", "Shirts and tops"), s("Polo", "T-shirts and polos", "https://x/products/polo-w26pvs01")], ["Winter"] * 5)
        self.assertEqual([s("2 Piece Lawn Suit", "Suits and sets"), s("Men Sandals", "Sandals and slippers", kind="Shoes"), s("Polo Shirt", "T-shirts and polos"),
                          s("Casual Shirts", "Shirts and tops", "https://x/products/casual-shirts-mn-cs-ss26-014")], ["Summer"] * 4)
        self.assertEqual([s("Slim Jeans", "Jeans"), s("Black Waistcoat", "Jackets and coats"), s("Full Sleeves T-Shirt", "T-shirts and polos"), s("Winter Night Perfume", "Perfumes", kind="Beauty"),
                          s("Rain coat", "Jackets and coats"), s("Shirt", "Shirts and tops", "https://x/products/shirt-2589")], [""] * 6)

class Due(unittest.TestCase):
    def test_due(self):
        import datetime as dt, pathlib, sys
        sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
        from due import due
        now = dt.datetime(2027, 1, 1, 12, tzinfo=dt.timezone.utc)
        at = lambda h: (now - dt.timedelta(hours=h)).isoformat(timespec="minutes")
        meta = lambda tried, *read: {"updated": at(tried), "stores": [{"deals": 1, "checked": at(h)} for h in read] + [{"deals": 0, "checked": ""}]}
        self.assertFalse(due(meta(1, 1, 1, 1), now))      # just done
        self.assertTrue(due(meta(6, 6, 6, 6), now))       # normal
        self.assertFalse(due(meta(1, 7, 7, 1), now))      # refused an hour ago: wait
        self.assertTrue(due(meta(2.5, 8, 8, 2.5), now))   # refused earlier: try again

class Banks(unittest.TestCase):
    def test_offers(self):
        import datetime, json, pathlib
        root = pathlib.Path(__file__).parent.parent
        cfg = json.loads((root / "collector/stores.json").read_text())
        names = {s[0] for s in cfg["shopify"] + cfg["pages"]} | {"Daraz", ""}
        for o in json.loads((root / "site/data/banks.json").read_text())["cards"]:
            self.assertIn(o["store"], names)
            self.assertTrue(0 < o["off"] <= 100 and (o["cap"] is None or o["cap"] > 0) and o["src"].startswith("https://"))
            if o["end"]: datetime.date.fromisoformat(o["end"])

if __name__ == "__main__": unittest.main()
