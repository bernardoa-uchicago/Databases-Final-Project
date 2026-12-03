db = db.getSiblingDB("ecommerce");

// Q1
db.item_spec.find(
    {"department": "fashion"},
    {_id: 0, "item_id": 1, "name": 1, "attributes": 1, "available_sizes": 1, "available_colors": 1}
);

// Q4
db.item_spec.find(
    {
        "department": "fashion",
        "$or": [
            { "available_sizes": "L" },
            { "available_colors": /blue/i }
            ]
        },
    {_id: 0, "item_id": 1, "name": 1, "attributes": 1, "available_sizes": 1, "available_colors": 1}
);

// Q5
db.events.aggregate([
    {"$match": {"type": "view"}},
    {"$group":
        {"_id": "$item_id",
         "views": {"$sum": 1 }}
        },
    {"$sort": {"views": -1}},
    {"$lookup": {"from": "item_spec", "localField": "_id", "foreignField": "item_id", "as": "item"}},
    {"$project": {_id: 0, "item.name": 1, "views": 1}}
]);