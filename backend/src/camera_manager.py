import cv2
import threading
import time
import numpy as np
from src.utils import supervision_stub as sv
from src.database import DatabaseManager
import datetime
from src import config
from src.video_stream import WebcamVideoStream

# YOLO will be imported lazily when CameraManager is initialized
YOLO = None

# Modules
from src.modules.traffic import TrafficMonitor
from src.modules.sales import SalesMonitor
from src.modules.inventory import InventoryMonitor
from src.modules.security import SecurityMonitor
from src.modules.employee import EmployeeMonitor
from src.modules.occupancy import OccupancyMonitor

class CameraSetup:
    """
    Manages a single camera feed and its analytics modules.
    Decoupled Architecture:
    - Video Thread (WebcamVideoStream): Grabs frames at max FPS.
    - Analytics Thread (process_loop): Processes frames as fast as possible (or capped).
    - Display/API: Gets latest frame + latest stats immediately (non-blocking).
    """
    def __init__(self, cam_id, name, source, model, features="", zones=[], store_id=None, db_manager=None):
        self.cam_id = cam_id
        self.name = name
        self.source = source # kept as string/int from DB
        self.model = model
        self.features = features.split(',') if features else []
        self.zones = zones # List of dicts {name, type, points}
        self.store_id = store_id
        
        self.stream = None # The WebcamVideoStream instance
        self.is_running = False
        
        # State Protection
        self.lock = threading.Lock()
        self.latest_frame = None
        self.latest_results = None # Store latest detection results/annotations here
        
        self.stats = {}
        self.alerts = []
        
        # Use shared DatabaseManager to avoid locking issues
        self.db = db_manager if db_manager else DatabaseManager()
        
        self.module_traffic = TrafficMonitor(self.db, self.zones, self.cam_id, model=self.model)
        self.module_sales = SalesMonitor(self.db, self.zones, self.cam_id)
        self.module_inventory = InventoryMonitor(self.db, self.zones)
        self.module_security = SecurityMonitor(self.db, self.zones)
        self.module_employee = EmployeeMonitor(self.db)
        self.module_occupancy = OccupancyMonitor(self.db, self.zones)
    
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
        # Wait for thread? Usually daemon threads die, but for proper cleanup:
        if hasattr(self, 'thread') and self.thread.is_alive():
             self.thread.join(timeout=2.0)
        print(f"[CameraManager] Stopped Camera {self.cam_id}: {self.name}")

    def get_display_frame(self):
        """
        Composites the latest available frame with the latest available annotations.
        This runs on the API/Video thread, so it must be fast.
        """
        # 1. Get latest raw frame
        if not self.stream: return None
        
        # Priority: Return Annotated Frame if available (Visibility)
        with self.lock:
             if hasattr(self, 'annotated_frame') and self.annotated_frame is not None:
                 return self.annotated_frame
                 
        # Fallback: Raw frame
        ret, frame = self.stream.read()
        if not ret or frame is None: return None
        return frame

    def process_loop(self):
        # Log frame size on first iteration to verify resize
        first_frame = True
        
        while self.is_running:
            # Throttle Analysis to ~10 FPS to save CPU
            time.sleep(0.1)
            
            if self.stream.stopped:
                break

            # Get latest frame for analysis
            grabbed, frame = self.stream.read()
            if not grabbed or frame is None:
                continue
            
            # Debug: Log frame size once to verify 1280x720 resize
            if first_frame:
                h, w = frame.shape[:2]
                print(f"[Camera {self.cam_id}] Processing frames at {w}x{h} (should be 1280x720)")
                first_frame = False

            # --- Analytics Pipeline ---
            # 1. Tracking
            try:
                # Run YOLO on this frame
                results = self.model.track(frame, persist=True, verbose=False, conf=0.3)[0]
                detections = sv.Detections.from_ultralytics(results)
                if detections.tracker_id is None:
                    detections.tracker_id = np.full(len(detections), -1, dtype=int)

                # Phone Detections
                phone_detections = []
                if 'employee' in self.features:
                    if hasattr(detections, 'class_id') and detections.class_id is not None:
                        for i, cls_id in enumerate(detections.class_id):
                            if cls_id == 67: # Cell phone
                                xyxy = detections.xyxy[i]
                                conf = detections.confidence[i]
                                phone_detections.append([*xyxy, conf])

                # 2. Update Modules
                t_stats = (0, 0)
                s_stats = {}
                i_stats = {}
                sec_stats = {}
                emp_stats = {}
                occ_stats = {}
                
                # Create a copy for annotation
                annotated_debug = frame.copy()

                try:
                    if 'traffic' in self.features:
                        t_stats = self.module_traffic.update(detections, frame=frame)
                        annotated_debug = self.module_traffic.annotate(annotated_debug)
                    
                    if 'sales' in self.features:
                        s_stats = self.module_sales.update(detections)
                        annotated_debug = self.module_sales.annotate(annotated_debug)

                    if 'inventory' in self.features:
                        i_stats = self.module_inventory.update(detections)
                        annotated_debug = self.module_inventory.annotate(annotated_debug)

                    if 'security' in self.features:
                        sec_stats = self.module_security.update(detections)
                        annotated_debug = self.module_security.annotate(annotated_debug)

                    if 'employee' in self.features:
                        emp_stats = self.module_employee.update(frame, detections, phone_detections)
                        annotated_debug = self.module_employee.annotate(annotated_debug)

                    if 'staff_count' in self.features:
                        occ_stats = self.module_occupancy.update(detections)
                        annotated_debug = self.module_occupancy.annotate(annotated_debug)
                except Exception as e:
                     print(f"[Camera {self.cam_id}] Crash in Analytics Update: {e}")
                     # Print shapes for debugging
                     if hasattr(detections, 'xyxy'): print(f"  xyxy: {detections.xyxy.shape}")
                     if hasattr(detections, 'class_id'): print(f"  class: {detections.class_id.shape if detections.class_id is not None else 'None'}")
                     if hasattr(detections, 'tracker_id'): print(f"  track: {detections.tracker_id.shape if detections.tracker_id is not None else 'None'}")
                     import traceback
                     traceback.print_exc()
                
                # 4. Update State
                with self.lock:
                    self.annotated_frame = annotated_debug # Store for display
                    self.stats = {
                        "traffic": {"in": t_stats[0], "out": t_stats[1]},
                        "sales": s_stats,
                        "inventory": i_stats,
                        "security": sec_stats,
                        "employee": emp_stats,
                        "staff_count": occ_stats
                    }
                    
                    # Alerts
                    new_alerts = sec_stats.get('alerts', []) + emp_stats.get('alerts', []) + occ_stats.get('alerts', [])
                    for a in new_alerts:
                        self.alerts.insert(0, {"msg": a, "time": time.strftime("%H:%M:%S"), "cam_id": self.cam_id})
                    self.alerts = self.alerts[:20]
                    
            except Exception as e:
                print(f"[Camera {self.cam_id}] Error in process_loop: {e}")


class CameraManager:
    def __init__(self):
        global YOLO
        print("[CameraManager] Initializing...")
        self.cameras = {} # id -> CameraSetup
        self.db = DatabaseManager()
        
        # Lazy load YOLO to prevent startup hang
        print("[CameraManager] Loading YOLO library...")
        try:
            if YOLO is None:
                from ultralytics import YOLO as YOLOModel
                YOLO = YOLOModel
            print("[CameraManager] Loading YOLO Model...")
            self.model = YOLO(config.MODEL_PATH)
        except Exception as e:
             print(f"[ERROR] Model load failed: {e}")
             import traceback
             traceback.print_exc()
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
        # CRITICAL FIX: Always stop and recreate camera to reload zones
        # This ensures analytics modules (SalesMonitor, InventoryMonitor) get fresh zone data
        if cam_id in self.cameras:
            if self.cameras[cam_id].is_running:
                print(f"[CameraManager] Camera {cam_id} already running. Stopping to reload zones...")
                self.cameras[cam_id].stop()
            # Remove old instance
            del self.cameras[cam_id]
            
        cam_data = self.db.get_camera(cam_id)
        if not cam_data:
            print(f"[CameraManager] Camera {cam_id} not found in DB.")
            return

        print(f"[CameraManager] Starting Camera {cam_id} ({cam_data['name']})...")
        print(f"[CameraManager]   Features: {cam_data.get('features', 'none')}")
        
        # Load Zones (ALWAYS reload from DB to get latest zones)
        # 🔥 FIX: Always load zones for THIS camera only (removed auto-adopt logic)
        zones = self.db.get_zones(cam_id)
        
        print(f"[CameraManager]   Loaded {len(zones)} zones from database")
        for zone in zones:
            print(f"[CameraManager]     - Zone ID: {zone['id']}, Name: {zone['name']}, Type: {zone['type']}")
        
        # Create fresh CameraSetup with latest zones
        setup = CameraSetup(
            cam_id=cam_id, 
            name=cam_data['name'], 
            source=cam_data['source'], 
            model=self.model, 
            features=cam_data.get('features', ''),
            zones=zones,
            store_id=cam_data.get('store_id'),
            db_manager=self.db  # Share database connection
        )
        
        print(f"[CameraManager]   Analytics modules initialized with {len(zones)} zones")
        
        self.cameras[cam_id] = setup
        setup.start()
        self.db.update_camera_status(cam_id, True)
        print(f"[CameraManager] Camera {cam_id} started successfully")

    def stop_camera(self, cam_id):
        if cam_id in self.cameras:
            self.cameras[cam_id].stop()
            del self.cameras[cam_id]
            self.db.update_camera_status(cam_id, False)

    def delete_camera(self, cam_id):
        self.stop_camera(cam_id)
        self.db.delete_camera(cam_id)

    def shutdown(self):
        print("[CameraManager] Shutting down...")
        # Stop scheduler (daemon will die, but good to be explicit if we weren't daemon)
        # self.scheduler_running = False 
        
        # Stop all cameras
        for cam_id in list(self.cameras.keys()):
            self.stop_camera(cam_id)
        
        self.db.close()
        print("[CameraManager] Shutdown complete.")

    def run_scheduler(self):
        """
        Background thread to manage camera start/stops based on schedule.
        """
        print("[CameraManager] Scheduler started.")
        while True:
            time.sleep(30) # Check every 30s
            try:
                # Reload camera configs to get latest schedule
                # Add retry logic for database locking
                retries = 3
                db_cams = None
                while retries > 0 and db_cams is None:
                    try:
                        db_cams = self.db.get_cameras()
                    except Exception as db_err:
                        if "locked" in str(db_err).lower():
                            print(f"[Scheduler] Database locked, retrying... ({retries} attempts left)")
                            time.sleep(0.5)
                            retries -= 1
                        else:
                            raise db_err
                
                if db_cams is None:
                    print("[Scheduler] Failed to fetch cameras after retries, skipping this cycle")
                    continue
                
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
                import traceback
                traceback.print_exc()

    def get_all_stats(self, store_id=None):
        """
        Aggregates stats from all cameras, optionally filtered by store_id.
        """
        agg_stats = {
            "traffic": {"in": 0, "out": 0},
            "sales": {"queue_length": 0, "avg_wait_sec": 0, "cash_visits": 0},
            "inventory": {},
            "security": {"alerts": [], "active_breaches": 0},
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
                
                # Alerts & Security Status
                sec = s.get("security", {})
                agg_stats["security"]["alerts"].extend(cam.alerts)
                if sec.get("is_breached"):
                     agg_stats["security"]["active_breaches"] += 1
                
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
            # Return the display frame (prioritizing annotated)
            return self.cameras[cam_id].get_display_frame()
        return None
