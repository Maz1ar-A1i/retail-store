from src.utils import supervision_stub as sv
from .. import config
from ..database import DatabaseManager

class TrafficMonitor:
    """
    Handles Use Case 1 (Footfall) and 4 (Peak Hours).
    """
    def __init__(self, db: DatabaseManager, zones: list):
        self.db = db
        self.line_zone = None
        self.annotator = sv.LineZoneAnnotator(thickness=2, text_thickness=1, text_scale=0.5)
        
        # Determine Line from Zones
        import json
        for z in zones:
            if z['type'] == 'traffic_line':
                try:
                    pts = json.loads(z['points'])
                    if len(pts) >= 2:
                        start = sv.Point(int(pts[0][0]), int(pts[0][1]))
                        end = sv.Point(int(pts[1][0]), int(pts[1][1]))
                        self.line_zone = sv.LineZone(start=start, end=end)
                        print(f"Traffic Monitor: Using dynamic line {z['name']}")
                        break # Only 1 line supported for now per cam
                except Exception as e:
                    print(f"Error parsing traffic line: {e}")

        # Fallback (optional, or just do nothing if no line)
        if not self.line_zone:
            print("Traffic Monitor: No line defined. Footfall disabled.")

    def update(self, detections):
        """
        Update footfall counts.
        """
        if not self.line_zone:
             return 0, 0

        # Trigger line crossing
        cross_result = self.line_zone.trigger(detections=detections)
        
        # Log to DB if entry happened
        in_crossed, out_crossed = cross_result
        
        for _ in range(in_crossed.sum()):
             self.db.log_event("footfall_in", 1)
              
        for _ in range(out_crossed.sum()):
             self.db.log_event("footfall_out", 1)

        return int(self.line_zone.in_count), int(self.line_zone.out_count)

    def annotate(self, frame):
        if self.line_zone:
            self.annotator.annotate(frame=frame, line_counter=self.line_zone)
        return frame
