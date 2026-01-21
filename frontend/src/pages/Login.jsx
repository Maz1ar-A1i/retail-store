import React, { useState } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';

const Login = () => {
    const [username, setUsername] = useState('');
    const [password, setPassword] = useState('');
    const [error, setError] = useState('');
    const { login } = useAuth();
    const navigate = useNavigate();
    const location = useLocation();

    const from = location.state?.from?.pathname || "/";

    const handleSubmit = async (e) => {
        e.preventDefault();
        setError('');
        try {
            await login(username, password);
            navigate(from, { replace: true });
        } catch (err) {
            setError(err.message);
        }
    };

    return (
        <div style={{
            display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', height: '100vh',
            backgroundColor: '#1a1a1a', color: 'white'
        }}>
            <h2 style={{ marginBottom: '20px' }}>DetCount Login</h2>
            <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: '15px', width: '300px' }}>
                <input
                    type="text"
                    placeholder="Username"
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    style={{ padding: '10px', borderRadius: '5px', border: 'none', color: 'black' }}
                    required
                />
                <input
                    type="password"
                    placeholder="Password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    style={{ padding: '10px', borderRadius: '5px', border: 'none', color: 'black' }}
                    required
                />
                <button type="submit" style={{
                    padding: '10px', borderRadius: '5px', border: 'none',
                    backgroundColor: '#007bff', color: 'white', cursor: 'pointer', fontWeight: 'bold'
                }}>
                    Login
                </button>
            </form>
            {error && <p style={{ color: 'red', marginTop: '15px' }}>{error}</p>}

            <p style={{ marginTop: '20px', fontSize: '14px', color: '#ccc' }}>
                Need a Retail Store account? <a href="/register" style={{ color: '#007bff', textDecoration: 'none' }}>Register Here</a>
            </p>
        </div>
    );
};

export default Login;
