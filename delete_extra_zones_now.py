import sqlite3

# Use the correct database path
db_path = 'backend/src/retail_store.db'
conn = sqlite3.connect(db_path)
cursor = conn.cursor()

print("=== ZONES FOR CAMERA 15 ===\n")
cursor.execute("SELECT id, name, type FROM zones WHERE camera_id = 15 ORDER BY id")
zones = cursor.fetchall()

for z in zones:
    print(f"Zone ID: {z[0]}, Name: '{z[1]}', Type: {z[2]}")

print(f"\nTotal: {len(zones)} zones\n")

if len(zones) > 1:
    print("⚠️ DELETING EXTRA ZONES - Keeping only the FIRST zone\n")
    
    # Keep the first zone (your yellow line), delete all others
    keep_zone = zones[0]
    print(f"✓ KEEPING: {keep_zone[1]} (ID: {keep_zone[0]}, Type: {keep_zone[2]})\n")
    
    for z in zones[1:]:
        print(f"🗑️ DELETING: {z[1]} (ID: {z[0]}, Type: {z[2]})")
        cursor.execute("DELETE FROM zones WHERE id = ?", (z[0],))
    
    conn.commit()
    print("\n✅ Extra zones deleted!\n")
else:
    print("✅ Only 1 zone exists - no action needed\n")

# Show final result
print("=== FINAL ZONES ===\n")
cursor.execute("SELECT id, name, type FROM zones WHERE camera_id = 15")
final = cursor.fetchall()
for z in final:
    print(f"✓ {z[1]} (Type: {z[2]}, ID: {z[0]})")

print(f"\nTotal: {len(final)} zone(s)")
conn.close()

print("\n🔄 Now restart your backend server to see the changes!")
