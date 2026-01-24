import { Link, Outlet, useLocation } from 'react-router-dom';
import { LayoutDashboard, Camera, Settings, Activity, Wrench, LogOut, User, Store, Users } from 'lucide-react';
import { useAuth } from '../context/AuthContext';

const Layout = () => {
    const location = useLocation();
    const { user, logout } = useAuth();

    // Base Navigation
    const navItems = [
        { path: '/', label: 'Overview', icon: <LayoutDashboard size={20} /> },
        { path: '/cameras', label: 'Cameras', icon: <Camera size={20} /> },
    ];

    // Role-Based Navigation
    if (user?.role === 'admin') {
        navItems.push({ path: '/admin/stores', label: 'Manage Stores', icon: <Store size={20} /> });
    } else if (user?.role === 'store_user') {
        navItems.push({ path: '/store/employees', label: 'Staff Monitoring', icon: <Users size={20} /> });
    }

    // Common items at bottom
    navItems.push(
        { path: '/configuration', label: 'Configuration', icon: <Wrench size={20} /> },
        { path: '/settings', label: 'Settings', icon: <Settings size={20} /> }
    );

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
                                <div className="text-xs text-gray-500 uppercase">{user.role}</div>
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
