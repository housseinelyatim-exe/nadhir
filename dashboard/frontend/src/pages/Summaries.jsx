import React from 'react';
import { useAPI } from '../api';
import { Content, Icon, Metric, Panel, levels, stamp, threshold, title } from '../ui';

function ContactList({ contacts }) {
  if (!contacts.length) return <p className="message">No escalation contacts configured.</p>;
  const ordered = [...contacts].sort((a,b) => (a.escalation_order ?? Infinity)-(b.escalation_order ?? Infinity));
  return <ol className="contacts">{ordered.map(c => <li key={c.contact_id}>
    <span>{c.escalation_order ?? '—'}</span><div>{title(c.role)}<small>{[c.name,c.phone].filter(Boolean).join(' · ')}</small></div>
  </li>)}</ol>;
}
export function Settings() {
  const resource = useAPI('/config',30000);
  const data = resource.data;
  const ordered = ['oil_temp','winding_temp','pressure'];
  const index = id => ordered.includes(id) ? ordered.indexOf(id) : ordered.length;
  const instruments = data?.instruments.filter(d => d.kind === 'dial').sort((a,b) => index(a.instrument_id)-index(b.instrument_id)) || [];
  return <Content resource={resource}>{data && <div className="grid settings-grid">
    <Panel heading="Instrument thresholds"><div className="scroll-table"><table><thead><tr><th>Instrument</th><th>Watch</th><th>Limit</th></tr></thead><tbody>
      {instruments.map(d => <tr key={d.instrument_id}><td>{d.label}</td><td><strong>{threshold(d.watch_threshold,d.unit)}</strong></td><td><strong>{threshold(d.limit_threshold,d.unit)}</strong></td></tr>)}
    </tbody></table></div>
    <section className="subsection"><h2>System settings</h2><ul className="rows">
      {Object.entries(data.settings).sort(([a], [b]) => Number(b === 'offline_timeout_s') - Number(a === 'offline_timeout_s')).map(([key,v]) =>
        <li key={key}><span>{title(key.replace(/_s$/,''))}</span><strong>{v}{key.endsWith('_s') && ' s'}</strong></li>)}
    </ul></section>
    {instruments.some(d => Number.isFinite(d.max_rise_per_min)) && <details className="disclosure"><summary>Rise-rate thresholds</summary><ul className="rows">{instruments.filter(d => Number.isFinite(d.max_rise_per_min)).map(d =>
      <li key={d.instrument_id}><span>{d.label}</span><strong>{d.max_rise_per_min} {d.unit}/min</strong></li>)}</ul></details>}
    </Panel><Panel heading="Escalation contacts"><ContactList contacts={data.contacts}/></Panel>
  </div>}</Content>;
}
const names = ['Watch','Intervene now','System offline'];
const icons = ['warning','urgent','power'];
export function MorningReview() {
  const resource = useAPI('/review',30000);
  const r = resource.data;
  const counts = levels.map(level => r?.by_level[level] ?? 0);
  const largest = Math.max(...counts,1);
  return <Content resource={resource}>{r && <>
    <p className="review-period"><Icon name="calendar"/>Last 24 hours · ending {stamp(Date.parse(r.since)+86400000)}</p>
    <div className="grid review-metrics"><Metric name="Total alerts" value={r.alerts_total} icon="bell"/>
      {levels.map((level,i) => <Metric key={level} name={names[i]} icon={icons[i]} value={counts[i]}/>)}
    </div>
    <div className="grid review-bottom"><Panel heading="Alerts by level"><ul className="bars">
      {levels.map((level,i) => <li key={level}><span>{names[i]}</span><div><i className={'bar-'+level} style={{width:100*counts[i]/largest+'%'}}/></div><b>{counts[i]}</b></li>)}
    </ul></Panel><Panel heading="Response summary"><ul className="rows"><li><span>Average first response</span><strong>{r.avg_first_response_s == null ? 'No response yet' : r.avg_first_response_s+' s'}</strong></li>
      <li><span>False-alarm replies</span><strong>{r.false_alarms}</strong></li></ul></Panel></div>
  </>}</Content>;
}
