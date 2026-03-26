import cv2
from ultralytics import YOLO
import supervision as sv
import time
from tabulate import tabulate

# Core
from src import config
from src.database import DatabaseManager

# Modules
from src.modules.traffic import TrafficMonitor
from src.modules.sales import SalesMonitor
from src.modules.inventory import PlacedBasePresenceMonitor
from src.modules.security import SecurityMonitor
from src.modules.employee import EmployeeMonitor
from src.modules.reporting import ReportingMonitor
from src.modules.theft_prevention import TheftPreventionMonitor

def main():
    print("[DetCount] Initializing System...")
    
    # 1. Setup
    db = DatabaseManager()
    
    # 2. Load Model
    print("[DetCount] Loading YOLO Model... (First time setup may download model)")
    try:
        model = YOLO(config.MODEL_PATH)
    except Exception as e:
        print(f"[ERROR] Failed to load YOLO model: {e}")
        return
    
    # 3. Initialize Modules
    print("[DetCount] Initializing Analytics Modules...")
    module_traffic = TrafficMonitor(db)
    module_sales = SalesMonitor(db)
    module_inventory = PlacedBasePresenceMonitor(db)
    module_security = SecurityMonitor(db)
    module_employee = EmployeeMonitor(db)
    module_reporting = ReportingMonitor(db)
    module_theft = TheftPreventionMonitor(db, cam_id=0)
    
    # 4. Video Input
    print("[DetCount] Starting Video Stream...")
    cap = cv2.VideoCapture(0) # Default to webcam
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, config.FRAME_WIDTH)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, config.FRAME_HEIGHT)

    if not cap.isOpened():
        print("Error: Webcam not found. Please check your camera connection.")
        return

    print("[DetCount] Running! Press 'q' to exit.")

    while True:
        ret, frame = cap.read()
        if not ret:
            print("Warning: Failed to read frame from camera.")
            break

        # A. Tracking
        results = model.track(frame, persist=True, verbose=False, conf=0.3)[0]
        detections = sv.Detections.from_ultralytics(results)
        if detections.tracker_id is None:
            # Handle case where tracker_id is None by creating dummy IDs
            import numpy as np
            detections.tracker_id = np.full(len(detections), -1, dtype=int)
            
        # Extract specific classes (Phone - ID 67 in COCO)
        # Note: 'detections' from ultralytics usually contains all classes unless filtered.
        # We need raw boxes for phones.
        # Let's filter manually if class_id available.
        phone_detections = []
        if hasattr(detections, 'class_id') and detections.class_id is not None:
             # Find indices where class_id == 67
             for i, cls_id in enumerate(detections.class_id):
                 if cls_id == 67:
                     xyxy = detections.xyxy[i]
                     conf = detections.confidence[i]
                     phone_detections.append([*xyxy, conf])

        # B. Update Modules
        traffic_stats = module_traffic.update(detections) # (in, out)
        sales_stats = module_sales.update(detections)
        inv_stats = module_inventory.update(detections)
        sec_stats = module_security.update(detections)
        theft_stats = module_theft.update(detections)
        
        # Employee Monitor (needs frame for MediaPipe)
        emp_stats = module_employee.update(frame, detections, phone_detections)
        
        # Reporting (Periodically)
        # module_reporting.generate_daily_report() # Call on demand or schedule

        # C. Annotate
        frame = module_traffic.annotate(frame)
        frame = module_sales.annotate(frame)
        frame = module_inventory.annotate(frame)
        frame = module_security.annotate(frame)
        # frame = module_employee.annotate(frame) # If implemented

        # D. Dashboard / Overlay
        # Prepare Data table
        
        # Traffic
        dashboard = [
            ["Visitors In", traffic_stats[0]],
            ["Visitors Out", traffic_stats[1]],
            ["Customers Queue", sales_stats['queue_length']],
            ["Avg Wait", f"{sales_stats['avg_wait_sec']}s"],
            ["Counter Visits", sales_stats['cash_visits']]
        ]
        
        # Display Text
        y_offset = 30
        cv2.putText(frame, "DetCount Analytics", (10, y_offset), cv2.FONT_HERSHEY_SIMPLEX, 0.8, config.COLORS['text'], 2)
        y_offset += 25
        
        for label, val in dashboard:
            text = f"{label}: {val}"
            cv2.putText(frame, text, (10, y_offset), cv2.FONT_HERSHEY_SIMPLEX, 0.6, config.COLORS['text'], 2)
            y_offset += 25
            
        # Alerts
        all_alerts = sec_stats['alerts'] + emp_stats['alerts'] + theft_stats['alerts']
        if all_alerts:
            for alert in all_alerts:
                cv2.putText(frame, alert, (10, y_offset), cv2.FONT_HERSHEY_SIMPLEX, 0.7, config.COLORS['alert'], 2)
                y_offset += 30

        cv2.imshow("DetCount Retail Analytics", frame)

        if cv2.waitKey(1) & 0xFF == ord('q'):
            break

    cap.release()
    cv2.destroyAllWindows()
    db.close()

if __name__ == "__main__":
    main()
