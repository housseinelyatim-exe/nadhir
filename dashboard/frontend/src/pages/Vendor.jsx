import React, { useCallback, useEffect, useState } from 'react';
import { t } from '../i18n';
import { getJSON, sendJSON } from '../api';
import { translateProblem } from '../triggers';
import { Metric, Panel, stamp } from '../ui';

// Vendor staff only: every customer, their substations, boxes and logins.

const fresh = d => d.last_seen_at && Date.now() - Date.parse(d.last_seen_at) < 120000;

function Secret({ secret, onClose }) {
  const lines = [
    secret.admin && `${t('Dashboard login')}: ${secret.admin}`, secret.username && `${t('Login')}: ${secret.username}`,
    secret.password && `${t('Temporary password')}: ${secret.password}`,
    secret.token && `${t('Box token')}: ${secret.token}`,
    secret.token && `${t('On the Pi')}: API_URL=${secret.api_url} NADHIR_DEVICE_TOKEN=${secret.token} bash box/pi/install.sh`,
  ].filter(Boolean);
  return <div className="link-box" role="status">
    <p><b>{secret.title}</b>: {t('shown only now. Give it to the customer privately.')}</p>
    <code className="command">{lines.map(l => <div key={l}>{l}</div>)}</code>
    <div className="contact-actions">
      <button type="button" className="btn" onClick={() => navigator.clipboard?.writeText(lines.join('\n'))}>{t("Copy")}</button>
      <button type="button" className="btn secondary" onClick={onClose}>{t("Done")}</button>
    </div>
  </div>;
}

function NewCustomer({ onCreated }) {
  const [form, setForm] = useState({ name: '', site: '', admin: '' });
  const [state, setState] = useState({ busy: false, error: '' });
  const set = k => e => setForm(f => ({ ...f, [k]: e.target.value }));
  async function submit(e) {
    e.preventDefault();
    setState({ busy: true, error: '' });
    try { const r = await sendJSON('POST', '/vendor/customers', form); setForm({ name: '', site: '', admin: '' }); onCreated(r); setState({ busy: false, error: '' }); }
    catch (err) { setState({ busy: false, error: err.message }); }
  }
  return <form className="config-form" onSubmit={submit}>
    <fieldset>
      <label>{t("Customer")}<input value={form.name} onChange={set('name')} placeholder="ACME Plastics" required maxLength={80}/></label>
      <label>{t("First substation")}<input value={form.site} onChange={set('site')} placeholder="Ben Arous substation" required maxLength={80}/></label>
      <label className="wide">{t("Administrator's username")}<input value={form.admin} onChange={set('admin')} placeholder="ali@acme.tn" required maxLength={80}/>
        <small>{t("Gets a temporary password. On first login they set thresholds and contacts.")}</small></label>
    </fieldset>
    {state.error && <p className="login-error" role="alert">{state.error}</p>}
    <button type="submit" className="btn" disabled={state.busy}>{state.busy ? t('Creating…') : t('Create customer')}</button>
  </form>;
}

function Customer({ c, act, latest }) {
  const [adding, setAdding] = useState('');            // '' | 'site' | 'user'
  const [value, setValue] = useState('');
  const [role, setRole] = useState('viewer');
  const [confirm, setConfirm] = useState('');
  const boxes = c.sites.flatMap(s => s.boxes);
  const problems = boxes.filter(b => b.problems.length).length;
  async function submit(e) {
    e.preventDefault();
    const ok = adding === 'site'
      ? await act(() => sendJSON('POST', `/vendor/customers/${c.customer_id}/sites`, { name: value }), r => ({ title: t('New substation {name}', { name: value }), ...r }))
      : await act(() => sendJSON('POST', `/vendor/customers/${c.customer_id}/users`, { username: value, role }), r => ({ title: t('New login for {name}', { name: c.name }), ...r }));
    if (ok) { setAdding(''); setValue(''); }
  }
  return <details className="vendor-customer" open={problems > 0 || undefined}>
    <summary><strong>{c.name}</strong>
      <span>{t(c.sites.length === 1 ? '{n} substation' : '{n} substations', { n: c.sites.length })} · {t(boxes.length === 1 ? '{n} box' : '{n} boxes', { n: boxes.length })}</span>
      {problems > 0 && <span className="box-problems">⚠ {t(problems === 1 ? '{n} box needs attention' : '{n} boxes need attention', { n: problems })}</span>}
      {c.sites.some(s => !s.setup_done) && <span className="outcome-pending">{t("Setup not finished")}</span>}
    </summary>
    <div className="vendor-body">
      {c.sites.map(s => <section key={s.site_id} className="vendor-site">
        <h3>{s.name} <small>{s.site_id} · {t(s.setup_done ? 'set up' : 'setup not finished')} · {t(s.contacts === 1 ? '{n} contact' : '{n} contacts', { n: s.contacts })} ·
          {t('last reading {at}', { at: s.last_reading_at ? stamp(s.last_reading_at) : t('never') })}</small></h3>
        <label className="toggle"><input type="checkbox" checked={s.auto_update}
          onChange={e => act(() => sendJSON('PUT', `/vendor/sites/${s.site_id}/updates`, { auto: e.target.checked }))}/>
          {t("Automatic software updates")}</label>
        <ul className="rows">{s.boxes.map(b => <li key={b.device_id}>
          <span>{b.name} <small className={fresh(b) ? 'linked' : 'unlinked'}>{b.last_seen_at ? (fresh(b) ? t('● Connected') : t('Last seen {at}', { at: stamp(b.last_seen_at) })) : t('Never connected')}</small></span>
          <span className="vendor-box-meta">{b.version || t('version unknown')}
            {b.version && b.version !== latest && <b className="outcome-pending"> · {t(b.health?.rolled_back_from === latest ? 'latest failed, rolled back' : (s.auto_update ? 'updating…' : 'update available'))}</b>}
            {b.health?.cpu_temp_c != null && ` · ${b.health.cpu_temp_c} °C`}
            {b.problems.length > 0 && <b className="box-problems"> · ⚠ {b.problems.map(translateProblem).join(', ')}</b>}</span>
        </li>)}</ul>
        <button type="button" className="btn secondary" onClick={() => act(() => sendJSON('POST', `/vendor/sites/${s.site_id}/boxes`, {}), r => ({ title: t('New box for {name}', { name: s.name }), ...r }))}>{t("+ Box")}</button>
      </section>)}
      <section className="vendor-site"><h3>{t("Logins")}</h3>
        <ul className="rows">{c.users.map(u => <li key={u.username}><span>{u.username} <small>{t(u.role)}</small></span>
          <span className="contact-actions">
            <button type="button" className="btn secondary" onClick={() => act(() => sendJSON('POST', `/vendor/users/${encodeURIComponent(u.username)}/password`), r => ({ title: t('New password for {name}', { name: u.username }), ...r }))}>{t("Reset password")}</button>
            {confirm === u.username
              ? <><button type="button" className="btn danger" onClick={() => act(() => sendJSON('DELETE', `/vendor/users/${encodeURIComponent(u.username)}`)).then(() => setConfirm(''))}>{t('Remove {name}?', { name: u.username })}</button>
                  <button type="button" className="btn secondary" onClick={() => setConfirm('')}>{t("Keep")}</button></>
              : <button type="button" className="btn secondary" onClick={() => setConfirm(u.username)}>{t("Remove")}</button>}
          </span></li>)}</ul>
      </section>
      {adding
        ? <form className="config-form vendor-add" onSubmit={submit}><fieldset>
            <label className={adding === 'site' ? 'wide' : ''}>{t(adding === 'site' ? 'Substation name' : 'Username')}
              <input value={value} onChange={e => setValue(e.target.value)} required maxLength={80} autoFocus/></label>
            {adding === 'user' && <label>{t("Role")}<select value={role} onChange={e => setRole(e.target.value)}>
              <option value="viewer">{t("Viewer (can only look)")}</option><option value="admin">{t("Admin (can change settings)")}</option></select></label>}
          </fieldset><div className="contact-actions"><button type="submit" className="btn">{t("Add")}</button>
            <button type="button" className="btn secondary" onClick={() => setAdding('')}>{t("Cancel")}</button></div></form>
        : <div className="contact-actions"><button type="button" className="btn secondary" onClick={() => setAdding('site')}>{t("+ Substation")}</button>
            <button type="button" className="btn secondary" onClick={() => setAdding('user')}>{t("+ Login")}</button></div>}
    </div>
  </details>;
}

export default function Vendor() {
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  const [secret, setSecret] = useState(null);
  const load = useCallback(() => getJSON('/vendor/overview').then(d => { setData(d); setError(''); }).catch(e => setError(e.message)), []);
  useEffect(() => { load(); const t = setInterval(load, 30000); return () => clearInterval(t); }, [load]);
  // Run an action; when it returns secrets, show them once.
  async function act(fn, toSecret) {
    setError('');
    try { const r = await fn(); if (toSecret) setSecret({ api_url: data?.api_url, ...toSecret(r) }); await load(); return true; }
    catch (e) { setError(e.message); return false; }
  }
  if (!data) return <p className="message" role="status">{error || t('Loading…')}</p>;
  const boxes = data.customers.flatMap(c => c.sites.flatMap(s => s.boxes));
  const connected = boxes.filter(fresh).length;
  const attention = boxes.filter(b => b.problems.length).length;
  return <>
    <div className="grid review-metrics">
      <Metric name={t("Customers")} icon="people" value={data.customers.length}/>
      <Metric name={t("Boxes connected")} icon="pulse" value={`${connected} / ${boxes.length}`}/>
      <Metric name={t("Need attention")} icon="warning" value={attention}/>
      <Metric name={t("Setups unfinished")} icon="gear" value={data.customers.flatMap(c => c.sites).filter(s => !s.setup_done).length}/>
    </div>
    {error && <p className="login-error" role="alert">{error}</p>}
    {secret && <Secret secret={secret} onClose={() => setSecret(null)}/>}
    <div className="grid settings-grid vendor-grid">
      <Panel heading={t("Customers")}><p className="caption">{t('Latest box software: {v}. Boxes with automatic updates install it within a minute and roll back on their own if it fails.', { v: data.box_version })}</p>
        {data.customers.map(c => <Customer key={c.customer_id} c={c} act={act} latest={data.box_version}/>)}</Panel>
      <div className="grid settings-column">
        <Panel heading={t("New customer")}><NewCustomer onCreated={r => { setSecret({ title: t('Customer created ({site})', { site: r.site_id }), api_url: data.api_url, ...r }); load(); }}/></Panel>
        <Panel heading={t("Vendor staff")}><ul className="rows">{data.staff.map(u => <li key={u}><span>{u}</span></li>)}</ul>
          <p className="caption">{t("Get Telegram alerts about every box: on the server run")} <code>api.py vendor-telegram</code>.</p></Panel>
      </div>
    </div>
  </>;
}
