"""
Script to check the actual frame dimensions being used by the backend
"""
import cv2
import sys

# Try to get frame dimensions from camera 0
cap = cv2.VideoCapture(0)

if not cap.isOpened():
    print("ERROR: Cannot open camera 0 (might be in use by backend)")
    print("Please stop the backend temporarily and run this script again")
    sys.exit(1)

ret, frame = cap.read()

if ret and frame is not None:
    height, width = frame.shape[:2]
    print(f"\n{'='*60}")
    print(f"ACTUAL CAMERA FRAME DIMENSIONS")
    print(f"{'='*60}")
    print(f"Width:  {width}px")
    print(f"Height: {height}px")
    print(f"Aspect: {width/height:.2f}")
    print(f"{'='*60}\n")
    
    print("COMPARISON:")
    print(f"  Canvas assumes: 1280x720")
    print(f"  Actual camera:  {width}x{height}")
    
    if width != 1280 or height != 720:
        print(f"\n⚠️  MISMATCH DETECTED!")
        print(f"  Scale X factor: {width/1280:.3f}")
        print(f"  Scale Y factor: {height/720:.3f}")
        print(f"\n  This is likely the root cause of the coordinate shift!")
    else:
        print(f"\n✓ Dimensions match - issue must be elsewhere")
        
else:
    print("ERROR: Failed to read frame from camera")

cap.release()
