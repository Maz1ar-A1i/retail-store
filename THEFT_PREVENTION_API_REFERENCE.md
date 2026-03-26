# Theft Prevention API - Developer Quick Reference

## API Base URL
```
http://localhost:8000
```

## Authentication
All endpoints require JWT token in header:
```http
Authorization: Bearer <your_jwt_token>
```

## Endpoints

### 1. Get Theft Alerts

```http
GET /analytics/theft_prevention/alerts?limit=50&status=active
```

**Parameters**:
- `limit` (optional): 1-500, default 50
- `status` (optional): `active` | `resolved`, default `active`

**Response** (200 OK):
```json
[
  {
    "id": 1,
    "customer_id": "abc12def",
    "alert_type": "left_without_checkout",
    "description": "Customer visited 4 zone(s): Electronics, Clothing, Food, and left without checkout",
    "zone_count": 4,
    "alert_time": "2026-03-26T14:32:15",
    "severity": "high",
    "cam_name": "Main Floor Camera"
  },
  ...more alerts...
]
```

**Error Responses**:
- 403 Forbidden: If user is admin
- 401 Unauthorized: If not authenticated

---

### 2. Get Dashboard Metrics

```http
GET /analytics/theft_prevention/dashboard
```

**Response** (200 OK):
```json
{
  "total_alerts": 24,
  "high_severity_alerts": 5,
  "medium_severity_alerts": 12,
  "low_severity_alerts": 7,
  "customers_cleared": 485,
  "avg_zones_visited": 3.45
}
```

**Metrics Explained**:
- `total_alerts`: Total suspicious customers this period
- `high_severity_alerts`: Visited 5+ zones without checkout
- `medium_severity_alerts`: Visited 3-4 zones without checkout
- `low_severity_alerts`: Visited 1-2 zones without checkout
- `customers_cleared`: Legitimate transactions completed
- `avg_zones_visited`: Average zones per suspicious customer

---

### 3. Download CSV Report

```http
GET /analytics/theft_prevention/report
```

**Response** (200 OK):
- Content-Type: `text/csv`
- File: `theft_prevention_report_YYYYMMDD_HHMMSS.csv`

**CSV Format**:
```csv
Theft Prevention Alert Report
Generated,2026-03-26 14:32:15

Customer ID,Alert Type,Severity,Zones Visited,Description,Time
abc12def,left_without_checkout,high,4,Customer visited 4 zone(s): ...,2026-03-26 14:32:15
xyz78hij,left_without_checkout,medium,3,Customer visited 3 zone(s): ...,2026-03-26 14:15:42
...
```

---

## Code Examples

### JavaScript/React Frontend

#### Fetch Recent Alerts

```javascript
async function getTheftAlerts() {
  const response = await fetch(
    'http://localhost:8000/analytics/theft_prevention/alerts?limit=100&status=active',
    {
      headers: {
        'Authorization': `Bearer ${localStorage.getItem('token')}`
      }
    }
  );
  
  if (!response.ok) {
    if (response.status === 403) {
      console.error('Access denied: Admins cannot view theft data');
    }
    throw new Error('Failed to fetch alerts');
  }
  
  return await response.json();
}

// Usage
getTheftAlerts().then(alerts => {
  alerts.forEach(alert => {
    console.log(`[${alert.severity.toUpperCase()}] ${alert.customer_id}: ${alert.description}`);
  });
});
```

#### Display Dashboard Widget

```javascript
async function loadDashboard() {
  const response = await fetch(
    'http://localhost:8000/analytics/theft_prevention/dashboard',
    {
      headers: { 'Authorization': `Bearer ${token}` }
    }
  );
  
  const stats = await response.json();
  
  return (
    <div className="theft-dashboard">
      <div className="stat">
        <h3>Total Alerts</h3>
        <p>{stats.total_alerts}</p>
      </div>
      
      <div className="stat danger">
        <h3>High Severity</h3>
        <p>{stats.high_severity_alerts}</p>
      </div>
      
      <div className="stat">
        <h3>Customers Cleared</h3>
        <p>{stats.customers_cleared}</p>
      </div>
      
      <div className="stat">
        <h3>Avg Zones Visited</h3>
        <p>{stats.avg_zones_visited.toFixed(2)}</p>
      </div>
    </div>
  );
}
```

#### Real-Time Alert Display

```javascript
class AlertMonitor {
  constructor(refreshInterval = 5000) {
    this.refreshInterval = refreshInterval;
    this.lastAlertId = 0;
    this.start();
  }
  
  async start() {
    setInterval(async () => {
      const alerts = await getTheftAlerts();
      
      // Always show new alerts
      alerts
        .filter(a => a.id > this.lastAlertId)
        .forEach(alert => {
          this.showNotification(alert);
          this.lastAlertId = Math.max(this.lastAlertId, alert.id);
        });
    }, this.refreshInterval);
  }
  
  showNotification(alert) {
    const severity = alert.severity.toUpperCase();
    const emoji = {
      'HIGH': '🚨',
      'MEDIUM': '⚠️',
      'LOW': 'ℹ️'
    }[severity];
    
    console.log(`${emoji} [${severity}] Customer ${alert.customer_id}`);
    console.log(`   Visited: ${alert.zone_count} zones`);
    console.log(`   ${alert.description}`);
    
    // Could also show toast notification, sound alert, etc.
  }
}

// Start monitoring
const monitor = new AlertMonitor(5000); // Check every 5 seconds
```

#### Export to CSV

```javascript
async function exportAlerts() {
  const response = await fetch(
    'http://localhost:8000/analytics/theft_prevention/report',
    {
      headers: { 'Authorization': `Bearer ${token}` }
    }
  );
  
  const csv = await response.text();
  
  // Download file
  const blob = new Blob([csv], { type: 'text/csv' });
  const url = window.URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `theft_alerts_${new Date().toISOString().slice(0,10)}.csv`;
  a.click();
}
```

---

### Python Backend

#### Query Database Directly

```python
from src.database import DatabaseManager

db = DatabaseManager()

# Get recent alerts
alerts = db.get_theft_alerts(store_id=1, limit=100, status='active')
for alert in alerts:
    print(f"[{alert['severity']}] {alert['customer_id']}: {alert['description']}")

# Get dashboard stats
dashboard = db.conn.cursor()
dashboard.execute("""
    SELECT 
        COUNT(*) as total,
        SUM(CASE WHEN severity='high' THEN 1 ELSE 0 END) as high_count
    FROM theft_alerts
    WHERE store_id = 1 AND alert_time >= datetime('now', '-24 hours')
""")
total, high = dashboard.fetchone()
print(f"Total alerts (24h): {total}, High severity: {high}")
```

#### Process Alerts Programmatically

```python
def generate_daily_report(store_id):
    db = DatabaseManager()
    alerts = db.get_theft_alerts(store_id=store_id, limit=500)
    
    # Group by severity
    by_severity = {}
    for alert in alerts:
        severity = alert['severity'].upper()
        if severity not in by_severity:
            by_severity[severity] = []
        by_severity[severity].append(alert)
    
    # Generate summary
    report = f"""
    Daily Theft Prevention Report
    =============================
    
    Total Alerts: {len(alerts)}
    
    By Severity:
    - HIGH:   {len(by_severity.get('HIGH', []))} alerts
    - MEDIUM: {len(by_severity.get('MEDIUM', []))} alerts
    - LOW:    {len(by_severity.get('LOW', []))} alerts
    
    Top Suspicious Customers:
    """
    
    # Sort by zones visited
    alerts.sort(key=lambda x: x['zone_count'], reverse=True)
    for i, alert in enumerate(alerts[:10], 1):
        report += f"\n{i}. {alert['customer_id']}: {alert['zone_count']} zones ({alert['severity']})"
    
    return report

# Use it
report = generate_daily_report(store_id=1)
print(report)
```

---

## Data Models

### Alert Object

```typescript
interface TheftAlert {
  id: number;                    // Database ID
  customer_id: string;           // Random 8-char session ID
  alert_type: string;            // Always 'left_without_checkout' for now
  description: string;           // Human readable details
  zone_count: number;            // Zones visited (1-100+)
  alert_time: string;            // ISO 8601 timestamp
  severity: 'low' | 'medium' | 'high';  // Based on zone_count
  cam_name: string;              // Camera name where detected
}
```

### Dashboard Object

```typescript
interface Dashboard {
  total_alerts: number;          // All alerts (current period)
  high_severity_alerts: number;  // Severity >= 5 zones
  medium_severity_alerts: number;// Severity >= 3 zones
  low_severity_alerts: number;   // Severity < 3 zones
  customers_cleared: number;     // Legitimate transactions
  avg_zones_visited: number;     // Average zones per alert
}
```

---

## Error Handling

### Status Codes

| Code | Meaning | Solution |
|------|---------|----------|
| 200 | Success | Use response data |
| 401 | Unauthorized | Get new JWT token |
| 403 | Forbidden | Admins can't access, need store staff role |
| 400 | Bad request | Check query parameters |
| 500 | Server error | Check backend logs |

### Example Error Handling

```javascript
async function safeRequest(endpoint) {
  try {
    const response = await fetch(`http://localhost:8000${endpoint}`, {
      headers: { 'Authorization': `Bearer ${token}` }
    });
    
    if (response.status === 401) {
      // Redirect to login
      window.location.href = '/login';
      return;
    }
    
    if (response.status === 403) {
      // Admin trying to access restricted data
      throw new Error('Access denied: Admin users cannot view theft prevention data');
    }
    
    if (!response.ok) {
      throw new Error(`HTTP ${response.status}: ${response.statusText}`);
    }
    
    return await response.json();
    
  } catch (error) {
    console.error('Request failed:', error);
    // Show user-friendly error message
    showError(error.message);
  }
}
```

---

## Integration Patterns

### Pattern 1: Dashboard Widget

```javascript
// React component
function TheftPrevDashboard() {
  const [stats, setStats] = useState(null);
  
  useEffect(() => {
    const interval = setInterval(async () => {
      const data = await safeRequest('/analytics/theft_prevention/dashboard');
      setStats(data);
    }, 10000); // Refresh every 10 seconds
    
    return () => clearInterval(interval);
  }, []);
  
  return stats ? <DashboardUI stats={stats} /> : <Loading />;
}
```

### Pattern 2: Alert Feed

```javascript
function AlertsFeed() {
  const [alerts, setAlerts] = useState([]);
  const [filter, setFilter] = useState('all');
  
  const fetch = async () => {
    const severity = filter === 'all' ? null : filter;
    const data = await safeRequest(
      `/analytics/theft_prevention/alerts?limit=50${
        severity ? `&severity=${severity}` : ''
      }`
    );
    setAlerts(data);
  };
  
  useEffect(() => {
    fetch();
    const interval = setInterval(fetch, 5000);
    return () => clearInterval(interval);
  }, [filter]);
  
  return <AlertsList alerts={alerts} onFilterChange={setFilter} />;
}
```

### Pattern 3: Analytics Page

```javascript
function AnalyticsPage() {
  const [period, setPeriod] = useState('24h');
  const [data, setData] = useState(null);
  
  useEffect(() => {
    Promise.all([
      safeRequest('/analytics/theft_prevention/dashboard'),
      safeRequest(`/analytics/theft_prevention/alerts?limit=100`)
    ]).then(([dashboard, alerts]) => {
      setData({ dashboard, alerts });
    });
  }, [period]);
  
  return (
    <div className="analytics-page">
      <DashboardMetrics stats={data?.dashboard} />
      <AlertsChart alerts={data?.alerts} />
      <AlertsTable alerts={data?.alerts} />
    </div>
  );
}
```

---

## Performance Tips

### 1. Batch Requests
```javascript
// ❌ Bad - 100 requests
alerts.forEach(id => fetch(`/alert/${id}`));

// ✅ Good - 1 request
fetch(`/analytics/theft_prevention/alerts?limit=100`);
```

### 2. Cache Dashboard
```javascript
// Cache for 30 seconds to reduce load
const dashboardCache = {
  data: null,
  timestamp: 0,
  
  async get() {
    if (Date.now() - this.timestamp < 30000) {
      return this.data;
    }
    this.data = await fetch('/analytics/theft_prevention/dashboard');
    this.timestamp = Date.now();
    return this.data;
  }
};
```

### 3. Pagination
```javascript
// Use limit parameter for large datasets
let page = 1;
async function* getAlertsPaginated() {
  while (true) {
    const limit = 50;
    const offset = (page - 1) * limit;
    const alerts = await fetch(
      `/alerts?limit=${limit}&offset=${offset}`
    );
    if (alerts.length === 0) break;
    yield alerts;
    page++;
  }
}
```

---

## Webhook Integration (Future)

When implemented, webhooks will allow real-time push notifications:

```javascript
// Future: Real-time alerts via webhook
registerWebhook({
  url: 'https://your-app.com/webhooks/theft-alert',
  events: ['theft_alert.created'],
  severity: ['high', 'medium']
});

// Your endpoint receives:
POST /webhooks/theft-alert
{
  "event": "theft_alert.created",
  "data": {
    "customer_id": "abc12def",
    "severity": "high",
    "zone_count": 5,
    "alert_time": "2026-03-26T14:32:15Z"
  }
}
```

---

## Rate Limiting

Currently no rate limiting, but recommended to implement once in production:

- **Suggested**: 100 requests per minute per user
- **Burst**: Allow 10 requests per second

---

## Testing the API

### cURL Examples

```bash
# Get alerts
curl -H "Authorization: Bearer YOUR_TOKEN" \
  http://localhost:8000/analytics/theft_prevention/alerts

# With filter
curl -H "Authorization: Bearer YOUR_TOKEN" \
  "http://localhost:8000/analytics/theft_prevention/alerts?limit=20&status=active"

# Get dashboard
curl -H "Authorization: Bearer YOUR_TOKEN" \
  http://localhost:8000/analytics/theft_prevention/dashboard

# Download report
curl -H "Authorization: Bearer YOUR_TOKEN" \
  http://localhost:8000/analytics/theft_prevention/report \
  -o report.csv
```

### Postman Collection

```json
{
  "info": {
    "name": "Theft Prevention API",
    "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json"
  },
  "item": [
    {
      "name": "Get Alerts",
      "request": {
        "method": "GET",
        "url": "{{baseUrl}}/analytics/theft_prevention/alerts"
      }
    },
    {
      "name": "Dashboard",
      "request": {
        "method": "GET",
        "url": "{{baseUrl}}/analytics/theft_prevention/dashboard"
      }
    }
  ]
}
```

---

**API Version**: 1.0  
**Last Updated**: 2026-03-26  
**Status**: Production Ready
