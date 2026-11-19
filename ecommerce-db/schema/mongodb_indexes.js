// Extra MongoDB indexes for the Part 2 tasks (run after measuring "before").
// mongosh "mongodb://localhost:27017" schema/mongodb_indexes.js
db = db.getSiblingDB("ecommerce");

// Task 1: all items of a department (fashion)
db.item_spec.createIndex({ department: 1 });

// Task 2 (last 5 views of Sarah) and Task 6 (Sarah's searches in the past 30 days)
db.events.createIndex({ customer_id: 1, type: 1, ts: -1 });

// Task 5: view count per product
db.events.createIndex({ type: 1, item_id: 1 });
