import requests
import time

BASE_URL = "http://localhost:8000"

def test_delete():
    # 1. Add a dummy camera
    print("Adding dummy camera...")
    payload = {
        "name": "DeleteTestCam",
        "source": "0",
        "type": "webcam",
        "features": [],
        "store_id": 1, # Assuming store 1 exists or is created
        "is_continuous": True
    }
    
    # We need to login to get token
    # Assuming default admin exists
    token_res = requests.post(f"{BASE_URL}/token", data={"username": "admin", "password": "admin123"})
    if not token_res.ok:
        print("Login failed. Cannot proceed.")
        print(token_res.text)
        return

    token = token_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    res = requests.post(f"{BASE_URL}/cameras", json=payload, headers=headers)
    if not res.ok:
        print(f"Failed to add camera: {res.text}")
        return
    
    cam_id = res.json()["id"]
    print(f"Camera added with ID: {cam_id}")
    
    time.sleep(2) # Let it start
    
    # 2. Try to delete it
    print(f"Deleting camera {cam_id}...")
    del_res = requests.delete(f"{BASE_URL}/cameras/{cam_id}", headers=headers)
    
    if del_res.ok:
        print("Delete request successful.")
    else:
        print(f"Delete request failed: {del_res.status_code} - {del_res.text}")

    # 3. Verify it's gone
    get_res = requests.get(f"{BASE_URL}/cameras", headers=headers)
    cams = get_res.json()
    found = any(c['id'] == cam_id for c in cams)
    
    if found:
        print("FAIL: Camera still exists in list after delete.")
    else:
        print("SUCCESS: Camera successfully removed.")

if __name__ == "__main__":
    test_delete()
