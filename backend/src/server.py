import cv2
from fastapi import FastAPI, Response, HTTPException, Query
from fastapi.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import time
import threading

# Core
from src import config
from src.database import DatabaseManager
from src.camera_manager import CameraManager

app = FastAPI()

# Enable CORS for React Frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global State
manager = CameraManager()

# Load initial cameras from DB on startup
# We delay slightly to ensure DB ready or do it here.
manager.load_cameras_from_db()

# --- Pydantic Models ---
class CameraInput(BaseModel):
    name: str
    source: str # URL or "0", "1"
    type: str = "rtsp" # or "webcam"
    features: list[str] = []

class ZoneInput(BaseModel):
    name: str
    type: str
    points: str # JSON string of points

class ReportRequest(BaseModel):
    pass # No fields needed currently

# --- Endpoints ---

@app.get("/cameras")
def get_cameras():
    return manager.db.get_cameras()

@app.post("/cameras")
def add_camera(cam: CameraInput):
    # Join features list to command separated string
    features_str = ",".join(cam.features)
    new_id = manager.add_camera(cam.name, cam.source, cam.type, features_str)
    return {"status": "success", "id": new_id, "message": f"Camera {cam.name} added."}

@app.delete("/cameras/{cam_id}")
def delete_camera(cam_id: int):
    manager.delete_camera(cam_id)
    return {"status": "success", "message": f"Camera {cam_id} deleted."}

# --- Zone Endpoints ---
@app.get("/cameras/{cam_id}/zones")
def get_zones(cam_id: int):
    return manager.db.get_zones(cam_id)

@app.post("/cameras/{cam_id}/zones")
def add_zone(cam_id: int, zone: ZoneInput):
    new_id = manager.db.add_zone(cam_id, zone.name, zone.type, zone.points)
    # If camera is running, we might want to reload it? 
    # For now, user has to restart camera to apply changes, as per requirements ("Cameras can be started/stopped without reconfiguring" -> implies explicit control)
    return {"status": "success", "id": new_id, "message": "Zone added"}

@app.delete("/zones/{zone_id}")
def delete_zone(zone_id: int):
    manager.db.delete_zone(zone_id)
    return {"status": "success", "message": "Zone deleted"}

# --- Control Endpoints ---
@app.post("/cameras/{cam_id}/start")
def start_camera(cam_id: int):
    manager.start_camera(cam_id)
    manager.db.update_camera_status(cam_id, True)
    return {"status": "success", "message": f"Camera {cam_id} started"}

@app.post("/cameras/{cam_id}/stop")
def stop_camera(cam_id: int):
    manager.stop_camera(cam_id)
    manager.db.update_camera_status(cam_id, False)
    return {"status": "success", "message": f"Camera {cam_id} stopped"}

@app.get("/stats")
def get_stats():
    return manager.get_all_stats()

@app.get("/cameras/{cam_id}/stats")
def get_camera_stats(cam_id: int):
    # Fetch specific stats from camera manager
    if cam_id not in manager.cameras:
        raise HTTPException(status_code=404, detail="Camera not active")
    
    with manager.cameras[cam_id].lock:
        return manager.cameras[cam_id].stats

@app.get("/alerts")
def get_alerts():
    return manager.get_latest_alerts()

def generate_frames(cam_id):
    while True:
        frame = manager.get_frame(cam_id)
        if frame is None:
            time.sleep(0.1)
            continue
        
        try:
            ret, buffer = cv2.imencode('.jpg', frame)
            if ret:
                frame_bytes = buffer.tobytes()
                yield (b'--frame\r\n'
                       b'Content-Type: image/jpeg\r\n\r\n' + frame_bytes + b'\r\n')
        except Exception as e:
            print(f"Error encoding frame for cam {cam_id}: {e}")
            time.sleep(0.1)

        time.sleep(0.033) # 30 FPS cap

@app.get("/video_feed")
def video_feed(id: int = Query(..., description="Camera ID")):
    # Check if cam exists active?
    if id not in manager.cameras:
        # If not active/exists, maybe return 404 or a placeholder image logic?
        # For now, streaming response might just hang or close.
        # Let's try to stream, generate_frames handles None.
        pass
    return StreamingResponse(generate_frames(id), media_type="multipart/x-mixed-replace; boundary=frame")

@app.get("/report/csv")
def export_csv_report():
    import io
    import csv
    
    # Generate CSV in memory
    output = io.StringIO()
    writer = csv.writer(output)
    
    # 1. Header
    writer.writerow(["Report Generated", time.strftime("%Y-%m-%d %H:%M:%S")])
    writer.writerow([])
    
    # 2. Camera Summary
    writer.writerow(["Camera ID", "Name", "Modules Enabled", "Traffic In", "Traffic Out", "Sales Visits", "Queue Len", "Security Alerts Count"])
    
    for cam_id, cam in manager.cameras.items():
        with cam.lock:
            stats = cam.stats
            features = ",".join(cam.features)
            
            # Extract metrics
            t_in = stats.get("traffic", {}).get("in", 0)
            t_out = stats.get("traffic", {}).get("out", 0)
            s_visits = stats.get("sales", {}).get("cash_visits", 0)
            q_len = stats.get("sales", {}).get("queue_length", 0)
            alert_count = len(cam.alerts) # All history in memory
            
            writer.writerow([cam_id, cam.name, features, t_in, t_out, s_visits, q_len, alert_count])
            
    writer.writerow([])
    
    # 3. Recent Alerts
    writer.writerow(["Recent Alerts Log"])
    writer.writerow(["Time", "Camera", "Message"])
    all_alerts = manager.get_latest_alerts() # Already sorted
    for a in all_alerts:
        writer.writerow([a['time'], a.get('cam_name', 'Unknown'), a['msg']])
        
    output.seek(0)
    
    # Return as download
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=detcount_report_{time.strftime('%Y%m%d_%H%M%S')}.csv"}
    )

@app.post("/report/generate")
def generate_report():
    # Deprecated for now, using CSV export
    return {"status": "success", "message": "Use /report/csv for download."}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
