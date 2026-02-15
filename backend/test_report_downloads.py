
import requests
import json
import sys

BASE_URL = "http://localhost:8000"

def test_reports():
    # 1. Login
    print("[TEST] Logging in...")
    try:
        resp = requests.post(f"{BASE_URL}/token", data={"username": "admin", "password": "admin123"})
        if resp.status_code != 200:
            print(f"[FAIL] Login failed: {resp.text}")
            return
        token = resp.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        print("[PASS] Login successful.")
    except Exception as e:
        print(f"[FAIL] Connection refused or error: {e}")
        return

    # 2. Test Counter Report
    print("\n[TEST] Downloading Counter Report...")
    try:
        resp = requests.get(f"{BASE_URL}/analytics/counter/report", headers=headers)
        if resp.status_code == 200:
            print(f"[PASS] Counter Report downloaded. Size: {len(resp.content)} bytes")
            if len(resp.content) > 0:
                print("       Header bytes:", resp.content[:20])
        else:
            print(f"[FAIL] Counter Report failed: {resp.status_code}")
            print("       Response:", resp.text[:500])
    except Exception as e:
        print(f"[FAIL] Error: {e}")

    # 3. Test Inventory Report
    print("\n[TEST] Downloading Inventory (Category) Report...")
    try:
        resp = requests.get(f"{BASE_URL}/analytics/inventory/report", headers=headers)
        if resp.status_code == 200:
            print(f"[PASS] Inventory Report downloaded. Size: {len(resp.content)} bytes")
            if len(resp.content) > 0:
                print("       Header bytes:", resp.content[:20])
        else:
            print(f"[FAIL] Inventory Report failed: {resp.status_code}")
            print("       Response:", resp.text[:500])
    except Exception as e:
        print(f"[FAIL] Error: {e}")

if __name__ == "__main__":
    test_reports()
