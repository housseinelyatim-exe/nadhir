import React, { useState } from 'react';
import { useAPI } from './api';

const fmt = value => value === null || value === undefined ? '—' : String(value);
const date = value => value ? new Date(value).toLocaleString() : '—';
const label = id => (id || '').replaceAll('_', ' ');
export function Status({ value }) { return <span className={`status-badge status-${value || 'unknown'}`}>{value ? label(value) : 'No signal yet'}</span>; }
function Panel({ title, children, className = '' }) { return <section className={`page-card live-panel ${className}`}>{title && <h2>{title}</h2>}{children}</section>; }
function Metric({ title, value, detail }) { return <Panel title={title}><strong className="metric-value">{value}</strong>{detail && <small>{detail}</small>}</Panel>; }
function Notice({ resource, children }) {
  if (resource.loading) return <p className="api-notice" role="status">Loading…</p>;
  if (resource.error) return <p className="api-notice api-error" role="alert">{resource.error} Retrying automatically.</p>;
  return children;
}
function Table({ headings, rows, empty = 'No records available.' }) {
  return rows.length ? <div className="data-table-wrap"><table className="data-table"><thead><tr>{headings.map(h=><th key={h}>{h}</th>)}</tr></thead><tbody>{rows.map((row,i)=><tr key={i}>{row.map((cell,j)=><td key={j}>{cell}</td>)}</tr>)}</tbody></table></div> : <p className="empty-message">{empty}</p>;
}
function DialValue({ dial }) {
  if (!dial) return <>No reading</>;
  if (dial.status === 'REJECTED') return <>Check needed</>;
  return <>{fmt(dial.value)} {dial.unit}</>;
}
function Readings({ reading }) {
  if (!reading) return <p>No readings received yet.</p>;
  return <><Table headings={['Instrument','Value / state','Quality']} rows={[
    ...(reading.dials || []).map(d=>[label(d.dial_id),<DialValue dial={d}/>,<Status value={d.status}/>]),
    ...(reading.lamps || []).map(l=>[label(l.lamp_id),l.status === 'REJECTED' ? 'Check needed' : `${l.state}${l.color ? ' · '+l.color : ''}`,<Status value={l.status}/>]),
  ]}/><p className="subtle">Siren: {reading.siren?.detected === true ? 'Detected' : reading.siren?.detected === false ? 'Not detected' : 'Unknown'} · Recorded {date(reading.timestamp)}</p></>;
}
function AlertTable({ alerts }) {
  return <Table headings={['Created','Level','Trigger','Outcome','Details']} rows={(alerts || []).map(a=>[
    date(a.created_at),<Status value={a.level}/>,a.trigger,a.outcome ?? 'Not recorded',
    <a className="text-link" href={`#alert-detail?id=${encodeURIComponent(a.alert_id)}`}>Open →</a>,
  ])} empty="No alerts found."/>;
}

export function Overview({ state }) {
  const readings = useAPI('/readings?limit=1');
  const alerts = useAPI('/alerts?limit=10');
  const reading = readings.data?.readings?.[0];
  return <><div className="morning-metrics live-metrics">
    <Metric title="System state" value={<Status value={state.data?.system_state}/>} detail={state.error ? 'API unavailable' : 'Latest API state'}/>
    <Metric title="Site" value={reading?.site_id || '—'}/>
    <Metric title="Last signal" value={date(state.data?.last_signal_at)}/>
    <Metric title="Siren" value={reading ? (reading.siren?.detected ? 'Detected' : 'Not detected') : '—'}/>
  </div><div className="morning-bottom live-bottom"><Panel title="Latest instruments"><Notice resource={readings}><Readings reading={reading}/></Notice><a className="text-link" href="#instrument-detail">Open Instrument Detail →</a></Panel><Panel title="Recent alerts"><Notice resource={alerts}><AlertTable alerts={alerts.data?.alerts}/></Notice></Panel></div></>;
}

export function Instruments() {
  const readings = useAPI('/readings?limit=1');
  const config = useAPI('/config',30000);
  const alerts = useAPI('/alerts?limit=3');
  const [chosen, setChosen] = useState('');
  const reading = readings.data?.readings?.[0];
  const dials = config.data?.instruments?.filter(i=>i.kind === 'dial') || [];
  const selected = chosen || dials[0]?.instrument_id || reading?.dials?.[0]?.dial_id || '';
  const history = useAPI(selected ? `/readings?dial=${encodeURIComponent(selected)}&limit=50` : null);
  const current = reading?.dials?.find(d=>d.dial_id === selected);
  const definition = dials.find(d=>d.instrument_id === selected);
  return <div className="live-instrument"><div className="instrument-toolbar"><label>Instrument <select value={selected} onChange={e=>setChosen(e.target.value)}>{!selected && <option value="">No instrument available</option>}{(dials.length ? dials : (reading?.dials || []).map(d=>({instrument_id:d.dial_id,label:label(d.dial_id)}))).map(d=><option key={d.instrument_id} value={d.instrument_id}>{d.label}</option>)}</select></label><a className="text-link" href="#overview">← Back to Overview</a></div>
    <Notice resource={readings}><div className="summary-grid live-metrics"><Metric title={definition?.label || 'Reading'} value={<DialValue dial={current}/>}/><Metric title="Quality" value={current ? <Status value={current.status}/> : '—'}/><Metric title="Confidence" value={current?.confidence != null ? `${Math.round(current.confidence*100)}%` : '—'}/><Metric title="Recorded at" value={date(reading?.timestamp)}/></div></Notice>
    <div className="live-instrument-middle"><Panel title="Reading history"><p className="subtle">Latest 50 samples · {definition?.unit || current?.unit || ''}</p><Notice resource={history}><Table headings={['Time','Value','Quality','Confidence']} rows={(history.data?.points || []).map(p=>[date(p.ts),p.status==='REJECTED' ? 'Check needed' : fmt(p.value),<Status value={p.status}/>,p.confidence != null ? `${Math.round(p.confidence*100)}%` : '—'])}/></Notice></Panel><Panel title="Live Readings"><Notice resource={readings}><Readings reading={reading}/></Notice></Panel></div>
    <div className="bottom-grid live-bottom"><Panel title="Thresholds Configuration"><Notice resource={config}><Table headings={['Watch','Limit','Max rise / min']} rows={definition ? [[fmt(definition.watch_threshold),fmt(definition.limit_threshold),fmt(definition.max_rise_per_min)]] : []}/></Notice></Panel><Panel title="Recent Events"><Notice resource={alerts}><AlertTable alerts={alerts.data?.alerts}/></Notice><a className="text-link" href="#alert-log">View All →</a></Panel></div>
  </div>;
}

export function AlertLog() {
  const [level,setLevel] = useState('');
  const alerts = useAPI(`/alerts?limit=100${level ? '&level='+level : ''}`);
  return <Panel title="Alert history"><label className="filter-label">Level <select value={level} onChange={e=>setLevel(e.target.value)}><option value="">All levels</option>{['WATCH','INTERVENE_NOW','SYSTEM_OFFLINE'].map(x=><option key={x}>{x}</option>)}</select></label><p className="subtle">Latest 100 matching alerts</p><Notice resource={alerts}><AlertTable alerts={alerts.data?.alerts}/></Notice></Panel>;
}

export function AlertDetail({ alertId }) {
  const list = useAPI(alertId ? null : '/alerts?limit=1');
  const id = alertId || list.data?.alerts?.[0]?.alert_id;
  const resource = useAPI(id ? `/alerts/${encodeURIComponent(id)}` : null);
  const a = resource.data;
  if (!id) return <Panel title="Alert details"><Notice resource={list}><p>No alert selected. <a className="text-link" href="#alert-log">Open the alert log →</a></p></Notice></Panel>;
  return <Notice resource={resource}>{a && <div className="alert-detail-layout"><Panel className="live-alert-banner" title={a.trigger}><Status value={a.level}/><p>{a.alert_id} · {date(a.created_at)}</p><a className="text-link" href="#alert-log">← Alert Log</a></Panel><div className="alert-metrics live-metrics"><Metric title="First response" value={a.first_response_s == null ? 'No response' : `${a.first_response_s} s`}/><Metric title="Recipients" value={a.recipients.length}/><Metric title="Outcome" value={a.outcome ?? 'Not recorded'}/></div><Panel title="Snapshot at alert time"><Readings reading={a.snapshot}/></Panel><div className="settings-layout live-bottom"><Panel title="Recipients"><Table headings={['Name','Role','Notified']} rows={a.recipients.map(r=>[r.name,label(r.role),date(r.notified_at)])}/></Panel><Panel title="Responses"><Table headings={['Role','Reply','Time']} rows={a.responses.map(r=>[label(r.role),r.reply,date(r.replied_at)])}/></Panel></div></div>}</Notice>;
}

export function Settings() {
  const resource = useAPI('/config',30000);
  const c = resource.data;
  return <Notice resource={resource}>{c && <><p className="api-notice">Read-only configuration. This API does not provide a settings-save endpoint.</p><div className="settings-layout live-settings"><Panel title="Instrument thresholds"><Table headings={['Instrument','Unit','Watch','Limit','Rise / min']} rows={c.instruments.filter(i=>i.kind==='dial').map(i=>[i.label,fmt(i.unit),fmt(i.watch_threshold),fmt(i.limit_threshold),fmt(i.max_rise_per_min)])}/><h2>System settings</h2><Table headings={['Setting','Value']} rows={Object.entries(c.settings).map(([k,v])=>[label(k),fmt(v)])}/></Panel><Panel title="Contacts"><Table headings={['Name','Role','Phone','Order','Telegram']} rows={c.contacts.map(x=>[x.name,label(x.role),x.phone,fmt(x.escalation_order),x.telegram_chat_id ? 'Linked' : 'Not linked'])}/></Panel></div></>}</Notice>;
}

export function MorningReview() {
  const resource = useAPI('/review',30000);
  const r = resource.data;
  return <Notice resource={resource}>{r && <><p className="subtle">Since {date(r.since)} · Last 24 hours</p><div className="morning-metrics live-metrics"><Metric title="Total alerts" value={r.alerts_total}/><Metric title="Watch" value={r.by_level.WATCH || 0}/><Metric title="Intervene now" value={r.by_level.INTERVENE_NOW || 0}/><Metric title="System offline" value={r.by_level.SYSTEM_OFFLINE || 0}/></div><div className="morning-bottom live-bottom"><Metric title="Average first response" value={r.avg_first_response_s == null ? 'No responses yet' : `${r.avg_first_response_s} s`}/><Metric title="False-alarm replies" value={r.false_alarms} detail="Counts replies marked FALSE ALARM, not unique alerts."/></div></>}</Notice>;
}
