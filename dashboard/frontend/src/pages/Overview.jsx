import React from 'react';
import { useAPI } from '../api';
import { AlertLink, Badge, Content, Icon, Panel, dialName, dials, measurement, stamp, title, triggerText, valid } from '../ui';

function ReadingTile({ instrument, dial }) {
  const usable = valid(dial);
  const unit = dial?.unit || instrument.unit;
  const value = usable ? measurement(dial.value, unit) : dial?.status === 'REJECTED' ? 'Check needed' : '—';
  const percent = usable ? Math.max(0, Math.min(100, dial.value / instrument.max * 100)) : 0;
  return <a className="panel measurement" href={'#instrument-detail?dial=' + encodeURIComponent(instrument.id)}>
    <h2><Icon name={instrument.icon}/><span>{instrument.name}</span></h2>
    <div className={'big-value' + (dial?.status === 'REJECTED' ? ' compact' : '')}>{value} {usable && <small>{unit}</small>}</div>
    {dial?.status === 'UNCERTAIN' && <Badge value="UNCERTAIN"/>}
    <div className="scale" aria-hidden="true"><div className="track">{usable && <i style={{width: percent + '%'}}/>}</div><div className="endpoints"><span>0</span><span>{instrument.max}</span></div></div>
  </a>;
}
const lamps = { alarm_red: 'Red alarm lamp', alarm_orange: 'Orange alarm lamp', run_green: 'Green run lamp' };
function Signals({ reading }) {
  if (!reading) return <p className="message">Waiting for the first signal.</p>;
  const ordered = [...new Set([...Object.keys(lamps), ...reading.lamps.map(l => l.lamp_id)])];
  return <ul className="signals">{ordered.map(id => {
    const lamp = reading.lamps.find(l => l.lamp_id === id);
    const lit = lamp?.state === 'on' && lamp.status !== 'REJECTED';
    return <li key={id}><span className={'lamp ' + (lit ? lamp.color : '')}><Icon name="lamp"/></span>
      <span>{lamps[id] || title(id)}</span><strong>{!lamp ? '—' : lamp.status === 'REJECTED' ? 'Check needed' : title(lamp.state)}{lamp?.status === 'UNCERTAIN' && ' · Uncertain'}</strong></li>;
  })}<li><Icon name="siren"/><span>Siren</span><strong>{reading.siren.detected ? 'Detected' : 'Quiet'}</strong></li></ul>;
}
export default function Overview() {
  const readings = useAPI('/readings?limit=1');
  const recent = useAPI('/alerts?limit=3');
  const reading = readings.data?.readings[0];
  const additional = (reading?.dials || []).filter(d => !dials.some(item => item.id === d.dial_id));
  return <>
    <Content resource={readings}><div className="grid instruments">{dials.map(item =>
      <ReadingTile key={item.id} instrument={item} dial={reading?.dials.find(d => d.dial_id === item.id)}/>
    )}</div></Content>
    <div className="grid overview-bottom">
      <Panel heading="Signal status"><Content resource={readings}><Signals reading={reading}/></Content></Panel>
      <Panel heading="Recent alerts"><Content resource={recent}>{recent.data?.alerts.length ?
        <div className="scroll-table"><table><thead><tr><th>Date &amp; time</th><th>Event</th><th>Level</th></tr></thead>
          <tbody>{recent.data.alerts.map(a => <tr key={a.alert_id}><td>{stamp(a.created_at)}</td><td><AlertLink id={a.alert_id}>{triggerText(a.trigger)}</AlertLink></td><td><Badge value={a.level}/></td></tr>)}</tbody>
        </table></div> : <p className="message">No alerts recorded.</p>}</Content></Panel>
    </div>
    {additional.length > 0 && <Panel heading="Other instruments">{additional.map(d => <p key={d.dial_id}><a href={'#instrument-detail?dial=' + encodeURIComponent(d.dial_id)}>{dialName(d.dial_id)}</a></p>)}</Panel>}
  </>;
}
