import React from 'react';
import { useAPI } from '../api';
import { Content, Icon, Metric, Panel, levels, stamp, threshold, title } from '../ui';
import Contacts from './Contacts';
import { Boxes, SiteForm, ThresholdsForm, useConfig } from './SiteConfig';

export function Settings({ canEdit }) {
  const { config, error, reload } = useConfig();
  if (!config) return <p className="message" role="status">{error || 'Loading…'}</p>;
  return <div className="grid settings-grid" key={config.site.site_id}>
    <div className="grid settings-column">
      <Panel heading="Instrument thresholds"><ThresholdsForm config={config} canEdit={canEdit} onSaved={reload}/></Panel>
      <Panel heading="Substation and alert timing"><SiteForm config={config} canEdit={canEdit} onSaved={reload}/></Panel>
    </div>
    <div className="grid settings-column">
      <Contacts/>
      <Panel heading="Boxes"><Boxes canEdit={canEdit}/></Panel>
    </div>
  </div>;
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
