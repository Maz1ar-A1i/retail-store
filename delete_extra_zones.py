import sys
sys.path.insert(0, 'backend/src')
from database import DatabaseManager

db = DatabaseManager()

print("=== ALL ZONES FOR CAMERA 15 ===\n")
zones = db.get_zones(15)

for i, z in enumerate(zones, 1):
    print(f"{i}. Zone ID: {z['id']}")
    print(f"   Name: {z['name']}")
    print(f"   Type: {z['type']}")
    print()

print(f"Total zones: {len(zones)}\n")

if len(zones) > 2:
    print("⚠️ WARNING: More than 2 zones detected!")
    print("\nExpected zones:")
    print("  - 1x traffic_zone_in")
    print("  - 1x traffic_zone_out")
    print("\nExtra zones will be deleted...")
    
    # Find and delete extra zones
    for z in zones:
        if z['type'] not in ['traffic_zone_in', 'traffic_zone_out']:
            print(f"\n🗑️ Deleting zone: {z['name']} (Type: {z['type']}, ID: {z['id']})")
            db.delete_zone(z['id'])
            print("✅ Deleted!")

print("\n=== FINAL ZONE LIST ===\n")
zones_after = db.get_zones(15)
for z in zones_after:
    print(f"✓ {z['name']} ({z['type']})")

print(f"\nTotal zones remaining: {len(zones_after)}")
