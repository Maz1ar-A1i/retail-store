import { Link, Outlet, useLocation } from 'react-router-dom';
import { useRef, useEffect } from 'react';
import { LayoutDashboard, Camera, Settings, Activity, Wrench, LogOut, User, Store, Users } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import alertSound from '../assets/alert.mp3';

const Layout = () => {
    const location = useLocation();
    const { user, token, logout } = useAuth();

    // Base Navigation
    const navItems = [];

    // STRICT RBAC: Admin vs Retail Store Manager
    if (user?.role === 'admin') {
        // Admin: Users Only
        navItems.push({ path: '/admin/stores', label: 'Manage Retail Managers', icon: <Users size={20} /> });
    } else {
        // Retail Store Manager (employee/store_user): Full App Access
        // "Rename any existing 'employee' role to 'retail store manager'" -> Logic handled here
        navItems.push(
            { path: '/', label: 'Overview', icon: <LayoutDashboard size={20} /> },
            { path: '/cameras', label: 'Cameras', icon: <Camera size={20} /> },
            { path: '/configuration', label: 'Configuration', icon: <Wrench size={20} /> },
            // { path: '/store/employees', label: 'Staff Monitoring', icon: <Users size={20} /> } // Hidden as per "Manager cannot manage other managers"? Or maybe allowed for their staff?
            // "Retail Store Manager cannot manage other retail store managers." -> This implies they MIGHT manage simple employees if they existed, but "No third role exists".
            // So hide Staff Management if it implies managing other Managers.
        );
        navItems.push(
            { path: '/settings', label: 'Settings', icon: <Settings size={20} /> }
        );
    }

    // --- Global Alert Polling & Sound ---
    const lastAlertRef = useRef(null);
    const audioCtxRef = useRef(null);

    const playAlertSound = () => {
        try {
            if (!audioCtxRef.current) {
                audioCtxRef.current = new (window.AudioContext || window.webkitAudioContext)();
            }
            const ctx = audioCtxRef.current;
            if (ctx.state === 'suspended') ctx.resume();

            const osc = ctx.createOscillator();
            const gain = ctx.createGain();

            osc.type = 'sine';
            osc.frequency.setValueAtTime(880, ctx.currentTime); // High beep
            osc.frequency.exponentialRampToValueAtTime(440, ctx.currentTime + 0.3);

            gain.gain.setValueAtTime(0.3, ctx.currentTime);
            gain.gain.exponentialRampToValueAtTime(0.01, ctx.currentTime + 0.3);

            osc.connect(gain);
            gain.connect(ctx.destination);

            osc.start();
            osc.stop(ctx.currentTime + 0.3);
        } catch (e) {
            console.error("Audio play failed", e);
        }
    };

    useEffect(() => {
        const checkForAlerts = async () => {
            if (!token) return;
            try {
                // Fetch latest alerts
                const res = await fetch(`http://localhost:8000/alerts`, {
                    headers: { Authorization: `Bearer ${token}` } // Assuming user object has token or we get it from useAuth
                });
                if (res.ok) {
                    const alerts = await res.json();
                    if (alerts.length > 0) {
                        const topAlert = alerts[0];
                        // Create a unique signature for the alert
                        const alertSig = `${topAlert.time}-${topAlert.cam_name}-${topAlert.msg}`;

                        // If we haven't seen this alert, play sound
                        if (lastAlertRef.current !== alertSig) {
                            // Only play if it's relatively recent (e.g. within last minute) to avoid old alerts triggering sound on refresh
                            // But keeping it simple: just diff against last seen

                            // Check if it is a security alert (Keyword "ALERT" or "Restricted" or "Prohibited" or "Person detected")
                            // Or a Staff Monitoring alert ("Mobile", "Idle", "Talking", "Sleeping")
                            // Or a Staff Count occupancy violation ("Staff Count")
                            const msg = topAlert.msg;
                            if (msg.includes("ALERT") || msg.includes("Prohibited") || msg.includes("Mobile") || msg.includes("Idle") || msg.includes("Talking") || msg.includes("Sleeping") || msg.includes("Staff Count")) {
                                playAlertSound();
                            }
                            lastAlertRef.current = alertSig;
                        }
                    }
                }
            } catch (e) {
                // silently fail
            }
        };

        const interval = setInterval(checkForAlerts, 2000); // Poll every 2s
        return () => clearInterval(interval);
    }, [token]);

    return (
        <div className="flex min-h-screen bg-gray-950 text-white">
            {/* Sidebar */}
            <aside className="w-64 border-r border-gray-800 bg-gray-900 flex flex-col">
                <div className="p-6 border-b border-gray-800">
                    <div className="flex items-center gap-3">
                        <div className="p-2 bg-blue-600 rounded-lg">
                            <Activity size={24} />
                        </div>
                        <div>
                            <h1 className="font-bold text-lg">DetCount</h1>
                            <p className="text-xs text-gray-400">Retail Analytics</p>
                        </div>
                    </div>
                </div>

                <nav className="p-4 space-y-2 flex-1">
                    {navItems.map((item) => (
                        <Link
                            key={item.path}
                            to={item.path}
                            className={`flex items-center gap-3 px-4 py-3 rounded-lg transition-colors ${location.pathname === item.path
                                ? 'bg-blue-600/10 text-blue-400 border border-blue-600/20'
                                : 'text-gray-400 hover:bg-gray-800 hover:text-white'
                                }`}
                        >
                            {item.icon}
                            <span className="font-medium">{item.label}</span>
                        </Link>
                    ))}
                </nav>

                {/* User Info & Logout */}
                <div className="p-4 border-t border-gray-800 bg-gray-850">
                    {user && (
                        <div className="mb-4 px-4 flex items-center gap-3 text-sm text-gray-300">
                            <User size={16} />
                            <div>
                                <div className="font-bold text-white">{user.username}</div>
                                <div className="text-xs text-gray-500 uppercase">
                                    {user.role === 'admin' ? 'Admin' : 'Retail Store Manager'}
                                </div>
                            </div>
                        </div>
                    )}
                    <button
                        onClick={logout}
                        className="w-full flex items-center justify-center gap-2 px-4 py-2 bg-gray-800 hover:bg-red-900/30 hover:text-red-400 text-gray-400 rounded-lg transition border border-gray-700 hover:border-red-900"
                    >
                        <LogOut size={18} />
                        <span>Logout</span>
                    </button>
                </div>
            </aside>

            {/* Main Content */}
            <main className="flex-1 overflow-auto">
                <div className="p-8 max-w-7xl mx-auto">
                    <Outlet />
                </div>
            </main>
        </div>
    );
};

export default Layout;
