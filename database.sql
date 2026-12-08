-- E-commerce Recommendation Agent - PostgreSQL 15+
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pg_trgm";

-- 用户表
CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    username VARCHAR(50) NOT NULL UNIQUE,
    email VARCHAR(255) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    avatar_url VARCHAR(500),
    preferences JSONB DEFAULT '{}',
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_users_email ON users(email);

-- 商品分类表
CREATE TABLE categories (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(100) NOT NULL,
    parent_id UUID REFERENCES categories(id),
    icon VARCHAR(50),
    sort_order INTEGER DEFAULT 0,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

-- 商品表
CREATE TABLE products (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(300) NOT NULL,
    description TEXT,
    price NUMERIC(10,2) NOT NULL,
    original_price NUMERIC(10,2),
    category_id UUID REFERENCES categories(id),
    brand VARCHAR(100),
    image_url VARCHAR(500),
    attributes JSONB DEFAULT '{}',
    stock INTEGER DEFAULT 0,
    sales_count INTEGER DEFAULT 0,
    rating FLOAT DEFAULT 0,
    review_count INTEGER DEFAULT 0,
    status VARCHAR(20) DEFAULT 'active',
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_products_category ON products(category_id);
CREATE INDEX idx_products_brand ON products(brand);
CREATE INDEX idx_products_price ON products(price);
CREATE INDEX idx_products_name_trgm ON products USING gin(name gin_trgm_ops);

-- 用户画像表
CREATE TABLE user_profiles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    interests JSONB DEFAULT '{}',
    behavior JSONB DEFAULT '{}',
    price_range JSONB DEFAULT '{}',
    preferred_brands JSONB DEFAULT '[]',
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP NOT NULL DEFAULT NOW()
);

-- 商品浏览记录
CREATE TABLE product_views (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    product_id UUID NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    duration_seconds INTEGER DEFAULT 0,
    action VARCHAR(20) DEFAULT 'view',
    viewed_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_views_user ON product_views(user_id);
CREATE INDEX idx_views_product ON product_views(product_id);

-- 订单表
CREATE TABLE orders (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    total_price NUMERIC(10,2) NOT NULL,
    status VARCHAR(20) DEFAULT 'pending',
    items JSONB DEFAULT '[]',
    address JSONB,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

-- 对话消息表
CREATE TABLE chat_messages (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role VARCHAR(20) NOT NULL,
    content TEXT NOT NULL,
    metadata JSONB DEFAULT '{}',
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_chat_user ON chat_messages(user_id, created_at);

-- 知识库文档表
CREATE TABLE knowledge_documents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    title VARCHAR(200) NOT NULL,
    content TEXT NOT NULL,
    category VARCHAR(50) NOT NULL,
    product_id UUID,
    source VARCHAR(500),
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

-- 推荐记录表
CREATE TABLE recommendations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    query TEXT NOT NULL,
    product_ids JSONB DEFAULT '[]',
    explanation TEXT,
    clicked JSONB DEFAULT '[]',
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

-- 自动更新时间触发器
CREATE OR REPLACE FUNCTION update_updated_at_column() RETURNS TRIGGER AS $$
BEGIN NEW.updated_at = NOW(); RETURN NEW; END;
$$ LANGUAGE plpgsql;
CREATE TRIGGER update_users_updated_at BEFORE UPDATE ON users FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
CREATE TRIGGER update_products_updated_at BEFORE UPDATE ON products FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- 示例分类数据
INSERT INTO categories (name, icon, sort_order) VALUES
('Electronics', '💻', 1), ('Audio', '🎧', 2), ('Phones', '📱', 3),
('Computers', '🖥️', 4), ('Fashion', '👕', 5), ('Home', '🏠', 6);

-- 示例知识库数据
INSERT INTO knowledge_documents (title, content, category) VALUES
('Wireless Earbuds Buying Guide', 'Key factors: battery life, noise cancellation, comfort, sound quality, IPX rating for sports.', 'guide'),
('Smartphone Comparison 2026', 'Flagship phones: Camera quality, processor speed, battery, display refresh rate, 5G support.', 'comparison'),
('Mechanical Keyboard Guide', 'Switch types: Linear (Cherry MX Red), Tactile (Brown), Clicky (Blue). Keycap material matters.', 'guide'),
('Laptop Buying Guide 2026', 'Consider: CPU generation, RAM (16GB min), SSD speed, display quality, weight, battery life.', 'guide'),
('Audio Equipment Review', 'Headphones vs earbuds vs speakers: Use case determines best choice. ANC worth it for commuters.', 'review'),
('Phone Buying Guide 2026', 'Budget 2000-3000 yuan: prioritize chipset and display. 4000-6000: camera and build quality.', 'guide'),
('Tablet Buying Guide', 'For note-taking and reading, 11-inch is the sweet spot. Check stylus support and refresh rate.', 'guide');

-- 示例商品数据
WITH p(name, description, price, original_price, category_name, brand, stock, sales_count, rating, review_count) AS (
    VALUES
    ('iPhone 15 Pro', 'A17 Pro chip, titanium frame, 48MP camera, USB-C.', 7999.00, 8999.00, 'Phones', 'Apple', 120, 3200, 4.8, 320),
    ('Xiaomi 14', 'Snapdragon 8 Gen 3, Leica optics, 120Hz display.', 3999.00, 4299.00, 'Phones', 'Xiaomi', 300, 5100, 4.7, 510),
    ('Samsung Galaxy S24', 'Galaxy AI, 50MP camera, 120Hz AMOLED, 7-year updates.', 5499.00, 5999.00, 'Phones', 'Samsung', 80, 2100, 4.6, 210),
    ('Huawei Mate 60 Pro', 'Kirin 9000s, satellite calling, XMAGE camera.', 6499.00, 6999.00, 'Phones', 'Huawei', 60, 2600, 4.7, 260),
    ('Redmi K70', '2K display, Snapdragon 8 Gen 2, 120W fast charge.', 2499.00, 2799.00, 'Phones', 'Xiaomi', 500, 7800, 4.5, 780),
    ('Sony WH-1000XM5', 'Industry-leading noise cancellation, 30h battery, LDAC.', 2399.00, 2999.00, 'Audio', 'Sony', 150, 4300, 4.8, 430),
    ('Bose QuietComfort 45', 'Balanced ANC, comfortable fit, 24h battery.', 1799.00, 2299.00, 'Audio', 'Bose', 90, 2900, 4.6, 290),
    ('Apple AirPods Pro 2', 'Adaptive ANC, transparency mode, USB-C, H2 chip.', 1899.00, 1999.00, 'Audio', 'Apple', 200, 6200, 4.7, 620),
    ('Edifier W820NB Plus', 'Hybrid ANC on a budget, 49h battery, hi-res audio.', 399.00, 499.00, 'Audio', 'Edifier', 600, 8800, 4.4, 880),
    ('MacBook Air M3', 'M3 chip, 13.6-inch Liquid Retina, 18h battery, fanless.', 8999.00, 9499.00, 'Computers', 'Apple', 70, 1800, 4.8, 180),
    ('ThinkPad X1 Carbon Gen 12', 'Intel Core Ultra 7, 14-inch 2.8K OLED, 1.09kg.', 10999.00, 11999.00, 'Computers', 'Lenovo', 40, 900, 4.6, 90),
    ('ASUS ROG Zephyrus G14', 'Ryzen 9, RTX 4060, 14-inch 165Hz, 1.5kg.', 9999.00, 10999.00, 'Computers', 'ASUS', 55, 1200, 4.5, 120),
    ('iPad Air 11', 'M2 chip, 11-inch Liquid Retina, Apple Pencil Pro support.', 4799.00, 4999.00, 'Electronics', 'Apple', 110, 2400, 4.7, 240),
    ('Xiaomi Pad 6', '144Hz 2.8K display, Snapdragon 870, slim metal body.', 2199.00, 2499.00, 'Electronics', 'Xiaomi', 260, 3600, 4.5, 360),
    ('Uniqlo Ultra Light Down Jacket', 'Lightweight packable down jacket for winter.', 599.00, 799.00, 'Fashion', 'Uniqlo', 800, 12000, 4.4, 1200),
    ('MUJI Aroma Diffuser', 'Ultrasonic aroma diffuser with warm light.', 299.00, 399.00, 'Home', 'MUJI', 400, 5400, 4.3, 540)
)
INSERT INTO products (name, description, price, original_price, category_id, brand, stock, sales_count, rating, review_count)
SELECT p.name, p.description, p.price, p.original_price, c.id, p.brand, p.stock, p.sales_count, p.rating, p.review_count
FROM p JOIN categories c ON c.name = p.category_name;
