from src.utils import supervision_stub as sv
from .. import config
from ..database import DatabaseManager
import cv2

class SalesMonitor:
    """
    Handles Use Case 2 (Conversion) and 3 (Queue).
    """
    def __init__(self, db: DatabaseManager, zones: list):
        self.db = db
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

        # Dwell time tracking for Queue
        # map: tracker_id -> frame_count
        self.queue_dwell = {} 

    def update(self, detections, fps=30):
        # Trigger Zones
        is_in_cash = self.zone_cash.trigger(detections=detections) if self.zone_cash else None
        is_in_queue = self.zone_queue.trigger(detections=detections) if self.zone_queue else None
        
        # Queue Logic
        queue_ids = []
        if is_in_queue is not None:
             queue_ids = detections.tracker_id[is_in_queue] if detections.tracker_id is not None else []
        
        # Update dwell times
        current_frame_ids = set()
        avg_wait = 0
        
        if len(queue_ids) > 0:
            for tid in queue_ids:
                if tid not in self.queue_dwell:
                    self.queue_dwell[tid] = 0
                self.queue_dwell[tid] += 1
                current_frame_ids.add(tid)
            
            # Calculate Average Wait (in seconds)
            total_frames = sum([self.queue_dwell[tid] for tid in queue_ids])
            avg_wait = (total_frames / fps) / len(queue_ids) # Average per person
        
        # Clean up old IDs
        # (This is basic; ideally we wait a few frames before deleting)
        for tid in list(self.queue_dwell.keys()):
            if tid not in current_frame_ids and tid in queue_ids: # Wait, logic needs check.
                # If ID is not in current detections for queue, consider them left?
                pass
                
        # Return stats
        return {
            "cash_visits": int(self.zone_cash.current_count) if self.zone_cash else 0,
            "queue_length": int(len(queue_ids)),
            "avg_wait_sec": float(round(avg_wait, 1))
        }

    def annotate(self, frame):
        if self.zone_cash: 
             frame = self.annotator_cash.annotate(scene=frame)
        if self.zone_queue:
             frame = self.annotator_queue.annotate(scene=frame)
        return frame
