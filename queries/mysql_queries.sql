USE ecommerce;

-- Q3
SELECT item.name, item_variant.color, item_variant.size, item_variant.stock_quantity
FROM item_variant JOIN item ON item_variant.item_id = item.item_id
                 WHERE item_variant.stock_quantity < 5;

-- Q7
SELECT cart.cart_id, cart.last_device_type, SUM(cart_item.price * cart_item.quantity) AS total, COUNT(cart_item.variant_id) AS num_items
FROM cart JOIN cart_item ON cart.cart_id = cart_item.cart_id
WHERE cart.status = 'active'
GROUP BY cart_item.cart_id;

-- Q8
SELECT orders.order_id,
       method.type AS payment_method,
       shipping.name AS shipping_option,
       orders.status,
       item.name,
       item.brand,
       item.description,
       item_variant.size,
       item_variant.color
FROM orders JOIN order_item ON orders.order_id = order_item.order_id
JOIN payment ON orders.order_id = payment.order_id
JOIN method ON payment.method_id = method.method_id
JOIN shipping ON orders.shipping_id = shipping.shipping_id
JOIN customer ON orders.customer_id = customer.customer_id
JOIN item_variant ON item_variant.variant_id = order_item.variant_id
JOIN item ON item_variant.item_id = item.item_id
WHERE orders.customer_id = (SELECT customer_id FROM customer WHERE email = 'sarah.johnson@example.com');

-- Q9
SELECT item.name,
       returns.status,
       return_item.amount,
       return_item.fee,
       return_item.quantity,
       returns.resolution
FROM returns JOIN return_item ON returns.return_id = return_item.return_id
JOIN order_item ON return_item.order_item_id = order_item.order_item_id
JOIN orders ON order_item.order_id = orders.order_id
JOIN item_variant ON order_item.variant_id = item_variant.variant_id
JOIN item ON item_variant.item_id = item.item_id
WHERE orders.customer_id = (SELECT customer_id FROM customer WHERE email = 'sarah.johnson@example.com');

-- Q10
SELECT AVG(DATEDIFF(placed_at, prev_placed_at)) AS avg_days_between_purchases
FROM (
         SELECT order_id,
                placed_at,
                LAG(placed_at) OVER (ORDER BY placed_at) AS prev_placed_at
         FROM orders
         WHERE customer_id = (SELECT customer_id FROM customer WHERE email = 'sarah.johnson@example.com')
           AND status != 'cancelled'
     ) AS dates_table;