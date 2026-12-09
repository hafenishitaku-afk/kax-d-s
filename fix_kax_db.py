import sqlite3

# Connect to your local SQLite database
conn = sqlite3.connect("kax.db")
c = conn.cursor()

try:
    # Check if the column already exists
    c.execute("PRAGMA table_info(deliveries)")
    columns = [row[1] for row in c.fetchall()]
    
    if "commission_paid" not in columns:
        # Add the column with a default value of 0
        c.execute("ALTER TABLE deliveries ADD COLUMN commission_paid INTEGER DEFAULT 0")
        print("✅ Added commission_paid column to deliveries table.")
    else:
        print("ℹ️ commission_paid column already exists.")
        
    conn.commit()
    print("🎉 Local database fixed successfully!")
    
except Exception as e:
    print(f"❌ Error: {e}")
finally:
    conn.close()