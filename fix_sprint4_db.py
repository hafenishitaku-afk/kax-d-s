import sqlite3
conn = sqlite3.connect("kax.db")
c = conn.cursor()

# 1. Add delivery_type to deliveries
c.execute("PRAGMA table_info(deliveries)")
cols = [row[1] for row in c.fetchall()]
if "delivery_type" not in cols:
    c.execute("ALTER TABLE deliveries ADD COLUMN delivery_type TEXT DEFAULT 'Within Town'")
    print("✅ Added delivery_type to deliveries.")

# 2. Add price_multiplier to pricing (optional, if you want to auto-calculate)
c.execute("PRAGMA table_info(pricing)")
cols = [row[1] for row in c.fetchall()]
if "price_multiplier" not in cols:
    c.execute("ALTER TABLE pricing ADD COLUMN price_multiplier REAL DEFAULT 1.0")
    print("✅ Added price_multiplier to pricing.")

conn.commit()
conn.close()