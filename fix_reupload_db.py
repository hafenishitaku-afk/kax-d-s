import sqlite3

# Connect to your local database
conn = sqlite3.connect("kax.db")
c = conn.cursor()

try:
    c.execute("PRAGMA table_info(users)")
    columns = [row[1] for row in c.fetchall()]
    
    if "requires_reupload" not in columns:
        c.execute("ALTER TABLE users ADD COLUMN requires_reupload TEXT")
        print("✅ Added 'requires_reupload' column to users table.")
    else:
        print("ℹ️ 'requires_reupload' column already exists.")
        
    if "rejection_reason" not in columns:
        c.execute("ALTER TABLE users ADD COLUMN rejection_reason TEXT")
        print("✅ Added 'rejection_reason' column to users table.")
    else:
        print("ℹ️ 'rejection_reason' column already exists.")

    conn.commit()
    print("🎉 Database updated successfully!")

except Exception as e:
    print(f"❌ Error: {e}")
finally:
    conn.close()