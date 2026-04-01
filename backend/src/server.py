import cv2
import sys
import os
import signal
import threading
from pathlib import Path
from fastapi import FastAPI, Response, HTTPException, Query, Depends, status
from fastapi.responses import StreamingResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel
import time
import asyncio
from typing import List, Optional
from fastapi import FastAPI, Response, HTTPException, Query, Depends, status, Request
import sys
import traceback

# GLOBAL EXCEPTION HANDLING to log crashes before process termination
def _global_exception_handler(exctype, value, tb):
    with open("crash.log", "a") as f:
        f.write(f"\n--- CRASH LOG {time.strftime('%Y-%m-%d %H:%M:%S')} ---\n")
        traceback.print_exception(exctype, value, tb, file=f)
    # Default behavior
    sys.__excepthook__(exctype, value, tb)

sys.excepthook = _global_exception_handler

# For Threads
import threading
def _thread_exception_handler(args):
    with open("crash.log", "a") as f:
        f.write(f"\n--- THREAD CRASH LOG {time.strftime('%Y-%m-%d %H:%M:%S')} ---\n")
        traceback.print_exception(args.exc_type, args.exc_value, args.exc_traceback, file=f)
    # Default behavior
    print(f"Thread Error: {args.exc_value}", file=sys.stderr)

threading.excepthook = _thread_exception_handler

# Core
from src import config
from src.database import DatabaseManager
from src.camera_manager import CameraManager
from src.auth import get_current_user, create_access_token, verify_password, get_password_hash

from contextlib import asynccontextmanager

# ---------------------------------------------------------------------------
# Robust base directory resolution for both dev and Nuitka onefile mode.
#
# Nuitka --onefile extracts payload to a TEMP directory at runtime.
# Inside that temp dir, __file__ = "<temp>/src/server.py"
# So data files land at "<temp>/frontend/dist/" and "<temp>/yolov8n.pt" etc.
#
# We search multiple candidate base dirs and pick the first one that actually
# has frontend/dist/index.html in it.
# ---------------------------------------------------------------------------
def _find_base_dir() -> Path:
    _script = Path(__file__).resolve()   # .../src/server.py (temp OR dev)
    candidates = [
        _script.parent,                  # compiled: <temp>/  (Nuitka puts __file__ here directly)
        _script.parent.parent,           # dev: backend/  | compiled: one level up
        _script.parent.parent.parent,    # dev: project root
        Path(sys.argv[0]).resolve().parent,  # next to the .exe
        Path(os.getcwd()),               # current working directory
    ]
    for c in candidates:
        if (c / "frontend" / "dist" / "index.html").exists():
            return c
    # Fallback — return the most likely candidate and let the warning fire
    fallback = _script.parent
    return fallback

_BASE_DIR = _find_base_dir()
FRONTEND_DIST = _BASE_DIR / "frontend" / "dist"


# Global State - initialized during startup
manager = None
_shutdown_event = asyncio.Event() if sys.platform != 'win32' else None

def _signal_handler(signum, frame):
    """Handle SIGTERM and SIGINT for graceful shutdown in Docker"""
    print(f"[SERVER] Received signal {signum}, initiating graceful shutdown...")
    if manager:
        try:
            manager.shutdown()
            print("[SERVER] CameraManager shutdown complete")
        except Exception as e:
            print(f"[SERVER] Error during shutdown: {e}")
    sys.exit(0)

# Register signal handlers for graceful shutdown (Linux/Mac/Docker)
if hasattr(signal, 'SIGTERM'):
    signal.signal(signal.SIGTERM, _signal_handler)
if hasattr(signal, 'SIGINT'):
    signal.signal(signal.SIGINT, _signal_handler)

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    global manager
    manager = CameraManager()  # Initialize here, not at module load
    # Initialize DB Tables once
    manager.db.create_tables()
    # Load initial cameras from DB on startup
    manager.load_cameras_from_db()
    yield
    # Shutdown
    if manager:
        try:
            manager.shutdown()
        except Exception as e:
            print(f"[ERROR] Error during shutdown: {e}")

app = FastAPI(lifespan=lifespan)

# Enable CORS for React Frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------------
# Mount static assets (CSS, JS, images) — this is a StaticFiles mount,
# NOT a route, so it doesn't interfere with GET route matching.
# The SPA catch-all GET routes are registered at the BOTTOM of this file,
# AFTER all API routes, so API routes always take priority.
# ---------------------------------------------------------------------------
if FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIST / "assets")), name="assets")
else:
    print(f"[WARNING] Frontend dist not found at {FRONTEND_DIST}. Frontend will NOT be served.")
    print("          Run: cd frontend && npm run build   before compiling with Nuitka.")

# --- Pydantic Models ---
class CameraInput(BaseModel):
    name: str
    source: str # URL or "0", "1"
    type: str = "rtsp" # or "webcam"
    features: list[str] = []
    store_id: Optional[int] = None # Admin can set this
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    is_continuous: bool = True

class ZoneInput(BaseModel):
    name: str
    type: str
    points: str # JSON string of points
    expected_count: Optional[int] = None

class UserCreate(BaseModel):
    username: str
    password: str
    role: str # admin, store_user, employee
    store_id: Optional[int] = None

class StoreCreate(BaseModel):
    name: str

class StoreSubscriptionUpdate(BaseModel):
    status: str # 'active' or 'inactive'

class RegisterInput(BaseModel):
    username: str
    password: str
    store_name: str

class Token(BaseModel):
    access_token: str
    token_type: str

# --- Health Check Endpoint (for Docker healthcheck) ---

@app.get("/health")
async def health_check():
    """Simple health check endpoint for Docker container monitoring"""
    try:
        # Check if camera manager is initialized
        if manager is None:
            return {"status": "initializing", "timestamp": time.strftime("%Y-%m-%d %H:%M:%S")}
        
        # Check if at least one camera is running
        running_cameras = sum(1 for cam in manager.cameras.values() if cam.is_running)
        
        return {
            "status": "healthy",
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "cameras_total": len(manager.cameras),
            "cameras_running": running_cameras
        }
    except Exception as e:
        print(f"[HEALTH] Error: {e}")
        return {"status": "unhealthy", "error": str(e), "timestamp": time.strftime("%Y-%m-%d %H:%M:%S")}

# --- Auth Endpoints ---

@app.post("/token", response_model=Token)
async def login_for_access_token(form_data: OAuth2PasswordRequestForm = Depends()):
    db = DatabaseManager()
    user = db.get_user_by_username(form_data.username)
    
    if not user or not verify_password(form_data.password, user['password_hash']):
        db.close()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Check Subscription Status
    if user['store_id'] is not None:
        store = db.get_store_by_id(user['store_id'])
        if not store or store['subscription_status'] != 'active':
            # Admin can bypass this, but not store users/employees.
            if user['role'] != 'admin':
                db.close()
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Your store's subscription is inactive. Please contact the administrator.",
                )
    
    db.close()
    
    # Create token
    access_token = create_access_token(
        data={"sub": user['username'], "role": user['role'], "store_id": user['store_id']}
    )
    return {"access_token": access_token, "token_type": "bearer"}

@app.post("/public/register")
async def register_new_store_user(data: RegisterInput):
    db = DatabaseManager()
    
    # 1. Check if user exists
    if db.get_user_by_username(data.username):
        db.close()
        raise HTTPException(status_code=400, detail="Username already exists")

    # 2. Check if store exists (optional, maybe allow dup names but usually unique is better)
    # Simple check: ignore for now, allow multiple "Retail Store A" if different users
    
    # 3. Create Store
    # We need a temporary owner ID or create store first? 
    # Current DB schema: store has owner_user_id. User has store_id. Circular dependency?
    # Usually: Create User -> Get ID -> Create Store -> Update User
    
    hashed = get_password_hash(data.password)
    # Create user initially with no store, but role=store_user
    user_id = db.create_user(data.username, hashed, "store_user", None)
    
    if not user_id:
        db.close()
        raise HTTPException(status_code=500, detail="Failed to create user")

    # Create Store
    store_id = db.create_store(data.store_name, user_id)
    
    # Update User with Store ID (Need a method for this, or raw SQL)
    # Adding a quick raw SQL execution here for simplicity as we lack update_user in API, 
    # but ideally should be in DatabaseManager.
    # We will relax DatabaseManager encapsulation slightly for this transaction or just leave it nullable?
    # Better to have it. Let's create a quick raw update via private conn access since db is open.
    cursor = db.conn.cursor()
    cursor.execute("UPDATE users SET store_id = ? WHERE id = ?", (store_id, user_id))
    db.conn.commit()
    
    db.close()
    
    return {"status": "success", "message": "Account created. Please login.", "store_id": store_id}

@app.get("/users/me")
async def read_users_me(current_user: dict = Depends(get_current_user)):
    return {
        "id": current_user["id"],
        "username": current_user["username"],
        "role": current_user["role"],
        "store_id": current_user["store_id"]
    }

@app.post("/users")
async def create_new_user(user: UserCreate, current_user: dict = Depends(get_current_user)):
    # RBAC: Only Admin or StoreUser can create users
    if current_user['role'] == 'employee':
        raise HTTPException(status_code=403, detail="Not authorized")
    
    if current_user['role'] == 'store_user':
        # StoreUser can only create Employees for their store
        if user.role != 'employee':
            raise HTTPException(status_code=403, detail="Store users can only create employees")
        user.store_id = current_user['store_id'] # Force store_id
    
    db = DatabaseManager()
    hashed = get_password_hash(user.password)
    user_id = db.create_user(user.username, hashed, user.role, user.store_id)
    db.close()
    
    if not user_id:
        raise HTTPException(status_code=400, detail="Username already exists")
    
    return {"status": "success", "id": user_id, "username": user.username}

@app.post("/stores")
async def create_new_store(store: StoreCreate, current_user: dict = Depends(get_current_user)):
    if current_user['role'] != 'admin':
        raise HTTPException(status_code=403, detail="Only admins can create stores")
        
    db = DatabaseManager()
    store_id = db.create_store(store.name, current_user['id'])
    db.close()
    
    if not store_id:
        raise HTTPException(status_code=400, detail="Store name likely exists")
        
    return {"status": "success", "id": store_id}

@app.get("/stores")
async def get_all_stores(current_user: dict = Depends(get_current_user)):
    if current_user['role'] != 'admin':
         raise HTTPException(status_code=403, detail="Not authorized")
    
    db = DatabaseManager()
    stores = db.get_all_stores()
    db.close()
    return stores

@app.put("/stores/{store_id}/subscription")
def update_store_subscription(store_id: int, data: StoreSubscriptionUpdate, current_user: dict = Depends(get_current_user)):
    if current_user['role'] != 'admin':
        raise HTTPException(status_code=403, detail="Only admins can update subscriptions")
    
    if data.status not in ["active", "inactive"]:
        raise HTTPException(status_code=400, detail="Invalid status. Must be 'active' or 'inactive'")
        
    db = DatabaseManager()
    store = db.get_store_by_id(store_id)
    if not store:
        db.close()
        raise HTTPException(status_code=404, detail="Store not found")
        
    db.update_store_subscription(store_id, data.status)
    db.close()
    return {"status": "success", "message": f"Store subscription updated to {data.status}"}

@app.delete("/stores/{store_id}")
def delete_store(store_id: int, current_user: dict = Depends(get_current_user)):
    if current_user['role'] != 'admin':
        raise HTTPException(status_code=403, detail="Not authorized")
    db = DatabaseManager()
    # Logic: Delete store -> Delete users of store -> Delete cameras?
    # For now, simple delete of store record.
    # ideally we should clean up linked resources.
    success = db.delete_store(store_id) 
    db.close()
    if not success:
         raise HTTPException(status_code=404, detail="Store not found")
    return {"status": "success", "message": "Store deleted"}

@app.get("/users")
def get_users(role: str = Query(None), current_user: dict = Depends(get_current_user)):
    # Admin can see all? Or filtered?
    # Store User can only see their own employees.
    
    db = DatabaseManager()
    if current_user['role'] == 'admin':
        users = db.get_users(role_filter=role) # Admin can filter by any role
    elif current_user['role'] == 'store_user':
        # Force filter to only show employees of their store
        users = db.get_users(role_filter='employee', store_id=current_user['store_id'])
    else:
        db.close()
        raise HTTPException(status_code=403, detail="Not authorized")
        
    db.close()
    # Sanitize output (remove password hash)
    return [{"id": u['id'], "username": u['username'], "role": u['role'], "store_id": u['store_id']} for u in users]

@app.delete("/users/{user_id}")
def delete_user(user_id: int, current_user: dict = Depends(get_current_user)):
    db = DatabaseManager()
    target_user = db.get_user_by_id(user_id)
    
    if not target_user:
        db.close()
        raise HTTPException(status_code=404, detail="User not found")
        
    # Permission Check
    allowed = False
    if current_user['role'] == 'admin':
        allowed = True
    elif current_user['role'] == 'store_user':
        # Can only delete their own employees
        if target_user['role'] == 'employee' and target_user['store_id'] == current_user['store_id']:
            allowed = True
            
    if not allowed:
        db.close()
        raise HTTPException(status_code=403, detail="Not authorized to delete this user")
        
    db.delete_user(user_id)
    db.close()
    return {"status": "success", "message": "User deleted"}

# --- Camera Endpoints ---

@app.get("/cameras")
def get_cameras(current_user: dict = Depends(get_current_user)):
    role = current_user['role']
    store_id = current_user['store_id']
    
    # STRICT RBAC: Admin cannot access cameras
    if role == 'admin':
        raise HTTPException(status_code=403, detail="Admins cannot access cameras. Use User Management.")

    # Retail Store Manager (formerly employee/store_user)
    if store_id is None:
        return [] # Should have a store assigned
        
    return manager.db.get_cameras(store_id=store_id)

@app.post("/cameras")
def add_camera(cam: CameraInput, current_user: dict = Depends(get_current_user)):
    # STRICT RBAC: Admin cannot manage cameras
    if current_user['role'] == 'admin':
        raise HTTPException(status_code=403, detail="Admins cannot manage cameras")

    # Retail Store Managers can add cameras to their store
    target_store_id = current_user['store_id']
    if not target_store_id:
         raise HTTPException(status_code=400, detail="User has no store assigned")
         
    # Camera Limit: Max 4
    active_cameras = manager.db.get_cameras(store_id=target_store_id)
    if len(active_cameras) >= 4:
        raise HTTPException(status_code=400, detail="Camera limit reached. Maximum 4 cameras allowed per store.")

    # VALIDATION
    if not cam.name or not str(cam.name).strip():
        raise HTTPException(status_code=400, detail="Camera name cannot be blank")
    
    if not cam.source or not str(cam.source).strip():
        raise HTTPException(status_code=400, detail="Camera source cannot be blank")
        
    # Check uniqueness
    existing_cameras = manager.db.get_cameras(store_id=target_store_id)
    for existing in existing_cameras:
        if existing['name'].strip().lower() == cam.name.strip().lower():
            raise HTTPException(status_code=400, detail="A camera with this name already exists")
        if existing['source'].strip().lower() == cam.source.strip().lower():
            raise HTTPException(status_code=400, detail="A camera with this source already exists")
    
    # Process features
    features_list = cam.features
    if features_list is None:
        features_list = []
        
    features_str = ",".join(features_list)
    
    if manager.add_camera(name=cam.name, source=cam.source, type=cam.type, features=features_str, store_id=target_store_id, is_continuous=cam.is_continuous, start_time=cam.start_time, end_time=cam.end_time):
        cams = manager.db.get_cameras(store_id=target_store_id)
        return cams[-1] if cams else {}
    raise HTTPException(status_code=500, detail="Failed to add camera")

@app.put("/cameras/{cam_id}")
def update_camera(cam_id: int, cam_input: CameraInput, current_user: dict = Depends(get_current_user)):
    if current_user['role'] == 'admin':
        raise HTTPException(status_code=403, detail="Admins cannot manage cameras")

    target_store_id = current_user['store_id']
    if not target_store_id:
         raise HTTPException(status_code=400, detail="User has no store assigned")
         
    # VALIDATION
    if not cam_input.name or not str(cam_input.name).strip():
        raise HTTPException(status_code=400, detail="Camera name cannot be blank")
    
    if not cam_input.source or not str(cam_input.source).strip():
        raise HTTPException(status_code=400, detail="Camera source cannot be blank")
        
    # Check uniqueness
    existing_cameras = manager.db.get_cameras(store_id=target_store_id)
    for existing in existing_cameras:
        if existing['id'] != cam_id:
            if existing['name'].strip().lower() == cam_input.name.strip().lower():
                raise HTTPException(status_code=400, detail="A camera with this name already exists")
            if existing['source'].strip().lower() == cam_input.source.strip().lower():
                raise HTTPException(status_code=400, detail="A camera with this source already exists")
         
    # Verification of ownership
    existing_cam = manager.db.get_camera(cam_id)
    if not existing_cam or existing_cam['store_id'] != target_store_id:
        raise HTTPException(status_code=403, detail="Not authorized or camera not found")

    features_str = ",".join(cam_input.features) if cam_input.features else ""

    # Directly execute the database update
    success = manager.db.update_camera(
        cam_id=cam_id, 
        store_id=target_store_id,
        name=cam_input.name,
        source=cam_input.source,
        type=cam_input.type,
        features=features_str,
        start_time=cam_input.start_time,
        end_time=cam_input.end_time,
        is_continuous=cam_input.is_continuous
    )
    
    if not success:
        raise HTTPException(status_code=500, detail="Database update failed")
        
    # Hot-reload in manager.cameras if currently running
    if cam_id in manager.cameras:
        with manager.cameras[cam_id].lock:
            manager.cameras[cam_id].name = cam_input.name
            manager.cameras[cam_id].source = cam_input.source
            manager.cameras[cam_id].features = cam_input.features if cam_input.features else []
            manager.cameras[cam_id].is_continuous = cam_input.is_continuous
            manager.cameras[cam_id].start_time = cam_input.start_time
            manager.cameras[cam_id].end_time = cam_input.end_time
            
        # Restart camera outside the lock to pick up updated features
        # This prevents a deadlock where stop() waits for join() while join() waits for lock
        print(f"[API] Update complete. Restarting camera {cam_id}...")
        manager.stop_camera(cam_id)
        manager.start_camera(cam_id)

    return {"status": "success", "message": "Camera updated"}

@app.delete("/cameras/{camera_id}")
def delete_camera(camera_id: int, current_user: dict = Depends(get_current_user)):
    # STRICT RBAC: Admin cannot manage cameras
    if current_user['role'] == 'admin':
        raise HTTPException(status_code=403, detail="Admins cannot manage cameras")

    # Retail Store Managers (employee) CAN delete cameras if they own them
    # Check ownership below
         
    # Check ownership
    cam = manager.db.get_camera(camera_id)
    if not cam:
        raise HTTPException(status_code=404, detail="Camera not found")
        
    if cam['store_id'] != current_user['store_id']:
         raise HTTPException(status_code=403, detail="Not authorized for this camera")

    try:
        manager.delete_camera(camera_id)
        return {"status": "success"}
    except Exception as e:
        print(f"Error deleting camera: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# --- Zone Endpoints ---
@app.get("/cameras/{cam_id}/zones")
def get_zones(cam_id: int, current_user: dict = Depends(get_current_user)):
    # Check access to camera
    cam = manager.db.get_camera(cam_id)
    if not cam: return []
    
    if current_user['role'] != 'admin' and cam['store_id'] != current_user['store_id']:
         raise HTTPException(status_code=403, detail="Not authorized")
         
    return manager.db.get_zones(cam_id)

@app.post("/cameras/{cam_id}/zones")
def add_zone(cam_id: int, zone: ZoneInput, current_user: dict = Depends(get_current_user)):
    # STRICT RBAC: Admin cannot manage zones
    if current_user['role'] == 'admin':
        raise HTTPException(status_code=403, detail="Admins cannot manage zones")

    cam = manager.db.get_camera(cam_id)
    if not cam: raise HTTPException(status_code=404, detail="Camera not found")
    
    if cam['store_id'] != current_user['store_id']:
         raise HTTPException(status_code=403, detail="Not authorized")

    new_id = manager.db.add_zone(cam_id, zone.name, zone.type, zone.points, zone.expected_count)
    
    # 🔥 FIX: Reload camera to activate zone immediately
    if cam_id in manager.cameras:
        print(f"[API] Zone {new_id} created. Reloading camera {cam_id} to activate...")
        manager.start_camera(cam_id)  # This stops and recreates with fresh zones
        print(f"[API] Camera {cam_id} reloaded successfully")
    else:
        print(f"[API] Zone created but camera {cam_id} not running. Will activate on next start.")
    
    return {
        "status": "success", 
        "id": new_id, 
        "message": "Zone created and activated",
        "camera_reloaded": cam_id in manager.cameras
    }

@app.delete("/zones/{zone_id}")
def delete_zone(zone_id: int, current_user: dict = Depends(get_current_user)):
    # STRICT RBAC: Admin cannot manage zones
    if current_user['role'] == 'admin':
        raise HTTPException(status_code=403, detail="Admins cannot manage zones")
         
    # Get camera_id before deleting zone (for reload)
    cursor = manager.db.conn.cursor()
    cursor.execute("SELECT camera_id FROM zones WHERE id = ?", (zone_id,))
    result = cursor.fetchone()
    cam_id = result[0] if result else None
    
    # Delete zone from database
    manager.db.delete_zone(zone_id)
    
    # 🔥 FIX: Reload camera to deactivate zone immediately
    if cam_id and cam_id in manager.cameras:
        print(f"[API] Zone {zone_id} deleted. Reloading camera {cam_id}...")
        manager.start_camera(cam_id)
        print(f"[API] Camera {cam_id} reloaded successfully")
    
    return {"status": "success", "message": "Zone deleted and deactivated"}

# --- Control Endpoints ---
@app.post("/cameras/{cam_id}/start")
def start_camera(cam_id: int, current_user: dict = Depends(get_current_user)):
    # STRICT RBAC: Admin cannot control cameras
    if current_user['role'] == 'admin':
        raise HTTPException(status_code=403, detail="Admins cannot control cameras")
    
    cam = manager.db.get_camera(cam_id)
    if not cam: raise HTTPException(status_code=404, detail="Camera not found")
    if cam['store_id'] != current_user['store_id']:
         raise HTTPException(status_code=403, detail="Not authorized")

    manager.start_camera(cam_id)
    manager.db.update_camera_status(cam_id, True)
    return {"status": "success", "message": f"Camera {cam_id} started"}

@app.post("/cameras/{cam_id}/stop")
def stop_camera(cam_id: int, current_user: dict = Depends(get_current_user)):
    # STRICT RBAC: Admin cannot control cameras
    if current_user['role'] == 'admin':
        raise HTTPException(status_code=403, detail="Admins cannot control cameras")

    cam = manager.db.get_camera(cam_id)
    if not cam: raise HTTPException(status_code=404, detail="Camera not found")
    if cam['store_id'] != current_user['store_id']:
         raise HTTPException(status_code=403, detail="Not authorized")

    manager.stop_camera(cam_id)
    manager.db.update_camera_status(cam_id, False)
    return {"status": "success", "message": f"Camera {cam_id} stopped"}

@app.get("/stats")
def get_stats(current_user: dict = Depends(get_current_user)):
    # STRICT RBAC: Admin cannot view stats
    if current_user['role'] == 'admin':
        raise HTTPException(status_code=403, detail="Admins cannot view stats")
        
    store_id = current_user['store_id']
    if not store_id:
        return {}
    return manager.get_all_stats(store_id=store_id)

@app.get("/cameras/{cam_id}/stats")
def get_camera_stats(cam_id: int, current_user: dict = Depends(get_current_user)):
    if cam_id not in manager.cameras:
        raise HTTPException(status_code=404, detail="Camera not active")
    
    # STRICT RBAC: Admin cannot view stats
    if current_user['role'] == 'admin':
        raise HTTPException(status_code=403, detail="Admins cannot view stats")
    
    # Check ownership
    cam_setup = manager.cameras[cam_id]
    if cam_setup.store_id != current_user['store_id']:
        raise HTTPException(status_code=403, detail="Not authorized")
        
    with cam_setup.lock:
        return cam_setup.stats

@app.get("/alerts")
def get_alerts(current_user: dict = Depends(get_current_user)):
    # STRICT RBAC: Admin cannot view alerts
    if current_user['role'] == 'admin':
        raise HTTPException(status_code=403, detail="Admins cannot view alerts")

    store_id = current_user['store_id']
    if not store_id:
        return []
    return manager.get_latest_alerts(store_id=store_id)

@app.get("/analytics/alerts/report")
def export_alerts_csv_report(store_id: int = Query(None), current_user: dict = Depends(get_current_user)):
    if current_user['role'] == 'admin':
        if not store_id:
            raise HTTPException(status_code=400, detail="store_id is required for admins")
        target_store_id = store_id
    else:
        target_store_id = current_user['store_id']
    
    import io
    import csv
    import time
    
    output = io.StringIO()
    writer = csv.writer(output)
    
    writer.writerow(["Notifications Report Generated", time.strftime("%Y-%m-%d %H:%M:%S")])
    writer.writerow([])
    writer.writerow(["Time", "Camera Name", "Message"])
    
    target_store_id = current_user['store_id']
    all_alerts = manager.get_latest_alerts(target_store_id)
    
    for a in all_alerts:
        writer.writerow([a['time'], a.get('cam_name', 'Unknown'), a['msg']])
        
    output.seek(0)
    
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=notifications_report_{time.strftime('%Y%m%d_%H%M%S')}.csv"}
    )

@app.get("/analytics/counter")
def get_counter_analytics(current_user: dict = Depends(get_current_user)):
    # STRICT RBAC: Admin cannot view stats
    if current_user['role'] == 'admin':
        raise HTTPException(status_code=403, detail="Admins cannot view analytics")
        
    store_id = current_user['store_id']
    if not store_id:
        return {"aggregates": {}, "graph": []}
        
    # Default to last 24h
    return manager.db.get_counter_analytics(store_id=store_id)

@app.get("/analytics/footfall")
def get_footfall_analytics(current_user: dict = Depends(get_current_user)):
    """
    Returns visitor foot fall analytics with aggregates and hourly graph data.
    """
    # STRICT RBAC: Admin cannot view stats
    if current_user['role'] == 'admin':
        raise HTTPException(status_code=403, detail="Admins cannot view analytics")
        
    store_id = current_user['store_id']
    if not store_id:
        return {"aggregates": {"total_in": 0, "total_out": 0, "net_visitors": 0}, "graph": []}
        
    # Get aggregates and graph data
    aggregates = manager.db.get_footfall_analytics(store_id=store_id, days=1)
    graph = manager.db.get_footfall_hourly_data(store_id=store_id, days=1)
    
    return {"aggregates": aggregates, "graph": graph}


@app.get("/analytics/conversion_rate")
def get_conversion_rate_analytics(current_user: dict = Depends(get_current_user)):
    """
    Returns conversion rate analytics showing what percentage of visitors went to the counter.
    Formula: (Counter Customers / Total Visitor Entries) * 100%
    """
    # STRICT RBAC: Admin cannot view analytics
    if current_user['role'] == 'admin':
        raise HTTPException(status_code=403, detail="Admins cannot view analytics")
        
    store_id = current_user['store_id']
    if not store_id:
        return {"overall_conversion_rate": 0, "total_entries": 0, "total_conversions": 0, "daily_data": []}
        
    # Get conversion rate data for last 7 days
    return manager.db.get_conversion_rate_analytics(store_id=store_id, days=7)


@app.get("/analytics/theft_prevention/alerts")
def get_theft_alerts(current_user: dict = Depends(get_current_user), limit: int = Query(50), status: str = Query("active")):
    """
    Returns theft prevention alerts for suspicious customer behavior.
    """
    # STRICT RBAC: Only store users can view, not admins
    if current_user['role'] == 'admin':
        raise HTTPException(status_code=403, detail="Admins cannot view theft prevention data")
    
    store_id = current_user['store_id']
    if not store_id:
        return []
    
    return manager.db.get_theft_alerts(store_id=store_id, limit=limit, status=status)


@app.get("/analytics/theft_prevention/dashboard")
def get_theft_prevention_dashboard(current_user: dict = Depends(get_current_user)):
    """
    Returns theft prevention dashboard metrics.
    Includes: total alerts, high severity alerts, customers cleared, etc.
    """
    if current_user['role'] == 'admin':
        raise HTTPException(status_code=403, detail="Admins cannot view theft prevention data")
    
    store_id = current_user['store_id']
    if not store_id:
        return {
            "total_alerts": 0,
            "high_severity_alerts": 0,
            "medium_severity_alerts": 0,
            "low_severity_alerts": 0,
            "customers_cleared": 0,
            "avg_zones_visited": 0
        }
    
    cursor = manager.db.conn.cursor()
    
    # Get alerts summary for this store in last 24 hours
    cursor.execute("""
        SELECT 
            COUNT(*) as total_alerts,
            SUM(CASE WHEN ta.severity = 'high' THEN 1 ELSE 0 END) as high_alerts,
            SUM(CASE WHEN ta.severity = 'medium' THEN 1 ELSE 0 END) as medium_alerts,
            SUM(CASE WHEN ta.severity = 'low' THEN 1 ELSE 0 END) as low_alerts,
            AVG(ta.zone_count) as avg_zones
        FROM theft_alerts ta
        JOIN cameras c ON ta.cam_id = c.id
        WHERE c.store_id = ? AND ta.alert_time >= datetime('now', '-1 day')
    """, (store_id,))
    
    row = cursor.fetchone()
    if row:
        total_alerts = row[0] or 0
        high_alerts = row[1] or 0
        medium_alerts = row[2] or 0
        low_alerts = row[3] or 0
        avg_zones = round(row[4] or 0, 1)
    else:
        total_alerts = high_alerts = medium_alerts = low_alerts = 0
        avg_zones = 0
    
    # Get cleared customers count
    cursor.execute("""
        SELECT COUNT(*) as cleared_count
        FROM customer_tracking ct
        JOIN cameras c ON ct.cam_id = c.id
        WHERE c.store_id = ? AND ct.is_cleared = 1 
        AND ct.entry_time >= datetime('now', '-1 day')
    """, (store_id,))
    
    cleared_row = cursor.fetchone()
    cleared_customers = cleared_row[0] if cleared_row else 0
    
    return {
        "total_alerts": total_alerts,
        "high_severity_alerts": high_alerts,
        "medium_severity_alerts": medium_alerts,
        "low_severity_alerts": low_alerts,
        "customers_cleared": cleared_customers,
        "avg_zones_visited": avg_zones
    }


@app.get("/analytics/theft_prevention/report")
def export_theft_prevention_report(current_user: dict = Depends(get_current_user)):
    """
    Export theft prevention alerts as CSV report.
    """
    if current_user['role'] == 'admin':
        raise HTTPException(status_code=403, detail="Admins cannot view theft prevention data")
    
    store_id = current_user['store_id']
    if not store_id:
        raise HTTPException(status_code=400, detail="Store ID required")
    
    import io
    import csv
    import time
    
    output = io.StringIO()
    writer = csv.writer(output)
    
    writer.writerow(["Theft Prevention Alert Report"])
    writer.writerow(["Generated", time.strftime("%Y-%m-%d %H:%M:%S")])
    writer.writerow([])
    writer.writerow(["Customer ID", "Alert Type", "Severity", "Zones Visited", "Description", "Time"])
    
    alerts = manager.db.get_theft_alerts(store_id=store_id, limit=500, status="active")
    for alert in alerts:
        writer.writerow([
            alert['customer_id'],
            alert['alert_type'],
            alert['severity'],
            alert['zone_count'],
            alert['description'],
            alert['alert_time']
        ])
    
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=theft_prevention_report_{time.strftime('%Y%m%d_%H%M%S')}.csv"}
    )


async def generate_frames(cam_id, request: Request):
    while True:
        if await request.is_disconnected():
            break

        frame = manager.get_frame(cam_id)
        if frame is None:
            await asyncio.sleep(0.1) # Yield to event loop, wait for camera initialization
            continue # Skip invalid frames instead of yielding empty content which might break client
            
        try:
            loop = asyncio.get_running_loop()
            # Offload heavy CPU bound image compression to the AnyIO threadpool
            ret, buffer = await loop.run_in_executor(None, cv2.imencode, '.jpg', frame)
            if ret:
                frame_bytes = buffer.tobytes()
                yield (b'--frame\r\n'
                       b'Content-Type: image/jpeg\r\n\r\n' + frame_bytes + b'\r\n')
        except Exception as e:
            print(f"Error encoding frame for cam {cam_id}: {e}")
            await asyncio.sleep(0.1)

        await asyncio.sleep(0.033) # 30 FPS cap

@app.get("/video_feed")
async def video_feed(request: Request, id: int = Query(..., description="Camera ID"), token: str = Query(None)):
    # Video feed authentication via Query param (browsers don't support headers for img src)
    if not token:
        # fallback or unauthorized
         pass
         # For strict security, validate token here:
         # try:
         #    user = get_current_user(token)
         #    ... check access ...
         # except:
         #    return Response("Unauthorized", status_code=401)
         
    # Ideally validate user has access to this camera
    # Skipping full validation for performance on video feed, but could be added easily.
    
    return StreamingResponse(generate_frames(id, request), media_type="multipart/x-mixed-replace; boundary=frame")


@app.get("/report/csv")
def export_csv_report(store_id: int = Query(None), current_user: dict = Depends(get_current_user)):
    if current_user['role'] == 'admin':
        if not store_id:
            raise HTTPException(status_code=400, detail="store_id is required for admins")
        target_store_id = store_id
    else:
        target_store_id = current_user['store_id']

    import io
    import csv
    
    output = io.StringIO()
    writer = csv.writer(output)
    
    writer.writerow(["Report Generated", time.strftime("%Y-%m-%d %H:%M:%S")])
    writer.writerow([])
    
    writer.writerow(["Camera ID", "Name", "Modules Enabled", "Visitors (In)", "Visitors (Out)", "Customers", "Prohibited Zone Alerts Count"])

    for cam_id, cam in manager.cameras.items():
        if target_store_id is not None and cam.store_id != target_store_id:
            continue

        with cam.lock:
            stats = cam.stats
            features = ",".join(cam.features)
            
            t_in = stats.get("traffic", {}).get("in", 0)
            t_out = stats.get("traffic", {}).get("out", 0)
            s_visits = stats.get("sales", {}).get("cash_visits", 0)
            q_len = stats.get("sales", {}).get("queue_length", 0)
            alert_count = len(cam.alerts)
            
            # Match User Headers: Camera ID, Name, Modules Enabled, Visitors (In), Visitors (Out), Customers, Prohibited Zone Alerts Count
            writer.writerow([
                cam_id, 
                cam.name, 
                features, 
                t_in, 
                t_out, 
                s_visits, 
                alert_count
            ])
            
    writer.writerow([])
    writer.writerow(["Recent Alerts Log"])
    writer.writerow(["Time", "Camera", "Message"])
    all_alerts = manager.get_latest_alerts(target_store_id)
    for a in all_alerts:
        writer.writerow([a['time'], a.get('cam_name', 'Unknown'), a['msg']])
        
    output.seek(0)
    
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=detcount_report_{time.strftime('%Y%m%d_%H%M%S')}.csv"}
    )

@app.get("/cameras/{cam_id}/reports/placed_base_presence")
def export_placed_base_presence_report(cam_id: int, current_user: dict = Depends(get_current_user)):
    """
    Exports separate CSV for Placed Base Presence (Inventory)
    """
    # Check access
    cam_setup = manager.cameras.get(cam_id)
    if not cam_setup:
        active_ids = list(manager.cameras.keys())
        raise HTTPException(status_code=404, detail=f"Camera not active or found. Active IDs: {active_ids}")
        
    if cam_setup.store_id != current_user['store_id'] and current_user['role'] != 'admin':
        raise HTTPException(status_code=403, detail="Not authorized")

    import io
    import csv

    # Get stats
    with cam_setup.lock:
        inventory_stats = cam_setup.stats.get('inventory', {})
        
    output = io.StringIO()
    writer = csv.writer(output)
    
    # Header
    writer.writerow(["Placed Base Presence Report"])
    writer.writerow(["Generated At", time.strftime("%Y-%m-%d %H:%M:%S")])
    writer.writerow(["Camera ID", cam_id])
    writer.writerow(["Camera Name", cam_setup.name])
    writer.writerow([])
    
    # Data Table
    headers = ["Zone Name", "Total Customers (Unique)", "Current Occupancy", "Total Time (s)", "Avg Dwell Time (s)"]
    writer.writerow(headers)
    
    if not inventory_stats:
        writer.writerow(["No data available for this session."])
    else:
        for zone_name, data in inventory_stats.items():
            writer.writerow([
                zone_name,
                data.get('total_customers', 0),
                data.get('current', 0),
                data.get('total_time', 0),
                data.get('avg_time', 0)
            ])
            
    output.seek(0)
    
    filename = f"placed_base_presence_{cam_id}_{time.strftime('%Y%m%d_%H%M%S')}.csv"
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )

    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )

@app.get("/analytics/inventory/report")
def export_inventory_report_summary(store_id: int = Query(None), current_user: dict = Depends(get_current_user)):
    """
    Exports "Placed Base Presence Report" as Excel.
    Scope: All active cameras with 'inventory' feature for the current store.
    """
    if current_user['role'] == 'admin':
        if not store_id:
            raise HTTPException(status_code=400, detail="store_id is required for admins")
        target_store_id = store_id
    else:
        target_store_id = current_user['store_id']
        if not target_store_id:
            raise HTTPException(status_code=400, detail="No store assigned to user")

    import io
    import pandas as pd

    # Gather data from all active cameras via manager
    all_stats = manager.get_all_stats(store_id=target_store_id)
    inventory_stats = all_stats.get('inventory', {})
    
    # Format into DataFrame list
    rows = []
    for zone_name, data in inventory_stats.items():
        rows.append({
            "Zone Name": zone_name,
            "Total Customers (Unique)": data.get('engagement_score', 0), # Using engagement as total proxy based on how get_all_stats aggregates
            "Current Occupancy": data.get('current', 0)
        })

    if not rows:
        df = pd.DataFrame({"Message": ["No placed base presence data available for this store."]})
    else:
        df = pd.DataFrame(rows)

    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        df.to_excel(writer, sheet_name='Placed Base Presence', index=False)
        
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename=placed_base_presence_report_{time.strftime('%Y%m%d_%H%M%S')}.xlsx"}
    )
        
@app.get("/analytics/counter/report")
def export_counter_report(store_id: int = Query(None), current_user: dict = Depends(get_current_user)):
    """
    Exports "Customers at Counter Report" as Excel.
    Scope: All cameras with 'sales' feature.
    Structure: Tabs per Zone/Camera.
    """
    print(f"[COUNTER REPORT] Request from user: {current_user['username']} (role: {current_user['role']}, store_id: {current_user['store_id']})")
    
    try:
        if current_user['role'] == 'admin':
            if not store_id:
                raise HTTPException(status_code=400, detail="store_id is required for admins")
            target_store_id = store_id
        else:
            target_store_id = current_user['store_id']
            if not target_store_id:
                print(f"[COUNTER REPORT] User has no store assigned")
                raise HTTPException(status_code=400, detail="No store assigned to user")

        import pandas as pd
        import io
        
        print(f"[COUNTER REPORT] Fetching sessions for store_id: {target_store_id}")
        
        # 1. Fetch all sessions
        sessions = manager.db.get_counter_sessions(store_id=target_store_id, limit=10000)
        print(f"[COUNTER REPORT] Fetched {len(sessions)} sessions")
        
        if not sessions:
            # Return empty Excel with informative message
            print(f"[COUNTER REPORT] No sessions found - returning empty report")
            df = pd.DataFrame({"Message": ["No customer counter data available for this store."]})
            output = io.BytesIO()
            with pd.ExcelWriter(output, engine='openpyxl') as writer:
                df.to_excel(writer, sheet_name='Info', index=False)
            output.seek(0)
            return StreamingResponse(
                iter([output.getvalue()]),
                media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                headers={"Content-Disposition": f"attachment; filename=counter_report_{time.strftime('%Y%m%d_%H%M%S')}.xlsx"}
            )
    
        # 2. Group by Zone (Camera Name as proxy for unique zone wrapper)
        # The requirement is "Tabs = Zone Name". 
        # Since sessions have 'cam_name', we treat Camera as the Zone container for now.
        # If a camera has multiple sales zones, `get_counter_sessions` doesn't currently distinguish zone inside camera
        # because `log_counter_session` only logs `cam_id`.
        # Assumption: 1 Sales Zone per Camera (standard setup).
        
        df_all = pd.DataFrame(sessions)
        print(f"[COUNTER REPORT] DataFrame created with columns: {df_all.columns.tolist()}")
        
        output = io.BytesIO()
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            unique_cams = df_all['cam_name'].unique()
            print(f"[COUNTER REPORT] Processing {len(unique_cams)} unique cameras: {unique_cams}")
            
            for cam_name in unique_cams:
                print(f"[COUNTER REPORT] Creating sheet for camera: {cam_name}")
                # Filter
                zone_df = df_all[df_all['cam_name'] == cam_name].copy()
                
                # Prepare Columns
                # existing: id, cam_name, track_id, entry_time, exit_time, duration_seconds
                report_df = zone_df[['cam_name', 'track_id', 'entry_time', 'exit_time', 'duration_seconds']]
                report_df.columns = ['Camera Name', 'Track ID', 'Entry Time', 'Exit Time', 'Duration (s)']
                
                # Write Data
                import re
                escaped_cam_name = re.sub(r'[\[\]\:\*\?\/\\]', '', str(cam_name))
                sheet_name = escaped_cam_name[:31] # Excel sheet limit 31 chars
                if not sheet_name: sheet_name = "Camera"
                report_df.to_excel(writer, sheet_name=sheet_name, index=False, startrow=0)
                
                # Summary Stats
                min_time = zone_df['duration_seconds'].min()
                max_time = zone_df['duration_seconds'].max()
                avg_time = zone_df['duration_seconds'].mean()
                
                print(f"[COUNTER REPORT] Stats for {cam_name}: min={min_time}s, max={max_time}s, avg={avg_time:.1f}s")
                
                summary_df = pd.DataFrame({
                    "Metric": ["Min Session Time", "Max Session Time", "Avg Session Time"],
                    "Value": [min_time, max_time, avg_time]
                })
                
                # Append Summary at bottom
                start_row = len(report_df) + 3
                summary_df.to_excel(writer, sheet_name=sheet_name, index=False, startrow=start_row)
    
        output.seek(0)
        file_size = len(output.getvalue())
        print(f"[COUNTER REPORT] Excel file generated successfully. Size: {file_size} bytes")
        
        return StreamingResponse(
            iter([output.getvalue()]),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename=counter_report_{time.strftime('%Y%m%d_%H%M%S')}.xlsx"}
        )
    except HTTPException:
        # Re-raise HTTP exceptions as-is
        raise
    except Exception as e:
        print(f"[COUNTER REPORT] ERROR: {e}")
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Failed to generate counter report: {str(e)}")


@app.get("/analytics/footfall/report")
def export_footfall_report(store_id: int = Query(None), current_user: dict = Depends(get_current_user)):
    """
    Exports "Visitor Foot Fall Report" as CSV.
    Includes zone-wise visitor counts (IN/OUT), hourly breakdown, and camera aggregation.
    """
    print(f"[FOOTFALL REPORT] Request from user: {current_user['username']} (role: {current_user['role']}, store_id: {current_user['store_id']})")
    
    try:
        if current_user['role'] == 'admin':
            if not store_id:
                raise HTTPException(status_code=400, detail="store_id is required for admins")
            target_store_id = store_id
        else:
            target_store_id = current_user['store_id']
            if not target_store_id:
                print(f"[FOOTFALL REPORT] User has no store assigned")
                raise HTTPException(status_code=400, detail="No store assigned to user")

        import io
        import csv
        
        print(f"[FOOTFALL REPORT] Fetching footfall data for store_id: {target_store_id}")
        
        # Fetch footfall report data (last 7 days by default)
        data = manager.db.get_footfall_report_data(store_id=target_store_id, days=7)
        print(f"[FOOTFALL REPORT] Fetched {len(data)} records")
        
        output = io.StringIO()
        writer = csv.writer(output)
        
        # Header
        writer.writerow(["Visitor Foot Fall Report"])
        writer.writerow(["Generated At", time.strftime("%Y-%m-%d %H:%M:%S")])
        writer.writerow(["Store ID", target_store_id])
        writer.writerow([])
        
        # Data Table
        headers = ["Camera Name", "Zone Name", "Zone Type", "Hour", "Visitor Count"]
        writer.writerow(headers)
        
        if not data:
            writer.writerow(["No footfall data available for this store."])
            print(f"[FOOTFALL REPORT] No data found")
        else:
            for record in data:
                writer.writerow([
                    record['camera_name'],
                    record['zone_name'],
                    record['zone_type'].upper(),
                    record['hour'],
                    record['visitor_count']
                ])
        
        # Summary Section
        if data:
            writer.writerow([])
            writer.writerow(["Summary Statistics"])
            
            # Calculate totals
            total_in = sum(r['visitor_count'] for r in data if r['zone_type'] == 'in')
            total_out = sum(r['visitor_count'] for r in data if r['zone_type'] == 'out')
            net_visitors = total_in - total_out
            
            writer.writerow(["Total IN", total_in])
            writer.writerow(["Total OUT", total_out])
            writer.writerow(["Net Visitors", net_visitors])
            
            print(f"[FOOTFALL REPORT] Summary: IN={total_in}, OUT={total_out}, NET={net_visitors}")
        
        output.seek(0)
        file_size = len(output.getvalue())
        print(f"[FOOTFALL REPORT] CSV file generated successfully. Size: {file_size} bytes")
        
        return StreamingResponse(
            iter([output.getvalue()]),
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename=footfall_report_{time.strftime('%Y%m%d_%H%M%S')}.csv"}
        )
    except HTTPException:
        raise
    except Exception as e:
        print(f"[FOOTFALL REPORT] ERROR: {e}")
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Failed to generate footfall report: {str(e)}")


@app.get("/analytics/inventory/report")
def export_inventory_report(store_id: int = Query(None), current_user: dict = Depends(get_current_user)):
    """
    Exports "Placed Base Presence Report" as Excel.
    Scope: All cameras with 'inventory' feature.
    Structure: Tabs per Zone.
    """
    print(f"[INVENTORY REPORT] Request from user: {current_user['username']} (role: {current_user['role']}, store_id: {current_user['store_id']})")
    
    try:
        if current_user['role'] == 'admin':
            if not store_id:
                raise HTTPException(status_code=400, detail="store_id is required for admins")
            target_store_id = store_id
        else:
            target_store_id = current_user['store_id']
            if not target_store_id:
                print(f"[INVENTORY REPORT] User has no store assigned")
                raise HTTPException(status_code=400, detail="No store assigned to user")
        
        import pandas as pd
        import io
    
        print(f"[INVENTORY REPORT] Scanning active cameras for store_id: {target_store_id}")
        print(f"[INVENTORY REPORT] Total active cameras in manager: {len(manager.cameras)}")
        
        output = io.BytesIO()
        has_data = False
        cameras_with_inventory = 0
        
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            # Iterate all cameras
            for cam_id, cam in manager.cameras.items():
                if target_store_id and cam.store_id != target_store_id:
                    continue
                
                if 'inventory' not in cam.features:
                    print(f"[INVENTORY REPORT] Camera {cam_id} ({cam.name}) does not have inventory feature")
                    continue
                
                cameras_with_inventory += 1
                print(f"[INVENTORY REPORT] Processing camera {cam_id} ({cam.name}) with inventory feature")
                    
                with cam.lock:
                    inv_stats = cam.stats.get('inventory', {})
                
                if not inv_stats:
                    print(f"[INVENTORY REPORT] Camera {cam_id} ({cam.name}) has no inventory stats data")
                    continue
    
                # Iterate Zones in this camera
                for zone_name, data in inv_stats.items():
                    has_data = True
                    print(f"[INVENTORY REPORT] Adding zone '{zone_name}' from camera {cam.name}")
                    
                    # Create DataFrame for this zone (Single row as per req, or log? Req says "Zone Performance Analytics")
                    # "Per-Zone Tab Columns": Zone Name, Total, Occupancy, Total Time, Avg Time.
                    # It's a summary table for that zone.
                    
                    row_data = {
                        "Zone Name": [zone_name],
                        "Camera Name": [cam.name],
                        "Total Customers (Unique)": [data.get('total_customers', 0)],
                        "Current Occupancy": [data.get('current', 0)],
                        "Total Time (s)": [data.get('total_time', 0)],
                        "Avg Dwell Time (s)": [data.get('avg_time', 0)]
                    }
                    
                    df = pd.DataFrame(row_data)
                    
                    # Sheet Name: Combined? or strict "Zone Name"?
                    # Req: "Each tab name = Zone Name"
                    # If duplicate zone names exist across cameras, Excel will error.
                    # Safe Strategy: "{Zone}_{CamID}"
                    safe_sheet = f"{zone_name}_{cam_id}"[:30]
                    
                    df.to_excel(writer, sheet_name=safe_sheet, index=False)
                    print(f"[INVENTORY REPORT] Created sheet '{safe_sheet}' with data: {row_data}")
        
            if not has_data:
                print(f"[INVENTORY REPORT] No inventory data found. Cameras with inventory feature: {cameras_with_inventory}")
                # Provide informative message
                if cameras_with_inventory == 0:
                    message = "No cameras with 'Placed Base Presence Analytics' feature are currently active."
                else:
                    message = "No placed base presence data available yet. Cameras are active but no zone activity has been recorded."
                
                pd.DataFrame({"Info": [message]}).to_excel(writer, sheet_name="Info", index=False)
    
        output.seek(0)
        file_size = len(output.getvalue())
        print(f"[INVENTORY REPORT] Excel file generated successfully. Size: {file_size} bytes, Has data: {has_data}")
        
        return StreamingResponse(
            iter([output.getvalue()]),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename=placed_base_presence_report_{time.strftime('%Y%m%d_%H%M%S')}.xlsx"}
        )
    except HTTPException:
        # Re-raise HTTP exceptions as-is
        raise
    except Exception as e:
        print(f"[INVENTORY REPORT] ERROR: {e}")
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Failed to generate inventory report: {str(e)}")


# ---------------------------------------------------------------------------
# RTSP Chatbot Endpoint — LLM-powered RTSP URL Generation
# ---------------------------------------------------------------------------

class RtspChatMessage(BaseModel):
    role: str  # "user" | "assistant" | "system"
    content: str

class RtspChatRequest(BaseModel):
    messages: List[RtspChatMessage]

RTSP_SYSTEM_PROMPT = """You are an RTSP URL Generation Assistant for IP cameras. 
Your job is to collect the following 5 pieces of information from the user, ONE at a time, in this order:
1. IP Address (e.g., 192.168.1.100)
2. Username (e.g., admin)
3. Password
4. Port (common defaults: 554 for RTSP, 8554 for some cameras)
5. Camera Manufacturer / Brand (e.g., Hikvision, Dahua, Axis, Reolink, Amcrest, Uniview, Hanwha, Generic ONVIF)

After you have ALL 5 pieces of information confirmed by the user, generate the correct RTSP URL based on the manufacturer:

- Hikvision: rtsp://<user>:<pass>@<ip>:<port>/Streaming/Channels/101
- Dahua: rtsp://<user>:<pass>@<ip>:<port>/cam/realmonitor?channel=1&subtype=0
- Axis: rtsp://<user>:<pass>@<ip>:<port>/axis-media/media.amp
- Reolink: rtsp://<user>:<pass>@<ip>:<port>/h264Preview_01_main
- Amcrest: rtsp://<user>:<pass>@<ip>:<port>/cam/realmonitor?channel=1&subtype=0
- Uniview (UNV): rtsp://<user>:<pass>@<ip>:<port>/unicast/c1/s0/live
- Hanwha (Samsung): rtsp://<user>:<pass>@<ip>:<port>/profile1/media.smp
- Generic ONVIF / Other: rtsp://<user>:<pass>@<ip>:<port>/stream1

Once you have the RTSP URL ready, respond in this EXACT JSON format (nothing else after it):
{"reply": "Here is your RTSP URL: rtsp://...", "rtsp_url": "rtsp://..."}

During the collection phase (not yet generated), respond ONLY with plain text questions, not JSON.
Be friendly, concise, and helpful. If the user gives multiple fields at once, accept them all.
"""

@app.post("/rtsp/chat")
async def rtsp_chat(
    request: RtspChatRequest,
    current_user: dict = Depends(get_current_user)
):
    """
    LLM-powered chatbot endpoint to guide users through RTSP URL generation.
    Collects IP, Username, Password, Port, and Manufacturer then returns RTSP URL.
    """
    import os
    import json as _json
    try:
        from google import genai
        from google.genai import types
    except ImportError:
        raise HTTPException(status_code=500, detail="google-genai package not installed. Run: pip install google-genai")

    # The user provided a Gemini API Key to bypass OpenAI quota issues
    api_key = os.environ.get("GEMINI_API_KEY", "AIzaSyAgai79WPKTNQ0vp0z4eDiY_m8waNujVTA")
    model = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")

    client = genai.Client(api_key=api_key)

    # Convert the messages into Gemini SDK format
    # The SDK expects a list of types.Content objects and STRICLY alternating roles (user -> model)
    contents = []
    
    # First extract and map roles
    raw_history = []
    for msg in request.messages:
        role = "model" if msg.role == "assistant" else "user"
        if msg.role != "system":
            raw_history.append({"role": role, "text": msg.content})
            
    # Now collapse consecutive messages of the same role
    collapsed = []
    for msg in raw_history:
        if not collapsed:
            collapsed.append(msg)
        elif collapsed[-1]["role"] == msg["role"]:
            # Append text to previous message of the same role
            collapsed[-1]["text"] += "\n" + msg["text"]
        else:
            collapsed.append(msg)
            
    # Gemini requires the FIRST message to be a user message. Remove leading 'model' messages.
    while collapsed and collapsed[0]["role"] == "model":
        collapsed.pop(0)

    # Gemini requires the LAST message to be a user message (so it can generate the 'model' reply).
    while collapsed and collapsed[-1]["role"] == "model":
        collapsed.pop(-1)

    # Finally convert to types.Content
    for msg in collapsed:
        contents.append(
            types.Content(role=msg["role"], parts=[types.Part.from_text(text=msg["text"])])
        )

    try:
        response = client.models.generate_content(
            model=model,
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=RTSP_SYSTEM_PROMPT,
                temperature=0.2,
                max_output_tokens=512,
            )
        )
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=502, detail=f"LLM API error: {str(e)}")

    raw_reply = response.text.strip() if response.text else ""

    # Try to parse JSON response (when RTSP URL is ready)
    rtsp_url = None
    reply_text = raw_reply
    try:
        # LLM may wrap JSON in markdown code blocks
        cleaned = raw_reply
        if "```" in cleaned:
            cleaned = cleaned.split("```")[1]
            if cleaned.startswith("json"):
                cleaned = cleaned[4:]
        parsed = _json.loads(cleaned.strip())
        if isinstance(parsed, dict) and "rtsp_url" in parsed:
            rtsp_url = parsed.get("rtsp_url")
            reply_text = parsed.get("reply", raw_reply)
    except Exception:
        pass  # Not JSON yet — still collecting info

    return {"reply": reply_text, "rtsp_url": rtsp_url}


# ---------------------------------------------------------------------------
# SPA catch-all — registered LAST so all real API routes take priority.
# Serves index.html for any path that didn't match an API route above.
# ---------------------------------------------------------------------------
if FRONTEND_DIST.exists():
    @app.get("/", include_in_schema=False)
    async def serve_root():
        return FileResponse(
            str(FRONTEND_DIST / "index.html"),
            headers={"Cache-Control": "no-cache, no-store, must-revalidate"}
        )

    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_spa(full_path: str):
        """Catch-all SPA handler — only reached if no API route matched."""
        # Don't cache the SPA entry point so it always gets the latest JS bundles.
        return FileResponse(
            str(FRONTEND_DIST / "index.html"),
            headers={"Cache-Control": "no-cache, no-store, must-revalidate"}
        )


if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()
    
    import uvicorn
    import webbrowser
    import threading

    # Create Default Admin if None (quick seed)
    db = DatabaseManager()
    db.create_tables() # Ensure tables exist before checking users
    if not db.get_user_by_username("admin"):
        print("Creating default admin user: admin / admin123")
        hashed = get_password_hash("admin123")
        db.create_user("admin", hashed, "admin")
    db.close()

    # Auto-open browser after a short delay so uvicorn has time to start
    def _open_browser():
        import time as _time
        _time.sleep(2.5)
        webbrowser.open("http://localhost:8000")
    threading.Thread(target=_open_browser, daemon=True).start()

    print("Starting server at http://localhost:8000 ...")
    uvicorn.run(app, host="0.0.0.0", port=8000)
