import React, { useState, useEffect } from 'react';
import { Lock, Unlock, KeyRound } from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';

const PinGate = ({ children }) => {
    const [pin, setPin] = useState('');
    const [isAuthenticated, setIsAuthenticated] = useState(false);
    const [error, setError] = useState('');
    const [storedPin, setStoredPin] = useState(localStorage.getItem('form_builder_pin') || '1234');

    useEffect(() => {
        // Clear session on mount to always require PIN for critical actions
        setIsAuthenticated(false);
    }, []);

    const handleUnlock = (e) => {
        e.preventDefault();
        if (pin === storedPin) {
            setIsAuthenticated(true);
            setError('');
        } else {
            setError('Incorrect PIN');
            setPin('');
        }
    };

    if (isAuthenticated) {
        return <>{children}</>;
    }

    return (
        <div className="flex flex-col items-center justify-center min-h-[60vh] p-4">
            <motion.div
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                className="bg-white dark:bg-dark-card p-8 rounded-2xl shadow-xl border border-slate-200 dark:border-slate-800 max-w-sm w-full text-center"
            >
                <div className="mx-auto w-16 h-16 bg-indigo-100 dark:bg-indigo-900/30 rounded-full flex items-center justify-center mb-6 text-indigo-600 dark:text-indigo-400">
                    <Lock size={32} />
                </div>

                <h2 className="text-2xl font-bold text-slate-800 dark:text-white mb-2">Restricted Access</h2>
                <p className="text-slate-500 dark:text-slate-400 mb-6">
                    Please enter the security PIN to access the Form Builder configuration.
                </p>

                <form onSubmit={handleUnlock} className="space-y-4">
                    <div className="relative">
                        <KeyRound className="absolute left-3 top-3 text-slate-400" size={20} />
                        <input
                            type="password"
                            value={pin}
                            onChange={(e) => setPin(e.target.value)}
                            placeholder="Enter PIN"
                            className="w-full pl-10 pr-4 py-3 bg-slate-50 dark:bg-slate-900/50 border border-slate-200 dark:border-slate-700 rounded-xl focus:ring-2 focus:ring-indigo-500 text-center text-lg tracking-widest"
                            maxLength={6}
                            autoFocus
                        />
                    </div>

                    {error && <p className="text-red-500 text-sm font-medium animate-pulse">{error}</p>}

                    <button
                        type="submit"
                        className="w-full py-3 bg-indigo-600 text-white rounded-xl hover:bg-indigo-700 transition-colors shadow-lg shadow-indigo-500/30 font-semibold flex items-center justify-center gap-2"
                    >
                        <Unlock size={18} />
                        Unlock
                    </button>
                </form>

                <p className="mt-4 text-xs text-slate-400">
                    Default PIN: 1234
                </p>
            </motion.div>
        </div>
    );
};

export default PinGate;
