from sqlalchemy import create_engine, text
engine = create_engine('sqlite:///udumulas_lms.db')
with engine.connect() as conn:
    res = conn.execute(text("SELECT count(*) FROM bookings"))
    print(f"Bookings count: {res.scalar()}")
