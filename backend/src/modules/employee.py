import cv2
import time
import math
import numpy as np
try:
    import mediapipe as mp
    try:
        import mediapipe.solutions
    except ImportError:
        pass
except ImportError:
    mp = None
    
import supervision as sv
from .. import config
from ..database import DatabaseManager

# --- Helper Classes from Activity Repo ---

class PersonState:
    def __init__(self, person_id):
        self.person_id = person_id
        self.mobile_active_time = 0.0
        self.last_seen_time = time.time()
        self.is_using_mobile = False
        self.consecutive_active_frames = 0
        self.phone_box = None
        
        # Idle State
        self.state_history = [] # "WORKING" or "IDLE"
        self.prev_hand_landmarks = None
        self.centroid_history = [] # List of (x, y, timestamp)
        self.is_idle = False
        self.idle_alert_sent = False
        self.idle_since = 0

        # Sleep State
        self.is_sleeping = False
        self.sleep_duration = 0
        self.start_close_time = None
        self.blink_timestamps = []
        self.is_eyes_closed = False
        
        # GupShup / Mobile Alert state
        self.mar_history = []
        self.mobile_alert_sent = False

    def update_mobile(self, is_active, dt):
        if is_active:
            self.mobile_active_time += dt
        else:
            self.mobile_active_time = max(0, self.mobile_active_time - dt * 2)
        
        if self.mobile_active_time >= 1.5:
            self.is_using_mobile = True
            self.mobile_active_time = 2.0
        elif self.mobile_active_time < 0.5:
            self.is_using_mobile = False

# --- Detector Logic ---

def calculate_distance(p1, p2):
    return math.sqrt((p1[0] - p2[0])**2 + (p1[1] - p2[1])**2)

def calculate_ear(eye_points):
    # eye_points: list of (x, y)
    # EAR = (|p2-p6| + |p3-p5|) / (2 * |p1-p4|)
    A = calculate_distance(eye_points[1], eye_points[5])
    B = calculate_distance(eye_points[2], eye_points[4])
    C = calculate_distance(eye_points[0], eye_points[3])
    if C == 0: return 0
    return (A + B) / (2.0 * C)

def get_head_pose(shape, w, h):
    # Simplified head pose estimation
    # 33 (Nose tip), 263 (Right eye), 33 (Left eye), 61 (Mouth left), 291 (Mouth right), 199 (Chin)
    # For robust pose, we need PnP. Here we use heuristics or just return 0 if complicated.
    # Given requirements, let's use a very simple heuristic for "Looking at Screen" (Pitch/Yaw)
    # We will assume if Nose is centered between eyes and ears, it's frontal.
    return 0, 0, 0 # Placeholder for now to avoid PnP complexity errors without calibration matrix

class EmployeeMonitor:
    """
    Handles Use Case: Staff Monitoring (Mobile, Sleep, Idle, GupShup)
    """
    def __init__(self, db: DatabaseManager):
        self.db = db
        self.states = {} # person_id -> PersonState
        self.interaction_timers = {} # pair (id1, id2) -> time_started
        self.gathering_alerts_sent = set() # pair -> bool
        
        # MediaPipe Init
        self.mp_hands = mp.solutions.hands
        self.hands = self.mp_hands.Hands(
            static_image_mode=False,
            max_num_hands=4,
            min_detection_confidence=0.5,
            min_tracking_confidence=0.5
        )
        self.mp_face_mesh = mp.solutions.face_mesh
        self.face_mesh = self.mp_face_mesh.FaceMesh(
            max_num_faces=4,
            refine_landmarks=True,
            min_detection_confidence=0.5,
            min_tracking_confidence=0.5
        )
        self.mp_pose = mp.solutions.pose
        self.pose = self.mp_pose.Pose(
            static_image_mode=False,
            min_detection_confidence=0.5,
            min_tracking_confidence=0.5
        )
        
        self.prev_time = time.time()

    def update(self, frame, detections, phone_detections=None):
        """
        Main update loop.
        detections: sv.Detections (people)
        phone_detections: list of [x1, y1, x2, y2, conf] (phones - if available from YOLO)
        """
        current_time = time.time()
        dt = current_time - self.prev_time
        self.prev_time = current_time
        
        h, w = frame.shape[:2]
        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        
        # 1. MediaPipe Inference
        hand_results = self.hands.process(rgb_frame)
        face_results = self.face_mesh.process(rgb_frame)
        pose_results = self.pose.process(rgb_frame) # Pose is usually single person, might need multi-pose or crop
        
        # Process Hand Boxes
        hand_boxes = []
        if hand_results.multi_hand_landmarks:
            for hl in hand_results.multi_hand_landmarks:
                x_min, y_min = w, h
                x_max, y_max = 0, 0
                for lm in hl.landmark:
                    cx, cy = int(lm.x * w), int(lm.y * h)
                    x_min = min(x_min, cx)
                    y_min = min(y_min, cy)
                    x_max = max(x_max, cx)
                    y_max = max(y_max, cy)
                pad = 20
                hand_boxes.append([max(0, x_min-pad), max(0, y_min-pad), min(w, x_max+pad), min(h, y_max+pad)])

        # Process Face Boxes + Landmarks
        faces_data = []
        if face_results.multi_face_landmarks:
            for fl in face_results.multi_face_landmarks:
                x_min, y_min = w, h
                x_max, y_max = 0, 0
                pixels = []
                for lm in fl.landmark:
                    cx, cy = int(lm.x * w), int(lm.y * h)
                    pixels.append((cx, cy))
                    x_min = min(x_min, cx)
                    y_min = min(y_min, cy)
                    x_max = max(x_max, cx)
                    y_max = max(y_max, cy)
                faces_data.append({"rect": (x_min, y_min, x_max, y_max), "pixels": pixels})

        # 2. Match MediaPipe Data to Tracker IDs (People)
        # We need to update state for each tracked person
        alerts = []
        
        if detections.tracker_id is None:
            return {"alerts": []}
            
        for i, tracker_id in enumerate(detections.tracker_id):
            if tracker_id not in self.states:
                self.states[tracker_id] = PersonState(tracker_id)
            
            state = self.states[tracker_id]
            state.last_seen_time = current_time
            
            # Person BBox
            xyxy = detections.xyxy[i]
            x1, y1, x2, y2 = map(int, xyxy)
            p_center = ((x1+x2)/2, (y1+y2)/2)
            
            # --- A. Mobile Usage Detection ---
            # Simplified: If we found phone detections from YOLO?
            # Assuming phone_detections is passed. For now, we don't have a phone class in standard YOLOv8n (only person, etc?)
            # Standard YOLOv8n (COCO) has 'cell phone' (id 67).
            
            # Mobile Logic
            is_mobile_active_frame = False
            if phone_detections:
                 # Find closest phone
                 closest_phone = None
                 min_dist = 9999
                 for px1, py1, px2, py2, conf in phone_detections:
                     pcx, pcy = (px1+px2)/2, (py1+py2)/2
                     dist = calculate_distance(p_center, (pcx, pcy))
                     if dist < min_dist:
                         min_dist = dist
                         closest_phone = (px1, py1, px2, py2)
                 
                 # Heuristic: Phone must be "on" the person (dist < Width/2 or overlapping)
                 p_w = x2 - x1
                 if closest_phone and min_dist < p_w:
                     # Check overlap with Hands or Face
                     # Simplified: If phone is near face (calling) or hands (texting)
                     is_mobile_active_frame = True # Just proximity for now
            
            state.update_mobile(is_mobile_active_frame, dt)
            if state.is_using_mobile:
                if not state.mobile_alert_sent:
                    alerts.append(f"Mobile Usage: Staff {tracker_id}")
                    self.db.log_event("staff_violation", f"mobile_usage_id_{tracker_id}")
                    state.mobile_alert_sent = True
            else:
                state.mobile_alert_sent = False

            # --- B. Sleep Detection ---
            # Match person to Face Landmarks
            best_face_idx = -1
            min_face_dist = 9999
            for f_idx, fdata in enumerate(faces_data):
                fr = fdata["rect"]
                fcx, fcy = (fr[0]+fr[2])/2, (fr[1]+fr[3])/2
                dist = calculate_distance(p_center, (fcx, fcy))
                if dist < 100: # Pixel threshold
                    if dist < min_face_dist:
                        min_face_dist = dist
                        best_face_idx = f_idx
            
            if best_face_idx != -1:
                pixels = faces_data[best_face_idx]["pixels"]
                start_l, end_l = 33, 133 # Eye corners left/right approximations for 468?
                # Using indices from SleepDetector.py
                left_eye = [pixels[idx] for idx in [33, 160, 158, 133, 153, 144]]
                right_eye = [pixels[idx] for idx in [362, 385, 387, 263, 373, 380]]
                
                left_ear = calculate_ear(left_eye)
                right_ear = calculate_ear(right_eye)
                avg_ear = (left_ear + right_ear) / 2.0
                
                if avg_ear < 0.25: # Closed
                    if not state.is_eyes_closed:
                        state.is_eyes_closed = True
                        state.start_close_time = current_time
                    
                    duration = current_time - state.start_close_time
                    if duration > 10.0: # Sleeping > 10s
                        if not state.is_sleeping:
                             state.is_sleeping = True
                             alerts.append(f"Sleeping: Staff {tracker_id}")
                             self.db.log_event("staff_violation", f"sleeping_id_{tracker_id}")
                else:
                    state.is_eyes_closed = False
                    state.is_sleeping = False
                    state.start_close_time = None

            # --- C. Idle Detection (Simple Movement) ---
            # Track centroid movement over the last 10 seconds
            state.centroid_history.append((p_center[0], p_center[1], current_time))
            # Remove old history > 10s
            state.centroid_history = [pt for pt in state.centroid_history if current_time - pt[2] <= 10.0]
            
            if len(state.centroid_history) > 10: # ensure we have some data
                xs = [pt[0] for pt in state.centroid_history]
                ys = [pt[1] for pt in state.centroid_history]
                max_dist = math.sqrt((max(xs) - min(xs))**2 + (max(ys) - min(ys))**2)
                
                # If moved less than 20 pixels in 10 seconds, consider idle
                if max_dist < 20.0:
                    if not state.is_idle:
                        state.is_idle = True
                        state.idle_since = current_time
                    elif current_time - state.idle_since > 10.0 and not state.idle_alert_sent:
                        alerts.append(f"Idle: Staff {tracker_id}")
                        self.db.log_event("staff_violation", f"idle_id_{tracker_id}")
                        state.idle_alert_sent = True
                else:
                    state.is_idle = False
                    state.idle_alert_sent = False
                    state.idle_since = 0

        # --- D. Talking / Gathering Detection (GupShup) ---
        # Compare distances between all pairs of active tracked people
        active_ids = list(self.states.keys())
        current_pairs = set()
        for i in range(len(active_ids)):
            for j in range(i + 1, len(active_ids)):
                id1, id2 = active_ids[i], active_ids[j]
                
                # Get last known center points (most recent in history)
                hist1 = self.states[id1].centroid_history
                hist2 = self.states[id2].centroid_history
                
                if not hist1 or not hist2:
                    continue
                    
                pt1, pt2 = hist1[-1], hist2[-1]
                dist = calculate_distance((pt1[0], pt1[1]), (pt2[0], pt2[1]))
                
                # If within interaction distance (e.g., 150 pixels)
                if dist < 150.0:
                    pair = tuple(sorted([id1, id2]))
                    current_pairs.add(pair)
                    
                    if pair not in self.interaction_timers:
                        self.interaction_timers[pair] = current_time
                    
                    duration = current_time - self.interaction_timers[pair]
                    if duration > 15.0 and pair not in self.gathering_alerts_sent:
                        alerts.append(f"Talking/Gathering: Staff {id1} & {id2}")
                        self.db.log_event("staff_violation", f"gathering_{id1}_{id2}")
                        self.gathering_alerts_sent.add(pair)
                        
        # Clean up old interaction timers for pairs that broke apart
        expired_pairs = [p for p in self.interaction_timers if p not in current_pairs]
        for p in expired_pairs:
            del self.interaction_timers[p]
            if p in self.gathering_alerts_sent:
                self.gathering_alerts_sent.remove(p)

        # Cleanup
        to_remove = []
        for pid, st in self.states.items():
            if current_time - st.last_seen_time > 5.0:
                to_remove.append(pid)
        for pid in to_remove:
            del self.states[pid]

        # Serializable states for API
        serialized_states = {}
        # Pre-calculate who is talking for serialization
        talking_ids = set()
        for pair in self.interaction_timers:
             if current_time - self.interaction_timers[pair] > 15.0:
                 talking_ids.add(pair[0])
                 talking_ids.add(pair[1])
                 
        for pid, st in self.states.items():
            serialized_states[int(pid)] = {
                "person_id": int(st.person_id),
                "is_using_mobile": bool(st.is_using_mobile),
                "is_active": not bool(st.is_idle),
                "is_sleeping": bool(st.is_sleeping),
                "is_eyes_closed": bool(st.is_eyes_closed),
                "is_idle": bool(st.is_idle),
                "is_talking": (int(pid) in talking_ids)
            }

        return {"alerts": alerts, "states": serialized_states}

    def annotate(self, frame):
        # Annotate Alerts using standard CV2
        for pid, state in self.states.items():
            if state.is_using_mobile:
                # Find recent bbox? We don't store bbox in state, need to pass it or store it.
                # Ideally annotate takes detections too.
                # For now, we rely on main loop to draw generic boxes, or we just overlay text.
                pass
        return frame
