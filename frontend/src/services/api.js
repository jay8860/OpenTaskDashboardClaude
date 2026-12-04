import axios from 'axios';

// In production (single service), use relative path. In dev, use localhost:8002 for SaaS.
const BASE_URL = import.meta.env.VITE_API_URL || (import.meta.env.PROD ? '' : 'http://127.0.0.1:8002');
const API_URL = `${BASE_URL}/api/tasks`;
const EMP_URL = `${BASE_URL}/api/employees`;
const AUTH_URL = `${BASE_URL}/api/auth`;
const SAAS_URL = `${BASE_URL}/api/saas`;
const BILLING_URL = `${BASE_URL}/api/billing`;
const DEPT_URL = `${BASE_URL}/api/departments`;
const REVIEWS_URL = `${BASE_URL}/api/reviews`;
const TODOS_URL = `${BASE_URL}/api/todos`;
const ANALYTICS_URL = `${BASE_URL}/api/analytics`;
const PLANNER_URL = `${BASE_URL}/api/planner`;
const FIELD_VISITS_URL = `${BASE_URL}/api/field-visits`;
const GENERAL_INFO_URL = `${BASE_URL}/api/general-info`;
const BACKUP_URL = `${BASE_URL}/api/backup`;
const AUDIT_URL = `${BASE_URL}/api/audit`;

// Axios Instance with Interceptors
const instance = axios.create({
    baseURL: BASE_URL
});

instance.interceptors.request.use(config => {
    const token = localStorage.getItem('token');
    const tenantId = localStorage.getItem('tenant_id');

    if (token) {
        config.headers.Authorization = `Bearer ${token}`;
    }
    if (tenantId) {
        config.headers['X-Tenant-ID'] = tenantId;
    }
    return config;
});

// If the backend rejects the JWT (expired/invalid), force a fresh login
// rather than letting every page's own catch block show a confusing error.
instance.interceptors.response.use(
    (response) => response,
    async (error) => {
        const status = error?.response?.status;
        const data = error?.response?.data;
        const detail = typeof data?.detail === 'string' ? data.detail : '';
        const isAuthError = status === 401 && (
            detail === 'Invalid or expired token' ||
            detail === 'Invalid token payload' ||
            detail === 'User not found or inactive' ||
            detail === 'Unauthorized' ||
            detail === ''
        );
        if (isAuthError && typeof window !== 'undefined' && !window.location.pathname.startsWith('/login')) {
            localStorage.removeItem('token');
            localStorage.removeItem('user');
            window.location.assign('/login');
        }
        return Promise.reject(error);
    }
);

const appendFiles = (formData, fileOrFiles) => {
    const files = Array.isArray(fileOrFiles) ? fileOrFiles : [fileOrFiles];
    files.filter(Boolean).forEach((file) => {
        formData.append('files', file);
    });
};

export const api = {
    // --- Generic ---
    get: async (url) => {
        const response = await instance.get(url);
        return response.data;
    },
    post: async (url, data) => {
        const response = await instance.post(url, data);
        return response.data;
    },
    put: async (url, data) => {
        const response = await instance.put(url, data);
        return response.data;
    },
    delete: async (url) => {
        const response = await instance.delete(url);
        return response.data;
    },

    // --- Auth ---
    login: async (credentials) => {
        const response = await instance.post(`${AUTH_URL}/login`, credentials);
        return response.data;
    },

    forgotPassword: async (email) => {
        const response = await instance.post(`${AUTH_URL}/forgot-password`, { email });
        return response.data;
    },

    resetPassword: async (data) => {
        // data: { token, new_password }
        const response = await instance.post(`${AUTH_URL}/reset-password`, data);
        return response.data;
    },

    // --- Tasks ---
    getTasks: async (filters = {}) => {
        const params = new URLSearchParams();
        if (filters.department_id) params.append('department_id', filters.department_id);
        if (filters.agency) params.append('agency', filters.agency);
        if (filters.status) params.append('status', filters.status);
        if (filters.priority) params.append('priority', filters.priority);
        if (filters.is_today !== undefined) params.append('is_today', filters.is_today);
        if (filters.is_pinned !== undefined) params.append('is_pinned', filters.is_pinned);
        if (filters.has_attachments !== undefined) params.append('has_attachments', filters.has_attachments);
        if (filters.search) params.append('search', filters.search);
        if (filters.sortBy) params.append('sort_by', filters.sortBy);
        if (filters.sortDir) params.append('sort_dir', filters.sortDir);
        params.append('t', Date.now());

        const response = await instance.get(`${API_URL}/?${params.toString()}`);
        return response.data;
    },

    getStats: async () => {
        const response = await instance.get(`${API_URL}/stats`);
        return response.data;
    },
    getTaskStats: async () => {
        const response = await instance.get(`${API_URL}/stats`);
        return response.data;
    },

    getAgencies: async () => {
        const response = await instance.get(`${API_URL}/agencies`);
        return response.data;
    },

    createTask: async (taskData) => {
        const response = await instance.post(`${API_URL}/`, taskData);
        return response.data;
    },

    updateTask: async (taskId, updates) => {
        const response = await instance.put(`${API_URL}/${taskId}`, updates);
        return response.data;
    },

    bulkUpdateTasks: async (updates) => {
        const response = await instance.put(`${API_URL}/bulk/update`, { updates });
        return response.data;
    },

    deleteTask: async (taskId) => {
        const response = await instance.delete(`${API_URL}/${taskId}`);
        return response.data;
    },

    getExecutiveSummary: async () => {
        const response = await instance.get(`${API_URL}/executive-summary`);
        return response.data;
    },

    uploadTaskImage: async (taskId, file) => {
        const fd = new FormData();
        fd.append('image', file);
        const response = await instance.post(`${API_URL}/${taskId}/upload-image`, fd, { headers: { 'Content-Type': 'multipart/form-data' } });
        return response.data;
    },

    getTaskAttachments: async (taskId) => {
        const response = await instance.get(`${API_URL}/${taskId}/attachments`);
        return response.data;
    },

    uploadTaskAttachments: async (taskId, fileOrFiles) => {
        const fd = new FormData();
        appendFiles(fd, fileOrFiles);
        const response = await instance.post(`${API_URL}/${taskId}/attachments`, fd, { headers: { 'Content-Type': 'multipart/form-data' } });
        return response.data;
    },

    deleteTaskAttachment: async (attachmentId) => {
        const response = await instance.delete(`${API_URL}/attachments/${attachmentId}`);
        return response.data;
    },

    // --- Employees ---
    getEmployees: async (filters = {}) => {
        const params = new URLSearchParams();
        if (filters.department_id) params.append('department_id', filters.department_id);
        if (filters.search) params.append('search', filters.search);
        params.append('t', Date.now());
        const response = await instance.get(`${EMP_URL}/?${params.toString()}`);
        return response.data;
    },

    createEmployee: async (data) => {
        const response = await instance.post(`${EMP_URL}/`, data);
        return response.data;
    },

    updateEmployee: async (id, data) => {
        const response = await instance.put(`${EMP_URL}/${id}`, data);
        return response.data;
    },

    deleteEmployee: async (id) => {
        const response = await instance.delete(`${EMP_URL}/${id}`);
        return response.data;
    },

    // --- SaaS / Organization ---
    register: async (orgData) => {
        const response = await instance.post(`${SAAS_URL}/register`, orgData);
        return response.data;
    },

    getSchema: async (tenantId) => {
        const response = await instance.get(`${SAAS_URL}/organization/${tenantId}/schema`);
        return response.data;
    },

    updateSchema: async (tenantId, formSchema) => {
        const response = await instance.put(`${SAAS_URL}/organization/${tenantId}/schema`, { form_schema: formSchema });
        return response.data;
    },

    // --- Organization Members (per-org staff/access, org-admin only) ---
    getOrgMembers: async (tenantId) => {
        const response = await instance.get(`${SAAS_URL}/organization/${tenantId}/members`);
        return response.data;
    },

    addOrgMember: async (tenantId, data) => {
        const response = await instance.post(`${SAAS_URL}/organization/${tenantId}/members`, data);
        return response.data;
    },

    updateOrgMember: async (tenantId, userId, data) => {
        const response = await instance.put(`${SAAS_URL}/organization/${tenantId}/members/${userId}`, data);
        return response.data;
    },

    removeOrgMember: async (tenantId, userId) => {
        const response = await instance.delete(`${SAAS_URL}/organization/${tenantId}/members/${userId}`);
        return response.data;
    },

    getAvailableModules: () => ([
        { key: 'overview', label: 'Overview' },
        { key: 'tasks', label: 'Tasks' },
        { key: 'analytics', label: 'Analytics' },
        { key: 'employees', label: 'Employees' },
        { key: 'departments', label: 'Departments' },
        { key: 'reviews', label: 'Reviews' },
        { key: 'todos', label: 'Todos' },
        { key: 'planner', label: 'Planner' },
        { key: 'field_visits', label: 'Field Visits' },
        { key: 'general_info', label: 'General Info' },
        { key: 'integrations', label: 'Integrations' },
    ]),

    // --- Superadmin (platform-wide, across every tenant) ---
    getTenants: async () => {
        const response = await instance.get(`${SAAS_URL}/admin/tenants`);
        return response.data;
    },

    createTenant: async (orgData) => {
        const response = await instance.post(`${SAAS_URL}/admin/tenants`, orgData);
        return response.data;
    },

    getAdminCredentials: async () => {
        const response = await instance.get(`${SAAS_URL}/admin/credentials`);
        return response.data;
    },

    setAdminPassword: async (userId, newPassword) => {
        const response = await instance.put(`${SAAS_URL}/admin/credentials`, { user_id: userId, new_password: newPassword });
        return response.data;
    },

    deleteTenant: async (tenantId) => {
        const response = await instance.delete(`${SAAS_URL}/admin/tenant/${tenantId}`);
        return response.data;
    },

    getTenantDetails: async (tenantId) => {
        const response = await instance.get(`${SAAS_URL}/admin/tenant/${tenantId}`);
        return response.data;
    },

    // --- Billing ---
    createCheckoutSession: async (plan, tenantId) => {
        const response = await instance.post(`${BILLING_URL}/create-checkout-session`, { plan, tenant_id: tenantId });
        return response.data;
    },

    getBillingStatus: async (tenantId) => {
        const response = await instance.get(`${BILLING_URL}/status/${tenantId}`);
        return response.data;
    },

    // --- Me / module access ---
    getMe: async () => {
        const response = await instance.get(`${AUTH_URL}/me`);
        return response.data;
    },

    // --- Departments ---
    getDepartments: async () => (await instance.get(`${DEPT_URL}/`)).data,
    createDepartment: async (data) => (await instance.post(`${DEPT_URL}/`, data)).data,
    getDepartment: async (id) => (await instance.get(`${DEPT_URL}/${id}`)).data,
    updateDepartment: async (id, data) => (await instance.put(`${DEPT_URL}/${id}`, data)).data,
    deleteDepartment: async (id) => (await instance.delete(`${DEPT_URL}/${id}`)).data,

    // --- Department Documents ---
    getDepartmentDocuments: async (deptId) => (await instance.get(`${DEPT_URL}/${deptId}/documents`)).data,
    uploadDepartmentDocument: async (deptId, fileOrFiles) => {
        const fd = new FormData();
        appendFiles(fd, fileOrFiles);
        return (await instance.post(`${DEPT_URL}/${deptId}/documents`, fd, { headers: { 'Content-Type': 'multipart/form-data' } })).data;
    },
    getDepartmentDocument: async (deptId, docId) => (await instance.get(`${DEPT_URL}/${deptId}/documents/${docId}`)).data,
    analyzeDepartmentDocument: async (deptId, docId, data) => (await instance.post(`${DEPT_URL}/${deptId}/documents/${docId}/analyze`, data)).data,
    suggestTasksFromDepartmentDocument: async (deptId, docId, data = {}) => (await instance.post(`${DEPT_URL}/${deptId}/documents/${docId}/task-suggestions`, data)).data,
    compareDepartmentDocumentAnalyses: async (deptId, data) => (await instance.post(`${DEPT_URL}/${deptId}/documents/compare-analysis`, data)).data,
    deleteDepartmentDocument: async (deptId, docId) => (await instance.delete(`${DEPT_URL}/${deptId}/documents/${docId}`)).data,
    downloadDepartmentDocument: async (deptId, docId) => instance.get(`${DEPT_URL}/${deptId}/documents/${docId}/download`, { responseType: 'blob' }),

    // --- Agenda Points ---
    getAgenda: async (deptId) => (await instance.get(`${DEPT_URL}/${deptId}/agenda`)).data,
    getAgendaPoints: async (deptId) => (await instance.get(`${DEPT_URL}/${deptId}/agenda`)).data,
    createAgendaPoint: async (deptId, data) => (await instance.post(`${DEPT_URL}/${deptId}/agenda`, data)).data,
    updateAgendaPoint: async (deptId, apId, data) => (await instance.put(`${DEPT_URL}/${deptId}/agenda/${apId}`, data)).data,
    deleteAgendaPoint: async (deptId, apId) => (await instance.delete(`${DEPT_URL}/${deptId}/agenda/${apId}`)).data,
    bulkUpdateAgendaPoints: async (deptId, data) => (await instance.post(`${DEPT_URL}/${deptId}/agenda/bulk-update`, data)).data,
    bulkCreateAgendaPoints: async (deptId, data) => (await instance.post(`${DEPT_URL}/${deptId}/agenda/bulk-create`, data)).data,
    bulkDeleteAgendaPoints: async (deptId, data) => (await instance.post(`${DEPT_URL}/${deptId}/agenda/bulk-delete`, data)).data,

    // --- Department Meetings ---
    getMeetings: async (deptId) => (await instance.get(`${DEPT_URL}/${deptId}/meetings`)).data,
    getDepartmentMeetingsOverview: async () => (await instance.get(`${DEPT_URL}/overview/meetings`)).data,
    createMeeting: async (deptId, data) => (await instance.post(`${DEPT_URL}/${deptId}/meetings`, data)).data,
    updateMeeting: async (deptId, meetingId, data) => (await instance.put(`${DEPT_URL}/${deptId}/meetings/${meetingId}`, data)).data,
    deleteMeeting: async (deptId, meetingId) => (await instance.delete(`${DEPT_URL}/${deptId}/meetings/${meetingId}`)).data,
    getMeetingDocuments: async (deptId, meetingId) => (await instance.get(`${DEPT_URL}/${deptId}/meetings/${meetingId}/documents`)).data,
    uploadMeetingDocument: async (deptId, meetingId, fileOrFiles) => {
        const fd = new FormData();
        appendFiles(fd, fileOrFiles);
        return (await instance.post(`${DEPT_URL}/${deptId}/meetings/${meetingId}/documents`, fd, { headers: { 'Content-Type': 'multipart/form-data' } })).data;
    },
    getMeetingDocument: async (deptId, meetingId, docId) => (await instance.get(`${DEPT_URL}/${deptId}/meetings/${meetingId}/documents/${docId}`)).data,
    analyzeMeetingDocument: async (deptId, meetingId, docId, data) => (await instance.post(`${DEPT_URL}/${deptId}/meetings/${meetingId}/documents/${docId}/analyze`, data)).data,
    suggestTasksFromMeetingDocument: async (deptId, meetingId, docId, data = {}) => (await instance.post(`${DEPT_URL}/${deptId}/meetings/${meetingId}/documents/${docId}/task-suggestions`, data)).data,
    deleteMeetingDocument: async (deptId, meetingId, docId) => (await instance.delete(`${DEPT_URL}/${deptId}/meetings/${meetingId}/documents/${docId}`)).data,
    downloadMeetingDocument: async (deptId, meetingId, docId) => instance.get(`${DEPT_URL}/${deptId}/meetings/${meetingId}/documents/${docId}/download`, { responseType: 'blob' }),
    suggestTasksFromMeetingWorkspace: async (deptId, meetingId, data = {}) => (await instance.post(`${DEPT_URL}/${deptId}/meetings/${meetingId}/task-suggestions`, data)).data,
    confirmTaskSuggestions: async (deptId, data) => (await instance.post(`${DEPT_URL}/${deptId}/task-suggestions/confirm`, data)).data,

    // --- Department Data Grid ---
    getDataGrid: async (deptId) => (await instance.get(`${DEPT_URL}/${deptId}/datagrid`)).data,
    updateDataGrid: async (deptId, data) => (await instance.put(`${DEPT_URL}/${deptId}/datagrid`, data)).data,

    // --- Reviews (programs / sessions / action points / checklists) ---
    getReviewPrograms: async (departmentId) => (await instance.get(`${REVIEWS_URL}/programs`, { params: departmentId ? { department_id: departmentId } : {} })).data,
    getPrograms: async (departmentId) => (await instance.get(`${REVIEWS_URL}/programs`, { params: departmentId ? { department_id: departmentId } : {} })).data,
    createReviewProgram: async (data) => (await instance.post(`${REVIEWS_URL}/programs`, data)).data,
    createProgram: async (data) => (await instance.post(`${REVIEWS_URL}/programs`, data)).data,
    updateProgram: async (id, data) => (await instance.put(`${REVIEWS_URL}/programs/${id}`, data)).data,
    deleteProgram: async (id) => (await instance.delete(`${REVIEWS_URL}/programs/${id}`)).data,

    getReviewSessions: async (programId) => (await instance.get(`${REVIEWS_URL}/sessions`, { params: programId ? { program_id: programId } : {} })).data,
    getSessions: async (programId) => (await instance.get(`${REVIEWS_URL}/sessions`, { params: programId ? { program_id: programId } : {} })).data,
    createReviewSession: async (data) => (await instance.post(`${REVIEWS_URL}/sessions`, data)).data,
    createSession: async (data) => (await instance.post(`${REVIEWS_URL}/sessions`, data)).data,
    getReviewSession: async (id) => (await instance.get(`${REVIEWS_URL}/sessions/${id}`)).data,
    getSession: async (id) => (await instance.get(`${REVIEWS_URL}/sessions/${id}`)).data,
    updateReviewSession: async (id, data) => (await instance.put(`${REVIEWS_URL}/sessions/${id}`, data)).data,
    updateSession: async (id, data) => (await instance.put(`${REVIEWS_URL}/sessions/${id}`, data)).data,
    deleteSession: async (id) => (await instance.delete(`${REVIEWS_URL}/sessions/${id}`)).data,

    createActionPoint: async (data) => (await instance.post(`${REVIEWS_URL}/action-points`, data)).data,
    updateActionPoint: async (id, data) => (await instance.put(`${REVIEWS_URL}/action-points/${id}`, data)).data,
    deleteActionPoint: async (id) => (await instance.delete(`${REVIEWS_URL}/action-points/${id}`)).data,
    createTaskFromActionPoint: async (id) => (await instance.post(`${REVIEWS_URL}/action-points/${id}/create-task`)).data,

    getChecklistTemplates: async (programId) => (await instance.get(`${REVIEWS_URL}/checklist-templates/${programId}`)).data,
    createChecklistTemplate: async (data) => (await instance.post(`${REVIEWS_URL}/checklist-templates`, data)).data,
    deleteChecklistTemplate: async (id) => (await instance.delete(`${REVIEWS_URL}/checklist-templates/${id}`)).data,
    updateChecklistResponse: async (id, data) => (await instance.put(`${REVIEWS_URL}/checklist-responses/${id}`, data)).data,

    // --- Todos ---
    getTodos: async (status) => (await instance.get(`${TODOS_URL}/`, { params: status ? { status } : {} })).data,
    createTodo: async (data) => (await instance.post(`${TODOS_URL}/`, data)).data,
    updateTodo: async (id, data) => (await instance.put(`${TODOS_URL}/${id}`, data)).data,
    deleteTodo: async (id) => (await instance.delete(`${TODOS_URL}/${id}`)).data,
    convertTodoToTask: async (id, data) => (await instance.post(`${TODOS_URL}/${id}/convert-to-task`, data || {})).data,
    importTodosFromText: async (data) => (await instance.post(`${TODOS_URL}/import-text`, data)).data,
    reorderTodos: async (ordered_ids = []) => (await instance.post(`${TODOS_URL}/reorder`, { ordered_ids })).data,

    // --- Analytics ---
    getTaskAnalytics: async () => (await instance.get(`${ANALYTICS_URL}/tasks`)).data,
    getDashboardOverview: async (startDate, endDate) => {
        const params = new URLSearchParams();
        if (startDate) params.append('start_date', startDate);
        if (endDate) params.append('end_date', endDate);
        params.append('t', Date.now());
        return (await instance.get(`${ANALYTICS_URL}/dashboard?${params.toString()}`)).data;
    },

    // --- Audit ---
    getAuditAdmin: async (filters = {}) => {
        const params = new URLSearchParams();
        if (filters.start_date) params.append('start_date', filters.start_date);
        if (filters.end_date) params.append('end_date', filters.end_date);
        if (filters.action) params.append('action', filters.action);
        if (filters.actor) params.append('actor', filters.actor);
        if (filters.q) params.append('q', filters.q);
        if (filters.limit) params.append('limit', String(filters.limit));
        return (await instance.get(`${AUDIT_URL}/admin?${params.toString()}`)).data;
    },
    getAuditMe: async (limit = 100) => (await instance.get(`${AUDIT_URL}/me?limit=${limit}`)).data,

    // --- Integrations (Telegram / Gemini, per-org) ---
    getIntegrations: async () => (await instance.get(`${SAAS_URL}/organization/integrations`)).data,
    updateIntegrations: async (data) => (await instance.put(`${SAAS_URL}/organization/integrations`, data)).data,
    verifyGemini: async () => (await instance.post(`${SAAS_URL}/organization/integrations/verify-gemini`)).data,

    // --- Planner ---
    getPlannerEvents: async (startDate, endDate) => (await instance.get(`${PLANNER_URL}/`, { params: { start_date: startDate, end_date: endDate } })).data,
    createPlannerEvent: async (data) => (await instance.post(`${PLANNER_URL}/`, data)).data,
    updatePlannerEvent: async (id, data) => (await instance.put(`${PLANNER_URL}/${id}`, data)).data,
    deletePlannerEvent: async (id) => (await instance.delete(`${PLANNER_URL}/${id}`)).data,
    getPlannerSettings: async () => (await instance.get(`${PLANNER_URL}/settings`)).data,
    updatePlannerSettings: async (data) => (await instance.put(`${PLANNER_URL}/settings`, data)).data,
    rotatePlannerExportToken: async () => (await instance.post(`${PLANNER_URL}/settings/rotate-export-token`)).data,
    syncPlannerIcs: async (data) => (await instance.post(`${PLANNER_URL}/sync-ics`, data || {})).data,
    getPlannerIcsUrl: (tenantId, token) => `${PLANNER_URL}/export.ics?tenant_id=${tenantId}&token=${token}`,

    // --- Field Visits ---
    getFieldVisitDrafts: async () => (await instance.get(`${FIELD_VISITS_URL}/drafts`)).data,
    getFieldVisitDraft: async (id) => (await instance.get(`${FIELD_VISITS_URL}/drafts/${id}`)).data,
    createFieldVisitDraft: async (data) => (await instance.post(`${FIELD_VISITS_URL}/drafts`, data)).data,
    updateFieldVisitDraft: async (id, data) => (await instance.put(`${FIELD_VISITS_URL}/drafts/${id}`, data)).data,
    deleteFieldVisitDraft: async (id) => (await instance.delete(`${FIELD_VISITS_URL}/drafts/${id}`)).data,
    reorderFieldVisitDrafts: async (ordered_ids = []) => (await instance.post(`${FIELD_VISITS_URL}/drafts/reorder`, { ordered_ids })).data,
    getFieldVisitPlanningNotes: async () => (await instance.get(`${FIELD_VISITS_URL}/planning-notes`)).data,
    getFieldVisitPlanningNoteItems: async () => (await instance.get(`${FIELD_VISITS_URL}/planning-notes/items`)).data,
    updateFieldVisitPlanningNotes: async (data) => (await instance.put(`${FIELD_VISITS_URL}/planning-notes`, data)).data,
    getFieldVisitCoverage: async (district) => (await instance.get(`${FIELD_VISITS_URL}/coverage`, { params: district ? { district } : {} })).data,
    markGPVisited: async (data) => (await instance.post(`${FIELD_VISITS_URL}/coverage/mark-visited`, data)).data,
    markFieldVisitCoverage: async (data) => (await instance.post(`${FIELD_VISITS_URL}/coverage/mark-visited`, data)).data,
    clearFieldVisitCoverage: async (data) => (await instance.post(`${FIELD_VISITS_URL}/coverage/clear-visits`, data)).data,
    bulkUpsertGramPanchayats: async (items = []) => (await instance.post(`${FIELD_VISITS_URL}/gram-panchayats/bulk-upsert`, { items })).data,
    replaceGramPanchayatsMaster: async ({ items = [], home_base = '' } = {}) => (await instance.post(`${FIELD_VISITS_URL}/gram-panchayats/replace-master`, { items, home_base })).data,
    getFieldVisitSuggestions: async (data) => (await instance.post(`${FIELD_VISITS_URL}/suggestions`, data || {})).data,

    // Appends deduped lines to the planning-notes free-text field — used by
    // Tasks.jsx and Todos.jsx to push a task/todo's title into field-visit
    // planning notes without a dedicated backend endpoint for it.
    appendFieldVisitPlanningNoteLines: async (lines = []) => {
        const incoming = (lines || [])
            .map((line) => String(line || '').trim())
            .filter(Boolean);
        const existingRes = await instance.get(`${FIELD_VISITS_URL}/planning-notes`);
        const existing = existingRes.data || {};
        if (!incoming.length) return existing;

        const existingLines = String(existing.note_text || '')
            .split('\n')
            .map((line) => line.trim())
            .filter(Boolean);
        const seen = new Set(existingLines.map((line) => line.toLowerCase()));
        const appended = [];
        incoming.forEach((line) => {
            const key = line.toLowerCase();
            if (seen.has(key)) return;
            seen.add(key);
            appended.push(line);
        });
        if (!appended.length) return existing;

        const payload = {
            note_text: [...existingLines, ...appended].join('\n'),
            home_base: existing.home_base || 'Collectorate',
        };
        const response = await instance.put(`${FIELD_VISITS_URL}/planning-notes`, payload);
        return response.data;
    },

    // --- General Info ---
    getGeneralInfo: async () => (await instance.get(`${GENERAL_INFO_URL}/`)).data,
    updateGeneralInfoProfile: async (data) => (await instance.put(`${GENERAL_INFO_URL}/profile`, data)).data,
    createGeneralInfoLink: async (data) => (await instance.post(`${GENERAL_INFO_URL}/links`, data)).data,
    uploadGeneralInfoDocument: async (formData) => (await instance.post(`${GENERAL_INFO_URL}/documents`, formData, { headers: { 'Content-Type': 'multipart/form-data' } })).data,
    uploadGeneralInfoDocuments: async (fileOrFiles, options = {}) => {
        const fd = new FormData();
        appendFiles(fd, fileOrFiles);
        if (options.title) fd.append('title', options.title);
        if (options.category) fd.append('category', options.category);
        if (options.is_map !== undefined) fd.append('is_map', String(options.is_map));
        return (await instance.post(`${GENERAL_INFO_URL}/documents`, fd, { headers: { 'Content-Type': 'multipart/form-data' } })).data;
    },
    analyzeGeneralInfoDocument: async (docId, data) => (await instance.post(`${GENERAL_INFO_URL}/documents/${docId}/analyze`, data || {})).data,
    downloadGeneralInfoDocument: async (docId) => instance.get(`${GENERAL_INFO_URL}/documents/${docId}/download`, { responseType: 'blob' }),
    deleteGeneralInfoDocument: async (docId) => (await instance.delete(`${GENERAL_INFO_URL}/documents/${docId}`)).data,
    generateGeneralInfoBrief: async (data) => (await instance.post(`${GENERAL_INFO_URL}/generate-brief`, data || {})).data,

    // --- Backup ---
    exportBackup: async () => (await instance.get(`${BACKUP_URL}/export`, { responseType: 'blob' })).data,
    downloadBackup: async () => instance.get(`${BACKUP_URL}/export`, { responseType: 'blob' }),
};
