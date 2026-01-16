import sqlite3
import datetime
import pandas as pd

DB_PATH = "detcount.db"

class DatabaseManager:
    def __init__(self):
        self.conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        self.create_tables()

    def create_tables(self):
        cursor = self.conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_type TEXT,
                value TEXT,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS cameras (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT,
                source TEXT,
                type TEXT,
                features TEXT DEFAULT '',
                is_active BOOLEAN DEFAULT 1
            )
        """)
        # Migration: Add features column if not exists (for existing DBs)
        try:
            cursor.execute("ALTER TABLE cameras ADD COLUMN features TEXT DEFAULT ''")
        except sqlite3.OperationalError:
            pass # Column likely exists
            
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS zones (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                camera_id INTEGER,
                name TEXT,
                type TEXT,
                points TEXT,
                FOREIGN KEY(camera_id) REFERENCES cameras(id)
            )
        """)
        
        self.conn.commit()

    def log_event(self, event_type, value):
        cursor = self.conn.cursor()
        cursor.execute("INSERT INTO events (event_type, value) VALUES (?, ?)", (event_type, str(value)))
        self.conn.commit()

    # --- Camera CRUD ---
    def add_camera(self, name, source, type="rtsp", features=""):
        cursor = self.conn.cursor()
        cursor.execute("INSERT INTO cameras (name, source, type, features) VALUES (?, ?, ?, ?)", (name, source, type, features))
        self.conn.commit()
        return cursor.lastrowid

    def get_cameras(self):
        cursor = self.conn.cursor()
        # Re-query with explicitly name columns to be safe
        cursor.execute("SELECT id, name, source, type, is_active, features FROM cameras")
        rows = cursor.fetchall()
        cameras = []
        for r in rows:
             cameras.append({
                "id": r[0], 
                "name": r[1], 
                "source": r[2], 
                "type": r[3], 
                "is_active": bool(r[4]),
                "features": r[5] if r[5] else ""
            })
        return cameras

    def get_camera(self, cam_id):
        cursor = self.conn.cursor()
        cursor.execute("SELECT id, name, source, type, is_active, features FROM cameras WHERE id = ?", (cam_id,))
        r = cursor.fetchone()
        if r:
            return {
                "id": r[0], "name": r[1], "source": r[2], "type": r[3], 
                "is_active": bool(r[4]), "features": r[5] if r[5] else ""
            }
        return None

    def delete_camera(self, cam_id):
        cursor = self.conn.cursor()
        cursor.execute("DELETE FROM cameras WHERE id = ?", (cam_id,))
        # Also delete associated zones
        cursor.execute("DELETE FROM zones WHERE camera_id = ?", (cam_id,))
        self.conn.commit()
    
    def update_camera_status(self, cam_id, is_active):
        cursor = self.conn.cursor()
        cursor.execute("UPDATE cameras SET is_active = ? WHERE id = ?", (1 if is_active else 0, cam_id))
        self.conn.commit()

    # --- Zone CRUD ---
    def add_zone(self, cam_id, name, zone_type, points):
        """
        points: JSON string or whatever format you prefer (e.g. "[[x,y],[x,y]]")
        """
        cursor = self.conn.cursor()
        cursor.execute("INSERT INTO zones (camera_id, name, type, points) VALUES (?, ?, ?, ?)", (cam_id, name, zone_type, points))
        self.conn.commit()
        return cursor.lastrowid

    def get_zones(self, cam_id):
        cursor = self.conn.cursor()
        cursor.execute("SELECT id, name, type, points FROM zones WHERE camera_id = ?", (cam_id,))
        rows = cursor.fetchall()
        zones = []
        for r in rows:
            zones.append({
                "id": r[0],
                "name": r[1],
                "type": r[2],
                "points": r[3]
            })
        return zones

    def delete_zone(self, zone_id):
        cursor = self.conn.cursor()
        cursor.execute("DELETE FROM zones WHERE id = ?", (zone_id,))
        self.conn.commit()

    def delete_zones_by_camera(self, cam_id):
        cursor = self.conn.cursor()
        cursor.execute("DELETE FROM zones WHERE camera_id = ?", (cam_id,))
        self.conn.commit()

    def get_peak_hours(self):
        # Determine peak visitor hours from 'footfall_in' events
        query = """
            SELECT strftime('%H', timestamp) as hour, COUNT(*) as count
            FROM events
            WHERE event_type = 'footfall_in'
            GROUP BY hour
            ORDER BY count DESC
        """
        return pd.read_sql_query(query, self.conn)

    def close(self):
        self.conn.close()
