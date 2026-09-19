import React, { useState } from 'react';
import { motion } from 'framer-motion';
import { Sparkles, Bot, Download, Loader2 } from 'lucide-react';
import Layout from '../components/Layout';
import { VISION_PARAGRAPHS, AI_TELEGRAM_HIGHLIGHT, GETTING_STARTED_STEPS, FEATURES } from '../utils/guideContent';

const Step = ({ n, children }) => (
    <li className="flex gap-3 items-start">
        <span className="shrink-0 w-6 h-6 rounded-full bg-indigo-600 text-white text-xs font-bold flex items-center justify-center mt-0.5">{n}</span>
        <span className="text-slate-600 dark:text-slate-300 text-sm leading-relaxed">{children}</span>
    </li>
);

const buildGuidePdf = async () => {
    const { default: jsPDF } = await import('jspdf');
    const doc = new jsPDF({ unit: 'pt', format: 'a4' });
    const pageWidth = doc.internal.pageSize.getWidth();
    const pageHeight = doc.internal.pageSize.getHeight();
    const margin = 56;
    const maxWidth = pageWidth - margin * 2;
    let y = margin;

    const ensureSpace = (needed) => {
        if (y + needed > pageHeight - margin) {
            doc.addPage();
            y = margin;
        }
    };

    const addHeading = (text, size = 16) => {
        ensureSpace(size + 14);
        doc.setFont('helvetica', 'bold');
        doc.setFontSize(size);
        doc.setTextColor(30, 27, 75);
        doc.text(text, margin, y);
        y += size + 10;
    };

    const addParagraph = (text, size = 10.5) => {
        doc.setFont('helvetica', 'normal');
        doc.setFontSize(size);
        doc.setTextColor(51, 65, 85);
        const lines = doc.splitTextToSize(text, maxWidth);
        lines.forEach((line) => {
            ensureSpace(size + 4);
            doc.text(line, margin, y);
            y += size + 4;
        });
        y += 6;
    };

    const addSteps = (steps) => {
        steps.forEach((step, i) => {
            doc.setFont('helvetica', 'bold');
            doc.setFontSize(10.5);
            doc.setTextColor(79, 70, 229);
            const prefix = `${i + 1}. `;
            doc.setFont('helvetica', 'normal');
            doc.setTextColor(51, 65, 85);
            const lines = doc.splitTextToSize(prefix + step, maxWidth - 10);
            lines.forEach((line) => {
                ensureSpace(15);
                doc.text(line, margin + 10, y);
                y += 15;
            });
        });
        y += 6;
    };

    // Cover
    doc.setFillColor(67, 56, 202);
    doc.rect(0, 0, pageWidth, 140, 'F');
    doc.setFont('helvetica', 'bold');
    doc.setFontSize(24);
    doc.setTextColor(255, 255, 255);
    doc.text('Task Monitoring Dashboard', margin, 70);
    doc.setFontSize(14);
    doc.setFont('helvetica', 'normal');
    doc.text('Getting Started Guide', margin, 96);
    y = 170;

    addHeading('Why This Platform Exists');
    VISION_PARAGRAPHS.forEach((p) => addParagraph(p));

    addHeading(AI_TELEGRAM_HIGHLIGHT.title);
    addParagraph(AI_TELEGRAM_HIGHLIGHT.body);

    addHeading('Getting Started');
    addSteps(GETTING_STARTED_STEPS);

    doc.addPage();
    y = margin;
    addHeading('What You Can Do Here', 18);

    FEATURES.forEach((feature) => {
        ensureSpace(40);
        addHeading(feature.title + (feature.adminOnly ? '  (Administrators)' : ''), 13);
        addParagraph(feature.blurb, 10);
        if (feature.steps?.length) addSteps(feature.steps);
    });

    doc.save('Task-Monitoring-Dashboard-Guide.pdf');
};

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
            <div className="max-w-3xl mx-auto space-y-6">
                <motion.div
                    initial={{ opacity: 0, y: 10 }}
                    animate={{ opacity: 1, y: 0 }}
                    className="glass-card rounded-3xl p-8"
                >
                    <div className="flex items-center gap-2 text-indigo-600 dark:text-indigo-400 font-bold text-xs uppercase tracking-widest mb-3">
                        <Sparkles size={14} /> Getting Started
                    </div>
                    <h1 className="text-3xl font-black text-slate-800 dark:text-white tracking-tight mb-4">
                        Why This Platform Exists
                    </h1>
                    <div className="space-y-4 text-slate-600 dark:text-slate-300 leading-relaxed text-sm">
                        {VISION_PARAGRAPHS.map((p) => <p key={p.slice(0, 20)}>{p}</p>)}
                    </div>
                </motion.div>

                <div className="glass-card rounded-3xl p-8 border-l-4 border-l-indigo-500">
                    <div className="flex items-center gap-3 mb-3">
                        <div className="w-10 h-10 rounded-xl bg-indigo-600 text-white flex items-center justify-center shrink-0">
                            <Bot size={20} />
                        </div>
                        <h2 className="text-lg font-black text-slate-800 dark:text-white">{AI_TELEGRAM_HIGHLIGHT.title}</h2>
                    </div>
                    <p className="text-sm text-slate-600 dark:text-slate-300 leading-relaxed">{AI_TELEGRAM_HIGHLIGHT.body}</p>
                </div>

                <div className="glass-card rounded-3xl p-6">
                    <h2 className="text-lg font-black text-slate-800 dark:text-white mb-4">Getting Started</h2>
                    <ul className="space-y-2.5">
                        {GETTING_STARTED_STEPS.map((s, i) => <Step key={i} n={i + 1}>{s}</Step>)}
                    </ul>
                </div>

                <div className="glass-card rounded-3xl p-8 text-center">
                    <h2 className="text-lg font-black text-slate-800 dark:text-white mb-2">The Full Feature Guide</h2>
                    <p className="text-sm text-slate-500 dark:text-slate-400 mb-5 max-w-md mx-auto">
                        A step-by-step walkthrough of every section — Tasks, Departments & Reviews, Field Visits,
                        Planner, Access Module, Integrations, and more — as a document you can keep, print, or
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
                </div>

                <div className="text-center">
                    <p className="text-sm text-slate-500 dark:text-slate-400">
                        Still stuck? Check the <strong>Audit Log</strong> for a record of recent changes, or contact
                        your organization's administrator.
                    </p>
                </div>
            </div>
        </Layout>
    );
};

export default Guide;
