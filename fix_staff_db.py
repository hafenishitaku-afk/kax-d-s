import sqlite3
conn = sqlite3.connect("kax.db")
c = conn.cursor()

c.execute("PRAGMA table_info(users)")
cols = [row[1] for row in c.fetchall()]

new_cols = {
    "id_number": "TEXT",
    "gender": "TEXT",
    "station_id": "INTEGER" # Links them to a specific KAX Station
}

for col, col_type in new_cols.items():
    if col not in cols:
        c.execute(f"ALTER TABLE users ADD COLUMN {col} {col_type}")
        print(f"✅ Added {col} to users.")

conn.commit()
conn.close()