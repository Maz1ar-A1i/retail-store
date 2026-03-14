import time
import json
import numpy as np
from src.utils import supervision_stub as sv
from src.database import DatabaseManager

class OccupancyMonitor:
    """
    Handles the 'Staff Count Limit Zone' feature.
    If the number of people inside the targeted zone is != expected_count
    for a sustained duration, it throws an alert.
    """
    def __init__(self, db: DatabaseManager, zones: list = []):
        self.db = db
        self.zone_objects = []
        self.last_violation_alert = 0
        self.violation_cooldown = 10  # seconds between dashboard alerts
        
        for z in zones:
            if z.get('type') == 'staff_count':
                try:
                    points = json.loads(z['points'])
                    poly = np.array(points, np.int32)
                    zone_obj = sv.PolygonZone(polygon=poly, triggering_anchors=[sv.Position.INTERSECT])
                    annotator = sv.PolygonZoneAnnotator(
                        zone=zone_obj, color=sv.Color.from_hex('#FFA500'), # Orange
                        thickness=2, text_thickness=1, text_scale=0.5
                    )
                    
                    expected = z.get('expected_count')
                    if expected is None:
                        # Fallback if somehow created without a count
                        expected = 1
                    else:
                        expected = int(expected)
                        
                    self.zone_objects.append({
                        "name": z['name'], 
                        "zone": zone_obj, 
                        "annotator": annotator,
                        "expected_count": expected,
                        "current_count": 0,
                        "violation_start": 0
                    })
                    print(f"[Occupancy] Registered Staff Count zone '{z['name']}' max {expected}")
                except Exception as e:
                    print(f"Failed to parse staff count zone {z['name']}: {e}")

    def update(self, detections):
        alerts = []
        current_time = time.time()
        
        for z_item in self.zone_objects:
            zone = z_item["zone"]
            expected = z_item["expected_count"]
            name = z_item["name"]
            
            # Filter Detections: Person Only
            if detections.class_id is not None:
                mask = (detections.class_id == 0)
                filtered_detections = detections[mask]
            else:
                filtered_detections = sv.Detections.empty()
            
            # Count people inside this zone
            is_in = zone.trigger(detections=filtered_detections)
            current_occupancy = is_in.sum()
            z_item["current_count"] = current_occupancy
            
            # Check violation condition (not equal to expected)
            is_violating = current_occupancy != expected
            
            if is_violating:
                # Start or continue tracking the violation duration
                if z_item["violation_start"] == 0:
                    z_item["violation_start"] = current_time
                
                # If they've been violating the rule for >30 minutes (1800 seconds)
                if current_time - z_item["violation_start"] > 1800:
                    # Alert Cooldown Check
                    if current_time - self.last_violation_alert > self.violation_cooldown:
                        msg = f"Staff Count violation in '{name}'! Expected: {expected}, Found: {current_occupancy}"
                        alerts.append(msg)
                        self.last_violation_alert = current_time
                        
                        # Note: we use the 'employee' / 'security' memory alert arrays 
                        # to funnel to dashboard, so we don't strictly need to DB log here unless asked.
            else:
                # Reset violation timer if they comply
                z_item["violation_start"] = 0
                
        return {"alerts": alerts}

    def annotate(self, frame):
        for z_item in self.zone_objects:
            # Draw the polygon
            frame = z_item["annotator"].annotate(scene=frame)
            
            # Draw a custom text overlay near the zone showing live count vs expected
            zone = z_item["zone"]
            if len(zone.polygon) > 0:
                # Get the top-left most point of the polygon for text anchoring
                pts = zone.polygon
                tx, ty = int(np.min(pts[:, 0])), int(np.min(pts[:, 1]))
                
                status_text = f"{z_item['name']} ({z_item['current_count']}/{z_item['expected_count']})"
                color = (0, 0, 255) if z_item['current_count'] != z_item['expected_count'] else (0, 255, 0)
                
                import cv2
                cv2.putText(frame, status_text, (tx, max(20, ty - 10)), cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
                
        return frame
