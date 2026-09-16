import React, { useState, useEffect } from 'react';
import { motion } from 'framer-motion';
import { Bot, Sparkles, CheckCircle2, ExternalLink, Loader2, ShieldCheck, AlertTriangle, Download } from 'lucide-react';
import { api } from '../services/api';
import Layout from '../components/Layout';

const Field = ({ label, hint, children }) => (
    <div className="mb-6">
        <label className="block font-bold text-slate-800 dark:text-white mb-1">{label}</label>
        {hint && <p className="text-sm text-slate-500 dark:text-slate-400 mb-3">{hint}</p>}
        {children}
    </div>
);

const Step = ({ n, children }) => (
    <li className="flex gap-3 items-start">
        <span className="shrink-0 w-6 h-6 rounded-full bg-indigo-600 text-white text-xs font-bold flex items-center justify-center mt-0.5">{n}</span>
        <span className="text-slate-600 dark:text-slate-300">{children}</span>
    </li>
);

const Integrations = () => {
    const [user] = useState(JSON.parse(localStorage.getItem('user')) || { role: 'viewer' });
    const [data, setData] = useState(null);
    const [loading, setLoading] = useState(true);
    const [saving, setSaving] = useState(false);
    const [message, setMessage] = useState(null);
    const [geminiInput, setGeminiInput] = useState('');
    const [telegramInput, setTelegramInput] = useState('');
    const [backingUp, setBackingUp] = useState(false);

    const handleLogout = () => {
        localStorage.removeItem('user');
        window.location.href = '/login';
    };

    const downloadBackup = async () => {
        setBackingUp(true);
        try {
            const blob = await api.exportBackup();
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = `backup_${new Date().toISOString().slice(0, 10)}.json`;
            document.body.appendChild(a);
            a.click();
            a.remove();
            URL.revokeObjectURL(url);
        } catch (err) {
            alert(err.response?.data?.detail || 'Backup export failed.');
        } finally {
            setBackingUp(false);
        }
    };

    const load = async () => {
        setLoading(true);
        try {
            const res = await api.getIntegrations();
            setData(res);
        } catch (err) {
            setMessage({ type: 'error', text: err.response?.data?.detail || 'Only an organization admin can view this page.' });
        } finally {
            setLoading(false);
        }
    };

    useEffect(() => { load(); }, []);

    const saveGemini = async () => {
        setSaving(true);
        setMessage(null);
        try {
            await api.updateIntegrations({ gemini_api_key: geminiInput });
            setGeminiInput('');
            setMessage({ type: 'success', text: 'Gemini API key saved.' });
            await load();
        } catch (err) {
            setMessage({ type: 'error', text: err.response?.data?.detail || 'Failed to save Gemini key.' });
        } finally {
            setSaving(false);
        }
    };

    const verifyGemini = async () => {
        setSaving(true);
        setMessage(null);
        try {
            await api.verifyGemini();
            setMessage({ type: 'success', text: 'Gemini key verified — it works.' });
        } catch (err) {
            setMessage({ type: 'error', text: err.response?.data?.detail || 'Gemini key verification failed.' });
        } finally {
            setSaving(false);
        }
    };

    const saveTelegram = async () => {
        setSaving(true);
        setMessage(null);
        try {
            const res = await api.updateIntegrations({ telegram_bot_token: telegramInput });
            setTelegramInput('');
            if (res.telegram_webhook_registration && res.telegram_webhook_registration.ok === false) {
                setMessage({ type: 'error', text: `Bot token saved, but Telegram couldn't connect the webhook: ${res.telegram_webhook_registration.description || 'unknown error'}` });
            } else {
                setMessage({ type: 'success', text: 'Telegram bot connected — try sending it a message now.' });
            }
            await load();
        } catch (err) {
            setMessage({ type: 'error', text: err.response?.data?.detail || 'Failed to save Telegram token.' });
        } finally {
            setSaving(false);
        }
    };

    const clearGemini = async () => { setSaving(true); try { await api.updateIntegrations({ gemini_api_key: '' }); await load(); } finally { setSaving(false); } };
    const clearTelegram = async () => { setSaving(true); try { await api.updateIntegrations({ telegram_bot_token: '' }); await load(); } finally { setSaving(false); } };

    if (loading) {
        return (
            <Layout user={user} onLogout={handleLogout}>
                <div className="p-8 flex items-center justify-center min-h-[50vh]"><Loader2 className="animate-spin text-indigo-600" size={32} /></div>
            </Layout>
        );
    }

    return (
        <Layout user={user} onLogout={handleLogout}>
        <div className="p-4 md:p-8 max-w-4xl mx-auto min-h-screen">
            <div className="mb-8">
                <h1 className="text-3xl md:text-4xl font-extrabold text-slate-900 dark:text-white mb-2">Integrations</h1>
                <p className="text-slate-500 dark:text-slate-400 text-base md:text-lg">
                    Connect your own Telegram bot and Gemini AI key. These belong to your organization only —
                    no one else on this platform can see or use them, and you never need access to the server
                    that hosts this app.
                </p>
            </div>

            {message && (
                <div className={`mb-6 p-4 rounded-xl flex items-start gap-3 ${message.type === 'error' ? 'bg-red-50 dark:bg-red-900/20 text-red-700 dark:text-red-300' : 'bg-emerald-50 dark:bg-emerald-900/20 text-emerald-700 dark:text-emerald-300'}`}>
                    {message.type === 'error' ? <AlertTriangle size={20} className="shrink-0 mt-0.5" /> : <CheckCircle2 size={20} className="shrink-0 mt-0.5" />}
                    <span>{message.text}</span>
                </div>
            )}

            {/* Gemini */}
            <motion.div layout className="bg-white dark:bg-dark-card p-6 md:p-8 rounded-3xl border border-slate-100 dark:border-slate-800 shadow-sm mb-8">
                <div className="flex items-center gap-3 mb-4">
                    <div className="bg-indigo-50 dark:bg-indigo-900/30 p-3 rounded-2xl text-indigo-600"><Sparkles size={24} /></div>
                    <div>
                        <h2 className="text-xl font-bold text-slate-900 dark:text-white">Gemini AI Key</h2>
                        <p className="text-sm text-slate-500 dark:text-slate-400">Powers the Executive Summary and document analysis for your tasks and departments.</p>
                    </div>
                    {data?.gemini_configured && (
                        <span className="ml-auto flex items-center gap-1 text-emerald-600 text-sm font-bold bg-emerald-50 dark:bg-emerald-900/30 px-3 py-1 rounded-full">
                            <CheckCircle2 size={14} /> Connected
                        </span>
                    )}
                </div>

                <ol className="space-y-3 mb-6 bg-slate-50 dark:bg-slate-800/50 p-5 rounded-2xl">
                    <Step n={1}>
                        Go to <a className="text-indigo-600 font-semibold inline-flex items-center gap-1" href="https://aistudio.google.com/app/apikey" target="_blank" rel="noreferrer">
                            aistudio.google.com/app/apikey <ExternalLink size={14} />
                        </a> and sign in with any Google account. It's free.
                    </Step>
                    <Step n={2}>Click <strong>Create API key</strong> and choose or create a Google Cloud project (the default is fine).</Step>
                    <Step n={3}>Copy the key it gives you (starts with <code>AIza...</code>).</Step>
                    <Step n={4}>Paste it below and click Save.</Step>
                </ol>

                {data?.gemini_configured ? (
                    <div className="flex items-center gap-3 mb-4">
                        <span className="text-slate-600 dark:text-slate-300">Current key: <code className="bg-slate-100 dark:bg-slate-800 px-2 py-1 rounded">{data.gemini_key_masked}</code></span>
                    </div>
                ) : data?.gemini_platform_default_available ? (
                    <p className="text-sm text-amber-600 dark:text-amber-400 mb-4">No key set for your org yet — using the platform's shared default key for now. Add your own for reliable, unlimited use.</p>
                ) : (
                    <p className="text-sm text-slate-500 dark:text-slate-400 mb-4">No key configured. AI features are disabled until you add one.</p>
                )}

                <Field label="Gemini API Key">
                    <div className="flex flex-col sm:flex-row gap-3">
                        <input
                            type="password"
                            value={geminiInput}
                            onChange={(e) => setGeminiInput(e.target.value)}
                            placeholder="AIza..."
                            className="flex-1 px-4 py-3 rounded-xl border border-slate-200 dark:border-slate-700 dark:bg-slate-800 dark:text-white focus:ring-2 focus:ring-indigo-500 outline-none"
                        />
                        <button onClick={saveGemini} disabled={saving || !geminiInput.trim()} className="px-6 py-3 bg-indigo-600 text-white rounded-xl font-bold hover:bg-indigo-700 disabled:opacity-50">
                            Save
                        </button>
                    </div>
                </Field>

                <div className="flex gap-3">
                    <button onClick={verifyGemini} disabled={saving} className="text-sm font-semibold text-indigo-600 hover:underline flex items-center gap-1">
                        <ShieldCheck size={16} /> Verify key works
                    </button>
                    {data?.gemini_configured && (
                        <button onClick={clearGemini} disabled={saving} className="text-sm font-semibold text-red-500 hover:underline">Remove key</button>
                    )}
                </div>
            </motion.div>

            {/* Telegram */}
            <motion.div layout className="bg-white dark:bg-dark-card p-6 md:p-8 rounded-3xl border border-slate-100 dark:border-slate-800 shadow-sm">
                <div className="flex items-center gap-3 mb-4">
                    <div className="bg-sky-50 dark:bg-sky-900/30 p-3 rounded-2xl text-sky-600"><Bot size={24} /></div>
                    <div>
                        <h2 className="text-xl font-bold text-slate-900 dark:text-white">Telegram Bot</h2>
                        <p className="text-sm text-slate-500 dark:text-slate-400">Create tasks by texting or sending a photo to your own bot — no app switching.</p>
                    </div>
                    {data?.telegram_configured && (
                        <span className="ml-auto flex items-center gap-1 text-emerald-600 text-sm font-bold bg-emerald-50 dark:bg-emerald-900/30 px-3 py-1 rounded-full">
                            <CheckCircle2 size={14} /> Connected
                        </span>
                    )}
                </div>

                {!data?.gemini_configured && !data?.gemini_platform_default_available && (
                    <div className="mb-4 p-3 rounded-xl bg-amber-50 dark:bg-amber-900/20 text-amber-700 dark:text-amber-300 text-sm">
                        Add a Gemini key above first — the bot uses it to understand your messages.
                    </div>
                )}

                <ol className="space-y-3 mb-6 bg-slate-50 dark:bg-slate-800/50 p-5 rounded-2xl">
                    <Step n={1}>Open Telegram and search for <strong>@BotFather</strong> (the official bot that creates other bots).</Step>
                    <Step n={2}>Send it <code>/newbot</code> and follow the prompts — give it any name and a username ending in "bot".</Step>
                    <Step n={3}>BotFather replies with a token that looks like <code>123456789:AAExample-Token</code>. Copy the whole thing.</Step>
                    <Step n={4}>Paste it below and click Save — this page will automatically connect it, no server access needed.</Step>
                    <Step n={5}>Open a chat with your new bot in Telegram and try: <em>"Fix the borewell in Ward 5, assign to PHE, urgent"</em>.</Step>
                </ol>

                {data?.telegram_configured && (
                    <p className="text-slate-600 dark:text-slate-300 mb-4">
                        Connected bot: <strong>@{data.telegram_bot_username}</strong>
                    </p>
                )}

                <Field label="Telegram Bot Token">
                    <div className="flex flex-col sm:flex-row gap-3">
                        <input
                            type="password"
                            value={telegramInput}
                            onChange={(e) => setTelegramInput(e.target.value)}
                            placeholder="123456789:AA..."
                            className="flex-1 px-4 py-3 rounded-xl border border-slate-200 dark:border-slate-700 dark:bg-slate-800 dark:text-white focus:ring-2 focus:ring-sky-500 outline-none"
                        />
                        <button onClick={saveTelegram} disabled={saving || !telegramInput.trim()} className="px-6 py-3 bg-sky-600 text-white rounded-xl font-bold hover:bg-sky-700 disabled:opacity-50">
                            Save & Connect
                        </button>
                    </div>
                </Field>

                {data?.telegram_configured && (
                    <button onClick={clearTelegram} disabled={saving} className="text-sm font-semibold text-red-500 hover:underline">Disconnect bot</button>
                )}

                <div className="mt-6 pt-6 border-t border-slate-100 dark:border-slate-800 text-sm text-slate-500 dark:text-slate-400 space-y-1">
                    <p><strong>What the bot understands:</strong> text, a photo, or a voice note to create a task (English or Hindi); <code>check &lt;name&gt;</code> to list someone's pending tasks; <code>complete &lt;task number&gt;</code> to close one; replying to one of its own confirmations to edit or delete that task; <code>New event - ...</code> / <code>Delete event - ...</code> to manage Planner meetings; and PDF/Word/Excel files with a caption, which get attached to the task it creates.</p>
                </div>
            </motion.div>

            <motion.div layout className="bg-white dark:bg-dark-card p-6 md:p-8 rounded-3xl border border-slate-100 dark:border-slate-800 shadow-sm mt-8">
                <div className="flex items-center gap-3 mb-2">
                    <div className="bg-slate-100 dark:bg-slate-800 p-3 rounded-2xl text-slate-600 dark:text-slate-300"><Download size={24} /></div>
                    <div>
                        <h2 className="text-xl font-bold text-slate-900 dark:text-white">Backup</h2>
                        <p className="text-sm text-slate-500 dark:text-slate-400">Download a full JSON export of your organization's data.</p>
                    </div>
                </div>
                <button onClick={downloadBackup} disabled={backingUp} className="mt-4 flex items-center gap-2 px-5 py-2.5 bg-slate-800 dark:bg-slate-700 text-white rounded-xl font-semibold hover:bg-slate-900 disabled:opacity-50">
                    {backingUp ? <Loader2 size={16} className="animate-spin" /> : <Download size={16} />} Download Backup (.json)
                </button>
            </motion.div>
        </div>
        </Layout>
    );
};

export default Integrations;
