-- AI客服系统SQLite数据库初始化脚本

-- 用户表
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username VARCHAR(50) NOT NULL UNIQUE,
    email VARCHAR(100) UNIQUE,
    phone VARCHAR(20) UNIQUE,
    hashed_password VARCHAR(255) NOT NULL,
    full_name VARCHAR(100),
    avatar VARCHAR(255),
    role VARCHAR(20) DEFAULT 'customer',  -- admin, customer, agent
    status VARCHAR(20) DEFAULT 'active',   -- active, inactive, banned
    is_active BOOLEAN DEFAULT 1,
    is_verified BOOLEAN DEFAULT 0,
    bio TEXT,
    preferences TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    is_deleted BOOLEAN DEFAULT 0,
    deleted_at TIMESTAMP NULL
);

CREATE INDEX IF NOT EXISTS idx_users_username ON users(username);
CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);
CREATE INDEX IF NOT EXISTS idx_users_role ON users(role);

-- 对话表
CREATE TABLE IF NOT EXISTS conversations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title VARCHAR(200),
    session_id VARCHAR(100) NOT NULL UNIQUE,
    user_id INTEGER,
    status VARCHAR(20) DEFAULT 'active',  -- active, closed, pending, resolved
    intent VARCHAR(100),
    category VARCHAR(50),
    priority INTEGER DEFAULT 1,
    message_count INTEGER DEFAULT 0,
    satisfaction_score REAL,
    meta_data TEXT,  -- JSON格式
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    is_deleted BOOLEAN DEFAULT 0,
    deleted_at TIMESTAMP NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_conversations_session_id ON conversations(session_id);
CREATE INDEX IF NOT EXISTS idx_conversations_user_id ON conversations(user_id);
CREATE INDEX IF NOT EXISTS idx_conversations_status ON conversations(status);

-- 消息表
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id INTEGER NOT NULL,
    content TEXT NOT NULL,
    message_type VARCHAR(20) DEFAULT 'text',  -- text, image, audio, file, system
    role VARCHAR(20) NOT NULL,  -- user, assistant, system
    file_url VARCHAR(500),
    file_name VARCHAR(255),
    file_size INTEGER,
    intent VARCHAR(100),
    confidence REAL,
    processing_time REAL,
    meta_data TEXT,  -- JSON格式
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    is_deleted BOOLEAN DEFAULT 0,
    deleted_at TIMESTAMP NULL,
    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_messages_conversation_id ON messages(conversation_id);
CREATE INDEX IF NOT EXISTS idx_messages_role ON messages(role);

-- 产品分类表
CREATE TABLE IF NOT EXISTS product_categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name VARCHAR(100) NOT NULL,
    description TEXT,
    parent_id INTEGER,
    sort_order INTEGER DEFAULT 0,
    is_active BOOLEAN DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    is_deleted BOOLEAN DEFAULT 0,
    deleted_at TIMESTAMP NULL,
    FOREIGN KEY (parent_id) REFERENCES product_categories(id) ON DELETE SET NULL
);

-- 产品表
CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name VARCHAR(200) NOT NULL,
    description TEXT,
    category_id INTEGER,
    sku VARCHAR(100) UNIQUE,
    price REAL,
    stock_quantity INTEGER DEFAULT 0,
    images TEXT,  -- JSON格式
    specifications TEXT,  -- JSON格式
    features TEXT,  -- JSON格式
    is_active BOOLEAN DEFAULT 1,
    is_featured BOOLEAN DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    is_deleted BOOLEAN DEFAULT 0,
    deleted_at TIMESTAMP NULL,
    FOREIGN KEY (category_id) REFERENCES product_categories(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_products_sku ON products(sku);
CREATE INDEX IF NOT EXISTS idx_products_category_id ON products(category_id);

-- 订单表
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_number VARCHAR(50) NOT NULL UNIQUE,
    user_id INTEGER NOT NULL,
    status VARCHAR(20) DEFAULT 'pending',  -- pending, confirmed, processing, shipped, delivered, cancelled, refunded
    total_amount REAL NOT NULL,
    shipping_address TEXT,  -- JSON格式
    payment_method VARCHAR(50),
    payment_status VARCHAR(20) DEFAULT 'pending',  -- pending, paid, failed, refunded
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    is_deleted BOOLEAN DEFAULT 0,
    deleted_at TIMESTAMP NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_orders_order_number ON orders(order_number);
CREATE INDEX IF NOT EXISTS idx_orders_user_id ON orders(user_id);

-- 订单项表
CREATE TABLE IF NOT EXISTS order_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER NOT NULL,
    product_id INTEGER NOT NULL,
    quantity INTEGER NOT NULL,
    unit_price REAL NOT NULL,
    total_price REAL NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    is_deleted BOOLEAN DEFAULT 0,
    deleted_at TIMESTAMP NULL,
    FOREIGN KEY (order_id) REFERENCES orders(id) ON DELETE CASCADE,
    FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE CASCADE
);

-- 知识库表
CREATE TABLE IF NOT EXISTS knowledge_base (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title VARCHAR(200) NOT NULL,
    content TEXT NOT NULL,
    category VARCHAR(100),
    tags TEXT,  -- JSON格式
    keywords VARCHAR(500),
    is_active BOOLEAN DEFAULT 1,
    view_count INTEGER DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    is_deleted BOOLEAN DEFAULT 0,
    deleted_at TIMESTAMP NULL
);

-- 常见问题表
CREATE TABLE IF NOT EXISTS faqs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    question VARCHAR(500) NOT NULL,
    answer TEXT NOT NULL,
    category VARCHAR(100),
    priority INTEGER DEFAULT 0,
    is_active BOOLEAN DEFAULT 1,
    view_count INTEGER DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    is_deleted BOOLEAN DEFAULT 0,
    deleted_at TIMESTAMP NULL
);

-- 插入初始数据

-- 插入管理员用户（密码：admin123）
INSERT OR IGNORE INTO users (username, email, hashed_password, full_name, role, is_active, is_verified) VALUES
('admin', 'admin@example.com', '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/LewdBPj3QJqvM/efe', '系统管理员', 'admin', 1, 1),
('agent', 'agent@example.com', '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/LewdBPj3QJqvM/efe', '客服代表', 'agent', 1, 1);

-- 插入产品分类
INSERT OR IGNORE INTO product_categories (id, name, description) VALUES
(1, '电子产品', '各类电子设备和配件'),
(2, '服装鞋帽', '时尚服装和鞋帽配饰'),
(3, '家居用品', '家庭生活用品'),
(4, '图书音像', '图书、音乐、影视产品'),
(5, '运动户外', '运动器材和户外用品');

-- 插入示例产品
INSERT OR IGNORE INTO products (id, name, description, category_id, sku, price, stock_quantity, is_active, is_featured) VALUES
(1, 'iPhone 15 Pro', '苹果最新旗舰手机，搭载A17 Pro芯片', 1, 'IP15P-001', 7999.00, 100, 1, 1),
(2, 'MacBook Air M2', '轻薄便携的笔记本电脑', 1, 'MBA-M2-001', 8999.00, 50, 1, 1),
(3, 'AirPods Pro 2', '主动降噪无线耳机', 1, 'APP2-001', 1899.00, 200, 1, 0),
(4, 'Nike Air Max', '经典运动鞋', 2, 'NAM-001', 899.00, 150, 1, 0),
(5, '智能扫地机器人', '全自动清扫，智能规划路径', 3, 'ROBOT-001', 1299.00, 80, 1, 1);

-- 插入常见问题
INSERT OR IGNORE INTO faqs (id, question, answer, category, priority) VALUES
(1, '如何查询订单状态？', '您可以通过订单号在"我的订单"页面查询，或者直接告诉我订单号，我来帮您查询。', '订单相关', 10),
(2, '支持哪些支付方式？', '我们支持微信支付、支付宝、银行卡支付等多种支付方式。', '支付相关', 9),
(3, '商品什么时候发货？', '一般情况下，订单确认后24小时内发货，节假日可能会有延迟。', '物流相关', 8),
(4, '可以退换货吗？', '商品支持7天无理由退换货，商品需保持原包装和标签完整。', '售后相关', 9),
(5, '如何联系人工客服？', '您可以在工作时间（9:00-18:00）通过在线客服或拨打客服热线400-123-4567联系我们。', '客服相关', 7);

-- 插入知识库内容
INSERT OR IGNORE INTO knowledge_base (id, title, content, category, keywords) VALUES
(1, '订单处理流程', '订单处理包括：订单确认 -> 备货 -> 发货 -> 配送 -> 签收。每个环节都会有短信或邮件通知。', '订单管理', '订单,流程,处理,发货,配送'),
(2, '退换货政策', '1. 7天无理由退换货
2. 商品需保持原包装
3. 特殊商品（如内衣、食品）不支持退换
4. 退款将在3-7个工作日内到账', '售后服务', '退货,换货,政策,退款'),
(3, '产品保修说明', '电子产品享受1年质保，非人为损坏免费维修。保修期内请保留购买凭证。', '产品服务', '保修,质保,维修,电子产品'),
(4, '会员权益介绍', '会员享受：专属折扣、优先发货、生日礼品、积分兑换等特权服务。', '会员服务', '会员,权益,折扣,积分,特权');
