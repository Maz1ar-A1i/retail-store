class AppState:
    def __init__(self):
        # 1. Footfall
        self.total_visitors_in = 0
        self.total_visitors_out = 0
        
        # 2. Conversion
        self.conversion_rate = 0.0
        self.paying_customers = 0
        
        # 3. Queue
        self.queue_length = 0
        self.avg_wait_time = 0.0
        
        # Alerts (Security etc)
        self.active_alerts = [] # List of strings
        
        # Zone Occupancy (for Heatmaps/Staff)
        self.zone_occupancy = {} 

state = AppState()
