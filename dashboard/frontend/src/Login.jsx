import React, { useState } from 'react';
import { LANGS, getLang, setLang, t } from './i18n';
import { postJSON, sendJSON } from './api';

export default function Login({ onLogin }) {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [lang, setLangState] = useState(getLang());     // re-render in the chosen language
  async function submit(e) {
    e.preventDefault();
    setBusy(true); setError('');
    try { await postJSON('/login', { username, password }); await sendJSON('PUT', '/me/language', { language: getLang() }).catch(() => {}); onLogin(); }
    catch (err) { setError(err.message === 'Failed to fetch' ? t('API unavailable. Check that it is running on port 8080.') : t(err.message)); setPassword(''); }
    finally { setBusy(false); }
  }
  return <main className="login-screen">
    <form className="login-card" onSubmit={submit}>
      <div className="login-brand"><img src="./assets/nadhir-logo.png" alt=""/></div>
      <h1>{t("Sign in")}</h1>
      <p className="caption">{t("Transformer monitoring dashboard")}</p>
      <label>{t("Username")}<input autoComplete="username" value={username} onChange={e => setUsername(e.target.value)} required autoFocus/></label>
      <label>{t("Password")}<input type="password" autoComplete="current-password" value={password} onChange={e => setPassword(e.target.value)} required/></label>
      {error && <p className="login-error" role="alert">{error}</p>}
      <select className="login-lang" aria-label="Language / Langue" value={lang} onChange={e => { setLang(e.target.value); setLangState(e.target.value); }}>
        {LANGS.map(([id, label]) => <option key={id} value={id}>{label}</option>)}</select>
      <button type="submit" disabled={busy}>{busy ? t('Signing in…') : t('Sign in')}</button>
    </form>
  </main>;
}
