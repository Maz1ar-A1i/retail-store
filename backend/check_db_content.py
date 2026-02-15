
import sqlite3
import pandas as pd

def check_db():
    conn = sqlite3.connect("detcount.db")
    cursor = conn.cursor()
    
    print("--- Cameras ---")
    cams = pd.read_sql_query("SELECT * FROM cameras", conn)
    print(cams)
    
    print("\n--- Zones ---")
    zones = pd.read_sql_query("SELECT id, camera_id, name, type FROM zones", conn)
    print(zones)

    print("\n--- Counter Sessions Schema (Names) ---")
    cursor.execute("PRAGMA table_info(counter_sessions)")
    cols = [info[1] for info in cursor.fetchall()]
    print(cols)

    print("\n--- Testing get_counter_sessions Query ---")
    try:
        # Replicating the query from database.py
        query = """
            SELECT s.id, c.name as cam_name, s.track_id, s.entry_time, s.exit_time, s.duration_seconds
            FROM counter_sessions s
            JOIN cameras c ON s.cam_id = c.id
            ORDER BY s.entry_time DESC LIMIT 5
        """
        res = pd.read_sql_query(query, conn)
        print(res)
    except Exception as e:
        print(f"Query Failed: {e}")
    
    conn.close()

if __name__ == "__main__":
    check_db()
