-- =============================================
-- Canteen Management System - Database Schema
-- =============================================

-- Roles table
CREATE TABLE IF NOT EXISTS roles (
    id SERIAL PRIMARY KEY,
    role_name VARCHAR(50) UNIQUE NOT NULL
);

-- Users table
CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    username VARCHAR(100) UNIQUE NOT NULL,
    password VARCHAR(255) NOT NULL,
    role_id INTEGER REFERENCES roles(id),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Menu items table
CREATE TABLE IF NOT EXISTS menu_items (
    id SERIAL PRIMARY KEY,
    item_name VARCHAR(200) NOT NULL,
    price DECIMAL(10, 2) NOT NULL,
    description TEXT,
    available BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Orders table
CREATE TABLE IF NOT EXISTS orders (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id),
    token_number INTEGER NOT NULL,
    order_time TIMESTAMP NOT NULL,
    total_amount DECIMAL(10, 2) NOT NULL,
    status VARCHAR(50) DEFAULT 'pending',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Order items table
CREATE TABLE IF NOT EXISTS order_items (
    id SERIAL PRIMARY KEY,
    order_id INTEGER REFERENCES orders(id) ON DELETE CASCADE,
    menu_item_id INTEGER REFERENCES menu_items(id),
    quantity INTEGER NOT NULL,
    price DECIMAL(10, 2) NOT NULL
);

-- Feedback table
CREATE TABLE IF NOT EXISTS feedback (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id),
    rating INTEGER CHECK (rating >= 1 AND rating <= 5),
    comments TEXT,
    feedback_time TIMESTAMP NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- =============================================
-- Default Data
-- =============================================

-- Insert roles (student and user both work the same way)
INSERT INTO roles (role_name) VALUES
    ('user'), ('student'), ('admin')
ON CONFLICT (role_name) DO NOTHING;

-- Sample users (use /register to add new student accounts)
-- Admin login: username=admin, password=admin123
INSERT INTO users (username, password, role_id) VALUES
    ('admin', 'admin123', (SELECT id FROM roles WHERE role_name = 'admin'))
ON CONFLICT (username) DO NOTHING;

-- Sample student account (CB.PS.I5DAS22136 / Pass2024)
INSERT INTO users (username, password, role_id) VALUES
    ('CB.PS.I5DAS22136', 'Pass2024', (SELECT id FROM roles WHERE role_name = 'student'))
ON CONFLICT (username) DO NOTHING;

-- Sample menu items
INSERT INTO menu_items (item_name, price, description, available) VALUES
    ('Chicken Biryani', 120.00, 'Aromatic basmati rice with tender chicken', TRUE),
    ('Masala Dosa', 60.00, 'Crispy dosa with spicy potato filling and chutney', TRUE),
    ('Paneer Butter Masala', 140.00, 'Rich and creamy paneer in tomato gravy', TRUE),
    ('Veg Fried Rice', 80.00, 'Stir-fried rice with mixed vegetables', TRUE),
    ('Samosa (2 pcs)', 30.00, 'Crispy pastry with spiced potato filling', TRUE),
    ('Filter Coffee', 20.00, 'Hot South Indian filter coffee', TRUE),
    ('Masala Tea', 15.00, 'Refreshing masala chai', TRUE),
    ('Cold Drink', 25.00, 'Chilled soft drink (Pepsi/Sprite)', TRUE),
    ('Idli (3 pcs)', 40.00, 'Soft steamed rice cakes with sambar & chutney', TRUE),
    ('Medu Vada (2 pcs)', 35.00, 'Crispy lentil fritters with coconut chutney', TRUE),
    ('Chapati (2 pcs)', 45.00, 'Soft wheat rotis with dal', TRUE),
    ('Egg Rice', 90.00, 'Fried rice with egg and vegetables', TRUE)
ON CONFLICT DO NOTHING;

-- =============================================
-- Triggers for updated_at
-- =============================================

CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ language 'plpgsql';

DROP TRIGGER IF EXISTS update_menu_items_updated_at ON menu_items;
CREATE TRIGGER update_menu_items_updated_at
    BEFORE UPDATE ON menu_items
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

DROP TRIGGER IF EXISTS update_orders_updated_at ON orders;
CREATE TRIGGER update_orders_updated_at
    BEFORE UPDATE ON orders
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- Add staff role (safe if already exists)
INSERT INTO roles (role_name) VALUES ('staff'),('cashier'),('canteen_manager'),('college_admin')
ON CONFLICT (role_name) DO NOTHING;

-- Sample staff account
INSERT INTO users (username, password, role_id) VALUES
    ('Priya Sharma', 'Staff2024', (SELECT id FROM roles WHERE role_name = 'staff'))
ON CONFLICT (username) DO NOTHING;
