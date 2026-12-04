import React, { useState, useEffect } from 'react';
import Layout from '../components/Layout';
import { api } from '../services/api';
import { Plus, Search, Edit, Eye, UserPlus, Shield } from 'lucide-react';
import { useNavigate } from 'react-router-dom';

const UserManagement = () => {
    const [users, setUsers] = useState([]);
    const [creds, setCreds] = useState({});
    const [shown, setShown] = useState({});
    const [loading, setLoading] = useState(true);
    const [showModal, setShowModal] = useState(false);
    const [newUser, setNewUser] = useState({ name: '', username: '', email: '', password: '' });
    const navigate = useNavigate();

    const fetchUsers = async () => {
        try {
            const data = await api.getTenants();
            setUsers(data);
            const c = await api.getAdminCredentials();
            setCreds(Object.fromEntries(c.map(o => [o.tenant_id, o.admins])));
        } catch (error) {
            console.error("Failed to fetch users", error);
        } finally {
            setLoading(false);
        }
    };

    useEffect(() => {
        fetchUsers();
    }, []);

    const handleCreateUser = async (e) => {
        e.preventDefault();
        try {
            await api.createTenant(newUser);
            setShowModal(false);
            setNewUser({ name: '', username: '', email: '', password: '' });
            fetchUsers();
            alert("User created successfully!");
        } catch (error) {
            alert("Failed to create user: " + (error.response?.data?.detail || error.message));
        }
    };

    const handleSetPassword = async (userId) => {
        const pw = prompt("New admin password (min 6 characters):");
        if (!pw) return;
        try {
            await api.setAdminPassword(userId, pw);
            fetchUsers();
        } catch (error) {
            alert("Failed: " + (error.response?.data?.detail || error.message));
        }
    };

    const handleDeleteUser = async (tenantId) => {
        if (!confirm("Are you sure you want to delete this organization? This action cannot be undone.")) return;
        try {
            await api.deleteTenant(tenantId);
            fetchUsers();
            alert("Organization deleted successfully!");
        } catch (error) {
            alert("Failed to delete organization: " + (error.response?.data?.detail || error.message));
        }
    };

    const [user] = useState(JSON.parse(localStorage.getItem('user')) || { role: 'viewer' });

    const handleLogout = () => {
        localStorage.removeItem('user');
        window.location.href = '/login';
    };

    if (loading) return <div className="p-8">Loading users...</div>;

    return (
        <Layout user={user} onLogout={handleLogout}>
            <div className="max-w-6xl mx-auto">
                <div className="flex justify-between items-center mb-8">
                    <div>
                        <h1 className="text-2xl font-bold text-slate-800 dark:text-white">User Management</h1>
                        <p className="text-slate-500 dark:text-slate-400">Create and manage tenant organizations.</p>
                    </div>
                    <button
                        onClick={() => setShowModal(true)}
                        className="flex items-center gap-2 px-4 py-2 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 transition-colors"
                    >
                        <UserPlus size={18} />
                        Create New User
                    </button>
                </div>

                <div className="bg-white dark:bg-dark-card rounded-2xl shadow-sm border border-slate-200 dark:border-slate-700 overflow-hidden">
                    <table className="w-full text-left border-collapse">
                        <thead>
                            <tr className="bg-slate-50 dark:bg-slate-800/50 border-b border-slate-200 dark:border-slate-700">
                                <th className="px-6 py-4 text-sm font-semibold text-slate-600 dark:text-slate-300">Name</th>
                                <th className="px-6 py-4 text-sm font-semibold text-slate-600 dark:text-slate-300">Username</th>
                                <th className="px-6 py-4 text-sm font-semibold text-slate-600 dark:text-slate-300">Tenant ID</th>
                                <th className="px-6 py-4 text-sm font-semibold text-slate-600 dark:text-slate-300">Owner Email</th>
                                <th className="px-6 py-4 text-sm font-semibold text-slate-600 dark:text-slate-300">Admin Login / Password</th>
                                <th className="px-6 py-4 text-sm font-semibold text-slate-600 dark:text-slate-300">Created At</th>
                                <th className="px-6 py-4 text-sm font-semibold text-slate-600 dark:text-slate-300 text-right">Actions</th>
                            </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100 dark:divide-slate-700">
                            {users.map((user) => (
                                <tr key={user.id} className="hover:bg-slate-50 dark:hover:bg-slate-800/50 transition-colors">
                                    <td className="px-6 py-4 font-medium text-slate-900 dark:text-white">{user.name}</td>
                                    <td className="px-6 py-4 text-slate-600 dark:text-slate-300 font-mono text-sm">@{user.username}</td>
                                    <td className="px-6 py-4 text-slate-500 font-mono text-xs">{user.tenant_id}</td>
                                    <td className="px-6 py-4 text-slate-500">{user.owner_email}</td>
                                    <td className="px-6 py-4 text-xs font-mono">
                                        {(creds[user.tenant_id] || []).map(a => {
                                            const k = `${user.tenant_id}:${a.user_id}`;
                                            return (
                                                <div key={k} className="flex items-center gap-2 mb-1">
                                                    <span className="text-slate-700 dark:text-slate-200">{a.username}</span>
                                                    <span className="text-slate-400">/</span>
                                                    {a.password === null
                                                        ? <button onClick={() => handleSetPassword(a.user_id)} className="text-amber-600 underline">not stored – set</button>
                                                        : <>
                                                            <span className="text-slate-700 dark:text-slate-200">{shown[k] ? a.password : '••••••••'}</span>
                                                            <button onClick={() => setShown({ ...shown, [k]: !shown[k] })} className="text-indigo-600 underline">{shown[k] ? 'hide' : 'show'}</button>
                                                            <button onClick={() => navigator.clipboard.writeText(a.password)} className="text-slate-500 underline">copy</button>
                                                        </>}
                                                </div>
                                            );
                                        })}
                                    </td>
                                    <td className="px-6 py-4 text-slate-500 text-sm">
                                        {new Date(user.created_at).toLocaleDateString()}
                                    </td>
                                    <td className="px-6 py-4 text-right flex justify-end gap-2">
                                        <button
                                            onClick={() => navigate(`/form-builder?tenantId=${user.tenant_id}`)}
                                            title="Manage Form"
                                            className="p-2 text-indigo-600 bg-indigo-50 hover:bg-indigo-100 rounded-lg transition-colors"
                                        >
                                            <Edit size={16} />
                                        </button>
                                        <button
                                            onClick={() => handleDeleteUser(user.tenant_id)}
                                            title="Delete Organization"
                                            className="p-2 text-red-600 bg-red-50 hover:bg-red-100 rounded-lg transition-colors"
                                        >
                                            <Shield size={16} />
                                        </button>
                                    </td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </div>
            </div>

            {/* Create User Modal */}
            {showModal && (
                <div className="fixed inset-0 bg-black/50 z-50 flex items-center justify-center p-4">
                    <div className="bg-white dark:bg-slate-800 rounded-2xl w-full max-w-md p-6 shadow-xl">
                        <h2 className="text-xl font-bold text-slate-900 dark:text-white mb-4">Create New User</h2>
                        <form onSubmit={handleCreateUser} className="space-y-4">
                            <div>
                                <label className="block text-sm font-medium text-slate-700 dark:text-slate-300 mb-1">Organization Name</label>
                                <input
                                    type="text"
                                    required
                                    value={newUser.name}
                                    onChange={e => setNewUser({ ...newUser, name: e.target.value })}
                                    className="w-full px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-600 dark:bg-slate-700 dark:text-white"
                                />
                            </div>
                            <div>
                                <label className="block text-sm font-medium text-slate-700 dark:text-slate-300 mb-1">Username</label>
                                <input
                                    type="text"
                                    required
                                    value={newUser.username}
                                    onChange={e => setNewUser({ ...newUser, username: e.target.value })}
                                    className="w-full px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-600 dark:bg-slate-700 dark:text-white"
                                />
                            </div>
                            <div>
                                <label className="block text-sm font-medium text-slate-700 dark:text-slate-300 mb-1">Email</label>
                                <input
                                    type="email"
                                    required
                                    value={newUser.email}
                                    onChange={e => setNewUser({ ...newUser, email: e.target.value })}
                                    className="w-full px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-600 dark:bg-slate-700 dark:text-white"
                                />
                            </div>
                            <div>
                                <label className="block text-sm font-medium text-slate-700 dark:text-slate-300 mb-1">Password</label>
                                <input
                                    type="password"
                                    required
                                    value={newUser.password}
                                    onChange={e => setNewUser({ ...newUser, password: e.target.value })}
                                    className="w-full px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-600 dark:bg-slate-700 dark:text-white"
                                />
                            </div>
                            <div className="flex gap-3 mt-6">
                                <button
                                    type="button"
                                    onClick={() => setShowModal(false)}
                                    className="flex-1 px-4 py-2 text-slate-600 bg-slate-100 hover:bg-slate-200 rounded-lg transition-colors"
                                >
                                    Cancel
                                </button>
                                <button
                                    type="submit"
                                    className="flex-1 px-4 py-2 text-white bg-indigo-600 hover:bg-indigo-700 rounded-lg transition-colors"
                                >
                                    Create
                                </button>
                            </div>
                        </form>
                    </div>
                </div>
            )}
        </Layout>
    );
};

export default UserManagement;
