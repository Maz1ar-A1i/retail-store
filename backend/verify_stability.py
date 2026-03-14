import sqlite3
import os
import sys

def check_db():
    print("Checking Database WAL mode...")
    db_path = "backend/detcount.db"
    if not os.path.exists(db_path):
        # Maybe we are already in backend/
        db_path = "detcount.db"
        if not os.path.exists(db_path):
            print(f"Error: detcount.db not found in root or backend/")
            return False
    
    try:
        conn = sqlite3.connect(db_path)
        res = conn.execute("PRAGMA journal_mode").fetchone()
        print(f"Journal mode: {res[0]}")
        if res[0].lower() != 'wal':
            print("Warning: WAL mode not active!")
        else:
            print("Success: WAL mode is ACTIVE.")
        conn.close()
        return True
    except Exception as e:
        print(f"DB Error: {e}")
        return False

def check_imports():
    print("Checking core library imports...")
    try:
        import cv2
        print(f"OpenCV version: {cv2.__version__}")
        import torch
        print(f"PyTorch version: {torch.__version__}")
        import ultralytics
        print(f"Ultralytics version: {ultralytics.__version__}")
        print("Success: Core imports functional.")
        return True
    except ImportError as e:
        print(f"Import Error: {e}")
        return False

if __name__ == "__main__":
    db_ok = check_db()
    imports_ok = check_imports()
    
    if db_ok and imports_ok:
        print("\nStability Baseline Verified.")
    else:
        print("\nVerification found potential issues.")
        sys.exit(1)
