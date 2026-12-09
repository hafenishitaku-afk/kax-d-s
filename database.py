import sqlite3
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE = Path(__file__).resolve().parent
DB = BASE / "kax.db"

def dict_factory(cursor, row):
    d = {}
    for idx, col in enumerate(cursor.description):
        d[col[0]] = row[idx]
    return d

def db():
    """Connect to PostgreSQL (Render) or SQLite (Local)."""
    db_url = os.environ.get("DATABASE_URL")
    
    if db_url:
        import psycopg2
        import psycopg2.extras
        conn = psycopg2.connect(db_url)
        conn.cursor_factory = psycopg2.extras.RealDictCursor
        return conn
    else:
        conn = sqlite3.connect(DB, timeout=30.0)
        conn.execute("PRAGMA foreign_keys = ON")
        conn.row_factory = dict_factory
        return conn

def execute_query(cursor, query, params=None):
    """Automatically convert ? to %s for Postgres."""
    if os.environ.get("DATABASE_URL"):
        query = query.replace("?", "%s")
    if params:
        cursor.execute(query, params)
    else:
        cursor.execute(query)
    return cursor

def init_db():
    """Create the KAX Delivery tables."""
    conn = db()
    c = conn.cursor()
    is_postgres = os.environ.get("DATABASE_URL") is not None
    
    if is_postgres:
        execute_query(c, """
            CREATE TABLE IF NOT EXISTS users (
                id SERIAL PRIMARY KEY,
                full_name TEXT NOT NULL,
                phone TEXT UNIQUE NOT NULL,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT DEFAULT 'sender', 
                status TEXT DEFAULT 'Pending', 
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                license_path TEXT,
                id_photo_path TEXT,
                profile_photo_path TEXT,
                town TEXT,
                security_word TEXT,
                rejection_reason TEXT,
                requires_reupload TEXT,
                id_number TEXT,
                gender TEXT,
                station_id INTEGER,
                last_active TEXT,
                is_banned INTEGER DEFAULT 0,
                twofa_enabled INTEGER DEFAULT 0,
                twofa_required INTEGER DEFAULT 0
            );
        """)
        
        execute_query(c, """
            CREATE TABLE IF NOT EXISTS pricing (
                id SERIAL PRIMARY KEY,
                weight_range TEXT UNIQUE NOT NULL,
                price REAL NOT NULL
            );
        """)

        execute_query(c, """
            CREATE TABLE IF NOT EXISTS deliveries (
                id SERIAL PRIMARY KEY,
                sender_id INTEGER REFERENCES users(id),
                driver_id INTEGER REFERENCES users(id),
                receiver_phone TEXT NOT NULL,
                item_description TEXT NOT NULL,
                weight_range TEXT NOT NULL,
                delivery_fee REAL NOT NULL,
                status TEXT DEFAULT 'Pending', 
                receiver_code TEXT UNIQUE NOT NULL,
                pickup_address TEXT,
                dropoff_address TEXT,
                delivery_type TEXT DEFAULT 'Within Town',
                hold_status INTEGER DEFAULT 0,
                hold_reason TEXT,
                sender_signature TEXT,
                receiver_signature TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                picked_up_at TIMESTAMP,
                delivered_at TIMESTAMP,
                commission_paid INTEGER DEFAULT 0,
                delivery_order INTEGER DEFAULT 0
            );
        """)

        execute_query(c, """
            CREATE TABLE IF NOT EXISTS delivery_chat (
                id SERIAL PRIMARY KEY,
                delivery_id INTEGER REFERENCES deliveries(id) ON DELETE CASCADE,
                sender_type TEXT NOT NULL,
                message TEXT,
                audio_path TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)

        execute_query(c, """
            CREATE TABLE IF NOT EXISTS user_2fa (
                user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
                secret TEXT NOT NULL,
                enabled INTEGER DEFAULT 0,
                confirmed_at TIMESTAMP
            );
        """)

        execute_query(c, """
            CREATE TABLE IF NOT EXISTS reports (
                id SERIAL PRIMARY KEY,
                delivery_id INTEGER REFERENCES deliveries(id) ON DELETE CASCADE,
                reporter_id INTEGER REFERENCES users(id),
                reported_user_id INTEGER REFERENCES users(id),
                reason TEXT NOT NULL,
                status TEXT DEFAULT 'Pending',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)

        execute_query(c, """
            CREATE TABLE IF NOT EXISTS page_permissions (
                user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
                page_key TEXT NOT NULL,
                can_view INTEGER DEFAULT 1,
                PRIMARY KEY (user_id, page_key)
            );
        """)

        execute_query(c, """
            CREATE TABLE IF NOT EXISTS stations (
                id SERIAL PRIMARY KEY,
                name TEXT NOT NULL,
                address TEXT NOT NULL,
                phone TEXT NOT NULL
            );
        """)

        execute_query(c, """
            CREATE TABLE IF NOT EXISTS audit_log (
                id SERIAL PRIMARY KEY,
                user_id INTEGER,
                action TEXT NOT NULL,
                details TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)

        execute_query(c, """
            CREATE TABLE IF NOT EXISTS visitors (
                id SERIAL PRIMARY KEY,
                ip_address TEXT,
                visit_date TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)

        execute_query(c, """
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT
            );
        """)

    else:
        c.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                phone TEXT UNIQUE NOT NULL,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT DEFAULT 'sender', 
                status TEXT DEFAULT 'Pending', 
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                license_path TEXT,
                id_photo_path TEXT,
                profile_photo_path TEXT,
                town TEXT,
                security_word TEXT,
                rejection_reason TEXT,
                requires_reupload TEXT,
                id_number TEXT,
                gender TEXT,
                station_id INTEGER,
                last_active TEXT,
                is_banned INTEGER DEFAULT 0,
                twofa_enabled INTEGER DEFAULT 0,
                twofa_required INTEGER DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS pricing (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                weight_range TEXT UNIQUE NOT NULL,
                price REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS deliveries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sender_id INTEGER,
                driver_id INTEGER,
                receiver_phone TEXT NOT NULL,
                item_description TEXT NOT NULL,
                weight_range TEXT NOT NULL,
                delivery_fee REAL NOT NULL,
                status TEXT DEFAULT 'Pending', 
                receiver_code TEXT UNIQUE NOT NULL,
                pickup_address TEXT,
                dropoff_address TEXT,
                delivery_type TEXT DEFAULT 'Within Town',
                hold_status INTEGER DEFAULT 0,
                hold_reason TEXT,
                sender_signature TEXT,
                receiver_signature TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                picked_up_at TEXT,
                delivered_at TEXT,
                commission_paid INTEGER DEFAULT 0,
                delivery_order INTEGER DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS delivery_chat (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                delivery_id INTEGER,
                sender_type TEXT NOT NULL,
                message TEXT,
                audio_path TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (delivery_id) REFERENCES deliveries(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS user_2fa (
                user_id INTEGER PRIMARY KEY,
                secret TEXT NOT NULL,
                enabled INTEGER DEFAULT 0,
                confirmed_at TEXT,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                delivery_id INTEGER,
                reporter_id INTEGER,
                reported_user_id INTEGER,
                reason TEXT NOT NULL,
                status TEXT DEFAULT 'Pending',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS page_permissions (
                user_id INTEGER,
                page_key TEXT NOT NULL,
                can_view INTEGER DEFAULT 1,
                PRIMARY KEY (user_id, page_key),
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS stations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                address TEXT NOT NULL,
                phone TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                action TEXT NOT NULL,
                details TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS visitors (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ip_address TEXT,
                visit_date TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT
            );
        """)
        
    conn.commit()
    conn.close()
    print("✅ KAX Database initialized.")

if __name__ == "__main__":
    init_db()