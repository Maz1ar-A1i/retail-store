import requests
import time
import sys
import os

# Adjust path to import src
sys.path.append(os.getcwd())
from src.database import DatabaseManager
from src.auth import get_password_hash

# Configuration
API_URL = "http://localhost:8000"
TEST_USER = "report_tester"
TEST_PASS = "pass123"
TEST_STORE = "ReportTestStore"

def setup_db():
    db = DatabaseManager()
    
    # 1. Create User
    u = db.get_user_by_username(TEST_USER)
    if u:
        user_id = u['id']
    else:
        user_id = db.create_user(TEST_USER, get_password_hash(TEST_PASS), "store_user")
        
    # 2. Create Store
    cursor = db.conn.cursor()
    cursor.execute("SELECT id FROM stores WHERE name=?", (TEST_STORE,))
    row = cursor.fetchone()
    
    if row:
         store_id = row[0]
    else:
         store_id = db.create_store(TEST_STORE, user_id)

    cursor.execute("UPDATE users SET store_id=? WHERE id=?", (store_id, user_id))
    db.conn.commit()
    db.close()
    return user_id, store_id

def login():
    session = requests.Session()
    response = session.post(f"{API_URL}/token", data={"username": TEST_USER, "password": TEST_PASS})
    if response.status_code == 200:
        token = response.json()["access_token"]
        session.headers.update({"Authorization": f"Bearer {token}"})
        return session
    else:
        print(f"[Fail] Login Failed: {response.text}")
        return None

def test_reports(session):
    endpoints = [
        ("/analytics/counter/report", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
        ("/analytics/inventory/report", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    ]
    
    for url_suffix, expected_type in endpoints:
        url = f"{API_URL}{url_suffix}"
        print(f"Testing {url}...")
        res = session.get(url)
        
        if res.status_code == 200:
            ctype = res.headers.get("Content-Type")
            if expected_type in ctype:
                print(f"[Pass] {url_suffix} returned correct content type.")
                # Verify it's a valid zip (xlsx is zip)
                if res.content.startswith(b'PK'):
                     print("[Pass] File has valid ZIP header (XLSX).")
                else:
                     print("[Fail] File does not look like XLSX (No PK header).")
            else:
                print(f"[Fail] Wrong Content-Type: {ctype}")
        else:
            print(f"[Fail] Request failed: {res.status_code}")

if __name__ == "__main__":
    try:
        setup_db()
        session = login()
        if session:
            test_reports(session)
    except Exception as e:
        print(f"Error: {e}")
