import React, { useCallback, useEffect, useState } from 'react';
import { getJSON, sendJSON } from '../api';
import { stamp } from '../ui';

// Forms shared by the first-login setup screen and the Settings page.

export function useConfig() {
  const [config, setConfig] = useState(null);
  const [error, setError] = useState('');
  const reload = useCallback(() => getJSON('/config').then(c => { setConfig(c); setError(''); })
    .catch(e => setError(e.message)), []);
  useEffect(() => { reload(); }, [reload]);
  return { config, error, reload };
}

function Status({ error, saved }) {
  if (error) return <p className="login-error" role="alert">{error}</p>;
  if (saved) return <p className="form-saved" role="status">✓ Saved</p>;
  return null;
}

function useSave(onSaved) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [saved, setSaved] = useState(false);
  async function save(fn) {
    setBusy(true); setError(''); setSaved(false);
    try { await fn(); setSaved(true); onSaved?.(); }
    catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }
  return { busy, error, saved, save, dirty: () => setSaved(false) };
}

const minutes = s => Math.round(Number(s) / 60);

// Substation name, timezone and alert timings.
export function SiteForm({ config, canEdit = true, submitLabel = 'Save', onSaved }) {
  const [form, setForm] = useState({
    name: config.site.name, timezone: config.site.timezone,
    escalation: minutes(config.settings.escalation_delay_s), offline: minutes(config.settings.offline_alert_s),
  });
  const st = useSave(onSaved);
  const set = k => e => { st.dirty(); setForm(f => ({ ...f, [k]: e.target.value })); };
  const submit = e => {
    e.preventDefault();
    st.save(() => sendJSON('PUT', '/site', { name: form.name.trim(), timezone: form.timezone,
      settings: { escalation_delay_s: Number(form.escalation) * 60, offline_alert_s: Number(form.offline) * 60 } }));
  };
  return <form className="config-form" onSubmit={submit}>
    <fieldset disabled={!canEdit}>
      <label className="wide">Substation name<input value={form.name} onChange={set('name')} maxLength={80} required/></label>
      <label className="wide">Time zone<select value={form.timezone} onChange={set('timezone')}>
        {config.timezones.map(t => <option key={t}>{t}</option>)}</select>
        <small>Used for night-time quiet hours (WATCH messages are silent 22:00–06:00).</small></label>
      <label>Escalate if not acknowledged within<span className="with-unit"><input type="number" min="1" max="60" step="1"
        value={form.escalation} onChange={set('escalation')} required/>min</span></label>
      <label>Alert if the box sends nothing for<span className="with-unit"><input type="number" min="1" max="60" step="1"
        value={form.offline} onChange={set('offline')} required/>min</span></label>
    </fieldset>
    <Status {...st}/>
    {canEdit && <button type="submit" className="btn" disabled={st.busy}>{st.busy ? 'Saving…' : submitLabel}</button>}
  </form>;
}

// Watch level, limit and maximum rise per minute for each gauge.
export function ThresholdsForm({ config, canEdit = true, submitLabel = 'Save thresholds', onSaved }) {
  const dials = config.instruments.filter(i => i.kind === 'dial');
  const [rows, setRows] = useState(() => dials.map(d => ({
    id: d.instrument_id, label: d.label, unit: d.unit || '',
    watch: d.watch_threshold ?? '', limit: d.limit_threshold ?? '', rise: d.max_rise_per_min ?? '' })));
  const st = useSave(onSaved);
  const set = (i, k) => e => { st.dirty(); setRows(r => r.map((row, j) => j === i ? { ...row, [k]: e.target.value } : row)); };
  const submit = e => {
    e.preventDefault();
    st.save(() => sendJSON('PUT', '/instruments', rows.map(r => ({ instrument_id: r.id,
      watch_threshold: Number(r.watch), limit_threshold: Number(r.limit),
      max_rise_per_min: r.rise === '' ? null : Number(r.rise) }))));
  };
  return <form className="config-form" onSubmit={submit}>
    <div className="scroll-table"><table className="threshold-table">
      <thead><tr><th>Instrument</th><th>Watch at</th><th>Limit</th><th>Max rise / min</th></tr></thead>
      <tbody>{rows.map((r, i) => <tr key={r.id}>
        <td>{r.label}</td>
        {['watch', 'limit', 'rise'].map(k => <td key={k}><span className="with-unit">
          <input type="number" step="any" min={k === 'rise' ? '0' : undefined} value={r[k]} onChange={set(i, k)}
            disabled={!canEdit} required={k !== 'rise'} placeholder={k === 'rise' ? 'none' : ''}
            aria-label={`${r.label} ${k === 'rise' ? 'maximum rise per minute' : k}`}/>{r.unit}</span></td>)}
      </tr>)}</tbody>
    </table></div>
    <p className="caption">Above <b>Watch</b>: the electrician gets a WATCH message. At the <b>Limit</b> (or two signals together): INTERVENE NOW,
      guard and electrician at once. <b>Max rise</b>: a faster climb counts as a drift (WATCH); leave it empty to turn this rule off.</p>
    <Status {...st}/>
    {canEdit && <button type="submit" className="btn" disabled={st.busy}>{st.busy ? 'Saving…' : submitLabel}</button>}
  </form>;
}

// The site's boxes (Raspberry Pi): status, and a one-time token to connect a new one.
export function Boxes({ canEdit = true }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  const [created, setCreated] = useState(null);
  const [confirm, setConfirm] = useState(null);
  const load = useCallback(() => getJSON('/devices').then(setData).catch(e => setError(e.message)), []);
  useEffect(() => { load(); const t = setInterval(load, 10000); return () => clearInterval(t); }, [load]);
  const act = async fn => { setError(''); try { await fn(); await load(); } catch (e) { setError(e.message); } };
  if (!data) return <p className="message">{error || 'Loading…'}</p>;
  const command = created && `API_URL=${data.api_url} NADHIR_DEVICE_TOKEN=${created.token} bash box/pi/install.sh`;
  return <div className="boxes">
    {error && <p className="login-error" role="alert">{error}</p>}
    <ul className="rows">{data.devices.map(d => {
      const recent = d.last_seen_at && Date.now() - Date.parse(d.last_seen_at) < 120000;
      return <li key={d.device_id}><span>{d.name}<small className={recent ? 'linked' : 'unlinked'}>
          {d.last_seen_at ? (recent ? '● Connected' : 'Last seen ' + stamp(d.last_seen_at)) : 'Never connected'}</small></span>
        {canEdit && (confirm === d.device_id
          ? <span className="contact-actions"><button type="button" className="btn danger" onClick={() => act(() => sendJSON('DELETE', `/devices/${d.device_id}`)).then(() => setConfirm(null))}>Remove {d.name}?</button>
              <button type="button" className="btn secondary" onClick={() => setConfirm(null)}>Keep</button></span>
          : <button type="button" className="btn secondary" onClick={() => setConfirm(d.device_id)}>Remove</button>)}
      </li>;
    })}</ul>
    {!data.devices.length && <p className="message">No box yet.</p>}
    {created && <div className="link-box" role="status">
      <p><b>Token for {created.name}</b>: shown only now. On the box (in the NADHIR folder) run:</p>
      <code className="command">{command}</code>
      <div className="contact-actions">
        <button type="button" className="btn" onClick={() => navigator.clipboard?.writeText(command)}>Copy command</button>
        <button type="button" className="btn secondary" onClick={() => setCreated(null)}>Done</button>
      </div>
      <small>Keep it private: anyone with this token can send readings for this substation. Lost it? Remove the box and add it again.</small>
    </div>}
    {canEdit && !created && <button type="button" className="btn secondary"
      onClick={() => act(async () => setCreated(await sendJSON('POST', '/devices', { name: `Box ${data.devices.length + 1}` })))}>+ Connect a box</button>}
  </div>;
}
