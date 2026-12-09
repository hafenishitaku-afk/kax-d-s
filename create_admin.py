from database import db, execute_query, init_db
from werkzeug.security import generate_password_hash

def create_admin():
    init_db() # Ensure tables exist
    conn = db()
    c = conn.cursor()
    
    username = "admin"
    password = "admin123" # You will change this later
    
    # Check if admin exists
    existing = execute_query(c, "SELECT id FROM users WHERE username = ?", (username,)).fetchone()
    
    if existing:
        print("⚠️ Admin user already exists.")
    else:
        execute_query(c, """
            INSERT INTO users (full_name, phone, username, password_hash, role, status)
            VALUES (?, ?, ?, ?, 'admin', 'Approved')
        """, ("System Admin", "0000000000", username, generate_password_hash(password)))
        conn.commit()
        print(f"✅ Admin created! Username: {username} | Password: {password}")
        
    conn.close()

if __name__ == "__main__":
    create_admin()