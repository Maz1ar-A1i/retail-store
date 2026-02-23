from src.utils import supervision_stub as sv
from .. import config
from ..database import DatabaseManager
import cv2
import numpy as np
from ultralytics import YOLO
import json

class Zone:
    """
    Represents a polygon zone for IN/OUT counting.
    """
    def __init__(self, zone_id, db_zone_id, polygon, ztype, name="Zone", cam_id=None, db=None):
        self.id = zone_id
        self.db_zone_id = db_zone_id  # Database zone ID
        self.polygon = np.array(polygon, np.int32)
        self.type = ztype  # 'in' or 'out'
        self.name = name
        self.cam_id = cam_id
        self.db = db
        self.color = (0, 255, 0) if ztype == 'in' else (0, 0, 255)
        # Track IDs currently inside the zone
        self.current_tracks = set()
        self.count = 0

    def check_tracks(self, tracks):
        """
        Check which tracks are inside the zone and count new entries.
        tracks: list of (track_id, center_x, center_y)
        """
        frame_tracks = set()
        
        for tid, cx, cy in tracks:
            # Check if point is inside polygon
            # measureDist=False returns +1 (inside), -1 (outside), 0 (edge)
            result = cv2.pointPolygonTest(self.polygon, (cx, cy), False)
            
            if result >= 0:  # Inside or on edge
                frame_tracks.add(tid)
                # If this track was NOT previously inside, increment count
                if tid not in self.current_tracks:
                    self.count += 1
                    # Log to database
                    if self.db and self.cam_id and self.db_zone_id:
                        try:
                            self.db.log_footfall_event(self.cam_id, self.db_zone_id, self.type, tid)
                            print(f"Zone {self.name} ({self.type}): Counted Track {tid}")
                        except Exception as e:
                            print(f"Error logging footfall event: {e}")
        
        # Update state
        self.current_tracks = frame_tracks


class TrafficMonitor:
    """
    Handles Use Case 1 (Footfall) and 4 (Peak Hours).
    Now supports both line-based and zone-based counting.
    """
    def __init__(self, db: DatabaseManager, zones: list, cam_id=None, model=None):
        self.db = db
        self.cam_id = cam_id
        self.line_zone = None
        self.polygon_zones = []  # List of Zone objects
        self.annotator = sv.LineZoneAnnotator(thickness=2, text_thickness=1, text_scale=0.5)
        
        # Use shared YOLO model from CameraManager
        self.model = model
        if not self.model:
            print("Traffic Monitor: No YOLO model provided. Zone-based tracking disabled.")
        
        # Parse zones
        for z in zones:
            zone_type = z['type']
            
            # Line-based zone
            if zone_type == 'traffic_line':
                try:
                    pts = json.loads(z['points'])
                    if len(pts) >= 2:
                        start = sv.Point(int(pts[0][0]), int(pts[0][1]))
                        end = sv.Point(int(pts[1][0]), int(pts[1][1]))
                        self.line_zone = sv.LineZone(start=start, end=end)
                        self.line_zone_db_id = z['id']
                        print(f"Traffic Monitor: Using dynamic line {z['name']}")
                except Exception as e:
                    print(f"Error parsing traffic line: {e}")
            
            # Polygon-based zones (IN/OUT)
            elif zone_type in ['traffic_zone_in', 'traffic_zone_out']:
                try:
                    pts = json.loads(z['points'])
                    if len(pts) >= 3:  # Polygon needs at least 3 points
                        ztype = 'in' if zone_type == 'traffic_zone_in' else 'out'
                        zone_obj = Zone(
                            zone_id=len(self.polygon_zones),
                            db_zone_id=z['id'],
                            polygon=pts,
                            ztype=ztype,
                            name=z['name'],
                            cam_id=self.cam_id,
                            db=self.db
                        )
                        self.polygon_zones.append(zone_obj)
                        print(f"Traffic Monitor: Added {ztype.upper()} zone '{z['name']}'")
                except Exception as e:
                    print(f"Error parsing polygon zone: {e}")
        
        if not self.line_zone and not self.polygon_zones:
            print("Traffic Monitor: No zones defined. Footfall disabled.")

    def update(self, detections, frame=None):
        """
        Update footfall counts.
        Returns: (in_count, out_count)
        """
        line_in, line_out = 0, 0
        zone_in, zone_out = 0, 0
        
        # Line-based counting
        if self.line_zone:
            cross_result = self.line_zone.trigger(detections=detections)
            in_crossed, out_crossed = cross_result
            
            for _ in range(in_crossed.sum()):
                if self.cam_id and hasattr(self, 'line_zone_db_id'):
                    self.db.log_footfall_event(self.cam_id, self.line_zone_db_id, 'in', None)
            
            for _ in range(out_crossed.sum()):
                if self.cam_id and hasattr(self, 'line_zone_db_id'):
                    self.db.log_footfall_event(self.cam_id, self.line_zone_db_id, 'out', None)
            
            line_in = int(self.line_zone.in_count)
            line_out = int(self.line_zone.out_count)
        
        # Zone-based counting with YOLO tracking
        if self.polygon_zones and self.model and frame is not None:
            try:
                # Track objects
                results = self.model.track(frame, persist=True, verbose=False, classes=[0], tracker="botsort.yaml")
                
                current_tracks = []
                
                if results and results[0].boxes and results[0].boxes.id is not None:
                    boxes = results[0].boxes.xyxy.cpu().numpy()
                    track_ids = results[0].boxes.id.int().cpu().tolist()
                    
                    for box, track_id in zip(boxes, track_ids):
                        x1, y1, x2, y2 = box
                        cx = int((x1 + x2) / 2)
                        cy = int((y1 + y2) / 2)
                        current_tracks.append((track_id, cx, cy))
                
                # Update all zones
                for zone in self.polygon_zones:
                    zone.check_tracks(current_tracks)
                    if zone.type == 'in':
                        zone_in += zone.count
                    elif zone.type == 'out':
                        zone_out += zone.count
            
            except Exception as e:
                print(f"Error in zone-based tracking: {e}")
        
        # Return combined counts
        total_in = line_in + zone_in
        total_out = line_out + zone_out
        
        return total_in, total_out

    def annotate(self, frame):
        """
        Draw zones and counts on frame.
        """
        # Annotate line zone
        if self.line_zone:
            self.annotator.annotate(frame=frame, line_counter=self.line_zone)
        
        # Annotate polygon zones
        for zone in self.polygon_zones:
            # Create semi-transparent overlay for fill
            overlay = frame.copy()
            
            # Fill polygon with semi-transparent color
            fill_color = (0, 200, 0) if zone.type == 'in' else (0, 0, 200)  # BGR format
            cv2.fillPoly(overlay, [zone.polygon], fill_color)
            
            # Blend overlay with original frame (30% opacity)
            cv2.addWeighted(overlay, 0.3, frame, 0.7, 0, frame)
            
            # Draw polygon outline
            cv2.polylines(frame, [zone.polygon], True, zone.color, 3)
            
            # Draw count label in zone center
            moments = cv2.moments(zone.polygon)
            if moments["m00"] != 0:
                cX = int(moments["m10"] / moments["m00"])
                cY = int(moments["m01"] / moments["m00"])
                label = f"{zone.type.upper()}: {zone.count}"
                
                # Draw text background for better visibility
                (text_width, text_height), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.7, 2)
                cv2.rectangle(frame, (cX - 50, cY - 20), (cX + text_width - 30, cY + 10), (0, 0, 0), -1)
                
                # Draw text
                cv2.putText(frame, label, (cX - 45, cY), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
        
        return frame
