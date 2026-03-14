import sys
import os
import time
import numpy as np

# Add project root to path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from src.modules.inventory import PlacedBasePresenceMonitor
from src.utils import supervision_stub as sv

class MockDB:
    pass

def test_logic():
    print("Testing Placed Base Presence Logic...")
    
    # 1. Setup Mock Zone
    # Define a simple square zone [0,0] to [100,100]
    zone_points = [[0,0], [100,0], [100,100], [0,100]]
    import json
    zones_config = [{
        "name": "TestZone",
        "type": "product_zone",
        "points": json.dumps(zone_points)
    }]
    
    monitor = PlacedBasePresenceMonitor(MockDB(), zones_config)
    
    # 2. Simulate Frame 1: Person 1 enters (Timestamp T)
    # xyxy format: [x1, y1, x2, y2]
    # Person at [50, 50, 60, 60] -> Center [55, 55] -> In Zone
    
    dets = sv.Detections(
        xyxy=np.array([[50, 50, 60, 60]]),
        confidence=np.array([0.9]),
        class_id=np.array([0]),
        tracker_id=np.array([1])
    )
    
    print("Frame 1: Person 1 in zone")
    stats = monitor.update(dets)
    print("Stats:", stats)
    
    # Check Active Session
    zone_data = monitor.zones[0]
    assert 1 in zone_data["active_sessions"], "Person 1 should be active"
    entry_time = zone_data["active_sessions"][1]["entry_time"]
    
    # 3. Simulate Frame 2: Person 1 still in zone (Timestamp T+2s)
    time.sleep(1.1) 
    print("Frame 2: Person 1 still in zone (+1.1s)")
    monitor.update(dets) # Same position
    
    # 4. Simulate Frame 3: Person 1 Leaves (Empty frame or out of zone)
    # Let's say frame is empty (Tracking Lost / Exited View)
    time.sleep(1.1)
    print("Frame 3: Empty (Person 1 gone) (+1.1s)")
    empty_dets = sv.Detections(
        xyxy=np.empty((0, 4)),
        confidence=np.array([]),
        class_id=np.array([]),
        tracker_id=np.array([])
    )
    
    # Identify exit needs timeout.
    # In my code: timeout is 2.0s.
    # We waited 1.1s. Update -> last_seen is still Frame 2 time.
    # time_since_seen = (T+2.2) - (T+1.1) = 1.1s < 2.0s.
    # So they are NOT removed yet.
    
    monitor.update(empty_dets)
    assert 1 in zone_data["active_sessions"], "Person 1 should still be 'active' pending timeout"
    
    # 5. Simulate Frame 4: Timeout Exceeded
    print("Frame 4: Timeout check (+2.5s more)")
    time.sleep(2.5)
    monitor.update(empty_dets)
    
    # Now they should be gone
    assert 1 not in zone_data["active_sessions"], "Person 1 should be removed after timeout"
    assert len(zone_data["completed_sessions"]) == 1, "Should have 1 completed session"
    
    duration = zone_data["completed_sessions"][0]
    print(f"Session Duration: {duration:.2f}s")
    # Expected: Frame 2 Time - Frame 1 Time.
    # Approx 1.1s.
    assert duration > 1.0, "Duration should be > 1.0s"
    
    # 6. Verify CSV Export
    monitor.export_csv()
    csv_path = f"outputs/placed_base_presence_{datetime.now().strftime('%Y-%m-%d')}.csv"
    assert os.path.exists(csv_path), "CSV file should exist"
    
    print("\nTest Passed!")
    print(f"Check output at {csv_path}")

if __name__ == "__main__":
    from datetime import datetime
    test_logic()
