import React, { useState, useEffect } from 'react';
import { useAuth } from '../context/AuthContext';
import { Trash2 } from 'lucide-react';

const AdminStores = () => {
    const { token } = useAuth();
    const [stores, setStores] = useState([]);
    const [loading, setLoading] = useState(true);

    useEffect(() => {
        fetchStores();
    }, []);

    const fetchStores = async () => {
        try {
            const res = await fetch('http://localhost:8000/stores', {
                headers: { 'Authorization': `Bearer ${token}` }
            });
            if (!res.ok) throw new Error("Failed to fetch stores");

            const data = await res.json();
            if (Array.isArray(data)) {
                setStores(data);
            } else {
                setStores([]);
                console.error("Received non-array data:", data);
            }
        } catch (err) {
            console.error(err);
            setStores([]); // Fallback
        } finally {
            setLoading(false);
        }
    };

    const deleteStore = async (id) => {
        if (!confirm("Are you sure? This will delete the store and all its data!")) return;
        try {
            const res = await fetch(`http://localhost:8000/stores/${id}`, {
                method: 'DELETE',
                headers: { 'Authorization': `Bearer ${token}` }
            });
            if (res.ok) fetchStores();
            else alert("Failed to delete store");
        } catch (err) {
            alert("Error deleting store");
        }
    };

    const toggleSubscription = async (store) => {
        const newStatus = store.subscription_status === 'active' ? 'inactive' : 'active';
        try {
            const res = await fetch(`http://localhost:8000/stores/${store.id}/subscription`, {
                method: 'PUT',
                headers: {
                    'Authorization': `Bearer ${token}`,
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify({ status: newStatus })
            });

            if (res.ok) {
                fetchStores();
            } else {
                const data = await res.json();
                alert(data.detail || "Failed to update subscription");
            }
        } catch (err) {
            console.error(err);
            alert("Error updating subscription");
        }
    };

    const handleDownloadReport = async (type, storeId, storeName) => {
        let endpoint = "";
        let filename = "";
        const dateStr = new Date().toISOString().split('T')[0];
        const safeName = storeName.replace(/[^a-z0-9]/gi, '_').toLowerCase();

        if (type === 'detcount') {
            endpoint = "/report/csv";
            filename = `${safeName}_detcount_${dateStr}.csv`;
        } else if (type === 'counter') {
            endpoint = "/analytics/counter/report";
            filename = `${safeName}_counter_${dateStr}.xlsx`;
        } else if (type === 'inventory') {
            endpoint = "/analytics/inventory/report";
            filename = `${safeName}_category_${dateStr}.xlsx`;
        } else if (type === 'footfall') {
            endpoint = "/analytics/footfall/report";
            filename = `${safeName}_footfall_${dateStr}.csv`;
        } else if (type === 'alerts') {
            endpoint = "/analytics/alerts/report";
            filename = `${safeName}_alerts_${dateStr}.csv`;
        }

        try {
            const res = await fetch(`http://localhost:8000${endpoint}?store_id=${storeId}`, {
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
                const data = await res.json();
                alert(data.detail || "Failed to download report");
            }
        } catch (e) {
            console.error("Download failed", e);
            alert("Error downloading report");
        }
    };

    return (
        <div>
            <header className="mb-8">
                <h2 className="text-3xl font-bold">Manage Retail Stores</h2>
                <p className="text-gray-400">View and manage all registered retail stores.</p>
            </header>

            {loading ? (
                <p>Loading...</p>
            ) : (
                <div className="bg-gray-900 rounded-xl border border-gray-800 overflow-hidden">
                    <table className="w-full text-left">
                        <thead className="bg-gray-800 text-gray-400">
                            <tr>
                                <th className="p-4">ID</th>
                                <th className="p-4">Store Name</th>
                                <th className="p-4">Owner ID</th>
                                <th className="p-4">Subscription</th>
                                <th className="p-4 text-right">Actions</th>
                            </tr>
                        </thead>
                        <tbody className="divide-y divide-gray-800">
                            {stores.map((store) => (
                                <React.Fragment key={store.id}>
                                    <tr className="hover:bg-gray-800/50">
                                        <td className="p-4">{store.id}</td>
                                        <td className="p-4 font-medium">{store.name}</td>
                                        <td className="p-4 text-gray-400">{store.owner_user_id}</td>
                                        <td className="p-4">
                                            <span className={`px-2 py-1 rounded text-xs font-bold ${store.subscription_status === 'active' ? 'bg-green-600 border border-green-500 text-white' : 'bg-gray-700 text-gray-300'}`}>
                                                {store.subscription_status ? store.subscription_status.toUpperCase() : 'INACTIVE'}
                                            </span>
                                        </td>
                                        <td className="p-4 text-right">
                                            <button
                                                onClick={() => toggleSubscription(store)}
                                                className={`px-3 py-1 mr-2 text-sm rounded transition-colors ${store.subscription_status === 'active' ? 'bg-orange-500/20 text-orange-400 hover:bg-orange-500/40' : 'bg-green-500/20 text-green-400 hover:bg-green-500/40'}`}
                                            >
                                                {store.subscription_status === 'active' ? 'Cancel' : 'Activate'}
                                            </button>
                                            <button
                                                onClick={() => deleteStore(store.id)}
                                                className="p-2 text-red-400 hover:bg-red-400/10 rounded-lg transition-colors"
                                                title="Delete Store"
                                            >
                                                <Trash2 size={18} />
                                            </button>
                                        </td>
                                    </tr>
                                    <tr className="bg-gray-800/20">
                                        <td colSpan="5" className="px-4 py-3 border-b border-gray-800">
                                            <div className="flex flex-wrap items-center gap-2 text-xs">
                                                <span className="py-1.5 px-2 text-gray-400 font-medium">Download Reports:</span>
                                                <button onClick={() => handleDownloadReport('detcount', store.id, store.name)} className="px-2 py-1.5 bg-blue-600/80 hover:bg-blue-600 font-semibold rounded text-white transition">DetCount</button>
                                                <button onClick={() => handleDownloadReport('counter', store.id, store.name)} className="px-2 py-1.5 bg-yellow-600/80 hover:bg-yellow-600 font-semibold rounded text-white transition">Counter</button>
                                                <button onClick={() => handleDownloadReport('inventory', store.id, store.name)} className="px-2 py-1.5 bg-green-600/80 hover:bg-green-600 font-semibold rounded text-white transition">Category</button>
                                                <button onClick={() => handleDownloadReport('footfall', store.id, store.name)} className="px-2 py-1.5 bg-purple-600/80 hover:bg-purple-600 font-semibold rounded text-white transition">Footfall</button>
                                                <button onClick={() => handleDownloadReport('alerts', store.id, store.name)} className="px-2 py-1.5 bg-red-600/80 hover:bg-red-600 font-semibold rounded text-white transition">Notifications</button>
                                            </div>
                                        </td>
                                    </tr>
                                </React.Fragment>
                            ))}
                            {stores.length === 0 && (
                                <tr>
                                    <td colSpan="5" className="p-8 text-center text-gray-500">
                                        No stores found.
                                    </td>
                                </tr>
                            )}
                        </tbody>
                    </table>
                </div>
            )}
        </div>
    );
};

export default AdminStores;
