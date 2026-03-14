from threading import Thread, Lock
import cv2
import time

# GLOBAL REGISTRY to prevent multiple threads from accessing the same physical device/stream
# This prevents OpenCV "unknown C++ exceptions" when two cameras try to open source 0
_IN_USE_SOURCES = set()
_STREAM_LOCK = Lock()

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
        self.is_registered = False

    def _open_stream(self):
        # 1. Register source globally to prevent conflicts
        with _STREAM_LOCK:
            if self.src in _IN_USE_SOURCES:
                print(f"[WebcamVideoStream] Conflict: Source {self.src} already in use.")
                return False
            _IN_USE_SOURCES.add(self.src)
            self.is_registered = True

        try:
            if isinstance(self.stream_url, int):
                # Local Webcam: Auto-backend (or CAP_DSHOW on Windows)
                # Note: CAP_DSHOW is often the source of "unknown C++ exceptions" during conflicts
                self.stream = cv2.VideoCapture(self.stream_url)
            else:
                # RTSP/Network: Force FFMPEG
                self.stream = cv2.VideoCapture(self.stream_url, cv2.CAP_FFMPEG)
                
            if self.stream is None or not self.stream.isOpened():
                print(f"[WebcamVideoStream] Error: Could not open video source {self.stream_url}")
                self._unregister()
                return False

            grabbed, frame = self.stream.read()
            if not grabbed:
                print(f"[WebcamVideoStream] Warning: Initial frame read failed for {self.stream_url}")
                self._unregister()
                return False
            
            with self.lock:
                self.grabbed = grabbed
                if frame is not None:
                    self.frame = cv2.resize(frame, (1280, 720))
            return True
        except Exception as e:
            print(f"[WebcamVideoStream] Initialization crash for {self.src}: {e}")
            self._unregister()
            self.stream = None
            return False

    def _unregister(self):
        with _STREAM_LOCK:
            if self.is_registered:
                if self.src in _IN_USE_SOURCES:
                    _IN_USE_SOURCES.remove(self.src)
                self.is_registered = False

    def start(self):
        # Start the thread to read frames from the video stream
        t = Thread(target=self.update, daemon=True)
        t.start()
        return self

    def update(self):
        self._open_stream()
        
        try:
            while not self.stopped:
                if not self.is_registered:
                    # If we failed to register (conflict), retry periodically
                    time.sleep(2.0)
                    self._open_stream()
                    continue

                if self.stream is None or not self.stream.isOpened():
                    time.sleep(1.0)
                    self.reconnect()
                    continue
                    
                try:
                    grabbed, frame = self.stream.read()
                except Exception as e:
                    # Serialized access usually prevents these, but we catch them just in case
                    print(f"[WebcamVideoStream] Frame read crash for {self.src}: {e}")
                    grabbed, frame = False, None
                
                # Atomic check - if stopped during read, don't update state
                with self.lock:
                    if self.stopped: break
                    self.grabbed = grabbed
                    if grabbed and frame is not None:
                        try:
                            self.frame = cv2.resize(frame, (1280, 720))
                        except Exception as e:
                            print(f"[WebcamVideoStream] Resize error: {e}")
                    else:
                        if not self.stopped:
                            self.reconnect()
        except Exception as e:
            print(f"[WebcamVideoStream] Update loop fatal error for {self.src}: {e}")
        finally:
            self._close_stream()
            
    def _close_stream(self):
        with self.lock:
            if self.stream is not None:
                try:
                    self.stream.release()
                except Exception as e:
                    print(f"[WebcamVideoStream] Error releasing stream {self.src}: {e}")
                self.stream = None
                self.grabbed = False
                self.frame = None
        self._unregister()

    def reconnect(self):
        if self.stopped: return
        self._close_stream()
        time.sleep(2) # Wait before retry
        self._open_stream()

    def read(self):
        with self.lock:
            if self.stopped or self.stream is None:
                return False, None
            if self.grabbed and self.frame is not None:
                return True, self.frame
            return False, None

    def stop(self):
        self.stopped = True
        # Explicitly close to trigger immediate lock-out of read()
        self._close_stream()
