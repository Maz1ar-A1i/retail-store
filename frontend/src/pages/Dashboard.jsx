import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { BarChart, Bar, LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer } from 'recharts';
import { Users, Clock, Shield, UserX, AlertTriangle, TrendingUp } from 'lucide-react';
import { useAuth } from '../context/AuthContext';

const API_Base = "http://localhost:8000";

const StatCard = ({ title, value, subtitle, icon, color }) => (
    <div className={`p-6 rounded-xl border ${color} bg-gray-900/50 backdrop-blur relative overflow-hidden`}>
        <div className="flex justify-between items-start z-10 relative">
            <div>
                <p className="text-gray-400 text-sm font-medium mb-1">{title}</p>
                <h3 className="text-3xl font-bold text-white mb-1">{value}</h3>
                <p className="text-xs text-gray-500">{subtitle}</p>
            </div>
            <div className="p-3 bg-gray-800/50 rounded-xl">
                {icon}
            </div>
        </div>
    </div>
);

const Dashboard = () => {
    const [stats, setStats] = useState(null);
    const [counterStats, setCounterStats] = useState(null);
    const [footfallStats, setFootfallStats] = useState(null);
    const [conversionStats, setConversionStats] = useState(null);
    const [alerts, setAlerts] = useState([]);
    const [loading, setLoading] = useState(true);
    const { token } = useAuth();
    const navigate = useNavigate();

    useEffect(() => {
        const fetchData = async () => {
            if (!token) return;
            try {
                const headers = { Authorization: `Bearer ${token}` };
                const statsRes = await fetch(`${API_Base}/stats`, { headers });
                const alertsRes = await fetch(`${API_Base}/alerts`, { headers });

                if (statsRes.ok) setStats(await statsRes.json());
                if (alertsRes.ok) setAlerts(await alertsRes.json());

                const counterRes = await fetch(`${API_Base}/analytics/counter`, { headers });
                if (counterRes.ok) setCounterStats(await counterRes.json());

                const footfallRes = await fetch(`${API_Base}/analytics/footfall`, { headers });
                if (footfallRes.ok) setFootfallStats(await footfallRes.json());

                const conversionRes = await fetch(`${API_Base}/analytics/conversion_rate`, { headers });
                if (conversionRes.ok) setConversionStats(await conversionRes.json());

                setLoading(false);
            } catch (e) {
                console.error("Failed to fetch dashboard data", e);
            }
        };

        const interval = setInterval(fetchData, 2000); // 2s polling
        fetchData();
        return () => clearInterval(interval);
    }, [token]);

    if (loading) return <div className="text-gray-500">Loading Dashboard...</div>;

    // Safety checks for undefined stats
    const traffic = stats?.traffic || { in: 0, out: 0 };
    const sales = stats?.sales || { queue_length: 0, avg_wait_sec: 0 };
    const security = stats?.security || { alerts: [] };
    const employee = stats?.employee || { alerts: [] };
    const inventory = stats?.inventory || {};

    const chartData = Object.entries(inventory).map(([k, v]) => ({
        name: k,
        engagement: v.engagement_score
    }));

    // Calculate dynamic conversion rates for UI boxes
    const totalFootfallIn = footfallStats?.aggregates?.total_in || 0;
    const totalFootfallOut = footfallStats?.aggregates?.total_out || 0;
    const footfallConversionRate = totalFootfallIn > 0 ? ((totalFootfallOut / totalFootfallIn) * 100).toFixed(1) : 0;

    const counterConversionRate = conversionStats?.overall_conversion_rate || 0;

    const totalCategoryCustomers = Object.values(inventory).reduce((sum, zone) => sum + (zone.total_customers || 0), 0);
    const categoryConversionRate = totalFootfallIn > 0 ? ((totalCategoryCustomers / totalFootfallIn) * 100).toFixed(1) : 0;

    const handleDownloadReport = async (type) => {
        let endpoint = "";
        let filename = "";

        if (type === 'detcount') {
            endpoint = "/report/csv";
            filename = `detcount_report_${new Date().toISOString()}.csv`;
        } else if (type === 'counter') {
            endpoint = "/analytics/counter/report";
            filename = `counter_report_${new Date().toISOString()}.xlsx`;
        } else if (type === 'inventory') {
            endpoint = "/analytics/inventory/report";
            filename = `placed_base_presence_report_${new Date().toISOString()}.xlsx`;
        } else if (type === 'footfall') {
            endpoint = "/analytics/footfall/report";
            filename = `footfall_report_${new Date().toISOString()}.csv`;
        } else if (type === 'alerts') {
            endpoint = "/analytics/alerts/report";
            filename = `notifications_report_${new Date().toISOString()}.csv`;
        }

        try {
            const res = await fetch(`${API_Base}${endpoint}`, {
                headers: { Authorization: `Bearer ${token}` },
            });
            if (res.ok) {
                const blob = await res.blob();
                const url = window.URL.createObjectURL(blob);
                const a = document.createElement('a');
                a.href = url;
                a.download = filename;
                document.body.appendChild(a);
                a.click();
                a.remove();
            } else {
                console.error("Download failed:", res.status, res.statusText);
            }
        } catch (e) {
            console.error("Download failed", e);
        }
    };

    return (
        <div className="space-y-6">
            <header className="mb-8 flex justify-between items-end">
                <div>
                    <h2 className="text-3xl font-bold">Dashboard Overview</h2>
                    <p className="text-gray-400">Real-time store analytics and alerts.</p>
                </div>
                <div className="flex gap-3">
                    <button
                        onClick={() => handleDownloadReport('detcount')}
                        className="flex items-center gap-2 px-3 py-2 bg-blue-600 hover:bg-blue-700 rounded-lg text-sm font-bold transition"
                        title="Download Detection Summary"
                    >
                        DetCount Report
                    </button>
                    <button
                        onClick={() => handleDownloadReport('counter')}
                        className="flex items-center gap-2 px-3 py-2 bg-yellow-600 hover:bg-yellow-700 rounded-lg text-sm font-bold transition"
                        title="Download Customers at Counter Report (.xlsx)"
                    >
                        Counter Report
                    </button>
                    <button
                        onClick={() => handleDownloadReport('inventory')}
                        className="flex items-center gap-2 px-3 py-2 bg-green-600 hover:bg-green-700 rounded-lg text-sm font-bold transition"
                        title="Download Placed Base Presence Report (.xlsx)"
                    >
                        Placed Base Presence Report
                    </button>
                    <button
                        onClick={() => handleDownloadReport('footfall')}
                        className="flex items-center gap-2 px-3 py-2 bg-purple-600 hover:bg-purple-700 rounded-lg text-sm font-bold transition"
                        title="Download Visitor Foot Fall Report (.csv)"
                    >
                        Footfall Report
                    </button>
                    <button
                        onClick={() => handleDownloadReport('alerts')}
                        className="flex items-center gap-2 px-3 py-2 bg-red-600 hover:bg-red-700 rounded-lg text-sm font-bold transition"
                        title="Download Notifications Report (.csv)"
                    >
                        Notifications Report
                    </button>
                </div>
            </header>

            {/* Stats Grid */}
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-5 gap-6">
                <StatCard
                    title="Visitors Foot Fall"
                    value={traffic.in}
                    subtitle={`Active in Store: ${Math.max(0, traffic.in - traffic.out)}`}
                    icon={<Users className="text-blue-400" />}
                    color="border-blue-500/20"
                />
                <StatCard
                    title="Conversion Rate"
                    value={`${conversionStats?.overall_conversion_rate || 0}%`}
                    subtitle={`${conversionStats?.total_conversions || 0} / ${conversionStats?.total_entries || 0} visitors`}
                    icon={<TrendingUp className="text-green-400" />}
                    color="border-green-500/20"
                />
                <StatCard
                    title="Customers at Counter"
                    value={sales.queue_length}
                    subtitle={`Avg Wait: ${sales.avg_wait_sec}s`}
                    icon={<Clock className="text-yellow-400" />}
                    color="border-yellow-500/20"
                />
                <StatCard
                    title="Prohibited Zone Monitoring"
                    value={security.active_breaches > 0 ? "Alert" : "Safe"}
                    subtitle="Monitoring active zones"
                    icon={<Shield className={security.active_breaches > 0 ? "text-red-500" : "text-emerald-400"} />}
                    color={security.active_breaches > 0 ? "border-red-500/20" : "border-emerald-500/20"}
                />
                <StatCard
                    title="Staff Monitoring"
                    value={employee.alerts.length}
                    subtitle="Active violations"
                    icon={<UserX className={employee.alerts.length > 0 ? "text-orange-400" : "text-purple-400"} />}
                    color={employee.alerts.length > 0 ? "border-orange-500/20" : "border-purple-500/20"}
                />
            </div>


            {/* COUNTER PERFORMANCE SECTION */}
            <div className="grid grid-cols-1 lg:grid-cols-4 gap-6">
                {/* Metrics */}
                <div className="lg:col-span-1 space-y-4">
                    <div className="bg-gray-900 border border-gray-800 rounded-xl p-4">
                        <p className="text-gray-400 text-xs uppercase font-bold mb-1">Avg Wait Time</p>
                        <p className="text-2xl font-mono text-white">{counterStats?.aggregates?.avg_wait || 0}s</p>
                    </div>
                    <div className="bg-gray-900 border border-gray-800 rounded-xl p-4">
                        <p className="text-gray-400 text-xs uppercase font-bold mb-1">Max Wait Time</p>
                        <p className="text-2xl font-mono text-red-400">{counterStats?.aggregates?.max_wait || 0}s</p>
                    </div>
                    <div className="bg-gray-900 border border-gray-800 rounded-xl p-4">
                        <p className="text-gray-400 text-xs uppercase font-bold mb-1">Min Wait Time</p>
                        <p className="text-2xl font-mono text-green-400">{counterStats?.aggregates?.min_wait || 0}s</p>
                    </div>
                    <div className="bg-gray-900 border border-gray-800 rounded-xl p-4">
                        <p className="text-gray-400 text-xs uppercase font-bold mb-1">Counter Conv. Rate</p>
                        <p className="text-2xl font-mono text-purple-400">{counterConversionRate}%</p>
                    </div>
                </div>

                {/* Chart */}
                <div className="lg:col-span-3 bg-gray-900 border border-gray-800 rounded-xl p-6">
                    <h3 className="font-semibold mb-6 flex items-center gap-2">
                        <Clock size={18} className="text-yellow-500" />
                        Counter Analytics (Last 24h)
                    </h3>
                    <div className="h-64">
                        <ResponsiveContainer width="100%" height="100%">
                            <BarChart data={counterStats?.graph || []}>
                                <CartesianGrid strokeDasharray="3 3" stroke="#374151" />
                                <XAxis dataKey="time" stroke="#9CA3AF" />
                                <YAxis yAxisId="left" stroke="#F59E0B" label={{ value: 'Avg Wait (s)', angle: -90, position: 'insideLeft', fill: '#F59E0B' }} />
                                <YAxis yAxisId="right" orientation="right" stroke="#3B82F6" label={{ value: 'Customers', angle: 90, position: 'insideRight', fill: '#3B82F6' }} />
                                <Tooltip
                                    contentStyle={{ backgroundColor: '#111827', borderColor: '#374151' }}
                                    itemStyle={{ color: '#E5E7EB' }}
                                />
                                <Legend wrapperStyle={{ paddingTop: '10px' }} />
                                <Bar yAxisId="left" dataKey="avg_wait" name="Avg Wait (s)" fill="#F59E0B" radius={[4, 4, 0, 0]} />
                                <Bar yAxisId="right" dataKey="customers" name="Customers (Count)" fill="#3B82F6" radius={[4, 4, 0, 0]} />
                            </BarChart>
                        </ResponsiveContainer>
                    </div>
                </div>
            </div>

            {/* FOOTFALL SECTION */}
            <div className="grid grid-cols-1 lg:grid-cols-4 gap-6">
                {/* Metrics */}
                <div className="lg:col-span-1 space-y-4">
                    <div className="bg-gray-900 border border-gray-800 rounded-xl p-4">
                        <p className="text-gray-400 text-xs uppercase font-bold mb-1">Conversion Rate</p>
                        <p className="text-2xl font-mono text-green-400">{conversionStats?.overall_conversion_rate || 0}%</p>
                    </div>
                    <div className="bg-gray-900 border border-gray-800 rounded-xl p-4">
                        <p className="text-gray-400 text-xs uppercase font-bold mb-1">Footfall IN</p>
                        <p className="text-2xl font-mono text-blue-400">{conversionStats?.total_entries || 0}</p>
                    </div>
                    <div className="bg-gray-900 border border-gray-800 rounded-xl p-4">
                        <p className="text-gray-400 text-xs uppercase font-bold mb-1">Footfall OUT</p>
                        <p className="text-2xl font-mono text-red-400">{conversionStats?.total_exits || 0}</p>
                    </div>
                    <div className="bg-gray-900 border border-gray-800 rounded-xl p-4">
                        <p className="text-gray-400 text-xs uppercase font-bold mb-1">Conversions</p>
                        <p className="text-2xl font-mono text-purple-400">{conversionStats?.total_conversions || 0}</p>
                    </div>
                </div>

                {/* Chart */}
                <div className="lg:col-span-3 bg-gray-900 border border-gray-800 rounded-xl p-6">
                    <h3 className="font-semibold mb-6 flex items-center gap-2">
                        <TrendingUp size={18} className="text-green-500" />
                        Footfall (Last 7 Days)
                    </h3>
                    <div className="h-64">
                        <ResponsiveContainer width="100%" height="100%">
                            <LineChart data={conversionStats?.daily_data || []}>
                                <CartesianGrid strokeDasharray="3 3" stroke="#374151" />
                                <XAxis dataKey="date" stroke="#9CA3AF" />
                                <YAxis yAxisId="left" stroke="#10B981" label={{ value: 'Rate (%)', angle: -90, position: 'insideLeft', fill: '#10B981' }} />
                                <YAxis yAxisId="right" orientation="right" stroke="#3B82F6" label={{ value: 'Count', angle: 90, position: 'insideRight', fill: '#3B82F6' }} />
                                <Tooltip
                                    contentStyle={{ backgroundColor: '#111827', borderColor: '#374151' }}
                                    itemStyle={{ color: '#E5E7EB' }}
                                />
                                <Legend wrapperStyle={{ paddingTop: '10px' }} />
                                <Line yAxisId="left" type="monotone" dataKey="conversion_rate" name="Conversion Rate (%)" stroke="#10B981" strokeWidth={2} dot={{ r: 4 }} />
                                <Line yAxisId="right" type="monotone" dataKey="entries" name="Footfall IN" stroke="#3B82F6" strokeWidth={2} dot={{ r: 4 }} />
                                <Line yAxisId="right" type="monotone" dataKey="exits" name="Footfall OUT" stroke="#EF4444" strokeWidth={2} dot={{ r: 4 }} />
                                <Line yAxisId="right" type="monotone" dataKey="conversions" name="Conversions" stroke="#A78BFA" strokeWidth={2} dot={{ r: 4 }} />
                            </LineChart>
                        </ResponsiveContainer>
                    </div>
                </div>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-4 gap-6">
                {/* Metrics */}
                <div className="lg:col-span-1 space-y-4">
                    <div className="bg-gray-900 border border-gray-800 rounded-xl p-4">
                        <p className="text-gray-400 text-xs uppercase font-bold mb-1">Total Category Customers</p>
                        <p className="text-2xl font-mono text-white">{totalCategoryCustomers}</p>
                    </div>
                    <div className="bg-gray-900 border border-gray-800 rounded-xl p-4">
                        <p className="text-gray-400 text-xs uppercase font-bold mb-1">Category Conv. Rate</p>
                        <p className="text-2xl font-mono text-purple-400">{categoryConversionRate}%</p>
                    </div>
                </div>

                {/* Engagement Chart */}
                <div className="lg:col-span-2 bg-gray-900 border border-gray-800 rounded-xl p-6">
                    <h3 className="font-semibold mb-6">Placed Base Presence Analytics</h3>
                    <div className="h-64">
                        <ResponsiveContainer width="100%" height="100%">
                            <BarChart data={chartData}>
                                <CartesianGrid strokeDasharray="3 3" stroke="#374151" />
                                <XAxis dataKey="name" stroke="#9CA3AF" />
                                <YAxis stroke="#9CA3AF" />
                                <Tooltip
                                    contentStyle={{ backgroundColor: '#111827', borderColor: '#374151' }}
                                    itemStyle={{ color: '#E5E7EB' }}
                                />
                                <Bar dataKey="engagement" fill="#6366F1" radius={[4, 4, 0, 0]} />
                            </BarChart>
                        </ResponsiveContainer>
                    </div>
                </div>

                {/* Alerts Feed */}
                <div className="bg-gray-900 border border-gray-800 rounded-xl p-6 flex flex-col h-[400px]">
                    <h3 className="font-semibold mb-4 flex items-center gap-2">
                        <AlertTriangle size={18} className="text-orange-500" />
                        Recent Alerts
                    </h3>
                    <div className="flex-1 overflow-y-auto space-y-3 pr-2">
                        {alerts.length === 0 ? (
                            <p className="text-gray-500 text-center py-8 text-sm">No recent alerts</p>
                        ) : (
                            alerts.map((alert, idx) => (
                                <div
                                    key={idx}
                                    className="p-3 bg-gray-800/50 rounded-lg border border-gray-700/50 cursor-pointer hover:bg-gray-800 transition"
                                    onClick={() => {
                                        if (alert.cam_id) {
                                            navigate('/cameras', { state: { expandCameraId: alert.cam_id } });
                                        }
                                    }}
                                >
                                    <div className="flex justify-between items-start mb-1">
                                        <span className="text-xs font-mono text-gray-500">{alert.time}</span>
                                        <span className="text-xs bg-gray-700 px-1.5 py-0.5 rounded text-gray-300">
                                            {alert.cam_name || "Cam"}
                                        </span>
                                    </div>
                                    <p className="text-sm text-gray-300">{alert.msg}</p>
                                </div>
                            ))
                        )}
                    </div>
                </div>
            </div>
        </div>
    );
};

export default Dashboard;
