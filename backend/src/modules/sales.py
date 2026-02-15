from src.utils import supervision_stub as sv
from .. import config
from ..database import DatabaseManager
import cv2
import datetime

class SalesMonitor:
    """
    Handles Use Case 2 (Conversion) and 3 (Queue).
    """
    def __init__(self, db: DatabaseManager, zones: list, cam_id: int = 0):
        self.db = db
        self.cam_id = cam_id
        self.zone_cash = None
        self.zone_queue = None
        
        import json
        import numpy as np
        
        for z in zones:
            try:
                if z['type'] == 'cash_zone':
                    poly = np.array(json.loads(z['points']), np.int32)
                    self.zone_cash = sv.PolygonZone(polygon=poly, triggering_anchors=[sv.Position.BOTTOM_CENTER])
                    self.annotator_cash = sv.PolygonZoneAnnotator(
                        zone=self.zone_cash, color=sv.Color.from_hex('#00FF00'), 
                        thickness=2, text_thickness=1, text_scale=0.5
                    )
                elif z['type'] == 'queue_zone':
                    poly = np.array(json.loads(z['points']), np.int32)
                    self.zone_queue = sv.PolygonZone(polygon=poly, triggering_anchors=[sv.Position.BOTTOM_CENTER])
                    self.annotator_queue = sv.PolygonZoneAnnotator(
                        zone=self.zone_queue, color=sv.Color.from_hex('#FFA500'),
                        thickness=2, text_thickness=1, text_scale=0.5
                    )
            except Exception as e:
                print(f"Sales Monitor: Error parsing zone {z['name']}: {e}")
        
        if self.zone_cash:
            print("[SalesMonitor] Cash Zone Initialized Successfully.")
        else:
            print("[SalesMonitor] WARNING: No Cash Zone defined!")

        # Dwell time tracking for Queue
        # map: tracker_id -> frame_count
        self.queue_dwell = {} 
        
        # Customers at Counter Sessions
        # map: tracker_id -> { 'entry_time': float, 'total_time': float, 'last_detected': float, 'is_in_zone': bool, 'last_accumulated': float }
        self.active_sessions = {}

    def update(self, detections, fps=30):
        import time
        current_time = time.time()
        
        # Filter Detections: Person Only (Class 0)
        # Verify we have detections
        if detections.class_id is not None:
             # DEBUG RAW
             # print(f"[SalesMonitor] Raw Detections: {len(detections)}. Classes: {detections.class_id}")
             
             mask = (detections.class_id == 0)
             detections = detections[mask]
             
             # DEBUG FILTERED
             # if len(detections) > 0:
             #    print(f"[SalesMonitor] filtered Persons: {len(detections)}")
        else:
             # No detections at all or invalid
             detections = sv.Detections.empty()

        # Trigger Zones
        is_in_cash = self.zone_cash.trigger(detections=detections) if self.zone_cash else None
        
        # Legacy Queue Logic (keeping it light)
        is_in_queue = self.zone_queue.trigger(detections=detections) if self.zone_queue else None
        queue_ids = []
        if is_in_queue is not None and detections.tracker_id is not None:
             queue_ids = detections.tracker_id[is_in_queue]
        
        # Update dwell times for queue (legacy)
        current_frame_queue_ids = set()
        avg_wait = 0
        
        if len(queue_ids) > 0:
            for tid in queue_ids:
                if tid not in self.queue_dwell:
                    self.queue_dwell[tid] = 0
                self.queue_dwell[tid] += 1
                current_frame_queue_ids.add(tid)
            
            # Calculate Average Wait (in seconds)
            total_frames = sum([self.queue_dwell[tid] for tid in queue_ids])
            avg_wait = (total_frames / fps) / len(queue_ids) # Average per person
        
        # Clean up old IDs for queue (legacy)
        for tid in list(self.queue_dwell.keys()):
            if tid not in current_frame_queue_ids:
                del self.queue_dwell[tid]
        
        # --- Customers at Counter Logic ---
        if self.zone_cash and detections.tracker_id is not None:
            # Get IDs inside zone
            cash_ids = detections.tracker_id[is_in_cash] if is_in_cash is not None else []
            all_visible_ids = set(detections.tracker_id)
            
            # 1. Update/Start Sessions for those INSIDE
            for tid in cash_ids:
                if tid not in self.active_sessions:
                    # New Entry
                    print(f"[SalesMonitor] Track {tid} ENTERED Counter Zone")
                    self.active_sessions[tid] = {
                        'entry_time': current_time,
                        'last_detected': current_time,
                        'total_time': 0.0,
                        'is_in_zone': True,
                        'last_accumulated': current_time # Marker for summing time
                    }
                else:
                    # Re-entry or Continuing
                    session = self.active_sessions[tid]
                    if not session['is_in_zone']:
                        # Just re-entered
                        print(f"[SalesMonitor] Track {tid} RE-ENTERED Counter Zone")
                        session['is_in_zone'] = True
                        session['last_accumulated'] = current_time
                    
                    # Update heartbeat
                    session['last_detected'] = current_time
                    
            # 2. Update logic for those active sessions
            for tid, session in self.active_sessions.items():
                if tid in cash_ids:
                    # Currently inside, accumulate time
                    dt = current_time - session['last_accumulated']
                    if dt > 0:
                        session['total_time'] += dt
                    session['last_accumulated'] = current_time
                    session['last_detected'] = current_time # Robustness
                    session['is_in_zone'] = True
                else:
                    # Not inside zone
                    if session['is_in_zone']:
                        # Just Left
                        print(f"[SalesMonitor] Track {tid} LEFT Counter Zone (Total: {session['total_time']:.1f}s)")
                        session['is_in_zone'] = False
                        # We don't accumulate time while outside
                    
                    # If visible anywhere in camera (but not in zone), we still keep session alive?
                    # User: "If a tracked customer disappears from the camera view... Finalize"
                    # So if they are in `all_visible_ids`, we keep alive.
                    if tid in all_visible_ids:
                        session['last_detected'] = current_time
            
            # 3. Cleanup / Finalize
            # If not detected for > 5 seconds (SAFE_TIMEOUT), finalize
            SAFE_TIMEOUT = 5.0
            
            completed_ids = []
            for tid, session in self.active_sessions.items():
                if current_time - session['last_detected'] > SAFE_TIMEOUT:
                    # Finalize
                    if session['total_time'] > 2.0: # Minimum stay threshold 2s
                        print(f"[SalesMonitor] Track {tid} FINALIZED. Duration: {session['total_time']:.2f}s. Logging to DB.")
                        # Log to DB
                        self.db.log_counter_session(
                            self.cam_id, 
                            tid, 
                            datetime.datetime.fromtimestamp(self.active_sessions[tid]['entry_time']),
                            datetime.datetime.fromtimestamp(current_time), # Exit time is roughly now/when lost
                            round(self.active_sessions[tid]['total_time'], 2)
                        )
                    else:
                         print(f"[SalesMonitor] Track {tid} Discarded (Duration {session['total_time']:.2f}s < 2s)")
                         
                    completed_ids.append(tid)

            # Separate loop to remove to avoid runtime error
            for tid in completed_ids:
                del self.active_sessions[tid]

        # Calculate Stats from Active Sessions (Customers at Counter)
        # Queue Length = Number of people currently at counter
        current_counter_count = 0
        total_current_wait = 0
        
        for session in self.active_sessions.values():
            if session['is_in_zone']:
                current_counter_count += 1
                # Calculate current wait time (duration so far)
                total_current_wait += (current_time - session['entry_time'])
        
        avg_wait_counter = 0
        if current_counter_count > 0:
            avg_wait_counter = total_current_wait / current_counter_count

        # Return stats (Compatible with existing UI keys)
        # Mapping:
        # queue_length -> People currently at counter
        # avg_wait_sec -> Average time they have been at counter
        return {
            "cash_visits": int(self.zone_cash.current_count) if self.zone_cash else 0,
            "queue_length": int(current_counter_count),
            "avg_wait_sec": float(round(avg_wait_counter, 1))
        }

    def annotate(self, frame):
        if self.zone_cash: 
             frame = self.annotator_cash.annotate(scene=frame)
        if self.zone_queue:
             frame = self.annotator_queue.annotate(scene=frame)
        return frame
