"""Work out who a product is for, what it is, its colour and its sizes from store text."""
import re


def words(text):
    return " " + re.sub(r"[^a-z0-9&]+", " ", str(text).lower().replace("'", "").replace("’", "")) + " "


KIDS = re.compile(r" (kids?\w*|boys?|girls?|toddlers?|infants?|bab(y|ies)|juniors?|newborns?|children|childrens|teens?|bubble gummers) ")
WOMEN = re.compile(r" (wom[ae]ns?|womenswear|womenwear|ladies|lady|females?|kurtis?|lehenga|maxi|bra|bras|sarees?) ")
MEN = re.compile(r" (men|mens|man|menswear|menwear|gents?|males?|sherwani|waist ?coats?|boxers?) ")


def audience(*sources, default=""):
    """'M', 'F', 'K' or a mix such as 'MF'; '' when the store does not say. Earlier sources win."""
    for s in sources:
        w = words(s)
        got = ("M" if MEN.search(w) else "") + ("F" if WOMEN.search(w) else "")
        kid = KIDS.search(w)
        # "handbag for girls and ladies" is for adults; "kids" or "baby" always means kids
        if kid and not (got and re.fullmatch(r"girls?|boys?|teens?", kid[1])):
            return "K"
        if got:
            return got
    return default


# (type, category, pattern): the first match wins, so specific types come first
TYPES = [(t, c, re.compile(rf" ({p}) ")) for t, c, p in [
    ("Trousers and shorts", "Clothing", r"dress pants?"),
    ("Shirts and tops", "Clothing", r"dress shirts?"),
    ("Socks", "Clothing", r"socks?"),
    ("Unstitched fabric", "Clothing", r"un ?stitched\w*|loose fabric|fabrics?|bt unstitched|washnwear"),
    ("Shoe care", "Shoes", r"shoe (polish|care|shiner|cream|brush)|insoles?|laces"),
    ("Boots", "Shoes", r"(ankle |chelsea |long )?boots"),
    ("Sneakers and sports shoes", "Shoes", r"sneakers?|joggers? shoes?|trainers|running shoes?|sports? shoes?|canvas shoes?|skechers"),
    ("Heels", "Shoes", r"heels?|pumps?|stilettos?|court shoes?|wedges?"),
    ("Sandals and slippers", "Shoes", r"sandals?|slippers?|flip flops?|slides?|chappals?|chapals?|peshawari|clogs?|crocs|sling back|back open|mules?"),
    ("Formal and casual shoes", "Shoes", r"shoes?|footwear|loafers?|moccasins?|moccs?|khussas?|oxfords?|brogues?|slip ons?|ballerinas?|jutt?y|espadrilles?|closed shoes"),
    ("Bedding", "Home", r"bed ?sheets?|sheet sets?|bed ?sets?|bedding|duvets?|comforters?|quilts?|pillows?|blankets?|bed spreads?|mattress\w*|cushion( covers?)?|fitted sheets?|flat sheets?"),
    ("Bath and towels", "Home", r"towels?|bath ?mats?|bath ?robes?|shower curtains?"),
    ("Kitchen and dining", "Home", r"kitchen\w*|cookware|bakeware|cutlery|crockery|mugs?|frying pans?|cooking pots?|table (cloths?|runners?|mats?)|lunch box\w*|water bottles?|knives|apron|oven gloves?"),
    ("Furniture and decor", "Home", r"furniture|sofa\w*|curtains?|rugs?|carpets?|vases?|candles?|home (decor|fragrances?)|lamps?|wall (art|clocks?)|prayer mats?"),
    ("Home appliances", "Electronics", r"refrigerators?|washing machines?|air conditioners?|microwaves?|heaters?|vacuum\w*|blenders?|irons?|air fryers?|kettles?|geysers?|air purifiers?"),
    ("Headphones and speakers", "Electronics", r"headphones?|headsets?|earbuds?|earphones?|airpods?|tws|speakers?|hands ?free|buds"),
    ("Chargers and accessories", "Electronics", r"chargers?|power ?banks?|cables?|adapters?|phone (case|cover)s?|usb"),
    ("Mobiles and tablets", "Electronics", r"smart ?phones?|mobiles?|phones?|tablets?|pad"),
    ("Computers and gaming", "Electronics", r"laptops?|monitors?|keyboards?|mouse|routers?|gaming|consoles?"),
    ("TV and cameras", "Electronics", r"led tv|smart tv|tvs?|televisions?|cameras?"),
    ("Hair care", "Beauty", r"shampoos?|conditioners?|hair ?(care|oils?|serums?|masks?|colou?rs?|dye|spray|treatments?)|haircare"),
    ("Bath and body", "Beauty", r"body (wash|lotions?|scrubs?|butter|care)|bodycare|shower gels?|soaps?|hand ?wash|lotions?|deodorants?|hand creams?"),
    ("Perfumes", "Beauty", r"perfumes?|fragrances?|colognes?|attars?|eau de \w+|edt|edp|body (mists?|sprays?)|scents?"),
    ("Makeup", "Beauty", r"make ?up|lip ?sticks?|lip ?gloss|lip (tints?|liners?|balms?|crayons?)|tinted lip|mascaras?|foundations?|concealers?|eye ?shadows?|eye ?liners?|blush\w*|nail (polish|paint|colou?r)s?|primers?|highlighters?|cosmetics|palettes?|compact powder|face powder|kajal|(eye ?)?brows?( pencils?| gel)?"),
    ("Skin care", "Beauty", r"skin ?care|face ?wash|serums?|moistur\w+|sun ?(screen|block)s?|toners?|cleansers?|face (masks?|creams?|scrubs?)|(night|day|cold|whitening|bb) creams?|facial\w*|aloe vera|ubtan"),
    ("Watches", "Bags and accessories", r"(smart ?)?watch(es)?"),
    ("Sunglasses", "Bags and accessories", r"sun ?glasses|eyewear|glasses"),
    ("Jewellery", "Bags and accessories", r"jewell?[ea]?ry|jewelry|ear ?rings?|necklaces?|bracelets?|bangles?|rings?|pendants?|anklets?|studs|cufflinks?|brooch\w*|jhumkas?|chokers?"),
    ("Wallets and belts", "Bags and accessories", r"wallets?|belts?|card holders?"),
    ("Bags", "Bags and accessories", r"\w*bags?|clutch(es)?|totes?|back ?packs?|pouch(es)?|satchels?|luggage|suitcases?"),
    ("Hair accessories", "Bags and accessories", r"hair ?(bands?|clips?|pins?|ties|accessor\w+)|scrunchies?|claw clips?"),
    ("Caps and hats", "Clothing", r"caps?|hats?|beanies?|topi"),
    ("Shawls and scarves", "Clothing", r"shawls?|scarf|scarves|stoles?|hijabs?|dupattas?|mufflers?|abayas?"),
    ("Jackets and coats", "Clothing", r"jackets?|coats?|blazers?|outer ?wear|puffers?|parkas?|gilets?|waist ?coats?|over ?coats?"),
    ("Sweaters and hoodies", "Clothing", r"sweaters?|hood\w*|sweat ?shirts?|cardigans?|pull ?overs?|jerseys?|knitwear|high ?necks?|turtle ?necks?"),
    ("Sleepwear and innerwear", "Clothing", r"sleep ?wear|night ?(wear|suits?|dress)|pajama sets?|pyjama sets?|loungewear|inner ?wear|under ?wear|boxers?|briefs?|vests?|bras?|lingerie|camisoles?"),
    ("T-shirts and polos", "Clothing", r"t ?shirts?|tees?|polos?|tank tops?"),
    ("Jeans", "Clothing", r"jeans?|denims?"),
    ("Suits and sets", "Clothing", r"sets?|ensembles?|jalabiyas?|kaftans?|(2|3|4|two|three|four) ?(pc|pcs|piece)s?( \w+)?|kameez shalwar|shalwar kameez|kurta (trouser|shalwar|pajama|pyjama)s?|co ?ords?|suits?|shirt (&|and) (trouser|culotte|shalwar)|shirt trouser( & dupatta?)?|lehenga|track ?suits?"),
    ("Kurtas and kurtis", "Clothing", r"kurtas?|kurtis?|tunics?|kameez"),
    ("Dresses", "Clothing", r"dress(es)?|frocks?|maxi|gowns?|rompers?|jump ?suits?|skirts?"),
    ("Trousers and shorts", "Clothing", r"trousers?|pants?|chinos?|joggers?|leggings?|tights|shorts?|culottes?|shalwars?|bottoms?|pyjamas?|pajamas?|cargos?|capris?"),
    ("Shirts and tops", "Clothing", r"shirts?|tops?|blouses?|uppers?|button downs?"),
    ("Toys", "Other", r"toys?|dolls?|puzzles?|lego"),
]]


def product(ptype, title, default, tags=""):
    for text in (ptype, title, tags):      # the store's own product type is more reliable than the title
        w = words(text)
        for name, cat, pat in TYPES:
            if pat.search(w):
                return cat, name
    return default, "Other" if default == "Other" else "Other " + default.lower()


COLOURS = [(n, re.compile(rf" ({p}) ")) for n, p in [
    ("Black", "black|charcoal|jet"), ("White", "white|ivory|off ?white|snow"), ("Grey", "gr[ea]y|silver|slate|ash"),
    ("Blue", "blue|navy|denim|indigo|turquoise|cobalt|aqua|teal|ferozi"), ("Green", "green|olive|mint|emerald|khaki|sage|lime"),
    ("Red", "red|maroon|burgundy|crimson|wine|rust|cherry"), ("Pink", "pink|rose|fuchsia|magenta|blush|coral|peach|salmon"),
    ("Purple", "purple|lilac|lavender|mauve|plum|violet"), ("Yellow", "yellow|mustard|lemon"), ("Orange", "orange|tangerine"),
    ("Brown", "brown|tan|camel|chocolate|coffee|mocha|taupe|bronze"), ("Beige", "beige|cream|skin|nude|sand|fawn|ecru|stone"),
    ("Gold", "gold|golden|copper"), ("Multicolour", r"multi\w*|assorted"),
]]


def colours(text):
    w = words(text)
    return [n for n, pat in COLOURS if pat.search(w)]


SIZES = {"extrasmall": "XS", "xsmall": "XS", "small": "S", "medium": "M", "large": "L", "xlarge": "XL", "extralarge": "XL", "xxlarge": "XXL",
         "2xl": "XXL", "2xlarge": "XXL", "xxxl": "3XL", "xxxlarge": "3XL", "3xlarge": "3XL", "sml": "S", "med": "M", "lrg": "L", "xlrg": "XL", "smal": "S"}


def size(text):
    s = str(text).strip()
    eu = re.search(r"\bEU\s*(\d{2}(?:\.\d)?)$", s)       # "UK 8 - US 9 - EU 42"
    if eu:
        return eu[1]
    s = re.sub(r"^(eur?|uk|size)[\s\-:]*(?=\d)", lambda m: m[1].upper() + " " if m[1].lower() == "uk" else "", s, flags=re.I)
    s = re.sub(r"^(\d{2})/\d{1,2}$", r"\1", s)      # "40/7" is EU 40, UK 7
    key = re.sub(r"[\s\-_.]", "", s.lower())
    return SIZES.get(key, s.upper() if len(s) <= 4 else s)[:18]


def options(p, variants):
    """(sizes, colour names) of the variants on sale, using the store's own option names."""
    names = [str(o.get("name", "")).lower() for o in p.get("options", [])]
    pick = lambda want: dict.fromkeys(str(v.get(f"option{i + 1}") or "") for i, n in enumerate(names[:3]) if re.search(want, n) for v in variants)
    sizes = [size(s) for s in pick("size") if s and not re.match(r"(default|standard|std|un ?stitch)", s, re.I)]
    return list(dict.fromkeys(sizes)), [c for c in pick("colou?r|shade") if c]


# Some stores say who a product is for only in the product code at the end of its address.
CODES = {s: (re.compile(m), re.compile(f)) for s, m, f in [
    ("Gul Ahmed", r"(?:^|-)mn(?:-|[a-z]{2,}\d)", r"(?:^|-)wm(?:-|[a-z]{2,}\d)"),
    ("J. Junaid Jamshed", r"-(jjk|jck|jcwk|jjswt|jjswa|jjms)", r"$^"),
    ("Bonanza Satrangi", r"(?:^|-)m[pu]\d", r"(?:^|-)w[pu]\d"),
    ("Servis", r"^m-", r"$^"),
    ("Saya", r"-m[a-z]{2,4}-\d", r"-w[a-z\d]{1,4}-\d"),
    ("Breakout", r"^\d\d[fw]m[a-z]\d", r"^\d\d[fw]w[a-z]\d"),
    ("Ndure", r"-m-", r"$^"),
    ("Edenrobe", r"-em[tb][a-z]*\d", r"-ew[a-z]*\d"),
]}


def code_audience(store, url):
    """'M', 'F' or '' from the store's own product code."""
    men, women = CODES.get(store, (None, None))
    handle = url.rsplit("/", 1)[-1].lower()
    return "" if not men else "M" if men.search(handle) else "F" if women.search(handle) else ""


WARM = re.compile(r" (khadd?ar|karandi|dhanak|pashmina|marina|velvet|wool\w*|fleece\w*|sherpa|corduroys?|flannels?|(?<!denim )jackets?|puffers?|parkas?|over ?coats?|(?<!waist )(?<!rain )coats?(?! pants?| trousers?)|"
                  r"hoodies?|hoody|hooded|sweaters?|sweat ?shirts?|cardigans?|pull ?overs?|(high|turtle|mock) ?necks?|thermals?|quilted|beanies?|mufflers?|gloves|fur|booties|ankle boots|chelsea boots|long boots|snow boots) ")
COOL = re.compile(r" (lawn|voile|shorts|short sleeves?|half sleeves?|h s|sleeveless|tank tops?|flip flops?|swim\w*) ")
LONG = re.compile(r" (full|long) sleeves?| f s | l s ")
CODE = re.compile(r"(?:^|[-_ /])(?:(ss|s-?)|(?:aw|fw|w-?))2[3-7](?![0-9])|(?:^|[-_ /])2[3-7](?:(ss|s)|(?:aw|fw|w))(?![0-9]{5})", re.I)


def season(title, kind, typ, url=""):
    """'Winter', 'Summer' or '' (worn all year, or the store does not say). Only for clothes and shoes.

    Order: the word itself, warm clothes, lawn and shorts, the season in the product code (SS26, W26), then the type."""
    if kind not in ("Clothing", "Shoes") or typ == "Shoe care":
        return ""
    handle = url.split("?")[0].rsplit("/", 1)[-1]
    w = words(title)
    both = words(f"{title} {handle}")
    hot, cold = re.search(r" (mid ?)?summers?(?! sale) ", both), re.search(r" winters?(?! sale) ", both)
    if hot or cold:
        return "" if hot and cold else "Summer" if hot else "Winter"
    if WARM.search(both):
        return "Winter"
    if COOL.search(w) and typ != "Sleepwear and innerwear":
        return "Summer"
    found = {"Summer" if m[1] or m[2] else "Winter" for m in CODE.finditer(f"{title} {handle}")}
    if len(found) == 1:
        return found.pop()
    if re.search(r" shawls? ", both):
        return "Winter"
    if typ == "Sandals and slippers" or (typ == "T-shirts and polos" and not LONG.search(both)):
        return "Summer"
    return ""
