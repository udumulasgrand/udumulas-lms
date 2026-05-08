import sqlite3
import os

db_path = 'udumulas_lms.db'
if not os.path.exists(db_path):
    print(f"Database not found at {db_path}")
    exit(1)

conn = sqlite3.connect(db_path)
cur = conn.cursor()

# Find rows with empty string gender
cur.execute('SELECT customer_id, first_name, last_name, gender FROM customers WHERE gender = ""')
rows = cur.fetchall()
print(f"Found {len(rows)} rows with empty gender string:")
for r in rows:
    print(r)

# Update them to NULL
if len(rows) > 0:
    print("Updating empty strings to NULL...")
    cur.execute('UPDATE customers SET gender = NULL WHERE gender = ""')
    conn.commit()
    print("Done.")

conn.close()
