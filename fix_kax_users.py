import sqlite3

conn = sqlite3.connect("kax.db")
c = conn.cursor()

try:
    # Check existing columns
    c.execute("PRAGMA table_info(users)")
    columns = [row[1] for row in c.fetchall()]
    
    # Add the missing columns
    if "profile_photo_path" not in columns:
        c.execute("ALTER TABLE users ADD COLUMN profile_photo_path TEXT")
        print("✅ Added profile_photo_path")
        
    if "id_photo_path" not in columns:
        c.execute("ALTER TABLE users ADD COLUMN id_photo_path TEXT")
        print("✅ Added id_photo_path")
        
    if "license_path" not in columns:
        c.execute("ALTER TABLE users ADD COLUMN license_path TEXT")
        print("✅ Added license_path")
        
    conn.commit()
    print("🎉 Local database fixed successfully!")
    
except Exception as e:
    print(f"❌ Error: {e}")
finally:
    conn.close()