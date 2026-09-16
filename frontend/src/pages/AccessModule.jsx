import React, { useEffect, useMemo, useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { KeyRound, Plus, RefreshCw, ShieldCheck, Trash2, UserCog, X } from 'lucide-react';
import Layout from '../components/Layout';
import { api } from '../services/api';
import { useToast } from '../components/Toast';

// Unlike ReviewDashboard's single-tenant AccessModule (which manages a
// standalone `User` table with username/password/role/module_access), this
// app's users are GlobalUser identities shared across every org they belong
// to, joined to an org via a Membership row that carries the per-org
// role/module_access. So "creating a user" here either attaches an existing
// GlobalUser (matched by username/email) to this org, or creates a brand
// new GlobalUser + Membership together — and "editing" only ever touches
// this org's Membership (role/module_access), never the shared identity's
// username/email/password, which could belong to other orgs too.
const MEMBER_ROLES = [
    { value: 'viewer', label: 'Viewer' },
    { value: 'manager', label: 'Manager' },
    { value: 'admin', label: 'Admin' },
];

const MemberModal = ({ isOpen, onClose, onSave, moduleOptions, initial }) => {
    const defaultModules = ['tasks', 'employees'];
    const [form, setForm] = useState({
        username: '',
        email: '',
        password: '',
        role: 'viewer',
        module_access: defaultModules,
    });

    useEffect(() => {
        if (!isOpen) return;
        if (initial) {
            setForm({
                username: initial.username || '',
                email: initial.email || '',
                password: '',
                role: initial.role || 'viewer',
                module_access: Array.isArray(initial.module_access) && initial.module_access.length > 0
                    ? initial.module_access
                    : defaultModules,
            });
        } else {
            setForm({ username: '', email: '', password: '', role: 'viewer', module_access: defaultModules });
        }
    }, [initial, isOpen]);

    if (!isOpen) return null;

    const allModuleKeys = moduleOptions.map((item) => item.key);

    const toggleModule = (moduleKey) => {
        setForm((prev) => {
            const hasItem = prev.module_access.includes(moduleKey);
            return {
                ...prev,
                module_access: hasItem
                    ? prev.module_access.filter((item) => item !== moduleKey)
                    : [...prev.module_access, moduleKey],
            };
        });
    };

    const handleRoleChange = (role) => {
        if (role === 'admin') {
            setForm((prev) => ({ ...prev, role, module_access: allModuleKeys }));
            return;
        }
        setForm((prev) => ({ ...prev, role }));
    };

    const handleSubmit = (e) => {
        e.preventDefault();
        if (initial) {
            onSave({ role: form.role, module_access: form.role === 'admin' ? allModuleKeys : form.module_access });
            return;
        }
        onSave({
            username: form.username.trim(),
            email: form.email.trim(),
            password: form.password.trim() || undefined,
            role: form.role,
            module_access: form.role === 'admin' ? allModuleKeys : form.module_access,
        });
    };

    const inputCls = 'w-full px-4 py-3 rounded-xl border border-slate-200 dark:border-white/10 bg-white dark:bg-white/5 text-slate-800 dark:text-white focus:outline-none focus:ring-2 focus:ring-indigo-500/30 focus:border-indigo-400 transition-all text-sm disabled:opacity-50 disabled:cursor-not-allowed';
    const labelCls = 'block text-xs font-black uppercase tracking-widest text-slate-400 mb-1.5';

    return (
        <AnimatePresence>
            <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-4">
                <motion.div
                    initial={{ opacity: 0, scale: 0.96, y: 8 }}
                    animate={{ opacity: 1, scale: 1, y: 0 }}
                    exit={{ opacity: 0, scale: 0.96, y: 8 }}
                    className="glass-card rounded-3xl w-full max-w-2xl shadow-premium-lg"
                >
                    <div className="px-7 py-5 border-b border-slate-100 dark:border-white/10 flex items-center justify-between">
                        <div>
                            <h2 className="text-2xl font-black dark:text-white">{initial ? 'Edit Member Access' : 'Add Member'}</h2>
                            <p className="text-sm text-slate-500 mt-1">
                                {initial ? 'Update this member\'s role and module visibility.' : 'Attach an existing account or create a new one for this organization.'}
                            </p>
                        </div>
                        <button onClick={onClose} className="p-2 rounded-xl hover:bg-slate-100 dark:hover:bg-white/10">
                            <X size={18} className="text-slate-400" />
                        </button>
                    </div>
                    <form onSubmit={handleSubmit} className="p-7 space-y-5">
                        {!initial && (
                            <>
                                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                                    <div>
                                        <label className={labelCls}>Username *</label>
                                        <input
                                            required
                                            value={form.username}
                                            onChange={(e) => setForm((prev) => ({ ...prev, username: e.target.value }))}
                                            className={inputCls}
                                            placeholder="e.g. officer1"
                                        />
                                    </div>
                                    <div>
                                        <label className={labelCls}>Email *</label>
                                        <input
                                            required
                                            type="email"
                                            value={form.email}
                                            onChange={(e) => setForm((prev) => ({ ...prev, email: e.target.value }))}
                                            className={inputCls}
                                            placeholder="user@district.gov"
                                        />
                                    </div>
                                </div>
                                <div>
                                    <label className={labelCls}>Password (only used if this is a brand-new account)</label>
                                    <input
                                        type="password"
                                        value={form.password}
                                        onChange={(e) => setForm((prev) => ({ ...prev, password: e.target.value }))}
                                        className={inputCls}
                                        placeholder="Min 6 characters"
                                    />
                                    <p className="text-xs text-slate-400 mt-1">If this username/email already has an account, it's simply added to this organization and the password is ignored.</p>
                                </div>
                            </>
                        )}
                        {initial && (
                            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                                <div>
                                    <label className={labelCls}>Username</label>
                                    <input disabled value={form.username} className={inputCls} />
                                </div>
                                <div>
                                    <label className={labelCls}>Email</label>
                                    <input disabled value={form.email} className={inputCls} />
                                </div>
                            </div>
                        )}

                        <div>
                            <label className={labelCls}>Role</label>
                            <select
                                value={form.role}
                                onChange={(e) => handleRoleChange(e.target.value)}
                                className={inputCls}
                            >
                                {MEMBER_ROLES.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}
                            </select>
                        </div>

                        <div className="rounded-2xl border border-slate-200 dark:border-white/10 p-4 bg-slate-50/70 dark:bg-white/5">
                            <p className="text-xs font-black uppercase tracking-widest text-slate-400 mb-3">Module Access</p>
                            {form.role === 'admin' ? (
                                <p className="text-sm font-semibold text-emerald-700 dark:text-emerald-300">
                                    Admins automatically get access to every module.
                                </p>
                            ) : (
                                <div className="grid grid-cols-2 md:grid-cols-3 gap-2">
                                    {moduleOptions.map((module) => {
                                        const checked = form.module_access.includes(module.key);
                                        return (
                                            <button
                                                type="button"
                                                key={module.key}
                                                onClick={() => toggleModule(module.key)}
                                                className={`px-3 py-2 rounded-xl text-sm font-bold border transition-colors text-left ${checked
                                                    ? 'bg-indigo-700 text-white border-indigo-700'
                                                    : 'bg-white dark:bg-white/5 text-slate-600 dark:text-slate-300 border-slate-200 dark:border-white/10 hover:border-indigo-300'
                                                    }`}
                                            >
                                                {module.label}
                                            </button>
                                        );
                                    })}
                                </div>
                            )}
                        </div>

                        <div className="flex gap-3 pt-2">
                            <button
                                type="button"
                                onClick={onClose}
                                className="flex-1 py-3 rounded-xl border border-slate-200 dark:border-white/10 text-slate-600 dark:text-slate-300 font-semibold hover:bg-slate-50 transition-colors"
                            >
                                Cancel
                            </button>
                            <button
                                type="submit"
                                className="flex-1 py-3 rounded-xl bg-indigo-700 text-white font-bold hover:bg-indigo-800 transition-colors shadow-lg shadow-indigo-500/20"
                            >
                                {initial ? 'Save Changes' : 'Add Member'}
                            </button>
                        </div>
                    </form>
                </motion.div>
            </div>
        </AnimatePresence>
    );
};

const AccessModule = () => {
    const [user] = useState(JSON.parse(localStorage.getItem('user')) || { role: 'viewer' });
    const handleLogout = () => {
        localStorage.removeItem('user');
        localStorage.removeItem('token');
        localStorage.removeItem('tenant_id');
        localStorage.removeItem('org_name');
        window.location.href = '/login';
    };
    const tenantId = localStorage.getItem('tenant_id');

    const toast = useToast();
    const [members, setMembers] = useState([]);
    const moduleOptions = useMemo(() => api.getAvailableModules(), []);
    const [loading, setLoading] = useState(true);
    const [modalOpen, setModalOpen] = useState(false);
    const [editMember, setEditMember] = useState(null);

    const loadData = async () => {
        setLoading(true);
        try {
            const rows = await api.getOrgMembers(tenantId);
            setMembers(rows);
        } catch (error) {
            if (error?.response?.status !== 401) {
                toast.error(error?.response?.data?.detail || 'Failed to load organization members');
            }
        } finally {
            setLoading(false);
        }
    };

    useEffect(() => {
        loadData();
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, []);

    const moduleMap = useMemo(() => {
        const map = {};
        for (const item of moduleOptions) map[item.key] = item.label;
        return map;
    }, [moduleOptions]);

    const handleSave = async (payload) => {
        try {
            if (editMember) {
                await api.updateOrgMember(tenantId, editMember.user_id, payload);
                toast.success('Member updated');
            } else {
                await api.addOrgMember(tenantId, payload);
                toast.success('Member added');
            }
            setModalOpen(false);
            setEditMember(null);
            loadData();
        } catch (error) {
            toast.error(error?.response?.data?.detail || 'Failed to save member');
        }
    };

    const handleDelete = async (target) => {
        if (!window.confirm(`Remove "${target.username}" from this organization?`)) return;
        try {
            await api.removeOrgMember(tenantId, target.user_id);
            toast.success('Member removed');
            loadData();
        } catch (error) {
            toast.error(error?.response?.data?.detail || 'Failed to remove member');
        }
    };

    return (
        <Layout user={user} onLogout={handleLogout}>
            <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 mb-8">
                <div>
                    <h1 className="text-4xl font-black dark:text-white tracking-tight">Access Module</h1>
                    <p className="text-slate-500 dark:text-dark-muted mt-1">
                        Manage who has access to this organization and which modules they can see.
                    </p>
                </div>
                <div className="flex gap-2">
                    <button
                        onClick={loadData}
                        className="flex items-center gap-2 px-4 py-2.5 bg-white dark:bg-white/5 text-slate-700 dark:text-white font-bold rounded-full shadow-sm border border-slate-200 dark:border-white/10"
                    >
                        <RefreshCw size={16} className={loading ? 'animate-spin' : ''} />
                        Refresh
                    </button>
                    <button
                        onClick={() => { setEditMember(null); setModalOpen(true); }}
                        className="flex items-center gap-2 px-5 py-2.5 bg-indigo-700 text-white font-bold rounded-full shadow-lg shadow-indigo-500/20 hover:bg-indigo-800 transition-colors"
                    >
                        <Plus size={16} /> Add Member
                    </button>
                </div>
            </div>

            <div className="glass-card rounded-3xl overflow-hidden">
                <div className="px-6 py-4 border-b border-slate-100 dark:border-white/10 flex items-center gap-2">
                    <ShieldCheck size={16} className="text-indigo-600" />
                    <span className="text-xs font-black uppercase tracking-widest text-slate-400">{members.length} member{members.length === 1 ? '' : 's'}</span>
                </div>

                <div className="overflow-x-auto custom-scrollbar">
                    <table className="w-full text-left text-sm whitespace-nowrap">
                        <thead className="bg-slate-50 dark:bg-white/5 text-slate-500 dark:text-slate-400 text-xs uppercase tracking-wider font-black">
                            <tr>
                                <th className="px-6 py-4">Username</th>
                                <th className="px-6 py-4">Role</th>
                                <th className="px-6 py-4">Modules</th>
                                <th className="px-6 py-4 text-right">Actions</th>
                            </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100 dark:divide-white/10">
                            {loading ? (
                                <tr><td colSpan={4} className="px-6 py-16 text-center text-slate-500">Loading members...</td></tr>
                            ) : members.length === 0 ? (
                                <tr><td colSpan={4} className="px-6 py-16 text-center text-slate-500">No members found.</td></tr>
                            ) : (
                                members.map((row) => (
                                    <tr key={row.membership_id} className="hover:bg-slate-50/60 dark:hover:bg-white/5 transition-colors">
                                        <td className="px-6 py-4">
                                            <p className="font-black text-slate-800 dark:text-white">{row.username}</p>
                                            {row.email && <p className="text-xs text-slate-400 mt-0.5">{row.email}</p>}
                                        </td>
                                        <td className="px-6 py-4">
                                            <span className={`text-xs px-2 py-1 rounded-full font-bold uppercase tracking-wide ${row.role === 'admin'
                                                ? 'bg-indigo-100 text-indigo-700 dark:bg-indigo-500/20 dark:text-indigo-300'
                                                : 'bg-slate-100 text-slate-600 dark:bg-white/10 dark:text-slate-300'
                                                }`}>
                                                {row.role}
                                            </span>
                                        </td>
                                        <td className="px-6 py-4">
                                            <div className="flex flex-wrap gap-1 max-w-[460px]">
                                                {(row.module_access || []).map((moduleKey) => (
                                                    <span key={moduleKey} className="text-[11px] px-2 py-1 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-100 font-semibold">
                                                        {moduleMap[moduleKey] || moduleKey}
                                                    </span>
                                                ))}
                                            </div>
                                        </td>
                                        <td className="px-6 py-4 text-right">
                                            <div className="inline-flex items-center gap-1">
                                                <button
                                                    onClick={() => { setEditMember(row); setModalOpen(true); }}
                                                    className="p-2 rounded-lg text-slate-400 hover:text-indigo-600 hover:bg-indigo-50 transition-colors"
                                                    title="Edit role / modules"
                                                >
                                                    <UserCog size={15} />
                                                </button>
                                                <button
                                                    onClick={() => handleDelete(row)}
                                                    disabled={row.user_id === user.id}
                                                    title={row.user_id === user.id ? "You can't remove yourself" : 'Remove'}
                                                    className="p-2 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition-colors disabled:opacity-30 disabled:hover:bg-transparent disabled:hover:text-slate-400"
                                                >
                                                    <Trash2 size={15} />
                                                </button>
                                            </div>
                                        </td>
                                    </tr>
                                ))
                            )}
                        </tbody>
                    </table>
                </div>
            </div>

            <MemberModal
                isOpen={modalOpen}
                onClose={() => { setModalOpen(false); setEditMember(null); }}
                onSave={handleSave}
                moduleOptions={moduleOptions}
                initial={editMember}
            />
        </Layout>
    );
};

export default AccessModule;
