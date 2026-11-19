-- E-commerce database: MySQL 8.0 schema (relational part)
-- Table and column names follow our final ERD.
-- Only primary keys, foreign keys and unique keys are created here.
-- Extra indexes for the Part 2 tasks are in mysql_indexes.sql, so we can
-- measure every query before and after adding them (Part 3).

DROP DATABASE IF EXISTS ecommerce;
CREATE DATABASE ecommerce CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
USE ecommerce;

CREATE TABLE category (
    category_id        INT          NOT NULL AUTO_INCREMENT,
    name               VARCHAR(100) NOT NULL,
    parent_category_id INT          NULL,
    PRIMARY KEY (category_id),
    UNIQUE KEY uk_category_name (name),
    CONSTRAINT fk_category_parent FOREIGN KEY (parent_category_id) REFERENCES category (category_id)
);

CREATE TABLE customer (
    customer_id   INT          NOT NULL AUTO_INCREMENT,
    email         VARCHAR(255) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    first_name    VARCHAR(100) NOT NULL,
    last_name     VARCHAR(100) NOT NULL,
    creation_time DATETIME     NOT NULL,
    PRIMARY KEY (customer_id),
    UNIQUE KEY uk_customer_email (email)
);

CREATE TABLE address (
    address_id  INT          NOT NULL AUTO_INCREMENT,
    customer_id INT          NOT NULL,
    line1       VARCHAR(255) NOT NULL,
    city        VARCHAR(100) NOT NULL,
    state       VARCHAR(100) NOT NULL,
    postal_code VARCHAR(20)  NOT NULL,
    country     CHAR(2)      NOT NULL DEFAULT 'US',
    is_default  BOOLEAN      NOT NULL DEFAULT FALSE,
    PRIMARY KEY (address_id),
    CONSTRAINT fk_address_customer FOREIGN KEY (customer_id) REFERENCES customer (customer_id)
);

-- Saved payment methods. We only store the token from the payment provider,
-- the last 4 digits and the brand. Never the full card number or the CVV (PCI DSS).
CREATE TABLE method (
    method_id      INT          NOT NULL AUTO_INCREMENT,
    customer_id    INT          NOT NULL,
    type           ENUM('credit_card','bank_account') NOT NULL,
    provider       VARCHAR(50)  NOT NULL,
    provider_token VARCHAR(255) NOT NULL,
    last4          CHAR(4)      NOT NULL,
    brand          VARCHAR(20)  NULL,
    is_default     BOOLEAN      NOT NULL DEFAULT FALSE,
    exp_month      TINYINT      NULL,
    exp_year       SMALLINT     NULL,
    PRIMARY KEY (method_id),
    UNIQUE KEY uk_method_token (provider_token),
    CONSTRAINT fk_method_customer FOREIGN KEY (customer_id) REFERENCES customer (customer_id)
);

-- Shipping options (standard, expedited, overnight...)
CREATE TABLE shipping (
    shipping_id INT          NOT NULL AUTO_INCREMENT,
    name        VARCHAR(50)  NOT NULL,
    base_fee    DECIMAL(8,2) NOT NULL,
    min_days    INT          NOT NULL,
    max_days    INT          NOT NULL,
    PRIMARY KEY (shipping_id)
);

CREATE TABLE item (
    item_id      INT           NOT NULL AUTO_INCREMENT,
    category_id  INT           NOT NULL,
    name         VARCHAR(255)  NOT NULL,
    description  TEXT          NULL,
    base_price   DECIMAL(10,2) NOT NULL,
    brand        VARCHAR(100)  NULL,
    created_time DATETIME      NOT NULL,
    PRIMARY KEY (item_id),
    CONSTRAINT fk_item_category FOREIGN KEY (category_id) REFERENCES category (category_id)
);

-- One row per size/color combination, with its own stock.
CREATE TABLE item_variant (
    variant_id     INT           NOT NULL AUTO_INCREMENT,
    item_id        INT           NOT NULL,
    sku            VARCHAR(50)   NOT NULL,
    size           VARCHAR(20)   NULL,
    color          VARCHAR(50)   NULL,
    price_override DECIMAL(10,2) NULL,
    stock_quantity INT           NOT NULL DEFAULT 0,
    updated_time   DATETIME      NOT NULL,
    PRIMARY KEY (variant_id),
    UNIQUE KEY uk_variant_sku (sku),
    CONSTRAINT fk_variant_item FOREIGN KEY (item_id) REFERENCES item (item_id),
    CONSTRAINT chk_variant_stock CHECK (stock_quantity >= 0)
);

CREATE TABLE session (
    session_id       VARCHAR(64) NOT NULL,
    customer_id      INT         NOT NULL,
    device_type      ENUM('tablet','laptop','mobile','desktop') NOT NULL,
    created_time     DATETIME    NOT NULL,
    last_time_active DATETIME    NOT NULL,
    PRIMARY KEY (session_id),
    CONSTRAINT fk_session_customer FOREIGN KEY (customer_id) REFERENCES customer (customer_id)
);

-- The cart belongs to the customer, not to the session, so it follows
-- the customer across devices. last_device_type is needed for Task 7.
CREATE TABLE cart (
    cart_id          INT      NOT NULL AUTO_INCREMENT,
    customer_id      INT      NOT NULL,
    status           ENUM('active','converted','abandoned') NOT NULL DEFAULT 'active',
    last_device_type ENUM('tablet','laptop','mobile','desktop') NOT NULL,
    created_time     DATETIME NOT NULL,
    updated_time     DATETIME NOT NULL,
    -- helper column: equals customer_id only while the cart is active,
    -- so the unique key allows at most one active cart per customer
    active_customer_id INT AS (IF(status = 'active', customer_id, NULL)) STORED,
    PRIMARY KEY (cart_id),
    UNIQUE KEY uk_cart_one_active (active_customer_id),
    CONSTRAINT fk_cart_customer FOREIGN KEY (customer_id) REFERENCES customer (customer_id)
);

CREATE TABLE cart_item (
    cart_id    INT           NOT NULL,
    variant_id INT           NOT NULL,
    quantity   INT           NOT NULL,
    time_added DATETIME      NOT NULL,
    price      DECIMAL(10,2) NOT NULL,
    PRIMARY KEY (cart_id, variant_id),
    CONSTRAINT fk_cart_item_cart    FOREIGN KEY (cart_id)    REFERENCES cart (cart_id),
    CONSTRAINT fk_cart_item_variant FOREIGN KEY (variant_id) REFERENCES item_variant (variant_id),
    CONSTRAINT chk_cart_item_qty CHECK (quantity > 0)
);

-- "orders" and not "order", because ORDER is a reserved word in SQL.
CREATE TABLE orders (
    order_id    INT           NOT NULL AUTO_INCREMENT,
    customer_id INT           NOT NULL,
    address_id  INT           NOT NULL,
    shipping_id INT           NOT NULL,
    status      ENUM('pending','paid','shipped','delivered','cancelled') NOT NULL,
    subtotal    DECIMAL(10,2) NOT NULL,
    tax         DECIMAL(10,2) NOT NULL,
    fee         DECIMAL(10,2) NOT NULL,   -- shipping fee
    total       DECIMAL(10,2) NOT NULL,
    placed_at   DATETIME      NOT NULL,
    cart_id     INT           NULL,
    PRIMARY KEY (order_id),
    UNIQUE KEY uk_orders_cart (cart_id),
    CONSTRAINT fk_orders_customer FOREIGN KEY (customer_id) REFERENCES customer (customer_id),
    CONSTRAINT fk_orders_address  FOREIGN KEY (address_id)  REFERENCES address (address_id),
    CONSTRAINT fk_orders_shipping FOREIGN KEY (shipping_id) REFERENCES shipping (shipping_id),
    CONSTRAINT fk_orders_cart     FOREIGN KEY (cart_id)     REFERENCES cart (cart_id)
);

-- price = price paid on the day of the order (denormalized on purpose).
CREATE TABLE order_item (
    order_item_id INT           NOT NULL AUTO_INCREMENT,
    order_id      INT           NOT NULL,
    variant_id    INT           NOT NULL,
    quantity      INT           NOT NULL,
    price         DECIMAL(10,2) NOT NULL,
    PRIMARY KEY (order_item_id),
    CONSTRAINT fk_order_item_order   FOREIGN KEY (order_id)   REFERENCES orders (order_id),
    CONSTRAINT fk_order_item_variant FOREIGN KEY (variant_id) REFERENCES item_variant (variant_id),
    CONSTRAINT chk_order_item_qty CHECK (quantity > 0)
);

CREATE TABLE payment (
    payment_id      INT           NOT NULL AUTO_INCREMENT,
    order_id        INT           NOT NULL,
    method_id       INT           NOT NULL,
    amount          DECIMAL(10,2) NOT NULL,
    status          ENUM('authorized','captured','failed','refunded') NOT NULL,
    provider_txn_id VARCHAR(100)  NOT NULL,
    paid_at         DATETIME      NOT NULL,
    PRIMARY KEY (payment_id),
    CONSTRAINT fk_payment_order  FOREIGN KEY (order_id)  REFERENCES orders (order_id),
    CONSTRAINT fk_payment_method FOREIGN KEY (method_id) REFERENCES method (method_id)
);

CREATE TABLE shipment (
    shipment_id       INT          NOT NULL AUTO_INCREMENT,
    order_id          INT          NOT NULL,
    carrier           VARCHAR(50)  NOT NULL,
    track_num         VARCHAR(100) NOT NULL,
    shipped_at        DATETIME     NOT NULL,
    expected_delivery DATE         NOT NULL,
    delivered_at      DATETIME     NULL,
    PRIMARY KEY (shipment_id),
    CONSTRAINT fk_shipment_order FOREIGN KEY (order_id) REFERENCES orders (order_id)
);

-- "returns" and not "return", because RETURN is a reserved word in SQL.
-- refund and fee are the totals of the return_item rows.
CREATE TABLE returns (
    return_id    INT           NOT NULL AUTO_INCREMENT,
    order_id     INT           NOT NULL,
    shipping_id  INT           NULL,      -- return shipping option
    reason       VARCHAR(255)  NOT NULL,
    resolution   ENUM('refund','exchange') NOT NULL,
    status       ENUM('initiated','label_sent','in_transit','received','refunded','exchanged') NOT NULL,
    refund       DECIMAL(10,2) NOT NULL DEFAULT 0,
    fee          DECIMAL(10,2) NOT NULL DEFAULT 0,   -- restocking fee
    created_time DATETIME      NOT NULL,
    updated_time DATETIME      NOT NULL,
    PRIMARY KEY (return_id),
    CONSTRAINT fk_returns_order    FOREIGN KEY (order_id)    REFERENCES orders (order_id),
    CONSTRAINT fk_returns_shipping FOREIGN KEY (shipping_id) REFERENCES shipping (shipping_id)
);

CREATE TABLE return_item (
    return_item_id      INT           NOT NULL AUTO_INCREMENT,
    return_id           INT           NOT NULL,
    order_item_id       INT           NOT NULL,
    exchange_variant_id INT           NULL,   -- new size/color for an exchange
    quantity            INT           NOT NULL,
    amount              DECIMAL(10,2) NOT NULL DEFAULT 0,   -- refund amount
    fee                 DECIMAL(10,2) NOT NULL DEFAULT 0,   -- restocking fee
    PRIMARY KEY (return_item_id),
    CONSTRAINT fk_return_item_return     FOREIGN KEY (return_id)           REFERENCES returns (return_id),
    CONSTRAINT fk_return_item_order_item FOREIGN KEY (order_item_id)       REFERENCES order_item (order_item_id),
    CONSTRAINT fk_return_item_exchange   FOREIGN KEY (exchange_variant_id) REFERENCES item_variant (variant_id)
);
