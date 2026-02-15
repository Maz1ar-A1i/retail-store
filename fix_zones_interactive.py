import sqlite3
import os

# Try both possible database locations
db_paths = [
    'backend/retail_store.db',
    'backend/src/retail_store.db'
]

db_path = None
for path in db_paths:
    if os.path.exists(path):
        db_path = path
        print(f"✓ Found database at: {path}\n")
        break

if not db_path:
    print("❌ Database not found!")
    exit(1)

conn = sqlite3.connect(db_path)
cursor = conn.cursor()

print("=== ALL ZONES FOR CAMERA 15 ===\n")
cursor.execute("SELECT id, name, type FROM zones WHERE camera_id = 15 ORDER BY id")
zones = cursor.fetchall()

for z in zones:
    print(f"Zone ID: {z[0]}")
    print(f"  Name: '{z[1]}'")
    print(f"  Type: {z[2]}")
    print()

print(f"Total zones: {len(zones)}\n")

# You should only have 1 traffic_line zone
traffic_lines = [z for z in zones if z[2] == 'traffic_line']
other_zones = [z for z in zones if z[2] != 'traffic_line']

print(f"Traffic lines: {len(traffic_lines)}")
print(f"Other zones: {len(other_zones)}\n")

if len(zones) > 1:
    print("⚠️ MULTIPLE ZONES DETECTED - You should only have 1 line!\n")
    print("Which zones to delete? (Enter zone IDs separated by commas, or 'all' to delete all except first traffic_line)")
    print("Example: 23,24  or  all")
    
    choice = input("\nYour choice: ").strip()
    
    if choice.lower() == 'all':
        # Keep only the first traffic_line, delete everything else
        if traffic_lines:
            keep_id = traffic_lines[0][0]
            for z in zones:
                if z[0] != keep_id:
                    print(f"🗑️ Deleting: {z[1]} (ID: {z[0]}, Type: {z[2]})")
                    cursor.execute("DELETE FROM zones WHERE id = ?", (z[0],))
        else:
            print("No traffic_line found to keep!")
    else:
        # Delete specific IDs
        ids_to_delete = [int(x.strip()) for x in choice.split(',')]
        for zone_id in ids_to_delete:
            zone = next((z for z in zones if z[0] == zone_id), None)
            if zone:
                print(f"🗑️ Deleting: {zone[1]} (ID: {zone[0]}, Type: {zone[2]})")
                cursor.execute("DELETE FROM zones WHERE id = ?", (zone_id,))
    
    conn.commit()
    print("\n✅ Zones deleted!")

# Show final list
print("\n=== FINAL ZONES ===\n")
cursor.execute("SELECT id, name, type FROM zones WHERE camera_id = 15")
final = cursor.fetchall()
for z in final:
    print(f"✓ {z[1]} (Type: {z[2]}, ID: {z[0]})")

print(f"\nRemaining: {len(final)} zone(s)")
conn.close()
