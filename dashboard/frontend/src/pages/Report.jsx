import React, { useState } from 'react';
import { t, locale } from '../i18n';
import { useAPI, withSite } from '../api';
import { Content, OUTCOMES, stamp, title, triggerText, tw } from '../ui';

// Monthly report for one substation. "Download PDF" uses the browser's print → Save as PDF.

function months() {
  const out = [], d = new Date();
  for (let i = 0; i < 12; i++) {
    const m = new Date(d.getFullYear(), d.getMonth() - i, 1);
    out.push(`${m.getFullYear()}-${String(m.getMonth() + 1).padStart(2, '0')}`);
  }
  return out;
}
const monthName = m => new Date(m + '-15').toLocaleDateString(locale(), { month: 'long', year: 'numeric' });
const duration = s => s == null ? '—' : s < 90 ? `${s} s` : s < 5400 ? `${Math.round(s / 60)} min` : `${(s / 3600).toFixed(1)} h`;

// Daily maximum (solid) and average (dashed), with the watch and limit lines. Time runs left to right.
function Trend({ tr }) {
  const W = 640, H = 170, P = { l: 44, r: 12, t: 10, b: 24 };
  const vals = tr.days.flatMap(d => [d.max, d.avg]).filter(v => v != null);
  if (!vals.length) return <p className="message">{t('No readings this month.')}</p>;
  const top = Math.max(...vals, tr.limit_threshold ?? -Infinity) * 1.05, bottom = Math.min(...vals) * 0.95;
  const x = i => P.l + (tr.days.length === 1 ? (W - P.l - P.r) / 2 : i * (W - P.l - P.r) / (tr.days.length - 1));
  const y = v => P.t + (top - v) / (top - bottom || 1) * (H - P.t - P.b);
  const line = k => tr.days.map((d, i) => d[k] == null ? null : `${x(i)},${y(d[k])}`).filter(Boolean).join(' ');
  const ref = (v, cls, label) => v != null && v <= top && v >= bottom && <g className={cls}>
    <line x1={P.l} x2={W - P.r} y1={y(v)} y2={y(v)}/><text x={W - P.r} y={y(v) - 4} textAnchor="end">{label} {v}</text></g>;
  return <svg className="report-chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={t('{name}: daily maximum and average', { name: t(tr.label) })}>
    {[0, 0.5, 1].map(f => { const v = bottom + f * (top - bottom); return <text key={f} className="axis" x={P.l - 6} y={y(v) + 4} textAnchor="end">{v.toFixed(tr.unit === 'bar' ? 1 : 0)}</text>; })}
    {ref(tr.watch_threshold, 'ref-watch', t('watch'))}{ref(tr.limit_threshold, 'ref-limit', t('limit'))}
    <polyline className="avg" points={line('avg')}/><polyline className="max" points={line('max')}/>
    {tr.days.map((d, i) => (i === 0 || i === tr.days.length - 1 || tr.days.length < 10) &&
      <text key={d.day} className="axis" x={x(i)} y={H - 6} textAnchor="middle">{d.day.slice(8)}</text>)}
  </svg>;
}

export default function Report({ brand }) {
  const [month, setMonth] = useState(months()[0]);
  const resource = useAPI('/report?month=' + month, 600000);
  const r = resource.data;
  const logo = brand?.logo ? withSite('/branding/logo') : './assets/nadhir-logo.png';
  return <div className="report">
    <div className="report-controls no-print">
      <select aria-label={t('Month')} value={month} onChange={e => setMonth(e.target.value)}>
        {months().map(m => <option key={m} value={m}>{monthName(m)}</option>)}</select>
      <button type="button" className="btn" onClick={() => window.print()} disabled={!r}>{t('Download PDF')}</button>
      <span className="caption">{t('In the print window, choose “Save as PDF”.')}</span>
    </div>
    <Content resource={resource}>{r && <article className="report-page">
      <header className="report-head">
        <img src={logo} alt={r.customer} className={brand?.logo ? 'brand-logo' : ''}/>
        <div><h2>{t('Monthly report · {month}', { month: monthName(r.month) })}</h2>
          <p>{r.customer} · {r.site}</p><small>{t('Generated {at} · times in UTC', { at: stamp(r.generated_at) })}</small></div>
      </header>

      <section className="report-kpis">
        <div><b>{r.alerts.length}</b><span>{t('alerts')}</span>
          <small>{t('{a} intervene now · {b} watch · {c} offline', { a: r.by_level.INTERVENE_NOW, b: r.by_level.WATCH, c: r.by_level.SYSTEM_OFFLINE })}</small></div>
        <div><b>{duration(r.avg_first_response_s)}</b><span>{t('average first response')}</span>
          <small>{t('{a} of {b} answered within {m} min · {u} unanswered', { a: r.acknowledged_in_time, b: r.alerts.length - r.unanswered, m: Math.round(r.escalation_delay_s / 60), u: r.unanswered })}</small></div>
        <div><b>{r.false_alarms}</b><span>{t('false alarms')}</span>
          <small>{t(r.outcomes_pending === 1 ? '{n} alert without a recorded outcome' : '{n} alerts without a recorded outcome', { n: r.outcomes_pending })}</small></div>
        <div><b>{r.uptime_pct} %</b><span>{t('box online')}</span>
          <small>{r.offline_s ? t('offline {d} in total (silences over {m} min)', { d: duration(r.offline_s), m: Math.round(r.offline_alert_s / 60) }) : t('never offline')}</small></div>
      </section>

      <section><h3>{t('Instruments: daily maximum and average')}</h3>
        {r.trends.length ? r.trends.map(tr => <div key={tr.instrument_id} className="report-trend">
          <h4>{t(tr.label)} <small>{t('highest {v} {unit} · limit {l} {unit}', { v: tr.max ?? '—', l: tr.limit_threshold, unit: tr.unit })}
            {tr.unreadable > 0 && ' · ' + t('{n} unreadable of {total} readings', { n: tr.unreadable, total: tr.readings })}</small></h4>
          <Trend tr={tr}/></div>) : <p className="message">{t('No readings this month.')}</p>}
        <p className="report-legend"><i className="max"/>{t('daily maximum')} <i className="avg"/>{t('daily average')} <i className="ref-watch"/>{t('watch')} <i className="ref-limit"/>{t('limit')}</p>
      </section>

      <section><h3>{t('What was found')}</h3>
        <ul className="rows">{Object.entries(r.outcome_labels).filter(([k]) => r.outcomes[k]).map(([k, v]) =>
          <li key={k}><span>{t(v)}</span><strong>{r.outcomes[k]}</strong></li>)}
          <li><span>{t('Not recorded yet')}</span><strong>{r.outcomes_pending}</strong></li></ul>
      </section>

      <section className="report-alerts"><h3>{t('All alerts')}</h3>
        {r.alerts.length ? <table><thead><tr><th>{t('Date')}</th><th>{t('Level')}</th><th>{t('Trigger')}</th><th>{t('First response')}</th><th>{t('Decision')}</th><th>{t('Outcome')}</th></tr></thead>
          <tbody>{r.alerts.map(a => <tr key={a.alert_id}>
            <td>{stamp(a.created_at)}</td><td>{tw(a.level)}</td><td>{triggerText(a.trigger)}</td>
            <td>{a.first_response_s == null ? t('none') : `${duration(a.first_response_s)} (${t(title(a.first_responder))})`}</td>
            <td>{a.decision ? t(a.decision) : '—'}</td><td>{a.outcome_category ? t(OUTCOMES[a.outcome_category]) : (a.outcome || t('not recorded'))}</td>
          </tr>)}</tbody></table> : <p className="message">{t('No alert this month.')}</p>}
      </section>
    </article>}</Content>
  </div>;
}
