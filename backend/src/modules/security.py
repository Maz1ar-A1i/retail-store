from src.utils import supervision_stub as sv
import numpy as np
from .. import config
from ..database import DatabaseManager
import datetime

class SecurityMonitor:
    """
    Handles Use Case 7 (No-Go), 8 (After Hours), 9 (Staff).
    """
    def __init__(self, db: DatabaseManager, zones: list = []):
        self.db = db
        self.set_zones(zones)

    def set_zones(self, zones):
        self.zones = zones
        self.zone_objects = []
        for z in zones:
            if z['type'] == 'restricted': # Strict type check
                # Parse points JSON
                import json
                try:
                    points = json.loads(z['points'])
                    poly = np.array(points, np.int32)
                    zone_obj = sv.PolygonZone(polygon=poly, triggering_anchors=[sv.Position.CENTER])
                    annotator = sv.PolygonZoneAnnotator(
                        zone=zone_obj, color=sv.Color.from_hex('#FF0000'),
                        thickness=2, text_thickness=1, text_scale=0.5
                    )
                    self.zone_objects.append({"name": z['name'], "zone": zone_obj, "annotator": annotator})
                except:
                    print(f"Failed to parse zone {z['name']}")

    def is_after_hours(self):
        now = datetime.datetime.now().time()
        start = datetime.datetime.strptime(config.STORE_OPEN_TIME, "%H:%M").time()
        end = datetime.datetime.strptime(config.STORE_CLOSE_TIME, "%H:%M").time()
        
        # If now is before open OR after close
        return now < start or now > end

    def update(self, detections):
        alerts = []
        is_breached = False
        current_time = datetime.datetime.now().timestamp()
        
        # Check for ANY person (class 0) in the frame
        person_detected = False
        if detections.class_id is not None:
             if 0 in detections.class_id:
                 person_detected = True

        if person_detected:
             is_breached = True
             # Cooldown for ALERT Log
             if not (hasattr(self, 'last_alert_time') and (current_time - self.last_alert_time < 5)):
                 alerts.append("ALERT: Person detected in Prohibited Zone!")
                 self.db.log_event("security_alert", "prohibited_zone_breach")
                 self.last_alert_time = current_time

        # 7. No-Go Zone (Dynamic) - KEEPING EXISTING LOGIC AS FALLBACK OR SPECIFIC ZONES
        if hasattr(self, 'zone_objects'):
            for z_item in self.zone_objects:
                is_in = z_item['zone'].trigger(detections=detections)
                if is_in.any():
                    is_breached = True # Specific zone breach
                    # Deduplicate if we already alerted for generic person
                    if not (hasattr(self, 'last_alert_time') and (current_time - self.last_alert_time < 5)):
                         if "ALERT: Person detected in Prohibited Zone!" not in alerts:
                            alerts.append(f"ALERT: Restricted Zone '{z_item['name']}' Breach!")
                            self.db.log_event("security_alert", f"restricted_zone_breach_{z_item['name']}")
                            self.last_alert_time = current_time
            
        # 8. After Hours - KEEPING EXISTING LOGIC
        if self.is_after_hours():
            if len(detections) > 0:
                 is_breached = True
                 if not (hasattr(self, 'last_alert_time') and (current_time - self.last_alert_time < 5)):
                     # Deduplicate
                     if "ALERT: Person detected in Prohibited Zone!" not in alerts:
                        alerts.append("ALERT: Person detected AFTER HOURS!")
                        self.db.log_event("security_alert", "after_hours_breach")
                        self.last_alert_time = current_time
                
        return {"alerts": alerts, "is_breached": is_breached}

    def annotate(self, frame):
        # Annotate dynamic zones
        if hasattr(self, 'zone_objects'):
            for z_item in self.zone_objects:
                # We need an annotator for each? Or create on fly?
                # Creating on fly is expensive. Ideally cache annotators.
                # For now, let's just draw polygon manually or use sv.draw_polygon
                # SV has PolygonZoneAnnotator.
                # Let's cache annotators in set_zones
                if 'annotator' in z_item:
                    frame = z_item['annotator'].annotate(scene=frame)
        return frame
