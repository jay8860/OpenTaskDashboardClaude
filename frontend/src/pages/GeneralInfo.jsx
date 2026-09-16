import React, { useState, useEffect, useRef } from 'react';
import Layout from '../components/Layout';
import { api } from '../services/api';
import { Upload, FileText, Trash2, Sparkles, Link as LinkIcon, Save, Loader2 } from 'lucide-react';

const GeneralInfo = () => {
    const [user] = useState(JSON.parse(localStorage.getItem('user')) || { role: 'viewer' });
    const [profile, setProfile] = useState(null);
    const [documents, setDocuments] = useState([]);
    const [loading, setLoading] = useState(true);
    const [uploading, setUploading] = useState(false);
    const [analyzingId, setAnalyzingId] = useState(null);
    const [generating, setGenerating] = useState(false);
    const fileInputRef = useRef(null);

    const fetchAll = async () => {
        setLoading(true);
        try {
            const data = await api.getGeneralInfo();
            setProfile(data.profile);
            setDocuments(data.documents);
        } catch (err) {
            console.error('Failed to load general info', err);
        } finally {
            setLoading(false);
        }
    };

    useEffect(() => { fetchAll(); }, []);

    const saveProfile = async () => {
        await api.updateGeneralInfoProfile({
            district_name: profile.district_name,
            headline: profile.headline,
            overview_markdown: profile.overview_markdown,
            raw_notes: profile.raw_notes,
        });
    };

    const handleUpload = async (e) => {
        const file = e.target.files?.[0];
        if (!file) return;
        setUploading(true);
        try {
            const formData = new FormData();
            formData.append('file', file);
            await api.uploadGeneralInfoDocument(formData);
            await fetchAll();
        } catch (err) {
            alert(err.response?.data?.detail || 'Upload failed');
        } finally {
            setUploading(false);
            if (fileInputRef.current) fileInputRef.current.value = '';
        }
    };

    const analyzeDoc = async (docId) => {
        setAnalyzingId(docId);
        try {
            await api.analyzeGeneralInfoDocument(docId, { mode: 'default' });
            await fetchAll();
        } catch (err) {
            alert(err.response?.data?.detail || 'Analysis failed');
        } finally {
            setAnalyzingId(null);
        }
    };

    const removeDoc = async (docId) => {
        if (!confirm('Delete this document?')) return;
        await api.deleteGeneralInfoDocument(docId);
        await fetchAll();
    };

    const generateBrief = async () => {
        setGenerating(true);
        try {
            await api.generateGeneralInfoBrief({});
            await fetchAll();
        } catch (err) {
            alert(err.response?.data?.detail || 'Brief generation failed — add notes or analyze a document first.');
        } finally {
            setGenerating(false);
        }
    };

    if (loading || !profile) {
        return <Layout user={user} onLogout={() => { localStorage.removeItem('user'); window.location.href = '/login'; }}><div className="text-center py-12 text-slate-500">Loading...</div></Layout>;
    }

    return (
        <Layout user={user} onLogout={() => { localStorage.removeItem('user'); window.location.href = '/login'; }}>
            <div className="mb-8">
                <h1 className="text-3xl font-bold text-slate-800 dark:text-white mb-2">General Info</h1>
                <p className="text-slate-500 dark:text-slate-400">A district briefing page and a shared library of reference documents/maps.</p>
            </div>

            <div className="bg-white dark:bg-dark-card p-6 rounded-2xl border border-slate-200 dark:border-slate-700 mb-8">
                <div className="flex items-center justify-between mb-4">
                    <input
                        value={profile.headline || ''}
                        onChange={e => setProfile({ ...profile, headline: e.target.value })}
                        onBlur={saveProfile}
                        placeholder="Headline"
                        className="text-xl font-bold text-slate-800 dark:text-white bg-transparent border-b border-transparent hover:border-slate-200 focus:border-indigo-500 outline-none flex-1"
                    />
                    <button onClick={generateBrief} disabled={generating} className="ml-4 flex items-center gap-2 px-4 py-2 bg-indigo-600 text-white rounded-xl hover:bg-indigo-700 disabled:opacity-50 shrink-0">
                        {generating ? <Loader2 size={16} className="animate-spin" /> : <Sparkles size={16} />} Generate Brief
                    </button>
                </div>
                <textarea
                    value={profile.overview_markdown || ''}
                    onChange={e => setProfile({ ...profile, overview_markdown: e.target.value })}
                    onBlur={saveProfile}
                    rows={6}
                    placeholder="Overview (Markdown supported) — or click Generate Brief once you've added notes/analyzed a document below."
                    className="w-full px-4 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-slate-50 dark:bg-slate-800 dark:text-white text-sm font-mono"
                />
                <textarea
                    value={profile.raw_notes || ''}
                    onChange={e => setProfile({ ...profile, raw_notes: e.target.value })}
                    onBlur={saveProfile}
                    rows={3}
                    placeholder="Raw notes (used as source material for Generate Brief)"
                    className="w-full mt-3 px-4 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 dark:text-white text-sm"
                />
            </div>

            <div className="flex items-center justify-between mb-3">
                <h3 className="font-bold text-slate-800 dark:text-white">Reference Documents & Maps</h3>
                <label className="flex items-center gap-2 px-4 py-2 bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-200 rounded-xl hover:bg-slate-200 dark:hover:bg-slate-700 cursor-pointer">
                    <Upload size={16} /> {uploading ? 'Uploading...' : 'Upload Document'}
                    <input ref={fileInputRef} type="file" className="hidden" onChange={handleUpload} disabled={uploading} />
                </label>
            </div>

            {documents.length === 0 ? (
                <div className="text-center py-12 bg-white dark:bg-dark-card rounded-2xl border border-slate-200 dark:border-slate-700 text-slate-500">
                    No documents yet. Upload a PDF, Word doc, or image to build your reference library.
                </div>
            ) : (
                <div className="space-y-3">
                    {documents.map(doc => (
                        <div key={doc.id} className="bg-white dark:bg-dark-card p-4 rounded-xl border border-slate-200 dark:border-slate-700">
                            <div className="flex items-start gap-3">
                                <div className="bg-indigo-50 dark:bg-indigo-900/30 p-2 rounded-lg text-indigo-600 shrink-0">
                                    {doc.external_url ? <LinkIcon size={18} /> : <FileText size={18} />}
                                </div>
                                <div className="flex-1 min-w-0">
                                    <p className="font-semibold text-slate-800 dark:text-white truncate">{doc.title}</p>
                                    <span className="text-xs text-slate-500">{doc.category}{doc.is_map ? ' · map' : ''} · {doc.analysis_status}</span>
                                </div>
                                {!doc.external_url && doc.analysis_status !== 'Completed' && (
                                    <button onClick={() => analyzeDoc(doc.id)} disabled={analyzingId === doc.id} className="flex items-center gap-1 px-3 py-1.5 text-sm bg-indigo-50 dark:bg-indigo-900/30 text-indigo-600 rounded-lg hover:bg-indigo-100">
                                        {analyzingId === doc.id ? <Loader2 size={14} className="animate-spin" /> : <Sparkles size={14} />} Analyze
                                    </button>
                                )}
                                <button onClick={() => removeDoc(doc.id)} className="p-2 text-slate-400 hover:text-red-600 hover:bg-red-50 dark:hover:bg-red-900/30 rounded-lg">
                                    <Trash2 size={16} />
                                </button>
                            </div>
                            {doc.analysis_output && (
                                <div className="mt-3 p-3 bg-slate-50 dark:bg-slate-800/50 rounded-lg text-xs text-slate-600 dark:text-slate-300 whitespace-pre-wrap max-h-40 overflow-y-auto">
                                    {doc.analysis_output}
                                </div>
                            )}
                        </div>
                    ))}
                </div>
            )}
        </Layout>
    );
};

export default GeneralInfo;
