import sqlite3

# Connect to your local database
conn = sqlite3.connect("kax.db")
c = conn.cursor()

try:
    # 1. Update the USERS table
    c.execute("PRAGMA table_info(users)")
    columns = [row[1] for row in c.fetchall()]
    
    if "town" not in columns:
        c.execute("ALTER TABLE users ADD COLUMN town TEXT")
        print("✅ Added 'town' column to users table.")
        
    if "security_word" not in columns:
        c.execute("ALTER TABLE users ADD COLUMN security_word TEXT")
        print("✅ Added 'security_word' column to users table.")

    # 2. Update the REPORTS table (just in case it needs it later)
    c.execute("PRAGMA table_info(reports)")
    report_columns = [row[1] for row in c.fetchall()]
    
    # (We will use this later if needed, but it's safe to leave here)
    
    conn.commit()
    print("🎉 Local database successfully updated!")

except Exception as e:
    print(f"❌ Error: {e}")
finally:
    conn.close()