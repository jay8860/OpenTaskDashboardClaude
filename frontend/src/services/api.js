import axios from 'axios';

// In production (single service), use relative path. In dev, use localhost:8002 for SaaS.
const BASE_URL = import.meta.env.VITE_API_URL || (import.meta.env.PROD ? '' : 'http://127.0.0.1:8002');
const API_URL = `${BASE_URL}/api/tasks`;
const EMP_URL = `${BASE_URL}/api/employees`;
const AUTH_URL = `${BASE_URL}/api/auth`;
const SAAS_URL = `${BASE_URL}/api/saas`;
const BILLING_URL = `${BASE_URL}/api/billing`;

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

    syncSheet: async () => {
        const response = await instance.post(`${API_URL}/sync`, null, { timeout: 20000 });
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

    syncDropdowns: async () => {
        const response = await instance.post(`${EMP_URL}/sync-dropdowns`, null, { timeout: 30000 });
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
    }
};
