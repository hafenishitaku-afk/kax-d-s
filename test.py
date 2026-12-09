from database import db, execute_query, init_db
from werkzeug.security import generate_password_hash

conn = db()
c = conn.cursor()
execute_query(c, """
    INSERT INTO users (full_name, phone, username, password_hash, role, status)
    VALUES ('Test Sender', '0810000000', 'sender1', ?, 'sender', 'Approved')
""", (generate_password_hash("password123"),))
conn.commit()
conn.close()
print("Sender created!")