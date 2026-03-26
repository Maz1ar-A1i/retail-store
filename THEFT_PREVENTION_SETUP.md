# Theft Prevention & Customer Tracking Feature

## Overview

The Theft Prevention & Customer Tracking system is a sophisticated feature that monitors customer behavior to detect potential theft and suspicious activity. The system works by:

1. **Generating unique IDs** for each customer when they enter the store
2. **Tracking movement** through various zones (product areas, etc.)
3. **Monitoring checkout behavior** - verifying if customer reaches the cash counter
4. **Generating alerts** for customers who leave without visiting checkout

## How It Works

### Customer Journey Flow

```
Customer Enters Store (In Zone/In Legacy Zone)
    ↓
System generates Unique Customer ID & starts tracking
    ↓
Customer moves through zones (Product Zones, Areas, etc.)
    ↓
System logs ALL zones visited and tracks count
    ↓
Two possible outcomes:
    ├─ GOOD: Customer reaches Cash Counter
    │   └─ Customer marked as "CLEARED" - Legitimate transaction
    │
    └─ SUSPICIOUS: Customer leaves (Out Zone/Out Legacy) WITHOUT cash counter
        └─ System generates THEFT ALERT with:
            - Customer ID
            - Zones visited
            - Zone count
            - Severity level (based on zones visited)
```

### Alert Severity Levels

- **LOW**: Customer visited 1-2 zones without checkout
- **MEDIUM**: Customer visited 3-4 zones without checkout
- **HIGH**: Customer visited 5+ zones without checkout

## Zone Configuration

### Required Zone Types

For the theft prevention system to work properly, you need to configure these zone types in your camera setup:

#### 1. **Entry Zones** (IN / IN_LEGACY)
- Where customers enter the store
- Triggers: Customer ID generation
- Types: `in`, `traffic_zone_in`, `in_legacy`

#### 2. **Exit Zones** (OUT / OUT_LEGACY)
- Where customers leave the store
- Triggers: Departure tracking and alert generation if no checkout
- Types: `out`, `traffic_zone_out`, `out_legacy`

#### 3. **Cash Counter Zone** ⭐ IMPORTANT
- Where the billing/checkout counter is located
- Triggers: Marks customer as legitimate transaction
- Type: `cash_counter`
- When a customer is detected in this zone, they are marked as "CLEARED"

#### 4. **Product Zones** (Optional but useful)
- Areas where products are displayed (Electronics, Clothing, etc.)
- Helps categorize customer movement
- Type: `product`, `traffic_zone_shelf`

### Zone Configuration Example

In your camera's zone setup, ensure you have:

```
Camera: Main Store View
├── Zone 1: "Store Entrance" (type: in)
├── Zone 2: "Product Section 1" (type: product)
├── Zone 3: "Product Section 2" (type: product)
├── Zone 4: "Checkout Counter" (type: cash_counter) ⭐ CRITICAL
└── Zone 5: "Store Exit" (type: out)
```

## API Endpoints

### 1. Get Theft Prevention Alerts

```
GET /analytics/theft_prevention/alerts
```

**Parameters:**
- `limit` (optional): Number of alerts to retrieve (default: 50, max: 500)
- `status` (optional): Filter by status - `active` or `resolved` (default: `active`)

**Response:**
```json
[
  {
    "id": 1,
    "customer_id": "abc12def",
    "alert_type": "left_without_checkout",
    "description": "Customer visited 4 zone(s): Product Section 1, Product Section 2 and left without reaching cash counter",
    "zone_count": 4,
    "alert_time": "2026-03-26 14:32:15",
    "severity": "high",
    "cam_name": "Main Store"
  },
  ...
]
```

### 2. Get Theft Prevention Dashboard

```
GET /analytics/theft_prevention/dashboard
```

**Response:**
```json
{
  "total_alerts": 15,
  "high_severity_alerts": 3,
  "medium_severity_alerts": 7,
  "low_severity_alerts": 5,
  "customers_cleared": 142,
  "avg_zones_visited": 3.2
}
```

### 3. Export Theft Prevention Report

```
GET /analytics/theft_prevention/report
```

**Returns:** CSV file with all theft prevention alerts

## Database Tables

### customer_tracking
Stores active and historical customer sessions

| Column | Type | Description |
|--------|------|-------------|
| id | INTEGER | Primary key |
| customer_id | TEXT | Unique customer session ID |
| cam_id | INTEGER | Camera ID |
| entry_track_id | INTEGER | YOLO tracker ID at entry |
| entry_time | DATETIME | When customer entered |
| exit_time | DATETIME | When customer left (NULL if active) |
| is_cleared | INTEGER | 1 if reached checkout, 0 otherwise |
| visited_cash_counter | INTEGER | 1 if visited checkout |
| status | TEXT | `active`, `cleared`, or `ended` |

### customer_zone_history
Logs every zone entry/exit for each customer

| Column | Type | Description |
|--------|------|-------------|
| id | INTEGER | Primary key |
| customer_id | TEXT | Customer session ID |
| zone_id | INTEGER | Zone ID |
| zone_name | TEXT | Zone name (for reports) |
| entry_time | DATETIME | When entered zone |
| exit_time | DATETIME | When exited zone (NULL if still in) |
| cam_id | INTEGER | Camera ID |

### theft_alerts
Suspicious behavior alerts

| Column | Type | Description |
|--------|------|-------------|
| id | INTEGER | Primary key |
| customer_id | TEXT | Customer who triggered alert |
| cam_id | INTEGER | Camera ID |
| alert_type | TEXT | Type of alert (e.g., `left_without_checkout`) |
| description | TEXT | Alert details |
| zones_visited | TEXT | Comma-separated zone names |
| zone_count | INTEGER | Number of zones visited |
| alert_time | DATETIME | When alert was generated |
| severity | TEXT | `low`, `medium`, or `high` |
| status | TEXT | `active` or `resolved` |

## Integration with Existing System

The theft prevention module integrates seamlessly with the existing video analysis pipeline:

1. ✅ Uses the same zone definitions as traffic monitoring
2. ✅ Leverages YOLO person tracking (class_id == 0)
3. ✅ Stores data in the same database
4. ✅ Generates alerts integrated with other system alerts
5. ✅ Respects existing RBAC (Role-Based Access Control)

## Usage in Code

### Video Stream Processing

The module is automatically initialized and called in the main processing loop:

```python
from src.modules.theft_prevention import TheftPreventionMonitor

# Initialize
module_theft = TheftPreventionMonitor(db, zones=camera_zones, cam_id=camera_id)

# In processing loop
theft_stats = module_theft.update(detections)

# Access results
alerts = theft_stats['alerts']  # List of alert messages
active_customers = theft_stats['active_customers']  # Count of tracked customers
```

### Alert Messages

The system generates these types of messages:

1. **Entry Alert**: `CUSTOMER ENTRY: abc12def (Track 42)`
2. **Checkout Alert**: `CUSTOMER CHECKOUT: abc12def reached cash counter`
3. **Theft Alert**: `⚠️ THEFT ALERT [HIGH]: abc12def - Left without checkout after 5 zones`

## Best Practices

### 1. **Zone Setup**
- Ensure cash counter zone is clearly defined
- Make entry/exit zones non-overlapping with product zones
- Use entry zones that cover all store entrances

### 2. **Monitoring**
- Regularly review theft alerts dashboard
- Check high-severity alerts immediately
- Look for patterns in suspicious behavior

### 3. **False Positives**
- Some legitimate customers may browse without purchasing
- Use alerts as guidance, not definitive proof
- Combine with video review for confirmation

### 4. **Privacy**
- Customer IDs are randomly generated (not linked to personal data)
- All tracking is anonymous and session-based
- Data is only stored for security/business intelligence purposes

## Testing the Feature

### Manual Testing Steps

1. **Setup**: Configure zones for a test camera
2. **Start System**: Run the backend server with zones configured
3. **Enter Store**: Walk through entry zone (triggers ID generation)
4. **Move Around**: Walk through product zones (tracked)
5. **Two Scenarios**:
   - **Scenario A**: Walk to cash counter → System marks as cleared
   - **Scenario B**: Walk out exit without cash counter → Generates alert

### Checking Results

```bash
# View recent alerts
curl http://localhost:8000/analytics/theft_prevention/alerts

# Get dashboard summary
curl http://localhost:8000/analytics/theft_prevention/dashboard

# Download report
curl http://localhost:8000/analytics/theft_prevention/report > alerts.csv
```

## Troubleshooting

### No Customers Being Tracked
- **Check**: Are entry zones properly configured?
- **Check**: Are people being detected? (YOLO confidence threshold)
- **Fix**: Lower CONFIDENCE_THRESHOLD in config.py if needed

### Alerts Not Generated
- **Check**: Is the cash counter zone defined?
- **Check**: Is the exit zone properly detecting departures?
- **Debug**: Check database entries in `customer_tracking` table

### High False Positive Rate
- **Check**: Are product zones overlapping?
- **Solution**: Refine zone polygons to reduce overlap
- **Consider**: Increase zone_count threshold for alerts

## Future Enhancements

Potential improvements to the theft prevention system:

- [ ] Dwell time tracking per zone
- [ ] Temporal analysis (peak theft times)
- [ ] Facial recognition to track repeat offenders
- [ ] Integration with POS system
- [ ] Machine learning to predict suspicious behavior patterns
- [ ] Real-time alerts to staff/security
- [ ] Customer behavior heatmaps

## Summary

The Theft Prevention & Customer Tracking feature provides:

✅ **Real-time monitoring** of customer movement  
✅ **Automatic detection** of suspicious checkout behavior  
✅ **Comprehensive alerts** with severity levels  
✅ **Detailed reporting** for loss prevention  
✅ **Seamless integration** with existing system  
✅ **Anonymous tracking** respecting privacy  

Configure your zones properly and the system will automatically protect your store while providing valuable business intelligence!
