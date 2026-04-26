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
from src.modules.inventory import PlacedBasePresenceMonitor
from src.modules.security import SecurityMonitor
from src.modules.employee import EmployeeMonitor
from src.modules.occupancy import OccupancyMonitor
from src.modules.theft_prevention import TheftPreventionMonitor

class SharedStreamManager:
    """
    Manages and shares WebcamVideoStream instances based on their source.
    Ensures only one OpenCV VideoCapture is opened per physical source.
    """
    def __init__(self):
        self.streams = {} # source -> {"stream": WebcamVideoStream, "ref_count": int}
        self.lock = threading.Lock()

    def get_stream(self, source):
        with self.lock:
            if source in self.streams:
                self.streams[source]["ref_count"] += 1
                # print(f"[SharedStreamManager] Sharing stream for {source} (Ref Count: {self.streams[source]['ref_count']})")
                return self.streams[source]["stream"]
            
            print(f"[SharedStreamManager] Creating NEW stream for {source}")
            # Start new stream
            stream = WebcamVideoStream(source).start()
            self.streams[source] = {"stream": stream, "ref_count": 1}
            return stream

    def release_stream(self, source):
        with self.lock:
            if source in self.streams:
                self.streams[source]["ref_count"] -= 1
                # print(f"[SharedStreamManager] Released stream for {source} (Ref Count: {self.streams[source]['ref_count']})")
                if self.streams[source]["ref_count"] <= 0:
                    print(f"[SharedStreamManager] CRITICAL: Closing shared stream for {source}")
                    self.streams[source]["stream"].stop()
                    del self.streams[source]

class CameraSetup:
    """
    Manages a single camera feed and its analytics modules.
    Decoupled Architecture:
    - Video Thread (WebcamVideoStream): Grabs frames at max FPS (SHARED).
    - Analytics Thread (process_loop): Processes frames as fast as possible (or capped).
    - Display/API: Gets latest frame + latest stats immediately (non-blocking).
    """
    def __init__(self, cam_id, name, source, model, stream_manager, model_lock=None, features="", zones=[], store_id=None, db_manager=None):
        self.cam_id = cam_id
        self.name = name
        self.source = source # kept as string/int from DB
        self.model = model
        self.model_lock = model_lock if model_lock else threading.Lock()
        self.stream_manager = stream_manager
        self.features = [f.strip() for f in features.split(',') if f.strip()] if features else []
        self.zones = zones # List of dicts {name, type, points}
        self.store_id = store_id
        
        self.stream = None # The shared WebcamVideoStream instance
        self.is_running = False
        
        # State Protection
        self.lock = threading.Lock()
        self.latest_frame = None
        self.latest_results = None 
        
        # PER-CAMERA TRACKER (Isolates tracking state for stability)
        self.tracker = sv.ByteTrack()
        
        self.stats = {}
        self.alerts = []
        
        # Use shared DatabaseManager to avoid locking issues
        self.db = db_manager if db_manager else DatabaseManager()
        
        # Initialize modules lazily based on features
        self.module_traffic = TrafficMonitor(self.db, self.zones, self.cam_id, model=self.model) if 'traffic' in self.features else None
        self.module_sales = SalesMonitor(self.db, self.zones, self.cam_id) if 'sales' in self.features else None
        self.module_inventory = PlacedBasePresenceMonitor(self.db, self.zones) if 'inventory' in self.features else None
        self.module_security = SecurityMonitor(self.db, self.zones) if 'security' in self.features else None
        self.module_employee = EmployeeMonitor(self.db) if 'employee' in self.features else None
        self.module_occupancy = OccupancyMonitor(self.db, self.zones) if 'staff_count' in self.features else None
        self.module_theft = TheftPreventionMonitor(self.db, self.zones, self.cam_id) if 'theft_prevention' in self.features else None
    
    def start(self):
        if self.is_running: return
        self.is_running = True
        
        # Get/Start the video stream via manager
        self.stream = self.stream_manager.get_stream(self.source)
        
        # Start the analytics processing thread
        self.thread = threading.Thread(target=self.process_loop, daemon=True)
        self.thread.name = f"CamServer-{self.cam_id}"
        self.thread.start()
        print(f"[CameraManager] Started Camera {self.cam_id}: {self.name} with features {self.features}")

    def stop(self):
        if not self.is_running: return
        print(f"[CameraManager] Stopping Camera {self.cam_id}...")
        self.is_running = False
        
        if self.stream:
             try:
                # Release via manager instead of stopping directly
                self.stream_manager.release_stream(self.source)
             except Exception as e:
                print(f"[CameraManager] Error releasing stream for {self.cam_id}: {e}")
        
        # Wait for thread to exit gracefully
        if hasattr(self, 'thread') and self.thread.is_alive():
             self.thread.join(timeout=3.0) 
             if self.thread.is_alive():
                 print(f"[WARNING] Camera thread {self.cam_id} failed to exit in time.")
        
        self.stream = None
        print(f"[CameraManager] Camera {self.cam_id} disposal complete.")

    def get_display_frame(self):
        """
        Return the latest cached frame without blocking reads.
        This prevents the FastAPI async loop from hanging on stream.read().
        """
        if not self.stream:
            return None

        with self.lock:
            # Return annotated frame if available and recent
            if hasattr(self, 'annotated_frame') and self.annotated_frame is not None:
                if hasattr(self, 'last_annotated_time') and (time.time() - self.last_annotated_time < 0.5):
                    return self.annotated_frame
            # Fallback to latest raw cached frame
            if hasattr(self, 'latest_frame') and self.latest_frame is not None:
                return self.latest_frame

        return None

    def process_loop(self):
        """
        ROBUST camera processing loop that:
        - Catches ALL exceptions (including YOLO crashes)
        - Never exits silently
        - Has fault tolerance for network issues
        - Properly logs errors
        """
        first_frame = True
        consecutive_fail_count = 0
        MAX_CONSECUTIVE_FAILURES = 50  # Fail gracefully after 50 retries
        
        try:
            while self.is_running:
                try:
                    time.sleep(0.1)
                    
                    if not self.is_running or (self.stream and self.stream.stopped):
                        break

                    # Get latest frame with timeout protection
                    grabbed, frame = self.stream.read() if self.stream else (False, None)
                    if not grabbed or frame is None or not self.is_running:
                        consecutive_fail_count += 1
                        if consecutive_fail_count > MAX_CONSECUTIVE_FAILURES:
                            print(f"[Camera {self.cam_id}] FATAL: Stream dead for 50+ frames, exiting")
                            break
                        continue
                    
                    consecutive_fail_count = 0  # Reset on successful frame

                    # Cache the raw frame for get_display_frame() to avoid blocking on stream.read()
                    with self.lock:
                        self.latest_frame = frame

                    if first_frame:
                        h, w = frame.shape[:2]
                        print(f"[Camera {self.cam_id}] Processing frames at {w}x{h}")
                        first_frame = False

                    # --- Analytics Pipeline with BULLETPROOF error handling ---
                    try:
                        # 1. YOLO Inference with Timeout
                        if not self.model_lock.acquire(blocking=False):
                            continue 

                        try:
                            # Check again after lock
                            if not self.is_running: 
                                break
                            
                            # predict() is cleaner for multi-threading than track(persist=True)
                            results = self.model.predict(frame, verbose=False, conf=0.3)[0]
                            raw_detections = sv.Detections.from_ultralytics(results)
                            
                            # Per-camera ByteTrack isolates tracking state
                            detections = self.tracker.update_with_detections(raw_detections)
                        except Exception as e:
                            print(f"[Camera {self.cam_id}] YOLO inference error (will use empty detections): {e}")
                            # Graceful fallback: continue with empty detections
                            import numpy as np
                            detections = sv.Detections(
                                xyxy=np.empty((0, 4)),
                                confidence=np.empty((0,)),
                                class_id=np.empty((0,), dtype=int),
                                tracker_id=np.empty((0,), dtype=int)
                            )
                        finally:
                            self.model_lock.release()
                        
                        if not self.is_running: 
                            break

                        # Phone Detections
                        phone_detections = []
                        if 'employee' in self.features:
                            if hasattr(detections, 'class_id') and detections.class_id is not None:
                                for i, cls_id in enumerate(detections.class_id):
                                    if cls_id == 67: # Cell phone
                                        xyxy = detections.xyxy[i]
                                        conf = detections.confidence[i]
                                        phone_detections.append([*xyxy, conf])

                        # 2. Update Modules (isolated try-catch per module for resilience)
                        t_stats = (0, 0)
                        s_stats = {}
                        i_stats = {}
                        sec_stats = {}
                        emp_stats = {}
                        occ_stats = {}
                        theft_stats = {}
                        
                        annotated_debug = frame.copy()

                        # SAFELY update each module
                        try:
                            if 'traffic' in self.features and self.module_traffic:
                                t_stats = self.module_traffic.update(detections, frame=frame)
                                annotated_debug = self.module_traffic.annotate(annotated_debug)
                        except Exception as e:
                            print(f"[Camera {self.cam_id}] Traffic module error: {e}")
                        
                        try:
                            if 'sales' in self.features and self.module_sales:
                                s_stats = self.module_sales.update(detections)
                                annotated_debug = self.module_sales.annotate(annotated_debug)
                        except Exception as e:
                            print(f"[Camera {self.cam_id}] Sales module error: {e}")

                        try:
                            if 'inventory' in self.features and self.module_inventory:
                                i_stats = self.module_inventory.update(detections)
                                annotated_debug = self.module_inventory.annotate(annotated_debug)
                        except Exception as e:
                            print(f"[Camera {self.cam_id}] Inventory module error: {e}")

                        try:
                            if 'security' in self.features and self.module_security:
                                sec_stats = self.module_security.update(detections)
                                annotated_debug = self.module_security.annotate(annotated_debug)
                        except Exception as e:
                            print(f"[Camera {self.cam_id}] Security module error: {e}")

                        try:
                            if 'employee' in self.features and self.module_employee:
                                emp_stats = self.module_employee.update(frame, detections, phone_detections)
                                annotated_debug = self.module_employee.annotate(annotated_debug)
                        except Exception as e:
                            print(f"[Camera {self.cam_id}] Employee module error: {e}")

                        try:
                            if 'staff_count' in self.features and self.module_occupancy:
                                occ_stats = self.module_occupancy.update(detections)
                                annotated_debug = self.module_occupancy.annotate(annotated_debug)
                        except Exception as e:
                            print(f"[Camera {self.cam_id}] Occupancy module error: {e}")

                        try:
                            if 'theft_prevention' in self.features and self.module_theft:
                                theft_stats = self.module_theft.update(detections)
                                annotated_debug = self.module_theft.annotate(annotated_debug)
                        except Exception as e:
                            print(f"[Camera {self.cam_id}] Theft prevention module error: {e}")
                        
                        # 4. Update State (SAFELY outside lock to prevent deadlock)
                        with self.lock:
                            if not self.is_running: 
                                break
                            self.annotated_frame = annotated_debug
                            self.last_annotated_time = time.time()
                            self.stats = {
                                "traffic": {"in": t_stats[0] if isinstance(t_stats, tuple) else 0, 
                                           "out": t_stats[1] if isinstance(t_stats, tuple) and len(t_stats) > 1 else 0},
                                "sales": s_stats if isinstance(s_stats, dict) else {},
                                "inventory": i_stats if isinstance(i_stats, dict) else {},
                                "security": sec_stats if isinstance(sec_stats, dict) else {},
                                "employee": emp_stats if isinstance(emp_stats, dict) else {},
                                "staff_count": occ_stats if isinstance(occ_stats, dict) else {},
                                "theft_prevention": theft_stats if isinstance(theft_stats, dict) else {}
                            }
                            
                            new_alerts = (sec_stats.get('alerts', []) if isinstance(sec_stats, dict) else []) + \
                                        (emp_stats.get('alerts', []) if isinstance(emp_stats, dict) else []) + \
                                        (occ_stats.get('alerts', []) if isinstance(occ_stats, dict) else []) + \
                                        (theft_stats.get('alerts', []) if isinstance(theft_stats, dict) else [])
                            for a in new_alerts:
                                self.alerts.insert(0, {"msg": a, "time": time.strftime("%H:%M:%S"), "cam_id": self.cam_id})
                            self.alerts = self.alerts[:20]
                            
                    except Exception as e:
                        import traceback
                        print(f"[Camera {self.cam_id}] ERROR in analytics loop: {e}")
                        traceback.print_exc()
                        # Continue loop instead of crashing
                        consecutive_fail_count += 1
                        time.sleep(0.5)  # Brief pause on error
                    
                except Exception as e:
                    import traceback
                    print(f"[Camera {self.cam_id}] ERROR in frame processing loop: {e}")
                    traceback.print_exc()
                    # Continue loop instead of crashing
                    consecutive_fail_count += 1
                    time.sleep(0.5)  # Brief pause on error
                    
        except Exception as e:
            import traceback
            print(f"[Camera {self.cam_id}] CRITICAL ERROR in process_loop (will exit): {e}")
            traceback.print_exc()
        finally:
            print(f"[Camera {self.cam_id}] process_loop exiting, marking as not running")
            self.is_running = False



class CameraManager:
    def __init__(self):
        global YOLO
        print("[CameraManager] Initializing...")
        self.cameras = {} # id -> CameraSetup
        self.db = DatabaseManager()
        self.model_lock = threading.Lock() # Global lock for shared YOLO model
        self.stream_manager = SharedStreamManager() # Introduce Shared Stream Manager
        
        # Lazy load YOLO to prevent startup hang
        print("[CameraManager] Loading YOLO library...")
        try:
            if YOLO is None:
                from ultralytics import YOLO as YOLOModel
                YOLO = YOLOModel
            print("[CameraManager] Loading YOLO Model...")
            self.model = YOLO(config.MODEL_PATH)
            
            # Explicitly move to GPU if available
            import torch
            if torch.cuda.is_available():
                self.model.to('cuda')
                print(f"[CameraManager] ✅ GPU Acceleration ENABLED (Device: {torch.cuda.get_device_name(0)})")
            else:
                print("[CameraManager] ⚠️ CUDA not available, running on CPU (This will be slow)")
                
        except Exception as e:
             print(f"[ERROR] Model load failed: {e}")
             import traceback
             traceback.print_exc()
             self.model = None

        # Start Scheduler Thread
        self.scheduler_thread = threading.Thread(target=self.run_scheduler, daemon=True)
        self.scheduler_thread.start()

        # Start Health Watchdog Thread
        self.watchdog_thread = threading.Thread(target=self.run_watchdog, daemon=True)
        self.watchdog_thread.start()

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
            stream_manager=self.stream_manager, # Pass Shared Manager
            model_lock=self.model_lock,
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
        """Gracefully shutdown the camera manager and all cameras"""
        print("[CameraManager] Initiating graceful shutdown...")
        try:
            # Stop scheduler (daemon will die, but good to be explicit if we weren't daemon)
            # self.scheduler_running = False 
            
            # Stop all cameras with error handling
            cam_ids = list(self.cameras.keys())
            print(f"[CameraManager] Stopping {len(cam_ids)} cameras...")
            for cam_id in cam_ids:
                try:
                    self.stop_camera(cam_id)
                except Exception as e:
                    import traceback
                    print(f"[CameraManager] Error stopping camera {cam_id}: {e}")
                    traceback.print_exc()
            
            print("[CameraManager] Closing database connection...")
            try:
                if self.db:
                    self.db.close()
            except Exception as e:
                print(f"[CameraManager] Error closing database: {e}")
            
            print("[CameraManager] Shutdown complete.")
        except Exception as e:
            import traceback
            print(f"[CameraManager] Critical error during shutdown: {e}")
            traceback.print_exc()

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

    def run_watchdog(self):
        """
        Background thread to monitor camera health and detect disconnections.
        Checks every 2 seconds if cameras are healthy (receiving frames).
        If a camera is unhealthy, attempts to restart it.
        """
        print("[CameraManager] Health watchdog started.")
        while True:
            time.sleep(2)  # Check every 2 seconds
            try:
                for cam_id, camera in list(self.cameras.items()):
                    if not camera.is_running:
                        continue

                    # Check if stream is unhealthy
                    if camera.stream and not camera.stream.is_healthy:
                        print(f"[Watchdog] Camera {cam_id} detected as unhealthy (no frames), restarting...")
                        try:
                            # Stop and restart the camera
                            self.stop_camera(cam_id)
                            time.sleep(1)
                            self.start_camera(cam_id)
                        except Exception as e:
                            print(f"[Watchdog] Error restarting camera {cam_id}: {e}")

                    # Check if frames are stale (no updates for too long)
                    elif camera.stream:
                        if camera.stream.last_frame_time is None:
                            # No frames captured yet, skip for now
                            continue

                        elapsed = time.time() - camera.stream.last_frame_time
                        if elapsed > 5:  # 5 seconds without a frame
                            print(f"[Watchdog] Camera {cam_id}: No frames for {elapsed:.1f}s, marking unhealthy")
                            # Trigger reconnection
                            if camera.stream:
                                camera.stream.reconnect()

            except Exception as e:
                print(f"[Watchdog] Error in health check: {e}")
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
