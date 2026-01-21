import { BrowserRouter, Routes, Route } from 'react-router-dom';
import Layout from './layout/Layout';
import Dashboard from './pages/Dashboard';
import Cameras from './pages/Cameras';
import CameraConfig from './pages/CameraConfig';
import Settings from './pages/Settings';
import Login from './pages/Login';
import Register from './pages/Register';
import AdminStores from './pages/AdminStores';
import StoreEmployees from './pages/StoreEmployees';
import { AuthProvider } from './context/AuthContext';
import RequireAuth from './components/RequireAuth';

function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route path="/register" element={<Register />} />

          <Route element={<RequireAuth />}>
            <Route path="/" element={<Layout />}>
              <Route index element={<Dashboard />} />
              <Route path="cameras" element={<Cameras />} />
              <Route path="configuration" element={<CameraConfig />} />
              <Route path="settings" element={<Settings />} />

              {/* Role Specific Routes */}
              <Route path="admin/stores" element={<AdminStores />} />
              <Route path="store/employees" element={<StoreEmployees />} />
            </Route>
          </Route>
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}

export default App;
