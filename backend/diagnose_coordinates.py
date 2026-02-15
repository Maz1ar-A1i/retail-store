"""
Diagnostic script to understand video frame dimensions and zone coordinate issues
"""
import cv2
import sqlite3
import json

print("=" * 60)
print("ZONE COORDINATE DIAGNOSTIC TOOL")
print("=" * 60)

# 1. Check actual video frame dimensions
print("\n1. CHECKING VIDEO FRAME DIMENSIONS")
print("-" * 60)

cap = cv2.VideoCapture(0)
if cap.isOpened():
    ret, frame = cap.read()
    if ret:
        height, width = frame.shape[:2]
        print(f"✓ Camera 0 frame size: {width}x{height}")
    else:
        print("✗ Failed to read frame from camera 0")
    cap.release()
else:
    print("✗ Could not open camera 0")

# 2. Check database zones
print("\n2. CHECKING DATABASE ZONES")
print("-" * 60)

try:
    conn = sqlite3.connect('detcount.db')
    cursor = conn.cursor()
    
    # Get all zones
    cursor.execute("""
        SELECT z.id, z.camera_id, z.name, z.type, z.points, c.name as cam_name
        FROM zones z
        JOIN cameras c ON z.camera_id = c.id
        ORDER BY z.id DESC
        LIMIT 5
    """)
    
    zones = cursor.fetchall()
    
    if zones:
        print(f"Found {len(zones)} recent zones:\n")
        for zone in zones:
            zone_id, cam_id, name, ztype, points_str, cam_name = zone
            print(f"Zone ID: {zone_id}")
            print(f"  Camera: {cam_name} (ID: {cam_id})")
            print(f"  Name: {name}")
            print(f"  Type: {ztype}")
            
            # Parse points
            try:
                points = json.loads(points_str)
                print(f"  Points: {points}")
                
                # Analyze coordinates
                if points:
                    x_coords = [p[0] for p in points]
                    y_coords = [p[1] for p in points]
                    print(f"  X range: {min(x_coords)} to {max(x_coords)}")
                    print(f"  Y range: {min(y_coords)} to {max(y_coords)}")
                    
                    # Check if coordinates seem reasonable for 1280x720
                    if max(x_coords) > 1280 or max(y_coords) > 720:
                        print(f"  ⚠️  WARNING: Coordinates exceed 1280x720!")
                    
            except Exception as e:
                print(f"  Error parsing points: {e}")
            
            print()
    else:
        print("No zones found in database")
    
    conn.close()
    
except Exception as e:
    print(f"Error accessing database: {e}")

# 3. Check canvas configuration
print("\n3. FRONTEND CANVAS CONFIGURATION")
print("-" * 60)
print("Expected canvas internal size: 1280x720 (from CameraConfig.jsx)")
print("Canvas is displayed via CSS with 'aspect-video' class")
print("Scaling should be: canvas.width / rect.width")

# 4. Recommendations
print("\n4. DIAGNOSTIC SUMMARY")
print("-" * 60)
print("""
To fix the coordinate mismatch:

1. Verify the actual camera feed resolution matches canvas size
2. Check if backend is scaling/transforming coordinates
3. Ensure frontend saves coordinates in the same space backend expects
4. Test by drawing a zone and checking its DB coordinates

Next steps:
- Draw a test zone at a known location (e.g., top-left corner)
- Check the coordinates saved in the database
- Compare with where the green zone appears
- Calculate the offset/scaling factor
""")

print("\n" + "=" * 60)
