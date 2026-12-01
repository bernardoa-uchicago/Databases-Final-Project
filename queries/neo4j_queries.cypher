MATCH (h:Item)-[:IN_CATEGORY]->(:Category {name: 'headphones'})
MATCH (h)-[b:BOUGHT_WITH]-(other:Item)
WHERE NOT (other)-[:IN_CATEGORY]->(:Category {name: 'headphones'})
RETURN other.item_id, other.name, SUM(b.count) AS times_together
ORDER BY times_together DESC
LIMIT 3