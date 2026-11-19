"""Fill Redis from the generated data (the same data that is in MySQL and MongoDB).

Keys: stock:{variant_id}, cart:{customer_id}, cart:{customer_id}:meta,
      session:{session_id} (recent sessions only), recent:{customer_id}
See schema/redis_keys.md.
"""
from collections import defaultdict, deque
from datetime import datetime, timedelta

import redis

from common import config, read_dicts, read_jsonl

PREFIXES = ["stock:*", "cart:*", "session:*", "recent:*"]


def main():
    r = redis.Redis(**config.REDIS, decode_responses=True)
    for pattern in PREFIXES:                      # remove old keys of this project only
        keys = list(r.scan_iter(pattern, count=5000))
        for i in range(0, len(keys), 5000):
            r.delete(*keys[i:i + 5000])

    pipe = r.pipeline(transaction=False)

    variants = read_dicts("item_variant")
    for v in variants:
        pipe.set(f"stock:{v['variant_id']}", v["stock_quantity"])
    pipe.execute()
    print(f"  redis stock      {len(variants):>8} keys")

    active = {c["cart_id"]: c for c in read_dicts("cart") if c["status"] == "active"}
    n_items = 0
    for ci in read_dicts("cart_item"):
        c = active.get(ci["cart_id"])
        if c:
            pipe.hset(f"cart:{c['customer_id']}", ci["variant_id"], ci["quantity"])
            n_items += 1
    for c in active.values():
        pipe.hset(f"cart:{c['customer_id']}:meta", mapping={
            "cart_id": c["cart_id"], "last_device_type": c["last_device_type"], "updated_time": c["updated_time"]})
    pipe.execute()
    print(f"  redis carts      {len(active):>8} active carts ({n_items} items)")

    # only sessions that were active in the last 24 hours are "live"
    cutoff = datetime.now() - timedelta(hours=24)
    n = 0
    for s in read_dicts("session"):
        if datetime.strptime(s["last_time_active"], "%Y-%m-%d %H:%M:%S") >= cutoff:
            key = f"session:{s['session_id']}"
            pipe.hset(key, mapping={"customer_id": s["customer_id"], "device_type": s["device_type"],
                                    "created_time": s["created_time"], "last_time_active": s["last_time_active"]})
            pipe.expire(key, config.SESSION_TTL)
            n += 1
    pipe.execute()
    print(f"  redis sessions   {n:>8} live sessions")

    # recently viewed: last 20 distinct items per customer, newest first (events file is sorted by time)
    recent = defaultdict(deque)
    for e in read_jsonl("events.jsonl"):
        if e["type"] != "view":
            continue
        dq = recent[e["customer_id"]]
        if e["item_id"] in dq:
            dq.remove(e["item_id"])
        dq.append(e["item_id"])
        if len(dq) > 20:
            dq.popleft()
    for cid, dq in recent.items():
        pipe.rpush(f"recent:{cid}", *reversed(dq))
    pipe.execute()
    print(f"  redis recent     {len(recent):>8} lists")


if __name__ == "__main__":
    main()
