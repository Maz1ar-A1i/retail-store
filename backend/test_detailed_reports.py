import requests
import json

BASE_URL = "http://localhost:8000"

# Test 1: Login
print("[TEST] Logging in...")
try:
    resp = requests.post(f"{BASE_URL}/token", data={
        "username": "mazhatalihe he@gmail.com",
        "password": "Mazhar123"
    })
    if resp.status_code != 200:
        print(f"[FAIL] Login failed: {resp.status_code} - {resp.text}")
        exit(1)
    
    token = resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    print(f"[PASS] Login successful. Token: {token[:20]}...")
except Exception as e:
    print(f"[FAIL] Login error: {e}")
    exit(1)

# Test 2: Counter Report
print("\n[TEST] Downloading Counter Report...")
try:
    resp = requests.get(f"{BASE_URL}/analytics/counter/report", headers=headers)
    print(f"[INFO] Status Code: {resp.status_code}")
    print(f"[INFO] Headers: {dict(resp.headers)}")
    
    if resp.status_code == 200:
        print(f"[PASS] Counter Report downloaded. Size: {len(resp.content)} bytes")
        with open("test_counter_report.xlsx", "wb") as f:
            f.write(resp.content)
        print("[INFO] Saved to test_counter_report.xlsx")
    else:
        print(f"[FAIL] Counter Report failed: {resp.status_code}")
        print(f"[ERROR] Response: {resp.text[:500]}")
except Exception as e:
    print(f"[FAIL] Error: {e}")
    import traceback
    traceback.print_exc()

# Test 3: Inventory Report
print("\n[TEST] Downloading Inventory (Category) Report...")
try:
    resp = requests.get(f"{BASE_URL}/analytics/inventory/report", headers=headers)
    print(f"[INFO] Status Code: {resp.status_code}")
    print(f"[INFO] Headers: {dict(resp.headers)}")
    
    if resp.status_code == 200:
        print(f"[PASS] Inventory Report downloaded. Size: {len(resp.content)} bytes")
        with open("test_inventory_report.xlsx", "wb") as f:
            f.write(resp.content)
        print("[INFO] Saved to test_inventory_report.xlsx")
    else:
        print(f"[FAIL] Inventory Report failed: {resp.status_code}")
        print(f"[ERROR] Response: {resp.text[:500]}")
except Exception as e:
    print(f"[FAIL] Error: {e}")
    import traceback
    traceback.print_exc()

print("\n[DONE] All tests completed.")
