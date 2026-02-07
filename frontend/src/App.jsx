import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import Layout from './layout/Layout';
import Dashboard from './pages/Dashboard';
import Cameras from './pages/Cameras';
import CameraConfig from './pages/CameraConfig';
import Settings from './pages/Settings';
import Login from './pages/Login';
import Register from './pages/Register';
import AdminStores from './pages/AdminStores';
import StoreEmployees from './pages/StoreEmployees';
import { AuthProvider, useAuth } from './context/AuthContext';
import RequireAuth from './components/RequireAuth';

// Helper for Role Redirection
const RoleRedirect = ({ adminPath, managerPath }) => {
  const { user } = useAuth();
  if (user?.role === 'admin') return <Navigate to={adminPath} replace />;
  return <Dashboard />; // Default to Dashboard for others
};

function App() {
  // Note: We need Navigate imported from react-router-dom
  // And useAuth is already imported.

  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route path="/register" element={<Register />} />

          <Route element={<RequireAuth />}>
            <Route path="/" element={<Layout />}>
              {/* Role Specific Routes & Redirects */}
              <Route index element={
                <RoleRedirect adminPath="/admin/stores" managerPath="/dashboard" />
              } />

              <Route path="dashboard" element={<Dashboard />} />
              <Route path="cameras" element={<Cameras />} />
              <Route path="configuration" element={<CameraConfig />} />
              <Route path="settings" element={<Settings />} />

              <Route path="admin/stores" element={<AdminStores />} />
              {/* <Route path="store/employees" element={<StoreEmployees />} /> */}
            </Route>
          </Route>
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}

export default App;
