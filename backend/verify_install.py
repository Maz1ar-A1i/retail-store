import sys
print("Verifying imports...")
try:
    import cv2
    print("cv2: OK")
    import ultralytics
    print("ultralytics: OK")
    import supervision
    print("supervision: OK")
    import mediapipe
    print("mediapipe: OK")
    from src.modules.employee import EmployeeMonitor
    print("EmployeeMonitor: OK")
    from src.modules.reporting import ReportingMonitor
    print("ReportingMonitor: OK")
    print("\nSUCCESS: All dependencies installed and modules importable.")
except Exception as e:
    print(f"\nERROR: Verification failed: {e}")
    sys.exit(1)
