# Redis 7.2 key structure

Redis never holds the only copy of business data. Every key can be rebuilt from MySQL or MongoDB
(`loaders/load_redis.py` does exactly that).

| Key | Type | Content | Source of truth | Expiry |
|---|---|---|---|---|
| `session:{session_id}` | Hash | `customer_id`, `device_type`, `created_time`, `last_time_active` | MySQL `session` | 30 min sliding in production (loader uses `SESSION_TTL`, default 1 day, so the demo data does not vanish) |
| `cart:{customer_id}` | Hash | field = `variant_id`, value = quantity | MySQL `cart` + `cart_item` (status = active) | none |
| `cart:{customer_id}:meta` | Hash | `cart_id`, `last_device_type`, `updated_time` | MySQL `cart` | none |
| `stock:{variant_id}` | String (int) | current stock | MySQL `item_variant.stock_quantity` | none |
| `recent:{customer_id}` | List | last 20 viewed `item_id`, newest first | MongoDB `events` (type = view) | none |

## Commands used by the application

```
# login on a new device
HSET session:ab12... customer_id 1 device_type laptop created_time "2026-11-19 10:00:00" last_time_active "2026-11-19 10:00:00"
EXPIRE session:ab12... 1800

# add to cart (also written to MySQL cart_item in the same request = write-through)
HINCRBY cart:1 8802 1
HSET cart:1:meta last_device_type laptop updated_time "2026-11-19 10:05:00"

# show the cart on any device
HGETALL cart:1

# product page: stock counter and size availability
MGET stock:8801 stock:8802 stock:8803

# after MySQL commits a stock change
SET stock:8802 2

# product view: recently viewed list (keep 20)
LREM recent:1 0 3307
LPUSH recent:1 3307
LTRIM recent:1 0 19
LRANGE recent:1 0 4
```
