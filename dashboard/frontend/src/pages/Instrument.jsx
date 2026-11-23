import React from 'react';
import { useAPI } from '../api';
import HistoryChart from '../HistoryChart';
import { Badge, Content, Panel, dialName, dials, measurement, stamp, threshold, valid } from '../ui';

function valueText(p, unit) {
  if (p?.status === 'REJECTED') return 'Check needed';
  return valid(p) ? measurement(p.value, unit) + ' ' + unit : '—';
}
export default function Instrument({ requested, offlineTimeout }) {
  const config = useAPI('/config', 30000);
  const readings = useAPI('/readings?limit=1');
  const reading = readings.data?.readings[0];
  const definitions = (config.data?.instruments || []).filter(i => i.kind === 'dial');
  const ids = [...new Set([...dials.map(d => d.id), ...definitions.map(d => d.instrument_id), ...(reading?.dials || []).map(d => d.dial_id)])];
  const selected = ids.includes(requested) ? requested : 'pressure';
  const def = definitions.find(d => d.instrument_id === selected);
  const latest = reading?.dials.find(d => d.dial_id === selected);
  const history = useAPI('/readings?dial=' + encodeURIComponent(selected) + '&limit=50');
  const points = history.data?.points || [];
  const unit = latest?.unit || def?.unit || dials.find(d => d.id === selected)?.unit || '';
  const name = def?.label || dialName(selected);
  return <>
    <section className="panel instrument-strip">
      <select aria-label="Instrument" value={selected} onChange={e => {window.location.hash = 'instrument-detail?dial=' + encodeURIComponent(e.target.value);}}>
        {ids.map(id => <option key={id} value={id}>{definitions.find(d => d.instrument_id === id)?.label || dialName(id)}</option>)}
      </select>
      <Content resource={readings}><strong className={'big-value' + (latest?.status === 'REJECTED' ? ' compact' : '')}>{valid(latest) ? measurement(latest.value,unit) : valueText(latest,unit)} {valid(latest) && <small>{unit}</small>}</strong></Content>
      <div className="quality"><span>Quality</span>{latest ? <Badge value={latest.status}/> : '—'}</div>
      <div className="quality"><span>Confidence</span><strong>{latest ? Math.round(latest.confidence*100)+'%' : '—'}</strong></div>
    </section>
    <div className="grid history-grid">
      <Panel heading={name + ' history'}><Content resource={history}><HistoryChart offlineTimeout={offlineTimeout} key={selected} points={points} unit={unit} name={name}/></Content></Panel>
      <Panel heading="Latest readings"><Content resource={history}>{points.length ? <ul className="rows">{points.slice(-3).reverse().map((p,i) =>
        <li key={i}><time title={stamp(p.ts)}>{stamp(p.ts,'seconds')}</time><strong>{valueText(p,unit)}{p.status === 'UNCERTAIN' && <small> · Uncertain</small>}</strong></li>
      )}</ul> : <p className="message">No samples recorded.</p>}</Content></Panel>
    </div>
    <Panel heading={name + ' thresholds'}><Content resource={config}><div className="threshold-pair"><span>Watch <strong>{threshold(def?.watch_threshold,unit)}</strong></span><span>Limit <strong>{threshold(def?.limit_threshold,unit)}</strong></span></div></Content></Panel>
    <details className="disclosure"><summary>Sample history ({points.length})</summary><div className="scroll-table"><table><thead><tr><th>Recorded at</th><th>Reading</th><th>Quality</th><th>Confidence</th></tr></thead><tbody>
      {points.slice().reverse().map((p,i) => <tr key={i}><td>{stamp(p.ts)} · {stamp(p.ts,'seconds')}</td><td>{valueText(p,unit)}</td><td><Badge value={p.status}/></td><td>{Math.round(p.confidence*100)}%</td></tr>)}
    </tbody></table></div></details>
  </>;
}
