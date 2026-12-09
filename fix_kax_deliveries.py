import sqlite3

conn = sqlite3.connect("kax.db")
c = conn.cursor()

try:
    c.execute("PRAGMA table_info(deliveries)")
    columns = [row[1] for row in c.fetchall()]

    if "pickup_address" not in columns:
        c.execute("ALTER TABLE deliveries ADD COLUMN pickup_address TEXT")
        print("✅ Added pickup_address")
    else:
        print("ℹ️ pickup_address already exists")

    if "dropoff_address" not in columns:
        c.execute("ALTER TABLE deliveries ADD COLUMN dropoff_address TEXT")
        print("✅ Added dropoff_address")
    else:
        print("ℹ️ dropoff_address already exists")

    if "hold_status" not in columns:
        c.execute("ALTER TABLE deliveries ADD COLUMN hold_status INTEGER DEFAULT 0")
        print("✅ Added hold_status")
    else:
        print("ℹ️ hold_status already exists")

    if "hold_reason" not in columns:
        c.execute("ALTER TABLE deliveries ADD COLUMN hold_reason TEXT")
        print("✅ Added hold_reason")
    else:
        print("ℹ️ hold_reason already exists")

    if "is_banned" not in [row[1] for row in c.execute("PRAGMA table_info(users)").fetchall()]:
        c.execute("ALTER TABLE users ADD COLUMN is_banned INTEGER DEFAULT 0")
        print("✅ Added users.is_banned")
    else:
        print("ℹ️ users.is_banned already exists")

    conn.commit()
    print("🎉 deliveries + users tables fixed for local SQLite")

except Exception as e:
    print(f"❌ Error: {e}")
finally:
    conn.close()