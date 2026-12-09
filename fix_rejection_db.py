import sqlite3
conn = sqlite3.connect("kax.db")
c = conn.cursor()
c.execute("PRAGMA table_info(users)")
cols = [row[1] for row in c.fetchall()]
if "rejection_reason" not in cols:
    c.execute("ALTER TABLE users ADD COLUMN rejection_reason TEXT")
    print("✅ Added rejection_reason to users.")
conn.commit()
conn.close()