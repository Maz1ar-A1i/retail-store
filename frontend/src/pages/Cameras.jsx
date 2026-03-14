import { useState, useEffect } from 'react';
import { useLocation } from 'react-router-dom';
import { Plus, Trash2, Video, VideoOff, RefreshCw, Maximize2, X, Download } from 'lucide-react';
import { useAuth } from '../context/AuthContext';

const API_Base = "http://localhost:8000";

const LiveStatsPanel = ({ camId, features }) => {
    const [stats, setStats] = useState(null);
    const [loading, setLoading] = useState(true);
    const { token } = useAuth();

    useEffect(() => {
        let isMounted = true;
        const fetchStats = async () => {
            if (!token) return;
            try {
                const res = await fetch(`${API_Base}/cameras/${camId}/stats`, {
                    headers: { Authorization: `Bearer ${token}` }
                });
                if (res.ok) {
                    const data = await res.json();
                    if (isMounted) setStats(data);
                }
                setLoading(false);
            } catch (e) {
                console.error(e);
            }
        };
        const interval = setInterval(fetchStats, 1000); // 1s polling
        fetchStats();
        return () => { isMounted = false; clearInterval(interval); };
    }, [camId, token]);

    const handleDownloadReport = () => {
        const url = `${API_Base}/cameras/${camId}/reports/placed_base_presence?token=${token}`;
        window.open(url, '_blank');
    };

    if (loading || !stats) return <div className="text-gray-500 text-sm animate-pulse">Loading Live Data...</div>;

    return (
        <div className="space-y-4">
            {features.includes('traffic') && stats.traffic && (
                <div className="bg-gray-800 p-3 rounded border border-blue-900/30">
                    <h4 className="text-blue-400 text-xs font-bold uppercase mb-2">Visitors Foot Fall</h4>
                    <div className="flex justify-between">
                        <div className="text-center"><div className="text-xl font-mono">{stats.traffic.in}</div><div className="text-[10px] text-gray-500">IN</div></div>
                        <div className="text-center"><div className="text-xl font-mono">{stats.traffic.out}</div><div className="text-[10px] text-gray-500">OUT</div></div>
                    </div>
                </div>
            )}

            {features.includes('sales') && stats.sales && (
                <div className="bg-gray-800 p-3 rounded border border-yellow-900/30">
                    <h4 className="text-yellow-400 text-xs font-bold uppercase mb-2">Customers at Counter</h4>
                    <div className="flex justify-between">
                        <div className="text-center"><div className="text-xl font-mono">{stats.sales.queue_length || 0}</div><div className="text-[10px] text-gray-500">QUEUE</div></div>
                        <div className="text-center"><div className="text-xl font-mono">{stats.sales.avg_wait_sec || 0}s</div><div className="text-[10px] text-gray-500">WAIT</div></div>
                    </div>
                </div>
            )}

            {features.includes('employee') && stats.employee && (
                <div className="bg-gray-800 p-3 rounded border border-purple-900/30">
                    <h4 className="text-purple-400 text-xs font-bold uppercase mb-2">Staff Monitoring</h4>
                    <div className="space-y-2">
                        {Object.entries(stats.employee.states || {}).length === 0 && (
                            <div className="text-xs text-gray-500 italic">No employees detected.</div>
                        )}
                        {Object.entries(stats.employee.states || {}).map(([pid, st]) => (
                            <div key={pid} className="text-xs flex justify-between items-center bg-gray-700/50 p-1.5 rounded">
                                <span className="text-gray-300">ID {pid}</span>
                                <div className="flex gap-1">
                                    {st.is_using_mobile && <span className="px-1 bg-red-500/80 text-white rounded text-[9px]">PHONE</span>}
                                    {st.is_sleeping && <span className="px-1 bg-orange-500/80 text-white rounded text-[9px]">SLEEP</span>}
                                    {st.is_talking && <span className="px-1 bg-blue-500/80 text-white rounded text-[9px]">TALKING</span>}
                                    {st.is_idle && !st.is_sleeping && <span className="px-1 bg-gray-600 text-gray-300 rounded text-[9px]">IDLE</span>}
                                    {st.is_active && !st.is_using_mobile && <span className="px-1 bg-green-500/80 text-white rounded text-[9px]">ACTIVE</span>}
                                </div>
                            </div>
                        ))}
                    </div>
                </div>
            )}

            {features.includes('inventory') && stats.inventory && (
                <div className="bg-gray-800 p-3 rounded border border-green-900/30">
                    <div className="flex justify-between items-center mb-2">
                        <h4 className="text-green-400 text-xs font-bold uppercase">Placed Base Presence</h4>
                        <button
                            onClick={handleDownloadReport}
                            className="p-1 hover:bg-gray-700 rounded text-green-400 hover:text-white transition"
                            title="Download CSV Report"
                        >
                            <Download size={14} />
                        </button>
                    </div>
                    <div className="space-y-3">
                        {Object.keys(stats.inventory).length === 0 && (
                            <div className="text-xs text-gray-500 italic">No zones active.</div>
                        )}
                        {Object.entries(stats.inventory).map(([zoneName, data]) => (
                            <div key={zoneName} className="border-b border-gray-700/50 pb-2 last:border-0 last:pb-0">
                                <div className="text-xs font-semibold text-gray-300 mb-1 truncate">{zoneName}</div>
                                <div className="flex gap-2">
                                    <div className="flex-1 bg-gray-700/30 p-1.5 rounded text-center">
                                        <div className="text-sm font-mono font-bold text-white">{data.current}</div>
                                        <div className="text-[8px] text-gray-500 uppercase">Live</div>
                                    </div>
                                    <div className="flex-1 bg-gray-700/30 p-1.5 rounded text-center">
                                        <div className="text-sm font-mono font-bold text-white">{data.total_customers || 0}</div>
                                        <div className="text-[8px] text-gray-500 uppercase">Total</div>
                                    </div>
                                    <div className="flex-1 bg-gray-700/30 p-1.5 rounded text-center">
                                        <div className="text-sm font-mono font-bold text-white">{data.avg_time || 0}s</div>
                                        <div className="text-[8px] text-gray-500 uppercase">Avg Time</div>
                                    </div>
                                </div>
                            </div>
                        ))}
                    </div>
                </div>
            )}
        </div>
    );
};

const Cameras = () => {
    const [cameras, setCameras] = useState([]);
    const [expandedCam, setExpandedCam] = useState(null);
    const [loading, setLoading] = useState(true);
    const { token } = useAuth();
    const location = useLocation();

    // Effect to handle opening a specific camera from another page (e.g. Dashboard alerts)
    useEffect(() => {
        if (cameras.length > 0 && location.state?.expandCameraId) {
            const camToExpand = cameras.find(c => c.id === location.state.expandCameraId);
            if (camToExpand) {
                setExpandedCam(camToExpand);
                // Clear the state so refreshing doesn't keep opening it
                window.history.replaceState({}, document.title);
            }
        }
    }, [cameras, location.state]);

    useEffect(() => {
        fetchCameras();
        const interval = setInterval(() => fetchCameras(true), 5000); // Auto-refresh every 5s silently
        return () => clearInterval(interval);
    }, [token]);

    const fetchCameras = async (silent = false) => {
        if (!token) return;
        if (!silent) setLoading(true);
        try {
            const res = await fetch(`${API_Base}/cameras`, {
                headers: { Authorization: `Bearer ${token}` }
            });
            if (res.ok) {
                const data = await res.json();
                setCameras(data);
            }
        } catch (e) {
            console.error("Failed to load cameras", e);
        } finally {
            setLoading(false);
        }
    };

    const toggleCamera = async (cam) => {
        try {
            const endpoint = cam.is_active ? 'stop' : 'start';
            const res = await fetch(`${API_Base}/cameras/${cam.id}/${endpoint}`, {
                method: 'POST',
                headers: { Authorization: `Bearer ${token}` }
            });
            if (res.ok) {
                fetchCameras();
            }
        } catch (e) { console.error(e); }
    };

    return (
        <div className="space-y-6">
            <header className="flex justify-between items-center mb-8">
                <div>
                    <h2 className="text-3xl font-bold">Live Monitoring</h2>
                    <p className="text-gray-400">View live feeds and real-time analytics.</p>
                </div>
            </header>

            {loading ? (
                <div className="flex items-center gap-2 text-gray-500">
                    <RefreshCw className="animate-spin" /> Loading feeds...
                </div>
            ) : (
                <div className="grid grid-cols-1 lg:grid-cols-2 xl:grid-cols-3 gap-6">
                    {/* Expand Modal */}
                    {expandedCam && (
                        <div className="fixed inset-0 z-50 bg-black/90 flex items-center justify-center p-4">
                            <div className="bg-gray-900 w-full max-w-6xl h-[90vh] rounded-2xl flex flex-col overflow-hidden border border-gray-700">
                                {/* Modal Header */}
                                <div className="p-4 border-b border-gray-700 flex justify-between items-center bg-gray-800">
                                    <h2 className="text-xl font-bold flex items-center gap-2">
                                        <Video className="text-green-400" />
                                        {expandedCam.name} (Live View)
                                    </h2>
                                    <button onClick={() => setExpandedCam(null)} className="p-2 bg-gray-700 hover:bg-gray-600 rounded-full">
                                        <X size={20} />
                                    </button>
                                </div>

                                {/* Modal Body */}
                                <div className="flex-1 flex flex-col lg:flex-row overflow-hidden">
                                    {/* Large Video Feed */}
                                    <div className="flex-1 bg-black relative flex items-center justify-center">
                                        <img
                                            src={`${API_Base}/video_feed?id=${expandedCam.id}&t=${Date.now()}&token=${token}`}
                                            alt={expandedCam.name}
                                            className="w-full h-full object-contain"
                                        />
                                    </div>

                                    {/* Stats Panel */}
                                    <div className="w-full lg:w-80 bg-gray-900 border-l border-gray-800 p-6 overflow-y-auto">
                                        <h3 className="text-lg font-bold mb-4 text-gray-300 border-b border-gray-700 pb-2">Real-Time Stats</h3>

                                        <div className="bg-gray-800 p-3 rounded mb-4">
                                            <div className="text-xs text-gray-500 uppercase">Features Enabled</div>
                                            <div className="flex flex-wrap gap-1 mt-1">
                                                {expandedCam.features && expandedCam.features.split(',').map(f => {
                                                    const labels = {
                                                        traffic: 'Visitors Foot Fall',
                                                        sales: 'Customers at Counter',
                                                        inventory: 'Placed Base Pres.',
                                                        security: 'Prohibited Zone',
                                                        employee: 'Staff Monitoring'
                                                    };
                                                    return (
                                                        <span key={f} className="px-2 py-1 bg-blue-900 text-blue-200 rounded text-xs border border-blue-800">
                                                            {labels[f] || f}
                                                        </span>
                                                    );
                                                })}
                                            </div>
                                        </div>

                                        <LiveStatsPanel camId={expandedCam.id} features={expandedCam.features?.split(',') || []} />
                                    </div>
                                </div>
                            </div>
                        </div>
                    )}

                    {
                        cameras.length === 0 ? (
                            <div className="col-span-full py-12 text-center bg-gray-900 border border-gray-800 rounded-xl border-dashed">
                                <VideoOff className="mx-auto h-12 w-12 text-gray-600 mb-3" />
                                <h3 className="text-lg font-medium text-gray-400">No Cameras Configured</h3>
                                <p className="text-gray-500 text-sm mt-1">Go to Configuration to add cameras.</p>
                            </div>
                        ) : (
                            cameras.map((cam) => (
                                <div key={cam.id} className="bg-gray-900 border border-gray-800 rounded-xl overflow-hidden shadow-lg group relative">
                                    {/* Header */}
                                    <div className="p-3 bg-gray-800/50 flex justify-between items-center border-b border-gray-800">
                                        <h3 className="font-semibold flex items-center gap-2">
                                            <Video size={16} className={cam.is_active ? "text-green-400" : "text-gray-500"} />
                                            {cam.name}
                                        </h3>
                                        <button
                                            onClick={() => setExpandedCam(cam)}
                                            className="p-1.5 hover:bg-gray-700 rounded text-gray-400 hover:text-white transition"
                                            title="Expand View"
                                        >
                                            <Maximize2 size={16} />
                                        </button>
                                    </div>

                                    {/* Video Feed Thumbnail */}
                                    <div className="aspect-video bg-black relative flex items-center justify-center cursor-pointer" onClick={() => setExpandedCam(cam)}>
                                        {cam.is_active ? (
                                            <img
                                                src={`${API_Base}/video_feed?id=${cam.id}&t=${Date.now()}&token=${token}`} // Anti-cache & Auth
                                                alt={cam.name}
                                                className="w-full h-full object-cover opacity-90 group-hover:opacity-100 transition"
                                                onError={(e) => {
                                                    e.target.onerror = null;
                                                    e.target.style.display = 'none';
                                                    e.target.parentNode.classList.add('feed-error');
                                                }}
                                            />
                                        ) : (
                                            <div className="text-gray-600 flex flex-col items-center">
                                                <VideoOff size={32} className="mb-2 opacity-50" />
                                                <span>Feed Stopped</span>
                                            </div>
                                        )}

                                        {/* Hover Overlay for Quick Actions */}
                                        <div className="absolute inset-0 bg-black/40 opacity-0 group-hover:opacity-100 transition flex items-center justify-center gap-4">
                                            <button
                                                onClick={(e) => { e.stopPropagation(); toggleCamera(cam); }}
                                                className={`px-4 py-2 rounded font-bold shadow-lg transform hover:scale-105 transition ${cam.is_active ? 'bg-red-600 text-white' : 'bg-green-600 text-white'}`}
                                            >
                                                {cam.is_active ? 'STOP' : 'START'}
                                            </button>
                                        </div>

                                        {/* Fallback for error */}
                                        <div className="absolute inset-0 hidden feed-error flex-col items-center justify-center text-gray-500 bg-gray-900 z-0">
                                            <VideoOff size={32} className="mb-2 opacity-50" />
                                            <span>Connection Error</span>
                                        </div>
                                    </div>

                                    {/* Quick Stats Footer */}
                                    <div className="p-2 bg-gray-900 border-t border-gray-800 flex justify-between items-center text-xs text-gray-400">
                                        <span className="font-mono">{cam.source}</span>
                                        <div className="flex gap-1">
                                            {cam.features && cam.features.split(',').length > 0 && (
                                                <span className="text-blue-400">{cam.features.split(',').length} Features</span>
                                            )}
                                        </div>
                                    </div>
                                </div>
                            ))
                        )
                    }
                </div >
            )}
        </div >
    );
};

export default Cameras;
