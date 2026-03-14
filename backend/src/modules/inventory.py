from datetime import datetime
import time
import os
import csv
import numpy as np
import cv2
from src.utils import supervision_stub as sv
from .. import config
from ..database import DatabaseManager

class PlacedBasePresenceMonitor:
    """
    Implements the "Placed Base Presence" feature.
    Tracks customer behavior in defined zones:
    - Unique customers
    - Dwell time (min, max, avg, total)
    - CSV Export
    """
    def __init__(self, db: DatabaseManager, zones: list = []):
        self.db = db
        self.zones = []
        
        # Parse zones from DB
        import json
        for z in zones:
            if z['type'] == 'product_zone':
                try:
                    poly = np.array(json.loads(z['points']), np.int32)
                    zone_obj = sv.PolygonZone(polygon=poly, triggering_anchors=[sv.Position.TOP_CENTER])
                    annotator = sv.PolygonZoneAnnotator(
                        zone=zone_obj, color=sv.Color.from_hex('#0000FF'), 
                        thickness=2, text_thickness=1, text_scale=0.5
                    )
                    self.zones.append({
                        "name": z['name'], 
                        "zone": zone_obj, 
                        "annotator": annotator,
                        
                        # Metrics State
                        "active_sessions": {}, # tracker_id -> {entry_time, last_seen}
                        "completed_sessions": [], # list of durations (float seconds)
                        "unique_visitors": set() # set of tracker_ids
                    })
                except Exception as e:
                    print(f"PlacedBasePresence: Error parsing zone {z['name']}: {e}")
        
        print(f"[PlacedBasePresenceMonitor] Initialized with {len(self.zones)} zones.")

        self.last_export_time = time.time()
        self.export_interval = 60 # Save CSV every 60 seconds

        # Ensure outputs directory exists
        self.output_dir = os.path.join(os.getcwd(), "outputs")
        os.makedirs(self.output_dir, exist_ok=True)
        print(f"[PlacedBasePresenceMonitor] Output directory: {self.output_dir}")

    def update(self, detections):
        """
        detections: sv.Detections from camera_manager
        """
        # 1. Filter for Persons (Class ID 0)
        person_detections = detections
        if detections.class_id is not None:
             # Create boolean mask for class_id == 0
             mask = (detections.class_id == 0)
             person_detections = detections[mask]

        # Debug print once every 100 frames (~10s)
        if hasattr(self, '_debug_counter'):
             self._debug_counter += 1
        else:
             self._debug_counter = 0
             
        if self._debug_counter % 100 == 0:
             print(f"[PlacedBasePresenceMonitor] Processing {len(person_detections)} persons. Zones: {len(self.zones)}")

        current_time = time.time()

        # 2. Update Zone Status
        for item in self.zones:
            zone = item["zone"]
            active = item["active_sessions"] # ref
            
            # Check who is in the zone
            # Handle empty detections
            if len(person_detections) > 0:
                is_in_zone = zone.trigger(detections=person_detections)
                
                if person_detections.tracker_id is not None:
                    for i, in_zone in enumerate(is_in_zone):
                        if in_zone:
                            tid = person_detections.tracker_id[i]
                            # Person is INSIDE zone
                            if tid not in active:
                                # ENTRY
                                active[tid] = {"entry_time": current_time, "last_seen": current_time}
                                item["unique_visitors"].add(tid)
                            else:
                                # UPDATE
                                active[tid]["last_seen"] = current_time

        # 3. Check for Exits (Global)
        self._check_for_exits()
        
        # 4. Periodic CSV Export
        if current_time - self.last_export_time > self.export_interval:
            self.export_csv()
            self.last_export_time = current_time

        return self._get_current_stats()

    def _check_for_exits(self):
        """
        Check all active sessions. 
        If a tracker_id has not been seen for 'timeout' seconds, consider them exited.
        This handles both "Moved out of zone" and "Tracking Lost".
        """
        current_time = time.time()
        timeout = 2.0 # Allow 2 seconds of "missing" before declaring exit
        
        for item in self.zones:
            active = item["active_sessions"]
            ids_to_remove = []
            
            for tid, session in active.items():
                # If last_seen was updated THIS frame, difference is ~0.
                # If they are NOT in zone (or lost tracking), last_seen is old.
                time_since_seen = current_time - session["last_seen"]
                
                if time_since_seen > timeout:
                    # EXIT CONFIRMED
                    # Duration is (last_seen - entry_time)
                    # Note: We use last_seen because current_time includes the timeout wait.
                    duration = session["last_seen"] - session["entry_time"]
                    
                    # Filter noise (short duration)
                    if duration > 1.0:
                        item["completed_sessions"].append(duration)
                    
                    ids_to_remove.append(tid)
            
            for tid in ids_to_remove:
                del active[tid]

    def _get_current_stats(self):
        # Return summary stats for real-time dashboard
        stats = {}
        for item in self.zones:
            durations = item["completed_sessions"]
            unique_count = len(item["unique_visitors"])
            current_occupancy = len(item["active_sessions"])
            
            total_time = sum(durations)
            avg_time = 0.0
            if durations:
                # Calculate average
                avg_time = total_time / len(durations)
            
            stats[item["name"]] = {
                "current": current_occupancy,
                "total_customers": unique_count,
                "total_time": int(total_time),
                "avg_time": round(avg_time, 1),
                "engagement_score": int(total_time) 
            }
        return stats

    def export_csv(self):
        """
        Exports metrics to CSV: zone_name, total_customers, total_time, min, max, avg
        """
        today_str = datetime.now().strftime("%Y-%m-%d")
        filename = os.path.join(self.output_dir, f"placed_base_presence_{today_str}.csv")
        
        print(f"[PlacedBasePresenceMonitor] Attempting to export stats to {filename}...")

        # Aggregate data
        rows = []
        for item in self.zones:
            name = item["name"]
            durations = item["completed_sessions"]
            unique_count = len(item["unique_visitors"])
            
            if durations:
                total_time = sum(durations)
                min_time = min(durations)
                max_time = max(durations)
                avg_time = total_time / len(durations)
            else:
                total_time = 0.0
                min_time = 0.0
                max_time = 0.0
                avg_time = 0.0
                
            rows.append({
                "zone_name": name,
                "total_customers": unique_count,
                "total_time": round(total_time, 2),
                "min_time": round(min_time, 2),
                "max_time": round(max_time, 2),
                "avg_time": round(avg_time, 2)
            })
            
        try:
            with open(filename, mode='w', newline='') as f:
                fieldnames = ["zone_name", "total_customers", "total_time", "min_time", "max_time", "avg_time"]
                writer = csv.DictWriter(f, fieldnames=fieldnames)
                
                writer.writeheader()
                for r in rows:
                    writer.writerow(r)
            print(f"[PlacedBasePresenceMonitor] Export success: {filename}")
            
        except Exception as e:
            print(f"[PlacedBasePresenceMonitor] Export failed: {e}")
            import traceback
            traceback.print_exc()

    def annotate(self, frame):
        for item in self.zones:
            frame = item["annotator"].annotate(scene=frame)
        return frame
