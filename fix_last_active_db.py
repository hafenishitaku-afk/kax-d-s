import sqlite3

conn = sqlite3.connect("kax.db")
c = conn.cursor()

try:
    c.execute("PRAGMA table_info(users)")
    columns = [row[1] for row in c.fetchall()]
    
    if "last_active" not in columns:
        c.execute("ALTER TABLE users ADD COLUMN last_active TEXT")
        print("✅ Added 'last_active' column to users table.")
    else:
        print("ℹ️ 'last_active' column already exists.")

    conn.commit()
    print("🎉 Database updated successfully!")

except Exception as e:
    print(f"❌ Error: {e}")
finally:
    conn.close()