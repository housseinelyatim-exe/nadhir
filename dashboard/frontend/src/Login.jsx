import React, { useState } from 'react';
import { postJSON } from './api';

export default function Login({ onLogin }) {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  async function submit(e) {
    e.preventDefault();
    setBusy(true); setError('');
    try { onLogin((await postJSON('/login', { username, password })).user); }
    catch (err) { setError(err.message === 'Failed to fetch' ? 'API unavailable. Check that it is running on port 8080.' : err.message); setPassword(''); }
    finally { setBusy(false); }
  }
  return <main className="login-screen">
    <form className="login-card" onSubmit={submit}>
      <div className="login-brand"><img src="./assets/nadhir-logo.png" alt=""/></div>
      <h1>Sign in</h1>
      <p className="caption">Transformer monitoring dashboard</p>
      <label>Username<input autoComplete="username" value={username} onChange={e => setUsername(e.target.value)} required autoFocus/></label>
      <label>Password<input type="password" autoComplete="current-password" value={password} onChange={e => setPassword(e.target.value)} required/></label>
      {error && <p className="login-error" role="alert">{error}</p>}
      <button type="submit" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button>
    </form>
  </main>;
}
