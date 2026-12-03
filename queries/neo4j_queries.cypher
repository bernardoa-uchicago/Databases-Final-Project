// Q12
MATCH (:Category {name: 'headphones'})<-[:IN_CATEGORY]-(h:Item)<-[hp:PURCHASED]-(c:Customer)-[p:PURCHASED]->(other:Item)
WHERE hp.order_id = p.order_id
  AND NOT (other)-[:IN_CATEGORY]->(:Category {name: 'headphones'})
RETURN other.item_id AS item_id, other.name AS name, count(DISTINCT p.order_id) AS orders_together
ORDER BY orders_together DESC, item_id
LIMIT 3;