import React, { useState } from 'react';
import { BrowserRouter as Router, Routes, Route, Navigate } from 'react-router-dom';
import { canAccessModule, getDefaultPathForUser } from './utils/access';

import Login from './pages/Login';
import Overview from './pages/Overview';
import Tasks from './pages/Tasks';
import Analytics from './pages/Analytics';
import Employees from './pages/Employees';
import ResetPassword from './pages/ResetPassword';
import Register from './pages/Register';
import UserManagement from './pages/UserManagement';
import FormBuilder from './pages/FormBuilder';
import Integrations from './pages/Integrations';
import Departments from './pages/Departments';
import DepartmentDetail from './pages/DepartmentDetail';
import MeetingWorkspace from './pages/MeetingWorkspace';
import DocumentAnalysisWorkspace from './pages/DocumentAnalysisWorkspace';
import ReviewDetail from './pages/ReviewDetail';
import Todos from './pages/Todos';
import Planner from './pages/Planner';
import FieldVisits from './pages/FieldVisits';
import GeneralInfo from './pages/GeneralInfo';
import AccessModule from './pages/AccessModule';
import Audit from './pages/Audit';
import Guide from './pages/Guide';

// Any authenticated user with a selected org (or the platform superadmin).
const ProtectedRoute = ({ children, user }) => {
    if (!user) return <Navigate to="/login" replace />;
    const tenantId = localStorage.getItem('tenant_id');
    if (!tenantId && user.role !== 'superadmin') return <Navigate to="/login" replace />;
    return children;
};

// An org admin (or superuser acting as one) — used for org-scoped admin
// pages like Audit and Access Module.
const AdminRoute = ({ children, user }) => {
    if (!user) return <Navigate to="/login" replace />;
    if (user.role !== 'admin') return <Navigate to="/" replace />;
    return children;
};

// Gates a page on the caller's per-org module_access (tenant_auth.py's
// AVAILABLE_MODULES) — without this, a viewer with only "tasks" access could
// still navigate straight to e.g. /planner by URL and hit a wall of 403s.
const ModuleRoute = ({ children, user, moduleKey }) => {
    if (!user) return <Navigate to="/login" replace />;
    const tenantId = localStorage.getItem('tenant_id');
    if (!tenantId && user.role !== 'superadmin') return <Navigate to="/login" replace />;
    if (!canAccessModule(user, moduleKey)) {
        return <Navigate to={getDefaultPathForUser(user)} replace />;
    }
    return children;
};

const App = () => {
    // Must be React state, not a plain `const` read from localStorage: every
    // route guard below (ModuleRoute/AdminRoute/ProtectedRoute) is handed
    // `user` as a prop, and React only recomputes a component's own function
    // body when IT re-renders. Login.jsx writes to localStorage and then
    // calls navigate('/') — that changes the Router's internal location and
    // re-renders the matched <Route>'s children, but does NOT re-render this
    // parent <App> component, so a plain `const user = JSON.parse(...)` here
    // would stay frozen at whatever it was on App's last render (typically
    // null, from before login). The route guard at "/" would then see that
    // stale null and immediately bounce back to /login — which looks exactly
    // like "the page flashes and I can't log in," because that's what it is.
    const [user, setUser] = useState(() => {
        try {
            return JSON.parse(localStorage.getItem('user') || 'null');
        } catch {
            return null;
        }
    });

    return (
        <Router>
            <Routes>
                <Route path="/login" element={<Login onLogin={setUser} />} />
                <Route path="/register" element={<Register />} />
                <Route path="/reset-password" element={<ResetPassword />} />

                <Route path="/" element={
                    <ModuleRoute user={user} moduleKey="overview">
                        <Overview />
                    </ModuleRoute>
                } />
                <Route path="/tasks" element={
                    <ModuleRoute user={user} moduleKey="tasks">
                        <Tasks />
                    </ModuleRoute>
                } />
                <Route path="/employees" element={
                    <ModuleRoute user={user} moduleKey="employees">
                        <Employees />
                    </ModuleRoute>
                } />
                <Route path="/analytics" element={
                    <ModuleRoute user={user} moduleKey="analytics">
                        <Analytics />
                    </ModuleRoute>
                } />
                <Route path="/departments" element={
                    <ModuleRoute user={user} moduleKey="departments">
                        <Departments />
                    </ModuleRoute>
                } />
                <Route path="/departments/:deptId" element={
                    <ModuleRoute user={user} moduleKey="departments">
                        <DepartmentDetail />
                    </ModuleRoute>
                } />
                <Route path="/departments/:deptId/meetings/:meetingId" element={
                    <ModuleRoute user={user} moduleKey="departments">
                        <MeetingWorkspace />
                    </ModuleRoute>
                } />
                <Route path="/departments/:deptId/documents/:docId/analysis" element={
                    <ModuleRoute user={user} moduleKey="departments">
                        <DocumentAnalysisWorkspace />
                    </ModuleRoute>
                } />
                <Route path="/departments/:deptId/meetings/:meetingId/documents/:docId/analysis" element={
                    <ModuleRoute user={user} moduleKey="departments">
                        <DocumentAnalysisWorkspace />
                    </ModuleRoute>
                } />
                <Route path="/reviews/:sessionId" element={
                    <ModuleRoute user={user} moduleKey="departments">
                        <ReviewDetail />
                    </ModuleRoute>
                } />
                <Route path="/todos" element={
                    <ModuleRoute user={user} moduleKey="todos">
                        <Todos />
                    </ModuleRoute>
                } />
                <Route path="/planner" element={
                    <ModuleRoute user={user} moduleKey="planner">
                        <Planner />
                    </ModuleRoute>
                } />
                <Route path="/field-visits" element={
                    <ModuleRoute user={user} moduleKey="field_visits">
                        <FieldVisits />
                    </ModuleRoute>
                } />
                <Route path="/general-info" element={
                    <ModuleRoute user={user} moduleKey="general_info">
                        <GeneralInfo />
                    </ModuleRoute>
                } />

                {/* Help content, not a data module — every logged-in user can read it
                    regardless of their module_access, so this uses ProtectedRoute
                    (login only) rather than ModuleRoute. */}
                <Route path="/guide" element={
                    <ProtectedRoute user={user}><Guide /></ProtectedRoute>
                } />

                <Route path="/audit" element={
                    <AdminRoute user={user}>
                        <Audit />
                    </AdminRoute>
                } />
                <Route path="/access" element={
                    <AdminRoute user={user}>
                        <AccessModule />
                    </AdminRoute>
                } />
                <Route path="/form-builder" element={
                    <AdminRoute user={user}>
                        <FormBuilder />
                    </AdminRoute>
                } />
                <Route path="/settings/integrations" element={
                    <AdminRoute user={user}>
                        <Integrations />
                    </AdminRoute>
                } />

                {/* Platform-wide superadmin pages — distinct from org-scoped AdminRoute above */}
                <Route path="/admin/users" element={
                    <ProtectedRoute user={user}><UserManagement /></ProtectedRoute>
                } />

                <Route path="*" element={<Navigate to={user ? getDefaultPathForUser(user) : '/login'} replace />} />
            </Routes>
        </Router>
    );
};

export default App;
