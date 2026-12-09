import sqlite3

conn = sqlite3.connect("kax.db")
c = conn.cursor()

c.execute("""
    CREATE TABLE IF NOT EXISTS stations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        address TEXT NOT NULL,
        phone TEXT NOT NULL
    )
""")

conn.commit()
conn.close()
print("✅ Stations table created.")