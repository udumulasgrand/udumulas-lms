import sqlite3
from datetime import datetime, timedelta
import random

db_path = 'udumulas_lms.db'
conn = sqlite3.connect(db_path)
cursor = conn.cursor()

# Get some rooms to link
cursor.execute("SELECT room_id, room_number, room_type, base_tariff FROM rooms LIMIT 5")
rooms = cursor.fetchall()

if not rooms:
    print("No rooms found to create bookings.")
    exit()

# Sample data
guests = [
    ("Rahul Sharma", "9876543210", "rahul@example.com"),
    ("Priya Patel", "9823456789", "priya@example.com"),
    ("Amit Verma", "9123456780", None),
    ("Sneha Reddy", "9988776655", "sneha@example.com"),
    ("Vijay Kumar", "9445566778", "vijay@example.com")
]

today = datetime.now()

for i in range(10):
    guest = random.choice(guests)
    room = random.choice(rooms)
    
    checkin = today + timedelta(days=random.randint(1, 30))
    nights = random.randint(1, 5)
    checkout = checkin + timedelta(days=nights)
    
    ref = f"UDM-{checkin.strftime('%Y%m')}-{i+1001:04d}"
    status = random.choice(["pending", "confirmed"])
    source = random.choice(["direct", "walk_in", "agency"])
    
    tariff = float(room[3])
    total = tariff * nights
    
    cursor.execute("""
        INSERT INTO bookings (
            booking_ref, source, guest_name, guest_phone, guest_email,
            room_id, room_type_requested, checkin_date, checkout_date,
            nights, adults, children, tariff_per_night, total_amount,
            status, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        ref, source, guest[0], guest[1], guest[2],
        room[0], room[2], checkin.date().isoformat(), checkout.date().isoformat(),
        nights, 1, 0, tariff, total,
        status, today.isoformat(), today.isoformat()
    ))

conn.commit()
print("10 sample bookings created.")
conn.close()
