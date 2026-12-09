import sqlite3
conn = sqlite3.connect("kax.db")
c = conn.cursor()
c.execute("PRAGMA table_info(deliveries)")
cols = [row[1] for row in c.fetchall()]
if "delivery_order" not in cols:
    c.execute("ALTER TABLE deliveries ADD COLUMN delivery_order INTEGER DEFAULT 0")
    print("✅ Added delivery_order to deliveries.")
conn.commit()
conn.close()