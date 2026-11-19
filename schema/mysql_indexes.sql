-- Extra indexes for the Part 2 tasks.
-- Run the queries once WITHOUT this file, record runtime + EXPLAIN,
-- then run this file and measure again (before/after for Part 3).
-- Note: InnoDB already creates an index for every foreign key.
USE ecommerce;

-- Task 3: low-stock variants (stock_quantity < 5)
CREATE INDEX idx_variant_stock ON item_variant (stock_quantity);

-- Task 4: fashion items in blue or size L
CREATE INDEX idx_variant_color ON item_variant (color);
CREATE INDEX idx_variant_size  ON item_variant (size);

-- Task 7 and Task 11: active carts / carts created in the past 30 days
CREATE INDEX idx_cart_status_created ON cart (status, created_time);

-- Task 8, 10, 13: orders of one customer ordered by date, last purchase per customer
CREATE INDEX idx_orders_customer_placed ON orders (customer_id, placed_at);

-- Task 12: order lines of the same order (covering index)
CREATE INDEX idx_order_item_order_variant ON order_item (order_id, variant_id);
