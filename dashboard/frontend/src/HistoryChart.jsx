import React, { useEffect, useRef, useState } from 'react';
import { t } from './i18n';
import { measurement, stamp, valid } from './ui';

// Gaps keep rejected or missing values out of the plotted line.
export default function HistoryChart({ points, unit, name, offlineTimeout }) {
  const element = useRef(null);
  const [width, setWidth] = useState(650);
  useEffect(() => {
    if (!element.current || !window.ResizeObserver) return;
    const observer = new ResizeObserver(([entry]) => setWidth(Math.max(230, Math.round(entry.contentRect.width))));
    observer.observe(element.current);
    return () => observer.disconnect();
  }, []);
  const series = points.map(p => ({...p, t: Date.parse(p.ts)}))
    .filter(p => Number.isFinite(p.t)).sort((a,b) => a.t-b.t);
  const values = series.filter(valid).map(p => p.value);
  if (!values.length) return <div ref={element} className="chart-empty">{t("Awaiting readable samples.")}</div>;
  const min = Math.min(...values), max = Math.max(...values);
  const nominal = unit === 'bar' ? 0.2 : 4;
  const span = Math.max(max - min, nominal);
  const rough = span / 4;
  const power = 10 ** Math.floor(Math.log10(rough));
  const step = ([1,2,2.5,5,10].find(v => v * power >= rough) || 10) * power;
  const low = Math.floor(((min + max - span)/2) / step + 1e-9) * step;
  const high = Math.ceil(((min + max + span)/2) / step - 1e-9) * step;
  const left = 61, right = width - 22, top = 16, bottom = 218;
  const start = series[0].t, end = series[series.length-1].t;
  const x = t => start === end ? (left + right)/2 : left + (t-start)/(end-start)*(right-left);
  const y = v => bottom - (v-low)/(high-low)*(bottom-top);
  const ticks = Array.from({length:Math.round((high-low)/step)+1}, (_,i) => low+i*step);
  const count = start === end ? 1 : width < 450 ? 3 : 5;
  const times = Array.from({length:count}, (_,i) => start + (end-start)*i/Math.max(1,count-1));
  let previousTime = null;
  const path = series.map(p => {
    if (!valid(p)) { previousTime = null; return ''; }
    const gap = offlineTimeout > 0 && p.t - previousTime > offlineTimeout * 1000;
    const command = previousTime === null || gap ? 'M' : 'L';
    previousTime = p.t;
    return command + x(p.t) + ',' + y(p.value);
  }).join(' ');
  return <div className="chart" ref={element}><svg viewBox={`0 0 ${width} 253`} role="img" aria-label={`${name} history, ${values.length} readable samples, ${measurement(min,unit)} to ${measurement(max,unit)} ${unit}`}>
    {ticks.map(t => <g key={t}><line x1={left} x2={right} y1={y(t)} y2={y(t)}/><text x={left-9} y={y(t)+4} textAnchor="end">{measurement(t,unit)}</text></g>)}
    <text transform="translate(12 118) rotate(-90)" textAnchor="middle">{unit}</text>
    {times.map((t,i) => <text key={i} x={x(t)} y={bottom+24} textAnchor={i === 0 ? 'start' : i === count-1 ? 'end' : 'middle'}>{stamp(t, end-start < 300000 ? 'seconds' : 'time')}</text>)}
    <path d={path} className="series"/>
    {series.filter(valid).map((p,i) => <circle key={i} cx={x(p.t)} cy={y(p.value)} r="2"><title>{stamp(p.ts)} · {measurement(p.value,unit)} {unit}</title></circle>)}
  </svg></div>;
}
