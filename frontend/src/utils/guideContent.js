// Single source of truth for both the on-screen Guide page and the
// downloadable PDF generated from it (see pages/Guide.jsx) — keeps the two
// from drifting apart as features change.

export const VISION_PARAGRAPHS = [
    "In most government and administrative offices, the work of following up is invisible. A task raised in a meeting, a complaint from a citizen, a direction issued during a review — each gets written down somewhere, but rarely in the same place, and rarely with a clear owner or a deadline. Follow-up depends on someone remembering to ask \"what happened to that?\" When they don't, the task isn't closed — it simply disappears. Multiplied across hundreds of tasks a month, this is how genuine complaints go unanswered, promises made in public meetings are forgotten, and officers get no real visibility into what is actually overdue.",
    "This platform exists to close that gap. Every task, review action point, meeting outcome, and field visit finding becomes a tracked record the moment it is created — with an owner, a deadline, and a status that anyone with access can see. Nothing depends on memory or goodwill.",
];

export const AI_TELEGRAM_HIGHLIGHT = {
    title: "The Fastest Way In: Telegram + AI",
    body: "The single biggest difference from a paper register or a spreadsheet is how little effort it takes to log a task in the first place. Connect a Telegram bot to your organization (Settings > Integrations), and any staff member can simply send it a photo of a complaint letter, a voice note describing a problem, or a one-line message like \"Fix the borewell in Ward 5, assign to PHE, urgent\" — the bot reads it, classifies it, works out the department and priority, and creates a fully-formed task automatically. No form to fill in, no app to open. The same AI connection also reads uploaded documents during department reviews and drafts summaries, so staff spend their time acting on information instead of typing it up.",
};

export const GETTING_STARTED_STEPS = [
    "If your organization isn't registered yet, use Create One on the login page — you'll automatically become its administrator.",
    "Log in with your username and password.",
    "Use the sidebar on the left to move between sections. What you see there depends on your role and the modules your administrator has given you access to.",
    "If you're an administrator, open Access Module to invite your colleagues and decide what each of them can see, and open Integrations to connect your Telegram bot and AI key.",
];

export const FEATURES = [
    {
        id: 'overview', title: 'Overview',
        blurb: "Your daily starting point — a live summary of tasks completed, pending, and overdue, department-wise breakdowns, and an AI-generated summary of what needs attention.",
        steps: [
            'Open Overview each morning to see what\'s overdue at a glance.',
            'Click "Generate Summary" for a plain-language digest of active tasks, ready to hand to a superior.',
            'Click a stat tile to jump straight to the matching filtered list on Tasks.',
        ],
    },
    {
        id: 'tasks', title: 'Tasks',
        blurb: "The core tracker — every action item, who it's assigned to, its deadline, and its current status. Tasks can be created here directly, or automatically from a Telegram message, a review action point, or a field visit finding.",
        steps: [
            'Click "New Task" to log a task, assign it to a department or employee, and set a deadline.',
            'Use the filters (status, department, agency, search) to find exactly what you need.',
            'Attach photos or documents directly on a task as proof of completion.',
            'Mark a task complete once it\'s actually done — this is what keeps Overview accurate.',
        ],
    },
    {
        id: 'departments', title: 'Departments & Reviews',
        blurb: "Organize tasks by department, run structured review meetings, and turn review discussions and meeting minutes directly into tracked tasks.",
        steps: [
            'Add each department once, with its nodal officer and contact details.',
            'Open a department to see its agenda items, past meetings, and document library.',
            'Schedule a meeting, capture minutes and action points in the Meeting Workspace, and convert any point into a task in one click.',
            'Upload orders or reports for AI-assisted analysis and automatic task suggestions.',
        ],
    },
    {
        id: 'field-visits', title: 'Field Visits',
        blurb: "Plan village or ward visits, keep a running list of places still to be covered, and track coverage over time.",
        steps: [
            'Add planned visits to your draft pool as they come up.',
            'Use Planning Notes to jot down anything to check during a visit.',
            'Mark locations as visited to keep your coverage view current.',
        ],
    },
    {
        id: 'planner', title: 'Planner',
        blurb: "A weekly calendar for meetings, visits, and events, with a subscribable link for your phone's calendar app.",
        steps: [
            'Add an event with a date, time, and department.',
            'Subscribe to your calendar link from Apple/Google Calendar to see everything in one place.',
            'Import events from an existing calendar using the same link.',
        ],
    },
    {
        id: 'todos', title: 'To Do List',
        blurb: "A personal, lightweight notepad for reminders that don't yet need to be a formal task.",
        steps: [
            'Paste or type a list — multi-line notes are split into separate to-dos automatically.',
            'Promote any to-do into a full Task once it needs to be tracked and assigned.',
        ],
    },
    {
        id: 'general-info', title: 'General Info',
        blurb: "A shared reference library for your organization or district — background information, maps, and key documents everyone should have access to.",
        steps: [
            'Add a headline and overview describing your organization or district.',
            'Upload reference documents and maps for your team to consult.',
            'Use "Generate Brief" to have the platform draft a summary from your notes and documents.',
        ],
    },
    {
        id: 'analytics', title: 'Analytics',
        blurb: "A deeper, chart-based view of performance — completion rates, department comparisons, and trends over time — useful for reviews and reporting.",
        steps: [],
    },
    {
        id: 'employees', title: 'Employees',
        blurb: "Your staff directory — every employee's name, designation, and department, used throughout the platform whenever a task is assigned.",
        steps: [],
    },
    {
        id: 'access', title: 'Access Module', adminOnly: true,
        blurb: "Control who can log in to your organization and what they're allowed to see.",
        steps: [
            'Click "Add Member" to invite an existing user or create a new account for a colleague.',
            'Choose a role — Viewer, Manager, or Admin — and tick which modules they should see.',
            'Remove access instantly for anyone who no longer needs it.',
        ],
    },
    {
        id: 'audit', title: 'Audit Log', adminOnly: true,
        blurb: "A complete history of every task change — who created, updated, or completed what, and when. Use it to answer 'what actually happened here?' without relying on memory.",
        steps: [],
    },
    {
        id: 'integrations', title: 'Integrations — Telegram Bot & AI', adminOnly: true,
        blurb: "Connect a Telegram bot so your team can create and update tasks by simply messaging it, and add an AI key to unlock document analysis and summaries.",
        steps: [
            'Go to Settings > Integrations and follow the two short setup guides on that page.',
            'Once connected, message your bot in plain language, send it a photo, or send a voice note — it creates the task for you automatically.',
        ],
    },
];
