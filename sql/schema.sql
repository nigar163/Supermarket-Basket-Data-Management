-- Relational schema for the Supermarket Basket system (SQLite)
-- Turn on foreign-key checks for every connection that reads this file.
PRAGMA foreign_keys = ON;

-- Store one record for each customer/member.
CREATE TABLE IF NOT EXISTS members (
    -- This number is the unique member identifier.
    member_id INTEGER PRIMARY KEY
);

-- Store one record for each known item name.
CREATE TABLE IF NOT EXISTS items (
    -- item_id is generated automatically.
    item_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    -- item_name is required and cannot be repeated.
    item_name TEXT NOT NULL UNIQUE
);

-- Store one basket purchase for a member on a date.
CREATE TABLE IF NOT EXISTS transactions (
    -- transaction_id is the basket's unique number.
    transaction_id INTEGER PRIMARY KEY AUTOINCREMENT,
    -- member_id points to a row in the members table.
    member_id      INTEGER NOT NULL,
    -- purchase_date is stored as yyyy-mm-dd text.
    purchase_date  TEXT NOT NULL,
    -- One member cannot have two baskets on the same date.
    UNIQUE (member_id, purchase_date),
    -- member_id must match an existing member.
    FOREIGN KEY (member_id) REFERENCES members(member_id)
);

-- Store items and quantities inside each basket.
CREATE TABLE IF NOT EXISTS basket_items (
    -- transaction_id identifies the parent basket.
    transaction_id INTEGER NOT NULL,
    -- item_id identifies the item in this basket.
    item_id        INTEGER NOT NULL,
    -- quantity must be positive and defaults to one.
    quantity       INTEGER NOT NULL DEFAULT 1 CHECK (quantity > 0),
    -- Each item can appear only once in a given basket.
    PRIMARY KEY (transaction_id, item_id),
    -- transaction_id must match an existing basket.
    FOREIGN KEY (transaction_id) REFERENCES transactions(transaction_id),
    -- item_id must match an existing item.
    FOREIGN KEY (item_id) REFERENCES items(item_id)
);

-- These indexes make common searches faster.
CREATE INDEX IF NOT EXISTS idx_tx_member ON transactions(member_id);
CREATE INDEX IF NOT EXISTS idx_tx_date   ON transactions(purchase_date);
CREATE INDEX IF NOT EXISTS idx_bi_item   ON basket_items(item_id);
