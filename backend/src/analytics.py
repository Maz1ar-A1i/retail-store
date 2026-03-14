import cv2
import supervision as sv
import numpy as np
from . import config

class AnalyticsEngine:
    def __init__(self):
        # Tools
        self.box_annotator = sv.BoxAnnotator()
        self.label_annotator = sv.LabelAnnotator()
        self.trace_annotator = sv.TraceAnnotator()

        # 1. Footfall
        self.line_start = sv.Point(*config.FOOTFALL_LINE_START)
        self.line_end = sv.Point(*config.FOOTFALL_LINE_END)
        self.line_zone = sv.LineZone(start=self.line_start, end=self.line_end)
        self.line_zone_annotator = sv.LineZoneAnnotator(thickness=2, text_thickness=1, text_scale=0.5)

        # 2. Zones
        self.zones = {
            "Cash Counter": sv.PolygonZone(polygon=config.ZONE_CASH_COUNTER, triggering_anchors=[sv.Position.INTERSECT]),
            "Queue": sv.PolygonZone(polygon=config.ZONE_QUEUE, triggering_anchors=[sv.Position.INTERSECT]) if hasattr(config, "ZONE_QUEUE") else sv.PolygonZone(polygon=config.ZONE_CASH_COUNTER, triggering_anchors=[sv.Position.INTERSECT]),
            "Product A": sv.PolygonZone(polygon=config.ZONE_PRODUCT_A, triggering_anchors=[sv.Position.INTERSECT]),
            "Restricted": sv.PolygonZone(polygon=config.ZONE_RESTRICTED, triggering_anchors=[sv.Position.INTERSECT])
        }
        
        self.zone_annotators = {
            name: sv.PolygonZoneAnnotator(zone=zone, color=sv.Color.RED, thickness=2, text_thickness=1, text_scale=0.5)
            for name, zone in self.zones.items()
        }

        # Dwell Time Tracking
        # Map tracker_id -> start_time
        self.dwell_times = {} 

    def update(self, frame, detections):
        """
        Process frame and detections to update all analytics.
        """
        # Filter for persons only
        detections = detections[detections.class_id == config.CLASS_PERSON]

        # 1. Footfall
        self.line_zone.trigger(detections=detections)
        
        # 2. Zone Triggers
        zone_status = {}
        for name, zone in self.zones.items():
            is_present = zone.trigger(detections=detections)
            zone_status[name] = is_present # Boolean array of presence

        return zone_status

    def annotate(self, frame, detections):
        """
        Draw all analytics on the frame.
        """
        # Filter
        detections = detections[detections.class_id == config.CLASS_PERSON]

        labels = [
            f"#{tracker_id}"
            for tracker_id
            in detections.tracker_id
        ]

        # Draw Tracks
        frame = self.trace_annotator.annotate(scene=frame, detections=detections)
        frame = self.box_annotator.annotate(scene=frame, detections=detections)
        frame = self.label_annotator.annotate(scene=frame, detections=detections, labels=labels)

        # Draw Line
        self.line_zone_annotator.annotate(frame=frame, line_counter=self.line_zone)

        # Draw Zones
        for name, annotator in self.zone_annotators.items():
            frame = annotator.annotate(scene=frame)

        return frame

    def get_stats(self):
        return {
            "In": self.line_zone.in_count,
            "Out": self.line_zone.out_count,
            "Zones": {name: zone.current_count for name, zone in self.zones.items()}
        }
