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

    getHint: async (username) => {
        const response = await instance.get(`${AUTH_URL}/hint/${username}`);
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
        if (filters.agency) params.append('agency', filters.agency);
        if (filters.status) params.append('status', filters.status);
        if (filters.search) params.append('search', filters.search);
        if (filters.sortBy) params.append('sort_by', filters.sortBy);

        const response = await instance.get(`${API_URL}/?${params.toString()}`);
        return response.data;
    },

    getStats: async () => {
        const response = await instance.get(`${API_URL}/stats`);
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

    deleteTask: async (taskId) => {
        const response = await instance.delete(`${API_URL}/${taskId}`);
        return response.data;
    },

    getExecutiveSummary: async () => {
        const response = await instance.get(`${API_URL}/executive-summary`);
        return response.data;
    },

    // --- Employees ---
    getEmployees: async () => {
        const response = await instance.get(`${EMP_URL}/`);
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

    // --- SaaS ---
    register: async (orgData) => {
        const response = await instance.post(`${SAAS_URL}/register`, orgData);
        return response.data;
    },

    getSchema: async (tenantId) => {
        const response = await instance.get(`${SAAS_URL}/organization/${tenantId}/schema`);
        return response.data;
    },

    getTenants: async () => {
        const response = await instance.get(`${SAAS_URL}/admin/tenants`);
        return response.data;
    },

    createTenant: async (orgData) => {
        const response = await instance.post(`${SAAS_URL}/admin/tenants`, orgData);
        return response.data;
    },

    deleteTenant: async (tenantId) => {
        const response = await instance.delete(`${SAAS_URL}/admin/tenant/${tenantId}`);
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
    getAgenda: async (deptId) => (await instance.get(`${DEPT_URL}/${deptId}/agenda`)).data,
    createAgendaPoint: async (deptId, data) => (await instance.post(`${DEPT_URL}/${deptId}/agenda`, data)).data,

    // --- Reviews (programs / sessions / action points) ---
    getReviewPrograms: async (departmentId) => (await instance.get(`${REVIEWS_URL}/programs`, { params: departmentId ? { department_id: departmentId } : {} })).data,
    createReviewProgram: async (data) => (await instance.post(`${REVIEWS_URL}/programs`, data)).data,
    getReviewSessions: async (programId) => (await instance.get(`${REVIEWS_URL}/sessions`, { params: programId ? { program_id: programId } : {} })).data,
    createReviewSession: async (data) => (await instance.post(`${REVIEWS_URL}/sessions`, data)).data,
    getReviewSession: async (id) => (await instance.get(`${REVIEWS_URL}/sessions/${id}`)).data,
    updateReviewSession: async (id, data) => (await instance.put(`${REVIEWS_URL}/sessions/${id}`, data)).data,
    createActionPoint: async (data) => (await instance.post(`${REVIEWS_URL}/action-points`, data)).data,
    updateActionPoint: async (id, data) => (await instance.put(`${REVIEWS_URL}/action-points/${id}`, data)).data,
    createTaskFromActionPoint: async (id) => (await instance.post(`${REVIEWS_URL}/action-points/${id}/create-task`)).data,

    // --- Todos ---
    getTodos: async (status) => (await instance.get(`${TODOS_URL}/`, { params: status ? { status } : {} })).data,
    createTodo: async (data) => (await instance.post(`${TODOS_URL}/`, data)).data,
    updateTodo: async (id, data) => (await instance.put(`${TODOS_URL}/${id}`, data)).data,
    deleteTodo: async (id) => (await instance.delete(`${TODOS_URL}/${id}`)).data,
    convertTodoToTask: async (id, data) => (await instance.post(`${TODOS_URL}/${id}/convert-to-task`, data || {})).data,

    // --- Analytics ---
    getTaskAnalytics: async () => (await instance.get(`${ANALYTICS_URL}/tasks`)).data,
    getDashboardOverview: async () => (await instance.get(`${ANALYTICS_URL}/dashboard`)).data,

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
    syncPlannerIcs: async (data) => (await instance.post(`${PLANNER_URL}/sync-ics`, data || {})).data,
    getPlannerIcsUrl: (tenantId, token) => `${PLANNER_URL}/export.ics?tenant_id=${tenantId}&token=${token}`,

    // --- Field Visits ---
    getFieldVisitDrafts: async () => (await instance.get(`${FIELD_VISITS_URL}/drafts`)).data,
    createFieldVisitDraft: async (data) => (await instance.post(`${FIELD_VISITS_URL}/drafts`, data)).data,
    updateFieldVisitDraft: async (id, data) => (await instance.put(`${FIELD_VISITS_URL}/drafts/${id}`, data)).data,
    deleteFieldVisitDraft: async (id) => (await instance.delete(`${FIELD_VISITS_URL}/drafts/${id}`)).data,
    getFieldVisitPlanningNotes: async () => (await instance.get(`${FIELD_VISITS_URL}/planning-notes`)).data,
    updateFieldVisitPlanningNotes: async (data) => (await instance.put(`${FIELD_VISITS_URL}/planning-notes`, data)).data,
    getFieldVisitCoverage: async (district) => (await instance.get(`${FIELD_VISITS_URL}/coverage`, { params: district ? { district } : {} })).data,
    markGPVisited: async (data) => (await instance.post(`${FIELD_VISITS_URL}/coverage/mark-visited`, data)).data,
    getFieldVisitSuggestions: async (data) => (await instance.post(`${FIELD_VISITS_URL}/suggestions`, data || {})).data,

    // --- General Info ---
    getGeneralInfo: async () => (await instance.get(`${GENERAL_INFO_URL}/`)).data,
    updateGeneralInfoProfile: async (data) => (await instance.put(`${GENERAL_INFO_URL}/profile`, data)).data,
    createGeneralInfoLink: async (data) => (await instance.post(`${GENERAL_INFO_URL}/links`, data)).data,
    uploadGeneralInfoDocument: async (formData) => (await instance.post(`${GENERAL_INFO_URL}/documents`, formData, { headers: { 'Content-Type': 'multipart/form-data' } })).data,
    analyzeGeneralInfoDocument: async (docId, data) => (await instance.post(`${GENERAL_INFO_URL}/documents/${docId}/analyze`, data || {})).data,
    deleteGeneralInfoDocument: async (docId) => (await instance.delete(`${GENERAL_INFO_URL}/documents/${docId}`)).data,
    generateGeneralInfoBrief: async (data) => (await instance.post(`${GENERAL_INFO_URL}/generate-brief`, data || {})).data,

    // --- Backup ---
    exportBackup: async () => (await instance.get(`${BACKUP_URL}/export`, { responseType: 'blob' })).data,
};
