import numpy as np
import cv2

# Resolution (Ensure this matches your camera)
FRAME_WIDTH = 1280
FRAME_HEIGHT = 720

# Model
MODEL_PATH = "yolov8n.pt" 
CONFIDENCE_THRESHOLD = 0.3

# Auth
SECRET_KEY = "your_super_secret_key_change_this_in_production"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 300

# --- 1. Total Store Visitors (Footfall) ---
# Line Start and End (x, y)
FOOTFALL_LINE = ((100, 600), (1100, 600)) 

# --- 2. Conversion Tracking (Cash Counter) ---
# Zone where paying customers stand
ZONE_CASH_COUNTER = np.array([
    [800, 100], [1200, 100], [1200, 500], [800, 500]
])

# --- 3. Queue Analytics ---
# Zone for the queue line
ZONE_QUEUE = np.array([
    [750, 500], [1250, 500], [1250, 700], [750, 700]
])
QUEUE_WAIT_THRESHOLD_SEC = 60  # Alert if wait > 60s

# --- 5. & 10. Product Heatmap / Dead Zones ---
# Define multiple product zones
ZONES_PRODUCTS = {
    "Electronics": np.array([[50, 100], [400, 100], [400, 400], [50, 400]]),
    "Clothing": np.array([[450, 100], [750, 100], [750, 400], [450, 400]])
}

# --- 6. Out-of-Stock (ROI) ---
# Region of Interest to monitor for emptiness
# Simple logic: If no object detected here for X time? Or use background subtraction?
# For now, let's assume we count objects (bottles, etc) in this zone.
ZONE_SHELF_A = np.array([[50, 500], [300, 500], [300, 700], [50, 700]])

# --- 7. No-Go Areas ---
# E.g., Staff Room
ZONE_RESTRICTED = np.array([
    [1100, 0], [1280, 0], [1280, 200], [1100, 200]
])

# --- 8. After-Hours Security ---
# Format: HH:MM (24-hour)
STORE_OPEN_TIME = "09:00"
STORE_CLOSE_TIME = "22:00"

# --- 9. Staff Presence ---
# Not relying on Uniform Color for YOLO (unless trained), but can use Class ID if custom model.
# Standard YOLO person class = 0.
# We will assume Staff is anyone in "Staff Zone" or we need a way to distinguish.
# For this demo, let's assume Staff ID logic is placeholder.

# Visuals
COLORS = {
    'entry': (0, 255, 0),
    'exit': (0, 0, 255),
    'alert': (0, 0, 255),
    'zone': (255, 255, 0),
    'text': (255, 255, 255)
}
