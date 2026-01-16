import shutil
import os
import sys

# Source: Global User Site-Packages (Verified working in Step 178)
SRC_PATH = r"C:\Users\Mazhar Ali\AppData\Roaming\Python\Python311\site-packages\mediapipe"

# Dest: Venv Site-Packages
DEST_PATH = r"F:\compilation\New folder\Retail store\venv\Lib\site-packages\mediapipe"

print(f"Repairing Mediapipe...")
print(f"Source: {SRC_PATH}")
print(f"Dest: {DEST_PATH}")

if not os.path.exists(SRC_PATH):
    print("ERROR: Source path does not exist!")
    sys.exit(1)

if os.path.exists(DEST_PATH):
    print("Removing corrupted destination...")
    try:
        shutil.rmtree(DEST_PATH)
    except Exception as e:
        print(f"Warning: Failed to fully remove dest: {e}")

print("Copying files (this may take a moment)...")
try:
    shutil.copytree(SRC_PATH, DEST_PATH)
    print("Success! Files copied.")
    
    # Verify
    if os.path.exists(os.path.join(DEST_PATH, "solutions")):
        print("Verification: 'solutions' folder exists.")
    else:
        print("ERROR: 'solutions' folder MISSING after copy!")
        
except Exception as e:
    print(f"ERROR: Copy failed: {e}")
    sys.exit(1)
