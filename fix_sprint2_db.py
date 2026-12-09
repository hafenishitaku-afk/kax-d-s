import sqlite3
conn = sqlite3.connect("kax.db")
c = conn.cursor()

c.execute("PRAGMA table_info(deliveries)")
cols = [row[1] for row in c.fetchall()]

if "eta_minutes" not in cols:
    c.execute("ALTER TABLE deliveries ADD COLUMN eta_minutes INTEGER")
    print("✅ Added eta_minutes to deliveries.")

conn.commit()
conn.close()