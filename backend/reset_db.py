from src.database import DatabaseManager

db = DatabaseManager()
print("Cleaning cameras...")
cursor = db.conn.cursor()
cursor.execute("DELETE FROM cameras")
cursor.execute("DELETE FROM zones")
db.conn.commit()
print("Cameras wiped.")
