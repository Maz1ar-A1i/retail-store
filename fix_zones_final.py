import sqlite3

# Use the CORRECT database file
db_path = 'backend/src/detcount.db'
conn = sqlite3.connect(db_path)
cursor = conn.cursor()

print("=== ZONES FOR CAMERA 15 ===\n")
cursor.execute("SELECT id, name, type FROM zones WHERE camera_id = 15 ORDER BY id")
zones = cursor.fetchall()

for i, z in enumerate(zones, 1):
    print(f"{i}. Zone ID: {z[0]}, Name: '{z[1]}', Type: {z[2]}")

print(f"\nTotal: {len(zones)} zones\n")

if len(zones) > 1:
    print("⚠️ MULTIPLE ZONES DETECTED!\n")
    print("Your yellow line (the one you created) should be the ONLY zone.")
    print("Deleting ALL extra zones...\n")
    
    # Keep only the FIRST zone (your yellow line)
    keep_zone = zones[0]
    print(f"✓ KEEPING: '{keep_zone[1]}' (ID: {keep_zone[0]}, Type: {keep_zone[2]})\n")
    
    deleted_count = 0
    for z in zones[1:]:
        print(f"🗑️ DELETING: '{z[1]}' (ID: {z[0]}, Type: {z[2]})")
        cursor.execute("DELETE FROM zones WHERE id = ?", (z[0],))
        deleted_count += 1
    
    conn.commit()
    print(f"\n✅ Deleted {deleted_count} extra zone(s)!\n")
elif len(zones) == 1:
    print("✅ Perfect! Only 1 zone exists (your yellow line)\n")
else:
    print("⚠️ No zones found for camera 15\n")

# Show final result
print("=== FINAL ZONES ===\n")
cursor.execute("SELECT id, name, type FROM zones WHERE camera_id = 15")
final = cursor.fetchall()

if final:
    for z in final:
        print(f"✓ '{z[1]}' (Type: {z[2]}, ID: {z[0]})")
    print(f"\nTotal: {len(final)} zone(s)")
else:
    print("No zones remaining")

conn.close()

print("\n" + "="*50)
print("🔄 RESTART YOUR BACKEND SERVER NOW!")
print("   Press Ctrl+C in backend terminal, then run:")
print("   .\\run_backend.bat")
print("="*50)
