import sys
print("Starting imports...")
try:
    print("Importing config...")
    from src import config
    print("Importing database...")
    from src.database import DatabaseManager
    print("Importing security...")
    from src.modules.security import SecurityMonitor
    print("Importing camera_manager...")
    from src.camera_manager import CameraManager
    print("Importing server...")
    import src.server
    print("Imports done.")
except Exception as e:
    print(f"Error: {e}")
    import traceback
    traceback.print_exc()
