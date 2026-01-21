import React, { useState, useEffect } from 'react';
import { useAuth } from '../context/AuthContext';
import { Trash2, UserPlus } from 'lucide-react';

const StoreEmployees = () => {
    const { token } = useAuth();
    const [employees, setEmployees] = useState([]);
    const [loading, setLoading] = useState(true);

    // Form State
    const [newUsername, setNewUsername] = useState('');
    const [newPassword, setNewPassword] = useState('');
    const [isAdding, setIsAdding] = useState(false);

    useEffect(() => {
        fetchEmployees();
    }, []);

    const fetchEmployees = async () => {
        try {
            const res = await fetch('http://localhost:8000/users?role=employee', {
                headers: { 'Authorization': `Bearer ${token}` }
            });
            if (!res.ok) throw new Error("Failed to fetch employees");

            const data = await res.json();
            if (Array.isArray(data)) {
                setEmployees(data);
            } else {
                setEmployees([]);
            }
        } catch (err) {
            console.error(err);
            setEmployees([]);
        } finally {
            setLoading(false);
        }
    };

    const addEmployee = async (e) => {
        e.preventDefault();
        try {
            const res = await fetch('http://localhost:8000/users', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'Authorization': `Bearer ${token}`
                },
                body: JSON.stringify({
                    username: newUsername,
                    password: newPassword,
                    role: 'employee'
                })
            });

            if (res.ok) {
                setNewUsername('');
                setNewPassword('');
                setIsAdding(false);
                fetchEmployees();
            } else {
                const err = await res.json();
                alert(err.detail || "Failed to add employee");
            }
        } catch (err) {
            alert("Error adding employee");
        }
    };

    const deleteEmployee = async (id) => {
        if (!confirm("Delete this employee?")) return;
        try {
            const res = await fetch(`http://localhost:8000/users/${id}`, {
                method: 'DELETE',
                headers: { 'Authorization': `Bearer ${token}` }
            });
            if (res.ok) fetchEmployees();
            else alert("Failed to delete employee");
        } catch (err) {
            alert("Error deleting employee");
        }
    };

    return (
        <div>
            <header className="mb-8 flex justify-between items-center">
                <div>
                    <h2 className="text-3xl font-bold">Manage Employees</h2>
                    <p className="text-gray-400">View and manage staff access for your store.</p>
                </div>
                <button
                    onClick={() => setIsAdding(!isAdding)}
                    className="flex items-center gap-2 px-4 py-2 bg-blue-600 hover:bg-blue-700 rounded-lg font-medium transition-colors"
                >
                    <UserPlus size={18} />
                    {isAdding ? 'Cancel' : 'Add Employee'}
                </button>
            </header>

            {isAdding && (
                <div className="mb-8 p-6 bg-gray-800 rounded-xl border border-gray-700">
                    <h3 className="text-lg font-bold mb-4">Add New Employee</h3>
                    <form onSubmit={addEmployee} className="flex gap-4 items-end">
                        <div className="flex-1">
                            <label className="block text-sm text-gray-400 mb-1">Username / ID</label>
                            <input
                                type="text"
                                value={newUsername}
                                onChange={e => setNewUsername(e.target.value)}
                                className="w-full bg-gray-900 border border-gray-700 rounded-lg px-4 py-2 text-white placeholder-gray-500 focus:outline-none focus:border-blue-500 transition-colors"
                                placeholder="e.g. emp101"
                                required
                            />
                        </div>
                        <div className="flex-1">
                            <label className="block text-sm text-gray-400 mb-1">Password</label>
                            <input
                                type="password"
                                value={newPassword}
                                onChange={e => setNewPassword(e.target.value)}
                                className="w-full bg-gray-900 border border-gray-700 rounded-lg px-4 py-2 text-white placeholder-gray-500 focus:outline-none focus:border-blue-500 transition-colors"
                                placeholder="••••••••"
                                required
                            />
                        </div>
                        <button
                            type="submit"
                            className="px-6 py-2 bg-green-600 hover:bg-green-700 rounded-lg font-medium transition-colors"
                        >
                            Save Employee
                        </button>
                    </form>
                </div>
            )}

            {loading ? (
                <p>Loading...</p>
            ) : (
                <div className="bg-gray-900 rounded-xl border border-gray-800 overflow-hidden">
                    <table className="w-full text-left">
                        <thead className="bg-gray-800 text-gray-400">
                            <tr>
                                <th className="p-4">ID</th>
                                <th className="p-4">Username</th>
                                <th className="p-4">Role</th>
                                <th className="p-4 text-right">Actions</th>
                            </tr>
                        </thead>
                        <tbody className="divide-y divide-gray-800">
                            {employees.map((emp) => (
                                <tr key={emp.id} className="hover:bg-gray-800/50">
                                    <td className="p-4 text-gray-400">{emp.id}</td>
                                    <td className="p-4 font-medium">{emp.username}</td>
                                    <td className="p-4">
                                        <span className="px-2 py-1 bg-green-900/30 text-green-400 text-xs rounded-md border border-green-900/50">
                                            {emp.role}
                                        </span>
                                    </td>
                                    <td className="p-4 text-right">
                                        <button
                                            onClick={() => deleteEmployee(emp.id)}
                                            className="p-2 text-red-400 hover:bg-red-400/10 rounded-lg transition-colors"
                                            title="Remove Access"
                                        >
                                            <Trash2 size={18} />
                                        </button>
                                    </td>
                                </tr>
                            ))}
                            {employees.length === 0 && (
                                <tr>
                                    <td colSpan="4" className="p-8 text-center text-gray-500">
                                        No employees found. Add one above.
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

export default StoreEmployees;
