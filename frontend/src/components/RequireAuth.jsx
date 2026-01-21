import React from 'react';
import { Navigate, useLocation, Outlet } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';

const RequireAuth = () => {
    const { user, loading } = useAuth();
    const location = useLocation();

    if (loading) return <div className="flex h-screen items-center justify-center bg-gray-900 text-white">Loading Auth...</div>;

    return user
        ? <Outlet />
        : <Navigate to="/login" state={{ from: location }} replace />;
};

export default RequireAuth;
