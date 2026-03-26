import { useState, useEffect, useRef } from 'react';
import { Save, Plus, Trash2, Camera, Square, Type, Sparkles } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import RtspChatbot from '../components/RtspChatbot';

const API_Base = "http://localhost:8000";

const CameraConfig = () => {
    const [cameras, setCameras] = useState([]);
    const [selectedCamId, setSelectedCamId] = useState(null);
    const [loading, setLoading] = useState(false);
    const { token, user } = useAuth(); // Auth Token & User Info

    // Form State
    const [camForm, setCamForm] = useState({ name: '', source: '', type: 'rtsp', features: [], start_time: '', end_time: '', is_continuous: true });
    const [zones, setZones] = useState([]);

    const ZONE_TYPES = [
        { id: 'restricted', label: 'Prohibited Zone', color: 'red' },
        { id: 'traffic_line', label: 'Visitors Foot Fall Line (Legacy)', color: 'yellow' },
        { id: 'traffic_zone_in', label: 'Visitors Foot Fall - IN Zone', color: 'green' },
        { id: 'traffic_zone_out', label: 'Visitors Foot Fall - OUT Zone', color: 'red' },
        { id: 'cash_zone', label: 'Customers at Counter Zone', color: 'green' },
        { id: 'product_zone', label: 'Placed Base Presence Zone', color: 'blue' },
        { id: 'staff_count', label: 'Staff Count Limit Zone', color: 'orange' },
        { id: 'staff_monitoring', label: 'Staff Monitoring Zone', color: 'purple' }
    ];
    const [zoneType, setZoneType] = useState('restricted');

    // Zone Drawing
    const canvasRef = useRef(null);
    const [isDrawing, setIsDrawing] = useState(false);
    const [currentPoints, setCurrentPoints] = useState([]);

    // Auth Headers Helper
    const authHeaders = {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${token}`
    };

    useEffect(() => {
        if (token) fetchCameras();
    }, [token]);

    useEffect(() => {
        if (selectedCamId) {
            loadCameraDetails(selectedCamId);
        } else {
            // Reset form
            setCamForm({ name: '', source: '', type: 'rtsp', features: [], start_time: '', end_time: '', is_continuous: true });
            setZones([]);
        }
    }, [selectedCamId]);

    const fetchCameras = async () => {
        if (!token) return;
        try {
            const res = await fetch(`${API_Base}/cameras`, { headers: { Authorization: `Bearer ${token}` } });
            if (res.ok) setCameras(await res.json());
        } catch (e) {
            console.error(e);
        }
    };

    const loadCameraDetails = async (id) => {
        if (!token) return;
        setLoading(true);
        try {
            const cam = cameras.find(c => c.id === parseInt(id));
            if (cam) {
                setCamForm({
                    name: cam.name,
                    source: cam.source,
                    type: cam.type,

                    features: cam.features ? cam.features.split(',') : [],
                    start_time: cam.start_time || '',
                    end_time: cam.end_time || '',
                    is_continuous: cam.is_continuous === undefined ? true : cam.is_continuous
                });

                const zRes = await fetch(`${API_Base}/cameras/${id}/zones`, { headers: { Authorization: `Bearer ${token}` } });
                if (zRes.ok) setZones(await zRes.json());
            }
        } catch (e) {
            console.error(e);
            alert("Error loading details. Is server running?");
        }
        setLoading(false);
    };

    const handleSaveCamera = async () => {
        // Validation
        if (!camForm.name || camForm.name.trim() === '') {
            return alert("Camera Name is required.");
        }
        if (!camForm.source || camForm.source.trim() === '') {
            return alert("Camera Source (URL) is required.");
        }

        // Uniqueness check
        const isDuplicate = cameras.some(cam => {
            if (selectedCamId && cam.id === selectedCamId) return false;
            return cam.name.toLowerCase() === camForm.name.trim().toLowerCase() ||
                cam.source.toLowerCase() === camForm.source.trim().toLowerCase();
        });

        if (isDuplicate) {
            return alert("A camera with this name or source already exists.");
        }

        const method = selectedCamId ? 'PUT' : 'POST';
        const url = selectedCamId ? `${API_Base}/cameras/${selectedCamId}` : `${API_Base}/cameras`;

        try {
            const res = await fetch(url, {
                method: method,
                headers: authHeaders,
                body: JSON.stringify(camForm)
            });
            if (res.ok) {
                const data = await res.json();
                alert(selectedCamId ? "Camera Settings Updated!" : "Camera Saved!");
                fetchCameras();
                if (!selectedCamId) {
                    setSelectedCamId(data.id);
                }
            } else {
                const err = await res.json();
                alert(`Failed to save: ${err.detail || 'Server Error'}`);
            }
        } catch (e) {
            console.error(e);
            alert("Failed to connect to server.");
        }
    };

    const handleAddZone = async () => {
        if (!selectedCamId) return alert("Save camera first.");

        // Validation: Line zones need exactly 2 points, polygon zones need 3+
        if (zoneType === 'traffic_line' && currentPoints.length !== 2) {
            return alert("Footfall Line must have exactly 2 points (Start -> End).");
        }

        if (zoneType !== 'traffic_line' && currentPoints.length < 3) {
            return alert("Polygon zones require at least 3 points.");
        }

        const zoneName = prompt("Enter Zone Name (e.g., Entry Zone, Exit Zone):");
        if (!zoneName) return;

        let expectedCount = null;
        if (zoneType === 'staff_count') {
            const countStr = prompt("Enter expected/limit staff count (e.g., 6) for this zone:");
            if (!countStr || isNaN(parseInt(countStr))) {
                return alert("Invalid count. Zone creation cancelled.");
            }
            expectedCount = parseInt(countStr);
        }

        const newZone = {
            name: zoneName,
            type: zoneType,
            points: JSON.stringify(currentPoints),
            expected_count: expectedCount
        };

        const res = await fetch(`${API_Base}/cameras/${selectedCamId}/zones`, {
            method: 'POST',
            headers: authHeaders,
            body: JSON.stringify(newZone)
        });

        if (res.ok) {
            loadCameraDetails(selectedCamId);
            setCurrentPoints([]);
        }
    };

    const handleDeleteZone = async (zid) => {
        await fetch(`${API_Base}/zones/${zid}`, {
            method: 'DELETE',
            headers: { Authorization: `Bearer ${token}` }
        });
        loadCameraDetails(selectedCamId);
    };

    const handleDeleteCamera = async () => {
        if (!selectedCamId || !confirm("Are you sure you want to delete this camera? This cannot be undone.")) return;
        try {
            const res = await fetch(`${API_Base}/cameras/${selectedCamId}`, {
                method: 'DELETE',
                headers: { Authorization: `Bearer ${token}` }
            });
            if (res.ok) {
                alert("Camera Deleted");
                setSelectedCamId(null);
                fetchCameras();
            } else {
                const err = await res.json();
                alert(`Failed to delete: ${err.detail}`);
            }
        } catch (e) {
            console.error(e);
            alert("Error deleting camera.");
        }
    };

    // --- Canvas Handling ---
    const handleCanvasClick = (e) => {
        if (!isDrawing) return;
        const canvas = canvasRef.current;
        const rect = canvas.getBoundingClientRect();

        // Get click position relative to the displayed canvas
        const displayX = e.clientX - rect.left;
        const displayY = e.clientY - rect.top;

        // Scale from display size to canvas internal size (1280x720)
        // Canvas internal size is set via width/height attributes (1280x720)
        // Display size is determined by CSS (aspect-video class)
        const scaleX = canvas.width / rect.width;
        const scaleY = canvas.height / rect.height;

        // Convert display coordinates to canvas coordinates
        const canvasX = Math.round(displayX * scaleX);
        const canvasY = Math.round(displayY * scaleY);

        setCurrentPoints([...currentPoints, [canvasX, canvasY]]);
    };

    // Helper to extract color from Zone Type object or fallback
    const getZoneColor = (typeId) => {
        const t = ZONE_TYPES.find(x => x.id === typeId);
        return t ? t.color : 'red';
    };

    // Helper to convert color name to rgba for fill
    const getZoneFill = (color) => {
        const map = {
            'red': 'rgba(255, 0, 0, 0.2)',
            'yellow': 'rgba(255, 255, 0, 0.2)',
            'green': 'rgba(0, 255, 0, 0.2)',
            'orange': 'rgba(255, 165, 0, 0.2)',
            'blue': 'rgba(0, 0, 255, 0.2)',
            'purple': 'rgba(128, 0, 128, 0.2)'
        };
        return map[color] || 'rgba(255, 255, 255, 0.2)';
    };

    return (
        <>
            <div className="flex h-[calc(100vh-100px)] gap-6">
                {/* Sidebar List */}
                <div className="w-1/4 bg-gray-900 border border-gray-800 rounded-xl p-4 overflow-y-auto">
                    <div className="flex justify-between items-center mb-4">
                        <h3 className="font-bold text-lg">Cameras</h3>
                        <button onClick={() => setSelectedCamId(null)} className="p-2 bg-blue-600 rounded-lg hover:bg-blue-700">
                            <Plus size={16} />
                        </button>
                    </div>
                    <div className="space-y-2">
                        {cameras.map(c => (
                            <div
                                key={c.id}
                                onClick={() => setSelectedCamId(c.id)}
                                className={`p-3 rounded-lg cursor-pointer flex justify-between items-center ${selectedCamId === c.id ? 'bg-blue-900/30 border border-blue-500' : 'bg-gray-800 hover:bg-gray-750'}`}
                            >
                                <span className="font-medium">{c.name}</span>
                                <span className="text-xs text-gray-500">{c.type}</span>
                            </div>
                        ))}
                    </div>
                </div>

                {/* Main Config Area */}
                <div className="flex-1 bg-gray-900 border border-gray-800 rounded-xl p-6 overflow-y-auto">
                    <div className="flex justify-between items-center mb-6">
                        <h2 className="text-2xl font-bold">{selectedCamId ? 'Edit Configuration' : 'New Camera Setup'}</h2>
                        {selectedCamId && (
                            <button
                                onClick={handleDeleteCamera}
                                className="flex items-center gap-2 px-4 py-2 bg-red-600/20 text-red-400 hover:bg-red-600/30 rounded-lg transition"
                            >
                                <Trash2 size={20} />
                                Delete Camera
                            </button>
                        )}
                    </div>

                    {/* Quick Guide for New Cameras */}
                    {!selectedCamId && (
                        <div className="mb-8 p-4 bg-blue-900/20 border border-blue-800 rounded-xl">
                            <h3 className="flex items-center gap-2 text-blue-400 font-bold mb-3">
                                <Sparkles size={18} /> Quick Setup Guide
                            </h3>
                            <ol className="list-decimal list-inside space-y-2 text-sm text-gray-300">
                                <li>
                                    <span className="text-gray-100 font-semibold">Need an RTSP URL?</span> Click the floating <b className="text-purple-400">✨ RTSP Assistant</b> button at the bottom right.
                                </li>
                                <li>
                                    <span className="text-gray-100 font-semibold">Select Features:</span> Check the boxes below for the analytics you want to run on this camera feed.
                                </li>
                                <li>
                                    <span className="text-gray-100 font-semibold">Save & Draw Zones:</span> Click "Save Camera", then draw the required zones (like detection boundaries or tripwires) on the feed snapshot.
                                </li>
                            </ol>
                        </div>
                    )}

                    <div className="grid grid-cols-2 gap-6 mb-8">
                        <div>
                            <label className="block text-sm text-gray-400 mb-1">Camera Name</label>
                            <input
                                className="w-full bg-gray-800 border border-gray-700 rounded p-2"
                                value={camForm.name}
                                onChange={e => setCamForm({ ...camForm, name: e.target.value })}
                            />
                        </div>
                        <div>
                            <label className="block text-sm text-gray-400 mb-1">Source (URL/ID)</label>
                            <input
                                className="w-full bg-gray-800 border border-gray-700 rounded p-2"
                                value={camForm.source}
                                onChange={e => setCamForm({ ...camForm, source: e.target.value })}
                            />
                        </div>
                        <div>
                            <label className="block text-sm text-gray-400 mb-1">Features</label>
                            <div className="flex flex-wrap gap-2">
                                {['traffic', 'sales', 'inventory', 'security', 'employee', 'staff_count', 'theft_prevention'].map(f => {
                                    const labels = {
                                        traffic: 'Visitors Foot Fall',
                                        sales: 'Customers at Counter',
                                        inventory: 'Placed Base Presence',
                                        security: 'Prohibited Zone',
                                        employee: 'Staff Monitoring',
                                        staff_count: 'Staff Count',
                                        theft_prevention: '🚨 Theft Prevention'
                                    };
                                    return (
                                        <label key={f} className="flex items-center gap-2 bg-gray-800 px-2 py-1 rounded cursor-pointer">
                                            <input type="checkbox"
                                                checked={camForm.features.includes(f)}
                                                onChange={() => {
                                                    const newF = camForm.features.includes(f)
                                                        ? camForm.features.filter(x => x !== f)
                                                        : [...camForm.features, f];
                                                    setCamForm({ ...camForm, features: newF });
                                                }}
                                            />
                                            <span className="capitalize text-sm">{labels[f] || f}</span>
                                        </label>
                                    );
                                })}
                            </div>
                        </div>
                    </div>

                    <div className="mb-8 border-t border-gray-800 pt-6">
                        <h3 className="text-lg font-bold mb-4">Scheduling</h3>
                        <div className="flex items-center gap-6">
                            <label className="flex items-center gap-2 bg-gray-800 px-3 py-2 rounded cursor-pointer">
                                <input
                                    type="checkbox"
                                    checked={camForm.is_continuous}
                                    onChange={e => setCamForm({ ...camForm, is_continuous: e.target.checked })}
                                />
                                <span>Continuous Recording (24/7)</span>
                            </label>

                            {!camForm.is_continuous && (
                                <div className="flex items-center gap-4">
                                    <div>
                                        <label className="text-sm text-gray-400 block mb-1">Start Time</label>
                                        <input
                                            type="time"
                                            className="bg-gray-800 border border-gray-700 rounded p-2"
                                            value={camForm.start_time}
                                            onChange={e => setCamForm({ ...camForm, start_time: e.target.value })}
                                        />
                                    </div>
                                    <span className="text-gray-500 font-bold">TO</span>
                                    <div>
                                        <label className="text-sm text-gray-400 block mb-1">End Time</label>
                                        <input
                                            type="time"
                                            className="bg-gray-800 border border-gray-700 rounded p-2"
                                            value={camForm.end_time}
                                            onChange={e => setCamForm({ ...camForm, end_time: e.target.value })}
                                        />
                                    </div>
                                </div>
                            )}
                        </div>
                    </div>

                    {/* Save Button */}
                    <button onClick={handleSaveCamera} className="w-full bg-blue-600 hover:bg-blue-700 py-3 rounded-lg font-bold mb-8">
                        {selectedCamId ? 'Updates Changes' : 'Save Camera'}
                    </button>


                    {/* Zone Editor */}
                    {selectedCamId && (
                        <div className="border-t border-gray-800 pt-6">
                            <div className="flex justify-between items-center mb-4">
                                <h3 className="text-xl font-bold">Zone Configuration</h3>
                                <button
                                    onClick={() => setIsDrawing(!isDrawing)}
                                    className={`flex items-center gap-2 px-4 py-2 rounded-lg ${isDrawing ? 'bg-red-600' : 'bg-gray-700'}`}
                                >
                                    <Square size={16} />
                                    {isDrawing ? 'Cancel Drawing' : 'Draw New Zone'}
                                </button>
                            </div>

                            {isDrawing && (
                                <div className="mb-4 flex gap-4 items-center bg-gray-800 p-3 rounded">
                                    <span className="text-sm font-bold">Zone Type:</span>
                                    <select
                                        value={zoneType}
                                        onChange={e => setZoneType(e.target.value)}
                                        className="bg-gray-700 p-2 rounded border border-gray-600"
                                    >
                                        {ZONE_TYPES.map(t => (
                                            <option key={t.id} value={t.id}>{t.label}</option>
                                        ))}
                                    </select>
                                    <span className="text-xs text-gray-400">
                                        {zoneType === 'traffic_line'
                                            ? 'Click 2 points (Start -> End)'
                                            : zoneType === 'traffic_zone_in' || zoneType === 'traffic_zone_out'
                                                ? 'Click 3+ points to draw entry/exit polygon'
                                                : 'Click 3+ points for polygon'}
                                    </span>
                                </div>
                            )}

                            <div className="relative aspect-video bg-black rounded-lg overflow-hidden border border-gray-700 mb-4">
                                {/* Feed Snapshot */}
                                <img src={`${API_Base}/video_feed?id=${selectedCamId}&token=${token}`} className="w-full h-full object-contain opacity-50" />

                                {/* Canvas Layer */}
                                <canvas
                                    ref={canvasRef}
                                    className="absolute inset-0 w-full h-full cursor-crosshair"
                                    onClick={handleCanvasClick}
                                    width={1280}
                                    height={720}
                                />

                                {/* Use Effect to draw zones on canvas */}
                                {(() => {
                                    if (canvasRef.current) {
                                        const ctx = canvasRef.current.getContext('2d');
                                        ctx.clearRect(0, 0, 1280, 720);

                                        // Draw Existing
                                        zones.forEach(z => {
                                            try {
                                                const pts = JSON.parse(z.points);
                                                ctx.beginPath();
                                                ctx.moveTo(pts[0][0], pts[0][1]);
                                                pts.forEach(p => ctx.lineTo(p[0], p[1]));
                                                ctx.closePath();
                                                const color = getZoneColor(z.type);
                                                ctx.strokeStyle = color;
                                                ctx.lineWidth = 4;
                                                ctx.stroke();
                                                if (z.type !== 'traffic_line') {
                                                    ctx.fillStyle = getZoneFill(color);
                                                    ctx.fill();
                                                }
                                                ctx.fillStyle = 'white';
                                                ctx.fillText(z.name, pts[0][0], pts[0][1] - 10);
                                            } catch (e) { }
                                        });

                                        // Draw Current
                                        if (currentPoints.length > 0) {
                                            ctx.beginPath();
                                            ctx.moveTo(currentPoints[0][0], currentPoints[0][1]);
                                            currentPoints.forEach(p => ctx.lineTo(p[0], p[1]));
                                            ctx.strokeStyle = '#00FF00';
                                            ctx.lineWidth = 4;
                                            ctx.stroke();
                                        }
                                    }
                                })()}
                            </div>

                            {isDrawing && (
                                <div className="flex gap-4">
                                    <button onClick={handleAddZone} className="bg-green-600 px-4 py-2 rounded">Save Zone (Finish)</button>
                                    <button onClick={() => { setCurrentPoints([]); setIsDrawing(false); }} className="text-gray-400">Clear</button>
                                </div>
                            )}

                            {/* Zone List */}
                            <div className="mt-4 space-y-2">
                                {zones.map(z => (
                                    <div key={z.id} className="flex justify-between bg-gray-800 p-2 rounded items-center">
                                        <span>{z.name} <span className="text-xs text-gray-400 uppercase">({z.type})</span></span>
                                        <button onClick={() => handleDeleteZone(z.id)} className="text-red-400 hover:text-red-300"><Trash2 size={16} /></button>
                                    </div>
                                ))}
                            </div>
                        </div>
                    )}
                </div>
            </div>

            {/* RTSP Chatbot — fixed floating button */}
            <RtspChatbot
                onRtspGenerated={(url) => setCamForm(prev => ({ ...prev, source: url }))}
            />
        </>
    );
};

export default CameraConfig;
