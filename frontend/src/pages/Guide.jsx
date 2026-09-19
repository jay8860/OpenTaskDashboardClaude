import React, { useState } from 'react';
import { motion } from 'framer-motion';
import { Sparkles, Download, Loader2 } from 'lucide-react';
import Layout from '../components/Layout';
import { buildGuidePdf } from '../utils/guidePdf';

const Guide = () => {
    const [user] = useState(JSON.parse(localStorage.getItem('user')) || { role: 'viewer' });
    const [downloading, setDownloading] = useState(false);
    const handleLogout = () => {
        localStorage.removeItem('user');
        localStorage.removeItem('token');
        localStorage.removeItem('tenant_id');
        localStorage.removeItem('org_name');
        window.location.href = '/login';
    };

    const handleDownload = async () => {
        setDownloading(true);
        try {
            await buildGuidePdf();
        } finally {
            setDownloading(false);
        }
    };

    return (
        <Layout user={user} onLogout={handleLogout}>
            <div className="max-w-lg mx-auto">
                <motion.div
                    initial={{ opacity: 0, y: 10 }}
                    animate={{ opacity: 1, y: 0 }}
                    className="glass-card rounded-3xl p-10 text-center"
                >
                    <div className="w-14 h-14 rounded-2xl bg-indigo-600 text-white flex items-center justify-center mx-auto mb-5">
                        <Sparkles size={24} />
                    </div>
                    <h1 className="text-2xl font-black text-slate-800 dark:text-white tracking-tight mb-2">
                        Getting Started Guide
                    </h1>
                    <p className="text-sm text-slate-500 dark:text-slate-400 mb-6">
                        A short walkthrough of every section — Tasks, Departments &amp; Reviews, Field Visits,
                        Planner, Access Module, the Telegram bot, and more — as a PDF you can keep, print, or
                        share with your team.
                    </p>
                    <button
                        onClick={handleDownload}
                        disabled={downloading}
                        className="inline-flex items-center gap-2 px-6 py-3 bg-indigo-700 text-white font-bold rounded-2xl shadow-lg shadow-indigo-500/20 hover:bg-indigo-800 transition-colors disabled:opacity-60"
                    >
                        {downloading ? <Loader2 size={18} className="animate-spin" /> : <Download size={18} />}
                        {downloading ? 'Preparing PDF…' : 'Download Guide (PDF)'}
                    </button>
                </motion.div>
            </div>
        </Layout>
    );
};

export default Guide;
