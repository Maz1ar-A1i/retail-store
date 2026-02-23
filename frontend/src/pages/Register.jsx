import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';

const Register = () => {
    const [username, setUsername] = useState('');
    const [password, setPassword] = useState('');
    const [storeName, setStoreName] = useState('');
    const [error, setError] = useState('');
    const navigate = useNavigate();

    const handleSubmit = async (e) => {
        e.preventDefault();
        setError('');
        try {
            const res = await fetch('http://localhost:8000/public/register', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ username, password, store_name: storeName })
            });

            if (!res.ok) {
                const data = await res.json();
                throw new Error(data.detail || 'Registration failed');
            }

            alert("Registration Successful! An Admin must activate your store's subscription before you can login.");
            navigate('/login');
        } catch (err) {
            setError(err.message);
        }
    };

    return (
        <div style={{
            display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', height: '100vh',
            backgroundColor: '#1a1a1a', color: 'white'
        }}>
            <h2 style={{ marginBottom: '20px' }}>Register New Store</h2>
            <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: '15px', width: '300px' }}>
                <input
                    type="text"
                    placeholder="Store Name (e.g. My Retail Shop)"
                    value={storeName}
                    onChange={(e) => setStoreName(e.target.value)}
                    style={{ padding: '10px', borderRadius: '5px', border: 'none', color: 'black' }}
                    required
                />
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
                    backgroundColor: '#28a745', color: 'white', cursor: 'pointer', fontWeight: 'bold'
                }}>
                    Create Account
                </button>
            </form>
            {error && <p style={{ color: 'red', marginTop: '15px' }}>{error}</p>}

            <p style={{ marginTop: '20px', fontSize: '14px', color: '#ccc' }}>
                Already have an account? <a href="/login" style={{ color: '#007bff', textDecoration: 'none' }}>Login Here</a>
            </p>
        </div>
    );
};

export default Register;
