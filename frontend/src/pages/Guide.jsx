import React, { useState } from 'react';
import { motion } from 'framer-motion';
import {
    Sparkles, LayoutDashboard, ClipboardList, Building2, Map, CheckSquare,
    Calendar, FileStack, BarChart3, Users, Shield, ShieldCheck, Plug, ArrowRight,
} from 'lucide-react';
import Layout from '../components/Layout';

const Step = ({ n, children }) => (
    <li className="flex gap-3 items-start">
        <span className="shrink-0 w-6 h-6 rounded-full bg-indigo-600 text-white text-xs font-bold flex items-center justify-center mt-0.5">{n}</span>
        <span className="text-slate-600 dark:text-slate-300 text-sm leading-relaxed">{children}</span>
    </li>
);

const FeatureCard = ({ id, icon: Icon, title, adminOnly, blurb, steps }) => (
    <div id={id} className="glass-card rounded-3xl p-6 scroll-mt-24">
        <div className="flex items-center gap-3 mb-3">
            <div className="w-10 h-10 rounded-xl bg-indigo-50 dark:bg-indigo-500/10 text-indigo-600 dark:text-indigo-400 flex items-center justify-center shrink-0">
                <Icon size={20} />
            </div>
            <h3 className="text-lg font-black text-slate-800 dark:text-white">{title}</h3>
            {adminOnly && (
                <span className="text-[10px] font-bold uppercase tracking-widest px-2 py-1 rounded-full bg-slate-100 dark:bg-white/10 text-slate-500 dark:text-slate-400">
                    Admins
                </span>
            )}
        </div>
        <p className="text-sm text-slate-500 dark:text-slate-400 mb-4">{blurb}</p>
        {steps?.length > 0 && (
            <ul className="space-y-2.5">
                {steps.map((s, i) => <Step key={i} n={i + 1}>{s}</Step>)}
            </ul>
        )}
    </div>
);

const SECTIONS = [
    { id: 'overview', label: 'Overview' },
    { id: 'tasks', label: 'Tasks' },
    { id: 'departments', label: 'Departments & Reviews' },
    { id: 'field-visits', label: 'Field Visits' },
    { id: 'planner', label: 'Planner' },
    { id: 'todos', label: 'To Do List' },
    { id: 'general-info', label: 'General Info' },
    { id: 'analytics', label: 'Analytics' },
    { id: 'employees', label: 'Employees' },
    { id: 'access', label: 'Access Module' },
    { id: 'audit', label: 'Audit Log' },
    { id: 'integrations', label: 'Integrations' },
];

const Guide = () => {
    const [user] = useState(JSON.parse(localStorage.getItem('user')) || { role: 'viewer' });
    const handleLogout = () => {
        localStorage.removeItem('user');
        localStorage.removeItem('token');
        localStorage.removeItem('tenant_id');
        localStorage.removeItem('org_name');
        window.location.href = '/login';
    };

    const scrollTo = (id) => {
        document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    };

    return (
        <Layout user={user} onLogout={handleLogout}>
            <div className="max-w-4xl mx-auto space-y-8">
                <motion.div
                    initial={{ opacity: 0, y: 10 }}
                    animate={{ opacity: 1, y: 0 }}
                    className="glass-card rounded-3xl p-8"
                >
                    <div className="flex items-center gap-2 text-indigo-600 dark:text-indigo-400 font-bold text-xs uppercase tracking-widest mb-3">
                        <Sparkles size={14} /> Getting Started Guide
                    </div>
                    <h1 className="text-3xl font-black text-slate-800 dark:text-white tracking-tight mb-4">
                        Why This Platform Exists
                    </h1>
                    <div className="space-y-4 text-slate-600 dark:text-slate-300 leading-relaxed">
                        <p>
                            In most government and administrative offices, the work of following up is invisible.
                            A task raised in a meeting, a complaint from a citizen, a direction issued during a
                            review — each gets written down somewhere, but rarely in the same place, and rarely
                            with a clear owner or a deadline. Follow-up depends on someone remembering to ask
                            "what happened to that?" When they don't, the task isn't closed — it simply
                            disappears. Multiplied across hundreds of tasks a month, this is how genuine
                            complaints go unanswered, promises made in public meetings are forgotten, and
                            officers get no real visibility into what is actually overdue.
                        </p>
                        <p>
                            This platform exists to close that gap. Every task, review action point, meeting
                            outcome, and field visit finding becomes a tracked record the moment it is created —
                            with an owner, a deadline, and a status that anyone with access can see. Nothing
                            depends on memory or goodwill. Dashboards show what's overdue at a glance, the audit
                            log shows exactly what happened and when, and reminders can reach staff directly on
                            Telegram — so follow-up happens whether or not someone remembers to chase it.
                        </p>
                    </div>
                </motion.div>

                <div className="glass-card rounded-3xl p-6">
                    <h2 className="text-lg font-black text-slate-800 dark:text-white mb-4">Getting Started</h2>
                    <ul className="space-y-2.5">
                        <Step n={1}>If your organization isn't registered yet, use <strong>Create One</strong> on the login page — you'll automatically become its administrator.</Step>
                        <Step n={2}>Log in with your username and password.</Step>
                        <Step n={3}>Use the sidebar on the left to move between sections. What you see there depends on your role and the modules your administrator has given you access to.</Step>
                        <Step n={4}>If you're an administrator, open <strong>Access Module</strong> below to invite your colleagues and decide what each of them can see.</Step>
                    </ul>
                </div>

                <div>
                    <h2 className="text-lg font-black text-slate-800 dark:text-white mb-3">What You Can Do Here</h2>
                    <div className="flex flex-wrap gap-2">
                        {SECTIONS.map((s) => (
                            <button
                                key={s.id}
                                onClick={() => scrollTo(s.id)}
                                className="px-3 py-1.5 rounded-full bg-white dark:bg-white/5 border border-slate-200 dark:border-white/10 text-xs font-semibold text-slate-600 dark:text-slate-300 hover:border-indigo-300 hover:text-indigo-600 transition-colors flex items-center gap-1"
                            >
                                {s.label} <ArrowRight size={11} />
                            </button>
                        ))}
                    </div>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
                    <FeatureCard
                        id="overview" icon={LayoutDashboard} title="Overview"
                        blurb="Your daily starting point — a live summary of tasks completed, pending, and overdue, department-wise breakdowns, and an AI-generated summary of what needs attention."
                        steps={[
                            'Open Overview each morning to see what\'s overdue at a glance.',
                            'Click "Generate Summary" for a plain-language digest of active tasks, ready to hand to a superior.',
                            'Click a stat tile to jump straight to the matching filtered list on Tasks.',
                        ]}
                    />
                    <FeatureCard
                        id="tasks" icon={ClipboardList} title="Tasks"
                        blurb="The core tracker — every action item, who it's assigned to, its deadline, and its current status."
                        steps={[
                            'Click "New Task" to log a task, assign it to a department or employee, and set a deadline.',
                            'Use the filters (status, department, agency, search) to find exactly what you need.',
                            'Attach photos or documents directly on a task as proof of completion.',
                            'Mark a task complete once it\'s actually done — this is what keeps Overview accurate.',
                        ]}
                    />
                    <FeatureCard
                        id="departments" icon={Building2} title="Departments & Reviews"
                        blurb="Organize tasks by department, run structured review meetings, and turn review discussions directly into tracked tasks."
                        steps={[
                            'Add each department once, with its nodal officer and contact details.',
                            'Open a department to see its agenda items, past meetings, and document library.',
                            'Schedule a meeting, capture minutes and action points in the Meeting Workspace, and convert any point into a task in one click.',
                            'Upload orders or reports for AI-assisted analysis and automatic task suggestions.',
                        ]}
                    />
                    <FeatureCard
                        id="field-visits" icon={Map} title="Field Visits"
                        blurb="Plan village or ward visits, keep a running list of places still to be covered, and track coverage over time."
                        steps={[
                            'Add planned visits to your draft pool as they come up.',
                            'Use Planning Notes to jot down anything to check during a visit.',
                            'Mark locations as visited to keep your coverage view current.',
                        ]}
                    />
                    <FeatureCard
                        id="planner" icon={Calendar} title="Planner"
                        blurb="A weekly calendar for meetings, visits, and events, with a subscribable link for your phone's calendar app."
                        steps={[
                            'Add an event with a date, time, and department.',
                            'Subscribe to your calendar link from Apple/Google Calendar to see everything in one place.',
                            'Import events from an existing calendar using the same link.',
                        ]}
                    />
                    <FeatureCard
                        id="todos" icon={CheckSquare} title="To Do List"
                        blurb="A personal, lightweight notepad for reminders that don't yet need to be a formal task."
                        steps={[
                            'Paste or type a list — multi-line notes are split into separate to-dos automatically.',
                            'Promote any to-do into a full Task once it needs to be tracked and assigned.',
                        ]}
                    />
                    <FeatureCard
                        id="general-info" icon={FileStack} title="General Info"
                        blurb="A shared reference library for your organization or district — background information, maps, and key documents everyone should have access to."
                        steps={[
                            'Add a headline and overview describing your organization or district.',
                            'Upload reference documents and maps for your team to consult.',
                            'Use "Generate Brief" to have the platform draft a summary from your notes and documents.',
                        ]}
                    />
                    <FeatureCard
                        id="analytics" icon={BarChart3} title="Analytics"
                        blurb="A deeper, chart-based view of performance — completion rates, department comparisons, and trends over time — useful for reviews and reporting."
                    />
                    <FeatureCard
                        id="employees" icon={Users} title="Employees"
                        blurb="Your staff directory — every employee's name, designation, and department, used throughout the platform whenever a task is assigned."
                    />
                    <FeatureCard
                        id="access" icon={Shield} title="Access Module" adminOnly
                        blurb="Control who can log in to your organization and what they're allowed to see."
                        steps={[
                            'Click "Add Member" to invite an existing user or create a new account for a colleague.',
                            'Choose a role — Viewer, Manager, or Admin — and tick which modules they should see.',
                            'Remove access instantly for anyone who no longer needs it.',
                        ]}
                    />
                    <FeatureCard
                        id="audit" icon={ShieldCheck} title="Audit Log" adminOnly
                        blurb="A complete history of every task change — who created, updated, or completed what, and when. Use it to answer 'what actually happened here?' without relying on memory."
                    />
                    <FeatureCard
                        id="integrations" icon={Plug} title="Integrations — Telegram Bot & AI" adminOnly
                        blurb="Connect a Telegram bot so your team can create and update tasks by simply messaging it, and add an AI key to unlock document analysis and summaries."
                        steps={[
                            'Go to Settings → Integrations and follow the two short setup guides on that page.',
                            'Once connected, message your bot in plain language — e.g. "Fix the borewell in Ward 5, assign to PHE, urgent" — and it creates the task for you.',
                        ]}
                    />
                </div>

                <div className="glass-card rounded-3xl p-6 text-center">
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
