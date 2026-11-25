import React, { useCallback, useEffect, useState } from 'react';
import { t } from '../i18n';
import { getJSON, sendJSON, uploadRaw, withSite } from '../api';
import { translateProblem } from '../triggers';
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
  if (error) return <p className="login-error" role="alert">{error}</p>; if (saved) return <p className="form-saved" role="status">{t("✓ Saved")}</p>;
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
export function SiteForm({ config, canEdit = true, submitLabel, onSaved }) {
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
      <label className="wide">{t("Substation name")}<input value={form.name} onChange={set('name')} maxLength={80} required/></label>
      <label className="wide">{t("Time zone")}<select value={form.timezone} onChange={set('timezone')}>
        {config.timezones.map(t => <option key={t}>{t}</option>)}</select>
        <small>{t("Used for night-time quiet hours (WATCH messages are silent 22:00–06:00).")}</small></label>
      <label>{t("Escalate if not acknowledged within")}<span className="with-unit"><input type="number" min="1" max="60" step="1"
        value={form.escalation} onChange={set('escalation')} required/>{t("min")}</span></label>
      <label>{t("Alert if the box sends nothing for")}<span className="with-unit"><input type="number" min="1" max="60" step="1"
        value={form.offline} onChange={set('offline')} required/>{t("min")}</span></label>
    </fieldset>
    <Status {...st}/>
    {canEdit && <button type="submit" className="btn" disabled={st.busy}>{st.busy ? t('Saving…') : submitLabel || t('Save')}</button>}
  </form>;
}

// Watch level, limit and maximum rise per minute for each gauge.
export function ThresholdsForm({ config, canEdit = true, submitLabel, onSaved }) {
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
      <thead><tr><th>{t("Instrument")}</th><th>{t("Watch at")}</th><th>{t("Limit")}</th><th>{t("Max rise / min")}</th></tr></thead>
      <tbody>{rows.map((r, i) => <tr key={r.id}>
        <td>{t(r.label)}</td>
        {['watch', 'limit', 'rise'].map(k => <td key={k}><span className="with-unit">
          <input type="number" step="any" min={k === 'rise' ? '0' : undefined} value={r[k]} onChange={set(i, k)}
            disabled={!canEdit} required={k !== 'rise'} placeholder={k === 'rise' ? t('none') : ''}
            aria-label={`${t(r.label)} ${t(k === 'rise' ? 'maximum rise per minute' : k)}`}/>{r.unit}</span></td>)}
      </tr>)}</tbody>
    </table></div>
    <p className="caption">{t("Above the watch level, the electrician gets a WATCH message. At the limit (or with two signals together): INTERVENE NOW, guard and electrician at once. Max rise: a faster climb counts as a drift (WATCH); leave it empty to turn this rule off.")}</p>
    <Status {...st}/>
    {canEdit && <button type="submit" className="btn" disabled={st.busy}>{st.busy ? t('Saving…') : submitLabel || t('Save thresholds')}</button>}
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
  if (!data) return <p className="message">{error || t('Loading…')}</p>;
  const command = created && `API_URL=${data.api_url} NADHIR_DEVICE_TOKEN=${created.token} bash box/pi/install.sh`;
  return <div className="boxes">
    {error && <p className="login-error" role="alert">{error}</p>}
    <ul className="rows">{data.devices.map(d => {
      const recent = d.last_seen_at && Date.now() - Date.parse(d.last_seen_at) < 120000;
      const h = d.health || {};
      const facts = [d.version && t('Software {v}', { v: d.version }), h.cpu_temp_c != null && `CPU ${h.cpu_temp_c} °C`,
        h.disk_free_mb != null && t('Disk {gb} GB free', { gb: (h.disk_free_mb / 1024).toFixed(1) }),
        h.camera_ok != null && t(h.camera_ok ? 'Camera OK' : 'Camera: no image'), h.mic_ok != null && t(h.mic_ok ? 'Mic OK' : 'Mic not working'),
        h.outbox_waiting > 0 && t('{n} waiting to send', { n: h.outbox_waiting })].filter(Boolean);
      return <li key={d.device_id}><span>{d.name}<small className={recent ? 'linked' : 'unlinked'}>
          {d.last_seen_at ? (recent ? t('● Connected') : t('Last seen {at}', { at: stamp(d.last_seen_at) })) : t('Never connected')}</small>
          {facts.length > 0 && <small className="box-facts">{facts.join(' · ')}</small>}
          {d.problems.length > 0 && <small className="box-problems">⚠ {d.problems.map(translateProblem).join(' · ')}</small>}</span>
        {canEdit && (confirm === d.device_id
          ? <span className="contact-actions"><button type="button" className="btn danger" onClick={() => act(() => sendJSON('DELETE', `/devices/${d.device_id}`)).then(() => setConfirm(null))}>{t('Remove {name}?', { name: d.name })}</button>
              <button type="button" className="btn secondary" onClick={() => setConfirm(null)}>{t("Keep")}</button></span>
          : <button type="button" className="btn secondary" onClick={() => setConfirm(d.device_id)}>{t("Remove")}</button>)}
      </li>;
    })}</ul>
    {!data.devices.length && <p className="message">{t("No box yet.")}</p>}
    {created && <div className="link-box" role="status">
      <p><b>{t('Token for {name}', { name: created.name })}</b>: {t('shown only now. On the box (in the NADHIR folder) run:')}</p>
      <code className="command">{command}</code>
      <div className="contact-actions">
        <button type="button" className="btn" onClick={() => navigator.clipboard?.writeText(command)}>{t("Copy command")}</button>
        <button type="button" className="btn secondary" onClick={() => setCreated(null)}>{t("Done")}</button>
      </div>
      <small>{t("Keep it private: anyone with this token can send readings for this substation. Lost it? Remove the box and add it again.")}</small>
    </div>}
    {canEdit && !created && <button type="button" className="btn secondary"
      onClick={() => act(async () => setCreated(await sendJSON('POST', '/devices', { name: `Box ${data.devices.length + 1}` })))}>{t("+ Connect a box")}</button>}
  </div>;
}

// The customer's look: main colour and logo on their dashboard and monthly reports.
export function Branding({ brand, canEdit, onSaved }) {
  const [color, setColor] = useState(brand?.color || '#245682');
  const st = useSave(onSaved);
  const save = c => st.save(() => sendJSON('PUT', '/branding', { color: c }));
  const upload = file => st.save(async () => {
    if (!/^image\/(png|jpeg|webp)$/.test(file.type)) throw new Error(t('The logo must be a PNG, JPEG or WebP image.'));
    if (file.size > 300 * 1024) throw new Error(t('The logo must be 300 KB or smaller.'));
    await uploadRaw('/branding/logo', file);
  });
  return <div className="config-form branding">
    <p className="caption">{t('Your logo and main colour appear on this dashboard for everyone at {name}, and on the monthly reports.', { name: brand?.name || '' })}</p>
    <fieldset disabled={!canEdit}>
      <label>{t('Main colour')}<span className="with-unit"><input type="color" value={color} onChange={e => { st.dirty(); setColor(e.target.value); }}/>{color}</span></label>
      <label>{t('Logo')}<span className="logo-preview">{brand?.logo
        ? <img src={withSite('/branding/logo') + '&v=' + Date.now()} alt={brand.name}/> : <small>{t('NADHIR logo (default)')}</small>}</span></label>
    </fieldset>
    <Status {...st}/>
    {canEdit && <div className="contact-actions">
      <button type="button" className="btn" disabled={st.busy} onClick={() => save(color)}>{t('Save colour')}</button>
      {brand?.color && <button type="button" className="btn secondary" onClick={() => { setColor('#245682'); save(null); }}>{t('Use the NADHIR colour')}</button>}
      <label className="btn secondary file-btn">{t('Upload logo')}<input type="file" accept="image/png,image/jpeg,image/webp"
        onChange={e => { const f = e.target.files[0]; e.target.value = ''; if (f) upload(f); }}/></label>
      {brand?.logo && <button type="button" className="btn secondary" onClick={() => st.save(() => sendJSON('DELETE', '/branding/logo'))}>{t('Remove logo')}</button>}
    </div>}
  </div>;
}
