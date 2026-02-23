import React, { useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { X, Calendar, Hash, Clock, FileText, AlertCircle, Briefcase } from 'lucide-react';
import { addDays, format } from 'date-fns';

const AddTaskModal = ({ isOpen, onClose, onAdd, agencies, schema }) => {
    const [formData, setFormData] = useState({
        task_number: '',
        description: '',
        assigned_agency: '',
        deadline_date: '',
        priority: 'Normal', // Default
        deadline_days: '' // Helper for "Days from today"
    });

    const [dynamicData, setDynamicData] = useState({});

    const [useDaysInput, setUseDaysInput] = useState(true);

    const handleSubmit = (e) => {
        e.preventDefault();

        let finalDeadline = formData.deadline_date;
        if (useDaysInput && formData.deadline_days) {
            finalDeadline = format(addDays(new Date(), parseInt(formData.deadline_days)), 'yyyy-MM-dd');
        }

        const newTask = {
            task_number: formData.task_number || `T-${Date.now().toString().slice(-6)}`,
            description: "", // Explicitly blank as per user request
            assigned_agency: formData.assigned_agency,
            deadline_date: finalDeadline,
            priority: formData.priority || 'Normal',
            data: dynamicData // dynamic fields
        };

        onAdd(newTask);
        setFormData({ task_number: '', description: '', assigned_agency: '', deadline_date: '', priority: 'Normal', deadline_days: '' });
        setDynamicData({});
        onClose();
    };

    if (!isOpen) return null;

    return (
        <AnimatePresence>
            <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-sm">
                <motion.div
                    initial={{ opacity: 0, scale: 0.95 }}
                    animate={{ opacity: 1, scale: 1 }}
                    exit={{ opacity: 0, scale: 0.95 }}
                    className="bg-white dark:bg-dark-card w-full max-w-2xl max-h-[85vh] rounded-2xl shadow-2xl overflow-hidden border border-slate-200 dark:border-slate-800 flex flex-col"
                >
                    {/* Header */}
                    <div className="px-6 py-4 border-b border-slate-100 dark:border-slate-800 flex justify-between items-center bg-slate-50 dark:bg-slate-900/50 flex-shrink-0">
                        <h2 className="text-xl font-bold text-slate-800 dark:text-white">New Task</h2>
                        <button onClick={onClose} className="p-1 rounded-lg hover:bg-slate-200 dark:hover:bg-slate-700 transition-colors">
                            <X size={20} className="text-slate-500 dark:text-slate-400" />
                        </button>
                    </div>

                    {/* Scrollable Form Body */}
                    <div className="overflow-y-auto p-6 flex-1">
                        <form id="add-task-form" onSubmit={handleSubmit} className="space-y-6">

                            {/* Hidden Task No Field (Auto-generated) */}
                            {/* <input type="hidden" name="task_number" value={formData.task_number} /> */}

                            {/* Top Row: Deadline, Agency, Priority */}
                            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">

                                {/* Smart Deadline */}
                                <div className="md:col-span-1">
                                    <div className="flex justify-between items-center mb-1.5 ml-1">
                                        <label className="block text-xs font-semibold text-slate-500 dark:text-slate-400 uppercase tracking-wider">
                                            Deadline <span className="text-red-500">*</span>
                                        </label>
                                        <button
                                            type="button"
                                            onClick={() => setUseDaysInput(!useDaysInput)}
                                            className="text-[10px] text-indigo-600 dark:text-indigo-400 font-medium hover:underline"
                                        >
                                            {useDaysInput ? "Use Date" : "Use Days"}
                                        </button>
                                    </div>

                                    <div className="relative">
                                        <Clock className="absolute left-3 top-3 text-slate-400" size={16} />
                                        {useDaysInput ? (
                                            <input
                                                type="number"
                                                placeholder="Days (e.g. 7)"
                                                value={formData.deadline_days}
                                                onChange={(e) => setFormData({ ...formData, deadline_days: e.target.value })}
                                                className="w-full pl-9 pr-3 py-2.5 bg-slate-50 dark:bg-slate-900/50 border border-slate-200 dark:border-slate-700 rounded-lg focus:ring-2 focus:ring-indigo-500 dark:text-white text-sm"
                                            />
                                        ) : (
                                            <input
                                                type="date"
                                                value={formData.deadline_date}
                                                onChange={(e) => setFormData({ ...formData, deadline_date: e.target.value })}
                                                className="w-full pl-9 pr-3 py-2.5 bg-slate-50 dark:bg-slate-900/50 border border-slate-200 dark:border-slate-700 rounded-lg focus:ring-2 focus:ring-indigo-500 dark:text-white text-sm"
                                            />
                                        )}
                                    </div>
                                </div>

                                {/* Agency */}
                                <div className="md:col-span-1">
                                    <label className="block text-xs font-semibold text-slate-500 dark:text-slate-400 uppercase tracking-wider mb-1.5 ml-1">
                                        Assigned To
                                    </label>
                                    <div className="relative">
                                        <Briefcase className="absolute left-3 top-3 text-slate-400" size={16} />
                                        <select
                                            value={formData.assigned_agency}
                                            onChange={(e) => setFormData({ ...formData, assigned_agency: e.target.value })}
                                            className="w-full pl-9 pr-3 py-2.5 bg-slate-50 dark:bg-slate-900/50 border border-slate-200 dark:border-slate-700 rounded-lg focus:ring-2 focus:ring-indigo-500 dark:text-white text-sm appearance-none"
                                        >
                                            <option value="">Unassigned</option>
                                            {agencies.map(a => <option key={a} value={a}>{a}</option>)}
                                        </select>
                                    </div>
                                </div>

                                {/* Priority */}
                                <div className="md:col-span-1">
                                    <label className="block text-xs font-semibold text-slate-500 dark:text-slate-400 uppercase tracking-wider mb-1.5 ml-1">
                                        Priority
                                    </label>
                                    <div className="relative">
                                        <AlertCircle className="absolute left-3 top-3 text-slate-400" size={16} />
                                        <select
                                            value={formData.priority}
                                            onChange={(e) => setFormData({ ...formData, priority: e.target.value })}
                                            className="w-full pl-9 pr-3 py-2.5 bg-slate-50 dark:bg-slate-900/50 border border-slate-200 dark:border-slate-700 rounded-lg focus:ring-2 focus:ring-indigo-500 dark:text-white text-sm appearance-none"
                                        >
                                            <option value="Normal">Normal</option>
                                            <option value="High">High</option>
                                            <option value="Low">Low</option>
                                        </select>
                                    </div>
                                </div>
                            </div>

                            {/* Dynamic Fields */}
                            {schema && schema.length > 0 && (
                                <div className="pt-4 border-t border-slate-100 dark:border-slate-800">
                                    <h3 className="text-sm font-bold text-slate-800 dark:text-white mb-4">Task Details</h3>
                                    <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                                        {schema.map(field => (
                                            <div key={field.key} className={field.type === 'textarea' ? 'md:col-span-2' : ''}>
                                                <label className="block text-xs font-semibold text-slate-500 dark:text-slate-400 uppercase tracking-wider mb-1.5 ml-1">
                                                    {field.label}
                                                </label>
                                                {field.type === 'select' ? (
                                                    <select
                                                        value={dynamicData[field.key] || ''}
                                                        onChange={(e) => setDynamicData({ ...dynamicData, [field.key]: e.target.value })}
                                                        className="w-full px-3 py-2.5 bg-slate-50 dark:bg-slate-900/50 border border-slate-200 dark:border-slate-700 rounded-lg focus:ring-2 focus:ring-indigo-500 dark:text-white text-sm"
                                                    >
                                                        <option value="">Select {field.label}</option>
                                                        {field.options && field.options.map(opt => (
                                                            <option key={opt} value={opt}>{opt}</option>
                                                        ))}
                                                    </select>
                                                ) : field.type === 'textarea' ? (
                                                    <textarea
                                                        value={dynamicData[field.key] || ''}
                                                        onChange={(e) => setDynamicData({ ...dynamicData, [field.key]: e.target.value })}
                                                        className="w-full px-3 py-2.5 bg-slate-50 dark:bg-slate-900/50 border border-slate-200 dark:border-slate-700 rounded-lg focus:ring-2 focus:ring-indigo-500 dark:text-white text-sm"
                                                        rows={3}
                                                    />
                                                ) : (
                                                    <input
                                                        type={field.type === 'number' ? 'number' : field.type === 'date' ? 'date' : 'text'}
                                                        value={dynamicData[field.key] || ''}
                                                        onChange={(e) => setDynamicData({ ...dynamicData, [field.key]: e.target.value })}
                                                        className="w-full px-3 py-2.5 bg-slate-50 dark:bg-slate-900/50 border border-slate-200 dark:border-slate-700 rounded-lg focus:ring-2 focus:ring-indigo-500 dark:text-white text-sm"
                                                    />
                                                )}
                                            </div>
                                        ))}
                                    </div>
                                </div>
                            )}
                        </form>
                    </div>

                    {/* Footer - Sticky */}
                    <div className="p-4 border-t border-slate-100 dark:border-slate-800 bg-slate-50 dark:bg-slate-900/50 flex-shrink-0">
                        <button
                            type="submit"
                            form="add-task-form"
                            className="w-full py-3 px-4 bg-indigo-600 hover:bg-indigo-700 text-white font-semibold rounded-xl transition-colors shadow-lg shadow-indigo-500/30 flex items-center justify-center gap-2"
                        >
                            <span className="text-lg">+</span> Create Task
                        </button>
                    </div>
                </motion.div>
            </div>
        </AnimatePresence>
    );
};

export default AddTaskModal;
