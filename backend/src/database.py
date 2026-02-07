import sqlite3
import datetime
import pandas as pd
import time

DB_PATH = "detcount.db"

class DatabaseManager:
    def __init__(self):
        self.conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        # self.create_tables() # Removed automatic creation to prevent locking

    def create_tables(self):
        cursor = self.conn.cursor()
        
        # 1. Access Control Tables
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL, -- 'admin', 'store_user', 'employee'
                store_id INTEGER, -- Nullable for admin
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS stores (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE NOT NULL,
                owner_user_id INTEGER,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(owner_user_id) REFERENCES users(id)
            )
        """)

        # 2. Application Tables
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
                start_time TEXT,
                end_time TEXT,
                is_continuous BOOLEAN DEFAULT 1,
                is_active BOOLEAN DEFAULT 1,
                store_id INTEGER,
                FOREIGN KEY(store_id) REFERENCES stores(id)
            )
        """)

        # Migrations
        try:
            cursor.execute("ALTER TABLE cameras ADD COLUMN features TEXT DEFAULT ''")
        except sqlite3.OperationalError:
            pass 
        
        try:
            cursor.execute("ALTER TABLE cameras ADD COLUMN store_id INTEGER")
        except sqlite3.OperationalError:
            pass

        except sqlite3.OperationalError:
            pass

        try:
            cursor.execute("ALTER TABLE cameras ADD COLUMN start_time TEXT")
        except sqlite3.OperationalError: pass
        try:
            cursor.execute("ALTER TABLE cameras ADD COLUMN end_time TEXT")
        except sqlite3.OperationalError: pass
        try:
            cursor.execute("ALTER TABLE cameras ADD COLUMN is_continuous BOOLEAN DEFAULT 1")
        except sqlite3.OperationalError: pass
        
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

    # --- User & Store CRUD ---
    def get_user_by_username(self, username):
        cursor = self.conn.cursor()
        cursor.execute("SELECT id, username, password_hash, role, store_id FROM users WHERE username = ?", (username,))
        row = cursor.fetchone()
        if row:
            return {"id": row[0], "username": row[1], "password_hash": row[2], "role": row[3], "store_id": row[4]}
        return None
    
    def get_user_by_id(self, user_id):
        cursor = self.conn.cursor()
        cursor.execute("SELECT id, username, password_hash, role, store_id FROM users WHERE id = ?", (user_id,))
        row = cursor.fetchone()
        if row:
            return {"id": row[0], "username": row[1], "password_hash": row[2], "role": row[3], "store_id": row[4]}
        return None

    def create_user(self, username, password_hash, role, store_id=None):
        cursor = self.conn.cursor()
        try:
            cursor.execute("INSERT INTO users (username, password_hash, role, store_id) VALUES (?, ?, ?, ?)", 
                           (username, password_hash, role, store_id))
            self.conn.commit()
            return cursor.lastrowid
        except sqlite3.IntegrityError:
            return None # Username exists

    def create_store(self, name, owner_user_id=None):
        cursor = self.conn.cursor()
        try:
            cursor.execute("INSERT INTO stores (name, owner_user_id) VALUES (?, ?)", (name, owner_user_id))
            self.conn.commit()
            return cursor.lastrowid
        except sqlite3.IntegrityError:
            return None
            
    def get_all_stores(self):
        cursor = self.conn.cursor()
        cursor.execute("SELECT id, name, owner_user_id FROM stores")
        rows = cursor.fetchall()
        stores = []
        for r in rows:
            stores.append({"id": r[0], "name": r[1], "owner_user_id": r[2]})
        return stores

    def delete_store(self, store_id):
        retries = 5
        while retries > 0:
            try:
                cursor = self.conn.cursor()
                # Ensure store exists
                cursor.execute("SELECT id FROM stores WHERE id = ?", (store_id,))
                if not cursor.fetchone():
                    return False
                
                # Logic: Delete Store -> Delete Users -> Delete Cameras -> Delete Zones
                # 1. Get associated cameras and delete them
                cursor.execute("SELECT id FROM cameras WHERE store_id = ?", (store_id,))
                cams = cursor.fetchall()
                for c in cams:
                     self.delete_camera(c[0]) # Helper re-use
                     
                # 2. Delete users (Store Users & Employees)
                cursor.execute("DELETE FROM users WHERE store_id = ?", (store_id,))
                
                # 3. Delete Store
                cursor.execute("DELETE FROM stores WHERE id = ?", (store_id,))
                self.conn.commit()
                return True
            except sqlite3.OperationalError as e:
                if "locked" in str(e):
                    time.sleep(0.2)
                    retries -= 1
                else:
                    raise e
        return False

    def get_users(self, role_filter=None, store_id=None):
        cursor = self.conn.cursor()
        query = "SELECT id, username, password_hash, role, store_id FROM users WHERE 1=1"
        params = []
        
        if role_filter:
            query += " AND role = ?"
            params.append(role_filter)
            
        if store_id:
            query += " AND store_id = ?"
            params.append(store_id)
            
        cursor.execute(query, tuple(params))
        rows = cursor.fetchall()
        users = []
        for r in rows:
            users.append({"id": r[0], "username": r[1], "password_hash": r[2], "role": r[3], "store_id": r[4]})
        return users

    def delete_user(self, user_id):
        cursor = self.conn.cursor()
        cursor.execute("DELETE FROM users WHERE id = ?", (user_id,))
        self.conn.commit()

    # --- Camera CRUD ---
    def add_camera(self, name, source, type="rtsp", features="", store_id=None, start_time=None, end_time=None, is_continuous=True):
        cursor = self.conn.cursor()
        cursor.execute("INSERT INTO cameras (name, source, type, features, store_id, start_time, end_time, is_continuous) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", 
                       (name, source, type, features, store_id, start_time, end_time, 1 if is_continuous else 0))
        self.conn.commit()
        return cursor.lastrowid

    def get_cameras(self, store_id=None):
        cursor = self.conn.cursor()
        if store_id:
             cursor.execute("SELECT id, name, source, type, is_active, features, store_id, start_time, end_time, is_continuous FROM cameras WHERE store_id = ?", (store_id,))
        else:
             cursor.execute("SELECT id, name, source, type, is_active, features, store_id, start_time, end_time, is_continuous FROM cameras")
             
        rows = cursor.fetchall()
        cameras = []
        for r in rows:
             cameras.append({
                "id": r[0], 
                "name": r[1], 
                "source": r[2], 
                "type": r[3], 
                "is_active": bool(r[4]),
                "features": r[5] if r[5] else "",
                "features": r[5] if r[5] else "",
                "store_id": r[6],
                "start_time": r[7],
                "end_time": r[8],
                "is_continuous": bool(r[9])
            })
        return cameras

    def get_camera(self, cam_id):
        cursor = self.conn.cursor()
        cursor.execute("SELECT id, name, source, type, is_active, features, store_id, start_time, end_time, is_continuous FROM cameras WHERE id = ?", (cam_id,))
        r = cursor.fetchone()
        if r:
            return {
                "id": r[0], "name": r[1], "source": r[2], "type": r[3], 
                "is_active": bool(r[4]), "features": r[5] if r[5] else "", "store_id": r[6],
                "start_time": r[7], "end_time": r[8], "is_continuous": bool(r[9])
            }
        return None

    def delete_camera(self, cam_id):
        retries = 5
        while retries > 0:
            try:
                cursor = self.conn.cursor()
                cursor.execute("DELETE FROM cameras WHERE id = ?", (cam_id,))
                # Also delete associated zones
                cursor.execute("DELETE FROM zones WHERE camera_id = ?", (cam_id,))
                self.conn.commit()
                return
            except sqlite3.OperationalError as e:
                if "locked" in str(e):
                    time.sleep(0.2)
                    retries -= 1
                else:
                    raise e
        raise Exception("Database locked, failed to delete camera after retries")
    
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
        try:
            return pd.read_sql_query(query, self.conn)
        except Exception:
            # Fallback for empty DB or other errors
            return pd.DataFrame()

    def close(self):
        self.conn.close()
