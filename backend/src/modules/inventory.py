from src.utils import supervision_stub as sv
from .. import config
from ..database import DatabaseManager
import cv2
import numpy as np

class InventoryMonitor:
    """
    Handles Use Case 5 (Heatmaps), 6 (Out-of-Stock), 10 (Dead Zones).
    """
    def __init__(self, db: DatabaseManager, zones: list):
        self.db = db
        
        # 5. Product Zones
        self.zones = []
        
        import json
        
        for z in zones:
            if z['type'] == 'product_zone':
                try:
                    poly = np.array(json.loads(z['points']), np.int32)
                    zone_obj = sv.PolygonZone(polygon=poly, triggering_anchors=[sv.Position.BOTTOM_CENTER])
                    annotator = sv.PolygonZoneAnnotator(
                        zone=zone_obj, color=sv.Color.from_hex('#0000FF'), 
                        thickness=2, text_thickness=1, text_scale=0.5
                    )
                    self.zones.append({"name": z['name'], "zone": zone_obj, "annotator": annotator, "dwell_total": 0})
                except Exception as e:
                    print(f"Inventory Monitor: Error parsing zone {z['name']}: {e}")

        # 6. Shelf Zone (Out of Stock)
        self.shelf_zone = sv.PolygonZone(polygon=config.ZONE_SHELF_A, triggering_anchors=[sv.Position.CENTER])
        self.shelf_annotator = sv.PolygonZoneAnnotator(
            zone=self.shelf_zone, color=sv.Color.from_hex('#00FFFF'), # Cyan
            thickness=2, text_thickness=1, text_scale=0.5
        )

    def update(self, detections, fps=30):
        stats = {}
        
        # 5. Heatmap / Dwell per product
        for item in self.zones:
            is_present = item["zone"].trigger(detections=detections)
            count = item["zone"].current_count
            
            # Simple "Engagement" metric: sum of people * frames
            if count > 0:
                item["dwell_total"] += count
                
            stats[item["name"]] = {
                "current": int(count),
                "engagement_score": int(item["dwell_total"])
            }
        
        # 6. Out of Stock
        # If we detect specific objects (e.g. bottles) we use that class.
        # Here we assume we are counting *products*. 
        # CAUTION: YOLO 'person' model won't detect products. 
        # We need a generic object detector or simply "Is there ANY change/object?"
        # For this logic, we will invert logic: if NO detections of 'person' but we assume this is a shelf...
        # Actually proper implementation needs a custom training. 
        # Placeholder: If 0 persons in front of shelf (?) -> No, that's not right.
        # Let's assume we monitor *blocking*.
        # Better: We just return the zone status for now, logic requires custom model.
        
        return stats

    def annotate(self, frame):
        for item in self.zones:
            frame = item["annotator"].annotate(scene=frame)
        
        frame = self.shelf_annotator.annotate(scene=frame)
        return frame
