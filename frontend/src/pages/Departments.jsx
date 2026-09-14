import React, { useState, useEffect } from 'react';
import Layout from '../components/Layout';
import { api } from '../services/api';
import { Plus, Building2, X, Save, ChevronRight } from 'lucide-react';

const AddDepartmentModal = ({ isOpen, onClose, onAdd }) => {
    const [name, setName] = useState('');
    const [shortName, setShortName] = useState('');
    const [loading, setLoading] = useState(false);

    if (!isOpen) return null;

    const handleSubmit = async (e) => {
        e.preventDefault();
        setLoading(true);
        try {
            await onAdd({ name, short_name: shortName || null });
            setName(''); setShortName('');
            onClose();
        } catch (err) {
            alert(err.response?.data?.detail || 'Failed to create department');
        } finally {
            setLoading(false);
        }
    };

    return (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50 backdrop-blur-sm">
            <div className="bg-white dark:bg-slate-800 rounded-2xl w-full max-w-md shadow-2xl">
                <div className="p-6 border-b border-slate-100 dark:border-slate-700 flex justify-between items-center">
                    <h2 className="text-xl font-bold text-slate-800 dark:text-white">New Department</h2>
                    <button onClick={onClose} className="p-2 hover:bg-slate-100 dark:hover:bg-slate-700 rounded-full"><X size={20} /></button>
                </div>
                <form onSubmit={handleSubmit} className="p-6 space-y-4">
                    <div>
                        <label className="block text-sm font-medium text-slate-700 dark:text-slate-300 mb-1">Name <span className="text-red-500">*</span></label>
                        <input required value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Education"
                            className="w-full px-4 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 focus:ring-4 focus:ring-indigo-500/10 dark:text-white" />
                    </div>
                    <div>
                        <label className="block text-sm font-medium text-slate-700 dark:text-slate-300 mb-1">Short Name (optional)</label>
                        <input value={shortName} onChange={(e) => setShortName(e.target.value)} placeholder="e.g. EDU"
                            className="w-full px-4 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 focus:ring-4 focus:ring-indigo-500/10 dark:text-white" />
                    </div>
                    <button type="submit" disabled={loading} className="w-full flex items-center justify-center gap-2 px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white rounded-xl font-medium">
                        <Save size={18} /> {loading ? 'Saving...' : 'Save Department'}
                    </button>
                </form>
            </div>
        </div>
    );
};

const Departments = () => {
    const [user] = useState(JSON.parse(localStorage.getItem('user')) || { role: 'viewer' });
    const [departments, setDepartments] = useState([]);
    const [loading, setLoading] = useState(true);
    const [modalOpen, setModalOpen] = useState(false);

    const tenantId = localStorage.getItem('tenant_id');
    const currentOrg = user.organizations?.find(o => o.tenant_id === tenantId);
    const isAdmin = user.role === 'admin' || currentOrg?.role === 'admin';

    const fetchDepartments = async () => {
        setLoading(true);
        try {
            const data = await api.getDepartments();
            setDepartments(data);
        } catch (err) {
            console.error('Failed to load departments', err);
        } finally {
            setLoading(false);
        }
    };

    useEffect(() => { fetchDepartments(); }, []);

    return (
        <Layout user={user} onLogout={() => { localStorage.removeItem('user'); window.location.href = '/login'; }}>
            <div className="mb-8 flex flex-col md:flex-row md:items-end justify-between gap-4">
                <div>
                    <h1 className="text-3xl font-bold text-slate-800 dark:text-white mb-2">Departments</h1>
                    <p className="text-slate-500 dark:text-slate-400">Departments, their agenda points, meetings and document AI analysis</p>
                </div>
                {isAdmin && (
                    <button onClick={() => setModalOpen(true)} className="flex items-center gap-2 px-4 py-2 bg-indigo-600 text-white rounded-xl hover:bg-indigo-700 shadow-lg shadow-indigo-500/30 w-fit">
                        <Plus size={18} /> Add Department
                    </button>
                )}
            </div>

            {loading ? (
                <div className="text-center py-12 text-slate-500">Loading departments...</div>
            ) : departments.length === 0 ? (
                <div className="text-center py-12 bg-white dark:bg-dark-card rounded-2xl border border-slate-200 dark:border-slate-700 text-slate-500">
                    No departments yet. {isAdmin && 'Add your first one above.'}
                </div>
            ) : (
                <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                    {departments.map((dept) => (
                        <div key={dept.id} className="bg-white dark:bg-dark-card p-5 rounded-2xl border border-slate-200 dark:border-slate-700 shadow-sm hover:shadow-md transition-shadow flex items-center gap-4">
                            <div className={`p-3 rounded-xl bg-${dept.color || 'indigo'}-50 dark:bg-${dept.color || 'indigo'}-900/30 text-${dept.color || 'indigo'}-600 shrink-0`}>
                                <Building2 size={22} />
                            </div>
                            <div className="min-w-0 flex-1">
                                <h3 className="font-bold text-slate-800 dark:text-white truncate">{dept.name}</h3>
                                <p className="text-xs text-slate-500 dark:text-slate-400">{dept.short_name || dept.category_name}</p>
                            </div>
                            <ChevronRight size={18} className="text-slate-300" />
                        </div>
                    ))}
                </div>
            )}

            <AddDepartmentModal
                isOpen={modalOpen}
                onClose={() => setModalOpen(false)}
                onAdd={async (data) => { await api.createDepartment(data); await fetchDepartments(); }}
            />
        </Layout>
    );
};

export default Departments;
