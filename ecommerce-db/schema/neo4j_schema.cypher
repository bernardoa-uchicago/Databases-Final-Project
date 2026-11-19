// Neo4j 5 graph model. loaders/load_neo4j.py creates these constraints and loads the data.
//
// Nodes
//   (:Customer {customer_id, name})
//   (:Item     {item_id, name, brand, base_price})
//   (:Category {category_id, name})
//
// Relationships
//   (:Customer)-[:PURCHASED {order_id, quantity, purchased_at}]->(:Item)
//   (:Customer)-[:VIEWED {view_count, last_viewed_at}]->(:Item)
//   (:Item)-[:IN_CATEGORY]->(:Category)
//   (:Category)-[:CHILD_OF]->(:Category)
//   (:Item)-[:BOUGHT_WITH {count}]->(:Item)      // count = orders that contain both items

CREATE CONSTRAINT customer_id IF NOT EXISTS FOR (c:Customer) REQUIRE c.customer_id IS UNIQUE;
CREATE CONSTRAINT item_id     IF NOT EXISTS FOR (i:Item)     REQUIRE i.item_id IS UNIQUE;
CREATE CONSTRAINT category_id IF NOT EXISTS FOR (k:Category) REQUIRE k.category_id IS UNIQUE;
CREATE INDEX category_name IF NOT EXISTS FOR (k:Category) ON (k.name);
