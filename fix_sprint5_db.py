import sqlite3

conn = sqlite3.connect("kax.db")
c = conn.cursor()

# 1. Create Audit Log Table
c.execute("""
    CREATE TABLE IF NOT EXISTS audit_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        action TEXT NOT NULL,
        details TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    )
""")
print("✅ audit_log table ready.")

# 2. Create Visitors Table
c.execute("""
    CREATE TABLE IF NOT EXISTS visitors (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        ip_address TEXT,
        visit_date TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    )
""")
print("✅ visitors table ready.")

conn.commit()
conn.close()
print("🎉 Database updated successfully!")