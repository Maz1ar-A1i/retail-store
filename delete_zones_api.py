import requests

# Use the backend API to get and delete zones
BASE_URL = "http://localhost:8000"

print("=== FETCHING ZONES FOR CAMERA 15 ===\n")

try:
    # Get zones
    response = requests.get(f"{BASE_URL}/cameras/15/zones")
    
    if response.status_code == 200:
        zones = response.json()
        
        print(f"Found {len(zones)} zone(s):\n")
        for i, z in enumerate(zones, 1):
            print(f"{i}. ID: {z['id']}, Name: '{z['name']}', Type: {z['type']}")
        
        if len(zones) > 1:
            print(f"\n⚠️ MULTIPLE ZONES DETECTED - You should only have 1 line!\n")
            print(f"Keeping: '{zones[0]['name']}' (ID: {zones[0]['id']})")
            print(f"\nDeleting extra zones:\n")
            
            for z in zones[1:]:
                print(f"🗑️ Deleting: '{z['name']}' (ID: {z['id']}, Type: {z['type']})")
                del_response = requests.delete(f"{BASE_URL}/cameras/15/zones/{z['id']}")
                
                if del_response.status_code == 200:
                    print(f"   ✅ Deleted successfully!")
                else:
                    print(f"   ❌ Failed: {del_response.status_code} - {del_response.text}")
            
            print("\n✅ Extra zones deleted!")
        else:
            print("\n✅ Only 1 zone exists - perfect!")
            
    else:
        print(f"❌ Failed to fetch zones: {response.status_code}")
        print(response.text)
        
except Exception as e:
    print(f"❌ Error: {e}")

print("\n" + "="*50)
print("🔄 RESTART BACKEND SERVER NOW!")
print("   Press Ctrl+C, then: .\\run_backend.bat")
print("="*50)
