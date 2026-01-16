import sys
print(f"Python: {sys.version}")
try:
    import cv2
    print("OpenCV: Installed")
except ImportError:
    print("OpenCV: Missing")

try:
    import pandas
    print("Pandas: Installed")
except ImportError:
    print("Pandas: Missing")

try:
    import supervision
    print("Supervision: Installed")
except ImportError:
    print("Supervision: Missing")

try:
    import ultralytics
    print("Ultralytics: Installed")
except ImportError:
    print("Ultralytics: Missing")
