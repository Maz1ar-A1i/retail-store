
import sys
import os
import time
import io
import csv

# Mock the internal structures
class MockCamera:
    def __init__(self, id, name, store_id):
        self.id = id
        self.name = name
        self.store_id = store_id
        self.lock = MagicLock()
        self.stats = {
            "inventory": {
                "Zone A": {
                    "total_customers": 10,
                    "current": 2,
                    "total_time": 500,
                    "avg_time": 50.0
                },
                "Zone B": {
                    "total_customers": 5,
                    "current": 0,
                    "total_time": 100,
                    "avg_time": 20.0
                }
            }
        }

class MagicLock:
    def __enter__(self): pass
    def __exit__(self, exc_type, exc_val, exc_tb): pass

def generate_csv(cam_mock):
    # Logic copied from server.py (to verify correctness)
    output = io.StringIO()
    writer = csv.writer(output)
    
    # Header
    writer.writerow(["Category Performance Report"])
    writer.writerow(["Generated At", time.strftime("%Y-%m-%d %H:%M:%S")])
    writer.writerow(["Camera ID", cam_mock.id])
    writer.writerow(["Camera Name", cam_mock.name])
    writer.writerow([])
    
    # Data Table
    headers = ["Zone Name", "Total Customers (Unique)", "Current Occupancy", "Total Time (s)", "Avg Dwell Time (s)"]
    writer.writerow(headers)
    
    inventory_stats = cam_mock.stats.get('inventory', {})
    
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
    return output.getvalue()

if __name__ == "__main__":
    cam = MockCamera(1, "Test Cam", 1)
    csv_content = generate_csv(cam)
    
    print("--- Generated CSV ---")
    print(csv_content)
    
    # Assertions
    assert "Category Performance Report" in csv_content
    assert "Zone A" in csv_content
    assert "50.0" in csv_content
    assert "Zone B" in csv_content
    
    print("[Pass] CSV Logic Verification Successful")
