"""Makes the small files the page reads, from site/data/deals.json. Runs just before publishing.

list.json   what the filters need for every deal, one array per field, repeated values stored once
x/<v>/N.json  link, picture and extra text of 250 deals each, read only when those cards are on screen
"""
import hashlib, json, pathlib, shutil, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "collector"))
import classify

SIZE = 250


def pack(deals):
    """Returns (list, chunks). Rows keep the order "biggest discount first"."""
    deals = sorted(deals, key=lambda d: (-d["off"], -(d["was"] - d["now"])))
    out = {"n": len(deals), "size": SIZE, "plain": {k: [d.get(k, 0) for d in deals] for k in ("title", "now", "was", "off")}, "coded": {}}
    for d in deals:
        d["season"] = classify.season(d["title"], d["cat"], d["type"], d["url"]) or None
    for k in ("store", "cat", "type", "brand", "sex", "sizes", "colours", "since", "rate", "dropped", "lowest", "season"):
        seen = {}
        rows = [seen.setdefault(json.dumps(d.get(k)), len(seen)) for d in deals]
        out["coded"][k] = [[json.loads(x) for x in seen], rows]
    extra = [[d["url"], d.get("img", ""), d.get("info", ""), d.get("at", "")] for d in deals]
    return out, [extra[i:i + SIZE] for i in range(0, len(extra), SIZE)]


def main(data):
    text = (data / "deals.json").read_text(encoding="utf-8")
    index, chunks = pack(json.loads(text))
    index["v"] = hashlib.sha256(text.encode()).hexdigest()[:10]   # links always match the list they came with
    dump = lambda x: json.dumps(x, ensure_ascii=False, separators=(",", ":"))
    shutil.rmtree(data / "x", ignore_errors=True)
    folder = data / "x" / index["v"]
    folder.mkdir(parents=True)
    (data / "list.json").write_text(dump(index), encoding="utf-8")
    for i, c in enumerate(chunks):
        (folder / f"{i}.json").write_text(dump(c), encoding="utf-8")


if __name__ == "__main__":
    main(pathlib.Path(__file__).parent / "site" / "data")
