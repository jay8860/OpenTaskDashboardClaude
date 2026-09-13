import React, { useState, useEffect } from 'react';
import Layout from '../components/Layout';
import { api } from '../services/api';
import { Plus, Check, Trash2, ArrowRightCircle } from 'lucide-react';

const Todos = () => {
    const [user] = useState(JSON.parse(localStorage.getItem('user')) || { role: 'viewer' });
    const [todos, setTodos] = useState([]);
    const [loading, setLoading] = useState(true);
    const [newTitle, setNewTitle] = useState('');
    const [adding, setAdding] = useState(false);

    const fetchTodos = async () => {
        setLoading(true);
        try {
            const data = await api.getTodos();
            setTodos(data);
        } catch (err) {
            console.error('Failed to load todos', err);
        } finally {
            setLoading(false);
        }
    };

    useEffect(() => { fetchTodos(); }, []);

    const handleAdd = async (e) => {
        e.preventDefault();
        if (!newTitle.trim()) return;
        setAdding(true);
        try {
            await api.createTodo({ title: newTitle.trim() });
            setNewTitle('');
            await fetchTodos();
        } finally {
            setAdding(false);
        }
    };

    const toggleDone = async (todo) => {
        await api.updateTodo(todo.id, { status: todo.status === 'Done' ? 'Open' : 'Done' });
        await fetchTodos();
    };

    const remove = async (id) => {
        if (!confirm('Delete this to-do?')) return;
        await api.deleteTodo(id);
        await fetchTodos();
    };

    const convertToTask = async (id) => {
        try {
            await api.convertTodoToTask(id, {});
            await fetchTodos();
            alert('Converted to a task on the Dashboard.');
        } catch (err) {
            alert(err.response?.data?.detail || 'Failed to convert to a task');
        }
    };

    const open = todos.filter(t => t.status !== 'Done');
    const done = todos.filter(t => t.status === 'Done');

    const Row = ({ todo }) => (
        <div className="flex items-center gap-3 bg-white dark:bg-dark-card p-4 rounded-xl border border-slate-200 dark:border-slate-700">
            <button onClick={() => toggleDone(todo)}
                className={`w-6 h-6 rounded-full border-2 flex items-center justify-center shrink-0 ${todo.status === 'Done' ? 'bg-emerald-500 border-emerald-500 text-white' : 'border-slate-300 dark:border-slate-600'}`}>
                {todo.status === 'Done' && <Check size={14} />}
            </button>
            <span className={`flex-1 ${todo.status === 'Done' ? 'line-through text-slate-400' : 'text-slate-800 dark:text-white'}`}>{todo.title}</span>
            {todo.status !== 'Done' && (
                <button onClick={() => convertToTask(todo.id)} title="Convert to a formal Task" className="p-2 text-slate-400 hover:text-indigo-600 hover:bg-indigo-50 dark:hover:bg-indigo-900/30 rounded-lg">
                    <ArrowRightCircle size={18} />
                </button>
            )}
            <button onClick={() => remove(todo.id)} className="p-2 text-slate-400 hover:text-red-600 hover:bg-red-50 dark:hover:bg-red-900/30 rounded-lg">
                <Trash2 size={16} />
            </button>
        </div>
    );

    return (
        <Layout user={user} onLogout={() => { localStorage.removeItem('user'); window.location.href = '/login'; }}>
            <div className="mb-8">
                <h1 className="text-3xl font-bold text-slate-800 dark:text-white mb-2">To-dos</h1>
                <p className="text-slate-500 dark:text-slate-400">Quick personal reminders — promote any of them into a formal Task when ready.</p>
            </div>

            <form onSubmit={handleAdd} className="mb-6 flex gap-3">
                <input
                    value={newTitle}
                    onChange={(e) => setNewTitle(e.target.value)}
                    placeholder="Add a quick reminder..."
                    className="flex-1 px-4 py-3 rounded-xl border border-slate-200 dark:border-slate-700 dark:bg-slate-800 dark:text-white focus:ring-2 focus:ring-indigo-500 outline-none"
                />
                <button type="submit" disabled={adding} className="px-5 py-3 bg-indigo-600 text-white rounded-xl font-bold hover:bg-indigo-700 flex items-center gap-2">
                    <Plus size={18} /> Add
                </button>
            </form>

            {loading ? (
                <div className="text-center py-12 text-slate-500">Loading...</div>
            ) : (
                <div className="space-y-6">
                    <div className="space-y-2">
                        {open.length === 0 ? (
                            <p className="text-slate-400 text-sm py-4">Nothing open — nice work.</p>
                        ) : open.map(t => <Row key={t.id} todo={t} />)}
                    </div>
                    {done.length > 0 && (
                        <div>
                            <h3 className="text-sm font-bold text-slate-400 uppercase tracking-wider mb-2">Done</h3>
                            <div className="space-y-2 opacity-70">
                                {done.map(t => <Row key={t.id} todo={t} />)}
                            </div>
                        </div>
                    )}
                </div>
            )}
        </Layout>
    );
};

export default Todos;
