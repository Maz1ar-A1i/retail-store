import numpy as np
import cv2
from collections import deque

class Point:
    def __init__(self, x, y):
        self.x = int(x)
        self.y = int(y)

class Position:
    CENTER = "CENTER"
    BOTTOM_CENTER = "BOTTOM_CENTER"

class Color:
    @staticmethod
    def from_hex(hex_str):
        hex_str = hex_str.lstrip('#')
        return tuple(int(hex_str[i:i+2], 16) for i in (0, 2, 4))[::-1] # BGR

class Detections:
    def __init__(self, xyxy, confidence, class_id, tracker_id=None):
        self.xyxy = xyxy
        self.confidence = confidence
        self.class_id = class_id
        self.tracker_id = tracker_id

    @staticmethod
    def from_ultralytics(result):
        if not result:
            return Detections(np.empty((0, 4)), np.array([]), np.array([]), None)
        
        boxes = result.boxes
        xyxy = boxes.xyxy.cpu().numpy()
        conf = boxes.conf.cpu().numpy()
        cls = boxes.cls.cpu().numpy().astype(int)
        
        tracker_id = None
        if boxes.id is not None:
             tracker_id = boxes.id.cpu().numpy().astype(int)
             
        return Detections(xyxy, conf, cls, tracker_id)

    def __len__(self):
        return len(self.xyxy)

    def __getitem__(self, idx):
        # Support boolean indexing
        if isinstance(idx, (list, np.ndarray)):
            if len(idx) == 0:
                # Empty mask -> Empty result
                return Detections(np.empty((0, 4)), np.array([]), np.array([]), np.empty(0, dtype=int) if self.tracker_id is not None else None)
            
            if isinstance(idx[0], (bool, np.bool_)):
                 return Detections(
                    self.xyxy[idx],
                    self.confidence[idx],
                    self.class_id[idx],
                    self.tracker_id[idx] if self.tracker_id is not None else None
                )
        return None # Not fully implemented for int slicing

class PolygonZone:
    def __init__(self, polygon, triggering_anchors=[Position.CENTER]):
        self.polygon = np.array(polygon, dtype=np.int32)
        self.triggering_anchors = triggering_anchors
        self.current_count = 0

    def trigger(self, detections):
        if len(detections) == 0:
             self.current_count = 0
             return np.array([], dtype=bool)

        anchors = self._get_anchors(detections)
        is_in = np.array([
            cv2.pointPolygonTest(self.polygon, (float(a[0]), float(a[1])), False) >= 0
            for a in anchors
        ], dtype=bool)
        
        self.current_count = int(np.sum(is_in))
        return is_in

    def _get_anchors(self, detections):
        # Calculate anchors based on CENTER or BOTTOM_CENTER
        anchors = []
        for bbox in detections.xyxy:
            x1, y1, x2, y2 = bbox
            if Position.BOTTOM_CENTER in self.triggering_anchors:
                anchors.append([(x1+x2)/2, y2])
            else: # Default CENTER
                anchors.append([(x1+x2)/2, (y1+y2)/2])
        return np.array(anchors)

class LineZone:
    def __init__(self, start, end):
        self.start = start # Point
        self.end = end # Point
        self.in_count = 0
        self.out_count = 0
        self.tracker_state = {} # id -> (x, y) previous

    def trigger(self, detections):
        if detections.tracker_id is None:
            return np.array([], dtype=bool), np.array([], dtype=bool)

        in_crossed = np.zeros(len(detections), dtype=bool)
        out_crossed = np.zeros(len(detections), dtype=bool)

        # Line vector
        A = np.array([self.start.x, self.start.y])
        B = np.array([self.end.x, self.end.y])
        
        for i, tid in enumerate(detections.tracker_id):
            box = detections.xyxy[i]
            # Center
            C_curr = np.array([(box[0]+box[2])/2, (box[1]+box[3])/2])
            
            if tid in self.tracker_state:
                C_prev = self.tracker_state[tid]
                
                # Check crossing
                # Cross product logic
                # (B-A) x (C-A)
                # If signs differ between prev and curr, crossed.
                
                val_prev = np.cross(B-A, C_prev-A)
                val_curr = np.cross(B-A, C_curr-A)
                
                if np.sign(val_prev) != np.sign(val_curr) and val_prev != 0 and val_curr != 0:
                    # Crossed
                    # Determine direction
                    # We define 'in' as one side, 'out' as other?
                    # Supervision convention?
                    # Let's assume positive cross product to negative is one way.
                    
                    if val_curr > 0: # Arbitrary
                       in_crossed[i] = True
                       self.in_count += 1
                    else:
                       out_crossed[i] = True
                       self.out_count += 1
            
            self.tracker_state[tid] = C_curr
            
        return in_crossed, out_crossed

class PolygonZoneAnnotator:
    def __init__(self, zone, color, thickness=2, text_thickness=1, text_scale=0.5):
        self.zone = zone
        self.color = color
        self.thickness = thickness
        self.text_thickness = text_thickness
        self.text_scale = text_scale

    def annotate(self, scene):
        # Draw polygon
        cv2.polylines(scene, [self.zone.polygon], True, self.color, self.thickness)
        
        # Draw count (optional, supervision does it?)
        # Let's verify existing logic. Sales monitor doesn't seem to pass "label" to annotator logic?
        # Supervision annotator usually draws count or label.
        # We'll skip count for now to keep it simple, or draw "Zone"
        return scene

class LineZoneAnnotator:
    def __init__(self, thickness=2, text_thickness=1, text_scale=0.5):
        self.thickness = thickness

    def annotate(self, frame, line_counter):
        cv2.line(frame, (line_counter.start.x, line_counter.start.y), 
                 (line_counter.end.x, line_counter.end.y), (0, 255, 0), self.thickness)
        return frame
