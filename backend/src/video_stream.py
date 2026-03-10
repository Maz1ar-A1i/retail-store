from threading import Thread, Lock
import cv2
import time

class WebcamVideoStream:
    """Threaded webcam/RTSP video stream."""

    def __init__(self, src=0):
        url = src
        # Auto-append transport tcp for rtsp if not present (simpler reliability)
        if isinstance(src, str) and src.lower().startswith("rtsp://") and ("rtsp_transport=" not in src):
            # Check if query params exist
            sep = "&" if "?" in src else "?"
            url = src + sep + "rtsp_transport=tcp"

        self.src = src
        self.stream_url = int(src) if isinstance(src, str) and src.isdigit() else url
        
        self.stream = None
        self.grabbed = False
        self.frame = None
        self.stopped = False
        self.lock = Lock()

    def _open_stream(self):
        if isinstance(self.stream_url, int):
            # Local Webcam: Auto-backend (or CAP_DSHOW on Windows)
            self.stream = cv2.VideoCapture(self.stream_url)
        else:
            # RTSP/Network: Force FFMPEG
            self.stream = cv2.VideoCapture(self.stream_url, cv2.CAP_FFMPEG)
            
        if not self.stream.isOpened():
            print(f"[WebcamVideoStream] Error: Could not open video source {self.stream_url}")
            return False

        grabbed, frame = self.stream.read()
        if not grabbed:
            print(f"[WebcamVideoStream] Warning: Initial frame read failed for {self.stream_url}")
            return False
        
        with self.lock:
            self.grabbed = grabbed
            if frame is not None:
                self.frame = cv2.resize(frame, (1280, 720))
                
        return True

    def start(self):
        # Start the thread to read frames from the video stream
        t = Thread(target=self.update, daemon=True)
        t.start()
        return self

    def update(self):
        self._open_stream()
        
        try:
            while not self.stopped:
                if self.stream is None or not self.stream.isOpened():
                    time.sleep(0.5)
                    continue
                    
                grabbed, frame = self.stream.read()
                
                with self.lock:
                    self.grabbed = grabbed
                    if grabbed and frame is not None:
                        # CRITICAL FIX: Resize to standard 1280x720 to match frontend canvas
                        # This ensures coordinate consistency between frontend and backend
                        # Camera native resolution (e.g., 640x480) would cause coordinate mismatch
                        self.frame = cv2.resize(frame, (1280, 720))
                    else:
                        # Simple retry logic
                        if not self.stopped:
                            self.reconnect()
        finally:
            if self.stream is not None:
                self.stream.release()
                self.stream = None
    
    def reconnect(self):
        # Attempt to limit reconnection spam
        time.sleep(1) 
        if self.stopped: return
        try:
            if self.stream is not None:
                self.stream.release()
            self._open_stream()
        except Exception as e:
            print(f"[WebcamVideoStream] Reconnect failed: {e}")

    def read(self):
        # Return the most recently read frame
        with self.lock:
            # Return tuple (grabbed, frame) to match cv2 pattern or just frame?
            # User snippet returned just frame copy or None.
            if self.grabbed and self.frame is not None:
                return True, self.frame.copy()
            else:
                return False, None

    def stop(self):
        self.stopped = True
