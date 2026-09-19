import React, { useState, useEffect } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { motion } from 'framer-motion';
import { Lock, User, Calendar as CalendarIcon, Moon, Sun } from 'lucide-react';

import { api } from '../services/api';

const Login = ({ onLogin }) => {
    const [username, setUsername] = useState('');
    const [password, setPassword] = useState('');
    const [role, setRole] = useState('viewer'); // viewer or admin
    const [darkMode, setDarkMode] = useState(false);
    const [loading, setLoading] = useState(false);

    // Auth Features
    const [showForgot, setShowForgot] = useState(false);
    const [email, setEmail] = useState('');
    const [hint, setHint] = useState('');
    const [error, setError] = useState('');

    const navigate = useNavigate();

    // Dark Mode Logic
    useEffect(() => {
        if (darkMode) {
            document.documentElement.classList.add('dark');
        } else {
            document.documentElement.classList.remove('dark');
        }
    }, [darkMode]);

    const handleLogin = async (e) => {
        e.preventDefault();
        setError('');
        setLoading(true);
        try {
            const data = await api.login({ username, password });

            // SaaS Logic: Store User and Token
            localStorage.setItem('user', JSON.stringify(data.user));
            localStorage.setItem('token', data.access_token);

            // Check Organizations
            // Check Organizations
            const orgs = data.user.organizations || [];

            // Allow superadmin to bypass org check
            if (data.user.role === 'superadmin') {
                onLogin(data.user);
                navigate('/admin/users');
                return;
            }

            if (orgs.length > 0) {
                // Auto-select first org for MVP
                localStorage.setItem('tenant_id', orgs[0].tenant_id);
                localStorage.setItem('org_name', orgs[0].name);

                // /login returns the caller's GLOBAL role and no module_access
                // at all — the role/module_access that actually matter (which
                // nav items and pages this person can use) are per-org and
                // only come back from /auth/me once X-Tenant-ID is set above.
                // Without this, the sidebar and route guards had no way to
                // tell a viewer from an admin within the selected org.
                let mergedUser = data.user;
                try {
                    const me = await api.getMe();
                    mergedUser = { ...data.user, role: me.role, module_access: me.module_access };
                    localStorage.setItem('user', JSON.stringify(mergedUser));
                } catch (meErr) {
                    console.error('Failed to load organization role/access', meErr);
                }

                onLogin(mergedUser);
                navigate('/');
            } else {
                setError("No organizations found for this account. Please register an organization.");
                // Optional: Clear token if no org
            }
        } catch (err) {
            setError(err.response?.data?.detail || "Invalid credentials.");
        } finally {
            setLoading(false);
        }
    };

    const handleForgot = async (e) => {
        e.preventDefault();
        setLoading(true);
        try {
            await api.forgotPassword(email);
            alert("If registered, a reset link has been sent to your email (and logged to server console).");
            setShowForgot(false);
        } catch (e) {
            alert("Error sending link.");
        } finally {
            setLoading(false);
        }
    };

    const date = new Date();
    const formattedDate = date.toLocaleDateString('en-US', { weekday: 'long', year: 'numeric', month: 'long', day: 'numeric' });

    return (
        <div className="min-h-screen flex flex-col md:flex-row bg-slate-50 dark:bg-dark-bg transition-colors duration-300">
            {/* Left Side - Branding & Info */}
            <motion.div
                initial={{ opacity: 0, x: -50 }}
                animate={{ opacity: 1, x: 0 }}
                className="md:w-1/2 bg-gradient-to-br from-indigo-700 via-purple-700 to-indigo-900 text-white p-12 flex flex-col relative overflow-hidden"
            >
                <div className="absolute top-0 left-0 w-full h-full bg-pattern opacity-10 pointer-events-none"></div>

                {/* Branding */}
                <div className="flex flex-col items-center gap-3 z-10 mt-8">
                    <div className="bg-white/20 p-3 rounded-xl backdrop-blur-sm shadow-inner">
                        <span className="text-3xl font-bold tracking-tight">T</span>
                    </div>
                    <span className="text-xl font-medium opacity-90 tracking-wide uppercase letter-spacing-2">Task Monitoring Dashboard</span>
                </div>

                {/* Center Content */}
                <div className="flex-1 flex flex-col justify-center items-center z-10 text-center max-w-lg mx-auto">
                    <div>
                        <h1 className="text-4xl md:text-5xl font-extrabold leading-tight mb-4 tracking-tight drop-shadow-sm">
                            Nothing Falls <br /> Through the Cracks
                        </h1>
                        <div className="h-1 w-24 bg-indigo-400 mx-auto rounded-full mb-5 opacity-80"></div>
                        <p className="opacity-90 text-base leading-relaxed">
                            In most government offices, a task raised in a meeting or a citizen's complaint has
                            no permanent record — it lives in someone's memory until it's forgotten. This
                            platform gives every task an owner, a deadline, and a visible status from creation
                            to closure, so follow-up never depends on who remembers to ask.
                        </p>
                    </div>

                    <div className="mt-8 grid grid-cols-1 gap-2.5 w-full text-left">
                        {[
                            'Send a photo, a voice note, or a one-line message to your Telegram bot — AI reads it and creates a fully classified task automatically, no typing into a form required',
                            'Department reviews, meeting minutes, and field visit follow-ups are tracked the same way as every other task — nothing lives in a separate register',
                            'Every task has an owner, a deadline, and a status — always visible, nothing left to memory',
                        ].map((line) => (
                            <div key={line} className="flex items-start gap-3 bg-white/10 backdrop-blur-sm rounded-xl px-4 py-2.5 border border-white/10">
                                <span className="mt-1.5 w-1.5 h-1.5 rounded-full bg-indigo-300 shrink-0" />
                                <span className="text-sm opacity-95">{line}</span>
                            </div>
                        ))}
                    </div>

                    <div className="mt-8 backdrop-blur-md bg-white/10 p-4 px-8 rounded-full border border-white/20 shadow-2xl">
                        <div className="flex items-center gap-4">
                            <CalendarIcon size={24} className="text-indigo-200" />
                            <span className="text-lg font-medium tracking-wide">{formattedDate}</span>
                        </div>
                    </div>
                </div>

                {/* Copyright */}
                <div className="text-sm opacity-50 z-10 text-center mb-4">
                    &copy; {date.getFullYear()} Task Monitoring Dashboard. All Rights Reserved.
                </div>
            </motion.div>

            {/* Right Side - Login Form */}
            <motion.div
                initial={{ opacity: 0, x: 50 }}
                animate={{ opacity: 1, x: 0 }}
                transition={{ delay: 0.2 }}
                className="md:w-1/2 p-8 md:p-16 flex flex-col justify-center relative"
            >
                {/* Theme Toggle */}
                <button
                    onClick={() => setDarkMode(!darkMode)}
                    className="absolute top-8 right-8 p-2 rounded-full bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-slate-700 transition"
                >
                    {darkMode ? <Sun size={20} /> : <Moon size={20} />}
                </button>

                <div className="max-w-md mx-auto w-full">
                    <h3 className="text-3xl font-bold text-slate-800 dark:text-white mb-2">
                        {showForgot ? 'Reset Password' : 'Welcome Back'}
                    </h3>
                    <p className="text-slate-500 dark:text-slate-400 mb-8 text-lg">
                        {showForgot ? 'Enter your email to receive a reset link.' : 'Sign in to your organization dashboard.'}
                    </p>

                    {showForgot ? (
                        <form onSubmit={handleForgot} className="space-y-6">
                            <div>
                                <label className="block text-base font-semibold text-slate-700 dark:text-slate-200 mb-2">Email Address</label>
                                <div className="relative group">
                                    <User className="absolute left-4 top-4 h-6 w-6 text-slate-400 group-focus-within:text-indigo-500 transition-colors" />
                                    <input
                                        type="email"
                                        required
                                        value={email}
                                        onChange={(e) => setEmail(e.target.value)}
                                        className="w-full pl-12 pr-4 py-4 text-lg rounded-xl border-2 border-slate-200 dark:border-slate-700 dark:bg-dark-card dark:text-white focus:border-indigo-500 focus:ring-4 focus:ring-indigo-500/10 outline-none transition-all"
                                        placeholder="admin@example.com"
                                    />
                                </div>
                            </div>
                            <button
                                type="submit"
                                disabled={loading}
                                className="w-full bg-indigo-600 hover:bg-indigo-700 text-white text-lg font-bold py-4 rounded-xl transition-all shadow-lg shadow-indigo-500/30 hover:shadow-indigo-500/50 hover:-translate-y-0.5"
                            >
                                {loading ? 'Sending...' : 'Send Reset Link'}
                            </button>
                            <button
                                type="button"
                                onClick={() => setShowForgot(false)}
                                className="w-full text-slate-500 hover:text-slate-700 dark:text-slate-400 dark:hover:text-slate-200 font-medium pt-2"
                            >
                                Back to Login
                            </button>
                        </form>
                    ) : (
                        <form onSubmit={handleLogin} className="space-y-6">
                            <div>
                                <label className="block text-base font-semibold text-slate-700 dark:text-slate-200 mb-2">Username</label>
                                <div className="relative group">
                                    <User className="absolute left-4 top-4 h-6 w-6 text-slate-400 group-focus-within:text-indigo-500 transition-colors" />
                                    <input
                                        type="text"
                                        required
                                        value={username}
                                        onChange={(e) => setUsername(e.target.value)}
                                        className="w-full pl-12 pr-4 py-4 text-lg rounded-xl border-2 border-slate-200 dark:border-slate-700 dark:bg-dark-card dark:text-white focus:border-indigo-500 focus:ring-4 focus:ring-indigo-500/10 outline-none transition-all"
                                        placeholder="Enter your username"
                                    />
                                </div>
                            </div>

                            <motion.div initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: 'auto' }}>
                                <label className="block text-base font-semibold text-slate-700 dark:text-slate-200 mb-2">Password</label>
                                <div className="relative group">
                                    <Lock className="absolute left-4 top-4 h-6 w-6 text-slate-400 group-focus-within:text-indigo-500 transition-colors" />
                                    <input
                                        type="password"
                                        required
                                        value={password}
                                        onChange={(e) => setPassword(e.target.value)}
                                        className="w-full pl-12 pr-4 py-4 text-lg rounded-xl border-2 border-slate-200 dark:border-slate-700 dark:bg-dark-card dark:text-white focus:border-indigo-500 focus:ring-4 focus:ring-indigo-500/10 outline-none transition-all"
                                        placeholder="••••••••"
                                    />
                                </div>
                                <div className="flex justify-end mt-2 px-1">
                                    <button type="button" onClick={() => setShowForgot(true)} className="text-sm text-slate-500 hover:text-slate-700 dark:text-slate-400 dark:hover:text-slate-300">
                                        Forgot Password?
                                    </button>
                                </div>
                            </motion.div>

                            {error && <div className="text-red-500 text-center font-medium bg-red-50 dark:bg-red-900/20 p-2 rounded-lg">{error}</div>}

                            <button
                                type="submit"
                                disabled={loading}
                                className="w-full bg-indigo-600 hover:bg-indigo-700 text-white text-lg font-bold py-4 rounded-xl transition-all shadow-lg shadow-indigo-500/30 hover:shadow-indigo-500/50 hover:-translate-y-0.5"
                            >
                                {loading ? 'Checking...' : 'Sign In'}
                            </button>

                            <p className="text-center pt-4 text-slate-600 dark:text-slate-400">
                                Don't have an organization? <Link to="/register" className="text-indigo-600 dark:text-indigo-400 font-bold hover:underline ml-1">Create One</Link>
                            </p>
                        </form>
                    )}
                </div>
            </motion.div>
        </div>
    );
};

export default Login;
