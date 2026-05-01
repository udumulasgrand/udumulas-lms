import sqlite3
import os

db_path = r'c:\Ramesh\lms-final\backend\udumulas_lms.db'

if not os.path.exists(db_path):
    print(f"Database not found at {db_path}")
    exit(1)

conn = sqlite3.connect(db_path)
cursor = conn.cursor()

try:
    print("Checking for missing columns in 'customers' table...")
    cursor.execute("PRAGMA table_info(customers)")
    columns = [row[1] for row in cursor.fetchall()]
    
    if 'city' not in columns:
        print("Adding 'city' column to 'customers' table...")
        cursor.execute("ALTER TABLE customers ADD COLUMN city VARCHAR(50)")
    else:
        print("'city' column already exists.")

    if 'state' not in columns:
        print("Adding 'state' column to 'customers' table...")
        cursor.execute("ALTER TABLE customers ADD COLUMN state VARCHAR(50)")
    else:
        print("'state' column already exists.")

    conn.commit()
    print("Migration completed successfully.")
except Exception as e:
    print(f"Error during migration: {e}")
    conn.rollback()
finally:
    conn.close()
