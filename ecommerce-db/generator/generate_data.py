"""
Synthetic data generator for the e-commerce project.

Writes CSV files (one per MySQL table) and JSONL files (MongoDB collections)
into the output folder. The loaders in ../loaders read these files and load
MySQL, MongoDB, Redis and Neo4j, so every store uses the same IDs.

Timestamps are spread over the 12 months before the moment you run the script,
so tasks with "past 30 days" or "past six months" always return rows.

Usage:
    python generator/generate_data.py --out data
"""
import argparse
import csv
import hashlib
import json
import os
import random
from collections import defaultdict
from datetime import datetime, timedelta

# ----------------------------------------------------------------------------
# settings
# ----------------------------------------------------------------------------
p = argparse.ArgumentParser()
p.add_argument("--out", default="data")
p.add_argument("--seed", type=int, default=42)
p.add_argument("--customers", type=int, default=10_000)
p.add_argument("--items", type=int, default=5_000)
p.add_argument("--orders", type=int, default=100_000)
p.add_argument("--events", type=int, default=520_000)
p.add_argument("--active-carts", type=int, default=8_000)
p.add_argument("--abandoned-carts", type=int, default=22_000)
args = p.parse_args()

rnd = random.Random(args.seed)
NOW = datetime.now().replace(microsecond=0)
YEAR_AGO = NOW - timedelta(days=365)
os.makedirs(args.out, exist_ok=True)


def fmt(dt):
    return dt.strftime("%Y-%m-%d %H:%M:%S") if dt else ""


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%S")


def between(a, b):
    """random datetime between a and b"""
    if b <= a:
        return a
    return a + timedelta(seconds=rnd.randint(0, int((b - a).total_seconds())))


def days_ago(d, hour=None, minute=0):
    t = NOW - timedelta(days=d)
    if hour is not None:
        t = t.replace(hour=hour, minute=minute, second=0)
    return t


def new_id():
    return "%032x" % rnd.getrandbits(128)


def money(x):
    return round(x + 1e-9, 2)


DEVICES = ["laptop", "mobile", "tablet", "desktop"]
DEVICE_W = [40, 35, 20, 5]


def device():
    return rnd.choices(DEVICES, DEVICE_W)[0]


# ----------------------------------------------------------------------------
# categories
# ----------------------------------------------------------------------------
# (category_id, name, parent_category_id)
CATEGORIES = [
    (1, "electronics", None), (2, "headphones", 1), (3, "speakers", 1), (4, "phone accessories", 1),
    (5, "fashion", None), (6, "dresses", 5), (7, "shirts", 5), (8, "shoes", 5), (9, "jackets", 5),
    (10, "home decor", None), (11, "vases", 10), (12, "lamps", 10), (13, "cushions", 10),
    (14, "sports", None), (15, "yoga mats", 14), (16, "water bottles", 14),
]
CAT_NAME = {c[0]: c[1] for c in CATEGORIES}
DEPT_OF = {c[0]: CAT_NAME[c[2]] for c in CATEGORIES if c[2]}

COLORS = ["black", "white", "navy blue", "aqua blue", "sky blue", "red", "green",
          "beige", "grey", "pink", "yellow", "brown"]
APPAREL = ["XS", "S", "M", "L", "XL"]
SHOE = [str(s) for s in range(36, 45)]


def contiguous(lst, lo, hi):
    n = rnd.randint(lo, hi)
    start = rnd.randint(0, len(lst) - n)
    return lst[start:start + n]


def dims(h, w, d):
    return {"h": round(rnd.uniform(*h), 1), "w": round(rnd.uniform(*w), 1), "d": round(rnd.uniform(*d), 1)}


LEAF = {
    2: dict(code="HP", price=(29, 349), weight=9,
            nouns=["Wireless Headphones", "Noise Cancelling Headphones", "Earbuds", "Studio Headphones", "Sport Earbuds"],
            brands=["SoundWave", "Auralis", "BassCore", "Nimbus Audio", "Echo Labs"],
            sizes=lambda: ["One Size"],
            attrs=lambda: {"type": rnd.choice(["over-ear", "on-ear", "in-ear"]),
                           "battery_life_hours": rnd.choice([8, 12, 20, 24, 30, 40, 50]),
                           "connectivity": rnd.choice(["Bluetooth 5.3", "Bluetooth 5.0", "USB-C", "3.5mm jack"]),
                           "weight_g": rnd.randint(40, 380),
                           "noise_cancelling": rnd.random() < 0.5}),
    3: dict(code="SP", price=(25, 299), weight=6,
            nouns=["Bluetooth Speaker", "Smart Speaker", "Mini Speaker", "Party Speaker"],
            brands=["SoundWave", "BassCore", "Echo Labs", "Volta"],
            sizes=lambda: ["One Size"],
            attrs=lambda: {"battery_life_hours": rnd.choice([6, 10, 12, 20, 24]),
                           "power_w": rnd.choice([5, 10, 20, 40, 80]),
                           "waterproof_rating": rnd.choice(["IPX4", "IPX5", "IP67", "none"]),
                           "connectivity": rnd.choice(["Bluetooth 5.3", "Wi-Fi + Bluetooth"])}),
    4: dict(code="PA", price=(9, 79), weight=8,
            nouns=["Phone Case", "Charging Cable", "Wireless Charger", "Power Bank", "Screen Protector"],
            brands=["Volta", "GripTech", "ChargeIt", "Nimbus Audio"],
            sizes=lambda: ["One Size"],
            attrs=lambda: {"type": rnd.choice(["case", "cable", "charger", "power bank"]),
                           "compatible_with": rnd.choice(["iPhone 15", "iPhone 16", "Galaxy S24", "Pixel 9", "universal"]),
                           "material": rnd.choice(["silicone", "TPU", "aluminium", "nylon"])}),
    6: dict(code="DR", price=(29, 189), weight=11,
            nouns=["Summer Dress", "Maxi Dress", "Wrap Dress", "Midi Dress", "Linen Dress"],
            brands=["Luna & Co", "Bloom", "Marea", "Atelier Nove", "Solstice"],
            sizes=lambda: contiguous(APPAREL, 3, 5),
            attrs=lambda: {"type": "dress", "material": rnd.choice(["linen", "cotton", "viscose", "silk", "polyester"]),
                           "fit": rnd.choice(["regular", "slim", "relaxed"]),
                           "length": rnd.choice(["mini", "midi", "maxi"]),
                           "care": rnd.choice(["machine wash cold", "hand wash", "dry clean only"])}),
    7: dict(code="SH", price=(15, 99), weight=10,
            nouns=["Oxford Shirt", "Linen Shirt", "T-Shirt", "Polo Shirt", "Flannel Shirt"],
            brands=["Northline", "Bloom", "Marea", "Basics Co"],
            sizes=lambda: contiguous(APPAREL, 3, 5),
            attrs=lambda: {"type": "shirt", "material": rnd.choice(["cotton", "linen", "polyester blend"]),
                           "fit": rnd.choice(["regular", "slim", "oversized"]),
                           "sleeve": rnd.choice(["short", "long"]),
                           "care": rnd.choice(["machine wash cold", "machine wash 30C"])}),
    8: dict(code="SO", price=(39, 229), weight=9,
            nouns=["Running Shoes", "Sneakers", "Leather Boots", "Sandals", "Loafers"],
            brands=["Stride", "Northline", "Terra Walk", "Pace"],
            sizes=lambda: contiguous(SHOE, 4, 6),
            attrs=lambda: {"type": "shoes", "material": rnd.choice(["leather", "mesh", "suede", "canvas"]),
                           "sole": rnd.choice(["rubber", "EVA foam", "leather"]),
                           "closure": rnd.choice(["laces", "slip-on", "velcro", "zip"])}),
    9: dict(code="JK", price=(49, 299), weight=7,
            nouns=["Rain Jacket", "Denim Jacket", "Puffer Jacket", "Blazer", "Windbreaker"],
            brands=["Northline", "Atelier Nove", "Summit", "Basics Co"],
            sizes=lambda: contiguous(APPAREL, 3, 5),
            attrs=lambda: {"type": "jacket", "material": rnd.choice(["nylon", "denim", "wool blend", "polyester"]),
                           "waterproof": rnd.random() < 0.4,
                           "care": rnd.choice(["machine wash cold", "dry clean only"])}),
    11: dict(code="VA", price=(19, 159), weight=6,
             nouns=["Ceramic Vase", "Stoneware Vase", "Bud Vase", "Floor Vase", "Porcelain Vase"],
             brands=["Terra Home", "Casa Argilla", "Nordic Nest", "Kiln & Co"],
             sizes=lambda: rnd.sample(["Small", "Medium", "Large"], rnd.randint(1, 2)),
             attrs=lambda: {"type": "vase", "ceramic_type": rnd.choice(["stoneware", "porcelain", "earthenware", "terracotta"]),
                            "dimensions_cm": dims((12, 60), (8, 30), (8, 30)),
                            "weight_kg": round(rnd.uniform(0.3, 6.0), 1),
                            "care_instructions": rnd.choice(["hand wash only", "wipe with a damp cloth"])}),
    12: dict(code="LA", price=(24, 249), weight=6,
             nouns=["Table Lamp", "Floor Lamp", "Desk Lamp", "Pendant Lamp"],
             brands=["Lumen", "Nordic Nest", "Terra Home", "Brillo"],
             sizes=lambda: ["One Size"],
             attrs=lambda: {"type": "lamp", "dimensions_cm": dims((25, 180), (15, 50), (15, 50)),
                            "bulb_type": rnd.choice(["E27 LED", "E14 LED", "integrated LED"]),
                            "power_w": rnd.choice([5, 8, 10, 12, 15]),
                            "material": rnd.choice(["metal", "ceramic", "wood", "glass"])}),
    13: dict(code="CU", price=(12, 69), weight=5,
             nouns=["Linen Cushion", "Velvet Cushion", "Outdoor Cushion", "Knitted Cushion"],
             brands=["Casa Argilla", "Nordic Nest", "Soft Nest"],
             sizes=lambda: rnd.sample(["40x40 cm", "50x50 cm"], rnd.randint(1, 2)),
             attrs=lambda: {"type": "cushion", "fabric": rnd.choice(["linen", "velvet", "cotton", "wool"]),
                            "filling": rnd.choice(["feather", "polyester", "memory foam"]),
                            "care": rnd.choice(["removable washable cover", "spot clean only"])}),
    15: dict(code="YM", price=(19, 129), weight=4,
             nouns=["Yoga Mat", "Travel Yoga Mat", "Cork Yoga Mat"],
             brands=["Zenfit", "Pace", "Summit"],
             sizes=lambda: ["One Size"],
             attrs=lambda: {"thickness_mm": rnd.choice([3, 4, 5, 6, 8]),
                            "material": rnd.choice(["TPE", "natural rubber", "cork", "PVC"]),
                            "dimensions_cm": {"h": 183, "w": 61, "d": 0.5}}),
    16: dict(code="WB", price=(9, 49), weight=4,
             nouns=["Water Bottle", "Insulated Bottle", "Sports Bottle"],
             brands=["Zenfit", "HydroGo", "Summit"],
             sizes=lambda: rnd.sample(["500 ml", "750 ml", "1 L"], rnd.randint(1, 2)),
             attrs=lambda: {"material": rnd.choice(["stainless steel", "BPA-free plastic", "glass"]),
                            "insulated": rnd.random() < 0.6}),
}
ADJ = ["Classic", "Pro", "Essential", "Premium", "Urban", "Everyday", "Eco", "Lite", "Signature", "Air", "Max", "Studio"]
SEARCH_TERMS = {
    2: ["wireless headphones", "noise cancelling headphones", "bluetooth earbuds", "headphones", "over ear headphones"],
    3: ["bluetooth speaker", "portable speaker", "waterproof speaker"],
    4: ["phone case", "usb c cable", "wireless charger", "power bank"],
    6: ["summer dress", "blue dress", "linen dress", "maxi dress", "dress"],
    7: ["linen shirt", "white t shirt", "oxford shirt"],
    8: ["running shoes", "white sneakers", "leather boots"],
    9: ["rain jacket", "denim jacket", "puffer jacket"],
    11: ["ceramic vase", "flower vase", "large vase"],
    12: ["table lamp", "floor lamp", "desk lamp"],
    13: ["linen cushion", "throw pillow", "velvet cushion"],
    15: ["yoga mat", "cork yoga mat"],
    16: ["water bottle", "insulated bottle"],
}
LEAF_IDS = list(LEAF.keys())
LEAF_W = [LEAF[c]["weight"] for c in LEAF_IDS]
SIZE_COMPARE = [{"object": "wine bottle", "height_cm": 30}, {"object": "A4 sheet of paper", "height_cm": 29.7},
                {"object": "coffee mug", "height_cm": 9.5}, {"object": "dining chair", "height_cm": 85}]

# ----------------------------------------------------------------------------
# items, variants, item_spec
# ----------------------------------------------------------------------------
items, variants, specs = [], [], []
variants_of = defaultdict(list)          # item_id -> [variant dict]
items_by_cat = defaultdict(list)


def add_item(cat, name=None, brand=None, price=None, sizes=None, colors=None, attrs=None, extra=None):
    info = LEAF[cat]
    item_id = len(items) + 1
    brand = brand or rnd.choice(info["brands"])
    name = name or f"{brand} {rnd.choice(ADJ)} {rnd.choice(info['nouns'])}"
    price = price or money(rnd.uniform(*info["price"]))
    created = between(NOW - timedelta(days=600), NOW - timedelta(days=200))
    it = dict(item_id=item_id, category_id=cat, name=name,
              description=f"{name}. A {CAT_NAME[cat][:-1] if CAT_NAME[cat].endswith('s') else CAT_NAME[cat]} from {brand}.",
              base_price=price, brand=brand, created_time=created)
    items.append(it)
    items_by_cat[cat].append(item_id)
    sizes = sizes or info["sizes"]()
    colors = colors or rnd.sample(COLORS, rnd.randint(1, 3))
    k = 0
    for s in sizes:
        for c in colors:
            k += 1
            stock = rnd.randint(0, 4) if rnd.random() < 0.08 else rnd.randint(5, 120)
            v = dict(variant_id=len(variants) + 1, item_id=item_id,
                     sku=f"{info['code']}-{item_id:05d}-{k:02d}", size=s, color=c,
                     price_override=money(price * 1.1) if rnd.random() < 0.1 else None,
                     stock_quantity=stock, updated_time=between(NOW - timedelta(days=30), NOW))
            variants.append(v)
            variants_of[item_id].append(v)
    doc = dict(item_id=item_id, name=name, category=CAT_NAME[cat], department=DEPT_OF[cat],
               attributes=attrs or info["attrs"](), available_sizes=sizes, available_colors=colors)
    if DEPT_OF[cat] == "home decor":
        doc["size_comparison"] = rnd.sample(SIZE_COMPARE, 2)
    if extra:
        doc.update(extra)
    specs.append(doc)
    return item_id


# Items from Sarah's story get fixed IDs 1-3.
STORY_HEADPHONES = add_item(2, "SoundWave Pro Wireless Headphones", "SoundWave", 199.00, ["One Size"], ["black", "white"],
                            {"type": "over-ear", "battery_life_hours": 40, "connectivity": "Bluetooth 5.3",
                             "weight_g": 250, "noise_cancelling": True})
STORY_DRESS = add_item(6, "Aqua Breeze Summer Dress", "Marea", 89.00, ["XS", "S", "M", "L", "XL"], ["aqua blue", "white"],
                       {"type": "dress", "material": "linen", "fit": "regular", "length": "midi", "care": "machine wash cold"})
STORY_VASE = add_item(11, "Terra Ceramic Vase", "Kiln & Co", 64.00, ["Medium"], ["sky blue", "white"],
                      {"type": "vase", "ceramic_type": "stoneware", "dimensions_cm": {"h": 32, "w": 14, "d": 14},
                       "weight_kg": 1.8, "care_instructions": "hand wash only"},
                      {"size_comparison": [{"object": "wine bottle", "height_cm": 30},
                                           {"object": "A4 sheet of paper", "height_cm": 29.7}]})
# limited stock on the story headphones (real-time stock counter in the story)
variants_of[STORY_HEADPHONES][0]["stock_quantity"] = 3

while len(items) < args.items:
    add_item(rnd.choices(LEAF_IDS, LEAF_W)[0])

ITEM = {it["item_id"]: it for it in items}
VARIANT = {v["variant_id"]: v for v in variants}
# popularity: a few items are much more popular than the rest
pop = {it["item_id"]: 1.0 / (r + 1) ** 0.8 for r, it in enumerate(rnd.sample(items, len(items)))}
def cumulative(ws):
    out, s = [], 0.0
    for w in ws:
        s += w
        out.append(s)
    return out


cat_items_cw = {c: cumulative([pop[i] for i in ids]) for c, ids in items_by_cat.items()}
all_ids = [it["item_id"] for it in items]
all_cw = cumulative([pop[i] for i in all_ids])


def pick_item(cat=None):
    if cat:
        return rnd.choices(items_by_cat[cat], cum_weights=cat_items_cw[cat])[0]
    return rnd.choices(all_ids, cum_weights=all_cw)[0]


def pick_variant(item_id):
    return rnd.choice(variants_of[item_id])


def price_of(v):
    return v["price_override"] if v["price_override"] else ITEM[v["item_id"]]["base_price"]


# ----------------------------------------------------------------------------
# customers, addresses, payment methods
# ----------------------------------------------------------------------------
FIRST = ["Emma", "Liam", "Olivia", "Noah", "Ava", "Elijah", "Sophia", "James", "Isabella", "Lucas", "Mia", "Mason",
         "Amelia", "Ethan", "Harper", "Logan", "Evelyn", "Aiden", "Abigail", "Jackson", "Emily", "Leo", "Ella",
         "Daniel", "Grace", "Matteo", "Chloe", "Henry", "Zoe", "Samuel", "Nora", "David", "Lily", "Joseph", "Hannah",
         "Carter", "Aria", "Owen", "Layla", "Wyatt", "Giulia", "Marco", "Sofia", "Luca", "Priya", "Arjun", "Mei", "Kenji"]
LAST = ["Smith", "Brown", "Garcia", "Miller", "Davis", "Rodriguez", "Martinez", "Hernandez", "Lopez", "Wilson",
        "Anderson", "Thomas", "Taylor", "Moore", "Jackson", "Martin", "Lee", "Perez", "Thompson", "White", "Harris",
        "Clark", "Lewis", "Robinson", "Walker", "Young", "Allen", "King", "Wright", "Scott", "Rossi", "Bianchi",
        "Nguyen", "Kim", "Patel", "Chen", "Singh", "Russo", "Romano", "Costa"]
CITIES = [("Chicago", "IL", "606"), ("New York", "NY", "100"), ("Los Angeles", "CA", "900"), ("Austin", "TX", "787"),
          ("Seattle", "WA", "981"), ("Boston", "MA", "021"), ("Denver", "CO", "802"), ("Miami", "FL", "331"),
          ("Atlanta", "GA", "303"), ("Portland", "OR", "972"), ("San Diego", "CA", "921"), ("Phoenix", "AZ", "850")]
STREETS = ["Oak St", "Maple Ave", "Lake Shore Dr", "Main St", "Elm St", "Pine Rd", "Cedar Ln", "Park Ave", "Hill St"]

customers, addresses, methods = [], [], []
addr_of, methods_of = defaultdict(list), defaultdict(list)


def add_customer(first, last, created):
    cid = len(customers) + 1
    customers.append(dict(customer_id=cid, email=f"{first.lower()}.{last.lower()}{cid}@example.com",
                          password_hash=hashlib.sha256(f"pw-{cid}-{rnd.random()}".encode()).hexdigest(),
                          first_name=first, last_name=last, creation_time=created))
    return cid


def add_address(cid, default):
    city, state, zip3 = rnd.choice(CITIES)
    a = dict(address_id=len(addresses) + 1, customer_id=cid, line1=f"{rnd.randint(1, 9999)} {rnd.choice(STREETS)}",
             city=city, state=state, postal_code=f"{zip3}{rnd.randint(10, 99)}", country="US", is_default=int(default))
    addresses.append(a)
    addr_of[cid].append(a["address_id"])


def add_method(cid, mtype, default, brand=None):
    m = dict(method_id=len(methods) + 1, customer_id=cid, type=mtype, provider="stripe",
             provider_token=("pm_" if mtype == "credit_card" else "ba_") + new_id()[:24],
             last4=f"{rnd.randint(0, 9999):04d}",
             brand=(brand or rnd.choice(["Visa", "Mastercard", "Amex", "Discover"])) if mtype == "credit_card" else None,
             is_default=int(default),
             exp_month=rnd.randint(1, 12) if mtype == "credit_card" else None,
             exp_year=rnd.randint(NOW.year + 1, NOW.year + 5) if mtype == "credit_card" else None)
    methods.append(m)
    methods_of[cid].append(m["method_id"])


SARAH = add_customer("Sarah", "Johnson", days_ago(420, 9, 30))
customers[0]["email"] = "sarah.johnson@example.com"
add_address(SARAH, True)
add_method(SARAH, "credit_card", True, "Visa")
add_method(SARAH, "bank_account", False)
while len(customers) < args.customers:
    age_days = 15 + 715 * rnd.random() ** 0.7          # most customers joined more than a year ago
    cid = add_customer(rnd.choice(FIRST), rnd.choice(LAST), NOW - timedelta(days=age_days, seconds=rnd.randint(0, 86399)))
    add_address(cid, True)
    if rnd.random() < 0.3:
        add_address(cid, False)
    add_method(cid, "credit_card" if rnd.random() < 0.85 else "bank_account", True)
    if rnd.random() < 0.25:
        add_method(cid, "credit_card" if rnd.random() < 0.5 else "bank_account", False)
CUST = {c["customer_id"]: c for c in customers}

# shipping options
SHIPPING = [dict(shipping_id=1, name="Standard", base_fee=5.99, min_days=4, max_days=6),
            dict(shipping_id=2, name="Economy", base_fee=3.99, min_days=6, max_days=10),
            dict(shipping_id=3, name="Expedited", base_fee=12.99, min_days=2, max_days=3),
            dict(shipping_id=4, name="Overnight", base_fee=24.99, min_days=1, max_days=1)]
SHIP = {s["shipping_id"]: s for s in SHIPPING}

# ----------------------------------------------------------------------------
# orders, carts, sessions, payments, shipments, returns
# ----------------------------------------------------------------------------
orders, order_items, payments, shipments, returns, return_items = [], [], [], [], [], []
carts, cart_items, sessions = [], [], []
sess_for_events = []      # (session dict, focus category, cart item ids or [])
CARRIERS = ["UPS", "FedEx", "USPS", "DHL"]


def add_session(cid, dev, start, end):
    end = min(max(end, start + timedelta(minutes=rnd.randint(3, 40))), NOW)
    s = dict(session_id=new_id(), customer_id=cid, device_type=dev, created_time=start, last_time_active=end)
    sessions.append(s)
    return s


def add_cart(cid, status, created, updated, lines, first_dev, last_dev, focus_cat):
    cart_id = len(carts) + 1
    carts.append(dict(cart_id=cart_id, customer_id=cid, status=status, last_device_type=last_dev,
                      created_time=created, updated_time=updated))
    seen = set()
    for variant_id, qty in lines:
        if variant_id in seen:
            continue
        seen.add(variant_id)
        cart_items.append(dict(cart_id=cart_id, variant_id=variant_id, quantity=qty,
                               time_added=between(created, updated), price=price_of(VARIANT[variant_id])))
    in_cart = [VARIANT[v]["item_id"] for v, _ in lines]
    # one session where the cart was created, a second one if it was updated later (maybe on another device)
    s1 = add_session(cid, first_dev, created - timedelta(minutes=rnd.randint(1, 10)), created + timedelta(minutes=rnd.randint(5, 30)))
    sess_for_events.append((s1, focus_cat, [(v, q) for v, q in lines]))
    if (updated - created) > timedelta(hours=1) or first_dev != last_dev:
        s2 = add_session(cid, last_dev, updated - timedelta(minutes=rnd.randint(5, 20)), updated + timedelta(minutes=rnd.randint(2, 15)))
        sess_for_events.append((s2, focus_cat, []))
    return cart_id


def order_lines(first_item=None):
    n = rnd.choices([1, 2, 3, 4], [45, 30, 15, 10])[0]
    picked = [first_item or pick_item()]
    while len(picked) < n:
        last_cat = ITEM[picked[-1]]["category_id"]
        # "bought together" patterns so Task 12 and the graph have a signal
        if last_cat == 2 and rnd.random() < 0.5:
            picked.append(pick_item(rnd.choice([3, 4])))
        elif last_cat == 6 and rnd.random() < 0.3:
            picked.append(pick_item(8))
        else:
            picked.append(pick_item())
    return [(pick_variant(i)["variant_id"], rnd.choices([1, 2, 3], [85, 12, 3])[0]) for i in dict.fromkeys(picked)]


def add_order(cid, placed, lines, ship_id=None, first_dev=None, last_dev=None, cart_created=None, force_status=None):
    order_id = len(orders) + 1
    ship_id = ship_id or rnd.choices([1, 2, 3, 4], [50, 20, 22, 8])[0]
    first_dev = first_dev or device()
    last_dev = last_dev or (first_dev if rnd.random() < 0.75 else device())
    cart_created = cart_created or max(placed - timedelta(minutes=rnd.randint(5, 2880)), CUST[cid]["creation_time"])
    focus = ITEM[VARIANT[lines[0][0]]["item_id"]]["category_id"]
    cart_id = add_cart(cid, "converted", cart_created, placed, lines, first_dev, last_dev, focus)
    subtotal = 0.0
    my_lines = []
    for variant_id, qty in lines:
        pr = price_of(VARIANT[variant_id])
        oi = dict(order_item_id=len(order_items) + 1, order_id=order_id, variant_id=variant_id, quantity=qty, price=pr)
        order_items.append(oi)
        my_lines.append(oi)
        subtotal += pr * qty
    subtotal = money(subtotal)
    tax = money(subtotal * 0.0825)
    fee = 0.0 if (ship_id in (1, 2) and subtotal >= 75) else SHIP[ship_id]["base_fee"]
    total = money(subtotal + tax + fee)
    method_id = rnd.choice(methods_of[cid])
    age = NOW - placed
    # status follows the real timeline: paid -> shipped -> delivered
    status, ship_row = None, None
    if force_status == "cancelled" or (force_status is None and age > timedelta(days=1) and rnd.random() < 0.03):
        status = "cancelled"
    else:
        shipped_at = placed + timedelta(hours=rnd.uniform(6, 48))
        if shipped_at > NOW:
            status = "pending" if age < timedelta(hours=2) else "paid"
        else:
            sh = SHIP[ship_id]
            delivered_at = shipped_at + timedelta(days=rnd.uniform(sh["min_days"] - 0.5, sh["max_days"] + 0.3))
            expected = (shipped_at + timedelta(days=sh["max_days"])).date()
            if delivered_at > NOW:
                status, delivered_at = "shipped", None
            else:
                status = "delivered"
            ship_row = dict(shipment_id=len(shipments) + 1, order_id=order_id, carrier=rnd.choice(CARRIERS),
                            track_num=f"1Z{rnd.getrandbits(48):012X}", shipped_at=shipped_at,
                            expected_delivery=expected, delivered_at=delivered_at)
            shipments.append(ship_row)
    if rnd.random() < 0.03:   # a failed attempt before the good one
        payments.append(dict(payment_id=len(payments) + 1, order_id=order_id, method_id=method_id, amount=total,
                             status="failed", provider_txn_id="ch_" + new_id()[:24], paid_at=placed - timedelta(minutes=2)))
    pay_status = {"pending": "authorized", "cancelled": "refunded"}.get(status, "captured")
    payments.append(dict(payment_id=len(payments) + 1, order_id=order_id, method_id=method_id, amount=total,
                         status=pay_status, provider_txn_id="ch_" + new_id()[:24],
                         paid_at=placed + timedelta(seconds=rnd.randint(5, 90))))
    orders.append(dict(order_id=order_id, customer_id=cid, address_id=addr_of[cid][0], shipping_id=ship_id,
                       status=status, subtotal=subtotal, tax=tax, fee=fee, total=total, placed_at=placed,
                       cart_id=cart_id))
    return order_id, my_lines, ship_row


def return_status(created):
    age = (NOW - created).days
    for limit, st in [(2, "initiated"), (4, "label_sent"), (8, "in_transit"), (11, "received")]:
        if age < limit:
            return st, created + timedelta(days=max(age - 0.5, 0))
    return None, created + timedelta(days=rnd.randint(11, 14))


def add_return(order_id, lines, created, resolution=None, reason=None, exchange_size=None, fee_rate=None):
    return_id = len(returns) + 1
    st, updated = return_status(created)
    total_refund = total_fee = 0.0
    any_exchange = False
    for oi in lines:
        v = VARIANT[oi["variant_id"]]
        item = ITEM[v["item_id"]]
        others = [x for x in variants_of[item["item_id"]] if x["variant_id"] != v["variant_id"] and x["color"] == v["color"]]
        res = resolution or ("exchange" if others and rnd.random() < 0.3 else "refund")
        exchange_id = None
        if res == "exchange" and others:
            pick = [x for x in others if x["size"] == exchange_size] if exchange_size else others
            exchange_id = (pick or others)[0]["variant_id"]
            amount, fee = 0.0, 0.0
            any_exchange = True
        else:
            line_value = oi["price"] * oi["quantity"]
            rate = fee_rate if fee_rate is not None else (
                0.15 if DEPT_OF[item["category_id"]] in ("electronics", "home decor") and rnd.random() < 0.6 else 0.0)
            fee = money(line_value * rate)
            amount = money(line_value - fee)
        total_refund += amount
        total_fee += fee
        return_items.append(dict(return_item_id=len(return_items) + 1, return_id=return_id, order_item_id=oi["order_item_id"],
                                 exchange_variant_id=exchange_id, quantity=oi["quantity"], amount=amount, fee=fee))
    resolution_final = "exchange" if any_exchange and total_refund == 0 else "refund"
    if st is None:
        st = "exchanged" if resolution_final == "exchange" else "refunded"
    returns.append(dict(return_id=return_id, order_id=order_id, shipping_id=rnd.choice([1, 2]),
                        reason=reason or rnd.choice(["wrong size", "changed my mind", "damaged item",
                                                     "not as described", "arrived too late", "better price elsewhere"]),
                        resolution=resolution_final, status=st, refund=money(total_refund), fee=money(total_fee),
                        created_time=created, updated_time=min(updated, NOW)))
    if st == "refunded" and total_refund > 0:
        o = orders[order_id - 1]
        first_pay = next(pp for pp in payments if pp["order_id"] == order_id and pp["status"] == "captured")
        payments.append(dict(payment_id=len(payments) + 1, order_id=order_id, method_id=first_pay["method_id"],
                             amount=money(total_refund), status="refunded", provider_txn_id="re_" + new_id()[:24],
                             paid_at=min(updated, NOW)))


def v_of(item_id, size=None, color=None):
    for v in variants_of[item_id]:
        if (size is None or v["size"] == size) and (color is None or v["color"] == color):
            return v["variant_id"]
    return variants_of[item_id][0]["variant_id"]


# --- Sarah's story -----------------------------------------------------------
sarah_events = []   # explicit events for Sarah
shirt, bottle, lamp = pick_item(7), pick_item(16), pick_item(12)
speaker, shoes, mat, cushion = pick_item(3), pick_item(8), pick_item(15), pick_item(13)
jacket, lamp2 = pick_item(9), pick_item(12)
sarah_plan = [  # days ago, hour, lines, shipping, first device, last device
    (330, 20, [(pick_variant(shirt)["variant_id"], 1), (pick_variant(bottle)["variant_id"], 1)], 1, "laptop", "laptop"),
    (265, 21, [(pick_variant(lamp)["variant_id"], 1)], 1, "desktop", "desktop"),
    (190, 13, [(pick_variant(speaker)["variant_id"], 1)], 2, "mobile", "mobile"),
    (120, 18, [(pick_variant(shoes)["variant_id"], 1)], 1, "tablet", "tablet"),
    (55, 11, [(pick_variant(mat)["variant_id"], 1), (pick_variant(cushion)["variant_id"], 2)], 1, "laptop", "laptop"),
]
sarah_orders = []
for d, h, lines, ship, d1, d2 in sarah_plan:
    placed = days_ago(d, h, rnd.randint(0, 59))
    oid, lns, _ = add_order(SARAH, placed, lines, ship, d1, d2, placed - timedelta(minutes=25), force_status="delivered")
    sarah_orders.append((oid, lns))
# lamp order: returned and refunded, with a 15% restocking fee
lamp_order, lamp_lines = sarah_orders[1]
add_return(lamp_order, lamp_lines, days_ago(255, 10), "refund", "changed my mind", fee_rate=0.15)

# The story order: headphones + aqua-blue dress (S) + vase. Cart started on the tablet,
# finished on the laptop hours later. Mid-tier shipping (Expedited).
story_cart_start = days_ago(21, 10, 15)
story_placed = days_ago(21, 16, 40)
story_lines = [(v_of(STORY_HEADPHONES, color="black"), 1), (v_of(STORY_DRESS, "S", "aqua blue"), 1),
               (v_of(STORY_VASE, color="sky blue"), 1)]
story_order, story_ol, _ = add_order(SARAH, story_placed, story_lines, 3, "tablet", "laptop", story_cart_start,
                                     force_status="delivered")
for pay in payments:            # Sarah pays the story order with her credit card
    if pay["order_id"] == story_order:
        pay["method_id"] = methods_of[SARAH][0]
# the dress is one size too small -> exchange for M, still in transit back to the warehouse
dress_line = [oi for oi in story_ol if VARIANT[oi["variant_id"]]["item_id"] == STORY_DRESS]
add_return(story_order, dress_line, days_ago(6, 9), "exchange", "wrong size", exchange_size="M")

# an abandoned cart on mobile and an active cart (tablet -> laptop)
add_cart(SARAH, "abandoned", days_ago(100, 22), days_ago(100, 22, 30), [(pick_variant(jacket)["variant_id"], 1)],
         "mobile", "mobile", 9)
add_cart(SARAH, "active", days_ago(2, 9, 10), days_ago(1, 19, 5), [(v_of(lamp2), 1)], "tablet", "laptop", 12)

# Sarah's views (past six months) and searches (past 30 days, all times of day)
for d, h, m in [(150, 20, 5), (95, 13, 30), (60, 10, 0), (40, 21, 10), (33, 22, 45)]:
    sarah_events.append(dict(type="view", item_id=pick_item(), device="laptop", ts=days_ago(d, h, m)))
for d, h, m in [(28, 23, 40), (27, 1, 15), (25, 8, 30), (21, 10, 20), (21, 10, 25)]:
    sarah_events.append(dict(type="view", item_id=pick_item(2), device="tablet", ts=days_ago(d, h, m + 2)))
for d, h, m, it, dev in [(21, 10, 28, STORY_HEADPHONES, "tablet"), (21, 13, 5, STORY_DRESS, "tablet"),
                         (21, 16, 10, STORY_VASE, "laptop"), (12, 20, 50, STORY_DRESS, "mobile"),
                         (5, 2, 35, lamp2, "mobile"), (3, 19, 5, pick_item(2), "laptop"), (2, 9, 20, lamp2, "tablet"),
                         (1, 19, 0, lamp2, "laptop")]:
    sarah_events.append(dict(type="view", item_id=it, device=dev, ts=days_ago(d, h, m), duration_ms=rnd.randint(20000, 180000)))
for d, h, m, q, dev in [(28, 23, 38, "wireless headphones", "tablet"), (27, 1, 12, "noise cancelling headphones", "tablet"),
                        (25, 8, 28, "headphones battery life", "laptop"), (22, 13, 2, "summer dress", "laptop"),
                        (21, 10, 18, "wireless headphones", "tablet"), (21, 13, 0, "summer dress", "tablet"),
                        (21, 16, 5, "ceramic vase", "laptop"), (12, 20, 45, "blue dress", "mobile"),
                        (5, 2, 30, "table lamp", "mobile"), (3, 19, 0, "wireless headphones", "laptop"),
                        (2, 9, 15, "table lamp", "tablet")]:
    sarah_events.append(dict(type="search", query=q, results_count=rnd.randint(8, 60), device=dev, ts=days_ago(d, h, m)))
for (it, dev, d, h, m) in [(STORY_HEADPHONES, "tablet", 21, 10, 32), (STORY_DRESS, "tablet", 21, 13, 8),
                           (STORY_VASE, "laptop", 21, 16, 15), (lamp2, "tablet", 2, 9, 25)]:
    vid = story_lines[[STORY_HEADPHONES, STORY_DRESS, STORY_VASE].index(it)][0] if it != lamp2 else v_of(lamp2)
    sarah_events.append(dict(type="add_to_cart", item_id=it, variant_id=vid, quantity=1, device=dev, ts=days_ago(d, h, m)))

# --- everyone else -----------------------------------------------------------
cust_ids = [c["customer_id"] for c in customers if c["customer_id"] != SARAH]
cust_w = [rnd.lognormvariate(0, 1.0) for _ in cust_ids]
cust_cw = cumulative(cust_w)
for _ in range(args.orders):
    placed = between(YEAR_AGO, NOW - timedelta(minutes=30))   # orders spread evenly over the year
    while True:                                               # pick a customer who already existed
        cid = rnd.choices(cust_ids, cum_weights=cust_cw)[0]
        if CUST[cid]["creation_time"] + timedelta(days=1) < placed:
            break
    add_order(cid, placed, order_lines())

# returns: ~6% of delivered orders
delivered = [o for o in orders if o["status"] == "delivered" and o["customer_id"] != SARAH]
lines_of = defaultdict(list)
for oi in order_items:
    lines_of[oi["order_id"]].append(oi)
ship_of = {s["order_id"]: s for s in shipments}
for o in rnd.sample(delivered, int(len(delivered) * 0.06)):
    created = ship_of[o["order_id"]]["delivered_at"] + timedelta(days=rnd.uniform(1, 20))
    if created >= NOW:
        continue
    lines = lines_of[o["order_id"]]
    chosen = rnd.sample(lines, 2) if len(lines) > 1 and rnd.random() < 0.15 else [rnd.choice(lines)]
    add_return(o["order_id"], chosen, created)

# carts that never became an order
active_customers = rnd.sample(cust_ids, args.active_carts)
for cid in active_customers:
    created = between(max(CUST[cid]["creation_time"], NOW - timedelta(days=29)), NOW - timedelta(hours=1))
    updated = between(created, min(created + timedelta(days=2), NOW))
    lines = order_lines()
    d1 = device()
    add_cart(cid, "active", created, updated, lines, d1, d1 if rnd.random() < 0.7 else device(),
             ITEM[VARIANT[lines[0][0]]["item_id"]]["category_id"])
for _ in range(args.abandoned_carts):
    cid = rnd.choice(cust_ids)
    start = max(CUST[cid]["creation_time"], YEAR_AGO)
    if start >= NOW - timedelta(days=33):
        continue
    created = between(start, NOW - timedelta(days=33))
    updated = created + timedelta(minutes=rnd.randint(1, 600))
    lines = order_lines()
    d1 = device()
    add_cart(cid, "abandoned", created, updated, lines, d1, d1, ITEM[VARIANT[lines[0][0]]["item_id"]]["category_id"])

# ----------------------------------------------------------------------------
# events (MongoDB) - generated inside sessions, so device and time match
# ----------------------------------------------------------------------------
events = []


def session_events(s, focus, cart_lines, n):
    t0, t1 = s["created_time"], s["last_time_active"]
    times = sorted(between(t0, t1) for _ in range(n))
    out = []
    cat = focus or rnd.choices(LEAF_IDS, LEAF_W)[0]
    k = 0
    if rnd.random() < 0.6 and n > 0:   # many sessions start with a search
        out.append(dict(type="search", query=rnd.choice(SEARCH_TERMS[cat]), results_count=rnd.randint(0, 120)))
        k += 1
    for v, q in cart_lines:            # items that ended up in the cart were viewed and added
        it = VARIANT[v]["item_id"]
        out.append(dict(type="view", item_id=it, duration_ms=rnd.randint(8000, 240000)))
        out.append(dict(type="add_to_cart", item_id=it, variant_id=v, quantity=q))
    while len(out) < n:
        r = rnd.random()
        it = pick_item(cat) if rnd.random() < 0.7 else pick_item()
        if r < 0.58:
            out.append(dict(type="view", item_id=it, duration_ms=rnd.randint(2000, 300000)))
        elif r < 0.80:
            out.append(dict(type="click", item_id=it, source=rnd.choice(["search_results", "category_page", "recommendations", "home_page"]),
                            position=rnd.randint(1, 30)))
        elif r < 0.90:
            out.append(dict(type="search", query=rnd.choice(SEARCH_TERMS[rnd.choice(LEAF_IDS)]), results_count=rnd.randint(0, 120)))
        elif r < 0.97:
            out.append(dict(type="add_to_cart", item_id=it, variant_id=pick_variant(it)["variant_id"], quantity=1))
        else:
            out.append(dict(type="remove_from_cart", item_id=it, variant_id=pick_variant(it)["variant_id"], quantity=1))
    times = sorted(between(t0, t1) for _ in range(len(out)))
    for e, t in zip(out, times):
        if t < YEAR_AGO or t > NOW:
            continue
        e.update(customer_id=s["customer_id"], session_id=s["session_id"], device=s["device_type"], ts=t)
        events.append(e)


for s, focus, lines in sess_for_events:
    if s["customer_id"] == SARAH:
        continue
    n = len(lines) * 2 + rnd.randint(0, 1) if lines else rnd.randint(0, 2)
    session_events(s, focus, lines, n)

# Sarah's explicit events, each attached to one of her sessions on the same device
sarah_sessions = [s for s in sessions if s["customer_id"] == SARAH]
for e in sarah_events:
    s = add_session(SARAH, e["device"], e["ts"] - timedelta(minutes=3), e["ts"] + timedelta(minutes=10))
    e.update(customer_id=SARAH, session_id=s["session_id"])
    events.append(e)

# extra browsing sessions until we reach the target number of events
while len(events) < args.events:
    cid = rnd.choice(cust_ids)
    start = max(CUST[cid]["creation_time"], YEAR_AGO)
    t = between(start, NOW - timedelta(minutes=5))
    s = add_session(cid, device(), t, t + timedelta(minutes=rnd.randint(3, 45)))
    session_events(s, None, [], rnd.randint(1, 8))

# ----------------------------------------------------------------------------
# write files
# ----------------------------------------------------------------------------
def write_csv(name, rows, cols):
    with open(os.path.join(args.out, f"{name}.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for r in rows:
            out = []
            for c in cols:
                v = r.get(c)
                if isinstance(v, datetime):
                    v = fmt(v)
                elif v is None:
                    v = ""
                out.append(v)
            w.writerow(out)


write_csv("category", [dict(category_id=a, name=b, parent_category_id=c) for a, b, c in CATEGORIES],
          ["category_id", "name", "parent_category_id"])
write_csv("customer", customers, ["customer_id", "email", "password_hash", "first_name", "last_name", "creation_time"])
write_csv("address", addresses, ["address_id", "customer_id", "line1", "city", "state", "postal_code", "country", "is_default"])
write_csv("method", methods, ["method_id", "customer_id", "type", "provider", "provider_token", "last4", "brand",
                              "is_default", "exp_month", "exp_year"])
write_csv("shipping", SHIPPING, ["shipping_id", "name", "base_fee", "min_days", "max_days"])
write_csv("item", items, ["item_id", "category_id", "name", "description", "base_price", "brand", "created_time"])
write_csv("item_variant", variants, ["variant_id", "item_id", "sku", "size", "color", "price_override",
                                     "stock_quantity", "updated_time"])
write_csv("session", sorted(sessions, key=lambda s: s["created_time"]),
          ["session_id", "customer_id", "device_type", "created_time", "last_time_active"])
write_csv("cart", carts, ["cart_id", "customer_id", "status", "last_device_type", "created_time", "updated_time"])
write_csv("cart_item", cart_items, ["cart_id", "variant_id", "quantity", "time_added", "price"])
write_csv("orders", orders, ["order_id", "customer_id", "address_id", "shipping_id", "status", "subtotal", "tax", "fee",
                             "total", "placed_at", "cart_id"])
write_csv("order_item", order_items, ["order_item_id", "order_id", "variant_id", "quantity", "price"])
write_csv("payment", payments, ["payment_id", "order_id", "method_id", "amount", "status", "provider_txn_id", "paid_at"])
write_csv("shipment", shipments, ["shipment_id", "order_id", "carrier", "track_num", "shipped_at", "expected_delivery",
                                  "delivered_at"])
write_csv("returns", returns, ["return_id", "order_id", "shipping_id", "reason", "resolution", "status", "refund", "fee",
                               "created_time", "updated_time"])
write_csv("return_item", return_items, ["return_item_id", "return_id", "order_item_id", "exchange_variant_id",
                                        "quantity", "amount", "fee"])

with open(os.path.join(args.out, "item_spec.jsonl"), "w", encoding="utf-8") as f:
    for d in specs:
        f.write(json.dumps(d) + "\n")
events.sort(key=lambda e: e["ts"])
with open(os.path.join(args.out, "events.jsonl"), "w", encoding="utf-8") as f:
    for e in events:
        e = dict(e)
        e["ts"] = iso(e["ts"])
        f.write(json.dumps(e) + "\n")

summary = {
    "generated_at": fmt(NOW), "customers": len(customers), "items": len(items), "item_variants": len(variants),
    "orders": len(orders), "order_items": len(order_items), "payments": len(payments), "shipments": len(shipments),
    "returns": len(returns), "return_items": len(return_items), "carts": len(carts), "cart_items": len(cart_items),
    "sessions": len(sessions), "events": len(events), "item_spec": len(specs), "sarah_customer_id": SARAH,
}
with open(os.path.join(args.out, "summary.json"), "w") as f:
    json.dump(summary, f, indent=2)
print(json.dumps(summary, indent=2))
