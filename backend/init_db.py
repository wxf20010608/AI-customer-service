"""
数据库初始化脚本
运行此脚本创建SQLite数据库并初始化数据
"""
import sqlite3
import os
import sys

def init_database():
    """初始化SQLite数据库"""
    
    # 创建data目录
    data_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'data')
    os.makedirs(data_dir, exist_ok=True)
    
    db_path = os.path.join(data_dir, 'ai_customer.db')
    sql_file = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'database', 'init_sqlite.sql')
    
    print(f"📊 初始化数据库: {db_path}")
    
    # 检查SQL文件是否存在
    if not os.path.exists(sql_file):
        print(f"❌ SQL文件不存在: {sql_file}")
        sys.exit(1)
    
    try:
        # 连接数据库（如果不存在会自动创建）
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        # 读取并执行SQL脚本
        with open(sql_file, 'r', encoding='utf-8') as f:
            sql_script = f.read()
        
        cursor.executescript(sql_script)
        conn.commit()
        
        # 验证表是否创建成功
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = cursor.fetchall()
        
        print(f"✅ 数据库初始化成功！")
        print(f"📋 创建的表: {', '.join([t[0] for t in tables if not t[0].startswith('sqlite_')])}")
        
        # 查询初始用户数量
        cursor.execute("SELECT COUNT(*) FROM users")
        user_count = cursor.fetchone()[0]
        print(f"👤 初始用户数量: {user_count}")
        
        cursor.execute("SELECT COUNT(*) FROM products")
        product_count = cursor.fetchone()[0]
        print(f"📦 初始产品数量: {product_count}")
        
        cursor.execute("SELECT COUNT(*) FROM faqs")
        faq_count = cursor.fetchone()[0]
        print(f"❓ 常见问题数量: {faq_count}")
        
        conn.close()
        
        print("\n🎉 数据库初始化完成！")
        print(f"📁 数据库文件: {db_path}")
        print("\n默认账户：")
        print("  管理员: admin / admin123")
        print("  客服:   agent / agent123")
        
    except Exception as e:
        print(f"❌ 数据库初始化失败: {e}")
        sys.exit(1)


if __name__ == "__main__":
    init_database()
