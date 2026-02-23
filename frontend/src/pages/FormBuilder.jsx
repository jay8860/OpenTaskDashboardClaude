import React, { useState, useEffect } from 'react';
import Layout from '../components/Layout';
import { Plus, Trash2, Save, GripVertical } from 'lucide-react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { api } from '../services/api';

const FormBuilder = () => {
    const [schema, setSchema] = useState([]);
    const [loading, setLoading] = useState(true);
    const [saving, setSaving] = useState(false);
    const [message, setMessage] = useState(null);

    const [searchParams] = useSearchParams();
    const adminTenantId = searchParams.get('tenantId');
    const tenantId = adminTenantId || localStorage.getItem('tenant_id');

    // Fetch Schema
    useEffect(() => {
        const fetchSchema = async () => {
            try {
                const data = await api.getSchema(tenantId);
                setSchema(data.schema || []);
            } catch (error) {
                console.error("Error fetching schema:", error);
            } finally {
                setLoading(false);
            }
        };
        if (tenantId) {
            fetchSchema();
        } else {
            setLoading(false);
        }
    }, [tenantId]);

    // Add Field
    const addField = () => {
        const newField = {
            id: 'field_' + Date.now(),
            label: 'New Field',
            key: 'field_' + Date.now(),
            type: 'text',
            options: []
        };
        setSchema([...schema, newField]);
    };

    // Remove Field
    const removeField = (index) => {
        const newSchema = [...schema];
        newSchema.splice(index, 1);
        setSchema(newSchema);
    };

    // Update Field
    const updateField = (index, key, value) => {
        const newSchema = [...schema];
        newSchema[index][key] = value;
        if (key === 'label') {
            newSchema[index]['key'] = value.toLowerCase().replace(/[^a-z0-9]/g, '_');
        }
        setSchema(newSchema);
    };

    // Save Schema — sends { form_schema: [...] } to match backend
    const saveSchema = async () => {
        setSaving(true);
        setMessage(null);
        try {
            await api.put(`/api/saas/organization/${tenantId}/schema`, { form_schema: schema });
            setMessage({ type: 'success', text: 'Form Schema Saved Successfully!' });
        } catch (error) {
            setMessage({ type: 'error', text: 'Error saving schema: ' + (error.response?.data?.detail || error.message) });
        } finally {
            setSaving(false);
        }
    };

    const [user] = useState(JSON.parse(localStorage.getItem('user')) || { role: 'viewer' });

    const handleLogout = () => {
        localStorage.removeItem('user');
        window.location.href = '/login';
    };

    if (loading) return <div className="p-8">Loading...</div>;

    if (!tenantId) {
        return (
            <Layout user={user} onLogout={handleLogout}>
                <div className="p-8 text-center text-slate-500">
                    <h2 className="text-xl font-bold mb-2">No Organization Selected</h2>
                    <p>Please go to <b>User Management</b> and click the "Eye" icon on an organization to configure its form.</p>
                </div>
            </Layout>
        );
    }

    return (
        <Layout user={user} onLogout={handleLogout}>
            <div className="max-w-4xl mx-auto">
                <div className="flex justify-between items-center mb-8">
                    <div>
                        <h1 className="text-2xl font-bold text-slate-800 dark:text-white">Form Builder</h1>
                        <p className="text-slate-500 dark:text-slate-400">Define custom columns for your tasks.</p>
                    </div>
                    <button
                        onClick={saveSchema}
                        disabled={saving}
                        className="flex items-center gap-2 px-4 py-2 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 disabled:opacity-50"
                    >
                        <Save size={18} />
                        {saving ? 'Saving...' : 'Save Configuration'}
                    </button>
                </div>

                {message && (
                    <div className={`p-4 mb-6 rounded-lg ${message.type === 'success' ? 'bg-green-50 text-green-700' : 'bg-red-50 text-red-700'}`}>
                        {message.text}
                    </div>
                )}

                <div className="space-y-4">
                    {schema.map((field, index) => (
                        <div key={field.id} className="p-4 bg-white dark:bg-slate-800 rounded-xl border border-slate-200 dark:border-slate-700 shadow-sm flex gap-4 items-start group">
                            <div className="mt-3 text-slate-400 cursor-move">
                                <GripVertical size={20} />
                            </div>

                            <div className="flex-1 grid grid-cols-1 md:grid-cols-2 gap-4">
                                <div>
                                    <label className="block text-sm font-medium text-slate-700 dark:text-slate-300 mb-1">Label</label>
                                    <input
                                        type="text"
                                        value={field.label}
                                        onChange={(e) => updateField(index, 'label', e.target.value)}
                                        className="w-full px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-600 dark:bg-slate-700 dark:text-white"
                                        placeholder="e.g. Beneficiary Name"
                                    />
                                </div>

                                <div>
                                    <label className="block text-sm font-medium text-slate-700 dark:text-slate-300 mb-1">Type</label>
                                    <select
                                        value={field.type}
                                        onChange={(e) => updateField(index, 'type', e.target.value)}
                                        className="w-full px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-600 dark:bg-slate-700 dark:text-white"
                                    >
                                        <option value="text">Text</option>
                                        <option value="number">Number</option>
                                        <option value="date">Date</option>
                                        <option value="textarea">Long Text</option>
                                        <option value="select">Dropdown</option>
                                    </select>
                                </div>

                                {field.type === 'select' && (
                                    <div className="md:col-span-2">
                                        <label className="block text-sm font-medium text-slate-700 dark:text-slate-300 mb-1">Options (comma separated)</label>
                                        <input
                                            type="text"
                                            value={field.options ? field.options.join(', ') : ''}
                                            onChange={(e) => updateField(index, 'options', e.target.value.split(',').map(s => s.trim()))}
                                            className="w-full px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-600 dark:bg-slate-700 dark:text-white"
                                            placeholder="Option A, Option B"
                                        />
                                    </div>
                                )}
                            </div>

                            <button
                                onClick={() => removeField(index)}
                                className="mt-2 p-2 text-slate-400 hover:text-red-500 hover:bg-red-50 dark:hover:bg-red-900/20 rounded-lg transition-colors"
                            >
                                <Trash2 size={20} />
                            </button>
                        </div>
                    ))}
                </div>

                <div className="mt-6">
                    <button
                        onClick={addField}
                        className="w-full py-3 border-2 border-dashed border-slate-300 dark:border-slate-600 rounded-xl text-slate-500 dark:text-slate-400 font-medium hover:border-indigo-500 hover:text-indigo-600 transition-colors flex items-center justify-center gap-2"
                    >
                        <Plus size={20} />
                        Add Custom Field
                    </button>
                </div>
            </div>
        </Layout>
    );
};

export default FormBuilder;
