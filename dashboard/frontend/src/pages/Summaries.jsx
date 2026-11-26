import React from 'react';
import { t } from '../i18n';
import { useAPI } from '../api';
import { Content, Icon, Metric, Panel, levels, stamp, threshold, title } from '../ui';
import Contacts from './Contacts';
import AlarmSounds from './AlarmSounds';
import { Boxes, Branding, SiteForm, ThresholdsForm, useConfig } from './SiteConfig';

export function Settings({ canEdit, brand, onBrand }) {
  const { config, error, reload } = useConfig();
  if (!config) return <p className="message" role="status">{error || t('Loading…')}</p>; return <div className="grid settings-grid" key={config.site.site_id}>
    <div className="grid settings-column">
      <Panel heading={t("Instrument thresholds")}><ThresholdsForm config={config} canEdit={canEdit} onSaved={reload}/></Panel>
      <Panel heading={t("Substation and alert timing")}><SiteForm config={config} canEdit={canEdit} onSaved={reload}/></Panel>
      <Panel heading={t("Branding")}><Branding brand={brand} canEdit={canEdit} onSaved={onBrand}/></Panel>
    </div>
    <div className="grid settings-column">
      <Contacts/>
      <Panel heading={t("Boxes")}><Boxes canEdit={canEdit}/></Panel>
      <Panel heading={t("Alarm sounds")}><AlarmSounds/></Panel>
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
    <p className="review-period"><Icon name="calendar"/>{t('Last 24 hours · ending {at}', { at: stamp(Date.parse(r.since)+86400000) })}</p>
    <div className="grid review-metrics"><Metric name={t("Total alerts")} value={r.alerts_total} icon="bell"/>
      {levels.map((level,i) => <Metric key={level} name={t(names[i])} icon={icons[i]} value={counts[i]}/>)}
    </div>
    <div className="grid review-bottom"><Panel heading={t("Alerts by level")}><ul className="bars">
      {levels.map((level,i) => <li key={level}><span>{t(names[i])}</span><div><i className={'bar-'+level} style={{width:100*counts[i]/largest+'%'}}/></div><b>{counts[i]}</b></li>)}
    </ul></Panel><Panel heading={t("Response summary")}><ul className="rows"><li><span>{t("Average first response")}</span><strong>{r.avg_first_response_s == null ? t('No response yet') : r.avg_first_response_s+' s'}</strong></li>
      <li><span>{t("False-alarm replies")}</span><strong>{r.false_alarms}</strong></li></ul></Panel></div>
    <Panel heading={t("What was found")} className="review-outcomes"><ul className="rows">
      {Object.entries(r.outcome_labels || {}).filter(([k]) => r.outcomes?.[k]).map(([k, v]) => <li key={k}><span>{t(v)}</span><strong>{r.outcomes[k]}</strong></li>)}
      <li><span>{t("Alerts still to review")}</span><strong>{r.outcomes_pending ?? 0}{r.outcomes_pending > 0 && <a className="text-link" href="#alert-log"> {t("Open the log →")}</a>}</strong></li>
    </ul></Panel>
  </>}</Content>;
}
