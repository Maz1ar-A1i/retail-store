import sqlite3
import datetime
import pandas as pd
import time
import os

# Use persistent data directory in Docker, fallback to current directory for local dev
data_dir = os.getenv('DB_DATA_DIR', '.')
DB_PATH = os.path.join(data_dir, "retail_store.db")

class DatabaseManager:
    def __init__(self):
        self.conn = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=30)
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA synchronous=NORMAL")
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
                subscription_status TEXT DEFAULT 'inactive',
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
            cursor.execute("ALTER TABLE stores ADD COLUMN subscription_status TEXT DEFAULT 'inactive'")
        except sqlite3.OperationalError:
            pass

        try:
            cursor.execute("ALTER TABLE cameras ADD COLUMN features TEXT DEFAULT ''")
        except sqlite3.OperationalError:
            pass 
        
        try:
            cursor.execute("ALTER TABLE cameras ADD COLUMN store_id INTEGER")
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
                expected_count INTEGER,
                FOREIGN KEY(camera_id) REFERENCES cameras(id)
            )
        """)
        
        try:
            cursor.execute("ALTER TABLE zones ADD COLUMN expected_count INTEGER")
        except sqlite3.OperationalError:
            pass
        
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS counter_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                cam_id INTEGER,
                track_id INTEGER,
                entry_time TIMESTAMP,
                exit_time TIMESTAMP,
                duration_seconds REAL,
                FOREIGN KEY (cam_id) REFERENCES cameras (id)
            )
        """)
        
        # 4. Footfall Tracking Table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS footfall_tracking (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                cam_id INTEGER,
                zone_id INTEGER,
                zone_type TEXT,
                track_id INTEGER,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (cam_id) REFERENCES cameras (id),
                FOREIGN KEY (zone_id) REFERENCES zones (id)
            )
        """)
        
        # 5. Customer Tracking Tables (Theft Prevention)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS customer_tracking (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_id TEXT UNIQUE NOT NULL,
                cam_id INTEGER,
                entry_track_id INTEGER,
                entry_time DATETIME DEFAULT CURRENT_TIMESTAMP,
                exit_time DATETIME,
                is_cleared INTEGER DEFAULT 0,
                visited_cash_counter INTEGER DEFAULT 0,
                status TEXT DEFAULT 'active',
                FOREIGN KEY (cam_id) REFERENCES cameras (id)
            )
        """)
        
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS customer_zone_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_id TEXT NOT NULL,
                zone_id INTEGER,
                zone_name TEXT,
                entry_time DATETIME DEFAULT CURRENT_TIMESTAMP,
                exit_time DATETIME,
                cam_id INTEGER,
                FOREIGN KEY (cam_id) REFERENCES cameras (id),
                FOREIGN KEY (zone_id) REFERENCES zones (id)
            )
        """)
        
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS theft_alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_id TEXT NOT NULL,
                cam_id INTEGER,
                alert_type TEXT,
                description TEXT,
                zones_visited TEXT,
                zone_count INTEGER,
                alert_time DATETIME DEFAULT CURRENT_TIMESTAMP,
                severity TEXT DEFAULT 'medium',
                status TEXT DEFAULT 'active',
                FOREIGN KEY (cam_id) REFERENCES cameras (id)
            )
        """)
        
        self.conn.commit()

    def log_event(self, event_type, value):
        cursor = self.conn.cursor()
        cursor.execute("INSERT INTO events (event_type, value) VALUES (?, ?)", (event_type, str(value)))
        self.conn.commit()

    def log_counter_session(self, cam_id, track_id, entry_time, exit_time, duration):
        cursor = self.conn.cursor()
        cursor.execute("""
            INSERT INTO counter_sessions (cam_id, track_id, entry_time, exit_time, duration_seconds)
            VALUES (?, ?, ?, ?, ?)
        """, (cam_id, track_id, entry_time, exit_time, duration))
        self.conn.commit()

    def get_counter_sessions(self, store_id=None, limit=100):
        cursor = self.conn.cursor()
        query = """
            SELECT cs.id, c.name, cs.track_id, cs.entry_time, cs.exit_time, cs.duration_seconds
            FROM counter_sessions cs
            JOIN cameras c ON cs.cam_id = c.id
        """
        params = []
        if store_id:
            query += " WHERE c.store_id = ?"
            params.append(store_id)
            
        query += " ORDER BY cs.entry_time DESC LIMIT ?"
        params.append(limit)
        
        cursor.execute(query, tuple(params))
        rows = cursor.fetchall()
        
        return [
            {
                "id": r[0],
                "cam_name": r[1],
                "track_id": r[2],
                "entry_time": r[3],
                "exit_time": r[4],
                "duration_seconds": r[5]
            }
            for r in rows
        ]

    def get_counter_analytics(self, store_id=None, days=1):
        """
        Returns aggregates and graph data for counter sessions.
        Default: Last 24 hours (days=1).
        """
        cursor = self.conn.cursor()
        
        # Base filter
        where_clause = " WHERE cs.entry_time >= datetime('now', '-1 days')" # Default 24h
        params = []
        
        if store_id:
            where_clause += " AND c.store_id = ?"
            params.append(store_id)

        # 1. Aggregates
        agg_query = f"""
            SELECT 
                COUNT(*) as total_customers,
                AVG(cs.duration_seconds) as avg_wait,
                MIN(cs.duration_seconds) as min_wait,
                MAX(cs.duration_seconds) as max_wait
            FROM counter_sessions cs
            JOIN cameras c ON cs.cam_id = c.id
            {where_clause}
        """
        cursor.execute(agg_query, tuple(params))
        agg_row = cursor.fetchone()
        
        aggregates = {
            "total_customers": agg_row[0] or 0,
            "avg_wait": round(agg_row[1] or 0, 1),
            "min_wait": round(agg_row[2] or 0, 1),
            "max_wait": round(agg_row[3] or 0, 1)
        }
        
        # 2. Graph Data (Hourly)
        # SQLite string formatting for hour grouping
        graph_query = f"""
            SELECT 
                strftime('%H:00', cs.entry_time) as hour_bucket,
                COUNT(*) as count,
                AVG(cs.duration_seconds) as avg_wait
            FROM counter_sessions cs
            JOIN cameras c ON cs.cam_id = c.id
            {where_clause}
            GROUP BY hour_bucket
            ORDER BY hour_bucket ASC
        """
        cursor.execute(graph_query, tuple(params))
        rows = cursor.fetchall()
        
        graph = [
            {"time": r[0], "customers": r[1], "avg_wait": round(r[2], 1)}
            for r in rows
        ]
        
        return {"aggregates": aggregates, "graph": graph}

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
            cursor.execute("INSERT INTO stores (name, owner_user_id, subscription_status) VALUES (?, ?, 'inactive')", (name, owner_user_id))
            self.conn.commit()
            return cursor.lastrowid
        except sqlite3.IntegrityError:
            return None
            
    def get_all_stores(self):
        cursor = self.conn.cursor()
        cursor.execute("SELECT id, name, owner_user_id, subscription_status FROM stores")
        rows = cursor.fetchall()
        stores = []
        for r in rows:
            stores.append({"id": r[0], "name": r[1], "owner_user_id": r[2], "subscription_status": r[3] or 'inactive'})
        return stores

    def get_store_by_id(self, store_id):
        cursor = self.conn.cursor()
        cursor.execute("SELECT id, name, owner_user_id, subscription_status FROM stores WHERE id = ?", (store_id,))
        row = cursor.fetchone()
        if row:
            return {"id": row[0], "name": row[1], "owner_user_id": row[2], "subscription_status": row[3] or 'inactive'}
        return None

    def update_store_subscription(self, store_id, status):
        cursor = self.conn.cursor()
        cursor.execute("UPDATE stores SET subscription_status = ? WHERE id = ?", (status, store_id))
        self.conn.commit()
        return True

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

    def update_camera(self, cam_id, store_id, name, source, type="rtsp", features="", start_time=None, end_time=None, is_continuous=True):
        cursor = self.conn.cursor()
        cursor.execute("""
            UPDATE cameras 
            SET name = ?, source = ?, type = ?, features = ?, start_time = ?, end_time = ?, is_continuous = ?
            WHERE id = ? AND store_id = ?
        """, (name, source, type, features, start_time, end_time, 1 if is_continuous else 0, cam_id, store_id))
        self.conn.commit()
        return cursor.rowcount > 0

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
        retries = 5
        while retries > 0:
            try:
                cursor = self.conn.cursor()
                cursor.execute("UPDATE cameras SET is_active = ? WHERE id = ?", (1 if is_active else 0, cam_id))
                self.conn.commit()
                return
            except sqlite3.OperationalError as e:
                if "locked" in str(e):
                    time.sleep(0.2)
                    retries -= 1
                else:
                    raise e
        print(f"[Database] Failed to update camera {cam_id} status after retries")

    # --- Zone CRUD ---
    def add_zone(self, cam_id, name, zone_type, points, expected_count=None):
        """
        points: JSON string or whatever format you prefer (e.g. "[[x,y],[x,y]]")
        """
        cursor = self.conn.cursor()
        cursor.execute("INSERT INTO zones (camera_id, name, type, points, expected_count) VALUES (?, ?, ?, ?, ?)", (cam_id, name, zone_type, points, expected_count))
        self.conn.commit()
        return cursor.lastrowid

    def get_zones(self, cam_id):
        cursor = self.conn.cursor()
        cursor.execute("SELECT id, name, type, points, expected_count FROM zones WHERE camera_id = ?", (cam_id,))
        rows = cursor.fetchall()
        zones = []
        for r in rows:
            zones.append({
                "id": r[0],
                "name": r[1],
                "type": r[2],
                "points": r[3],
                "expected_count": r[4]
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

    def log_counter_session(self, cam_id, track_id, entry_time, exit_time, duration):
        retries = 5
        while retries > 0:
            try:
                cursor = self.conn.cursor()
                cursor.execute("""
                    INSERT INTO counter_sessions (cam_id, track_id, entry_time, exit_time, duration_seconds)
                    VALUES (?, ?, ?, ?, ?)
                """, (cam_id, track_id, entry_time, exit_time, duration))
                self.conn.commit()
                return
            except sqlite3.OperationalError as e:
                if "locked" in str(e):
                    time.sleep(0.1)
                    retries -= 1
                else:
                    raise e
        print(f"[Database] Failed to log counter session for cam {cam_id} after retries")

    def get_counter_sessions(self, store_id=None, limit=1000):
        cursor = self.conn.cursor()
        query = """
            SELECT s.id, c.name as cam_name, s.track_id, s.entry_time, s.exit_time, s.duration_seconds
            FROM counter_sessions s
            JOIN cameras c ON s.cam_id = c.id
        """
        params = []
        if store_id:
            query += " WHERE c.store_id = ?"
            params.append(store_id)
        
        query += " ORDER BY s.entry_time DESC LIMIT ?"
        params.append(limit)
        
        cursor.execute(query, params)
        rows = cursor.fetchall()
        
        sessions = []
        for r in rows:
            sessions.append({
                "id": r[0],
                "cam_name": r[1],
                "track_id": r[2],
                "entry_time": r[3],
                "exit_time": r[4],
                "duration_seconds": r[5]
            })
        return sessions

    # --- Footfall Tracking Methods ---
    def log_footfall_event(self, cam_id, zone_id, zone_type, track_id):
        """
        Log a footfall event when a person crosses a zone.
        """
        import datetime
        retries = 5
        while retries > 0:
            try:
                cursor = self.conn.cursor()
                # Use local time instead of UTC
                local_time = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                cursor.execute("""
                    INSERT INTO footfall_tracking (cam_id, zone_id, zone_type, track_id, timestamp)
                    VALUES (?, ?, ?, ?, ?)
                """, (cam_id, zone_id, zone_type, track_id, local_time))
                self.conn.commit()
                return
            except sqlite3.OperationalError as e:
                if "locked" in str(e):
                    time.sleep(0.1)
                    retries -= 1
                else:
                    raise e
        print(f"[Database] Failed to log footfall for cam {cam_id} after retries")

    def get_footfall_analytics(self, store_id=None, days=1):
        """
        Returns aggregated footfall statistics for dashboard.
        Default: Last 24 hours (days=1).
        """
        cursor = self.conn.cursor()
        
        # Base filter - use localtime for accurate 24-hour period
        where_clause = " WHERE ft.timestamp >= datetime('now', 'localtime', '-{} days')".format(days)
        params = []
        
        if store_id:
            where_clause += " AND c.store_id = ?"
            params.append(store_id)

        # Aggregates: Total IN, Total OUT, Net Visitors
        agg_query = f"""
            SELECT 
                SUM(CASE WHEN ft.zone_type = 'in' THEN 1 ELSE 0 END) as total_in,
                SUM(CASE WHEN ft.zone_type = 'out' THEN 1 ELSE 0 END) as total_out
            FROM footfall_tracking ft
            JOIN cameras c ON ft.cam_id = c.id
            {where_clause}
        """
        cursor.execute(agg_query, tuple(params))
        agg_row = cursor.fetchone()
        
        total_in = agg_row[0] or 0
        total_out = agg_row[1] or 0
        
        aggregates = {
            "total_in": total_in,
            "total_out": total_out,
            "net_visitors": total_in - total_out
        }
        
        return aggregates

    def get_footfall_hourly_data(self, store_id=None, days=1):
        """
        Returns hourly footfall data for graph visualization.
        """
        cursor = self.conn.cursor()
        
        where_clause = " WHERE ft.timestamp >= datetime('now', 'localtime', '-{} days')".format(days)
        params = []
        
        if store_id:
            where_clause += " AND c.store_id = ?"
            params.append(store_id)

        # Hourly breakdown - timestamps are already in local time
        graph_query = f"""
            SELECT 
                strftime('%H:00', ft.timestamp) as hour_bucket,
                SUM(CASE WHEN ft.zone_type = 'in' THEN 1 ELSE 0 END) as count_in,
                SUM(CASE WHEN ft.zone_type = 'out' THEN 1 ELSE 0 END) as count_out
            FROM footfall_tracking ft
            JOIN cameras c ON ft.cam_id = c.id
            {where_clause}
            GROUP BY hour_bucket
            ORDER BY hour_bucket ASC
        """
        cursor.execute(graph_query, tuple(params))
        rows = cursor.fetchall()
        
        graph = [
            {"time": r[0], "in": r[1], "out": r[2]}
            for r in rows
        ]
        
        return graph

    def get_footfall_report_data(self, store_id=None, days=7):
        """
        Returns detailed footfall data for CSV export.
        """
        cursor = self.conn.cursor()
        
        where_clause = " WHERE ft.timestamp >= datetime('now', '-{} days')".format(days)
        params = []
        
        if store_id:
            where_clause += " AND c.store_id = ?"
            params.append(store_id)

        query = f"""
            SELECT 
                c.name as camera_name,
                z.name as zone_name,
                ft.zone_type,
                strftime('%Y-%m-%d %H:00:00', ft.timestamp) as hour,
                COUNT(*) as visitor_count
            FROM footfall_tracking ft
            JOIN cameras c ON ft.cam_id = c.id
            JOIN zones z ON ft.zone_id = z.id
            {where_clause}
            GROUP BY c.name, z.name, ft.zone_type, hour
            ORDER BY hour DESC, c.name, z.name
        """
        cursor.execute(query, tuple(params))
        rows = cursor.fetchall()
        
        data = [
            {
                "camera_name": r[0],
                "zone_name": r[1],
                "zone_type": r[2],
                "hour": r[3],
                "visitor_count": r[4]
            }
            for r in rows
        ]
        
        return data

    def get_conversion_rate_analytics(self, store_id=None, days=7):
        """
        Calculate conversion rate: (counter customers / footfall IN) * 100
        Returns daily breakdown for the last N days.
        Conversion rate shows what percentage of visitors actually went to the counter.
        """
        cursor = self.conn.cursor()
        
        where_clause = " WHERE DATE(ft.timestamp) >= DATE('now', 'localtime', '-{} days')".format(days)
        params = []
        
        if store_id:
            where_clause += " AND c.store_id = ?"
            params.append(store_id)
        
        # Get daily footfall IN and counter sessions
        # We count unique track_ids to avoid double-counting
        query = f"""
            SELECT 
                DATE(ft.timestamp) as date,
                COUNT(DISTINCT CASE WHEN ft.zone_type = 'in' THEN ft.track_id END) as total_entries,
                COUNT(DISTINCT CASE WHEN ft.zone_type = 'out' THEN ft.track_id END) as total_exits,
                (SELECT COUNT(DISTINCT cs.track_id) 
                 FROM counter_sessions cs 
                 JOIN cameras c2 ON cs.cam_id = c2.id
                 WHERE DATE(cs.entry_time) = DATE(ft.timestamp)
                 {' AND c2.store_id = ?' if store_id else ''}) as counter_customers
            FROM footfall_tracking ft
            JOIN cameras c ON ft.cam_id = c.id
            {where_clause}
            GROUP BY DATE(ft.timestamp)
            ORDER BY date DESC
        """
        
        # Duplicate store_id param if needed for subquery
        query_params = tuple(params + ([store_id] if store_id else []))
        
        cursor.execute(query, query_params)
        rows = cursor.fetchall()
        
        daily_data = []
        total_entries = 0
        total_exits = 0
        total_conversions = 0
        
        for r in rows:
            date, entries, exits, conversions = r
            entries = entries or 0
            exits = exits or 0
            conversions = conversions or 0
            conversion_rate = (conversions / entries * 100) if entries > 0 else 0
            
            daily_data.append({
                "date": date,
                "entries": entries,
                "exits": exits,
                "conversions": conversions,
                "conversion_rate": round(conversion_rate, 1)
            })
            
            total_entries += entries
            total_exits += exits
            total_conversions += conversions
        
        overall_rate = (total_conversions / total_entries * 100) if total_entries > 0 else 0
        
        return {
            "overall_conversion_rate": round(overall_rate, 1),
            "total_entries": total_entries,
            "total_exits": total_exits,
            "total_conversions": total_conversions,
            "daily_data": list(reversed(daily_data))  # Oldest to newest for graph
        }

    def close(self):
        self.conn.close()

    # --- Customer Tracking & Theft Prevention Methods ---
    def create_customer_session(self, cam_id, entry_track_id):
        """
        Create a new customer tracking session when person enters store.
        Returns customer_id (unique identifier for this session)
        """
        import uuid
        customer_id = str(uuid.uuid4())[:8]  # Short unique ID
        
        cursor = self.conn.cursor()
        try:
            cursor.execute("""
                INSERT INTO customer_tracking (customer_id, cam_id, entry_track_id, status)
                VALUES (?, ?, ?, 'active')
            """, (customer_id, cam_id, entry_track_id))
            self.conn.commit()
            return customer_id
        except Exception as e:
            print(f"Error creating customer session: {e}")
            return None

    def get_active_customers(self, cam_id=None):
        """
        Get all active customer sessions.
        """
        cursor = self.conn.cursor()
        if cam_id:
            cursor.execute("""
                SELECT id, customer_id, entry_track_id, entry_time, visited_cash_counter, status
                FROM customer_tracking
                WHERE status = 'active' AND cam_id = ?
            """, (cam_id,))
        else:
            cursor.execute("""
                SELECT id, customer_id, entry_track_id, entry_time, visited_cash_counter, status
                FROM customer_tracking
                WHERE status = 'active'
            """)
        
        rows = cursor.fetchall()
        customers = []
        for r in rows:
            customers.append({
                "id": r[0],
                "customer_id": r[1],
                "entry_track_id": r[2],
                "entry_time": r[3],
                "visited_cash_counter": bool(r[4]),
                "status": r[5]
            })
        return customers

    def get_customer_current_zones(self, customer_id):
        """
        Get all zones customer is currently in (where exit_time is NULL).
        """
        cursor = self.conn.cursor()
        cursor.execute("""
            SELECT zone_id, zone_name, entry_time
            FROM customer_zone_history
            WHERE customer_id = ? AND exit_time IS NULL
        """, (customer_id,))
        
        rows = cursor.fetchall()
        zones = []
        for r in rows:
            zones.append({
                "zone_id": r[0],
                "zone_name": r[1],
                "entry_time": r[2]
            })
        return zones

    def log_customer_zone_entry(self, customer_id, zone_id, zone_name, cam_id):
        """
        Log when customer enters a zone.
        """
        cursor = self.conn.cursor()
        try:
            cursor.execute("""
                INSERT INTO customer_zone_history (customer_id, zone_id, zone_name, cam_id)
                VALUES (?, ?, ?, ?)
            """, (customer_id, zone_id, zone_name, cam_id))
            self.conn.commit()
        except Exception as e:
            print(f"Error logging zone entry: {e}")

    def log_customer_zone_exit(self, customer_id, zone_id):
        """
        Log when customer exits a zone.
        """
        cursor = self.conn.cursor()
        try:
            cursor.execute("""
                UPDATE customer_zone_history
                SET exit_time = CURRENT_TIMESTAMP
                WHERE customer_id = ? AND zone_id = ? AND exit_time IS NULL
            """, (customer_id, zone_id))
            self.conn.commit()
        except Exception as e:
            print(f"Error logging zone exit: {e}")

    def mark_customer_cash_visited(self, customer_id):
        """
        Mark that customer visited cash counter (legitimate purchase).
        """
        cursor = self.conn.cursor()
        try:
            cursor.execute("""
                UPDATE customer_tracking
                SET visited_cash_counter = 1, is_cleared = 1, status = 'cleared'
                WHERE customer_id = ?
            """, (customer_id,))
            self.conn.commit()
        except Exception as e:
            print(f"Error marking cash counter visit: {e}")

    def create_theft_alert(self, customer_id, cam_id, alert_type, description, zones_visited, zone_count):
        """
        Create a theft prevention alert for customer leaving without visiting cash.
        alert_type: 'left_without_checkout', 'suspicious_movement', etc.
        severity: 'low', 'medium', 'high'
        """
        cursor = self.conn.cursor()
        try:
            # Determine severity based on number of zones
            if zone_count >= 5:
                severity = 'high'
            elif zone_count >= 3:
                severity = 'medium'
            else:
                severity = 'low'
            
            cursor.execute("""
                INSERT INTO theft_alerts 
                (customer_id, cam_id, alert_type, description, zones_visited, zone_count, severity)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (customer_id, cam_id, alert_type, description, zones_visited, zone_count, severity))
            self.conn.commit()
            return cursor.lastrowid
        except Exception as e:
            print(f"Error creating theft alert: {e}")
            return None

    def get_theft_alerts(self, store_id=None, limit=100, status='active'):
        """
        Get recent theft prevention alerts.
        """
        cursor = self.conn.cursor()
        query = """
            SELECT ta.id, ta.customer_id, ta.alert_type, ta.description, ta.zone_count, 
                   ta.alert_time, ta.severity, c.name as cam_name
            FROM theft_alerts ta
            JOIN cameras c ON ta.cam_id = c.id
            WHERE ta.status = ?
        """
        params = [status]
        
        if store_id:
            query += " AND c.store_id = ?"
            params.append(store_id)
        
        query += " ORDER BY ta.alert_time DESC LIMIT ?"
        params.append(limit)
        
        cursor.execute(query, tuple(params))
        rows = cursor.fetchall()
        
        alerts = []
        for r in rows:
            alerts.append({
                "id": r[0],
                "customer_id": r[1],
                "alert_type": r[2],
                "description": r[3],
                "zone_count": r[4],
                "alert_time": r[5],
                "severity": r[6],
                "cam_name": r[7]
            })
        return alerts

    def end_customer_session(self, customer_id, trigger_theft_alert=False):
        """
        End a customer tracking session (customer leaves store).
        """
        cursor = self.conn.cursor()
        try:
            if trigger_theft_alert:
                # Get customer session details for alert
                cursor.execute("""
                    SELECT customer_id, cam_id FROM customer_tracking WHERE customer_id = ?
                """, (customer_id,))
                row = cursor.fetchone()
                if row:
                    # Get all zones visited
                    cursor.execute("""
                        SELECT COUNT(DISTINCT zone_id), GROUP_CONCAT(DISTINCT zone_name, ', ')
                        FROM customer_zone_history
                        WHERE customer_id = ?
                    """, (customer_id,))
                    zone_row = cursor.fetchone()
                    zone_count = zone_row[0] or 0
                    zones_list = zone_row[1] or "Unknown zones"
                    
                    # Create alert
                    self.create_theft_alert(
                        customer_id, 
                        row[1],
                        "left_without_checkout",
                        f"Customer visited {zone_count} zone(s) and left without reaching cash counter",
                        zones_list,
                        zone_count
                    )
            
            # Mark session as ended
            cursor.execute("""
                UPDATE customer_tracking
                SET exit_time = CURRENT_TIMESTAMP, status = 'ended'
                WHERE customer_id = ?
            """, (customer_id,))
            self.conn.commit()
        except Exception as e:
            print(f"Error ending customer session: {e}")
