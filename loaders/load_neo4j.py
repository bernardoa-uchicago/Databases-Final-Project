"""Load the graph into Neo4j from the generated data (same IDs as MySQL).

Nodes: Customer, Item, Category
Relationships: PURCHASED, VIEWED, IN_CATEGORY, CHILD_OF, BOUGHT_WITH
"""
import time
from collections import Counter, defaultdict
from itertools import combinations

from neo4j import GraphDatabase

from common import batches, config, read_dicts, read_jsonl

CONSTRAINTS = [
    "CREATE CONSTRAINT customer_id IF NOT EXISTS FOR (c:Customer) REQUIRE c.customer_id IS UNIQUE",
    "CREATE CONSTRAINT item_id IF NOT EXISTS FOR (i:Item) REQUIRE i.item_id IS UNIQUE",
    "CREATE CONSTRAINT category_id IF NOT EXISTS FOR (k:Category) REQUIRE k.category_id IS UNIQUE",
    "CREATE INDEX category_name IF NOT EXISTS FOR (k:Category) ON (k.name)",
]


def load(session, label, query, rows, size=5000):
    start = time.time()
    for chunk in batches(rows, size):
        session.run(query, rows=chunk).consume()
    print(f"  neo4j {label:<12} {len(rows):>8}  ({time.time() - start:.1f}s)")


def main():
    driver = GraphDatabase.driver(config.NEO4J_URI, auth=(config.NEO4J_USER, config.NEO4J_PASSWORD))
    with driver.session() as s:
        s.run("MATCH (n) CALL { WITH n DETACH DELETE n } IN TRANSACTIONS OF 10000 ROWS").consume()
        for c in CONSTRAINTS:
            s.run(c).consume()

        cats = [{"id": int(c["category_id"]), "name": c["name"],
                 "parent": int(c["parent_category_id"]) if c["parent_category_id"] else None}
                for c in read_dicts("category")]
        load(s, "Category", "UNWIND $rows AS r MERGE (k:Category {category_id: r.id}) SET k.name = r.name", cats)
        load(s, "CHILD_OF", """UNWIND $rows AS r WITH r WHERE r.parent IS NOT NULL
                MATCH (k:Category {category_id: r.id}), (p:Category {category_id: r.parent})
                MERGE (k)-[:CHILD_OF]->(p)""", cats)

        items = [{"id": int(i["item_id"]), "name": i["name"], "brand": i["brand"],
                  "price": float(i["base_price"]), "cat": int(i["category_id"])} for i in read_dicts("item")]
        load(s, "Item", """UNWIND $rows AS r
                CREATE (i:Item {item_id: r.id, name: r.name, brand: r.brand, base_price: r.price})
                WITH i, r MATCH (k:Category {category_id: r.cat}) CREATE (i)-[:IN_CATEGORY]->(k)""", items)

        custs = [{"id": int(c["customer_id"]), "name": f"{c['first_name']} {c['last_name']}"}
                 for c in read_dicts("customer")]
        load(s, "Customer", "UNWIND $rows AS r CREATE (:Customer {customer_id: r.id, name: r.name})", custs)

        item_of_variant = {v["variant_id"]: int(v["item_id"]) for v in read_dicts("item_variant")}
        orders = {o["order_id"]: o for o in read_dicts("orders") if o["status"] != "cancelled"}
        bought = defaultdict(lambda: 0)          # (order, customer, item) -> quantity
        items_in_order = defaultdict(set)
        for oi in read_dicts("order_item"):
            o = orders.get(oi["order_id"])
            if not o:
                continue
            it = item_of_variant[oi["variant_id"]]
            bought[(int(o["order_id"]), int(o["customer_id"]), it, o["placed_at"].replace(" ", "T"))] += int(oi["quantity"])
            items_in_order[oi["order_id"]].add(it)
        purchased = [{"o": k[0], "c": k[1], "i": k[2], "t": k[3], "q": q} for k, q in bought.items()]
        load(s, "PURCHASED", """UNWIND $rows AS r
                MATCH (c:Customer {customer_id: r.c}), (i:Item {item_id: r.i})
                CREATE (c)-[:PURCHASED {order_id: r.o, quantity: r.q, purchased_at: datetime(r.t)}]->(i)""", purchased)

        pairs = Counter()
        for its in items_in_order.values():
            for a, b in combinations(sorted(its), 2):
                pairs[(a, b)] += 1
        bw = [{"a": a, "b": b, "n": n} for (a, b), n in pairs.items()]
        load(s, "BOUGHT_WITH", """UNWIND $rows AS r
                MATCH (a:Item {item_id: r.a}), (b:Item {item_id: r.b})
                CREATE (a)-[:BOUGHT_WITH {count: r.n}]->(b)""", bw)

        views = {}
        for e in read_jsonl("events.jsonl"):
            if e["type"] == "view":
                k = (e["customer_id"], e["item_id"])
                cnt, _ = views.get(k, (0, None))
                views[k] = (cnt + 1, e["ts"])      # file is sorted, so the last ts is the latest
        viewed = [{"c": c, "i": i, "n": n, "t": t} for (c, i), (n, t) in views.items()]
        load(s, "VIEWED", """UNWIND $rows AS r
                MATCH (c:Customer {customer_id: r.c}), (i:Item {item_id: r.i})
                CREATE (c)-[:VIEWED {view_count: r.n, last_viewed_at: datetime(r.t)}]->(i)""", viewed, 10000)
    driver.close()


if __name__ == "__main__":
    main()
