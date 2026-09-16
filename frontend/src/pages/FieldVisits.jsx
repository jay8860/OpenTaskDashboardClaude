import React, { useState, useEffect } from 'react';
import Layout from '../components/Layout';
import { api } from '../services/api';
import { Plus, MapPin, Trash2, X, Save, ClipboardList, Map } from 'lucide-react';

const AddDraftModal = ({ isOpen, onClose, onAdd }) => {
    const [form, setForm] = useState({ title: '', village: '', focus_points: '' });
    const [loading, setLoading] = useState(false);
    if (!isOpen) return null;

    const submit = async (e) => {
        e.preventDefault();
        setLoading(true);
        try {
            await onAdd(form);
            setForm({ title: '', village: '', focus_points: '' });
            onClose();
        } catch (err) {
            alert(err.response?.data?.detail || 'Failed to create draft');
        } finally {
            setLoading(false);
        }
    };

    return (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50 backdrop-blur-sm">
            <div className="bg-white dark:bg-slate-800 rounded-2xl w-full max-w-lg shadow-2xl">
                <div className="p-6 border-b border-slate-100 dark:border-slate-700 flex justify-between items-center">
                    <h2 className="text-xl font-bold text-slate-800 dark:text-white">New Field Visit Draft</h2>
                    <button onClick={onClose} className="p-2 hover:bg-slate-100 dark:hover:bg-slate-700 rounded-full"><X size={20} /></button>
                </div>
                <form onSubmit={submit} className="p-6 space-y-4">
                    <input required value={form.title} onChange={e => setForm({ ...form, title: e.target.value })} placeholder="What needs checking? e.g. Anganwadi center inspection"
                        className="w-full px-4 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 dark:text-white" />
                    <input value={form.village} onChange={e => setForm({ ...form, village: e.target.value })} placeholder="Village / GP (optional)"
                        className="w-full px-4 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 dark:text-white" />
                    <textarea value={form.focus_points} onChange={e => setForm({ ...form, focus_points: e.target.value })} placeholder="What to inspect (optional)" rows={3}
                        className="w-full px-4 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 dark:text-white" />
                    <button type="submit" disabled={loading} className="w-full flex items-center justify-center gap-2 px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white rounded-xl font-medium">
                        <Save size={18} /> {loading ? 'Saving...' : 'Save Draft'}
                    </button>
                </form>
            </div>
        </div>
    );
};

const FieldVisits = () => {
    const [user] = useState(JSON.parse(localStorage.getItem('user')) || { role: 'viewer' });
    const [drafts, setDrafts] = useState([]);
    const [coverage, setCoverage] = useState(null);
    const [notes, setNotes] = useState({ note_text: '', home_base: '' });
    const [loading, setLoading] = useState(true);
    const [modalOpen, setModalOpen] = useState(false);
    const [savingNotes, setSavingNotes] = useState(false);

    const fetchAll = async () => {
        setLoading(true);
        try {
            const [draftsData, coverageData, notesData] = await Promise.all([
                api.getFieldVisitDrafts(),
                api.getFieldVisitCoverage().catch(() => null),
                api.getFieldVisitPlanningNotes().catch(() => ({ note_text: '', home_base: '' })),
            ]);
            setDrafts(draftsData);
            setCoverage(coverageData);
            setNotes(notesData);
        } catch (err) {
            console.error('Failed to load field visits', err);
        } finally {
            setLoading(false);
        }
    };

    useEffect(() => { fetchAll(); }, []);

    const remove = async (id) => {
        if (!confirm('Delete this draft?')) return;
        await api.deleteFieldVisitDraft(id);
        await fetchAll();
    };

    const saveNotes = async () => {
        setSavingNotes(true);
        try {
            await api.updateFieldVisitPlanningNotes(notes);
        } finally {
            setSavingNotes(false);
        }
    };

    return (
        <Layout user={user} onLogout={() => { localStorage.removeItem('user'); window.location.href = '/login'; }}>
            <div className="mb-8 flex flex-col md:flex-row md:items-end justify-between gap-4">
                <div>
                    <h1 className="text-3xl font-bold text-slate-800 dark:text-white mb-2">Field Visits</h1>
                    <p className="text-slate-500 dark:text-slate-400">Draft pool of places to visit, plus Gram Panchayat coverage.</p>
                </div>
                <button onClick={() => setModalOpen(true)} className="flex items-center gap-2 px-4 py-2 bg-indigo-600 text-white rounded-xl hover:bg-indigo-700 shadow-lg shadow-indigo-500/30 w-fit">
                    <Plus size={18} /> Add Draft
                </button>
            </div>

            {coverage && (
                <div className="mb-8 bg-white dark:bg-dark-card p-6 rounded-2xl border border-slate-200 dark:border-slate-700">
                    <h3 className="font-bold text-slate-800 dark:text-white mb-4 flex items-center gap-2"><Map size={18} /> Gram Panchayat Coverage — {coverage.district}</h3>
                    <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                        <div className="text-center p-3 bg-slate-50 dark:bg-slate-800/50 rounded-xl">
                            <p className="text-2xl font-bold text-slate-800 dark:text-white">{coverage.summary.total_gps}</p>
                            <p className="text-xs text-slate-500 uppercase">Total GPs</p>
                        </div>
                        <div className="text-center p-3 bg-emerald-50 dark:bg-emerald-900/20 rounded-xl">
                            <p className="text-2xl font-bold text-emerald-600">{coverage.summary.visited_gps}</p>
                            <p className="text-xs text-slate-500 uppercase">Visited</p>
                        </div>
                        <div className="text-center p-3 bg-amber-50 dark:bg-amber-900/20 rounded-xl">
                            <p className="text-2xl font-bold text-amber-600">{coverage.summary.never_visited_gps}</p>
                            <p className="text-xs text-slate-500 uppercase">Never Visited</p>
                        </div>
                        <div className="text-center p-3 bg-indigo-50 dark:bg-indigo-900/20 rounded-xl">
                            <p className="text-2xl font-bold text-indigo-600">{coverage.summary.coverage_pct}%</p>
                            <p className="text-xs text-slate-500 uppercase">Coverage</p>
                        </div>
                    </div>
                </div>
            )}

            <div className="mb-8 bg-white dark:bg-dark-card p-6 rounded-2xl border border-slate-200 dark:border-slate-700">
                <h3 className="font-bold text-slate-800 dark:text-white mb-3 flex items-center gap-2"><ClipboardList size={18} /> Planning Notepad</h3>
                <textarea
                    value={notes.note_text || ''}
                    onChange={e => setNotes({ ...notes, note_text: e.target.value })}
                    onBlur={saveNotes}
                    rows={4}
                    placeholder="Jot down places/themes to plan visits around — also editable by texting 'FV: <note>' to your Telegram bot."
                    className="w-full px-4 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 dark:text-white text-sm"
                />
                {savingNotes && <p className="text-xs text-slate-400 mt-1">Saving...</p>}
            </div>

            <h3 className="font-bold text-slate-800 dark:text-white mb-3">Draft Pool</h3>
            {loading ? (
                <div className="text-center py-12 text-slate-500">Loading...</div>
            ) : drafts.length === 0 ? (
                <div className="text-center py-12 bg-white dark:bg-dark-card rounded-2xl border border-slate-200 dark:border-slate-700 text-slate-500">
                    No drafts yet. Add one above.
                </div>
            ) : (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                    {drafts.map(d => (
                        <div key={d.id} className="bg-white dark:bg-dark-card p-4 rounded-xl border border-slate-200 dark:border-slate-700 flex items-start gap-3">
                            <div className="bg-indigo-50 dark:bg-indigo-900/30 p-2 rounded-lg text-indigo-600 shrink-0"><MapPin size={18} /></div>
                            <div className="flex-1 min-w-0">
                                <p className="font-semibold text-slate-800 dark:text-white">{d.title}</p>
                                {d.village && <p className="text-xs text-slate-500">{d.village}</p>}
                                <span className={`inline-block mt-1 text-xs font-bold px-2 py-0.5 rounded-full ${d.status === 'Planned' ? 'bg-indigo-50 text-indigo-600' : d.status === 'Done' ? 'bg-emerald-50 text-emerald-600' : 'bg-slate-100 text-slate-500'}`}>{d.status}</span>
                            </div>
                            <button onClick={() => remove(d.id)} className="p-2 text-slate-400 hover:text-red-600 hover:bg-red-50 dark:hover:bg-red-900/30 rounded-lg">
                                <Trash2 size={16} />
                            </button>
                        </div>
                    ))}
                </div>
            )}

            <AddDraftModal isOpen={modalOpen} onClose={() => setModalOpen(false)} onAdd={async (data) => { await api.createFieldVisitDraft(data); await fetchAll(); }} />
        </Layout>
    );
};

export default FieldVisits;
