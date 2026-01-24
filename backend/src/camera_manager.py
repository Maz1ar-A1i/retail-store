import cv2
import threading
import time
from src.utils import supervision_stub as sv
from src.database import DatabaseManager
import datetime
from src import config
from src.video_stream import WebcamVideoStream

try:
    from ultralytics import YOLO
except Exception as e:
    print(f"Failed to import YOLO: {e}")

# Modules
from src.modules.traffic import TrafficMonitor
from src.modules.sales import SalesMonitor
from src.modules.inventory import InventoryMonitor
from src.modules.security import SecurityMonitor
from src.modules.employee import EmployeeMonitor

class CameraSetup:
    """
    Manages a single camera feed and its analytics modules.
    """
    def __init__(self, cam_id, name, source, model, features="", zones=[], store_id=None):
        self.cam_id = cam_id
        self.name = name
        self.source = source # kept as string/int from DB
        self.model = model
        self.features = features.split(',') if features else []
        self.zones = zones # List of dicts {name, type, points}
        self.store_id = store_id
        
        self.stream = None # The WebcamVideoStream instance
        self.frame = None
        self.is_running = False
        self.stats = {}
        self.alerts = []
        self.lock = threading.Lock()
        
        # Initialize Analytics Modules
        self.db = DatabaseManager() 
        
        self.module_traffic = TrafficMonitor(self.db, self.zones)
        self.module_sales = SalesMonitor(self.db, self.zones)
        self.module_inventory = InventoryMonitor(self.db, self.zones)
        self.module_security = SecurityMonitor(self.db, self.zones)
        self.module_employee = EmployeeMonitor(self.db)
    
    def start(self):
        if self.is_running: return
        self.is_running = True
        
        # Start the video stream thread
        self.stream = WebcamVideoStream(self.source).start()
        
        # Start the analytics processing thread
        self.thread = threading.Thread(target=self.process_loop, daemon=True)
        self.thread.start()
        print(f"[CameraManager] Started Camera {self.cam_id}: {self.name} with features {self.features}")

    def stop(self):
        self.is_running = False
        if self.stream:
             self.stream.stop()
        print(f"[CameraManager] Stopped Camera {self.cam_id}: {self.name}")

    def process_loop(self):
        while self.is_running:
            if self.stream.stopped:
                break

            grabbed, frame = self.stream.read()
            if not grabbed or frame is None:
                time.sleep(0.01)
                continue

            # --- Analytics Pipeline ---
            # 1. Tracking (Always run tracking if any feature needs detections)
            # Most modules need detections.
            results = self.model.track(frame, persist=True, verbose=False, conf=0.3)[0]
            detections = sv.Detections.from_ultralytics(results)
            if detections.tracker_id is None:
                detections.tracker_id = []

            # Extract Phone Detections
            phone_detections = []
            if 'employee' in self.features:
                if hasattr(detections, 'class_id') and detections.class_id is not None:
                    for i, cls_id in enumerate(detections.class_id):
                        if cls_id == 67: # Cell phone
                            xyxy = detections.xyxy[i]
                            conf = detections.confidence[i]
                            phone_detections.append([*xyxy, conf])

            # 2. Update Modules (Conditional)
            t_stats = (0, 0)
            s_stats = {}
            i_stats = {}
            sec_stats = {}
            emp_stats = {}
            
            annotated_frame = frame.copy()

            if 'traffic' in self.features:
                t_stats = self.module_traffic.update(detections)
                annotated_frame = self.module_traffic.annotate(annotated_frame)
            
            if 'sales' in self.features:
                s_stats = self.module_sales.update(detections)
                annotated_frame = self.module_sales.annotate(annotated_frame)

            if 'inventory' in self.features:
                i_stats = self.module_inventory.update(detections)
                annotated_frame = self.module_inventory.annotate(annotated_frame)

            if 'security' in self.features:
                sec_stats = self.module_security.update(detections)
                annotated_frame = self.module_security.annotate(annotated_frame)

            if 'employee' in self.features:
                emp_stats = self.module_employee.update(frame, detections, phone_detections)
            
            # 4. Update State
            with self.lock:
                self.frame = annotated_frame
                self.stats = {
                    "traffic": {"in": t_stats[0], "out": t_stats[1]},
                    "sales": s_stats,
                    "inventory": i_stats,
                    "security": sec_stats,
                    "employee": emp_stats
                }
                
                # Alerts
                new_alerts = sec_stats.get('alerts', []) + emp_stats.get('alerts', [])
                for a in new_alerts:
                    self.alerts.insert(0, {"msg": a, "time": time.strftime("%H:%M:%S"), "cam_id": self.cam_id})
                self.alerts = self.alerts[:20]
            
            # Limit FPS of analytics to avoid burning CPU
            # processing usually takes time, but if fast, sleep a bit
            # time.sleep(0.01)

class CameraManager:
    def __init__(self):
        print("[CameraManager] Initializing...")
        self.cameras = {} # id -> CameraSetup
        self.db = DatabaseManager()
        
        # Load Model ONCE
        print("[CameraManager] Loading YOLO Model...")
        try:
            self.model = YOLO(config.MODEL_PATH)
        except Exception as e:
             print(f"[ERROR] Model load failed: {e}")
             self.model = None

        # Start Scheduler Thread
        self.scheduler_thread = threading.Thread(target=self.run_scheduler, daemon=True)
        self.scheduler_thread.start()

    def load_cameras_from_db(self):
        """
        Syncs running cameras with DB state.
        This is called on startup.
        """
        db_cams = self.db.get_cameras()
        
        for cam_data in db_cams:
            cam_id = cam_data['id']
            # Only start if marked is_active
            if cam_data['is_active']:
                self.start_camera(cam_id)

    def add_camera(self, name, source, type="rtsp", features="", store_id=None, start_time=None, end_time=None, is_continuous=True):
        new_id = self.db.add_camera(name, source, type, features, store_id, start_time, end_time, is_continuous)
        # Auto-start so user can configure zones immediately
        self.start_camera(new_id)
        return new_id

    def start_camera(self, cam_id):
        if cam_id in self.cameras and self.cameras[cam_id].is_running:
            return # Already running
            
        cam_data = self.db.get_camera(cam_id)
        if not cam_data:
            print(f"[Box] Camera {cam_id} not found in DB.")
            return

        print(f"[CameraManager] Starting Camera {cam_id}...")
        
        # Load Zones
        zones = self.db.get_zones(cam_id)
        
        setup = CameraSetup(
            cam_id=cam_id, 
            name=cam_data['name'], 
            source=cam_data['source'], 
            model=self.model, 
            features=cam_data.get('features', ''),
            zones=zones,
            store_id=cam_data.get('store_id')
        )
        self.cameras[cam_id] = setup
        setup.start()
        self.db.update_camera_status(cam_id, True)

    def stop_camera(self, cam_id):
        if cam_id in self.cameras:
            self.cameras[cam_id].stop()
            del self.cameras[cam_id]
            self.db.update_camera_status(cam_id, False)

    def delete_camera(self, cam_id):
        self.stop_camera(cam_id)
        self.db.delete_camera(cam_id)

    def run_scheduler(self):
        """
        Background thread to manage camera start/stops based on schedule.
        """
        print("[CameraManager] Scheduler started.")
        while True:
            time.sleep(30) # Check every 30s
            try:
                # Reload camera configs to get latest schedule
                db_cams = self.db.get_cameras()
                
                current_time = datetime.datetime.now().time()
                
                for cam_data in db_cams:
                    cam_id = cam_data['id']
                    
                    # If camera deleted but still in DB list (race condition), skip
                    
                    # 1. Continuous Mode
                    if cam_data.get('is_continuous'):
                        # Should be running
                        if cam_id not in self.cameras or not self.cameras[cam_id].is_running:
                            print(f"[Scheduler] Auto-starting continuous camera {cam_id}")
                            self.start_camera(cam_id)
                        continue
                        
                    # 2. Scheduled Mode
                    start_str = cam_data.get('start_time')
                    end_str = cam_data.get('end_time')
                    
                    if not start_str or not end_str:
                         continue # Incomplete schedule, ignore
                         
                    try:
                        start_time = datetime.datetime.strptime(start_str, "%H:%M").time()
                        end_time = datetime.datetime.strptime(end_str, "%H:%M").time()
                        
                        # Logic: Start if within range, Stop if outside
                        # Handle overnight schedule (End < Start)
                        should_run = False
                        if start_time < end_time:
                            should_run = start_time <= current_time <= end_time
                        else: # Overnight
                            should_run = start_time <= current_time or current_time <= end_time
                            
                        if should_run:
                            if cam_id not in self.cameras or not self.cameras[cam_id].is_running:
                                print(f"[Scheduler] Schedule Match: Starting camera {cam_id}")
                                self.start_camera(cam_id)
                        else:
                            if cam_id in self.cameras and self.cameras[cam_id].is_running:
                                print(f"[Scheduler] Schedule End: Stopping camera {cam_id}")
                                self.stop_camera(cam_id)
                                
                    except ValueError:
                        print(f"[Scheduler] Invalid time format for camera {cam_id}")
                        
            except Exception as e:
                print(f"[Scheduler] Error: {e}")

    def get_all_stats(self, store_id=None):
        """
        Aggregates stats from all cameras, optionally filtered by store_id.
        """
        agg_stats = {
            "traffic": {"in": 0, "out": 0},
            "sales": {"queue_length": 0, "avg_wait_sec": 0, "cash_visits": 0},
            "inventory": {},
            "security": {"alerts": []},
            "employee": {"alerts": [], "states": {}}
        }
        
        total_wait = 0
        queue_count_sum = 0
        
        for cam in self.cameras.values():
            # Filter by store_id if provided
            if store_id is not None and cam.store_id != store_id:
                continue

            with cam.lock:
                s = cam.stats
                if not s: continue
                
                # Traffic
                agg_stats["traffic"]["in"] += s.get("traffic", {}).get("in", 0)
                agg_stats["traffic"]["out"] += s.get("traffic", {}).get("out", 0)
                
                # Sales
                sales = s.get("sales", {})
                agg_stats["sales"]["cash_visits"] += sales.get("cash_visits", 0)
                q_len = sales.get("queue_length", 0)
                agg_stats["sales"]["queue_length"] += q_len
                if q_len > 0:
                    total_wait += sales.get("avg_wait_sec", 0) * q_len
                    queue_count_sum += q_len
                
                # Inventory
                inv = s.get("inventory", {})
                for k, v in inv.items():
                    if k not in agg_stats["inventory"]:
                        agg_stats["inventory"][k] = {"current": 0, "engagement_score": 0}
                    agg_stats["inventory"][k]["current"] += v.get("current", 0)
                    agg_stats["inventory"][k]["engagement_score"] += v.get("engagement_score", 0)
                
                # Alerts
                agg_stats["security"]["alerts"].extend(cam.alerts)
                
                # Employee
                emp = s.get("employee", {})
                agg_stats["employee"]["states"].update(emp.get("states", {}))
                agg_stats["employee"]["alerts"].extend(emp.get("alerts", []))

        # Avg Wait calc
        if queue_count_sum > 0:
            agg_stats["sales"]["avg_wait_sec"] = round(total_wait / queue_count_sum, 1)

        return agg_stats

    def get_latest_alerts(self, store_id=None):
        all_alerts = []
        for cam in self.cameras.values():
            # Filter by store_id
            if store_id is not None and cam.store_id != store_id:
                continue
                
            with cam.lock:
                for a in cam.alerts:
                     a_copy = a.copy()
                     a_copy['cam_name'] = cam.name
                     all_alerts.append(a_copy)
        
        all_alerts.sort(key=lambda x: x['time'], reverse=True)
        return all_alerts[:20]

    def get_frame(self, cam_id):
        if cam_id in self.cameras:
            with self.cameras[cam_id].lock:
                return self.cameras[cam_id].frame
        return None
