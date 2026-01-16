from src.utils import supervision_stub as sv
import numpy as np
from .. import config
from ..database import DatabaseManager
import datetime

class SecurityMonitor:
    """
    Handles Use Case 7 (No-Go), 8 (After Hours), 9 (Staff).
    """
    def __init__(self, db: DatabaseManager, zones: list):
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
        
        # 7. No-Go Zone (Dynamic)
        if hasattr(self, 'zone_objects'):
            for z_item in self.zone_objects:
                is_in = z_item['zone'].trigger(detections=detections)
                if is_in.any():
                    alerts.append(f"ALERT: Restricted Zone '{z_item['name']}' Breach!")
                    self.db.log_event("security_alert", f"restricted_zone_breach_{z_item['name']}")
            
        # 8. After Hours
        if self.is_after_hours():
            # If ANY person detected anywhere in frame
            if len(detections) > 0:
                alerts.append("ALERT: Person detected AFTER HOURS!")
                self.db.log_event("security_alert", "after_hours_breach")
                
        return {"alerts": alerts}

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
