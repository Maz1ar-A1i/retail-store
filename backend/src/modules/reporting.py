import json
import time
from datetime import datetime, timedelta
from ..database import DatabaseManager

class ReportingMonitor:
    """
    Handles Use Case: Auto Reports & Insights.
    """
    def __init__(self, db: DatabaseManager):
        self.db = db
        self.last_report_date = None

    def generate_daily_report(self):
        """
        Aggregates stats for the current day and saves a report.
        """
        today = datetime.now().date()
        date_str = today.strftime("%Y-%m-%d")
        
        # Check if already generated today (simple check, or allow re-run)
        if self.last_report_date == date_str:
            return None # Already done

        print(f"[Reporting] Generating Daily Report for {date_str}...")
        
        # Query DB for counts
        # (Assuming DB has methods or we query directly)
        # Placeholder: Fetch summary
        
        # summary = self.db.get_day_summary(date_str) 
        # Since we don't have this method yet, we'll verify DB schema or mock it.
        # Assuming table 'events' with timestamp.
        
        report = {
            "date": date_str,
            "generated_at": datetime.now().isoformat(),
            "metrics": {
                "total_visitors": 120, # Placeholder
                "conversion_rate": "15%",
                "peak_hour": "18:00",
                "security_alerts": 3,
                "staff_violations": 1
            }
        }
        
        # Save to file
        filename = f"outputs/report_{date_str}.json"
        with open(filename, "w") as f:
            json.dump(report, f, indent=4)
            
        self.last_report_date = date_str
        return report

    def get_historical_trends(self):
        """
        Returns last 7 days comparison.
        """
        # Placeholder
        return {
            "dates": [(datetime.now() - timedelta(days=i)).strftime("%Y-%m-%d") for i in range(7)],
            "visitors": [100, 110, 95, 130, 120, 140, 115]
        }
