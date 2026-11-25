import React from 'react';
import { getLang, locale, t } from './i18n';
import { translateTrigger } from './triggers';

export const dials = [
  { id: 'oil_temp', name: 'Oil temperature', max: 120, unit: '°C', icon: 'drop' },
  { id: 'winding_temp', name: 'Winding temperature', max: 150, unit: '°C', icon: 'coil' },
  { id: 'pressure', name: 'Pressure', max: 3, unit: 'bar', icon: 'gauge' },
];
export const levels = ['WATCH', 'INTERVENE_NOW', 'SYSTEM_OFFLINE'];
// What was actually found after an alert (same keys as OUTCOMES in api.py)
export const OUTCOMES = {
  real_fixed: 'Real problem, fixed', real_followup: 'Real problem, follow-up needed',
  false_vision: 'False alarm: camera or reading error', false_sound: 'False alarm: another sound',
  false_test: 'Test or planned maintenance', nothing_found: 'Nothing found',
};
export const words = value => String(value ?? '').replaceAll('_', ' ');
export const tw = value => t(words(value));                // translated level / status / state
export const title = value => words(value).replace(/^./, c => c.toUpperCase());
export const dialName = id => t(dials.find(d => d.id === id)?.name || title(id));
export const measurement = (value, unit) => Number.isFinite(value)
  ? value.toFixed(unit === 'bar' ? 2 : 1) : '—';
export const threshold = (v, unit) => Number.isFinite(v)
  ? `${unit === 'bar' ? v.toFixed(1) : v} ${unit || ''}`.trim() : '—';
export const valid = dial => Number.isFinite(dial?.value) && dial.status !== 'REJECTED';
const formats = {
  day: { day: '2-digit', month: 'short', year: 'numeric' },
  time: { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' },
  seconds: { hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23' },
};
export function stamp(value, part = 'full') {
  if (value == null || !Number.isFinite(new Date(value).valueOf())) return '—';
  const options = formats[part] || { ...formats.day, ...formats.time };
  return new Date(value).toLocaleString(locale(), options);
}
export function triggerText(text = '') {
  let message = translateTrigger(text);
  for (const d of dials) message = message.replaceAll(d.id, t(d.name));
  return getLang() === 'en' ? title(message) : message.charAt(0).toUpperCase() + message.slice(1);
}
const paths = {
  home:'M3 11 12 3l9 8 M5 10v11h5v-7h4v7h5V10',
  pulse:'M1 12h5l3-7 4 15 3-12 2 4h5',
  bell:'M4 18h16l-2-3v-4a6 6 0 0 0-12 0v4z M10 21h4 M12 3V2',
  paper:'M5 2h11l4 4v16H5z M8 10h9 M8 14h9 M8 18h6',
  gear:'M9 4l1-2h4l1 2 2 1 2-1 2 3-1 2v3l2 1-1 4-3 1-2 2-1 2h-4l-1-2-3-1-2-2 1-2-1-3-2-1 1-4 3-1z M15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0',
  calendar:'M3 5h18v16H3z M7 2v6 M17 2v6 M3 10h18 M7 14h2 M13 14h2 M7 17h2',
  drop:'M12 2C9 7 4 12 4 16a8 7 0 0 0 16 0c0-4-5-9-8-14Z',
  coil:'M1 18V9c0-6 6-6 6 0v6c0 4-3 4-3 0V9c0-6 7-6 7 0v6c0 4-3 4-3 0V9c0-6 7-6 7 0v6c0 4-3 4-3 0V9c0-6 7-6 7 0v6c0 4-3 4-3 0V9c0-6 7-6 7 0v9',
  gauge:'M2 18a10 10 0 0 1 20 0 M12 16l5-7 M4 16l2-1 M6 9l2 2 M12 6v2 M19 15l2 1 M14 17a2 2 0 1 1-4 0 2 2 0 0 1 4 0',
  lamp:'M4 18h16v3H4z M6 18v-7a6 6 0 0 1 12 0v7z',
  siren:'M3 9h4l6-5v16l-6-5H3z M16 8c3 2 3 6 0 8 M19 5c5 4 5 10 0 14',
  bolt:'M14 1 4 14h7l-1 9 10-14h-7z',
  people:'M16 21v-2a6 6 0 0 0-12 0v2 M13 7a3 3 0 1 1-6 0 3 3 0 0 1 6 0 M16 4a3 3 0 0 1 0 6 M18 13c3 1 4 3 4 6v2',
  warning:'M12 2 1 21h22z M12 9v5 M12 17v1',
  urgent:'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0 M12 6v7 M12 16v1',
  power:'M12 1v10 M6 5a9 9 0 1 0 12 0',
};
export function Icon({ name }) {
  return <svg className="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={paths[name]}/></svg>;
}
export function Badge({ value, large = false }) {
  return <span className={`badge tone-${value} ${large ? 'large' : ''}`}>{large && <i/>}{tw(value || 'Awaiting signal')}</span>;
}
export function Content({ resource, children }) {
  if (resource.loading) return <p className="message" role="status">{t("Loading…")}</p>;
  if (resource.error) return <p className="message error" role="alert">{t("Couldn’t load this data. Retrying…")}</p>;
  return children;
}
export function Panel({ heading, className = '', children }) {
  return <section className={`panel ${className}`}>{heading && <h2>{heading}</h2>}{children}</section>;
}
export function Metric({ name, icon, value, unit, caption }) {
  return <Panel className="metric"><h2><Icon name={icon}/><span>{name}</span></h2>
    <p className="big-value">{value} {unit && <small>{unit}</small>}</p>{caption && <p className="caption">{caption}</p>}
  </Panel>;
}
export function AlertLink({ id, children }) {
  return <a className="text-link" href={`#alert-detail?id=${encodeURIComponent(id)}`}>{children || t('Open →')}</a>;
}
