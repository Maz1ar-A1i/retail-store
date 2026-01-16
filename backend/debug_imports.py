import sys
print("Testing imports...", flush=True)
try:
    print("Importing supervision...", flush=True)
    import supervision
    print("Supervision DONE.", flush=True)
    
    print("Importing ultralytics...", flush=True)
    import ultralytics
    print("Ultralytics DONE.", flush=True)
except Exception as e:
    print(f"Error: {e}")
