import sqlite3

# Connect directly to database
conn = sqlite3.connect('backend/src/retail_store.db')
cursor = conn.cursor()

print("=== ALL ZONES FOR CAMERA 15 ===\n")

# Get all zones
cursor.execute("SELECT id, name, type FROM zones WHERE camera_id = 15")
zones = cursor.fetchall()

for z in zones:
    print(f"ID: {z[0]}, Name: {z[1]}, Type: {z[2]}")

print(f"\nTotal zones: {len(zones)}\n")

# Delete zones that are NOT traffic_zone_in or traffic_zone_out
deleted_count = 0
for z in zones:
    zone_id, zone_name, zone_type = z
    if zone_type not in ['traffic_zone_in', 'traffic_zone_out']:
        print(f"🗑️ Deleting unwanted zone: {zone_name} (Type: {zone_type}, ID: {zone_id})")
        cursor.execute("DELETE FROM zones WHERE id = ?", (zone_id,))
        deleted_count += 1

if deleted_count > 0:
    conn.commit()
    print(f"\n✅ Deleted {deleted_count} unwanted zone(s)")
else:
    print("✅ No unwanted zones found - only IN and OUT zones exist")

# Show final list
print("\n=== FINAL ZONE LIST ===\n")
cursor.execute("SELECT id, name, type FROM zones WHERE camera_id = 15")
final_zones = cursor.fetchall()

for z in final_zones:
    print(f"✓ ID: {z[0]}, Name: {z[1]}, Type: {z[2]}")

print(f"\nTotal zones remaining: {len(final_zones)}")

conn.close()
