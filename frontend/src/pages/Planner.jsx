import React, { useState, useEffect } from 'react';
import Layout from '../components/Layout';
import { api } from '../services/api';
import { Plus, Trash2, Clock, MapPin, X, Save, Link as LinkIcon } from 'lucide-react';

const emptyForm = { title: '', date: '', time_slot: '10:00', duration_minutes: 60, venue: '', attendees: '', description: '' };

const AddEventModal = ({ isOpen, onClose, onAdd }) => {
    const [form, setForm] = useState(emptyForm);
    const [loading, setLoading] = useState(false);
    if (!isOpen) return null;

    const submit = async (e) => {
        e.preventDefault();
        setLoading(true);
        try {
            await onAdd(form);
            setForm(emptyForm);
            onClose();
        } catch (err) {
            alert(err.response?.data?.detail || 'Failed to create event');
        } finally {
            setLoading(false);
        }
    };

    return (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50 backdrop-blur-sm">
            <div className="bg-white dark:bg-slate-800 rounded-2xl w-full max-w-lg shadow-2xl">
                <div className="p-6 border-b border-slate-100 dark:border-slate-700 flex justify-between items-center">
                    <h2 className="text-xl font-bold text-slate-800 dark:text-white">New Event</h2>
                    <button onClick={onClose} className="p-2 hover:bg-slate-100 dark:hover:bg-slate-700 rounded-full"><X size={20} /></button>
                </div>
                <form onSubmit={submit} className="p-6 space-y-4">
                    <input required value={form.title} onChange={e => setForm({ ...form, title: e.target.value })} placeholder="Title"
                        className="w-full px-4 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 dark:text-white" />
                    <div className="grid grid-cols-2 gap-3">
                        <input required type="date" value={form.date} onChange={e => setForm({ ...form, date: e.target.value })}
                            className="px-4 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 dark:text-white" />
                        <input required type="time" value={form.time_slot} onChange={e => setForm({ ...form, time_slot: e.target.value })}
                            className="px-4 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 dark:text-white" />
                    </div>
                    <input type="number" min="15" step="15" value={form.duration_minutes} onChange={e => setForm({ ...form, duration_minutes: parseInt(e.target.value) || 60 })}
                        placeholder="Duration (minutes)" className="w-full px-4 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 dark:text-white" />
                    <input value={form.venue} onChange={e => setForm({ ...form, venue: e.target.value })} placeholder="Venue (optional)"
                        className="w-full px-4 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 dark:text-white" />
                    <input value={form.attendees} onChange={e => setForm({ ...form, attendees: e.target.value })} placeholder="Attendees (optional)"
                        className="w-full px-4 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 dark:text-white" />
                    <button type="submit" disabled={loading} className="w-full flex items-center justify-center gap-2 px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white rounded-xl font-medium">
                        <Save size={18} /> {loading ? 'Saving...' : 'Save Event'}
                    </button>
                </form>
            </div>
        </div>
    );
};

const Planner = () => {
    const [user] = useState(JSON.parse(localStorage.getItem('user')) || { role: 'viewer' });
    const [events, setEvents] = useState([]);
    const [loading, setLoading] = useState(true);
    const [modalOpen, setModalOpen] = useState(false);
    const [icsInfo, setIcsInfo] = useState(null);

    const tenantId = localStorage.getItem('tenant_id');

    const fetchEvents = async () => {
        setLoading(true);
        try {
            const today = new Date();
            const start = new Date(today); start.setDate(start.getDate() - 7);
            const end = new Date(today); end.setDate(end.getDate() + 60);
            const fmt = (d) => d.toISOString().slice(0, 10);
            const data = await api.getPlannerEvents(fmt(start), fmt(end));
            setEvents(data);
        } catch (err) {
            console.error('Failed to load planner events', err);
        } finally {
            setLoading(false);
        }
    };

    const fetchIcs = async () => {
        try {
            const settings = await api.getPlannerSettings();
            setIcsInfo({ url: api.getPlannerIcsUrl(tenantId, settings.outbound_ics_token) });
        } catch (err) { /* non-fatal */ }
    };

    useEffect(() => { fetchEvents(); fetchIcs(); }, []);

    const remove = async (id) => {
        if (!confirm('Delete this event?')) return;
        try {
            await api.deletePlannerEvent(id);
            await fetchEvents();
        } catch (err) {
            alert(err.response?.data?.detail || 'Failed to delete event');
        }
    };

    const copyIcs = () => {
        if (!icsInfo) return;
        navigator.clipboard?.writeText(window.location.origin + icsInfo.url);
        alert('Calendar subscription link copied — paste it into Apple/Google Calendar "Add by URL".');
    };

    const grouped = events.reduce((acc, ev) => {
        (acc[ev.date] = acc[ev.date] || []).push(ev);
        return acc;
    }, {});
    const dates = Object.keys(grouped).sort();

    return (
        <Layout user={user} onLogout={() => { localStorage.removeItem('user'); window.location.href = '/login'; }}>
            <div className="mb-8 flex flex-col md:flex-row md:items-end justify-between gap-4">
                <div>
                    <h1 className="text-3xl font-bold text-slate-800 dark:text-white mb-2">Planner</h1>
                    <p className="text-slate-500 dark:text-slate-400">Weekly meetings and events — also available as a calendar subscription.</p>
                </div>
                <div className="flex gap-3">
                    {icsInfo && (
                        <button onClick={copyIcs} className="flex items-center gap-2 px-4 py-2 bg-white dark:bg-dark-card border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 rounded-xl hover:bg-slate-50 dark:hover:bg-slate-800">
                            <LinkIcon size={16} /> Copy calendar link
                        </button>
                    )}
                    <button onClick={() => setModalOpen(true)} className="flex items-center gap-2 px-4 py-2 bg-indigo-600 text-white rounded-xl hover:bg-indigo-700 shadow-lg shadow-indigo-500/30">
                        <Plus size={18} /> New Event
                    </button>
                </div>
            </div>

            {loading ? (
                <div className="text-center py-12 text-slate-500">Loading events...</div>
            ) : dates.length === 0 ? (
                <div className="text-center py-12 bg-white dark:bg-dark-card rounded-2xl border border-slate-200 dark:border-slate-700 text-slate-500">
                    No events scheduled. Add one above, or tell your Telegram bot: "New event - meeting tomorrow at 5pm".
                </div>
            ) : (
                <div className="space-y-6">
                    {dates.map(dateStr => (
                        <div key={dateStr}>
                            <h3 className="text-sm font-bold text-slate-400 uppercase tracking-wider mb-2">
                                {new Date(dateStr).toLocaleDateString(undefined, { weekday: 'long', month: 'short', day: 'numeric' })}
                            </h3>
                            <div className="space-y-2">
                                {grouped[dateStr].map(ev => (
                                    <div key={ev.id} className="flex items-center gap-4 bg-white dark:bg-dark-card p-4 rounded-xl border border-slate-200 dark:border-slate-700">
                                        <div className="w-16 shrink-0 text-sm font-bold text-indigo-600 flex items-center gap-1">
                                            <Clock size={14} /> {ev.time_slot}
                                        </div>
                                        <div className="flex-1 min-w-0">
                                            <p className="font-semibold text-slate-800 dark:text-white truncate">{ev.title}</p>
                                            {ev.venue && <p className="text-xs text-slate-500 flex items-center gap-1"><MapPin size={12} /> {ev.venue}</p>}
                                        </div>
                                        <span className={`text-xs font-bold px-2 py-1 rounded-full ${ev.status === 'Confirmed' ? 'bg-emerald-50 text-emerald-600' : ev.status === 'Cancelled' ? 'bg-red-50 text-red-600' : 'bg-amber-50 text-amber-600'}`}>{ev.status}</span>
                                        {!ev.is_locked && (
                                            <button onClick={() => remove(ev.id)} className="p-2 text-slate-400 hover:text-red-600 hover:bg-red-50 dark:hover:bg-red-900/30 rounded-lg">
                                                <Trash2 size={16} />
                                            </button>
                                        )}
                                    </div>
                                ))}
                            </div>
                        </div>
                    ))}
                </div>
            )}

            <AddEventModal isOpen={modalOpen} onClose={() => setModalOpen(false)} onAdd={async (data) => { await api.createPlannerEvent(data); await fetchEvents(); }} />
        </Layout>
    );
};

export default Planner;
