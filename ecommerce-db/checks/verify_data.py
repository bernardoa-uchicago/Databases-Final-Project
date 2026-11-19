"""Check the generated files before loading: volumes, foreign keys, unique keys,
time range and Sarah's history. Run: python checks/verify_data.py"""
import os
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "loaders"))
from common import read_dicts, read_jsonl  # noqa: E402

ok = True


def check(cond, msg):
    global ok
    print(("  OK   " if cond else "  FAIL ") + msg)
    ok = ok and cond


T = {t: read_dicts(t) for t in ["category", "customer", "address", "method", "shipping", "item", "item_variant",
                                 "session", "cart", "cart_item", "orders", "order_item", "payment", "shipment",
                                 "returns", "return_item"]}
events = list(read_jsonl("events.jsonl"))
specs = list(read_jsonl("item_spec.jsonl"))
ts = lambda s: datetime.strptime(s, "%Y-%m-%d %H:%M:%S")
now = max(ts(o["placed_at"]) for o in T["orders"]) + timedelta(hours=1)

print("Volumes")
check(len(T["customer"]) >= 10_000, f"customers {len(T['customer'])} >= 10,000")
check(len(T["item"]) >= 5_000, f"items {len(T['item'])} >= 5,000")
check(len(T["orders"]) >= 100_000, f"orders {len(T['orders'])} >= 100,000")
check(len(events) >= 500_000, f"events {len(events)} >= 500,000")
check(len(specs) == len(T["item"]), "one item_spec document per item")

print("Foreign keys")
FK = [("address", "customer_id", "customer"), ("method", "customer_id", "customer"), ("item", "category_id", "category"),
      ("item_variant", "item_id", "item"), ("session", "customer_id", "customer"), ("cart", "customer_id", "customer"),
      ("cart_item", "cart_id", "cart"), ("cart_item", "variant_id", "item_variant"), ("orders", "customer_id", "customer"),
      ("orders", "address_id", "address"), ("orders", "shipping_id", "shipping"), ("orders", "cart_id", "cart"),
      ("order_item", "order_id", "orders"), ("order_item", "variant_id", "item_variant"), ("payment", "order_id", "orders"),
      ("payment", "method_id", "method"), ("shipment", "order_id", "orders"), ("returns", "order_id", "orders"),
      ("returns", "shipping_id", "shipping"), ("return_item", "return_id", "returns"),
      ("return_item", "order_item_id", "order_item"), ("return_item", "exchange_variant_id", "item_variant")]
PK = {"category": "category_id", "customer": "customer_id", "address": "address_id", "method": "method_id",
      "shipping": "shipping_id", "item": "item_id", "item_variant": "variant_id", "session": "session_id",
      "cart": "cart_id", "orders": "order_id", "order_item": "order_item_id", "returns": "return_id"}
keys = {t: {r[k] for r in T[t]} for t, k in PK.items()}
for child, col, parent in FK:
    bad = sum(1 for r in T[child] if r[col] is not None and r[col] not in keys[parent])
    check(bad == 0, f"{child}.{col} -> {parent} ({bad} broken)")
for e in events:
    if str(e["customer_id"]) not in keys["customer"] or ("item_id" in e and str(e["item_id"]) not in keys["item"]):
        check(False, "event with unknown customer/item")
        break
else:
    check(True, "events point to existing customers and items")

print("Unique keys and rules")
for t, k in PK.items():
    check(len(keys[t]) == len(T[t]), f"{t}.{k} is unique")
check(len({r["email"] for r in T["customer"]}) == len(T["customer"]), "customer.email unique")
check(len({r["sku"] for r in T["item_variant"]}) == len(T["item_variant"]), "item_variant.sku unique")
oc = [o["cart_id"] for o in T["orders"] if o["cart_id"]]
check(len(oc) == len(set(oc)), "orders.cart_id unique")
act = Counter(c["customer_id"] for c in T["cart"] if c["status"] == "active")
check(max(act.values()) == 1, "at most one active cart per customer")
check(len({(r["cart_id"], r["variant_id"]) for r in T["cart_item"]}) == len(T["cart_item"]), "cart_item PK unique")
check(all(int(v["stock_quantity"]) >= 0 for v in T["item_variant"]), "stock_quantity >= 0")

print("Time range (past 12 months)")
placed = [ts(o["placed_at"]) for o in T["orders"]]
check(min(placed) >= now - timedelta(days=366), f"oldest order {min(placed):%Y-%m-%d}")
check(sum(p >= now - timedelta(days=30) for p in placed) > 1000, "orders in the past 30 days")
ev_ts = [datetime.strptime(e["ts"], "%Y-%m-%dT%H:%M:%S") for e in events]
check(min(ev_ts) >= now - timedelta(days=366) and max(ev_ts) <= now, "events inside the last 12 months")

print("Sarah (customer_id 1)")
cust = {c["customer_id"]: c for c in T["customer"]}
check(cust["1"]["first_name"] == "Sarah", f"customer 1 is {cust['1']['first_name']} {cust['1']['last_name']}")
s_orders = [o for o in T["orders"] if o["customer_id"] == "1"]
check(len(s_orders) >= 5, f"{len(s_orders)} orders")
variant_item = {v["variant_id"]: v["item_id"] for v in T["item_variant"]}
item_cat = {i["item_id"]: i["category_id"] for i in T["item"]}
s_ids = {o["order_id"] for o in s_orders}
hp = [oi for oi in T["order_item"] if oi["order_id"] in s_ids and item_cat[variant_item[oi["variant_id"]]] == "2"]
check(len(hp) >= 1, "at least one order with headphones")
s_ret = [r for r in T["returns"] if r["order_id"] in s_ids]
check(len(s_ret) >= 1, f"{len(s_ret)} returns: " + ", ".join(f"{r['resolution']}/{r['status']}" for r in s_ret))
s_ev = [e for e in events if e["customer_id"] == 1]
views6 = [e for e in s_ev if e["type"] == "view" and datetime.strptime(e["ts"], "%Y-%m-%dT%H:%M:%S") >= now - timedelta(days=182)]
search30 = [e for e in s_ev if e["type"] == "search" and datetime.strptime(e["ts"], "%Y-%m-%dT%H:%M:%S") >= now - timedelta(days=30)]
check(len(views6) >= 5, f"{len(views6)} views in the past six months")
check(len(search30) >= 3, f"{len(search30)} searches in the past 30 days")
devs = {c["last_device_type"] for c in T["cart"] if c["customer_id"] == "1"}
check(len(devs) >= 2, f"carts on devices: {sorted(devs)}")
check(any(c["status"] == "active" for c in T["cart"] if c["customer_id"] == "1"), "Sarah has an active cart")

print("Quick task previews")
print(f"  Task 3: {sum(int(v['stock_quantity']) < 5 for v in T['item_variant'])} variants with stock < 5")
recent = [c for c in T["cart"] if ts(c["created_time"]) >= now - timedelta(days=30)]
nc = sum(c["status"] != "converted" for c in recent)
print(f"  Task 11: {nc}/{len(recent)} carts in the past 30 days never converted ({100 * nc / len(recent):.1f}%)")
print(f"  Task 7: {sum(c['status'] == 'active' for c in T['cart'])} active carts")
print(f"  Task 9 (all): {len(T['returns'])} returns, {len(T['return_item'])} returned lines")

print("\nALL CHECKS PASSED" if ok else "\nSOME CHECKS FAILED")
sys.exit(0 if ok else 1)
