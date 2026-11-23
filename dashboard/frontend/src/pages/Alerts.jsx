import React, { useState } from 'react';
import { useAPI } from '../api';
import { AlertLink, Badge, Content, Metric, Panel, dialName, dials, levels, measurement, stamp, threshold, title, triggerText, valid, words } from '../ui';

export function AlertLog() {
  const [level, setLevel] = useState('');
  const resource = useAPI('/alerts?limit=100' + (level ? '&level=' + level : ''));
  const groups = new Map();
  for (const alert of resource.data?.alerts || []) {
    const day = stamp(alert.created_at,'day');
    if (!groups.has(day)) groups.set(day, []);
    groups.get(day).push(alert);
  }
  return <Panel className="log-panel"><div className="section-head"><h2>Alert history</h2>
    <select aria-label="Filter by alert level" value={level} onChange={e => setLevel(e.target.value)}><option value="">All levels</option>
      {levels.map(id => <option key={id} value={id}>{title(id.toLowerCase())}</option>)}
    </select></div>
    <Content resource={resource}>{groups.size ? [...groups].map(([day,alerts]) =>
      <section key={day} className="day-group"><h3>{day}</h3><div className="scroll-table"><table>
        <thead><tr><th>Time</th><th>Trigger</th><th>Level</th><th>Details</th></tr></thead><tbody>
          {alerts.map(a => <tr key={a.alert_id}><td>{stamp(a.created_at,'time')}</td><td>{triggerText(a.trigger)}</td><td><Badge value={a.level}/></td><td><AlertLink id={a.alert_id}/></td></tr>)}
        </tbody></table></div></section>
    ) : <p className="message">No alerts match this view.</p>}</Content>
  </Panel>;
}

function Timeline({ alert }) {
  const events = [{at:alert.created_at, text:'Alert created'}];
  const notifications = new Map();
  for (const recipient of alert.recipients) {
    const at = recipient.notified_at;
    if (!notifications.has(at)) notifications.set(at,[]);
    notifications.get(at).push(recipient.name || title(recipient.role));
  }
  for (const [at, names] of notifications) events.push({at, text:names.join(' and ') + ' notified'});
  for (const response of alert.responses) events.push({at:response.replied_at, text:title(response.role) + ' replied · ' + response.reply});
  events.sort((a,b) => Date.parse(a.at)-Date.parse(b.at));
  return <ol className="timeline">{events.map((event,i) =>
    <li key={i}><time title={stamp(event.at)}>{stamp(event.at,'seconds')}</time><span>{event.text}</span></li>
  )}</ol>;
}

function Details({ alert }) {
  const config = useAPI('/config',30000);
  const snapshot = alert.snapshot;
  const text = alert.trigger.toLowerCase();
  const relevant = snapshot?.dials.find(d => text.includes(d.dial_id.toLowerCase()) || text.includes(dialName(d.dial_id).toLowerCase()));
  const definition = config.data?.instruments.find(i => i.instrument_id === relevant?.dial_id);
  const isWatch = alert.level === 'WATCH';
  const limit = isWatch ? definition?.watch_threshold : definition?.limit_threshold;
  return <>
    <section className={'alert-banner tone-'+alert.level}>
      <h2>{triggerText(alert.trigger)}</h2><b>{words(alert.level)}</b><span>{alert.alert_id} · {stamp(alert.created_at)}</span>
    </section>
    <div className="grid alert-metrics">
      {relevant ? <Metric name={dialName(relevant.dial_id)} icon={dials.find(d => d.id === relevant.dial_id)?.icon || 'gauge'}
        value={valid(relevant) ? measurement(relevant.value,relevant.unit) : 'Check needed'} unit={valid(relevant) && relevant.unit}
        caption={Number.isFinite(limit) ? 'Current ' + (isWatch ? 'watch threshold ' : 'limit ') + threshold(limit,relevant.unit) : undefined}/> :
        <Metric name="Snapshot state" icon="pulse" value={snapshot ? words(snapshot.system_state) : 'Unavailable'}/>}
      <Metric name="First response" icon="bolt" value={alert.first_response_s ?? 'Pending'} unit={alert.first_response_s != null && 's'}/>
      <Metric name="Recipients" icon="people" value={alert.recipients.length}/>
    </div>
    <Panel heading="Response timeline"><Timeline alert={alert}/>{alert.outcome && <p>Outcome · {alert.outcome}</p>}</Panel>
    {snapshot && <details className="disclosure"><summary>Instrument snapshot · {stamp(snapshot.timestamp)}</summary>
      <ul className="rows">{snapshot.dials.map(d => <li key={d.dial_id}><span>{dialName(d.dial_id)}</span><strong>{valid(d) ? measurement(d.value,d.unit)+' '+d.unit : 'Check needed'} · {d.status}</strong></li>)}
      {snapshot.lamps.map(l => <li key={l.lamp_id}><span>{title(l.lamp_id)}</span><strong>{l.status === 'REJECTED' ? 'Check needed' : title(l.state)} · {l.status}</strong></li>)}
      <li><span>Siren</span><strong>{snapshot.siren.detected ? 'Detected' : 'Quiet'}</strong></li></ul></details>}
  </>;
}
export function AlertDetail({ id }) {
  const list = useAPI(id ? null : '/alerts?limit=1');
  const selected = id || list.data?.alerts[0]?.alert_id;
  const resource = useAPI(selected ? '/alerts/'+encodeURIComponent(selected) : null);
  if (!selected) return <Panel><Content resource={list}><p className="message">No alert has been recorded yet.</p></Content></Panel>;
  return <Content resource={resource}>{resource.data && <Details alert={resource.data}/>}</Content>;
}
