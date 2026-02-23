import React, { useState } from 'react';
import { motion } from 'framer-motion';
import {
    MoreVertical, FileText, CheckCircle, Clock, AlertCircle,
    Search, Filter, Download, Edit2, Check, X, Trash2, ArrowUpDown, CheckSquare, Pin
} from 'lucide-react';
import { format } from 'date-fns';
import { api } from '../services/api';
import ConfirmationModal from './ConfirmationModal';

const TaskTable = ({ tasks, onEdit, loading, fetchData, agencies, user, isAdmin, schema }) => {
    const [editingId, setEditingId] = useState(null);
    const [editForm, setEditForm] = useState({});
    const [sortConfig, setSortConfig] = useState({ key: 'deadline_due_in', direction: 'asc' });

    // Column Resizing Logic
    const [columnWidths, setColumnWidths] = useState({
        sno: 60,
        deadline_due_in: 120, // Status
        assigned_agency: 200, // Assigned To
        deadline_date: 150,   // Deadline
        action: 140
    });
    const [resizing, setResizing] = useState(null); // { key: 'task_number', startX: 100, startWidth: 200 }

    const startResize = (e, key) => {
        e.preventDefault();
        e.stopPropagation();
        setResizing({
            key,
            startX: e.pageX,
            startWidth: columnWidths[key]
        });
        document.addEventListener('mousemove', handleResizeMove);
        document.addEventListener('mouseup', handleResizeUp);
    };

    const handleResizeMove = (e) => {
        setResizing(prev => {
            if (!prev) return null;
            const diff = e.pageX - prev.startX;
            const newWidth = Math.max(50, prev.startWidth + diff); // Min 50px
            setColumnWidths(widths => ({ ...widths, [prev.key]: newWidth }));
            return prev;
        });
    };

    const handleResizeUp = () => {
        setResizing(null);
        document.removeEventListener('mousemove', handleResizeMove);
        document.removeEventListener('mouseup', handleResizeUp);
    };

    // Resizer Component
    const Resizer = ({ colKey }) => (
        <div
            className="absolute right-0 top-0 h-full w-1 cursor-col-resize hover:bg-indigo-400 active:bg-indigo-600 group-hover:bg-slate-300 transition-colors z-10"
            onMouseDown={(e) => startResize(e, colKey)}
            onClick={(e) => e.stopPropagation()} // Prevent sort trigger
        />
    );

    const handleSort = (key) => {
        let direction = 'asc';
        if (sortConfig.key === key && sortConfig.direction === 'asc') {
            direction = 'desc';
        }
        setSortConfig({ key, direction });
    };

    const sortedTasks = React.useMemo(() => {
        let sortableTasks = [...tasks];
        if (sortConfig.key) {
            sortableTasks.sort((a, b) => {
                let aVal = a[sortConfig.key];
                let bVal = b[sortConfig.key];

                // Numeric sorting for Deadline Due In
                if (sortConfig.key === 'deadline_due_in') {
                    const parseDeadline = (val) => {
                        if (!val && val !== 0) return 999999;
                        const strVal = String(val).toLowerCase();
                        if (strVal.includes('completed')) return 999999;
                        const match = strVal.match(/-?\d+/);
                        return match ? parseInt(match[0], 10) : 999999;
                    };
                    const numA = parseDeadline(aVal);
                    const numB = parseDeadline(bVal);
                    if (numA !== numB) return sortConfig.direction === 'asc' ? numA - numB : numB - numA;
                } else if (sortConfig.key.includes('date')) {
                    const dateA = aVal ? new Date(aVal) : new Date(8640000000000000);
                    const dateB = bVal ? new Date(bVal) : new Date(8640000000000000);
                    if (dateA - dateB !== 0) {
                        return sortConfig.direction === 'asc' ? dateA - dateB : dateB - dateA;
                    }
                } else {
                    aVal = (aVal || '').toString().toLowerCase();
                    bVal = (bVal || '').toString().toLowerCase();
                    if (aVal !== bVal) {
                        if (aVal < bVal) return sortConfig.direction === 'asc' ? -1 : 1;
                        if (aVal > bVal) return sortConfig.direction === 'asc' ? 1 : -1;
                    }
                }

                // TIE-BREAKER: If primary values are equal, show newest (Highest ID) first
                return b.id - a.id;
            });
        }
        return sortableTasks;
    }, [tasks, sortConfig]);

    // Status Badge Helper
    const getStatusBadge = (status) => {
        let styles = "bg-slate-100 text-slate-600 dark:bg-slate-700 dark:text-slate-300";
        let icon = Clock;

        if (status === 'Completed') {
            styles = "bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400";
            icon = CheckCircle;
        } else if (status === 'Overdue') {
            styles = "bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400";
            icon = AlertCircle;
        } else if (status === 'Pending') {
            styles = "bg-yellow-100 text-yellow-700 dark:bg-yellow-900/30 dark:text-yellow-400";
        }

        const Icon = icon;
        return (
            <span className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-medium border border-transparent ${styles}`}>
                <Icon size={12} />
                {status}
            </span>
        );
    };

    const getDeadlineStyle = (task) => {
        if (task.status === 'Completed' || task.completion_date) return "bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400";
        if (!task.deadline_date) return "text-slate-500";

        const now = new Date();
        const deadline = new Date(task.deadline_date);

        // Handle bad dates
        if (deadline.getFullYear() < 2000) return "text-slate-500";

        now.setHours(0, 0, 0, 0);
        deadline.setHours(0, 0, 0, 0);

        const diffTime = deadline - now;
        const diffDays = Math.ceil(diffTime / (1000 * 60 * 60 * 24));

        // Sanity Check: If > 5 years overdue, treat as invalid
        if (diffDays < -2000) return "text-slate-500";

        if (diffDays < 0) return "bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400 font-bold";
        if (diffDays <= 3) return "bg-orange-100 text-orange-700 dark:bg-orange-900/30 dark:text-orange-400 font-medium";
        return "bg-green-50 text-green-700 dark:bg-green-900/20 dark:text-green-400";
    };

    const formatDeadlineDisplay = (task) => {
        if (task.completion_date) return 'Completed';

        // FORCE DYNAMIC CALCULATION (Ignore stale DB 'deadline_due_in')
        if (task.deadline_date) {
            const d = new Date(task.deadline_date);
            if (d.toString() === 'Invalid Date' || d.getFullYear() < 2000) return '-';

            // Reset times to compare dates only
            const now = new Date();
            now.setHours(0, 0, 0, 0);
            d.setHours(0, 0, 0, 0);

            // Diff in days
            const diff = Math.ceil((d - now) / (1000 * 60 * 60 * 24));

            // Sanity check for extremely old dates
            if (diff < -2000) return '-';

            if (diff === 0) return 'Today';
            if (diff === 1) return 'Tomorrow';
            if (diff === -1) return 'Yesterday';

            return diff > 0 ? `${diff} days` : `${diff} days`;
        }

        return '-';
    };

    const startEdit = (task) => {
        setEditingId(task.id);
        setEditForm({
            task_number: task.task_number,
            description: task.description, // Task Name/Desc
            assigned_agency: task.assigned_agency,
            allocated_date: task.allocated_date,
            time_given: task.time_given,
            deadline_date: task.deadline_date,
            completion_date: task.completion_date || '',
            data: task.data || {} // Dynamic Data
        });
    };

    const cancelEdit = () => {
        setEditingId(null);
        setEditForm({});
    };

    const saveEdit = async (taskId) => {
        try {
            await api.updateTask(taskId, editForm);
            setEditingId(null);
            fetchData(); // Refresh parent
        } catch (e) {
            alert("Failed to update task: " + e.message);
        }
    };

    // Confirmation Modal State
    const [confirmModal, setConfirmModal] = useState({
        isOpen: false,
        title: '',
        message: '',
        onConfirm: () => { },
        isDanger: false,
        confirmText: 'Confirm'
    });

    const closeConfirmModal = () => setConfirmModal(prev => ({ ...prev, isOpen: false }));

    const handleQuickComplete = (task) => {
        setConfirmModal({
            isOpen: true,
            title: 'Complete Task',
            message: `Are you sure you want to mark Task "${task.task_number}" as Completed?`,
            confirmText: 'Mark Completed',
            isDanger: false,
            onConfirm: async () => {
                try {
                    await api.updateTask(task.id, { completion_date: "Close" });
                    fetchData();
                } catch (e) {
                    alert("Failed to mark as completed: " + e.message);
                }
            }
        });
    };

    const handleDelete = (task) => {
        setConfirmModal({
            isOpen: true,
            title: 'Delete Task',
            message: `Are you sure you want to delete Task "${task.task_number}"? This will also remove it from the Google Sheet. This action cannot be undone.`,
            confirmText: 'Delete Task',
            isDanger: true,
            onConfirm: async () => {
                try {
                    await api.deleteTask(task.id);
                    fetchData();
                } catch (e) {
                    alert("Failed to delete task: " + e.message);
                }
            }
        });
    };

    const handleTimeChange = (e, task) => {
        const newTime = e.target.value;
        const updates = { ...editForm, time_given: newTime };

        // Try to parse days and update deadline
        const daysMatch = newTime.match(/(\d+)/);
        if (daysMatch && task.allocated_date) {
            const days = parseInt(daysMatch[1]);
            const allocated = new Date(task.allocated_date);
            if (!isNaN(allocated)) {
                const deadline = new Date(allocated);
                deadline.setDate(allocated.getDate() + days);
                updates.deadline_date = deadline.toISOString().split('T')[0];
            }
        }
        setEditForm(updates);
    };

    const handlePin = async (task) => {
        try {
            // Optimistic Update (optional, but good for UI)
            await api.updateTask(task.id, { is_pinned: !task.is_pinned });
            fetchData();
        } catch (e) {
            console.error("Failed to toggle pin", e);
        }
    };

    // Helper: Any row editing?
    const isAnyRowEditing = editingId !== null;

    return (
        <div className="bg-white dark:bg-dark-card rounded-2xl shadow-sm border border-slate-200 dark:border-slate-700 overflow-hidden">
            <ConfirmationModal
                isOpen={confirmModal.isOpen}
                onClose={closeConfirmModal}
                title={confirmModal.title}
                message={confirmModal.message}
                onConfirm={confirmModal.onConfirm}
                isDanger={confirmModal.isDanger}
                confirmText={confirmModal.confirmText}
            />
            <div className="overflow-x-auto">
                <table className="min-w-full text-left border-collapse table-fixed">
                    <thead>
                        <tr className="bg-slate-50 dark:bg-slate-800/50 border-b border-slate-200 dark:border-slate-700">
                            {/* S.No */}
                            <th className="px-6 py-4 text-base font-semibold text-slate-600 dark:text-slate-300 uppercase tracking-wider relative group whitespace-nowrap" style={{ width: columnWidths.sno }}>
                                S.No
                                <Resizer colKey="sno" />
                            </th>

                            {/* Deadline / Status */}
                            <th
                                onClick={() => handleSort('deadline_due_in')}
                                className="px-6 py-4 text-base font-semibold text-slate-600 dark:text-slate-300 uppercase tracking-wider cursor-pointer hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors select-none relative group whitespace-nowrap"
                                style={{ width: columnWidths.deadline_due_in }}
                            >
                                <div className="flex items-center gap-1">Status {sortConfig.key === 'deadline_due_in' && <ArrowUpDown size={14} />}</div>
                                <Resizer colKey="deadline_due_in" />
                            </th>

                            {/* Assigned To */}
                            <th
                                onClick={() => handleSort('assigned_agency')}
                                className="px-6 py-4 text-base font-semibold text-slate-600 dark:text-slate-300 uppercase tracking-wider cursor-pointer hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors select-none relative group"
                                style={{ width: columnWidths.assigned_agency }}
                            >
                                <div className="flex items-center gap-1">Assigned To {sortConfig.key === 'assigned_agency' && <ArrowUpDown size={14} />}</div>
                                <Resizer colKey="assigned_agency" />
                            </th>

                            {/* Deadline Date */}
                            <th
                                onClick={() => handleSort('deadline_date')}
                                className="px-6 py-4 text-base font-semibold text-slate-600 dark:text-slate-300 uppercase tracking-wider cursor-pointer hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors select-none relative group"
                                style={{ width: columnWidths.deadline_date }}
                            >
                                <div className="flex items-center gap-1">Deadline {sortConfig.key === 'deadline_date' && <ArrowUpDown size={14} />}</div>
                                <Resizer colKey="deadline_date" />
                            </th>

                            {/* Dynamic Headers */}
                            {schema && schema.map(field => (
                                <th
                                    key={field.key}
                                    className="px-6 py-4 text-base font-semibold text-slate-600 dark:text-slate-300 uppercase tracking-wider relative group"
                                    style={{ width: 150 }}
                                >
                                    {field.label}
                                </th>
                            ))}

                            {/* Action */}
                            <th className="px-6 py-4 text-base font-semibold text-slate-600 dark:text-slate-300 uppercase tracking-wider relative group" style={{ width: columnWidths.action }}>
                                Action
                                <Resizer colKey="action" />
                            </th>
                        </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 dark:divide-slate-700">
                        {tasks.length === 0 ? (
                            <tr>
                                <td colSpan={5 + (schema ? schema.length : 0)} className="px-6 py-12 text-center text-slate-400">
                                    {loading ? 'Loading tasks...' : 'No tasks found matching filters.'}
                                </td>
                            </tr>
                        ) : (
                            sortedTasks.map((task, index) => {
                                const isEditing = editingId === task.id;

                                return (
                                    <motion.tr
                                        key={task.id}
                                        initial={{ opacity: 0, y: 10 }}
                                        animate={{ opacity: 1, y: 0 }}
                                        transition={{ delay: index * 0.05 }}
                                        className={`transition-colors group ${isEditing ? 'bg-indigo-50 dark:bg-indigo-900/10' : 'hover:bg-slate-50 dark:hover:bg-slate-800/50'}`}
                                    >
                                        {/* Serial Number */}
                                        <td className="px-6 py-4 text-[17px] font-medium text-slate-600 dark:text-slate-300 text-center" style={{ width: columnWidths.sno }}>
                                            {index + 1}
                                        </td>

                                        {/* Status / Due In */}
                                        <td className="px-6 py-4 text-[17px] font-medium" style={{ width: columnWidths.deadline_due_in }}>
                                            <span className={`px-2 py-1 rounded text-sm font-medium ${getDeadlineStyle(task)}`}>
                                                {formatDeadlineDisplay(task)}
                                            </span>
                                        </td>

                                        {/* Assigned Agency (Editable dropdown) */}
                                        <td className="px-6 py-4 text-[17px] font-medium text-slate-700 dark:text-slate-200 leading-relaxed" style={{ width: columnWidths.assigned_agency }}>
                                            {isEditing ? (
                                                <select
                                                    value={editForm.assigned_agency}
                                                    onChange={(e) => setEditForm({ ...editForm, assigned_agency: e.target.value })}
                                                    disabled={!isAdmin}
                                                    className={`w-full p-2 rounded border border-indigo-300 focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-600 text-sm ${!isAdmin ? 'bg-slate-100 cursor-not-allowed opacity-70' : ''}`}
                                                >
                                                    {agencies.map(a => <option key={a} value={a}>{a}</option>)}
                                                    <option value={task.assigned_agency} hidden>{task.assigned_agency || 'Unassigned'}</option>
                                                </select>
                                            ) : (
                                                <span className="whitespace-pre-wrap break-words">{task.assigned_agency || 'Unassigned'}</span>
                                            )}
                                        </td>

                                        {/* Deadline (Editable Date) */}
                                        <td className="px-6 py-4 text-[17px] font-medium text-slate-700 dark:text-slate-200 whitespace-nowrap" style={{ width: columnWidths.deadline_date }}>
                                            {isEditing ? (
                                                <input
                                                    type="date"
                                                    value={editForm.deadline_date || ''}
                                                    onChange={(e) => setEditForm({ ...editForm, deadline_date: e.target.value })}
                                                    disabled={!isAdmin}
                                                    className={`w-full p-2 rounded border border-indigo-300 focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-600 text-sm ${!isAdmin ? 'bg-slate-100 cursor-not-allowed opacity-70' : ''}`}
                                                />
                                            ) : (
                                                <span>{task.deadline_date ? format(new Date(task.deadline_date), 'MMM dd, yyyy') : '-'}</span>
                                            )}
                                        </td>

                                        {/* Dynamic Columns */}
                                        {schema && schema.map(field => (
                                            <td key={field.key} className="px-6 py-4 text-[17px] font-medium text-slate-700 dark:text-slate-200" style={{ width: 150 }}>
                                                {isEditing ? (
                                                    field.type === 'select' ? (
                                                        <select
                                                            value={editForm.data?.[field.key] || ''}
                                                            onChange={(e) => setEditForm({ ...editForm, data: { ...editForm.data, [field.key]: e.target.value } })}
                                                            disabled={!isAdmin}
                                                            className={`w-full p-2 rounded border border-indigo-300 focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-600 text-sm ${!isAdmin ? 'bg-slate-100 cursor-not-allowed opacity-70' : ''}`}
                                                        >
                                                            <option value="">Select</option>
                                                            {field.options && field.options.map(opt => (
                                                                <option key={opt} value={opt}>{opt}</option>
                                                            ))}
                                                        </select>
                                                    ) : (
                                                        <input
                                                            type={field.type === 'number' ? 'number' : field.type === 'date' ? 'date' : 'text'}
                                                            value={editForm.data?.[field.key] || ''}
                                                            onChange={(e) => setEditForm({ ...editForm, data: { ...editForm.data, [field.key]: e.target.value } })}
                                                            disabled={!isAdmin}
                                                            className={`w-full p-2 rounded border border-indigo-300 focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-600 text-sm ${!isAdmin ? 'bg-slate-100 cursor-not-allowed opacity-70' : ''}`}
                                                        />
                                                    )
                                                ) : (
                                                    <span>{task.data?.[field.key] || '-'}</span>
                                                )}
                                            </td>
                                        ))}

                                        {/* Actions */}
                                        <td className="px-6 py-4" style={{ width: columnWidths.action }}>
                                            {isEditing ? (
                                                <div className="flex gap-2">
                                                    {isAdmin && (
                                                        <button onClick={() => saveEdit(task.id)} className="p-1.5 bg-green-100 text-green-600 rounded hover:bg-green-200"><Check size={16} /></button>
                                                    )}
                                                    <button onClick={cancelEdit} title="Close" className="p-1.5 bg-red-100 text-red-600 rounded hover:bg-red-200"><X size={16} /></button>
                                                </div>
                                            ) : (
                                                <div className="flex gap-2">
                                                    {isAdmin ? (
                                                        <>
                                                            <button
                                                                onClick={() => startEdit(task)}
                                                                title="Edit Task"
                                                                className="p-2 rounded-lg hover:bg-indigo-50 dark:hover:bg-slate-700 text-slate-400 hover:text-indigo-600 transition-colors"
                                                            >
                                                                <Edit2 size={16} />
                                                            </button>
                                                            <button
                                                                onClick={() => handleQuickComplete(task)}
                                                                title="Mark as Completed"
                                                                className="p-2 rounded-lg hover:bg-emerald-50 dark:hover:bg-emerald-900/20 text-slate-400 hover:text-emerald-600 transition-colors"
                                                            >
                                                                <CheckSquare size={16} />
                                                            </button>
                                                            <button
                                                                onClick={() => handleDelete(task)}
                                                                title="Delete Task"
                                                                className="p-2 rounded-lg hover:bg-red-50 dark:hover:bg-red-900/20 text-slate-400 hover:text-red-500 transition-colors"
                                                            >
                                                                <Trash2 size={16} />
                                                            </button>
                                                        </>
                                                    ) : (
                                                        <button
                                                            onClick={() => startEdit(task)}
                                                            title="View Details"
                                                            className="p-2 rounded-lg hover:bg-indigo-50 dark:hover:bg-slate-700 text-slate-400 hover:text-indigo-600 transition-colors"
                                                        >
                                                            <FileText size={16} />
                                                        </button>
                                                    )}
                                                </div>
                                            )}
                                        </td>
                                    </motion.tr>
                                );
                            })
                        )}
                    </tbody>
                </table>
            </div >
        </div >
    );
};

export default TaskTable;
