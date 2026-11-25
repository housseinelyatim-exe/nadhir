import React from 'react';
import { Icon } from './ui';
export const pages = [
  ['overview', 'Overview', 'home'], ['instrument-detail', 'Instrument Detail', 'pulse'],
  ['alert-log', 'Alert Log', 'bell'], ['alert-detail', 'Alert Detail', 'paper'],
  ['settings', 'Settings', 'gear'], ['morning-review', 'Morning Review', 'calendar'],
];
export default function Sidebar({ page, user, sites = [], site, vendor, onSwitch, onLogout }) {
  return <aside className="rail">
    <a href="#overview" className="brand" aria-label="NADHIR overview"><img src="./assets/nadhir-logo.png" alt="NADHIR"/></a>
    <nav aria-label="Main navigation">{pages.map(([id, name, icon]) =>
      <a key={id} href={'#' + id} aria-current={page === id ? 'page' : undefined}><Icon name={icon}/><span>{name}</span></a>
    )}</nav>
    {sites.length > 1 && <label className="site-picker"><span>Substation</span>
      <select value={site} onChange={e => onSwitch(e.target.value)}>{sites.map(x =>
        <option key={x.site_id} value={x.site_id}>{vendor ? `${x.customer} · ${x.name}` : x.name}</option>)}</select></label>}
    {user && <div className="account"><span title={user}><Icon name="people"/><span>{user}</span></span>
      <button type="button" onClick={onLogout}><Icon name="power"/><span>Log out</span></button></div>}
  </aside>;
}
