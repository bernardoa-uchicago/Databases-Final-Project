// MongoDB 7.0 setup. Run with: mongosh "mongodb://localhost:27017" schema/mongodb_setup.js
// (load_mongo.py runs the same commands from Python, so this file is the reference.)
db = db.getSiblingDB("ecommerce");
db.item_spec.drop();
db.events.drop();

// item_spec: category-specific attributes, one document per item.
// item_id is the same ID as item.item_id in MySQL.
db.createCollection("item_spec", {
  validator: { $jsonSchema: {
    bsonType: "object",
    required: ["item_id", "name", "category", "department", "attributes"],
    properties: {
      item_id:          { bsonType: "int" },
      name:             { bsonType: "string" },
      category:         { bsonType: "string" },   // leaf category, e.g. "dresses", "headphones"
      department:       { bsonType: "string" },   // top category, e.g. "fashion", "electronics"
      attributes:       { bsonType: "object" },   // different fields for every category
      available_sizes:  { bsonType: "array" },    // copy of the variants in MySQL
      available_colors: { bsonType: "array" },
      size_comparison:  { bsonType: "array" }     // only for home decor (visualization tool)
    }
  }}
});
db.item_spec.createIndex({ item_id: 1 }, { unique: true });

// events: behavior tracking (view, search, click, add_to_cart, remove_from_cart).
// Each event stores only the fields it needs.
db.createCollection("events", {
  validator: { $jsonSchema: {
    bsonType: "object",
    required: ["customer_id", "type", "ts"],
    properties: {
      customer_id:   { bsonType: "int" },
      session_id:    { bsonType: "string" },
      device:        { enum: ["tablet", "laptop", "mobile", "desktop"] },
      type:          { enum: ["view", "search", "click", "add_to_cart", "remove_from_cart"] },
      item_id:       { bsonType: "int" },
      variant_id:    { bsonType: "int" },
      query:         { bsonType: "string" },
      results_count: { bsonType: "int" },
      source:        { bsonType: "string" },
      position:      { bsonType: "int" },
      duration_ms:   { bsonType: "int" },
      quantity:      { bsonType: "int" },
      ts:            { bsonType: "date" }
    }
  }}
});
