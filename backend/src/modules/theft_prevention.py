"""
Theft Prevention & Customer Tracking Module
Monitors customer movement through zones and detects suspicious behavior.
"""

import json
import time
import numpy as np
from src.utils import supervision_stub as sv
from src.database import DatabaseManager


class TheftPreventionMonitor:
    """
    Handles customer tracking and theft prevention.
    
    Features:
    - Generate unique ID for each customer entering the store
    - Track customer movement through zones
    - Monitor if customer reaches cash counter
    - Alert if customer leaves without checkout
    """
    
    def __init__(self, db: DatabaseManager, zones: list = [], cam_id=None):
        self.db = db
        self.cam_id = cam_id
        self.active_customers = {}  # {track_id: customer_id}
        self.customer_zones = {}  # {customer_id: {zone_id: entry_time}}
        self.alerts = []
        self.last_alert_time = {}
        self.alert_cooldown = 5  # seconds between alerts per customer
        
        # Zone references
        self.entry_zones = []
        self.exit_zones = []
        self.cash_counter_zones = []
        self.product_zones = []
        
        # Parse zones
        self.parse_zones(zones)
        
        print(f"[TheftPrevention] Initialized with {len(self.entry_zones)} entry zones, "
              f"{len(self.cash_counter_zones)} cash counter zones")
    
    def parse_zones(self, zones):
        """Parse zone definitions from database."""
        for z in zones:
            zone_type = z.get('type', '')
            
            try:
                points = json.loads(z['points'])
                poly = np.array(points, np.int32)
                zone_obj = sv.PolygonZone(polygon=poly, triggering_anchors=[sv.Position.CENTER])
                
                zone_data = {
                    "id": z['id'],
                    "name": z['name'],
                    "zone": zone_obj,
                    "polygon": poly
                }
                
                # Categorize zones
                if zone_type in ['in', 'traffic_zone_in', 'in_legacy']:
                    self.entry_zones.append(zone_data)
                    print(f"[TheftPrevention] Entry zone: {z['name']}")
                
                elif zone_type in ['out', 'traffic_zone_out', 'out_legacy']:
                    self.exit_zones.append(zone_data)
                    print(f"[TheftPrevention] Exit zone: {z['name']}")
                
                elif zone_type == 'cash_counter':
                    self.cash_counter_zones.append(zone_data)
                    print(f"[TheftPrevention] Cash counter zone: {z['name']}")
                
                elif zone_type in ['product', 'traffic_zone_shelf']:
                    self.product_zones.append(zone_data)
                    print(f"[TheftPrevention] Product zone: {z['name']}")
            
            except Exception as e:
                print(f"[TheftPrevention] Error parsing zone {z['name']}: {e}")
    
    def update(self, detections):
        """
        Update customer tracking based on detections.
        
        Args:
            detections: supervision Detections object from YOLO tracking
        
        Returns:
            Dictionary with tracking info and alerts
        """
        self.alerts = []
        current_time = time.time()
        
        if detections is None or len(detections) == 0:
            return {"alerts": self.alerts, "active_customers": len(self.active_customers)}
        
        # Filter for persons only (class_id == 0)
        if detections.class_id is not None:
            person_mask = (detections.class_id == 0)
            person_detections = detections[person_mask]
        else:
            person_detections = detections
        
        if len(person_detections) == 0:
            return {"alerts": self.alerts, "active_customers": len(self.active_customers)}
        
        # Get current tracker IDs
        current_track_ids = set()
        if person_detections.tracker_id is not None:
            for i, tid in enumerate(person_detections.tracker_id):
                if tid is not None and tid >= 0:
                    current_track_ids.add(int(tid))
                    
                    # Check if this is a new track (entry)
                    if tid not in self.active_customers:
                        self._handle_customer_entry(int(tid), person_detections, i)
        
        # Check zones for active customers
        self._update_customer_zones(person_detections)
        
        # Check for customers leaving without checkout
        self._check_departures(current_track_ids, current_time)
        
        # Clean up old customers
        self._cleanup_old_customers()
        
        return {
            "alerts": self.alerts,
            "active_customers": len(self.active_customers),
            "tracked_customers": list(self.active_customers.values())
        }
    
    def _handle_customer_entry(self, track_id, detections, detection_idx):
        """Handle when a new customer enters the store."""
        # Check if entering through entry zone
        for entry_zone in self.entry_zones:
            zone = entry_zone["zone"]
            if zone.trigger(detections=detections[[detection_idx]]).any():
                # Generate customer ID
                customer_id = self.db.create_customer_session(self.cam_id, track_id)
                
                if customer_id:
                    self.active_customers[track_id] = customer_id
                    self.customer_zones[customer_id] = {}
                    
                    msg = f"CUSTOMER ENTRY: {customer_id} (Track {track_id})"
                    self.alerts.append(msg)
                    self.db.log_event("customer_entry", msg)
                    print(f"[TheftPrevention] {msg}")
                break
    
    def _update_customer_zones(self, detections):
        """Track which zones each customer is currently in."""
        if detections.tracker_id is None:
            return
        
        # Check entry zones
        for entry_zone in self.entry_zones:
            zone = entry_zone["zone"]
            in_zone = zone.trigger(detections=detections)
            
            for i, is_in in enumerate(in_zone):
                if is_in and detections.tracker_id[i] is not None:
                    track_id = int(detections.tracker_id[i])
                    if track_id in self.active_customers:
                        customer_id = self.active_customers[track_id]
                        self._add_customer_to_zone(customer_id, entry_zone)
        
        # Check exit zones
        for exit_zone in self.exit_zones:
            zone = exit_zone["zone"]
            in_zone = zone.trigger(detections=detections)
            
            for i, is_in in enumerate(in_zone):
                if is_in and detections.tracker_id[i] is not None:
                    track_id = int(detections.tracker_id[i])
                    if track_id in self.active_customers:
                        customer_id = self.active_customers[track_id]
                        self._add_customer_to_zone(customer_id, exit_zone)
        
        # Check cash counter zones
        for cash_zone in self.cash_counter_zones:
            zone = cash_zone["zone"]
            in_zone = zone.trigger(detections=detections)
            
            for i, is_in in enumerate(in_zone):
                if is_in and detections.tracker_id[i] is not None:
                    track_id = int(detections.tracker_id[i])
                    if track_id in self.active_customers:
                        customer_id = self.active_customers[track_id]
                        self._mark_cash_counter_visit(customer_id)
        
        # Check product zones
        for product_zone in self.product_zones:
            zone = product_zone["zone"]
            in_zone = zone.trigger(detections=detections)
            
            for i, is_in in enumerate(in_zone):
                if is_in and detections.tracker_id[i] is not None:
                    track_id = int(detections.tracker_id[i])
                    if track_id in self.active_customers:
                        customer_id = self.active_customers[track_id]
                        self._add_customer_to_zone(customer_id, product_zone)
    
    def _add_customer_to_zone(self, customer_id, zone_data):
        """Log customer entry into a zone."""
        zone_id = zone_data["id"]
        zone_name = zone_data["name"]
        
        if customer_id not in self.customer_zones:
            self.customer_zones[customer_id] = {}
        
        # Only log if not already in zone
        if zone_id not in self.customer_zones[customer_id]:
            self.customer_zones[customer_id][zone_id] = time.time()
            self.db.log_customer_zone_entry(customer_id, zone_id, zone_name, self.cam_id)
    
    def _mark_cash_counter_visit(self, customer_id):
        """Mark that customer reached the cash counter (legitimate transaction)."""
        # Only mark once
        cursor = self.db.conn.cursor()
        cursor.execute("SELECT visited_cash_counter FROM customer_tracking WHERE customer_id = ?", (customer_id,))
        row = cursor.fetchone()
        
        if row and not row[0]:  # Not yet marked as visited
            self.db.mark_customer_cash_visited(customer_id)
            msg = f"CUSTOMER CHECKOUT: {customer_id} reached cash counter"
            self.alerts.append(msg)
            self.db.log_event("customer_checkout", msg)
            print(f"[TheftPrevention] {msg}")
    
    def _check_departures(self, current_track_ids, current_time):
        """Check for customers leaving the store without checkout."""
        tracks_to_remove = []
        
        for track_id, customer_id in list(self.active_customers.items()):
            # If track is no longer in detections, customer may be leaving
            if track_id not in current_track_ids:
                # Verify customer is actually leaving
                cursor = self.db.conn.cursor()
                cursor.execute("""
                    SELECT visited_cash_counter, entry_time 
                    FROM customer_tracking 
                    WHERE customer_id = ?
                """, (customer_id,))
                row = cursor.fetchone()
                
                if row:
                    visited_cash = row[0]
                    entry_time = row[1]
                    
                    # Check if customer visited cash counter
                    if not visited_cash:
                        # Customer left without checkout - create alert
                        zone_count = len(self.customer_zones.get(customer_id, {}))
                        
                        if zone_count > 0:  # Only alert if visited zones
                            # Get zones visited
                            cursor.execute("""
                                SELECT GROUP_CONCAT(DISTINCT zone_name, ', ')
                                FROM customer_zone_history
                                WHERE customer_id = ?
                            """, (customer_id,))
                            zone_row = cursor.fetchone()
                            zones_visited = zone_row[0] if zone_row and zone_row[0] else "Unknown"
                            
                            # Create alert
                            alert_id = self.db.create_theft_alert(
                                customer_id,
                                self.cam_id,
                                "left_without_checkout",
                                f"Customer visited {zone_count} zone(s): {zones_visited} and left without payment",
                                zones_visited,
                                zone_count
                            )
                            
                            # End session with alert
                            self.db.end_customer_session(customer_id, trigger_theft_alert=False)
                            
                            severity = "HIGH" if zone_count >= 5 else "MEDIUM" if zone_count >= 3 else "LOW"
                            msg = f"⚠️ THEFT ALERT [{severity}]: {customer_id} - Left without checkout after {zone_count} zones"
                            self.alerts.append(msg)
                            self.db.log_event("theft_alert", msg)
                            print(f"[TheftPrevention] {msg}")
                        else:
                            # End session normally (no zones visited)
                            self.db.end_customer_session(customer_id, trigger_theft_alert=False)
                    else:
                        # Customer checked out - end session normally
                        self.db.end_customer_session(customer_id, trigger_theft_alert=False)
                
                tracks_to_remove.append(track_id)
        
        # Remove departed customers
        for track_id in tracks_to_remove:
            customer_id = self.active_customers.pop(track_id, None)
            if customer_id:
                self.customer_zones.pop(customer_id, None)
    
    def _cleanup_old_customers(self):
        """Clean up stale customer tracking data (older than 30 minutes)."""
        current_time = time.time()
        max_age = 1800  # 30 minutes
        
        customers_to_remove = []
        for customer_id, zones in list(self.customer_zones.items()):
            # Check if all zone entries are old
            old_entries = [t for t in zones.values() if current_time - t > max_age]
            if len(old_entries) == len(zones) and len(zones) > 0:
                customers_to_remove.append(customer_id)
        
        # Remove old customers from tracking
        for customer_id in customers_to_remove:
            track_id = [k for k, v in self.active_customers.items() if v == customer_id]
            if track_id:
                self.active_customers.pop(track_id[0], None)
            self.customer_zones.pop(customer_id, None)
    
    def annotate(self, frame):
        """Annotate frame with customer tracking visualization."""
        # Optional: Draw zones and info on frame
        # For now, just return the frame unchanged
        return frame
