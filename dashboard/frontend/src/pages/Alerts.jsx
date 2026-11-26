import React, { useState } from 'react';
import { t } from '../i18n';
import { sendJSON, useAPI } from '../api';
import { AlertLink, Badge, Content, Metric, OUTCOMES, Panel, dialName, dials, levels, measurement, stamp, threshold, title, triggerText, tw, valid, words } from '../ui';

export function AlertLog() {
  const [level, setLevel] = useState('');
  const resource = useAPI('/alerts?limit=100' + (level ? '&level=' + level : ''));
  const groups = new Map();
  for (const alert of resource.data?.alerts || []) {
    const day = stamp(alert.created_at,'day');
    if (!groups.has(day)) groups.set(day, []);
    groups.get(day).push(alert);
  }
  return <Panel className="log-panel"><div className="section-head"><h2>{t("Alert history")}</h2>
    <select aria-label={t("Filter by alert level")} value={level} onChange={e => setLevel(e.target.value)}><option value="">{t("All levels")}</option>
      {levels.map(id => <option key={id} value={id}>{tw(id)}</option>)}
    </select></div>
    <Content resource={resource}>{groups.size ? [...groups].map(([day,alerts]) =>
      <section key={day} className="day-group"><h3>{day}</h3><div className="scroll-table"><table>
        <thead><tr><th>{t("Time")}</th><th>{t("Trigger")}</th><th>{t("Level")}</th><th>{t("Outcome")}</th><th>{t("Details")}</th></tr></thead><tbody>
          {alerts.map(a => <tr key={a.alert_id}><td>{stamp(a.created_at,'time')}</td><td>{triggerText(a.trigger)}</td><td><Badge value={a.level}/></td>
            <td className={a.outcome ? '' : 'outcome-pending'}>{a.outcome ? t(OUTCOMES[a.outcome_category] || 'Recorded') : t('To review')}</td><td><AlertLink id={a.alert_id}/></td></tr>)}
        </tbody></table></div></section>
    ) : <p className="message">{t("No alerts match this view.")}</p>}</Content>
  </Panel>;
}

function Timeline({ alert }) {
  const events = [{at:alert.created_at, text:t('Alert created')}];
  const notifications = new Map();
  for (const recipient of alert.recipients) {
    const at = recipient.notified_at;
    if (!notifications.has(at)) notifications.set(at,[]);
    notifications.get(at).push(recipient.name || title(recipient.role));
  }
  for (const [at, names] of notifications) events.push({at, text:t('{names} notified', { names: names.join(' ' + t('and') + ' ') })});
  for (const response of alert.responses) events.push({at:response.replied_at, text:t('{role} replied · {reply}', { role: t(title(response.role)), reply: response.reply })});
  events.sort((a,b) => Date.parse(a.at)-Date.parse(b.at));
  return <ol className="timeline">{events.map((event,i) =>
    <li key={i}><time title={stamp(event.at)}>{stamp(event.at,'seconds')}</time><span>{event.text}</span></li>
  )}</ol>;
}

function Outcome({ alert, canEdit, onSaved }) {
  const [category, setCategory] = useState(alert.outcome_category || '');
  const [note, setNote] = useState('');
  const [state, setState] = useState({ busy: false, error: '' });
  const [editing, setEditing] = useState(!alert.outcome);
  async function save(e) {
    e.preventDefault();
    setState({ busy: true, error: '' });
    try { await sendJSON('PATCH', '/alerts/' + encodeURIComponent(alert.alert_id), { category, note }); setEditing(false); onSaved(); setState({ busy: false, error: '' }); }
    catch (err) { setState({ busy: false, error: err.message }); }
  }
  return <Panel heading={t("Outcome")} className="outcome-panel">
    {alert.outcome && <p className="outcome-text"><strong>{alert.outcome}</strong>
      <small>{alert.outcome_by ? t('Recorded by {who}, {at}', { who: alert.outcome_by, at: stamp(alert.outcome_at) }) : ''}</small></p>}
    {!alert.outcome && !canEdit && <p className="message">{t("Not recorded yet.")}</p>}
    {canEdit && (editing
      ? <form className="config-form outcome-form" onSubmit={save}>
          <p className="caption">{t("What was actually found? This feeds the false-alarm statistics and the morning review.")}</p>
          <fieldset>
            <label className="wide">{t("Finding")}<select value={category} onChange={e => setCategory(e.target.value)} required>
              <option value="" disabled>{t("Choose…")}</option>
              {Object.entries(OUTCOMES).map(([k, v]) => <option key={k} value={k}>{t(v)}</option>)}</select></label>
            <label className="wide">{t("Note (optional)")}<input value={note} onChange={e => setNote(e.target.value)} maxLength={500}
              placeholder={t("e.g. cooling fan replaced; reading confirmed on site")}/></label>
          </fieldset>
          {state.error && <p className="login-error" role="alert">{state.error}</p>}
          <div className="contact-actions"><button type="submit" className="btn" disabled={state.busy || !category}>{state.busy ? t('Saving…') : t('Save outcome')}</button>
            {alert.outcome && <button type="button" className="btn secondary" onClick={() => setEditing(false)}>{t("Cancel")}</button>}</div>
        </form>
      : <button type="button" className="btn secondary" onClick={() => setEditing(true)}>{t("Change outcome")}</button>)}
  </Panel>;
}

function Details({ alert, canEdit, onSaved }) {
  const config = useAPI('/config',30000);
  const snapshot = alert.snapshot;
  const text = alert.trigger.toLowerCase();
  const relevant = snapshot?.dials.find(d => text.includes(d.dial_id.toLowerCase()) || text.includes(dialName(d.dial_id).toLowerCase()));
  const definition = config.data?.instruments.find(i => i.instrument_id === relevant?.dial_id);
  const isWatch = alert.level === 'WATCH';
  const limit = isWatch ? definition?.watch_threshold : definition?.limit_threshold;
  return <>
    <section className={'alert-banner tone-'+alert.level}>
      <h2>{triggerText(alert.trigger)}</h2><b>{tw(alert.level)}</b><span>{alert.alert_id} · {stamp(alert.created_at)}</span>
    </section>
    <div className="grid alert-metrics">
      {relevant ? <Metric name={dialName(relevant.dial_id)} icon={dials.find(d => d.id === relevant.dial_id)?.icon || 'gauge'}
        value={valid(relevant) ? measurement(relevant.value,relevant.unit) : t('Check needed')} unit={valid(relevant) && relevant.unit}
        caption={Number.isFinite(limit) ? t(isWatch ? 'Current watch threshold {v}' : 'Current limit {v}', { v: threshold(limit,relevant.unit) }) : undefined}/> :
        <Metric name={t("Snapshot state")} icon="pulse" value={snapshot ? tw(snapshot.system_state) : t('Unavailable')}/>}
      <Metric name={t("First response")} icon="bolt" value={alert.first_response_s ?? t('Pending')} unit={alert.first_response_s != null && 's'}/>
      <Metric name={t("Recipients")} icon="people" value={alert.recipients.length}/>
    </div>
    <Panel heading={t("Response timeline")}><Timeline alert={alert}/></Panel>
    <Outcome key={alert.outcome_at || 'none'} alert={alert} canEdit={canEdit} onSaved={onSaved}/>
    {snapshot && <details className="disclosure"><summary>{t('Instrument snapshot')} · {stamp(snapshot.timestamp)}</summary>
      <ul className="rows">{snapshot.dials.map(d => <li key={d.dial_id}><span>{dialName(d.dial_id)}</span><strong>{valid(d) ? measurement(d.value,d.unit)+' '+d.unit : t('Check needed')} · {tw(d.status)}</strong></li>)}
      {snapshot.lamps.map(l => <li key={l.lamp_id}><span>{t(title(l.lamp_id))}</span><strong>{l.status === 'REJECTED' ? t('Check needed') : t(title(l.state))} · {tw(l.status)}</strong></li>)}
      <li><span>{t("Siren")}</span><strong>{snapshot.siren.detected ? t('Detected') : t('Quiet')}</strong></li></ul></details>}
  </>;
}
export function AlertDetail({ id, canEdit }) {
  const list = useAPI(id ? null : '/alerts?limit=1');
  const selected = id || list.data?.alerts[0]?.alert_id;
  const [version, setVersion] = useState(0);
  const resource = useAPI(selected ? '/alerts/'+encodeURIComponent(selected)+(version ? '?v='+version : '') : null);
  if (!selected) return <Panel><Content resource={list}><p className="message">{t("No alert has been recorded yet.")}</p></Content></Panel>; return <Content resource={resource}>{resource.data && <Details alert={resource.data} canEdit={canEdit} onSaved={() => setVersion(v => v + 1)}/>}</Content>;
}
