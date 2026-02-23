import React, { useState, useEffect } from 'react';
import { motion } from 'framer-motion';
import { Check, Zap, Shield, Crown, CreditCard, ArrowRight } from 'lucide-react';
import { api } from '../services/api';

const Billing = () => {
    const [status, setStatus] = useState(null);
    const [loading, setLoading] = useState(false);
    const tenantId = localStorage.getItem('tenant_id');

    useEffect(() => {
        if (tenantId) {
            api.getBillingStatus(tenantId).then(setStatus).catch(console.error);
        }
    }, [tenantId]);

    const loadRazorpay = () => {
        return new Promise((resolve) => {
            const script = document.createElement('script');
            script.src = 'https://checkout.razorpay.com/v1/checkout.js';
            script.onload = () => resolve(true);
            script.onerror = () => resolve(false);
            document.body.appendChild(script);
        });
    };

    const handleUpgrade = async (plan) => {
        setLoading(true);
        try {
            const isMock = plan === 'pro' && !localStorage.getItem('razorpay_active');
            const finalPlan = isMock ? 'mock_pro' : plan;

            const res = await api.createCheckoutSession(finalPlan, tenantId);

            if (res.mock) {
                alert("Development Mode: Mock Upgrade Successful! You are now a PRO user.");
                window.location.reload();
                return;
            }

            // Real Razorpay integration
            const resScript = await loadRazorpay();
            if (!resScript) {
                alert("Razorpay SDK failed to load. Are you online?");
                setLoading(false);
                return;
            }

            const options = {
                key: res.key,
                amount: res.amount,
                currency: res.currency,
                name: "Dantewada SaaS",
                description: `Upgrade to ${plan} plan`,
                order_id: res.order_id,
                handler: function (response) {
                    alert("Payment Successful! Your subscription will be updated shortly.");
                    window.location.reload();
                },
                prefill: {
                    name: "Admin",
                    email: "admin@example.com",
                    contact: "9999999999"
                },
                theme: { color: "#4f46e5" }
            };

            const rzp = new window.Razorpay(options);
            rzp.open();
        } catch (err) {
            const msg = err.response?.data?.detail || "Error initiating payment.";
            if (msg.includes("Razorpay is not configured") && plan === 'pro') {
                if (window.confirm("Razorpay is not configured. Would you like to perform a MOCK UPGRADE for development?")) {
                    handleUpgrade('mock_pro');
                    return;
                }
            }
            alert(msg);
        } finally {
            setLoading(false);
        }
    };

    const plans = [
        {
            name: "Free",
            price: "$0",
            features: ["Up to 100 Tasks", "Basic Analytics", "1 User", "Manual Sync"],
            icon: Shield,
            color: "slate",
            premium: false,
            id: 'free'
        },
        {
            name: "Pro",
            price: "$29",
            features: ["Unlimited Tasks", "Advanced AI Summary", "Up to 10 Users", "Auto Sync every 1hr", "Priority Support"],
            icon: Zap,
            color: "indigo",
            premium: true,
            popular: true,
            id: 'pro'
        },
        {
            name: "Enterprise",
            price: "$99",
            features: ["Custom Domain", "SSO Authentication", "Unlimited Users", "Real-time Sync", "Dedicated Manager"],
            icon: Crown,
            color: "purple",
            premium: true,
            id: 'enterprise'
        }
    ];

    return (
        <div className="p-8 max-w-7xl mx-auto min-h-screen">
            <div className="flex flex-col md:flex-row justify-between items-start md:items-center mb-12 gap-6">
                <div>
                    <h1 className="text-4xl font-extrabold text-slate-900 dark:text-white mb-2">Billing & Plans</h1>
                    <p className="text-slate-500 dark:text-slate-400 text-lg">Manage your organization's subscription and scaling.</p>
                </div>
                {status && (
                    <div className="bg-indigo-50 dark:bg-indigo-900/30 border border-indigo-100 dark:border-indigo-800 p-4 px-6 rounded-2xl flex items-center gap-4">
                        <div className="bg-indigo-600 p-2 rounded-lg text-white">
                            <CreditCard size={20} />
                        </div>
                        <div>
                            <p className="text-sm text-indigo-600 dark:text-indigo-400 font-bold uppercase tracking-wider">Current Plan</p>
                            <p className="text-xl font-bold text-slate-800 dark:text-white capitalize">{status.plan} ({status.status})</p>
                        </div>
                    </div>
                )}
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-8">
                {plans.map((plan, idx) => (
                    <motion.div
                        key={idx}
                        whileHover={{ y: -8 }}
                        className={`relative bg-white dark:bg-dark-card p-8 rounded-3xl border-2 transition-all duration-300 ${plan.popular ? 'border-indigo-500 shadow-2xl shadow-indigo-500/10' : 'border-slate-100 dark:border-slate-800'
                            }`}
                    >
                        {plan.popular && (
                            <div className="absolute -top-4 left-1/2 -translate-x-1/2 bg-indigo-500 text-white text-xs font-black px-4 py-1.5 rounded-full uppercase tracking-widest">
                                Most Popular
                            </div>
                        )}

                        <div className={`inline-flex p-3 rounded-2xl mb-6 bg-${plan.color}-50 dark:bg-${plan.color}-900/30 text-${plan.color}-600`}>
                            <plan.icon size={32} />
                        </div>

                        <h2 className="text-2xl font-bold text-slate-900 dark:text-white mb-2">{plan.name}</h2>
                        <div className="flex items-baseline gap-1 mb-8">
                            <span className="text-4xl font-black text-slate-900 dark:text-white">{plan.price}</span>
                            <span className="text-slate-500 font-medium">/month</span>
                        </div>

                        <ul className="space-y-4 mb-10">
                            {plan.features.map((feature, i) => (
                                <li key={i} className="flex items-center gap-3 text-slate-600 dark:text-slate-300">
                                    <div className="bg-emerald-50 dark:bg-emerald-900/30 p-1 rounded-full text-emerald-600">
                                        <Check size={14} strokeWidth={3} />
                                    </div>
                                    <span className="font-medium">{feature}</span>
                                </li>
                            ))}
                        </ul>

                        <button
                            disabled={loading || status?.plan === plan.id}
                            onClick={() => handleUpgrade(plan.id)}
                            className={`w-full py-4 rounded-xl font-bold text-lg flex items-center justify-center gap-2 transition-all ${plan.premium
                                ? 'bg-indigo-600 hover:bg-indigo-700 text-white shadow-lg shadow-indigo-600/20'
                                : 'bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 hover:bg-slate-200'
                                } disabled:opacity-50 disabled:cursor-not-allowed active:scale-[0.98]`}
                        >
                            {status?.plan === plan.id ? 'Current Plan' : (plan.premium ? 'Upgrade Now' : 'Current Plan')}
                            {!loading && status?.plan !== plan.id && plan.premium && <ArrowRight size={20} />}
                            {loading && <div className="animate-spin rounded-full h-5 w-5 border-2 border-white border-t-transparent" />}
                        </button>
                    </motion.div>
                ))}
            </div>

            <div className="mt-16 bg-slate-100 dark:bg-slate-800/50 p-8 rounded-3xl border-2 border-dashed border-slate-200 dark:border-slate-700">
                <div className="flex flex-col md:flex-row items-center justify-between gap-8">
                    <div className="flex items-center gap-6">
                        <div className="bg-white dark:bg-dark-card p-4 rounded-2xl shadow-sm">
                            <Shield className="text-indigo-600" size={40} />
                        </div>
                        <div>
                            <h3 className="text-xl font-bold text-slate-900 dark:text-white">Secure Payments</h3>
                            <p className="text-slate-500 dark:text-slate-400">All transactions are secured and processed through Razorpay.</p>
                        </div>
                    </div>
                    <div className="flex flex-col items-center gap-2">
                        <p className="text-xs text-slate-400 font-bold uppercase tracking-widest">Supported Methods</p>
                        <div className="flex gap-4 opacity-70 grayscale hover:opacity-100 hover:grayscale-0 transition-all">
                            {/* Mock payment icons could go here */}
                            <div className="px-3 py-1 bg-white dark:bg-dark-card rounded-lg border border-slate-200 dark:border-slate-700 font-black text-slate-400">VISA</div>
                            <div className="px-3 py-1 bg-white dark:bg-dark-card rounded-lg border border-slate-200 dark:border-slate-700 font-black text-slate-400">UPI</div>
                        </div>
                    </div>
                </div>
            </div>
        </div>
    );
};

export default Billing;
