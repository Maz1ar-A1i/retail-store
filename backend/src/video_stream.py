from threading import Thread, Lock
import cv2
import time

# GLOBAL REGISTRY to prevent multiple threads from accessing the same physical device/stream
# This prevents OpenCV "unknown C++ exceptions" when two cameras try to open source 0
_IN_USE_SOURCES = set()
_STREAM_LOCK = Lock()

# Configuration for timeout and health checking
READ_TIMEOUT_SECONDS = 10  # Max time allowed for a single frame read (increased for network streams)
FRAME_STALENESS_THRESHOLD = 5  # If no frames for 5 seconds, mark unhealthy (increased from 3)

class WebcamVideoStream:
    """Threaded webcam/RTSP video stream with timeout protection and health monitoring."""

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

        # Health monitoring
        self.last_frame_time = None
        self.is_healthy = True
        self.last_health_check = time.time()
        self.stream_start_time = None  # Track when stream started
        self.read_timeout_active = False  # Track if we're in a timeout situation
        self.consecutive_timeouts = 0  # Count consecutive read failures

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
                # RTSP/Network: Force FFMPEG with specific parameters
                self.stream = cv2.VideoCapture(self.stream_url, cv2.CAP_FFMPEG)

            if self.stream is None or not self.stream.isOpened():
                print(f"[WebcamVideoStream] Error: Could not open video source {self.stream_url}")
                self._unregister()
                return False

            # Set buffer size to prevent lag on RTSP streams
            if isinstance(self.stream_url, str):
                # For RTSP streams, reduce buffer size
                self.stream.set(cv2.CAP_PROP_BUFFERSIZE, 1)

            grabbed, frame = self.stream.read()
            if not grabbed:
                print(f"[WebcamVideoStream] Warning: Initial frame read failed for {self.stream_url}")
                self._unregister()
                return False

            with self.lock:
                self.grabbed = grabbed
                self.stream_start_time = time.time()  # Mark when stream started
                self.consecutive_timeouts = 0  # Reset timeout counter on successful connection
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

    def _read_with_timeout(self):
        """
        Read a frame from the stream with timeout protection.
        Uses threading to implement timeout since OpenCV doesn't support it natively.
        """
        if self.stream is None or not self.stream.isOpened():
            return False, None

        frame_holder = {'grabbed': False, 'frame': None}
        
        def _do_read():
            try:
                frame_holder['grabbed'], frame_holder['frame'] = self.stream.read()
            except Exception as e:
                print(f"[WebcamVideoStream] Read exception for {self.src}: {e}")
                frame_holder['grabbed'] = False
                frame_holder['frame'] = None
        
        # Try to read with timeout
        read_thread = Thread(target=_do_read, daemon=True)
        read_thread.start()
        read_thread.join(timeout=READ_TIMEOUT_SECONDS)
        
        if read_thread.is_alive():
            # Read timed out
            print(f"[WebcamVideoStream] Frame read TIMEOUT for {self.src} (stream likely hung)")
            self.read_timeout_active = True
            self.consecutive_timeouts += 1
            return False, None
        
        if frame_holder['grabbed']:
            self.consecutive_timeouts = 0  # Reset on success
            self.read_timeout_active = False
        else:
            self.consecutive_timeouts += 1
            if self.consecutive_timeouts > 5:
                print(f"[WebcamVideoStream] {self.consecutive_timeouts} consecutive read failures for {self.src}, marking unhealthy")
                self.is_healthy = False
        
        return frame_holder['grabbed'], frame_holder['frame']

    def check_health(self):
        """
        Check if the stream is healthy.
        - Stream must be open
        - Frames must be actively being captured (not stale)
        - If no frames received within initial timeout, mark unhealthy
        """
        if self.stream is None or not self.stream.isOpened():
            self.is_healthy = False
            return False

        # Check if in timeout situation
        if self.read_timeout_active or self.consecutive_timeouts > 3:
            if self.is_healthy:
                print(f"[WebcamVideoStream] Stream {self.src} marked unhealthy: read timeouts or failures")
            self.is_healthy = False
            return False

        # Check if frames are being updated
        if self.last_frame_time is None:
            # No frames captured yet
            if self.stream_start_time is None:
                # Stream just started, give it time
                self.is_healthy = True
                return True

            # Stream open but no frames for too long - mark unhealthy
            elapsed = time.time() - self.stream_start_time
            if elapsed > FRAME_STALENESS_THRESHOLD:
                if self.is_healthy:
                    print(f"[WebcamVideoStream] Stream {self.src} marked unhealthy: no frames for {elapsed:.1f}s after startup")
                self.is_healthy = False
                return False
            else:
                # Still within startup window
                self.is_healthy = True
                return True

        elapsed_since_frame = time.time() - self.last_frame_time
        if elapsed_since_frame > FRAME_STALENESS_THRESHOLD:
            # Frames have stopped, mark as unhealthy
            if self.is_healthy:
                print(f"[WebcamVideoStream] Stream {self.src} marked unhealthy: no frames for {elapsed_since_frame:.1f}s")
            self.is_healthy = False
            return False

        self.is_healthy = True
        return True

    def start(self):
        # Start the thread to read frames from the video stream
        t = Thread(target=self.update, daemon=True)
        t.start()
        return self

    def update(self):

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

                # Use timeout-protected read instead of direct stream.read()
                grabbed, frame = self._read_with_timeout()

                # Atomic check - if stopped during read, don't update state
                with self.lock:
                    if self.stopped: break
                    self.grabbed = grabbed
                    if grabbed and frame is not None:
                        try:
                            self.frame = cv2.resize(frame, (1280, 720))
                            self.last_frame_time = time.time()  # Update timestamp on successful frame
                        except Exception as e:
                            print(f"[WebcamVideoStream] Resize error: {e}")
                    else:
                        if not self.stopped:
                            # Check health before reconnecting
                            if not self.check_health():
                                print(f"[WebcamVideoStream] Stream unhealthy, attempting reconnect for {self.src}")
                            self.reconnect()

                # Periodic health check
                if time.time() - self.last_health_check > 2.0:
                    self.check_health()
                    self.last_health_check = time.time()
        except Exception as e:
            print(f"[WebcamVideoStream] Update loop fatal error for {self.src}: {e}")
        finally:
            self._close_stream()
            
    def _close_stream(self):
        # Close the stream and clean up resources
        with self.lock:
            if self.stream is not None:
                try:
                    self.stream.release()
                except Exception as e:
                    print(f"[WebcamVideoStream] Error releasing stream {self.src}: {e}")
                self.stream = None
                self.grabbed = False
                self.frame = None
            self.stream_start_time = None  # Reset start time on close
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
