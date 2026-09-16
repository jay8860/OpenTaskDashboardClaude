// Mirrors backend/tenant_auth.py's AVAILABLE_MODULES exactly — keep both in
// sync when adding a module, or a page could become reachable in the nav
// but 403 on every API call (or vice versa: hidden even though allowed).
export const MODULE_CONFIG = [
    { key: 'overview', label: 'Overview', path: '/' },
    { key: 'general_info', label: 'General Info', path: '/general-info' },
    { key: 'tasks', label: 'Tasks', path: '/tasks' },
    { key: 'analytics', label: 'Analytics', path: '/analytics' },
    { key: 'employees', label: 'Employees', path: '/employees' },
    { key: 'departments', label: 'Departments', path: '/departments' },
    { key: 'reviews', label: 'Reviews', path: '/departments' },
    { key: 'field_visits', label: 'Field Visits', path: '/field-visits' },
    { key: 'todos', label: 'To Do List', path: '/todos' },
    { key: 'planner', label: 'Planner', path: '/planner' },
    { key: 'integrations', label: 'Integrations', path: '/settings/integrations' },
];

export const MODULE_KEYS = MODULE_CONFIG.map((item) => item.key);

const normalizeModuleKey = (value) => {
    if (!value) return '';
    return String(value).trim().toLowerCase().replace(/[-\s]+/g, '_');
};

// user is the object stored at localStorage['user'] by Login.jsx, plus the
// active org's per-membership role/module_access merged in by whatever
// fetched /api/auth/me for the currently selected tenant.
export const getUserModules = (user) => {
    if (!user) return [];
    if (user.role === 'admin' || user.role === 'superadmin') {
        return MODULE_KEYS;
    }
    const rawModules = Array.isArray(user.module_access) ? user.module_access : [];
    const normalized = rawModules
        .map(normalizeModuleKey)
        .filter((item, index, arr) => item && arr.indexOf(item) === index && MODULE_KEYS.includes(item));
    return normalized.length > 0 ? normalized : ['tasks', 'employees'];
};

export const canAccessModule = (user, moduleKey) => {
    if (!user) return false;
    const key = normalizeModuleKey(moduleKey);
    return getUserModules(user).includes(key);
};

export const getDefaultPathForUser = (user) => {
    if (!user) return '/login';
    const modules = getUserModules(user);
    const firstAllowed = MODULE_CONFIG.find((item) => modules.includes(item.key));
    if (firstAllowed?.path) return firstAllowed.path;
    return (user.role === 'admin' || user.role === 'superadmin') ? '/' : '/tasks';
};
