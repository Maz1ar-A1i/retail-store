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
                                <th className="p-4 text-right">Actions</th>
                            </tr>
                        </thead>
                        <tbody className="divide-y divide-gray-800">
                            {stores.map((store) => (
                                <tr key={store.id} className="hover:bg-gray-800/50">
                                    <td className="p-4">{store.id}</td>
                                    <td className="p-4 font-medium">{store.name}</td>
                                    <td className="p-4 text-gray-400">{store.owner_user_id}</td>
                                    <td className="p-4 text-right">
                                        <button
                                            onClick={() => deleteStore(store.id)}
                                            className="p-2 text-red-400 hover:bg-red-400/10 rounded-lg transition-colors"
                                            title="Delete Store"
                                        >
                                            <Trash2 size={18} />
                                        </button>
                                    </td>
                                </tr>
                            ))}
                            {stores.length === 0 && (
                                <tr>
                                    <td colSpan="4" className="p-8 text-center text-gray-500">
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
