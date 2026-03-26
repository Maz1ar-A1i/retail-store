# Theft Prevention - Quick Start Guide

## 5-Minute Setup

### Step 1: Zone Configuration (In Your Camera Setup UI)

Create these zones for your main store camera:

1. **Store Entrance**
   - Type: `in` (or `in_legacy`)
   - Polygon: Draw around your store entrance
   - Purpose: Detect customers entering

2. **Checkout Counter** ⭐ CRITICAL
   - Type: `cash_counter`
   - Polygon: Draw around your checkout/billing counter
   - Purpose: Mark customers as "cleared" when they reach checkout

3. **Store Exit**
   - Type: `out` (or `out_legacy`)
   - Polygon: Draw around your store exit
   - Purpose: Detect when customers are leaving

4. (Optional) **Product Areas**
   - Type: `product`
   - Polygon: Draw around product aisles/sections
   - Purpose: Track movement through store

### Step 2: Start the System

The theft prevention module starts automatically when you run the backend:

```bash
cd backend
python -m uvicorn src.server:app --host 0.0.0.0 --port 8000
```

That's it! The system is now tracking customers.

## What Happens

When running:

1. ✅ **Customer Enters**: System generates unique ID, starts tracking
2. ✅ **Customer Browses**: Movement through zones is logged
3. ✅ **Customer Reaches Checkout**: Marked as "CLEARED" ✓
4. ⚠️ **Customer Leaves Without Checkout**: Alert generated 🚨

## Viewing Alerts

### In Code/Terminal
Alerts appear in real-time with format:
```
⚠️ THEFT ALERT [HIGH]: abc12def - Left without checkout after 5 zones
```

### Via API
```bash
# Get recent alerts
curl http://localhost:8000/analytics/theft_prevention/alerts

# Get summary dashboard
curl http://localhost:8000/analytics/theft_prevention/dashboard

# Download CSV report
curl http://localhost:8000/analytics/theft_prevention/report > alerts.csv
```

## Key Features

| Feature | Details |
|---------|---------|
| **Unique IDs** | Random 8-char ID per customer session |
| **Zone Tracking** | Logs ALL zones visited |
| **Checkout Verification** | Auto-detects if customer reached cash counter |
| **Smart Alerts** | Severity based on zones visited (1-2=LOW, 3-4=MED, 5+=HIGH) |
| **Real-time** | Instant alerts as customer leaves |
| **Anonymous** | No personal data stored, only session tracking |

## Example Scenarios

### Scenario 1: Legitimate Purchase ✓
```
14:32:15 - Customer enters (ID: abc12def)
14:32:45 - Enters Product Zone 1
14:33:20 - Enters Product Zone 2
14:33:55 - Reaches Cash Counter
         → CLEARED ✓ (Legitimate transaction recorded)
```

### Scenario 2: Suspicious Departure ⚠️
```
14:35:00 - Customer enters (ID: xyz78hij)
14:35:30 - Enters Product Zone 1
14:36:15 - Enters Product Zone 2
14:37:00 - Enters Product Zone 3
14:37:45 - Detected in Exit Zone
         → ALERT: LEFT WITHOUT CHECKOUT [MEDIUM]
         → Alert recorded with 3 zones visited
```

## Alert Interpretation

### HIGH Alert (5+ zones)
- Customer visited many areas
- Did NOT reach checkout
- **Action**: Review security footage, check inventory for missing items

### MEDIUM Alert (3-4 zones)
- Customer visited multiple areas
- Did NOT reach checkout
- **Action**: Monitor with caution, could be browsing

### LOW Alert (1-2 zones)
- Customer in store briefly
- Did NOT reach checkout
- **Action**: Likely just browsing, lower priority

## Database Queries (For Developers)

### View all active customer sessions
```sql
SELECT * FROM customer_tracking WHERE status = 'active';
```

### See zones visited by a customer
```sql
SELECT DISTINCT zone_name, COUNT(*) as visits
FROM customer_zone_history
WHERE customer_id = 'abc12def'
GROUP BY zone_name;
```

### View all theft alerts from today
```sql
SELECT * FROM theft_alerts 
WHERE DATE(alert_time) = DATE('now') 
ORDER BY severity DESC;
```

## Troubleshooting

| Problem | Solution |
|---------|----------|
| **No alerts generated** | Check cash_counter zone is defined |
| **No customers tracked** | Check entry zone is properly drawn |
| **False positives** | Reduce zone_count threshold in alert creation |
| **Missing zones in alerts** | Verify zone types are correctly set |

## Video Feed Integration

Alerts appear overlaid on the video feed when monitoring:
- Entry alerts show when customer enters
- Checkout alerts show when customer paid
- Theft alerts show in RED when suspicious activity detected

## Next Steps

1. ✅ Set up your zones properly in camera config
2. ✅ Start the backend server
3. ✅ Walk through the entry zone to test
4. ✅ Check `/analytics/theft_prevention/alerts` endpoint
5. ✅ View alerts in real-time dashboards
6. ✅ Download CSV reports for loss prevention team

## Support

For detailed documentation, see: **THEFT_PREVENTION_SETUP.md**

For API reference, check: **server.py** (`/analytics/theft_prevention/*` endpoints)
