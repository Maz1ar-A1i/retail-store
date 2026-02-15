# Check and Delete Unwanted Zones

import sqlite3

# Connect to database
conn = sqlite3.connect('backend/src/retail_store.db')
cursor = conn.cursor()

# List all zones for camera 15
print("=== All Zones for Camera 15 ===")
cursor.execute("""
    SELECT id, name, type, LENGTH(points) as points_length
    FROM zones 
    WHERE camera_id = 15
    ORDER BY id
""")

zones = cursor.fetchall()
for z in zones:
    print(f"Zone ID: {z[0]}")
    print(f"  Name: {z[1]}")
    print(f"  Type: {z[2]}")
    print(f"  Points Length: {z[3]} characters")
    print()

print(f"\nTotal zones found: {len(zones)}")
print("\n" + "="*50)

# Show which zones to keep
print("\nExpected zones:")
print("  - 1x traffic_zone_in (green)")
print("  - 1x traffic_zone_out (red)")
print("\nIf you see more than 2 zones, you need to delete the extra ones.")
print("\nTo delete a zone, run:")
print("  python -c \"import sqlite3; conn = sqlite3.connect('backend/retail_store.db'); conn.execute('DELETE FROM zones WHERE id = <ZONE_ID>'); conn.commit()\"")

conn.close()
